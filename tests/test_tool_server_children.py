"""Form Studio's tool server as a child of an agent, and the installer and the update around it (user report
2026-12-05, Windows, Antigravity):

- the MCP server ends quietly, with exit code 0 and one line in its log, when the program that started it closes the
  pipes: on Windows the stdout flush then raises OSError [Errno 22] Invalid argument inside mcp's stdio task group
  (an ExceptionGroup), on macOS and Linux BrokenPipeError. Both are simulated here: a stdout that raises EINVAL on
  write, exactly where stdio_server writes, and a real pipe whose reader closed;
- the packaged entry point never lets a child program's exception reach PyInstaller's windowed "Unhandled exception"
  dialog: it is logged, and a client that went away is no failure at all;
- the tool servers an agent started from the app folder are told apart from the app by their command line
  (form.mcp_server) and ended, each named with the program that started it: by the update helper, by the app before
  it hands over to the helper, and by the installer before its files-in-use check.
"""
import errno
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import appupdate, stdio_guard, toolservers  # noqa: E402


def _load_entry(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "packaging" / "entry.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def einval():
    return OSError(errno.EINVAL, "Invalid argument")


class ClientGone(unittest.TestCase):
    def test_the_errors_of_a_closed_pipe(self):
        g = stdio_guard.client_gone
        self.assertTrue(g(BrokenPipeError(errno.EPIPE, "Broken pipe")))
        self.assertTrue(g(einval()), "Windows: a pipe whose reader closed is EINVAL")
        self.assertTrue(g(ConnectionResetError()))
        self.assertTrue(g(ValueError("I/O operation on closed file.")))
        # as mcp raises it: the stdout writer's flush inside the stdio task group, wrapped once or twice
        self.assertTrue(g(ExceptionGroup("unhandled errors in a TaskGroup", [einval()])))
        self.assertTrue(g(ExceptionGroup("outer", [ExceptionGroup("inner", [einval()]), BrokenPipeError()])))

    def test_real_failures_are_not_hidden(self):
        g = stdio_guard.client_gone
        self.assertFalse(g(RuntimeError("a bug")))
        self.assertFalse(g(OSError(errno.ENOSPC, "No space left on device")))
        self.assertFalse(g(ValueError("bad value")))
        self.assertFalse(g(ExceptionGroup("mixed", [einval(), RuntimeError("a bug")])),
                         "a closed pipe next to a real error is still a failure")
        self.assertFalse(g(None))

    def test_describe_and_log(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"FORM_LOG_DIR": d}):
            e = ExceptionGroup("unhandled errors in a TaskGroup", [einval()])
            self.assertEqual(stdio_guard.describe(e), "OSError [Errno 22] Invalid argument")
            p = stdio_guard.note("MCP server: test line")
            self.assertEqual(p, Path(d) / "mcp-server.log")
            self.assertIn("MCP server: test line", p.read_text(encoding="utf-8"))


SERVER = textwrap.dedent("""
    import errno, io, sys
    sys.path.insert(0, {root!r})
    mode = sys.argv[1]
    if mode == "einval":
        # Windows' failure, where it happens: stdio_server's stdout raises EINVAL once the client has gone
        import mcp.server.stdio as stdio

        class Gone(io.RawIOBase):
            def writable(self):
                return True
            def write(self, b):
                raise OSError(errno.EINVAL, "Invalid argument")

        real = stdio._claim_fd
        def claim(fd, stream, mode, diversion):
            if fd == 1:
                return io.BufferedWriter(Gone()), None
            return real(fd, stream, mode, diversion)
        stdio._claim_fd = claim
    from form.mcp_server import main
    sys.exit(main(["--no-bench"]))
""")

INIT = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "probe", "version": "1"}}}) + "\n"


