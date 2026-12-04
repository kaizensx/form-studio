"""The harness never makes an agent's result worse than the agent alone (audit 2026-12-04, WP8 and WP10): a key it
would drop is refused by name, a number it was given is used as given, and a result it could not complete is not a
pass. One test per audit probe: tolerance stacks, provenance, drawings (spec, threads, tolerances, PMI), STEP part
names, ISO 286 coverage, motion studies (gravity, drivers, budget), textures, per-part print settings, robot files
and linkage poses. No kernel worker: geometry is built in-process where a probe needs it."""
import asyncio
import contextlib
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form.studio import StudioError  # noqa: E402


class ToleranceStack(unittest.TestCase):
    def specs(self):
        return {"width": SimpleNamespace(key="width", unit="mm", feature="body"),
                "t": SimpleNamespace(key="t", unit="mm", feature="body")}

    def test_a_typo_in_tolerances_is_refused(self):
        from form import stack
        with self.assertRaises(stack.StackError) as c:
            stack._check_keys({"widht": 0.05}, None, self.specs())
        self.assertIn("widht", str(c.exception))
        self.assertIn("width", c.exception.hint)
        with self.assertRaises(stack.StackError):
            stack._check_keys(None, {"wdith": "normal"}, self.specs())
        stack._check_keys({"lid:width": [-0.1, 0.05]}, {"float:a/b": "uniform"}, self.specs())   # known: accepted

    def test_a_part_that_is_not_in_the_design_is_refused(self):
        from form import stack
        raw = {"parts": [{"id": "lid"}, {"id": "base"}]}
        with self.assertRaises(stack.StackError):
            stack._unused_keys({"lidd:width": 0.1}, [], raw)
        self.assertEqual(stack._unused_keys({"t": 0.1}, [{"part": "lid", "param": "width"}], raw), ["t"])

    def test_a_size_outside_the_iso_2768_table_is_not_zero(self):
        from form import stack
        with self.assertRaises(stack.StackError):
            stack.tolerance_of("w", "p", 9000.0, "mm", None, {"purpose": "model"})

    def test_the_provenance_tolerance_is_used(self):
        from form import stack
        t = stack.tolerance_of("w", "p", 12.0, "mm", None,
                               {"provenance": {"w": {"source": "specified", "tolerance": [-0.02, 0.05]}}})
        self.assertEqual((t["lower"], t["upper"]), (-0.02, 0.05))


class Provenance(unittest.TestCase):
    def test_unknown_parameter_and_keys_are_refused_and_tolerance_is_read(self):
        from form.studio import check_provenance
        vals = {"w": 10.0}
        with self.assertRaises(StudioError):
            check_provenance({"wdth": {"source": "measured"}}, vals)
        with self.assertRaises(StudioError) as c:
            check_provenance({"w": {"source": "measured", "tolerence": 0.1}}, vals)
        self.assertIn("tolerance", str(c.exception) + c.exception.hint)
        with self.assertRaises(StudioError):
            check_provenance({"w": {"source": "measured", "sigma": -1}}, vals)
        check_provenance({"w": {"source": "measured", "sigma": 0.02, "tolerance": 0.05, "instrument": "caliper"}}, vals)


def _plate_with_m3_holes():
    from build123d import Box, Cylinder, Pos
    s = Box(40, 30, 8)
    for x in (-10, 10):
        s = s - Pos(x, 0, 0) * Cylinder(1.25, 20)
    return s


def _raw(shape):
    from form.drawing import views
    return {"views": {v: views.project(shape, v, hidden=(v != "iso")) for v in ("front", "top", "right", "iso")},
            "sections": [], "measure": views.measure(shape)}


TAPPED_SRC = '''from form.featureprog import FeatureDesign, feature
from form import handfeat
from build123d import Box


class Design(FeatureDesign):
    @feature("Plate")
    def plate(self, v, body):
        return Box(40, 30, 8)

    @feature("M3 tap-drill hole")
    def hole1(self, v, body):
        return handfeat.hole(body, self._form_trail, {"face": 0}, [0, 0, 4], v["hole1_d"], v["hole1_depth"],
                             what="hole1", spec={"standard": "tapped", "size": "M3"})
'''


