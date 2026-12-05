"""Cost per process (form/costing): every model against a hand calculation, the crossover math, overrides, and the
rule that nothing is labelled sourced without a source.

* **Models by hand**: FDM, SLA, SLS, MJF, LPBF, CNC, injection moulding (BDK ch. 8, including the book's own worked
  numbers: fill 1.09 s, resetting 12.0 s, mould base ≈ 9,500 USD, the 8,500 kN machine), sheet metal and purchased
  parts, each line recomputed here from the published rates.
* **Crossovers**: (ΔF / ΔV) for two processes, none when one is cheaper at every quantity, and the lower envelope.
* **Overrides**: a shop's rate is "specified" and replaces the published one; a rate for one call wins over the
  shop; clearing an override brings the published rate back; currencies convert with the ECB rate or the shop's
  own, and without a stated rate the line is not counted. form/cost.py's print prices keep the shops.
* **Sources**: every sourced rate names a source with a URL, a read date and a quote; a table that does not is
  refused; money is never assumed; a money rate nobody published has no value.
* **A project**: compare() on a real design, cost() and objective() for optimise, the MCP tools and the CLI.
"""
import shutil
import atexit
import asyncio
import copy
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-costing-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import config, costing  # noqa: E402
from form.costing import models, rates  # noqa: E402
from form.costing.models import drv  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402

LAB = 40.3                      # Eurostat, euro area industry, 2025
USD = 1.0957                    # ECB, 27 Nov 2026: USD per EUR
SHOP = 80.0                     # QuoteBuddy 2026: a 3-axis mill, fully burdened, €80/h (range €70 to €100)
SHOP_US = 87.0                  # the same guide in US dollars ($75 to $110)
AL = 11.28                      # AMCO, a whole 6082-T651 plate: 1,303.84 EUR / 115.588 kg


def amounts(res: dict) -> dict:
    return {ln["item"]: ln["amount"] for ln in res["lines"]}


def R(**kw):
    return rates.Rates(None, **kw)


