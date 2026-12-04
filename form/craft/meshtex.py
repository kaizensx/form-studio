"""Mesh textures: fine surface displacement for STL, GLB and renders, with numpy only (no kernel needed).

A design declares them; Form Studio applies them to the triangle mesh it exports and draws, never to the CAD solid:

    from form.craft import MeshTexture
    class Design(Recipe):
        def mesh_texture(self, v):
            return [MeshTexture("cells", amplitude=0.35, scale=4.0, features=["shell"])]

Every export and view of such a design carries LABEL ("mesh texture; STEP carries the smooth body"). The STEP is the
smooth B-rep; the STL, OBJ, GLB and the renders are the textured mesh.

How it works:
  1. the solid's tessellation (one mesh, edges shared between faces, every triangle tagged with its feature) is welded;
  2. edges longer than max_edge inside the textured features are split (watertight, decided per edge) until the mesh
     is fine enough to carry the pattern, up to a triangle budget;
  3. each vertex moves along its normal by amplitude x pattern(x) x weight, where the weight fades to 0 within
     edge_falloff of the region's border and of sharp creases, so seams stay closed and edges stay crisp.

Kinds (pattern values in 0..1, 1 = full amplitude):
  noise      fractal value noise (sand-cast, stone)            scale = wavelength
  cells      raised Voronoi tiles with grooves (pebble, carbon-like, reptile)   scale = cell size
  grain      leather grain: fine cells broken by noise          scale = grain size
  hex        hexagon tiles, projected triplanar                 scale = tile size
  weave      2x2 twill of rounded tows (a carbon-fibre look), triplanar   scale = tow width
  knurl      diamond knurl around `axis`                        scale = pitch
  ribs       ribs along `axis` (rings) or around it (flutes: direction="around")   scale = pitch
  heightmap  a grayscale image (PNG/JPEG path in `image`), projection triplanar | planar | cylindrical | spherical
  wood       growth rings about `axis` bent by noise, with fine fibres along it      scale = ring spacing
  brick      running-bond bricks (2 x scale long, scale high), mortar grooves, triplanar   scale = course height
  leather    leather grain: soft cells over two octaves of noise                 scale = grain size
  voronoi    alias of cells                                                       scale = cell size
  carbon     alias of weave                                                       scale = tow width

Projection is UV-free. noise, cells, grain, voronoi, leather and wood are solid (3D) patterns, so they have no seam
anywhere; hex, weave, carbon, brick and a triplanar heightmap blend three planar projections by |n|^4 (Geiss,
"Generating Complex Procedural Terrains Using the GPU", GPU Gems 3, ch. 1, 2007), so a curved face carries no seam
either. Knurl and flutes round the number of repeats about the axis to a whole number, so they close.

Masks: `features` (a face pick by the design's features, or by the regions of a bare mesh, form/texturing.py),
boxes (`region`, `exclude`), and the angle mask: `skip_up_deg` / `skip_down_deg` leave smooth the triangles whose
normal is within that angle of +`up` / -`up` (a print's top skin and its underside), with the same edge falloff.
`symmetric=True` displaces by amplitude x (2h - 1): mid-grey stays on the surface, so the volume is about kept.
Adaptive subdivision: edges are split to `max_edge` (default scale / 4; a heightmap: two texels at its scale).
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

LABEL = "mesh texture; STEP carries the smooth body"
KINDS = ("noise", "cells", "grain", "hex", "weave", "knurl", "ribs", "heightmap", "wood", "brick", "leather", "voronoi",
         "carbon")
ALIASES = {"voronoi": "cells", "carbon": "weave"}
EXPORT_BUDGET = 2_400_000          # triangles in an exported textured mesh
VIEW_BUDGET = 700_000              # triangles in the viewer / renders


@dataclass
class MeshTexture:
    kind: str
    amplitude: float = 0.3                       # mm along the normal; negative presses into the surface
    scale: float = 4.0                           # mm: cell size, wavelength or pitch
    features: tuple = ()                         # feature ids it covers; () = every feature
    seed: int = 0
    octaves: int = 3
    projection: str = "triplanar"                # heightmap / hex: planar | cylindrical | spherical | triplanar
    axis: tuple = (0.0, 0.0, 1.0)
    center: tuple = (0.0, 0.0, 0.0)
    direction: str = "along"                     # ribs: "along" the axis (rings) or "around" it (flutes)
    image: str = ""
    max_edge: float | None = None                # triangle edge before displacing (default scale / 4)
    edge_falloff: float = 1.5                    # mm over which it fades out at borders and creases
    crease_deg: float = 35.0
    groove: float = 0.18                         # cells / hex: groove width as a fraction of the cell
    facing: str = "any"                          # "out": only triangles facing away from the region's centre (a
                                                 # shell's outside, not its inside)
    extra: dict = field(default_factory=dict)
    region: tuple = ()                           # ((x0, y0, z0), (x1, y1, z1)): only triangles whose centre is in
                                                 # this box (a grip band on one lofted face, a stripe); fades out at
                                                 # the box's border like at a feature border
    exclude: tuple = ()                          # boxes ((lo, hi), ...) left smooth (a logo field, a seal face)
    up: tuple = (0.0, 0.0, 1.0)                  # the angle mask's up direction (the print's Z)
    skip_up_deg: float = 0.0                     # leave smooth triangles facing within this angle of +up (0: off)
    skip_down_deg: float = 0.0                   # leave smooth triangles facing within this angle of -up (0: off)
    symmetric: bool = False                      # displace by amplitude x (2h - 1): mid-grey stays on the surface
    blur_px: float = 0.0                         # heightmap: Gaussian blur of the image before sampling, in pixels

    def validate(self) -> "MeshTexture":
        from ._common import need, num
        need(self.kind in KINDS, f"MeshTexture: unknown kind {self.kind!r}", "Use one of: " + ", ".join(KINDS), ["kind"])
        num(self.amplitude, "amplitude", lo=-5, hi=5)
        num(self.scale, "scale", lo=0.2, hi=500)
        need(abs(self.amplitude) < self.scale * 2, "MeshTexture: amplitude is larger than twice the scale",
             "Make the texture shallower or larger.", ["amplitude", "scale"])
        if self.kind == "heightmap":
            need(bool(self.image) and Path(self.image).is_file(), f"MeshTexture: heightmap image not found: {self.image!r}",
                 "Give the absolute path of a grayscale PNG or JPEG.", ["image"])
        num(self.skip_up_deg, "skip_up_deg", lo=0, hi=90)
        num(self.skip_down_deg, "skip_down_deg", lo=0, hi=90)
        num(self.blur_px, "blur_px", lo=0, hi=50)
        self.features = tuple(self.features or ())
        boxes = ([self.region] if self.region else []) + list(self.exclude or ())
        for b in boxes:
            try:
                lo, hi = [tuple(float(x) for x in p) for p in b]
                ok = len(lo) == 3 and len(hi) == 3 and all(a < c for a, c in zip(lo, hi))
            except (TypeError, ValueError):
                ok = False
            need(ok, f"MeshTexture: a region must be ((x0, y0, z0), (x1, y1, z1)) with x0 < x1 ... (got {b!r})",
                 "Give the box's low and high corners in mm, in the design's coordinates.", ["region"])
        self.region = tuple(tuple(map(float, p)) for p in self.region) if self.region else ()
        self.exclude = tuple(tuple(tuple(map(float, p)) for p in b) for b in (self.exclude or ()))
        return self

    def public(self) -> dict:
        d = asdict(self)
        d["features"] = list(self.features)
        d["label"] = LABEL
        return d


# ---- mesh plumbing ----------------------------------------------------------------------------------------------

def weld(P: np.ndarray, T: np.ndarray, tol: float = 1e-4):
    q = np.round(P / tol).astype(np.int64)
    _, idx, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    F = inv[T]
    keep = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])
    return P[idx].astype(np.float64), F, keep


def face_normals(V, F):
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    return n


def vertex_normals(V, F):
    fn = face_normals(V, F)
    vn = np.zeros_like(V)
    for i in range(3):
        np.add.at(vn, F[:, i], fn)
    ln = np.linalg.norm(vn, axis=1, keepdims=True)
    ln[ln == 0] = 1
    return vn / ln


def _edges(F):
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    return np.sort(E, axis=1)


class TooFine(ValueError):
    """The texture needs more triangles than the budget allows at its resolution (est: the estimate)."""

    def __init__(self, msg: str, est: int, budget: int, max_edge: float, coarsest: float):
        super().__init__(msg)
        self.est, self.budget, self.max_edge, self.coarsest = est, budget, max_edge, coarsest


def estimate(V, F, active, max_edge: float) -> int:
    """Triangles the mesh will have once the active area is split to max_edge: the inactive triangles as they are,
    the active area in near-equilateral triangles of side max_edge (what split and flip tend to), with a margin
    of 1.5 for the ones that come out smaller."""
    A = np.linalg.norm(face_normals(V, F[active]), axis=1).sum() / 2 if np.any(active) else 0.0
    per = math.sqrt(3) / 4 * max_edge * max_edge
    return int(np.count_nonzero(~active) + max(np.count_nonzero(active), 1.5 * A / max(per, 1e-12)))


def flip_flat(V, F, tag, active, rounds: int = 3, flat_deg: float = 1.0, zone=None):
    """Lawson edge flips (to the Delaunay criterion: the two angles opposite an edge sum to over 180 degrees) between
    two active triangles of the same feature that lie flat to within flat_deg, an independent set per round (each
    triangle flips at most one edge). Flat pairs only, so the surface does not move; a flip never makes an edge that
    exists already, and both new triangles keep the pair's facing, so the mesh stays closed and oriented. Splitting a
    CAD tessellation's long slivers at their midpoints keeps them slivers; flipping turns them into near-equilateral
    triangles, fewer and better (form/procmesh.py does the same inside B-rep faces). zone (default: active): the
    triangles that may flip; a pair flips only when both are active or both are not, so a mask's border stays."""
    nv = len(V)
    cosf = math.cos(math.radians(flat_deg))
    total = 0
    for _ in range(rounds):
        idx = np.nonzero(active if zone is None else zone)[0]
        if len(idx) < 2:
            break
        G = F[idx]
        m = len(idx)
        src = G.T.reshape(-1)                               # half-edge h = side * m + local triangle
        dst = G[:, [1, 2, 0]].T.reshape(-1)
        opp = G[:, [2, 0, 1]].T.reshape(-1)
        key = np.minimum(src, dst).astype(np.int64) * nv + np.maximum(src, dst)
        order = np.argsort(key, kind="stable")
        ks = key[order]
        same = ks[1:] == ks[:-1]
        k = np.nonzero(same)[0]
        lone = np.ones(len(k), bool)                          # exactly two half-edges on the edge
        lone &= ~np.r_[False, same][k]
        lone &= ~np.r_[same, False][k + 1]
        k = k[lone]
        h1, h2 = order[k], order[k + 1]
        t1, t2 = h1 % m, h2 % m
        a, b, c, d = src[h1], dst[h1], opp[h1], opp[h2]
        ok = ((dst[h2] == a) & (src[h2] == b) & (tag[idx[t1]] == tag[idx[t2]]) & (active[idx[t1]] == active[idx[t2]])
              & (c != d))
        h1, t1, t2, a, b, c, d = h1[ok], t1[ok], t2[ok], a[ok], b[ok], c[ok], d[ok]
        if not len(t1):
            break

        def ang(p, u, w):
            x, y = V[u] - V[p], V[w] - V[p]
            cs = np.einsum("ij,ij->i", x, y) / np.maximum(np.linalg.norm(x, axis=1) * np.linalg.norm(y, axis=1), 1e-30)
            return np.arccos(np.clip(cs, -1, 1))
        gain = ang(c, a, b) + ang(d, a, b) - math.pi
        n1 = np.cross(V[b] - V[a], V[c] - V[a])
        n2 = np.cross(V[a] - V[b], V[d] - V[b])
        l1, l2 = np.linalg.norm(n1, axis=1), np.linalg.norm(n2, axis=1)
        flat = np.einsum("ij,ij->i", n1, n2) > cosf * l1 * l2
        ok = (gain > 1e-4) & flat & (l1 > 0) & (l2 > 0)
        # the new edge c-d must not exist already
        ku = np.unique(ks)
        kcd = np.minimum(c, d).astype(np.int64) * nv + np.maximum(c, d)
        pos = np.minimum(np.searchsorted(ku, kcd), len(ku) - 1)
        ok &= ku[pos] != kcd
        # both new triangles (c, a, d) and (c, d, b) face the way the pair did
        nref = n1 + n2
        ok &= np.einsum("ij,ij->i", np.cross(V[a] - V[c], V[d] - V[c]), nref) > 0
        ok &= np.einsum("ij,ij->i", np.cross(V[d] - V[c], V[b] - V[c]), nref) > 0
        sel = np.nonzero(ok)[0]
        if not len(sel):
            break
        g = gain[sel] + sel * 1e-12                           # distinct, so each triangle has one best edge
        best = np.full(m, -np.inf)
        np.maximum.at(best, t1[sel], g)
        np.maximum.at(best, t2[sel], g)
        pick = sel[(g >= best[t1[sel]]) & (g >= best[t2[sel]])]
        use = np.bincount(np.r_[t1[pick], t2[pick]], minlength=m)
        pick = pick[(use[t1[pick]] == 1) & (use[t2[pick]] == 1)]
        if not len(pick):
            break
        F = F.copy()
        F[idx[t1[pick]]] = np.stack([c[pick], a[pick], d[pick]], 1)
        F[idx[t2[pick]]] = np.stack([c[pick], d[pick], b[pick]], 1)
        total += len(pick)
    return F, total


