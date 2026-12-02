"""Pre-launch review fixes in the FreeCAD PartDesign lint (form/fcstd_lint.py).

Without FreeCAD: dimension names read as words (an "angle" inside "rectangle_width" is not an angle), an integer is a
count only when the name says so, the candidate cap shares fairly between objects, an unreadable --dims @file is a
clean JSON error, and a .FCStd holding Python-backed objects is refused before FreeCAD starts. The test files are
zips written here with a Document.xml shaped like the ones FreeCAD 1.x saves.
With FreeCAD's command line (skipped when it is absent): a file FreeCAD itself saved with a FeaturePython is refused,
and a plain PartDesign file it saved passes the pre-scan.
"""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FORM_SKIP_UI", "1")

from form import cad_bridges, fcstd_lint  # noqa: E402

FC = cad_bridges.find_freecad()
NO_FC = "/nonexistent/freecadcmd"

DOC = '''<?xml version='1.0' encoding='utf-8'?>
<Document SchemaVersion="4" ProgramVersion="1.0.0" FileVersion="1">
    <Objects Count="__N__">
__OBJECTS__
    </Objects>
    <ObjectData Count="__N__">
__DATA__
    </ObjectData>
</Document>
'''


def fcstd(path: Path, objects, doctype: str = "") -> Path:
    """A .FCStd: objects are (name, type, proxy) with proxy None or (module, class)."""
    heads, data = [], []
    for name, typ, proxy in objects:
        heads.append(f'        <Object type="{typ}" name="{name}" id="1" />')
        props = ""
        if proxy is not None:
            mod, cls = proxy
            props = ('                <Property name="Proxy" type="App::PropertyPythonObject">\n'
                     f'                    <Python value="e30=" encoded="yes" module="{mod}" class="{cls}"/>\n'
                     '                </Property>\n')
        data.append(f'        <Object name="{name}">\n            <Properties Count="1">\n'
                    f'                <Property name="Label" type="App::PropertyString">'
                    f'<String value="{name}"/></Property>\n{props}            </Properties>\n        </Object>')
    xml = (DOC.replace("__N__", str(len(objects))).replace("__OBJECTS__", "\n".join(heads))
           .replace("__DATA__", "\n".join(data)))
    if doctype:
        xml = xml.replace("<Document ", doctype + "\n<Document ", 1)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Document.xml", xml)
    return path


CLEAN = [("Body", "PartDesign::Body", None), ("Sketch", "Sketcher::SketchObject", None),
         ("Pad", "PartDesign::Pad", None)]


