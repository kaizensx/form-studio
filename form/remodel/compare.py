"""compare_to_reference: how far a design (or one part of it) is from the mesh it rebuilds, and where.

- Two-sided Hausdorff, mean and 99th percentile, from points sampled on both surfaces (exact point-to-triangle
  distances, form/recon/distance.py).
- The worst regions: samples further than the tolerance, grouped by place, each with its largest deviation, its area,
  where it is in words and coordinates, the nearest feature of the reference analysis, and which way it is off (the
  design has material the mesh lacks, or lacks material the mesh has).
- Per feature of the reference analysis (holes, bosses, fillets, slots, walls...): the largest deviation over its
  faces, and for round features the design's own diameter or radius fitted about the same axis.
- A picture: the design coloured by its distance to the mesh, and the mesh coloured by its distance to the design.

Evidence: computed on the design's tessellation and the mesh as given.
"""
from __future__ import annotations

import base64

import numpy as np

from .analyze import _r, where


def _arr(b64, dtype, cols):
    return np.frombuffer(base64.b64decode(b64), dtype=dtype).reshape(-1, cols)


def design_mesh(view: dict, part: str | None = None) -> tuple[np.ndarray, np.ndarray]:
    """The design's triangles from a Studio view, in the assembled frame; only `part` when given."""
    asm = view.get("assembly") or {}
    place = {}
    for p in asm.get("parts", []) if not asm.get("error") else []:
        M = np.array(p["placement"]["m"], dtype=np.float64)
        place[p["id"]] = M
        place[p.get("label", p["id"])] = M
    Ps, Ts, off = [], [], 0
    known = sorted({m.get("part", "") for m in view["mesh"] if m.get("part")})
    labels = {p["id"]: p.get("label", "") for p in asm.get("parts", [])} if asm else {}
    if part and part not in known:
        by_label = [i for i, lab in labels.items() if lab.lower() == part.lower()]
        if by_label:
            part = by_label[0]
        else:
            raise ValueError(f"The design has no part “{part}”. Parts: "
                             + (", ".join(f"{i} ({labels.get(i, '')})" for i in known) or "none (it is one part)") + ".")
    for m in view["mesh"]:
        if part and m.get("part") != part:
            continue
        P = _arr(m["positions"], np.float32, 3).astype(np.float64)
        T = _arr(m["indices"], np.uint32, 3).astype(np.int64)
        M = place.get(m.get("part", ""))
        if M is not None:
            P = P @ M[:, :3].T + M[:, 3]
        Ps.append(P)
        Ts.append(T + off)
        off += len(P)
    if not Ps:
        raise ValueError("The design has no triangles to compare.")
    return np.concatenate(Ps), np.concatenate(Ts)