class Models(unittest.TestCase):
    """Each model's lines, recomputed by hand from the published table."""

    def test_fdm(self):
        d = {"grams": drv("grams", 50, "g", "simulated"), "hours": drv("hours", 2.5, "h", "simulated"),
             "volume_mm3": drv("v", 40000, "mm³", "computed"), "material_key": "PLA"}
        a = amounts(models.fdm(d, R()))
        self.assertAlmostEqual(a["Filament (PLA)"], 50 / 1000 * 23.17, 6)
        self.assertAlmostEqual(a["Printer time (write-off)"], 2.5 * 1349 / 5000, 6)
        self.assertAlmostEqual(a["Electricity"], 90 / 1000 * 2.5 * 0.18, 6)
        self.assertAlmostEqual(a["Labour per part (supports, check)"], 5 / 60 * LAB, 6)    # the overhang not measured
        self.assertAlmostEqual(a["Build job setup"], 10 / 60 * LAB, 6)
        # measured: taking it off and checking it, and removing supports by the overhang they hold up (h2h b10: an
        # assumed 5 minutes was 92 % of a small block's print cost)
        ov = {**d, "supports": True, "overhang_mm2": drv("overhang_mm2", 250, "mm²", "computed (tessellation)")}
        a = amounts(models.fdm(ov, R()))
        self.assertAlmostEqual(a["Labour per part (supports under the overhang, check)"], (1.5 + 2.5 * 0.2) / 60 * LAB, 6)
        a = amounts(models.fdm({**d, "supports": False}, R()))
        self.assertAlmostEqual(a["Labour per part (no supports: take off, check)"], 1.5 / 60 * LAB, 6)

    def test_fdm_other_filament_needs_a_price(self):
        d = {"grams": drv("grams", 50, "g", "simulated"), "hours": drv("hours", 2.5, "h", "simulated"),
             "volume_mm3": drv("v", 40000, "mm³", "computed"), "material_key": "PETG-CF"}
        res = models.fdm(d, R())
        ln = next(x for x in res["lines"] if x["item"] == "Filament (PETG-CF)")
        self.assertIsNone(ln["amount"])
        self.assertIn("fdm.material.PETG-CF", ln["needs"])
        self.assertIn("PETG", ln["needs"])                       # it lists the materials that do have a price
        self.assertIn("Filament (PETG-CF)", models.totals(res, [1])["not_counted"])

    def test_every_common_material_has_its_own_price(self):
        """A PETG price was put in the PLA slot because the table had no PETG (head-to-head b10): each common material
        of each process has its own sourced rate, and the line names the material it priced."""
        T = rates.table()["rates_by_id"]
        want = {"fdm.material.": ("PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PA-CF", "PC"),
                "cnc.stock.": ("AL-6061", "AL-7075", "STEEL", "STAINLESS", "BRASS", "POM"),
                "im.resin.": ("ABS", "PP", "PC", "POM", "PA6", "HDPE", "PS")}
        for pre, keys in want.items():
            for k in keys:
                r_ = T[pre + k]
                self.assertIsNotNone(r_.get("value"), pre + k)
                self.assertTrue(r_.get("source") and r_.get("quote") and r_.get("applies"), pre + k)
        self.assertIsNone(T["cnc.stock.PEEK"].get("value"))      # no page could be read: a price nobody published is none
        for key, price in (("PETG", 23.17), ("TPU", 51.56), ("PC", 30.4333)):
            d = {"grams": drv("grams", 100, "g", "simulated"), "hours": drv("hours", 1, "h", "simulated"),
                 "volume_mm3": drv("v", 1, "mm³", "computed"), "material_key": key}
            res = models.fdm(d, R())
            self.assertAlmostEqual(amounts(res)[f"Filament ({key})"], 0.1 * price, 6)
            self.assertEqual(res["material"], key)
        d = {"stock_mm3": drv("s", 100000, "mm³", "computed"), "density_g_cm3": drv("rho", 7.93, "g/cm³", "specified"),
             "material_key": "STAINLESS", "cycle_s": drv("c", 60, "s", "simulated"), "setups": drv("n", 1, "", "computed")}
        self.assertAlmostEqual(amounts(models.cnc(d, R()))["Stock (STAINLESS)"], 100 * 7.93 / 1000 * 21.017 / USD, 6)

    def test_a_price_override_is_kept_under_its_own_material(self):
        """An override for another material than the one costed changes nothing, and the result says so."""
        r_ = R(overrides={"fdm.material.PETG": 40})
        d = {"grams": drv("grams", 100, "g", "simulated"), "hours": drv("hours", 1, "h", "simulated"),
             "volume_mm3": drv("v", 1, "mm³", "computed"), "material_key": "PLA"}
        res = models.fdm(d, r_)
        self.assertAlmostEqual(amounts(res)["Filament (PLA)"], 0.1 * 23.17, 6)
        notes = costing._unread(r_)
        self.assertTrue(notes and "fdm.material.PETG" in notes[0] and '"material": "PETG"' in notes[0])
        res = models.fdm({**d, "material_key": "PETG"}, R(overrides={"fdm.material.PETG": 40}))
        ln = next(x for x in res["lines"] if x["item"] == "Filament (PETG)")
        self.assertAlmostEqual(ln["amount"], 4.0, 6)
        self.assertEqual(ln["evidence"], ["simulated", "specified"])

    def test_sla_converts_dollars_with_the_ecb_rate(self):
        res = models.sla({"volume_mm3": drv("v", 30000, "mm³", "computed")}, R())
        a = amounts(res)
        self.assertAlmostEqual(a["Resin"], 30 / 1000 * 1.15 * 79 / USD, 6)
        self.assertAlmostEqual(a["Printer time (write-off)"], 30 / 20 * (2625 / USD) / 5000, 6)
        resin = next(x for x in res["lines"] if x["item"] == "Resin")
        conv = next(i for i in resin["inputs"] if i["id"] == "sla.resin_per_l")
        self.assertEqual(conv["currency_original"], "USD")
        self.assertEqual(conv["converted"]["evidence"], "sourced")

    def test_sls_and_mjf(self):
        d = {"volume_mm3": drv("v", 20000, "mm³", "computed"), "density_g_cm3": drv("rho", 1.0, "g/cm³", "assumed")}
        a = amounts(models.sls(d, R()))
        self.assertAlmostEqual(a["Powder"], 20 * 1.0 / 1000 * 1.5 * 99 / USD, 6)
        self.assertAlmostEqual(a["Printer time (write-off)"], 20 / 25 * (24649 / USD) / 10000, 6)
        res = models.mjf(d, R())
        a = amounts(res)
        self.assertAlmostEqual(a["Powder"], 20 / 1000 * 1.3 * 63.96 / USD, 6)
        self.assertIsNone(a["Machine time"])                       # no published MJF machine rate: not counted
        self.assertEqual(models.totals(res, [1])["not_counted"], ["Machine time"])

    def test_lpbf(self):
        d = {"volume_mm3": drv("v", 12600, "mm³", "computed"), "density_g_cm3": drv("rho", 8.0, "g/cm³", "specified")}
        a = amounts(models.lpbf(d, R()))
        self.assertAlmostEqual(a["Powder"], 12.6 * 8.0 / 1000 * 1.2 * 13.56, 6)
        self.assertAlmostEqual(a["Machine time"], 12.6 / 6.3 * 25.04, 6)          # 2 h at the M290's rate
        self.assertAlmostEqual(a["Labour per part (plate, supports, handling)"], 0.5 * LAB, 6)

    def test_cnc(self):
        # h2h b10: aluminium at 33.53 EUR/kg (one small cut piece, retail) and a mill at 8.28 EUR/h (the machine
        # alone) were offsetting errors. The stock is a whole plate's price per kg and the time a job shop's fully
        # burdened rate (machine, operator, tooling, floor, overhead), with the published range around each
        d = {"stock_mm3": drv("s", 100000, "mm³", "computed"), "density_g_cm3": drv("rho", 2.7, "g/cm³", "specified"),
             "material_key": "AL-6061", "cycle_s": drv("c", 1800, "s", "simulated"), "setups": drv("n", 2, "", "computed"),
             "tool_loads": drv("t", 5, "", "computed")}
        res = models.cnc(d, R())
        a = amounts(res)
        self.assertAlmostEqual(a["Stock (AL-6061)"], 100 * 2.7 / 1000 * AL, 6)
        self.assertAlmostEqual(a["Machining"], 0.5 * SHOP, 6)
        self.assertNotIn("Tool wear", a)                                  # in the fully burdened rate already
        self.assertAlmostEqual(a["Setups"], (2 * 20 + 5 * 5) / 60 * SHOP, 6)    # each setup set, each new tool loaded
        self.assertAlmostEqual(a["Programming (once)"], LAB, 6)           # at a desk: the labour rate
        self.assertAlmostEqual(a["Loading per setup"], 2 * 1 / 60 * SHOP, 6)    # each part, each setup
        stock = next(i for ln in res["lines"] for i in ln["inputs"] if i.get("id") == "cnc.stock.AL-6061")
        self.assertEqual(stock["evidence"], "sourced")
        self.assertIn("whole", stock["basis"])
        self.assertLess(stock["range"]["low"]["value"], AL)
        self.assertGreater(stock["range"]["high"]["value"], 30)             # the small cut piece is the ceiling, not the price
        rate = next(i for ln in res["lines"] for i in ln["inputs"] if i.get("id") == "cnc.shop_rate_per_h")
        self.assertEqual((rate["range"]["low"]["value"], rate["range"]["high"]["value"]), (70.0, 100.0))
        us = amounts(models.cnc(d, R(currency="USD")))                    # a US shop: the US rate, not the EU one converted
        self.assertAlmostEqual(us["Machining"], 0.5 * SHOP_US, 6)
        res = models.cnc({**d, "material_key": "TITANIUM"}, R())          # no published titanium stock price
        self.assertIsNone(amounts(res)["Stock (TITANIUM)"])

    def test_sheet_metal(self):
        d = {"flat_mm2": drv("a", 20000, "mm²", "computed"), "t_mm": drv("t", 2, "mm", "computed"),
             "density_g_cm3": drv("rho", 7.85, "g/cm³", "specified"), "material_key": "steel",
             "cut_mm": drv("c", 900, "mm", "computed"), "pierces": drv("p", 3, "", "computed"),
             "bends": drv("b", 2, "", "computed")}
        res = models.sheet_metal(d, R())
        a = amounts(res)
        self.assertAlmostEqual(a["Sheet"], 20000 * 2 / 1000 * 1.25 * 7.85 / 1000 * 0.74833, 6)
        self.assertAlmostEqual(a["Laser cutting"], (900 / 3000 * 60 + 3 * 1.0) / 3600 * 27.55, 6)
        self.assertIsNone(a["Bending"])                             # no published press-brake rate
        self.assertAlmostEqual(a["Batch setup"], 30 / 60 * LAB, 6)
        flat = models.sheet_metal({**d, "bends": drv("b", 0, "", "computed")}, R())
        self.assertEqual(amounts(flat)["Bending"], 0.0)
        self.assertTrue(models.totals(flat, [1])["complete"])

    def test_purchased_only_at_prices_given(self):
        res = models.purchased([{"designation": "ISO 4762 M3×10", "quantity": 4}], R())
        self.assertIsNone(res["lines"][0]["amount"])
        self.assertIn("only prices you give", res["lines"][0]["needs"])


