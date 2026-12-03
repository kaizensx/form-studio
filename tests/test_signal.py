"""Design outcomes in the opt-in statistics (form/usage_signal.py, E9): every new field is counts and buckets over
fixed lists; names, briefs, paths, feature names, a design's own exception names, odd topics and model names typed by
anyone stay on this computer; the Worker holds the same lists; the tuning pack feeds hints with the minimum samples."""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from form import config, contract, telemetry, tuning, usage_log
from form import usage_signal as us
from form.modules import ed25519

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "services" / "telemetry" / "src" / "index.js").read_text(encoding="utf-8")
SECRETS = ["maya", "Maya", "kitchen", "/Users", "secret", "MayaBracketError", "My Notes", "turbo", "Alice", "wobbles",
           "pid-"]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "studio.toml").write_text(f'[data]\ndir = "{(d / "data").as_posix()}"\n', encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"FORM_CONFIG": str(d / "studio.toml"), "FORM_NO_STATS_THREAD": "1"})
        self.env.start()
        for k in ("FORM_NO_METRICS", "FORM_DATA", "FORM_NO_TUNING", "FORM_STATS_ENDPOINT"):
            os.environ.pop(k, None)
        from form import config
        self.cfg = config.load()
        self.st = type("St", (), {"root": self.cfg["data"]["dir"]})()
        us._recent_topics.clear()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def day(self):
        lines = usage_log.read_day(self.st.root, telemetry.today())
        return telemetry.summarise(lines, "D", {"os": "macos", "arch": "arm64", "renderer": "gpu"})[0]

    def story(self, pid="pid-maya-kitchen-shelf"):
        """One design's life, with content planted at every step."""
        p = {"id": pid, "name": "Shelf bracket for Maya's kitchen", "revisions": [{"n": 1, "ts": time.time() - 1200}],
             "design": {"brief": {"goal": "an L bracket, Maya's secret notes at /Users/maya/x.txt"},
                        "plan": {"route": "prismatic"}}}
        st = self.st
        us.on_tool("design_guide", {"topic": "core"}, {}, True, st=st)
        us.on_tool("design_guide", {"topic": "My Notes /Users/maya"}, {}, True, st=st)
        us.on_tool("create_design", {"project": pid, "name": "Maya"}, None, False, "RecipeError", st=st)
        us.on_revision(st, p, {"origin": "agent:claude", "partial": {"skipped": [
            {"feature": "fillet_2", "message": "StdFail_NotDone: on Maya's edge"},
            {"feature": "maya_handle", "message": "MayaBracketError: wobbles"}]}})
        us.on_chat(pid, "claude", "claude-opus-5-5", "high", 0.42, 120_000, st=st)
        us.on_chat(pid, "claude", "Alice's turbo model", "turbo", 0.01, 10, st=st)
        us.on_revision(st, p, {"origin": "agent:claude"})
        us.on_proof(p, {"rows": [{"kind": "bbox", "status": "PASS"}, {"kind": "hole_count", "status": "FAIL"},
                                 {"kind": "Maya's hole", "status": "PASS"}], "rev": 2, "green": False})
        us.on_proof(p, {"rows": [{"kind": "bbox", "status": "PASS"}], "rev": 2, "green": False})     # same revision: once
        us.on_revision(st, p, {"origin": "you"})
        us.on_checkout(p, 1, 3, st=st)
        us.on_pick(2, 3, st=st)
        us.on_switch(st=st)
        us.on_export("/projects/pid-maya/colour.3mf", st=st)
        us.on_export("maya-kitchen.secret", st=st)
        us.on_physical("fit", "good", st=st)
        us.on_physical("fit", "Maya says it wobbles", st=st)
        us.on_physical("my print diary", "great", st=st)
        return p


