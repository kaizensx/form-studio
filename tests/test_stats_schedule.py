"""The signed sending schedule (form/stats_schedule.py): parse and verify, the fallback to the built-in defaults, the
schedule decision, hourly rounds carrying today so far, and "off" winning from either side. The signed fixture is
shared with the Worker's tests (services/telemetry/test/fixtures/signed-schedule.json): Ed25519 signatures are
deterministic, so the Worker's WebCrypto signature of the same body must be the same bytes."""
from __future__ import annotations

import datetime as _dt
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from form import ping, stats_schedule as ss, telemetry, tuning, usage_log
from form.modules import ed25519

FIXTURES = Path(__file__).resolve().parents[1] / "services" / "telemetry" / "test" / "fixtures"
PACK = json.loads((FIXTURES / "signed-pack.json").read_text(encoding="utf-8"))
SCHED = json.loads((FIXTURES / "signed-schedule.json").read_text(encoding="utf-8"))
SEED = bytes.fromhex(PACK["seed"])
URL = "https://form-telemetry.test.workers.dev"


def envelope(cats: dict, issued: str = "2026-12-03T10:00:00Z", seed: bytes = SEED, **extra) -> dict:
    body = json.dumps({"schema": 1, "kind": "form-schedule", "issued": issued, "categories": cats, **extra},
                      separators=(",", ":"))
    return {"body": body, "sig": ed25519.sign(seed, body.encode()).hex()}


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "studio.toml").write_text(f'[data]\ndir = "{(d / "data").as_posix()}"\n[stats]\nendpoint = "{URL}"\n',
                                       encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"FORM_CONFIG": str(d / "studio.toml"), "FORM_TUNING_PUBKEY": PACK["public"],
                                                "FORM_NO_STATS_THREAD": "1"})
        self.env.start()
        for k in ("FORM_NO_TELEMETRY", "FORM_NO_METRICS", "FORM_STATS_ENDPOINT", "FORM_NO_TUNING", "FORM_DATA"):
            os.environ.pop(k, None)
        from form import config
        self.cfg = config.load()
        self.data = self.cfg["data"]["dir"]

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def keep(self, env, now=None):
        return ss.refresh(self.cfg, now=now, force=True, fetch=lambda url, cfg=None: env)

    def share(self, since):
        telemetry.set_consent(self.cfg, True)
        st = telemetry.load_state(self.cfg)
        st["since"] = since
        st["since_t"] = _dt.datetime.fromisoformat(since).replace(tzinfo=_dt.timezone.utc).timestamp()
        telemetry.save_state(self.cfg, st)


class ParseAndVerify(Env):
    def test_the_workers_signature_verifies(self):
        got = ss.verify({"body": SCHED["body"], "sig": SCHED["sig"]})
        self.assertIsNotNone(got)
        self.assertEqual(got["categories"], SCHED["categories"])

    def test_a_bad_signature_or_another_key_is_refused(self):
        env = envelope({"count": "off"})
        self.assertIsNotNone(ss.verify(env))
        self.assertIsNone(ss.verify({**env, "sig": "00" * 64}))
        self.assertIsNone(ss.verify(env, key=ed25519.public_key(b"\x07" * 32).hex()))
        self.assertIsNone(ss.verify(env, key=""))
        self.assertIsNone(ss.verify({"body": env["body"]}))
        self.assertIsNone(ss.verify("not an envelope"))

    def test_a_tuning_pack_is_never_a_schedule(self):
        self.assertIsNone(ss.verify({"body": PACK["body"], "sig": PACK["sig"]}))
        self.assertIsNone(tuning.verify(envelope({"count": "daily"})))

    def test_parse_keeps_known_categories_and_fills_defaults(self):
        got = ss.parse(envelope({"app_use": "off", "made_up": "hourly"})["body"])
        self.assertEqual(got["categories"], {**ss.DEFAULTS, "app_use": "off"})
        self.assertIsNone(ss.parse(envelope({"app_use": "weekly"})["body"]))       # an unknown value: unread
        self.assertIsNone(ss.parse(envelope({}, issued="yesterday")["body"]))
        self.assertIsNone(ss.parse('{"schema": 2, "kind": "form-schedule"}'))
        self.assertIsNone(ss.parse("not json"))
        self.assertEqual(ss.parse(envelope({"count": "hourly"})["body"])["categories"]["count"], "daily")


