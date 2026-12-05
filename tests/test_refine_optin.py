"""Refinement is asked for, never imposed (WP2): automatic refinement is off by default (and a studio.toml that never
set it reads as off, one that set it keeps its value); create_design starts no refine job; proposals leave the head
as it is; apply lands exactly the named proposals; the brief's proof sheet is a gate (a regression is never kept);
automatic runs keep unlabelled features frozen and never run the operators that add parts or paint; no style is
inferred. The engine parts run on stubs (no kernel); the MCP part builds a real design in a temporary folder."""
import asyncio
import atexit
import contextlib
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))          # imports test_refine_engine, its sibling
os.environ.setdefault("FORM_SKIP_UI", "1")
TMP = tempfile.mkdtemp(prefix="form-refine-optin-")
atexit.register(shutil.rmtree, TMP, True)
os.environ.setdefault("FORM_DATA", TMP)
os.environ["FORM_REFINE_LOCAL"] = "1"          # never hand a job to an app that happens to be running

from form import config  # noqa: E402
from form.refine import Design, engine, jobs, parse_features  # noqa: E402
from form.refine.ledger import Ledger  # noqa: E402
from form.studio import StudioError  # noqa: E402
from test_refine_engine import SOURCE, StubEvaluator, StubOp  # noqa: E402

LABELLED = SOURCE.replace('@feature("Body")', '@feature("Body", role="structure")')


class FakeStudio:
    """What propose / apply / refine read and write of a Studio, in memory (revisions) and in a folder (proposals)."""

    def __init__(self, src=SOURCE, contract=None):
        self.root = Path(tempfile.mkdtemp(dir=TMP))
        self.cfg = {}
        self.p = {"id": "part", "name": "Part", "head": 1, "purpose": "model",
                  "revisions": [{"n": 1, "source": src, "values": {}, "origin": "agent", "note": "made"}]}
        if contract:
            self.p["design"] = {"contract": contract}

    def load(self, pid):
        return copy.deepcopy(self.p)

    def save(self, p):
        self.p = copy.deepcopy(p)

    def lock(self, pid):
        return contextlib.nullcontext()

    def dir(self, pid):
        d = self.root / pid
        d.mkdir(parents=True, exist_ok=True)
        return d

    def rev(self, p, n=None):
        n = n or p["head"]
        return next(r for r in p["revisions"] if r["n"] == n)

    def source_text(self, p, n=None):
        return self.rev(p, n)["source"]

    def update_design(self, p, source, note="", values=None, origin="agent", expect_head=None, language=None, **kw):
        if expect_head is not None and expect_head != self.p["head"]:
            raise StudioError("moved on", status=409, head=self.p["head"])
        n = self.p["head"] + 1
        self.p["revisions"].append({"n": n, "source": source, "values": {}, "origin": origin, "note": note})
        self.p["head"] = n
        return copy.deepcopy(self.p)

    def activity(self, *a, **kw):
        pass


def stub_prepare(src=SOURCE):
    def prepare(st, pid, refine=None, style=None, game=None, auto=False):
        p = st.load(pid)
        on, why = engine.enabled(st.cfg, st.source_text(p), engine.asked(p, refine), False)
        if not on:
            return None, None, why
        feats = parse_features(st.source_text(p))
        unl = {k for k, f in feats.items() if f.get("role") != "refine" and not f.get("role_given", True)}
        d = Design(source=st.source_text(p), purpose="model", features=feats, head=p["head"],
                   style=engine.style_of(p, style), also_frozen=unl if auto else set())
        return d, StubEvaluator(), ""
    return prepare


OPS = [StubOp("op_a", ["silhouette"], {"silhouette": 0.3}),
       StubOp("op_b", ["edge_hierarchy"], {"edge_hierarchy": 0.4}),
       StubOp("op_bad", ["touch_points"], {"touch_points": 0.3}, breaks="frozen")]


