"""Design rules derived from the design's intent: what the brief, purpose, process and material ask of its proportions.

Each rule has an id, the processes it applies to, a published source with the line it uses (form/intent/sources.py),
guidance text for the agent before it writes code, and a check on the design's parameters read through the intent
graph (form/intent/graph.py). A check that finds a problem proposes its fix as edit_design ops
({"op": "set_param", "param", "value"}), with whether the fix is safe to apply on its own:

  safe   the parameter is not frozen (no interface, fit, clearance or hole), its group is "form" or "process" (a
         requirement the person gave, group "brief", is theirs to change), the new value is inside the parameter's
         range, and the change only moves the design toward the source's limit.

Statuses: pass, warn (the source's recommendation is missed), fail (the source's minimum or maximum is missed),
not_checked (the rule applies but a number it needs is missing: never a pass), n/a (nothing in the design it applies
to). Evidence: "specified" for a limit read from a source, "computed" for an equation's result with its inputs.

Nothing here runs a kernel. Geometric checks of the same ideas on the solid are form/dfm (manufacturability) and
form/critique (metrics); form/intent/score.py combines all three.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .sources import SOURCES

MOULDED = ("injection",)
PRINTED = ("fdm",)
ANY = ("fdm", "injection", "cnc", "sla", "sls", "mjf", "casting", "")
SAFE_GROUPS = ("form", "process")


@dataclass
class Context:
    purpose: str = "model"          # print | model | game
    process: str = ""               # fdm | injection | cnc | sla | ... ("" = not stated)
    material: str = ""              # a materials library key or a resin family (pp, pc, abs ...)
    textured: float = 0.0           # texture depth on moulded faces, mm (0 = smooth)
    use: str = "single"             # snap fits: single | frequent separation
    words: str = ""                 # the brief's words, lower case

    def public(self) -> dict:
        return {"purpose": self.purpose, "process": self.process, "material": self.material,
                "textured_mm": self.textured, "use": self.use}


def context(purpose: str = "", process: str = "", material: str = "", brief: dict | str | None = None,
            textured: float | None = None) -> Context:
    """The context the rules read: a print is FDM unless a process says otherwise; words in the brief fill in a
    process ("moulded", "injection", "CNC", "machined") or a material ("PP", "polycarbonate") left unstated."""
    words = brief if isinstance(brief, str) else " ".join(
        str(x) for x in ((brief or {}).get("goal", ""), " ".join((brief or {}).get("requirements") or []),
                         " ".join((brief or {}).get("constraints") or []), (brief or {}).get("style", "")))
    w = words.lower()
    proc = (process or "").lower()
    proc = {"moulding": "injection", "molding": "injection", "injection_moulding": "injection"}.get(proc, proc)
    if not proc:
        if any(k in w for k in ("injection", "moulded", "molded", "moulding", "molding")):
            proc = "injection"
        elif any(k in w for k in ("cnc", "machined", "milled")):
            proc = "cnc"
        elif purpose == "print" or any(k in w for k in ("3d print", "fdm", "printed")):
            proc = "fdm"
    mat = (material or "").lower()
    if not mat:
        for k, names in (("pp", ("polypropylene", " pp ")), ("pc", ("polycarbonate",)), ("abs", (" abs ",)),
                         ("petg", ("petg",)), ("pla", (" pla ",)), ("pe", ("polyethylene",))):
            if any(n in f" {w} " for n in names):
                mat = k
                break
    tex = textured if textured is not None else (0.025 if "textur" in w and proc == "injection" else 0.0)
    return Context(purpose or "model", proc, mat, float(tex or 0.0), "frequent" if "frequent" in w else "single", w)


@dataclass
class Rule:
    id: str
    title: str
    domain: str                     # wall | rib | draft | boss | corner | fastener | fit | snap | hinge | overhang
    processes: tuple
    source: str
    where: str                      # page or table in the source
    quote: str
    guidance: str
    check: object = field(default=None, repr=False)

    def applies(self, ctx: Context) -> bool:
        return (ctx.process or "") in self.processes

    def public(self) -> dict:
        s = SOURCES[self.source]
        return {"id": self.id, "title": self.title, "domain": self.domain, "processes": [p for p in self.processes if p],
                "guidance": self.guidance, "quote": self.quote,
                "source": {"id": self.source, "title": s["title"], "publisher": s["publisher"], "url": s["url"],
                           "where": self.where, "read": s["read"]}}


# ---- helpers ---------------------------------------------------------------------------------------------------

def _p(g, k):
    return g["params"][k]


def _keys(g, role, structural_only=False):
    return [k for k in g["roles"].get(role, []) if not structural_only or _p(g, k)["structural"]]


def _snap(p: dict, x: float, up: bool) -> float:
    """x on the parameter's step, rounded toward the side that meets the rule, inside its range."""
    st = float(p.get("step") or 0.1)
    n = (math.ceil if up else math.floor)(round(x / st, 6))
    v = round(n * st, 6)
    return min(float(p["max"]), max(float(p["min"]), v))


