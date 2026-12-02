"""Maker hardware for the standard-parts catalogue: steppers, T-slot frame parts, miniature linear guides, small
bearings, GT2 idlers, boards, servos, fans, switches and DC jacks, each a parametric model in build123d dimensioned
from the maker's drawing or datasheet.

The numbers live in form/parts_data/maker.toml, each with the document it was read from, where on it, and the date it
was read (evidence "specified"); a value no document gave is entered as "assumed" with the reason, or left out and
asked for (a NEMA 14's hole spacing). The families plug into form.catalog (search, describe, build, mating cut,
placement, fit and the parts list) exactly like the ISO families: ``register(FAMILIES)`` adds them.

Models are envelopes for fit and layout: the outline, the mounting features and what the mating cut needs are exact
to the document; inner detail (balls, windings, components on a board) is not modelled, and each part says so.

Frames (form.catalog's): z = 0 is the host's surface and the mating cut goes down -Z; a part placed on a surface
stands on z = 0 and rises along +Z; a part whose ``fitted_z`` is None sits under the host, against its far face.
"""
from __future__ import annotations

import functools
import hashlib
import tomllib
from pathlib import Path

from . import catalog as C
from .catalog import ASSUMED, COMPUTED, SPECIFIED, Family, _clearance, _err, _num_opt

DATA = Path(__file__).with_name("parts_data") / "maker.toml"
VERSION = 1


@functools.lru_cache(maxsize=1)
def table() -> dict:
    raw = tomllib.loads(DATA.read_text(encoding="utf-8"))
    sources = {s["id"]: s for s in raw.get("source", [])}
    parts: dict = {}
    for p in raw.get("part", []):
        if p["source"] not in sources:
            raise ValueError(f"maker.toml: {p['family']} {p['size']} names an unknown source {p['source']!r}")
        parts.setdefault(p["family"], {})[p["size"]] = p
    return {"sources": sources, "parts": parts}


def digest() -> str:
    return hashlib.sha256(DATA.read_bytes()).hexdigest()[:16]


def source_text(sid: str) -> str:
    s = table()["sources"][sid]
    return f"{s['title']}, {s['publisher']} ({s.get('published', 'undated')}; read {s['read']}), {s['url']}"


def source_record(sid: str) -> dict:
    s = table()["sources"][sid]
    return {k: s.get(k) for k in ("id", "title", "publisher", "url", "published", "read", "note") if s.get(k)}


class Maker(Family):
    """A family read from maker.toml. Subclasses set ``fam`` and implement build and mating."""
    fam = ""
    model_note = ""

    def rows(self) -> dict:
        return table()["parts"].get(self.fam, {})

    def sizes(self):
        return list(self.rows())

    def entry(self, it) -> dict:
        return self.rows()[it["size"]]

    def source(self):
        seen = []
        for e in self.rows().values():
            if e["source"] not in seen:
                seen.append(e["source"])
        return "; ".join(source_text(s) for s in seen)

    def sources(self, it=None) -> list:
        ids = [self.entry(it)["source"]] if it else list(dict.fromkeys(e["source"] for e in self.rows().values()))
        return [source_record(s) for s in ids]

    def item_source(self, it) -> str:
        """The document this one part's numbers come from (the parts list's source column)."""
        return source_text(self.entry(it)["source"])

    def has(self, it, k) -> bool:
        return k in self.entry(it).get("d", {})

    def v(self, it, k, default=None):
        d = self.entry(it).get("d", {}).get(k)
        return float(d["v"]) if d else default

    def dim(self, it, k) -> dict:
        e = self.entry(it)
        d = e["d"][k]
        if "assumed" in d:
            return C._dim(d["v"], f"{d['assumed']} ({source_text(e['source'])})", ASSUMED)
        return C._dim(d["v"], f"{source_text(e['source'])}: {d['at']}", SPECIFIED)

    def dims(self, it):
        out = {k: self.dim(it, k) for k in self.entry(it).get("d", {})}
        if self.model_note:
            out["model"] = C._dim(0, self.model_note, ASSUMED, "")
        return out

    def designation(self, it):
        e = self.entry(it)
        return e.get("model") or f"{self.label} {it['size']}"

    def public(self):
        return {**super().public(), "maker": True, "sources": self.sources()}

    def _part(self, it, shape, dims=None, size=""):
        from . import parts
        return parts.HardwarePart(self.designation(it), shape, "hardware", dims or self.dims(it), None, "",
                                  self.standard, size or it["size"])

    def _cut(self, it, shape, depth, md=None):
        from . import parts
        return parts.HardwarePart(f"{self.designation(it)} mount", shape, "cut", md or self.mating_dims(it, depth))


def _holes(points, d: float, depth: float, z0: float = 0.0):
    """Cylinders through the host (from z0 down) at XY points, with the usual overshoot."""
    from build123d import Cylinder, Pos
    from . import parts
    out = None
    for x, y in points:
        c = Pos(x, y, z0 + parts.OVERSHOOT) * Cylinder(d / 2, depth + 2 * parts.OVERSHOOT, align=parts.TOP)
        out = c if out is None else out + c
    return out


def _box(x0, x1, y0, y1, z0, z1):
    from build123d import Align, Box, Pos
    return Pos(x0, y0, z0) * Box(x1 - x0, y1 - y0, z1 - z0, align=(Align.MIN, Align.MIN, Align.MIN))


def _screw_clear(screw: str, fit: str = "normal") -> tuple[float, str]:
    return _clearance(screw, fit)


FIT = {"default": "normal", "choices": ("close", "normal", "loose"), "doc": "Screw clearance series (ISO 273)."}


