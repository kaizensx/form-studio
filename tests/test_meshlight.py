"""Light result meshes (form/meshlight.py and its users): a map drawn with few triangles where it is uniform, the same
surface, colours and normals as the refined one. Pure numpy, no kernel."""
import base64
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import analysis, dfm, meshlight  # noqa: E402
from form.analysis import refine  # noqa: E402


def b64(a, dtype):
    return base64.b64encode(np.ascontiguousarray(a, dtype=dtype).tobytes()).decode()


def plate():
    """A 40 x 6 plate in two kernel triangles and a 10 x 10 one in two more, refined as the maps refine them."""
    P = np.array([[0, 0, 0], [40, 0, 0], [40, 6, 0], [0, 6, 0], [50, 0, 0], [60, 0, 0], [60, 10, 0], [50, 10, 0]], float)
    T = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]])
    P2, T2, up = refine(P, T, 0.6)
    return P, T, P2, T2, up


def signed(P, T):
    p, q, r = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    return np.cross(q - p, r - p)[:, 2] / 2


class Coarsen(unittest.TestCase):
    def test_a_uniform_refinement_is_taken_back_with_the_same_area_and_winding(self):
        _P, _T, P2, T2, _up = plate()
        self.assertGreater(len(T2), 1000)
        out, par = meshlight.coarsen(P2, T2, np.zeros(len(T2), np.int64))
        self.assertLess(len(out), len(T2) / 2)
        self.assertAlmostEqual(float(signed(P2, out).sum()), float(signed(P2, T2).sum()), places=6)
        self.assertTrue((signed(P2, out) > 0).all())                  # one winding, none folded over
        self.assertEqual(len(par), len(out))

    def test_triangles_of_two_keys_are_never_merged_and_each_key_keeps_its_area(self):
        _P, _T, P2, T2, _up = plate()
        c = P2[T2].mean(axis=1)
        key = ((c[:, 0] > 12) & (c[:, 0] < 21)).astype(np.int64)        # a band of another colour across the plate
        key[c[:, 0] > 45] = -1                                        # -1: kept as it is
        out, par = meshlight.coarsen(P2, T2, key)
        for k in (0, 1):
            self.assertAlmostEqual(float(signed(P2, out)[key[par] == k].sum()), float(signed(P2, T2)[key == k].sum()), places=6)
        self.assertEqual(int((key[par] == -1).sum()), int((key == -1).sum()))
        # a merged triangle of the band stays within the band's own triangles
        xs = P2[out[key[par] == 1]][:, :, 0]
        self.assertTrue((xs.min() > 12 - 0.7) and (xs.max() < 21 + 0.7), (xs.min(), xs.max()))
        np.testing.assert_array_equal(np.sort(np.unique(key[par])), [-1, 0, 1])

    def test_a_soup_is_joined_by_its_corners_and_comes_back_as_a_soup(self):
        _P, _T, P2, T2, _up = plate()
        Q = P2[T2].astype(np.float32)
        out, par = meshlight.coarsen_soup(Q, np.zeros(len(Q), np.int64))
        self.assertEqual(out.shape[1:], (3, 3))
        self.assertEqual(out.dtype, np.float32)
        self.assertLess(len(out), len(Q) / 2)

        def area(q):
            return np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])[:, 2] / 2
        self.assertAlmostEqual(float(area(out.astype(float)).sum()), float(area(Q.astype(float)).sum()), places=3)

    def test_keys_by_vertex(self):
        col = np.array([[1, 2, 3, 255], [1, 2, 3, 255], [9, 9, 9, 255]], np.uint8)
        val = np.array([np.nan, np.nan, 1.0], np.float32)
        k = meshlight.vertex_key(col, val)
        self.assertEqual(k[0], k[1])
        self.assertNotEqual(k[0], k[2])
        self.assertEqual(list(meshlight.triangle_key(np.array([[0, 1, 0], [0, 1, 2]]), k)), [k[0], -1])


