"""Opt-in usage statistics (form/usage_log.py, form/telemetry.py, form/stats_routes.py): off by default, nothing
identifying can get into a batch, the kill switches, sending, deletion and the same fields as the Worker."""
from __future__ import annotations

import datetime as _dt
import json
import threading
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from form import __version__, telemetry, usage_log

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "services" / "telemetry" / "test" / "fixtures"
YESTERDAY = time.time() - 86400
TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+:|-]{0,47}$")
SECRETS = ["/Users/alice", "C:\\Users\\alice", "alice@example.com", "bracket for Maya", "Maya", "secret.step",
           "sk-ant-api03", "ghp_", "192.168.1.20", "make me a hook", "No such file"]


def leaves(o, path=""):
    """Every (path, key or string value) in a JSON tree."""
    if isinstance(o, dict):
        for k, v in o.items():
            yield path, k
            yield from leaves(v, f"{path}.{k}")
    elif isinstance(o, list):
        for v in o:
            yield from leaves(v, path)
    elif isinstance(o, str):
        yield path, o


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.toml = self.dir / "studio.toml"
        self.toml.write_text(f'[data]\ndir = "{(self.dir / "data").as_posix()}"\n', encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"FORM_CONFIG": str(self.toml), "FORM_NO_STATS_THREAD": "1"})
        self.env.start()
        for k in ("FORM_NO_TELEMETRY", "FORM_NO_METRICS", "FORM_STATS_ENDPOINT", "FORM_NO_TUNING", "FORM_DATA"):
            os.environ.pop(k, None)
        from form import config
        self.cfg = config.load()
        self.data = self.cfg["data"]["dir"]

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def log(self, t=YESTERDAY, **kw):
        base = {"kind": "tool", "name": "create_design", "ms": 1500, "solids": 3, "faces": 420}
        base.update(kw)
        kind = base.pop("kind")
        return usage_log.record(kind, data_dir=self.data, t=t, **base)

    def share(self, on=True, since=None):
        telemetry.set_consent(self.cfg, on)
        if since:                                     # a yes given at the start of that day
            st = telemetry.load_state(self.cfg)
            st["since"] = since
            st["since_t"] = _dt.datetime.fromisoformat(since).replace(tzinfo=_dt.timezone.utc).timestamp()
            telemetry.save_state(self.cfg, st)


class Consent(Env):
    def test_off_by_default_and_asks_once(self):
        s = telemetry.status(self.cfg)
        self.assertFalse(s["share"])
        self.assertFalse(s["sharing"])
        self.assertTrue(s["ask"])
        self.share(False)
        s = telemetry.status(self.cfg)
        self.assertFalse(s["ask"])
        self.assertFalse(s["sharing"])
        self.assertIn("share = false", self.toml.read_text(encoding="utf-8"))

    def test_yes_is_written_to_the_config(self):
        self.share(True)
        text = self.toml.read_text(encoding="utf-8")
        self.assertIn("[stats]", text)
        self.assertIn("share = true", text)
        self.assertTrue(telemetry.sharing(self.cfg))
        self.assertEqual(telemetry.load_state(self.cfg)["since"], telemetry.today())

    def test_kill_switch_wins_over_yes(self):
        self.share(True)
        with mock.patch.dict(os.environ, {"FORM_NO_TELEMETRY": "1"}):
            self.assertFalse(telemetry.sharing(self.cfg))
            self.assertFalse(telemetry.status(self.cfg)["ask"])

    def test_placeholder_endpoint_sends_nothing(self):
        self.assertEqual(self.cfg["stats"]["endpoint"], telemetry.DEFAULT_ENDPOINT)
        self.cfg["stats"]["endpoint"] = telemetry.PLACEHOLDER          # an old saved config reads as the service
        self.assertEqual(telemetry.endpoint(self.cfg), telemetry.DEFAULT_ENDPOINT)
        self.cfg["stats"]["endpoint"] = ""
        self.assertEqual(telemetry.endpoint(self.cfg), "")
        self.share(True, since="2000-01-01")
        self.log()
        with mock.patch.object(telemetry, "_request") as req:
            out = telemetry.send(self.cfg, force=True)
        req.assert_not_called()
        self.assertEqual(out["skipped"], "no endpoint")

    def test_only_https_or_this_computer(self):
        for url, ok in (("http://example.com", False), ("https://form-telemetry.x.workers.dev", True),
                        ("http://127.0.0.1:8788", True), ("ftp://x", False)):
            self.cfg["stats"]["endpoint"] = url
            self.assertEqual(bool(telemetry.endpoint(self.cfg)), ok, url)