class Moulding(unittest.TestCase):
    """Boothroyd, Dewhurst and Knight, ch. 8: the book's worked numbers, then the model by hand."""

    T = rates.table()

    def test_book_examples(self):
        m8500 = next(m for m in self.T["im_machine"] if m["clamp_kN"] == 8500)
        self.assertAlmostEqual(models.reset_s(20, m8500["dry_cycle_s"], m8500["stroke_cm"]), 12.0, 1)   # "12.0 s"
        self.assertAlmostEqual(models.reset_s(10, m8500["dry_cycle_s"], m8500["stroke_cm"]), 9.2, 1)    # "9.2 s"
        self.assertAlmostEqual(models.fill_s(489, 1000, 90), 1.09, 2)                                   # "1.09 s"
        self.assertAlmostEqual(models.mould_base_usd(4500, 37.5) / 1000, 9.6, 1)  # Fig. 8.7 reads "approximately $9,500"
        # six 15 cm disks in ABS: 6 × 1.15 × 177 cm² at half of 1000 bar needs the 8,500 kN machine
        clamp = 6 * 1.15 * 177 * 500 / 100
        self.assertEqual(models.im_machine(self.T["im_machine"], clamp, 489)["clamp_kN"], 8500)

    def test_cooling_formula(self):
        abs_ = self.T["im_resin"]["ABS"]
        tc = models.cooling_s(4, abs_["alpha"], abs_["Ti"], abs_["Tm"], abs_["Tx"])
        hand = 16 / (math.pi ** 2 * 0.13) * math.log(4 / math.pi * (260 - 54) / (82 - 54))
        self.assertAlmostEqual(tc, hand, 9)
        self.assertAlmostEqual(tc, 27.9, 1)
        self.assertAlmostEqual(models.cooling_s(2, 0.13, 260, 54, 82), tc / 4, 9)      # t ∝ h²

    def test_model_by_hand(self):
        d = {"projected_mm2": drv("ap", 10000, "mm²", "computed"), "volume_mm3": drv("v", 20000, "mm³", "computed"),
             "wall_max_mm": drv("h", 2, "mm", "computed"), "depth_mm": drv("d", 30, "mm", "computed"),
             "plan_mm": [100, 100], "side_actions": drv("s", 0, "", "computed"), "faces": drv("f", 100, "", "computed"),
             "resin": "ABS", "cavities": 1}
        res = models.injection(d, R(), self.T["im_resin"], self.T["im_machine"])
        a = amounts(res)
        clamp = 100 * 1.15 * 1000 * 0.5 / 100                            # 575 kN -> the 800 kN machine
        self.assertAlmostEqual(res["clamp_kN"], round(clamp, 1), 6)
        self.assertEqual(res["machine"]["clamp_kN"], 800)
        shot = 20 * 1.15
        cyc = (models.fill_s(shot, 1000, 18.5) + models.cooling_s(2, 0.13, 260, 54, 82) + models.reset_s(3, 3.3, 32))
        self.assertAlmostEqual(res["cycle_s"], round(cyc, 3), 3)
        self.assertAlmostEqual(a["Moulding machine"], res["cycle_s"] / 3600 * 33 / USD, 6)
        self.assertAlmostEqual(a["Resin (ABS)"], 20 * 1.05 / 1000 * 1.99, 6)
        A = (10 + 15) * (10 + 15)                                         # one cavity, 7.5 cm all round
        ESC = 164.242 / 100                                               # US PPI, industrial moulds, Oct 2026 / Dec 2003
        self.assertAlmostEqual(a["Mould base"], (1000 + 0.45 * A * (3 + 15) ** 0.4) / USD * ESC, 4)
        ap = 100
        mx, mpo = 45 * 1.0 ** 1.27, 5 + 0.085 * ap ** 0.5
        pts = 2.5 * ap ** 0.5 + mx + mpo + 0.15 * (mx + mpo)
        self.assertAlmostEqual(a["Cavities and cores"], pts * 40 / USD * ESC, 4)
        two = models.injection({**d, "cavities": 2}, R(), self.T["im_resin"], self.T["im_machine"])
        self.assertAlmostEqual(amounts(two)["Cavities and cores"], pts * 40 / USD * ESC * 2 ** 0.7, 4)    # 62 % more
        # the published range for this part: a simple single-cavity tool (no side actions, 100 mm across)
        rng = res["mould_range"]
        self.assertEqual(rng["class"], "simple")
        self.assertAlmostEqual(rng["low"], round(2000 / USD, 2), 2)
        self.assertAlmostEqual(rng["typical"], round(3000 / USD, 2), 2)
        self.assertAlmostEqual(rng["high"], round(12000 / USD, 2), 2)
        self.assertAlmostEqual(two["mould_range"]["low"], round(2000 / USD * 2 ** 0.7, 2), 2)
        self.assertEqual(two["machine"]["clamp_kN"], 1600)               # 1150 kN for two cavities
        self.assertAlmostEqual(amounts(two)["Moulding machine"], two["cycle_s"] / 3600 * 41 / USD / 2, 6)
        self.assertEqual(res["mould"]["basis"], "model")

    def test_side_actions_add_never_change_class(self):
        """h2h b10: six undercut slivers on a 40 mm clamp made it a 'complex' tool (28,340 EUR, nine times the solid
        block's). Each side action adds its own price, in the model and the published range, at every count."""
        d = {"projected_mm2": drv("ap", 800, "mm²", "computed"), "volume_mm3": drv("v", 6500, "mm³", "computed"),
             "wall_max_mm": drv("h", 2.5, "mm", "computed"), "depth_mm": drv("d", 15, "mm", "computed"),
             "plan_mm": [40, 20], "faces": drv("f", 21, "", "computed"), "resin": "ABS", "cavities": 1}
        runs = [models.injection({**d, "side_actions": drv("s", k, "", "computed")}, R(), self.T["im_resin"],
                                 self.T["im_machine"]) for k in range(7)]
        lo = [r_["mould_range"]["low"] for r_ in runs]
        hi = [r_["mould_range"]["high"] for r_ in runs]
        model = [r_["mould"]["model"] for r_ in runs]
        self.assertEqual({r_["mould_range"]["class"] for r_ in runs}, {"simple"})
        for k in range(1, 7):
            self.assertAlmostEqual(lo[k] - lo[k - 1], 800 / USD, 1)            # one side action's published price
            self.assertAlmostEqual(hi[k] - hi[k - 1], 3000 / USD, 1)
            self.assertGreater(model[k], model[k - 1])
        # the model adds BDK's 65 h per side-pull (and a wider plate for the first two): the same step from 2 on
        steps = [model[k] - model[k - 1] for k in range(1, 7)]
        self.assertAlmostEqual(steps[4], steps[5], 1)
        self.assertLess(max(steps), 2 * min(steps))
        self.assertLess(model[0], 5000)                                         # a straight-pull 40 mm block
        self.assertLess(model[1], 2.5 * model[0])

    def test_tooling_actions_from_undercut_regions(self):
        items = [{"area_mm2": 20, "action": "side action", "direction": [1.0, 0.0, 0.0]},
                 {"area_mm2": 30, "action": "side action", "direction": [1.0, -0.0, 0.0]},    # same side: same slide
                 {"area_mm2": 25, "action": "side action", "direction": [-1.0, 0.0, 0.0]},
                 {"area_mm2": 9, "action": "lifter", "direction": [0.0, 1.0, 0.0]},
                 {"area_mm2": 6, "action": "none", "direction": None},
                 {"area_mm2": 0.9, "action": "lifter", "direction": [0.0, 1.0, 0.0]},       # a sliver: listed only
                 {"area_mm2": 3.0, "action": "none", "direction": None}]
        ta = models.tooling_actions(items, 4)
        self.assertEqual((ta["count"], len(ta["slides"]), ta["lifters"], ta["none"]), (4, 2, 1, 1))
        self.assertEqual(ta["ignored"], [0.9, 3.0])
        self.assertIn("one per side of the tool", ta["basis"])
        self.assertEqual(models.tooling_actions(items, 0)["count"], 6)
        self.assertEqual(models.tooling_actions([], 4)["basis"], "no undercut: a straight-pull tool")

    def test_mould_range_by_class_and_basis(self):
        """A tool's price from the published ranges: side actions add their published price, a part over 250 mm
        makes it a complex tool, and options.injection.mould prices the tool from the range."""
        d = {"projected_mm2": drv("ap", 10000, "mm²", "computed"), "volume_mm3": drv("v", 20000, "mm³", "computed"),
             "wall_max_mm": drv("h", 2, "mm", "computed"), "depth_mm": drv("d", 30, "mm", "computed"),
             "plan_mm": [100, 100], "side_actions": drv("s", 1, "", "computed"), "faces": drv("f", 100, "", "computed"),
             "resin": "ABS", "cavities": 1}
        res = models.injection(d, R(), self.T["im_resin"], self.T["im_machine"])
        rng = res["mould_range"]
        self.assertAlmostEqual(rng["low"], round((2000 + 800) / USD, 2), 2)
        self.assertAlmostEqual(rng["high"], round((12000 + 3000) / USD, 2), 2)
        self.assertAlmostEqual(rng["typical"], round((3000 + 1900) / USD, 2), 2)
        big = models.injection({**d, "plan_mm": [400, 200]}, R(), self.T["im_resin"], self.T["im_machine"])
        self.assertEqual(big["mould_range"]["class"], "complex")
        self.assertAlmostEqual(big["mould_range"]["typical"], round(20000 / USD, 2), 2)
        typ = models.injection({**d, "mould_basis": "typical"}, R(), self.T["im_resin"], self.T["im_machine"])
        a = amounts(typ)
        self.assertNotIn("Mould base", a)
        self.assertAlmostEqual(a["Mould (published price, typical)"], rng["typical"], 2)
        ln = next(x for x in typ["lines"] if x["item"].startswith("Mould ("))
        self.assertIn("sourced", ln["evidence"])
        srcs = {i.get("source", "") for i in ln["inputs"]}
        self.assertTrue(any("Formlabs" in s for s in srcs) and any("LAN PDT" in s or "RapidDirect" in s for s in srcs))

    def test_unknown_resin_is_said(self):
        d = {"projected_mm2": drv("ap", 10000, "mm²", "computed"), "volume_mm3": drv("v", 20000, "mm³", "computed"),
             "wall_max_mm": drv("h", 2, "mm", "computed"), "depth_mm": drv("d", 30, "mm", "computed"),
             "plan_mm": [100, 100], "side_actions": drv("s", 0, "", "computed"), "faces": drv("f", 100, "", "computed"),
             "resin": "PEEK", "cavities": 1}
        res = models.injection(d, R(), self.T["im_resin"], self.T["im_machine"])
        self.assertIsNone(amounts(res)["Moulding machine"])
        self.assertTrue(any("PEEK" in n for n in res["notes"]))


