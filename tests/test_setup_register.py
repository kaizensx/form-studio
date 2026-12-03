"""Registering Form Studio with an agent CLI: the command must quote for the shell it runs in. On Windows that is
cmd.exe, which hands POSIX single quotes to the program as they are: `claude mcp add` then stored the path with its
quotes and Claude Code could not start it (1.0.0 on Windows)."""
import shlex
import unittest

from form import setup


class RegisterQuoting(unittest.TestCase):
    def test_windows_uses_double_quotes_only_when_needed(self):
        exe = r"C:\Users\Ana Maria\Downloads\FORM\FORM.exe"
        self.assertEqual(setup._arg(exe, windows=True), f'"{exe}"')
        self.assertEqual(setup._arg(r"C:\FORM\FORM.exe", windows=True), r"C:\FORM\FORM.exe")
        self.assertEqual(setup._arg("form.mcp_server", windows=True), "form.mcp_server")
        self.assertNotIn("'", setup._arg(exe, windows=True))

    def test_posix_keeps_shlex(self):
        p = "/Applications/Form Studio.app/Contents/MacOS/FORM"
        self.assertEqual(setup._arg(p, windows=False), shlex.quote(p))

    def test_a_quoted_registration_is_repaired(self):
        it = setup._agent_item("agent.claude", "Claude Code", r"'C:\FORM\FORM.exe'", r"C:\FORM\FORM.exe",
                               "Register", ["add"], ["remove", "add"])
        self.assertEqual(it.status, "warn")
        self.assertIn("quotes", it.detail)
        self.assertEqual(it.fix.commands, ["remove", "add"])


if __name__ == "__main__":
    unittest.main()
