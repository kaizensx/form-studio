"""The entry checks of form/argcheck/other.py: every legitimate call a tool's description shows passes, and a key, a
choice or a list element the tool does not read is refused naming it and what is accepted. The checks run without a
project (form.argcheck.run), as the MCP entry runs them."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import argcheck  # noqa: E402
from form.studio import StudioError  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class Base(unittest.TestCase):
    def ok(self, tool, **args):
        argcheck.run(tool, args)

    def refused(self, tool, *names, **args):
        with self.assertRaises(StudioError) as cm:
            argcheck.run(tool, args)
        text = str(cm.exception) + " " + cm.exception.hint
        for n in names:
            self.assertIn(n, text)
        return text


class Lighter(Base):
    def test_settings(self):
        self.ok("apply_lighter", project="p", settings={"infill": 10.0, "walls": 2})
        self.ok("apply_lighter", project="p", changes={"wall": 1.6})        # parameter names: checked by commit
        self.refused("apply_lighter", "infil", "infill", "walls", project="p", settings={"infil": 10.0})

    def test_lighten_still_names_these_settings(self):
        from form.argcheck.other import LIGHTER_SETTINGS
        src = (ROOT / "form" / "lighten.py").read_text(encoding="utf-8")
        named = re.findall(r'for k in \(("[a-z_]+"(?:, "[a-z_]+")*)\)', src)
        self.assertIn(", ".join(f'"{k}"' for k in LIGHTER_SETTINGS), named,
                      "form/lighten.py no longer reads exactly these print settings: update LIGHTER_SETTINGS")
        for k in LIGHTER_SETTINGS:
            self.assertIn(f'{{"{k}": ', src)


class PhysicalResult(Base):
    def test_widths(self):
        self.ok("record_physical_result", project="p", kind="widths",
                widths=[{"nominal": 5.0, "measured": 5.12}, {"nominal": 10, "measured": 9.95}])
        self.refused("record_physical_result", "measurd", "measured", project="p", kind="widths",
                     widths=[{"nominal": 5.0, "measurd": 5.1}])
        self.refused("record_physical_result", "missing", project="p", kind="widths", widths=[{"nominal": 5.0}])
        self.refused("record_physical_result", "'5.1'", project="p", kind="widths", widths=["5.1"])

    def test_calibration_reads_the_same_keys(self):
        import tempfile
        from form import fit
        with tempfile.TemporaryDirectory() as d:
            cal = fit.Calibration(Path(d) / "c.json")
            self.assertEqual(cal.add("p", [{"nominal": 5, "measured": 5.1}], "part")["pairs"],
                             [{"nominal": 5.0, "measured": 5.1}])
            with self.assertRaises(StudioError) as cm:
                cal.add("p", [{"nominal": 5, "measured": 5.1, "zz": 1}], "part")
            self.assertIn("zz", str(cm.exception))


class Reference(Base):
    def test_levels(self):
        self.ok("analyze_reference", project="p", reference="part.stl", levels={"z": [3.2, 6.5], "y": [-40]})
        self.refused("analyze_reference", "'w'", "x, y, z", project="p", reference="r", levels={"w": [1]})


class PartDesign(Base):
    def test_states(self):
        self.ok("freecad_partdesign", project="p", edit={"width": 40},
                states=[{"file": "edited.FCStd", "values": {"width": 40}}])
        self.refused("freecad_partdesign", "value", "file, values", project="p",
                     states=[{"file": "e.FCStd", "value": {"w": 1}}])
        self.refused("freecad_partdesign", "'e.FCStd'", project="p", states=["e.FCStd"])


class Selection(Base):
    def test_items(self):
        for tool in ("analyze_selection", "annotate"):
            self.ok(tool, project="p", items=[{"kind": "point", "at": [1, 2, 3]}, {"kind": "face", "at": [0, 0, 1]},
                                              {"at": [1, 1, 1], "part": "lid"},
                                              {"kind": "region", "points": [[0, 0, 0], [1, 0, 0]], "radius": 2,
                                               "mode": "lasso"}])
            self.refused(tool, "points", project="p", items=[{"kind": "edge", "at": [0, 0, 0], "points": []}])
            self.refused(tool, "vertex", "point", project="p", items=[{"kind": "vertex", "at": [0, 0, 0]}])
            self.refused(tool, "paint", "brush", project="p", items=[{"kind": "region", "points": [[0, 0, 0]],
                                                                       "mode": "paint"}])
            self.refused(tool, "'face'", project="p", items=["face"])

    def test_listed_annotation_items_pass_again(self):
        from form import selection
        items = selection.clean_items([{"kind": "region", "points": [[0, 0, 0]], "radius": 3},
                                       {"kind": "edge", "at": [1, 2, 3]}])
        self.ok("analyze_selection", project="p", items=items)


class Measurement(Base):
    def test_diagram(self):
        self.ok("ask_measurement", project="p", param="w", question="?", diagram={"shape": "box", "axis": "x"})
        self.ok("ask_measurement", project="p", param="w", question="?", diagram={"shape": "hole"})
        self.refused("ask_measurement", "side", "axis, shape", project="p", param="w", question="?",
                     diagram={"shape": "box", "side": "x"})
        self.refused("ask_measurement", "cone", "cylinder", project="p", param="w", question="?",
                     diagram={"shape": "cone"})

    def test_card_reads_the_same_keys(self):
        from form import ask
        q = ask.measure_question("How wide?", "p", "w", diagram={"shape": "gap", "axis": "d"})
        self.assertEqual(q["diagram"], {"shape": "gap", "axis": "d"})
        with self.assertRaises(ask.AskError):
            ask.measure_question("How wide?", "p", "w", diagram={"shape": "gap", "zz": 1})


class Concepts(Base):
    def test_concepts(self):
        c = {"title": "Clip", "rationale": "snaps on", "source": "x", "language": "python", "values": None,
             "material": "PETG"}
        self.ok("propose_concepts", name="Hook", concepts=[c, {"title": "B", "source": "y"}])
        self.refused("propose_concepts", "code", "source", name="Hook", concepts=[{"title": "A", "code": "x"}])
        self.refused("propose_concepts", "'A'", name="Hook", concepts=["A"])


class BlenderAndGame(Base):
    def test_model_mesh_ops(self):
        self.ok("model_mesh", project="p", expect_head=1,
                ops=[{"op": "cage_new", "primitive": "cube", "size": [40, 30, 20]}])
        self.refused("model_mesh", "'cage_new'", project="p", expect_head=1, ops=["cage_new"])

    def test_game_budgets(self):
        self.ok("game_asset", project="p", budgets=[12000, 6000, 2500, 800])
        self.ok("game_asset", project="p", budgets=[5000])
        self.refused("game_asset", "'lots'", project="p", budgets=["lots"])
        self.refused("game_asset", "LOD1", project="p", budgets=[1000, 2000])


class Calculate(Base):
    def test_inputs(self):
        self.ok("calculate")
        self.ok("calculate", calculator="snapfit",
                inputs={"material": "PETG", "length": 15, "width": 6, "undercut": 1.0, "mu": 0.3})
        self.ok("calculate", calculator="spring", inputs={})
        self.refused("calculate", "lenght", "length", calculator="snapfit", inputs={"lenght": 15})
        self.refused("calculate", "length", "snapfit", inputs={"length": 15})
        self.refused("calculate", "boltz", calculator="boltz", inputs={"d": 5})


class Knowledge(Base):
    def test_source(self):
        self.ok("project_knowledge", project="p", action="add", source={"type": "person", "quote": "make it 40"})
        self.ok("project_knowledge", project="p", action="add", source={"type": "Link", "ref": "https://x", "page": 3})
        self.refused("project_knowledge", "url", "ref", project="p", source={"type": "link", "url": "https://x"})
        self.refused("project_knowledge", "email", "person", project="p", source={"type": "email"})


class Lithophane(Base):
    def test_values(self):
        self.ok("make_lithophane", image="/x.png", values={"width": 100, "min_t": 0.8, "max_t": 3, "invert": 1,
                                                          "frame": 1, "frame_t": 4})
        self.refused("make_lithophane", "thickness", "max_t", image="/x.png", values={"thickness": 2})


class Lattice(Base):
    def test_grading_region_material(self):
        for tool in ("lattice_properties", "lattice_fill"):
            extra = {"project": "p"} if tool == "lattice_fill" else {}
            self.ok(tool, kind="gyroid", grading={"mode": "distance", "from": "boundary", "over": 10,
                                                  "density": [0.4, 0.1]}, material="PA12", **extra)
            self.ok(tool, kind="octet", grading={"mode": "distance", "from": {"point": [0, 0, 0]}, "over": 5,
                                                 "density": [0.3, 0.1]}, **extra)
            self.ok(tool, kind="octet", grading={"mode": "distance", "from": {"plane": {"origin": [0, 0, 0],
                                                                                        "normal": [0, 0, 1]}},
                                                 "over": 5, "density": [0.3, 0.1]}, **extra)
            self.ok(tool, kind="gyroid", grading={"mode": "stress", "density": [0.1, 0.5], "exponent": 1},
                    material={"name": "resin", "E_MPa": 2000, "source": "datasheet"}, **extra)
            self.ok(tool, kind="gyroid", grading={"mode": "uniform"}, **extra)
            self.refused(tool, "radial", "distance", kind="gyroid", grading={"mode": "radial"}, **extra)
            self.refused(tool, "over", kind="gyroid", grading={"mode": "stress", "density": [0.1, 0.5], "over": 3},
                         **extra)
            self.refused(tool, "line", "plane", kind="gyroid", grading={"mode": "distance", "from": {"line": [0, 0]},
                                                                       "density": [0.3, 0.1], "over": 5}, **extra)
            self.refused(tool, "E", kind="gyroid", material={"E": 2000}, **extra)
        self.ok("lattice_fill", project="p", kind="gyroid", region={"min": [0, 0, 0], "max": [10, 10, 10]})
        self.refused("lattice_fill", "centre", "max, min", project="p", kind="gyroid",
                     region={"min": [0, 0, 0], "centre": [1, 1, 1]})
        self.refused("lattice_fill", "missing", project="p", kind="gyroid", region={"min": [0, 0, 0]})

    def test_normalise_reads_the_same_keys(self):
        from form import lattice
        s = lattice.normalise("gyroid", 8.0, density=None, grading={"mode": "distance", "from": "boundary",
                                                                     "over": 10, "density": [0.4, 0.1]},
                              region={"min": [0, 0, 0], "max": [10, 10, 10]})
        self.assertEqual(s["region"], {"min": [0.0, 0.0, 0.0], "max": [10.0, 10.0, 10.0]})
        with self.assertRaises(StudioError):
            lattice.normalise("gyroid", 8.0, density=0.2, region={"min": [0, 0, 0], "max": [1, 1, 1], "zz": 1})
        with self.assertRaises(StudioError):
            lattice.normalise("gyroid", 8.0, grading={"mode": "distance", "density": [0.4, 0.1], "zz": 1})


class Photos(Base):
    REFS = [{"kind": "card"}, {"kind": "card", "at": [100, 200]}, {"kind": "coin", "coin": "eur_1"},
            {"kind": "coin", "diameter_mm": 23.25, "tolerance_mm": 0.05}, {"at": [3, 4]},
            {"kind": "scale", "points": [[0, 0], [100, 0]], "length_mm": 50},
            {"kind": "ruler", "points": [[0, 0], [100, 0]], "length_mm": 50, "tolerance_mm": 0.5}]

    def test_reference(self):
        for r in self.REFS:
            self.ok("photo_profile", photo="/x.jpg", reference=r)
            self.ok("scan_check", action="flatbed", image="/x.png", reference=r)
            self.ok("photos_to_cad", photos=["/a.jpg"], reference=r)
        self.refused("photo_profile", "coin", "at, kind", photo="/x.jpg", reference={"kind": "card", "coin": "eur_1"})
        self.refused("photo_profile", "tape", "scale", photo="/x.jpg", reference={"kind": "tape"})
        self.refused("scan_check", "dpi", action="flatbed", image="/x.png", reference={"kind": "card", "dpi": 300})

    def test_photos_to_cad(self):
        self.ok("photos_to_cad", photos=["/a.jpg", "/b.jpg", "/c.jpg"], views=["front", "side", "top"],
                reference=[{"kind": "card"}, "none", {"kind": "none"}],
                dimension={"axis": "x", "mm": 40, "tolerance_mm": 0.1}, part_at=[[10, 20], None, [5.5, 6]])
        self.refused("photos_to_cad", "length", "mm", photos=["/a.jpg"], dimension={"axis": "x", "length": 40})
        self.refused("photos_to_cad", "'w'", "x", photos=["/a.jpg"], dimension={"axis": "w", "mm": 40})
        self.refused("photos_to_cad", "'card'", photos=["/a.jpg"], reference=["card"])
        self.refused("photos_to_cad", "at", photos=["/a.jpg"], reference=[{"kind": "none", "at": [1, 2]}])
        self.refused("photos_to_cad", "'left'", photos=["/a.jpg"], part_at=["left"])


if __name__ == "__main__":
    unittest.main()
