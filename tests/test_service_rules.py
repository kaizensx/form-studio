"""The cut service's dated rule tables (form/sheet/services/sendcutsend.toml), the preflight rows they make
(form/sheet/preflight.py) and the opt-in fetch of the current published specs (form/sheet/specs.py).

Each row carries ✅ ❌ ❓ and the page and date it was read. Known flats give known rows: part size per material and
thickness, the bending chart's radius, minimum flange and bend length, the 5052 page's stricter hole and hole-to-edge
rules. A DXF is checked the same way. The fetch requests nothing without confirm; with confirm it reads the rows
again from the pages (here a stand-in opener, no network), says what changed and keeps them dated."""
import shutil
import atexit
import datetime as dt
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
TMP = tempfile.mkdtemp(prefix="form-svc-")
atexit.register(shutil.rmtree, TMP, True)

import ezdxf  # noqa: E402

from form.sheet import preflight, specs, tables  # noqa: E402

IN = 25.4
DAY = dt.date(2026, 11, 28)
SVC = tomllib.loads((ROOT / "form" / "sheet" / "services" / "sendcutsend.toml").read_text(encoding="utf-8"))


def rows(r):
    return {x["id"]: x for x in r["rows"]}


class FakeStudio:
    root = Path(TMP)


class Tables(unittest.TestCase):
    def test_every_row_names_a_dated_page(self):
        src = {s["id"]: s for s in SVC["source"]}
        for kind in ("cut_size", "bend"):
            self.assertTrue(SVC[kind], kind)
            for r in SVC[kind]:
                self.assertIn(r["source"], src, r)
                self.assertEqual(src[r["source"]]["read"], "2026-11-28")
                self.assertIn(r["material"], {m["id"] for m in SVC["material"]})
        # the rows the charts give for 3.175 mm (0.125 in) 5052, copied from the pages
        b = next(r for r in SVC["bend"] if r["material"] == "al_5052_h32" and r["t_in"] == 0.125)
        self.assertEqual((b["radius_in"], b["min_flange_flat_in"], b["min_flange_formed_in"], b["max_bend_length_in"], b["k"]),
                         (0.125, 0.368, 0.476, 96.0, 0.44))
        cs = next(r for r in SVC["cut_size"] if r["material"] == "al_5052_h32" and r["t_in"] == 0.125)
        self.assertEqual((cs["max_instant_in"], cs["max_custom_in"], cs["min_in"]), ([68, 44], [119, 59], [0.25, 0.375]))
        self.assertFalse(next(r for r in SVC["bend"] if r["material"] == "steel_mild" and r["t_in"] == 0.5)["bendable"])


class Rows(unittest.TestCase):
    def test_a_good_bent_part(self):
        flat = {"t": 3.175, "bends": [{"angle": 90, "r": 3.175, "length": 80}], "size_mm": [100, 200], "holes": [4.0],
                "flanges": [{"value": 20.0, "bend": 0, "what": "after"}], "hole_edge": [8.0]}
        r = preflight.preflight(flat, "sendcutsend", "5052", today=DAY)
        x = rows(r)
        self.assertEqual(r["verdict"], "pass", [v for v in r["rows"] if v["status"] not in ("pass", "info")])
        for k in ("svc.radius", "svc.min_flange", "svc.bend_length", "svc.bend_chart_size", "svc.hole_material", "svc.hole_edge"):
            self.assertEqual((x[k]["status"], x[k]["mark"]), ("pass", "✅"), k)
            self.assertIn("read 2026-11-28", x[k]["source"], k)
        self.assertAlmostEqual(x["svc.min_flange"]["limit"], 0.368 * IN, places=3)
        self.assertEqual(x["svc.k_factor"]["value"], 0.44)
        self.assertNotIn("svc.bend_flat_size", x)                   # the chart's own row replaces the generic one
        self.assertFalse(r["sent"] or r["ordered"])

    def test_known_failures(self):
        flat = {"t": 3.175, "bends": [{"angle": 90, "r": 1.0, "length": 2500}], "size_mm": [100, 200], "holes": [1.0],
                "flanges": [{"value": 5.0, "bend": 0, "what": "after"}], "hole_edge": [3.0]}
        x = rows(preflight.preflight(flat, "sendcutsend", "al_5052_h32", today=DAY))
        self.assertEqual(x["svc.radius"]["status"], "warn")          # the service bends at 3.175 mm, not 1 mm
        self.assertEqual((x["svc.min_flange"]["status"], x["svc.min_flange"]["mark"]), ("fail", "❌"))
        self.assertEqual(x["svc.bend_length"]["status"], "fail")      # 2500 mm > 96 in
        self.assertEqual(x["svc.hole_material"]["status"], "fail")    # 1.0 < 0.5 t
        self.assertEqual(x["svc.hole_edge"]["status"], "fail")        # 3 < 2 t
        between = rows(preflight.preflight({**flat, "holes": [2.0]}, "sendcutsend", "al_5052_h32", today=DAY))
        self.assertEqual((between["svc.hole_material"]["status"], between["svc.hole_material"]["mark"]), ("warn", "❓"))
        self.assertIn("disagree", between["svc.hole_material"]["note"])

    def test_unbendable_thickness_and_cut_sizes(self):
        flat = {"t": 12.7, "bends": [{"angle": 90, "r": 12, "length": 50}], "size_mm": [100, 200], "holes": []}
        x = rows(preflight.preflight(flat, "sendcutsend", "steel_mild", today=DAY))
        self.assertEqual(x["svc.bend_chart"]["status"], "fail")
        flat = {"t": 1.5, "bends": [], "size_mm": [1500, 1200]}
        x = rows(preflight.preflight(flat, "sendcutsend", "steel_mild", today=DAY))
        self.assertEqual(x["svc.cut_size"]["status"], "warn")         # over 68 × 44 in instant, within 119 × 59 custom
        self.assertIn("by hand", x["svc.cut_size"]["note"])
        x = rows(preflight.preflight({**flat, "size_mm": [3100, 100]}, "sendcutsend", "steel_mild", today=DAY))
        self.assertEqual(x["svc.cut_size"]["status"], "fail")
        x = rows(preflight.preflight({**flat, "size_mm": [3, 3]}, "sendcutsend", "steel_mild", today=DAY))
        self.assertEqual(x["svc.cut_size"]["status"], "fail")          # under 0.25 × 0.375 in
        x = rows(preflight.preflight({**flat, "size_mm": [300, 200]}, "sendcutsend", "steel_mild", today=DAY))
        self.assertEqual(x["svc.cut_size"]["mark"], "✅")
        self.assertNotIn("svc.flat_size", x)

    def test_a_dxf(self):
        from form import sheet
        doc = ezdxf.new("R2010")
        doc.header["$INSUNITS"] = 4
        m = doc.modelspace()
        p = [(0, 0), (120, 0), (120, 80), (0, 80)]
        for i in range(4):
            m.add_line(p[i], p[(i + 1) % 4], dxfattribs={"layer": "CUT"})
        m.add_circle((20, 20), 1.0, dxfattribs={"layer": "CUT"})    # Ø2 hole, 19 mm from the edge
        f = Path(TMP) / "plate.dxf"
        doc.saveas(str(f))
        r = sheet.service_preflight(None, None, "sendcutsend", "al_5052_h32", 3.175, path=str(f))
        x = rows(r)
        self.assertEqual(x["svc.cut_size"]["status"], "pass")
        self.assertAlmostEqual(x["svc.hole_material"]["value"], 2.0, places=3)
        self.assertEqual(x["svc.hole_material"]["status"], "warn")    # between 0.5 t and 1 t
        self.assertAlmostEqual(x["svc.hole_edge"]["value"], 19.0, places=3)
        self.assertTrue(all("mark" in v for v in r["rows"]))


