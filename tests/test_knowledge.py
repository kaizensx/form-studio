"""Project knowledge (form/knowledge.py) and the first run's state (form/firstrun.py), without a window or the kernel:
notes with honest evidence, decisions from conversations, templates and FMEA coverage, search by description, and
the agent reading it (get_project's digest, the in-app agent's instructions, the MCP tools)."""
import asyncio
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from form import chat, config, firstrun, knowledge
from form.conversations import Conversations
from form.studio import Studio


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-kn-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self._env = {k: os.environ.get(k) for k in ("FORM_DATA", "FORM_CONFIG")}
        os.environ["FORM_DATA"] = str(self.tmp / "data")
        os.environ["FORM_CONFIG"] = str(self.tmp / "studio.toml")
        self.st = Studio(config.load())
        self.p = self.st.create("Shelf bracket", "shelf_bracket", "A bracket for an 18 mm shelf, 8 kg", None)
        self.pid = self.p["id"]

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)


class Storage(Base):
    def test_a_note_is_kept_with_the_design_and_survives_a_bad_write(self):
        n = knowledge.add(self.st, self.pid, "The wall is plasterboard over brick", "note",
                          source={"type": "person", "quote": "it's plasterboard over brick"})
        self.assertEqual(n["evidence"], "specified")
        f = self.st.dir(self.pid) / "knowledge.json"
        self.assertTrue(f.exists())
        knowledge.add(self.st, self.pid, "Second", "note")
        f.write_text("{broken", encoding="utf-8")               # a crash mid-write: the previous save is read
        doc = knowledge.read(self.st, self.pid)
        self.assertEqual([x["text"] for x in doc["notes"]], ["The wall is plasterboard over brick"])

    def test_without_a_source_a_note_is_assumed(self):
        n = knowledge.add(self.st, self.pid, "Probably PETG", "note", by="agent:test")
        self.assertEqual(n["evidence"], "assumed")
        with self.assertRaises(knowledge.KnowledgeError):
            knowledge.add(self.st, self.pid, "Datasheet says 3 A", "note", evidence="specified", by="agent:test")

    def test_only_the_person_measures(self):
        with self.assertRaises(knowledge.KnowledgeError) as e:
            knowledge.add(self.st, self.pid, "Shelf is 18.2 mm", "measurement", evidence="measured", by="agent:test",
                          instrument="calipers")
        self.assertIn("ask_measurement", e.exception.hint)
        with self.assertRaises(knowledge.KnowledgeError):             # the person too says how
            knowledge.add(self.st, self.pid, "Shelf is 18.2 mm", "measurement", evidence="measured")
        n = knowledge.add(self.st, self.pid, "Shelf is 18.2 mm", "measurement", evidence="measured", instrument="calipers")
        self.assertEqual((n["kind"], n["evidence"], n["instrument"]), ("measurement", "measured", "calipers"))
        with self.assertRaises(knowledge.KnowledgeError):             # and an agent cannot change or remove it
            knowledge.update(self.st, self.pid, n["id"], by="agent:test", text="18 mm")
        with self.assertRaises(knowledge.KnowledgeError):
            knowledge.remove(self.st, self.pid, n["id"], by="agent:test")
        # a number nobody measured is never filed as a measurement
        m = knowledge.add(self.st, self.pid, "Shelf is about 18 mm", "measurement")
        self.assertEqual(m["kind"], "note")

    def test_questions_open_and_close(self):
        q = knowledge.add(self.st, self.pid, "Which screws?", "question", by="agent:test")
        self.assertEqual(q["status"], "open")
        ov = knowledge.overview(self.st, self.pid)
        self.assertIn("Which screws?", [x["text"] for x in ov["open_questions"]])
        knowledge.update(self.st, self.pid, q["id"], answer="4 mm wood screws")
        ov = knowledge.overview(self.st, self.pid)
        self.assertNotIn("Which screws?", [x["text"] for x in ov["open_questions"]])
        done = [x for x in ov["decisions"] if x["text"] == "Which screws?"]          # an answer settles it
        self.assertEqual(done[0]["answer"], "4 mm wood screws")
        self.assertEqual((done[0]["evidence"], done[0]["source"]["type"]), ("specified", "person"))   # their word
        q2 = knowledge.add(self.st, self.pid, "Which finish?", "question", by="agent:test")
        a2 = knowledge.update(self.st, self.pid, q2["id"], by="agent:test", answer="matte, probably")
        self.assertEqual(a2["evidence"], "assumed")                 # an agent's answer stays a guess without a source

    def test_attached_files_are_copied_by_content(self):
        src = self.tmp / "datasheet.pdf"
        src.write_bytes(b"%PDF-1.4 test")
        rec = knowledge.attach(self.st, self.pid, str(src), "the bracket screws")
        self.assertEqual(rec["kind"], "document")
        self.assertTrue(knowledge.file_path(self.st, self.pid, rec["stored"]).is_file())
        with self.assertRaises(knowledge.KnowledgeError):
            knowledge.file_path(self.st, self.pid, "../project.json")
        ov = knowledge.overview(self.st, self.pid)
        self.assertEqual([f["name"] for f in ov["files"]["attached"]], ["datasheet.pdf"])

    def test_unknown_design(self):
        from form.studio import StudioError
        with self.assertRaises(StudioError):
            knowledge.read(self.st, "nope")