class Crossover(unittest.TestCase):
    def test_math(self):
        a = {"fixed": 10.0, "per_part_variable": 5.0}
        b = {"fixed": 1000.0, "per_part_variable": 0.5}
        q = models.crossover(a, b)
        self.assertAlmostEqual(q, 990 / 4.5)
        self.assertAlmostEqual(a["fixed"] / q + a["per_part_variable"], b["fixed"] / q + b["per_part_variable"])
        self.assertIsNone(models.crossover(b, a))            # a never overtakes b at volume
        self.assertIsNone(models.crossover(a, {"fixed": 5.0, "per_part_variable": 1.0}))   # cheaper from the start

    def test_envelope_and_totals(self):
        res = {"lines": [{"item": "tool", "basis": "fixed", "amount": 100.0, "evidence": ["sourced"]},
                         {"item": "part", "basis": "part", "amount": 2.0, "evidence": ["assumed", "sourced"]},
                         {"item": "x", "basis": "part", "amount": None, "evidence": ["missing"]}]}
        t = models.totals(res, [1, 10, 100])
        self.assertEqual([c["per_part"] for c in t["curve"]], [102.0, 12.0, 3.0])
        self.assertEqual(t["not_counted"], ["x"])
        self.assertAlmostEqual(t["assumed_share"], 2 / 102, 4)
        env = models.envelope({"print": {"fixed": 5, "per_part_variable": 10}, "cnc": {"fixed": 100, "per_part_variable": 4},
                               "mould": {"fixed": 3000, "per_part_variable": 0.5}})
        self.assertEqual([(a, b) for a, b, _q in env], [("print", "cnc"), ("cnc", "mould")])
        self.assertAlmostEqual(env[0][2], 95 / 6)
        self.assertAlmostEqual(env[1][2], 2900 / 3.5)


class Overrides(unittest.TestCase):
    def setUp(self):
        self.cfg = {"data": {"dir": tempfile.mkdtemp(prefix="form-costing-shop-")}}

    def test_shop_rate_is_specified_and_clears(self):
        rates.update_shop(self.cfg, "garage", label="Garage", rates={"labour": 25}, activate=True)
        r = rates.Rates(self.cfg)
        lab = r.get("labour")
        self.assertEqual((lab["value"], lab["evidence"]), (25.0, "specified"))
        self.assertIn("Garage", lab["source"])
        self.assertEqual(rates.Rates(self.cfg, overrides={"labour": 30}).get("labour")["value"], 30.0)   # this call wins
        self.assertEqual(rates.Rates(self.cfg, shop="default").get("labour")["value"], LAB)
        rates.update_shop(self.cfg, "garage", rates={"labour": None})
        self.assertEqual(rates.Rates(self.cfg).get("labour")["evidence"], "sourced")

    def test_override_applies_in_a_model(self):
        rates.update_shop(self.cfg, "", rates={"labour": 60, "mjf.machine_per_h": 30})
        d = {"volume_mm3": drv("v", 20000, "mm³", "computed"), "density_g_cm3": drv("rho", 1.0, "g/cm³", "assumed")}
        a = amounts(models.mjf(d, rates.Rates(self.cfg)))
        self.assertAlmostEqual(a["Machine time"], 20 / 40 * 30, 6)
        self.assertAlmostEqual(a["Labour per part (depowder, blast)"], 5 / 60 * 60, 6)

    def test_currency(self):
        rates.update_shop(self.cfg, "us", currency="USD", activate=True)
        r = rates.Rates(self.cfg)
        self.assertAlmostEqual(r.get("labour")["value"], LAB * USD, 9)          # EUR -> USD with the ECB rate
        self.assertEqual(r.get("sla.resin_per_l")["value"], 79)                 # published in dollars: unchanged
        gbp = rates.Rates(self.cfg, currency="GBP").get("labour")              # no GBP rate stated: not converted
        self.assertIsNone(gbp["value"])
        self.assertIn("exchange rate", gbp["needs"])
        rates.update_shop(self.cfg, "us", fx={"GBP": 0.85})
        self.assertAlmostEqual(rates.Rates(self.cfg, currency="GBP").get("labour")["value"], LAB * 0.85, 9)
        with self.assertRaises(StudioError):
            rates.update_shop(self.cfg, "us", currency="XYZ")

    def test_print_prices_keep_the_shops(self):
        from form import cost
        rates.update_shop(self.cfg, "garage", rates={"labour": 25})
        cost.save_prefs(self.cfg, {"kwh_price": 0.3})
        self.assertEqual(rates.shops(self.cfg)["shops"]["garage"]["rates"], {"labour": 25.0})
        self.assertEqual(cost.load_prefs(self.cfg)["kwh_price"], 0.3)

    def test_part_prices(self):
        rates.update_shop(self.cfg, "", part_prices={"ISO 4762 M3×10": 0.12})
        res = models.purchased([{"designation": "ISO 4762 M3×10", "quantity": 4}], rates.Rates(self.cfg))
        self.assertAlmostEqual(res["lines"][0]["amount"], 0.48)
        self.assertIn("specified", res["lines"][0]["evidence"])

    def test_unknown_rate_refused(self):
        with self.assertRaises(StudioError):
            rates.update_shop(self.cfg, "", rates={"nonsense": 1})


