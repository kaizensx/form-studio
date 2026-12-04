"""Where the camera was, and the part's top face told from its visible side wall, for a flat part photographed at an
angle.

A part of thickness t lies on a table. Seen at an angle, its outline in the photo is not its face: it is the union of
the bottom face, the top face and the side wall between them. On the table's plane (after the card's homography, or
after turning the picture square on) a point at height z appears where the ray from the camera through it meets the
table:

    q = N + (g - N) H / (H - z)

with N the point of the table under the camera (the nadir) and H the camera's height above the table (pinhole
camera; Hartley and Zisserman 2004, ch. 8). The top face is the bottom face scaled by H / (H - t) away from the nadir,
and the vertical edges are segments along lines through the nadir. So each point of the outline belongs to the
bottom rim where the part's outward normal faces the nadir, to the top rim where it faces away (mapped back by
q -> N + (q - N)(H - t) / H), and to a vertical edge where it is radial (dropped): the face comes back exactly for a
prism, without a template and without guessing.

The camera:
  card     the card's four corners give the table's homography G (mm to pixels). With square pixels and the principal
           point at the picture's centre, G = K [r1 r2 t] with r1 . r2 = 0 and |r1| = |r2| gives the focal length
           (Zhang 2000, one unknown), then R, t and the camera centre C = -R^T t: the nadir and the height.
  no card  the camera is turned square on to the table by the rotation homography K R K^-1 (a pure rotation of a
           pinhole camera), its tilt and direction found where what is round on the part (round ends, see-through
           holes) comes out round, each rim fitted on its own so the side wall does not bias the tilt. The focal
           length from the photo's EXIF (35 mm equivalent) when it has one, otherwise the one that makes the rims
           roundest among a phone camera's range, said as assumed.

numpy only."""
from __future__ import annotations

import math

import numpy as np

PHONE_F = 0.78                     # assumed: a phone's main camera, about 26 mm (35 mm equivalent), x the long side


# ── the card's four corners, seen in perspective ─────────────────────────────────────────────────────────────────

def quad_corners(P: np.ndarray):
    """The four corners of a quadrilateral outline (a card seen at an angle: any convex four-sided shape, rounded
    corners allowed), where its fitted sides meet, in order round it: (corners (4, 2), largest side residual) or
    None when the outline is not four-sided."""
    from .phototrace import _hull, fit_line
    Hh = _hull(P)
    if len(Hh) < 4:
        return None
    D = np.linalg.norm(Hh[:, None] - Hh[None], axis=2)
    i, j = np.unravel_index(int(np.argmax(D)), D.shape)
    a, b = Hh[i], Hh[j]
    ab = b - a
    side = (Hh - a) @ np.array([-ab[1], ab[0]])
    if side.max() <= 0 or side.min() >= 0:
        return None
    c, d = Hh[int(np.argmax(side))], Hh[int(np.argmin(side))]
    approx = np.array([a, c, b, d])
    ctr = approx.mean(axis=0)
    ang = np.arctan2(approx[:, 1] - ctr[1], approx[:, 0] - ctr[0])
    approx = approx[np.argsort(ang)]
    lines, worst = [], 0.0
    for k in range(4):
        p0, p1 = approx[k], approx[(k + 1) % 4]
        e = p1 - p0
        L = float(np.linalg.norm(e))
        if L < 8:
            return None
        u = e / L
        s = (P - p0) @ u
        off = np.abs((P - p0) @ np.array([-u[1], u[0]]))
        sel = (s > 0.15 * L) & (s < 0.85 * L) & (off < 0.04 * L + 2.0)
        if sel.sum() < 6:
            return None
        c0, d0, res = fit_line(P[sel])
        worst = max(worst, res)
        lines.append((c0, d0))
    out = []
    for k in range(4):
        (p0, d0), (p1, d1) = lines[k - 1], lines[k]
        den = d0[0] * d1[1] - d0[1] * d1[0]
        if abs(den) < 1e-6:
            return None
        w = p1 - p0
        t = (w[0] * d1[1] - w[1] * d1[0]) / den
        out.append(p0 + t * d0)
    return np.array(out), worst


