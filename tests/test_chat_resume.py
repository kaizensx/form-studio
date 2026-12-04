"""Long requests that stop half-way: Retry continues from the last finished step instead of sending the brief again,
a network drop waits for the network and resumes on the same session, the error is said once, and a running message
says what it waits on. A fake agent CLI (tests/fixtures/fake_agent.py) stands in for Claude Code; no model, no network.

The shape is the real failure of 2026-12-01: a 257-solid assembly, 44 calls in 107 min, ended by "API Error: Can't
reach the API server (ENOTFOUND)"; Retry then sent the whole 14k-character brief again."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import chat, progress  # noqa: E402
from form.agents.claude import ClaudeParser  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_conversations import Fake, wait  # noqa: E402

BRIEF = "Design a V12 engine assembly. " + "Every part is parametric. " * 500     # a long brief (14k characters)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir()
        self.fake = Fake(self.data)
        self.cfg = {"chat": {"agent": "fake", "model": "default", "effort": ""}, "_path": str(Path(self.tmp.name) / "x.toml")}
        self.chat = chat.Chat(self.cfg, self.data, "/nonexistent/form-mcp", adapters={"fake": self.fake})
        self._back = mock.patch.object(chat, "NET_BACKOFF_S", (0.2, 0.3))
        self._back.start()

    def tearDown(self):
        self._back.stop()
        for j in self.chat.running():
            self.chat.stop(j.id)
            wait(j, 5)
        self.tmp.cleanup()


class ContinuePrompt(unittest.TestCase):
    def test_from_the_last_finished_step(self):
        evs = [{"t": "user", "text": BRIEF}, {"t": "tool", "id": "a", "name": "create_design"},
               {"t": "result", "id": "a", "name": "create_design", "ok": True, "text": '{"head": 1}'},
               {"t": "tool", "id": "b", "name": "edit_design"},
               {"t": "result", "id": "b", "name": "edit_design", "ok": True, "text": '{\n "head": 14,'},
               {"t": "tool", "id": "c", "name": "get_job"},
               {"t": "end", "change": {"project": "v12", "from": None, "to": 14}},
               {"t": "error", "text": "API Error: Can't reach the API server (ENOTFOUND)"}]
        prompt, info = chat.continue_prompt(evs)
        self.assertTrue(prompt.startswith("Continue from where you stopped. Last completed step: edit_design → r14."))
        self.assertNotIn("V12", prompt)                                  # never the brief again
        self.assertEqual((info["step"], info["head"], info["calls"]), ("edit_design", 14, 3))

    def test_nothing_ran_sends_the_request(self):
        self.assertIsNone(chat.continue_prompt([{"t": "user", "text": "hi"}, {"t": "error", "text": "x"}]))

    def test_a_resume_continues_the_same_request(self):
        evs = [{"t": "user", "text": BRIEF}, {"t": "tool", "id": "a", "name": "create_design"},
               {"t": "result", "id": "a", "name": "create_design", "ok": True, "text": '{"head": 2}'},
               {"t": "user", "text": "Continue …", "resume": {"step": "create_design"}},
               {"t": "error", "text": "boom"}]
        self.assertEqual(chat.last_request(evs)["text"], BRIEF)
        self.assertEqual(chat.continue_prompt(evs)[1]["head"], 2)

    def test_plan_step(self):
        evs = [{"t": "user", "text": "x"}, {"t": "tool", "id": "p", "name": "plan_design"},
               {"t": "result", "id": "p", "name": "plan_design", "ok": True, "text": "",
                "plan_steps": [{"n": i} for i in range(1, 40)]},
               {"t": "tool", "id": "a", "name": "add_feature", "step": {"n": 12, "status": "active"}},
               {"t": "result", "id": "a", "name": "add_feature", "ok": True, "text": '"head": 12',
                "step": {"n": 12, "status": "done"}}]
        prompt, info = chat.continue_prompt(evs)
        self.assertEqual(info["plan"], "12/39")
        self.assertIn("step 12 of 39", prompt)

    def test_network_words(self):
        for t in ("API Error: Can't reach the API server — check your internet or DNS (ENOTFOUND)",
                  "getaddrinfo EAI_AGAIN api.anthropic.com", "Connection error.", "fetch failed",
                  "APIConnectionError: Connection error"):
            self.assertTrue(chat.is_network_error(t), t)
        for t in ("You've hit your usage limit", "error_max_budget_usd", "Invalid model"):
            self.assertFalse(chat.is_network_error(t), t)


class OneError(unittest.TestCase):
    def test_synthetic_text_is_dropped(self):
        p = ClaudeParser()
        err = "API Error: Can't reach the API server (ENOTFOUND)"
        evs = p.feed(json.dumps({"type": "assistant", "message": {"model": "<synthetic>",
                                                                 "content": [{"type": "text", "text": err}]}}))
        self.assertEqual(evs, [])
        evs = p.feed(json.dumps({"type": "result", "is_error": True, "result": err}))
        self.assertEqual(evs[0]["error"], err)


class Resume(Base):
    def _ran(self, first: str):
        job = wait(self.chat.send(first + "\n" + BRIEF), 30)
        return job, job.conversation

    def test_network_drop_waits_and_resumes_the_same_session(self):
        tries = iter([False, True])                                  # the network is still down at the first look
        with mock.patch.object(chat.Chat, "_online", staticmethod(lambda a, timeout=4.0: next(tries, True))):
            job, cid = self._ran("netdrop")
        self.assertEqual(job.state, "done", job.error)
        evs = self.chat.store.events(cid)
        kinds = [e["t"] for e in evs]
        self.assertIn("wait", kinds)                                 # "Waiting for the network… resumes on its own"
        self.assertNotIn("error", kinds)                             # no error card: it came back
        texts = [e["text"] for e in evs if e["t"] == "text"]
        self.assertFalse(any("ENOTFOUND" in t for t in texts))        # the synthetic text is not shown (A8)
        resumed = [e for e in evs if e["t"] == "user" and e.get("resume")]
        self.assertEqual(len(resumed), 1)
        self.assertTrue(resumed[0]["resume"]["auto"])
        self.assertEqual(resumed[0]["resume"]["head"], 3)
        self.assertTrue(resumed[0]["text"].startswith("Continue from where you stopped. Last completed step: edit_design → r03."))
        self.assertIn("Resumed:", texts[-1])
        first, second = self.fake.runs[0], self.fake.runs[1]
        self.assertGreater(len(first.message), 10000)
        self.assertLess(len(second.message), 400)                    # the brief is not sent again
        self.assertEqual(second.session, job.session)                # on the same session
        self.assertEqual(self.chat.store.meta(cid)["messages"], 1)   # a resume is not a new message

    def test_network_that_does_not_come_back_says_it_once(self):
        with mock.patch.object(chat, "NET_WAIT_MAX_S", 0.6), \
                mock.patch.object(chat.Chat, "_online", staticmethod(lambda a, timeout=4.0: False)):
            job, cid = self._ran("netdrop")
        self.assertEqual(job.state, "failed")
        evs = self.chat.store.events(cid)
        errs = [e for e in evs if e["t"] == "error"]
        self.assertEqual(len(errs), 1)                               # once, as the card, never also as text
        self.assertEqual(errs[0].get("kind"), "network")
        self.assertIn("Retry continues", errs[0]["hint"])
        # Retry now continues from the last finished step (A1); the brief is not sent again
        job2 = wait(self.chat.resume(cid), 20)
        self.assertEqual(job2.state, "done", job2.error)
        self.assertLess(len(self.fake.runs[-1].message), 400)
        self.assertTrue(self.fake.runs[-1].message.startswith("Continue from where you stopped. Last completed step: "
                                                              "edit_design → r03."))
        ev = [e for e in self.chat.store.events(cid) if e["t"] == "user"][-1]
        self.assertEqual(ev["resume"]["step"], "edit_design")
        self.assertFalse(ev["resume"].get("auto"))

    def test_stop_ends_the_wait(self):
        with mock.patch.object(chat, "NET_BACKOFF_S", (5.0,)), \
                mock.patch.object(chat.Chat, "_online", staticmethod(lambda a, timeout=4.0: False)):
            job = self.chat.send("netdrop\n" + BRIEF)
            t0 = time.time()
            while not job.waiting_net and time.time() - t0 < 10:
                time.sleep(0.05)
            pr = self.chat.progress(job)
            self.assertEqual(pr["waiting"]["kind"], "network")
            self.assertEqual(pr["waiting"]["text"], "Waiting for the network… resumes on its own")
            self.chat.stop(job.id)
            wait(job, 5)
        self.assertEqual(job.state, "stopped")

    def test_retry_before_any_call_sends_the_request_again(self):
        with mock.patch.object(chat, "NET_WAIT_MAX_S", 0.0):
            job, cid = self._ran("netdrop early")
        self.assertEqual(job.state, "failed")
        job2 = wait(self.chat.resume(cid), 20)
        self.assertEqual(job2.state, "done", job2.error)
        self.assertGreater(len(self.fake.runs[-1].message), 10000)    # nothing had run: the request itself


class LongJobs(Base):
    """The senior review of 1.0.0: a network wait that respawns the agent forever, a limit read as a drop, a stale
    "Running <tool>" line after a resume, and a Stop pressed while the next run starts."""
    DROP = "API Error: Can't reach the API server (ENOTFOUND)"

    def _job(self):
        job = chat.ChatJob("x", None, None)
        job.events += [{"t": "tool", "id": "a", "name": "edit_design"},
                       {"t": "result", "id": "a", "name": "edit_design", "ok": True, "text": '{"head": 3}'}]
        return job

    def test_resumes_are_capped_per_message_and_the_backoff_grows(self):
        job = self._job()
        resumes = 0
        with mock.patch.object(chat, "NET_BACKOFF_S", (0.05, 0.1, 0.15)), \
                mock.patch.object(chat.Chat, "_online", staticmethod(lambda a, timeout=4.0: True)):
            for _ in range(20):                       # each resumed run drops again at once
                job.error = self.DROP
                if not (self.chat._network_failed(job, "") and self.chat._wait_network(job, self.fake)):
                    break
                resumes += 1
        self.assertEqual(resumes, chat.NET_RESUMES_MAX)
        self.assertEqual(job.net_attempts, chat.NET_RESUMES_MAX)
        self.assertAlmostEqual(job.net_waited, 0.05 + 0.1 + 0.15 * 4, delta=0.01)   # never back to the first step

    def test_a_limit_is_not_read_as_a_network_drop(self):
        job = self._job()
        job.error = "You've hit your usage limit · resets 5pm"
        self.assertFalse(self.chat._network_failed(job, "retrying: Connection error."))
        job.error = None                                # nothing said: the stderr is the evidence
        self.assertTrue(self.chat._network_failed(job, "Connection error."))

    def test_no_stale_running_line_after_a_resume(self):
        job = self._job()
        job.call_started["c"] = time.time()             # a call of the run that dropped: it never answers
        job.tools["c"] = "get_job"
        job.error = self.DROP
        with mock.patch.object(chat, "NET_BACKOFF_S", (0.01,)), \
                mock.patch.object(chat.Chat, "_online", staticmethod(lambda a, timeout=4.0: True)):
            self.assertTrue(self.chat._wait_network(job, self.fake))
        self.assertIsNone(job.open_call())

    def test_stop_just_before_the_respawn_is_kept(self):
        real = chat.subprocess.Popen

        def late_stop(*a, **k):                         # Stop lands after the wait, before the new process exists
            for j in self.chat.jobs.values():
                j.stop_asked = True
            return real(*a, **k)
        with mock.patch.object(chat.subprocess, "Popen", late_stop):
            job = self.chat.send("slow")
            wait(job, 10)
        self.assertEqual(job.state, "stopped")


class Progress(Base):
    def test_the_live_block_says_tool_wait_and_recent(self):
        job = self.chat.send("slow")
        cid = job.conversation
        t0 = time.time()
        while job.state == "running" and job.live is None and time.time() - t0 < 10:
            time.sleep(0.05)
        # a tool call is running; the conversation's tool server writes what it waits on (form/progress.py)
        self.chat._events(job, [{"t": "tool", "id": "x1", "name": "get_project", "input": ""},
                                {"t": "result", "id": "x1", "name": "get_project", "ok": True, "text": "{}"},
                                {"t": "tool", "id": "x2", "name": "edit_design", "input": ""}])
        now = {"ts": time.time(), "pid": 0, "waiting": {"kind": "export", "text": "Exporting STEP and STL", "s": 41.0,
                                                         "limit": 412.0}, "step": None}
        (self.chat.store.dir(cid) / "now.json").write_text(json.dumps(now), encoding="utf-8")
        pr = self.chat.conversation(cid)["progress"]
        self.assertEqual(pr["tool"]["name"], "edit_design")
        self.assertEqual(pr["waiting"]["text"], "Exporting STEP and STL")
        self.assertEqual(pr["recent"][0]["name"], "get_project")
        line = chat.progress_line(pr)
        self.assertIn("edit_design", line)
        self.assertIn("Exporting STEP and STL", line)
        self.assertIn("of up to 412 s", line)
        self.chat.stop(job.id)
        wait(job, 5)

    def test_engine_side_now(self):
        tok = progress.kernel("export", "v12", 400.0)
        try:
            w = progress.now()["waiting"]
            self.assertEqual((w["kind"], w["text"], w["limit"]), ("export", "Exporting STEP and STL", 400.0))
            progress.feature({"kind": "feature_start", "feature": "pistons", "i": 9, "of": 12})
            w = progress.now()["waiting"]
            self.assertEqual(w["text"], "Building feature pistons")
            self.assertEqual((w["i"], w["of"]), (9, 12))
        finally:
            progress.kernel_done(tok)
        self.assertIsNone(progress.now()["waiting"])


class EndAgent(unittest.TestCase):
    """Stop ends the agent with what it started: on Windows its tool server and CAD worker went on running in the
    conversation's folder after Stop or after Form Studio quit (CI, WinError 32 deleting .conversations/<id>)."""

    def proc(self):
        p = mock.Mock(pid=4242)
        p.poll.return_value = None
        return p

    def test_windows_ends_the_whole_tree(self):
        p = self.proc()
        with mock.patch.object(chat.os, "name", "nt"), \
                mock.patch.object(chat.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            chat.end_agent(p)
        self.assertEqual(run.call_args[0][0], ["taskkill", "/T", "/F", "/PID", "4242"])
        p.terminate.assert_not_called()

    def test_windows_falls_back_to_the_process(self):
        p = self.proc()
        with mock.patch.object(chat.os, "name", "nt"), \
                mock.patch.object(chat.subprocess, "run", side_effect=OSError("no taskkill")):
            chat.end_agent(p)
        p.terminate.assert_called_once()

    def test_elsewhere_the_agent_closes_its_own(self):
        p = self.proc()
        with mock.patch.object(chat.os, "name", "posix"), mock.patch.object(chat.subprocess, "run") as run:
            chat.end_agent(p)
        run.assert_not_called()
        p.terminate.assert_called_once()

    def test_an_ended_agent_is_left_alone(self):
        p = self.proc()
        p.poll.return_value = 0
        with mock.patch.object(chat.subprocess, "run") as run:
            chat.end_agent(p)
        run.assert_not_called()
        p.terminate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
