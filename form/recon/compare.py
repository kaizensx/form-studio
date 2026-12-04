"""Competing reconstructions of one mesh, side by side (wave R): the routes the pipeline can actually run on it, each
run for real, each measured against the mesh, each with its deviation map coloured on the same scale.

    compare(st, src, tolerance=0.02, routes=None, budget_s=120) -> {"candidates": [...], "best", "sheet", ...}

The routes (ROUTES) are the reconstruction's own layers, stopped where each would stop if asked for it alone:

    exact       Layer 0: one planar face per triangle, sewn into a solid. As close as the mesh, nothing editable.
    surfaces    Layer 1: planes, cylinders, cones, spheres, tori and B-spline patches where they fit, frozen facets
                elsewhere. Real CAD faces, no dimensions.
    features    Layer 2: the full route (the program, the floor, the feature search), as `reconstruct` runs it.
    loose       Layer 2 at LOOSE_K times the tolerance: what giving up some accuracy buys in editability.

Every number is the pipeline's own report or is computed here from its files: the two-sided Hausdorff distance, the
volume against the mesh, the share of the surface on analytic faces, freeform and frozen, the share driven by
Params, the seconds it took. Each deviation map is coloured again against the tolerance asked for (half, within,
over), so a looser route shows what it gave up. A route that fails or runs out of time says so; nothing is filled in.

Ranking (best): within the tolerance asked for first, then the share driven by Params, then the share on analytic
faces (real CAD faces before the mesh's own facets), then the smaller distance.
"""
from __future__ import annotations

import base64
import hashlib
import json
import shutil
import time
from pathlib import Path

VERSION = 2
LOOSE_K = 2.0
ROUTES = [
    {"id": "exact", "label": "Exact solid", "what": "The mesh's triangles as faces: as close as the mesh, nothing to edit",
     "layer": 0, "tol_k": 1.0},
    {"id": "surfaces", "label": "Fitted surfaces", "what": "Planes, cylinders, cones, spheres, tori and patches; no dimensions",
     "layer": 1, "tol_k": 1.0},
    {"id": "features", "label": "Features", "what": "Sketches, extrusions, holes, fillets and patterns with Params",
     "layer": 2, "tol_k": 1.0},
    {"id": "loose", "label": f"Features at {LOOSE_K:g}× the tolerance", "what": "What a looser fit buys in editability",
     "layer": 2, "tol_k": LOOSE_K},
]


