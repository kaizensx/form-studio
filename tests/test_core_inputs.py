"""Design core and MCP tools: inputs that used to break a design, lose a file or send an agent to a dead end.

Each case is a report from the 1.0.4 audit: a mistyped parameter that saved a broken design, a project file without
its code, a lifted range that refused the agent's own number, non-Latin reference names that overwrote each other,
dimensioned sentences read as ideas, a settings file that stopped the app, and refusals whose hint led nowhere."""
import asyncio
import atexit
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-core-inputs-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = str(Path(TMP) / "data")
os.environ.setdefault("FORM_SKIP_UI", "1")
os.environ.setdefault("FORM_STATS_ENDPOINT", "off")
os.environ.setdefault("FORM_NO_STATS_THREAD", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import config, formats, lift, recipe_lib, recipe_share, triage  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402

PLATE = '''
from build123d import Box, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Plate"
    params = [Param("w", "Width", 80, 40, 200, 1, "mm", "form", "plate"),
              Param("d", "Hole", 10, 2, 30, 0.1, "mm", "form", "plate")]

    @feature("Plate")
    def plate(self, v, body):
        return Pos(0, 0, 5) * Box(v["w"], 60, 10)
'''

SLOT = '''
from build123d import Box, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class D(FeatureDesign):
    title = "Slotted"
    params = []

    @feature("Body")
    def body(self, v, body):
        return Box(100, 20, 10)

    @feature("Slot")
    def slot(self, v, body):
        return body - Pos(15, 0, 0) * Box(5, 5, 20)
'''


def call(srv, name, args):
    out = asyncio.run(srv.call_tool(name, args))
    blocks = out if isinstance(out, (list, tuple)) else getattr(out, "content", out)
    if isinstance(blocks, tuple):
        blocks = blocks[0]
    return [getattr(b, "text", None) for b in blocks if getattr(b, "text", None)]


def studio(sub: str) -> Studio:
    os.environ["FORM_DATA"] = str(Path(TMP) / sub)
    return Studio(config.load())


# ---- no kernel ---------------------------------------------------------------------------------------------------

class Words(unittest.TestCase):
    def test_dimensioned_sentences_are_a_specification(self):
        for s in ("a bracket 80 x 60 x 20 mm with 4 holes", "a plate with 4 x Ø5.2 on a 60 mm bolt circle",
                  "Ø30 bore, 2.4 mm wall"):
            t = triage.triage(s)
            self.assertEqual(t["route"], "describe", s)
            self.assertGreaterEqual(t["facts"]["dimensions_stated"], 2, s)
        self.assertEqual(triage.triage("a lamp for my desk")["route"], "concepts")

    def test_paths_as_people_paste_them(self):
        f = Path(TMP) / "pasted" / "UPPER.STL"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"solid x\nendsolid x\n")
        self.assertEqual(formats.clean_path(f'"{f}"'), str(f))
        self.assertEqual(formats.clean_path(f.as_uri()), str(f))
        self.assertEqual(triage.triage(f'"{f}"')["input"].get("path"), str(f))
        self.assertEqual(triage.triage(f.as_uri())["input"].get("path"), str(f))
        folder = triage.triage(str(f.parent))
        self.assertEqual(folder["input"]["kind"], "folder")
        self.assertIn("folder", folder["why"])

    def test_a_step_cut_short_is_not_exact_cad(self):
        whole = (b"ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\n#1=MANIFOLD_SOLID_BREP('',#2);\n#3=ADVANCED_FACE('',(),#4,.T.);\n"
                 b"ENDSEC;\nEND-ISO-10303-21;\n")
        d = Path(TMP) / "steps"
        d.mkdir(exist_ok=True)
        (d / "whole.step").write_bytes(whole)
        (d / "cut.step").write_bytes(whole[:60])
        self.assertEqual(triage.triage(str(d / "whole.step"))["route"], "cad_reference")
        cut = triage.triage(str(d / "cut.step"))
        self.assertEqual(cut["route"], "unknown")
        self.assertIn("cut short", cut["why"])

    def test_zip_names_from_macos_are_read_as_utf8(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            info = zipfile.ZipInfo("peça 1.stl")
            z.writestr(info, b"solid x\nendsolid x\n")
        raw = buf.getvalue().replace(b"\x00\x08", b"\x00\x00")       # clear the UTF-8 flag, as macOS zip leaves it
        z = zipfile.ZipFile(io.BytesIO(raw))
        i = z.infolist()[0]
        self.assertFalse(i.flag_bits & 0x800)
        self.assertNotEqual(i.filename, "peça 1.stl")              # Python reads it as cp437
        self.assertEqual(formats.member_name(i), "peça 1.stl")
        p = Path(TMP) / "macos.zip"
        p.write_bytes(raw)
        got = formats.unpack(p, Path(TMP) / "unz")
        self.assertEqual([f["name"] for f in got["files"]], ["peça 1.stl"])

    def test_reference_names_keep_their_letters(self):
        n = Studio._ref_name
        self.assertEqual(n("деталь.stl"), "деталь.stl")
        self.assertEqual(n("крышка.STL"), "крышка.stl")
        self.assertNotEqual(n("peça 1.stl"), n("peço 1.stl"))
        self.assertEqual(n("peça.stl"), "peça.stl")          # macOS NFD becomes NFC
        self.assertEqual(n("a/b\\c:d.stl"), "c_d.stl")
        self.assertEqual(n("CON.stl"), "_CON.stl")
        self.assertEqual(n("???.stl"), "part.stl")


class Settings(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get("FORM_CONFIG")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("FORM_CONFIG", None)
        else:
            os.environ["FORM_CONFIG"] = self.old

    def _load(self, data: bytes | None, folder=False):
        d = Path(tempfile.mkdtemp(dir=TMP))
        f = d / "studio.toml"
        if folder:
            f.mkdir()
        else:
            f.write_bytes(data)
        os.environ["FORM_CONFIG"] = str(f)
        return config.load(), f

    def test_a_bom_is_read_past(self):
        cfg, _f = self._load(b"\xef\xbb\xbf[slicer]\nkind = \"auto\"\n")
        self.assertNotIn("_error", cfg)
        self.assertEqual(cfg["slicer"]["kind"], "auto")

    def test_a_broken_file_starts_on_defaults_and_says_the_line(self):
        cfg, f = self._load(b"[slicer]\nkind = auto\n")
        self.assertIn("line 2", cfg["_error"])
        self.assertEqual(f.read_bytes(), b"[slicer]\nkind = auto\n")         # left as it was
        self.assertEqual(cfg["slicer"], config.DEFAULTS["slicer"])
        cfg, _f = self._load(b"", folder=True)
        self.assertIn("folder", cfg["_error"])


class Lift(unittest.TestCase):
    def test_a_number_written_again_outside_its_lifted_range_widens_it(self):
        s, vals, keys = lift.auto(SLOT)
        self.assertIn("slot_pos_x", keys)
        again, v2, _k = lift.auto(s.replace('Pos(v["slot_pos_x"]', "Pos(500"))
        self.assertEqual(v2["slot_pos_x"], 500.0)
        line = next(x for x in again.splitlines() if "Param('slot_pos_x'" in x or "Param(\"slot_pos_x\"" in x)
        decl = line[line.index("slot_pos_x") - 1:]
        self.assertIn(", 500,", decl.replace(" 500.0,", " 500,"))
        inside, v3, _k = lift.auto(s.replace('Pos(v["slot_pos_x"]', "Pos(20"))
        self.assertEqual(v3["slot_pos_x"], 20.0)
        self.assertIn("Param('slot_pos_x', 'Slot: pos x', 15, -15, 45", inside)   # in range: untouched


class RecipeBase(unittest.TestCase):
    def test_a_feature_design_reads_and_rewrites_as_a_recipe(self):
        meta = recipe_lib.read_python(PLATE)
        self.assertEqual(meta["problems"], [])
        self.assertEqual((meta["class"], meta["params"]), ("Design", 2))
        out = recipe_share.rewrite_python(PLATE, {"w": 120.0}, {}, "Plate 120", "A plate", "# header\n")
        self.assertIn('Param("w", "Width", 120, 40, 200', out)
        self.assertIn('title = "Plate 120"', out)


# ---- with the kernel ---------------------------------------------------------------------------------------------

class Projects(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = studio("projects")

    def test_an_unknown_key_is_refused_before_anything_is_written(self):
        before = sorted(p.name for p in self.st.root.iterdir())
        with self.assertRaises(StudioError) as e:
            self.st.create("Caixa ñ", "storage_box", values={"nope": 1})
        self.assertIn("nope", str(e.exception))
        self.assertIn("get_project", e.exception.hint)
        self.assertEqual(sorted(p.name for p in self.st.root.iterdir()), before)

    def test_a_design_saved_with_a_stray_key_opens_again(self):
        p = self.st.create("Stray", "storage_box")
        f = self.st.dir(p["id"]) / "project.json"
        raw = json.loads(f.read_text(encoding="utf-8"))
        raw["revisions"][0]["values"]["nope"] = 1.0
        f.write_text(json.dumps(raw), encoding="utf-8")
        q = self.st.load(p["id"])
        self.assertNotIn("nope", q["revisions"][0]["values"])
        self.st.head_summary(q)                                        # builds

    def test_unknown_parameter_names_the_design_s_keys(self):
        p = self.st.create("Keys", "storage_box")
        with self.assertRaises(StudioError) as e:
            self.st.preview(p, {"widht": 3})
        self.assertIn("widht", str(e.exception))
        self.assertIn("This design's parameters:", str(e.exception))
        self.assertNotIn("describe_recipe", e.exception.hint)

    def test_a_new_number_drops_the_old_evidence_and_a_bad_source_is_refused(self):
        p = self.st.create("Prov", "storage_box")
        k = next(iter(self.st.rev(p)["values"]))
        v0 = self.st.rev(p)["values"][k]
        p = self.st.commit(p, {k: v0 + 1}, provenance={k: {"source": "measured", "sigma": 0.05}})
        self.assertEqual(self.st.rev(p)["provenance"][k]["source"], "measured")
        with self.assertRaises(StudioError) as e:
            self.st.commit(p, {k: v0 + 2}, provenance={k: {"source": "guess"}})
        self.assertIn("calibrated, assumed", e.exception.hint)
        p = self.st.commit(self.st.load(p["id"]), {k: v0 + 2})
        self.assertEqual(self.st.rev(p)["provenance"][k]["source"], "assumed")

    def test_unknown_project_says_which_id_and_how_to_find_it(self):
        p = self.st.create("Plate tést", "storage_box")
        with self.assertRaises(StudioError) as e:
            self.st.load("no-such-design")
        self.assertIn("no-such-design", str(e.exception))
        self.assertIn("search_projects", e.exception.hint)
        with self.assertRaises(StudioError) as e:
            self.st.load("Plate tést")
        self.assertIn(p["id"], e.exception.hint)

    def test_empty_name_gets_a_name(self):
        p = self.st.create("", "storage_box")
        self.assertTrue(p["name"].strip())


class CodeDesigns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = studio("code")
        cls.pid = cls.st.create_design("Plate", PLATE, purpose="model")["id"]

    def test_the_project_file_carries_the_code_and_imports_anywhere(self):
        from form import bundle
        out = bundle.export_project(self.st, self.pid, Path(TMP) / "plate.formstudio")
        self.assertTrue(any(n.startswith("sources/") for n in zipfile.ZipFile(out).namelist()))
        other = studio("elsewhere")
        got = bundle.import_bytes(other, out.read_bytes())
        self.assertEqual(other.load(got["id"])["recipe"], self.st.load(self.pid)["recipe"])
        fresh = studio("code")                                       # a new process on the same data folder
        self.assertIn(self.st.load(self.pid)["recipe"], fresh.recipes)

    def test_an_old_formproj_of_a_code_design_says_what_is_missing(self):
        buf = io.BytesIO()
        d = self.st.dir(self.pid)
        with zipfile.ZipFile(buf, "w") as z:
            z.write(d / "project.json", "project.json")
        with self.assertRaises(StudioError) as e:
            studio("elsewhere2").import_archive(buf.getvalue())
        self.assertIn("not its code", str(e.exception))
        self.assertIn(".formstudio", e.exception.hint)

    def test_the_archive_route_serves_formstudio_and_keeps_no_copy(self):
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        from form.server import make_handler
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.st))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}/api"
        try:
            with urllib.request.urlopen(f"{base}/projects/{self.pid}/archive", timeout=120) as r:
                data = r.read()
                self.assertIn(".formstudio", r.headers.get("Content-Disposition", ""))
            names = zipfile.ZipFile(io.BytesIO(data)).namelist()
            self.assertIn("manifest.json", names)
            self.assertTrue(any(n.startswith("sources/") and n.endswith(".py") for n in names))
            self.assertEqual([f.name for f in self.st.root.glob("*.formstudio")] + [f.name for f in self.st.root.glob("*.formproj")], [])       # no copy left behind
            req = urllib.request.Request(f"{base}/import", data=data, method="POST",
                                         headers={"Content-Type": "application/octet-stream"})
            with urllib.request.urlopen(req, timeout=120) as r:
                pid = json.loads(r.read())["id"]
            self.assertEqual(self.st.load(pid)["recipe"], self.st.load(self.pid)["recipe"])
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_feature_design_becomes_a_recipe(self):
        res = recipe_share.derive(self.st, self.pid, title="Plate recipe")
        self.assertIn("FeatureDesign", res.get("source") or res.get("code") or json.dumps(res, default=str))

    def test_references_with_non_latin_names_are_both_kept(self):
        import numpy as np
        d = Path(TMP) / "refs"
        d.mkdir(exist_ok=True)

        def cube(path, s):
            from form.recon import mesh as meshmod
            V = np.array([[0, 0, 0], [s, 0, 0], [s, s, 0], [0, s, 0], [0, 0, s], [s, 0, s], [s, s, s], [0, s, s]], float)
            F = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
                          [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])
            meshmod.write_stl(path, V, F) if hasattr(meshmod, "write_stl") else _stl(path, V, F)
        cube(d / "деталь.stl", 20)
        cube(d / "крышка.stl", 10)
        p = self.st.load(self.pid)
        a = self.st.import_reference(p, d / "деталь.stl")
        b = self.st.import_reference(self.st.load(self.pid), d / "крышка.stl")
        self.assertNotEqual(a["file"], b["file"])
        names = {r["file"] for r in self.st.references(self.st.load(self.pid))}
        self.assertTrue({"деталь.stl", "крышка.stl"} <= names, names)

    def test_a_missing_reference_file_is_named_as_missing(self):
        with self.assertRaises(StudioError) as e:
            self.st.create_design("Ref", PLATE, purpose="model", references=["/nope/x.step"])
        self.assertIn("There is no file at", str(e.exception))
        self.assertNotIn("not a format", e.exception.hint)

    def test_unknown_values_in_create_design_are_refused_before_the_build(self):
        n = len(list(self.st.root.iterdir()))
        with self.assertRaises(StudioError) as e:
            self.st.create_design("Bad", PLATE, purpose="model", values={"nope": 1})
        self.assertIn("nope", str(e.exception))
        self.assertEqual(len(list(self.st.root.iterdir())), n)


