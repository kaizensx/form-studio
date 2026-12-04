"""Loft sections measured on a mesh: rows of analyze_reference's section_stack turned into geometry.

    from form import craft
    wires = [craft.section_wire(r) for r in ROWS]            # each row: origin, x_dir, z_dir, u0, u1, v0, v1, r
    wires += [craft.section_wire(RIM, on=TOP), craft.section_wire(CAP)]   # a crease rim on the top surface, a cap
    skin = craft.loft_wires(wires)                           # smooth loft (ruled as the noted fallback)
    skin = craft.cut(skin, craft.top_cutter(TOP))            # the dish, dome or sloped top

A row is a rounded rectangle from u0 to u1 and v0 to v1 (corner radius r, or r_corners: one per corner at (+u, +v),
(-u, +v), (-u, -v), (+u, -v); r equal to half the width is a circle) in
the plane through origin with normal z_dir and in-plane x_dir (both world vectors). Every wire is four B-spline edges in the same order (a quarter each, from the middle of the +u side round
counter-clockwise about z_dir), so any list of them lofts without twisting, and a circle is as good a section as
a rounded square (no side shrinks to nothing). With on=top (the section_stack's top: a plane, cylinder or sphere in its own frame) the rectangle is
wrapped onto that surface, lift_mm above it: the rim where a side meets a dished top (lifted a little so the top
cut crosses the skin just under the wire instead of along it, which OCCT's boolean does not survive).
"""
from __future__ import annotations

import math

import numpy as np
from build123d import Edge, Plane, Solid, Vector, Wire

from ._common import attempt, need, num


def _vec(x, name):
    need(isinstance(x, (list, tuple)) and len(x) == 3, f"{name} must be three numbers [x, y, z] (got {x!r})",
         "Copy origin, x_dir and z_dir from the section_stack row.", [name])
    return np.array([num(v, name) for v in x])


def _frame(row: dict):
    src = row if "origin" in row else row.get("frame") or {}
    o = _vec(src.get("origin"), "origin")
    z = _vec(src.get("z_dir"), "z_dir")
    z = z / np.linalg.norm(z)
    x = _vec(src.get("x_dir", [1.0, 0.0, 0.0]), "x_dir")
    x = x - z * float(x @ z)
    need(np.linalg.norm(x) > 1e-6, "x_dir lies along z_dir", "Give an x_dir in the section's plane.", ["x_dir"])
    x = x / np.linalg.norm(x)
    return o, x, np.cross(z, x), z


def _q(x, k):
    kx = np.clip(k * x, -0.999999, 0.999999)
    return k * x * x / (1 + np.sqrt(1 - kx * kx))


def surface_height(top: dict, u, v):
    """Height of the top surface (section_stack top: plane, cylinder or sphere) above its frame's origin at (u, v)."""
    u, v = np.asarray(u, float), np.asarray(v, float)
    kind = top.get("kind")
    h0 = num(top.get("h0", 0.0), "h0")
    if kind in ("plane", "flat end"):
        return h0 + 0 * u
    need(kind in ("cylinder", "sphere"), f"unknown top kind {kind!r}", "Use the top from section_stack.", ["top"])
    k = (1.0 if top.get("concave", True) else -1.0) / num(top["radius"], "radius", positive=True)
    cu, cv = top.get("center_uv", [0.0, 0.0])
    if kind == "sphere":
        return h0 + _q(np.hypot(u - cu, v - cv), k)
    return h0 + _q(u - cu if top.get("axis", "v") == "v" else v - cv, k)


