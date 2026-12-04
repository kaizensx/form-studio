"""Strength studies beyond forces and pressures (form/fea): moments, remote forces, bearing loads, prescribed
displacements, springs, load cases and the max-principal criterion for brittle materials.

Definitions are checked without the engine. With the FEA engine's Python (form.fea.python()) the textbook cases run
(form/fea/verify.py: T r / J for a shaft in torsion, M c / I for a beam under a moment, the cosine pressure of a pin,
springs in series, a prescribed stretch, Rankine on a brittle shaft, two load cases) and a design's study is solved
through the kernel with load cases, a bearing load and a brittle material.
"""
import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-fea-loads-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP                      # never the owner's data

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import config, fea  # noqa: E402
from form.fea import material, study, tools  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402

ENGINE = fea.python(config.load())
NEEDS_ENGINE = unittest.skipUnless(ENGINE, "the FEA engine is not installed here (set FORM_FEA_PYTHON to its Python)")
NEW_CASES = ("shaft_torsion", "cantilever_moment", "remote_force", "bearing_load", "spring_support",
             "prescribed_displacement", "brittle_torsion", "load_cases")
FIX = [{"type": "fixed", "faces": [[0, 5, 5]]}]
STEEL = {"name": "steel (test)", "E_GPa": 210, "poisson": 0.3, "yield_MPa": 250, "source": "test fixture"}
IRON = {"name": "grey cast iron (test)", "E_GPa": 110, "poisson": 0.26, "uts_MPa": 200, "ucs_MPa": 600, "source": "test fixture"}


def body(**kw):
    return {"kind": "static", "material": STEEL, "fixtures": FIX, **kw}


