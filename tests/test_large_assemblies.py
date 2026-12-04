"""Large assemblies (owner's V12 benchmark, 257 solids: three STEP+STL exports failed at a fixed 180 s floor, the
checks failed once, a feature hit its 121 s budget, the verdict stayed UNCHECKED, and a quarter of the tool time went
to timeouts whose result said only "Nothing was saved"):

- the export, checks and feature limits grow with the design's solids, faces and measured build;
- identical parts are found (shared geometry, or the same shape built again and turned) and written once: STEP as
  instances, the STL meshed once and placed, the 3MF as items with transforms; a 48-copy assembly exports faster;
- a timeout names a cheaper next call and the work that competed with it; the identical call is refused for a while
  unless force=True; a call whose size says it cannot fit is refused before it starts;
- a design whose exports run out of time gets a light verdict (parts valid, an interference sample), never a silent
  UNCHECKED;
- the "large" guide topic, and design_brief pointing to it.

Kernel in-process for the instancing classes; the studio class runs a small design through the real worker in a
temporary FORM_DATA."""
import asyncio
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _part():
    """A part with some faces: a flanged sleeve with six holes and a slot (16 faces, meshed closed at once)."""
    from build123d import Box, Cylinder, Pos, Rot
    p = Pos(0, 0, 15) * Cylinder(14, 30) + Pos(0, 0, 2) * Cylinder(24, 4)
    p -= Pos(0, 0, 15) * Cylinder(8, 40)
    for k in range(6):
        p -= Rot(0, 0, 60 * k) * Pos(19, 0, 2) * Cylinder(2, 8)
    return p - Pos(0, 14, 25) * Box(6, 8, 10)


