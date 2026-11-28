"""Process-grade meshes of a B-rep: watertight, conforming across face boundaries, near-equilateral and sliver-free,
at a target edge length that shortens where the surface curves. The mesh that textures, lattices, slicing and FEA
preparation need, not the one a viewer needs.

    mesh_design(st, project, target_mm, chord_mm)    the head's B-rep (worker: the kernel's tessellation, with the
                                                     B-rep face of every triangle), remeshed here
    mesh_step(st, path, target_mm, chord_mm)         a STEP file, the same way
    remesh(V, F, face, target_mm, chord_mm)          the method itself, numpy and scipy only

How (each step cited):
  1. A conforming start. OCCT's mesher discretises every B-rep edge once and both faces of the edge use that
     polygon, so after welding coincident nodes the mesh is closed across face boundaries. Every triangle keeps the
     index of its B-rep face: an edge between two faces is a feature edge, a vertex where the feature edges do not
     run through as one curve (or turn by more than 40 degrees) is a corner. This start, at a fine chord (a quarter
     of chord_mm), is also the reference surface every vertex is projected back onto.
  2. A sizing field. The chord height of an arc of radius r cut by a chord of length l is l^2 / (8 r) (the sagitta;
     e.g. Frey and George, "Mesh Generation", 2nd ed., Wiley 2008, sec. 14.2); a near-equilateral triangle of side l
     on that surface is furthest from it at its centroid, about l^2 / (6 r), so the edge that keeps the mesh within
     chord_mm of a surface of curvature k is l = sqrt(6 chord_mm / k). k is the largest normal curvature along the
     reference triangle's edges (Meyer et al. 2002); the target length is min(target_mm, that), never under min_mm
     (default target / 20).
  3. Isotropic remeshing (Botsch and Kobbelt, "A remeshing approach to multiresolution modeling", SGP 2004): five
     passes of split every edge longer than 4/3 of its target, collapse every edge shorter than 4/5 of it (when the
     link condition holds, no triangle turns over, no new edge comes out long, and a feature curve stays within
     chord_mm of where it was), flip edges inside one B-rep face to the Delaunay criterion (Lawson; the opposite
     angles sum to under 180 degrees), and tangential relaxation projected back onto the reference: a vertex inside a
     face onto that face's reference triangles, a vertex on a feature curve onto that curve, a corner never moved.
     Feature edges are never flipped and never collapsed across, so a cube stays a cube and every triangle still
     knows its B-rep face.
  4. The numbers: min angle, aspect ratio, sliver share (form/texturing.quality), edge lengths against the target,
     the audit (closed, oriented, shells), and the deviation from the reference surface measured on vertices, edge
     midpoints and centroids (exact point-to-triangle distance), with the base tessellation's numbers beside them.

numpy and scipy; the B-rep is read in the kernel worker (op_procmesh).
"""
from __future__ import annotations

import math
import time

import numpy as np

CORNER_TURN_DEG = 40.0
PASSES = 5
VERSION = 1


class MeshError(ValueError):
    def __init__(self, msg: str, hint: str = ""):
        super().__init__(msg)
        self.hint = hint


# ---- topology helpers -------------------------------------------------------------------------------------------

def _edges(F):
    """(unique edges (k, 2) sorted, for each triangle side its edge index (m, 3))."""
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    S = np.sort(E, axis=1)
    U, inv = np.unique(S, axis=0, return_inverse=True)
    return U, inv.reshape(3, -1).T


def _edge_tris(F, te, k):
    """For each edge the (up to) two triangles on it (-1 where missing)."""
    m = len(F)
    et = -np.ones((k, 2), np.int64)
    flat = te.T.reshape(-1)
    tri = np.tile(np.arange(m), 3)
    order = np.argsort(flat, kind="stable")
    fe, ft = flat[order], tri[order]
    first = np.r_[True, fe[1:] != fe[:-1]]
    et[fe[first], 0] = ft[first]
    second = ~first
    et[fe[second], 1] = ft[second]
    return et


def _vt_csr(F, n):
    """vertex -> incident triangles, as CSR (ptr, idx)."""
    flat = F.reshape(-1)
    tri = np.repeat(np.arange(len(F)), 3)
    order = np.argsort(flat, kind="stable")
    ptr = np.zeros(n + 1, np.int64)
    np.add.at(ptr, flat + 1, 1)
    return np.cumsum(ptr), tri[order]


