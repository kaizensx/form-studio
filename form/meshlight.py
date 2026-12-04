"""Light result meshes: what a map draws uniformly is drawn with few triangles.

A result map samples the part on a refined copy of its tessellation (form/analysis.py `refine`: each triangle split at
the middle of its longest edge until the edges are short). Where the map is uniform, a manufacturability status that
covers a whole face, a draft angle on a plane, the refinement buys nothing on screen and costs every frame: a bracket's
moulding overlay was 220 000 triangles, five frames a second drawn by the processor (Linux llvmpipe, 12-04).

`coarsen` takes the splits back where nothing differs. Two triangles that share an edge (u, v), with the third corners
w1 and w2, are one triangle (w1, w2, v) when u is the middle of w1–w2: the two halves of a split. The four points are
in one plane and the union covers exactly what the two did, so the shape does not change by a hair; with the same
colour, value and normal at the four corners (`key` equal) the picture does not either. A middle vertex is taken out
only with every triangle round it (both sides of the split edge), so the mesh stays joined as it was; the shortest
splits go first (the last made), one vertex per triangle a pass, until none is left.

    coarsen(P, T, key)       an indexed mesh; key per triangle (-1: keep as it is). Returns (T', parent): the merged
                             triangles in P's indices, parent[i] one of the input triangles it covers.
    coarsen_soup(Q, key)     three vertices a triangle (n, 3, 3), as the moulding overlay stores them. Returns
                             (Q', parent).
    vertex_key(*arrays)      one int per vertex, equal where every array's row is equal (colours, values, normals).
    triangle_key(T, vkey)    the vertex key where a triangle's three corners share it, else -1.
"""
from __future__ import annotations

import numpy as np


def vertex_key(*arrays) -> np.ndarray:
    """One integer per vertex, equal exactly where every given per-vertex array is equal (byte for byte: NaN equals
    NaN). The arrays are (n,) or (n, k), any dtype."""
    n = len(arrays[0])
    cols = [np.ascontiguousarray(a).reshape(n, -1).view(np.uint8).reshape(n, -1) for a in arrays]
    raw = np.ascontiguousarray(np.hstack(cols)) if len(cols) > 1 else np.ascontiguousarray(cols[0])
    _u, inv = np.unique(raw.view(np.dtype((np.void, raw.shape[1]))).ravel(), return_inverse=True)
    return inv.reshape(-1).astype(np.int64)


def triangle_key(T: np.ndarray, vkey: np.ndarray) -> np.ndarray:
    k = vkey[T]
    return np.where((k[:, 0] == k[:, 1]) & (k[:, 1] == k[:, 2]), k[:, 0], -1).astype(np.int64)


