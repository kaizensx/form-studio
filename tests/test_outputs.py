"""Deliverables (form/outputs.py): every finished design leaves its files where the person and the agent's reply find
them, for the head revision only.

- the pipeline publishes the head's STEP, STL, OBJ, GLB and 3MF into <project>/outputs/;
- a design of several parts also gets a STEP and STL per part, named by part (kernel _export_parts);
- a new head moves the older revision's files to outputs/history/rNN/ at once, so nothing stale sits beside them;
- tools that compute a result (parts list, cost, plate plan, tolerance stack, studies, manufacturability) keep it as
  a document (JSON, Markdown, CSV) in the same folder;
- get_project and verify list the files with their paths; a tool that makes a design starts its exports unasked;
- reconstruct keeps the solids of the routes it did not take under reconstruction/routes/, and says which is which.
"""
import asyncio
import atexit
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-outputs-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP                        # never ~/FORM
os.environ.setdefault("FORM_SKIP_UI", "1")
os.environ["FORM_PIPELINE_QUIET_S"] = "0"

from form import config, outputs  # noqa: E402
from form.design_guide import EXAMPLE  # noqa: E402
from form.digest import digest, short  # noqa: E402
from form.studio import Studio  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

BLOCK = '''
from build123d import Box
from form.recipes.base import Feature, Param, Recipe, Stage


class Design(Recipe):
    title = "Block"
    params = [Param("w", "Width", 20, 5, 80, 0.5)]
    features = [Feature("body", "Body", "structure")]

    def build(self, v):
        return [Stage("body", Box(v["w"], 12, 8))]
'''


def tool(srv, name, args):
    async def go():
        r = await srv.call_tool(name, args)
        out = r.structuredContent if getattr(r, "structuredContent", None) else json.loads(r.content[0].text)
        return out.get("result", out)
    return asyncio.run(go())


