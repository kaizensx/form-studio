"""Crash and bug reports (form/crash.py, E11): only the exception's class and Form Studio's own frames are kept; a
message, a path, a secret, a local variable, a design's own code or a library's frame never is, on this computer or
in a batch; counted per signature per day; sent only with a yes that covered problems."""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from form import __version__, crash, telemetry, usage_app, usage_log

ROOT = Path(__file__).resolve().parents[1]
SECRETS = ["/Users/alice", "C:\\Users\\alice", "alice@example.com", "secret.step", "sk-ant-api03-XYZ", "ghp_abc123",
           "192.168.1.20", "hunter2", "make me a hook for Maya", "Maya", "No such file", "test_crash"]
FRAME = re.compile(r"^form(\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_<?][A-Za-z0-9_<>.?]*:\d+$")


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.toml = self.dir / "studio.toml"
        self.toml.write_text(f'[data]\ndir = "{(self.dir / "data").as_posix()}"\n', encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"FORM_CONFIG": str(self.toml), "FORM_NO_STATS_THREAD": "1"})
        self.env.start()
        for k in ("FORM_NO_TELEMETRY", "FORM_NO_METRICS", "FORM_NO_CRASH", "FORM_DATA", "FORM_STATS_ENDPOINT"):
            os.environ.pop(k, None)
        from form import config
        self.cfg = config.load()
        self.data = self.cfg["data"]["dir"]

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def everything_kept(self) -> str:
        """Every file Form Studio keeps about problems and use, as one text."""
        out = []
        for p in usage_log.folder(self.data).glob("*"):
            if p.is_file():
                out.append(p.read_text(encoding="utf-8", errors="replace"))
        return "\n".join(out)

    def planted(self, cls=None):
        """An unexpected error raised inside Form Studio's own code, with secrets in its message, its arguments and
        the caller's local variables."""
        password = "hunter2"                                     # noqa: F841 - a local the report must not read
        path = "/Users/alice/secret.step"                        # noqa: F841
        try:
            usage_app.bucket(5, None)                            # TypeError inside form/usage_app.py
        except TypeError as e:
            err = e if cls is None else cls("x")
            if cls is not None:
                err.__traceback__ = e.__traceback__
            err.args = ("No such file: /Users/alice/secret.step for alice@example.com sk-ant-api03-XYZ ghp_abc123 "
                        "192.168.1.20 make me a hook for Maya",)
            return err


class Frames(Env):
    def test_only_own_frames_with_module_function_line(self):
        e = self.planted()
        frames, dropped = crash.frames_of_tb(e.__traceback__)
        self.assertEqual(frames, [f for f in frames if FRAME.match(f)])
        self.assertTrue(frames and frames[0].startswith("form.usage_app:bucket:"), frames)
        self.assertGreaterEqual(dropped, 1)                      # this test's own frame
        self.assertFalse(any("test" in f for f in frames))

    def test_a_designs_code_is_never_a_frame(self):
        src = Path(self.data) / ".sources" / "design.py"
        src.parent.mkdir(parents=True)
        src.write_text("def build_my_secret_lamp():\n    raise ValueError('/Users/alice')\n", encoding="utf-8")
        ns = {"__name__": "form.recipes.user_design"}            # a design run under Form Studio's names
        exec(compile(src.read_text(), str(src), "exec"), ns)
        try:
            ns["build_my_secret_lamp"]()
        except ValueError as e:
            frames, dropped = crash.frames_of_tb(e.__traceback__)
        self.assertFalse(any("lamp" in f or "user_design" in f for f in frames), frames)
        self.assertGreaterEqual(dropped, 1)

    def test_a_library_or_the_standard_librarys_frame_is_dropped(self):
        try:
            json.loads("{bad")
        except ValueError as e:
            frames, dropped = crash.frames_of_tb(e.__traceback__)
        self.assertEqual(frames, [])
        self.assertGreaterEqual(dropped, 2)

    def test_the_signature_ignores_line_numbers(self):
        a = crash.signature("exception", "KeyError", ["form.studio:Studio.commit:812", "form.server:h:10"])
        b = crash.signature("exception", "KeyError", ["form.studio:Studio.commit:815", "form.server:h:11"])
        c = crash.signature("exception", "KeyError", ["form.studio:Studio.revert:812", "form.server:h:10"])
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertRegex(a, r"^[0-9a-f]{16}$")


