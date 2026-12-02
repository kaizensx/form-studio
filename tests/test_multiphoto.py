"""Several photos to a parametric design (photos_to_cad) on synthetic photos whose every dimension is known.

The photos are made here: a build123d L-bracket (60 x 40 x 30 mm, base 10 mm thick, upright 20 mm wide, a through
hole of 10 mm down the base at x 40, y 20 and one of 8 mm through the upright at x 10, z 22) is tessellated and drawn
orthographically from the front, right and top with the bench renderer's rasteriser (form/render.py), at a known
scale, beside a bank card (85.60 x 53.98 mm), supersampled, blurred, with noise, one view turned 3 degrees. Every
recovered size must lie within the sigma it reports (k = 1), every parameter must be assumed, the residual of the
built design against each photo must be reported, and the tool must run end to end. Nothing here reads the owner's
data."""
import shutil
import atexit
import asyncio
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="form-multiphoto-"))
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = str(TMP / "data")

from form import multiphoto as MP  # noqa: E402

BG, CARD, PART = (236, 233, 226), (40, 70, 150), (30, 30, 34)
TRUTH = {"x": 60.0, "y": 40.0, "z": 30.0, "hole_z": 10.0, "hole_y": 8.0}
S_PX = 6.0                                   # pixels per millimetre in the photos


def bracket():
    from build123d import Box, Cylinder, Pos, Rot, Align
    A = (Align.MIN, Align.MIN, Align.MIN)
    b = Box(60, 40, 10, align=A) + Pos(0, 0, 10) * Box(20, 40, 20, align=A)
    b = b - Pos(40, 20, -1) * Cylinder(5, 12, align=(Align.CENTER, Align.CENTER, Align.MIN))
    b = b - Pos(10, -1, 22) * (Rot(-90, 0, 0) * Cylinder(4, 42, align=(Align.CENTER, Align.CENTER, Align.MIN)))
    return b


BUSH = {"flange_d": 40.0, "body_d": 24.0, "length": 30.0, "flange_t": 6.0, "bore_d": 12.0}


def bushing():
    """A flanged bushing along Z: flange Ø40 x 6, body Ø24 to 30 long, bore Ø12 through."""
    from build123d import Align, Cylinder, Pos
    A = (Align.CENTER, Align.CENTER, Align.MIN)
    b = Cylinder(20, 6, align=A) + Cylinder(12, 30, align=A)
    return b - Pos(0, 0, -1) * Cylinder(6, 32, align=A)


def tris(shape) -> np.ndarray:
    v, t = shape.tessellate(0.01, 0.2)
    P = np.array([(p.X, p.Y, p.Z) for p in v])
    return P[np.array(t)]


def _rrect(w, h, r, n=12):
    pts = []
    for cx, cy, a0 in ((w - r, r, -90), (w - r, h - r, 0), (r, h - r, 90), (r, r, 180)):
        pts += [(cx + r * math.cos(math.radians(a0 + 90 * k / n)), cy + r * math.sin(math.radians(a0 + 90 * k / n)))
                for k in range(n + 1)]
    return pts


