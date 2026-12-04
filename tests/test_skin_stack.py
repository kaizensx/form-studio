"""The section stack of a tapered or sculpted body (form/remodel/stack.py) and the craft helpers that turn it into a
loft (form/craft/stackloft.py).

Each body is made in build123d, tessellated like an STL (with a little noise on the vertices), read back by
skin_stack, rebuilt the way the guidance says (rows, rim, cap, loft_wires, top_cutter) and compared with the mesh
by compare_to_reference's own area-weighted comparison. The class: a sculpted cap with a tilted cylindrical dish
meeting the side at an edge, a knob with a spherical dish cut into a flat end, a drafted housing with a sloped
planar top and a bottle with a shoulder running into a straight neck.
"""
import math
import unittest

import numpy as np


def _mesh(shape, sigma=0.0, seed=0):
    import manifold3d as mf
    v, t = shape.tessellate(0.01, 0.15)
    m = mf.Mesh(vert_properties=np.array([[p.X, p.Y, p.Z] for p in v], np.float32), tri_verts=np.array(t, np.uint32))
    m.merge()
    o = mf.Manifold(m).to_mesh()
    V = np.asarray(o.vert_properties)[:, :3].astype(float)
    F = np.asarray(o.tri_verts).astype(np.int64)
    if sigma:
        V = V + np.random.default_rng(seed).normal(0, sigma, V.shape)
    return V, F


def sculpted_cap(tilt=7.0, R=30.0):
    from build123d import GeomType, Plane, Pos, RectangleRounded, Solid, loft
    secs = [Pos(0, 0, z) * RectangleRounded(w, d, r) for w, d, r, z in
            [(18, 18, 1.8, 0), (17.6, 17.4, 2.0, 2.5), (16.4, 16.0, 2.3, 5.5), (15.2, 14.6, 2.6, 8.5), (14.6, 13.8, 2.8, 11)]]
    body = loft(secs)
    t = math.radians(tilt)
    top = Plane(origin=(0, 0, 9.0), x_dir=(1, 0, 0), z_dir=(0, -math.sin(t), math.cos(t)))
    cyl = Solid.make_cylinder(R, 60, Plane(origin=top.from_local_coords((0, -30, R)), x_dir=(1, 0, 0), z_dir=top.y_dir))
    out = body - cyl
    assert any(f.geom_type == GeomType.CYLINDER for f in out.faces())
    return out


def dished_knob():
    from build123d import Circle, Pos, Sphere, loft
    k = loft([Circle(15), Pos(0, 0, 8) * Circle(13.8), Pos(0, 0, 16) * Circle(12.5)])
    return k - Pos(0, 0, 16 - 1.6 + 40) * Sphere(40)


def sloped_housing():
    from build123d import Box, Plane, Pos, RectangleRounded, loft
    h = loft([RectangleRounded(60, 40, 6), Pos(0, 0, 30) * RectangleRounded(57, 37, 5)])
    a = math.radians(10)
    return h - Plane(origin=(0, 0, 22), x_dir=(1, 0, 0), z_dir=(0, -math.sin(a), math.cos(a))) * Pos(0, 0, 20) * Box(120, 120, 40)


def bottle():
    from build123d import Axis, Plane, Polyline, Spline, make_face, revolve
    prof = (Polyline((0, 0), (25, 0), (25, 40)) + Spline((25, 40), (21, 50), (14, 56), (13, 60), tangents=((0, 1), (0, 1)))
            + Polyline((13, 60), (13, 68), (0, 68), (0, 0)))
    return revolve(make_face(Plane.XZ * prof), Axis.Z)


def rebuild(st):
    """The skin from a section stack, as the guidance tells an agent to build it."""
    from form import craft
    rows, top, rim, cap = st["rows"], st.get("top"), st.get("rim") or {}, st.get("cap")
    edge = rim.get("edge") or "flat end"
    wires = [craft.section_wire(r) for r in rows]
    if edge == "crease":
        wires += [craft.section_wire(rim, on=top), craft.section_wire(cap)]
    elif edge == "round":
        wires += [craft.section_wire(cap)]
    body = craft.loft_wires(wires, breaks=st.get("breaks"))
    if edge in ("crease", "round", "land"):
        before = body
        body = craft.cut(body, craft.top_cutter(top, 80))
        if edge == "round":
            body = craft.safe_fillet(body, craft.made_by(body, before, "edges"), rim["round_mm"])
    return body


