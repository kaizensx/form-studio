"""Intent-aware edits: "make it a little taller", "stronger", "lighter", "20 % wider", "height to 50 mm".

    r = edits.interpret("a little taller", g, values, ctx)
    r["ops"]       [{"op": "set_param", "param", "value"}]  for edit_design
    r["changes"]   [{"param", "from", "to", "why"}]         the driver first, then what follows it
    r["kept"]      [{"param", "why"}]                       fits, clearances and holes that stay as they are
    r["warnings"]  rule rows the new values miss (form/intent/rules.py)

How it reads the words: a direction (taller, wider, longer, deeper, bigger, smaller, stronger, lighter, rounder,
sharper, looser, tighter), an amount ("by 5 mm", "to 50 mm", "20 %"; else a little = 5 %, plain = 15 %, much =
30 %), then the parameters through the intent graph: an axis edit moves the size parameters along that axis (Z for
height, X for width, Y for length); "bigger" scales every free size. With keep="ratios" (the default) the walls,
ribs and rounds read in the same features follow by the same factor, so the wall-to-height ratio holds; keep="sizes"
moves the driver alone. "stronger" thickens the structural walls (ribs stay within 60 % of the wall when the part is
moulded, inside rounds rise to half the wall); "lighter" thins them, never under the process floor or the
parameter's minimum. A fit, a clearance or a hole never moves unless the words name it ("looser fit").

Every value is snapped to its parameter's step and kept inside its range; a clamp is said. Nothing is built here:
preview_change or edit_design builds it. Evidence: "static" (read from the code and the words).
"""
from __future__ import annotations

import math
import re

AMOUNT = {"small": 0.05, "plain": 0.15, "large": 0.30}
SMALL = r"\b(a\s+)?(little|bit|slightly|touch|tad|smidge|somewhat)\b"
LARGE = r"\b(much|lot|far|way|significantly|considerably|really|very)\b"
# word -> (kind, sign, target role or axis)
WORDS = [
    (r"\b(taller|higher)\b", "axis", 1, "z"), (r"\b(lower|less tall)\b", "axis", -1, "z"),
    (r"\bshorter\b", "axis", -1, "z?"), (r"\b(wider|broader)\b", "axis", 1, "x"),
    (r"\b(narrower|slimmer)\b", "axis", -1, "x"), (r"\blonger\b", "axis", 1, "y"),
    (r"\bdeeper\b", "depth", 1, ""), (r"\bshallower\b", "depth", -1, ""),
    (r"\b(bigger|larger|scale up|grow)\b", "scale", 1, ""), (r"\b(smaller|scale down|shrink)\b", "scale", -1, ""),
    (r"\b(stronger|stiffer|sturdier|tougher|more robust|beefier)\b", "strength", 1, ""),
    (r"\b(lighter|less material|less mass|save material)\b", "mass", -1, ""),
    (r"\bthicker\b", "wall", 1, ""), (r"\bthinner\b", "wall", -1, ""),
    (r"\b(rounder|softer|smoother)\b", "fillet", 1, ""), (r"\b(sharper|crisper)\b", "fillet", -1, ""),
    (r"\blooser\b", "clearance", 1, ""), (r"\btighter\b", "clearance", -1, ""),
]
FOLLOWERS = ("wall", "rib_t", "fillet", "chamfer")
EVIDENCE = "static"


def _amount(t: str) -> tuple[str, float | None, str]:
    """(kind, value, said): kind "to" (absolute mm), "by" (mm), "pct" (fraction), or "word" (fraction)."""
    m = re.search(r"\bto\s+(\d+(?:\.\d+)?)\s*(mm)?\b", t)
    if m:
        return "to", float(m.group(1)), f"to {m.group(1)} mm"
    m = re.search(r"(\d+(?:\.\d+)?)\s*(%|percent)", t)
    if m:
        return "pct", float(m.group(1)) / 100, f"{m.group(1)} %"
    m = re.search(r"(?:\bby\s+|\+\s*)?(\d+(?:\.\d+)?)\s*mm\b", t)
    if m:
        return "by", float(m.group(1)), f"{m.group(1)} mm"
    if re.search(SMALL, t):
        return "word", AMOUNT["small"], "a little (5 %)"
    if re.search(LARGE, t):
        return "word", AMOUNT["large"], "much (30 %)"
    return "word", AMOUNT["plain"], "no amount given (15 %)"


def _snap(p: dict, x: float) -> tuple[float, str]:
    st = float(p.get("step") or 0.1)
    v = round(round(x / st) * st, 6)
    lo, hi = float(p["min"]), float(p["max"])
    if v < lo or v > hi:
        c = min(hi, max(lo, v))
        return c, f"limited to its range {lo:g}–{hi:g}"
    return v, ""


def _free(g, k, allow_frozen=False):
    p = g["params"][k]
    return allow_frozen or not p["frozen"]


