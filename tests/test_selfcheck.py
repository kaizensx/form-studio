"""A complete product (form/selfcheck.py) and the helpers that make one (form/craft/mechanisms.py).

The designs are cut down from what agents wrote in the head-to-head runs (2026-12-04): mouse shells split at a flat
parting plane with nothing between them, a desk clamp whose jaw is the desk's 25 mm, a knob that is a plain cylinder.
Each passed every check it had. The self-check names each one, and stays quiet on the exemplars that do it right.
The helpers: a clearance by process and material, a snap sized from the material's permissible strain with a root
fillet and its engagement after clearance, a pin hinge whose clearance comes from the same model, and a lip joint
whose lip sits inside its rebate.
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FORM_SKIP_UI", "1")

from form import selfcheck  # noqa: E402

MOUSE = '''
from build123d import Align, Box, Pos
from form import craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param
UP, DOWN = (Align.CENTER, Align.CENTER, Align.MIN), (Align.CENTER, Align.CENTER, Align.MAX)


class Design(FeatureDesign):
    title = "Ergonomic mouse shell"
    params = [Param("length", "Length", 120, 105, 135, 0.5, "mm", "brief", "form"),
              Param("wall", "Wall", 2.0, 1.2, 3, 0.1, "mm", "brief", "hollow"),
              Param("parting_z", "Parting line height", 7, 4, 20, 0.5, "mm", "interface", "split")]

    @feature("Parting line", parts=1, role="interface")
    def split(self, v, body):
        z = v["parting_z"]
        top = body & Pos(0, 0, z) * Box(400, 400, 400, align=UP)
        bottom = body & Pos(0, 0, z) * Box(400, 400, 400, align=DOWN)
        return craft.parts(top_shell=top, bottom_shell=bottom, touching=[("top_shell", "bottom_shell")])
'''

CLAMP = '''
from build123d import Box, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title, summary = "Clamp hook", "A C-clamp over the desk edge; the hook hangs below the desktop."
    params = [Param("desk_t", "Desk thickness", 25, 12, 45, 0.5, "mm", "brief", "clamp"),
              Param("wall_t", "Clamp wall thickness", 6, 3, 8, 0.5, "mm", "form", "clamp"),
              Param("jaw_l", "Jaw length", 60, 30, 90, 1, "mm", "form", "clamp")]

    @feature("Clamp")
    def clamp(self, v, body):
        t, wt, L = v["desk_t"], v["wall_t"], v["jaw_l"]
        return Box(L, 30, t + 2 * wt) - Pos(wt, 0, 0) * Box(L, 30, t)
'''

KNOB = '''
from build123d import Cylinder, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Knob"
    params = [Param("d", "Diameter", 50, 20, 80, 1, "mm", "brief", "knob"),
              Param("h", "Height", 15, 8, 30, 0.5, "mm", "brief", "knob")]

    @feature("Knob")
    def knob(self, v, body):
        return Cylinder(v["d"] / 2, v["h"]) - Pos(0, 0, -3) * Cylinder(3.15, 12)
'''


def ids(*a, **k):
    return [f["id"] for f in selfcheck.findings(*a, **k)]


class Findings(unittest.TestCase):
    def test_shells_with_nothing_between_them(self):
        self.assertEqual(selfcheck.parts_in(MOUSE), 2)
        self.assertEqual(ids("Ergonomic mouse shell", "A two-part mouse shell, top and bottom", MOUSE, 2), ["joint"])
        fixed = MOUSE.replace("return craft.parts(", "lip = craft.shell_lip(lambda d: body, v['wall'], z)\n"
                              "        return craft.parts(")
        self.assertEqual(ids("Ergonomic mouse shell", "", fixed, 2), [])
        screws = MOUSE.replace("return craft.parts(", "bottom = bottom + Pos(0, 0, 0) * craft.boss_array([])\n"
                               "        return craft.parts(")
        self.assertEqual(ids("Ergonomic mouse shell", "", screws, 2), [])

    def test_shells_split_with_a_gap_are_still_a_joint_to_make(self):
        # the rerun of the same task: a 0.2 mm gap at the split and craft.fuse(min_solids=2), no touching= at all
        gap = MOUSE.replace("return craft.parts(top_shell=top, bottom_shell=bottom, touching=[(\"top_shell\", "
                            "\"bottom_shell\")])", "return craft.fuse(top, bottom, max_solids=2, min_solids=2)")
        self.assertNotEqual(gap, MOUSE)
        self.assertEqual(selfcheck.parts_in(gap), 2)
        self.assertEqual(ids("Ergonomic mouse shell", "", gap, 2), ["joint"])

    def test_a_clamp_sized_to_the_desk(self):
        brief = "Something to hang my headphones at my desk (the desktop is 25 mm thick)."
        f = selfcheck.findings("Headphone hanger", brief, CLAMP, 1)
        self.assertEqual([x["id"] for x in f], ["clearance"])
        self.assertIn("Desk thickness is 25 mm", f[0]["text"])
        self.assertIn("craft.clearance", f[0]["fix"])
        fixed = CLAMP.replace('Param("jaw_l"', 'Param("slide_clearance", "Clearance", 0.4, 0, 2, 0.1, "mm", "form", '
                              '"clamp"),\n              Param("jaw_l"')
        self.assertEqual(ids("Headphone hanger", brief, fixed, 1), [])

    def test_a_knob_that_is_a_puck(self):
        self.assertEqual(ids("Knob", "A 50 mm control knob for a 6 mm D-shaft", KNOB, 1), ["grip"])
        fluted = KNOB.replace("return Cylinder", "body = Cylinder(v['d'] / 2, v['h'])\n        for loc in "
                              "PolarLocations(v['d'] / 2, 24):\n            body -= loc * Cylinder(1.6, 40)\n"
                              "        return Cylinder")
        self.assertEqual([x for x in ids("Knob", "A 50 mm control knob", fluted, 1) if x == "grip"], [])

    def test_a_fixed_part_is_never_given_a_grip(self):
        # h2h 11_cnc: "socket head cap screw" in a mounting plate's brief read as a hand-turned cap, and the plate was
        # told to get flutes or a knurl. Hardware and process words are not the part; a plate, a bracket or an
        # enclosure is never held by hand, whatever its brief says.
        smooth = KNOB.replace('title = "Knob"', 'title = "Part"')
        brief = ("CNC-machined aluminium 6061 mounting plate, 120 x 80 x 10 mm, four M5 counterbored through holes "
                 "(ISO 4762 socket head cap screw), a pocket, a 1 mm chamfer round the top edge")
        self.assertNotIn("grip", ids("6061 mounting plate", brief, smooth, 1))
        for name, text in (("Motor bracket", "a bracket with a handle the load of 20 kg, M6 cap screws"),
                           ("Electronics enclosure", "lid pull direction +Z, held by M3 button head cap screws"),
                           ("Cable clamp block", "clamp a cable with two M4 cap screws; the vise grip depth"),
                           ("Fixture plate", "a knob-free plate for the vise")):
            self.assertNotIn("grip", ids(name, text, smooth, 1), name)
        # a part that is held is still found, by its name or (a name that says nothing) by its request
        self.assertIn("grip", ids("Drawer pull", "", smooth, 1))
        self.assertIn("grip", ids("Part", "a cap for a bottle that twists off", smooth, 1))
        self.assertNotIn("grip", ids("Part", "an M6 button head cap screw boss", smooth, 1))

    def test_the_exemplars_are_complete(self):
        for name in ("mouse", "knurled_knob", "headphone_hook", "hinged_case", "electronics_enclosure",
                     "quick_release_clamp", "ergonomic_handle", "bottle_and_cap"):
            src = (ROOT / "form" / "exemplars" / f"{name}.py").read_text(encoding="utf-8")
            self.assertEqual(ids(name.replace("_", " "), "", src, selfcheck.parts_in(src)), [], name)


class Helpers(unittest.TestCase):
    def test_clearance_by_process_and_material(self):
        from form import craft
        self.assertEqual(craft.clearance("pin")["value"], 0.4)
        self.assertEqual(craft.clearance("pin", material="PETG")["value"], 0.45)
        self.assertEqual(craft.clearance("pin", "mjf")["value"], 0.5)
        self.assertLess(craft.clearance("slide", "cnc")["value"], 0.1)
        self.assertEqual(craft.clearance("lip")["provenance"], "assumed")
        with self.assertRaises(Exception):
            craft.clearance("pin", "laser")

    def test_snap_sized_from_the_material_with_root_fillet_and_engagement(self):
        from form import craft
        s = craft.cantilever_snap(material="PETG", thickness=1.6, undercut=1.0)
        self.assertLessEqual(s["strain"], s["allowed_strain"])                       # long enough for PETG
        self.assertEqual(s.dims["allowed_strain"]["provenance"], "computed")
        self.assertEqual(s["root_fillet_r"], 0.8)
        self.assertAlmostEqual(s["engagement"], 1.0 - craft.clearance("snap", material="PETG")["value"])
        self.assertTrue(s["hook"].is_valid)
        plain = craft.cantilever_snap(material="PETG", thickness=1.6, undercut=1.0, root_r=0)
        self.assertGreater(s["hook"].volume, plain["hook"].volume)                    # the fillets are material
        short = craft.cantilever_snap(length=6, thickness=1.6, undercut=1.0, material="PETG")
        row = next(c for c in short.checks if c["id"] == "snap_strain")
        self.assertEqual(row["status"], "FAIL")
        self.assertIn(f"{s.dims['length_for_strain']['value']:.1f} mm beam", row["detail"])
        shallow = craft.cantilever_snap(undercut=0.6, clearance=0.3)
        self.assertEqual(next(c for c in shallow.checks if c["id"] == "snap_engagement")["status"], "WARN")

    def test_pin_hinge_clearance_from_the_model_and_root_fillets(self):
        from form import craft
        h = craft.pin_hinge(material="PETG")
        self.assertEqual(h["radial_clearance"], 0.45)
        self.assertEqual(craft.overlap(h["leaf_a"], h["leaf_b"]), 0.0)
        self.assertGreater(h["root_fillet_r"], 0)
        tight = craft.pin_hinge(clearance=0.25)
        self.assertEqual(next(c for c in tight.checks if c["id"] == "hinge_clearance")["status"], "WARN")

    def test_lip_joints_sit_in_their_rebates(self):
        from build123d import Align, Box, Location
        from form import craft
        j = craft.lip_joint(80, 50, 2.4, corner_r=6)
        self.assertAlmostEqual(j["lip_thickness"], 2.4 / 2 - craft.clearance("lip")["value"])
        self.assertLess(float(getattr(j["lip"] - j["rebate_cutter"], "volume", 0) or 0), 1e-3)
        B = (Align.CENTER, Align.CENTER, Align.MIN)
        s = craft.shell_lip(lambda d: Box(80 - 2 * d, 50 - 2 * d, 40 - 2 * d, align=B).moved(Location((0, 0, d))),
                            2.4, 10)
        self.assertGreater(s["lip"].volume, 0)
        self.assertLess(float(getattr(s["lip"] - s["rebate_cutter"], "volume", 0) or 0), 1e-3)
        with self.assertRaises(Exception):
            craft.lip_joint(40, 40, 1.0)                                              # no room for a lip


if __name__ == "__main__":
    unittest.main()
