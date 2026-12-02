"""Point-to-mesh distances (form/recon/distance.py MeshDistance) and compare_to_reference's comparison
(form/remodel/compare.py): exact against brute force, near the surface and far from it, and in seconds when the mesh
is nowhere near the design.

The case that used to take many minutes: a design compared with its own STL as exported for printing, which is placed
on the bed (moved about 106 mm). Every sample was then far from the other surface and the exact search tested
thousands of triangle pieces per point. It now walks a box tree (in Rust where the library is built; these tests run
the Python as well).
"""
from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_native_ports import python_original  # noqa: E402

BED = np.array([80.0, 70.0, 0.0])                   # where the print export puts a part made at the origin


def torus(R, r, nu, nv):
    u = np.linspace(0, 2 * np.pi, nu, endpoint=False)
    v = np.linspace(0, 2 * np.pi, nv, endpoint=False)
    U, W = np.meshgrid(u, v, indexing="ij")
    X = np.stack([(R + r * np.cos(W)) * np.cos(U), (R + r * np.cos(W)) * np.sin(U), r * np.sin(W)], -1).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(nu), np.arange(nv), indexing="ij")
    a, b = i * nv + j, ((i + 1) % nu) * nv + j
    c, d = ((i + 1) % nu) * nv + (j + 1) % nv, i * nv + (j + 1) % nv
    return X, np.concatenate([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, d], -1).reshape(-1, 3)])


def plate():
    """A 160 x 140 x 24 slab as a CAD tessellation gives it: few, long triangles."""
    lo, hi = np.array([0.0, 0, 0]), np.array([160.0, 140, 24])
    V = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    F = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                  [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    return V, F


def brute(Q, V, F):
    from form.recon.distance import closest_on_triangles
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    out = np.empty(len(Q))
    for i, q in enumerate(Q):
        c = closest_on_triangles(np.repeat(q[None], len(F), 0), A, B, C)
        out[i] = np.linalg.norm(c - q, axis=1).min()
    return out


class Exact(unittest.TestCase):
    """Every distance is the brute-force one (to 1e-9 of the mesh's size: points that close keep their bound)."""

    def check(self, use_python: bool):
        from form.recon import distance as dist
        saved = dist.nearest_in_boxes
        if use_python:
            dist.nearest_in_boxes = python_original("form.recon.distance", "nearest_in_boxes")
        try:
            rng = np.random.default_rng(3)
            for (V, F), (W, G) in ((torus(40, 12, 90, 30), torus(40, 12, 61, 23)), (plate(), plate())):
                md = dist.MeshDistance(V, F, 1.0)
                S, _, _ = dist.sample_surface(W, G, 1.0)
                Q = np.vstack([S[rng.choice(len(S), 300)],                        # on the other tessellation
                               S[rng.choice(len(S), 300)] + BED,                 # placed on the bed
                               V.min(0) + rng.uniform(-0.3, 1.3, (300, 3)) * np.ptp(V, axis=0)])   # anywhere
                D, Qc, TI = md.closest(Q)
                want = brute(Q, V, F)
                tol = 1e-9 * max(float(np.ptp(V, axis=0).max()), 1.0) * 2
                self.assertLess(float(np.abs(D - want).max()), tol)
                self.assertTrue(np.allclose(np.linalg.norm(Qc - Q, axis=1), D, atol=1e-9))
                A, B, C = V[F[TI, 0]], V[F[TI, 1]], V[F[TI, 2]]
                self.assertTrue(np.allclose(np.linalg.norm(dist.closest_on_triangles(Q, A, B, C) - Q, axis=1), D,
                                            atol=1e-9), "the triangle returned is the one at that distance")
        finally:
            dist.nearest_in_boxes = saved

    def test_module_as_built(self):
        self.check(use_python=False)

    def test_python(self):
        self.check(use_python=True)


class FarFromTheDesign(unittest.TestCase):
    """compare_to_reference on a design and its mesh 106 mm apart takes seconds (it took many minutes)."""

    BOUND_S = 60                                    # the Python fallback takes about 10 s here; the old search 53 s+

    def run_compare(self):
        from form.remodel import compare as cmp
        V, F = torus(40, 12, 120, 40)                  # the "mesh"
        P, T = torus(40, 12, 80, 30)                   # the design's tessellation
        t = time.perf_counter()
        r = cmp.compare(V + BED, F, P, T, tol=0.1)
        return r, time.perf_counter() - t

    def test_seconds_and_the_same_answer(self):
        r, dt = self.run_compare()
        self.assertLess(dt, self.BOUND_S, f"compare took {dt:.1f} s")
        # the numbers the exhaustive search gave before (the inputs are generated, so they do not change)
        self.assertAlmostEqual(r["hausdorff_mm"], 106.3117, places=3)
        self.assertFalse(r["within_tolerance"])
        self.assertEqual(r["regions_over_tolerance"], 2)

    def test_python_too(self):
        from form.recon import distance as dist
        saved = dist.nearest_in_boxes
        dist.nearest_in_boxes = python_original("form.recon.distance", "nearest_in_boxes")
        try:
            r, dt = self.run_compare()
        finally:
            dist.nearest_in_boxes = saved
        self.assertLess(dt, self.BOUND_S, f"compare took {dt:.1f} s with the Python search")
        self.assertAlmostEqual(r["hausdorff_mm"], 106.3117, places=3)
        self.assertEqual(r["regions_over_tolerance"], 2)


if __name__ == "__main__":
    unittest.main()
