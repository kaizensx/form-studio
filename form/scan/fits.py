"""Least-squares fits of planes, spheres, cylinders and circles to measured points, and the measurements between them.

Every fit minimises the sum of squared geometric (orthogonal) distances, the Gaussian best fit of coordinate
metrology (ISO 10360-6 tests it; the algorithms are those of Shakarji, "Least-squares fitting algorithms of the NIST
algorithm testing system", J. Res. NIST 103(6), 1998):

    plane     total least squares: the centroid and the smallest right singular vector of the centred points
    sphere    the linear (algebraic) fit of Coope ("Circle fitting by linear and nonlinear least squares",
              J. Optim. Theory Appl. 76(2), 1993) as the start, then Gauss-Newton on |p - c| - r
    cylinder  the axis started from the normals (they are square to the axis: the smallest eigenvector of their
              scatter) or the points' principal axis, then Gauss-Newton on dist(p, axis) - r with the axis moved in
              its own frame (two angles, two offsets), as Shakarji sec. 3.4
    circle    in a plane: Kasa's algebraic start, then Gauss-Newton (form/phototrace.py fit_circle)

Outliers: after the first fit, points further than 3 sigma (sigma = the RMS residual) are dropped and the fit is
made again, twice at most; the count dropped is reported.

Each result carries the residuals (RMS, the largest, the form error: largest minus smallest signed residual), the
standard uncertainty of each parameter from the Gauss-Newton covariance sigma^2 (J^T J)^-1 (sigma^2 = sum of squared
residuals over n - p; a statistical figure of the fit alone), and the points used. A measurement between fits
(distance, angle) propagates both fits' covariances by Monte Carlo (Supplement 1 to the GUM, JCGM 101:2008) and adds
the scan's own accuracy, which is ASSUMED unless the person gives it.

numpy only.
"""
from __future__ import annotations

import math

import numpy as np

KINDS = ("plane", "sphere", "cylinder")
MC_DRAWS = 4000


class FitError(ValueError):
    def __init__(self, msg: str, hint: str = ""):
        super().__init__(msg)
        self.hint = hint


def _unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) or 1.0)


def _frame(a):
    a = _unit(a)
    ref = np.array([1.0, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1.0, 0])
    e1 = _unit(np.cross(a, ref))
    return e1, np.cross(a, e1)


def _stats(res, p, extra=None) -> dict:
    n = len(res)
    dof = max(n - p, 1)
    s2 = float((res ** 2).sum() / dof)
    return {"points": int(n), "rms_mm": round(float(np.sqrt((res ** 2).mean())), 6),
            "max_residual_mm": round(float(np.abs(res).max()), 6),
            "form_error_mm": round(float(res.max() - res.min()), 6), "sigma_mm": math.sqrt(s2), **(extra or {})}


def _plane(P):
    c = P.mean(axis=0)
    _u, s, vt = np.linalg.svd(P - c, full_matrices=False)
    n = vt[2]
    res = (P - c) @ n
    st = _stats(res, 3)
    # covariance of the normal's tilt about the two in-plane axes and of the offset: sigma^2 / (sum of squared
    # coordinates along that axis) and sigma^2 / n
    s2 = st["sigma_mm"] ** 2
    cov_tilt = np.diag([s2 / max(s[0] ** 2, 1e-30), s2 / max(s[1] ** 2, 1e-30)])
    return {"kind": "plane", "point": c, "normal": n, "axes": vt[:2], "res": res, "stats": st,
            "cov": {"tilt": cov_tilt, "offset": s2 / len(P)}}


def _sphere(P):
    A = np.column_stack([2 * P, np.ones(len(P))])
    b = (P ** 2).sum(1)
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    c = sol[:3]
    r = math.sqrt(max(sol[3] + c @ c, 1e-18))
    x = np.r_[c, r]
    for _ in range(30):
        d = P - x[:3]
        rho = np.maximum(np.linalg.norm(d, axis=1), 1e-12)
        res = rho - x[3]
        J = np.column_stack([-d / rho[:, None], -np.ones(len(P))])
        step, *_ = np.linalg.lstsq(J, -res, rcond=None)
        x = x + step
        if np.linalg.norm(step) < 1e-12 * max(1.0, x[3]):
            break
    d = P - x[:3]
    rho = np.linalg.norm(d, axis=1)
    res = rho - x[3]
    J = np.column_stack([-d / np.maximum(rho, 1e-12)[:, None], -np.ones(len(P))])
    st = _stats(res, 4)
    cov = st["sigma_mm"] ** 2 * np.linalg.pinv(J.T @ J)
    return {"kind": "sphere", "center": x[:3], "radius": float(x[3]), "res": res, "stats": st, "cov": cov}


