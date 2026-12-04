"""Safe, listed repairs for a mesh someone brings, and a lighter working copy of a heavy one.

A real mesh (a scan, a sculpt, a game asset, a CAD export) is rarely perfect: a few sliver flaps hang off an edge, a
handful of triangles are missing, some face the wrong way, specks of debris float beside the part. None of that is a
reason to refuse it. `repair` fixes what can be fixed without guessing, in this order, and lists every step:

    fins          triangles that hang off the surface by one edge (the edge has three or more triangles and the
                  triangle's other edges are open): removed; the surface under them is already whole
    non-manifold  an edge that still has more than two triangles: the smallest extra ones go (the hole that leaves
                  is filled below)
    orientation   triangles that disagree with their neighbours about the outside: turned
    holes         open boundaries: filled when small (form/recon/mesh.fill_holes: at most half the part across and
                  2 % of its surface); with cap_planar=True a flat opening of any size is capped (the open underside
                  of a scan). A large opening that is not flat is never guessed: it stays open and is listed
    debris        with drop_debris=True, loose pieces smaller than 0.1 % of the surface: removed
    inside out    a mesh whose volume is negative as a whole: turned

Nothing is moved: repairs remove or add triangles, vertices stay where the file put them.

`working_copy` makes a lighter mesh of a closed one for drawing and for work that cannot use every triangle (a sewn
mesh body, a fitted surface). It is manifold3d's simplification (edge collapses that keep the mesh closed and within a
stated distance of the original; Apache-2.0), and the distance is then measured both ways, not assumed. Without
manifold3d, or for a mesh that is not closed, it falls back to vertex clustering (form/meshprep.decimate), says so,
and is for display only. The original file is never changed and stays the reference every deviation is measured to.

numpy and scipy; no kernel.
"""
from __future__ import annotations

import time

import numpy as np

from .recon import mesh as meshmod

DEBRIS_AREA_FRAC = 1e-3     # a loose piece under this share of the surface is debris (drop_debris)
NONMANIFOLD_MAX_FRAC = 0.01  # more triangles than this share on non-manifold edges: not a few slivers, left alone
WORK_TRIANGLES = 120_000    # a working copy aims at this many triangles (a sewn mesh body of this size builds in
                            # well under a minute; see form/recipes/meshsolid.py)
WORK_TOL_FRAC = 2e-5        # the first simplification tolerance, as a share of the bounding-box diagonal


def _edge_counts(F: np.ndarray):
    """(per-triangle edge use counts (m, 3), edge index per half-edge, counts per edge)."""
    _E, _tri, eo, _he = meshmod.edges(F)
    cnt = np.bincount(eo, minlength=int(eo.max()) + 1 if len(eo) else 0)
    m = len(F)
    return np.stack([cnt[eo[:m]], cnt[eo[m:2 * m]], cnt[eo[2 * m:]]], axis=1), eo, cnt


def _areas(V, F):
    return 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)


def _drop_fins(V, F):
    """Triangles hanging off an over-used edge with their other edges open. Returns (F, count, area)."""
    n, area = 0, 0.0
    for _ in range(8):
        if not len(F):
            break
        ec, _eo, _cnt = _edge_counts(F)
        fin = (ec > 2).any(axis=1) & (ec == 1).any(axis=1)
        if not fin.any():
            break
        n += int(fin.sum())
        area += float(_areas(V, F[fin]).sum())
        F = F[~fin]
    return F, n, area


def _thin(V, F):
    """Where an edge still has more than two triangles, the smallest extra ones go. Returns (F, count, edges)."""
    ec, eo, cnt = _edge_counts(F)
    bad = np.flatnonzero(cnt > 2)
    if not len(bad):
        return F, 0, 0
    m = len(F)
    tri = np.tile(np.arange(m), 3)
    on_bad = cnt[eo] > 2
    if len(np.unique(tri[on_bad])) > max(64, NONMANIFOLD_MAX_FRAC * m):
        return F, 0, int(len(bad))                    # not a few slivers: two surfaces that share edges on purpose
    area = _areas(V, F)
    order = np.lexsort((area[tri[on_bad]], eo[on_bad]))
    e_s, t_s = eo[on_bad][order], tri[on_bad][order]
    start = np.r_[True, e_s[1:] != e_s[:-1]]
    size = np.diff(np.r_[np.flatnonzero(start), len(e_s)])
    rank = np.arange(len(e_s)) - np.repeat(np.flatnonzero(start), size)
    drop = np.unique(t_s[rank < np.repeat(size, size) - 2])   # all but the two largest on each edge
    keep = np.ones(m, bool)
    keep[drop] = False
    return F[keep], int(len(drop)), int(len(bad))


