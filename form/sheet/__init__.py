"""Sheet metal and cut parts: design bent parts, unfold them with a sourced bend table and prove the unfold by
folding it back, write the flat pattern as a DXF, check any DXF a shop will cut, find a bend order a press brake
can form, export flat parts for laser, waterjet or router, and preflight against a service's published limits.

    form/sheet/build.py      Sheet: base flange, edge flanges, hems, jogs, reliefs, louvres (a design's code)
    form/sheet/tables.py     K-factor (generic table, DIN 6935 or the shop's value) and default radius, with sources
    form/sheet/unfold.py     the B-rep unfold and its fold-back verification (kernel worker)
    form/sheet/fold.py       folding a flat pattern back from its own numbers
    form/sheet/dxf.py        DXF out (CUT, BEND_UP, BEND_DOWN, ETCH, NOTES) and in (layers by intent)
    form/sheet/cutcheck.py   the cut-file check (laser, waterjet, router), rules in form/sheet/rules
    form/sheet/brake.py      bend order with a V-die and gooseneck punch model
    form/sheet/preflight.py  a service's materials, thicknesses and limits (form/sheet/services)
    form/sheet/analysis.py   the measures of the sheet-metal manufacturability rules
    form/sheet/ops.py        kernel ops: sheet_unfold, sheet_profile

Studio level (this module):

    flat_pattern(st, p, options)          the flat pattern of a design, its DXF and a picture
    profile(st, p, kerf=0.2)              the cut profile of a flat design (kerf compensated on request)
    cut_check(path, "cut_laser", {"t": 2})
    bend_order(st, p)                     a feasible sequence, or the collisions that rule it out
    service_preflight(st, p, "sendcutsend", material="al_5052_h32")
    dfm_check(st, p, options)             the sheet_metal process of manufacturability (form/dfm)

Results are stored under artifacts/sheet/, keyed by the geometry, the bend table's hash and the options, so a new
revision or an edited table makes them stale. Nothing here uploads or orders anything.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from . import geom2d, tables

VERSION = 2
OPTION_KEYS = ("k", "method", "material", "forming", "label", "label_at")


def _err(msg, hint="", status=400):
    from ..studio import StudioError
    return StudioError(msg, hint, status=status)


def H(*a) -> str:
    from ..studio import H as _h
    return _h(*a)


def _dir(st, p) -> Path:
    return st.dir(p["id"]) / "artifacts" / "sheet"


def _write(path: Path, data) -> None:
    from .. import fsutil
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    fsutil.replace(tmp, path)


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def clean_options(options: dict | None) -> dict:
    o = {k: v for k, v in (options or {}).items() if v not in (None, "", [])}
    bad = sorted(set(o) - set(OPTION_KEYS) - {"punch", "die_v", "kerf", "service", "t", "process", "units"})
    if bad:
        raise _err(f"Unknown sheet option(s): {', '.join(bad)}.",
                   "k (a K-factor), method (table | din6935), material, forming (air | bottoming | coining), label.")
    if "k" in o:
        o["k"] = float(o["k"])
        if not 0 <= o["k"] <= 1:
            raise _err("A K-factor is between 0 and 1.")
    if o.get("method") and o["method"] not in ("table", "din6935", "value"):
        raise _err("method is table, din6935 or value.")
    if o.get("forming") and o["forming"] not in ("air", "bottoming", "coining"):
        raise _err("forming is air, bottoming or coining.")
    if o.get("material") and tables.material(o["material"]) is None:
        raise _err(f"Unknown material “{o['material']}”.", "Materials: " + ", ".join(tables.bend_table()["materials"]) + ".")
    return o


def _kspec(o: dict) -> dict:
    return {k: o[k] for k in ("k", "method", "material", "forming") if k in o}


# ---- the flat pattern --------------------------------------------------------------------------------------------

def unfolded(st, p: dict, options: dict | None = None, rev: int | None = None, force: bool = False) -> dict:
    """The unfold of a revision (head by default), from the kernel, cached under artifacts/sheet/."""
    o = clean_options(options)
    r = st.rev(p, rev)
    rid, values = st.rid(p, r["n"]), r["values"]
    gk = st.keys(p, r["n"])["geometry"]
    key = H("sheet-unfold", VERSION, gk, tables.digest(), _kspec(o), o.get("label"), o.get("label_at"))
    path = _dir(st, p) / f"unfold-{key}.json"
    if not force:
        got = _read(path)
        if got is not None:
            got["cached"] = True
            return got
    res = st._k("sheet_unfold", timeout=600, key=gk, recipe_id=rid, values=values, k=_kspec(o),
                label=o.get("label"), label_at=o.get("label_at"), p=p)
    res.update({"project": p["id"], "rev": r["n"], "key": key, "geometry_key": gk, "options": o,
                "k_spec": _kspec(o), "computed_at": time.time()})
    _write(path, res)
    return res


def summary(res: dict) -> dict:
    """The unfold without its bulky parts, for MCP and the CLI."""
    out = {k: res.get(k) for k in ("project", "rev", "ok", "reasons", "t", "size_mm", "area_mm2", "outline_mm",
                                   "volume_mm3", "volume_expected_mm3", "volume_rel_err", "dxf", "step", "step_volume_mm3",
                                   "step_withheld", "png", "key",
                                   "cached", "seconds") if k in res}
    out["bends"] = [{"bend": f"B{i + 1}", "angle": round(b["angle"], 4), "direction": b["direction"],
                     "r": round(b["r"], 4), "K": b["K"], "allowance_mm": round(b["allowance"], 4),
                     **({"deduction_mm": round(bd, 4)} if (bd := deduction(b)) is not None else {}),
                     "length_mm": round(b["length"], 4), "line": [[round(x, 4) for x in pt] for pt in b["line"]],
                     "tangents": [[[round(x, 4) for x in pt] for pt in b[k]] for k in ("start", "end") if b.get(k)],
                     "k_source": {k: v for k, v in b["k_source"].items() if k in (
                         "method", "source", "evidence", "class", "class_evidence", "band", "forming", "note", "chosen",
                         "formula", "r_over_t")}}
                    for i, b in enumerate(res.get("bends", []))]
    v = res.get("verify") or {}
    out["verify"] = {k: v.get(k) for k in ("max_mm", "tolerance_mm", "samples", "pass", "method", "worst")}
    out["contours"] = len(res.get("loops") or [])
    out["holes"] = sum(1 for lp in res.get("loops") or [] if lp["depth"] % 2 == 1)
    if res.get("open_ends"):
        out["open_ends"] = res["open_ends"][:10]
    out["evidence"] = "computed (B-rep unfold, folded back)" if res.get("ok") else "not unfolded"
    return out


def deduction(b: dict) -> float | None:
    """A bend's deduction BD = 2 (r + t) tan(angle / 2) - BA (tables.bend_deduction), None for a hem."""
    t = b.get("t")
    if t is None or b.get("r") is None or b.get("allowance") is None:
        return None
    return tables.bend_deduction(float(b["angle"]), float(b["r"]), float(t), float(b["allowance"]))