# ---- steppers: NEMA 8, 11, 14 beside form.catalog's 17 and 23 ------------------------------------------------------
class NemaFrames(C.Nema):
    """form.catalog's NEMA family with the small frames added; 17 and 23 are built exactly as before."""
    fam = "nema"
    options = {**C.Nema.options,
               "hole_spacing": {"default": None, "number": True, "min": 5, "max": 120, "unit": "mm",
                                "doc": "Screw hole spacing, for a frame whose datasheet value is not in the table (yours)."},
               "pilot_h": {"default": None, "number": True, "min": 0.5, "max": 10, "unit": "mm",
                           "doc": "Pilot height, where the table has none (yours)."},
               "shaft_d": {"default": None, "number": True, "min": 2, "max": 15, "unit": "mm",
                           "doc": "Shaft diameter, where the table has none (yours)."}}

    def small(self, it) -> dict | None:
        return table()["parts"]["nema"].get(it["size"])

    def sizes(self):
        return sorted(set(C.NEMA) | set(table()["parts"]["nema"]), key=float)

    def source(self):
        return "; ".join([C.NEMA_SOURCE] + [source_text(e["source"]) for e in table()["parts"]["nema"].values()])

    def item_source(self, it) -> str:
        e = self.small(it)
        return source_text(e["source"]) if e else f"{C.NEMA_SOURCE}; {C.NEMA_SPACING_SOURCE}"

    def _val(self, it, k, opt=None) -> tuple[float | None, dict | None]:
        e = self.small(it)
        d = e.get("d", {}).get(k)
        if d:
            return float(d["v"]), Maker.dim(_SMALL, it, k)
        if opt and it.get(opt) is not None:
            return float(it[opt]), C._dim(it[opt], "yours (not in the table for this frame)", ASSUMED)
        return None, None

    def designation(self, it):
        e = self.small(it)
        if not e:
            return super().designation(it)
        return f"Stepper motor NEMA {it['size']} ({self._val(it, 'body_square')[0]:g} mm frame, as {e['model']}), body {it['body_length']:g} mm"

    def geom(self, it) -> dict:
        """body square, spacing (or None), pilot d, pilot h, shaft d, screw, with each value's dimension record."""
        g, dd = {}, {}
        for k, opt, fallback, why in (("body_square", None, None, ""), ("hole_spacing", "hole_spacing", None, ""),
                                      ("pilot_d", None, None, ""), ("pilot_h", "pilot_h", 2.0, "pilot height not in the table: modelled 2 mm"),
                                      ("shaft_d", "shaft_d", 5.0, "shaft diameter not in the table: modelled 5 mm")):
            v, rec = self._val(it, k, opt)
            if v is None and fallback is not None:
                v, rec = fallback, C._dim(fallback, why + " (give it: option " + k + ")", ASSUMED)
            g[k] = v
            if rec:
                dd[k] = rec
        g["screw"] = self.small(it)["screw"]
        return g, dd

    def dims(self, it):
        if not self.small(it):
            return super().dims(it)
        g, dd = self.geom(it)
        dd["body_length"] = C._dim(it["body_length"], "caller", ASSUMED)
        dd["shaft_length"] = C._dim(it["shaft_length"], "caller", ASSUMED)
        if g["hole_spacing"] is None:
            dd["hole_spacing_missing"] = C._dim(0, "the hole spacing was not read from a datasheet: give hole_spacing from "
                                                   "your motor's drawing to cut its screw holes", ASSUMED, "")
        return dd

    def build(self, it):
        if not self.small(it):
            return super().build(it)
        from build123d import Box, Cylinder, Pos
        from . import parts
        g, _ = self.geom(it)
        sq = g["body_square"]
        body = Box(sq, sq, it["body_length"], align=parts.BOTTOM)
        if g["hole_spacing"]:
            sp = g["hole_spacing"]
            td = self.small(it)["d"].get("thread_depth", {}).get("v", 3.0)
            body = body - _holes([(x, y) for x in (-sp / 2, sp / 2) for y in (-sp / 2, sp / 2)],
                                 float(g["screw"][1:]), float(td) - 2 * parts.OVERSHOOT, float(td))
        pilot = Cylinder(g["pilot_d"] / 2, g["pilot_h"], align=parts.TOP)
        shaft = Pos(0, 0, -g["pilot_h"]) * Cylinder(g["shaft_d"] / 2, it["shaft_length"], align=parts.TOP)
        return parts.HardwarePart(self.designation(it), body + pilot + shaft, "hardware", self.dims(it), None, "",
                                  self.small(it)["model"], f"NEMA {it['size']}")

    def mating_dims(self, it, depth):
        if not self.small(it):
            return super().mating_dims(it, depth)
        g, dd = self.geom(it)
        c = float(it.get("pilot_clearance") or 0.2)
        out = {"pilot_pocket_d": C._dim(g["pilot_d"] + c, f"pilot + {c:g} mm (assumed)", COMPUTED),
               "pilot_pocket_depth": C._dim(g["pilot_h"] + 0.2, "pilot height + 0.2 mm", COMPUTED),
               "shaft_hole_d": C._dim(g["shaft_d"] + 2.0, "shaft + 2 mm (assumed)", COMPUTED)}
        if g["hole_spacing"]:
            d, src = _screw_clear(g["screw"], it.get("fit") or "normal")
            out["screw_hole_d"] = C._dim(d, src + f" for {g['screw']} (the datasheet's thread)")
            out["hole_spacing"] = dd["hole_spacing"]
        return out

    def mating(self, it, depth):
        if not self.small(it):
            return super().mating(it, depth)
        from build123d import Cylinder, Pos
        from . import parts
        g, _ = self.geom(it)
        if g["hole_spacing"] is None:
            raise _err(f"The NEMA {it['size']} screw spacing is not in the table (it was not read from a datasheet).",
                       "Give hole_spacing from your motor's drawing.")
        md = self.mating_dims(it, depth)
        ph = g["pilot_h"]
        if ph + 0.2 >= depth:
            raise _err(f"The pilot pocket ({ph + 0.2:.1f} mm) is as deep as the plate ({depth:.1f} mm).", "Use a thicker plate.")
        P = md["pilot_pocket_d"]["value"]
        shape = Pos(0, 0, parts.OVERSHOOT) * Cylinder(P / 2, ph + 0.2 + parts.OVERSHOOT, align=parts.TOP)
        shape = shape + _holes([(0, 0)], md["shaft_hole_d"]["value"], depth)
        sp = g["hole_spacing"]
        shape = shape + _holes([(x, y) for x in (-sp / 2, sp / 2) for y in (-sp / 2, sp / 2)], md["screw_hole_d"]["value"], depth)
        return parts.HardwarePart(f"NEMA {it['size']} mount", shape, "cut", md)