class Sources(unittest.TestCase):
    def test_every_sourced_rate_has_its_source(self):
        t = rates.table()
        for r in t["rates_by_id"].values():
            x = rates.Rates(None).get(r["id"])
            if x["evidence"] == "sourced":
                s = t["sources_by_id"][r["source"]]
                self.assertTrue(s["url"].startswith("http"), r["id"])
                self.assertTrue(s["read"], r["id"])
                self.assertTrue(r.get("quote") and r.get("applies"), r["id"])
                self.assertIn(s["url"], x["source"])
            elif x["evidence"] == "assumed":
                self.assertIsNone(rates.money_unit(r["unit"]), f"{r['id']}: money is never assumed")
                self.assertTrue(r.get("why"), r["id"])
            else:
                self.assertEqual(x["evidence"], "missing", r["id"])
                self.assertIsNone(x["value"], r["id"])

    def test_a_table_without_sources_is_refused(self):
        raw = copy.deepcopy({k: v for k, v in rates.table().items() if k not in ("sources_by_id", "rates_by_id")})
        bad = copy.deepcopy(raw)
        bad["rate"][0].pop("source")                              # a value with no source and not marked assumed
        with self.assertRaises(ValueError):
            rates.validate(bad)
        bad = copy.deepcopy(raw)
        bad["rate"].append({"id": "x", "value": 9, "unit": "EUR/h", "assumed": True, "why": "made up"})
        with self.assertRaises(ValueError):                       # an assumed price
            rates.validate(bad)
        bad = copy.deepcopy(raw)
        bad["rate"].append({"id": "y", "value": 9, "unit": "EUR/h", "source": "nowhere", "quote": "q", "applies": "2026"})
        with self.assertRaises(ValueError):
            rates.validate(bad)
        bad = copy.deepcopy(raw)
        bad["source"][0]["url"] = ""
        with self.assertRaises(ValueError):
            rates.validate(bad)

    def test_lines_carry_evidence(self):
        d = {"grams": drv("grams", 50, "g", "simulated"), "hours": drv("hours", 2.5, "h", "simulated"),
             "volume_mm3": drv("v", 1, "mm³", "computed"), "material_key": "PLA"}
        for ln in models.fdm(d, R())["lines"]:
            self.assertTrue(ln["evidence"])
            for i in ln["inputs"]:
                self.assertIn(i["evidence"], ("sourced", "specified", "assumed", "simulated", "computed", "missing"))
                if i["evidence"] == "sourced":
                    self.assertTrue(i.get("source") and i.get("quote"))


CUP = '''
from build123d import Box, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Tray"
    params = [Param("wall", "Wall", 2.0, 0.8, 6, 0.1, "mm", "form", "body")]

    @feature("Body")
    def body(self, v, body):
        w = v["wall"]
        return Box(80, 60, 30) - Pos(0, 0, w) * Box(80 - 2 * w, 60 - 2 * w, 30)
'''


CLAMP = '''
from build123d import Align, Box, Cylinder, Pos, Rot
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Clamp block"
    params = [Param("h", "Height", 15.0, 8, 30, 0.5, "mm", "form", "body")]

    @feature("Body")
    def body(self, v, body):
        b = Box(40, 20, v["h"], align=(Align.CENTER, Align.CENTER, Align.MIN)) - Rot(90, 0, 0) * Cylinder(4, 30)
        for x in (-13, 13):
            b = b - Pos(x, 0, 0) * Cylinder(2.15, 40)
        return b
'''


# the head-to-head b10 design as the agent wrote it: a 0.8 mm chamfer round the top
CLAMP_H2H = '''
from build123d import Align, Axis, Box, Cylinder, Pos, Rot
from form import craft
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param
A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(FeatureDesign):
    title = "Cable clamp block"
    params = [Param("L", "Length", 40, 20, 120, 1, "mm", "brief", "block"),
              Param("W", "Width", 20, 10, 60, 1, "mm", "brief", "block"),
              Param("H", "Height", 15, 8, 40, 0.5, "mm", "brief", "block"),
              Param("groove_d", "Cable groove diameter", 8, 3, 20, 0.5, "mm", "interface", "groove"),
              Param("hole_d", "Screw hole diameter", 4.3, 2, 8, 0.1, "mm", "interface", "holes"),
              Param("pitch", "Screw hole pitch", 28, 16, 100, 0.5, "mm", "interface", "holes"),
              Param("edge", "Top edge chamfer", 0.8, 0.2, 2, 0.1, "mm", "form", "edges")]

    @feature("Block")
    def block(self, v, body):
        return Box(v["L"], v["W"], v["H"], align=A)

    @feature("Cable groove", role="interface")
    def groove(self, v, body):
        return craft.safe_cut(body, Rot(90, 0, 0) * Cylinder(v["groove_d"] / 2, v["W"] + 2))

    @feature("Screw holes", role="interface")
    def holes(self, v, body):
        for x in (-v["pitch"] / 2, v["pitch"] / 2):
            body = body - Pos(x, 0, -1) * Cylinder(v["hole_d"] / 2, v["H"] + 2, align=A)
        return body

    @feature("Edge break", role="finish")
    def edges(self, v, body):
        return craft.safe_chamfer(body, body.edges().group_by(Axis.Z)[-1], v["edge"])
'''

# holes along X, Y and Z: whichever side it lies on, one hole's ceiling overhangs
CROSS = '''
from build123d import Box, Cylinder, Rot
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Cross-drilled cube"
    params = [Param("d", "Hole", 10.0, 4, 14, 0.5, "mm", "form", "body")]

    @feature("Body")
    def body(self, v, body):
        r = v["d"] / 2
        return Box(24, 24, 24) - Cylinder(r, 30) - Rot(90, 0, 0) * Cylinder(r, 30) - Rot(0, 90, 0) * Cylinder(r, 30)
'''


