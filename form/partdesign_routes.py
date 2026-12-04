"""Routes from a step of free code (build123d written by hand, not a hand feature) to native PartDesign features, for
the FreeCAD export (form/partdesign.py). Runs in the kernel worker; nothing here imports OCCT at module level.

A step is what one feature changed: the solid before it and the solid after it. Each route proposes PartDesign
features and proves on the kernel that they make the same solid; FreeCAD then rebuilds them and checks again
(form/partdesign_fc.py). In order:

1. Edge finish: edges of the solid before that the step rounded or bevelled become PartDesign Fillets and Chamfers on
   those edges (found by geometry, sized from the new faces: a cylinder's, torus's or sphere's radius, a bevel's
   distance from the edge), grouped by size, applied on the kernel and compared with the solid after.
2. Pieces: what the step added and what it cut, each solid on its own:
   a prism (a sketch and a Pad or Pocket), a solid of revolution about any axis (a half section and a Revolution or
   Groove; a sphere's axis runs through its centre), a revolved tool that the solid before trims (the largest half
   section, revolved), a profile pocketed through all (a bore through a curved wall), a loft between two planar
   caps (AdditiveLoft or SubtractiveLoft, ruled or smooth).
   A piece none of these explains stays a frozen piece (a Boolean whose tool is that piece), and only that piece:
   the report names it.
"""
from __future__ import annotations

import math

SAME = 1e-6          # symmetric difference / volume at which two solids count as the same on the kernel
NEAR = 1e-5          # mm: a point on a boundary


def _vol(s) -> float:
    try:
        return float(s.volume) if s is not None else 0.0
    except Exception:                                    # noqa: BLE001
        return 0.0


def identical(a, b) -> bool:
    """a and b are the very same B-rep (each solid the same TopoDS shape: TShape, location, orientation): a part that
    passed through a step unchanged. No boolean is needed to call them the same."""
    try:
        if a.wrapped.IsEqual(b.wrapped):
            return True
        sa, sb = a.solids(), b.solids()
        return bool(sa) and len(sa) == len(sb) and all(x.wrapped.IsEqual(y.wrapped) for x, y in zip(sa, sb))
    except Exception:                                    # noqa: BLE001
        return False


def same(a, b, tol: float = SAME) -> bool:
    """a and b are the same solid: the very same B-rep (identical), else equal volumes and both differences empty (a
    failed boolean is never a pass)."""
    if a is not None and b is not None and identical(a, b):
        return True
    try:
        va, vb = _vol(a), _vol(b)
        scale = max(vb, 1e-9)
        if abs(va - vb) > tol * scale:
            return False
        return (_vol(a - b) + _vol(b - a)) <= tol * scale
    except Exception:                                    # noqa: BLE001
        return False


def _surf(f):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    return BRepAdaptor_Surface(f.wrapped)


def _t(s) -> str:
    return s.GetType().name.replace("GeomAbs_", "")


def _vec(p):
    from build123d import Vector
    return Vector(p.X(), p.Y(), p.Z())


# ---- sections and sketches -----------------------------------------------------------------------------------------

def section(solid, plane, half: bool):
    """The faces where plane cuts solid: the half plane x >= 0 (a revolve's profile) or the whole plane."""
    from build123d import Face, Vector, Wire
    bb = solid.bounding_box()
    big = 4 * (bb.diagonal + (Vector(bb.center()) - plane.origin).length + 1)
    x, y, o = plane.x_dir, plane.y_dir, plane.origin
    x0 = 0.0 if half else -big
    rect = Face(Wire.make_polygon([o + x * x0 - y * big, o + x * big - y * big, o + x * big + y * big,
                                   o + x * x0 + y * big], close=True))
    got = solid.intersect(rect)
    return list(got.faces()) if got is not None else []


def geometry_of(faces, plane) -> list | None:
    from .partdesign import _cap_geometry
    geo = []
    for f in faces:
        g = _cap_geometry(f, plane)
        if g is None:
            return None
        geo += g
    return geo or None


def sketch_of(faces, plane) -> dict | None:
    from .partdesign import _plane_dict
    geo = geometry_of(faces, plane)
    return None if geo is None else {"plane": _plane_dict(plane), "geometry": geo, "constraints": []}


# ---- solids of revolution ------------------------------------------------------------------------------------------

