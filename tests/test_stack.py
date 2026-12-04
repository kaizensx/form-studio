"""Tolerance stack-up (form/stack): the arithmetic against hand calculation, Monte Carlo against the analytic normal,
temperature against hand calculation, an angle by finite differences on the rebuilt CAD, and the loop found by itself
in a box, lid and screw. Tests use their own FORM_DATA, never the owner's data."""
import shutil
import atexit
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
TMP = tempfile.mkdtemp(prefix="form-stack-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP

from form import config, materials, stack  # noqa: E402
from form import material_library as ml  # noqa: E402
from form.stack import analysis as AN  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402
from stack_designs import BOX_LID_SCREW, PIN, RAMP, SHAFT_GEAR  # noqa: E402

# the screw's tip, as built (the screw stands on its tip at x = 100), and the floor of the pilot hole (z = 20 - 12)
TIP, FLOOR = {"at": [100, 0, 0], "part": "screw"}, {"at": [0, 0, 8]}
HAND = {"screw_l": 0.2, "lid_t": 0.1, "hole_depth": 0.15}


class Arithmetic(unittest.TestCase):
    """A 1D linear stack, by hand."""

    CS = [  # a 30 mm housing bore depth, two 10 mm spacers stacked in it, a g6-like asymmetric shaft shoulder
        {"id": "bore", "sensitivity": 1.0, "lower": -0.1, "upper": 0.1},
        {"id": "sp1", "sensitivity": -1.0, "lower": -0.05, "upper": 0.05},
        {"id": "sp2", "sensitivity": -1.0, "lower": -0.05, "upper": 0.05},
        {"id": "shoulder", "sensitivity": -1.0, "lower": -0.020, "upper": -0.007},
        {"id": "washer", "sensitivity": -1.0, "lower": -0.06, "upper": 0.06, "dist": "uniform"},
    ]

    def test_worst_case_by_hand(self):
        wc = AN.worst_case(0.5, self.CS)
        mean = 0.5 - (-0.0135)                    # only the shoulder is off centre: its middle is -13.5 µm
        half = 0.1 + 0.05 + 0.05 + 0.0065 + 0.06
        self.assertAlmostEqual(wc["mean"], mean, places=12)
        self.assertAlmostEqual(wc["min"], mean - half, places=12)
        self.assertAlmostEqual(wc["max"], mean + half, places=12)

    def test_rss_by_hand(self):
        rs = AN.rss(0.5, self.CS)
        var = (0.1 / 3) ** 2 + 2 * (0.05 / 3) ** 2 + (0.0065 / 3) ** 2 + (0.06 / math.sqrt(3)) ** 2
        self.assertAlmostEqual(rs["sigma"], math.sqrt(var), places=12)
        self.assertAlmostEqual(rs["max"] - rs["mean"], 3 * math.sqrt(var), places=12)
        shares = {r["id"]: r["variance_share"] for r in AN.contributions(self.CS)}
        self.assertAlmostEqual(sum(shares.values()), 1.0, places=12)
        self.assertAlmostEqual(shares["bore"], (0.1 / 3) ** 2 / var, places=12)
        # the classic RSS of equal-reliability normals: sqrt(sum t^2) when every contributor is ±3 sigma
        normals = [c for c in self.CS if c.get("dist") != "uniform"]
        t = math.sqrt(sum(((c["upper"] - c["lower"]) / 2) ** 2 for c in normals))
        self.assertAlmostEqual(AN.rss(0, normals)["max"] - AN.rss(0, normals)["mean"], t, places=12)

    def test_capability_by_hand(self):
        c = AN.capability(1.0, 0.1, 0.7, 1.6)
        self.assertAlmostEqual(c["cpk"], 1.0, places=12)
        self.assertAlmostEqual(c["out_of_spec"], 1 - AN.phi(3.0) + 1 - AN.phi(6.0), places=12)
        self.assertIsNone(AN.capability(1.0, 0.1, None, None)["cpk"])

    def test_thermal_shift_by_hand(self):
        r = AN.thermal_shift([{"part": "a", "length": 40.0, "alpha": 23.6e-6}, {"part": "b", "length": -39.5, "alpha": 11.5e-6}], 80)
        self.assertAlmostEqual(r["shift"], 60 * (40 * 23.6e-6 - 39.5 * 11.5e-6), places=15)
        self.assertIsNone(AN.thermal_shift([{"part": "a", "length": 1.0, "alpha": None}], 80)["shift"])


class MonteCarlo(unittest.TestCase):
    def test_converges_to_the_analytic_normal(self):
        cs = [{"id": f"c{i}", "sensitivity": s, "lower": -t, "upper": t + m}
              for i, (s, t, m) in enumerate([(1, 0.1, 0.0), (-1, 0.05, 0.01), (2.0, 0.02, 0.0), (-0.5, 0.2, -0.04)])]
        rs = AN.rss(1.0, cs)
        lsl, usl = rs["mean"] - 2.5 * rs["sigma"], rs["mean"] + 2.0 * rs["sigma"]
        mc = AN.monte_carlo(1.0, cs, samples=400_000, seed=7, lsl=lsl, usl=usl)
        n = mc["samples"]
        self.assertLess(abs(mc["mean"] - rs["mean"]), 4 * rs["sigma"] / math.sqrt(n))
        self.assertLess(abs(mc["sigma"] / rs["sigma"] - 1), 4 / math.sqrt(2 * n))
        p = AN.capability(rs["mean"], rs["sigma"], lsl, usl)["out_of_spec"]
        self.assertLess(abs(mc["out_of_spec"] - p), 4 * mc["out_of_spec_se"])
        self.assertAlmostEqual(mc["q99865"], rs["mean"] + 3 * rs["sigma"], delta=0.03 * rs["sigma"] * 3)
        again = AN.monte_carlo(1.0, cs, samples=400_000, seed=7, lsl=lsl, usl=usl)
        self.assertEqual(again["mean"], mc["mean"])                       # seeded: it repeats exactly
        self.assertNotEqual(AN.monte_carlo(1.0, cs, samples=400_000, seed=8)["mean"], mc["mean"])


class Rows(unittest.TestCase):
    """A stack of dimensions the person gives, no design: the head-to-head housing pocket (spacer, bearing, plate in a
    pocket), which was done by hand because the tool only worked through a design's assembly."""
    ROWS = [{"name": "Pocket depth", "nominal": 22.30, "tol": 0.08, "sign": 1},
            {"name": "Spacer", "nominal": 12.00, "tol": 0.05, "sign": -1},
            {"name": "Bearing", "nominal": 7.00, "tol": "+0/-0.12", "sign": -1},
            {"name": "Retaining plate", "nominal": 3.00, "plus": 0.10, "minus": 0.10, "sign": "-"}]

    def test_by_hand(self):
        from form.stack import rows
        r = rows.stack_rows(self.ROWS, [0.05, 0.45])
        self.assertAlmostEqual(r["gap"]["nominal"], 0.30, 9)
        wc = r["worst_case"]
        self.assertAlmostEqual(wc["mean"], 0.36, 9)                         # the bearing's −0.12/0 shifts it up 0.06
        self.assertAlmostEqual(wc["min"], 0.36 - 0.29, 9)                   # 0.08 + 0.05 + 0.06 + 0.10
        self.assertAlmostEqual(wc["max"], 0.65, 9)
        sig = math.sqrt((0.08 / 3) ** 2 + (0.05 / 3) ** 2 + (0.06 / 3) ** 2 + (0.10 / 3) ** 2)
        self.assertAlmostEqual(r["rss"]["sigma"], sig, 9)
        self.assertLess(abs(r["monte_carlo"]["out_of_spec"] - r["capability"]["out_of_spec"]),
                        4 * r["monte_carlo"]["out_of_spec_se"])
        self.assertFalse(r["can_go_negative"]["worst_case"])
        f = r["fix"]
        self.assertFalse(f["feasible_by_centring"])
        self.assertAlmostEqual(f["tolerance_to_remove"], 0.58 - 0.40, 9)
        self.assertAlmostEqual(f["centre_shift"], 0.25 - 0.36, 9)
        plate = next(o for o in f["options"] if o.get("label") == "Retaining plate")
        self.assertAlmostEqual(plate["tol_needed"], 0.10 - 0.09, 9)
        # the fix holds: the plate at ±0.01 and the pocket 0.11 shallower keep the worst case in 0.05 to 0.45
        fixed = [dict(x) for x in self.ROWS]
        fixed[0]["nominal"] += f["centre_shift"]
        fixed[3] = {"name": "Retaining plate", "nominal": 3.0, "tol": plate["tol_needed"], "sign": -1}
        w2 = rows.stack_rows(fixed, [0.05, 0.45])["worst_case"]
        self.assertGreaterEqual(w2["min"], 0.05 - 1e-9)
        self.assertLessEqual(w2["max"], 0.45 + 1e-9)

    def test_files_and_the_tool(self):
        from form.stack import tools
        st = Studio(config.load())
        try:
            r = tools.call(st, "", rows=self.ROWS, spec=[0.05, 0.45], samples=20000, name="Housing pocket")
            for k in ("report", "csv", "histogram", "input"):
                self.assertTrue(Path(r["files"][k]).is_file(), k)
            text = Path(r["files"]["report"]).read_text(encoding="utf-8")
            self.assertIn("Worst case | 0.3600 | 0.0700 | 0.6500", text)
            self.assertIn("Keeping the gap in specification", text)
            with self.assertRaises(StudioError):
                tools.call(st, "", rows=self.ROWS, tolerances={"x": 0.1})
            with self.assertRaises(StudioError):
                tools.call(st, "", rows=[{"name": "x", "nominal": 1, "tol": 0.1, "sign": 2}])
            with self.assertRaises(StudioError):
                tools.call(st, "")
        finally:
            st.kernel.stop()


class Sources(unittest.TestCase):
    def test_precedence_and_labels(self):
        ctx = {"tolerances": {}, "drawing": {}, "provenance": {}, "purpose": "print", "calibration": {"source": "assumed"}}
        t = stack.tolerance_of("w", "p", 12.0, "mm", None, ctx)
        self.assertEqual((t["lower"], t["upper"], t["dist"], t["evidence"]), (-0.2, 0.2, "uniform", "assumed"))
        self.assertIn("FDM", t["rule"])
        ctx["calibration"] = {"source": "calibrated", "sigma": 0.04, "n": 6, "profile": "X"}
        t = stack.tolerance_of("w", "p", 12.0, "mm", None, ctx)
        self.assertAlmostEqual(t["upper"], 0.12)
        self.assertEqual((t["evidence"], t["dist"]), ("calibrated", "normal"))
        ctx["provenance"] = {"w": {"source": "measured", "sigma": 0.03, "instrument": "calipers"}}
        t = stack.tolerance_of("w", "p", 12.0, "mm", None, ctx)
        self.assertEqual((t["evidence"], t["upper"]), ("measured", 0.09))
        ctx["drawing"] = {"fits": [{"class": "g6", "at": {"param": "w"}}]}
        t = stack.tolerance_of("w", "p", 12.0, "mm", None, ctx)
        self.assertAlmostEqual(t["upper"], -0.006)                       # g6 at 12 mm: -6 / -17 µm (ISO 286-2)
        self.assertAlmostEqual(t["lower"], -0.017)
        ctx["tolerances"] = {"p:w": [-0.01, 0.03]}
        t = stack.tolerance_of("w", "p", 12.0, "mm", None, ctx)
        self.assertEqual((t["lower"], t["upper"], t["source"]), (-0.01, 0.03, "given in the request"))
        model = {"tolerances": {}, "drawing": {}, "provenance": {}, "purpose": "model"}
        t = stack.tolerance_of("w", "p", 12.0, "mm", None, model)
        self.assertEqual((t["upper"], t["evidence"], t["dist"]), (0.2, "assumed", "uniform"))   # ISO 2768-m, 6-30 mm
        model["drawing"] = {"general": "f"}
        t = stack.tolerance_of("w", "p", 12.0, "mm", None, model)
        self.assertEqual((t["upper"], t["evidence"], t["dist"]), (0.1, "specified", "normal"))


class Assembled(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())
        p = cls.st.create_design("Box lid screw", BOX_LID_SCREW, purpose="model")
        cls.bls = cls.st.load(p["id"])
        p = cls.st.create_design("Ramp", RAMP, purpose="model")
        cls.ramp = cls.st.load(p["id"])

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_loop_found_in_box_lid_screw(self):
        r = stack.compute(self.st, self.bls, a=TIP, b=FLOOR, tolerances=HAND, samples=20000)
        self.assertEqual(r["loop"]["chain"], ["screw", "lid", "box"])
        self.assertAlmostEqual(r["gap"]["nominal"], 3 + 12 - 12, places=9)
        self.assertLess(abs(r["gap"]["closure"]), 1e-9)
        self.assertEqual([round(x["length"], 9) for x in r["loop"]["links"]], [-12, 3, 12])
        self.assertEqual([x["kind"] for x in r["loop"]["interfaces"]], ["seat", "seat"])
        thread = next(m for m in r["loop"]["mates"] if m["kind"] == "thread")
        self.assertFalse(thread["edge"])                       # a thread along the gap holds nothing along it
        sens = {c["id"]: c["sensitivity"] for c in r["contributors"]}
        self.assertEqual(set(sens), {"screw:screw_l", "lid:lid_t", "box:hole_depth"})
        for k, want in (("screw:screw_l", -1), ("lid:lid_t", 1), ("box:hole_depth", 1)):
            self.assertAlmostEqual(sens[k], want, places=6)
        self.assertIn("box_h", r["not_moving"])                # the box's height places the lid, but sets no link
        wc = r["worst_case"]
        self.assertAlmostEqual(wc["min"], 3 - 0.45, places=6)
        self.assertAlmostEqual(r["rss"]["sigma"], math.sqrt(sum((t / 3) ** 2 for t in HAND.values())), places=6)
        self.assertEqual(r["suggestions"][0]["id"], "screw:screw_l")
        self.assertAlmostEqual(sum(x["percent"] for x in r["chart"]), 100, places=1)
        roles = {f["role"] for f in r["draw"]["faces"]}
        self.assertEqual(roles, {"gap_a", "gap_b", "interface"})
        self.assertTrue(all(f["model_face"] >= 0 for f in r["draw"]["faces"]))
        self.assertEqual([s["kind"] for s in r["draw"]["segments"]][-1], "gap")

    def test_drawing_tolerances_and_gdt(self):
        from form import drawing
        drawing.set_spec(self.st, self.bls["id"], {"general": "f", "fits": [{"class": "js11", "at": {"param": "screw_l"}}],
                                                   "gdt": [{"type": "profile_surface", "value": 0.2,
                                                            "at": {"feature": "hole", "normal": [0, 0, 1]}}]}, replace=True)
        try:
            r = stack.compute(self.st, self.st.load(self.bls["id"]), a=TIP, b=FLOOR, samples=20000)
        finally:
            drawing.set_spec(self.st, self.bls["id"], {}, replace=True)
        by = {c["id"]: c for c in r["contributors"]}
        self.assertAlmostEqual(by["screw:screw_l"]["upper"], 0.055)                # IT11 at 10-18 mm = 110 µm
        self.assertIn("ISO 286", by["screw:screw_l"]["source"])
        self.assertEqual((by["lid:lid_t"]["upper"], by["lid:lid_t"]["evidence"]), (0.05, "specified"))   # 2768-f, 0.5-3
        self.assertEqual(by["box:hole_depth"]["upper"], 0.1)                        # 2768-f, 6-30
        g = next(c for c in r["contributors"] if c["kind"] == "gdt")
        self.assertEqual((g["lower"], g["upper"], g["sensitivity"]), (-0.1, 0.1, 1.0))

    def test_thermal_against_hand(self):
        pid = self.bls["id"]
        for part, mat in (("box", "AL-6061"), ("lid", "AL-6061"), ("screw", "STAINLESS")):
            materials.set_appearance(self.st, pid, part, "keep", mat)
        try:
            p = self.st.load(pid)
            r = stack.compute(self.st, p, a=TIP, b=FLOOR, tolerances=HAND, t_min=-20, t_max=80, samples=20000)
            a_al, a_ss = ml.prop("AL-6061", "cte")["value"], ml.prop("STAINLESS", "cte")["value"]
            per_k = 12 * a_al + 3 * a_al - 12 * a_ss                  # box link + lid link - screw link
            th = r["thermal"]
            self.assertAlmostEqual(th["per_kelvin"], per_k, places=12)
            hot = next(x for x in th["at"] if x["t"] == 80)
            self.assertAlmostEqual(hot["shift"], 60 * per_k, places=12)
            self.assertAlmostEqual(hot["nominal"], 3 + 60 * per_k, places=9)
            cold = next(x for x in th["at"] if x["t"] == -20)
            self.assertAlmostEqual(cold["shift"], -40 * per_k, places=12)
            self.assertEqual(th["alpha"]["screw"]["evidence"], "specified")
            # a part with no sourced expansion leaves the result out and says what to give
            materials.set_appearance(self.st, pid, "lid", "keep", "PLA")
            r = stack.compute(self.st, self.st.load(pid), a=TIP, b=FLOOR, tolerances=HAND, t_min=-20, t_max=80, samples=20000)
            self.assertNotIn("at", r["thermal"])
            self.assertTrue(any("alpha" in w for w in r["thermal"]["not_computed"]))
            r = stack.compute(self.st, self.st.load(pid), a=TIP, b=FLOOR, tolerances=HAND, t_min=20, t_max=80,
                              alpha={"lid": 1e-4}, samples=20000)
            self.assertAlmostEqual(next(x for x in r["thermal"]["at"] if x["t"] == 80)["shift"],
                                   60 * (12 * a_al + 3 * 1e-4 - 12 * a_ss), places=12)
        finally:
            for part in ("box", "lid", "screw"):
                materials.set_appearance(self.st, pid, part, "keep", None)

    def test_angle_by_finite_differences(self):
        # A: the ramp's sloped top, as built (x = 15 on the slope); B: the cover's underside, as built
        z = 5 + 15 * math.tan(math.radians(10))
        r = stack.compute(self.st, self.ramp, a={"at": [15, 70, z]}, b={"at": [10, 135, 0], "part": "cover"},
                          direction=[0, 0, 1], tolerances={"theta": 0.5, "ramp_h": 0.1, "post_h": 0.1, "ramp_w": 0.2},
                          samples=20000)
        W, th = 30.0, math.radians(10)
        self.assertEqual(r["loop"]["chain"], ["ramp", "base", "cover"])
        self.assertAlmostEqual(r["gap"]["nominal"], 20 - 5 - W * math.tan(th), places=9)
        by = {c["id"]: c["sensitivity"] for c in r["contributors"]}
        self.assertAlmostEqual(by["ramp:theta"], -W / math.cos(th) ** 2 * math.pi / 180, places=6)     # mm per degree
        self.assertAlmostEqual(by["ramp:ramp_w"], -math.tan(th), places=6)
        self.assertAlmostEqual(by["ramp:ramp_h"], -1, places=6)
        self.assertAlmostEqual(by["base:post_h"], 1, places=6)
        self.assertNotIn("base:plate_t", by)                   # the plate seats both: it cancels in the loop

    def test_radial_fit_floats_across_the_gap(self):
        pid = self.st.create_design("Pin", PIN, purpose="model")["id"]
        r = stack.compute(self.st, self.st.load(pid), a={"at": [25, 60, 9.5], "part": "pin"}, b={"at": [50, 15, 8]},
                          tolerances={"hole_x": 0.05, "wall_x": 0.05, "cap_w": 0.1}, samples=20000)
        self.assertEqual(r["loop"]["chain"], ["pin", "plate"])
        self.assertEqual(r["gap"]["direction"], [1.0, 0.0, 0.0])
        self.assertAlmostEqual(r["gap"]["nominal"], 50 - 20 - 5, places=9)
        it = r["loop"]["interfaces"][0]
        self.assertEqual(it["kind"], "fit")
        self.assertAlmostEqual(it["float"], 0.1, places=9)
        by = {c["id"]: c for c in r["contributors"]}
        f = by["float:pin/plate"]
        self.assertEqual((f["dist"], f["evidence"]), ("uniform", "computed"))
        self.assertAlmostEqual(f["upper"], 0.1, places=9)
        self.assertAlmostEqual(by["plate:hole_x"]["sensitivity"], -1, places=6)
        self.assertAlmostEqual(by["plate:wall_x"]["sensitivity"], 1, places=6)
        self.assertAlmostEqual(by["pin:cap_w"]["sensitivity"], -0.5, places=6)
        self.assertNotIn("plate:hole_d", by)                   # the bore's size moves the float, not the axis
        self.assertAlmostEqual(r["worst_case"]["min"], 25 - (0.05 + 0.05 + 0.05 + 0.1), places=6)

    def test_kept_stack_and_bench(self):
        from form import studies
        from form.stack import tools
        pid = self.st.create_design("Kept stack", BOX_LID_SCREW, purpose="model")["id"]
        self.assertEqual(studies.show(self.st, self.st.load(pid), "stack")["state"], "never")
        r = tools.call(self.st, pid, a=TIP, b=FLOOR, save=True, name="Tip to floor", tolerances=HAND, samples=20000)
        sid = r["saved"]
        e = studies.show(self.st, self.st.load(pid), "stack")
        self.assertEqual(e["state"], "current")
        self.assertIn("Tip to floor", e["headline"])
        self.assertEqual(tools.read(self.st, pid, sid)["state"], "current")
        p = self.st.load(pid)
        self.st.commit(p, {"lid_t": 3.2}, expect_head=p["head"])
        self.assertEqual(studies.show(self.st, self.st.load(pid), "stack")["state"], "stale")
        r2 = tools.call(self.st, pid, stack=sid)
        self.assertAlmostEqual(r2["gap"]["nominal"], 3.2, places=9)
        self.assertEqual(studies.show(self.st, self.st.load(pid), "stack")["state"], "current")

    def test_errors_say_what_to_do(self):
        from form.stack import tools
        with self.assertRaises(StudioError) as e:
            tools.call(self.st, self.bls["id"], a=TIP)
        self.assertIn("two faces", str(e.exception))
        with self.assertRaises(StackErrorOrStudio):
            stack.compute(self.st, self.bls, a={"at": [500, 500, 500]}, b=FLOOR, samples=20000)


StackErrorOrStudio = (stack.StackError, StudioError)


class ShortRebuilds(unittest.TestCase):
    """A stack's nudges rebuild the design only up to the last feature that makes a part on the loop. A real session
    timed out twice on a gearbox (shaft, bearing, housing: every nudge rebuilt three gears and four screws, a minute
    each). Here a slow gear pair comes after the shaft: the short rebuilds give exactly the full rebuilds' answer, in a
    fraction of their time (measured against each other in this process, so any machine)."""
    A, B = {"at": [60, 0, 20], "part": "shaft"}, {"at": [0, 10, 8], "part": "plate"}
    STEPS = {"plate_t": 0.1, "seat_depth": 0.1, "shaft_l": 0.1, "gear_t": 0.1}

    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())
        p = cls.st.load(cls.st.create_design("Shaft and gear", SHAFT_GEAR, purpose="model")["id"])
        cls.p, cls.r = p, cls.st.rev(p)
        cls.gk, cls.rid = cls.st.keys(p)["geometry"], cls.st.rid(p)

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def loop(self, budget_s=1e9, full=False, params=None):
        import time
        from form.stack import kernel as sk
        keep = sk._truncation
        if full:
            sk._truncation = lambda *a, **k: None
        try:
            t = time.perf_counter()
            out = sk.op_stack_loop(self.gk, self.rid, self.r["values"], self.A, self.B, [0, 0, 1],
                                   params or self.STEPS, budget_s=budget_s)
            return out, time.perf_counter() - t
        finally:
            sk._truncation = keep

    def test_short_rebuilds_give_the_full_answer_faster(self):
        full, t_full = self.loop(full=True)
        short, t_short = self.loop()
        self.assertEqual(short["rebuild"]["upto"], "shaft")
        self.assertEqual(short["rebuild"]["left_out"], ["gears"])
        self.assertIn("proven", short["rebuild"])
        self.assertNotIn("rebuild", full)
        self.assertEqual(short["chain"], ["shaft", "plate"])
        self.assertAlmostEqual(short["gap"], 3 - 20, places=9)
        self.assertEqual(set(short["sensitivity"]), set(full["sensitivity"]))
        for k, row in full["sensitivity"].items():
            for part, s in row["by_part"].items():
                self.assertAlmostEqual(short["sensitivity"][k]["by_part"][part], s, places=9)
        self.assertAlmostEqual(short["sensitivity"]["shaft_l"]["by_part"]["shaft"], -1, places=6)
        self.assertAlmostEqual(short["sensitivity"]["seat_depth"]["by_part"]["plate"], 1, places=6)
        self.assertLess(t_short, 0.5 * t_full, f"short {t_short:.1f} s, full {t_full:.1f} s")

    def test_a_budget_stops_before_a_rebuild_that_would_not_fit(self):
        out, _took = self.loop(budget_s=0.5, full=True)
        done = set(out["sensitivity"])
        self.assertEqual(len(done), 1)                      # the first parameter, before any rebuild was timed
        for k in set(self.STEPS) - done:
            self.assertIn("time budget reached", out["skipped"][k])
            self.assertIn("each rebuild takes about", out["skipped"][k])

    def test_it_says_where_it_is(self):
        from form import kernel
        seen = []
        old, every = kernel.PROGRESS, kernel.REPORT_EVERY_S
        kernel.PROGRESS, kernel.REPORT_EVERY_S = seen.append, 0.0
        try:
            self.loop(params={"shaft_l": 0.1})
        finally:
            kernel.PROGRESS, kernel.REPORT_EVERY_S = old, every
        texts = [e["text"] for e in seen if e.get("kind") == "op_progress"]
        self.assertIn("Finding the loop", texts)
        self.assertTrue(any(t.startswith("Rebuilding with shaft_l +0.1: rebuild 1 of 2") for t in texts), texts)

    def test_through_the_worker(self):
        r = stack.compute(self.st, self.p, a=self.A, b=self.B, direction=[0, 0, 1], samples=20000)
        self.assertEqual(r["rebuild"]["upto"], "shaft")
        sens = {c["id"]: c["sensitivity"] for c in r["contributors"]}
        self.assertAlmostEqual(sens["shaft:shaft_l"], -1, places=6)
        self.assertAlmostEqual(sens["plate:seat_depth"], 1, places=6)
        self.assertIn("gear_t", r["not_moving"])

    def test_the_limit_is_sized_from_the_build_and_says_so(self):
        t, why = stack.stack_limit(66.0, 120.0)
        self.assertAlmostEqual(t, 66 + 132 + 90)            # a build, then two 66 s rebuilds overrun a 120 s budget
        self.assertIn("66 s to build", why)
        t2, _ = stack.stack_limit(5.0, 120.0)
        self.assertAlmostEqual(t2, 5 + 120 + 90)
        seen = {}
        real = self.st.kernel.call
        self.st.kernel.call = lambda op, timeout=60, **kw: seen.update(kw, timeout=timeout) or {}
        try:
            self.st._k("ping", timeout=42.0, p=self.p)
            self.assertEqual(seen["_why"], "the fixed limit of this operation")    # not "sized from the build time"
            self.st._k("ping", p=self.p)
            self.assertNotEqual(seen["_why"], "the fixed limit of this operation")
        finally:
            self.st.kernel.call = real


class ShortCache(unittest.TestCase):
    """The short rebuild's attribution was cached by hash(solid), the address of its shape: a solid freed and another
    built at the same address was answered with the first one's face owners. A hit now needs the same solid."""

    def test_a_hash_alone_is_not_a_hit(self):
        from build123d import Box
        from form.stack import kernel as K
        a, b = Box(1, 1, 1), Box(2, 2, 2)
        saved = dict(K._SHORT)
        try:
            K._SHORT.clear()
            K._SHORT[hash(b)] = (a, "a's owners")          # another solid under b's hash: what an address reuse gives
            self.assertIsNone(K._short_get(b))
            K._SHORT[hash(b)] = (b, "b's owners")
            self.assertEqual(K._short_get(b), "b's owners")
            self.assertIsNone(K._short_get(Box(3, 3, 3)))
        finally:
            K._SHORT.clear()
            K._SHORT.update(saved)


if __name__ == "__main__":
    unittest.main()
