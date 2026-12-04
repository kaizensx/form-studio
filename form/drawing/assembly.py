"""Assembly drawings: an assembly sheet with item references and a parts list, then one detail sheet per part.

    raw = collect([{"id": "lid", "label": "Lid", "material": "PETG", "shape": placed_solid, "own": solid}, ...])  # OCCT
    out = make_sheets(raw, {"title": "Gearbox", "number": "GB-1"}, sheet="A3")                                # pure
    files = write(out, out_dir, "GB-1")                                    # SVG and PDF per sheet, one PDF of all

What the sheets carry:

- Sheet 1, the assembly (ISO 7200 title block, type "Assembly drawing"): the front, top and right views without
  hidden lines, a full section A-A through the middle of the assembly with each part hatched at its own angle and
  spacing (ISO 128-50), an isometric; only the overall sizes and the interface sizes (diameters whose faces reach
  the outside of the assembly: shaft ends, spigots, mounting holes on its end faces); an item reference balloon per
  item (ISO 6433: a circle with the item number, a leader ending in a dot on the part, balloons kept in the order of
  their parts round the view so leaders do not cross), and the parts list above the title block (ISO 7573: item,
  quantity, part name, material; numbered from the bottom up, header at the bottom).
- Items: parts with the same shape (volume and box) and the same name stem ("Planet 1", "Planet 2") are one item
  with a quantity; the first one in the assembly is ballooned.
- Sheet 2 on: each item's own detail drawing (form/drawing.make: views, section, every dimension it carries, the
  scale search and its dropped list), numbered N/M in the title block, with the item number.
- The material column is what the design declares for the part; empty when it declares none (never a default).
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np

from . import scene as S
from . import sheet as SH
from . import standards as STD

VERSION = 6              # what an assembly drawing is made of; part of its cache key
PREF_MM = 200.0          # an assembly's largest extent on paper at the scale that suits it (at most 1:1)
_UP = {"A4": "A3", "A3": "A2", "A2": "A1", "A1": "A0", "ANSI A": "ANSI B", "ANSI B": "ANSI C", "ANSI C": "ANSI D",
       "ANSI D": "ANSI E"}
BALLOON_R = 4.5          # mm on the sheet: a circle about twice the item number's height (ISO 6433)
BALLOON_TEXT = 5.0
ROW_H = 5.5              # parts list row height
BOM_COLS = (("item", "Item", 12.0), ("qty", "Qty", 11.0), ("name", "Part name", 67.0), ("material", "Material", 34.0),
            ("standard", "Standard / designation", 56.0))
PAD = 16.0               # room kept round each view of the assembly sheet for the balloons
HATCH = ((45.0, 2.5), (135.0, 2.5), (45.0, 4.0), (135.0, 4.0), (60.0, 3.0), (120.0, 3.0))


# ── what a part is: bought or made, and its designation ──────────────────────────────────────────────────────

_STD_RE = re.compile(r"\b(ISO|DIN|EN|ASME|ANSI|JIS)\s?(\d{2,5})(?:[-‑](\d+))?\b")
_BEARING_RE = re.compile(r"\b((?:6|16|61|62|63)\d{2,3}(?:-2Z|-2RS1?|-2RSH|-Z|-RS)?)\b")
_NEMA_RE = re.compile(r"\bNEMA\s?\d+\b")
_METRIC_RE = re.compile(r"\bM\d+(?:[.,]\d+)?\b")
_FAMILIES = (                                    # (word in the label, family, standard when none is written)
    (re.compile(r"\bbearing\b", re.I), "bearing", "ISO 15"),
    (re.compile(r"\bdowel|\bparallel pin", re.I), "dowel", "ISO 8734"),
    (re.compile(r"\bo-?ring\b", re.I), "oring", "ISO 3601"),
    (re.compile(r"\b(parallel )?key\b(?! ?way)", re.I), "key", "DIN 6885"),
    (re.compile(r"\b(cap |socket |set )?screw\b|\bbolt\b", re.I), "screw", ""),
    (re.compile(r"\bnut\b", re.I), "nut", ""),
    (re.compile(r"\bwasher\b", re.I), "washer", ""),
    (re.compile(r"\bcirclip|retaining ring\b", re.I), "circlip", "DIN 471"),
    (re.compile(r"\b(stepper |servo |gear)?motor\b", re.I), "motor", ""),
)
# drawn whole when the cutting plane runs along them (ISO 128-50: shafts, pins, keys, bolts, nuts are not sectioned
# lengthwise); a made screw (a lead screw) is a shaft here
UNCUT = ("shaft", "dowel", "key", "screw", "nut")


def classify(label: str, note: str = "", feature_label: str = "", declared: str = "", material: str = "") -> dict:
    """{"bought", "family", "standard", "designation", "from"}: what the design's own words say a part is. The
    part's label names what it is; the label of the feature that made it only adds the standard and the size (a
    made part's feature often names what it holds: "O-ring groove", "bearing seat"), and the assembly note says how
    it is fitted, not what it is, so it is not read. A bearing is bought only with a bearing number; a screw or nut
    the design gives a material and no standard or metric size (a lead screw, its bronze nut) is made; a label that
    names a standard (DIN 705 collar) or a NEMA motor frame is bought; Part(standard=...) says it outright."""
    if declared:
        return {"bought": True, "family": "", "standard": declared, "designation": declared, "from": "declared"}
    text = label or ""
    fam = next(((f, s) for rx, f, s in _FAMILIES if rx.search(text)), None)
    m_std = _STD_RE.search(text)
    if fam is None:
        if m_std:                                         # "Spindle collar DIN 705 8": a standard part by name
            std = f"{m_std.group(1)} {m_std.group(2)}" + (f"-{m_std.group(3)}" if m_std.group(3) else "")
            rest = text[m_std.end():].strip()
            return {"bought": True, "family": "standard", "standard": std,
                    "designation": " ".join(x for x in (std, rest.split()[0] if rest else "") if x), "from": "label"}
    else:
        family, std0 = fam
        made = ((family == "bearing" and not (_BEARING_RE.search(text) or _BEARING_RE.search(feature_label or "")))
                or (family == "key" and re.search(r"keyway|key seat", text, re.I))
                or (family in ("screw", "nut") and material and not (m_std or _METRIC_RE.search(text))))
        if made:                                          # "Bearing cap", "Lead screw Tr16x4" in 4140
            if family == "screw" and not re.search(r"\bnut\b", text, re.I):
                return {"bought": False, "family": "shaft", "standard": "", "designation": "", "from": "label"}
        elif family == "motor":
            n = _NEMA_RE.search(text) or _NEMA_RE.search(feature_label or "")
            return {"bought": True, "family": "motor", "standard": n.group(0) if n else "",
                    "designation": (n.group(0) + " frame") if n else "", "from": "label"}
        else:
            m = m_std or _STD_RE.search(feature_label or "")
            standard = f"{m.group(1)} {m.group(2)}" + (f"-{m.group(3)}" if m.group(3) else "") if m else std0
            if family == "bearing":
                b = _BEARING_RE.search(text) or _BEARING_RE.search(feature_label or "")
                desig = b.group(1) if b else ""
            else:
                size = re.search(r"\b(M\d+(?:[.,]\d+)?(?:\s?[x×]\s?\d+(?:[.,]\d+)?)?|\d+(?:[.,]\d+)?\s?[x×]\s?\d+"
                                 r"(?:[.,]\d+)?(?:\s?[x×]\s?\d+(?:[.,]\d+)?)?|0\d\d)\b", text) or \
                    re.search(r"\b(\d+(?:[.,]\d+)?\s?[x×]\s?\d+(?:[.,]\d+)?(?:\s?[x×]\s?\d+(?:[.,]\d+)?)?|0\d\d)\b",
                              feature_label or "")
                desig = re.sub(r"\s?[x×]\s?", "×", size.group(1)) if size else ""
            order = (desig, standard) if family == "bearing" else (standard, desig)   # "6201-2Z ISO 15", "ISO 8734 5×20"
            return {"bought": True, "family": family, "standard": standard,
                    "designation": " ".join(x for x in order if x), "from": "label"}
    if re.search(r"\bshaft\b", text, re.I) and not re.search(r"carrier|housing", text, re.I):
        return {"bought": False, "family": "shaft", "standard": "", "designation": "", "from": "label"}
    return {"bought": False, "family": "", "standard": "", "designation": "", "from": ""}


def base_name(labels: list) -> str:
    """The name of an item of equal parts: their labels without the instance number ("Stage 1 planet 2" -> "Stage 1
    planet"), else the words they share at the end ("Lower spindle bearing 608-2Z", "Left trunnion bearing 608-2Z"
    -> "Bearing 608-2Z")."""
    labels = [x for x in labels if x]
    if not labels:
        return ""
    if len(set(labels)) == 1:                 # one name ("Parallel key 4 x 4 x 18"): kept whole, numbers and all
        return labels[0]
    stems = {_stem(x) for x in labels}
    if len(stems) == 1:
        return stems.pop()
    common = []
    for ws in zip(*[list(reversed(x.split())) for x in labels]):
        if len({w.lower() for w in ws}) != 1:
            break
        common.append(ws[0])
    if common:
        name = " ".join(reversed(common))
        return name[0].upper() + name[1:]
    return _stem(labels[0])


def material_label(key: str) -> str:
    """A material key as the library names it ("mild_steel" -> "Mild steel"); the key as written when unknown."""
    if not key:
        return ""
    try:
        from .. import materials
        info = materials.info(key) or {}
        if info.get("label"):
            return info["label"]
    except Exception:                                      # noqa: BLE001
        pass
    if re.fullmatch(r"[a-z0-9_]+", key):
        return key.replace("_", " ").capitalize()
    return key


# ── OCCT side: views, sections and anchors of the assembly and its parts ─────────────────────────────────────

def _cut_loops(solid, origin, normal, right) -> list:
    """The faces of the solid lying in the cutting plane, as 2D loops of the section view (no projection)."""
    return _cut(solid, origin, normal, right)[1]


def _cut(solid, origin, normal, right):
    """(the part behind the cutting plane or None when the plane misses it and it lies in front, its cut faces as
    loops). A part wholly behind the plane comes back whole, without loops."""
    from build123d import Box, Plane, Pos, Vector
    from . import views as V
    o, n = Vector(*origin), Vector(*normal).normalized()
    bb = V._bbox(solid.wrapped)
    big = 4 * max(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2], 1.0)
    pl = Plane(origin=o, z_dir=n, x_dir=Vector(*right))
    # only a solid the plane crosses is cut
    lo = min((Vector(*c) - o).dot(n) for c in ((x, y, z) for x in (bb[0], bb[3]) for y in (bb[1], bb[4])
                                                for z in (bb[2], bb[5])))
    hi = max((Vector(*c) - o).dot(n) for c in ((x, y, z) for x in (bb[0], bb[3]) for y in (bb[1], bb[4])
                                                for z in (bb[2], bb[5])))
    if lo > 0:                       # wholly on the viewer's side: taken away with the half in front
        return None, []
    if hi < 0:                       # wholly behind the plane: seen whole
        return solid, []
    try:
        cut = solid & (pl * Pos(0, 0, -big / 2) * Box(big, big, big))
    except Exception:  # noqa: BLE001  (a boolean that fails leaves the part whole and unhatched)
        return solid, []
    if isinstance(cut, list):
        cut = cut[0] if cut else None
    if cut is None:
        return None, []
    view = (tuple(normal), tuple(right))
    loops = []
    for f in cut.faces():
        try:
            fn, c = f.normal_at(), f.center()
        except Exception:  # noqa: BLE001
            continue
        if f.geom_type.name != "PLANE" or abs(fn.dot(n) - 1) > 1e-6 or abs((c - o).dot(n)) > 1e-6:
            continue
        for wire in [f.outer_wire(), *f.inner_wires()]:
            pts = [V.to2d(tuple(p), view) for p in V._wire_points(wire)]
            loops.append([[round(a, 4), round(b, 4)] for a, b in pts])
    return cut, loops


def _lengthwise(solid, normal) -> bool:
    """Does the cutting plane run along the part: its longest extent lies in the plane (a shaft cut along its axis),
    not across it (a pin cut through)?"""
    b = solid.bounding_box()
    ext = [b.size.X, b.size.Y, b.size.Z]
    k = max(range(3), key=lambda i: ext[i])
    return abs(float(normal[k])) < 1e-6


def _plane(m: dict) -> dict:
    """Section A-A of an assembly: the plane through the middle of its box, seen from the front."""
    bb = m["bbox"]
    y = (bb[1] + bb[4]) / 2
    return {"id": "A", "origin": [0.0, round(y, 5), 0.0], "normal": [0.0, -1.0, 0.0], "right": [1.0, 0.0, 0.0]}


def detail_raw(solid, face_features=None) -> dict:
    """What form.drawing.make needs for one part: four views, a section through its bores, its measurements (each
    face with the feature that made it, when known: what binds a parameter to its size)."""
    from . import auto_section
    from . import views as V
    try:
        m = V.measure(solid, face_features if face_features and len(face_features) == len(solid.faces()) else None)
    except Exception:  # noqa: BLE001
        m = V.measure(solid)
    secs = []
    for s in auto_section(m):
        try:
            sec = V.section(solid, s["origin"], s["normal"], s["right"])
        except (TypeError, ValueError, AttributeError):   # the plane misses the solid: no section
            continue
        sec["id"] = s["id"]
        secs.append(sec)
    return {"views": {v: V.project(solid, v, hidden=(v != "iso")) for v in ("front", "top", "right", "iso")},
            "sections": secs, "measure": m}


def collect(parts: list, details: bool = True) -> dict:
    """The kernel's part of an assembly drawing. parts: [{"id", "label", "material", "shape" (where it sits in the
    assembly), "own" (the part by itself, for its detail sheet; default the shape)}]."""
    import time
    from build123d import Compound
    from . import views as V
    t0 = time.perf_counter()
    timing = {}
    shapes = [p["shape"] for p in parts]
    whole = Compound(children=list(shapes)) if len(shapes) > 1 else shapes[0]
    ffs = [f for p in parts for f in (p.get("face_features") or [])]
    try:                                  # each face with the feature that made it: interface sizes bind by it
        m = V.measure(whole, ffs if len(ffs) == len(whole.faces()) else None)
    except Exception:  # noqa: BLE001
        m = V.measure(whole)
    pl = _plane(m)
    view_sec = (tuple(pl["normal"]), tuple(pl["right"]))
    kinds = [classify(str(p.get("label") or ""), str(p.get("note") or ""), str(p.get("feature_label") or ""),
                      str(p.get("standard") or ""), str(p.get("material") or "")) for p in parts]
    # the section: each part cut by itself, so that shafts, pins, keys and bolts the plane runs along stay whole
    # and unhatched (ISO 128-50), and every cut part's faces in the plane are hatched by themselves
    shown, cuts = [], []
    for p, k in zip(parts, kinds):
        s = p["shape"]
        if k["family"] in UNCUT and _lengthwise(s, pl["normal"]):
            c, loops = _cut(s, pl["origin"], pl["normal"], pl["right"])
            if c is not None and loops:           # the plane runs through it: drawn whole, not sectioned
                shown.append(s)
                cuts.append(([], True))
                continue
            if c is not None:
                shown.append(c)
            cuts.append(([], False))
            continue
        c, loops = _cut(s, pl["origin"], pl["normal"], pl["right"])
        if c is not None:
            shown.append(c)
        cuts.append((loops, False))
    timing["cut_s"] = round(time.perf_counter() - t0, 2)
    t1 = time.perf_counter()
    sec = V.project(Compound(children=shown) if len(shown) > 1 else shown[0], view_sec, hidden=False) if shown else \
        {"edges": [], "box": [0, 0, 0, 0]}
    sec.update(id="A", plane={"origin": pl["origin"], "normal": pl["normal"], "right": pl["right"]},
               cut_loops=[])                     # each part is hatched by itself (make_sheets)
    timing["section_s"] = round(time.perf_counter() - t1, 2)
    out_parts = []
    t1 = time.perf_counter()
    for p, k, (loops, whole_in_section) in zip(parts, kinds, cuts):
        s = p["shape"]
        b = s.bounding_box()
        c = ((b.min.X + b.max.X) / 2, (b.min.Y + b.max.Y) / 2, (b.min.Z + b.max.Z) / 2)
        own = p.get("own") or s
        ob = own.bounding_box()
        row = {"id": str(p.get("id") or ""), "label": str(p.get("label") or ""), "material": str(p.get("material") or ""),
               "feature_label": str(p.get("feature_label") or ""), "note": str(p.get("note") or ""),
               "standard": str(p.get("standard") or ""), "kind": k,
               "volume": round(float(own.volume), 3),
               "size": sorted([round(ob.size.X, 2), round(ob.size.Y, 2), round(ob.size.Z, 2)]),
               "anchors": {v: list(V.to2d(c, v)) for v in ("front", "top", "right")},
               "loops": loops, "uncut": whole_in_section}
        row["anchors"]["section_A"] = _inside(row["loops"]) or list(V.to2d(c, view_sec))
        row["in_section"] = bool(row["loops"]) or whole_in_section
        out_parts.append(row)
    timing["anchors_s"] = round(time.perf_counter() - t1, 2)
    t1 = time.perf_counter()
    views = {v: V.project(whole, v, hidden=False) for v in ("front", "top", "right", "iso")}
    timing["views_s"] = round(time.perf_counter() - t1, 2)
    if details:
        t1 = time.perf_counter()
        seen = {}
        for row, p in zip(out_parts, parts):
            sig = (_stem(row["label"]), round(row["volume"], 1), tuple(row["size"]))
            if row["kind"]["bought"]:             # a bought part has no detail sheet: its standard is its drawing
                continue
            if sig in seen:                       # equal parts share one sheet: drawn once
                row["raw"] = seen[sig]
                continue
            row["raw"] = seen[sig] = detail_raw(p.get("own") or p["shape"], p.get("face_features"))
            row["features"] = sorted({f for f in p.get("face_features") or [] if f})
        timing["details_s"] = round(time.perf_counter() - t1, 2)
    timing["total_s"] = round(time.perf_counter() - t0, 2)
    return {"assembly": {"views": views, "sections": [sec], "measure": m}, "parts": out_parts, "timing": timing}


def _point_in(pt, loops) -> bool:
    x, y = pt
    inside = False
    for L in loops:
        n = len(L)
        for i in range(n):
            (x0, y0), (x1, y1) = L[i], L[(i + 1) % n]
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                inside = not inside
    return inside


def _inside(loops) -> list | None:
    """A point well inside the cut faces (even-odd over every loop): the deepest of a grid over the largest loop."""
    if not loops:
        return None
    big = max(loops, key=lambda L: _area(L))
    P = np.asarray(big, float)
    x0, y0 = P.min(axis=0)
    x1, y1 = P.max(axis=0)
    segs = [(np.asarray(L[i], float), np.asarray(L[(i + 1) % len(L)], float)) for L in loops for i in range(len(L))]
    best, bd = None, -1.0
    for i in range(1, 16):
        for j in range(1, 16):
            q = (x0 + (x1 - x0) * i / 16, y0 + (y1 - y0) * j / 16)
            if not _point_in(q, loops):
                continue
            d = min(_seg_d(np.asarray(q), a, b) for a, b in segs)
            if d > bd:
                best, bd = q, d
    return [round(best[0], 4), round(best[1], 4)] if best else None


def _seg_d(p, a, b) -> float:
    ab = b - a
    t = 0.0 if float(ab @ ab) < 1e-12 else min(1.0, max(0.0, float((p - a) @ ab) / float(ab @ ab)))
    return float(np.linalg.norm(p - (a + ab * t)))


def _area(L) -> float:
    return abs(sum(L[i][0] * L[(i + 1) % len(L)][1] - L[(i + 1) % len(L)][0] * L[i][1] for i in range(len(L)))) / 2


# ── items: equal parts counted once ────────────────────────────────────────────────────────────────────────────

def _stem(label: str) -> str:
    return re.sub(r"[\s_\-#]*\d+$", "", label.strip()) or label.strip()


def _kind(p: dict) -> dict:
    return p.get("kind") or classify(p.get("label") or "", p.get("note") or "", p.get("feature_label") or "",
                                     p.get("standard") or "", p.get("material") or "")


def items(parts: list) -> list:
    """Parts grouped into items: same volume (0.1 %) and same box (0.05 mm), and either the same name stem or the
    same bought-part designation (four 608-2Z bearings with four names are one item). Item numbers follow the order
    of the parts' first appearance. The name is the assembly()'s part name (the stem the equal parts share), else the
    label of the feature that made the part, else its id; the standard column is the bought part's designation."""
    out = []
    for i, p in enumerate(parts):
        stem = _stem(p.get("label") or "")
        k = _kind(p)
        for it in out:
            q = it["_first"]
            same_shape = (abs(q["volume"] - p["volume"]) <= 1e-3 * max(q["volume"], 1e-9)
                          and all(abs(a - b) <= 0.05 for a, b in zip(q["size"], p["size"])))
            # equal shapes are one item when they share a name stem or a bought designation; made parts with
            # different names stay apart (a left and a right part have equal volume and box but are mirror images)
            same_name = (it["_stem"] == stem
                         or (k["bought"] and it["_kind"]["bought"] and k["designation"]
                             and k["designation"] == it["_kind"]["designation"]))
            if same_shape and same_name:
                it["parts"].append(p["id"] or str(i))
                it["_labels"].append(p.get("label") or "")
                it["qty"] += 1
                break
        else:
            out.append({"item": len(out) + 1, "qty": 1, "material": material_label(p.get("material") or ""),
                        "standard": k["designation"] if k["bought"] else "", "bought": k["bought"],
                        "parts": [p["id"] or str(i)], "_stem": stem, "_first": p, "_index": i, "_kind": k,
                        "_labels": [p.get("label") or ""], "_fallback": (p.get("feature_label") or p.get("id")
                                                                          or f"Part {len(out) + 1}")})
    for it in out:
        name = base_name(it["_labels"])
        if not name or re.fullmatch(r"(?i)(part|solid|body)\s*\d*", name):     # a generic name: the feature's
            name = it["_first"].get("feature_label") or name or it["_fallback"]
        it["name"] = name
    return out