def flat_pattern(st, p: dict, options: dict | None = None, rev: int | None = None, dxf: bool = True,
                 png: bool = True, out: str | None = None, force: bool = False, step: bool = True) -> dict:
    """The flat pattern of a design: unfold, fold-back proof, DXF (CUT, BEND_UP/DOWN, BEND_ZONE, ETCH, NOTES), the
    flat blank as a STEP solid (a proven flat only) and a picture."""
    from . import dxf as dxfmod
    res = unfolded(st, p, options, rev, force)
    d = _dir(st, p)
    if res.get("entities") and not res.get("ok"):
        # a flat that did not fold back to the solid, or overlaps itself, is not a cut file: no DXF a shop could cut
        res["dxf"] = None
        res["dxf_withheld"] = ("No DXF was written: the flat pattern is not proven (" +
                               ("; ".join(r.get("why", "") for r in res.get("reasons") or [])[:300] or
                                f"folded back to {(res.get('verify') or {}).get('max_mm')} mm") + ").")
        dxf = False
    if res.get("entities") and dxf:
        path = Path(out) if out else d / f"flat-{res['key']}.dxf"
        if out or not path.is_file():
            notes, order = dxf_notes(res)
            dxfmod.write(path, res["entities"], res["bends"], res.get("etch"), title=p.get("name", ""),
                         notes=notes, order=order)
        res["dxf"] = str(path)
    if res.get("entities") and res.get("ok") and step:
        res.update(flat_step(st, p, res))
    if res.get("entities") and png:
        pp = d / f"flat-{res['key']}{'' if res.get('ok') else '-unproven'}.png"
        if not pp.is_file():
            render_flat(res, pp, title=f"{p.get('name', '')} · flat pattern" + ("" if res.get("ok") else " · NOT PROVEN"))
        res["png"] = str(pp)
    return res