def _fix(g, key, value, why, up):
    p = _p(g, key)
    v = _snap(p, value, up)
    in_range = float(p["min"]) - 1e-9 <= value <= float(p["max"]) + 1e-9
    if p["frozen"]:
        reason = "frozen: " + p["frozen_why"]
    elif p.get("group") not in SAFE_GROUPS:
        reason = f"group {p.get('group')}: a requirement the person gave"
    elif not in_range:
        reason = f"{value:.3g} is outside the parameter's range {p['min']:g}–{p['max']:g}"
    else:
        reason = ""
    return {"ops": [{"op": "set_param", "param": key, "value": v}], "param": key, "to": v, "from": None,
            "safe": not reason, "unsafe_why": reason, "why": why}


def _row(rule, status, text, params=(), measured=None, limit=None, unit="mm", fix=None, evidence="specified"):
    r = {"rule": rule.id, "title": rule.title, "domain": rule.domain, "status": status, "text": text,
         "params": list(params), "source": rule.source, "where": rule.where, "evidence": evidence}
    if measured is not None:
        r["measured"] = round(float(measured), 4)
    if limit is not None:
        r["limit"] = round(float(limit), 4)
        r["unit"] = unit
    if fix:
        r["fix"] = fix
    return r


def _na(rule, what):
    return [_row(rule, "n/a", f"No {what} in the design.")]


def _walls(g, v):
    """(key, value) of the nominal wall: the structural wall parameter with the most reads, else None."""
    ks = _keys(g, "wall")
    if not ks:
        return None
    k = max(ks, key=lambda k: ("wall" in k.lower(), _p(g, k)["structural"], len(_p(g, k)["uses"])))
    return k, float(v[k])


# ---- the checks ------------------------------------------------------------------------------------------------

def _rib_thickness(rule, g, v, ctx):
    ribs, w = _keys(g, "rib_t"), _walls(g, v)
    if not ribs:
        return _na(rule, "rib thickness parameter")
    if w is None:
        return [_row(rule, "not_checked", "No wall parameter to compare the rib with.", ribs)]
    out = []
    for k in ribs:
        lim = 0.6 * w[1]
        ok = float(v[k]) <= lim + 1e-9
        out.append(_row(rule, "pass" if ok else "warn",
                        f"Rib {v[k]:g} mm on a {w[1]:g} mm wall: {100 * float(v[k]) / w[1]:.0f} % (at most 60 %).",
                        [k, w[0]], v[k], lim, fix=None if ok else _fix(g, k, lim, "a rib at 60 % of the wall it stands on", False)))
    return out


