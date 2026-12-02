"""Pre-launch review fixes in the drawing reader (form/drawing/raster.py, compare.py, fcstd.py, tocad.py and
form/documents.py): 16-bit grey pictures, EXIF orientation, very large pictures, the shared sheet scale, the tile
folder per page, and FreeCAD files that unpack to too much or name a shape file the kernel would read as a list.

The comparison sheet is the engine's own drawing of the block (tests/test_drawing_raster.py: 80 x 50 x 20 mm at
1:1, drawn at 3.7 px/mm) with its views cut out and pasted onto a blank page: front and top at the sheet's scale,
the right view at twice it (a detail view at 2:1) and the isometric at 1.6 times it.
"""
import atexit
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
TMP = Path(tempfile.mkdtemp(prefix="form-drawrev-"))
atexit.register(shutil.rmtree, TMP, True)
os.environ.setdefault("FORM_DATA", str(TMP / "data"))

import test_drawing_raster as R  # noqa: E402

from form import documents  # noqa: E402
from form.drawing import compare, fcstd, raster, tocad  # noqa: E402


def lines_picture(a: np.ndarray, paper, ink) -> np.ndarray:
    """Two boxes drawn as 3 px lines on paper: enough ink to be read as views."""
    a[:] = paper
    for x0, y0, x1, y1 in ((40, 40, 260, 200), (340, 40, 560, 200)):
        a[y0:y0 + 3, x0:x1] = ink
        a[y1 - 3:y1, x0:x1] = ink
        a[y0:y1, x0:x0 + 3] = ink
        a[y0:y1, x1 - 3:x1] = ink
    return a


class GreyDepth(unittest.TestCase):
    def test_a_16_bit_grey_png_is_read_with_its_lines(self):
        from PIL import Image
        a = lines_picture(np.zeros((240, 600), np.uint16), 4000, 900)     # a 12-bit scan in a 16-bit file
        f = TMP / "grey16.png"
        Image.fromarray(a).save(f)
        with Image.open(f) as im:
            self.assertTrue(im.mode.startswith("I"), im.mode)
        pg = raster.load(f)
        g = np.asarray(pg.image.convert("L"))
        self.assertLess(int(g.min()), 30)
        self.assertGreater(int(g.max()), 225)
        found = raster.views(pg)
        self.assertFalse(found.get("empty"), found)
        self.assertGreaterEqual(len(found["blocks"]), 1)

    def test_a_flat_16_bit_picture_stays_flat(self):
        from PIL import Image
        f = TMP / "flat16.png"
        Image.fromarray(np.full((50, 80), 60000, np.uint16)).save(f)
        g = np.asarray(raster.load(f).image.convert("L"))
        self.assertEqual(int(g.min()), 255)


def sideways_jpeg(name: str) -> Path:
    """A 300 x 100 px picture stored as it left the camera, with EXIF orientation 6 (turn 90 degrees to view)."""
    from PIL import Image
    im = Image.new("RGB", (300, 100), (255, 255, 255))
    exif = Image.Exif()
    exif[0x0112] = 6
    f = TMP / name
    im.save(f, "JPEG", exif=exif.tobytes())
    return f


class Orientation(unittest.TestCase):
    def test_the_raster_reader_turns_a_photo_upright(self):
        self.assertEqual(raster.load(sideways_jpeg("side-r.jpg")).size, (100, 300))

    def test_read_document_turns_a_photo_upright(self):
        from PIL import Image
        out = documents.render(sideways_jpeg("side-d.jpg"))
        self.assertEqual(Image.open(io.BytesIO(out["images"][0])).size, (100, 300))