FLIP_DEG = 8.0      # split_long_edges flips pairs bent by up to this: a CAD tessellation of a curved face steps by a
                    # few degrees between its strips (about 6 at 0.02 mm on a 15 mm radius), so a 1 degree limit left
                    # a cylinder's long axial slivers as slivers; they fold through each other once a steep texture
                    # moves them, and the unfolding then flattened a 0.6 mm hex to 0.15 mm. A flip within one feature
                    # bent this little moves the surface by about the tessellation's own chord error.


def split_long_edges(V, F, tag, active, max_edge: float, budget: int, flips: bool = True):
    """Split every edge longer than max_edge that borders an active triangle (midpoint), repeatedly, keeping the mesh
    watertight (the decision is per edge, so both neighbours split it the same way). tag and active ride along with
    each child triangle. Between rounds, flat active pairs are flipped to the Delaunay criterion (flip_flat), so long
    slivers become well-shaped triangles instead of many thinner slivers. Stops before a round that would pass the
    triangle budget. Returns V, F, tag, active, reached (bool)."""
    for _ in range(80):
        n = len(F)
        E = _edges(F)
        key = E[:, 0].astype(np.int64) * len(V) + E[:, 1]
        uk, inv = np.unique(key, return_inverse=True)
        ea, eb = uk // len(V), uk % len(V)
        L = np.linalg.norm(V[ea] - V[eb], axis=1)
        # longest-edge bisection (Rivara): each active triangle whose longest edge is over max_edge has that edge
        # split (its neighbour across it too, to stay conforming). Splitting every long edge at once instead keeps a
        # CAD tessellation's long thin strips thin: their short edges are halved again and again into fans of slivers
        # (0.004 mm wide on a textured cylinder) that fold through each other once the texture moves them.
        Lt = L[inv].reshape(3, n).T
        k = np.argmax(Lt, axis=1)
        want = active & (Lt[np.arange(n), k] > max_edge)
        split = np.zeros(len(uk), dtype=bool)
        split[inv.reshape(3, n).T[np.arange(n), k][want]] = True
        if not split.any():
            if flips:
                F, _n = flip_flat(V, F, tag, active, flat_deg=FLIP_DEG, zone=_near(F, active, len(V)))
            return V, F, tag, active, True
        # each split edge adds one triangle to each triangle it borders: exactly the incidences
        est = n + int(np.bincount(inv, minlength=len(uk))[split].sum())
        if est > budget:
            return V, F, tag, active, False
        mid_id = -np.ones(len(uk), dtype=np.int64)
        mid_id[split] = len(V) + np.arange(split.sum())
        V = np.concatenate([V, (V[ea[split]] + V[eb[split]]) / 2])
        m = mid_id[inv].reshape(3, n).T                           # per triangle: midpoint of e0 (v0v1), e1 (v1v2), e2 (v2v0)
        code = (m[:, 0] >= 0) * 1 + (m[:, 1] >= 0) * 2 + (m[:, 2] >= 0) * 4
        v0, v1, v2 = F[:, 0], F[:, 1], F[:, 2]
        m0, m1, m2 = m[:, 0], m[:, 1], m[:, 2]
        out, otag, oact = [], [], []

        def add(sel, *tris):
            for t in tris:
                out.append(np.stack([x[sel] for x in t], axis=1))
                otag.append(tag[sel])
                oact.append(active[sel])

        s = code == 0; add(s, (v0, v1, v2))
        s = code == 1; add(s, (v0, m0, v2), (m0, v1, v2))
        s = code == 2; add(s, (v0, v1, m1), (v0, m1, v2))
        s = code == 4; add(s, (v0, v1, m2), (m2, v1, v2))
        s = code == 3; add(s, (m0, v1, m1), (v0, m0, m1), (v0, m1, v2))
        s = code == 6; add(s, (m1, v2, m2), (v0, v1, m1), (v0, m1, m2))
        s = code == 5; add(s, (v0, m0, m2), (m0, v1, v2), (m0, v2, m2))
        s = code == 7; add(s, (v0, m0, m2), (m0, v1, m1), (m2, m1, v2), (m0, m1, m2))
        F = np.concatenate(out).astype(np.int64)
        tag, active = np.concatenate(otag), np.concatenate(oact)
        if flips:
            F, _n = flip_flat(V, F, tag, active, flat_deg=FLIP_DEG, zone=_near(F, active, len(V)))
    return V, F, tag, active, True


