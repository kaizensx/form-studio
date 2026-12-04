"""The MCP server as an agent meets it: refusals that name the input, a sketch schema an agent can find, imports and
params that say the fix, a staged workflow that advises a full specification instead of refusing it, and quiet results.

The replay case is the record of a benchmark run: 106 add_feature calls that failed, 87 of them with nothing but
"Error executing tool add_feature" (tests/data/add_feature_failures.json, the inputs as the agents sent them). Each must
now build or come back with a message that names what to change."""
import shutil
import atexit
import ast
import asyncio
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-mcp-usability-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import design_guide, guidance, handsketch, preflight, staged  # noqa: E402
from form.digest import short  # noqa: E402
from form.sketch2d import SketchError  # noqa: E402

FAILURES = json.loads((ROOT / "tests" / "data" / "add_feature_failures.json").read_text(encoding="utf-8"))
BARE = "Error executing tool add_feature"

HUB = '''
from build123d import Cylinder, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Hub"
    params = [Param("r", "Radius", 50, 20, 90, 1, "mm", "form", "body")]

    @feature("Body")
    def body(self, v, body):
        return Pos(0, 0, 30) * Cylinder(v["r"], 60)
'''

PLATE = '''
from build123d import Box, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Plate"
    params = [Param("w", "Width", 80, 40, 200, 1, "mm", "form", "plate")]

    @feature("Plate")
    def plate(self, v, body):
        return Pos(0, 0, 5) * Box(v["w"], 60, 10)
'''

SQUARE = {"plane": {"datum": "XY", "offset": 0}, "points": [[0, 0], [10, 0], [10, 10], [0, 10]],
          "entities": [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]}, {"k": "line", "p": [2, 3]},
                       {"k": "line", "p": [3, 0]}], "constraints": []}


def _bad_field(msg: str) -> bool:
    """Does a refusal say what to change: a field of the input, or the part's geometry it was checked against?"""
    words = ("sketch", "entit", "point", "plane", "axis_entity", "profile", "arc", "circle", "line", "picks", "picked",
             "feature", "after", "of=", "edge", "face", "angle", "depth", "pitch", "constraint", "options")
    return any(w in msg.lower() for w in words)


class SketchSpellings(unittest.TestCase):
    """No kernel: the spellings agents write are read as the canonical form, or refused by the field's name."""

    def test_canonical_is_kept_as_it_is(self):
        d = handsketch.check(SQUARE)
        self.assertEqual(d["entities"], SQUARE["entities"])
        self.assertIs(d["entities"][0], SQUARE["entities"][0])

    def test_common_spellings_become_the_canonical_form(self):
        pts = [[0, 0], [10, 0], [10, 10], [0, 10]]
        for ents in ([{"type": "line", "a": 0, "b": 1}, {"type": "line", "a": 1, "b": 2},
                      {"type": "line", "a": 2, "b": 3}, {"type": "line", "a": 3, "b": 0}],
                     [{"kind": "line", "p": [0, 1]}, {"kind": "line", "p": [1, 2]}, {"kind": "line", "p": [2, 3]},
                      {"kind": "line", "p": [3, 0]}],
                     [{"type": "line", "points": [0, 1]}, {"type": "line", "points": [1, 2]},
                      {"type": "line", "points": [2, 3]}, {"type": "line", "points": [3, 0]}],
                     [{"type": "line", "from": 0, "to": 1}, {"type": "line", "p1": 1, "p2": 2},
                      {"type": "line", "start": 2, "end": 3}, {"k": "line", "a": 3, "b": 0}],
                     [{"type": "line", "from": [0, 0], "to": [10, 0]}, {"type": "line", "from": [10, 0], "to": [10, 10]},
                      {"type": "line", "from": [10, 10], "to": [0, 10]}, {"type": "line", "from": [0, 10], "to": [0, 0]}]):
            d = handsketch.check({"plane": {"datum": "xy"}, "points": [list(p) for p in pts], "entities": ents})
            self.assertEqual(d["entities"], SQUARE["entities"], ents[0])
            self.assertEqual(d["plane"]["datum"], "XY")
            self.assertTrue(handsketch.solve(d)["closed"])
        d = handsketch.check({"plane": "XZ", "points": [{"x": 0, "y": 0}],
                              "entities": [{"type": "circle", "center": 0, "radius": 3}],
                              "constraints": [{"type": "radius", "entities": [0], "value": 3, "name": "r"}]})
        self.assertEqual(d["entities"], [{"k": "circle", "p": [0], "r": 3.0}])
        self.assertEqual(d["constraints"], [{"k": "radius", "e": [0], "value": 3, "name": "r"}])
        d = handsketch.check({"points": [[0, 0], [5, 0], [0, 5]],
                              "entities": [{"type": "arc", "center": 0, "start": 1, "end": 2},
                                           {"type": "circle", "c": 0, "d": 4}]})
        self.assertEqual(d["entities"], [{"k": "arc", "p": [0, 1, 2]}, {"k": "circle", "p": [0], "r": 2.0}])

    def test_what_is_not_read_is_refused_by_name(self):
        cases = {"Entity 0 (line) has field(s) this sketch does not read: colour":
                 {"entities": [{"type": "line", "a": 0, "b": 1, "colour": "red"}], "points": [[0, 0], [1, 0]]},
                 "Entity 0 (arc): write its points as center, start, end":
                 {"entities": [{"type": "arc", "a": 0, "b": 1, "c": 2}], "points": [[0, 0], [1, 0], [0, 1]]},
                 "Entity 0 has k='spline'": {"entities": [{"k": "spline", "p": [0]}], "points": [[0, 0]]},
                 "The sketch has field(s) it does not read: segments": {"segments": []},
                 "Point 0 is [0, 0, 0], not two numbers": {"points": [[0, 0, 0]]},
                 "Entity 0 (circle) needs one of r": {"entities": [{"type": "circle", "center": 0}], "points": [[0, 0]]}}
        for want, data in cases.items():
            with self.assertRaises(SketchError) as e:
                handsketch.check(data)
            self.assertIn(want, str(e.exception))
            self.assertIn('design_guide(topic="sketch")', e.exception.hint + str(e.exception))

    def test_a_revolve_without_its_axis_is_refused_naming_axis_entity(self):
        from form import modelling
        from form.studio import StudioError
        with self.assertRaises(StudioError) as e:
            modelling._revolve_axis(handsketch.check(SQUARE), None)
        self.assertIn("axis_entity", str(e.exception))
        cons = handsketch.check({**SQUARE, "entities": SQUARE["entities"] + [{"k": "line", "p": [0, 3],
                                                                               "construction": True}]})
        self.assertEqual(modelling._revolve_axis(cons, None), 4)          # one construction line: that one
        self.assertEqual(modelling._revolve_axis(cons, 3), 3)
        with self.assertRaises(StudioError):
            modelling._revolve_axis(cons, 9)