class Outcomes(Base):
    def test_each_new_field(self):
        self.story()
        d = self.day()
        self.assertEqual(d["parts"], {"bracket": 1})
        self.assertEqual(d["tries_to_pass"], {"bracket": {"3-5": 1}})          # a refused try, a partial build, a full one
        self.assertEqual(d["edits_after"], {"person": {"1": 1}})
        self.assertEqual(d["time_to_accept"], {"bracket": {"15-60m": 1}})
        self.assertEqual(d["proof"], {"bbox": {"PASS": 1, "FAIL": 0, "UNPROVEN": 0},
                                      "hole_count": {"PASS": 0, "FAIL": 1, "UNPROVEN": 0}})
        self.assertEqual(d["feature_fail"], {"fillet": {"StdFail_NotDone": 1}, "other": {"OtherError": 1}})
        self.assertEqual(d["feature_retries"], {"fillet": {"1": 1}, "other": {"1": 1}})
        self.assertEqual(d["topics"], {"bracket|core": {"read": 1, "passed": 1, "accepted": 1}})
        self.assertEqual(d["part_routes"], {"bracket|prismatic": {"n": 3, "ok": 2}})
        self.assertEqual(d["picks"], {"concept_2_of_3": 1, "switch": 1})
        self.assertEqual(d["undo"], {"revision": 1})
        self.assertEqual(d["exports"], {"3mf": 1, "other": 1})
        self.assertEqual(d["physical"], {"fit_good": 1, "fit_other": 1, "other_recorded": 1})
        self.assertEqual(d["agents"], {"bracket|claude|claude-opus-5-5|high": {"runs": 1, "passed": 1, "accepted": 1},
                                       "bracket|claude|other|default": {"runs": 1, "passed": 0, "accepted": 0}})
        self.assertEqual(d["cost"], {"bracket": {"10-49c": 1}})
        self.assertEqual(d["tokens"], {"bracket": {"100k-999k": 1}})

    def test_nothing_identifying_leaves_or_is_kept(self):
        self.story()
        batch = telemetry.build(self.cfg)
        text = json.dumps(batch)
        for s in SECRETS:
            self.assertNotIn(s, text, s)
        local = "".join(p.read_text(encoding="utf-8") for p in usage_log.folder(self.st.root).glob("*")
                        if p.is_file() and p.name != "signal-salt")
        for s in SECRETS:
            self.assertNotIn(s, local, f"{s} kept on disk")
        keys = re.findall(r'"d":\s*"([0-9a-f]{12})"', local)
        self.assertTrue(keys, "the local key groups lines by design")
        for k in keys:
            self.assertNotIn(k, text, "the local design key never leaves")
        for d in batch["days"]:
            self.assertEqual(tuple(d), telemetry.FIELDS)

    def test_the_salt_makes_the_key_local(self):
        a = us.key("pid-1", Path(self.st.root))
        self.assertRegex(a, r"^[0-9a-f]{12}$")
        import hashlib
        self.assertNotEqual(a, hashlib.sha256(b"pid-1").hexdigest()[:12])

    def test_off_with_the_metrics_switch(self):
        with mock.patch.dict(os.environ, {"FORM_NO_METRICS": "1"}):
            self.story()
        self.assertEqual(usage_log.days(self.st.root), [])

    def test_part_kinds(self):
        for text, kind in (("a spur gear pair", "gear"), ("a hinged lid mechanism", "mechanism"), ("wall hook", "holder"),
                           ("hose adapter", "adapter"), ("M3 screw", "fastener"), ("electronics enclosure", "enclosure"),
                           ("make this STL editable CAD", "mesh_to_cad"), ("a cloud", "other")):
            self.assertEqual(us.part_kind(None, text), kind, text)
        self.assertEqual(us.part_kind({"purpose": "game"}), "game_asset")
        self.assertEqual(us.part_kind({"recipe": "shelf_bracket"}), "bracket")
        self.assertEqual(us.part_kind({"design": {"plan": {"parts": [1, 2]}}}), "assembly")

    def test_feature_kinds(self):
        for fid, kind in (("fillet_2", "fillet"), ("chamfer", "chamfer"), ("refine_fillet_tiers", "fillet"),
                          ("hole_3", "hole"), ("text_1", "text"), ("maya_handle", "other"), ("shell2", "shell")):
            self.assertEqual(us.feature_kind(fid), kind, fid)

    def test_model_allow_list(self):
        self.assertEqual(us.clean_model("claude", "claude-opus-5-5", "high"),
                         {"agent": "claude", "model": "claude-opus-5-5", "effort": "high"})
        self.assertEqual(us.clean_model("codex", "gpt-5.1-codex", ""), {"agent": "codex", "model": "gpt-5.1-codex", "effort": "default"})
        self.assertEqual(us.clean_model("ollama", "llama3.1:8b", "low")["model"], "llama3.1:8b")
        self.assertEqual(us.clean_model("Claude Code!", "Alice's Model", "turbo"), {"agent": "", "model": "other", "effort": "default"})
        # only ids of known families leave the computer: anything the person typed into the model box is "other"
        for m in ("claude-sonnet-4-5-20250929", "claude-opus-4-1[1m]", "opus", "gpt-5", "o3-mini", "gemini-2.5-pro",
                  "qwen2.5-coder:32b", "deepseek-r1:70b", "gpt-oss-120b", "mistral-small:24b", "gemma3:27b"):
            self.assertEqual(us.model_id(m), m, m)
        for m in ("acme-internal-v2", "llama-secretproject", "claude-for-maya", "gpt-5-jane", "my-finetune:latest",
                  "ft:gpt-4o:acme::abc123", "anthropic/claude-opus-4", "a" * 40):
            self.assertEqual(us.model_id(m), "other", m)
        self.assertEqual(us.model_id(""), "")
        self.assertEqual(us.clean_model("custom-acme-gpu-box", "x", "high")["agent"], "custom")

    def test_the_worker_checks_the_same_model_pattern(self):
        lists = json.loads((ROOT / "services" / "telemetry" / "src" / "lists.json").read_text(encoding="utf-8"))
        self.assertEqual(lists["model_pattern"], us.MODEL_PATTERN)
        js = (ROOT / "services" / "telemetry" / "src" / "index.js").read_text(encoding="utf-8")
        self.assertIn("new RegExp(LISTS.model_pattern)", js)


