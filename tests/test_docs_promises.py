"""What the app, the docs and the plugin say is there must be there: the Settings pages hints name, the modes the
guides name, the commands a downloaded copy can run, the plugin's version, and FORM_CONFIG naming a folder."""
import importlib.util
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from form import __version__, config, config_edit  # noqa: E402

QML = ROOT / "form" / "app" / "qml" / "Form"


def _user_facing():
    """Text a person or an agent reads: the engine's and the window's strings, the skills, the docs."""
    globs = ("form/**/*.py", "form/**/*.qml", "form/**/*.js", "form/**/*.md", "docs/*.md", "docs/community/*.md",
             "plugins/form/README.md")
    files = [p for g in globs for p in ROOT.glob(g)] + [ROOT / "README.md", ROOT / "SUPPORT.md", ROOT / "SECURITY.md"]
    return [(f, f.read_text(encoding="utf-8", errors="replace")) for f in files]


class SettingsPlaces(unittest.TestCase):
    def test_tab_names_match_the_settings_sheet(self):
        # the sheet reads its page names from SettingsPages.js (tabNames: Pages.names)
        self.assertIn("readonly property var tabNames: Pages.names", (QML / "SettingsSheet.qml").read_text(encoding="utf-8"))
        js = (QML / "SettingsPages.js").read_text(encoding="utf-8")
        sheet = dict(re.findall(r'\{ value: "(\w+)", text: "([^"]+)"', js))
        self.assertEqual(sheet, config_edit.TAB_NAMES)
        for key, row in config_edit.SCHEMA.items():
            self.assertIn(row["tab"], config_edit.TAB_NAMES, key)

    def test_hints_name_the_page_the_setting_is_on(self):
        from form import chat
        self.assertEqual(config_edit.where("chat.budget_usd_per_message"),
                         "Settings › Agents › Spending cap per message")
        self.assertEqual(chat.BUDGET_SETTING, config_edit.where("chat.budget_usd_per_message"))
        self.assertEqual(config_edit.where("slicer.enabled"), "Settings › Printing › Slice designs made for printing")

    def test_every_settings_path_starts_with_a_real_page(self):
        names = sorted(config_edit.TAB_NAMES.values(), key=len, reverse=True)
        rx = re.compile(r"Settings(?: ›| >) ([A-Z][^\n]{0,40})")
        bad = []
        for f, text in _user_facing():
            for m in rx.finditer(text):
                rest = m.group(1)
                if rest.startswith("Secrets and variables"):          # GitHub's settings, in the release docs
                    continue
                if not any(rest.startswith(n) and not rest[len(n):len(n) + 1].isalpha() for n in names):
                    bad.append(f"{f.relative_to(ROOT)}:{text[:m.start()].count(chr(10)) + 1}: {m.group(0)[:60]}")
        self.assertEqual(bad, [], "these name a Settings page that does not exist")

    def test_no_old_mode_names_as_places(self):
        rx = re.compile(r"\b(?:Describe|Review|Prove|Fit) ›|\bin (?:Prove|Describe)\b|\bFit stage\b|\bin Review\b")
        bad = []
        for f, text in _user_facing():
            if f.name == "APP.md":                     # lists the old names on purpose: the palette still finds them
                continue
            for n, line in enumerate(text.splitlines(), 1):
                if line.lstrip().startswith(("//", "#")) and f.suffix in (".py", ".qml", ".js"):
                    continue                           # a code comment, not text anyone reads in the app
                bad += [f"{f.relative_to(ROOT)}:{n}: {m.group(0)}" for m in rx.finditer(line)]
        self.assertEqual(bad, [], "the modes are Design, Check, Make and Document; the Overview was Describe")


class DownloadedApp(unittest.TestCase):
    def test_guides_say_how_the_downloaded_app_runs_the_cli_and_the_server(self):
        for rel in ("docs/community/troubleshooting.md", "SUPPORT.md"):
            self.assertIn("FORM cli setup --check", (ROOT / rel).read_text(encoding="utf-8"), rel)
        for rel in ("docs/community/agents-and-mcp.md", "plugins/form/README.md", "README.md"):
            self.assertIn("-m form.mcp_server", (ROOT / rel).read_text(encoding="utf-8"), rel)

    def test_cli_attaches_to_the_console_it_was_typed_in(self):
        spec = importlib.util.spec_from_file_location("form_entry_under_test", ROOT / "packaging" / "entry.py")
        entry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(entry)
        from form.app import startup
        with mock.patch.object(startup, "attach_console") as attach, mock.patch.object(entry, "_run", return_value=0), \
                mock.patch.object(sys, "argv", ["FORM", "cli", "--help"]):
            self.assertEqual(entry.main(), 0)
        attach.assert_called_once()
        with mock.patch.object(startup, "attach_console") as attach, mock.patch.object(entry, "_run", return_value=0), \
                mock.patch.object(sys, "argv", ["FORM", "-m", "form.mcp_server"]):
            entry.main()
        attach.assert_not_called()                     # the MCP server's stdout is its pipe to the agent

    def test_update_help_says_install_installs(self):
        src = (ROOT / "form" / "__main__.py").read_text(encoding="utf-8")
        self.assertNotIn("never installs", src)
        self.assertIn("--install", src)


class Plugin(unittest.TestCase):
    def test_manifest_carries_the_app_version_and_name(self):
        m = json.loads((ROOT / "plugins" / "form" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(m["version"], __version__)
        self.assertIn("Form Studio", m["description"])
        self.assertNotIn("FORM ", m["author"]["name"])

    def test_a_version_bump_of_the_manifest_is_release_bookkeeping(self):
        sys.path.insert(0, str(ROOT / "scripts" / "ci"))
        import status_data
        patch = '--- a/x\n+++ b/x\n@@ -3 +3 @@\n-  "version": "1.0.3",\n+  "version": "1.0.4",\n'
        self.assertTrue(status_data.version_line_only("plugins/form/.claude-plugin/plugin.json", patch))
        self.assertFalse(status_data.version_line_only("plugins/form/.claude-plugin/plugin.json",
                                                       patch + '-  "name": "form",\n+  "name": "x",\n'))


class StaleText(unittest.TestCase):
    def test_no_version_1_1_or_previews(self):
        for f in (ROOT / "docs" / "community").glob("*.md"):
            self.assertNotIn("new in version 1.1", f.read_text(encoding="utf-8"), f.name)
        self.assertNotIn("Latest preview", (ROOT / "SECURITY.md").read_text(encoding="utf-8"))

    def test_readme_rollback_claim_excludes_the_windows_setup(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        i = text.index("one-click rollback")
        self.assertIn("Windows setup does not", text[i:i + 120])


class ConfigFolder(unittest.TestCase):
    def test_form_config_naming_a_folder_reads_the_studio_toml_in_it(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "studio.toml").write_text('[chat]\ntimeout_s = 77\n', encoding="utf-8")
            with mock.patch.dict(os.environ, {"FORM_CONFIG": d, "FORM_DATA": str(Path(d) / "data")}):
                cfg = config.load()
                self.assertEqual(cfg["chat"]["timeout_s"], 77)
                self.assertEqual(config_edit.target(cfg), Path(d) / "studio.toml")
                from form import slicer
                self.assertEqual(slicer.config_target(cfg), Path(d) / "studio.toml")

    def test_an_empty_folder_gives_the_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.dict(os.environ, {"FORM_CONFIG": d, "FORM_DATA": str(Path(d) / "data")}):
                cfg = config.load()                    # IsADirectoryError before
                self.assertEqual(cfg["_path"], str(Path(d) / "studio.toml"))


if __name__ == "__main__":
    unittest.main()