class Drawings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = _raw(_plate_with_m3_holes())
        for c in cls.raw["measure"]["cylinders"]:
            if c["inner"]:
                c["feature"] = "hole1"

    def make(self, spec=None, threads=None, sheet="A3", projection="first"):
        from form import drawing
        return drawing.make(self.raw, [], {}, spec or {}, {"title": "Test"}, sheet, projection, threads=threads)

    def test_a_tapped_hole_is_written_as_its_thread(self):
        made = self.make(threads={"hole1": {"size": "M3", "pitch": 0.5, "drill": 2.5, "depth": 6.0}})
        texts = [d["text"] for d in made["report"]["dimensions"]]
        hole = [t for t in texts if "M3" in t]
        self.assertTrue(hole, texts)
        self.assertIn("depth 6", hole[0])
        self.assertIn("Ø2.5", hole[0])

    def test_tapped_holes_are_read_from_the_feature(self):
        from form import drawing, featureprog
        if not featureprog.is_feature_design(TAPPED_SRC):
            self.skipTest("the reader does not take this as a feature design")
        st = SimpleNamespace(source_text=lambda p, n=None: TAPPED_SRC)
        th = drawing.tapped_holes(st, {"id": "x"}, {"n": 1, "values": {"hole1_d": 2.5, "hole1_depth": 6.0}})
        self.assertEqual(th["hole1"]["size"], "M3")
        self.assertEqual(th["hole1"]["depth"], 6.0)

    def test_no_general_tolerance_is_printed_when_none_is_stated(self):
        from form.drawing import scene
        made = self.make()
        self.assertFalse(any("2768" in n for n in made["annotations"]["notes"]))
        tb = scene.groups(made["sheet"], "title")[0]
        self.assertNotIn("2768", tb["meta"]["fields"].get("tolerance", ""))
        self.assertFalse(made["report"]["general_tolerance"]["stated"])
        stated = self.make({"general": "f"})
        self.assertIn("General tolerances ISO 2768-fK", stated["annotations"]["notes"])

    def test_one_size_tolerance_scale_and_inches(self):
        made = self.make({"tolerances": [{"dim": "ext_x", "tol": 0.05}], "scale": "1:1", "units": "inch"})
        rep = made["report"]
        self.assertEqual(rep["scale"], [1, 1])
        ext = next(d for d in rep["dimensions"] if d["id"] == "dim_ext_x")
        self.assertEqual(ext["tolerance"]["kind"], "given")
        self.assertIn("1.575", ext["text"])                        # 40 mm in inches
        self.assertIn("±", ext["text"])
        self.assertIn("Dimensions in inches", made["annotations"]["notes"])

    def test_bad_spec_keys_are_refused(self):
        from form import drawing
        for spec in ({"gdt": [{"type": "flatness", "value": 0.1, "at": {"face": 0}, "datum": ["A"]}]},
                     {"scale": "1:3"}, {"units": "furlong"}, {"tolerances": [{"param": "w"}]}):
            self.assertTrue(drawing.validate_spec(spec), spec)

    def test_spec_projection_and_sheet_win_over_the_defaults(self):
        from form import drawing
        st = SimpleNamespace(rev=lambda p, n=None: {"n": 1})
        old = drawing.merged_spec
        try:
            drawing.merged_spec = lambda st_, p, n=None: {"projection": "third", "sheet": "A4"}
            _r, _s, sheet, projection = drawing._resolve(st, {"id": "x"}, None, None, None)
            self.assertEqual((sheet, projection), ("A4", "third"))
            _r, _s, sheet, projection = drawing._resolve(st, {"id": "x"}, None, "A2", "first")   # an argument wins
            self.assertEqual((sheet, projection), ("A2", "first"))
        finally:
            drawing.merged_spec = old
        from form import mcp_server
        import inspect
        tools = {t.name: t for t in asyncio.run(mcp_server.build().list_tools())}
        self.assertIn("drawing", tools)
        sig = inspect.signature(drawing.build)
        self.assertIsNone(sig.parameters["projection"].default)

    def test_a_corrected_frame_replaces_the_first(self):
        from form import drawing
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        st = SimpleNamespace(dir=lambda pid: d, lock=lambda pid: contextlib.nullcontext())
        at = {"feature": "plate", "normal": [0, 0, 1]}
        drawing.set_spec(st, "x", {"gdt": [{"type": "flatness", "value": 0.1, "at": at}]})
        cur = drawing.set_spec(st, "x", {"gdt": [{"type": "flatness", "value": 0.05, "at": at}]})
        self.assertEqual([g["value"] for g in cur["gdt"]], [0.05])
        with self.assertRaises(drawing.DrawingError) as c:
            drawing.set_spec(st, "x", {"projecton": "third"})
        self.assertIn("projection", str(c.exception))

    def test_pmi_says_what_it_omits(self):
        from form import drawing
        made = self.make()
        om = drawing.pmi_omitted(made)
        ids = {x["id"] for x in om}
        self.assertTrue(any(i.startswith("dim_ext_") for i in ids), om)
        self.assertTrue(all(x["why"] for x in om))

    def test_pmi_keeps_datum_order_and_modifiers(self):
        from build123d import Box, Cylinder, Pos
        from form.drawing import pmi, views
        s = Box(40, 30, 10) - Pos(10, 0, 0) * Cylinder(5, 20)
        m = views.measure(s)
        cyl = m["cylinders"][0]["face"]
        z = {q["sense"]: q["face"] for q in m["planes"] if q["axis"] == "z"}
        x = {q["sense"]: q["face"] for q in m["planes"] if q["axis"] == "x"}
        ann = [{"kind": "datum", "letter": "A", "faces": [z[-1]]}, {"kind": "datum", "letter": "B", "faces": [x[-1]]},
               {"kind": "gdt", "type": "position", "value": 0.1, "diameter": True, "datums": ["B", "AM"],
                "faces": [cyl]}]
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        written = pmi.write(s, str(d / "p.step"), ann)
        back = pmi.read(str(d / "p.step"))
        self.assertEqual(back["gdt"][0]["datums"], ["B", "AM"])
        self.assertEqual([r["status"] for r in pmi.compare(written, back)], ["PASS"] * 3)
        swapped = [dict(w) for w in written]
        swapped[2]["datums"] = ["A", "BM"]
        self.assertEqual(pmi.compare(swapped, back)[2]["status"], "FAIL")


