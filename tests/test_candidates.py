"""The kernel pool runs builds in parallel; build_candidates scores and ranks, and keeps only the candidate the agent
names (keep defaults to "none"; the look and the product class never move the ranking); propose_concepts keeps the
concepts that built and diagnoses the others."""
import atexit
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FORM_SKIP_UI", "1")
TMP = tempfile.mkdtemp(prefix="form-candidates-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP

from form import candidates, concepts, config  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402
from form.worker import KernelPool, default_workers  # noqa: E402

PLATE = '''
from build123d import Align, Box, Cylinder, Pos
from form import craft
from form.recipes.base import Feature, Param, Recipe, Stage


class Design(Recipe):
    title, summary = "Plate", "A plate with a hole."
    params = [Param("w", "Width", 40, 20, 80, 1, "mm", "form", "plate"),
              Param("r", "Corner radius", 3, 0.5, 6, 0.5, "mm", "form", "plate")]
    features = [Feature("plate", "Plate", "form"), Feature("hole", "Hole", "interface")]

    def build(self, v):
        p = Box(v["w"], 30, 5, align=(Align.CENTER, Align.CENTER, Align.MIN))
        p = craft.safe_fillet(p, p.edges().filter_by(lambda e: abs(e.tangent_at(0).Z) > 0.9), v["r"])
        return [Stage("plate", p), Stage("hole", p - Cylinder(3, 20))]
'''
BROKEN = PLATE.replace('return [Stage("plate", p), Stage("hole", p - Cylinder(3, 20))]',
                       'return [Stage("plate", p), Stage("hole", p.fillet(9.0, p.edges()))]')


class Pool(unittest.TestCase):
    def test_a_model_being_built_is_not_built_again_beside_it(self):
        """Found on a Windows runner: a lattice design's view asked for twice as it opened was built on two workers at
        once. The second call for a key that is building waits for that worker, whose cache then has the model."""
        import threading

        class Fake:
            restarts, last_failure = 0, None

            def __init__(self, n):
                self.n, self.built = n, set()

            def alive(self):
                return True

            def call(self, op, timeout=60, on_progress=None, **kw):
                if kw["key"] not in self.built:
                    time.sleep(0.4)                    # building
                    self.built.add(kw["key"])
                    calls.append(("built", self.n))
                else:
                    calls.append(("cached", self.n))
                return {"worker": self.n}
        calls = []
        pool = KernelPool(size=3)
        pool._workers = [Fake(i) for i in range(3)]
        pool._keys = [[] for _ in range(3)]
        out = []
        ts = [threading.Thread(target=lambda: out.append(pool.call("view", key="k1"))) for _ in range(2)]
        for t in ts:
            t.start()
            time.sleep(0.05)
        other = pool.call("view", key="k2")            # another model still runs beside it, on another worker
        for t in ts:
            t.join(5)
        self.assertEqual(sorted(c[0] for c in calls), ["built", "built", "cached"])
        self.assertEqual(out[0]["worker"], out[1]["worker"])
        self.assertNotEqual(other["worker"], out[0]["worker"])
        self.assertEqual(pool._running, {})

    def test_a_long_read_of_a_built_model_holds_nobody(self):
        """Found by every_action: every Bench study of one design ran on the one worker that had its model, one after
        another (a 3-axis CAM study for minutes, the build's exports behind it). A worker that already has the model
        is reading it, and another call for the same model takes an idle worker at once."""
        import threading

        class Fake:
            restarts, last_failure = 0, None

            def __init__(self, n):
                self.n = n

            def alive(self):
                return True

            def call(self, op, timeout=60, on_progress=None, **kw):
                time.sleep(0.6 if op == "study" else 0.01)
                return {"worker": self.n, "at": time.monotonic()}
        pool = KernelPool(size=2)
        pool._workers = [Fake(i) for i in range(2)]
        pool._keys = [["k1"], []]                     # worker 0 built k1 earlier
        out = []
        t = threading.Thread(target=lambda: out.append(pool.call("study", key="k1")))
        t.start()
        time.sleep(0.05)
        t0 = time.monotonic()
        quick = pool.call("view", key="k1")
        waited = time.monotonic() - t0
        t.join(5)
        self.assertEqual(out[0]["worker"], 0)
        self.assertEqual(quick["worker"], 1)
        self.assertLess(waited, 0.3, "the second call waited behind the first one's read")
        self.assertEqual(pool._running, {})

    def test_timeouts_stretch_with_busy_workers(self):
        """Three helmet concepts at once: 163 s alone, 268 s with four workers busy, against a 180 s timeout."""
        from unittest import mock
        from form import worker
        self.assertEqual(worker.scaled_timeout(180, 1, 4, load=0.0), 180)
        self.assertGreater(worker.scaled_timeout(180, 4, 4, load=0.0), 268)
        self.assertEqual(worker.scaled_timeout(180, 9, 4, load=0.0), worker.scaled_timeout(180, 4, 4, load=0.0))  # capped
        self.assertGreater(worker.scaled_timeout(180, 1, 4, load=64.0), 180)     # other programs (another pool) count
        pool = KernelPool(size=4)
        seen = []

        class Fake:
            restarts, last_failure = 0, None

            def alive(self):
                return True

            def call(self, op, timeout=60, on_progress=None, **kw):
                seen.append(timeout)
                return {}
        pool._workers = [Fake() for _ in range(4)]
        pool._keys = [[] for _ in range(4)]
        pool._busy = {1, 2, 3}                        # three builds already running
        with mock.patch("os.getloadavg", return_value=(0.0, 0.0, 0.0), create=True):   # Windows has none
            pool.call("summary", timeout=180)
        self.assertEqual(seen, [worker.scaled_timeout(180, 4, 4, load=0.0)])

    def test_default_size_and_affinity(self):
        self.assertGreaterEqual(default_workers({}), 1)
        self.assertEqual(default_workers({"kernel": {"workers": 3}}), 3)
        pool = KernelPool(size=2)
        try:
            self.assertEqual(pool.warm(), 2)
            first = pool._pick("a")                  # a call for key "a" lands on a worker...
            other = pool._pick(None)                 # ...while it is busy another call takes the other worker
            self.assertNotEqual(first, other)
            pool._done(first)
            pool._done(other)
            again = pool._pick("a")                  # the worker that built "a" gets it again
            pool._done(again)
            self.assertEqual(again, first)
            outs = pool.map("ping", [{}, {}, {}])
            self.assertTrue(all(isinstance(o, dict) for o in outs))
            self.assertEqual(pool.status()["started"], 2)
        finally:
            pool.stop()


class Candidates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()
        shutil.rmtree(TMP, ignore_errors=True)

    def test_ranked_not_kept_by_default_and_a_failure_does_not_sink_the_others(self):
        cands = [{"label": "plate", "source": PLATE}, {"label": "wide", "values": {"w": 70}},
                 {"label": "broken", "source": BROKEN}]
        r = candidates.run(self.st, cands, name="Candidate plate", targets={"size_mm": [70, 30, 5], "tolerance_mm": 1})
        rank = {x["label"]: x for x in r["ranking"]}
        self.assertEqual(r["best"], "wide")                       # it matches the target size
        self.assertIsNone(r.get("project"))                       # keep defaults to "none": the agent chooses
        self.assertIsNone(r["kept"])
        self.assertFalse(rank["broken"]["ok"])
        self.assertEqual(rank["broken"]["diagnosis"]["operation"], "fillet")
        self.assertEqual(rank["plate"]["parts"]["editable"], 1.0)
        self.assertLess(rank["plate"]["parts"]["brief"], 1.0)
        self.assertIsInstance(rank["plate"]["advice"], list)
        # the agent keeps the one its design wants, even when it is not the top of the ranking
        r = candidates.run(self.st, cands, name="Candidate plate", targets={"size_mm": [70, 30, 5], "tolerance_mm": 1},
                           keep="plate", sweep=False)
        self.assertEqual(r["kept"], "plate")
        p = self.st.load(r["project"])
        self.assertEqual(self.st.rev(p)["values"]["w"], 40)
        with self.assertRaises(StudioError):                      # a label that is not there is refused before a build
            candidates.run(self.st, cands, name="x", keep="nope")
        with self.assertRaises(StudioError):                      # keeping a candidate that did not build is refused
            candidates.run(self.st, cands, name="x", keep="broken", sweep=False)

    def test_four_candidates_build_in_parallel(self):
        pool = self.st.kernel
        pool.warm()
        srcs = [PLATE + f"\n# variant {i}\n" for i in range(5)]
        t = time.time()
        candidates.run(self.st, [{"label": "one", "source": srcs[0]}], keep="none", sweep=False)
        one = time.time() - t
        t = time.time()
        r = candidates.run(self.st, [{"label": f"c{i}", "source": s} for i, s in enumerate(srcs[1:])], keep="none",
                           sweep=False)
        four = time.time() - t
        self.assertEqual(r["built"], 4)
        if pool.size >= 4:                                         # on a busy CI runner give it room; 1.5x on a Mac
            self.assertLess(four, 3.0 * one + 2.0, (one, four))

    def test_all_failing_raises_with_the_ranking(self):
        with self.assertRaises(StudioError) as cm:
            candidates.run(self.st, [{"label": "a", "source": BROKEN}, {"label": "b", "source": BROKEN + "\n#b\n"}],
                           keep="none", sweep=False)
        self.assertEqual(len(cm.exception.extra["ranking"]), 2)


class Scoring(unittest.TestCase):
    """The score ranks what is measured against the agent's own intent; taste never enters it."""
    M = {"valid": True, "solids": 1, "declared": 1, "bbox": [[0, 0, 0], [40, 30, 5]], "craft_notes": [],
         "metrics": {"smallest_fillet_mm": 2.0, "sharp_edge_fraction": 0.2, "folds": {"folds": 0}},
         "sweep": {"rows": [{"param": "w", "at": "lo", "ok": True}, {"param": "w", "at": "hi", "ok": True}],
                   "params": 1, "tested": 1}}

    def test_class_score_is_report_only(self):
        base = candidates.score(self.M)
        for cs in (0.0, 0.3, 1.0):
            self.assertEqual(candidates.score({**self.M, "class_score": cs})[:2], base[:2])

    def test_ranking_unchanged_by_class_score(self):
        a = {**self.M, "class_score": 0.05}                       # far from the reference silhouette
        b = {**self.M, "class_score": 0.99}                       # a copy of it
        self.assertEqual(candidates.score(a)[0], candidates.score(b)[0])

    def test_the_look_is_advice_not_score(self):
        crisp = {**self.M, "metrics": {"smallest_fillet_mm": None, "sharp_edge_fraction": 0.95, "folds": {"folds": 0}}}
        self.assertEqual(candidates.score(crisp)[:2], candidates.score(self.M)[:2])
        self.assertEqual(candidates.advice(self.M), [])
        adv = candidates.advice(crisp)
        self.assertTrue(any("no fillet" in a for a in adv) and any("sharp-edge" in a for a in adv), adv)

    def test_soundness_still_counts(self):
        folded = {**self.M, "metrics": {**self.M["metrics"], "folds": {"folds": 2}}}
        self.assertLess(candidates.score(folded)[0], candidates.score(self.M)[0])

    def test_keep_defaults_to_none(self):
        import inspect
        self.assertEqual(inspect.signature(candidates.run).parameters["keep"].default, "none")
        from form import mcp_server
        src = inspect.getsource(mcp_server)
        self.assertIn('product_class: str = "", keep: str = "none"', src)


class Concepts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_one_failing_concept_returns_the_others(self):
        r = concepts.create(self.st, "Bracket idea", [
            {"title": "Flat", "rationale": "simplest", "source": PLATE},
            {"title": "Broken", "rationale": "fillet too big", "source": BROKEN},
            {"title": "Wide", "rationale": "more area", "source": PLATE + "\n# wide\n", "values": {"w": 60}}])
        self.assertEqual(len(r["members"]), 2)
        self.assertEqual([f["title"] for f in r["failed"]], ["Broken"])
        self.assertIn("diagnosis", r["failed"][0]["error"])
        self.assertIn("propose_concepts(group=", r["next"])


if __name__ == "__main__":
    unittest.main()
