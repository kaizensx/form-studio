"""The code pane (CodePane.qml): the design's source edited in the window and rebuilt through the edit protocol.

POST /code with the whole source becomes one replace op per feature method whose text changed (modelling.code_ops),
so only those features and the ones after them are built again; text outside the methods, a feature added or
removed, and a source that does not parse are refused with the reason, and nothing is saved. The colouring
(form/app/codesyntax.py) is checked on the tokens of a feature method."""
import shutil
import atexit
import os
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-code-pane-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import config, modelling, modelling_api  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402

PLATE = '''
from build123d import Box, Cylinder, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Plate"
    params = [Param("w", "Width", 60, 30, 110, 1, "mm", "form", "body"),
              Param("hole_d", "Hole", 5, 2, 10, 0.1, "mm", "form", "holes")]

    @feature("Body")
    def body(self, v, body):
        return Box(v["w"], 40, 10)

    @feature("Holes", role="interface")
    def holes(self, v, body):
        return body - Pos(v["w"] / 4, 0, 0) * Cylinder(v["hole_d"] / 2, 20)

    @feature("Rib")
    def rib(self, v, body):
        return body + Pos(0, 0, 8) * Box(v["w"], 4, 6)
'''


class CodePane(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())

    def setUp(self):
        self.p = self.st.create_design(self.id().split(".")[-1], PLATE, purpose="model")

    def load(self):
        return self.st.load(self.p["id"])

    def source(self):
        return modelling.tree(self.st, self.load())["source"]

    def post(self, body):
        p = self.load()
        return modelling_api.route_post(self.st, p, "code", {"expect_head": p["head"], **body})

    def test_1_a_changed_method_is_one_op(self):
        src = self.source()
        # the canonical form the pane shows has the literals lifted into parameters (holes_cylinder_height)
        new = src.replace('Cylinder(v["hole_d"] / 2,', 'Cylinder(v["hole_d"],')
        self.assertNotEqual(new, src)
        ops = modelling.code_ops(src, new)
        self.assertEqual([o["feature"] for o in ops], ["holes"])
        self.assertTrue(ops[0]["code"].startswith('@feature("Holes"'))
        v0 = self.st.head_summary(self.load())["volume_mm3"]
        pv = self.post({"source": new, "preview": True})["preview"]
        self.assertTrue(pv["ok"], pv)
        self.assertLess(pv["volume_mm3"]["after"], v0)                 # a hole twice as wide
        self.assertEqual(self.st.head_summary(self.load())["volume_mm3"], v0)   # a preview saves nothing
        h = self.load()["head"]
        r = self.post({"source": new})
        self.assertEqual(r["head"], h + 1)
        self.assertEqual(r["said"], "Edited the code of holes")
        self.assertIn('Cylinder(v["hole_d"],', self.st.source_text(self.load()))
        log = {e["feature"]: e["status"] for e in self.st.rev(self.load()).get("build_log") or []}
        self.assertNotEqual(log.get("body"), "built")                  # loaded from its checkpoint, not built again

    def test_2_refused_with_the_reason(self):
        src = self.source()
        h = self.load()["head"]
        cases = [(src.replace('title = "Plate"', 'title = "Plates"'), "around them"),
                 (src.replace("    def rib(self, v, body):", "    def ribs(self, v, body):"), "is gone"),
                 (src.replace("    def body(self, v, body):", "    def body(self, v, body)"), "does not parse"),
                 (src, "the same")]
        for new, said in cases:
            with self.assertRaises(StudioError) as e:
                self.post({"source": new, "preview": True})
            self.assertIn(said, str(e.exception), new[:60])
        self.assertEqual(self.load()["head"], h)

    def test_3_a_method_that_fails_to_build_is_refused(self):
        src = self.source()
        new = src.replace("        return body + Pos(", "        return body + undefined_name + Pos(")
        self.assertNotEqual(new, src)
        with self.assertRaises(StudioError):
            self.post({"source": new})

    @unittest.skipUnless(__import__("importlib.util").util.find_spec("PySide6"), "PySide6 not installed")
    def test_4_colours(self):
        from form.app import codesyntax
        kinds = {k for _a, _n, k in codesyntax.spans('        return body - Pos(v["w"] / 4, 0, 0)  # a hole')}
        self.assertEqual(kinds, {"keyword", "param", "number", "comment"})
        self.assertEqual(codesyntax.spans('    @feature("Rib")')[0][2], "decorator")


if __name__ == "__main__":
    unittest.main()