def compare(V, F, P, T, tol: float = 0.1, analysis: dict | None = None, name: str = "part") -> dict:
    from ..recon.distance import MeshDistance, area_stats, sample_surface, sample_weights
    from .occupancy import Occupancy
    diag = float(np.linalg.norm(np.ptp(np.vstack([V, P]), axis=0)))
    spacing = max(diag / 400, 0.05)
    SA, tA, spa = sample_surface(V, F, spacing)           # on the mesh
    SB, tB, spb = sample_surface(P, T, spacing)           # on the design
    mdB, mdA = MeshDistance(P, T, spacing), MeshDistance(V, F, spacing)
    dA = mdB.closest(SA)[0]
    dB = mdA.closest(SB)[0]
    lo = np.minimum(V.min(0), P.min(0))
    hi = np.maximum(V.max(0), P.max(0))
    hd = float(max(dA.max(), dB.max()))
    # area-weighted: each sample counts for the surface it stands for, and each surface for half (a densely meshed
    # fillet or the mesh's many small triangles must not outvote a large face that is off)
    wA, wB = sample_weights(V, F, tA), sample_weights(P, T, tB)
    sA, sB = area_stats(dA, wA, tol), area_stats(dB, wB, tol)
    both = area_stats(np.r_[dA, dB], np.r_[wA / max(wA.sum(), 1e-300), wB / max(wB.sum(), 1e-300)], tol)
    out = {"evidence": "computed (design tessellation against the mesh as given; statistics weighted by area)",
           "name": name, "tolerance_mm": tol,
           "hausdorff_mm": round(hd, 4), "mesh_to_design_max_mm": round(float(dA.max()), 4),
           "design_to_mesh_max_mm": round(float(dB.max()), 4), "mean_mm": round(both["mean_mm"], 4),
           "rms_mm": round(both["rms_mm"], 4), "p95_mm": round(both["p95_mm"], 4), "p99_mm": round(both["p99_mm"], 4),
           "within_tolerance": bool(hd <= tol),
           "over_tolerance_area_pct": round(both["over_tolerance_area_pct"], 3),
           "by_direction": {"mesh_to_design": {k: round(v, 4) for k, v in sA.items()},
                            "design_to_mesh": {k: round(v, 4) for k, v in sB.items()}},
           "weighting": "area (both surfaces count equally)",
           "sample_spacing_mm": round(float(max(spa, spb)), 4), "samples": int(len(SA) + len(SB))}
    # which way is it off: inside or outside the other solid
    occ_design = Occupancy(P, T, h=max(diag / 500, 0.05))
    occ_mesh = Occupancy(V, F, h=max(diag / 500, 0.05))
    bad_pts, bad_dev, bad_kind = [], [], []
    mA = dA > tol
    if mA.any():
        ins = occ_design.inside(SA[mA])
        bad_pts.append(SA[mA]); bad_dev.append(dA[mA])
        bad_kind.append(np.where(ins, "extra", "missing"))   # mesh surface inside the design: the design has extra
    mB = dB > tol
    if mB.any():
        ins = occ_mesh.inside(SB[mB])
        bad_pts.append(SB[mB]); bad_dev.append(dB[mB])
        bad_kind.append(np.where(ins, "missing", "extra"))   # design surface inside the mesh: it lacks material
    feats = [f for f in (analysis or {}).get("features", []) if f.get("at")]
    regions = []
    if bad_pts:
        from scipy.sparse.csgraph import connected_components
        from scipy.spatial import cKDTree
        Q, D, K = np.vstack(bad_pts), np.concatenate(bad_dev), np.concatenate(bad_kind)
        if len(Q) > 60000:
            sel = np.random.default_rng(0).choice(len(Q), 60000, replace=False)
            Q, D, K = Q[sel], D[sel], K[sel]
        tree = cKDTree(Q)
        g = tree.sparse_distance_matrix(tree, max(2.5 * spacing, 1.0), output_type="coo_matrix")
        _, lab = connected_components(g, directed=False)
        for l in np.unique(lab):
            s = lab == l
            c = Q[s][np.argmax(D[s])]
            kinds, cnt = np.unique(K[s], return_counts=True)
            row = {"max_mm": round(float(D[s].max()), 3), "area_mm2": round(float(s.sum()) * spacing * spacing / 2, 2),
                   "at": _r(c), "where": where(c, lo, hi), "box": [_r(Q[s].min(0)), _r(Q[s].max(0))],
                   "design_has": {"extra": "material the mesh does not have", "missing": "less material than the mesh"}[
                       str(kinds[np.argmax(cnt)])]}
            if feats:
                dd = [float(np.linalg.norm(np.asarray(f["at"]) - c)) for f in feats]
                j = int(np.argmin(dd))
                if dd[j] < 8:
                    row["near_feature"] = _feature_name(feats[j])
            regions.append(row)
        regions.sort(key=lambda r: -(r["max_mm"] * max(r["area_mm2"], 0.01) ** 0.5))
    out["worst_regions"] = regions[:12]
    out["regions_over_tolerance"] = len(regions)
    # per feature of the reference
    rows = []
    if analysis is not None:
        tri_dev = np.zeros(len(F))
        np.maximum.at(tri_dev, tA, dA)
        from ..recon import fit as fitmod
        for f in analysis.get("features", []):
            tr = f.get("_tris")
            if tr is None or not len(tr):
                continue
            dev = float(tri_dev[tr].max())
            row = {"feature": _feature_name(f), "max_deviation_mm": round(dev, 3), "ok": bool(dev <= tol)}
            if f["kind"] in ("hole", "boss", "fillet") and isinstance(f.get("axis"), str) and ("diameter" in f or "radius" in f):
                # the design's own radius about the same axis, from its surface points near the feature
                ref_pts = V[np.unique(F[tr])]
                k = "xyz".index(f["axis"])
                a = np.asarray(f["axis_vec"], dtype=np.float64) if "axis_vec" in f else np.eye(3)[k]
                try:
                    from scipy.spatial import cKDTree
                    tree_r = cKDTree(ref_pts)
                    dd, _ = tree_r.query(SB, k=1)
                    pts = SB[dd < max(4 * tol, 0.6)]
                    if len(pts) >= 12:
                        pr = fitmod.fit_on_axis("cylinder", pts, np.asarray(f["at"], dtype=np.float64), a)
                        if pr is not None and pr.max < max(tol, 0.05) * 3:
                            if "diameter" in f:
                                row["reference_diameter"] = f["diameter"]
                                row["design_diameter"] = round(2 * float(pr.p["r"]), 3)
                            else:
                                row["reference_radius"] = f["radius"]
                                row["design_radius"] = round(float(pr.p["r"]), 3)
                except Exception:                       # noqa: BLE001
                    pass
            rows.append(row)
        rows.sort(key=lambda r: -r["max_deviation_mm"])
    out["features"] = rows[:40]
    out["features_over_tolerance"] = sum(1 for r in rows if not r["ok"])
    out["_P"], out["_T"], out["_V"], out["_F"] = P, T, V, F
    out["_rec_dev"] = mdA.closest(P)[0]
    out["_mesh_dev"] = mdB.closest(V)[0]
    return out


