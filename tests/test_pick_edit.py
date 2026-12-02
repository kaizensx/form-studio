"""One solid at a time and everything editable (pick-edit): form/moves.py, form/lumps.py, form/lift.py, form/codeops.py.

Static (no kernel): the lump warning names a label that joins operations and a method whose new parts share no
geometry; split writes one method per operation and refuses with the reason; lifting round-trips exactly and never
lifts twice; a code feature's card lists its operations. Kernel: a lifted design builds the same solid; a split
through the edit protocol keeps volume, faces and box (computed) and is refused when it would not; a layout feature
that only moves parts (translated or turned a quarter) owns no faces; parts keep their ids and names across a rebuild
that moves them."""
import shutil
import atexit
import os
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-pick-edit-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from form import codeops, config, edits, lift, lumps, preflight  # noqa: E402
from form.studio import Studio, StudioError  # noqa: E402

BADGE = (ROOT / "tests" / "journeys" / "pick_independent.py").read_text(encoding="utf-8")
BADGE = BADGE.split("BADGE = '''", 1)[1].split("'''", 1)[0]

TURNED = BADGE.replace('''        out["lid"] = Pos(-v["w"] - 20, 0, 0) * named["lid"]''',
                       '''        out["lid"] = Pos(-v["w"] - 20, 0, 0) * Rot(180, 0, 0) * named["lid"]''').replace(
    "from build123d import Axis, Box, Cylinder, Pos, chamfer, fillet",
    "from build123d import Axis, Box, Cylinder, Pos, Rot, chamfer, fillet")


class Static(unittest.TestCase):
    def test_the_lump_warning_names_both_kinds(self):
        f = {x["feature"]: x for x in lumps.findings(BADGE)}
        self.assertEqual(f["lid_pins"]["kind"], "parts")
        self.assertEqual(f["lid_pins"]["groups"], [["lid"], ["pin_1", "pin_2", "pin_3", "pin_4"]])
        self.assertEqual(f["scoop_slot"]["kind"], "label")
        self.assertNotIn("frames", f)                     # a copy beside its original shares its origin: one operation
        self.assertNotIn("layout", f)
        rules = [x for x in preflight.check(BADGE, dry_run=False)["findings"] if x["rule"] == "lump"]
        self.assertEqual(sorted(x["feature"] for x in rules), ["lid_pins", "scoop_slot"])
        self.assertTrue(all(x["severity"] == "warn" and "split" in x["hint"] for x in rules))

    def test_split_writes_one_method_per_operation(self):
        s, ids = lumps.split(BADGE, "lid_pins")
        self.assertEqual(ids, ["lid", "pins"])
        self.assertIn('@feature("Lid", parts=1)', s)
        self.assertIn('@feature("Pins", parts=4)', s)
        s, ids = lumps.split(s, "scoop_slot")
        self.assertEqual(ids, ["thumb_scoop", "lanyard_slot"])
        self.assertIn('a = named["frame_a"]\n', s)       # the second cut reads the part the first one left
        self.assertEqual(lumps.findings(s), [])
        with self.assertRaises(lumps.Refused) as cm:
            lumps.split(s, "layout")
        self.assertIn("one operation", str(cm.exception))

    def test_lifting_round_trips_exactly_and_never_twice(self):
        r = lift.lift(BADGE)
        self.assertIn("frames_fillet_radius", r["params"])
        self.assertIn("lid_pins_chamfer_length", r["params"])
        self.assertIn('fillet(a.edges().filter_by(Axis.Z), v["frames_fillet_radius"])', r["source"])
        self.assertIn('range(int(v["lid_pins_range_count"]))', r["source"])     # a count stays whole
        self.assertEqual(lift.lift(r["source"])["params"], [])                     # nothing left to lift
        back = lift.unlift(r["source"])
        self.assertEqual(back.replace("    " + lift.OPT_OUT + "\n", ""), BADGE)
        self.assertFalse(lift.enabled(back))                                       # put back: it stays so
        whys = {s["why"] for s in r["skipped"]}
        self.assertIn("0: no offset or size to change", whys)
        self.assertIn("an index or key", whys)

    def test_a_literal_written_again_takes_its_parameter_with_the_new_number(self):
        r = lift.lift(BADGE)
        again = r["source"].replace('v["frames_fillet_radius"]', "3")
        r2 = lift.lift(again)
        self.assertEqual(r2["params"], [])
        self.assertEqual(r2["values"], {"frames_fillet_radius": 3.0})

    def test_a_code_feature_lists_its_operations(self):
        s = lift.lift(BADGE)["source"]
        kinds = [(o["kind"], o["name"]) for o in codeops.ops(s, "frames")]
        self.assertEqual([k for k, _n in kinds], ["solid", "boolean", "fillet", "move"])
        fil = next(o for o in codeops.ops(s, "frames") if o["kind"] == "fillet")
        self.assertEqual([p["key"] for p in fil["params"]], ["frames_fillet_radius"])
        self.assertTrue(fil["editable"])
        self.assertFalse(fil["repick"]["available"])
        self.assertIn("filter_by(Axis.Z)", fil["repick"]["why"])
        cham = next(o for o in codeops.ops(s, "lid_pins") if o["kind"] == "chamfer")
        self.assertEqual([p["key"] for p in cham["params"]], ["lid_pins_chamfer_length"])
        self.assertEqual(next(o for o in codeops.ops(s, "lid_pins") if o["kind"] == "pattern")["params"][0]["key"],
                         "lid_pins_range_count")