def _compact(V, F):
    used = np.unique(F)
    remap = -np.ones(len(V), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return V[used], remap[F]


def repair(V: np.ndarray, F: np.ndarray, fill: bool = True, cap_planar: bool = False, drop_debris: bool = False,
           top: dict | None = None, fair: bool = False) -> tuple[np.ndarray, np.ndarray, list, dict]:
    """Repair a welded mesh (V, F). Returns (V, F, repairs, topology): every repair is one record with what was done
    and how much; topology is form.recon.mesh.topology of the result, with "before" (the counts as given) and, when
    openings were too large to fill, "large_holes".

    fair=True (a scan or a sculpt): a hole in a curved surface is filled with rings of new points faired by a
    bi-Laplacian (fair_fill), so the patch continues the curvature round it instead of lying flat across it; flat
    openings, the caps and holes of three edges are filled as before."""
    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    top0 = top or meshmod.topology(V, F)
    before = {k: top0[k] for k in ("boundary_edges", "boundary_loops", "non_manifold_edges", "flipped_edges", "pieces")}
    repairs: list = []
    large: list = []
    if top0["non_manifold_edges"]:
        F, n, area = _drop_fins(V, F)
        if n:
            repairs.append({"repair": "removed fin triangles", "count": n, "area_mm2": round(area, 4),
                            "why": "each hung off the surface by one edge that already had its two triangles"})
        F, n, edges = _thin(V, F)
        if n:
            repairs.append({"repair": "removed extra triangles on non-manifold edges", "count": n, "edges": edges,
                            "why": "an edge can have two triangles; the smallest extra ones went"})
        elif edges:
            repairs.append({"repair": "non-manifold edges left as they are", "edges": edges, "fixed": False,
                            "why": "too many to be slivers: two surfaces share these edges"})
    top = meshmod.topology(V, F) if repairs else top0
    if top["flipped_edges"] and not top["non_manifold_edges"]:
        from .meshclose import _orient
        F2 = _orient(F)
        turned = int((F2[:, 1] != F[:, 1]).sum())
        F = F2
        repairs.append({"repair": "turned triangles to agree with their neighbours", "count": turned})
        top = meshmod.topology(V, F)
    if top["boundary_edges"] and fill and not top["non_manifold_edges"]:
        diag = float(np.linalg.norm(V.max(axis=0) - V.min(axis=0)))
        loops = top["_loops"]
        curved: list = []
        if fair:                                        # holes in a curved surface: faired patches (fair_fill), below
            probe = meshmod.fill_holes(V, F, loops, max_span=meshmod.HOLE_SPAN_FRAC * diag,
                                       max_area=meshmod.HOLE_AREA_FRAC * top["area_mm2"])[2]
            curved = [i for i, r in enumerate(probe) if r.get("filled", True) and r["edges"] > 6 and not r["planar"]]
            loops = [lp for i, lp in enumerate(loops) if i not in curved]
            curved = [top["_loops"][i] for i in curved]
        V2, F2, rec = meshmod.fill_holes(V, F, loops, max_span=meshmod.HOLE_SPAN_FRAC * diag,
                                         max_area=meshmod.HOLE_AREA_FRAC * top["area_mm2"])
        left = [r for r in rec if not r.get("filled", True)]
        if left and cap_planar:                         # a flat opening of any size has one honest closure: its plane
            flat = [i for i, r in enumerate(rec) if not r.get("filled", True)
                    and r["flatness_mm"] <= 0.01 * max(r["span_mm"], 1e-9)]
            if flat:
                V2, F2, rec2 = meshmod.fill_holes(V, F, [loops[i] for i in range(len(loops))
                                                          if rec[i].get("filled", True) or i in flat])
                keep = [r for i, r in enumerate(rec) if not r.get("filled", True) and i not in flat]
                for r in rec2:
                    if r.get("filled") and any(r["at"] == rec[i]["at"] for i in flat):
                        r["repair"] = "capped a flat opening"
                rec = rec2 + keep
        V, F = V2, F2
        for lp in curved:                               # loop vertex ids are unchanged: fill_holes only appends
            V, F, r = fair_fill(V, F, lp)
            rec.append(r)
        large = [r for r in rec if not r.get("filled", True)]
        filled = [r for r in rec if r.get("filled", True)]
        caps = [r for r in filled if r["repair"] == "capped a flat opening"]
        small = [r for r in filled if r["repair"] != "capped a flat opening"]
        if len(small) > 12:                             # a scan with many small holes: one summary, the largest listed
            how: dict = {}
            for r in small:
                how[r["method"]] = how.get(r["method"], 0) + 1
            big = sorted(small, key=lambda r: -r["span_mm"])[:5]
            repairs.append({"repair": "filled holes", "count": len(small), "by_method": how,
                            "planar": sum(1 for r in small if r["planar"]),
                            "area_mm2": round(sum(r["area_mm2"] for r in small), 4),
                            "largest_span_mm": big[0]["span_mm"], "largest": big})
        else:
            repairs += small
        repairs += caps + large
        top = meshmod.topology(V, F)
    if drop_debris and top["pieces"] > 1:
        lab = top["_piece_of"]
        area = np.bincount(lab, weights=_areas(V, F))
        small = area < DEBRIS_AREA_FRAC * area.sum()
        if small.any() and not small.all():
            gone = small[lab]
            repairs.append({"repair": "removed loose debris", "pieces": int(small.sum()), "triangles": int(gone.sum()),
                            "area_mm2": round(float(area[small].sum()), 4),
                            "why": f"each is under {DEBRIS_AREA_FRAC:.1%} of the surface and touches nothing"})
            F = F[~gone]
            V, F = _compact(V, F)
            top = meshmod.topology(V, F)
    if top["volume_mm3"] < 0:                           # inside out as a whole
        F = F[:, [0, 2, 1]]
        repairs.append({"repair": "turned the whole mesh outside in (its volume was negative)"})
        top = meshmod.topology(V, F)
    if len(np.unique(F)) != len(V):
        V, F = _compact(V, F)
        top = meshmod.topology(V, F)
    top = {**top, "before_repair": before}
    if large:
        top["large_holes"] = large
    return V, F, repairs, top


def uniform_laplacian(n: int, F: np.ndarray, V: np.ndarray | None = None):
    """The graph Laplacian I - D^-1 A of a triangle mesh's edges (sparse, n x n). With V, each edge is weighted by
    its inverse length (Fujiwara's scale-dependent umbrella): a fan of short edges near a patch's centre does not pull
    harder than the long ones round it."""
    import scipy.sparse as sp
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    E = np.unique(np.sort(E, axis=1), axis=0)
    w = np.ones(len(E)) if V is None else 1.0 / np.maximum(np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1), 1e-12)
    A = sp.coo_matrix((w, (E[:, 0], E[:, 1])), shape=(n, n))
    A = (A + A.T).tocsr()
    deg = np.asarray(A.sum(axis=1)).ravel()
    return sp.eye(n, format="csr") - sp.diags(1.0 / np.maximum(deg, 1)) @ A


