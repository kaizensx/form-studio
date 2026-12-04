"""The Settings redesign's engine side (docs/plans/2026-12-04-settings-redesign.md): one state per row of Settings ›
Modules and Agents (installer.row_state), one home per setting (config_edit tabs, older page ids as aliases, a link to
the exact row), the status strips' split of what needs attention (setup_app.attention_pages), and "Remove everything
Form Studio installed" (installer.removal_plan and its job)."""
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from form import config_edit, installer, setup_app

ROOT = Path(__file__).resolve().parents[1]


def row(**kw):
    base = {"id": "x", "status": "missing", "installable": True, "removable": False, "module": None, "program": None,
            "methods": [], "manual": "", "detail": "", "blocked_by": None}
    base.update(kw)
    return base


class RowState(unittest.TestCase):
    def test_a_module_in_the_app(self):
        s = installer.row_state(row(status="ok", module={"state": "ready", "kind": "builtin"}))
        self.assertEqual((s["state"], s["installed_by"]), ("in_app", "app"))

    def test_a_module_form_studio_downloaded(self):
        s = installer.row_state(row(status="ok", removable=True, module={"state": "ready", "kind": "env"}))
        self.assertEqual((s["state"], s["installed_by"], s["reason"]), ("installed", "form", ""))

    def test_libraries_this_installation_carries(self):
        s = installer.row_state(row(status="ok", module={"state": "ready", "kind": "env"}))
        self.assertEqual((s["state"], s["installed_by"]), ("installed", "app"))

    def test_the_persons_own_copy(self):
        s = installer.row_state(row(status="ok", program={"state": "own", "pinned": {"installed": False},
                                                          "own": {"version": "5.2", "where": "/Applications", "on": False}}))
        self.assertEqual((s["state"], s["installed_by"]), ("own", "you"))
        self.assertIn("5.2", s["reason"])
        self.assertIn("/Applications", s["reason"])

    def test_form_studios_tested_copy_of_a_program(self):
        s = installer.row_state(row(status="ok", program={"state": "ready", "pinned": {"installed": True}, "own": None}))
        self.assertEqual((s["state"], s["installed_by"]), ("installed", "form"))

    def test_an_update(self):
        s = installer.row_state(row(status="warn", module={"state": "update", "kind": "download"}))
        self.assertEqual(s["state"], "update")
        self.assertTrue(s["reason"])

    def test_an_app_that_needs_repair(self):
        s = installer.row_state(row(id="agent.cursor", status="warn", detail="Registered, but /old/FORM no longer exists"))
        self.assertEqual((s["state"], s["reason"]), ("attention", "Registered, but /old/FORM no longer exists"))

    def test_missing_and_why_it_cannot_be_installed(self):
        s = installer.row_state(row(installable=False, manual="https://example.org",
                                    methods=[{"available": False, "reason": "brew is not installed"}]))
        self.assertEqual(s["state"], "missing")
        self.assertIn("brew is not installed", s["reason"])
        blocked = installer.row_state(row(installable=False, blocked_by=["claude"]))
        self.assertIn("claude", blocked["reason"])
        plain = installer.row_state(row())
        self.assertEqual((plain["state"], plain["reason"], plain["installed_by"]), ("missing", "", ""))

    def test_not_for_this_computer(self):
        s = installer.row_state(row(module={"state": "unavailable", "kind": "env"}))
        self.assertEqual(s["state"], "unavailable")
        self.assertTrue(s["reason"])

    def test_not_needed(self):
        s = installer.row_state(row(id="cursor.signin", status="info", detail="Install Cursor CLI first."))
        self.assertEqual((s["state"], s["reason"]), ("not_needed", "Install Cursor CLI first."))

    def test_every_state_is_named(self):
        for r in (row(), row(status="ok"), row(status="warn"), row(status="info"),
                  row(module={"state": "own"}), row(module={"state": "unavailable"})):
            self.assertIn(installer.row_state(r)["state"], installer.ROW_STATES)


