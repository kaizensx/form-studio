"""The outer skin of a tapered, drafted or sculpted body as loft sections, measured on a mesh.

Keycaps, knobs, bottle shoulders, housings with a sloped top: a body whose sections along its up axis are rounded
rectangles (a circle is one with r = half its width) that change size, and whose top is a dished, domed, sloped or
flat face with a rolled rim. Such a body is rebuilt by lofting through its sections, then cutting the top surface:

  rows   rounded rectangles fitted to the mesh's sections (least squares on the outline, weighted by its length), in
         planes that start square to the up axis and turn, a little at a time, until they lie parallel to the top
         face, so the rows reach the rim all the way round even when the top is tilted (horizontal planes stop
         where the low side of a tilted top begins). Levels are scanned finely and kept where the shape changes
         faster than a straight line between kept rows predicts, so the roll-over at a rim gets its rows.
  top    the top face fitted as a plane, a cylinder (axis along the frame's u or v) or a sphere, concave or convex,
         in a frame square to it: kind, radius, the lowest (or highest) line or point, and the fit residual.
  rim    where the side meets the top: a rounded rectangle in the top frame, its points on the top surface raised by
         lift_mm so the top cut crosses the skin just under it (a cut along the wire itself breaks the boolean).
  cap    a flat section just above the rim: the loft goes through it so the top cut crosses the skin cleanly.

Each row is {origin, x_dir, z_dir, u0, u1, v0, v1, r, rms_mm, max_mm}: a rounded rectangle from u0 to u1 and v0 to v1
(its own corner radius r) in the plane through origin with normal z_dir and in-plane x_dir. form.craft.section_wire
turns a row (and the rim, with on=top) into a loft-compatible wire; form.craft.top_cutter(top) is the solid above
the top surface.
"""
from __future__ import annotations

import math

import numpy as np

from .sections import PLANE_UV, area2, cut


def _r(x, n=4):
    return [round(float(v), n) for v in x] if np.ndim(x) else round(float(x), n)


# ---- rounded rectangle fit -------------------------------------------------------------------------------------------

def densify(L: np.ndarray, step: float = 0.05) -> np.ndarray:
    """A closed loop resampled every `step` mm along its length: a fit on these points weighs the outline by length,
    not by where the mesh happened to have vertices."""
    out = []
    for i in range(len(L)):
        a, b = L[i], L[(i + 1) % len(L)]
        n = max(1, int(np.linalg.norm(b - a) / step))
        out.append(a + np.outer(np.arange(n) / n, b - a))
    return np.vstack(out)


def rr_sdf(P: np.ndarray, u0, u1, v0, v1, r) -> np.ndarray:
    """Signed distance of points to the rounded rectangle [u0, u1] x [v0, v1] (outside > 0). r: one corner radius,
    or four, for the corners at (+u, +v), (-u, +v), (-u, -v) and (+u, -v)."""
    c = np.array([(u0 + u1) / 2, (v0 + v1) / 2])
    d = P - c
    if np.ndim(r):
        r4 = np.asarray(r, float)
        r = np.where(d[:, 0] >= 0, np.where(d[:, 1] >= 0, r4[0], r4[3]), np.where(d[:, 1] >= 0, r4[1], r4[2]))
    else:
        r = np.full(len(P), float(r))
    q = np.abs(d) - np.c_[(u1 - u0) / 2 - r, (v1 - v0) / 2 - r]
    return np.hypot(np.maximum(q[:, 0], 0), np.maximum(q[:, 1], 0)) + np.minimum(np.maximum(q[:, 0], q[:, 1]), 0) - r


