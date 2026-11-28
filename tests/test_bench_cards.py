"""The Bench rows' opened cards (form/benchcards.py) and their example pictures (scripts/bench_examples.py): every
entry has Works on, You give, You get and Needs; module needs carry the module's neutral name and a size; a row the
design has nothing for has a starter unless the reason is a setting; every picture exists, was rendered by Form
Studio from a bundled sample and is current for the samples' sources and the renderer's version."""
import importlib.util
import json
import unittest
from pathlib import Path

from form import benchcards, studies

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