def _near(F, active, nv: int) -> np.ndarray:
    """The active triangles and those touching them: the textured area and the ring that was split along its border
    (the coarse side's split triangles are slivers until they flip too)."""
    on = np.zeros(nv, bool)
    on[F[active].reshape(-1)] = True
    return on[F].any(axis=1)


# ---- patterns -----------------------------------------------------------------------------------------------------

def _hash(ix, iy, iz, seed):
    h = (ix.astype(np.int64) * 73856093) ^ (iy.astype(np.int64) * 19349663) ^ (iz.astype(np.int64) * 83492791) \
        ^ np.int64(seed * 2654435761 % (1 << 31))
    h = h.astype(np.uint64)
    h ^= h >> np.uint64(13)
    h *= np.uint64(0x5BD1E995)
    h ^= h >> np.uint64(15)
    return (h & np.uint64(0xFFFFFF)).astype(np.float64) / float(0xFFFFFF)


def value_noise(X, seed=0):
    i = np.floor(X).astype(np.int64)
    f = X - i
    u = f * f * (3 - 2 * f)
    out = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (u[:, 0] if dx else 1 - u[:, 0]) * (u[:, 1] if dy else 1 - u[:, 1]) * (u[:, 2] if dz else 1 - u[:, 2])
                out = out + w * _hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return out


