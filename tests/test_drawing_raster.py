"""Raster drawings (form/drawing/raster.py) and model-versus-drawing comparison (form/drawing/compare.py).

The sheets are the engine's own drawings of known parts (tests/test_drawing_tocad.py: a block with counterbored
holes, an L-bracket, a flange), drawn as pictures by render.pil at 3.7 px/mm (an A3 sheet 1554 px across, like a
scanned or exported PNG) and 6 px/mm. The truth is the sheet scene the picture was drawn from: each view's box in
sheet millimetres, and the numbers printed on it. Hand-checked numbers: the block is 80 x 50 x 20 mm at 1:1 with
2 x Ø6.6 holes under Ø11 counterbores 50 mm apart; the L-bracket sheet is at 2:1.
"""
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
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
TMP = Path(tempfile.mkdtemp(prefix="form-raster-"))
atexit.register(shutil.rmtree, TMP, True)
os.environ.setdefault("FORM_DATA", str(TMP / "data"))

import test_drawing_tocad as T  # noqa: E402

from form.drawing import compare, fcstd, raster, render, scene, tocad, views  # noqa: E402

PPM = 3.7
SHEETS = {}


def sheet_png(name: str, ppm: float = PPM) -> Path:
    f = TMP / f"{name}-{ppm}.png"
    if not f.exists():
        shape, vals = T.PARTS[name]()
        sc = T._made(shape, vals)
        SHEETS[(name, ppm)] = sc
        render.pil(render.themed(sc, "paper"), str(f), ppm)
    return f


def truth_views(name: str, ppm: float = PPM) -> dict:
    """{view name: [x0, y0, x1, y1]} page pixels (y down) of each view group of the sheet the picture was drawn from."""
    sheet_png(name, ppm)
    sc = SHEETS[(name, ppm)]
    H = sc["size"][1]
    return {g["meta"]["view"]: [g["bbox"][0] * ppm, (H - g["bbox"][3]) * ppm, g["bbox"][2] * ppm, (H - g["bbox"][1]) * ppm]
            for g in scene.groups(sc, "view")}


def inside(inner, outer, pad=3.0) -> bool:
    return inner[0] >= outer[0] - pad and inner[1] >= outer[1] - pad and inner[2] <= outer[2] + pad and \
        inner[3] <= outer[3] + pad


def model_views(shape):
    names = list(compare.ORTHO) + ["iso"]
    return {n: views.project(shape, n, hidden=(n != "iso")) for n in names}, views.measure(shape)


