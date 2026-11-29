"""Regression: drawing.make lays out a part that is not centred on the origin at the same scale as the centred part.

Root cause (form/drawing/sheet.py _draw_linear): a dimension's text boxes were appended, not replaced. The margins
pass lays each view's dimensions out once with the view at the sheet origin, so its boxes sat at the model's own
coordinates; on a part with its corner at the origin those stale boxes of two views collided, every scale failed the
overlap check and the search fell through to 1:200."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("FORM_DATA", tempfile.mkdtemp(prefix="form-offorigin-"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _lbracket(off):
    from build123d import Axis, Cylinder, Polyline, Pos, Rot, Vector, extrude, fillet, make_face
    pts = [(0, 0), (60, 0), (60, 6), (6, 6), (6, 40), (0, 40)]
    s = extrude(make_face(Polyline(*[Vector(x, 0, z) for x, z in pts], close=True)), amount=30, dir=(0, 1, 0))
    s = fillet(s.edges().filter_by(Axis.Y).filter_by(lambda e: abs(e.center().X - 6) < 1e-6 and abs(e.center().Z - 6) < 1e-6), 4.0)
    s = fillet(s.edges().filter_by(Axis.Z).filter_by(lambda e: abs(e.center().X - 60) < 1e-6), 5.0)
    s -= Pos(35, 15, 0) * Cylinder(3.3, 30)
    s -= Pos(0, 15, 25) * Rot(0, 90, 0) * Cylinder(3.3, 30)
    return Pos(*off) * s


def _scale(shape):
    from form import drawing
    from form.drawing import views
    raw = {"views": {v: views.project(shape, v, hidden=(v != "iso")) for v in ("front", "top", "right", "iso")},
           "sections": [], "measure": views.measure(shape)}
    out = drawing.make(raw, [{"key": "t", "unit": "mm"}], {"t": 6.0}, {}, {"title": "Off origin"}, "A3", "first")
    return tuple(out["sheet"]["scale"])


class OffOrigin(unittest.TestCase):
    def test_same_scale_wherever_the_part_sits(self):
        centred = _scale(_lbracket((-30, -15, 0)))
        # 60 x 40 x 30 mm on A3: 2:1 since a view's dimensions may take its other side (sheet.FLIPS); 1:1 before
        self.assertIn(centred, ((2, 1), (1, 1)))
        for off in ((0, 0, 0), (100, 50, 20), (-200, 30, -15)):
            with self.subTest(off=off):
                self.assertEqual(_scale(_lbracket(off)), centred)


if __name__ == "__main__":
    unittest.main()
