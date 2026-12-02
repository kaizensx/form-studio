"""A scan put onto the design: a coarse pose from the principal axes, then point-to-plane ICP.

    coarse   principal component analysis of both surfaces (area-weighted samples): the centroids are matched and
             the axes of inertia aligned. An axis has two signs, so the four proper rotations (determinant +1) are
             each refined by a few ICP steps and the best is kept; when two moments are within 5 %, the axes in
             that plane are ambiguous and the candidates are also turned in 30 degree steps about the third.
    fine     iterative closest point with the point-to-plane error (Chen and Medioni, "Object modelling by
             registration of multiple range images", Image Vision Comput. 10(3), 1992), linearised for small angles
             as Low ("Linear least-squares optimization for point-to-plane ICP surface registration", UNC TR04-004,
             2004). Closest points are exact (point to triangle, form/recon/distance.py). Pairs further than
             3 x the median distance, and the worst `trim` share, are left out of each step (a fixture, overspray or
             a support beside the part does not pull the fit), and the share used is reported.

The pose's standard uncertainty comes from the last step's normal equations, sigma^2 (A^T A)^-1, as a translation
(mm) and a rotation (degrees); at a point at distance d from the scan's centroid it adds about
sqrt(u_t^2 + (u_rot d)^2) to a deviation (stated in the deviation's uncertainty).

numpy and scipy.
"""
from __future__ import annotations

import math

import numpy as np


def _rot(w):
    """Rotation matrix of the rotation vector w (Rodrigues)."""
    th = float(np.linalg.norm(w))
    if th < 1e-15:
        return np.eye(3)
    k = w / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K


def sample(V, F, n=20000, seed=0):
    """Area-weighted points on the surface and their triangle normals."""
    rng = np.random.default_rng(seed)
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    cr = np.cross(B - A, C - A)
    ar = np.linalg.norm(cr, axis=1)
    t = rng.choice(len(F), size=n, p=ar / ar.sum())
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    P = A[t] + u[:, None] * (B[t] - A[t]) + v[:, None] * (C[t] - A[t])
    N = cr[t] / np.maximum(ar[t], 1e-30)[:, None]
    return P, N


def _pca(P):
    c = P.mean(axis=0)
    w, v = np.linalg.eigh(np.cov((P - c).T))
    return c, w[::-1], v[:, ::-1]


class Target:
    """The design's surface: exact closest points and triangle normals."""

    def __init__(self, V, F):
        from ..recon.distance import MeshDistance
        self.V, self.F = V, F
        self.md = MeshDistance(V, F)
        n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        self.N = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)

    def closest(self, P, exact: bool = True):
        """exact=False: the nearest of the triangles under the 16 nearest surface samples (an upper bound, within the
        sample spacing of the exact distance), so a pose far off costs no more than one near."""
        d, Q, t = self.md.closest(P, exact_above=0.0 if exact else np.inf)
        return d, Q, self.N[t]


def icp(P, target: Target, R=None, t=None, iters=60, trim=0.1, tol=1e-7, exact_last: int = 3, max_dist=None):
    """Point-to-plane ICP of points P onto target. Returns (R, t, record). Closest points are approximate until the
    pose settles, then exact for the last exact_last steps (0: never exact)."""
    R = np.eye(3) if R is None else R.copy()
    t = np.zeros(3) if t is None else t.copy()
    prev = None
    rec = {}
    exact_left = None
    for it in range(iters + exact_last):
        X = P @ R.T + t
        d, Q, N = target.closest(X, exact=exact_left is not None)
        med = float(np.median(d))
        keep = d <= max(3 * med, 1e-9) if max_dist is None else d <= max_dist
        if trim > 0 and keep.sum() > 50:
            cut = np.quantile(d[keep], 1 - trim)
            keep &= d <= cut
        Xk, Qk, Nk = X[keep], Q[keep], N[keep]
        A = np.hstack([np.cross(Xk, Nk), Nk])
        b = np.einsum("ij,ij->i", Qk - Xk, Nk)
        ATA = A.T @ A
        x = np.linalg.solve(ATA + 1e-12 * np.eye(6), A.T @ b)
        dR = _rot(x[:3])
        R = dR @ R
        t = dR @ t + x[3:]
        rms = float(np.sqrt(np.mean((b - A @ x) ** 2)))
        rec = {"iterations": it + 1, "rms_mm": rms, "used_share": float(keep.mean()), "ATA": ATA, "n": int(keep.sum())}
        settled = (prev is not None and abs(prev - rms) < tol * max(1.0, rms) and np.linalg.norm(x) < 1e-9) \
            or np.linalg.norm(x) < 1e-10 or it + 1 >= iters
        prev = rms
        if exact_left is not None:
            exact_left -= 1
            if exact_left <= 0 or (settled and exact_left < exact_last - 1):
                break
        elif settled:
            if exact_last <= 0:
                break
            exact_left = exact_last                      # the pose has settled: the last steps on exact distances
    s2 = rec["rms_mm"] ** 2 * rec["n"] / max(rec["n"] - 6, 1)
    cov = s2 * np.linalg.pinv(rec.pop("ATA"))
    rec["u_rotation_deg"] = math.degrees(math.sqrt(max(np.diag(cov)[:3].max(), 0.0)))
    rec["u_translation_mm"] = math.sqrt(max(np.diag(cov)[3:].max(), 0.0))
    return R, t, rec


