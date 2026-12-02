"""The anonymous daily count (form/ping.py): exactly five fields and no id, at most once a day, on by default, and
every off switch stops it."""
from __future__ import annotations

import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from form import __version__, ping, telemetry

ROOT = Path(__file__).resolve().parents[1]


class Ping(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.toml = d / "studio.toml"
        self.toml.write_text(f'[data]\ndir = "{(d / "data").as_posix()}"\n'
                             '[stats]\nendpoint = "https://form-telemetry.test.workers.dev"\n', encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"FORM_CONFIG": str(self.toml), "FORM_NO_STATS_THREAD": "1"})
        self.env.start()
        for k in ("FORM_NO_TELEMETRY", "FORM_DATA", "FORM_STATS_ENDPOINT"):
            os.environ.pop(k, None)
        from form import config
        self.cfg = config.load()
        self.calls = []
        ping.mark_noticed(self.cfg)                   # the card was shown (test_held_until_the_person_was_told)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def fake(self, status=204):
        def req(method, url, body=None, cfg=None):
            self.calls.append((method, url, body))
            if isinstance(status, Exception):
                raise status
            return status, b""
        return mock.patch.object(telemetry, "_request", side_effect=req)

    def test_exactly_these_fields_and_no_id(self):
        p = ping.payload(True)
        self.assertEqual(tuple(p), ("day", "app_version", "os", "arch", "started_ok", "first_day"))
        self.assertEqual(tuple(p), ping.FIELDS)
        self.assertRegex(p["day"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(p["app_version"], __version__)
        self.assertIn(p["os"], ("macos", "windows", "linux", "other"))
        self.assertIn(p["arch"], ("arm64", "x64", "other"))
        self.assertIs(p["started_ok"], True)
        with self.fake():
            ping.send(self.cfg, ready=lambda: True)
        method, url, body = self.calls[0]
        self.assertEqual((method, url), ("POST", "https://form-telemetry.test.workers.dev/v1/ping"))
        self.assertEqual(tuple(body), ping.FIELDS)
        text = json.dumps(body)
        self.assertNotIn(telemetry.install_id(self.cfg), text)
        self.assertFalse(re.search(r"[0-9a-f]{16,}", text), "nothing that looks like an id")

    def test_the_worker_takes_the_same_fields(self):
        js = (ROOT / "services" / "telemetry" / "src" / "index.js").read_text(encoding="utf-8")
        m = re.search(r"export const PING_FIELDS = \[(.*?)\];", js)
        self.assertEqual(tuple(re.findall(r'"([a-z_]+)"', m.group(1))), ping.FIELDS)

    def test_on_by_default_once_a_day(self):
        self.assertTrue(ping.enabled(self.cfg))
        self.assertFalse(telemetry.sharing(self.cfg), "the full statistics stay opt-in")
        with self.fake():
            self.assertTrue(ping.send(self.cfg)["sent"])
            self.assertEqual(ping.send(self.cfg)["skipped"], "already today")
        self.assertEqual(len(self.calls), 1)

    def test_started_ok_says_whether_the_start_went_well(self):
        def broken():
            raise RuntimeError("the kernel did not answer")
        with self.fake():
            ping.send(self.cfg, ready=broken)
        self.assertIs(self.calls[0][2]["started_ok"], False)

    def test_the_setting_turns_it_off(self):
        from form import stats_routes
        st = mock.Mock(cfg=self.cfg)
        out = stats_routes.route_post(st, "/api/stats/count", {"on": False})
        self.assertFalse(out["count"]["on"])
        self.assertIn("count = false", self.toml.read_text(encoding="utf-8"))
        with self.fake():
            self.assertEqual(ping.send(self.cfg)["skipped"], "off")
        self.assertEqual(self.calls, [])
        stats_routes.route_post(st, "/api/stats/count", {"on": True})
        self.assertTrue(ping.enabled(self.cfg))

    def test_the_kill_switch_turns_it_off(self):
        with mock.patch.dict(os.environ, {"FORM_NO_TELEMETRY": "1"}), self.fake():
            self.assertEqual(ping.send(self.cfg)["skipped"], "off")
            self.assertFalse(telemetry.status(self.cfg)["count"]["on"])
        self.assertEqual(self.calls, [])

    def test_the_placeholder_sends_nothing(self):
        self.cfg["stats"]["endpoint"] = ""
        with self.fake():
            self.assertEqual(ping.send(self.cfg)["skipped"], "no endpoint")
        self.assertEqual(self.calls, [])

    def test_held_until_the_person_was_told(self):
        """The count waits until the consent card (which says it is on and has its switch) or Settings › Privacy was
        shown; then it goes."""
        (Path(self.cfg["data"]["dir"]) / ".metrics" / ping.STATE).unlink()
        self.assertFalse(ping.noticed(self.cfg))
        self.assertTrue(telemetry.status(self.cfg)["count_notice"], "the card shows the count's line")
        with self.fake():
            out = ping.send(self.cfg, ready=lambda: True)
        self.assertEqual((out["sent"], out["skipped"], self.calls), (False, "not shown yet", []))
        from form import stats_routes

        class St:
            cfg = self.cfg
        stats_routes.route_post(St, "/api/stats/noticed", {})
        self.assertTrue(ping.noticed(self.cfg))
        self.assertFalse(telemetry.status(self.cfg)["count_notice"])
        with self.fake():
            self.assertTrue(ping.send(self.cfg, ready=lambda: True)["sent"])

    def test_answering_the_card_counts_as_told(self):
        (Path(self.cfg["data"]["dir"]) / ".metrics" / ping.STATE).unlink()
        telemetry.set_consent(self.cfg, False)
        self.assertTrue(ping.noticed(self.cfg))

    def test_the_version_is_plain(self):
        self.assertEqual(telemetry.app_version("1.2.3"), "1.2.3")
        self.assertEqual(telemetry.app_version("1.2.0-dev"), "1.2.0")
        self.assertEqual(telemetry.app_version("1.2.0.dev0"), "1.2.0")
        for v in ("", "dev", "1.2", "1.2.3 (Alice's Mac)", "x" * 40):
            self.assertEqual(telemetry.app_version(v), "", v)
        with mock.patch.object(ping, "__version__", "local build"), self.fake():
            self.assertEqual(ping.send(self.cfg, ready=lambda: True)["skipped"], "no version")
        self.assertEqual(self.calls, [])

    def test_offline_is_silent_and_tried_again(self):
        with self.fake(OSError("offline")):
            out = ping.send(self.cfg, sleep=lambda s: None)
        self.assertFalse(out["sent"])
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(ping.last_day(self.cfg), "")



class FirstDay(unittest.TestCase):
    """first_day: true only on the first day this copy counts; a local flag, never an id."""

    def test_true_only_on_the_first_day(self):
        import tempfile
        from form import ping
        with tempfile.TemporaryDirectory() as d:
            cfg = {"data": {"dir": d}, "stats": {}}
            self.assertTrue(ping.first_day(cfg, "2026-12-01"))
            ping._mark(cfg, "2026-12-01")
            self.assertTrue(ping.first_day(cfg, "2026-12-01"))
            self.assertFalse(ping.first_day(cfg, "2026-12-02"))
            ping._mark(cfg, "2026-12-02")
            self.assertFalse(ping.first_day(cfg, "2026-12-03"))
            state = (Path(d) / ".metrics" / "ping-state.json").read_text(encoding="utf-8")
            self.assertEqual(json.loads(state), {"last": "2026-12-02", "first": "2026-12-01"})
            ping.mark_noticed(cfg, now=0)
            self.assertEqual(json.loads(p.read_text(encoding="utf-8")) if (p := Path(d) / ".metrics" / "ping-state.json") else None,
                             {"last": "2026-12-02", "first": "2026-12-01", "noticed": "1970-01-01"})

    def test_a_copy_that_counted_before_the_flag_is_not_new(self):
        import tempfile
        from form import ping
        with tempfile.TemporaryDirectory() as d:
            cfg = {"data": {"dir": d}, "stats": {}}
            p = Path(d) / ".metrics" / "ping-state.json"
            p.parent.mkdir(parents=True)
            p.write_text(json.dumps({"last": "2026-11-30"}), encoding="utf-8")
            self.assertFalse(ping.first_day(cfg, "2026-12-01"))
            ping._mark(cfg, "2026-12-01")
            self.assertFalse(ping.first_day(cfg, "2026-12-01"))


if __name__ == "__main__":
    unittest.main()
