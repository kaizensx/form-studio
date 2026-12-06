"""The guidance pack as agents reach it: the index (design_guide(topic="index")), a skill by its name, the topics a
brief's words call for, every place that lists or counts the skills, and the worked examples of the references,
which are built by the kernel as they are written."""
import shutil
import atexit
import os
import re
import tempfile
import time
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="form-guidance-index-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP
os.environ.setdefault("FORM_SKIP_UI", "1")

from form import config, design_guide, guidance, staged  # noqa: E402
from form.studio import Studio  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WORDS = {20: "Twenty", 21: "Twenty-one", 22: "Twenty-two", 23: "Twenty-three", 24: "Twenty-four", 25: "Twenty-five",
         26: "Twenty-six", 27: "Twenty-seven", 28: "Twenty-eight", 29: "Twenty-nine", 30: "Thirty", 31: "Thirty-one",
         32: "Thirty-two"}
NEW = ("concept-generation", "brief-to-contract", "failure-recovery", "self-verification",
       "dimensioning-and-tolerances", "snap-fits-and-living-hinges", "grips-and-ergonomics", "sheet-metal-and-cnc")


def examples() -> list[tuple[str, str]]:
    """(where, source) for every fenced python block of a reference file that defines a design."""
    out = []
    for skill in guidance.skills(all_=True):
        for rel in guidance.files(skill):
            if not rel.startswith("references/") or (skill, rel) in guidance.EXAMPLES.values():
                continue
            for i, src in enumerate(re.findall(r"```python\n(.*?)```", guidance.read(skill, rel), re.S)):
                if "class Design(" in src:
                    out.append((f"{skill}/{rel}#{i + 1}", src))
    return out


class Index(unittest.TestCase):
    def test_every_skill_is_in_exactly_one_group(self):
        grouped = [s for _g, names in guidance.GROUPS for s in names]
        self.assertEqual(len(grouped), len(set(grouped)))
        self.assertEqual(sorted(grouped), guidance.skills(all_=True))
        rows = guidance.index()
        self.assertEqual(sorted(r["skill"] for r in rows), guidance.skills())
        self.assertNotIn("More", {r["group"] for r in rows})
        for r in rows:
            self.assertTrue(r["when"].startswith("Use when"), r["skill"])

    def test_index_topic_and_a_skill_by_name(self):
        idx = design_guide.topic("index")
        self.assertEqual(idx["topic"], "index")
        for s in guidance.skills():
            self.assertIn(f"  {s}", idx["guide"])
        self.assertIn("concept-generation [concepts]:", idx["guide"])
        self.assertLess(len(idx["guide"]), 9000)                   # read on demand, but still one screen or two
        self.assertEqual(design_guide.topic("skills")["guide"], idx["guide"])
        got = design_guide.topic("failure-recovery")
        self.assertEqual(got["guide"], guidance.body("failure-recovery"))
        self.assertTrue(got["guide"].startswith("# Failure recovery"))
        self.assertNotIn("\nname:", got["guide"][:80])
        self.assertEqual(got["references"], ["recovery"])
        self.assertEqual(design_guide.topic("failure_recovery")["topic"], "failure-recovery")
        self.assertIn("index", design_guide.topic("core")["index"])
        with self.assertRaises(KeyError):
            design_guide.topic("no-such-guide")
        self.assertIn("index", design_guide.names())

    def test_new_skills_have_a_topic_whose_text_is_their_reference(self):
        for s in NEW:
            tops = guidance.topics_of(s)
            self.assertEqual(len(tops), 1, s)
            body = guidance.body(s)
            self.assertIn(f'design_guide(topic="{tops[0]}")', body, s)
            skill, rel = guidance.TOPICS[tops[0]]
            self.assertIn(rel, body, s)
            self.assertEqual(design_guide.topic(tops[0])["guide"], guidance.read(skill, rel))
            self.assertLessEqual(len(body.splitlines()), 45, f"{s}: SKILL.md stays short; detail goes in references")

    def test_a_briefs_words_name_the_guide_to_read(self):
        cases = {"A cover that snaps onto the case with two clips": "snaps",
                 "A knurled knob for a 6 mm shaft": "grips",
                 "A comfortable handle for a drawer": "grips",
                 "A bearing seat with a press-fit for a 608": "tolerances",
                 "A bracket in 2 mm sheet metal, one bend": "processes",
                 "An aluminium block machined on a CNC mill": "processes"}
        for text, want in cases.items():
            self.assertIn(want, staged.topics_for([], text), text)
        self.assertEqual(staged.topics_for([], "A spacer, 20 mm"), ["core"])
        self.assertEqual(staged.topics_for(["mechanism"]), ["core", "mechanisms"])          # families alone, as before
        for t in guidance.TOPIC_WORDS:
            self.assertIn(t, guidance.TOPICS)

    def test_instructions_and_prompt_point_at_the_index(self):
        from form import chat, mcp_server
        self.assertIn('design_guide(topic="index")', mcp_server.INSTRUCTIONS)
        self.assertLessEqual(len(mcp_server.INSTRUCTIONS), 4096)
        sp = chat.system_prompt({}, None)
        self.assertIn('design_guide(topic="index")', sp)
        for t in ("concepts", "brief", "recovery", "verify", "tolerances", "snaps", "grips", "processes"):
            self.assertIn(f'"{t}"', sp)
        # the in-app rules: the concepts view, one design in front, the done gate, no web without web search
        for words in ("concepts view", "its alternatives", "the one in front", "verify(project)",
                      "Without web search", "relation (replaces"):
            self.assertIn(words, " ".join(sp.split()), words)

    def test_overview_workflow_names_only_tools_the_server_has(self):
        import asyncio
        from form import mcp_server
        tools = {t.name for t in asyncio.run(mcp_server.build().list_tools())}
        flow = mcp_server.OVERVIEW_WORKFLOW
        self.assertIn("guides", flow)
        named = set(re.findall(r"\b([a-z]+(?:_[a-z]+)+)\b", " ".join(flow.values()))) - {"part_of", "expect_head"}
        self.assertTrue(named)
        self.assertLessEqual(named, tools, named - tools)