class PythonPreScan(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="form-fcstd-review-"))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_feature_python_is_refused_before_freecad_starts(self):
        p = fcstd(self.dir / "evil.FCStd", CLEAN + [("Scripted", "Part::FeaturePython", ("payload", "Box")),
                                                     ("Plain", "App::FeaturePython", None)])
        with self.assertRaises(fcstd_lint.LintError) as e:
            fcstd_lint.collect(p, exe=NO_FC)                 # a missing freecadcmd proves FreeCAD never started
        msg = str(e.exception)
        self.assertIn("Python-backed", msg)
        self.assertIn("Scripted (Part::FeaturePython, Python payload.Box)", msg)
        self.assertIn("Plain (App::FeaturePython)", msg)
        self.assertIn("Modules it would import: payload", msg)
        self.assertIn("allow_python=True", e.exception.hint)
        with self.assertRaises(fcstd_lint.LintError) as e:   # the same through inspect, the MCP tool's entry point
            fcstd_lint.inspect(p, exe=NO_FC)
        self.assertIn("Python-backed", str(e.exception))

    def test_proxy_on_a_non_python_type_and_partdesign_feature_python(self):
        p = fcstd(self.dir / "proxy.FCStd", CLEAN + [("Odd", "App::DocumentObjectGroup", ("grp", "G")),
                                                      ("PD", "PartDesign::FeaturePython", None)])
        rows = {r["object"]: r for r in fcstd_lint.scan_python(p)}
        self.assertEqual(set(rows), {"Odd", "PD"})
        self.assertEqual((rows["Odd"]["module"], rows["Odd"]["class"]), ("grp", "G"))
        self.assertEqual(rows["PD"]["type"], "PartDesign::FeaturePython")

    def test_clean_file_passes_the_scan_and_reaches_freecad(self):
        p = fcstd(self.dir / "clean.FCStd", CLEAN)
        self.assertEqual(fcstd_lint.scan_python(p), [])
        with self.assertRaises(fcstd_lint.LintError) as e:
            fcstd_lint.collect(p, exe=NO_FC)
        self.assertIn("FreeCAD could not start", str(e.exception))

    def test_opt_in_skips_the_refusal(self):
        p = fcstd(self.dir / "trusted.FCStd", CLEAN + [("Scripted", "Part::FeaturePython", ("mine", "Box"))])
        with self.assertRaises(fcstd_lint.LintError) as e:
            fcstd_lint.collect(p, exe=NO_FC, allow_python=True)
        self.assertIn("FreeCAD could not start", str(e.exception))
        with self.assertRaises(fcstd_lint.LintError) as e:
            fcstd_lint.inspect(p, exe=NO_FC, allow_python=True)
        self.assertIn("FreeCAD could not start", str(e.exception))

    def test_cli_refuses_and_flag_passes_through(self):
        p = fcstd(self.dir / "evil.FCStd", CLEAN + [("Scripted", "Part::FeaturePython", ("payload", "Box"))])
        buf = StringIO()
        with mock.patch.dict(os.environ, {"FORM_FREECADCMD": NO_FC}), redirect_stdout(buf):
            rc = fcstd_lint.main([str(p)])
        self.assertEqual(rc, 2)
        self.assertIn("Python-backed", json.loads(buf.getvalue())["error"]["message"])
        with mock.patch.object(fcstd_lint, "collect", side_effect=fcstd_lint.LintError("stop")) as c, \
                redirect_stdout(StringIO()):
            self.assertEqual(fcstd_lint.main([str(p), "--allow-python"]), 2)
        self.assertIs(c.call_args.kwargs["allow_python"], True)

    def test_files_that_cannot_be_checked_are_refused(self):
        notzip = self.dir / "plain.FCStd"
        notzip.write_text("<Document/>", encoding="utf-8")
        nodoc = self.dir / "nodoc.FCStd"
        with zipfile.ZipFile(nodoc, "w") as z:
            z.writestr("other.xml", "<x/>")
        bomb = fcstd(self.dir / "dtd.FCStd", CLEAN, doctype='<!DOCTYPE d [<!ENTITY a "aaaa">]>')
        broken = self.dir / "broken.FCStd"
        with zipfile.ZipFile(broken, "w") as z:
            z.writestr("Document.xml", "<Document><Objects>")
        for p, words in ((notzip, "zip"), (nodoc, "no Document.xml"), (bomb, "DTD"), (broken, "well-formed")):
            with self.assertRaises(fcstd_lint.LintError) as e:
                fcstd_lint.collect(p, exe=NO_FC)
            self.assertIn(words, str(e.exception), p.name)

    def _refused(self, p, words):
        with self.assertRaises(fcstd_lint.LintError) as e:
            fcstd_lint.collect(p, exe=NO_FC)             # never "FreeCAD could not start": refused before
        self.assertIn(words, str(e.exception), p.name)

    def test_a_default_namespace_cannot_hide_a_proxy(self):
        p = fcstd(self.dir / "ns.FCStd", CLEAN + [("Odd", "App::DocumentObjectGroup", ("payload", "G"))])
        with zipfile.ZipFile(p) as z:
            xml = z.read("Document.xml").decode()
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("Document.xml", xml.replace("<Document ", '<Document xmlns="urn:x" ', 1))
        self._refused(p, "namespace")

    def test_a_prefixed_python_element_cannot_hide_a_proxy(self):
        p = fcstd(self.dir / "pfx.FCStd", CLEAN + [("Odd", "App::DocumentObjectGroup", ("payload", "G"))])
        with zipfile.ZipFile(p) as z:
            xml = z.read("Document.xml").decode()
        xml = xml.replace("<Document ", '<Document xmlns:p="urn:x" ', 1).replace("<Python ", "<p:Python ")
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("Document.xml", xml)
        self._refused(p, "namespace")
        unbound = self.dir / "unbound.FCStd"           # a prefix with no declaration is not XML at all
        with zipfile.ZipFile(unbound, "w") as z:
            z.writestr("Document.xml", xml.replace(' xmlns:p="urn:x"', "", 1))
        self._refused(unbound, "well-formed")

    def test_two_document_entries_are_refused(self):
        evil = fcstd(self.dir / "evil.FCStd", CLEAN + [("S", "Part::FeaturePython", ("payload", "Box"))])
        with zipfile.ZipFile(evil) as z:
            bad = z.read("Document.xml")
        p = fcstd(self.dir / "two.FCStd", CLEAN)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")              # zipfile warns about the duplicate name
            with zipfile.ZipFile(p, "a") as z:
                z.writestr("Document.xml", bad)
        self._refused(p, "2 Document.xml")
        odd = self.dir / "odd.FCStd"
        with zipfile.ZipFile(odd, "w") as z:
            z.writestr("Document.xml", "<Document/>")
            z.writestr("./document.XML", bad)
        self._refused(odd, "2 Document.xml")

    def test_a_type_from_a_foreign_module_is_refused(self):
        """FreeCAD imports the module of a type it does not know: "this::Foo" would run `import this`."""
        p = fcstd(self.dir / "this.FCStd", CLEAN + [("Foo", "this::Foo", None)])
        rows = {r["object"]: r for r in fcstd_lint.scan_python(p)}
        self.assertEqual(rows["Foo"]["module"], "this")
        self._refused(p, "Modules it would import: this")
        prop = self.dir / "prop.FCStd"                   # a property's type is read the same way
        with zipfile.ZipFile(fcstd(self.dir / "base.FCStd", CLEAN)) as z:
            xml = z.read("Document.xml").decode()
        with zipfile.ZipFile(prop, "w") as z:
            z.writestr("Document.xml", xml.replace('type="App::PropertyString"', 'type="evil::PropertyX"', 1))
        self._refused(prop, "evil")

    def test_freecad_opens_a_copy_of_exactly_what_was_scanned(self):
        p = fcstd(self.dir / "clean.FCStd", CLEAN)
        with zipfile.ZipFile(p, "a") as z:
            z.writestr("Body.Shape.brp", b"brep")
        scanned = zipfile.ZipFile(p).read("Document.xml")
        seen = {}

        def fake_run(argv, **kw):
            src = Path(argv[1]).read_text(encoding="utf-8")
            target = Path(json.loads(ast.literal_eval(src.split("ARGS = json.loads(", 1)[1].split("\n", 1)[0][:-1]))["path"])
            self.assertNotEqual(target, p.resolve())
            with zipfile.ZipFile(target) as z:
                seen["names"] = z.namelist()
                seen["doc"] = z.read("Document.xml")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with mock.patch.object(fcstd_lint.subprocess, "run", fake_run), \
                self.assertRaises(fcstd_lint.LintError):
            fcstd_lint.collect(p, exe="/fake/freecadcmd")
        self.assertEqual(seen["doc"], scanned)
        self.assertEqual(sorted(seen["names"]), ["Body.Shape.brp", "Document.xml"])

    def test_read_is_capped(self):
        p = fcstd(self.dir / "big.FCStd", CLEAN)
        self.assertEqual(fcstd_lint.scan_python(p), [])
        with self.assertRaises(fcstd_lint.LintError) as e:
            fcstd_lint.scan_python(p, cap=64)
        self.assertIn("larger than 64 bytes", str(e.exception))
        with mock.patch.object(fcstd_lint, "SCAN_CAP", 64), self.assertRaises(fcstd_lint.LintError) as e:
            fcstd_lint.collect(p, exe=NO_FC)
        self.assertIn("not checked", str(e.exception))