def fbm(X, octaves=3, seed=0):
    tot, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        tot = tot + amp * value_noise(X * (2 ** o), seed + 17 * o)
        norm += amp
        amp *= 0.5
    return tot / norm


def worley(X, seed=0):
    """F1 and F2 distances (in cell units) to jittered feature points, one per unit cell."""
    i = np.floor(X).astype(np.int64)
    F1 = np.full(len(X), 9.0)
    F2 = np.full(len(X), 9.0)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                c = i + np.array([dx, dy, dz])
                fp = c + np.stack([_hash(c[:, 0], c[:, 1], c[:, 2], seed + k) * 0.8 + 0.1 for k in (1, 2, 3)], axis=1)
                d = np.linalg.norm(X - fp, axis=1)
                F2 = np.where(d < F1, F1, np.minimum(F2, d))
                F1 = np.minimum(F1, d)
    return F1, F2


def _smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def _hex_height(u, v, s, groove):
    """Plateau hex tiles of size s (flat to flat) with grooves; 1 on a tile, 0 in the groove."""
    a, b = u / s, v / s
    r3 = math.sqrt(3)
    # two candidate lattices; nearest hex centre
    gx, gy = a, b / (r3 / 2)
    cands = []
    for ox, oy in ((0, 0), (0.5, 1)):
        ry = np.round((gy - oy) / 2) * 2 + oy
        rx = np.round(gx - ox) + ox
        cands.append(np.stack([rx, ry * (r3 / 2)], 1))
    pts = np.stack([a, b], 1)
    d0 = np.linalg.norm(pts - cands[0], axis=1)
    d1 = np.linalg.norm(pts - cands[1], axis=1)
    c = np.where((d0 <= d1)[:, None], cands[0], cands[1])
    p = np.abs(pts - c)
    hexd = np.maximum(p[:, 0] * 1.0, p[:, 0] * 0.5 + p[:, 1] * (r3 / 2))   # 0.5 at the tile edge (flat to flat = 1)
    return _smooth((0.5 - hexd) / max(groove, 1e-3))


