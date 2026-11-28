"""Service preflight: would a cutting and bending service accept this part as it is? Checked against the service's
published materials, thicknesses and limits (form/sheet/services/<id>.toml, every value with its page and the date
it was read). Nothing is uploaded and nothing is ordered: the result says what to fix before a person sends it.

    preflight(flat, "sendcutsend", material="al_5052_h32", t=3.175)   # flat: an unfold result or a cut-file check
"""
from __future__ import annotations

import datetime as _dt

from . import tables

IN = 25.4


def _row(rid, title, status, value=None, limit=None, source=None, quote=None, note=None, unit="") -> dict:
    r = {"id": rid, "title": title, "status": status, "value": value, "limit": limit, "unit": unit}
    if source:
        r["source"] = source
    if quote:
        r["quote"] = quote
    if note:
        r["note"] = note
    return r


def find_material(svc: dict, name: str | None) -> dict | None:
    if not name:
        return None
    key = str(name).strip().lower().replace("_", " ").replace("-", " ")
    for m in svc["materials"].values():
        if key in (m["id"].replace("_", " "), m["label"].lower()) or key in [a.lower().replace("-", " ") for a in m.get("aliases", [])]:
            return m
    return None


MARK = {"pass": "✅", "fail": "❌", "warn": "❓", "not_checked": "❓", "info": "ℹ"}


def chart_row(svc: dict, kind: str, mid: str, t: float) -> dict | None:
    """The row of a per-thickness chart ("cut_size" or "bend") for a material at thickness t (mm), or None."""
    tol = svc["limits"]["thickness_match_mm"]
    best = None
    for r in svc.get(kind) or []:
        if r["material"] == mid and abs(r["t_in"] * IN - t) <= tol:
            best = r
    return best