def fair_fill(V: np.ndarray, F: np.ndarray, loop) -> tuple[np.ndarray, np.ndarray, dict]:
    """Fill one open boundary loop with concentric rings of new points (spaced like the border's edges) and a centre,
    then fair the new points: they solve the bi-Laplacian (L^T L x = 0) with every other vertex fixed, the smoothest
    surface that meets the border with its position and slope. A hole in a curved scan is closed by a patch that
    carries the curvature across, not by a flat fan (Botsch & Kobbelt 2004, the standard hole-fairing). Returns
    (V, F, the repair record)."""
    from scipy.sparse.linalg import spsolve
    loop = np.asarray(loop, dtype=np.int64)
    P = V[loop]
    c = P.mean(axis=0)
    k = len(loop)
    span = float(2 * np.linalg.norm(P - c, axis=1).max())
    edge = float(np.linalg.norm(np.diff(np.vstack([P, P[:1]]), axis=0), axis=1).mean())
    rings = max(3, int(round(np.linalg.norm(P - c, axis=1).mean() / max(edge, 1e-9))))   # rings as far apart as the border's points
    R = loop[::-1]                                      # the fill runs against the border's half-edges
    PR = V[R]
    nv = len(V)
    newV, newF, outer = [], [], R
    for i in range(1, rings):
        t = 1 - i / rings
        ring = np.arange(nv, nv + k)
        newV.append(c + (PR - c) * t)
        nv += k
        j = np.roll(np.arange(k), -1)
        newF += [np.stack([outer, outer[j], ring], 1), np.stack([outer[j], ring[j], ring], 1)]
        outer = ring
    centre = nv
    newV.append(c[None])
    j = np.roll(np.arange(k), -1)
    newF.append(np.stack([outer, outer[j], np.full(k, centre)], 1))
    free = np.arange(len(V), nv + 1)
    V2 = np.vstack([V] + newV)
    F2 = np.vstack([F] + newF)
    L = uniform_laplacian(len(V2), F2)
    M = (L.T @ L).tocsr()
    fixed = np.setdiff1d(np.arange(len(V2)), free)
    Muu = M[free][:, free].tocsc()
    rhs = -(M[free][:, fixed] @ V2[fixed])
    for d in range(3):
        V2[free, d] = spsolve(Muu, rhs[:, d])
    T = F2[len(F):]
    area = float(0.5 * np.linalg.norm(np.cross(V2[T[:, 1]] - V2[T[:, 0]], V2[T[:, 2]] - V2[T[:, 0]]), axis=1).sum())
    _, _, vt = np.linalg.svd(P - c, full_matrices=False)
    flat = float(np.abs((P - c) @ vt[-1]).max())
    bulge = float(np.abs((V2[free] - c) @ vt[-1]).max())
    return V2, F2, {"repair": "filled hole", "edges": int(k), "span_mm": round(span, 4),
                    "at": [round(float(x), 4) for x in c], "area_mm2": round(area, 4), "planar": False,
                    "flatness_mm": round(flat, 6), "method": "faired patch (bi-Laplacian: continues the curvature "
                    "round the hole)", "rings": int(rings), "bulge_mm": round(bulge, 4), "filled": True}


