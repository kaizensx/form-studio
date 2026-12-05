"""CAM (form/cam): toolpaths for a 3-axis mill, posted, read back, and measured on a stock simulation.

What is proved here, each against a number known in advance:

* **Drop-cutter** against analytic surfaces: flat, ball, bull-nose, drill and chamfer tools on a sphere and on an
  inclined plane, within the tessellation's own sag.
* **Cycle time** against hand calculation: one long move, a move too short to reach its feed, two collinear moves,
  a right-angle corner at the junction-deviation speed, exact stop, a rapid.
* **Posts**: for Grbl, LinuxCNC, Fanuc, Haas and Marlin the posted file parses back to the same motion, in mm and
  in inches, with each dialect's own codes and none it does not accept.
* **Speeds and feeds**: chip load x flutes x RPM by hand, every row with its source, what has no source is assumed.
* **Stock simulation**: the volume a slot removes; a pocket's corners keep r²(1 − π/4) each; a ball's cusps on a
  pocket floor are within the scallop formula; planted gouges (0.2 mm into a wall, 0.08 mm under one cell, 0.3 mm
  into a floor) are found with their depth; a rapid through stock, a shank deeper than its flutes and a holder
  into the stock are found.
* **Operations**: adaptive clearing holds its engagement; a contour leaves its tabs; a deep hole is pecked; a
  chamfer is a declared edge break, not a gouge; 3D finishing on a dome leaves no gouge.
* **The project**: a plan and a program are current only for the revision, tools, options and post they were made
  for; G-code enters a release only simulated, current, with nothing assumed and a person's approval, labelled
  "simulated, not proven on a machine" until a physical result is recorded.
"""
import shutil
import atexit
import asyncio
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-cam-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from build123d import Align, Box, Cylinder, Pos, RectangleRounded, Sphere, chamfer, extrude  # noqa: E402

from form import cam, config  # noqa: E402
from form.cam import dropcutter, feeds, motion, paths, posts, sim, target, tools  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402

FLAT = {"kind": "flat", "d": 6, "flutes": 3, "flute_l": 18, "length": 30, "holder_d": 28, "holder_l": 30}
BALL = {"kind": "ball", "d": 6, "flutes": 2, "flute_l": 12, "length": 30, "holder_d": 28, "holder_l": 30}
DRILL = {"kind": "drill", "d": 5, "flute_l": 40, "length": 50}
CHAMFER = {"kind": "chamfer", "d": 6, "flutes": 3, "angle": 90, "flute_l": 3, "length": 30}
MACH = {"rapid": 3000, "accel": 500, "junction_deviation": 0.01, "max_feed": 3000, "max_rpm": 24000}
SPEC = {"rpm": 12000, "feed": 900, "plunge": 300}


def sphere_tris(Rs, n=90):
    th = np.linspace(0, math.pi / 2, n)
    ph = np.linspace(0, 2 * math.pi, 2 * n)
    T, P_ = np.meshgrid(th, ph, indexing="ij")
    P = np.stack([Rs * np.sin(T) * np.cos(P_), Rs * np.sin(T) * np.sin(P_), Rs * np.cos(T)], -1)
    a, b, c, d = (P[:-1, :-1].reshape(-1, 3), P[1:, :-1].reshape(-1, 3), P[1:, 1:].reshape(-1, 3), P[:-1, 1:].reshape(-1, 3))
    return np.concatenate([a, a]), np.concatenate([b, c]), np.concatenate([c, d])


def plane_tris(slope, half=30.0):
    """z = slope * x over a square."""
    p = np.array([[-half, -half, -half * slope], [half, -half, half * slope], [half, half, half * slope], [-half, half, -half * slope]])
    return p[[0, 0]], p[[1, 2]], p[[2, 3]]


def tris_of(shape):
    t = target.of_shape(shape)
    return t["tri"], t["holes"]


def run(shape, opts, dialect="grbl", **kw):
    tri, holes = tris_of(shape)
    plan = cam.make_plan(tri, holes, opts)
    s = plan["setups"][0]
    g = cam.post_setup(plan, s, dialect)
    r = cam.simulate_setup(plan, s, tri, g, dialect, **kw)
    return plan, s, g, r


class Tools(unittest.TestCase):
    def test_profiles(self):
        f, b = tools.make(FLAT), tools.make(BALL)
        bull = tools.make("8mm-bull-r2")
        dr, ch = tools.make("6mm-drill"), tools.make({"kind": "chamfer", "d": 6, "tip_d": 1})
        self.assertEqual(float(f.profile(2.0)), 0.0)
        self.assertAlmostEqual(float(b.profile(3.0)), 3.0)
        self.assertAlmostEqual(float(b.profile(1.5)), 3 - math.sqrt(9 - 2.25))
        self.assertEqual(float(bull.profile(2.0)), 0.0)                       # the flat of radius R − r
        self.assertAlmostEqual(float(bull.profile(4.0)), 2.0)
        self.assertAlmostEqual(float(dr.profile(3.0)), 3 / math.tan(math.radians(59)))   # a 118° point
        self.assertAlmostEqual(float(ch.profile(3.0)), 2.5)                   # 45° from a Ø1 flat
        self.assertTrue(np.isinf(f.profile(3.1)))

    def test_inside_is_the_distance_to_the_surface(self):
        b = tools.make(BALL)
        self.assertAlmostEqual(float(b.inside(0.0, 1.0)), 1.0, places=3)      # 1 mm above the tip of a ball
        self.assertAlmostEqual(float(b.inside(0.0, 3.0)), 3.0, places=3)
        self.assertEqual(float(b.inside(0.0, -0.1)), 0.0)                     # under the tip: outside
        f = tools.make(FLAT)
        self.assertAlmostEqual(float(f.inside(2.8, 5.0)), 0.2)                # 0.2 from the cylinder
        self.assertAlmostEqual(float(f.inside(1.0, 0.3)), 0.3)                # 0.3 above the end
        self.assertEqual(f.part(5), "cutter")
        self.assertEqual(f.part(20), "shank")
        self.assertEqual(f.part(31), "holder")
        self.assertAlmostEqual(float(f.envelope(10.0)), 30.0)                 # under the holder
        self.assertTrue(np.isinf(f.envelope(14.5)))

    def test_a_named_tool_is_assumed_and_a_described_one_is_not(self):
        self.assertEqual(tools.make("6mm-flat").provenance, "assumed")
        self.assertEqual(tools.make(FLAT).provenance, "specified")
        self.assertTrue(all(t.provenance == "assumed" for t in tools.library(None)))
        with self.assertRaises(StudioError):
            tools.make("a big one")


class DropCutter(unittest.TestCase):
    def test_on_a_sphere(self):
        Rs = 20.0
        m = dropcutter.Mesh(sphere_tris(Rs))
        # the tessellation lies inside the sphere by its chords' sag (one along each direction), seen along Z on
        # a slope of up to 52° where these points touch
        sag = (Rs * (1 - math.cos(math.pi / 2 / 89 / 2)) + Rs * (1 - math.cos(2 * math.pi / 179 / 2))) / math.cos(math.radians(52))
        rng = np.random.default_rng(3)
        xy = rng.uniform(-9, 9, (500, 2))
        d = np.hypot(xy[:, 0], xy[:, 1])
        for spec in ("6mm-flat", "6mm-ball", "8mm-bull-r2", "6mm-drill", "6mm-chamfer-90"):
            t = tools.make(spec)
            R = t.r
            z = m.drop(t, xy)
            if t.kind == "ball":
                ref = np.sqrt((Rs + R) ** 2 - d ** 2) - R
            elif t.kind == "flat":
                ref = np.where(d <= R, Rs, np.sqrt(Rs ** 2 - np.maximum(d - R, 0) ** 2))
            elif t.kind == "bull":
                rc, R1 = t.corner_r, R - t.corner_r
                ref = np.where(d <= R1, Rs, np.sqrt((Rs + rc) ** 2 - np.maximum(d - R1, 0) ** 2) - rc)
            else:                                                             # a cone: the best over its radius
                rr = np.linspace(0, R, 3001)
                ref = np.array([np.max(np.sqrt(np.maximum(Rs ** 2 - (dd - rr) ** 2, 0)) - t.profile(rr)) for dd in d])
            err = z - ref
            self.assertLessEqual(float(err.max()), 1e-6, spec)               # never above the true surface's answer
            self.assertGreaterEqual(float(err.min()), -sag, spec)

    def test_on_an_inclined_plane(self):
        for slope in (0.25, 1.0, 2.5):
            m = dropcutter.Mesh(plane_tris(slope))
            xy = np.array([[0.0, 0.0], [3.3, -2.0], [-7.0, 5.0]])
            k = math.sqrt(1 + slope * slope)
            for spec in ("6mm-flat", "6mm-ball", "8mm-bull-r2", "6mm-drill"):
                t = tools.make(spec)
                R = t.r
                z = m.drop(t, xy)
                base = slope * xy[:, 0]
                if t.kind == "flat":
                    ref = base + slope * R                                   # the rim, uphill
                elif t.kind == "ball":
                    ref = base + R * k - R                                   # the sphere's centre is R·sqrt(1+m²) above
                elif t.kind == "bull":
                    rc = t.corner_r
                    ref = base + slope * (R - rc) + rc * k - rc
                else:
                    ms = 1 / math.tan(t.half_angle)
                    ref = base if slope <= ms else base + slope * R - t.cone_h   # its point, or its rim
                np.testing.assert_allclose(z, ref, atol=2e-6, err_msg=f"{spec} on slope {slope}")

    def test_the_waterline_of_a_cylinder_is_a_circle(self):
        tri, _ = tris_of(Cylinder(10, 10))
        tr = (tri[:, 0], tri[:, 1], tri[:, 2])
        m = dropcutter.Mesh(tr)
        t = tools.make(FLAT)
        lo, c, shape = (-16.0, -16.0), 0.4, (81, 81)
        lines = dropcutter.waterline(m, t, 0.0, lo, c, shape)
        self.assertEqual(len(lines), 1)
        r = np.hypot(lines[0][:, 0], lines[0][:, 1])
        self.assertTrue(dropcutter.closed(lines[0]))
        self.assertLess(float(np.abs(r - 13.0).max()), 0.02 + 1e-3)          # the tessellation's tolerance
        self.assertGreaterEqual(float(r.min()), 13.0 - 0.021)                # never inside the wall by more
        # the free side is on the left: counter-clockwise around the outside means the part is on the right
        x, y = lines[0][:, 0], lines[0][:, 1]
        self.assertLess(float((x[:-1] * y[1:] - x[1:] * y[:-1]).sum()), 0)   # clockwise around the part: climb


class CycleTime(unittest.TestCase):
    M = {"rapid": 3000, "accel": 100, "junction_deviation": 0.01, "max_feed": 6000}

    def t(self, events, **kw):
        return motion.cycle_time(motion.flatten(events), motion.machine({**self.M, **kw}))["seconds"]

    def test_one_long_move(self):
        # 100 mm at 600 mm/min = 10 mm/s with 100 mm/s²: 0.1 s up, 0.1 s down (0.5 mm each), 99 mm at speed
        self.assertAlmostEqual(self.t([("rapid", 0, 0, 0), ("feed", 100, 0, 0, 600)]), 10.1, places=6)

    def test_a_move_too_short_to_reach_its_feed(self):
        # 0.5 mm: peak sqrt(a·L) = 7.071 mm/s, time 2·sqrt(L/a)
        self.assertAlmostEqual(self.t([("rapid", 0, 0, 0), ("feed", 0.5, 0, 0, 600)]), 2 * math.sqrt(0.5 / 100), places=6)

    def test_two_collinear_moves_are_one(self):
        self.assertAlmostEqual(self.t([("rapid", 0, 0, 0), ("feed", 50, 0, 0, 600), ("feed", 100, 0, 0, 600)]), 10.1, places=6)

    def test_a_right_angle_corner(self):
        s = math.sqrt(0.5)
        vj = math.sqrt(100 * 0.01 * s / (1 - s))                              # 1.5538 mm/s through the corner
        one = 10 / 100 + (10 - vj) / 100 + (100 - 0.5 - (100 - vj * vj) / 200) / 10
        got = self.t([("rapid", 0, 0, 0), ("feed", 100, 0, 0, 600), ("feed", 100, 100, 0, 600)])
        self.assertAlmostEqual(got, 2 * one, places=6)
        self.assertAlmostEqual(got, 20.171338, places=4)

    def test_exact_stop_and_a_rapid(self):
        ev = [("rapid", 0, 0, 0), ("feed", 100, 0, 0, 600), ("feed", 100, 100, 0, 600)]
        self.assertAlmostEqual(self.t(ev, exact_stop=True), 20.2, places=6)
        # 300 mm at 3000 mm/min = 50 mm/s with 500 mm/s²: 6 s + 0.1 s
        self.assertAlmostEqual(self.t([("rapid", 0, 0, 0), ("rapid", 300, 0, 0)], accel=500), 6.1, places=6)

    def test_the_limits_are_stated(self):
        ct = motion.cycle_time(motion.flatten([("rapid", 0, 0, 0), ("feed", 10, 0, 0, 600)]), motion.machine({"accel": 800}))
        self.assertEqual(ct["limits"]["accel_mm_s2"], 800)
        self.assertIn("rapid", ct["limits"]["assumed"])                       # not given: the default, named as assumed
        self.assertNotIn("accel", ct["limits"]["assumed"])


