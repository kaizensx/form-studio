"""Spindle speed and feed for an operation: chip load × flutes × RPM, from a table that names its source.

    RPM  = 3.82 × SFM / D[in]                    (the source's own formula; 3.82 = 12 / π)
    feed = RPM × chip load [in/tooth] × flutes   (inches per minute; × 25.4 for mm/min)

SFM and chip load come from form/cam/feeds.toml, where every row quotes the line it was read from. The start is the
low end of the source's SFM range. The chip load for a diameter between two the source lists is interpolated
linearly between them; outside the listed diameters it is not extended and the value is `assumed`.

Drills have rows of their own: one SFM per material and the feed per revolution by drill diameter

    RPM  = 3.82 × SFM / D[in]          (an HSS drill at half the SFM, as the source says)
    feed = RPM × feed per rev [in/rev] (× 25.4 for mm/min); the plunge of a drill is its feed

Face mills and shell mills have rows of their own: one surface speed and one feed per insert per material (Haas
Tooling's shell-mill sheet, the low end of each range), RPM from the cutter's diameter and feed = RPM × fz × inserts.

Chamfer mills run at their effective diameter, (major + minor) / 2 of the cone (Harvey Tool's chamfer cutter
sheets): from the chamfer rows where the material has one, else as an end mill of that diameter from the end mill
rows (the same source's general rule).

Every number carries where it came from:

    sourced     read from the table (the source is named)
    computed    arithmetic on sourced numbers (RPM from SFM, the feed from the chip load, chip thinning)
    specified   the person gave it
    assumed     a rule of thumb nobody published here or the person did not confirm (plunge feeds of end mills, a
                drill or chamfer mill in a material with no row for it, a material with no row, a spindle limit
                that was not stated)

A program with an assumed speed or feed is planned and simulated like any other, and cannot be released.
"""
from __future__ import annotations

import math
import tomllib
from functools import lru_cache
from pathlib import Path

VERSION = 3                 # 2: drills and chamfer mills from their own sourced rows; 3: face mills
SFM_FACTOR = 3.82


@lru_cache(maxsize=1)
def table() -> dict:
    t = tomllib.loads((Path(__file__).with_name("feeds.toml")).read_text(encoding="utf-8"))
    for sid, s in t["sources"].items():
        s["id"] = sid
    return t


def digest() -> str:
    import hashlib
    return hashlib.sha256((Path(__file__).with_name("feeds.toml")).read_bytes()).hexdigest()[:12]


def source_text(s: dict) -> str:
    return f"{s['publisher']}, “{s['title']}” ({s['url']}; {s['published']}, read {s['read']})"


def material(name: str | None) -> dict | None:
    """The table's row for a material name or alias, or None when no source here covers it."""
    k = str(name or "").strip().lower().replace(" ", "_")
    if not k:
        return None
    for m in table()["materials"]:
        if k == m["id"] or k in m.get("aliases", []):
            return m
    return None


def materials() -> list:
    return [{"id": m["id"], "label": m["label"], "sfm": m["sfm"], "source": m["source"]} for m in table()["materials"]]


def drill_row(material_id: str | None) -> dict | None:
    """The drill row for a material id, or None when no source here covers drilling it."""
    return next((r for r in table().get("drills", []) if r["material"] == material_id), None)


def chamfer_row(material_id: str | None) -> dict | None:
    return next((r for r in table().get("chamfers", []) if r["material"] == material_id), None)


def face_row(material_id: str | None) -> dict | None:
    """The face-mill row for a material id, or None when no source here covers face milling it."""
    return next((r for r in table().get("face_mills", []) if r["material"] == material_id), None)


def effective_d(tool) -> float:
    """A chamfer mill's effective diameter (mm): (major + minor) / 2 of its cone."""
    return (tool.d + (tool.tip_d or 0.0)) / 2.0