def interpret(text: str, g: dict, values: dict, ctx=None, keep: str = "ratios") -> dict:
    """See the module docstring. Returns {"understood": False, "why"} when the words name nothing it can map."""
    from . import graph as graph_mod
    from .score import FLOOR
    t = (text or "").lower()
    v = graph_mod.values_of(g, values)
    hit = next(((kind, sign, tgt) for pat, kind, sign, tgt in WORDS if re.search(pat, t)), None)
    if hit is None:
        return {"understood": False, "why": "No direction in the words (taller, wider, stronger, lighter, rounder ...). "
                "Name a parameter or say which way to change it.", "ops": [], "changes": []}
    kind, sign, tgt = hit
    akind, amt, said = _amount(t)
    roles = g["roles"]
    params = g["params"]
    num = {k for k, x in v.items() if isinstance(x, (int, float))}

    def sizes_on(axis):
        ks = [k for k in num if params[k]["role"] in ("height", "width", "length", "depth") and params[k]["axis"] == axis
              and _free(g, k)]
        brief = [k for k in ks if params[k].get("group") == "brief"]
        return brief or ks

    drivers: list = []
    why = ""
    if kind == "axis":
        axis = tgt.rstrip("?")
        drivers = sizes_on(axis)
        if not drivers and tgt == "z?":
            drivers, axis = sizes_on("y"), "y"
        why = f"{said} along {axis.upper()}"
    elif kind == "depth":
        drivers = [k for k in roles.get("depth", []) if k in num and _free(g, k)] or sizes_on("z")
        why = f"{said} deeper" if sign > 0 else f"{said} shallower"
    elif kind == "scale":
        drivers = [k for k in num if params[k]["role"] in ("height", "width", "length", "depth", "diameter", "radius")
                   and _free(g, k)]
        why = f"{said} in every free size"
    elif kind in ("strength", "mass", "wall"):
        drivers = [k for k in roles.get("wall", []) + roles.get("rib_t", []) if k in num and _free(g, k)
                   and params[k]["structural"]]
        why = {"strength": "load-bearing walls and ribs thicker", "mass": "walls and ribs thinner",
               "wall": "walls thicker" if sign > 0 else "walls thinner"}[kind] + f" ({said})"
    elif kind == "fillet":
        drivers = [k for k in roles.get("fillet", []) if k in num and _free(g, k)]
        why = f"rounds {'larger' if sign > 0 else 'smaller'} ({said})"
    elif kind == "clearance":
        drivers = [k for k in roles.get("clearance", []) if k in num]
        why = f"fit {'looser' if sign > 0 else 'tighter'} ({said}); asked for in words, so the fit moves"
    if not drivers:
        return {"understood": False, "why": f"Read as {kind}, but no free parameter has that role in this design.",
                "ops": [], "changes": [], "intent": {"kind": kind, "sign": sign}}

    new: dict = {}
    changes: list = []
    factors: dict = {}
    for k in sorted(drivers):
        cur = float(v[k])
        if akind == "to":
            target = amt
        elif akind == "by":
            target = cur + sign * amt
        else:
            target = cur * (1 + sign * amt)
        if kind == "mass" and target < cur:
            fl = max(float(params[k]["min"]), FLOOR.get(getattr(ctx, "process", ""), 0.0))
            target = max(target, fl)
        to, note = _snap(params[k], target)
        if abs(to - cur) < 1e-9:
            changes.append({"param": k, "from": cur, "to": cur, "why": "already at the end of its range " + note})
            continue
        new[k] = to
        factors[k] = to / cur if cur else 1.0
        changes.append({"param": k, "from": cur, "to": to, "why": why + (f"; {note}" if note else "")})

    kept = []
    if keep == "ratios" and kind in ("axis", "depth", "scale") and factors:
        for k in sorted(num):
            p = params[k]
            if k in new or p["role"] not in FOLLOWERS:
                continue
            if not _free(g, k):
                kept.append({"param": k, "why": "frozen: " + p["frozen_why"]})
                continue
            rel = [r["b"] for r in g["relations"] if r["a"] == k and r["b"] in factors]
            if kind == "scale":
                rel = list(factors)
            if not rel:
                continue
            f = math.exp(sum(math.log(factors[b]) for b in rel) / len(rel))
            cur = float(v[k])
            to, note = _snap(p, cur * f)
            if abs(to - cur) >= 1e-9:
                new[k] = to
                changes.append({"param": k, "from": cur, "to": to, "why": f"keeps its ratio to {', '.join(rel)}"
                                + (f"; {note}" if note else "")})
    if kind == "strength":
        moulded = getattr(ctx, "process", "") == "injection"
        walls = [k for k in roles.get("wall", []) if k in num]
        wall_new = max((new.get(k, float(v[k])) for k in walls), default=None)
        for k in roles.get("rib_t", []):
            if moulded and wall_new and k in new and new[k] > 0.6 * wall_new:
                to, note = _snap(params[k], 0.6 * wall_new)
                new[k] = to
                changes.append({"param": k, "from": float(v[k]), "to": to, "why": "a moulded rib stays at 60 % of the wall"})
        for k in roles.get("fillet", []):
            if k in num and _free(g, k) and wall_new and any(w in (k + str(params[k]["label"])).lower()
                                                             for w in ("root", "inside", "inner", "base", "fillet")):
                if float(v[k]) < 0.5 * wall_new:
                    to, note = _snap(params[k], 0.5 * wall_new)
                    if to > float(v[k]):
                        new[k] = to
                        changes.append({"param": k, "from": float(v[k]), "to": to,
                                        "why": "inside round to half the wall (R/T 0.5)" + (f"; {note}" if note else "")})
    for k in sorted(num):
        p = params[k]
        if k not in new and p["frozen"] and p["role"] in ("clearance", "hole", "insert_d") and kind != "clearance":
            kept.append({"param": k, "why": f"a {p['role'].replace('_d', '')}: how the part meets another stays"})
    warnings = []
    if ctx is not None and new:
        from . import rules as rules_mod
        before = {(r["rule"], tuple(r["params"])) for r in rules_mod.check(g, v, ctx) if r["status"] in ("warn", "fail")}
        after = rules_mod.check(g, {**v, **new}, ctx)
        warnings = [r for r in after if r["status"] in ("warn", "fail") and (r["rule"], tuple(r["params"])) not in before]
    ops = [{"op": "set_param", "param": k, "value": x} for k, x in new.items()]
    return {"understood": True, "intent": {"kind": kind, "sign": sign, "amount": said, "keep": keep}, "ops": ops,
            "changes": changes, "kept": kept, "warnings": warnings, "values": new, "evidence": EVIDENCE}