CORED = '''
from build123d import Align, Box, Cylinder, Pos, Rot
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Clamp block, cored"
    params = [Param("t", "Wall", 2.5, 1.5, 4, 0.1, "mm", "form", "body")]

    @feature("Body")
    def body(self, v, body):
        t = v["t"]
        b = Box(40, 20, 15, align=(Align.CENTER, Align.CENTER, Align.MIN)) - Rot(90, 0, 0) * Cylinder(4, 30)
        b = b - Pos(0, 0, 4 + t) * Box(40 - 2 * t, 20 - 2 * t, 15, align=(Align.CENTER, Align.CENTER, Align.MIN))
        for x in (-13, 13):
            b = b + Pos(x, 0, 0) * Cylinder(4.15, 15, align=(Align.CENTER, Align.CENTER, Align.MIN))
            b = b - Pos(x, 0, 0) * Cylinder(2.15, 40)
        return b
'''


# the cored clamp with one small undercut: a 3 mm cross hole through one side wall (a side action along Y)
CORED_SIDE = CORED.replace('title = "Clamp block, cored"', 'title = "Clamp block, cored, side hole"').replace(
    "        return b\n", "        return b - Pos(0, 9, 10) * Rot(90, 0, 0) * Cylinder(1.5, 6)\n")


class SolidBlock(unittest.TestCase):
    """The head-to-head cable clamp: a solid 40 × 20 × 15 mm ABS block was moulded in a 61 s cycle (its 'thickest
    wall' was the 6 mm a wall ray looks), CNC took 105 s over three setups, the print paid five minutes of support
    removal for a part that needs none, and nothing was written to a file."""
    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())
        cls.p = cls.st.create_design("Clamp block", CLAMP, purpose="model")
        cls.r = costing.compare(cls.st, cls.p, ["fdm", "cnc", "injection"], [10, 500, 10000])
        # the head-to-head's request: PETG, aluminium 6061, ABS, and a cored variant the agent designed
        cls.v = cls.st.create_design("Clamp block cored", CORED, purpose="model")
        cls.opts = {"fdm": {"material": "PETG"}, "cnc": {"material": "AL-6061"}, "injection": {"resin": "ABS"}}
        cls.rv = costing.compare(cls.st, cls.p, ["fdm", "cnc", "injection"], [10, 500, 10000], cls.opts,
                                 overrides={"fdm.material.PLA": 45.99}, variants=[cls.v["id"]])

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_each_process_in_the_material_asked(self):
        P = self.rv["processes"]
        self.assertEqual(P["fdm"]["material"], "PETG")
        self.assertIn("Filament (PETG)", [ln["item"] for ln in P["fdm"]["lines"]])
        self.assertEqual(P["fdm"]["drivers"]["density_g_cm3"]["label"], "Density (PETG)")
        self.assertIn("Stock (AL-6061)", [ln["item"] for ln in P["cnc"]["lines"]])
        self.assertIn("Resin (ABS)", [ln["item"] for ln in P["injection"]["lines"]])
        # a PLA price given while FDM is costed in PETG changed nothing, and the notes say so
        self.assertTrue(any("fdm.material.PLA" in n and "changed nothing" in n for n in self.rv["notes"]))
        fil = next(ln for ln in P["fdm"]["lines"] if ln["item"] == "Filament (PETG)")
        self.assertIn("23.17", fil["formula"])

    def test_options_name_real_materials(self):
        with self.assertRaises(StudioError):
            costing.clean_options({"fdm": {"material": "unobtainium"}})
        with self.assertRaises(StudioError):
            costing.clean_options({"injection": {"mould": "cheap"}})
        self.assertEqual(costing.clean_options({"cnc": {"material": "aluminium 7075"}})["cnc"], {"stock": "AL-7075"})
        self.assertEqual(costing.clean_options({"fdm": {"material": "petg"}})["fdm"]["material"], "PETG")

    def test_mould_is_priced_today_with_the_published_range(self):
        inj = self.r["processes"]["injection"]
        m = inj["mould"]
        rng = inj["mould_range"]
        self.assertEqual(rng["class"], "simple")
        self.assertLess(rng["low"], m["model"])
        self.assertLess(m["model"], rng["high"])
        self.assertGreater(m["model"], 2500)                     # BDK's ~1,900 EUR of book dollars, escalated
        base = next(ln for ln in inj["lines"] if ln["item"] == "Mould base")
        self.assertIn("price change since the book", base["formula"])
        self.assertTrue(any(i.get("id") == "im.mould_escalation" and "PCU333511333511" in i.get("source", "")
                            for i in base["inputs"]))

    def test_cored_variant_mould_is_a_simple_tool(self):
        """h2h b10: the cored variant's mould was priced at 28,340 EUR (a 'complex' tool, six side actions from
        slivers of a few mm²). Cored, it is a simple straight-pull tool near the solid block's; one small side hole
        adds one side action's price, never a class."""
        solid = self.r["processes"]["injection"]["mould"]["model"]
        cored = self.rv["processes"][f"injection@{self.v['id']}"]
        self.assertEqual(cored["mould_range"]["class"], "simple")
        self.assertLess(cored["mould"]["model"], 1.5 * solid)
        side = self.st.create_design("Clamp block cored side hole", CORED_SIDE, purpose="model")
        r = costing.estimate(self.st, side, "injection", [10, 500, 10000])
        self.assertEqual(r["drivers"]["side_actions"]["value"], 1, r["drivers"]["side_actions"])
        self.assertIn("slide", r["drivers"]["side_actions"]["source"])
        self.assertEqual(r["mould_range"]["class"], "simple")
        self.assertAlmostEqual(r["mould_range"]["low"] - cored["mould_range"]["low"], 800 / USD, 0)
        self.assertGreater(r["mould"]["model"], cored["mould"]["model"])
        self.assertLess(r["mould"]["model"], 10000)                    # a 40 mm part with one slide (h2h judge: 4-8k)

    def test_curve_chart_and_sensitivity_are_files(self):
        import csv
        f = self.rv["files"]
        for k in ("csv", "report", "curve_csv", "curve_png", "sensitivity_csv"):
            self.assertTrue(Path(f[k]).is_file(), k)
        png = Path(f["curve_png"]).read_bytes()
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        from PIL import Image
        import io
        self.assertEqual(Image.open(io.BytesIO(png)).size, (1200, 760))
        with Path(f["curve_csv"]).open(encoding="utf-8") as fh:
            rows = [r_ for r_ in csv.reader(fh)]
        head = rows[0]
        self.assertIn("fdm_per_part_EUR", head)
        self.assertIn("injection_mould_low_per_part_EUR", head)
        by_q = {int(r_[0]): r_ for r_ in rows[1:] if r_ and r_[0].isdigit()}
        for j, q in enumerate([10, 500, 10000]):                 # the asked quantities are rows of the curve
            want = self.rv["processes"]["cnc"]["totals"]["curve"][j]["per_part"]
            self.assertAlmostEqual(float(by_q[q][head.index("cnc_per_part_EUR")]), want, 4)
        # the switch is marked: the cored moulding overtakes the print, both curves meet there
        sw = self.rv["switches"]
        key = f"injection@{self.v['id']}"
        self.assertTrue(any(s["cheaper_above"] == key and s["than"] == "fdm" for s in sw), sw)
        s = next(s for s in sw if s["cheaper_above"] == key)
        a, b = self.rv["processes"]["fdm"]["totals"], self.rv["processes"][key]["totals"]
        q = s["quantity"]
        self.assertAlmostEqual(a["fixed"] / q + a["per_part_variable"], b["fixed"] / q + b["per_part_variable"], 3)
        self.assertIn("crossover", Path(f["curve_csv"]).read_text(encoding="utf-8"))
        rep_ = Path(f["report"]).read_text(encoding="utf-8")
        for k in ("What moves the result most", "To mould it well", "cost-curve.png", "Clamp block cored"):
            self.assertIn(k, rep_)

    def test_sensitivity_ranks_what_moves_the_result(self):
        sens = self.rv["sensitivity"]
        rows = sens["rows"]
        self.assertTrue(rows)
        ch = [r_["max_change_pct"] for r_ in rows]
        self.assertEqual(ch, sorted(ch, reverse=True))
        ids = {(r_["process"], r_["kind"]) for r_ in rows}
        self.assertIn(("injection", "mould"), ids)                # the mould at the published range's ends
        self.assertTrue(any(r_["process"] == "all" and r_["id"] == "labour" for r_ in rows))     # labour moves all
        lab = next(r_ for r_ in rows if r_["process"] == "fdm" and r_["id"] == "labour")
        self.assertAlmostEqual(lab["low"], LAB * 0.75, 6)          # sourced: +/- 25 %
        self.assertLess(lab["low_per_part"][0], lab["base_per_part"][0])
        cyc = next(r_ for r_ in rows if r_["process"] == "cnc" and r_["id"] == "cycle_s")
        self.assertEqual(cyc["kind"], "driver")                   # estimated without CAM: +/- 50 %
        self.assertAlmostEqual(cyc["high"] / cyc["base"], 1.5, 6)
        # moving the mould across the published range moves the cored part's crossover with the print
        m = next(r_ for r_ in rows if r_["process"] == f"injection@{self.v['id']}" and r_["kind"] == "mould")
        self.assertTrue(m["switches_low"] or m["switches_high"])
        b = costing.brief(self.rv)
        self.assertTrue(b["sensitivity"]["top"])
        json.dumps(b)

    def test_a_part_that_fails_moulding_says_what_to_change(self):
        rd = self.r["redesign"]
        rules = [c["rule"] for c in rd["changes"]]
        self.assertIn("injection.wall_max", rules)
        self.assertIn("injection.draft", rules)
        wall = next(c["change"] for c in rd["changes"] if c["rule"] == "injection.wall_max")
        self.assertIn("3.56 mm", wall)                            # ABS, Protolabs' table
        self.assertIn("variants", rd["next"])
        self.assertNotIn("EUR", wall)                             # no cost made up for a part that does not exist
        # the variant, built by the designer, is costed from its own geometry on the same curve
        key = f"injection@{self.v['id']}"
        cored, solid = self.rv["processes"][key], self.rv["processes"]["injection"]
        self.assertEqual(cored["variant"]["project"], self.v["id"])
        self.assertLess(cored["cycle_s"], solid["cycle_s"] / 3)
        self.assertLess(cored["totals"]["per_part_variable"], solid["totals"]["per_part_variable"])
        with self.assertRaises(StudioError):
            costing.compare(self.st, self.p, ["fdm"], [10], variants=[self.p["id"]])

    def test_the_moulding_cools_through_the_thickest_section(self):
        inj = self.r["processes"]["injection"]
        # the largest ball inside: about 11 mm over the groove (z 4..15, between the holes), within a voxel or two
        self.assertGreater(inj["drivers"]["wall_max_mm"]["value"], 10.0)
        self.assertLess(inj["drivers"]["wall_max_mm"]["value"], 13.5)
        self.assertGreater(inj["cycle_s"], 180)
        self.assertEqual(inj["dfm"]["verdict"], "fail")
        self.assertTrue(any("fails manufacturability" in n for n in self.r["notes"]))

    def test_cnc_counts_finishing_and_loading(self):
        cnc = self.r["processes"]["cnc"]
        cyc = cnc["drivers"]["cycle_s"]
        self.assertIn("finishing", cyc["source"])
        self.assertGreater(cyc["value"], 300)
        items = {ln["item"]: ln for ln in cnc["lines"]}
        self.assertIn("Loading per setup", items)
        self.assertGreater(cnc["totals"]["per_part_variable"], 8.0)

    def test_a_print_without_supports_is_not_charged_for_removing_them(self):
        items = [ln["item"] for ln in self.r["processes"]["fdm"]["lines"]]
        self.assertIn("Labour per part (no supports: take off, check)", items)

    def test_cnc_setups_come_from_the_directions_that_reach_the_part(self):
        # h2h b10: "4 setups x 30 min" for a block whose holes come from the top and whose groove from below. The
        # count is what the planner would do (+Z, −Z), each setup is set and its tools loaded, at the shop rate
        cnc = self.r["processes"]["cnc"]
        n, loads = cnc["drivers"]["setups"], cnc["drivers"]["tool_loads"]
        self.assertEqual(n["value"], 2)
        self.assertEqual(n["evidence"], "computed (access, B-rep)")
        self.assertIn("−Z", n["source"])
        self.assertEqual((loads["value"], loads["evidence"]), (4, "assumed"))     # 3 in the first, 1 in the other
        setups = next(ln for ln in cnc["lines"] if ln["item"] == "Setups")
        self.assertAlmostEqual(setups["amount"], (2 * 20 + 4 * 5) / 60 * SHOP, 6)
        stock = next(ln for ln in cnc["lines"] if ln["item"].startswith("Stock"))
        self.assertIn(f"{AL:g} EUR/kg", stock["formula"])
        # the shop rate moves across its published range in the sensitivity table, not a guessed span
        row = next(r_ for r_ in self.r["sensitivity"]["rows"] if r_["id"] == "cnc.shop_rate_per_h")
        self.assertEqual((row["low"], row["high"]), (70.0, 100.0))
        self.assertIn("published range", row["range"])

    def test_a_part_that_fails_moulding_tells_the_agent_to_design_the_variant(self):
        nxt = self.r["next"]
        self.assertIn("Design the", nxt["do"])
        self.assertIn("variants=", nxt["do"])
        self.assertIn("Core out the thick sections", nxt["do"])
        self.assertIn("draft", nxt["do"])
        self.assertEqual(costing.brief(self.r)["next"], nxt)
        self.assertNotIn("next", self.rv)                         # the variant was designed and costed: nothing to do


    def test_the_comparison_is_a_file(self):
        f = self.r["files"]
        self.assertTrue(Path(f["csv"]).is_file() and Path(f["report"]).is_file())
        text = Path(f["report"]).read_text(encoding="utf-8")
        for k in ("Cost per part", "FDM printing", "CNC milling", "Injection moulding", "Cycle: fill"):
            self.assertIn(k, text)
        import csv
        with Path(f["csv"]).open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        tot = [r_ for r_ in rows if r_["process"] == "cnc" and r_["line"] == "TOTAL" and r_["quantity"] == "500"]
        self.assertAlmostEqual(float(tot[0]["per_part_EUR"]), self.r["processes"]["cnc"]["totals"]["curve"][1]["per_part"], 3)
        self.assertEqual(costing.brief(self.r)["files"], f)


