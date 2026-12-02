"""Assembly drawings, the second pass (form/drawing/assembly.py, form/drawing/dims.py):

- a parameter is bound to a size by geometry provenance, never by an equal number (the gearbox's Ø12 output shaft
  was bound to the planets' 12 mm face width t2);
- the parts list carries the assembly()'s part names, materials and bought-part designations (6201-2Z ISO 15,
  ISO 8734 5×20), equal bought parts with different names are one item, bought parts get no detail sheet;
- balloon leaders never cross;
- shafts, pins, keys and bolts the cutting plane runs along are drawn whole and unhatched (ISO 128-50);
- the studio path (the drawing_assembly kernel op) on the three showcase assemblies (tests/fixtures/assemblies, copies
  of the showcase designs), through the MCP drawing tool and the app's engine route.

Real kernel for the last class; temporary FORM_DATA."""
import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form.drawing import assembly as A  # noqa: E402
from form.drawing import dims, render, scene  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "assemblies"


class BindingByProvenance(unittest.TestCase):
    """t2 (planet face width 12, feature planets2) and shaft_d (output shaft Ø12, feature output_shaft)."""
    P = [{"key": "t2", "label": "Stage 2 face width", "unit": "mm", "feature": "planets2"},
         {"key": "shaft_d", "label": "Output shaft diameter", "unit": "mm", "feature": "output_shaft"}]
    V = {"t2": 12, "shaft_d": 12}

    def cands(self, planet_width=True, features=True):
        f = (lambda *x: list(x)) if features else (lambda *x: [])
        out = [{"id": "ext_z", "kind": "linear", "axis": "z", "value": 140.0, "features": [], "faces": [], "overall": True},
               {"id": "d_z_6_out", "kind": "diameter", "axis": "z", "value": 12.0, "features": f("output_shaft"),
                "faces": [7], "count": 1, "inner": False, "cyls": []}]
        if planet_width:
            out.append({"id": "lin_z_3_4", "kind": "linear", "axis": "z", "value": 12.0, "features": f("planets2"),
                        "faces": [2, 3], "overall": False})
        return out

    def rows(self, **kw):
        return {r["param"]: r for r in dims.bind(self.P, self.V, self.cands(**kw))}

    def test_each_parameter_takes_the_size_its_feature_made(self):
        b = self.rows()
        self.assertEqual(b["t2"]["candidate"], "lin_z_3_4")
        self.assertEqual(b["shaft_d"]["candidate"], "d_z_6_out")
        self.assertEqual(b["t2"]["provenance"], "feature")

    def test_an_equal_size_of_another_feature_is_never_taken(self):
        b = self.rows(planet_width=False)          # the output carrier's sheet: no planet on it
        self.assertNotIn("candidate", b["t2"])     # before: bound to Ø12 because the numbers were equal
        self.assertEqual(b["t2"]["status"], "no size of its own")
        self.assertIn("other features", b["t2"]["why"])
        self.assertEqual(b["shaft_d"]["candidate"], "d_z_6_out")

    def test_without_a_feature_record_an_ambiguous_value_stays_unbound(self):
        b = self.rows(features=False)
        self.assertEqual(b["t2"]["status"], "ambiguous")
        self.assertEqual(b["shaft_d"]["status"], "ambiguous")
        one = dims.bind([{"key": "h", "label": "Height", "unit": "mm", "feature": ""}], {"h": 140},
                        self.cands(features=False))
        self.assertEqual(one[0]["candidate"], "ext_z")             # one kind of size: by value, and it says so
        self.assertEqual(one[0]["provenance"], "value (no feature record)")

    def test_a_nudge_that_moves_nothing_unbinds(self):
        m = {"bbox": [0, 0, 0, 10, 10, 140], "planes": [], "cylinders": []}
        b = dims.bind(self.P[:1], self.V, self.cands(), {"t2": {"delta": 0.5, "measure": m}})
        self.assertNotIn("candidate", b[0])
        self.assertIn("nudging it moved none", b[0]["why"])


