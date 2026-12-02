"""FreeCAD PartDesign export (form/partdesign.py, form/partdesign_fc.py): a design as an editable feature tree.

Without FreeCAD: which arguments are parameters (read from the source), the Sketcher form of a sketch, the script.
With FreeCAD's command line (skipped when it is absent): a bracket made by hand (sketch, pad, ISO holes, fillet,
chamfer, pattern) and a revolve, a shell, a cut on a datum and a polar pattern all come back native, at the same
volume, bounding box and face count; a spreadsheet cell edited in FreeCAD resizes the model exactly as the parameter
does in Form Studio; built-in recipes (free code) come back decomposed or frozen at volume parity, never claimed
editable when they are not."""
import shutil
import atexit
import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TMP = tempfile.mkdtemp(prefix="form-partdesign-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import cad_bridges, handsketch, partdesign  # noqa: E402

RECT = {"plane": {"datum": "XY", "offset": 0}, "points": [[0, 0], [60, 0], [60, 40], [0, 40]], "fixed": [0],
        "entities": [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]}, {"k": "line", "p": [2, 3]},
                     {"k": "line", "p": [3, 0]}],
        "constraints": [{"k": "horizontal", "e": [0]}, {"k": "vertical", "e": [1]}, {"k": "horizontal", "e": [2]},
                        {"k": "vertical", "e": [3]}, {"k": "length", "e": [0], "value": 60, "name": "w", "label": "Width"},
                        {"k": "length", "e": [1], "value": 40, "name": "h", "label": "Height"}]}

SOURCE = '''
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    params = [Param("fillet_1_r", "r", 2, 0.1, 8, 0.1, "mm", "form", "fillet_1")]

    @feature("Body")
    def body(self, v, body):
        from form import handsketch
        sketch = {}
        return handsketch.extrude(body, self._form_trail, sketch, v, "body", v["body_depth"], "add")

    @feature("Fillet 1", role="finish")
    def fillet_1(self, v, body):
        from form import handfeat
        return handfeat.fillet(body, self._form_trail, v["fillet_1_r"], [], "fillet_1")

    @feature("Hole 1")
    def hole_1(self, v, body):
        from form import handfeat
        return handfeat.hole(body, self._form_trail, {}, [0, 0, 0], v["hole_1_d"], v["hole_1_depth"],
                             style="counterbore", head_d=v["hole_1_head_d"], head_depth=4.0, what="hole_1")

    @feature("Code")
    def code(self, v, body):
        return body
'''


PARTIAL = '''
from build123d import Box, Cylinder, Pos, Sphere, scale
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    params = [Param("hole_d", "Hole", 4, 2, 6, 0.1, "mm")]

    @feature("Plate")
    def plate(self, v, body):
        return Pos(30, 20, 5) * Box(60, 40, 10)

    @feature("Mixed")
    def mixed(self, v, body):
        return body - Pos(12, 20, 5) * Cylinder(v["hole_d"] / 2, 10) - Pos(40, 20, 10) * scale(Sphere(5), (1, 2, 0.6))
'''


