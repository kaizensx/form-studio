"""The plan that ticks, the call run again, and the chips of a prompt (form/chat.py, form/cite.py, form/contract.py).

- A plan's steps are records (cite.plan_rows); a call serves a step only when it names the step's feature, or is the
  plan's first create_design (cite.step_for): never a guess.
- The stream says so: "plan_steps" on the plan_design result, "step" on the tool call (active) and on its result
  (done or failed). A call's arguments are kept beside the conversation, never in its events.
- One call is run again by itself (Chat.retry_call): recorded as the person's call with its result and a line the
  agent reads with the next message; refused while the agent works and for a call that may not be repeated.
- contract.chips: what the brief's parser reads in a sentence, without a kernel.

A stand-in agent CLI (tests/fixtures/fake_agent.py); no model runs."""
import json
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import cite, contract  # noqa: E402
from form.agents.base import Run  # noqa: E402
from form.agents.claude import ClaudeParser  # noqa: E402
from form.conversations import ConversationError  # noqa: E402
from tests.test_conversations import Base, wait  # noqa: E402

PLAN = json.dumps({"steps": [
    {"step": 1, "id": "base", "label": "Base plate", "call": {"tool": "create_design"}},
    {"step": 2, "id": "upright", "label": "Upright", "call": {"tool": "add_feature"}},
    {"step": 3, "id": "gussets", "label": "Two gussets", "call": {"tool": "add_feature"}},
    "Check strength at 250 N"]})


class Steps(unittest.TestCase):
    def test_rows_keep_the_feature_and_the_call(self):
        rows = cite.plan_rows(PLAN)
        self.assertEqual([(r["n"], r["id"], r["tool"]) for r in rows],
                         [(1, "base", "create_design"), (2, "upright", "add_feature"), (3, "gussets", "add_feature"), (4, "", "")])
        self.assertEqual([r["label"] for r in rows], cite.plan_steps(PLAN))
        self.assertEqual(cite.plan_rows("not json"), [])

    def test_a_call_serves_a_step_only_when_it_says_so(self):
        rows = cite.plan_rows(PLAN)
        self.assertEqual(cite.step_for(rows, "create_design", {"name": "Mount"}), {"n": 1, "id": "base"})
        self.assertIsNone(cite.step_for(rows, "create_design", {"name": "Another"}, done={1}), "a second design is not the skeleton")
        self.assertEqual(cite.step_for(rows, "add_feature", {"feature": "upright"}), {"n": 2, "id": "upright"})
        self.assertEqual(cite.step_for(rows, "update_design", {"feature": "gussets", "code": "..."}), {"n": 3, "id": "gussets"})
        self.assertEqual(cite.step_for(rows, "edit_design", {"ops": [{"op": "replace", "feature": "base"}]}), {"n": 1, "id": "base"})
        self.assertEqual(cite.step_for(rows, "add_feature", "project=x feature=upright code=def ..."), {"n": 2, "id": "upright"},
                         "the shortened input, when the arguments are not there")
        self.assertIsNone(cite.step_for(rows, "add_feature", {"feature": "handle"}), "a feature the plan does not name")
        self.assertIsNone(cite.step_for(rows, "render", {"feature": "upright"}), "a look is not a build")
        self.assertIsNone(cite.step_for(rows, "strength_study", {}), "the fourth step names no feature: nothing serves it")
        self.assertIsNone(cite.step_for([], "create_design", {}))

    def test_what_may_be_run_again(self):
        for name in ("get_project", "render", "measure", "create_design", "add_feature", "commit_change"):
            self.assertIn(name, cite.RETRYABLE)
        for name in ("request_release", "export_project", "install_software", "delete_project", "ask_user", "fetch_link",
                     "open_in_slicer", "propose_concepts", "suggest_replies", "Bash", "Read"):
            self.assertNotIn(name, cite.RETRYABLE)

    def test_the_agent_is_told_what_was_run_again(self):
        evs = [{"t": "user", "text": "x"}, {"t": "text", "text": "y"}, {"t": "end"},
               {"t": "act", "by": "You", "retried": "again-1", "text": "Ran measure again: it went through."}]
        note = cite.retry_note(evs)
        self.assertIn("Ran measure again: it went through.", note)
        self.assertIn("same arguments", note)
        self.assertEqual(cite.retry_note(evs + [{"t": "user", "text": "z"}, {"t": "text", "text": "ok"}]), "", "told once")
        self.assertEqual(cite.retry_note(evs[:3]), "")


