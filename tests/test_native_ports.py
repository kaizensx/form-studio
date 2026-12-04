"""The native (Rust) ports in .fast/ports give the same results as the Python they replace.

Each module that has a port ends with a fast-anything block that swaps the Rust function in when its library is
built (scripts/build_native.py; .fast/lib in a checkout, the same place inside the packaged app) and keeps the Python
otherwise. These tests load the Python original next to the Rust one and compare them on inputs the recorded calls
do not cover (full-size renders, ties, degenerate and off-screen triangles). Without the built library they check that
the module falls back to the Python.
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / ".fast" / "lib"


def python_original(module: str, name: str):
    """The function as the Python source defines it (the module loaded again with the swap switched off)."""
    path = ROOT / (module.replace(".", "/") + ".py")
    spec = importlib.util.spec_from_file_location(f"_py_reference_{module.replace('.', '_')}", path,
                                                  submodule_search_locations=None)
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = module.rpartition(".")[0]
    old = os.environ.get("FAST_ANYTHING_DISABLE")
    os.environ["FAST_ANYTHING_DISABLE"] = "1"
    sys.modules[spec.name] = mod                  # dataclasses look their module up while the class is made
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.modules.pop(spec.name, None)
        if old is None:
            os.environ.pop("FAST_ANYTHING_DISABLE", None)
        else:
            os.environ["FAST_ANYTHING_DISABLE"] = old
    return getattr(mod, name)


def native(ext: str, name: str):
    if str(LIB) not in sys.path:
        sys.path.append(str(LIB))
    try:
        return getattr(importlib.import_module(ext), name)
    except ImportError:
        return None


PORTED = (("form.render", "_raster"), ("form.recon.fit", "_jacobian"),
          ("form.recon.distance", "closest_on_triangles"), ("form.mesh_audit", "audit"),
          ("form.recon.distance", "nearest_in_boxes"), ("form.collide", "triangle_distance"),
          ("form.collide", "triangles_cross"), ("form.collide", "near_pairs"), ("form.collide", "nearest_within"),
          ("form.collide", "inside"))

FALLBACK = r"""
import importlib.abc, json, sys
class NoNative(importlib.abc.MetaPathFinder):        # a checkout or bundle without the built libraries
    def find_spec(self, name, path=None, target=None):
        if name.startswith("fa_form_"):
            raise ImportError(name)
sys.meta_path.insert(0, NoNative())
import importlib
out = {}
for module, name in json.loads(sys.argv[1]):
    out[module + "." + name] = type(getattr(importlib.import_module(module), name)).__name__
