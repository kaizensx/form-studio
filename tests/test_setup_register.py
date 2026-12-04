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


class RemoveAll(unittest.TestCase):
    """The uninstaller's `cli setup --remove-all`: every app that starts this installation loses its “form” entry;
    other servers, and an entry that starts another installation, stay."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        self.home = Path(tempfile.mkdtemp(prefix="form-home-"))
        self.addCleanup(__import__("shutil").rmtree, self.home, True)
        self.exe = self.home / "Programs" / "Form Studio" / "FORM.exe"
        self.exe.parent.mkdir(parents=True)
        self.exe.write_text("")
        for p in (mock.patch.object(setup, "HOME", self.home), mock.patch.object(setup.shutil, "which", lambda n: None),
                  mock.patch.dict("os.environ", {"APPDATA": str(self.home / "AppData"), "CODEX_HOME": str(self.home / ".codex")})):
            p.start()
            self.addCleanup(p.stop)

    def write(self, rel, data):
        import json
        f = self.home / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(data) if not isinstance(data, str) else data, encoding="utf-8")
        return f

    def test_removes_only_this_installation(self):
        import json
        me = {"command": str(self.exe)}
        claude = self.write(".claude.json", {"mcpServers": {"form": me, "other": {"command": "x"}}, "keep": 1})
        cursor = self.write(".cursor/mcp.json", {"mcpServers": {"form": {"command": "C:/elsewhere/FORM.exe"}}})
        gem = self.write(".gemini/settings.json", {"mcpServers": {"form": me}})
        codex = self.write(".codex/config.toml", f'model = "x"\n\n[mcp_servers.form]\ncommand = {json.dumps(str(self.exe))}\n'
                                                  '\n[mcp_servers.form.env]\nA = "1"\n\n[mcp_servers.other]\ncommand = "y"\n')
        out = setup.remove_all(str(self.exe))
        self.assertEqual(json.loads(claude.read_text())["mcpServers"], {"other": {"command": "x"}})
        self.assertEqual(json.loads(claude.read_text())["keep"], 1)
        self.assertIn("form", json.loads(cursor.read_text())["mcpServers"])      # another installation's entry
        self.assertEqual(json.loads(gem.read_text())["mcpServers"], {})
        toml = codex.read_text()
        self.assertNotIn("mcp_servers.form", toml)
        self.assertIn("[mcp_servers.other]", toml)
        self.assertIn('model = "x"', toml)
        self.assertEqual(len(out), 3, out)

    def test_nothing_registered(self):
        self.assertEqual(setup.remove_all(str(self.exe)), ["No app starts this installation of Form Studio."])

    def test_cli_flag(self):
        from unittest import mock
        with mock.patch.object(setup, "remove_all", return_value=["done"]) as ra, \
                mock.patch.object(setup, "remove_modules", return_value=["mods"]) as rm, \
                mock.patch("builtins.print"):
            self.assertEqual(setup.main(["--remove-all"]), 0)
            rm.assert_not_called()
            self.assertEqual(setup.main(["--remove-all", "--modules"]), 0)
        ra.assert_called()
        rm.assert_called_once()
