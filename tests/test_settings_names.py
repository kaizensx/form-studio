"""Every text that sends the person to a Settings page names a page that exists.

The pages are one table, form/app/qml/Form/SettingsPages.js, read by the Settings sheet and the command palette.
A hint such as "Settings › Chat › Spending cap per message" named a page that is called "Agents & models"; this
test reads every Python, QML, JavaScript and guidance file of the app and checks the first name after "Settings"
against that table.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "form" / "app" / "qml" / "Form"
PAGES_JS = QML / "SettingsPages.js"

# "Settings › Agents & models", "Settings > Modules", "Settings, Agents"; QSettings and the like do not match
REF = re.compile(r"(?<![\w.])Settings ?(?:›|>|,) ?([A-Z][^›>\n\"'`)(;.,\]]*)")


def pages() -> list[dict]:
    text = PAGES_JS.read_text(encoding="utf-8")
    rows = re.findall(r'\{ value: "(\w+)", text: "([^"]+)"', text)
    return [{"value": v, "text": t} for v, t in rows]


def references():
    for path in sorted((ROOT / "form").rglob("*")):
        if path.suffix not in (".py", ".qml", ".js", ".md") or "__pycache__" in path.parts:
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for m in REF.finditer(line):
                yield path.relative_to(ROOT), n, m.group(1).strip()


class SettingsNames(unittest.TestCase):
    def test_the_table_has_every_page(self):
        names = [p["text"] for p in pages()]
        self.assertEqual(names, ["General", "Agents & models", "Modules", "Printing", "Costs", "Other apps", "Appearance",
                                 "Backups", "Setup & Updates", "Privacy", "Advanced", "About"])

    def test_every_settings_tab_is_a_page(self):
        values = {p["value"] for p in pages()}
        tabs = set(re.findall(r'"tab": "(\w+)"', (ROOT / "form" / "config_edit.py").read_text(encoding="utf-8")))
        self.assertTrue(tabs, "config_edit has rows")
        self.assertLessEqual(tabs, values, f"rows on a page Settings does not have: {tabs - values}")

    def test_every_text_names_a_real_page(self):
        names = [p["text"] for p in pages()]
        wrong = [f"{p}:{n}: Settings › {what}" for p, n, what in references()
                 if not any(what == name or what.startswith(name + " ") or what.startswith(name) and not what[len(name):len(name) + 1].isalnum()
                            for name in names)]
        self.assertEqual(wrong, [], "texts that name a Settings page that does not exist:\n" + "\n".join(wrong))

    def test_sheet_and_palette_read_the_one_table(self):
        for name in ("SettingsSheet.qml", "Palette.qml"):
            src = (QML / name).read_text(encoding="utf-8")
            self.assertIn('import "SettingsPages.js" as Pages', src, name)
        pal = (QML / "Palette.qml").read_text(encoding="utf-8")
        self.assertIn("var names = Pages.names", pal, "the palette's Everywhere rows name pages from the table")
        self.assertIn("Pages.shown(Store.printOn).forEach", pal, "one palette command per page")
        self.assertNotIn("updates: \"Updates\"", pal)


if __name__ == "__main__":
    unittest.main()