def flat_step(st, p: dict, res: dict) -> dict:
    """The flat blank as a STEP solid beside the DXF (artifacts/sheet/flat-<key>.step): the cut contours extruded by
    t in the kernel worker, its volume checked against the flat's area x t. {"step": path} or {"step": None,
    "step_withheld": why}; never fails the flat pattern."""
    sp = _dir(st, p) / f"flat-{res['key']}.step"
    meta = sp.with_suffix(".step.json")
    got = _read(meta) if sp.is_file() else None
    if got is None:
        try:
            got = st._k("sheet_flat_step", timeout=300, entities=res["entities"], t=float(res["t"]), path=str(sp))
        except Exception as e:                       # noqa: BLE001 - the DXF stands; the solid is a second form of it
            return {"step": None, "step_withheld": f"The flat blank could not be made a solid: {e}"[:300]}
        _write(meta, got)
    want = float(res.get("area_mm2") or 0.0) * float(res["t"])
    vol = float(got.get("volume_mm3") or 0.0)
    if not got.get("valid") or (want > 0 and abs(vol - want) > 1e-5 * want + 1e-6):
        return {"step": None, "step_withheld": f"The flat blank's solid ({vol:.3f} mm³) is not the flat's area x t "
                                               f"({want:.3f} mm³): no STEP was kept."}
    return {"step": str(sp), "step_volume_mm3": round(vol, 6)}


def dxf_notes(res: dict) -> tuple[list, list | None]:
    """The note block of a flat pattern's DXF (thickness, material, K-factor with its source, size) and a bend
    order a press brake can form (form/sheet/brake.py), or None when no order was found."""
    o = res.get("options") or {}
    notes = [f"Units mm. Sheet t = {res.get('t', 0):.3g} mm" + (f", material {o['material']}" if o.get("material") else "")
             + (f". Blank {res['size_mm'][0]:.3f} x {res['size_mm'][1]:.3f} mm" if res.get("size_mm") else "") + "."]
    ks = {}
    for b in res.get("bends") or []:
        src = b.get("k_source") or {}
        ks.setdefault((round(b["K"], 4), src.get("method"), src.get("source")), []).append(b)
    for (K, method, source), _bs in ks.items():
        name = {"din6935": "DIN 6935, K = (0.65 + 0.5 log10(r/t)) / 2", "table": "generic K-factor table",
                "value": "the shop's value"}.get(method or "table", method)
        notes.append(f"K = {K:.4g} ({name}; source: {str(source or 'unsourced')[:200]}); "
                     "BA = angle x (r + K t); BD = 2 (r + t) tan(angle / 2) - BA.")
    for i, b in enumerate(res.get("bends") or []):
        bd = deduction(b)
        notes.append(f"B{i + 1}: {b['angle']:.1f} deg, R{b['r']:.4g}, BA {b['allowance']:.3f} mm"
                     + (f", BD {bd:.3f} mm" if bd is not None else " (hem: no bend deduction)") + ".")
    if res.get("bends"):
        notes.append("BEND_ZONE: the tangent lines where each bend starts and ends (the bend zone, BA wide); "
                     "BEND_UP / BEND_DOWN: the centre lines.")
    order = None
    if res.get("bends") and res.get("regions"):
        try:
            from . import brake
            got = brake.bend_order(res)
            ids = [b["id"] for b in res["bends"]]
            if got.get("feasible") and got.get("sequence"):
                order = [ids.index(s["id"]) + 1 for s in got["sequence"] if s.get("id") in ids] or None
        except Exception:                                    # noqa: BLE001 - the order is a note, the cut file stands
            order = None
    return notes, order


