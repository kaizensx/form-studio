"""A photo taken at an angle is noticed, and corrected where what should be round says by how much; several square-on
views make a round boss round, and sizes read off photos are written as a designer would.

The head-to-head that found it: a handle photographed at a low angle was traced as if square on (head 41 mm wide
instead of about 59), and a three-view part got a 30 x 30 mm square boss where the views show a cylinder, with
sizes such as 50.07 and 28.16 left unrounded."""
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import multiphoto as MP  # noqa: E402
from form import phototrace as PT  # noqa: E402

PX = {"kind": "px_per_mm", "px_per_mm": 1.0}


def plate_photo(path: Path, squash: float = 1.0, hole: bool = True) -> Path:
    """A 400 x 200 px plate with rounded ends (R 100) and, optionally, a 80 px round through hole, seen square on
    (squash 1) or with the camera tilted (the picture squashed vertically)."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (700, 500), (245, 243, 238))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((150, 150, 550, 350), radius=100, fill=(70, 70, 75))
    if hole:
        d.ellipse((310, 210, 390, 290), fill=(245, 243, 238))
    if squash != 1.0:
        im = im.resize((700, int(round(500 * squash))), Image.Resampling.LANCZOS)
    im.save(path)
    return path


class Oblique(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_square_on_is_left_alone(self):
        r = PT.trace(plate_photo(self.d / "flat.png"), PX)
        self.assertNotIn("rectified", r)
        self.assertGreater(r["square_on"]["ratio"], 0.97)
        self.assertAlmostEqual(r["size_mm"][1], 200, delta=2)

    def test_a_see_through_hole_corrects_the_tilt(self):
        r = PT.trace(plate_photo(self.d / "tilt.png", 0.7), PX)
        self.assertIn("rectified", r)
        self.assertAlmostEqual(r["rectified"]["axis_ratio"], 0.7, delta=0.03)
        w, h = sorted(r["size_mm"], reverse=True)
        self.assertAlmostEqual(h / w, 0.5, delta=0.02)          # the plate's 2 : 1 back
        holes = [lp for lp in r["primitives"][1:] if lp[0]["k"] == "circle"]
        self.assertEqual(len(holes), 1)                          # the hole is a circle again

    def test_round_ends_are_warned_about_and_corrected_on_request(self):
        p = plate_photo(self.d / "tilt_nohole.png", 0.7, hole=False)
        r = PT.trace(p, PX)
        self.assertNotIn("rectified", r)
        self.assertIn("warning", r["square_on"])
        self.assertTrue(r["headline"].startswith("NOT SQUARE ON"))
        r2 = PT.trace(p, PX, rectify="round_ends")
        self.assertIn("rectified", r2)
        w, h = sorted(r2["size_mm"], reverse=True)
        self.assertAlmostEqual(h / w, 0.5, delta=0.03)

    def test_points_on_a_round_edge_correct_it(self):
        p = plate_photo(self.d / "tilt_pts.png", 0.7, hole=False)
        t = np.linspace(math.pi / 2, 3 * math.pi / 2, 9)         # the left end: centre (250, 250 * 0.7), R 100
        pts = np.c_[250 + 100 * np.cos(t), (250 + 100 * np.sin(t)) * 0.7].tolist()
        r = PT.trace(p, PX, rectify={"circle": pts})
        w, h = sorted(r["size_mm"], reverse=True)
        self.assertAlmostEqual(h / w, 0.5, delta=0.03)


class Views(unittest.TestCase):
    def test_snap_to_the_designers_grid_within_the_uncertainty(self):
        self.assertEqual(MP.snap(50.07, 0.1), (50.0, True))
        self.assertEqual(MP.snap(5.47, 0.07), (5.5, True))
        self.assertEqual(MP.snap(28.31, 0.05), (28.31, False))  # 0.19 off the grid: more than its uncertainty

    def test_cylinder_shading_reads_round_and_a_flat_face_does_not(self):
        from PIL import Image, ImageDraw
        with tempfile.TemporaryDirectory() as d:
            for name, shade in (("round", True), ("flat", False)):
                im = Image.new("RGB", (600, 400), (245, 243, 238))
                dr = ImageDraw.Draw(im)
                dr.rectangle((50, 250, 550, 320), fill=(150, 150, 145))           # the base plate
                for x in range(200, 400):                                         # the boss
                    g = int(110 + 80 * math.cos((x - 300) / 100 * 1.3)) if shade else 160
                    dr.line((x, 100, x, 249), fill=(g, g, g - 5))
                f = Path(d) / f"{name}.png"
                im.save(f)
                r = MP.shading(str(f))
                self.assertTrue(r["block"])
                self.assertEqual(r["round"], shade, r)


if __name__ == "__main__":
    unittest.main()
