"""Displacement textures on a design or on any mesh, and the audit that says whether the result can still be printed.

Two entry points:

    on_design(st, project, kind, depth, scale, ...)   the texture as a feature of the design: a `mesh_texture()`
                                                      method and two parameters (tex_depth, tex_scale) in its source,
                                                      one new revision. The B-rep stays the smooth solid and the STEP
                                                      carries it; the STL, OBJ, GLB, the stage and the renders carry the
                                                      texture (form/craft/meshtex.py). Change a parameter, the texture
                                                      follows; remove=True takes it out. Nothing is baked.
    on_mesh(path, kind, depth, scale, ..., out=)      a texture on an STL, OBJ, PLY or 3MF someone brings: welded,
                                                      split into regions by crease angle (so a face can be picked by
                                                      a point on it), displaced, audited, written as STL or 3MF.

Both use the same patterns, masks and subdivision (form/craft/meshtex.py): knurl, hex, leather, wood, carbon, brick,
voronoi, noise, cells, grain, weave, ribs and an image heightmap; triplanar or solid-noise projection, so there is
no UV seam; masks by face pick, box and angle, with depth falloff at their borders and at creases.

The audit (audit()) is computed on the displaced triangles, never assumed:
  - closed: every edge has exactly two triangles; open and non-manifold edges counted
  - oriented: the two triangles of every edge run it in opposite directions; the volume is positive
  - shells: connected pieces
  - self-intersections: pairs of triangles that cross (form/meshcross.py): a hierarchical grid over the triangles'
    boxes finds the candidates, a plane-side test drops most of them, and the segment-triangle test of Moller and
    Trumbore ("Fast, minimum storage ray/triangle intersection", J. Graphics Tools 2(1), 1997) on each of the six
    edges decides. Triangles that share a vertex are not tested against each other, and coplanar overlaps are not
    detected: both are stated in the result. It has a time limit (AUDIT_S); a test cut short says so and the result
    is not called printable.
  - triangle quality: the smallest angle and the share of slivers (an angle under 5 degrees).
A result is "printable" only when it is closed, oriented, has one shell per input shell and no self-intersection.
Closed and oriented are form/mesh_audit.topology(): the same failures, by the same names, that the pipeline's
"Export mesh is closed" check reads (export_check in the result), so the two never disagree.

numpy and scipy; no kernel.
"""
from __future__ import annotations

import math
import time
import zipfile
from pathlib import Path

import numpy as np

from .craft import meshtex

PARAM_DEPTH, PARAM_SCALE = "tex_depth", "tex_scale"
SPEC_KEYS = ("seed", "octaves", "projection", "axis", "center", "direction", "image", "max_edge", "edge_falloff",
             "crease_deg", "groove", "facing", "region", "exclude", "up", "skip_up_deg", "skip_down_deg", "symmetric",
             "blur_px")
SLIVER_DEG = 5.0
AUDIT_S = 240.0                     # seconds the self-intersection test of one audit may take before it says so


class TextureError(ValueError):
    def __init__(self, msg: str, hint: str = ""):
        super().__init__(msg)
        self.hint = hint


def catalogue() -> dict:
    return {"kinds": list(meshtex.KINDS), "aliases": dict(meshtex.ALIASES),
            "projections": ["triplanar", "planar", "cylindrical", "spherical"],
            "masks": {"features": "the design's feature ids (or a bare mesh's regions, picked with pick=[[x, y, z]])",
                      "region": "a box ((x0, y0, z0), (x1, y1, z1)) to texture", "exclude": "boxes left smooth",
                      "skip_up_deg / skip_down_deg": "leave faces within that angle of up / down smooth"},
            "label": meshtex.LABEL}


def spec(kind: str, depth: float, scale: float, **kw) -> meshtex.MeshTexture:
    """A validated MeshTexture from the public arguments (depth: mm, + raises, - presses in)."""
    extra = {k: v for k, v in kw.items() if k in SPEC_KEYS and v is not None}
    for k in ("axis", "center", "up"):
        if k in extra:
            extra[k] = tuple(float(x) for x in extra[k])
    for k in ("region",):
        if k in extra and extra[k]:
            extra[k] = tuple(tuple(float(x) for x in c) for c in extra[k])
    if "exclude" in extra and extra["exclude"]:
        extra["exclude"] = tuple(tuple(tuple(float(x) for x in c) for c in b) for b in extra["exclude"])
    try:
        return meshtex.MeshTexture(kind=kind, amplitude=float(depth), scale=float(scale),
                                   features=tuple(kw.get("features") or ()), **extra).validate()
    except Exception as e:                                   # noqa: BLE001 - RecipeError and friends
        raise TextureError(str(e), getattr(e, "hint", "") or "catalogue() lists the kinds and masks.") from None