def rr_fit(L: np.ndarray, step: float = 0.05, corners: bool = True) -> dict:
    """The rounded rectangle (axis-aligned, sides free: low and high on each axis, its own corner radius) nearest to
    a closed outline in the least-squares sense along its length. A bulging side or a corner that is not a circle
    shares its error both ways instead of setting the side at the outline's extreme point. Returns u0, u1, v0, v1,
    r, rms_mm, max_mm, and r_corners (the radii at (+u, +v), (-u, +v), (-u, -v), (+u, -v)) when the corners differ
    and a radius each fits clearly better (r is then their mean)."""
    from scipy.optimize import least_squares
    P = densify(np.asarray(L, float), step)
    lo, hi = P.min(axis=0), P.max(axis=0)
    w, h = float(hi[0] - lo[0]), float(hi[1] - lo[1])
    A = abs(area2(np.asarray(L, float)))
    r0 = math.sqrt(max(w * h - A, 0.0) / (4 - math.pi))
    s0 = min(max(r0 / max(min(w, h) / 2, 1e-9), 0.0), 1.0)

    def unpack(t):
        cu, cv, hu, hv, s = t
        r = s * min(hu, hv)
        return cu - hu, cu + hu, cv - hv, cv + hv, r

    x0 = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, w / 2, h / 2, s0]
    lb = [lo[0], lo[1], w / 4, h / 4, 0.0]
    ub = [hi[0], hi[1], w, h, 1.0]
    x0 = np.clip(x0, np.array(lb) + 1e-9, np.array(ub) - 1e-9)
    res = least_squares(lambda t: rr_sdf(P, *unpack(t)), x0, bounds=(lb, ub), x_scale="jac")
    u0, u1, v0, v1, r = unpack(res.x)
    d = rr_sdf(P, u0, u1, v0, v1, r)
    out = {"u0": round(float(u0), 4), "u1": round(float(u1), 4), "v0": round(float(v0), 4), "v1": round(float(v1), 4),
           "r": round(float(r), 4), "rms_mm": round(float(np.sqrt(np.mean(d ** 2))), 4),
           "max_mm": round(float(np.abs(d).max()), 4)}
    # each corner its own radius (a sculpted body's front and back corners differ): kept when it fits clearly better
    if corners and w > 0 and h > 0:
        def unpack4(t):
            cu, cv, hu, hv = t[:4]
            return (cu - hu, cu + hu, cv - hv, cv + hv), np.asarray(t[4:]) * min(hu, hv)
        s1 = r / max(min(w, h) / 2, 1e-9)
        x4 = np.r_[res.x[:4], [min(max(s1, 1e-6), 1 - 1e-6)] * 4]
        lb4, ub4 = lb[:4] + [0.0] * 4, ub[:4] + [1.0] * 4
        try:
            r4 = least_squares(lambda t: rr_sdf(P, *unpack4(t)[0], unpack4(t)[1]), x4, bounds=(lb4, ub4), x_scale="jac")
            (a0, a1, b0, b1), rc = unpack4(r4.x)
            d4 = rr_sdf(P, a0, a1, b0, b1, rc)
            rms4 = float(np.sqrt(np.mean(d4 ** 2)))
            if rms4 < 0.85 * out["rms_mm"] and float(np.ptp(rc)) > 0.05:
                out.update({"u0": round(float(a0), 4), "u1": round(float(a1), 4), "v0": round(float(b0), 4),
                            "v1": round(float(b1), 4), "r": round(float(np.mean(rc)), 4),
                            "r_corners": [round(float(x), 4) for x in rc], "rms_mm": round(rms4, 4),
                            "max_mm": round(float(np.abs(d4).max()), 4)})
        except Exception:                              # noqa: BLE001 - the one-radius fit stands
            pass
    return out


# ---- frames and plane sections ----------------------------------------------------------------------------------------

def basis(n, up: int) -> np.ndarray:
    """Rows x_dir, y_dir, z_dir of a right-handed frame with z_dir = n and x_dir the up axis's first in-plane world
    axis (X for an up Z) projected into the plane: the same rule form.craft.section_wire uses."""
    n = np.asarray(n, float)
    n = n / np.linalg.norm(n)
    e = np.eye(3)[PLANE_UV[up][0]]
    x = e - n * float(e @ n)
    if np.linalg.norm(x) < 0.3:
        e = np.eye(3)[PLANE_UV[up][1]]
        x = e - n * float(e @ n)
    x = x / np.linalg.norm(x)
    return np.array([x, np.cross(n, x), n])


def _rotate(v, k, a):
    """v rotated by a radians about the unit axis k (Rodrigues)."""
    v, k = np.asarray(v, float), np.asarray(k, float)
    return v * math.cos(a) + np.cross(k, v) * math.sin(a) + k * float(k @ v) * (1 - math.cos(a))