PAGE_CUT = ("<html><body><h2>Metals</h2><table><tr><td>5052 Aluminum</td><td>.125″ —- 3.18mm</td><td>60″ x 40″ —— 1524 x 1016mm"
            "</td><td>119″ x 59″ —— 3022.6 x 1498.6mm</td><td>0.25″ x 0.375″ —- 6.35 x 9.5mm</td><td>Fiber Laser</td></tr>"
            "</table></body></html>")
PAGE_BEND = ("<p>Material Thickness Min Flat Part Size Max Flat Part Size Effective Bend Radius @ 90° Max Bend Length Min "
             "Flange Length (Before Bend/Flat Pattern) Min Flange Length (After Bend) 90° or less (obtuse)</p>"
             "<p>5052 Aluminum .125″ .375″ x 1.5″ 30″ x 44″ .125″ 96″ .368″ .476″</p>")
PAGE_CALC = ("<p>Material Thickness K Factor Bend Deduction @ 90° Effective Bend Radius @ 90° Die Width Min Formed Flange Length "
             "@ 90° Min Corner Relief Distance from Bend Line Bend Relief Depth 5052 Aluminum .125″ .44 .216″ .125″ .630″ .476″ "
             ".032″ .270″</p>")


class Fetch(unittest.TestCase):
    def test_nothing_is_requested_without_confirm(self):
        calls = []
        r = specs.fetch(FakeStudio(), "sendcutsend", confirm=False, opener=lambda u: calls.append(u) or "")
        self.assertEqual(calls, [])
        self.assertFalse(r["fetched"])
        self.assertEqual(len(r["urls"]), 3)
        self.assertTrue(all(u.startswith("https://sendcutsend.com/") for u in r["urls"]))
        self.assertIn("Nothing is uploaded", r["sends"])

    def test_fetch_reads_the_rows_again_and_says_what_changed(self):
        pages = dict(zip(specs.plan()["urls"], (PAGE_CUT, PAGE_BEND, PAGE_CALC)))
        r = specs.fetch(FakeStudio(), "sendcutsend", confirm=True, opener=pages.__getitem__, today=dt.date(2027, 1, 5))
        self.assertTrue(r["kept"])
        self.assertEqual(r["rows"], {"cut_size": 1, "bend": 1})
        changed = [c for c in r["changes"] if c["change"] == "changed"]
        self.assertEqual(len(changed), 1)                           # the page's 60 × 40 instant size
        self.assertEqual(changed[0]["fields"]["max_instant_in"], [[68, 44], [60.0, 40.0]])
        self.assertFalse(r["sent"] or r["ordered"])
        t = specs.table(FakeStudio(), "sendcutsend")
        self.assertEqual(t["table_kind"], "fetched 2027-01-05")
        x = rows(preflight.preflight({"t": 3.175, "bends": [], "size_mm": [1100, 1200]}, "sendcutsend", "al_5052_h32",
                                     today=dt.date(2027, 1, 5), table=t))
        self.assertEqual(x["svc.cut_size"]["status"], "warn")      # over the fetched 60 × 40 instant size
        self.assertIn("read 2027-01-05", x["svc.cut_size"]["source"])

    def test_a_changed_layout_keeps_nothing(self):
        r = specs.fetch(FakeStudio(), "sendcutsend", confirm=True, opener=lambda u: "<p>new layout</p>")
        self.assertFalse(r["kept"])

    def test_the_shipped_table_still_loads(self):
        self.assertIn("sendcutsend", tables.services())


if __name__ == "__main__":
    unittest.main()