class NothingIdentifying(Env):
    def plant(self):
        """Lines that try to carry a path, a name, an address, a prompt and an error message."""
        self.log(name="/Users/alice/designs/secret.step")
        self.log(name="bracket for Maya")
        self.log(name="create_design", ok=False, error="No such file: /Users/alice/x.step")
        self.log(kind="feature", name="alice@example.com")
        self.log(kind="route", brief="make me a hook", route="kernel")
        self.log(kind="refine_undo", name="refine", op="C:\\Users\\alice")
        self.log(name="edit_design", solids="many", faces=-3)
        p = usage_log.path_for(self.data, usage_log.day_of(YESTERDAY))
        with open(p, "a", encoding="utf-8") as f:                 # a line written by hand, around record()
            f.write(json.dumps({"v": 1, "t": YESTERDAY, "app": __version__, "kind": "tool", "name": "sk-ant-api03-xyz",
                                "ms": 5, "ok": False, "error": "ghp_token 192.168.1.20", "prompt": "make me a hook",
                                "path": "/Users/alice", "solids": 1, "faces": 10}) + "\n")
        self.log(name="create_design")                             # one honest line

    def test_the_local_log_never_holds_text(self):
        self.plant()
        text = usage_log.path_for(self.data, usage_log.day_of(YESTERDAY)).read_text(encoding="utf-8")
        recorded = text.splitlines()[:-2] + text.splitlines()[-1:]  # every line record() wrote
        for s in SECRETS:
            self.assertNotIn(s, "\n".join(recorded), s)

    def test_a_batch_carries_only_identifiers_and_numbers(self):
        self.plant()
        batch = telemetry.build(self.cfg)
        text = json.dumps(batch)
        for s in SECRETS:
            self.assertNotIn(s, text, s)
        self.assertEqual(set(batch), {"schema", "install_id", "days"})
        self.assertRegex(batch["install_id"], r"^[0-9a-f]{32}$")
        for d in batch["days"]:
            self.assertEqual(tuple(d), telemetry.FIELDS)
            for path, v in leaves(d):
                self.assertRegex(v, TOKEN, f"{path}: {v!r}")
        day = batch["days"][0]
        self.assertEqual(day["tools"]["create_design"]["n"], 2)        # the planted names are gone, the honest ones count
        self.assertEqual(set(day["tools"]), {"create_design", "edit_design"})
        self.assertEqual(day["errors"], {})                          # a sentence is not an error class
        self.assertNotIn("prompt", text)
        self.assertEqual(set(day["sizes"]["faces"]), {"0-99", "100-999"})

    def test_never_geometry_or_exact_sizes(self):
        self.log(solids=7, faces=123_456)
        day = telemetry.build(self.cfg)["days"][0]
        self.assertNotIn("123456", json.dumps(day))
        self.assertEqual(day["sizes"], {"solids": {"6-20": 1}, "faces": {"100k+": 1}})

    def test_metrics_kill_switch(self):
        with mock.patch.dict(os.environ, {"FORM_NO_METRICS": "1"}):
            self.assertFalse(self.log())
        self.assertEqual(usage_log.days(self.data), [])

    def test_the_same_fields_as_the_worker(self):
        js = (ROOT / "services" / "telemetry" / "src" / "index.js").read_text(encoding="utf-8")
        for name, ours in (("BASE_FIELDS", telemetry.BASE_FIELDS), ("SIGNAL_FIELDS", telemetry.SIGNAL_FIELDS)):
            m = re.search(rf"export const {name} = \[(.*?)\];", js)
            self.assertEqual(tuple(re.findall(r'"([a-z_]+)"', m.group(1))), ours, name)
        fx = json.loads((FIXTURES / "day-from-app.json").read_text(encoding="utf-8"))
        self.assertEqual(tuple(fx), telemetry.FIELDS)

    def test_the_worker_fixture_is_what_the_app_makes(self):
        lines = json.loads((FIXTURES / "app-log-lines.json").read_text(encoding="utf-8"))
        got = telemetry.summarise(lines, "DAY", {"os": "macos", "arch": "arm64", "renderer": "gpu"})[0]
        self.assertEqual(got, json.loads((FIXTURES / "day-from-app.json").read_text(encoding="utf-8")))


