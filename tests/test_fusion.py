"""Export for Autodesk Fusion (form/fusion.py, form/fusion_rt.py): a script that rebuilds a parametric timeline.

Fusion is not run here (it is not installed on the test machines): every report says "script not run in Fusion:
unverified". What is tested: the script parses and compiles, uses only the allowlisted public Fusion API names,
parameter expressions round-trip, and run against a recording stand-in of adsk.core / adsk.fusion it makes the
expected calls with the user parameters' names as the sizes. With the kernel: three fixtures built by hand (a plate
with holes and fillets, a revolved bushing, a patterned bracket) and built-in showcase designs, each with its
native / not-native coverage and a golden comparison of features and parameters with the Form design."""
import shutil
import atexit
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-fusion-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import fusion  # noqa: E402


# ---- a recording stand-in of the adsk modules: every attribute read and call, checked against FUSION_API --------

class Rec:
    log: list = []

    def __init__(self, path):
        object.__setattr__(self, "_path", path)

    def __getattr__(self, name):
        Rec.log.append(("get", name))
        if name == "count":
            return 0
        return Rec(self._path + "." + name)

    def __setattr__(self, name, value):
        Rec.log.append(("set", name, value))

    def __call__(self, *a, **k):
        Rec.log.append(("call", self._path, a))
        if self._path.endswith("itemByName"):                 # a new design: no user parameter yet
            return None
        return Rec(self._path + "()")

    def __bool__(self):
        return True

    # numbers read from the stand-in (vector components, distances) are 0.0, so the runtime's arithmetic runs
    def _zero(self, *a):
        return 0.0
    __mul__ = __rmul__ = __add__ = __radd__ = __sub__ = __rsub__ = __truediv__ = __neg__ = _zero

    def __lt__(self, other):
        return False
    __gt__ = __le__ = __ge__ = __lt__


def fake_adsk():
    adsk = types.ModuleType("adsk")
    adsk.core, adsk.fusion = Rec("adsk.core"), Rec("adsk.fusion")
    return {"adsk": adsk, "adsk.core": adsk.core, "adsk.fusion": adsk.fusion}


SQ = {"plane": {"origin": [0, 0, 0], "x": [1, 0, 0], "z": [0, 0, 1]},
      "geometry": [{"t": "line", "a": [0, 0], "b": [60, 0], "c": False}, {"t": "line", "a": [60, 0], "b": [60, 40], "c": False},
                   {"t": "line", "a": [60, 40], "b": [0, 40], "c": False}, {"t": "line", "a": [0, 40], "b": [0, 0], "c": False},
                   {"t": "circle", "o": [30, 20], "r": 5, "c": False}],
      "constraints": [{"t": "Coincident", "a": [0, 2, 1, 1]}, {"t": "Horizontal", "a": [0]},
                      {"t": "Distance", "a": [0], "v": 60, "name": "e1_w", "bind": "e1_w"}]}
PLAN = {"design": "feature", "steps": [
    {"i": 0, "feature": "e1", "label": "Extrude", "kind": "pad", "sketch": SQ, "depth": 8, "bind": {"depth": "e1_depth"},
     "brep": "step_00.brep"},
    {"i": 1, "feature": "f1", "label": "Fillet", "kind": "fillet", "size": 2, "bind": {"size": "f1_r"},
     "edges": [{"c": [0, 0, 4], "l": 8, "m": [0, 0, 4]}], "brep": "step_01.brep"},
    {"i": 2, "feature": "h1", "label": "Hole", "kind": "hole", "origin": [10, 10, 8], "normal": [0, 0, 1], "x": [1, 0, 0],
     "d": 3.4, "depth": 0, "style": "counterbore", "head_d": 6, "head_depth": 3, "bind": {"d": "h1_d"},
     "brep": "step_02.brep"},
    {"i": 3, "feature": "p1", "label": "Pattern", "kind": "polar_pattern", "of": "h1", "count": 4, "step": 90,
     "axis": [0, 0, 1], "origin": [0, 0, 0], "bind": {"count": "p1_n", "step": "p1_a"}, "brep": "step_03.brep"},
    {"i": 4, "feature": "code", "label": "Code", "kind": "frozen", "why": "free code", "brep": "step_04.brep"},
    {"i": 5, "feature": "dp", "label": "Datum", "kind": "empty", "plane": {}}]}