class Guide(unittest.TestCase):
    def test_the_sketch_topic_and_the_short_core(self):
        g = design_guide.topic("sketch")
        self.assertEqual(g["skill_file"], "skill://cad-core/references/sketch.md")
        for words in ('"k": "line", "p": [i, j]', "axis_entity", "EXAMPLE 1", "EXAMPLE 2", "EXAMPLE 3", "picks="):
            self.assertIn(words, g["guide"])
        core = design_guide.topic("core")
        self.assertLess(len(core["guide"]), 20000)                         # was 35 kB with every reference in it
        self.assertLess(len(json.dumps(core)), 25000)                       # the whole result (was 37.7 kB and more)
        for t in ("sketch", "hardware", "assemblies", "marks", "robust", "openscad"):
            self.assertIn(t, guidance.TOPICS)
            self.assertIn(f"  {t} ", core["guide"])                          # the core names each of its parts
        self.assertIn("class Design(", design_guide.topic("example_recipe")["example_source"])
        self.assertIn("HARDWARE: form.parts", design_guide.topic("hardware")["guide"])
        self.assertIn("KINEMATIC CHAINS", design_guide.topic("assemblies")["guide"])


class ImportsAndParams(unittest.TestCase):
    """P3: the two create_design refusals agents hit most say the line that works."""

    HEAD = "from build123d import Box\nfrom form.featureprog import FeatureDesign, feature\n{imp}\n\n"
    BODY = ("class D(FeatureDesign):\n    params = [Param('w', 'W', 10, 1, 20, 1, 'mm', 'form', 'b')]\n\n"
            "    @feature('B')\n    def b(self, v, body):\n        return Box(v['w'], 2, 2)\n")

    def findings(self, imp):
        src = self.HEAD.format(imp=imp) + self.BODY
        return [f for f in preflight.check(src)["findings"] if f["severity"] == "error"]

    def test_wrong_import_of_param_names_the_module(self):
        for imp, want in (("from form import Param", "form has no Param"),
                          ("from form.recipe import Param", "there is no module form.recipe"),
                          ("from form.featureprog import Param", "form.featureprog has no Param")):
            f = self.findings(imp)
            self.assertTrue(f, imp)
            self.assertIn(want, f[0]["message"])
            self.assertIn("from form.recipes.base import Param", f[0]["hint"])
        self.assertEqual(self.findings("from form.recipes.base import Param"), [])
        self.assertEqual(self.findings("from form.recipes.base import Param\nfrom form import craft, parts"), [])

    def test_the_load_error_says_the_import_line_too(self):
        self.assertIn("from form.recipes.base import Param",
                      preflight.import_fix("", "cannot import name 'Param' from 'form' (/x/form/__init__.py)"))
        self.assertIn("form.recipes", preflight.import_fix("form.recipe", "No module named 'form.recipe'"))
        self.assertEqual(preflight.import_fix("numpyy", "No module named 'numpyy'"), "")

    def test_no_params_says_how_to_declare_one(self):
        src = ("from build123d import Box\nfrom form.featureprog import FeatureDesign, feature\n\n"
               "class D(FeatureDesign):\n    @feature('Base')\n    def base(self, v, body):\n        return Box(1, 2, 3)\n")
        f = [x for x in preflight.check(src)["findings"] if "declares no params" in x["message"]][0]
        self.assertIn("from form.recipes.base import Param", f["hint"])
        self.assertIn('"base")]', f["hint"])                                # the design's own first feature