class Definitions(unittest.TestCase):
    def test_moment_remote_force_and_bearing_are_loads(self):
        d = study.clean(body(loads=[{"type": "moment", "faces": [[100, 5, 5]], "vector": [0, 0, 5000]},
                                    {"type": "remote_force", "at": [100, 5, 5], "vector": [0, 0, -10], "point": [150, 5, 5]},
                                    {"type": "bearing", "faces": [[20, 10, 5]], "magnitude": 500, "direction": [1, 0, 0]}]))
        self.assertEqual([x["type"] for x in d["loads"]], ["moment", "remote_force", "bearing"])
        self.assertEqual(d["loads"][1]["point"], [150.0, 5.0, 5.0])
        self.assertEqual(d["loads"][2]["vector"], [500.0, 0.0, 0.0])

    def test_displacement_and_spring_are_supports(self):
        d = study.clean(body(fixtures=FIX + [{"type": "displacement", "faces": [[100, 5, 5]], "vector": [0.1, None, None]},
                                             {"type": "spring", "faces": [[50, 0, 5]], "stiffness_N_mm": 200}]))
        self.assertEqual(d["fixtures"][1]["vector"], [0.1, None, None])
        self.assertEqual(d["fixtures"][2]["stiffness_N_mm"], 200.0)
        self.assertEqual(d["loads"], [])                 # a prescribed displacement is load enough

    def test_what_is_wrong_is_said_and_nothing_is_dropped(self):
        cases = [
            (body(loads=[{"type": "moment", "faces": [[1, 1, 1]], "vector": [0, 0, 1], "arm": 3}]), "arm"),
            (body(loads=[{"type": "moment", "faces": [[1, 1, 1]], "vector": [0, 0, 0]}]), "zero"),
            (body(loads=[{"type": "remote_force", "faces": [[1, 1, 1]], "vector": [0, 0, 1]}]), "point"),
            (body(loads=[{"type": "bearing", "faces": [[1, 1, 1]], "vector": [1, 0, 0], "axis": [0, 0, 0]}]), "axis"),
            (body(fixtures=[{"type": "displacement", "faces": [[1, 1, 1]], "vector": [None, None, None]}],
                  loads=[]), "holds nothing"),
            (body(fixtures=FIX + [{"type": "spring", "faces": [[1, 1, 1]], "k_N_mm3": 1, "stiffness_N_mm": 1}],
                  loads=[{"type": "force", "faces": [[1, 1, 1]], "vector": [1, 0, 0]}]), "not both"),
            (body(fixtures=FIX + [{"type": "spring", "faces": [[1, 1, 1]], "k_N_mm3": -1}],
                  loads=[{"type": "force", "faces": [[1, 1, 1]], "vector": [1, 0, 0]}]), "negative"),
            (body(loads=[], load_cases=[{"name": "a", "loads": [{"type": "force", "faces": [[1, 1, 1]], "vector": [1, 0, 0]}],
                                         "factor": 2}]), "factor"),
            (body(loads=[], load_cases=[{"name": "a", "loads": []}]), "no loads"),
            (body(loads=[], load_cases=[{"name": "a", "loads": [{"type": "force", "faces": [[1, 1, 1]], "vector": [1, 0, 0]}]},
                                        {"name": "a", "loads": [{"type": "force", "faces": [[1, 1, 1]], "vector": [2, 0, 0]}]}]),
             "Two load cases"),
            (body(loads=[{"type": "force", "faces": [[1, 1, 1]], "vector": [1, 0, 0]}], criterion="tresca"), "criterion"),
            ({**body(loads=[]), "kind": "modal", "criterion": "max_principal"}, "static study"),
            ({**body(loads=[{"type": "force", "faces": [[1, 1, 1]], "vector": [1, 0, 0]}]), "kind": "buckling",
              "fixtures": [{"type": "spring", "faces": [[1, 1, 1]], "k_N_mm3": 1}]}, "rigid supports"),
        ]
        for b, word in cases:
            with self.subTest(word=word), self.assertRaises(StudioError) as cm:
                study.clean(b)
            self.assertIn(word, str(cm.exception) + " " + (cm.exception.hint or ""))

    def test_a_moment_on_a_force_points_to_the_moment_load(self):
        with self.assertRaises(StudioError) as cm:
            study.clean(body(loads=[{"type": "force", "faces": [[1, 1, 1]], "vector": [1, 0, 0], "moment": [0, 0, 1]}]))
        self.assertIn('"type": "moment"', cm.exception.hint)

    def test_load_cases_and_criterion_survive_a_round_trip(self):
        d = study.clean(body(loads=[{"type": "gravity", "g": 2}], criterion="max_principal",
                             load_cases=[{"name": "lift", "loads": [{"type": "force", "faces": [[1, 1, 1]], "vector": [0, 0, 9]}]},
                                         {"loads": [{"type": "moment", "faces": [[1, 1, 1]], "vector": [0, 0, 9]}]}]))
        self.assertEqual([c["name"] for c in d["load_cases"]], ["lift", "case 2"])
        self.assertEqual(d["criterion"], "max_principal")
        again = study.clean(study.as_body(d))
        self.assertEqual(again, d)
        self.assertEqual(len(study._picks(d)), 1 + 1 + 1)  # the support, then each case's load face

    def test_the_tool_arguments_carry_cases_and_criterion(self):
        b, changes = tools.body_of(fixtures=FIX, load_cases=[{"name": "a", "loads": []}], criterion="von_mises")
        self.assertEqual((b["load_cases"], b["criterion"], changes), ([{"name": "a", "loads": []}], "von_mises", {}))
        b, changes = tools.body_of(criterion="max_principal")
        self.assertIsNone(b)
        self.assertEqual(changes, {"criterion": "max_principal"})


