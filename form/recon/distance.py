"""Distances between a point set and a triangle mesh, and the two-sided Hausdorff distance between two meshes.

The distance from a point to a triangle is exact (closest point on the triangle, Ericson's method). Which triangles to
test: a k-d tree over points sampled on every triangle at most `spacing` apart gives an upper bound from the triangles
of the k nearest samples (and, where the k-th nearest sample is far enough, a lower bound that already proves it); points
far from every sample start from a bound found through a box tree over the triangles (cut into pieces) or from their
neighbours'. Then every piece whose bounding box is closer than the bound is measured (nearest_in_boxes), so the search
is exact. Boxes rather than spheres, and a walk down a tree rather than one ball query: far from a flat face, a ball
of radius distance-plus-piece-size holds thousands of the face's pieces, which made comparing a design with its own
bed-placed print export take many minutes.
Hausdorff is measured on samples of each surface (vertices, edge points and interior points at most `spacing` apart);
the report states the spacing and the number of samples.
"""
from __future__ import annotations

import numpy as np


def closest_on_triangles(P: np.ndarray, A: np.ndarray, B: np.ndarray, C: np.ndarray) -> np.ndarray:
    """Closest point on triangle (A[i], B[i], C[i]) to P[i], all (n, 3)."""
    ab, ac, ap = B - A, C - A, P - A
    d1, d2 = np.einsum("ij,ij->i", ab, ap), np.einsum("ij,ij->i", ac, ap)
    bp = P - B
    d3, d4 = np.einsum("ij,ij->i", ab, bp), np.einsum("ij,ij->i", ac, bp)
    cp = P - C
    d5, d6 = np.einsum("ij,ij->i", ab, cp), np.einsum("ij,ij->i", ac, cp)
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2
    out = np.empty_like(P)
    done = np.zeros(len(P), dtype=bool)

    def put(mask, val):
        m = mask & ~done
        out[m] = val[m] if val.ndim == 2 else val
        done[m] = True

    put((d1 <= 0) & (d2 <= 0), A)
    put((d3 >= 0) & (d4 <= d3), B)
    with np.errstate(divide="ignore", invalid="ignore"):
        v = d1 / (d1 - d3)
        put((vc <= 0) & (d1 >= 0) & (d3 <= 0), A + v[:, None] * ab)
        put((d6 >= 0) & (d5 <= d6), C)
        w = d2 / (d2 - d6)
        put((vb <= 0) & (d2 >= 0) & (d6 <= 0), A + w[:, None] * ac)
        w2 = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        put((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0), B + w2[:, None] * (C - B))
        den = 1.0 / (va + vb + vc)
        vv, ww = vb * den, vc * den
        rest = A + vv[:, None] * ab + ww[:, None] * ac
    put(np.ones(len(P), dtype=bool), np.nan_to_num(rest))
    return out


def sample_surface(V: np.ndarray, F: np.ndarray, spacing: float, cap: int = 400_000):
    """Points on every triangle at most about `spacing` apart, with the triangle each came from: (S (n, 3), tri (n,)).

    Vertices are always included. If the spacing would give more than `cap` points it is widened; the returned spacing
    is the one used."""
    return _sample_surface(V, F, spacing, cap)[:3]


def sample_weights(V: np.ndarray, F: np.ndarray, tri: np.ndarray) -> np.ndarray:
    """The area each sample of sample_surface stands for: its triangle's area shared equally among that triangle's
    samples (mm2). Statistics weighted by these are per unit of surface, not per sample: a fillet meshed with many
    small triangles counts for its area, not for its triangle count, and a long sliver for its area, not its length."""
    tri = np.asarray(tri, dtype=np.int64)
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    count = np.bincount(tri, minlength=len(F)).astype(np.float64)
    return area[tri] / np.maximum(count[tri], 1.0)


