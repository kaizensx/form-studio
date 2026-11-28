"""A flatbed scan of a flat part measured the way a measuring microscope would: sub-pixel edges, fitted lines, arcs
and circles, and the distances between them, each with its pixel uncertainty.

The image goes through form/phototrace.py (the background by its border, Otsu's threshold, the level line traced to
sub-pixel positions by marching squares, lines by total least squares, circles by Kasa then Gauss-Newton), kept at up
to 12,000 pixels a side so a 1200 dpi scan is measured at its own resolution.

Scale, in this order:
    calibrated   a reference on the glass: {"kind": "card"} (ISO/IEC 7810 ID-1), {"kind": "coin", ...}, or
                 {"kind": "scale", "points": [[x, y], [x, y]], "length_mm": L} (two marks of a ruler or a gauge, in
                 pixels). Its own tolerance enters the scale's uncertainty.
    dpi          the file's own dots per inch (25.4 / dpi mm a pixel): UNCALIBRATED. A scanner's stated resolution is
                 not a measured one; its scale error is ASSUMED to be 0.5 % (k = 1) until a reference is measured.
A flatbed has no perspective (the optics move with the carriage), so a card is used only for its length.

Uncertainty (k = 2) of a length D: 2 sqrt((sqrt(2) u_edge)^2 + (D u_s)^2), u_edge = 0.5 px (ASSUMED: the blur and
the threshold), u_s the scale's relative uncertainty; a centre-to-centre distance of two circles has the centres'
uncertainty (u_edge / sqrt(points / 2) each, from the fit) instead of the edge term. Not included, and said so:
the part's thickness (its top edge is out of the glass plane), the scanner's carriage non-uniformity along its
travel, and dust on the glass.

Every dimension is MEASURED from the scan image; a parameter built from one is still "assumed" (form's provenance
rule) until the person measures it with an instrument.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

DPI_REL_U = 0.005                    # assumed scale error of an uncalibrated scanner's stated dpi (k = 1)
MAX_SIDE = 12000
EVIDENCE = "MEASURED from the flatbed scan"


def _dpi(path) -> float | None:
    from PIL import Image
    try:
        with Image.open(path) as im:
            d = im.info.get("dpi")
    except OSError:
        return None
    if not d:
        return None
    x = float(d[0] if isinstance(d, (tuple, list)) else d)
    return x if x > 30 else None


def measure(path, reference: dict | None = None, dpi: float | None = None, part_at=None,
            tolerance_mm: float | None = None) -> dict:
    """The part on the scan as dimensioned lines, arcs and circles, and every hole-to-hole distance."""
    from .. import phototrace as PT
    ref = dict(reference or {})
    mode = "calibrated"
    if not ref:
        d = float(dpi) if dpi else _dpi(path)
        if not d:
            raise PT.PhotoError("This image carries no dpi and no reference was given, so nothing in it has a size.",
                                'Give dpi= (the scanner setting), or a reference on the glass: {"kind": "card"} or '
                                '{"kind": "scale", "points": [[x, y], [x, y]], "length_mm": L}.')
        ref = {"kind": "scale", "px_per_mm": d / 25.4, "relative_uncertainty": DPI_REL_U}
        mode = "dpi"
    r = PT.trace(path, reference=ref, part_at=part_at, tolerance_mm=tolerance_mm, max_side=MAX_SIDE)
    mm_px = r["mm_per_px"]
    s_rel = r["scale"]["relative_uncertainty"]
    circles = []
    for li, loop in enumerate(r.get("primitives") or []):
        for q in loop:
            if q.get("k") == "circle":
                circles.append({"loop": li, "c": q["c"], "r": q["r"]})
    # centre uncertainty of a fitted circle: an edge error of u_edge on ~(perimeter / pixel) points
    pairs = []
    for i in range(len(circles)):
        for j in range(i + 1, len(circles)):
            a, b = circles[i], circles[j]
            D = math.dist(a["c"], b["c"])
            n_a = max(2 * math.pi * a["r"] / mm_px, 8)
            n_b = max(2 * math.pi * b["r"] / mm_px, 8)
            u_c = PT.U_EDGE_PX * mm_px * math.sqrt(2 / n_a + 2 / n_b)
            U = 2 * math.hypot(u_c, D * s_rel)
            pairs.append({"between": [f"circle {i + 1}", f"circle {j + 1}"], "kind": "centre distance",
                          "value_mm": round(D, 4), "uncertainty_mm_k2": round(U, 4), "evidence": EVIDENCE})
    dims = [{**d, "evidence": EVIDENCE} for d in r["dimensions"]]
    out = {"image": Path(str(path)).name, "scale_mode": mode,
           "calibrated": mode == "calibrated",
           "status": "CALIBRATED against the reference on the glass" if mode == "calibrated" else
                     "UNCALIBRATED: the file's dpi; scale error ASSUMED 0.5 % until a reference is measured",
           "mm_per_px": mm_px, "scale": r["scale"], "size_mm": r["size_mm"], "dimensions": dims,
           "circles": [{"id": f"circle {k + 1}", "center_mm": [round(x, 4) for x in c["c"]],
                        "diameter_mm": round(2 * c["r"], 4)} for k, c in enumerate(circles)],
           "distances": pairs, "profile": r["profile"], "sketch": r["sketch"], "outline_mm": r["outline_mm"],
           "uncertainty": {**r["uncertainty"], "not_included": [
               "the part's thickness: its top edge is above the glass and out of focus",
               "the carriage's non-uniformity along its travel", "dust and scratches on the glass"]},
           "evidence": EVIDENCE}
    out["headline"] = (f"{r['size_mm'][0]:.2f} x {r['size_mm'][1]:.2f} mm, {len(circles)} circle(s), "
                       f"{mm_px * 1000:.1f} µm a pixel, " + ("calibrated" if mode == "calibrated" else "UNCALIBRATED (dpi)")
                       + f"; overall size ±{dims[-2]['uncertainty_mm']:.3f} mm (k = 2)")
    return out
