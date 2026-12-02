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
  - self-intersections: pairs of triangles that cross, found by a k-d tree over triangle centroids (a pair is a
    candidate when their bounding spheres overlap) and decided exactly by the segment-triangle test of Moller and
    Trumbore ("Fast, minimum storage ray/triangle intersection", J. Graphics Tools 2(1), 1997) on each of the six
    edges. Triangles that share a vertex are not tested against each other, and coplanar overlaps are not detected:
    both are stated in the result.
  - triangle quality: the smallest angle and the share of slivers (an angle under 5 degrees).
A result is "printable" only when it is closed, oriented, has one shell per input shell and no self-intersection.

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
SELF_CHECK_MAX = 3_000_000          # triangles: above this the self-intersection test runs on a stated sample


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
    """Does segment P0-P1 cross triangle ABC (strictly inside the segment)? Moller-Trumbore, vectorised."""
    D = P1 - P0
    e1, e2 = B - A, C - A
    h = np.cross(D, e2)
    a = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(a) > eps
    f = np.where(ok, 1.0 / np.where(ok, a, 1.0), 0.0)
    s = P0 - A
    u = f * np.einsum("ij,ij->i", s, h)
    q = np.cross(s, e1)
    v = f * np.einsum("ij,ij->i", D, q)
    t = f * np.einsum("ij,ij->i", e2, q)
    tol = 1e-9
    return ok & (u > tol) & (v > tol) & (u + v < 1 - tol) & (t > tol) & (t < 1 - tol)


def self_intersections(V: np.ndarray, F: np.ndarray, limit: int = 2000) -> dict:
    """Pairs of triangles that cross each other (see the module's doc for the method and what it does not test)."""
    from scipy.spatial import cKDTree
    n = len(F)
    sample = None
    idx = np.arange(n)
    if n > SELF_CHECK_MAX:
        rng = np.random.default_rng(0)
        idx = np.sort(rng.choice(n, SELF_CHECK_MAX, replace=False))
        sample = SELF_CHECK_MAX
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    cen = (A + B + C) / 3
    rad = np.sqrt(np.max(np.stack([((A - cen) ** 2).sum(1), ((B - cen) ** 2).sum(1), ((C - cen) ** 2).sum(1)]), 0))
    tree = cKDTree(cen)
    r99 = float(np.percentile(rad, 99)) if n else 0.0
    pairs = tree.query_pairs(2 * r99 + 1e-9, output_type="ndarray") if n else np.zeros((0, 2), int)
    big = np.nonzero(rad > r99)[0]
    extra = []
    for i in big:                                            # the few long triangles, each with its own reach
        js = tree.query_ball_point(cen[i], float(rad[i] + r99) + 1e-9)
        extra.extend((min(i, j), max(i, j)) for j in js if j != i)
    if extra:
        pairs = np.unique(np.vstack([pairs, np.asarray(extra, np.int64)]), axis=0) if len(pairs) else np.unique(np.asarray(extra, np.int64), axis=0)
    if sample is not None and len(pairs):
        inset = np.zeros(n, bool)
        inset[idx] = True
        pairs = pairs[inset[pairs[:, 0]]]
    tested = 0
    hits = []
    if len(pairs):
        i, j = pairs[:, 0], pairs[:, 1]
        d = np.linalg.norm(cen[i] - cen[j], axis=1)
        keep = d <= rad[i] + rad[j] + 1e-9
        i, j = i[keep], j[keep]
        share = np.zeros(len(i), bool)
        for a in range(3):
            for b in range(3):
                share |= F[i, a] == F[j, b]
        i, j = i[~share], j[~share]
        tested = int(len(i))
        for s in range(0, len(i), 400_000):
            ii, jj = i[s:s + 400_000], j[s:s + 400_000]
            hit = np.zeros(len(ii), bool)
            for (u, w) in ((0, 1), (1, 2), (2, 0)):
                hit |= _seg_tri(V[F[ii, u]], V[F[ii, w]], A[jj], B[jj], C[jj])
                hit |= _seg_tri(V[F[jj, u]], V[F[jj, w]], A[ii], B[ii], C[ii])
            if hit.any():
                hits.extend(zip(ii[hit].tolist(), jj[hit].tolist()))
    where = [[round(float(x), 3) for x in (cen[a] + cen[b]) / 2] for a, b in hits[:limit][:12]]
    return {"pairs": len(hits), "tested_pairs": tested, "at": where,
            **({"sampled_triangles": sample} if sample else {}),
            "method": "k-d tree broad phase; exact segment-triangle test (Moller-Trumbore 1997) on every edge",
            "not_tested": "triangles that share a vertex, and coplanar overlaps"}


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