class Machines(unittest.TestCase):
    def test_a_named_machine_is_sourced_and_an_unnamed_one_says_what_it_assumed(self):
        vf = motion.machine({"name": "Haas VF-2"})
        self.assertEqual((vf["rapid"], vf["max_rpm"], vf["tool_change_s"]), (25400.0, 8100.0, 4.2))
        self.assertEqual(vf["assumed"], ["accel", "junction_deviation"])     # not published: still the defaults
        self.assertEqual(vf["travel"], [762.0, 406.0, 508.0])
        self.assertIn("haascnc.com", vf["profile"]["source"])
        un = motion.machine({})                                               # a machining centre nobody named
        self.assertEqual(un["rapid"], 25400.0)                                # not a 3 m/min hobby-router rapid
        self.assertIn("rapid", un["assumed"])
        self.assertIn("assumed", un["profile"]["text"])
        self.assertNotIn("travel", un)                                        # an assumed machine does not fail a plan's size
        ro = motion.machine({"kind": "router"})
        self.assertEqual(ro["rapid"], motion.MACHINE_DEFAULTS["rapid"])
        self.assertNotIn("profile", ro)
        ct = motion.cycle_time(motion.flatten([("rapid", 0, 0, 0), ("rapid", 300, 0, 0)]), un)
        self.assertIn("Haas VF-2", ct["limits"]["profile"])
        self.assertLess(ct["seconds"], motion.cycle_time(motion.flatten([("rapid", 0, 0, 0), ("rapid", 300, 0, 0)]), ro)["seconds"])


EVENTS = [("op", 1, "test"), ("tool", 1), ("spindle", 12000), ("rapid", 0, 0, 5), ("rapid", 10, 10, 5), ("rapid", 10, 10, 1),
          ("feed", 10, 10, -2, 300), ("feed", 30, 10, -2, 900), ("arc", 30, 20, -2, 30, 15, False, 900),
          ("arc", 30, 20, -3, 30, 15, False, 900), ("arc", 30, 10, -3, 30, 15, True, 900),
          ("feed", 10.1234567, 20.7654321, -3, 900), ("rapid", 10.1234567, 20.7654321, 5), ("stop",), ("tool", 2),
          ("spindle", 3000), ("rapid", 40, 5, 5), ("drill", 40, 5, -12, 1, 3, 200), ("rapid", 45, 5, 5),
          ("drill", 45, 5, -4, 1, 0, 200), ("stop",), ("home",), ("end",)]


class Posts(unittest.TestCase):
    def test_every_dialect_reads_back_as_the_same_motion(self):
        ref = motion.cycle_time(motion.flatten(posts.rounded(EVENTS)), motion.machine(MACH))
        for d in posts.DIALECTS:
            for units in ("mm", "inch"):
                text = posts.post(EVENTS, d, units=units, tools={1: "flat", 2: "drill"}, mach=MACH)
                back = posts.parse(text, d)
                self.assertEqual(back["problems"], [], f"{d} {units}")
                self.assertEqual(back["units"], units)
                same, why = posts.same_motion(EVENTS, back["events"], units, posts.DIALECTS[d]["canned"])
                self.assertTrue(same, f"{d} {units}: {why}")
                self.assertEqual(back["tools"], [1, 2], d)
                if units == "mm":                                             # and so the clock reads the same
                    ct = motion.cycle_time(motion.flatten(back["events"]), motion.machine(MACH))
                    self.assertAlmostEqual(ct["feed_mm"], ref["feed_mm"], delta=0.01)
                    self.assertAlmostEqual(ct["seconds"], ref["seconds"], delta=0.02)

    def test_each_dialect_has_its_own_codes(self):
        t = {d: posts.post(EVENTS, d, tools={1: "flat", 2: "drill"}, mach=MACH) for d in posts.DIALECTS}
        for d, text in t.items():
            self.assertIn("G21", text.splitlines()[:14], d)                   # units and absolute distances up front
            self.assertIn("G90", text.splitlines()[:14], d)
            self.assertIn("simulated, not proven on a machine", text.lower(), d)
        g = t["grbl"]
        self.assertNotIn("M6", g)                                             # Grbl has no tool changer
        self.assertNotIn("G81", g)
        self.assertNotIn("G83", g)
        self.assertIn("\nM0\n", g)                                            # it waits for the person instead
        self.assertIn("\nG54\n", g)
        self.assertTrue(g.rstrip().endswith("G0 Z5.000\nM5\nM2"))               # up at the clearance height, and no
        self.assertNotIn("G53", g)                                            # move in machine coordinates
        self.assertNotIn("G28", g)
        lc = t["linuxcnc"]
        for w in ("T1 M6", "G43 H1", "T2 M6", "G43 H2", "G64 P0.01", "G98 G83", "G98 G81", "G80", "G53 G0 Z0"):
            self.assertIn(w, lc)
        self.assertIn("Q3.000", lc)
        fa = t["fanuc"]
        self.assertTrue(fa.startswith("%\nO1000"))
        self.assertTrue(fa.rstrip().endswith("M30\n%"))
        self.assertIn("G91 G28 Z0\nG90", fa)
        self.assertIn("G43 H1", fa)
        self.assertEqual(fa, "\n".join(ln if not ln.startswith("(") else ln.upper() for ln in fa.splitlines()) + "\n")
        ha = t["haas"]
        self.assertTrue(ha.startswith("%\nO00001"))
        self.assertIn("G53 G0 Z0", ha)
        ma = t["marlin"]
        self.assertNotIn("(", ma)                                             # semicolon comments only
        self.assertNotIn("G54", ma)
        self.assertNotIn("M30", ma)
        self.assertNotIn("M6", ma)
        self.assertRegex(ma, r"G0 Z5\.000 F3000\.0")                          # Marlin runs G0 at the last feedrate
        # modal: a second feed move in a row carries no G word and no repeated feed
        self.assertIn("\nX30.000 F900.0\n", g)
        self.assertIn("G3 X30.000 Y20.000 I0.000 J5.000", g)
        self.assertIn("G3 X30.000 Y20.000 Z-3.000 I0.000 J-5.000", g)         # a full turn down a helix

    def test_inches(self):
        text = posts.post(EVENTS, "linuxcnc", units="inch", mach=MACH)
        self.assertIn("G20", text)
        self.assertIn("X1.1811 F35.43", text)                                 # 30 mm, 900 mm/min
        back = posts.parse(text, "linuxcnc")
        feed = [e for e in back["events"] if e[0] == "feed"][1]
        self.assertAlmostEqual(feed[1], 30.0, delta=0.0013)
        self.assertAlmostEqual(feed[4], 900.0, delta=0.13)

    def test_what_a_controller_would_not_accept_is_named(self):
        fan = posts.post(EVENTS, "fanuc", mach=MACH)
        p = posts.parse(fan, "grbl")["problems"]                              # a Fanuc file fed to Grbl
        self.assertTrue(any("G83" in x for x in p) and any("M6" in x for x in p), p)
        p = posts.parse("G90\nG0 X0 Y0 Z5\nG1 X5 F100\n", "grbl")["problems"]
        self.assertTrue(any("units" in x for x in p))
        p = posts.parse("G21\nG90\nG0 X0 Y0 Z0\nG2 X10 Y0 I4 J0 F100\n", "grbl")["problems"]
        self.assertTrue(any("off its radius" in x for x in p), p)
        self.assertTrue(posts.parse("G21 G90\nG0 X0 Y0 Z0\nG41 G1 X5 F100\n", "linuxcnc")["problems"])
        with self.assertRaises(StudioError):
            posts.post(EVENTS, "heidenhain")

    def test_a_changed_file_is_not_the_plan(self):
        text = posts.post(EVENTS, "grbl", mach=MACH).replace("X30.000 F900.0", "X30.200 F900.0")
        same, why = posts.same_motion(EVENTS, posts.parse(text, "grbl")["events"], "mm", False)
        self.assertFalse(same)


class AsciiComments(unittest.TestCase):
    def test_signs_become_ascii_never_question_marks(self):
        self.assertEqual(posts._ascii("Setup 2 (−Z): Ø5.5 ± 0.1 → 90° café", True), "SETUP 2 [-Z]: D5.5 +/- 0.1 -> 90 DEG CAFE")