def _copies(n=48, shared=True):
    """n copies of _part on a grid, each turned differently: shared geometry (one shape moved) or built again."""
    from build123d import Compound, Pos, Rot
    base = _part()
    out = []
    for i in range(n):
        s = base if shared else _part()
        out.append(Pos(60 * (i % 8), 60 * (i // 8), 0) * Rot(0, 0, 15 * i) * s)
    return Compound(out)


def _stl(path):
    raw = np.fromfile(str(path), dtype=np.uint8)
    n = int(raw[80:84].view(np.uint32)[0])
    rec = raw[84:84 + 50 * n].reshape(n, 50)
    return np.ascontiguousarray(rec[:, 12:48]).view(np.float32).reshape(n, 3, 3).astype(np.float64)


def _vol(T):
    return float(np.einsum("ij,ij->i", T[:, 0], np.cross(T[:, 1], T[:, 2])).sum() / 6)


class Instances(unittest.TestCase):
    def test_shared_and_rebuilt_copies_are_one_group_each_with_exact_placements(self):
        from build123d import Compound, Pos
        from form import instances
        mixed = Compound(list(_copies(6, shared=True).solids()) + list(_copies(6, shared=False).solids())
                         + [Pos(0, -100, 0) * _part().mirror()])
        solids = list(mixed.solids())
        groups = instances.find(solids)
        sizes = sorted(g.count for g in groups)
        self.assertEqual(sizes, [1, 12], "12 copies of one part (6 shared, 6 rebuilt and turned); the mirror apart")
        g = max(groups, key=lambda g: g.count)
        base = instances._Props(g.base)
        for i, M in g.members:                       # the base moved by each matrix is that solid, vertex for vertex
            p = instances._Props(solids[i].wrapped)
            self.assertTrue(instances._fits(base, p, M), f"solid {i}")
        self.assertEqual(instances.summary(groups, len(solids))["copies"], 11)

    def test_a_small_assembly_is_exported_as_it_is(self):
        """Under kernel.INSTANCE_MIN_SOLIDS solids the search costs more than it saves (a 9-solid vise: +0.3 s on a
        2.1 s export for one copy): the exports and walls take every solid as it is."""
        from form import kernel
        few = _copies(kernel.INSTANCE_MIN_SOLIDS - 1)
        self.assertIsNone(kernel._instance_groups({"shape": few}))
        many = _copies(kernel.INSTANCE_MIN_SOLIDS)
        self.assertEqual(len(kernel._instance_groups({"shape": many})), 1)

    def test_switch_off(self):
        from form import instances
        with mock.patch.dict(os.environ, {"FORM_NO_INSTANCES": "1"}):
            g = instances.find(list(_copies(4).solids()))
        self.assertEqual(len(g), 4)


class InstancedExport(unittest.TestCase):
    """48 identical parts: the STEP writes the shape once, the STL meshes it once; both faster, same geometry."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="form-large-export-"))
        cls.shape = _copies(48, shared=False)              # rebuilt each time: found by measuring, the harder case

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_48_copies_export_faster_and_the_same(self):
        from build123d import export_step, import_step
        from form import instances, kernel
        model = {"shape": self.shape}
        t = time.perf_counter()
        groups = kernel._instance_groups(model)
        find_s = time.perf_counter() - t
        self.assertIsNotNone(groups)
        self.assertEqual(len(groups), 1)
        o = kernel._oriented(self.shape, "as_modelled")
        t = time.perf_counter()
        export_step(self.shape, str(self.tmp / "plain.step"))
        plain = kernel.write_stl(o, self.tmp / "plain.stl", 0.01, 0.1)
        plain_s = time.perf_counter() - t
        t = time.perf_counter()
        instances.write_step(self.tmp / "inst.step", groups, "copies")
        inst = kernel._write_stl_instanced(model, o, groups, "as_modelled", self.tmp / "inst.stl", 0.01, 0.1)
        inst_s = time.perf_counter() - t + find_s
        print(f"\n48 copies: plain STEP+STL {plain_s:.2f} s, instanced {inst_s:.2f} s (find {find_s:.2f} s); "
              f"STEP {(self.tmp / 'plain.step').stat().st_size:,} -> {(self.tmp / 'inst.step').stat().st_size:,} bytes")
        self.assertLess(inst_s, plain_s)
        self.assertLess((self.tmp / "inst.step").stat().st_size, (self.tmp / "plain.step").stat().st_size / 5)
        self.assertTrue(plain["closure"]["closed"] and inst["closure"]["closed"])
        A, B = _stl(self.tmp / "plain.stl"), _stl(self.tmp / "inst.stl")
        self.assertEqual(len(A), len(B))
        np.testing.assert_allclose(A.reshape(-1, 3).min(0), B.reshape(-1, 3).min(0), atol=1e-3)
        np.testing.assert_allclose(A.reshape(-1, 3).max(0), B.reshape(-1, 3).max(0), atol=1e-3)
        self.assertAlmostEqual(_vol(B), self.shape.volume, delta=0.01 * self.shape.volume)
        back = import_step(str(self.tmp / "inst.step"))       # 48 solids, the whole volume, where they were
        self.assertEqual(len(back.solids()), 48)
        self.assertAlmostEqual(back.volume, self.shape.volume, delta=1e-4 * self.shape.volume)
        bb, bo = back.bounding_box(), self.shape.bounding_box()
        for a, b in ((bb.min, bo.min), (bb.max, bo.max)):
            self.assertAlmostEqual((a - b).length, 0.0, delta=1e-3)

    def test_parts_mesh_sends_each_shape_once(self):
        from form import kernel, materials
        with mock.patch.object(kernel, "_get_near", return_value={"shape": self.shape}):
            r = materials.op_parts_mesh("k", "r", {})
        self.assertEqual(len(r["bodies"]), 48)
        self.assertEqual(len(r["shapes"]), 1)
        self.assertTrue(all("M" in b for b in r["bodies"]))
        P = np.asarray(r["shapes"][0]["P"])
        pts = np.vstack([P @ np.asarray(b["M"])[:, :3].T + np.asarray(b["M"])[:, 3] for b in r["bodies"]])
        o = kernel._oriented(self.shape, "as_modelled").bounding_box()
        np.testing.assert_allclose(pts.min(0), [o.min.X, o.min.Y, o.min.Z], atol=0.05)
        np.testing.assert_allclose(pts.max(0), [o.max.X, o.max.Y, o.max.Z], atol=0.05)


class Limits(unittest.TestCase):
    def test_floors_grow_with_solids_faces_and_build(self):
        from form import studio as S
        st = S.Studio.__new__(S.Studio)
        st._build_cost = {}
        p = {"id": "x"}
        with mock.patch.object(S.Studio, "predicted_build_s", return_value=2.0):
            with mock.patch.object(S.Studio, "size_of", return_value={"solids": 1, "faces": 40}):
                one = st.floor_for(S.EXPORT_MIN_S, p)
            with mock.patch.object(S.Studio, "size_of", return_value={"solids": 257, "faces": 5626}):
                v12 = st.floor_for(S.EXPORT_MIN_S, p)
        self.assertAlmostEqual(one, S.EXPORT_MIN_S, delta=5)
        self.assertGreaterEqual(v12, 4 * S.EXPORT_MIN_S)    # the 180 s that failed three times is now 1,080 s
        self.assertLessEqual(v12, S.DEADLINE_MAX)
        with mock.patch.object(S.Studio, "predicted_build_s", return_value=500.0), \
                mock.patch.object(S.Studio, "size_of", return_value={"solids": 1, "faces": 40}):
            self.assertGreaterEqual(st.floor_for(S.EXPORT_MIN_S, p), 1000.0)   # never under twice the build

    def test_a_features_default_budget_grows_with_the_body(self):
        from form import featureprog
        self.assertEqual(featureprog.size_stretch(1), 1.0)
        self.assertGreater(featureprog.size_stretch(120), 3.5)
        self.assertEqual(featureprog.size_stretch(10_000), featureprog.BUDGET_MAX_STRETCH)

    def test_a_call_that_cannot_fit_is_refused_before_it_starts(self):
        from form import studio as S
        st = S.Studio.__new__(S.Studio)
        with mock.patch.object(S.Studio, "predicted_s", return_value={"seconds": 2400.0, "source": "learned"}), \
                mock.patch.object(S.Studio, "size_of", return_value={"solids": 257, "faces": 5626}):
            with self.assertRaises(S.StudioError) as e:
                st._fits_or_refuse("analysis", {"id": "x"}, 1200.0)
        self.assertEqual(e.exception.extra["kind"], "timeout")
        self.assertTrue(e.exception.extra["not_started"])
        with mock.patch.object(S.Studio, "predicted_s", return_value={"seconds": 30.0, "source": "learned"}):
            st._fits_or_refuse("analysis", {"id": "x"}, 1200.0)       # fits: nothing raised
        with mock.patch.object(S.Studio, "predicted_s", return_value={"seconds": 200.0, "source": "prior"}):
            st._fits_or_refuse("render", {"id": "x"}, 60.0)           # a prior alone never refuses inside the cap


class TimeoutRecovery(unittest.TestCase):
    def setUp(self):
        from form import recovery
        recovery._seen.clear()

    def _tool(self, calls):
        from form import mcp_server
        from form.studio import StudioError

        async def analyze(project: str, map: str = "thickness", force: bool = False):
            def go():
                calls.append(map)
                raise StudioError("The geometry kernel did not finish analysis in 626 s and was restarted.",
                                  "Nothing was saved from that attempt.", status=500, kind="timeout", op="analysis",
                                  size={"solids": 257, "faces": 5626},
                                  competing=[{"op": "export", "project": "v12", "s": 212.0}])
            return await mcp_server._run(go)
        return mcp_server._explained(analyze)

    def test_a_timeout_names_a_cheaper_call_and_the_identical_retry_is_refused(self):
        from mcp.server.mcpserver.exceptions import ToolError
        calls = []
        tool = self._tool(calls)
        with self.assertRaises(ToolError) as e:
            asyncio.run(tool(project="v12", map="thickness"))
        msg = str(e.exception)
        self.assertIn("Cheaper next", msg)
        self.assertIn("map='section'", msg)
        self.assertIn("export_part", msg)                       # 257 solids: one part at a time
        self.assertIn("Other kernel work was running", msg)
        self.assertIn('"next"', msg)
        with mock.patch("form.progress.others", return_value=[{"op": "export", "s": 300.0}]):
            with self.assertRaises(ToolError) as e:             # the same call: refused, not run
                asyncio.run(tool(project="v12", map="thickness"))
        self.assertIn("timed out", str(e.exception))
        self.assertIn("force=True", str(e.exception))
        self.assertEqual(calls, ["thickness"])
        with self.assertRaises(ToolError):                      # force=True runs it again
            asyncio.run(tool(project="v12", map="thickness", force=True))
        self.assertEqual(calls, ["thickness", "thickness"])
        with self.assertRaises(ToolError):                      # another argument is another call
            asyncio.run(tool(project="v12", map="section"))
        self.assertEqual(calls[-1], "section")

    def test_the_retry_is_let_through_once_the_competing_work_ended(self):
        from mcp.server.mcpserver.exceptions import ToolError
        calls = []
        tool = self._tool(calls)
        with self.assertRaises(ToolError):
            asyncio.run(tool(project="v12"))
        with mock.patch("form.progress.others", return_value=[]):
            with self.assertRaises(ToolError):
                asyncio.run(tool(project="v12"))
        self.assertEqual(len(calls), 2)

    def test_next_calls_per_tool(self):
        from form import recovery
        n = recovery.next_calls("tolerance_stack", {"project": "g"}, {}, {"solids": 18})
        self.assertTrue(any("params=" in x["call"] for x in n))
        n = recovery.next_calls("edit_design", {"project": "g"}, {"feature": "crank"}, {})
        self.assertIn("'suppress', 'feature': 'crank'", n[0]["call"])
        n = recovery.next_calls("something_else", {"project": "g"}, {}, {})
        self.assertTrue(n and "get_job" in n[0]["call"])


class Guide(unittest.TestCase):
    def test_large_topic_and_the_brief_points_to_it(self):
        from form import design_guide, staged
        g = design_guide.topic("large")
        self.assertIn("IDENTICAL PARTS", g["guide"])
        self.assertIn("export_part", g["guide"])
        self.assertIn("large", staged.topics_for([], "A V12 engine"))
        self.assertIn("large", staged.topics_for(["assembly"], "a reducer held by 24 x M8 bolts"))
        self.assertNotIn("large", staged.topics_for([], "a box with 4 screws"))


TWO_AND_ONE = '''
from build123d import Box, Compound, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Three blocks"
    solids = 3
    refine = False
    params = []

    @feature("Blocks", parts=3)
    def blocks(self, v, body):
        return Compound([Box(20, 20, 20), Pos(15, 0, 0) * Box(20, 20, 20), Pos(80, 0, 0) * Box(10, 10, 10)])
'''


class LightVerdict(unittest.TestCase):
    """Exports that run out of time: the light check runs, and the verdict says what it is."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="form-large-light-")
        cls.env = {k: os.environ.get(k) for k in ("FORM_DATA", "FORM_REFINE")}
        os.environ["FORM_DATA"] = cls.tmp
        os.environ["FORM_REFINE"] = "off"
        from form import config
        from form.studio import Studio
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        try:
            cls.st.kernel.stop()
        finally:
            for k, v in cls.env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_an_export_timeout_leaves_a_light_verdict_not_unchecked(self):
        from form import digest
        from form.studio import Studio, StudioError
        p = self.st.create_design("Three blocks", TWO_AND_ONE, purpose="model")

        def slow(*_a, **_k):
            raise StudioError("The geometry kernel did not finish export in 1080 s and was restarted.",
                              "Nothing was saved from that attempt.", status=500, kind="timeout", op="export")
        with mock.patch.object(Studio, "_make_exports", slow):
            job = self.st.run_sync(p["id"], ["geometry", "exports", "checks"])
        ex = next(s for s in job["steps"] if s["node"] == "exports")
        self.assertEqual(ex["state"], "failed")
        self.assertIn("interference", ex["light_verdict"].lower())
        d = digest.digest(self.st, p["id"])
        self.assertNotEqual(d["verdict"], "UNCHECKED")
        self.assertEqual(d["verdict"], "FAIL")                   # the two touching blocks overlap: found
        self.assertTrue(any("Interference sample" in c and c.startswith("FAIL") for c in d["checks"]))
        self.assertTrue(any(c.startswith("WARN") and "Full exports" in c for c in d["checks"]))
        self.assertIn("light check", d["light_verdict"])
        j = digest.job_digest(job)
        self.assertIn("export_part", j["next"][0]["call"])

    def test_export_part_lists_and_writes_one_part(self):
        p = self.st.create_design("Three blocks", TWO_AND_ONE, purpose="model")
        lst = self.st.export_part(self.st.load(p["id"]))
        self.assertEqual(lst["count"], 3)
        one = self.st.export_part(self.st.load(p["id"]), "3")
        self.assertTrue(Path(one["step"]).is_file() and Path(one["stl"]).is_file())
        self.assertAlmostEqual(one["volume_mm3"], 1000.0, delta=1.0)
        self.assertTrue(one["closure"]["closed"])


def v12_print_source() -> str:
    """The V12-like fixture cut to one cylinder a bank, its block and heads one cylinder long (34 solids: every kind
    of copy is still there, shared and rebuilt, both banks turned), for a design made for printing, whose checks have
    the Thinnest-wall row. Measuring every solid of the full engine takes minutes; this takes seconds."""
    src = (ROOT / "tests" / "fixtures" / "assemblies" / "v12_like.py").read_text(encoding="utf-8")
    for old, new in (("        for k in range(6):\n            out.append(((k - 2.5)", "        for k in range(1):\n            out.append(((k - 2.5)"),
                     ("    solids = 208\n", "    solids = 34\n"),
                     ("            h = Box(6 * PITCH + 60, 150, 90, align=UP)\n            for k in range(6):",
                      "            h = Box(PITCH + 60, 150, 90, align=UP)\n            for k in range(1):"),
                     ("Box(6 * PITCH + 60, 360, 220, align=UP)", "Box(PITCH + 60, 360, 220, align=UP)"),
                     ("Box(6 * PITCH + 20, 200, 120, align=UP)", "Box(PITCH + 20, 200, 120, align=UP)"),
                     ("        c = Rot(0, 90, 0) * Cylinder(30, 6 * PITCH + 120)\n        for k in range(6):",
                      "        c = Rot(0, 90, 0) * Cylinder(30, 6 * PITCH + 120)\n        for k in range(1):"),
                     ("                        if len(out) < 48:", "                        if len(out) < 4:"),
                     ('@feature("Pistons", parts=12)', '@feature("Pistons", parts=2)'),
                     ('@feature("Wrist pins", parts=12)', '@feature("Wrist pins", parts=2)'),
                     ('@feature("Connecting rods", parts=12)', '@feature("Connecting rods", parts=2)'),
                     ('@feature("Rod bolts", parts=24)', '@feature("Rod bolts", parts=4)'),
                     ('@feature("Valves", parts=48)', '@feature("Valves", parts=8)'),
                     ('@feature("Valve springs", parts=48)', '@feature("Valve springs", parts=8)'),
                     ('@feature("Head bolts", parts=48)', '@feature("Head bolts", parts=4)')):
        assert old in src, old
        src = src.replace(old, new)
    return src


class WallParity(unittest.TestCase):
    """Wall thickness measured on one of each group of identical parts (form/instances.py) gives the Thinnest-wall
    row the same value as measuring every solid, on the V12-like engine made for printing. On the full 208-solid
    engine made for printing: 2.00 mm both ways, 12 s instanced against 485 s on a busy Mac."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="form-large-wall-")
        cls.env = {k: os.environ.get(k) for k in ("FORM_DATA", "FORM_REFINE", "FORM_NO_INSTANCES")}
        os.environ["FORM_DATA"] = cls.tmp
        os.environ["FORM_REFINE"] = "off"
        os.environ.pop("FORM_NO_INSTANCES", None)
        from form import config
        from form.studio import Studio
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        try:
            cls.st.kernel.stop()
        finally:
            for k, v in cls.env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_thinnest_wall_is_the_same_with_and_without_instances(self):
        from form import checks as checks_mod
        from form import kernel
        st = self.st
        p = st.create_design("V12 print", v12_print_source(), purpose="print")
        st.run_sync(p["id"], ["geometry"])
        q = st.load(p["id"])
        self.assertEqual(q.get("purpose"), "print")
        rev, rid, keys = st.rev(q), st.rid(q), st.keys(q)
        summary = st.read(q, "geometry", keys["geometry"])
        ctx = {"orientation": q["orientation"], "envelope": (400, 400, 400), "margin": 2.0, "printer": "test",
               "nozzle": 0.4, "nozzle_assumed": True}
        rows, thin = {}, {}
        for name, off in (("instanced", ""), ("every solid", "1")):
            with mock.patch.dict(os.environ, {"FORM_NO_INSTANCES": off}):
                model = kernel._get(keys["geometry"], rid, rev["values"], 0.05)
                model.pop("_instances", None)                   # found again under this setting
                t = time.perf_counter()
                a = kernel.op_analyse(f"{keys['geometry']}-{name}", rid, rev["values"], None, orientation=q["orientation"])
                print(f"\nV12 print ({name}): analyse {time.perf_counter() - t:.1f} s, thinnest {a['thin']}")
                kernel._cache.pop((f"{keys['geometry']}-{name}", 0.05), None)
            model.pop("_instances", None)
            thin[name] = a["thin"]
            rows[name] = next(r for r in checks_mod.build(st.recipe(q), summary, a, ctx, None) if r["id"] == "wall")
        self.assertTrue(thin["instanced"] and thin["every solid"])
        self.assertEqual(thin["instanced"]["t"], thin["every solid"]["t"])
        self.assertEqual(rows["instanced"]["label"], "Thinnest wall")
        self.assertEqual((rows["instanced"]["status"], rows["instanced"]["value"]),
                         (rows["every solid"]["status"], rows["every solid"]["value"]))


if __name__ == "__main__":
    unittest.main()
