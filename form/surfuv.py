"""Normals and curvature of a B-rep face from its own (u, v) parameters, not by projecting points (kernel worker only).

Projecting a point onto a face's surface (build123d's ``Face.normal_at(point)``, ``GeomAPI_ProjectPointOnSurf``,
``ShapeAnalysis_Surface.ValueOfUV``) costs microseconds on a plane and from milliseconds to over 100 ms per point on a
sculpted B-spline with a thousand poles: a map that asks it for every vertex of an organic part runs for many minutes.
Evaluating the surface at a known (u, v) costs microseconds whatever the surface. So every per-point loop takes (u, v)
from where it already is:

- the face's triangulation: BRepMesh stores (u, v) at every node (``uv_nodes``; form/kernel.py keeps them with P);
- a refinement of that triangulation: a new vertex is the midpoint of an edge, and its (u, v) is the midpoint of the
  edge's (u, v) (``form.analysis.refine`` carries them);
- a ray hit: ``IntCurvesFace_ShapeIntersector`` gives (u, v) of every hit (``hit_normal``).

A point with no (u, v) is projected once, with one ``ShapeAnalysis_Surface`` per face (``uv_of``), never with a new
projector per point.
"""
from __future__ import annotations

import numpy as np


def uv_nodes(tri, n: int) -> np.ndarray | None:
    """(n, 2) parameters of a Poly_Triangulation's nodes, or None when it has none (or not n of them)."""
    try:
        if tri is None or not tri.HasUVNodes() or tri.NbNodes() != n:
            return None
        uv = np.empty((n, 2), dtype=np.float64)
        for i in range(1, n + 1):
            q = tri.UVNode(i)
            uv[i - 1] = (q.X(), q.Y())
        return uv
    except Exception:                                    # noqa: BLE001 - no parameters: the caller projects
        return None