class Feeds(unittest.TestCase):
    def test_every_row_names_its_source(self):
        t = feeds.table()
        for s in t["sources"].values():
            for k in ("title", "publisher", "url", "published", "read", "formula"):
                self.assertTrue(s.get(k), f"source {s['id']} has no {k}")
        for m in t["materials"]:
            self.assertIn(m["source"], t["sources"], m["id"])
            self.assertTrue(m.get("quote"), f"{m['id']}: a sourced row quotes its line")
            self.assertEqual(len(m["sfm"]), 2)
            for d, c in m["chipload_in"].items():                             # the quoted line holds every number
                self.assertIn(f"{c:g}".lstrip("0"), m["quote"], f"{m['id']} {d}")
            self.assertIn(f"{m['sfm'][0]}-{m['sfm'][1]}", m["quote"])

    def test_by_hand(self):
        t = tools.make(FLAT)                                                  # Ø6, 3 flutes, wrought aluminium
        f = feeds.for_op(t, "aluminum", motion.machine(MACH))
        rpm = 3.82 * 800 / (6 / 25.4)
        self.assertEqual(f["rpm"], round(rpm))                                # 12937
        self.assertAlmostEqual(f["feed"], rpm * 0.002 * 3 * 25.4, delta=0.06)  # 1971.6 mm/min
        self.assertEqual(f["provenance"]["rpm"], "computed")
        self.assertEqual(f["provenance"]["feed"], "computed")
        self.assertEqual(f["provenance"]["plunge"], "assumed")
        self.assertIn("Harvey Tool", f["source"])
        # 6.35 mm is the source's own quarter-inch column
        q = feeds.for_op(tools.make({**FLAT, "d": 6.35}), "aluminum", motion.machine(MACH))
        self.assertIn("0.25 in column", q["calc"])
        # between the 1/4 and 3/8 columns: linear
        cl, how = feeds.chipload_in(feeds.material("aluminum"), 8.0)
        self.assertAlmostEqual(cl, 0.002 + 0.001 * (8 / 25.4 - 0.25) / 0.125, places=9)
        self.assertIn("linear", how)

    def test_limits_and_chip_thinning(self):
        t = tools.make({**FLAT, "d": 3.175})                                  # 1/8 in: 800 SFM wants 24448 RPM
        f = feeds.for_op(t, "aluminum", motion.machine({**MACH, "max_rpm": 18000}))
        self.assertEqual(f["rpm"], 18000)
        self.assertAlmostEqual(f["feed"], 18000 * 0.001 * 3 * 25.4, delta=0.06)
        self.assertAlmostEqual(feeds.thinning(1.2, 6.0), 1 / math.sqrt(1 - 0.6 ** 2))   # 1.25 at a fifth of the diameter
        self.assertEqual(feeds.thinning(3.0, 6.0), 1.0)

    def test_what_has_no_source_is_assumed(self):
        m = motion.machine(MACH)
        self.assertEqual(feeds.for_op(tools.make(FLAT), "oak", m)["provenance"], {"rpm": "assumed", "feed": "assumed", "plunge": "assumed"})
        self.assertEqual(feeds.for_op(tools.make(DRILL), "acrylic", m)["provenance"]["feed"], "assumed")      # no drill row
        self.assertEqual(feeds.for_op(tools.make(CHAMFER), "acrylic", m)["provenance"]["feed"], "assumed")    # Ø3 effective: under 1/8 in
        self.assertEqual(feeds.for_op(tools.make({**FLAT, "d": 1.0}), "aluminum", m)["provenance"]["feed"], "assumed")   # under 1/8 in
        f = feeds.for_op(tools.make(FLAT), "oak", m, SPEC)
        self.assertEqual(f["provenance"], {"rpm": "specified", "feed": "specified", "plunge": "specified"})
        self.assertEqual(f["assumed"], [])
        self.assertEqual((f["rpm"], f["feed"], f["plunge"]), (12000, 900.0, 300.0))

    def test_drills_and_chamfer_mills_by_hand(self):
        m = motion.machine(MACH)
        d = feeds.for_op(tools.make("5.5mm-drill"), "6061", m)                # the head-to-head plate's M5 clearance
        D = 5.5 / 25.4
        rpm = 3.82 * 350 / D
        ipr = 0.004 + (0.006 - 0.004) * (D - 0.125) / 0.125                  # between the 1/8 and 1/4 in columns
        self.assertEqual(d["rpm"], round(rpm))                                # 6175
        self.assertAlmostEqual(d["feed"], rpm * ipr * 25.4, delta=0.06)       # 857 mm/min: 0.139 mm/rev, not 0.055
        self.assertAlmostEqual(d["feed_per_rev_mm"], ipr * 25.4, places=4)
        self.assertEqual(d["plunge"], d["feed"])                              # a drill's plunge is its feed
        self.assertEqual(d["provenance"], {"rpm": "computed", "feed": "computed", "plunge": "computed"})
        self.assertEqual(d["assumed"], [])
        self.assertIn("Tru-Edge", d["source"])
        hss = feeds.for_op(tools.make({**DRILL, "d": 5.5, "material": "hss"}), "6061", m)
        self.assertEqual(hss["rpm"], round(rpm / 2))                          # the source's own rule for HSS
        big = feeds.for_op(tools.make({**DRILL, "d": 25.0}), "6061", m)       # the 3/4"+ column holds above 3/4 in
        self.assertAlmostEqual(big["feed_per_rev_mm"], 0.012 * 25.4, places=4)
        # a 90° chamfer mill at its effective diameter, (6 + 0) / 2 = 3 mm, from the chamfer cutter row
        c = feeds.for_op(tools.make(CHAMFER), "6061", motion.machine({**MACH, "max_rpm": 40000, "max_feed": 20000}))
        de = 3.0 / 25.4
        cl = 0.00108 + (0.00145 - 0.00108) * (de - 0.093) / (0.125 - 0.093)
        self.assertEqual(c["rpm"], round(3.82 * 1000 / de))
        self.assertAlmostEqual(c["feed"], round(3.82 * 1000 / de) * cl * 3 * 25.4, delta=0.5)
        self.assertEqual(c["provenance"]["feed"], "computed")
        self.assertIn("Chamfer Cutters", c["source"])
        # a material with no chamfer row: the end mill row at the effective diameter (Ø12: 6 mm effective)
        st = feeds.for_op(tools.make({**CHAMFER, "d": 12}), "steel", m)
        self.assertEqual(st["provenance"]["feed"], "computed")
        self.assertIn("Speeds and Feeds 101", st["source"])
        self.assertIn("effective diameter", st["calc"])

    def test_drill_and_chamfer_rows_quote_their_lines(self):
        t = feeds.table()
        for key, col in (("drills", "ipr_in"), ("chamfers", "chipload_in")):
            self.assertTrue(t[key])
            for r in t[key]:
                self.assertIn(r["source"], t["sources"], r["material"])
                self.assertTrue(feeds.material(r["material"]), r["material"])
                self.assertIn(f"{r['sfm']:g}", r["quote"])
                for v in r[col].values():
                    self.assertIn(f"{v:g}".lstrip("0"), r["quote"].replace("0.", "."), f"{key} {r['material']} {v}")


# ---- the stock simulation on hand-written motion ---------------------------------------------------------------

POCKET = (40.0, 30.0, 10.0, 20.0, 12.0, 5.0)        # block x, y, z; pocket x, y, depth (centred, open at the top, z = 0)


def pocket_shape():
    bx, by, bz, px, py, pd = POCKET
    return Pos(0, 0, -bz / 2) * Box(bx, by, bz) - Pos(0, 0, -pd / 2) * Box(px, py, pd)


def pocket_moves(dx=0.0, dz=0.0, f=600):
    """A Ø6 flat tool around the pocket with its side on the walls and its end on the floor: plunge in the middle,
    out to the wall, once around. dx pushes the +X side into the wall; dz the floor pass into the floor."""
    x, y, z = 7.0 + dx, 3.0, -5.0 - dz
    return [("tool", 1), ("rapid", 0, 0, 5), ("rapid", 0, 0, 0.5), ("feed", 0, 0, z, 200), ("feed", 0, -y, z, f),
            ("feed", x, -y, z, f), ("feed", x, y, z, f), ("feed", -7, y, z, f), ("feed", -7, -y, z, f), ("feed", 0, -y, z, f),
            ("feed", 0, 0, z, f), ("rapid", 0, 0, 5)]


def simulate(events, shape, tool=None, cell=0.25, tol=0.05, top=0.0, as_part=False):
    tri, _ = tris_of(shape)
    tr = (tri[:, 0], tri[:, 1], tri[:, 2])
    lo3, hi3 = tri.reshape(-1, 3).min(axis=0), tri.reshape(-1, 3).max(axis=0)
    pad = 6.0
    lo = np.array([lo3[0] - pad, lo3[1] - pad])
    nx, ny = (int(math.ceil((hi3[i] - lo3[i] + 2 * pad) / cell)) for i in (0, 1))
    xc, yc = lo[0] + (np.arange(nx) + 0.5) * cell, lo[1] + (np.arange(ny) + 0.5) * cell
    foot = ((xc >= lo3[0]) & (xc <= hi3[0]))[:, None] & ((yc >= lo3[1]) & (yc <= hi3[1]))[None, :]
    tgt = sim.target_heights(tr, lo, cell, (nx, ny))
    blank = np.where(np.isfinite(tgt), tgt, lo3[2]) if as_part else np.where(foot, hi3[2] + top, lo3[2])
    stock = sim.Stock(lo, cell, (nx, ny), blank, lo3[2])
    t = tools.make(tool or {**FLAT, "number": 1})
    res = sim.simulate(motion.flatten(events), {1: t}, stock, tgt, sim.surface_samples(tr, 0.3), tol=tol)
    res["_Z"], res["_xc"], res["_yc"] = stock.Z, xc, yc
    return res


def only_leftover(r) -> bool:
    """The verdict fails, and only because material is left (the square corners a round cutter cannot reach, cusps):
    no gouge, no collision. Leftover fails a simulation; it never passes as cut to size."""
    return r["verdict"] == "fail" and r["fails"] and all(f.startswith("leftover") for f in r["fails"])


class Simulation(unittest.TestCase):
    def test_a_slot_removes_its_volume(self):
        ev = [("tool", 1), ("rapid", -10, 0, 5), ("feed", -10, 0, -2, 200), ("feed", 10, 0, -2, 600), ("rapid", 10, 0, 5)]
        r = simulate(ev, Pos(0, 0, -5) * Box(40, 30, 10), cell=0.1)
        want = (20 * 6 + math.pi * 9) * 2                                     # a stadium 20 long, 6 wide, 2 deep
        self.assertAlmostEqual(r["removed_mm3"], want, delta=0.01 * want)
        self.assertEqual(r["evidence"], "simulated")

    def test_a_pocket_cut_to_size(self):
        r = simulate(pocket_moves(), pocket_shape())
        self.assertTrue(only_leftover(r), r["fails"])                         # the four corners are left: not a pass
        self.assertEqual(r["gouge"]["gouged_samples"], 0)
        self.assertLess(r["gouge"]["max_mm"], 1e-6)
        self.assertEqual(r["rapid_collisions"], 0)
        # what a Ø6 cutter leaves in four square corners: r²(1 − π/4) each, the pocket's depth high
        corner = 9 * (1 - math.pi / 4)
        self.assertAlmostEqual(r["leftover"]["area_mm2"], 4 * corner, delta=4 * 0.25 * 0.25 * 4)   # within 4 cells a corner
        self.assertAlmostEqual(r["leftover"]["volume_mm3"], 4 * corner * 5, delta=5.0)
        self.assertEqual(len(r["leftover"]["regions"]), 4)
        for reg in r["leftover"]["regions"]:                                  # each in its corner, beyond the cutter's arc
            self.assertAlmostEqual(reg["max_mm"], 5.0)
            x, y = abs(reg["at"][0]), abs(reg["at"][1])
            self.assertTrue(7 < x < 10 and 3 < y < 6 and math.hypot(x - 7, y - 3) > 3, reg)
            self.assertAlmostEqual(reg["area_mm2"], corner, delta=0.3)
        self.assertAlmostEqual(r["removed_mm3"], (20 * 12 - 4 * corner) * 5, delta=6.0)

    def test_a_planted_gouge_in_a_wall_is_found(self):
        r = simulate(pocket_moves(dx=0.2), pocket_shape())
        self.assertEqual(r["verdict"], "fail")
        self.assertAlmostEqual(r["gouge"]["max_mm"], 0.2, delta=0.005)
        self.assertGreater(r["gouge"]["gouged_samples"], 10)
        self.assertTrue(all(abs(m["at"][0] - 10.0) < 1e-6 for m in r["gouge"]["marks"]), r["gouge"]["marks"])   # the +X wall
        self.assertIn("gouge", r["fails"][0])

    def test_a_gouge_narrower_than_a_cell_is_found(self):
        r = simulate(pocket_moves(dx=0.08), pocket_shape(), cell=0.25)
        self.assertAlmostEqual(r["gouge"]["max_mm"], 0.08, delta=0.005)
        self.assertEqual(r["verdict"], "fail")
        ok = simulate(pocket_moves(dx=0.03), pocket_shape(), cell=0.25)       # inside the 0.05 tolerance: measured, not failed
        self.assertAlmostEqual(ok["gouge"]["max_mm"], 0.03, delta=0.005)
        self.assertTrue(only_leftover(ok), ok["fails"])

    def test_a_planted_gouge_in_the_floor_is_found(self):
        r = simulate(pocket_moves(dz=0.3), pocket_shape())
        self.assertAlmostEqual(r["gouge"]["max_mm"], 0.3, delta=0.005)
        self.assertAlmostEqual(r["overcut_map"]["max_mm"], 0.3, delta=1e-6)
        self.assertTrue(any(abs(m["at"][2] + 5.0) < 1e-6 for m in r["gouge"]["marks"]))

    def test_a_rapid_through_stock_is_found(self):
        ev = [("tool", 1), ("rapid", -30, 0, 5), ("rapid", -30, 0, -2), ("rapid", -12, 0, -2), ("rapid", -12, 0, 5)]
        r = simulate(ev, Pos(0, 0, -5) * Box(40, 30, 10))
        self.assertEqual(r["verdict"], "fail")
        self.assertGreaterEqual(r["rapid_collisions"], 1)
        self.assertAlmostEqual(max(c["depth_mm"] for c in r["collisions"]), 2.0, delta=1e-6)
        self.assertEqual(r["removed_mm3"], 0.0)                               # a rapid cuts nothing in the model
        ok = [("tool", 1), ("rapid", -30, 0, 5), ("rapid", 30, 0, 5), ("rapid", 30, 0, 0.0), ("rapid", 30, 0, 5)]
        self.assertEqual(simulate(ok, Pos(0, 0, -5) * Box(40, 30, 10))["rapid_collisions"], 0)

    def test_a_cut_deeper_than_the_flutes_and_a_holder_in_the_stock_are_found(self):
        ev = pocket_moves()
        r = simulate(ev, pocket_shape(), tool={**FLAT, "flute_l": 3, "number": 1})
        self.assertEqual(r["verdict"], "fail")
        self.assertTrue(any(c["kind"] == "shank" for c in r["collisions"]))
        self.assertAlmostEqual(max(c["depth_mm"] for c in r["collisions"]), 2.0, delta=1e-6)     # 5 deep, 3 of flute
        # a slot 2 deep beside a boss 10 high: the flutes are long enough, the Ø20 holder 8 above the tip is not
        part = Pos(0, 0, -5) * Box(40, 30, 10) + Pos(17, 0, 5) * Box(6, 30, 10)
        slot = [("tool", 1), ("rapid", 5, -20, 15), ("rapid", 5, -20, -2), ("feed", 5, 20, -2, 600), ("rapid", 5, 20, 15)]
        tool = {**FLAT, "flute_l": 6, "length": 8.0, "holder_d": 20, "holder_l": 20, "number": 1}
        h = simulate(slot, part, tool=tool, as_part=True)
        self.assertEqual({c["kind"] for c in h["collisions"]}, {"holder"}, h["collisions"])
        self.assertAlmostEqual(max(c["depth_mm"] for c in h["collisions"]), 10 - (-2 + 8), delta=1e-6)
        self.assertEqual(h["verdict"], "fail")
        self.assertEqual(simulate(slot, part, tool={**tool, "length": 14.0}, as_part=True)["collisions"], [])

    def test_a_ball_on_a_level_floor_leaves_the_scallop(self):
        R, so = 3.0, 1.0
        ev = [("tool", 1), ("rapid", -15, -10, 5)]
        for k, y in enumerate(np.arange(-10.0, 10.0 + 1e-9, so)):
            a, b = (-15, 15) if k % 2 == 0 else (15, -15)
            ev += [("rapid", a, y, 5), ("feed", a, y, 0.0, 300), ("feed", b, y, 0.0, 600), ("rapid", b, y, 5)]
        r = simulate(ev, Pos(0, 0, -5) * Box(20, 12, 10), tool={**BALL, "number": 1}, cell=0.05, top=1.0)
        h = paths.scallop_height(R, so)                                       # 3 − sqrt(9 − 0.25) = 0.04196
        self.assertAlmostEqual(h, R - math.sqrt(R * R - so * so / 4))
        self.assertLessEqual(r["leftover"]["max_mm"], h + 1e-6)
        self.assertGreaterEqual(r["leftover"]["max_mm"], h - 0.169 * 0.025 - 1e-6)   # a cell centre is within 0.025 of the cusp
        self.assertEqual(r["gouge"]["gouged_samples"], 0)
        self.assertAlmostEqual(paths.scallop_stepover(R, h), so)