def coarsen(P: np.ndarray, T: np.ndarray, key: np.ndarray, max_passes: int = 64, rel_tol: float = 1e-5):
    P = np.asarray(P, np.float64)
    T = np.asarray(T, np.int64).copy()
    key = np.asarray(key, np.int64)
    parent = np.arange(len(T))
    if not len(T):
        return T, parent
    ext = float(np.abs(P).max()) if len(P) else 1.0
    eps = 4 * np.finfo(np.float32).eps * max(ext, 1.0)          # what a float32 file rounds a coordinate by
    nv = len(P)
    big = np.iinfo(np.int64).max
    # the refinement makes a point twice where two triangles split their common edge in different passes: the same
    # place is one vertex here (the triangles keep their own indices, so each keeps its own colour and value)
    _u, first_at, weld = np.unique(np.ascontiguousarray(P).view(np.dtype((np.void, P.dtype.itemsize * 3))).ravel(),
                                   return_index=True, return_inverse=True)
    weld = weld.reshape(-1)
    for _ in range(max_passes):
        k = key[parent]
        TW = weld[T]
        # every edge of every triangle: (low, high) vertex, the triangle, its third corner
        a = TW.ravel()
        b = TW[:, [1, 2, 0]].ravel()
        w = TW[:, [2, 0, 1]].ravel()
        tri = np.repeat(np.arange(len(T)), 3)
        lo, hi = np.minimum(a, b), np.maximum(a, b)
        code = lo * nv + hi
        order = np.argsort(code, kind="stable")
        code, lo, hi, w, tri = code[order], lo[order], hi[order], w[order], tri[order]
        same = code[1:] == code[:-1]
        # an edge shared by exactly two triangles of one key (not three: a seam of several sheets stays)
        i = np.flatnonzero(same & np.r_[True, ~same[:-1]] & np.r_[~same[1:], True])
        j = i + 1
        t1, t2, w1, w2, u0, v0 = tri[i], tri[j], w[i], w[j], lo[i], hi[i]
        ok = (k[t1] == k[t2]) & (k[t1] >= 0) & (w1 != w2)
        t1, t2, w1, w2, u0, v0 = t1[ok], t2[ok], w1[ok], w2[ok], u0[ok], v0[ok]
        if not len(t1):
            break
        A = P[first_at[w1]]
        AB = P[first_at[w2]] - A
        L2 = np.einsum("ij,ij->i", AB, AB)
        L = np.sqrt(L2)

        def halves(m):                       # m is the middle of w1–w2: the two are the halves of one triangle
            d = P[first_at[m]] - A
            s_ = np.einsum("ij,ij->i", d, AB) / np.maximum(L2, 1e-300)
            off = np.linalg.norm(d - s_[:, None] * AB, axis=1)
            return (np.abs(s_ - 0.5) * L <= rel_tol * L + eps) & (off <= rel_tol * L + eps) & (L2 > 0)
        mu, mv = halves(u0), halves(v0)
        good = mu | mv
        if not good.any():
            break
        mid = np.where(mu, u0, v0)[good]
        t1, t2, w1, w2, L2 = t1[good], t2[good], w1[good], w2[good], L2[good]
        # a middle vertex goes when every triangle round it is in one of its pairs, all along one line w1–w2 (a
        # split taken back whole: the mesh stays as joined as it was, no new T-junction). The shortest line first
        rank = np.empty(len(mid), np.int64)
        rank[np.lexsort((mid, L2))] = np.arange(len(mid))
        first = np.full(nv, big)
        np.minimum.at(first, mid, rank)
        line = np.minimum(w1, w2) * nv + np.maximum(w1, w2)
        line_of = np.full(nv, -1, np.int64)
        o = np.lexsort((-np.arange(len(mid)), L2))                          # the line of each middle's longest pair
        line_of[mid[o]] = line[o]
        on = line == line_of[mid]
        mid, t1, t2, w2, rank = mid[on], t1[on], t2[on], w2[on], rank[on]
        deg = np.bincount(TW.ravel(), minlength=nv)
        cnt = np.bincount(mid, minlength=nv)
        whole = 2 * cnt[mid] == deg[mid]
        mid, t1, t2, w2 = mid[whole], t1[whole], t2[whole], w2[whole]
        if not len(mid):
            break
        first = np.full(nv, big)
        np.minimum.at(first, mid, rank[whole])
        prio = first[mid]
        # two middles that share a triangle: the one first in line goes this pass
        best = np.full(len(T), big)
        np.minimum.at(best, t1, prio)
        np.minimum.at(best, t2, prio)
        lose = np.zeros(nv, bool)
        lose[mid[(best[t1] != prio) | (best[t2] != prio)]] = True
        go = ~lose[mid]
        if not go.any():
            break
        t1, t2, w2, mid = t1[go], t2[go], w2[go], mid[go]
        # t1 keeps its winding with its middle corner moved to w2's end (t2's own index of it); t2 goes
        w2own = T[t2][TW[t2] == w2[:, None]]
        T[t1] = np.where(TW[t1] == mid[:, None], w2own[:, None], T[t1])
        keepi = np.ones(len(T), bool)
        keepi[t2] = False
        T, parent = T[keepi], parent[keepi]
    return T, parent


def coarsen_soup(Q: np.ndarray, key: np.ndarray, **kw):
    """`coarsen` for triangles stored three vertices each (n, 3, 3). The corners are joined where they are the same
    point (bit for bit, as the refinement wrote them), merged, and written out three a triangle again."""
    Q = np.asarray(Q)
    n = len(Q)
    if not n:
        return Q.reshape(0, 3, 3), np.zeros(0, np.int64)
    flat = np.ascontiguousarray(Q.reshape(-1, 3))
    _u, first, inv = np.unique(flat.view(np.dtype((np.void, flat.dtype.itemsize * 3))).ravel(), return_index=True,
                               return_inverse=True)
    P = flat[first]
    T = inv.reshape(n, 3)
    T2, parent = coarsen(P, T, key, **kw)
    return P[T2].astype(Q.dtype), parent