def weighted_percentile(d: np.ndarray, w: np.ndarray, q: float) -> float:
    """The q-th percentile (0..100) of values d weighted by w (the value below which a share q of the weight lies)."""
    d = np.asarray(d, dtype=np.float64)
    if not len(d):
        return 0.0
    w = np.asarray(w, dtype=np.float64)
    o = np.argsort(d, kind="stable")
    cw = np.cumsum(w[o])
    if cw[-1] <= 0:
        return float(np.percentile(d, q))
    k = int(np.searchsorted(cw, q / 100.0 * cw[-1], side="left"))
    return float(d[o][min(k, len(d) - 1)])


def area_stats(d: np.ndarray, w: np.ndarray, tol: float | None = None) -> dict:
    """Area-weighted statistics of distances d (mm) at samples standing for areas w (mm2): mean, RMS, median, p95,
    p99, max and, with a tolerance, the share of the surface further than it (percent)."""
    d = np.asarray(d, dtype=np.float64)
    w = np.asarray(w, dtype=np.float64)
    if not len(d):
        return {"mean_mm": 0.0, "rms_mm": 0.0, "p50_mm": 0.0, "p95_mm": 0.0, "p99_mm": 0.0, "max_mm": 0.0}
    W = float(w.sum())
    if W <= 0:
        w, W = np.ones_like(d), float(len(d))
    out = {"mean_mm": float((d * w).sum() / W), "rms_mm": float(np.sqrt((d * d * w).sum() / W)),
           "p50_mm": weighted_percentile(d, w, 50), "p95_mm": weighted_percentile(d, w, 95),
           "p99_mm": weighted_percentile(d, w, 99), "max_mm": float(d.max())}
    if tol is not None:
        out["over_tolerance_area_pct"] = float(100.0 * w[d > tol].sum() / W)
    return out