class Vocabulary(unittest.TestCase):
    def js_list(self, name):
        m = re.search(rf"export const {name} = (\[.*?\]);", JS)
        return tuple(json.loads(m.group(1)))

    def test_the_worker_holds_the_same_lists(self):
        self.assertEqual(self.js_list("PART_KINDS"), us.PART_KINDS)
        self.assertEqual(self.js_list("FEATURE_KINDS"), us.FEATURE_KINDS)
        self.assertEqual(self.js_list("EXPORT_FORMATS"), us.EXPORT_FORMATS)
        self.assertEqual(self.js_list("EFFORTS"), us.EFFORTS)
        self.assertEqual(self.js_list("REQ_KINDS"), contract.KINDS)
        m = re.search(r"export const PHYSICAL = (\{.*?\});", JS)
        self.assertEqual({k: tuple(v) for k, v in json.loads(m.group(1)).items()}, us.PHYSICAL)
        for name, table in (("B_TRIES", telemetry.TRIES_B), ("B_EDITS", telemetry.EDITS), ("B_RETRIES", telemetry.RETRIES),
                            ("B_MINUTES", telemetry.MINUTES), ("B_CENTS", telemetry.CENTS), ("B_TOKENS", telemetry.TOKENS)):
            m = re.search(rf"const {name} = (\[.*?\]);", JS)
            self.assertEqual(tuple(json.loads(m.group(1))), tuple(n for _, n in table), name)

    def test_every_error_class_form_studio_defines_is_listed(self):
        names = set()
        for p in (ROOT / "form").rglob("*.py"):
            for m in re.finditer(r"^class ([A-Z][A-Za-z0-9_]*)\(([A-Za-z_.]*(Exception|Error|Failure|Timeout))\)",
                                 p.read_text(encoding="utf-8", errors="replace"), re.M):
                names.add(m.group(1))
        self.assertEqual(sorted(names - us.FORM_ERRORS), [], "add them to usage_signal.FORM_ERRORS")
        self.assertTrue(us.error_allowed("ValueError") and us.error_allowed("StdFail_NotDone"))
        self.assertFalse(us.error_allowed("MayaBracketError"))


