"""Signed deviation of an aligned scan from the design, its statistics and its regions, and the scan's wall thickness.

Deviation: for every scan vertex, the exact closest point on the design's surface (form/recon/distance.py); the sign
is + where the scan lies outside the design (material that should not be there) and - inside (material missing). The
sign is taken from the angle-weighted pseudo-normal of the closest feature (the face, or the edge or vertex when the
closest point is on one; Baerentzen and Aanaes, "Signed distance computation using the angle weighted
pseudonormal", IEEE TVCG 11(3), 2005), which is right at edges and corners where a face normal is not.

Uncertainty of a deviation (k = 1), stated with the map: sqrt(u_scan^2 + u_pose(d)^2 + u_cad^2), where u_scan is the
scan's accuracy (ASSUMED unless the person gives it), u_pose the alignment's at the point's distance d from the
scan's centroid (form/scan/align.py) and u_cad the design's tessellation chord (its triangles are that close to the
B-rep).

Regions: vertices beyond the tolerance, joined along the scan's edges into connected pieces: extra material or
missing material, with area, peak and where.

Wall thickness of a scan: from each vertex a ray inward along the area-weighted normal to the nearest opposite face
within 30 degrees of parallel (form/thickness.py's grid and ray cast, used on the scan's triangles); no reference
and no alignment. A ray that leaves through an open part of the scan has no answer and is counted, not guessed.
"""
from __future__ import annotations

import math

import numpy as np


def _pseudo_normals(V, F):
    """Angle-weighted vertex normals, edge normals (sum of the two face normals) and face normals."""
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    fn = np.cross(B - A, C - A)
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-30)
    vn = np.zeros_like(V)
    for i, (p, q, r) in enumerate(((A, B, C), (B, C, A), (C, A, B))):
        e1, e2 = q - p, r - p
        c = np.einsum("ij,ij->i", e1, e2) / np.maximum(np.linalg.norm(e1, axis=1) * np.linalg.norm(e2, axis=1), 1e-30)
        np.add.at(vn, F[:, i], fn * np.arccos(np.clip(c, -1, 1))[:, None])
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-30)
    E = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    key = E[:, 0].astype(np.int64) * len(V) + E[:, 1]
    uk, inv = np.unique(key, return_inverse=True)
    en = np.zeros((len(uk), 3))
    np.add.at(en, inv, np.tile(fn, (3, 1)))
    return fn, vn, en, inv.reshape(3, -1).T


def signed(P, V, F, md=None):
    """(signed distance, closest point, triangle) of points P to the closed mesh (V, F)."""
    from ..recon.distance import MeshDistance
    md = md or MeshDistance(V, F)
    d, Q, t = md.closest(P)
    fn, vn, en, te = _pseudo_normals(V, F)
    A, B, C = V[F[t, 0]], V[F[t, 1]], V[F[t, 2]]
    # barycentric coordinates of Q in its triangle
    v0, v1, v2 = B - A, C - A, Q - A
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-30)
    bv = (d11 * d20 - d01 * d21) / den
    bw = (d00 * d21 - d01 * d20) / den
    bu = 1 - bv - bw
    eps = 1e-6
    N = fn[t].copy()
    bar = np.stack([bu, bv, bw], 1)
    on_v = bar > 1 - eps
    for i in range(3):
        m = on_v[:, i]
        N[m] = vn[F[t[m], i]]
    zero = bar < eps
    edge_of = {0: 1, 1: 2, 2: 0}                        # bary i ~ 0: the edge opposite vertex i: (i+1, i+2)
    for i in range(3):
        m = zero[:, i] & ~on_v.any(1)
        side = edge_of[i]                                # te columns: 0 = (0,1), 1 = (1,2), 2 = (2,0)
        N[m] = en[te[t[m], side]]
    s = np.sign(np.einsum("ij,ij->i", P - Q, N))
    s[s == 0] = 1
    return d * s, Q, t


def stats(dev, tol: float) -> dict:
    a = np.abs(dev)
    return {"points": int(len(dev)), "mean_mm": round(float(dev.mean()), 5), "std_mm": round(float(dev.std()), 5),
            "rms_mm": round(float(np.sqrt((dev ** 2).mean())), 5), "min_mm": round(float(dev.min()), 5),
            "max_mm": round(float(dev.max()), 5),
            "p": {k: round(float(np.percentile(dev, q)), 5) for k, q in (("p1", 1), ("p5", 5), ("p50", 50), ("p95", 95), ("p99", 99))},
            "within_tol_share": round(float((a <= tol).mean()), 5), "tolerance_mm": tol}


