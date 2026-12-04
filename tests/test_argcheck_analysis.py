"""The entry checks of the analysis tools (form/argcheck/analysis.py): the calls each tool's description documents
pass, a key, choice or number a tool does not read is refused naming it, and the lists kept here for a reader that
holds its own inline agree with that reader."""
import inspect
import os
import re
import sys
import unittest
from pathlib import Path

os.environ.setdefault("FORM_STATS_ENDPOINT", "off")
os.environ.setdefault("FORM_NO_STATS_THREAD", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import argcheck  # noqa: E402
from form.studio import StudioError  # noqa: E402

BOGUS = "zz_bogus_key"
F = [[0, 0, 0]]

GOOD = {
    "strength_study": [
        {"fixtures": [{"type": "fixed", "faces": F}], "loads": [{"type": "force", "faces": F, "vector": [0, 0, -100]}],
         "material": "AL-6061"},
        {"fixtures": [{"faces": F}, {"type": "hold", "faces": F, "directions": [[0, 0, 1]]}],
         "loads": [{"type": "force", "at": [1, 2, 3], "magnitude": 50, "direction": [0, 0, -1]},
                   {"type": "pressure", "faces": F, "value_MPa": 0.2},
                   {"type": "preload", "faces": F, "faces_b": [[0, 0, 5]], "force_N": 1000},
                   {"type": "gravity", "g": 1, "direction": [0, 0, -1]}],
         "material": {"key": "PLA", "poisson": 0.35, "source": "a paper"}, "mesh": {"h0": 2, "tol_stress": 0.05}},
        {"kind": "thermal", "thermal": [{"type": "temperature", "faces": F, "value_C": 80},
                                        {"type": "convection", "faces": F, "h_W_m2K": 10, "ambient_C": 20},
                                        {"type": "heat", "faces": F, "value_W": 5},
                                        {"type": "heat_flux", "faces": F, "value_W_m2": 2000}]},
        {"study": "s1", "material": {"name": "S355", "E_GPa": 200, "poisson": 0.29, "yield_MPa": 355,
                                     "density_kg_m3": 7850, "source": "EN 10025-2"}, "mesh": {"levels_max": 5}},
        {"fixtures": [{"faces": F}], "loads": [{"type": "force", "faces": F, "vector": [1, 0, 0]}],
         "materials": {"lid": "PLA", "base": {"key": "AL-6061"}}},
    ],
    "print_strength": [
        {"study": "s1"},
        {"fixtures": [{"type": "fixed", "faces": F}], "loads": [{"type": "force", "faces": F, "vector": [0, 0, -5]}],
         "material": {"key": "PETG", "poisson": 0.38, "source": "a paper"},
         "assume": {"poisson_z": 0.3, "G_z_MPa": 900, "uts_z_MPa": 20, "source": "a test"}, "mesh": {"h0": 1.5}},
    ],
    "optimize": [{"vary": [{"key": "arm_t", "min": 4, "max": 20}], "objective": {"minimize": "solid_mass_g"}},
                 {"vary": [{"key": "wall"}]}],
    "inverse_design": [
        {"minimize": ["mass_g"], "require": ["fea.safety_factor >= 3"], "vary": [{"key": "t", "min": 3, "max": 10}],
         "budget": {"solves": 24, "seconds": 900, "evaluations": 40}},
        {"minimize": ["cost"], "rates": {"per_kg": 25, "currency": "EUR"}, "vary": ["t"]},
        {"minimize": ["cost.per_part"], "costing": {"process": "auto", "quantity": 1000, "shop": ""}},
        {"minimize": ["cost.per_part"], "costing": {"process": "cnc", "options": {"cnc": {"tool_d": 6}}}},
        {"save_point": 2, "name": "light"},
        {},
    ],
    "estimate_cost": [
        {"price_per_kg": 25, "copies": 2},
        {"process": "injection", "quantities": [1, 10, 100], "options": {"injection": {"resin": "PC", "cavities": 2}},
         "rates": {"labour": 45, "fdm.material.PLA": 20}},
        {"process": "sheet_metal", "options": {"sheet_metal": {"sheet": {"k": 0.4}}}},
        {"quantities": "1, 100, 1000"},
    ],
    "cost_compare": [{}, {"processes": ["fdm", "cnc", "injection", "moulding"], "quantities": [1, 1000],
                          "rates": {"labour": 40}}],
    "cost_rates": [{}, {"action": "list", "shop": "mine"},
                   {"action": "set", "shop": "mine", "rates": {"labour": 40, "cnc.machine_per_h": None},
                    "fx": {"USD": 1.1, "gbp": 0.85}, "part_prices": {"ISO 4762 M3x10": 0.12,
                                                                    "6201-2Z": {"price": 2.5, "currency": "EUR"}}},
                   {"action": "delete", "shop": "mine"}],
    "manufacturability": [
        {"process": "cnc", "options": {"tool_d": 6, "material": "metal", "axes": 3, "flute_l": 20}},
        {"process": "injection", "options": {"resin": "pc", "pull": "auto", "cavities": 2, "textured": True}},
        {"process": "fdm", "options": {"up": [0, 0, 1], "machine": [256, 256, 256]}},
        {"process": "lpbf", "options": {"alloy": "AlSi10Mg"}},
        {"process": "sheet_metal", "options": {"material": "al_5052_h32", "k": 0.4, "method": "table"}},
        {"options": {"tool_d": 6, "overrides": {"cnc_wall": {"fail": 1.0}}}},
        {"process": "moulding"},
    ],
    "apply_fix": [{"process": "cnc", "options": {"tool_d": 6}}, {"fix": "draft"}],
    "flat_pattern": [{}, {"kind": "flat", "options": {"k": 0.4, "method": "din6935", "forming": "air", "label": "A1"}},
                     {"kind": "profile", "kerf": 0.2}],
    "bend_order": [{}, {"options": {"punch": "straight", "die_v": 8, "k": 0.44, "material": "steel_mild"}}],
    "cut_file_check": [{"path": "part.dxf", "process": "waterjet", "options": {"t": 1.5, "units": "in", "tol": 0.01}},
                       {"project": "p", "options": {"t": 2, "kerf": 0.2, "k": 0.4}}, {"path": "a.dxf"}],
    "tolerance_stack": [
        {"a": {"at": [0, 0, 0], "part": "base", "frame": "assembled"}, "b": {"face": 3},
         "tolerances": {"wall": 0.1, "base:len": [-0.1, 0.2], "pin_d": {"lower": -0.05, "upper": 0.0}},
         "dist": {"wall": "uniform", "float:a/b": "normal"}, "spec": [0.3, None]},
        {"a": {"at": [0, 0, 0]}, "b": {"at": [0, 0, 5]}, "t_min": -20, "t_max": 60, "alpha": {"base": 2.3e-5, "*": 7e-5}},
        {"stack": "s1"},
    ],
    "drawing": [
        {"spec": {"datums": [{"letter": "A", "at": {"feature": "base", "normal": [0, 0, -1]}}],
                  "gdt": [{"type": "position", "value": 0.1, "datums": ["A", "BM"], "diameter": True, "modifier": "M",
                           "at": {"feature": "holes", "cylinder": True, "d": 6}}],
                  "fits": [{"class": "H7", "at": {"param": "bore_d"}}],
                  "surface": [{"ra": 1.6, "process": "removal", "lay": "=", "at": {"face": 3}}],
                  "tolerances": [{"param": "len", "tol": 0.1}, {"dim": "d3", "tol": [-0.1, 0.0], "id": "t2"}],
                  "general": "m", "geometric": "K", "holes": "chain", "notes": ["Break edges"], "sheet": "A3",
                  "projection": "first", "scale": "1:2", "units": "mm", "standard": "iso", "section": False}},
        {"kind": "assembly", "spec": {"sheet": "A2", "projection": "third"}},
        {"sheet": "A4"},
    ],
    "check_drawing": [{"source": "d.pdf"}, {"source": "d.png", "rows": [{"text": "Ø8 H7", "box": [0.1, 0.2, 0.3, 0.4],
                                                                          "page": 1, "unsure": False}]}],
    "compare_drawing": [{"rows": [{"text": "Ø8 H7"}, {"text": "2x Ø6.6"}, {"text": "45"}]}],
    "motion_study": [
        {"drivers": [{"joint": "crank", "from": 0, "to": 360}],
         "traces": [{"part": "coupler", "at": [10, 0, 0], "label": "coupler point"}]},
        {"drivers": [{"joint": "a", "keys": [[0, 0], [1, 90]]}, {"joint": "b", "speed": 90, "start": 0},
                     {"joint": "c", "sine": {"amplitude": 10, "center": 0, "period_s": 1, "phase_deg": 0}},
                     {"joint": "d", "dof": 1, "from": 0, "to": 5}], "hold": {"e": 15}},
        {},
    ],
    "robot_files": [{}, {"collision": "hull", "limits": {"j1": {"effort": 2, "velocity": 3, "damping": 0.1,
                                                               "friction": 0}}}],
    "linkage_synthesis": [
        {}, {"mode": "motion", "poses": [{"at": [0, 0], "angle": 0}, {"at": [30, 20], "deg": 20},
                                         {"at": [60, 15], "angle": 45, "deg": 45}]},
        {"mode": "function", "pairs": [[40, 70], [60, 85], [85, 110]]},
    ],
    "board_import": [{"file": "b.kicad_pcb"},
                     {"file": "b.kicad_pcb", "heights": {"C1": 10.5}, "connectors": {"J2": {"side": "+x", "plug": [12, 6]},
                                                                                     "J3": {"side": "up"}},
                      "faces": {"D3": {"looks": "+y"}, "U4": {"kind": "led"}, "D4": {"looks": "none"}}}],
}

BAD = {   # (tool, args, what the refusal must name)
    "strength_study": [
        ({"fixtures": [{"type": "fixed", "faces": F, BOGUS: 1}]}, BOGUS),
        ({"fixtures": [{"type": "glued", "faces": F}]}, "glued"),
        ({"loads": [{"faces": F, "vector": [0, 0, 1], BOGUS: 1}]}, BOGUS),
        ({"loads": [{"type": "pressure", "faces": F, "vector": [0, 0, 1]}]}, "vector"),     # a force's key on a pressure
        ({"thermal": [{"type": "temperature", "faces": F, "h_W_m2K": 3}]}, "h_W_m2K"),
        ({"material": {"key": "PLA", "E": 3}}, "'E'"),
        ({"mesh": {"h0": 2, "tol": 0.1}}, "'tol'"),
        ({"mesh": {"h0": 0}}, "h0"),
        ({"materials": {"lid": {"key": "PLA", BOGUS: 1}}}, BOGUS),
    ],
    "print_strength": [({"assume": {"poisson_z": 0.3, "E_z": 2}}, "E_z"), ({"assume": {"G_z_MPa": "high"}}, "G_z_MPa")],
    "optimize": [({"vary": [{"key": "t", "lo": 1}]}, "'lo'"), ({"vary": [{"min": 1}]}, "'key'")],
    "inverse_design": [
        ({"minimize": ["mass_g"], "budget": {"solve": 3}}, "'solve'"),
        ({"minimize": ["cost"], "rates": {"per_kilo": 3}}, "per_kilo"),
        ({"minimize": ["cost.per_part"], "costing": {"process": "injection"}}, "injection"),
        ({"minimize": ["cost.per_part"], "costing": {"qty": 3}}, "'qty'"),
        ({"minimize": ["mass_g"], "vary": [{"key": "t", "step": 1}]}, "'step'"),
        ({"budget": {"solves": 10}}, "budget"),                    # no search: dropped
    ],
    "estimate_cost": [
        ({"process": "fdm", "quantities": [1, "ten"]}, "ten"),
        ({"process": "fdm", "quantities": [2.5]}, "2.5"),
        ({"process": "injection", "options": {"resin": "PC"}}, "resin"),       # flat, not per process
        ({"process": "injection", "options": {"injection": {"resins": "PC"}}}, "resins"),
        ({"process": "fdm", "rates": {"labor": 30}}, "labor"),
        ({"process": "laser cutting"}, "laser cutting"),
        ({"rates": {"labour": 30}}, "rates"),                       # no process: the slice's cost reads no rate
    ],
    "cost_compare": [({"processes": ["fdm", "3d printing"]}, "3d printing")],
    "cost_rates": [({"rates": {"labour": 4}}, "rates"), ({"action": "set", "rates": {"labor": 4}}, "labor"),
                   ({"action": "set", "fx": {"XYZ": 1.2}}, "XYZ"), ({"action": "remove"}, "remove"),
                   ({"action": "set", "part_prices": {"M3": {"price": 1, "vat": 0.2}}}, "vat")],
    "manufacturability": [({"process": "cnc", "options": {"tool_d": 6, "resin": "pc"}}, "resin"),
                          ({"options": {"tool_diameter": 6}}, "tool_diameter"),
                          ({"process": "fdm", "options": {"alloy": "x"}}, "alloy")],
    "apply_fix": [({"process": "injection", "options": {"tool_d": 6}}, "tool_d")],
    "flat_pattern": [({"options": {"kfactor": 0.4}}, "kfactor"), ({"kind": "unfold"}, "unfold")],
    "bend_order": [({"options": {"punch": "round"}}, "round"), ({"options": {"die_v": -1}}, "die_v"),
                   ({"options": {"die": 8}}, "'die'")],
    "cut_file_check": [({"path": "a.dxf", "options": {"kerf": 0.2}}, "kerf"), ({"process": "plasma2"}, "plasma2")],
    "tolerance_stack": [
        ({"a": {"point": [0, 0, 0]}}, "point"), ({"b": {"at": [0, 0, 0], "frame": "world"}}, "world"),
        ({"tolerances": {"wall": "tight"}}, "wall"), ({"tolerances": {"wall": {"lower": -1, "upper": 1, "dist": 3}}}, "dist"),
        ({"dist": {"wall": "gauss"}}, "gauss"), ({"spec": ["low", 1]}, "low"),
        ({"alpha": {"base": 2e-5}}, "base"),                        # no temperature span: dropped
    ],
    "drawing": [({"spec": {"datum": []}}, "'datum'"), ({"spec": {"gdt": [{"type": "flatness", "tol": 0.1}]}}, "'tol'"),
                ({"spec": {"fits": [{"class": "H7", "at": {"feature": "a", "dia": 6}}]}}, "dia"),
                ({"spec": {"general": "fine"}}, "fine"), ({"kind": "assembly", "spec": {"gdt": []}}, "gdt"),
                ({"spec": {"sheet": "A7"}}, "A7"), ({"kind": "parts"}, "parts")],
    "check_drawing": [({"rows": [{"text": "8", "confidence": 0.5}]}, "confidence")],
    "compare_drawing": [({"rows": [{"txt": "8"}]}, "txt"), ({"rows": ["8"]}, "rows[0]")],
    "motion_study": [({"drivers": [{"joint": "a", "from": 0, "end": 9}]}, "'end'"),
                     ({"drivers": [{"joint": "a", "sine": {"amp": 1}}]}, "amp"),
                     ({"drivers": [{"joint": "a", "from": 0, "speed": 3}]}, "speed"),
                     ({"traces": [{"part": "a", "point": [0, 0, 0]}]}, "point"), ({"hold": [1]}, "hold")],
    "robot_files": [({"limits": {"j1": {"torque": 2}}}, "torque"), ({"limits": {"j1": {"effort": -2}}}, "effort"),
                    ({"collision": "mesh"}, "mesh")],
    "linkage_synthesis": [({"mode": "motion", "poses": [{"at": [0, 0], "rot": 3}]}, "rot"),
                          ({"mode": "path", "poses": [{"at": [0, 0]}]}, "poses")],
    "board_import": [({"connectors": {"J2": {"side": "left"}}}, "left"), ({"connectors": {"J2": {"edge": "+x"}}}, "edge"),
                     ({"faces": {"D3": {"looks": "down"}}}, "down"), ({"faces": {"D3": {"kind": "lamp"}}}, "lamp"),
                     ({"heights": {"C1": "tall"}}, "tall"), ({"connectors": {"J2": {"plug": [12]}}}, "plug")],
}


def refusal(tool: str, args: dict) -> str | None:
    try:
        argcheck.run(tool, args)
    except StudioError as e:
        return f"{e} {getattr(e, 'hint', '')}"
    return None


class EntryChecks(unittest.TestCase):
    def test_documented_calls_pass(self):
        for tool, calls in GOOD.items():
            for args in calls:
                with self.subTest(tool=tool, args=args):
                    self.assertIsNone(refusal(tool, args))

    def test_unknown_keys_choices_and_numbers_are_refused_by_name(self):
        for tool, cases in BAD.items():
            for args, named in cases:
                with self.subTest(tool=tool, args=args):
                    text = refusal(tool, args)
                    self.assertIsNotNone(text, f"{tool}({args}) was not refused")
                    self.assertIn(named, text)

    def test_every_tool_has_a_check(self):
        argcheck._load()
        for tool in GOOD:
            self.assertIn(tool, argcheck.CHECKS)


class ReadersAgree(unittest.TestCase):
    """Lists kept beside a reader that holds its own inline (form/inverse is not edited here)."""

    def test_inverse_design_lists(self):
        from form.argcheck import analysis
        from form.inverse import design
        src = inspect.getsource(design.clean)
        self.assertEqual(set(re.findall(r'\bb\.get\("(\w+)"', src)), set(analysis.INVERSE_BUDGET_KEYS))
        rates = inspect.getsource(design._rates)
        self.assertEqual(set(re.findall(r'rates(?:\.get\(|\[)"(\w+)"', rates)), set(analysis.INVERSE_RATES_KEYS))
        for k in analysis.INVERSE_COSTING_KEYS:          # every key the check accepts, the reader reads
            try:
                design._costing(None, {k: None})
            except Exception as e:                       # noqa: BLE001 - st is None: only the key check matters
                self.assertNotIn("Unknown costing field", str(e))
        with self.assertRaises(Exception) as cm:
            design._costing(None, {BOGUS: 1})
        self.assertIn(BOGUS, str(cm.exception))
        from form.optimize import VARY_KEYS
        vary = src[src.index("for ax in vary"):]
        self.assertEqual({"key", "min", "max"}, set(VARY_KEYS))
        self.assertTrue(all(f'"{k}"' in vary for k in VARY_KEYS))

    def test_dfm_option_keys_come_from_the_rule_tables(self):
        from form import dfm
        from form.dfm import rules
        for p in rules.processes():
            keys = set(dfm.option_keys(p))
            self.assertIn("overrides", keys)
            self.assertTrue(set(rules.table(p)["process"].get("options") or []) <= keys)
        self.assertTrue({"tool_d", "axes", "material", "rotary_axis"} <= set(dfm.option_keys("cnc")))
        self.assertTrue({"k", "method", "forming", "label"} <= set(dfm.option_keys("sheet_metal")))
        with self.assertRaises(StudioError):
            dfm.options_for(None, {}, "cnc", {"tool_d": 6, BOGUS: 1})


class ToolsReadStrictly(unittest.TestCase):
    """What only the design or the board knows, refused by the tool's own reading (no kernel needed here)."""

    def test_stack_alpha_names_parts(self):
        from form import stack
        stack._check_alpha({"base": 1e-5, "*": 2e-5}, {"parts": [{"id": "base"}, {"id": "lid"}]})
        with self.assertRaises(stack.StackError) as cm:
            stack._check_alpha({BOGUS: 1e-5}, {"parts": [{"id": "base"}]})
        self.assertIn(BOGUS, str(cm.exception))

    def test_motion_hold_names_joints(self):
        from form import motion
        view = {"assembly": {"joints": [{"id": "crank", "kind": "hinge"}, {"id": "glue", "kind": "fixed"}]}}
        motion.check_hold({"crank": 10}, view)
        for bad in ({BOGUS: 1}, {"glue": 1}):
            with self.assertRaises(StudioError) as cm:
                motion.check_hold(bad, view)
            self.assertIn(next(iter(bad)), str(cm.exception))
        with self.assertRaises(StudioError):
            motion.check_hold({"crank": 1}, {})               # one part: no joint to hold

    def test_motion_traces_and_sine(self):
        from form import motion
        with self.assertRaises(motion.MotionError) as cm:
            motion._check_driver({"joint": "a", "sine": {"amplitude": 1, BOGUS: 2}})
        self.assertIn(BOGUS, str(cm.exception))

    def test_board_references(self):
        from form.board import api
        board = {"components": [{"ref": "C1"}, {"ref": "J2"}]}
        api.check_refs(board, {"C1": 3}, {"J2": {"side": "+x"}}, None)
        for kw in ({"heights": {BOGUS: 1}}, {"connectors": {BOGUS: {}}}, {"faces": {BOGUS: {}}}):
            with self.assertRaises(StudioError) as cm:
                api.check_refs(board, kw.get("heights"), kw.get("connectors"), kw.get("faces"))
            self.assertIn(BOGUS, str(cm.exception))

    def test_drawing_rows_and_stack_tolerance_objects(self):
        from form import stack
        from form.drawing import check
        self.assertEqual(check.rows_from_agent([{"text": "8", "page": 2}])[0]["page"], 2)
        with self.assertRaises(StudioError):
            check.rows_from_agent([{"text": "8", BOGUS: 1}])
        self.assertEqual(stack._given({"lower": -1, "upper": 2}, "mm"), (-1.0, 2.0))
        with self.assertRaises(StudioError):
            stack._given({"lower": -1, "upper": 2, BOGUS: 0}, "mm")

    def test_cut_check_and_quantities(self):
        from form import costing, sheet
        self.assertEqual(costing.clean_quantities(["1", 10, 100.0]), [1, 10, 100])
        self.assertNotIn("kerf", sheet.cut_check_keys(True))
        self.assertIn("kerf", sheet.cut_check_keys(False))
        with self.assertRaises(StudioError) as cm:
            sheet.cut_check("nowhere.dxf", "cut_laser", {BOGUS: 1})
        self.assertIn(BOGUS, str(cm.exception))


if __name__ == "__main__":
    unittest.main()