class Classify(unittest.TestCase):
    def test_bought_and_made(self):
        c = A.classify
        self.assertEqual(c("Bearing 6201-2Z")["designation"], "6201-2Z ISO 15")
        self.assertFalse(c("Bearing cap")["bought"])
        self.assertFalse(c("Bearing spacer")["bought"])
        self.assertEqual(c("Stage 1 dowel", feature_label="Dowels ISO 8734 5 x 20")["designation"], "ISO 8734 5×20")
        self.assertEqual(c("Parallel key 4 x 4 x 18")["designation"], "DIN 6885 4×4×18")
        self.assertEqual(c("O-ring 036")["designation"], "ISO 3601 036")
        self.assertEqual(c("Spindle collar DIN 705 8")["designation"], "DIN 705 8")
        self.assertEqual(c("Pan motor (NEMA 17)")["designation"], "NEMA 17 frame")
        self.assertFalse(c("Lead screw Tr16x4", material="STEEL-4140")["bought"])
        self.assertEqual(c("Lead screw Tr16x4", material="STEEL-4140")["family"], "shaft")
        self.assertFalse(c("Lead-screw nut", material="BRONZE")["bought"])
        self.assertFalse(c("Stage 2 planet", note="Put the planets on the dowels.")["bought"])   # notes are not read
        self.assertEqual(c("Anything", declared="ISO 4762 M3x8")["designation"], "ISO 4762 M3x8")
        self.assertEqual(c("Input pinion shaft")["family"], "shaft")
        self.assertEqual(c("Output carrier and shaft")["family"], "")

    def test_item_names(self):
        self.assertEqual(A.base_name(["Stage 1 planet 1", "Stage 1 planet 2"]), "Stage 1 planet")
        self.assertEqual(A.base_name(["Lower spindle bearing 608-2Z", "Left trunnion bearing 608-2Z"]), "Bearing 608-2Z")
        self.assertEqual(A.material_label("mild_steel"), "Mild steel")


def _p(pid, label, vol=100.0, size=(1, 2, 3), material="", feature_label=""):
    return {"id": pid, "label": label, "volume": vol, "size": list(size), "material": material,
            "feature_label": feature_label, "note": "", "standard": ""}


class PartsList(unittest.TestCase):
    def test_names_materials_and_standards(self):
        its = A.items([_p("ring2", "Output housing", 500, (40, 116, 116), "mild_steel"),
                       _p("b1", "Lower spindle bearing 608-2Z", 7, (7, 22, 22)),
                       _p("b2", "Left trunnion bearing 608-2Z", 7, (7, 22, 22)),
                       _p("pin1", "Stage 1 dowel 1", 3, (5, 5, 20), feature_label="Dowels ISO 8734 5 x 20"),
                       _p("pin2", "Stage 1 dowel 2", 3, (5, 5, 20), feature_label="Dowels ISO 8734 5 x 20"),
                       _p("s3", "Part 3", 9, (3, 3, 3), feature_label="Bearing spacer")])
        rows = {r["name"]: r for r in its}
        self.assertEqual(rows["Output housing"]["material"], "Mild steel")
        self.assertEqual((rows["Bearing 608-2Z"]["qty"], rows["Bearing 608-2Z"]["standard"]), (2, "608-2Z ISO 15"))
        self.assertEqual((rows["Stage 1 dowel"]["qty"], rows["Stage 1 dowel"]["standard"]), (2, "ISO 8734 5×20"))
        self.assertIn("Bearing spacer", rows)                       # a generic "Part 3": the feature's name
        self.assertFalse(any(re.fullmatch(r"Part \d+", n) for n in rows))
        self.assertEqual(sum(r["qty"] for r in its), 6)

    def test_table_has_the_standard_column(self):
        its = A.items([_p("b", "Bearing 6201-2Z", 7, (10, 32, 32))])
        frame = [20, 10, 410, 287]
        g = A.bom_table(frame, its)
        texts = [c["s"] for c in g["children"] if c["kind"] == "text"]
        self.assertIn("6201-2Z ISO 15", texts)
        self.assertIn("Standard / designation", texts)