def table_rows(svc: dict, m: dict | None, t: float | None, flat: dict) -> list:
    """The per-material, per-thickness rule rows: cut size, bend radius, minimum flange, bend length, strict hole
    size and hole to edge. Only rows the charts give for this material and thickness; each names its page."""
    if not m or not t:
        return []
    src = svc["sources"]
    rules = svc.get("rules") or {}
    out = []
    size = flat.get("size_mm")
    bends = flat.get("bends") or []
    cs = chart_row(svc, "cut_size", m["id"], t)
    if cs and size and not bends:
        w, h = sorted(float(x) for x in size)
        mn = sorted(x * IN for x in cs["min_in"])
        inst = sorted(x * IN for x in cs["max_instant_in"])
        cus = sorted(x * IN for x in cs["max_custom_in"])
        big = w > cus[0] + 1e-6 or h > cus[1] + 1e-6
        small = w < mn[0] - 1e-6 or h < mn[1] - 1e-6
        custom = not big and (w > inst[0] + 1e-6 or h > inst[1] + 1e-6)
        st = "fail" if big or small else ("warn" if custom else "pass")
        out.append(_row("svc.cut_size", "Part size for cutting at this thickness", st, value=[round(w, 3), round(h, 3)],
                        limit={"min": [round(x, 2) for x in mn], "max_instant": [round(x, 2) for x in inst],
                               "max_custom": [round(x, 2) for x in cus]}, unit="mm",
                        source=tables.source_text(cs["source"], src),
                        quote=f"{m['label']} {cs['t_in']:.3f}″: max {cs['max_instant_in'][0]:g}″ × {cs['max_instant_in'][1]:g}″ "
                              f"(instant), {cs['max_custom_in'][0]:g}″ × {cs['max_custom_in'][1]:g}″ (custom), min "
                              f"{cs['min_in'][0]:g}″ × {cs['min_in'][1]:g}″ ({cs['process']})",
                        note="Larger than an instant quote: the service quotes it by hand." if custom else None))
    if bends:
        br = chart_row(svc, "bend", m["id"], t)
        bsrc = tables.source_text("scs-processing", src) if "scs-processing" in src else None
        if br is None:
            out.append(_row("svc.bend_chart", "Bending chart row", "not_checked", value=round(t, 4), unit="mm",
                            note="This thickness is not a row of the bending chart."))
        elif not br.get("bendable"):
            out.append(_row("svc.bend_chart", "Bending offered at this thickness (chart)", "fail", value=round(t, 4),
                            unit="mm", source=bsrc, quote=f"{m['label']} {br['t_in']:.3f}″: N/A"))
        else:
            R = br["radius_in"] * IN
            rs = [float(b["r"]) for b in bends if b.get("r") is not None]
            if rs:
                worst = max(rs, key=lambda r: abs(r - R))
                dba = abs(worst - R) * 3.141592653589793 / 2          # change of the 90° arc length per bend, mm
                ok = abs(worst - R) <= 0.1
                out.append(_row("svc.radius", "Inside bend radius against the service's", "pass" if ok else "warn",
                                value=round(worst, 4), limit=round(R, 4), unit="mm", source=bsrc,
                                quote=f"Effective Bend Radius @ 90°: {br['radius_in']:.3f}″",
                                note=None if ok else f"The service bends at r = {R:.3f} mm (no custom radii): at 90° the "
                                f"bend's arc length changes by about {dba:.2f} mm, so its flat differs from this one. "
                                "Redo the flat pattern with this radius (within 0.1 mm is Form Studio's tolerance)."))
            if br.get("k") is not None:
                out.append(_row("svc.k_factor", "The service's K-factor at this thickness", "info", value=br["k"],
                                source=tables.source_text("scs-bend-calc", src) if "scs-bend-calc" in src else None,
                                quote=f"K Factor {br['k']:g}, Bend Deduction @ 90° {br['bend_deduction_in']:g}″",
                                note="Use it as the shop's K-factor (flat_pattern option k) for a flat that matches theirs."))
            fl = flat.get("flanges")
            need = br["min_flange_flat_in"] * IN
            if fl:
                worst = min(fl, key=lambda x: x["value"])
                out.append(_row("svc.min_flange", "Shortest flange (flat, before the bend)",
                                "pass" if worst["value"] >= need - 1e-6 else "fail", value=round(worst["value"], 4),
                                limit=round(need, 4), unit="mm", source=bsrc,
                                quote=f"Min Flange Length (Before Bend/Flat Pattern) {br['min_flange_flat_in']:.3f}″; "
                                      f"after bend {br['min_flange_formed_in']:.3f}″",
                                note=f"bend {worst.get('bend')}, {worst.get('what')} side"))
            else:
                out.append(_row("svc.min_flange", "Shortest flange", "not_checked", limit=round(need, 4), unit="mm",
                                source=bsrc, note="No flange lengths: a DXF alone does not say where the flanges are."))
            lens = [float(b["length"]) for b in bends if b.get("length") is not None]
            if lens:
                L = br["max_bend_length_in"] * IN
                out.append(_row("svc.bend_length", "Longest bend line", "pass" if max(lens) <= L + 1e-6 else "fail",
                                value=round(max(lens), 3), limit=round(L, 2), unit="mm", source=bsrc,
                                quote=f"Max Bend Length {br['max_bend_length_in']:g}″"))
            if size:
                w, h = sorted(float(x) for x in size)
                mn = sorted(x * IN for x in br["min_flat_in"])
                mx = sorted(x * IN for x in br["max_flat_in"])
                ok = w >= mn[0] - 1e-6 and h >= mn[1] - 1e-6 and w <= mx[0] + 1e-6 and h <= mx[1] + 1e-6
                out.append(_row("svc.bend_chart_size", "Flat size for bending at this thickness", "pass" if ok else "fail",
                                value=[round(w, 3), round(h, 3)], limit={"min": [round(x, 3) for x in mn],
                                                                         "max": [round(x, 3) for x in mx]},
                                unit="mm", source=bsrc, quote=f"Min Flat Part Size {br['min_flat_in'][0]:g}″ × "
                                f"{br['min_flat_in'][1]:g}″, Max Flat Part Size {br['max_flat_in'][0]:g}″ × {br['max_flat_in'][1]:g}″"))
    holes = flat.get("holes") or []
    if holes and m["id"] in (rules.get("hole_min_strict_materials") or []):
        hmin = min(holes)
        strict, loose = rules["hole_min_strict"] * t, svc["limits"]["laser_min_hole"] * t
        st = "pass" if hmin >= strict - 1e-9 else ("fail" if hmin < loose - 1e-9 else "warn")
        out.append(_row("svc.hole_material", "Smallest hole (material page)", st, value=round(hmin, 4),
                        limit=round(strict, 4), unit="mm", source=tables.source_text(rules["hole_min_strict_source"], src),
                        quote=rules["hole_min_strict_quote"],
                        note="The cutting guidelines allow 50 % of t and this material's page asks for 1 × t: the "
                             "service's pages disagree for this hole." if st == "warn" else None))
    edges = flat.get("hole_edge") or []
    if edges and m["id"] in (rules.get("hole_edge_materials") or []):
        e = min(edges)
        need = rules["hole_edge"] * t
        out.append(_row("svc.hole_edge", "Hole to edge", "pass" if e >= need - 1e-9 else "fail", value=round(e, 4),
                        limit=round(need, 4), unit="mm", source=tables.source_text(rules["hole_edge_source"], src),
                        quote=rules["hole_edge_quote"]))
    return out


