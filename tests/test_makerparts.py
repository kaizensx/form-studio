"""Maker hardware in the catalogue (form/makerparts.py, data in form/parts_data/maker.toml), the catalogue sheet's
backend (form/catalogue.py) and vendor STEP parts (form/vendorparts.py).

Every maker part builds as one valid solid; every dimension it reports is the number in its table, with the document,
where on it and the date it was read (specified) or the reason it is assumed; the solid's size and the mating cut's
holes are measured on the B-rep against those numbers; placing a part on a design cuts its holes as one action, its fit
is checked and the parts list carries its designation and its document. A vendor STEP keeps its link and date and is
never given a part number or a price the person did not give."""
import shutil
import atexit
import math
import os
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TMP = tempfile.mkdtemp(prefix="form-maker-")
atexit.register(shutil.rmtree, TMP, True)

from form import bom, catalog as c, catalogue, config, makerparts as mp, placement as pl, vendorparts as vp  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402

PLATE = '''
"""A plate."""
from build123d import Align, Box
from form.recipes.base import Feature, Param, Recipe, Stage


class Plate(Recipe):
    title, summary = "Plate", "A plain plate."
    params = [Param("w", "Width", 140, 40, 300, 1, "mm", "form", "body")]
    features = [Feature("body", "Body", "structure")]

    def build(self, v):
        return [Stage("body", Box(v["w"], 100, 10, align=(Align.CENTER, Align.CENTER, Align.MIN)))]
'''

RAW = tomllib.loads((ROOT / "form" / "parts_data" / "maker.toml").read_text(encoding="utf-8"))


def maker_specs():
    for f in c.FAMILIES.values():
        if isinstance(f, mp.Maker) or f.id == "nema":
            for s in f.sizes():
                yield f, c.resolve({"family": f.id, "size": s})


def size(shape):
    bb = shape.bounding_box()
    return bb.max.X - bb.min.X, bb.max.Y - bb.min.Y, bb.max.Z - bb.min.Z