import numpy as np
from form import render
z, i = render._raster(np.array([[0.0, 9, 0]]), np.array([[0.0, 0, 9]]), np.zeros((1, 3)), 12, 10)
out["drawn"] = int((i == 0).sum())
print(json.dumps(out))
"""


class Fallback(unittest.TestCase):
    def run_py(self, env_extra: dict) -> dict:
        import json
        import subprocess
        env = {**os.environ, "FORM_SKIP_UI": "1", **env_extra}
        out = subprocess.run([sys.executable, "-c", FALLBACK, json.dumps(PORTED)], cwd=ROOT, env=env,
                             capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        return json.loads(out.stdout.strip().splitlines()[-1])

    def test_without_the_libraries_the_python_runs(self):
        got = self.run_py({})
        for module, name in PORTED:
            self.assertEqual(got[module + "." + name], "function", module + "." + name)
        self.assertGreater(got["drawn"], 10)

    def test_the_switch_turns_them_off(self):
        got = self.run_py({"FAST_ANYTHING_DISABLE": "1"})
        for module, name in PORTED:
            self.assertEqual(got[module + "." + name], "function", module + "." + name)


def same_floats(a, b) -> bool:
    return a.shape == b.shape and a.dtype == b.dtype and bool(np.array_equal(a, b, equal_nan=True))


class Raster(unittest.TestCase):
    """form.render._raster: z-buffer of screen-space triangles."""

    @classmethod
    def setUpClass(cls):
        cls.py = staticmethod(python_original("form.render", "_raster"))
        cls.rs = native("fa_form_render__raster", "_raster")

    def test_module_uses_what_is_built(self):
        from form import render
        if self.rs is None:
            self.assertEqual(render._raster.__module__, "form.render", "no library: the Python must stay")
        else:
            self.assertIs(render._raster, self.rs)

    def check(self, X, Y, Z, w, h):
        if self.rs is None:
            self.skipTest("native library not built (scripts/build_native.py)")
        zp, ip = self.py(X, Y, Z, w, h)
        zr, ir = self.rs(X, Y, Z, w, h)
        self.assertTrue(same_floats(zp, zr), "depth buffers differ")
        self.assertTrue(np.array_equal(ip, ir) and ip.dtype == ir.dtype and ip.shape == ir.shape,
                        f"winners differ at {int((ip != ir).sum())} pixels")

    def test_full_size_random_scene(self):
        rng = np.random.default_rng(7)
        w, h = 1920, 1360
        n = 6000
        c = rng.uniform([-50, -50], [w + 50, h + 50], size=(n, 2))
        s = rng.uniform(1, 90, size=(n, 1))
        X = c[:, :1] + rng.normal(size=(n, 3)) * s
        Y = c[:, 1:] + rng.normal(size=(n, 3)) * s
        Z = rng.normal(size=(n, 3)) * 20
        self.check(X, Y, Z, w, h)

    def test_ties_go_to_the_earlier_triangle(self):
        X = np.array([[0, 100, 0], [0, 100, 0], [10, 90, 10]], dtype=np.float64)
        Y = np.array([[0, 0, 100], [0, 0, 100], [10, 10, 90]], dtype=np.float64)
        Z = np.array([[1, 1, 1], [1, 1, 1], [1, 1, 1]], dtype=np.float64)
        self.check(X, Y, Z, 120, 120)
        Z[2] = 0.5
        self.check(X, Y, Z, 120, 120)

    def test_degenerate_offscreen_and_nan(self):
        X = np.array([[5, 5, 5], [-100, -90, -95], [10, 60, 10], [np.nan, 1, 2], [3, 40, 3]], dtype=np.float64)
        Y = np.array([[5, 9, 12], [10, 10, 30], [10, 10, 60], [1, 2, 3], [3, 3, 40]], dtype=np.float64)
        Z = np.array([[0, 0, 0], [0, 0, 0], [np.nan, np.nan, np.nan], [0, 0, 0], [-0.0, -0.0, -0.0]], dtype=np.float64)
        self.check(X, Y, Z, 64, 48)

    def test_empty_and_strided_input(self):
        e = np.zeros((0, 3))
        self.check(e, e, e, 8, 6)
        S = np.random.default_rng(3).uniform(0, 30, size=(200, 3, 3))
        self.check(S[..., 0], S[..., 1], S[..., 2], 32, 32)     # views with strides, as render_png passes Z


def close(a, b, rel=1e-9) -> bool:
    """Same shape and dtype, NaN where the other has NaN, values within rel of the largest magnitude."""
    if a.shape != b.shape or a.dtype != b.dtype:
        return False
    if not np.array_equal(np.isnan(a), np.isnan(b)):
        return False
    m = ~np.isnan(a)
    scale = max(float(np.max(np.abs(a[m]), initial=0.0)), 1e-300)
    return bool(np.all(np.abs(a[m] - b[m]) <= rel * scale))


class Jacobian(unittest.TestCase):
    """form.recon.fit._jacobian: the analytic Jacobian the cone, sphere and torus fits use."""

    @classmethod
    def setUpClass(cls):
        cls.py = staticmethod(python_original("form.recon.fit", "_jacobian"))
        cls.rs = native("fa_form_recon_fit__jacobian", "_jacobian")

    def setUp(self):
        if self.rs is None:
            self.skipTest("native library not built (scripts/build_native.py)")

    def test_every_kind_on_random_points(self):
        rng = np.random.default_rng(11)
        sizes = {"sphere": 4, "cylinder": 6, "cone": 7, "torus": 7}
        for kind, k in sizes.items():
            for n in (0, 1, 9, 400):
                P = rng.normal(size=(n, 3)) * 30
                x = rng.normal(size=k) * 5
                x[3:5] = rng.uniform(-3, 3, size=len(x[3:5]))
                with self.subTest(kind=kind, n=n):
                    self.assertTrue(close(self.py(kind, x, P), self.rs(kind, x, P)))

    def test_points_on_the_axis_and_zero_signs(self):
        P = np.array([[0.0, 0.0, 5.0], [0.0, 0.0, -2.0], [1.0, 0.0, 0.0]])
        for kind, x in (("cylinder", [0, 0, 0, 0, 0, 0.0]), ("cone", [0, 0, 0, 0, 0, 2.0, 0.0]),
                        ("torus", [0, 0, 0, 0, 0, 0.0, -0.0]), ("sphere", [0, 0, 5.0, 0.0])):
            with self.subTest(kind=kind):
                a, b = self.py(kind, np.array(x), P), self.rs(kind, np.array(x), P)
                self.assertTrue(close(a, b))
                self.assertTrue(np.array_equal(np.signbit(a[:, -1]), np.signbit(b[:, -1])))

    def test_an_unknown_kind_raises_like_the_python(self):
        P = np.zeros((2, 3))
        with self.assertRaises(ValueError):
            self.py("plane", np.zeros(5), P)
        with self.assertRaises(ValueError):
            self.rs("plane", np.zeros(5), P)


class ClosestOnTriangles(unittest.TestCase):
    """form.recon.distance.closest_on_triangles: the nearest point of each triangle to its point."""

    @classmethod
    def setUpClass(cls):
        cls.py = staticmethod(python_original("form.recon.distance", "closest_on_triangles"))
        cls.rs = native("fa_form_recon_distance_closest_on_triangles", "closest_on_triangles")

    def setUp(self):
        if self.rs is None:
            self.skipTest("native library not built (scripts/build_native.py)")

    def check(self, P, A, B, C):
        with np.errstate(all="ignore"):
            a = self.py(P, A, B, C)
        b = self.rs(P, A, B, C)
        self.assertTrue(close(a, b), "closest points differ")

    def test_every_region(self):
        rng = np.random.default_rng(5)
        n = 50_000                                   # larger than any recorded call
        A, B, C = (rng.normal(size=(n, 3)) for _ in range(3))
        P = rng.normal(size=(n, 3)) * 3
        self.check(P, A, B, C)

    def test_degenerate_triangles(self):
        a = np.array([[0.0, 0, 0], [1, 1, 1], [0, 0, 0], [2, 0, 0]])
        b = np.array([[0.0, 0, 0], [1, 1, 1], [1, 0, 0], [2, 0, 0]])
        c = np.array([[0.0, 0, 0], [1, 1, 1], [2, 0, 0], [2, 0, 0]])
        p = np.array([[1.0, 2, 3], [0, 0, 0], [0.5, 1, 0], [np.nan, 0, 0]])
        self.check(p, a, b, c)
        e = np.zeros((0, 3))
        self.check(e, e, e, e)


class NearestInBoxes(unittest.TestCase):
    """form.recon.distance.nearest_in_boxes: the closest triangle under a bound, through a box tree. The Rust walks
    each point closest box first and the Python measures every candidate; the answer must be the same triangle at the
    same distance; of triangles within the tie of the closest, both take the lowest id (distance.pick)."""

    @classmethod
    def setUpClass(cls):
        cls.py = staticmethod(python_original("form.recon.distance", "nearest_in_boxes"))
        cls.rs = native("fa_form_recon_distance_nearest_in_boxes", "nearest_in_boxes")

    def setUp(self):
        if self.rs is None:
            self.skipTest("native library not built (scripts/build_native.py)")

    def tree(self, V, F, spacing):
        from form.recon.distance import MeshDistance
        md = MeshDistance(V, F, spacing)
        b = md.boxes
        return md, (b.flat, b.starts, b.order, b.prim6, md.pa, md.pb, md.pc, b.LEAF, md.piece_of, md.eps)

    def check(self, P, R, args):
        from form.recon.distance import closest_on_triangles
        d0, q0, t0 = self.py(P, R, *args)
        d1, q1, t1 = self.rs(np.ascontiguousarray(P), np.ascontiguousarray(R), *args)
        self.assertEqual((d1.dtype, q1.dtype, t1.dtype), (d0.dtype, q0.dtype, t0.dtype))
        self.assertTrue(np.array_equal(np.isinf(d0), np.isinf(d1)), "found where the other found none")
        f = np.isfinite(d0)
        self.assertTrue(np.array_equal(t0[~f], t1[~f]) and (t1[~f] == -1).all())
        # the Rust's dot products add in order; numpy's einsum may not: a few units in the last place
        self.assertLess(float(np.abs(d0[f] - d1[f]).max(initial=0)), 1e-9)
        same = t0 == t1
        self.assertGreaterEqual(float(same[f].mean()) if f.any() else 1.0, 0.999, "the same choice (but at a tie edge)")
        self.assertTrue(np.allclose(q0[same], q1[same], rtol=0, atol=1e-9), "the same triangle, the same point")
        A, B, C = args[4], args[5], args[6]
        k = np.flatnonzero(f & ~same)                  # ties: the Rust's triangle is at the same distance
        if len(k):
            q = closest_on_triangles(P[k], A[t1[k]], B[t1[k]], C[t1[k]])
            self.assertLess(float(np.abs(np.linalg.norm(q - P[k], axis=1) - d0[k]).max()), 1e-9)
        return float(f.mean()) if len(f) else 1.0

    def torus(self, nu, nv):
        u = np.linspace(0, 2 * np.pi, nu, endpoint=False)
        v = np.linspace(0, 2 * np.pi, nv, endpoint=False)
        U, W = np.meshgrid(u, v, indexing="ij")
        X = np.stack([(40 + 12 * np.cos(W)) * np.cos(U), (40 + 12 * np.cos(W)) * np.sin(U), 12 * np.sin(W)],
                     -1).reshape(-1, 3)
        i, j = np.meshgrid(np.arange(nu), np.arange(nv), indexing="ij")
        a, b = i * nv + j, ((i + 1) % nu) * nv + j
        c, d = ((i + 1) % nu) * nv + (j + 1) % nv, i * nv + (j + 1) % nv
        return X, np.concatenate([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, d], -1).reshape(-1, 3)])

    def test_near_far_and_bounded(self):
        rng = np.random.default_rng(11)
        V, F = self.torus(150, 50)
        md, args = self.tree(V, F, 0.8)
        P = np.vstack([V[rng.choice(len(V), 1500)] + rng.normal(scale=0.2, size=(1500, 3)),   # near the surface
                       rng.uniform(-150, 150, size=(1500, 3)),                                 # far from it
                       V[rng.choice(len(V), 200)]])                                           # on vertices: ties
        found = self.check(P, np.full(len(P), np.inf), args)
        self.assertEqual(found, 1.0)
        D = md.closest(P)[0]
        found = self.check(P, D * rng.uniform(0.5, 1.5, len(P)) + 1e-9, args)   # bounds above and below
        self.assertTrue(0.2 < found < 0.95)

    def test_one_leaf_and_empty(self):
        V = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]])
        F = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]])
        _, args = self.tree(V, F, 10.0)
        P = np.array([[0.2, 0.2, 0.2], [5, 5, 5], [0.0, 0, 0]])
        self.check(P, np.full(3, np.inf), args)
        self.check(P, np.zeros(3), args)
        e = np.zeros((0, 3))
        self.check(e, np.zeros(0), args)

    def test_refuses_a_bad_layout(self):
        _, args = self.tree(*self.torus(20, 10), 1.0)
        flat, starts, order, prim6, A, B, C, leaf, tid, tie = args
        P = np.zeros((2, 3))
        with self.assertRaises(ValueError):
            self.rs(P, np.ones(3), *args)
        with self.assertRaises(ValueError):
            self.rs(P, np.ones(2), flat[:-1], starts, order, prim6, A, B, C, leaf, tid, tie)
        with self.assertRaises(ValueError):
            self.rs(P, np.ones(2), flat, starts, order + len(A), prim6, A, B, C, leaf, tid, tie)
        with self.assertRaises(ValueError):
            self.rs(P, np.ones(2), flat, starts, order, prim6, A, B, C, leaf, tid[:3], tie)


class Audit(unittest.TestCase):
    """form.mesh_audit.audit: the STL screen. The Rust port's result must be the Python's exactly (same keys in the
    same order, same types, the same floats bit for bit: CPython 3.12's compensated sum included)."""

    @classmethod
    def setUpClass(cls):
        cls.py = staticmethod(python_original("form.mesh_audit", "audit"))
        cls.Triangles = python_original("form.mesh_audit", "Triangles")
        cls.rs = native("fa_form_mesh_audit_audit", "audit")

    def setUp(self):
        if self.rs is None:
            self.skipTest("native library not built (scripts/build_native.py)")

    def same(self, *a, **k):
        try:
            want = self.py(*a, **k)
        except Exception as e:  # noqa: BLE001 - the port must raise the same kind of error
            with self.assertRaises(type(e)):
                self.rs(*a, **k)
            return
        got = self.rs(*a, **k)
        self.assertEqual(list(want), list(got))
        for key in want:
            self.assertEqual(repr(want[key]), repr(got[key]), key)

    @staticmethod
    def sphere(n=40, r=10.0, at=(0.0, 0.0, 0.0)):
        import math
        tris = []
        for i in range(n):
            t0, t1 = math.pi * i / n, math.pi * (i + 1) / n
            for j in range(2 * n):
                p0, p1 = 2 * math.pi * j / (2 * n), 2 * math.pi * (j + 1) / (2 * n)
                q = [(at[0] + r * math.sin(t) * math.cos(p), at[1] + r * math.sin(t) * math.sin(p), at[2] + r * math.cos(t))
                     for t, p in ((t0, p0), (t1, p0), (t1, p1), (t0, p1))]
                if i:
                    tris.append((q[0], q[1], q[2]))
                if i < n - 1:
                    tris.append((q[0], q[2], q[3]))
        return tris

    def test_closed_meshes_and_settings(self):
        s = self.sphere()
        self.same(s)
        self.same(s, bed=(180, 180, 180), margin=2.0, expected_size=[20.0, 20.0, 20.0], dimension_tolerance=0.05)
        self.same(s, bed=(15, 15, 15), margin=1)
        self.same(s, weld_grid=0.5)

    def test_solids_from_the_parts_sidecar(self):
        a, b = self.sphere(), self.sphere(12, 4.0, (30.0, 0, 0))
        t = self.Triangles(a + b)
        t.parts = [len(a), len(b)]
        self.same(t, expected_components=2)
        self.same(list(t), parts=[len(a), len(b)], expected_components=2)
        self.same(list(t), parts=[1, 2])                       # counts that do not add up: one mesh

    def test_defects_and_refusals(self):
        s = self.sphere(10)
        self.same(s[:-1])                                     # open
        self.same(s + s[:3])                                  # duplicates
        self.same([tuple(reversed(t)) for t in s])            # inside out
        self.same([((0, 0, 0), (1, 0, 0), (2, 0, 0))])         # ints, degenerate
        self.same([])
        self.same([((0.0, 0.0, float("nan")), (1.0, 0, 0), (0, 1.0, 0))])
        self.same([((0.0, 0.0), (1.0, 0, 0), (0, 1.0, 0))])
        self.same(s, bed=(180, 180, float("inf")))
        self.same(s, margin=-1)
        self.same(s, expected_size=[1, 2])


def _soup(rng, n, spread=10.0, size=1.0):
    """n random triangles in a box `spread` wide, each about `size` across."""
    a = rng.uniform(-spread / 2, spread / 2, size=(n, 3))
    return a, a + rng.normal(size=(n, 3)) * size, a + rng.normal(size=(n, 3)) * size


class TriangleDistance(unittest.TestCase):
    """form.collide.triangle_distance and triangles_cross: row-wise distance with the closest points, and crossing.
    The same bits as the Python (its dot products are summed left to right for that), ties included."""

    @classmethod
    def setUpClass(cls):
        cls.py = staticmethod(python_original("form.collide", "triangle_distance"))
        cls.pyx = staticmethod(python_original("form.collide", "triangles_cross"))
        cls.rs = native("fa_form_collide_triangle_distance", "triangle_distance")
        cls.rsx = native("fa_form_collide_triangle_distance", "triangles_cross")

    def setUp(self):
        if self.rs is None:
            self.skipTest("native library not built (scripts/build_native.py)")

    def check(self, A, B):
        with np.errstate(all="ignore"):
            a, ax = self.py(A, B), self.pyx(A, B)
        b, bx = self.rs(A, B), self.rsx(A, B)
        for x, y in zip(a, b):
            self.assertTrue(same_floats(x, y), "distances or closest points differ")
        self.assertTrue(np.array_equal(ax, bx), "crossings differ")

    def test_random_pairs_near_and_crossing(self):
        rng = np.random.default_rng(11)
        n = 40_000                                   # several threads
        self.check(_soup(rng, n, 3.0), _soup(rng, n, 3.0))

    def test_shared_corners_parallel_and_degenerate(self):
        z, x, y = np.zeros(3), np.array([1.0, 0, 0]), np.array([0.0, 1, 0])
        A = tuple(np.array(v, float) for v in ([z, z, z, x], [x, x, z, x], [y, y, z, x]))
        B = tuple(np.array(v, float) for v in ([z, z + [0, 0, 1], z, [np.nan, 0, 0]], [x, x + [0, 0, 1], z, x],
                                                [y, y + [0, 0, 1], z, y]))
        self.check(A, B)
        e = np.zeros((0, 3))
        self.check((e, e, e), (e, e, e))


class NearPairs(unittest.TestCase):
    """form.collide.near_pairs: the triangle pairs that can be within the cut, with their lower bounds, sorted."""

    @classmethod
    def setUpClass(cls):
        cls.py = staticmethod(python_original("form.collide", "near_pairs"))
        cls.rs = native("fa_form_collide_near_pairs", "near_pairs")

    def setUp(self):
        if self.rs is None:
            self.skipTest("native library not built (scripts/build_native.py)")

    def args(self, rng, na, nb, spread, cut):
        ta, tb, tc = _soup(rng, na, spread, 0.4)
        sa, sb, sc = _soup(rng, nb, spread, 0.4)
        CA, BC = (ta + tb + tc) / 3, (sa + sb + sc) / 3
        rA = np.sqrt(np.max([((v - CA) ** 2).sum(1) for v in (ta, tb, tc)], axis=0))
        Br = np.sqrt(np.max([((v - BC) ** 2).sum(1) for v in (sa, sb, sc)], axis=0))
        lo, hi = np.minimum(np.minimum(sa, sb), sc), np.maximum(np.maximum(sa, sb), sc)
        return CA, ta, tb, tc, rA, BC, Br, lo, hi, cut, cut + rA.max() + Br.max()

    def check(self, args):
        a, b = self.py(*args), self.rs(*args)
        for x, y in zip(a, b):
            self.assertTrue(same_floats(x, y), "pairs differ")
        return a

    def test_dense_and_sparse(self):
        rng = np.random.default_rng(3)
        got = self.check(self.args(rng, 20_000, 30_000, 40.0, 0.5))
        self.assertGreater(len(got[0]), 1000)
        self.assertTrue(np.all(np.diff(got[2]) >= 0))
        self.check(self.args(rng, 500, 800, 400.0, 2.0))         # far apart: few or none

    def test_ties_sort_by_triangle(self):
        rng = np.random.default_rng(4)
        args = list(self.args(rng, 300, 300, 5.0, 1.0))
        for k in (1, 2, 3):                                       # every A triangle the same: one lower bound per B
            args[k] = np.repeat(args[k][:1], 300, axis=0)
        args[0] = (args[1] + args[2] + args[3]) / 3
        args[4] = np.repeat(args[4][:1], 300)
        si, jj, lb = self.check(tuple(args))
        self.assertGreater(len(si), 300)

    def test_empty(self):
        e, r = np.zeros((0, 3)), np.zeros(0)
        rng = np.random.default_rng(1)
        full = self.args(rng, 10, 10, 5.0, 1.0)
        self.check((e, e, e, e, r) + full[5:])
        self.check(full[:5] + (e, r, e, e) + full[9:])


class NearestWithin(unittest.TestCase):
    """form.collide.nearest_within: each point's distance to the nearest of a set, capped at far."""

    @classmethod
    def setUpClass(cls):
        cls.py = staticmethod(python_original("form.collide", "nearest_within"))
        cls.rs = native("fa_form_collide_nearest_within", "nearest_within")

    def setUp(self):
        if self.rs is None:
            self.skipTest("native library not built (scripts/build_native.py)")

    def check(self, P, Q, far):
        a, b = self.py(P, Q, far), self.rs(P, Q, far)
        self.assertTrue(same_floats(a, b), "distances differ")
        return a

    def test_surface_points_near_far_and_ties(self):
        rng = np.random.default_rng(8)
        u = rng.uniform(0, 2 * np.pi, (60_000, 2))
        Q = np.c_[30 * np.cos(u[:, 0]), 30 * np.sin(u[:, 0]), 10 * u[:, 1]]          # a hollow drum's wall
        P = rng.uniform(-45, 45, (50_000, 3))
        d = self.check(P, Q, 20.0)
        self.assertTrue(0 < (d == 20.0).sum() < len(d))
        g = np.array([[x, y, 0.0] for x in range(-5, 6) for y in range(-5, 6)])      # equidistant neighbours
        self.check(g + 0.5, g, 3.0)
        self.check(P, Q, 20.0)                                                       # the cached tree
        self.check(P[:10], Q[::-1].copy(), 20.0)                                     # another set, another tree

    def test_empty(self):
        e = np.zeros((0, 3))
        self.assertEqual(len(self.check(e, np.ones((4, 3)), 5.0)), 0)
        self.assertTrue(np.all(self.check(np.ones((3, 3)), e, 5.0) == 5.0))


class Inside(unittest.TestCase):
    """form.collide.inside: ray parity on a body's closed mesh."""

    @classmethod
    def setUpClass(cls):
        cls.py = staticmethod(python_original("form.collide", "inside"))
        cls.rs = native("fa_form_collide_inside", "inside")

    def setUp(self):
        if self.rs is None:
            self.skipTest("native library not built (scripts/build_native.py)")

    def test_a_box_inside_outside_and_on_it(self):
        from form import collide
        V = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]], float) * 10
        F = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
                      [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])
        body = collide.Body(V, F, 0.05)
        rng = np.random.default_rng(2)
        pts = np.r_[rng.uniform(-5, 15, (3000, 3)), V, [[5, 5, 5], [5, 5, 10], [np.nan, 0, 0]]]
        a, b = self.py(body, pts), self.rs(body, pts)
        self.assertTrue(np.array_equal(a, b))
        self.assertTrue(a[-3])                                         # the centre
        self.assertEqual(len(self.rs(body, np.zeros((0, 3)))), 0)


if __name__ == "__main__":
    unittest.main()
