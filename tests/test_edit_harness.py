"""The edit protocol works with what an agent remembers (form/edits.py, form/lift.py, form/preflight.py).

What real runs tripped on (a V12 engine: 4 find misses in 20 edits, a helper block refused, `solids` edited by hand
after every suppress, preflight="warn" for every edit after one false positive):

* a find written before create/update lifted its numbers into parameters, or with the method's indentation lost,
  is found; the with text is indented as the lines it replaces and a lifted number stays its parameter's read;
* a find that is not there names the nearest lines and how they differ, in one message;
* partial ops: the ops that can be applied are, the others come back with the reason;
* a def op may carry several helpers and the module names they use;
* `solids` follows the features' parts= when the skeleton does not say parts= (one body), so suppress, restore and
  move pass preflight with no `solids` edit;
* the "lump" advice is said once (when it first appears), and preflight="warn" over errors is logged for review;
* create and update say what each lifted number now reads (lift report).
No kernel: every check here is text, syntax trees and the preflight's dry run.
"""
import atexit
import json
import os
import shutil
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix="form-editharness-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")

from form import edits, featureprog, lift, preflight  # noqa: E402
from form.studio import StudioError  # noqa: E402

PLATE = '''
from build123d import Box, Cylinder, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Plate"
    params = [Param("w", "Width", 60, 20, 200, 1, "mm", "form", "plate")]

    @feature("Plate")
    def plate(self, v, body):
        return Box(v["w"], 40, 6)

    @feature("Bore", role="interface")
    def bore(self, v, body):
        r = 4
        return body - Pos(0, 0, 1) * Cylinder(r, 20)
'''

PARTS = '''
from build123d import Box, Pos
from form import craft
from form.featureprog import FeatureDesign, feature


class Design(FeatureDesign):
    title = "Engine"
SOLIDS
    @feature("Block")
    def block(self, v, body):
        return Box(100, 50, 50)

    @feature("Liners", parts=12)
    def liners(self, v, body):
        return craft.parts(block=body, **{f"l{i}": Pos(200 + 20 * i, 0, 0) * Box(5, 5, 5) for i in range(12)})

    @feature("Pistons", parts=108)
    def pistons(self, v, body):
        return body

    @feature("Rods", parts=84)
    def rods(self, v, body):
        return body
'''


def _lifted_plate() -> str:
    out = lift.lift(PLATE)
    assert out["params"], "the plate has literals to lift"
    return out["source"]


class LiftedFind(unittest.TestCase):
    def test_a_find_with_the_literal_as_written_before_the_lift(self):
        src = _lifted_plate()
        self.assertNotIn("Pos(0, 0, 1)", src)                       # lifted: the text the agent wrote is gone
        new, info = edits.apply(src, [{"op": "replace", "find": "return body - Pos(0, 0, 1) * Cylinder(r, 20)",
                                       "with": "return body - Pos(0, 0, 1) * Cylinder(r, 24)"}])
        self.assertEqual(info["found"][0]["matched"], ["lifted"])
        line = next(ln for ln in new.splitlines() if "Cylinder(r" in ln)
        # the number kept is its parameter's read again; the number changed is written as sent (lifted on update)
        self.assertEqual(line, '        return body - Pos(0, 0, v["bore_pos_z"]) * Cylinder(r, 24)')
        # the literal as written also finds when the value moved off it: the doc keeps what was written
        new, info = edits.apply(src, [{"op": "replace", "find": "r = 4", "with": "r = 5"}])
        self.assertIn("        r = 5\n", new)

    def test_a_find_that_lost_its_indentation_is_indented_back(self):
        src = PLATE
        new, info = edits.apply(src, [{"op": "replace", "find": "r = 4\nreturn body - Pos(0, 0, 1) * Cylinder(r, 20)",
                                       "with": "r = 5\nreturn body - Pos(0, 0, 1) * Cylinder(r, 20)"}])
        self.assertIn("        r = 5\n        return body - Pos(0, 0, 1)", new)
        new, info = edits.apply(src, [{"op": "replace",
                                       "find": "    r = 4\n    return body-Pos(0,0,1) * Cylinder(r, 20)",
                                       "with": "    r = 5\n    return body - Pos(0, 0, 2) * Cylinder(r, 20)"}])
        self.assertIn("        r = 5\n        return body - Pos(0, 0, 2) * Cylinder(r, 20)", new)
        self.assertEqual(info["found"][0]["matched"], ["indentation or spacing"])
        featureprog.feature_ids(new)

    def test_more_than_one_hit_names_the_lines(self):
        src = PLATE + "\n\ndef helper():\n    r = 4\n    return r\n"
        with self.assertRaises(StudioError) as cm:
            edits.apply(src, [{"op": "replace", "find": "r = 4", "with": "r = 5"}])
        self.assertIn("occurs 2 times (lines", str(cm.exception))


class Nearest(unittest.TestCase):
    def test_zero_hits_show_the_nearest_lines_once(self):
        with self.assertRaises(StudioError) as cm:
            edits.apply(PLATE, [{"op": "replace", "find": "return body - Pos(0, 0, 1) * Cylindre(r, 20)",
                                 "with": "x"}])
        msg = str(cm.exception)
        self.assertIn("the nearest is line 18", msg)
        self.assertIn("-return body - Pos(0, 0, 1) * Cylindre(r, 20)", msg)
        self.assertIn("+        return body - Pos(0, 0, 1) * Cylinder(r, 20)", msg)
        self.assertNotIn("surrounding text", cm.exception.hint)
        self.assertEqual(cm.exception.extra["problems"], [{"op": 1}])   # said once: the details do not repeat it

    def test_nothing_alike_says_so(self):
        with self.assertRaises(StudioError) as cm:
            edits.apply(PLATE, [{"op": "replace", "find": "qqq zzz", "with": "x"}])
        self.assertIn("not in the source", str(cm.exception))