def _weave_height(u, v, s):
    """2x2 twill: tows s wide, each passing over two and under two; rounded tow cross-section."""
    a, b = u / s, v / s
    cu, cv = np.floor(a), np.floor(b)
    fu, fv = a - cu, b - cv
    over_u = (np.floor((cu + cv) / 2) % 2) == 0             # which direction's tow is on top in this cell
    prof = lambda t: np.sqrt(np.clip(np.sin(np.pi * t), 0, 1))
    top = np.where(over_u, prof(fv), prof(fu))
    return 0.25 + 0.75 * top


def _frame(axis, center):
    ax = np.asarray(axis, float)
    ax = ax / (np.linalg.norm(ax) or 1)
    ref = np.array([1.0, 0, 0]) if abs(ax[0]) < 0.9 else np.array([0, 1.0, 0])
    e1 = np.cross(ax, ref)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(ax, e1)
    return ax, e1, e2, np.asarray(center, float)


def _brick_height(u, v, s, groove):
    """Running bond: bricks 2s long and s high, every other course shifted by s; mortar grooves groove x s wide with
    a bevel (1 on a brick, 0 in the mortar)."""
    row = np.floor(v / s)
    fv = v / s - row
    fu = (u / (2 * s) + 0.5 * (row % 2)) % 1.0
    du = np.minimum(fu, 1 - fu) * 2 * s                 # mm to the nearest head joint
    dv = np.minimum(fv, 1 - fv) * s                     # mm to the nearest bed joint
    d = np.minimum(du, dv) / (max(groove, 1e-3) * s)
    return _smooth((d - 0.5) * 2.0)


def _triplanar(fn, V, N, *a):
    """fn(u, v, ...) projected along x, y and z, blended by |n|^4 (Geiss 2007): no seam on a curved face."""
    w = np.abs(N) ** 4
    w /= w.sum(1, keepdims=True) + 1e-12
    return (w[:, 0] * fn(V[:, 1], V[:, 2], *a) + w[:, 1] * fn(V[:, 0], V[:, 2], *a)
            + w[:, 2] * fn(V[:, 0], V[:, 1], *a))


def _whole(period: float, circumference: float) -> float:
    """The period nearest `period` that fits a whole number of times round `circumference` (a repeat that closes)."""
    if circumference <= 0 or period <= 0:
        return period
    return circumference / max(1, round(circumference / period))


_IMAGES: dict = {}


def _image(path: str, blur_px: float = 0.0) -> np.ndarray:
    key = (str(path), float(blur_px))
    if key not in _IMAGES:
        from PIL import Image, ImageFilter
        im = Image.open(path).convert("L")
        if blur_px > 0:
            im = im.filter(ImageFilter.GaussianBlur(radius=float(blur_px)))
        _IMAGES.clear()
        _IMAGES[key] = np.asarray(im, dtype=np.float64) / 255.0
    return _IMAGES[key]


def _bilinear(img, u, v):
    H, W = img.shape
    x, y = (u % 1.0) * (W - 1), (1 - (v % 1.0)) * (H - 1)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    x1, y1 = np.minimum(x0 + 1, W - 1), np.minimum(y0 + 1, H - 1)
    fx, fy = x - x0, y - y0
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x1] * fx * (1 - fy) + img[y1, x0] * (1 - fx) * fy
            + img[y1, x1] * fx * fy)


def default_edge(spec: MeshTexture) -> float:
    """The edge length the mesh is split to before displacing: a quarter of the pattern's period, or for an image
    two texels at its scale, never under 0.08 mm."""
    if spec.max_edge:
        return float(spec.max_edge)
    if spec.kind == "heightmap" and spec.image and Path(spec.image).is_file():
        img = _image(spec.image, spec.blur_px)
        return max(2.0 * float(spec.scale) / max(min(img.shape), 1), 0.08)
    return max(float(spec.scale) / 4.0, 0.08)


def pattern(spec: MeshTexture, V, N):
    h = _pattern(spec, V, N)
    return 2.0 * h - 1.0 if spec.symmetric else h


def tile_projection(spec: MeshTexture, rad=None) -> str:
    """How a tiled pattern (hex, brick, weave) is laid on the surface: as asked (cylindrical, planar), or for
    "triplanar" on a surface that is a cylinder about the texture's axis (every point within 4 % of one radius)
    cylindrical, because three planar projections blended round a cylinder overlay three lattices at 45 degrees and
    average a tile's full depth away (a 0.6 mm hex measured 0.16 mm mean relief that way)."""
    if spec.projection in ("cylindrical", "planar"):
        return spec.projection
    if spec.projection == "triplanar" and rad is not None and len(rad):
        m = float(np.median(rad))
        if m > 1e-6 and float(np.percentile(np.abs(rad - m), 98)) <= 0.04 * m:
            return "cylindrical"
    return "triplanar"


