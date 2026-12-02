"""The stage's tools that write the design (form/stagetools.py): the gizmo's placement of an assembly part or the
body, written into the source as one revision, and a dimension typed on the model solved to its parameter.

The source edits are checked as text and as placements (the matrices form/recipes/assembly.py builds); the rest runs
the real kernel in a temporary data folder."""
import shutil
import atexit
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
TMP = tempfile.mkdtemp(prefix="form-stage-tools-")
atexit.register(shutil.rmtree, TMP, True)

import numpy as np  # noqa: E402

from form import config, stagetools  # noqa: E402
from form.recipes.assembly import Part, placement_matrix  # noqa: E402

ARM = '''
"""Arm with a tilting cup: a test of placement written by the gizmo."""
from build123d import Align, Box, Cylinder, Pos
from form.recipes.base import Assembly, Feature, Mate, Param, Part, Recipe, Stage, hinge

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(Recipe):
    title, summary = "Placed arm", "A base, an arm hinged on it, a cup on the arm and a pin in the cup."
    solids = 4
    params = [Param("arm_l", "Arm length", 60, 40, 80, 1, "mm", "form", "arm")]
    features = [Feature("base", "Base", "structure"), Feature("arm", "Arm", "structure"),
                Feature("cup", "Cup", "structure"), Feature("pin", "Pin", "interface")]

    def build(self, v):
        s = Box(40, 40, 6, align=A)
        st = [Stage("base", s)]
        s = s + Pos(40, 0, 0) * Box(10, v["arm_l"], 6, align=A)
        st.append(Stage("arm", s))
        s = s + Pos(70, 0, 0) * Box(16, 16, 10, align=A)
        st.append(Stage("cup", s))
        s = s + Pos(95, 0, 0) * Cylinder(2, 20, align=A)
        st.append(Stage("pin", s))
        return st

    def assembly(self, v):
        return Assembly(
            parts=[Part("base", "Base", 0),
                   Part("arm", "Arm", 1, move=(-40, 30, 6), explode=(0, 0, 20)),
                   Part("cup", "Cup", 2, move=(-70, 68, 6), explode=(0, 15, 0)),
                   Part("pin", "Pin", 3, move=(-95, 68, 16), attach="cup", explode=(0, 0, 25))],
            joints=[hinge("arm", (1, 0, 0), (0, 0, 9), (0, 60), parent="base", id="arm_tilt", label="Arm tilt")],
            mates=[Mate("pin", "cup", "contact")])
'''

BLOCK = '''
"""A block whose width is a parameter."""
from build123d import Align, Box
from form.recipes.base import Feature, Param, Recipe, Stage


class Design(Recipe):
    title, summary = "Typed block", "A block: width, depth and height."
    params = [Param("w", "Width", 40, 10, 120, 0.5, "mm", "form", "block"),
              Param("d", "Depth", 30, 10, 120, 0.5, "mm", "form", "block"),
              Param("h", "Height", 12, 4, 60, 0.5, "mm", "form", "block")]
    features = [Feature("block", "Block", "structure")]

    def build(self, v):
        return [Stage("block", Box(v["w"], v["d"], v["h"], align=(Align.CENTER, Align.CENTER, Align.MIN)))]
'''


def part_of(source, pid):
    import ast
    call = stagetools._part_calls(source)[pid]
    mv = stagetools._value(stagetools._arg(call, "move", 3))
    rt = stagetools._value(stagetools._arg(call, "rotate", 4))
    return Part(pid, pid, 0, move=mv, rotate=rt), ast


def apply(source, ops):
    for op in ops:
        assert source.count(op["find"]) == 1
        source = source.replace(op["find"], op["with"])
    return source


