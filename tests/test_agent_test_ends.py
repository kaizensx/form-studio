"""Test connection for every agent CLI ends, and finds the program where Windows installers put it.

Reported on GitHub (#21): on Windows, Qwen Code's Test connection waited for ten minutes and more and no qwen process
was started, though `qwen -p "Reply OK" --output-format stream-json` worked in a terminal (Qwen Code's own installer
puts it at %USERPROFILE%\\.qwen\\bin\\qwen\\qwen.exe). Here: the Windows search (simulated: the paths are built with
Windows rules and looked up through a stand-in), a stand-in CLI that hangs, fails or answers, and a test whose worker
is stuck before any program starts. Each ends with a clear message, the command it ran and what the CLI wrote."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import connect  # noqa: E402
from form.agents import ADAPTERS  # noqa: E402
from form.agents import base  # noqa: E402

CLI_IDS = ("claude", "codex", "gemini", "antigravity", "qwen", "cursor", "copilot", "opencode")


class WindowsSearch(unittest.TestCase):
    """Windows paths, simulated on any system: ntpath builds them, `isfile` looks them up in a temporary folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.env = {"USERPROFILE": str(self.root / "u"), "APPDATA": str(self.root / "u" / "AppData" / "Roaming"),
                    "LOCALAPPDATA": str(self.root / "u" / "AppData" / "Local"), "PROGRAMDATA": str(self.root / "pd"),
                    "PROGRAMFILES": str(self.root / "pf")}

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, *parts) -> str:
        p = Path(*parts)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("")
        return str(p).replace("\\", "/")              # compared with find(), which writes "/" on every system

    def isfile(self, p: str) -> bool:
        return os.path.isfile(p.replace("\\", "/"))

    def find(self, name, extra=(), which=lambda n: None):
        got = base.find_cli(name, extra, platform="win32", env=self.env, isfile=self.isfile, which=which)
        return got.replace("\\", "/") if got else got

    def test_qwen_codes_own_installer_folder(self):
        exe = self.put(self.env["USERPROFILE"], ".qwen", "bin", "qwen", "qwen.exe")
        self.assertEqual(self.find("qwen", ADAPTERS["qwen"].win_dirs), exe)

    def test_an_npm_shim_is_run_as_cmd_never_ps1_or_the_bare_script(self):
        npm = Path(self.env["APPDATA"], "npm")
        cmd = self.put(npm, "gemini.cmd")
        self.put(npm, "gemini.ps1")
        self.put(npm, "gemini")
        self.assertEqual(self.find("gemini", which=lambda n: str(npm / "gemini.ps1")), cmd)
        self.assertEqual(self.find("gemini", which=lambda n: str(npm / "gemini")), cmd)
        self.assertEqual(self.find("gemini"), cmd, "not on PATH: npm's folder is looked in")

    def test_programs_winget_and_scoop(self):
        prog = self.put(self.env["LOCALAPPDATA"], "Programs", "opencode", "opencode.exe")
        self.assertEqual(self.find("opencode"), prog)
        wg = self.put(self.env["LOCALAPPDATA"], "Microsoft", "WinGet", "Links", "copilot.exe")
        self.assertEqual(self.find("copilot"), wg)
        sc = self.put(self.env["USERPROFILE"], "scoop", "shims", "codex.cmd")
        self.assertEqual(self.find("codex"), sc)

    def test_every_agent_is_found_where_its_installer_puts_it(self):
        where = {"claude": (self.env["USERPROFILE"], ".local", "bin", "claude.exe"),
                 "codex": (self.env["APPDATA"], "npm", "codex.cmd"),
                 "gemini": (self.env["APPDATA"], "npm", "gemini.cmd"),
                 "antigravity": (self.env["LOCALAPPDATA"], "agy", "bin", "agy.exe"),
                 "qwen": (self.env["USERPROFILE"], ".qwen", "bin", "qwen", "qwen.exe"),
                 "cursor": (self.env["LOCALAPPDATA"], "cursor-agent", "cursor-agent.cmd"),
                 "copilot": (self.env["APPDATA"], "npm", "copilot.cmd"),
                 "opencode": (self.env["USERPROFILE"], ".opencode", "bin", "opencode.exe")}
        self.assertEqual(set(where), set(CLI_IDS))
        for aid, parts in where.items():
            ad = ADAPTERS[aid]
            exe = self.put(*parts)
            self.assertEqual(self.find(ad.cli, ad.win_dirs), exe, aid)

    def test_cursors_windows_installer_puts_agent_cmd(self):
        # Cursor's native installer (irm 'https://cursor.com/install?win32=true' | iex) writes
        # %LOCALAPPDATA%\cursor-agent\agent.cmd and no cursor-agent.cmd (forum.cursor.com, 2026)
        from form.agents.cursor import _is_cursor_agent
        exe = self.put(self.env["LOCALAPPDATA"], "cursor-agent", "agent.cmd")
        ad = ADAPTERS["cursor"]
        self.assertIsNone(self.find("cursor-agent", ad.win_dirs))
        got = self.find("agent", ad.win_dirs)
        self.assertEqual(got, exe)
        self.assertTrue(_is_cursor_agent(got))

    def test_nothing_found_is_none_and_a_set_path_is_not_searched_for(self):
        self.assertIsNone(self.find("qwen", ADAPTERS["qwen"].win_dirs))
        self.put(self.env["APPDATA"], "npm", "qwen.cmd")
        self.assertIsNone(self.find("D:\\tools\\qwen.exe"), "a full path the person set is the only one used")

    def test_a_found_path_is_a_native_windows_path(self):
        """What is run on Windows is written as Windows writes it: backslashes, never "C:/Users/..." ."""
        import ntpath
        env = {"USERPROFILE": "C:\\Users\\ana", "APPDATA": "C:\\Users\\ana\\AppData\\Roaming",
               "LOCALAPPDATA": "C:\\Users\\ana\\AppData\\Local"}
        want = ntpath.join(env["USERPROFILE"], ".local", "bin", "claude.exe")
        got = base.find_cli("claude", platform="win32", env=env, isfile=lambda p: p == want, which=lambda n: None)
        self.assertEqual(got, want)
        self.assertNotIn("/", got)

    def test_elsewhere_which_is_used_as_it_is(self):
        self.assertEqual(base.find_cli("qwen", platform="darwin", which=lambda n: "/opt/bin/qwen"), "/opt/bin/qwen")