def preflight(flat: dict, service: str = "sendcutsend", material: str | None = None, t: float | None = None,
              cut_rows: list | None = None, today: _dt.date | None = None, table: dict | None = None) -> dict:
    """Rows (pass, fail, warn, not_checked) for one part against one service's table.

    flat: {"t", "bends": [{"angle", ...}], "size_mm": [w, h], "holes": [d, ...]} (an unfold result works);
    cut_rows: rows of the laser cut-file check (form/sheet/cutcheck.py) to carry over."""
    svc = table or tables.service(service)
    src = svc["sources"]
    lim = svc["limits"]
    rows = []
    t = float(t if t is not None else flat.get("t") or 0.0) or None
    m = find_material(svc, material)
    if not material:
        rows.append(_row("svc.material", "Material offered", "not_checked", note="No material given (one of: " +
                         ", ".join(x["id"] for x in svc["materials"].values()) + ")."))
    elif m is None:
        rows.append(_row("svc.material", "Material offered", "fail", value=material,
                         note="Not in the table Form Studio holds for this service (" +
                         ", ".join(x["label"] for x in svc["materials"].values()) + "); the service may offer more."))
    else:
        rows.append(_row("svc.material", "Material offered", "pass", value=m["label"], source=tables.source_text(m["source"], src)))
    near = None
    if m and t:
        ths = [x * IN for x in m["thicknesses_in"]]
        near = min(ths, key=lambda x: abs(x - t))
        ok = abs(near - t) <= lim["thickness_match_mm"]
        rows.append(_row("svc.thickness", "Thickness offered", "pass" if ok else "fail", value=round(t, 4),
                         limit=round(near, 4), unit="mm", source=tables.source_text(m["source"], src),
                         note=None if ok else f"Nearest listed: {near:.3f} mm ({near / IN:.3f} in). Listed: " +
                         ", ".join(f"{x:.3f}" for x in m["thicknesses_in"]) + " in."))
    elif not t:
        rows.append(_row("svc.thickness", "Thickness offered", "not_checked", note="No thickness."))
    bends = flat.get("bends") or []
    size = flat.get("size_mm")
    if bends:
        if m and t:
            okb = t <= m["bend_max_in"] * IN + lim["thickness_match_mm"]
            rows.append(_row("svc.bend_thickness", "Bending offered at this thickness", "pass" if okb else "fail",
                             value=round(t, 4), limit=round(m["bend_max_in"] * IN, 4), unit="mm",
                             source=tables.source_text(m["source"], src)))
        amax = max(float(b["angle"]) for b in bends)
        rows.append(_row("svc.bend_angle", "Bend angle", "pass" if amax <= lim["bend_max_angle"] + 1e-9 else "fail",
                         value=round(amax, 3), limit=lim["bend_max_angle"], unit="°",
                         source=tables.source_text(lim["bend_angle_source"], src), quote=lim["bend_angle_quote"]))
        if size:
            w, h = sorted(size)
            mn = sorted(x * IN for x in lim["bend_min_flat_in"])
            mx = sorted(x * IN for x in lim["bend_max_flat_in"])
            st = "pass" if (w >= mn[0] - 1e-6 and h >= mn[1] - 1e-6 and w <= mx[0] + 1e-6 and h <= mx[1] + 1e-6) else "fail"
            rows.append(_row("svc.bend_flat_size", "Flat size for a bent part", st, value=[round(w, 3), round(h, 3)],
                             limit={"min": [round(x, 3) for x in mn], "max": [round(x, 3) for x in mx]}, unit="mm",
                             source=tables.source_text(lim["bend_flat_source"], src), quote=lim["bend_flat_quote"]))
        rows.append(_row("svc.bend_radius", "Bend radius and K-factor", "info", source=tables.source_text(lim["radius_source"], src),
                         quote=lim["radius_note"], note="The service bends with its own radius and K-factor per thickness: "
                         "its flat pattern can differ from this one by the difference in bend allowance."))
    elif size and not (m and t and chart_row(svc, "cut_size", m["id"], t)):
        rows.append(_row("svc.flat_size", "Flat part size", "not_checked", value=[round(x, 3) for x in sorted(size)],
                         note=lim["max_flat_note"] if not m or not t else "This thickness is not a row of the size chart."))
    extra = table_rows(svc, m, t, flat)
    have = {r["id"] for r in extra}
    drop = ({"svc.bend_flat_size"} if "svc.bend_chart_size" in have else set()) | ({"svc.bend_radius"} if "svc.radius" in have else set())
    rows = [r for r in rows if r["id"] not in drop] + extra
    if t and flat.get("holes"):
        hmin = min(flat["holes"])
        need = lim["laser_min_hole"] * t
        rows.append(_row("svc.hole", "Smallest hole (laser)", "pass" if hmin >= need - 1e-9 else "fail", value=round(hmin, 4),
                         limit=round(need, 4), unit="mm", source=tables.source_text(lim["laser_min_hole_source"], src),
                         quote=lim["laser_min_hole_quote"]))
    for r in cut_rows or []:
        if r["id"].startswith("cut."):
            rows.append({k: r.get(k) for k in ("id", "title", "status", "value", "unit", "quote", "reason", "note")
                         if r.get(k) is not None} | {"source": (r.get("source_ref") or {}).get("title", r.get("source"))})
    for r in rows:
        r["mark"] = MARK.get(r["status"], "")
    age = tables.age_days(svc["service"]["read"], today)
    stale = age is not None and age > tables.STALE_DAYS
    sts = [r["status"] for r in rows]
    verdict = "fail" if "fail" in sts else ("not proven" if "not_checked" in sts else ("warn" if "warn" in sts else "pass"))
    head = f"{svc['service']['label']} preflight: {verdict}"
    if stale:
        head += f" (table read {age} days ago: check the service's pages again)"
    return {"service": svc["service"]["id"], "label": svc["service"]["label"], "verdict": verdict, "rows": rows,
            "headline": head, "table_read": svc["service"]["read"], "table_age_days": age, "stale": stale,
            "note": svc["service"].get("note", ""), "sent": False, "ordered": False,
            "nothing_sent": "Nothing was uploaded and nothing was ordered: this is a check against the service's "
                            "published limits, for a person to act on.",
            "sources": [tables.source_text(k, src) for k in src],
            "digest": svc.get("digest") or tables.service_digest(service), "table": svc.get("table_kind", "shipped")}