# ---- operations, planned ---------------------------------------------------------------------------------------

class Operations(unittest.TestCase):
    def test_a_pocket_end_to_end(self):
        body = Box(60, 40, 20) - Pos(0, 0, 5) * Box(40, 24, 10)
        plan, s, g, r = run(body, {"tools": [FLAT], "material": "aluminum", "stock": {"margin_xy": 0}, "face_mill": "off"})
        self.assertEqual([o["op"] for o in s["ops"]], ["face", "adaptive", "finish"])
        self.assertTrue(only_leftover(r), r["fails"])                         # square corners: left, and it says so
        self.assertTrue(r["gcode"]["same_motion_as_plan"])
        self.assertLess(r["gouge"]["max_mm"], 0.05)
        self.assertEqual(r["collisions"], [])
        corner = 9 * (1 - math.pi / 4)                                        # the corners, and nothing else, are left
        self.assertEqual(len(r["leftover"]["regions"]), 4)
        self.assertGreaterEqual(r["leftover"]["area_mm2"], 4 * corner - 0.3)
        self.assertLessEqual(r["leftover"]["area_mm2"], 4 * corner * 1.25)    # each corner cut short by under a cell
        for reg in r["leftover"]["regions"]:
            self.assertAlmostEqual(reg["max_mm"], 10.0)
        want = 60 * 40 * 1 + (40 * 24 - 4 * corner) * 10                      # the facing and the pocket
        self.assertAlmostEqual(r["removed_mm3"], want, delta=0.005 * want)
        ad = next(o for o in s["ops"] if o["op"] == "adaptive")["info"]
        self.assertLessEqual(ad["mean_engagement_mm"], 1.25 * ad["stepover_mm"])
        self.assertLessEqual(ad["p95_engagement_mm"], 1.6 * ad["stepover_mm"])
        self.assertLess(ad["max_engagement_mm"], 3.0)                         # never half the cutter's width
        self.assertEqual(ad["entries"]["plunge"], 0)                          # down a helix, not straight in
        self.assertGreater(ad["entries"]["helix"], 0)
        self.assertIn("simulated, not proven on a machine", g)
        self.assertEqual(r["label"], "simulated, not proven on a machine")
        self.assertEqual(r["cycle_time"]["evidence"], "simulated")
        self.assertAlmostEqual(sum(o["seconds"] for o in r["ops"]), r["cycle_time"]["seconds"], delta=0.01)

    def test_a_ball_finished_pocket_floor_is_within_the_scallop_formula(self):
        body = Box(60, 40, 20) - Pos(0, 0, 5) * Box(40, 24, 10)
        so = 1.0
        opts = {"tools": [FLAT, BALL], "material": "aluminum", "stock": {"margin_top": 0, "margin_xy": 0}, "sim_cell": 0.1,
                "ops": [{"op": "adaptive", "tool": "6mm-flat"}, {"op": "raster", "tool": "6mm-ball", "all": True, "stepover": so, "step": 0.5}]}
        tri, holes = tris_of(body)
        plan = cam.make_plan(tri, holes, opts)
        s = plan["setups"][0]
        r = cam.simulate_setup(plan, s, tri, cam.post_setup(plan, s, "grbl"), "grbl", cell=0.1, keep_arrays=True)
        self.assertEqual(r["gouge"]["gouged_samples"], 0, r["gouge"])
        ar = r["_arrays"]
        nx, ny = ar["Z"].shape
        x = ar["lo"][0] + (np.arange(nx) + 0.5) * 0.1
        y = ar["lo"][1] + (np.arange(ny) + 0.5) * 0.1
        # the floor well away from the walls (a ball cannot reach into the corner under a wall): x 14..46, y 12..28
        inner = ((x > 14) & (x < 46))[:, None] & ((y > 12) & (y < 28))[None, :]
        left = ar["_left"][inner]
        h = paths.scallop_height(3.0, so)
        self.assertLessEqual(float(left.max()), h + 1e-6)                     # 0.042 mm
        self.assertGreater(float(left.max()), 0.6 * h)
        self.assertGreater(float(np.percentile(left, 50)), 0.0)

    def test_holes_are_drilled_and_bored(self):
        body = Box(60, 40, 20) - Pos(-24, 14, 0) * Cylinder(2.5, 40) - Pos(24, -14, 0) * Cylinder(4, 40)
        # one setup on parallels: the holes go through the blank (workholding "flip" leaves a skin; see Workholding)
        plan, s, g, r = run(body, {"tools": [FLAT, DRILL], "material": "aluminum", "stock": {"margin_top": 0, "margin_xy": 0},
                                   "workholding": "one"}, "linuxcnc")
        ops = {o["op"]: o for o in s["ops"]}
        self.assertIn("drill", ops)
        self.assertIn("bore", ops)
        d = ops["drill"]["info"]["holes"][0]
        self.assertEqual(d["peck_mm"], 5.0)                                   # 20 deep is over 3 × Ø5: pecked by a diameter
        self.assertIn("G98 G83", g)
        self.assertIn("Q5.000", g)
        self.assertEqual(r["verdict"], "pass", r["fails"])
        self.assertFalse(r["left"], r["leftover"]["regions"])
        want = math.pi * 2.5 ** 2 * 20 + math.pi * 16 * 20
        self.assertAlmostEqual(r["removed_mm3"], want, delta=0.03 * want)
        self.assertAlmostEqual(r["below_stock_mm"], tools.make(DRILL).cone_h + 0.3, delta=0.12)   # the point breaks through (seen at a cell centre)
        # without a drill of that size the small hole is left, and the simulation says so
        plan2, s2, g2, r2 = run(body, {"tools": [FLAT], "material": "aluminum", "stock": {"margin_top": 0, "margin_xy": 0}, "workholding": "one"})
        self.assertTrue(any("no drill of that size" in n for n in s2["notes"]))
        self.assertTrue(r2["left"])
        self.assertAlmostEqual(r2["leftover"]["above_tolerance_mm3"], math.pi * 2.5 ** 2 * 20, delta=20)

    def test_a_contour_leaves_its_tabs(self):
        body = Box(50, 30, 6)
        plan, s, g, r = run(body, {"tools": [FLAT], "material": "aluminum", "stock": {"margin_xy": 10, "margin_top": 0},
                                   "workholding": "tabs"}, keep_arrays=True)
        con = next(o for o in s["ops"] if o["op"] == "contour")["info"]
        self.assertEqual(con["tabs"]["count"], 4)
        self.assertEqual(r["verdict"], "pass", r["fails"])
        self.assertFalse(r["left"])                                           # tabs are outside the part: not leftover on it
        ar = r["_arrays"]
        zb = s["stock"]["box"][4]
        for tx, ty in con["tabs"]["at"]:                                      # each tab stands 1.5 mm above the underside
            i = int((tx - ar["lo"][0]) / ar["cell"])
            j = int((ty - ar["lo"][1]) / ar["cell"])
            self.assertAlmostEqual(float(ar["Z"][i, j]), zb + 1.5, delta=1e-6)
        self.assertAlmostEqual(r["below_stock_mm"], 0.3, delta=1e-6)          # and the rest is cut through

    def test_a_chamfer_is_a_declared_edge_break(self):
        body = Box(40, 30, 12) - Pos(0, 0, 3) * Box(20, 14, 6)
        opts = {"tools": [FLAT, CHAMFER], "material": "aluminum", "chamfer": 0.5, "stock": {"margin_top": 0, "margin_xy": 0}}
        plan, s, g, r = run(body, opts)
        ch = next(o for o in s["ops"] if o["op"] == "chamfer")["info"]
        self.assertAlmostEqual(ch["edge_mm"], 2 * (40 + 30) + 2 * (20 + 14), delta=6.0)   # the outline and the pocket's rim
        self.assertTrue(only_leftover(r), r["fails"])                         # the pocket's square corners only
        self.assertEqual(r["gouge"]["gouged_samples"], 0)
        self.assertAlmostEqual(r["edge_break"]["max_mm"], 0.5 * math.sin(math.radians(45)), delta=0.03)
        # the same moves with no declaration are a gouge
        plain = cam.simulate_setup(plan, {**s, "intended": []}, tris_of(body)[0], g, "grbl")
        self.assertEqual(plain["verdict"], "fail")
        self.assertAlmostEqual(plain["gouge"]["max_mm"], 0.354, delta=0.03)

    def test_a_modelled_chamfer_is_cut_to_the_model_with_coolant_and_nothing_under_the_vise(self):
        # the head-to-head plate: a 1 mm chamfer round the top edge was left uncut, finishing passes ran round the
        # outline below a blank the size of the part (where the vise holds it), and aluminium was cut dry
        from build123d import Align, Axis, chamfer
        body = Box(40, 30, 8, align=(Align.CENTER, Align.CENTER, Align.MIN))
        body = chamfer(body.edges().group_by(Axis.Z)[-1], 1.0) - Pos(0, 0, 4) * Box(16, 10, 10, align=(Align.CENTER, Align.CENTER, Align.MIN))
        opts = {"tools": [FLAT, CHAMFER], "material": "aluminum", "stock": {"margin_xy": 0, "margin_top": 0.5}}
        plan, s, g, r = run(body, opts)
        ops = {o["op"]: o for o in s["ops"]}
        self.assertIn("chamfer", ops)
        m = ops["chamfer"]["info"]["modelled"][0]
        self.assertAlmostEqual(m["height_mm"], 1.0, places=3)
        self.assertAlmostEqual(m["edge_mm"], 2 * (41 + 31), delta=4.0)    # the tip, 0.5 mm outside the wall
        self.assertEqual(r["gouge"]["gouged_samples"], 0, r["gouge"])
        corners = 4 * 9 * (1 - math.pi / 4) * 4                                # the pocket's square corners only
        self.assertLess(r["leftover"]["above_tolerance_mm3"], 1.25 * corners)
        self.assertEqual(len(r["leftover"]["regions"]), 4)
        self.assertFalse(any("sloped or curved" in n for n in s["notes"]))
        bot = s["stock"]["box"][4]
        feeds_z = [e[3] for e in s["events"] if e[0] == "feed"]
        self.assertGreaterEqual(min(feeds_z), bot - 1e-6)                    # nothing below the blank's underside
        self.assertEqual(s["coolant"]["mode"], "flood")
        self.assertIn("M8", g)
        self.assertIn("M9", g)
        # without a chamfer mill the chamfer is left and the plan says why
        plan2 = cam.make_plan(*tris_of(body), {"tools": [FLAT], "material": "aluminum"})
        self.assertTrue(any("no chamfer mill" in n for n in plan2["setups"][0]["notes"]))
        self.assertEqual(plan2["setups"][0]["coolant"]["mode"], "flood")
        self.assertEqual(cam.make_plan(*tris_of(body), {"tools": [FLAT], "material": "acrylic"})["setups"][0]["coolant"]["mode"], "none")

    def test_one_file_per_tool_for_grbl_and_the_contour_last(self):
        body = Box(50, 30, 6) - Pos(0, 0, 3) * Box(20, 10, 6)
        opts = {"tools": [FLAT, CHAMFER], "material": "acrylic", "stock": {"margin_xy": 10, "margin_top": 0},
                "chamfer": 0.5, "ops": [{"op": "contour", "tool": "6mm-flat"}, {"op": "adaptive", "tool": "6mm-flat"},
                                        {"op": "chamfer", "tool": "6mm-chamfer", "width": 0.5}]}
        tri, holes = tris_of(body)
        plan = cam.make_plan(tri, holes, opts)
        s = plan["setups"][0]
        self.assertEqual([o["op"] for o in s["ops"]], ["adaptive", "chamfer", "contour"])
        self.assertTrue(any("moved to the end" in n for n in s["notes"]))
        pieces = cam.split_by_tool(s["events"])
        self.assertEqual([n for n, _ev in pieces], [1, 2, 1])
        for n, ev in pieces:
            self.assertEqual([e[1] for e in ev if e[0] == "tool"], [n])
            self.assertEqual(ev[-3:], [("stop",), ("home",), ("end",)])
            g = cam.post_setup(plan, s, "grbl", events=ev)
            self.assertNotIn("M0", g)
            self.assertTrue(g.rstrip().endswith("M2"))
        moves = [e for e in s["events"] if e[0] in ("feed", "rapid", "arc")]
        self.assertEqual(sum(len([e for e in ev if e[0] in ("feed", "rapid", "arc")]) for _n, ev in pieces), len(moves))
        sheet = cam.setup_sheet(plan, [{"setup": 1, "filename": "x.nc", "per_tool": [{"tool": 1, "filename": "x_1.nc"}]}])
        self.assertIn("| 1 | ", sheet)
        self.assertIn("Coolant: no coolant for acrylic", sheet)

    def test_3d_finishing_on_a_dome(self):
        body = Box(50, 50, 10) + (Pos(0, 0, 5 - 30) * Sphere(40) & Pos(0, 0, 15) * Box(50, 50, 20))
        plan, s, g, r = run(body, {"tools": [FLAT, BALL], "material": "aluminum", "scallop": 0.02})
        self.assertIn("raster", [o["op"] for o in s["ops"]])
        self.assertTrue(only_leftover(r), r["fails"])                         # cusps over 0.05 mm on the steep side
        self.assertLess(r["gouge"]["max_mm"], 0.05)
        ra = next(o for o in s["ops"] if o["op"] == "raster")["info"]
        self.assertAlmostEqual(ra["stepover_mm"], paths.scallop_stepover(3.0, 0.02), delta=0.02)
        # on the dome itself the cusps stay near the scallop asked for (steeper across the passes: more)
        self.assertLess(r["leftover"]["max_mm"], 0.35)
        self.assertLess(r["leftover"]["above_tolerance_mm3"], 12.0)
        # without a ball the dome is left in steps and the plan says so
        plan2, s2, g2, r2 = run(body, {"tools": [FLAT], "material": "aluminum"})
        self.assertTrue(any("no ball end mill" in n for n in s2["notes"]))
        self.assertTrue(r2["left"])
        self.assertGreater(r2["leftover"]["above_tolerance_mm3"], 100.0)

    def test_waterline_on_a_cone(self):
        from build123d import Cone
        body = Pos(0, 0, -6) * Box(40, 40, 4) + Pos(0, 0, 4) * Cone(14, 6, 16)
        opts = {"tools": [FLAT, BALL], "material": "aluminum", "stock": {"margin_top": 0, "margin_xy": 0},
                "ops": [{"op": "adaptive", "tool": "6mm-flat"}, {"op": "finish", "tool": "6mm-flat"},
                        {"op": "waterline", "tool": "6mm-ball", "all": True, "stepdown": 0.3}]}
        plan, s, g, r = run(body, opts)
        wl = next(o for o in s["ops"] if o["op"] == "waterline")
        self.assertGreater(wl["info"]["passes"], 20)
        self.assertEqual(r["gouge"]["gouged_samples"], 0, r["gouge"])
        self.assertEqual(r["collisions"], [])

    def test_the_view_has_the_format_the_viewport_reads(self):
        body = Box(30, 20, 10) - Pos(0, 0, 3) * Box(16, 10, 4)
        tri, holes = tris_of(body)
        plan = cam.make_plan(tri, holes, {"tools": [FLAT], "material": "aluminum"})
        s = plan["setups"][0]
        r = cam.simulate_setup(plan, s, tri, cam.post_setup(plan, s, "grbl"), "grbl", keep_arrays=True)
        v = cam.view(plan, [r])
        self.assertEqual(v["format"], "form-cam-view/1")
        self.assertEqual(v["label"], "simulated, not proven on a machine")
        e = v["setups"][0]
        self.assertAlmostEqual(e["cycle_s"], r["cycle_time"]["seconds"], 6)   # with its tool changes, for the timeline
        import base64
        kinds = {(t["operation"], t["kind"]) for t in e["toolpaths"]}
        self.assertIn(("adaptive", "feed"), kinds)
        self.assertIn(("finish", "feed"), kinds)
        for t in e["toolpaths"]:
            P = np.frombuffer(base64.b64decode(t["positions"]), np.float32).reshape(-1, 2, 3)
            self.assertEqual(len(P), t["count"])
            self.assertEqual(len(np.frombuffer(base64.b64decode(t["t"]), np.float32)), t["count"])
            self.assertRegex(t["color"], r"^#[0-9a-f]{6}$")
            self.assertLessEqual(float(P[..., 2].max()), 5 + 5 + 1 + 1e-3)    # the design's frame: the part's top is z = 5
        st = e["stock"]
        V = np.frombuffer(base64.b64decode(st["positions"]), np.float32).reshape(-1, 3)
        I = np.frombuffer(base64.b64decode(st["indices"]), np.uint32)
        S = np.frombuffer(base64.b64decode(st["status"]), np.uint8)
        self.assertEqual(len(V), st["vertices"])
        self.assertEqual(len(S), len(V))
        self.assertLess(int(I.max()), len(V))
        self.assertEqual(set(np.unique(S)) - {0, 1, 2}, set())
        self.assertTrue((S == 1).any())                                       # the pocket's corners are leftover
        self.assertTrue(any(m["kind"] == "leftover" for m in e["marks"]))
        json.dumps(v)

    def test_a_stock_size_bigger_than_the_part_plans_to_plain_json(self):
        # the end-to-end input of a real session (t06, an aluminium mounting plate): a stock given by its size, wider
        # than the part, made `cutout` a numpy bool and cam_plan failed with "Object of type bool is not JSON
        # serializable". Every value of the plan, its summary and its simulation must be plain JSON.
        body = Box(60, 40, 6)
        for x, y, d in ((-22, -12, 3.3), (22, -12, 3.3), (-22, 12, 5.5), (22, 12, 5.5)):
            body = body - Pos(x, y, 0) * Cylinder(d / 2, 6)
        opts = {"tools": ["6mm-flat", "3.3mm-drill", "5.5mm-drill", "6mm-chamfer-90"], "material": "aluminum",
                "stock": {"size": [66, 46, 7]}, "setups": ["+Z"], "origin": "center", "zero": "top", "chamfer": 0.5}
        plan, s, g, r = run(body, opts)
        self.assertIs(s["stock"]["cutout"], True)
        self.assertEqual(s["stock"]["size"], [66.0, 46.0, 7.0])
        json.dumps(plan)                                                      # no default=: a numpy value would raise
        json.dumps(cam.plan_summary(plan))
        json.dumps(r)
        json.dumps(cam.view(plan, [cam.simulate_setup(plan, s, tris_of(body)[0], g, "grbl", keep_arrays=True)]))
        self.assertEqual(cam.plain({"a": np.bool_(True), "b": (np.float64(1.5), np.arange(2)), np.int64(3): None}),
                         {"a": True, "b": [1.5, [0, 1]], "3": None})

    def test_setups_and_frames(self):
        R = cam.frame_for((0, 0, -1))
        np.testing.assert_allclose(R @ np.array([0, 0, -1.0]), [0, 0, 1])     # the tool axis becomes +Z
        self.assertAlmostEqual(float(np.linalg.det(R)), 1.0)
        for up in ((1, 0, 0), (0, -1, 0), (0.3, 0.4, 0.866)):
            R = cam.frame_for(up)
            self.assertAlmostEqual(float(np.linalg.det(R)), 1.0, places=6)
            np.testing.assert_allclose(R @ (np.array(up) / np.linalg.norm(up)), [0, 0, 1], atol=1e-9)
        body = Box(30, 20, 10) - Pos(0, 0, -3) * Box(16, 10, 4)               # the pocket is on the underside
        top = run(body, {"tools": [FLAT], "material": "aluminum", "stock": {"margin_top": 0, "margin_xy": 0}, "workholding": "one"})
        self.assertEqual([o["op"] for o in top[1]["ops"] if not o.get("skipped")], [])     # nothing to cut from +Z
        tri, holes = tris_of(body)
        plan = cam.make_plan(tri, holes, {"tools": [FLAT], "material": "aluminum", "stock": {"margin_top": 0, "margin_xy": 0}, "setups": ["-Z"]})
        s = plan["setups"][0]
        self.assertEqual(s["name"], "−Z")
        r = cam.simulate_setup(plan, s, tri, cam.post_setup(plan, s, "grbl"), "grbl")
        self.assertTrue(only_leftover(r), r["fails"])                         # its square corners
        self.assertEqual(plan["unreached"]["regions"], [])                    # from −Z the pocket is reached
        self.assertEqual(top[0]["unreached"]["proposed_setups"], ["−Z"])      # from +Z it is not, and −Z is proposed
        self.assertAlmostEqual(r["removed_mm3"], (16 * 10 - 4 * 9 * (1 - math.pi / 4)) * 4, delta=12)


