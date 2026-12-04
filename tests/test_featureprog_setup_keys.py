"""A setup() edit rebuilds only the features that read a changed entry (form/featureprog.py _ctx_key), and a design's
`solids` follows its features' @feature(parts=) (derived_solids; preflight's parts rule agrees).

A feature that reads self.ctx["key"] is keyed on that entry's value, not on setup()'s code: an edit to setup() that
changes "b" rebuilds the first feature that reads "b" and those after it (their upstream changed), while a feature
before it loads from its checkpoint. A parameter setup() reads whose entries keep their values rebuilds nothing. An
entry that cannot be fingerprinted (a shape), or the whole ctx read at once, falls back to setup()'s code."""
import atexit
import os
import shutil
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix="form-setupkeys-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")

from form import config, featureprog, preflight  # noqa: E402
from form.studio import Studio  # noqa: E402

SRC = '''
from build123d import Box, Cylinder, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Setup keys"
    params = [Param("w", "Width", 40, 20, 80, 1, "mm", "form", "body"),
              Param("k", "Slot step", 40, 10, 90, 1, "mm", "form", "body"),
              Param("spare", "Spare", 1, 0, 9, 1, "mm", "form", "")]

    def setup(self, v):
        return {"a": A_VALUE, "b": round(v["k"] / 10), "c": v["spare"] * 2, "tool": TOOL}

    @feature("Body")
    def body(self, v, body):
        return Box(v["w"], v["w"], HEIGHT)

    @feature("Bore", role="interface")
    def bore(self, v, body):
        return body - Cylinder(self.ctx["a"], 40)

    @feature("Slot")
    def slot(self, v, body):
        return body - Pos(v["w"] / 2, 0, 0) * Box(10, self.ctx["b"], 40)

    @feature("Lip")
    def lip(self, v, body):
        return body + Pos(0, 0, 11) * Box(v["w"] - 10, v["w"] - 10, 2)
'''


def src(a="5.0", tool="None", slot_reads=None, height="20"):
    s = SRC.replace("A_VALUE", a).replace("TOOL", tool).replace("HEIGHT", height)
    if slot_reads:
        s = s.replace('Box(10, self.ctx["b"], 40)', slot_reads)
    return s


def _log(st, p):
    return {e["feature"]: e["status"] for e in st.rev(p)["build_log"]}


class SetupKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_only_readers_of_a_changed_entry_rebuild(self):
        st = self.st
        p = st.create_design("Setup keys", src())
        self.assertEqual(_log(st, p), {"body": "built", "bore": "built", "slot": "built", "lip": "built"})
        # "b" changes (k 40 -> 60): the bore (reads "a") loads; the slot (reads "b") and the lip on top rebuild
        p = st.update_design(st.load(p["id"]), src(), values={"k": 60})
        self.assertEqual(_log(st, p), {"body": "checkpoint", "bore": "checkpoint", "slot": "built", "lip": "built"})
        # k 60 -> 62: setup() reads k, but "b" stays 6: nothing rebuilds
        p = st.update_design(st.load(p["id"]), src(), values={"k": 62})
        self.assertEqual(_log(st, p), {"body": "checkpoint", "bore": "checkpoint", "slot": "checkpoint",
                                       "lip": "checkpoint"})
        # an entry no feature reads ("c", from spare): nothing rebuilds
        p = st.update_design(st.load(p["id"]), src(), values={"spare": 4})
        self.assertEqual(set(_log(st, p).values()), {"checkpoint"}, _log(st, p))
        # setup()'s code changes "a" only: the bore and everything after it rebuild, the body loads
        p = st.update_design(st.load(p["id"]), src(a="6.0"))
        self.assertEqual(_log(st, p), {"body": "checkpoint", "bore": "built", "slot": "built", "lip": "built"})
        # setup()'s code changes, every value the same (6.0 written as 6.0 + 1.0 - 1.0): nothing rebuilds
        p = st.update_design(st.load(p["id"]), src(a="6.0").replace("6.0", "(6.0 + 1.0 - 1.0)"))
        self.assertEqual(set(_log(st, p).values()), {"checkpoint"}, _log(st, p))

    def test_an_entry_without_a_fingerprint_falls_back_to_setup_code(self):
        st = self.st
        shape_src = src(tool="Box(1, 1, 1)", height="21", slot_reads='Box(10, 4 + 0 * self.ctx["tool"].volume, 40)')
        p = st.create_design("Setup shape", shape_src)
        self.assertEqual(set(_log(st, p).values()), {"built"})
        # setup() changes an entry the slot does not read; the slot read a shape: it rebuilds (setup()'s code)
        p = st.update_design(st.load(p["id"]), shape_src.replace('"c": v["spare"] * 2',
                                                                                         '"c": v["spare"] * 3'))
        self.assertEqual(_log(st, p), {"body": "checkpoint", "bore": "checkpoint", "slot": "built", "lip": "built"})

    def test_reading_the_whole_ctx_falls_back_to_setup_code(self):
        st = self.st
        whole = src(height="22", slot_reads='Box(10, len(list(self.ctx)) + 0.0, 40)')
        p = st.create_design("Setup whole", whole)
        p = st.update_design(st.load(p["id"]), whole.replace('"c": v["spare"] * 2', '"c": v["spare"] * 3'))
        self.assertEqual(_log(st, p), {"body": "checkpoint", "bore": "checkpoint", "slot": "built", "lip": "built"})