class Leaders(unittest.TestCase):
    def test_crossing_leaders_are_untangled(self):
        R = A.BALLOON_R
        placed = [{"item": 1, "at": (100.0, 0.0), "anchor": (0.0, 10.0), "box": [100 - R, -R, 100 + R, R]},
                  {"item": 2, "at": (0.0, 0.0), "anchor": (100.0, 10.0), "box": [-R, -R, R, R]},
                  {"item": 3, "at": (50.0, 60.0), "anchor": (50.0, 5.0), "box": [50 - R, 60 - R, 50 + R, 60 + R]}]
        self.assertTrue(A.crosses(*A._leader(placed[0]), *A._leader(placed[1])))
        A.uncross(placed)
        for i in range(3):
            for j in range(i + 1, 3):
                self.assertFalse(A.crosses(*A._leader(placed[i]), *A._leader(placed[j])), (i, j))
        self.assertEqual(sorted(tuple(q["at"]) for q in placed), [(0.0, 0.0), (50.0, 60.0), (100.0, 0.0)])


class UncutInSection(unittest.TestCase):
    """A housing with a shaft and a pin along the cutting plane, and a pin across it."""
    @classmethod
    def setUpClass(cls):
        from build123d import Box, Cylinder, Pos, Rot
        housing = Box(80, 40, 40) - Rot(0, 90, 0) * Cylinder(8, 100)
        shaft = Rot(0, 90, 0) * Cylinder(6, 120)
        pin_along = Pos(0, 0, 14) * Rot(0, 90, 0) * Cylinder(2.5, 30)          # its axis in the plane y = 0
        pin_across = Pos(25, 0, -14) * Rot(90, 0, 0) * Cylinder(2.5, 30)       # its axis along the view
        cls.raw = A.collect([
            {"id": "housing", "label": "Housing", "material": "", "shape": housing - pin_along - pin_across},
            {"id": "shaft", "label": "Input shaft", "material": "", "shape": shaft},
            {"id": "pin_a", "label": "Dowel 1", "material": "", "shape": pin_along},
            {"id": "pin_b", "label": "Cross dowel 2", "material": "", "shape": pin_across}], details=False)
        cls.by = {p["id"]: p for p in cls.raw["parts"]}

    def test_lengthwise_parts_are_whole_and_unhatched(self):
        self.assertTrue(self.by["shaft"]["uncut"])
        self.assertEqual(self.by["shaft"]["loops"], [])
        self.assertTrue(self.by["pin_a"]["uncut"])
        self.assertEqual(self.by["pin_a"]["loops"], [])

    def test_others_are_hatched(self):
        self.assertTrue(self.by["housing"]["loops"])
        self.assertFalse(self.by["pin_b"]["uncut"])           # cut across: hatched like any part
        self.assertTrue(self.by["pin_b"]["loops"])

    def test_the_sheet_hatches_only_the_cut_parts(self):
        made = A.make_sheets(self.raw, {"title": "Shaft in housing"}, "A3", "first", details=False)
        sc = made["sheets"][0]["scene"]
        hatched = {g["meta"]["part"] for g in scene.groups(sc, "hatch")}
        self.assertEqual(hatched, {"housing", "pin_b"})


class FreeformViews(unittest.TestCase):
    """The headphones' set took over 500 s: the exact HLR's silhouette search on B-spline faces (Contap_Contour) ran
    minutes per view of a single ear cup. A shape with freeform faces is now projected on its mesh."""
    def test_a_freeform_part_projects_on_its_mesh_quickly(self):
        import math
        import time
        from build123d import Box, Pos, Sphere, Spline, Wire, loft, make_face
        from form.drawing import views
        secs = []
        for k, (z, r) in enumerate(((0, 20), (12, 26), (30, 18), (40, 8))):
            pts = [(r * (1 + 0.15 * ((i + k) % 3)) * math.cos(2 * math.pi * i / 7), r * math.sin(2 * math.pi * i / 7), 0)
                   for i in range(7)]
            secs.append(Pos(0, 0, z) * make_face(Wire([Spline(*pts, pts[0])])))
        body = loft(secs) - Pos(0, 0, 40) * Sphere(6)
        self.assertGreater(views.freeform_faces(body.wrapped), 0)
        t = time.time()
        v = views.project(body, "front")
        self.assertEqual(v["hlr"], "polygonal")
        self.assertLess(time.time() - t, 20.0)
        self.assertTrue(any(e["layer"] == "visible" for e in v["edges"]))
        bb = body.bounding_box()                                  # the outline spans the part
        self.assertAlmostEqual(v["box"][2] - v["box"][0], bb.size.X, delta=0.02 * bb.size.X + 0.5)
        self.assertEqual(views.project(Box(9, 9, 9), "front")["hlr"], "exact")   # prismatic: exact as before

    def test_every_edge_lies_within_the_part(self):
        from build123d import Box
        from form.drawing import views
        v = views.project(Box(10, 10, 10), "iso", hidden=False)
        for e in v["edges"]:
            pts = e["pts"] if e["kind"] == "poly" else [e["a"], e["b"]] if e["kind"] == "line" else [e["c"]]
            for p in pts:
                self.assertLess(max(abs(p[0]), abs(p[1])), 12.0)