def pose_from_plane(G: np.ndarray, centre, f_hint: float | None = None, f_assumed: float | None = None) -> dict | None:
    """The camera of a plane-to-image homography G (plane mm -> image pixels): {"f", "f_from", "R", "t", "C" (camera
    centre in the plane's frame, mm), "nadir", "height", "tilt_deg"}; None when it cannot be told."""
    c = np.asarray(centre, float)
    Tm = np.array([[1, 0, -c[0]], [0, 1, -c[1]], [0, 0, 1.0]])
    g = Tm @ G
    g1, g2 = g[:, 0], g[:, 1]
    f2, f_from = None, None
    if f_hint:
        f2, f_from = float(f_hint) ** 2, "the photo's EXIF focal length"
    else:
        den = g1[2] * g2[2]
        if abs(den) > 1e-12:
            v = -(g1[0] * g2[0] + g1[1] * g2[1]) / den
            if v > 0:
                f2, f_from = v, "the card's corners (its sides meet square)"
        den2 = g1[2] ** 2 - g2[2] ** 2
        if f2 is None and abs(den2) > 1e-12:
            v = -((g1[0] ** 2 + g1[1] ** 2) - (g2[0] ** 2 + g2[1] ** 2)) / den2
            if v > 0:
                f2, f_from = v, "the card's corners (its sides are equal in scale)"
    if f2 is None:
        if not f_assumed:
            return None
        f2, f_from = float(f_assumed) ** 2, "assumed (a phone camera); the card is seen square on"
    f = math.sqrt(f2)
    Ki = np.diag([1 / f, 1 / f, 1.0])
    h1, h2, h3 = Ki @ g1, Ki @ g2, Ki @ g[:, 2]
    lam = 0.5 * (np.linalg.norm(h1) + np.linalg.norm(h2))
    r1, r2, tv = h1 / lam, h2 / lam, h3 / lam
    if tv[2] < 0:
        r1, r2, tv = -r1, -r2, -tv
    r3 = np.cross(r1, r2)
    R = np.c_[r1, r2, r3]
    C = -np.linalg.solve(R, tv)
    return {"f": f, "f_from": f_from, "R": R, "t": tv, "C": C, "nadir": C[:2].copy(), "height": abs(float(C[2])),
            "tilt_deg": math.degrees(math.acos(min(1.0, abs(float(R[2, 2]))))),
            "scale_ratio": float(np.linalg.norm(h1) / np.linalg.norm(h2))}


# ── a camera turned square on (no card) ──────────────────────────────────────────────────────────────────────────

def _rot(theta: float, phi: float) -> np.ndarray:
    a = np.array([math.cos(phi), math.sin(phi), 0.0])
    Kx = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(theta) * Kx + (1 - math.cos(theta)) * Kx @ Kx


class View:
    """The picture turned square on to the table: map(P) takes pixels to the square-on picture; top_to_bottom(P, k)
    takes a point of the top rim back to the bottom face's outline, k the side wall's height in that picture's units
    (pixels per mm x mm for the affine case, t / H for the camera); radial(P) the unit direction a point moves as it
    rises (away from the nadir)."""

    def __init__(self, theta: float, phi: float, f: float | None, centre, about=None):
        self.theta, self.phi, self.f = float(theta), float(phi), (float(f) if f else None)
        self.c = np.asarray(centre, float)
        if self.f:
            K = np.array([[self.f, 0, self.c[0]], [0, self.f, self.c[1]], [0, 0, 1.0]])
            self.H = K @ _rot(self.theta, self.phi) @ np.linalg.inv(K)
            self.nadir = self.c.copy()
        else:                                  # weak perspective: a stretch across the tilt axis
            n = np.array([-math.sin(self.phi), math.cos(self.phi)])
            r = math.cos(self.theta)
            A = np.eye(2) + (1.0 / r - 1.0) * np.outer(n, n)
            ab = np.asarray(about if about is not None else centre, float)
            self.H = np.eye(3)
            self.H[:2, :2], self.H[:2, 2] = A, ab - A @ ab
            self.up = n if n[1] < 0 else -n    # a point rising moves up the picture
            self.nadir = None

    def map(self, P: np.ndarray) -> np.ndarray:
        q = np.c_[P, np.ones(len(P))] @ self.H.T
        return q[:, :2] / q[:, 2:3]

    def unmap(self, P: np.ndarray) -> np.ndarray:
        q = np.c_[P, np.ones(len(P))] @ np.linalg.inv(self.H).T
        return q[:, :2] / q[:, 2:3]

    def radial(self, P: np.ndarray) -> np.ndarray:
        if self.nadir is None:
            return np.tile(self.up, (len(P), 1))
        r = P - self.nadir
        return r / np.maximum(np.linalg.norm(r, axis=1, keepdims=True), 1e-12)


