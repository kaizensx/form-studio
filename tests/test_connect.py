"""Connecting an agent (form/connect.py, form/setup.py): app registration in a temp HOME, the install links, the
sign-in terminal per OS (mocked: no window opens), and which agent the chat's connect card recommends."""
import base64
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, unquote, urlparse

from form import connect, setup


class TempHome(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="form-connect-home-"))
        self.addCleanup(shutil.rmtree, self.home, True)
        p = mock.patch.object(setup, "HOME", self.home)
        p.start()
        self.addCleanup(p.stop)
        # on Windows VS Code's and Claude Desktop's configs are under %APPDATA%, not HOME: the real ones were read
        # (a runner's VS Code showed as "repair") and "Add to all" would have written there
        e = mock.patch.dict(os.environ, {"APPDATA": str(self.home / "AppData" / "Roaming"),
                                         "LOCALAPPDATA": str(self.home / "AppData" / "Local")})
        e.start()
        self.addCleanup(e.stop)
        self.exe = self.home / "FORM"
        self.exe.write_text("")
        for target in ("mcp_command",):
            q = mock.patch.object(setup, target, return_value=str(self.exe))
            q.start()
            self.addCleanup(q.stop)
        q = mock.patch.object(setup, "mcp_args", return_value=[])
        q.start()
        self.addCleanup(q.stop)

    def write(self, path: Path, data: dict):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def read(self, path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))


