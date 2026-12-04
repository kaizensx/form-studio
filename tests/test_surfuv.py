"""Normals and curvature from (u, v) instead of a projection per point (form/surfuv.py), on an organic solid whose
one B-spline face has 1,400 × 42 poles: there a projection costs tens of milliseconds a point, and the zebra and
curvature maps of an organic mouse shell ran past their 600 s limit three times in a real session.

Each speed check is relative to the old way measured here, in this process, on the same face (robust on any CI
machine), with a generous absolute ceiling; each result is checked against the old way's answer at random samples.
Real kernel, in this process."""
import math
import sys
import time
import unittest
from pathlib import Path

import numpy as np
from build123d import Box, Edge, Solid, Sphere, Vector, Wire

sys.path.insert(0, str(Path(__file__).resolve().parent))

from form import analysis as an, kernel, progress, surfuv  # noqa: E402
from test_analysis import arr, put  # noqa: E402


def blob(sections: int = 40, points: int = 36) -> Solid:
    """A lofted organic body: one B-spline skin (about 1,400 × 42 poles) and two caps."""
    secs = []
    for i in range(sections):
        z = 40.0 * i / (sections - 1)
        pts = []
        for j in range(points):
            a = 2 * math.pi * j / points
            r = 12 + 3 * math.sin(3 * a + 0.4 * i) + 2 * math.sin(math.pi * z / 40) + 0.8 * math.cos(5 * a - 0.3 * i)
            pts.append(Vector(r * math.cos(a), 0.8 * r * math.sin(a), z))
        secs.append(Wire([Edge.make_spline(pts, periodic=True)]))
    return Solid.make_loft(secs, ruled=False)


def old_normal(face, p):
    n = face.normal_at(Vector(*p))
    return np.array([n.X, n.Y, n.Z])