def _cyl_res(P, x0, a, r):
    d = P - x0
    perp = d - np.outer(d @ a, a)
    rho = np.linalg.norm(perp, axis=1)
    return rho - r, perp, rho


def _cylinder_from(P, a0):
    a = _unit(a0)
    e1, e2 = _frame(a)
    # start: a circle fit in the plane square to the axis
    c = P.mean(axis=0)
    Q = np.column_stack([(P - c) @ e1, (P - c) @ e2])
    A = np.column_stack([2 * Q, np.ones(len(Q))])
    sol, *_ = np.linalg.lstsq(A, (Q ** 2).sum(1), rcond=None)
    x0 = c + sol[0] * e1 + sol[1] * e2
    r = math.sqrt(max(sol[2] + sol[0] ** 2 + sol[1] ** 2, 1e-18))
    for _ in range(60):
        e1, e2 = _frame(a)
        res, perp, rho = _cyl_res(P, x0, a, r)
        u = perp / np.maximum(rho, 1e-12)[:, None]
        t = (P - x0) @ a
        # parameters: offsets of x0 along e1, e2; tilts of a toward e1, e2; r
        J = np.column_stack([-(u @ e1), -(u @ e2), -(u @ e1) * t, -(u @ e2) * t, -np.ones(len(P))])
        step, *_ = np.linalg.lstsq(J, -res, rcond=None)
        x0 = x0 + step[0] * e1 + step[1] * e2
        a = _unit(a + step[2] * e1 + step[3] * e2)
        r = r + step[4]
        if np.linalg.norm(step) < 1e-12 * max(1.0, abs(r)):
            break
    # the axis point nearest the points' centre, for a stable report
    x0 = x0 + ((P.mean(axis=0) - x0) @ a) * a
    res, perp, rho = _cyl_res(P, x0, a, r)
    e1, e2 = _frame(a)
    u = perp / np.maximum(rho, 1e-12)[:, None]
    t = (P - x0) @ a
    J = np.column_stack([-(u @ e1), -(u @ e2), -(u @ e1) * t, -(u @ e2) * t, -np.ones(len(P))])
    st = _stats(res, 5)
    cov = st["sigma_mm"] ** 2 * np.linalg.pinv(J.T @ J)
    tt = (P - x0) @ a
    return {"kind": "cylinder", "point": x0, "axis": a, "radius": float(abs(r)), "frame": (e1, e2), "res": res,
            "stats": st, "cov": cov, "length": float(tt.max() - tt.min())}


def _cylinder(P, N=None):
    starts = []
    if N is not None and len(N) == len(P):
        w, v = np.linalg.eigh(np.cov(np.asarray(N, float).T))
        starts.append(v[:, 0])
    w, v = np.linalg.eigh(np.cov((P - P.mean(0)).T))
    starts += [v[:, 2], v[:, 0], v[:, 1]]
    best = None
    for a0 in starts:
        try:
            f = _cylinder_from(P, a0)
        except np.linalg.LinAlgError:
            continue
        if best is None or f["stats"]["rms_mm"] < best["stats"]["rms_mm"]:
            best = f
    if best is None:
        raise FitError("The cylinder fit did not converge.", "Pick more of the cylinder's surface.")
    return best


def fit(kind: str, P, N=None, trim: float = 3.0) -> dict:
    """The fit of `kind` to points P (n, 3) (normals N help a cylinder start). Internal form: numpy arrays."""
    P = np.asarray(P, float)
    need = {"plane": 3, "sphere": 4, "cylinder": 6}
    if kind not in need:
        raise FitError(f"Unknown fit “{kind}”.", "plane, sphere or cylinder.")
    if len(P) < max(need[kind] * 3, 12):
        raise FitError(f"{len(P)} points are too few for a {kind}.", "Pick a larger part of the surface.")
    fn = {"plane": lambda Q, M: _plane(Q), "sphere": lambda Q, M: _sphere(Q), "cylinder": _cylinder}[kind]
    keep = np.ones(len(P), bool)
    f = fn(P, N)
    dropped = 0
    for _ in range(2):
        if trim <= 0:
            break
        res = np.zeros(len(P))
        res[keep] = f["res"]
        sig = f["stats"]["rms_mm"]
        new = keep & (np.abs(res) <= trim * max(sig, 1e-12))
        if new.sum() == keep.sum() or new.sum() < need[kind] * 3:
            break
        keep = new
        f = fn(P[keep], None if N is None else np.asarray(N)[keep])
    dropped = int(len(P) - keep.sum())
    f["stats"]["outliers_dropped"] = dropped
    f["used"] = keep
    return f