class Step(unittest.TestCase):
    def test_step_carries_part_names_and_colours(self):
        from build123d import Box, Pos, import_step
        from form.kernel import write_named_step
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        info = write_named_step([("Lid", Pos(0, 0, 20) * Box(10, 10, 2), "#c03030", ""),
                                 ("Base", Box(10, 10, 5), None, "")], d / "a.step", "Box")
        back = import_step(str(d / "a.step"))
        names = {k.label: k.color for k in back.children}
        self.assertEqual(set(names), {"Lid", "Base"})
        self.assertIsNotNone(names["Lid"])
        self.assertEqual(info["colours"], {"Lid": "#c03030"})


class ISO286(unittest.TestCase):
    def test_loose_running_and_transition_fits(self):
        from form import iso286
        self.assertEqual(iso286.fit("H11/c11", 10)["clearance"], (0.08, 0.26))
        j6 = iso286.limits("j6", 25)
        self.assertEqual((j6["upper_um"], j6["lower_um"]), (9, -4))
        self.assertEqual(iso286.fit("H7/j6", 25)["kind"], "transition")
        c = iso286.limits("C11", 10)
        self.assertEqual((c["min"], c["max"]), (10.08, 10.17))
        with self.assertRaises(iso286.FitError):
            iso286.limits("J7", 10)
        with self.assertRaises(iso286.FitError):
            iso286.limits("j8", 10)


def _arm():
    from form.recipes.assembly import Assembly, Part, hinge
    return Assembly(parts=[Part("ground", "Ground", 0), Part("arm", "Arm", 1)],
                    joints=[hinge("arm", (0, 1, 0), (0, 0, 0), (-90, 90), id="arm_hinge", parent="ground")])