def _sample_surface(V, F, spacing, cap):
    """sample_surface, and the longest edge of the sampling grid's small triangles: every point of the surface is
    within that of a sample of its own triangle."""
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    L = np.maximum(np.maximum(np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1)), np.linalg.norm(a - c, axis=1))
    while True:
        k = np.clip(np.ceil(L / spacing).astype(np.int64), 1, 200)
        total = int(((k + 1) * (k + 2) // 2).sum())
        if total <= cap or spacing > 1e6:
            break
        spacing *= 1.5
    pts, tri = [], []
    for kk in np.unique(k):
        idx = np.flatnonzero(k == kk)
        i, j = np.meshgrid(np.arange(kk + 1), np.arange(kk + 1), indexing="ij")
        m = (i + j) <= kk
        u, v = i[m] / kk, j[m] / kk
        w = 1 - u - v
        P = (w[None, :, None] * a[idx, None, :] + u[None, :, None] * b[idx, None, :] + v[None, :, None] * c[idx, None, :])
        pts.append(P.reshape(-1, 3))
        tri.append(np.repeat(idx, len(u)))
    cover = float((L / k).max()) if len(L) else 0.0
    return np.concatenate(pts), np.concatenate(tri), float(max(spacing, cover)), cover


def _pieces(V, F, rmax):
    """Triangles cut into pieces no wider than rmax from their centre: (a, b, c, triangle of each piece)."""
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    tid = np.arange(len(F))
    done = []
    for _ in range(64):
        cen = (a + b + c) / 3
        R = np.sqrt(np.maximum(np.maximum(((a - cen) ** 2).sum(1), ((b - cen) ** 2).sum(1)), ((c - cen) ** 2).sum(1)))
        ok = R <= rmax
        done.append((a[ok], b[ok], c[ok], tid[ok]))
        if ok.all():
            break
        a, b, c, tid = a[~ok], b[~ok], c[~ok], tid[~ok]
        # rotate each triangle so its longest edge is a-b, then cut it at that edge's midpoint
        lab, lbc, lca = ((a - b) ** 2).sum(1), ((b - c) ** 2).sum(1), ((c - a) ** 2).sum(1)
        k = np.argmax(np.c_[lab, lbc, lca], axis=1)
        T = np.stack([a, b, c], axis=1)
        idx = np.c_[k, (k + 1) % 3, (k + 2) % 3]
        a, b, c = (np.take_along_axis(T, idx[:, j][:, None, None].repeat(3, 2), 1)[:, 0] for j in range(3))
        m = 0.5 * (a + b)
        a, b, c, tid = np.r_[a, m], np.r_[m, b], np.r_[c, c], np.r_[tid, tid]
    return tuple(np.concatenate([d[k] for d in done]) for k in range(4))


def _spread(v: np.ndarray) -> np.ndarray:
    """The low 10 bits of v with two zero bits between each (for a 30-bit Morton code)."""
    v = v.astype(np.uint64) & np.uint64(0x3FF)
    v = (v | (v << np.uint64(16))) & np.uint64(0x030000FF)
    v = (v | (v << np.uint64(8))) & np.uint64(0x0300F00F)
    v = (v | (v << np.uint64(4))) & np.uint64(0x030C30C3)
    return (v | (v << np.uint64(2))) & np.uint64(0x09249249)


class _Boxes:
    """A bounding-box tree over primitives (lo, hi: (m, 3) boxes; cen: (m, 3) centres), walked for many points at once.

    The primitives are ordered along a Morton curve of their centres and cut into leaves of LEAF; each level above
    joins two neighbours, up to one root. nearest_in_boxes searches it."""

    LEAF = 8

    def __init__(self, lo: np.ndarray, hi: np.ndarray, cen: np.ndarray):
        m = len(cen)
        c0 = cen.min(0)
        span = max(float(np.ptp(cen, axis=0).max()), 1e-12)
        q = np.clip(((cen - c0) / span * 1023).astype(np.int64), 0, 1023)
        code = (_spread(q[:, 0]) << np.uint64(2)) | (_spread(q[:, 1]) << np.uint64(1)) | _spread(q[:, 2])
        self.order = np.argsort(code, kind="stable")
        self.m = m
        self.lo, self.hi = lo, hi
        starts = np.arange(0, m, self.LEAF)
        lvl_lo = np.minimum.reduceat(lo[self.order], starts, axis=0)
        lvl_hi = np.maximum.reduceat(hi[self.order], starts, axis=0)
        levels = [(lvl_lo, lvl_hi)]
        while len(levels[-1][0]) > 1:
            a_lo, a_hi = levels[-1]
            n2 = len(a_lo) // 2
            p_lo, p_hi = a_lo[0::2].copy(), a_hi[0::2].copy()
            p_lo[:n2] = np.minimum(p_lo[:n2], a_lo[1::2])
            p_hi[:n2] = np.maximum(p_hi[:n2], a_hi[1::2])
            levels.append((p_lo, p_hi))
        self.levels = levels[::-1]                       # root first, leaves last
        # every level's (lo, hi) side by side in one array, root first; level k's node i is row starts[k] + i
        self.flat = np.ascontiguousarray(np.vstack([np.hstack([a, b]) for a, b in self.levels]))
        self.starts = np.cumsum([0] + [len(a) for a, _ in self.levels]).astype(np.int64)
        self.prim6 = np.ascontiguousarray(np.hstack([lo, hi]))

    def descend(self, p: np.ndarray, beam: int = 4) -> tuple[np.ndarray, np.ndarray]:
        """(point index, primitive index) for the primitives of a few leaves per point: going down, each point keeps
        its `beam` closest boxes of every level. Any primitive's distance is an upper bound; the closest of these is
        usually the distance itself, which keeps the exact search (nearest_in_boxes) small."""
        pi = np.arange(len(p))
        ni = np.zeros(len(p), dtype=np.int64)
        for k in range(1, len(self.levels)):
            lo, hi = self.levels[k]
            c1 = 2 * ni + 1
            ok = c1 < len(lo)
            pi, ni = np.r_[pi, pi[ok]], np.r_[2 * ni, c1[ok]]
            q = p[pi]
            d = np.maximum(np.maximum(lo[ni] - q, q - hi[ni]), 0.0)
            o = np.lexsort((np.einsum("ij,ij->i", d, d), pi))
            pi, ni = pi[o], ni[o]
            start = np.r_[True, pi[1:] != pi[:-1]]
            rank = np.arange(len(pi)) - np.maximum.accumulate(np.where(start, np.arange(len(pi)), 0))
            keep = rank < beam
            pi, ni = pi[keep], ni[keep]
        j = ni[:, None] * self.LEAF + np.arange(self.LEAF)[None, :]
        ok = j < self.m
        return np.repeat(pi, ok.sum(1)), self.order[j[ok]]

def pick(a: np.ndarray, d: np.ndarray, tid: np.ndarray, n: int, tie: float, sub: np.ndarray | None = None) -> np.ndarray:
    """Of candidates (point a[i], distance d[i], triangle id tid[i]), each point's choice: among its candidates within
    `tie` of its smallest distance, the one of the lowest triangle id (the smallest distance of that triangle's).
    Returns the candidates' indices, one per point that has any; a last tie goes to the lowest `sub` (or the first). Distances that close are the same distance measured
    through another triangle's arithmetic (on an edge two triangles share); the lowest id makes the answer the same
    whichever way the search went."""
    if not len(a):
        return np.zeros(0, dtype=np.int64)
    low = np.full(n, np.inf)
    np.minimum.at(low, a, d)
    near = np.flatnonzero(d <= low[a] + tie)
    tmin = np.full(n, np.iinfo(np.int64).max)
    np.minimum.at(tmin, a[near], tid[near])
    near = near[tid[near] == tmin[a[near]]]
    dmin = np.full(n, np.inf)
    np.minimum.at(dmin, a[near], d[near])
    near = near[d[near] == dmin[a[near]]]
    near = near[np.lexsort((sub[near] if sub is not None else near, a[near]))]
    first = np.r_[True, a[near][1:] != a[near][:-1]]
    return near[first]


def nearest_in_boxes(P: np.ndarray, R: np.ndarray, flat: np.ndarray, starts: np.ndarray, order: np.ndarray,
                     prim6: np.ndarray, A: np.ndarray, B: np.ndarray, C: np.ndarray, leaf: int, tid: np.ndarray,
                     tie: float):
    """For each point P[i], the closest of the triangles (A, B, C)[j] that are closer than R[i]: (distance (n,), closest
    point (n, 3), triangle (n,)); inf, 0 and -1 where none is. Of triangles within `tie` of the closest, the one of the
    lowest tid[j] (pick). The triangles are searched through a box tree (_Boxes): `flat` holds every level's boxes
    (lo, hi) root first, level k's node i at row starts[k] + i, with children 2i and 2i + 1 on the next level; a leaf
    node i holds the triangles order[leaf * i:leaf * (i + 1)]; prim6 is each triangle's own box.

    All points go down together (numpy over (point, node) pairs), keeping a node while its box is closer than R; then
    every triangle of the leaves reached whose own box is closer than R is measured."""
    P = np.asarray(P, dtype=np.float64)
    R2 = np.asarray(R, dtype=np.float64) ** 2
    n, m, nlev = len(P), len(order), len(starts) - 1
    pi = np.arange(n)
    ni = np.zeros(n, dtype=np.int64)
    for k in range(nlev):
        q = P[pi]
        b = flat[starts[k] + ni]
        d = np.maximum(np.maximum(b[:, :3] - q, q - b[:, 3:]), 0.0)
        keep = np.einsum("ij,ij->i", d, d) < R2[pi]
        pi, ni = pi[keep], ni[keep]
        if k < nlev - 1:                                 # both children, where the second exists
            c1 = 2 * ni + 1
            ok = c1 < starts[k + 2] - starts[k + 1]
            pi, ni = np.concatenate([pi, pi[ok]]), np.concatenate([2 * ni, c1[ok]])
    j = ni[:, None] * leaf + np.arange(leaf)[None, :]
    ok = j < m
    pi, ci = np.repeat(pi, ok.sum(1)), order[j[ok]]
    b = prim6[ci]
    q = P[pi]
    d = np.maximum(np.maximum(b[:, :3] - q, q - b[:, 3:]), 0.0)
    keep = np.einsum("ij,ij->i", d, d) < R2[pi]
    pi, ci = pi[keep], ci[keep]
    D = np.full(n, np.inf)
    Q = np.zeros((n, 3))
    TI = np.full(n, -1, dtype=np.int64)
    d = np.empty(len(pi))
    for s in range(0, len(pi), 400_000):
        a_, c_ = pi[s:s + 400_000], ci[s:s + 400_000]
        d[s:s + 400_000] = np.linalg.norm(closest_on_triangles(P[a_], A[c_], B[c_], C[c_]) - P[a_], axis=1)
    ok = np.flatnonzero(d < np.sqrt(R2[pi]))
    w = ok[pick(pi[ok], d[ok], np.asarray(tid)[ci[ok]], n, tie, sub=ci[ok])]
    a_, c_ = pi[w], ci[w]
    D[a_], TI[a_] = d[w], c_
    Q[a_] = closest_on_triangles(P[a_], A[c_], B[c_], C[c_])
    return D, Q, TI


class MeshDistance:
    """Distance from points to one triangle mesh."""

    PIECE = 2.0         # the box tree's pieces: triangles cut to at most this many sample spacings from their centre

    def __init__(self, V: np.ndarray, F: np.ndarray, spacing: float | None = None, k: int = 16):
        from scipy.spatial import cKDTree
        self.V, self.F, self.k = V, F, k
        if spacing is None:
            spacing = max(float(np.ptp(V, axis=0).max()) / 150, 1e-3)
        self.S, self.tri, self.spacing, self.cover = _sample_surface(V, F, spacing, cap=300_000)
        self.tree = cKDTree(self.S)
        self.eps = 1e-9 * max(float(np.ptp(V, axis=0).max()), 1.0)
        # bounding spheres: a triangle closer to p than d has a piece whose centre is within d + the piece's radius
        # of p. Long triangles are cut in pieces (halved across their longest edge, the distance to the pieces is the
        # distance to the triangle) so one ball query of small radius finds every candidate.
        pa, pb, pc, self.piece_of = _pieces(V, F, max(self.cover * self.PIECE, 1e-6))
        self.pa, self.pb, self.pc = pa, pb, pc
        # the exact search walks a bounding-box tree over the pieces (_Boxes). Boxes, not spheres: a point far from a
        # flat face has a ball of radius (distance + piece radius) that holds thousands of the face's pieces, while
        # every box but the few under the closest point is further away than the bound and is cut at once.
        self.near = 4 * self.cover
        self.boxes = _Boxes(np.minimum(np.minimum(pa, pb), pc), np.maximum(np.maximum(pa, pb), pc), (pa + pb + pc) / 3)

    def closest(self, P: np.ndarray, chunk: int = 20000,
                exact_above: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(distance (n,), closest point (n, 3), triangle (n,)). A point whose distance to its nearest candidates is
        already under `exact_above` keeps that distance (an upper bound: the exact one can only be smaller), which
        saves the exact search where two surfaces lie on each other."""
        P = np.asarray(P, dtype=np.float64)
        D = np.empty(len(P))
        Q = np.empty_like(P)
        TI = np.empty(len(P), dtype=np.int64)
        for s in range(0, len(P), chunk):
            D[s:s + chunk], Q[s:s + chunk], TI[s:s + chunk] = self._closest(P[s:s + chunk], exact_above)
        return D, Q, TI

    def _closest(self, p: np.ndarray, exact_above: float):
        from scipy.spatial import cKDTree
        V, F = self.V, self.F
        k = min(self.k, len(self.S))
        best = np.full(len(p), np.inf)
        bq = np.zeros_like(p)
        bt = np.zeros(len(p), dtype=np.int64)               # triangle
        bc = np.full(len(p), -1, dtype=np.int64)            # piece, where the bound came from one

        def take(a_, c_):                                   # exact distances to pieces c_ of points a_; keep the best
            for s2 in range(0, len(a_), 400_000):
                a2, c2 = a_[s2:s2 + 400_000], c_[s2:s2 + 400_000]
                q = closest_on_triangles(p[a2], self.pa[c2], self.pb[c2], self.pc[c2])
                d = np.linalg.norm(q - p[a2], axis=1)
                low = best.copy()
                np.minimum.at(low, a2, d)
                w = np.flatnonzero((d == low[a2]) & (d < best[a2]))   # each point's closest, where it is closer
                a2, c2 = a2[w], c2[w]
                best[a2], bq[a2], bt[a2], bc[a2] = d[w], q[w], self.piece_of[c2], c2

        def exact(idx):
            # a triangle closer than `best` has a piece whose bounding box is closer than `best`: the box tree gives
            # every such piece (and only pieces in boxes closer than the bound), each piece's own box sorts out the rest
            bx = self.boxes
            for s1 in range(0, len(idx), 4096):
                fs = idx[s1:s1 + 4096]
                d, q, c = nearest_in_boxes(p[fs], best[fs] + 2 * self.eps, bx.flat, bx.starts, bx.order, bx.prim6,
                                           self.pa, self.pb, self.pc, bx.LEAF, self.piece_of, self.eps)
                w = c >= 0                                  # every triangle near enough was measured: its choice holds
                f2 = fs[w]
                best[f2], bq[f2], bt[f2], bc[f2] = d[w], q[w], self.piece_of[c[w]], c[w]

        # 1. an upper bound: the triangles of the k nearest samples, searched only out to `near` (far from every
        # sample a k-d tree's nearest-neighbour search visits most of the tree)
        dn, nn = self.tree.query(p, k=k, distance_upper_bound=self.near)
        nn = nn.reshape(len(p), -1)
        # every triangle left out has all its samples at least as far as the k-th nearest (or `near`), and each of
        # its points within `spacing` of one of them: none is closer than that less the spacing
        lower = np.minimum(dn.reshape(len(p), -1)[:, -1], self.near) - self.cover
        miss = nn >= len(self.S)
        hit = ~miss[:, 0]
        nn = np.where(miss, nn[:, :1], nn)                  # a missing neighbour repeats the nearest
        h = np.flatnonzero(hit)
        if len(h):
            cand = self.tri[nn[h]]                          # (n, k) candidate triangles (with repeats)
            a_ = np.repeat(np.arange(len(h)), cand.shape[1])
            t_ = cand.ravel()
            q_ = closest_on_triangles(p[h][a_], V[F[t_, 0]], V[F[t_, 1]], V[F[t_, 2]])
            d_ = np.linalg.norm(q_ - p[h][a_], axis=1)
            w = pick(a_, d_, t_, len(h), self.eps)
            hb = h[a_[w]]
            best[hb], bq[hb], bt[hb] = d_[w], q_[w], t_[w]
        # 2. points with no sample that near: one in 16 (seeds) takes the pieces under its closest boxes as its bound
        # and is then searched exactly; the others start from the closest pieces of their nearest seeds (the distance
        # changes by at most as much as the point moves, and neighbouring points mostly share their closest piece)
        g = np.flatnonzero(~hit)
        done = np.zeros(len(p), dtype=bool)
        if len(g):
            seeds = g[::16] if len(g) > 64 else g
            take(*(lambda a, c: (seeds[a], c))(*self.boxes.descend(p[seeds])))
            exact(seeds)
            done[seeds] = True
            rest = g[~done[g]]
            if len(rest):
                kk = min(4, len(seeds))
                _, nb = cKDTree(p[seeds]).query(p[rest], k=kk)
                c = bc[seeds[nb.reshape(len(rest), -1)]]
                take(np.repeat(rest, kk), c.ravel())
        # 3. exact, where the bound is not already the distance (under `lower`). Points already within 1e-9 of the
        # size of the mesh of a triangle keep that distance (error below that), and so do points under `exact_above`.
        exact(np.flatnonzero((best > max(self.eps, exact_above)) & ~done & (best > lower)))
        return best, bq, bt


def hausdorff(VA, FA, VB, FB, spacing: float | None = None) -> dict:
    """Two-sided Hausdorff distance between meshes A and B, sampled at `spacing` (mm), with mean and 99th percentile."""
    diag = float(np.linalg.norm(np.ptp(np.vstack([VA, VB]), axis=0)))
    if spacing is None:
        spacing = max(diag / 300, 1e-3)
    SA, tA, spa = sample_surface(VA, FA, spacing)
    SB, tB, spb = sample_surface(VB, FB, spacing)
    dA = MeshDistance(VB, FB, spacing).closest(SA)[0]       # A's samples to B
    dB = MeshDistance(VA, FA, spacing).closest(SB)[0]       # B's samples to A
    wA, wB = sample_weights(VA, FA, tA), sample_weights(VB, FB, tB)
    sA, sB = area_stats(dA, wA), area_stats(dB, wB)
    both = area_stats(np.r_[dA, dB], np.r_[wA / max(wA.sum(), 1e-300), wB / max(wB.sum(), 1e-300)])
    return {"hausdorff_mm": float(max(dA.max(), dB.max())), "a_to_b_max_mm": float(dA.max()), "b_to_a_max_mm": float(dB.max()),
            "a_to_b_mean_mm": sA["mean_mm"], "b_to_a_mean_mm": sB["mean_mm"],
            "mean_mm": both["mean_mm"], "rms_mm": both["rms_mm"], "p95_mm": both["p95_mm"], "p99_mm": both["p99_mm"],
            "weighting": "area (each sample counts for the surface it stands for; both surfaces count equally)",
            "samples": int(len(SA) + len(SB)), "sample_spacing_mm": round(float(max(spa, spb)), 4)}

# >>> fast-anything: form.recon.distance.closest_on_triangles >>>
# Uses the verified Rust port. FAST_ANYTHING_DISABLE=1 runs the Python above instead.
# Undo with:  fast-anything disable form.recon.distance.closest_on_triangles
def _fast_anything_load():
    import os, sys
    if os.environ.get("FAST_ANYTHING_DISABLE"):
        return None
    lib = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.fast/lib"))
    if lib not in sys.path:
        sys.path.append(lib)
    try:
        from fa_form_recon_distance_closest_on_triangles import closest_on_triangles
    except ImportError:
        return None
    return closest_on_triangles
closest_on_triangles = _fast_anything_load() or closest_on_triangles
del _fast_anything_load
# <<< fast-anything: form.recon.distance.closest_on_triangles <<<

# >>> fast-anything: form.recon.distance.nearest_in_boxes >>>
# Uses the Rust port (.fast/ports/form.recon.distance.nearest_in_boxes, written by hand and built by
# scripts/build_native.py like the fast-anything ports). FAST_ANYTHING_DISABLE=1 runs the Python above instead.
def _fast_anything_load():
    import os, sys
    if os.environ.get("FAST_ANYTHING_DISABLE"):
        return None
    lib = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.fast/lib"))
    if lib not in sys.path:
        sys.path.append(lib)
    try:
        from fa_form_recon_distance_nearest_in_boxes import nearest_in_boxes
    except ImportError:
        return None
    return nearest_in_boxes
nearest_in_boxes = _fast_anything_load() or nearest_in_boxes
del _fast_anything_load
# <<< fast-anything: form.recon.distance.nearest_in_boxes <<<
