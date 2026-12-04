"""Triangles of a mesh that cross each other: a hierarchical-grid broad phase and an exact narrow phase, numpy only.

    crossing(V, F, subset=None, deadline=None, progress=None) -> {"pairs": (k, 2) int array, "tested": n,
                                                                   "candidates": n, "complete": bool}

Broad phase: a hierarchical uniform grid (cells of c0, 2 c0, 4 c0, ...). Each triangle lives on the level whose cell
is at least the size of its axis-aligned box, so it is in at most eight cells there, and visits the coarser levels;
two triangles are a candidate when their boxes overlap, and each pair is taken once, in the cell holding the low
corner of the boxes' overlap. A dense patch of tiny triangles (a fillet's strips) gets small cells and a long sliver
a large one, so the work stays near proportional to the triangles. (A sphere-radius query over centroids grows with
the square of the longest triangle: a CAD tessellation's slivers made it hundreds of millions of pairs and an hour.)

Narrow phase, in the order of cost: triangles that share a vertex are not tested (they touch by construction); a
pair is dropped when the three corners of one lie strictly on one side of the other's plane, both ways (the first
test of Moller, "A fast triangle-triangle intersection test", J. Graphics Tools 2(2), 1997); what is left is decided
by the segment-triangle test of Moller and Trumbore ("Fast, minimum storage ray/triangle intersection", J. Graphics
Tools 2(1), 1997) on each of the six edges. Coplanar overlaps are not detected.

subset: a boolean mask of triangles; only pairs with at least one triangle in it are tested (a texture moves some
vertices; triangles that did not move cannot have started to cross each other). deadline: a time.monotonic() value;
past it the test stops and says so (complete False). progress(fraction, text): called after each level.
"""
from __future__ import annotations

import time

import numpy as np

CHUNK = 4_000_000               # candidate pairs handled at once (memory: about 100 bytes a pair)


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


