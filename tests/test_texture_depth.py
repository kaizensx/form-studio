"""A texture reaches the depth it was asked for, and says what it reached.

The head-to-head that found it: a 0.6 mm honeycomb pressed into a 30 mm tube measured 0.17 mm mean relief, 0.4 % of
the band at full depth, irregular cells; the tool reported 0.6 mm. Three causes: the cylinder's long tessellation
strips were split into fans of slivers that folded through each other once moved, and the unfolding damped the whole
band; hex tiles were always projected triplanar (three lattices blended round a cylinder); and the result stated the
request. Now: longest-edge bisection, cylindrical tiles on a cylinder, a measured relief in the result, and a B-rep
helper (craft.cylinder_cells) for a regular pattern at an exact depth, as a hand-written model would cut it."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def tube(R=15.0, r=12.0, H=60.0):
    from build123d import Align, Cylinder
    B = (Align.CENTER, Align.CENTER, Align.MIN)
    return Cylinder(R, H, align=B) - Cylinder(r, H, align=B)


def tri(shape, tol=0.02, ang=0.1):
    vs, ts = shape.tessellate(tol, ang)
    return np.array([[v.X, v.Y, v.Z] for v in vs]), np.array(ts)


class MeshHex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from form.craft import meshtex as M
        cls.M = M
        P, T = tri(tube())
        cls.spec = M.MeshTexture("hex", amplitude=-0.6, scale=4, region=((-16, -16, 5), (16, 16, 55)),
                                 edge_falloff=0.5, max_edge=0.25)
        cls.V, cls.F, _, cls.info = M.apply(P, T, ["tube"] * len(T), [cls.spec], budget=M.EXPORT_BUDGET)

    def test_a_cylinder_gets_cylindrical_tiles(self):
        th = np.linspace(0, 2 * np.pi, 50)
        self.assertEqual(self.M.tile_projection(self.spec.validate(), np.full(50, 15.0)), "cylindrical")
        self.assertEqual(self.M.tile_projection(self.spec, np.abs(np.sin(th)) * 15 + 1), "triplanar")

    def test_the_pockets_reach_the_depth(self):
        rel = self.info["relief"][0]
        self.assertAlmostEqual(rel["max_mm"], 0.6, delta=0.01)
        self.assertGreater(rel["depth_area_pct"], 30.0)          # hex floors: about 40 % of the band
        self.assertGreater(rel["mean_mm"], 0.3)
        self.assertNotIn("short", rel)
        self.assertNotIn("unfolded", self.info)                  # nothing had to be damped

    def test_the_relief_is_what_the_mesh_shows(self):
        V, F = self.V, self.F
        a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
        ctr = (a + b + c) / 3
        rc = np.hypot(ctr[:, 0], ctr[:, 1])
        ar = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        band = (ctr[:, 2] > 6) & (ctr[:, 2] < 54) & (rc > 13.5)
        dep = 15 - rc[band]
        mean = float((dep * ar[band]).sum() / ar[band].sum())
        self.assertAlmostEqual(mean, self.info["relief"][0]["mean_mm"], delta=0.04)

    def test_no_slivers_fold(self):
        from form import meshcross
        self.assertEqual(len(meshcross.crossing(self.V, self.F)["pairs"]), 0)


class BrepCells(unittest.TestCase):
    def test_honeycomb_pockets_are_exact(self):
        from form import craft
        # a 12 mm band (three rows): the same exact pockets, in a test that fits CI's per-test time
        body = tube(H=22.0) - craft.cylinder_cells(15, 5, 17, cell=4, depth=0.6, wall=0.8)
        self.assertTrue(body.is_valid)
        V, _ = tri(body, 0.005, 0.05)
        r, z = np.hypot(V[:, 0], V[:, 1]), V[:, 2]
        out = r > 13.5
        self.assertAlmostEqual(float(r[out & (z > 5.01) & (z < 16.99)].min()), 14.4, places=3)
        self.assertAlmostEqual(float(r[out].max()), 15.0, places=3)
        self.assertAlmostEqual(float(r[out & ((z < 4.9) | (z > 17.1))].min()), 15.0, places=3)   # plain ends
        self.assertLess(body.volume, tube(H=22.0).volume - 300)  # about 420 mm3 of pockets

    def test_raised_cells(self):
        from form import craft
        cells = craft.cylinder_cells(15, 10, 20, cell=5, depth=0.5, wall=1.0, kind="diamond", inward=False)
        V, _ = tri(cells, 0.01, 0.1)
        self.assertAlmostEqual(float(np.hypot(V[:, 0], V[:, 1]).max()), 15.5, places=2)


if __name__ == "__main__":
    unittest.main()