def section_wire(row: dict, on: dict | None = None, lift: float | None = None) -> Wire:
    """A loft section (Wire) from a section_stack row, the rim (with on=top) or the cap. lift: how far above the
    top surface the wrapped wire lies (default the row's lift_mm, else 0)."""
    need(isinstance(row, dict), "a row must be a dict from section_stack", "Pass rows as they are listed.", ["row"])
    u0, u1, v0, v1 = (num(row[k], k) for k in ("u0", "u1", "v0", "v1"))
    need(u1 > u0 and v1 > v0, f"the row is empty (u0 {u0:g}, u1 {u1:g}, v0 {v0:g}, v1 {v1:g})",
         "Each row needs u1 > u0 and v1 > v0.", ["row"])
    hu, hv = (u1 - u0) / 2, (v1 - v0) / 2
    rc = row.get("r_corners")
    if rc is not None:
        need(isinstance(rc, (list, tuple)) and len(rc) == 4, "r_corners must be four radii",
             "Give the radii at (+u, +v), (-u, +v), (-u, -v), (+u, -v), or leave r_corners out.", ["r_corners"])
        radii = [min(num(x, "r_corners", lo=0.0), min(hu, hv)) for x in rc]
    else:
        radii = [min(num(row.get("r", 0.0), "r", lo=0.0), min(hu, hv))] * 4
    if on is not None:
        o, x, y, z = _frame(on)
        up = num(row.get("lift_mm", 0.0) if lift is None else lift, "lift")

        def P(u, v):
            return o + x * u + y * v + z * (float(surface_height(on, u, v)) + up)
    else:
        o, x, y, z = _frame(row)

        def P(u, v):
            return o + x * u + y * v
    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
    edges = []
    for q in range(4):                                  # quarter q: from the middle of one side to the next
        sx, sy = (1, 1) if q == 0 else (-1, 1) if q == 1 else (-1, -1) if q == 2 else (1, -1)
        r = radii[q]
        ex, ey = hu - r, hv - r                         # the corner's centre, from the middle
        if q % 2 == 0:                                  # +u side up, corner, then along the v side
            seg1 = [(sx * hu, sy * t) for t in np.linspace(0, ey, 6)] if ey > 1e-9 else []
            arc = [(sx * (ex + r * math.cos(a)), sy * (ey + r * math.sin(a))) for a in np.linspace(0, math.pi / 2, 13)]
            seg2 = [(sx * t, sy * hv) for t in np.linspace(ex, 0, 6)] if ex > 1e-9 else []
        else:                                           # the v side, corner, then down the -u side
            seg1 = [(sx * t, sy * hv) for t in np.linspace(0, ex, 6)] if ex > 1e-9 else []
            arc = [(sx * (ex + r * math.sin(a)), sy * (ey + r * math.cos(a))) for a in np.linspace(0, math.pi / 2, 13)]
            seg2 = [(sx * hu, sy * t) for t in np.linspace(ey, 0, 6)] if ey > 1e-9 else []
        uv = []
        for p_ in seg1 + arc + seg2:
            if not uv or math.dist(uv[-1], p_) > 1e-7:
                uv.append(p_)
        pts = [Vector(*P(cu + a_, cv + b_)) for a_, b_ in uv]
        edges.append(Edge.make_spline(pts))
    return Wire(edges)


def _thru(ws, max_degree: int, solid: bool = True):
    from OCP.Approx import Approx_ParametrizationType
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    b = BRepOffsetAPI_ThruSections(solid, False, 1e-6)
    b.SetParType(Approx_ParametrizationType.Approx_ChordLength)
    b.SetMaxDegree(max_degree)
    b.SetSmoothing(False)
    for w in ws:
        b.AddWire(w.wrapped)
    # wires made elsewhere (lines and arcs, another edge count) are matched up by OCCT; skipping that check on
    # wires that do not match crashes the kernel
    b.CheckCompatibility(len({len(w.edges()) for w in ws}) > 1)
    b.Build()
    if not solid:
        return b.Shape()
    sol = Solid(b.Shape())
    if not (sol.is_valid and sol.volume > 0):
        raise ValueError("the cubic loft is not a valid solid")
    return sol