def public(f: dict, accuracy: dict) -> dict:
    """A fit as JSON: parameters with their standard uncertainty (fit statistics) and the scan's accuracy."""
    st = dict(f["stats"])
    st.pop("sigma_mm", None)
    u_scan = accuracy["mm"]
    out = {"kind": f["kind"], "residuals": st, "evidence": "MEASURED from the scan (least-squares fit)",
           "scan_accuracy": accuracy}
    r6 = lambda v: [round(float(x), 6) for x in v]
    if f["kind"] == "plane":
        out.update({"point": r6(f["point"]), "normal": r6(f["normal"]), "flatness_mm": st["form_error_mm"],
                    "u_tilt_deg": round(math.degrees(math.sqrt(max(np.diag(f["cov"]["tilt"])))), 6)})
    elif f["kind"] == "sphere":
        u = np.sqrt(np.diag(f["cov"]))
        out.update({"center": r6(f["center"]), "radius_mm": round(f["radius"], 6), "diameter_mm": round(2 * f["radius"], 6),
                    "u_center_mm": r6(u[:3]), "u_radius_mm": round(math.hypot(float(u[3]), u_scan), 6), "u_radius_fit_mm": round(float(u[3]), 6),
                    "u_diameter_mm": round(2 * math.hypot(float(u[3]), u_scan), 6), "sphericity_mm": st["form_error_mm"]})
    else:
        u = np.sqrt(np.diag(f["cov"]))
        out.update({"point": r6(f["point"]), "axis": r6(f["axis"]), "radius_mm": round(f["radius"], 6),
                    "diameter_mm": round(2 * f["radius"], 6), "length_mm": round(f["length"], 4),
                    "u_radius_mm": round(math.hypot(float(u[4]), u_scan), 6), "u_radius_fit_mm": round(float(u[4]), 6), "u_diameter_mm": round(2 * math.hypot(float(u[4]), u_scan), 6),
                    "u_axis_deg": round(math.degrees(float(max(u[2], u[3]))), 6), "cylindricity_mm": st["form_error_mm"]})
    out["note"] = ("u_* are standard uncertainties (k = 1): the fit's statistics combined with the scan's accuracy "
                   "where stated; the scan's accuracy is " + ("given" if accuracy.get("given") else "ASSUMED") + ".")
    return out


# ---- elements and measurements --------------------------------------------------------------------------------------

def _draw(f, rng, n):
    """n random draws of the fit's geometric element from its covariance: points and directions."""
    if f["kind"] == "plane":
        e1, e2 = f["axes"]
        t = rng.multivariate_normal(np.zeros(2), f["cov"]["tilt"], n)
        nrm = f["normal"][None, :] + t[:, :1] * e1 + t[:, 1:] * e2
        nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
        pt = f["point"][None, :] + rng.normal(0, math.sqrt(f["cov"]["offset"]), (n, 1)) * f["normal"]
        return {"kind": "plane", "point": pt, "dir": nrm}
    if f["kind"] == "sphere":
        x = rng.multivariate_normal(np.r_[f["center"], f["radius"]], f["cov"], n)
        return {"kind": "point", "point": x[:, :3]}
    e1, e2 = f["frame"]
    x = rng.multivariate_normal(np.zeros(5), f["cov"], n)
    pt = f["point"][None, :] + x[:, :1] * e1 + x[:, 1:2] * e2
    ax = f["axis"][None, :] + x[:, 2:3] * e1 + x[:, 3:4] * e2
    ax /= np.linalg.norm(ax, axis=1, keepdims=True)
    return {"kind": "line", "point": pt, "dir": ax}


def _nominal(f):
    if f["kind"] == "plane":
        return {"kind": "plane", "point": f["point"][None], "dir": f["normal"][None]}
    if f["kind"] == "sphere":
        return {"kind": "point", "point": f["center"][None]}
    return {"kind": "line", "point": f["point"][None], "dir": f["axis"][None]}