def facts(*objs):
    return {"ok": True, "objects": list(objs)}


def sketch(name, circles=(), segments=(), constraints=()):
    return {"name": name, "label": name, "type": "Sketcher::SketchObject", "state": [], "parents": [],
            "sketch": {"circles": list(circles), "arcs": [], "segments": list(segments),
                       "constraints": list(constraints)}}


class DimensionMatching(unittest.TestCase):
    def test_angle_is_a_word_not_a_substring(self):
        f = facts(sketch("S", segments=[{"i": 0, "len": 30.0, "a": [0, 0, 0], "b": [30, 0, 0]},
                                        {"i": 1, "len": 10.0, "a": [30, 0, 0], "b": [30 + 5, 8.660254037844386, 0]}]))
        rows = {r["name"]: r for r in fcstd_lint.check_dimensions(f, {"rectangle_width": 30, "triangle side": 60,
                                                                        "draft_angle": 60, "DraftAngle": 60})}
        self.assertEqual(rows["rectangle_width"]["kind"], "any")
        self.assertIs(rows["rectangle_width"]["carried"], True)
        self.assertIn("line 0 length", rows["rectangle_width"]["where"][0]["at"])
        self.assertEqual(rows["triangle side"]["kind"], "any")       # "angle" inside "triangle" is not an angle
        self.assertIs(rows["triangle side"]["carried"], False)        # no 60 mm length in the sketch
        for n in ("draft_angle", "DraftAngle"):
            self.assertEqual(rows[n]["kind"], "angle")
            self.assertIs(rows[n]["carried"], True)

    def test_name_tokens(self):
        self.assertEqual(fcstd_lint.name_tokens("rectangle_width"), {"rectangle", "width"})
        self.assertEqual(fcstd_lint.name_tokens("DraftAngle"), {"draft", "angle"})
        self.assertEqual(fcstd_lint.name_tokens("n_teeth"), {"n", "teeth"})
        self.assertEqual(fcstd_lint.name_tokens("numHoles-2"), {"num", "holes", "2"})
        self.assertEqual(fcstd_lint.name_tokens("M3 hole"), {"m3", "hole"})

    def test_integer_is_a_count_only_in_a_count_context(self):
        circ = [{"i": i, "r": 2.0, "c": [10 * i, 0, 0]} for i in range(6)]
        f = facts(sketch("S", circles=circ))
        rows = {r["name"]: r for r in fcstd_lint.check_dimensions(f, {"width": 6, "hole_count": 6, "n_holes": 6,
                                                                        "holes": 6, "numHoles": 6})}
        self.assertIs(rows["width"]["carried"], False, rows["width"])  # 6 circles is not a 6 mm width
        self.assertFalse([w for w in rows["width"].get("where", []) if w["kind"] == "count"])
        self.assertTrue(all(n["source"] != "sketch" or "circles of" not in n["at"] for n in rows["width"]["nearest"]))
        for n in ("hole_count", "n_holes", "holes", "numHoles"):
            self.assertEqual(rows[n]["kind"], "count", n)
            self.assertIs(rows[n]["carried"], True, rows[n])
            self.assertIn("6 circles", rows[n]["where"][0]["at"])
        explicit = fcstd_lint.check_dimensions(f, [{"name": "w", "value": 6, "kind": "count"}])[0]
        self.assertIs(explicit["carried"], True)                        # kind count still works with any name

    def test_count_name_does_not_match_a_length(self):
        f = facts(sketch("S", segments=[{"i": 0, "len": 4.0}]))
        row = fcstd_lint.check_dimensions(f, {"bolt count": 4})[0]
        self.assertIs(row["carried"], False, row)                       # a 4 mm line is not 4 bolts

    def test_a_size_word_wins_over_a_count_word(self):
        """"holes_diameter" is a diameter of 4, not four holes."""
        circ = [{"i": i, "r": 2.0, "c": [10 * i, 0, 0]} for i in range(4)]
        f = facts(sketch("S", circles=circ))
        rows = {r["name"]: r for r in fcstd_lint.check_dimensions(f, {"holes_diameter": 4, "boltsPitch": 4,
                                                                        "hole_count": 4})}
        for n in ("holes_diameter", "boltsPitch"):
            self.assertEqual(rows[n]["kind"], "any", n)
            self.assertFalse([w for w in rows[n].get("where", []) if "4 circles" in w["at"]], rows[n])
        self.assertEqual(rows["holes_diameter"]["carried"], True, rows["holes_diameter"])   # the Ø4 circles
        self.assertEqual(rows["hole_count"]["kind"], "count")