def profile(st, p: dict, kerf: float = 0.0, label: str | None = None, rev: int | None = None, out: str | None = None,
            force: bool = False) -> dict:
    """The cut profile of a flat design (a prism through its largest flat face) for laser, waterjet or router, with
    the cutter's path offset half the kerf away from the material when kerf is given."""
    from . import dxf as dxfmod
    if kerf < 0 or kerf > 10:
        raise _err("kerf is between 0 and 10 mm.")
    r = st.rev(p, rev)
    rid, values = st.rid(p, r["n"]), r["values"]
    gk = st.keys(p, r["n"])["geometry"]
    key = H("sheet-profile", VERSION, gk, round(float(kerf), 6), label)
    path = _dir(st, p) / f"profile-{key}.json"
    res = None if force else _read(path)
    if res is None:
        res = st._k("sheet_profile", timeout=300, key=gk, recipe_id=rid, values=values, kerf=float(kerf), label=label, p=p)
        res.update({"project": p["id"], "rev": r["n"], "key": key, "geometry_key": gk})
        _write(path, res)
    if res.get("entities"):
        dp = Path(out) if out else _dir(st, p) / f"profile-{key}.dxf"
        if out or not dp.is_file():
            dxfmod.write(dp, res["entities"], [], res.get("etch"), title=p.get("name", ""))
        res["dxf"] = str(dp)
        pp = _dir(st, p) / f"profile-{key}.png"
        if not pp.is_file():
            render_flat({**res, "bends": []}, pp, title=f"{p.get('name', '')} · cut profile"
                        + (f" · kerf {kerf:g} mm" if kerf else ""), ghost=res.get("exact") if kerf else None)
        res["png"] = str(pp)
    return res


# ---- checks --------------------------------------------------------------------------------------------------

def cut_check_keys(file: bool) -> tuple:
    """The options cut_file_check reads: a DXF's check options, and for a design's own part also the unfold's
    (OPTION_KEYS) and a profile's kerf."""
    from . import cutcheck
    return tuple(cutcheck.OPTION_KEYS) if file else tuple(dict.fromkeys(cutcheck.OPTION_KEYS + OPTION_KEYS + ("kerf",)))


def cut_check(path: str | None = None, process: str = "cut_laser", options: dict | None = None, st=None, p=None,
              rev: int | None = None, kind: str = "auto") -> dict:
    """The cut-file check of a DXF file, or of a design's own flat pattern or profile (written to DXF and read
    back, so the file a shop would get is the thing checked)."""
    from ..strict import strict_keys
    from . import cutcheck
    o = strict_keys(options, cut_check_keys(bool(path)), "cut_file_check options")
    if path:
        return cutcheck.check_file(path, process, o)
    if st is None or p is None:
        raise _err("Give a DXF file or a project.")
    res = _part_flat(st, p, kind, rev, o)
    if not res.get("dxf"):
        raise _err("The design has no flat pattern or profile to check.", "; ".join(r["why"] for r in res.get("reasons", [])[:3]))
    o.setdefault("t", res.get("t"))
    out = cutcheck.check_file(res["dxf"], process, o)
    out["project"] = p["id"]
    out["from"] = res.get("kind")
    return out


def _part_flat(st, p, kind, rev, o) -> dict:
    if kind in ("auto", "flat"):
        res = flat_pattern(st, p, {k: v for k, v in o.items() if k in OPTION_KEYS}, rev)
        if res.get("entities") and (res.get("bends") or kind == "flat"):
            res["kind"] = "flat pattern"
            return res
    res = profile(st, p, float(o.get("kerf") or 0.0), rev=rev)
    res["kind"] = "profile"
    return res


BRAKE_KEYS = OPTION_KEYS + ("punch", "die_v")