class Sending(Env):
    """The finished-day rounds, with every kind on the daily schedule (the hourly rounds: test_stats_schedule.py)."""
    def setUp(self):
        super().setUp()
        self.cfg["stats"]["endpoint"] = "https://form-telemetry.test.workers.dev"
        self.calls = []
        from form import stats_schedule
        daily = mock.patch.object(stats_schedule, "DEFAULTS", {k: "daily" for k in stats_schedule.CATEGORIES})
        daily.start()
        self.addCleanup(daily.stop)

    def fake(self, answers):
        answers = list(answers)

        def req(method, url, body=None, cfg=None):
            self.calls.append((method, url, body))
            a = answers.pop(0) if answers else 200
            if isinstance(a, Exception):
                raise a
            return a, b"{}"
        return mock.patch.object(telemetry, "_request", side_effect=req)

    def test_nothing_without_a_yes(self):
        self.log()
        with self.fake([200]):
            out = telemetry.send(self.cfg)
        self.assertEqual(self.calls, [])
        self.assertEqual(out["skipped"], "not sharing")

    def test_once_a_day_only_days_since_the_yes(self):
        self.log(t=time.time() - 3 * 86400)                  # before the yes: never sent
        self.share(True, since=usage_log.day_of(time.time() - 86400))
        self.log()
        self.log(t=time.time())                              # today: not finished, not sent
        with self.fake([200]):
            out = telemetry.send(self.cfg, sleep=lambda s: None)
            again = telemetry.send(self.cfg, sleep=lambda s: None)
        self.assertEqual(out["sent"], [usage_log.day_of(YESTERDAY)])
        self.assertEqual(again["skipped"], "already today")
        self.assertEqual(len(self.calls), 1)
        method, url, body = self.calls[0]
        self.assertEqual((method, url), ("POST", "https://form-telemetry.test.workers.dev/v1/ingest"))
        self.assertEqual([d["day"] for d in body["days"]], [usage_log.day_of(YESTERDAY)])
        self.assertEqual(telemetry.pending(self.cfg)["batch"]["days"], [])  # sent days are not sent again

    def test_the_hours_before_the_yes_never_go(self):
        """The day of the yes is sent from the moment of the yes on: the lines written before it stay here."""
        day = usage_log.day_of(YESTERDAY)
        noon = _dt.datetime.fromisoformat(day).replace(tzinfo=_dt.timezone.utc).timestamp() + 12 * 3600
        self.log(t=noon - 3600, name="before_the_yes")
        telemetry.set_consent(self.cfg, True, now=noon)
        self.assertEqual(telemetry.load_state(self.cfg)["since"], day)
        self.log(t=noon + 3600, name="after_the_yes")
        tools = telemetry.build(self.cfg)["days"][0]["tools"]
        self.assertEqual(sorted(tools), ["after_the_yes"])
        st = telemetry.load_state(self.cfg)
        del st["since_t"]                             # a yes recorded without its moment: that day stays here
        telemetry.save_state(self.cfg, st)
        self.assertEqual(telemetry.build(self.cfg)["days"], [])

    def test_a_refused_day_is_dropped_and_the_rest_goes(self):
        self.share(True, since="2000-01-01")
        self.log(t=time.time() - 3 * 86400)
        self.log()
        bad = usage_log.day_of(time.time() - 3 * 86400)
        answers = [(400, json.dumps({"error": "app is not a version", "at": "days[0]"}).encode()), (200, b"{}")]

        def req(method, url, body=None, cfg=None):
            self.calls.append((method, url, body))
            return answers.pop(0)
        with mock.patch.object(telemetry, "_request", side_effect=req):
            out = telemetry.send(self.cfg, sleep=lambda s: None)
        self.assertEqual(out["rejected"], [bad])
        self.assertEqual(out["sent"], [usage_log.day_of(YESTERDAY)])
        self.assertEqual([d["day"] for d in self.calls[1][2]["days"]], [usage_log.day_of(YESTERDAY)])
        st = telemetry.load_state(self.cfg)
        self.assertEqual([r["day"] for r in st["rejected"]], [bad])
        self.assertEqual(st["rejected"][0]["reason"], "app is not a version")
        self.assertEqual(telemetry.status(self.cfg)["rejected"], 1)
        self.assertNotIn(bad, telemetry.unsent_days(self.cfg), "a refused day is never sent again")

    def _refused_once(self, answer: dict):
        """Two unsent days, the Worker answers 400 with `answer`: what send() says and what is still unsent after."""
        self.share(True, since="2000-01-01")
        self.log(t=time.time() - 3 * 86400)
        self.log()
        answers = [(400, json.dumps(answer).encode())]

        def req(method, url, body=None, cfg=None):
            self.calls.append((method, url, body))
            return answers.pop(0) if answers else (500, b"")
        with mock.patch.object(telemetry, "_request", side_effect=req):
            out = telemetry.send(self.cfg, sleep=lambda s: None)
        return out, telemetry.unsent_days(self.cfg), telemetry.load_state(self.cfg)

    def test_a_batch_level_refusal_keeps_every_day(self):
        """S1: a 400 that names no day (schema, install id, not JSON) drops nothing: every day goes again tomorrow."""
        days = [usage_log.day_of(time.time() - 3 * 86400), usage_log.day_of(YESTERDAY)]
        for answer in ({"error": "schema is not 1"}, {"error": "The batch is not JSON."},
                       {"error": "install_id is not 32 hex digits", "at": ""}, {"error": "x", "at": "days[7]"}):
            with self.subTest(answer=answer):
                self.calls = []
                st = telemetry.load_state(self.cfg)
                st.pop("last_try", None)
                telemetry.save_state(self.cfg, st)
                out, unsent, st = self._refused_once(answer)
                self.assertEqual(len(self.calls), 1, "no second round in the same run")
                self.assertEqual(out["rejected"], [])
                self.assertEqual(out["sent"], [])
                self.assertEqual(unsent, days)
                self.assertFalse(st.get("rejected"))

    def test_a_day_not_yet_finished_in_utc_is_tried_again(self):
        """S3: a clock ahead of UTC midnight: the Worker sees the day as today. Kept, never refused for good."""
        out, unsent, st = self._refused_once({"error": "day is not a recent finished day", "at": "days[1]"})
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(out["rejected"], [])
        self.assertIn(usage_log.day_of(YESTERDAY), unsent)
        self.assertEqual(len(unsent), 2)
        self.assertFalse(st.get("rejected"))

    def test_only_the_named_day_is_refused(self):
        """S1: a 400 at days[i] rejects that day alone; the other day goes in the next round."""
        out, unsent, st = self._refused_once({"error": "app is not a version", "at": "days[1]"})
        self.assertEqual(out["rejected"], [usage_log.day_of(YESTERDAY)])
        self.assertEqual([r["day"] for r in st["rejected"]], [usage_log.day_of(YESTERDAY)])
        self.assertEqual(unsent, [usage_log.day_of(time.time() - 3 * 86400)])

    def test_a_batch_already_in_counts_as_sent(self):
        self.share(True, since="2000-01-01")
        self.log()
        with self.fake([409]):
            out = telemetry.send(self.cfg, sleep=lambda s: None)
        self.assertEqual(out["sent"], [usage_log.day_of(YESTERDAY)])
        self.assertEqual(len(self.calls), 1)

    def test_a_day_is_sent_under_its_plain_version(self):
        self.share(True, since="2000-01-01")
        usage_log.record("tool", "a", data_dir=self.data, t=YESTERDAY, app="1.1.0-dev")
        usage_log.record("tool", "b", data_dir=self.data, t=YESTERDAY, app="local build")
        days = telemetry.build(self.cfg)["days"]
        self.assertEqual([(d["app"], sorted(d["tools"])) for d in days], [("1.1.0", ["a"])])

    def test_retries_then_stays_silent(self):
        self.share(True, since="2000-01-01")
        self.log()
        with self.fake([OSError("offline"), 503, OSError("offline")]):
            out = telemetry.send(self.cfg, sleep=lambda s: None)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(out["sent"], [])
        self.assertTrue(telemetry.pending(self.cfg)["batch"]["days"])       # kept for tomorrow

    def test_a_refusal_is_not_retried(self):
        self.share(True, since="2000-01-01")
        self.log()
        with self.fake([400]):
            telemetry.send(self.cfg, sleep=lambda s: None)
        self.assertEqual(len(self.calls), 1)

    def test_pending_is_the_exact_json(self):
        self.share(True, since="2000-01-01")
        self.log()
        p = telemetry.pending(self.cfg)
        self.assertEqual(json.loads(p["json"]), telemetry.build(self.cfg))
        with self.fake([200]):
            telemetry.send(self.cfg, sleep=lambda s: None)
        self.assertEqual(self.calls[0][2], p["batch"])

    def test_delete_my_data_renews_the_id(self):
        old = telemetry.install_id(self.cfg)
        with self.fake([200]):
            out = telemetry.delete(self.cfg, sleep=lambda s: None)
        self.assertEqual(self.calls[0][:2], ("DELETE", f"https://form-telemetry.test.workers.dev/v1/install/{old}"))
        self.assertTrue(out["deleted"])
        self.assertNotEqual(telemetry.install_id(self.cfg), old)

    def test_a_delete_that_fails_is_retried_later(self):
        old = telemetry.install_id(self.cfg)
        with self.fake([OSError(), OSError(), OSError()]):
            out = telemetry.delete(self.cfg, sleep=lambda s: None)
        self.assertTrue(out["queued"])
        self.calls.clear()
        with self.fake([200]):
            telemetry.send(self.cfg, sleep=lambda s: None)
        self.assertEqual(self.calls[0][:2], ("DELETE", f"https://form-telemetry.test.workers.dev/v1/install/{old}"))
        self.assertEqual(telemetry.load_state(self.cfg).get("pending_delete"), [])