def _classify(V, F, face):
    """Per vertex: 0 interior, 1 on a feature curve, 2 corner; and the feature edges (k, 2)."""
    U, te = _edges(F)
    et = _edge_tris(F, te, len(U))
    a, b = et[:, 0], et[:, 1]
    feat = (b < 0) | (face[a] != face[np.maximum(b, 0)])
    n = len(V)
    deg = np.zeros(n, np.int64)
    np.add.at(deg, U[feat, 0], 1)
    np.add.at(deg, U[feat, 1], 1)
    kind = np.where(deg == 0, 0, np.where(deg == 2, 1, 2))
    # a feature curve that turns sharply at a vertex: a corner (the corner of a square hole on one face pair)
    fe = U[feat]
    if len(fe):
        ends = np.concatenate([fe, fe[:, ::-1]])
        order = np.argsort(ends[:, 0], kind="stable")
        ends = ends[order]
        two = np.nonzero(kind[ends[:, 0]] == 1)[0]
        if len(two):
            e2 = ends[two]
            first = e2[0::2]
            second = e2[1::2]
            if len(first) == len(second) and np.all(first[:, 0] == second[:, 0]):
                d1 = V[first[:, 1]] - V[first[:, 0]]
                d2 = V[second[:, 1]] - V[second[:, 0]]
                c = np.einsum("ij,ij->i", d1, d2) / np.maximum(np.linalg.norm(d1, axis=1) * np.linalg.norm(d2, axis=1), 1e-30)
                sharp = c > -math.cos(math.radians(CORNER_TURN_DEG))
                kind[first[sharp, 0]] = 2
    # a vertex touching three or more faces is a corner
    vt_ptr, vt = _vt_csr(F, n)
    cnt = np.diff(vt_ptr)
    fv = face[vt]
    owner = np.repeat(np.arange(n), cnt)
    pairs = np.unique(np.stack([owner, fv], 1), axis=0)
    nf = np.bincount(pairs[:, 0], minlength=n)
    kind[nf >= 3] = 2
    return kind, U, feat, et


# ---- the reference surface --------------------------------------------------------------------------------------

class Reference:
    """The fine start mesh: closest points on one face's triangles, on one feature curve, and the sizing field."""

    def __init__(self, V, F, face, target, chord, min_len):
        from scipy.spatial import cKDTree
        from .recon.distance import MeshDistance
        self.V, self.F, self.face = V, F, face
        self.md = MeshDistance(V, F)
        self.per_face: dict = {}
        cen = V[F].mean(axis=1)
        self.ctree = cKDTree(cen)
        # curvature per triangle: the normal curvature along each of its edges, k = 2 n.(x_j - x_i) / |x_j - x_i|^2,
        # with the vertex normal of that B-rep face (Meyer, Desbrun, Schroder and Barr, "Discrete differential-
        # geometry operators for triangulated 2-manifolds", VisMath 2002); the largest of the six
        fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        nf = int(face.max()) + 1 if len(face) else 1
        key = (F.astype(np.int64) * nf + face[:, None]).reshape(-1)
        uk, kinv = np.unique(key, return_inverse=True)
        vn = np.zeros((len(uk), 3))
        np.add.at(vn, kinv, np.repeat(fn, 3, axis=0))
        vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-30)
        N = vn[kinv].reshape(-1, 3, 3)
        kap = np.zeros(len(F))
        for i, j in ((0, 1), (1, 2), (2, 0), (1, 0), (2, 1), (0, 2)):
            d = V[F[:, j]] - V[F[:, i]]
            kap = np.maximum(kap, 2 * np.abs(np.einsum("ij,ij->i", N[:, i], d)) / np.maximum(np.einsum("ij,ij->i", d, d), 1e-30))
        U, te = _edges(F)
        et = _edge_tris(F, te, len(U))
        with np.errstate(divide="ignore"):
            L = np.where(kap > 1e-9, np.sqrt(6.0 * chord / np.maximum(kap, 1e-30)), np.inf)
        self.size_tri = np.clip(L, min_len, target)
        self.kappa = kap
        # feature curves: reference segments between two faces, grouped by the face pair
        feat = (et[:, 1] < 0) | (face[et[:, 0]] != face[np.maximum(et[:, 1], 0)])
        self.seg = U[feat]
        fa, fb = face[et[feat, 0]], np.where(et[feat, 1] >= 0, face[np.maximum(et[feat, 1], 0)], -1)
        self.seg_pair = np.sort(np.stack([fa, fb], 1), axis=1)
        mid = V[self.seg].mean(axis=1)
        self.stree = cKDTree(mid) if len(mid) else None

    def size(self, P):
        return self.size_tri[self.md.closest(P)[2]]

    def on_face(self, P, f):
        """Closest points of P on the reference triangles of face f."""
        from .recon.distance import MeshDistance
        _d, Q, tri = self.md.closest(P)
        bad = self.face[tri] != f
        if bad.any():
            md = self.per_face.get(f)
            if md is None:
                sub = self.F[self.face == f]
                md = self.per_face[f] = MeshDistance(self.V, sub) if len(sub) else None
            if md is not None:
                Q[bad] = md.closest(P[bad])[1]
        return Q

    def on_curve(self, P, pairs):
        """Closest points of P[i] on the reference feature segments of face pair pairs[i] (among the 16 nearest)."""
        if self.stree is None or not len(P):
            return P
        k = min(16, len(self.seg))
        _d, idx = self.stree.query(P, k=k)
        idx = np.atleast_2d(idx).reshape(len(P), -1)
        A, B = self.V[self.seg[idx, 0]], self.V[self.seg[idx, 1]]
        D = B - A
        t = np.clip(np.einsum("ijk,ijk->ij", P[:, None, :] - A, D) / np.maximum(np.einsum("ijk,ijk->ij", D, D), 1e-30), 0, 1)
        Q = A + t[..., None] * D
        d = np.linalg.norm(Q - P[:, None, :], axis=2)
        wrong = np.any(self.seg_pair[idx] != pairs[:, None, :], axis=2)
        d = np.where(wrong, np.inf, d)
        j = np.argmin(d, axis=1)
        out = Q[np.arange(len(P)), j]
        none = ~np.isfinite(d[np.arange(len(P)), j])
        out[none] = P[none]
        return out