class Recording(Env):
    def test_planted_secrets_never_leave_or_stay(self):
        e = self.planted()
        sig = crash.record_exception(e, "engine", self.data, t=time.time() - 86400)
        self.assertRegex(sig, r"^[0-9a-f]{16}$")
        kept = self.everything_kept()
        for s in SECRETS:
            self.assertNotIn(s, kept, s)
        r = crash.recent(self.data)[0]
        self.assertEqual((r["kind"], r["where"], r["error"], r["n"]), ("exception", "engine", "TypeError", 1))
        telemetry.set_consent(self.cfg, True)
        st = telemetry.load_state(self.cfg)
        st["since"] = "2000-01-01"
        telemetry.save_state(self.cfg, st)
        batch = telemetry.build(self.cfg)
        text = json.dumps(batch)
        for s in SECRETS:
            self.assertNotIn(s, text, s)
        self.assertEqual(batch["days"][-1]["crashes"], {f"exception|{sig}": 1})
        sample = batch["crash_samples"][sig]
        self.assertEqual(set(sample), {"kind", "where", "error", "frames", "dropped"})
        self.assertTrue(all(FRAME.match(f) for f in sample["frames"]))

    def test_a_class_named_by_other_code_is_other_error(self):
        AliceSecretError = type("AliceSecretError", (Exception,), {})
        sig = crash.record_exception(self.planted(AliceSecretError), "app", self.data)
        self.assertEqual(crash.recent(self.data)[0]["error"], "OtherError")
        self.assertNotIn("Alice", self.everything_kept())
        self.assertTrue(sig)

    def test_expected_errors_are_not_problems(self):
        from form.studio import StudioError
        self.assertEqual(crash.record_exception(StudioError("Pick a part first."), "engine", self.data), "")
        self.assertEqual(crash.record_exception(KeyboardInterrupt(), "app", self.data), "")
        self.assertEqual(crash.recent(self.data), [])

    def test_counted_per_signature_per_day(self):
        for _ in range(3):
            crash.record_exception(self.planted(), "engine", self.data)
        crash.record_exception(self.planted(), "engine", self.data, t=None)
        rows = crash.recent(self.data)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["n"], 4)
        lines = [r for r in usage_log.read_day(self.data, usage_log.day_of(time.time())) if r["kind"] == "crash"]
        self.assertEqual(len(lines), 4)
        yesterday = time.time() - 86400
        crash.record("hang", "ui", "Hang", ["form.app.main:main:1"], 0, self.data, t=yesterday)
        self.assertEqual(len(crash.recent(self.data)), 2)

    def test_off_switches(self):
        with mock.patch.dict(os.environ, {"FORM_NO_METRICS": "1"}):
            self.assertEqual(crash.record_exception(self.planted(), "engine", self.data), "")
        with mock.patch.dict(os.environ, {"FORM_NO_CRASH": "1"}):
            self.assertEqual(crash.record_exception(self.planted(), "engine", self.data), "")
        self.assertEqual(crash.recent(self.data), [])

    def test_kernel_crash_and_timeout(self):
        own = str(ROOT / "form" / "kernel.py")
        text = (f'Fatal Python error: Segmentation fault\n\nCurrent thread 0x1 (most recent call first):\n'
                f'  File "/Users/alice/FORM/.sources/lamp.py", line 3 in build\n'
                f'  File "{own}", line 120 in _build\n  File "/opt/lib/OCP/x.py", line 9 in go\n')
        crash.record_kernel("kernel_crash", "view", text, self.data)
        crash.record_kernel("kernel_timeout", "export", "", self.data)
        rows = {r["kind"]: r for r in crash.recent(self.data)}
        self.assertEqual(rows["kernel_crash"]["frames"], ["form.kernel:_build:120"])
        self.assertEqual(rows["kernel_crash"]["dropped"], 2)
        self.assertEqual(rows["kernel_timeout"]["frames"], ["form.kernel:op_export:0"])
        self.assertNotIn("alice", self.everything_kept().lower())