def axes(solid) -> list:
    """Candidate axes (point, unit direction): every cylinder, cone and torus axis; through a sphere's centre, along
    the normals of the planar faces and the three world directions."""
    from build123d import Vector
    out, normals, centres = [], [], []
    for f in solid.faces():
        s = _surf(f)
        t = _t(s)
        if t in ("Cylinder", "Cone", "Torus"):
            ax = {"Cylinder": s.Cylinder, "Cone": s.Cone, "Torus": s.Torus}[t]().Axis()
            out.append((_vec(ax.Location()), _vec(ax.Direction()).normalized()))
        elif t == "Sphere":
            centres.append(_vec(s.Sphere().Location()))
        elif t == "Plane":
            from .partdesign import _normal
            normals.append(_normal(f).normalized())
    for c in centres:
        for n in normals + [Vector(0, 0, 1), Vector(1, 0, 0), Vector(0, 1, 0)]:
            out.append((c, n))
    uniq = []
    for p, d in out:
        if not any(abs(abs(d.dot(d2)) - 1) < 1e-9 and ((p - p2) - d2 * (p - p2).dot(d2)).length < 1e-6
                   for p2, d2 in uniq):
            uniq.append((p, d))
    return uniq[:8]


def _profile_plane(p0, d, angle=0.0):
    """A sketch plane through the axis whose vertical (V_Axis) is the axis, turned by angle about it."""
    from build123d import Plane, Vector
    x = d.cross(Vector(1, 0, 0))
    if x.length < 1e-6:
        x = d.cross(Vector(0, 1, 0))
    x = x.normalized()
    if angle:
        y2 = d.cross(x)
        x = (x * math.cos(angle) + y2 * math.sin(angle)).normalized()
    return Plane(origin=p0, x_dir=x, z_dir=x.cross(d))


def _is_revolution(solid, p0, d) -> bool:
    def on_axis(p) -> bool:
        r = _vec(p) - p0
        return (r - d * r.dot(d)).length < 1e-6

    def same_axis(ax) -> bool:
        a = _vec(ax.Direction())
        return abs(abs(a.dot(d)) - 1) < 1e-7 and on_axis(ax.Location())
    from .partdesign import _normal
    for f in solid.faces():
        s = _surf(f)
        t = _t(s)
        if t == "Plane":
            ok = abs(abs(_normal(f).dot(d)) - 1) < 1e-7
        elif t in ("Cylinder", "Cone", "Torus"):
            ok = same_axis({"Cylinder": s.Cylinder, "Cone": s.Cone, "Torus": s.Torus}[t]().Axis())
        elif t == "Sphere":
            ok = on_axis(s.Sphere().Location())
        else:
            ok = False
        if not ok:
            return False
    return True


def _rev_part(op, plane, sk) -> dict:
    return {"op": "revolution" if op == "pad" else "groove", "axis_ref": "V_Axis", "angle": 360.0, "sketch": sk,
            "route": "revolution"}


def revolved(solid, op: str) -> dict | None:
    """Every face of the solid is a surface of revolution about one axis (a counterbore, a countersink, a stepped
    boss, a spherical dimple): its half section is the profile, revolved a full turn about the sketch's V_Axis."""
    from build123d import Vector
    c = Vector(solid.center())
    for p0, d in axes(solid):
        if not _is_revolution(solid, p0, d):
            continue
        p = p0 + d * (c - p0).dot(d)                   # the sketch's origin on the axis, level with the solid
        pl = _profile_plane(p, d)
        sk = sketch_of(section(solid, pl, half=True), pl)
        if sk is not None:
            return _rev_part(op, pl, sk)
    return None


def hull_revolved(piece, op: str, context) -> dict | None:
    """A revolved tool that the solid before trims (a cradle for a cylinder, a groove cut part way round, a boss
    on a curved face): the largest half section about a candidate axis, revolved, must add or remove exactly the
    piece (pad: tool minus the solid before; pocket: the solid before inside the tool)."""
    from build123d import Axis, Vector, revolve
    if context is None:
        return None
    c = Vector(piece.center())
    for p0, d in axes(piece)[:4]:
        p = p0 + d * (c - p0).dot(d)
        best = None
        for k in range(24):
            pl = _profile_plane(p, d, 2 * math.pi * k / 24)
            fs = section(piece, pl, half=True)
            a = sum(f.area for f in fs)
            if a > 1e-9 and (best is None or a > best[0] + 1e-9):
                best = (a, pl, fs)
        if best is None:
            continue
        _a, pl, fs = best
        sk = sketch_of(fs, pl)
        if sk is None:
            continue
        try:
            tool = revolve(fs, axis=Axis(p, d), revolution_arc=360)
            got = (tool - context) if op == "pad" else (context & tool)
        except Exception:                                # noqa: BLE001
            continue
        if same(got, piece):
            part = _rev_part(op, pl, sk)
            part["route"] = "revolution trimmed by the solid"
            return part
    return None


# ---- through all, lofts ----------------------------------------------------------------------------------------------