def _pattern(spec: MeshTexture, V, N):
    s = float(spec.scale)
    kind = ALIASES.get(spec.kind, spec.kind)
    if kind == "noise":
        return _smooth((fbm(V / s, spec.octaves, spec.seed) - 0.25) / 0.5)
    if kind == "leather":
        F1, F2 = worley(V / (s * 0.8), spec.seed)
        cell = _smooth((F2 - F1) / max(spec.groove * 2.6, 1e-3))
        return 0.55 * cell + 0.30 * fbm(V / (s * 0.35), 2, spec.seed + 9) + 0.15 * fbm(V / (s * 3.0), 2, spec.seed + 3)
    if kind in ("cells", "grain"):
        F1, F2 = worley(V / s, spec.seed)
        h = _smooth((F2 - F1) / max(spec.groove * 2, 1e-3))
        if kind == "grain":
            h = 0.65 * h + 0.35 * fbm(V / (s * 0.45), 2, spec.seed + 5)
        return h
    ax, e1, e2, c = _frame(spec.axis, spec.center)
    R = V - c
    z = R @ ax
    rad = np.hypot(R @ e1, R @ e2)
    th = np.arctan2(R @ e2, R @ e1)
    if kind in ("hex", "weave", "brick"):
        fn2 = (_hex_height if kind == "hex" else _brick_height if kind == "brick"
               else (lambda a, b, s_, g: _weave_height(a, b, s_)))
        proj = tile_projection(spec, rad)
        if proj == "cylindrical":
            # unrolled about the axis: u along the circumference at the median radius, v along the axis; the tile
            # repeat round is stretched to a whole number so the pattern closes at the back (no seam, no half tile)
            rref = float(np.median(rad)) if len(rad) else 1.0
            circ = 2 * math.pi * rref
            period = {"hex": s, "brick": 2 * s, "weave": 4 * s}[kind]
            k = _whole(period, circ) / period
            return fn2((th % (2 * math.pi)) * rref / k, z, s, spec.groove)
        if proj == "planar":
            return fn2(R @ e1, R @ e2, s, spec.groove)
        return _triplanar(fn2, V, N, s, spec.groove)
    if kind == "wood":
        # growth rings: the distance from the axis bent by low-frequency noise, through an early/late-wood profile
        # (a slow rise, a sharp fall); fibres: fine noise stretched along the axis
        warp = fbm(np.stack([R @ e1, R @ e2, z / 6.0], 1) / (s * 2.5), 2, spec.seed) - 0.5
        ring = (rad / s + 1.2 * warp) % 1.0
        prof = np.where(ring < 0.8, ring / 0.8, (1 - ring) / 0.2)
        fib = fbm(np.stack([(R @ e1) / (s * 0.12), (R @ e2) / (s * 0.12), z / (s * 4.0)], 1), 2, spec.seed + 4)
        return 0.75 * _smooth(prof) + 0.25 * fib
    rref = float(np.median(rad)) if len(rad) else 1.0
    arc = th * rref
    tri = lambda x: 1 - 2 * np.abs(x - np.floor(x) - 0.5)
    if kind == "knurl":
        sa = _whole(s, 2 * math.pi * rref)            # a whole number of diamonds round: no seam at the back
        return _smooth(np.minimum(tri(arc / sa + z / s), tri(arc / sa - z / s)) * 1.6)
    if kind == "ribs":
        x = z / s if spec.direction == "along" else arc / _whole(s, 2 * math.pi * rref)
        return _smooth(1.6 * tri(x) - 0.3)
    if kind == "heightmap":
        img = _image(spec.image, spec.blur_px)
        if spec.projection == "triplanar":
            return _triplanar(lambda a, b, s_: _bilinear(img, a / s_, b / s_), V, N, s)
        H, W = img.shape
        if spec.projection == "cylindrical":
            u = (th / (2 * math.pi)) % 1.0
            lo, hi = z.min(), z.max()
            v = (z - lo) / max(hi - lo, 1e-9)
        elif spec.projection == "spherical":
            u = (th / (2 * math.pi)) % 1.0
            v = np.arccos(np.clip(z / np.maximum(np.linalg.norm(R, axis=1), 1e-9), -1, 1)) / math.pi
        else:
            u = ((R @ e1) / s) % 1.0
            v = ((R @ e2) / s) % 1.0
        x, y = u * (W - 1), (1 - v) * (H - 1)
        x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
        x1, y1 = np.minimum(x0 + 1, W - 1), np.minimum(y0 + 1, H - 1)
        fx, fy = x - x0, y - y0
        return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x1] * fx * (1 - fy) + img[y1, x0] * (1 - fx) * fy
                + img[y1, x1] * fx * fy)
    raise ValueError(spec.kind)


# ---- applying ------------------------------------------------------------------------------------------------------

def _falloff(V, F, seeds: np.ndarray, radius: float, iters: int = 40):
    """Approximate distance (mm, along edges) from the seed vertices, capped at radius."""
    d = np.where(seeds, 0.0, radius)
    E = _edges(F)
    E = np.unique(E, axis=0)
    L = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
    for _ in range(iters):
        nd = d.copy()
        np.minimum.at(nd, E[:, 0], d[E[:, 1]] + L)
        np.minimum.at(nd, E[:, 1], d[E[:, 0]] + L)
        nd = np.minimum(nd, radius)
        if np.array_equal(nd, d):
            break
        d = nd
    return d