def denoise(V: np.ndarray, F: np.ndarray, iterations: int = 10, lam: float = 0.5, mu: float = -0.53,
            force: bool | None = None, threshold: float = 0.05) -> tuple[np.ndarray, dict]:
    """Scanner noise off a mesh without shrinking it: Taubin's lambda|mu smoothing (Taubin 1995; a low-pass filter
    on the surface, the shape kept), open-boundary vertices held where they are (a scan's rim stays planar for its
    cap). Measured: how far it moved the surface (along the normals, RMS and max) against the mean edge.

    force=None decides: the noise is the RMS move over the mean edge length; above `threshold` (0.05: a scan's grain)
    it is applied, below it (a clean sculpt or CAD export: about 0.01) the mesh is returned unchanged and the record
    says why. Returns (V, record)."""
    n = len(V)
    L = uniform_laplacian(n, F)
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    key = np.sort(E, axis=1)
    _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    border = np.zeros(n, bool)
    border[key[cnt[inv.ravel()] == 1].ravel()] = True
    W = V.astype(np.float64).copy()
    for _ in range(int(iterations)):
        for f in (lam, mu):
            d = -(L @ W)                                # the umbrella vector: mean of the neighbours minus the point
            d[border] = 0.0
            W = W + f * d
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    nrm = np.cross(b - a, c - a)
    vn = np.zeros_like(V, dtype=np.float64)
    for i in range(3):
        np.add.at(vn, F[:, i], nrm)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-300)
    move = np.einsum("ij,ij->i", V - W, vn)
    edge = float(np.mean(np.linalg.norm(V[key[:, 0]] - V[key[:, 1]], axis=1)))
    rms = float(np.sqrt(np.mean(move ** 2)))
    ratio = rms / max(edge, 1e-12)
    use = (ratio > threshold) if force is None else bool(force)
    rec = {"repair": "scan noise smoothed" if use else "scan noise left as it is",
           "method": f"Taubin lambda {lam} / mu {mu}, {iterations} passes, open rims held",
           "moved_rms_mm": round(rms, 5), "moved_max_mm": round(float(np.abs(move).max()), 5),
           "mean_edge_mm": round(edge, 5), "noise_ratio": round(ratio, 4), "applied": bool(use),
           "why": ("its grain is over 5 % of the triangle size (a scan): smoothed, the shape kept" if use and force is None
                   else "asked for" if use else "asked not to" if force is False
                   else "its surface is already smooth (a sculpt or an export): nothing to remove")}
    return (W if use else V), rec


