"""Bench rows that must never be a dead end: what a row says it can do is what it does.

Each test is one way a row of Studies, manufacturing or printing sent a person in a circle: a strength study that
could only be added to and never changed, a Run that failed without the module or ended "done" with nothing to work
on, a second solver started on the same study, a report stale the moment it was made, a bend order that broke on a
part with no bends, a thermal result scaled as if it were linear, a warp risk that failed with tool arguments."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from form import benchcards, materials, resultview, studies  # noqa: E402
from form.studio import StudioError  # noqa: E402
from test_studio import make_studio  # noqa: E402

ALU = "AL-6061"
STATIC = {"kind": "static", "material": ALU, "fixtures": [{"type": "fixed", "faces": [[33, 20, 3]]}],
          "loads": [{"type": "force", "faces": [[3, 20, 45]], "vector": [0, 0, -200]}]}


def row(st, pid, sid):
    return next(x for x in studies.listing(st, st.load(pid))["entries"] if x["id"] == sid)


class Catalogue(unittest.TestCase):
    def test_every_missing_mechanical_value_is_named(self):
        """Alloy steel 4140 has no Young's modulus or Poisson's ratio in the library and was reported as sourced;
        the woods and PTFE lack Young's modulus, which the setup never asked for."""
        cat = {m["id"]: m for m in materials.catalogue()["materials"]}
        self.assertEqual(cat["STEEL-4140"]["mech_missing"], ["E", "poisson"])
        self.assertFalse(cat["STEEL-4140"]["poisson_sourced"])
        self.assertEqual(cat["OAK"]["mech_missing"], ["E", "poisson"])
        self.assertEqual(cat["PTFE"]["mech_missing"], ["E"])
        self.assertEqual(cat["PETG"]["mech_missing"], ["poisson"])
        self.assertEqual(cat[ALU]["mech_missing"], [])
        self.assertEqual(cat["PLA"]["mech_missing"], [])

    def test_given_values_with_their_source_make_the_study_runnable(self):
        from form.fea import material
        m = material.resolve({"key": "OAK", "E_GPa": 11, "poisson": 0.35, "source": "a datasheet, p. 2"})
        self.assertEqual((m["E"], m["nu"]), (11000.0, 0.35))
        self.assertEqual(m["sources"]["E"]["source"], "a datasheet, p. 2")


class Steps(unittest.TestCase):
    """next_step: the button and the sentence beside it are the same step."""

    def setUp(self):
        p = mock.patch.object(benchcards, "_installed", return_value=False)
        p.start()
        self.addCleanup(p.stop)

    def fake(self, sid, state, **kw):
        s = studies.get(sid)
        return {"id": s.id, "needs": list(s.needs), "inputs": list(s.inputs), "by": s.by, "state": state, **kw}

    def test_a_material_reason_is_the_material_step_with_the_install_after_it(self):
        why = "No material is set for the design, and a strength study needs one."
        n = benchcards.next_step(self.fake("strength", "unavailable", why=why, studies=[{"id": "s1"}], edit="s1"))
        self.assertEqual((n["kind"], n["label"], n["edit"]), ("setup", "Set the material", "s1"))
        self.assertEqual(n["then"]["kind"], "install")
        self.assertNotIn("material", n["then"]["why"].lower())
        # the install step alone says its own reason, never a material one
        n = benchcards.next_step(self.fake("strength", "unavailable", why="", studies=[{"id": "s1"}]))
        self.assertEqual(n["kind"], "install")
        self.assertIn("not installed", n["why"])

    def test_nothing_to_work_on_is_never_a_run(self):
        for sid in ("stack", "lattice", "scan_check", "texture"):
            n = benchcards.next_step(self.fake(sid, "never", empty=True, why="No stack is defined yet."))
            self.assertEqual(n["kind"], "none", sid)
            self.assertTrue(n["why"])
        n = benchcards.next_step(self.fake("inverse", "never", empty=True, setup="strength", why="It needs a study."))
        self.assertEqual((n["kind"], n["setup"]), ("setup", "strength"))

    def test_the_warp_risk_without_a_material_opens_the_material(self):
        why = ("No material is set for this design, and the warp risk is read from the material's shrinkage. "
               "Set the material it is printed in.")
        n = benchcards.next_step(self.fake("print.warp", "unavailable", why=why))
        self.assertEqual((n["kind"], n["id"]), ("open", "materials"))


