"""2D drawing to editable 3D CAD (form/drawing/tocad.py): fixtures are the engine's own drawings of known parts (a
flange, an L-bracket with fillets, a stepped shaft with chamfers, a block with counterbored holes), written as SVG,
DXF and PDF, so the ground truth is the solid they were drawn from. Each is read back, rebuilt, drawn again and
compared. Failure paths: unreadable files, a conflicting dimension, a disagreeing scale, missing views, no
dimensions. Each must ask or report, never build silently."""
import atexit
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form.drawing import render, tocad, views  # noqa: E402

# PDF is drawn by Qt (the app extra); an engine-only install (CI's unit shards) reads the SVG and DXF of each fixture
QT = render.qt_ready()
FORMATS = ("svg", "dxf", "pdf") if QT else ("svg", "dxf")

TMP = Path(tempfile.mkdtemp(prefix="form-tocad-"))
atexit.register(shutil.rmtree, TMP, True)


def _block():
    from build123d import Align, Box, Cylinder, Pos
    s = Box(80, 50, 20)
    for x in (-25, 25):
        s -= Pos(x, 0, 0) * Cylinder(3.3, 30)
        s -= Pos(x, 0, 4) * Cylinder(5.5, 12, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return s, {"cbd": 6.0}


def _flange():
    from build123d import Align, Cylinder, Pos
    B = (Align.CENTER, Align.CENTER, Align.MIN)
    s = Cylinder(40, 10, align=B) + Cylinder(20, 25, align=B)
    s -= Cylinder(10, 60)
    for x, y in ((30, 0), (0, 30), (-30, 0), (0, -30)):
        s -= Pos(x, y, 0) * Cylinder(4, 40)
    return s, {"hub": 15.0, "t": 10.0}


def _shaft():
    from build123d import Align, Cylinder, GeomType, Pos, Rot, chamfer
    B = (Align.CENTER, Align.CENTER, Align.MIN)
    s = (Rot(0, 90, 0) * Cylinder(10, 30, align=B) + Pos(30, 0, 0) * Rot(0, 90, 0) * Cylinder(15, 40, align=B)
         + Pos(70, 0, 0) * Rot(0, 90, 0) * Cylinder(8, 25, align=B))
    ends = s.edges().filter_by(GeomType.CIRCLE).filter_by(lambda e: abs(e.center().X) < 1e-6 or abs(e.center().X - 95) < 1e-6)
    return chamfer(ends, 1.0), {"l1": 30.0, "l2": 40.0}


def _lbracket():
    from build123d import Axis, Cylinder, Polyline, Pos, Rot, Vector, extrude, fillet, make_face
    pts = [(0, 0), (60, 0), (60, 6), (6, 6), (6, 40), (0, 40)]
    s = extrude(make_face(Polyline(*[Vector(x, 0, z) for x, z in pts], close=True)), amount=30, dir=(0, 1, 0))
    s = fillet(s.edges().filter_by(Axis.Y).filter_by(lambda e: abs(e.center().X - 6) < 1e-6 and abs(e.center().Z - 6) < 1e-6), 4.0)
    s = fillet(s.edges().filter_by(Axis.Z).filter_by(lambda e: abs(e.center().X - 60) < 1e-6), 5.0)
    s -= Pos(35, 15, 0) * Cylinder(3.3, 30)
    s -= Pos(0, 15, 25) * Rot(0, 90, 0) * Cylinder(3.3, 30)
    return Pos(-30, -15, 0) * s, {"t": 6.0}      # centred: the sheet layout expects the part about the origin


PARTS = {"block": _block, "flange": _flange, "shaft": _shaft, "lbracket": _lbracket}


def _made(shape, vals, projection="first", drop=()):
    from form import drawing
    raw = {"views": {v: views.project(shape, v, hidden=(v != "iso")) for v in ("front", "top", "right", "iso")},
           "sections": [], "measure": views.measure(shape)}
    out = drawing.make(raw, [{"key": k, "unit": "mm"} for k in vals], vals, {}, {"title": "Fixture"}, "A3", projection)
    sc = out["sheet"]
    if drop:
        sc = dict(sc, children=[c for c in sc["children"] if c.get("id") not in drop])
    return sc


def fixture(name: str, fmt: str, projection="first", drop=(), edit=None) -> str:
    shape, vals = PARTS[name]()
    sc = _made(shape, vals, projection, drop)
    tag = f"{name}-{projection}-{'-'.join(drop) or 'all'}{'-edit' if edit else ''}"
    TMP.mkdir(parents=True, exist_ok=True)     # another module may call this after this module's teardown removed it
    f = TMP / f"{tag}.{fmt}"
    if f.exists():
        return str(f)
    if fmt == "svg":
        text = render.svg(sc)
        if edit:
            text = edit(text)
        f.write_text(text, encoding="utf-8")
    elif fmt == "dxf":
        render.dxf(sc, str(f))
    else:
        render.qt(render.themed(sc, "paper"), pdf=str(f))
    return str(f)


def rebuild_and_verify(path):
    conv = tocad.convert(path)
    assert conv["status"] == "ready", conv
    shape = tocad.build_in_process(conv["source"], conv["values"])
    rv, rm = tocad.views_of(shape, list(conv["views_model"]))
    return conv, tocad.verify(conv, rv, rm), shape


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


class Fixtures(unittest.TestCase):
    """Every fixture part in every format: full line overlap and every dimension matched on the rebuilt B-rep."""

    def check(self, name, fmt, volume_of=None, projection="first"):
        conv, ver, shape = rebuild_and_verify(fixture(name, fmt, projection))
        ov, dm = ver["overlap"], ver["dimensions"]
        self.assertGreaterEqual(ov["input_lines_matched"], 0.99, (name, fmt, ov))
        self.assertGreaterEqual(ov["rebuilt_lines_matched"], 0.99, (name, fmt, ov))
        self.assertEqual(dm["fail"], 0, (name, fmt, dm["rows"]))
        self.assertEqual(dm["pass"], dm["read"], (name, fmt, dm["rows"]))
        # the drawing no longer writes an overall size beside an equal diameter ("55" beside "Ø55"): the shaft has 5
        self.assertGreaterEqual(dm["read"], 5)
        truth, _ = PARTS[name]()
        self.assertAlmostEqual(shape.volume, truth.volume, delta=0.002 * truth.volume)
        self.assertEqual(conv["facts"]["projection"], projection)
        self.assertEqual(conv["facts"]["projection_source"], "stated on the sheet")
        for p in conv["params"]:                  # provenance is evidence: specified only with a dimension's text
            self.assertIn(p["provenance"], ("specified", "assumed"))
            if p["provenance"] == "specified":
                self.assertIn("read from the drawing", p["doc"])
        self.assertGreater(conv["provenance_counts"]["specified"], 0)
        return conv, ver

    def test_block_with_counterbored_holes(self):
        for fmt in FORMATS:
            conv, _ = self.check("block", fmt)
            holes = conv["model"]["holes"]
            self.assertEqual(len(holes), 2)
            for d, want in zip(sorted(holes[0]["diameters"]), (6.6, 11.0)):  # a counterbore over its hole
                self.assertAlmostEqual(d, want, delta=0.01)

    def test_flange_is_revolved_with_a_bolt_circle(self):
        for fmt in FORMATS:
            conv, _ = self.check("flange", fmt)
            self.assertEqual(conv["model"]["route"], "revolve")
            self.assertEqual(conv["model"]["holes"][0]["n"], 4)

    def test_stepped_shaft_with_chamfers(self):
        for fmt in FORMATS:
            conv, _ = self.check("shaft", fmt)
            self.assertEqual(conv["model"]["route"], "revolve")
            self.assertEqual(conv["model"]["axis"], "x")
            self.assertEqual(len(conv["model"]["steps"]), 3)
            self.assertEqual(sum(c["kind"] == "chamfer" for c in conv["model"]["corners"]), 2)
            # the scale the sheet states (the scale search stops one ISO step below the views: 1:1 for the shaft)
            shape, vals = PARTS["shaft"]()
            self.assertEqual(conv["facts"]["scale"], "%d:%d" % tuple(_made(shape, vals)["scale"]))

    def test_l_bracket_with_fillets_and_holes_on_two_axes(self):
        for fmt in FORMATS:
            conv, _ = self.check("lbracket", fmt)
            m = conv["model"]
            self.assertEqual(sorted(h["axis"] for h in m["holes"]), ["x", "z"])
            for r, want in zip(sorted(c["size"] for c in m["corners"]), (4.0, 5.0, 5.0)):
                self.assertAlmostEqual(r, want, delta=0.01)

    def test_third_angle(self):
        self.check("block", "svg", projection="third")
        self.check("lbracket", "svg", projection="third")

    def test_the_source_is_a_feature_design_with_every_size_a_parameter(self):
        from form import lift
        conv = tocad.convert(fixture("lbracket", "svg"))
        self.assertIn("class Design(FeatureDesign)", conv["source"])
        plan = lift.plan(conv["source"])
        self.assertFalse(plan.get("sites"), plan)           # nothing left for lift to make a parameter

    def test_triage_routes_a_drawing(self):
        from form import triage
        for fmt in reversed(FORMATS):
            t = triage.triage(fixture("block", fmt))
            self.assertEqual(t["route"], "drawing", t)
            self.assertIn("drawing_to_cad", t["steps"][0])


class FailurePaths(unittest.TestCase):
    def test_raster_is_unreadable_not_guessed(self):
        png = TMP / "photo.png"
        from PIL import Image
        Image.new("RGB", (64, 64), "white").save(png)
        out = tocad.convert(str(png))
        self.assertEqual(out["status"], "unreadable")            # a picture is read as one only when it holds views
        self.assertIn("no drawing", out["reason"])
        self.assertTrue(out["hint"])

    def test_not_a_drawing(self):
        f = TMP / "notes.txt"
        f.write_text("hello", encoding="utf-8")
        self.assertEqual(tocad.convert(str(f))["status"], "unreadable")
        bad = TMP / "broken.svg"
        bad.write_text("<svg", encoding="utf-8")
        self.assertEqual(tocad.convert(str(bad))["status"], "unreadable")
        empty = TMP / "empty.svg"
        empty.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm" viewBox="0 0 10 10">'
                         '<text x="1" y="5">80</text></svg>', encoding="utf-8")
        self.assertEqual(tocad.convert(str(empty))["status"], "unreadable")
        self.assertEqual(tocad.convert(str(TMP / "missing.pdf"))["status"], "unreadable")

    def test_conflicting_dimension_asks(self):
        f = fixture("block", "svg", edit=lambda t: t.replace(">80</text>", ">85</text>"))
        out = tocad.convert(f)
        self.assertEqual(out["status"], "ask")
        self.assertTrue(any(q.get("dimension") == "85" for q in out["questions"]), out["questions"])
        self.assertNotIn("source", out)

    def test_scale_that_disagrees_asks(self):
        # whatever scale the sheet states (the L-bracket draws at 2:1 since off-origin parts keep their scale), a
        # different one written in its place
        f = fixture("lbracket", "svg", edit=lambda t: re.sub(r">\d+:\d+</text>", ">1:5</text>", t, count=1))
        out = tocad.convert(f)
        self.assertEqual(out["status"], "ask")
        self.assertTrue(any("scale" in q["question"] for q in out["questions"]), out["questions"])

    def test_missing_views_ask(self):
        out = tocad.convert(fixture("block", "svg", drop=("view_top", "view_right")))
        self.assertEqual(out["status"], "ask", out)
        out = tocad.convert(fixture("lbracket", "dxf", drop=("view_right",)))
        self.assertEqual(out["status"], "ask", out)
        self.assertIn("views", out["questions"][0]["question"])

    def test_no_dimensions_asks(self):
        f = fixture("block", "svg", edit=lambda t: "\n".join(x for x in t.splitlines() if not ("<text" in x and
                                                                                            any(c.isdigit() for c in x))))
        out = tocad.convert(f)
        self.assertEqual(out["status"], "ask")