def _rib_height(rule, g, v, ctx):
    hs, ts = _keys(g, "rib_h"), _keys(g, "rib_t")
    if not hs:
        return _na(rule, "rib height parameter")
    if not ts:
        return [_row(rule, "not_checked", "No rib thickness parameter to compare the height with.", hs)]
    out = []
    for h in hs:
        t = ts[0]
        lim = 3 * float(v[t])
        ok = float(v[h]) < lim
        fix = None if ok else {**_fix(g, h, lim - float(_p(g, h).get("step") or 0.1), "a rib under 3x its thickness; "
                                      "two shorter ribs give more stiffness than one tall one", False), "safe": False,
                               "unsafe_why": "a lower rib is less stiff: add a second rib instead, or accept it"}
        out.append(_row(rule, "pass" if ok else "warn", f"Rib {v[h]:g} mm tall, {v[t]:g} mm thick: "
                        f"{float(v[h]) / max(float(v[t]), 1e-9):.1f}x (under 3x).", [h, t], v[h], lim, fix=fix))
    return out


def _draft(rule, g, v, ctx):
    ks = _keys(g, "draft")
    if not ks:
        return [_row(rule, "not_checked", "No draft parameter: the draft on the solid is measured by "
                     "manufacturability(process=\"injection\").", [])]
    need = 1.0 + 1.5 * (ctx.textured / 0.025 if ctx.textured else 0.0)
    out = []
    for k in ks:
        d = float(v[k])
        st = "fail" if d < 0.5 else ("warn" if d < need - 1e-9 else "pass")
        out.append(_row(rule, st, f"Draft {d:g}° (at least 0.5°, about 1–2°"
                        + (f", {need:g}° with {ctx.textured:g} mm texture" if ctx.textured else "") + ").", [k], d, need,
                        "°", fix=None if st == "pass" else _fix(g, k, need, "the source's draft for this surface", True)))
    return out


def _boss_wall(rule, g, v, ctx):
    bs, w = _keys(g, "boss_d"), _walls(g, v)
    holes = _keys(g, "hole") + _keys(g, "insert_d")
    if not bs:
        return _na(rule, "boss or post diameter parameter")
    if w is None or not holes:
        return [_row(rule, "not_checked", "A boss needs a wall and a hole parameter to compare.", bs)]
    out = []
    for b in bs:
        h = next((k for k in holes if set(_p(g, k)["features"]) & set(_p(g, b)["features"])), holes[0])
        bw = (float(v[b]) - float(v[h])) / 2
        lim = 0.6 * w[1]
        ok = bw <= lim + 1e-9
        out.append(_row(rule, "pass" if ok else "warn", f"Boss wall {bw:.2f} mm around the {v[h]:g} mm hole on a "
                        f"{w[1]:g} mm wall (under 60 %: sink on the face behind it).", [b, h, w[0]], bw, lim,
                        fix=None if ok else _fix(g, b, float(v[h]) + 2 * lim, "a boss wall at 60 % of the nominal wall",
                                                 False)))
    return out


def _inside_radius(rule, g, v, ctx):
    fs = [k for k in _keys(g, "fillet") if any(w in (k + " " + str(_p(g, k)["label"])).lower()
                                                for w in ("root", "inside", "inner", "internal", "base", "floor", "fillet"))]
    w = _walls(g, v)
    if not fs:
        return [_row(rule, "not_checked", "No inside-corner radius parameter: the sharpest inside corners are "
                     "measured on the solid (strength proxy in score).", [])]
    if w is None:
        return [_row(rule, "not_checked", "No wall parameter to compare the radius with.", fs)]
    out = []
    for k in fs:
        lim = 0.5 * w[1]
        ok = float(v[k]) >= lim - 1e-9
        out.append(_row(rule, "pass" if ok else "warn", f"Inside radius {v[k]:g} mm on a {w[1]:g} mm wall: R/T "
                        f"{float(v[k]) / w[1]:.2f} (at least 0.5; the stress concentration rises steeply below it).",
                        [k, w[0]], v[k], lim, fix=None if ok else _fix(g, k, lim, "R/T = 0.5 at the inside corner", True)))
    return out