class FairCap(unittest.TestCase):
    def big(self):
        segs = [{"i": i, "len": 1.0 + i * 1e-3} for i in range(5000)]
        heavy = sketch("Heavy", segments=segs, constraints=[{"i": 9999, "type": "DistanceX", "name": "w",
                                                             "value": 777.0}])
        pad = {"name": "Pad", "label": "Pad", "type": "PartDesign::Pad", "state": [], "parents": [], "base": None,
               "props": {"Length": 12.5, "Type": "Length"}}
        return facts(heavy, pad)

    def test_later_objects_keep_candidates(self):
        cands = fcstd_lint.candidates(self.big())
        self.assertLessEqual(len(cands), 4000)
        self.assertIn("Pad (Pad): Length", [c["at"] for c in cands])
        row = fcstd_lint.check_dimensions(self.big(), {"height": 12.5})[0]
        self.assertIs(row["carried"], True, row)
        self.assertIn("Pad", row["where"][0]["at"])

    def test_set_values_survive_the_cap_within_an_object(self):
        cands = fcstd_lint.candidates(self.big())
        self.assertIn("Heavy: DistanceX constraint 9999 'w'", [c["at"] for c in cands])
        self.assertFalse([c for c in cands if "_prio" in c])

    def test_every_object_gets_a_share(self):
        objs = [sketch(f"S{k}", segments=[{"i": i, "len": float(k * 10000 + i)} for i in range(3000)])
                for k in range(3)]
        cands = fcstd_lint.candidates(facts(*objs), cap=3000)
        self.assertEqual(len(cands), 3000)
        per = {k: sum(1 for c in cands if c["at"].startswith(f"S{k}:")) for k in range(3)}
        self.assertEqual(per, {0: 1000, 1: 1000, 2: 1000})

    def test_no_cap_needed_keeps_everything(self):
        f = facts(sketch("S", segments=[{"i": i, "len": 1.0} for i in range(10)]))
        self.assertEqual(len(fcstd_lint.candidates(f)), 10)