def _pin_carrier():
    """A disc with three holes on an 18.75 mm circle at 120 degrees and a shaft (the gearbox's output carrier: the
    hole locations 27.5 ± 18.75 sin 60° = 43.738 / 11.262 are real geometry), a centre hole, and a small chamfer at
    the top of the shaft: the detail view it asks for is marked at the top middle of the section, under its title."""
    import math
    from build123d import Axis, Cylinder, Pos, chamfer
    s = Cylinder(27.5, 12) + Pos(0, 0, 36) * Cylinder(6, 60)
    top = s.edges().filter_by(lambda e: e.geom_type.name == "CIRCLE").sort_by(Axis.Z)[-1]
    s = chamfer(top, 0.6)
    s -= Cylinder(1.75, 200)
    for k in range(3):
        a = math.radians(120 * k)
        s -= Pos(18.75 * math.cos(a), 18.75 * math.sin(a), 0) * Cylinder(2.99, 12)
    return s


class Precision(unittest.TestCase):
    def test_sizes_are_written_to_the_precision_rule(self):
        from form.drawing import sheet
        self.assertEqual(sheet.fmt(43.73798, 2), "43.74")
        self.assertEqual(sheet.fmt(18.125, 2), "18.13")              # half up, not to even
        self.assertEqual(sheet.fmt(12.000000000004, 2), "12")         # floating-point noise is no size
        self.assertEqual(sheet.fmt(6.6, 2), "6.6")
        self.assertEqual(sheet.fmt(26.152, 3), "26.152")
        self.assertEqual(sheet.decimals_for("m"), 2)
        self.assertEqual(sheet.decimals_for("c"), 1)

    def test_the_sheet_rounds_and_the_report_keeps_the_true_size(self):
        import math
        from form import drawing
        from form.drawing import views
        s = _pin_carrier()
        raw = {"views": {v: views.project(s, v, hidden=(v != "iso")) for v in ("front", "top", "right", "iso")},
               "sections": [], "measure": views.measure(s)}
        rep = drawing.make(raw, [], {}, {}, {"title": "Carrier"}, "A3", "first")["report"]
        locs = [d for d in rep["dimensions"] if d["kind"] == "location"]
        self.assertTrue(locs)
        for d in rep["dimensions"]:
            num = re.sub(r"^\d+× ", "", d["text"]).lstrip("ØR").split(" ")[0]
            self.assertLessEqual(len(num.split(".")[1]) if "." in num else 0, 2, d["text"])
            self.assertEqual(d["decimals"], 2)
        true = 27.5 + 18.75 * math.sin(math.radians(60))           # the hole at +120 degrees, from the lower edge
        hit = [d for d in locs if abs(d["value"] - true) < 1e-3]
        self.assertTrue(hit, [d["value"] for d in locs])
        self.assertEqual(hit[0]["text"], "43.74")
        self.assertNotEqual(hit[0]["value"], 43.74)                  # the report keeps the measured size


class TitlesClearOfDetailMarks(unittest.TestCase):
    """Sheet 04 of the gearbox: the section's title "A–A" sat on the detail mark B and its circle at the top of the
    section. A view's title now stands above any detail circle on that view, and the mark's letter keeps off it."""
    def test_title_clears_the_mark(self):
        from form import drawing
        from form.drawing import sheet, views
        s = _pin_carrier()
        secs = []
        for sec in drawing.auto_section(views.measure(s)):
            r = views.section(s, sec["origin"], sec["normal"], sec["right"])
            r["id"] = sec["id"]
            secs.append(r)
        raw = {"views": {v: views.project(s, v, hidden=(v != "iso")) for v in ("front", "top", "right", "iso")},
               "sections": secs, "measure": views.measure(s)}
        sc = drawing.make(raw, [], {}, {}, {"title": "Carrier"}, "A3", "first")["sheet"]
        marks = scene.groups(sc, "detail_mark")
        self.assertTrue(marks, "the chamfer asks for a detail view")
        labels = [(g["id"], scene.text_box(c)) for g in scene.groups(sc) if g["role"] in ("view", "section", "detail")
                  for c in g["children"] if c["kind"] == "text"]
        self.assertTrue(any(i.endswith("section_A") for i, _b in labels))
        for m in marks:
            for c in m["children"]:
                box = scene.bbox(c) if c["kind"] == "circle" else scene.text_box(c)
                for i, lb in labels:
                    self.assertFalse(scene.overlap(box, lb, 0.0), (m["id"], c["kind"], i))
        self.assertEqual(sheet.overlaps(sc), [])


