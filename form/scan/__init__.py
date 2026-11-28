"""Scan check: a 3D scan (STL, PLY, OBJ, 3MF, or a point cloud) checked against what it should be.

    attach(st, project, path)                 keep the scan with the design (a copy, by its SHA-256)
    check(st, project, tol=0.1)               align it (principal axes, then point-to-plane ICP), map its signed
                                              deviation from the design, list the regions beyond ±tol, map its wall
                                              thickness; stored for the head's geometry and the scan (the Bench
                                              entry "Scan check" is current only for both)
    fit(path_or_project, kind, at=[x, y, z])  a plane, sphere or cylinder fitted to the surface under a point
    measure(a, b, what="distance" | "angle")  between two fits, with a Monte Carlo uncertainty
    thickness(path)                           the scan's wall thickness, no reference needed
    flatbed(image, reference | dpi)           a flatbed scan measured like a measuring microscope (form/scan/flatbed.py)
    clean(path, max_error_mm=)                safe repairs, then a reduction held within a measured error
    to_step(st, path)                         the cleaned scan as a design, through the reconstruction route

Evidence, everywhere: every number is MEASURED from the scan; the scan's own accuracy is ASSUMED (0.1 mm, a desktop
structured-light scanner's usual figure, not a property of this scan) unless the person gives accuracy_mm, and the
answer says which. Nothing here invents a value the scan does not hold: a ray that leaves the scan has no thickness,
a region with too few points gives no fit.

The methods are in each module: fits.py (Shakarji 1998, Coope 1993), align.py (Chen and Medioni 1992, Low 2004),
deviation.py (Baerentzen and Aanaes 2005), clean.py, flatbed.py. numpy and scipy; the design's surface comes from
the kernel worker (op_scan_reference), at a stated chord.
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

import numpy as np

VERSION = 1
DEFAULT_ACCURACY_MM = 0.1
CAD_CHORD_MM = 0.01
ACCURACY_SOURCE = ("ASSUMED: 0.1 mm, the usual figure of a desktop structured-light scanner, not a property of this "
                   "scan; give accuracy_mm from the scanner's datasheet or a scan of a calibrated artefact")


class ScanError(ValueError):
    def __init__(self, msg: str, hint: str = ""):
        super().__init__(msg)
        self.hint = hint


def accuracy(mm: float | None) -> dict:
    if mm is None:
        return {"mm": DEFAULT_ACCURACY_MM, "given": False, "source": ACCURACY_SOURCE}
    if not 0 <= float(mm) < 10:
        raise ScanError("accuracy_mm is the scanner's accuracy in mm (for example 0.05).")
    return {"mm": float(mm), "given": True, "source": "given by the person"}


def _serr(e):
    from ..studio import StudioError
    return StudioError(str(e), getattr(e, "hint", ""))


def load(path) -> tuple[np.ndarray, np.ndarray, dict]:
    from ..texturing import read_mesh
    p = Path(str(path)).expanduser()
    if not p.is_file():
        raise ScanError(f"No scan at {p}.", "Give the absolute path of an STL, PLY, OBJ or 3MF.")
    try:
        V, F, info = read_mesh(p)
    except ValueError as e:
        raise ScanError(f"{p.name}: {e}", "STL, PLY, OBJ, 3MF, or a point cloud (XYZ, PTS, PLY of vertices).") from None
    return V, F, info


# ---- the scan kept with the design ----------------------------------------------------------------------------------

def _dir(st, p) -> Path:
    d = st.dir(p["id"]) / "artifacts" / "scans"
    d.mkdir(parents=True, exist_ok=True)
    return d


def scans(st, p) -> list:
    f = _dir(st, p) / "scans.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def attach(st, project: str, path, accuracy_mm: float | None = None) -> dict:
    from ..studio import sha_file
    p = st.load(project)
    src = Path(str(path)).expanduser()
    load(src)                                            # readable, or refused now
    sha = sha_file(src)
    d = _dir(st, p)
    dst = d / f"{sha[:12]}-{src.name}"
    if not dst.exists():
        shutil.copy2(src, dst)
    lst = [s for s in scans(st, p) if s["sha256"] != sha]
    rec = {"file": dst.name, "name": src.name, "sha256": sha, "ts": time.time(),
           "accuracy": accuracy(accuracy_mm)}
    lst.append(rec)
    (d / "scans.json").write_text(json.dumps(lst, indent=1), encoding="utf-8")
    return rec


def latest(st, p) -> dict | None:
    lst = scans(st, p)
    return lst[-1] if lst else None


# ---- the design's surface -------------------------------------------------------------------------------------------

def op_scan_reference(key, recipe_id, values, out, chord=CAD_CHORD_MM):
    """Worker: the design's surface at `chord`, welded, as an .npz (V, F)."""
    from .. import kernel
    from ..craft.meshtex import weld
    model = kernel._get_near(key, recipe_id, values, 0.05)
    faces = kernel._fine_faces(model, tol=float(chord))
    P, T, off = [], [], 0
    for f in faces:
        P.append(f["P"])
        T.append(np.asarray(f["T"], np.int64) + off)
        off += len(f["P"])
    V, F, keep = weld(np.concatenate(P), np.concatenate(T), 1e-5)
    F = F[keep]
    # long needles split (in their own plane: the surface does not move) so closest-point queries stay local
    from ..craft.meshtex import split_long_edges
    edge = max(float(np.ptp(V, axis=0).max()) / 40.0, 0.2)
    tag = np.zeros(len(F), np.int64)
    V, F, _t, _a, _ok = split_long_edges(V, F, tag, np.ones(len(F), bool), edge, 600_000)
    np.savez_compressed(out, V=V, F=F)
    return {"triangles": int(len(F)), "chord_mm": float(chord), "max_edge_mm": edge}