class Overlay(unittest.TestCase):
    def test_a_kernel_triangle_whose_samples_agree_is_drawn_whole(self):
        _P, T, P2, T2, up = plate()
        P = _P
        Q = P2[T2].astype(np.float32)
        key = np.zeros(len(Q), np.int64)
        c = Q.mean(axis=1)
        key[(c[:, 0] > 52) & (c[:, 0] < 55) & (c[:, 1] < 3)] = 2          # a failing patch on the second plate
        tris, src, vals = dfm.light_triangles(Q, key, up, P[T].astype(np.float32), np.arange(len(Q), dtype=np.float32))
        self.assertLessEqual(len(tris), 2 + len(Q) - int((up < 2).sum()))   # the long plate: its two triangles whole
        self.assertTrue(any(np.allclose(t, P[T[0]]) for t in tris[:4]))
        np.testing.assert_array_equal(np.unique(key[src]), [0, 2])
        self.assertAlmostEqual(float(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])[:, 2].sum()),
                               float(np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0])[:, 2].sum()), places=2)
        self.assertEqual(len(vals), len(tris))
        self.assertAlmostEqual(float(vals[0]), float(np.arange(len(Q))[up == 0].mean()), places=2)

    def test_an_overlay_written_dense_is_lightened_once_with_its_colours_and_faces(self):
        _P, _T, P2, T2, _up = plate()
        Q = P2[T2].astype(np.float32)
        n = len(Q)
        st = np.where(Q.mean(axis=1)[:, 0] > 45, 2, 0).astype(np.uint8)
        F = (Q.mean(axis=1)[:, 0] > 45).astype(np.uint32)
        rgb = np.array([[200, 200, 200, 255], [0, 0, 0, 255], [255, 0, 0, 255]], np.uint8)
        ov = {"positions": b64(Q.reshape(-1, 3), np.float32), "indices": b64(np.arange(3 * n), np.uint32),
              "status": b64(np.repeat(st, 3), np.uint8), "face": b64(F, np.uint32),
              "colors": b64(np.repeat(rgb[st], 3, axis=0), np.uint8), "values": ""}
        self.assertTrue(dfm.lighten(ov))
        self.assertFalse(dfm.lighten(ov))                             # once
        m = len(base64.b64decode(ov["positions"])) // 36
        self.assertLess(m, n / 2)
        st2 = np.frombuffer(base64.b64decode(ov["status"]), np.uint8).reshape(-1, 3)
        F2 = np.frombuffer(base64.b64decode(ov["face"]), np.uint32)
        col2 = np.frombuffer(base64.b64decode(ov["colors"]), np.uint8).reshape(-1, 3, 4)
        self.assertEqual(len(F2), m)
        self.assertTrue((st2 == st2[:, :1]).all())
        np.testing.assert_array_equal(st2[:, 0], np.where(F2 == 1, 2, 0))       # status follows its face here
        np.testing.assert_array_equal(col2[:, 0], rgb[st2[:, 0]])


class Maps(unittest.TestCase):
    def test_a_map_is_drawn_with_the_kernel_triangles_where_it_is_the_same(self):
        P, T, P2, T2, up = plate()
        val = np.where(P2[:, 0] > 45, P2[:, 0], 1.0).astype(np.float32)     # uniform on the long plate only
        col = np.zeros((len(P2), 4), np.uint8)
        nrm = np.tile([0, 0, 1], (len(P2), 1)).astype(np.float32)
        tri, used = analysis.light_mesh(P2, T2, T, up, [val, col, nrm])
        self.assertTrue(((tri >= 0) & (tri < len(used))).all())
        Pu = P2[used]
        self.assertAlmostEqual(float(signed(Pu, tri).sum()), float(signed(P2, T2).sum()), places=6)
        long_ = tri[Pu[tri].mean(axis=1)[:, 0] < 45]
        self.assertEqual(len(long_), 2)                              # the long plate: the kernel's two triangles
        short = tri[Pu[tri].mean(axis=1)[:, 0] > 45]
        self.assertEqual(len(short), int((P2[T2].mean(axis=1)[:, 0] > 45).sum()))   # the varying one as it was

    def test_a_cached_map_is_lightened_with_every_per_vertex_array(self):
        _P, _T, P2, T2, _up = plate()
        n = len(P2)
        out = {"positions": b64(P2, np.float32), "indices": b64(T2, np.uint32), "normals": b64(np.tile([0, 0, 1], (n, 1)), np.float32),
               "values": b64(np.where(P2[:, 0] > 45, P2[:, 0], 2.0), np.float32), "colors": b64(np.zeros((n, 4)), np.uint8),
               "variant_arrays": {"mean": {"values": b64(np.zeros(n), np.float32), "colors": b64(np.zeros((n, 4)), np.uint8)}}}
        self.assertTrue(analysis.lighten(out))
        self.assertFalse(analysis.lighten(out))
        m = len(base64.b64decode(out["positions"])) // 12
        self.assertLess(m, n)
        for k, size in (("normals", 12), ("values", 4), ("colors", 4)):
            self.assertEqual(len(base64.b64decode(out[k])) // size, m, k)
        self.assertEqual(len(base64.b64decode(out["variant_arrays"]["mean"]["values"])) // 4, m)
        tri = np.frombuffer(base64.b64decode(out["indices"]), np.uint32).reshape(-1, 3)
        self.assertLess(len(tri), len(T2) / 2)
        self.assertLess(int(tri.max()), m)


if __name__ == "__main__":
    unittest.main()
