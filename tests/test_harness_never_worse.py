"""The harness never makes the agent's result worse than the agent alone (audit 2026-12-04, work packages 4 and 5):
what a tool is given reaches the result, and what it cannot do is said, never passed.

* CAM: a feature no setup reaches (a pocket on the underside, a hole across the tool axis) is named with the setups
  that would reach it, and the program is not a pass; leftover fails; unknown keys at every level and a bad `zero`
  are refused; a stepdown is held to the material; tabs that do not fit are said; a move beyond the machine's travel
  fails.
* Units: a mesh 0.08 units across with units="m" is 80 mm on every path into a design (one file, files=[...], a
  project's reference, a zip of meshes) and in import_reference; an inch DXF reads as the same model as its mm twin.
"""
import asyncio
import atexit
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-never-worse-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import numpy as np  # noqa: E402
from build123d import Box, Cylinder, Pos, Rot  # noqa: E402

from form import cam  # noqa: E402
from form.cam import target  # noqa: E402
from form.studio import StudioError  # noqa: E402

FLAT = {"kind": "flat", "d": 6, "flutes": 3, "flute_l": 18, "length": 30, "holder_d": 28, "holder_l": 30}


def tris(shape):
    t = target.of_shape(shape)
    return t["tri"], t["holes"]


class Cam(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # a block with a pocket on its underside and a hole through it along X: neither is reachable from +Z
        body = Box(40, 30, 12) - Pos(0, 0, -4) * Box(16, 10, 4) - Pos(0, 0, 2) * Rot(0, 90, 0) * Cylinder(2.5, 50)
        cls.tri, cls.holes = tris(body)

    def test_unreachable_features_are_named_and_the_program_is_not_a_pass(self):
        # one setup from +Z (the default would turn the part over, and the underside pocket with it)
        pl = cam.make_plan(self.tri, self.holes, {"tools": [FLAT], "material": "aluminum", "stock": {"margin_top": 0},
                                                  "workholding": "one"})
        un = pl["unreached"]
        self.assertEqual(len(un["regions"]), 2, un["regions"])
        hole = next(g for g in un["regions"] if g.get("hole"))
        self.assertIn("Ø5 mm hole along X", hole["hole"])
        self.assertEqual(sorted(hole["reached_by"]), ["+X", "−X"])
        under = next(g for g in un["regions"] if not g.get("hole"))
        self.assertEqual(under["reached_by"], ["−Z"])
        self.assertAlmostEqual(under["area_mm2"], 16 * 10 + 2 * (16 + 10) * 4, delta=20)
        self.assertEqual(sorted(un["proposed_setups"]), ["+X", "−Z"])
        self.assertTrue(any("no setup of this plan reaches" in w for w in pl["warnings"]))
        sims = [cam.simulate_setup(pl, s, self.tri, cam.post_setup(pl, s, "grbl"), "grbl") for s in pl["setups"] if s["events"]]
        summ = cam.summary_sim(sims, pl)
        self.assertEqual(summ["verdict"], "fail")
        self.assertTrue(any("not machined" in f and "hole along X" in f for f in summ["fails"]), summ["fails"])
        # with the setups it proposes, nothing is left unreached
        pl2 = cam.make_plan(self.tri, self.holes, {"tools": [FLAT], "material": "aluminum", "stock": {"margin_top": 0},
                                                   "setups": ["+Z", "-Z", "+X"]})
        self.assertEqual(pl2["unreached"]["regions"], [])
        # by default the part is turned over: −Z is the second setup, and only the side hole is left unreached
        pl3 = cam.make_plan(self.tri, self.holes, {"tools": [FLAT], "material": "aluminum", "stock": {"margin_top": 0}})
        self.assertEqual([s["name"] for s in pl3["setups"]], ["+Z", "−Z"])
        self.assertEqual([bool(g.get("hole")) for g in pl3["unreached"]["regions"]], [True])

    def test_unknown_keys_and_values_are_refused_at_every_level(self):
        bad = [{"zero": "part_top"}, {"origin": "middle"}, {"feeds": {"T1": {"rpm": 9000}}},
               {"feeds": {"6mm-flat": {"rpm": 9000, "speed": 1}}}, {"ops": [{"op": "adaptive", "step_down": 1}]},
               {"ops": [{"op": "pocket"}]}, {"machine": {"rapids": 5000}}, {"machine": {"kind": "lathe"}},
               {"machine": {"travel": [300, 200]}}, {"tools": [{**FLAT, "lenght": 30}]}, {"stock": {"margin": 2}},
               {"stepdown": 2}]
        for b in bad:
            with self.assertRaises(StudioError, msg=b):
                cam.make_plan(self.tri, self.holes, {"tools": [FLAT], "material": "aluminum", **b})
        with self.assertRaises(StudioError) as e:
            cam.clean({"ops": [{"op": "adaptive", "step_down": 1}]})
        self.assertIn("stepdown", str(e.exception))

    def test_the_stepdown_is_held_to_the_material(self):
        body = Box(60, 40, 20) - Pos(0, 0, 5) * Box(40, 24, 10)
        tri, holes = tris(body)
        steel = cam.make_plan(tri, holes, {"tools": [FLAT], "material": "steel"})
        ad = next(o for o in steel["setups"][0]["ops"] if o["op"] == "adaptive")
        self.assertEqual(ad["stepdown"]["mm"], 3.0)                      # half the diameter in steel, not 6
        self.assertEqual(ad["stepdown"]["provenance"], "assumed")
        router = cam.make_plan(tri, holes, {"tools": [FLAT], "material": "steel", "machine": {"kind": "router"}})
        ad = next(o for o in router["setups"][0]["ops"] if o["op"] == "adaptive")
        self.assertEqual(ad["stepdown"]["mm"], 1.5)
        self.assertEqual(ad["feeds"]["provenance"]["feed"], "assumed")   # a router's feed is a rule of thumb
        deep = cam.make_plan(tri, holes, {"tools": [FLAT], "material": "steel",
                                          "ops": [{"op": "adaptive", "stepdown": 6}]})
        self.assertTrue(any("stepdown 6 mm is deeper" in w for w in deep["warnings"]), deep["warnings"])
        self.assertTrue(any("stepdown 6 mm is deeper" in a for a in deep["assumed"]))   # blocks a release
        alu = cam.make_plan(tri, holes, {"tools": [FLAT], "material": "aluminum"})
        ad = next(o for o in alu["setups"][0]["ops"] if o["op"] == "adaptive")
        self.assertEqual(ad["stepdown"]["mm"], 6.0)                      # a full diameter in aluminium, as before

    def test_tabs_that_do_not_fit_are_said(self):
        tri, holes = tris(Box(12, 10, 4))
        pl = cam.make_plan(tri, holes, {"tools": [FLAT], "material": "aluminum", "tabs": 4,
                                        "stock": {"margin_xy": 8, "margin_top": 0}})
        con = next(o for o in pl["setups"][0]["ops"] if o["op"] == "contour")["info"]
        got = (con.get("tabs") or {}).get("count", 0)
        self.assertLess(got, 4)
        self.assertIn("4 tab(s) asked", con["tabs_dropped"])
        self.assertTrue(any("tab(s) asked" in w for w in pl["warnings"]))

    def test_a_move_beyond_the_machine_travel_fails(self):
        tri, holes = tris(Box(60, 40, 10) - Pos(0, 0, 3) * Box(40, 24, 4))
        pl = cam.make_plan(tri, holes, {"tools": [FLAT], "material": "aluminum",
                                        "machine": {"travel": [40, 300, 100]}})
        s = pl["setups"][0]
        r = cam.simulate_setup(pl, s, tri, cam.post_setup(pl, s, "grbl"), "grbl")
        self.assertEqual(r["verdict"], "fail")
        self.assertTrue(any("further than the machine travels" in f and f.startswith("the program") for f in r["fails"]))

    def test_leftover_fails_the_verdict(self):
        tri, holes = tris(Box(60, 40, 20) - Pos(0, 0, 5) * Box(40, 24, 10))   # square corners a round cutter leaves
        pl = cam.make_plan(tri, holes, {"tools": [FLAT], "material": "aluminum"})
        s = pl["setups"][0]
        r = cam.simulate_setup(pl, s, tri, cam.post_setup(pl, s, "grbl"), "grbl")
        self.assertEqual(r["verdict"], "fail")
        self.assertTrue(any(f.startswith("leftover") for f in r["fails"]))


def cube_stl(path: Path, size: float, at=(0.0, 0.0, 0.0)) -> Path:
    """A cube `size` across with a round hole through it (a part the parametric route reads), its file numbers in the
    units `size` is given in: 0.08 for an 80 mm part written in metres."""
    from form.recon import mesh as meshmod
    k = size / 80.0
    T = tris(Pos(40, 40, 40) * Box(80, 80, 80) - Pos(40, 40, 40) * Cylinder(15, 90))[0] * k + np.asarray(at, float)
    V, F, _w = meshmod.weld(T.reshape(-1, 3, 3), 1e-9)
    meshmod.write_stl(path, V, F, "cube")
    return path


HOST = """
from build123d import Box
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Host"
    params = [Param("w", "Width", 10.0, 5, 20, 1, "mm", "form", "body")]

    @feature("Body")
    def body(self, v, body):
        return Box(v["w"], 10, 10)
"""


class Units(unittest.TestCase):
    """0.08 units across, said to be metres: 80 mm on every path."""

    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = TMP
        from form import config, mcp_server
        from form.studio import Studio
        cls.st = Studio(config.load())
        cls.srv = mcp_server.build()
        cls.dir = Path(TMP) / "meshes"
        cls.dir.mkdir(exist_ok=True)
        cls.a = cube_stl(cls.dir / "kit_base.stl", 0.08)
        cls.b = cube_stl(cls.dir / "kit_lid.stl", 0.08, (0.1, 0, 0))

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def call(self, tool, args):
        async def go():
            r = await self.srv.call_tool(tool, args)
            o = r.structuredContent if getattr(r, "structuredContent", None) else json.loads(r.content[0].text)
            return o.get("result", o)
        os.environ["FORM_DATA"] = TMP
        return asyncio.run(go())

    def extent(self, pid) -> float:
        """The largest side of the design's solid as the kernel builds it, and of every reference drawn beside it."""
        p = self.st.load(pid)
        r = self.st.rev(p)
        g = self.st._k("summary", key=self.st.keys(p)["geometry"], recipe_id=self.st.rid(p), values=r["values"], p=p)
        (x0, y0, z0), (x1, y1, z1) = g["bbox"]
        for ref in self.st.references(p):                                 # the mesh drawn beside it is in mm too
            (a0, b0, c0), (a1, b1, c1) = ref["bbox"]
            self.assertAlmostEqual(max(a1 - a0, b1 - b0, c1 - c0), 80.0, delta=0.5, msg=ref["file"])
        return max(x1 - x0, y1 - y0, z1 - z0)

    def test_every_path_into_a_design(self):
        with self.assertRaises(Exception) as e:                           # auto: the one question, nothing built
            self.call("reconstruct", {"project_or_file": str(self.a)})
        self.assertIn("metres", str(e.exception))
        one = self.call("reconstruct", {"project_or_file": str(self.a), "units": "m"})
        self.assertAlmostEqual(self.extent(one["project"]), 80.0, delta=0.5)
        many = self.call("reconstruct", {"files": [str(self.a), str(self.b)], "units": "m"})
        self.assertEqual(len(many["parts"]), 2, many)
        self.assertAlmostEqual(self.extent(many["project"]), 180.0, delta=0.5)   # 80 + 20 apart + 80
        self.assertEqual(many["units"]["factor"], 1000.0)
        with self.assertRaises(Exception):                                # a route several meshes cannot take
            self.call("reconstruct", {"files": [str(self.a), str(self.b)], "units": "m", "route": "surface_body"})
        z = self.dir / "kit.zip"
        with zipfile.ZipFile(z, "w") as w:
            w.write(self.a, self.a.name)
            w.write(self.b, self.b.name)
        zipped = self.call("reconstruct", {"project_or_file": str(z), "units": "m"})
        self.assertAlmostEqual(self.extent(zipped["project"]), 180.0, delta=0.5)
        # a project's own reference: imported as it is (with the units warning), reconstructed in metres
        host = self.st.create_design("Host", HOST,
                                     purpose="model")
        imp = self.call("import_reference", {"project": host["id"], "path": str(self.a)})
        self.assertFalse(imp["units_check"]["plausible"])
        self.assertIn("ask", imp["units_check"])
        ref = self.call("reconstruct", {"project_or_file": host["id"], "reference": imp["reference"], "units": "m"})
        self.assertAlmostEqual(self.extent(ref["project"]), 80.0, delta=0.5)

    def test_import_reference_takes_units(self):
        host = self.st.create_design("Host 2", HOST,
                                     purpose="model")
        imp = self.call("import_reference", {"project": host["id"], "path": str(self.b), "units": "m"})
        self.assertEqual([round(v, 3) for v in imp["size_mm"]], [80.0, 80.0, 80.0])
        self.assertEqual(imp["units_check"]["factor"], 1000.0)
        with self.assertRaises(Exception):
            self.call("import_reference", {"project": host["id"], "path": str(self.b), "units": "meters"})


class InchDxf(unittest.TestCase):
    def test_an_inch_dxf_is_the_same_model_as_its_mm_twin(self):
        import ezdxf
        from ezdxf.math import Matrix44

        import test_drawing_tocad as T
        from form.drawing import tocad
        mm = T.fixture("block", "dxf")
        doc = ezdxf.readfile(mm)
        k = 1 / 25.4
        for e in doc.modelspace():
            e.transform(Matrix44.scale(k, k, k))
            if e.dxftype() in ("TEXT", "MTEXT"):
                s = e.dxf.text
                if not re.search(r"\d\s*:\s*\d", s) and not re.search(r"[A-Za-z]{3,}", s):
                    e.dxf.text = re.sub(r"\d+(?:\.\d+)?", lambda m: f"{float(m.group(0)) * k:.6f}", s)
        doc.header["$INSUNITS"] = 1
        inch = Path(TMP) / "block-inch.dxf"
        doc.saveas(inch)
        a, b = tocad.convert(mm), tocad.convert(str(inch))
        self.assertEqual((a["status"], b["status"]), ("ready", "ready"))
        self.assertEqual(b["facts"]["units"]["name"], "in")
        self.assertEqual(set(a["values"]), set(b["values"]))
        for key, v in a["values"].items():
            self.assertAlmostEqual(b["values"][key], v, delta=1e-3, msg=key)
        va = tocad.build_in_process(a["source"], a["values"]).volume
        vb = tocad.build_in_process(b["source"], b["values"]).volume
        self.assertAlmostEqual(vb, va, delta=1e-4 * va)


if __name__ == "__main__":
    unittest.main()