def deviation(V, F, shape):
    from form.remodel.compare import compare
    v, t = shape.tessellate(0.005, 0.1)
    P = np.array([[p.X, p.Y, p.Z] for p in v])
    T = np.array(t, dtype=np.int64)
    return compare(V, F, P, T, tol=0.1)


class Fit(unittest.TestCase):
    def test_rounded_rectangle_least_squares(self):
        from form.remodel import stack
        t = np.linspace(0, 2 * math.pi, 400, endpoint=False)
        # a 20 x 12 rounded rectangle (r 3), its long sides bowed out by 0.1 mm in the middle
        pts = []
        for a in t:
            d = np.array([math.cos(a), math.sin(a)])
            lo, hi = 0.0, 30.0
            for _ in range(60):
                m = (lo + hi) / 2
                lo, hi = (m, hi) if stack.rr_sdf((d * m)[None], -10, 10, -6, 6, 3)[0] < 0 else (lo, m)
            p = d * lo
            if abs(p[0]) < 7:
                p[1] += math.copysign(0.1 * (1 - (p[0] / 7) ** 2), p[1])
            pts.append(p)
        f = stack.rr_fit(np.array(pts))
        self.assertAlmostEqual(f["u1"] - f["u0"], 20.0, delta=0.05)
        self.assertAlmostEqual(f["r"], 3.0, delta=0.3)
        self.assertLess(f["max_mm"], 0.08)              # the bulge's 0.1 mm is shared, not put on one side

    def test_corners_of_their_own(self):
        from form.remodel import stack
        rc = [2.4, 2.4, 1.2, 1.2]                       # rounder at the back (+v) than at the front
        t = np.linspace(0, 2 * math.pi, 600, endpoint=False)
        pts = []
        for a in t:
            d = np.array([math.cos(a), math.sin(a)])
            lo, hi = 0.0, 30.0
            for _ in range(60):
                m = (lo + hi) / 2
                lo, hi = (m, hi) if stack.rr_sdf((d * m)[None], -8, 8, -7, 7, rc)[0] < 0 else (lo, m)
            pts.append(d * lo)
        f = stack.rr_fit(np.array(pts))
        self.assertIn("r_corners", f)
        for got, want in zip(f["r_corners"], rc):
            self.assertAlmostEqual(got, want, delta=0.05)
        self.assertLess(f["max_mm"], 0.01)
        from form import craft
        w = craft.section_wire({"origin": [0, 0, 0], "x_dir": [1, 0, 0], "z_dir": [0, 0, 1], "u0": -8, "u1": 8,
                                "v0": -7, "v1": 7, "r": 1.8, "r_corners": rc})
        P = np.array([[p.X, p.Y] for p in (w.position_at(x) for x in np.linspace(0, 1, 400))])
        self.assertLess(np.abs(stack.rr_sdf(P, -8, 8, -7, 7, rc)).max(), 0.01)

    def test_circle_is_r_half_width(self):
        from form.remodel import stack
        t = np.linspace(0, 2 * math.pi, 300, endpoint=False)
        f = stack.rr_fit(np.c_[5 * np.cos(t), 5 * np.sin(t)])
        self.assertAlmostEqual(f["r"], 5.0, delta=0.05)
        self.assertLess(f["max_mm"], 0.01)