BOT = (Align.CENTER, Align.CENTER, Align.MIN)
PLATE_TOOLS = ["12mm-flat", "6mm-flat", "5.5mm-drill", "6mm-chamfer-90"]


def h2h_plate():
    """The head-to-head CNC plate (task 11_cnc): 120 x 80 x 10, a 60 x 40 x 5 pocket with R4 corners, four Ø5.5
    holes with Ø10 x 5.5 counterbores on 100 x 60, a 1 mm chamfer round the top edge."""
    b = Box(120, 80, 10, align=BOT)
    b = b - Pos(0, 0, 5) * extrude(RectangleRounded(60, 40, 4), 6)
    for sx in (-1, 1):
        for sy in (-1, 1):
            b = b - Pos(sx * 50, sy * 30, -1) * Cylinder(2.75, 12, align=BOT)
            b = b - Pos(sx * 50, sy * 30, 4.5) * Cylinder(5, 6.5, align=BOT)
    top = [e for e in b.edges() if abs(e.center().Z - 10) < 1e-3
           and (abs(abs(e.center().X) - 60) < 1e-3 or abs(abs(e.center().Y) - 40) < 1e-3)]
    return chamfer(top, 1.0)


class Workholding(unittest.TestCase):
    """A part a shop would turn over: machined from the top, then flipped and its underside faced to thickness, held
    by its own sides in the vise. No tabs to break off, nothing cut below the blank, the bottom not left as raw stock
    (h2h 11_cnc: the plate came off on four tabs with its drills and outline 1.95 mm under the blank)."""

    @classmethod
    def setUpClass(cls):
        cls.tri, cls.holes = tris_of(h2h_plate())
        cls.vol = float(h2h_plate().volume)

    def test_the_plate_is_machined_turned_over_and_faced(self):
        plan = cam.make_plan(self.tri, self.holes, {"tools": PLATE_TOOLS, "material": "6061", "origin": "center",
                                                    "stock": {"margin_xy": 3}})
        self.assertEqual(plan["workholding"]["mode"], "flip")
        s1, s2 = plan["setups"]
        self.assertEqual((s1["name"], s2["name"]), ("+Z", "−Z"))
        self.assertEqual(s1["stock"]["size"], [126.0, 86.0, 15.5])            # 1 mm on top, 4.5 mm under the part
        con = next(o for o in s1["ops"] if o["op"] == "contour")["info"]
        self.assertIsNone(con["tabs"])                                        # no tabs: the skin holds it
        self.assertAlmostEqual(con["z_mm"], -11.3, places=6)                  # 0.3 mm into the skin, not through
        self.assertEqual([o["op"] for o in s2["ops"]], ["face"])              # the counterbores are not bored from below
        self.assertEqual(s1["workholding"]["how"], "vise")
        self.assertGreaterEqual(s1["workholding"]["grip_mm"], cam.GRIP_MM)
        self.assertIn("parallels", s1["workholding"]["text"])
        self.assertIn("turned over", s2["workholding"]["text"])
        drill = next(o for o in s1["ops"] if o["op"] == "drill")
        self.assertEqual(drill["feeds"]["provenance"]["feed"], "computed")    # from the drill table, with its source
        removed, left = 0.0, 0.0
        for s in plan["setups"]:
            g = cam.post_setup(plan, s, "haas")
            r = cam.simulate_setup(plan, s, self.tri, g, "haas")
            self.assertEqual(r["verdict"], "pass", r["fails"])
            self.assertEqual(r["below_stock_mm"], 0.0)                        # nothing below the blank in either setup
            self.assertEqual(r["gouge"]["gouged_samples"], 0)
            removed += r["removed_mm3"]
            left += r["leftover"]["above_tolerance_mm3"]
        # the blank less the part is what the two setups removed: the underside is cut to size, not raw stock (the
        # holes opened by setup 1 are counted once; their skin over the drill points is the few mm³ allowed here)
        self.assertAlmostEqual(removed + left, 126 * 86 * 15.5 - self.vol, delta=0.01 * (126 * 86 * 15.5 - self.vol))
        sheet = cam.setup_sheet(plan, [])
        self.assertIn("Holding: in the vise", sheet)
        self.assertIn("Holding: turned over", sheet)
        self.assertIn("above the stock's underside", sheet)
        self.assertNotIn("below the stock's underside", sheet)
        self.assertIn("Haas VF-2", plan["machine_assumed"])                   # the clock's machine is said

    def test_the_plate_is_cut_from_an_oversize_blank_and_faced_with_a_face_mill(self):
        # h2h 11_cnc, as the agent asked for it (no stock, no face mill among its tools): the plan took a blank sawn
        # to the exact outline, so the plate kept sawn sides, and faced both sides with a Ø10 end mill. The default
        # blank is the outline plus the stock table's margin a side, the outline is machined, and a face mill faces
        plan = cam.make_plan(self.tri, self.holes, {"tools": ["10mm-flat", "6mm-flat", "5.5mm-drill", "6mm-chamfer-90"],
                                                    "material": "aluminum", "chamfer": 1})
        from form.costing import rates as cost_rates
        m = cost_rates.table()["rates_by_id"]["cnc.margin_mm"]["value"]
        s1, s2 = plan["setups"]
        self.assertEqual(s1["stock"]["size"][:2], [120 + 2 * m, 80 + 2 * m])
        self.assertTrue(s1["stock"]["cutout"])
        self.assertIn("contour", [o["op"] for o in s1["ops"]])                 # the outline is machined
        self.assertTrue(any("sawn blank" in n and "outline is machined" in n for n in plan["notes"]))
        self.assertEqual(plan["blank"], {"margin_xy": m, "assumed": True, "outline": "machined"})
        self.assertEqual(plan["options"].get("stock"), None)                   # what was asked stays what was asked
        face = [t for t in plan["tools"] if t["kind"] == "face"]
        self.assertEqual(len(face), 1)
        self.assertEqual(face[0]["provenance"], "assumed")                      # the library's, said, until yours is given
        self.assertLessEqual(face[0]["d"], 1.5 * (80 + 2 * m))
        for s in (s1, s2):
            f = next(o for o in s["ops"] if o["op"] == "face")
            self.assertEqual(f["tool"], face[0]["id"])
            self.assertEqual(f["feeds"]["provenance"]["rpm"], "computed")       # Haas Tooling's shell-mill sheet
            self.assertIn("Haas", f["feeds"]["source"])
        self.assertTrue(any("face mill" in n for n in plan["notes"]))
        for s in plan["setups"]:
            r = cam.simulate_setup(plan, s, self.tri, cam.post_setup(plan, s, "haas"), "haas")
            self.assertEqual(r["verdict"], "pass", r["fails"])
            self.assertEqual(r["below_stock_mm"], 0.0)
        # the jaws hold the skin under the outline, far under the chamfer; the text says how far
        self.assertIn("chamfer along the gripped sides", s1["workholding"]["text"])
        # a blank cut to size only when asked; face_mill "off" faces with the end mill
        exact = cam.make_plan(self.tri, self.holes, {"tools": ["10mm-flat"], "material": "aluminum",
                                                     "stock": {"margin_xy": 0}, "face_mill": "off"})
        self.assertEqual(exact["setups"][0]["stock"]["size"][:2], [120.0, 80.0])
        self.assertNotIn("contour", [o["op"] for o in exact["setups"][0]["ops"]])
        self.assertFalse(any(t["kind"] == "face" for t in exact["tools"]))
        self.assertNotIn("blank", exact)

    def test_the_jaws_stay_clear_of_the_chamfer_on_a_blank_cut_to_size(self):
        # h2h 11_cnc: a blank of the part's outline was gripped 10 mm deep of 13.5, the jaw tops 1.5 mm under the
        # chamfer cut along the gripped edges. Under an edge break the jaws keep EDGE_CLEAR_MM and grip lower
        plan = cam.make_plan(self.tri, self.holes, {"tools": PLATE_TOOLS, "material": "6061", "chamfer": 1,
                                                    "stock": {"margin_xy": 0}})
        s1 = plan["setups"][0]
        h = s1["workholding"]
        ch = next(o for o in s1["ops"] if o["op"] == "chamfer")
        self.assertTrue(ch["moves"])
        low = min(e[3] for e in s1["events"] if e[0] == "feed")
        bottom = s1["stock"]["box"][4]
        jaw_top = bottom + h["grip_mm"]
        # the chamfer run along the gripped sides (the outline's 1 mm chamfer, its tip 0.5 mm past it on a 90° mill)
        self.assertAlmostEqual(h["edge_z"], s1["floor_z"] + 10 - 1.5, 3)
        self.assertGreaterEqual(h["edge_z"] - jaw_top, cam.EDGE_CLEAR_MM - 1e-6)
        self.assertGreaterEqual(h["grip_mm"], cam.GRIP_MM)
        self.assertIn(f"at least {cam.EDGE_CLEAR_MM:g} mm is kept under an edge break", h["text"])
        self.assertGreater(low, bottom - 1e-6)

    def test_a_wide_margin_is_cleared_so_the_part_comes_free_when_faced(self):
        # a 10 mm margin round the part and a Ø6 cutter: one slot would leave a frame joined to the part by the skin
        body = Box(40, 30, 10)
        tri, holes = tris_of(body)
        plan = cam.make_plan(tri, holes, {"tools": [FLAT], "material": "6061", "stock": {"margin_xy": 10}, "origin": "center"})
        s = plan["setups"][0]
        con = next(o for o in s["ops"] if o["op"] == "contour")["info"]
        self.assertGreaterEqual(con.get("rings_outside", 0), 1)
        r = cam.simulate_setup(plan, s, tri, cam.post_setup(plan, s, "grbl"), "grbl", keep_arrays=True)
        self.assertEqual(r["verdict"], "pass", r["fails"])
        ar = r["_arrays"]
        X, Y = np.meshgrid(ar["lo"][0] + (np.arange(ar["Z"].shape[0]) + 0.5) * ar["cell"],
                           ar["lo"][1] + (np.arange(ar["Z"].shape[1]) + 0.5) * ar["cell"], indexing="ij")
        box = s["stock"]["box"]
        ring = (X > box[0]) & (X < box[1]) & (Y > box[2]) & (Y < box[3]) & ((np.abs(X) > 20.5) | (np.abs(Y) > 15.5))
        self.assertLessEqual(float(ar["Z"][ring].max()), s["floor_z"] - 0.3 + 1e-6)   # nothing of the blank stands round it

    def test_one_setup_says_what_holds_it_and_how_deep_the_cuts_go(self):
        for opts, how, word in (({"workholding": "tabs"}, "fixture plate", "into the plate"),
                                ({"machine": {"kind": "router"}}, "spoilboard", "into the spoilboard")):
            plan = cam.make_plan(self.tri, self.holes, {"tools": PLATE_TOOLS, "material": "6061", "origin": "center",
                                                        "stock": {"margin_xy": 3}, **opts})
            self.assertEqual(plan["workholding"]["mode"], "one")
            (s,) = plan["setups"]
            self.assertEqual(next(o for o in s["ops"] if o["op"] == "contour")["info"]["tabs"]["count"], 4)
            self.assertEqual(s["workholding"]["how"], how)
            self.assertIn(word, s["workholding"]["text"])
            self.assertAlmostEqual(s["workholding"]["below_mm"], tools.make("5.5mm-drill").cone_h + 0.3, delta=1e-3)
            self.assertIn(f"{s['workholding']['below_mm']:.2f} mm", s["workholding"]["text"])

    def test_a_blank_of_the_part_s_thickness_has_nothing_to_face(self):
        plan = cam.make_plan(self.tri, self.holes, {"tools": PLATE_TOOLS, "material": "6061",
                                                    "stock": {"size": [120, 80, 10]}})
        self.assertEqual(plan["workholding"]["mode"], "one")
        self.assertIn("thickness", plan["workholding"]["why"])
        self.assertIn("parallels clear of them", plan["setups"][0]["workholding"]["text"])
        # a cut-to-size blank 14 mm thick: 1 mm on top, the rest under the part, faced off when it is turned over
        plan = cam.make_plan(self.tri, self.holes, {"tools": PLATE_TOOLS, "material": "6061",
                                                    "stock": {"size": [120, 80, 14]}})
        self.assertEqual(len(plan["setups"]), 2)
        self.assertAlmostEqual(plan["setups"][0]["floor_z"] - plan["setups"][0]["stock"]["box"][4], 3.0, places=6)
        self.assertEqual(plan["warnings"], [])
        # 12 mm: 1 mm under the part is less than the drill's point needs, and the plan says so
        plan = cam.make_plan(self.tri, self.holes, {"tools": PLATE_TOOLS, "material": "6061",
                                                    "stock": {"size": [120, 80, 12]}})
        self.assertTrue(any("1.00 mm under the part" in w for w in plan["warnings"]), plan["warnings"])

    def test_program_says_what_it_cuts_in_ascii_and_spots_before_drilling(self):
        """h2h 11_cnc: the G-code named the outline "CONTOUR WITH TABS" where the sheet said no tabs, the setup 2
        header read "[?Z]" (a Unicode minus), and the Ø5.5 holes were drilled with no spot first."""
        plan = cam.make_plan(self.tri, self.holes, {"tools": PLATE_TOOLS, "material": "6061", "origin": "center",
                                                    "stock": {"margin_xy": 3}})
        s1, s2 = plan["setups"]
        kinds = [o["op"] for o in s1["ops"]]
        self.assertLess(kinds.index("spot"), kinds.index("drill"))
        sp = next(o for o in s1["ops"] if o["op"] == "spot")
        self.assertEqual(sp["tool"], tools.make("6mm-chamfer-90").id)            # the pointed chamfer mill spots
        self.assertEqual(len(sp["info"]["holes"]), 4)
        self.assertAlmostEqual(sp["info"]["holes"][0]["spot_d_mm"], 0.9 * 5.5, 3)
        con = next(o for o in s1["ops"] if o["op"] == "contour")
        self.assertEqual(con["label"], "Contour, no tabs")
        for s in (s1, s2):
            g = cam.post_setup(plan, s, "haas")
            text = g if isinstance(g, str) else g["text"]
            text.encode("ascii")                                                  # every character a controller reads
            self.assertNotIn("?", text)
        g1 = cam.post_setup(plan, s1, "haas")
        g1 = g1 if isinstance(g1, str) else g1["text"]
        self.assertIn("CONTOUR, NO TABS", g1)
        self.assertNotIn("WITH TABS", g1)
        self.assertIn("SPOT DRILLING", g1)
        g2 = cam.post_setup(plan, s2, "haas")
        self.assertIn("SETUP 2 [-Z]", g2 if isinstance(g2, str) else g2["text"])
        r = cam.simulate_setup(plan, s1, self.tri, cam.post_setup(plan, s1, "haas"), "haas")
        self.assertEqual(r["verdict"], "pass", r["fails"])
        self.assertEqual(r["gouge"]["gouged_samples"], 0)
        # spot=false: no spot; one setup on tabs: the label counts them
        off = cam.make_plan(self.tri, self.holes, {"tools": PLATE_TOOLS, "material": "6061", "stock": {"margin_xy": 3},
                                                   "spot": False})
        self.assertNotIn("spot", [o["op"] for o in off["setups"][0]["ops"]])
        one = cam.make_plan(self.tri, self.holes, {"tools": PLATE_TOOLS, "material": "6061", "stock": {"margin_xy": 3},
                                                   "workholding": "one"})
        self.assertEqual(next(o for o in one["setups"][0]["ops"] if o["op"] == "contour")["label"], "Contour with 4 tabs")
        # without a spotting tool the plan says the holes are drilled unspotted
        bare = cam.make_plan(self.tri, self.holes, {"tools": ["12mm-flat", "6mm-flat", "5.5mm-drill"], "material": "6061",
                                                    "stock": {"margin_xy": 3}})
        self.assertNotIn("spot", [o["op"] for o in bare["setups"][0]["ops"]])
        self.assertTrue(any("without a spot" in n for n in bare["setups"][0]["notes"] + bare["notes"]))

    def test_a_counterbore_is_not_reached_from_below_and_top_setups_come_first(self):
        plan = cam.make_plan(self.tri, self.holes, {"tools": PLATE_TOOLS, "material": "6061", "workholding": "one",
                                                    "setups": ["+Z", "-Z"]})
        under = plan["setups"][1]
        self.assertNotIn("bore", [o["op"] for o in under["ops"]])            # the Ø10 seats open upwards only
        self.assertIn("taken as open", " ".join(under["notes"]))              # the Ø5.5 holes were drilled from +Z
        from form.cam import project as cam_project
        ups, why = cam_project._top_setups(self.tri, self.holes)
        self.assertEqual(ups, [[0, 0, 1]], why)                               # not +X first (the access analysis' pick)
        body = Box(30, 20, 10) - Pos(0, 0, -3) * Box(16, 10, 4)               # a pocket on the underside
        self.assertEqual(cam_project._top_setups(*tris_of(body))[0], [[0, 0, 1], [0, 0, -1]])