def chipload_in(m: dict, d_mm: float, key: str = "chipload_in", open_top: bool = False) -> tuple[float | None, str]:
    """The chip load (in/tooth) for a diameter: (value, how). Linear between the source's diameters. key: the row's
    column table (ipr_in for a drill's feed per revolution); open_top: the last column holds for every larger
    diameter (the source's “3/4"+”)."""
    rows = sorted((float(k), v) for k, v in m[key].items())
    d = d_mm / 25.4
    if open_top and d >= rows[-1][0] - 1e-9:
        return rows[-1][1], f"the source's {rows[-1][0]:g} in and over column"
    if d < rows[0][0] - 1e-9 or d > rows[-1][0] + 1e-9:
        return None, f"the source lists {rows[0][0]:g} to {rows[-1][0]:g} in; Ø{d_mm:g} mm is outside it"
    for (d0, c0), (d1, c1) in zip(rows, rows[1:]):
        if d0 - 1e-9 <= d <= d1 + 1e-9:
            if abs(d - d0) < 1e-9:
                return c0, f"the source's {d0:g} in column"
            if abs(d - d1) < 1e-9:
                return c1, f"the source's {d1:g} in column"
            c = c0 + (c1 - c0) * (d - d0) / (d1 - d0)
            return c, f"between the source's {d0:g} in ({c0:g}) and {d1:g} in ({c1:g}) columns, linear"
    return rows[0][1], f"the source's {rows[0][0]:g} in column"


# Axial depth of cut for clearing, as a share of the cutter's diameter, by class of material. Rules of thumb for a
# rigid machining centre (a full-diameter depth at a light radial cut is usual in aluminium and plastics; hard and
# work-hardening alloys take about half); a router takes half of that again. Not from the cited table: stated in the
# plan as the limit it used, and a stepdown given above it is a warning that blocks a release until lowered.
AXIAL_SHARE = {"aluminum_wrought": 1.0, "aluminum_cast": 1.0, "brass": 1.0, "copper_alloy": 0.75, "polycarbonate": 1.0,
               "acrylic": 1.0, "cast_iron_gray": 0.75, "steel_low_alloy": 0.5, "tool_steel": 0.4,
               "steel_high_strength": 0.4, "stainless_austenitic": 0.4, "stainless_free_machining": 0.5,
               "stainless_ph": 0.4}
ROUTER_AXIAL = 0.5          # a router's share of the machining centre's depth (rule of thumb)
ROUTER_FEED = 0.6           # and of its feed per tooth (rule of thumb)


def axial_limit(tool, material_name: str | None, machine: dict, slot: bool = False) -> tuple[float, str]:
    """The deepest stepdown (mm) this planner uses for clearing with `tool` in the material on the machine, and
    why. slot: a full-width cut (a contour), half the depth of a light radial cut."""
    m = material(material_name)
    share = AXIAL_SHARE.get(m["id"], 0.5) if m else 0.5
    why = [f"{share:g} × D for {m['label'] if m else 'a material with no row (taken as steel)'}"]
    if (machine or {}).get("kind") == "router":
        share *= ROUTER_AXIAL
        why.append(f"× {ROUTER_AXIAL:g} on a router")
    if slot:
        share *= 0.5
        why.append("× 0.5 in a full-width slot")
    return share * tool.d, ", ".join(why) + " (rule of thumb)"


def thinning(ae: float, d: float) -> float:
    """Radial chip thinning: with a radial cut ae under half the diameter the chip is thinner than the feed per
    tooth by sqrt(1 − (1 − 2·ae/D)²) (geometry of the cutter's arc), so the feed that keeps the chip load is the
    reciprocal times larger."""
    if ae >= d / 2 or ae <= 0:
        return 1.0
    return 1.0 / math.sqrt(1.0 - (1.0 - 2.0 * ae / d) ** 2)