class NeverFromATest(Env):
    """B1: a test process never starts the daily thread and never reaches a statistics address but this computer's,
    however many engines it makes and whatever the settings say."""

    def test_this_process_knows_it_is_a_test(self):
        from form import test_run
        self.assertTrue(test_run())

    def test_a_setup_starts_no_thread(self):
        from form import setup_app

        class Studio:
            def kernel_id(self):
                return "k"
        os.environ.pop("FORM_NO_STATS_THREAD", None)          # even without the switch
        before = {t.name for t in threading.enumerate()}
        with mock.patch.object(threading.Thread, "start", autospec=True, side_effect=threading.Thread.start) as started:
            for _ in range(3):
                setup_app.Setup(self.cfg, Studio())
        names = [c.args[0].name for c in started.call_args_list]
        self.assertNotIn("form-stats-daily", names)
        self.assertNotIn("form-stats-daily", {t.name for t in threading.enumerate()} - before)

    def test_one_thread_per_process(self):
        spawned = []
        with mock.patch.dict(telemetry._daily, clear=True):
            os.environ.pop("FORM_NO_STATS_THREAD", None)
            self.assertTrue(telemetry.start(self.cfg, spawn=spawned.append))
            other = dict(self.cfg)
            self.assertFalse(telemetry.start(other, spawn=spawned.append))
            self.assertEqual(len(spawned), 1)
            self.assertIs(telemetry._daily["cfg"], other, "a later engine hands over its settings")
        with mock.patch.dict(os.environ, {"FORM_NO_STATS_THREAD": "1"}), mock.patch.dict(telemetry._daily, clear=True):
            self.assertFalse(telemetry.start(self.cfg, spawn=spawned.append))
        self.assertEqual(len(spawned), 1)

    def test_no_request_leaves_for_the_service(self):
        from form import net, ping, tuning
        with mock.patch.object(net, "urlopen", side_effect=AssertionError("reached the network")) as op:
            for url in (telemetry.DEFAULT_ENDPOINT, "https://example.org"):
                with self.assertRaises(PermissionError):
                    telemetry._request("POST", f"{url}/v1/ping", {})
                with self.assertRaises(PermissionError):
                    tuning._get(f"{url}/v1/tuning")
            cfg = {**self.cfg, "stats": {"endpoint": telemetry.DEFAULT_ENDPOINT, "share": True, "asked": "1.0.0"}}
            ping.mark_noticed(cfg)
            self.assertEqual(ping.send(cfg, sleep=lambda s: None)["skipped"], "unreachable")
            op.assert_not_called()
        self.assertTrue(telemetry.local_url("http://127.0.0.1:9/v1/ping"))
        self.assertFalse(telemetry.local_url("http://127.0.0.1.evil.example/v1/ping"))

    def test_tests_and_ci_are_off_by_default(self):
        """form/__init__.py: a test run sets both switches for itself and the processes it starts; CI sets them too
        (scripts/ci/test_shards.py, the workflows, .github/ci-studio.toml)."""
        import subprocess
        import sys
        code = "import os, form; print(os.environ.get('FORM_NO_STATS_THREAD'), os.environ.get('FORM_STATS_ENDPOINT'))"
        env = {k: v for k, v in os.environ.items() if k not in ("FORM_NO_STATS_THREAD", "FORM_STATS_ENDPOINT")}
        env["FORM_TESTING"] = "1"
        out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, cwd=str(ROOT))
        self.assertEqual(out.stdout.split(), ["1", "off"], out.stderr)
        toml = (ROOT / ".github" / "ci-studio.toml").read_text(encoding="utf-8")
        self.assertRegex(toml, r"(?m)^\[stats\]\s*\n(?:.*\n)*?count = false")
        shards = (ROOT / "scripts" / "ci" / "test_shards.py").read_text(encoding="utf-8")
        for k in ("FORM_NO_STATS_THREAD", "FORM_STATS_ENDPOINT"):
            self.assertIn(k, shards)


