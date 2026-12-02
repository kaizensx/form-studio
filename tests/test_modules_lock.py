"""The lock Form Studio ships (form/modules/lock.json) and the module table (form/modules/registry.py): every file is
pinned with a size and a SHA-256 on the mirror, every module's pins are in its closure, uv is the pinned one, copyleft
components have their source or block publishing, and the names a person sees are neutral. No network."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import engines, installer  # noqa: E402
from form.modules import lock, mirror, registry, status  # noqa: E402

PROJECTS = re.compile(r"CADFit|CAD-Recode|CoACD|MuJoCo|Netgen|scikit-fem|CalculiX|OrcaSlicer|PrusaSlicer|Bambu Studio|"
                      r"SuperSlicer|QIDISlicer|ElegooSlicer|Snapmaker Orca|KiCad|Freerouting|build123d|OCCT|OpenCascade|"
                      r"Open CASCADE|manifold3d|trimesh|PyTorch|SciPy|PyAMG|yourdfpy|bd_warehouse|py_gearworks|CADEvolve")


class TheShippedLock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lk = json.loads(lock.LOCK_FILE.read_text(encoding="utf-8"))

    def test_it_is_valid(self):
        self.assertEqual(lock.validate(self.lk), [])
        self.assertEqual(self.lk["schema"], lock.SCHEMA)
        self.assertEqual(set(self.lk["platforms"]), set(lock.PLATFORMS))

    def test_every_file_is_on_the_mirror_under_this_tag(self):
        base = mirror.MIRROR_BASE.format(tag=self.lk["tag"])
        for f in lock.assets(self.lk):
            self.assertEqual(f["url"], base + f["name"], f["name"])
            self.assertRegex(f["name"], r"^[A-Za-z0-9][A-Za-z0-9._-]*$")   # a name a release asset keeps as it is
            self.assertLessEqual(f["size"], lock.PART_MAX, f["name"])        # GitHub's limit for one asset
        for f in self.lk["files"]:
            if f.get("parts"):                                             # a large file is its parts on the mirror
                self.assertEqual(f["url"], "")
                self.assertEqual(sum(lock.files_by_name(self.lk)[p]["size"] for p in f["parts"]), f["size"])

    def test_uv_is_the_pinned_one_on_every_platform(self):
        by = lock.files_by_name(self.lk)
        for plat, rt in self.lk["runtime"].items():
            f = by[rt["uv"]]
            self.assertEqual(f["version"], engines.UV_VERSION)
            self.assertIn(f["sha256"], [sha for _a, sha in engines.UV_ASSETS.values()], plat)
            self.assertTrue(by[rt["python"]]["version"].startswith(engines.PYTHON + "."), plat)

    def test_every_module_carries_its_pins_in_its_closure(self):
        by = lock.files_by_name(self.lk)
        for mid, per in self.lk["modules"].items():
            pins = {p.split("==")[0].lower().replace("_", "-"): p.split("==")[1] for p in engines.SPECS[mid]["pins"]}
            for plat, names in per.items():
                have = {by[n]["package"].lower().replace("_", "-"): by[n]["version"] for n in names}
                for name, ver in pins.items():
                    self.assertEqual(str(have.get(name)).split("+")[0], ver, (mid, plat, name))   # 2.11.0+cpu is 2.11.0
                self.assertTrue(all(n.endswith(".whl") for n in names), (mid, plat))
                self.assertEqual(len(have), len(names), (mid, plat))       # one wheel per package

    def test_every_module_is_offered_on_macos_arm64_linux_and_windows(self):
        for mid in engines.SPECS:
            for plat in ("macos-arm64", "linux-x86_64", "windows-x86_64"):
                self.assertIn(plat, self.lk["modules"].get(mid, {}), (mid, plat))
        for mid, per in self.lk["missing"].items():                        # what is not offered says why
            for plat, why in per.items():
                self.assertTrue(why, (mid, plat))
                self.assertNotIn(plat, self.lk["modules"].get(mid, {}))

    def test_copyleft_components_have_their_source_or_block_publishing(self):
        sources = {(f["package"].lower(), f["version"]) for f in self.lk["files"] if f["kind"] == "source"}
        self.assertIn(("netgen-mesher", "6.2.2608"), sources)
        self.assertIn(("netgen-occt", "7.8.1"), sources)
        for f in self.lk["files"]:
            if f["kind"] == "wheel" and re.search(r"\b(A?GPL|LGPL)", str(f.get("licence"))):
                key = (f["package"].lower(), f["version"])
                self.assertTrue(key in sources or f"{f['package']}=={f['version']}" in self.lk["sources_pending"], key)
        for k in self.lk["sources_pending"]:                               # a gap is named, never hidden
            self.assertIn("==", k)

    def test_linux_pytorch_is_cpu_only_and_nothing_is_under_nvidias_licence(self):
        by = lock.files_by_name(self.lk)
        for f in self.lk["files"]:
            self.assertNotRegex(f.get("package", ""), r"^(nvidia-|cuda-|triton$)", f["name"])
        torch = [by[n] for n in self.lk["modules"]["recon.learned"]["linux-x86_64"] if by[n]["package"] == "torch"]
        self.assertEqual(len(torch), 1)
        self.assertEqual(torch[0]["version"], "2.11.0+cpu")
        self.assertIn("+cpu", torch[0]["file"])                          # saved under its own wheel name
        self.assertNotIn("+", torch[0]["name"])                          # a release asset name keeps no "+"

    def test_nothing_is_pending_or_unreviewed(self):
        self.assertEqual(self.lk["sources_pending"], {})
        self.assertEqual(self.lk["licence_review"], [])
        names = {f["name"] for f in self.lk["files"] if f["kind"] == "source"}
        for must in ("SOURCE-occt-8.0.1.tar.gz", "SOURCE-occt-8.0.1-switch-vtk-freetype-cmake-order.patch",
                     "SOURCE-ocp-build-system-8.0.1.1.0.tar.gz"):
            self.assertIn(must, names)

    def test_licence_files_travel_with_the_files(self):
        lic = {(f["package"].lower(), f["version"]) for f in self.lk["files"] if f["kind"] == "licence"}
        for f in self.lk["files"]:
            if f["kind"] == "wheel":                                     # every platform's, read from its wheel
                self.assertIn((f["package"].lower(), f["version"]), lic, f["name"])

    def test_sizes_and_digests(self):
        for mid in self.lk["modules"]:
            if "macos-arm64" in self.lk["modules"][mid]:
                self.assertGreater(lock.size(mid, "macos-arm64", self.lk), 1_000_000, mid)
                self.assertRegex(lock.digest(mid, "macos-arm64", self.lk), r"^[0-9a-f]{16}$")
        self.assertEqual(lock.digest("no.such", "macos-arm64", self.lk), "")


class TheShippedPrograms(unittest.TestCase):
    """Every program the installer offers is in the lock at its tested version (scripts/modules/tools.json), on every
    platform upstream publishes a build for; where it does not, the lock says why. Copyleft programs carry their
    source and licence; the data modules carry their licence and attribution."""

    @classmethod
    def setUpClass(cls):
        cls.lk = json.loads(lock.LOCK_FILE.read_text(encoding="utf-8"))
        cls.tools = json.loads((ROOT / "scripts" / "modules" / "tools.json").read_text(encoding="utf-8"))

    def test_the_tag_and_schema(self):
        self.assertRegex(self.lk["tag"], r"^modules-\d+\.\d+\.\d+$")          # the compatibility watch moves it
        self.assertEqual(self.lk["schema"], 2)

    def test_every_program_the_installer_offers_is_pinned(self):
        offered = {s.id for s in installer.REGISTRY if s.group in ("slicer", "cad")}
        self.assertEqual(offered - set(self.lk["apps"]), set())
        for p in self.tools["programs"]:
            self.assertEqual(self.lk["apps"][p["id"]]["version"], p["version"], p["id"])

    def test_each_platform_has_a_build_or_says_why(self):
        for aid, a in self.lk["apps"].items():
            if a.get("kind") == "helper":
                continue
            for plat in lock.PLATFORMS:
                here = plat in a["platforms"] or "all" in a["platforms"]
                why = (self.lk["missing"].get(aid) or {}).get(plat)
                self.assertTrue(here or why, (aid, plat))
                self.assertFalse(here and why, (aid, plat))

    def test_the_known_gaps_are_named(self):
        self.assertIn("linux-x86_64", self.lk["missing"]["kicad"])
        self.assertIn("linux-x86_64", self.lk["missing"]["slicer.prusa"])
        self.assertIn("macos-x86_64", self.lk["missing"]["blender"])

    def test_copyleft_programs_carry_source_and_licence(self):
        by = lock.files_by_name(self.lk)
        for aid, a in self.lk["apps"].items():
            self.assertTrue(a["licences"], aid)
            if a["copyleft"]:
                self.assertTrue(a["sources"], aid)
                for n in a["sources"]:
                    self.assertEqual(by[n]["kind"], "source")
                text = "".join(by[n]["name"] for n in a["licences"])
                self.assertIn(aid, text)

    def test_freerouting_runs_on_the_pinned_java(self):
        self.assertEqual(self.lk["apps"]["freerouting"]["needs"], ["runtime.java"])
        self.assertTrue(self.lk["apps"]["runtime.java"]["licence"].startswith("GPL-2.0"))
        self.assertIn("Classpath", self.lk["apps"]["runtime.java"]["licence"])

    def test_the_data_modules(self):
        d = self.lk["data"]
        self.assertEqual(d["exemplars.cadevolve"]["licence"], "Apache-2.0")
        self.assertIn("CC-BY-NC-4.0", d["recon.learned"]["licence"])
        self.assertTrue(d["recon.learned"]["noncommercial"])
        for mid, e in d.items():
            self.assertTrue(e["attribution"], mid)
            self.assertTrue(any(n.startswith("LICENCE-") for n in e["licences"]), mid)
            self.assertTrue(any(n.startswith("ATTRIBUTION-") for n in e["licences"]), mid)
        weights = lock.files_by_name(self.lk)["cad-recode-1e070ab-model.safetensors"]
        self.assertEqual(weights["sha256"], "1ea6708c7e270fa623d05210354056867bb0c31ed88ebb351a49b408633a594a")
        self.assertGreater(len(weights["parts"]), 1)                       # 3.09 GB: more than one asset
        from form.recon import learned
        self.assertEqual(weights["size"], learned.WEIGHTS_BYTES)


class TheModuleTable(unittest.TestCase):
    def test_every_environment_is_a_module_and_ids_are_stable(self):
        for mid in engines.SPECS:
            m = registry.get(mid)
            self.assertIsNotNone(m, mid)
            self.assertEqual(m.kind, "env")
            self.assertEqual(engines.SPECS[mid]["label"], m.label)
        for sw in installer.REGISTRY:                                      # registry ids never renamed
            if registry.get(sw.id):
                self.assertEqual(sw.label, registry.get(sw.id).label)
        self.assertIn("recon.cadfit", installer.REMOVABLE)

    def test_names_are_neutral(self):
        for m in registry.MODULES:
            for text in (m.label, m.purpose, m.about):
                self.assertIsNone(PROJECTS.search(text), (m.id, text))
        for sw in installer.REGISTRY:
            if registry.get(sw.id):
                for text in (sw.label, sw.why, sw.about, sw.gives):
                    self.assertIsNone(PROJECTS.search(text or ""), (sw.id, text))

    def test_the_slicer_choice_names_printers_not_slicers(self):
        for k, v in registry.SLICER_CHOICE.items():
            self.assertIsNone(PROJECTS.search(v), k)
        self.assertEqual(registry.SLICER_CHOICE["bambu"], "For Bambu printers")

    def test_the_modules_page_rows(self):
        from form import config
        rows = installer.survey(config.load())
        mods = [r for r in rows if r.get("module")]
        self.assertGreaterEqual(len(mods), 10)
        for r in mods:
            self.assertIn(r["module"]["state"], ("missing", "ready", "update", "unavailable", "own"))
            self.assertTrue(r["module"]["label"] and r["module"]["purpose"], r["id"])
        self.assertFalse(any(r.get("module") for r in rows if r["id"] in ("claude", "codex", "blender")))

    def test_the_licences_view_reads_the_notices(self):
        v = status.licences()
        self.assertTrue(v["notices_found"])
        titles = [s["title"] for s in v["notices"]]
        self.assertIn("The module mirror", titles)
        self.assertIn("Libraries the app is built on", titles)
        self.assertEqual(v["mirror"]["repo"], "kaizensx/form-studio-modules")
        self.assertGreater(v["mirror"]["licence_files"], 50)


if __name__ == "__main__":
    unittest.main()
