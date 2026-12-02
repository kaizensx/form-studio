"""A dimension typed on the model is traced to the parameter that drives it (form/stagetools.py dim_edit).

The driving parameter wins: one whose millimetre is one millimetre of the size (a sensitivity of about 1 mm/mm),
named for that size, before a helper value (a literal lifted from the code, an offset) that moves the same faces.
Checked on the website's motor mount (site/tools/mount_design.py), where 70 mm of height once picked "Upright: box
height offset" and 60 mm of width found no parameter at all, and on two exemplars (a
bracket written as a recipe, an enclosure written as features, with its literals lifted); height, width and depth
on each.
The real kernel builds every candidate, in a temporary data folder."""
import atexit
import math
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
TMP = tempfile.mkdtemp(prefix="form-dim-on-model-")
atexit.register(shutil.rmtree, TMP, True)
ROOT = Path(__file__).resolve().parents[1]

from form import config, stagetools  # noqa: E402
from form.recipes.base import Param  # noqa: E402


def cand(key, rate, others=0.0, named=False, helper=False):
    return {"key": key, "rate": rate, "others": others, "named": named, "helper": helper}


class Ranking(unittest.TestCase):
    """dim_rank and the names, without the kernel."""

    def test_the_named_direct_parameter_beats_a_helper_that_moves_the_same_faces(self):
        found = [cand("upright_box_height_offset", 1.0, helper=True), cand("upright_pos_z_offset", -1.0, helper=True),
                 cand("h", 1.0, named=True)]
        self.assertEqual(sorted(found, key=stagetools.dim_rank)[0]["key"], "h")

    def test_a_direct_parameter_beats_a_scaled_one(self):
        found = [cand("rim", 2.0, named=True), cand("w", 1.0)]
        self.assertEqual(sorted(found, key=stagetools.dim_rank)[0]["key"], "w")

    def test_changing_only_this_size_still_comes_first(self):
        found = [cand("h", 1.0, others=1.0, named=True), cand("leg", 1.0, others=0.0)]
        self.assertEqual(sorted(found, key=stagetools.dim_rank)[0]["key"], "leg")

    def test_names_and_helpers(self):
        h = Param("h", "Height", 62, 50, 90, 0.5, "mm", "brief", "upright")
        d = Param("d", "Base depth", 52, 40, 90, 0.5, "mm", "brief", "base")
        off = Param("upright_box_height_offset", "Upright: box height offset", 0.01, 0, 1, 0.01, "mm", "form", "upright",
                    "Lifted from the code: 0.01")
        self.assertTrue(stagetools._named_for(h, 2))
        self.assertFalse(stagetools._named_for(h, 0))
        self.assertTrue(stagetools._named_for(d, 1))
        self.assertTrue(stagetools._helper(off))
        self.assertFalse(stagetools._helper(h))


class OnTheModel(unittest.TestCase):
    """Each design built once; each size typed 10 mm larger than it is, solved by the kernel."""

    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = TMP
        from form import exemplars
        from form.studio import Studio
        cls.st = Studio(config.load())
        cls.p = {"mount": cls.st.create_design("Motor mount", (ROOT / "site" / "tools" / "mount_design.py").read_text(encoding="utf-8")),
                 "bracket": cls.st.create_design("Gusseted bracket", exemplars.get("gusseted_bracket")["source"]),
                 "enclosure": cls.st.create_design("Screw post enclosure", exemplars.get("screw_post_enclosure")["source"])}

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()
        shutil.rmtree(TMP, ignore_errors=True)

    def solved(self, design, axis, key, by=10.0, rate=1.0):
        p = self.p[design]
        bb = self.st.head_summary(p)["bbox"]
        size = bb[1][axis] - bb[0][axis]
        out = stagetools.dim_edit(self.st, p, axis, size + by, mm=size)
        self.assertEqual(out["best"]["key"], key, out.get("text"))
        self.assertTrue(math.isclose(abs(out["best"]["rate"]), rate, abs_tol=0.05), out["best"])
        self.assertTrue(out["exact"], out.get("text"))
        self.assertTrue(math.isclose(out["size_mm"], size + by, abs_tol=stagetools.DIM_TOL), out)
        return out

    # the motor mount: width along X, the base's depth along Y, the height along Z
    def test_mount_height_is_height_not_its_offset(self):
        out = self.solved("mount", 2, "h")
        self.assertTrue(out["text"].startswith("Height "), out["text"])

    def test_mount_width_is_found(self):
        self.assertTrue(self.solved("mount", 0, "w")["text"].startswith("Width "))

    def test_mount_depth_is_found(self):
        self.assertTrue(self.solved("mount", 1, "d")["text"].startswith("Base depth "))

    # the bracket (a recipe): the shelf leg along X, the width along Y, the wall leg's height along Z
    def test_bracket_depth_is_the_shelf_leg(self):
        self.solved("bracket", 0, "shelf_leg")

    def test_bracket_width(self):
        self.solved("bracket", 1, "width")

    def test_bracket_height_is_the_wall_leg(self):
        self.solved("bracket", 2, "wall_leg")

    # the enclosure (features, literals lifted): box and lid side by side along X, so a millimetre of width is two
    # of the drawn size; the length along Y; the height along Z, not the wall that also moves it
    def test_enclosure_width_drives_both_parts(self):
        self.solved("enclosure", 0, "width", rate=2.0)

    def test_enclosure_depth_is_its_length(self):
        self.solved("enclosure", 1, "length")

    def test_enclosure_height(self):
        self.solved("enclosure", 2, "height")


if __name__ == "__main__":
    unittest.main()
