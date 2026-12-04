"""The design tools' entry checks (form/argcheck/design.py): every call their descriptions and guides document passes,
and a key, kind or choice they do not read is refused by name before anything is opened."""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("FORM_STATS_ENDPOINT", "off")
os.environ.setdefault("FORM_NO_STATS_THREAD", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import argcheck  # noqa: E402
from form.studio import StudioError  # noqa: E402

SKETCH = {"plane": {"datum": "XY", "offset": 0}, "points": [[0, 0], [60, 0], [60, 40], [0, 40]], "fixed": [0],
          "entities": [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]}, {"k": "line", "p": [2, 3]},
                       {"k": "line", "p": [3, 0], "construction": False}, {"k": "circle", "p": [0], "r": 3}],
          "constraints": [{"k": "horizontal", "e": [0]}, {"k": "length", "e": [0], "value": 60, "name": "w",
                                                          "label": "Width", "lo": 20, "hi": 200}]}


class Accepts(unittest.TestCase):
    """Legitimate calls, as the descriptions and design_guide write them."""

    def ok(self, tool, **args):
        argcheck.run(tool, args)

    def test_design_brief(self):
        self.ok("design_brief", dimensions={"width": {"value": 40, "unit": "mm", "source": "measured"}, "h": 20,
                                            "wall": {"value": 2.4, "note": "from the datasheet"}},
                assertions=[{"kind": "bolt_circle", "count": 4, "hole_d": 5.2, "circle_d": 60},
                            {"kind": "bbox", "size": [80, 60, 20], "tol": 0.2, "feature": "body"},
                            {"kind": "cylinder", "d": 30, "of": "bore", "axis": "z", "tol": 0.05},
                            {"kind": "volume", "mm3": 5000, "op": "max"}, {"kind": "part_count", "count": 2},
                            {"kind": "face_count", "count": 6, "of": "plane", "op": "min"},
                            {"kind": "hole_count", "count": 4, "d": 3.4}, {"kind": "pattern", "count": 3,
                                                                           "pitch": 10, "hole_d": 3},
                            {"kind": "min_wall", "t": 2}, {"kind": "thread", "major": 6, "pitch": 1}])

    def test_plan_design(self):
        self.ok("plan_design", features=[{"id": "body", "label": "Body", "how": "craft.loft_sections"},
                                         {"id": "lid", "label": "Lid", "how": "a box", "part": "lid", "dims": {"t": 2},
                                          "route": "kernel"}],
                parts=[{"id": "shell", "label": "Shell", "material": "PETG"}, {"id": "lid", "label": "Lid",
                                                                               "clearance": 0.2}],
                clearances={"faceplate/shell": 0.3, "planet / ring": 0.2},
                magnets=[{"stock": "8x3", "count": 4, "retention": "press"}],
                key_dimensions={"wall": 2, "w": {"value": 40, "unit": "mm", "why": "fits the board"}})

    def test_critique(self):
        full = {"silhouette": 4, "proportion": 4, "continuity": 4, "radius_hierarchy": 3, "break_up": 4,
                "detail_rhythm": 4, "material": 4, "would_sell": 4}
        self.ok("critique", aesthetic=full)
        self.ok("critique", aesthetic={"silhouette": 3})
        self.ok("critique", aesthetic={"passes": [full, full]})

    def test_design_table(self):
        self.ok("design_table", rows=[{"name": "Wide", "values": {"w": 80}}, {"values": {}}],
                scales={"S": 0.8, "M": 1.0, "L": 1.25})

    def test_build_candidates(self):
        self.ok("build_candidates", candidates=[{"label": "loft", "source": "x"}, {"label": "thin", "values": {"w": 1}},
                                                {"label": "f", "feature": "holes", "code": "def holes(...)",
                                                 "feature_label": "Holes", "role": "interface", "after": "body"}],
                targets={"size_mm": [80, 60, 20], "tolerance_mm": 1, "solids": 1, "derived": {"depth": 30}})

    def test_edit_design_every_documented_op(self):
        self.ok("edit_design", ops=[
            {"op": "replace", "feature": "holes", "code": "def holes(self, v, body): ..."},
            {"op": "replace", "def": "poly", "code": "def poly(pts, L): ..."},
            {"op": "replace", "find": "text", "with": "new text"},
            {"op": "replace", "find": "a", "with": "b", "all": True},
            {"op": "insert", "feature": "ribs", "code": "...", "after": "body", "label": "Ribs", "role": "structure"},
            {"op": "insert", "def": "ring", "code": "def ring(r): ..."},
            {"op": "insert", "param": {"key": "rib_t", "label": "Rib thickness", "default": 2, "min": 1, "max": 4}},
            {"op": "delete", "feature": "ribs"}, {"op": "delete", "def": "ring"}, {"op": "delete", "param": "rib_t"},
            {"op": "set_param", "param": "wall", "value": 2.4},
            {"op": "set_param", "param": "wall", "default": 2.4, "min": 1.2, "max": 5, "step": 0.1, "label": "Wall",
             "doc": "ISO", "unit": "mm"},
            {"op": "suppress", "feature": "ribs"}, {"op": "restore", "feature": "ribs"},
            {"op": "move", "feature": "ribs", "after": "body"}, {"op": "move", "feature": "ribs", "before": "body"},
            {"op": "rename", "feature": "ribs", "label": "Stiffeners", "id": "stiffeners"},
            {"op": "split", "feature": "lid_and_pins"}, {"op": "lift"}, {"op": "lift", "feature": "ribs"},
            {"op": "unlift", "params": ["ribs_x"]}])
        self.ok("edit_design", ops=[{"op": "eject"}], values={"w": 3})

    def test_sketches(self):
        self.ok("add_feature", kind="extrude", sketch=SKETCH, picks=[{"at": [0, 0, 10]}])
        aliases = {"plane": "XZ", "points": [{"x": 0, "y": 0}, [10, 0]],
                   "entities": [{"type": "line", "from": 0, "to": 1}, {"kind": "circle", "center": [5, 5],
                                                                       "radius": 2}],
                   "constraints": [{"type": "horizontal", "entities": [0]}]}
        self.ok("add_feature", kind="extrude", sketch=aliases)
        self.ok("add_feature", kind="extrude", sketch={**SKETCH, "plane": {"picks": [{"at": [0, 0, 5]}]}})
        self.ok("add_feature", kind="extrude", sketch={**SKETCH, "plane": {"at": [0, 0, 5]}})
        self.ok("add_feature", kind="extrude", sketch={**SKETCH, "plane": {"ref": "datum_plane_1"}})
        self.ok("constrain_sketch", sketch=SKETCH)
        self.ok("repair_sketch", sketch=SKETCH)
        self.ok("edit_sketch", sketch=SKETCH, ops=[
            {"op": "add_point", "at": [1, 2]}, {"op": "add_line", "from": 0, "to": [3, 4]},
            {"op": "add_polyline", "points": [[0, 0], [1, 0], [1, 1]], "close": True},
            {"op": "add_rect", "at": [0, 0], "size": [10, 5]}, {"op": "add_circle", "center": [0, 0], "r": 5},
            {"op": "add_arc", "center": 0, "start": 1, "end": 2},
            {"op": "constrain", "kind": "symmetric", "entities": [0], "points": [1, 2]},
            {"op": "dimension", "kind": "length", "entities": [0], "value": 20, "name": "w", "label": "Width"},
            {"op": "set", "name": "w", "value": 70}, {"op": "move", "point": 1, "to": [2, 3]},
            {"op": "delete", "constraint": 0}, {"op": "delete", "entity": 1}, {"op": "construction", "entity": 2},
            {"op": "plane", "plane": {"datum": "YZ", "offset": 5}}])

    def test_placement_redefinition_alternatives(self):
        self.ok("place_part", rotate={"axis": [0, 0, 1], "deg": 90, "about": [0, 0, 0]})
        for ch in ({"end": "through"}, {"end": "offset", "to_at": [0, 0, 1], "offset": 2, "reverse": True},
                   {"edges_at": [[0, 0, 0]]}, {"standard": "tapped", "size": "M4", "style": "counterbore"},
                   {"section_faces": {"1": [0, 0, 0]}}, {"op": "subtract"}, {"plane_ref": "datum_plane_1"},
                   {"keep": "above", "plane": "XY"}, {"angle2": 30, "mid": True}, {"direction": "normal", "flip": True}):
            self.ok("redefine_feature", change=ch, values={"w": 2})
        self.ok("explore_alternatives", axes=[{"key": "depth", "values": [78, 85, 92]}],
                weights={"material": 1, "stability": 0.5, "fit": 0, "footprint": 2})
        self.ok("animate", kind="morph", to_values={"w": 70})