def through(piece, context) -> dict | None:
    """A cut that a profile pocketed through everything, both ways, removes from the solid before it (a bore or a
    window through a curved wall): the profile is the cut's section across a cylinder's axis or a straight edge,
    checked on the kernel (the solid before inside the profile extruded far both ways is the cut)."""
    from build123d import Location, Plane, Vector, extrude
    if context is None:
        return None
    dirs = []
    for f in piece.faces():
        s = _surf(f)
        if _t(s) == "Cylinder":
            dirs.append(_vec(s.Cylinder().Axis().Direction()).normalized())
    for e in piece.edges():
        if e.geom_type.name == "LINE":
            dirs.append((e.position_at(1) - e.position_at(0)).normalized())
    uniq = []
    for d in dirs:
        if not any(abs(abs(d.dot(u)) - 1) < 1e-9 for u in uniq):
            uniq.append(d)
    vol = _vol(piece)
    far = 2 * context.bounding_box().diagonal + 1
    for d in uniq[:6]:
        pl = Plane(origin=piece.center(), z_dir=d)
        faces = section(piece, pl, half=False)
        sk = sketch_of(faces, pl)
        if sk is None:
            continue
        try:
            tool = None
            for f in faces:
                t = extrude(f.moved(Location(-d * far)), amount=2 * far, dir=d)
                tool = t if tool is None else tool + t
            got = context & tool
        except Exception:                                # noqa: BLE001
            continue
        if vol > 0 and same(got, piece):
            return {"op": "pocket", "through": True, "length": 0.0, "sketch": sk, "route": "pocket through all"}
    return None


LOFT_MAX_EDGES = 48     # a cap outline with more edges (a gear's teeth) is no taper a person lofts: not tried


def loft2(piece, op: str) -> dict | None:
    """A loft between two planar caps (a taper from one outline to another, a ruled transition): the caps are the
    sections, lofted ruled or smooth on the kernel and compared with the piece. Caps of more than LOFT_MAX_EDGES
    edges are not lofted: lofting a 48-tooth gear's outline onto its other face took minutes in OCCT (t10, a
    FreeCAD export of a gearbox spent 405 of its 537 s here) and a loft is never the native form of such a piece."""
    from build123d import Plane, Vector, loft
    from .partdesign import _normal
    planes = [f for f in piece.faces() if f.geom_type.name == "PLANE"]
    if len(planes) < 2 or len(planes) > 8:
        return None
    planes = [f for f in planes if len(f.edges()) <= LOFT_MAX_EDGES]
    if len(planes) < 2:
        return None
    for i, a in enumerate(planes):
        for b in planes[i + 1:]:
            ab = Vector(b.center()) - Vector(a.center())
            if ab.length < 1e-6:
                continue
            for ruled in (True, False):
                try:
                    got = loft([a, b], ruled=ruled)
                except Exception:                        # noqa: BLE001
                    continue
                if not same(got, piece):
                    continue
                za = _normal(a)
                za = za if za.dot(ab) > 0 else -za
                zb = _normal(b)
                zb = zb if zb.dot(za) > 0 else -zb
                xa = (a.edges()[0].position_at(0) - Vector(a.center()))
                xa = (xa - za * xa.dot(za))
                xb = (xa - zb * xa.dot(zb))
                if xa.length < 1e-9 or xb.length < 1e-9:
                    continue
                pa = Plane(origin=a.center(), x_dir=xa.normalized(), z_dir=za)
                pb = Plane(origin=b.center(), x_dir=xb.normalized(), z_dir=zb)
                sa, sb = sketch_of([a], pa), sketch_of([b], pb)
                if sa is None or sb is None:
                    continue
                return {"op": "loft" if op == "pad" else "subloft", "sections": [sa, sb], "ruled": ruled,
                        "route": "loft between two caps"}
    return None


# ---- edge finish: fillets and chamfers --------------------------------------------------------------------------------

def _match_edge(cur, e):
    """The edge of cur that is e, or what is left of it (a neighbour's fillet shortened it)."""
    m, L = e.position_at(0.5), e.length
    for g in cur.edges():
        if (g.position_at(0.5) - m).length < 1e-6 and abs(g.length - L) < 1e-6:
            return g
    for g in cur.edges():
        if g.length <= L + 1e-6 and e.distance_to(g.position_at(0.5)) < 1e-6 and \
                e.distance_to(g.position_at(0.1)) < 1e-6 and e.distance_to(g.position_at(0.9)) < 1e-6:
            return g
    return None