def bend_order(st, p: dict, options: dict | None = None, rev: int | None = None) -> dict:
    from ..strict import strict_choice, strict_keys, strict_positive
    from . import brake
    o = {k: v for k, v in strict_keys(options, BRAKE_KEYS, "bend_order options").items() if v not in (None, "")}
    o["punch"] = strict_choice(o.get("punch", "gooseneck"), brake.PUNCHES, "bend_order options.punch")
    if o.get("die_v") is not None:
        o["die_v"] = strict_positive(o["die_v"], "bend_order options.die_v")
    res = unfolded(st, p, {k: v for k, v in o.items() if k in OPTION_KEYS}, rev)
    if not res.get("entities"):
        raise _err("The part does not unfold, so it has no bends to order.",
                   "; ".join(r["why"] for r in res.get("reasons", [])[:3]))
    key = H("sheet-brake", VERSION, res["key"], o.get("punch", "gooseneck"), o.get("die_v"))
    path = _dir(st, p) / f"brake-{key}.json"
    got = _read(path)
    if got is not None:
        got["cached"] = True
        return got
    out = brake.bend_order(res, o.get("punch", "gooseneck"), o.get("die_v"))
    out.update({"project": p["id"], "rev": res["rev"], "key": key})
    _write(path, out)
    return out


def service_preflight(st=None, p=None, service: str = "sendcutsend", material: str | None = None,
                      t: float | None = None, path: str | None = None, rev: int | None = None,
                      options: dict | None = None, fetched: bool = False) -> dict:
    """A part (its flat pattern or profile) or a DXF against a cut service's dated tables (form/sheet/preflight.py).
    fetched=True uses the tables a person last fetched from the service's pages (form/sheet/specs.py), when there."""
    from . import analysis, cutcheck, preflight, specs
    o = dict(options or {})
    if service not in tables.services():
        raise _err(f"No table for service “{service}”.", "Services: " + ", ".join(tables.services()) + ".")
    table = specs.table(st, service) if fetched else None

    def holes(cc):
        hw = cc["data"].get("hole_widths_mm") or []
        if hw:
            return hw
        hole_row = next((r for r in cc["rows"] if r["id"] == "laser.hole"), None)
        return [hole_row["value"]] if hole_row and hole_row.get("value") is not None else []
    if path:
        cc = cutcheck.check_file(path, "cut_laser", {**o, **({"t": t} if t else {})})
        flat = {"t": t, "bends": [], "size_mm": (cc["data"]["part_sizes_mm"] or [None])[0], "holes": holes(cc),
                "hole_edge": cc["data"].get("hole_edges_mm") or []}
        out = preflight.preflight(flat, service, material or o.get("material"), t, cc["rows"], table=table)
        out["file"] = str(path)
        return out
    if st is None or p is None:
        raise _err("Give a project or a DXF file.")
    res = _part_flat(st, p, "auto", rev, o)
    if not res.get("dxf"):
        raise _err("The design has no flat pattern or profile.", "; ".join(r["why"] for r in res.get("reasons", [])[:3]))
    cc = cutcheck.check_file(res["dxf"], "cut_laser", {"t": t or res.get("t")})
    flat = {"t": res.get("t"), "bends": res.get("bends") or [], "size_mm": res.get("size_mm"), "holes": holes(cc),
            "hole_edge": cc["data"].get("hole_edges_mm") or []}
    if res.get("bends") and res.get("entities"):
        try:
            flat["flanges"] = analysis.flanges(res)
        except (KeyError, ValueError, TypeError):
            pass
    out = preflight.preflight(flat, service, material or o.get("material"), t, cc["rows"], table=table)
    out.update({"project": p["id"], "rev": res.get("rev"), "dxf": res["dxf"], "from": res.get("kind")})
    return out


