"""A requirement the kernel cannot match to the right face reads UNPROVEN with the reason, never FAIL against another
face; an outside diameter is measured on the outer envelope.

A real session (t01b, a lamp base) asked for "Base diameter 160 mm". The lower band was knurled, so the Ø160 rim had
no cylindrical face; the check took the nearest cylinder, the Ø144 foot, and the requirement read FAIL although the
overall diameter was 160.0 mm. Here the knurled band is a prism of many flat facets with its tips on Ø160, as the
knurl's diamonds are."""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from build123d import Box, Cylinder, Pos, RegularPolygon, extrude  # noqa: E402

from form import contract, proving  # noqa: E402


def lamp_base(rim_d: float = 160.0, facets: int = 180):
    """A turned base: a Ø144 foot, a faceted (knurl-like) band with its tips on rim_d, a Ø26 collar, a Ø10.2 bore."""
    foot = Pos(0, 0, 2) * Cylinder(72, 4)
    band = Pos(0, 0, 4) * extrude(RegularPolygon(rim_d / 2, facets), 14)
    collar = Pos(0, 0, 28) * Cylinder(13, 10)
    return foot + band + collar - Pos(0, 0, 16) * Cylinder(5.1, 40)


def check(a: dict, shape) -> dict:
    return proving.check(contract.normalise(a), proving.Facts(shape))


class Envelope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = lamp_base()

    def test_an_overall_diameter_with_no_face_is_measured_on_the_envelope(self):
        for a in (contract.cylinder(160), contract.cylinder(160, "boss"), {**contract.cylinder(160, "boss"), "outer": True}):
            r = check(a, self.base)
            self.assertEqual(r["status"], "PASS", r)
            self.assertEqual(r["evidence"], "computed")
            self.assertIn("outer envelope", r["measured_text"])
            self.assertAlmostEqual(r["measured"], 160.0, delta=0.02)
            self.assertIn("round all the way", r["method"])

    def test_a_wrong_outside_diameter_fails_on_the_envelope_not_on_the_foot(self):
        r = check({**contract.cylinder(150, "boss"), "outer": True}, self.base)
        self.assertEqual(r["status"], "FAIL")
        self.assertAlmostEqual(r["measured"], 160.0, delta=0.02)               # the outside, not the Ø144 foot
        self.assertIn("outer envelope", r["measured_text"])

    def test_a_size_no_face_has_is_unproven_not_a_fail_against_another_face(self):
        r = check(contract.cylinder(60), self.base)                              # the nearest faces are Ø26 and Ø144
        self.assertEqual(r["status"], "UNPROVEN", r)
        self.assertTrue(r["unmatched"])
        self.assertEqual(r["evidence"], "none")
        self.assertIn("another face", r["why"])
        self.assertIn("Ø160", r["why"])                                          # and what the envelope is
        r = check(contract.cylinder(20, "bore"), self.base)                     # the only bore is Ø10.2
        self.assertEqual(r["status"], "UNPROVEN")
        # a count is a measurement: no round hole of that size is zero of them
        self.assertEqual(check(contract.holes(4, 5), self.base)["status"], "FAIL")
        self.assertEqual(check(contract.bolt_circle(4, 5, 100), self.base)["status"], "FAIL")

    def test_a_near_miss_on_the_face_meant_still_fails(self):
        r = check(contract.cylinder(10.6, "bore"), self.base)                   # the Ø10.2 bore, 0.4 mm small
        self.assertEqual((r["status"], r["measured"]), ("FAIL", 10.2))
        r = check(contract.cylinder(146), self.base)                            # the Ø144 foot, 2 mm small
        self.assertEqual(r["status"], "FAIL")
        r = check(contract.holes(1, 10.5), self.base)
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(check(contract.cylinder(10.2, "bore"), self.base)["status"], "PASS")
        self.assertEqual(check(contract.cylinder(144), self.base)["status"], "PASS")

    def test_a_square_is_not_a_round_envelope(self):
        side = 160 / 2 ** 0.5                                                    # its diagonal is 160
        plate = Box(side, side, 6) - Cylinder(10, 6)
        r = check(contract.cylinder(160), plate)
        self.assertNotEqual(r["status"], "PASS", r)
        self.assertEqual(r["status"], "UNPROVEN")                                # a Ø20 hole is not the Ø160 meant
        self.assertEqual(check(contract.cylinder(160), Box(side, side, 6))["status"], "FAIL")   # nothing round at all

    def test_a_smooth_rim_is_still_read_off_its_face(self):
        smooth = Cylinder(80, 14) + Pos(0, 0, -9) * Cylinder(72, 4)
        r = check(contract.cylinder(160), smooth)
        self.assertEqual(r["status"], "PASS")
        self.assertEqual(r["measured_text"], "Ø160 mm (nearest)")


class Brief(unittest.TestCase):
    def test_a_base_or_overall_diameter_is_an_outside_diameter(self):
        for goal, text in (("Base diameter 160 mm", "overall Ø160 mm"), ("Overall diameter 90 mm", "overall Ø90 mm"),
                           ("total diameter of 40 mm", "overall Ø40 mm")):
            a = contract.compile_brief({"goal": goal})["assertions"]
            self.assertEqual([(x["text"], x["of"], x.get("outer")) for x in a], [(text, "boss", True)], goal)

    def test_an_unmatched_requirement_holds_a_release(self):
        sheet = {"rows": [{"requirement": "Ø60 mm cylinder", "status": "UNPROVEN", "unmatched": True,
                           "measured_text": "no cylindrical face of Ø60 (found Ø26)"}]}
        with mock.patch.object(contract, "of", return_value={"assertions": [{}]}), \
                mock.patch.object(contract, "prove", return_value=sheet):
            why = contract.gate_reason(None, {"head": 3})
        self.assertIn("could not be matched to a face on r03", why)
        sheet["rows"][0].pop("unmatched")                                        # a wall nobody could measure: not held
        with mock.patch.object(contract, "of", return_value={"assertions": [{}]}), \
                mock.patch.object(contract, "prove", return_value=sheet):
            self.assertIsNone(contract.gate_reason(None, {"head": 3}))


class PartsApart(unittest.TestCase):
    """A design of several parts laid apart (a box beside its lid): the size is not the box round all of them."""

    def setUp(self):
        from build123d import Compound
        self.f = proving.Facts(Compound([Box(84, 64, 34), Pos(0, 120, 0) * Box(84, 64, 3)]))

    def size(self, *w):
        return proving.check(contract.bbox(*w, tol=0.5, any_order=True), self.f)

    def test_the_largest_part_is_measured(self):
        r = self.size(84, 64, 34)
        self.assertEqual(r["status"], "PASS", r)
        self.assertIn("largest part", r["measured_text"])

    def test_a_largest_part_over_the_size_fails(self):
        r = self.size(80, 60, 30)
        self.assertEqual(r["status"], "FAIL", r)
        self.assertEqual(sorted(r["measured"]), [34, 64, 84])

    def test_a_largest_part_under_the_size_is_not_proven(self):
        self.assertEqual(self.size(90, 70, 40)["status"], "UNPROVEN")

    def test_one_solid_is_measured_as_before(self):
        f = proving.Facts(Box(84, 64, 34))
        self.assertEqual(proving.check(contract.bbox(80, 60, 30, tol=0.5, any_order=True), f)["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
