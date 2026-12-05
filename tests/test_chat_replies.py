"""Replies: a turn never ends on "I've added buttons below", and the reply gate names only the head's open items, in
words, appended to the answer (form/reply.py, form/chat.py, form/done.py, form/verdict.py).

The turns below are the events of head-to-head runs (Claude with Form Studio's tools) that lost on their reply: the
texts are the agents' own words, the results the JSON the tools returned (a proof row as its sheet measured it). No
model runs: the events go through the chat's own event path, as any agent's parsed stream does.
"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import chat, digest, done, reply, verdict  # noqa: E402
from form.agents.base import Adapter  # noqa: E402

STUBS = [  # the whole reply the person read (h2h: b01 2-5, b06, e04 1 and 3, e07, e09, e14, e15, e01, e08, e03)
    "I've also added some suggested next steps you can click.",
    "The suggested next steps are shown as buttons below.",
    "I've put three suggested next steps as buttons below this reply. One of them starts on `profile_gap.dxf`.",
    "Some likely next steps are below as buttons.",
    "I've put three possible next steps under this reply as buttons.",
    "I've added three buttons below:\n- slice the full plate of 12 and open it in Bambu Studio\n- add electricity to "
    "the cost (the button is pre-filled with 150 W at 0.25 per kWh)\n- widen the snap opening to 5.5 mm",
    "All four are in Form Studio's variants view if you want to look at them side by side in 3D.",
]

E04_ANSWER = ("The lever is built: a 120 × 20 × 4 mm stadium with R10 ends and two Ø6 holes 100 mm apart, revision r03. "
              "All three requirements pass (size, two Ø6 holes, Ø6 cylinder).")


def tool(i, name):
    return {"t": "tool", "id": f"t{i}", "name": name, "input": ""}


def result(i, name, obj, ok=True):
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return {"t": "result", "id": f"t{i}", "name": name, "ok": ok, "image": False, "text": text[:300], "full": text}


def text(t):
    return {"t": "text", "text": t}


def proof_rows(status):
    """flat-lever's proof sheet (h2h e04): r01 held only the seed block, so all three rows FAIL there."""
    rows = [("c1", "size 120 x 20 x 4 mm", "4 x 4 x 2 mm", "wanted 120 x 20 x 4 mm"),
            ("c2", "2 hole(s) Ø6 mm along z", "0 hole(s) Ø6", "wanted 2; the design has no round hole"),
            ("c3", "Ø6 mm cylinder", "no cylindrical face", "wanted Ø6")]
    return [{"id": i, "requirement": r, "measured": m if status == "FAIL" else r, "tolerance": "±0.1 mm",
             "evidence": "computed", "status": status, **({"why": w} if status == "FAIL" else {})}
            for i, r, m, w in rows]


class Fake(Adapter):
    id, label, cli = "fake", "Fake", "python"

    def model_label(self, m):
        return str(m)


