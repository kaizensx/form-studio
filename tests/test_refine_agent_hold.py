"""Background refinement and an agent at work (t11b): a refined revision that lands between two of the agent's calls
made its next expect_head fail ("The design moved on: head is r6, not r5"). Refinement now waits while an agent is
working on the design and lands after; and if the head does move under an agent, the refusal says it was
refinement, what it changed and which head to build on."""
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FORM_DATA", tempfile.mkdtemp(prefix="form-refine-hold-"))
os.environ["FORM_REFINE_LOCAL"] = "1"

from form.refine import engine, jobs  # noqa: E402
from form.studio import StudioError, moved_on  # noqa: E402


class FakeStudio:
    def __init__(self, root):
        self.root = Path(root)
        self.cfg = {}
        self.p = {"id": "part", "head": 5, "revisions": [{"n": 5, "origin": "agent:claude"}]}
        (self.root / "part").mkdir()

    def dir(self, pid):
        return self.root / pid

    def load(self, pid):
        return self.p

    def source_text(self, p, n=None):
        return "class Design: pass\n"

    def activity(self, *a, **k):
        pass


class Hold(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="form-hold-")
        self.st = FakeStudio(self.tmp)
        self.saved = (jobs.AGENT_QUIET_S, engine.refine, engine.enabled)

    def tearDown(self):
        jobs.AGENT_QUIET_S, engine.refine, engine.enabled = self.saved

    def test_busy_while_the_agent_calls(self):
        jobs.AGENT_QUIET_S = 0.5
        self.assertFalse(jobs.agent_busy(self.st, "part"))
        jobs.agent_touch(self.st, "part")
        self.assertTrue(jobs.agent_busy(self.st, "part"))
        time.sleep(0.6)
        self.assertFalse(jobs.agent_busy(self.st, "part"))
        jobs.agent_touch(self.st, "no-such-project")          # never raises, never creates a project folder
        self.assertFalse((Path(self.tmp) / "no-such-project").exists())

    def test_a_finished_refinement_lands_after_the_agent_is_quiet(self):
        jobs.AGENT_QUIET_S = 0.6
        landed = {}

        def fake_refine(st, pid, refine=None, progress=None, cancel=None, before_commit=None, **kw):
            ready = time.monotonic()
            ok = before_commit()
            landed.update(ok=ok, waited=time.monotonic() - ready)
            return {"applied": [], "head": 6 if ok else None, **({} if ok else {"held": True})}
        engine.refine = fake_refine
        engine.enabled = lambda *a, **k: (True, "")
        stop = threading.Event()

        def agent():                                            # an agent calling tools on the design for ~1.5 s
            t0 = time.monotonic()
            while time.monotonic() - t0 < 1.5 and not stop.is_set():
                jobs.agent_touch(self.st, "part")
                time.sleep(0.2)
        th = threading.Thread(target=agent)
        th.start()
        jid = jobs.start(self.st, "part")
        self.assertTrue(jid)
        t0 = time.monotonic()
        while "ok" not in landed and time.monotonic() - t0 < 10:
            time.sleep(0.05)
        stop.set()
        th.join()
        self.assertTrue(landed.get("ok"))
        self.assertGreater(landed["waited"], 1.2, "it waited for the agent's calls to stop")
        rec = jobs.wait(self.st, "part", 5)
        self.assertEqual(rec["state"], "done")
        self.assertTrue(any("waiting for the agent" in e["text"] for e in rec.get("events", [])), rec.get("events"))

    def test_a_cancelled_job_does_not_land(self):
        jobs.AGENT_QUIET_S = 30
        jobs.agent_touch(self.st, "part")
        ev = threading.Event()
        ev.set()
        self.assertFalse(jobs.hold(self.st, "part", ev.is_set, lambda t: None, poll=0.01))


class MovedOn(unittest.TestCase):
    def test_refinement_is_named_with_the_head_to_build_on(self):
        p = {"id": "part", "head": 6, "revisions": [{"n": 5, "origin": "agent:claude"},
                                                     {"n": 6, "origin": "refine", "note": "Refined: 1 change (Fillet)"}]}
        e = moved_on(p, 5)
        self.assertIsInstance(e, StudioError)
        self.assertIn("background refinement", str(e))
        self.assertIn("Refined: 1 change (Fillet)", str(e))
        self.assertIn("expect_head=6", e.hint)
        self.assertIn('action="undo"', e.hint)
        self.assertEqual((e.status, e.extra["head"], e.extra["moved_by"]), (409, 6, "refine"))

    def test_someone_elses_edit_is_the_plain_refusal(self):
        p = {"id": "part", "head": 7, "revisions": [{"n": 5, "origin": "agent"}, {"n": 6, "origin": "refine"},
                                                     {"n": 7, "origin": "user"}]}
        e = moved_on(p, 5)
        self.assertEqual(str(e), "The design moved on: head is r7, not r5.")
        self.assertNotIn("moved_by", e.extra)


if __name__ == "__main__":
    unittest.main()