class Plain(unittest.TestCase):
    """No kernel, no FreeCAD."""

    def test_bindings_are_read_from_the_source(self):
        b = partdesign.bindings(SOURCE)
        self.assertEqual(b["body"], {"call": "handsketch.extrude", "args": {"depth": "body_depth"}})
        self.assertEqual(b["fillet_1"]["args"], {"radius": "fillet_1_r"})
        self.assertEqual(b["hole_1"]["args"], {"d": "hole_1_d", "depth": "hole_1_depth", "head_d": "hole_1_head_d"})
        self.assertNotIn("code", b)                                   # free code: no hand call, nothing bound

    def test_aliases_never_read_as_a_cell(self):
        self.assertEqual(partdesign.alias_of("extrude_1_w"), "extrude_1_w")
        self.assertEqual(partdesign.alias_of("d1"), "p_d1")             # D1 is a spreadsheet cell
        self.assertEqual(partdesign.alias_of("ab12"), "p_ab12")
        self.assertEqual(partdesign.alias_of("1st"), "p_1st")

    def test_a_sketch_as_sketcher_geometry(self):
        class P:                                                      # a plane: what _plane_dict reads
            class V:
                def __init__(self, x, y, z):
                    self.X, self.Y, self.Z = x, y, z
            origin, x_dir, z_dir = V(0, 0, 0), V(1, 0, 0), V(0, 0, 1)
        sk = partdesign._hand_sketch(RECT, {"extrude_1_w": 80}, "extrude_1", P)
        self.assertEqual([g["t"] for g in sk["geometry"]], ["line"] * 4)
        kinds = [c["t"] for c in sk["constraints"]]
        self.assertEqual(kinds.count("Coincident"), 4)                # each shared corner once
        self.assertEqual(kinds.count("Horizontal") + kinds.count("Vertical"), 4)
        dims = {c["name"]: c for c in sk["constraints"] if c.get("name")}
        self.assertEqual(dims["extrude_1_w"]["v"], 80.0)              # at the value the design was built with
        self.assertEqual(dims["extrude_1_w"]["bind"], "extrude_1_w")
        self.assertEqual(dims["extrude_1_h"]["v"], 40.0)
        self.assertAlmostEqual(sk["geometry"][1]["a"][0], 80.0, places=6)   # solved, not as drawn
        self.assertEqual(sk["plane"]["datum"], "XY")

    def test_axis_names_for_a_revolve(self):
        d = {"entities": [{"k": "line"}, {"k": "circle"}, {"k": "line", "construction": True},
                          {"k": "line", "construction": True}, {"k": "line"}]}
        self.assertEqual(partdesign._sketch_axis_ref(d, 0), "Edge1")
        self.assertEqual(partdesign._sketch_axis_ref(d, 4), "Edge3")
        self.assertEqual(partdesign._sketch_axis_ref(d, 2), "Axis0")
        self.assertEqual(partdesign._sketch_axis_ref(d, 3), "Axis1")

    def test_iso_hole_variants_from_the_label(self):
        self.assertEqual(partdesign._hole_iso("M3 clearance hole", "ISO 273 medium series, normal"),
                         [{"iso": {"size": "M3", "fit": "Medium"}}])
        self.assertEqual(partdesign._hole_iso("M4 clearance hole, counterbore", "ISO 273, close")[0]["iso"]["fit"], "Fine")
        self.assertEqual(partdesign._hole_iso("Ø8 H7 hole", "ISO 286"), [])

    def test_aliases_that_read_as_units_or_cells_get_a_prefix(self):
        for key in ("W", "T", "t", "H", "C", "mm", "pi", "d1", "ab12", "1st"):
            self.assertTrue(partdesign.alias_of(key).startswith("p_"), key)
        for key in ("width", "wall_t", "H2O_x", "length"):
            self.assertEqual(partdesign.alias_of(key), key)

    def test_the_script_stands_alone(self):
        plan = {"steps": [], "params": [], "fcstd": "x.FCStd", "final_brep": "f.brep", "doc": "X", "label": "X",
                "flag": True, "none": None}
        text = partdesign.script_text(plan, "X")
        ast.parse(text)
        self.assertIn(partdesign.MARK, text.splitlines()[1])
        self.assertIn("main(PLAN", text)
        self.assertNotIn("Form Studio would", text)
        self.assertEqual(partdesign.parse("noise\nFORM_PARTDESIGN_RESULT {\"ok\": true}\n"), {"ok": True})
        self.assertFalse(partdesign.parse("no result")["ok"])

    def test_a_python_cache_in_the_pending_folder_is_not_a_foreign_file(self):
        from form.studio import StudioError
        with tempfile.TemporaryDirectory() as d:
            pending = Path(d) / "a_pending"
            partdesign._make_pending(pending)
            (pending / "__pycache__").mkdir(parents=True)
            (pending / "__pycache__" / "a.cpython-312.pyc").write_bytes(b"\x00")
            (pending / "a.py").write_text("# " + partdesign.MARK + "\n", encoding="utf-8")
            partdesign._clear_pending(pending, Path(d) / "a.FCStd", StudioError)
            self.assertFalse(pending.exists())
            partdesign._make_pending(pending)
            (pending / "notes.txt").write_text("mine", encoding="utf-8")
            with self.assertRaises(StudioError):                         # a person's own file still stops it
                partdesign._clear_pending(pending, Path(d) / "a.FCStd", StudioError)

    def test_a_persons_own_pending_folder_is_never_deleted(self):
        """REVIEW M2: a folder named <name>_pending that this export did not make (no marker) is left alone, even
        when it holds only files an export could have written."""
        from form.studio import StudioError
        with tempfile.TemporaryDirectory() as d:
            pending = Path(d) / "a_pending"
            pending.mkdir()
            (pending / "a.FCStd").write_bytes(b"mine")
            (pending / "part.brep").write_text("mine", encoding="utf-8")
            with self.assertRaises(StudioError) as e:
                partdesign._clear_pending(pending, Path(d) / "a.FCStd", StudioError)
            self.assertEqual(e.exception.status, 409)
            self.assertEqual(sorted(f.name for f in pending.iterdir()), ["a.FCStd", "part.brep"])

    def _swap_dirs(self, d):
        here = Path(d)
        target, script, steps = here / "a.FCStd", here / "a.py", here / "a_steps"
        target.write_text("old file", encoding="utf-8")
        script.write_text("old script", encoding="utf-8")
        steps.mkdir()
        (steps / "s1.brep").write_text("old step", encoding="utf-8")
        pending = here / "a_pending"
        partdesign._make_pending(pending)
        (pending / "a.FCStd").write_text("new file", encoding="utf-8")
        (pending / "a.py").write_text("new script", encoding="utf-8")
        (pending / "a_steps").mkdir()
        (pending / "a_steps" / "s1.brep").write_text("new step", encoding="utf-8")
        return here, target, script, steps, pending

    def test_swap_in_is_all_or_nothing(self):
        """REVIEW M2: a replace that fails (a file open in FreeCAD on Windows) puts everything back as it was."""
        from form.studio import StudioError
        real = os.replace
        with tempfile.TemporaryDirectory() as d:
            here, target, script, steps, pending = self._swap_dirs(d)

            def flaky(a, b):
                if Path(a) == script:                    # the script is open elsewhere: it cannot move
                    raise PermissionError(13, "The process cannot access the file")
                return real(a, b)

            with mock.patch.object(partdesign.os, "replace", flaky), self.assertRaises(StudioError) as e:
                partdesign._swap_in(pending, target, steps, script, [], StudioError)
            self.assertEqual(e.exception.status, 409)
            self.assertIn("a.py could not be replaced", str(e.exception))
            self.assertIn("Close a.py", e.exception.hint)
            self.assertIn("as it was", str(e.exception))
            self.assertEqual(target.read_text(encoding="utf-8"), "old file")
            self.assertEqual(script.read_text(encoding="utf-8"), "old script")
            self.assertEqual((steps / "s1.brep").read_text(encoding="utf-8"), "old step")
            partdesign._swap_in(pending, target, steps, script, [], StudioError)   # and then it goes through
            self.assertEqual(target.read_text(encoding="utf-8"), "new file")
            self.assertEqual((steps / "s1.brep").read_text(encoding="utf-8"), "new step")
            self.assertFalse(pending.exists())

    def test_two_exports_to_one_name_never_run_at_once(self):
        from form.studio import StudioError
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "a.FCStd"
            with partdesign._export_lock(target, StudioError):
                with self.assertRaises(StudioError) as e, partdesign._export_lock(target, StudioError):
                    pass
                self.assertIn("Another export to a.FCStd is running", str(e.exception))
                with partdesign._export_lock(Path(d) / "b.FCStd", StudioError):
                    pass                                 # another name is free
            with partdesign._export_lock(target, StudioError):
                pass                                     # and the name is free again afterwards

    def test_a_run_that_writes_nothing_is_a_failure(self):
        """verdict(): what makes the kept script exit 1 (the checks that need no FreeCAD)."""
        from form import partdesign_fc as fc
        plan = {"fcstd": "a.FCStd"}
        self.assertIn("could not build", fc.verdict(plan, {"ok": False, "error": "x"}, "/t/a.FCStd")[0])
        steps = {"ok": True, "saved": False, "steps": [{"feature": "cut_1", "status": "failed"}]}
        got = fc.verdict(plan, steps, "/t/a.FCStd")
        self.assertTrue(any("cut_1" in g for g in got) and any("was not written" in g for g in got), got)
        strict = {"ok": True, "saved": False, "strict_failed": True, "steps": [],
                  "lint": {"problems": ["2 PartDesign Bodies"]}}
        self.assertIn("2 PartDesign Bodies", fc.verdict(plan, strict, "/t/a.FCStd")[0])
        self.assertEqual(fc.verdict({**plan, "dry": True}, {"ok": True, "steps": []}, "/t/a.FCStd"), [])
        self.assertIn("raise SystemExit(1)", partdesign.script_text({"fcstd": "a.FCStd", "steps": []}))

    def test_a_construction_line_is_valid_python_in_the_source(self):
        lit = handsketch.literal({**RECT, "entities": RECT["entities"] + [{"k": "line", "p": [0, 2], "construction": True}]})
        self.assertIn('"construction": True', lit)
        self.assertEqual(ast.literal_eval(lit)["entities"][-1]["construction"], True)


