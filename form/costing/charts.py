"""The cost comparison as deliverables: cost per part against quantity (a CSV and a PNG chart with the crossovers
marked) and the sensitivity table (which inputs move the result most), from compare()'s result.

Everything here is arithmetic on the totals compare() already computed: cost per part = fixed / q + per part. The
moulding band is the same curve with the mould priced at the low and high ends of the range moulding services
publish (models.mould_range), in place of the counted mould lines.
"""
from __future__ import annotations

import csv
import io
import math

#: line items that are the mould (replaced by the published range for the band)
MOULD_ITEMS = ("Mould base", "Cavities and cores", "Mould")

PALETTE = [(38, 96, 164), (214, 96, 36), (46, 140, 87), (150, 72, 160), (176, 136, 30), (40, 150, 160),
           (120, 120, 120), (190, 60, 90), (90, 110, 40)]


def mould_in_fixed(row: dict) -> float:
    """The counted mould lines of a moulding row (0 when none)."""
    return sum(ln["amount"] for ln in row.get("lines") or []
               if ln.get("basis") == "fixed" and ln.get("amount") is not None
               and any(str(ln["item"]).startswith(m) for m in MOULD_ITEMS))


def band(row: dict) -> dict | None:
    """{"low": fixed, "high": fixed} of a moulding row with the mould at the published range's ends, else None."""
    rng = row.get("mould_range") or {}
    t = row.get("totals") or {}
    if not t or rng.get("low") is None or rng.get("high") is None:
        return None
    base = t["fixed"] - mould_in_fixed(row)
    return {"low": base + rng["low"], "high": base + rng["high"], "class": rng.get("class")}


def grid(quantities: list, extra: list = ()) -> list:
    """Log-spaced quantities from 1 to ten times the largest asked (at least 10,000; at most 10^7), with the asked
    quantities and the crossovers added."""
    top = min(10 ** 7, max(10000, 10 * max(quantities)))
    n = 48
    qs = {max(1, round(10 ** (math.log10(top) * i / n))) for i in range(n + 1)}
    qs |= {int(q) for q in quantities}
    qs |= {max(1, math.ceil(x)) for x in extra if x and 1 <= x <= top}
    return sorted(qs)


def curve_rows(res: dict) -> tuple[list, list]:
    """(columns, rows): one row per quantity, cost per part of every process counted in full, and the moulding band."""
    rows_ = {k: r for k, r in res["processes"].items() if r.get("totals") and r["totals"]["complete"]}
    xs = [c["quantity"] for c in (res.get("crossovers") or [])]
    qs = grid(res["quantities"], xs)
    cols = ["quantity"] + list(rows_)
    bands = {k: band(r) for k, r in rows_.items() if r.get("process") == "injection" or k.startswith("injection")}
    bands = {k: b for k, b in bands.items() if b}
    for k in bands:
        cols += [f"{k}_mould_low", f"{k}_mould_high"]
    out = []
    for q in qs:
        row = {"quantity": q}
        for k, r in rows_.items():
            t = r["totals"]
            row[k] = round(t["fixed"] / q + t["per_part_variable"], 6)
        for k, b in bands.items():
            V = rows_[k]["totals"]["per_part_variable"]
            row[f"{k}_mould_low"] = round(b["low"] / q + V, 6)
            row[f"{k}_mould_high"] = round(b["high"] / q + V, 6)
        out.append(row)
    return cols, out


def curve_csv(res: dict) -> str:
    cols, rows = curve_rows(res)
    buf = io.StringIO()
    w = csv.writer(buf)
    cur = res["currency"]
    w.writerow([c if c == "quantity" else f"{c}_per_part_{cur}" for c in cols])
    for r in rows:
        w.writerow([r.get(c, "") for c in cols])
    xs = res.get("crossovers") or []
    if xs:
        w.writerow([])
        w.writerow(["crossover", "cheaper_above", "than", "quantity", "math"])
        for c in xs:
            w.writerow(["", c["cheaper_above"], c["than"], c["quantity"], c["math"]])
    return buf.getvalue()


def _label(res: dict, k: str) -> str:
    r = res["processes"].get(k) or {}
    return str(r.get("label") or k)