def normals(P: np.ndarray, k: int = 3) -> np.ndarray:
    """Outward unit normals of a closed loop (outward of the region it encloses when its area is positive)."""
    t = np.roll(P, -k, axis=0) - np.roll(P, k, axis=0)
    n = np.c_[t[:, 1], -t[:, 0]]
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def split_rims(P: np.ndarray, radial: np.ndarray, eps: float = 0.17, k: int = 3, hole: bool = False):
    """(top-rim mask, bottom-rim mask) of a loop of the silhouette: the material's outward normal facing away from
    the nadir is the top face's edge, facing it the bottom face's; within eps (sine) of radial it is a vertical edge.
    hole: the loop is a see-through hole (the material is outside it)."""
    from .phototrace import _area
    n = normals(P, k) * (1.0 if _area(P) > 0 else -1.0) * (-1.0 if hole else 1.0)
    d = (n * radial).sum(axis=1)
    return d > eps, d < -eps


def _circle_res(P: np.ndarray) -> tuple[float, float]:
    """(RMS radial residual relative to the radius, radius) of the algebraic circle fit."""
    x, y = P[:, 0], P[:, 1]
    A = np.column_stack([2 * x, 2 * y, np.ones(len(P))])
    sol, *_ = np.linalg.lstsq(A, x * x + y * y, rcond=None)
    r = math.sqrt(max(sol[2] + sol[0] ** 2 + sol[1] ** 2, 1e-18))
    res = np.hypot(x - sol[0], y - sol[1]) - r
    return float(np.sqrt(np.mean(res ** 2)) / r), r


def two_rims(top: np.ndarray, bot: np.ndarray, u: np.ndarray) -> float:
    """RMS distance, relative to the radius, of the two rims of one round thing from two circles of one radius whose
    centres differ only along u (the way a point moves as it rises): the top rim and the bottom rim of a round end
    or hole seen square on. Gauss-Newton from the circle through all the points."""
    from .phototrace import fit_circle
    P = np.vstack([top, bot])
    c, R, _ = fit_circle(P)
    x = np.array([c[0], c[1], R, 0.0])
    is_top = np.r_[np.ones(len(top)), np.zeros(len(bot))]
    for _ in range(5):
        C = np.c_[x[0] + is_top * x[3] * u[0], x[1] + is_top * x[3] * u[1]]
        dv = P - C
        rho = np.maximum(np.linalg.norm(dv, axis=1), 1e-12)
        r = rho - x[2]
        g = dv / rho[:, None]
        J = np.c_[-g[:, 0], -g[:, 1], -np.ones(len(P)), -(g @ u) * is_top]
        step, *_ = np.linalg.lstsq(J, -r, rcond=None)
        x = x + step
        if np.abs(step).max() < 1e-6 * max(abs(x[2]), 1.0):
            break
    C = np.c_[x[0] + is_top * x[3] * u[0], x[1] + is_top * x[3] * u[1]]
    r = np.linalg.norm(P - C, axis=1) - x[2]
    half = 0.5 * float(np.ptp(P, axis=0).max())
    # relative to the rim's own size (a radius much larger than the rim would make anything look round)
    return float(np.sqrt(np.mean(r ** 2)) / max(half, 1e-9)) + max(0.0, abs(x[2]) / max(half, 1e-9) - 1.5)


def roundness(view: View, rims: list) -> float:
    """How far from round the rims are once turned square on, as the RMS distance of their points from circles,
    relative to the radius, weighted by the points (0 is round). A round end or hole seen at an angle shows a top
    rim and a bottom rim joined by the side wall: each is fitted as its own circle, one radius, the centres apart
    only the way the part rises (two_rims). A rim given as (points, False) is one edge: one circle."""
    from .phototrace import fit_circle
    tot, wt = 0.0, 0
    for Q in rims:
        Q, split = Q if isinstance(Q, tuple) else (Q, True)
        q = view.map(Q)
        if not split:
            if len(q) < 5:
                continue
            c, R, _ = fit_circle(q)
            half = 0.5 * float(np.ptp(q, axis=0).max())
            s = (float(np.sqrt(np.mean((np.linalg.norm(q - c, axis=1) - R) ** 2)) / max(half, 1e-9))
                 + max(0.0, R / max(half, 1e-9) - 1.5))
        else:
            rad = view.radial(q)
            top, bot = split_rims(q, rad)
            if top.sum() + bot.sum() < 12:
                continue
            u = rad[top | bot].mean(axis=0)
            u = u / max(np.linalg.norm(u), 1e-12)
            s = two_rims(q[top], q[bot], u)
        n = len(q)
        tot, wt = tot + s * n, wt + n
    return tot / wt if wt else float("inf")


