"""What a setup run installs is what the person chose: no optional module, no non-commercial licence and no agent app
is taken by itself (the launcher's step 3, Settings' Set up automatically, `form setup --yes`, `form install
recommended`). Nothing here installs anything."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from form import capabilities, config, installer

OPTIONAL_MODULES = ("recon.learned", "recon.cadfit", "fea", "exemplars.cadevolve", "exemplars.library",
                    "exemplars.library.study", "game.coacd", "robot.mujoco")


def cfg_for(tmp: str) -> dict:
    c = {k: dict(v) for k, v in config.DEFAULTS.items()}
    c["data"]["dir"] = tmp
    c["_path"] = str(Path(tmp) / "studio.toml")
    return c


def row(sid, cap, level="optional", status="missing", installable=True, size="", group="engine", one_of="", nc=False):
    return {"id": sid, "capability": cap, "level": level, "status": status, "installable": installable, "size": size,
            "group": group, "one_of": one_of, "noncommercial": nc, "needs": [], "absent": False, "default": False}


ROWS = [row("kernel", "core", "required", "ok"), row("parts", "parts", "recommended"),
        row("fea", "core", size="about 190 MB"), row("exemplars.cadevolve", "core", size="about 56 MB, one file"),
        row("exemplars.library.study", "core", size="about 4 GB", nc=True),
        row("recon.learned", "mesh", size="about 4 GB", nc=True), row("recon.cadfit", "mesh", size="about 0.7 GB", nc=True),
        row("game.coacd", "render", size="about 60 MB"), row("blender", "render", size="about 400 MB", group="cad"),
        row("freecad", "exchange", size="about 900 MB", group="cad"), row("openscad", "exchange", size="about 30 MB", group="cad"),
        row("robot.mujoco", "exchange", size="about 120 MB"), row("kicad", "exchange", group="cad", size="about 1 GB"),
        row("slicer.orca", "print", group="slicer", one_of="slicer", size="about 150 MB"),
        row("slicer.bambu", "print", "recommended", group="slicer", one_of="slicer", size="about 200 MB"),
        row("manual.thing", "render", "recommended", installable=False, size="about 9 GB")]


class CapabilityPlan(unittest.TestCase):
    def caps(self, chosen):
        return {c["id"]: c for c in capabilities.plan(ROWS, chosen)["capabilities"]}

    def test_default_cards_install_nothing_optional(self):
        p = capabilities.plan(ROWS, capabilities.DEFAULTS)
        by = {c["id"]: c for c in p["capabilities"]}
        self.assertEqual(by["core"]["install"], [])
        self.assertEqual(by["mesh"]["install"], [])                    # the non-commercial mesh modules are never taken
        self.assertEqual(by["parts"]["install"], ["parts"])           # recommended for its card
        self.assertEqual(p["download_mb"], 0)                          # parts has no size here

    def test_a_card_takes_what_it_names_and_one_slicer(self):
        by = self.caps(["core", "render", "exchange", "print"])
        self.assertEqual(by["render"]["install"], ["blender"])
        self.assertEqual(by["render"]["manual"], ["manual.thing"])
        self.assertEqual(by["render"]["size_mb"], 400)                # only what is downloaded: not the 9 GB page
        self.assertEqual(sorted(by["exchange"]["install"]), ["freecad", "openscad"])
        self.assertEqual(by["print"]["install"], ["slicer.bambu"])

    def test_no_noncommercial_id_is_ever_installed(self):
        tmp = tempfile.mkdtemp(prefix="form-choice-")
        self.addCleanup(shutil.rmtree, tmp, True)
        cfg = cfg_for(tmp)
        cfg["general"]["capabilities"] = list(capabilities.IDS)
        with mock.patch("form.modules.plan.compute", return_value={"run": ["recon.learned", "fea"]}):
            ids = capabilities.install_ids(cfg, ROWS)
        self.assertNotIn("recon.learned", ids)
        self.assertNotIn("recon.cadfit", ids)
        self.assertIn("fea", ids)                                       # the needs-based plan may ask for it (a study ran)

    def test_fresh_data_folder_installs_no_optional_module(self):
        tmp = tempfile.mkdtemp(prefix="form-choice-")
        self.addCleanup(shutil.rmtree, tmp, True)
        cfg = cfg_for(tmp)
        rows = installer.survey(cfg)
        ids = capabilities.install_ids(cfg, rows)
        nc = {r["id"] for r in rows if r.get("noncommercial")}
        self.assertFalse(nc & set(ids), ids)
        self.assertFalse(set(OPTIONAL_MODULES) & set(ids), ids)
        by = {c["id"]: c for c in capabilities.describe(cfg, rows)["capabilities"]}
        self.assertEqual(by["core"]["size_mb"], 0)
        self.assertEqual(by["mesh"]["size_mb"], 0)


class AgentsAreNeverPreTicked(unittest.TestCase):
    def test_recommended_ids_have_no_agent(self):
        tmp = tempfile.mkdtemp(prefix="form-choice-")
        self.addCleanup(shutil.rmtree, tmp, True)
        rows = installer.survey(cfg_for(tmp))
        rec = installer.recommended_ids(rows)
        by = {r["id"]: r for r in rows}
        for i in rec:
            self.assertNotIn(by[i]["group"], ("ai", "agents"), i)
        for r in rows:
            if r["group"] in ("ai", "agents"):
                self.assertFalse(r["default"], r["id"])

    def test_missing_claude_code_is_not_default(self):
        tmp = tempfile.mkdtemp(prefix="form-choice-")
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.object(installer, "_pretend_missing", lambda sid: sid == "claude"):
            rows = {r["id"]: r for r in installer.survey(cfg_for(tmp), only=["claude"])}
        self.assertEqual(rows["claude"]["level"], "recommended")
        self.assertFalse(rows["claude"]["default"])


if __name__ == "__main__":
    unittest.main()