class Defaults(unittest.TestCase):
    def test_automatic_refinement_is_off_by_default(self):
        self.assertIs(config.DEFAULTS["refine"]["enabled"], False)
        self.assertFalse(engine.automatic_setting({}))
        self.assertFalse(engine.automatic_setting(config.DEFAULTS))

    def test_a_file_that_never_set_it_reads_off_and_an_explicit_choice_is_kept(self):
        d = Path(tempfile.mkdtemp(dir=TMP))
        cases = {"": False, "[refine]\ngame = true\n": False, "[refine]\nenabled = true\n": True,
                 "[refine]\nenabled = false\n": False}
        old = os.environ.get("FORM_CONFIG")
        try:
            for i, (text, want) in enumerate(cases.items()):
                f = d / f"s{i}" / "studio.toml"
                f.parent.mkdir()
                f.write_text("[data]\ndir = \"x\"\n" + text, encoding="utf-8")
                os.environ["FORM_CONFIG"] = str(f)
                self.assertIs(engine.automatic_setting(config.load()), want, text)
        finally:
            if old is None:
                os.environ.pop("FORM_CONFIG", None)
            else:
                os.environ["FORM_CONFIG"] = old

    def test_no_job_after_a_build_unless_turned_on(self):
        st = FakeStudio()
        self.assertIsNone(jobs.after_design(st, "part"))
        rec = jobs._read(st, "part")
        self.assertEqual(rec["state"], "off")
        self.assertIn("automatic refinement is off", rec["why"])
        self.assertEqual(st.p["head"], 1)

    def test_create_design_defaults_to_off(self):
        import inspect
        from form import mcp_server
        src = inspect.getsource(mcp_server.build)
        self.assertIn('refine: str = "off"', src)
        self.assertNotIn("background refinement lands", mcp_server.INSTRUCTIONS)
        self.assertIn("Nothing refines a design unless asked", mcp_server.INSTRUCTIONS)
        from form import chat                         # the tool by name where it is found by tool search
        self.assertIn('refine_design action="propose"', chat.BEAUTY)
        self.assertIn("refine_design", chat.TOOL_NAMES)


class ProposeApply(unittest.TestCase):
    def setUp(self):
        self.st = FakeStudio()
        self.patch = mock.patch.object(engine, "prepare", stub_prepare())
        self.patch.start()

    def tearDown(self):
        self.patch.stop()

    def propose(self):
        return engine.propose(self.st, "part", ops=OPS, ledger=Ledger.memory(), render=False)

    def test_propose_leaves_the_head_unchanged(self):
        r = self.propose()
        self.assertEqual(self.st.p["head"], 1)
        self.assertEqual(len(self.st.p["revisions"]), 1)
        names = [x["name"] for x in r["proposals"]]
        self.assertEqual(sorted(names), ["refine_op_a", "refine_op_b"])
        self.assertEqual([x["operator"] for x in r["rejected"]], ["op_bad"])        # a gate failure is never offered
        for x in r["proposals"]:
            self.assertLess(x["deficit"][1], x["deficit"][0])
            self.assertIn("def refine_", x["code"])
            self.assertIn("checks", x["measured"])
        rec = engine.read_proposals(self.st, "part")
        self.assertEqual(rec["rev"], 1)
        self.assertEqual(jobs.status(self.st, "part")["proposals"][0]["name"], r["proposals"][0]["name"])

    def test_apply_lands_exactly_the_named_changes(self):
        self.propose()
        out = engine.apply_proposals(self.st, "part", ["refine_op_b"], expect_head=1)
        self.assertEqual(out["head"], 2)
        self.assertEqual(out["applied"], ["refine_op_b"])
        feats = parse_features(self.st.source_text(self.st.p))
        self.assertIn("refine_op_b", feats)
        self.assertNotIn("refine_op_a", feats)
        self.assertEqual(feats["refine_op_b"]["role"], "refine")
        self.assertEqual([c["id"] for c in engine.changes(self.st, self.st.p)], ["refine_op_b"])
        self.assertTrue(self.st.rev(self.st.p)["refine"]["picked"])
        # the proposals were for r01: gone, and a second apply is refused
        with self.assertRaises(StudioError):
            engine.apply_proposals(self.st, "part", ["refine_op_a"])
        # and it undoes like any refine change
        q = engine.undo(self.st, "part", "refine_op_b")
        self.assertNotIn("refine_op_b", parse_features(self.st.source_text(q)))

    def test_apply_two_at_once(self):
        self.propose()
        out = engine.apply_proposals(self.st, "part", ["refine_op_a", "refine_op_b"])
        self.assertEqual(out["head"], 2)
        feats = parse_features(self.st.source_text(self.st.p))
        self.assertTrue({"refine_op_a", "refine_op_b"} <= set(feats))

    def test_apply_refuses_a_design_that_moved_on_and_unknown_names(self):
        self.propose()
        with self.assertRaises(StudioError) as e:
            engine.apply_proposals(self.st, "part", ["refine_nope"])
        self.assertIn("refine_op_a", e.exception.hint)
        self.st.update_design(self.st.p, SOURCE.replace("A block", "A block, edited"), "edit", None, "user", 1)
        with self.assertRaises(StudioError) as e:
            engine.apply_proposals(self.st, "part", ["refine_op_a"])
        self.assertEqual(e.exception.status, 409)
        self.assertEqual(self.st.p["head"], 2)
        self.assertEqual(jobs.status(self.st, "part")["proposals"], [])          # stale proposals are not shown