class Chips(unittest.TestCase):
    def test_what_the_parser_reads(self):
        r = contract.chips("A bracket 80 x 60 x 20 mm with 4 x Ø5.2 on a 60 mm bolt circle, 2.4 mm wall and an M6 thread")
        self.assertEqual([c["name"] for c in r["chips"]], ["size", "bolt circle", "wall", "thread"])
        wall = r["chips"][2]
        self.assertEqual((wall["kind"], wall["text"], wall["quote"], wall["how"]), ("min_wall", "walls at least 2.4 mm", "2.4 mm wall", "specified"))

    def test_words_without_quantities_give_none(self):
        self.assertEqual(contract.chips("make it friendlier")["chips"], [])
        self.assertEqual(contract.chips("")["chips"], [])
        self.assertEqual(contract.chips(None)["chips"], [])

    def test_it_is_fast_enough_to_ask_while_typing(self):
        text = "A bracket 80 x 60 x 20 mm with 4 x Ø5.2 on a 60 mm bolt circle, 2.4 mm wall. " * 20
        t0 = time.perf_counter()
        contract.chips(text)
        self.assertLess(time.perf_counter() - t0, 0.25)


class Parser(unittest.TestCase):
    def test_a_tool_call_carries_its_arguments_whole(self):
        ev = ClaudeParser().feed(json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "t1", "name": "mcp__form__add_feature", "input": {"project": "p", "feature": "upright", "code": "x" * 900}}]}}))
        tool = next(e for e in ev if e["t"] == "tool")
        self.assertEqual(tool["args"]["feature"], "upright")
        self.assertEqual(len(tool["args"]["code"]), 900)
        self.assertLessEqual(len(tool["input"]), 220)