class Criterion(unittest.TestCase):
    def test_a_brittle_material_is_judged_by_its_largest_principal_stress(self):
        iron = material.resolve(IRON)
        self.assertTrue(iron["brittle"])
        self.assertIn("cast iron", iron["brittle_why"])
        self.assertEqual(material.criterion(iron)[0], "max_principal")
        self.assertEqual(iron["ucs"], 600.0)
        for name in ("soda-lime glass", "alumina ceramic", "SLA resin (Tough)"):
            self.assertTrue(material.resolve({**IRON, "name": name})["brittle"], name)
        steel = material.resolve(STEEL)
        self.assertFalse(steel["brittle"])
        self.assertEqual(material.criterion(steel)[0], "von_mises")
        self.assertEqual(material.criterion(steel, "max_principal")[0], "max_principal")
        self.assertEqual(material.criterion(iron, "von_mises")[0], "von_mises")
        self.assertFalse(material.resolve({**IRON, "brittle": False})["brittle"])            # said, not guessed
        self.assertTrue(material.resolve({**STEEL, "brittle": True})["brittle"])
        with self.assertRaises(StudioError):
            material.resolve({**STEEL, "brittle": "yes"})
        em = material.engine_material({**iron, "criterion": "max_principal"})
        self.assertEqual((em["criterion"], em["uts"], em["ucs"]), ("max_principal", 200.0, 600.0))


@unittest.skipUnless(ENGINE, "the FEA engine is not installed here (set FORM_FEA_PYTHON to its Python)")
class Verification(unittest.TestCase):
    """The new loads against closed form: run in the engine's Python, as tests/test_fea_verification.py does."""

    @classmethod
    def setUpClass(cls):
        r = subprocess.run([str(ENGINE), "-m", "form.fea.verify", "--json", *NEW_CASES], capture_output=True, text=True,
                           encoding="utf-8", cwd=str(ROOT), env={**os.environ, "PYTHONPATH": str(ROOT)}, timeout=1200)
        cls.proc, cls.rep = r, (json.loads(r.stdout) if r.stdout.strip().startswith("{") else None)

    def test_every_new_case_is_within_its_tolerance(self):
        self.assertIsNotNone(self.rep, self.proc.stderr[-1500:])
        self.assertEqual(tuple(c["case"] for c in self.rep["cases"]), NEW_CASES)
        for c in self.rep["cases"]:
            self.assertTrue(c["converged"], (c["case"], c.get("not_converged_because")))
            for r in c["rows"]:
                with self.subTest(case=c["case"], quantity=r["quantity"]):
                    self.assertTrue(r["pass"], f"expected {r['expected']}, got {r['got']}, error {r['error']:.4f}")


BRACKET = '''
from build123d import Align, Box, Cylinder, Pos, Rot, fillet
from form.recipes.base import Feature, Param, Recipe, Stage

M = (Align.MIN, Align.MIN, Align.MIN)


class Design(Recipe):
    title = "Bracket"
    summary = "An L bracket with a filleted inside corner and three holes."
    params = [Param("t", "Thickness", 6, 3, 12, 0.5, "mm", "form", "body"),
              Param("r", "Fillet", 6, 0, 10, 0.5, "mm", "form", "body")]
    features = [Feature("body", "Body", "structure")]

    def build(self, v):
        t = v["t"]
        s = Box(80, 40, t, align=M) + Box(t, 40, 60, align=M)
        if v["r"] > 0:
            e = [e for e in s.edges() if abs(e.center().X - t) < 1e-6 and abs(e.center().Z - t) < 1e-6]
            s = fillet(e, v["r"])
        s -= Pos(30, 20, 0) * Cylinder(3, 3 * t)
        s -= Pos(62, 20, 0) * Cylinder(3, 3 * t)
        s -= Pos(0, 20, 42) * Rot(0, 90, 0) * Cylinder(3, 3 * t)
        return [Stage("body", s)]
'''


