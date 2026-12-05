"""Lifting keeps the design's numbers and leaves the code's (form/lift.py).

The sources are what agents wrote in the head-to-head runs (2026-12-04), before the lift. On those runs the lift made
a parameter of every literal: a quarter turn that only points a cylinder (holes_rot_x_angle 90), a multiplier of
another parameter (holes_cylinder_height_offset 4, a "4 mm" that was 4 x the flange), the overcut that lets a hole go
through (2 mm on the cylinder, -1 on its start), signs of a corner list, and the outlines of topology pockets. The
judges named those parameters in 13 of 32 verdicts. What must stay: sizes, positions, counts and angles, named after
what they are.
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FORM_SKIP_UI", "1")

from form import lift  # noqa: E402

HEAD = '''from build123d import Align, Axis, Box, Cone, Cylinder, Plane, Polygon, Pos, Rot, extrude
from form import craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param

MIN = (Align.CENTER, Align.MIN, Align.MIN)
'''

# e10_strength2: the cantilever shelf support, as the agent wrote it
CANTILEVER = HEAD + '''

class Design(FeatureDesign):
    title = "Cantilever shelf support"
    params = [Param("length", "Length from wall", 150, 80, 300, 1, "mm", "brief", "arm"),
              Param("w", "Arm width", 30, 15, 60, 1, "mm", "brief", "arm"),
              Param("h", "Height at wall", 40, 20, 80, 1, "mm", "brief", "arm"),
              Param("tip_h", "Height at tip", 15, 8, 40, 1, "mm", "form", "arm"),
              Param("flange_w", "Flange width", 74, 50, 120, 1, "mm", "form", "flange"),
              Param("flange_t", "Flange thickness", 10, 6, 20, 0.5, "mm", "form", "flange"),
              Param("hole_pitch", "Screw spacing", 52, 30, 100, 1, "mm", "interface", "holes"),
              Param("hole_d", "M6 clearance hole", 6.6, 6.4, 7.0, 0.1, "mm", "interface", "holes")]

    @feature("Arm")
    def arm(self, v, body):
        L, h, th = v["length"], v["h"], v["tip_h"]
        prof = Polygon((0, 0), (L, h - th), (L, h), (0, h), align=None)
        arm = extrude(Plane.YZ * prof, amount=v["w"])
        return Pos(-v["w"] / 2, 0, 0) * arm

    @feature("Wall flange")
    def flange(self, v, body):
        return craft.safe_union(body, Box(v["flange_w"], v["flange_t"], v["h"], align=MIN))

    @feature("Screw holes", role="interface")
    def holes(self, v, body):
        for x in (-v["hole_pitch"] / 2, v["hole_pitch"] / 2):
            body = body - Pos(x, 0, v["h"] / 2) * Rot(90, 0, 0) * Cylinder(v["hole_d"] / 2, 4 * v["flange_t"])
        return body

    @feature("Root fillet", role="structure")
    def root_fillet(self, v, body):
        es = [e for e in body.edges().filter_by(Axis.X) if abs(e.center().Y - v["flange_t"]) < 0.05]
        return craft.safe_fillet(body, es, 4)
'''

# g03_orientlight: the braced shelf bracket's countersunk holes; b07_dxf: the corner holes
BRACKET = HEAD + '''

class Design(FeatureDesign):
    title = "Shelf bracket"
    params = [Param("t", "Thickness", 5, 3, 12, 0.5, "mm", "brief", "leg"),
              Param("w", "Width", 20, 10, 60, 1, "mm", "brief", "leg"),
              Param("hole_d", "M4 clearance hole", 4.5, 4.3, 4.8, 0.1, "mm", "interface", "holes"),
              Param("csk_d", "Countersink diameter", 9, 8, 10, 0.1, "mm", "interface", "holes"),
              Param("z1", "Lower hole height", 6, 4, 50, 0.5, "mm", "form", "holes")]

    @feature("Wall leg")
    def leg(self, v, body):
        return Box(v["t"], v["w"], 60, align=(Align.MIN, Align.CENTER, Align.MIN))

    @feature("Screw holes", role="interface")
    def holes(self, v, body):
        t, rh, rc = v["t"], v["hole_d"] / 2, v["csk_d"] / 2
        for z in (v["z1"], 17):
            body = body - Pos(-1, 0, z) * Rot(0, 90, 0) * Cylinder(rh, t + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
            depth = rc - rh
            body = body - Pos(t - depth, 0, z) * Rot(0, 90, 0) * Cone(rh, rc + 0.5, depth + 0.5,
                                                                    align=(Align.CENTER, Align.CENTER, Align.MIN))
        return body

    @feature("Corner holes", role="interface")
    def corner_holes(self, v, body):
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            body = body - Pos(sx * 2, sy * 6, 30) * Cylinder(1.2, 50)
        return body

    @feature("Ribs")
    def ribs(self, v, body):
        tab_t, tab_len, tab_w = 1.0, 4.0, 8.0
        for i in range(3):
            body = body + Pos(v["t"] + tab_len / 2, 0, 10 + i * 12) * Box(tab_len, tab_w, tab_t)
        for k in range(2):
            body = body + Pos(v["t"], 0, 50 + k) * Box(1, 1, 1)
        return body

    @feature("Look")
    def look(self, v, body):
        colour = (0.8, 0.2, 0.1)
        return body
'''


def sites(src):
    return {s["key"]: s["literal"] for s in lift.plan(src)["sites"]}


def skipped(src):
    return [(s["feature"], s["literal"], s["why"]) for s in lift.plan(src)["skipped"]]


class WhatIsLifted(unittest.TestCase):
    def test_the_cantilever_keeps_its_fillet_and_nothing_else(self):
        got = sites(CANTILEVER)
        self.assertEqual(got, {"root_fillet_safe_fillet_radius": "4"})       # was arg3, now the radius it is
        why = {(f, lit): w for f, lit, w in skipped(CANTILEVER)}
        self.assertIn("quarter turn", why[("holes", "90")])                 # was holes_rot_x_angle
        self.assertIn("ratio", why[("holes", "4")])                         # was holes_cylinder_height_offset
        self.assertIn("test", why[("root_fillet", "0.05")])

    def test_the_bracket_keeps_sizes_positions_and_counts(self):
        got = sites(BRACKET)
        # the hole's second height, the corner hole and its depth, the tabs' sizes and their pitch and start, the
        # rib count: each named after the variable or argument it is
        self.assertEqual(got.get("holes_z"), "17")
        self.assertEqual(got.get("corner_holes_cylinder_radius"), "1.2")
        self.assertEqual(got.get("corner_holes_cylinder_height"), "50")
        self.assertEqual({got.get(k) for k in ("ribs_tab_t", "ribs_tab_len", "ribs_tab_w")}, {"1.0", "4.0", "8.0"})
        self.assertEqual(got.get("ribs_range_count"), "3")
        self.assertIn("12", got.values())                                   # i * 12: a pitch, not a ratio
        for junk in ("holes_pos_x", "holes_cylinder_height_offset", "holes_cone_top_radius_offset",
                     "holes_cone_height_offset", "holes_rot_y_angle", "corner_holes_sx", "corner_holes_value"):
            self.assertNotIn(junk, got)
        self.assertFalse([k for k in got if k.endswith(("_value", "_number")) or "_arg" in k], got)
        why: dict = {}                                                      # every reason given to a literal
        for f, lit, w in skipped(BRACKET):
            why[(f, lit)] = why.get((f, lit), "") + " | " + w
        self.assertIn("overcut", why[("holes", "-1")])
        self.assertIn("overcut", why[("holes", "2")])
        self.assertIn("overcut", why[("holes", "0.5")])
        self.assertIn("sign", why[("corner_holes", "-1")])
        self.assertIn("one or two sides", why[("ribs", "2")])
        self.assertIn("colour", why[("look", "0.8")])

    def test_a_trimming_tools_allowance_is_not_a_parameter(self):
        # 10_sheetmetal: the bends' quarter rings were clipped by Box(L + 2, R, R); lift made the 2 a parameter
        # "bends_box_length_offset". An allowance that lets a tool reach past what it trims (either side of &) is
        # not a design size; a size inside the same tool, or a trim that shrinks it (L - 2), still is.
        src = HEAD + """
