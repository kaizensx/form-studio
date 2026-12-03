"""`claude` on the person's own PATH (form/userpath.py). The official Claude Code installer for Windows puts claude.exe
in %USERPROFILE%\\.local\\bin and does not add that folder to PATH; Form Studio found it (its own process), the person's
terminal did not. Windows: the folder goes into the user PATH in the registry, once, keeping every entry, and Windows
is told. macOS and Linux: nothing is edited; the row says the one line that adds it. The same for npm's global folder.
The registry is a stand-in here; nothing on this computer is changed."""
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from form import installer, userpath


class Registry:
    """HKCU and HKLM Path as two strings."""

    def __init__(self, user="", machine=""):
        self.user, self.machine, self.writes, self.broadcasts = user, machine, [], 0

    def read(self, machine=False):
        v = self.machine if machine else self.user
        return v, (2 if v else None)

    def write(self, value):
        self.user = value
        self.writes.append(value)

    def broadcast(self):
        self.broadcasts += 1

    def patch(self, case):
        for name, fn in (("_reg_read", self.read), ("_reg_write", self.write), ("_broadcast", self.broadcast)):
            p = mock.patch.object(userpath, name, fn)
            p.start()
            case.addCleanup(p.stop)


class Merge(unittest.TestCase):
    def test_appends_once_and_keeps_every_entry(self):
        cur = r"%USERPROFILE%\AppData\Local\Microsoft\WindowsApps;C:\Tools;"
        self.assertEqual(userpath.merged(cur, r"C:\Users\Ana\.local\bin"),
                         cur + r"C:\Users\Ana\.local\bin")
        self.assertEqual(userpath.merged(r"C:\Tools", r"C:\Users\Ana\.local\bin"), r"C:\Tools;C:\Users\Ana\.local\bin")
        self.assertEqual(userpath.merged("", r"C:\x"), r"C:\x")
        for same in (r"c:\users\ana\.local\bin", "C:\\Users\\Ana\\.local\\bin\\", "C:/Users/Ana/.local/bin",
                     '"C:\\Users\\Ana\\.local\\bin"'):
            self.assertIsNone(userpath.merged(r"C:\Tools;" + same, r"C:\Users\Ana\.local\bin"), same)

    def test_a_variable_that_expands_to_it_counts(self):
        with mock.patch.dict(os.environ, {"FORMTESTHOME": r"C:\Users\Ana"}):
            self.assertIsNone(userpath.merged(r"%FORMTESTHOME%\.local\bin", r"C:\Users\Ana\.local\bin"))


class Windows(unittest.TestCase):
    D = r"C:\Users\Ana\.local\bin"

    def setUp(self):
        userpath.reset()
        self.addCleanup(userpath.reset)

    def test_adds_to_the_user_path_once_and_tells_windows(self):
        reg = Registry(user=r"%USERPROFILE%\AppData\Local\Microsoft\WindowsApps", machine=r"C:\Windows\system32")
        reg.patch(self)
        self.assertTrue(userpath.add_to_user_path(self.D))
        self.assertEqual(reg.writes, [r"%USERPROFILE%\AppData\Local\Microsoft\WindowsApps;" + self.D])
        self.assertEqual(reg.broadcasts, 1)
        self.assertFalse(userpath.add_to_user_path(self.D), "never twice")
        self.assertEqual(len(reg.writes), 1)

    def test_already_on_the_system_path_is_left_alone(self):
        reg = Registry(user=r"C:\Tools", machine=r"C:\Windows;" + self.D.lower() + "\\")
        reg.patch(self)
        self.assertFalse(userpath.add_to_user_path(self.D))
        self.assertEqual((reg.writes, reg.broadcasts), ([], 0))

    def test_no_user_path_yet(self):
        reg = Registry()
        reg.patch(self)
        self.assertTrue(userpath.add_to_user_path(self.D))
        self.assertEqual(reg.user, self.D)

    def test_the_row_says_to_reopen_a_terminal(self):
        reg = Registry(user=r"C:\Tools")
        reg.patch(self)
        with mock.patch.object(userpath, "windows", lambda platform=None: True):
            n = userpath.note(self.D, "`claude`")
            self.assertIn("Added " + self.D + " to your PATH", n)
            self.assertIn("terminal opened before this needs to be reopened", n)
            self.assertEqual(userpath.note(self.D, "`claude`"), n, "said for the rest of the session")
        self.assertEqual(len(reg.writes), 1)

    def test_a_registry_that_cannot_be_written_gives_the_line_to_run(self):
        reg = Registry(user=r"C:\Tools")
        reg.patch(self)

        def refuse(value):
            raise PermissionError("denied")
        with mock.patch.object(userpath, "_reg_write", refuse), \
                mock.patch.object(userpath, "windows", lambda platform=None: True):
            n = userpath.note(self.D, "`claude`")
        self.assertIn("not on your PATH", n)
        self.assertIn("SetEnvironmentVariable('Path'", n)
        self.assertIn(self.D, n)


