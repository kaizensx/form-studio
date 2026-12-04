"""Taking Form Studio out of Codex's config.toml (form/setup.py _toml_unregister): only the "form" server goes; every
other line stays as written, a multi-line value is never cut, and a file it cannot edit safely is left as it is.

The old text edit treated any line starting with [ as a table header: a line of a multi-line array under
[mcp_servers.form] ended the skip and its other lines stayed (a broken file), and `form = {…}` written inline under
[mcp_servers] was not found at all."""
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import setup  # noqa: E402

OTHER = '''model = "o4"

[mcp_servers.other]
command = "other-mcp"
args = [
  "--flag",
]
'''


class TomlUnregister(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.p = Path(self.td.name) / "config.toml"

    def tearDown(self):
        self.td.cleanup()

    def run_on(self, text: str) -> tuple[str, str]:
        self.p.write_text(text, encoding="utf-8")
        msg = setup._toml_unregister(self.p)
        return msg, self.p.read_text(encoding="utf-8")

    def expect_other_only(self, got: str):
        d = tomllib.loads(got)
        self.assertNotIn("form", d.get("mcp_servers", {}))
        self.assertEqual(d["mcp_servers"]["other"], {"command": "other-mcp", "args": ["--flag"]})
        self.assertEqual(d["model"], "o4")
        self.assertIn(OTHER.strip(), got)                 # every other line as it was written

    def test_table_with_a_multi_line_array(self):
        msg, got = self.run_on(OTHER + '''
[mcp_servers.form]
command = "/opt/form/mcp"
args = [
  "--x",
  ["nested", "[looks like a header]"],
]
tools = { A = "1" }

[mcp_servers.form.env]
B = "2"
''')
        self.assertIn("removed", msg)
        self.expect_other_only(got)
        self.assertNotIn("nested", got)
        self.assertEqual(len(list(Path(self.td.name).glob("config.toml.bak-form-*"))), 1, "a backup is kept")

    def test_inline_table_under_mcp_servers(self):
        msg, got = self.run_on('''model = "o4"

[mcp_servers]
form = { command = "/opt/form/mcp", args = ["--stdio"] }

[mcp_servers.other]
command = "other-mcp"
args = [
  "--flag",
]
''')
        self.assertIn("removed", msg)
        d = tomllib.loads(got)
        self.assertNotIn("form", d["mcp_servers"])
        self.assertEqual(d["mcp_servers"]["other"]["args"], ["--flag"])

    def test_dotted_keys_and_quoted_names(self):
        msg, got = self.run_on(OTHER + '''
[mcp_servers]
form.command = "/opt/form/mcp"
"form".args = ["a"]
''')
        self.assertIn("removed", msg)
        self.expect_other_only(got)
        msg, got = self.run_on('mcp_servers.form.command = "x"\n' + OTHER)
        self.assertIn("removed", msg)
        self.expect_other_only(got)
        msg, got = self.run_on(OTHER + '\n[mcp_servers."form"]\ncommand = "x"\n')
        self.assertIn("removed", msg)
        self.expect_other_only(got)

    def test_multi_line_string_with_bracket_lines(self):
        msg, got = self.run_on(OTHER + '''
[mcp_servers.form]
command = "/opt/form/mcp"
note = """
[not.a.header]
"""

[profiles.fast]
model = "o4-mini"
''')
        self.assertIn("removed", msg)
        self.expect_other_only(got)
        self.assertEqual(tomllib.loads(got)["profiles"]["fast"]["model"], "o4-mini")
        self.assertNotIn("not.a.header", got)

    def test_not_there_and_unreadable_files_are_left_alone(self):
        msg, got = self.run_on(OTHER)
        self.assertIn("not in", msg)
        self.assertEqual(got, OTHER)
        bad = "[mcp_servers.form\ncommand = 1\n"
        self.p.write_text(bad, encoding="utf-8")
        with self.assertRaises(RuntimeError):
            setup._toml_unregister(self.p)
        self.assertEqual(self.p.read_text(encoding="utf-8"), bad)
        self.assertEqual(list(Path(self.td.name).glob("config.toml.bak-form-*")), [])


if __name__ == "__main__":
    unittest.main()