SUMMARY = ("hausdorff_mm", "mesh_to_design_max_mm", "design_to_mesh_max_mm", "mean_mm", "rms_mm", "p95_mm", "p99_mm",
           "within_tolerance",
           "over_tolerance_area_pct", "regions_over_tolerance", "features_over_tolerance")


def compare_aligned(V, F, P, T, tol: float = 0.1, analysis: dict | None = None, name: str = "part",
                    align: str = "auto") -> dict:
    """compare(), and the same after the best rigid fit of the mesh onto the design when the mesh may only be moved
    or turned (an export placed on the print bed, a model whose origin moved).

    align "auto": only when the mesh as placed is not within tolerance and the fit moves it by more than the
    tolerance; the aligned comparison is used when it is within tolerance, or when the motion is large (over 1 mm
    and ten tolerances) and takes the Hausdorff distance below a quarter of the unaligned one. A small offset that
    alignment does not remove is a difference of the design, so it is reported as placed (with what alignment would
    give). "on": always aligned. "off": as placed.

    Returns {"raw": compare() as placed, "res": the comparison to report, "aligned": bool, "fit": rigid_fit() or
    None, "candidate": the aligned comparison or None, "why": why it was or was not used}."""
    if align not in ("auto", "on", "off"):
        raise ValueError(f"align is auto, on or off, not {align!r}")
    raw = compare(V, F, P, T, tol=tol, analysis=analysis, name=name)
    out = {"raw": raw, "res": raw, "aligned": False, "fit": None, "candidate": None, "why": ""}
    if align == "off":
        out["why"] = "alignment off"
        return out
    if align == "auto" and raw["within_tolerance"]:
        out["why"] = "within tolerance as placed"
        return out
    fit = rigid_fit(V, F, P, T)
    if not fit:
        out["why"] = "the rigid fit did not converge"
        return out
    out["fit"] = fit
    if align == "auto" and fit["max_displacement_mm"] <= tol:
        out["why"] = "the best fit moves the mesh by less than the tolerance: it is already in place"
        return out
    Va = V @ fit["R"].T + fit["t"]
    al = compare(Va, F, P, T, tol=tol, analysis=moved_analysis(analysis, fit["R"], fit["t"]), name=name)
    out["candidate"] = al
    big = fit["max_displacement_mm"] >= max(10 * tol, 1.0) and al["hausdorff_mm"] <= 0.25 * raw["hausdorff_mm"]
    if align == "on" or al["within_tolerance"] or big:
        out["res"], out["aligned"] = al, True
        out["why"] = ("asked for" if align == "on" else "within tolerance once moved" if al["within_tolerance"]
                      else "moved far, and much closer once moved")
    else:
        out["why"] = ("aligning does not bring it within tolerance and the motion is small: the difference is the "
                      "design's")
    return out


