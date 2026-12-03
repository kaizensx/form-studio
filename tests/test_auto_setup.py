"""Hands-free setup (form/installer.py AutoJob): installs what is needed without questions, pauses only where the
person must act, notices when that is done and continues; Skip and Cancel. Nothing is installed: the commands are
Python one-liners and "detection" is a marker file."""
import shutil
import sys
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from form import installer, setup_app
from form.installer import Found, Method
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_installer import PY, cfg_for, fake  # noqa: E402


def wait(pred, secs=10):
    t0 = time.time()
    while time.time() - t0 < secs:
        if pred():
            return True
        time.sleep(0.05)
    return False


class Auto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="form-auto-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = cfg_for(self.tmp)
        for k in ("FORM_INSTALL_FAKE", "FORM_SETUP_PRETEND_MISSING"):
            p = mock.patch.dict(os.environ, {}, clear=False)
            p.start()
            self.addCleanup(p.stop)
            os.environ.pop(k, None)

    def registry(self, *entries):
        p = mock.patch.object(installer, "REGISTRY", list(entries))
        p.start()
        self.addCleanup(p.stop)
        return installer.Installer(self.cfg)

    def test_auto_ids_takes_what_form_needs_and_never_other_agents(self):
        rows = [{"id": "kernel", "level": "required", "status": "missing", "group": "engine", "one_of": ""},
                {"id": "parts", "level": "recommended", "status": "ok", "group": "engine", "one_of": ""},
                {"id": "slicer.bambu", "level": "recommended", "status": "missing", "group": "slicer", "one_of": "slicer"},
                {"id": "claude", "level": "recommended", "status": "missing", "group": "ai", "one_of": ""},
                {"id": "agent.codex", "level": "recommended", "status": "missing", "group": "agents", "one_of": ""},
                {"id": "openscad", "level": "optional", "status": "missing", "group": "cad", "one_of": ""}]
        self.assertEqual(installer.auto_ids(rows), ["kernel", "slicer.bambu"], "which agent to install is the person's choice")
        rows.append({"id": "slicer.orca", "level": "optional", "status": "ok", "group": "slicer", "one_of": "slicer"})
        self.assertEqual(installer.auto_ids(rows), ["kernel"])                       # one slicer is enough
        rows.append({"id": "claude.signin", "level": "recommended", "status": "missing", "group": "ai", "one_of": "", "needs": ["claude"]})
        self.assertEqual(installer.auto_ids(rows), ["kernel"], "no sign-in for an agent that is not installed")
        rows[3]["status"] = "ok"
        self.assertEqual(installer.auto_ids(rows), ["kernel", "claude.signin"], "an installed agent's sign-in is finished")

    def test_installs_without_asking_and_skips_what_is_there(self):
        marker = Path(self.tmp) / "a.txt"
        inst = self.registry(fake("a", [f"{PY} -c \"open(r'{marker}', 'w').close()\""], marker=marker, level="recommended", group="engine"),
                             fake("b", found=[Found("ok", "here")], level="recommended", group="engine"))
        job = inst.auto(["a", "b"], start=False)
        job.run()
        p = job.public()
        self.assertEqual(p["state"], "done")
        self.assertEqual([(s["id"], s["state"]) for s in p["steps"]], [("a", "done"), ("b", "done")])
        self.assertEqual(p["steps"][1]["message"], "already there")
        self.assertEqual(p["steps"][0]["commands"][0][:len(PY)], PY)                # the command is shown with the step
        self.assertEqual(p["log"][0]["kind"], "cmd")
        self.assertTrue(marker.exists())

    def test_pauses_for_a_download_then_continues_when_it_appears(self):
        marker = Path(self.tmp) / "app-installed"
        page = [Method("download", "Open the official download page", kind="open", url="https://example.invalid/get")]
        inst = self.registry(fake("app", methods=page, marker=marker, label="Some App", group="slicer"))
        job = inst.auto(["app"], start=False, poll_s=0.05)
        threading.Thread(target=job.run, daemon=True).start()
        self.assertTrue(wait(lambda: job.public()["waiting_for_you"] is not None), "it waits for the person")
        w = job.public()["waiting_for_you"]
        self.assertEqual((w["id"], w["action"]["kind"], w["action"]["url"]), ("app", "download", "https://example.invalid/get"))
        self.assertEqual(job.state, "running")
        marker.write_text("x", encoding="utf-8")                                                       # the person installed it
        self.assertTrue(wait(lambda: job.state != "running"))
        self.assertEqual((job.state, job.steps[0]["state"]), ("done", "done"))
        self.assertIsNone(job.public()["waiting_for_you"])

    def test_a_failed_command_never_pauses_setup(self):
        """A failure ends its step with the reason, Retry and the download page; setup never waits on it (a user's
        setup sat on "Waiting for you: install …, or Skip" after one download failed)."""
        marker, other = Path(self.tmp) / "x", Path(self.tmp) / "y"
        ms = [Method("cmd", "Test", commands=[f"{PY} -c \"import sys; sys.exit(3)\""]),
              Method("download", "Page", kind="open", url="https://example.invalid/x")]
        ok = [Method("cmd", "Ok", commands=[f"{PY} -c \"open(r'{other}', 'w').write('x')\""])]
        inst = self.registry(fake("x", methods=ms, marker=marker, group="slicer"), fake("y", methods=ok, marker=other))
        job = inst.auto(["x", "y"], start=False, poll_s=0.05)
        job.run()
        self.assertEqual([s["state"] for s in job.steps], ["failed", "done"])          # the other one still installs
        self.assertIsNone(job.public()["waiting_for_you"])
        self.assertEqual(job.steps[0]["help"], {"url": "https://example.invalid/x", "commands": []})
        self.assertEqual(job.steps[0]["message"], "exited with 3")                      # the reason; Retry is the card's
        self.assertEqual(job.state, "failed")                                         # said, never waited on

    def test_data_only_form_studio_installs_never_sends_you_to_a_page(self):
        """The study library and its study sets are downloaded and checked by Form Studio itself: there is nothing to
        get by hand. A user on Windows was sent to the form-library README when one study source was gone, extracted
        the archives and did not know what to do next. A failure now ends with its reason and Retry."""
        marker = Path(self.tmp) / "lib"
        ms = [Method("cmd", "Test", commands=[f"{PY} -c \"import sys; sys.exit(3)\""])]
        sw = fake("lib", methods=ms, marker=marker, group="engine")
        sw.homepage, sw.by_hand_ok, sw.level = "https://example.invalid/readme", False, "optional"
        inst = self.registry(sw)
        job = inst.auto(["lib"], start=False, poll_s=0.05)
        threading.Thread(target=job.run, daemon=True).start()
        self.assertTrue(wait(lambda: job.state != "running"))
        self.assertIsNone(job.public()["waiting_for_you"])
        st = job.steps[0]
        self.assertEqual(st["state"], "failed")
        self.assertIn("Nothing to download by hand", st["message"])
        pub = job.public()
        self.assertNotIn("example.invalid", str(pub["steps"]) + str(pub["log"]))
        self.assertEqual(pub["after"]["lib"]["manual"], "")                        # no "Get it" / "Download page"

    def test_the_library_rows_are_installed_by_form_studio_only(self):
        for i in ("exemplars.library", "exemplars.library.study"):
            self.assertFalse(installer.get(i).by_hand_ok, i)

    def test_cancel_while_waiting(self):
        page = [Method("download", "Page", kind="open", url="https://example.invalid/y")]
        inst = self.registry(fake("y", methods=page, group="slicer"), fake("z", found=[Found("ok", "here")], group="slicer"))
        job = inst.auto(["y", "z"], start=False, poll_s=0.05)
        threading.Thread(target=job.run, daemon=True).start()
        self.assertTrue(wait(lambda: job.public()["only_waiting"]))
        job.cancel()
        self.assertTrue(wait(lambda: job.state != "running"))
        self.assertEqual(job.state, "cancelled")
        self.assertEqual([s["state"] for s in job.steps], ["cancelled", "done"], "z did not wait behind y")

    def test_a_waiting_row_does_not_hold_up_the_others_and_the_clock_stops(self):
        """The owner saw 3200 s on a setup that only waited for him. A row that falls back to the person waits while
        every other row runs; a row that needs it waits behind it; then the clock stops until the person acts."""
        page = [Method("download", "Page", kind="open", url="https://example.invalid/p")]
        app_marker, dep_marker = Path(self.tmp) / "app", Path(self.tmp) / "dep"
        inst = self.registry(
            fake("app", methods=page, marker=app_marker, label="Some App", group="slicer"),
            fake("dep", [f"{PY} -c \"open(r'{dep_marker}', 'w').close()\""], marker=dep_marker, group="slicer", needs=("app",)),
            fake("other", found=[Found("ok", "here")], group="slicer"))
        job = inst.auto(["app", "dep", "other"], start=False, poll_s=0.05)
        threading.Thread(target=job.run, daemon=True).start()
        self.assertTrue(wait(lambda: job.public()["only_waiting"]))
        p = job.public()
        self.assertEqual([s["state"] for s in p["steps"]], ["needs_user", "waiting", "done"])
        self.assertEqual(p["steps"][0]["message"], "Waiting for you: install Some App from its download page, or Skip")
        self.assertEqual(p["steps"][1]["message"], "after Some App")
        t = p["seconds"]
        time.sleep(0.6)
        self.assertLess(job.public()["seconds"] - t, 0.2, "the clock does not count while only the person can act")
        app_marker.write_text("x", encoding="utf-8")
        self.assertTrue(wait(lambda: job.state != "running"))
        self.assertEqual([s["state"] for s in job.steps], ["done", "done", "done"], "dep ran once app was there")
        self.assertTrue(dep_marker.exists())
        self.assertLess(job.public()["seconds"], 5)

    def test_an_agent_registration_that_fails_gives_the_command_and_the_page(self):
        """agent.* had no page: the row said "could not be installed here". Now: docs/MCP.md and the exact command."""
        from form import setup as setup_mod
        cmd = f"{PY} -c \"import sys; sys.exit(2)\""
        item = setup_mod.Item("agent.claude", "Claude Code", "missing", "not registered",
                              setup_mod.Fix("Register Form Studio with Claude Code (user scope)", [cmd]))
        sw = installer.Software("agent.claude", "Form Studio tools in Claude Code", "x", "recommended", "ai",
                                lambda cfg, ctx: Found("missing", "no"), installer._m_agent("agent.claude"))
        inst = self.registry(sw)
        with mock.patch.object(setup_mod, "agent_items", return_value=[item]):
            self.assertEqual(installer.manual(sw), installer.MCP_DOCS)
            self.assertEqual(installer.by_hand(sw), [cmd])
            job = inst.auto(["agent.claude"], start=False, poll_s=0.05)
            threading.Thread(target=job.run, daemon=True).start()
            self.assertTrue(wait(lambda: job.state != "running"))
            self.assertIsNone(job.public()["waiting_for_you"])                         # a failure never waits
            st = job.steps[0]
            self.assertEqual(st["state"], "failed")
            self.assertEqual(st["help"], {"url": installer.MCP_DOCS, "commands": [cmd]})
            self.assertIn(cmd, st["message"])
            # an Install press (a plain job) that fails says the same instead of a dead end
            j = inst.install(["agent.claude"], start=False)
            j.run()
        self.assertEqual(j.steps[0]["state"], "failed")
        self.assertIn(cmd, j.steps[0]["message"])
        self.assertIn(installer.MCP_DOCS, j.steps[0]["message"])

    def test_signin_waits_for_the_login_job(self):
        sw = installer.Software("claude.signin", "Claude sign-in", "x", "recommended", "ai",
                                lambda cfg, ctx: Found("missing", "no"), lambda platform, ctx: [Method("login", "Sign in", kind="login")])
        inst = self.registry(sw)

        class FakeLogin:
            id, url, state, message = "abcdef0123", "https://claude.ai/oauth?x", "running", ""
            def cancel(self):
                self.state = "cancelled"
        lj = FakeLogin()
        inst.login = lambda start=True: lj
        job = inst.auto(["claude.signin"], start=False, poll_s=0.05)
        threading.Thread(target=job.run, daemon=True).start()
        self.assertTrue(wait(lambda: job.public()["waiting_for_you"] is not None))
        a = job.public()["waiting_for_you"]["action"]
        self.assertEqual((a["kind"], a["url"], a["login"]), ("signin", "https://claude.ai/oauth?x", "abcdef0123"))
        lj.state, lj.message = "failed", "Sign-in was not finished in time."
        self.assertTrue(wait(lambda: job.state != "running"))
        self.assertEqual((job.state, job.steps[0]["message"]), ("failed", "Sign-in was not finished in time."))

    def test_routes(self):
        inst = self.registry(fake("q", found=[Found("ok", "here")], level="required", group="engine"))

        class St:
            cfg = self.cfg
            def activity(self, *a, **k):
                pass
        st = St()
        st.setup_app = mock.Mock(installer=inst)
        with mock.patch.dict(os.environ, {"FORM_NO_AUTO_SETUP": "1"}):
            self.assertFalse(setup_app.route_get(st, "/api/install/auto", {})["enabled"])
        j = setup_app.route_post(st, "/api/install/auto", {"ids": ["q"]})
        self.assertEqual(j["kind"], "auto")
        self.assertTrue(wait(lambda: inst.job(j["id"]).state != "running"))
        self.assertEqual(setup_app.route_post(st, f"/api/install/job/{j['id']}/skip", {"id": "q"})["state"], "done")

    def test_headless_run_auto_skips_what_needs_the_person(self):
        page = [Method("download", "Page", kind="open", url="https://example.invalid/w")]
        self.registry(fake("w", methods=page, group="engine", level="recommended"))
        lines = []
        job = installer.run_auto(self.cfg, echo=lines.append, wait=False, poll_s=0.05)
        self.assertEqual((job.state, job.steps[0]["state"]), ("done", "skipped"))
        self.assertTrue(any("Waiting for you" in l for l in lines))


if __name__ == "__main__":
    unittest.main()