def _mask(s: MeshTexture, V, F, cover, coarse: bool):
    """The triangles a texture covers: the feature pick (cover), then the facing, box and angle masks. coarse=True
    is the test before subdividing: a triangle is kept when it may hold covered area after splitting (its box meets
    the region and is not wholly inside an exclude box); the exact test is on the split triangles' centres, so a
    region cuts a long CAD triangle where it should instead of taking or dropping it whole."""
    active = cover.copy()
    if not active.any():
        return active
    tri = V[F]
    tc = tri.mean(axis=1)
    if s.facing == "out":
        c = (tc[active].min(0) + tc[active].max(0)) / 2
        active &= np.einsum("ij,ij->i", face_normals(V, F), tc - c) > 0
    if s.region or s.exclude:
        tlo, thi = tri.min(axis=1), tri.max(axis=1)
        if s.region:
            lo, hi = np.array(s.region[0]), np.array(s.region[1])
            active &= (np.all((thi >= lo) & (tlo <= hi), axis=1) if coarse
                       else np.all((tc >= lo) & (tc <= hi), axis=1))
        for b in s.exclude:
            lo, hi = np.array(b[0]), np.array(b[1])
            active &= ~(np.all((tlo >= lo) & (thi <= hi), axis=1) if coarse
                        else np.all((tc >= lo) & (tc <= hi), axis=1))
    if s.skip_up_deg > 0 or s.skip_down_deg > 0:
        up = np.asarray(s.up, float)
        up = up / (np.linalg.norm(up) or 1.0)
        fn0 = face_normals(V, F)
        cz = (fn0 @ up) / np.maximum(np.linalg.norm(fn0, axis=1), 1e-12)
        if s.skip_up_deg > 0:
            active &= cz < math.cos(math.radians(s.skip_up_deg))
        if s.skip_down_deg > 0:
            active &= cz > -math.cos(math.radians(s.skip_down_deg))
    return active


def _vertex_ring(F, seeds: np.ndarray, rings: int) -> np.ndarray:
    """The vertices within `rings` edges of the seed vertices (bool per vertex)."""
    out = seeds.copy()
    for _ in range(rings):
        hit = out[F].any(axis=1)
        out[F[hit].reshape(-1)] = True
    return out


def _unfold(V0, F, Nv, disp, moved_tri, radius: float, deadline: float | None, info: dict, kind: str):
    """Damp the displacement where the textured surface crosses itself, until it does not: find the crossing
    triangles (form/meshcross.py, only among the triangles that moved), and scale the displacement down around their
    vertices with a smooth falloff over `radius` (half at the crossing, untouched at radius); after four rounds the
    crossing places go back to the smooth surface. The smooth input does not cross itself, so this ends. A pattern
    whose groove is steep next to a fold or a thin wall otherwise folds a triangle through its neighbour."""
    from .. import meshcross
    places, rounds = 0, 0
    for k in range(6):
        W = V0 + Nv * disp[:, None]
        r = meshcross.crossing(W, F, subset=moved_tri, deadline=deadline)
        if not r["complete"]:
            info.setdefault("not_checked", []).append(f"{kind}: the self-intersection check ran out of time")
            return W
        pairs = r["pairs"]
        if not len(pairs):
            break
        if k == 0:
            places = int(len(pairs))
        rounds += 1
        seeds = np.zeros(len(V0), bool)
        seeds[F[pairs.reshape(-1)].reshape(-1)] = True
        if k >= 4:                                     # still crossing: the smooth surface there
            disp[_vertex_ring(F, seeds, 1)] = 0.0
            continue
        d = _falloff(V0, F, seeds, radius)
        disp *= 0.5 + 0.5 * _smooth(d / max(radius, 1e-9))
    W = V0 + Nv * disp[:, None]
    if places:
        info.setdefault("unfolded", []).append({"kind": kind, "places": places, "rounds": rounds,
                                                "how": "displacement damped where the surface crossed itself"})
    return W


def relief(V0, V1, F, Nv, textured: np.ndarray, s: MeshTexture) -> dict:
    """The texture's depth as made, measured on the mesh: each textured vertex's displacement along its normal, the
    statistics weighted by the surface each vertex stands for (a third of its triangles' area). depth_area_pct is the
    share of the textured surface within 10 % of the full depth (a pocket's floor, a tile's top): a pattern that never
    reaches its depth shows here, whatever was asked."""
    d = np.abs(np.einsum("ij,ij->i", V1 - V0, Nv))
    a, b, c = V1[F[:, 0]], V1[F[:, 1]], V1[F[:, 2]]
    ar = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    va = np.zeros(len(V1))
    for i in range(3):
        np.add.at(va, F[:, i], ar / 3)
    m = np.asarray(textured, bool)
    asked = abs(float(s.amplitude))
    out = {"kind": s.kind, "asked_mm": round(asked, 4), "evidence": "computed (displacement along the normal, "
           "area-weighted over the textured surface)"}
    if not m.any() or va[m].sum() <= 0:
        return {**out, "textured_area_mm2": 0.0}
    dd, ww = d[m], va[m]
    W = float(ww.sum())
    o = np.argsort(dd)
    cw = np.cumsum(ww[o])
    p95 = float(dd[o][min(int(np.searchsorted(cw, 0.95 * W)), len(dd) - 1)])
    out.update({"max_mm": round(float(dd.max()), 4), "p95_mm": round(p95, 4),
                "mean_mm": round(float((dd * ww).sum() / W), 4),
                "depth_area_pct": round(100 * float(ww[dd >= 0.9 * asked].sum()) / W, 2) if asked > 0 else 0.0,
                "textured_area_mm2": round(W, 2)})
    if asked > 0 and dd.max() < 0.9 * asked:
        out["short"] = (f"the texture reaches {dd.max():.3g} mm at most of the {asked:.3g} mm asked (edge falloff, "
                        "unfolding or a coarse mesh)")
    return out