class Routes(Env):
    def test_engine_routes(self):
        from form import stats_routes
        st = mock.Mock(cfg=self.cfg)
        self.assertTrue(stats_routes.route_get(st, "/api/stats", {})["ask"])
        self.assertIn("json", stats_routes.route_get(st, "/api/stats/pending", {}))
        self.assertTrue(stats_routes.route_post(st, "/api/stats/consent", {"share": True})["share"])
        self.assertFalse(stats_routes.route_post(st, "/api/stats/consent", {"share": False})["share"])
        from form.studio import StudioError
        with self.assertRaises(StudioError):
            stats_routes.route_post(st, "/api/stats/consent", {"share": "yes"})
        self.log()
        # yesterday's line, and today's: the answer is a first-run step (usage_app.FUNNEL "consent_answered")
        self.assertEqual(stats_routes.route_post(st, "/api/stats/forget-local", {})["removed"], 2)
        self.assertIsNone(stats_routes.route_get(st, "/api/other", {}))


class ToolTiming(Env):
    def test_wrap_tool_keeps_the_signature_and_records(self):
        import asyncio
        import inspect
        os.environ["FORM_DATA"] = self.data

        async def create_design(name: str, source: str = "") -> dict:
            return {"solids": 2, "faces": 300}

        async def failing(project: str) -> dict:
            raise ValueError("secret text /Users/alice")
        w, f = usage_log.wrap_tool(create_design), usage_log.wrap_tool(failing)
        self.assertEqual(inspect.signature(w), inspect.signature(create_design))
        self.assertEqual(w.__name__, "create_design")
        asyncio.run(w("x"))
        with self.assertRaises(ValueError):
            asyncio.run(f("p"))
        lines = usage_log.read_day(self.data, telemetry.today())
        self.assertEqual([(r["name"], r["ok"], r["error"], r.get("solids")) for r in lines],
                         [("create_design", True, "", 2), ("failing", False, "ValueError", None)])
        self.assertNotIn("alice", json.dumps(lines))