STUB = r'''
import json, os, sys, time
mode = open(os.environ["STUB_MODE"]).read().strip()
sys.stdin.read()
if mode == "hang":
    sys.stderr.write("loading settings from ~/.qwen\n"); sys.stderr.flush()
    time.sleep(600)
if mode == "fail":
    sys.stderr.write("Error: no auth type is selected. Run qwen and type /auth.\n")
    sys.exit(1)
if mode == "silent":
    sys.exit(3)
for e in ({"type": "system", "subtype": "init", "model": "qwen3-coder", "session_id": "s1"},
          {"type": "assistant", "message": {"content": [{"type": "text", "text": "OK"}]}},
          {"type": "result", "subtype": "success", "is_error": False, "result": "OK", "num_turns": 1}):
    print(json.dumps(e), flush=True)
'''


@unittest.skipIf(os.name == "nt", "the stand-in CLI is a POSIX script")
class StandInCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.exe = self.root / "qwen"
        self.exe.write_text(f"#!{sys.executable}\n" + STUB, encoding="utf-8")
        self.exe.chmod(0o755)
        self.modef = self.root / "mode"
        self.env = mock.patch.dict(os.environ, {"STUB_MODE": str(self.modef)})
        self.env.start()
        connect._AUTH_FAILED.clear()
        connect._LAST.pop("qwen", None)

    def tearDown(self):
        self.env.stop()
        connect._AUTH_FAILED.clear()
        self.tmp.cleanup()

    def job(self, mode: str, timeout: float = 20) -> connect.TestJob:
        self.modef.write_text(mode)
        exe = str(self.exe)
        with mock.patch.object(type(ADAPTERS["qwen"]), "executable", lambda _s, cfg: exe):
            j = connect.TestJob({}, "qwen", timeout_s=timeout)
            j.run()
        return j

    def test_it_answers(self):
        j = self.job("ok")
        self.assertTrue(j.ok, j.public())
        self.assertEqual(j.reply, "OK")
        p = j.public()
        self.assertEqual(p["state"], "done")
        self.assertIn(str(self.exe), p["command"])
        self.assertIn("stream-json", p["command"])
        self.assertNotIn(connect.TestJob.PROMPT, p["command"], "the prompt goes on stdin")

    def test_a_hanging_cli_ends_at_the_limit_with_the_command_and_its_stderr(self):
        t = time.time()
        j = self.job("hang", timeout=2)
        self.assertLess(time.time() - t, 25)
        p = j.public()
        self.assertEqual((p["state"], p["ok"]), ("done", False))
        self.assertIn("No reply within 2 seconds.", p["error"])
        self.assertIn("Form Studio ran: " + str(self.exe), p["error"])
        self.assertIn("loading settings", p["error"])
        self.assertIn("loading settings", p["stderr"])

    def test_an_error_is_shown_as_the_cli_wrote_it(self):
        p = self.job("fail").public()
        self.assertFalse(p["ok"])
        self.assertIn("no auth type is selected", p["error"])

    def test_a_silent_exit_says_the_code_and_the_command(self):
        p = self.job("silent").public()
        self.assertFalse(p["ok"])
        self.assertIn("exited with 3 and wrote nothing", p["error"])
        self.assertIn("Form Studio ran:", p["error"])


