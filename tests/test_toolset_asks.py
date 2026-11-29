"""The requests the ribbon's feature tools write in the conversation (ToolSet.js askText): rendered with no picks,
with too few, with every slot named and with more than needed, never an empty slot, a double space, " ." or a
placeholder left in braces (owner-fix-1: "carry the profile  along the path ." was written). No window: the script
runs in a bare JS engine."""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "form" / "app" / "qml" / "Form" / "ToolSet.js"
PICKS = [[], ["“Profile”"], ["“Profile”", "the edge of “Path”"], ["the face of “Lid”", "the face at 1.0, 2.0, 3.0 mm", "“Rib”", "x"],
         ["", "  "]]


@unittest.skipIf(importlib.util.find_spec("PySide6") is None, "PySide6 is not installed")
class Asks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtQml import QJSEngine
        cls.app = QCoreApplication.instance() or QCoreApplication([])
        cls.js = QJSEngine()
        src = JS.read_text(encoding="utf-8").replace(".pragma library", "")
        r = cls.js.evaluate(src)
        assert not r.isError(), r.toString()

    def ev(self, code):
        r = self.js.evaluate(code)
        self.assertFalse(r.isError(), r.toString())
        return r.toVariant()

    def test_every_template_reads_whole(self):
        tools = self.ev("(function(){var o=[];for(var m in MODES)MODES[m].forEach(function(g){g.tools.forEach(function(t){if(t.ask)o.push(m+'.'+g.id+'.'+t.id)})});return o})()")
        self.assertGreaterEqual(len(tools), 9, tools)
        import json
        for path in tools:
            m, g, t = path.split(".")
            for picks in PICKS:
                text = self.ev("askText(MODES[%s].filter(function(g){return g.id===%s})[0].tools.filter(function(t){return t.id===%s})[0], %s)"
                               % (json.dumps(m), json.dumps(g), json.dumps(t), json.dumps(picks)))
                where = f"{path} with {picks}: {text!r}"
                self.assertIsInstance(text, str, where)
                self.assertTrue(text.strip() and text == text.strip(), where)
                self.assertNotIn("  ", text, where)
                self.assertIsNone(re.search(r"\s[.,:;]", text), where)
                self.assertNotIn("{", text, where)
                self.assertNotIn("}", text, where)
                self.assertIsNone(re.search(r"“\s*”|\(\s*\)", text), where)
                self.assertTrue(text.endswith((".", "?")), where)

    def test_names_are_used_when_every_slot_has_one(self):
        t = "MODES.shape[0].tools.filter(function(t){return t.id==='sweep'})[0]"
        self.assertIn("Pick the profile", self.ev("askText(%s, [])" % t))
        self.assertIn("Pick the profile", self.ev("askText(%s, ['“A”'])" % t))
        full = self.ev("askText(%s, ['“A”', '“B”'])" % t)
        self.assertIn("“A”", full)
        self.assertIn("“B”", full)
        self.assertNotIn("Pick", full)


if __name__ == "__main__":
    unittest.main()