def rigid_fit(V, F, P, T) -> dict:
    """The rigid motion that best puts the mesh (V, F) onto the design (P, T): x_design = R x_mesh + t.

    Three starts, each refined by point-to-plane ICP (form/scan/align.py): as placed (a small shift), the boxes'
    centres matched (a print export put on the bed, an origin moved) and the principal axes matched (also turned).
    The one with the smallest fit residual is kept. Returns R, t, what the motion does to the mesh (its centre's
    offset from where it sits on the design, the angle and axis of the turn, the largest displacement of a corner of
    its box) and the fit's record."""
    from ..scan import align as al
    c_m, c_d = (V.min(0) + V.max(0)) / 2, (P.min(0) + P.max(0)) / 2
    starts = (("as placed", {"R0": np.eye(3), "t0": np.zeros(3)}),
              ("box centres matched", {"R0": np.eye(3), "t0": c_d - c_m}),
              ("principal axes matched", {"coarse": True}))
    target = al.Target(P, T)                            # one for every start
    S, _ = al.sample(V, F, 3000, seed=2)
    diag = float(np.linalg.norm(np.ptp(np.vstack([V, P]), axis=0)))
    best = None
    for how, kw in starts:
        try:
            pose = al.align(V, F, P, T, n=6000, target=target, **kw)
        except Exception:                               # noqa: BLE001 - a start that does not converge is skipped
            continue
        pose["start"] = how
        # ranked on every sample, untrimmed (the fit's own residual leaves the worst tenth out)
        pose["score"] = float(np.sqrt(np.mean(target.closest(S @ np.asarray(pose["R"]).T + pose["t"], exact=False)[0] ** 2)))
        if best is None or pose["score"] < best["score"]:
            best = pose
        if best["score"] < 1e-4 * diag:                 # on the design already: the other starts cannot do better
            break
    if best is None:
        return {}
    R, t = np.asarray(best["R"], float), np.asarray(best["t"], float)
    corners = np.array([[x, y, z] for x in (V.min(0)[0], V.max(0)[0]) for y in (V.min(0)[1], V.max(0)[1])
                        for z in (V.min(0)[2], V.max(0)[2])])
    disp = float(np.linalg.norm(corners @ R.T + t - corners, axis=1).max())
    ang = float(best["rotation_deg"])
    # the mesh's motion away from the design is the inverse of R: the same angle about the opposite axis
    w = -np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    axis = w / np.linalg.norm(w) if np.linalg.norm(w) > 1e-12 else np.array([0.0, 0.0, 1.0])
    offset = c_m - (R @ c_m + t)                        # where the mesh's centre is, from where it sits on the design
    offset = np.where(np.abs(offset) < 1e-6, 0.0, offset)
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, t
    return {"R": R, "t": t, "offset": offset, "moved_mm": float(np.linalg.norm(offset)), "rotated_deg": ang,
            "axis": axis, "max_displacement_mm": disp, "start": best["start"], "how": best["how"],
            "fit_rms_mm": best["score"], "used_share": float(best["icp"]["used_share"]),
            "u_translation_mm": float(best["icp"].get("u_translation_mm", 0.0)),
            "u_rotation_deg": float(best["icp"].get("u_rotation_deg", 0.0)),
            "ambiguous": best["icp"].get("ambiguous"), "mesh_to_design": M}