class SupportsAndShopRates(unittest.TestCase):
    """Labour per printed part from the part (h2h b10: an assumed 5 minutes of support removal was 92 % of the
    print's cost, on a block whose only "overhang" was its 45° top chamfer)."""
    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())
        cls.h2h = cls.st.create_design("Cable clamp block", CLAMP_H2H, purpose="model")
        cls.cross = cls.st.create_design("Cross-drilled cube", CROSS, purpose="model")

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_a_45_degree_chamfer_prints_without_supports(self):
        r = costing.estimate(self.st, self.h2h, "fdm", [10], {"fdm": {"material": "PETG"}})
        lab = next(ln for ln in r["lines"] if ln["item"].startswith("Labour per part"))
        self.assertEqual(lab["item"], "Labour per part (no supports: take off, check)")
        self.assertAlmostEqual(lab["amount"], 1.5 / 60 * LAB, 6)
        self.assertLess(lab["amount"] / r["totals"]["per_part_variable"], 0.8)

    def test_support_removal_goes_with_the_overhang(self):
        r = costing.estimate(self.st, self.cross, "fdm", [10])
        ov = r["drivers"]["overhang_mm2"]
        self.assertEqual(ov["evidence"], "computed (tessellation)")
        # the top half of one Ø10 hole's bore, 24 mm long, faces down steeper than 45°: about a quarter of it
        self.assertGreater(ov["value"], 0.15 * math.pi * 10 * 24)
        self.assertLess(ov["value"], 0.40 * math.pi * 10 * 24)
        lab = next(ln for ln in r["lines"] if ln["item"].startswith("Labour per part"))
        self.assertEqual(lab["item"], "Labour per part (supports under the overhang, check)")
        self.assertAlmostEqual(lab["amount"], (1.5 + ov["value"] / 100 * 0.2) / 60 * LAB, 6)