def _dist(a, b):
    """Distance between two elements (arrays of draws): point, line, plane."""
    ka, kb = a["kind"], b["kind"]
    if ka == "point" and kb == "point":
        return np.linalg.norm(a["point"] - b["point"], axis=1), "centre to centre"
    if {ka, kb} == {"point", "plane"}:
        p, q = (a, b) if ka == "point" else (b, a)
        return np.abs(np.einsum("ij,ij->i", p["point"] - q["point"], q["dir"])), "point to plane"
    if {ka, kb} == {"point", "line"}:
        p, q = (a, b) if ka == "point" else (b, a)
        d = p["point"] - q["point"]
        return np.linalg.norm(d - np.einsum("ij,ij->i", d, q["dir"])[:, None] * q["dir"], axis=1), "point to axis"
    if ka == "line" and kb == "line":
        c = np.cross(a["dir"], b["dir"])
        cn = np.linalg.norm(c, axis=1)
        d = b["point"] - a["point"]
        par = cn < 1e-6
        out = np.where(par, np.linalg.norm(d - np.einsum("ij,ij->i", d, a["dir"])[:, None] * a["dir"], axis=1),
                       np.abs(np.einsum("ij,ij->i", d, c)) / np.maximum(cn, 1e-30))
        return out, "axis to axis (shortest distance; parallel axes: their separation)"
    if ka == "plane" and kb == "plane":
        # the distance of B's point from A's plane, and of A's point from B's: their mean (parallel planes)
        d1 = np.abs(np.einsum("ij,ij->i", b["point"] - a["point"], a["dir"]))
        d2 = np.abs(np.einsum("ij,ij->i", a["point"] - b["point"], b["dir"]))
        return 0.5 * (d1 + d2), "plane to plane (each one's centre from the other, averaged)"
    p, q = (a, b) if ka == "line" else (b, a)            # line to plane: the axis point's distance from the plane
    return np.abs(np.einsum("ij,ij->i", p["point"] - q["point"], q["dir"])), "axis point to plane"


def _angle(a, b):
    if "dir" not in a or "dir" not in b:
        raise FitError("An angle needs two planes or axes.", "A sphere has no direction.")
    c = np.abs(np.einsum("ij,ij->i", a["dir"], b["dir"]))
    ang = np.degrees(np.arccos(np.clip(c, -1, 1)))
    if {a["kind"], b["kind"]} == {"line", "plane"}:
        return 90.0 - ang, "axis to plane"
    return ang, ("plane to plane" if a["kind"] == "plane" == b["kind"] else "axis to axis")


def measure(fa: dict, fb: dict, what: str, accuracy: dict, seed: int = 0) -> dict:
    """distance or angle between two fits, with a Monte Carlo standard uncertainty."""
    rng = np.random.default_rng(seed)
    na, nb = _nominal(fa), _nominal(fb)
    da, db = _draw(fa, rng, MC_DRAWS), _draw(fb, rng, MC_DRAWS)
    if what == "distance":
        v, how = _dist(na, nb)
        s, _ = _dist(da, db)
        u_fit = float(np.std(s))
        u = math.hypot(u_fit, accuracy["mm"])
        return {"what": "distance", "between": how, "value_mm": round(float(v[0]), 6), "u_mm": round(u, 6),
                "U_mm_k2": round(2 * u, 6), "u_fit_mm": round(u_fit, 6), "u_scan_mm": accuracy["mm"],
                "evidence": "MEASURED from the scan (fits); scan accuracy " + ("given" if accuracy.get("given") else "ASSUMED"),
                "method": "Monte Carlo over both fits' covariances (JCGM 101:2008), the scan's accuracy added in quadrature"}
    if what == "angle":
        v, how = _angle(na, nb)
        s, _ = _angle(da, db)
        u = float(np.std(s))
        return {"what": "angle", "between": how, "value_deg": round(float(v[0]), 6), "u_deg": round(u, 6),
                "U_deg_k2": round(2 * u, 6), "evidence": "MEASURED from the scan (fits)",
                "method": "Monte Carlo over both fits' covariances (JCGM 101:2008); the scan's accuracy is left out: a "
                          "uniform scale error does not change an angle, a local distortion would and is not known"}
    raise FitError(f"Unknown measurement “{what}”.", "distance or angle.")
