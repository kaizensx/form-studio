"""Sketch repair and auto-constrain (form/sketchfix.py): hand-made messy sketches (gaps, near-parallel lines,
duplicates, a collinear split, a zero-length edge), an imported DXF profile, the constrained sketch rebuilding the
geometry it was drawn with, the MCP tools saving to a feature, and the failure paths."""
import shutil
import atexit
import asyncio
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-sketchfix-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import handsketch as HS  # noqa: E402
from form import sketchfix as F  # noqa: E402
from form.sketch2d import SketchError  # noqa: E402

PLANE = {"datum": "XY", "offset": 0}


def messy_rect():
    """A 60 x 40 rectangle about the origin, drawn badly: gaps up to 0.03 mm, a bottom edge split in two, a doubled
    right edge, a zero-length stub on the left."""
    pts = [[-30, -20], [0.0, -20.01], [0.02, -20], [30.01, -20], [30, -19.98], [30, 20], [30, 20], [-30, 20.02],
           [-29.98, 20], [-30, -19.99], [-30, -20]]
    ents = [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [2, 3]}, {"k": "line", "p": [4, 5]},
            {"k": "line", "p": [6, 7]}, {"k": "line", "p": [8, 9]}, {"k": "line", "p": [9, 10]},
            {"k": "line", "p": [4, 5]}]
    return {"plane": PLANE, "points": pts, "fixed": [], "entities": ents, "constraints": []}


def plate_with_hole():
    """An off-origin plate 50 x 30 at (10, 5), corners slightly out of square, a hole of d 8 near its middle."""
    pts = [[10, 5], [60.02, 5.01], [60.01, 35], [10, 34.99], [35.01, 20]]
    ents = [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]}, {"k": "line", "p": [2, 3]},
            {"k": "line", "p": [3, 0]}, {"k": "circle", "p": [4], "r": 4.004}]
    return {"plane": PLANE, "points": pts, "fixed": [], "entities": ents, "constraints": []}


def slanted():
    """A parallelogram: two near-parallel slanted sides (0.4 degrees apart) and two near-equal horizontal ones."""
    pts = [[0, 0], [40, 0], [50, 20], [10.05, 20]]
    ents = [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]}, {"k": "line", "p": [2, 3]}, {"k": "line", "p": [3, 0]}]
    return {"plane": PLANE, "points": pts, "fixed": [], "entities": ents, "constraints": []}


def slot():
    """A slot: two lines and two tangent arcs, centred on the origin."""
    pts = [[-20, 0], [20, 0], [-20, -6], [20, -6], [20, 6], [-20, 6]]
    ents = [{"k": "line", "p": [2, 3]}, {"k": "arc", "p": [1, 3, 4]}, {"k": "line", "p": [4, 5]},
            {"k": "arc", "p": [0, 5, 2]}]
    return {"plane": PLANE, "points": pts, "fixed": [], "entities": ents, "constraints": []}


def same_geometry(test, a, b, tol):
    """Every edge of a has an edge of b of the same kind within tol (ends, centre, radius), one to one."""
    ea, eb = HS.solve(a)["edges"], list(HS.solve(b)["edges"])
    test.assertEqual(len(ea), len(eb))

    def gap(x, y):
        if x["kind"] != y["kind"]:
            return math.inf
        if x["kind"] == "line":
            return min(max(math.dist(x["a"], y["a"]), math.dist(x["b"], y["b"])),
                       max(math.dist(x["a"], y["b"]), math.dist(x["b"], y["a"])))
        return max(math.dist(x["c"], y["c"]), abs(x["r"] - y["r"]))
    for x in ea:
        y = min(eb, key=lambda y: gap(x, y))
        test.assertLess(gap(x, y), tol)
        eb.remove(y)