class Native(Env):
    def test_read_on_the_next_start(self):
        own = str(ROOT / "form" / "studio.py")
        folder = usage_log.folder(self.data)
        folder.mkdir(parents=True)
        dead = 2_000_000_000                                     # a process id nobody has
        (folder / f"native-app-{dead}.log").write_text(
            "Fatal Python error: Bus error\n\nThread 0x2 (most recent call first):\n"
            '  File "/Users/alice/x.py", line 1 in y\n\nCurrent thread 0x1 (most recent call first):\n'
            f'  File "{own}", line 77 in commit\n  File "/Users/alice/secret.step", line 2 in z\n', encoding="utf-8")
        (folder / f"native-mcp-{dead + 1}.log").write_text("", encoding="utf-8")
        (folder / f"native-app-{os.getpid()}.log").write_text("Fatal Python error: Aborted\n", encoding="utf-8")
        self.assertEqual(crash.collect_native(self.data), 1)
        r = crash.recent(self.data)[0]
        self.assertEqual((r["kind"], r["where"], r["error"], r["frames"]), ("native", "app", "SIGBUS", ["form.studio:commit:77"]))
        self.assertFalse((folder / f"native-app-{dead}.log").exists())
        self.assertFalse((folder / f"native-mcp-{dead + 1}.log").exists())
        self.assertTrue((folder / f"native-app-{os.getpid()}.log").exists())       # a running process: left alone
        self.assertNotIn("alice", self.everything_kept().lower())

    def test_a_handled_windows_exception_is_not_a_crash(self):
        self.assertIsNone(crash.parse_native("Windows fatal exception: code 0xe06d7363\n\nCurrent thread 0x1:\n"))
        self.assertEqual(crash.parse_native("Windows fatal exception: access violation\n")[0], "AccessViolation")


class Interface(Env):
    def test_qt_message_keeps_no_text_and_only_own_qml(self):
        qml = (ROOT / "form" / "app" / "qml" / "Form" / "Home.qml").as_uri()
        crash.qt_message("critical", qml, 12, "onClicked", "qt.qml.binding", self.data)
        crash.qt_message("critical", "file:///Users/alice/x.qml", 3, "", "default", self.data)
        crash.qt_message("warning", qml, 1, "", "", self.data)            # warnings are not problems
        rows = crash.recent(self.data)
        self.assertEqual(len(rows), 2)
        frames = [f for r in rows for f in r["frames"]]
        self.assertIn("form.app.qml.Form.Home:onClicked:12", frames)
        self.assertNotIn("alice", self.everything_kept().lower())

    def test_the_watchdog_notices_a_main_thread_that_stops(self):
        wd = crash.Watchdog(limit=5, data_dir=self.data, tick=0.01)
        wd.last -= 6
        got = []
        t = threading.Thread(target=lambda: got.append(wd.check()))
        t.start()
        time.sleep(0.05)                                         # the main thread busy elsewhere
        t.join()
        self.assertEqual(got, [True])
        self.assertFalse(wd.check())                              # once per hang
        wd.beat()
        self.assertFalse(wd.check())
        r = crash.recent(self.data)[0]
        self.assertEqual((r["kind"], r["where"], r["error"]), ("hang", "ui", "Hang"))

    def test_install_catches_unhandled_exceptions(self):
        prev = sys.excepthook, threading.excepthook
        crash._installed.pop("cli", None)
        try:
            with mock.patch.object(crash, "collect_native", return_value=0), \
                    mock.patch("faulthandler.enable"):
                crash.install("cli", self.data)
            e = self.planted()
            with mock.patch("sys.stderr"):
                sys.excepthook(type(e), e, e.__traceback__)
            self.assertEqual(crash.recent(self.data)[0]["where"], "cli")
        finally:
            sys.excepthook, threading.excepthook = prev
            crash._installed.pop("cli", None)
            f = crash._native_file[0]
            if f is not None:
                crash._close_native(f)
                crash._native_file[0] = None