PLATE_DESIGN = '''
from build123d import Align, Box, Cylinder, Pos, RectangleRounded, extrude
from form import craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param
A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(FeatureDesign):
    title = "6061 mounting plate"
    params = [Param("T", "Thickness", 10, 6, 30, 0.5, "mm", "brief", "plate"),
              Param("ch", "Top edge chamfer", 1, 0.2, 2, 0.1, "mm", "brief", "chamfer")]

    @feature("Plate")
    def plate(self, v, body):
        return Box(120, 80, v["T"], align=A)

    @feature("Pocket")
    def pocket(self, v, body):
        return craft.safe_cut(body, Pos(0, 0, v["T"] - 5) * extrude(RectangleRounded(60, 40, 4), 6))

    @feature("Counterbored M5 holes", role="interface")
    def holes(self, v, body):
        for sx in (-1, 1):
            for sy in (-1, 1):
                body = body - Pos(sx * 50, sy * 30, -1) * Cylinder(2.75, v["T"] + 2, align=A)
                body = body - Pos(sx * 50, sy * 30, v["T"] - 5.5) * Cylinder(5, 6.5, align=A)
        return body

    @feature("Top edge chamfer", role="finish")
    def chamfer(self, v, body):
        T = v["T"]
        top = [e for e in body.edges() if abs(e.center().Z - T) < 1e-3
               and (abs(abs(e.center().X) - 60) < 1e-3 or abs(abs(e.center().Y) - 40) < 1e-3)]
        return craft.safe_chamfer(body, top, v["ch"])
'''