def _outside_radius(rule, g, v, ctx):
    fs = [k for k in _keys(g, "fillet") if any(w in (k + " " + str(_p(g, k)["label"])).lower()
                                                for w in ("outside", "outer", "corner", "side"))]
    w = _walls(g, v)
    if not fs or w is None:
        return _na(rule, "outside corner radius with a wall") if not fs else \
            [_row(rule, "not_checked", "No wall parameter to compare the radius with.", fs)]
    out = []
    for k in fs:
        lim = 1.5 * w[1]
        ok = float(v[k]) >= lim - 1e-9
        out.append(_row(rule, "pass" if ok else "warn", f"Outside radius {v[k]:g} mm on a {w[1]:g} mm wall (about "
                        "1.5x the wall: inside radius + wall keeps the wall even round the corner).", [k, w[0]], v[k],
                        lim, fix=None if ok else _fix(g, k, lim, "outside radius 1.5x the wall", True)))
    return out


def _fdm_wall(rule, g, v, ctx):
    ks = _keys(g, "wall") + _keys(g, "rib_t")
    if not ks:
        return _na(rule, "wall parameter")
    out = []
    for k in ks:
        ok = float(v[k]) >= 0.8 - 1e-9
        out.append(_row(rule, "pass" if ok else "fail", f"{_p(g, k)['label']} {v[k]:g} mm (at least 0.8 mm).", [k],
                        v[k], 0.8, fix=None if ok else _fix(g, k, 0.8, "the source's thinnest printable wall", True)))
    return out


def _screw_size(p: dict) -> str | None:
    import re
    text = " ".join(str(p.get(x) or "") for x in ("key", "label", "doc")).lower().replace("_", " ")
    m = re.search(r"\bm(2\.5|2|3|4|5|6)\b", text)
    return f"M{m.group(1)}" if m else None


def _clearance_hole(rule, g, v, ctx):
    from ..hardware_tables import CLEARANCE
    import re
    out = []
    for k in _keys(g, "hole"):
        p = _p(g, k)
        size = _screw_size(p)
        text = f"{p['key']} {p['label']} {p.get('doc') or ''}".lower()
        if not size or not re.search(r"clear|through|screw hole|bolt hole|lid hole|clearance|_clear", text) \
                or re.search(r"pilot|tap|insert|thread", text):
            continue
        d = float(v[k])
        if re.search(r"radius|\br\b|_r\b", text):
            d *= 2
        close, med, loose = CLEARANCE[size]
        st = "pass" if close - 1e-9 <= d <= loose + 1e-9 else ("fail" if d < CLEARANCE[size][0] - 0.2 else "warn")
        out.append(_row(rule, st, f"{size} clearance hole Ø{d:g} mm (ISO 273: close {close}, medium {med}, loose {loose}).",
                        [k], d, med, fix=None if st == "pass" else _fix(g, k, med if d == float(v[k]) else med / 2,
                                                                        "ISO 273 medium series", True)))
    return out or _na(rule, "screw clearance hole named with its size (M2–M6)")


def _insert(rule, g, v, ctx):
    from ..hardware_tables import INSERTS
    out = []
    for k in _keys(g, "insert_d"):
        p = _p(g, k)
        size = _screw_size(p)
        if not size or size not in INSERTS:
            out.append(_row(rule, "not_checked", f"{p['label']}: name the insert's thread size (M2–M5) to check it.", [k]))
            continue
        od, length, hole, wall = INSERTS[size]
        d = float(v[k])
        ok = abs(d - hole) <= 0.1
        out.append(_row(rule, "pass" if ok else "warn", f"{size} heat-set insert hole Ø{d:g} mm (datasheet {hole} mm, "
                        f"least wall {wall} mm round it).", [k], d, hole,
                        fix=None if ok else _fix(g, k, hole, "the insert maker's recommended hole", d < hole)))
        for b in _keys(g, "boss_d"):
            bw = (float(v[b]) - d) / 2
            okb = bw >= wall - 1e-9
            out.append(_row(rule, "pass" if okb else "warn", f"Wall round the {size} insert {bw:.2f} mm (at least {wall}).",
                            [b, k], bw, wall, fix=None if okb else _fix(g, b, d + 2 * wall, "the insert's least wall", True)))
    return out or _na(rule, "heat-set insert hole")