def find_view(rims: list[np.ndarray], centre, long_side: float, f_exif: float | None = None, about=None) -> dict | None:
    """The tilt (and direction) that makes the rims round: {"view", "score", "f", "f_from", "theta_deg"}. Tries the
    EXIF focal length when given, else a phone camera's range and weak perspective, and keeps the roundest."""
    if not rims:
        return None
    # at most 120 points a rim: the fits are as good and the search stays quick
    rims = [((Q[0][:: max(1, len(Q[0]) // 120)], Q[1]) if isinstance(Q, tuple) else Q[:: max(1, len(Q) // 120)])
            for Q in rims]
    # the focal length is barely told by how round the rims come out (the tilt is): EXIF when the photo has it,
    # else a phone's main camera, assumed; weak perspective (a long lens, or a picture already flattened) only when
    # it makes the rims clearly rounder
    fs = [(f_exif, "the photo's EXIF focal length") if f_exif else
          (PHONE_F * long_side, f"assumed: a phone's main camera ({PHONE_F:g} x the picture's long side)"),
          (None, "weak perspective (a long lens): the rims are clearly rounder so")]
    best = None
    for f, how in fs:
        grid = [(math.radians(th), math.radians(ph)) for th in np.arange(0, 81, 4.0) for ph in np.arange(0, 360, 10.0)]
        sc = [(roundness(View(th, ph, f, centre, about), rims), th, ph) for th, ph in grid]
        s, th, ph = min(sc)
        step_t, step_p = math.radians(2.0), math.radians(5.0)
        while step_t > math.radians(0.05):                     # coordinate search round the best of the grid
            moved = False
            for dt, dp in ((step_t, 0), (-step_t, 0), (0, step_p), (0, -step_p)):
                th2, ph2 = min(max(th + dt, 0.0), math.radians(85)), ph + dp
                s2 = roundness(View(th2, ph2, f, centre, about), rims)
                if s2 < s:
                    s, th, ph, moved = s2, th2, ph2, True
            if not moved:
                step_t, step_p = step_t / 2, step_p / 2
        cand = {"view": View(th, ph, f, centre, about), "score": s, "f": f, "f_from": how,
                "theta_deg": math.degrees(th), "phi_deg": math.degrees(ph) % 360}
        if best is None or s < best["score"] * 0.6:
            best = cand
    return best


# ── the top face back from the outline ───────────────────────────────────────────────────────────────────────────

def drop_side_wall(P: np.ndarray, radial_fn, to_bottom, eps: float = 0.17, k: int = 3, hole: bool = False,
                   wall_in=None) -> np.ndarray:
    """The outline P (a silhouette loop on the table's plane) as the part's face on the table. Where the material's
    outward normal faces away from the nadir the outline is the top rim: taken back to the bottom face (to_bottom).
    Where it faces the nadir the side wall is in view: when the wall is inside the traced outline (wall_in, per point:
    it differs from the background) the outline there is the bottom rim, kept, and the vertical edges are dropped;
    when the wall read as background the outline there is the top rim too, taken back like the rest. P's orientation
    is kept."""
    top, bot = split_rims(P, radial_fn(P), eps, k, hole)
    n = len(P)
    win = np.ones(n, bool) if wall_in is None else np.asarray(wall_in, bool)
    Q = to_bottom(P)
    keep_raw = bot & win                                   # the bottom rim, seen
    edge = ~(top | bot)                                    # a vertical edge: dropped where the wall is in the outline
    out = np.where(keep_raw[:, None], P, Q)
    keep = ~(edge & win)
    if keep.sum() < 8:
        return P
    return out[keep]


def smooth_votes(v: np.ndarray, known: np.ndarray, w: int = 15) -> np.ndarray:
    """Per-point yes/no votes along a closed loop, smoothed (a running mean over w points of the known ones) and
    carried to the points with no vote of their own; True where the mean is at least a half."""
    n = len(v)
    if not known.any():
        return np.ones(n, bool)
    vv = np.where(known, v.astype(float), 0.0)
    kk = known.astype(float)
    num = np.zeros(n)
    den = np.zeros(n)
    for o in range(-w, w + 1):
        num += np.roll(vv, o)
        den += np.roll(kk, o)
    m = np.where(den > 0, num / np.maximum(den, 1e-9), np.nan)
    if np.isnan(m).any():                                 # far from any vote: the nearest one along the loop
        idx = np.nonzero(~np.isnan(m))[0]
        for i in np.nonzero(np.isnan(m))[0]:
            j = idx[np.argmin(np.minimum(np.abs(idx - i), n - np.abs(idx - i)))]
            m[i] = m[j]
    return m >= 0.5
