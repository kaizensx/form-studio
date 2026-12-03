"""The chat finds every agent CLI a terminal finds, even when the app was started from the Dock, Finder or Start menu
with a minimal PATH (form/userpath.widen_process_path, form/agents/base.find_cli)."""
from __future__ import annotations

import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from form import userpath  # noqa: E402
from form.agents import base  # noqa: E402


def _exe(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name
    p.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
    p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return p


@unittest.skipIf(sys.platform.startswith("win"), "POSIX folders")
class WidenPath(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="form-path-"))
        self.addCleanup(shutil.rmtree, self.home, True)
        self.path = os.environ.get("PATH", "")
        self.addCleanup(os.environ.__setitem__, "PATH", self.path)
        userpath.reset()
        self.addCleanup(userpath.reset)

    def test_known_dirs_only_existing(self):
        (self.home / ".local" / "bin").mkdir(parents=True)
        (self.home / ".volta" / "bin").mkdir(parents=True)
        got = userpath.known_dirs(platform="darwin", home=self.home, env={})
        self.assertIn(str(self.home / ".local" / "bin"), got)
        self.assertIn(str(self.home / ".volta" / "bin"), got)
        self.assertNotIn(str(self.home / ".bun" / "bin"), got)

    def test_newest_nvm_node(self):
        for v in ("v18.0.0", "v22.1.0"):
            (self.home / ".nvm" / "versions" / "node" / v / "bin").mkdir(parents=True)
        got = userpath.known_dirs(platform="linux", home=self.home, env={})
        self.assertIn(str(self.home / ".nvm" / "versions" / "node" / "v22.1.0" / "bin"), got)
        self.assertNotIn(str(self.home / ".nvm" / "versions" / "node" / "v18.0.0" / "bin"), got)

    def test_windows_folders(self):
        appdata, local = self.home / "Roaming", self.home / "Local"
        (appdata / "npm").mkdir(parents=True)
        (local / "agy" / "bin").mkdir(parents=True)
        got = userpath.known_dirs(platform="win32", home=self.home, env={"APPDATA": str(appdata), "LOCALAPPDATA": str(local)})
        self.assertIn(str(appdata / "npm"), got)
        self.assertIn(str(local / "agy" / "bin"), got)

    def test_a_minimal_path_finds_a_cli_in_a_login_shell_folder(self):
        shell_bin = self.home / "brew" / "bin"
        _exe(shell_bin, "fake-agent-cli")
        os.environ["PATH"] = "/usr/bin:/bin"
        with mock.patch.object(userpath, "login_path", return_value=["/usr/bin", str(shell_bin)]), \
                mock.patch.object(userpath, "known_dirs", return_value=[]), \
                mock.patch.object(userpath, "npm_bin", return_value=None):
            self.assertIsNone(shutil.which("fake-agent-cli"))
            found = base.find_cli("fake-agent-cli")
        self.assertEqual(found, str(shell_bin / "fake-agent-cli"))
        self.assertTrue(os.environ["PATH"].startswith("/usr/bin:/bin"))          # nothing reordered, only added

    def test_a_known_folder_without_a_login_shell(self):
        _exe(self.home / ".local" / "bin", "fake-agent-two")
        os.environ["PATH"] = "/usr/bin:/bin"
        with mock.patch.object(userpath, "login_path", return_value=None), \
                mock.patch.object(userpath, "known_dirs", return_value=[str(self.home / ".local" / "bin")]), \
                mock.patch.object(userpath, "npm_bin", return_value=None):
            self.assertEqual(base.find_cli("fake-agent-two"), str(self.home / ".local" / "bin" / "fake-agent-two"))

    def test_asked_once(self):
        with mock.patch.object(userpath, "login_path", return_value=[]) as lp, \
                mock.patch.object(userpath, "known_dirs", return_value=[]), \
                mock.patch.object(userpath, "npm_bin", return_value=None):
            userpath.widen_process_path()
            userpath.widen_process_path()
        self.assertEqual(lp.call_count, 1)


if __name__ == "__main__":
    unittest.main()