def moved_analysis(analysis: dict | None, R, t) -> dict | None:
    """The reference analysis with its features' places and axes carried by the rigid motion (R, t)."""
    if analysis is None:
        return None
    feats = []
    for f in analysis.get("features", []):
        g = dict(f)
        if f.get("at") is not None:
            g["at"] = (R @ np.asarray(f["at"], dtype=np.float64) + t).tolist()
        if isinstance(f.get("axis"), str) and f["axis"] in ("x", "y", "z"):
            g["axis_vec"] = R @ np.eye(3)["xyz".index(f["axis"])]
        feats.append(g)
    return {**analysis, "features": feats}


def alignment_public(fit: dict) -> dict:
    """The rigid motion in words and numbers (JSON)."""
    o = fit["offset"]
    return {"moved_mm": round(fit["moved_mm"], 3), "offset_mm": _r(o), "rotated_deg": round(fit["rotated_deg"], 3),
            "axis": _r(fit["axis"], 4), "max_displacement_mm": round(fit["max_displacement_mm"], 3),
            "found_from": fit["start"], "fit": fit["how"], "fit_rms_mm": round(fit["fit_rms_mm"], 4),
            "fit_used_share": round(fit["used_share"], 3),
            "uncertainty": {"translation_mm": round(fit["u_translation_mm"], 4),
                            "rotation_deg": round(fit["u_rotation_deg"], 4)},
            "mesh_to_design": [[round(float(v), 6) for v in row] for row in fit["mesh_to_design"]],
            **({"ambiguous": fit["ambiguous"]} if fit.get("ambiguous") else {})}


def describe_motion(fit: dict) -> str:
    """'moved 106.3 mm (x -80, y -70, z 0)' and ', turned 90° about z' where it is turned."""
    o = fit["offset"]
    s = f"moved {fit['moved_mm']:.3g} mm (x {o[0]:+.4g}, y {o[1]:+.4g}, z {o[2]:+.4g})"
    if fit["rotated_deg"] >= 0.05:
        a = fit["axis"]
        k = int(np.argmax(np.abs(a)))
        about = (("-" if a[k] < 0 else "") + "xyz"[k]) if abs(a[k]) > 0.999 else f"({a[0]:.3f}, {a[1]:.3f}, {a[2]:.3f})"
        s += f", turned {fit['rotated_deg']:.3g}° about {about}"
    return s


def _feature_name(f) -> str:
    bits = [f["id"]]
    if "diameter" in f:
        bits.append(f"dia {f['diameter']:g}")
    elif "radius" in f:
        bits.append(f"R{f['radius']:g}")
    elif "thickness" in f:
        bits.append(f"{f['thickness']:g} thick")
    elif "width" in f and isinstance(f["width"], (int, float)):
        bits.append(f"{f['width']:g} wide")
    if f.get("where"):
        bits.append(f"({f['where']})")
    return " ".join(bits)


def public(res: dict) -> dict:
    return {k: v for k, v in res.items() if not k.startswith("_")}


def picture(res: dict, title: str) -> bytes:
    """The design coloured by its distance to the mesh (left) and the mesh by its distance to the design (right)."""
    from .. import render
    from ..analysis import render_map_png
    from ..recon.verify import deviation_map
    tol = res["tolerance_mm"]
    pngs = []
    for P, T, dev, lab in ((res["_P"], res["_T"], res["_rec_dev"], "design, by distance to the mesh"),
                           (res["_V"], res["_F"], res["_mesh_dev"], "mesh, by distance to the design")):
        m = deviation_map(P, T, dev, tol)
        m["tessellation_mm"] = res["sample_spacing_mm"]
        m["label"] = f"Deviation: {lab}"
        pngs.append(render_map_png(m, f"{title}: {lab}", "iso", size=(900, 640)))
    return render.contact_sheet(pngs, cols=2)
