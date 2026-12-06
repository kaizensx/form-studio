"""How in-app updates end, in the usage statistics (form/usage_app.py event "update", form/appupdate.py _count).

The start after an update reads the helper's log (appupdate._settle) and records one line: the outcome, the mode and
action, the versions it went from and to (X.Y.Z), the installer's exit code and how many agents' tool servers were
ended for it. Each RESULT form the helpers write is pinned here, so a broken update on one system (1.2.0 on Windows:
Inno Setup code 5, files held by an agent's tool server) shows on the dashboard. The line goes out only in the daily
summary, only with the person's yes, and only from a release build; nothing of the log (paths, names) is kept.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from form import appupdate, config, telemetry, updates, usage_app, usage_log

TO = "9.9.9"
ENV = {"os": "windows", "arch": "x64", "renderer": "gpu"}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-updstats-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = {k: dict(v) for k, v in config.DEFAULTS.items()}
        self.cfg["data"]["dir"] = str(self.tmp / "data")
        self.data = self.cfg["data"]["dir"]
        self.root = appupdate.root(self.cfg)
        self.root.mkdir(parents=True)
        self.here = telemetry.app_version(updates.__version__)
        env = mock.patch.dict(os.environ, {"FORM_NO_STATS_THREAD": "1"})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("FORM_NO_METRICS", None)

    def marker(self, **kw) -> dict:
        m = {"action": "apply", "version": TO, "from": updates.__version__, "mode": "installer", "keep": "", "old": "",
             "log": str(self.root / appupdate.LOG), "pid": 999_999_9, "ts": time.time() - 3600, "helper_pid": 0}
        m.update(kw)
        (self.root / appupdate.APPLYING).write_text(json.dumps(m), encoding="utf-8")
        return m

    def log(self, *lines):
        (self.root / appupdate.LOG).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def lines(self) -> list[dict]:
        return [r for r in usage_log.read_day(self.data, usage_log.day_of(time.time()))
                if r.get("kind") == "app" and r.get("name") == "update"]

    def updates_field(self) -> dict:
        rows = usage_log.read_day(self.data, usage_log.day_of(time.time()))
        return telemetry.summarise(rows, "D", ENV)[0]["updates"]

    def settle(self, version: str | None = None) -> dict:
        with mock.patch.object(updates, "__version__", version or updates.__version__):
            appupdate.reconcile(self.cfg)
        got = self.lines()
        self.assertEqual(len(got), 1, got)
        return got[0]


class EachResult(Fixture):
    """One line per settled update, from every way the helpers end."""

    def test_ok(self):
        self.marker(mode="swap")
        self.log("x helper started", "KEPT x", "RESULT ok")
        r = self.settle(TO)
        self.assertEqual((r["item"], r["value"], r["action"], r["from_v"], r["to_v"], r["n"]),
                         ("ok", "swap", "apply", self.here, TO, 0))
        self.assertNotIn("code", r)
        self.assertEqual(self.updates_field()["results"], {f"apply|swap|{self.here}|{TO}": {"ok": 1}})

    def test_installer_failed_with_its_code_and_the_tool_servers_ended(self):
        # what 1.2.0 did on Windows: an agent's tool server held FORM.exe, Inno Setup stopped with code 5
        self.marker(tool_servers=["FORM.exe 4242 (started by Code.exe)"])
        self.log("x Form Studio has closed; running the installer",
                 "ended tool server process 5120 (started by Antigravity.exe, process 77); it starts again",
                 "x the installer ended with code 5",
                 "in use by FORM (process 5120) C:\\Users\\alice\\AppData\\Local\\Programs\\Form Studio\\FORM.exe",
                 'RESULT failed The installer stopped with code 5 (its log: "C:\\Users\\alice\\setup.log").')
        r = self.settle()
        self.assertEqual((r["item"], r["value"], r["code"], r["n"]), ("failed", "installer", 5, 2))
        key = f"apply|installer|{self.here}|{TO}"
        self.assertEqual(self.updates_field(), {"results": {key: {"failed": 1}}, "codes": {key: {"5": 1}},
                                                "tool_servers": {key: {"2-3": 1}}, "steps": {}})
        kept = "\n".join(p.read_text(encoding="utf-8") for p in usage_log.folder(self.data).glob("events-*"))
        for word in ("alice", "Antigravity", "Code.exe", "setup.log", "5120", "Programs"):
            self.assertNotIn(word, kept)

    def test_a_large_windows_exit_code_is_kept_as_an_integer(self):
        self.marker()
        self.log("x the installer ended with code -1073741819",
                 'RESULT failed The installer stopped with code -1073741819 (its log: "x").')
        self.assertEqual(self.settle()["code"], -1073741819)

    def test_nothing_changed(self):
        self.marker(mode="swap")
        self.log("RESULT failed The app folder is still in use by another program, so nothing was changed.")
        r = self.settle()
        self.assertEqual((r["item"], r["value"]), ("failed", "swap"))
        self.assertNotIn("code", r)

    def test_restored(self):
        self.marker(mode="swap")
        self.log("RESULT failed The new version could not be put in place, see the log.")
        self.assertEqual(self.settle()["item"], "restored")

    def test_restored_on_macos(self):
        self.marker(mode="swap")
        self.log("RESULT failed The new version could not be put in place (see the log).")
        self.assertEqual(self.settle()["item"], "restored")

    def test_restore_failed(self):
        for text in ('RESULT failed The new version could not be put in place and the old one could not be moved back; '
                     'it is at "C:\\x\\FORM.form-old".',
                     "RESULT failed The new version could not be put in place and the old one is at /Users/a/x."):
            with self.subTest(text=text):
                shutil.rmtree(usage_log.folder(self.data), ignore_errors=True)
                self.marker(mode="swap")
                self.log(text)
                self.assertEqual(self.settle()["item"], "restore_failed")

    def test_stale(self):
        self.marker()
        self.log("x helper started", "x waiting for Form Studio, process 1, to close")
        self.assertEqual(self.settle()["item"], "stale")

    def test_not_switched(self):
        self.marker(mode="swap")
        self.log("RESULT ok")
        self.assertEqual(self.settle()["item"], "not_switched")

    def test_replaced_by_hand(self):
        self.marker()
        self.log("RESULT failed The installer stopped with code 5 (its log: \"x\").")
        r = self.settle("7.7.7")
        self.assertEqual((r["item"], r["code"]), ("replaced", 5))

    def test_a_rollback(self):
        self.marker(action="rollback", version="1.0.1", mode="swap")
        self.log("RESULT ok")
        r = self.settle("1.0.1")
        self.assertEqual((r["item"], r["action"], r["to_v"]), ("ok", "rollback", "1.0.1"))

    def test_a_helper_still_at_work_is_not_counted(self):
        self.marker(ts=time.time() - 5, helper_pid=os.getpid())
        appupdate.reconcile(self.cfg)
        self.assertEqual(self.lines(), [])

    def test_counted_once(self):
        self.marker(mode="swap")
        self.log("RESULT ok")
        with mock.patch.object(updates, "__version__", TO):
            appupdate.reconcile(self.cfg)
            appupdate.reconcile(self.cfg)
            appupdate.announce(self.cfg)
        self.assertEqual(len(self.lines()), 1)

    def test_the_local_log_switched_off_records_nothing(self):
        self.marker(mode="swap")
        self.log("RESULT ok")
        with mock.patch.dict(os.environ, {"FORM_NO_METRICS": "1"}), mock.patch.object(updates, "__version__", TO):
            self.assertIn("ok", appupdate.reconcile(self.cfg))
        self.assertEqual(self.lines(), [])


class Funnel(Fixture):
    def test_offered_once_per_version_then_downloaded_and_started(self):
        for _ in range(3):
            usage_app.update_step("offered", TO, "installer", frm="1.1.0", data_dir=self.data)
        usage_app.update_step("downloaded", TO, "installer", frm="1.1.0", data_dir=self.data)
        usage_app.update_step("started", TO, "installer", frm="1.1.0", data_dir=self.data)
        self.assertEqual(self.updates_field()["steps"], {TO: {"offered": 1, "downloaded": 1, "started": 1}})

    def test_the_check_offers_a_packaged_update_once(self):
        nxt = "1.99.0"                                                   # newer than this copy, in the public numbering
        latest = {"version": nxt, "assets": [], "url": "https://github.com/kaizensx/form-studio/releases"}
        with mock.patch.object(updates, "install_kind", return_value="packaged"), \
                mock.patch.object(updates, "_fetch", return_value=latest), \
                mock.patch.object(updates, "in_rollout", return_value=(True, 0, 100)), \
                mock.patch.object(appupdate, "announce", return_value=None), \
                mock.patch.dict(os.environ, {"FORM_NO_UPDATE_CHECK": "", "FORM_FAKE_LATEST": ""}):
            self.cfg.setdefault("updates", {})["check"] = True
            for _ in range(2):
                out = updates.check(self.cfg, force=True)
        self.assertTrue(out.get("available"), out)
        self.assertEqual([(r["item"], r["to_v"]) for r in self.lines()], [("offered", nxt)])

    def test_steps_and_outcomes_off_the_lists_are_refused(self):
        bad = [("installed", TO, "swap", {}), ("offered", "latest", "swap", {}), ("ok", TO, "msi", {"from_v": "1.1.0"}),
               ("ok", TO, "swap", {"from_v": "C:/Users/alice"}), ("exploded", TO, "swap", {"from_v": "1.1.0"})]
        for item, to, mode, kw in bad:
            self.assertFalse(usage_app.record("update", item, mode, data_dir=self.data, to_v=to, **kw), item)
        self.assertEqual(self.lines(), [])
        usage_app.update_outcome("failed", "installer", "1.1.0", TO, code=2**40, data_dir=self.data)
        self.assertNotIn("code", self.lines()[0])                         # out of an exit code's range: left out


class OnlyReleaseBuildsSend(Fixture):
    def test_a_line_from_a_non_release_build_is_marked_and_never_summarised_by_a_release_build(self):
        usage_app.update_outcome("failed", "installer", "1.1.0", TO, code=5, data_dir=self.data)
        self.assertEqual(self.lines()[0].get("b"), "test")               # written by a test process
        rows = usage_log.read_day(self.data, usage_log.day_of(time.time()))
        with mock.patch("form.build_kind", return_value="release"):
            self.assertEqual(telemetry.summarise(rows, "D", ENV), [])
        with mock.patch("form.build_kind", return_value="dev"), \
                mock.patch.dict(os.environ, {"FORM_TESTING": "", "CI": "", "GITHUB_ACTIONS": ""}):
            self.assertEqual(telemetry.send_refusal("https://form-telemetry.example.workers.dev"), "not a release build")
        self.assertEqual(telemetry.send_refusal("https://form-telemetry.example.workers.dev"), "a test or CI run")

    def test_only_with_the_yes_to_app_use(self):
        self.assertIn("updates", telemetry.KIND_FIELDS["app_use"])
        self.assertNotIn("updates", telemetry.KIND_FIELDS["design_use"] + telemetry.KIND_FIELDS["problems"])


if __name__ == "__main__":
    unittest.main()