class StagedAdvice(unittest.TestCase):
    """The gate reads the source, never the words, and never refuses code: a complex source is built with advice."""

    ONE = ("from build123d import Box\nfrom form.featureprog import FeatureDesign, feature\n"
           "from form.recipes.base import Param\n\nclass D(FeatureDesign):\n"
           "    params = [Param('w', 'W', 40, 10, 90, 1, 'mm', 'form', 'leaf')]\n\n"
           "    @feature('Leaf')\n    def leaf(self, v, body):\n        return Box(v['w'], 30, 2.5)\n")

    def test_words_never_gate(self):
        for name in ("Hinge leaf", "Premium desk lamp base", "Ratchet handle", "Modern car body with ribs and parts",
                     "Lamp " + "word " * 80):
            a = staged.require_plan(None, f"{name}. ", self.ONE, "")
            self.assertFalse(a["complex"], name)
            self.assertNotIn("advice", a, name)
        self.assertNotIn("advice", staged.require_plan(None, "a knurled knob", "", ""))

    def test_two_solids_are_not_complex(self):
        a = staged.require_plan(None, "Hinged box", self.ONE.replace("class D(FeatureDesign):",
                                                                     "class D(FeatureDesign):\n    solids = 2"), "")
        self.assertFalse(a["complex"])

    def test_a_complex_source_is_built_with_advice(self):
        from form import exemplars
        knob = exemplars.get("knurled_knob")["source"]
        loft = self.ONE.replace("return Box(v['w'], 30, 2.5)", "return safe_loft([a, b])")
        asm = self.ONE + "\n    def assembly(self, v):\n        return Assembly(parts=[], joints=[hinge('a', 'b')])\n"
        big = self.ONE + "".join(f"\nX{i} = {i}" for i in range(300))
        for src, why in ((knob, "texture"), (loft, "lofted"), (asm, "assembly"), (big, "lines")):
            a = staged.require_plan(None, "x", src, "")
            self.assertTrue(a["complex"], why)
            self.assertIn(why, " ".join(a["reasons"]))
            self.assertIn("advised, not required", a["advice"]["staged"])
            self.assertIn("verify(project)", a["advice"]["next"])

    def test_source_facts(self):
        f = staged.source_facts(self.ONE)
        self.assertEqual((f["lines"] > 5, f["features"], f["parts"], f["uses"], f["complex"]), (True, 1, 1, [], False))
        f = staged.source_facts("# loft( in a comment\nx = sweep(path)\n")
        self.assertEqual(f["uses"], ["sweep"])
        self.assertEqual(f["topics"], ["surfacing"])


class ShortStatus(unittest.TestCase):
    def test_short_keeps_what_an_agent_acts_on(self):
        d = {"verdict": "FAIL", "blocking": ["x"], "project": "p", "name": "P", "head": 3, "recipe": "code",
             "brief": "", "parameters": {f"k{i}": "1 mm (assumed)" for i in range(40)},
             "outputs": {"geometry": "current"}, "release_gate": {"ready": False},
             "purpose": {"purpose": "model", "text": "long " * 40, "not_applicable": ["a"] * 8},
             "checks": ["PASS  One valid solid", "FAIL  Thin wall: 0.4 mm", "PASS  Size"],
             "files": {"step": "/x/p_r03.step", "stl": "/x/p_r03.stl"}, "recent_revisions": ["r01"] * 5,
             "proof": {"summary": "1 of 2", "green": False, "rows": [{"r": 1}]}}
        s = short(d)
        self.assertEqual(list(s)[:2], ["verdict", "blocking"])
        self.assertEqual(s["checks"], ["FAIL  Thin wall: 0.4 mm", "2 of 3 passed"])
        self.assertEqual(s["parameters"], 40)
        self.assertEqual(s["step"], "/x/p_r03.step")
        self.assertEqual(s["proof"]["rows"], [{"r": 1}])                    # a sheet that is not green keeps its rows
        self.assertTrue(s["purpose"].startswith("model"))
        self.assertLess(len(json.dumps(s)), len(json.dumps(d)) / 3)


