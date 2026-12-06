"""The app's start made visible (form/app/startup.py), one app per person (form/app/launch.py), the Windows runtime
in the bundle (packaging/winruntime.py) and the packaged entry point's safety net (packaging/entry.py)."""
import importlib.util
import io
import os
import sys
import tempfile
import time
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from form.app import launch, startup

ROOT = Path(__file__).resolve().parents[1]


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-startup-"))
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)
        saved = startup._current[0]
        startup._current[0] = None

        def restore():
            log = startup._current[0]
            if log is not None and log.f is not None:
                import faulthandler
                faulthandler.disable()
                log.f.close()
            startup._current[0] = saved
        self.addCleanup(restore)

    def mk(self, folder):
        log = startup.StartupLog(folder)
        if log.f is not None:
            self.addCleanup(log.f.close)
        return log


class LogFolder(unittest.TestCase):
    def test_per_system(self):
        home = Path("/home/ana")
        self.assertEqual(startup.log_dir("win32", {"LOCALAPPDATA": r"C:\Users\Ana\AppData\Local"}, home),
                         Path(r"C:\Users\Ana\AppData\Local") / "Form Studio" / "logs")
        self.assertEqual(startup.log_dir("win32", {}, home), home / "AppData" / "Local" / "Form Studio" / "logs")
        self.assertEqual(startup.log_dir("darwin", {}, home), home / "Library" / "Logs" / "Form Studio")
        self.assertEqual(startup.log_dir("linux", {}, home), home / ".local" / "state" / "form-studio" / "logs")
        self.assertEqual(startup.log_dir("linux", {"XDG_STATE_HOME": "/s"}, home), Path("/s/form-studio/logs"))
        self.assertEqual(startup.log_dir("win32", {"FORM_LOG_DIR": "/x"}, home), Path("/x"))


class Log(Tmp):
    def test_phases_and_the_traceback_are_written(self):
        log = self.mk(self.tmp / "logs")
        log.header(["--x"])
        log.phase("qt imported", qt="6.9")
        try:
            raise ValueError("bad thing")
        except ValueError:
            log.exception(sys.exc_info(), "the start")
        text = log.path.read_text(encoding="utf-8")
        self.assertIn("Form Studio ", text)
        self.assertIn("qt imported  qt=6.9", text)
        self.assertIn("FAILED: the start", text)
        self.assertIn("Traceback (most recent call last)", text)
        self.assertIn("ValueError: bad thing", text)

    def test_unicode_and_spaces_in_the_folder(self):
        log = self.mk(self.tmp / "OneDrive - Café" / "Jörg Ünïcode logs")
        log.phase("über ✓")
        self.assertIn("über ✓", log.path.read_text(encoding="utf-8"))

    def test_only_the_last_runs_are_kept(self):
        folder = self.tmp / "logs"
        folder.mkdir()
        for i in range(8):
            p = folder / f"startup-2026010{i}-000000-1.log"
            p.write_text("x")
            os.utime(p, (time.time() - 100 + i, time.time() - 100 + i))
        log = self.mk(folder)
        left = sorted(folder.glob("startup-*.log"))
        self.assertEqual(len(left), startup.KEEP)
        self.assertIn(log.path, left)

    def test_an_unwritable_folder_never_raises(self):
        blocker = self.tmp / "file"
        blocker.write_text("x")
        log = self.mk(blocker / "logs")
        self.assertIsNone(log.path)
        log.phase("nothing")
        log.exception((ValueError, ValueError("x"), None))

    def test_faulthandler_writes_into_the_log(self):
        log = self.mk(self.tmp)
        self.assertTrue(log.arm_faulthandler())
        log.dump_stacks("no window")
        import faulthandler
        faulthandler.disable()
        text = log.path.read_text(encoding="utf-8")
        self.assertIn("no window", text)
        self.assertIn("test_faulthandler_writes_into_the_log", text)

    def test_a_crash_before_the_window_is_seen_next_time(self):
        folder = self.tmp
        old = folder / "startup-20260101-000000-1.log"
        old.write_text("+ 1.0s  graphics\nWindows fatal exception: access violation\n")
        os.utime(old, (time.time() - 50, time.time() - 50))
        now = self.mk(folder)
        self.assertTrue(startup.previous_start_crashed(folder, now.path))
        old.write_text("+ 1.0s  ready: the window has drawn\nFatal Python error: Segmentation fault\n")
        self.assertFalse(startup.previous_start_crashed(folder, now.path), "drawn first: not a startup crash")
        old.write_text("+ 1.0s  graphics\n+ 3.0s  exit\n")
        self.assertFalse(startup.previous_start_crashed(folder, now.path))