class Tables(unittest.TestCase):
    def test_every_part_names_a_dated_document(self):
        ids = {s["id"] for s in RAW["source"]}
        for s in RAW["source"]:
            self.assertTrue(s["url"].startswith("https://"), s["id"])
            self.assertEqual(s["read"], "2026-11-28", s["id"])
        for p in RAW["part"]:
            self.assertIn(p["source"], ids, p)
            for k, d in p.get("d", {}).items():
                self.assertIn("v", d, (p["size"], k))
                self.assertTrue(("at" in d) != ("assumed" in d), (p["size"], k))   # a place on the page, or why not

    def test_dimensions_are_the_table_values_with_their_evidence(self):
        n = 0
        for f, it in maker_specs():
            e = f.entry(it) if isinstance(f, mp.Maker) else mp.table()["parts"]["nema"].get(it["size"])
            dims = c.dims(it)
            for k, d in dims.items():
                self.assertIn(d["provenance"], ("specified", "computed", "assumed"), (f.id, k))
                self.assertTrue(d["source"], (f.id, k))
            if not e:
                continue
            for k, raw in e.get("d", {}).items():
                if k not in dims:
                    continue
                n += 1
                self.assertEqual(dims[k]["value"], float(raw["v"]), (f.id, it["size"], k))
                if "assumed" in raw:
                    self.assertEqual(dims[k]["provenance"], "assumed", (f.id, k))
                else:
                    self.assertEqual(dims[k]["provenance"], "specified", (f.id, k))
                    self.assertIn("read 2026-11-28", dims[k]["source"])
                    self.assertIn(raw["at"], dims[k]["source"])
        self.assertGreater(n, 250)

    def test_coverage(self):
        have = {(f.id, s) for f in c.FAMILIES.values() for s in f.sizes()}
        for want in [("nema", "8"), ("nema", "11"), ("nema", "14"), ("nema", "17"), ("nema", "23"),
                     ("extrusion", "2020"), ("extrusion", "2040"), ("tslot_profile", "3030"), ("tslot_profile", "4040"),
                     ("tslot_nut", "HNTT6-M5"), ("tslot_nut", "HNTT8-M8"), ("tnut", "M5"),
                     ("corner_bracket", "HBLFSN6"), ("corner_bracket", "HBLFSN8"),
                     ("mgn_rail", "MGN7"), ("mgn_rail", "MGN9"), ("mgn_rail", "MGN12"), ("mgn_rail", "MGN15"),
                     ("mgn_block", "MGN12H"), ("mgn_block", "MGN15C"), ("lm_uu", "LM8UU"), ("lm_uu", "LM10UU"),
                     ("linear_rod", "8"), ("gt2_pulley", "20"), ("gt2_idler", "20T-5"), ("gt2_idler", "smooth-5"),
                     ("bearing", "608"), ("bearing", "625"), ("bearing68", "688"), ("heat_insert", "M3"),
                     ("board", "rpi4"), ("board", "rpi5"), ("board", "rpizero2w"), ("board", "uno"), ("board", "nano"),
                     ("board", "esp32-devkitc"), ("board", "pico"), ("board", "usbc-4090"), ("servo", "SG90"),
                     ("servo", "MG996R"), ("fan", "5015"), ("fan", "4010"), ("micro_switch", "SS-5"),
                     ("micro_switch", "D2F"), ("tact_switch", "B3F-1000"), ("tact_switch", "B3F-4000"),
                     ("barrel_jack", "PJ-002A"), ("barrel_jack", "PJ-011B")]:
            self.assertIn(want, have)

    def test_nothing_invents_a_part_number_or_a_price(self):
        for f, it in maker_specs():
            row = catalogue.item(it)["bom_row"]
            self.assertIsNone(row["price"])
            self.assertIsNone(row["supplier_part_number"])
        text = (ROOT / "form" / "parts_data" / "maker.toml").read_text(encoding="utf-8").lower()
        for w in ("price", "$", "usd", "eur "):
            self.assertNotIn(w, text.replace("no prices: none were read", ""))

    def test_search_finds_the_part(self):
        top = lambda q: catalogue.search(q)[0]["spec"]                 # noqa: E731
        self.assertEqual((top("raspberry pi 5")["family"], top("raspberry pi 5")["size"]), ("board", "rpi5"))
        self.assertEqual(top("mgn12h")["size"], "MGN12H")
        self.assertEqual(top("nema 14")["size"], "14")
        self.assertEqual(top("688")["family"], "bearing68")
        self.assertEqual(top("hntt8 m8")["size"], "HNTT8-M8")
        self.assertEqual(top("esp32")["size"], "esp32-devkitc")
        self.assertEqual(top("usb-c breakout")["size"], "usbc-4090")
        self.assertTrue(all(r["category"] == "electronics" for r in catalogue.search("", "electronics")))
        self.assertEqual(c.search("nema 17")[0]["spec"]["size"], "17")      # the old search is unchanged

    def test_nema_14_asks_for_what_was_not_read(self):
        it = c.resolve({"family": "nema", "size": "14"})
        self.assertIn("hole_spacing_missing", c.dims(it))
        with self.assertRaises(StudioError):
            c.mating(it, 5)
        it = c.resolve({"family": "nema", "size": "14", "hole_spacing": 26})
        self.assertEqual(c.dims(it)["hole_spacing"]["provenance"], "assumed")
        self.assertIsNotNone(c.mating(it, 5))
        # 17 and 23 are built as before
        self.assertEqual(c.designation({"family": "nema", "size": "17"}),
                         "Stepper motor NEMA 17 (42 mm frame), body 40 mm")