# ── the assembly sheet ─────────────────────────────────────────────────────────────────────────────────────────

def interface_plan(cands: list, m: dict, params: list | None = None, values: dict | None = None) -> list:
    """What an assembly sheet dimensions: the overall sizes, and the interface sizes. When the design declares
    interface parameters (Param group "interface": a mounting hole, a bolt circle, a shaft, a spigot), the interface
    sizes are the ones those parameters are bound to, by the faces their features made (dims.bind), and nothing else:
    a tapped hole for the bearing cap's own screws is no interface. Without any, the diameters whose faces reach the
    outside of the assembly's box along their axis."""
    from . import dims as D
    bb = m["bbox"]
    out = [{**c, "param": None, "binding": "model"} for c in cands if c["id"].startswith("ext_")]
    iface = [q for q in params or [] if q.get("group") == "interface" and not D.lifted(q)]
    if iface:
        by = {c["id"]: c for c in cands}
        for r in D.bind(iface, values or {}, cands):
            c = by.get(r.get("candidate") or "")
            if c is None or c["id"].startswith("ext_") or c["kind"] not in ("diameter", "linear", "pitch"):
                continue
            if c["kind"] == "linear" and not c.get("features"):
                continue
            out.append({**c, "param": r["param"], "binding": r["status"], "label": r["label"], "interface": True})
        return out
    for c in cands:
        if c["id"].startswith("ext_"):
            continue
        if c["kind"] != "diameter":
            continue
        k = "xyz".index(c["axis"])
        lo, hi = bb[k], bb[k + 3]
        reach = [cy for cy in c["cyls"] if min(abs(cy["along"][0] - lo), abs(cy["along"][1] - hi)) < 0.5]
        if reach:
            out.append({**c, "cyls": reach, "count": len(reach), "param": None, "binding": "model",
                        "interface": True})
    return out