class Fallback(Env):
    def test_defaults_without_a_schedule(self):
        self.assertEqual(ss.current(self.cfg), ss.DEFAULTS)
        self.assertEqual(ss.DEFAULTS["design_use"], "hourly")
        self.assertEqual(ss.source(self.cfg), "default")

    def test_a_verified_schedule_is_kept_and_used(self):
        self.keep(envelope({"app_use": "daily"}))
        self.assertEqual(ss.current(self.cfg)["app_use"], "daily")
        self.assertEqual(ss.source(self.cfg), "service")

    def test_a_bad_answer_keeps_the_last_good_one(self):
        self.keep(envelope({"app_use": "daily"}))
        self.keep({**envelope({"app_use": "off"}), "sig": "00" * 64})
        self.keep(None)
        self.assertEqual(ss.current(self.cfg)["app_use"], "daily")

    def test_an_older_schedule_does_not_replace_a_newer_one(self):
        self.keep(envelope({"app_use": "daily"}, issued="2026-12-03T10:00:00Z"))
        self.keep(envelope({"app_use": "off"}, issued="2026-12-01T10:00:00Z"))
        self.assertEqual(ss.current(self.cfg)["app_use"], "daily")

    def test_an_old_kept_schedule_falls_back_to_defaults(self):
        now = time.time()
        self.keep(envelope({"app_use": "daily"}), now=now)
        self.assertEqual(ss.current(self.cfg, now + ss.MAX_AGE_S + 60), ss.DEFAULTS)

    def test_a_kept_file_edited_by_hand_is_not_trusted(self):
        self.keep(envelope({"app_use": "daily"}))
        p = ss._path(self.cfg)
        d = json.loads(p.read_text(encoding="utf-8"))
        d["envelope"]["body"] = d["envelope"]["body"].replace("daily", "off")
        p.write_text(json.dumps(d), encoding="utf-8")
        self.assertEqual(ss.current(self.cfg), ss.DEFAULTS)

    def test_asked_at_most_every_refresh_interval(self):
        calls = []
        fetch = lambda url, cfg=None: calls.append(url) or envelope({})   # noqa: E731
        now = time.time()
        ss.refresh(self.cfg, now=now, fetch=fetch)
        ss.refresh(self.cfg, now=now + 60, fetch=fetch)
        ss.refresh(self.cfg, now=now + ss.REFRESH_S + 1, fetch=fetch)
        self.assertEqual(calls, [f"{URL}/v1/schedule"] * 2)


class Decision(Env):
    def test_due(self):
        now = time.time()
        self.assertTrue(ss.due("hourly", None, now))
        self.assertFalse(ss.due("hourly", now - 600, now))
        self.assertTrue(ss.due("hourly", now - 3600, now))
        self.assertTrue(ss.due("hourly", now - 3600 + ss.SLACK_S, now))
        self.assertFalse(ss.due("daily", now - 7200, now, last_day=usage_log.day_of(now)))
        self.assertTrue(ss.due("daily", now - 60, now, last_day="2000-01-01"))
        self.assertFalse(ss.due("off", None, now))

    def test_combine(self):
        self.assertEqual(ss.combine("daily", "hourly", "off"), "hourly")
        self.assertEqual(ss.combine("daily", "off"), "daily")
        self.assertEqual(ss.combine("off", "off"), "off")
        self.assertEqual(ss.combine(), "off")

    def test_off_here_wins_over_the_schedule(self):
        all_hourly = {k: "hourly" for k in ss.CATEGORIES}
        eff = ss.effective(self.cfg, all_hourly)                    # no yes: only the count may go
        self.assertEqual(eff, {"count": "daily", "design_use": "off", "app_use": "off", "problems": "off"})
        self.cfg["stats"]["count"] = False
        self.assertEqual(ss.effective(self.cfg, all_hourly)["count"], "off")
        with mock.patch.dict(os.environ, {"FORM_NO_TELEMETRY": "1"}):
            self.cfg["stats"]["count"] = True
            self.cfg["stats"]["share"] = True
            self.assertEqual(set(ss.effective(self.cfg, all_hourly).values()), {"off"})

    def test_off_in_the_schedule_wins_over_a_yes(self):
        self.share(usage_log.day_of(time.time() - 3 * 86400))
        eff = ss.effective(self.cfg, {"count": "off", "design_use": "off", "app_use": "daily", "problems": "hourly"})
        self.assertEqual(eff, {"count": "off", "design_use": "off", "app_use": "daily", "problems": "hourly"})

    def test_a_schedule_never_widens_the_yes(self):
        self.share(usage_log.day_of(time.time() - 3 * 86400))
        self.cfg["stats"]["kinds"] = "design_use"
        eff = ss.effective(self.cfg, {k: "hourly" for k in ss.CATEGORIES})
        self.assertEqual((eff["app_use"], eff["problems"]), ("off", "off"))