class _Mesh:
    def __init__(self, V, F):
        from ..recon.mesh import edges
        self.V, self.F = np.asarray(V, float), np.asarray(F, np.int64)
        self.topo = edges(self.F)

    def section(self, origin, B) -> list[np.ndarray]:
        """Closed loops (in the frame's u, v) where the plane through origin with normal B[2] cuts the mesh."""
        L = (self.V - origin) @ B.T
        return [x for x in cut(L, self.F, 2, 0.0, topo=self.topo) if len(x) >= 8]

    def heights(self, origin, B, UV: np.ndarray) -> np.ndarray:
        """For points (u, v) of a frame: the highest point of the mesh above each along the frame's z (nan where the
        line misses the mesh). Triangles are binned on a grid by their extent, so a long flat triangle costs only
        the cells it covers."""
        L = (self.V - origin) @ B.T
        T = L[self.F]
        a, b, c = T[:, 0], T[:, 1], T[:, 2]
        nz = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        keep = nz > 1e-14
        a, b, c, nz = a[keep], b[keep], c[keep], nz[keep]
        UV = np.asarray(UV, float)
        out = np.full(len(UV), np.nan)
        if not len(a) or not len(UV):
            return out
        tmin = np.minimum(np.minimum(a, b), c)[:, :2]
        tmax = np.maximum(np.maximum(a, b), c)[:, :2]
        lo = np.minimum(tmin.min(0), UV.min(0)) - 1e-6
        hi = np.maximum(tmax.max(0), UV.max(0)) + 1e-6
        cell = max(float(np.median(np.max(tmax - tmin, axis=1))), float(np.max(hi - lo)) / 160, 1e-6)
        nx, ny = (np.ceil((hi - lo) / cell).astype(int) + 1).tolist()
        i0 = np.floor((tmin - lo) / cell).astype(int)
        i1 = np.floor((tmax - lo) / cell).astype(int)
        cnt = (i1[:, 0] - i0[:, 0] + 1) * (i1[:, 1] - i0[:, 1] + 1)
        tri = np.repeat(np.arange(len(a)), cnt)
        off = np.arange(int(cnt.sum())) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        wx = np.repeat(i1[:, 0] - i0[:, 0] + 1, cnt)
        cx = np.repeat(i0[:, 0], cnt) + off % wx
        cy = np.repeat(i0[:, 1], cnt) + off // wx
        key = cx * ny + cy
        o = np.argsort(key, kind="stable")
        key, tri = key[o], tri[o]
        start = np.searchsorted(key, np.arange(nx * ny + 1))
        pk = (np.floor((UV[:, 0] - lo[0]) / cell).astype(int) * ny + np.floor((UV[:, 1] - lo[1]) / cell).astype(int))
        n_per = start[pk + 1] - start[pk]
        pi = np.repeat(np.arange(len(UV)), n_per)
        if not len(pi):
            return out
        ti = tri[np.repeat(start[pk], n_per) + (np.arange(len(pi)) - np.repeat(np.cumsum(n_per) - n_per, n_per))]
        p = UV[pi]
        A, Bv, C = a[ti], b[ti], c[ti]
        d = nz[ti]
        l1 = ((Bv[:, 0] - p[:, 0]) * (C[:, 1] - p[:, 1]) - (Bv[:, 1] - p[:, 1]) * (C[:, 0] - p[:, 0])) / d
        l2 = ((C[:, 0] - p[:, 0]) * (A[:, 1] - p[:, 1]) - (C[:, 1] - p[:, 1]) * (A[:, 0] - p[:, 0])) / d
        l3 = 1 - l1 - l2
        ok = (l1 >= -1e-9) & (l2 >= -1e-9) & (l3 >= -1e-9)
        z = np.where(ok, l1 * A[:, 2] + l2 * Bv[:, 2] + l3 * C[:, 2], -np.inf)
        best = np.full(len(UV), -np.inf)
        np.maximum.at(best, pi, z)
        fin = np.isfinite(best)
        out[fin] = best[fin]
        return out


def _row(m: _Mesh, origin, B, level: float) -> dict | None:
    loops = m.section(origin, B)
    if not loops:
        return None
    L = max(loops, key=lambda x: abs(area2(x)))
    f = rr_fit(L)
    return {"level": round(float(level), 4), "origin": _r(origin), "x_dir": _r(B[0], 5), "z_dir": _r(B[2], 5), **f,
            "loops": len(loops)}


# ---- the top surface ---------------------------------------------------------------------------------------------------

def _q(x, k):
    """Height of a circle of curvature k (1/R, > 0 concave) above its lowest point, x from it: stable at k -> 0."""
    kx = np.clip(k * x, -0.999999, 0.999999)
    return k * x * x / (1 + np.sqrt(1 - kx * kx))


def surface_h(top: dict, u, v):
    """Height above the top frame's origin of the fitted top surface at frame coordinates (u, v)."""
    u, v = np.asarray(u, float), np.asarray(v, float)
    h0 = top["h0"]
    if top["kind"] == "plane":
        return h0 + 0 * u
    k = (1 if top.get("concave", True) else -1) / top["radius"]
    cu, cv = top["center_uv"]
    if top["kind"] == "sphere":
        return h0 + _q(np.hypot(u - cu, v - cv), k)
    return h0 + _q(u - cu if top["axis"] == "v" else v - cv, k)