def dfm_check(st, p: dict, options: dict | None = None, rev: int | None = None) -> dict:
    """The sheet_metal process of manufacturability: the unfold's measures judged by form/dfm/rules/sheet_metal.toml."""
    from ..dfm import rules
    from . import analysis
    o = dict(options or {})
    if "k_method" in o:
        o["method"] = o.pop("k_method")
    res = unfolded(st, p, {k: v for k, v in o.items() if k in OPTION_KEYS}, rev)
    meas, data = analysis.measures(res)
    t = res.get("t")
    ropts = {**o, "t": t, "t_band": ("thin" if t and t <= 0.914 + 1e-9 else "thick") if t else None}
    ev = rules.evaluate("sheet_metal", {"measures": meas}, ropts)
    tab = rules.table("sheet_metal")
    out = {"project": p["id"], "rev": res.get("rev"), "process": "sheet_metal", "label": tab["process"]["label"],
           "verdict": ev["verdict"], "rows": ev["rows"], "findings": ev["findings"], "data": data, "fixes": [],
           "evidence": tab["process"]["evidence"], "not_judged": tab["process"].get("not_judged", ""),
           "geometry_key": res.get("geometry_key"), "key": H("sheet-dfm", VERSION, res.get("key"), rules.digest("sheet_metal")),
           "options": o, "sources": [{**s, "text": rules.source_text(s)} for s in tab["sources"].values()],
           "unfold": summary(res)}
    n = {s: sum(r["status"] == s for r in ev["rows"]) for s in ("fail", "warn", "not_checked", "pass")}
    bits = [f"{n[k]} {k.replace('_', ' ')}" for k in ("fail", "warn", "not_checked") if n[k]]
    out["headline"] = f"{out['label']}: {ev['verdict']}" + (f" ({', '.join(bits)})" if bits else f" ({n['pass']} rules pass)")
    return out


# ---- a picture of the flat ---------------------------------------------------------------------------------------