class Refuses(unittest.TestCase):
    """A key, kind or choice the reader does not know: refused, named, with what is accepted."""

    def no(self, tool, name, **args):
        with self.assertRaises(Exception) as cm:
            argcheck.run(tool, args)
        text = str(cm.exception) + " " + str(getattr(cm.exception, "hint", ""))
        self.assertIn(name, text, text)
        return text

    def test_brief_and_plan(self):
        self.no("design_brief", "colour", dimensions={"w": {"value": 4, "colour": "red"}})
        self.no("design_brief", "bolt_cirle", assertions=[{"kind": "bolt_cirle", "count": 4}])
        t = self.no("design_brief", "axis", assertions=[{"kind": "bolt_circle", "count": 4, "hole_d": 5,
                                                         "circle_d": 60, "axis": "z"}])
        self.assertIn("circle_d", t)                 # what is accepted is said
        self.no("design_brief", "tol", assertions=[{"kind": "part_count", "count": 2, "tol": 0.1}])
        self.no("plan_design", "risk", features=[{"id": "a", "label": "A", "how": "x", "risk": "y"}])
        self.no("plan_design", "shell", clearances={"shell": 0.3})
        self.no("plan_design", "magnetic", magnets=[{"stock": "8x3", "count": 4, "retention": "magnetic"}])
        self.no("plan_design", "cost", parts=[{"id": "a", "cost": 3}])

    def test_critique_table_candidates_alternatives(self):
        self.no("critique", "beauty", aesthetic={"beauty": 5})
        self.no("critique", "beauty", aesthetic={"passes": [{"silhouette": 4}, {"beauty": 5}]})
        self.no("design_table", "scale", rows=[{"name": "S", "scale": 0.8}])
        self.no("design_table", "big", scales={"S": "big"})
        self.no("build_candidates", "src", candidates=[{"label": "a", "src": "x"}])
        self.no("build_candidates", "size", targets={"size": [1, 2, 3]})
        self.no("explore_alternatives", "range", axes=[{"key": "w", "range": [1, 2]}])
        self.no("explore_alternatives", "cost", weights={"cost": 1})

    def test_edit_ops(self):
        self.no("edit_design", "code", ops=[{"op": "replace", "find": "a", "with": "b", "code": "c"}])
        self.no("edit_design", "role", ops=[{"op": "insert", "def": "ring", "code": "...", "role": "finish"}])
        self.no("edit_design", "value", ops=[{"op": "suppress", "feature": "ribs", "value": 1}])
        self.no("edit_design", "replac", ops=[{"op": "replac", "feature": "a"}])
        self.no("edit_design", "maximum", ops=[{"op": "insert", "param": {"key": "t", "default": 1, "min": 0,
                                                                          "maximum": 2}}])

    def test_sketches(self):
        self.no("add_feature", "radius", sketch={**SKETCH, "entities": [{"k": "circle", "p": [0], "r": 3,
                                                                          "radius": 3}]})
        self.no("add_feature", "weight", sketch={**SKETCH, "constraints": [{"k": "length", "e": [0], "value": 6,
                                                                            "weight": 1}]})
        self.no("add_feature", "normal", sketch={**SKETCH, "plane": {"datum": "XY", "normal": [0, 0, 1]}})
        self.no("edit_sketch", "colour", sketch={**SKETCH, "entities": [{"type": "line", "from": 0, "to": 1,
                                                                          "colour": 1}]})
        self.no("add_feature", "normal", picks=[{"at": [0, 0, 1], "normal": [0, 0, 1]}])
        self.no("edit_sketch", "radius", ops=[{"op": "add_circle", "center": [0, 0], "radius": 5}])
        self.no("edit_sketch", "add_square", ops=[{"op": "add_square", "at": [0, 0]}])
        self.no("constrain_sketch", "layer", sketch={**SKETCH, "layer": 1})

    def test_place_redefine_animate(self):
        self.no("place_part", "angle", rotate={"axis": [0, 0, 1], "angle": 90})
        self.no("place_part", "deg", rotate={"axis": [0, 0, 1]})
        self.no("redefine_feature", "ends", change={"ends": "through"})
        self.no("animate", "w", to_values={"w": 70})          # read only by a morph