PARAMS = [{"key": "e1_w", "value": 60, "unit": "mm"}, {"key": "e1_depth", "value": 8, "unit": "mm"},
          {"key": "f1_r", "value": 2, "unit": "mm"}, {"key": "h1_d", "value": 3.4, "unit": "mm"},
          {"key": "p1_n", "value": 4, "unit": ""}, {"key": "p1_a", "value": 90, "unit": "°"},
          {"key": "in", "value": 1, "unit": "mm"}]


class Plain(unittest.TestCase):
    """No kernel, no Fusion."""

    def setUp(self):
        self.fp, self.rows = fusion.fusion_plan(PLAN, PARAMS, "steps")
        self.text = fusion.script_text(self.fp, self.rows, "Test")

    def test_script_is_valid_python_and_allowlisted(self):
        compile(self.text, "s.py", "exec")
        r = fusion.validate(self.text)
        self.assertTrue(r["ok"])
        self.assertIn(fusion.UNVERIFIED, self.text)
        self.assertIn("Autodesk Fusion is a trademark of Autodesk", self.text)
        self.assertNotIn("Fusion 360", self.text)

    def test_validator_refuses_names_outside_the_allowlist(self):
        for bad in ("adsk.fusion.LoftFeatures.createInput", "adsk.cam.CAM.cast", "import adsk.cam\n",
                    "x = root.features.loftFeatures\n"):
            with self.assertRaises(ValueError, msg=bad):
                fusion.validate(bad if "\n" in bad else f"import adsk.core\ny = {bad}\n")

    def test_allowlist_names_are_documented_classes(self):
        for n in fusion.FUSION_API:
            self.assertRegex(n, r"^adsk\.(core|fusion)\.[A-Z][A-Za-z0-9]+\.[A-Za-z][A-Za-z0-9]*$")

    def test_parameters_and_expressions_round_trip(self):
        ups = {u["key"]: u for u in self.fp["params"]}
        self.assertEqual(ups["e1_depth"]["expression"], "8 mm")
        self.assertEqual(ups["p1_a"]["unit"], "deg")
        self.assertEqual(ups["p1_n"]["expression"], "4")
        self.assertEqual(ups["in"]["name"], "p_in")                     # "in" is a unit in Fusion
        for p in PARAMS:
            v, u = fusion.parse_expression(ups[p["key"]]["expression"])
            self.assertAlmostEqual(v, p["value"])
            self.assertEqual(u, fusion.fusion_unit(p["unit"]))

    def test_feature_mapping_and_report(self):
        st = {r["feature"]: r["status"] for r in self.rows}
        self.assertEqual(st, {"e1": "native", "f1": "native", "h1": "native", "p1": "native", "code": "not native",
                              "dp": "not mapped"})
        ops = {o["feature"]: o for o in self.fp["ops"]}
        self.assertEqual(ops["e1"]["depth"], "e1_depth")
        self.assertEqual(ops["f1"]["size"], "f1_r")
        self.assertEqual(ops["h1"]["d"], "h1_d")
        self.assertEqual(ops["h1"]["head_d"], "6 mm")                   # not a parameter: a literal with its unit
        self.assertEqual(ops["p1"]["total"], "(p1_a) * (p1_n - 1)")
        self.assertEqual(ops["code"]["op"], "step")
        self.assertIn("NOT NATIVE", ops["code"]["comment"])
        self.assertAlmostEqual(ops["e1"]["sketch"]["regions"][0], 2400 - 78.5, delta=0.2)   # the plate minus the hole
        self.assertEqual(len(ops["e1"]["sketch"]["regions"]), 1)
        rep = fusion.report(self.fp, self.rows)
        self.assertFalse(rep["verified"])
        self.assertEqual(rep["status"], "script not run in Fusion: unverified")
        self.assertEqual(rep["not_native"], ["code"])
        self.assertEqual(rep["not_mapped"], ["dp"])

    def test_a_pattern_of_a_feature_that_is_not_native_is_not_native(self):
        plan = {"steps": [dict(PLAN["steps"][4]), {**PLAN["steps"][3], "of": "code"}]}
        _, rows = fusion.fusion_plan(plan, PARAMS, "steps")
        self.assertEqual([r["status"] for r in rows], ["not native", "not native"])

    def test_runs_against_a_recording_adsk(self):
        mods = fake_adsk()
        saved = {k: sys.modules.get(k) for k in mods}
        sys.modules.update(mods)
        Rec.log = []
        try:
            ns = {"__file__": str(Path(TMP) / "x.py"), "__name__": "fusion_script"}
            exec(compile(self.text, "s.py", "exec"), ns)
            ns["pick_profiles"] = lambda s, areas: Rec("profiles")
            ns["find_edges"] = lambda b, sigs: Rec("edges")
            ns["find_faces"] = lambda b, sigs: Rec("faces")
            ns["find_hole_face"] = lambda b, o, n: Rec("face")
            ns["os"].path.isfile = lambda p: True
            ns["build"](Rec("design"), ns["PLAN"])
            log = list(ns["LOG"])
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v
            import os.path as _p
            import genericpath
            _p.isfile = genericpath.isfile
        names = {e[1] for e in Rec.log if e[0] in ("get", "set") and not e[1].startswith("_")}
        self.assertLessEqual(names - fusion.PY_NAMES, fusion.API_MEMBERS | fusion.API_CLASS_NAMES)
        exprs = [str(a[0]) for e in Rec.log if e[0] == "call" and e[1].endswith("createByString") for a in [e[2]]]
        self.assertFalse([m for m in log if "failed" in m], log)
        for want in ("e1_depth", "f1_r", "h1_d", "p1_n", "(p1_a) * (p1_n - 1)", "8 mm", "90 deg"):
            self.assertIn(want, exprs)
        adds = [e[2] for e in Rec.log if e[0] == "call" and e[1].endswith("userParameters.add")]
        self.assertEqual([a[0] for a in adds], [fusion.param_name(p["key"]) for p in PARAMS])
        sets = {e[2] for e in Rec.log if e[0] == "set" and e[1] == "expression"}
        self.assertIn("e1_w", sets)                                     # the sketch dimension driven by its parameter
        calls = [e[1] for e in Rec.log if e[0] == "call"]
        order = [c.rsplit(".", 2)[-2] for c in calls if c.endswith(".add") and "Features" in c]
        self.assertEqual(order[:4], ["extrudeFeatures", "filletFeatures", "holeFeatures", "circularPatternFeatures"])
        self.assertTrue(any(c.endswith("createSTEPImportOptions") for c in calls))
        self.assertTrue(any("code: not native" in m for m in log))


