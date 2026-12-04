"""The scan route measures per unit of surface, smooths scanner noise and fills holes with surface that continues
the curvature, as a hand-written cleanup does.

The head-to-head that found it: a mesh-to-CAD keycap reported a mean of 0.028 mm and 9.1 % of the surface over 0.1 mm;
measured area-weighted it was 0.046 mm and 16.6 %, so the agent stopped early. A noisy scan came back as rough as it
went in, its holes closed by flat fans 0.6 mm under the surrounding curvature."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import meshrepair  # noqa: E402
from form.recon import distance  # noqa: E402


def sphere(r=20.0, sub=5):
    """An icosphere made here (numpy only: the tests run where no mesh library is installed)."""
    t = (1 + 5 ** 0.5) / 2
    V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    V = [np.array(v, float) / np.linalg.norm(v) for v in V]
    for _ in range(sub):
        mid, nf = {}, []

        def m(a, b):
            k = (min(a, b), max(a, b))
            if k not in mid:
                p = V[a] + V[b]
                V.append(p / np.linalg.norm(p))
                mid[k] = len(V) - 1
            return mid[k]
        for a, b, c in F:
            ab, bc, ca = m(a, b), m(b, c), m(c, a)
            nf += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        F = nf
    return np.asarray(V, float) * r, np.asarray(F, np.int64)


def merged(vs, ts, tol=1e-6):
    """Vertices that coincide joined into one (a tessellation repeats them per face)."""
    P = np.asarray(vs, float)
    key = np.round(P / tol).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return P[first], inv.reshape(-1)[np.asarray(ts, np.int64)]


def holed(V, F, centre, radius):
    """The sphere with the triangles near `centre` taken out (one round hole)."""
    c = V[F].mean(axis=1)
    keep = np.linalg.norm(c - centre, axis=1) > radius
    F = F[keep]
    used = np.unique(F)
    remap = -np.ones(len(V), np.int64)
    remap[used] = np.arange(len(used))
    return V[used], remap[F]


class AreaWeighted(unittest.TestCase):
    def test_a_densely_meshed_corner_does_not_outvote_a_large_face(self):
        # a 10 x 10 square: one big triangle 0.5 mm off, and a tiny corner meshed with thousands of exact triangles
        V = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0]], float)
        F = np.array([[0, 1, 2]])
        d = np.r_[np.full(10, 0.5), np.zeros(10000)]
        w = np.r_[np.full(10, 5.0), np.full(10000, 1e-4)]       # the far samples stand for 50 mm2, the close for 1
        s = distance.area_stats(d, w, tol=0.1)
        self.assertGreater(s["mean_mm"], 0.45)
        self.assertGreater(s["over_tolerance_area_pct"], 95)
        self.assertLess(float(d.mean()), 0.001)                  # what a per-sample mean said
        self.assertEqual(distance.sample_weights(V, F, np.zeros(4, int)).sum(), 50.0)

    def test_compare_reports_area_statistics(self):
        from form.remodel import compare as C
        V, F = sphere(20.0, 4)
        P = V * (20.2 / 20.0)                                    # 0.2 mm all over
        r = C.compare(V, F, P, F, tol=0.1)
        for k in ("mean_mm", "rms_mm", "p95_mm", "p99_mm"):
            self.assertAlmostEqual(r[k], 0.2, delta=0.02, msg=k)
        self.assertGreater(r["over_tolerance_area_pct"], 99)


class Denoise(unittest.TestCase):
    def test_noise_is_removed_and_the_shape_kept(self):
        V, F = sphere()
        rng = np.random.default_rng(3)
        N = V / np.linalg.norm(V, axis=1, keepdims=True)
        noisy = V + N * rng.normal(0, 0.06, len(V))[:, None]
        W, rec = meshrepair.denoise(noisy, F)
        self.assertTrue(rec["applied"], rec)
        before = np.abs(np.linalg.norm(noisy, axis=1) - 20).mean()
        after = np.abs(np.linalg.norm(W, axis=1) - 20).mean()
        self.assertLess(after, 0.5 * before)
        self.assertLess(abs(np.linalg.norm(W, axis=1).mean() - 20), 0.02)     # Taubin: no shrinking

    def test_a_clean_surface_is_left_alone(self):
        V, F = sphere()
        W, rec = meshrepair.denoise(V, F)
        self.assertFalse(rec["applied"], rec)
        self.assertIs(W, V)

    def test_open_rims_stay(self):
        V, F = holed(*sphere(), np.array([0, 0, 20.0]), 5)
        rng = np.random.default_rng(1)
        noisy = V + rng.normal(0, 0.05, V.shape)
        W, rec = meshrepair.denoise(noisy, F, force=True)
        top = meshrepair.meshmod.topology(noisy, F)
        rim = np.unique(np.concatenate(top["_loops"]))
        self.assertTrue(np.array_equal(W[rim], noisy[rim]))


class FairFill(unittest.TestCase):
    def test_a_hole_in_a_sphere_is_closed_on_the_sphere(self):
        V, F = holed(*sphere(), np.array([0, 0, 20.0]), 4.5)
        V2, F2, reps, top = meshrepair.repair(V, F, fair=True)
        self.assertTrue(top["closed"])
        filled = [r for r in reps if r.get("method", "").startswith("faired")]
        self.assertEqual(len(filled), 1, reps)
        new = V2[len(V):]
        # the patch follows the sphere: its centre within a small share of the 0.9 mm sag (0.5 mm) a flat fill would leave
        self.assertLess(float(np.abs(np.linalg.norm(new, axis=1) - 20).max()), 0.08)
        flat = meshrepair.repair(V, F, fair=False)[0][len(V):]
        if len(flat):
            self.assertGreater(float(np.abs(np.linalg.norm(flat, axis=1) - 20).max()), 0.3)
        vol = meshrepair.meshmod.topology(V2, F2)["volume_mm3"]
        self.assertAlmostEqual(vol, 4 / 3 * np.pi * 20 ** 3, delta=0.01 * 4 / 3 * np.pi * 20 ** 3)

    def test_against_original_is_one_way_and_area_weighted(self):
        V, F = sphere(20.0, 4)
        r = meshrepair.against_original(V, F, V * 1.01, F, n=20000)
        self.assertAlmostEqual(r["mean_mm"], 0.2, delta=0.02)
        self.assertAlmostEqual(r["p95_mm"], 0.2, delta=0.03)


class SectionStack(unittest.TestCase):
    def test_a_tapered_rounded_box_reads_as_loft_sections(self):
        from build123d import Plane, Pos, Rectangle, RectangleRounded, Solid, Wire, loft  # noqa: F401
        from form.remodel import sections as sm
        lo = RectangleRounded(18, 16, 2)
        hi = Pos(0.5, 0.0, 10) * RectangleRounded(14, 12, 3)
        body = loft([lo, hi])
        vs, ts = body.tessellate(0.005, 0.05)
        V, F = merged([[v.X, v.Y, v.Z] for v in vs], ts)
        st = sm.stack(V, F, 2, n=8)
        rows = st["rows"]
        self.assertGreaterEqual(len(rows), 6)
        self.assertIsNone(st["breaks_at"])
        a, b = rows[0], rows[-1]
        self.assertAlmostEqual(a["u1"] - a["u0"], 18 - 4 * (a["level"] / 10), delta=0.1)
        self.assertGreater(b["r"], a["r"])                     # the corner radius grows towards the top
        self.assertGreater(b["u0"] + b["u1"], a["u0"] + a["u1"])   # and the top is offset: kept, not centred
        self.assertLess(max(r["max_mm"] for r in rows), 0.25)


if __name__ == "__main__":
    unittest.main()
