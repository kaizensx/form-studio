"""How the app is used (form/usage_app.py, E12) and the two optional questions (E16): only ids from fixed lists,
buckets and counts reach the log or a batch; setting values only when they are true/false or a fixed choice; the
questions are asked only of a person who shares, and nothing is kept otherwise; the Worker holds the same lists."""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from form import telemetry, usage_app, usage_log

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "services" / "telemetry" / "src"
YESTERDAY = time.time() - 86400


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.toml = self.dir / "studio.toml"
        self.toml.write_text(f'[data]\ndir = "{(self.dir / "data").as_posix()}"\n', encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"FORM_CONFIG": str(self.toml), "FORM_NO_STATS_THREAD": "1"})
        self.env.start()
        for k in ("FORM_NO_TELEMETRY", "FORM_NO_METRICS", "FORM_DATA", "FORM_STATS_ENDPOINT"):
            os.environ.pop(k, None)
        from form import config
        self.cfg = config.load()
        self.data = self.cfg["data"]["dir"]

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def day(self, t=YESTERDAY) -> dict:
        rows = usage_log.read_day(self.data, usage_log.day_of(t))
        return telemetry.summarise(rows, "D", {"os": "macos", "arch": "arm64", "renderer": "gpu"})[0]

    def kept(self) -> str:
        return "\n".join(p.read_text(encoding="utf-8") for p in usage_log.folder(self.data).glob("*") if p.is_file())


