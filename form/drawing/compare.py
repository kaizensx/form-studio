"""A model laid over the drawing it was made from: its views beside and on top of the drawing's, and the dimensions
typed from the drawing against the model's sizes. Nothing is graded: the result says where the lines agree and where
they do not, and the agent decides what is wrong.

    from form.drawing import compare
    res = compare.compare(page, model_views, measure, rows=[{"text": "Ø8"}], out_dir=d)

model_views are the model's projections by name (form/drawing/views.project: front, back, top, bottom, right, left,
iso), in model millimetres. For each view on the sheet (form/drawing/raster.views, or the boxes the agent gives):

1. Fit: every model direction (and quarter turns of it) is laid on the sheet's view at the scale and place where
   most of the model's lines land on the drawing's ink and most of the drawing's outline is covered (F-score, by
   cross-correlation of the rasterised model with the drawing's ink; coarse, then at full resolution). One scale is
   then shared by the orthographic views (a sheet has one scale) and each is placed again at it. An isometric keeps
   its own scale (it is often drawn smaller or foreshortened), and so does an orthographic view whose best scale is
   a different sheet scale altogether (a detail view at 2:1): those are placed at their own fit and marked so.
2. Measure, at that common scale: the share of the model's visible and hidden lines that land on ink within the
   tolerance, the share of the drawing's ink inside the model's outline that a model line explains, and the places
   where either is missing (boxes in page pixels, to look at with read_document).
3. Dimensions typed from the drawing are judged against the model's B-rep sizes (form/drawing/check.judge), with
   hole positions from either face.

Images: per view an overlay (drawing ink grey; model lines green on ink, red where the drawing has none; hidden lines
teal and orange; drawing ink no model line explains, inside the outline, purple) and the two side by side.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from . import raster

ORTHO = ("front", "back", "top", "bottom", "right", "left")
ISO_SCALES = [1, 2, 5, 10, 20, 50]
SAME_SCALE = 1.25        # views whose best scales differ by less than this ratio share one sheet scale: the
                         # difference is a size the model and the drawing disagree on, which the shared scale shows


# ── the model's lines ──────────────────────────────────────────────────────

def _edge_points(e: dict, step: float) -> np.ndarray:
    k = e["kind"]
    if k == "line":
        a, b = np.asarray(e["a"], float), np.asarray(e["b"], float)
        n = max(2, int(np.linalg.norm(b - a) / step) + 1)
        t = np.linspace(0, 1, n)[:, None]
        return a * (1 - t) + b * t
    if k in ("circle", "arc"):
        a0 = 0.0 if k == "circle" else float(e["a0"])
        span = 360.0 if k == "circle" else (float(e["a1"]) - a0) % 360 or 360.0
        n = max(6, int(math.radians(span) * float(e["r"]) / step) + 1)
        a = np.radians(a0 + np.linspace(0, span, n))
        return np.c_[e["c"][0] + e["r"] * np.cos(a), e["c"][1] + e["r"] * np.sin(a)]
    pts = np.asarray(e.get("pts") or [], float)
    if len(pts) < 2:
        return pts.reshape(-1, 2)
    out = [pts[:1]]
    for a, b in zip(pts, pts[1:]):
        n = max(2, int(np.linalg.norm(b - a) / step) + 1)
        t = np.linspace(0, 1, n)[1:, None]
        out.append(a * (1 - t) + b * t)
    return np.vstack(out)


def model_lines(view: dict, step: float | None = None) -> dict:
    """{"visible": N x 2, "hidden": N x 2, "box": [x0, y0, x1, y1]} sample points of a projected view (model mm)."""
    edges = view.get("edges") or []
    allp = [_edge_points(e, 1.0) for e in edges]
    allp = [p for p in allp if len(p)]
    if not allp:
        return {"visible": np.zeros((0, 2)), "hidden": np.zeros((0, 2)), "box": [0, 0, 0, 0]}
    P = np.vstack(allp)
    box = [float(P[:, 0].min()), float(P[:, 1].min()), float(P[:, 0].max()), float(P[:, 1].max())]
    size = max(box[2] - box[0], box[3] - box[1], 1e-6)
    step = step or max(size / 3000.0, 1e-3)
    vis = [_edge_points(e, step) for e in edges if e.get("layer") != "hidden"]
    hid = [_edge_points(e, step) for e in edges if e.get("layer") == "hidden"]
    return {"visible": np.vstack(vis) if vis else np.zeros((0, 2)),
            "hidden": np.vstack(hid) if hid else np.zeros((0, 2)), "box": box}


def _turn(P: np.ndarray, quarter: int) -> np.ndarray:
    """Points turned by quarter * 90 degrees counter-clockwise (in the view's own y-up frame)."""
    for _ in range(quarter % 4):
        P = np.c_[-P[:, 1], P[:, 0]]
    return P


def _px(P: np.ndarray, box, s: float) -> np.ndarray:
    """Model mm (y up) to image pixels (y down) at s px/mm, origin at the box's top left."""
    return np.c_[(P[:, 0] - box[0]) * s, (box[3] - P[:, 1]) * s]


def _bbox(P: np.ndarray) -> list:
    return [float(P[:, 0].min()), float(P[:, 1].min()), float(P[:, 0].max()), float(P[:, 1].max())]


# ── fitting ────────────────────────────────────────────────────────────────

def _corr(D: np.ndarray, M: np.ndarray) -> np.ndarray:
    """corr[dy, dx] = sum M[v, u] * D[v + dy, u + dx] for every placement of M inside D."""
    h, w = D.shape
    mh, mw = M.shape
    F = np.fft.rfft2(D.astype(np.float32))
    G = np.fft.rfft2(M.astype(np.float32), s=(h, w))
    c = np.fft.irfft2(F * np.conj(G), s=(h, w))
    return c[: h - mh + 1, : w - mw + 1]


def _raster_points(Q: np.ndarray, shape) -> np.ndarray:
    m = np.zeros(shape, bool)
    u = np.clip(np.round(Q[:, 0]).astype(int), 0, shape[1] - 1)
    v = np.clip(np.round(Q[:, 1]).astype(int), 0, shape[0] - 1)
    m[v, u] = True
    return m


def _score(D, Dt, P, box, s, tol):
    """Best placement of the model at s px/mm in the drawing crop D (Dt: D grown by tol). Returns
    (F, precision, recall, dx, dy) or None when the model does not fit in the crop."""
    w_mm, h_mm = box[2] - box[0], box[3] - box[1]
    mw, mh = int(math.ceil(w_mm * s)) + 1, int(math.ceil(h_mm * s)) + 1
    h, w = D.shape
    if mw > w or mh > h or mw < 4 or mh < 4:
        return None
    M = _raster_points(_px(P, box, s), (mh, mw))
    n = int(M.sum())
    if n < 8:
        return None
    prec = _corr(Dt, M) / n
    Mt = raster._dilate(M, tol)
    tot = max(1.0, float(D.sum()))
    rec = _corr(D, Mt) / tot
    f = 2 * prec * rec / np.maximum(prec + rec, 1e-9)
    j = int(np.argmax(f))
    dy, dx = divmod(j, f.shape[1])
    return float(f.flat[j]), float(prec.flat[j]), float(rec.flat[j]), dx, dy


def fit(D: np.ndarray, P: np.ndarray, box, s_range=None, tol_px: int = 2, fine: bool = True) -> dict | None:
    """The scale (px per model mm) and offset that lay the points P (model mm) best on the ink D: a coarse search
    on a reduced copy, then (fine=True) a fine one at full resolution around it."""
    h, w = D.shape
    w_mm, h_mm = max(box[2] - box[0], 1e-6), max(box[3] - box[1], 1e-6)
    f = max(1, int(math.ceil(max(h, w) / 360)))
    Ds = raster._maxpool(D, f)
    Dst = raster._dilate(Ds, 1)
    hi = min(Ds.shape[1] / w_mm, Ds.shape[0] / h_mm) * 0.999
    lo = hi * 0.25
    if s_range:
        lo, hi = s_range[0] / f, min(hi, s_range[1] / f)
    if hi <= lo or hi <= 0:
        return None
    best = None
    for s in np.geomspace(lo, hi, 28):
        r = _score(Ds, Dst, P, box, s, 1)
        if r and (best is None or r[0] > best[0]):
            best = (r[0], s)
    if best is None:
        return None
    if not fine:
        return {"f": round(best[0], 4), "px_per_mm": float(best[1] * f), "coarse": True}
    return refine(D, P, box, best[1] * f, tol_px)


def refine(D: np.ndarray, P: np.ndarray, box, s0: float, tol_px: int = 2) -> dict | None:
    """The best scale within 6 % of s0 and its placement, at full resolution."""
    Dt = raster._dilate(D, tol_px)
    best = None
    for s in s0 * np.linspace(0.94, 1.06, 13):
        r = _score(D, Dt, P, box, s, tol_px)
        if r and (best is None or r[0] > best[0]):
            best = r + (s,)
    if best is None:
        return None
    F, p, r, dx, dy, s = best
    return {"f": round(F, 4), "precision": round(p, 4), "recall": round(r, 4), "dx": int(dx), "dy": int(dy),
            "px_per_mm": float(s)}


def place(D: np.ndarray, P: np.ndarray, box, s: float, tol_px: int = 2) -> dict | None:
    r = _score(D, raster._dilate(D, tol_px), P, box, s, tol_px)
    if r is None:
        return None
    return {"f": round(r[0], 4), "precision": round(r[1], 4), "recall": round(r[2], 4), "dx": int(r[3]),
            "dy": int(r[4]), "px_per_mm": float(s)}


# ── the comparison ─────────────────────────────────────────────────────────

def _ratio(k: float) -> str:
    """A sheet-mm-per-model-mm factor as the nearest ISO 5455 scale, with how far off it is."""
    best = min([(1.0 / n, f"1:{n}") for n in ISO_SCALES] + [(float(n), f"{n}:1") for n in ISO_SCALES[1:]],
               key=lambda t: abs(math.log(k / t[0])))
    return best[1] if abs(k / best[0] - 1) < 0.03 else f"{best[1]} (off by {100 * (k / best[0] - 1):+.1f} %)"


SHEETS = {"A0": (1189, 841), "A1": (841, 594), "A2": (594, 420), "A3": (420, 297), "A4": (297, 210),
          "ANSI A": (279.4, 215.9), "ANSI B": (431.8, 279.4), "ANSI C": (558.8, 431.8), "ANSI D": (863.6, 558.8)}


def sheet_mm_per_px(pg, sheet: str | None) -> tuple[float | None, str]:
    if pg.mm_per_px:
        return pg.mm_per_px, "from the PDF page size"
    if not sheet:
        return None, "unknown: a picture has no size; give sheet=\"A3\" (or another) to turn pixels into a scale"
    dims = SHEETS.get(sheet.strip().upper().replace("ANSI", "ANSI ").replace("  ", " "))
    if not dims:
        return None, f"unknown sheet {sheet!r}"
    W, H = pg.size
    big, small = max(dims), min(dims)
    land = W >= H
    sw, sh = (big, small) if land else (small, big)
    k1, k2 = sw / W, sh / H
    note = f"from the sheet size {sheet} ({sw:g} x {sh:g} mm)"
    if abs(k1 / k2 - 1) > 0.03:
        note += f"; the picture's proportions differ from it by {100 * abs(k1 / k2 - 1):.0f} % (cropped?): widths used"
    return k1, note


def _misses(mask: np.ndarray, off, M: int, n: int = 5) -> list:
    """The largest clusters of a mask, as page-pixel boxes (offset off), largest first."""
    if not mask.any():
        return []
    c = max(1, round(M / 600))
    lab, k = raster.label(raster._dilate(raster._maxpool(mask, c), 2))
    out = []
    for i in range(1, k + 1):
        rr, cc = np.nonzero(lab == i)
        cnt = int((raster._maxpool(mask, c)[rr, cc]).sum())
        out.append((cnt, [int(off[0] + cc.min() * c), int(off[1] + rr.min() * c), int(off[0] + (cc.max() + 1) * c),
                          int(off[1] + (rr.max() + 1) * c)]))
    out.sort(key=lambda t: -t[0])
    return [{"box_px": b, "size_px": cnt} for cnt, b in out[:n] if cnt >= 3]


def _near(mask_t: np.ndarray, Q: np.ndarray) -> np.ndarray:
    """For each point (px), whether it lands on the grown mask."""
    if not len(Q):
        return np.zeros(0, bool)
    u = np.round(Q[:, 0]).astype(int)
    v = np.round(Q[:, 1]).astype(int)
    ok = (u >= 0) & (v >= 0) & (u < mask_t.shape[1]) & (v < mask_t.shape[0])
    out = np.zeros(len(Q), bool)
    out[ok] = mask_t[v[ok], u[ok]]
    return out


def compare(pg, model_views: dict, measure: dict | None = None, regions: dict | None = None, rows=None,
            general: str | None = None, projection: str | None = None, sheet: str | None = None,
            out_dir: Path | None = None, turns: bool = True) -> dict:
    """See the module text. regions: {model view name: [x0, y0, x1, y1]} (pixels or fractions) to compare those
    views only, as named; otherwise every view found on the sheet is matched with the model direction that fits it
    best. Returns the result (with image paths when out_dir is given)."""
    from PIL import Image, ImageDraw
    W, H = pg.size
    Mx = max(W, H)
    tol = max(2, round(0.0025 * Mx))
    g = raster.gray(pg.image)
    ink = raster.ink_of(g)
    lines = {n: model_lines(v) for n, v in model_views.items() if v}
    found = None
    targets = []
    if regions:
        for name, reg in regions.items():
            if name not in lines:
                raise ValueError(f"the model has no {name!r} view (it has {', '.join(sorted(lines))})")
            targets.append({"id": name, "region_px": list(raster.parse_region(reg, pg.size)), "given": name})
    else:
        found = raster.views(pg)
        if projection in ("first", "third"):
            found["names"] = raster.name_views(found["blocks"], projection)
        lay = {}
        for meth, nm in (found.get("names") or {}).items():
            if isinstance(nm, dict):
                for n, i in nm.items():
                    lay.setdefault(i, {})[meth] = n
        for b in found["blocks"]:
            if b["kind"] in ("view", "section", "isometric"):
                targets.append({"id": b["id"], "region_px": raster.padded(b["box"], pg.size, 0.006), "kind": b["kind"],
                                "layout": lay.get(b["id"], {})})
    if not targets:
        raise ValueError("no view was found on the sheet to compare with; give regions={view: box}")
    res_views = []
    for t in targets:
        x0, y0, x1, y1 = t["region_px"]
        D = ink[y0:y1, x0:x1]
        if t.get("given"):
            cands = [(t["given"], 0)]
        elif t.get("kind") == "isometric":
            cands = [("iso", 0)] if "iso" in lines else []
        else:
            cands = [(n, q) for n in ORTHO if n in lines for q in ((0, 1, 2, 3) if turns else (0,))]
        scored = []
        for name, q in cands:
            L = lines[name]
            P = _turn(L["visible"] if len(L["visible"]) else L["hidden"], q)
            if not len(P):
                continue
            r = fit(D, P, _bbox(P), tol_px=tol, fine=False)
            if r:
                scored.append((r["f"], name, q, r, P))
        scored.sort(key=lambda z: -z[0])
        fine = []
        for f0, name, q, r, P in scored[:2]:                  # the two best directions, placed exactly
            r2 = refine(D, P, _bbox(P), r["px_per_mm"], tol)
            if r2:
                fine.append((r2["f"], name, q, r2))
        fine.sort(key=lambda z: -z[0])
        t["fits"] = fine + [(f0, name, q, r) for f0, name, q, r, _ in scored[2:]]
        res_views.append(t)
    common = sheet_scale(res_views)
    mmpp, mm_note = sheet_mm_per_px(pg, sheet)
    out_views, images = [], []
    for t in res_views:
        x0, y0, x1, y1 = t["region_px"]
        D = ink[y0:y1, x0:x1]
        row = {"drawing_view": t["id"], "region_px": [x0, y0, x1, y1],
               "region_frac": [round(x0 / W, 4), round(y0 / H, 4), round(x1 / W, 4), round(y1 / H, 4)]}
        if t.get("layout"):
            row["layout_name"] = t["layout"]
        if not t["fits"]:
            row.update(matched=False, why="no model view fits inside this part of the sheet")
            out_views.append(row)
            continue
        _, name, q, free = t["fits"][0]
        L = lines[name]
        Pv, Ph = _turn(L["visible"], q), _turn(L["hidden"], q)
        Pall = np.vstack([p for p in (Pv, Ph) if len(p)])
        box = _bbox(Pv if len(Pv) else Ph)
        at = free
        shared = common is not None and _shares(t, common)
        if shared and abs(free["px_per_mm"] / common - 1) > 0.002:
            placed = place(D, Pv if len(Pv) else Ph, box, common, tol)
            if placed:
                at = placed
        s, dx, dy = at["px_per_mm"], at["dx"], at["dy"]
        Qv = _px(Pv, box, s) + [dx, dy] if len(Pv) else np.zeros((0, 2))
        Qh = _px(Ph, box, s) + [dx, dy] if len(Ph) else np.zeros((0, 2))
        Dt = raster._dilate(D, tol)
        on_v, on_h = _near(Dt, Qv), _near(Dt, Qh)
        allQ = np.vstack([q_ for q_ in (Qv, Qh) if len(q_)])
        Mt = raster._dilate(_raster_points(allQ, D.shape), tol)
        ob = [int(max(0, allQ[:, 0].min() - tol)), int(max(0, allQ[:, 1].min() - tol)),
              int(min(D.shape[1], allQ[:, 0].max() + tol + 1)), int(min(D.shape[0], allQ[:, 1].max() + tol + 1))]
        inside = np.zeros_like(D)
        inside[ob[1]:ob[3], ob[0]:ob[2]] = True
        ink_in = D & inside
        unexplained = ink_in & ~Mt
        row.update(matched=True, model_view=name, turned_deg=90 * q,
                   by="given" if t.get("given") else "best fit of every model direction",
                   fit={"f": at["f"], "px_per_model_mm": round(s, 4), "free_px_per_model_mm": round(free["px_per_mm"], 4),
                        "free_f": free["f"], "scale": "shared" if shared else "own"},
                   model_lines_on_drawing=round(float(on_v.mean()), 4) if len(on_v) else None,
                   hidden_lines_on_drawing=round(float(on_h.mean()), 4) if len(on_h) else None,
                   drawing_ink_explained=round(1 - float(unexplained.sum()) / max(1, int(ink_in.sum())), 4),
                   outline_px=[x0 + ob[0], y0 + ob[1], x0 + ob[2], y0 + ob[3]],
                   model_lines_missing_on_drawing=_misses(_raster_points(np.vstack([Qv[~on_v] if len(Qv) else np.zeros((0, 2)),
                                                                                    Qh[~on_h] if len(Qh) else np.zeros((0, 2))]),
                                                                         D.shape) if (len(Qv) and (~on_v).any()) or (len(Qh) and (~on_h).any())
                                                          else np.zeros_like(D), (x0, y0), Mx),
                   drawing_ink_not_in_model=_misses(unexplained, (x0, y0), Mx))
        if not shared and common is not None:
            row["fit"]["why_own_scale"] = ("an isometric view: drawn at its own scale" if _pictorial(t) else
                                           "its best scale is a different sheet scale from the other views' "
                                           f"({free['px_per_mm'] / common:.2f} x): a view at its own scale")
        if mmpp:
            row["fit"]["drawing_scale"] = _ratio(s * mmpp)
        others = [{"model_view": n2, "turned_deg": 90 * q2, "f": f2} for f2, n2, q2, _ in t["fits"][1:4]]
        if others:
            row["next_best"] = others
        out_views.append(row)
        if out_dir is not None:
            images += _pictures(pg, D, (x0, y0), Qv, Qh, on_v, on_h, unexplained, Mt, row, out_dir, tol, Image, ImageDraw)
    res = {"views": out_views, "tolerance_px": tol, "sheet_mm_per_px": mmpp, "sheet_note": mm_note,
           "evidence": "computed: the model's hidden-line views rasterised and laid on the drawing's ink by "
                       "cross-correlation; the shares are pixel counts within the tolerance. Nothing is graded: "
                       "dimension lines, text and centre lines inside a view count as ink the model does not explain"}
    if common:
        res["common_px_per_model_mm"] = round(common, 4)
        frees = [v["fit"]["free_px_per_model_mm"] for v in out_views
                 if v.get("matched") and v["fit"]["scale"] == "shared"]
        if len(frees) > 1:
            spread = (max(frees) - min(frees)) / common
            res["scale_spread"] = round(spread, 4)
            if spread > 0.03:
                res["scale_note"] = ("the views fit best at different scales (by " f"{100 * spread:.1f} %): a size "
                                     "differs between the model and the drawing in some direction, or a view is a "
                                     "detail at its own scale")
        own = [v["drawing_view"] for v in out_views if v.get("matched") and v["fit"]["scale"] == "own"]
        if own:
            res["own_scale_views"] = own
        if mmpp:
            res["drawing_scale"] = _ratio(common * mmpp)
    if getattr(pg, "downscaled", None):
        res["downscaled"] = pg.downscaled
    if found is not None:
        res["sheet_views"] = {"blocks": [{k: b[k] for k in ("id", "kind", "box", "box_frac")} for b in found["blocks"]],
                              "names": found.get("names")}
    if rows:
        res["dimensions"] = judge_rows(rows, measure or {}, general)
    if out_dir is not None:
        res["images"] = images
    return res


def _pictorial(t: dict) -> bool:
    """An isometric (or other pictorial) view: found as one on the sheet, or matched with the model's iso."""
    return t.get("kind") == "isometric" or (bool(t.get("fits")) and t["fits"][0][1] not in ORTHO)


def _shares(t: dict, common: float) -> bool:
    """Whether a view is placed at the sheet's shared scale: an orthographic view whose own best scale is near it."""
    if _pictorial(t) or not t.get("fits"):
        return False
    s = t["fits"][0][3]["px_per_mm"]
    return max(s, common) / min(s, common) < SAME_SCALE


def sheet_scale(res_views: list) -> float | None:
    """The scale the orthographic views share (px per model mm): the views that fit well are grouped by scale
    (within SAME_SCALE of each other), the largest group wins (ties: the better fits), and its median is the
    sheet's scale. Isometric views take no part: they are often drawn at their own scale."""
    good = [(t["fits"][0][3]["px_per_mm"], t["fits"][0][0]) for t in res_views
            if t.get("fits") and t["fits"][0][0] >= 0.45 and not _pictorial(t)]
    if not good:
        return None
    best = None
    for s, _ in good:
        group = [(s2, f2) for s2, f2 in good if max(s, s2) / min(s, s2) < SAME_SCALE]
        rank = (len(group), sum(f2 for _, f2 in group))
        if best is None or rank > best[0]:
            best = (rank, group)
    return float(np.median([s2 for s2, _ in best[1]]))


def judge_rows(rows: list, measure: dict, general: str | None) -> dict:
    """Dimensions the agent typed from the drawing against the model's B-rep sizes."""
    from . import check, tocad
    typed = check.rows_from_agent(rows)
    for r in typed:
        r["read"] = "typed"
    if not measure:
        return {"rows": [], "note": "the model's sizes are not available"}
    judged = check.judge(typed, tocad.candidates_with_locations(measure), general)
    keep = ("n", "text", "expected", "model", "status", "why", "deviation", "limits", "count", "kind")
    return {"rows": [{k: j.get(k) for k in keep if k in j} for j in judged],
            "counts": {k: sum(j["status"] == k for j in judged) for k in ("PASS", "FAIL", "UNSURE")},
            "general_tolerance": general or "ISO 2768-m (assumed: none given)",
            "evidence": "computed: each typed value against the nearest size of its kind on the model's B-rep "
                        "(form/drawing/check.judge); the agent decides which disagreement is the model's fault"}


def _pictures(pg, D, off, Qv, Qh, on_v, on_h, unexplained, Mt, row, out_dir, tol, Image, ImageDraw) -> list:
    out_dir.mkdir(parents=True, exist_ok=True)
    h, w = D.shape
    k = min(4.0, max(1.0, 900 / max(h, w)))
    base = np.full((h, w, 3), 255, np.uint8)
    base[D] = (170, 170, 170)
    base[unexplained] = (150, 40, 190)
    im = Image.fromarray(base).resize((round(w * k), round(h * k)), Image.NEAREST)
    d = ImageDraw.Draw(im)
    r = max(1, round(k * 0.8))
    for Q, on, c_on, c_off in ((Qh, on_h, (0, 150, 150), (235, 130, 0)), (Qv, on_v, (0, 160, 0), (220, 0, 0))):
        for (x, y), ok in zip(Q[:: max(1, len(Q) // 20000)], on[:: max(1, len(Q) // 20000)]):
            X, Y = x * k, y * k
            d.ellipse([X - r, Y - r, X + r, Y + r], fill=c_on if ok else c_off)
    f1 = out_dir / f"{row['drawing_view']}-{row['model_view']}-overlay.png"
    im.save(f1, "PNG")
    x0, y0 = off
    crop = pg.image.crop((x0, y0, x0 + w, y0 + h)).resize((round(w * k), round(h * k)), Image.LANCZOS)
    mod = Image.new("RGB", crop.size, "white")
    dm = ImageDraw.Draw(mod)
    for Q, c in ((Qh, (90, 90, 90)), (Qv, (0, 0, 0))):
        for i, (x, y) in enumerate(Q[:: max(1, len(Q) // 20000)]):
            if c != (0, 0, 0) and (i // 6) % 2:            # hidden lines dashed
                continue
            dm.point((x * k, y * k), fill=c)
    mod = mod.filter(_min_filter())                       # points to strokes
    pair = Image.new("RGB", (crop.size[0] * 2 + 12, crop.size[1]), (235, 235, 235))
    pair.paste(crop, (0, 0))
    pair.paste(mod, (crop.size[0] + 12, 0))
    f2 = out_dir / f"{row['drawing_view']}-{row['model_view']}-side-by-side.png"
    pair.save(f2, "PNG")
    return [{"view": row["drawing_view"], "kind": "overlay", "file": str(f1)},
            {"view": row["drawing_view"], "kind": "side_by_side", "file": str(f2)}]


def _min_filter():
    from PIL import ImageFilter
    return ImageFilter.MinFilter(3)


# ── a model from a Studio or a file ────────────────────────────────────────

MODEL_FILES = (".fcstd", ".step", ".stp", ".brep", ".brp")


def model_from(st, model: str, rev: int | None = None) -> tuple[dict, dict, dict]:
    """(views by name, measure, about) of a Form Studio design or a CAD file (FCStd, STEP, BREP), by the kernel."""
    names = list(ORTHO) + ["iso"]
    p = Path(str(model)).expanduser()
    if p.suffix.lower() in MODEL_FILES:
        if not p.is_file():
            raise ValueError(f"there is no file at {model}")
        about = {"kind": "file", "path": str(p)}
        path = p
        if p.suffix.lower() == ".fcstd":
            from . import fcstd
            path, info = fcstd.solid_file(p, st.root / ".cache" / "fcstd")
            about.update(info)
        raw = st._k("drawing_views_file", timeout=300, path=str(path), views=names)
        return raw["views"], raw["measure"], about
    pr = st.load(model)
    r = st.rev(pr, rev)
    gk = st.keys(pr, r["n"])["geometry"]
    raw = st._k("drawing_views", timeout=300, key=gk, recipe_id=st.rid(pr, r["n"]), values=r["values"], p=pr, rev=r["n"],
                views=names, sections=[], perturb=None)
    return raw["views"], raw["measure"], {"kind": "design", "project": pr["id"], "revision": r["n"]}


def run(st, source: str, model: str, page: int = 1, regions: dict | None = None, rows=None, general=None,
        projection=None, sheet=None, rev=None) -> dict:
    import hashlib
    import json
    pg = raster.load(source, page)
    views, measure, about = model_from(st, model, rev)
    key = hashlib.sha256(json.dumps([pg.key(), about, regions, rows, general, projection, sheet,
                                     measure.get("volume"), measure.get("bbox")], sort_keys=True,
                                    default=str).encode()).hexdigest()[:16]
    out_dir = st.root / ".references" / "compare" / key
    res = compare(pg, views, measure, regions, rows, general, projection, sheet, out_dir)
    res["model"] = about
    res["model_size_mm"] = [round(measure["bbox"][i + 3] - measure["bbox"][i], 3) for i in range(3)] if measure else None
    res["source"] = str(source)
    res["page"] = page
    return res