class RealCAD(unittest.TestCase):
    def test_every_maker_part_builds(self):
        n = 0
        for f, it in maker_specs():
            with self.subTest(part=(f.id, it["size"])):
                p = c.build(it)
                self.assertTrue(p.shape.is_valid)
                self.assertGreater(p.shape.volume, 1.0)
                n += 1
        self.assertGreaterEqual(n, 55)

    def test_outlines_match_their_tables(self):
        x, y, z = size(c.build({"family": "nema", "size": "8"}).shape)
        self.assertAlmostEqual(x, 20, delta=0.01)
        self.assertAlmostEqual(z, 40 + 1.5 + 24, delta=0.01)           # body + pilot + shaft (Nanotec ST2018)
        x, y, z = size(c.build({"family": "mgn_block", "size": "MGN12H"}).shape)
        self.assertAlmostEqual(x, 45.4, delta=0.01)
        self.assertAlmostEqual(y, 27, delta=0.01)
        self.assertAlmostEqual(z, 13 - 3, delta=0.01)                  # H − H1
        x, y, z = size(c.build({"family": "mgn_rail", "size": "MGN12", "length": 200}).shape)
        self.assertAlmostEqual((x, y, z), (200, 12, 8), delta=0.01)
        x, y, z = size(c.build({"family": "board", "size": "rpi4"}).shape)
        self.assertAlmostEqual((x, y), (85, 56), delta=0.01)
        self.assertAlmostEqual(z, 16, delta=0.01)
        x, y, z = size(c.build({"family": "servo", "size": "SG90"}).shape)
        self.assertAlmostEqual((x, y), (32.2, 11.8), delta=0.01)
        x, y, z = size(c.build({"family": "fan", "size": "4010"}).shape)
        self.assertAlmostEqual((x, y, z), (40, 40, 10), delta=0.01)
        x, y, z = size(c.build({"family": "bearing68", "size": "688"}).shape)
        self.assertAlmostEqual((x, z), (16, 5), delta=0.01)
        x, y, z = size(c.build({"family": "bearing68", "size": "688", "seal": "open"}).shape)
        self.assertAlmostEqual(z, 4, delta=0.01)
        x, y, z = size(c.build({"family": "tslot_profile", "size": "3030", "length": 100}).shape)
        self.assertAlmostEqual((x, y, z), (30, 30, 100), delta=0.01)

    def holes(self, shape):
        """Centres and diameters of the vertical cylinders of a cut (its faces), rounded."""
        from build123d import GeomType
        out = set()
        for fc in shape.faces():
            if fc.geom_type == GeomType.CYLINDER:
                cyl = fc.wrapped
                from OCP.BRepAdaptor import BRepAdaptor_Surface
                s = BRepAdaptor_Surface(cyl).Cylinder()
                a, p = s.Axis().Direction(), s.Location()
                if abs(abs(a.Z()) - 1) < 1e-6:
                    out.add((round(p.X(), 3), round(p.Y(), 3), round(2 * s.Radius(), 3)))
        return out

    def test_mating_cuts_are_at_the_drawings_holes(self):
        cut = c.mating({"family": "board", "size": "rpi4", "mount": "clearance"}, 6).shape
        got = self.holes(cut)
        # 3.5 and 61.5 from the left edge of 85 (the pattern is not centred), 3.5 and 52.5 of 56; ISO 273 M2.5
        want = {(x, y, 2.9) for x in (-39.0, 19.0) for y in (-24.5, 24.5)}
        self.assertEqual(got, want)
        cut = c.mating({"family": "mgn_block", "size": "MGN12H"}, 6).shape
        self.assertEqual(self.holes(cut), {(x, y, 3.4) for x in (-10.0, 10.0) for y in (-10.0, 10.0)})   # C 20 × B 20
        cut = c.mating({"family": "fan", "size": "4010"}, 4).shape
        self.assertTrue({(x, y, 4.5) for x in (-16.0, 16.0) for y in (-16.0, 16.0)} <= self.holes(cut))
        cut = c.mating({"family": "micro_switch", "size": "SS-5"}, 3).shape
        hs = sorted(self.holes(cut))
        self.assertEqual(len(hs), 2)
        self.assertAlmostEqual(hs[1][0] - hs[0][0], 9.5, places=3)
        self.assertEqual(hs[0][2], 2.4)                                   # Omron's panel hole
        cut = c.mating({"family": "nema", "size": "11"}, 5).shape
        hs = self.holes(cut)
        self.assertIn((0.0, 0.0, 22.2), hs)                               # pilot Ø22 + 0.2
        self.assertTrue({(x, y, 2.9) for x in (-11.5, 11.5) for y in (-11.5, 11.5)} <= hs)   # 23 square, M2.5
        cut = c.mating({"family": "barrel_jack", "size": "PJ-011B"}, 3).shape
        bb = cut.bounding_box()
        self.assertAlmostEqual(bb.max.X - bb.min.X, 11.6 + 0.4, delta=0.01)   # the double-D across its flats
        self.assertAlmostEqual(bb.max.Y - bb.min.Y, 13 + 0.4, delta=0.01)

    def test_preview_op_draws_part_and_cut(self):
        vd = catalogue.op_catalogue_preview({"family": "board", "size": "pico"})
        self.assertTrue(vd["cut"])
        self.assertEqual([m["feature"] for m in vd["mesh"]], ["host", "part"])


class OnADesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = TMP
        cls.st = Studio(config.load())
        cls.pid = cls.st.create_design("Plate", PLATE)["id"]

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_1_board_is_placed_with_its_holes_cut_and_fits(self):
        st = self.st
        p = st.load(self.pid)
        from form import massprops
        v0 = massprops.geometry(st, p)["parts"][0]["volume_mm3"]
        r = pl.place(st, p, {"family": "board", "size": "rpi4", "mount": "clearance"}, (0, 0, 10), expect_head=p["head"])
        self.assertEqual(r["designation"], "Raspberry Pi 4 Model B (board)")
        self.assertEqual(r["fit"]["rows"][0]["status"], "PASS")
        p = st.load(self.pid)
        removed = v0 - massprops.geometry(st, p)["parts"][0]["volume_mm3"]
        self.assertAlmostEqual(removed, 4 * math.pi * (2.9 / 2) ** 2 * 10, delta=0.05)   # four ISO 273 M2.5 holes
        hole = pl.snap(st, p, (-39 + 1.45, 24.5, 5))
        self.assertEqual(hole["kind"], "hole")
        self.assertAlmostEqual(hole["hole_d"], 2.9, places=3)

    def test_2_motor_and_rail_and_parts_list(self):
        st = self.st
        p = st.load(self.pid)
        r = pl.place(st, p, {"family": "nema", "size": "11"}, (45, 25, 10), expect_head=p["head"])
        self.assertEqual(r["fit"]["rows"][0]["status"], "PASS")
        p = st.load(self.pid)
        r = pl.place(st, p, {"family": "mgn_rail", "size": "MGN9", "length": 100}, (0, -40, 10), expect_head=p["head"])
        self.assertEqual(r["fit"]["rows"][0]["status"], "PASS")
        p = st.load(self.pid)
        b = bom.build(st, p, made=False)
        by = {g["designation"]: g for g in b["purchased"]}
        rail = by["HIWIN MGN9R linear rail × 100 mm (standard size MGN9)"]
        self.assertEqual(rail["unit"]["evidence"], "specified")             # HIWIN's kg/m × length
        self.assertAlmostEqual(rail["unit"]["grams"], 38.0, delta=0.01)
        self.assertIn("HIWIN", rail["source_table"])
        self.assertIn("read 2026-11-28", rail["source_table"])
        motor = next(g for d, g in by.items() if d.startswith("Stepper motor NEMA 11"))
        self.assertIn("Nanotec", motor["source_table"])
        self.assertIn("ST2818L1404-A", bom.csv_text(b))

    def test_3_bench_rows(self):
        from form import studies
        st = self.st
        p = st.load(self.pid)
        e = {x["id"]: x for x in studies.listing(st, p)["entries"]}
        self.assertEqual((e["parts.catalogue"]["label"], e["parts.catalogue"]["chapter"]), ("Catalogue parts", "design"))
        self.assertEqual(e["parts.catalogue"]["state"], "current")
        self.assertIn("placed on this design", e["parts.catalogue"]["headline"])
        self.assertEqual((e["make.service_preflight"]["label"], e["make.service_preflight"]["chapter"]),
                         ("Service preflight", "make"))

    def test_4_vendor_step_keeps_its_link_and_date(self):
        from build123d import Box, export_step
        st = self.st
        f = Path(TMP) / "91290A115.step"
        export_step(Box(10, 6, 4), str(f))
        with self.assertRaises(StudioError):
            vp.attach(st, str(Path(TMP) / "missing.step"), "x")
        rec = vp.attach(st, str(f), "Spacer block", "mcmaster", "https://www.mcmaster.com/91290A115/", "91290A115")
        self.assertEqual(rec["vendor"], "McMaster-Carr")
        self.assertIsNone(rec["price"])
        it = c.resolve(rec["spec"])
        self.assertEqual(c.designation(it), "Spacer block (McMaster-Carr 91290A115)")
        x, y, z = size(c.build(it).shape)
        self.assertAlmostEqual((x, y, z), (10, 6, 4), delta=0.01)
        bare = vp.attach(st, str(f), "Spacer block", "MISUMI")
        self.assertEqual(c.designation(c.resolve(bare["spec"])), "Spacer block (MISUMI STEP)")   # no number made up
        p = st.load(self.pid)
        r = pl.place(st, p, rec["spec"], (-50, 30, 10), expect_head=p["head"])
        self.assertEqual(r["fit"]["rows"][0]["status"], "PASS")
        b = bom.build(st, st.load(self.pid), made=False)
        g = next(x for x in b["purchased"] if x["family"] == "vendor_step")
        self.assertIn("https://www.mcmaster.com/91290A115/", g["source_table"])
        self.assertIn(rec["attached"], g["source_table"])
        names = [r["designation"] for r in catalogue.search("spacer", st=st)]
        self.assertIn("Spacer block (McMaster-Carr 91290A115)", names)


if __name__ == "__main__":
    unittest.main()