class Stream(Base):
    def _project(self, pid="mount"):
        (self.data / pid).mkdir()
        (self.data / pid / "project.json").write_text("{}", encoding="utf-8")
        return pid

    def _events(self, cid):
        return self.chat.store.events(cid)

    def test_a_failed_call_is_kept_and_marked(self):
        self._project()
        job = wait(self.chat.send("flaky check", None), 30)
        evs = self._events(job.conversation)
        tool = next(e for e in evs if e["t"] == "tool" and e["name"] == "get_project")
        self.assertTrue(tool.get("retry"), "the call can be run again")
        self.assertNotIn("args", tool, "the arguments are not in the conversation's events")
        kept = json.loads(self.chat._call_file(self.chat._calls_dir(job.conversation), tool["id"]).read_text(encoding="utf-8"))
        self.assertEqual(kept, {"name": "get_project", "args": {"project": "mount"}})
        self.assertNotIn("step", tool, "no plan: no step")

    def test_one_call_is_run_again_by_itself(self):
        self._project()
        job = wait(self.chat.send("flaky check", None), 30)
        cid = job.conversation
        tool = next(e for e in self._events(cid) if e["t"] == "tool" and e["name"] == "get_project")
        users = sum(e["t"] == "user" for e in self._events(cid))
        done = mock.Mock(stdout=json.dumps({"ok": True, "text": json.dumps({"project": {"id": "mount", "head": 1}})}) + "\n", stderr="", returncode=0)
        with mock.patch("form.chat.subprocess.run", return_value=done) as run:
            out = self.chat.retry_call(cid, tool["id"])
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[1:3], ["-m", "form.retry_call"])
        self.assertEqual(json.loads(Path(cmd[3]).read_text(encoding="utf-8")), {"name": "get_project", "args": {"project": "mount"}})
        self.assertEqual(run.call_args.kwargs["env"]["FORM_CONVERSATION"], cid)
        self.assertTrue(out["ok"])
        evs = self._events(cid)
        again = next(e for e in evs if e["t"] == "tool" and e.get("retry_of") == tool["id"])
        self.assertEqual((again["name"], again["by"], again["input"]), ("get_project", "you", "project=mount"))
        res = next(e for e in evs if e["t"] == "result" and e["id"] == again["id"])
        self.assertTrue(res["ok"])
        self.assertEqual(sum(e["t"] == "user" for e in evs), users, "the message is not sent again")
        self.assertTrue(any(e["t"] == "act" and e.get("retried") == again["id"] and "went through" in e["text"] for e in evs))
        self.assertIn("Ran get_project again", cite.retry_note(evs))

    def test_a_call_that_fails_again_says_so(self):
        self._project()
        job = wait(self.chat.send("flaky check", None), 30)
        tool = next(e for e in self._events(job.conversation) if e["t"] == "tool" and e["name"] == "get_project")
        bad = mock.Mock(stdout=json.dumps({"ok": False, "text": "Unknown project."}) + "\n", stderr="", returncode=0)
        with mock.patch("form.chat.subprocess.run", return_value=bad):
            out = self.chat.retry_call(job.conversation, tool["id"])
        self.assertFalse(out["ok"])
        evs = self._events(job.conversation)
        self.assertTrue(any(e["t"] == "act" and "failed again" in e["text"] and "Unknown project." in e["text"] for e in evs))

    def test_what_cannot_be_run_again_is_refused(self):
        m = self.chat.store.create(None, "fake")
        self.chat.store.append(m["id"], {"t": "user", "text": "x"})
        with self.assertRaises(ConversationError):
            self.chat.retry_call(m["id"], "never-kept")
        self.assertFalse(self.chat._keep_call(m["id"], "c1", "request_release", {"project": "p"}), "a release is never kept")
        self.assertFalse(self.chat._keep_call(m["id"], "c2", "Bash", {"command": "ls"}))
        self.assertFalse(self.chat._keep_call(m["id"], "c3", "render", ["not", "an", "object"]))
        self.assertTrue(self.chat._keep_call(m["id"], "c4", "render", '{"view": "iso"}'), "arguments given as JSON text")
        self.assertFalse(self.chat._keep_call(m["id"], "c5", "create_design", {"source": "x" * (self.chat.CALL_MAX + 1)}), "too large to keep")

    def test_the_plan_ticks_in_the_stream(self):
        """plan_design, then the calls that build it: each tool call names its step, each result says how it ended."""
        m = self.chat.store.create(None, "fake")
        cid = m["id"]
        job = __import__("form.chat", fromlist=["ChatJob"]).ChatJob("build it", None, None, cid, "fake")
        feed = [{"t": "tool", "id": "p1", "name": "plan_design", "input": "brief=b1", "args": {"brief": "b1"}},
                {"t": "result", "id": "p1", "ok": True, "text": "{}", "full": PLAN},
                {"t": "tool", "id": "b1", "name": "create_design", "input": "name=Mount", "args": {"name": "Mount", "source": "..."}},
                {"t": "result", "id": "b1", "ok": True, "text": "{}", "full": "{}"},
                {"t": "tool", "id": "b2", "name": "render", "input": "view=iso", "args": {"view": "iso"}},
                {"t": "result", "id": "b2", "ok": True, "text": "{}", "full": "{}"},
                {"t": "tool", "id": "b3", "name": "add_feature", "input": "feature=gussets", "args": {"feature": "gussets", "code": "..."}},
                {"t": "result", "id": "b3", "ok": False, "text": "The fillet is too large.", "full": "The fillet is too large."}]

        class P:
            def __init__(self):
                self.rows = list(feed)

            def feed(self, line):
                return [self.rows.pop(0)] if self.rows else []
        job.parser = P()
        for _ in feed:
            self.chat._event(job, "x")
        evs = {(e["t"], e["id"]): e for e in self._events(cid) if e.get("id")}
        self.assertEqual([r["id"] for r in evs[("result", "p1")]["plan_steps"]], ["base", "upright", "gussets", ""])
        self.assertEqual(evs[("result", "p1")]["plan"], ["Base plate", "Upright", "Two gussets", "Check strength at 250 N"])
        self.assertEqual(evs[("tool", "b1")]["step"], {"n": 1, "id": "base", "status": "active"})
        self.assertEqual(evs[("result", "b1")]["step"], {"n": 1, "id": "base", "status": "done"})
        self.assertNotIn("step", evs[("tool", "b2")], "a render serves no step")
        self.assertEqual(evs[("tool", "b3")]["step"]["status"], "active")
        self.assertEqual(evs[("result", "b3")]["step"], {"n": 3, "id": "gussets", "status": "failed"})
        self.assertTrue(all("args" not in e for e in self._events(cid)))
        # a later run of the same conversation finds the plan again
        self.assertEqual([r["n"] for r in self.chat._plan_of(cid)], [1, 2, 3, 4])


if __name__ == "__main__":
    unittest.main()