class PlacementSource(unittest.TestCase):
    """The ops the gizmo sends, as text: what each part's placement becomes."""

    def test_move_adds_to_the_declared_move(self):
        ops, now = stagetools.place_ops(ARM, "arm", stagetools.delta_matrix([5, -2.5, 0]))
        new = apply(ARM, ops)
        self.assertIn('Part("arm", "Arm", 1, move=(-35, 27.5, 6), explode=(0, 0, 20))', new)
        self.assertEqual(now["arm"]["move"], (-35.0, 27.5, 6.0))
        compile(new, "design.py", "exec")

    def test_attached_parts_ride_along(self):
        ops, now = stagetools.place_ops(ARM, "cup", stagetools.delta_matrix([0, 0, 4]), ["pin"])
        new = apply(ARM, ops)
        self.assertIn("move=(-70, 68, 10)", new)
        self.assertIn("move=(-95, 68, 20), attach=\"cup\"", new)
        self.assertEqual(sorted(now), ["cup", "pin"])

    def test_turn_about_a_point_is_the_same_matrix(self):
        about = [-30.0, 40.0, 9.0]
        D = stagetools.delta_matrix(rotate={"axis": [0, 0, 1], "deg": 90, "about": about})
        ops, now = stagetools.place_ops(ARM, "arm", D)
        new = apply(ARM, ops)
        p0, _ = part_of(ARM, "arm")
        p1, _ = part_of(new, "arm")
        self.assertTrue(np.allclose(placement_matrix(p1), D @ placement_matrix(p0), atol=1e-3))
        self.assertIn("rotate=(0, 0, 90)", new)
        # the point it turned about stays where it was
        q = np.array(about + [1.0])
        self.assertTrue(np.allclose(D @ q, q))

    def test_two_turns_compose(self):
        D1 = stagetools.delta_matrix(rotate={"axis": [1, 0, 0], "deg": 30, "about": [0, 0, 0]})
        D2 = stagetools.delta_matrix(rotate={"axis": [0, 1, 0], "deg": -45, "about": [10, 0, 0]})
        s1 = apply(ARM, stagetools.place_ops(ARM, "arm", D1)[0])
        s2 = apply(s1, stagetools.place_ops(s1, "arm", D2)[0])
        p0, p2 = part_of(ARM, "arm")[0], part_of(s2, "arm")[0]
        self.assertTrue(np.allclose(placement_matrix(p2), D2 @ D1 @ placement_matrix(p0), atol=1e-3))

    def test_unknown_part_and_expression_turn_are_refused(self):
        from form.studio import StudioError
        with self.assertRaises(StudioError):
            stagetools.place_ops(ARM, "lid", stagetools.delta_matrix([1, 0, 0]))
        expr = ARM.replace("move=(-40, 30, 6)", 'move=(-40, 30, v["arm_l"] / 10)')
        ops, _ = stagetools.place_ops(expr, "arm", stagetools.delta_matrix([1, 0, 0]))
        self.assertIn('zip((-40, 30, v["arm_l"] / 10), (1, 0, 0))', apply(expr, ops))
        with self.assertRaises(StudioError) as e:
            stagetools.place_ops(expr, "arm", stagetools.delta_matrix(rotate={"axis": [0, 0, 1], "deg": 10}))
        self.assertIn("computed in the code", str(e.exception))

    def test_body_placement_feature_is_written_then_updated(self):
        D = stagetools.delta_matrix([10, 0, 0])
        ops, P = stagetools.body_ops(BLOCK, ["block"], D, 1.0, about=[0, 0, 6])
        self.assertEqual(ops[0]["op"], "insert")
        self.assertEqual(ops[0]["after"], "block")
        self.assertEqual(P["move"], (10.0, 0.0, 0.0))
        src = BLOCK + "\n    " + ops[0]["code"].replace("\n", "\n    ")
        ops2, P2 = stagetools.body_ops(src, ["block", "placement"], stagetools.delta_matrix([0, 5, 0]), 2.0)
        self.assertEqual(ops2[0]["op"], "replace")
        self.assertEqual(P2["move"], (10.0, 5.0, 0.0))
        self.assertEqual(P2["scale"], 2.0)
        self.assertEqual(P2["about"], (0.0, 0.0, 6.0))


class InTheKernel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = TMP
        from form.studio import Studio
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_part_placed_is_a_new_revision_built_from_the_source(self):
        p = self.st.create_design("Placed arm", ARM)
        head = p["head"]
        out = stagetools.place(self.st, p, "cup", move=[0, 0, 4], attached=["pin"], label="Cup", expect_head=head)
        self.assertEqual(out["head"], head + 1)
        src = self.st.source_text(self.st.load(p["id"]))
        self.assertIn("move=(-70, 68, 10)", src)
        v = self.st.view(self.st.load(p["id"]))
        by = {x["id"]: x for x in v["assembly"]["parts"]}
        self.assertAlmostEqual(by["cup"]["placement"]["t"][2], 10.0, places=3)
        self.assertAlmostEqual(by["pin"]["placement"]["t"][2], 20.0, places=3)
        self.assertIn("Cup moved Z +4 mm", out["note"])

    def test_body_moved_and_scaled(self):
        p = self.st.create_design("Typed block", BLOCK)
        out = stagetools.place(self.st, p, "", move=[0, 0, 5], scale=1.5, about=[0, 0, 6])
        s = self.st.head_summary(self.st.load(p["id"]))
        lo, hi = np.asarray(s["bbox"][0]), np.asarray(s["bbox"][1])
        self.assertTrue(np.allclose(hi - lo, [60, 45, 18], atol=1e-3), hi - lo)
        self.assertAlmostEqual(float((lo[2] + hi[2]) / 2), 11.0, places=3)        # the centre 6 mm up, moved 5
        self.assertIn("placement", self.st.source_text(self.st.load(p["id"])))
        self.assertIn("scaled ×1.5", out["note"])

    def test_built_in_block_is_refused(self):
        from form.studio import StudioError
        p = self.st.create("Box", "storage_box")
        with self.assertRaises(StudioError) as e:
            stagetools.place(self.st, p, "", move=[1, 0, 0])
        self.assertIn("building block", str(e.exception))

    def test_typed_dimension_is_solved_to_its_parameter(self):
        p = self.st.create_design("Typed block", BLOCK)
        out = stagetools.dim_edit(self.st, p, 0, 57.25, mm=40.0)
        self.assertEqual(out["best"]["key"], "w")
        self.assertTrue(out["exact"])
        self.assertTrue(math.isclose(out["value"], 57.25, abs_tol=1e-6))
        self.assertTrue(math.isclose(out["size_mm"], 57.25, abs_tol=0.01))
        # the window's Y line is the design's depth
        out = stagetools.dim_edit(self.st, p, 1, 200, mm=30.0)
        self.assertEqual(out["best"]["key"], "d")
        self.assertTrue(out["clamped"])
        self.assertEqual(out["value"], 120)


if __name__ == "__main__":
    unittest.main()