class _SmallNema(Maker):
    fam = "nema"


_SMALL = _SmallNema()


# ---- T-slot profiles, nuts, brackets -------------------------------------------------------------------------------
class TSlotProfile(Maker):
    fam = "tslot"
    id, label, standard, category = "tslot_profile", "Aluminium T-slot profile", "MISUMI HFS", "frame"
    keywords = ("3030", "4040", "tslot", "t-slot", "extrusion", "profile", "hfs6", "hfs8", "aluminium", "aluminum")
    mate = "surface"
    options = {"length": _num_opt(300.0, 10, 4000, "Cut length (yours)."),
               "pocket": _num_opt(0.0, 0, 20, "Depth of a square locating pocket for the profile's end (0: none)."),
               "clearance": _num_opt(0.2, 0, 1, "Added to the profile's width for the pocket (assumed).")}
    model_note = "outline, slot openings and centre bore; slot undercuts and inner webs not modelled (envelope)"

    def designation(self, it):
        return f"{self.entry(it)['model']} × {it['length']:g} mm, aluminium"

    def dims(self, it):
        return {**super().dims(it), "length": C._dim(it["length"], "yours", ASSUMED)}

    def material(self, it):
        return "AL-6061", "aluminium", "density of aluminium 6061 (assumed; the catalogue's mass per metre is preferred)"

    def catalogue_grams(self, it):
        kg = self.v(it, "kg_per_m")
        return (kg * it["length"], f"{self.entry(it)['model']} mass per metre × length ({source_text(self.entry(it)['source'])})") if kg else None

    def build(self, it):
        from build123d import Box, Cylinder
        from . import parts
        w, s, dep = self.v(it, "width"), self.v(it, "slot_opening"), self.v(it, "slot_depth")
        L = float(it["length"])
        shape = Box(w, w, L, align=parts.BOTTOM)
        for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if sx:
                x0, x1 = (w / 2 - dep, w / 2 + 1) if sx > 0 else (-w / 2 - 1, -w / 2 + dep)
                shape = shape - _box(x0, x1, -s / 2, s / 2, -1, L + 1)
            else:
                y0, y1 = (w / 2 - dep, w / 2 + 1) if sy > 0 else (-w / 2 - 1, -w / 2 + dep)
                shape = shape - _box(-s / 2, s / 2, y0, y1, -1, L + 1)
        cb = self.v(it, "centre_bore")
        if cb:
            shape = shape - Cylinder(cb / 2, L, align=parts.BOTTOM)
        return self._part(it, shape, size=f"{it['size']}×{it['length']:g}")

    def mating_dims(self, it, depth):
        c = float(it.get("clearance") or 0.2)
        return {"pocket_w": C._dim(self.v(it, "width") + c, f"width + {c:g} mm (assumed)", COMPUTED),
                "pocket_depth": C._dim(float(it.get("pocket") or 0), "yours", ASSUMED)}

    def mating(self, it, depth):
        from build123d import Box, Pos
        from . import parts
        p = float(it.get("pocket") or 0)
        if p <= 0:
            return None
        if p >= depth:
            raise _err(f"The pocket ({p:g} mm) is as deep as the host ({depth:.1f} mm).", "Make the pocket shallower.")
        w = self.mating_dims(it, depth)["pocket_w"]["value"]
        return self._cut(it, Pos(0, 0, parts.OVERSHOOT) * Box(w, w, p + parts.OVERSHOOT, align=parts.TOP), depth)

    def gap_rows(self, it, depth):
        md = self.mating_dims(it, depth)
        return [("profile", self.v(it, "width"), md["pocket_w"]["value"], "profile in its locating pocket")] if it.get("pocket") else []


class TSlotNut(Maker):
    fam = "tslot_nut"
    id, label, standard, category = "tslot_nut", "T-slot nut (pre-assembly)", "MISUMI HNTT", "frame"
    keywords = ("tnut", "t-nut", "tslot", "slot nut", "hntt", "3030", "4040")
    mate = "clearance"
    thread = C.COSMETIC
    options = {"fit": FIT}
    model_note = "body and neck as drawn; the spring and the thread are not modelled"

    def sizes(self):
        return [f"{k}-{t}" for k, e in self.rows().items() for t in e["threads"]]

    def entry(self, it):
        return self.rows()[it["size"].split("-")[0]]

    def screw(self, it):
        return it["size"].split("-")[1]

    def designation(self, it):
        e = self.entry(it)
        return f"{e['model']}-{self.screw(it)[1:]} pre-assembly insertion nut, {self.screw(it)} (for {e['series']} profile)"

    def material(self, it):
        return "STEEL", "1010 carbon steel (catalogue)", "density of mild steel"

    def build(self, it):
        from . import parts
        L, W, H, n = self.v(it, "length"), self.v(it, "width"), self.v(it, "height"), self.v(it, "neck")
        neck_h = 2.0
        body = _box(-W / 2, W / 2, -L / 2, L / 2, -H, -neck_h) + _box(-n / 2, n / 2, -L / 2, L / 2, -neck_h, 0)
        body = body - _holes([(0, 0)], float(self.screw(it)[1:]), H - 2 * parts.OVERSHOOT)
        dims = {**self.dims(it), "neck_h": C._dim(neck_h, "the neck's height is not dimensioned: modelled 2 mm", ASSUMED)}
        return self._part(it, body, dims)

    def fitted_z(self, it):
        return None

    def mating_dims(self, it, depth):
        d, src = _screw_clear(self.screw(it), it.get("fit") or "normal")
        return {"hole_d": C._dim(d, src), "depth": C._dim(depth, "host thickness", COMPUTED)}

    def mating(self, it, depth):
        return self._cut(it, _holes([(0, 0)], self.mating_dims(it, depth)["hole_d"]["value"], depth), depth)

    def gap_rows(self, it, depth):
        return [("screw", float(self.screw(it)[1:]), self.mating_dims(it, depth)["hole_d"]["value"], "screw in the clearance hole")]