class Readers(unittest.TestCase):
    """The readers refuse what the entry cannot know."""

    def test_design_table_refuses_an_unknown_parameter(self):
        from form.intent import family
        src = ('from build123d import Box\nfrom form.featureprog import FeatureDesign, feature\n'
               'from form.recipes.base import Param\n\n\nclass Design(FeatureDesign):\n    title = "P"\n'
               '    params = [Param("width", "Width", 60, 20, 200, 1, "mm", "form", "plate")]\n\n'
               '    @feature("Plate")\n    def plate(self, v, body):\n        return Box(v["width"], 40, 6)\n')
        with self.assertRaises(StudioError) as cm:
            family.table(src, {"width": 60}, rows=[{"name": "x", "values": {"wdth": 70}}])
        self.assertIn("wdth", str(cm.exception))
        self.assertIn("did you mean 'width'", str(cm.exception))

    def test_change_keys_by_kind(self):
        from form.feature_redefine import change_keys
        self.assertIn("thin_mode", change_keys("extrude"))
        self.assertNotIn("thin_mode", change_keys("revolve"))
        self.assertIn("edges_at", change_keys("fillet"))
        self.assertIn("op", change_keys("boolean"))
        self.assertIn("standard", change_keys("hole"))
        self.assertEqual(set(change_keys()) >= set(change_keys("extrude")) | set(change_keys("split")), True)

    def test_op_keys(self):
        from form.edits import op_keys
        self.assertEqual(op_keys({"op": "replace", "find": "a"}), ("op", "find", "with", "all"))
        self.assertIn("code", op_keys({"op": "replace"}))          # no target yet: every key a replace reads
        self.assertEqual(op_keys({"op": "eject"}), ("op",))


if __name__ == "__main__":
    unittest.main()