class StuckWorker(unittest.TestCase):
    def test_the_watchdog_ends_a_test_stuck_before_the_program_starts(self):
        release = threading.Event()

        def stuck(_self, cfg):
            release.wait(30)
            return None
        connect._LAST.pop("qwen", None)
        with mock.patch.object(type(ADAPTERS["qwen"]), "executable", stuck), mock.patch.object(connect, "_GRACE_S", 0.2):
            j = connect.TestJob({}, "qwen", timeout_s=0.5).start()
            time.sleep(1.0)
            p = j.public()
            release.set()
        self.assertEqual((p["state"], p["ok"]), ("done", False))
        self.assertIn("did not answer within 0 seconds", p["error"])
        self.assertIn("stuck finding the program", p["error"])
        self.assertIn("The program was not started.", p["error"])
        time.sleep(0.3)
        self.assertIn("stuck finding the program", j.public()["error"], "the late result does not replace it")

    def test_every_cli_agent_test_has_a_limit(self):
        for aid in CLI_IDS:
            self.assertIn(aid, ADAPTERS)
        self.assertLessEqual(connect.TEST_TIMEOUT_S, 120)
        self.assertEqual(connect.TestJob({}, "qwen").public()["timeout"], int(connect.TEST_TIMEOUT_S))
        json.dumps(connect.TestJob({}, "qwen").public())


class Stub:
    inline = False
    kind = "cli"

    def __init__(self, aid, label, available=True, signed_in=True):
        self.id, self.label, self._st = aid, label, {"available": available, "signed_in": signed_in}

    def status(self, cfg):
        return {"id": self.id, "label": self.label, "available": self._st["available"], "kind": "cli",
                "cli": "/bin/" + self.id if self._st["available"] or self._st["signed_in"] is False else None,
                "why": None if self._st["available"] else "Not signed in.",
                "signin": {"signed_in": self._st["signed_in"], "how": "Run its sign-in."}, "models": [], "efforts": []}


class ChatStatusSaysWhy(unittest.TestCase):
    """Reported on GitHub (#21): after a successful Claude Code test the prompt said "No agent is connected yet",
    because chat was turned off. The status now lists the agents and names the reason with its action."""

    def status(self, on, *ads, agent=""):
        from form import chat
        return chat.status({"chat": {"enabled": on, "agent": agent, "api_agents": False},
                            "_adapters": {a.id: a for a in ads}})

    def test_chat_off_with_a_ready_agent(self):
        st = self.status(False, Stub("claude", "Claude Code"))
        self.assertFalse(st["available"])
        self.assertFalse(st["enabled"])
        self.assertEqual([a["id"] for a in st["agents"]], ["claude"], "agents stay listed with their state")
        self.assertTrue(st["agents"][0]["available"])
        b = st["blocker"]
        self.assertEqual((b["kind"], b["action"], b["label"]), ("off", "chat_on", "Turn on chat"))
        self.assertIn("Claude Code", b["text"])
        self.assertNotIn("No agent", json.dumps(st))

    def test_each_other_reason_has_its_action(self):
        self.assertIsNone(self.status(True, Stub("claude", "Claude Code"))["blocker"])
        si = self.status(True, Stub("qwen", "Qwen Code", available=False, signed_in=False))["blocker"]
        self.assertEqual((si["kind"], si["action"], si["agent"]), ("signin", "signin", "qwen"))
        other = self.status(True, Stub("qwen", "Qwen Code", available=False, signed_in=False), Stub("claude", "Claude Code"),
                            agent="qwen")
        self.assertTrue(other["available"], "the default moves to the agent that is ready")
        none = self.status(True, Stub("codex", "Codex", available=False, signed_in=None))["blocker"]
        self.assertEqual((none["kind"], none["action"]), ("install", "connect"))

    def test_sending_with_chat_off_says_chat_is_off(self):
        from form import chat
        with tempfile.TemporaryDirectory(prefix="form-chatoff-") as d:
            c = chat.Chat({"chat": {"enabled": False, "api_agents": False}}, Path(d),
                          mcp_command="true", adapters={"claude": Stub("claude", "Claude Code")})
            with self.assertRaises(RuntimeError) as e:
                c.send("hello")
        self.assertIn("Chat is off", str(e.exception))


if __name__ == "__main__":
    unittest.main()
