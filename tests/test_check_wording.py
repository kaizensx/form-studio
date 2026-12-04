"""A check that does not pass reads as what is wrong (form/checks.worded).

t10: the gate said "Intermediate shaft moves freely: at least 1.12 mm deep at -610°" for a gear that collides. A
check's label states what passing means; when the row fails or warns, its label is the problem ("Intermediate shaft
collides: at least 1.12 mm deep at -610°") and `claim` keeps what was checked. Every generator of such rows words
its problem: assembly checks, the solid and export checks, the game-asset checks and the function checks.
"""
import inspect
import re
import unittest

from form import assembly, checks, function_checks, verdict
from form.game import validate


class Worded(unittest.TestCase):
    def test_a_failing_row_reads_as_its_problem(self):
        self.assertEqual(checks.worded("Shaft moves freely", "PASS", "Shaft collides"), {"label": "Shaft moves freely"})
        self.assertEqual(checks.worded("Shaft moves freely", "FAIL", "Shaft collides"),
                         {"label": "Shaft collides", "claim": "Shaft moves freely"})
        self.assertEqual(checks.worded("X", "WARN", {"FAIL": "a", "WARN": "b"})["label"], "b")
        self.assertEqual(checks.worded("Overall size", "FAIL"), {"label": "Overall size"})     # a neutral label stays
        self.assertEqual(checks.worded("X", "N/A", "Y"), {"label": "X"})

    def test_the_motion_check_in_the_gate(self):
        row = assembly._check("asm_motion_shaft_mid", "Intermediate shaft moves freely", "FAIL",
                              "at least 1.12 mm deep at -610°", "Cluster gear hits Output gear.",
                              problem="Intermediate shaft collides")
        v, blocking = verdict.of_checks([row])
        self.assertEqual(v, "FAIL")
        self.assertEqual(blocking, ["Intermediate shaft collides: at least 1.12 mm deep at -610° [computed]"])
        self.assertEqual(row["claim"], "Intermediate shaft moves freely")
        ok = assembly._check("asm_motion_shaft_mid", "Intermediate shaft moves freely", "PASS", "0 mm³", "",
                             problem="Intermediate shaft collides")
        self.assertEqual(ok["label"], "Intermediate shaft moves freely")

    def test_every_passing_statement_has_its_problem(self):
        """Each generator that labels a row with what passing means gives the problem wording for the rows that do
        not pass (read from the source: a new such check without one fails here)."""
        positive = re.compile(r"moves freely|do not overlap|Tool reaches|can be checked|finished in their time budget|"
                              r"Fits the build volume|STL matches|One valid solid|Export mesh is closed|Fit within|"
                              r"The GLB parses|within its triangle budget|is closed and manifold|has no flipped|has UVs|"
                              r"UVs inside|islands do not overlap|texel density is even|is the design's size|"
                              r"keeps LOD0|stays close to LOD0|is present")
        for mod in (assembly, checks, validate):
            src = inspect.getsource(mod)
            for m in re.finditer(r"(?:_check|add)\((?:[^()]|\([^()]*\))*?\)", src, re.S):
                call = m.group(0)
                first = call.split("\n")[0]
                if not positive.search(first) or re.search(r'(?:"PASS"|NA|True), [f"]', first):
                    continue                    # a neutral label, or a row always PASS (nothing to hit) or N/A
                self.assertIn("problem", call, f"{mod.__name__}: {first.strip()[:100]}")

    def test_function_checks_say_what_is_wrong(self):
        prob = function_checks._problem("Rod / Nut: thread engages", "engages", "does not engage", "engages weakly")
        self.assertEqual(prob, {"FAIL": "Rod / Nut: thread does not engage", "WARN": "Rod / Nut: thread engages weakly"})
        self.assertEqual(function_checks._problem("Ratchet locks", "locks", "does not lock", "may slip")["FAIL"],
                         "Ratchet does not lock")
        row = function_checks._row("fn_ratchet", "Ratchet locks", "FAIL", "0.1 mm engaged", "",
                                   problem={"FAIL": "Ratchet does not lock", "WARN": "Ratchet may slip"})
        self.assertEqual(row["label"], "Ratchet does not lock")

    def test_game_checks_say_what_is_wrong(self):
        r = validate.validate(b"not a glb")
        self.assertEqual(r["checks"][0]["label"], "The GLB does not parse")
        self.assertEqual(r["checks"][0]["claim"], "The GLB parses")

    def test_a_lighter_candidate_names_what_broke(self):
        from form import lighten
        base = [{"id": "asm_motion_x", "label": "Shaft moves freely", "status": "PASS", "value": "0 mm³"}]
        cand = [{"id": "asm_motion_x", "label": "Shaft collides", "claim": "Shaft moves freely", "status": "FAIL",
                 "value": "0.4 mm deep at 30°"}]
        _rows, broken = lighten._compare(base, cand)
        self.assertEqual(broken, ["Shaft collides: 0.4 mm deep at 30°"])

    def test_a_knife_edge_is_said_and_not_rounded_to_zero(self):
        """t10: "Thinnest feature: 0.00 mm" on the gearbox was real (the post clearance cut crosses the lid spigot's
        wall at a shallow angle and leaves a feather edge, B-rep 0.0022 mm), but read like a measuring fault."""
        self.assertEqual(checks._mm(0.0022), "0.002 mm")
        self.assertEqual(checks._mm(1.0), "1.00 mm")
        self.assertEqual(checks._mm(0.0), "0.00 mm")
        note = checks._edge_note({"kind": "knife_edge", "feature": "lid_spigot"})
        self.assertIn("knife edge on lid_spigot", note)
        self.assertEqual(checks._edge_note({"kind": "wall"}), "")
        rows = []
        checks._model_checks(lambda *a, **k: rows.append(a), {"bbox": None},
                             {"thin": {"t": 0.0022, "kind": "knife_edge", "feature": "lid_spigot"}, "thickness_samples": 9},
                             {"process": "cnc"}, False)
        self.assertEqual(rows[0][2:4], ("FAIL", "0.002 mm"))
        self.assertIn("knife edge on lid_spigot", rows[0][4])


if __name__ == "__main__":
    unittest.main()