def _iso_fit(rule, g, v, ctx):
    from .. import iso286
    out = []
    for c in _keys(g, "clearance"):
        pc = _p(g, c)
        mates = [k for k in _keys(g, "hole") + _keys(g, "diameter")
                 if set(_p(g, k)["features"]) & set(pc["features"])]
        if not mates:
            continue
        d = float(v[mates[0]])
        if _p(g, mates[0])["role"] == "hole" and "radius" in str(_p(g, mates[0])["label"]).lower():
            d *= 2
        try:
            f = iso286.fit("H7/g6", d)
        except Exception as e:                      # out of the standard's range
            out.append(_row(rule, "not_checked", f"ISO 286 has no H7/g6 at Ø{d:g} mm ({e}).", [c, mates[0]]))
            continue
        lo = (f.get("clearance") or [None])[0] if f.get("kind") == "clearance" else None
        if lo is None:
            out.append(_row(rule, "not_checked", "The fit table gave no minimum clearance.", [c]))
            continue
        cl = float(v[c]) * (1 if "diam" in str(pc["label"]).lower() else 2)
        ok = cl >= float(lo) - 1e-9
        out.append(_row(rule, "pass" if ok else "warn", f"Ø{d:g} mm sliding fit: diametral clearance {cl:g} mm against "
                        f"H7/g6's least {float(lo):g} mm.", [c, mates[0]], cl, lo,
                        fix=None if ok else {**_fix(g, c, float(lo) / 2, "H7/g6's least clearance", True), "safe": False,
                                             "unsafe_why": "a fit is the person's decision: confirm the fit class"},
                        evidence="computed"))
    return out or _na(rule, "clearance parameter beside a diameter")


def _perm_strain(ctx) -> tuple[float, str] | None:
    from ..calc import snapfit
    if ctx.material in snapfit.TABLE2:
        e = snapfit.TABLE2[ctx.material][0]
        how = f"Bayer Table 2, {snapfit.TABLE2[ctx.material][1]}"
    elif ctx.material:
        try:
            from ..calc import Sheet
            s = Sheet("snapfit", "", "", {})
            e = snapfit.permissible_strain(s, {}, ctx.material.upper())
            how = "from the material's sourced datasheet by the guide's rules (form/calc/snapfit.py)"
        except Exception:
            return None
    else:
        return None
    if ctx.use == "frequent":
        e, how = e * snapfit.FREQUENT, how + ", 60 % for frequent separation"
    return float(e), how


def _snap_strain(rule, g, v, ctx):
    t, L, y = _keys(g, "snap_t"), _keys(g, "snap_l"), _keys(g, "snap_y")
    if not (t or L or y):
        return _na(rule, "snap hook parameters")
    if not (t and L and y):
        return [_row(rule, "not_checked", "A snap hook needs its thickness, length and deflection (undercut) as "
                     "parameters.", t + L + y)]
    h, ll, yy = float(v[t[0]]), float(v[L[0]]), float(v[y[0]])
    eps = 1.5 * yy * h / (ll * ll)                    # Table 1 design 1: y = 0.67 eps l^2 / h
    perm = _perm_strain(ctx)
    if perm is None:
        return [_row(rule, "not_checked", f"Strain {100 * eps:.2f} % (ε = 1.5·y·h/l²); no material with a sourced "
                     "permissible strain: give one.", [t[0], L[0], y[0]], eps, None, "", evidence="computed")]
    ok = eps <= perm[0] + 1e-9
    need_l = math.sqrt(1.5 * yy * h / perm[0])
    return [_row(rule, "pass" if ok else "fail", f"Snap strain {100 * eps:.2f} % (ε = 1.5·y·h/l²) against "
                 f"{100 * perm[0]:.2f} % permissible ({perm[1]}).", [t[0], L[0], y[0]], eps, perm[0], "",
                 fix=None if ok else {**_fix(g, L[0], need_l, "a longer arm lowers the strain (ε ∝ 1/l²)", True),
                                      "safe": False, "unsafe_why": "a longer arm moves the hook: check it still fits"},
                 evidence="computed")]