class PlateCost(unittest.TestCase):
    """h2h 11_cnc and b10 together: the plate's cost reads its CAM plan (setups and the tools each loads), not a
    fixed guess, and the stock it prices is the blank the plan cuts it from."""

    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = TMP
        cls.st = Studio(config.load())
        cls.p = cls.st.create_design("6061 mounting plate", PLATE_DESIGN, purpose="model", process="cnc")

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_setups_and_tools_come_from_the_plan(self):
        from form import costing
        st = self.st
        before = costing.estimate(st, st.load(self.p["id"]), "cnc", [10])
        self.assertEqual(before["drivers"]["setups"]["evidence"], "computed (access, B-rep)")
        self.assertEqual(before["drivers"]["setups"]["value"], 2)              # +Z, then turned over and faced
        pl = cam.plan(st, st.load(self.p["id"]), {"tools": ["10mm-flat", "6mm-flat", "5.5mm-drill", "6mm-chamfer-90"],
                                                  "material": "aluminum", "chamfer": 1})
        r = costing.estimate(st, st.load(self.p["id"]), "cnc", [10])
        n, loads = r["drivers"]["setups"], r["drivers"]["tool_loads"]
        self.assertEqual((n["value"], n["evidence"]), (len(pl["setups"]), "computed (CAM plan)"))
        used = {o["T"] for s in pl["setups"] for o in s["ops"] if not o.get("skipped")}
        self.assertEqual((loads["value"], loads["evidence"]), (len(used), "computed (CAM plan)"))
        self.assertEqual(len(used), 5)                                       # the four given and the library face mill
        setups = next(ln for ln in r["lines"] if ln["item"] == "Setups")
        self.assertAlmostEqual(setups["amount"], (2 * 20 + 5 * 5) / 60 * 80.0, 6)
        # the stock priced is the plan's blank: the same margin a side
        m = pl["blank"]["margin_xy"]
        self.assertIn(f"+ {m:g} mm a side", r["drivers"]["stock_mm3"]["source"])
        self.assertEqual(pl["setups"][0]["stock"]["size"][:2], [120 + 2 * m, 80 + 2 * m])


# ---- the project: keys, staleness, release ---------------------------------------------------------------------

DESIGN = '''
from build123d import Box, Pos, RectangleRounded, extrude
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Pocket plate"
    params = [Param("depth", "Pocket depth", 4.0, 1, 8, 0.5, "mm", "form", "pocket")]

    @feature("Body")
    def body(self, v, body):
        return Box(40, 30, 10)

    @feature("Pocket")
    def pocket(self, v, body):
        # corners rounder than the Ø6 cutter: the pocket can be cut to size (square corners are leftover, a fail)
        return body - Pos(0, 0, 5 - v["depth"]) * extrude(RectangleRounded(20, 14, 4), amount=v["depth"])
'''
# a blank cut to the part's size and the end mill facing it: the project's staleness and release, not the blank
OPTS = {"tools": [FLAT], "material": "aluminum", "stock": {"margin_xy": 0}, "face_mill": "off"}
CONFIRMED = {**OPTS, "feeds": {"6mm-flat": SPEC}, "machine": MACH}


