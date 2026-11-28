"""The motor mount the home page's tour draws: a NEMA 17 mount for a 2020 rail, machined from 6061-T6. Its source is
this file; site/tools/export_mount.py builds it in Form Studio's engine and studies it. Millimetres; the base's
front-left-bottom corner at the origin, the upright at the back (+Y)."""
from build123d import Align, Axis, Box, Cylinder, Plane, Polygon, Pos, Rot, extrude

from form import craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param

LOW = (Align.MIN, Align.MIN, Align.MIN)


class Design(FeatureDesign):
    title, summary = "Motor mount", ("A NEMA 17 motor mount for a 2020 rail: a base plate with two slots, an upright "
                                     "with the motor's pilot bore and screws, two gussets and a root fillet.")
    params = [
        Param("w", "Width", 56, 40, 90, 0.5, "mm", "brief", "base"),
        Param("d", "Base depth", 52, 40, 90, 0.5, "mm", "brief", "base"),
        Param("t", "Wall", 6, 4, 10, 0.5, "mm", "form", "base"),
        Param("h", "Height", 62, 50, 90, 0.5, "mm", "brief", "upright"),
        Param("g", "Gusset thickness", 5, 3, 10, 0.5, "mm", "form", "gussets"),
        Param("bore", "Pilot bore", 22, 16, 30, 0.1, "mm", "interface", "bore"),
        Param("screw", "Motor screws", 3.4, 2.5, 5, 0.1, "mm", "interface", "screws"),
        Param("pitch", "Screw square", 31, 26, 40, 0.5, "mm", "interface", "screws"),
        Param("slot_w", "Slot width", 5.5, 4, 8, 0.1, "mm", "interface", "slots"),
        Param("slot_l", "Slot length", 16, 8, 24, 0.5, "mm", "interface", "slots"),
        Param("r", "Root fillet", 4, 1, 6, 0.5, "mm", "form", "fillet"),
    ]

    def setup(self, v):
        return {"zc": v["t"] + (v["h"] - v["t"]) * 30 / 56}       # the bore's height: 36 at the defaults

    @feature("Base plate")
    def base(self, v, body):
        return Box(v["w"], v["d"], v["t"], align=LOW)

    @feature("Upright")
    def upright(self, v, body):
        return craft.safe_union(body, Pos(0, v["d"] - v["t"], v["t"] - 0.01) * Box(v["w"], v["t"], v["h"] - v["t"] + 0.01, align=LOW))

    @feature("Gussets")
    def gussets(self, v, body):
        y1, z0, top = v["d"] - v["t"], v["t"], v["h"] - 6
        tri = Polygon((v["t"], z0), (y1 + 0.01, z0), (y1 + 0.01, top), align=None)
        for x0 in (0, v["w"] - v["g"]):
            body = craft.safe_union(body, extrude(Plane.YZ.offset(x0) * tri, amount=v["g"]))
        return body

    @feature("Pilot bore", role="interface")
    def bore(self, v, body):
        zc = self.ctx["zc"]
        return body - Pos(v["w"] / 2, v["d"] + 1, zc) * Rot(90, 0, 0) * Cylinder(v["bore"] / 2, v["t"] + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))

    @feature("Motor screws", role="interface")
    def screws(self, v, body):
        zc, s = self.ctx["zc"], v["pitch"] / 2
        for dx, dz in ((-s, -s), (s, -s), (s, s), (-s, s)):
            body = body - Pos(v["w"] / 2 + dx, v["d"] + 1, zc + dz) * Rot(90, 0, 0) * Cylinder(v["screw"] / 2, v["t"] + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
        return body

    @feature("Base slots", role="interface")
    def slots(self, v, body):
        yc, r, straight = 24, v["slot_w"] / 2, v["slot_l"] - v["slot_w"]
        for x in (14, v["w"] - 14):
            cut = Pos(x, yc, -1) * Box(v["slot_w"], straight, v["t"] + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
            for dy in (-straight / 2, straight / 2):
                cut = cut + Pos(x, yc + dy, -1) * Cylinder(r, v["t"] + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
            body = body - cut
        return body

    @feature("Root fillet", role="structure")
    def fillet(self, v, body):
        y, z = v["d"] - v["t"], v["t"]
        root = [e for e in body.edges().filter_by(Axis.X)
                if abs(e.center().Y - y) < 0.05 and abs(e.center().Z - z) < 0.05 and e.length > v["w"] - 2 * v["g"] - 1]
        return craft.safe_fillet(body, root, v["r"])