class Dialog(Tmp):
    def test_the_method_per_system(self):
        self.assertEqual(startup.dialog_method("win32"), "messagebox")
        self.assertEqual(startup.dialog_method("darwin"), "osascript")
        self.assertEqual(startup.dialog_method("linux", lambda t: "/usr/bin/zenity" if t == "zenity" else None), "zenity")
        self.assertEqual(startup.dialog_method("linux", lambda t: "/usr/bin/kdialog" if t == "kdialog" else None), "kdialog")
        self.assertEqual(startup.dialog_method("linux", lambda t: None), "stderr")

    def test_windows_message_box(self):
        windll = mock.MagicMock()
        self.assertEqual(startup.show_error("T", "text", "win32", windll=windll), "messagebox")
        args = windll.user32.MessageBoxW.call_args[0]
        self.assertEqual(args[1:3], ("text", "T"))
        self.assertTrue(args[3] & 0x10)

    def test_macos_osascript_gets_the_text_as_arguments(self):
        run = mock.MagicMock()
        self.assertEqual(startup.show_error("T", 'quote " and \\ back', "darwin", run=run), "osascript")
        cmd = run.call_args[0][0]
        self.assertEqual(cmd[0], "osascript")
        self.assertEqual(cmd[-2:], ['quote " and \\ back', "T"], "never spliced into the script")

    def test_linux_zenity_kdialog_and_stderr(self):
        run = mock.MagicMock()
        startup.show_error("T", "x", "linux", which=lambda t: "/z" if t == "zenity" else None, run=run)
        self.assertEqual(run.call_args[0][0][:3], ["zenity", "--error", "--no-markup"])
        startup.show_error("T", "x", "linux", which=lambda t: "/k" if t == "kdialog" else None, run=run)
        self.assertEqual(run.call_args[0][0][:2], ["kdialog", "--title"])
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            self.assertEqual(startup.show_error("T", "x", "linux", which=lambda t: None, run=run), "stderr")
        self.assertIn("x", err.getvalue())

    def test_a_failing_dialog_falls_back_to_stderr(self):
        run = mock.MagicMock(side_effect=OSError("no osascript"))
        with mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertEqual(startup.show_error("T", "x", "darwin", run=run), "stderr")

    def test_no_dialog_in_development_ci_or_offscreen(self):
        self.assertTrue(startup.dialogs_allowed({}, dev=False))
        self.assertFalse(startup.dialogs_allowed({}, dev=True))
        self.assertFalse(startup.dialogs_allowed({"CI": "true"}))
        self.assertFalse(startup.dialogs_allowed({"FORM_NO_DIALOG": "1"}))
        self.assertFalse(startup.dialogs_allowed({"QT_QPA_PLATFORM": "offscreen"}))

    def test_fail_logs_and_shows_one_line_the_log_and_the_issues_link(self):
        with mock.patch.dict(os.environ, {"FORM_LOG_DIR": str(self.tmp)}):
            shown = []
            try:
                raise RuntimeError("boom")
            except RuntimeError:
                how = startup.fail("Form Studio stopped while starting: RuntimeError", sys.exc_info(), env={},
                                   show=lambda t, x: shown.append((t, x)) or "messagebox")
        self.assertEqual(how, "messagebox")
        title, text = shown[0]
        self.assertIn("could not start", title)
        self.assertIn("RuntimeError", text.splitlines()[0])
        self.assertIn(str(startup.current().path), text)
        self.assertIn(startup.ISSUES_URL, text)
        self.assertIn("RuntimeError: boom", startup.current().path.read_text(encoding="utf-8"))
        with mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertEqual(startup.fail("x", env={"CI": "1"}, show=lambda *a: self.fail("no dialog in CI")), "stderr")