# ---- the operations ---------------------------------------------------------------------------------------------

def _split(V, F, face, Lv, size=None, factor=4 / 3, budget=6_000_000):
    """Split (at the midpoint) every edge longer than factor x its target, watertight (decided per edge, as
    form/craft/meshtex.split_long_edges does with one threshold)."""
    for _ in range(12):
        U, te = _edges(F)
        L = np.linalg.norm(V[U[:, 0]] - V[U[:, 1]], axis=1)
        tgt = 0.5 * (Lv[U[:, 0]] + Lv[U[:, 1]])
        split = L > factor * tgt
        if not split.any() or len(F) + 3 * int(split.sum()) > budget:
            return V, F, face, Lv
        mid = -np.ones(len(U), np.int64)
        mid[split] = len(V) + np.arange(int(split.sum()))
        mids = (V[U[split, 0]] + V[U[split, 1]]) / 2
        V = np.concatenate([V, mids])
        Lv = np.concatenate([Lv, size(mids) if size is not None else np.minimum(Lv[U[split, 0]], Lv[U[split, 1]])])
        m = mid[te]
        code = (m[:, 0] >= 0) * 1 + (m[:, 1] >= 0) * 2 + (m[:, 2] >= 0) * 4
        v0, v1, v2 = F[:, 0], F[:, 1], F[:, 2]
        m0, m1, m2 = m[:, 0], m[:, 1], m[:, 2]
        out, ofc = [], []

        def add(sel, *tris):
            for t in tris:
                out.append(np.stack([x[sel] for x in t], axis=1))
                ofc.append(face[sel])
        s = code == 0; add(s, (v0, v1, v2))
        s = code == 1; add(s, (v0, m0, v2), (m0, v1, v2))
        s = code == 2; add(s, (v0, v1, m1), (v0, m1, v2))
        s = code == 4; add(s, (v0, v1, m2), (m2, v1, v2))
        s = code == 3; add(s, (m0, v1, m1), (v0, m0, m1), (v0, m1, v2))
        s = code == 6; add(s, (m1, v2, m2), (v0, v1, m1), (v0, m1, m2))
        s = code == 5; add(s, (v0, m0, m2), (m0, v1, v2), (m0, v2, m2))
        s = code == 7; add(s, (v0, m0, m2), (m0, v1, m1), (m2, m1, v2), (m0, m1, m2))
        F = np.concatenate(out).astype(np.int64)
        face = np.concatenate(ofc)
    return V, F, face, Lv