class Rows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.st = make_studio(Path(cls.tmp.name))
        cls.pid = cls.st.create("Bracket", "shelf_bracket", purpose="model")["id"]
        cls.print_pid = cls.st.create("Clip", "shelf_bracket", purpose="print")["id"]

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.shutdown()
        cls.tmp.cleanup()

    def tearDown(self):
        from form.fea import study
        p = self.st.load(self.pid)
        for d in study.definitions(p):
            study.remove(self.st, self.st.load(self.pid), d["id"])

    def test_a_study_that_cannot_run_is_changed_in_place_not_added_to(self):
        """The design's material changed to one with no sourced Poisson's ratio: "Set the material" opened an empty
        setup whose Save added a second study, and the row stayed "Set the material" for ever."""
        from form.fea import study
        d = study.define(self.st, self.st.load(self.pid), {**STATIC, "material": "PETG"}, by="you")
        with mock.patch.object(benchcards, "_installed", return_value=True):
            e = row(self.st, self.pid, "strength")
        self.assertEqual(e["state"], "unavailable")
        self.assertEqual((e["next"]["kind"], e["next"]["edit"]), ("setup", d["id"]))
        self.assertEqual(e["studies"][0]["definition"]["fixtures"], d["fixtures"])      # what the setup starts from
        # the setup saves the same study with the value given (POST strength_define with its id)
        study.define(self.st, self.st.load(self.pid), {**STATIC, "material": {"key": "PETG", "poisson": 0.38,
                                                                              "source": "datasheet"}}, by="you", sid=d["id"])
        p = self.st.load(self.pid)
        self.assertEqual(len(study.definitions(p)), 1)
        s = study.state(self.st, p, d["id"])
        self.assertIn("key", s)                                         # it can be keyed now: the material is whole
        self.assertNotIn("Poisson", s.get("why") or "")

    def test_without_the_module_a_defined_study_offers_the_install(self):
        from form import fea
        from form.fea import study
        study.define(self.st, self.st.load(self.pid), STATIC, by="you")
        with mock.patch.object(study, "python", lambda cfg=None: None), \
                mock.patch.object(fea, "python", lambda cfg=None: None), \
                mock.patch.object(benchcards, "_installed", return_value=False):
            e = row(self.st, self.pid, "strength")
            self.assertEqual(e["state"], "unavailable")
            self.assertEqual(e["next"]["kind"], "install")
            with self.assertRaises(StudioError) as cm:                 # refused with the reason, no failing job
                studies.start(self.st, self.pid, "strength")
            self.assertIn("cannot run yet", str(cm.exception))

    def test_a_running_study_is_said_and_never_started_twice_and_stops(self):
        from form import fea
        from form.fea import study
        study.define(self.st, self.st.load(self.pid), STATIC, by="you")
        calls, stopped = [], []

        def slow(st, pid, sid, force=False, on_progress=None, cancelled=None):
            calls.append(sid)
            t0 = time.time()
            while time.time() - t0 < 20:
                if cancelled and cancelled():
                    stopped.append(sid)
                    raise StudioError("Cancelled. No result was stored.", status=409, kind="cancelled")
                time.sleep(0.05)
            return False
        here = lambda cfg=None: Path(sys.executable)                    # noqa: E731
        with mock.patch.object(study, "python", here), mock.patch.object(fea, "python", here), \
                mock.patch.object(study, "_run", slow):
            a = studies.start(self.st, self.pid, "strength")["job"]
            deadline = time.time() + 10
            while not calls and time.time() < deadline:
                time.sleep(0.05)
            e = row(self.st, self.pid, "strength")
            self.assertEqual((e["state"], e.get("job")), ("running", a))
            self.assertEqual(e["next"]["kind"], "running")
            b = studies.start(self.st, self.pid, "strength", force=True)
            self.assertEqual(b, {"job": a, "running": True})
            self.assertEqual(len(calls), 1)
            # a second solve of the same study, from anywhere, is refused while the first runs
            with self.assertRaises(StudioError):
                study.run(self.st, self.pid, study.definitions(self.st.load(self.pid))[0]["id"])
            self.assertTrue(self.st.cancel_job(a))
            deadline = time.time() + 10
            while self.st.jobs.get(a)["state"] == "running" and time.time() < deadline:
                time.sleep(0.05)
        self.assertEqual(self.st.jobs.get(a)["state"], "cancelled")
        self.assertEqual(len(stopped), 1)
        self.assertNotEqual(row(self.st, self.pid, "strength")["state"], "failed")

    def test_rows_with_nothing_to_work_on_refuse_to_run(self):
        for sid in ("stack", "lattice", "scan_check", "texture"):
            e = row(self.st, self.pid, sid)
            if e["state"] == "n/a":
                continue
            self.assertEqual(e["next"]["kind"], "none", sid)
            self.assertNotIn("(", e["next"]["why"].split(".")[0], sid)     # words, not a tool call
            with self.assertRaises(StudioError) as cm:
                studies.start(self.st, self.pid, sid)
            self.assertIn("nothing to run yet", str(cm.exception))

    def test_the_results_report_is_current_after_it_runs(self):
        studies.start(self.st, self.pid, "report", wait=True)
        e = row(self.st, self.pid, "report")
        self.assertEqual(e["state"], "current", e)
        studies.start(self.st, self.pid, "report", wait=True, force=True)
        self.assertEqual(row(self.st, self.pid, "report")["state"], "current")

    def test_a_bend_order_with_no_bends_says_so(self):
        from form.sheet import brake
        r = brake.bend_order({"bends": []})
        self.assertEqual((r["headline"], bool(r["evidence"])), ("No bends: nothing to order.", True))
        try:
            out = studies.start(self.st, self.pid, "sheet_bend_order", wait=True)
        except StudioError:
            return                                       # it does not unfold here: refused, not a KeyError
        e = out["entry"]
        self.assertNotIn("KeyError", str(e.get("error")))

    def test_the_warp_risk_names_the_material_step(self):
        e = row(self.st, self.print_pid, "print.warp")
        if e["state"] == "n/a":
            self.skipTest("printing is off in this configuration")
        self.assertEqual(e["state"], "unavailable")
        self.assertEqual((e["next"]["kind"], e["next"]["id"]), ("open", "materials"))
        self.assertNotIn("alpha_per_K", e["why"])
        from form.printphys import warp
        for m in ("TPU", "PLA-CF", "PETG-CF", "PA-CF"):
            self.assertIn("No source gives", warp.missing_for(m), m)
        self.assertEqual(warp.missing_for("PLA"), "")


class ThermalVerdict(unittest.TestCase):
    def test_a_thermal_stress_result_is_not_scaled_with_the_loads(self):
        """The engine reports a thermal stress study as kind "static"; its stress comes from the temperature field
        and does not scale with the loads, so the verdict has no load-scale slider."""
        from form.fea import study
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "f.json"
            fp.write_text("{}", encoding="utf-8")
            res = {"kind": "static", "thermal": {"reference_C": 20}, "converged": True, "rev": 1,
                   "safety_factor": {"value": 2.0, "low": 1.9}, "peak_von_mises_MPa": 40, "definition": {}}
            for kind, linear in (("thermal_stress", False), ("static", True)):
                r = dict(res) if kind == "thermal_stress" else {k: v for k, v in res.items() if k != "thermal"}
                rows = [{"id": "s1", "kind": kind, "state": "current", "name": kind}]
                with mock.patch.object(study, "listing", lambda st, p: rows), \
                        mock.patch.object(study, "result", lambda st, p, sid, stale_ok=True: {"result": r}), \
                        mock.patch.object(study, "field_path", lambda st, p, sid: fp):
                    out = resultview._strength(None, {}, {}, {})
                self.assertIs(out["linear"], linear, kind)


if __name__ == "__main__":
    unittest.main()