class CornerBracket(Maker):
    fam = "corner_bracket"
    id, label, standard, category = "corner_bracket", "Corner bracket for T-slot profile", "MISUMI HBLFSN", "frame"
    keywords = ("bracket", "corner", "angle", "hblfsn", "3030", "4040", "tslot")
    mate = "clearance"
    options = {"fit": FIT}
    model_note = "two legs with their holes; ribs, tabs and the cast shape not modelled"

    def designation(self, it):
        e = self.entry(it)
        return f"{e['model']} reversal tabbed bracket, aluminium casting (for {e['series']} profile)"

    def material(self, it):
        return "AL-6061", "aluminium casting alloy ADC12 (catalogue)", "catalogue mass preferred"

    def catalogue_grams(self, it):
        g = self.v(it, "grams")
        return (g, f"{self.entry(it)['model']} mass ({source_text(self.entry(it)['source'])})") if g else None

    def build(self, it):
        from build123d import Cylinder, Pos, Rot
        leg, w, t, hd = self.v(it, "leg"), self.v(it, "width"), self.v(it, "wall"), self.v(it, "hole_d")
        a, b = self.v(it, "hole_a"), self.v(it, "hole_b")
        # the leg on the host runs along +X from the corner (x = -a, the vertical leg's outer face); hole at the origin
        base = _box(-a, leg - a, -w / 2, w / 2, 0, t)
        up = _box(-a, -a + t, -w / 2, w / 2, 0, leg)
        shape = base + up
        shape = shape - Cylinder(hd / 2, 3 * t)
        shape = shape - Pos(-a, 0, b) * Rot(0, 90, 0) * Cylinder(hd / 2, 3 * t)
        return self._part(it, shape)

    def mating_dims(self, it, depth):
        d, src = _screw_clear(self.entry(it)["screw"], it.get("fit") or "normal")
        return {"hole_d": C._dim(d, src + f" for {self.entry(it)['screw']}")}

    def mating(self, it, depth):
        return self._cut(it, _holes([(0, 0)], self.mating_dims(it, depth)["hole_d"]["value"], depth), depth)

    def gap_rows(self, it, depth):
        s = float(self.entry(it)["screw"][1:])
        return [("screw", s, self.mating_dims(it, depth)["hole_d"]["value"], "screw in the clearance hole")]


# ---- miniature linear guides ----------------------------------------------------------------------------------------
class MGNRail(Maker):
    fam = "mgn_rail"
    id, label, standard, category = "mgn_rail", "Miniature linear rail (HIWIN MGN)", "HIWIN MGN", "motion"
    keywords = ("mgn", "rail", "linear rail", "linear guide", "mgn12", "mgn9", "mgn7", "mgn15", "hiwin")
    mate = "surface"
    options = {"length": _num_opt(200.0, 30, 2000, "Rail length (yours)."),
               "tap_depth": _num_opt(6.0, 2, 30, "Depth of the tap-drill holes for the rail screws (yours)."),
               "material_host": {"default": "soft", "choices": ("soft", "hard"), "doc": "Tap drill for soft or hard host."}}
    model_note = "rail section W_R × H_R with counterbored holes; the ball grooves are not modelled"

    def designation(self, it):
        return f"HIWIN {it['size']}R linear rail × {it['length']:g} mm (standard size {it['size']})"

    def positions(self, it) -> list:
        L, P, E = float(it["length"]), self.v(it, "P"), self.v(it, "E")
        xs, x = [], E
        while x <= L - E + 1e-6:
            xs.append(x - L / 2)
            x += P
        return xs

    def dims(self, it):
        return {**super().dims(it), "length": C._dim(it["length"], "yours", ASSUMED),
                "holes": C._dim(len(self.positions(it)), "from E at one end, every P; the far end's E follows from the length", COMPUTED, "")}

    def material(self, it):
        return "STEEL", "bearing steel (assumed)", "catalogue mass per metre preferred"

    def catalogue_grams(self, it):
        kg = self.v(it, "kg_per_m")
        return (kg * it["length"], f"HIWIN {it['size']} rail mass per metre × length ({source_text(self.entry(it)['source'])})") if kg else None

    def build(self, it):
        from build123d import Box
        from . import parts
        W, H, d, D, h = (self.v(it, k) for k in ("W_R", "H_R", "d", "D", "h"))
        L = float(it["length"])
        shape = Box(L, W, H, align=parts.BOTTOM)
        pts = [(x, 0) for x in self.positions(it)]
        shape = shape - _holes(pts, d, H, H) - _holes(pts, D, h - 2 * parts.OVERSHOOT, H)
        return self._part(it, shape, self.dims(it), f"{it['size']}R×{L:g}")

    def mating_dims(self, it, depth):
        from . import parts
        s = self.entry(it)["screw"]
        soft = (it.get("material_host") or "soft") == "soft"
        d = parts.TAP_DRILL[s][0 if soft else 1]
        return {"tap_drill_d": C._dim(d, parts.TAP_SOURCE + f" for {s}"),
                "tap_depth": C._dim(min(float(it.get("tap_depth") or 6), depth), "yours, at most the host", COMPUTED),
                "pitch": self.dim(it, "P")}

    def mating(self, it, depth):
        md = self.mating_dims(it, depth)
        return self._cut(it, _holes([(x, 0) for x in self.positions(it)], md["tap_drill_d"]["value"],
                                    md["tap_depth"]["value"] - 0.4), depth, md)