def for_op(tool, material_name: str | None, machine: dict, given: dict | None = None, ae: float | None = None,
           thin: bool = False) -> dict:
    """Speed and feed for one operation with one tool.

    given: the person's own numbers for this operation (rpm, feed, plunge), each then `specified`.
    Returns {rpm, feed (mm/min), plunge (mm/min), chipload_mm, sfm, provenance: {rpm, feed, plunge}, source, calc,
    assumed: [what is assumed and why]}."""
    given = {k: v for k, v in (given or {}).items() if v not in (None, "", 0)}
    m = material(material_name)
    max_rpm = float(machine.get("max_rpm") or 0)
    prov, assumed, calc, src = {}, [], [], None
    rpm = feed = cl_mm = sfm = None
    end_mill = tool.kind in ("flat", "ball", "bull")
    ipr_mm = None
    drow = drill_row(m["id"]) if m and tool.kind == "drill" else None
    crow = chamfer_row(m["id"]) if m and tool.kind == "chamfer" else None
    frow = face_row(m["id"]) if m and tool.kind == "face" else None
    if frow:
        src = table()["sources"][frow["source"]]
        sfm = float(frow["sfm"])
        rpm = SFM_FACTOR * sfm / (tool.d / 25.4)
        calc.append(f"RPM = 3.82 × {sfm:g} SFM / {tool.d / 25.4:.4f} in = {rpm:.0f} (face mill)")
        prov["rpm"] = "computed"
        if max_rpm and rpm > max_rpm:
            calc.append(f"limited to the machine's {max_rpm:.0f} RPM")
            rpm = max_rpm
        cl = float(frow["fz_in"])
        feed = rpm * cl * tool.flutes * 25.4
        cl_mm = cl * 25.4
        calc.append(f"feed per insert {cl:g} in (the low end of the source's range)")
        calc.append(f"feed = {rpm:.0f} × {cl:g} × {tool.flutes} inserts = {feed / 25.4:.2f} in/min = {feed:.0f} mm/min")
        prov["feed"] = "computed"
    elif drow:
        src = table()["sources"][drow["source"]]
        sfm = float(drow["sfm"])
        if str(getattr(tool, "material", "carbide")).lower() in ("hss", "cobalt", "hss-co"):
            sfm *= 0.5
            calc.append(f"{drow['sfm']:g} SFM halved for an HSS drill (the source's rule) = {sfm:g} SFM")
        rpm = SFM_FACTOR * sfm / (tool.d / 25.4)
        calc.append(f"RPM = 3.82 × {sfm:g} SFM / {tool.d / 25.4:.4f} in = {rpm:.0f}")
        prov["rpm"] = "computed"
        if max_rpm and rpm > max_rpm:
            calc.append(f"limited to the machine's {max_rpm:.0f} RPM")
            rpm = max_rpm
        ipr, how = chipload_in(drow, tool.d, "ipr_in", open_top=True)
        if ipr is not None:
            feed = rpm * ipr * 25.4
            ipr_mm = ipr * 25.4
            calc.append(f"feed per rev {ipr:g} in/rev ({how})")
            calc.append(f"feed = {rpm:.0f} × {ipr:g} in/rev = {feed / 25.4:.2f} in/min = {feed:.0f} mm/min")
            prov["feed"] = "computed"
        else:
            assumed.append(f"feed: {how}")
    elif tool.kind == "chamfer" and m:
        de = effective_d(tool)
        row, key, label = (crow, "chipload_in", "chamfer") if crow else (m, "chipload_in", "end mill")
        src = table()["sources"][crow["source"] if crow else "harvey_effective"]
        sfm = float(crow["sfm"] if crow else m["sfm"][0])
        rpm = SFM_FACTOR * sfm / (de / 25.4)
        calc.append(f"effective diameter = (Ø{tool.d:g} + Ø{tool.tip_d or 0:g}) / 2 = {de:g} mm")
        calc.append(f"RPM = 3.82 × {sfm:g} SFM / {de / 25.4:.4f} in = {rpm:.0f}")
        prov["rpm"] = "computed"
        if max_rpm and rpm > max_rpm:
            calc.append(f"limited to the machine's {max_rpm:.0f} RPM")
            rpm = max_rpm
        cl, how = chipload_in(row, de, key)
        if cl is not None:
            feed = rpm * cl * tool.flutes * 25.4
            cl_mm = cl * 25.4
            calc.append(f"{label} chip load {cl:g} in/tooth ({how})")
            calc.append(f"feed = {rpm:.0f} × {cl:g} × {tool.flutes} flutes = {feed / 25.4:.2f} in/min = {feed:.0f} mm/min")
            prov["feed"] = "computed"
            if not crow:
                calc.append("the end mill row at the effective diameter (" + source_text(table()["sources"][m["source"]]) + ")")
        else:
            assumed.append(f"feed: {how} (effective diameter)")
    if m and end_mill:
        src = table()["sources"][m["source"]]
        sfm = float(m["sfm"][0])
        rpm = SFM_FACTOR * sfm / (tool.d / 25.4)
        calc.append(f"RPM = 3.82 × {sfm:g} SFM / {tool.d / 25.4:.4f} in = {rpm:.0f}")
        prov["rpm"] = "computed"
        if max_rpm and rpm > max_rpm:
            calc.append(f"limited to the machine's {max_rpm:.0f} RPM")
            rpm = max_rpm
        cl, how = chipload_in(m, tool.d)
        if cl is not None:
            feed = rpm * cl * tool.flutes * 25.4
            cl_mm = cl * 25.4
            calc.append(f"chip load {cl:g} in/tooth ({how})")
            calc.append(f"feed = {rpm:.0f} × {cl:g} × {tool.flutes} flutes = {feed / 25.4:.2f} in/min = {feed:.0f} mm/min")
            prov["feed"] = "computed"
            if thin and ae:
                k = thinning(ae, tool.d)
                if k > 1.0:
                    feed *= k
                    calc.append(f"× {k:.3f} for chip thinning at a radial cut of {ae:g} mm (geometry) = {feed:.0f} mm/min")
        else:
            assumed.append(f"feed: {how}")
        if feed is not None and (machine or {}).get("kind") == "router":
            feed *= ROUTER_FEED
            prov["feed"] = "assumed"
            calc.append(f"× {ROUTER_FEED:g} on a router (lighter than the machining centre the source is for) = {feed:.0f} mm/min")
            assumed.append(f"feed: {ROUTER_FEED:g} × the source's chip load for a router, a rule of thumb")
    computed_feed = feed
    if "rpm" in given:
        rpm, prov["rpm"] = float(given["rpm"]), "specified"
    if "feed" in given:
        feed, prov["feed"] = float(given["feed"]), "specified"
    if rpm is None:
        # no sourced speed: a low spindle speed that only a person's number replaces
        rpm = min(max_rpm or 10000.0, 10000.0)
        prov["rpm"] = "assumed"
        assumed.append("rpm: " + ("no source here covers " + tool.kind + " tools" if m else
                                  f"no source here covers the material “{material_name or 'not stated'}”"))
    if feed is None:
        # 0.01 × D per tooth, a placeholder that says so
        cl_mm = 0.01 * tool.d if tool.kind != "drill" else None
        feed = rpm * (0.01 * tool.d) * (tool.flutes if tool.kind != "drill" else 1)
        prov["feed"] = "assumed"
        if not any(a.startswith("feed") for a in assumed):
            assumed.append("feed: " + ("no source here covers " + tool.kind + " tools" if m else
                                       f"no source here covers the material “{material_name or 'not stated'}”"))
    if "plunge" in given:
        plunge, prov["plunge"] = float(given["plunge"]), "specified"
    elif tool.kind == "drill":
        plunge, prov["plunge"] = feed, prov["feed"]
    else:
        plunge = feed / 3.0
        prov["plunge"] = "assumed"
        assumed.append("plunge: a third of the feed, a rule of thumb with no source here")
    mf = float(machine.get("max_feed") or 0)
    if mf:
        if feed > mf:
            calc.append(f"feed limited to the machine's {mf:.0f} mm/min")
        feed, plunge = min(feed, mf), min(plunge, mf)
    return {"rpm": round(rpm), "feed": round(feed, 1), "plunge": round(plunge, 1),
            "chipload_mm": round(cl_mm, 5) if cl_mm else None, "sfm": sfm, "provenance": prov,
            **({"feed_per_rev_mm": round(ipr_mm, 5)} if ipr_mm else {}),
            "source": source_text(src) if src else None, "material": m["id"] if m else None,
            "calc": "; ".join(calc), "assumed": assumed,
            **({"material_feed": round(computed_feed, 1)} if computed_feed else {})}