def _tri_normal(V, t):
    n = np.cross(V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]])
    return n


def _collapse(V, F, face, Lv, chord, factor=4 / 5):
    """Collapse short edges (see the module's doc), an independent set per pass. Returns V, F, face, Lv, count."""
    n = len(V)
    kind, U, feat, et = _classify(V, F, face)
    L = np.linalg.norm(V[U[:, 0]] - V[U[:, 1]], axis=1)
    tgt = 0.5 * (Lv[U[:, 0]] + Lv[U[:, 1]])
    short = np.nonzero(L < factor * tgt)[0]
    if not len(short):
        return V, F, face, Lv, 0
    short = short[np.argsort(L[short])]
    ptr, vt = _vt_csr(F, n)
    locked = np.zeros(n, bool)
    dead_t = np.zeros(len(F), bool)
    alive_v = np.ones(n, bool)
    F = F.copy()
    done = 0
    cos_ok = 0.2
    for e in short.tolist():
        a, b = int(U[e, 0]), int(U[e, 1])
        if locked[a] or locked[b]:
            continue
        ka, kb = int(kind[a]), int(kind[b])
        isf = bool(feat[e])
        # which end goes (r) and which stays (k)
        if ka == 0 and kb == 0:
            r, k = (a, b)
        elif ka == 0:
            r, k = a, b
        elif kb == 0:
            r, k = b, a
        elif isf and ka == 1 and kb >= 1:
            r, k = a, b
        elif isf and kb == 1 and ka >= 1:
            r, k = b, a
        else:
            continue
        if ka == 0 and kb == 0 and a > b:
            r, k = b, a
        tr = vt[ptr[r]:ptr[r + 1]]
        tr = tr[~dead_t[tr]]
        tk = vt[ptr[k]:ptr[k + 1]]
        tk = tk[~dead_t[tk]]
        shared = np.intersect1d(tr, tk)
        if len(shared) != 2:
            continue
        rest = np.setdiff1d(tr, shared)
        nr = np.unique(F[tr].reshape(-1))
        nk = np.unique(F[tk].reshape(-1))
        common = np.intersect1d(nr, nk)
        opp = np.setdiff1d(np.unique(F[shared].reshape(-1)), [r, k])
        if len(common) != len(opp) + 2 or not np.all(np.isin(opp, common)):
            continue                                            # the link condition (a pinch would follow)
        if np.any(locked[nr]):
            continue
        old = F[rest]
        new = np.where(old == r, k, old)
        n0, n1 = _tri_normal(V, old), _tri_normal(V, new)
        l0, l1 = np.linalg.norm(n0, axis=1), np.linalg.norm(n1, axis=1)
        if np.any(l1 <= 1e-14 * max(float(L[e]) ** 2, 1e-30)):
            continue
        if np.any(np.einsum("ij,ij->i", n0, n1) < cos_ok * l0 * l1):
            continue                                            # a triangle would turn over
        others = np.setdiff1d(nr, [r, k])
        if len(others) and np.any(np.linalg.norm(V[others] - V[k], axis=1) > (4 / 3) * np.minimum(Lv[others], Lv[k])):
            continue                                            # a long edge would come out
        if kind[r] == 1:                                        # a feature curve: the chord must stay close
            on = [x for x in others if kind[x] >= 1]
            fe_ = []
            for x in on:
                q = np.intersect1d(tr, vt[ptr[x]:ptr[x + 1]])
                q = q[~dead_t[q]]
                if len(q) and len(np.unique(face[q])) > 1:
                    fe_.append(x)
            if len(fe_) != 1:
                continue
            A, B, P = V[k], V[fe_[0]], V[r]
            D = B - A
            t = float(np.clip(np.dot(P - A, D) / max(float(np.dot(D, D)), 1e-30), 0, 1))
            if np.linalg.norm(A + t * D - P) > chord:
                continue
        F[rest] = new
        dead_t[shared] = True
        alive_v[r] = False
        locked[nr] = True
        done += 1
    F = F[~dead_t]
    face = face[~dead_t]
    used = np.zeros(n, bool)
    used[F.reshape(-1)] = True
    remap = -np.ones(n, np.int64)
    remap[used] = np.arange(int(used.sum()))
    return V[used], remap[F], face, Lv[used], done