class MGNBlock(Maker):
    fam = "mgn_block"
    id, label, standard, category = "mgn_block", "Miniature linear guide block (HIWIN MGN)", "HIWIN MGN", "motion"
    keywords = ("mgn", "carriage", "block", "linear guide", "mgn12h", "mgn12c", "mgn9h", "mgn15h", "hiwin")
    mate = "clearance"
    options = {"fit": FIT}
    model_note = "block envelope W × L, height H − H1 above the rail's base; end seals and balls not modelled"

    def designation(self, it):
        return f"HIWIN {it['size']} linear guide block (for {self.entry(it)['rail']} rail)"

    def material(self, it):
        return "STEEL", "steel (assumed)", "density of mild steel (assumed; no catalogue mass read)"

    def build(self, it):
        W, H, H1, L, B, Cc, td = (self.v(it, k) for k in ("W", "H", "H1", "L", "B", "C", "thread_depth"))
        # mounted under the host: its top face (the mounting face) on the host, the block outward along +Z
        shape = _box(-L / 2, L / 2, -W / 2, W / 2, 0, H - H1)
        pts = [(x, y) for x in (-Cc / 2, Cc / 2) for y in (-B / 2, B / 2)]
        shape = shape - _holes(pts, float(self.entry(it)["screw"][1:]), td, td)
        return self._part(it, shape)

    def mating_dims(self, it, depth):
        s = self.entry(it)["screw"]
        d, src = _screw_clear(s, it.get("fit") or "normal")
        return {"hole_d": C._dim(d, src + f" for {s}"), "B": self.dim(it, "B"), "C": self.dim(it, "C")}

    def mating(self, it, depth):
        B, Cc = self.v(it, "B"), self.v(it, "C")
        return self._cut(it, _holes([(x, y) for x in (-Cc / 2, Cc / 2) for y in (-B / 2, B / 2)],
                                    self.mating_dims(it, depth)["hole_d"]["value"], depth), depth)

    def gap_rows(self, it, depth):
        s = float(self.entry(it)["screw"][1:])
        return [("screw", s, self.mating_dims(it, depth)["hole_d"]["value"], "screw in the clearance hole")]


# ---- miniature bearings ---------------------------------------------------------------------------------------------
class Bearing68(Maker):
    fam = "bearing68"
    id, label, standard, category = "bearing68", "Miniature deep-groove ball bearing (68 series)", "68 series", "motion"
    keywords = ("bearing", "688", "685", "684", "683", "686", "687", "689", "miniature", "ball")
    mate = "clearance"
    options = {"seal": {"default": "2Z", "choices": ("open", "2Z"), "doc": "Open, or shielded (ZZ: wider, as the tables give)."},
               "fit": _num_opt(0.05, -0.2, 0.5, "Added to the outside diameter for the seat (assumed; calibrate).")}
    model_note = "inner and outer rings each 30 % of the radial section; balls and cage not modelled (d, D, B exact)"

    def B(self, it):
        return self.v(it, "B_shielded" if it.get("seal") == "2Z" else "B_open")

    def designation(self, it):
        z = "ZZ" if it.get("seal") == "2Z" else ""
        return f"Deep-groove ball bearing {it['size']}{z} ({self.v(it, 'd'):g}×{self.v(it, 'D'):g}×{self.B(it):g})"

    def material(self, it):
        return "STEEL-4140", "bearing steel", "density of alloy steel 4140 (assumed for bearing steel)"

    def dims(self, it):
        d = super().dims(it)
        return {"bore": d["d"], "outer_d": d["D"], "width": d["B_shielded" if it.get("seal") == "2Z" else "B_open"],
                "model": d["model"]}

    def build(self, it):
        from build123d import Cylinder, Pos
        from . import parts
        d, D, B = self.v(it, "d"), self.v(it, "D"), self.B(it)
        t = (D - d) / 2
        ri, ro = d / 2 + 0.3 * t, D / 2 - 0.3 * t
        shape = (Cylinder(ri, B, align=parts.BOTTOM) - Cylinder(d / 2, B, align=parts.BOTTOM)) + \
                (Cylinder(D / 2, B, align=parts.BOTTOM) - Cylinder(ro, B, align=parts.BOTTOM))
        return self._part(it, Pos(0, 0, -B) * shape, size=f"{d:g}×{D:g}×{B:g}")

    def mating_dims(self, it, depth):
        f = float(it.get("fit") if it.get("fit") is not None else 0.05)
        D, d = self.v(it, "D"), self.v(it, "d")
        return {"seat_d": C._dim(D + f, f"D + {f:g} mm (assumed fit)", COMPUTED), "seat_depth": self.dims(it)["width"],
                "lip_hole_d": C._dim(round(D - 2 * 0.3 * (D - d) / 2 - 0.4, 3), "outer ring's inner edge − 0.4 mm: the shoulder holds "
                                                                       "the outer ring, the inner ring turns free", COMPUTED)}

    def mating(self, it, depth):
        from build123d import Cylinder, Pos
        from . import parts
        B = self.B(it)
        if B > depth + 1e-9:
            raise _err(f"The {it['size']} seat ({B:g} mm) is deeper than the host ({depth:.1f} mm).", "Use a thicker host.")
        md = self.mating_dims(it, depth)
        shape = Pos(0, 0, parts.OVERSHOOT) * Cylinder(md["seat_d"]["value"] / 2, B + parts.OVERSHOOT, align=parts.TOP)
        if depth - B > 0.2:
            shape = shape + _holes([(0, 0)], md["lip_hole_d"]["value"], depth - B, -B + 0.01)
        return self._cut(it, shape, depth, md)

    def default_depth(self, it):
        return self.B(it) + 2.0

    def gap_rows(self, it, depth):
        return [("outer ring", self.v(it, "D"), self.mating_dims(it, depth)["seat_d"]["value"], "outer ring in the seat")]


# ---- GT2 idlers -----------------------------------------------------------------------------------------------------
class GT2Idler(Maker):
    fam = "gt2_idler"
    id, label, standard, category = "gt2_idler", "GT2 idler pulley (with bearing)", "GT2 2 mm pitch", "motion"
    keywords = ("gt2", "idler", "pulley", "smooth idler", "toothed idler", "2gt")
    mate = "surface"
    options = {"fit": FIT}
    model_note = "flanges and running band; teeth and the bearing inside not modelled"

    def material(self, it):
        return "AL-6061", "aluminium (assumed)", "density of aluminium 6061 (assumed); simplified model (estimate)"

    def build(self, it):
        from build123d import Cylinder, Pos
        from . import parts
        od, fd, w, bw, bore = (self.v(it, k) for k in ("outer_d", "flange_d", "width", "belt_w", "bore"))
        f = (w - bw) / 2
        shape = Cylinder(fd / 2, f, align=parts.BOTTOM) + Pos(0, 0, f) * Cylinder(od / 2, bw, align=parts.BOTTOM) + \
            Pos(0, 0, f + bw) * Cylinder(fd / 2, f, align=parts.BOTTOM)
        shape = shape - Cylinder(bore / 2, w, align=parts.BOTTOM)
        return self._part(it, shape)

    def mating_dims(self, it, depth):
        d, src = _screw_clear("M5", it.get("fit") or "normal")
        return {"axle_hole_d": C._dim(d, src + " for an M5 axle screw through the 5 mm bore")}

    def mating(self, it, depth):
        return self._cut(it, _holes([(0, 0)], self.mating_dims(it, depth)["axle_hole_d"]["value"], depth), depth)

    def gap_rows(self, it, depth):
        return [("axle", 5.0, self.mating_dims(it, depth)["axle_hole_d"]["value"], "M5 axle in its hole")]