def _entries(ilo, span, idx):
    """(triangle, cell) entries: each triangle in every cell of its box (ilo, span = cells per axis)."""
    cnt = span[:, 0] * span[:, 1] * span[:, 2]
    tri = np.repeat(idx, cnt)
    start = np.repeat(np.cumsum(cnt) - cnt, cnt)
    k = np.arange(len(tri), dtype=np.int64) - start
    sx, sy = span[tri, 0], span[tri, 1]
    c = ilo[tri] + np.stack([k % sx, (k // sx) % sy, k // (sx * sy)], axis=1)
    return tri, c


def _narrow(V, F, A, B, C, i, j, eps):
    """The candidate pairs (i, j) that cross, and how many were tested: shared vertices dropped, the plane-side
    rejection both ways, then the exact segment-triangle test on the six edges."""
    share = np.zeros(len(i), bool)
    for a in range(3):
        for b in range(3):
            share |= F[i, a] == F[j, b]
    i, j = i[~share], j[~share]
    tested = len(i)
    for first in (True, False):
        p, q = (i, j) if first else (j, i)
        nrm = np.cross(B[p] - A[p], C[p] - A[p])
        d = np.stack([np.einsum("ij,ij->i", nrm, X[q] - A[p]) for X in (A, B, C)], axis=1)
        tol = eps * np.linalg.norm(nrm, axis=1)[:, None]
        keep = ~(np.all(d > tol, axis=1) | np.all(d < -tol, axis=1))
        i, j = i[keep], j[keep]
    hit = np.zeros(len(i), bool)
    for (u, w) in ((0, 1), (1, 2), (2, 0)):
        hit |= _seg_tri(V[F[i, u]], V[F[i, w]], A[j], B[j], C[j])
        hit |= _seg_tri(V[F[j, u]], V[F[j, w]], A[i], B[i], C[i])
    return np.stack([np.minimum(i[hit], j[hit]), np.maximum(i[hit], j[hit])], axis=1), tested


def crossing(V: np.ndarray, F: np.ndarray, subset: np.ndarray | None = None, deadline: float | None = None,
             progress=None) -> dict:
    V = np.asarray(V, float)
    F = np.asarray(F, np.int64)
    n = len(F)
    if n < 2 or (subset is not None and not np.any(subset)):
        return {"pairs": np.zeros((0, 2), np.int64), "tested": 0, "candidates": 0, "complete": True}
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    lo = np.minimum(np.minimum(A, B), C)
    hi = np.maximum(np.maximum(A, B), C)
    ext = (hi - lo).max(axis=1)
    size = float((hi.max(0) - lo.min(0)).max()) or 1.0
    eps = 1e-9 * size
    sub = None if subset is None else np.asarray(subset, bool)
    take = np.arange(n)
    if sub is not None:                       # only triangles whose box comes near a subset triangle take part
        slo, shi = lo[sub].min(0) - eps, hi[sub].max(0) + eps
        take = np.nonzero(np.all((hi >= slo) & (lo <= shi), axis=1))[0]
    c0 = max(float(np.percentile(ext[take], 25)), size * 1e-6, 1e-9)
    level = np.maximum(np.ceil(np.log2(np.maximum(ext / c0, 1.0))), 0).astype(np.int64)
    base = lo.min(0) - eps
    lo_a = [np.ascontiguousarray(lo[:, a]) for a in range(3)]      # the box test reads one axis at a time
    hie_a = [np.ascontiguousarray(hi[:, a] + eps) for a in range(3)]
    levels = sorted(set(level[take].tolist()))
    hits, tested, cand, done = [], 0, 0, 0
    complete = True
    for L in levels:
        cell = c0 * (2.0 ** L)
        dims = np.floor((hi.max(0) - base) / cell).astype(np.int64) + 2

        def cells(t):
            ilo = np.floor((lo[t] - base) / cell).astype(np.int64)
            span = np.floor((hi[t] - base) / cell).astype(np.int64) - ilo + 1
            k, c = _entries(ilo, span, np.arange(len(t)))
            return t[k], (c[:, 0] * dims[1] + c[:, 1]) * dims[2] + c[:, 2]
        rt, rk = cells(take[level[take] == L])           # residents of this level
        o = np.argsort(rk, kind="stable")
        rt, rk = rt[o], rk[o]
        vt, vk = cells(take[level[take] <= L])           # visitors: this level and every finer one
        left = np.searchsorted(rk, vk, "left")
        cnt = np.searchsorted(rk, vk, "right") - left
        keep = cnt > 0
        vt, vk, left, cnt = vt[keep], vk[keep], left[keep], cnt[keep]
        cum = np.cumsum(cnt)
        cand += int(cum[-1]) if len(cum) else 0
        e0 = 0
        while e0 < len(vt):
            if deadline is not None and time.monotonic() > deadline:
                complete = False
                break
            b0 = cum[e0 - 1] if e0 else 0
            e1 = max(int(np.searchsorted(cum, b0 + CHUNK, side="right")), e0 + 1)
            c = cnt[e0:e1]
            rep = np.repeat(np.arange(e0, e1), c)
            off = np.arange(len(rep), dtype=np.int64) - np.repeat(np.cumsum(c) - c, c)
            i, j, ck = vt[rep], rt[left[rep] + off], vk[rep]
            e0 = e1
            # each pair once: a visitor from a finer level, or two residents in index order; boxes that overlap;
            # counted in the cell of the overlap's low corner only
            ok = (level[i] < L) | (i < j)
            i, j, ck = i[ok], j[ok], ck[ok]
            for a in range(3):          # one axis at a time, on contiguous columns: most pairs leave at the first
                ok = (lo_a[a][i] <= hie_a[a][j]) & (lo_a[a][j] <= hie_a[a][i])
                i, j, ck = i[ok], j[ok], ck[ok]
            oc = np.floor((np.maximum(lo[i], lo[j]) - base) / cell).astype(np.int64)
            ok = ((oc[:, 0] * dims[1] + oc[:, 1]) * dims[2] + oc[:, 2]) == ck
            i, j = i[ok], j[ok]
            if sub is not None:
                ok = sub[i] | sub[j]
                i, j = i[ok], j[ok]
            if len(i):
                h, t = _narrow(V, F, A, B, C, i, j, eps)
                tested += t
                if len(h):
                    hits.append(h)
        if not complete:
            break
        done += 1
        if progress is not None:
            progress(done / len(levels), f"self-intersection test: grid level {done} of {len(levels)}, "
                                         f"{tested:,} pairs tested")
    pairs = np.unique(np.concatenate(hits), axis=0) if hits else np.zeros((0, 2), np.int64)
    return {"pairs": pairs, "tested": int(tested), "candidates": int(cand), "complete": complete}