class Bundle(unittest.TestCase):
    def test_runs_from_inside_a_zip(self):
        for p in (r"C:\Users\Ana\AppData\Local\Temp\Temp1_FORM-windows-x64.zip\FORM\FORM.exe",
                  r"C:\Users\Ana\AppData\Local\Temp\7zO8A1B2C3D\FORM.exe",
                  r"C:\Users\Ana\AppData\Local\Temp\Rar$EXa1234.5678\FORM\FORM.exe"):
            self.assertIn("extract the whole zip", startup.zip_temp_run(p), p)
        for p in (r"C:\Program Files\Form Studio\FORM.exe", r"C:\Users\José Ñ\OneDrive - Firma\FORM\FORM.exe",
                  "/Applications/Form Studio.app/Contents/MacOS/FORM"):
            self.assertEqual(startup.zip_temp_run(p), "", p)

    def test_an_incomplete_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(startup.bundle_incomplete(Path(d)))
            (Path(d) / "form" / "app" / "qml").mkdir(parents=True)
            (Path(d) / "form" / "app" / "qml" / "Main.qml").write_text("")
            self.assertFalse(startup.bundle_incomplete(Path(d)))
        self.assertFalse(startup.bundle_incomplete(), "a checkout is not a bundle")

    def test_the_dialog_line_says_extract_the_zip(self):
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(startup, "bundle_incomplete", return_value=True):
            self.assertIn("Extract the whole zip", startup.exception_line(ImportError("No module named 'PySide6'")))
        self.assertEqual(startup.exception_line(KeyError("k")), "Form Studio stopped while starting: KeyError: 'k'")


class Console(unittest.TestCase):
    def test_which_flags_want_a_console(self):
        self.assertTrue(startup.wants_console(["--diagnose"]))
        self.assertTrue(startup.wants_console(["--version"]))
        self.assertFalse(startup.wants_console([]))
        self.assertFalse(startup.wants_console(["--project", "x"]))

    def test_attach_console_only_on_windows_and_only_empty_streams(self):
        self.assertFalse(startup.attach_console("darwin"))
        windll = mock.MagicMock()
        windll.kernel32.AttachConsole.return_value = 1
        opened = []
        pipe = io.StringIO()
        with mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", pipe):
            ok = startup.attach_console("win32", windll, opener=lambda *a, **k: opened.append(a) or io.StringIO())
            self.assertIs(sys.stderr, pipe, "a pipe the caller gave is kept")
        self.assertTrue(ok)
        windll.kernel32.AttachConsole.assert_called_with(-1)
        self.assertEqual(opened, [("CONOUT$", "w")])
        windll.kernel32.AttachConsole.return_value = 0          # started from Explorer: no console to attach
        self.assertFalse(startup.attach_console("win32", windll))


class Graphics(unittest.TestCase):
    def test_the_choice(self):
        c = startup.graphics_choice
        self.assertEqual(c(False, False, False, False, {}), (False, "default"))
        self.assertTrue(c(True, False, False, False, {})[0])
        self.assertTrue(c(False, False, False, False, {"FORM_SAFE_GRAPHICS": "1"})[0])
        self.assertTrue(c(False, False, False, False, {"QT_QUICK_BACKEND": "software"})[0])
        self.assertTrue(c(False, False, True, False, {})[0], "remembered")
        self.assertTrue(c(False, False, False, True, {})[0], "the last start crashed before drawing")
        self.assertFalse(c(False, True, True, True, {})[0], "--gpu-graphics wins")

    def test_apply(self):
        env = {}
        startup.apply_safe_graphics(env)
        self.assertEqual(env, {"QT_QUICK_BACKEND": "software", "FORM_SAFE_GRAPHICS": "1"})

    def test_fall_back_once_and_never_in_development(self):
        self.assertTrue(startup.should_fall_back(False, False, {}))
        self.assertFalse(startup.should_fall_back(True, False, {}), "already safe")
        self.assertFalse(startup.should_fall_back(False, True, {}), "development run")
        self.assertFalse(startup.should_fall_back(False, False, {"FORM_STARTUP_RETRY": "1"}), "only once")

    def test_relaunch_command(self):
        exe = r"C:\Users\Zoë Q\Form Studio\FORM.exe"
        self.assertEqual(startup.relaunch_command(["--project", "a b"], True, exe),
                         [exe, "--project", "a b", "--safe-graphics"])
        self.assertEqual(startup.relaunch_command(["--safe-graphics"], False, "/py"),
                         ["/py", "-m", "form.app", "--safe-graphics"])

    def test_backends(self):
        self.assertEqual(startup.graphics_backends("darwin"), ["metal", "opengl", "software"])
        self.assertEqual(startup.graphics_backends("win32", load=lambda n: n in ("d3d11.dll", "opengl32.dll")),
                         ["d3d11", "opengl", "software"])
        self.assertEqual(startup.graphics_backends("linux", find=lambda n: None), ["software"])


