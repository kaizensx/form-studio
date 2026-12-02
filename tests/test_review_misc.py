"""Small fixes from the launch review: an MCP tool's internal failure is not worded as bad input; a sketch plane
with no pick is a clear error, not KeyError 'at'; `from form import cam` passes the preflight; "3 in a row" and
"M1" are not dimensions that skip the staged route."""
import asyncio
import errno
import os
import shutil
import atexit
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-review-misc-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class Explained(unittest.TestCase):
    def wrapped(self, exc):
        from form import mcp_server

        async def add_feature(project: str):
            raise exc
        return mcp_server._explained(add_feature)

    def message(self, exc) -> str:
        from mcp.server.mcpserver.exceptions import ToolError
        with self.assertRaises(ToolError) as e:
            asyncio.run(self.wrapped(exc)(project="p"))
        return str(e.exception)

    def test_a_full_disk_or_a_timeout_is_not_the_inputs_fault(self):
        for exc in (OSError(errno.ENOSPC, "No space left on device"), TimeoutError("kernel"), MemoryError(),
                    BrokenPipeError(errno.EPIPE, "worker")):
            m = self.message(exc)
            self.assertIn("failed inside Form Studio, not because of this input", m, exc)
            self.assertNotIn("could not use this input", m)
            self.assertNotIn("change the input", m)

    def test_bad_input_still_says_so(self):
        for exc in (KeyError("k"), ValueError("no"), FileNotFoundError(errno.ENOENT, "nope", "x.step")):
            m = self.message(exc)
            self.assertIn("could not use this input", m, exc)
            self.assertIn('design_guide(topic="sketch")', m)


class SketchPlanePicks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from form import mcp_server
        cls.srv = mcp_server.build()

    def test_an_empty_or_malformed_pick_is_a_clear_error(self):
        from mcp.server.mcpserver.exceptions import ToolError
        for plane in ({"picks": []}, {"picks": [{}]}, {"picks": [{"at": [1, 2]}]}, {"at": "top"},
                      {"picks": "top"}):
            sketch = {"plane": plane, "points": [[0, 0], [10, 0], [10, 10]],
                      "entities": [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]}, {"k": "line", "p": [2, 0]}]}
            with self.assertRaises(ToolError, msg=plane) as e:
                asyncio.run(self.srv.call_tool("add_feature", {"project": "nope", "kind": "extrude", "sketch": sketch}))
            m = str(e.exception)
            self.assertIn("sketch.plane.picks is [{\"at\": [x, y, z]}]", m, plane)
            self.assertNotIn("KeyError", m)


DESIGN = "from form.featureprog import FeatureDesign, feature\n\n\nclass Design(FeatureDesign):\n    pass\n"


class Preflight(unittest.TestCase):
    """(the imports are checked in a design: a class the source defines)"""

    def test_a_form_subpackage_imports(self):
        from form import preflight
        src = "from form import cam\n" + DESIGN
        found = [f for f in preflight.check(src)["findings"] if f["rule"] == "api"]
        self.assertEqual(found, [])

    def test_a_name_from_the_wrong_module_is_still_found(self):
        from form import preflight
        src = "from form import Param\n" + DESIGN
        found = [f for f in preflight.check(src)["findings"] if f["rule"] == "api"]
        self.assertTrue(any("form.recipes.base" in f["hint"] for f in found), found)


class StagedDimensions(unittest.TestCase):
    def test_words_that_only_look_like_dimensions(self):
        from form import staged
        for words in ("Three in a row, an M1 chip holder", "Make 3 in a row", "M1", "an M2 chip",
                      "5 in the box, 2 in each tray"):
            self.assertEqual(staged._DIM.findall(words), [], words)

    def test_real_dimensions(self):
        from form import staged
        for words, n in (("40 mm wide, Ø5.2 holes", 2), ("an M6 screw and an M5x0.8 thread", 2),
                         ('2.5 in wide and 3in long', 2), ("80 x 60, 35°", 2), ("4 x M3 holes", 1),
                         ("a 1.5 in.", 1), ("6 inches", 1)):
            self.assertEqual(len(staged._DIM.findall(words)), n, (words, staged._DIM.findall(words)))

    def test_the_gate_holds_for_a_vague_brief(self):
        from form import staged
        from form.studio import StudioError
        with self.assertRaises(StudioError):
            staged.require_plan(None, "A knurled knob, 3 in a row, M1", "", "")


if __name__ == "__main__":
    unittest.main()