def audit(V: np.ndarray, F: np.ndarray, shells_expected: int | None = None, self_check: bool = True) -> dict:
    """What can be said of a triangle mesh before printing it (see the module's doc). Evidence: computed."""
    t0 = time.perf_counter()
    from .meshclose import components
    E, S, key = _edge_keys(F)
    uk, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    open_e = int((cnt == 1).sum())
    nonman = int((cnt > 2).sum())
    # orientation: an edge of two triangles must appear once as (a, b) and once as (b, a)
    fwd = (E[:, 0] < E[:, 1]).astype(np.int64)
    s = np.bincount(inv, weights=fwd, minlength=len(uk))
    flipped = int(((cnt == 2) & (s != 1)).sum())
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    vol = float(np.einsum("ij,ij->i", A, np.cross(B, C)).sum() / 6.0)
    area = float(np.linalg.norm(np.cross(B - A, C - A), axis=1).sum() / 2)
    shells = int(components(F).max() + 1) if len(F) else 0
    closed = open_e == 0 and nonman == 0
    oriented = flipped == 0 and vol > 0
    out = {"triangles": int(len(F)), "vertices": int(len(np.unique(F))), "open_edges": open_e,
           "non_manifold_edges": nonman, "misoriented_edges": flipped, "closed": closed, "oriented": oriented,
           "volume_mm3": round(vol, 3), "area_mm2": round(area, 3), "shells": shells,
           "euler": int(len(np.unique(F)) - len(uk) + len(F)), "quality": quality(V, F)}
    if self_check:
        out["self_intersections"] = self_intersections(V, F)
    si = (out.get("self_intersections") or {}).get("pairs", 0)
    out["printable"] = bool(closed and oriented and si == 0 and (shells_expected is None or shells == shells_expected))
    why = []
    if not closed:
        why.append(f"{open_e} open and {nonman} non-manifold edges")
    if not oriented:
        why.append("faces disagree about the outside" if flipped else "the volume is negative (inside out)")
    if si:
        why.append(f"{si} pairs of triangles cross (the texture folds into itself: make it shallower or coarser)")
    if shells_expected is not None and shells != shells_expected:
        why.append(f"{shells} shells, {shells_expected} before")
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
            self_check: bool = True, **kw) -> dict:
    """Texture the mesh in `path`. pick_points: [[x, y, z], ...] picks the regions to texture (default: all);
    the regions are the mesh split at creases sharper than crease_deg. out: an .stl or .3mf to write."""
    t0 = time.perf_counter()
    kw.pop("features", None)                            # a bare mesh is picked by point (pick_points)
    V, F, info = read_mesh(path)
    before = audit(V, F, self_check=False)
    reg = regions(V, F, crease_deg)
    names = np.array([f"r{int(i)}" for i in reg], dtype=object)
    picked = pick(V, F, reg, pick_points) if pick_points else []
    s = spec(kind, depth, scale, features=[f"r{i}" for i in picked], **kw)
    W, G, _tags, tinfo = meshtex.apply(V, F, names, [s], budget)
    after = audit(W, G, shells_expected=before["shells"], self_check=self_check)
    res = {"input": {"file": Path(path).name, "triangles": int(len(F)), "closed": before["closed"],
                     "shells": before["shells"], "units": info.get("units", "mm (assumed)")},
           "regions": int(reg.max() + 1) if len(reg) else 0, "picked_regions": picked,
           "texture": s.public(), "triangles_out": int(len(G)), "subdivided_to_mm": round(meshtex.default_edge(s), 4),
           "audit": after, "label": meshtex.LABEL.replace("; STEP carries the smooth body", ""),
           **({"coarser": tinfo["coarser"]} if tinfo.get("coarser") else {}),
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
           "label": meshtex.LABEL, "headline": note + " (a feature: the STEP keeps the smooth body; STL, 3MF, OBJ, GLB "
                                                    "and the stage carry the texture)."}
    return out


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
           **({"coarser": info["coarser"]} if info.get("coarser") else {})}
    if out:
        res["file"] = write(out, V, F)
    return res


KERNEL_OPS = {"texture_mesh": op_texture_mesh}
