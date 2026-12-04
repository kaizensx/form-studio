"""One rule for which colour a face is drawn in (form/materials.py LOOK_RULE), the same in the viewport (Store.qml
look()), render() and refine pictures (form/render.py with_looks) and photos (form/photo.py): the colour set on a part,
then the appearance() zone naming the feature on its faces, then the colour set on the whole design, then the
material's colour, else clay. A whole-design colour lies under the zones: a "Material zones" proposal on a design
coloured as a whole is drawn in its zones, not in the head's one colour."""
import base64
import re
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import materials, render  # noqa: E402


def _mesh(feature, part=""):
    return {"feature": feature, "part": part,
            "positions": base64.b64encode(np.zeros((3, 3), np.float32).tobytes()).decode(),
            "indices": base64.b64encode(np.array([[0, 1, 2]], np.uint32).tobytes()).decode()}


def _rgb(m):
    return "#%02x%02x%02x" % tuple(np.frombuffer(base64.b64decode(m["colors"]), np.uint8).reshape(-1, 4)[0, :3])


ZONE = {"color": "#1e1f21", "finish": "rubber"}


class Rule(unittest.TestCase):
    def test_most_specific_first(self):
        a = {"color": "#3d6fb6", "material": "PLA", "parts": {"lid": {"color": "#c0392b"}, "base": {"material": "PETG"}}}
        self.assertEqual(materials.look_color(a, "lid", ZONE), "#c0392b")      # the part's own colour over its zones
        self.assertEqual(materials.look_color(a, "", ZONE), "#1e1f21")         # a zone over the design's colour
        self.assertEqual(materials.look_color(a, "", None), "#3d6fb6")         # the design's colour where no zone is
        self.assertEqual(materials.look_color(a, "base", None), "#3d6fb6")     # ... over a part's material
        self.assertEqual(materials.look_color({"material": "PLA", "parts": {}}, "", None),
                         materials.info("PLA")["color"])                       # the material's colour
        self.assertIsNone(materials.look_color({"parts": {}}, "", None))       # clay
        self.assertIn("never hides a zone", materials.LOOK_RULE)

    def test_render_draws_zones_over_the_whole_design_colour(self):
        v = {"mesh": [_mesh("body"), _mesh("grip")], "looks": {"grip": ZONE}}
        by = {m["feature"]: _rgb(m) for m in render.with_looks(v, {"color": "#3d6fb6"})["mesh"]}
        self.assertEqual(by, {"body": "#3d6fb6", "grip": "#1e1f21"})
        # the head without zones is one colour; the proposal with zones differs from it in the zone
        head = {m["feature"]: _rgb(m) for m in render.with_looks({"mesh": v["mesh"]}, {"color": "#3d6fb6"})["mesh"]}
        self.assertEqual(head, {"body": "#3d6fb6", "grip": "#3d6fb6"})

    def test_the_viewport_reads_the_same_order(self):
        qml = (ROOT / "form" / "app" / "qml" / "Form" / "Store.qml").read_text(encoding="utf-8")
        body = qml[qml.index("function look(part, feature, view)"):]
        body = body[:body.index("\n    }\n")]
        m = re.search(r"color:\s*([^,]+?),\s*material:", body)
        self.assertIsNotNone(m, body)
        self.assertEqual(re.sub(r"\s+", "", m.group(1)), "own.color||(z&&z.color)||a.color||(mat?mat.color:null)")

    def test_photos_give_the_rest_the_designs_colour(self):
        from form import photo
        from form.adapters import blender as bl
        self.assertEqual(photo.design_colour({"color": "#3d6fb6"}), "#3d6fb6")
        self.assertEqual(photo.design_colour({"material": "PLA"}), materials.info("PLA")["color"])
        self.assertEqual(photo.design_colour({}), bl.DEFAULT_COLOR)

    def test_a_picture_is_named_by_its_looks(self):
        a, b = {"id": "x", "color": "#3d6fb6"}, {"id": "x", "color": "#c0392b"}
        self.assertNotEqual(render.picture_key(a, "g"), render.picture_key(b, "g"))
        self.assertEqual(render.picture_key(a, "g", "features"), render.picture_key(b, "g", "features"))


if __name__ == "__main__":
    unittest.main()