def _fit_top(U, Vv, H, size: float) -> list[dict]:
    """Plane, cylinder along v, cylinder along u and sphere fitted to heights, each with the slopes (su, sv) that
    would turn the frame square to it (zero for a sphere), rms and max."""
    from scipy.optimize import least_squares
    out = []
    M = np.c_[np.ones(len(U)), U, Vv]
    coef, *_ = np.linalg.lstsq(M, H, rcond=None)
    d = M @ coef - H
    out.append({"kind": "plane", "h0": float(coef[0]), "slopes": [float(coef[1]), float(coef[2])],
                "rms_mm": float(np.sqrt(np.mean(d ** 2))), "max_mm": float(np.abs(d).max())})
    kmax = 1.8 / max(size, 1e-6)
    kmin = 1 / (60 * max(size, 1e-6))                   # flatter than this is a plane
    a = float(np.mean(H))
    cu0, cv0 = float(np.mean(U)), float(np.mean(Vv))
    models = {
        "cyl_v": (lambda t: t[0] + t[2] * Vv + _q(U - t[1], t[3]) - H, [a, cu0, 0.0, kmax / 4]),
        "cyl_u": (lambda t: t[0] + t[2] * U + _q(Vv - t[1], t[3]) - H, [a, cv0, 0.0, kmax / 4]),
        "sphere": (lambda t: t[0] + _q(np.hypot(U - t[1], Vv - t[2]), t[3]) - H, [a, cu0, cv0, kmax / 4]),
    }
    for name, (fn, x0) in models.items():
        best = None
        for sign in (1, -1):                            # concave and convex starts
            x = list(x0)
            x[-1] *= sign
            try:
                res = least_squares(fn, x, bounds=([-np.inf] * (len(x) - 1) + [-kmax], [np.inf] * (len(x) - 1) + [kmax]))
            except Exception:                          # noqa: BLE001 - a model that does not fit is left out
                continue
            if best is None or res.cost < best.cost:
                best = res
        if best is None or abs(best.x[-1]) < kmin:
            continue
        t, k = best.x, float(best.x[-1])
        r = {"kind": "sphere" if name == "sphere" else "cylinder", "h0": float(t[0]), "radius": 1 / abs(k),
             "concave": k > 0, "rms_mm": float(np.sqrt(np.mean(best.fun ** 2))), "max_mm": float(np.abs(best.fun).max())}
        if name == "sphere":
            r["center_uv"], r["slopes"] = [float(t[1]), float(t[2])], [0.0, 0.0]
        elif name == "cyl_v":
            r["axis"], r["center_uv"], r["slopes"] = "v", [float(t[1]), 0.0], [0.0, float(t[2])]
        else:
            r["axis"], r["center_uv"], r["slopes"] = "u", [0.0, float(t[1])], [float(t[2]), 0.0]
        out.append(r)
    return out


def _pick(models: list[dict], noise: float) -> dict:
    """The simplest model whose residual is within 15 % (or the noise) of the best one's."""
    best = min(m["rms_mm"] for m in models)
    order = {"plane": 0, "cylinder": 1, "sphere": 2}
    ok = [m for m in models if m["rms_mm"] <= max(best * 1.15, best + noise)]
    return min(ok, key=lambda m: (order[m["kind"]], m["rms_mm"]))


# ---- the stack ---------------------------------------------------------------------------------------------------------

RAMP_END = 0.3      # the planes are parallel to the top from this share of the height below it
RAMP_RATE = 0.4     # how fast they turn: tilt (rad) x half-diagonal per mm of height
MAX_ROWS_GAP = 12  # curved stretches keep rows at most the height / MAX_ROWS_GAP apart
MIN_GAP = 20       # noisy rows are kept at least the height / MIN_GAP apart (clean ones a third of that)
NOISY = 0.002      # mm of level-to-level jitter in the fitted rows above which they count as noisy


def _lerp_ok(rows, i, j, tol):
    keys = ("u0", "u1", "v0", "v1", "r")
    a, b = rows[i], rows[j]
    for m in range(i + 1, j):
        t = (rows[m]["level"] - a["level"]) / max(b["level"] - a["level"], 1e-12)
        if any(abs(a[k] + t * (b[k] - a[k]) - rows[m][k]) > tol for k in keys):
            return False
    return True


def select(rows: list, tol: float, max_gap: float, min_gap: float = 0.0) -> tuple[list, list]:
    """The rows to loft through, and where to break the loft. The stack is cut into stretches: straight ones (a
    line between their end rows predicts every row between within tol: a cylinder, a cone, a plain draft) keep
    only their ends; curved ones keep rows evenly spaced, as close as their fastest change needs but never closer
    than min_gap (fit noise) nor farther than max_gap. A smooth loft through unevenly spaced rows, or across the
    point where a curve runs into a straight stretch, rings like any interpolating spline; lofting each stretch
    on its own (breaks: indices of the rows where one stretch ends and the next begins) does not."""
    n = len(rows)
    if n <= 2:
        return list(rows), []
    lv = np.array([r["level"] for r in rows])
    step = float(np.median(np.diff(lv)))

    def greedy(t):
        out, i = [], 0
        while i < n - 1:
            j = i + 1
            while j + 1 < n and _lerp_ok(rows, i, j + 1, t):
                j += 1
            out.append((i, j))
            i = j
        return out
    pieces = greedy(tol)
    # straight: linear to a quarter of tol over a long run (a cylinder, a cone, a plain draft; not a gentle curve)
    long_ = max(6 * step, (lv[-1] - lv[0]) / 15)
    straight = [(i, j) for i, j in greedy(tol / 4) if lv[j] - lv[i] >= long_]
    segs, at = [], 0                                    # (first, last, straight)
    for i, j in straight:
        if i > at:
            segs.append((at, i, False))
        segs.append((i, j, True))
        at = j
    if at < n - 1:
        segs.append((at, n - 1, False))
    ks, breaks = [], []
    for a, b, straight in segs:
        if straight:
            idx = [a, b]
        else:
            inner = [lv[q] - lv[p] for p, q in pieces if p >= a and q <= b and 0 < p and q < n - 1]
            h = min(max(min(inner) if inner else max_gap, min_gap), max_gap)
            # whole numbers of scan steps, so the spacing is even (rows picked "nearest to" even levels jitter
            # by a step, and a smooth loft rings on that)
            k = max(1, int(round(h / step)))
            m = max(1, int(round((b - a) / k)))
            idx = sorted({a + int(round(i * (b - a) / m)) for i in range(m + 1)})
        if ks:
            breaks.append(len(ks) - 1)
            idx = idx[1:]
        ks += idx
    return [rows[k] for k in ks], breaks


