"""Design intelligence (form/intent): the intent graph, the sourced rules, the self-critique score and its safe fixes,
intent-aware edits, design tables, the repair of a failing feature, the three new preflight rules, the five MCP tools,
and apply/undo of the safe fixes as revisions.

The static parts run without a kernel; Kernel builds one exemplar and one deliberately failing feature for real
(form/intent/local.py), the way scripts/intent_bench.py measures every exemplar."""
import asyncio
import copy
import os
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FORM_SKIP_UI", "1")

from form import exemplars, preflight  # noqa: E402
from form.intent import api, bench, edits, explain, family, graph, repair, rules, score, sources  # noqa: E402

BRACKET = "gusseted_bracket"
ENCLOSURE = "electronics_enclosure"
FD = "door_wedge"                   # a FeatureDesign: the mutations append one @feature method to it


def _src(name: str) -> str:
    return exemplars.get(name)["source"]


def _fdm():
    return rules.context(purpose="print", process="fdm")


class Graph(unittest.TestCase):
    def test_roles_axes_and_frozen_fits(self):
        g = graph.of(_src(BRACKET))
        self.assertEqual(g["evidence"], "static")
        p = g["params"]
        self.assertEqual(p["width"]["role"], "width")
        self.assertEqual(p["width"]["axis"], "x")
        self.assertFalse(p["width"]["frozen"])
        self.assertEqual(p["screw"]["role"], "hole")
        self.assertTrue(p["screw"]["frozen"], "a hole is how the part meets another: edits keep it")
        self.assertIn("legs", p["width"]["features"])

    def test_values_are_the_defaults_with_overrides(self):
        g = graph.of(_src(BRACKET))
        v = graph.values_of(g)
        self.assertEqual(v["width"], 40)
        self.assertEqual(graph.values_of(g, {"width": 55})["width"], 55)

    def test_every_exemplar_reads(self):
        for name in bench.exemplar_names(include_heavy=True):
            with self.subTest(name):
                g = graph.of(_src(name))
                self.assertIsInstance(g["params"], dict)


class Rules(unittest.TestCase):
    def test_every_rule_cites_a_source(self):
        ctx = rules.context(purpose="model", process="injection")
        for r in rules.applicable(ctx) + rules.applicable(_fdm()):
            pub = r.public()
            with self.subTest(r.id):
                self.assertTrue(pub.get("source"), f"{r.id} has no source")
        for sid in sources.SOURCES:
            self.assertTrue(sources.cite(sid))

    def test_guidance_for_a_process_without_a_project(self):
        gd = api.guidance(process="fdm", purpose="print")
        self.assertIn("text", gd)
        self.assertIn("not_covered", gd)
        ids = [r.id for r in rules.applicable(_fdm())]
        self.assertIn("fdm.wall", ids)
        self.assertIn("corner.inside", ids)

    def test_the_bracket_inside_round_is_found(self):
        g = graph.of(_src(BRACKET))
        rows = rules.check(g, graph.values_of(g), _fdm())
        self.assertTrue(any(r.get("rule") == "corner.inside" for r in rows))


class Score(unittest.TestCase):
    def test_safe_fix_moves_a_free_param_inside_its_range(self):
        src = _src(BRACKET)
        g = graph.of(src)
        vals = graph.values_of(g)
        s = score.of(src, vals, _fdm())
        self.assertIn("ergonomics", s["axes"])
        self.assertEqual(s["axes"]["ergonomics"].get("score"), None, "ergonomics is not scored: no sourced table")
        score.validate_fixes(src, vals, s["fixes"])
        safe = score.combine_safe(s["fixes"])
        self.assertEqual(safe, {"root_r": 2.0})
        p = g["params"]["root_r"]
        self.assertLessEqual(p["min"], safe["root_r"])
        self.assertLessEqual(safe["root_r"], p["max"])
        self.assertNotIn("screw", safe)

    def test_editability_is_scored(self):
        src = _src(BRACKET)
        e = score.editability(src, graph.of(src))
        self.assertIn("score", e)


class Edits(unittest.TestCase):
    def test_wider_keeps_ratios_and_leaves_the_hole(self):
        g = graph.of(_src(BRACKET))
        r = edits.interpret("20 % wider", g, graph.values_of(g), _fdm())
        self.assertTrue(r["understood"])
        self.assertEqual(r["values"]["width"], 48.0)
        self.assertIn("thickness", r["values"])
        self.assertNotIn("screw", r["values"])
        self.assertTrue(any(k["param"] == "screw" for k in r["kept"]))
        self.assertTrue(all(o["op"] == "set_param" for o in r["ops"]))

    def test_keep_sizes_moves_the_driver_alone(self):
        g = graph.of(_src(BRACKET))
        r = edits.interpret("20 % wider", g, graph.values_of(g), _fdm(), keep="sizes")
        self.assertEqual(set(r["values"]), {"width"})

    def test_taller_reads_the_z_sizes(self):
        g = graph.of(_src(ENCLOSURE))
        v = graph.values_of(g)
        r = edits.interpret("a little taller", g, v, _fdm())
        self.assertTrue(r["understood"])
        self.assertGreater(r["values"]["inner_h"], v["inner_h"])

    def test_lighter_and_stronger_move_walls_opposite_ways(self):
        g = graph.of(_src(BRACKET))
        v = graph.values_of(g)
        up = edits.interpret("stronger", g, v, _fdm())["values"]
        down = edits.interpret("lighter", g, v, _fdm())["values"]
        self.assertGreater(up["thickness"], v["thickness"])
        self.assertLess(down["thickness"], v["thickness"])

    def test_a_direction_the_design_has_no_parameter_for_is_not_guessed(self):
        g = graph.of(_src(BRACKET))
        r = edits.interpret("a little taller", g, graph.values_of(g), _fdm())
        self.assertFalse(r["understood"])
        self.assertEqual(r["changes"], [])