def _stl(path, V, F):
    with open(path, "w", encoding="ascii") as f:
        f.write("solid x\n")
        for a, b, c in F:
            f.write("facet normal 0 0 0\nouter loop\n")
            for i in (a, b, c):
                f.write(f"vertex {V[i][0]} {V[i][1]} {V[i][2]}\n")
            f.write("endloop\nendfacet\n")
        f.write("endsolid x\n")


class Mcp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = str(Path(TMP) / "mcp")
        from form import mcp_server
        cls.mcp = mcp_server
        cls.srv = mcp_server.build()
        cls.st = mcp_server.studio()
        cls.pid = cls.st.create_design("Plate", PLATE, purpose="model")["id"]

    def refused(self, name, args) -> str:
        from mcp.server.mcpserver.exceptions import ToolError
        with self.assertRaises(ToolError) as e:
            call(self.srv, name, args)
        return str(e.exception)

    def test_describe_recipe_takes_a_project_or_its_source_id(self):
        out = json.loads(call(self.srv, "describe_recipe", {"recipe": self.pid})[0])
        self.assertTrue({"w", "d"} <= {q["key"] for q in out["parameters"]})
        rid = self.st.rid(self.st.load(self.pid))
        out = json.loads(call(self.srv, "describe_recipe", {"recipe": rid})[0])
        self.assertEqual(out["id"], rid)

    def test_create_project_with_an_unknown_key_leaves_no_project(self):
        before = {q["id"] for q in self.st.list()}
        msg = self.refused("create_project", {"name": "Box", "recipe": "storage_box", "values": {"nope": 1}})
        self.assertIn("nope", msg)
        self.assertEqual({q["id"] for q in self.st.list()}, before)

    def test_reconstruct_with_a_mistyped_path_says_the_file_is_missing(self):
        msg = self.refused("reconstruct", {"project_or_file": str(Path(TMP) / "cjk" / "nope.stl")})
        self.assertIn("There is no file at", msg)
        self.assertNotIn("Unknown project", msg)

    def test_a_repeat_is_counted_per_call(self):
        self.mcp.S.pop("refusals", None)
        a = self.refused("get_project", {"project": "no-such-one"})
        self.assertNotIn("same refusal", a)
        b = self.refused("export_project", {"project": "no-such-one"})
        self.assertNotIn("same refusal", b)
        self.assertIn("search_projects", b)
        c = self.refused("get_project", {"project": "no-such-one"})
        self.assertIn("same refusal as before", c)

    def test_engine_refusals_raised_outside_the_worker_keep_their_hint(self):
        msg = self.refused("generate_mesh", {"prompt": "a cube", "provider": "x"})
        self.assertNotIn("could not use this input", msg)
        self.assertIn("Hint:", msg)

    def test_optimize_checks_its_objective_first(self):
        msg = self.refused("optimize", {"project": self.pid, "vary": [], "objective": {}})
        self.assertIn("minimize or maximize", msg)
        self.assertNotIn("StopIteration", msg)

    def test_remove_feature_takes_feature_too(self):
        msg = self.refused("remove_feature", {"project": self.pid, "feature": "nothing_here"})
        self.assertNotIn("Field required", msg)
        self.assertIn("nothing_here", msg)

    def test_estimate_cost_on_a_model_points_to_cost_compare(self):
        msg = self.refused("estimate_cost", {"project": self.pid})
        self.assertIn("cost_compare", msg)
        self.assertNotIn("form run", msg)


if __name__ == "__main__":
    unittest.main()
