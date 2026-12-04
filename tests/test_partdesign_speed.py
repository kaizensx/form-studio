"""The FreeCAD export's plan of a design of many parts, kept fast (form/partdesign.py, form/partdesign_routes.py).

t10: freecad_partdesign on an 18-part gearbox took 618 s (537 s in the plan): 163 s re-measuring part pairs while
the design built (tests/test_parts_memo.py), 405 s lofting gear outlines onto their other face. A part that passed
through a step unchanged is the same B-rep and needs no boolean to be called the same; a cap outline of more than
LOFT_MAX_EDGES edges is not lofted. A real taper is still found as a loft.
"""
import time
import unittest

from build123d import Box, Pos, RegularPolygon, Rectangle, extrude, loft, Plane

from form import partdesign, partdesign_routes as routes


class PlanSpeed(unittest.TestCase):
    def test_an_unchanged_part_is_the_same_without_a_boolean(self):
        a = Box(10, 10, 10)
        s = a.solids()[0]
        self.assertTrue(routes.identical(s, a.solids()[0]))
        self.assertTrue(routes.same(s, a.solids()[0]))
        moved = Pos(1, 0, 0) * s
        self.assertFalse(routes.identical(s, moved))
        self.assertFalse(routes.same(s, moved))
        self.assertTrue(partdesign._overlaps(s, s))
        self.assertFalse(partdesign._overlaps(s, Pos(30, 0, 0) * s))           # boxes apart: no boolean needed
        self.assertTrue(partdesign._overlaps(s, Pos(5, 0, 0) * s))

    def test_a_taper_is_still_a_loft(self):
        frustum = loft([Rectangle(20, 20).face(), Plane.XY.offset(15) * Rectangle(10, 10).face()], ruled=True)
        got = routes.loft2(frustum.solids()[0], "pad")
        self.assertIsNotNone(got)
        self.assertEqual(got["op"], "loft")

    def test_a_many_toothed_outline_is_not_lofted(self):
        many = extrude(RegularPolygon(20, routes.LOFT_MAX_EDGES + 12), amount=6).solids()[0]
        t = time.perf_counter()
        self.assertIsNone(routes.loft2(many, "pad"))
        self.assertLess(time.perf_counter() - t, 1.0)


if __name__ == "__main__":
    unittest.main()