class ResetInput(unittest.TestCase):
    """D6c: the deploy workflow's reset input is off by default, runs only when kaizensx starts it by hand, and clears
    every data table the migrations create (keeping the schema)."""

    def test_reset_is_guarded_and_covers_every_table(self):
        wf = (ROOT / ".github" / "workflows" / "telemetry-deploy.yml").read_text(encoding="utf-8")
        self.assertRegex(wf, r"reset:\n\s+description: .*\n\s+type: boolean\n\s+default: false")
        self.assertRegex(wf, r"confirm:\n\s+description: .*\n\s+type: string\n\s+default: \"\"")
        step = wf[wf.index("- name: Reset the statistics data"):]
        step = step[:step.index("- name: Deploy the Worker")]
        for must in ("github.event_name == 'workflow_dispatch'", "inputs.reset", "github.actor == 'kaizensx'",
                     "inputs.confirm == 'empty the statistics'",
                     "github.triggering_actor == 'kaizensx'", "steps.creds.outputs.ok == 'true'",
                     'd1 execute form-telemetry --remote --command', "Rows before", "Rows after"):
            self.assertIn(must, step)
        self.assertNotIn("DROP", step.upper().replace("DROPPED", ""))
        self.assertNotIn("${{ inputs", step)                     # no input expanded into the script
        tables = set(re.search(r'tables="([a-z_ ]+)"', step).group(1).split())
        made = set()
        for m in sorted((ROOT / "services" / "telemetry" / "migrations").glob("*.sql")):
            made |= set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", m.read_text(encoding="utf-8"), re.I))
        self.assertEqual(tables, made)
        self.assertIn("DELETE FROM $t;", step)
        # a ticked reset without the exact confirmation fails the run before anything is deleted or deployed
        refused = wf[wf.index("- name: Reset refused (confirmation missing)"):wf.index("- name: Cloudflare credentials present?")]
        self.assertIn("inputs.confirm != 'empty the statistics'", refused)
        self.assertIn("exit 1", refused)
        self.assertLess(wf.index("Reset refused (confirmation missing)"), wf.index("- name: Cloudflare credentials present?"))