def wrong_block():
    """The block 10 mm too long, its holes 60 mm apart instead of 50."""
    from build123d import Align, Box, Cylinder, Pos
    s = Box(90, 50, 20)
    for x in (-30, 30):
        s -= Pos(x, 0, 0) * Cylinder(3.3, 30)
        s -= Pos(x, 0, 4) * Cylinder(5.5, 12, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return s


class Crops(unittest.TestCase):
    def test_pixels_and_fractions_name_the_same_region(self):
        pg = raster.load(sheet_png("block"))
        W, H = pg.size
        self.assertEqual((W, H), (1554, 1099))                  # A3 at 3.7 px/mm
        a, ia = raster.crop(pg, [0.25, 0.1, 0.5, 0.3], scale=3)
        b, ib = raster.crop(pg, [388.5, 109.9, 777, 329.7], scale=3)
        self.assertEqual(ia["region_px"], ib["region_px"])
        self.assertEqual(ia["region_px"], [388, 109, 777, 330])
        self.assertEqual(a.size, (round(389 * 3), round(221 * 3)))
        self.assertEqual(ia["scale"], 3.0)
        self.assertIn("resampled", ia["how"])

    def test_scale_is_held_to_the_output_limit(self):
        pg = raster.load(sheet_png("block"))
        im, info = raster.crop(pg, [0, 0, 1, 1], scale=4)
        self.assertLessEqual(max(im.size), raster.MAX_OUT_PX)
        self.assertIn("scale_note", info)

    def test_a_region_off_the_page_is_refused(self):
        pg = raster.load(sheet_png("block"))
        for bad in ([5000, 5000, 6000, 6000], [0.5, 0.5, 0.5, 0.9], [1, 2, 3]):
            with self.assertRaises(raster.RasterError):
                raster.crop(pg, bad)

    def test_a_pdf_page_is_rendered_again_for_a_crop(self):
        from PIL import Image
        pdf = TMP / "scan.pdf"
        Image.open(sheet_png("block")).save(pdf, "PDF", resolution=94.0)   # a scan: a picture in a PDF, no text
        pg = raster.load(pdf)
        self.assertEqual(pg.kind, "pdf")
        self.assertEqual(max(pg.size), raster.PDF_BASE_PX)
        self.assertAlmostEqual(pg.mm_per_px * pg.size[0], 420.0, delta=1.0)  # the page size says the sheet size
        im, info = raster.crop(pg, [0.25, 0.1, 0.5, 0.3], scale=2)
        self.assertIn("rendered again", info["how"])
        w = info["region_px"][2] - info["region_px"][0]
        self.assertAlmostEqual(im.size[0], 2 * w, delta=2)

    def test_grid_labels_page_pixels(self):
        pg = raster.load(sheet_png("block"))
        small = pg.image.resize((777, 550))
        g = raster.with_grid(small, pg.size)
        self.assertEqual(g.size, small.size)
        import numpy as np
        self.assertFalse(np.array_equal(np.asarray(g), np.asarray(small)))


class Views(unittest.TestCase):
    def check(self, name, ppm=PPM):
        found = raster.views(raster.load(sheet_png(name, ppm)))
        truth = truth_views(name, ppm)
        blocks = {b["id"]: b for b in found["blocks"]}
        kinds = [b["kind"] for b in found["blocks"]]
        self.assertEqual(kinds.count("title_block"), 1, kinds)
        hosts = {}
        for vn, box in truth.items():                          # each true view inside exactly one block
            hs = [b["id"] for b in found["blocks"] if inside(box, b["box"])]
            self.assertEqual(len(hs), 1, (name, vn, box, [(b["id"], b["box"]) for b in found["blocks"]]))
            hosts[vn] = hs[0]
        self.assertEqual(len(set(hosts.values())), len(truth), hosts)     # no two views merged
        self.assertEqual(blocks[hosts["iso"]]["kind"] if name != "flange" else "isometric", "isometric")
        first = found["names"]["first"]                         # the sheets are first angle
        for vn in ("front", "top", "right"):
            self.assertEqual(first.get(vn), hosts[vn], (name, vn, first, hosts))
        self.assertEqual(found["names"]["third"]["front"], hosts["front"])
        self.assertIn("layout", found["names"]["read_from"])
        return found, hosts

    def test_block(self):
        self.check("block")
        self.check("block", 6.0)

    def test_close_views_stay_apart(self):
        # the L-bracket's top view and isometric nearly touch (a leader's text 2 mm from the isometric)
        self.check("lbracket")

    def test_turned_part(self):
        self.check("flange")
        self.check("shaft")

    def test_tiles_and_overview_are_written(self):
        pg = raster.load(sheet_png("block"))
        d = TMP / "tiles-block"
        r = raster.read_sheet(pg, d, want_ocr=False)
        own = [t for t in r["tiles"] if t["kind"] != "grid"]
        self.assertEqual(len(own), len(r["blocks"]))
        self.assertEqual(sum(t["kind"] == "grid" for t in r["tiles"]), 6)
        for t in own:
            self.assertTrue(Path(t["file"]).is_file())
            self.assertGreaterEqual(t["scale"], 1.0)
            self.assertLessEqual(t["scale"], 4.0)
        self.assertTrue(Path(r["overview_file"]).is_file())
        self.assertFalse(r["ocr"]["ran"])

    def test_a_blank_picture_has_no_views(self):
        from PIL import Image
        f = TMP / "blank.png"
        Image.new("RGB", (400, 300), "white").save(f)
        self.assertTrue(raster.views(raster.load(f)).get("empty"))
        self.assertIsNone(raster.looks_like_drawing(f))


class Ocr(unittest.TestCase):
    def test_without_a_module_it_says_so(self):
        with mock.patch.object(raster, "_ENGINE", (None, "no OCR module is installed")):
            r = raster.ocr(raster.load(sheet_png("block")))
        self.assertFalse(r["available"])
        self.assertIn("pip install", r["how"])
        self.assertEqual(r["words"], [])

    def test_words_are_marked_unsure_by_confidence_and_shape(self):
        w = raster._word("5O", [0, 0, 10, 10], 0.99, 100, 100, False)
        self.assertTrue(w["unsure"])                              # a letter O among digits
        w = raster._word("@6.6", [0, 0, 10, 10], 0.99, 100, 100, False)
        self.assertEqual(w["text"], "Ø6.6")
        self.assertEqual(w["dimension"]["kind"], "diameter")
        w = raster._word("65", [0, 0, 10, 10], 0.6, 100, 100, False)
        self.assertTrue(w["unsure"])
        self.assertIn("confidence", w["why"])
        w = raster._word("65", [10, 20, 30, 40], 0.99, 100, 200, False)
        self.assertFalse(w["unsure"])
        self.assertEqual(w["box_frac"], [0.1, 0.1, 0.3, 0.2])

    @unittest.skipUnless(raster.ocr_engine()[0], "no OCR module installed (optional)")
    def test_reads_the_block_dimensions(self):
        r = raster.ocr(raster.load(sheet_png("block", 6.0)))
        vals = {w["dimension"]["value"] for w in r["dimensions"] if not w["unsure"]}
        # the block's sheet prints 80 (length), 50 (width), 15 and 65 (hole positions); hand-checked on the picture
        self.assertTrue({80.0, 50.0, 15.0, 65.0} <= vals, vals)


class DrawingToCad(unittest.TestCase):
    def test_a_picture_of_a_drawing_comes_back_as_views_to_read(self):
        out = tocad.convert(str(sheet_png("block")), out_dir=TMP / "tocad-tiles")
        self.assertEqual(out["status"], "raster", out.get("reason"))
        vs = [b for b in out["views"]["blocks"] if b["kind"] in ("view", "isometric", "section")]
        self.assertEqual(len(vs), 4)
        self.assertTrue(any("compare_drawing" in s for s in out["steps"]))
        self.assertNotIn("source", out)                          # nothing is built from pixels

    def test_triage_routes_a_picture_of_a_drawing(self):
        from form import triage
        t = triage.triage(str(sheet_png("lbracket")))
        self.assertEqual(t["route"], "drawing", t)
        self.assertIn("drawing_views", t["steps"][0])


class Compare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pg = raster.load(sheet_png("block"))
        shape, _ = T.PARTS["block"]()
        cls.good = compare.compare(cls.pg, *model_views(shape), rows=[{"text": "80"}, {"text": "81"}, {"text": "Ø6.6"},
                                                                     {"text": "50"}], sheet="A3",
                                   out_dir=TMP / "cmp-good")
        cls.bad = compare.compare(cls.pg, *model_views(wrong_block()), sheet="A3", out_dir=TMP / "cmp-bad")

    def by(self, res):
        return {v["model_view"]: v for v in res["views"] if v.get("matched")}

    def test_a_faithful_model_lands_on_the_drawing(self):
        v = self.by(self.good)
        self.assertTrue({"front", "top", "right", "iso"} <= set(v), v.keys())
        for n in ("front", "top", "right", "iso"):
            self.assertGreaterEqual(v[n]["model_lines_on_drawing"], 0.98, (n, v[n]))
        self.assertEqual(self.good["drawing_scale"], "1:1")      # the sheet's own scale, from A3 at 1554 px
        self.assertAlmostEqual(self.good["common_px_per_model_mm"], PPM, delta=0.04 * PPM)
        self.assertLess(self.good["scale_spread"], 0.06)
        for im in self.good["images"]:
            self.assertTrue(Path(im["file"]).is_file())

    def test_a_wrong_model_shows_where(self):
        v = self.by(self.bad)
        worst = min(v[n]["model_lines_on_drawing"] for n in ("front", "top") if n in v)
        self.assertLess(worst, 0.97, v)
        top = v["top"]
        self.assertTrue(top["model_lines_missing_on_drawing"], top)
        x0, y0, x1, y1 = top["model_lines_missing_on_drawing"][0]["box_px"]
        tb = truth_views("block")["top"]                          # the misplaced hole: right half of the top view
        self.assertGreater((x0 + x1) / 2, (tb[0] + tb[2]) / 2)

    def test_typed_dimensions_are_judged_on_the_model(self):
        rows = {r["text"]: r for r in self.good["dimensions"]["rows"]}
        self.assertEqual(rows["80"]["status"], "PASS")
        self.assertEqual(rows["50"]["status"], "PASS")
        self.assertEqual(rows["Ø6.6"]["status"], "PASS")
        self.assertEqual(rows["81"]["status"], "FAIL")
        self.assertAlmostEqual(rows["81"]["model"], 80.0, places=3)

    def test_named_regions_compare_only_those(self):
        shape, _ = T.PARTS["block"]()
        tv = truth_views("block")
        reg = {"top": [tv["top"][0] - 20, tv["top"][1] - 20, tv["top"][2] + 20, tv["top"][3] + 20]}
        r = compare.compare(self.pg, *model_views(shape), regions=reg)
        self.assertEqual([v["model_view"] for v in r["views"]], ["top"])
        self.assertEqual(r["views"][0]["by"], "given")
        self.assertGreaterEqual(r["views"][0]["model_lines_on_drawing"], 0.98)
        with self.assertRaises(ValueError):
            compare.compare(self.pg, *model_views(shape), regions={"side": [0, 0, 1, 1]})


def _fcstd(path: Path, shape, bodies=1):
    """A FreeCAD document as FreeCAD writes it: Document.xml and the Body's shape as a BRep file."""
    from OCP.BRepTools import BRepTools
    brp = TMP / "body.brp"
    BRepTools.Write_s(shape.wrapped, str(brp))
    objs = "".join(f'<Object type="PartDesign::Body" name="Body{i}" id="{i}"/>' for i in range(bodies))
    objs += '<Object type="Sketcher::SketchObject" name="Sketch" id="99"/>'
    data = "".join(f'<Object name="Body{i}"><Properties Count="2"><Property name="Shape" type="Part::PropertyPartShape">'
                   f'<Part file="Body{i}.Shape.brp"/></Property><Property name="Tip" type="App::PropertyLink">'
                   f'<Link value="Pad"/></Property></Properties></Object>' for i in range(bodies))
    xml = (f'<?xml version="1.0" encoding="utf-8"?><Document SchemaVersion="4"><Objects Count="{bodies + 1}">{objs}'
           f'</Objects><ObjectData Count="{bodies}">{data}</ObjectData></Document>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Document.xml", xml)
        for i in range(bodies):
            z.write(brp, f"Body{i}.Shape.brp")
        z.writestr("Sketch.Shape.brp", "")
    return path


class FreeCadFile(unittest.TestCase):
    def test_the_body_solid_is_read_without_freecad(self):
        from form.drawing import kernel_ops
        shape, _ = T.PARTS["block"]()
        f = _fcstd(TMP / "block.FCStd", shape)
        path, info = fcstd.solid_file(f, TMP / "fc-cache")
        self.assertEqual(info["objects"], ["Body0"])
        self.assertIn("PartDesign Body", info["read"])
        got = kernel_ops.load_solid(str(path))
        self.assertAlmostEqual(got.volume, shape.volume, delta=1e-6 * shape.volume)
        two = _fcstd(TMP / "two.FCStd", shape, bodies=2)
        path2, info2 = fcstd.solid_file(two, TMP / "fc-cache")
        self.assertIn("2 PartDesign Bodies", info2["read"])
        self.assertAlmostEqual(kernel_ops.load_solid(str(path2)).volume, 2 * shape.volume, delta=1e-5 * shape.volume)

    def test_not_a_freecad_file(self):
        bad = TMP / "bad.FCStd"
        bad.write_bytes(b"not a zip")
        with self.assertRaises(fcstd.FcstdError):
            fcstd.solid_file(bad, TMP / "fc-cache")
        empty = TMP / "empty.FCStd"
        with zipfile.ZipFile(empty, "w") as z:
            z.writestr("Document.xml", '<Document><Objects><Object type="PartDesign::Body" name="Body"/></Objects>'
                                       '<ObjectData><Object name="Body"><Properties/></Object></ObjectData></Document>')
        with self.assertRaises(fcstd.FcstdError):
            fcstd.solid_file(empty, TMP / "fc-cache")


def _content(res):
    blocks = res[0] if isinstance(res, tuple) else getattr(res, "content", res)
    texts = [b.text for b in blocks if getattr(b, "type", "") == "text"]
    images = [b for b in blocks if getattr(b, "type", "") == "image"]
    return texts, images


class Tools(unittest.TestCase):
    """The MCP tools end to end: a region of a picture, the views of a sheet, and an .FCStd laid over the sheet."""

    def test_tools(self):
        from form import mcp_server
        m = mcp_server.build()
        names = {t.name for t in asyncio.run(m.list_tools())}
        self.assertTrue({"read_document", "drawing_views", "compare_drawing"} <= names)
        png = str(sheet_png("block"))
        texts, images = _content(asyncio.run(m.call_tool("read_document", {"source": png, "region": [0.25, 0.1, 0.5, 0.3],
                                                                          "scale": 2})))
        self.assertEqual(len(images), 1)
        self.assertIn("1554 x 1099 px", texts[-1])
        texts, images = _content(asyncio.run(m.call_tool("read_document", {"source": png})))
        self.assertIn("1554 x 1099 px", texts[-1])
        texts, images = _content(asyncio.run(m.call_tool("drawing_views", {"source": png, "ocr": "off"})))
        info = json.loads(texts[-1])
        self.assertEqual(sum(b["kind"] in ("view", "isometric") for b in info["blocks"]), 4)
        self.assertGreaterEqual(len(images), 1 + 5)                 # the overview and a tile per block
        shape, _ = T.PARTS["block"]()
        fc = str(_fcstd(TMP / "tool-block.FCStd", shape))
        texts, images = _content(asyncio.run(m.call_tool("compare_drawing", {
            "source": png, "model": fc, "sheet": "A3", "rows": [{"text": "80"}, {"text": "81"}], "images": "overlay"})))
        res = json.loads(texts[-1])
        self.assertEqual(res["model"]["kind"], "file")
        self.assertEqual(res["drawing_scale"], "1:1")
        self.assertEqual([r["status"] for r in res["dimensions"]["rows"]], ["PASS", "FAIL"])
        self.assertEqual(len(images), sum(v.get("matched", False) for v in res["views"]))


if __name__ == "__main__":
    unittest.main()