def _short(res: dict, k: str) -> str:
    """A process's name for a label on the chart: its label without the bracketed detail, but with a variant's name."""
    r = res["processes"].get(k) or {}
    lab = str(r.get("label") or k)
    if r.get("variant"):
        return lab
    return lab.split(" (")[0].split(",")[0]


def curve_png(res: dict, title: str = "", size=(1200, 760)) -> bytes:
    """Cost per part against quantity on log-log axes: one line per process counted in full, the moulding band
    (the published mould range) shaded, the crossovers marked and labelled, the asked quantities ticked."""
    from PIL import Image, ImageDraw
    from ..render import INK, MUTED, PAPER, SIGNAL, _font
    cols, rows = curve_rows(res)
    procs = [c for c in cols[1:] if not c.endswith(("_mould_low", "_mould_high"))]
    W, H = size
    im = Image.new("RGB", size, PAPER)
    d = ImageDraw.Draw(im)
    f, fs, ft = _font(14), _font(12), _font(18)
    plain = lambda t: str(t).replace("–", "-").replace("−", "-").replace("≈", "~")   # noqa: E731
    cur = res["currency"]
    l, r, t, b = 90, W - 290, 64, H - 70
    d.text((l, 18), plain(title or "Cost per part against quantity"), fill=INK, font=ft)
    d.text((l, 42), plain(f"{cur} per part, log scales. Each line: fixed / quantity + per part. A quote-style "
                          "estimate, not a quote."), fill=MUTED, font=fs)
    if not rows or not procs:
        d.text((l, t + 20), "No process could be costed in full.", fill=INK, font=f)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()
    vals = [row[c] for row in rows for c in cols[1:] if row.get(c) not in (None, "") and row[c] > 0]
    ylo, yhi = min(vals), max(vals)
    ylo = 10 ** math.floor(math.log10(ylo))
    yhi = 10 ** math.ceil(math.log10(yhi))
    if yhi <= ylo:
        yhi = ylo * 10
    qlo, qhi = rows[0]["quantity"], rows[-1]["quantity"]
    lx = lambda q: l + (r - l) * (math.log10(q) - math.log10(qlo)) / max(1e-9, math.log10(qhi) - math.log10(qlo))  # noqa: E731
    ly = lambda y: b - (b - t) * (math.log10(y) - math.log10(ylo)) / (math.log10(yhi) - math.log10(ylo))  # noqa: E731
    # grid: decades
    e = math.floor(math.log10(qlo))
    while 10 ** e <= qhi:
        q = 10 ** e
        if q >= qlo:
            x = lx(q)
            d.line([(x, t), (x, b)], fill=(222, 217, 207))
            d.text((x - 14, b + 8), f"{q:,}".replace(",", " "), fill=MUTED, font=fs)
        e += 1
    e = round(math.log10(ylo))
    while 10 ** e <= yhi * 1.0001:
        y = ly(10 ** e)
        d.line([(l, y), (r, y)], fill=(222, 217, 207))
        v = 10 ** e
        d.text((8, y - 8), (f"{v:,.0f}" if v >= 1 else f"{v:g}") + f" {cur}", fill=MUTED, font=fs)
        e += 1
    for q in res["quantities"]:                                   # the asked quantities
        x = lx(q)
        for yy in range(int(t), int(b), 8):
            d.line([(x, yy), (x, min(b, yy + 4))], fill=(170, 164, 152))
        d.text((x + 3, t - 16), f"{q:,}".replace(",", " "), fill=INK, font=fs)
    color = {k: PALETTE[i % len(PALETTE)] for i, k in enumerate(procs)}
    for k in procs:                                               # moulding band
        lo, hi = f"{k}_mould_low", f"{k}_mould_high"
        if lo in cols:
            c = color[k]
            soft = tuple(int(0.78 * p_ + 0.22 * c_) for p_, c_ in zip(PAPER, c))
            top = [(lx(row["quantity"]), ly(row[hi])) for row in rows]
            bot = [(lx(row["quantity"]), ly(row[lo])) for row in rows][::-1]
            d.polygon(top + bot, fill=soft)
    for k in procs:
        pts = [(lx(row["quantity"]), ly(row[k])) for row in rows if row.get(k)]
        d.line(pts, fill=color[k], width=3)
    # crossovers: every pairwise crossing between drawn processes, the switches of the cheapest bigger
    sw = {(s["than"], s["cheaper_above"]) for s in res.get("switches") or []}
    placed = []
    for c in res.get("crossovers") or []:
        a, bb = c["than"], c["cheaper_above"]
        if a not in procs or bb not in procs or not (qlo <= c["quantity"] <= qhi):
            continue
        q = c["quantity"]
        ta = res["processes"][a]["totals"]
        y = ta["fixed"] / q + ta["per_part_variable"]
        x, yy = lx(q), ly(y)
        big = (a, bb) in sw
        rad = 7 if big else 4
        d.ellipse([x - rad, yy - rad, x + rad, yy + rad], fill=SIGNAL if big else INK, outline=PAPER)
        txt = plain(f"{q:,.0f}".replace(",", " ") + f" parts: {_short(res, bb)} below {_short(res, a)}")
        tw = d.textlength(txt, font=fs)
        ty = yy - 26
        while any(abs(ty - p_) < 17 and abs(x - px) < tw + 20 for px, p_ in placed):
            ty -= 17
        placed.append((x, ty))
        tx = max(l + 4, min(x + 8, r - tw - 4))
        d.rectangle([tx - 3, ty - 1, tx + tw + 3, ty + 15], fill=PAPER)
        d.text((tx, ty), txt, fill=SIGNAL if big else INK, font=fs)
    d.line([(l, t), (l, b), (r, b)], fill=INK, width=1)
    d.text(((l + r) / 2 - 40, b + 30), "quantity (parts)", fill=INK, font=f)
    # legend
    lx0, ly0 = r + 24, t
    for k in procs:
        d.line([(lx0, ly0 + 9), (lx0 + 28, ly0 + 9)], fill=color[k], width=3)
        words, line = plain(_label(res, k)).split(), ""
        for wd in words:                                     # wrap the label to the legend's width
            if line and d.textlength(line + " " + wd, font=fs) > W - lx0 - 44:
                d.text((lx0 + 36, ly0), line, fill=INK, font=fs)
                ly0 += 17
                line = wd
            else:
                line = (line + " " + wd).strip()
        d.text((lx0 + 36, ly0), line, fill=INK, font=fs)
        ly0 += 22
        tot = res["processes"][k]["totals"]
        d.text((lx0 + 36, ly0), plain(f"{tot['fixed']:,.0f} {cur} once + {tot['per_part_variable']:,.2f} {cur}/part"),
               fill=MUTED, font=fs)
        ly0 += 22
        if f"{k}_mould_low" in cols:
            rng = res["processes"][k].get("mould_range") or {}
            d.text((lx0 + 36, ly0), plain(f"band: mould {rng.get('low', 0):,.0f}-{rng.get('high', 0):,.0f} {cur}"), fill=MUTED, font=fs)
            ly0 += 18
            d.text((lx0 + 36, ly0), plain(f"(published, {rng.get('class', '')} tool)"), fill=MUTED, font=fs)
            ly0 += 22
        ly0 += 6
    d.ellipse([lx0 + 8, ly0 + 4, lx0 + 20, ly0 + 16], fill=SIGNAL)
    d.text((lx0 + 36, ly0 + 2), "cheapest process changes", fill=INK, font=fs)
    ly0 += 22
    d.ellipse([lx0 + 10, ly0 + 6, lx0 + 18, ly0 + 14], fill=INK)
    d.text((lx0 + 36, ly0 + 2), "other crossover", fill=INK, font=fs)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def sensitivity_csv(sens: dict, currency: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    qs = sens.get("quantities") or []
    w.writerow(["rank", "process", "input", "id", "evidence", "base", "low", "high", "unit", "range"]
               + [f"per_part_{currency}_q{q}_{side}" for q in qs for side in ("base", "low", "high")]
               + ["max_change_pct", "crossovers_low", "crossovers_high"])
    for i, r in enumerate(sens.get("rows") or [], 1):
        cells = []
        for j, _q in enumerate(qs):
            cells += [r["base_per_part"][j], r["low_per_part"][j], r["high_per_part"][j]]
        w.writerow([i, r["process"], r["input"], r["id"], r["evidence"], r["base"], r["low"], r["high"], r.get("unit", ""),
                    r["range"]] + cells + [r["max_change_pct"], r.get("switches_low", ""), r.get("switches_high", "")])
    return buf.getvalue()
