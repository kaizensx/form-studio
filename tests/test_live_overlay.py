"""Form Studio Live overlays (form/live/overlay.py): guidance (T1), agent text (T1, append-only), material data and
pointers (T0).

The three readers of the guidance agree with a pack in use (design_guide's text, the MCP skills' bytes and digests,
guidance.read), a file written against another build (base_sha256) is skipped, scripts/gen_skills.py and its check
read only the bundled files, the appended prompt is never passed through str.format, and a material property comes
only with its source."""
import hashlib
import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import guidance  # noqa: E402
from form.live import overlay  # noqa: E402
from tests.fixtures.live_kit import Kit  # noqa: E402

REL = "references/recovery.md"
NEW_SKILL = "---\nname: live-extra\ndescription: A skill added by Live. Use when testing.\n---\nBody of the live skill.\n"


def base(skill="failure-recovery", rel=REL):
    return hashlib.sha256(guidance.read_bytes(skill, rel, bundled=True)).hexdigest()


class Guidance(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.k = Kit(self.td.name)
        self.ctx = self.k.active()
        self.ctx.__enter__()
        self.text = "# Recovery, corrected by Live\n\nRead design_guide(topic=\"robust\").\n"
        self.k.publish(guidance={"files": {
            f"failure-recovery/{REL}": {"text": self.text, "base_sha256": base()},
            "failure-recovery/references/live-note.md": {"text": "An added reference.\n"},
            "live-extra/SKILL.md": {"text": NEW_SKILL},
            "cad-core/references/contract.md": {"text": "stale", "base_sha256": "0" * 64},   # another build's file
            "orphan-skill/references/x.md": {"text": "no SKILL.md for it"}}})

    def tearDown(self):
        self.ctx.__exit__(None, None, None)
        self.td.cleanup()

    def test_read_files_skills(self):
        self.assertEqual(guidance.read("failure-recovery", REL), self.text)
        self.assertIn("references/live-note.md", guidance.files("failure-recovery"))
        self.assertIn("live-extra", guidance.skills())
        self.assertNotIn("orphan-skill", guidance.skills())
        self.assertNotEqual(guidance.read("cad-core", "references/contract.md"), "stale")   # base_sha256 mismatch
        self.assertNotEqual(guidance.read_bytes("failure-recovery", REL, bundled=True).decode(), self.text)
        self.assertNotIn("live-extra", guidance.skills(bundled=True))

    def test_readers_agree(self):
        from form import design_guide, mcp_skills
        dg = importlib.reload(design_guide)                       # TOPICS are read at import (the next MCP start)
        try:
            self.assertEqual(dg.topic("recovery")["guide"], self.text)
            sk = mcp_skills.Skills()
            uri = mcp_skills.skill_uri("failure-recovery", REL)
            self.assertEqual(sk._files[uri][2], self.text.encode())
            entry = sk._entries[mcp_skills.skill_uri("failure-recovery")]
            dig = next(r["digest"] for r in entry["resources"] if r["uri"] == uri)
            self.assertEqual(dig, "sha256:" + hashlib.sha256(self.text.encode()).hexdigest())
            self.assertIn(mcp_skills.skill_uri("live-extra"), sk._entries)
        finally:
            with mock.patch.object(overlay, "guidance_files", return_value={}):
                importlib.reload(design_guide)

    def test_gen_skills_reads_bundled_only(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        import gen_skills
        want = gen_skills.expected()
        self.assertNotIn("live-extra/SKILL.md", want)
        self.assertNotEqual(want[f"failure-recovery/{REL}"].decode(), self.text)
        self.assertEqual(gen_skills.drift(), [])                  # the plugin copy still matches: --check unaffected

    def test_guidance_index_on_bundled_data(self):
        grouped = sorted(s for _g, names in guidance.GROUPS for s in names)
        self.assertEqual(grouped, guidance.skills(all_=True, bundled=True))


class AgentText(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.k = Kit(self.td.name)
        self.ctx = self.k.active()
        self.ctx.__enter__()

    def tearDown(self):
        self.ctx.__exit__(None, None, None)
        self.td.cleanup()

    def test_append_only_never_formatted(self):
        self.k.publish(agent_text={"instructions_append": "Live rule {not a field}.",
                                   "prompt_append": "Keep {project} and {0} as written.",
                                   "adapter_append": {"gemini": "Gemini: {x}."}})
        from form import chat, config
        from form.agents import ADAPTERS
        text = chat.system_prompt(config.DEFAULTS, "p1", ADAPTERS["gemini"])
        self.assertIn("Keep {project} and {0} as written.", text)
        self.assertIn("Gemini: {x}.", text)
        self.assertNotIn("Gemini: {x}.", chat.system_prompt(config.DEFAULTS, "p1", ADAPTERS["claude"]))
        base = chat.PROMPT.split("{")[0]
        self.assertTrue(text.startswith(base))                    # the bundled text stays first and whole
        self.assertTrue(overlay.instructions_append().endswith("Live rule {not a field}."))

    def test_caps_drop_the_section(self):
        st = self.k.publish(agent_text={"instructions_append": "x" * 1501})
        self.assertIn("agent_text", st["dropped"])
        self.assertEqual(overlay.instructions_append(), "")
        st = self.k.publish(agent_text={"prompt_append": "bell\x07"})
        self.assertEqual(overlay.prompt_append(), "")

    def test_nothing_without_a_pack(self):
        self.assertEqual((overlay.instructions_append(), overlay.prompt_append("claude")), ("", ""))
        self.assertEqual(overlay.guidance_files(), {})


class Data(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.k = Kit(self.td.name)
        self.ctx = self.k.active()
        self.ctx.__enter__()

    def tearDown(self):
        self.ctx.__exit__(None, None, None)
        self.td.cleanup()

    def test_material_patch(self):
        from form import material_library as ml
        rec = {"value": 0.36, "unit": "", "source": "Vendor TDS v2", "url": "https://example.com/tds.pdf",
               "quote": "Poisson's ratio 0.36"}
        before = ml._data()["PLA"]["properties"].get("poisson")
        self.k.publish(materials={"patch": {"PLA": {"properties": {"poisson": rec, "E_xy": dict(rec, unit="kg")}}}})
        got = ml._data()["PLA"]["properties"]
        self.assertEqual((got["poisson"]["value"], got["poisson"]["source"], got["poisson"]["live"]), (0.36, "Vendor TDS v2", 1))
        self.assertNotIn("live", got.get("E_xy") or {})            # a wrong unit: not applied
        from form.material_data import DATA
        self.assertEqual(DATA["PLA"]["properties"].get("poisson"), before)   # the bundled table is never changed

    def test_material_patch_follows_the_pack(self):
        """The merged table was cached by id() of the patch dict, which material_patch() makes anew on every call: a
        later dict at a freed address answered with the earlier pack's values. It is kept per pack now. (The reader
        here hands back one dict object, the worst case of an address reused, holding each pack's patch in turn.)"""
        from form import material_library as ml
        rec = {"value": 0.36, "unit": "", "source": "Vendor TDS v2", "url": "https://example.com/tds.pdf",
               "quote": "Poisson's ratio 0.36"}
        real, same = overlay.material_patch, {}

        def reused():
            same.clear()
            same.update(real())
            return same
        with mock.patch.object(overlay, "material_patch", reused):
            self.k.publish(materials={"patch": {"PLA": {"properties": {"poisson": rec}}}})
            self.assertEqual(ml._data()["PLA"]["properties"]["poisson"]["value"], 0.36)
            self.assertIs(ml._data(), ml._data(), "many reads, one table")
            self.k.publish(materials={"patch": {"PLA": {"properties": {
                "poisson": dict(rec, value=0.34, quote="Poisson's ratio 0.34")}}}})
            self.assertEqual(ml._data()["PLA"]["properties"]["poisson"]["value"], 0.34,
                             "the newer pack's value, not the cached one")

    def test_library_floor(self):
        from form import installer  # noqa: F401  (items is imported through the installer)
        from form.modules import items
        self.k.publish(pointers={"library_min_tag": "v9.0.0", "modules_bad_tags": ["modules-1.1.1"]})
        self.assertEqual(overlay.pointers()["modules_bad_tags"], ["modules-1.1.1"])
        from form.exemplars import library, library_pack
        with mock.patch.object(library, "installed", return_value=True), \
                mock.patch.object(library_pack, "status", return_value={"rows": 10, "ours": True, "version": "1.0.1"}), \
                mock.patch.object(library_pack, "cached_latest", return_value={"version": ""}):
            f = items._d_library({}, {})
        self.assertEqual(f.status, "warn")
        self.assertIn("9.0.0 or newer", f.detail)


if __name__ == "__main__":
    unittest.main()