def edge_finish(before, after) -> list | None:
    """Fillets and chamfers: the edges of the solid before that the step took away (their middle is no longer on
    the boundary), each sized from the new face nearest it, grouped by kind and size, applied on the kernel in turn
    and compared with the solid after. Parts: [{"op": fillet | chamfer, "size", "edges"}], edges as found on the
    solid each one is applied to."""
    from build123d import Compound
    from .partdesign import _edge_sig
    if before is None or len(before.solids()) != 1 or len(after.solids()) != 1:
        return None
    b_bnd, a_bnd = Compound(before.faces()), Compound(after.faces())
    gone = [e for e in before.edges() if a_bnd.distance_to(e.position_at(0.5)) > NEAR]
    if not gone or len(gone) > 300:
        return None
    new = []
    for f in after.faces():
        try:
            p = f.position_at(0.5, 0.5)
        except Exception:                                # noqa: BLE001
            p = f.center()
        if b_bnd.distance_to(p) > NEAR:
            new.append(f)
    if not new or len(new) > 900:
        return None
    sized = []
    for f in new:
        s = _surf(f)
        t = _t(s)
        if t == "Cylinder":
            sized.append((f, "fillet", s.Cylinder().Radius()))
        elif t == "Torus":
            sized.append((f, "fillet", s.Torus().MinorRadius()))
        elif t == "Sphere":
            sized.append((f, "fillet", s.Sphere().Radius()))
        elif t in ("Plane", "Cone"):
            sized.append((f, "chamfer", None))
    if not sized:
        return None
    groups: dict = {}
    for e in gone:
        m = e.position_at(0.5)
        near = sorted(sized, key=lambda fs: fs[0].distance_to(m))
        f, kind, size = near[0]
        if kind == "chamfer":
            # the bevel's edges that run beside e on the faces it joined lie the chamfer distance from it
            ds = [e.distance_to(g.position_at(0.5)) for g in f.edges()
                  if g.geom_type == e.geom_type and b_bnd.distance_to(g.position_at(0.5)) < NEAR
                  and (e.geom_type.name != "LINE" or abs(abs((g.position_at(1) - g.position_at(0)).normalized().dot(
                      (e.position_at(1) - e.position_at(0)).normalized())) - 1) < 1e-6)]
            ds = [d for d in ds if d > NEAR]
            if not ds:
                return None
            size = min(ds)
        key = (kind, round(float(size), 5))
        groups.setdefault(key, []).append(e)
    if len(groups) > 4:
        return None
    from itertools import permutations
    keys = list(groups)
    for order in list(permutations(keys))[:6]:
        cur = before.solids()[0]
        parts = []
        try:
            for kind, size in order:
                es = [_match_edge(cur, e) for e in groups[(kind, size)]]
                if any(g is None for g in es):
                    raise ValueError("an edge is gone")
                parts.append({"op": kind, "size": size, "edges": [_edge_sig(g) for g in es], "route": "edge finish"})
                cur = cur.fillet(size, es) if kind == "fillet" else cur.chamfer(size, None, es)
                if hasattr(cur, "solids") and len(cur.solids()) == 1:
                    cur = cur.solids()[0]
        except Exception:                                # noqa: BLE001
            continue
        if same(cur, after):
            return parts
    return None


# ---- a step, piece by piece --------------------------------------------------------------------------------------------

def piece_part(piece, op: str, context) -> dict | None:
    from .partdesign import prism
    for route in (lambda: prism(piece, op), lambda: revolved(piece, op),
                  lambda: hull_revolved(piece, op, context),
                  lambda: through(piece, context) if op == "pocket" else None,
                  lambda: loft2(piece, op)):
        try:
            got = route()
        except Exception:                                # noqa: BLE001 - this route does not fit
            got = None
        if got is not None:
            got.setdefault("route", "prism")
            return got
    return None


def decompose(before, after) -> dict | None:
    """{"parts": [...], "pieces": [(shape or None, part)], "frozen": n} for a step of free code, or None when it
    changes nothing. Pads first, then pockets: the solid after is the solid before with what was added, less what
    was cut. A piece no route explains is a frozen part (op "frozen", mode fuse or cut) holding that piece only."""
    try:
        parts = edge_finish(before, after)
    except Exception:                                    # noqa: BLE001
        parts = None
    if parts:
        return {"parts": parts, "pieces": [(None, p) for p in parts], "frozen": 0}
    added = after - before if before is not None else after
    cut = before - after if before is not None else None
    pads = [s for s in (added.solids() if added is not None else []) if s.volume > 1e-6]
    pockets = [s for s in (cut.solids() if cut is not None else []) if s.volume > 1e-6]
    if not pads and not pockets:
        return None
    out, frozen = [], 0
    context = before
    for op, group in (("pad", pads), ("pocket", pockets)):
        if op == "pocket" and pads and before is not None:
            context = before + added                     # what the pockets cut from: the solid before and the pads
        for j, s in enumerate(group, 1):
            part = piece_part(s, op, context)
            if part is None:
                frozen += 1
                part = {"op": "frozen", "mode": "fuse" if op == "pad" else "cut", "route": "frozen piece",
                        "why": "no sketch-based feature makes this piece"}
            part["piece"] = f"{'added' if op == 'pad' else 'cut'} {j}"
            out.append((s, part))
    return {"parts": [p for _s, p in out], "pieces": out, "frozen": frozen}
