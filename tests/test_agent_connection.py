"""Connecting an agent and the first messages, the way a new user meets them (bug-fix pass 1.0.4).

A stand-in Gemini CLI (a small script written here) behaves the way Gemini CLI 0.68.0 was seen to: it reads the prompt
on stdin, refuses a folder that is not trusted (exit 55), refuses a bad key in its result event, and answers --resume
of a session it never saved with "No previous sessions found" (exit 42). Form Studio's real Gemini adapter, chat and
Test connection run it. No model, no network."""
import json
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import chat, connect, setup  # noqa: E402
from form.agents import ADAPTERS  # noqa: E402
from form.agents.base import RESUME_FAILED, Adapter, own_group, stop_tree  # noqa: E402
from form.agents.claude import Claude  # noqa: E402
from form.agents.codex import Codex  # noqa: E402
from form.agents.gemini import Gemini  # noqa: E402
from form.agents.providers import ollama_url  # noqa: E402

sys.path.insert(0, str(ROOT / "tests"))
from test_conversations import wait  # noqa: E402

BAD_KEY = ('[API Error: {"error":{"message":"{\\n  \\"error\\": {\\n    \\"code\\": 400,\\n    \\"message\\": \\"API key not '
           'valid. Please pass a valid API key.\\",\\n    \\"status\\": \\"INVALID_ARGUMENT\\",\\n    \\"details\\": [{\\"reason\\": '
           '\\"API_KEY_INVALID\\"}]}}","code":400,"status":""}}]')

STUB = textwrap.dedent('''\
    import json, os, sys, uuid
    from pathlib import Path
    state = Path(os.environ["STUB_STATE"])
    mode = (state / "mode").read_text().strip()
    (state / "argv.json").write_text(json.dumps(sys.argv[1:]))
    if os.environ.get("GEMINI_CLI_TRUST_WORKSPACE") != "true":
        sys.stderr.write("Gemini CLI is not running in a trusted directory. To proceed, either use `--skip-trust`, "
                         "set the `GEMINI_CLI_TRUST_WORKSPACE=true` environment variable, or trust this directory in "
                         "interactive mode\\n")
        sys.exit(55)
    prompt = sys.stdin.read()
    (state / "stdin.txt").write_text(prompt, encoding="utf-8")
    if not prompt.strip():
        sys.stderr.write("No input provided via stdin.\\n")
        sys.exit(1)
    saved = state / "sessions.txt"
    known = saved.read_text().split() if saved.exists() else []
    args = sys.argv[1:]
    sid = args[args.index("--resume") + 1] if "--resume" in args else None
    if sid and sid not in known:
        sys.stderr.write("Error resuming session: No previous sessions found for this project.\\n")
        sys.exit(42)
    sid = sid or uuid.uuid4().hex
    print(json.dumps({"type": "init", "session_id": sid, "model": "gemini-x"}), flush=True)
    if mode == "badkey":
        print(json.dumps({"type": "result", "status": "error", "error": {"type": "unknown", "message": BAD}}), flush=True)
        sys.exit(1)
    print(json.dumps({"type": "message", "role": "assistant", "content": "OK"}), flush=True)
    print(json.dumps({"type": "result", "status": "success"}), flush=True)
    saved.write_text(" ".join(known + [sid]))
''').replace("BAD", repr(BAD_KEY))


@unittest.skipIf(os.name == "nt", "the stand-in CLI is a POSIX script")
class StandIn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state = self.root / "state"
        self.state.mkdir()
        self.exe = self.root / "gemini"
        self.exe.write_text(f"#!{sys.executable}\n" + STUB, encoding="utf-8")
        self.exe.chmod(0o755)
        self.mode("ok")
        env = {k: v for k, v in os.environ.items() if k != "GEMINI_CLI_TRUST_WORKSPACE"}
        env["STUB_STATE"] = str(self.state)
        self.env = mock.patch.dict(os.environ, env, clear=True)
        self.env.start()
        connect._AUTH_FAILED.clear()

    def tearDown(self):
        self.env.stop()
        connect._AUTH_FAILED.clear()
        self.tmp.cleanup()

    def mode(self, m: str) -> None:
        (self.state / "mode").write_text(m)


