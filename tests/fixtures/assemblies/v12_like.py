"""A V12-like engine assembly for measuring large designs (tests/test_large_assemblies.py, scripts/measure_large.py):
a block, a crankshaft, two heads, and the parts a V12 has many of: 12 pistons, 12 wrist pins, 12 connecting rods,
24 rod bolts, 48 valves, 48 valve springs and 48 head bolts (208 solids). Not an engine drawing: sizes are round
numbers. Pistons and rods are built again for each cylinder (new geometry each time, as a loop that calls a
function writes them); pins, bolts, valves and springs are one shape moved into place (shared geometry). The banks
stand at +-30 degrees, so the copies are turned as well as moved."""
import math

from build123d import Align, Box, Compound, Cylinder, Pos, Rot

from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param

UP = (Align.CENTER, Align.CENTER, Align.MIN)
BANK = 30.0                   # each bank leans this many degrees from vertical
PITCH = 110.0                 # cylinder spacing along the crank


def _pack(body, new):
    old = list(body.solids()) if body is not None else []
    return Compound(old + list(new))


def _bank_frames(v):
    """(x along the crank, bank angle) of the 12 cylinders: two banks of six."""
    out = []
    for side in (-1, 1):
        for k in range(6):
            out.append(((k - 2.5) * PITCH + (side + 1) * 0.0, side * BANK))
    return out


def _at(x, ang, along):
    """Placement of a part `along` mm up the bore of the cylinder at x, bank angle ang (degrees)."""
    a = math.radians(ang)
    return Pos(x, -along * math.sin(a), along * math.cos(a)) * Rot(ang, 0, 0)


def _piston(v):
    r = v["bore"] / 2
    p = Cylinder(r, 60, align=UP)
    p -= Pos(0, 0, 58) * Cylinder(r * 0.6, 4, align=UP)                    # crown dish
    for z in (44, 48, 52):                                                  # ring grooves
        p -= Pos(0, 0, z) * (Cylinder(r + 1, 2, align=UP) - Cylinder(r - 2.5, 2, align=UP))
    p -= Pos(0, 0, 25) * Rot(0, 90, 0) * Cylinder(11, 2 * r + 2)            # wrist pin bore
    p -= Pos(0, 0, -1) * Cylinder(r - 6, 36, align=UP)                      # skirt hollow
    return p


def _rod(v):
    big = Cylinder(28, 24, align=(Align.CENTER, Align.CENTER, Align.CENTER)) - Cylinder(20, 30, align=(Align.CENTER, Align.CENTER, Align.CENTER))
    small = Pos(0, 0, v["rod_len"]) * Rot(0, 90, 0) * (Cylinder(16, 22) - Cylinder(11, 30))
    beam = Pos(0, 0, (v["rod_len"] - 2) / 2) * Box(22, 14, v["rod_len"] - 22)        # z 10 .. rod_len - 12
    rod = Rot(0, 90, 0) * big + small + beam
    return rod - Pos(0, 0, v["rod_len"] / 2) * Box(30, 6, v["rod_len"] - 80)


class Design(FeatureDesign):
    title = "V12-like engine (measurement fixture)"
    summary = "A block, crankshaft and heads with 12 pistons, pins and rods, and 48 valves, springs and head bolts."
    solids = 208
    refine = False
    params = [
        Param("bore", "Bore", 84.0, 60.0, 100.0, 1.0, "mm", "form", "pistons"),
        Param("rod_len", "Rod length", 150.0, 120.0, 180.0, 1.0, "mm", "form", "rods"),
    ]

    @feature("Block", parts=1)
    def block(self, v, body):
        b = Pos(0, 0, -120) * Box(6 * PITCH + 60, 360, 220, align=UP)
        b -= Pos(0, 0, -130) * Box(6 * PITCH + 20, 200, 120, align=UP)      # crankcase
        return Compound([b])

    @feature("Crankshaft", parts=1)
    def crank(self, v, body):
        c = Rot(0, 90, 0) * Cylinder(30, 6 * PITCH + 120)
        for k in range(6):
            c += Pos((k - 2.5) * PITCH, 0, 0) * Box(20, 110, 110)
        return _pack(body, [c])

    @feature("Pistons", parts=12)
    def pistons(self, v, body):
        return _pack(body, [_at(x, a, 260) * _piston(v) for x, a in _bank_frames(v)])

    @feature("Wrist pins", parts=12)
    def pins(self, v, body):
        pin = Rot(0, 90, 0) * (Cylinder(10.9, 70) - Cylinder(6, 72))
        return _pack(body, [_at(x, a, 285) * pin for x, a in _bank_frames(v)])

    @feature("Connecting rods", parts=12)
    def rods(self, v, body):
        return _pack(body, [_at(x, a, 135) * Pos(0, 0, -v["rod_len"]) * _rod(v) for x, a in _bank_frames(v)])

    @feature("Rod bolts", parts=24)
    def rod_bolts(self, v, body):
        bolt = Cylinder(4, 40, align=UP) + Pos(0, 0, 40) * Cylinder(7, 6, align=UP)
        out = []
        for x, a in _bank_frames(v):
            for dx in (-34, 34):
                out.append(_at(x, a, 115) * Pos(0, dx, 0) * Rot(0, 0, 0) * bolt)
        return _pack(body, out)

    @feature("Heads", parts=2)
    def heads(self, v, body):
        out = []
        for side in (-1, 1):
            h = Box(6 * PITCH + 60, 150, 90, align=UP)
            for k in range(6):
                for dy in (-22, 22):
                    for dx in (-18, 18):
                        h -= Pos((k - 2.5) * PITCH + dx, dy, -1) * Cylinder(6, 92, align=UP)
            out.append(_at(0, side * BANK, 360) * h)
        return _pack(body, out)

    @feature("Valves", parts=48)
    def valves(self, v, body):
        valve = Cylinder(4, 110, align=UP) + Cylinder(16, 4, align=UP) + Pos(0, 0, 4) * Cylinder(8, 6, align=UP)
        out = []
        for x, a in _bank_frames(v):
            for dy in (-22, 22):
                for dx in (-18, 18):
                    out.append(_at(x + dx, a, 358) * Pos(0, dy, 0) * valve)
        return _pack(body, out)

    @feature("Valve springs", parts=48)
    def springs(self, v, body):
        s = Cylinder(11, 40, align=UP) - Pos(0, 0, -1) * Cylinder(8, 42, align=UP)
        for k in range(5):
            s -= Pos(0, 0, 4 + 7 * k) * Rot(0, 0, 37 * k) * Box(30, 6, 2.5, align=(Align.MIN, Align.CENTER, Align.MIN))
        out = []
        for x, a in _bank_frames(v):
            for dy in (-22, 22):
                for dx in (-18, 18):
                    out.append(_at(x + dx, a, 452) * Pos(0, dy, 0) * s)
        return _pack(body, out)

    @feature("Head bolts", parts=48)
    def head_bolts(self, v, body):
        bolt = Cylinder(5, 70, align=UP) + Pos(0, 0, 70) * Cylinder(9, 8, align=UP)
        out = []
        for side in (-1, 1):
            for k in range(6):
                for dy in (-60, 60):
                    for dx in (-50, 50):
                        if len(out) < 48:
                            out.append(_at((k - 2.5) * PITCH + dx * 0.5, side * BANK, 360) * Pos(0, dy, 0) * bolt)
        return _pack(body, out)