@NEEDS_ENGINE
class OnADesign(unittest.TestCase):
    """A bracket held at its foot holes: two load cases (a bearing load in the upright's hole, a moment on its top),
    then the same in cast iron by the max-principal criterion, and both read together."""

    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = TMP
        cls.st = Studio(config.load())
        cls.p = cls.st.create_design("Bracket", BRACKET, purpose="model")
        base = {"kind": "static", "material": {**STEEL, "E_GPa": 68.9, "poisson": 0.33, "yield_MPa": 276},
                "fixtures": [{"type": "pin", "faces": [[27, 20, 3]]}, {"type": "pin", "faces": [[59, 20, 3]]},
                             {"type": "roller", "faces": [[40, 20, 0]]}],
                "load_cases": [{"name": "pin pull", "loads": [{"type": "bearing", "faces": [[3, 23, 42]], "vector": [0, 0, -400]}]},
                               {"name": "twist", "loads": [{"type": "moment", "faces": [[3, 20, 60]], "vector": [0, 0, 8000]}]}],
                "mesh": {"budget_s": 120}}
        cls.a = study.define(cls.st, cls.st.load(cls.p["id"]), {**base, "name": "aluminium"})
        cls.b = study.define(cls.st, cls.st.load(cls.p["id"]), {**base, "name": "cast iron", "material": IRON})
        cls.res = {}
        for d in (cls.a, cls.b):
            ok = study.run(cls.st, cls.p["id"], d["id"])
            cls.res[d["id"]] = (ok, study.result(cls.st, cls.st.load(cls.p["id"]), d["id"]))

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.shutdown()

    def test_1_each_case_is_solved_and_the_lowest_factor_governs(self):
        ok, r = self.res[self.a["id"]]
        res = r["result"]
        self.assertEqual(r["state"]["state"], "current", res.get("not_converged_because"))
        self.assertTrue(res["converged"], res.get("not_converged_because"))
        self.assertEqual([c["name"] for c in res["load_cases"]], ["pin pull", "twist"])
        low = min(c["safety_factor"]["low"] for c in res["load_cases"])
        self.assertAlmostEqual(res["safety_factor"]["low"], low)
        self.assertEqual(res["safety_factor"]["case"], res["governing_case"]["name"])
        self.assertIn("governs", res["headline"])
        bearing = next(c for c in res["load_cases"] if c["name"] == "pin pull")["loads"][0]
        self.assertAlmostEqual(bearing["resultant_N"][2], -400.0, delta=1.0)
        self.assertGreater(bearing["peak_pressure_MPa"], 0)
        twist = next(c for c in res["load_cases"] if c["name"] == "twist")["loads"][0]
        self.assertAlmostEqual(twist["moment_about_centroid_Nmm"][2], 8000.0, delta=8.0)
        self.assertLess(max(abs(x) for x in twist["resultant_N"]), 1e-6 * 8000)          # a couple: no net force

    def test_2_cast_iron_is_judged_by_the_largest_principal_stress_with_von_mises_beside(self):
        ok, r = self.res[self.b["id"]]
        res = r["result"]
        self.assertEqual(res["materials"]["design"]["criterion"], "max_principal")
        self.assertEqual(res["criterion"]["used"], ["max_principal"])
        side = {c["criterion"]: c for c in res["criterion"]["side_by_side"]}
        self.assertEqual(set(side), {"von_mises", "max_principal"})
        self.assertTrue(side["max_principal"]["governs"])
        if res["converged"]:
            self.assertIn("principal", res["safety_factor"]["against"])

    def test_3_two_studies_read_together_name_the_one_that_governs(self):
        out = tools.read_call(self.st, self.p["id"], [self.a["id"], self.b["id"]])
        self.assertEqual([x["study"] for x in out["studies"]], [self.a["id"], self.b["id"]])
        if out.get("safety_factor"):
            low = min(x["safety_factor"]["low"] for x in out["studies"])
            self.assertAlmostEqual(out["safety_factor"]["low"], low)
            self.assertIn("governs", out["headline"])
        else:
            self.assertIn("No combined factor", out["safety_factor_withheld"])

    def test_4_a_search_reads_both_studies_as_its_constraint(self):
        sids = study.pick_static(self.st.load(self.p["id"]), [self.a["id"], self.b["id"]])
        self.assertEqual(sids, [self.a["id"], self.b["id"]])
        from form.fea import constraint
        from form import optimize
        t0 = time.time()
        out = constraint.solve(self.st, self.st.load(self.p["id"]), sids, {}, [("fea.safety_factor", ">=", 0.01)], optimize.OPS)
        self.assertLess(time.time() - t0, 600)
        if out["ok"]:
            self.assertIn(out["safety_factor"]["study"], sids)
        else:
            self.assertTrue(out["violations"])


if __name__ == "__main__":
    unittest.main()