class Repair(unittest.TestCase):
    def test_messy_rectangle(self):
        r = F.repair(messy_rect(), 0.05)
        self.assertEqual(r["changes"], {"gaps_closed": 6, "zero_length_removed": 1, "duplicates_removed": 1,
                                        "collinear_merged": 1})
        self.assertEqual(len(r["sketch"]["entities"]), 4)
        self.assertTrue(r["closed"])
        self.assertEqual(r["self_intersections"], [])
        self.assertEqual(r["dof"]["after"], 8)
        self.assertEqual(r["moved_beyond_tol"], [])
        self.assertTrue(all(m["by_mm"] <= 0.05 for m in r["moved"]))

    def test_gap_beyond_tol_stays_open(self):
        d = messy_rect()
        r = F.repair(d, 0.005)
        self.assertFalse(r["closed"])
        self.assertTrue(all(m["by_mm"] <= 0.005 for m in r["moved"]))

    def test_self_intersection_reported(self):
        bow = {"plane": PLANE, "points": [[0, 0], [10, 10], [10, 0], [0, 10]], "fixed": [], "constraints": [],
               "entities": [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]}, {"k": "line", "p": [2, 3]},
                            {"k": "line", "p": [3, 0]}]}
        r = F.repair(bow)
        self.assertEqual(len(r["self_intersections"]), 1)
        self.assertEqual(r["self_intersections"][0]["at"], [5.0, 5.0])


class Constrain(unittest.TestCase):
    def check(self, d, tol=0.05, **kw):
        before = F.repair(d, tol)["sketch"]
        c = F.constrain(before, tol, **kw)
        self.assertEqual(c["dof"]["after"], 0, c["added"])
        self.assertTrue(c["fully_constrained"])
        self.assertEqual(c["moved_beyond_tol"], [])
        same_geometry(self, before, c["sketch"], tol * 1.5)
        return c

    def test_rectangle_symmetric_about_origin(self):
        c = self.check(messy_rect())
        self.assertEqual(c["dof"]["before"], 8)
        kinds = [a["k"] for a in c["added"]]
        self.assertEqual(kinds.count("horizontal") + kinds.count("vertical"), 4)
        self.assertEqual(kinds.count("symmetric"), 2)
        dims = sorted(a["value"] for a in c["added"] if a["k"] == "length")
        self.assertEqual(dims, [40.0, 60.0])            # round values, the design's own sizes

    def test_off_origin_plate_with_hole(self):
        c = self.check(plate_with_hole())
        self.assertEqual(c["dof"]["before"], 11)
        vals = {a["k"]: a["value"] for a in c["added"] if a["k"] == "diameter"}
        self.assertEqual(vals["diameter"], 8.0)
        self.assertIn(10.0, [a["value"] for a in c["added"] if a["k"] == "hdist"])

    def test_near_parallel_and_equal(self):
        c = self.check(slanted(), tol=0.2, angle_tol=1.0)
        kinds = [a["k"] for a in c["added"]]
        self.assertIn("parallel", kinds)
        self.assertNotIn("equal", kinds)              # a parallelogram's sides are equal already: redundant, skipped
        self.assertGreaterEqual(c["skipped"]["redundant"], 1)

    def test_tangent_slot(self):
        c = self.check(slot())
        self.assertEqual([a["k"] for a in c["added"]].count("tangent"), 4)

    def test_constrained_sketch_rebuilds_on_dimension_change(self):
        c = F.constrain(F.repair(messy_rect())["sketch"])
        name = next(a["name"] for a in c["added"] if a["k"] == "length" and a["value"] == 60.0)
        s = HS.solve(c["sketch"], {"s_" + name: 80.0}, "s_")
        xs = [p[0] for p in s["points"]]
        self.assertAlmostEqual(max(xs) - min(xs), 80.0, places=4)
        self.assertAlmostEqual(max(xs), 40.0, places=4)   # still symmetric about the origin

    def test_already_constrained_adds_nothing(self):
        c = F.constrain(F.repair(messy_rect())["sketch"])
        again = F.constrain(c["sketch"])
        self.assertEqual(again["added"], [])
        self.assertEqual(again["dof"], {"before": 0, "after": 0})

    def test_failures(self):
        with self.assertRaises(SketchError):
            F.constrain(messy_rect(), tol=-1)
        with self.assertRaises(SketchError):
            F.repair(messy_rect(), angle_tol=45)
        with self.assertRaises(SketchError):
            F.constrain({"plane": PLANE, "points": [[0, 0]], "entities": [{"k": "line", "p": [0, 3]}]})
        bad = F.repair(messy_rect())["sketch"]
        bad["constraints"] = [{"k": "length", "e": [0], "value": 60}, {"k": "length", "e": [0], "value": 70}]
        with self.assertRaises(SketchError) as e:
            F.constrain(bad)
        self.assertIn("does not solve", str(e.exception))