def photo(T, view, path, card=True, angle=0.0, noise=0.01, ss=3, seed=0):
    """An orthographic picture of the triangles in a view, the card beside it in the same plane."""
    from PIL import Image, ImageDraw, ImageFilter
    from form.render import _raster
    k = S_PX * ss
    W, H = 1300 * ss, 900 * ss
    U, V = MP._uv(T, view)
    ox, oy = 750 * ss - U.min() * k, 700 * ss + V.min() * k      # part's lower-left at (750, 700) px
    X = ox + U * k
    Y = oy - V * k
    _z, ib = _raster(X, Y, np.zeros_like(X), W, H)
    im = np.empty((H, W, 3), np.uint8)
    im[:] = BG
    im[ib >= 0] = PART
    img = Image.fromarray(im)
    if card:
        ImageDraw.Draw(img).polygon([(40 * ss + x * k, 60 * ss + y * k) for x, y in _rrect(85.60, 53.98, 3.18)], fill=CARD)
    if angle:
        img = img.rotate(angle, resample=Image.BICUBIC, fillcolor=BG)
    img = img.resize((W // ss, H // ss), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6))
    a = np.asarray(img, float) / 255.0
    a = a + np.random.default_rng(seed).normal(0, noise, a.shape)
    Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(path)
    return path


SHAPE = None
PHOTOS = {}


def setUpModule():
    global SHAPE
    SHAPE = bracket()
    T = tris(SHAPE)
    PHOTOS["front"] = photo(T, "front", str(TMP / "front.png"), seed=1)
    PHOTOS["right"] = photo(T, "right", str(TMP / "right.png"), angle=3.0, seed=2)
    PHOTOS["top"] = photo(T, "top", str(TMP / "top.png"), seed=3)
    PHOTOS["right_nocard"] = photo(T, "right", str(TMP / "right_nocard.png"), card=False, seed=4)
    PHOTOS["front_nocard"] = photo(T, "front", str(TMP / "front_nocard.png"), card=False, seed=5)
    B = tris(bushing())
    PHOTOS["bush_top"] = photo(B, "top", str(TMP / "bush_top.png"), seed=6)
    PHOTOS["bush_front"] = photo(B, "front", str(TMP / "bush_front.png"), angle=2.0, seed=7)


def _row(conv, rid):
    return next(r for r in conv["dimensions"] if r["id"] == rid)


class Scale(unittest.TestCase):
    def test_card_scale_per_view(self):
        conv = MP.read([PHOTOS["front"], PHOTOS["right"], PHOTOS["top"]], ["front", "side", "top"])
        for v in conv["views"]:
            self.assertEqual(v["scale"]["kind"], "card")
            err = abs(v["mm_per_px"] * S_PX - 1.0)
            self.assertLessEqual(err, v["scale_relative_uncertainty"], v)

    def test_scale_transferred_from_another_view(self):
        conv = MP.read([PHOTOS["front"], PHOTOS["right_nocard"]], ["front", "right"])
        side = next(v for v in conv["views"] if v["view"] == "right")
        self.assertEqual(side["scale"]["kind"], "transferred")
        self.assertTrue(any("no reference found" in a for a in conv["assumed"]))
        r = _row(conv, "size_y")
        self.assertLessEqual(abs(r["value_mm"] - TRUTH["y"]), r["sigma_mm"], r)

    def test_scale_from_a_given_dimension(self):
        conv = MP.read([PHOTOS["front_nocard"], PHOTOS["right_nocard"]], ["front", "right"], reference={"kind": "none"},
                       dimension={"axis": "x", "mm": 60.0, "tolerance_mm": 0.05})
        self.assertEqual(conv["status"], "ready")
        for a in "yz":
            r = _row(conv, f"size_{a}")
            self.assertLessEqual(abs(r["value_mm"] - TRUTH[a]), r["sigma_mm"], r)

    def test_no_scale_at_all_is_refused(self):
        with self.assertRaises(MP.MultiPhotoError):
            MP.read([PHOTOS["front_nocard"]], ["front"], reference={"kind": "none"})


class Recovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conv = MP.read([PHOTOS["front"], PHOTOS["right"], PHOTOS["top"]], ["front", "side", "top"])

    def test_sizes_within_sigma(self):
        for a in "xyz":
            r = _row(self.conv, f"size_{a}")
            print(f"  size {a}: true {TRUTH[a]:.2f} recovered {r['value_mm']:.3f} sigma {r['sigma_mm']:.3f}")
            self.assertEqual(r["how_known"], "assumed")
            self.assertLessEqual(abs(r["value_mm"] - TRUTH[a]), r["sigma_mm"], r)
        self.assertEqual(len(_row(self.conv, "size_x")["from"]), 2)        # x seen in front and top

    def test_holes_within_sigma(self):
        holes = [r for r in self.conv["dimensions"] if r["id"].startswith("hole_")]
        self.assertEqual(len(holes), 2, holes)
        by_axis = {("Z" if "along Z" in r["what"] else "Y"): r for r in holes}
        for ax, true in (("Z", TRUTH["hole_z"]), ("Y", TRUTH["hole_y"])):
            r = by_axis[ax]
            print(f"  hole along {ax}: true {true:.2f} recovered {r['value_mm']:.3f} sigma {r['sigma_mm']:.3f}")
            self.assertLessEqual(abs(r["value_mm"] - true), r["sigma_mm"], r)
        hz = by_axis["Z"]["at_mm"]
        self.assertLess(abs(hz["x"] - 40) + abs(hz["y"] - 20), 4 * by_axis["Z"]["position_sigma_mm"] + 0.2, hz)

    def test_step_profile_found(self):
        prof = [p for p in self.conv["model"]["profiles"] if p["view"] == "front"]
        self.assertEqual(len(prof), 1)
        self.assertEqual(len(prof[0]["poly"]), 6, prof)

    def test_missing_axis_asks(self):
        conv = MP.read([PHOTOS["front"]], ["front"])
        self.assertEqual(conv["status"], "ask")
        self.assertIn("Y", conv["questions"][0]["question"])

    def test_source_builds_and_every_param_assumed(self):
        from form.drawing import tocad
        src, values, params = MP.source(self.conv, "Bracket", "front.png, right.png, top.png")
        self.assertTrue(params)
        for p in params:
            self.assertEqual(p["provenance"], "assumed")
            self.assertIn("sigma", p["doc"])
        shape = tocad.build_in_process(src, values)
        bb = shape.bounding_box()
        for got, a in ((bb.size.X, "x"), (bb.size.Y, "y"), (bb.size.Z, "z")):
            self.assertLessEqual(abs(got - TRUTH[a]), 2 * _row(self.conv, f"size_{a}")["sigma_mm"] + 0.01)
        res = MP.residual(tris(shape), self.conv["_vs"])
        for r in res:
            print(f"  residual {r['view']}: IoU {r['iou']:.4f} contour mean {r['contour_distance']['mean_mm']:.3f} "
                  f"p95 {r['contour_distance']['p95_mm']:.3f} max {r['contour_distance']['max_mm']:.3f} mm")
            self.assertGreater(r["iou"], 0.97, r)
            self.assertLess(r["contour_distance"]["mean_mm"], 0.3, r)


class NotApplied(unittest.TestCase):
    def test_a_fillet_with_no_edge_is_reported_not_skipped(self):
        conv = MP.read([PHOTOS["front"], PHOTOS["right"], PHOTOS["top"]], ["front", "side", "top"])
        # a rounded corner in the middle of the front face: after the intersection there is no edge there
        conv["model"]["corners"].append({"view": "front", "axes": ("x", "z"), "normal": "y", "kind": "fillet",
                                         "r": 3.0, "at": (40.0, 5.0)})
        conv["_sig"]["fillet"].append(0.2)
        src, values, params, shape, missed = MP.prepare(conv, "Bracket", "front.png, right.png, top.png")
        self.assertEqual(len(missed), 1, missed)
        na = missed[0]
        self.assertEqual(na["feature"], "round_1")
        self.assertIn("fillet r=3.00", na["what"])
        self.assertEqual(na["reason"], "edge missing after intersection")
        p = next(p for p in params if p["key"] == "r1")
        self.assertEqual(p["provenance"], "assumed")
        self.assertIn("NOT APPLIED", p["doc"])
        self.assertIn("NOT APPLIED", src)
        self.assertIn("# Not applied on the built solid", src)
        self.assertGreater(shape.volume, 0)

    def test_the_bracket_has_nothing_unapplied(self):
        conv = MP.read([PHOTOS["front"], PHOTOS["right"], PHOTOS["top"]], ["front", "side", "top"])
        *_rest, missed = MP.prepare(conv, "Bracket", "x")
        self.assertEqual(missed, [])


class Revolve(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conv = MP.read([PHOTOS["bush_top"], PHOTOS["bush_front"]], ["top", "front"])

    def test_turned_route_and_dimensions_within_sigma(self):
        c = self.conv
        self.assertEqual(c["route"], "revolve")
        self.assertEqual(c["model"]["axis"], "z")
        diams = sorted((r for r in c["dimensions"] if r["id"].startswith("diameter_")), key=lambda r: r["value_mm"])
        self.assertEqual(len(diams), 2, diams)
        steps = [r for r in c["dimensions"] if r["id"].startswith("step_")]
        bore = [r for r in c["dimensions"] if r["id"].startswith("bore_")]
        checks = [(diams[0], BUSH["body_d"]), (diams[1], BUSH["flange_d"]), (bore[0], BUSH["bore_d"]),
                  (_row(c, "size_z"), BUSH["length"])]
        by_len = sorted(steps, key=lambda r: r["value_mm"])
        checks += [(by_len[0], BUSH["flange_t"]), (by_len[1], BUSH["length"] - BUSH["flange_t"])]
        for r, true in checks:
            print(f"  bushing {r['id']}: true {true:.2f} recovered {r['value_mm']:.3f} sigma {r['sigma_mm']:.3f}")
            self.assertEqual(r["how_known"], "assumed")
            self.assertLessEqual(abs(r["value_mm"] - true), r["sigma_mm"], r)

    def test_builds_a_revolve_and_matches_the_photos(self):
        src, values, params, shape, missed = MP.prepare(self.conv, "Bushing", "bush_top.png, bush_front.png")
        self.assertIn("revolve(", src)
        self.assertEqual(missed, [])
        self.assertTrue(all(p["provenance"] == "assumed" for p in params))
        true_vol = math.pi / 4 * (40 ** 2 * 6 + 24 ** 2 * 24 - 12 ** 2 * 30)
        self.assertLess(abs(shape.volume / true_vol - 1), 0.02)
        for r in MP.residual(tris(shape), self.conv["_vs"]):
            print(f"  bushing residual {r['view']}: IoU {r['iou']:.4f} contour mean {r['contour_distance']['mean_mm']:.3f} "
                  f"p95 {r['contour_distance']['p95_mm']:.3f} max {r['contour_distance']['max_mm']:.3f} mm")
            self.assertGreater(r["iou"], 0.97, r)

    def test_a_round_outline_without_a_profile_view_says_box(self):
        conv = MP.read([PHOTOS["bush_top"]], ["top"], dimension={"axis": "z", "mm": 30.0})
        self.assertEqual(conv["route"], "prismatic")
        self.assertTrue(any("round outline approximated as box" in n["reason"] for n in conv["not_applied"]), conv)


class EndToEnd(unittest.TestCase):
    def test_tool_call(self):
        from form import mcp_server
        m = mcp_server.build()
        names = [t.name for t in asyncio.run(m.list_tools())]
        self.assertIn("photos_to_cad", names)
        res = asyncio.run(m.call_tool("photos_to_cad", {"photos": [PHOTOS["front"], PHOTOS["right"], PHOTOS["top"]],
                                                         "views": ["front", "side", "top"], "name": "Bracket"}))
        import json
        if isinstance(res, tuple):
            out = res[1]
        else:
            self.assertFalse(getattr(res, "isError", False), res)
            out = getattr(res, "structuredContent", None) or json.loads(res.content[0].text)
        out = out.get("result", out)
        self.assertEqual(out["status"], "ready")
        self.assertTrue(out["project"])
        self.assertEqual(len(out["residual"]), 3)
        for r in out["residual"]:
            self.assertGreater(r["iou"], 0.97, r)
        self.assertTrue(all(p["provenance"] == "assumed" for p in out["parameters"]))
        for a, got in zip("xyz", out["built_bbox_mm"]):
            self.assertLessEqual(abs(got - TRUTH[a]), 2 * _row(out, f"size_{a}")["sigma_mm"] + 0.02)


if __name__ == "__main__":
    unittest.main()
