"""USDZ export, DWG through an installed writer only, and the honest refusal for Parasolid (X_T/X_B)."""
import os
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from form import dwg, formats, triage, usdz


def _box_stl(d: Path) -> Path:
    from build123d import Box, export_stl
    p = d / "box.stl"
    export_stl(Box(40, 20, 10), str(p))
    return p


@unittest.skipUnless(usdz.available(), "usd-core is not installed")
class USDZTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.d = Path(self.td.name)
        self.path = self.d / "box.usdz"
        self.path.write_bytes(usdz.usdz_bytes(_box_stl(self.d), "box 1"))

    def tearDown(self):
        self.td.cleanup()

    def test_zip_layout_uncompressed_and_aligned(self):
        data = self.path.read_bytes()
        with zipfile.ZipFile(self.path) as z:
            infos = z.infolist()
            self.assertTrue(infos[0].filename.endswith((".usdc", ".usda", ".usd")))
            for i in infos:
                self.assertEqual(i.compress_type, zipfile.ZIP_STORED)
                n, m = struct.unpack_from("<HH", data, i.header_offset + 26)
                self.assertEqual((i.header_offset + 30 + n + m) % 64, 0, i.filename)

    def test_reopens_with_units_up_axis_and_bbox_in_mm(self):
        from pxr import Usd, UsdGeom
        s = Usd.Stage.Open(str(self.path))
        self.assertEqual(UsdGeom.GetStageMetersPerUnit(s), 0.001)
        self.assertEqual(UsdGeom.GetStageUpAxis(s), UsdGeom.Tokens.y)
        self.assertTrue(s.GetDefaultPrim())
        r = UsdGeom.BBoxCache(0, ["default"]).ComputeWorldBound(s.GetPseudoRoot()).ComputeAlignedRange()
        size = [round(x, 4) for x in r.GetSize()]
        self.assertEqual(size, [40.0, 10.0, 20.0])          # X, Z-up height as Y, CAD Y as depth

    def test_usdchecker_arkit(self):
        res = usdz.check(self.path)
        if not res["ran"]:
            self.skipTest(res["why"])
        self.assertTrue(res["ok"], res["output"])


class USDZMissingTest(unittest.TestCase):
    def test_check_without_tool_says_not_validated(self):
        with mock.patch("shutil.which", return_value=None):
            self.assertFalse(usdz.check(Path("x.usdz"))["ran"])


class DWGTest(unittest.TestCase):
    def test_refuses_without_writer_and_offers_dxf(self):
        with mock.patch.dict(os.environ, {"FORM_DXF2DWG": ""}), mock.patch("shutil.which", return_value=None):
            r = dwg.convert("/nowhere/a.dxf")
        self.assertFalse(r["written"])
        self.assertIn("LibreDWG", r["install"])
        self.assertEqual(r["dxf"], str(Path("/nowhere/a.dxf")))        # the path as this system writes it

    def test_a_dxf_renamed_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            dxf = d / "a.dxf"
            dxf.write_text("0\nSECTION\n0\nEOF\n", encoding="utf-8")
            fake = d / "dxf2dwg"                            # a "writer" that only copies the DXF
            fake.write_text('#!/bin/sh\ncp "$4" "$3"\n', encoding="utf-8")
            fake.chmod(0o755)
            with mock.patch.dict(os.environ, {"FORM_DXF2DWG": str(fake)}):
                r = dwg.convert(dxf)
            self.assertFalse(r["written"])
            self.assertFalse((d / "a.dwg").exists())

    def test_version_tag(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.dwg"
            p.write_bytes(b"AC1018" + b"\0" * 20)
            self.assertEqual(dwg.dwg_version(p), "R2004")

    @unittest.skipUnless(dwg.writer(), "LibreDWG dxf2dwg is not installed")
    def test_real_writer(self):
        import ezdxf
        with tempfile.TemporaryDirectory() as td:
            dxf = Path(td) / "a.dxf"
            doc = ezdxf.new("R2000")
            doc.modelspace().add_line((0, 0), (40, 20))
            doc.saveas(dxf)
            r = dwg.convert(dxf)
            self.assertTrue(r["written"], r)


class ParasolidTest(unittest.TestCase):
    def test_x_t_and_x_b_are_refused_with_step_alternative(self):
        for ext in (".x_t", ".x_b"):
            self.assertIsNone(formats.kind_of("part" + ext))
            msg = formats.unsupported("part" + ext)
            self.assertIn("Parasolid", msg)
            self.assertIn("STEP", msg)

    def test_triage_says_cannot(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "part.x_t"
            p.write_text("**ABCDEFGHIJKLMNOPQRSTUVWXYZ\n", encoding="utf-8")
            r = triage.triage(str(p))
            self.assertIn("Parasolid", repr(r))


if __name__ == "__main__":
    unittest.main()