def bom_table(frame, rows: list) -> dict:
    """The parts list (ISO 7573) above the title block: header at the bottom, item 1 next to it, upward."""
    W = sum(w for _k, _h, w in BOM_COLS)
    x0, y0 = frame[2] - W, frame[1] + 44.0
    kids = []
    lines = [([h for _k, h, _w in BOM_COLS], True)] + [
        ([str(r["item"]), str(r["qty"]), r["name"], r["material"], r.get("standard") or ""], False) for r in rows]
    for k, (cells, head) in enumerate(lines):
        yb = y0 + k * ROW_H
        kids.append(S.polyline([(x0, yb), (x0 + W, yb), (x0 + W, yb + ROW_H), (x0, yb + ROW_H)],
                               "frame" if head else "thin", closed=True))
        cx = x0
        for (key, _h, w), val in zip(BOM_COLS, cells):
            if cx > x0:
                kids.append(S.line((cx, yb), (cx, yb + ROW_H), "thin"))
            size = 2.5 if not head else 2.5
            while S.text_width(val, size) > w - 2.4 and size > 1.6:
                size -= 0.2
            while val and S.text_width(val, size) > w - 2.4:
                val = val[:-2] + "…"
            anchor, tx = ("middle", cx + w / 2) if key in ("item", "qty") else ("start", cx + 1.5)
            kids.append(S.text((tx, yb + (ROW_H - size) / 2), val, size, anchor, layer="title"))
            cx += w
    return S.group("parts_list", kids, "parts_list", {"standard": "ISO 7573",
                                                      "rows": [{k: r[k] for k in ("item", "qty", "name", "material", "standard", "bought", "parts")}
                                                               for r in rows]})


