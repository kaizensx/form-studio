"""Boards, threads, holes and standard parts read their arguments strictly (audit 2026-12-04): the number the agent
states is the number used, or the call is refused naming what was wrong.

    board_route net_classes   "width" (not track_width) refused; a negative width refused; "VBUS" finds "/VBUS";
                              a class net matching nothing is returned in unmatched_nets
    board_route fab           jlcpcb lifts a 0.05 mm track to its 0.10 mm minimum, listed in raised
    board_route currents      2 A on VBUS: at least the IPC-2221 external-layer width
    board_route layers, nets  "B.cu" and a net the board does not have are refused and named
    threads                   "M6x0.75" keeps its pitch (tap drill 5.25); UNC / NPT refused; M8..M20 in the tables
    holes                     add_feature hole reads hole= and hole_depth=; one insert table
    standard parts            clearance=0 stays 0; an unknown spec key is refused
"""
import atexit
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-strict-a-")
atexit.register(shutil.rmtree, TMP, True)
os.environ.setdefault("FORM_SKIP_UI", "1")
os.environ.setdefault("FORM_STATS_ENDPOINT", "off")
os.environ.setdefault("FORM_NO_STATS_THREAD", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import catalog, feature_helpers as fh, hardware_tables as ht, modelling  # noqa: E402
from form.board import k2, kicad_cli, pcb, place, synth  # noqa: E402
from form.recipes.base import RecipeError  # noqa: E402
from form.studio import StudioError  # noqa: E402


def tmp(name: str) -> Path:
    return Path(TMP) / name


def vbus_board(name: str) -> Path:
    """Two parts joined by "/VBUS" (a schematic's local label) and "GND" (a power net)."""
    doc = pcb.blank(30, 20)
    pcb.add_part(doc, "J1", (105.0, 110.0), [{"num": "1", "at": (0, -1), "size": (1, 1), "net": "/VBUS"},
                                              {"num": "2", "at": (0, 1), "size": (1, 1), "net": "GND"}])
    pcb.add_part(doc, "U1", (125.0, 110.0), [{"num": "1", "at": (0, -1), "size": (1, 1), "net": "/VBUS"},
                                              {"num": "2", "at": (0, 1), "size": (1, 1), "net": "GND"}])
    return doc.save(tmp(name))


def nets_of(f: Path) -> list:
    return [n for n in pcb.Pcb.load(f).nets().values() if n]


class NetClasses(unittest.TestCase):
    def test_an_unknown_class_key_is_refused_and_named(self):
        f = vbus_board("key.kicad_pcb")
        with self.assertRaises(StudioError) as e:
            k2.with_classes(f, {"Power": {"width": 0.8, "nets": ["VBUS"]}})
        self.assertIn("'width'", str(e.exception))
        self.assertIn("track_width", str(e.exception))              # did you mean

    def test_a_width_that_is_not_more_than_zero_is_refused(self):
        f = vbus_board("neg.kicad_pcb")
        for bad in (-0.2, 0, "wide"):
            with self.assertRaises(StudioError):
                k2.with_classes(f, {"Power": {"track_width": bad}})

    def test_a_net_is_found_by_its_hierarchical_name_and_a_stray_one_is_reported(self):
        f = vbus_board("hier.kicad_pcb")
        rep = {}
        pro = k2.with_classes(f, {"Power": {"track_width": 0.8, "nets": ["VBUS", "NOPE"]}}, nets=nets_of(f), report=rep)
        rules = pcb.Rules(pro, "hier.kicad_pro")
        self.assertEqual(rules.for_net("/VBUS")["track_width"], 0.8)
        self.assertEqual(rules.for_net("GND")["track_width"], 0.2)
        self.assertEqual(rep["unmatched_nets"], [{"class": "Power", "pattern": "NOPE"}])
        self.assertEqual(rep["nets_resolved"][0]["nets"], ["/VBUS"])
        self.assertEqual(rep["nets_resolved"][0]["matched"], "hierarchical name")

    def test_a_fab_raises_every_class_to_its_minimums_and_says_so(self):
        f = vbus_board("fab.kicad_pcb")
        rep = {}
        pro = k2.with_classes(f, {"Signal": {"track_width": 0.05, "clearance": 0.05, "via_drill": 0.1, "nets": ["GND"]}},
                              fab="jlcpcb", nets=nets_of(f), layers=2, report=rep)
        sig = next(c for c in pro["net_settings"]["classes"] if c["name"] == "Signal")
        self.assertEqual((sig["track_width"], sig["clearance"], sig["via_drill"]), (0.10, 0.10, 0.15))
        self.assertAlmostEqual(sig["via_diameter"], 0.15 + 2 * 0.25)
        lifted = {(r["class"], r["key"]): (r["from"], r["to"]) for r in rep["raised"]}
        self.assertEqual(lifted[("Signal", "track_width")], (0.05, 0.10))
        self.assertIn("JLCPCB", next(r["why"] for r in rep["raised"] if r["key"] == "track_width"))
        four = {}
        k2.with_classes(f, {"Signal": {"track_width": 0.05}}, fab="jlcpcb", layers=4, report=four)
        self.assertEqual(four["fab"]["process"], "multilayer, 1 oz copper")      # the fab's process at 4 layers
        self.assertIn(0.09, [r["to"] for r in four["raised"] if r["key"] == "track_width"])
        with self.assertRaises(StudioError):
            k2.with_classes(f, None, fab="jlcpbc")

    def test_a_current_gets_at_least_the_ipc_2221_width(self):
        self.assertAlmostEqual(k2.ipc2221_width(1.0), 0.30, delta=0.011)          # the usual 1 A / 10 °C / 1 oz figure
        f = vbus_board("amps.kicad_pcb")
        rep = {}
        pro = k2.with_classes(f, None, nets=nets_of(f), currents={"VBUS": 2.0}, report=rep)
        need = k2.ipc2221_width(2.0)
        self.assertGreater(need, 0.7)
        rules = pcb.Rules(pro, "amps.kicad_pro")
        self.assertGreaterEqual(rules.for_net("/VBUS")["track_width"], need)
        self.assertEqual(rules.for_net("GND")["track_width"], 0.2)
        row = rep["currents"][0]
        self.assertEqual((row["net"], row["amps"], row["temperature_rise_c"]), ("/VBUS", 2.0, 10.0))
        self.assertIn("assumed", row["evidence"])
        with self.assertRaises(StudioError):
            k2.with_classes(f, None, nets=nets_of(f), currents={"VBUSS": 2.0})
        with self.assertRaises(StudioError):
            k2.with_classes(f, None, nets=nets_of(f), currents={"VBUS": -1})


class Route(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = {k: os.environ.get(k) for k in ("FORM_DATA", "FORM_KICAD_CLI")}
        os.environ["FORM_DATA"] = str(tmp("data"))
        os.environ["FORM_KICAD_CLI"] = str(tmp("no-such-kicad-cli"))
        from form import config
        from form.studio import Studio
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        for k, v in cls.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        cls.st.kernel.stop()

    def test_a_layer_or_a_net_the_board_does_not_have_is_refused_before_routing(self):
        f = synth.header_to_ic(tmp("layers.kicad_pcb")).path
        with self.assertRaises(StudioError) as e:
            k2.route(self.st, file=str(f), layers=["F.Cu", "B.cu"])
        self.assertIn("B.cu", str(e.exception))
        self.assertIn("B.Cu", e.exception.hint)
        with self.assertRaises(StudioError) as e:
            k2.route(self.st, file=str(f), nets=["NOT_A_NET"])
        self.assertIn("NOT_A_NET", str(e.exception))
        with self.assertRaises(StudioError) as e:
            k2.route(self.st, file=str(f), net_classes={"Power": {"width": 1}})
        self.assertIn("'width'", str(e.exception))
        self.assertFalse(tmp("layers-routed.kicad_pcb").exists())

    def test_without_classes_the_headline_says_every_net_is_at_the_assumed_width(self):
        f = synth.header_to_ic(tmp("plain.kicad_pcb")).path
        r = k2.route(self.st, file=str(f))
        self.assertIn("all nets at assumed 0.2 mm", r["headline"])
        f2 = vbus_board("cls-route.kicad_pcb")
        r = k2.route(self.st, file=str(f2), net_classes={"Power": {"track_width": 0.5, "nets": ["VBUS", "NOPE"]}})
        self.assertNotIn("assumed 0.2 mm", r["headline"])
        self.assertIn("NOPE", r["headline"])
        self.assertEqual([u["pattern"] for u in r["unmatched_nets"]], ["NOPE"])
        doc = pcb.Pcb.load(r["file"])
        vbus = doc.net_id("/VBUS", False)
        self.assertEqual({t["w"] for t in doc.tracks() if t["net"] == vbus}, {0.5})


class Placement(unittest.TestCase):
    def test_keepouts_are_read_strictly_and_the_gap_is_the_callers(self):
        with self.assertRaises(StudioError) as e:
            place.check_keepouts([{"circle": [[0, 0], 2], "sides": "top"}])
        self.assertIn("'sides'", str(e.exception))
        with self.assertRaises(StudioError):
            place.check_keepouts([{"circle": [[0, 0], 2], "side": "upper"}])
        with self.assertRaises(StudioError):
            place.check_keepouts([{"circle": [[0, 0], -2]}])
        with self.assertRaises(StudioError):
            place.check_keepouts([{"polygon": [[0, 0], [1, 1]]}])
        doc = synth.header_to_ic()
        c = place.constraints(doc, gap=1.0)
        self.assertEqual((c.gap, c.describe()["courtyard_gap_from"]), (1.0, "given by the caller"))
        self.assertEqual(place.constraints(doc).gap, place.GAP)
        with self.assertRaises(StudioError) as e:
            place.constraints(doc, fixed={"J9": "x"})
        self.assertIn("J9", str(e.exception))

    def test_schematic_operations_are_read_strictly(self):
        with self.assertRaises(StudioError) as e:
            k2.check_ops([{"op": "net", "name": "VBUS", "pin": ["J1.1"]}])
        self.assertIn("'pin'", str(e.exception))
        with self.assertRaises(StudioError):
            k2.check_ops([{"op": "nett"}])
        with self.assertRaises(StudioError):
            k2.check_ops([{"op": "label", "name": "A", "at": [0, 0], "kind": "hier"}])
        self.assertEqual(len(k2.check_ops([{"op": "annotate"}, {"op": "net", "name": "A", "pins": ["R1.1"]}])), 2)

    def test_fab_file_options_reach_kicad_cli_or_are_refused(self):
        o = kicad_cli.check_options({"drill": {"units": "in", "separate_th": True}, "pos": {"side": "front"}})
        self.assertEqual(kicad_cli._flags("drill", o["drill"]),
                         ["--format", "excellon", "--generate-map", "--map-format", "pdf", "--excellon-units", "in",
                          "--excellon-separate-th"])
        self.assertEqual(kicad_cli._flags("pos", o["pos"])[-2:], ["--side", "front"])
        self.assertEqual(kicad_cli._flags("gerbers", {"layers": ["F.Cu", "Edge.Cuts"]}), ["--layers", "F.Cu,Edge.Cuts"])
        for bad in ({"drill": {"unit": "in"}}, {"gerber": {}}, {"pos": {"side": "top"}}, {"gerbers": {"no_x2": "yes"}}):
            with self.assertRaises(StudioError):
                kicad_cli.check_options(bad)


class Threads(unittest.TestCase):
    def test_a_fine_pitch_keeps_its_pitch(self):
        d, p, name, src = ht.tap_drill("M6x0.75")
        self.assertEqual((d, p, name), (5.25, 0.75, "M6x0.75"))
        self.assertIn("D - P", src)
        self.assertEqual(ht.tap_drill("M6")[:3], (5.0, 1.0, "M6"))                # the published coarse value
        self.assertEqual(ht.tap_drill("M6×0.75")[0], 5.25)
        with self.assertRaises(RecipeError):
            ht.thread("M6x0.8")                                                     # not an ISO 261 pitch for M6
        with self.assertRaises(RecipeError):
            ht.thread("M6x0.75", pitch_ok=False)                                     # an insert is coarse only
        self.assertEqual(ht.thread("M3x10")[:3], ("M3", 3.0, 0.5))                  # a length, as before

    def test_imperial_and_pipe_threads_are_refused_not_mapped(self):
        for s in ("1/4-20", "#6-32", "10-24", "1/8 NPT", "G1/4", "M6 UNC", "1/4 UNF"):
            with self.assertRaises(RecipeError, msg=s) as e:
                ht.thread(s)
            self.assertIn("not supported", e.exception.hint)

    def test_the_tables_reach_m20(self):
        for s in ("M8", "M10", "M12", "M14", "M16", "M18", "M20"):
            self.assertIn(s, ht.CLEARANCE)
            self.assertIn(s, ht.PITCH)
            self.assertTrue(ht.FINE_PITCHES[s])
        self.assertEqual(ht.tap_drill("M20")[:2], (17.5, 2.5))
        self.assertEqual(ht.tap_drill("M20x1.5")[0], 18.5)
        self.assertEqual(ht.CLEARANCE["M20"][1], 22.0)


class Holes(unittest.TestCase):
    def test_a_boss_keeps_the_fine_pitch_and_refuses_what_it_does_not_use(self):
        s = fh.preview("boss", size="M6x0.75", hole="tapped")["spec"]
        self.assertEqual((s["size"], s["hole_d"]), ("M6x0.75", 5.25))
        with self.assertRaises(StudioError) as e:
            fh.preview("boss", size="M3", hole_dia=3)
        self.assertIn("'hole_dia'", str(e.exception))
        with self.assertRaises(StudioError):
            fh.preview("snap_hook", size="M3")
        with self.assertRaises(StudioError):
            fh.preview("boss", size="1/4-20")
        self.assertEqual(fh.preview("boss", size="M3", hole="clearance", hole_d=3.3)["spec"]["hole_d"], 3.3)

    def test_one_insert_table(self):
        for size, row in ht.INSERTS.items():
            if not size.endswith("-short"):
                self.assertEqual(fh.INSERT[size], row[2])
                self.assertEqual(fh.preview("boss", size=size, hole="insert")["spec"]["hole_d"], row[2])
        self.assertEqual(catalog.describe({"family": "heat_insert", "size": "M3"})["mating"]["hole_d"]["value"],
                         ht.INSERTS["M3"][2])

    def test_a_picked_hole_reads_hole_and_hole_depth(self):
        o = modelling.hole_options({"hole": "tapped", "hole_depth": 6, "size": "M6", "pitch": 0.75})
        self.assertEqual((o["standard"], o["depth"], o["size"]), ("tapped", 6, "M6x0.75"))
        from form import handfeat
        sz = handfeat._hole_size(o)
        self.assertEqual((sz["d"], sz["pitch"], sz["size"]), (5.25, 0.75, "M6x0.75"))
        self.assertEqual(handfeat._hole_size({"hole": "tapped", "size": "M4"})["d"], 3.3)
        for bad in ({"radius": 2}, {"hole": "tapped", "standard": "clearance"}, {"hole": "threaded"},
                    {"depth": 4, "hole_depth": 5}, {"standard": "clearance", "pitch": 0.75}):
            with self.assertRaises(StudioError, msg=bad):
                modelling.hole_options(bad)


class StandardParts(unittest.TestCase):
    def test_an_explicit_zero_clearance_stays_zero(self):
        nut = catalog.describe({"family": "iso4032", "size": "M3", "clearance": 0})["mating"]
        s = catalog.describe({"family": "iso4032", "size": "M3"})["dims"]
        self.assertIn("2 × 0 mm", nut["pocket_af"]["source"])
        self.assertAlmostEqual(nut["pocket_af"]["value"], 5.5, places=6)
        self.assertTrue(s)
        mag = catalog.describe({"family": "magnet", "d": 6, "h": 3, "clearance": 0})["mating"]
        self.assertEqual(mag["pocket_d"]["value"], 6.0)
        self.assertEqual(catalog.describe({"family": "magnet", "d": 6, "h": 3})["mating"]["pocket_d"]["value"], 6.2)

    def test_an_unknown_spec_key_is_refused(self):
        with self.assertRaises(StudioError) as e:
            catalog.resolve({"family": "iso4762", "size": "M3", "lenght": 10})
        self.assertIn("'lenght'", str(e.exception))
        self.assertIn("length", str(e.exception))
        it = catalog.resolve({"family": "iso4762", "size": "M3", "length": 10})
        self.assertEqual(catalog.resolve(it), it)                                     # a resolved spec reads back


if __name__ == "__main__":
    unittest.main()