class Project(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # every test module sets FORM_DATA when it is imported; in one process the last one imported wins, so this
        # class says its own folder again before it makes its Studio (and the CLI below is pointed at the same one)
        os.environ["FORM_DATA"] = TMP
        cls.st = Studio(config.load())
        cls.p = cls.st.create_design("Pocket plate", DESIGN, purpose="model", process="cnc")

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def load(self):
        return self.st.load(self.p["id"])

    def test_1_plan_post_simulate(self):
        st, p = self.st, self.load()
        self.assertEqual(cam.status(st, p)["state"], "none")
        pl = cam.plan(st, p, OPTS)
        self.assertEqual(pl["rev"], p["head"])
        self.assertEqual([o["op"] for o in pl["setups"][0]["ops"]], ["face", "adaptive", "finish"])
        self.assertTrue(pl["assumed"])                                        # the plunge feeds nobody gave
        self.assertEqual(cam.status(st, self.load())["state"], "planned")
        out = cam.post(st, self.load(), "grbl")
        self.assertEqual(out["label"], "simulated, not proven on a machine")
        f = Path(out["programs"][0]["file"])
        self.assertTrue(f.is_file())
        self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(), out["programs"][0]["sha256"])
        s = out["simulation"]
        self.assertEqual(s["evidence"], "simulated")
        self.assertEqual(s["summary"]["verdict"], "pass", s["summary"]["fails"])
        self.assertLess(s["summary"]["gouge_max_mm"], 0.05)
        self.assertIn("posted Grbl 1.1 file", s["setups"][0]["source"])
        self.assertTrue(s["setups"][0]["gcode"]["same_motion_as_plan"])
        self.assertEqual(json.loads(Path(s["view_file"]).read_text(encoding="utf-8"))["format"], "form-cam-view/1")
        self.assertEqual(out["status"]["state"], "current")
        again = cam.simulate(st, self.load())
        self.assertTrue(again.get("cached"))
        self.assertEqual(again["key"], s["key"])

    def test_2_a_program_asked_into_a_release_needs_everything_confirmed(self):
        st = self.st
        cam.post(st, self.load(), "grbl", include=True)
        g = st.gate(self.load())
        self.assertFalse(g["ready"])
        self.assertTrue(any("nobody confirmed" in r for r in g["reasons"]), g["reasons"])
        # the person's own speeds and feeds, and their machine: nothing assumed is left
        out = cam.post(st, self.load(), "grbl", options=CONFIRMED, include=True)
        self.assertEqual(out["simulation"]["assumed"], [])
        g = st.gate(self.load())
        cam_reasons = [r for r in g["reasons"] if r.startswith("CNC program")]
        self.assertEqual(cam_reasons, [])
        ids = {w["id"] for w in g["warnings"]}
        self.assertIn("cam_not_proven", ids)                                  # the person acknowledges the label
        self.assertIn("cam_leftover", ids)                                    # and the corners the cutter leaves
        self.assertIn("simulated, not proven on a machine", g["evidence_level"])

    def _pipeline(self):
        self.st.run_sync(self.p["id"])

    def test_3_release_carries_the_program_and_its_label(self):
        st = self.st
        p = self.load()
        if cam.status(st, p)["state"] != "current" or not (p.get("cam") or {}).get("include"):
            cam.post(st, p, "grbl", options=CONFIRMED, include=True)
        self._pipeline()
        p = self.load()
        g = st.gate(p)
        if [r for r in g["reasons"] if not r.startswith("CNC program")]:
            self.skipTest("the pipeline's own outputs are not ready here: " + "; ".join(g["reasons"]))
        with self.assertRaises(StudioError):                                  # not without acknowledging the label
            st.approve(p, [w["id"] for w in g["warnings"] if w["id"] != "cam_not_proven"])
        rel = st.approve(self.load(), [w["id"] for w in g["warnings"]], note="first article")
        m = rel["manifest"]
        self.assertEqual(m["cam"]["label"], "simulated, not proven on a machine")
        self.assertEqual(m["cam"]["evidence"], "simulated")
        prog = m["cam"]["programs"][0]
        d = st.dir(self.p["id"]) / "releases" / rel["release"]
        self.assertEqual(hashlib.sha256((d / prog["filename"]).read_bytes()).hexdigest(), prog["sha256"])
        self.assertEqual(m["files"][prog["filename"]], prog["sha256"])
        self.assertIn("simulated, not proven on a machine", (d / "CAM_REPORT.md").read_text(encoding="utf-8").lower())
        self.assertTrue(any("Prove it on the machine" in x for x in m["limits"]))
        self.assertTrue(st.verify_release(self.load(), rel["release"])["intact"])

    def test_4_a_physical_result_changes_the_label(self):
        st = self.st
        p = self.load()
        if cam.status(st, p)["state"] != "current":
            cam.post(st, p, "grbl", options=CONFIRMED, include=True)
        with self.assertRaises(StudioError):
            st.add_evidence(self.load(), {"kind": "machined", "result": "fine"})
        rec = st.add_evidence(self.load(), {"kind": "machined", "result": "good", "note": "6061, router"})
        self.assertEqual(rec["class"], "physical")
        self.assertEqual(rec["programs"], [x["sha256"] for x in self.load()["cam"]["programs"]])
        s = cam.status(st, self.load())
        self.assertIn("machined: good", s["label"])
        self.assertEqual(len(s["physical"]), 1)

    def test_5_stale_when_the_design_the_tools_or_the_file_change(self):
        st = self.st
        p = self.load()
        cam.post(st, p, "grbl", options=CONFIRMED, include=True)
        self.assertEqual(cam.status(st, self.load())["state"], "current")
        # the file is edited by hand
        f = Path(self.load()["cam"]["programs"][0]["file"])
        text = f.read_bytes()                                              # bytes: the hash is of the file as posted
        f.write_bytes(text.replace(b"F900.0", b"F2900.0", 1))
        s = cam.status(st, self.load())
        self.assertEqual(s["state"], "stale")
        self.assertIn("changed after it was posted", " ".join(s["why"]))
        self.assertTrue(any("no current simulation" in r for r in st.gate(self.load())["reasons"]))
        with self.assertRaises(StudioError):                                  # the stored result is not this file's
            cam.simulate(st, self.load())
        f.write_bytes(text)
        self.assertEqual(cam.status(st, self.load())["state"], "current")
        # another post: its own program and its own simulation
        out = cam.post(st, self.load(), "fanuc")
        self.assertTrue(out["programs"][0]["filename"].endswith("_fanuc.nc"))
        self.assertEqual(cam.status(st, self.load())["state"], "current")
        # the design changes: the plan was made for another solid
        head = self.load()["head"]
        st.commit(self.load(), {"depth": 5.0}, "deeper pocket")
        p = self.load()
        self.assertEqual(p["head"], head + 1)
        s = cam.status(st, p)
        self.assertEqual(s["state"], "stale")
        self.assertIn("changed since", " ".join(s["why"]))
        self.assertTrue(any("no current simulation" in r for r in st.gate(p)["reasons"]))
        with self.assertRaises(StudioError):
            cam.simulate(st, p)
        self.assertIsNone(s.get("physical"))                                  # the old result does not speak for a stale program
        out = cam.post(st, p, "grbl")
        self.assertEqual(out["rev"], p["head"])
        self.assertEqual(cam.status(st, self.load())["state"], "current")
        self.assertEqual(cam.status(st, self.load())["physical"], [])         # nor for the new one
        self.assertEqual(out["status"]["label"], "simulated, not proven on a machine")
        # the pocket is a millimetre deeper, and the simulation measured that solid: the facing, the rounded pocket and
        # the 1 mm skin faced off the underside once the part is turned over (the default workholding)
        self.assertEqual([s_["setup"] for s_ in out["simulation"]["setups"]], [1, 2])
        want = 40 * 30 * 1 + (20 * 14 - (4 - math.pi) * 16) * 5 + 40 * 30 * 1
        self.assertAlmostEqual(out["simulation"]["summary"]["removed_mm3"], want, delta=0.01 * want)

    def test_7_cam_tools_over_mcp_with_a_sized_stock(self):
        # cam_plan, cam_post and cam_simulate through the MCP layer with the t06 options: a stock wider than the part
        from form import mcp_server
        opts = {"stock": {"size": [46, 36, 11]}, "setups": ["+Z"], "origin": "center", "zero": "top", "face_mill": "off"}

        def out(r):
            o = r.structuredContent if getattr(r, "structuredContent", None) else json.loads(r.content[0].text)
            return o.get("result", o)

        async def go():
            srv = mcp_server.build()
            pl = out(await srv.call_tool("cam_plan", {"project": self.p["id"], "tools": ["6mm-flat"], "material": "aluminum",
                                                      "options": opts}))
            self.assertIs(pl["setups"][0]["stock"]["cutout"], True)
            po = out(await srv.call_tool("cam_post", {"project": self.p["id"], "machine": "grbl"}))
            self.assertEqual(po["simulation"]["evidence"], "simulated")
            # the G-code of every setup and the setup sheet are delivered where the person finds them, not only
            # under artifacts/ (a blind judge once failed a run whose reply named files nobody could find)
            from form import outputs
            got = po["delivered"]
            self.assertIsInstance(got, dict, got)
            cam_dir = outputs.folder(self.st, self.p["id"]) / "cam"
            self.assertEqual(got["folder"], str(cam_dir))
            names = sorted(Path(f).name for f in got["files"])
            head = f"{self.p['id']}_r{po['rev']:02d}"
            self.assertEqual([n for n in names if n.endswith(".nc")], sorted(pg["filename"] for pg in po["programs"]))
            self.assertIn(f"{head}_cam_setup-sheet.md", names)
            for pg in po["programs"]:
                self.assertEqual((cam_dir / pg["filename"]).read_bytes(), Path(pg["file"]).read_bytes())
            self.assertEqual((cam_dir / f"{head}_cam_setup-sheet.md").read_text(encoding="utf-8"),
                             Path(po["setup_sheet"]).read_text(encoding="utf-8"))
            self.assertTrue(all(Path(f).is_file() and "artifacts" not in Path(f).parts for f in got["files"]))
            listed = {x["path"] for x in outputs.listing(self.st, self.st.load(self.p["id"]))["files"]}
            self.assertTrue(set(got["files"]) <= listed, "verify and get_project name them too")
            sm = out(await srv.call_tool("cam_simulate", {"project": self.p["id"]}))
            self.assertEqual(sm["status"]["state"], "current")
        os.environ["FORM_DATA"] = str(self.st.root)
        asyncio.run(go())

    def test_6_cli_and_mcp(self):
        # the Studio's own data folder: another test module may have set FORM_DATA before this one was imported
        env = {**os.environ, "FORM_DATA": str(self.st.root), "PYTHONPATH": str(ROOT)}
        r = subprocess.run([sys.executable, "-m", "form", "cam", "status", self.p["id"]], capture_output=True, text=True, encoding="utf-8", env=env, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(json.loads(r.stdout)["state"], ("current", "stale", "planned", "posted"))
        r = subprocess.run([sys.executable, "-m", "form", "cam", "materials"], capture_output=True, text=True, encoding="utf-8", env=env, cwd=ROOT)
        self.assertIn("aluminum_wrought", r.stdout)
        r = subprocess.run([sys.executable, "-m", "form", "cam", "posts"], capture_output=True, text=True, encoding="utf-8", env=env, cwd=ROOT)
        self.assertEqual(set(json.loads(r.stdout)), {"grbl", "linuxcnc", "fanuc", "haas", "marlin"})
        from form import mcp_server
        names = {t.name for t in asyncio.run(mcp_server.build().list_tools())}
        self.assertTrue({"cam_plan", "cam_post", "cam_simulate"} <= names)
        o = cam.options_from_cli(["6mm-flat", json.dumps(BALL)], "aluminum", ["machine.rapid=5000", "setups=auto", "stock.margin_xy=6"])
        self.assertEqual(o["tools"][0], "6mm-flat")
        self.assertEqual(o["tools"][1]["kind"], "ball")
        self.assertEqual(o["machine"], {"rapid": 5000})
        self.assertEqual(o["setups"], "auto")
        self.assertEqual(o["stock"], {"margin_xy": 6})


class StockMesh(unittest.TestCase):
    def test_flat_stock_is_drawn_as_few_rectangles_with_the_grid_s_own_shape_and_normals(self):
        import importlib.util
        if importlib.util.find_spec("PySide6") is None:       # the comparison uses the app's own normals (Qt)
            self.skipTest("PySide6 is not installed in this run")
        import numpy as np

        from form.app.geometry import smooth_normals
        from form.cam import stock_triangles
        nx, ny = 60, 80
        Z = np.full((nx, ny), 10.0)
        Z[15:45, 20:60] = 6.0                                   # a pocket floor
        Z[25:30, 30:35] += np.arange(25).reshape(5, 5) * 0.01   # a patch that is not flat
        st = np.zeros((nx, ny), np.uint8)
        st[35:40, 40:45] = 1                                    # leftover: its own colour, never merged with the floor
        idx = np.arange(nx * ny).reshape(nx, ny)
        a, b, c, d = idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel(), idx[:-1, 1:].ravel()
        grid = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
        tri = stock_triangles(Z, st)
        self.assertLess(len(tri), len(grid) / 5)
        gx, gy = np.meshgrid(np.arange(nx), np.arange(ny), indexing="ij")
        P = np.stack([gx.ravel(), gy.ravel(), Z.ravel()], 1).astype(float)

        def area(t):
            p, q, r = P[t[:, 0]], P[t[:, 1]], P[t[:, 2]]
            return np.cross(q - p, r - p)[:, 2]
        self.assertAlmostEqual(float(area(tri).sum()), float(area(grid).sum()))     # covers the grid once, one winding
        self.assertTrue((area(tri) > 0).all())
        used = np.unique(tri)
        np.testing.assert_allclose(smooth_normals(P, tri)[used], smooth_normals(P, grid)[used], atol=1e-6)
        merged = [t for t in tri if np.ptp(P[t, :2], axis=0).max() > 1]
        self.assertTrue(merged)
        for t in merged:                                        # a merged rectangle: one height, one status
            self.assertEqual((len(set(st.ravel()[t])), float(np.ptp(Z.ravel()[t]))), (1, 0.0))
        noisy = Z + np.random.default_rng(0).random(Z.shape)
        self.assertEqual(len(stock_triangles(noisy, st)), len(grid))               # nothing flat: the grid as it was

    def test_a_view_saved_with_the_whole_grid_is_re_meshed_from_it_without_simulating(self):
        import base64

        import numpy as np

        from form import cam
        nx, ny = 40, 30
        Z = np.full((nx, ny), 10.0)
        Z[10:30, 8:22] = 6.0
        st = np.zeros((nx, ny), np.uint8)
        st[12:15, 10:13] = 1
        th = np.radians(30)                                     # a setup turned about x: the grid is not along z
        R = np.array([[1, 0, 0], [0, np.cos(th), -np.sin(th)], [0, np.sin(th), np.cos(th)]])
        org = np.array([3.0, -2.0, 1.0])
        gx, gy = np.meshgrid(np.arange(nx) * 0.5, np.arange(ny) * 0.5, indexing="ij")
        V = (np.stack([gx.ravel(), gy.ravel(), Z.ravel()], 1) + org) @ R
        idx = np.arange(nx * ny).reshape(nx, ny)
        a, b, c, d = idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel(), idx[:-1, 1:].ravel()
        grid = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
        cols = np.array([[216, 211, 200, 255], [233, 184, 96, 255]], np.uint8)[st.ravel()]

        def enc(x, dt):
            return base64.b64encode(np.ascontiguousarray(x, dt).tobytes()).decode()
        v = {"setups": [{"frame": {"R": R.tolist(), "origin": org.tolist()},
                         "stock": {"positions": enc(V, np.float32), "indices": enc(grid, np.uint32), "colors": enc(cols, np.uint8),
                                   "status": enc(st.ravel(), np.uint8), "grid": [nx, ny], "vertices": nx * ny, "cell_mm": 0.5}}]}
        self.assertTrue(cam.lighten_view(v))
        self.assertFalse(cam.lighten_view(v))                   # once
        s = v["setups"][0]["stock"]
        tri = np.frombuffer(base64.b64decode(s["indices"]), np.uint32).reshape(-1, 3)
        self.assertEqual(s["triangles"], len(tri))
        self.assertEqual(len(tri), len(cam.stock_triangles(Z, st)))     # as a fresh simulation's view draws it
        P = np.frombuffer(base64.b64decode(s["positions"]), np.float32).reshape(-1, 3).astype(float)
        self.assertEqual(len(P), s["vertices"])
        self.assertEqual(len(np.frombuffer(base64.b64decode(s["status"]), np.uint8)), len(P))

        def area(P, t):
            return float(np.linalg.norm(np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]]), axis=1).sum())
        self.assertAlmostEqual(area(P, tri), area(V, grid), delta=1e-3)


if __name__ == "__main__":
    unittest.main()
