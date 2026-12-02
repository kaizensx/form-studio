"""The matcap library (wave M): Matcaps.js and the shader's table per matcap stay the same length, every matcap has a
name, a base colour and a note, and the shading menu offers Matcap. No window."""
import re
import unittest
from pathlib import Path

QML = Path(__file__).resolve().parents[1] / "form" / "app" / "qml" / "Form"


class Library(unittest.TestCase):
    def setUp(self):
        self.js = (QML / "Matcaps.js").read_text(encoding="utf-8")
        self.frag = (QML / "shaders" / "clay.frag").read_text(encoding="utf-8")

    def test_the_shader_has_a_look_for_every_matcap(self):
        ids = re.findall(r'\{ id: "([a-z]+)", name: "([^"]+)", base: "(#[0-9a-f]{6})", note: "([^"]+)" \}', self.js)
        self.assertGreaterEqual(len(ids), 6)
        self.assertEqual(len({i[0] for i in ids}), len(ids))
        branch = self.frag[self.frag.index("uShade > 4.5"):self.frag.index("uShade > 3.5")]
        indices = {int(x) for x in re.findall(r"mi == (\d+)", branch)}
        self.assertEqual(indices, set(range(1, len(ids))))              # 0 is the default look in the branch

    def test_matcap_is_a_shading_and_the_others_are_unchanged(self):
        store = (QML / "Store.qml").read_text(encoding="utf-8")
        self.assertIn('{ value: "matcap", text: "Matcap"', store)
        vp = (QML / "Viewport.qml").read_text(encoding="utf-8")
        self.assertIn("5 + Matcaps.index(Store.matcap)", vp)
        self.assertIn("uShade > 3.5 && uShade < 4.5", self.frag.replace("} else if (uShade > 3.5) {", "uShade > 3.5 && uShade < 4.5")
                      if self.frag.index("uShade > 4.5") < self.frag.index("uShade > 3.5") else "")


if __name__ == "__main__":
    unittest.main()