def _perimeter(box, d):
    x0, y0, x1, y1 = box[0] - d, box[1] - d, box[2] + d, box[3] + d
    return (x0, y0, x1, y1), 2 * (x1 - x0) + 2 * (y1 - y0)


def _at(rect, t):
    """Point at arc length t round the rectangle, clockwise from the top left corner."""
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    t %= 2 * (w + h)
    if t < w:
        return (x0 + t, y1)
    t -= w
    if t < h:
        return (x1, y1 - t)
    t -= h
    if t < w:
        return (x1 - t, y0)
    return (x0, y0 + t - w)


def _t_of(rect, ang):
    """Arc length of the ray from the rectangle's centre at angle ang where it meets the rectangle."""
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    u = (math.cos(ang), math.sin(ang))
    k = min((x1 - cx) / abs(u[0]) if abs(u[0]) > 1e-9 else 1e18, (y1 - cy) / abs(u[1]) if abs(u[1]) > 1e-9 else 1e18)
    p = (cx + u[0] * k, cy + u[1] * k)
    w, h = x1 - x0, y1 - y0
    if abs(p[1] - y1) < 1e-6:
        return p[0] - x0
    if abs(p[0] - x1) < 1e-6:
        return w + (y1 - p[1])
    if abs(p[1] - y0) < 1e-6:
        return w + h + (x1 - p[0])
    return 2 * w + h + (p[1] - y0)