class Folder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_head_files_published_and_old_ones_archived(self):
        st = self.st
        p = st.create_design("Block one", BLOCK, purpose="model")
        self.assertEqual(st.run_sync(p["id"], ["geometry", "exports"])["state"], "done")
        p = st.load(p["id"])
        d = outputs.folder(st, p["id"])
        r1 = {f.name for f in d.iterdir() if f.is_file() and not f.name.startswith(".")}
        for ext in ("step", "stl", "obj", "glb", "3mf"):
            self.assertIn(f"{p['id']}_r01.{ext}", r1)
        ex = st.read(p, "exports", st.keys(p)["exports"])
        cached = st.apath(p, "exports", st.keys(p)["exports"]) / ex["files"]["step"]["name"]
        self.assertEqual((d / cached.name).read_bytes(), cached.read_bytes(), "the delivered STEP is the head's")
        self.assertNotEqual(os.stat(d / cached.name).st_ino, os.stat(cached).st_ino,
                            "a copy, never a link: saving over the delivered file must not change the cache")
        dg = digest(st, p["id"])
        self.assertEqual(dg["files"]["step"], str(d / cached.name), "get_project names the delivered copy")
        self.assertIn(str(d / cached.name), dg["output_files"]["files"])
        self.assertIn(str(d / cached.name), short(dg)["output_files"]["files"], "the short status lists them too")
        if any(str(f).endswith(".glb") for f in dg["output_files"]["files"]):   # STEP in mm beside a GLB in metres: said
            self.assertIn("metres", dg["output_files"]["units"])
            self.assertEqual(short(dg)["output_files"]["units"], dg["output_files"]["units"])

        st.commit(p, {"w": 30}, "wider")                 # a new head: r01's files leave the folder at once
        p = st.load(p["id"])
        now = {f.name for f in d.iterdir() if f.is_file() and not f.name.startswith(".")}
        self.assertFalse(any("_r01." in n for n in now), now)
        self.assertTrue((d / "history" / "r01" / f"{p['id']}_r01.step").is_file())
        self.assertEqual(digest(st, p["id"])["output_files"]["files"], [], "no r02 files yet: none listed")
        st.run_sync(p["id"], ["geometry", "exports"])
        names = [Path(x).name for x in digest(st, p["id"])["output_files"]["files"]]
        self.assertIn(f"{p['id']}_r02.step", names)
        self.assertFalse(any("_r01" in n for n in names))

        st.checkout(st.load(p["id"]), 1)                 # back to r01: r02's files go to history, r01's come back
        st.run_sync(p["id"], ["geometry", "exports"])
        names = {f.name for f in d.iterdir() if f.is_file() and not f.name.startswith(".")}
        self.assertIn(f"{p['id']}_r01.step", names)
        self.assertFalse(any("_r02." in n for n in names), names)
        self.assertTrue((d / "history" / "r02" / f"{p['id']}_r02.step").is_file())

    def test_multi_part_design_gets_a_file_per_part(self):
        st = self.st
        p = st.create_design("Box and lid", EXAMPLE, purpose="model")
        self.assertEqual(st.run_sync(p["id"], ["geometry", "exports"])["state"], "done")
        p = st.load(p["id"])
        ex = st.read(p, "exports", st.keys(p)["exports"])
        self.assertEqual([r["id"] for r in ex["parts"]], ["box", "lid"])
        d = outputs.folder(st, p["id"])
        self.assertTrue((d / f"{p['id']}_r01.step").is_file(), "the combined file stays")
        from build123d import import_step
        vols = []
        for part in ("box", "lid"):
            step, stl = d / "parts" / f"{p['id']}_r01_{part}.step", d / "parts" / f"{p['id']}_r01_{part}.stl"
            self.assertTrue(step.is_file() and stl.is_file(), part)
            shape = import_step(str(step))
            self.assertEqual(len(shape.solids()), 1, f"{part}: one solid per part file")
            vols.append(shape.volume)
            self.assertGreater(stl.stat().st_size, 84)
        whole = import_step(str(d / f"{p['id']}_r01.step"))
        self.assertAlmostEqual(sum(vols), sum(s.volume for s in whole.solids()), delta=1e-3 * sum(vols))
        listed = digest(st, p["id"])["output_files"]["files"]
        self.assertIn(str(d / "parts" / f"{p['id']}_r01_lid.step"), listed)
        st.run_sync(p["id"])                             # checks too: a release carries the per-part files
        p = st.load(p["id"])
        g = st.state(p["id"])["gate"]
        if g["ready"]:
            r = st.approve(p, [w["id"] for w in g["warnings"]])
            self.assertIn(f"parts/{p['id']}_r01_box.step", r["manifest"]["files"])
            self.assertTrue(st.verify_release(st.load(p["id"]), r["release"])["intact"])

    def test_one_part_design_has_no_parts_folder(self):
        st = self.st
        p = st.create_design("Single", BLOCK, purpose="model")
        st.run_sync(p["id"], ["geometry", "exports"])
        p = st.load(p["id"])
        self.assertNotIn("parts", st.read(p, "exports", st.keys(p)["exports"]))
        self.assertFalse((outputs.folder(st, p["id"]) / "parts").exists())

    def test_documents(self):
        st = self.st
        p = st.create_design("Doc block", BLOCK, purpose="model")
        r = outputs.attach(st, p["id"], "cost", {"rev": 1, "lines": [{"what": "stock", "amount": 3.5}], "total": 3.5},
                           csv_rows=[{"what": "stock", "amount": 3.5}])
        doc = r["document"]
        self.assertEqual(Path(doc["json"]).name, f"{p['id']}_r01_cost.json")
        self.assertEqual(json.loads(Path(doc["json"]).read_text())["total"], 3.5)
        self.assertIn("| what | amount |", Path(doc["md"]).read_text())
        self.assertIn("stock,3.5", Path(doc["csv"]).read_text())
        stale = outputs.attach(st, p["id"], "cost", {"rev": 7, "total": 1})
        self.assertIn("not written", stale["document"], "a result of another revision is not filed as the head's")
        st.commit(st.load(p["id"]), {"w": 25}, "wider")
        self.assertFalse(Path(doc["json"]).exists(), "the old revision's cost moved to history")
        self.assertTrue((outputs.folder(st, p["id"]) / "history" / "r01" / Path(doc["json"]).name).is_file())

    def test_game_asset_files_reach_outputs_and_export_reuses_the_last_build(self):
        from form import game
        from form.game import materials as matlib, pipeline
        from form.studio import H
        st = self.st
        p = st.create_design("Game block", BLOCK, purpose="model")
        opts = pipeline.check_options("godot", None, 1024, "fast", "bottom_center", "auto", "decimate", "hull", None)
        mats, _ = matlib.materials_in_source(st.source_text(p) or "")
        key = H("game", st.keys(p)["geometry"], pipeline.options_key(opts, mats))
        out = Path(st.root) / ".cache" / "game" / key              # an asset as the pipeline leaves it (no Blender here)
        (out / "textures").mkdir(parents=True)
        (out / "Game_block.glb").write_bytes(b"glTF-fake")
        (out / "textures" / "base.png").write_bytes(b"png-fake")
        (out / "report.json").write_text(json.dumps({
            "preset": {"id": "godot", "label": "Godot", "unit": "m", "up": "+Y"}, "lods": [], "uv": {}, "collision": {},
            "validation": {"ok": True, "checks": []}, "size_mm": [20, 12, 8], "retopology_note": "",
            "files": ["Game_block.glb", "report.json", "textures/base.png"]}))
        res = game.game_asset(st, p["id"], "build", preset="godot")
        sub = outputs.folder(st, p["id"]) / "game" / "godot"
        self.assertTrue((sub / "Game_block.glb").is_file(), res)
        self.assertTrue((sub / "textures" / "base.png").is_file())
        self.assertIn(str(sub / "Game_block.glb"), res["output_files"]["files"])
        ex = game.game_asset(st, p["id"], "export")               # default options: the asset built last, not a rebuild
        self.assertEqual(ex["key"], key)
        self.assertIn("textures/base.png", ex["files"])
        self.assertEqual(game.game_asset(st, p["id"], "export", preset="godot")["key"], key, "the same engine named")
        # another engine named is built for it, never the last asset under its name (the glTF zip was handed out
        # under "Export for Unreal…": game_asset journey, 12-05); here the build is asked of Blender, which is mocked
        from form.studio import StudioError
        with mock.patch.object(pipeline, "build", side_effect=pipeline.GameError("built anew", "")) as b:
            with self.assertRaisesRegex(StudioError, "built anew"):
                game.game_asset(st, p["id"], "export", preset="unreal")
        self.assertEqual(b.call_args.kwargs["preset"], "unreal")


