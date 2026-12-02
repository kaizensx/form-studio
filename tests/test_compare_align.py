"""compare_to_reference aligns a mesh that is the design only moved or turned (form/remodel/compare.py
compare_aligned): an export placed on the print bed, a model whose origin moved. It reports the motion and the
deviation after it, keeps the numbers as placed, and leaves a small offset that alignment does not remove to the
design (with what aligning would give).

The meshes are the tray of tests/remodel_fixtures.py (chamfered plate, rails, slot, hole, pin): not symmetric, so its
pose is known from its shape.
"""
from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remodel_fixtures as fx  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="form-align-"))


def load(path):
    from form.remodel import analyze as an
    V, F, _ = an.load(path)
    return V, F


def tray_with_hole(d: float) -> Path:
    from build123d import export_stl
    f = TMP / f"tray-hole-{d:g}.stl"
    if not f.exists():
        ns = {}
        exec(fx.tray_code(), ns)
        export_stl(ns["build_tray"](d)[-1][1], str(f), tolerance=0.005, angular_tolerance=0.1)
    return f


def turn_z(deg: float) -> np.ndarray:
    a = math.radians(deg)
    return np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1.0]])


class Aligned(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.V, cls.F = load(fx.export("tray", TMP))                 # the mesh
        cls.P, cls.T = load(tray_with_hole(4.0))                    # the design's tessellation: the same tray

    def run_cmp(self, V, align="auto", design=None):
        from form.remodel import compare as cmp
        P, T = design if design is not None else (self.P, self.T)
        return cmp.compare_aligned(V, self.F, P, T, tol=0.1, align=align)

    def test_in_place_is_not_aligned(self):
        r = self.run_cmp(self.V)
        self.assertFalse(r["aligned"])
        self.assertIsNone(r["fit"])                                 # within tolerance as placed: no fit is made
        self.assertTrue(r["res"]["within_tolerance"])

    def test_bed_placed_export_is_moved_back(self):
        from form.remodel import compare as cmp
        shift = np.array([80.0, 70.0, 0.0])
        r = self.run_cmp(self.V + shift)
        self.assertTrue(r["aligned"], r["why"])
        self.assertTrue(r["res"]["within_tolerance"])
        self.assertLess(r["res"]["hausdorff_mm"], 0.05)
        self.assertGreater(r["raw"]["hausdorff_mm"], 50)            # the numbers as placed are kept
        self.assertFalse(r["raw"]["within_tolerance"])
        fit = r["fit"]
        self.assertTrue(np.allclose(fit["offset"], shift, atol=0.02), fit["offset"])
        self.assertAlmostEqual(fit["moved_mm"], float(np.linalg.norm(shift)), delta=0.02)
        self.assertLess(fit["rotated_deg"], 0.05)
        self.assertEqual(cmp.describe_motion(fit), "moved 106 mm (x +80, y +70, z +0)")
        pub = cmp.alignment_public(fit)
        M = np.array(pub["mesh_to_design"])
        self.assertTrue(np.allclose(M[:3, 3], -shift, atol=0.02))

    def test_turned_and_moved(self):
        from form.remodel import compare as cmp
        R = turn_z(90)
        r = self.run_cmp(self.V @ R.T + np.array([5.0, -12.0, 3.0]))
        self.assertTrue(r["aligned"], r["why"])
        self.assertTrue(r["res"]["within_tolerance"], r["res"]["hausdorff_mm"])
        fit = r["fit"]
        self.assertAlmostEqual(fit["rotated_deg"], 90, delta=0.05)
        self.assertTrue(np.allclose(fit["axis"], [0, 0, 1], atol=1e-3), fit["axis"])
        self.assertIn("turned 90° about z", cmp.describe_motion(fit))

    def test_a_real_difference_stays_after_a_far_move(self):
        # the design's hole is 5 mm, the mesh's 4 mm, and the mesh is on the bed: aligned, and the hole still shows
        P, T = load(tray_with_hole(5.0))
        r = self.run_cmp(self.V + np.array([80.0, 70.0, 0.0]), design=(P, T))
        self.assertTrue(r["aligned"], r["why"])
        self.assertFalse(r["res"]["within_tolerance"])
        self.assertAlmostEqual(r["res"]["hausdorff_mm"], 0.5, delta=0.05)
        worst = r["res"]["worst_regions"][0]
        self.assertLess(np.hypot(worst["at"][0], worst["at"][1] - 40), 3.5)   # on the design's hole, design frame

    def test_a_small_offset_is_the_designs(self):
        # the design's hole is 5 mm and the mesh sits 0.3 mm off: aligning cannot make it fit, so it stays as placed
        P, T = load(tray_with_hole(5.0))
        r = self.run_cmp(self.V + np.array([0.3, 0.0, 0.0]), design=(P, T))
        self.assertFalse(r["aligned"], r["why"])
        self.assertIs(r["res"], r["raw"])
        self.assertIsNotNone(r["candidate"])                       # what aligning would give is there
        self.assertLess(r["candidate"]["hausdorff_mm"], r["raw"]["hausdorff_mm"] + 1e-9)

    def test_switches(self):
        shift = np.array([80.0, 70.0, 0.0])
        off = self.run_cmp(self.V + shift, align="off")
        self.assertFalse(off["aligned"])
        self.assertIsNone(off["fit"])
        on = self.run_cmp(self.V, align="on")
        self.assertTrue(on["aligned"])
        self.assertLess(on["fit"]["max_displacement_mm"], 0.05)
        from form.remodel import compare as cmp
        with self.assertRaises(ValueError):
            cmp.compare_aligned(self.V, self.F, self.P, self.T, align="maybe")


if __name__ == "__main__":
    unittest.main()