def open_text(top: dict) -> str:
    """What is open about a mesh, in words, from its topology (never "0 open boundaries" beside open edges)."""
    bits = []
    if top.get("boundary_edges"):
        n = top["boundary_edges"]
        loops = top.get("boundary_loops") or 0
        bits.append(f"{n} open edge{'s' if n != 1 else ''}" + (f" in {loops} hole{'s' if loops != 1 else ''}" if loops else ""))
    if top.get("non_manifold_edges"):
        n = top["non_manifold_edges"]
        bits.append(f"{n} non-manifold edge{'s' if n != 1 else ''}")
    return ", ".join(bits) or "no open edges"


def has_manifold() -> bool:
    import importlib.util
    return importlib.util.find_spec("manifold3d") is not None


def area_samples(V, F, n: int, rng) -> np.ndarray:
    """n points spread uniformly over the surface (mm2 for mm2): triangles drawn by area, uniform inside each."""
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    ar = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    if not len(F) or ar.sum() <= 0:
        return np.zeros((0, 3))
    t = rng.choice(len(F), size=n, p=ar / ar.sum())
    r1, r2 = rng.random(n), rng.random(n)
    s1 = np.sqrt(r1)
    return (1 - s1)[:, None] * a[t] + (s1 * (1 - r2))[:, None] * b[t] + (s1 * r2)[:, None] * c[t]


