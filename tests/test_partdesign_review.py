"""The FreeCAD PartDesign export as the launch review left it (form/partdesign.py, form/partdesign_fc.py).

A step that returns an equal solid changes nothing (empty, never frozen); each step is measured against what it
changes, so a small pocket on a large plate cannot pass when FreeCAD leaves it out or turns it into a boss; a design
of several solids is refused under strict before FreeCAD runs; a refused or failed export leaves the previous one
(file, script, steps) as it was; nothing is reported written when FreeCAD saved nothing or saved an empty Body; a
state's file stays next to the export; the project's name cannot break the script's comment line.

The tests that need FreeCAD's command line are skipped when it is absent; the rest stand FreeCAD's runs in."""
import ast
import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

TMP = tempfile.mkdtemp(prefix="form-partdesign-review-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import cad_bridges, partdesign  # noqa: E402

FREECAD = os.environ.get("FORM_FREECADCMD") or cad_bridges.find_freecad({})

HEAD = '''
from build123d import Box, Cylinder, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
'''

BLOCK = HEAD + '''    params = [Param("w", "Width", 40, 20, 80, 1, "mm")]

    @feature("Block")
    def block(self, v, body):
        return Pos(v["w"] / 2, 15, 5) * Box(v["w"], 30, 10)
'''

SAME = BLOCK + '''
    @feature("Same")
    def same(self, v, body):
        return Pos(0, 0, 0) * body                  # a new object, the same solid
'''

POCKET = HEAD + '''    params = [Param("d", "Pocket", 2.4, 1, 5, 0.1, "mm")]

    @feature("Plate")
    def plate(self, v, body):
        return Pos(100, 100, 5) * Box(200, 200, 10)

    @feature("Pocket")
    def pocket(self, v, body):
        return body - Pos(50, 50, 8.5) * Cylinder(v["d"] / 2, 3)
'''

TWO = HEAD + '''    solids = 2
    params = [Param("gap", "Gap", 10, 5, 20, 1, "mm")]

    @feature("Blocks")
    def blocks(self, v, body):
        return Pos(10, 10, 5) * Box(20, 20, 10) + Pos(40 + v["gap"], 10, 5) * Box(20, 20, 10)
'''

FROZEN = '''
from build123d import Box, Pos, Sphere, scale
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    params = [Param("w", "Width", 60, 40, 80, 1, "mm")]

    @feature("Plate")
    def plate(self, v, body):
        return Pos(v["w"] / 2, 20, 5) * Box(v["w"], 40, 10)

    @feature("Dent")
    def dent(self, v, body):
        return body - Pos(30, 20, 10) * scale(Sphere(5), (1, 2, 0.6))
'''


class Studio(unittest.TestCase):
    """With Form Studio's kernel; FreeCAD's runs stood in where the case is about what Form Studio does with them."""

    @classmethod
    def setUpClass(cls):
        from form import config
        from form.studio import Studio as S
        cls.st = S(config.load())
        cls.out = Path(TMP) / "exports"

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def design(self, name, src):
        return self.st.create_design(name, src, purpose="model")

    def fake(self, *runs):
        """run_freecad stood in by these results, one per run; each may be a function of the script path."""
        it = iter(runs)

        def run(exe, script, timeout=0):
            r = next(it)
            return r(Path(script)) if callable(r) else r
        return mock.patch.object(partdesign, "run_freecad", side_effect=run)

    def exe(self):
        return mock.patch.object(cad_bridges, "freecad", return_value="/usr/bin/false")

    def checked(self, ok_steps=True):
        return {"ok": True, "steps": [], "lint": {"native_only": True, "problems": []}, "bound": [], "decisions": {}}

    def test_strict_refuses_several_solids_before_freecad_runs(self):
        from form.studio import StudioError
        p = self.design("Review two", TWO)
        out = self.out / "two" / "two.FCStd"
        with self.exe(), mock.patch.object(partdesign, "run_freecad",
                                           side_effect=AssertionError("FreeCAD must not run")):
            with self.assertRaises(StudioError) as cm:
                partdesign.export(self.st, p, out)
        e = cm.exception
        self.assertIn("2 separate solids", str(e))
        self.assertIn("strict=False", e.hint)
        self.assertIn("one Body", e.hint)
        self.assertEqual(e.extra.get("parts"), 2)
        self.assertFalse(out.exists())
        self.assertFalse(out.with_suffix(".py").exists())
        self.assertFalse((out.parent / "two_pending").exists())

    def test_nothing_saved_is_never_reported_written(self):
        """strict: FreeCAD's final run refused to save (strict_failed, ok true): an error, never a report."""
        from form.studio import StudioError
        p = self.design("Review unsaved", BLOCK)
        out = self.out / "unsaved" / "u.FCStd"
        final = {"ok": True, "saved": False, "strict_failed": True, "steps": [],
                 "lint": {"native_only": False, "problems": ["2 PartDesign Bodies carry geometry"]}}
        with self.exe(), self.fake(self.checked(), final):
            with self.assertRaises(StudioError) as cm:
                partdesign.export(self.st, p, out)
        self.assertIn("did not save", str(cm.exception))
        self.assertIn("--not-strict", cm.exception.hint)
        self.assertFalse(out.exists())

    def test_an_empty_body_is_never_a_success_without_strict(self):
        """strict=False: FreeCAD saved a file whose Body has no solid (final_dev 1, or no solid at all)."""
        from form.studio import StudioError
        p = self.design("Review empty", BLOCK)
        for dev, vol in ((1.0, 0.0), (None, None)):
            out = self.out / "empty" / "e.FCStd"

            def saved(script, dev=dev, vol=vol):
                (script.parent / "e.FCStd").write_bytes(b"PK")
                return {"ok": True, "saved": True, "file": str(script.parent / "e.FCStd"), "steps": [],
                        "final_dev": dev, "freecad": None if vol is None else {"volume": vol},
                        "lint": {"native_only": True, "problems": []}}
            with self.exe(), self.fake(self.checked(), saved):
                with self.assertRaises(StudioError) as cm:
                    partdesign.export(self.st, p, out, strict=False)
            self.assertIn("not the design", str(cm.exception))
            self.assertFalse(out.exists(), dev)

    def test_a_refused_export_leaves_the_previous_one_as_it_was(self):
        """A good export, then one refused into the same file name: the file, its script and its steps folder are
        the first export's, byte for byte."""
        from form.studio import StudioError
        out = self.out / "keep" / "k.FCStd"
        good = self.design("Review keep", BLOCK)

        def saved(script):
            (script.parent / "k.FCStd").write_bytes(b"first export")
            return {"ok": True, "saved": True, "file": str(script.parent / "k.FCStd"), "steps": [],
                    "final_dev": 0.0, "freecad": {"volume": 12000.0, "bbox": [[0, 0, 0], [40, 30, 10]], "faces": 6,
                                                  "solids": 1, "valid": True},
                    "lint": {"native_only": True, "problems": []}}
        with self.exe(), self.fake(self.checked(), saved):
            r = partdesign.export(self.st, good, out)
        self.assertEqual(r["fcstd"], str(out.resolve()))
        steps = out.parent / "k_steps"
        before = {f.name: f.read_bytes() for f in [out, out.with_suffix(".py"), *sorted(steps.iterdir())]}
        self.assertTrue(any(n.endswith(".brep") for n in before))
        self.assertFalse((out.parent / "k_pending").exists())

        bad = self.design("Review refused", FROZEN)
        refused = {"ok": True, "lint": {"native_only": False, "problems": ["a frozen tool"]}, "bound": [],
                   "steps": [{"i": 0, "status": "native"}, {"i": 1, "status": "frozen", "tried": ["no route"]}]}
        with self.exe(), self.fake(refused):
            with self.assertRaises(StudioError) as cm:
                partdesign.export(self.st, bad, out)
        self.assertIn("strict=False", str(cm.exception))
        self.assertIn("--not-strict", str(cm.exception))
        after = {f.name: f.read_bytes() for f in [out, out.with_suffix(".py"), *sorted(steps.iterdir())]}
        self.assertEqual(after, before)
        kept = Path(cm.exception.extra["script"])                   # the failing script, kept apart for a look
        self.assertTrue(kept.is_file())
        self.assertNotEqual(kept, out.with_suffix(".py"))

    def test_the_kept_scripts_own_failure_is_respected(self):
        """REVIEW: the kept script exits 1 with `failed` (a state file that does not open, an edit not applied): the
        export is an error, nothing is moved next to the file."""
        from form.studio import StudioError
        p = self.design("Review failed", BLOCK)
        out = self.out / "failed" / "f.FCStd"

        def saved(script):
            (script.parent / "f.FCStd").write_bytes(b"PK")
            return {"ok": True, "saved": True, "file": str(script.parent / "f.FCStd"), "steps": [],
                    "final_dev": 0.0, "freecad": {"volume": 12000.0, "bbox": [[0, 0, 0], [40, 30, 10]], "faces": 6,
                                                  "solids": 1, "valid": True},
                    "lint": {"native_only": True, "problems": []}, "failed": ["s.FCStd holds no solid"]}
        with self.exe(), self.fake(self.checked(), saved):
            with self.assertRaises(StudioError) as cm:
                partdesign.export(self.st, p, out)
        self.assertIn("s.FCStd holds no solid", str(cm.exception))
        self.assertEqual(cm.exception.extra.get("failed"), ["s.FCStd holds no solid"])
        self.assertFalse(out.exists())
        self.assertFalse(out.with_suffix(".py").exists())

    def test_a_state_file_stays_next_to_the_export(self):
        from form.studio import StudioError
        p = self.design("Review states", BLOCK)
        outside = Path(TMP) / "outside.FCStd"
        for name in ("../outside.FCStd", str(outside), "sub/x.FCStd", "s.FCStd".replace(".FCStd", ".step"), "s.FCStd\\..\\x.FCStd"):
            with self.exe(), mock.patch.object(partdesign, "run_freecad",
                                               side_effect=AssertionError("FreeCAD must not run")):
                with self.assertRaises(StudioError, msg=name):
                    partdesign.export(self.st, p, self.out / "states" / "s.FCStd",
                                      states=[{"file": name, "values": {"w": 50}}])
        self.assertFalse(outside.exists())


class Script(unittest.TestCase):
    def test_a_name_with_a_newline_stays_in_the_comment(self):
        plan = {"steps": [], "params": [], "fcstd": "x.FCStd", "final_brep": "f.brep", "doc": "X", "label": "X"}
        text = partdesign.script_text(plan, "Bracket\nimport os; os.remove('x')\r end")
        ast.parse(text)
        line = text.splitlines()[1]
        self.assertTrue(line.startswith("# ") and "Bracket import os" in line, line)
        self.assertFalse(any("os.remove" in x and not x.startswith("#") for x in text.splitlines()))

    def test_freecad_side_keeps_a_state_next_to_the_file(self):
        src = (ROOT / "form" / "partdesign_fc.py").read_text(encoding="utf-8")
        self.assertIn("os.path.basename(str(state[\"file\"])", src)


class FakeDoc:
    def __init__(self, name, path):
        self.Name, self.FileName, self.Objects = name, path, []

    def recompute(self):
        pass

    def getObject(self, name):
        return None


class InFreeCADWindow(unittest.TestCase):
    """REVIEW: run as a macro in FreeCAD's window, the export's own document is still open; checking the saved file
    again must neither close nor change it (a copy is opened and closed instead)."""

    def test_check_file_never_closes_a_document_it_did_not_open(self):
        from form import partdesign_fc as fc
        d = Path(tempfile.mkdtemp(prefix="form-pd-gui-"))
        self.addCleanup(shutil.rmtree, d, True)
        path = d / "part.FCStd"
        path.write_bytes(b"PK saved")
        mine = FakeDoc("Mine", str(path))
        opened, closed = [], []
        docs = {"Mine": mine}

        def open_document(p):
            opened.append(p)
            doc = FakeDoc(f"Doc{len(opened)}", p)
            docs[doc.Name] = doc
            return doc

        def close_document(name):
            closed.append(name)
            docs.pop(name)

        app = types.SimpleNamespace(listDocuments=lambda: dict(docs), openDocument=open_document,
                                    closeDocument=close_document, GuiUp=1)
        shape = mock.Mock(Solids=[1], Volume=10.0)
        shape.isNull.return_value, shape.isValid.return_value = False, True
        with mock.patch.dict(sys.modules, {"FreeCAD": app}), mock.patch.object(fc, "_solid_of", return_value=shape):
            self.assertEqual(fc.check_file(str(path)), [])
        self.assertNotIn("Mine", closed)
        self.assertIn("Mine", docs)
        self.assertEqual(len(opened), 1)
        self.assertNotEqual(Path(opened[0]).resolve(), path.resolve())       # a copy, not the open file
        self.assertFalse(Path(opened[0]).exists())                            # and the copy is gone
        self.assertEqual(closed, ["Doc1"])
        opened.clear(), closed.clear()
        docs.pop("Mine")                                                      # not open: the file itself
        with mock.patch.dict(sys.modules, {"FreeCAD": app}), mock.patch.object(fc, "_solid_of", return_value=shape):
            self.assertEqual(fc.check_file(str(path)), [])
        self.assertEqual((opened, closed), ([str(path)], ["Doc1"]))


@unittest.skipUnless(FREECAD, "FreeCAD's command line (freecadcmd) is not installed")
class InFreeCAD(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from form import config
        from form.studio import Studio as S
        cls.st = S(config.load())
        cls.out = Path(TMP) / "fc"

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_a_small_pocket_on_a_large_plate_is_measured_against_itself(self):
        """|A xor E| over the step's own change: FreeCAD's pocket left out, or turned into a boss, is a deviation of
        about 1, where over the plate's volume it was 3e-5 and passed; the right pocket passes."""
        probe = Path(TMP) / "probe_dev.py"
        probe.write_text(
            "import json, sys\n"
            f"sys.path.insert(0, {str(ROOT / 'form')!r})\n"
            "import FreeCAD as App, Part\n"
            "import partdesign_fc as fc\n"
            "plate = Part.makeBox(200, 200, 10)\n"
            "cyl = lambda z: Part.makeCylinder(1.2, 3, App.Vector(50, 50, z))\n"
            "want = plate.cut(cyl(7))\n"
            "good = Part.makeBox(200, 200, 10).cut(cyl(7))\n"
            "missing = plate.copy()\n"
            "boss = plate.fuse(cyl(10))\n"
            "out = {k: fc._dev(a, want, plate) for k, a in (('good', good), ('missing', missing), ('boss', boss))}\n"
            "out['whole_body_missing'] = fc._dev(missing, want)\n"
            "out['tol'] = fc.TOL\n"
            "print('DEV ' + json.dumps(out))\n", encoding="utf-8")
        run = subprocess.run([FREECAD, "-c", f"exec(open({str(probe)!r}).read())"], capture_output=True, text=True,
                             timeout=300)
        line = next((x for x in run.stdout.splitlines() if x.startswith("DEV ")), None)
        self.assertIsNotNone(line, run.stdout[-800:] + run.stderr[-800:])
        d = json.loads(line[4:])
        self.assertLessEqual(d["good"], d["tol"], d)
        self.assertGreater(d["missing"], 0.5, d)
        self.assertGreater(d["boss"], 0.5, d)
        self.assertLess(d["whole_body_missing"], d["tol"], d)           # why the step's own change is the measure

    def test_a_small_real_pocket_exports_native(self):
        p = self.st.create_design("Review pocket", POCKET, purpose="model")
        r = partdesign.export(self.st, p, self.out / "pocket.FCStd")
        rows = {f["feature"]: f for f in r["features"]}
        self.assertIn(rows["pocket"]["status"], ("native", "decomposed"), rows["pocket"])
        self.assertTrue(rows["pocket"]["editable"])
        self.assertTrue((self.out / "pocket.FCStd").is_file())

    def test_a_step_that_returns_an_equal_solid_is_empty(self):
        """Before: the equal new solid went through the routes, came back frozen, and strict refused the design."""
        p = self.st.create_design("Review same", SAME, purpose="model")
        r = partdesign.export(self.st, p, self.out / "same.FCStd")
        rows = {f["feature"]: f for f in r["features"]}
        self.assertEqual(rows["same"]["status"], "empty", rows["same"])
        self.assertEqual(r["refused"], [])
        self.assertTrue((self.out / "same.FCStd").is_file())
        self.assertFalse((self.out / "same_pending").exists())


if __name__ == "__main__":
    unittest.main()
