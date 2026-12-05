"""The brief parser on 30 real-shaped briefs: what it reads as the design's requirements, what it keeps as context
(the sizes of parts the design holds or uses: a bearing, a board, an M3x12 screw) and whether the audit finds the
numbers conflicting. Found in agent runs: a "5 x 16 x 5 mm" bearing read as the design's bounding box ("Impossible:
two 4 mm walls are thicker than the smallest size") and an M3x12 screw read as a thread missing its size."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from form import contract  # noqa: E402

#: (brief, the assertions read, the sizes kept as context, audit ok, missing items)
FIXTURES = [
    ('A gearbox housing on two 625 bearings (5 x 16 x 5 mm), 4 mm walls, lid held by M3x12 screws',
     ['walls at least 4 mm'], ['5 x 16 x 5 mm', 'M3x12'], True, []),
    ('Lid screws: M3x12 socket-head screws thread into heat-set inserts',
     [], ['M3x12'], True, []),
    ('A 100 x 60 x 30 mm box for an ESP32 board',
     ['size 100 x 60 x 30 mm (any orientation)'], [], True, []),
    ('An enclosure for a 60 x 40 x 15 mm board, 2 mm wall',
     ['walls at least 2 mm'], ['60 x 40 x 15 mm'], True, []),
    ('A cap tapped for M3x0.5x12',
     ['M3x0.5 thread'], [], True, []),
    ('A bolt with an M6x1 thread',
     ['M6x1 thread'], [], True, []),
    ('A boss with a threaded insert',
     [], [], True, ['thread']),
    ('A plate with an M4 tapped hole',
     ['M4 thread'], [], True, []),
    ('Flange: 4 x Ø5.2 on a 60 mm bolt circle, 80 x 80 mm, 8 mm thick',
     ['4 x Ø5.2 mm on a Ø60 mm bolt circle', 'size 80 x 80 x 8 mm (any orientation)'], [], True, []),
    ('A magnet pocket for 6 x 3 mm magnets in a 40 x 40 x 10 mm tile',
     ['size 40 x 40 x 10 mm (any orientation)'], ['6 x 3 mm'], True, []),
    ('A phone stand that holds a 75 x 160 x 9 mm phone, base 90 x 120 x 12 mm',
     ['size 90 x 120 x 12 mm (any orientation)'], ['75 x 160 x 9 mm'], True, []),
    ('Holder for an 18650 cell, Ø18.5 bore, 2 mm wall',
     ['Ø18.5 mm bore', 'walls at least 2 mm'], [], True, []),
    ('A spacer 20 x 20 x 5 mm with a Ø5 bore',
     ['size 20 x 20 x 5 mm (any orientation)', 'Ø5 mm bore'], [], True, []),
    ('Bracket 80 x 60 x 20 mm, two-part',
     ['size 80 x 60 x 20 mm (any orientation)', '2 separate part(s)'], [], True, []),
    ('A mount for a NEMA17 stepper (42 x 42 x 40 mm) with 4 x Ø3.4 on a 43.8 mm bolt circle',
     ['4 x Ø3.4 mm on a Ø43.8 mm bolt circle'], ['42 x 42 x 40 mm'], True, []),
    ('A knob, overall diameter 30 mm, Ø6 bore',
     ['overall Ø30 mm', 'Ø6 mm bore'], [], True, []),
    ('Use M5x0.8 tapped holes for the clamp',
     ['M5x0.8 thread'], [], True, []),
    ('Hinge pin M3x20 bolt and nut',
     [], ['M3x20'], True, []),
    ('A battery box for 4 AA batteries 14.5 x 50.5 mm, 2.4 mm wall',
     ['walls at least 2.4 mm'], ['14.5 x 50.5 mm'], True, []),
    ('A tray 200 x 150 x 30 mm, 1.6 mm walls',
     ['size 200 x 150 x 30 mm (any orientation)', 'walls at least 1.6 mm'], [], True, []),
    ('A case and lid, 3 separate parts',
     ['3 separate part(s)'], [], True, []),
    ('Thread: M8 thread on the boss',
     ['M8 thread'], [], True, []),
    ('Ring: outside diameter 40 mm, bore diameter 30 mm, 3 mm wall',
     ['Ø40 mm boss', 'Ø30 mm bore', 'walls at least 3 mm'], [], True, []),
    ('Ring: outside diameter 40 mm, bore diameter 38 mm, 3 mm wall',
     ['Ø40 mm boss', 'Ø38 mm bore', 'walls at least 3 mm'], [], False, []),
    ('A lamp base 160 x 160 x 40 mm with a Ø10 cable hole',
     ['size 160 x 160 x 40 mm (any orientation)', 'Ø10 mm cylinder'], [], True, []),
    ('Fit a 85.6 x 54 mm card in a wallet 95 x 62 x 8 mm',
     ['size 95 x 62 x 8 mm (any orientation)'], ['85.6 x 54 mm'], True, []),
    ('Pulley on a 608 bearing, 8 x 22 x 7 mm, Ø40 outer',
     ['Ø40 mm boss'], ['8 x 22 x 7 mm'], True, []),
    ('Screw holes for M3 screws, 3 holes Ø3.4 in a row 20 mm apart',
     ['3 x Ø3.4 mm in a row, 20 mm apart'], ['M3'], True, []),
    ('M2.5x6 screws hold the 65 x 30 mm board to standoffs',
     [], ['65 x 30 mm', 'M2.5x6'], True, []),
    ('A 2 mm wall on a 3 mm wide 3 mm tall 3 mm deep box: 3 x 3 x 3 mm',
     ['walls at least 2 mm', 'size 3 x 3 x 3 mm (any orientation)'], [], False, []),
]


class BriefFixtures(unittest.TestCase):
    def test_thirty_briefs(self):
        self.assertEqual(len(FIXTURES), 30)
        for text, want, ctx, ok, missing in FIXTURES:
            with self.subTest(text=text):
                b = contract.compile_brief({"goal": text})
                au = b["audit"]
                self.assertEqual([a["text"] for a in b["assertions"]], want)
                self.assertEqual([x["quote"] for x in au.get("not_the_design", [])], ctx)
                self.assertEqual(au["ok"], ok)
                self.assertEqual([x["what"] for x in au["missing"]], missing)

    def test_a_bearing_size_is_not_the_design(self):
        au = contract.compile_brief({"goal": "A housing on two 625 bearings (5 x 16 x 5 mm), 4 mm walls"})["audit"]
        self.assertTrue(au["ok"], au)                                   # was: two 4 mm walls thicker than 5 mm

    def test_an_inside_size_is_not_the_outside(self):
        """"internal space 80 x 60 x 30 mm" is the room the box leaves: never its bounding box (a head-to-head run
        failed a correct box on 84 x 166 x 34 mm against it)."""
        for t in ("A snap-fit lidded box for a PCB: internal space 80 x 60 x 30 mm, 2 mm walls",
                  "an enclosure with 80 x 60 x 30 mm of clear space inside", "a box 80 x 60 x 30 mm inside"):
            found, _ = contract.parse_text(t)
            self.assertFalse([a for a in found if a["kind"] == "bbox"], t)
        found, _ = contract.parse_text("A bracket 80 x 60 x 30 mm overall")
        self.assertEqual([a["size"] for a in found if a["kind"] == "bbox"], [[80.0, 60.0, 30.0]])

    def test_screw_length_is_not_a_pitch(self):
        self.assertEqual(contract._pitch(3.0, "12", None), None)
        self.assertEqual(contract._pitch(3.0, "0.5", "12"), 0.5)
        found, missing = contract.parse_text("lid held by M3x12 screws that thread into inserts")
        self.assertEqual(found, [])
        self.assertEqual(missing, [])

    def test_holes_on_a_rectangle_are_a_requirement_and_are_measured(self):
        """"four M5 counterbored through holes on a 100 x 60 mm pattern" (h2h 11_cnc) was not on the proof sheet: no
        kind said holes on a rectangle, and a row 100 mm apart stood in for it. It is read and measured now."""
        prompt = ("Design a CNC-machined aluminium 6061 mounting plate, 120 x 80 x 10 mm, with a 60 x 40 mm pocket 5 mm "
                  "deep in the middle (corner radii that suit a 6 mm end mill), four M5 counterbored through holes on a "
                  "100 x 60 mm pattern, and a 1 mm chamfer around the top edge.")
        found, _ = contract.parse_text(prompt)
        rect = [a for a in found if a["kind"] == "hole_rect"]
        self.assertEqual(len(rect), 1, found)
        self.assertEqual((rect[0]["count"], rect[0]["a"], rect[0]["b"], rect[0].get("hole_d")), (4, 100.0, 60.0, None))
        self.assertFalse([a for a in found if a["kind"] == "pattern"])
        for t, d in (("4 x Ø5.5 holes on a 100 x 60 mm rectangle", 5.5), ("4 holes Ø5.5 spaced 100 x 60 mm", 5.5),
                     ("four M5 clearance holes on a 100 x 60 mm rectangular pattern", None)):
            (a,) = [x for x in contract.parse_text(t)[0] if x["kind"] == "hole_rect"]
            self.assertEqual(a.get("hole_d"), d, t)
        c = contract.compile_brief({"goal": prompt})
        self.assertTrue(c["audit"]["ok"], c["audit"])
        bad = contract.compile_brief({"goal": "a plate 120 x 80 x 10 mm with four M5 holes on a 200 x 60 mm pattern"})
        self.assertTrue(bad["audit"]["impossible"])                    # the rectangle does not fit on the part
        with self.assertRaises(contract.ContractError):
            contract.normalise({"kind": "hole_rect", "count": 3, "a": 10, "b": 10})
        # measured on the solid: the four holes at the corners, either way round; another rectangle is a FAIL
        from build123d import Align, Box, Cylinder, Pos
        from form import proving
        bot = (Align.CENTER, Align.CENTER, Align.MIN)
        b = Box(120, 80, 10, align=bot)
        for sx in (-1, 1):
            for sy in (-1, 1):
                b = b - Pos(sx * 50, sy * 30, -1) * Cylinder(2.75, 12, align=bot)
                b = b - Pos(sx * 50, sy * 30, 4.5) * Cylinder(5, 6.5, align=bot)
        f = proving.Facts(b)
        ok = proving.check(rect[0], f)
        self.assertEqual(ok["status"], "PASS", ok)
        self.assertEqual(ok["measured"]["sides"], [100.0, 60.0])
        self.assertEqual(proving.check(contract.normalise(contract.hole_rect(4, 60, 100, 5.5)), f)["status"], "PASS")
        self.assertEqual(proving.check(contract.normalise(contract.hole_rect(4, 100, 50)), f)["status"], "FAIL")
        self.assertEqual(proving.check(contract.normalise(contract.hole_rect(6, 100, 60)), f)["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