def deviation(V, F, W, G, n: int = 60000, seed: int = 0) -> dict:
    """Measured distance between a mesh (V, F) and its copy (W, G), both ways, per unit of surface: n points spread
    uniformly by area over each surface against the other (so the mean, p95 and p99 are shares of the surface, not of
    the vertices: a densely meshed region does not outvote a large one), and for the maximum also up to n of the
    original's vertices and the copy's triangle centroids and edge midpoints (where a flat triangle is furthest from a
    curved surface); exact point-to-triangle distance (form/recon/distance.py). Evidence: computed, sampled."""
    from .recon import distance
    rng = np.random.default_rng(seed)
    A = area_samples(V, F, n, rng)
    B = area_samples(W, G, n, rng)
    Va = V if len(V) <= n else V[rng.choice(len(V), size=n, replace=False)]
    Gs = G if 4 * len(G) <= n else G[rng.choice(len(G), size=n // 4, replace=False)]
    p0, p1, p2 = W[Gs[:, 0]], W[Gs[:, 1]], W[Gs[:, 2]]
    Bx = np.vstack([(p0 + p1 + p2) / 3, (p0 + p1) / 2, (p1 + p2) / 2, (p2 + p0) / 2])
    da = distance.MeshDistance(W, G).closest(np.vstack([A, Va]))[0]
    db = distance.MeshDistance(V, F).closest(np.vstack([B, Bx]))[0]
    a, b = da[:len(A)], db[:len(B)]
    both = np.r_[a, b]
    return {"max_mm": round(float(max(da.max(), db.max())), 4), "original_to_copy_max_mm": round(float(da.max()), 4),
            "copy_to_original_max_mm": round(float(db.max()), 4),
            "mean_mm": round(float(both.mean()), 4), "rms_mm": round(float(np.sqrt((both ** 2).mean())), 4),
            "p95_mm": round(float(np.percentile(both, 95)), 4), "p99_mm": round(float(np.percentile(both, 99)), 4),
            "points": int(len(da) + len(db)), "weighting": "area (uniform samples over both surfaces)",
            "evidence": "computed (sampled points both ways, exact point-to-triangle distance)"}


def against_original(V0, F0, W, G, n: int = 80000, seed: int = 1) -> dict:
    """How far the body (W, G) is from the mesh as given (V0, F0), measured from the original: n points spread
    uniformly by area over it and its vertices, each to the body (exact point-to-triangle). This direction covers every
    point of the scan; the other one would also measure the filled holes and the cap against nothing. Area-weighted
    mean, RMS, p95, p99 and max (mm)."""
    from .recon import distance
    rng = np.random.default_rng(seed)
    A = area_samples(V0, F0, n, rng)
    Vs = V0 if len(V0) <= n else V0[rng.choice(len(V0), size=n, replace=False)]
    d = distance.MeshDistance(W, G).closest(np.vstack([A, Vs]))[0]
    a = d[:len(A)]
    return {"direction": "the mesh as given, to the body", "mean_mm": round(float(a.mean()), 4),
            "rms_mm": round(float(np.sqrt((a ** 2).mean())), 4), "p95_mm": round(float(np.percentile(a, 95)), 4),
            "p99_mm": round(float(np.percentile(a, 99)), 4), "max_mm": round(float(d.max()), 4),
            "points": int(len(d)), "weighting": "area (uniform samples over the original surface)",
            "evidence": "computed (exact point-to-triangle distance)"}


def working_copy(V: np.ndarray, F: np.ndarray, target: int = WORK_TRIANGLES, tol: float | None = None,
                 max_tol: float | None = None, measure: bool = True) -> tuple[np.ndarray, np.ndarray, dict]:
    """A lighter mesh of (V, F) with at most about `target` triangles. Returns (V, F, record).

    A closed mesh is simplified with manifold3d: it stays closed, and the tolerance grows from `tol` (default: 0.002 %
    of the diagonal) until the count is at or under the target or the tolerance reaches `max_tol` (default: 1 % of
    the diagonal). The record states the triangles before and after, the tolerance used and the measured deviation.
    A mesh already at or under the target is returned as it is ("simplified": False)."""
    t0 = time.perf_counter()
    n0 = int(len(F))
    rec = {"repair": "working copy", "triangles_in": n0, "triangles": n0, "simplified": False, "target": int(target)}
    if n0 <= target:
        return V, F, rec
    diag = float(np.linalg.norm(V.max(axis=0) - V.min(axis=0)))
    lo = float(tol) if tol else WORK_TOL_FRAC * diag
    hi = float(max_tol) if max_tol else max(lo, 0.01 * diag)
    W = G = None
    if has_manifold():
        import manifold3d as m3
        try:
            man = m3.Manifold(m3.Mesh(vert_properties=np.asarray(V, np.float32), tri_verts=np.asarray(F, np.uint32)))
            ok = man.status() == m3.Error.NoError and man.num_tri() > 0
        except Exception:                               # noqa: BLE001
            ok = False
        if ok:
            # the largest count at or under the target: grow the tolerance until under it, then bisect back
            t, best, over = lo, None, None
            for _ in range(12):
                s = man.simplify(t)
                k = s.num_tri()
                if 0 < k <= target:
                    best = (t, k, s)
                    break
                if k and (over is None or k < over[1]):
                    over = (t, k, s)
                if t >= hi:
                    break
                t = min(hi, t * 2.0)
            if best is not None and over is not None and over[0] < best[0]:
                a_, b_ = over[0], best[0]
                for _ in range(5):
                    if best[1] >= 0.8 * target:
                        break
                    mid = (a_ * b_) ** 0.5
                    s = man.simplify(mid)
                    k = s.num_tri()
                    if 0 < k <= target:
                        if k > best[1]:
                            best = (mid, k, s)
                        b_ = mid
                    else:
                        a_ = mid
            if best is None:
                best = over
                rec["over_target"] = True
            if best is not None and best[1] < n0:
                mesh = best[2].to_mesh()
                W = np.asarray(mesh.vert_properties)[:, :3].astype(np.float64)
                G = np.asarray(mesh.tri_verts).astype(np.int64)
                rec.update({"method": "edge collapse (manifold3d): stays closed; the deviation is measured, not assumed",
                            "collapse_tolerance_mm": round(best[0], 4), "closed": True})
    if W is None:
        from .meshprep import decimate
        W, G, h = decimate(V, F, target)
        rec.update({"method": "vertex clustering (display only: thin walls and fine detail merge)",
                    "cell_mm": round(h, 4), "closed": bool(meshmod.topology(W, G)["closed"])})
    rec.update({"triangles": int(len(G)), "simplified": True})
    if measure:
        rec["deviation"] = deviation(V, F, W, G)
    rec["seconds"] = round(time.perf_counter() - t0, 2)
    return W, G, rec