class Lists(Env):
    def test_only_fixed_ids(self):
        bad = [("screen", "/Users/alice", None, {"ms": 5}), ("panel", "my secret sheet", None, {}),
               ("funnel", "made a lamp", None, {}), ("discover", "telepathy", None, {}),
               ("setting", "secret.key", "x", {}), ("frames", "home", None, {"p50": "fast", "p95": 9}),
               ("hw", None, "Apple M3 Max", {"n": 8, "mb": 8000}), ("lang", "english", None, {}),
               ("module", "my.module", "done", {}), ("module", "slicer.orca", "ok", {}),
               ("heard", "my friend Maya", None, {}), ("nps", None, None, {"n": 11}), ("nps", None, None, {"n": 7.5}),
               ("nope", "x", None, {})]
        for ev, item, value, nums in bad:
            self.assertFalse(usage_app.record(ev, item, value, data_dir=self.data, t=YESTERDAY, **nums), (ev, item))
        self.assertEqual(usage_log.days(self.data), [])

    def test_unknown_products_are_other(self):
        self.assertEqual(usage_app.printer_id("Bambu Lab X1 Carbon 0.4 nozzle"), "bambu_x1")
        self.assertEqual(usage_app.printer_id("Prusa CORE One HF0.4"), "prusa_core_one")
        self.assertEqual(usage_app.printer_id("Alice's custom printer"), "other")
        self.assertEqual(usage_app.mcp_client_id("claude-code"), "claude_code")
        self.assertEqual(usage_app.mcp_client_id("Claude Desktop"), "claude_desktop")
        self.assertEqual(usage_app.mcp_client_id("Visual Studio Code"), "vscode")
        self.assertEqual(usage_app.mcp_client_id("alice-secret-agent"), "other")
        usage_app.record("printer", "Alice's custom printer", data_dir=self.data, t=YESTERDAY)
        self.assertEqual(self.day()["printers"], {"other": 1})

    def test_setting_values_only_when_fixed(self):
        for k, v in (("network.proxy", "http://alice:hunter2@proxy.corp:8080"), ("data.dir", "/Users/alice/FORM"),
                     ("refine.enabled", False), ("updates.channel", "stable")):
            usage_app.setting_changed(k, v, data_dir=self.data)
        rows = usage_log.read_day(self.data, usage_log.day_of(time.time()))
        got = telemetry.summarise(rows, "D", {"os": "macos", "arch": "arm64", "renderer": "gpu"})[0]["settings_changed"]
        self.assertEqual(got, {"network.proxy": {"changed": 1}, "data.dir": {"changed": 1},
                               "refine.enabled": {"false": 1}, "updates.channel": {"stable": 1}})
        self.assertNotIn("alice", self.kept())
        self.assertNotIn("hunter2", self.kept())

    def test_a_setting_written_through_the_editor_is_counted(self):
        from form import config_edit
        config_edit.set_values(self.cfg, {"refine.enabled": False})
        rows = [r for r in usage_log.read_day(self.data, usage_log.day_of(time.time())) if r.get("name") == "setting"]
        self.assertEqual([(r["item"], r["value"]) for r in rows], [("refine.enabled", "false")])

    def test_buckets_never_numbers(self):
        usage_app.record("screen", "work", ms=123_456, data_dir=self.data, t=YESTERDAY)
        usage_app.record("start", ms=1234, ms2=2345, data_dir=self.data, t=YESTERDAY)
        usage_app.record("frames", "work", p50=11, p95=41, data_dir=self.data, t=YESTERDAY)
        usage_app.record("memory", mb=1777, data_dir=self.data, t=YESTERDAY)
        usage_app.record("hw", value="nvidia", n=12, mb=31_000, data_dir=self.data, t=YESTERDAY)
        usage_app.record("session", ms=600_001, data_dir=self.data, t=YESTERDAY)
        usage_app.record("session", ms=59_000, data_dir=self.data, t=YESTERDAY)
        d = self.day()
        self.assertEqual(d["screens"], {"work": {"1-5m": 1}})
        self.assertEqual(d["start"], {"start": {"1-2s": 1}, "first_frame": {"2-5s": 1}})
        self.assertEqual(d["frames"], {"work": {"p50": {"8-16ms": 1}, "p95": {"33-50ms": 1}}})
        self.assertEqual(d["memory"], {"1-2g": 1})
        self.assertEqual(d["hardware"], {"cores": "9-16", "ram": "16-32g", "gpu": "nvidia"})
        self.assertEqual(d["session_length"], {"10-30m": 1, "0-1m": 1})
        self.assertEqual(d["sessions"], {"2": 1})
        text = json.dumps({f: d[f] for f in telemetry.APP_FIELDS})
        for n in ("123456", "1234", "1777", "31000", "600001"):
            self.assertNotIn(n, text)

    def test_first_steps_and_features_once(self):
        for _ in range(3):
            usage_app.funnel("home_shown", self.data)
            usage_app.panel("render", self.data)
        d = self.day(time.time())
        self.assertEqual(d["funnel"], {"home_shown": 1})
        self.assertEqual(d["panels"], {"render": 3})
        self.assertEqual(d["discovered"], {"render": 1})

    def test_gpu_class(self):
        self.assertEqual(usage_app.gpu_class(0x10DE, "NVIDIA GeForce RTX 4070"), "nvidia")
        self.assertEqual(usage_app.gpu_class(0, "Apple M3 Max"), "apple")
        self.assertEqual(usage_app.gpu_class(0, "llvmpipe (LLVM 17.0.6, 256 bits)"), "software")
        self.assertEqual(usage_app.gpu_class(0x1234, "Mystery GPU"), "other")

    def test_the_worker_holds_the_same_lists(self):
        got = json.loads((WORKER / "lists.json").read_text(encoding="utf-8"))
        self.assertEqual(got, json.loads(json.dumps(usage_app.lists())),
                         "regenerate services/telemetry/src/lists.json from form/usage_app.py lists()")
        js = (WORKER / "index.js").read_text(encoding="utf-8")
        for name, ours in (("APP_FIELDS", telemetry.APP_FIELDS), ("FEEDBACK_FIELDS", telemetry.FEEDBACK_FIELDS),
                           ("CRASH_FIELDS", telemetry.CRASH_FIELDS)):
            m = re.search(rf"export const {name} = \[(.*?)\];", js)
            self.assertEqual(tuple(re.findall(r'"([a-z_]+)"', m.group(1))), ours, name)
        self.assertEqual(usage_app.APP_FIELDS, telemetry.APP_FIELDS)
        self.assertEqual(usage_app.FEEDBACK_FIELDS, telemetry.FEEDBACK_FIELDS)

    def test_lists_only_hold_identifiers(self):
        def walk(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    yield k
                    yield from walk(v)
            elif isinstance(o, list):
                for v in o:
                    yield from walk(v)
            elif isinstance(o, str):
                yield o
        for s in walk({k: v for k, v in usage_app.lists().items() if k != "model_pattern"}):   # a pattern, checked in test_signal
            self.assertRegex(s, r"^[A-Za-z0-9][A-Za-z0-9_.+-]{0,47}$")


class Questions(Env):
    def share(self):
        telemetry.set_consent(self.cfg, True)

    def test_never_asked_without_a_yes_and_nothing_kept(self):
        self.assertEqual(usage_app.questions(self.cfg), {"heard": False, "nps": False})
        usage_app.answer(self.cfg, "heard", "github")
        usage_app.answer(self.cfg, "nps", 9)
        self.assertNotIn('"heard"', self.kept())
        self.assertNotIn('"nps"', self.kept())

    def test_heard_once_after_a_yes(self):
        self.share()
        self.assertTrue(usage_app.questions(self.cfg)["heard"])
        usage_app.answer(self.cfg, "heard", "reddit", now=YESTERDAY)
        self.assertFalse(usage_app.questions(self.cfg)["heard"])
        self.assertEqual(self.day()["heard_from"], {"reddit": 1})

    def test_free_text_is_refused(self):
        self.share()
        r = usage_app.answer(self.cfg, "heard", "my friend Maya told me", now=YESTERDAY)
        self.assertFalse(r["kept"])
        self.assertNotIn("Maya", self.kept())

    def test_nps_after_three_accepted_designs_every_90_days(self):
        self.share()
        usage_app.answer(self.cfg, "heard", None)                # skipped
        for _ in range(2):
            usage_app.accepted(self.data)
        self.assertFalse(usage_app.questions(self.cfg)["nps"])
        usage_app.accepted(self.data)
        self.assertTrue(usage_app.questions(self.cfg)["nps"])
        usage_app.answer(self.cfg, "nps", 7, now=YESTERDAY)
        self.assertFalse(usage_app.questions(self.cfg)["nps"])
        self.assertTrue(usage_app.questions(self.cfg, now=YESTERDAY + 91 * 86400)["nps"])
        self.assertEqual(self.day()["nps"], {"7-8": 1})

    def test_routes(self):
        from form import stats_routes
        from form.studio import StudioError
        st = mock.Mock(cfg=self.cfg)
        self.share()
        self.assertTrue(stats_routes.route_post(st, "/api/stats/ui", {"event": "panel", "item": "render"})["ok"])
        self.assertFalse(stats_routes.route_post(st, "/api/stats/ui", {"event": "panel", "item": "/Users/x"})["ok"])
        stats_routes.route_post(st, "/api/stats/ui", {"event": "screen", "now": "work"})
        self.assertEqual(usage_app.CURRENT["screen"], "work")
        r = stats_routes.route_post(st, "/api/stats/question", {"which": "heard", "value": "github"})
        self.assertFalse(r["questions"]["heard"])
        with self.assertRaises(StudioError):
            stats_routes.route_post(st, "/api/stats/question", {"which": "email", "value": "a@b.c"})


class Consent(Env):
    def test_asked_again_only_for_new_kinds_after_a_major_version(self):
        from form import config_edit
        self.assertTrue(telemetry.should_ask(self.cfg))
        telemetry.set_consent(self.cfg, False)
        self.assertFalse(telemetry.should_ask(self.cfg))
        # a "no" from before kinds were recorded, in this major: not asked again
        config_edit.set_values(self.cfg, {"stats.kinds": "", "stats.asked": telemetry.__version__})
        self.assertFalse(telemetry.should_ask(self.cfg))
        # an answer from an older major that did not cover today's kinds: asked again, saying what is new
        config_edit.set_values(self.cfg, {"stats.kinds": "design_use", "stats.asked": "0.9.0"})
        self.assertTrue(telemetry.should_ask(self.cfg))
        self.assertEqual([k["id"] for k in telemetry.status(self.cfg)["new_kinds"]], ["app_use", "problems"])
        with mock.patch.dict(os.environ, {"FORM_NO_TELEMETRY": "1"}):
            self.assertFalse(telemetry.should_ask(self.cfg))

    def test_slow_hardware_default(self):
        from form import tuning
        self.assertFalse(tuning.simple_animation(self.cfg, "intel|4-8g", [40] * 5))
        self.assertTrue(tuning.simple_animation(self.cfg, "intel|4-8g", [40] * 15 + [10] * 5))
        self.assertFalse(tuning.simple_animation(self.cfg, "intel|4-8g", [10] * 20))
        pack = {"perf": {"intel|4-8g": {"simple_animation": True, "slow_share": 0.8, "n": 60}}}
        with mock.patch.object(tuning, "pack", return_value=pack):
            self.assertTrue(tuning.simple_animation(self.cfg, "intel|4-8g", []))
            self.assertFalse(tuning.simple_animation(self.cfg, "apple|32-64g", []))
        body = json.dumps({"schema": 1, "generated": "2026-12-01", "min_samples": 50,
                           "perf": {"intel|4-8g": {"simple_animation": True, "slow_share": 0.8, "n": 60},
                                    "alice|4-8g": {"simple_animation": True, "slow_share": 0.8, "n": 60},
                                    "amd|4-8g": {"simple_animation": True, "slow_share": 0.8, "n": 3}}})
        self.assertEqual(list(tuning.parse(body)["perf"]), ["intel|4-8g"])


if __name__ == "__main__":
    unittest.main()