class FamilyAndExplain(unittest.TestCase):
    def test_scaled_rows_are_checked_never_dropped(self):
        src = _src(BRACKET)
        v = graph.values_of(graph.of(src))
        t = family.table(src, v, scales={"S": 0.8, "L": 1.25}, ctx=_fdm())
        self.assertEqual([r["name"] for r in t["rows"]], ["S", "L"])
        s = t["rows"][0]
        self.assertEqual(s["values"]["screw"], v["screw"], "a fit stays when the family scales")
        self.assertEqual(s["values"]["width"], 32.0)
        self.assertTrue(any("corner.inside" in x for x in s["rules"]))

    def test_explain_says_what_the_source_holds(self):
        src = _src(BRACKET)
        x = explain.explain(src, graph.values_of(graph.of(src)), _fdm(), BRACKET)
        for k in ("text", "steps", "meets", "rules"):
            self.assertIn(k, x)
        self.assertTrue(x["text"])


class RepairCandidates(unittest.TestCase):
    def _fillet(self):
        return bench.mutate(_src(FD), "fillet_too_big", [40, 80, 70])

    def test_fillet_rewrites_in_order(self):
        c = repair.candidates(self._fillet(), "mutation", {"diagnosis": {"operation": "fillet"}})
        self.assertEqual([x["id"] for x in c], ["safe_fillet", "half_radius", "quarter_radius"])
        self.assertIn("craft.safe_fillet", c[0]["source"])
        self.assertEqual(c[0]["op"]["op"], "replace")
        self.assertEqual(c[0]["op"]["feature"], "mutation")

    def test_no_known_rewrite_is_said(self):
        r = repair.run(self._fillet(), "mutation", {"diagnosis": {"operation": "sweep"}},
                       build=lambda s: (_ for _ in ()).throw(AssertionError("must not build")))
        self.assertFalse(r["fixed"])
        self.assertEqual(r["tried"], [])

    def test_stops_at_the_first_that_builds(self):
        calls = []

        def build(s):
            calls.append(s)
            return len(calls) == 2, None
        r = repair.run(self._fillet(), "mutation", {"diagnosis": {"operation": "fillet"}}, build)
        self.assertTrue(r["fixed"])
        self.assertEqual(r["strategy"], "half_radius")
        self.assertEqual(len(calls), 2)

    def test_a_split_reads_the_operation_from_the_code(self):
        self.assertEqual(repair.operation_of({"operation": "python", "message": "left no solid"}, ""), "fuse")


class Preflight(unittest.TestCase):
    def _new(self, src: str, of: str = FD) -> set:
        base = {preflight.key(x) for x in preflight.check(_src(of))["findings"]}
        return {x["rule"] for x in preflight.check(src)["findings"]
                if preflight.key(x) not in base and x["severity"] in ("error", "warn")}

    def test_zero_box_is_degenerate(self):
        self.assertIn("degenerate", self._new(bench.mutate_code(_src(FD), bench.PF_MUTATIONS["zero_box"])))

    def test_fillet_bigger_than_its_primitive(self):
        src = bench.mutate_code(_src(FD), bench.PF_MUTATIONS["fillet_on_primitive"])
        self.assertIn("fillet_size", self._new(src))

    def test_default_outside_its_range(self):
        src = _src(BRACKET).replace('Param("width", "Width", 40, 32, 80', 'Param("width", "Width", 90, 32, 80', 1)
        self.assertNotEqual(src, _src(BRACKET), "the exemplar's width Param moved: update this test")
        self.assertIn("param_ranges", self._new(src, of=BRACKET))

    def test_no_false_alarms_on_the_exemplars(self):
        for name in bench.exemplar_names(include_heavy=True):
            with self.subTest(name):
                f = preflight.check(_src(name))["findings"]
                self.assertEqual([x["message"] for x in f if x["rule"] in bench.NEW_PREFLIGHT], [])