class ContractGate(unittest.TestCase):
    CONTRACT = {"assertions": [{"id": "a1", "kind": "bbox", "text": "40 x 30 x 10 mm"}]}
    PASS = [{"id": "a1", "requirement": "40 x 30 x 10 mm", "status": "PASS", "measured": "40 x 30 x 10"}]
    FAIL = [{"id": "a1", "requirement": "40 x 30 x 10 mm", "status": "FAIL", "measured": "41 x 31 x 11"}]

    def test_regressions(self):
        self.assertEqual(engine.contract_regressions(None, self.FAIL), [])
        self.assertEqual(engine.contract_regressions(self.PASS, self.PASS), [])
        bad = engine.contract_regressions(self.PASS, self.FAIL)
        self.assertEqual(len(bad), 1)
        self.assertIn("40 x 30 x 10 mm", bad[0])
        self.assertTrue(engine.contract_regressions(self.PASS, None))

    def test_automatic_refinement_never_lands_a_contract_regression(self):
        st = FakeStudio(LABELLED, contract=self.CONTRACT)
        st.cfg = {"refine": {"enabled": True}}
        rows = lambda st_, p, src, timeout=0: self.FAIL if "refine_" in src else self.PASS    # noqa: E731
        with mock.patch.object(engine, "prepare", stub_prepare()), mock.patch.object(engine, "contract_rows", rows):
            r = engine.refine(st, "part", ops=OPS[:2], ledger=Ledger.memory(), budget_s=60, auto=True)
        self.assertFalse(r["changed"], r)
        self.assertEqual(r["applied"], [])
        self.assertEqual(st.p["head"], 1)
        self.assertIn("brief", r.get("contract_note", "") + r.get("stopped", ""))

    def test_a_proposal_that_regresses_the_contract_is_not_offered(self):
        st = FakeStudio(LABELLED, contract=self.CONTRACT)
        rows = lambda st_, p, src, timeout=0: self.FAIL if "refine_op_a" in src else self.PASS   # noqa: E731
        with mock.patch.object(engine, "prepare", stub_prepare()), mock.patch.object(engine, "contract_rows", rows):
            r = engine.propose(st, "part", ops=OPS[:2], ledger=Ledger.memory(), render=False)
        self.assertEqual([x["name"] for x in r["proposals"]], ["refine_op_b"])
        self.assertEqual(r["rejected"][0]["operator"], "op_a")
        self.assertTrue(r["rejected"][0]["why"][0].startswith("brief:"))


class AutomaticRules(unittest.TestCase):
    def test_unlabelled_features_are_frozen_in_automatic_runs(self):
        feats = parse_features(SOURCE)
        self.assertFalse(feats["body"]["role_given"])
        self.assertTrue(feats["bore"]["role_given"])
        self.assertTrue(parse_features(LABELLED)["body"]["role_given"])
        self.assertEqual(Design.from_source(SOURCE).frozen, {"bore"})
        d = Design.from_source(SOURCE, also_frozen=Design.from_source(SOURCE).unlabelled)
        self.assertEqual(d.frozen, {"bore", "body"})
        self.assertEqual(Design.from_source(LABELLED).unlabelled, set())

    def test_operators_that_add_parts_or_paint_never_run_automatically(self):
        self.assertEqual(engine.AUTO_EXCLUDED, {"button_pads", "recessed_panel", "parting_line", "material_zones"})
        st = FakeStudio(LABELLED)
        st.cfg = {"refine": {"enabled": True}}
        ops = [StubOp("button_pads", ["silhouette"], {"silhouette": 0.6}),
               StubOp("parting_line", ["surface_breaks"], {"surface_breaks": 0.5}),
               StubOp("op_b", ["edge_hierarchy"], {"edge_hierarchy": 0.4})]
        with mock.patch.object(engine, "prepare", stub_prepare()):
            auto = engine.refine(st, "part", ops=ops, ledger=Ledger.memory(), budget_s=60, commit=False, auto=True)
            asked = engine.propose(st, "part", ops=ops, ledger=Ledger.memory(), render=False)
        self.assertEqual([a["operator"] for a in auto["applied"]], ["op_b"])
        # offered as proposals, marked as not automatic
        by = {x["operator"]: x for x in asked["proposals"]}
        self.assertEqual(set(by), {"button_pads", "parting_line", "op_b"})
        self.assertFalse(by["button_pads"]["automatic"])
        self.assertTrue(by["op_b"]["automatic"])