def render_flat(res: dict, path, title: str = "", size: int = 1100, ghost: list | None = None) -> str:
    """A PNG of a flat pattern: cut contours dark, bend lines dashed (up green, down red) with their notes, etch blue,
    a 10 mm scale bar."""
    from PIL import Image, ImageDraw
    ents = res.get("entities") or []
    etch = res.get("etch") or []
    bends = res.get("bends") or []
    allp = [geom2d.polyline(e) for e in ents + etch] + [np.asarray(b["line"], float) for b in bends]
    P = np.vstack(allp) if allp else np.zeros((1, 2))
    lo, hi = P.min(axis=0), P.max(axis=0)
    span = max(float((hi - lo).max()), 1e-6)
    k = 2                                   # drawn at twice the size and scaled down: even lines, smooth arcs
    pad, head = 60 * k, 54 * k
    W = size * k
    s = (W - 2 * pad) / span
    Hh = int((hi[1] - lo[1]) * s + 2 * pad + head + 30 * k)
    img = Image.new("RGB", (W, max(Hh, 300 * k)), (250, 249, 246))
    dr = ImageDraw.Draw(img)
    from ..render import _font
    font, small = _font(15 * k), _font(12 * k)

    def xy(Q):
        Q = np.asarray(Q, float)
        return [(pad + (q[0] - lo[0]) * s, head + pad + (hi[1] - q[1]) * s) for q in Q]
    for e in ghost or []:
        dr.line(xy(geom2d.polyline(e)), fill=(200, 196, 188), width=k)
    for e in ents:
        dr.line(xy(geom2d.polyline(e)), fill=(30, 30, 34), width=2 * k, joint="curve")
    for e in etch:
        dr.line(xy(geom2d.polyline(e)), fill=(52, 104, 210), width=k)
    from .dxf import bend_note
    notes: list = []
    for b in bends:
        col = (32, 150, 90) if b["direction"] == "up" else (210, 70, 50)
        A, B = np.asarray(b["line"], float)
        L = float(np.linalg.norm(B - A))
        n = max(2, int(L * s / (12 * k)))
        for j in range(0, n, 2):
            a = A + (B - A) * (j / n)
            c = A + (B - A) * (min(j + 1, n) / n)
            dr.line(xy([a, c]), fill=col, width=2 * k)
        note = bend_note(b)
        for f in (0.5, 0.3, 0.7, 0.15, 0.85, 0.4, 0.6, 0.5):
            m = xy([A + (B - A) * f])[0]
            box = dr.textbbox((m[0] + 6 * k, m[1] - 16 * k), note, font=small)
            if not any(box[0] < q[2] and q[0] < box[2] and box[1] < q[3] and q[1] < box[3] for q in notes):
                break
        notes.append(box)
        dr.text((m[0] + 6 * k, m[1] - 16 * k), note, fill=col, font=small)
    dr.text((pad, 16 * k), title or "Flat pattern", fill=(30, 30, 34), font=font)
    sub = []
    if res.get("size_mm"):
        sub.append(f"{res['size_mm'][0]:.2f} × {res['size_mm'][1]:.2f} mm")
    if res.get("t"):
        sub.append(f"t {res['t']:g} mm")
    v = res.get("verify") or {}
    if v:
        sub.append(f"folded back to {v.get('max_mm', 0):.1e} mm (tolerance {v.get('tolerance_mm', 0.01):g} mm)")
    if res.get("kerf_mm"):
        sub.append(f"kerf {res['kerf_mm']:g} mm, cutter path drawn; the part in grey")
    dr.text((pad, 34 * k), " · ".join(sub), fill=(110, 106, 98), font=small)
    y0 = img.height - 22 * k
    dr.line([(pad, y0), (pad + 10 * s, y0)], fill=(30, 30, 34), width=2 * k)
    dr.text((pad + 10 * s + 6 * k, y0 - 8 * k), "10 mm", fill=(110, 106, 98), font=small)
    img = img.resize((img.width // k, img.height // k), Image.LANCZOS)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    img.save(str(path))
    return str(path)


# ---- the Bench -------------------------------------------------------------------------------------------------

def register_studies(register) -> None:
    """Three Bench entries: Flat pattern, DXF (a route to Make), Cut-file check and Bend order (studies)."""
    from ..studies import Study

    def flat_run(ctx):
        res = flat_pattern(ctx.st, ctx.p, (getattr(ctx, "opts", None) or {}).get("options") or {})
        sm = summary(res)
        head = (f"Flat {res['size_mm'][0]:.1f} × {res['size_mm'][1]:.1f} mm, {len(res['bends'])} bends, folded back "
                f"to {res['verify']['max_mm']:.1e} mm") if res.get("ok") else \
            "Does not unfold: " + "; ".join(r["why"] for r in res.get("reasons", [])[:2])
        return {"headline": head, "evidence": sm["evidence"], "data": sm,
                "files": [f for f in (res.get("dxf"), res.get("png")) if f]}

    def cut_run(ctx):
        r = cut_check(None, "cut_laser", {}, ctx.st, ctx.p)
        return {"headline": r["headline"], "evidence": r["evidence"],
                "detail": "; ".join(f"{x['id']} {x['status']}" for x in r["rows"]), "data": r}

    def brake_run(ctx):
        r = bend_order(ctx.st, ctx.p)
        return {"headline": r["headline"], "evidence": r.get("evidence") or "computed (B-rep unfold)", "data": r}

    def key(name):
        def k(ctx):
            return H("sheet-study", name, VERSION, ctx.keys["geometry"], tables.digest())
        return k
    register(Study("sheet_flat", "route", "Flat pattern, DXF",
                   "The bent part unfolded with a sourced K-factor, folded back to prove it, written as a DXF with cut, "
                   "bend and etch layers.", "computed (B-rep unfold, folded back)", run=flat_run, key=key("flat"),
                   inputs=("geometry", "bend table", "options"), app="sheet", tool="flat_pattern", order=60))
    register(Study("sheet_cutcheck", "study", "Cut-file check",
                   "The flat pattern's DXF as a laser shop reads it: closed contours, duplicates, crossings, text, "
                   "holes against the thickness, each rule with its source.", "computed (2D), rules with sources",
                   run=cut_run, key=key("cut"), inputs=("geometry", "rule table"), app="sheet", tool="cut_file_check",
                   order=70))
    register(Study("sheet_bend_order", "study", "Bend order",
                   "A sequence a press brake can form with a stated V-die and gooseneck punch, or the collisions that "
                   "rule one out.", "model (2D press-brake cross-section)", run=brake_run, key=key("brake"),
                   inputs=("geometry", "bend table", "tool model"), app="sheet", tool="bend_order", heavy=True, order=71))


__all__ = ["flat_pattern", "profile", "cut_check", "bend_order", "service_preflight", "dfm_check", "render_flat",
           "summary", "unfolded", "register_studies"]