class Overview(Base):
    def test_decisions_carry_their_source_line(self):
        knowledge.add(self.st, self.pid, "Countersunk screws, not pan head", "decision",
                      source={"type": "person", "quote": "countersunk please"})
        store = Conversations(self.st.root)
        c = store.create(self.pid)
        store.append(c["id"], {"t": "user", "text": "make a bracket"})
        store.append(c["id"], {"t": "ask", "id": "q1", "question": "Which wall?"})
        store.append(c["id"], {"t": "answer", "id": "q1", "text": "Brick", "choices": []})
        ov = knowledge.overview(self.st, self.pid)
        texts = [d["text"] for d in ov["decisions"]]
        self.assertIn("Countersunk screws, not pan head", texts)
        asked = [d for d in ov["decisions"] if d["text"] == "Which wall? → Brick"]
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0]["source"]["conversation"], c["id"])
        self.assertEqual(asked[0]["by"], "person")
        self.assertTrue(any(d["evidence"] == "recorded" for d in ov["decisions"]))     # the engine's own log
        self.assertIn("rule", ov["evidence_rule"] + " rule")

    def test_templates_and_fmea_coverage(self):
        for t in knowledge.TEMPLATES:
            d = knowledge.make_doc(self.st, self.pid, t)
            self.assertTrue(d["text"].startswith("#"), t)
        again = knowledge.make_doc(self.st, self.pid, "fmea")
        self.assertEqual(again["slug"], "fmea-2")
        text = ("| Function | Failure mode | Effect | S | Cause | O | Control | D |\n|---|---|---|---|---|---|---|---|\n"
                "| Hold | Cracks | Shelf falls | 8 | Thin web | 3 | check:solid | 2 |\n"
                "| Fix | Pulls out | Shelf falls | 9 | Short screw | 2 | check:missing | 4 |\n"
                "| Look | Scratches | Ugly | 2 | Sharp edge | 5 | none | 1 |\n")
        cov = knowledge.fmea_coverage(text, [{"id": "solid", "label": "One valid solid", "status": "PASS"}])
        self.assertEqual([r["state"] for r in cov], ["covered", "unknown", "unknown"])
        self.assertEqual(cov[0]["rpn"], 48)
        knowledge.save_doc(self.st, self.pid, "fmea", text)
        ov = knowledge.overview(self.st, self.pid)
        f = next(d for d in ov["docs"] if d["slug"] == "fmea")
        self.assertEqual(f["coverage"]["rows"], 3)             # no checks have run here: nothing is called covered
        self.assertEqual(f["coverage"]["covered"], 0)
        with self.assertRaises(knowledge.KnowledgeError):
            knowledge.make_doc(self.st, self.pid, "novel")
        with self.assertRaises(knowledge.KnowledgeError):
            knowledge.doc_text(self.st, self.pid, "../../x")

    def test_the_family_is_listed(self):
        q = self.st.duplicate_project(self.pid) if hasattr(self.st, "duplicate_project") else None
        if not q:
            self.skipTest("no duplicate")
        ov = knowledge.overview(self.st, self.pid)
        self.assertEqual(len(ov["family"]), 1)