# ---- mesh plumbing --------------------------------------------------------------------------------------------------

def read_mesh(path) -> tuple[np.ndarray, np.ndarray, dict]:
    from .recon import mesh as M
    T, info = M.read_triangles(Path(path))
    V, F, _w = M.weld(T)
    return V, F, info


def _edge_keys(F: np.ndarray):
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    S = np.sort(E, axis=1)
    key = S[:, 0].astype(np.int64) * (int(F.max()) + 1 if len(F) else 1) + S[:, 1]
    return E, S, key


def regions(V: np.ndarray, F: np.ndarray, crease_deg: float = 30.0) -> np.ndarray:
    """A region id per triangle: triangles joined across every manifold edge whose dihedral angle is under
    crease_deg (a flood fill on the triangle adjacency graph). A box's six sides are six regions; a smooth scan, one."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n = len(F)
    if not n:
        return np.zeros(0, np.int64)
    _E, _S, key = _edge_keys(F)
    tri = np.tile(np.arange(n), 3)
    order = np.argsort(key, kind="stable")
    k, t = key[order], tri[order]
    _u, inv, cnt = np.unique(k, return_inverse=True, return_counts=True)
    same = np.nonzero((k[1:] == k[:-1]) & (cnt[inv[:-1]] == 2))[0]       # only edges of exactly two triangles join
    a, b = t[same], t[same + 1]
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-18)
    ok = np.einsum("ij,ij->i", fn[a], fn[b]) >= math.cos(math.radians(crease_deg))
    g = coo_matrix((np.ones(int(ok.sum())), (a[ok], b[ok])), shape=(n, n))
    _nc, lab = connected_components(g, directed=False)
    return lab.astype(np.int64)


def pick(V, F, reg, points) -> list[int]:
    """The region under each picked point (the region of the nearest triangle)."""
    from .recon.distance import MeshDistance
    if not points:
        return []
    P = np.asarray(points, float).reshape(-1, 3)
    _d, _q, tri = MeshDistance(V, F).closest(P)
    return sorted({int(reg[int(t)]) for t in tri})


# ---- the audit ----------------------------------------------------------------------------------------------------

def _seg_tri(P0, P1, A, B, C, eps=1e-12):
    """Does segment P0-P1 cross triangle ABC (strictly inside the segment)? Moller-Trumbore (form/meshcross.py)."""
    from .meshcross import _seg_tri as f
    return f(P0, P1, A, B, C, eps)


def self_intersections(V: np.ndarray, F: np.ndarray, limit: int = 2000, deadline: float | None = None,
                       progress=None) -> dict:
    """Pairs of triangles that cross each other (form/meshcross.py: the method and what it does not test). With a
    deadline (time.monotonic()) the test may stop early: "complete" says whether every candidate pair was tested."""
    from .meshcross import crossing
    r = crossing(V, F, deadline=deadline, progress=progress)
    hits = r["pairs"]
    cen = V[F].mean(axis=1) if len(hits) else None
    where = [[round(float(x), 3) for x in (cen[a] + cen[b]) / 2] for a, b in hits[:limit][:12].tolist()]
    out = {"pairs": int(len(hits)), "tested_pairs": r["tested"], "at": where, "complete": r["complete"],
           "method": "hierarchical grid broad phase on triangle boxes; plane-side rejection (Moller 1997); exact "
                     "segment-triangle test (Moller-Trumbore 1997) on every edge",
           "not_tested": "triangles that share a vertex, and coplanar overlaps"}
    if not r["complete"]:
        out["note"] = "the test ran out of time before every candidate pair was tested: absence is not shown"
    return out


def quality(V: np.ndarray, F: np.ndarray) -> dict:
    """Triangle shape: angles in degrees, aspect ratio (longest edge over the shortest altitude x sqrt(3)/2: 1 for
    an equilateral triangle), slivers (an angle under 5 degrees)."""
    if not len(F):
        return {"triangles": 0}
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    a, b, c = np.linalg.norm(B - C, axis=1), np.linalg.norm(C - A, axis=1), np.linalg.norm(A - B, axis=1)
    area2 = np.linalg.norm(np.cross(B - A, C - A), axis=1)

    def ang(x, y, z):
        return np.degrees(np.arccos(np.clip((y * y + z * z - x * x) / np.maximum(2 * y * z, 1e-30), -1, 1)))
    ang_a, ang_b = ang(a, b, c), ang(b, c, a)
    mn = np.minimum(np.minimum(ang_a, ang_b), 180 - ang_a - ang_b)
    mx = np.maximum(np.maximum(ang_a, ang_b), 180 - ang_a - ang_b)
    L = np.maximum(np.maximum(a, b), c)
    alt = area2 / np.maximum(L, 1e-30)
    asp = L / np.maximum(alt, 1e-30) * (math.sqrt(3) / 2)
    e = np.concatenate([a, b, c])
    return {"triangles": int(len(F)), "min_angle_deg": round(float(mn.min()), 3),
            "min_angle_p1_deg": round(float(np.percentile(mn, 1)), 3), "mean_min_angle_deg": round(float(mn.mean()), 3),
            "max_angle_deg": round(float(mx.max()), 3), "aspect_max": round(float(asp.max()), 3),
            "aspect_p99": round(float(np.percentile(asp, 99)), 3), "aspect_mean": round(float(asp.mean()), 4),
            "slivers": int((mn < SLIVER_DEG).sum()), "sliver_share": round(float((mn < SLIVER_DEG).mean()), 6),
            "degenerate": int((area2 <= 1e-14 * max(float(L.max()) ** 2, 1e-30)).sum()),
            "edge_mm": {"min": round(float(e.min()), 5), "mean": round(float(e.mean()), 5), "max": round(float(e.max()), 5)},
            "definitions": "aspect = longest edge / shortest altitude x sqrt(3)/2 (1 = equilateral); a sliver has an "
                           f"angle under {SLIVER_DEG:g} degrees"}


def audit(V: np.ndarray, F: np.ndarray, shells_expected: int | None = None, self_check: bool = True,
          deadline: float | None = None, progress=None) -> dict:
    """What can be said of a triangle mesh before printing it (see the module's doc). Evidence: computed.
    "closed" here is the same definition as the pipeline's "Export mesh is closed" check (form/checks.py,
    form/mesh_audit.CLOSED_FAILURES): no open or non-manifold edge; "oriented": no edge run the same way by both its
    triangles, and a positive volume."""
    t0 = time.perf_counter()
    from .mesh_audit import topology
    topo = topology(V, F, expected_components=shells_expected)      # the export check's own definition
    open_e = int(topo.get("boundary_edges", 0))
    nonman = int(topo.get("edges_with_more_than_two_faces", 0))
    flipped = int(topo.get("inconsistent_winding_edges", 0))
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    vol = float(np.einsum("ij,ij->i", A, np.cross(B, C)).sum() / 6.0) if len(F) else 0.0
    area = float(np.linalg.norm(np.cross(B - A, C - A), axis=1).sum() / 2)
    shells = int(topo.get("components", 0))
    fails = topo["failures"]
    closed = not ({"empty_mesh", "nonfinite_coordinates", "open_boundary", "nonmanifold_edges"} & set(fails))
    oriented = not ({"inconsistent_winding", "nonpositive_component_volume"} & set(fails)) and vol > 0
    _E, _S, key = _edge_keys(F)
    out = {"triangles": int(len(F)), "vertices": int(len(np.unique(F))), "open_edges": open_e,
           "non_manifold_edges": nonman, "misoriented_edges": flipped, "closed": closed, "oriented": oriented,
           "degenerate_faces": int(topo.get("degenerate_faces", 0)), "duplicate_faces": int(topo.get("duplicate_faces", 0)),
           "volume_mm3": round(vol, 3), "area_mm2": round(area, 3), "shells": shells,
           "euler": int(len(np.unique(F)) - len(np.unique(key)) + len(F)), "quality": quality(V, F),
           "export_check": {"failures": fails, "passes": not fails,
                            "same_as": "the pipeline's \"Export mesh is closed\" (form/mesh_audit.CLOSED_FAILURES)"}}
    if self_check:
        out["self_intersections"] = self_intersections(
            V, F, deadline=deadline if deadline is not None else time.monotonic() + AUDIT_S, progress=progress)
    si = (out.get("self_intersections") or {}).get("pairs", 0)
    cut = self_check and not out["self_intersections"].get("complete", True)
    out["printable"] = bool(not fails and closed and oriented and si == 0 and not cut)
    why = []
    if not closed:
        why.append(f"{open_e} open and {nonman} non-manifold edges")
    if not oriented:
        why.append("faces disagree about the outside" if flipped else "the volume is negative (inside out)")
    if si:
        why.append(f"{si} pairs of triangles cross (the texture folds into itself: make it shallower or coarser)")
    if cut:
        why.append("the self-intersection test ran out of time (a coarser texture or a smaller region is quicker)")
    if shells_expected is not None and shells != shells_expected:
        why.append(f"{shells} shells, {shells_expected} before")
    for f, text in (("degenerate_faces", "degenerate triangles"), ("duplicate_faces", "duplicate triangles")):
        if f in fails:
            why.append(f"{out[f]} {text}")
    out["why_not"] = why
    out["evidence"] = "computed on the triangles"
    out["seconds"] = round(time.perf_counter() - t0, 2)
    return out


# ---- writing --------------------------------------------------------------------------------------------------------

def write_3mf(path, V: np.ndarray, F: np.ndarray, name: str = "Form Studio textured mesh") -> None:
    """A 3MF (core specification 1.3: one object, one mesh, millimetres)."""
    vs = "".join(f'<vertex x="{x:.6g}" y="{y:.6g}" z="{z:.6g}"/>' for x, y, z in np.asarray(V, float))
    ts = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in np.asarray(F, np.int64))
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             f'<metadata name="Title">{name}</metadata><resources><object id="1" type="model"><mesh><vertices>{vs}'
             f'</vertices><triangles>{ts}</triangles></mesh></object></resources><build><item objectid="1"/></build></model>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
                   'relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.'
                   '3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.'
                   'openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" '
                   'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", model)


def write(path, V, F, name: str = "Form Studio textured mesh") -> str:
    p = Path(path)
    if p.suffix.lower() == ".3mf":
        write_3mf(p, V, F, name)
    else:
        meshtex.write_stl(p, V, F, name)
    return str(p)


# ---- a texture on a mesh file -----------------------------------------------------------------------------------------

def on_mesh(path, kind: str, depth: float = 0.4, scale: float = 3.0, out: str | None = None,
            pick_points=None, crease_deg: float = 30.0, budget: int = meshtex.EXPORT_BUDGET,
            self_check: bool = True, progress=None, **kw) -> dict:
    """Texture the mesh in `path`. pick_points: [[x, y, z], ...] picks the regions to texture (default: all);
    the regions are the mesh split at creases sharper than crease_deg. out: an .stl or .3mf to write.
    A texture that would need more than `budget` triangles at its resolution is refused with the scale that fits
    (TextureError), never run for an hour. progress(fraction, text): what it is doing, as it goes."""
    t0 = time.perf_counter()
    say = progress or (lambda f, t: None)
    kw.pop("features", None)                            # a bare mesh is picked by point (pick_points)
    say(0.0, "reading the mesh")
    V, F, info = read_mesh(path)
    before = audit(V, F, self_check=False)
    reg = regions(V, F, crease_deg)
    names = np.array([f"r{int(i)}" for i in reg], dtype=object)
    picked = pick(V, F, reg, pick_points) if pick_points else []
    s = spec(kind, depth, scale, features=[f"r{i}" for i in picked], **kw)
    try:
        W, G, _tags, tinfo = meshtex.apply(V, F, names, [s], budget, strict=True, unfold=self_check,
                                           deadline=time.monotonic() + AUDIT_S,
                                           progress=lambda f, t: say(0.05 + 0.6 * f, t))
    except meshtex.TooFine as e:
        k = e.coarsest / max(e.max_edge, 1e-9)
        raise TextureError(f"{e} That is more work than one call should do (it would take many minutes and a very large "
                           "file).", f"Use a coarser texture: scale={float(scale) * k:.3g} (or more), or texture less of "
                           "the mesh (pick=[[x, y, z]] one face, region=, skip_up_deg / skip_down_deg), or max_edge="
                           f"{e.coarsest:.3g} for a coarser mesh at this scale.") from None
    say(0.7, f"auditing {len(G):,} triangles")
    after = audit(W, G, shells_expected=before["shells"], self_check=self_check,
                  progress=lambda f, t: say(0.7 + 0.28 * f, t))
    res = {"input": {"file": Path(path).name, "triangles": int(len(F)), "closed": before["closed"],
                     "shells": before["shells"], "units": info.get("units", "mm (assumed)")},
           "regions": int(reg.max() + 1) if len(reg) else 0, "picked_regions": picked,
           "texture": s.public(), "triangles_out": int(len(G)), "subdivided_to_mm": round(meshtex.default_edge(s), 4),
           "audit": after, "label": meshtex.LABEL.replace("; STEP carries the smooth body", ""),
           **({"coarser": tinfo["coarser"]} if tinfo.get("coarser") else {}),
           **({"unfolded": tinfo["unfolded"]} if tinfo.get("unfolded") else {}),
           **({"unused": "the masks left nothing to texture"} if tinfo.get("unused") else {})}
    if not before["closed"]:
        res["note"] = "The mesh was open before it was textured; a texture cannot close it (scan_check cleanup can)."
    if out:
        res["file"] = write(out, W, G)
    res["seconds"] = round(time.perf_counter() - t0, 2)
    res["headline"] = (f"{kind} {depth:g} mm deep, {scale:g} mm: {len(G):,} triangles, "
                       + ("printable (closed, oriented, no self-intersection)" if after["printable"]
                          else "not printable as is: " + "; ".join(after["why_not"])))
    return res


# ---- a texture on a design (a feature with parameters) -----------------------------------------------------------------

def _method(s: meshtex.MeshTexture) -> str:
    base = meshtex.MeshTexture(s.kind)
    args = []
    for k in SPEC_KEYS + ("features",):
        v, dv = getattr(s, k), getattr(base, k)
        if k in ("features", "axis", "center", "up", "region", "exclude"):
            v, dv = tuple(v or ()), tuple(dv or ())
        if v != dv:
            args.append(f"{k}={list(v) if k == 'features' else v!r}")
    extra = (", " + ", ".join(args)) if args else ""
    return ("def mesh_texture(self, v):\n"
            "    # a texture feature (form/texturing.py): the STEP keeps the smooth body\n"
            "    from form.craft import MeshTexture\n"
            f"    return [MeshTexture({s.kind!r}, amplitude=v[{PARAM_DEPTH!r}], scale=v[{PARAM_SCALE!r}]{extra})]\n")


def current(st, p: dict) -> dict | None:
    """The texture feature the head carries ({kind, depth, scale, ...}) or None."""
    import ast
    src = st.source_text(p) or ""
    if "def mesh_texture" not in src:
        return None
    vals = st.rev(p).get("values") or {}
    out = {"declared": True, "depth": vals.get(PARAM_DEPTH), "scale": vals.get(PARAM_SCALE)}
    try:
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "MeshTexture" and n.args:
                out["kind"] = ast.literal_eval(n.args[0])
                break
    except (SyntaxError, ValueError):
        pass
    return out


def on_design(st, project: str, kind: str = "", depth: float = 0.4, scale: float = 3.0, remove: bool = False,
              expect_head: int | None = None, origin: str = "agent", **kw) -> dict:
    """Put a texture on a design as a feature (a mesh_texture() method and tex_depth, tex_scale parameters), change
    it, or take it out (remove=True). features=[ids] picks faces by feature; region/exclude boxes and the angle mask
    as in spec(). Returns the new head and the texture, and the audit of the textured export mesh when audit=True."""
    from . import edits
    from .studio import StudioError
    p = st.load(project)
    src = st.source_text(p) or ""
    has = "def mesh_texture" in src
    vals = st.rev(p).get("values") or {}
    if remove:
        if not has:
            raise StudioError("This design carries no texture.", "texture(project, kind=...) puts one on it.")
        ops = [{"op": "delete", "def": "mesh_texture"}] + [{"op": "delete", "param": k} for k in (PARAM_DEPTH, PARAM_SCALE)
                                                           if k in vals]
        r = edits.edit(st, p, ops, expect_head=expect_head, note="Texture removed", origin=origin)
        return {"head": r["head"], "texture": None, "headline": "Texture removed: the mesh exports are the smooth body again."}
    if not kind:
        cur = current(st, p)
        return {"texture": cur, "catalogue": catalogue(),
                "headline": (f"{cur.get('kind', 'a texture')}, {cur.get('depth')} mm deep" if cur else "No texture on this design.")}
    s = spec(kind, depth, scale, **kw)
    _preflight(st, p, s, scale)
    lim = max(3.0, abs(float(depth)) * 4)
    ops = [{"op": "replace" if has else "insert", "def": "mesh_texture", "code": _method(s)}]
    for key, label, val, lo, hi, step in ((PARAM_DEPTH, "Texture depth", float(depth), -lim, lim, 0.05),
                                          (PARAM_SCALE, "Texture size", float(scale), 0.2, max(50.0, float(scale) * 4), 0.1)):
        if key in vals:
            ops.append({"op": "set_param", "param": key, "value": val, "min": min(lo, val), "max": max(hi, val)})
        else:
            ops.append({"op": "insert", "param": {"key": key, "label": label, "default": val, "min": min(lo, val),
                                                  "max": max(hi, val), "step": step, "unit": "mm", "group": "texture"}})
    note = f"Texture: {kind}, {depth:g} mm deep, {scale:g} mm"
    r = edits.edit(st, p, ops, expect_head=expect_head, note=note, origin=origin)
    out = {"head": r["head"], "texture": s.public(), "parameters": [PARAM_DEPTH, PARAM_SCALE],
           "label": meshtex.LABEL, "headline": note + " (a feature: the STEP keeps the smooth body; the STL, OBJ, GLB "
                                                    "and the stage carry the texture, and so does a release's 3MF; "
                                                    "texture(out=\"x.3mf\") writes one now)."}
    # the depth as made, measured on the export's textured mesh: the reply reports this, not the request
    try:
        q = st.load(project)
        m = st._k("texture_relief", timeout=900, key=st.keys(q)["geometry"], recipe_id=st.rid(q),
                  values=st.rev(q)["values"], p=q)
    except Exception as e:                                  # noqa: BLE001 - the texture is made; say it was not measured
        m = {"not_measured": f"{type(e).__name__}: {e}"}
    if m:
        out["measured"] = m
        rel = (m.get("relief") or [{}])[-1]
        if rel.get("max_mm") is not None:
            out["headline"] += (f" Measured on the export mesh: {rel['max_mm']:g} mm deepest, {rel['mean_mm']:g} mm "
                                f"mean, {rel['depth_area_pct']:g} % of the textured surface at the full depth.")
            if rel.get("short"):
                out["headline"] += f" Short of the depth: {rel['short']}."
    return out


def design_features(st, p: dict) -> list:
    """The feature ids a texture can pick on the head (its recipe's features)."""
    try:
        return [f.id for f in st.recipe(p).features]
    except Exception:                                        # noqa: BLE001 - no recipe to read: nothing to check against
        return []


def _preflight(st, p: dict, s, scale) -> None:
    """Before the texture becomes a revision: every features= id is a feature of the design, the texture covers some
    of the surface, and it fits the export's triangle budget at its resolution. Each would otherwise be saved and
    reported as applied while the export carries nothing, or a coarser texture than asked."""
    known = design_features(st, p)
    if s.features and known:
        bad = [f for f in s.features if f not in known]
        if bad:
            import difflib
            near = {f: difflib.get_close_matches(f, known, n=1, cutoff=0.5) for f in bad}
            raise TextureError("features: " + ", ".join(f"{f!r}" + (f" (did you mean {near[f][0]!r}?)" if near[f] else "")
                                                         for f in bad) + " is not a feature of this design; nothing was "
                               "changed.", "The design's features: " + ", ".join(known) + ".")
    rev = st.rev(p)
    r = st._k("texture_preflight", timeout=300, key=st.keys(p)["geometry"], recipe_id=st.rid(p), values=rev["values"],
              p=p, texture=s.public())
    if r.get("error"):
        raise TextureError(r["error"], r.get("hint", ""))
    if not r.get("covered"):
        raise TextureError(f"The {s.kind} texture covers no part of the surface with these masks (features, region, "
                           "exclude, skip_up_deg / skip_down_deg); nothing was changed.",
                           "Widen the masks, or leave features= out to texture every face.")
    if r["estimate"] > r["budget"]:
        k = r["coarsest"] / max(r["max_edge"], 1e-9)
        raise TextureError(f"A {s.kind} texture at {r['max_edge']:.2f} mm triangle edges needs about "
                           f"{r['estimate']:,} triangles on this design; the export's limit is {r['budget']:,}. Nothing "
                           "was changed (it would otherwise be coarsened without asking).",
                           f"Use scale={float(scale) * k:.3g} (or more), texture less of it (features=, region=, "
                           f"skip_up_deg), or max_edge={r['coarsest']:.3g} for a coarser mesh at this scale.")


def op_texture_preflight(key, recipe_id, values, texture, tol=0.05):
    """Worker: on the head's view tessellation, how many triangles the texture covers and the export's triangle
    estimate at its resolution (form/craft/meshtex.py estimate), against the export budget."""
    import math as _m
    from . import kernel
    model = kernel._get_near(key, recipe_id, values, tol)
    d = {k: v for k, v in texture.items() if k != "label"}
    s = spec(d.pop("kind"), d.pop("amplitude"), d.pop("scale"), **d)
    P, T, tf, off = [], [], [], 0
    for f in model["faces"]:
        P.append(f["P"])
        T.append(np.asarray(f["T"]) + off)
        tf += [f["feature"]] * len(f["T"])
        off += len(f["P"])
    if not P:
        return {"covered": 0, "estimate": 0, "budget": meshtex.EXPORT_BUDGET, "max_edge": 0.0, "coarsest": 0.0}
    V, F = np.concatenate(P).astype(float), np.concatenate(T).astype(np.int64)
    names, tag = np.unique(np.asarray(tf, dtype=object).astype(str), return_inverse=True)
    cover = np.ones(len(names), bool) if not s.features else np.isin(names, list(s.features))
    cand = meshtex._mask(s, V, F, cover[tag], coarse=True)
    me = meshtex.default_edge(s)
    est = meshtex.estimate(V, F, cand, me) if cand.any() else 0
    budget = meshtex.EXPORT_BUDGET
    return {"covered": int(cand.sum()), "estimate": int(est), "budget": budget, "max_edge": me,
            "coarsest": me * _m.sqrt(max(est, 1) / budget) * 1.05}


def export_audit(st, p: dict, out_dir: Path | None = None, fmt: str = "stl", out: str | None = None) -> dict:
    """The design's textured export mesh (the kernel's tessellation, textured as the STL is), audited; written to
    out (.stl or .3mf), or into out_dir. Runs the texture in the kernel worker (it needs the tessellation)."""
    from .studio import StudioError
    rev = st.rev(p)
    path = str(Path(out).expanduser()) if out else None
    if out_dir and not path:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = str(out_dir / f"{p['id']}-r{p['head']:02d}-textured.{fmt}")
    r = st._k("texture_mesh", timeout=900, key=st.keys(p)["geometry"], recipe_id=st.rid(p), values=rev["values"], p=p,
              out=path)
    if r.get("error"):
        raise StudioError(r["error"], r.get("hint", ""))
    return r


def op_texture_mesh(key, recipe_id, values, out=None, tol=0.05):
    """Worker: the textured export mesh of the head (the STL's triangles), audited; written to `out` when given."""
    from . import kernel
    model = kernel._get_near(key, recipe_id, values, tol)
    tex = kernel._textured(model, meshtex.EXPORT_BUDGET)
    if tex is None:
        return {"error": "This design carries no texture.", "hint": "texture(project, kind=...) puts one on it."}
    V, F, _tags, info = tex
    res = {"triangles": int(len(F)), "texture": info.get("textures"), "audit": audit(V, F),
           **({k: info[k] for k in ("coarser", "unfolded", "not_checked", "relief") if info.get(k)})}
    if out:
        res["file"] = write(out, V, F)
    return res


def op_texture_relief(key, recipe_id, values, tol=0.05):
    """Worker: the head's texture as the export makes it (kernel._textured at the export budget, cached on the model
    so the export reuses it), measured: the depth reached (meshtex.relief), with what was coarsened or damped."""
    from . import kernel
    model = kernel._get_near(key, recipe_id, values, tol)
    tex = kernel._textured(model, meshtex.EXPORT_BUDGET)
    if tex is None:
        return {}
    info = tex[3]
    return {k: info[k] for k in ("relief", "coarser", "unfolded", "not_checked") if info.get(k)}


KERNEL_OPS = {"texture_mesh": op_texture_mesh, "texture_preflight": op_texture_preflight,
              "texture_relief": op_texture_relief}