# ---- boards ---------------------------------------------------------------------------------------------------------
class Board(Maker):
    fam = "board"
    id, label, standard, category = "board", "Board outline (maker's mechanical drawing)", "maker drawing", "electronics"
    keywords = ("raspberry", "pi", "rpi", "rpi4", "rpi5", "zero", "pico", "arduino", "uno", "nano", "esp32", "devkit",
                "board", "pcb", "usb-c", "usbc", "breakout", "adafruit")
    mate = "clearance"
    options = {"mount": {"default": "auto", "choices": ("auto", "insert", "clearance", "hole", "none"),
                         "doc": "Holes cut at the board's mounting holes: heat-set insert pockets, ISO 273 clearance, the "
                                "board's own hole size, or none. auto: inserts where the screw has one, else the board's hole."},
               "fit": FIT,
               "standoff": _num_opt(0.0, 0, 30, "Height of the board's underside above the surface (your standoffs).")}
    model_note = ("PCB outline with its mounting holes; the parts on it are one keep-out block of the stated height "
                  "over the whole board (not each component)")

    def holes(self, it) -> list:
        L, W = self.v(it, "length"), self.v(it, "width")
        return [(x - L / 2, y - W / 2) for x, y in self.entry(it).get("holes", [])]

    def screw(self, it) -> str | None:
        return self.entry(it).get("screw")

    def dims(self, it):
        e = self.entry(it)
        out = super().dims(it)
        out["holes"] = C._dim(len(e.get("holes", [])), f"{source_text(e['source'])}: {e.get('holes_at', '')}", SPECIFIED, "")
        return out

    def designation(self, it):
        return f"{self.entry(it)['model']} (board)"

    def mount(self, it) -> str:
        m = it.get("mount") or "auto"
        if m == "auto":
            s = self.screw(it)
            m = "insert" if s and s in C.INSERTS else "hole"
        return m

    def build(self, it):
        from build123d import Pos, RectangleRounded, extrude
        L, W = self.v(it, "length"), self.v(it, "width")
        t = self.v(it, "thickness", 1.6)
        r = self.v(it, "corner_r", 0.0)
        z0 = float(it.get("standoff") or 0)
        if r and r > 0.01:
            pcb = Pos(0, 0, z0) * extrude(RectangleRounded(L, W, min(r, min(L, W) / 2 - 0.01)), t)
        else:
            pcb = _box(-L / 2, L / 2, -W / 2, W / 2, z0, z0 + t)
        hd = self.v(it, "hole_d")
        if self.holes(it) and hd:
            pcb = pcb - _holes(self.holes(it), hd, t + 1, z0 + t + 0.5)
        h = self.v(it, "height", 0)
        if h and h > t:
            inset = 1.0
            pcb = pcb + _box(-L / 2 + inset, L / 2 - inset, -W / 2 + inset, W / 2 - inset, z0 + t, z0 + max(h, t + 0.5))
        return self._part(it, pcb)

    def mating_dims(self, it, depth):
        m = self.mount(it)
        s = self.screw(it)
        out = {"mount": C._dim(0, m, COMPUTED, "")}
        if m == "insert" and s in C.INSERTS:
            od, L, hole, wall = C.INSERTS[s]
            out["hole_d"] = C._dim(hole, C.INSERT_SOURCE + f" (recommended hole, {s})")
            out["depth"] = C._dim(L + 1.0, "insert length + 1 mm (assumed)", COMPUTED)
        elif m == "clearance" and s:
            d, src = _screw_clear(s, it.get("fit") or "normal")
            out["hole_d"] = C._dim(d, src + f" for {s}")
        elif m == "hole" and self.v(it, "hole_d"):
            out["hole_d"] = self.dim(it, "hole_d")
        return out

    def mating(self, it, depth):
        from . import parts
        m = self.mount(it)
        pts = self.holes(it)
        if m == "none" or not pts:
            return None
        s = self.screw(it)
        if m == "insert":
            if s not in C.INSERTS:
                raise _err(f"No heat-set insert in the table for {s or 'this board'}'s screws.", "Use mount=clearance or hole.")
            pk = parts.heat_insert_pocket(s)
            if pk["depth"] > depth:
                raise _err(f"The insert pocket ({pk['depth']:.1f} mm) is deeper than the host ({depth:.1f} mm).",
                           "Use thicker bosses, or mount=clearance.")
            from build123d import Pos
            shape = None
            for x, y in pts:
                c = Pos(x, y, 0) * pk.shape
                shape = c if shape is None else shape + c
            return self._cut(it, shape, depth)
        if m == "clearance" and not s:
            raise _err("No screw size is recorded for this board.", "Use mount=hole (the board's own hole size).")
        d = self.mating_dims(it, depth).get("hole_d")
        if not d:
            raise _err("This board's hole size is not in the table.", "Use mount=none.")
        return self._cut(it, _holes(pts, d["value"], depth), depth)

    def default_depth(self, it):
        s = self.screw(it)
        return C.INSERTS[s][1] + 3.0 if self.mount(it) == "insert" and s in C.INSERTS else 5.0

    def gap_rows(self, it, depth):
        md = self.mating_dims(it, depth)
        hd = self.v(it, "hole_d")
        if "hole_d" in md and hd and self.mount(it) != "insert":
            return [("mounting hole", hd, md["hole_d"]["value"], "board's hole over the host's hole")]
        return []


