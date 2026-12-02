"""Assembly drawings (form/drawing/assembly.py) and the scale search (form/drawing/sheet.py choose_scale).

Regression: drawing.make laid the planetary gearbox (116 x 116 x 140 mm, 25 solids) out at 1:500 with collapsed
views. Root cause: the plan carried every diameter, radius and hole location of every part (88 dimensions); the
dimension tiers take the same sheet room at any scale (24 tiers above the front view, 197 mm), so no scale passed
the fit check until the views were a few millimetres big, and the search, finding no scale that fit, kept the
first arrangement that did not raise, the smallest. Now the views alone fix the scale, the search goes at most one
ISO 5455 step below it, and the least important dimensions are left out and reported."""
import shutil
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("FORM_DATA", tempfile.mkdtemp(prefix="form-asmdraw-"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _gearbox_like():
    """A housing with a flange and eight holes, stacked rings of many diameters, a shaft and three equal pins."""
    from build123d import Cylinder, Pos
    parts = []
    base = Cylinder(58, 10)
    for k in range(8):
        import math
        a = math.radians(45 * k)
        base -= Pos(50 * math.cos(a), 50 * math.sin(a), 0) * Cylinder(2.75, 10)
    base -= Cylinder(8, 10)
    parts.append(("flange", "Flange", "AL-6061", Pos(0, 0, 5) * base))
    z = 10
    for k, r in enumerate((44, 42.5, 41, 39.5, 38, 36.5, 35, 33.5)):
        ring = Cylinder(r, 9) - Cylinder(r - 6 - k * 0.7, 9)
        for j in range(4):                         # tapped holes in each ring face, a size per ring
            import math
            a = math.radians(90 * j + 10 * k)
            ring -= Pos((r - 3) * math.cos(a), (r - 3) * math.sin(a), 0) * Cylinder(1.0 + 0.15 * k, 9)
        parts.append((f"ring{k + 1}", f"Ring {k + 1}", "", Pos(0, 0, z + 4.5) * ring))
        z += 9
    parts.append(("shaft", "Shaft", "C45", Pos(0, 0, 70) * Cylinder(6, 140)))
    for k in range(3):
        import math
        a = math.radians(120 * k)
        parts.append((f"pin{k + 1}", f"Pin {k + 1}", "", Pos(20 * math.cos(a), 20 * math.sin(a), 20) * Cylinder(3, 16)))
    return parts


def _scale(sc):
    return tuple(sc)


class ScaleSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from build123d import Compound
        from form.drawing import views
        cls.parts = _gearbox_like()
        whole = Compound(children=[p[3] for p in cls.parts])
        cls.raw = {"views": {v: views.project(whole, v, hidden=(v != "iso")) for v in ("front", "top", "right", "iso")},
                   "sections": [], "measure": views.measure(whole)}

    def test_a_crowded_assembly_lands_at_1_1_or_1_2(self):
        from form import drawing
        out = drawing.make(self.raw, [], {}, {}, {"title": "Crowded"}, "A3", "first")
        self.assertIn(_scale(out["sheet"]["scale"]), ((1, 1), (1, 2)))
        rep = out["report"]
        self.assertEqual(rep["overlaps"], [])
        # what was left out is said, and the overall sizes are never among it
        for d in rep["dropped"]:
            self.assertFalse(d["id"].startswith("ext_"), d)
            self.assertIn("left out", d["why"])

    def test_importance_keeps_parameters_and_overall_sizes_first(self):
        from form.drawing import sheet
        plan = [{"id": "r_z_1_out", "kind": "radius", "value": 1}, {"id": "loc_a", "kind": "location", "value": 5},
                {"id": "ext_x", "kind": "linear", "value": 9, "overall": True},
                {"id": "d_z_3", "kind": "diameter", "value": 3, "param": "hole_d"}]
        self.assertEqual([x["id"] for x in sorted(plan, key=sheet.importance)], ["d_z_3", "ext_x", "loc_a", "r_z_1_out"])


class AssemblySheets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from form.drawing import assembly as A
        cls.parts = _gearbox_like()
        cls.raw = A.collect([{"id": i, "label": lab, "material": m, "shape": s} for i, lab, m, s in cls.parts])
        cls.made = A.make_sheets(cls.raw, {"title": "Test box", "number": "TB-1"}, "A3", "first")

    def test_assembly_sheet_scale(self):
        self.assertIn(_scale(self.made["sheets"][0]["scale"]), ((1, 1), (1, 2)))

    def test_bom_matches_the_parts(self):
        bom = self.made["bom"]
        self.assertEqual(sum(r["qty"] for r in bom), len(self.parts))
        names = {r["name"]: r for r in bom}
        self.assertEqual(names["Pin"]["qty"], 3)
        self.assertEqual(sorted(names["Pin"]["parts"]), ["pin1", "pin2", "pin3"])
        from form.drawing import assembly as A
        self.assertEqual(names["Shaft"]["material"], A.material_label("C45"))           # as the library names it
        self.assertEqual(names["Flange"]["material"], A.material_label("AL-6061"))
        self.assertEqual(names["Flange"]["material"], "Aluminium 6061-T6")
        self.assertEqual([r["item"] for r in bom], list(range(1, len(bom) + 1)))
        table = next(g for g in self.made["sheets"][0]["scene"]["children"] if g.get("role") == "parts_list")
        self.assertEqual([r["item"] for r in table["meta"]["rows"]], [r["item"] for r in bom])

    def test_rings_of_different_size_are_separate_items(self):
        ring_items = [r for r in self.made["bom"] if r["name"].startswith("Ring")]
        self.assertEqual(len(ring_items), 8)
        self.assertTrue(all(r["qty"] == 1 for r in ring_items))

    def test_every_item_has_one_balloon_on_one_of_its_parts(self):
        sc = self.made["sheets"][0]["scene"]
        balloons = [g for g in sc["children"] if g.get("role") == "balloon"]
        bom = {r["item"]: r for r in self.made["bom"]}
        self.assertEqual(sorted(g["meta"]["item"] for g in balloons), sorted(bom))
        for g in balloons:
            self.assertIn(g["meta"]["part"], bom[g["meta"]["item"]]["parts"])
            txt = [c for c in g["children"] if c["kind"] == "text"][0]
            self.assertEqual(txt["s"], str(g["meta"]["item"]))
        boxes = [S_box(g) for g in balloons]
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                self.assertFalse(_overlap(boxes[i], boxes[j]), (i, j))

    def test_only_overall_and_interface_sizes_on_the_assembly(self):
        sc = self.made["sheets"][0]["scene"]
        from form.drawing import scene
        for g in scene.groups(sc, "dimension"):
            cid = g["meta"]["candidate"]
            self.assertTrue(cid.startswith("ext_") or cid.startswith("d_"), cid)

    def test_one_dimensioned_sheet_per_item(self):
        sheets = self.made["sheets"]
        self.assertEqual(len(sheets), 1 + len(self.made["bom"]))
        self.assertEqual(sorted(s["item"] for s in sheets[1:]), [r["item"] for r in self.made["bom"]])
        for s in sheets[1:]:
            from form.drawing import scene
            self.assertTrue(scene.groups(s["scene"], "dimension"), s["name"])
            self.assertEqual(s["scene"]["children"][1]["meta"]["fields"]["sheet"], f"{s['n']}/{len(sheets)}")

    def test_files_per_sheet(self):
        from form.drawing import assembly as A
        out = Path(tempfile.mkdtemp(prefix="asm-files-"))
        self.addCleanup(shutil.rmtree, out, True)
        files = A.write(self.made, out, "tb", ("svg",))
        self.assertEqual(len(files["sheets"]), len(self.made["sheets"]))
        for f in files["sheets"]:
            self.assertTrue(Path(f["svg"]).read_text(encoding="utf-8").startswith("<svg"))


def S_box(g):
    c = [x for x in g["children"] if x["kind"] == "circle"][0]
    return [c["c"][0] - c["r"], c["c"][1] - c["r"], c["c"][0] + c["r"], c["c"][1] + c["r"]]


def _overlap(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


if __name__ == "__main__":
    unittest.main()