def triangulation_uv(face, P) -> np.ndarray | None:
    """(u, v) of points P when P are exactly the nodes of the face's current triangulation (same count, same places),
    else None. A cheap way to recover parameters for a mesh made before this module kept them."""
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location
    try:
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face.wrapped, loc)
        if tri is None or tri.NbNodes() != len(P) or not tri.HasUVNodes():
            return None
        trsf = loc.Transformation()
        step = max(1, len(P) // 64)                      # a sample of the nodes is enough to tell the same mesh
        for i in range(0, len(P), step):
            q = tri.Node(i + 1).Transformed(trsf)
            if abs(q.X() - P[i][0]) + abs(q.Y() - P[i][1]) + abs(q.Z() - P[i][2]) > 1e-9:
                return None
        return uv_nodes(tri, len(P))
    except Exception:                                    # noqa: BLE001
        return None


def uv_of(face, P, tol: float = 1e-7) -> np.ndarray:
    """(u, v) of points on (or within the tessellation tolerance of) a face, by projection: one ShapeAnalysis_Surface
    for the face, each point started from the previous one's parameters. NaN where it fails."""
    from OCP.BRep import BRep_Tool
    from OCP.ShapeAnalysis import ShapeAnalysis_Surface
    from OCP.gp import gp_Pnt
    out = np.full((len(P), 2), np.nan)
    if not len(P):
        return out
    try:
        sas = ShapeAnalysis_Surface(BRep_Tool.Surface_s(face.wrapped))
    except Exception:                                    # noqa: BLE001
        return out
    for i, p in enumerate(P):
        try:
            uv = sas.ValueOfUV(gp_Pnt(float(p[0]), float(p[1]), float(p[2])), tol)
            out[i] = (uv.X(), uv.Y())
        except Exception:                                # noqa: BLE001 - NaN: the caller keeps its own normal
            pass
    return out


def face_uv(face, P, UV=None) -> np.ndarray:
    """(u, v) of the vertices P of a face's tessellation: the ones kept with it, the triangulation's, else projected."""
    got = np.array(UV, dtype=np.float64) if UV is not None and len(UV) == len(P) else triangulation_uv(face, P)
    if got is None:
        return uv_of(face, P)
    miss = ~np.isfinite(got).all(axis=1)
    if miss.any():                                       # only the nodes without parameters are projected
        got[miss] = uv_of(face, np.asarray(P)[miss])
    return got


def polish_uv(face, uv, P, iters: int = 8) -> np.ndarray:
    """(u, v) moved so the surface point lands nearest P: Gauss-Newton steps on |S(u, v) - P|² from the given start
    (an interpolated (u, v) is already within the tessellation tolerance, so one or two steps reach the projection a
    fresh projector would find, each a first-derivative evaluation). It stops when a step is below 1e-12 of the
    parameter range or does not bring the surface point closer; NaN stays NaN."""
    from OCP.BRep import BRep_Tool
    from OCP.gp import gp_Pnt, gp_Vec
    uv = np.array(uv, dtype=np.float64)
    if not len(uv):
        return uv
    surf = BRep_Tool.Surface_s(face.wrapped)
    q, du, dv = gp_Pnt(), gp_Vec(), gp_Vec()
    inf = float("inf")
    try:                                                 # a step stays on the surface (a periodic direction wraps)
        u1, u2, v1, v2 = surf.Bounds()
        ulo, uhi = (-inf, inf) if surf.IsUPeriodic() else (u1, u2)
        vlo, vhi = (-inf, inf) if surf.IsVPeriodic() else (v1, v2)
    except Exception:                                    # noqa: BLE001
        ulo, uhi, vlo, vhi = -inf, inf, -inf, inf
    for i, ((u, v), p) in enumerate(zip(uv.tolist(), np.asarray(P, dtype=np.float64).tolist())):
        if u != u or v != v:
            continue
        try:
            surf.D1(u, v, q, du, dv)
            r = (p[0] - q.X(), p[1] - q.Y(), p[2] - q.Z())
            d0 = r[0] * r[0] + r[1] * r[1] + r[2] * r[2]
            for _ in range(iters):
                a = (du.X(), du.Y(), du.Z())
                b = (dv.X(), dv.Y(), dv.Z())
                aa = a[0] * a[0] + a[1] * a[1] + a[2] * a[2]
                bb = b[0] * b[0] + b[1] * b[1] + b[2] * b[2]
                ab = a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
                ar = a[0] * r[0] + a[1] * r[1] + a[2] * r[2]
                br = b[0] * r[0] + b[1] * r[1] + b[2] * r[2]
                det = aa * bb - ab * ab
                if det <= 1e-300:
                    break
                su, sv = (bb * ar - ab * br) / det, (aa * br - ab * ar) / det
                if abs(su) + abs(sv) < 1e-12 * (1.0 + abs(u) + abs(v)):
                    break
                nu, nv = u + su, v + sv
                if not vlo <= nv <= vhi:                 # at the edge of the surface: slide along it
                    nv = min(vhi, max(vlo, nv))
                    nu = u + ar / aa if aa > 1e-300 else u
                if not ulo <= nu <= uhi:
                    nu = min(uhi, max(ulo, nu))
                    nv = min(vhi, max(vlo, v + br / bb)) if bb > 1e-300 else nv
                if nu == u and nv == v:
                    break
                surf.D1(nu, nv, q, du, dv)
                r1 = (p[0] - q.X(), p[1] - q.Y(), p[2] - q.Z())
                d1 = r1[0] * r1[0] + r1[1] * r1[1] + r1[2] * r1[2]
                if d1 > d0:
                    break
                u, v, r, d0 = nu, nv, r1, d1
            uv[i] = (u, v)
        except Exception:                                # noqa: BLE001 - keep the start
            continue
    return uv


def normals_uv(face, uv) -> np.ndarray:
    """(n, 3) unit normals of a face at parameters uv, outward (the face's orientation applied, as Face.normal_at).
    NaN rows where the normal is not defined (a degenerate point, a pole) or uv is NaN."""
    from OCP.BRepGProp import BRepGProp_Face
    from OCP.gp import gp_Pnt, gp_Vec
    uv = np.asarray(uv, dtype=np.float64)
    out = np.full((len(uv), 3), np.nan)
    if not len(uv):
        return out
    g = BRepGProp_Face(face.wrapped)
    p, v = gp_Pnt(), gp_Vec()
    for i, (u, w) in enumerate(uv.tolist()):
        if u != u or w != w:                             # NaN
            continue
        try:
            g.Normal(u, w, p, v)
        except Exception:                                # noqa: BLE001
            continue
        x, y, z = v.X(), v.Y(), v.Z()
        m = (x * x + y * y + z * z) ** 0.5
        if m > 1e-300:
            out[i] = (x / m, y / m, z / m)
    return out


def normal_uv(face, u: float, v: float):
    """One outward unit normal at (u, v), or None where it is not defined."""
    n = normals_uv(face, [(u, v)])[0]
    return None if not np.isfinite(n).all() else (float(n[0]), float(n[1]), float(n[2]))


def hit_normal(inter, j: int):
    """The outward unit normal of the face an IntCurvesFace_ShapeIntersector hit j lies on, at the hit's own (u, v)."""
    from build123d import Face
    return normal_uv(Face(inter.Face(j)), inter.UParameter(j), inter.VParameter(j))


def on_face(face, p):
    """(the point of a face's surface nearest p, its (u, v)): one projection. (p, None) when it fails or lands more
    than 0.2 mm away (p is a sample on a triangle, within the tessellation tolerance of the face). A plane keeps p
    itself (a triangle of a plane lies on it)."""
    p = np.asarray(p, dtype=np.float64)
    try:
        from OCP.BRep import BRep_Tool
        from OCP.ShapeAnalysis import ShapeAnalysis_Surface
        from OCP.gp import gp_Pnt
        sa = ShapeAnalysis_Surface(BRep_Tool.Surface_s(face.wrapped))
        uv = sa.ValueOfUV(gp_Pnt(*map(float, p)), 1e-7)
        q = sa.Value(uv)
        r = np.array([q.X(), q.Y(), q.Z()])
        if np.linalg.norm(r - p) >= 0.2:
            return p, None
        return (p if face.geom_type.name == "PLANE" else r), (uv.X(), uv.Y())
    except Exception:                                    # noqa: BLE001
        return p, None


def curvature_uv(face, uv, normals):
    """(k1, k2) principal curvatures of a face at parameters uv, signed so a convex surface (the outside of a ball) is
    positive against the outward normals given. NaN where it is not defined."""
    from OCP.BRep import BRep_Tool
    from OCP.GeomLProp import GeomLProp_SLProps
    uv = np.asarray(uv, dtype=np.float64)
    k1, k2 = np.full(len(uv), np.nan), np.full(len(uv), np.nan)
    if not len(uv):
        return k1, k2
    surf = BRep_Tool.Surface_s(face.wrapped)
    props = GeomLProp_SLProps(surf, 2, 1e-7)
    for i, ((u, w), n) in enumerate(zip(uv.tolist(), np.asarray(normals, dtype=np.float64).tolist())):
        if u != u or w != w:
            continue
        try:
            props.SetParameters(u, w)
            if not props.IsCurvatureDefined():
                continue
            a, b = props.MaxCurvature(), props.MinCurvature()
            sn = props.Normal() if props.IsNormalDefined() else None
        except Exception:                                # noqa: BLE001
            continue
        # OCCT's curvature is positive where the surface bends towards its own normal: towards the outward normal is
        # concave, so the sign flips when the surface's normal is the outward one
        s = -1.0 if sn is None or (sn.X() * n[0] + sn.Y() * n[1] + sn.Z() * n[2]) >= 0 else 1.0
        k1[i], k2[i] = s * a, s * b
    return k1, k2