class PartialOps(unittest.TestCase):
    def test_valid_ops_apply_and_the_failed_one_is_reported(self):
        ops = [{"op": "set_param", "param": "w", "value": 70},
               {"op": "replace", "find": "no such text at all", "with": "x"},
               {"op": "replace", "find": "r = 4", "with": "r = 3"}]
        new, info = edits.apply(PLATE, ops, partial=True)
        self.assertIn("r = 3", new)
        self.assertEqual(info["values"], {"w": 70.0})
        self.assertEqual([f["op"] for f in info["failed"]], [2])
        with self.assertRaises(StudioError) as cm:                  # atomic when asked
            edits.apply(PLATE, ops)
        self.assertIn("1 of 3 op(s) cannot be applied, so nothing was changed", str(cm.exception))
        with self.assertRaises(StudioError):                        # none can be applied: refused
            edits.apply(PLATE, [ops[1]], partial=True)


class HelperBlocks(unittest.TestCase):
    def test_insert_and_replace_a_block_of_helpers(self):
        block = "_CROWN = {}\n\n\ndef crown(c):\n    return _CROWN.get(c, 1)\n\n\ndef bowl(c):\n    return crown(c) * 2\n"
        new, _ = edits.apply(PLATE, [{"op": "insert", "def": "crown", "code": block}])
        self.assertIn("_CROWN = {}", new)
        self.assertLess(new.index("def bowl(c):"), new.index("class Design"))
        again = "def crown(c):\n    return 3\n\n\ndef bowl(c):\n    return 4\n"
        new2, _ = edits.apply(new, [{"op": "replace", "def": "crown", "code": again}])
        self.assertEqual(new2.count("def bowl(c):"), 1)
        self.assertIn("return 4", new2)
        with self.assertRaises(StudioError) as cm:                  # a block that does not hold the named def
            edits.apply(PLATE, [{"op": "insert", "def": "ring", "code": block}])
        self.assertIn("the code defines crown, bowl, but the op names ring", str(cm.exception))


class SolidsFollowParts(unittest.TestCase):
    def _rows(self, text):
        return [f for f in preflight.check(text, dry_run=False)["findings"] if f["rule"] == "parts"]

    def _solids(self, text):
        ns: dict = {}
        exec(compile(text, "<engine>", "exec"), ns)
        return ns["Design"].solids

    def test_suppress_move_restore_need_no_solids_edit(self):
        for decl in ("", "    solids = 205\n", "    solids = 1\n"):
            src = PARTS.replace("SOLIDS", decl)
            self.assertEqual(self._solids(src), 205)                    # 1 + 12 + 108 + 84
            self.assertFalse([f for f in self._rows(src) if f["severity"] == "error"], decl)
            sup, _ = edits.apply(src, [{"op": "suppress", "feature": "pistons"}])
            self.assertEqual(self._solids(sup), 97)
            self.assertFalse([f for f in self._rows(sup) if f["severity"] == "error"])
            moved, _ = edits.apply(sup, [{"op": "move", "feature": "rods", "before": "pistons"}])
            self.assertEqual(self._solids(moved), 97)
            back, _ = edits.apply(moved, [{"op": "restore", "feature": "pistons"}])
            self.assertEqual(self._solids(back), 205)
            self.assertFalse([f for f in self._rows(back) if f["severity"] == "error"])


class Advice(unittest.TestCase):
    def test_lump_is_said_once_per_design(self):
        from form import mcp_server
        lumped = PLATE.replace('@feature("Bore", role="interface")', '@feature("Bore and slot", role="interface")')
        first = mcp_server._preflight(lumped, None, "block")
        self.assertIn("lump", [f["rule"] for f in first])
        later = mcp_server._preflight(lumped.replace("r = 4", "r = 5"), None, "block", lumped, None, None)
        self.assertNotIn("lump", [f["rule"] for f in later])
        new = lumped.replace('@feature("Plate")', '@feature("Plate and rim")')
        again = mcp_server._preflight(new, None, "block", lumped, None, None)
        self.assertEqual([f["rule"] for f in again].count("lump"), 1)

    def test_warn_over_errors_is_logged_for_review(self):
        preflight.note_block("p1")
        preflight.log_override(TMP, "p1", "edit_design", [{"rule": "api", "line": 3, "message": "no Boxx"}])
        rows = preflight.overrides(TMP)
        self.assertEqual(rows[-1]["findings"][0]["rule"], "api")
        self.assertTrue(rows[-1]["after_block"])
        self.assertIn("never needs it", preflight.WARN_HINT)


class LiftReport(unittest.TestCase):
    def test_lift_says_what_each_number_now_reads(self):
        out = lift.lift(PLATE)
        rows = out["sites"]
        self.assertTrue(rows)
        lines = out["source"].splitlines()
        for r in rows:
            self.assertEqual(set(r), {"feature", "from", "to", "line"})
            self.assertIn(r["to"], lines[r["line"] - 1])
        self.assertIn({"feature": "bore", "from": "4", "to": 'int(v["bore_r"])', "line": 17}, rows)
        report: list = []
        lift.auto(PLATE, report=report)
        self.assertEqual(json.dumps(report), json.dumps(rows))


if __name__ == "__main__":
    unittest.main()