class TestConnection(StandIn):
    """CHAT-01, CHAT-02: Test connection gives the CLI its prompt on stdin, with the folder trusted."""

    def test_the_prompt_reaches_the_cli_and_it_answers(self):
        g = ADAPTERS["gemini"]
        exe = str(self.exe)
        with mock.patch.object(type(g), "executable", lambda _self, cfg: exe):
            j = connect.TestJob({}, "gemini")
            j.run()
        self.assertTrue(j.ok, j.public())
        self.assertEqual(j.reply, "OK")
        self.assertIn(connect.TestJob.PROMPT, (self.state / "stdin.txt").read_text(encoding="utf-8"))

    def test_a_refused_key_is_a_sign_in_problem(self):
        self.mode("badkey")
        g = ADAPTERS["gemini"]
        exe = str(self.exe)
        with mock.patch.object(type(g), "executable", lambda _self, cfg: exe):
            j = connect.TestJob({}, "gemini")
            j.run()
        self.assertFalse(j.ok)
        self.assertIn("The Gemini API key is not valid.", j.hint)
        self.assertIsNotNone(connect.auth_failed("gemini"))


class GeminiChat(StandIn):
    """CHAT-02, CHAT-03, CHAT-06, CHAT-10 through the chat itself."""

    def setUp(self):
        super().setUp()
        self.data = self.root / "data"
        self.data.mkdir()
        exe = str(self.exe)

        class G(Gemini):
            def executable(self, cfg):
                return exe

            def models(self, cfg, exe):
                return [{"id": "default", "label": "Default", "note": ""}]

        self.cfg = {"chat": {"agent": "gemini", "model": "default", "effort": ""}, "_path": str(self.root / "s.toml")}
        self.chat = chat.Chat(self.cfg, self.data, "/nonexistent/form-mcp", adapters={"gemini": G()})

    def tearDown(self):
        for j in self.chat.running():
            self.chat.stop(j.id)
            wait(j, 5)
        super().tearDown()

    def test_bad_key_then_fixed_key_goes_through(self):
        self.mode("badkey")
        job = wait(self.chat.send("hi", ask=False), 60)
        self.assertEqual(job.state, "failed")
        err = next(e for e in self.chat.conversation(job.conversation)["items"] if e["t"] == "error")
        self.assertEqual(err["text"], "The Gemini API key is not valid.")          # not the nested JSON
        self.assertEqual((err.get("kind"), err.get("agent")), ("signin", "gemini"))   # the card's Sign in button
        self.assertIsNotNone(connect.auth_failed("gemini"))        # reported in the end event, noted all the same
        self.assertFalse(self.chat.store.meta(job.conversation).get("session"))      # never saved by the CLI: dropped
        self.mode("ok")
        job2 = wait(self.chat.send("hi again", job.conversation, ask=False), 60)
        self.assertEqual(job2.state, "done", job2.error)
        self.assertNotIn("--resume", json.loads((self.state / "argv.json").read_text()))
        self.assertIsNone(connect.auth_failed("gemini"))           # it answered: signed in after all

    def test_a_session_the_cli_lost_is_dropped_and_the_message_goes_through(self):
        job = wait(self.chat.send("hi", ask=False), 60)
        self.assertEqual(job.state, "done", job.error)
        (self.state / "sessions.txt").write_text("")               # Gemini CLI no longer has it
        job2 = wait(self.chat.send("and again", job.conversation, ask=False), 60)
        self.assertEqual(job2.state, "done", job2.error)


class Texts(unittest.TestCase):
    """What the CLIs were seen to print, read in plain words."""

    def test_gemini_resume_failure_is_recognised(self):
        self.assertTrue(Gemini().resume_failed("Error resuming session: No previous sessions found for this project.", []))
        self.assertIn("no previous sessions", RESUME_FAILED)

    def test_gemini_runs_with_the_folder_trusted(self):
        self.assertEqual(Gemini().run_env(None), {"GEMINI_CLI_TRUST_WORKSPACE": "true"})
        t = Gemini().explain("Gemini CLI is not running in a trusted directory. To proceed, either use `--skip-trust`")
        self.assertIn("not trusted", t["message"])

    def test_claude_not_logged_in(self):
        k = Claude().explain("Not logged in · Please run /login")
        self.assertEqual(k["kind"], "signin")
        self.assertNotIn("/login", k["message"] + k["hint"])
        self.assertIsNone(Claude().explain("Some other failure"))

    def test_codex_401(self):
        k = Codex().explain("unexpected status 401 Unauthorized: Missing bearer or basic authentication in header, "
                            "url: https://api.openai.com/v1/responses")
        self.assertEqual(k["kind"], "signin")
        self.assertIn("CODEX_API_KEY", k["hint"])

    def test_sign_in_hints_name_a_place_that_exists(self):
        for ad in (Gemini(), ADAPTERS["antigravity"]):
            for text in ("Please set an Auth method", "Not logged into Antigravity"):
                k = ad.explain(text)
                if k:
                    self.assertNotIn("Connect card in chat", k["hint"])
                    self.assertNotIn("in a terminal and sign in", k["hint"])