class FakeStudio:
    """Just enough of a Studio for api.rules / api.undo / api.edit: revisions in memory, no kernel."""

    def __init__(self, source: str, values: dict):
        self.source = source
        self.p = {"id": "p1", "name": "bracket", "head": 1, "purpose": "print",
                  "revisions": [{"n": 1, "values": dict(values)}]}

    def load(self, pid):
        return copy.deepcopy(self.p)

    def save(self, p):
        self.p = copy.deepcopy(p)

    @contextmanager
    def lock(self, pid):
        yield

    def source_text(self, p):
        return self.source

    def rev(self, p):
        return next(r for r in p["revisions"] if r["n"] == p["head"])

    def commit(self, p, values, note="", origin="", expect_head=None):
        if expect_head is not None and expect_head != self.p["head"]:
            raise RuntimeError("stale")
        n = self.p["head"] + 1
        self.p["revisions"].append({"n": n, "values": {**self.rev(self.p)["values"], **values}, "note": note})
        self.p["head"] = n
        return copy.deepcopy(self.p)


class ApplyUndo(unittest.TestCase):
    def setUp(self):
        src = _src(BRACKET)
        self.st = FakeStudio(src, graph.values_of(graph.of(src)))

    def test_safe_fixes_are_one_revision_and_undo_alone(self):
        r = api.rules(self.st, "p1", process="fdm", measure=False, apply=True)
        self.assertEqual(r["applied"]["rev"], 2)
        self.assertEqual(r["applied"]["changes"], {"root_r": 2.0})
        self.assertEqual(self.st.p["revisions"][-1]["intent"]["kind"], "fixes")
        u = api.undo(self.st, "p1", "corner.inside")
        self.assertEqual(u["restored"], {"root_r": 1.0})
        self.assertEqual(self.st.p["head"], 3)
        self.assertEqual(self.st.rev(self.st.p)["values"]["root_r"], 1.0)

    def test_undo_without_fixes_is_refused(self):
        from form.studio import StudioError
        with self.assertRaises(StudioError):
            api.undo(self.st, "p1")

    def test_stale_head_is_refused(self):
        with self.assertRaises(RuntimeError):
            api.rules(self.st, "p1", process="fdm", measure=False, apply=True, expect_head=0)

    def test_intent_edit_applies_as_a_revision(self):
        r = api.edit(self.st, "p1", "20 % wider", apply=True)
        self.assertEqual(r["applied"]["rev"], 2)
        self.assertEqual(self.st.rev(self.st.p)["values"]["width"], 48.0)


class McpTools(unittest.TestCase):
    def test_the_five_tools_are_registered(self):
        from form import mcp_server
        names = {t.name for t in asyncio.run(mcp_server.build().list_tools())}
        for n in ("design_rules", "intent_edit", "explain_design", "repair_feature", "design_table"):
            self.assertIn(n, names)

    def test_instructions_fit(self):
        from form import mcp_server
        self.assertLessEqual(len(mcp_server.build().instructions or ""), 4096)


class Kernel(unittest.TestCase):
    """Real builds: the bracket's safe fix still builds and its smallest section modulus does not fall; a fillet
    wider than the part and a boss across a 0.02 mm gap fail as given, and a rewrite builds each."""

    def test_safe_fix_builds_and_scores_higher(self):
        from form.intent import local
        src = _src(BRACKET)
        b = local.build(src, metrics=True, section=True)
        self.assertTrue(b["ok"], b.get("error"))
        s = score.of(src, b["values"], _fdm(), metrics=b["metrics"], section=b.get("section"))
        score.validate_fixes(src, b["values"], s["fixes"])
        safe = score.combine_safe(s["fixes"])
        self.assertEqual(safe, {"root_r": 2.0})
        b2 = local.build(src, {**b["values"], **safe}, metrics=True, section=True)
        self.assertTrue(b2["ok"], b2.get("error"))
        s2 = score.of(src, b2["values"], _fdm(), metrics=b2["metrics"], section=b2.get("section"))
        self.assertGreaterEqual(s2["overall"], s["overall"])
        self.assertGreaterEqual(b2["section"]["S_min_mm3"], b["section"]["S_min_mm3"])

    def test_a_failing_fillet_and_fuse_are_repaired(self):
        rows = bench.repair_suite(["i_beam"], log=lambda *a: None, kinds=("fillet_too_big", "fuse_gap"))
        self.assertEqual([r["kind"] for r in rows], ["fillet_too_big", "fuse_gap"])
        for r in rows:
            self.assertTrue(r["fails_as_given"], r)
            self.assertTrue(r["repaired"], r)
        self.assertEqual([r["strategy"] for r in rows], ["safe_fillet", "safe_union"])

    def test_a_build_past_the_limit_is_killed_and_counted_as_failed(self):
        hang = "import time\ntime.sleep(60)\n"           # loads forever: the worker is killed and replaced
        r = bench._timed_build(hang, timeout=1)
        self.assertFalse(r["ok"])
        self.assertTrue(r["timeout"])
        self.assertFalse(bench._timed_build("not python (", timeout=60)["ok"])
        bench._WORKER.close()


if __name__ == "__main__":
    unittest.main()
