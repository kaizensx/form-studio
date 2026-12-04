"""Eject: a built-in recipe project becomes the design's own code (form/eject.py), verified to build the same solid
(volume, face count, bounding box: computed). Generic recipes must be editable as code; a source edit on a built-in
recipe is refused with the way out."""
import ast
import atexit
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("FORM_SKIP_UI", "1")
TMP = tempfile.mkdtemp(prefix="form-eject-")
atexit.register(shutil.rmtree, TMP, True)

from form import edits, eject, featureprog  # noqa: E402
from form.recipes import LIBRARY, is_source  # noqa: E402
from form.studio import StudioError  # noqa: E402

GENERIC = ("device_stand", "storage_box", "enclosure", "shelf_bracket", "plant_pot", "vase", "desk_hanger",
           "cable_organizer")


class Text(unittest.TestCase):
    """Plain text work, no kernel: every built-in recipe ejects to a standalone file."""

    def test_every_recipe_ejects_to_standalone_code(self):
        for rid in LIBRARY:
            src = eject.source(rid)
            tree = ast.parse(src)
            for n in ast.walk(tree):
                if isinstance(n, ast.ImportFrom):
                    self.assertEqual(n.level, 0, f"{rid}: a relative import is left")
                    self.assertNotEqual(n.module, "form.recipes.style", f"{rid}: the house style is still imported")
            self.assertTrue(src.startswith("# form.eject:"), rid)

    def test_house_style_is_written_in(self):
        src = eject.source("storage_box")                   # imports A, FOOT and teardrop from the style
        for name in ("def teardrop(", "FOOT = ", "A = "):
            self.assertIn(name, src)
        self.assertIn(eject.STYLE_MARK, src)
        src = eject.source("battery_holder")                # rbox needs A, CORNER and FOOT: the closure comes along
        for name in ("def rbox(", "CORNER = ", "FOOT = ", "A = "):
            self.assertIn(name, src)

    def test_not_a_builtin(self):
        with self.assertRaises(eject.EjectError):
            eject.source("src:0123456789abcdef")


class OnTheKernel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_studio import make_studio
        cls.st = make_studio(Path(TMP))

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def _round_trip(self, rid, values=None):
        st = self.st
        p = st.create(f"Eject {rid}", rid, values=values)
        before = st.head_summary(p)
        vals = dict(st.rev(p)["values"])
        r = edits.edit(st, p, [{"op": "eject"}], expect_head=p["head"])
        p2 = st.load(p["id"])
        self.assertEqual(r["head"], p2["head"])
        self.assertEqual(p2["head"], p["head"] + 1)
        self.assertTrue(is_source(st.rid(p2)))
        src = st.source_text(p2)
        self.assertTrue(featureprog.is_feature_design(src) or r["ejected"]["mode"] == "plain", r["ejected"])
        self.assertEqual(r["ejected"]["from"], rid)
        self.assertTrue(all(r["ejected"]["checks"].values()), r["ejected"])
        after = st.head_summary(p2)                         # the same solid, measured again from the saved head
        self.assertAlmostEqual(after["volume_mm3"], before["volume_mm3"], delta=1e-6 * max(1.0, before["volume_mm3"]))
        self.assertEqual(after["faces"], before["faces"])
        for a, b in zip(after["bbox"], before["bbox"]):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, delta=1e-4)
        self.assertEqual(st.rev(p2)["values"], vals)       # the values carry over unchanged
        return p2, r

    def test_generic_recipes_become_code(self):
        for rid in GENERIC:
            with self.subTest(rid=rid):
                self._round_trip(rid)

    def test_then_the_code_is_edited_and_eject_is_once(self):
        p, r = self._round_trip("shelf_bracket")
        self.assertEqual(r["ejected"]["mode"], "features")
        feats = featureprog.feature_ids(self.st.source_text(p))
        self.assertIn("arm", feats)
        with self.assertRaises(StudioError) as cm:          # already code
            edits.edit(self.st, p, [{"op": "eject"}])
        self.assertEqual(cm.exception.extra.get("kind"), "eject")

    def test_a_source_edit_on_a_builtin_says_eject(self):
        p = self.st.create("Stand", "device_stand")
        with self.assertRaises(StudioError) as cm:
            edits.edit(self.st, p, [{"op": "replace", "find": "x", "with": "y"}])
        self.assertIn('"eject"', cm.exception.hint)
        with self.assertRaises(StudioError):                # eject is an edit of its own
            edits.edit(self.st, p, [{"op": "eject"}, {"op": "set_param", "param": "width", "value": 90}])
        self.assertEqual(self.st.load(p["id"])["head"], p["head"])


if __name__ == "__main__":
    unittest.main()