class Words(unittest.TestCase):
    def test_every_h2h_stub_is_a_stub(self):
        for s in STUBS:
            evs = [tool(1, "edit_design"), result(1, "edit_design", {"head": 2}), tool(2, "suggest_replies"), text(s)]
            self.assertTrue(reply.stub(evs, moved=True), s)
            self.assertTrue(reply.stub(evs, moved=False), s)

    def test_a_short_line_after_the_buttons_is_not_the_answer(self):
        evs = [tool(1, "compare_revisions"), tool(2, "geometry_diff"), tool(3, "suggest_replies"),
               text("Should I do both tidy-ups now?")]                               # h2h e03 message 6
        self.assertTrue(reply.stub(evs))

    def test_real_answers_are_not_stubs(self):
        closing = text("I've put three suggested next steps as buttons below this reply.")
        evs = [tool(1, "verify"), text(E04_ANSWER), tool(2, "suggest_replies"), closing]
        self.assertFalse(reply.stub(evs, moved=True))
        self.assertEqual(reply.answer([*evs[:-1], dict(closing, stub=True)]), E04_ANSWER)
        self.assertFalse(reply.stub([text("Hello! What shall we make?")]))           # a conversation turn
        self.assertFalse(reply.stub([tool(1, "measure"), text("The hole is Ø6.02 mm, measured on r03.")]))
        question = text("I repaired it. To go further I need the units (mm?) and a thickness to extrude it to.")
        self.assertFalse(reply.stub([tool(1, "repair_sketch"), question]))

    def test_after_the_design_changed_a_word_is_not_an_answer(self):
        evs = [tool(1, "edit_design"), text("Done.")]
        self.assertTrue(reply.stub(evs, moved=True))
        self.assertTrue(reply.stub(evs, moved=False))                                 # under WORK_MIN too
        evs = [tool(1, "edit_design"), text("Walls are 2 mm now (r04).")]
        self.assertTrue(reply.stub(evs, moved=True))
        self.assertFalse(reply.stub(evs, moved=False))

    def test_closing_keeps_a_question_written_after_the_buttons(self):
        self.assertTrue(reply.closing(STUBS[0]))
        self.assertFalse(reply.closing("I've put three suggested next steps as buttons below this reply. To go further "
                                       "I need two things from you: whether the units are mm, and a thickness."))

    def test_a_repeated_paragraph_is_said_once(self):
        first = "The lever passes all three checks.\n\nThe holes are 100 mm apart, which I assumed."
        again = "The holes are 100 mm apart, which I assumed.\n\nI also removed three unused size settings."
        self.assertEqual(reply.fresh(again, [first]), "I also removed three unused size settings.")
        self.assertEqual(reply.fresh(first, [first]), "")

    def test_proof_rows_and_checks_read_in_words(self):
        led = verdict.lead({"project": "flat-lever", "head": 1, "proof": {"rows": proof_rows("FAIL")}})
        self.assertEqual(led["blocking"][0],
                         "size 120 x 20 x 4 mm: measured 4 x 4 x 2 mm (wanted 120 x 20 x 4 mm) [computed]")
        self.assertNotIn("c1", " ".join(led["blocking"]))
        self.assertEqual(done.say(led["blocking"][0]),
                         "Fails: size 120 x 20 x 4 mm, measured 4 x 4 x 2 mm (wanted 120 x 20 x 4 mm)")
        c = {"status": "FAIL", "label": "Thinnest wall", "value": "1.20 mm", "evidence": "computed", "limit": "min 1.20 mm"}
        c["value"] = "0.40 mm"
        self.assertEqual(digest.check_line(c), "FAIL  Thinnest wall: 0.40 mm (min 1.20 mm)  [computed]")
        self.assertEqual(digest.check_line(dict(c, status="PASS", value="2.00 mm")),
                         "PASS  Thinnest wall: 2.00 mm  [computed]")                     # a pass needs no limit
        self.assertEqual(done.say(verdict.of_checks([digest.check_line(c)])[1][0]),
                         "Fails: Thinnest wall 0.40 mm (min 1.20 mm)")
        self.assertEqual(done.say({"kind": "unchecked", "text": "no checks have run on r03"}),
                         "Checks have not run on r03 yet")
        self.assertEqual(done.say({"kind": "proof", "text": "UNPROVEN: M6 thread (too large to prove)"}),
                         "Not proven: M6 thread (too large to prove)")


