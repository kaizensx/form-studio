"""The Bench rows' opened cards (form/benchcards.py) and their example pictures (scripts/bench_examples.py): every
entry has Works on, You give, You get and Needs; module needs carry the module's neutral name and a size; a row the
design has nothing for has a starter unless the reason is a setting; every picture exists, was rendered by Form
Studio from a bundled sample and is current for the samples' sources and the renderer's version."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from form import benchcards, studies  # noqa: E402
from test_studio import make_studio  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location("bench_examples", ROOT / "scripts" / "bench_examples.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fake(sid, state="never"):
    s = studies.get(sid)
    return {"id": s.id, "needs": list(s.needs), "inputs": list(s.inputs), "by": s.by, "doc": s.doc,
            "evidence": s.evidence, "state": state}


class Cards(unittest.TestCase):
    def test_every_entry_has_the_four_facts(self):
        for s in studies.registry():
            c = benchcards.card(fake(s.id))
            for k in ("works_on", "you_give", "you_get", "needs"):
                self.assertTrue(c[k], f"{s.id}: {k}")
            self.assertTrue(all("label" in n and "size" in n for n in c["needs"]), s.id)

    def test_module_needs_are_named_and_sized(self):
        c = benchcards.card(fake("strength"))
        n = [x for x in c["needs"] if x["label"] == "Strength module"]
        self.assertTrue(n and ("MB" in n[0]["size"] or "GB" in n[0]["size"]), c["needs"])
        self.assertIn("loads", c["you_give"])
        self.assertTrue(benchcards.card(fake("critique"))["you_give"].startswith("Nothing: your agent"))

    def test_a_row_with_nothing_to_work_on_starts_a_design(self):
        st = benchcards.starter(fake("game", "n/a"), {"general": {"capabilities": []}})
        self.assertIn("game asset", st["text"])
        self.assertIsNone(benchcards.starter(fake("game", "never")))
        # print studies with printing turned off: the way in is a setting, not a starter
        self.assertIsNone(benchcards.starter(fake("map.overhang", "n/a"), {"general": {"capabilities": []}}))


class NextStep(unittest.TestCase):
    """What a row's button does now (owner-fix-1): never a Run that does nothing."""

    def setUp(self):                                    # modules not installed, unless a test says so
        p = mock.patch.object(benchcards, "_installed", return_value=False)
        p.start()
        self.addCleanup(p.stop)

    def test_an_installed_module_is_never_offered_again(self):
        """A user saw "Install the Strength module" with the module installed; the study could not run because no
        source gives PETG's Poisson's ratio. With the module here, the button sets the material instead."""
        with mock.patch.object(benchcards, "_installed", return_value=True):
            why = "No source gives Poisson's ratio for PETG, and this study cannot run without it. Nothing is assumed."
            n = benchcards.next_step({**fake("strength", "unavailable"), "studies": [{"id": "s1"}], "why": why})
            self.assertEqual((n["kind"], n["label"]), ("setup", "Set the material"))
            n = benchcards.next_step({**fake("strength", "unavailable"), "studies": [{"id": "s1"}], "why": "Something odd."})
            self.assertEqual(n["kind"], "none")
            n = benchcards.next_step({**fake("print.strength", "unavailable"), "studies": []})
            self.assertNotIn("then", n)

    def test_strength_with_nothing_defined_opens_its_setup(self):
        for sid in ("strength", "print.strength"):
            n = benchcards.next_step({**fake(sid), "studies": []})
            self.assertEqual(n["kind"], "setup", sid)
            self.assertEqual(n["layers"], sid == "print.strength")
            self.assertIn("held", n["why"])
        # defined, and the module is not here: install it, named with its size
        n = benchcards.next_step({**fake("strength", "unavailable"), "studies": [{"id": "s1"}], "why": "install it"})
        self.assertEqual(n["kind"], "install")
        self.assertTrue(n["label"].startswith("Install the Strength module") and "MB" in n["label"], n)
        # nothing defined and no module: the setup first, the install next
        n = benchcards.next_step({**fake("print.strength", "unavailable"), "studies": []})
        self.assertEqual((n["kind"], n["then"]["kind"]), ("setup", "install"))
        # defined and the module here: a plain run
        self.assertEqual(benchcards.next_step({**fake("strength"), "studies": [{"id": "s1"}]})["kind"], "run")

    def test_a_missing_step_is_offered(self):
        n = benchcards.next_step({**fake("simulation", "unavailable"), "why": "Needs a current slice (run the Slice entry first)."})
        self.assertEqual((n["kind"], n.get("id")), ("run", "slice"))
        n = benchcards.next_step({**fake("photo", "unavailable"), "why": "Blender is not installed (Settings, Modules)."})
        self.assertEqual((n["kind"], n["page"]), ("settings", "software"))

    def test_nothing_to_do_says_why(self):
        n = benchcards.next_step({**fake("game", "n/a"), "why": "Only for a game asset design.", "start": {"text": "x"}})
        self.assertEqual(n["kind"], "start")
        n = benchcards.next_step({**fake("map.overhang", "n/a"), "why": "Only for a design made for 3D printing (3D printing is off, or this is a 3D model)."})
        self.assertEqual(n["kind"], "settings")
        n = benchcards.next_step({**fake("checks", "unavailable"), "why": "Something odd."})
        self.assertEqual(n, {"kind": "none", "why": "Something odd."})

    def test_every_entry_has_a_step(self):
        for s in studies.registry():
            for state in ("never", "current", "stale", "unavailable", "n/a", "failed", "running"):
                n = benchcards.next_step({**fake(s.id, state), "why": "x"})
                self.assertIn(n["kind"], ("run", "setup", "install", "settings", "start", "agent", "release", "running", "none", "open"), (s.id, state))
                if n["kind"] == "none":
                    self.assertTrue(n["why"], (s.id, state))


class RunRefusesEmpty(unittest.TestCase):
    def test_a_strength_entry_with_nothing_defined_is_refused_with_a_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = make_studio(Path(tmp))
            p = st.create("Bracket", "shelf_bracket", purpose="model")
            with self.assertRaises(Exception) as cm:
                studies.start(st, p["id"], "strength")
            self.assertIn("nothing to run yet", str(getattr(cm.exception, "public", lambda: cm.exception)()))


class Pictures(unittest.TestCase):
    def test_every_picture_is_current_and_from_a_sample(self):
        m = _script()
        man = json.loads((benchcards.ASSETS / "manifest.json").read_text(encoding="utf-8"))
        for pid in m.PICTURES:
            p = man["pictures"][pid]
            self.assertTrue((benchcards.ASSETS / p["file"]).is_file(), pid)
            self.assertEqual(p["key"], m._key(pid), f"{pid} is stale: run scripts/bench_examples.py --if-stale")
            self.assertIn("rendered by Form Studio", p["evidence"])
            self.assertIn(p["sample"], m.SOURCES if p["sample"] in m.SOURCES else __import__("form.recipes", fromlist=["registry"]).registry())
        # every entry of the Bench has a picture, and the maps' pictures are the result itself
        self.assertEqual(set(man["entries"]), {s.id for s in studies.registry()})
        self.assertTrue(man["pictures"]["map-thickness"]["result"])
        self.assertFalse(man["pictures"]["part"]["result"])
        c = benchcards.card(fake("map.thickness"))
        self.assertTrue(c["example"]["image"].endswith("map-thickness.png") and c["example"]["result"])


if __name__ == "__main__":
    unittest.main()
