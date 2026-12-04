"""Published fastener dimensions, with no CAD kernel behind them: ISO 273 clearance holes, ISO 261 coarse pitches, screw
heads, nuts and heat-set inserts. form/parts.py (geometry) and form/calc/fasteners.py (sizing from loads) read the same
tables here.
"""
from __future__ import annotations

import re

# ---- published dimensions ----------------------------------------------------------------------------------
# ISO 273 clearance holes (close / normal ["medium"] / loose), mm.
ISO_273 = "ISO 273 clearance holes for bolts and screws"
CLEARANCE = {
    "M2": (2.2, 2.4, 2.6), "M2.5": (2.7, 2.9, 3.1), "M3": (3.2, 3.4, 3.6), "M4": (4.3, 4.5, 4.8),
    "M5": (5.3, 5.5, 5.8), "M6": (6.4, 6.6, 7.0), "M8": (8.4, 9.0, 10.0), "M10": (10.5, 11.0, 12.0),
    "M12": (13.0, 13.5, 14.5), "M14": (15.0, 15.5, 16.5), "M16": (17.0, 17.5, 18.5), "M18": (19.0, 20.0, 21.0),
    "M20": (21.0, 22.0, 24.0),
}
# ISO 261 metric threads: the coarse pitch, and the fine pitches the standard lists for each size, mm.
ISO_261 = "ISO 261 ISO general purpose metric screw threads (coarse and fine pitch series)"
PITCH = {"M2": 0.4, "M2.5": 0.45, "M3": 0.5, "M4": 0.7, "M5": 0.8, "M6": 1.0, "M8": 1.25, "M10": 1.5, "M12": 1.75,
         "M14": 2.0, "M16": 2.0, "M18": 2.5, "M20": 2.5}
FINE_PITCHES = {"M2": (0.25,), "M2.5": (0.35,), "M3": (0.35,), "M4": (0.5,), "M5": (0.5,), "M6": (0.75,),
                "M8": (1.0, 0.75), "M10": (1.25, 1.0, 0.75), "M12": (1.5, 1.25, 1.0), "M14": (1.5, 1.25, 1.0),
                "M16": (1.5, 1.0), "M18": (2.0, 1.5, 1.0), "M20": (2.0, 1.5, 1.0)}
# Tap drills for the coarse threads M2..M6 (soft = aluminium/brass/plastic, hard = steel), mm. Same values as
# bd_warehouse 0.4.0 data/tap_hole_sizes.csv. Every other size and every fine pitch: D - P, the usual tap-drill rule.
TAP_SOURCE = "tap drill for ISO coarse threads (bd_warehouse tap_hole_sizes, Soft/Hard)"
TAP_RULE = "tap drill = D - P (the usual rule for a cut metric thread, about 77 % thread engagement)"
TAP_DRILL = {"M2": (1.6, 1.75), "M2.5": (2.05, 2.2), "M3": (2.5, 2.7), "M4": (3.3, 3.5), "M5": (4.2, 4.5), "M6": (5.0, 5.4)}
NOT_METRIC = ("Only ISO metric threads (M2 to M20, coarse or an ISO 261 fine pitch) are in these tables. Imperial "
              "(UNC, UNF, #6-32, 1/4-20) and pipe threads (NPT, BSP, G) are not supported: they are refused rather than "
              "mapped to a metric size. Use a plain hole with its diameter (d=...) from the thread's own chart.")
# Screw heads (diameter, height), mm. Same values as bd_warehouse 0.4.0's tables.
HEADS = {
    "socket": ("ISO 4762 socket head cap screw (dk, k)", {
        "M2": (3.98, 2.0), "M2.5": (4.68, 2.5), "M3": (5.68, 3.0), "M4": (7.22, 4.0), "M5": (8.72, 5.0), "M6": (10.22, 6.0)}),
    "pan": ("ISO 14583 pan head screw (dk, k)", {
        "M2": (4.0, 1.6), "M2.5": (5.0, 2.1), "M3": (5.6, 2.4), "M4": (8.0, 3.1), "M5": (9.5, 3.7), "M6": (12.0, 4.6)}),
    "countersunk": ("ISO 10642 countersunk socket screw (dk actual, k), 90 degrees", {
        "M3": (5.64, 1.7), "M4": (7.51, 2.3), "M5": (9.41, 2.8), "M6": (11.3, 3.3)}),
}
# Nuts: (width across flats s, thickness m), mm.
NUTS = {
    "hex": ("ISO 4032 hex nut (s, m)", {
        "M2": (4.0, 1.6), "M2.5": (5.0, 2.0), "M3": (5.5, 2.4), "M4": (7.0, 3.2), "M5": (8.0, 4.7), "M6": (10.0, 5.2)}),
    "square": ("DIN 562 thin square nut (s, m)", {
        "M2": (4.0, 1.2), "M2.5": (5.0, 1.6), "M3": (5.5, 1.8), "M4": (7.0, 2.2), "M5": (8.0, 2.7), "M6": (10.0, 3.2)}),
}
# Brass heat-set inserts, CNC Kitchen standard and short versions, from the product pages at cnckitchen.store
# (e.g. /products/heat-set-insert-m3-x-5-7-100-pieces): (insert outer diameter, length, recommended hole
# diameter, minimum wall around the hole), mm. The hole diameter is the published one; it is not an FDM guess.
INSERT_SOURCE = "CNC Kitchen heat-set insert datasheet (cnckitchen.store), recommended hole"
INSERTS = {
    "M2": (3.6, 3.0, 3.2, 1.3), "M2.5": (4.6, 4.0, 4.0, 1.6), "M3": (4.6, 5.7, 4.0, 1.6), "M3-short": (4.6, 3.0, 4.0, 1.6),
    "M4": (6.3, 8.1, 5.7, 2.1), "M4-short": (6.3, 4.0, 5.7, 2.1), "M5": (7.1, 9.5, 6.5, 2.6), "M5-short": (7.1, 5.8, 6.5, 2.6),
}