# ---- with the kernel ------------------------------------------------------------------------------------------

def _kernel_ok():
    try:
        import build123d  # noqa: F401
        return True
    except Exception:
        return False


RECT = {"plane": {"datum": "XY", "offset": 0}, "points": [[0, 0], [60, 0], [60, 40], [0, 40]], "fixed": [0],
        "entities": [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]}, {"k": "line", "p": [2, 3]},
                     {"k": "line", "p": [3, 0]}],
        "constraints": [{"k": "horizontal", "e": [0]}, {"k": "vertical", "e": [1]}, {"k": "horizontal", "e": [2]},
                        {"k": "vertical", "e": [3]}, {"k": "length", "e": [0], "value": 60, "name": "w", "label": "Width"},
                        {"k": "length", "e": [1], "value": 40, "name": "h", "label": "Height"}]}
RING = {"plane": {"datum": "XZ", "offset": 0},
        "points": [[6, 0], [12, 0], [12, 20], [6, 20], [0, 0], [0, 30]], "fixed": [0, 4],
        "entities": [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]}, {"k": "line", "p": [2, 3]},
                     {"k": "line", "p": [3, 0]}, {"k": "line", "p": [4, 5], "construction": True}],
        "constraints": [{"k": "horizontal", "e": [0]}, {"k": "vertical", "e": [1]}, {"k": "horizontal", "e": [2]},
                        {"k": "vertical", "e": [3]}, {"k": "vertical", "e": [4]},
                        {"k": "length", "e": [0], "value": 6, "name": "wall"},
                        {"k": "length", "e": [1], "value": 20, "name": "height"}]}