# ---- servos ---------------------------------------------------------------------------------------------------------
class Servo(Maker):
    fam = "servo"
    id, label, standard, category = "servo", "Hobby servo (TowerPro)", "TowerPro", "motion"
    keywords = ("servo", "sg90", "mg996r", "towerpro", "9g", "rc servo")
    mate = "clearance"
    options = {"clearance": _num_opt(0.25, 0, 2, "Added per side to the body for its cut-out (assumed).")}
    model_note = ("body and mounting tabs; the output shaft, horn and the tab screw holes are not modelled: no source read "
                  "gives the shaft position or the tab holes")

    def build(self, it):
        L, W, H, span, tz, tt = (self.v(it, k) for k in ("length", "width", "height", "tab_span", "tab_z", "tab_t"))
        # tabs rest on the surface (z = 0 is the tabs' underside); the body goes through the host
        body = _box(-L / 2, L / 2, -W / 2, W / 2, -tz, H - tz)
        tabs = _box(-span / 2, span / 2, -W / 2, W / 2, 0, tt)
        return self._part(it, body + tabs)

    def mating_dims(self, it, depth):
        c = float(it.get("clearance") if it.get("clearance") is not None else 0.25)
        return {"cutout_l": C._dim(self.v(it, "length") + 2 * c, f"body length + 2 × {c:g} mm (assumed)", COMPUTED),
                "cutout_w": C._dim(self.v(it, "width") + 2 * c, f"body width + 2 × {c:g} mm (assumed)", COMPUTED),
                "tab_holes": C._dim(0, "not cut: the tab hole positions are not in any source read", ASSUMED, "")}

    def mating(self, it, depth):
        md = self.mating_dims(it, depth)
        a, b = md["cutout_l"]["value"] / 2, md["cutout_w"]["value"] / 2
        return self._cut(it, _box(-a, a, -b, b, -depth - 0.2, 0.2), depth, md)

    def default_depth(self, it):
        return 3.0

    def gap_rows(self, it, depth):
        md = self.mating_dims(it, depth)
        return [("body length", self.v(it, "length"), md["cutout_l"]["value"], "body in the cut-out"),
                ("body width", self.v(it, "width"), md["cutout_w"]["value"], "body in the cut-out")]


# ---- fans -----------------------------------------------------------------------------------------------------------
class Fan(Maker):
    fam = "fan"
    id, label, standard, category = "fan", "Fan (axial 4010, blower 5015)", "maker datasheet", "electronics"
    keywords = ("fan", "4010", "5015", "blower", "radial", "axial", "cooling", "sunon")
    mate = "clearance"
    options = {"screw": {"default": "M4", "choices": ("M3", "M4"), "doc": "Screw through the fan's holes (yours)."},
               "fit": FIT,
               "air_d": _num_opt(0.0, 0, 60, "Air opening through the host under an axial fan (0: frame − 2 mm, assumed).")}
    model_note = "frame envelope with its mounting holes; blades, hub and the blower's scroll are not modelled"

    def frame(self, it) -> tuple:
        w = self.v(it, "width")
        if self.entry(it)["kind"] == "blower":
            hl, ht = self.v(it, "hub_left"), self.v(it, "hub_top")
            return (-hl, w - hl, -(w - ht), ht)
        return (-w / 2, w / 2, -w / 2, w / 2)

    def build(self, it):
        from build123d import Cylinder, Pos
        from . import parts
        x0, x1, y0, y1 = self.frame(it)
        t = self.v(it, "thickness")
        shape = _box(x0, x1, y0, y1, 0, t)
        shape = shape - _holes([tuple(p) for p in self.entry(it)["holes"]], self.v(it, "hole_d"), t + 1, t + 0.5)
        if self.entry(it)["kind"] == "axial":
            shape = shape - Pos(0, 0, 1) * Cylinder((self.v(it, "width") - 4) / 2, t - 2, align=parts.BOTTOM)
        return self._part(it, shape)

    def mating_dims(self, it, depth):
        d, src = _screw_clear(it.get("screw") or "M4", it.get("fit") or "normal")
        out = {"hole_d": C._dim(d, src + f" for {it.get('screw') or 'M4'} (your screw)")}
        if self.entry(it)["kind"] == "axial":
            a = float(it.get("air_d") or 0) or self.v(it, "width") - 2
            out["air_d"] = C._dim(a, "yours" if it.get("air_d") else "frame − 2 mm (assumed)", ASSUMED)
        return out

    def mating(self, it, depth):
        md = self.mating_dims(it, depth)
        shape = _holes([tuple(p) for p in self.entry(it)["holes"]], md["hole_d"]["value"], depth)
        if "air_d" in md:
            shape = shape + _holes([(0, 0)], md["air_d"]["value"], depth)
        return self._cut(it, shape, depth, md)

    def gap_rows(self, it, depth):
        s = float((it.get("screw") or "M4")[1:])
        return [("screw", s, self.mating_dims(it, depth)["hole_d"]["value"], "screw in the clearance hole")]


# ---- switches -------------------------------------------------------------------------------------------------------
class MicroSwitch(Maker):
    fam = "micro_switch"
    id, label, standard, category = "micro_switch", "Micro switch (Omron basic switch)", "Omron", "electronics"
    keywords = ("micro switch", "microswitch", "limit switch", "endstop", "ss-5", "d2f", "omron", "switch")
    mate = "clearance"
    options = {}
    model_note = "body lying on its side with its two mounting holes; plunger and terminals not modelled"

    def pts(self, it):
        L, H = self.v(it, "length"), self.v(it, "height")
        return [(x - L / 2, y - H / 2) for x, y in self.entry(it)["holes"]]

    def build(self, it):
        L, H, W = self.v(it, "length"), self.v(it, "height"), self.v(it, "width")
        shape = _box(-L / 2, L / 2, -H / 2, H / 2, 0, W) - _holes(self.pts(it), self.v(it, "hole_d"), W + 1, W + 0.5)
        return self._part(it, shape)

    def mating_dims(self, it, depth):
        if self.has(it, "panel_hole_d"):
            return {"hole_d": self.dim(it, "panel_hole_d")}
        d, src = _screw_clear("M2", "normal")
        return {"hole_d": C._dim(d, src + " for M2 (the Ø2 mounting holes)")}

    def mating(self, it, depth):
        return self._cut(it, _holes(self.pts(it), self.mating_dims(it, depth)["hole_d"]["value"], depth), depth)

    def gap_rows(self, it, depth):
        return [("mounting hole", self.v(it, "hole_d"), self.mating_dims(it, depth)["hole_d"]["value"],
                 "switch hole over the host's hole")]


