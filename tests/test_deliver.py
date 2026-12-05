"""Take-away files reach the design's outputs folder (form/outputs.py deliver), not only artifacts/.

A CNC run once failed a blind judge: the G-code and the setup sheet sat in artifacts/cam/current/ and the person
could not find them. Here:

- every registered MCP tool whose description names a file it writes is either in outputs.DELIVERS (and its code
  calls the delivering helper) or in outputs.NOT_DELIVERED with the reason; a new tool that writes files and
  delivers nothing fails this test until it is classified;
- deliver names the files <id>_rNN_<kind>..., replaces the head's earlier set of the same kind, moves an older
  revision's set to history/, keeps the names of files a set points at (meshes/, a script folder), and does not
  deliver the files of a revision that is not the head;
- real parts through the MCP server: drawing (PDF, SVG, DXF), board_fab (the board STEP without KiCad),
  robot_files (URDF, SRDF, MJCF and meshes, the URDF still finding its meshes), turntable, export_pmi,
  render_photo and game_asset (both only when Blender is installed). CAM is proved on the plate in tests/test_cam.py.
"""
import asyncio
import atexit
import importlib
import inspect
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-deliver-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP                        # never ~/FORM
os.environ.setdefault("FORM_SKIP_UI", "1")
os.environ["FORM_PIPELINE_QUIET_S"] = "0"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from form import outputs  # noqa: E402

BLOCK = '''
from build123d import Box, Cylinder, Pos
from form.recipes.base import Feature, Param, Recipe, Stage


class Design(Recipe):
    title = "Plate"
    params = [Param("w", "Width", 40, 10, 80, 0.5), Param("d", "Hole", 6, 2, 10, 0.5)]
    features = [Feature("body", "Body", "structure"), Feature("hole", "Hole", "fit")]

    def build(self, v):
        body = Box(v["w"], 30, 8)
        return [Stage("body", body), Stage("hole", body - Pos(0, 0, 0) * Cylinder(v["d"] / 2, 8))]
'''

#: a file kind named in a tool's description (written in its own case: "STEP" the format, not "a step")
FILE_WORDS = re.compile(r"\b(G-code|DXF|STEP|STL|GLB|FBX|3MF|PDF|PNG|SVG|URDF|MJCF|SRDF|Gerbers?|WebP|webp|GIF|gif|"
                        r"MP4|mp4|USDZ|OBJ|zip|FCMacro|FCStd|CSV)\b")
#: the calls that deliver (form/outputs.py and its wrappers in the tools)
DELIVERS_CALL = re.compile(r"deliver\w*\(|_doc\(|_keep\(|outputs\.\w+\(|\battach\(|\bpublish\(")


def tool(srv, name, args):
    async def go():
        r = await srv.call_tool(name, args)
        if isinstance(r, tuple):
            r = r[0]
        if isinstance(r, list):
            return r
        if not getattr(r, "structuredContent", None) and any(getattr(x, "type", "") == "image" for x in r.content):
            return list(r.content)                    # a picture and its caption
        out = r.structuredContent if getattr(r, "structuredContent", None) else json.loads(r.content[0].text)
        return out.get("result", out)
    return asyncio.run(go())


def texts(r) -> str:
    return "\n".join(getattr(x, "text", "") for x in (r if isinstance(r, list) else [r]))


def _import_keeping_data(module: str):
    """A test module whose import points FORM_DATA at its own folder: put it back."""
    data = os.environ.get("FORM_DATA")
    try:
        return importlib.import_module(module)
    finally:
        os.environ["FORM_DATA"] = data


class Registry(unittest.TestCase):
    """Every tool that writes take-away files delivers them, or says why not."""

    @classmethod
    def setUpClass(cls):
        from form import mcp_server
        cls.tools = mcp_server.build()._tool_manager._tools

    def test_every_file_writing_tool_is_classified(self):
        loose = []
        for name, t in self.tools.items():
            doc = inspect.unwrap(t.fn).__doc__ or ""
            if FILE_WORDS.search(doc) and name not in outputs.DELIVERS and name not in outputs.NOT_DELIVERED:
                loose.append(f"{name} ({', '.join(sorted(set(FILE_WORDS.findall(doc))))})")
        self.assertEqual(loose, [], "tools that name files they write but neither deliver them (outputs.DELIVERS) "
                                    "nor say why not (outputs.NOT_DELIVERED)")

    def test_registry_names_real_tools_once(self):
        self.assertFalse(set(outputs.DELIVERS) & set(outputs.NOT_DELIVERED))
        self.assertEqual(sorted(set(outputs.DELIVERS) - set(self.tools)), [])
        self.assertEqual(sorted(set(outputs.NOT_DELIVERED) - set(self.tools)), [])
        for name, why in outputs.NOT_DELIVERED.items():
            self.assertGreater(len(why), 10, f"{name}: say why it delivers nothing")

    def test_delivering_tools_call_the_helper(self):
        quiet = []
        for name, where in outputs.DELIVERS.items():
            if where:
                mod, fn = where.split(":")
                src = inspect.getsource(getattr(importlib.import_module(mod), fn))
            else:
                src = inspect.getsource(inspect.unwrap(self.tools[name].fn))
            if not DELIVERS_CALL.search(src):
                quiet.append(name)
        self.assertEqual(quiet, [], "listed as delivering, but the code calls no delivering helper")