def _thread_err(message: str, hint: str):
    from .recipes.base import RecipeError
    return RecipeError(message, "", hint)


def thread(size, pitch_ok: bool = True) -> tuple[str, float, float, str]:
    """A metric thread named as "M6", "m6", "6", "M6x0.75", "M6×0.75" or "M6-1.0" -> (name, major diameter, pitch,
    "coarse" | "fine"). A suffix that is an ISO 261 pitch of that size is the pitch; a bigger number (over 3.5 mm) is a
    length ("M3x10") and is ignored. A pitch ISO 261 does not list for the size is refused, never rounded to the coarse
    one. pitch_ok=False: a fine pitch is refused too (for a part made only in the coarse thread, such as an insert).
    Imperial and pipe threads are refused with what to do instead."""
    raw = str(size).strip()
    up = raw.upper().replace(" ", "").replace("×", "X")
    if (any(w in up for w in ("UNC", "UNF", "UNEF", "NPT", "BSP", "#", "/", '"')) or re.fullmatch(r"G\d.*", up)
            or (not up.startswith("M") and "-" in up)):          # 10-24, 1/4-20, #6-32, 1/8 NPT, G1/4
        raise _thread_err(f"“{raw}” is not an ISO metric thread", NOT_METRIC)
    body = up[1:] if up.startswith("M") else up
    head, _, suffix = body.replace("-", "X").partition("X")
    try:
        d = float(head)
    except ValueError:
        raise _thread_err(f"Unknown screw size “{raw}”", "Use a metric size such as M3, M6 or M6x0.75. " + NOT_METRIC) from None
    name = "M" + (f"{d:g}")
    coarse = PITCH.get(name)
    fine = FINE_PITCHES.get(name, ())
    if suffix:
        try:
            p = float(suffix)
        except ValueError:
            raise _thread_err(f"Unknown screw size “{raw}”", "Write a pitch as M6x0.75.") from None
        if p > 3.5:                                  # a length, as in "M3x10"
            return name, d, coarse or 0.0, "coarse"
        if coarse is not None and abs(p - coarse) < 1e-9:
            return name, d, coarse, "coarse"
        if any(abs(p - f) < 1e-9 for f in fine):
            if not pitch_ok:
                raise _thread_err(f"{raw} is a fine thread; this part is made only in the coarse thread {name}x{coarse:g}",
                                  f"Use {name} (pitch {coarse:g} mm), or a tapped hole for {raw}.")
            return name, d, p, "fine"
        known = ([f"{coarse:g} (coarse)"] if coarse else []) + [f"{f:g}" for f in fine]
        raise _thread_err(f"{raw}: pitch {p:g} mm is not an ISO 261 pitch for {name}",
                          (f"Pitches for {name}: " + ", ".join(known) + " mm.") if known else NOT_METRIC)
    return name, d, coarse or 0.0, "coarse"


def tap_drill(size, material: str = "soft") -> tuple[float, float, str, str]:
    """(tap drill diameter, pitch, thread name as given e.g. "M6x0.75", source) for an ISO metric thread. Coarse M2..M6
    from the published table (soft or hard); every other size and every fine pitch by D - P."""
    if material not in ("soft", "hard"):
        raise _thread_err(f"Unknown tap material “{material}”", "Use soft (aluminium, brass, plastic) or hard (steel).")
    name, d, p, series = thread(size)
    if not p:
        raise _thread_err(f"No ISO 261 pitch for {name} in the table", "Use M2 to M20, or give the pitch (M24x3).")
    label = name if series == "coarse" else f"{name}x{p:g}"
    if series == "coarse" and name in TAP_DRILL:
        return TAP_DRILL[name][0 if material == "soft" else 1], p, label, TAP_SOURCE
    return round(d - p, 3), p, label, TAP_RULE
