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
        for f in self.lk["files"]:
            self.assertEqual(f["url"], base + f["name"], f["name"])
            self.assertRegex(f["name"], r"^[A-Za-z0-9][A-Za-z0-9._-]*$")   # a name a release asset keeps as it is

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
            self.assertIn(r["module"]["state"], ("missing", "ready", "update", "unavailable"))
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