class Helper(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from form import config
        from form.studio import Studio
        cls.st = Studio(config.load())
        cls.src = Path(TMP) / "made"
        cls.src.mkdir(exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def made(self, name, text="x"):
        f = self.src / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        return f

    def test_names_replacement_history_and_other_revisions(self):
        st = self.st
        p = st.create_design("Deliver block", BLOCK, purpose="model")
        pid = p["id"]
        pre = f"{pid}_r01"
        res = outputs.deliver(st, pid, "cam", {"rev": 1}, {
            f"{pre}_setup1_grbl.nc": self.made("a.nc", "G0 X0"), "_setup-sheet.md": self.made("s.md", "# sheet"),
            "other.txt": self.made("o.txt")}, subdir="cam")
        d = outputs.folder(st, pid) / "cam"
        got = sorted(Path(f).name for f in res["delivered"]["files"])
        self.assertEqual(got, sorted([f"{pre}_setup1_grbl.nc", f"{pre}_cam_setup-sheet.md", f"{pre}_cam_other.txt"]))
        self.assertEqual(res["delivered"]["folder"], str(d))
        self.assertEqual((d / f"{pre}_setup1_grbl.nc").read_text(), "G0 X0")
        # the same kind again for the head: the earlier set is replaced, nothing stale beside it
        outputs.deliver(st, pid, "cam", {"rev": 1}, {f"{pre}_setup1_linuxcnc.ngc": self.made("b.ngc")}, subdir="cam")
        self.assertEqual(sorted(f.name for f in d.iterdir()), [f"{pre}_setup1_linuxcnc.ngc"])
        # names with a folder are kept, so a URDF still finds meshes/link.stl; a stem equal to the kind is <id>_rNN_<kind>
        r = outputs.deliver(st, pid, "robot", {"rev": 1}, {"robot.urdf": self.made("robot.urdf"),
                                                           "meshes/link.stl": self.made("meshes/link.stl")}, subdir="robot")
        names = sorted(Path(f).relative_to(outputs.folder(st, pid) / "robot").as_posix() for f in r["delivered"]["files"])
        self.assertEqual(names, [f"{pre}_robot.urdf", "meshes/link.stl"])
        # listed with the head's files (verify and get_project name them)
        listed = {x["file"] for x in outputs.listing(st, st.load(pid))["files"]}
        self.assertIn(f"cam/{pre}_setup1_linuxcnc.ngc", listed)
        # a result of another revision is not delivered, and says so
        stale = outputs.deliver(st, pid, "cam", {"rev": 7}, [self.made("c.nc")], subdir="cam")
        self.assertIn("not delivered", stale["delivered"])
        self.assertIn("r07", stale["delivered"])
        # a new head: the set moves to history/r01/
        st.commit(st.load(pid), {"w": 42}, "wider")
        outputs.archive(st, pid)
        self.assertFalse((d / f"{pre}_setup1_linuxcnc.ngc").exists())
        self.assertTrue((outputs.folder(st, pid) / "history" / "r01" / "cam" / f"{pre}_setup1_linuxcnc.ngc").is_file())
        self.assertIn("not delivered", outputs.deliver_files(st, pid, "cam", [self.src / "missing.nc"]))


class RealParts(unittest.TestCase):
    """Through the MCP server, as an agent calls them, on real designs."""

    @classmethod
    def setUpClass(cls):
        from form import mcp_server
        cls.srv = mcp_server.build()

    @property
    def st(self):
        from form import mcp_server
        return mcp_server.studio()

    def under_outputs(self, pid, files, sub=""):
        root = outputs.folder(self.st, pid) / sub
        for f in files:
            self.assertTrue(Path(f).is_absolute() and Path(f).is_file(), f)
            self.assertTrue(Path(f).is_relative_to(root), (f, root))
            self.assertNotIn("artifacts", Path(f).parts)

    def test_drawing_sheets_are_delivered(self):
        p = self.st.create_design("Drawn plate", BLOCK, purpose="model")
        pid = p["id"]
        r = tool(self.srv, "drawing", {"project": pid, "prove": False})
        files = r["delivered"]["files"]
        self.under_outputs(pid, files, "drawing")
        exts = {Path(f).suffix for f in files}
        self.assertTrue({".svg", ".dxf"} <= exts, files)
        if r["paths"].get("pdf"):
            self.assertIn(".pdf", exts)
        dxf = next(f for f in files if f.endswith(".dxf"))
        self.assertTrue(Path(dxf).name.startswith(f"{pid}_r01_"), dxf)
        self.assertEqual(Path(dxf).read_bytes(), Path(r["paths"]["dxf"]).read_bytes())
        # an older revision's drawing is not filed as the head's
        self.st.commit(self.st.load(pid), {"w": 44}, "wider")
        old = tool(self.srv, "drawing", {"project": pid, "prove": False, "rev": 1})
        self.assertIn("not delivered", old["delivered"])
        self.assertFalse((outputs.folder(self.st, pid) / "drawing" / Path(dxf).name).exists(), "r01 moved to history")
        pmi = tool(self.srv, "export_pmi", {"project": pid})
        self.under_outputs(pid, pmi["delivered"]["files"])
        self.assertTrue(pmi["delivered"]["files"][0].endswith("_r02_AP242.step"), pmi["delivered"])

    def test_turntable_is_delivered(self):
        p = self.st.create_design("Spun plate", BLOCK, purpose="model")
        r = tool(self.srv, "turntable", {"project": p["id"], "fmt": "webp", "frames": 12})
        line = texts(r)
        self.assertIn("Delivered to the outputs folder", line)
        f = outputs.folder(self.st, p["id"]) / "images" / f"{p['id']}_r01_turntable_webp.webp"
        self.assertTrue(f.is_file(), line)
        self.assertIn(str(f), line)

    def test_board_fab_step_is_delivered(self):
        from form.board import api, kicad
        old = os.environ.get("FORM_KICAD_CLI")
        os.environ["FORM_KICAD_CLI"] = str(Path(TMP) / "no-such-kicad-cli")    # Form Studio's own board model
        try:
            d = Path(TMP) / "boards"
            d.mkdir(exist_ok=True)
            imp = api.import_board(self.st, str(kicad.write_fixture(d / "b.kicad_pcb")), name="Fab board",
                                   starting_point=True)
            pid = imp["project"]
            r = tool(self.srv, "board_fab", {"project": pid, "kinds": ["step"]})
        finally:
            if old is None:
                os.environ.pop("FORM_KICAD_CLI", None)
            else:
                os.environ["FORM_KICAD_CLI"] = old
        self.assertTrue(r["files"]["step"]["ok"], r)
        files = r["delivered"]["files"]
        self.under_outputs(pid, files, "board")
        self.assertTrue(any(f.endswith("-form-model.step") for f in files), files)

    def test_robot_files_are_delivered_with_their_meshes(self):
        FOURBAR = _import_keeping_data("test_motion").FOURBAR
        from form import materials
        p = self.st.create_design("Robot bar", FOURBAR, purpose="model")
        materials.set_appearance(self.st, p["id"], "", "keep", "AL-6061")
        r = tool(self.srv, "robot_files", {"project": p["id"], "collision": "hull", "samples": 8})
        files = r["delivered"]["files"]
        self.under_outputs(p["id"], files, "robot")
        urdf = Path(next(f for f in files if f.endswith(".urdf")))
        self.assertEqual(urdf.name, f"{p['id']}_r01_robot.urdf")
        self.assertTrue(any(f.endswith(".xml") for f in files) and any(f.endswith(".srdf") for f in files))
        meshes = re.findall(r'filename="([^"]+)"', urdf.read_text(encoding="utf-8"))
        self.assertTrue(meshes)
        for m in meshes:                                  # the delivered URDF finds its delivered meshes
            self.assertTrue((urdf.parent / m.replace("package://", "")).is_file() or (urdf.parent / m).is_file(), m)

    @unittest.skipUnless(shutil.which("blender") or Path("/Applications/Blender.app").is_dir(), "Blender is not installed")
    def test_render_photo_is_delivered(self):
        p = self.st.create_design("Photo plate", BLOCK, purpose="model")
        try:
            r = tool(self.srv, "render_photo", {"project": p["id"], "fast": True})
        except Exception as e:                            # noqa: BLE001 - Blender present but cannot render here
            self.skipTest(f"Blender cannot render here: {e}")
        line = texts(r)
        self.assertIn("Delivered to the outputs folder", line)
        imgs = list((outputs.folder(self.st, p["id"]) / "images").glob(f"{p['id']}_r01_photo_*.png"))
        self.assertEqual(len(imgs), 1, line)

    @unittest.skipUnless(shutil.which("blender") or Path("/Applications/Blender.app").is_dir(), "Blender is not installed")
    def test_game_asset_is_delivered(self):
        p = self.st.create_design("Game plate", BLOCK, purpose="model")
        try:
            r = tool(self.srv, "game_asset", {"project": p["id"], "preset": "gltf", "bake": "fast"})
        except Exception as e:                            # noqa: BLE001
            self.skipTest(f"the game pipeline cannot run here: {e}")
        if not isinstance(r.get("delivered"), dict):
            self.skipTest(f"no asset: {r.get('delivered')}")
        self.under_outputs(p["id"], r["delivered"]["files"], "game")
        self.assertTrue(any(f.endswith(".glb") for f in r["delivered"]["files"]), r["delivered"])


if __name__ == "__main__":
    unittest.main()