class Tools(unittest.TestCase):
    """Through the MCP server, as an agent calls them."""

    @classmethod
    def setUpClass(cls):
        from form import mcp_server
        cls.srv = mcp_server.build()

    @property
    def st(self):
        """The server's Studio as it is now: another module in the same run may have moved FORM_DATA since setUpClass."""
        from form import mcp_server
        return mcp_server.studio()

    def test_create_design_delivers_and_lists_files(self):
        r = tool(self.srv, "create_design", {"name": "Tool block", "source": BLOCK, "purpose": "model", "refine": "off",
                                            "verbose": True})
        pid = r["project"]
        j = None
        for jid, job in list(getattr(self.st.jobs, "_mem", {}).items()):
            if job.get("project") == pid:
                j = jid
        t0 = time.time()
        while j and self.st.jobs[j]["state"] == "running" and time.time() - t0 < 120:
            time.sleep(0.25)
        v = tool(self.srv, "verify", {"project": pid, "wait_s": 120})
        files = (v.get("output_files") or {}).get("files") or []
        self.assertTrue(any(f.endswith(f"{pid}_r01.step") for f in files), v)
        self.assertTrue(all(Path(f).is_file() for f in files))
        self.assertIn("List the files", v["say"])
        g = tool(self.srv, "get_project", {"project": pid})
        self.assertEqual(sorted(g["output_files"]["files"]), sorted(files))

    def test_documents_from_tools(self):
        p = self.st.create_design("Costed", BLOCK, purpose="model")
        out = tool(self.srv, "cost_compare", {"project": p["id"], "quantities": [1, 100]})
        doc = out["document"]
        self.assertTrue(Path(doc["json"]).is_file() and Path(doc["md"]).is_file(), doc)
        self.assertIn("_r01_cost_compare", doc["json"])
        out = tool(self.srv, "bom", {"project": p["id"]})
        self.assertTrue(Path(out["document"]["csv"]).is_file(), out["document"])
        out = tool(self.srv, "bom", {"project": p["id"], "format": "csv"})
        self.assertEqual(Path(out["csv"]).parent, outputs.folder(self.st, p["id"]), "the CSV the reply names is the delivered one")

    def test_flat_pattern_dxf_is_delivered(self):
        """The cut file a flat pattern writes, and the flat blank as STEP, are in the design's outputs folder,
        beside its result."""
        data = os.environ.get("FORM_DATA")
        try:
            from test_sheet import DESIGN as SHEET  # its import points FORM_DATA at its own folder: put it back
        finally:
            if data is None:
                os.environ.pop("FORM_DATA", None)
            else:
                os.environ["FORM_DATA"] = data
        p = self.st.create_design("Tray out", SHEET, purpose="model")
        r = tool(self.srv, "flat_pattern", {"project": p["id"]})
        self.assertEqual(r["kind"], "flat pattern", r)
        doc = r["document"]
        self.assertIsInstance(doc, dict, doc)
        self.assertTrue(Path(doc["dxf"]).is_file() and doc["dxf"].endswith("_r01_flat_pattern.dxf"), doc)
        self.assertEqual(Path(doc["dxf"]).parent, outputs.folder(self.st, p["id"]))
        self.assertEqual(Path(doc["dxf"]).read_bytes(), Path(r["dxf"]).read_bytes())
        self.assertTrue(Path(doc["step"]).is_file() and doc["step"].endswith("_r01_flat_pattern.step"), doc)
        self.assertEqual(Path(doc["step"]).read_bytes(), Path(r["step"]).read_bytes())
        for k in ("dxf", "step", "png"):                     # whole absolute paths, nothing shortened
            self.assertTrue(Path(r[k]).is_absolute() and Path(r[k]).is_file(), r[k])

    def test_run_false_starts_nothing(self):
        """run=False is the caller's word: the design is made and recorded, and no pipeline starts for it."""
        r = tool(self.srv, "create_project", {"name": "Quiet box", "recipe": "storage_box", "run": False})
        pid = r.get("id") or r.get("project")
        running = [j for j in getattr(self.st.jobs, "_mem", {}).values() if j.get("project") == pid]
        self.assertFalse(running, "create_project(run=False) started a pipeline")
        r = tool(self.srv, "create_design", {"name": "Quiet block", "source": BLOCK, "purpose": "model",
                                            "refine": "off", "run": False, "verbose": True})
        pid = r["project"] if isinstance(r["project"], str) else r["project"].get("id")
        running = [j for j in getattr(self.st.jobs, "_mem", {}).values() if j.get("project") == pid]
        self.assertFalse(running, "create_design(run=False) started a pipeline")

    def test_maker_starts_its_exports(self):
        try:
            r = tool(self.srv, "make_gridfinity", {"preset": "bin", "purpose": "model"})
        except Exception as e:                       # noqa: BLE001 - a maker that cannot build here: nothing to test
            self.skipTest(f"make_gridfinity unavailable: {e}")
        pid = r["project"]
        running = [j for j in getattr(self.st.jobs, "_mem", {}).values() if j.get("project") == pid]
        self.assertTrue(running, "a made design starts its pipeline without being asked")
        t0 = time.time()
        while running[-1]["state"] == "running" and time.time() - t0 < 180:
            time.sleep(0.5)
        files = digest(self.st, pid)["output_files"]["files"]
        self.assertTrue(any(f.endswith(".step") for f in files), files)


class Reconstruction(unittest.TestCase):
    def test_routes_not_taken_are_apart(self):
        from form.recon import project as rp
        st = Studio(config.load())
        self.addCleanup(st.kernel.stop)
        mesh = Path(TMP) / "cube.stl"
        from build123d import Box, export_stl
        export_stl(Box(20, 14, 9), str(mesh))
        try:
            res = rp.reconstruct(st, mesh, tolerance=0.05)
        except Exception as e:                       # noqa: BLE001
            self.skipTest(f"reconstruction unavailable here: {e}")
        roles = res["file_roles"]
        for f, role in roles.items():
            if f.lower().endswith(".step"):
                self.assertTrue(f.startswith("routes/") or "design reads" in role, (f, role))
        top = Path(res["folder"])
        loose = [f.name for f in top.iterdir() if f.suffix == ".step" and "design reads" not in roles.get(f.name, "")]
        self.assertEqual(loose, [], "no STEP of a route not taken beside the design's own")
        self.assertIn("outputs", res["outputs"]["folder"])
        self.assertEqual(res["head"], st.load(res["project"])["head"])


if __name__ == "__main__":
    unittest.main()