class Digest(unittest.TestCase):
    def test_fingerprints_are_plain_and_stable(self):
        from build123d import Axis, Location, Vector
        d = featureprog._digest
        self.assertEqual(d({"x": (1, 2.5), "y": {3}}), d({"y": {3}, "x": (1, 2.5)}))
        self.assertNotEqual(d(5), d(5.0))
        self.assertEqual(d(Vector(1, 2, 3)), d(Vector(1, 2, 3)))
        self.assertNotEqual(d(Location((1, 0, 0))), d(Location((2, 0, 0))))
        self.assertEqual(d(Axis.Z), d(Axis((0, 0, 0), (0, 0, 1))))
        with self.assertRaises(featureprog._Undigestible):
            d(object())
        with self.assertRaises(featureprog._Undigestible):
            d(list(range(featureprog.DIGEST_MAX + 5)))


PARTS = '''
from build123d import Box
from form.featureprog import FeatureDesign, feature


class Design(FeatureDesign):
    title = "Parts"
SOLIDS
    @feature("Shell", parts=1)
    def shell(self, v, body):
        return Box(10, 10, 10)

    @feature("Lid", parts=1)
    def lid(self, v, body):
        return body

    @feature("Pistons", parts=12SUP)
    def pistons(self, v, body):
        return body
'''


def _cls(solids="", sup=""):
    ns: dict = {}
    exec(compile(PARTS.replace("SOLIDS", solids).replace("SUP", sup), "<parts>", "exec"), ns)
    return ns["Design"]


class DerivedSolids(unittest.TestCase):
    def test_solids_follow_parts(self):
        self.assertEqual(_cls().solids, 14)                                  # 1 + 1 + 12
        self.assertEqual(_cls("    solids = 3\n").solids, 14)                # a stale lower count is replaced
        self.assertEqual(_cls("    solids = 14\n", ", suppressed=True").solids, 2)    # a suppressed feature adds none
        self.assertEqual(_cls("    solids = 20\n").solids, 20)               # skeleton first: parts not written yet
        self.assertEqual(_cls("    solids = 20\n", ", suppressed=True").solids, 8)

    def test_no_parts_on_the_first_feature_is_one_body(self):
        def solids(text):
            ns: dict = {}
            exec(compile(text, "<parts>", "exec"), ns)
            return ns["Design"].solids
        no_first = PARTS.replace('("Shell", parts=1)', '("Shell")')
        self.assertEqual(solids(no_first.replace("SOLIDS", "    solids = 5\n").replace("SUP", "")), 14)
        self.assertEqual(solids(no_first.replace("SOLIDS", "").replace("SUP", ", suppressed=True")), 2)
        self.assertEqual(solids(no_first.replace("SOLIDS", "    solids = 20\n").replace("SUP", "")), 20)
        nothing = no_first.replace('("Lid", parts=1)', '("Lid")').replace('parts=12SUP', '')
        self.assertEqual(solids(nothing.replace("SOLIDS", "    solids = 5\n")), 5)     # no parts= anywhere: as declared

    def test_preflight_agrees(self):
        def rows(text):
            return [f for f in preflight.check(text)["findings"] if f["rule"] == "parts"]
        lower = PARTS.replace("SOLIDS", "    solids = 3\n").replace("SUP", "")
        self.assertEqual([f["severity"] for f in rows(lower)], ["note"])
        sup = PARTS.replace("SOLIDS", "    solids = 2\n").replace("SUP", ", suppressed=True")
        self.assertEqual(rows(sup), [])
        no_first = PARTS.replace("SOLIDS", "    solids = 3\n").replace('("Shell", parts=1)', '("Shell")').replace("SUP", "")
        self.assertEqual([f["severity"] for f in rows(no_first)], ["note"])     # solids follows: 1 + 1 + 12


if __name__ == "__main__":
    unittest.main()