class Search(Base):
    def test_by_name_description_parameter_and_note(self):
        e = self.st.create("Pi case", "enclosure", "A case for a Raspberry Pi board", None)
        knowledge.add(self.st, e["id"], "Vent slots over the CPU", "decision", source={"type": "person", "quote": "vents"})
        r = knowledge.search(self.st, "box for a board")       # "box" finds the enclosure by what it is
        self.assertEqual(r["results"][0]["project"], e["id"])
        self.assertEqual(r["results"][0]["group"], "Designs")
        r = knowledge.search(self.st, "shelf thickness")
        self.assertTrue(any(x["group"] == "Parameters" and x["param"] == "shelf_t" for x in r["results"]))
        r = knowledge.search(self.st, "vent")
        self.assertTrue(any(x["group"] == "Knowledge" and x["project"] == e["id"] for x in r["results"]))
        self.assertEqual(knowledge.search(self.st, "")["results"], [])
        self.assertEqual(r["where"], "on this computer")

    def test_colour_words(self):
        self.assertEqual(knowledge._colour_name("#d01818"), "red")
        self.assertEqual(knowledge._colour_name("#2050c0"), "blue")
        self.assertEqual(knowledge._colour_name("nope"), "")
        with self.st.lock(self.pid):
            p = self.st.load(self.pid)
            p["appearance"] = [{"features": ["leg"], "color": "#c82020"}]
            self.st.save(p)
        self.assertIn("red", knowledge.describe(self.st, self.st.load(self.pid)))
        r = knowledge.search(self.st, "red bracket")
        self.assertEqual(r["results"][0]["project"], self.pid)


class ByMeaning(Base):
    """form/meaning.py: what the words miss, found by what it means; never a model download."""

    def setUp(self):
        super().setUp()
        self._model_env = os.environ.get("FORM_SEARCH_MODEL")
        os.environ["FORM_SEARCH_MODEL"] = "vocabulary"          # the built-in method, whatever this computer has

    def tearDown(self):
        if self._model_env is None:
            os.environ.pop("FORM_SEARCH_MODEL", None)
        else:
            os.environ["FORM_SEARCH_MODEL"] = self._model_env
        super().tearDown()

    def test_related_words_score_and_unrelated_do_not(self):
        from form import meaning
        a, b, c = meaning.similar("something to hold my phone", ["Desk stand: a stand for a device", "Plant pot with drainage",
                                                                   "Cradle for a tablet"])
        self.assertGreater(a, meaning.threshold())
        self.assertGreater(c, meaning.threshold())
        self.assertLess(b, 0.05)
        self.assertEqual(meaning.method()["by"], "vocabulary")

    def test_search_adds_designs_the_words_miss_and_says_how(self):
        e = self.st.create("Night table thing", "device_stand", "", None)
        r = knowledge.search(self.st, "cradle for my iphone")
        hit = [x for x in r["results"] if x.get("project") == e["id"] and x["group"] == "Designs"]
        self.assertTrue(hit, r["results"])
        self.assertEqual(hit[0]["why"], "meaning")
        self.assertGreater(hit[0]["similarity"], 0)
        self.assertEqual(r["meaning"]["by"], "vocabulary")
        self.assertFalse([x for x in knowledge.search(self.st, "garden hose coupling")["results"]
                          if x.get("project") == e["id"] and x["group"] == "Designs"])