def _angles_opp(V, F, et, U):
    """For each edge with two triangles, the two angles opposite it (radians)."""
    out = np.full((len(U), 2), np.nan)
    for s in (0, 1):
        t = et[:, s]
        ok = t >= 0
        T = F[t[ok]]
        u, w = U[ok, 0], U[ok, 1]
        # the third vertex
        third = T.sum(axis=1) - u - w
        p = V[third]
        a, b = V[u] - p, V[w] - p
        c = np.einsum("ij,ij->i", a, b) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-30)
        out[np.nonzero(ok)[0], s] = np.arccos(np.clip(c, -1, 1))
    return out


def _flip(V, F, face, rounds=4, max_normal_deg=20.0):
    """Lawson flips inside B-rep faces, an independent set per round (each triangle flips at most one edge)."""
    total = 0
    for _ in range(rounds):
        kind, U, feat, et = _classify(V, F, face)
        ok = (et[:, 1] >= 0) & ~feat
        opp = _angles_opp(V, F, et, U)
        gain = opp[:, 0] + opp[:, 1] - math.pi             # > 0: not locally Delaunay
        cand = np.nonzero(ok & (gain > 1e-6))[0]
        if not len(cand):
            break
        t0, t1 = et[cand, 0], et[cand, 1]
        u, w = U[cand, 0], U[cand, 1]
        c = F[t0].sum(1) - u - w
        d = F[t1].sum(1) - u - w
        n0, n1 = _tri_normal(V, F[t0]), _tri_normal(V, F[t1])
        cosn = np.einsum("ij,ij->i", n0, n1) / np.maximum(np.linalg.norm(n0, axis=1) * np.linalg.norm(n1, axis=1), 1e-30)
        good = cosn > math.cos(math.radians(max_normal_deg))
        # the new edge must not exist already
        existing = set(map(tuple, U.tolist()))
        nd = np.sort(np.stack([c, d], 1), axis=1)
        good &= np.array([tuple(x) not in existing for x in nd.tolist()], bool) & (c != d)
        cand, t0, t1, u, w, c, d, g = cand[good], t0[good], t1[good], u[good], w[good], c[good], d[good], gain[cand[good]]
        if not len(cand):
            break
        # independent set: an edge flips when it is the best of both its triangles
        best = np.full(len(F), -np.inf)
        np.maximum.at(best, t0, g)
        np.maximum.at(best, t1, g)
        pick = (g >= best[t0]) & (g >= best[t1])
        # ties: keep one per triangle
        seen = np.zeros(len(F), bool)
        keep = []
        for i in np.nonzero(pick)[0].tolist():
            if not (seen[t0[i]] or seen[t1[i]]):
                seen[t0[i]] = seen[t1[i]] = True
                keep.append(i)
        keep = np.asarray(keep, np.int64)
        if not len(keep):
            break
        # orientation: in t0 the edge runs u->w or w->u; the new triangles keep the winding
        T0 = F[t0[keep]]
        kk_u, kk_w, kk_c, kk_d = u[keep], w[keep], c[keep], d[keep]
        pos_u = np.argmax(T0 == kk_u[:, None], axis=1)
        nxt = T0[np.arange(len(keep)), (pos_u + 1) % 3]
        fwd = nxt == kk_w                                   # t0 = (u, w, c) in order
        a1 = np.where(fwd[:, None], np.stack([kk_c, kk_u, kk_d], 1), np.stack([kk_c, kk_d, kk_u], 1))
        a2 = np.where(fwd[:, None], np.stack([kk_c, kk_d, kk_w], 1), np.stack([kk_c, kk_w, kk_d], 1))
        # no fold: the new triangles agree with the old pair's normal
        nref = _tri_normal(V, T0)
        if np.any(True):
            okk = (np.einsum("ij,ij->i", _tri_normal(V, a1), nref) > 0) & (np.einsum("ij,ij->i", _tri_normal(V, a2), nref) > 0)
            keep, a1, a2 = keep[okk], a1[okk], a2[okk]
        if not len(keep):
            break
        F = F.copy()
        F[t0[keep]] = a1
        F[t1[keep]] = a2
        total += len(keep)
    return F, total