@unittest.skipUnless(_kernel_ok(), "build123d is not importable")
class WithKernel(unittest.TestCase):
    coverage: dict = {}

    @classmethod
    def setUpClass(cls):
        from form import config
        from form.studio import Studio
        cls.st = Studio(config.load())
        cls.out = Path(TMP) / "fusion"

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()
        print("\nFusion export coverage (" + fusion.UNVERIFIED + "):\n" + json.dumps(cls.coverage, indent=1))

    def add(self, p, kind, picks=None, **o):
        from form import modelling
        pl = modelling.plan(self.st, p, kind, picks or [], **o)
        modelling.commit(self.st, p, pl["ops"], p["head"], planned=pl)
        return self.st.load(p["id"])

    def check(self, name, p):
        r = fusion.export(self.st, p, self.out)
        text = Path(r["script"]).read_text(encoding="utf-8")
        fusion.validate(text)
        self.assertEqual(r["status"], fusion.UNVERIFIED)
        self.assertFalse(r["verified"])
        # golden: every Form feature is a row, every Form parameter a user parameter, nothing dropped
        rev = self.st.rev(p)
        self.assertEqual(sorted(u["name"] for u in r["user_parameters"]),
                         sorted(fusion.param_name(k) for k in rev["values"]))
        for row in r["features"]:
            self.assertIn(row["status"], ("native", "not native", "not mapped"))
            if row["status"] == "not native":
                self.assertTrue(row["why"])
                step = Path(r["folder"]) / "steps"
                self.assertTrue(any(step.glob("*.step")))
        self.coverage[name] = {row["feature"]: f"{row['form']} -> {row['status']}" for row in r["features"]}
        return r, {row["feature"]: row for row in r["features"]}

    def test_plate_with_holes_and_fillets(self):
        from form import modelling
        p = modelling.start_from_sketch(self.st, "Plate", RECT, "extrude", depth=6)
        p = self.add(p, "hole", [{"at": [15, 20, 6]}], standard="clearance", size="M3")
        p = self.add(p, "hole", [{"at": [45, 20, 6]}], standard="clearance", size="M4", style="counterbore")
        p = self.add(p, "fillet", [{"at": [0, 0, 3]}, {"at": [60, 40, 3]}], radius=3)
        r, rows = self.check("plate", p)
        self.assertEqual({k: (v["form"], v["status"]) for k, v in rows.items()},
                         {"extrude_1": ("pad", "native"), "hole_1": ("hole", "native"), "hole_2": ("hole", "native"),
                          "fillet_1": ("fillet", "native")})
        for k in ("extrude_1_w", "extrude_1_h", "extrude_1_depth", "fillet_1_r"):
            self.assertIn(k, r["params_bound"])

    def test_revolved_bushing(self):
        from form import modelling
        p = modelling.start_from_sketch(self.st, "Bushing", RING, "revolve", axis_entity=4, angle=360)
        r, rows = self.check("bushing", p)
        self.assertEqual([(v["form"], v["status"]) for v in rows.values()], [("revolution", "native")])
        self.assertIn("revolve_1_angle", r["params_bound"])

    def test_patterned_bracket(self):
        from form import modelling
        p = modelling.start_from_sketch(self.st, "Bracket", RECT, "extrude", depth=8)
        p = self.add(p, "hole", [{"at": [15, 10, 8]}], standard="clearance", size="M3")
        p = self.add(p, "chamfer", [{"at": [30, 0, 8]}], length=1)
        p = self.add(p, "pattern", of="hole_1", mode="linear", axis="y", count=3, pitch=10)
        r, rows = self.check("bracket", p)
        self.assertEqual(rows["pattern_1"]["status"], "native")
        self.assertEqual(rows["chamfer_1"]["status"], "native")
        self.assertIn("pattern_1_n", r["params_bound"])

    def test_showcase_recipes_golden(self):
        for rid in ("coupon", "storage_box"):
            p = self.st.create(rid, rid, purpose="model")
            r, rows = self.check(rid, p)
            self.assertTrue(rows)
            self.assertEqual(len(r["native"]) + len(r["not_native"]) + len(r["not_mapped"]), len(rows))


if __name__ == "__main__":
    unittest.main()