class NeverBare(unittest.TestCase):
    def test_an_unexpected_error_names_its_class_and_the_guide(self):
        from mcp.server.mcpserver.exceptions import ToolError
        from form import mcp_server

        async def add_feature(project: str):
            raise KeyError("k")
        wrapped = mcp_server._explained(add_feature)
        with self.assertRaises(ToolError) as e:
            asyncio.run(wrapped(project="p"))
        self.assertIn("KeyError", str(e.exception))
        self.assertIn('design_guide(topic="sketch")', str(e.exception))


def _call(srv, name, args):
    out = asyncio.run(srv.call_tool(name, args))
    blocks = out if isinstance(out, (list, tuple)) else getattr(out, "content", out)
    if isinstance(blocks, tuple):
        blocks = blocks[0]
    return [getattr(b, "text", None) for b in blocks if getattr(b, "text", None)]


def _doc_examples() -> list[dict]:
    """The worked examples of design_guide(topic="sketch"), as the add_feature arguments they show."""
    text = guidance.topic_text("sketch")
    out = []
    for m in re.finditer(r"add_feature\(project, (.*?), sketch=(\{.*?\})\)\n", text, re.S):
        kw = {k.arg: ast.literal_eval(k.value) for k in ast.parse(f"f({m.group(1)})").body[0].value.keywords}
        out.append({**kw, "sketch": json.loads(m.group(2))})
    return out


class Mcp(unittest.TestCase):
    """Through the MCP server, with the kernel."""

    @classmethod
    def setUpClass(cls):
        from form import mcp_server
        cls.srv = mcp_server.build()
        cls.st = mcp_server.studio()
        cls.hub = cls.st.create_design("Hub", HUB, purpose="model")["id"]
        cls.plate = cls.st.create_design("Plate", PLATE, purpose="model")["id"]

    def test_every_recorded_failure_builds_or_names_what_to_change(self):
        from mcp.server.mcpserver.exceptions import ToolError
        ok = named = 0
        for i, case in enumerate(FAILURES):
            args = {**case["input"], "project": self.hub, "preview": True}
            try:
                _call(self.srv, "add_feature", args)
                ok += 1
            except ToolError as e:
                msg = str(e)
                self.assertNotEqual(msg.strip(), BARE, f"case {i} ({case['trial']}): a bare error")
                self.assertTrue(msg.startswith(BARE + ": ") and len(msg) > len(BARE) + 20, f"case {i}: {msg!r}")
                self.assertTrue(_bad_field(msg), f"case {i}: names nothing to change: {msg[:300]!r}")
                named += 1
        self.assertEqual(ok + named, len(FAILURES))
        self.assertGreaterEqual(ok, 60)                # on this hub; the rest name a field or the geometry they missed

    def test_the_guides_worked_examples_build(self):
        ex = _doc_examples()
        self.assertEqual(len(ex), 3)
        for args in ex:
            target = self.hub if args["kind"] == "revolve" else self.plate
            texts = _call(self.srv, "add_feature", {**args, "project": target})
            out = json.loads(texts[0])
            self.assertTrue(out["preview"]["ok"], (args["feature"], out["preview"]))
            self.assertFalse(out["saved"])

    def test_get_sketch_on_a_code_feature_says_how_to_redraw_it(self):
        from mcp.server.mcpserver.exceptions import ToolError
        with self.assertRaises(ToolError) as e:
            _call(self.srv, "get_sketch", {"project": self.plate, "feature": "plate"})
        self.assertIn('add_feature(kind="extrude"', str(e.exception))
        self.assertIn('design_guide(topic=\\"sketch\\")', json.dumps(str(e.exception)))

    def test_create_design_is_short_by_default_and_whole_on_request(self):
        texts = _call(self.srv, "create_design", {"name": "Hinge leaf", "source": StagedAdvice.ONE, "run": False,
                                                  "purpose": "model", "refine": "off"})
        res = json.loads(texts[0])
        self.assertNotIn("staged_advice", res)                  # a mechanism word in the name is not a gate
        self.assertIsInstance(res["parameters"], int)
        self.assertIn("verbose=True", res["more"])
        self.assertNotIn("recent_revisions", res)
        texts = _call(self.srv, "create_design", {"name": "Hinge leaf two", "source": StagedAdvice.ONE, "run": False,
                                                  "purpose": "model", "refine": "off", "verbose": True,
                                                  "relation": "new"})
        full = json.loads(texts[0])
        self.assertIsInstance(full["parameters"], dict)
        self.assertIn("recent_revisions", full)


if __name__ == "__main__":
    unittest.main()