class TactSwitch(Maker):
    fam = "tact_switch"
    id, label, standard, category = "tact_switch", "Tactile push button (Omron B3F)", "Omron B3F", "electronics"
    keywords = ("button", "tactile", "tact", "push button", "b3f", "6x6", "12x12", "omron")
    mate = "clearance"
    options = {"clearance": _num_opt(0.2, 0, 2, "Added per side to the plunger for its hole (assumed).")}
    model_note = "body and plunger; under the host, on its far face, the plunger in its hole (press it with a cap)"

    def build(self, it):
        from build123d import Cylinder
        from . import parts
        L, W, H, bh, pd = (self.v(it, k) for k in ("length", "width", "height", "body_h", "plunger_d"))
        body = _box(-L / 2, L / 2, -W / 2, W / 2, -bh, 0)
        plunger = Cylinder(pd / 2, H - bh, align=parts.BOTTOM)
        return self._part(it, body + plunger)

    def fitted_z(self, it):
        return None

    def mating_dims(self, it, depth):
        c = float(it.get("clearance") if it.get("clearance") is not None else 0.2)
        return {"plunger_hole_d": C._dim(self.v(it, "plunger_d") + 2 * c, f"plunger + 2 × {c:g} mm (assumed)", COMPUTED)}

    def mating(self, it, depth):
        return self._cut(it, _holes([(0, 0)], self.mating_dims(it, depth)["plunger_hole_d"]["value"], depth), depth)

    def gap_rows(self, it, depth):
        return [("plunger", self.v(it, "plunger_d"), self.mating_dims(it, depth)["plunger_hole_d"]["value"], "plunger in its hole")]


# ---- DC barrel jacks ------------------------------------------------------------------------------------------------
class BarrelJack(Maker):
    fam = "barrel_jack"
    id, label, standard, category = "barrel_jack", "DC barrel jack", "Same Sky (CUI)", "electronics"
    keywords = ("barrel", "dc jack", "power jack", "pj-002a", "pj-011b", "5.5", "2.1", "2.5", "jack")
    mate = "clearance"
    options = {"clearance": _num_opt(0.2, 0, 1, "Added per side to the panel hole (assumed)."),
               "plug_hole": _num_opt(9.0, 6, 16, "Hole in the wall for the plug of a PCB jack (assumed: check your plug).")}
    model_note = "body envelope, thread or bore; contacts and terminals not modelled"

    def kind(self, it):
        return self.entry(it)["kind"]

    def build(self, it):
        from build123d import Box, Cylinder, Pos
        from . import parts
        if self.kind(it) == "panel":
            th, fl, fd, ft, tl, L = (self.v(it, k) for k in ("thread", "flats", "flange_d", "flange_t", "thread_l", "length"))
            thread = (Cylinder(th / 2, tl, align=parts.TOP) & Box(fl, th + 1, tl, align=parts.TOP))
            body = Pos(0, 0, -tl) * Cylinder(fd / 2 - 1.5, max(L - tl - ft, 1.0), align=parts.TOP)
            shape = Cylinder(fd / 2, ft, align=parts.BOTTOM) + thread + body
            return self._part(it, shape)
        w, h, L, axis = (self.v(it, k) for k in ("width", "height", "length", "axis_z"))
        # behind the wall: the front face at z = 0 (moved onto the wall's far face), the body inside along -Z
        shape = _box(-w / 2, w / 2, -axis, h - axis, -L, 0) - Pos(0, 0, 0.01) * Cylinder(self.v(it, "bore") / 2, 9.5, align=parts.TOP)
        return self._part(it, shape)

    def fitted_z(self, it):
        return 0.0 if self.kind(it) == "panel" else None

    def mating_dims(self, it, depth):
        c = float(it.get("clearance") if it.get("clearance") is not None else 0.2)
        if self.kind(it) == "panel":
            return {"hole_d": C._dim(self.v(it, "thread") + 2 * c, f"M13 thread + 2 × {c:g} mm (assumed)", COMPUTED),
                    "flats": C._dim(self.v(it, "flats") + 2 * c, f"bushing flats + 2 × {c:g} mm (assumed): keeps it from turning", COMPUTED)}
        return {"plug_hole_d": C._dim(float(it.get("plug_hole") or 9.0), "the plug's sleeve: assumed, check your plug", ASSUMED)}

    def mating(self, it, depth):
        from build123d import Box, Cylinder, Pos
        from . import parts
        md = self.mating_dims(it, depth)
        if self.kind(it) == "panel":
            d, f = md["hole_d"]["value"], md["flats"]["value"]
            shape = Pos(0, 0, parts.OVERSHOOT) * (Cylinder(d / 2, depth + 2 * parts.OVERSHOOT, align=parts.TOP)
                                                  & Box(f, d + 1, depth + 2 * parts.OVERSHOOT, align=parts.TOP))
            return self._cut(it, shape, depth, md)
        return self._cut(it, _holes([(0, 0)], md["plug_hole_d"]["value"], depth), depth, md)

    def gap_rows(self, it, depth):
        md = self.mating_dims(it, depth)
        if self.kind(it) == "panel":
            return [("thread", self.v(it, "thread"), md["hole_d"]["value"], "thread in the panel hole"),
                    ("flats", self.v(it, "flats"), md["flats"]["value"], "bushing flats in the double-D hole")]
        return []


MAKER_FAMILIES = (TSlotProfile, TSlotNut, CornerBracket, MGNRail, MGNBlock, Bearing68, GT2Idler, Board, Servo, Fan,
                  MicroSwitch, TactSwitch, BarrelJack)


def register(families: dict) -> None:
    """Add the maker families to form.catalog's FAMILIES (and the small NEMA frames to its NEMA family)."""
    families["nema"] = NemaFrames()
    for cls in MAKER_FAMILIES:
        f = cls()
        families[f.id] = f