class Project(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())
        cls.p = cls.st.create_design("Tray", CUP, purpose="model")

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_compare(self):
        r = costing.compare(self.st, self.p, None, [1, 10, 100, 1000, 10000])
        self.assertEqual(set(r["processes"]), {"fdm", "sla", "sls", "mjf", "lpbf", "cnc", "injection"})
        for pr, x in r["processes"].items():
            self.assertNotIn("error", x, pr)
        inj = r["processes"]["injection"]
        self.assertEqual(inj["drivers"]["projected_mm2"]["evidence"], "computed (B-rep)")
        self.assertAlmostEqual(inj["drivers"]["projected_mm2"]["value"], 80 * 60, delta=80 * 60 * 0.01)
        self.assertAlmostEqual(inj["drivers"]["wall_max_mm"]["value"], 2.0, 3)
        self.assertEqual(r["processes"]["cnc"]["drivers"]["setups"]["evidence"], "computed (access, B-rep)")
        self.assertEqual(r["processes"]["cnc"]["drivers"]["setups"]["value"], 2)     # the top, then turned over and faced
        self.assertEqual(r["processes"]["fdm"]["drivers"]["grams"]["evidence"], "estimated")      # not sliced
        self.assertEqual(r["cheapest"][-1]["process"], "injection")
        sw = r["switches"]
        self.assertTrue(sw and sw[-1]["cheaper_above"] == "injection")
        # the switch is where the two curves meet
        a, b = r["processes"][sw[-1]["than"]]["totals"], inj["totals"]
        q = sw[-1]["quantity"]
        self.assertAlmostEqual(a["fixed"] / q + a["per_part_variable"], b["fixed"] / q + b["per_part_variable"], 3)
        self.assertIn("costs less per part than", costing.headline(r))
        json.dumps(costing.brief(r))

    def test_cost_callable(self):
        c = costing.cost(self.st, self.p, "injection", 10000)
        r = costing.estimate(self.st, self.p, "injection", [10000])
        self.assertAlmostEqual(c, r["totals"]["curve"][0]["per_part"])
        self.assertIsNone(costing.cost(self.st, self.p, "mjf", 10))           # a line not counted: no number
        f = costing.objective("auto", 1)
        self.assertAlmostEqual(f(self.st, self.p), costing.compare(self.st, self.p, None, [1])["cheapest"][0]["per_part"])

    def test_options(self):
        r1 = costing.estimate(self.st, self.p, "injection", [1000], {"injection": {"cavities": 2}})
        self.assertEqual(r1["cavities"], 2)
        self.assertEqual(costing.estimate(self.st, self.p, "injection", [1], {"injection": {"resin": "PC"}})["resin"], "PC")
        with self.assertRaises(StudioError):
            costing.estimate(self.st, self.p, "welding")

    def test_sheet_not_a_sheet_part(self):
        r = costing.estimate(self.st, self.p, "sheet_metal", [1])
        self.assertFalse(r["totals"]["complete"])


class Interfaces(unittest.TestCase):
    def test_mcp(self):
        from form import mcp_server
        st = mcp_server.studio()                     # the server's own Studio (its data folder, whichever test set it)
        p = st.create_design("Block", CUP.replace('"Tray"', '"Block"'), purpose="model")

        async def go():
            srv = mcp_server.build()
            r = await srv.call_tool("cost_compare", {"project": p["id"], "quantities": [1, 1000],
                                                     "processes": ["fdm", "cnc", "injection"]})
            out = r.structuredContent if getattr(r, "structuredContent", None) else json.loads(r.content[0].text)
            out = out.get("result", out)
            self.assertIn("switches", out)
            doc = out["document"]                                    # delivered in the design's outputs folder
            for k in ("json", "md", "curve.csv", "curve.png", "sensitivity.csv"):
                self.assertTrue(Path(doc[k]).is_file(), k)
                self.assertEqual(Path(doc[k]).parent.name, "outputs")
            self.assertTrue(doc["curve.png"].endswith("_cost_compare.curve.png"))
            r = await srv.call_tool("estimate_cost", {"project": p["id"], "process": "cnc", "quantities": [5]})
            out = r.structuredContent if getattr(r, "structuredContent", None) else json.loads(r.content[0].text)
            out = out.get("result", out)
            self.assertEqual(out["process"], "cnc")
            r = await srv.call_tool("cost_rates", {"action": "list"})
            out = r.structuredContent if getattr(r, "structuredContent", None) else json.loads(r.content[0].text)
            out = out.get("result", out)
            self.assertTrue(any(x["id"] == "labour" for x in out["rates"]))
        asyncio.run(go())

    def test_cli(self):
        env = {**os.environ, "FORM_DATA": tempfile.mkdtemp(prefix="form-costing-cli-"), "PYTHONPATH": str(ROOT)}
        out = subprocess.run([sys.executable, "-m", "form", "cost", "rates", "--shop", "a", "--rate", "labour=50", "--use"],
                             capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        d = json.loads(out.stdout)
        self.assertEqual(d["active"], "a")
        self.assertEqual(next(r for r in d["rates"] if r["id"] == "labour")["evidence"], "specified")


if __name__ == "__main__":
    unittest.main()
