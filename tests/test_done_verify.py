"""Done is the server's answer (form/done.py): get_project and verify say done: false with every open item, and the
in-app chat gate reads that answer, not the word "fail". Found in agent runs: a reply passed the gate because it said
"fail" once; UNCHECKED designs, pending or UNPROVEN proof rows, skipped features and timed-out checks were never
gated; external MCP clients had no gate at all."""
import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import chat, done, verdict  # noqa: E402


class _St:
    """A Studio stand-in: the project and its node states."""
    def __init__(self, status=None, design=None):
        self._status = status or {"exports": {"state": "current"}, "checks": {"state": "current"}}
        self._design = design

    def load(self, pid):
        return {"id": pid, "head": 2, **({"design": self._design} if self._design else {})}

    def status(self, p):
        return self._status


class DoneAnswer(unittest.TestCase):
    def test_a_clean_design_is_done(self):
        d = {"verdict": "PASS", "blocking": [], "head": 2, "proof": {"rows": [{"status": "PASS"}], "green": True}}
        self.assertEqual(done.of(_St(), "p", d), {"done": True, "open": []})

    def test_every_open_kind(self):
        d = {"verdict": "FAIL", "blocking": ["Thinnest wall: 0.4 mm [computed]", "Partial build: ribs did not build"],
             "head": 3, "partial": {"failed": "ribs", "skipped": [{"feature": "knurl"}]},
             "craft_fallbacks": {"notes": ["fillet r=3 failed; r=1.5 used"]},
             "proof": {"rows": [{"requirement": "M6 thread", "status": "UNPROVEN", "why": "no thread found"},
                                {"requirement": "size", "status": "UNPROVEN",
                                 "why": "not measured: too large to prove within 60 s"}], "green": False}}
        st = _St({"exports": {"state": "stale"}, "checks": {"state": "failed", "error": {"kind": "timeout"}}},
                 design={"brief": {"id": "b-1"}, "critiques": []})
        got = done.of(st, "p", d)
        self.assertFalse(got["done"])
        kinds = [o["kind"] for o in got["open"]]
        for k in ("fail", "skipped", "fallback", "proof", "timed_out", "export", "critique"):
            self.assertIn(k, kinds, k)
        self.assertEqual(sum(1 for k in kinds if k == "skipped"), 2)          # the failed and the skipped feature
        self.assertTrue(all(o["do"] for o in got["open"]))

    def test_unchecked_and_pending_proof(self):
        d = {"verdict": "UNCHECKED", "blocking": [], "head": 1, "proof": {"rows": [], "pending": True}}
        kinds = [o["kind"] for o in done.of(_St(), "p", d)["open"]]
        self.assertEqual(kinds, ["unchecked", "proof"])

    def test_acknowledgement_needs_the_item_not_a_word(self):
        fail = {"kind": "fail", "text": "Thinnest wall: 0.4 mm"}
        self.assertFalse(done.acknowledged(fail, "Everything else is fine; the fail-safe works."))
        self.assertTrue(done.acknowledged(fail, "The thinnest wall check fails at 0.4 mm."))
        proof = {"kind": "proof", "text": "UNPROVEN: M6 thread"}
        self.assertFalse(done.acknowledged(proof, "Done."))
        self.assertTrue(done.acknowledged(proof, "The M6 thread is unproven: the check found no thread."))

    def test_every_kind_is_read_and_none_raises(self):
        """The self-check's items (kind "completeness") and any kind added later are read, never a KeyError that
        stops the chat's reply (a Codex run, 12-05)."""
        joint = {"kind": "completeness", "text": "2 parts rest on each other and nothing locates or holds them. Add a lip."}
        self.assertFalse(done.acknowledged(joint, "Done: the box is 80 x 60 mm."))
        self.assertTrue(done.acknowledged(joint, "The lid has no joint yet: nothing locates it on the base."))
        new = {"kind": "some_new_kind", "text": "Hinge pin unchecked for wear"}
        self.assertFalse(done.acknowledged(new, "All good."))
        self.assertTrue(done.acknowledged(new, "The hinge pin unchecked for wear is still open."))
        self.assertFalse(done.acknowledged({"text": "x"}, "anything"))

    def test_fail_rows_need_each_row(self):
        rows = ["Thinnest wall: 0.4 mm", "Overhang: 70 deg"]
        self.assertFalse(verdict.acknowledged(rows, "The wall check fails."))                 # one of two
        self.assertTrue(verdict.acknowledged(rows, "The wall check fails. The overhang fails too."))
        self.assertFalse(verdict.acknowledged(rows[:1], "A fail-safe latch. Designed."))      # "fail" is not enough


class ChatGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = chat.Chat({"chat": {}}, Path(self.tmp.name), "x", adapters={})

    def tearDown(self):
        self.tmp.cleanup()

    def test_open_items_are_gated_until_stated(self):
        job = chat.ChatJob("m", "p", None)
        res = {"verdict": "PASS", "blocking": [], "done": False, "project": "p",
               "open": [{"kind": "proof", "text": "UNPROVEN: M6 thread", "do": "x"},
                        {"kind": "export", "text": "the exports of r02 are stale", "do": "y"}]}
        self.c._note_verdicts(job, {"ok": True, "name": "mcp__form__get_project"}, json.dumps(res))
        self.assertEqual(self.c.unreported(job), {"p": ["Not proven: M6 thread",
                                                        "The exports of r02 are stale"]})
        job.said_since["p"] += "\nThe thread is unproven."
        self.assertEqual(self.c.unreported(job), {"p": ["The exports of r02 are stale"]})
        self.assertFalse(self.c._gate(job))                     # a conversation turn: appended, no continuation
        said = [e["text"] for e in job.events if e["t"] == "text"]
        self.assertEqual(said, ["**Still open** (Form Studio's checks):\n- The exports of r02 are stale"])
        self.assertFalse(self.c._gate(job))                                   # once, never a loop
        self.assertEqual(len([e for e in job.events if e["t"] == "text"]), 1)

    def test_a_done_answer_clears_and_nested_answers_count(self):
        job = chat.ChatJob("m", "p", None)
        nested = {"relation": "replaces", "project": {"project": "p", "verdict": "UNCHECKED", "blocking": [],
                                                      "done": False, "open": [{"kind": "unchecked", "text": "no checks"}]}}
        self.c._note_verdicts(job, {"ok": True, "name": "mcp__form__create_design"}, json.dumps(nested))
        self.assertIn("p", self.c.unreported(job))
        self.c._note_verdicts(job, {"ok": True, "name": "mcp__form__verify"},
                              json.dumps({"project": "p", "done": True, "open": [], "verdict": "PASS", "blocking": []}))
        self.assertEqual(self.c.unreported(job), {})

    def test_a_lost_result_is_open(self):
        job = chat.ChatJob("m", "p", None)
        self.c._note_verdicts(job, {"ok": True, "name": "mcp__form__get_project"},
                              "The result was too large and was cut short.")
        self.assertEqual(list(self.c.unreported(job)), ["p"])


class VerifyOverMcp(unittest.TestCase):
    SRC = ("from build123d import Box\nfrom form.featureprog import FeatureDesign, feature\n"
           "from form.recipes.base import Param\n\nclass D(FeatureDesign):\n"
           "    params = [Param('w', 'W', 30, 10, 90, 1, 'mm', 'form', 'block')]\n\n"
           "    @feature('Block')\n    def block(self, v, body):\n        return Box(v['w'], 20, 10)\n")

    def test_verify_and_get_project_carry_done(self):
        asyncio.run(self._go())

    async def _go(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.environ.get("FORM_DATA")
            os.environ["FORM_DATA"] = d
            try:
                from form import mcp_server
                from mcp import Client as C
                async with C(mcp_server.build()) as c:
                    r = await c.call_tool("create_design", {"name": "Block", "source": self.SRC, "run": False,
                                                            "purpose": "model", "refine": "off"})
                    res = json.loads(r.content[0].text)
                    self.assertEqual(list(res)[:4], ["verdict", "blocking", "done", "open"])
                    self.assertFalse(res["done"])                         # nothing checked or exported yet
                    pid = res["project"]
                    v = await c.call_tool("verify", {"project": pid, "wait_s": 120})
                    out = v.structured_content
                    out = out.get("result", out) if out is not None else json.loads(v.content[0].text)
                    self.assertIn("done", out)
                    self.assertEqual(out["project"], pid)
                    self.assertNotIn("unchecked", [o["kind"] for o in out["open"]], out)
                    self.assertTrue(out["say"])
            finally:
                if old is None:
                    os.environ.pop("FORM_DATA", None)
                else:
                    os.environ["FORM_DATA"] = old


if __name__ == "__main__":
    unittest.main()