class Tuning(Base):
    def setUp(self):
        super().setUp()
        self.seed = bytes(range(32))
        os.environ["FORM_TUNING_PUBKEY"] = ed25519.public_key(self.seed).hex()
        self.cfg["stats"]["endpoint"] = "https://form-telemetry.test.workers.dev"
        tuning._memo.clear()

    def tearDown(self):
        os.environ.pop("FORM_TUNING_PUBKEY", None)
        super().tearDown()

    def install(self, extra):
        pack = {"schema": 1, "generated": "2026-12-01", "min_samples": 50, "deadlines": {}, "routes": {},
                "refine_off": {}, "hints": {}, **extra}
        body = json.dumps(pack, separators=(",", ":"))
        env = {"body": body, "sig": ed25519.sign(self.seed, body.encode()).hex()}
        tuning.refresh(self.cfg, force=True, fetch=lambda url, cfg=None: env)

    def test_hints_from_the_pack(self):
        self.install({"topic_order": {"bracket": ["dfm", "core", "My Notes", "not-a-topic"]},
                      "feature_hints": {"fillet": [{"error": "StdFail_NotDone", "n": 400}, {"error": "MayaError", "n": 400},
                                                   {"error": "ValueError", "n": 3}]},
                      "part_routes": {"bracket": {"route": "prismatic", "rate": 0.9, "n": 300},
                                      "gear": {"route": "my route", "rate": 1, "n": 300},
                                      "holder": {"route": "revolve", "rate": 1, "n": 3}},
                      "model_hint": {"bracket": {"agent": "claude", "model": "claude-opus-5-5", "effort": "high", "rate": 0.8, "n": 200},
                                     "gear": {"agent": "claude", "model": "Alice's", "effort": "high", "rate": 1, "n": 200}}})
        self.assertEqual(tuning.topics_first(self.cfg, "bracket"), ["dfm", "core"])
        self.assertEqual(tuning.feature_hints(self.cfg, "fillet"), ["StdFail_NotDone"])
        self.assertEqual(tuning.route_for_part(self.cfg, "bracket"), "prismatic")
        self.assertEqual(tuning.route_for_part(self.cfg, "gear"), "")
        self.assertEqual(tuning.route_for_part(self.cfg, "holder"), "", "below the minimum samples")
        self.assertEqual(tuning.route_for_part(self.cfg, "bracket", {"revolve": {"n": 25, "ok": 25}}), "revolve",
                         "local data wins")
        self.assertEqual(tuning.model_hint(self.cfg, "bracket")["model"], "claude-opus-5-5")
        self.assertIsNone(tuning.model_hint(self.cfg, "gear"))
        hint = tuning.brief_hint(self.cfg, "an L bracket for a shelf")
        self.assertEqual(hint["part_kind"], "bracket")
        self.assertEqual(hint["read_first"], ["dfm", "core"])
        self.assertIn("never a rule", hint["note"])
        self.assertEqual(self.cfg["chat"]["model"], config.DEFAULTS["chat"]["model"], "a model hint never changes the settings")

    def test_no_pack_no_hint(self):
        self.assertIsNone(tuning.brief_hint(self.cfg, "an L bracket"))
        self.assertEqual(tuning.topics_first(self.cfg, "bracket"), [])


if __name__ == "__main__":
    unittest.main()
