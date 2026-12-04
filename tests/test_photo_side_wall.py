"""A thick part photographed at an angle: the side wall shows in its outline and made it read wide (a handle came out
about twice its volume). Synthetic photos of known build123d parts (tests/photo_scene.py: a pinhole camera 30 to 60
degrees off square, a bank card on the table) check that the face comes back at its true size: from the card's
camera, or with no card from where the round things come out round; and that a photo that cannot be corrected is
left as traced with bounds, never stretched larger."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import photo_scene as S  # noqa: E402

from form import phototrace as PT  # noqa: E402


def area(P) -> float:
    P = np.asarray(P, float)
    x, y = P[:, 0], P[:, 1]
    return float(0.5 * abs((x * np.roll(y, -1) - np.roll(x, -1) * y).sum()))


def outer_area(truth) -> float:
    return truth["area"] + sum(np.pi * d * d / 4 for d in truth["holes"])


SCENES = {                     # part, camera tilt, yaw, where the card lies (mm on the table)
    "handle50": (S.handle, 50, 15, (100, -75)),
    "bracket35": (S.bracket, 35, -20, (60, 75)),
    "wrench60": (S.wrench, 60, 30, (75, 60)),
}


class SideWall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        cls.shots = {}
        for name, (fn, tilt, yaw, card) in SCENES.items():
            part, truth = fn()
            for with_card in (True, False):
                f = cls.d / f"{name}_{'card' if with_card else 'nocard'}.png"
                S.render(part, f, tilt, yaw, card_at=card if with_card else None)
                cls.shots[(name, with_card)] = (f, truth)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check(self, r, truth, tol_len=0.04, tol_area=0.06):
        L, W = sorted(r["size_mm"], reverse=True)
        self.assertAlmostEqual(L / truth["length"], 1.0, delta=tol_len, msg=r["headline"])
        self.assertAlmostEqual(W / truth["width"], 1.0, delta=tol_len + 0.02, msg=r["headline"])
        a = area(r["outline_mm"])
        self.assertAlmostEqual(a / outer_area(truth), 1.0, delta=tol_area, msg=r["headline"])

    def test_a_card_seen_at_an_angle_is_found_and_gives_the_camera(self):
        f, truth = self.shots[("handle50", True)]
        r = PT.trace(f)
        self.assertEqual(r["scale"]["kind"], "card")
        cam = r["side_wall"]["camera"]
        self.assertAlmostEqual(cam["tilt_deg"], 50, delta=2)
        self.assertAlmostEqual(cam["focal_length_px"], 960, delta=60)

    def test_without_the_thickness_the_outline_reads_large_and_says_so(self):
        f, truth = self.shots[("handle50", True)]
        r = PT.trace(f)
        self.assertIn("note", r["side_wall"])
        self.assertIn("SIDE WALL", r["headline"])
        self.assertGreater(area(r["outline_mm"]), 1.1 * outer_area(truth))

    def test_with_a_card_and_the_thickness_the_face_comes_back(self):
        for name in SCENES:
            with self.subTest(name):
                f, truth = self.shots[(name, True)]
                r = PT.trace(f, thickness_mm=truth["t"])
                self.assertTrue(r["side_wall"]["applied"], r["side_wall"])
                self.check(r, truth)

    def test_no_card_a_given_length_and_round_things_correct_it(self):
        for name in ("handle50", "bracket35"):
            with self.subTest(name):
                f, truth = self.shots[(name, False)]
                r = PT.trace(f, {"kind": "length", "length_mm": truth["length"]}, rectify="round_ends",
                             thickness_mm=truth["t"])
                self.assertIn("rectified", r)
                self.assertAlmostEqual(r["rectified"]["tilt_deg"], SCENES[name][1], delta=3)
                self.assertEqual(r["scale"]["kind"], "length")
                self.check(r, truth, 0.03, 0.05)

    def test_one_round_end_does_not_pin_the_tilt_and_nothing_is_stretched(self):
        f, truth = self.shots[("wrench60", False)]
        r = PT.trace(f, {"kind": "length", "length_mm": truth["length"]}, rectify="round_ends")
        self.assertNotIn("rectified", r)
        self.assertIn("bounds", r["square_on"])
        self.assertIn("only one round thing", r["square_on"]["warning"])

    def test_widths_along_the_part_are_given(self):
        f, truth = self.shots[("handle50", True)]
        r = PT.trace(f, thickness_mm=truth["t"])
        w = [x for x in r["widths_mm"]["width_mm"] if x]
        self.assertGreater(len(w), 8)
        self.assertAlmostEqual(float(np.median(w[2:8])), truth["shaft_w"], delta=1.5)    # the shaft
        self.assertAlmostEqual(max(w), truth["width"], delta=3.0)      # the head

    def test_bad_thickness_and_one_circle_set_are_refused(self):
        from form import argcheck
        from form.studio import StudioError
        with self.assertRaises(StudioError):
            argcheck.run("photo_profile", {"photo": "/x.jpg", "thickness_mm": -2})
        argcheck.run("photo_profile", {"photo": "/x.jpg", "thickness_mm": 12, "reference": {"kind": "length",
                                                                                            "length_mm": 236}})
        f, _truth = self.shots[("handle50", False)]
        with self.assertRaises(PT.PhotoError):
            PT.trace(f, {"kind": "length", "length_mm": 200}, rectify={"circles": [[[1, 2], [3, 4], [5, 6], [7, 9], [2, 8]]]})


if __name__ == "__main__":
    unittest.main()