class Design(FeatureDesign):
    params = [Param("L", "Length", 80, 30, 200), Param("r", "Radius", 1.5, 0.5, 6), Param("t", "Thickness", 1.5, 0.5, 4)]

    @feature("Bends")
    def bends(self, v, body):
        R = v["r"] + v["t"]
        ring = Rot(0, 90, 0) * (Cylinder(R, v["L"]) - Cylinder(v["r"], v["L"] + 2))
        clip = Pos(0, 3, 0) * Box(v["L"] + 2, R, R)
        return ring & clip

    @feature("Trim")
    def trim(self, v, body):
        return body & Box(v["L"] - 2, 40, 40)

    @feature("Pad")
    def pad(self, v, body):
        body &= Box(v["L"] + 1.5, 30, 12)
        return body
"""
        got = sites(src)
        self.assertNotIn("bends_box_length_offset", got)
        self.assertNotIn("pad_box_length_offset", got)
        self.assertIn("trim_box_length_offset", got)                     # L - 2 makes the tool smaller: a size
        self.assertEqual(got.get("pad_box_height"), "12")
        bends = [w for f, lit, w in skipped(src) if (f, lit) == ("bends", "2")]
        self.assertTrue(any("trimming tool" in w for w in bends), bends)
        self.assertTrue(any("overcut" in w for w in bends), bends)            # the inner cylinder's L + 2

    def test_sizes_given_to_variables_are_not_forced_whole(self):
        out = lift.lift(BRACKET)
        self.assertIn('tab_t, tab_len, tab_w = v["ribs_tab_t"], v["ribs_tab_len"], v["ribs_tab_w"]', out["source"])
        self.assertIn('range(int(v["ribs_range_count"]))', out["source"])

    def test_a_topology_pocket_is_left_as_written(self):
        src = CANTILEVER.replace('''    @feature("Root fillet"''', '''    @feature("Lightening pocket 1", role="structure")
    def topo_pocket_1(self, v, body):
        from form.topo import cad
        outline = [(2.109, 1.150), (27.135, 1.165), (29.501, 5.764)]
        frame = {"origin": (0, 0, 0), "x": (0, 0, 1), "z": (0, 1, 0), "lo": -10, "hi": 10}
        return cad.pocket(body, frame, outline, 0, 1, 0)

    @feature("Root fillet"''')
        self.assertFalse([k for k in sites(src) if k.startswith("topo_pocket_1")])
        self.assertIn("topology optimisation", next(w for f, _lit, w in skipped(src) if f == "topo_pocket_1"))

    def test_the_lifted_design_is_the_same_code_with_reads(self):
        out = lift.lift(CANTILEVER)
        self.assertEqual(out["params"], ["root_fillet_safe_fillet_radius"])
        self.assertIn('craft.safe_fillet(body, es, v["root_fillet_safe_fillet_radius"])', out["source"])
        self.assertIn("Rot(90, 0, 0)", out["source"])
        self.assertIn('4 * v["flange_t"]', out["source"])
        self.assertEqual(lift.opt_in(lift.unlift(out["source"])).strip(), CANTILEVER.strip())


if __name__ == "__main__":
    unittest.main()