def _frame_of(row):
    x, z = np.array(row["x_dir"], float), np.array(row["z_dir"], float)
    return np.array(row["origin"], float), np.array([x, np.cross(z, x), z])


def _row_pts(row, n_side: int = 3) -> np.ndarray:
    """World points around a row's rounded rectangle (corners on the arcs, sides): where it stands in space."""
    o, B = _frame_of(row)
    u0, u1, v0, v1, r = (row[k] for k in ("u0", "u1", "v0", "v1", "r"))
    c = r * (1 - math.sqrt(0.5))
    pts = [(u0 + c, v0 + c), (u1 - c, v0 + c), (u1 - c, v1 - c), (u0 + c, v1 - c)]
    for t in np.linspace(0, 1, n_side + 2)[1:-1]:
        pts += [(u0 + t * (u1 - u0), v0), (u0 + t * (u1 - u0), v1), (u0, v0 + t * (v1 - v0)), (u1, v0 + t * (v1 - v0))]
    P = np.array(pts)
    return o + P @ B[:2]


def _roll_radius(rs, dev, j, step) -> float | None:
    """The radius of a roll-over from one ray's profile (distance out, depth under the top surface): a quarter
    circle tangent to the top at some point, fitted from a little inside the rim until the profile turns steep."""
    from scipy.optimize import least_squares
    i0 = max(0, j - int(round(0.5 / step)))
    d = dev[i0:]
    fin = np.isfinite(d)
    if fin.sum() < 6:
        return None
    stop = np.flatnonzero(~fin)
    n = int(stop[0]) if len(stop) else len(d)
    g = np.gradient(d[:n], step) if n > 2 else np.array([])
    steep = np.flatnonzero(g > 2.5)
    n = int(steep[0]) if len(steep) else n
    if n - (j - i0) < 4:
        return None
    x, y = rs[i0:i0 + n], d[:n]

    def f(t):
        xt, rho = t
        dx = np.minimum(np.clip(x - xt, 0, None), 0.999 * rho)
        return rho - np.sqrt(rho * rho - dx * dx) - y
    best = None
    y1 = max(float(y[-1]), 0.05)
    for k in (0.7, 1.0, 1.5, 2.5, 4.0):
        rho0 = k * y1
        x0 = [float(rs[j]) - math.sqrt(2 * rho0 * max(float(y[j - i0]), 0.01)), rho0]
        try:
            res = least_squares(f, x0, bounds=([float(rs[i0]) - 5, 0.05], [float(rs[j]) + 1, 50]))
        except Exception:                              # noqa: BLE001 - no radius from this start
            continue
        if best is None or res.cost < best.cost:
            best = res
    return float(best.x[1]) if best is not None else None