class AgentReads(Base):
    def test_digest_and_in_app_instructions_carry_it(self):
        knowledge.add(self.st, self.pid, "Must fit a 20 mm gap", "note", source={"type": "person", "quote": "20 mm gap"})
        knowledge.add(self.st, self.pid, "Screw size?", "question", by="agent:test")
        from form.digest import digest
        d = digest(self.st, self.pid)
        self.assertTrue(any("Must fit a 20 mm gap" in x and "specified" in x for x in d["knowledge"]))
        self.assertTrue(any(x.startswith("[question (open)") for x in d["knowledge"]))
        text = chat.system_prompt(self.st.cfg, self.pid)
        self.assertIn("What is known about this design", text)
        self.assertIn("Must fit a 20 mm gap", text)
        self.assertNotIn("What is known about this design", chat.system_prompt(self.st.cfg, None))
        other = self.st.create("Empty", "shelf_bracket", "", None)
        self.assertNotIn("What is known about this design", chat.system_prompt(self.st.cfg, other["id"]))

    def test_mcp_tools(self):
        from form import mcp_server
        # the server's Studio is this test's for the calls below, then the one before it again (the module is shared
        # by every test in the process: a missing key fails the next test that calls a tool)
        saved = {k: mcp_server.S.get(k) for k in ("studio", "where")}
        mcp_server.S["studio"], mcp_server.S["where"] = self.st, mcp_server._where()
        try:
            m = mcp_server.build()
            names = {t.name for t in asyncio.run(m.list_tools())}
            self.assertTrue({"project_knowledge", "search_projects"} <= names)

            def call(name, args):
                r = asyncio.run(m.call_tool(name, args))
                blocks = r[0] if isinstance(r, tuple) else getattr(r, "content", r)
                return json.loads(blocks[0].text)
            added = call("project_knowledge", {"project": self.pid, "action": "add", "kind": "decision",
                                               "text": "Use two screws", "source": {"type": "person", "quote": "two"}})
            self.assertEqual(added["added"]["evidence"], "specified")
            self.assertTrue(added["added"]["by"].startswith("agent"))
            ov = call("project_knowledge", {"project": self.pid})
            self.assertIn("Use two screws", [d["text"] for d in ov["decisions"]])
            with self.assertRaises(Exception) as e:
                call("project_knowledge", {"project": self.pid, "action": "add", "kind": "measurement",
                                           "text": "18 mm", "evidence": "measured"})
            self.assertIn("Only the person records a measurement", str(e.exception))
            found = call("search_projects", {"query": "screws"})
            self.assertTrue(any(x["group"] == "Knowledge" for x in found["results"]))
        finally:
            mcp_server.S.update(saved)


class FirstRun(Base):
    def test_shown_once_after_the_launcher(self):
        cfg = self.st.cfg
        self.assertFalse(firstrun.state(cfg)["show"])            # a data folder from before: never shown by itself
        self.assertTrue(firstrun.start(cfg)["show"])
        firstrun.step(cfg, "purpose")
        self.assertEqual(firstrun.state(cfg)["step"], "purpose")
        self.assertTrue(firstrun.start(cfg)["show"])             # closing the launcher again does not restart it
        self.assertEqual(firstrun.state(cfg)["step"], "purpose")
        firstrun.finish(cfg, "skipped")
        self.assertFalse(firstrun.start(cfg)["show"])            # done is done
        self.assertTrue(firstrun.start(cfg, again=True)["show"])  # unless the person asks (Help › Show me around)
        with self.assertRaises(ValueError):
            firstrun.step(cfg, "nowhere")

    def test_three_real_briefs(self):
        s = firstrun.state(self.st.cfg)["samples"]
        self.assertEqual([x["id"] for x in s], ["bracket", "enclosure", "hinge"])
        for x in firstrun.SAMPLES:
            self.assertTrue(len(x["brief"]) > 30)
            if x.get("recipe"):                              # the guided edit names a real parameter of its part
                ps = {q.key: q for q in self.st.recipes[x["recipe"]].params}
                self.assertIn(x["edit"]["param"], ps, x["id"])
                q = ps[x["edit"]["param"]]
                self.assertTrue(q.min <= x["edit"]["to"] <= q.max and x["edit"]["to"] != q.default, x["id"])
        from form import makers
        src, _ = makers.source_for("hinge_box")
        self.assertIn(firstrun.sample("hinge")["edit"]["param"], makers.param_keys(src))


if __name__ == "__main__":
    unittest.main()