class HourlyMarketing(unittest.TestCase):
    """The marketing numbers are collected hourly and each run upserts the day's snapshot (one row per day and
    source on the Worker), re-reading yesterday's final numbers only while the day is being closed."""

    def test_workflow_runs_hourly_from_the_default_branch(self):
        wf = (ROOT / ".github" / "workflows" / "marketing-collect.yml").read_text(encoding="utf-8")
        self.assertIn('- cron: "40 * * * *"', wf)
        self.assertIn("cancel-in-progress: false", wf)
        self.assertIn("permissions: {}", wf)
        self.assertNotIn("${{ inputs", wf[wf.index("run: python"):])        # no input expanded into the script

    def test_a_run_posts_today_and_closes_yesterday_only_early(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("collect_marketing", ROOT / "scripts" / "telemetry" / "collect_marketing.py")
        cm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cm)
        utc = _dt.timezone.utc
        self.assertEqual(cm.plan(_dt.datetime(2026, 12, 3, 0, 40, tzinfo=utc)), ("2026-12-03", "2026-12-02"))
        self.assertEqual(cm.plan(_dt.datetime(2026, 12, 3, 5, 40, tzinfo=utc)), ("2026-12-03", "2026-12-02"))
        self.assertEqual(cm.plan(_dt.datetime(2026, 12, 3, 6, 40, tzinfo=utc)), ("2026-12-03", None))
        self.assertEqual(cm.plan(_dt.datetime(2026, 12, 3, 23, 40, tzinfo=utc), True), ("2026-12-03", "2026-12-02"))
        # the same hour twice gives the same days: the Worker replaces the day's row, so a rerun adds nothing
        t = _dt.datetime(2026, 12, 3, 14, 40, tzinfo=utc)
        self.assertEqual(cm.plan(t), cm.plan(t))


class DevelopmentRuns(unittest.TestCase):
    """S5: --shot, --check, --tree and --uitest started by hand on a developer's machine send nothing."""

    def test_a_development_run_has_no_endpoint_and_no_thread(self):
        from form.app.main import quiet_statistics
        for flag_env in ({}, {"FORM_STATS_ENDPOINT": "https://form-telemetry.example.workers.dev"},
                         {"FORM_NO_STATS_THREAD": "0"}):
            env = dict(flag_env)
            quiet_statistics(True, env)
            self.assertEqual(env["FORM_STATS_ENDPOINT"], "off", flag_env)
            self.assertEqual(env["FORM_NO_STATS_THREAD"], "1", flag_env)
        env = {"FORM_STATS_ENDPOINT": "http://127.0.0.1:9"}             # a journey's own address on this computer
        quiet_statistics(True, env)
        self.assertEqual(env["FORM_STATS_ENDPOINT"], "http://127.0.0.1:9")
        env = {}
        quiet_statistics(False, env)                                     # the app a person opens: as it is
        self.assertEqual(env, {})

    def test_main_quiets_statistics_right_after_reading_the_flags(self):
        src = (ROOT / "form" / "app" / "main.py").read_text(encoding="utf-8")
        dev = src.index("dev = bool(args.shot or args.check or args.tree or args.uitest)")
        quiet = src.index("quiet_statistics(dev, os.environ)")
        self.assertLess(dev, quiet)
        self.assertLess(quiet, src.index("cfg = config.load()", dev))


if __name__ == "__main__":
    unittest.main()