class McpFlow(unittest.TestCase):
    """The real tools: create_design adds nothing; propose leaves the head; apply lands the picked change."""

    SRC = '''from build123d import Box, Cylinder, Pos, Align
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(FeatureDesign):
    title, summary = "Block", "A block with a bore."
    params = [Param("w", "Width", 70, 40, 120, 1, "mm", "form", "body")]

    @feature("Body", role="structure")
    def body(self, v, body):
        return Box(v["w"], 44, 26, align=A)

    @feature("Bore", role="interface")
    def bore(self, v, body):
        return body - Pos(0, 0, -1) * Cylinder(6, 40, align=A)
'''

    @classmethod
    def setUpClass(cls):
        from form import mcp_server
        cls.tmp = tempfile.mkdtemp(dir=TMP)
        cls.env = {k: os.environ.get(k) for k in ("FORM_DATA", "FORM_REFINE")}
        os.environ["FORM_DATA"] = cls.tmp
        os.environ.pop("FORM_REFINE", None)
        mcp_server.S["studio"] = None

    @classmethod
    def tearDownClass(cls):
        from form import mcp_server
        st = mcp_server.S.get("studio")
        if st is not None:
            try:
                st.kernel.stop()
            except Exception:                                       # noqa: BLE001
                pass
        mcp_server.S["studio"] = None
        for k, v in cls.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_flow(self):
        asyncio.run(self._flow())

    async def _flow(self):
        from mcp import Client
        from form import mcp_server
        from form.refine import ops_cad
        st = mcp_server.studio()
        st.cfg.setdefault("refine", {})["enabled"] = False          # whatever the machine's own studio.toml says
        async with Client(mcp_server.build()) as c:
            r = await c.call_tool("create_design", {"name": "Opt-in block", "source": self.SRC, "run": False,
                                                    "purpose": "model"})
            body = json.loads(r.content[0].text)
            pid = body["project"]
            self.assertNotIn("refinement", body)
            self.assertNotIn(pid, jobs._RUN)
            p = st.load(pid)
            self.assertEqual(p["head"], 1)
            self.assertEqual((jobs._read(st, pid) or {}).get("state", "off"), "off")
            # propose: built and drawn, the head stays r01
            with mock.patch.object(engine, "all_operators", lambda: list(ops_cad.OPERATORS)):
                r = await c.call_tool("refine_design", {"project": pid, "action": "propose"})
            self.assertFalse(r.is_error, r.content[0].text)
            out = json.loads(r.content[0].text)
            self.assertEqual(st.load(pid)["head"], 1)
            self.assertTrue(out["proposals"], out)
            first = out["proposals"][0]
            self.assertTrue(first.get("render") and Path(first["render"]).is_file(), first)
            self.assertIn("volume_mm3", first["measured"])
            self.assertTrue(any(getattr(x, "type", "") == "image" for x in r.content), "the sheet of proposals")
            # apply exactly that one
            r = await c.call_tool("refine_design", {"project": pid, "action": "apply", "names": [first["name"]],
                                                    "expect_head": 1})
            res = json.loads(r.content[0].text)
            self.assertEqual(res["head"], 2, res)
            q = st.load(pid)
            self.assertEqual(q["head"], 2)
            refine_feats = [k for k, f in parse_features(st.source_text(q)).items() if f["role"] == "refine"]
            self.assertEqual(refine_feats, [first["name"]] if first["kind"] == "feature" else [])
            self.assertNotEqual(q["revisions"][-1]["origin"], "refine")             # the agent's own revision
            self.assertEqual(jobs.status(st, pid)["proposals"], [])


if __name__ == "__main__":
    unittest.main()