FREECAD = os.environ.get("FORM_FREECADCMD") or cad_bridges.find_freecad({})


@unittest.skipUnless(FREECAD, "FreeCAD's command line (freecadcmd) is not installed")
class InFreeCAD(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from form import config
        from form.studio import Studio
        cls.st = Studio(config.load())
        cls.out = Path(TMP) / "exports"

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def add(self, p, kind, picks=None, **o):
        from form import modelling
        pl = modelling.plan(self.st, p, kind, picks or [], **o)
        modelling.commit(self.st, p, pl["ops"], p["head"], planned=pl)
        return self.st.load(p["id"])

    def same(self, r, places=4, rel=1e-6):
        pr = r["parity"]
        self.assertTrue(pr["valid_in_freecad"])
        self.assertLess(pr["volume_mm3"]["deviation_pct"], rel * 100)
        self.assertLess(pr["bbox_mm"]["max_deviation_mm"], 1e-3)
        self.assertLess(r["final_deviation"], rel)
        self.assertTrue(Path(r["fcstd"]).is_file())
        self.assertTrue(Path(r["script"]).is_file())

    def test_bracket_by_hand_round_trips_native_and_edits_from_the_sheet(self):
        from form import modelling
        p = modelling.start_from_sketch(self.st, "Bracket", RECT, "extrude", depth=8)
        p = self.add(p, "hole", [{"at": [15, 20, 8]}], standard="clearance", size="M3")
        p = self.add(p, "hole", [{"at": [45, 20, 8]}], standard="clearance", size="M4", style="counterbore")
        p = self.add(p, "fillet", [{"at": [0, 0, 4]}, {"at": [60, 40, 4]}], radius=3)
        p = self.add(p, "chamfer", [{"at": [30, 0, 8]}], length=1)
        p = self.add(p, "pattern", of="hole_1", mode="linear", axis="y", count=2, pitch=10)
        r = partdesign.export(self.st, p, self.out / "bracket.FCStd", edit={"extrude_1_w": 80})
        rows = {f["feature"]: f for f in r["features"]}
        self.assertEqual({k: f["planned"] for k, f in rows.items()},
                         {"extrude_1": "pad", "hole_1": "hole", "hole_2": "hole", "fillet_1": "fillet",
                          "chamfer_1": "chamfer", "pattern_1": "linear_pattern"})
        self.assertEqual({f["status"] for f in rows.values()}, {"native"})
        self.assertEqual(r["non_parametric"], [])
        self.assertEqual(rows["hole_1"]["iso"], {"size": "M3", "fit": "Medium"})     # FreeCAD's ISO 273 table, Ø3.4
        for k in ("extrude_1_w", "extrude_1_h", "extrude_1_depth", "fillet_1_r", "chamfer_1_d", "pattern_1_pitch",
                  "pattern_1_n", "hole_2_head_d"):
            self.assertIn(k, r["params_bound"])
        self.same(r)
        self.assertEqual(r["parity"]["faces"]["form"], r["parity"]["faces"]["freecad"])
        e = r["edit"]                                                  # the cell edited in FreeCAD, recomputed
        self.assertEqual(e["invalid"], [])
        self.assertAlmostEqual(e["freecad"]["bbox"][1][0], 80.0, places=4)
        self.assertLess(e["parity"]["volume_mm3"]["deviation_pct"], 1e-4)          # = Form Studio's build at w=80
        self.assertIn("toponaming", r)
        # a second export over the first one is allowed; over a script someone else wrote it is refused
        partdesign.export(self.st, p, self.out / "bracket.FCStd")
        (self.out / "mine.py").write_text("print('mine')\n", encoding="utf-8")
        from form.studio import StudioError
        with self.assertRaises(StudioError):
            partdesign.export(self.st, p, self.out / "mine.FCStd")
        self.assertEqual((self.out / "mine.py").read_text(encoding="utf-8"), "print('mine')\n")

    def test_revolve_shell_cut_and_polar_pattern(self):
        from form import modelling
        sk = {"plane": {"datum": "XZ", "offset": 0},
              "points": [[10, 0], [20, 0], [20, 30], [10, 30], [0, 0], [0, 40]], "fixed": [0, 4],
              "entities": [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]}, {"k": "line", "p": [2, 3]},
                           {"k": "line", "p": [3, 0]}, {"k": "line", "p": [4, 5], "construction": True}],
              "constraints": [{"k": "horizontal", "e": [0]}, {"k": "vertical", "e": [1]}, {"k": "horizontal", "e": [2]},
                              {"k": "vertical", "e": [3]}, {"k": "vertical", "e": [4]},
                              {"k": "length", "e": [0], "value": 10, "name": "wall"},
                              {"k": "length", "e": [1], "value": 30, "name": "height"}]}
        p = modelling.start_from_sketch(self.st, "Ring", sk, "revolve", axis_entity=4, angle=270)
        r = partdesign.export(self.st, p, self.out / "ring.FCStd", edit={"revolve_1_height": 40})
        self.assertEqual([(f["planned"], f["status"]) for f in r["features"]], [("revolution", "native")])
        self.assertIn("revolve_1_angle", r["params_bound"])
        self.same(r)
        self.assertLess(r["edit"]["parity"]["volume_mm3"]["deviation_pct"], 1e-4)

        sq = {"plane": {"datum": "XY", "offset": 0}, "points": [[-30, -30], [30, -30], [30, 30], [-30, 30]],
              "fixed": [], "entities": RECT["entities"],
              "constraints": RECT["constraints"][:4] + [{"k": "length", "e": [0], "value": 60, "name": "w"},
                                                        {"k": "length", "e": [1], "value": 60, "name": "d"}]}
        p = modelling.start_from_sketch(self.st, "Tray", sq, "extrude", depth=20)
        p = self.add(p, "shell", [{"at": [0, 0, 20]}], thickness=2)
        vent = {"plane": {"datum": "XY", "offset": 0}, "points": [[15, 0]], "fixed": [0],
                "entities": [{"k": "circle", "p": [0], "r": 4}],
                "constraints": [{"k": "diameter", "e": [0], "value": 8, "name": "dia"}]}
        p = self.add(p, "cut", None, sketch=vent, depth=0)
        p = self.add(p, "pattern", of="cut_1", mode="polar", axis="z", count=4, angle=90)
        r = partdesign.export(self.st, p, self.out / "tray.FCStd", edit={"cut_1_dia": 10})
        self.assertEqual([(f["planned"], f["status"]) for f in r["features"]],
                         [("pad", "native"), ("thickness", "native"), ("pocket", "native"), ("polar_pattern", "native")])
        self.same(r)
        self.assertEqual(r["edit"]["invalid"], [])
        self.assertLess(r["edit"]["parity"]["volume_mm3"]["deviation_pct"], 1e-4)

    def test_recipes_free_code_decomposed_or_frozen_at_volume_parity(self):
        seen = set()
        for rid in ("coupon", "pegboard", "device_stand", "storage_box", "hose_adapter", "battery_holder"):
            p = self.st.create(rid, rid, purpose="model")
            r = partdesign.export(self.st, p, self.out / f"{rid}.FCStd", strict=False)
            # the hose adapter's flutes, pocketed through its filleted collar, recompute in FreeCAD about 4e-6 of
            # the volume off OCCT's own boolean (torus intersections); still well inside a step's 2e-4 tolerance
            self.same(r, rel=1e-5)
            for f in r["features"]:
                seen.add(f["status"])
                self.assertIn(f["status"], ("decomposed", "frozen", "superseded", "native"), (rid, f))
                self.assertEqual(f["editable"], f["status"] in ("native", "decomposed"))
                if not f["editable"]:
                    self.assertIn(f["feature"], r["non_parametric"])
        self.assertTrue({"decomposed", "frozen"} <= seen)

    def reopened(self, fcstd):
        """The saved export opened again in a fresh FreeCAD and recomputed: every object as (name, type, volume of
        its shape or None)."""
        import json
        import subprocess
        probe = Path(TMP) / "probe_objects.py"
        probe.write_text(
            "import json, FreeCAD as App\n"
            f"doc = App.openDocument({str(fcstd)!r})\n"
            "doc.recompute()\n"
            "def vol(o):\n"
            "    try:\n"
            "        return None if o.Shape.isNull() else o.Shape.Volume\n"
            "    except Exception:\n"
            "        return None\n"
            "out = [(o.Name, o.TypeId, vol(o)) for o in doc.Objects]\n"
            "print('OBJECTS ' + json.dumps(out))\n", encoding="utf-8")
        run = subprocess.run([FREECAD, "-c", f"exec(open({str(probe)!r}).read())"], capture_output=True, text=True,
                             timeout=300)
        line = next(x for x in run.stdout.splitlines() if x.startswith("OBJECTS "))
        return json.loads(line[len("OBJECTS "):])

    def solid_bodies(self, objs):
        return [(n, v) for n, t, v in objs if t == "PartDesign::Body" and (v or 0) > 1e-6]

    def baked(self, objs):
        """Geometry held as a plain Part solid (a frozen tool or base), not made by a PartDesign feature."""
        return [n for n, t, _v in objs if t == "Part::Feature"]

    def export_rows(self, name, src, **kw):
        p = self.st.create_design(name, src, purpose="model")
        out = self.out / (name.replace(" ", "_") + ".FCStd")
        r = partdesign.export(self.st, p, out, **kw)
        return r, {f["feature"]: f for f in r["features"]}, self.reopened(out)

    def test_free_code_routes_are_native_with_one_body(self):
        """Free code that is no prism still comes back native, one route each: a counterbore as a Groove, a bore
        through a curved wall as a Pocket through all, a spherical dimple as a Groove about an axis through its
        centre, a cone cut part way into the top as a Groove the solid trims, a tapered boss as a loft between its
        caps, rounded corners as a Fillet and a bevelled frame around the bottom as a Chamfer. The reopened file has
        one PartDesign Body with a solid and no baked Part solid at all."""
        src = '''
from build123d import Axis, Box, Cone, Cylinder, Plane, Pos, Rectangle, Rot, Sphere, chamfer, fillet, loft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    params = [Param("bore_d", "Bore", 4, 2, 6, 0.1, "mm")]

    @feature("Plate")
    def plate(self, v, body):
        return Pos(30, 20, 5) * Box(60, 40, 10)

    @feature("Round")
    def round(self, v, body):
        es = [e for e in body.edges().filter_by(Axis.Z) if abs(e.center().X - 30) > 29 and abs(e.center().Y - 20) > 19]
        return fillet(es, 3)

    @feature("Frame")
    def frame(self, v, body):
        es = [e for e in body.edges() if abs(e.center().Z) < 1e-6]
        return chamfer(es, 0.8)

    @feature("Bores")
    def bores(self, v, body):
        for x in (12, 48):
            body = body - Pos(x, 20, 5) * Cylinder(v["bore_d"] / 2, 10) - Pos(x, 20, 9) * Cylinder(4, 2)
        return body

    @feature("Rod")
    def rod(self, v, body):
        return body + Pos(30, 34, 10) * Rot(0, 90, 0) * Cylinder(4, 50)

    @feature("Cross bore")
    def cross(self, v, body):
        return body - Pos(30, 34, 5) * Cylinder(1.5, 40)

    @feature("Dimple")
    def dimple(self, v, body):
        return body - Pos(30, 20, 12) * Sphere(5)

    @feature("Cradle")
    def cradle(self, v, body):
        return body - Pos(30, 8, 10) * Rot(90, 0, 0) * Cone(4, 2, 12)

    @feature("Boss")
    def boss(self, v, body):
        return body + loft([Plane.XY.offset(10) * Pos(45, 8) * Rectangle(10, 8),
                            Plane.XY.offset(16) * Pos(45, 8) * Rectangle(6, 4)], ruled=True)
'''
        r, rows, objs = self.export_rows("Native routes", src)
        self.assertEqual(len(self.solid_bodies(objs)), 1, self.solid_bodies(objs))
        self.assertEqual(self.baked(objs), [], objs)
        want = {"round": "fillet", "frame": "chamfer", "bores": "groove", "rod": "pad", "cross": "pocket",
                "dimple": "groove", "cradle": "groove", "boss": "loft"}
        for fid, op in want.items():
            self.assertEqual(rows[fid]["status"], "decomposed", rows[fid])
            self.assertTrue(rows[fid]["editable"])
            self.assertIn(op, {pc["op"] for pc in rows[fid]["pieces"]}, rows[fid])
        self.assertEqual(r["non_parametric"], [])
        self.same(r)

    def test_a_piece_no_route_makes_stays_frozen_alone(self):
        """One step cuts a hole and an ellipsoid: the hole is a native Pocket, the ellipsoid alone stays frozen (a
        Boolean in the one Body whose tool is that piece), and the step is reported partial, never editable."""
        src = PARTIAL
        r, rows, objs = self.export_rows("Partial piece", src, strict=False)
        self.assertEqual(len(self.solid_bodies(objs)), 1, self.solid_bodies(objs))
        self.assertFalse(any(t == "PartDesign::Body" and n.endswith("_tool") for n, t, _v in objs))
        m = rows["mixed"]
        self.assertEqual(m["status"], "partial", m)
        self.assertFalse(m["editable"])
        self.assertIn("mixed", r["non_parametric"])
        self.assertEqual(sorted(pc["status"] for pc in m["pieces"]), ["frozen", "native"], m)
        self.assertEqual(len(self.baked(objs)), 1, objs)                       # the ellipsoid's piece, only it
        self.same(r)

    def test_several_parts_each_native_in_its_own_body(self):
        """A design of two solids: one Body per part, each rebuilt from its own history (a pad, a hole, a fillet),
        not a frozen solid."""
        src = '''
from build123d import Axis, Box, Cylinder, Pos, fillet
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    solids = 2
    params = [Param("gap", "Gap", 10, 5, 20, 1, "mm")]

    @feature("Blocks")
    def blocks(self, v, body):
        return Pos(10, 10, 5) * Box(20, 20, 10) + Pos(40 + v["gap"], 10, 5) * Box(20, 20, 10)

    @feature("Holes")
    def holes(self, v, body):
        return body - Pos(10, 10, 5) * Cylinder(3, 10) - Pos(40 + v["gap"], 10, 5) * Cylinder(2, 10)

    @feature("Round")
    def round(self, v, body):
        return fillet([e for e in body.edges().filter_by(Axis.Z) if e.center().X < 1e-6], 2)
'''
        r, rows, objs = self.export_rows("Two parts", src, strict=False)
        self.assertEqual(len(self.solid_bodies(objs)), 2, self.solid_bodies(objs))
        self.assertEqual(self.baked(objs), [], objs)
        self.assertEqual({f["status"] for f in r["features"]}, {"decomposed"}, r["features"])
        self.assertEqual({f["part"] for f in r["features"]}, {"part_1", "part_2"})
        self.assertEqual(r["non_parametric"], [])
        self.same(r)

    def test_strict_refuses_what_is_not_native_and_writes_nothing(self):
        """strict (the default): a step that would be frozen is refused, with the feature, the reason and the native
        construction to use, and no file is written."""
        from form.studio import StudioError
        p = self.st.create_design("Strict partial", PARTIAL, purpose="model")
        out = self.out / "strict_partial.FCStd"
        with self.assertRaises(StudioError) as cm:
            partdesign.export(self.st, p, out)
        refused = cm.exception.extra["refused"]
        self.assertEqual([r["feature"] for r in refused], ["mixed"])
        self.assertIn("cut 2", refused[0]["use"])                               # the ellipsoid's piece, named
        self.assertTrue(refused[0]["why"])
        self.assertFalse(out.exists())

    def test_a_refused_export_never_locks_its_name(self):
        """A strict refusal keeps its script in <name>_pending; the next export to the same name clears it and is
        written. FreeCAD's run leaves no Python cache next to the person's files, and a cache that is there anyway
        (FreeCAD run by hand on the kept script) never counts as a file the export did not write."""
        from form.studio import StudioError
        p = self.st.create_design("Strict retry", PARTIAL, purpose="model")
        out = self.out / "retry" / "strict_retry.FCStd"
        with self.assertRaises(StudioError):
            partdesign.export(self.st, p, out)
        self.assertEqual(list(out.parent.rglob("__pycache__")) + list(out.parent.rglob("*.pyc")), [])
        pending = out.parent / "strict_retry_pending"
        self.assertTrue(pending.is_dir())
        (pending / "__pycache__").mkdir(exist_ok=True)                  # as a run by hand would leave it
        (pending / "__pycache__" / "strict_retry.cpython-312.pyc").write_bytes(b"\x00")
        with self.assertRaises(StudioError) as again:                    # still refused, but for its own reason
            partdesign.export(self.st, p, out)
        self.assertIn("refused", again.exception.extra)
        r = partdesign.export(self.st, p, out, strict=False)
        self.assertTrue(Path(r["fcstd"]).is_file())
        self.assertFalse(pending.exists())
        self.assertEqual(list(out.parent.rglob("__pycache__")) + list(out.parent.rglob("*.pyc")), [])

    def test_strict_refuses_a_design_of_several_solids(self):
        from form.studio import StudioError
        src = '''
from build123d import Box, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    solids = 2
    params = [Param("gap", "Gap", 10, 5, 20, 1, "mm")]

    @feature("Blocks")
    def blocks(self, v, body):
        return Pos(10, 10, 5) * Box(20, 20, 10) + Pos(40 + v["gap"], 10, 5) * Box(20, 20, 10)
'''
        p = self.st.create_design("Strict parts", src, purpose="model")
        with self.assertRaises(StudioError) as cm:
            partdesign.export(self.st, p, self.out / "strict_parts.FCStd")
        self.assertIn("2 PartDesign Bodies", str(cm.exception))

    def test_kept_script_rebuilds_without_the_steps_and_saves_every_state(self):
        """The kept script needs nothing but FreeCAD: with the steps folder gone it writes the file again, and the
        edited state too (a Params cell set, recomputed, saved next to it), which matches Form Studio's build at
        that value."""
        import subprocess
        from form import modelling
        p = modelling.start_from_sketch(self.st, "Plate states", RECT, "extrude", depth=8)
        p = self.add(p, "hole", [{"at": [15, 20, 8]}], standard="clearance", size="M3")
        out = self.out / "states" / "plate.FCStd"
        r = partdesign.export(self.st, p, out, states=[{"file": "plate_w80.FCStd", "values": {"extrude_1_w": 80}}])
        self.assertTrue(r["lint"]["native_only"], r["lint"])
        st = r["states"][0]
        self.assertLess(st["parity"]["volume_mm3"]["deviation_pct"], 1e-4)
        edited = out.with_name("plate_w80.FCStd")
        self.assertTrue(edited.is_file())
        shutil.rmtree(r["steps_dir"])
        out.unlink()
        edited.unlink()
        run = subprocess.run([FREECAD, r["script"]], capture_output=True, text=True, timeout=300,
                             cwd=str(out.parent))
        res = partdesign.parse(run.stdout + "\n" + run.stderr)
        self.assertTrue(res.get("saved"), res)
        self.assertTrue(out.is_file() and edited.is_file())
        self.assertAlmostEqual(res["states"][0]["freecad"]["bbox"][1][0], 80.0, places=4)
        self.assertEqual(self.baked(self.reopened(out)), [])


    def test_kept_script_exits_non_zero_when_it_writes_nothing(self):
        """The kept script is the answer some readers run on their own (freecadcmd answer.py). When it cannot write
        and verify its file, or a state file, it must fail loudly: exit status 1 and the reasons on stderr. FreeCAD's
        command line exits 0 after an uncaught error, so the script says it itself."""
        import subprocess
        from form import modelling
        p = modelling.start_from_sketch(self.st, "Plate exit", RECT, "extrude", depth=8)
        out = self.out / "exit" / "plate.FCStd"
        r = partdesign.export(self.st, p, out, states=[{"file": "plate_w80.FCStd", "values": {"extrude_1_w": 80}}])
        script = Path(r["script"])
        ok = subprocess.run([FREECAD, str(script)], capture_output=True, text=True, timeout=300, cwd=str(out.parent))
        self.assertEqual(ok.returncode, 0, ok.stdout[-800:] + ok.stderr[-800:])
        self.assertTrue(partdesign.parse(ok.stdout + "\n" + ok.stderr).get("saved"))
        cases = {
            # the file cannot be written: its folder would have to be inside a file
            "no file": lambda t: t.replace('"fcstd": "plate.FCStd"', '"fcstd": "plate.FCStd/plate.FCStd"'),
            # the part built is not the design (a parameter changed in the plan): strict, so nothing is written
            "wrong part": lambda t: t.replace('"value": 60.0', '"value": 70.0', 1),
            # a state whose values break the part: FreeCAD saves it, but with no valid solid in it
            "broken state": lambda t: t.replace('"extrude_1_w": 80.0', '"extrude_1_w": -5.0'),
        }
        for name, change in cases.items():
            with self.subTest(name):
                bad = script.with_name(f"bad_{name.replace(' ', '_')}.py")
                text = script.read_text(encoding="utf-8")
                text = change(text)
                self.assertNotEqual(text, script.read_text(encoding="utf-8"))
                bad.write_text(text, encoding="utf-8")
                for cmd in ([FREECAD, str(bad)],
                            [FREECAD, "-c", f"import runpy; runpy.run_path({str(bad)!r}, run_name='__main__')"]):
                    run = subprocess.run(cmd, capture_output=True, text=True, timeout=300, cwd=str(out.parent))
                    said = partdesign.parse(run.stdout + "\n" + run.stderr)
                    self.assertNotEqual(run.returncode, 0, f"{name}: exited 0 ({said.get('failed') or said.get('error')})")
                    self.assertIn("PartDesign export FAILED", run.stderr)
                    self.assertTrue(said.get("failed") or not said.get("ok"), said)

    def test_a_sketch_groove_exports_as_one_native_groove(self):
        """add_feature(kind="groove"): a half section turned about an axis and cut from the part, built in the kernel
        and exported as one native PartDesign::Groove (its angle bound to the sheet)."""
        from form import modelling
        hub = {"plane": {"datum": "XZ", "offset": 0}, "points": [[0, 0], [20, 0], [20, 30], [0, 30]], "fixed": [0],
               "entities": RECT["entities"],
               "constraints": RECT["constraints"][:4] + [{"k": "length", "e": [0], "value": 20, "name": "r"},
                                                         {"k": "length", "e": [1], "value": 30, "name": "h"}]}
        p = modelling.start_from_sketch(self.st, "Grooved hub", hub, "revolve", axis_entity=3, angle=360)
        notch = {"plane": {"datum": "XZ", "offset": 0},
                 "points": [[17, 12], [21, 12], [21, 16], [17, 16], [0, 0], [0, 40]], "fixed": [0, 4, 5],
                 "entities": RECT["entities"] + [{"k": "line", "p": [4, 5], "construction": True}],
                 "constraints": RECT["constraints"][:4] + [{"k": "length", "e": [0], "value": 4, "name": "w"},
                                                           {"k": "length", "e": [1], "value": 4, "name": "d"}]}
        before = self.st.rev(p)
        p = self.add(p, "groove", None, sketch=notch, axis_entity=4, angle=360)
        self.assertGreater(self.st.rev(p)["n"], before["n"])
        rows = {}
        out = self.out / "grooved_hub.FCStd"
        r = partdesign.export(self.st, p, out)
        rows = {f["feature"]: f for f in r["features"]}
        g = [f for f in rows.values() if f["planned"] == "groove"]
        self.assertEqual(len(g), 1, r["features"])
        self.assertEqual(g[0]["status"], "native")
        self.assertIn(g[0]["feature"] + "_angle", r["params_bound"])
        objs = self.reopened(out)
        self.assertEqual([t for _n, t, _v in objs].count("PartDesign::Groove"), 1)
        self.assertEqual(self.baked(objs), [])
        self.same(r)


if __name__ == "__main__":
    unittest.main()