class Wires(unittest.TestCase):
    def test_every_wire_is_four_quarters_in_order(self):
        from form import craft
        row = {"origin": [0, 0, 5], "x_dir": [1, 0, 0], "z_dir": [0, 0, 1], "u0": -5, "u1": 5, "v0": -5, "v1": 5, "r": 5}
        w = craft.section_wire(row)                      # a circle: no side shrinks to nothing
        self.assertEqual(len(w.edges()), 4)
        self.assertAlmostEqual(w.edges()[0].start_point().X, 5.0, delta=1e-6)
        pts = [w.position_at(t) for t in np.linspace(0, 1, 97)]
        self.assertLess(max(abs(math.hypot(p.X, p.Y) - 5) for p in pts), 2e-3)
        sq = craft.section_wire({**row, "u0": -8, "u1": 8, "v0": -4, "v1": 4, "r": 1.5})
        from form.remodel.stack import rr_sdf
        P = np.array([[p.X, p.Y] for p in (sq.position_at(t) for t in np.linspace(0, 1, 400))])
        self.assertLess(np.abs(rr_sdf(P, -8, 8, -4, 4, 1.5)).max(), 0.01)
        top = {"kind": "cylinder", "h0": 0.0, "radius": 20.0, "concave": True, "axis": "v", "center_uv": [0, 0],
               "frame": {"origin": [0, 0, 10], "x_dir": [1, 0, 0], "z_dir": [0, 0, 1]}}
        rim = {"u0": -4, "u1": 4, "v0": -4, "v1": 4, "r": 1, "lift_mm": 0.05}
        wr = craft.section_wire(rim, on=top)
        self.assertEqual(len(wr.edges()), 4)
        z_side = wr.edges()[0].start_point().Z           # on the dish at u = 4: 20 - sqrt(400 - 16) above 10
        self.assertAlmostEqual(z_side, 10 + 20 - math.sqrt(384) + 0.05, delta=0.01)

    def test_wires_of_another_edge_count_still_loft(self):
        from build123d import Pos, RectangleRounded
        from form import craft
        other = (Pos(0, 0, 0) * RectangleRounded(12, 10, 2)).wire()      # lines and arcs: eight edges
        rows = [{"origin": [0, 0, z], "x_dir": [1, 0, 0], "z_dir": [0, 0, 1], "u0": -5, "u1": 5, "v0": -4, "v1": 4,
                 "r": 2} for z in (4, 8)]
        body = craft.loft_wires([other] + [craft.section_wire(r) for r in rows])
        self.assertTrue(body.is_valid)
        self.assertAlmostEqual(body.bounding_box().max.Z, 8.0, delta=1e-6)

    def test_cutter_leaves_the_dish(self):
        from build123d import Box, Pos
        from form import craft
        top = {"kind": "sphere", "h0": 0.0, "radius": 40.0, "concave": True, "center_uv": [0, 0],
               "frame": {"origin": [0, 0, 10], "x_dir": [1, 0, 0], "z_dir": [0, 0, 1]}}
        body = craft.cut(Pos(0, 0, 6.5) * Box(20, 20, 13), craft.top_cutter(top, 40))
        self.assertAlmostEqual(body.bounding_box().max.Z, 10 + 40 - math.sqrt(1600 - 200), delta=0.02)


class Stack(unittest.TestCase):
    def check(self, shape, sigma, edge, max_mm, mean_mm, **top):
        from form.remodel import stack
        V, F = _mesh(shape, sigma)
        st = stack.skin_stack(V, F, 2)
        got = (st.get("rim") or {}).get("edge") or st["top"]["kind"]
        self.assertEqual(got, edge)
        for k, (want, tol) in top.items():
            self.assertAlmostEqual(st["top"][k] if k != "tilt_deg" else st["tilt_deg"], want, delta=tol, msg=k)
        body = rebuild(st)
        self.assertTrue(body.is_valid)
        c = deviation(V, F, body)
        self.assertLess(c["hausdorff_mm"], max_mm, c)
        self.assertLess(c["mean_mm"], mean_mm, c)
        return st, c

    def test_tilted_cylindrical_dish_with_an_edge(self):
        st, _ = self.check(sculpted_cap(), 0.005, "crease", 0.2, 0.03, radius=(30.0, 1.0), tilt_deg=(7.0, 0.5))
        self.assertEqual(st["top"]["kind"], "cylinder")
        self.assertTrue(st["top"]["concave"])
        self.assertEqual(st["top"]["axis"], "v")

    def test_spherical_dish_cut_into_a_flat_end(self):
        st, _ = self.check(dished_knob(), 0.005, "land", 0.15, 0.03, radius=(40.0, 2.0))
        self.assertEqual(st["top"]["kind"], "sphere")

    def test_sloped_planar_top(self):
        st, _ = self.check(sloped_housing(), 0.005, "crease", 0.2, 0.03, tilt_deg=(10.0, 0.5))
        self.assertEqual(st["top"]["kind"], "plane")

    def test_shoulder_into_a_straight_neck(self):
        st, _ = self.check(bottle(), 0.0, "flat end", 0.2, 0.03)
        self.assertTrue(st["breaks"])                   # the curved shoulder is lofted apart from the straight neck


if __name__ == "__main__":
    unittest.main()
