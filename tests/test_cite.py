"""Sources are read from the tool log (form/cite.py): which calls are sources, their evidence class, the figures."""
import json
import unittest

from form import cite
from form.app.markdown import to_html


class Cite(unittest.TestCase):
    def test_class_comes_from_the_result(self):
        s = cite.source_of("strength_study", "project=p load_n=250", json.dumps({"study": "Strength, static", "rev": 7,
                           "headline": "Peak stress 14.2 MPa", "evidence": "simulated; linear static"}), True)
        self.assertEqual((s["title"], s["how"], s["figures"]), ("Strength, static on r07", "simulated", ["14.2"]))

    def test_class_by_nature(self):
        s = cite.source_of("read_document", "path=/x/ab12cd-nema ics16.pdf page=4", "{}", True)
        self.assertEqual((s["title"], s["how"]), ("nema ics16.pdf, page 4", "opened"))
        self.assertEqual(cite.source_of("fetch_link", "url=https://example.org/a.pdf", "ok", True)["title"], "example.org")

    def test_nothing_is_invented(self):
        self.assertIsNone(cite.source_of("design_guide", "topic=core", '{"text": "computed things"}', True))      # not a source tool
        self.assertIsNone(cite.source_of("strength_study", "", "{}", True))                                       # names no class
        self.assertIsNone(cite.source_of("strength_study", "", '{"evidence": "simulated"}', False))               # failed
        self.assertIsNone(cite.source_of("ask_measurement", "", '{"answered": false}', True))                     # nobody measured

    def test_a_measurement_needs_a_value(self):
        s = cite.source_of("ask_measurement", "param=width", '{"answered": true, "value": 71.4}', True)
        self.assertEqual((s["how"], s["figures"]), ("measured", ["71.4"]))

    def test_another_word_is_kept_as_it_is(self):
        self.assertEqual(cite.source_of("get_project", "", '{"evidence": "heuristic"}', True)["how"], "heuristic")

    def test_figures(self):
        self.assertEqual(cite.figures("6061-T6 yields 276.0 MPa at 20 C, r07, 1200 rpm, 3 of 4"), ["276.0", "1200"])

    def test_marks_only_numbers_that_stand_in_a_result(self):
        h = to_html("Peak 14.2 MPa against 276.0 MPa at 250 N; 14.2 again.", {"cites": [[1, ["14.2"]], [2, ["276.0"]]]})
        self.assertEqual(h.count("<sup>"), 2)
        self.assertIn("14.2&nbsp;MPa&nbsp;</span><sup>", h)
        self.assertIn("276.0&nbsp;MPa&nbsp;</span><sup>", h)
        self.assertEqual(h.count("&nbsp;14.2&nbsp;MPa&nbsp;"), 1)          # the unit goes with the first only where it is written
        self.assertEqual(h.count("background-color"), 3)                    # every figure of a source is set as one; 250 is not
        self.assertNotIn("250 N<sup>", h)
        self.assertNotIn("<sup>", to_html("Peak 14.2 MPa"))

    def test_rows_without_a_number(self):
        src = {"t": "result", "source": {"title": "nema17.pdf, page 4", "how": "opened", "figures": []}}
        user = {"t": "user", "text": "see https://example.org/x and the drawing", "attachments": [
            {"name": "nema17.pdf", "kind": "pdf"}, {"name": "photo.jpg", "kind": "image"}, {"name": "rail.step", "kind": "cad"}]}
        rows = cite.extra_rows([user, src, {"t": "text", "text": "It is 31.0 mm."}])
        self.assertEqual(rows, [{"title": "rail.step", "how": "not opened"}, {"title": "example.org", "how": "not opened"}])
        again = dict(user, text="and now?")
        rows = cite.extra_rows([user, src, {"t": "end"}, again, {"t": "text", "text": "Yield is 276.0 MPa."}])
        self.assertEqual(rows, [{"title": "nema17.pdf", "how": "opened earlier"}, {"title": "rail.step", "how": "not opened"},
                                {"title": "No tool result is behind this reply's figures", "how": "model knowledge"}])
        self.assertEqual(cite.extra_rows([{"t": "user", "text": "hello"}, {"t": "text", "text": "Hello, what shall we make?"}]), [])

    def test_grouped_and_rounded_figures_stand_in_a_result(self):
        self.assertEqual(cite.figures("LOD0 7,960 of 8,000 and 12\u202f500; 1,592 tris", prose=True), ["7960", "8000", "12500", "1592"])
        self.assertEqual(cite.figures('{"budgets": [8000,4000,1600], "lod": [7960, 3980]}'), ["8000", "4000", "1600", "7960", "3980"])
        self.assertTrue(cite.stands_in("7,960", ["7960"]))
        self.assertTrue(cite.stands_in("276.0", ["276"]))
        self.assertTrue(cite.stands_in("0.84", ["0.8432"]))          # the result's value, rounded as the reply writes it
        self.assertFalse(cite.stands_in("120", ["119.6"]))           # never rounded to a whole number
        self.assertFalse(cite.stands_in("0.85", ["0.8432"]))
        h = to_html("| Level | Triangles |\n|---|---|\n| LOD0 | 7,960 |", {"cites": [[1, ["7960"]]]})
        self.assertIn("7,960", h)
        self.assertEqual(h.count("<sup>"), 1)

    def test_figures_of_any_tool_result_are_not_model_knowledge(self):
        """A reply whose figures come from a result that is not a numbered source (edit_design, a game asset of an
        older log) is never labelled model knowledge; one whose figures stand in no result still is."""
        user = {"t": "user", "text": "make the walls thicker and give me the LODs"}
        edit = {"t": "result", "ok": True, "name": "edit_design", "text": '{"head": 6, "changed": [...]}',
                "figures": ["103065.86", "1.12", "7960", "3980"]}
        reply = {"t": "text", "text": "| LOD0 | 7,960 |\n| LOD1 | 3,980 |\nWall 4 \u2192 5 mm, collision 1.12 mm deep."}
        self.assertEqual(cite.extra_rows([user, edit, reply]), [])
        made_up = {"t": "text", "text": "Yield is 276.0 MPa and 1,250 N."}
        self.assertEqual(cite.extra_rows([user, edit, made_up]),
                         [{"title": "No tool result is behind this reply's figures", "how": "model knowledge"}])
        failed = dict(edit, ok=False)
        self.assertEqual(len(cite.extra_rows([user, failed, reply])), 1)       # a failed call is no basis
        self.assertEqual(cite.source_of("game_asset", "project=m", '{"rev": 2, "lods": [{"tris": 7960}]}', True)["how"], "computed")
        self.assertEqual(cite.source_of("compare_revisions", "", '{"a": 5, "b": 7, "changes": ["Wall: 4 -> 5 mm"]}', True)["how"], "computed")

    def test_plan_and_hand_edits(self):
        self.assertEqual(cite.plan_steps(json.dumps({"steps": [{"label": "Base  plate"}, "Upright", {"x": 1}]})), ["Base plate", "Upright"])
        self.assertEqual(cite.plan_steps("not json"), [])
        full = json.dumps({"brief": "b1", "contract": {"assertions": [
            {"id": "c1", "kind": "bbox", "text": "size 80 x 60 x 20 mm (any orientation)", "provenance": {"basis": "stated"}},
            {"id": "c2", "kind": "min_wall", "text": "walls at least 2.4 mm", "provenance": {"basis": "assumed"}},
            {"id": "c3", "kind": "thread"}]}})
        self.assertEqual(cite.brief_requirements(full), [
            {"kind": "bbox", "text": "size 80 x 60 x 20 mm (any orientation)", "how": "specified", "size": [80.0, 60.0, 20.0]},
            {"kind": "min_wall", "text": "walls at least 2.4 mm", "how": "assumed"}])
        self.assertEqual(cite.brief_requirements("not json"), [])
        ev = [{"t": "act", "by": "You", "text": "old", "change": {"to": 2}}, {"t": "end"},
              {"t": "act", "by": "You", "text": "Added Fillet 1: 2 edges", "change": {"to": 3}}, {"t": "act", "by": "codex", "text": "x"}]
        self.assertEqual(cite.hand_edits(ev), [{"text": "Added Fillet 1: 2 edges", "to": 3}])
        self.assertIn("- Added Fillet 1: 2 edges (r03)", cite.hand_note(ev))
        self.assertEqual(cite.hand_note([{"t": "end"}]), "")


if __name__ == "__main__":
    unittest.main()