class Sending(Env):
    def setUp(self):
        super().setUp()
        self.calls = []

    def fake(self, answers=()):
        answers = list(answers)

        def req(method, url, body=None, cfg=None):
            self.calls.append((method, url, body))
            a = answers.pop(0) if answers else (200, b"{}")
            return a if isinstance(a, tuple) else (a, b"{}")
        return mock.patch.object(telemetry, "_request", side_effect=req)

    def log(self, t, name="create_design"):
        usage_log.record("tool", data_dir=self.data, t=t, name=name, ms=1500, solids=3, faces=420)

    def test_hourly_sends_today_so_far_with_only_the_hourly_kinds(self):
        # noon (UTC, the days' clock) of today: the test steps two hours on, and from 22:00 on that was tomorrow,
        # where yesterday's "today" is a finished day to send (macOS runner at 23:17 UTC, 12-03)
        t = time.time()
        now = t - t % 86400 + 12 * 3600
        self.share(usage_log.day_of(now - 2 * 86400))
        self.log(now - 86400)
        self.log(now - 5)
        sched = {"count": "daily", "design_use": "hourly", "app_use": "daily", "problems": "off"}
        with self.fake():
            out = telemetry.send(self.cfg, now=now, sleep=lambda s: None, schedule=sched)
        today, yday = usage_log.day_of(now), usage_log.day_of(now - 86400)
        self.assertEqual(out["sent"], [yday, today])
        days = {d["day"]: d for d in self.calls[0][2]["days"]}
        self.assertEqual(sorted(days[today]["tools"]), ["create_design"])
        for f in telemetry.KIND_FIELDS["app_use"] + telemetry.KIND_FIELDS["problems"]:
            self.assertEqual(days[today][f], {}, f)
        for f in telemetry.KIND_FIELDS["problems"]:
            self.assertEqual(days[yday][f], {}, f)
        self.assertNotIn(today, telemetry.load_state(self.cfg)["sent"])     # today goes again, whole, tomorrow
        self.assertIn(yday, telemetry.load_state(self.cfg)["sent"])
        # within the hour: nothing; an hour later with nothing new: nothing; with something new: today again
        with self.fake():
            self.assertEqual(telemetry.send(self.cfg, now=now + 600, schedule=sched)["skipped"], "not due")
            self.assertEqual(telemetry.send(self.cfg, now=now + 3600, schedule=sched)["skipped"], "nothing new")
            self.log(now + 3601, name="edit_design")
            self.assertEqual(telemetry.send(self.cfg, now=now + 7200, sleep=lambda s: None, schedule=sched)["sent"], [today])
        self.assertEqual(len(self.calls), 2)

    def test_daily_never_sends_today(self):
        now = time.time()
        self.share(usage_log.day_of(now - 2 * 86400))
        self.log(now - 86400)
        self.log(now - 5)
        with self.fake():
            out = telemetry.send(self.cfg, now=now, sleep=lambda s: None, schedule={k: "daily" for k in ss.CATEGORIES})
        self.assertEqual(out["sent"], [usage_log.day_of(now - 86400)])

    def test_all_off_in_the_schedule_sends_nothing(self):
        now = time.time()
        self.share(usage_log.day_of(now - 2 * 86400))
        self.log(now - 86400)
        with self.fake():
            out = telemetry.send(self.cfg, now=now, schedule={k: "off" for k in ss.CATEGORIES})
        self.assertEqual((out["skipped"], self.calls), ("off", []))

    def test_no_yes_sends_nothing_whatever_the_schedule(self):
        self.log(time.time() - 86400)
        with self.fake():
            out = telemetry.send(self.cfg, schedule={k: "hourly" for k in ss.CATEGORIES})
        self.assertEqual((out["skipped"], self.calls), ("not sharing", []))

    def test_a_service_that_refuses_today_still_gets_the_finished_days(self):
        now = time.time()
        self.share(usage_log.day_of(now - 2 * 86400))
        self.log(now - 86400)
        self.log(now - 5)
        refusal = (400, json.dumps({"error": "day is not a recent finished day", "at": "days[1]"}).encode())
        with self.fake([refusal, 200]):
            out = telemetry.send(self.cfg, now=now, sleep=lambda s: None, schedule={k: "hourly" for k in ss.CATEGORIES})
        self.assertEqual(out["sent"], [usage_log.day_of(now - 86400)])
        self.assertEqual([d["day"] for d in self.calls[1][2]["days"]], [usage_log.day_of(now - 86400)])
        self.assertEqual(telemetry.load_state(self.cfg)["partial_refused"], usage_log.day_of(now))

    def test_the_schedule_turns_the_count_off(self):
        ping.mark_noticed(self.cfg)
        self.keep(envelope({"count": "off"}))
        with mock.patch.object(telemetry, "_request", side_effect=AssertionError("no request")):
            self.assertEqual(ping.send(self.cfg, sleep=lambda s: None)["skipped"], "off by schedule")


if __name__ == "__main__":
    unittest.main()
