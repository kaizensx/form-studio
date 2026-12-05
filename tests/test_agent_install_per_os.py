"""Agent apps install, are found and are removed per operating system (a Windows user, 2026-12-05: installing
Antigravity CLI ran a command that failed at once, "How to remove" copied nothing, and Claude Code still read as
installed after it was removed)."""
import os
import re
import stat
import sys
import tempfile
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import installer  # noqa: E402
from form.agents import ADAPTERS, base  # noqa: E402

AGENTS = ("claude", "codex", "gemini", "antigravity", "cursor", "opencode", "qwen", "copilot")


class InstallCommandsPerOS(unittest.TestCase):
    def test_each_os_gets_only_its_own_commands(self):
        for sid in AGENTS:
            sw = installer.get(sid)
            for plat in ("windows", "darwin", "linux"):
                for m in sw.methods(plat, {}):
                    for c in m.commands:
                        if plat == "windows":
                            self.assertNotRegex(c, r"\|\s*(bash|sh)\b|\bbrew\b|install\.sh", f"{sid} on Windows: {c}")
                            # Form Studio runs commands through cmd /c: a CMD installer chained with && sees its own
                            # command line (Antigravity's refuses & and |), so none is run that way
                            self.assertNotIn("install.cmd", c, f"{sid} on Windows: {c}")
                        else:
                            self.assertNotRegex(c, r"(?i)powershell|\birm\b|\bwinget\b|\.ps1\b", f"{sid} on {plat}: {c}")
                        if plat != "darwin":
                            self.assertFalse(c.startswith("brew "), f"{sid} on {plat}: {c}")

    def test_antigravity_on_windows_runs_its_powershell_installer(self):
        p = installer.plan(installer.get("antigravity"), "win32", which=lambda n: "/x/" + n)
        self.assertEqual(p.commands, ['powershell -NoProfile -ExecutionPolicy Bypass -Command '
                                      '"irm https://antigravity.google/cli/install.ps1 | iex"'])
        mac = installer.plan(installer.get("antigravity"), "darwin", which=lambda n: "/x/" + n)
        self.assertEqual(mac.commands, ["curl -fsSL https://antigravity.google/cli/install.sh | bash"])

    def test_no_windows_installer_says_so_and_links_the_page(self):
        ms = installer.methods_for(installer.get("cursor"), "win32", which=lambda n: "/x/" + n)
        self.assertTrue(all(m.kind == "open" for m in ms), [m.public() for m in ms])
        self.assertIn("no Windows installer", ms[-1].note)
        self.assertIsNone(installer.plan(installer.get("cursor"), "win32", which=lambda n: "/x/" + n))

    def test_copilot_cask_and_winget(self):
        mac = installer.plan(installer.get("copilot"), "darwin", which=lambda n: "/x/" + n)
        self.assertEqual(mac.commands, ["brew install --cask copilot-cli"])
        win = installer.plan(installer.get("copilot"), "win32", which=lambda n: "/x/" + n)
        self.assertEqual(win.commands, ["winget install GitHub.Copilot"])

    def test_native_windows_folders_are_looked_in(self):
        env = {"LOCALAPPDATA": "C:\\Users\\a\\AppData\\Local", "USERPROFILE": "C:\\Users\\a"}
        self.assertIn("C:\\Users\\a\\AppData\\Local\\qwen-code\\bin\\qwen.cmd",
                      base.windows_candidates("qwen", ADAPTERS["qwen"].win_dirs, env))
        self.assertIn("C:\\Users\\a\\AppData\\Local\\Programs\\OpenAI\\Codex\\bin\\codex.exe",
                      base.windows_candidates("codex", ADAPTERS["codex"].win_dirs, env))


class RemoveCommands(unittest.TestCase):
    def test_qwen_standalone_and_opencode_use_their_own_uninstallers(self):
        r = installer.uninstall_hint("qwen", "C:/Users/a/AppData/Local/qwen-code/bin/qwen.cmd", "win32")
        self.assertEqual(r["shell"], "PowerShell")
        self.assertRegex(r["commands"][0], r"^irm https://\S+/uninstall-qwen-standalone\.ps1 \| iex$")
        self.assertEqual(installer.uninstall_hint("opencode", "/home/a/.opencode/bin/opencode", "linux")["commands"],
                         ["opencode uninstall"])

    def test_an_undocumented_uninstall_says_so(self):
        home = Path(tempfile.mkdtemp(prefix="form-home-"))
        self.addCleanup(__import__("shutil").rmtree, home, True)
        with mock.patch("pathlib.Path.home", return_value=home):
            r = installer.uninstall_hint("antigravity", str(home / "AppData/Local/agy/bin/agy.exe"), "win32")
        self.assertTrue(r["commands"][0].startswith("Remove-Item -Force"), r)
        self.assertIn("documents no uninstall", r["note"])


