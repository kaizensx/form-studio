"""A heavy mesh body opens its view promptly: its triangles are read as they are (no mesher), and a view waiting for a
kernel worker goes before the exports and checks queued beside it, with a lane of its own when every worker is busy.
Found by the lattice journey on a Windows runner: a gyroid block's view waited past 155 s (12-04)."""
import threading
import time
import unittest
from unittest import mock

import numpy as np

from form.worker import KernelPool


def _sphere(r=10.0, levels=3):
    """A closed triangle mesh of a sphere, wound outward: an octahedron subdivided `levels` times (8 * 4**levels)."""
    V = [np.array(p, dtype=float) for p in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
    F = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    for _ in range(levels):
        mid, out = {}, []

        def m(a, b):
            k = (min(a, b), max(a, b))
            if k not in mid:
                p = V[a] + V[b]
                V.append(p / np.linalg.norm(p))
                mid[k] = len(V) - 1
            return mid[k]
        for a, b, c in F:
            ab, bc, ca = m(a, b), m(b, c), m(c, a)
            out += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
        F = out
    return np.array(V) * r, np.array(F)


class MeshBodyTriangles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from form.recipes import meshsolid
        V, F = _sphere()
        cls.body = meshsolid.solid_from_mesh(V, F)

    def _both(self, shape):
        from form import kernel
        faces = list(shape.faces())
        facets = {}
        fast = kernel._mesh_faces(shape, faces, 0.05, facets)
        with mock.patch.object(kernel, "_facet_triangles", lambda faces: None):
            ref = kernel._mesh_faces(shape, faces, 0.05)
        return faces, fast, ref, facets

    def test_a_mesh_body_is_its_own_triangles(self):
        from form import kernel
        faces, fast, ref, facets = self._both(self.body)
        self.assertEqual(len(faces), 512)
        self.assertEqual([x[0] for x in fast], [x[0] for x in ref])
        for (i, P, T, area, UV), (_, P2, T2, area2, _uv) in zip(fast, ref):
            self.assertEqual(T.tolist(), [[0, 1, 2]])
            self.assertAlmostEqual(area, area2, places=6)
            n = np.cross(P[T[0, 1]] - P[T[0, 0]], P[T[0, 2]] - P[T[0, 0]])
            n2 = np.cross(P2[T2[0, 1]] - P2[T2[0, 0]], P2[T2[0, 2]] - P2[T2[0, 0]])
            self.assertGreater(float(n @ n2), 0, f"face {i} wound against the mesher's triangle")
            self.assertGreater(float(n @ P.mean(axis=0)), 0, f"face {i} wound inward")
        # the facets the view draws its creases from, read with the triangles: the same as _facet_normals
        want = kernel._facet_normals(self.body)
        self.assertEqual(set(facets), set(want))
        for k, nv in want.items():
            self.assertTrue(np.allclose(facets[k], nv, atol=1e-9))

    def test_a_mesh_body_fused_with_cad_faces_meshes_only_those(self):
        from build123d import Compound, Cylinder, Pos
        shape = Compound([self.body, Pos(40, 0, 0) * Cylinder(5, 10)])
        faces, fast, ref, facets = self._both(shape)
        self.assertEqual([x[0] for x in fast], [x[0] for x in ref])        # every face, in order
        self.assertEqual(facets, {})                       # not every face a facet: _facet_normals reads them
        self.assertAlmostEqual(sum(x[3] for x in fast), sum(x[3] for x in ref), places=3)
        cyl = [x for x in fast if len(x[2]) > 1]
        self.assertTrue(cyl, "the cylinder's faces are meshed")

    def test_a_cad_solid_is_meshed_as_before(self):
        from build123d import Box, Compound, Cylinder, Pos
        from form import kernel
        self.assertIsNone(kernel._facet_triangles(list((Box(20, 20, 20) - Cylinder(4, 30)).faces())))
        blocks = Compound([Pos(2 * k, 0, 0) * Box(1, 1, 1) for k in range(40)])     # 240 faces, none a triangle
        self.assertGreaterEqual(len(blocks.faces()), 200)
        self.assertIsNone(kernel._facet_triangles(list(blocks.faces())))


class _Fake:
    restarts, last_failure = 0, None
    log: list = []

    def __init__(self, n, hold=None):
        self.n, self.hold = n, hold

    def alive(self):
        return True

    def call(self, op, timeout=60, on_progress=None, **kw):
        _Fake.log.append((op, self.n, time.monotonic()))
        ev = (self.hold or {}).get(op)
        if ev is not None:
            ev.wait(5)
        else:
            time.sleep(0.05)
        return {"worker": self.n, "op": op}


class ViewFirst(unittest.TestCase):
    def pool(self, size, hold=None):
        pool = KernelPool(size=size)
        pool._workers = [_Fake(i, hold) for i in range(size)]
        pool._keys = [[] for _ in range(size)]
        real_add = pool._add

        def add():
            i = real_add()
            pool._workers[i] = _Fake(i, hold)
            return i
        pool._add = add
        _Fake.log = []
        return pool

    def test_a_view_takes_the_interactive_lane_when_every_worker_reads(self):
        export = threading.Event()
        pool = self.pool(2, {"export": export})
        ts = [threading.Thread(target=pool.call, args=("export",), kwargs={"key": k}) for k in ("a", "b")]
        for t in ts:
            t.start()
        time.sleep(0.1)
        t0 = time.monotonic()
        got = pool.call("view", key="c")
        self.assertLess(time.monotonic() - t0, 1.0, "the view waited behind the exports")
        self.assertEqual(got["worker"], 2)                 # the lane, beyond the pool's two
        # background work never takes the lane, even when it is idle
        bg = threading.Thread(target=pool.call, args=("analyse",), kwargs={"key": "d"})
        bg.start()
        time.sleep(0.2)
        self.assertNotIn("analyse", [op for op, _n, _t in _Fake.log])
        export.set()
        bg.join(5)
        for t in ts:
            t.join(5)
        # once, on a pool worker that freed (both exports end together: which one frees first is the scheduler's)
        self.assertIn([n for op, n, _t in _Fake.log if op == "analyse"], ([0], [1]))
        self.assertTrue(all(n < 2 for op, n, _t in _Fake.log if op != "view"))
        self.assertEqual(pool._want, 0)

    def test_a_waiting_view_goes_before_the_work_queued_before_it(self):
        gate, lane = threading.Event(), threading.Event()
        pool = self.pool(1, {"export": gate, "view": lane})
        calls = [threading.Thread(target=pool.call, args=(op,), kwargs={"key": k}) for op, k in
                 (("export", "a"), ("view", "v1"), ("analyse", "b"), ("view", "v2"))]
        for t in calls:                                    # the export on worker 0, the first view on the lane, then
            t.start()                                      # an analysis queued, then a second view queued after it
            time.sleep(0.08)
        self.assertEqual(pool._want, 1)
        gate.set()                                         # worker 0 frees: the view waiting goes first
        time.sleep(0.2)
        ran = [(op, n) for op, n, _t in _Fake.log]
        self.assertEqual(ran, [("export", 0), ("view", 1), ("view", 0)], ran)
        lane.set()
        for t in calls:
            t.join(5)
        self.assertEqual([op for op, _n, _t in _Fake.log][-1], "analyse")
        self.assertEqual(pool._want, 0)
        self.assertEqual(pool._running, {})

    def test_a_view_still_waits_for_its_model_being_built(self):
        build = threading.Event()
        pool = self.pool(2, {"summary": build})
        t = threading.Thread(target=pool.call, args=("summary",), kwargs={"key": "k"})
        t.start()
        time.sleep(0.05)
        out = []
        v = threading.Thread(target=lambda: out.append(pool.call("view", key="k")))
        v.start()
        time.sleep(0.15)
        self.assertEqual(out, [])                          # not built a second time beside it
        build.set()
        t.join(5)
        v.join(5)
        self.assertEqual(out[0]["worker"], 0)


if __name__ == "__main__":
    unittest.main()