class Dxf(unittest.TestCase):
    def write(self):
        import ezdxf
        doc = ezdxf.new()
        msp = doc.modelspace()
        # an off-origin profile: a polyline with a rounded corner (bulge), a stray duplicate line, a small gap
        msp.add_lwpolyline([(100, 50, 0, 0, 0), (160, 50, 0, 0, 0), (160, 80, 0, 0, 0), (110, 80, 0, 0, 0.41421356),
                            (100, 70, 0, 0, 0)], format="xyseb", close=False)
        msp.add_line((100, 70), (100, 50.02))
        msp.add_line((160, 50), (160, 80))
        msp.add_circle((130, 65), 5)
        msp.add_text("note")
        f = Path(TMP) / "profile.dxf"
        doc.saveas(f)
        return str(f)

    def test_import(self):
        out = F.import_profile(self.write())
        self.assertEqual(out["repair"]["changes"]["duplicates_removed"], 1)
        self.assertGreaterEqual(out["repair"]["changes"]["gaps_closed"], 1)
        self.assertTrue(out["repair"]["closed"])
        self.assertEqual(out["constrain"]["dof"]["after"], 0)
        self.assertEqual(out["constrain"]["moved_beyond_tol"], [])
        self.assertEqual(out["skipped_entities"], {"TEXT": 1})
        self.assertIn("tangent", [a["k"] for a in out["constrain"]["added"]])
        self.assertTrue(HS.solve(out["sketch"])["closed"])

    def test_unreadable(self):
        f = Path(TMP) / "bad.dxf"
        f.write_text("not a dxf", encoding="utf-8")
        with self.assertRaises(SketchError):
            F.from_dxf(str(f))

    def test_triage_names_the_tool(self):
        from form import triage
        t = triage.triage(self.write())
        self.assertEqual(t["route"], "profile")
        self.assertTrue(any("constrain_sketch" in s for s in t["steps"]))


class Mcp(unittest.TestCase):
    def test_tools_save_to_a_feature(self):
        from form import config, mcp_server, modelling
        from form.studio import Studio
        st = Studio(config.load())
        sk = F.repair(plate_with_hole())["sketch"]
        sk["plane"] = PLANE
        p = modelling.start_from_sketch(st, "Plate fix", sk, "extrude", depth=5)
        srv = mcp_server.build()

        def call(name, args):
            out = asyncio.run(srv.call_tool(name, args))
            blocks = out if isinstance(out, (list, tuple)) else getattr(out, "content", out)
            if isinstance(blocks, tuple):
                blocks = blocks[0]
            return json.loads(next(b.text for b in blocks if getattr(b, "text", None)))
        out = call("constrain_sketch", {"project": p["id"], "feature": "extrude_1"})
        self.assertFalse(out["saved"])
        self.assertEqual(out["dof"]["after"], 0)
        self.assertEqual(st.load(p["id"])["head"], p["head"])
        out = call("constrain_sketch", {"project": p["id"], "feature": "extrude_1", "save": True,
                                        "expect_head": p["head"]})
        self.assertTrue(out["saved"])
        got = modelling.get_sketch(st, st.load(p["id"]), "extrude_1")
        self.assertEqual(got["solved"]["dof"], 0)
        out = call("repair_sketch", {"sketch": messy_rect()})
        self.assertEqual(out["changes"]["collinear_merged"], 1)
        out = call("repair_sketch", {})
        self.assertFalse(out["ok"])
        self.assertIn("Give a project", out["error"])


if __name__ == "__main__":
    unittest.main()