class Gate(unittest.TestCase):
    """The chat's own event path, as a CLI's parser or an API agent feeds it (one path for every adapter)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.c = chat.Chat({"chat": {}}, self.data, "x", adapters={"fake": Fake()})

    def tearDown(self):
        self.tmp.cleanup()

    def head(self, pid, n):
        (self.data / pid).mkdir(exist_ok=True)
        (self.data / pid / "project.json").write_text(json.dumps({"head": n}), encoding="utf-8")

    def job(self, pid, head0=None):
        j = chat.ChatJob("Make a flat lever", pid, None, agent="fake")
        j.head0 = head0
        return j

    def e04(self, pid="flat-lever", verify=True, last=None):
        """h2h e04 message 1: create_design r01 (seed block, all proof rows FAIL), the sketch added (r02), the seed
        removed (r03), verify on r03 says done, suggest_replies, then a closing line only."""
        j = self.job(pid)
        self.head(pid, 1)
        create = {"verdict": "FAIL", "project": pid, "name": "Flat lever", "head": 1,
                  "proof": {"summary": "0 of 3 requirements proved (r01)", "rows": proof_rows("FAIL")}}
        self.c._events(j, [tool(1, "create_design"), result(1, "create_design", create)])
        self.head(pid, 2)
        self.c._events(j, [tool(2, "add_feature"), result(2, "add_feature", {"saved": True, "head": 2})])
        self.head(pid, 3)
        self.c._events(j, [tool(3, "remove_feature"), result(3, "remove_feature", {"head": 3})])
        if verify:
            v = {"done": True, "open": [], "project": pid, "verdict": "PASS", "head": 3,
                 "proof": {"summary": "3 of 3 requirements proved (r03)", "rows": []}}
            self.c._events(j, [tool(4, "verify"), result(4, "verify", v)])
        self.c._events(j, [tool(5, "suggest_replies"), result(5, "suggest_replies", {"shown": ["Pin the sketch"]}),
                           text(last or STUBS[2])])
        return j

    def end(self, j):
        self.c._events(j, [{"t": "end", "cost_usd": 0.1, "turns": 3, "error": None}])

    def test_stale_fails_of_an_earlier_revision_never_gate_the_head(self):
        for verify in (True, False):                   # cleared by verify, or dropped as a report of r01
            j = self.e04(pid=f"lever-{int(verify)}", verify=verify, last=E04_ANSWER)
            self.end(j)
            self.assertEqual(self.c.unreported(j), {}, verify)
            self.assertFalse(self.c._gate(j))
            self.assertFalse(any(e.get("by") == "form" for e in j.events))      # nothing appended, nothing replaced
            self.assertEqual(reply.answer(j.events), E04_ANSWER)

    def test_e04_message_1_asks_for_the_answer_not_about_c1(self):
        j = self.e04()
        self.end(j)
        self.assertTrue([e for e in j.events if e.get("stub")])                   # the closing line is hidden
        self.assertTrue(self.c._gate(j))
        self.assertIn("did not give the person the answer", j.message)
        self.assertNotIn("c1", j.message)
        gate = [e for e in j.events if e["t"] == "gate"]
        self.assertEqual((len(gate), gate[0]["kind"]), (1, "answer"))
        # the continuation answers; the reply is the answer, the earlier stub never shows
        self.c._events(j, [text(E04_ANSWER)])
        self.end(j)
        self.assertFalse(self.c._gate(j))                                         # once per message
        self.assertEqual(reply.answer(j.events), E04_ANSWER)

    def test_a_second_stub_gets_an_answer_composed_from_the_results(self):
        j = self.e04()
        self.end(j)
        self.assertTrue(self.c._gate(j))
        self.c._events(j, [tool(6, "suggest_replies"), result(6, "suggest_replies", {"shown": []}),
                           text("The buttons below are the next steps.")])
        self.end(j)
        self.assertFalse(self.c._gate(j))
        composed = [e["text"] for e in j.events if e.get("composed")]
        self.assertEqual(len(composed), 1)
        self.assertIn("**Flat lever** is now r03", composed[0])
        self.assertIn("3 of 3 requirements proved (r03)", composed[0])
        self.assertIn("r03", reply.answer(j.events))

    def test_head_fails_are_appended_in_words_once_never_replacing_the_answer(self):
        pid = "box"
        j = self.job(pid, head0=1)
        self.head(pid, 2)
        rows = [{"id": "c2", "requirement": "walls at least 2 mm", "measured": "1.5 mm thinnest of 10 samples",
                 "tolerance": "±0.1 mm", "status": "FAIL", "why": "wanted at least 2 mm"}]
        v = {"done": False, "project": pid, "head": 2, "verdict": "FAIL", "proof": {"rows": rows},
             "open": [{"kind": "export", "text": "the exports of r02 are stale", "do": "run_pipeline"}]}
        answer = ("I've built the box and lid as two parts: 84 × 64 × 32 mm outside, 2 mm walls, four hooks with a "
                  "0.92 % snap strain against 1.13 % allowed for PETG.")
        self.c._events(j, [tool(1, "verify"), result(1, "verify", v), text(answer)])
        self.end(j)
        self.assertFalse(self.c._gate(j))
        texts = [e for e in j.events if e["t"] == "text"]
        self.assertEqual(texts[0]["text"], answer)                                # the answer stays as it was
        self.assertEqual(texts[1]["text"], "**Still open on r02** (Form Studio's checks):\n"
                         "- Fails: walls at least 2 mm, measured 1.5 mm thinnest of 10 samples (wanted at least 2 mm)\n"
                         "- The exports of r02 are stale")
        self.end(j)                                     # a second end (a resumed run): never a second section
        self.assertEqual(sum(1 for e in j.events if "Still open" in str(e.get("text"))), 1)

    def test_a_reply_that_states_the_fail_gets_nothing_appended(self):
        pid = "box"
        j = self.job(pid, head0=1)
        self.head(pid, 2)
        rows = [{"id": "c2", "requirement": "walls at least 2 mm", "measured": "1.5 mm", "status": "FAIL"}]
        said = 'The "walls at least 2 mm" check fails: the hooks are 1.5 mm on purpose, explained below in detail.'
        self.c._events(j, [tool(1, "verify"), result(1, "verify", {"project": pid, "head": 2, "proof": {"rows": rows}}),
                           text(said)])
        self.end(j)
        self.assertFalse(self.c._gate(j))
        self.assertEqual([e["text"] for e in j.events if e["t"] == "text"], [said])

    def test_the_gate_can_be_turned_off(self):
        self.c.cfg["chat"]["fail_gate"] = False
        j = self.e04()
        self.end(j)
        self.assertFalse(self.c._gate(j))
        self.assertFalse([e for e in j.events if e.get("stub")])


class ApiAgent(unittest.TestCase):
    """An API agent (inline: no CLI, events straight from the loop) gets the same guard as a CLI agent."""

    def test_inline_agent_stub_gets_one_continuation(self):
        class Inline(Adapter):
            id, label, inline, kind = "prov", "Provider", True, "api"
            runs: list = []

            def executable(self, cfg):
                return "http://127.0.0.1:9/v1"

            def status(self, cfg):
                return {"id": "prov", "label": "Provider", "available": True, "cli": None, "models": [], "efforts": []}

            def execute(self, run, cfg, emit, control):
                self.runs.append(run.message)
                emit([{"t": "session", "session": "s1"}, {"t": "start", "model": "m", "session": "s1"}])
                if len(self.runs) == 1:
                    emit([tool(1, "edit_design"), result(1, "edit_design", {"head": 2}),
                          tool(2, "suggest_replies"), result(2, "suggest_replies", {"shown": ["More"]}),
                          text("Some likely next steps are below as buttons.")])
                else:
                    emit([text("I thickened the walls to 2.4 mm (r02); every check passes and the STEP is current.")])
                emit([{"t": "end", "cost_usd": None, "turns": 1, "session": "s1", "error": None}])
                control.returncode = 0
                return None

            def resume_failed(self, stderr, events):
                return False

        with tempfile.TemporaryDirectory() as d:
            data = Path(d) / "data"
            data.mkdir()
            cfg = {"chat": {"agent": "prov", "model": "m", "effort": ""}, "_path": str(Path(d) / "s.toml")}
            ad = Inline()
            c = chat.Chat(cfg, data, "/nonexistent/form-mcp", adapters={"prov": ad})
            job = c.send("thicken the walls", ask=False)
            t0 = time.time()
            while job.state == "running" and time.time() - t0 < 60:
                time.sleep(0.02)
            self.assertEqual(job.state, "done", job.error)
            self.assertEqual(len(ad.runs), 2)
            self.assertTrue(ad.runs[1].startswith("Form Studio check before this reply ends"))
            shown = [e["text"] for e in c.conversation(job.conversation)["items"]
                     if e["t"] == "text" and not e.get("stub")]
            self.assertEqual(shown, ["I thickened the walls to 2.4 mm (r02); every check passes and the STEP is current."])



class SecondCopy(unittest.TestCase):
    """An answer written a second time after the buttons (reworded a little) is kept for the record, not shown."""

    def test_a_reworded_second_copy_repeats(self):
        from form import reply
        first = ("I've modelled the clamp block. The checks prove all 4 of its required dimensions, and I've run the cost "
                 "comparison. Two numbers in the comparison needed hand corrections, explained below.\n\n## The part\n"
                 "- Block: 40 x 20 x 15 mm, volume 11.06 cm3.\n- Cable groove: an 8 mm half-round groove across the "
                 "underside, along the 20 mm width.")
        again = ("I've modelled the clamp block, and the checks prove all 4 of its required dimensions. I also ran the cost "
                 "comparison; two numbers in it needed hand corrections, explained below.\n\n## The part\n"
                 "- Block: 40 x 20 x 15 mm, volume 11.06 cm3.\n- Cable groove: an 8 mm half-round groove across the "
                 "underside, along the 20 mm width.")
        self.assertTrue(reply.repeats(again, [first]))
        other = ("The lid now has a 0.25 mm locating lip all round and two snap hooks sized for PETG at 0.8 % strain; "
                 "the wall check passes at 2.0 mm and the files are in the outputs folder under r04.") * 2
        self.assertFalse(reply.repeats(other, [first]))

if __name__ == "__main__":
    unittest.main()