def apply(P: np.ndarray, T: np.ndarray, tri_feature: list | np.ndarray, specs: list, budget: int = EXPORT_BUDGET,
          strict: bool = False, unfold: bool | None = None, deadline: float | None = None, progress=None):
    """Texture a feature-tagged triangle soup. P (n, 3) float, T (m, 3) int, tri_feature: the feature id of each
    triangle. Returns (V, F, tri_feature_array, info).

    budget: triangles at most. When a texture's resolution would need more, strict=True raises TooFine (a mesh
    file someone brings: say so and how to make it fit); otherwise the edge length grows until it fits and info
    "coarser" says by how much (an export must not fail over it). unfold (default: on at the export budget and
    above): damp the displacement where the surface would cross itself (_unfold), checked until deadline (a
    time.monotonic() value). progress(fraction, text) as it goes."""
    specs = [s.validate() if isinstance(s, MeshTexture) else MeshTexture(**s).validate() for s in specs]
    names, tag = np.unique(np.asarray(tri_feature, dtype=object).astype(str), return_inverse=True)
    V, F, keep = weld(np.asarray(P, float), np.asarray(T, np.int64))
    F, tag = F[keep], tag[keep]
    unfold = budget >= EXPORT_BUDGET if unfold is None else unfold
    say = progress or (lambda f, t: None)
    info = {"label": LABEL, "textures": [s.public() for s in specs], "triangles_in": int(len(F))}
    for si, s in enumerate(specs):
        cover = np.ones(len(names), bool) if not s.features else np.isin(names, list(s.features))
        cand = _mask(s, V, F, cover[tag], coarse=True)
        if not cand.any():
            info.setdefault("unused", []).append(s.kind)
            continue
        me = default_edge(s)
        est = estimate(V, F, cand, me)
        if est > budget:
            fit = me * math.sqrt(est / budget) * 1.05
            if strict:
                raise TooFine(f"A {s.kind} texture at {me:.2f} mm triangle edges needs about {est:,} triangles here; the "
                              f"limit is {budget:,}.", est, budget, me, fit)
            info.setdefault("coarser", []).append(f"{s.kind}: {me:.2f} mm edges need about {est:,} triangles (limit "
                                                  f"{budget:,}): split to {fit:.2f} mm instead")
            me = fit
        say(si / len(specs), f"{s.kind}: subdividing to {me:.2f} mm")
        V, F, tag, cand, reached = split_long_edges(V, F, tag, cand, me, budget)
        if not reached:
            info.setdefault("coarser", []).append(f"{s.kind}: triangle budget {budget} reached before {me:.2f} mm edges")
        active = cand & _mask(s, V, F, cover[tag], coarse=False)
        if not active.any():
            info.setdefault("unused", []).append(s.kind)
            continue
        say((si + 0.4) / len(specs), f"{s.kind}: displacing {int(active.sum()):,} triangles")
        Nv = vertex_normals(V, F)
        fn = face_normals(V, F)
        fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
        # border seeds: vertices touching an uncovered triangle, and crease vertices
        inside = np.zeros(len(V), bool)
        outside = np.zeros(len(V), bool)
        for i in range(3):
            np.logical_or.at(inside, F[:, i], active)
            np.logical_or.at(outside, F[:, i], ~active)
        crease = np.zeros(len(V), bool)
        cosc = math.cos(math.radians(s.crease_deg))
        for i in range(3):
            dev = np.einsum("ij,ij->i", Nv[F[:, i]], fn) < cosc
            np.logical_or.at(crease, F[:, i], dev)
        seeds = outside | crease
        d = _falloff(V, F, seeds, s.edge_falloff) if s.edge_falloff > 0 else np.where(seeds, 0.0, 1.0)
        w = _smooth(d / max(s.edge_falloff, 1e-9)) if s.edge_falloff > 0 else (~seeds).astype(float)
        w[~inside] = 0.0
        sel = w > 0
        h = np.zeros(len(V))
        h[sel] = pattern(s, V[sel], Nv[sel])
        disp = s.amplitude * h * w
        V_before = V
        if unfold:
            say((si + 0.6) / len(specs), f"{s.kind}: checking that the surface does not cross itself")
            moved_tri = (disp[F] != 0).any(axis=1)
            V = _unfold(V, F, Nv, disp, moved_tri, max(2 * me, abs(s.amplitude) * 4), deadline, info, s.kind)
        else:
            V = V + Nv * disp[:, None]
        info.setdefault("relief", []).append(relief(V_before, V, F, Nv, inside & (w > 0), s))
    info["triangles_out"] = int(len(F))
    return V, F, names[tag], info


def apply_to_faces(faces: list[dict], specs: list, budget: int = EXPORT_BUDGET, **kw):
    """faces: the kernel's per-face meshes [{"feature", "P", "T"}, ...] (form/kernel.py)."""
    P, T, tf, off = [], [], [], 0
    for f in faces:
        P.append(f["P"])
        T.append(f["T"] + off)
        tf += [f["feature"]] * len(f["T"])
        off += len(f["P"])
    return apply(np.concatenate(P), np.concatenate(T), tf, specs, budget, **kw)


def write_stl(path, V, F, name: str = "Form Studio textured mesh") -> None:
    tri = V[F].astype(np.float32)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(F), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rec["n"], rec["v"] = n, tri
    head = (name + " - " + LABEL).encode("ascii", "replace")[:80].ljust(80, b" ")
    with open(path, "wb") as fh:
        fh.write(head)
        fh.write(np.uint32(len(F)).tobytes())
        fh.write(rec.tobytes())


def declared(recipe, values) -> list:
    """The MeshTexture list a recipe declares for these values ([] when none)."""
    fn = getattr(recipe, "mesh_texture", None)
    if not callable(fn):
        return []
    out = fn(values) or []
    return [s if isinstance(s, MeshTexture) else MeshTexture(**s) for s in out]