class CompareError(ValueError):
    pass


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def key(src: Path, tolerance: float, routes: list, budget_s: float) -> str:
    raw = json.dumps([VERSION, _sha(src), round(float(tolerance), 6), routes, round(float(budget_s), 1)], sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _decode(b64: str, dtype, cols: int):
    import numpy as np
    return np.frombuffer(base64.b64decode(b64), dtype=dtype).reshape(-1, cols)


def recolour(dmap: dict, tol: float) -> dict:
    """The deviation map coloured against `tol` (the tolerance asked for), whatever tolerance its route used."""
    import numpy as np

    from . import verify
    P = _decode(dmap["positions"], np.float32, 3).astype(np.float64)
    T = _decode(dmap["indices"], np.uint32, 3)
    dev = np.frombuffer(base64.b64decode(dmap["values"]), dtype=np.float32).astype(np.float64)
    return verify.deviation_map(P, T, dev, tol)


def _png(dmap: dict, out: Path, title: str = "") -> None:
    from .. import render
    mesh = [{"feature": "deviation", "positions": dmap["positions"], "indices": dmap["indices"], "colors": dmap["colors"]}]
    out.write_bytes(render.render_png({"mesh": mesh}, [], view="iso", size=(640, 480), overlay=False, caption=title))


def _rank(c: dict) -> tuple:
    if not c.get("ok"):
        return (3, 0.0, float("inf"))
    h = c.get("hausdorff_mm")
    return (0 if c.get("within_tolerance") else 1, -(c.get("driven_by_params_pct") or 0.0),
            -(c.get("parametric_area_pct") or 0.0), float("inf") if h is None else float(h))


def _candidate(route: dict, rep: dict | None, folder: Path, tol: float, seconds: float, err: str = "") -> dict:
    from .project import summary
    c = {"id": route["id"], "label": route["label"], "what": route["what"], "layer_requested": route["layer"],
         "tolerance_mm": round(tol * route["tol_k"], 6), "seconds": round(seconds, 1), "ok": False, "evidence": "computed"}
    if err:
        c["error"] = err
        return c
    res = (rep or {}).get("result")
    if not res:
        c["error"] = (rep or {}).get("error") or "The route made no solid."
        return c
    s = summary(rep)
    c.update(ok=True, layer=s.get("layer"), hausdorff_mm=s.get("hausdorff_mm"), volume_delta_pct=s.get("volume_delta_pct"),
             parametric_area_pct=s.get("parametric_area_pct"), freeform_area_pct=s.get("freeform_area_pct"),
             frozen_area_pct=s.get("frozen_area_pct"), driven_by_params_pct=s.get("driven_by_params_pct") or 0.0,
             editable_pct=s.get("editable_pct"), method=s.get("method"), recipe_verified=bool(s.get("recipe_verified")),
             dimension_params=s.get("dimension_params"),
             within_tolerance=bool(s.get("hausdorff_mm") is not None and float(s["hausdorff_mm"]) <= tol + 1e-12),
             step=str(folder / res["step"]) if res.get("step") else None)
    if s.get("layer") is not None and int(s["layer"]) < route["layer"]:
        why = []
        for lv in range(int(s["layer"]) + 1, route["layer"] + 1):          # what the report says of each layer above
            L = (rep.get("layers") or {}).get(str(lv)) or {}
            w = L.get("error") or L.get("skipped") or L.get("note")
            if w:
                why.append(str(w))
        c["note"] = f"Stopped at Layer {s['layer']}: " + (" ".join(why) if why else
                                                          "the layer asked for did not verify within the tolerance.")
    dm = res.get("deviation_map")
    if dm and (folder / dm).is_file():
        d = recolour(json.loads((folder / dm).read_text(encoding="utf-8")), tol)
        (folder / "deviation_common.json").write_text(json.dumps(d), encoding="utf-8")
        c["deviation"] = {**d["stats"], "against_mm": tol, "map": str(folder / "deviation_common.json")}
        png = folder / "deviation.png"
        _png(d, png)
        c["image"] = str(png)
    return c


def sheet(cands: list, tol: float, out: Path, title: str) -> None:
    """The candidates side by side: each map with its numbers under it, the best marked."""
    from PIL import Image, ImageDraw

    from .. import render
    from ..instructions import _font
    W, H, pad, foot = 640, 480, 16, 150
    img = Image.new("RGB", (len(cands) * (W + pad) + pad, H + foot + 70), render.PAPER)
    d = ImageDraw.Draw(img)
    d.text((pad, 18), title, fill=(30, 30, 30), font=_font(20))
    for i, c in enumerate(cands):
        x = pad + i * (W + pad)
        if c.get("image"):
            img.paste(Image.open(c["image"]).convert("RGB").resize((W, H)), (x, 60))
        else:
            d.rectangle((x, 60, x + W, 60 + H), outline=(200, 200, 200))
            d.text((x + 20, 60 + H // 2), c.get("error") or "no map", fill=(160, 60, 40), font=_font(14))
        y = 60 + H + 10
        d.text((x, y), ("Best · " if c.get("best") else "") + c["label"], fill=(20, 20, 20), font=_font(18))
        lines = []
        if c.get("ok"):
            lines.append(f"{c['hausdorff_mm']:.4g} mm from the mesh (" + ("within" if c["within_tolerance"] else "over")
                         + f" {tol:g} mm) · Layer {c['layer']}")
            lines.append(f"{c['driven_by_params_pct']:.0f}% driven by Params · {c['parametric_area_pct'] or 0:.0f}% analytic · "
                         f"{c['frozen_area_pct'] or 0:.0f}% frozen")
            if c.get("deviation"):
                lines.append(f"{c['deviation']['over_tolerance_pct']:.2f}% of the surface over {tol:g} mm · "
                             f"volume {c['volume_delta_pct'] or 0:+.3f}% · {c['seconds']:.0f} s")
        else:
            lines.append(c.get("error") or "failed")
        for k, t in enumerate(lines):
            d.text((x, y + 30 + 22 * k), t, fill=(70, 70, 70), font=_font(14))
    img.save(out)


def compare(st, src, tolerance: float = 0.02, routes: list | None = None, budget_s: float = 120.0, out_dir=None,
            on_progress=None, force: bool = False) -> dict:
    """Run each route on the mesh at src and compare. Cached in out_dir (default: the data folder's .recon/compare)
    by the mesh's bytes, the tolerance, the routes and the budget."""
    src = Path(src)
    if not src.is_file():
        raise CompareError(f"There is no mesh at {src}.")
    known = {r["id"]: r for r in ROUTES}
    ids = list(routes or known)
    bad = [r for r in ids if r not in known]
    if bad:
        raise CompareError(f"Unknown route {', '.join(bad)}; the routes are {', '.join(known)}.")
    tol = float(tolerance)
    k = key(src, tol, ids, budget_s)
    root = Path(out_dir) if out_dir else Path(st.root) / ".recon" / "compare"
    out = root / k
    done = out / "compare.json"
    if done.is_file() and not force:
        return json.loads(done.read_text(encoding="utf-8"))
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    cands = []
    t_all = time.perf_counter()
    for i, rid in enumerate(ids):
        r = known[rid]
        folder = out / rid
        folder.mkdir()
        if on_progress:
            on_progress({"text": f"{r['label']} ({i + 1} of {len(ids)})", "fraction": i / len(ids)})
        t0 = time.perf_counter()
        try:
            rep = st._k("reconstruct", timeout=float(budget_s) * 1.5 + 120, path=str(src.resolve()), out_dir=str(folder),
                        name="part", tolerance=tol * r["tol_k"], layer=r["layer"], budget_s=float(budget_s))
            cands.append(_candidate(r, rep, folder, tol, time.perf_counter() - t0))
        except Exception as e:                          # noqa: BLE001 - a failed route is a row that says so
            cands.append(_candidate(r, None, folder, tol, time.perf_counter() - t0, f"{type(e).__name__}: {e}"[:300]))
    order = sorted(range(len(cands)), key=lambda j: _rank(cands[j]))
    best = cands[order[0]] if cands and cands[order[0]].get("ok") else None
    if best:
        best["best"] = True
    for c in cands:                                     # which file is which: a candidate is not a design
        if c.get("ok"):
            c["make"] = (f"reconstruct(project_or_file={str(src)!r}, layer={c['layer_requested']}, "
                         f"tolerance={c['tolerance_mm']:g}): makes the design from this candidate; it is then the "
                         "head and its files are written to the design's outputs folder")
        if c.get("step"):
            c["step_role"] = "comparison candidate in a cache folder: not a design and not a deliverable"
    res = {"version": VERSION, "mesh": src.name, "tolerance_mm": tol, "budget_s": float(budget_s), "key": k,
           "candidates": cands, "best": best["id"] if best else None, "ranking": [cands[j]["id"] for j in order],
           "rule": "within the tolerance first, then the share driven by Params, then the share on analytic faces, then "
                   "the smaller distance",
           "seconds": round(time.perf_counter() - t_all, 1), "evidence": "computed", "folder": str(out),
           "files_note": "The STEP files here are candidates kept in a cache for comparison, not deliverables. Make "
                         "the one chosen with its 'make' call: the design's head is then that candidate and its "
                         "STEP, STL and 3MF are in the design's outputs folder. Quote the chosen candidate's "
                         "numbers, never another's."}
    try:
        sheet(cands, tol, out / "sheet.png", f"{src.name}: {len(cands)} reconstructions against the mesh, {tol:g} mm asked. "
              f"Clay: under {tol / 2:g} mm; amber: {tol / 2:g} to {tol:g} mm; red: over {tol:g} mm")
        res["sheet"] = str(out / "sheet.png")
    except Exception as e:                              # noqa: BLE001 - the numbers stand without the picture
        res["sheet_error"] = f"{type(e).__name__}: {e}"[:200]
    done.write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res
