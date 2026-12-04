"""Wave M's analysis maps against known answers: zebra stripes, curvature and draft, on solids whose answer is
known by construction (a sphere, a cylinder, a filleted block, a drafted block). Real kernel, in this process."""
import math
import sys
import unittest
from pathlib import Path

import numpy as np  # noqa: E402
from build123d import Align, Axis, Box, Cylinder, Sphere, fillet  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

from form import analysis as an  # noqa: E402
from test_analysis import arr, put  # noqa: E402

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Maths(unittest.TestCase):
    def test_draft_of_known_normals(self):
        up, wall, down = (0, 0, 1), (1, 0, 0), (0, 0, -1)
        tilted = (math.cos(math.radians(2)), 0, math.sin(math.radians(2)))       # a wall leaning 2° towards the pull
        a, cls = an.draft_field(np.array([up, wall, down, tilted]), "+z", 1.0)
        np.testing.assert_allclose(a, [90, 0, -90, 2], atol=1e-9)
        self.assertEqual(list(cls), [an.DR_PLUS, an.DR_FAIL, an.DR_MINUS, an.DR_PLUS])
        _a, cls3 = an.draft_field(np.array([tilted]), "+z", 3.0)                  # a stricter threshold fails it
        self.assertEqual(list(cls3), [an.DR_FAIL])
        _a, clsx = an.draft_field(np.array([wall]), "+x", 1.0)                    # pulled along x the wall is a top
        self.assertEqual(list(clsx), [an.DR_PLUS])
        with self.assertRaises(ValueError):
            an.pull_dir("+w")

    def test_zebra_is_a_function_of_the_normal_only(self):
        _r, up, fwd = __import__("form.render", fromlist=["_camera_ae"])._camera_ae(-55, 28)
        n = np.array([[0, 0, 1.0], [0, 0, 1.0], [1.0, 0, 0]])
        ph = an.zebra_field(n, fwd, up)
        self.assertEqual(ph[0], ph[1])                   # the same normal anywhere: the same stripe
        self.assertTrue(np.all((ph >= 0) & (ph < 1)))
        # a normal turning through 180° of reflection passes through every stripe once
        t = np.radians(np.linspace(-80, 80, 2001))
        side = np.cross(fwd, up)
        sweep = np.outer(np.cos(t), -np.asarray(fwd)) + np.outer(np.sin(t), up)
        ph = an.zebra_field(sweep / np.linalg.norm(sweep, axis=1, keepdims=True), fwd, up)
        wraps = int(np.sum(np.abs(np.diff(ph)) > 0.5))
        self.assertGreaterEqual(wraps, an.ZEBRA_STRIPES * 160 // 90 - 2)
        self.assertEqual(side.shape, (3,))

    def test_curvature_scale_ignores_flat_and_is_area_weighted(self):
        v = np.array([0, 0, 0, 0.1, 0.1, 0.1, 5.0])
        w = np.array([100, 100, 100, 10, 10, 10, 0.01])
        self.assertAlmostEqual(an.curvature_scale(v, w), 0.1)
        self.assertEqual(an.curvature_scale(np.zeros(4), np.ones(4)), 1e-6)


class Maps(unittest.TestCase):
    def test_sphere_curvature_is_one_over_r_and_convex(self):
        put("vm-sphere", Sphere(10))
        r = an.op_analysis("vm-sphere", "x", {}, map="curvature")
        self.assertEqual(r["evidence"], "computed")
        va = r["variant_arrays"]
        mean = arr(va["mean"]["values"], np.float32, 1)[:, 0]
        gauss = arr(va["gaussian"]["values"], np.float32, 1)[:, 0]
        ok = np.isfinite(mean)
        self.assertGreater(ok.mean(), 0.95)
        np.testing.assert_allclose(np.median(mean[ok]), 0.1, rtol=1e-3)            # 1/r, positive: convex
        np.testing.assert_allclose(np.median(gauss[ok]), 0.01, rtol=1e-3)          # 1/r²
        self.assertIn("B-rep", r["legend"]["what"])
        self.assertIn("not", r["legend"]["not"].lower())
        self.assertEqual(len(arr(r["normals"], np.float32, 3)), len(mean))

    def test_a_hole_is_concave_and_a_boss_convex(self):
        boss = Cylinder(5, 20, align=A)
        put("vm-boss", boss)
        r = an.op_analysis("vm-boss", "x", {}, map="curvature")
        P = arr(r["positions"], np.float32, 3)
        mean = arr(r["variant_arrays"]["mean"]["values"], np.float32, 1)[:, 0]
        side = (np.hypot(P[:, 0], P[:, 1]) > 4.99) & (P[:, 2] > 1) & (P[:, 2] < 19)
        np.testing.assert_allclose(mean[side], 0.1, atol=1e-4)                     # (1/5 + 0)/2
        caps = (P[:, 2] < 1e-6) | (P[:, 2] > 20 - 1e-6)
        np.testing.assert_allclose(mean[caps & (np.hypot(P[:, 0], P[:, 1]) < 4.9)], 0, atol=1e-9)
        holed = Box(30, 30, 20, align=A) - Cylinder(5, 20, align=A)
        put("vm-hole", holed)
        r = an.op_analysis("vm-hole", "x", {}, map="curvature")
        P = arr(r["positions"], np.float32, 3)
        mean = arr(r["variant_arrays"]["mean"]["values"], np.float32, 1)[:, 0]
        bore = (np.abs(np.hypot(P[:, 0], P[:, 1]) - 5) < 0.01) & (P[:, 2] > 1) & (P[:, 2] < 19)
        self.assertGreater(bore.sum(), 10)
        np.testing.assert_allclose(mean[bore], -0.1, atol=1e-4)

    def test_draft_on_a_plain_block_fails_its_walls(self):
        put("vm-block", Box(20, 10, 8, align=A))
        r = an.op_analysis("vm-block", "x", {}, map="draft", pull="+z", min_draft=1.0)
        # 2·(20·8 + 10·8) of 2·(20·10) + 2·(20·8 + 10·8) is wall: 480 of 880 mm²
        self.assertAlmostEqual(r["stats"]["fail_mm2"], 480, delta=0.5)
        self.assertAlmostEqual(r["stats"]["fail_pct"], 100 * 480 / 880, delta=0.1)
        self.assertEqual(r["verdict"], "fail")
        self.assertIn("undercut", r["legend"]["not"])
        r2 = an.op_analysis("vm-block", "x", {}, map="draft", pull="+x", min_draft=1.0)
        self.assertAlmostEqual(r2["stats"]["fail_mm2"], 2 * (20 * 10 + 20 * 8), delta=0.5)

    def test_zebra_payload_has_brep_normals_and_a_fillet_is_tangent(self):
        blk = fillet(Box(20, 20, 10, align=A).edges().filter_by(Axis.Z), 3)
        m = put("vm-fillet", blk)
        r = an.op_analysis("vm-fillet", "x", {}, map="zebra")
        N = arr(r["normals"], np.float32, 3)
        P = arr(r["positions"], np.float32, 3)
        self.assertEqual(len(N), len(P))
        np.testing.assert_allclose(np.linalg.norm(N, axis=1), 1, atol=1e-5)
        # G1: at every point where the fillet meets a flat side, both faces' vertices carry the same normal
        f = an._fields[("vm-fillet", an.TOL)]
        planar = np.array([m["faces"][i]["face"].geom_type.name == "PLANE" for i in f["face_of"][f["shown"]]])
        flat_side = planar & (np.abs(N[:, 2]) < 0.5)
        curved = ~planar
        from scipy.spatial import cKDTree
        tree = cKDTree(P[curved])
        d, j = tree.query(P[flat_side])
        seam = d < 1e-6
        self.assertGreater(seam.sum(), 4)
        dots = np.einsum("ij,ij->i", N[flat_side][seam], N[curved][j[seam]])
        self.assertGreater(dots.min(), 0.9999)
        self.assertIn("continuity", r["legend"]["unit"])


if __name__ == "__main__":
    unittest.main()
