"""Refine proposal pictures are drawn in the design's appearance, as the viewport shows it (form/refine/engine.py
with_looks, now form/render.py): a colour the person set on a part wins, then the source's appearance() zones, then
the design's colour, then the material's colour, else clay (form/materials.py LOOK_RULE, tests/test_look_rule.py). A "Material zones" proposal is drawn in the zones it proposes, so its picture differs from the head's in the
zone colours (it used to be drawn in the plain feature palette, like the head). The unit part runs without a kernel;
the picture part builds a real two-feature design in a temporary folder."""
import base64
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FORM_SKIP_UI", "1")
TMP = tempfile.mkdtemp(prefix="form-refine-looks-")
os.environ.setdefault("FORM_DATA", TMP)

from form.refine import engine  # noqa: E402


def _mesh(feature, n=3, part="", colors=None):
    m = {"feature": feature, "part": part,
         "positions": base64.b64encode(np.zeros((n, 3), np.float32).tobytes()).decode(),
         "indices": base64.b64encode(np.array([[0, 1, 2]], np.uint32).tobytes()).decode()}
    if colors:
        m["colors"] = colors
    return m


def _rgb(m):
    return tuple(np.frombuffer(base64.b64decode(m["colors"]), np.uint8).reshape(-1, 4)[0, :3].tolist())


class WithLooks(unittest.TestCase):
    def view(self, looks=None):
        v = {"mesh": [_mesh("body"), _mesh("grip")]}
        if looks:
            v["looks"] = looks
        return v

    def test_no_colour_anywhere_leaves_the_view_as_it_is(self):
        v = self.view()
        self.assertIs(engine.with_looks(v, {}), v)

    def test_zones_paint_their_features_and_the_rest_is_clay(self):
        out = engine.with_looks(self.view({"grip": {"color": "#1e1f21", "finish": "rubber"}}), {})
        by = {m["feature"]: _rgb(m) for m in out["mesh"]}
        self.assertEqual(by["grip"], (0x1e, 0x1f, 0x21))
        self.assertEqual(by["body"], (0xd8, 0xd3, 0xc8))                 # clay, as the viewport draws it

    def test_the_persons_colour_wins_then_the_zone_then_the_material(self):
        looks = {"body": {"color": "#d9a21b"}, "grip": {"color": "#1e1f21"}}
        p = {"color": None, "parts": {"p2": {"color": "#3f7fbf"}}}
        v = {"mesh": [_mesh("body", part="p1"), _mesh("grip", part="p2")], "looks": looks}
        by = {m["feature"]: _rgb(m) for m in engine.with_looks(v, p)["mesh"]}
        self.assertEqual(by, {"body": (0xd9, 0xa2, 0x1b), "grip": (0x3f, 0x7f, 0xbf)})
        by = {m["feature"]: _rgb(m) for m in engine.with_looks({"mesh": [_mesh("body")]}, {"material": "PLA"})["mesh"]}
        self.assertEqual(by["body"], (0xe9, 0xe5, 0xdc))                 # PLA's colour (form/materials.py)

    def test_the_highlighted_feature_and_own_colours_are_kept(self):
        own = base64.b64encode(np.tile(np.array([1, 2, 3, 255], np.uint8), (3, 1)).tobytes()).decode()
        v = {"mesh": [_mesh("body"), _mesh("grip"), _mesh("__board__", colors=own)], "looks": {"body": {"color": "#d9a21b"}}}
        out = {m["feature"]: m for m in engine.with_looks(v, {}, highlight="grip")["mesh"]}
        self.assertNotIn("colors", out["grip"])                         # render_png draws it in the signal colour
        self.assertEqual(_rgb(out["__board__"]), (1, 2, 3))


class ProposalPicture(unittest.TestCase):
    """A real build: the Material zones proposal's picture shows the proposed zones; the head's does not."""

    SRC = '''from build123d import Box, Pos, Align
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(FeatureDesign):
    title, summary = "Block", "A block with a grip band."
    params = [Param("w", "Width", 70, 40, 120, 1, "mm", "form", "body")]

    @feature("Body", role="structure")
    def body(self, v, body):
        return Box(v["w"], 44, 26, align=A)

    @feature("Grip", role="grip")
    def grip(self, v, body):
        return body + Pos(0, 0, 26) * Box(v["w"] * 0.6, 30, 4, align=A)
'''

    @classmethod
    def setUpClass(cls):
        from form import config
        from form.studio import Studio
        cls.tmp = tempfile.mkdtemp(dir=TMP)
        cls.old = os.environ.get("FORM_DATA")
        os.environ["FORM_DATA"] = cls.tmp
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        try:
            cls.st.kernel.stop()
        finally:
            if cls.old is None:
                os.environ.pop("FORM_DATA", None)
            else:
                os.environ["FORM_DATA"] = cls.old
            shutil.rmtree(TMP, True)

    @staticmethod
    def amber(path):
        """Pixels of the rugged_tool body colour (#d9a21b, shaded): strongly warm, little blue."""
        from PIL import Image
        a = np.asarray(Image.open(path).convert("RGB"), dtype=np.float64)
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        return int(((r > 90) & (b < 0.35 * r) & (g > 0.55 * r) & (g < 0.9 * r)).sum())

    def test_material_zones_proposal_is_drawn_in_its_zones(self):
        from form.refine import Analysis, Design, ops_material, parse_features
        p = self.st.load(self.st.create_design("Zones block", self.SRC, purpose="model")["id"])
        head = self.st.source_text(p)
        d = Design(source=head, purpose="model", features=parse_features(head), head=p["head"], style="rugged_tool")
        patch = ops_material.MaterialZones().apply(d, Analysis(deficits={"material_zones": 1.0}), {})
        proposed = patch.edit(head)
        self.assertEqual({f: z["color"] for z in ops_material.appearance_in_source(proposed) for f in z["features"]},
                         {"body": "#d9a21b", "grip": "#1e1f21"})
        out = Path(self.tmp) / "pics"
        h = engine._render(self.st, p, head, None, "head", out / "head.png")
        q = engine._render(self.st, p, proposed, None, "proposal", out / "zones.png")
        self.assertTrue(h and q, (h, q))
        self.assertEqual(self.amber(h), 0, "the head has no zones: no amber body")
        self.assertGreater(self.amber(q), 2000, "the proposal's picture shows its amber body zone")
        from PIL import Image
        legend = np.asarray(Image.open(q).convert("RGB"))[-24:, :140].reshape(-1, 3).tolist()
        self.assertIn([0xd9, 0xa2, 0x1b], legend, "the legend's Body swatch is the zone's colour")
        keep = os.environ.get("FORM_KEEP_PICTURES")
        if keep:
            Path(keep).mkdir(parents=True, exist_ok=True)
            shutil.copy(h, Path(keep) / "refine-proposal-head.png")
            shutil.copy(q, Path(keep) / "refine-proposal-zones.png")


if __name__ == "__main__":
    unittest.main()