def studio():
    return Studio(config.load())


class Kernel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = studio()

    def test_1_a_lifted_design_builds_the_same_solid(self):
        st = self.st
        os.environ["FORM_LIFT"] = "0"
        try:
            plain = st.create_design("Badge as written", BADGE, purpose="model")
        finally:
            os.environ.pop("FORM_LIFT", None)
        p = st.create_design("Badge lifted", BADGE, purpose="model")
        self.assertIn("frames_fillet_radius", st.source_text(p))
        self.assertEqual(edits._same(st.head_summary(plain), st.head_summary(p)),
                         {"volume": True, "faces": True, "bbox": True})

    def test_2_split_through_the_edit_protocol_keeps_the_solid(self):
        st = self.st
        p = st.create_design("Badge split", BADGE, purpose="model")
        s0 = st.head_summary(p)
        r = edits.edit(st, p, [{"op": "split", "feature": "lid_pins"}], expect_head=p["head"])
        s1 = st.head_summary(r["project"])
        self.assertEqual(edits._same(s0, s1), {"volume": True, "faces": True, "bbox": True})
        self.assertEqual(r["reused"], ["frames"])
        ids = [f["id"] for f in st.recipes[st.rid(r["project"])].public()["features"]]
        self.assertEqual(ids, ["frames", "lid", "pins", "scoop_slot", "layout"])
        # a split that would not keep the solid is refused and nothing is saved: here, made so by hand
        bad = st.source_text(r["project"]).replace('return craft.parts(**named, lid=lid)',
                                                   'return craft.parts(**named, lid=Pos(0, 300, 0) * lid)')
        same = edits.same_solid(st, r["project"], bad, st.rev(r["project"])["values"])
        self.assertFalse(same["same"])
        self.assertIn("bbox", same["why"])

    def test_3_a_layout_owns_no_faces_and_parts_keep_their_names(self):
        st = self.st
        for name, src in (("Badge slid", BADGE), ("Badge turned", TURNED)):
            p = st.create_design(name, src, purpose="model")
            v = st.view(p)
            self.assertNotIn("layout", {m["feature"] for m in v["mesh"]}, name)
            self.assertEqual(sorted(v["moved"]["layout"]), ["part3", "part4"], name)
            b = {x["id"]: x for x in v["bodies"]}
            self.assertEqual([b[k]["label"] for k in sorted(b)], ["Frame a", "Frame b", "Lid", "Pin 1", "Pin 2",
                                                                 "Pin 3", "Pin 4"])
            self.assertEqual(b["part3"]["features"], ["lid_pins"], name)
            self.assertEqual(b["part3"]["moved_by"], ["layout"], name)
            self.assertEqual(b["part1"]["features"], ["frames", "scoop_slot"], name)
        # identity across a rebuild that moves the lid further: same id, same name
        p = st.create_design("Badge moved", BADGE, purpose="model")
        moved = st.source_text(p).replace('Pos(-v["w"] - v["layout_pos_x_offset"], 0, 0)',
                                          'Pos(-v["w"] - v["layout_pos_x_offset"], 30, 0)')
        self.assertNotEqual(moved, st.source_text(p))
        p = st.update_design(p, moved)
        b = {x["id"]: x for x in st.view(p)["bodies"]}
        self.assertEqual(b["part3"]["label"], "Lid")
        self.assertGreater(b["part3"]["bbox"][0][1], 30)

    def test_4_the_tree_carries_the_operations(self):
        from form import modelling
        st = self.st
        p = st.create_design("Badge tree", BADGE, purpose="model")
        rows = {r["id"]: r for r in modelling.tree(st, p)["features"]}
        self.assertTrue(any(o["kind"] == "fillet" for o in rows["frames"]["ops"]))
        fil = next(o for o in rows["frames"]["ops"] if o["kind"] == "fillet")
        self.assertEqual(fil["params"][0]["value"], 2)

    def test_5_unlift_through_the_edit_protocol(self):
        st = self.st
        p = st.create_design("Badge unlift", BADGE, purpose="model")
        r = edits.edit(st, p, [{"op": "unlift"}], expect_head=p["head"])
        src = st.source_text(r["project"])
        self.assertNotIn(lift.MARK, src)
        self.assertIn(lift.OPT_OUT, src)
        with self.assertRaises(StudioError):
            edits.edit(st, r["project"], [{"op": "unlift", "params": ["nope"]}])


if __name__ == "__main__":
    unittest.main()