def _relax(V, F, face, ref: Reference, lam=0.5):
    """Tangential relaxation, projected back onto the reference (see the module's doc)."""
    n = len(V)
    kind, U, feat, et = _classify(V, F, face)
    # uniform neighbour average
    S = np.zeros_like(V)
    cnt = np.zeros(n)
    np.add.at(S, U[:, 0], V[U[:, 1]])
    np.add.at(S, U[:, 1], V[U[:, 0]])
    np.add.at(cnt, U[:, 0], 1)
    np.add.at(cnt, U[:, 1], 1)
    # vertex normals
    fn = _tri_normal(V, F)
    vn = np.zeros_like(V)
    for i in range(3):
        np.add.at(vn, F[:, i], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-30)
    Vn = V.copy()
    inter = kind == 0
    q = S[inter] / np.maximum(cnt[inter], 1)[:, None]
    dv = q - V[inter]
    dv -= np.einsum("ij,ij->i", dv, vn[inter])[:, None] * vn[inter]
    Vn[inter] = V[inter] + lam * dv
    # feature curves: the average of the two feature neighbours
    fe = U[feat]
    Sf = np.zeros_like(V)
    cf = np.zeros(n)
    np.add.at(Sf, fe[:, 0], V[fe[:, 1]])
    np.add.at(Sf, fe[:, 1], V[fe[:, 0]])
    np.add.at(cf, fe[:, 0], 1)
    np.add.at(cf, fe[:, 1], 1)
    cv = (kind == 1) & (cf == 2)
    Vn[cv] = V[cv] + lam * (Sf[cv] / 2 - V[cv])
    # project back: a face's interior onto that face, a curve onto that curve
    ptr, vt = _vt_csr(F, n)
    first = vt[ptr[:-1].clip(max=len(vt) - 1)]
    vface = face[first]
    idx = np.nonzero(inter)[0]
    if len(idx):
        for f in np.unique(vface[idx]):
            sel = idx[vface[idx] == f]
            Vn[sel] = ref.on_face(Vn[sel], int(f))
    ci = np.nonzero(cv)[0]
    if len(ci):
        cntv = np.diff(ptr)
        pairs = np.zeros((len(ci), 2), np.int64)
        for j, v in enumerate(ci.tolist()):
            fs = np.unique(face[vt[ptr[v]:ptr[v] + cntv[v]]])
            pairs[j] = (fs[0], fs[-1]) if len(fs) >= 2 else (-1, fs[0])
        Vn[ci] = ref.on_curve(Vn[ci], np.sort(pairs, axis=1))
    # a move that turns a triangle over is undone
    n0 = fn
    n1 = _tri_normal(Vn, F)
    bad = np.einsum("ij,ij->i", n0, n1) <= 0
    if bad.any():
        Vn[np.unique(F[bad].reshape(-1))] = V[np.unique(F[bad].reshape(-1))]
    return Vn


# ---- the method -------------------------------------------------------------------------------------------------

def deviation(V, F, ref: Reference) -> dict:
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    P = np.vstack([V, (A + B) / 2, (B + C) / 2, (C + A) / 2, (A + B + C) / 3])
    if len(P) > 400_000:
        P = P[np.random.default_rng(0).choice(len(P), 400_000, replace=False)]
    d = ref.md.closest(P)[0]
    return {"max_mm": round(float(d.max()), 5), "p99_mm": round(float(np.percentile(d, 99)), 5),
            "mean_mm": round(float(d.mean()), 5), "points": int(len(P)),
            "evidence": "computed (vertices, edge midpoints and centroids against the reference tessellation; exact "
                        "point-to-triangle distance)"}


