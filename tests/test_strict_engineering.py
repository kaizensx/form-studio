"""Strict, honest engineering tools (audit 2026-12-04, package B): a key, value or id the strength studies, costing,
sheet metal and manufacturability do not read is refused and named, never dropped; a changed input re-runs a study;
nothing is priced, bonded or judged as something it is not.

Runs without the FEA engine: the solver is not called; what is checked is what reaches it.
"""
import atexit
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TMP = tempfile.mkdtemp(prefix="form-strict-b-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP                      # never the owner's data

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from form import config  # noqa: E402
from form.costing import clean_options, sheet_material_key  # noqa: E402
from form.costing import rates as rates_mod  # noqa: E402
from form.dfm import rules as dfm_rules  # noqa: E402
from form.fea import constraint, core, material, prep, study, tools  # noqa: E402
from form.recipes.gear_pair import lewis_Y  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402

ALU = {"name": "6061-T6 (test)", "E_GPa": 68.9, "poisson": 0.33, "yield_MPa": 276, "density_kg_m3": 2700,
       "source": "test fixture"}
FIX = [{"type": "fixed", "faces": [[0, 0, 0]]}]
FORCE = [{"type": "force", "faces": [[1, 1, 1]], "vector": [0, 0, -100]}]
BLOCK = '''
from build123d import Box
from form.recipes.base import Feature, Param, Recipe, Stage


class Design(Recipe):
    title = "Block"
    summary = "A block."
    params = [Param("w", "Width", 40, 10, 80, 1, "mm", "form", "body")]
    features = [Feature("body", "Body", "structure")]

    def build(self, v):
        return [Stage("body", Box(v["w"], 20, 10))]
'''


def refused(test, call, *words):
    with test.assertRaises(StudioError) as cm:
        call()
    text = str(cm.exception) + " " + (cm.exception.hint or "")
    for w in words:
        test.assertIn(w, text)
    return cm.exception


class StudyDefinitionsAreStrict(unittest.TestCase):
    def test_a_misspelt_support_type_is_refused_not_made_fixed(self):
        e = refused(self, lambda: study.clean({"fixtures": [{"typ": "roller", "faces": [[0, 0, 0]]}], "loads": FORCE}),
                    "'typ'", "did you mean 'type'")
        self.assertIn("nothing was used", str(e))

    def test_a_moment_on_a_force_is_refused_with_how_to_model_it(self):
        refused(self, lambda: study.clean({"fixtures": FIX, "loads": [{**FORCE[0], "moment": [0, 0, 5000]}]}),
                "'moment'", "couple")

    def test_a_pressure_unit_is_refused_not_read_as_MPa(self):
        refused(self, lambda: study.clean({"fixtures": FIX, "loads": [{"type": "pressure", "faces": [[0, 0, 0]],
                                                                       "value": 2, "unit": "bar"}]}), "'unit'")
        refused(self, lambda: study.clean({"fixtures": FIX, "loads": [{"type": "pressure", "faces": [[0, 0, 0]],
                                                                       "value": 2, "value_MPa": 0.2}]}), "give one")

    def test_unknown_top_level_and_thermal_keys_and_ambiguous_aliases(self):
        refused(self, lambda: study.clean({"fixtures": FIX, "loads": FORCE, "materal": "PLA"}), "'materal'")
        refused(self, lambda: study.clean({"kind": "thermal", "thermal": [{"type": "temperature", "faces": [[0, 0, 0]],
                                                                           "value_C": 80, "units": "F"}]}), "'units'")
        refused(self, lambda: study.clean({"fixtures": [{"faces": [[0, 0, 0]], "at": [1, 1, 1]}], "loads": FORCE}),
                "give one")
        refused(self, lambda: study.clean({"fixtures": FIX, "loads": [{**FORCE[0], "magnitude": 5,
                                                                       "direction": [0, 0, 1]}]}), "not both")
        refused(self, lambda: study.clean({"fixtures": FIX, "loads": [{"type": "gravity", "g": 0}]}), "g = 0")
        refused(self, lambda: study.clean({"fixtures": FIX, "loads": FORCE, "materials": {"lid": None}}), "empty")

    def test_material_values_under_unknown_keys_or_out_of_range_are_refused(self):
        for bad, word in (({**ALU, "yield": 300}, "'yield'"), ({**ALU, "yield_MPa": -5}, "more than zero"),
                          ({**ALU, "E": 70}, "'E'"), ({**ALU, "E_MPa": 70000}, "same value"),
                          ({**ALU, "poisson": 0.6}, "outside"), ({**ALU, "density_kg_m3": "heavy"}, "number")):
            refused(self, lambda: study.clean({"fixtures": FIX, "loads": FORCE, "material": bad}), word)
            refused(self, lambda: material.resolve(bad), word)

    def test_a_given_ultimate_strength_is_the_strength_when_no_yield_is_given(self):
        m = material.resolve({"name": "steel", "E_GPa": 200, "poisson": 0.3, "uts_MPa": 400, "source": "test"})
        self.assertEqual(m["yield"], 400.0)
        self.assertIn("ultimate", m["strength_basis"])
        m = material.resolve({**ALU, "uts_MPa": 310})
        self.assertEqual((m["yield"], m["uts"]), (276.0, 310.0))
        self.assertTrue(any("recorded" in n for n in m["notes"]))

    def test_a_stored_definition_round_trips_through_clean(self):
        body = {"kind": "static", "name": "x", "material": ALU, "mesh": {"h0": 4},
                "fixtures": [{"type": "hold", "faces": [[0, 0, 0]], "directions": [[0, 0, 1]]}],
                "loads": [FORCE[0], {"type": "gravity", "g": -2, "direction": [0, 1, 0]},
                          {"type": "pressure", "faces": [[1, 1, 1]], "value_MPa": 0.5},
                          {"type": "preload", "faces": [[2, 2, 2]], "faces_b": [[3, 3, 3]], "force_N": 900}]}
        d = study.clean(body)
        again = study.clean(study.as_body(d))
        self.assertEqual(again, d)
        self.assertAlmostEqual(again["loads"][1]["vector"][1], -2 * study.G0)


class SingularZones(unittest.TestCase):
    def test_the_headline_says_singular_zones_were_left_out(self):
        r = {"kind": "static", "converged": True, "discretisation_error": {"stress": 0.02}, "peak_von_mises_MPa": 50.0,
             "max_displacement_mm": 0.1, "safety_factor": {"value": 5.5, "low": 5.4},
             "singularities": [{"kind": "corner", "label": "sharp inside corner", "left_out_within_mm": 1.5},
                               {"kind": "fixture", "label": "edge of a fixture", "left_out_within_mm": 1.5}]}
        h = study.headline({}, r)
        self.assertIn("2 singular zones", h)
        self.assertIn("sharp inside corner", h)
        self.assertIn("1.5 mm", h)
        self.assertNotIn("singular", study.headline({}, {**r, "singularities": []}))

    def test_every_node_in_a_singular_zone_is_not_silently_undone(self):
        n = 5
        levels = [{"vm": np.array([10.0, 20.0, 30.0, 40.0, v]), "zones": {"corner": np.zeros(n), "fixture": np.full(n, 9.0),
                                                                          "load": np.full(n, 9.0)}}
                  for v in (50.0, 50.1, 50.2)]
        a = core._assess(levels, 1.0, {"tol_stress": 0.05})
        self.assertTrue(a["all_out"])
        self.assertFalse(a["ok"])
        for lv in levels:                                # one node outside: judged on it, as before
            lv["zones"]["corner"] = np.array([0, 0, 0, 0, 5.0])
        a = core._assess(levels, 1.0, {"tol_stress": 0.05})
        self.assertFalse(a["all_out"])
        self.assertTrue(a["ok"])


class Bonding(unittest.TestCase):
    def test_touching_and_separate_parts_are_told_apart(self):
        from build123d import Box, Pos
        a, b, c = Box(10, 10, 10), Pos(10, 0, 0) * Box(10, 10, 10), Pos(40, 0, 0) * Box(10, 10, 10)
        r = prep.bonding(["a", "b", "c"], [a, b, c])
        self.assertEqual(r["pairs"], [["a", "b"]])
        self.assertEqual(r["apart"], ["c"])
        self.assertEqual(sorted(map(sorted, r["groups"])), [["a", "b"], ["c"]])
        self.assertAlmostEqual(r["gaps_mm"]["b|c"], 20.0, places=3)

    def test_a_part_with_a_gap_and_no_support_is_refused(self):
        prep_ = {"bonding": {"pairs": [["box", "lid"]], "groups": [["box", "lid"], ["pin"]], "apart": ["pin"],
                             "gaps_mm": {}}, "picks": [{"part": "box"}, {"part": "lid"}]}
        d = {"kind": "static", "fixtures": [{"type": "fixed", "faces": [{"at": [0, 0, 0]}]}],
             "loads": [{"type": "force", "faces": [{"at": [1, 1, 1]}], "vector": [0, 0, -1]}]}
        e = refused(self, lambda: study.check_bonding(d, prep_), "pin", "not bonded", "contact is not modelled")
        self.assertEqual(e.extra.get("kind"), "not_bonded")
        note = study.check_bonding({**d, "kind": "modal", "fixtures": []}, {**prep_, "picks": []})
        self.assertIn("box with lid", note["note"])
        self.assertIn("Not bonded to each other", note["note"])
        self.assertIsNone(study.check_bonding(d, {"bonding": None, "picks": []}))


class PartMaterials(unittest.TestCase):
    def test_a_part_id_the_design_does_not_have_is_named(self):
        refused(self, lambda: study.check_part_materials({"body": "PLA"}, []), "one solid", "material=")
        refused(self, lambda: study.check_part_materials({"lidd": "PLA"}, [("box", ""), ("lid", "")]),
                "'lidd'", "did you mean 'lid'", "box, lid")
        study.check_part_materials({"lid": "PLA"}, [("box", ""), ("lid", "")])


class WithStudio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = TMP
        cls.st = Studio(config.load())
        cls.p = cls.st.create_design("Block", BLOCK, purpose="model")

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.shutdown()

    def define(self):
        return study.define(self.st, self.st.load(self.p["id"]), {"kind": "static", "material": ALU, "fixtures": FIX,
                                                                   "loads": FORCE, "mesh": {"h0": 5}})

    def test_inputs_given_with_study_change_it_and_it_runs_again(self):
        d = self.define()
        out = tools.study_call(self.st, self.p["id"], None, d["id"], run=False,
                               changes={"material": "PLA", "mesh": {"levels_max": 4}})
        self.assertEqual(out["study"]["material"], "PLA")
        self.assertEqual(out["study"]["mesh"], {"h0": 5.0, "levels_max": 4})
        self.assertEqual(out["study"]["loads"], study.get(self.st.load(self.p["id"]), d["id"])["loads"])
        self.assertNotEqual(study.key(self.st, self.st.load(self.p["id"]), d),
                            study.key(self.st, self.st.load(self.p["id"]), out["study"]))
        refused(self, lambda: tools.study_call(self.st, self.p["id"], None, "", changes={"material": "PLA"}),
                "nothing was used", "study=")
        refused(self, lambda: tools.study_call(self.st, self.p["id"], None, d["id"], remove=True,
                                               changes={"material": "PLA"}), "remove=True")
        study.remove(self.st, self.st.load(self.p["id"]), d["id"])

    def test_the_tool_arguments_split_into_a_definition_or_changes(self):
        body, changes = tools.body_of(material="PLA", mesh={"h0": 3})
        self.assertIsNone(body)
        self.assertEqual(changes, {"material": "PLA", "mesh": {"h0": 3}})
        body, changes = tools.body_of(fixtures=FIX, loads=FORCE, material="PLA")
        self.assertEqual((body["kind"], body["material"], changes), ("static", "PLA", {}))
        self.assertNotIn("reference_C", body)

    def test_materials_for_a_one_solid_design_is_refused_at_define(self):
        refused(self, lambda: study.define(self.st, self.st.load(self.p["id"]),
                                           {"fixtures": FIX, "loads": FORCE, "materials": {"body": ALU}}), "one solid")

    def test_print_strength_inputs_without_a_study_are_refused(self):
        from form.printphys import layers
        refused(self, lambda: layers.study_call(self.st, self.p["id"], "", None, changes={"material": "PLA"}),
                "nothing was used")

    def test_a_search_solve_gets_the_study_budget(self):
        d = self.define()
        self.assertEqual(constraint.per_solve_s(self.st.load(self.p["id"]), d["id"]), constraint.PER_SOLVE_S)
        d2 = study.define(self.st, self.st.load(self.p["id"]), {"kind": "static", "material": ALU, "fixtures": FIX,
                                                                 "loads": FORCE, "mesh": {"budget_s": 120}})
        self.assertEqual(constraint.per_solve_s(self.st.load(self.p["id"]), d2["id"]), 120.0)
        for x in (d, d2):
            study.remove(self.st, self.st.load(self.p["id"]), x["id"])


class Costing(unittest.TestCase):
    def test_options_are_per_process_and_every_key_is_read(self):
        refused(self, lambda: clean_options({"resin": "PC"}), "not a process", "\"injection\"")
        refused(self, lambda: clean_options({"cnc": {"tool_diameter": 6}}), "'tool_diameter'")
        refused(self, lambda: clean_options({"injection": {"cavities": 0}}), "whole number")
        refused(self, lambda: clean_options({"injection": {"cavities": 1.5}}), "whole number")
        refused(self, lambda: clean_options({"fdm": {"infill": 20}}), "'infill'")
        self.assertEqual(clean_options({"moulding": {"resin": "PC", "cavities": 2}}),
                         {"injection": {"resin": "PC", "cavities": 2}})

    def test_rates_for_one_call_must_be_ids_a_model_reads(self):
        ids = rates_mod.table()["rates_by_id"]
        refused(self, lambda: rates_mod.check_overrides({"labor": 40}, ids), "'labor'", "labour")
        refused(self, lambda: rates_mod.check_overrides({"labour": "cheap"}, ids), "not a number")
        refused(self, lambda: rates_mod.check_overrides({"labour": -1}, ids), "not a number")
        self.assertEqual(rates_mod.check_overrides({"labour": 40, "fdm.material.PETG": 25}, ids),
                         {"labour": 40, "fdm.material.PETG": 25})
        r = rates_mod.Rates(None, overrides={"labour": 40})
        self.assertEqual(r.get("labour")["value"], 40.0)

    def test_sheet_is_priced_by_its_own_metal_or_not_at_all(self):
        self.assertEqual(sheet_material_key("AL-5052"), "aluminium")
        self.assertEqual(sheet_material_key("STEEL"), "steel")
        self.assertEqual(sheet_material_key("STAINLESS"), "STAINLESS")
        self.assertIsNone(sheet_material_key(None))
        r = rates_mod.Rates(None)
        self.assertIsNone(r.material("sheet.material.", "STAINLESS")["value"])
        self.assertIsNone(r.material("sheet.material.", None)["value"])


class Gears(unittest.TestCase):
    def test_the_lewis_form_factor_is_the_module_form(self):
        self.assertAlmostEqual(lewis_Y(20), 0.322)
        self.assertAlmostEqual(lewis_Y(12), 0.245)
        self.assertAlmostEqual(lewis_Y(23), 0.334)
        self.assertAlmostEqual(lewis_Y(10), np.pi * (0.154 - 0.0912), places=6)
        self.assertGreater(lewis_Y(5000), lewis_Y(400))


class Sheet(unittest.TestCase):
    def test_bend_order_options_and_punch_are_strict(self):
        from form import sheet
        from form.sheet import brake
        refused(self, lambda: sheet.bend_order(None, {}, {"punch": "knife"}), "'knife'", "gooseneck")
        refused(self, lambda: sheet.bend_order(None, {}, {"die": 12}), "'die'", "die_v")
        refused(self, lambda: sheet.bend_order(None, {}, {"die_v": -3}), "more than zero")
        with self.assertRaises(ValueError):
            brake.punch_polygon("knife")

    def test_an_unproven_flat_pattern_writes_no_dxf(self):
        from form import sheet
        st = mock.Mock()
        st.dir.return_value = Path(TMP) / "proj"
        res = {"ok": False, "entities": [{"type": "line"}], "bends": [], "key": "k1",
               "reasons": [{"why": "The flat pattern overlaps itself"}], "verify": {"max_mm": 0.5}}
        with mock.patch.object(sheet, "unfolded", return_value=dict(res)), \
                mock.patch.object(sheet, "render_flat") as rf, \
                mock.patch("form.sheet.dxf.write") as w:
            out = sheet.flat_pattern(st, {"id": "proj", "name": "x"})
        w.assert_not_called()
        self.assertIsNone(out["dxf"])
        self.assertIn("overlaps itself", out["dxf_withheld"])
        self.assertIn("NOT PROVEN", rf.call_args.kwargs["title"])


class Manufacturability(unittest.TestCase):
    def test_overrides_name_rules_of_the_process_and_give_a_limit(self):
        refused(self, lambda: dfm_rules.check_overrides("cnc", {"cnc.walls": {"fail": 1}}), "'cnc.walls'",
                "did you mean 'cnc.wall'")
        refused(self, lambda: dfm_rules.check_overrides("cnc", {"cnc.wall": {"min": 1}}), "'min'")
        refused(self, lambda: dfm_rules.check_overrides("cnc", {"cnc.wall": {}}), "no limit")
        refused(self, lambda: dfm_rules.check_overrides("cnc", {"cnc.wall": {"fail": "thin"}}), "number")
        self.assertEqual(dfm_rules.check_overrides("cnc", {"cnc.wall": {"fail": 1}}), {"cnc.wall": {"fail": 1}})
        refused(self, lambda: dfm_rules.evaluate("cnc", {"measures": {}}, {"overrides": {"nope": {"fail": 1}}}), "'nope'")


if __name__ == "__main__":
    unittest.main()