def skin_stack(V, F, up: int = 2, good_mm: float = 0.25, pick_mm: float = 0.02, scan: int = 96) -> dict:
    """Loft rows, the top surface, the rim and a cap for the outer skin of a tapered or sculpted body (module
    docstring). up: the body's up axis (0, 1, 2)."""
    m = _Mesh(V, F)
    V = m.V
    n0 = np.eye(3)[up]
    zmin, zmax = float(V[:, up].min()), float(V[:, up].max())
    span = zmax - zmin
    eps = 0.003 * span
    B0 = basis(n0, up)
    base = None
    for f in (0.003, 0.01, 0.03):
        o = np.zeros(3)
        o[up] = zmin + f * span
        base = _row(m, o, B0, o[up])
        if base:
            break
    if not base:
        return {"rows": [], "note": "no closed section near the base"}
    # the body's axis line: through the centre of its base section
    c0 = B0[0] * (base["u0"] + base["u1"]) / 2 + B0[1] * (base["v0"] + base["v1"]) / 2
    c0[up] = 0.0
    half = math.hypot(base["u1"] - base["u0"], base["v1"] - base["v0"]) / 2

    def at(s):
        o = c0.copy()
        o[up] = s
        return o

    # 1. square to the axis: where the section stops being one rounded rectangle
    hs = np.linspace(zmin + eps, zmax - eps, max(scan // 2, 16))
    s_break = None
    for s in hs:
        rw = _row(m, at(s), B0, s)
        if rw is None or rw["max_mm"] > good_mm:
            s_break = float(s)
            break
    # where the axis line meets the top surface
    hc = m.heights(at(zmin - 1.0), B0, np.zeros((1, 2)))[0]
    s_top = zmin - 1.0 + hc if np.isfinite(hc) else zmax
    # 2. the top's normal: the faces looking up near the top, weighted by area
    n_top, tilt = n0.copy(), 0.0
    if s_break is not None:
        T = V[m.F]
        N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        Nn = N / np.maximum(np.linalg.norm(N, axis=1), 1e-300)[:, None]
        sel = (T.mean(1)[:, up] > s_break - 2 * span / len(hs)) & (Nn @ n0 > math.cos(math.radians(45)))
        if sel.any():
            nn = N[sel].sum(0)
            nn /= np.linalg.norm(nn)
            t_ = math.degrees(math.acos(min(1.0, float(nn @ n0))))
            if t_ >= 1.0:
                n_top, tilt = nn, t_
    # 3. the top surface in a frame square to it (turned by the fit's residual slopes until square)
    out = {"axis": "xyz"[up]}
    Bt = basis(n_top, up)
    ot = at(s_top)
    rb = base
    hu, hv = (rb["u1"] - rb["u0"]) / 2, (rb["v1"] - rb["v0"]) / 2
    top = None
    for _ in range(4):
        cuv = np.zeros(2)                               # the frame sits on the axis
        g = np.linspace(-0.4, 0.4, 25)
        GU, GV = np.meshgrid(cuv[0] + g * hu, cuv[1] + g * hv)
        UV = np.c_[GU.ravel(), GV.ravel()]
        H = m.heights(ot, Bt, UV)
        ok = np.isfinite(H)
        if ok.sum() < 20:
            break
        models = _fit_top(UV[ok, 0], UV[ok, 1], H[ok], 2 * max(hu, hv))
        top = _pick(models, 0.003)
        su, sv = top["slopes"]
        if abs(su) < 2e-4 and abs(sv) < 2e-4:
            break
        n_new = Bt[2] - su * Bt[0] - sv * Bt[1]
        Bt = basis(n_new / np.linalg.norm(n_new), up)
    if top is not None:
        tilt = math.degrees(math.acos(min(1.0, float(Bt[2] @ n0))))
        n_top = Bt[2]
        if tilt < 0.5:
            n_top, tilt = n0.copy(), 0.0
            Bt = basis(n0, up)
    flat_end = top is not None and top["kind"] == "plane" and tilt == 0.0 and abs(s_top + top["h0"] - zmax) < 0.02 * span
    out["tilt_deg"] = round(tilt, 2)

    # 4. rows in planes that turn from square-to-up to parallel-to-the-top, slowly enough never to cross in the body
    k_ax = np.cross(n0, n_top)
    k_ax = k_ax / np.linalg.norm(k_ax) if np.linalg.norm(k_ax) > 1e-9 else np.array([1.0, 0, 0])
    th = math.radians(tilt)
    s_b = s_top - RAMP_END * (s_top - zmin)
    s_a = min(max(s_b - th * half / RAMP_RATE, zmin + 0.1 * span), s_b - 1e-6)

    def frame(s):
        w = 0.0 if th == 0 else min(max((s - s_a) / (s_b - s_a), 0.0), 1.0)
        return basis(_rotate(n0, k_ax, th * w * w * (3 - 2 * w)), up)

    rows, broke = [], False
    for s in np.linspace(zmin + eps, zmax - eps, scan):
        rw = _row(m, at(s), frame(s), s)
        if rw is None or rw["max_mm"] > good_mm:
            broke = True
            break
        rows.append(rw)
    if len(rows) < 3:
        return {"rows": rows, "note": "fewer than three sections are rounded rectangles"}
    med = float(np.median([r["max_mm"] for r in rows]))
    while broke and len(rows) > 3 and rows[-1]["max_mm"] > max(2.5 * med, 0.05):
        rows.pop()                                      # rows just under a break are disturbed by what breaks them
    first = dict(rows[0])
    first["origin"], first["level"] = _r(at(zmin)), round(zmin, 4)
    rows[0] = first
    out["scanned"] = len(rows)

    def finish(rs):
        # how noisy the fitted rows are from one level to the next (a scan, a coarse mesh): noisy rows are kept
        # further apart, since a smooth loft through rows closer than their noise ripples
        P = np.array([[r[k] for k in ("u0", "u1", "v0", "v1", "r")] for r in rs])
        jitter = float(np.max(np.median(np.abs(P[2:] - 2 * P[1:-1] + P[:-2]), axis=0))) / math.sqrt(6) if len(rs) > 4 else 0.0
        out["row_noise_mm"] = round(jitter, 4)
        min_gap = span / (MIN_GAP if jitter > NOISY else 3 * MIN_GAP)
        kept, breaks = select(rs, pick_mm, max_gap=span / MAX_ROWS_GAP, min_gap=min_gap)
        out["rows"] = [{k: v for k, v in r.items() if k != "loops"} for r in kept]
        out["breaks"] = breaks
        out["worst_fit_mm"] = max(r["max_mm"] for r in kept)
        return out

    if top is None or flat_end:                         # a flat end: the last row is the top face's outline
        last = dict(rows[-1])
        last["origin"], last["level"] = _r(at(zmax)), round(zmax, 4)
        rows[-1] = last
        out["top"] = {"kind": "flat end", "note": "the body ends in a face square to the axis: end the loft at the "
                      "last row (it lies in the top face)"}
        return finish(rows)

    # 5. the rim: going out from the middle, where the mesh first leaves the top surface
    cuv = np.zeros(2)
    delta = max(0.03, 4 * top["rms_mm"])
    ang = np.radians(np.arange(0, 360, 3.0))
    step = max(0.01, 0.0025 * 2 * max(hu, hv))
    rs = np.arange(0.0, 1.3 * math.hypot(hu, hv), step)
    UU = cuv[0] + np.outer(np.cos(ang), rs)
    VV = cuv[1] + np.outer(np.sin(ang), rs)
    Hm = m.heights(ot, Bt, np.c_[UU.ravel(), VV.ravel()]).reshape(UU.shape)
    Hs = surface_h(top, UU, VV)
    dev = Hs - Hm
    off = ~np.isfinite(Hm) | (dev > delta)
    pts, drops, slopes, rhos, lands = [], [], [], [], []
    k5 = max(1, int(round(0.15 / step)))
    pers = max(4, int(round(0.3 / step)))              # off the surface for 0.3 mm running: not a noise spike
    for i in range(len(ang)):
        run = np.convolve(off[i].astype(int), np.ones(pers, int), "valid") == pers
        if not run.any() or int(np.argmax(run)) == 0:
            continue
        j = int(np.argmax(run))
        pts.append((UU[i, j], VV[i, j]))
        drops.append(float(dev[i, j - 1]) if np.isfinite(dev[i, j - 1]) else 0.0)
        jj = min(j + k5, len(rs) - 1)
        slopes.append((dev[i, jj] - dev[i, j]) / ((jj - j) * step) if np.isfinite(dev[i, jj]) and jj > j else 9.0)
        # a land: past the rim the mesh stays flat (a dish cut into a flat end face) before it turns down
        hm = Hm[i, j:]
        n_ = int(np.flatnonzero(~np.isfinite(hm))[0]) if (~np.isfinite(hm)).any() else len(hm)
        if n_ > 2:
            dn = np.flatnonzero(np.diff(hm[:n_]) / step < -1.0)
            n_ = int(dn[0]) + 1 if len(dn) else n_
        flat = hm[n_ // 3:max(n_ - 1, n_ // 3)]
        if len(flat) * step >= 0.3 and np.ptp(flat) < max(2 * delta, 0.05):
            lands.append(float(np.median(flat)))
        # the roll from the top surface's tangent at the rim (a curved top keeps rising past it)
        j1 = min(j + 1, len(rs) - 1)
        tan = Hs[i, j] + (Hs[i, j1] - Hs[i, j - 1]) / ((j1 - j + 1) * step) * (rs - rs[j])
        rho_i = _roll_radius(rs, tan - Hm[i], j, step)
        if rho_i:
            rhos.append(rho_i)
    tops = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in top.items() if k != "slopes"}
    if "center_uv" in tops:
        tops["center_uv"] = _r(tops["center_uv"])
    tops["frame"] = {"origin": _r(ot), "x_dir": _r(Bt[0], 5), "z_dir": _r(Bt[2], 5)}
    out["top"] = tops
    if len(pts) < 24:
        return finish(rows)
    rim = rr_fit(np.array(pts), step=0.05)
    drop = round(max(float(np.median(drops)), 0.0), 4)
    lift = round(max(0.05, 0.004 * span), 3)
    rim_pts = ot + np.c_[np.array(pts), surface_h(top, *np.array(pts).T) - drop] @ Bt
    rim_low = float(np.min((rim_pts - ot) @ Bt[2]))
    # the edge: a crease (the side meets the top at an angle), a round (it rolls over tangent into the top) or a
    # land (the dish is cut into a flat end face)
    slope = float(np.median(slopes))
    hrow = [float(np.max((_row_pts(r) - ot) @ Bt[2])) for r in rows]
    if len(lands) >= 0.4 * len(pts):
        h_land = float(np.median(lands))
        keep = [r for r, h in zip(rows, hrow) if h < h_land - 0.05]
        end = _row(m, ot + Bt[2] * (h_land - 0.02), Bt, 0.0)
        if end is not None and len(keep) >= 2:
            end["origin"] = _r(ot + Bt[2] * h_land)
            end["level"] = round(float(at(0)[up] + (ot + Bt[2] * h_land)[up]), 4)
            keep.append(end)
            out["top"] = {**tops, "kind": tops["kind"], "cut_into": "flat end"}
            out["rim"] = {**rim, "edge": "land", "land_h_mm": round(h_land, 4), "frame": tops["frame"],
                          "note": "the top is cut into a flat end face (a land round it): end the loft at the last "
                                  "row (it lies in that face), then cut the top surface"}
            return finish(keep)
    if slope >= 0.45:
        # rows stop short of the rim: a row almost level with it makes the loft fold between them
        keep = [r for r, h in zip(rows, hrow) if h < rim_low - max(0.2, 0.02 * span)] or rows[:3]
        out["rim"] = {**rim, "edge": "crease", "lift_mm": lift, "on": "top", "frame": tops["frame"],
                      "side_slope": round(slope, 3),
                      "note": "the side meets the top at an edge: loft the rows, then section_wire(rim, on=top), "
                              "then the cap, and cut the top"}
        ru = np.r_[rim["u0"], rim["u1"], rim["u0"], rim["u1"], (rim["u0"] + rim["u1"]) / 2, rim["u0"], rim["u1"]]
        rv = np.r_[rim["v0"], rim["v0"], rim["v1"], rim["v1"], (rim["v0"] + rim["v1"]) / 2, (rim["v0"] + rim["v1"]) / 2,
                   (rim["v0"] + rim["v1"]) / 2]
        hmax = float(np.max(surface_h(top, ru, rv)))
        hcap = hmax + max(0.2, 0.25 * (hmax - top["h0"]))
        cap = {**{k: rim[k] for k in ("u0", "u1", "v0", "v1", "r")}, "origin": _r(ot + Bt[2] * hcap)}
    else:
        rho = float(np.median(rhos)) if rhos else 0.0
        keep = [r for r, h in zip(rows, hrow) if h < rim_low - 1.05 * rho] or rows[:3]
        out["rim"] = {**rim, "edge": "round", "round_mm": round(rho, 3), "on": "top",
                      "frame": tops["frame"], "side_slope": round(slope, 3),
                      "note": "the side rolls over into the top (a round about round_mm): loft the rows, then the cap, "
                              "cut the top, then fillet the cut edge with round_mm"}
        a_, b_ = keep[-1], keep[-2] if len(keep) > 1 else keep[-1]
        ha = float(((np.array(a_["origin"]) - ot) @ Bt[2]))
        hb = float(((np.array(b_["origin"]) - ot) @ Bt[2]))
        uv = np.array([[rim["u0"], rim["v0"]], [rim["u1"], rim["v1"]]])
        hmax = float(np.max(surface_h(top, np.linspace(uv[0, 0], uv[1, 0], 9)[:, None] + 0 * np.linspace(0, 1, 9),
                                      np.linspace(uv[0, 1], uv[1, 1], 9)[None, :] + 0 * np.linspace(0, 1, 9)[:, None])))
        hcap = max(hmax, rim_low) + rho + 0.3
        t = (hcap - ha) / (ha - hb) if abs(ha - hb) > 1e-6 else 0.0
        ao, aB = _frame_of(a_)
        # the last kept row carried straight on (its taper continued) up past the top, in the last row's plane
        cap = {k: round(a_[k] + t * (a_[k] - b_[k]), 4) for k in ("u0", "u1", "v0", "v1", "r")}
        cap["origin"] = _r(ao + aB[2] * (hcap - ha) / max(float(aB[2] @ Bt[2]), 0.2))
        cap["x_dir"], cap["z_dir"] = a_["x_dir"], a_["z_dir"]
    cap.setdefault("x_dir", _r(Bt[0], 5))
    cap.setdefault("z_dir", _r(Bt[2], 5))
    cap["note"] = "construction only: the loft ends here, above the top; the top cut removes it"
    out["cap"] = cap
    finish(keep)
    # when the rim and the cap sit much closer to the last row than the rows to each other, they are lofted from
    # the last row as a stretch of their own: one smooth loft across both spacings overshoots
    kr = out["rows"]
    if len(kr) >= 2:
        h_last = float(np.max((_row_pts(kr[-1]) - ot) @ Bt[2]))
        gap_rows = kr[-1]["level"] - kr[-2]["level"]
        if gap_rows > 3 * max(rim_low - h_last, 1e-6):
            out["breaks"] = sorted(set(out["breaks"]) | {len(kr) - 1})
    return out