class ServerEndsQuietly(unittest.TestCase):
    """The real server in a child process, its client gone in the two ways the platforms report it."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-gone-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        (self.tmp / "data").mkdir()
        self.env = dict(os.environ, FORM_DATA=str(self.tmp / "data"), FORM_CONFIG=str(self.tmp / "studio.toml"),
                        FORM_LOG_DIR=str(self.tmp / "logs"), FORM_STATS_ENDPOINT="off", FORM_NO_STATS_THREAD="1",
                        FORM_NO_CRASH="1", PYTHONPATH=str(ROOT))
        self.script = self.tmp / "serve.py"
        self.script.write_text(SERVER.format(root=str(ROOT)), encoding="utf-8")

    def log(self) -> str:
        p = self.tmp / "logs" / "mcp-server.log"
        return p.read_text(encoding="utf-8") if p.exists() else ""

    def test_windows_einval_on_stdout(self):
        r = subprocess.run([sys.executable, str(self.script), "einval"], input=INIT, capture_output=True, text=True,
                           env=self.env, timeout=180, cwd=str(self.tmp))
        self.assertNotIn("Traceback", r.stderr, r.stderr[-3000:])
        self.assertNotIn("ExceptionGroup", r.stderr)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:])
        self.assertIn("closed the connection (OSError [Errno 22] Invalid argument); ended normally", self.log())

    def test_a_reader_that_closed_its_end(self):
        p = subprocess.Popen([sys.executable, str(self.script), "pipe"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env, cwd=str(self.tmp))
        p.stdout.close()                       # the client is gone before the server answers
        try:
            p.stdin.write(INIT.encode())
            p.stdin.flush()
            time.sleep(0.5)
            p.stdin.write(INIT.replace('"id": 1', '"id": 2').encode())
            p.stdin.flush()
        except OSError:
            pass
        try:
            _, err = p.communicate(timeout=180)
        except subprocess.TimeoutExpired:
            p.kill()
            _, err = p.communicate()
            self.fail("the server did not end once its client had gone")
        err = err.decode("utf-8", "replace")
        self.assertNotIn("Traceback", err, err[-3000:])
        self.assertEqual(p.returncode, 0, err[-3000:])
        self.assertIn("ended normally", self.log())


class EntryChildren(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-entry-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def run_child(self, exc):
        entry = _load_entry("form_entry_children")
        fake = mock.Mock(side_effect=exc)
        err = io.StringIO()
        # (stdout and stderr are put back afterwards: a client that went away points both at the null device)
        with mock.patch("form.mcp_server.main", fake), mock.patch.object(sys, "stderr", err), \
                mock.patch.object(sys, "stdout", sys.stdout), mock.patch.dict(os.environ, {"FORM_LOG_DIR": str(self.tmp)}):
            rc = entry._child(["-m", "form.mcp_server"])
        return rc, err.getvalue()

    def test_a_client_that_went_away_is_no_failure(self):
        rc, err = self.run_child(ExceptionGroup("unhandled errors in a TaskGroup", [einval()]))
        self.assertEqual(rc, 0)
        self.assertEqual(err, "")
        self.assertIn("ended normally", (self.tmp / "mcp-server.log").read_text(encoding="utf-8"))

    def test_a_real_failure_is_logged_never_a_dialog(self):
        rc, err = self.run_child(RuntimeError("a bug in a tool server"))
        self.assertEqual(rc, 1, "ends with an exit code; nothing reaches PyInstaller's dialog")
        self.assertIn("RuntimeError: a bug in a tool server", err)
        self.assertIn("a bug in a tool server", (self.tmp / "mcp-server.log").read_text(encoding="utf-8"))

    def test_main_takes_the_child_path(self):
        entry = _load_entry("form_entry_children2")
        with mock.patch.object(entry, "_child", return_value=7) as child, \
                mock.patch.object(sys, "argv", ["FORM", "-m", "form.mcp_server"]):
            self.assertEqual(entry.main(), 7)
        child.assert_called_once_with(["-m", "form.mcp_server"])


APP = r"C:\Users\Ana\AppData\Local\Programs\Form Studio"
ROWS = [
    {"ProcessId": 100, "ParentProcessId": 1, "Name": "agy.exe", "ExecutablePath": r"C:\Users\Ana\bin\agy.exe",
     "CommandLine": "agy"},
    {"ProcessId": 200, "ParentProcessId": 100, "Name": "FORM.exe", "ExecutablePath": APP + r"\FORM.exe",
     "CommandLine": f'"{APP}\\FORM.exe" -m form.mcp_server'},
    {"ProcessId": 201, "ParentProcessId": 999, "Name": "FORM.exe", "ExecutablePath": APP.lower() + r"\form.exe",
     "CommandLine": f'"{APP}\\FORM.exe" -m form.mcp_server --no-bench'},
    {"ProcessId": 300, "ParentProcessId": 1, "Name": "FORM.exe", "ExecutablePath": APP + r"\FORM.exe",
     "CommandLine": f'"{APP}\\FORM.exe"'},                                          # the person's window: not touched
    {"ProcessId": 400, "ParentProcessId": 100, "Name": "FORM.exe", "ExecutablePath": r"D:\Other\FORM.exe",
     "CommandLine": r'"D:\Other\FORM.exe" -m form.mcp_server'},                     # another copy: not this folder
    {"ProcessId": 500, "ParentProcessId": 300, "Name": "FORM.exe", "ExecutablePath": APP + r"\FORM.exe",
     "CommandLine": None},                                                           # no access to its command line
]


class ToolServers(unittest.TestCase):
    def test_told_apart_from_the_app_by_their_command_line(self):
        found = toolservers.find(Path(APP), ROWS)
        self.assertEqual([s["pid"] for s in found], [200, 201])
        self.assertEqual(found[0]["program"], "Antigravity CLI")
        self.assertEqual(toolservers.describe(found[0]),
                         "process 200, started by Antigravity CLI (agy.exe, process 100)")
        self.assertEqual(toolservers.describe(found[1]), "process 201, started by a program that has ended")
        self.assertEqual([s["pid"] for s in toolservers.find(Path(APP), ROWS, exclude={200})], [201])

    def test_stop_ends_only_them_and_says_who_started_them(self):
        killed = []
        ended = toolservers.stop(Path(APP), ROWS, kill=killed.append)
        self.assertEqual(killed, [200, 201])
        said = toolservers.said(ended)
        self.assertIn("Antigravity CLI", said)
        self.assertIn("starts its tool server again", said)
        self.assertEqual(toolservers.said([]), "")

    def test_powershell_rows(self):
        self.assertEqual(toolservers.parse_rows(json.dumps(ROWS[0])), [ROWS[0]])
        self.assertEqual(len(toolservers.parse_rows(json.dumps(ROWS))), len(ROWS))
        self.assertEqual(toolservers.parse_rows("not json"), [])
        if not sys.platform.startswith("win"):
            self.assertEqual(toolservers.rows_win(), [])

    def test_the_update_helper_ends_them_once_the_app_has_closed(self):
        for script in (appupdate.win_swap_script(), appupdate.win_installer_script()):
            closed = script.index(":app_closed")
            self.assertIn("call :tools", script[closed:closed + 200], "first thing once the app has closed")
            tools = script[script.index("\r\n:tools\r\n"):]
            self.assertIn("form.mcp_server", tools)
            self.assertIn("$env:FU_APP", tools, "only the servers that run from this app folder")
            self.assertIn("Stop-Process", tools)
            self.assertIn("started by", tools)
            script.encode("ascii")                   # cmd reads the script in the console code page

    def test_the_app_ends_them_before_it_hands_over(self):
        cfg = {"data": {"dir": tempfile.mkdtemp(prefix="form-upd-")}}
        self.addCleanup(lambda: __import__("shutil").rmtree(cfg["data"]["dir"], ignore_errors=True))
        cur, new = Path(cfg["data"]["dir"]) / "app", Path(cfg["data"]["dir"]) / "new"
        cur.mkdir()
        new.mkdir()
        ended = [{"pid": 200, "parent_pid": 100, "parent": "agy.exe", "program": "Antigravity CLI", "command": ""}]
        with mock.patch.object(sys, "platform", "win32"), \
                mock.patch.object(toolservers, "stop", return_value=ended) as stop, \
                mock.patch.object(appupdate, "_spawn", return_value=4242), \
                mock.patch.object(appupdate, "helper", return_value={"script": cur / "x.cmd", "env": {}, "cwd": cur,
                                                                      "old": cur, "log": cur / "log"}):
            try:
                r = appupdate._begin(cfg, "apply", cur, new, Path(cfg["data"]["dir"]) / "keep", "9.9.9",
                                     "installer", True, 1234)
            finally:
                appupdate._exit.update(restarting=False, helper_pid=0, closing=None)
        stop.assert_called_once()
        self.assertEqual(stop.call_args.args[0], cur)
        self.assertTrue(r["restart"])
        log = (appupdate.root(cfg) / appupdate.LOG).read_text(encoding="utf-8")
        self.assertIn("Antigravity CLI (agy.exe, process 100)", log)
        marker = json.loads((appupdate.root(cfg) / appupdate.APPLYING).read_text(encoding="utf-8"))
        self.assertEqual(marker["tool_servers"], ["process 200, started by Antigravity CLI (agy.exe, process 100)"])

    def test_the_installer_ends_them_before_its_files_in_use_check(self):
        iss = (ROOT / "packaging" / "windows" / "form-studio.iss").read_text(encoding="utf-8")
        self.assertIn("function PrepareToInstall(var NeedsRestart: Boolean): String;", iss)
        prep = iss[iss.index("function PrepareToInstall"):]
        self.assertIn("StopToolServers();", prep[:300])
        stop = iss[iss.index("function StopToolServers"):iss.index("function PrepareToInstall")]
        self.assertIn("form.mcp_server", stop, "the marker that tells a tool server from the app")
        self.assertIn("ExpandConstant('{app}')", stop, "only the servers that run from the folder being replaced")
        self.assertIn("ParentProcessId", stop, "the program that started each, for the setup log")
        self.assertIn("taskkill", stop)
        unin = iss[iss.index("procedure CurUninstallStepChanged"):]
        self.assertIn("StopToolServers();", unin, "the uninstaller ends them too")
        self.assertIn("CloseApplications=yes", iss, "a window that is open is still asked to close")

    def test_the_installer_keeps_ending_them_during_the_file_copy(self):
        """An agent app starts its tool server again within a second (the 1.0.3 -> 1.2.0 update on Windows: FORM.exe
        locked, Setup rolled back with code 5): a watcher ends every FORM.exe from {app} from ssInstall until the
        install has finished or was rolled back."""
        iss = (ROOT / "packaging" / "windows" / "form-studio.iss").read_text(encoding="utf-8")
        start = iss[iss.index("procedure StartWatcher"):iss.index("procedure StopWatcher")]
        self.assertIn("-Name FORM", start, "every FORM.exe, the app as well as tool servers")
        self.assertIn("ExpandConstant('{app}')", start, "only those that run from the folder being replaced")
        self.assertIn("StartsWith($dir", start)
        self.assertIn("Stop-Process", start)
        self.assertIn("Start-Sleep -Milliseconds 300", start, "fast enough to beat an agent's restart")
        self.assertIn("Test-Path -LiteralPath $Marker", start, "it stops when its marker goes")
        self.assertIn("AddMinutes(5)", start, "and never outlives a Setup that was killed")
        self.assertIn("ewNoWait", start, "it runs beside the file copy")
        self.assertIn("-WindowStyle Hidden", start)
        stop = iss[iss.index("procedure StopWatcher"):iss.index("procedure CurStepChanged")]
        self.assertIn("DeleteFile(WatchMarker)", stop)
        step = iss[iss.index("procedure CurStepChanged"):iss.index("procedure DeinitializeSetup")]
        on = step[step.index("ssInstall"):step.index("ssPostInstall")]
        self.assertIn("StartWatcher();", on, "started before [InstallDelete] and the copy")
        self.assertIn("StopToolServers();", on)
        self.assertIn("StopWatcher();", step[step.index("ssPostInstall"):], "stopped once the install is done")
        deinit = iss[iss.index("procedure DeinitializeSetup"):iss.index("procedure CurUninstallStepChanged")]
        self.assertIn("StopWatcher();", deinit, "and after a cancel or a rollback")
        self.assertEqual(iss.count("procedure CurStepChanged("), 1)
        self.assertEqual(iss.count("procedure DeinitializeSetup("), 1)


if __name__ == "__main__":
    unittest.main()