class LargePictures(unittest.TestCase):
    def test_a_picture_over_the_edge_limit_is_reduced_and_says_so(self):
        f = R.sheet_png("block")
        with mock.patch.object(raster, "MAX_PAGE_EDGE", 1000):
            pg = raster.load(f)
        W0 = 1554
        self.assertLessEqual(max(pg.size), 1000)
        d = pg.downscaled
        self.assertIsNotNone(d)
        self.assertEqual(d["original_px"][0], W0)
        self.assertAlmostEqual(d["factor"], W0 / 1000, delta=0.01)
        self.assertEqual(d["page_px"], list(pg.size))
        found = raster.views(pg)
        self.assertEqual(found["downscaled"], d)
        self.assertGreaterEqual(len([b for b in found["blocks"] if b["kind"] in ("view", "isometric")]), 3)
        shape, _ = R.T.PARTS["block"]()
        tv = R.truth_views("block")["top"]
        W, H = 1554.0, R.SHEETS[("block", R.PPM)]["size"][1] * R.PPM
        reg = {"top": [(tv[0] - 20) / W, (tv[1] - 20) / H, (tv[2] + 20) / W, (tv[3] + 20) / H]}
        res = compare.compare(pg, *R.model_views(shape), regions=reg)
        self.assertEqual(res["downscaled"], d)
        self.assertGreaterEqual(res["views"][0]["model_lines_on_drawing"], 0.95)

    def test_a_picture_over_the_pixel_limit_is_reduced(self):
        f = R.sheet_png("block")
        with mock.patch.object(raster, "MAX_PAGE_PIXELS", 400_000):
            pg = raster.load(f)
        self.assertLessEqual(pg.size[0] * pg.size[1], 400_000)
        self.assertIsNotNone(pg.downscaled)

    def test_a_picture_within_the_limits_is_untouched(self):
        pg = raster.load(R.sheet_png("block"))
        self.assertIsNone(pg.downscaled)
        self.assertNotIn("downscaled", raster.views(pg))