def remesh(V, F, face, target_mm: float, chord_mm: float = 0.02, min_mm: float | None = None,
           passes: int = PASSES, adaptive: bool = True, ref_chord_mm: float | None = None) -> tuple:
    """Remesh (V, F) with a B-rep face index per triangle. Returns (V, F, face, report)."""
    t0 = time.perf_counter()
    from .texturing import audit, quality
    V = np.asarray(V, float)
    F = np.asarray(F, np.int64)
    face = np.asarray(face, np.int64)
    if target_mm <= 0 or chord_mm <= 0:
        raise MeshError("target_mm and chord_mm must be positive.")
    diag = float(np.linalg.norm(np.ptp(V, axis=0)))
    if target_mm < diag / 3000:
        raise MeshError(f"A {target_mm:g} mm target on a {diag:.0f} mm part is over ten million triangles.",
                        "Give a larger target_mm.")
    min_len = float(min_mm) if min_mm else target_mm / 20.0
    ref = Reference(V, F, face, target_mm, chord_mm, min_len)
    base_q = quality(V, F)
    size = ref.size if adaptive else (lambda P: np.full(len(P), float(target_mm)))
    Lv = size(V)
    hist = []
    for k in range(passes):
        V, F, face, Lv = _split(V, F, face, Lv, size)
        nc = 0
        for _r in range(10):                     # independent sets until the short edges are gone (or stuck)
            V, F, face, Lv, c = _collapse(V, F, face, Lv, chord_mm)
            nc += c
            if c < max(20, 0.002 * len(F)):
                break
        F, nf = _flip(V, F, face)
        V = _relax(V, F, face, ref)
        Lv = size(V)
        hist.append({"pass": k + 1, "triangles": int(len(F)), "collapsed": int(nc), "flipped": int(nf)})
    F, nf = _flip(V, F, face)
    q = quality(V, F)
    au = audit(V, F, self_check=False)
    kind, U, feat, _et = _classify(V, F, face)
    L = np.linalg.norm(V[U[:, 0]] - V[U[:, 1]], axis=1)
    tg = 0.5 * (Lv[U[:, 0]] + Lv[U[:, 1]])
    rel = L / np.maximum(tg, 1e-30)
    rep = {"version": VERSION, "target_mm": float(target_mm), "chord_mm": float(chord_mm), "min_mm": round(min_len, 5),
           "adaptive": bool(adaptive), "triangles": int(len(F)), "vertices": int(len(V)),
           "faces": int(len(np.unique(face))), "feature_edges": int(feat.sum()), "corners": int((kind == 2).sum()),
           "quality": q, "base_quality": base_q,
           "edge_vs_target": {"within_0.5_to_1.5": round(float(((rel > 0.5) & (rel < 1.5)).mean()), 4),
                              "mean": round(float(rel.mean()), 4), "p1": round(float(np.percentile(rel, 1)), 4),
                              "p99": round(float(np.percentile(rel, 99)), 4)},
           "watertight": bool(au["closed"]), "oriented": bool(au["oriented"]), "shells": au["shells"],
           "open_edges": au["open_edges"], "non_manifold_edges": au["non_manifold_edges"],
           "volume_mm3": au["volume_mm3"], "deviation": deviation(V, F, ref),
           "reference": ("the kernel's tessellation at a fine chord" + (f" ({ref_chord_mm:g} mm)" if ref_chord_mm else "")
                         + ": every vertex is projected onto it, so the mesh is within that chord plus the deviation "
                           "stated of the B-rep"),
           "passes": hist, "seconds": round(time.perf_counter() - t0, 2),
           "method": "isotropic remeshing (Botsch and Kobbelt 2004) on a sagitta sizing field, B-rep feature edges "
                     "and corners kept"}
    rep["headline"] = (f"{len(F):,} triangles at {target_mm:g} mm"
                       + (f" (curvature-adaptive to {chord_mm:g} mm chord)" if adaptive else "")
                       + f": min angle {q['min_angle_deg']:.1f}° (kernel tessellation {base_q['min_angle_deg']:.1f}°), "
                       f"slivers {q['sliver_share'] * 100:.2f} % (start {base_q['sliver_share'] * 100:.1f} %), "
                       + ("watertight" if au["closed"] and au["oriented"] else "NOT watertight")
                       + f", within {rep['deviation']['max_mm']:.3f} mm of the reference")
    return V, F, face, rep


# ---- the B-rep side (kernel worker) -----------------------------------------------------------------------------

def weld_tagged(T: np.ndarray, tag: np.ndarray, tol: float):
    """Triangles (m, 3, 3) welded on a tol grid; triangles that collapse are dropped with their tags."""
    from .craft.meshtex import weld
    P = T.reshape(-1, 3)
    I = np.arange(len(P)).reshape(-1, 3)
    V, F, keep = weld(P, I, tol)
    F, tag = F[keep], tag[keep]
    used = np.unique(F)
    remap = -np.ones(len(V), np.int64)
    remap[used] = np.arange(len(used))
    return V[used], remap[F], tag