class CliDimsFile(unittest.TestCase):
    def test_missing_dims_file_is_a_json_error(self):
        buf = StringIO()
        with redirect_stdout(buf):
            rc = fcstd_lint.main(["/nonexistent/part.FCStd", "--dims", "@/nonexistent/dims.json"])
        self.assertEqual(rc, 2)
        err = json.loads(buf.getvalue())["error"]
        self.assertIn("--dims could not read /nonexistent/dims.json", err["message"])
        self.assertTrue(err["hint"])


BUILD = r'''
import FreeCAD as App, Part
OUT = __OUT__
class Box:
    def __init__(self, obj):
        obj.Proxy = self
    def execute(self, obj):
        obj.Shape = Part.makeBox(1, 1, 1)
doc = App.newDocument("fp")
o = doc.addObject("Part::FeaturePython", "Scripted"); Box(o)
doc.recompute(); doc.saveAs(OUT + "fp.FCStd")
doc = App.newDocument("pd"); b = doc.addObject("PartDesign::Body", "Body")
f = b.newObject("PartDesign::AdditiveBox", "Box")
doc.recompute(); doc.saveAs(OUT + "pd.FCStd")
'''


@unittest.skipUnless(FC, "FreeCAD's command line (freecadcmd) is not installed")
class WithFreeCAD(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="form-fcstd-review-fc-")
        sc = Path(cls.dir) / "build_fp.py"
        sc.write_text(BUILD.replace("__OUT__", repr(cls.dir + os.sep)), encoding="utf-8")
        home = Path(cls.dir) / "home"
        home.mkdir()
        r = subprocess.run([FC, str(sc)], capture_output=True, text=True, timeout=300, cwd=cls.dir,
                           stdin=subprocess.DEVNULL, env=dict(os.environ, FREECAD_USER_HOME=str(home)))
        assert (Path(cls.dir) / "pd.FCStd").is_file(), (r.stdout or "")[-2000:] + (r.stderr or "")[-2000:]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_freecad_saved_feature_python_is_refused(self):
        with self.assertRaises(fcstd_lint.LintError) as e:
            fcstd_lint.inspect(Path(self.dir) / "fp.FCStd")
        self.assertIn("Scripted (Part::FeaturePython, Python build_fp.Box)", str(e.exception))

    def test_freecad_saved_partdesign_passes(self):
        self.assertEqual(fcstd_lint.scan_python(Path(self.dir) / "pd.FCStd"), [])
        r = fcstd_lint.inspect(Path(self.dir) / "pd.FCStd")
        self.assertEqual(r["body"]["solids"], 1)


if __name__ == "__main__":
    unittest.main()
