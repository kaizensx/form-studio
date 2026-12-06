"""Putting an update in place (form/appupdate.py): the helper scripts, the state before and after, the installer copy.

What 1.0.0 and 1.0.1 got wrong on Windows, each pinned here: the helper ran in the app folder (its working folder,
inherited from an app started from Explorer or the installer's shortcut), so its first `move` of that folder failed and
it exited without a word; previous.json and pending.json were changed before anything was moved; nothing was logged;
nothing started again. The Windows scripts are checked as text (no Windows here); the macOS / Linux script is run for
real on a fake app folder, with a fake app process that exits, including a move that fails and is rolled back.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from form import appupdate, config, updates

POSIX = os.name != "nt"


def cfg_for(tmp: Path) -> dict:
    c = {k: dict(v) for k, v in config.DEFAULTS.items()}
    c["data"]["dir"] = str(tmp / "data")
    return c


def fake_pid(seconds: float = 0.6) -> int:
    """A process that ends by itself, reaped as it ends (a zombie would still answer kill -0)."""
    p = subprocess.Popen(["sleep", str(seconds)])
    threading.Thread(target=p.wait, daemon=True).start()
    return p.pid


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-apply-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = cfg_for(self.tmp)
        self.root = appupdate.root(self.cfg)
        self.root.mkdir(parents=True)
        self.here = updates.__version__
        appupdate._exit.update(restarting=False, helper_pid=0, closing=None)
        self.addCleanup(appupdate._exit.update, restarting=False, helper_pid=0, closing=None)

    def app_folder(self, where: Path, word: str) -> Path:
        """A fake app: a folder with a program FORM that writes `word` to launched.txt when it starts."""
        where.mkdir(parents=True, exist_ok=True)
        exe = where / "FORM"
        exe.write_text(f"#!/bin/sh\necho {word} > '{self.tmp / 'launched.txt'}'\n", encoding="utf-8")
        exe.chmod(0o755)
        (where / "version.txt").write_text(word, encoding="utf-8")
        return where

    def pending(self, to: str = "9.9.9", mode: str = "swap") -> Path:
        staged = self.app_folder(self.root / to / "staged" / "FORM", "new")
        (self.root / "pending.json").write_text(json.dumps({"version": to, "staged": str(staged), "from": self.here,
                                                            "mode": mode}), encoding="utf-8")
        return staged

    def marker(self, **kw) -> dict:
        m = {"action": "apply", "version": "9.9.9", "from": self.here, "mode": "swap", "keep": "", "old": "",
             "log": str(self.root / appupdate.LOG), "pid": 999_999_9, "ts": time.time() - 3600, "helper_pid": 0}
        m.update(kw)
        (self.root / appupdate.APPLYING).write_text(json.dumps(m), encoding="utf-8")
        return m

    def log(self, *lines):
        (self.root / appupdate.LOG).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def wait_for(self, p: Path, seconds=10.0) -> str:
        end = time.time() + seconds
        while time.time() < end:
            if p.exists() and p.read_text(encoding="utf-8").strip():
                return p.read_text(encoding="utf-8").strip()
            time.sleep(0.05)
        return ""


class WindowsScripts(Fixture):
    def helper(self, mode="swap"):
        current = Path("C:/Users/Jos\u00e9/Downloads/FORM")
        with mock.patch.dict(os.environ, {"_PYI_APPLICATION_HOME_DIR": "x", "_MEIPASS2": "y"}):
            return current, appupdate.helper(self.cfg, current, Path("C:/Users/Jos\u00e9/FORM/.updates/9.9.9/staged/FORM"),
                                             Path("C:/Users/Jos\u00e9/FORM/.updates/previous/1.0.1"), 4242,
                                             action="apply", version="9.9.9", mode=mode, platform_name="win32",
                                             exe_name="FORM.exe")

    def test_the_helper_runs_outside_the_app_folder_and_takes_paths_from_the_environment(self):
        current, h = self.helper()
        text = h["script"].read_bytes().decode("ascii")
        env = h["env"]
        self.assertEqual(Path(env["FU_CWD"]), self.root)                 # the updates folder, never the app's
        self.assertEqual(h["cwd"], self.root)
        self.assertIn('cd /d "%FU_CWD%"', text)
        self.assertNotIn("Jos\u00e9", text)                               # no path in the text: any language is safe
        self.assertNotIn("C:/", text)
        self.assertEqual(env["FU_APP"], str(current))
        self.assertEqual(env["FU_OLD"], str(current.with_name("FORM.form-old")))   # a rename within its own parent
        self.assertEqual(env["FU_PID"], "4242")
        self.assertEqual(env["FU_EXE"], "FORM.exe")
        self.assertFalse(any(k.startswith(("_PYI_", "_MEIPASS")) for k in env))   # PyInstaller's markers are not passed on
        self.assertEqual(env["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        self.assertTrue(text.startswith("@echo off\r\n"))
        for label in (":wait_app", ":app_closed", ":aside", ":place", ":place_copy", ":place_failed", ":restore",
                      ":relaunch", ":who", ":log"):
            self.assertIn("\r\n" + label + "\r\n", text, label)

    def test_it_waits_for_the_app_retries_logs_and_rolls_back(self):
        text = self.helper()[1]["script"].read_bytes().decode("ascii")
        # waits for the process; ends it only once the app said it is closing; never changes anything otherwise
        self.assertIn('tasklist /FI "PID eq %FU_PID%" /NH 2>NUL | find "%FU_PID%" >NUL || goto app_closed', text)
        self.assertIn('if exist "%FU_CLOSING%" if %waited% GEQ 60 goto app_stuck', text)
        self.assertIn("taskkill /F /T /PID %FU_PID%", text)
        self.assertIn("RESULT failed Form Studio did not close, so nothing was changed.", text)
        self.assertIn("ping -n 2 127.0.0.1 >NUL", text)                 # timeout needs a console the helper lacks
        self.assertNotIn("timeout /t", text)
        # the move aside is retried for 90 s, and says who holds the folder
        self.assertIn('move "%FU_APP%" "%FU_OLD%" >>"%FU_LOG%" 2>&1 && goto aside_ok', text)
        self.assertIn("if %tries% GEQ 45 goto aside_failed", text)
        self.assertIn("call :who", text)
        self.assertIn("in use by", text)
        # a stale folder of the same name is never moved into: it is removed or another name is taken
        self.assertIn('if exist "%FU_OLD%" set "FU_OLD=%FU_OLD%-%RANDOM%"', text)
        # the new copy: moved, retried, then copied with robocopy
        self.assertIn('move "%FU_NEW%" "%FU_APP%"', text)
        self.assertIn('robocopy "%FU_NEW%" "%FU_APP%" /E', text)
        self.assertIn("if errorlevel 8 goto place_failed", text)
        self.assertIn('if not exist "%FU_APP%\\%FU_EXE%" goto place_failed', text)
        # rollback: the half-placed copy goes, the old one comes back and starts again
        rb = text[text.index(":place_failed"):]
        self.assertIn('rmdir /S /Q "%FU_APP%"', rb)
        self.assertIn('move "%FU_OLD%" "%FU_APP%"', rb)
        self.assertIn("goto relaunch", rb)
        self.assertIn('start "" /D "%FU_APP%" "%FU_APP%\\%FU_EXE%"', text[text.index(":relaunch"):])
        # every outcome is written, once, for the next start to read
        self.assertIn('>>"%FU_LOG%" echo RESULT ok', text)
        self.assertEqual(text.count("RESULT ok"), 1)
        self.assertIn('>>"%FU_LOG%" echo KEPT "%FU_KEEP%"', text)
        self.assertIn('>>"%FU_LOG%" echo %date% %time% %*', text)
        # the success path writes its result before it starts the app (which reads it)
        self.assertLess(text.index("echo RESULT ok"), text.index('start "" /D "%FU_APP%"'))
        # nothing unquoted could split on & or ) in a path
        for line in text.split("\r\n"):
            for var in ("%FU_APP%", "%FU_NEW%", "%FU_OLD%", "%FU_KEEP%", "%FU_LOG%"):
                for i in range(line.count(var)):
                    pos = [j for j in range(len(line)) if line.startswith(var, j)][i]
                    self.assertEqual(line[:pos].count('"') % 2, 1, f"unquoted {var}: {line}")

    def test_an_installer_copy_runs_the_new_installer_silently(self):
        current, h = self.helper(mode="installer")
        text = h["script"].read_bytes().decode("ascii")
        self.assertIn('start "" /wait "%FU_NEW%" /SILENT /SP- /SUPPRESSMSGBOXES /NOCANCEL /NORESTART /CLOSEAPPLICATIONS '
                      '/FORCECLOSEAPPLICATIONS /NORESTARTAPPLICATIONS /DIR="%FU_APP%" /LOG="%FU_SETUPLOG%"', text)
        # its progress window shows for the 1-3 minutes of the copy (/VERYSILENT left the screen empty), and nothing
        # asks: no wizard page, no startup prompt, no message box, no "Exit Setup?" box
        self.assertNotIn("/VERYSILENT", text)
        for arg in ("/SILENT", "/SP-", "/SUPPRESSMSGBOXES", "/NOCANCEL", "/NORESTART"):
            self.assertIn(arg, appupdate.INNO_ARGS)
        self.assertIn('if not "%rc%"=="0" goto setup_failed', text)
        self.assertNotIn('move "%FU_APP%"', text)                       # never swaps an installed folder
        self.assertIn("RESULT failed The installer stopped with code %rc%", text)
        self.assertTrue(h["env"]["FU_SETUPLOG"].endswith("setup-9.9.9.log"))

    def test_the_app_says_it_opens_again_by_itself_before_it_closes(self):
        text = appupdate.closing_notice("installer", platform_name="win32")
        self.assertIn("opens again by itself", text)
        self.assertIn("1 to 3 minutes", text)
        self.assertIn("progress window", text)
        swap = appupdate.closing_notice("swap", platform_name="darwin")
        self.assertIn("opens again by itself", swap)
        self.assertIn("new version", swap)
        self.assertNotIn("minutes", swap)
        self.assertIn("earlier version back", appupdate.closing_notice("swap", "rollback", platform_name="win32"))

    def test_the_helper_never_runs_inside_the_app_folder(self):
        cfg = cfg_for(self.tmp / "app")                                  # a portable copy with its data inside
        app = self.tmp / "app"
        self.assertNotEqual(appupdate._cwd_for(cfg, app), appupdate.root(cfg))
        self.assertEqual(appupdate._cwd_for(self.cfg, app), self.root)

    def test_spawn_gives_the_helper_its_own_folder_and_no_console_windows(self):
        _current, h = self.helper()
        seen = {}

        class P:
            pid = 77

        def popen(args, **kw):
            seen.update(kw, args=args)
            return P()
        with mock.patch.object(appupdate.sys, "platform", "win32"), \
                mock.patch.object(appupdate.subprocess, "Popen", popen), \
                mock.patch.object(appupdate.subprocess, "CREATE_NO_WINDOW", 0x08000000, create=True), \
                mock.patch.object(appupdate.subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, create=True), \
                mock.patch.object(appupdate.subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000, create=True), \
                mock.patch.object(appupdate.subprocess, "DETACHED_PROCESS", 0x8, create=True):
            self.assertEqual(appupdate._spawn(h), 77)
        self.assertEqual(seen["cwd"], str(self.root))
        self.assertEqual(seen["args"][:3], ["cmd", "/d", "/c"])
        self.assertFalse(seen["creationflags"] & 0x8)                   # no DETACHED_PROCESS
        self.assertTrue(seen["creationflags"] & 0x08000000)
        self.assertIs(seen["env"], h["env"])


class ApplyState(Fixture):
    def test_apply_changes_no_state_before_the_helper_says_it_worked(self):
        staged = self.pending()
        current = self.app_folder(self.tmp / "installed" / "Form Studio", "old")
        (self.root / appupdate.OUTCOME).write_text('{"state": "failed"}', encoding="utf-8")
        with mock.patch.object(appupdate, "current_location", return_value=current):
            out = appupdate.apply(self.cfg, start=False, pid=4242)
        self.assertTrue((self.root / "pending.json").exists())            # still waiting: a failure can be retried
        self.assertFalse((self.root / "previous.json").exists())          # nothing was kept yet
        self.assertFalse((self.root / appupdate.OUTCOME).exists())        # the old failure note goes with a new try
        m = json.loads((self.root / appupdate.APPLYING).read_text(encoding="utf-8"))
        self.assertEqual((m["action"], m["version"], m["from"], m["pid"]), ("apply", "9.9.9", self.here, 4242))
        self.assertEqual(m["staged"], str(staged))
        self.assertIn("Closing Form Studio to put 9.9.9 in place", out["text"])
        self.assertFalse(appupdate.restarting())                         # start=False: no helper, no exit
        with mock.patch.object(appupdate, "current_location", return_value=current):
            with self.assertRaises(appupdate.UpdateError):                # never twice at once
                appupdate.apply(self.cfg, start=False, pid=4242)

    def test_a_helper_that_cannot_start_leaves_nothing_behind(self):
        self.pending()
        current = self.app_folder(self.tmp / "installed" / "Form Studio", "old")
        with mock.patch.object(appupdate, "current_location", return_value=current), \
                mock.patch.object(appupdate, "_spawn", side_effect=OSError("blocked")):
            with self.assertRaises(appupdate.UpdateError) as c:
                appupdate.apply(self.cfg)
        self.assertIn("Nothing was changed", str(c.exception))
        self.assertFalse((self.root / appupdate.APPLYING).exists())
        self.assertTrue((self.root / "pending.json").exists())
        self.assertFalse(appupdate.restarting())

    def test_the_closing_process_does_not_settle_its_own_update(self):
        self.pending()
        self.marker(pid=os.getpid())
        self.assertEqual(appupdate._settle(self.cfg), "running")
        self.assertTrue((self.root / appupdate.APPLYING).exists())
        self.assertTrue((self.root / "pending.json").exists())

    def test_success_is_recorded_by_the_new_version(self):
        self.pending()
        keep = self.app_folder(self.root / "previous" / self.here, "old")
        self.marker(keep=str(keep))
        self.log("x helper started", f'KEPT "{keep}"', "RESULT ok")
        with mock.patch.object(updates, "__version__", "9.9.9"):
            self.assertIn("ok", appupdate.reconcile(self.cfg))
            prev = json.loads((self.root / "previous.json").read_text(encoding="utf-8"))
            self.assertEqual((prev["version"], prev["replaced_by"], prev["folder"]), (self.here, "9.9.9", str(keep)))
            self.assertFalse((self.root / "pending.json").exists())
            self.assertFalse((self.root / appupdate.APPLYING).exists())
            self.assertFalse((self.root / "9.9.9").exists())             # the staged copy was moved; its folder goes
            self.assertEqual(appupdate.status(self.cfg)["previous"]["version"], self.here)
            once = appupdate.announce(self.cfg)
            self.assertEqual((once["state"], once["text"]), ("ok", "Form Studio 9.9.9 is in place."))
            self.assertIsNone(appupdate.announce(self.cfg))              # said once

    def test_success_without_a_result_line_is_read_from_the_running_version(self):
        self.pending()
        self.marker()
        self.log("x the new copy is in place")                           # the helper was ended after the swap
        with mock.patch.object(updates, "__version__", "9.9.9"):
            self.assertIn("ok", appupdate.reconcile(self.cfg))
        self.assertEqual(appupdate.outcome(self.cfg)["state"], "ok")

    def test_a_failure_keeps_the_update_waiting_and_says_why(self):
        staged = self.pending()
        self.marker()
        self.log("x could not move the app folder aside",
                 "in use by FORM (process 5120) C:\\Users\\u\\Downloads\\FORM\\FORM.exe",
                 "RESULT failed The app folder is still in use by another program, so nothing was changed.")
        self.assertEqual(appupdate.reconcile(self.cfg), ["failed"])
        o = appupdate.outcome(self.cfg)
        self.assertEqual(o["state"], "failed")
        self.assertTrue(o["text"].startswith("The update to 9.9.9 could not be put in place: The app folder is still "
                                             "in use"), o["text"])
        self.assertIn("FORM (process 5120)", o["text"])
        self.assertTrue(o["text"].endswith("Your version is unchanged."))
        st = appupdate.status(self.cfg)
        self.assertEqual(st["pending"]["staged"], str(staged))           # Retry puts the same download in place
        self.assertIsNone(st["previous"])
        self.assertEqual(st["outcome"]["state"], "failed")
        self.assertEqual(appupdate.announce(self.cfg)["state"], "failed")
        self.assertIsNotNone(appupdate.status(self.cfg)["outcome"])     # stays in Settings until dismissed
        self.assertIsNone(appupdate.dismiss(self.cfg)["outcome"])

    def test_an_installer_code_is_put_in_words(self):
        self.pending(mode="installer")
        self.marker(mode="installer")
        self.log("RESULT failed The installer stopped with code 5 (its log: \"x\").")
        appupdate.reconcile(self.cfg)
        self.assertIn("still in use", appupdate.outcome(self.cfg)["text"])

    def test_a_helper_that_stopped_without_a_word(self):
        self.pending()
        self.marker()
        self.log("x helper started", "x waiting for Form Studio, process 1, to close")
        appupdate.reconcile(self.cfg)
        o = appupdate.outcome(self.cfg)
        self.assertIn("the helper stopped before it finished", o["text"])
        self.assertIn("waiting for Form Studio", o["text"])

    def test_a_helper_still_at_work_is_left_alone(self):
        self.pending()
        self.marker(ts=time.time() - 5, helper_pid=os.getpid())         # a live helper, a moment ago
        self.assertEqual(appupdate.reconcile(self.cfg), [])
        self.assertTrue((self.root / appupdate.APPLYING).exists())
        self.assertIsNotNone(appupdate.status(self.cfg)["applying"])

    def test_state_from_another_version_is_cleared_quietly(self):
        self.pending()
        self.marker(**{"from": "0.0.1", "version": "0.0.2"})
        self.log("RESULT failed x")
        self.assertNotIn("failed", appupdate.reconcile(self.cfg))
        self.assertFalse((self.root / appupdate.APPLYING).exists())
        self.assertIsNone(appupdate.outcome(self.cfg))

    def test_an_installer_update_keeps_no_earlier_copy(self):
        self.pending(mode="installer")
        (self.root / "previous.json").write_text(json.dumps({"version": "0.9", "folder": str(self.tmp),
                                                             "replaced_by": self.here}), encoding="utf-8")
        self.marker(mode="installer")
        self.log("RESULT ok")
        with mock.patch.object(updates, "__version__", "9.9.9"):
            appupdate.reconcile(self.cfg)
            self.assertFalse((self.root / "previous.json").exists())
            self.assertIsNone(appupdate.status(self.cfg)["previous"])

    def test_a_rollback_is_recorded_the_other_way_round(self):
        keep = self.app_folder(self.root / "previous" / "9.9.9", "newer")
        self.marker(action="rollback", version="0.0.1", keep=str(keep))
        self.log(f"KEPT {keep}", "RESULT ok")
        with mock.patch.object(updates, "__version__", "0.0.1"):
            appupdate.reconcile(self.cfg)
            prev = json.loads((self.root / "previous.json").read_text(encoding="utf-8"))
            self.assertEqual((prev["version"], prev["replaced_by"], prev.get("rollback")), (self.here, "0.0.1", True))
            self.assertEqual(appupdate.outcome(self.cfg)["text"], "Back on Form Studio 0.0.1.")

    def test_what_the_old_updater_left_is_cleared(self):
        # 1.0.0's helper failed to move the folder: previous.json (written too early) names a folder that was never
        # made, the staged 1.0.1 stays, pending.json is gone. A newer version clears all of it.
        old_stage = self.app_folder(self.root / "1.0.1" / "staged" / "FORM", "x")
        (self.root / "previous").mkdir()
        (self.root / "previous.json").write_text(json.dumps({"version": "1.0.0", "replaced_by": "1.0.1",
                                                             "folder": str(self.root / "previous" / "1.0.0")}),
                                                 encoding="utf-8")
        future = self.root / "99.0.0" / "download"
        future.mkdir(parents=True)                                       # a resumable download of a newer version
        with mock.patch.object(updates, "__version__", "1.0.2"):
            appupdate.reconcile(self.cfg)
        self.assertFalse((self.root / "previous.json").exists())
        self.assertFalse(old_stage.exists())
        self.assertTrue(future.exists())


class InstallerCopy(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-inno-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_found_by_its_uninstaller_or_its_registry_entry(self):
        app = self.tmp / "Form Studio"
        app.mkdir()
        self.assertFalse(updates.setup_installed(app, "win32", True, locations=[]))
        self.assertTrue(updates.setup_installed(app, "win32", True, locations=[str(app) + os.sep]))
        (app / "unins000.exe").write_bytes(b"MZ")
        self.assertTrue(updates.setup_installed(app, "win32", True, locations=[]))
        self.assertFalse(updates.setup_installed(app, "darwin", True, locations=[]))
        self.assertFalse(updates.setup_installed(app, "win32", False, locations=[]))      # a source checkout

    def test_the_installer_asset_is_chosen_for_an_installer_copy(self):
        assets = [{"name": n, "url": "u/" + n} for n in (
            "FORM-windows-x64.zip", "FormStudio-1.0.2-windows-x64-setup.exe", "FormStudio-windows-x64-setup.exe",
            "SHA256SUMS")]
        with mock.patch.object(updates.sys, "platform", "win32"):
            self.assertEqual(updates.pick_asset(assets, "1.0.2", True)["name"], "FormStudio-1.0.2-windows-x64-setup.exe")
            self.assertEqual(updates.pick_asset(assets[:1] + assets[2:], "1.0.2", True)["name"],
                             "FormStudio-windows-x64-setup.exe")
            self.assertEqual(updates.pick_asset(assets, "1.0.2", False)["name"], "FORM-windows-x64.zip")
            self.assertEqual(updates.pick_asset(assets[:1], "1.0.2", True)["name"], "FORM-windows-x64.zip")
            portable = [{"name": "FORM-windows-x64-portable.zip", "url": "p"}]
            self.assertEqual(updates.pick_asset(portable, "1.0.2", False)["name"], "FORM-windows-x64-portable.zip")

    def test_the_check_offers_the_installer(self):
        latest = {"version": "1.0.2", "name": "Form Studio 1.0.2", "assets": [
            {"name": "FORM-windows-x64.zip", "url": "z"}, {"name": "FormStudio-1.0.2-windows-x64-setup.exe", "url": "s"},
            {"name": "SHA256SUMS", "url": "sums"}]}
        with mock.patch.object(updates.sys, "platform", "win32"), \
                mock.patch.object(updates, "setup_installed", return_value=True):
            out = updates._finish({"current": "1.0.1"}, latest, 0)
        self.assertEqual((out["download"]["name"], out["install"], out["sums_url"]),
                         ("FormStudio-1.0.2-windows-x64-setup.exe", "installer", "sums"))

    def test_an_installer_download_is_staged_as_it_is(self):
        tmp = self.tmp
        cfg = cfg_for(tmp)
        setup = tmp / "FormStudio-9.9.9-windows-x64-setup.exe"
        setup.write_bytes(b"MZ installer")
        import hashlib
        sums = tmp / "SHA256SUMS"
        sums.write_text(f"{hashlib.sha256(setup.read_bytes()).hexdigest()}  {setup.name}\n", encoding="utf-8")
        info = {"available": True, "latest": "9.9.9", "download": {"name": setup.name, "url": setup.as_uri()},
                "sums_url": sums.as_uri(), "release": {"notes": ""}}
        # "MZ installer" is no program: Windows' Get-AuthenticodeSignature answers UnknownError for it, which the
        # updater rightly refuses (nightly 12-03). This test is about staging; the stand-in is read as unsigned.
        unsigned = {"signed": False, "valid": False, "kind": "", "text": "Not signed."}
        with mock.patch.dict(os.environ, {appupdate.TEST_FILES_ENV: "1"}), \
                mock.patch.object(appupdate, "running_signature", return_value=None), \
                mock.patch.object(appupdate, "signature", return_value=unsigned):
            rec = appupdate.prepare(cfg, info)
        self.assertEqual(rec["mode"], "installer")
        self.assertTrue(Path(rec["staged"]).is_file())
        self.assertEqual(Path(rec["staged"]).read_bytes(), b"MZ installer")


@unittest.skipUnless(POSIX, "the POSIX helper")
class PosixSwapForReal(Fixture):
    """The macOS / Linux helper, run by /bin/sh on a fake app folder, with a fake app process that exits."""

    def go(self, h, timeout=60):
        r = subprocess.run(["/bin/sh", str(h["script"])], cwd=h["cwd"], env=h["env"], timeout=timeout,
                           capture_output=True, text=True)
        return r.returncode, (self.root / appupdate.LOG).read_text(encoding="utf-8")

    def test_update_then_roll_back(self):
        self.pending()
        current = self.app_folder(self.tmp / "Applications" / "Form Studio", "old")
        with mock.patch.object(appupdate, "current_location", return_value=current), \
                mock.patch.object(sys, "executable", str(current / "FORM")):
            appupdate.apply(self.cfg, start=False, pid=fake_pid())
            m = json.loads((self.root / appupdate.APPLYING).read_text(encoding="utf-8"))
            h = {"script": Path(m["script"]), "cwd": self.root, "env": appupdate.helper_env()}
            text = h["script"].read_text(encoding="utf-8")
            self.assertIn(f"cd '{self.root}'", text)
            rc, log = self.go(h)
        self.assertEqual(rc, 0, log)
        self.assertIn("Form Studio has closed", log)
        self.assertIn("RESULT ok", log)
        self.assertIn("working folder: " + str(self.root), log)
        self.assertEqual((current / "version.txt").read_text(encoding="utf-8"), "new")
        self.assertEqual(self.wait_for(self.tmp / "launched.txt"), "new")          # the new copy started
        with mock.patch.object(updates, "__version__", "9.9.9"):
            appupdate.reconcile(self.cfg)
            st = appupdate.status(self.cfg)
            self.assertEqual(st["previous"]["version"], self.here)
            self.assertEqual(Path(st["previous"]["folder"], "version.txt").read_text(encoding="utf-8"), "old")
            (self.tmp / "launched.txt").unlink()
            with mock.patch.object(appupdate, "current_location", return_value=current), \
                    mock.patch.object(sys, "executable", str(current / "FORM")):
                appupdate.rollback(self.cfg, start=False, pid=fake_pid())
            m = json.loads((self.root / appupdate.APPLYING).read_text(encoding="utf-8"))
            rc, log = self.go({"script": Path(m["script"]), "cwd": self.root, "env": appupdate.helper_env()})
        self.assertEqual(rc, 0, log)
        self.assertEqual((current / "version.txt").read_text(encoding="utf-8"), "old")
        self.assertEqual(self.wait_for(self.tmp / "launched.txt"), "old")

    def test_a_move_that_fails_puts_the_old_copy_back_and_starts_it(self):
        staged = self.pending()
        current = self.app_folder(self.tmp / "Applications" / "Form Studio", "old")
        os.chmod(staged.parent, 0o555)                                   # the new copy cannot leave its folder
        self.addCleanup(os.chmod, staged.parent, 0o755)
        with mock.patch.object(appupdate, "current_location", return_value=current), \
                mock.patch.object(sys, "executable", str(current / "FORM")):
            appupdate.apply(self.cfg, start=False, pid=fake_pid())
        m = json.loads((self.root / appupdate.APPLYING).read_text(encoding="utf-8"))
        rc, log = self.go({"script": Path(m["script"]), "cwd": self.root, "env": appupdate.helper_env()})
        self.assertEqual(rc, 1, log)
        self.assertIn("putting the old one back", log)
        self.assertIn("RESULT failed The new version could not be put in place", log)
        self.assertEqual((current / "version.txt").read_text(encoding="utf-8"), "old")   # unchanged
        self.assertEqual(self.wait_for(self.tmp / "launched.txt"), "old")                # and started again
        appupdate.reconcile(self.cfg)                                    # the old version's next start
        o = appupdate.outcome(self.cfg)
        self.assertEqual(o["state"], "failed")
        self.assertIn("Your version is unchanged", o["text"])
        self.assertIsNotNone(appupdate.status(self.cfg)["pending"])     # Retry is possible

    def values(self, current: Path, new: Path, pid: int, **kw) -> dict:
        v = {"pid": pid, "app": current, "new": new, "keep": self.root / "previous" / "x", "check": current / "FORM",
             "log": self.root / appupdate.LOG, "closing": self.root / appupdate.CLOSING, "cwd": self.root,
             "launch": '(cd "$APP" && "$CHECK")', "action": "apply", "version": "9.9.9"}
        v.update(kw)
        return v

    def run_values(self, v: dict):
        p = self.root / "apply-update.sh"
        p.write_text(appupdate.posix_script(v), encoding="utf-8")
        return self.go({"script": p, "cwd": self.root, "env": appupdate.helper_env()})

    def test_a_locked_app_folder_changes_nothing_and_starts_the_app_again(self):
        new = self.pending()
        current = self.app_folder(self.tmp / "Locked" / "Form Studio", "old")
        os.chmod(current.parent, 0o555)                                  # the app cannot be moved aside
        self.addCleanup(os.chmod, current.parent, 0o755)
        rc, log = self.run_values(self.values(current, new, fake_pid(0.2), tries=2))
        self.assertEqual(rc, 1, log)
        self.assertIn("RESULT failed The app could not be moved aside", log)
        self.assertEqual((current / "version.txt").read_text(encoding="utf-8"), "old")
        self.assertTrue(new.exists())
        self.assertEqual(self.wait_for(self.tmp / "launched.txt"), "old")

    def test_an_app_that_never_closes_is_left_alone(self):
        new = self.pending()
        current = self.app_folder(self.tmp / "A" / "Form Studio", "old")
        rc, log = self.run_values(self.values(current, new, fake_pid(30), give_up=2))
        self.assertEqual(rc, 1, log)
        self.assertIn("RESULT failed Form Studio did not close", log)
        self.assertEqual((current / "version.txt").read_text(encoding="utf-8"), "old")
        self.assertFalse((self.tmp / "launched.txt").exists())

    def test_an_app_that_hangs_while_closing_is_ended(self):
        new = self.pending()
        current = self.app_folder(self.tmp / "A" / "Form Studio", "old")
        (self.root / appupdate.CLOSING).write_text("1", encoding="utf-8")
        p = subprocess.Popen(["sleep", "30"])
        threading.Thread(target=p.wait, daemon=True).start()
        rc, log = self.run_values(self.values(current, new, p.pid, kill_after=2))
        self.assertEqual(rc, 0, log)
        self.assertIn("ending process", log)
        self.assertEqual((current / "version.txt").read_text(encoding="utf-8"), "new")


class ClosingForAnUpdate(unittest.TestCase):
    def tearDown(self):
        appupdate._exit.update(restarting=False, helper_pid=0, closing=None)

    def test_nothing_happens_without_an_update(self):
        with mock.patch.object(appupdate.os, "_exit") as ex, mock.patch.object(appupdate.threading, "Timer") as t:
            appupdate.exit_guard()
            appupdate.finish_exit(0)
        ex.assert_not_called()
        t.assert_not_called()

    def test_closing_for_an_update_ends_for_certain(self):
        tmp = Path(tempfile.mkdtemp(prefix="form-exit-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        appupdate._exit.update(restarting=True, helper_pid=1, closing=tmp / "closing.flag")
        with mock.patch.object(appupdate.os, "_exit") as ex, mock.patch.object(appupdate.threading, "Timer") as t, \
                mock.patch.object(appupdate, "end_children", return_value=[]) as kids:
            appupdate.exit_guard(seconds=7)
            self.assertTrue((tmp / "closing.flag").exists())              # the helper may end a hang from here on
            t.assert_called_once()
            self.assertEqual(t.call_args[0][0], 7)
            kids.assert_called()
            appupdate.finish_exit(3)
            ex.assert_called_once_with(3)

    def test_the_helper_is_not_ended_with_the_children(self):
        appupdate._exit.update(restarting=True, helper_pid=11, closing=None)
        calls = []
        with mock.patch.object(appupdate.sys, "platform", "win32"), \
                mock.patch.object(appupdate, "_children_win", return_value=[11, 12]), \
                mock.patch.object(appupdate.subprocess, "run", lambda a, **k: calls.append(a)):
            self.assertEqual(appupdate.end_children(), [12])
        self.assertEqual(calls, [["taskkill", "/F", "/T", "/PID", "12"]])


class UpdateSheetStaysInTheApp(unittest.TestCase):
    """The update chip, the palette and About open the update sheet. For the packaged app its button downloads the update
    in the app and opens Settings › Updates & network (Restart to update); it never sends you to a browser download."""

    def test_packaged_button_downloads_in_the_app(self):
        qml = (Path(__file__).resolve().parent.parent / "form" / "app" / "qml" / "Form" / "UpdateSheet.qml").read_text(encoding="utf-8")
        i = qml.index("function accept()")
        body = qml[i:qml.index("}", qml.index("Store.installUpdate()", i))]
        self.assertIn('"/updates/download"', body)
        self.assertIn('openSettings("updates")', body)
        self.assertNotIn("openLink", body)


if __name__ == "__main__":
    unittest.main()
