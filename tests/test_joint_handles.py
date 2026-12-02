"""A part dragged along its joint on the stage (form/stagetools.py joint_ops / place_joint, the gizmo's joint handle).

The pose it was dragged to becomes its assembled position: the part and everything below it in the kinematic tree
(attached, or jointed to it) get the move, the joints below it have their axis and origin carried along, and its own
joint's range shifts the other way, so the ends of its travel stay where they were. Checked as text and as the
matrices form/recipes/assembly.py builds, then in the kernel (a new revision built from the source), over MCP
(place_part) and refused outside the travel."""
import shutil
import atexit
import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
TMP = tempfile.mkdtemp(prefix="form-joint-handles-")
atexit.register(shutil.rmtree, TMP, True)

import numpy as np  # noqa: E402

from form import config, stagetools  # noqa: E402
from form.recipes.assembly import Part, placement_matrix  # noqa: E402
from test_stage_tools import ARM, apply  # noqa: E402

RIG = '''
"""A carriage on a rail, a lever hinged on the carriage, a knob fixed to the lever."""
from build123d import Align, Box, Cylinder, Pos
from form.recipes.base import Assembly, Feature, Param, Part, Recipe, Stage, hinge, slide

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(Recipe):
    title, summary = "Rig", "A rail, a carriage, a lever and a knob."
    solids = 4
    params = [Param("rail_l", "Rail length", 120, 80, 200, 1, "mm", "form", "rail")]
    features = [Feature("rail", "Rail", "structure"), Feature("carriage", "Carriage", "structure"),
                Feature("lever", "Lever", "structure"), Feature("knob", "Knob", "structure")]

    def build(self, v):
        s = Box(v["rail_l"], 20, 6, align=A)
        st = [Stage("rail", s)]
        s = s + Pos(0, 40, 0) * Box(20, 20, 10, align=A)
        st.append(Stage("carriage", s))
        s = s + Pos(0, 80, 0) * Box(4, 4, 30, align=A)
        st.append(Stage("lever", s))
        s = s + Pos(0, 120, 0) * Cylinder(4, 6, align=A)
        st.append(Stage("knob", s))
        return st

    def assembly(self, v):
        return Assembly(
            parts=[Part("rail", "Rail", 0),
                   Part("carriage", "Carriage", 1, move=(-50, -40, 6)),
                   Part("lever", "Lever", 2, move=(-50, -80, 16)),
                   Part("knob", "Knob", 3, move=(-50, -120, 46), attach="lever")],
            joints=[slide("carriage", (1, 0, 0), (0, 40), id="travel", label="Travel"),
                    hinge("lever", (0, 1, 0), (-50, 0, 16), (-30, 30), parent="carriage", id="tilt", label="Tilt")])
'''


def part(source, pid):
    call = stagetools._part_calls(source)[pid]
    return Part(pid, pid, 0, move=stagetools._value(stagetools._arg(call, "move", 3)),
                rotate=stagetools._value(stagetools._arg(call, "rotate", 4)))


class JointSource(unittest.TestCase):

    def test_slide_carries_the_tree_and_shifts_the_travel(self):
        ops, info = stagetools.joint_ops(RIG, "carriage", 15)
        new = apply(RIG, ops)
        compile(new, "design.py", "exec")
        self.assertEqual(sorted(info["below"]), ["knob", "lever"])
        self.assertIn('Part("carriage", "Carriage", 1, move=(-35, -40, 6))', new)
        self.assertIn('Part("lever", "Lever", 2, move=(-35, -80, 16))', new)
        self.assertIn('move=(-35, -120, 46), attach="lever"', new)
        self.assertIn('slide("carriage", (1, 0, 0), (-15, 25), id="travel"', new)
        # the lever's hinge rides on the carriage: its origin moved with it, its axis did not turn
        self.assertIn('hinge("lever", (0, 1, 0), (-35, 0, 16), (-30, 30)', new)
        self.assertEqual(info["range"], (-15.0, 25.0))

    def test_hinge_turns_the_part_about_its_own_axis(self):
        ops, info = stagetools.joint_ops(ARM, "arm", 30)
        new = apply(ARM, ops)
        D = stagetools.delta_matrix(rotate={"axis": [1, 0, 0], "deg": 30, "about": [0, 0, 9]})
        self.assertTrue(np.allclose(placement_matrix(part(new, "arm")), D @ placement_matrix(part(ARM, "arm")), atol=1e-3))
        self.assertIn("(-30, 30), parent=\"base\"", new)
        self.assertEqual(info["unit"], "°")

    def test_refusals(self):
        from form.studio import StudioError
        with self.assertRaises(StudioError) as e:
            stagetools.joint_ops(RIG, "carriage", 50)
        self.assertIn("0 to 40 mm", str(e.exception))
        with self.assertRaises(StudioError):
            stagetools.joint_ops(RIG, "rail", 5)                   # no joint
        with self.assertRaises(StudioError):
            stagetools.joint_ops(RIG, "carriage", 0)               # nothing moved
        expr = RIG.replace("(1, 0, 0), (0, 40)", '(1, 0, 0), (0, v.get("t", 40))')
        with self.assertRaises(StudioError) as e:
            stagetools.joint_ops(expr, "carriage", 5)
        self.assertIn("expressions", str(e.exception))


class JointInTheKernel(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = TMP
        from form.studio import Studio
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_dragged_along_its_joint_is_a_revision(self):
        p = self.st.create_design("Rig", RIG)
        head = p["head"]
        out = stagetools.place_joint(self.st, p, "carriage", 15, expect_head=head, label="Carriage")
        self.assertEqual(out["head"], head + 1)
        self.assertIn("Carriage set +15 mm along its joint", out["note"])
        v = self.st.view(self.st.load(p["id"]))
        by = {x["id"]: x for x in v["assembly"]["parts"]}
        js = {j["id"]: j for j in v["assembly"]["joints"]}
        self.assertAlmostEqual(by["carriage"]["placement"]["t"][0], -35.0, places=3)
        self.assertAlmostEqual(by["knob"]["placement"]["t"][0], -35.0, places=3)
        self.assertEqual([round(x, 3) for x in js["travel"]["range"]], [-15.0, 25.0])
        self.assertAlmostEqual(js["tilt"]["origin"][0], -35.0, places=3)

    def test_mcp_place_part(self):
        from form import mcp_server
        p = self.st.create_design("Rig MCP", RIG)
        srv = mcp_server.build()
        out = asyncio.run(srv.call_tool("place_part", {"project": p["id"], "part": "lever", "joint": -10}))
        blocks = out if isinstance(out, (list, tuple)) else getattr(out, "content", out)
        if isinstance(blocks, tuple):
            blocks = blocks[0]
        r = json.loads(next(b.text for b in blocks if getattr(b, "text", None)))
        self.assertEqual(r["head"], p["head"] + 1)
        self.assertEqual(list(r["range"]), [-20.0, 40.0])
        src = self.st.source_text(self.st.load(p["id"]))
        self.assertIn('(-20, 40), parent="carriage"', src)


if __name__ == "__main__":
    unittest.main()