def balloons(view: dict, anchors: list, occupied: list, region, avoid: list) -> list:
    """Item balloons round one view. anchors: [(item, (x, y) on the sheet)]. Balloons keep their anchors' order
    round the view (so leaders do not cross), spaced at least a balloon apart, pushed outward past anything in
    their way. Returns [{"item", "at", "anchor", "nodes"}]."""
    box = view["box"]
    out = []
    if not anchors:
        return out
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    gap = 2 * BALLOON_R + 1.5
    rings = [BALLOON_R + 4.0 + 7.0 * k for k in range(6)]
    rect0, _P0 = _perimeter(box, rings[0])
    order = sorted(((_t_of(rect0, math.atan2(a[1] - cy, a[0] - cx)), it, a) for it, a in anchors), key=lambda r: r[0])
    placed = []

    def free(b):
        if b[0] < region[0] or b[2] > region[2] or b[1] < region[1] or b[3] > region[3]:
            return False
        return not any(S.overlap(b, o, 0.5) for o in list(occupied) + [q["box"] for q in placed] +
                       [o for o in avoid if o is not None])
    for t0, it, a in order:                    # each at its own place round the view, else the nearest free one
        hit = None
        for ring in rings:
            rect, P = _perimeter(box, ring)
            t = t0 / _P0 * P
            for k in range(0, 40):
                dt = (k + 1) // 2 * gap * (1 if k % 2 else -1)
                c = _at(rect, t + dt)
                b = [c[0] - BALLOON_R, c[1] - BALLOON_R, c[0] + BALLOON_R, c[1] + BALLOON_R]
                if free(b):
                    hit = {"item": it, "at": c, "anchor": a, "box": b}
                    break
            if hit:
                break
        if hit:
            placed.append(hit)
    uncross(placed)
    for q in placed:
        c, a = q["at"], q["anchor"]
        out.append({"item": q["item"], "at": [S.r(c[0]), S.r(c[1])], "anchor": [S.r(a[0]), S.r(a[1])],
                    "nodes": _balloon_nodes(q), "box": q["box"]})
    return out