def _hinge(rule, g, v, ctx):
    ks = _keys(g, "hinge_t")
    if not ks:
        return _na(rule, "living hinge web parameter")
    if ctx.material and ctx.material not in ("pp", "pe"):
        return [_row(rule, "not_checked", f"The moulded rule is for PP and PE; {ctx.material} is not one: size it by "
                     "strain with calculate(\"hinge\").", ks)]
    out = []
    for k in ks:
        d = float(v[k])
        st = "pass" if 0.20 - 1e-9 <= d <= 0.38 + 1e-9 else "warn"
        out.append(_row(rule, st, f"Hinge web {d:g} mm (0.20–0.38 mm, 0.25–0.30 the baseline).", [k], d, 0.30,
                        fix=None if st == "pass" else _fix(g, k, 0.30, "the moulders' baseline web", d < 0.30)))
    return out


RULES: list[Rule] = [
    Rule("rib.thickness", "Rib at most 60 % of the wall", "rib", MOULDED, "stratasys-im", "p. 4",
         "The recommended rib thickness should not exceed 60 percent of the nominal thickness.",
         "Ribs on a moulded part: thickness 50–60 % of the wall they stand on (thicker sinks the face behind it).",
         _rib_thickness),
    Rule("rib.height", "Rib under 3x its thickness", "rib", MOULDED, "stratasys-im", "p. 5",
         "The height of a rib should be limited to less than three times its thickness.",
         "Keep a rib under 3x its thickness; use two ribs rather than one tall one.", _rib_height),
    Rule("draft.min", "Draft on faces along the pull", "draft", MOULDED, "stratasys-im", "p. 5–6",
         "Typically, one to two degrees of drafts with an additional 1.5 degrees per 0.25mm depth of texture.",
         "Draft every face along the pull: 1–2° (0.5° the least), plus 1.5° per 0.025 mm of texture; ribs at least "
         "0.25–0.5° per side.", _draft),
    Rule("boss.wall", "Boss wall under 60 % of the wall", "boss", MOULDED, "stratasys-im", "p. 4",
         "Wall thicknesses for bosses should be less than 60 percent of the nominal wall to minimize sinking.",
         "A moulded boss: its wall under 60 % of the nominal wall, base radius at least 0.25x the wall, tied to "
         "nearby walls with ribs or gussets.", _boss_wall),
    Rule("corner.inside", "Inside corners at least half the wall", "corner", ANY, "stratasys-im", "p. 6",
         "The stress concentration factor is high for R/T values less than 0.5.",
         "Round every inside corner that carries load: radius at least 0.5x the wall (R/T >= 0.5); the stress "
         "concentration rises steeply below it.", _inside_radius),
    Rule("corner.outside", "Outside corners about 1.5x the wall", "corner", MOULDED, "stratasys-im", "p. 6",
         "The suggested inside radius is 0.5 times the material thickness and the outside radius is 1.5 times.",
         "Outside radius = inside radius + wall (1.5x the wall), so the wall stays even round the corner.",
         _outside_radius),
    Rule("fdm.wall", "Printable wall", "wall", PRINTED, "hubs-3dp", "FDM row",
         "All 3D printers in the network can print walls greater than 0.8 mm.",
         "FDM walls and ribs at least 0.8 mm (two or more extrusion widths in practice); overhangs within 45° of "
         "vertical need no support.", _fdm_wall),
    Rule("fastener.clearance", "Screw clearance holes by ISO 273", "fastener", ANY, "iso273", "close/medium/loose",
         "Clearance hole series close, medium and loose for M2–M6 (form/hardware_tables.py).",
         "A through hole for a screw: ISO 273 medium (M2 2.4, M2.5 2.9, M3 3.4, M4 4.5, M5 5.5, M6 6.6 mm); name "
         "the size in the parameter (\"M3 clearance hole\") so it can be checked.", _clearance_hole),
    Rule("fastener.insert", "Heat-set insert hole and wall", "fastener", PRINTED, "cnckitchen-insert",
         "product datasheets", "Recommended hole diameter and least wall round the hole for each insert.",
         "A heat-set insert: the maker's hole (M3 4.0 mm) and at least its least wall round it (M3 1.6 mm).", _insert),
    Rule("fit.iso286", "Sliding fit clearance by ISO 286", "fit", ("cnc", ""), "iso286", "H7/g6",
         "Limits of H7 hole and g6 shaft at the nominal size (form/iso286.py).",
         "A machined sliding fit: H7/g6 at its diameter (computed by iso286); a printed fit uses the printer's "
         "calibration (fit_calibration), not ISO 286.", _iso_fit),
    Rule("snap.strain", "Snap hook strain under the permissible strain", "snap", ANY, "bayer-snap", "Table 1, Table 2",
         "Cantilever, constant rectangular section: y = 0.67 · ε · l² / h.",
         "A cantilever snap: strain ε = 1.5·y·h/l² at most the material's permissible strain (PC 4 %, PC/ABS 2.5 %; "
         "60 % of it for frequent use). Lengthen the arm before thinning it.", _snap_strain),
    Rule("hinge.living", "Living hinge web", "hinge", MOULDED, "pta-hinge", "dimensions",
         "The ideal living hinge web thickness is 0.20–0.38 mm, with 0.25–0.30 mm the industry baseline.",
         "A moulded PP/PE living hinge: web 0.20–0.38 mm (0.25–0.30 baseline), land about 1.5 mm.", _hinge),
]
BY_ID = {r.id: r for r in RULES}