class CodexKey(unittest.TestCase):
    """CHAT-05: `codex exec` reads CODEX_API_KEY, not OPENAI_API_KEY (Codex 0.164.0)."""

    def test_openai_key_alone_is_not_signed_in(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(os.environ, {"CODEX_HOME": d, "OPENAI_API_KEY": "sk-x"}, clear=False):
            os.environ.pop("CODEX_API_KEY", None)
            self.assertIs(Codex().signin({}, "/x/codex")["signed_in"], False)
            with mock.patch.dict(os.environ, {"CODEX_API_KEY": "sk-y"}):
                self.assertIs(Codex().signin({}, "/x/codex")["signed_in"], True)


class Fallback(unittest.TestCase):
    """CHAT-12: a stand-in agent does not inherit the configured agent's model and effort."""

    def test_model_and_effort_are_dropped_when_another_agent_stands_in(self):
        st = [{"id": "claude", "available": False, "models": [{"id": "opus"}], "efforts": ["xhigh"]},
              {"id": "codex", "available": True, "models": [{"id": "default"}, {"id": "gpt-5"}], "efforts": ["low", "high"]}]
        cfg = {"chat": {"agent": "claude", "model": "opus", "effort": "xhigh"}}
        d = chat.defaults(cfg, st)
        self.assertEqual(d, {"agent": "codex", "model": "default", "effort": ""})
        cfg = {"chat": {"agent": "claude", "model": "gpt-5", "effort": "high"}}
        self.assertEqual(chat.defaults(cfg, st), {"agent": "codex", "model": "gpt-5", "effort": "high"})
        st[0]["available"] = True                                   # the configured agent is there: kept as chosen
        cfg = {"chat": {"agent": "claude", "model": "opus", "effort": "xhigh"}}
        self.assertEqual(chat.defaults(cfg, st), {"agent": "claude", "model": "opus", "effort": "xhigh"})


class Ollama(unittest.TestCase):
    """CHAT-11: OLLAMA_HOST read the way Ollama reads it."""

    def test_table(self):
        for host, url in (("0.0.0.0", "http://127.0.0.1:11434"), (":11434", "http://127.0.0.1:11434"),
                          ("0.0.0.0:8080", "http://127.0.0.1:8080"), ("box.lan", "http://box.lan:11434"),
                          ("http://box.lan", "http://box.lan:80"), ("https://o.example.com", "https://o.example.com:443"),
                          ("http://h:1234/", "http://h:1234"), ("[::]:11434", "http://127.0.0.1:11434")):
            self.assertEqual(ollama_url(host), url, host)


@unittest.skipIf(os.name == "nt", "process groups are POSIX; Windows uses taskkill /T")
class StopTree(unittest.TestCase):
    """CHAT-08: Stop ends the CLI and what it started, not only the first process."""

    def test_children_end_too(self):
        import subprocess
        import time
        with tempfile.TemporaryDirectory() as d:
            pidf = Path(d) / "child.pid"
            code = ("import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                    f"open({str(pidf)!r}, 'w').write(str(p.pid)); time.sleep(60)")
            proc = subprocess.Popen([sys.executable, "-c", code], **own_group())
            t0 = time.time()
            while not pidf.exists() and time.time() - t0 < 20:
                time.sleep(0.05)
            child = int(pidf.read_text())
            stop_tree(proc, grace=3)
            self.assertIsNotNone(proc.poll())
            t0 = time.time()
            alive = True
            while alive and time.time() - t0 < 5:
                try:
                    os.kill(child, 0)
                    time.sleep(0.05)
                except ProcessLookupError:
                    alive = False
            self.assertFalse(alive, "the CLI's child process outlived Stop")

    def test_a_stand_in_is_asked_to_terminate(self):
        class C:
            stopped = False

            def terminate(self):
                self.stopped = True
        c = C()
        stop_tree(c)
        self.assertTrue(c.stopped)


class ConfigFiles(unittest.TestCase):
    """CHAT-13: MCP config files the way editors save them."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def f(self, name, data: bytes) -> Path:
        p = self.dir / name
        p.write_bytes(data)
        return p

    def test_bom_utf16_and_blank(self):
        doc = {"mcpServers": {"form": {"command": "/x/form-mcp"}}}
        self.assertEqual(setup._json_load(self.f("a.json", b"\xef\xbb\xbf" + json.dumps(doc).encode())), doc)
        self.assertEqual(setup._json_load(self.f("b.json", json.dumps(doc).encode("utf-16"))), doc)
        self.assertEqual(setup._json_load(self.f("c.json", b"  \n")), {})
        self.assertEqual(setup._json_command(self.dir / "a.json"), "/x/form-mcp")

    def test_comments_are_read_and_never_lost(self):
        text = '{\n  // my servers\n  "servers": {\n    "form": {"command": "/x/form-mcp", "args": ["a//b"]}, /* old */\n  },\n}\n'
        p = self.f("mcp.json", text.encode())
        self.assertEqual(setup._json_command(p, "servers"), "/x/form-mcp")
        with self.assertRaises(RuntimeError) as cm:
            setup._json_register(p, "servers")()
        self.assertIn("comments", str(cm.exception))
        with self.assertRaises(RuntimeError):
            setup._json_unregister(p, "servers")
        self.assertEqual(p.read_text(), text)                      # untouched

    def test_a_url_entry_is_registered(self):
        p = self.f("u.json", json.dumps({"mcpServers": {"form": {"url": "http://127.0.0.1:8000/mcp"}}}).encode())
        c = setup.JsonClient("x", "X", [p], True)
        with mock.patch.object(setup, "json_clients", lambda: [c]):
            it = setup._json_item(c, "/x/form-mcp")
        self.assertEqual(it.status, "ok", it.detail)

    def test_unregister_runs_the_cli_by_its_full_path(self):
        seen = []
        with mock.patch.object(setup, "json_client", lambda iid: None), \
                mock.patch.object(setup.shutil, "which", lambda n: r"C:\npm\codex.cmd" if n == "codex" else None), \
                mock.patch.object(setup, "_run", lambda cmd, timeout=30: (seen.append(cmd), (0, ""))[1]):
            setup.unregister("agent.codex")
        self.assertEqual(seen[0][0], r"C:\npm\codex.cmd")


class ApiFailure(unittest.TestCase):
    """CHAT-07: an API agent's failed run does not make its model the provider's last used."""

    def test_failed_run_is_not_remembered(self):
        class Inline(Adapter):
            id, label, inline, kind = "prov", "Provider", True, "api"

            def executable(self, cfg):
                return "http://127.0.0.1:9/v1"

            def status(self, cfg):
                return {"id": "prov", "label": "Provider", "available": True, "cli": None, "models": [], "efforts": []}

            def execute(self, run, cfg, emit, control):
                emit([{"t": "session", "session": "s1"}, {"t": "start", "model": run.model, "session": "s1"}])
                emit([{"t": "end", "cost_usd": None, "turns": 1, "session": "s1", "error": None, "failed": True,
                       "model": run.model}])
                control.returncode = 1
                return {"message": "The model was not found.", "hint": ""}

            def resume_failed(self, stderr, events):
                return False

        with tempfile.TemporaryDirectory() as d:
            data = Path(d) / "data"
            data.mkdir()
            cfg = {"chat": {"agent": "prov", "model": "broken-model", "effort": ""}, "_path": str(Path(d) / "s.toml")}
            c = chat.Chat(cfg, data, "/nonexistent/form-mcp", adapters={"prov": Inline()})
            job = wait(c.send("hi", model="broken-model", ask=False), 60)
            self.assertEqual(job.state, "failed")
            self.assertNotIn("broken-model", c.recent.list("prov"))


if __name__ == "__main__":
    unittest.main()