def brep_triangles(shape, chord: float, ang: float = 0.2):
    """(V, F, face index per triangle, face kinds) of a B-rep, welded: conforming across faces (worker only)."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_REVERSED
    from build123d import Shape
    from OCP.TopLoc import TopLoc_Location
    w = getattr(shape, "wrapped", shape)
    BRepMesh_IncrementalMesh(w, float(chord), False, float(ang), True)
    faces = [x.wrapped for x in (shape if hasattr(shape, "faces") else Shape.cast(w)).faces()]
    tris, fid, kinds, missing = [], [], [], 0
    for i in range(1, len(faces) + 1):
        f = faces[i - 1]
        try:
            kinds.append(str(BRepAdaptor_Surface(f).GetType()).split(".")[-1].replace("GeomAbs_", "").lower())
        except Exception:                                    # noqa: BLE001
            kinds.append("other")
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f, loc)
        if tri is None or tri.NbTriangles() == 0:
            missing += 1
            continue
        tr = loc.Transformation()
        P = np.empty((tri.NbNodes(), 3))
        for k in range(1, tri.NbNodes() + 1):
            q = tri.Node(k).Transformed(tr)
            P[k - 1] = (q.X(), q.Y(), q.Z())
        T = np.array([tri.Triangle(k).Get() for k in range(1, tri.NbTriangles() + 1)], np.int64) - 1
        if f.Orientation() == TopAbs_REVERSED:
            T = T[:, [0, 2, 1]]
        tris.append(P[T])
        fid.append(np.full(len(T), i - 1, np.int64))
    if not tris:
        raise MeshError("The shape has no faces to mesh.")
    Tall = np.concatenate(tris)
    face = np.concatenate(fid)
    V, F, face = weld_tagged(Tall, face, max(chord * 1e-3, 1e-7))
    return V, F, face, {"faces": len(faces), "faces_unmeshed": missing,
                        "surface_kinds": {k: kinds.count(k) for k in sorted(set(kinds))}}


def _mesh_shape(shape, target_mm, chord_mm, adaptive, out):
    t0 = time.perf_counter()
    ref_chord = chord_mm / 4.0
    V, F, face, binfo = brep_triangles(shape, ref_chord, 0.15)
    if not target_mm or target_mm <= 0:                  # auto: 1/60 of the part's largest size, at least 0.3 mm
        target_mm = round(max(float(np.ptp(V, axis=0).max()) / 60.0, 0.3), 2)
    W, G, fc, rep = remesh(V, F, face, target_mm, chord_mm, adaptive=adaptive, ref_chord_mm=ref_chord)
    rep["brep"] = binfo
    rep["seconds_total"] = round(time.perf_counter() - t0, 2)
    if out:
        from .texturing import write
        rep["file"] = write(out, W, G, "Form Studio process mesh")
        np.savez_compressed(str(out) + ".npz", V=W.astype(np.float32), F=G.astype(np.uint32), face=fc.astype(np.uint32))
    return rep


def op_procmesh(key, recipe_id, values, target_mm=1.0, chord_mm=0.02, adaptive=True, out=None, tol=0.05):
    from . import kernel
    model = kernel._get_near(key, recipe_id, values, tol)
    return _mesh_shape(model["shape"], target_mm, chord_mm, adaptive, out)


def op_procmesh_step(path, target_mm=1.0, chord_mm=0.02, adaptive=True, out=None):
    from build123d import import_step
    return _mesh_shape(import_step(str(path)), target_mm, chord_mm, adaptive, out)


KERNEL_OPS = {"procmesh": op_procmesh, "procmesh_step": op_procmesh_step}


# ---- callers ----------------------------------------------------------------------------------------------------

def mesh_design(st, project: str, target_mm: float = 1.0, chord_mm: float = 0.02, adaptive: bool = True,
                out: str | None = None) -> dict:
    """The head's B-rep as a process-grade mesh (STL or 3MF at `out`), with its quality numbers."""
    from .studio import StudioError
    p = st.load(project)
    rev = st.rev(p)
    r = st._k("procmesh", timeout=1800, key=st.keys(p)["geometry"], recipe_id=st.rid(p), values=rev["values"], p=p,
              target_mm=float(target_mm), chord_mm=float(chord_mm), adaptive=bool(adaptive), out=out)
    if isinstance(r, dict) and r.get("error"):
        raise StudioError(r["error"], r.get("hint", ""))
    return {**r, "project": p["id"], "rev": p["head"]}


def mesh_step(st, path: str, target_mm: float = 1.0, chord_mm: float = 0.02, adaptive: bool = True,
              out: str | None = None) -> dict:
    from .studio import StudioError
    r = st._k("procmesh_step", timeout=1800, path=str(path), target_mm=float(target_mm), chord_mm=float(chord_mm),
              adaptive=bool(adaptive), out=out)
    if isinstance(r, dict) and r.get("error"):
        raise StudioError(r["error"], r.get("hint", ""))
    return r
