"""Identical parts of a design, found once: a large assembly is mostly copies (12 pistons, 48 valves, 96 bolts), and
its exports need each shape meshed and written once, with a placement per copy.

    groups = instances.find(solids)        # [Group(base, members=[(index, 4x4 matrix), ...]), ...]
    instances.summary(groups, len(solids)) # {"solids": 208, "unique": 11, "groups": [...]} for the export's meta

Two solids are copies when
- they share their geometry (OCCT's TShape: one shape moved into place, `Pos(...) * pin` in a loop): exact, free; or
- they were built again with the same numbers (a loop that calls make_piston() each time): the same volume, area,
  face, edge and vertex counts and moments of inertia, and a rigid motion (a rotation, never a mirror) that carries
  one onto the other: from their principal axes of inertia, checked on every vertex and every face's centroid within
  MATCH_TOL of the part's size. A part whose three moments are equal (a ball, a cube) is matched only by shared
  geometry: its axes do not say how it is turned.

Each group's base is a solid of the design as it is; member k is the base moved by its matrix (4x4, mm), the first
member's matrix being the identity for a base taken from the design. Nothing here changes a solid.
FORM_NO_INSTANCES=1 turns the search off (every solid its own group), for a before/after on the same design."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import numpy as np

MATCH_TOL = 1e-5          # of the part's bounding-box diagonal: how far a mapped vertex or face centroid may be
SIG_DIGITS = 6            # significant digits of the numbers two copies must share before they are compared
DEGENERATE = 1e-4         # relative gap below which two principal moments are the same (an axis of symmetry)
MIN_SOLIDS = 2            # fewer solids: nothing to find


@dataclass
class Group:
    base: object                                   # TopoDS_Shape: the shape written once
    members: list = field(default_factory=list)    # [(solid index, 4x4 numpy matrix: base -> that solid)]
    label: str = ""
    shared: bool = False                           # found by shared geometry only

    @property
    def count(self) -> int:
        return len(self.members)


def enabled() -> bool:
    return os.environ.get("FORM_NO_INSTANCES", "").strip().lower() in ("", "0", "false", "no", "off")


def _trsf_matrix(trsf) -> np.ndarray:
    M = np.eye(4)
    for i in range(3):
        for j in range(4):
            M[i, j] = trsf.Value(i + 1, j + 1)
    return M


def matrix_trsf(M):
    """gp_Trsf of a rigid 4x4 matrix."""
    from OCP.gp import gp_Trsf
    t = gp_Trsf()
    t.SetValues(*[float(M[i, j]) for i in range(3) for j in range(4)])
    return t


def _round(x: float) -> float:
    if not x:
        return 0.0
    return float(f"{x:.{SIG_DIGITS}g}")


class _Props:
    """What a solid's comparison needs, computed once: counts, volume, area, centroid, principal axes, vertices and
    face centroids (all in the design frame)."""

    def __init__(self, shape):
        from build123d import Shape
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        self.shape = shape
        sh = Shape.cast(shape)
        faces, edges, verts = sh.faces(), sh.edges(), sh.vertices()
        self.counts = (len(faces), len(edges), len(verts))
        vp = GProp_GProps()
        BRepGProp.VolumeProperties_s(shape, vp)
        sp = GProp_GProps()
        BRepGProp.SurfaceProperties_s(shape, sp)
        self.volume, self.area = vp.Mass(), sp.Mass()
        c = vp.CentreOfMass()
        self.c = np.array([c.X(), c.Y(), c.Z()])
        mi = vp.MatrixOfInertia()
        inertia = np.array([[mi.Value(i, j) for j in (1, 2, 3)] for i in (1, 2, 3)])
        w, E = np.linalg.eigh(inertia)
        self.moments, self.axes = w, E                   # ascending; columns are the axes
        self.V = np.array([(v.X, v.Y, v.Z) for v in verts]) if verts else np.zeros((0, 3))
        fc = []
        for f in faces:
            g = GProp_GProps()
            BRepGProp.SurfaceProperties_s(f.wrapped, g)
            q = g.CentreOfMass()
            fc.append((q.X(), q.Y(), q.Z()))
        self.F = np.array(fc) if fc else np.zeros((0, 3))
        pts = np.vstack([self.V, self.F]) if len(self.V) + len(self.F) else np.zeros((1, 3))
        self.size = float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0))) or 1.0

    def key(self) -> tuple:
        m = self.moments
        return self.counts + (_round(self.volume), _round(self.area), _round(m[0]), _round(m[1]), _round(m[2]))

    def degeneracy(self) -> list:
        """Pairs of equal principal moments: [] all distinct, [(0, 1)] or [(1, 2)] one axis of symmetry, more: a
        ball or a cube."""
        m = np.abs(self.moments)
        top = max(float(m.max()), 1e-12)
        return [(i, i + 1) for i in range(2) if abs(m[i + 1] - m[i]) <= DEGENERATE * top]


def _close_sets(A: np.ndarray, B: np.ndarray, tol: float) -> bool:
    """Every point of A has a point of B within tol, and the other way round (same counts)."""
    if len(A) != len(B):
        return False
    if not len(A):
        return True
    if len(A) > 3000:                                 # a part this detailed is left as it is: never a guess
        return False
    best_a = np.full(len(A), np.inf)
    best_b = np.full(len(B), np.inf)
    for k in range(0, len(A), 500):                   # in blocks: at most 500 x 3000 distances at a time
        d = np.linalg.norm(A[k:k + 500, None, :] - B[None, :, :], axis=2)
        best_a[k:k + 500] = d.min(axis=1)
        best_b = np.minimum(best_b, d.min(axis=0))
    return bool((best_a <= tol).all() and (best_b <= tol).all())


def _fits(a: _Props, b: _Props, M: np.ndarray) -> bool:
    tol = MATCH_TOL * max(a.size, b.size) + 1e-7
    R, t = M[:3, :3], M[:3, 3]
    return _close_sets(a.V @ R.T + t, b.V, tol) and _close_sets(a.F @ R.T + t, b.F, tol)


def _rigid(R: np.ndarray, t: np.ndarray) -> np.ndarray:
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, t
    return M


def _rot_about(u: np.ndarray, th: float) -> np.ndarray:
    u = u / np.linalg.norm(u)
    K = np.array([[0, -u[2], u[1]], [u[2], 0, -u[0]], [-u[1], u[0], 0]])
    return np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K


def align(a: _Props, b: _Props) -> np.ndarray | None:
    """The rigid motion (4x4) that carries solid a onto solid b, or None: no rotation found that maps every vertex
    and face centroid (a mirror image is never a copy)."""
    if a.key() != b.key():
        return None
    deg = a.degeneracy()
    if deg != b.degeneracy() or len(deg) > 1:
        return None
    if not deg:
        for sx in (1, -1):
            for sy in (1, -1):
                for sz in (1, -1):
                    R = b.axes @ np.diag([sx, sy, sz]) @ a.axes.T
                    if np.linalg.det(R) < 0:
                        continue
                    M = _rigid(R, b.c - R @ a.c)
                    if _fits(a, b, M):
                        return M
        return None
    i, j = deg[0]
    k = ({0, 1, 2} - {i, j}).pop()                    # the axis of symmetry
    ua, ub = a.axes[:, k], b.axes[:, k]
    tol = MATCH_TOL * max(a.size, b.size) + 1e-7
    for s in (1, -1):
        # first turn a's axis onto b's (s: either way along it), then find the turn about it from one point
        v, w = ua, s * ub
        cr = np.cross(v, w)
        if np.linalg.norm(cr) < 1e-12:
            R0 = np.eye(3) if np.dot(v, w) > 0 else _rot_about(_perp(v), np.pi)
        else:
            R0 = _rot_about(cr, float(np.arctan2(np.linalg.norm(cr), np.dot(v, w))))
        pts_a = (np.vstack([a.V, a.F]) - a.c) @ R0.T            # a, centred, its axis along b's
        pts_b = np.vstack([b.V, b.F]) - b.c
        axis = s * ub
        h_a, h_b = pts_a @ axis, pts_b @ axis
        r_a = np.linalg.norm(pts_a - np.outer(h_a, axis), axis=1)
        r_b = np.linalg.norm(pts_b - np.outer(h_b, axis), axis=1)
        if not len(r_a) or r_a.max() < tol:
            continue
        ref = int(np.argmax(r_a))
        pa = pts_a[ref] - h_a[ref] * axis
        cands = np.where((np.abs(h_b - h_a[ref]) <= tol) & (np.abs(r_b - r_a[ref]) <= tol))[0]
        for c in cands[:64]:
            pb = pts_b[c] - h_b[c] * axis
            th = float(np.arctan2(np.dot(np.cross(pa, pb), axis), np.dot(pa, pb)))
            R = _rot_about(axis, th) @ R0
            M = _rigid(R, b.c - R @ a.c)
            if _fits(a, b, M):
                return M
    return None


def _perp(v: np.ndarray) -> np.ndarray:
    x = np.array([1.0, 0, 0]) if abs(v[0]) < 0.9 else np.array([0, 1.0, 0])
    return np.cross(v, x)


def find(solids: list, labels: list | None = None) -> list[Group]:
    """The design's solids as groups of copies, in the order of their first member. Every solid is in exactly one
    group; a solid without copies is a group of one."""
    from OCP.TopLoc import TopLoc_Location
    shapes = [getattr(s, "wrapped", s) for s in solids]
    labels = labels or [str(getattr(s, "label", "") or "") for s in solids]
    if not enabled() or len(shapes) < MIN_SOLIDS:
        return [Group(sh, [(i, np.eye(4))], labels[i]) for i, sh in enumerate(shapes)]
    # 1. shared geometry: one TShape, each copy its own location
    by_tshape: dict = {}
    order = []
    for i, sh in enumerate(shapes):
        k = sh.Orientation()                           # TShape hashes are not distinct here: IsPartner decides
        lst = by_tshape.setdefault(k, [])
        hit = next((g for g in lst if _same_tshape(g.base, sh)), None)
        M = _trsf_matrix(sh.Location().Transformation())
        if hit is None:
            hit = Group(sh.Located(TopLoc_Location()), [], labels[i], shared=True)
            lst.append(hit)
            order.append(hit)
        hit.members.append((i, M))
    # 2. the same shape built again: compare each group's base with the earlier bases of the same numbers
    props: dict = {}
    by_key: dict = {}
    out: list[Group] = []
    for g in order:
        try:
            pr = props[id(g)] = _Props(g.base)
        except Exception:                              # noqa: BLE001 - a shape that cannot be measured stays itself
            out.append(g)
            continue
        merged = False
        for h in by_key.get(pr.key(), []):
            A = align(props[id(h)], pr)
            if A is None:
                continue
            h.members += [(i, M @ A) for i, M in g.members]       # member = M (A base_h)
            h.shared = False
            merged = True
            break
        if not merged:
            by_key.setdefault(pr.key(), []).append(g)
            out.append(g)
    out.sort(key=lambda g: min(i for i, _ in g.members))
    for g in out:
        g.members.sort(key=lambda m: m[0])
    return out


def _same_tshape(a, b) -> bool:
    try:
        return bool(a.IsPartner(b))
    except Exception:                                  # noqa: BLE001
        return False


def saves(groups: list[Group]) -> int:
    """How many solids are copies (written as a placement, not again)."""
    return sum(g.count - 1 for g in groups)


def summary(groups: list[Group], n: int) -> dict:
    rows = sorted((g for g in groups if g.count > 1), key=lambda g: -g.count)
    return {"solids": n, "unique": len(groups), "copies": saves(groups),
            "groups": [{"count": g.count, **({"label": g.label} if g.label else {}),
                        "found_by": "shared geometry" if g.shared else "same shape, measured"} for g in rows[:12]]}


def transform_triangles(T: np.ndarray, M: np.ndarray) -> np.ndarray:
    """(n, 3, 3) triangles moved by a 4x4 matrix."""
    return T @ M[:3, :3].T + M[:3, 3]


def write_step(path, groups: list[Group], name: str = "") -> None:
    """A STEP assembly with each group's shape written once (a product) and every copy a placed instance of it
    (NEXT_ASSEMBLY_USAGE_OCCURRENCE with its own transformation): CAD programs read the copies as the same part.
    Units mm, AP214, as build123d's export_step writes a single shape."""
    from OCP.APIHeaderSection import APIHeaderSection_MakeHeader
    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.Interface import Interface_Static
    from OCP.Message import Message, Message_Gravity
    from OCP.STEPCAFControl import STEPCAFControl_Controller, STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_Controller, STEPControl_StepModelType
    from OCP.TCollection import TCollection_ExtendedString, TCollection_HAsciiString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFApp import XCAFApp_Application
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    from OCP.XSControl import XSControl_WorkSession
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    app = XCAFApp_Application.GetApplication_s()
    app.NewDocument(TCollection_ExtendedString("MDTV-XCAF"), doc)
    app.InitDocument(doc)
    XCAFDoc_DocumentTool.SetLengthUnit_s(doc, 0.001)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    root = tool.NewShape()
    TDataStd_Name.Set_s(root, TCollection_ExtendedString(name or "assembly"))
    for k, g in enumerate(groups):
        part = tool.AddShape(g.base, False)
        TDataStd_Name.Set_s(part, TCollection_ExtendedString(g.label or f"part{k + 1}"))
        for _i, M in g.members:
            tool.AddComponent(root, part, TopLoc_Location(matrix_trsf(M)))
    tool.UpdateAssemblies()
    for printer in Message.DefaultMessenger_s().Printers():
        printer.SetTraceLevel(Message_Gravity.Message_Fail)
    writer = STEPCAFControl_Writer(XSControl_WorkSession(), False)
    writer.SetNameMode(True)
    header = APIHeaderSection_MakeHeader(writer.Writer().Model())
    if not header.IsDone():
        header = APIHeaderSection_MakeHeader(0)
        header.Apply(writer.Writer().Model())
    header.SetOriginatingSystem(TCollection_HAsciiString("Form Studio"))
    STEPCAFControl_Controller.Init_s()
    STEPControl_Controller.Init_s()
    Interface_Static.SetIVal_s("write.surfacecurve.mode", 1)
    writer.Transfer(doc, STEPControl_StepModelType.STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_ReturnStatus.IFSelect_RetDone:
        raise RuntimeError("Failed to write STEP file")


def mesh(groups: list[Group], n: int, tol: float, ang: float, budget_s: float, M_out: np.ndarray | None = None):
    """Every solid's closed triangles, each group meshed once (form/meshclose.py, one call for all the bases) and
    moved into place for each copy: ([triangles (k, 3, 3) per solid, in solid order], report). M_out: a 4x4 applied
    after (the print orientation). The report is meshclose's, one row per solid, a copy's row naming its base."""
    from build123d import Compound, Shape
    from . import meshclose
    bases = Compound([Shape.cast(g.base) for g in groups])
    pieces, rep = meshclose.close(bases, tol, ang, budget_s)
    rows = rep.get("per_solid") or []
    out: list = [None] * n
    per: list = [None] * n
    for k, g in enumerate(groups):
        T = pieces[k] if k < len(pieces) else np.zeros((0, 3, 3))
        row = rows[k] if k < len(rows) else {}
        for j, (i, M) in enumerate(g.members):
            MM = M if M_out is None else M_out @ M
            out[i] = transform_triangles(np.asarray(T, dtype=np.float64), MM)
            per[i] = {**row, "solid": i, **({"copy_of": g.members[0][0]} if j else {})}
    rep = {**rep, "solids": n, "per_solid": per, "instanced": {"unique": len(groups), "copies": saves(groups)}}
    return out, rep
