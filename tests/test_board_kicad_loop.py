"""The board loop against the person's own KiCad: Form Studio's schematic checked by KiCad's ERC, the board made from
its netlist and routed by Form Studio, then KiCad's DRC on the routed file (it must agree with Form Studio's own
check: no clearance, short or unconnected errors), and KiCad's fab exports (Gerbers with the outline, drill, placement,
the board STEP).

Every test here needs kicad-cli (KiCad 8 or later) and is skipped without it, with the reason; nothing here stands in
for KiCad. Point $FORM_KICAD_CLI at kicad-cli to use one outside the usual places."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from form.board import drc, kicad_cli, pcb, route, synth  # noqa: E402

EXE = kicad_cli.find()
SKIP = "KiCad's kicad-cli is not installed on this computer (set FORM_KICAD_CLI to use one elsewhere)"
ERRORS = ("clearance", "shorting_items", "tracks_crossing", "unconnected_items", "copper_edge_clearance", "hole_clearance")


@unittest.skipUnless(EXE, SKIP)
class BoardLoopWithKiCad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="form-kicad-loop-"))
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        cls.version = kicad_cli.version(EXE)

    def test_1_kicad_runs_the_erc_on_our_schematic(self):
        import test_board_k2 as k2
        sch = k2.demo_schematic()
        f = sch.save(self.tmp / "demo.kicad_sch")
        r = kicad_cli.erc(EXE, f, self.tmp / "erc")
        self.assertTrue(r["ran"], r)
        self.assertEqual(r["by"], "KiCad ERC")
        ours = sch.erc()
        print(f"\nKICAD {self.version}: ERC rows {r.get('total')}, Form Studio's ERC subset rows {len(ours.get('rows') or [])}")

    def test_2_a_board_from_the_netlist_routed_by_us_passes_kicads_drc(self):
        import test_board_k2 as k2
        nl = k2.demo_schematic().netlist()
        synth.footprint_library(self.tmp)
        doc, info = pcb.from_netlist(nl, (40.0, 30.0), [self.tmp])
        self.assertEqual(info["missing"], [])
        res = route.route(doc)
        self.assertEqual(res.get("unrouted") or [], [], res.get("unrouted"))
        f = doc.save(self.tmp / "loop-routed.kicad_pcb")
        ours = drc.check(doc)
        self.assertEqual([x for x in ours["rows"] if x["type"] in ERRORS], [])
        theirs = kicad_cli.drc(EXE, f, self.tmp / "drc")
        self.assertTrue(theirs["ran"], theirs)
        self.assertEqual(theirs["by"], "KiCad DRC")
        bad = [x for x in theirs["rows"] if x["type"] in ERRORS]
        self.assertEqual(bad, [], "KiCad's DRC disagrees with Form Studio's check on the routed board")
        # footprint_library wrote fp-lib-table beside the board: KiCad finds every footprint, each equal to its copy
        libs = [x for x in theirs["rows"] if x["type"].startswith("lib_footprint")]
        self.assertEqual(libs, [], libs[:3])
        type(self).routed = f

    def test_3_kicad_makes_the_fab_files_of_the_routed_board(self):
        f = getattr(type(self), "routed", None)
        if f is None:
            self.skipTest("the routed board of test 2 is not there")
        for kind in ("gerbers", "drill", "pos", "step"):
            r = kicad_cli.export(EXE, f, kind, self.tmp / "fab")
            self.assertTrue(r["ok"], (kind, r.get("log")))
            self.assertNotIn("warning", r, (kind, r.get("warning")))
            for p in r["files"]:
                self.assertGreater(Path(p).stat().st_size, 0, p)
        for kind in ("gerbers", "drill"):                                    # the same board again: still made
            again = kicad_cli.export(EXE, f, kind, self.tmp / "fab")
            self.assertTrue(again["ok"] and again["files"], (kind, again.get("log")))


class WithoutKiCad(unittest.TestCase):
    def test_our_half_of_the_loop_runs_everywhere(self):
        """What the KiCad tests hand to KiCad is made here on any computer: the board from the netlist, routed in
        full, clean by Form Studio's own check, written as a .kicad_pcb."""
        import test_board_k2 as k2
        tmp = Path(tempfile.mkdtemp(prefix="form-kicad-loop-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        synth.footprint_library(tmp)
        doc, info = pcb.from_netlist(k2.demo_schematic().netlist(), (40.0, 30.0), [tmp])
        self.assertEqual(info["missing"], [])
        res = route.route(doc)
        self.assertEqual(res["unrouted"], [])
        self.assertEqual([x for x in drc.check(doc)["rows"] if x["type"] in ERRORS], [])
        self.assertGreater(doc.save(tmp / "loop.kicad_pcb").stat().st_size, 1000)

    def test_the_loop_says_why_it_is_skipped(self):
        s = kicad_cli.status({})
        if not EXE:
            self.assertFalse(s["available"])
            self.assertIn("not installed", s["reason"])
            self.assertIn("install", s)


if __name__ == "__main__":
    unittest.main()