class Flags(Tmp):
    def test_version_and_diagnose(self):
        from form import shown_version
        from form.app.main import main
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["--version"]), 0)
        self.assertEqual(out.getvalue().strip(), f"Form Studio {shown_version()}")
        report = self.tmp / "diag.txt"
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"FORM_LOG_DIR": str(self.tmp), "FORM_DIAGNOSE_OUT": str(report)}), \
                redirect_stdout(out):
            self.assertEqual(main(["--diagnose"]), 0)
        text = out.getvalue()
        for key in ("startup log: ", "python: ", "qt: ", "graphics backends: ", "temporary or zip folder: "):
            self.assertIn(key, text)
        self.assertEqual(report.read_text(encoding="utf-8").strip(), text.strip())
        self.assertTrue(list(self.tmp.glob("diagnose-*.log")))

    def test_the_new_flags_parse(self):
        src = (ROOT / "form" / "app" / "main.py").read_text(encoding="utf-8")
        for flag in ("--safe-graphics", "--gpu-graphics", "--diagnose", "--version"):
            self.assertIn(f'"{flag}"', src)


class SingleInstance(unittest.TestCase):
    def test_name_is_per_user_and_data_folder(self):
        a = launch.instance_name("/data/a", "ana")
        self.assertEqual(a, launch.instance_name("/data/a", "ana"))
        self.assertNotEqual(a, launch.instance_name("/data/a", "bo"))
        self.assertNotEqual(a, launch.instance_name("/data/b", "ana"))
        self.assertRegex(a, r"^form-studio-[0-9a-f]{16}$")

    def test_only_a_persons_start(self):
        self.assertTrue(launch.single_instance_wanted(False, {}))
        self.assertFalse(launch.single_instance_wanted(True, {}), "development runs")
        self.assertFalse(launch.single_instance_wanted(False, {"FORM_MULTI_INSTANCE": "1"}))

    def test_children_and_the_cli_are_not_gui_starts(self):
        entry = _load(ROOT / "packaging" / "entry.py", "form_entry_test")
        self.assertTrue(entry._gui_start([]))
        self.assertTrue(entry._gui_start(["--safe-graphics"]))
        for argv in (["-m", "form.mcp_server"], ["-m", "form.meshguard"], ["cli", "status"], ["-I", "x.py"]):
            self.assertFalse(entry._gui_start(argv), argv)

    def test_a_second_start_hands_over(self):
        try:
            from PySide6.QtCore import QCoreApplication
        except ImportError:
            self.skipTest("no Qt")
        app = QCoreApplication.instance() or QCoreApplication([])
        name = launch.instance_name(tempfile.gettempdir(), f"test-{os.getpid()}")
        self.assertFalse(launch.hand_over(name, 200), "nobody runs yet")
        inst = launch.Instance(name)
        try:
            calls = []
            inst.on_activate = lambda: calls.append(1)
            self.assertTrue(launch.hand_over(name, 1000))
            t = time.time() + 3
            while not calls and time.time() < t:
                app.processEvents()
                time.sleep(0.01)
            self.assertEqual(calls, [1])
        finally:
            inst.close()
        self.assertFalse(launch.hand_over(name, 200), "closed: a new start runs")

    def test_app_id_on_windows_only(self):
        self.assertFalse(launch.set_app_id("darwin"))
        windll = mock.MagicMock()
        windll.shell32.SetCurrentProcessExplicitAppUserModelID.return_value = 0
        self.assertTrue(launch.set_app_id("win32", windll))
        windll.shell32.SetCurrentProcessExplicitAppUserModelID.assert_called_with(launch.APP_ID)

    def test_the_real_window_is_never_a_ghost_or_a_tool_window(self):
        from form.app.main import ghost_window
        for platform in ("win32", "darwin", "linux"):
            self.assertFalse(ghost_window(False, {"FORM_WINDOW_GHOST": "1"}, platform), platform)
        qml = (ROOT / "form" / "app" / "qml" / "Main.qml").read_text(encoding="utf-8")
        flags = next(ln for ln in qml.splitlines() if ln.strip().startswith("flags:"))
        self.assertNotIn("Tool", flags)
        self.assertNotIn("Frameless", flags)
        self.assertIn("icon.ico", (ROOT / "form" / "app" / "main.py").read_text(encoding="utf-8"))