class Pieces(unittest.TestCase):
    def test_refine_carries_attributes_to_the_midpoints(self):
        P = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0]], float)
        T = np.array([[0, 1, 2]])
        UV = np.array([[0, 0], [1, 0], [0, 1]], float)
        P2, T2, par, UV2 = an.refine(P, T, 2.0, attrs=UV)
        self.assertGreater(len(P2), 3)
        np.testing.assert_allclose(UV2, P2[:, :2] / 10, atol=1e-12)     # a plane: (u, v) is linear in the point
        P3, T3, par3 = an.refine(P, T, 2.0)                               # without attrs: three values, as before
        np.testing.assert_array_equal(P3, P2)

    def test_kernel_tessellation_keeps_the_nodes_parameters(self):
        s = Sphere(10)
        faces = list(s.faces())
        tess = kernel._mesh_faces(s, faces, 0.05)
        i, P, T, _area, UV = tess[0]
        self.assertEqual(UV.shape, (len(P), 2))
        face = faces[i]
        # the parameters put the surface point on the node (within the mesher's own tolerance)
        from OCP.BRep import BRep_Tool
        from OCP.gp import gp_Pnt
        g = BRep_Tool.Surface_s(face.wrapped)
        q = gp_Pnt()
        for k in range(0, len(P), max(1, len(P) // 50)):
            g.D0(float(UV[k, 0]), float(UV[k, 1]), q)
            self.assertLess(np.linalg.norm(np.array([q.X(), q.Y(), q.Z()]) - P[k]), 1e-6)

    def test_polish_lands_on_the_projection(self):
        face = next(f for f in blob(12, 16).faces() if f.geom_type.name == "BSPLINE")
        P, _T = kernel._tessellate(face, 0.2)
        uv0 = surfuv.face_uv(face, P)
        rng = np.random.default_rng(3)
        inner = np.flatnonzero(((uv0 > 0.02) & (uv0 < 0.98)).all(axis=1))           # away from the face's edges
        pts = P[rng.choice(inner, 30, replace=False)] + rng.normal(0, 0.01, (30, 3))   # off the surface a little
        near = uv0[np.argmin(np.linalg.norm(P[None] - pts[:, None], axis=2), axis=1)]     # start: the nearest node
        uv = surfuv.polish_uv(face, near, pts)
        new = surfuv.normals_uv(face, uv)
        for p, n in zip(pts, new):
            self.assertGreater(float(old_normal(face, p) @ n), 1 - 1e-9)


class OrganicMaps(unittest.TestCase):
    """The maps of an organic part: as fast as a few numpy passes, and the old answer."""

    @classmethod
    def setUpClass(cls):
        cls.shape = blob()
        cls.model = put("su-blob", cls.shape)
        cls.skin_i = next(i for i, x in enumerate(cls.model["faces"]) if x["face"].geom_type.name == "BSPLINE")
        cls.skin = cls.model["faces"][cls.skin_i]["face"]
        # the old way's cost here: one projection per point, on this machine, now
        c = cls.skin.center()
        t = time.perf_counter()
        for k in range(12):
            cls.skin.normal_at(Vector(c.X, c.Y, c.Z + 0.5 * k))
        cls.per_point = (time.perf_counter() - t) / 12

    def test_zebra_and_curvature_are_fast_on_a_sculpted_face(self):
        t = time.perf_counter()
        an.op_analysis("su-blob", "x", {}, map="zebra")
        an.op_analysis("su-blob", "x", {}, map="curvature")
        took = time.perf_counter() - t
        f = an._fields[("su-blob", an.TOL)]
        curved = int((f["face_of"] == self.skin_i).sum())
        old = 2 * curved * self.per_point            # a projection per curved sample for the normals, one for curvature
        self.assertGreater(curved, 2000)
        self.assertLess(took, 60.0)
        self.assertLess(took, 0.1 * old, f"{took:.1f} s against {old:.0f} s the old way ({self.per_point * 1e3:.1f} ms a point)")

    def test_normals_and_curvature_match_the_projection(self):
        r = an.op_analysis("su-blob", "x", {}, map="curvature")
        f = an._fields[("su-blob", an.TOL)]
        N = arr(r["normals"], np.float32, 3)
        k_max = arr(r["variant_arrays"]["max"]["values"], np.float32, 1)[:, 0]
        idx = np.flatnonzero(f["face_of"] == self.skin_i)
        pick = np.random.default_rng(7).choice(idx, 25, replace=False)
        from OCP.BRep import BRep_Tool
        from OCP.GeomLProp import GeomLProp_SLProps
        from OCP.ShapeAnalysis import ShapeAnalysis_Surface
        from OCP.gp import gp_Pnt
        surf = BRep_Tool.Surface_s(self.skin.wrapped)
        sas, props = ShapeAnalysis_Surface(surf), GeomLProp_SLProps(surf, 2, 1e-7)
        for j in pick:
            n_old = old_normal(self.skin, f["S"][j])
            self.assertGreater(float(n_old @ N[j]), 1 - 1e-6)            # float32 in the payload
            uv = sas.ValueOfUV(gp_Pnt(*map(float, f["S"][j])), 1e-7)
            props.SetParameters(uv.X(), uv.Y())
            self.assertTrue(props.IsCurvatureDefined())                  # computes them: without it they are stale
            a, b = props.MaxCurvature(), props.MinCurvature()
            big = a if abs(a) >= abs(b) else b
            self.assertAlmostEqual(abs(float(k_max[j])), abs(big), delta=1e-4 * max(1.0, abs(big)))

    def test_wall_rays_take_the_hits_normal_without_a_projection(self):
        # a ray through the blob meets the skin; the opposing test reads the normal at the hit's own (u, v)
        inter = an.intersector(self.shape)
        f = an._fields.get(("su-blob", an.TOL)) or an._field(("su-blob", an.TOL), self.model)
        hits = 0
        for j in np.flatnonzero(f["face_of"] == self.skin_i)[::97][:40]:
            hit = an.wall_hit(inter, f["S"][j], f["N"][j], want_uv=True)    # across the body to the far side
            if hit is None:
                continue
            hits += 1
            w, q, hf, (u, v) = hit
            from build123d import Face
            n_uv = np.array(surfuv.normal_uv(Face(hf), u, v))
            self.assertGreater(float(old_normal(Face(hf), q) @ n_uv), 1 - 1e-9)
            self.assertGreater(w, 1.0)
        self.assertGreater(hits, 10)


class Progress(unittest.TestCase):
    def test_a_map_reports_where_it_is(self):
        put("su-box", Box(20, 10, 5))
        seen = []
        old, every = kernel.PROGRESS, kernel.REPORT_EVERY_S
        kernel.PROGRESS, kernel.REPORT_EVERY_S = seen.append, 0.0
        try:
            an.op_analysis("su-box", "x", {}, map="thickness")
        finally:
            kernel.PROGRESS, kernel.REPORT_EVERY_S = old, every
        texts = [e["text"] for e in seen if e.get("kind") == "op_progress"]
        self.assertTrue(any(t.startswith("Casting wall rays") for t in texts), texts)
        self.assertTrue(all(0.0 <= e.get("fraction", 0.0) <= 1.0 for e in seen))

    def test_the_waiting_line_says_the_ops_words(self):
        tok = progress.kernel("analysis", "p1", 300.0)
        try:
            progress.feature({"kind": "op_progress", "text": "Casting wall rays: 512 of 9,000", "fraction": 0.057})
            w = progress.now()["waiting"]
            self.assertEqual(w["text"], "Casting wall rays: 512 of 9,000")
            self.assertAlmostEqual(w["fraction"], 0.057)
        finally:
            progress.kernel_done(tok)


if __name__ == "__main__":
    unittest.main()