class OneHomePerSetting(unittest.TestCase):
    def test_no_page_is_called_advanced_or_other_apps(self):
        self.assertNotIn("advanced", config_edit.TAB_NAMES)
        self.assertNotIn("apps", config_edit.TAB_NAMES)
        self.assertEqual(config_edit.TAB_NAMES["chat"], "Agents")
        self.assertEqual(config_edit.TAB_NAMES["updates"], "Updates & network")

    def test_each_row_is_where_the_plan_puts_it(self):
        tab = {k: v["tab"] for k, v in config_edit.SCHEMA.items()}
        self.assertEqual(tab["stats.endpoint"], "privacy")
        for k in ("slicer.timeout_s", "printer.name", "printer.envelope_mm"):
            self.assertEqual(tab[k], "printer", k)
        for k in ("chat.cli", "chat.ask_timeout_s"):
            self.assertEqual(tab[k], "chat", k)
        for k in ("blender.app", "cad.openscad", "cad.freecad", "cad.kicad_cli"):
            self.assertEqual(tab[k], "software", k)
        for k in ("apps.cad", "apps.viewer"):
            self.assertEqual(tab[k], "general", k)

    def test_older_page_ids_open_the_page_that_holds_what_they_meant(self):
        for old, now in (("apps", "software"), ("engines", "software"), ("advanced", "about"), ("agents", "chat"),
                         ("network", "updates"), ("nonsense", "general"), ("privacy", "privacy")):
            self.assertEqual(config_edit.page(old), now, old)

    def test_the_window_reads_the_same_aliases(self):
        js = (ROOT / "form" / "app" / "qml" / "Form" / "SettingsPages.js").read_text(encoding="utf-8")
        table = dict(re.findall(r'(\w+): "(\w+)"', js[js.index("var aliases"):js.index("var oldNames")]))
        self.assertEqual(table, config_edit.TAB_ALIASES)

    def test_a_link_names_the_page_and_the_row(self):
        link = config_edit.link("chat.budget_usd_per_message")
        self.assertEqual(link, {"page": "chat", "anchor": "chat.budget_usd_per_message",
                                "text": "Settings › Agents › Spending cap per message"})


class Attention(unittest.TestCase):
    def test_agents_and_their_apps_on_agents_the_rest_on_modules(self):
        its = [{"id": "agent.claude", "group": "chat"}, {"id": "agent.cursor", "group": "agents"},
               {"id": "slicer", "group": "slicer"}, {"id": "kernel", "group": "engine"}]
        pages = setup_app.attention_pages(its, ["agent.claude", "agent.cursor", "slicer", "kernel"])
        self.assertEqual(pages, {"agent.claude": "chat", "agent.cursor": "chat", "slicer": "software", "kernel": "software"})


class RemoveEverything(unittest.TestCase):
    def test_the_plan_names_each_item_with_its_size_and_what_stays(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "lib"
            d.mkdir()
            (d / "a.bin").write_bytes(b"x" * 1500)
            with mock.patch.object(installer, "removable_paths", lambda sid, cfg: [d] if sid == "exemplars.cadevolve" else []), \
                    mock.patch("form.setup.registered_here", return_value=["Cursor"]):
                plan = installer.removal_plan({})
        self.assertEqual([i["id"] for i in plan["items"]], ["exemplars.cadevolve"])
        self.assertEqual(plan["bytes"], 1500)
        self.assertEqual(plan["apps"], ["Cursor"])
        self.assertIn("designs", plan["kept"])

    def test_nothing_to_remove_is_said_not_started(self):
        with mock.patch.object(installer, "removable_paths", lambda sid, cfg: []), \
                mock.patch("form.setup.registered_here", return_value=[]):
            with self.assertRaises(installer.InstallError):
                installer.Installer({}).remove_all(start=False)

    def test_the_job_removes_each_item_then_the_apps(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "lib"
            d.mkdir()
            with mock.patch.object(installer, "removable_paths", lambda sid, cfg: [d] if sid == "fea" and d.exists() else []), \
                    mock.patch("form.setup.registered_here", return_value=["Cursor"]), \
                    mock.patch("form.setup.remove_all", return_value=["Cursor: removed “form”"]), \
                    mock.patch("form.modules.items.remove", side_effect=lambda sid, cfg: (d.rmdir(), {"message": "Removed " + sid})[1]), \
                    mock.patch.dict(os.environ, {"FORM_INSTALL_FAKE": ""}):
                job = installer.Installer({}).remove_all(start=False)
                self.assertEqual(job.kind, "remove")
                self.assertEqual([s["id"] for s in job.steps], ["fea", "form.apps"])
                job.run()
            self.assertFalse(d.exists())
        self.assertEqual(job.state, "done", json.dumps(job.public()["log"])[:400])
        self.assertTrue(any("Cursor" in line["text"] for line in job.public()["log"]))

    def test_registered_here_reads_only_the_apps_home(self):
        from form import setup
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(setup, "HOME", Path(td)):
                self.assertEqual(setup.registered_here("/nowhere/form-mcp"), [])


class LiveRemedyRow(unittest.TestCase):
    def test_a_remedy_may_name_a_row(self):
        from form.live import actions
        ok = actions.validate({"type": "settings", "label": "Open", "page": "apps", "anchor": "sw:openscad"})
        self.assertEqual((ok["page"], ok["anchor"]), ("apps", "sw:openscad"))
        bad = actions.validate({"type": "settings", "label": "Open", "page": "general", "anchor": "javascript:alert(1)"})
        self.assertNotIn("anchor", bad)


if __name__ == "__main__":
    unittest.main()