class InStudio(unittest.TestCase):
    """drawing_to_cad end to end: the design is made, built by the kernel, drawn again and compared."""

    @classmethod
    def setUpClass(cls):
        cls.data = tempfile.mkdtemp(prefix="form-tocad-data-")
        cls.addClassCleanup(shutil.rmtree, cls.data, True)
        os.environ["FORM_DATA"] = cls.data
        from form import config
        from form.studio import Studio
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()
        shutil.rmtree(cls.data, ignore_errors=True)

    def test_run_makes_a_verified_design(self):
        res = tocad.run(self.st, fixture("block", "pdf" if QT else "svg"), "Counterbored block")
        self.assertEqual(res["status"], "ready")
        ver = res["verification"]
        self.assertGreaterEqual(ver["overlap"]["f1"], 0.99)
        self.assertEqual(ver["dimensions"]["pass"], ver["dimensions"]["read"])
        p = self.st.load(res["project"])
        r = self.st.rev(p)
        prov = r["provenance"]
        self.assertEqual(prov["x1"]["source"], "specified")
        self.assertTrue(any(v["source"] == "assumed" for v in prov.values()))

    def test_ask_makes_nothing(self):
        before = len(self.st.list()) if hasattr(self.st, "list") else None
        f = fixture("block", "svg", drop=("view_top", "view_right"))
        res = tocad.run(self.st, f, "Nothing")
        self.assertEqual(res["status"], "ask")
        self.assertNotIn("project", res)
        if before is not None:
            self.assertEqual(len(self.st.list()), before)


if __name__ == "__main__":
    unittest.main()