KERNEL_OPS = {"scan_reference": op_scan_reference}


def design_mesh(st, p) -> tuple[np.ndarray, np.ndarray]:
    g = st.keys(p)["geometry"]
    f = _dir(st, p) / f"design-v2-{g[:24]}.npz"
    if not f.is_file():
        rev = st.rev(p)
        r = st._k("scan_reference", timeout=600, key=g, recipe_id=st.rid(p), values=rev["values"], p=p, out=str(f))
        if isinstance(r, dict) and r.get("error"):
            raise ScanError(r["error"], r.get("hint", ""))
    z = np.load(f)
    return z["V"].astype(np.float64), z["F"].astype(np.int64)


# ---- the check --------------------------------------------------------------------------------------------------------

def compare(SV, SF, TV, TF, tol: float = 0.1, acc: dict | None = None, coarse: bool = True, cad_chord: float = 0.0,
            pose=None) -> dict:
    """Align a scan to a design mesh and map its deviation (both meshes given). Returns numbers and arrays."""
    from . import align as A, deviation as D
    acc = acc or accuracy(None)
    t0 = time.perf_counter()
    if pose is not None:
        al = {"R": np.asarray(pose["R"], float), "t": np.asarray(pose["t"], float), "how": "the pose given",
              "icp": {}, "centroid": SV.mean(axis=0), "rotation_deg": None}
    else:
        al = A.align(SV, SF, TV, TF, coarse=coarse)
    W = A.transform(SV, al)
    dev, _Q, _t = D.signed(W, TV, TF)
    st_ = D.stats(dev, tol)
    unc = D.uncertainty(W, al["icp"], A.transform(al["centroid"][None], al)[0], acc, cad_chord)
    u_pp = unc.pop("_per_point")
    reg = D.regions(W, SF, dev, tol)
    icp = {k: (round(v, 6) if isinstance(v, float) else v) for k, v in al["icp"].items()}
    out = {"alignment": {"how": al["how"], "R": np.round(al["R"], 9).tolist(), "t": np.round(al["t"], 6).tolist(),
                         "rotation_deg": None if al["rotation_deg"] is None else round(al["rotation_deg"], 4), **icp},
           "deviation": st_, "uncertainty": unc, "regions": regions_text(reg), "tolerance_mm": tol,
           "evidence": "MEASURED from the scan against the design; scan accuracy "
                       + ("given" if acc["given"] else "ASSUMED"),
           "seconds": round(time.perf_counter() - t0, 2)}
    return {"result": out, "W": W, "F": SF, "dev": dev, "u": u_pp}


