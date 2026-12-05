"""A long request is not a hang (user report 2026-12-05: "a prompt timed out after 5 min; no visible thinking, so I
can't tell if it hangs").

- the silence an agent may keep is a setting (Settings › Agents › Stop a silent agent after, [chat] quiet_limit_s,
  20 minutes by default, 0 = never) instead of a fixed 5 minutes for Antigravity CLI and 5 minutes of socket silence
  for an API or local model (LM Studio);
- it adapts: any output starts the count again (stdout, stderr, an API agent's events), and a run that already came
  back from a long silence gets up to twice that, at most three times the limit;
- the live block says how long nothing has come and how long Form Studio waits ("quiet 3 min 10 s of up to 20 min");
- reaching it is said plainly, with how to continue and where to give it more time.
"""
import http.server
import socket
import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import chat, config, config_edit  # noqa: E402
from form.agents import api, providers  # noqa: E402
from form.agents.antigravity import AntigravityParser  # noqa: E402
from form.agents.base import Run  # noqa: E402


class Allowance(unittest.TestCase):
    def test_generous_and_adaptive(self):
        a = chat.quiet_allowance
        self.assertEqual(config.DEFAULTS["chat"]["quiet_limit_s"], 1200, "20 minutes by default, not 5")
        self.assertEqual(chat.QUIET_LIMIT_S, 1200)
        self.assertEqual(a(1200, 0), 1200)
        self.assertEqual(a(1200, 900), 1800, "a model that already thought 15 minutes gets 30")
        self.assertEqual(a(1200, 5000), 3600, "at most three times the limit")
        self.assertIsNone(a(0, 100), "0: never stopped")
        self.assertIsNone(a(None))

    def test_any_sign_of_life_restarts_the_count(self):
        j = chat.ChatJob("x", None, None)
        j.last_line = time.time() - 30
        j.touch()
        self.assertLess(time.time() - j.last_line, 1)
        self.assertGreaterEqual(j.longest_quiet, 29.5, "the silence it came back from is remembered")
        j.last_line = time.time() - 5
        j.touch()
        self.assertGreaterEqual(j.longest_quiet, 29.5, "the longest one")

    def test_stderr_lines_count(self):
        class P:
            stderr = iter(["MCP server starting\n", "still here\n"])
        j = chat.ChatJob("x", None, None)
        j.last_line = time.time() - 40
        buf = []
        chat._drain(P(), buf, j)
        self.assertEqual(buf, ["MCP server starting\n", "still here\n"])
        self.assertLess(time.time() - j.last_line, 1)

    def test_the_setting(self):
        row = config_edit.SCHEMA["chat.quiet_limit_s"]
        self.assertEqual((row["tab"], row["min"]), ("chat", 0))
        self.assertEqual(config_edit.where("chat.quiet_limit_s"), "Settings › Agents › Stop a silent agent after")
        c = chat.Chat({"chat": {"quiet_limit_s": 90}}, Path(__file__).parent, "/nonexistent", adapters={})
        self.assertEqual(c._quiet_limit(), 90)
        c.cfg["chat"]["quiet_limit_s"] = "nonsense"
        self.assertEqual(c._quiet_limit(), chat.QUIET_LIMIT_S)
        self.assertEqual(Run(message="x").quiet_limit_s, 1200)


class Shown(unittest.TestCase):
    def chat(self):
        return chat.Chat({"chat": {}}, Path(__file__).parent, "/nonexistent", adapters={})

    def test_progress_says_how_long_nothing_has_come(self):
        c, j = self.chat(), chat.ChatJob("x", None, None)
        self.assertNotIn("quiet", c.progress(j), "nothing to say while it shows life")
        j.last_line, j.quiet_limit = time.time() - 190, 1200.0
        pr = c.progress(j)
        self.assertEqual(pr["quiet"], {"s": 190, "limit": 1200})
        self.assertIn("quiet 190 s of up to 1200 s", chat.progress_line(pr))
        j.quiet_limit = None                              # an agent Form Studio never stops: no "up to"
        self.assertEqual(c.progress(j)["quiet"], {"s": 190})
        j.call_started["c1"], j.tools["c1"] = time.time() - 190, "edit_design"
        self.assertNotIn("quiet", c.progress(j), "a tool that runs is not a silence (its own time is shown)")

    def test_the_stop_says_what_happened_and_how_to_continue(self):
        card = chat.stall_card("Antigravity CLI (Google)", 1200)
        self.assertIn("sent nothing for 20 minutes while no tool was running", card["message"])
        self.assertIn("what it did before is kept", card["message"])
        self.assertIn("Retry", card["hint"])
        self.assertIn("Settings › Agents › Stop a silent agent after", card["hint"])

    def test_the_live_block_shows_it(self):
        qml = (ROOT / "form" / "app" / "qml" / "Form" / "Talk.qml").read_text(encoding="utf-8")
        self.assertIn("function quietSay()", qml)
        self.assertIn('"quiet " + talk.secs(q.s)', qml)
        self.assertIn("is still thinking…", qml)

    def test_antigravity_thinking_steps_are_shown_alive(self):
        p = AntigravityParser(stall_s=60)
        evs = p.feed('{"event": "step_update", "step_update": {"step_index": 1, "state": "ACTIVE", '
                     '"step_type": "planner_response", "thinking_delta": "considering the bracket"}}')
        self.assertEqual(evs[0]["live"]["kind"], "thinking")
        self.assertEqual(evs[0]["live"]["chars"], len("considering the bracket"))
        self.assertEqual(evs[0]["live"]["text"], "", "never the model's thoughts as text")


class SilentServer(http.server.BaseHTTPRequestHandler):
    """A local model server that reads a long request and sends nothing (prompt processing on a slow computer)."""

    def do_POST(self):
        self.rfile.read(int(self.headers.get("content-length") or 0))
        time.sleep(3)

    def log_message(self, *a):
        pass


class ApiModelSilence(unittest.TestCase):
    def setUp(self):
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), SilentServer)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.p = providers.get("lmstudio")

    def test_a_silent_local_model_is_said_as_silence_not_as_unreachable(self):
        url = f"http://127.0.0.1:{self.srv.server_address[1]}/v1/chat/completions"
        with self.assertRaises(providers.ProviderError) as cm:
            list(providers.stream(self.p, url, None, {"model": "m", "messages": []}, timeout=0.5))
        e = cm.exception
        self.assertTrue(e.silent)
        self.assertIn("LM Studio sent nothing for 0.5 seconds", str(e))
        self.assertNotIn("could not be reached", str(e))
        self.assertIn("A local model can need longer", e.hint)
        self.assertIn("Stop a silent agent after", e.hint)
        said = api.explain(self.p, e, "m")
        self.assertEqual((said["message"], said["hint"]), (str(e), e.hint))

    def test_an_unreachable_server_is_still_said_so(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        with self.assertRaises(providers.ProviderError) as cm:
            list(providers.stream(self.p, f"http://127.0.0.1:{port}/v1/chat/completions", None, {}, timeout=5))
        self.assertFalse(cm.exception.silent)
        self.assertIn("could not be reached", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
