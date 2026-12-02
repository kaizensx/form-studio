"""A hand feature's picks and standard changed after it was made (form/feature_repick.py, through POST /redefine).

On a 60 x 40 x 10 plate (x 0..60, y 0..40, z 0..10): a fillet's edges picked again (one edge, then two, at the volume
worked out by hand); a draft's faces picked again; a hole's standard changed in place (M3 clearance to an M4 tap
drill with a counterbore, then a plain Ø6), its parameters added and removed with the source in their doc; a loft
whose first section is a picked face, then a section moved onto another face; a sweep's path picked again on the
part's edges; a mirror and a split put on a picked face. Each change is one revision with the parameters as
parameters, and every pick is read on the solid as it stood before the feature."""
import shutil
import atexit
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-repick-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from form import config, feature_redefine, feature_repick, modelling, modelling_api  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402
from test_modelling_more import TOP, circle, rect  # noqa: E402

PI = math.pi


def edge_fillet(r, h=10):
    """Material a fillet of radius r takes off one straight edge of length h."""
    return (r * r - PI * r * r / 4) * h


class Repick(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())

    def setUp(self):
        self.p = modelling.start_from_sketch(self.st, self.id().split(".")[-1], rect(60, 40, name="w"), "extrude",
                                             depth=10)

    def load(self):
        return self.st.load(self.p["id"])

    def vol(self):
        return self.st.head_summary(self.load())["volume_mm3"]

    def vals(self):
        return self.st.rev(self.load())["values"]

    def add(self, kind, picks=None, **o):
        p = self.load()
        pl = modelling.plan(self.st, p, kind, picks or [], **o)
        modelling.commit(self.st, p, pl["ops"], p["head"], planned=pl)
        return pl["feature"]

    def options(self, fid):
        p = self.load()
        return feature_redefine.options(self.st.source_text(p), fid, self.st.rev(p)["values"])

    def preview(self, fid, change):
        p = self.load()
        ops, note = feature_redefine.ops(self.st, p, fid, change)
        return modelling.preview(self.st, p, ops), note

    def commit(self, fid, change):
        p = self.load()
        return modelling_api.route_post(self.st, p, "redefine", {"feature": fid, "change": change,
                                                                 "expect_head": p["head"]})

    def test_1_fillet_edges_picked_again(self):
        v0 = self.vol()
        fid = self.add("fillet", [{"at": [0, 0, 5]}], radius=2)
        self.assertAlmostEqual(v0 - self.vol(), edge_fillet(2), delta=0.05)
        self.assertEqual(self.options(fid)["edges"], 1)
        pv, note = self.preview(fid, {"edges_at": [[0, 0, 5], [60, 0, 5]]})
        self.assertTrue(pv["ok"], pv)
        self.assertAlmostEqual(pv["volume_mm3"]["after"], v0 - 2 * edge_fillet(2), delta=0.05)
        self.assertIn("2 edges picked again", note)
        h = self.load()["head"]
        r = self.commit(fid, {"edges_at": [[60, 40, 5], [0, 40, 5], [60, 0, 5]]})
        self.assertEqual(r["head"], h + 1)
        self.assertAlmostEqual(self.vol(), v0 - 3 * edge_fillet(2), delta=0.05)
        self.assertEqual(self.options(fid)["edges"], 3)
        self.assertEqual(self.vals()[f"{fid}_r"], 2)                     # the radius is still a parameter
        with self.assertRaises(StudioError):                            # nowhere near an edge
            self.preview(fid, {"edges_at": [[30, 20, 40]]})

    def test_2_draft_faces_picked_again(self):
        v0 = self.vol()
        fid = self.add("draft", [{"at": [0, 20, 5]}], angle=5, neutral="XY")
        one = 0.5 * 10 * 10 * math.tan(math.radians(5)) * 40
        self.assertAlmostEqual(v0 - self.vol(), one, delta=0.05)
        self.commit(fid, {"faces_at": [[0, 20, 5], [60, 20, 5]]})
        self.assertAlmostEqual(v0 - self.vol(), 2 * one, delta=0.05)
        _k, call, _fn = feature_repick.call_of(self.st.source_text(self.load()), fid)
        faces = feature_repick._lit(call.args[2])
        self.assertEqual(sorted(round(f["normal"][0]) for f in faces), [-1, 1])     # both side faces, as queries

    def test_3_hole_standard_in_place(self):
        v0 = self.vol()
        fid = self.add("hole", [{"at": [30, 20, 10]}], standard="clearance", size="M3", fit="normal")
        o = self.options(fid)
        self.assertEqual((o["standard"], o["size"], o["style"]), ("clearance", "M3", "plain"))
        d3 = self.vals()[f"{fid}_d"]
        self.assertAlmostEqual(v0 - self.vol(), PI * d3 * d3 / 4 * 10, delta=0.05)
        r = self.commit(fid, {"standard": "tapped", "size": "M4", "style": "counterbore"})
        self.assertIn("M4 tap-drill hole, counterbore", r["said"])
        vals = self.vals()
        self.assertAlmostEqual(vals[f"{fid}_d"], 3.3, delta=0.01)                  # the M4 tap drill
        self.assertIn(f"{fid}_head_d", vals)
        self.assertIn(f"{fid}_head_depth", vals)
        o = self.options(fid)
        self.assertEqual((o["standard"], o["size"], o["style"]), ("tapped", "M4", "counterbore"))
        rec = self.st.recipes[self.st.rid(self.load())]
        doc = {q.key: q.doc for q in rec.params}
        self.assertIn("tap", doc[f"{fid}_d"].lower())
        self.assertEqual(feature_repick._label(feature_repick._fn(self.st.source_text(self.load()), fid)),
                         "M4 tap-drill hole, counterbore")
        hd, hdep, d = vals[f"{fid}_head_d"], vals[f"{fid}_head_depth"], vals[f"{fid}_d"]
        cut = PI * hd * hd / 4 * hdep + PI * d * d / 4 * (10 - hdep)
        self.assertAlmostEqual(v0 - self.vol(), cut, delta=0.1)
        self.commit(fid, {"standard": "plain", "d": 6, "style": "plain"})
        vals = self.vals()
        self.assertEqual(vals[f"{fid}_d"], 6)
        self.assertNotIn(f"{fid}_head_d", vals)
        self.assertNotIn(f"{fid}_head_depth", vals)
        self.assertAlmostEqual(v0 - self.vol(), PI * 9 * 10, delta=0.05)
        # another face: the hole goes in from the front, at the point picked there
        self.commit(fid, {"face_at": [20, 0, 5]})
        self.assertAlmostEqual(v0 - self.vol(), PI * 9 * 40, delta=0.1)
        with self.assertRaises(StudioError):
            self.preview(fid, {"standard": "imperial"})

    def test_4_loft_sections_on_faces(self):
        top = {"at": [30, 20, 10]}
        b = rect(10, 10, 25, 15, {"datum": "XY", "offset": 30})
        fid = self.add("loft", sections=[top, b], ruled=True)
        prismoid = 20 / 6 * (2400 + 100 + 4 * 35 * 25)                  # ruled: a prismoid, 60 x 40 to 10 x 10
        self.assertAlmostEqual(self.vol(), 24000 + prismoid, delta=0.5)
        self.assertNotIn(f"{fid}_s1_w", self.vals())
        # section 1 moved onto the bottom face: the loft now runs through the plate as well
        pv, note = self.preview(fid, {"section_faces": {"1": [30, 20, 0]}})
        self.assertIn("section 1 on a picked face", note)
        self.assertTrue(pv["ok"], pv)
        # the plate, and the loft above it: z 10 to 30, 43.33 x 30 to 10 x 10, its middle 26.67 x 20
        self.assertAlmostEqual(pv["volume_mm3"]["after"], 24000 + 20 / 6 * (1300 + 100 + 4 * 80 / 3 * 20), delta=0.5)
        with self.assertRaises(StudioError):
            self.preview(fid, {"section_faces": {"5": [30, 20, 0]}})

    def test_5_sweep_path_picked_again(self):
        fid = self.add("sweep", sketch=circle(1.5, (0, 10), {"datum": "YZ", "offset": 0}),
                       path_picks=[{"at": [30, 0, 10]}], cut=True)
        groove = PI * 2.25 / 4 * 60
        self.assertAlmostEqual(24000 - self.vol(), groove, delta=0.5)
        # the profile sits at x = 0; the front bottom edge starts there too, but the profile is at the top: refused
        pv, _ = self.preview(fid, {"path_at": [[30, 0, 0]]})
        self.assertFalse(pv["ok"])
        self.assertIn("from the path's start", pv["refused"])
        with self.assertRaises(StudioError) as e:                      # the same edge again changes nothing
            self.commit(fid, {"path_at": [[30, 0, 10]]})
        self.assertIn("change nothing", str(e.exception))
        _pv, note = self.preview(fid, {"path_at": [[30, 0, 0]]})
        self.assertIn("the path along 1 picked edge", note)

    def test_6_mirror_on_a_picked_face(self):
        mid = self.add("mirror", plane="YZ")
        self.assertAlmostEqual(self.vol(), 48000, delta=0.05)
        self.commit(mid, {"plane_at": [60, 20, 5]})                    # the plate's right face
        self.assertEqual(self.options(mid)["plane"], "face")
        self.assertAlmostEqual(self.vol(), 48000, delta=0.05)
        self.commit(mid, {"plane": "XY"})                               # from a face back to a datum
        self.assertEqual(self.options(mid)["plane"], "XY")
        self.assertAlmostEqual(self.vol(), 48000, delta=0.05)

    def test_7_split_on_a_picked_face(self):
        self.add("extrude", sketch=circle(4, (50, 20), TOP), depth=5)
        sid = self.add("split", plane="YZ", plane_offset=20, keep="above")
        r = self.commit(sid, {"plane_at": [30, 20, 10], "keep": "below"})   # the plate's top face cuts the boss off
        self.assertIn("the plane on a picked face", r["said"])
        self.assertEqual(self.options(sid)["plane"], "face")
        self.assertAlmostEqual(self.vol(), 24000, delta=0.05)

    def test_8_refusals(self):
        fid = self.add("fillet", [{"at": [0, 0, 5]}], radius=1)
        with self.assertRaises(StudioError):
            self.preview(fid, {"faces_at": [[0, 20, 5]]})              # a fillet has edges, not faces
        with self.assertRaises(StudioError):
            self.preview("extrude_1", {"edges_at": [[0, 0, 5]]})       # the first feature has nothing before it
        self.assertTrue(feature_repick.wants("split", {"plane": "XY"}))
        self.assertFalse(feature_repick.wants("split", {"keep": "both"}))

    def test_9_headless_cli_and_mcp(self):
        import asyncio
        import json
        import subprocess

        from form import mcp_server
        fid = self.add("fillet", [{"at": [0, 0, 5]}], radius=2)
        v0 = self.vol()
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        r = subprocess.run([sys.executable, "-m", "form", "redefine", self.p["id"], fid, "--opt",
                            "edges_at=[[0, 0, 5], [60, 0, 5]]", "--preview"], capture_output=True, text=True, encoding="utf-8", env=env,
                           cwd=str(ROOT), timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout)
        self.assertFalse(out["saved"])
        self.assertAlmostEqual(out["preview"]["volume_mm3"]["after"], v0 - edge_fillet(2), delta=0.05)
        srv = mcp_server.build()
        got = asyncio.run(srv.call_tool("redefine_feature", {"project": self.p["id"], "feature": fid, "preview": True,
                                                             "change": {"edges_at": [[60, 40, 5]]}}))
        blocks = got if isinstance(got, (list, tuple)) else getattr(got, "content", got)
        if isinstance(blocks, tuple):
            blocks = blocks[0]
        m = json.loads(next(b.text for b in blocks if getattr(b, "text", None)))
        self.assertIn("1 edge picked again", m["summary"])
        self.assertEqual(self.vol(), v0)                                   # previews save nothing


if __name__ == "__main__":
    unittest.main()