class ListedEverywhere(unittest.TestCase):
    def test_plugin_readme_lists_every_skill(self):
        text = (ROOT / "plugins" / "form" / "README.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| `([a-z0-9-]+)` \|", text, re.M)
        self.assertEqual(sorted(rows), guidance.skills(all_=True))

    def test_stated_skill_counts(self):
        n = len(guidance.skills())
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"{WORDS[n]} design skills", readme)
        self.assertIn(f"{n} design skills your agent loads", readme)
        for pic in ("numbers-1-light.svg", "numbers-1-dark.svg"):
            svg = (ROOT / "docs" / "readme" / pic).read_text(encoding="utf-8")
            self.assertIn(f"{n} design skills your agent loads", svg, pic)
        community = (ROOT / "docs" / "community" / "agents-and-mcp.md").read_text(encoding="utf-8")
        self.assertIn(f"{WORDS[n]} design skills", community)
        features = (ROOT / "docs" / "FEATURES.md").read_text(encoding="utf-8")
        self.assertIn(f"{WORDS[n]} design skills", features)


class WorkedExamplesBuild(unittest.TestCase):
    """Every design in a reference's fenced python block builds as written: one valid result with the declared number
    of solids, nothing skipped, no form.craft fallback."""
    @classmethod
    def setUpClass(cls):
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_examples_exist_for_the_skills_that_promise_one(self):
        where = {w.split("/")[0] for w, _src in examples()}
        for s in ("concept-generation", "brief-to-contract", "dimensioning-and-tolerances",
                  "snap-fits-and-living-hinges", "grips-and-ergonomics", "sheet-metal-and-cnc"):
            self.assertIn(s, where)
        self.assertGreaterEqual(len(examples()), 9)

    def test_each_example_builds(self):
        for where, src in examples():
            with self.subTest(where):
                compile(src, where, "exec")
                p = self.st.create_design(where.split("#")[0].split("/")[-1] + " " + where[-1], src, partial=True)
                rev = self.st.rev(p)
                self.assertNotIn("partial", rev, where)
                log = {e["feature"]: e["status"] for e in rev.get("build_log") or []}
                self.assertNotIn("skipped", log.values(), f"{where}: {log}")
                jid = self.st.run(p["id"])                         # the pipeline writes the geometry summary
                t0 = time.time()
                while self.st.jobs[jid]["state"] == "running" and time.time() - t0 < 180:
                    time.sleep(0.2)
                p = self.st.load(p["id"])
                geo = self.st.read(p, "geometry", self.st.keys(p)["geometry"]) or {}
                self.assertTrue(geo, f"{where}: no geometry summary")
                self.assertEqual(geo.get("craft_notes") or [], [], where)
                self.assertFalse(geo.get("skipped"), where)
                self.assertGreater(geo["volume_mm3"], 0, where)
                from form import digest
                d = digest.digest(self.st, p["id"])
                self.assertEqual((d["verdict"], d["blocking"]), ("PASS", []), f"{where}: {d.get('checks')}")
                want = int((re.search(r"^\s*solids\s*=\s*(\d+)", src, re.M) or [0, 1])[1])
                solid = [c for c in d["checks"] if "valid solid" in c or "valid parts" in c]
                self.assertTrue(solid and solid[0].startswith("PASS") and f"{want} solid" in solid[0], f"{where}: {solid}")


if __name__ == "__main__":
    unittest.main()
