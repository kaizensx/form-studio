"""A tolerance stack from rows the person gives: each dimension's nominal, its tolerance and the way it adds to the
gap. No design is needed: "a spacer 12.00 ±0.05, a bearing 7.00 +0/−0.12 and a plate 3.00 ±0.10 in a pocket
22.30 ±0.08 deep" is four rows, and the gap is the pocket minus the three.

    stack_rows([{"name": "Pocket", "nominal": 22.3, "tol": 0.08, "sign": 1},
                {"name": "Bearing", "nominal": 7.0, "tol": [-0.12, 0], "sign": -1}, ...], spec=[0.05, 0.45])

A row: name, nominal (mm), tol (±t, or [lower, upper] deviations from the nominal, or plus= and minus=), sign (+1:
the dimension opens the gap, −1: it closes it), and dist (normal: ±3 sigma = the tolerance, the default; uniform).
The arithmetic is form/stack/analysis.py's: worst case, RSS, Monte Carlo (seeded), Cpk and the share out of
specification, each contributor's share; then what would keep the gap inside the specification every time (centre
it, and when the worst case is wider than the specification, how much tolerance has to go, contributor by
contributor). The result is also written as files: a report (Markdown), the rows and results (CSV), the histogram
(PNG) and the input (JSON) to run it again.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from . import analysis as AN

ROW_KEYS = ("name", "nominal", "tol", "plus", "minus", "sign", "dist", "note")


class RowsError(ValueError):
    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint


def clean_rows(rows) -> list[dict]:
    """The rows as contributors, refused (with the row and the reason) when one cannot be read."""
    if not isinstance(rows, list) or not rows:
        raise RowsError("rows is a list of dimensions.",
                        'rows=[{"name": "Pocket", "nominal": 22.3, "tol": 0.08, "sign": 1}, {"name": "Spacer", '
                        '"nominal": 12, "tol": 0.05, "sign": -1}]')
    out = []
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            raise RowsError(f"rows[{i}] is not an object.")
        bad = sorted(set(r) - set(ROW_KEYS))
        if bad:
            raise RowsError(f"rows[{i}]: unknown key(s) {', '.join(bad)}.", "A row takes " + ", ".join(ROW_KEYS) + ".")
        name = str(r.get("name") or f"D{i + 1}")[:60]
        try:
            nom = float(r["nominal"])
        except (KeyError, TypeError, ValueError):
            raise RowsError(f"rows[{i}] ({name}): nominal is a number in mm.") from None
        sign = r.get("sign", 1)
        if isinstance(sign, str):
            sign = {"+": 1, "-": -1, "−": -1, "opens": 1, "closes": -1}.get(sign.strip().lower(), sign)
        try:
            sign = float(sign)
        except (TypeError, ValueError):
            raise RowsError(f"rows[{i}] ({name}): sign is +1 (opens the gap) or −1 (closes it).") from None
        if sign not in (1.0, -1.0):
            raise RowsError(f"rows[{i}] ({name}): sign is +1 (opens the gap) or −1 (closes it).")
        tol = r.get("tol")
        if tol is None and ("plus" in r or "minus" in r):
            lo, hi = -abs(float(r.get("minus") or 0)), abs(float(r.get("plus") or 0))
        elif isinstance(tol, (int, float)):
            lo, hi = -abs(float(tol)), abs(float(tol))
        elif isinstance(tol, (list, tuple)) and len(tol) == 2:
            lo, hi = sorted((float(tol[0]), float(tol[1])))
        elif isinstance(tol, str):
            lo, hi = _parse_tol(tol, i, name)
        else:
            raise RowsError(f"rows[{i}] ({name}): give tol (±t, or [lower, upper] deviations) or plus= and minus=.")
        dist = str(r.get("dist") or "normal")
        if dist not in AN.DISTS:
            raise RowsError(f"rows[{i}] ({name}): dist is normal or uniform.")
        out.append({"id": f"r{i + 1}", "label": name, "nominal": nom, "sign": sign, "sensitivity": sign,
                    "lower": lo, "upper": hi, "dist": dist, "note": str(r.get("note") or "")[:120]})
    return out


def _parse_tol(s: str, i: int, name: str) -> tuple:
    t = s.replace("−", "-").replace(" ", "")
    m = re.fullmatch(r"(?:\+/-|±)(\d*\.?\d+)", t)
    if m:
        v = float(m.group(1))
        return -v, v
    m = re.fullmatch(r"\+?(-?\d*\.?\d+)/(-?\d*\.?\d+)", t)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return min(a, b), max(a, b)
    raise RowsError(f"rows[{i}] ({name}): tol {s!r} is not ±t or +upper/lower.")


def _spec(spec) -> tuple:
    if spec is None:
        return 0.0, None, True
    if not isinstance(spec, (list, tuple)) or len(spec) != 2:
        raise RowsError("spec is [LSL, USL] of the gap; either may be null.")
    lsl = None if spec[0] is None else float(spec[0])
    usl = None if spec[1] is None else float(spec[1])
    if lsl is not None and usl is not None and usl <= lsl:
        raise RowsError("spec: the upper limit must be above the lower.")
    return lsl, usl, False


def stack_rows(rows, spec=None, samples: int = AN.DEFAULT_SAMPLES, seed: int = AN.DEFAULT_SEED, name: str = "") -> dict:
    """The stack of the rows (see the module docstring). Pure arithmetic; files are written by write()."""
    cs = clean_rows(rows)
    lsl, usl, spec_assumed = _spec(spec)
    nominal = sum(c["sign"] * c["nominal"] for c in cs)
    wc = AN.worst_case(nominal, cs)
    rs = AN.rss(nominal, cs)
    mc = AN.monte_carlo(nominal, cs, samples, seed, lsl, usl)
    cap = AN.capability(rs["mean"], rs["sigma"], lsl, usl)
    shares = AN.contributions(cs)
    by = {c["id"]: c for c in cs}
    out = {"name": name or "stack", "evidence": "computed (the dimensions and tolerances given)",
           "gap": {"nominal": nominal, "formula": " ".join(f"{'+' if c['sign'] > 0 else '−'} {c['label']}" for c in cs).lstrip("+ ")},
           "contributors": [{k: c[k] for k in ("id", "label", "nominal", "sign", "lower", "upper", "dist", "note")}
                            | {"sigma": AN.sigma_of(c)} for c in cs],
           "spec": {"lsl": lsl, "usl": usl, **({"assumed": "no spec given: the gap must not go below 0"} if spec_assumed else {})},
           "worst_case": wc, "rss": rs, "monte_carlo": mc, "capability": cap,
           "contributions": [{**s, "label": by[s["id"]]["label"]} for s in shares]}
    out["can_go_negative"] = {"worst_case": wc["min"] < 0, "rss": rs["min"] < 0,
                              "monte_carlo_share": float(mc.get("below_lsl", 0.0)) if lsl == 0 else
                              float(_share_below(nominal, cs, samples, seed))}
    out["fix"] = _fix(nominal, cs, wc, rs, lsl, usl)
    return out


def _share_below(nominal, cs, samples, seed) -> float:
    return AN.monte_carlo(nominal, cs, samples, seed, 0.0, None).get("below_lsl", 0.0)


def _fix(nominal, cs, wc, rs, lsl, usl) -> dict:
    """What keeps the gap inside the specification every time (worst case), and what statistically."""
    if lsl is None or usl is None:
        lim = lsl if lsl is not None else usl
        if lim is None:
            return {"text": "No specification limit, nothing to fix."}
        low = lsl is not None
        need = (lim - wc["min"]) if low else (lim - wc["max"])
        if (low and need <= 0) or (not low and need >= 0):
            return {"worst_case_ok": True, "text": "The worst case already stays inside the limit."}
        return {"worst_case_ok": False, "shift": need, "options": [_shift_option(c, need) for c in cs],
                "text": f"Move the gap's mean by {need:+.3f} mm (any one nominal below)."}
    width, wcw = usl - lsl, wc["max"] - wc["min"]
    centre = (lsl + usl) / 2
    shift = centre - wc["mean"]
    res = {"spec_width": width, "worst_case_width": wcw, "centre_shift": shift,
           "worst_case_ok": wc["min"] >= lsl - 1e-12 and wc["max"] <= usl + 1e-12}
    if wcw <= width + 1e-12:
        margin = (width - wcw) / 2
        res.update(feasible_by_centring=True, margin_each_side=margin,
                   options=[_shift_option(c, shift) for c in cs],
                   text=(f"The worst-case range ({wcw:.3f} mm) fits the specification ({width:.3f} mm): centring the gap "
                         f"(a {shift:+.3f} mm change of one nominal) keeps it between {lsl:g} and {usl:g} every time, "
                         f"with {margin:.3f} mm to spare each side."))
    else:
        excess = wcw - width
        opts = []
        for c in cs:
            t = (c["upper"] - c["lower"]) / 2
            if abs(c["sign"]) * t > excess / 2:
                t_new = t - excess / (2 * abs(c["sign"]))
                opts.append({"id": c["id"], "label": c["label"], "tol_now": t, "tol_needed": t_new,
                             "text": f"{c['label']}: ±{t:.3f} → ±{t_new:.3f} mm (alone)"})
        k = width / wcw
        scaled = {"id": "all", "label": "every tolerance", "factor": k,
                  "text": f"every tolerance × {k:.2f}: " + ", ".join(
                      f"{c['label']} ±{(c['upper'] - c['lower']) / 2 * k:.3f}" for c in cs)}
        res.update(feasible_by_centring=False, tolerance_to_remove=excess, options=opts + [scaled],
                   centring=[_shift_option(c, shift) for c in cs],
                   text=(f"The worst-case range ({wcw:.3f} mm) is wider than the specification ({width:.3f} mm): "
                         f"{excess:.3f} mm of total tolerance has to go, then the gap is centred (a {shift:+.3f} mm "
                         "change of one nominal, listed under centring). "
                         + ("Tightening one contributor alone: " + "; ".join(o["text"] for o in opts) + ". " if opts else
                            "No single contributor can carry it. ") + "Or tighten them all alike: " + scaled["text"] + "."))
    rsw = 6 * rs["sigma"]
    res["statistical"] = {"rss_width": rsw, "fits": rsw <= width,
                          "text": f"Statistically (RSS, ±3 sigma) the gap spans {rsw:.3f} mm "
                                  + ("and fits once centred." if rsw <= width else "and does not fit even centred.")}
    return res


def _shift_option(c: dict, shift: float) -> dict:
    d = shift / c["sign"]
    return {"id": c["id"], "label": c["label"], "nominal_now": c["nominal"], "nominal_new": c["nominal"] + d,
            "delta": d, "text": f"{c['label']} {c['nominal']:g} → {c['nominal'] + d:.3f} mm"}


# ---- files ---------------------------------------------------------------------------------------------------

def key(rows, spec, samples, seed) -> str:
    return hashlib.sha256(json.dumps([rows, spec, samples, seed], sort_keys=True, default=str).encode()).hexdigest()[:10]


def write(res: dict, rows, spec, samples, seed, directory: Path) -> dict:
    """The stack as files in `directory`: report.md, stack.csv, histogram.png and input.json (the call, to run it
    again: form stack rows input.json, or tolerance_stack(rows=..., spec=...))."""
    directory.mkdir(parents=True, exist_ok=True)
    paths = {"report": directory / "report.md", "csv": directory / "stack.csv", "input": directory / "input.json"}
    paths["input"].write_text(json.dumps({"rows": rows, "spec": spec, "samples": samples, "seed": seed}, indent=1),
                              encoding="utf-8")
    import csv
    with paths["csv"].open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["contributor", "nominal_mm", "sign", "lower_mm", "upper_mm", "dist", "sigma_mm", "variance_share",
                    "worst_case_share"])
        shares = {s["id"]: s for s in res["contributions"]}
        for c in res["contributors"]:
            s = shares[c["id"]]
            w.writerow([c["label"], c["nominal"], int(c["sign"]), c["lower"], c["upper"], c["dist"], f"{c['sigma']:.5f}",
                        f"{s['variance_share']:.4f}", f"{s['worst_case_share']:.4f}"])
        w.writerow([])
        w.writerow(["method", "mean_mm", "min_mm", "max_mm", "sigma_mm", "out_of_spec"])
        wc, rs, mc = res["worst_case"], res["rss"], res["monte_carlo"]
        w.writerow(["worst case", f"{wc['mean']:.5f}", f"{wc['min']:.5f}", f"{wc['max']:.5f}", "", ""])
        w.writerow(["RSS (±3 sigma)", f"{rs['mean']:.5f}", f"{rs['min']:.5f}", f"{rs['max']:.5f}", f"{rs['sigma']:.5f}",
                    f"{res['capability'].get('out_of_spec', '')}"])
        w.writerow([f"Monte Carlo ({mc['samples']} samples, seed {mc['seed']})", f"{mc['mean']:.5f}", f"{mc['q00135']:.5f}",
                    f"{mc['q99865']:.5f}", f"{mc['sigma']:.5f}", f"{mc.get('out_of_spec', '')}"])
    png = directory / "histogram.png"
    if _histogram(res, png):
        paths["histogram"] = png
    paths["report"].write_text(report(res), encoding="utf-8")
    return {k: str(v) for k, v in paths.items()}


def report(res: dict) -> str:
    wc, rs, mc, cap, sp = res["worst_case"], res["rss"], res["monte_carlo"], res["capability"], res["spec"]
    f = res["fix"]
    L = [f"# Tolerance stack: {res['name']}", "", f"Gap = {res['gap']['formula']} (nominal {res['gap']['nominal']:.3f} mm). "
         f"Specification: {sp['lsl']} to {sp['usl']} mm" + (f" ({sp['assumed']})" if sp.get("assumed") else "") + ".", "",
         "| Contributor | Nominal | Sign | Lower | Upper | Distribution | Variance share | Worst-case share |",
         "|---|---|---|---|---|---|---|---|"]
    shares = {s["id"]: s for s in res["contributions"]}
    for c in res["contributors"]:
        s = shares[c["id"]]
        L.append(f"| {c['label']} | {c['nominal']:.3f} | {'+' if c['sign'] > 0 else '−'} | {c['lower']:+.3f} | "
                 f"{c['upper']:+.3f} | {c['dist']} | {100 * s['variance_share']:.1f} % | {100 * s['worst_case_share']:.1f} % |")
    L += ["", "| Method | Mean | Min | Max | Assumes |", "|---|---|---|---|---|",
          f"| Worst case | {wc['mean']:.4f} | {wc['min']:.4f} | {wc['max']:.4f} | {wc['assumes']} |",
          f"| RSS (±3 sigma, sigma {rs['sigma']:.4f}) | {rs['mean']:.4f} | {rs['min']:.4f} | {rs['max']:.4f} | {rs['assumes']} |",
          f"| Monte Carlo ({mc['samples']:,} samples, seed {mc['seed']}) | {mc['mean']:.4f} | {mc['q00135']:.4f} | "
          f"{mc['q99865']:.4f} | {mc['assumes']} |", ""]
    if cap.get("cpk") is not None:
        L.append(f"Cpk {cap['cpk']:.2f}" + (f", Cp {cap['cp']:.2f}" if cap.get("cp") is not None else "")
                 + f"; out of specification {100 * cap['out_of_spec']:.3f} % (RSS normal), "
                 f"{100 * mc.get('out_of_spec', 0):.3f} % ± {100 * mc.get('out_of_spec_se', 0):.3f} % (Monte Carlo).")
    neg = res["can_go_negative"]
    L += ["", f"Can the gap go negative? Worst case: {'yes' if neg['worst_case'] else 'no'} (min {wc['min']:.4f} mm); "
          f"Monte Carlo share below 0: {100 * neg['monte_carlo_share']:.4f} %.", "", "## Keeping the gap in specification", "",
          f.get("text", "")]
    for o in f.get("options") or []:
        L.append(f"- {o['text']}")
    if f.get("centring"):
        L += ["", "Centring (any one of):"] + [f"- {o['text']}" for o in f["centring"]]
    if f.get("statistical"):
        L += ["", f["statistical"]["text"]]
    return "\n".join(L) + "\n"


def _histogram(res: dict, path: Path) -> bool:
    h = res["monte_carlo"].get("histogram")
    if not h:
        return False
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return False
    W, H, pad = 720, 360, 40
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    e, n = h["edges"], h["counts"]
    lo, hi, top = e[0], e[-1], max(n) or 1
    sp = res["spec"]
    xs = [v for v in (sp.get("lsl"), sp.get("usl"), res["worst_case"]["min"], res["worst_case"]["max"]) if v is not None]
    lo, hi = min([lo] + xs), max([hi] + xs)
    span = (hi - lo) or 1.0

    def X(v):
        return pad + (v - lo) / span * (W - 2 * pad)
    for k, c in enumerate(n):
        x0, x1 = X(e[k]), X(e[k + 1])
        y = H - pad - c / top * (H - 2 * pad)
        d.rectangle([x0, y, max(x0 + 1, x1 - 1), H - pad], fill=(90, 130, 190))
    for v, col, lab in ((sp.get("lsl"), (200, 40, 40), "LSL"), (sp.get("usl"), (200, 40, 40), "USL"),
                        (res["worst_case"]["min"], (40, 140, 60), "WC"), (res["worst_case"]["max"], (40, 140, 60), "WC")):
        if v is None:
            continue
        d.line([X(v), pad / 2, X(v), H - pad], fill=col, width=2)
        d.text((X(v) + 3, pad / 2), f"{lab} {v:.3f}", fill=col)
    d.line([pad, H - pad, W - pad, H - pad], fill="black")
    d.text((pad, H - pad + 8), f"{lo:.3f} mm", fill="black")
    d.text((W - pad - 60, H - pad + 8), f"{hi:.3f} mm", fill="black")
    d.text((pad, 6), f"{res['name']}: gap, Monte Carlo {res['monte_carlo']['samples']:,} samples", fill="black")
    img.save(path)
    return True


def run(st, rows, spec=None, samples: int = AN.DEFAULT_SAMPLES, seed: int = AN.DEFAULT_SEED, name: str = "",
        project: str = "") -> dict:
    """The stack of the rows, written beside the design when a project is given, else under <data>/stacks/."""
    res = stack_rows(rows, spec, samples, seed, name)
    k = key(rows, spec, samples, seed)
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "stack").lower()).strip("-")[:40] or "stack"
    if project:
        p = st.load(project)
        base = st.dir(p["id"]) / "artifacts" / "stack" / f"{slug}-{k}"
        res["project"] = p["id"]
    else:
        base = Path(st.root) / "stacks" / f"{slug}-{k}"
    res["files"] = write(res, rows, spec, samples, seed, base)
    if not math.isfinite(res["rss"]["sigma"]):
        raise RowsError("The stack has no finite result.")
    return res


__all__ = ["RowsError", "clean_rows", "report", "run", "stack_rows", "write"]
