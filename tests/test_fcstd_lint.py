"""The FreeCAD PartDesign lint (form/fcstd_lint.py) and its dimension self-check.

Without FreeCAD: findings and dimension matching from hand-written facts, and the input checks.
With FreeCAD's command line (skipped when it is absent): files this test builds itself in freecadcmd: a clean single
Body with two holes, two Bodies, a baked Part::Feature, a Body on a BaseFeature, and a Pocket that cuts air; each must
come back with exactly the findings it deserves, and a table of dimensions must be found where the model holds them.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FORM_SKIP_UI", "1")

from form import cad_bridges, fcstd_lint  # noqa: E402

BUILD = r'''
import FreeCAD as App, Part, Sketcher
OUT = __OUT__

def body(doc, name="Body"):
    return doc.addObject("PartDesign::Body", name)

def xy(b):
    return [f for f in b.Origin.OriginFeatures if f.Name.startswith("XY")][0]

def rect(b, w, d, name="Sketch"):
    sk = b.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = (xy(b), [""]); sk.MapMode = "FlatFace"
    p = [App.Vector(0, 0, 0), App.Vector(w, 0, 0), App.Vector(w, d, 0), App.Vector(0, d, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]))
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
    sk.addConstraint(Sketcher.Constraint("Horizontal", 0)); sk.addConstraint(Sketcher.Constraint("Vertical", 1))
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, w))
    sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, d))
    return sk

def pad(b, sk, h, name="Pad"):
    f = b.newObject("PartDesign::Pad", name); f.Profile = sk; f.Length = h
    return f

def circles(b, z, centres, dia, name):
    sk = b.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = (xy(b), [""]); sk.MapMode = "FlatFace"
    sk.AttachmentOffset = App.Placement(App.Vector(0, 0, z), App.Rotation())
    for i, (x, y) in enumerate(centres):
        sk.addGeometry(Part.Circle(App.Vector(x, y, 0), App.Vector(0, 0, 1), dia / 2))
        sk.addConstraint(Sketcher.Constraint("Diameter", i, dia))
    return sk

# a clean part: 40 x 20 x 10 plate, two Ø6 through holes 24 apart, 8 from the ends
doc = App.newDocument("good"); b = body(doc)
pad(b, rect(b, 40, 20), 10)
pk = b.newObject("PartDesign::Pocket", "Pocket"); pk.Profile = circles(b, 10, [(8, 10), (32, 10)], 6, "Holes")
pk.Type = "ThroughAll"
doc.recompute(); doc.saveAs(OUT + "good.FCStd")

# two Bodies that each carry a solid
doc = App.newDocument("multi"); b = body(doc)
pad(b, rect(b, 40, 20), 10)
b2 = body(doc, "Body001"); pad(b2, rect(b2, 10, 10, "Sketch001"), 30, "Pad001")
doc.recompute(); doc.saveAs(OUT + "multi.FCStd")

# a baked Part::Feature beside a clean Body
doc = App.newDocument("baked"); b = body(doc)
pad(b, rect(b, 40, 20), 10)
pf = doc.addObject("Part::Feature", "Baked"); pf.Shape = Part.makeCylinder(5, 20)
doc.recompute(); doc.saveAs(OUT + "baked.FCStd")

# a Body that starts from a base shape
doc = App.newDocument("based")
pf = doc.addObject("Part::Feature", "Imported"); pf.Shape = Part.makeBox(30, 30, 5)
b = body(doc); b.BaseFeature = pf
doc.recompute()
pad(b, circles(b, 5, [(15, 15)], 10, "Boss"), 8, "BossPad")
doc.recompute(); doc.saveAs(OUT + "based.FCStd")

# a Pocket whose circle sits beside the plate: it cuts air
doc = App.newDocument("noop"); b = body(doc)
pad(b, rect(b, 40, 20), 10)
pk = b.newObject("PartDesign::Pocket", "Pocket"); pk.Profile = circles(b, 10, [(100, 10)], 6, "Missed"); pk.Length = 5
doc.recompute(); doc.saveAs(OUT + "noop.FCStd")
'''

FC = cad_bridges.find_freecad()


class Offline(unittest.TestCase):
    """Facts written by hand: the analysis and the matching are plain Python."""

    @staticmethod
    def facts(**over):
        shape = {"null": False, "solids": 1, "faces": 6, "edges": 12, "vertexes": 8, "volume": 8000.0,
                 "area": 2800.0, "valid": True, "bbox": [[0, 0, 0], [40, 20, 10]]}
        objs = [
            {"name": "Body", "label": "Body", "type": "PartDesign::Body", "state": [], "parents": [],
             "shape": shape, "group": ["Sketch", "Pad"], "tip": "Pad", "tip_same": True,
             "obb": {"extents": [40, 20, 10]},
             "geometry": {"planes": [{"n": [0, 0, 1], "p": [0, 0, 0]}, {"n": [0, 0, -1], "p": [0, 0, 10]},
                                     {"n": [1, 0, 0], "p": [40, 0, 0]}, {"n": [-1, 0, 0], "p": [0, 0, 0]}],
                          "cylinders": [{"r": 3, "axis": [0, 0, 1], "c": [8, 10, 0]},
                                        {"r": 3, "axis": [0, 0, -1], "c": [8, 10, 5]},   # same hole, other half
                                        {"r": 3, "axis": [0, 0, 1], "c": [32, 10, 0]}]}},
            {"name": "Sketch", "label": "Sketch", "type": "Sketcher::SketchObject", "state": [], "parents": ["Body"],
             "sketch": {"circles": [], "arcs": [], "segments": [{"i": 0, "len": 40.0}],
                        "constraints": [{"i": 4, "type": "DistanceX", "name": "w", "value": 40.0}]}},
            {"name": "Pad", "label": "Pad", "type": "PartDesign::Pad", "state": [], "parents": ["Body"], "base": None,
             "shape": shape, "props": {"Length": 10.0, "Length2": 100.0, "Type": "Length", "Reversed": "False"}},
            {"name": "Params", "label": "Params", "type": "Spreadsheet::Sheet", "state": [], "parents": [],
             "cells": [{"cell": "B2", "alias": "lip", "value": 1.5}]},
        ]
        f = {"ok": True, "objects": objs}
        f.update(over)
        return f

    def test_clean_facts(self):
        r = fcstd_lint.analyse(self.facts())
        self.assertTrue(r["ok"], r["findings"])
        self.assertEqual([f["code"] for f in r["findings"]], ["clean"])
        self.assertEqual(r["features"][0]["delta"], 8000.0)

    def test_dimension_sources(self):
        rows = {r["name"]: r for r in fcstd_lint.check_dimensions(self.facts(), {
            "width": 40, "height": 10, "pitch": 24, "edge": 8, "holes": 2, "lip": 1.5, "two_side": 100, "x": 17.3})}
        self.assertIs(rows["width"]["carried"], True)
        self.assertEqual(rows["width"]["where"][0]["source"], "sketch")
        self.assertIs(rows["height"]["carried"], True)
        self.assertEqual(rows["pitch"]["carried"], "solid only")                # axis to axis, both halves merged
        self.assertEqual(rows["edge"]["carried"], "solid only")                 # hole axis to the end face
        self.assertEqual(rows["holes"]["carried"], "solid only")                # 2 distinct axes, not 3 faces
        self.assertEqual(rows["lip"]["carried"], "spreadsheet only")
        self.assertIs(rows["two_side"]["carried"], False)                       # Length2 unused by Type Length
        self.assertIs(rows["x"]["carried"], False)
        self.assertEqual(len({n["value"] for n in rows["x"]["nearest"]}), len(rows["x"]["nearest"]))

    def test_bolt_circle_angles_and_sketch_layout(self):
        f = self.facts()
        body = f["objects"][0]
        body["geometry"] = {
            "planes": [{"n": [0, 0, 1], "p": [0, 0, 0]}, {"n": [0.5, 0, 0.8660254037844386], "p": [0, 0, 5]}],
            "cylinders": [{"r": 2.5, "axis": [0, 0, 1], "c": [30, 0, 0]}, {"r": 2.5, "axis": [0, 0, 1], "c": [-15, 25.98076211353316, 0]},
                          {"r": 2.5, "axis": [0, 0, 1], "c": [-15, -25.98076211353316, 0]}],
            "cones": [{"half_angle": 45.0, "axis": [0, 0, 1]}]}
        f["objects"][1]["sketch"]["segments"] = [{"i": 0, "len": 10, "a": [0, 0, 0], "b": [10, 0, 0]},
                                                 {"i": 1, "len": 10, "a": [10, 0, 0], "b": [15, 8.660254037844386, 0]}]
        f["objects"][1]["sketch"]["circles"] = [{"i": 2, "r": 1, "c": [20, 0, 0]}, {"i": 3, "r": 1, "c": [20, 12, 0]}]
        rows = {r["name"]: r for r in fcstd_lint.check_dimensions(f, [
            {"name": "bolt circle", "value": 60}, {"name": "holes", "value": 3, "kind": "count"},
            {"name": "tilt", "value": 30, "kind": "angle"}, {"name": "countersink", "value": 90, "kind": "angle"},
            {"name": "corner", "value": 120, "kind": "angle"}, {"name": "pitch", "value": 12},
            {"name": "hole radius from origin", "value": 20}])}
        self.assertEqual(rows["bolt circle"]["carried"], "solid only", rows["bolt circle"])
        self.assertIn("on a circle", rows["bolt circle"]["where"][0]["at"])
        self.assertEqual(rows["holes"]["carried"], "solid only")
        self.assertIs(rows["tilt"]["carried"], True)                           # the line at 60° is 30° to Y
        self.assertIn("sketch Y axis", rows["tilt"]["where"][0]["at"])
        self.assertIn("angle between planar faces (30°)", [w["at"] for w in rows["tilt"]["where"]])
        self.assertEqual(rows["countersink"]["carried"], "solid only")         # cone included angle
        self.assertIs(rows["corner"]["carried"], True)
        self.assertIs(rows["pitch"]["carried"], True)
        self.assertIs(rows["hole radius from origin"]["carried"], True)

    def test_bad_dimensions_are_refused(self):
        for bad in ([{"name": "w"}], [{"name": "w", "value": "wide"}], [{"value": 1, "kind": "mass"}]):
            with self.assertRaises(fcstd_lint.LintError):
                fcstd_lint.check_dimensions(self.facts(), bad)

    def test_missing_file_and_wrong_suffix(self):
        with self.assertRaises(fcstd_lint.LintError):
            fcstd_lint.collect("/nonexistent/part.FCStd")
        with tempfile.NamedTemporaryFile(suffix=".step") as t:
            with self.assertRaises(fcstd_lint.LintError) as e:
                fcstd_lint.collect(t.name)
            self.assertIn("not a FreeCAD document", str(e.exception))

    def test_cli_reports_errors_as_json(self):
        from io import StringIO
        from contextlib import redirect_stdout
        buf = StringIO()
        with redirect_stdout(buf):
            rc = fcstd_lint.main(["/nonexistent/part.FCStd", "--dims", "[{\"name\": \"w\", \"value\": 4}]"])
        self.assertEqual(rc, 2)
        self.assertIn("No file", json.loads(buf.getvalue())["error"]["message"])


@unittest.skipUnless(FC, "FreeCAD's command line (freecadcmd) is not installed")
class WithFreeCAD(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="form-fcstd-lint-test-")
        sc = Path(cls.dir) / "build.py"
        sc.write_text(BUILD.replace("__OUT__", repr(cls.dir + os.sep)), encoding="utf-8")
        home = Path(cls.dir) / "home"
        home.mkdir()
        r = subprocess.run([FC, str(sc)], capture_output=True, text=True, timeout=300, cwd=cls.dir,
                           stdin=subprocess.DEVNULL, env=dict(os.environ, FREECAD_USER_HOME=str(home)))
        assert (Path(cls.dir) / "noop.FCStd").is_file(), (r.stdout or "")[-2000:] + (r.stderr or "")[-2000:]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def lint(self, name, dims=None):
        return fcstd_lint.inspect(Path(self.dir) / name, dims)

    @staticmethod
    def codes(r, level=None):
        return {f["code"] for f in r["findings"] if level is None or f["level"] == level}

    def test_good_single_body_and_dimension_table(self):
        r = self.lint("good.FCStd", [
            {"name": "length", "value": 40}, {"name": "width", "value": 20}, {"name": "thickness", "value": 10},
            {"name": "hole", "value": 6}, {"name": "hole count", "value": 2, "kind": "count"},
            {"name": "hole pitch", "value": 24}, {"name": "hole to end", "value": 8},
            {"name": "not in the model", "value": 17.3}])
        self.assertTrue(r["ok"], r["findings"])
        self.assertEqual(self.codes(r), {"clean", "dimension_missing"})
        b = r["body"]
        self.assertEqual((b["solids"], b["valid"], b["tip"]), (1, True, "Pocket"))
        self.assertEqual(b["faces"], 8)                                # 6 planes + 2 hole walls
        self.assertAlmostEqual(b["volume"], 8000 - 2 * 3.14159265 * 9 * 10, 2)
        self.assertEqual(b["obb_extents"], [40.0, 20.0, 10.0])
        pocket = [f for f in r["features"] if f["feature"] == "Pocket"][0]
        self.assertLess(pocket["delta"], -500)
        d = {x["name"]: x for x in r["dimensions"]}
        for n in ("length", "width", "thickness", "hole", "hole count"):
            self.assertIs(d[n]["carried"], True, d[n])
        self.assertIn("Holes", d["hole"]["where"][0]["at"])
        self.assertIs(d["hole pitch"]["carried"], True)                  # the sketch places the two centres
        self.assertIn("centre to centre", d["hole pitch"]["where"][0]["at"])
        self.assertEqual(d["hole to end"]["carried"], "solid only")      # true in the solid, no dimension holds it
        self.assertIs(d["not in the model"]["carried"], False)
        self.assertTrue(d["not in the model"]["nearest"])
        self.assertEqual(r["dimensions_summary"]["not_carried"], ["not in the model"])

    def test_two_bodies(self):
        r = self.lint("multi.FCStd")
        self.assertFalse(r["ok"])
        self.assertIn("several_bodies", self.codes(r, "error"))
        self.assertEqual(len(r["bodies"]), 2)
        self.assertEqual(r["body"]["name"], "Body")                  # the larger one is the part

    def test_baked_part_feature(self):
        r = self.lint("baked.FCStd")
        self.assertFalse(r["ok"])
        f = [f for f in r["findings"] if f["code"] == "not_native"]
        self.assertEqual([x["object"] for x in f], ["Baked"])
        self.assertIn("outside any Body", f[0]["message"])
        self.assertIn("Pad", f[0]["fix"])

    def test_body_on_a_base_feature(self):
        r = self.lint("based.FCStd")
        self.assertFalse(r["ok"])
        types = {f.get("type") for f in r["findings"] if f["code"] == "not_native"}
        self.assertIn("PartDesign::FeatureBase", types)

    def test_pocket_that_cuts_air(self):
        r = self.lint("noop.FCStd", {"hole": 6})
        self.assertTrue(r["ok"])                                       # a valid file, with a warning
        f = [f for f in r["findings"] if f["code"] == "changed_nothing"]
        self.assertEqual([x["object"] for x in f], ["Pocket"])
        self.assertIn("Reversed", f[0]["fix"])
        self.assertTrue([x for x in r["features"] if x["feature"] == "Pocket"][0]["changed_nothing"])

    def test_cli(self):
        from io import StringIO
        from contextlib import redirect_stdout
        buf = StringIO()
        with redirect_stdout(buf):
            rc = fcstd_lint.main([str(Path(self.dir) / "good.FCStd"), "--dims", '{"length": 40}'])
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertIs(out["dimensions"][0]["carried"], True)


if __name__ == "__main__":
    unittest.main()