class Posix(unittest.TestCase):
    def setUp(self):
        userpath.reset()
        self.addCleanup(userpath.reset)

    def test_missing_from_the_login_shell_says_the_one_line(self):
        home = str(Path.home())
        d = home + "/.local/bin"
        with mock.patch.object(userpath, "login_path", return_value=["/usr/bin", "/bin"]), \
                mock.patch.dict(os.environ, {"SHELL": "/bin/zsh"}):
            n = userpath.note(d, "`claude`", platform="darwin")
        self.assertIn("is not on your terminal's PATH", n)
        self.assertIn("""echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc""", n)
        with mock.patch.object(userpath, "login_path", return_value=["/usr/bin", d]):
            self.assertEqual(userpath.note(d, "`claude`", platform="linux"), "")
        with mock.patch.object(userpath, "login_path", return_value=None):
            self.assertEqual(userpath.note(d, "`claude`", platform="linux"), "", "unknown: nothing is claimed")

    def test_the_line_per_shell(self):
        d = str(Path.home()) + "/.local/bin"
        self.assertTrue(userpath.hint(d, "linux", "/bin/bash").endswith(">> ~/.bashrc"))
        self.assertTrue(userpath.hint(d, "linux", "/bin/sh").endswith(">> ~/.profile"))
        self.assertTrue(userpath.hint(d, "darwin", "/opt/homebrew/bin/fish").startswith("fish_add_path "))
        self.assertIn("/opt/node/bin", userpath.hint("/opt/node/bin", "linux", "/bin/bash"))

    @unittest.skipIf(sys.platform.startswith("win"), "POSIX shells")
    def test_login_path_reads_the_shell(self):
        tmp = Path(tempfile.mkdtemp(prefix="form-shell-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        sh = tmp / "fakesh"
        sh.write_text("#!/bin/sh\necho 'noise from an rc file'\necho 'PATH=/a/bin:/b/bin'\n", encoding="utf-8")
        sh.chmod(sh.stat().st_mode | stat.S_IEXEC)
        with mock.patch.dict(os.environ, {"SHELL": str(sh)}):
            self.assertEqual(userpath.login_path(), ["/a/bin", "/b/bin"])


class Rows(unittest.TestCase):
    """The setup rows: Claude Code and the npm CLIs say it."""

    def setUp(self):
        userpath.reset()
        self.addCleanup(userpath.reset)
        self.tmp = Path(tempfile.mkdtemp(prefix="form-path-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_claude_in_the_user_bin_carries_the_note(self):
        exe = str(installer.user_bin() / "claude")
        with mock.patch.object(installer, "find_claude", return_value=exe), \
                mock.patch.object(installer, "_run", return_value=(0, "2.1.0 (Claude Code)")), \
                mock.patch.object(userpath, "note", return_value="NOTE") as note:
            f = installer._d_claude({}, {})
        self.assertEqual(f.status, "ok")
        self.assertTrue(f.detail.endswith(". NOTE"), f.detail)
        note.assert_called_once_with(str(installer.user_bin()), "`claude`")
        with mock.patch.object(installer, "find_claude", return_value="/usr/local/bin/claude"), \
                mock.patch.object(installer, "_run", return_value=(0, "2.1.0")), \
                mock.patch.object(userpath, "npm_bin", return_value=None), \
                mock.patch.object(userpath, "note", return_value="NOTE"):
            self.assertNotIn("NOTE", installer._d_claude({}, {}).detail, "a folder on PATH already says nothing")

    def test_an_npm_cli_outside_the_apps_path_is_found_and_flagged(self):
        npm = self.tmp / "npm-global" / "bin"
        npm.mkdir(parents=True)
        name = "codex.cmd" if sys.platform.startswith("win") else "codex"
        exe = npm / name
        exe.write_text("@echo off\n" if name.endswith(".cmd") else "#!/bin/sh\necho 1.0\n", encoding="utf-8")
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
        with mock.patch.object(userpath, "npm_bin", return_value=npm), \
                mock.patch.object(userpath, "widen_process_path", return_value=[]), \
                mock.patch.dict(os.environ, {"PATH": os.pathsep.join(["/usr/bin", "/bin"])}), \
                mock.patch.object(installer, "_run", return_value=(0, "codex-cli 1.0")), \
                mock.patch.object(userpath, "note", return_value="NPM-NOTE") as note:
            f = installer._d_cli("codex", "Codex")({}, {})
            self.assertIn(str(npm), os.environ["PATH"].split(os.pathsep), "Form Studio's own process finds it")
        self.assertEqual(f.status, "ok")
        self.assertIn("NPM-NOTE", f.detail)
        self.assertEqual(note.call_args[0][0], str(npm))


if __name__ == "__main__":
    unittest.main()