class ShowcaseStudioPath(unittest.TestCase):
    """The three showcase assemblies through the studio: the MCP drawing tool (kind="assembly") and the app's engine
    route (POST /api/projects/<id>/drawing, kind="assembly_only"). Real kernel."""
    DESIGNS = (("planetary_gearbox", "Planetary gearbox"), ("pan_tilt_head", "Pan-tilt head"),
               ("precision_vise", "Precision vise"))

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="form-asm-studio-")
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        cls.env = {k: os.environ.get(k) for k in ("FORM_DATA", "FORM_REFINE")}   # given back in tearDownClass
        os.environ["FORM_DATA"] = cls.tmp
        os.environ["FORM_REFINE"] = "off"
        from form import config, mcp_server
        from form.server import make_handler
        from form.studio import Studio
        from http.server import ThreadingHTTPServer
        cls.st = Studio(config.load())
        mcp_server.S["studio"] = cls.st
        cls.srv = mcp_server.build()
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.st))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        cls.httpd = httpd
        cls.pids, cls.mcp, cls.app = {}, {}, {}
        for fn, name in cls.DESIGNS:
            p = cls.st.create_design(name, (FIX / f"{fn}.py").read_text(encoding="utf-8"), purpose="model")
            cls.pids[fn] = p["id"]
            r = asyncio.run(cls.srv.call_tool("drawing", {"project": p["id"], "kind": "assembly"}))
            cls.mcp[fn] = _data(r)
            url = f"http://127.0.0.1:{httpd.server_address[1]}/api/projects/{p['id']}/drawing"
            req = urllib.request.Request(url, data=json.dumps({"kind": "assembly_only"}).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=900) as resp:
                cls.app[fn] = json.loads(resp.read())

    @classmethod
    def tearDownClass(cls):
        from form import mcp_server
        cls.httpd.shutdown()
        cls.st.kernel.stop()
        mcp_server.S["studio"] = None
        shutil.rmtree(cls.tmp, ignore_errors=True)
        for k, v in cls.env.items():          # a later test module must not find refinement switched off
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_every_declared_part_is_in_the_parts_list_once(self):
        for fn, _n in self.DESIGNS:
            d = self.mcp[fn]
            spec = self.st.recipe(self.st.load(self.pids[fn])).assembly(self.st.rev(self.st.load(self.pids[fn]))["values"])
            ids = sorted(p.id for p in spec.parts)
            self.assertEqual(sorted(i for r in d["bom"] for i in r["parts"]), ids, fn)
            self.assertEqual(sum(r["qty"] for r in d["bom"]), len(ids), fn)
            self.assertFalse([r["name"] for r in d["bom"] if re.fullmatch(r"Part \d+", r["name"])], fn)
            for r in d["bom"]:
                if r["bought"]:
                    self.assertTrue(r["standard"], (fn, r["name"]))

    def test_known_bought_parts_carry_their_standard(self):
        bom = {r["name"]: r for r in self.mcp["planetary_gearbox"]["bom"]}
        self.assertEqual(bom["Bearing 6201-2Z"]["standard"], "6201-2Z ISO 15")
        self.assertTrue(bom["Stage 1 dowel"]["standard"].startswith("ISO 8734"))
        self.assertFalse(bom["Bearing cap"]["bought"])
        self.assertEqual(bom["Output housing"]["material"], "Aluminium 6061-T6")

    def test_one_sheet_per_made_item_and_none_for_bought_ones(self):
        for fn, _n in self.DESIGNS:
            d = self.mcp[fn]
            sheets = d["report"]["sheets"]
            made_items = sorted(r["item"] for r in d["bom"] if not r["bought"])
            self.assertEqual(sorted(s["item"] for s in sheets[1:]), made_items, fn)
            if not render.qt_ready():                 # an engine-only install writes no PDF and says so
                self.assertIn("pdf", d.get("not_written", {}), fn)
                continue
            pdf = Path(d["files"]["pdf"]).read_bytes()
            self.assertEqual(len(re.findall(rb"/Type\s*/Page(?!s)", pdf)), len(sheets), fn)

    def test_no_balloon_leaders_cross_and_all_items_are_ballooned(self):
        for fn, _n in self.DESIGNS:
            d = self.mcp[fn]
            self.assertTrue(all(b["placed"] for b in d["report"]["balloons"]), fn)
            leads =[(b["at"], b["anchor"]) for b in d["report"]["balloons"] if b.get("placed")]
            for i in range(len(leads)):
                for j in range(i + 1, len(leads)):
                    p = A._leader({"at": leads[i][0], "anchor": leads[i][1]})
                    q = A._leader({"at": leads[j][0], "anchor": leads[j][1]})
                    self.assertFalse(A.crosses(*p, *q), (fn, i, j))

    def test_sensible_scale(self):
        for fn, _n in self.DESIGNS:
            sc = self.mcp[fn]["report"]["sheets"][0]["scale"]
            self.assertGreaterEqual(sc[0] / sc[1], 0.2, (fn, sc))            # all three are under 320 mm long

    def test_output_carrier_sheet_carries_its_parameters_and_drops_nothing(self):
        """It kept only Ø12 and dropped 17: key_b's text met the section's letter A, the overlap check failed every
        arrangement holding it, and the bisection over importance dropped key_b and everything less important."""
        sheets = self.mcp["planetary_gearbox"]["report"]["sheets"]
        s = next(x for x in sheets if x.get("name") == "Output carrier and shaft")
        shown = {d["param"] for d in s["dimensions"] if d["param"]}
        self.assertIn("shaft_d", s["bound"])
        self.assertIn("key_b", s["bound"])
        self.assertLessEqual(set(s["bound"]), shown)                   # every declared parameter with a size: placed
        self.assertEqual(s["dropped"], [])                             # the sheet has room for all of them
        self.assertGreaterEqual(len(s["dimensions"]), 15)

    def test_every_part_sheet_places_its_bound_parameters(self):
        for fn, _n in self.DESIGNS:
            for s in self.mcp[fn]["report"]["sheets"][1:]:
                shown = {d["param"] for d in s["dimensions"] if d["param"]}
                self.assertLessEqual(set(s["bound"]), shown, (fn, s["name"]))
                self.assertEqual(s["unplaced"], [], (fn, s["name"]))

    def test_assembly_sheet_sizes_are_overall_or_declared_interfaces(self):
        p = self.st.load(self.pids["planetary_gearbox"])
        iface = {q.key for q in self.st.recipe(p).params if q.group == "interface"}
        dims_ = self.mcp["planetary_gearbox"]["report"]["sheets"][0]["dimensions"]
        self.assertTrue(dims_)
        for d in dims_:
            self.assertTrue(d["candidate"].startswith("ext_") or d["param"] in iface, d)
        self.assertNotIn("Ø3.5", [d["text"] for d in dims_])         # the bearing cap's tapped holes: no interface

    def test_app_route_matches_the_tool(self):
        for fn, _n in self.DESIGNS:
            a, m = self.app[fn], self.mcp[fn]
            self.assertEqual(len(a["report"]["sheets"]), 1)                  # assembly_only
            self.assertEqual([r["name"] for r in a["bom"]], [r["name"] for r in m["bom"]])
            if render.qt_ready():                     # PNG is drawn by Qt; an engine-only install writes SVG
                self.assertTrue(Path(a["files"]["sheets"][0]["png"]).is_file())
            else:
                self.assertTrue(Path(a["files"]["sheets"][0]["svg"]).is_file())


def _data(res):
    sc = getattr(res, "structured_content", None)
    if isinstance(sc, dict):
        return sc.get("result", sc) if set(sc) == {"result"} else sc
    return json.loads("".join(c.text for c in res.content if getattr(c, "type", "") == "text"))


if __name__ == "__main__":
    unittest.main()