def _balloon_nodes(q) -> list:
    c, a = q["at"], q["anchor"]
    edge, _a = _leader(q)
    return [S.circle(c, BALLOON_R, "thin"), S.line(edge, a, "thin"), S.circle(a, 0.6, "thin", fill=True),
            S.text((c[0], c[1]), str(q["item"]), BALLOON_TEXT, "middle", "middle", layer="text")]


def _leader(q) -> tuple:
    c, a = q["at"], q["anchor"]
    dx, dy = a[0] - c[0], a[1] - c[1]
    L = math.hypot(dx, dy) or 1.0
    return (c[0] + dx / L * BALLOON_R, c[1] + dy / L * BALLOON_R), tuple(a)


def crosses(p1, p2, q1, q2) -> bool:
    """Do two segments cross (a shared end does not count)?"""
    def o(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2, d3, d4 = o(q1, q2, p1), o(q1, q2, p2), o(p1, p2, q1), o(p1, p2, q2)
    return d1 * d2 < -1e-9 and d3 * d4 < -1e-9


def uncross(placed: list, rounds: int = 200) -> int:
    """Swap the places of two balloons whose leaders cross until none do. Each swap shortens the two leaders'
    total length (the triangle inequality), so it ends; the places themselves were all free, so a swap keeps every
    balloon clear of everything else. Returns the swaps made."""
    n = 0
    for _ in range(rounds):
        hit = None
        for i in range(len(placed)):
            for j in range(i + 1, len(placed)):
                if crosses(*_leader(placed[i]), *_leader(placed[j])):
                    hit = (i, j)
                    break
            if hit:
                break
        if hit is None:
            return n
        i, j = hit
        a, b = placed[i], placed[j]
        a["at"], b["at"] = b["at"], a["at"]
        a["box"], b["box"] = b["box"], a["box"]
        n += 1
    return n


def _sheet_xy(view: dict, xy) -> tuple:
    return (view["origin"][0] + xy[0] * view["scale"], view["origin"][1] + xy[1] * view["scale"])


def assembly_sheet(raw: dict, its: list, title: dict, sheet="A3", projection="first", theme="night", params=None,
                   values=None) -> dict:
    from . import dims as D
    a = raw["assembly"]
    m = a["measure"]
    cands = D.candidates(m)
    plan = interface_plan(cands, m, params, values)
    for d in plan:                                   # the drawing's precision rule (sheet.decimals_for)
        d["_decimals"] = SH.decimals_for(str(title.get("_general", "mK"))[:1].lower())
    ann = {"fits_by_dim": {}, "datum": [], "gdt": [], "surface": [],
           "notes": ([f"General tolerances ISO 2768-{title['_general']}"] if title.get("_general") else [])
           + ["Item references ISO 6433"]}       # an unstated general class is not written as a requirement
    reserve = ROW_H * (len(its) + 1)
    sc = SH.compose(a, plan, ann, title, sheet, projection, theme, details=[], cands=cands, reserve=reserve, pad=PAD,
                    keep_share=0.0)   # an assembly keeps its scale: the interface sizes are the first to go
    va = sc["views_at"]
    frame = sc["frame"]
    region = [frame[0] + 2, frame[1] + 2, frame[2] - 2, frame[3] - 2]
    # what is already on the sheet: every text, the title block and parts list, the views
    occupied = [sc["block"]]
    S.walk({"kind": "group", "children": sc["children"]},
           lambda e, d, p: occupied.append(S.text_box(e, 0.6)) if e["kind"] == "text" else None)
    for g in S.groups({"kind": "group", "role": "", "children": sc["children"]}, "dimension"):     # dimension and extension lines
        for e in g["children"]:
            if e["kind"] == "line":
                occupied.append([min(e["a"][0], e["b"][0]) - 0.5, min(e["a"][1], e["b"][1]) - 0.5,
                                 max(e["a"][0], e["b"][0]) + 0.5, max(e["a"][1], e["b"][1]) + 0.5])
    vboxes = [v["box"] for v in va.values()]
    # hatch each part in the section at its own angle and spacing
    parts = raw["parts"]
    sv = va.get("section_A")
    if sv:
        for k, p in enumerate(parts):
            if not p["loops"]:
                continue
            ang, sp = HATCH[k % len(HATCH)]
            loops = [[_sheet_xy(sv, q) for q in L] for L in p["loops"]]
            sc["children"].append(S.group("hatch", SH.hatch(loops, sp, ang), f"hatch_{p['id'] or k}",
                                          {"part": p["id"], "angle": ang, "spacing": sp}))
    # one balloon per item: on the section when the section cuts the part, otherwise on the front view
    by_view = {}
    refs = []
    for it in its:
        members = [parts[i] for i, p in enumerate(parts) if (p["id"] or str(i)) in it["parts"]]
        pick = next((p for p in members if p["in_section"]), members[0])
        vname = "section_A" if (pick["in_section"] and sv) else "front"
        if vname not in va:
            vname = next(iter(va))
        anchor = _sheet_xy(va[vname], pick["anchors"].get(vname) or pick["anchors"]["front"])
        by_view.setdefault(vname, []).append((it["item"], anchor))
        refs.append({"item": it["item"], "part": pick["id"], "view": vname})
    placed = []
    for vname, anchors in by_view.items():
        others = [b for n, b in ((n, v["box"]) for n, v in va.items()) if n != vname]
        bl = balloons(va[vname], anchors, occupied + [q["box"] for q in placed], region, others)
        placed += bl
    if uncross(placed):                         # leaders of balloons round different views may cross too
        for q in placed:
            q["nodes"] = _balloon_nodes(q)
    at = {b["item"]: b for b in placed}
    for r in refs:
        b = at.get(r["item"])
        r["placed"] = b is not None
        if b:
            r.update(at=b["at"], anchor=b["anchor"])
            sc["children"].append(S.group("balloon", b["nodes"], f"balloon_{r['item']}",
                                          {"item": r["item"], "part": r["part"], "view": r["view"]}))
    sc["children"].append(bom_table(frame, its))
    sc["balloons"] = refs
    sc["vboxes"] = vboxes
    return sc


# ── all sheets ─────────────────────────────────────────────────────────────────────────────────────────────────

def make_sheets(raw: dict, title: dict, sheet: str = "A3", projection: str = "first", theme: str = "night",
                details: bool = True, params: list | None = None, values: dict | None = None) -> dict:
    """The assembly sheet and, with details, one detail sheet per item (form.drawing.make). Pure Python. params and
    values: the design's; each part sheet names a size by the parameter whose feature made it (form/drawing/dims.py
    bind: by provenance, never by an equal number), numbers lifted from the code left out. Bought parts get no sheet:
    the parts list gives their designation."""
    from . import dims as D
    from . import make
    its = items(raw["parts"])
    n_sheets = 1 + (sum(1 for it in its if raw["parts"][it["_index"]].get("raw")) if details else 0)
    number = title.get("number") or ""
    t1 = {**title, "type": "Assembly drawing", "sheet": f"1/{n_sheets}"}
    t1["tolerance"] = t1.get("tolerance") or ""
    t1c = {k: v for k, v in t1.items() if not k.startswith("_")}
    asm = assembly_sheet(raw, its, t1c, sheet, projection, theme, params, values)
    # the parts list and the balloons take room beside the views: when the assembly comes out below the scale that
    # suits its size (its largest extent near PREF_MM on paper, at most 1:1), its sheet goes up to two sizes
    # (ISO 5457) and the report says so; the part sheets keep the sheet asked for
    bb = raw["assembly"]["measure"]["bbox"]
    size_mm = max(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2], 1.0)
    pref = next((s for s in STD.SCALES if s[0] <= s[1] and size_mm * s[0] / s[1] <= PREF_MM), STD.SCALES[-1])
    a_sheet, first = sheet, list(asm["scale"])
    cur = sheet
    for _ in range(2):
        if asm["scale"][0] / asm["scale"][1] >= pref[0] / pref[1] - 1e-9:
            break
        cur = _UP.get(cur, "")
        if not cur:
            break
        bigger = assembly_sheet(raw, its, t1c, cur, projection, theme, params, values)
        if bigger["scale"][0] / bigger["scale"][1] > asm["scale"][0] / asm["scale"][1] + 1e-9:
            asm, a_sheet = bigger, cur
    asm["sheet_note"] = (f"assembly sheet on {a_sheet}: with the parts list and balloons beside them the views would "
                         f"be {STD.scale_text(first)} on {sheet}; on {a_sheet} they are {STD.scale_text(asm['scale'])}"
                         if a_sheet != sheet else "")
    asm["title"] = title.get("title", "Assembly")
    sheets = [{"n": 1, "kind": "assembly", "scene": asm, "scale": asm["scale"], "dropped": asm["dropped"], "sheet": asm["name"],
               "unplaced": asm["unplaced"]}]
    bom = [{k: it[k] for k in ("item", "qty", "name", "material", "standard", "bought", "parts")} for it in its]
    if details:
        for it in its:
            p = raw["parts"][it["_index"]]
            if not p.get("raw"):
                continue
            t = {**title, "title": f"{it['name']}", "number": f"{number}-{it['item']:02d}" if number else str(it["item"]),
                 "type": "Detail drawing", "sheet": f"{len(sheets) + 1}/{n_sheets}", "material": it["material"],
                 "mass": ""}
            feats = set(p.get("features") or [])
            own = [q for q in params or [] if q.get("feature") in feats and not D.lifted(q)]
            made = make(p["raw"], own, values or {}, {}, {k: v for k, v in t.items() if not k.startswith("_")}, sheet,
                        projection, theme)
            made["sheet"]["title"] = t["title"]
            sheets.append({"n": len(sheets) + 1, "kind": "part", "item": it["item"], "name": it["name"],
                           "scene": made["sheet"], "scale": made["sheet"]["scale"], "dropped": made["report"]["dropped"],
                           "unplaced": made["report"]["unplaced"], "report": made["report"],
                           "bound": [b["param"] for b in made["report"]["bindings"] if b.get("candidate")]})
            it["sheet"] = sheets[-1]["n"]
    for row, it in zip(bom, its):
        row["sheet"] = it.get("sheet")
    report = {"items": bom, "balloons": asm["balloons"],
              "sheets": [{**{k: s.get(k) for k in ("n", "kind", "item", "name", "scale", "sheet", "dropped", "unplaced",
                                                   "bound")},
                          "dimensions": [{k: g["meta"].get(k) for k in ("candidate", "kind", "param", "text")}
                                         for g in S.groups(s["scene"], "dimension")]}
                         for s in sheets],
              "parts": len(raw["parts"]), "sheet_note": asm.get("sheet_note", ""),
              "standards": ["ISO 7200", "ISO 6433", "ISO 7573", "ISO 128-50", "ISO 5455", "ISO 5457"]}
    return {"sheets": sheets, "bom": bom, "report": report}


def write(made: dict, out_dir, base: str, formats=("svg", "pdf", "png")) -> dict:
    """SVG, PDF and a paper PNG per sheet, and one PDF with every sheet."""
    from . import render
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = []
    papers = []
    for s in made["sheets"]:
        name = f"{base}_sheet{s['n']:02d}"
        row = {"n": s["n"], "kind": s["kind"]}
        if "svg" in formats:
            (out / f"{name}.svg").write_text(render.svg(s["scene"]), encoding="utf-8")
            row["svg"] = str(out / f"{name}.svg")
        paper = render.themed(s["scene"], "paper")
        papers.append(paper)
        if "pdf" in formats or "png" in formats:
            render.qt(paper, pdf=str(out / f"{name}.pdf") if "pdf" in formats else None,
                      png=str(out / f"{name}.png") if "png" in formats else None)
            if "pdf" in formats:
                row["pdf"] = str(out / f"{name}.pdf")
            if "png" in formats:
                row["png"] = str(out / f"{name}.png")
        files.append(row)
    res = {"sheets": files}
    if "pdf" in formats and len(papers) > 1:
        res["pdf"] = str(out / f"{base}_all.pdf")
        render.qt_pages(papers, res["pdf"])
    return res