def applicable(ctx: Context) -> list[Rule]:
    return [r for r in RULES if r.applies(ctx)]


def guidance(ctx: Context) -> dict:
    """What to design to before writing code: the rules that apply, each with its guidance and source."""
    rs = applicable(ctx)
    return {"context": ctx.public(), "rules": [r.public() for r in rs],
            "text": "\n".join(f"- {r.guidance} [{SOURCES[r.source]['publisher']}, {r.where}]" for r in rs),
            "not_covered": "Ergonomics (grip sizes, button forces) has no sourced table here and is not scored."}


def check(g: dict, values: dict, ctx: Context) -> list[dict]:
    """Every applicable rule's rows for the design's values."""
    from .graph import values_of
    v = values_of(g, values)
    v = {k: x for k, x in v.items() if isinstance(x, (int, float))}
    gg = {**g, "params": {k: p for k, p in g["params"].items() if k in v},
          "roles": {r: [k for k in ks if k in v] for r, ks in g["roles"].items()}}
    rows = []
    for r in applicable(ctx):
        try:
            rows.extend(r.check(r, gg, v, ctx))
        except Exception as e:                       # a rule that cannot read the design says so, never passes
            rows.append(_row(r, "not_checked", f"The rule could not read the design: {type(e).__name__}: {e}"[:200]))
    for row in rows:
        if row.get("fix") and row["fix"]["param"] in v:
            settle(row["fix"], v[row["fix"]["param"]])
    return rows


def settle(fix: dict, current) -> dict:
    """Fill in the fix's starting value. A fix whose target lies outside the parameter's range is clamped to it: it is
    still safe when the clamped value moves toward the limit (the row then says the limit is not reached); a fix that
    would not change the value is no fix."""
    fix["from"] = current
    if fix.get("unsafe_why", "").startswith(("outside", "clamped")) or "outside the parameter's range" in fix.get("unsafe_why", ""):
        if abs(float(fix["to"]) - float(current)) > 1e-9:
            fix["safe"], fix["partial"] = True, fix["unsafe_why"].replace("is outside", "lies outside") + \
                "; clamped to the range, so the limit is not reached"
            fix["unsafe_why"] = ""
    if abs(float(fix["to"]) - float(current)) <= 1e-9:
        fix["safe"], fix["unsafe_why"] = False, "already at the end of its range"
    return fix