def regions_text(reg: list) -> list:
    for r in reg:
        r["text"] = f"{r['kind']}: {r['area_mm2']:.1f} mm², peak {r['peak_mm']:+.3f} mm at {r['at']}"
    return reg


def _key(st, p, scan: dict, tol: float, acc: dict) -> str:
    from ..studio import H
    return H("scan-check", VERSION, st.keys(p)["geometry"], scan["sha256"], round(float(tol), 6), acc["mm"])


def _b64(a, dt):
    import base64
    return base64.b64encode(np.ascontiguousarray(a, dtype=dt).tobytes()).decode()


def check(st, project: str, scan: str | None = None, tol: float = 0.1, accuracy_mm: float | None = None,
          coarse: bool = True, thickness: bool = True) -> dict:
    """The attached scan (or `scan`, attached first) against the head: stored under its key."""
    p = st.load(project)
    rec = attach(st, project, scan, accuracy_mm) if scan else latest(st, p)
    if rec is None:
        raise ScanError("No scan is attached to this design.", "scan_check(project, action=\"check\", scan=<path>).")
    acc = rec["accuracy"] if accuracy_mm is None else accuracy(accuracy_mm)
    d = _dir(st, p)
    SV, SF, info = load(d / rec["file"])
    TV, TF = design_mesh(st, p)
    c = compare(SV, SF, TV, TF, tol, acc, coarse, CAD_CHORD_MM)
    res = c["result"]
    res["scan"] = {"name": rec["name"], "sha256": rec["sha256"], "triangles": int(len(SF)),
                   "units": info.get("units", "mm (assumed)")}
    if thickness:
        from . import deviation as D
        th = D.thickness(c["W"], SF)
        vals = th.pop("values")
        res["thickness"] = th
    else:
        vals = None
    key = _key(st, p, rec, tol, acc)
    view = d / f"view-{key[:20]}.json"
    lo = float(np.percentile(c["dev"], 1)) if len(c["dev"]) else -tol
    hi = float(np.percentile(c["dev"], 99)) if len(c["dev"]) else tol
    span = max(abs(lo), abs(hi), tol)
    data = {"format": "form-scan-view/1", "positions": _b64(c["W"], "<f4"), "indices": _b64(c["F"], "<u4"),
            "deviation": _b64(c["dev"], "<f4"), "range": [-span, span],
            **({"thickness": _b64(np.nan_to_num(vals, nan=-1.0), "<f4")} if vals is not None else {})}
    view.write_text(json.dumps(data), encoding="utf-8")
    dv = res["deviation"]
    res["headline"] = (f"{dv['within_tol_share'] * 100:.1f} % of the scan within ±{tol:g} mm; RMS {dv['rms_mm']:.3f} mm, "
                       f"{dv['min_mm']:+.3f} to {dv['max_mm']:+.3f} mm; alignment RMS "
                       f"{res['alignment'].get('rms_mm', 0):.3f} mm; ±{res['uncertainty']['u_max_mm']:.3f} mm (k = 1, "
                       f"scan accuracy {'given' if acc['given'] else 'ASSUMED'})")
    res.update({"key": key, "geometry": st.keys(p)["geometry"], "rev": p["head"], "view": view.name, "ts": time.time(),
                "range": [-span, span]})
    (d / f"check-{key[:20]}.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    (d / "last.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return res


def last(st, p) -> dict | None:
    try:
        return json.loads((_dir(st, p) / "last.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ---- fits on a scan ---------------------------------------------------------------------------------------------------

def _region_points(V, F, at, radius: float | None, crease_deg: float):
    """The vertices of the smooth region of the scan under the point `at` (and within radius of it)."""
    from ..texturing import pick, regions
    reg = regions(V, F, crease_deg)
    picked = pick(V, F, reg, [at])
    tri = np.isin(reg, picked)
    vs = np.unique(F[tri].reshape(-1))
    P = V[vs]
    if radius:
        P = P[np.linalg.norm(P - np.asarray(at, float), axis=1) <= radius]
        vs = vs[np.linalg.norm(V[vs] - np.asarray(at, float), axis=1) <= radius]
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    vn = np.zeros_like(V)
    for i in range(3):
        np.add.at(vn, F[tri, i], fn[tri])
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-30)
    return P, vn[vs]


def fit(path, kind: str, at=None, radius: float | None = None, crease_deg: float = 20.0,
        accuracy_mm: float | None = None, points=None) -> dict:
    """A plane, sphere or cylinder fitted to the scan's surface under `at` (or to the given points)."""
    from . import fits as FT
    acc = accuracy(accuracy_mm)
    if points is not None:
        P, N = np.asarray(points, float), None
    else:
        V, F, _ = load(path)
        if at is None:
            raise ScanError("Where? Give at=[x, y, z], a point on the surface to fit.", "")
        P, N = _region_points(V, F, at, radius, crease_deg)
    try:
        f = FT.fit(kind, P, N)
    except FT.FitError as e:
        raise ScanError(str(e), e.hint) from None
    out = FT.public(f, acc)
    out["_fit"] = f
    return out


def measure(fa: dict, fb: dict, what: str = "distance", accuracy_mm: float | None = None) -> dict:
    from . import fits as FT
    return FT.measure(fa["_fit"], fb["_fit"], what, accuracy(accuracy_mm))


def strip(d: dict) -> dict:
    return {k: v for k, v in d.items() if not k.startswith("_")}


# ---- cleanup, reduction, solid -----------------------------------------------------------------------------------------

def clean_file(path, out: str | None = None, max_error_mm: float | None = None, cap_planar: bool = False) -> dict:
    from ..texturing import audit, write
    from . import clean as C
    V, F, info = load(path)
    W, G, rec = C.clean(V, F, cap_planar=cap_planar)
    res = {"input": {"file": Path(str(path)).name, "triangles": int(len(F))}, "clean": rec}
    if max_error_mm:
        W, G, red = C.reduce(W, G, float(max_error_mm))
        res["reduce"] = red
    res["audit"] = audit(W, G, self_check=False)
    if out:
        res["file"] = write(out, W, G, "Form Studio cleaned scan")
    res["headline"] = (f"{len(F):,} to {len(G):,} triangles; "
                       + ("closed" if res["audit"]["closed"] else f"{res['audit']['open_edges']} open edges left")
                       + (f"; within {res['reduce']['deviation']['max_mm']:.3f} mm of the scan (measured)"
                          if res.get("reduce", {}).get("reduced") else ""))
    return res


def to_step(st, path, tolerance: float = 0.05, name: str | None = None, max_error_mm: float | None = None) -> dict:
    """The scan, cleaned, as a design through the reconstruction route (STEP when the route gives a B-rep)."""
    import tempfile
    with tempfile.TemporaryDirectory(prefix="form-scan-") as tmp:
        stem = Path(str(path)).stem
        clean_out = str(Path(tmp) / f"{stem}-clean.stl")
        c = clean_file(path, clean_out, max_error_mm)
        kw = {"tolerance": tolerance, "route": "auto"}
        if name:
            kw["name"] = name
        r = st.reconstruct(Path(clean_out), **kw)
    sm = r.get("summary") or {}
    return {"clean": {k: c[k] for k in ("headline", "clean") if k in c}, "project": r.get("project"),
            "summary": sm, "headline": sm.get("headline") or "",
            "step": "exported by the design's pipeline when its route gives a B-rep (parametric or surface body); "
                    "a mesh body exports STL and 3MF, not STEP"}