class Sending(Env):
    def test_a_yes_from_before_problems_existed_sends_none(self):
        crash.record_exception(self.planted(), "engine", self.data, t=time.time() - 86400)
        usage_app.record("panel", "render", data_dir=self.data, t=time.time() - 86400)
        from form import config_edit
        config_edit.set_values(self.cfg, {"stats.share": True, "stats.asked": __version__})       # no kinds: legacy
        st = telemetry.load_state(self.cfg)
        st["since"] = "2000-01-01"
        telemetry.save_state(self.cfg, st)
        self.assertEqual(telemetry.consented(self.cfg), ("design_use",))
        self.assertTrue(telemetry.should_ask(self.cfg))            # asked again, saying what is new
        b = telemetry.build(self.cfg)
        self.assertNotIn("crash_samples", b)
        self.assertEqual(b["days"][0]["crashes"], {})
        self.assertEqual(b["days"][0]["panels"], {})
        telemetry.set_consent(self.cfg, True)
        self.assertFalse(telemetry.should_ask(self.cfg))
        b = telemetry.build(self.cfg)
        self.assertIn("crash_samples", b)
        self.assertEqual(b["days"][0]["panels"], {"render": 1})

    def test_each_record_is_sent_once(self):
        crash.record_exception(self.planted(), "engine", self.data, t=time.time() - 86400)
        telemetry.set_consent(self.cfg, True)
        st = telemetry.load_state(self.cfg)
        st["since"] = "2000-01-01"
        telemetry.save_state(self.cfg, st)
        self.cfg["stats"]["endpoint"] = "https://form-telemetry.test.workers.dev"
        sent = []
        with mock.patch.object(telemetry, "_request", side_effect=lambda m, u, b=None, cfg=None: (sent.append(b), (200, b"{}"))[1]):
            telemetry.send(self.cfg)
        self.assertEqual(len(sent[0]["crash_samples"]), 1)
        crash.record_exception(self.planted(), "engine", self.data)       # the same signature, today
        with mock.patch.object(telemetry, "today", return_value=usage_log.day_of(time.time() + 86400)):
            self.assertNotIn("crash_samples", telemetry.build(self.cfg))

    def test_report_a_problem_says_version_system_and_signature_only(self):
        sig = crash.record_exception(self.planted(), "engine", self.data)
        url = crash.report_url(self.cfg)
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(url).query)
        self.assertTrue(url.startswith("https://github.com/kaizensx/form-studio/issues/new?"))
        self.assertIn(sig, q["body"][0])
        self.assertIn(telemetry.os_name(), q["body"][0])
        for s in SECRETS:
            self.assertNotIn(s, url)

    def test_engine_routes(self):
        from form import stats_routes
        crash.record_exception(self.planted(), "engine", self.data)
        st = mock.Mock(cfg=self.cfg)
        got = stats_routes.route_get(st, "/api/stats/problems", {})
        self.assertEqual(got["problems"][0]["kind"], "exception")
        self.assertIn("github.com", stats_routes.route_get(st, "/api/stats/report-url", {})["url"])
        stats_routes.route_post(st, "/api/stats/forget-local", {})
        self.assertEqual(crash.recent(self.data), [])

    def test_the_app_makes_the_report_page_itself(self):
        """Report a problem and What's new are answered by the app (form/app/bridge.py), never queued behind the
        engine: the same page and notes as the engine's routes, with no request (every_action, 12-04)."""
        try:
            from form.app.bridge import Bridge
        except ImportError as e:                      # no Qt in this environment
            self.skipTest(str(e))
        from form import stats_routes, whatsnew
        sig = crash.record_exception(self.planted(), "engine", self.data)
        b = Bridge("127.0.0.1", 9, str(self.data), "test")      # port 9: nothing answers there; nothing is asked
        url = b.problemReportUrl()
        self.assertEqual(url, stats_routes.route_get(mock.Mock(cfg=self.cfg), "/api/stats/report-url", {})["url"])
        self.assertIn(sig, url)
        n = b.whatsNewNotes(__version__)
        self.assertEqual(n, {**whatsnew.notes(__version__), "show": False})


if __name__ == "__main__":
    unittest.main()
