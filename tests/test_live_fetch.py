"""Form Studio Live: fetch, cache and fall back (form/live/__init__.py), the status route, the CLI and the daily hook.

A file:// channel with a test key (tests/fixtures/live_kit.py). Nothing here reaches the network: an https index in a
test run is refused by telemetry.guard and reads as offline."""
import io
import json
import os
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import live  # noqa: E402
from tests.fixtures.live_kit import REMEDY, Kit, stamp  # noqa: E402


class Fetch(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.k = Kit(self.td.name)
        self.ctx = self.k.active()
        self.ctx.__enter__()

    def tearDown(self):
        self.ctx.__exit__(None, None, None)
        self.td.cleanup()

    def test_fetch_and_use(self):
        st = self.k.publish(remedies=[REMEDY])
        self.assertEqual(st["source"], "live")
        self.assertEqual(st["why"], "ok")
        self.assertEqual(st["sections"], ["remedies"])
        self.assertTrue((self.k.data / ".live" / "index.json").is_file())
        self.assertEqual(live.section("remedies")[0]["id"], "gemini_quota")

    def test_nothing_published_is_quiet(self):
        st = live.refresh(self.k.cfg(), force=True)                    # no index.json at all
        self.assertEqual((st["source"], st["why"]), ("bundled", "not_published"))
        self.assertIn("bundled", st["line"])
        self.assertIsNone(live.pack(self.k.cfg()))

    def test_offline_keeps_the_cache(self):
        self.k.publish(remedies=[REMEDY])
        (self.k.root / "v1" / "index.json").unlink()
        st = live.refresh(self.k.cfg(), force=True)
        self.assertEqual(st["source"], "live")                           # the last good pack stays in use
        self.assertEqual(live.section("remedies")[0]["id"], "gemini_quota")

    def test_https_in_a_test_run_is_offline_never_raises(self):
        with mock.patch.dict(os.environ, {"FORM_LIVE_URL": "https://raw.githubusercontent.com/x/live/v1/index.json"}):
            st = live.refresh(self.k.cfg(), force=True)
        self.assertEqual(st["source"], "bundled")
        self.assertEqual(json.loads((self.k.data / ".live" / "state.json").read_text())["why"], "offline")

    def test_once_a_day(self):
        self.k.publish(remedies=[REMEDY])
        calls = []

        def fetch(u, cap, etag=""):
            calls.append(u)
            raise OSError("no")
        live.refresh(self.k.cfg(), fetch=fetch)
        self.assertEqual(calls, [])                                       # tried under a day ago
        live.refresh(self.k.cfg(), force=True, fetch=fetch)
        self.assertEqual(len(calls), 1)

    def test_bad_new_index_keeps_the_old(self):
        self.k.publish(remedies=[REMEDY])
        other = Kit(self.td.name + "/o")
        env = other.index_env([])
        (self.k.root / "v1" / "index.json").write_text(json.dumps(env))
        st = live.refresh(self.k.cfg(), force=True)
        self.assertEqual(st["source"], "live")
        self.assertEqual(json.loads((self.k.data / ".live" / "state.json").read_text())["why"], "bad_signature")

    def test_lower_serial_refused_after_a_higher(self):
        e = self.k.pack(remedies=[REMEDY])
        self.k.index([e], serial=5)
        live.refresh(self.k.cfg(), force=True)
        e2 = self.k.pack(remedies=[])
        self.k.index([e2], serial=4)
        live.refresh(self.k.cfg(), force=True)
        self.assertEqual(live.pack(self.k.cfg())["serial"], 5)

    def test_revoked_after_fetch(self):
        e = self.k.pack(remedies=[REMEDY])
        self.k.index([e], serial=1)
        live.refresh(self.k.cfg(), force=True)
        self.k.index([e], serial=2, revoked=[e["sha256"]])
        st = live.refresh(self.k.cfg(), force=True)
        self.assertEqual(st["source"], "bundled")

    def test_cache_reverified_on_read(self):
        self.k.publish(remedies=[REMEDY])
        f = next((self.k.data / ".live").glob("pack-*.json.gz"))
        raw = bytearray(f.read_bytes())
        raw[20] ^= 1
        f.write_bytes(bytes(raw))
        live._memo.clear()
        self.assertIsNone(live.pack(self.k.cfg()))

    def test_expired_cache_not_used(self):
        e = self.k.pack(remedies=[REMEDY])
        self.k.index([e], issued=stamp(-2), expires=stamp(1))
        live.refresh(self.k.cfg(), force=True)
        self.assertIsNotNone(live.pack(self.k.cfg()))
        live._memo.clear()
        with mock.patch("time.time", return_value=time.time() + 3 * 86400):
            self.assertIsNone(live.pack(self.k.cfg()))

    def test_no_pack_for_this_version(self):
        e = self.k.pack(app={"min": "2.0.0", "below": "2.1.0"})
        self.k.index([e])
        st = live.refresh(self.k.cfg(), force=True)
        self.assertEqual((st["source"], st["why"]), ("bundled", "no_pack_for_version"))

    def test_old_packs_pruned(self):
        for i in range(4):
            e = self.k.pack(remedies=[dict(REMEDY, message=f"m{i}")])
            self.k.index([e], serial=i + 1)
            live.refresh(self.k.cfg(), force=True)
        self.assertLessEqual(len(list((self.k.data / ".live").glob("pack-*.json.gz"))), 2)


class Switches(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.k = Kit(self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def test_off_switches(self):
        with self.k.active():
            self.k.publish(remedies=[REMEDY])
        for env, cfg, why in (({"FORM_NO_LIVE": "1"}, {}, "off_env"),
                              ({}, {"live": False}, "off_setting"),
                              ({}, {"check": False}, "updates_off"),
                              ({"FORM_NO_UPDATE_CHECK": "1"}, {}, "updates_off"),
                              ({"FORM_LIVE_DEV": ""}, {}, None)):
            with self.k.active(**env):
                c = self.k.cfg(**cfg)
                if why is None:
                    with mock.patch.object(live, "version", lambda: "1.1.0-dev"):
                        self.assertEqual(live.why_off(c), "dev_build")
                    continue
                self.assertEqual(live.why_off(c), why)
                self.assertIsNone(live.pack(c))
                self.assertEqual(live.status(c)["source"], "bundled")
                calls = []
                live.refresh(c, force=True, fetch=lambda *a, **k: calls.append(a))
                self.assertEqual(calls, [], why)                          # nothing fetched while off

    def test_section_switch(self):
        with self.k.active():
            self.k.publish(remedies=[REMEDY])
            live._cfg_cache["cfg"] = {**self.k.cfg(), "live": {"remedies": False}}
            self.assertIsNone(live.section("remedies"))

    def test_no_key_off(self):
        with self.k.active(FORM_LIVE_PUBKEY=""), mock.patch.object(live._keys, "LIVE_PUBKEYS", ()):
            self.assertEqual(live.why_off(self.k.cfg()), "no_key")


class Surfaces(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.k = Kit(self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def test_routes(self):
        from form.live import routes
        st = mock.Mock(cfg=self.k.cfg())
        with self.k.active():
            self.k.publish(remedies=[REMEDY])
            got = routes.route_get(st, "/api/live", {})
            self.assertEqual(got["source"], "live")
            self.assertIsNone(routes.route_get(st, "/api/other", {}))
            with mock.patch("threading.Thread") as th:
                self.assertTrue(routes.route_post(st, "/api/live/refresh", {})["checking"])
                th.assert_called_once()
            self.assertEqual(routes.route_post(st, "/api/live/hit", {"id": "gemini_quota", "event": "shown"}), {"ok": True})
            from form import usage_log
            rows = [r for d in usage_log.days(self.k.data) for r in usage_log.read_day(self.k.data, d) if r["kind"] == "live"]
            self.assertEqual((rows[-1]["name"], rows[-1]["item"]), ("remedy_shown", "gemini_quota"))
            from form.studio import StudioError
            with self.assertRaises(StudioError):
                routes.route_post(st, "/api/live/hit", {"id": "Not An Id", "event": "shown"})

    def test_cli(self):
        from form.live import cli
        with self.k.active():
            self.k.publish(remedies=[REMEDY])
            buf = io.StringIO()
            with mock.patch("form.config.load", return_value=self.k.cfg()), redirect_stdout(buf):
                self.assertEqual(cli.main(["status"]), 0)
            self.assertEqual(json.loads(buf.getvalue())["source"], "live")
            with mock.patch("form.config.load", return_value=self.k.cfg()), redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["bogus"]), 2)

    def test_daily_thread_refreshes_live(self):
        import inspect

        from form import telemetry
        src = inspect.getsource(telemetry._loop)
        self.assertIn("live.refresh(cfg)", src)

    def test_settings_default_and_field(self):
        from form import config, config_edit
        self.assertIs(config.DEFAULTS["updates"]["live"], True)
        self.assertEqual(config_edit.SCHEMA["updates.live"]["type"], "bool")


if __name__ == "__main__":
    unittest.main()