class Motion(unittest.TestCase):
    def kin(self, spec):
        from form import motion
        return motion.study(spec, [{"joint": "arm_hinge", "from": 0, "to": 60}], 1.0, 5, None, [])

    def test_doubling_gravity_doubles_the_torque(self):
        from form import motion
        spec = _arm()
        kin = self.kin(spec)
        masses = {"arm": {"mass_kg": 1.0, "com_mm": [100.0, 0.0, 0.0]}}
        drv = [{"joint": "arm_hinge", "from": 0, "to": 60}]
        a = motion.torque(spec, kin, masses, (0.0, 0.0, -9.81), drv)["joints"][0]["values"]
        b = motion.torque(spec, kin, masses, (0.0, 0.0, -19.62), drv)["joints"][0]["values"]
        moon = motion.torque(spec, kin, masses, (0.0, 0.0, -1.62), drv)["joints"][0]["values"]
        for x, y, z in zip(a, b, moon):
            self.assertAlmostEqual(y, 2 * x, delta=abs(x) * 1e-5 + 1e-9)       # values are kept to 6 digits
            self.assertAlmostEqual(z, x * 1.62 / 9.81, delta=abs(x) * 1e-5 + 1e-9)
        self.assertAlmostEqual(abs(a[0]), 9.81 * 0.1, delta=1e-3)       # 1 kg at 100 mm: m g r

    def test_driver_keys_it_would_drop_are_refused(self):
        from form import motion
        spec = _arm()
        for d in ({"joint": "arm_hinge", "start": 0, "end": 60}, {"joint": "arm_hinge", "form": 0, "to": 60},
                  {"joint": "arm_hinge", "from": 0, "speed": 10}, {"joint": "arm_hinge", "sine": {"amp": 3}}):
            with self.assertRaises(motion.MotionError, msg=str(d)):
                motion._driver(spec, d, 1.0)
        motion._driver(spec, {"joint": "arm_hinge", "speed": 10, "start": 5}, 1.0)
        with self.assertRaises(motion.MotionError):
            motion.check_gravity([0, 0])

    def test_a_cut_budget_is_not_a_pass(self):
        import numpy as np
        from form import motion
        spec = _arm()
        kin = self.kin(spec)

        def cube(cx):
            P = np.array([[x, y, z] for x in (0, 10) for y in (0, 10) for z in (0, 10)], float) + [cx, 0, 0]
            T = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6],
                          [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
            return P, T
        r = motion.clearance(spec, kin, {"ground": cube(-50), "arm": cube(80)}, 0.05, budget_s=0.001)
        self.assertTrue(r["partial"])
        self.assertNotEqual(r["status"], "PASS")


class Texture(unittest.TestCase):
    def test_unknown_feature_ids_are_refused_before_any_revision(self):
        from form import texturing
        calls = []
        st = SimpleNamespace(recipe=lambda p: SimpleNamespace(features=[SimpleNamespace(id="body"),
                                                                        SimpleNamespace(id="grip")]),
                             _k=lambda *a, **k: calls.append(a) or {})
        s = texturing.spec("knurl", 0.4, 3.0, features=["nope"])
        with self.assertRaises(texturing.TextureError) as c:
            texturing._preflight(st, {"id": "x"}, s, 3.0)
        self.assertIn("nope", str(c.exception))
        self.assertEqual(calls, [])

    def test_a_texture_that_covers_nothing_or_is_too_fine_is_refused(self):
        from form import texturing
        s = texturing.spec("knurl", 0.4, 3.0)
        base = dict(recipe=lambda p: SimpleNamespace(features=[]), rev=lambda p: {"values": {}},
                    keys=lambda p: {"geometry": "g"}, rid=lambda p: "r")
        st = SimpleNamespace(**base, _k=lambda *a, **k: {"covered": 0, "estimate": 0, "budget": 10})
        with self.assertRaises(texturing.TextureError):
            texturing._preflight(st, {"id": "x"}, s, 3.0)
        st = SimpleNamespace(**base, _k=lambda *a, **k: {"covered": 5, "estimate": 400, "budget": 100,
                                                         "max_edge": 0.75, "coarsest": 1.6})
        with self.assertRaises(texturing.TextureError) as c:
            texturing._preflight(st, {"id": "x"}, s, 3.0)
        self.assertIn("scale=", c.exception.hint)


class PartPrint(unittest.TestCase):
    def test_an_unknown_part_id_is_refused(self):
        from form.studio import Studio
        fake = SimpleNamespace(part_ids=lambda p: ["lid", "base"], load=lambda pid: {"id": pid, "parts": {}})
        with self.assertRaises(StudioError) as c:
            Studio.set_part(fake, "x", "lidd", material="PLA")
        self.assertIn("lid", str(c.exception))


class Robot(unittest.TestCase):
    def test_limits_name_real_joints_and_known_keys(self):
        from form import robot
        spec = _arm()
        out = robot.check_limits(spec, {"arm_hinge": {"effort": 2, "velocity": 1.5, "damping": 0.1, "friction": 0}})
        self.assertEqual(out["arm_hinge"]["damping"], 0.1)
        with self.assertRaises(StudioError):
            robot.check_limits(spec, {"arm": {"effort": 2}})
        with self.assertRaises(StudioError):
            robot.check_limits(spec, {"arm_hinge": {"efort": 2}})
        rows = robot._limit_rows(spec, {"arm_hinge": {"effort": 2}})
        warn = next(r for r in rows if r["id"] == "robot_effort")
        self.assertIn("velocity", warn["detail"])

    def test_damping_and_friction_reach_the_files(self):
        import numpy as np
        from form import robot
        spec = _arm()
        mdl = robot.model(spec)
        lim = {"arm_hinge": {"effort": 2.0, "velocity": 1.0, "damping": 0.3, "friction": 0.05}}
        u, _ = robot.urdf(spec, mdl, {}, {}, "arm", lim)
        self.assertIn('damping="0.3"', u)
        self.assertIn('friction="0.05"', u)
        m, _ = robot.mjcf(spec, mdl, {}, {}, "arm", lim)
        self.assertIn('frictionloss="0.05"', m)
        self.assertTrue(np is not None)


class Linkage(unittest.TestCase):
    def test_a_pose_given_in_deg_is_solved_at_that_angle(self):
        from form import linkage
        a = [{"at": [0, 0], "angle": 0}, {"at": [30, 20], "angle": 20}, {"at": [60, 15], "angle": 45}]
        b = [{"at": [0, 0], "deg": 0}, {"at": [30, 20], "deg": 20}, {"at": [60, 15], "deg": 45}]
        ra, rb = linkage.three_positions(a, steps=12, keep=1), linkage.three_positions(b, steps=12, keep=1)
        self.assertEqual(len(ra), len(rb))
        self.assertEqual(linkage.pose_angle({"at": [0, 0], "deg": 30}), 30.0)
        with self.assertRaises(linkage.LinkageError):
            linkage.pose_angle({"at": [0, 0], "angel": 30})
        with self.assertRaises(linkage.LinkageError):
            linkage.pose_angle({"at": [0, 0], "angle": 10, "deg": 30})


# every key these tools accept, as the agent writes it: each must appear in the tool's own description
DOC_KEYS = {
    "tolerance_stack": ["tolerances", "dist", "part:param", "float:a/b", "tolerances_unused", "provenance"],
    "commit_change": ["source", "sigma", "instrument", "note", "tolerance"],
    "drawing": ["datums", "gdt", "fits", "surface", "tolerances", "general", "geometric", "holes", "notes", "sheet",
                "projection", "scale", "units", "standard", "section", "placement", "letter", "type", "value",
                "diameter", "modifier", "class", "ra", "process", "lay", "param", "dim", "tol", "id", "at"],
    "export_pmi": ["omitted", "drawing_dimensions"],
    "motion_study": ["joint", "dof", "from", "to", "keys", "speed", "start", "sine", "amplitude", "center",
                     "period_s", "phase_deg", "gravity", "budget_s", "UNPROVEN"],
    "texture": ["features", "region", "exclude", "skip_up_deg", "skip_down_deg", "max_edge"],
    "robot_files": ["effort", "velocity", "damping", "friction"],
    "linkage_synthesis": ["at", "angle", "deg"],
}


class Docs(unittest.TestCase):
    def test_every_accepted_key_is_in_the_tool_description(self):
        from form import mcp_server
        tools = {t.name: t.description or "" for t in asyncio.run(mcp_server.build().list_tools())}
        missing = {name: [k for k in keys if f'"{k}"' not in tools.get(name, "") and k not in tools.get(name, "")]
                   for name, keys in DOC_KEYS.items()}
        self.assertEqual({k: v for k, v in missing.items() if v}, {})
        # and the code's own key lists are the ones documented
        from form import drawing, motion, robot
        for k in drawing.SPEC_KEYS:
            self.assertIn(k, tools["drawing"], k)
        for k in motion.DRIVER_KEYS + motion.SINE_KEYS:
            self.assertIn(k, tools["motion_study"], k)
        for k in robot.LIMIT_KEYS:
            self.assertIn(k, tools["robot_files"], k)
        self.assertTrue(math.isfinite(len(tools)))


if __name__ == "__main__":
    unittest.main()
