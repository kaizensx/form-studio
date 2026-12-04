"""A refinement never lands a skin it folds or makes cross itself (the creation bench's hero helmet: an edge break
on the crest of a lofted shell kept with refinement on, 65 against 89 off).

What went wrong: a refine feature keeps clear of the frozen features' boxes, measured in each build
(featureprog.made_box: the faces a feature made). On a design read from its checkpoints the boxes covered nearly the
whole body: made_box asked whether a face lay on the earlier stage's skin at face.center(), the centre of area, which
for a curved face is inside the solid, off every surface; a build in one run recognised the skin faces by their shared
TShape instead. So the edge break the refinement measured (a warm cache: 4 edges, no fold) and committed (11 edges, no
fold) was not the one the bench's fresh build of the same source made (38 edges and a folded blend). Now the probe is
a point on the face (kernel.point_on_face), a refine operator's run is whole or nothing under the clock, the integrity
gate also counts crossing triangles and closed-surface failures on the welded view mesh (form/meshcross.py,
form/mesh_audit.CLOSED_FAILURES), and the source that lands is built and gated again (engine.verify_landing)."""
import atexit
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FORM_SKIP_UI", "1")
TMP = tempfile.mkdtemp(prefix="form-refine-fold-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP

from form.refine import Analysis, engine  # noqa: E402

L = 270.0


def helmet_skin():
    """A helmet-like shell: an ellipsoid skin (B-spline faces), hollowed, cut flat at the neck, with a crest unioned
    along the top; the crest's edges on the skin are where the creation bench's edge break folded the shell."""
    from build123d import Align, Box, Pos, Sphere, scale
    from form import craft
    A = (Align.CENTER, Align.CENTER, Align.MIN)
    t = 3.5
    out = scale(Sphere(L / 2), (1, 0.8, 0.9))
    inn = scale(Sphere(L / 2 - t), (1, (0.8 * L / 2 - t) / (L / 2 - t), (0.9 * L / 2 - t) / (L / 2 - t)))
    shell = (out - inn) - Pos(0, 0, -L) * Box(3 * L, 3 * L, 0.75 * L, align=A)
    return craft.safe_union(shell, Pos(0, 0, 0.9 * L / 2 - 6) * Box(0.6 * L, 14, 10, align=A))


def mesh(shape, tol=0.1):
    v, t = shape.tessellate(tol)
    return np.array([(p.X, p.Y, p.Z) for p in v], float), np.array(t, np.int64)


class Skin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from form.craft.organic import loft_report
        from form.refine import ops_cad
        cls.base = helmet_skin()
        cls.broken = ops_cad.edge_break(cls.base, frozen=[], r=0.3)
        cls.folds = (loft_report(cls.base, grid=22)["folds"], loft_report(cls.broken, grid=22)["folds"])

    def test_the_edge_break_folds_the_skin_and_both_measures_see_it(self):
        self.assertEqual(self.folds[0], 0)
        self.assertGreater(self.folds[1], 0, "the fixture no longer folds: the regression would test nothing")
        b, a = engine.mesh_integrity(*mesh(self.base)), engine.mesh_integrity(*mesh(self.broken))
        self.assertEqual(b, {"self_x": 0, "closed": []})
        self.assertGreater(a["self_x"], 0)
        bi = engine.integrity({"folds": {"folds": self.folds[0]}}, b)
        ci = engine.integrity({"folds": {"folds": self.folds[1]}}, a)
        why = engine.integrity_regressions(bi, ci)
        self.assertTrue(any("folds" in w for w in why), why)
        self.assertTrue(any("crosses itself" in w for w in why), why)
        cand = engine.Evaluation(ok=True, analysis=Analysis(deficits={}, total=0.1), extra={"integrity": ci})
        base = engine.Evaluation(ok=True, analysis=Analysis(deficits={}, total=0.4), extra={"integrity": bi})
        self.assertTrue(any(w.startswith("integrity") for w in engine.gate(base, cand)))

    def test_the_same_at_the_bench_tolerance(self):
        a = engine.mesh_integrity(*mesh(self.broken, 0.05))
        self.assertGreater(a["self_x"], 0)

    def test_a_run_the_clock_stops_gives_the_body_back(self):
        from form import featureprog
        from form.refine import ops_cad
        featureprog._DEADLINE.append(time.monotonic() + 0.5)        # under _time_low's 1 s: stops at once
        try:
            got = ops_cad.edge_break(self.base, frozen=[], r=0.3)
        finally:
            featureprog._DEADLINE.pop()
        self.assertIs(got, self.base)
        self.assertTrue(ops_cad._RUN["timed_out"])
        again = ops_cad.edge_break(self.base, frozen=[], r=0.3)       # no clock: the whole run, every time
        self.assertEqual(len(again.faces()), len(self.broken.faces()))
        self.assertAlmostEqual(again.volume, self.broken.volume, places=3)


class FrozenBoxes(unittest.TestCase):
    def test_a_design_read_from_checkpoints_measures_the_same_boxes(self):
        """The eye port of a helmet-like shell: the same box whether the stages were built in this run or read back
        from checkpoints (each read makes new TShapes, so no face is recognised by identity)."""
        from build123d import Align, Box, Pos
        from form import featureprog
        before = helmet_skin()
        port = Pos(0.45 * L, 0, 0.02 * L) * Box(0.3 * L, 0.45 * L, 0.14 * L, align=(Align.CENTER, Align.CENTER,
                                                                                   Align.MIN))
        after = before - port
        d = Path(tempfile.mkdtemp(dir=TMP))
        featureprog.checkpoint_put("before", before, d)
        featureprog.checkpoint_put("after", after, d)
        fresh = featureprog.made_box(before, after)
        read = featureprog.made_box(featureprog.checkpoint_get("before", d), featureprog.checkpoint_get("after", d))
        self.assertIsNotNone(fresh)
        self.assertEqual(read, fresh)
        bb = port.bounding_box()
        self.assertGreaterEqual(fresh[0][0], bb.min.X - 0.01)            # the port's faces, not the whole shell
        self.assertLessEqual(fresh[1][2], bb.max.Z + 0.01)

    def test_point_on_face_lies_on_a_curved_face(self):
        from build123d import Vertex
        from form.kernel import point_on_face
        for f in helmet_skin().faces():
            p = point_on_face(f)
            self.assertLess(Vertex(*p).distance_to(f), 1e-4, f.geom_type)


class Rules(unittest.TestCase):
    def test_regressions(self):
        r = engine.integrity_regressions
        ok = {"folds": 0, "self_x": 0, "closed": []}
        self.assertEqual(r(ok, dict(ok)), [])
        self.assertTrue(r(ok, dict(ok, folds=2))[0].startswith("integrity: the skin folds"))
        self.assertTrue(r(ok, dict(ok, self_x=3))[0].startswith("integrity: the surface crosses"))
        self.assertIn("open_boundary", r(ok, dict(ok, closed=["open_boundary"]))[0])
        # unproven is not kept: measured on the base, not on the candidate
        self.assertIn("could not be measured", r(ok, dict(ok, folds=None))[0])
        self.assertIn("could not be measured", r(ok, dict(ok, self_x=None))[0])
        # what the base already has is not the candidate's doing
        self.assertEqual(r(dict(ok, self_x=4, closed=["open_boundary"]), dict(ok, self_x=4, closed=["open_boundary"])),
                         [])

    def test_a_fold_measure_that_failed_is_unmeasured_not_zero(self):
        self.assertIsNone(engine.integrity({"folds": {"error": "Standard_Failure"}})["folds"])
        self.assertEqual(engine.integrity({"folds": None})["folds"], 0)          # a mesh design: no B-spline skin


class Landing(unittest.TestCase):
    """verify_landing builds the text that lands and takes steps out, the last geometry step first, until it holds."""

    class Ev(engine.Evaluator):
        def __init__(self, folding):
            self.folding, self.seen = folding, []

        def evaluate(self, sources, timeout=None):
            out = []
            for s in sources:
                self.seen.append(s)
                bad = any(f"def {f}(" in s for f in self.folding)
                out.append(engine.Evaluation(ok=True, analysis=Analysis(deficits={}, total=0.2), checks=None,
                                             extra={"integrity": {"folds": 2 if bad else 0, "self_x": 0,
                                                                  "closed": []}}))
            return out

    HEAD = "from form.featureprog import FeatureDesign, feature\n\n\nclass Design(FeatureDesign):\n"
    SRC = (HEAD +
           "    @feature('Body', role='structure')\n    def body(self, v, body):\n        return body\n\n"
           "    @feature('Edge break', role='refine')\n    def refine_edge_break(self, v, body):\n        return body\n\n"
           "    @feature('Tiers', role='refine')\n    def refine_fillet_hierarchy(self, v, body):\n        return body\n")
    BASE_SRC = HEAD + "    @feature('Body', role='structure')\n    def body(self, v, body):\n        return body\n"
    APPLIED = [{"operator": "edge_break", "feature": "refine_edge_break", "domain": "cad"},
               {"operator": "fillet_hierarchy", "feature": "refine_fillet_hierarchy", "domain": "cad"}]

    def base(self):
        return engine.Evaluation(ok=True, analysis=Analysis(deficits={}, total=0.4),
                                 extra={"integrity": {"folds": 0, "self_x": 0, "closed": []}})

    def test_the_step_that_folds_comes_out(self):
        ev = self.Ev({"refine_edge_break"})
        src, kept, dropped = engine.verify_landing(ev, self.base(), self.SRC, self.APPLIED, "model", self.BASE_SRC)
        self.assertEqual([a["operator"] for a in kept], [])           # the last geometry step first, then the folder
        self.assertEqual([d[0] for d in dropped], ["fillet_hierarchy", "edge_break"])
        self.assertTrue(dropped[0][1].startswith("integrity: the skin folds"))
        self.assertEqual(src, self.BASE_SRC)

    def test_a_clean_result_lands_as_it_is_after_one_build(self):
        ev = self.Ev(set())
        src, kept, dropped = engine.verify_landing(ev, self.base(), self.SRC, self.APPLIED, "model", self.BASE_SRC)
        self.assertEqual((src, len(kept), dropped, len(ev.seen)), (self.SRC, 2, [], 1))

    def test_only_the_combination_fails(self):
        ev = self.Ev({"refine_fillet_hierarchy"})
        src, kept, dropped = engine.verify_landing(ev, self.base(), self.SRC, self.APPLIED, "model", self.BASE_SRC)
        self.assertEqual([a["operator"] for a in kept], ["edge_break"])
        self.assertNotIn("refine_fillet_hierarchy", src)
        self.assertIn("refine_edge_break", src)

    def test_a_result_that_does_not_build_does_not_land(self):
        class Broken(engine.Evaluator):
            def evaluate(self, sources, timeout=None):
                return [engine.Evaluation(ok=False, error="over the time budget") for _ in sources]
        src, kept, dropped = engine.verify_landing(Broken(), self.base(), self.SRC, self.APPLIED, "model",
                                                   self.BASE_SRC)
        self.assertEqual((src, kept), (self.BASE_SRC, []))
        self.assertTrue(dropped[0][1].startswith("build"))


SRC = '''
from build123d import Align, Box, Pos, Sphere, scale
from form import craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(FeatureDesign):
    title, summary = "Helmet shell", "A lofted helmet shell with a crest."
    params = [Param("l", "Length", 270, 200, 320, 1, "mm", "form", "shell"),
              Param("wall", "Wall", 3.5, 2, 6, 0.1, "mm", "form", "shell")]

    @feature("Shell", role="structure")
    def shell(self, v, body):
        L, t = v["l"], v["wall"]
        out = scale(Sphere(L / 2), (1, 0.8, 0.9))
        inn = scale(Sphere(L / 2 - t), (1, (0.8 * L / 2 - t) / (L / 2 - t), (0.9 * L / 2 - t) / (L / 2 - t)))
        return (out - inn) - Pos(0, 0, -L) * Box(3 * L, 3 * L, 0.75 * L, align=A)

    @feature("Crest", role="finish")
    def crest(self, v, body):
        L = v["l"]
        return craft.safe_union(body, Pos(0, 0, 0.9 * L / 2 - 6) * Box(0.6 * L, 14, 10, align=A))
'''


class Refine(unittest.TestCase):
    """The whole path on a real kernel: the edge break is offered, it folds the crest's blend, it is not kept."""

    @classmethod
    def setUpClass(cls):
        from form import config
        from form.studio import Studio
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_edge_break_on_the_helmet_is_never_kept(self):
        from form.refine import ops_cad
        from form.refine.ledger import Ledger
        p = self.st.create_design("Helmet fold", SRC, brief="a helmet shell", purpose="model")
        class Offered(ops_cad.EdgeBreak):                  # offered whatever the hierarchy: the gate is under test
            def preconditions(self, design, analysis):
                return True, ""
        ops = [Offered()]
        r = engine.refine(self.st, p["id"], "on", ops=ops, ledger=Ledger.memory(), budget_s=120)
        self.assertNotIn("edge_break", [a["operator"] for a in r.get("applied") or []], r.get("rounds"))
        why = [w for x in r.get("rejected") or [] for w in x.get("why") or []]
        self.assertTrue(any(w.startswith("integrity") for w in why), {k: r.get(k) for k in ("rejected", "rounds", "stopped", "base", "tried")})
        self.assertEqual(self.st.load(p["id"])["head"], 1)


if __name__ == "__main__":
    unittest.main()