class Leftovers(unittest.TestCase):
    """A launcher an uninstall left behind is not an install."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="form-left-"))
        self.addCleanup(__import__("shutil").rmtree, self.d, True)
        base.forget_leftovers()

    def shim(self, target_exists: bool) -> Path:
        (self.d / "node_modules" / "@google" / "gemini-cli" / "dist").mkdir(parents=True)
        if target_exists:
            (self.d / "node_modules" / "@google" / "gemini-cli" / "dist" / "index.js").write_text("//")
        p = self.d / "gemini.cmd"
        p.write_text('@ECHO off\r\n"%_prog%"  "%dp0%\\node_modules\\@google\\gemini-cli\\dist\\index.js" %*\r\n')
        return p

    def test_an_npm_shim_whose_package_is_gone(self):
        p = self.shim(False)
        why = base.leftover(str(p), probe=False)
        self.assertIn("no longer there", why)

    def test_an_npm_shim_with_its_package_is_fine(self):
        self.assertEqual(base.leftover(str(self.shim(True)), probe=False), "")

    def test_the_answer_follows_the_files(self):
        p = self.shim(True)
        self.assertEqual(base.leftover(str(p), probe=False), "")
        os.remove(self.d / "node_modules" / "@google" / "gemini-cli" / "dist" / "index.js")
        self.assertIn("no longer there", base.leftover(str(p), probe=False))

    @unittest.skipIf(os.name == "nt", "a POSIX script")
    def test_a_program_that_cannot_start(self):
        p = self.d / "claude"
        p.write_text("#!/nonexistent/interpreter\n")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
        self.assertTrue(base.leftover(str(p)))
        ok = self.d / "codex"
        ok.write_text("#!/bin/sh\necho 1.0\n")
        ok.chmod(ok.stat().st_mode | stat.S_IEXEC)
        self.assertEqual(base.leftover(str(ok)), "")

    def test_the_row_says_not_installed_and_how_to_delete(self):
        p = self.shim(False)
        ad = ADAPTERS["gemini"]
        with mock.patch.object(type(ad), "executable", lambda _s, cfg: str(p)):
            st = ad.status({})
        self.assertFalse(st["available"])
        self.assertIsNone(st["cli"])
        self.assertEqual(st["leftover"]["path"], str(p))
        self.assertIn("left over", st["why"])
        self.assertTrue(any(str(p) in c for c in st["uninstall"]["commands"]))

    def test_the_delete_command_per_os(self):
        self.assertEqual(base.leftover_removal("C:\\x\\qwen.cmd", "win32"),
                         {"commands": ['Remove-Item -Force "C:\\x\\qwen.cmd"'], "shell": "PowerShell"})
        self.assertEqual(base.leftover_removal("/home/a/bin/qwen", "linux")["commands"], ["rm -f /home/a/bin/qwen"])


class Clipboard(unittest.TestCase):
    def test_every_qml_file_that_uses_bridge_imports_it(self):
        """Bridge is a FormNative singleton: a file without the import throws ReferenceError on the press, and the
        button does nothing ("How to remove" copied nothing on Settings › Agents)."""
        bad = []
        for p in (ROOT / "form" / "app" / "qml").rglob("*.qml"):
            s = p.read_text(encoding="utf-8")
            code = re.sub(r"//[^\n]*", "", s)
            if re.search(r"\bBridge\.", code) and not re.search(r"^import FormNative\b", s, re.M):
                bad.append(p.name)
        self.assertEqual(bad, [])

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "the app's bridge needs PySide6")
    def test_the_system_copy_per_os(self):
        from form.app.bridge import os_copy
        seen = []

        def run(argv, **kw):
            seen.append((argv, kw["input"]))
            return mock.Mock(returncode=0)
        with mock.patch("shutil.which", side_effect=lambda n: "/x/" + n):
            self.assertTrue(os_copy("é ✓", "darwin", run))
            self.assertTrue(os_copy("a", "win32", run))
            self.assertTrue(os_copy("a", "linux", run))
        self.assertEqual(seen[0], (["pbcopy"], "é ✓".encode("utf-8")))
        self.assertEqual(seen[1][0][0], "powershell")
        self.assertIn("Set-Clipboard", seen[1][0][-1])
        self.assertEqual(seen[2][0], ["wl-copy"])
        with mock.patch("shutil.which", return_value=None):
            self.assertFalse(os_copy("a", "linux", run))


if __name__ == "__main__":
    unittest.main()