class Antigravity(TempHome):
    def client(self):
        return setup.json_client("agent.antigravity")

    def test_paths_and_detection(self):
        ag = setup.antigravity_paths()
        self.assertEqual(ag[0], self.home / ".gemini" / "config" / "mcp_config.json")
        self.assertEqual(ag[1], self.home / ".gemini" / "antigravity" / "mcp_config.json")
        with mock.patch.object(setup, "_app_installed", return_value=False):
            self.assertFalse(self.client().present)
            (self.home / ".gemini" / "config").mkdir(parents=True)
            self.assertTrue(self.client().present)

    def test_merge_keeps_other_servers_and_keys(self):
        path = setup.antigravity_paths()[0]
        self.write(path, {"mcpServers": {"github": {"serverUrl": "https://x.example/mcp"}}, "other": 1})
        it = setup._json_item(self.client(), str(self.exe))
        self.assertEqual(it.status, "missing")
        it.fix.action()
        d = self.read(path)
        self.assertEqual(d["mcpServers"]["github"], {"serverUrl": "https://x.example/mcp"})
        self.assertEqual(d["mcpServers"]["form"], {"command": str(self.exe)})
        self.assertEqual(d["other"], 1)
        self.assertTrue(list(path.parent.glob("mcp_config.json.bak-form-*")))
        self.assertEqual(setup._json_item(self.client(), str(self.exe)).status, "ok")

    def test_legacy_file_is_written_too_when_it_exists(self):
        new, old = setup.antigravity_paths()
        self.write(old, {"mcpServers": {"x": {"command": "x"}}})
        setup._json_item(self.client(), str(self.exe)).fix.action()
        self.assertIn("form", self.read(new)["mcpServers"])
        self.assertEqual(set(self.read(old)["mcpServers"]), {"x", "form"})

    def test_stale_path_is_repaired(self):
        path = setup.antigravity_paths()[0]
        self.write(path, {"mcpServers": {"form": {"command": str(self.home / "gone" / "FORM")}, "y": {"command": "y"}}})
        it = setup._json_item(self.client(), str(self.exe))
        self.assertEqual(it.status, "warn")
        self.assertIn("no longer exists", it.detail)
        it.fix.action()
        self.assertEqual(self.read(path)["mcpServers"]["form"]["command"], str(self.exe))
        self.assertIn("y", self.read(path)["mcpServers"])

    def test_unregister_keeps_others(self):
        path = setup.antigravity_paths()[0]
        self.write(path, {"mcpServers": {"form": {"command": str(self.exe)}, "y": {"command": "y"}}})
        msg = setup.unregister("agent.antigravity")
        self.assertIn("removed", msg)
        self.assertEqual(self.read(path)["mcpServers"], {"y": {"command": "y"}})
        self.assertIn("not", setup.unregister("agent.antigravity"))

    def test_invalid_json_is_not_touched(self):
        path = setup.antigravity_paths()[0]
        path.parent.mkdir(parents=True)
        path.write_text("{ // comment\n}", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            setup._json_item(self.client(), str(self.exe)).fix.action()
        self.assertEqual(path.read_text(encoding="utf-8"), "{ // comment\n}")


class OtherJsonApps(TempHome):
    def test_cursor_and_vscode_formats(self):
        cur = setup.json_client("agent.cursor")
        setup._json_item(cur, str(self.exe)).fix.action()
        self.assertEqual(self.read(self.home / ".cursor" / "mcp.json")["mcpServers"]["form"], {"command": str(self.exe)})
        vs = setup.json_client("agent.vscode")
        self.assertEqual(vs.key, "servers")
        setup._json_item(vs, str(self.exe)).fix.action()
        self.assertEqual(self.read(vs.paths[0])["servers"]["form"], {"type": "stdio", "command": str(self.exe)})

    def test_agent_items_list_only_present_apps(self):
        with mock.patch.object(setup, "_app_installed", return_value=False), mock.patch.object(setup.shutil, "which", return_value=None):
            self.assertEqual([i.id for i in setup.agent_items()], [])
            (self.home / ".codeium" / "windsurf").mkdir(parents=True)
            self.assertEqual([i.id for i in setup.agent_items()], ["agent.windsurf"])

    def test_unknown_app(self):
        with self.assertRaises(ValueError):
            setup.unregister("agent.nope")


class Links(unittest.TestCase):
    def test_cursor_deeplink(self):
        entry = {"command": "/Applications/Form Studio.app/Contents/MacOS/FORM", "args": ["-m", "form.mcp_server"]}
        u = setup.cursor_deeplink("form", entry)
        self.assertTrue(u.startswith("cursor://anysphere.cursor-deeplink/mcp/install?name=form&config="))
        q = parse_qs(urlparse(u).query)
        self.assertEqual(json.loads(base64.b64decode(q["config"][0])), entry)     # server object only, no wrapper

    def test_vscode_deeplink(self):
        u = setup.vscode_deeplink("form", {"type": "stdio", "command": "C:\\FORM\\FORM.exe"})
        self.assertTrue(u.startswith("vscode:mcp/install?"))
        self.assertEqual(json.loads(unquote(u.split("?", 1)[1])),
                         {"name": "form", "type": "stdio", "command": "C:\\FORM\\FORM.exe"})


class Terminal(unittest.TestCase):
    def test_windows_new_console(self):
        cmd, flags = connect.terminal_command([r"C:\Users\A B\AppData\Roaming\npm\gemini.cmd"], "win32")
        self.assertEqual(flags, connect.CREATE_NEW_CONSOLE)
        self.assertEqual(cmd, r'cmd.exe /k "C:\Users\A B\AppData\Roaming\npm\gemini.cmd"')
        from form import _quiet
        self.assertEqual(_quiet.flags(flags), flags)            # the quiet patch leaves an asked-for console alone

    def test_macos_terminal(self):
        cmd, flags = connect.terminal_command(["/opt/x y/codex", "login"], "darwin")
        self.assertEqual(cmd[0], "osascript")
        self.assertIn('do script "\'/opt/x y/codex\' login"', cmd[2])
        self.assertIn("activate", cmd[4])
        self.assertEqual(flags, 0)

    def test_linux_first_terminal_found(self):
        have = {"gnome-terminal": "/usr/bin/gnome-terminal"}
        cmd, _ = connect.terminal_command(["/usr/bin/claude", "auth", "login"], "linux", which=have.get)
        self.assertEqual(cmd[:3], ["/usr/bin/gnome-terminal", "--wait", "--"])
        self.assertEqual(cmd[3:5], ["sh", "-c"])
        self.assertTrue(cmd[5].startswith("/usr/bin/claude auth login;"))
        self.assertIsNone(connect.terminal_command(["x"], "linux", which=lambda n: None))

    def test_open_signin_uses_mocked_popen(self):
        calls = []

        class P:
            def poll(self):
                return None

        def popen(cmd, **kw):
            calls.append((cmd, kw))
            return P()
        from form.agents import ADAPTERS
        with mock.patch.object(ADAPTERS["codex"], "executable", return_value="/bin/codex"), \
                mock.patch.dict(os.environ, {"FORM_INSTALL_FAKE": ""}):
            r = connect.open_signin("codex", {}, popen=popen, platform="win32")
        self.assertTrue(r["opened"])
        self.assertEqual(calls[0][0], "cmd.exe /k /bin/codex login")
        self.assertEqual(calls[0][1]["creationflags"], connect.CREATE_NEW_CONSOLE)
        for k in ("stdin", "stdout", "stderr"):          # the new console is the window's input and output
            self.assertNotIn(k, calls[0][1])
        self.assertTrue(connect.window_open("codex"))
        connect._WINDOWS.clear()
        calls.clear()
        with mock.patch.object(ADAPTERS["codex"], "executable", return_value="/bin/codex"), \
                mock.patch.dict(os.environ, {"FORM_INSTALL_FAKE": ""}):
            connect.open_signin("codex", {}, popen=popen, platform="darwin")
        self.assertIs(calls[0][1]["stdout"], subprocess.DEVNULL)  # osascript's own output is not needed
        connect._WINDOWS.clear()

    def test_login_commands(self):
        self.assertEqual(connect.login_argv("gemini", "g"), ["g"])
        self.assertEqual(connect.login_argv("codex", "c"), ["c", "login"])
        self.assertEqual(connect.login_argv("claude", "c"), ["c", "auth", "login"])
        self.assertEqual(connect.login_argv("cursor", "c"), ["c", "login"])
        with self.assertRaises(ValueError):
            connect.open_signin("nope", {})


class Recommend(unittest.TestCase):
    def row(self, i, installed, signed=None, state="ready", runnable=True, local=False):
        return {"id": i, "installed": installed, "signed_in": signed, "state": state, "local": local,
                "install": {"runnable": runnable}}

    def test_order(self):
        rows = [self.row("claude", False, state="install"), self.row("gemini", True, False, "signin"),
                self.row("ollama", False, local=True, state="local")]
        self.assertEqual(connect.recommend(rows), "gemini")
        rows.append(self.row("codex", True, True))
        self.assertEqual(connect.recommend(rows), "codex")
        self.assertEqual(connect.recommend([rows[0], rows[2]]), "claude")
        self.assertEqual(connect.recommend([self.row("claude", False, state="install", runnable=False), rows[2]]), "claude")
        self.assertEqual(connect.recommend([rows[2]]), "ollama")

    def test_default_wins_a_tie(self):
        rows = [self.row("claude", True, True), self.row("gemini", True, True)]
        self.assertEqual(connect.recommend(rows, "gemini"), "gemini")


class TestRun(unittest.TestCase):
    def test_reply_is_ok_and_error_is_shown(self):
        from form.agents import ADAPTERS
        ad = ADAPTERS["gemini"]
        out = "\n".join(json.dumps(e) for e in ({"type": "init", "session_id": "s"},
                                                 {"type": "message", "role": "assistant", "content": "OK"},
                                                 {"type": "result", "status": "success"}))

        class P:
            returncode = 0

            def communicate(self, input=None, timeout=None):
                return out, ""

        with mock.patch.object(ad, "executable", return_value="/bin/gemini"):
            j = connect.TestJob({}, "gemini", popen=lambda *a, **k: P())
            j.run()
        self.assertTrue(j.ok, j.public())
        self.assertEqual(j.reply, "OK")

        class Bad(P):
            returncode = 41

            def communicate(self, input=None, timeout=None):
                return "", "Please set an Auth method in your settings.json"

        with mock.patch.object(ad, "executable", return_value="/bin/gemini"):
            j = connect.TestJob({}, "gemini", popen=lambda *a, **k: Bad())
            j.run()
        self.assertFalse(j.ok)
        self.assertIn("Auth method", j.error)


class SigninThatFails(unittest.TestCase):
    """A user with Google AI Pro: Gemini's row said "signed in" (an API key was stored) while Gemini CLI answered "not
    signed in", so Settings hid Sign in and the chat showed no Connect card. A failed run now counts."""

    def tearDown(self):
        connect._AUTH_FAILED.clear()

    def test_a_failed_sign_in_shows_sign_in_until_it_answers(self):
        from form.agents import ADAPTERS
        g = ADAPTERS["gemini"]
        why = g.explain("Please set an Auth method in your settings.json or GEMINI_API_KEY")
        self.assertEqual(why["kind"], "signin")
        q = g.explain("[API Error: RESOURCE_EXHAUSTED quota exceeded for this key]")
        self.assertIn("AI Pro plan does not add to it", q["hint"])
        self.assertIn("Antigravity CLI", q["hint"])
        connect.note_auth_failed("gemini", why["message"])
        with mock.patch.object(type(g), "executable", lambda self, cfg: "/usr/bin/gemini"), \
                mock.patch.object(type(g), "signin", lambda self, cfg, exe: {"signed_in": True, "how": "a key is stored"}), \
                mock.patch.object(type(g), "models", lambda self, cfg, exe: [{"id": "default", "label": "Default"}]):
            st = g.status({})
            self.assertFalse(st["available"])                       # the chat shows its Connect card
            self.assertFalse(st["signin"]["signed_in"])
            row = next(r for r in connect.chat_rows({}) if r["id"] == "gemini")
            self.assertEqual((row["state"], row["action"]["kind"]), ("signin", "signin"))
            connect.clear_auth("gemini")                            # a reply (a chat run or Test) clears it
            self.assertTrue(g.status({})["available"])


class RemoveAnAgent(unittest.TestCase):
    """A user asked how to remove agent apps setup installed. Form Studio never uninstalls another installer's
    program; each agent row says how, from where the program is."""

    def test_the_command_follows_the_installer(self):
        from form.installer import uninstall_hint as u
        self.assertEqual(u("gemini", "C:/Users/x/AppData/Roaming/npm/gemini.cmd", "win32"),
                         {"commands": ["npm uninstall -g @google/gemini-cli"], "shell": "PowerShell"})
        self.assertEqual(u("qwen", "/home/x/.nvm/versions/node/v22.1.0/bin/qwen")["commands"], ["npm uninstall -g @qwen-code/qwen-code"])
        self.assertEqual(u("codex", "/opt/homebrew/Caskroom/codex/1/codex", "darwin")["commands"], ["brew uninstall --cask codex"])
        self.assertEqual(u("copilot", "C:/Users/x/AppData/Local/Microsoft/WinGet/Links/copilot.exe")["commands"], ["winget uninstall GitHub.Copilot"])
        self.assertIsNone(u("claude", None))

    def test_homebrew_only_on_macos_under_its_folders(self):
        from form.installer import uninstall_hint as u
        r = u("copilot", "/usr/local/bin/copilot", "linux")       # npm's default folder on Linux, no Homebrew there
        self.assertFalse(any(c.startswith("brew ") for c in r.get("commands", [])), r)
        r = u("copilot", "/usr/local/bin/copilot", "darwin")      # not a Homebrew link: not guessed
        self.assertFalse(any(c.startswith("brew ") for c in r.get("commands", [])), r)

    def test_a_script_install_gets_the_steps_not_the_install_guide(self):
        import tempfile
        from pathlib import Path
        from form.installer import uninstall_hint as u
        home = Path(tempfile.mkdtemp(prefix="form-home-"))
        self.addCleanup(__import__("shutil").rmtree, home, True)
        (home / ".local" / "share" / "claude" / "versions").mkdir(parents=True)
        exe = home / ".local" / "bin" / "claude.exe"
        with mock.patch("pathlib.Path.home", return_value=home):
            r = u("claude", str(exe), "win32")
            self.assertEqual(r["shell"], "PowerShell")
            self.assertEqual(r["commands"], [f'Remove-Item -Force "{exe}"',
                                             f'Remove-Item -Recurse -Force "{home / ".local" / "share" / "claude"}"'])
            agy = home / "AppData" / "Local" / "agy" / "bin" / "agy"
            r = u("antigravity", str(agy), "linux")
            # quoted for the shell (a Windows temp path, as on CI, has backslashes, which a POSIX shell would eat)
            self.assertEqual(r["commands"][0], f"rm -f {__import__('shlex').quote(str(agy))}")
        self.assertIn("url", u("claude", "D:/Tools/claude.exe", "win32"))    # not where its installer puts it: the guide


class Routes(TempHome):
    """GET /api/connect and the app routes, through the engine's handler, in a temp HOME with no agent installed."""
    def setUp(self):
        super().setUp()
        import threading
        from http.server import ThreadingHTTPServer
        from types import SimpleNamespace
        from form import setup_app
        from form.agents.base import Adapter
        from form.server import make_handler
        from tests.test_installer import cfg_for
        for p in (mock.patch.object(Adapter, "executable", return_value=None),
                  mock.patch.object(setup, "_app_installed", return_value=False),
                  mock.patch.object(setup.shutil, "which", return_value=None)):
            p.start()
            self.addCleanup(p.stop)
        cfg = cfg_for(str(self.home))
        st = SimpleNamespace(cfg=cfg, root=self.home, chat=object(), activity=lambda *a, **k: None,
                             slicer_info=lambda refresh=False: {}, list=lambda: [])
        st.setup_app = setup_app.Setup(cfg)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(st))
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def call(self, method, path, body=None):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=60)
        c.request(method, path, body=json.dumps(body).encode() if body is not None else None,
                  headers={"Content-Type": "application/json"} if body is not None else {})
        r = c.getresponse()
        out = r.status, json.loads(r.read())
        c.close()
        return out

    def test_view_add_and_remove(self):
        (self.home / ".cursor").mkdir()
        self.write(self.home / ".cursor" / "mcp.json", {"mcpServers": {"other": {"command": "o"}}})
        code, v = self.call("GET", "/api/connect")
        self.assertEqual(code, 200)
        self.assertEqual({r["id"] for r in v["chat"]} >= {"claude", "codex", "gemini", "ollama"}, True)
        self.assertTrue(all(r["action"] for r in v["chat"]))
        self.assertIn(v["recommended"], {r["id"] for r in v["chat"]})
        self.assertEqual([(a["id"], a["state"]) for a in v["apps"]], [("agent.cursor", "not_added")])
        self.assertEqual(v["apps"][0]["line"], "Form Studio's tools in Cursor")
        self.assertTrue(v["apps"][0]["deeplink"].startswith("cursor://"))
        code, r = self.call("POST", "/api/connect/app/all", {})
        self.assertEqual(code, 200)
        self.assertTrue(r["results"][0]["ok"], r)
        self.assertEqual(r["results"][0]["restart"], "then restart Cursor")
        self.assertEqual(r["apps"][0]["state"], "added")
        self.assertEqual(set(self.read(self.home / ".cursor" / "mcp.json")["mcpServers"]), {"other", "form"})
        code, r = self.call("POST", "/api/connect/app/remove", {"id": "agent.cursor"})
        self.assertEqual(code, 200)
        self.assertEqual(r["apps"][0]["state"], "not_added")
        self.assertEqual(set(self.read(self.home / ".cursor" / "mcp.json")["mcpServers"]), {"other"})

    def test_refusals(self):
        self.assertEqual(self.call("POST", "/api/connect/signin", {"id": "nope"})[0], 400)
        self.assertEqual(self.call("POST", "/api/connect/signin", {"id": "gemini"})[0], 400)      # not installed
        self.assertEqual(self.call("POST", "/api/connect/app", {"id": "agent.nope"})[0], 400)
        self.assertEqual(self.call("POST", "/api/connect/test", {"id": "nope"})[0], 400)
        self.assertEqual(self.call("GET", "/api/connect/test/0000000000")[0], 404)


if __name__ == "__main__":
    unittest.main()
