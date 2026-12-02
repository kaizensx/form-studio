"""Licences ship with what they cover: the package metadata names every licence in the wheel, each licence file it
lists exists, and the app's spec carries the same files."""
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class PackageLicences(unittest.TestCase):
    def setUp(self):
        self.project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        self.spec = (ROOT / "packaging" / "form.spec").read_text(encoding="utf-8")

    def test_expression_names_every_licence_in_the_package(self):
        parts = set(self.project["license"].split(" AND "))
        self.assertEqual(parts, {"AGPL-3.0-or-later", "CC-BY-NC-4.0", "Apache-2.0", "OFL-1.1", "ISC", "MIT"})

    def test_license_files_exist(self):
        files = self.project["license-files"]
        for must in ("LICENSE", "LICENSE-EXCEPTION.md", "form/recon/cadfit/LICENSE", "form/recon/cadfit/PERMISSION.md",
                     "form/exemplars/LICENSE-CADEvolve"):
            self.assertIn(must, files)
        for pattern in files:
            self.assertTrue(list(ROOT.glob(pattern)), pattern)

    def test_the_app_ships_the_same_licence_files(self):
        self.assertIn('("LICENSE", "PERMISSION.md")', self.spec)            # CADFit's folder, in engine_src
        self.assertIn('"LICENSE-CADEvolve"', self.spec)
        self.assertIn('("LICENSE", "LICENSE-EXCEPTION.md", "NOTICE")', self.spec)   # Form Studio's own, at the bundle root

    def test_form_studio_is_agpl_with_the_design_exception(self):
        """From 1.0.0: LICENSE is the verbatim AGPL-3.0 text and nothing else (so GitHub detects AGPL-3.0); the two
        header lines are in README and NOTICE; the design exception beside it, the CLA, and the same licence named by
        the plugin, the HTTP API and the app."""
        import hashlib
        import json
        lic = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertTrue(lic.startswith("                    GNU AFFERO GENERAL PUBLIC LICENSE\n"), "no header above it")
        # gnu.org/licenses/agpl-3.0.txt, unchanged
        self.assertEqual(hashlib.sha256(lic.encode()).hexdigest(),
                         "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0")
        notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
        readme_head = (ROOT / "README.md").read_text(encoding="utf-8")
        readme_head = readme_head[readme_head.index("## Licence"):]
        for text in (notice, readme_head):
            self.assertIn("Form Studio is licensed under AGPL-3.0-or-later with the additional permission in "
                          "LICENSE-EXCEPTION.md.", text)
            self.assertIn("Copyright (c) 2026 kaizensx.", text)
        self.assertIn("One optional component is non-commercial", readme_head)
        self.assertIn("CC-BY-NC-4.0", (ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        cla = (ROOT / "CLA.md").read_text(encoding="utf-8")
        two = cla[cla.index("## 2."):cla.index("## 3.")]
        flat = " ".join(two.split())
        self.assertIn("You keep all right, title and interest in Your Contributions.", flat)
        self.assertIn("Recipients of the software get no right to sublicense or relicense Your Contribution; those "
                      "rights are granted to the Maintainer only.", flat)
        self.assertNotIn("Maintainer's alone", flat)
        self.assertNotIn("and recipients of software\ndistributed by the Maintainer, a perpetual", two)
        self.assertIn("only the\nrights that licence gives them", two)
        exc = (ROOT / "LICENSE-EXCEPTION.md").read_text(encoding="utf-8")
        for must in ("Form Studio Design Exception", "section 7", "form.craft", "form.featureprog", "recipe API",
                     "STEP", "G-code", "MCP server", "separate work"):
            self.assertIn(must, exc)
        self.assertIn("It applies to Form Studio 1.0.0 released in December 2026 and later", exc)
        # one licence from the first release on: no page speaks of an earlier licence or of versions before 1.0.0
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for name, text in (("README.md", readme[readme.index("## Licence"):]), ("LICENSE-EXCEPTION.md", exc),
                           ("THIRD_PARTY_NOTICES.md", (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")),
                           ("AGENTS.md", (ROOT / "AGENTS.md").read_text(encoding="utf-8")),
                           ("pyproject.toml", (ROOT / "pyproject.toml").read_text(encoding="utf-8"))):
            for gone in ("were MIT", "stay MIT", "released under MIT", "1.3.0 and earlier", "1.3.1"):
                self.assertNotIn(gone, text, name)
        self.assertIn("I have read the CLA Document and I hereby sign the CLA", (ROOT / "CLA.md").read_text(encoding="utf-8"))
        plugin = json.loads((ROOT / "plugins" / "form" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin["license"], "AGPL-3.0-or-later")
        from form import http_api
        self.assertEqual(http_api.openapi({})["info"]["license"]["identifier"], "AGPL-3.0-or-later")
        qml = (ROOT / "form" / "app" / "qml" / "Form" / "LicencesView.qml").read_text(encoding="utf-8")
        self.assertIn('lic: "AGPL-3.0 (with design exception)"', qml)
        self.assertNotIn("MIT licensed", qml)

    def test_the_cla_workflow_is_pinned_and_minimal(self):
        y = (ROOT / ".github" / "workflows" / "cla.yml").read_text(encoding="utf-8")
        self.assertRegex(y, r"contributor-assistant/github-action@[0-9a-f]{40} # v")
        self.assertIn("branch: cla-signatures", y)
        self.assertIn("allowlist: kaizensx,dependabot[bot],renovate[bot],github-actions[bot]", y)
        self.assertIn("custom-pr-sign-comment: I have read the CLA Document and I hereby sign the CLA", y)
        self.assertIn("permissions: {}", y)
        self.assertNotIn("actions/checkout", y)                       # nothing from the pull request is checked out
        self.assertNotIn("PERSONAL_ACCESS_TOKEN", y)
        self.assertIn("- cla.yml", (ROOT / ".github" / "zizmor.yml").read_text(encoding="utf-8"))
        dep = (ROOT / ".github" / "workflows" / "dependency-review.yml").read_text(encoding="utf-8")
        denied = dep[dep.index("deny-licenses:"):dep.index("comment-summary-in-pr")]
        self.assertIn("GPL-2.0-only", denied)
        self.assertNotIn("AGPL", denied)                              # an AGPL app can take AGPL dependencies

    def test_threejs_materials_ships_its_licence(self):
        self.assertIn('copy_metadata("threejs_materials")', self.spec)

    def test_notices_cover_the_installable_engines(self):
        from form import engines
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("threejs-materials", notices)
        self.assertIn(f"uv** {engines.UV_VERSION}", notices)
        for eid, spec in engines.SPECS.items():
            self.assertIn(spec["project"], notices, eid)
            self.assertIn(f"the {spec['label']}", notices, eid)            # the name the app gives it
            for pin in spec["pins"]:
                name, version = pin.split("==")
                self.assertIn(version, notices, pin)

    def test_the_notices_name_the_shipped_libraries_and_the_readme_links_them(self):
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        for name in ("bd_warehouse", "bd_materials", "threejs-materials", "py_gearworks", "CC BY-NC 4.0", "build123d",
                     "Open CASCADE Technology", "PySide6", "three.js", "Geist", "Lucide", "Freerouting", "KiCad"):
            self.assertIn(name, notices)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertTrue(readme.rstrip().endswith("[Open-source licences](THIRD_PARTY_NOTICES.md)"))
        self.assertIn("form/recon/cadfit/", readme[readme.index("## Licence"):])     # the one folder outside the AGPL


if __name__ == "__main__":
    unittest.main()