class SheetScale(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PIL import Image
        src = Image.open(R.sheet_png("block")).convert("RGB")
        tv = R.truth_views("block")
        page = Image.new("RGB", (1500, 1000), (255, 255, 255))
        cls.regions = {}
        x = 30
        for name, k, y in (("front", 1.0, 40), ("top", 1.0, 260), ("right", 2.0, 40), ("iso", 1.6, 500)):
            b = [int(tv[name][0]) - 4, int(tv[name][1]) - 4, int(tv[name][2]) + 5, int(tv[name][3]) + 5]
            piece = src.crop(b)
            if k != 1.0:
                piece = piece.resize((round(piece.size[0] * k), round(piece.size[1] * k)), Image.NEAREST)
            at = (x if name in ("front", "top") else 520, y)
            page.paste(piece, at)
            cls.regions[name] = [at[0] - 15, at[1] - 15, at[0] + piece.size[0] + 15, at[1] + piece.size[1] + 15]
        f = TMP / "mixed-scales.png"
        page.save(f)
        shape, _ = R.T.PARTS["block"]()
        cls.res = compare.compare(raster.load(f), *R.model_views(shape), regions=cls.regions)
        cls.by = {v["model_view"]: v for v in cls.res["views"] if v.get("matched")}

    def test_the_shared_scale_is_the_orthographic_views_one(self):
        self.assertAlmostEqual(self.res["common_px_per_model_mm"], R.PPM, delta=0.04 * R.PPM)
        for n in ("front", "top"):
            self.assertEqual(self.by[n]["fit"]["scale"], "shared", self.by[n])
            self.assertGreaterEqual(self.by[n]["model_lines_on_drawing"], 0.95, self.by[n])

    def test_a_view_at_another_scale_is_placed_at_its_own(self):
        for n, k in (("right", 2.0), ("iso", 1.6)):
            v = self.by[n]
            self.assertEqual(v["fit"]["scale"], "own", v)
            self.assertIn("why_own_scale", v["fit"])
            self.assertGreaterEqual(v["model_lines_on_drawing"], 0.9, v)
        self.assertAlmostEqual(self.by["right"]["fit"]["px_per_model_mm"], 2 * R.PPM, delta=0.06 * R.PPM)
        self.assertEqual(sorted(self.res["own_scale_views"]), ["iso", "right"])

    def test_the_isometric_takes_no_part_in_the_shared_scale(self):
        def t(name, s, f=0.9, kind=None):
            return {"kind": kind, "fits": [(f, name, 0, {"px_per_mm": s})]}
        views = [t("front", 3.7), t("top", 3.7), t("iso", 6.0, kind="isometric"), t("iso", 6.0)]
        self.assertAlmostEqual(compare.sheet_scale(views), 3.7)
        self.assertIsNone(compare.sheet_scale([t("iso", 6.0, kind="isometric")]))
        # the largest group of views at one scale wins over a median pulled by a detail view
        self.assertAlmostEqual(compare.sheet_scale([t("front", 3.7), t("top", 3.8), t("right", 7.4)]), 3.75)


class TilesPerPage(unittest.TestCase):
    def test_two_pages_of_one_file_have_their_own_tiles(self):
        f = TMP / "two-pages.pdf"
        f.write_bytes(b"%PDF-1.4 two pages")
        st = mock.Mock()
        st.root = TMP / "studio"
        seen = []

        def convert(path, name, page, out_dir):
            seen.append(out_dir)
            return {"status": "raster"}
        with mock.patch.object(tocad, "convert", convert):
            tocad.run(st, str(f), page=1)
            tocad.run(st, str(f), page=2)
        self.assertNotEqual(seen[0], seen[1])
        self.assertTrue(seen[0].name.endswith("-p1") and seen[1].name.endswith("-p2"), seen)


def _doc(path: Path, shape_name: str, shape_bytes: bytes) -> Path:
    xml = ('<?xml version="1.0" encoding="utf-8"?><Document SchemaVersion="4"><Objects Count="1">'
           '<Object type="PartDesign::Body" name="Body" id="1"/></Objects><ObjectData Count="1"><Object name="Body">'
           '<Properties Count="1"><Property name="Shape" type="Part::PropertyPartShape">'
           f'<Part file="{shape_name}"/></Property></Properties></Object></ObjectData></Document>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Document.xml", xml)
        z.writestr(shape_name, shape_bytes)
    return path


class FreeCadLimits(unittest.TestCase):
    def test_a_shape_named_as_a_list_is_not_read(self):
        secret = TMP / "not-a-shape.txt"
        secret.write_text("private")
        f = _doc(TMP / "list.FCStd", "Body.Shape.list", str(secret).encode())
        with self.assertRaises(fcstd.FcstdError):
            fcstd.solid_file(f, TMP / "fc-cache-list")
        self.assertFalse(list((TMP / "fc-cache-list").glob("*.list")))

    def test_a_shape_that_unpacks_too_large_is_refused(self):
        f = _doc(TMP / "bomb.FCStd", "Body.Shape.brp", b"0" * 200_000)     # deflates to a few hundred bytes
        with mock.patch.object(fcstd, "MAX_SHAPE_BYTES", 100_000):
            with self.assertRaises(fcstd.FcstdError) as e:
                fcstd.solid_file(f, TMP / "fc-cache-bomb")
        self.assertIn("more than", str(e.exception))

    def test_a_document_xml_that_unpacks_too_large_is_refused(self):
        f = _doc(TMP / "xmlbomb.FCStd", "Body.Shape.brp", b"x")
        with mock.patch.object(fcstd, "MAX_XML_BYTES", 100):
            with self.assertRaises(fcstd.FcstdError):
                fcstd.solid_file(f, TMP / "fc-cache-xml")

    def test_a_document_within_the_limits_reads(self):
        shape, _ = R.T.PARTS["block"]()
        path, info = fcstd.solid_file(R._fcstd(TMP / "ok.FCStd", shape), TMP / "fc-cache-ok")
        self.assertEqual(path.suffix, ".brp")
        self.assertEqual(info["objects"], ["Body0"])


if __name__ == "__main__":
    unittest.main()