def _candidates(Rs, w):
    out = list(Rs)
    if w[0] > 0 and (abs(w[0] - w[1]) / w[0] < 0.05 or abs(w[1] - w[2]) / max(w[1], 1e-30) < 0.05):
        ax = 2 if abs(w[0] - w[1]) / w[0] < 0.05 else 0
        for R in Rs:
            for k in range(1, 12):
                a = np.zeros(3)
                a[ax] = k * math.pi / 6
                out.append(R @ _rot(a))
    return out


def align(SV, SF, TV, TF, coarse: bool = True, n: int = 12000, trim: float = 0.1, R0=None, t0=None,
          target: Target | None = None) -> dict:
    """The pose (R, t) that puts the scan (SV, SF) onto the design (TV, TF): x_design = R x_scan + t. target: the
    design's Target when several starts share it."""
    target = target if target is not None else Target(TV, TF)
    P, _N = sample(SV, SF, n)
    tried = 0
    if R0 is not None:
        R, t, rec = icp(P, target, np.asarray(R0, float), np.asarray(t0 if t0 is not None else np.zeros(3), float), trim=trim)
        how = "given start, then point-to-plane ICP"
    elif coarse:
        Q, _M = sample(TV, TF, n, seed=1)
        cs, ws, vs = _pca(P)
        ct, wt, vt = _pca(Q)
        base = []
        for sx in (1, -1):
            for sy in (1, -1):
                S = np.diag([sx, sy, sx * sy])               # proper: determinant +1 with the frames' handedness
                Ms = vs.copy()
                if np.linalg.det(Ms) < 0:
                    Ms[:, 2] *= -1
                Mt = vt.copy()
                if np.linalg.det(Mt) < 0:
                    Mt[:, 2] *= -1
                base.append(Mt @ S @ Ms.T)
        best = None
        reach = 0.1 * float(np.linalg.norm(np.ptp(TV, axis=0)))      # pairs further apart are not the same surface
        sub = P[:: max(1, len(P) // 1200)]
        found = []
        for Rc in _candidates(base, ws):
            tried += 1
            tc = ct - Rc @ cs
            R1, t1, r1 = icp(sub, target, Rc, tc, iters=8, trim=0, exact_last=0, max_dist=reach)
            # ranked on every point, untrimmed: trimming would hide the very feature that tells two poses apart
            score = float(np.sqrt(np.mean(target.closest(sub @ R1.T + t1, exact=False)[0] ** 2)))
            found.append((R1, t1, score))
            if best is None or score < best[2]:
                best = (R1, t1, score)
        # coarse to fine: every pair within reach first (a small feature that fixes the pose about a symmetry, a
        # pocket on a cylinder, pulls it), then the robust pass that leaves a fixture or overspray out
        R, t, _r0 = icp(P[:: max(1, len(P) // 4000)], target, best[0], best[1], iters=30, trim=0, exact_last=0,
                        max_dist=reach / 4)
        R, t, rec = icp(P, target, R, t, trim=trim)
        how = f"principal axes ({tried} candidate poses), then point-to-plane ICP"
        # another pose, turned by more than 5 degrees, that fits as well: the part is symmetric and the scan's
        # orientation about that symmetry is not known from its shape
        alt = [f for f in found if f[2] <= 1.25 * best[2] + 1e-6
               and math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(f[0] @ best[0].T) - 1) / 2)))) > 5]
        if alt:
            rec["ambiguous"] = (f"{len(alt)} other pose(s) fit as well: the part looks symmetric, so which way round "
                                "the scan lies is not known from its shape alone (pick points on a feature that "
                                "breaks the symmetry, or give a start pose)")
    else:
        R, t, rec = icp(P, target, trim=trim)
        how = "as placed, then point-to-plane ICP"
    ang = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(R) - 1) / 2))))
    return {"R": R, "t": t, "rotation_deg": ang, "how": how, "icp": rec, "centroid": P.mean(axis=0)}


def transform(V, pose) -> np.ndarray:
    return np.asarray(V, float) @ np.asarray(pose["R"]).T + np.asarray(pose["t"])
