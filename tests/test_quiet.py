"""Child programs never open a console window on Windows (form/_quiet.py): the setup used to flash many cmd windows."""
import os
import subprocess
import unittest
from unittest import mock

from form import _quiet


class Flags(unittest.TestCase):
    def test_adds_no_window(self):
        self.assertEqual(_quiet.flags(0), _quiet.CREATE_NO_WINDOW)
        self.assertEqual(_quiet.flags(None), _quiet.CREATE_NO_WINDOW)
        group = 0x00000200                                   # CREATE_NEW_PROCESS_GROUP is kept alongside
        self.assertEqual(_quiet.flags(group), group | _quiet.CREATE_NO_WINDOW)

    def test_a_console_asked_for_is_kept(self):
        for f in (0x00000010, 0x00000008):                   # CREATE_NEW_CONSOLE, DETACHED_PROCESS
            self.assertEqual(_quiet.flags(f), f)


class Patch(unittest.TestCase):
    def test_every_popen_gets_the_flag_on_windows(self):
        seen = []

        class FakePopen:                                     # stands in for subprocess.Popen: nothing is started
            def __init__(self, *args, **kwargs):
                seen.append((args, kwargs))
        with mock.patch.object(subprocess, "Popen", FakePopen), mock.patch.dict(os.environ, {"FORM_SHOW_CONSOLES": ""}):
            self.assertTrue(_quiet.install(windows=True))
            self.assertTrue(_quiet.install(windows=True))   # once only
            subprocess.Popen(["uv", "--version"])
            subprocess.Popen(["cmd"], creationflags=0x00000010)
            subprocess.Popen(["x"], *([None] * 12), 0)       # creationflags by position
        self.assertEqual(seen[0][1]["creationflags"], _quiet.CREATE_NO_WINDOW)
        self.assertEqual(seen[1][1]["creationflags"], 0x00000010)
        self.assertEqual(seen[2][0][13], _quiet.CREATE_NO_WINDOW)

    def test_nothing_changes_elsewhere(self):
        self.assertFalse(_quiet.install(windows=False))
        if os.name != "nt":
            self.assertFalse(getattr(subprocess.Popen, "_form_quiet", False))


if __name__ == "__main__":
    unittest.main()