def regions(V, F, dev, tol: float, area_min: float = 0.5, limit: int = 12) -> list:
    """Connected pieces of the scan beyond ±tol: extra (+) or missing (-) material."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    out = []
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    tri_area = np.linalg.norm(np.cross(B - A, C - A), axis=1) / 2
    v_area = np.zeros(len(V))                            # a third of each triangle to each of its vertices
    for i in range(3):
        np.add.at(v_area, F[:, i], tri_area / 3)
    for sign, name in ((1, "extra material"), (-1, "missing material")):
        hot = sign * dev > tol
        if not hot.any():
            continue
        E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
        E = E[hot[E[:, 0]] & hot[E[:, 1]]]
        n = len(V)
        g = coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(n, n))
        _k, lab = connected_components(g, directed=False)
        lab = np.where(hot, lab, -1)
        for L in np.unique(lab[lab >= 0]):
            vs = np.nonzero(lab == L)[0]
            ar = float(v_area[vs].sum())
            if ar < area_min:
                continue
            pk = vs[np.argmax(sign * dev[vs])]
            out.append({"kind": name, "area_mm2": round(ar, 3), "peak_mm": round(float(dev[pk]), 4),
                        "at": [round(float(x), 3) for x in V[pk]],
                        "box": [[round(float(x), 2) for x in V[vs].min(0)], [round(float(x), 2) for x in V[vs].max(0)]]})
    out.sort(key=lambda r: -r["area_mm2"])
    return out[:limit]


def uncertainty(V, pose_rec: dict | None, centroid, accuracy: dict, cad_chord: float) -> dict:
    u_t = (pose_rec or {}).get("u_translation_mm", 0.0)
    u_r = math.radians((pose_rec or {}).get("u_rotation_deg", 0.0))
    d = np.linalg.norm(np.asarray(V) - np.asarray(centroid), axis=1) if len(V) else np.zeros(1)
    u_pose = np.sqrt(u_t ** 2 + (u_r * d) ** 2)
    u = np.sqrt(accuracy["mm"] ** 2 + u_pose ** 2 + cad_chord ** 2)
    return {"k": 1, "u_max_mm": round(float(u.max()), 5), "u_median_mm": round(float(np.median(u)), 5),
            "scan_mm": accuracy["mm"], "scan_accuracy": accuracy, "pose_max_mm": round(float(u_pose.max()), 6),
            "cad_chord_mm": cad_chord,
            "formula": "u = sqrt(u_scan^2 + u_pose(d)^2 + u_cad^2) per point; u_pose from the ICP normal equations",
            "_per_point": u}


def thickness(V, F, cap: float = 30.0) -> dict:
    """The wall thickness at every scan vertex (NaN where a ray leaves through an opening or meets no wall)."""
    from .. import thickness as T
    V = np.asarray(V, float)
    F = np.asarray(F, np.int64)
    S, N, area, used = T._vertex_normals_and_samples(V, F)
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    sid = np.zeros(len(F), np.int64)
    grid = T._Grid(A, B, C, sid)
    TN = np.cross(B - A, C - A)
    TN /= np.maximum(np.linalg.norm(TN, axis=1, keepdims=True), 1e-30)
    t, _tri, _k, _opp = T._cast(S, -N, np.zeros(len(S), np.int64), (A, B - A, C - A, TN), grid, cap)
    t = np.where(used, t, np.nan)
    ok = np.isfinite(t)
    out = {"values": t, "measured_share": round(float(ok.mean()), 4)}
    if ok.any():
        out.update({"min_mm": round(float(np.nanmin(t)), 4), "p5_mm": round(float(np.nanpercentile(t, 5)), 4),
                    "median_mm": round(float(np.nanmedian(t)), 4), "max_mm": round(float(np.nanmax(t)), 4),
                    "thinnest_at": [round(float(x), 3) for x in V[int(np.nanargmin(t))]]})
    out["method"] = ("a ray from each vertex inward along its normal to the nearest opposite face within 30 degrees of "
                     f"parallel, up to {cap:g} mm (form/thickness.py's ray cast on the scan's triangles)")
    return out