def _stretches(ws, cuts, max_degree: int):
    """One solid from lofts of the stretches between cuts: their side faces and the two end faces sewn together (a
    boolean union of lofts that share a section leaves faces OCCT cannot mesh)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
    from OCP.ShapeFix import ShapeFix_Solid
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from build123d import Face
    sew = BRepBuilderAPI_Sewing(1e-5)
    bounds = [0] + cuts + [len(ws) - 1]
    for a, b in zip(bounds, bounds[1:]):
        sew.Add(_thru(ws[a:b + 1], max_degree, solid=False))
    sew.Add(Face(ws[0]).wrapped)
    sew.Add(Face(ws[-1]).wrapped)
    sew.Perform()
    ex = TopExp_Explorer(sew.SewedShape(), TopAbs_SHELL)
    if not ex.More():
        raise ValueError("the stretches did not sew into a shell")
    mk = BRepBuilderAPI_MakeSolid(TopoDS.Shell(ex.Current()))
    fix = ShapeFix_Solid(mk.Solid())
    fix.Perform()
    sol = Solid(fix.Solid())
    if not (sol.is_valid and sol.volume > 0):
        raise ValueError("the stretches did not close into a valid solid")
    return sol


def loft_wires(wires, ruled: bool = False, max_degree: int = 3, breaks=None):
    """A solid lofted through section wires in order (planar first and last; the ones between may be wrapped onto
    a surface). Smooth across the sections with cubic pieces (max_degree 3): OCCT's default loft fits one
    high-degree surface through every section, which overshoots between rows (up to a millimetre on a dozen
    rows); cubic stays within the rows' own error. breaks: indices of wires where the loft is cut into stretches
    lofted on their own and sewn into one solid (section_stack's breaks: where a curved stretch runs into a straight
    one, and where the rim and cap begin).
    Fallbacks: the default loft, then a ruled loft, noted."""
    ws = list(wires)
    need(len(ws) >= 2, f"loft_wires needs at least 2 wires (got {len(ws)})", "Add sections.", ["wires"])
    cuts = sorted({int(num(b, "breaks", lo=1, hi=len(ws) - 2, integer=True)) for b in (breaks or [])})
    max_degree = int(num(max_degree, "max_degree", lo=1, hi=25, integer=True))
    if cuts and not ruled:
        return attempt("loft_wires", [("cubic loft in stretches", lambda: _stretches(ws, cuts, max_degree)),
                                      ("cubic loft", lambda: _thru(ws, max_degree)),
                                      ("ruled loft", lambda: Solid.make_loft(ws, ruled=True))],
                       "Keep the wires in order along the body; a wire that crosses the next one cannot be lofted "
                       "(drop a row near the crossing).", ["wires"])
    tries = [] if ruled else [("cubic loft", lambda: _thru(ws, max_degree)),
                              ("smooth loft", lambda: Solid.make_loft(ws, ruled=False))]
    tries.append(("ruled loft", lambda: Solid.make_loft(ws, ruled=True)))
    return attempt("loft_wires", tries, "Keep the wires in order along the body; a wire that crosses the next one "
                   "cannot be lofted (drop a row near the crossing).", ["wires"])


def top_cutter(top: dict, size: float = 200.0):
    """The solid above the top surface (plane, cylinder or sphere, concave or convex), size mm across: subtract it
    from a loft that runs past the top to leave the dish, dome or sloped face."""
    size = num(size, "size", positive=True)
    o, x, y, z = _frame(top)
    kind = top.get("kind")
    h0 = num(top.get("h0", 0.0), "h0")

    def pl(origin, zd=z):
        return Plane(origin=Vector(*origin), x_dir=Vector(*x), z_dir=Vector(*zd))

    def box_above(h):
        return Solid.make_box(2 * size, 2 * size, size, pl(o + z * h - x * size - y * size))
    if kind in ("plane", "flat end"):
        return box_above(h0)
    need(kind in ("cylinder", "sphere"), f"unknown top kind {kind!r}", "Use the top from section_stack.", ["top"])
    R = num(top["radius"], "radius", positive=True)
    concave = bool(top.get("concave", True))
    cu, cv = top.get("center_uv", [0.0, 0.0])
    hc = h0 + R if concave else h0 - R                   # the axis (or centre) height
    if kind == "sphere":
        body = Solid.make_sphere(R).moved(pl(o + x * cu + y * cv + z * hc).location)
    elif top.get("axis", "v") == "v":
        L = 2 * size
        body = Solid.make_cylinder(R, L, Plane(origin=Vector(*(o + x * cu - y * size + z * hc)), x_dir=Vector(*x),
                                               z_dir=Vector(*y)))
    else:
        L = 2 * size
        body = Solid.make_cylinder(R, L, Plane(origin=Vector(*(o - x * size + y * cv + z * hc)), x_dir=Vector(*y),
                                               z_dir=Vector(*x)))
    if concave:
        return body.fuse(box_above(hc)).clean()
    return box_above(hc).cut(body).clean()