class WindowsRuntime(unittest.TestCase):
    def setUp(self):
        self.wr = _load(ROOT / "packaging" / "winruntime.py", "form_winruntime_test")

    def test_missing_dlls_are_added_from_the_first_folder_that_has_them(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            (Path(a) / "msvcp140.dll").write_bytes(b"x")
            for n in self.wr.RUNTIME:
                (Path(b) / n).write_bytes(b"x")
            have = [("VCRUNTIME140.dll", "C:/py/vcruntime140.dll", "BINARY")]
            add = self.wr.missing_runtime(have, [Path(a), Path(b)])
            self.assertEqual({n for n, _, _ in add}, {"vcruntime140_1.dll", "msvcp140.dll"})
            self.assertEqual(dict((n, p) for n, p, _ in add)["msvcp140.dll"], str(Path(a) / "msvcp140.dll"))
            self.assertEqual(self.wr.missing_runtime(have + add, [Path(a)]), [])

    def test_a_dll_nowhere_stops_the_build(self):
        with tempfile.TemporaryDirectory() as a, self.assertRaises(SystemExit):
            self.wr.missing_runtime([], [Path(a)])

    def test_the_spec_adds_them_on_windows(self):
        spec = (ROOT / "packaging" / "form.spec").read_text(encoding="utf-8")
        self.assertIn("missing_runtime(a.binaries)", spec)
        self.assertIn("console=False", spec)


class Entry(Tmp):
    def test_an_exception_at_start_is_logged_and_reported(self):
        entry = _load(ROOT / "packaging" / "entry.py", "form_entry_test2")
        fake = types.ModuleType("form.app.main")

        def boom(argv):
            raise ImportError("DLL load failed while importing QtGui")
        fake.main = boom
        err = io.StringIO()
        with mock.patch.dict(sys.modules, {"form.app.main": fake}), mock.patch.object(sys, "argv", ["FORM"]), \
                mock.patch.dict(os.environ, {"FORM_LOG_DIR": str(self.tmp), "FORM_NO_DIALOG": "1"}), \
                mock.patch.object(sys, "stderr", err):
            self.assertEqual(entry.main(), 1)
        log = next(self.tmp.glob("startup-*.log")).read_text(encoding="utf-8")
        self.assertIn("ImportError: DLL load failed while importing QtGui", log)
        self.assertIn(startup.ISSUES_URL, err.getvalue())

    def test_the_fallback_report_needs_only_the_standard_library(self):
        entry = _load(ROOT / "packaging" / "entry.py", "form_entry_test3")
        with mock.patch.dict(os.environ, {"FORM_LOG_DIR": str(self.tmp), "FORM_NO_DIALOG": "1"}), \
                mock.patch.object(sys, "stderr", io.StringIO()) as err:
            try:
                raise ModuleNotFoundError("No module named 'form'")
            except ModuleNotFoundError as e:
                entry._fallback_report(e)
        self.assertIn("Extract the whole zip first", err.getvalue())
        self.assertIn("No module named 'form'", next(self.tmp.glob("startup-*.log")).read_text(encoding="utf-8"))


class EntryWhileUpdating(Tmp):
    """A FORM.exe started while the Windows installer replaces the files ({app}\\.updating, form-studio.iss): told,
    not left blank, and gone at once; a stale marker is ignored and removed."""

    def entry(self):
        return _load(ROOT / "packaging" / "entry.py", "form_entry_updating")

    def mark(self, pid="4242", age=0.0):
        p = self.tmp / ".updating"
        p.write_text(pid, encoding="ascii")
        if age:
            t = time.time() - age
            os.utime(p, (t, t))
        return p

    def test_no_marker_no_update(self):
        self.assertFalse(self.entry()._updating(str(self.tmp)))

    def test_a_marker_of_a_running_setup_holds(self):
        e, p = self.entry(), self.mark()
        self.assertTrue(e._updating(str(self.tmp), alive=lambda pid: pid == 4242))
        self.assertTrue(p.exists())

    def test_a_marker_whose_setup_has_gone_is_removed(self):
        e, p = self.entry(), self.mark()
        self.assertFalse(e._updating(str(self.tmp), alive=lambda pid: False))
        self.assertFalse(p.exists())

    def test_a_marker_older_than_ten_minutes_is_removed(self):
        e, p = self.entry(), self.mark(age=11 * 60)
        self.assertFalse(e._updating(str(self.tmp), alive=lambda pid: True))
        self.assertFalse(p.exists())

    def test_a_marker_without_a_process_id_holds_for_ten_minutes(self):
        e = self.entry()
        self.mark(pid="")
        self.assertTrue(e._updating(str(self.tmp), alive=lambda pid: False))

    def test_a_person_is_told_in_a_box_and_it_exits_at_once(self):
        e = self.entry()
        calls = []
        user32 = types.SimpleNamespace(MessageBoxW=lambda *a: calls.append(a) or 1)
        fake = types.SimpleNamespace(windll=types.SimpleNamespace(user32=user32))
        env = {k: v for k, v in os.environ.items() if k not in ("CI", "FORM_NO_DIALOG")}
        with mock.patch.dict(sys.modules, {"ctypes": fake}), mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(e._told_updating([], platform="win32"), 0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], "Form Studio is being updated and opens by itself when it has finished.")
        self.assertTrue(calls[0][3] & 0x40000, "in front of other windows")

    def test_a_tool_server_exits_with_a_line_and_no_box(self):
        e = self.entry()
        calls = []
        fake = types.SimpleNamespace(windll=types.SimpleNamespace(user32=types.SimpleNamespace(
            MessageBoxW=lambda *a: calls.append(a))))
        with mock.patch.dict(sys.modules, {"ctypes": fake}), mock.patch.object(sys, "stderr", io.StringIO()) as err:
            self.assertEqual(e._told_updating(["-m", "form.mcp_server"], platform="win32"), 1)
        self.assertEqual(calls, [])
        self.assertIn("being updated", err.getvalue())

    def test_main_checks_the_app_folder_before_importing_form(self):
        e = self.entry()
        self.mark()
        exe = self.tmp / "FORM.exe"
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", str(exe)), \
                mock.patch.object(sys, "argv", [str(exe), "-m", "form.mcp_server"]), \
                mock.patch.object(e, "_pid_alive", lambda pid: True), \
                mock.patch.object(e, "_run", side_effect=AssertionError("must not start")), \
                mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertEqual(e.main(), 1)

    def test_the_installer_writes_and_removes_the_marker(self):
        iss = (ROOT / "packaging" / "windows" / "form-studio.iss").read_text(encoding="utf-8")
        mark = iss[iss.index("procedure MarkUpdating"):iss.index("procedure UnmarkUpdating")]
        self.assertIn("ExpandConstant('{app}\\.updating')", mark)
        self.assertIn("IntToStr(GetCurrentProcessId)", mark, "its process id: a killed Setup's marker is stale")
        self.assertIn("DeleteFile(UpdatingMarker)", iss[iss.index("procedure UnmarkUpdating"):])
        step = iss[iss.index("procedure CurStepChanged"):iss.index("procedure DeinitializeSetup")]
        on = step[step.index("ssInstall"):step.index("ssPostInstall")]
        self.assertLess(on.index("MarkUpdating();"), on.index("StartWatcher();"), "marked before the copy starts")
        self.assertIn("UnmarkUpdating();", step[step.index("ssPostInstall"):])
        deinit = iss[iss.index("procedure DeinitializeSetup"):iss.index("procedure CurUninstallStepChanged")]
        self.assertIn("UnmarkUpdating();", deinit, "and after a cancel or a rollback")
        self.assertIn('Name: "{app}\\.updating"', iss[iss.index("[UninstallDelete]"):iss.index("[Code]")])

    def test_the_watcher_tells_a_person_and_still_ends_it_at_once(self):
        iss = (ROOT / "packaging" / "windows" / "form-studio.iss").read_text(encoding="utf-8")
        start = iss[iss.index("procedure StartWatcher"):iss.index("procedure StopWatcher")]
        self.assertIn("Form Studio is being updated and opens by itself when it ' +\n    'has finished.", start)
        self.assertIn("Popup(", start)
        self.assertIn("form.mcp_server", start, "not for a tool server")
        self.assertIn("$told", start, "once per install")
        self.assertIn("Start-Process", start, "in its own process: ending FORM.exe does not take the notice with it")
        body = start[start.index("ForEach-Object"):]
        self.assertLess(body.index("Stop-Process"), body.index("Start-Process"), "ended first, no grace period")
        self.assertIn('-Notice "', start)


if __name__ == "__main__":
    unittest.main()
