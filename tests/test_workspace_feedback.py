"""The workspace and the local web page, as a Windows user of 1.1.0 found them (owner feedback 12-05).

- Several Form Studio servers an agent app starts at once open one bench page between them, not one each.
- A chat job says the agent and model it runs with, so the web page names the agent that answers.
- The web page names the agent chosen in Form Studio, keeps its own design, says "from r03" instead of crossing a
  step out, and lets the person hide parts or see through them.
- The conversation is never folded by a click into the 3D view or Esc, and a wheel over it stays in it."""
import os
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "form" / "web"
QML = ROOT / "form" / "app" / "qml"


class BenchOpensOnce(unittest.TestCase):
    def test_one_server_of_a_data_folder_opens_the_page(self):
        from form.mcp_server import BENCH_OPENED, BENCH_REOPEN_S, claim_bench_open
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(claim_bench_open(d))
            self.assertFalse(claim_bench_open(d), "a second server of the same session opens nothing")
            self.assertTrue((Path(d) / BENCH_OPENED).is_file())
            later = time.time() + BENCH_REOPEN_S + 60
            self.assertTrue(claim_bench_open(d, now=later), "a later session opens the page again")

    def test_a_read_only_folder_opens_nothing(self):
        from form.mcp_server import claim_bench_open
        self.assertFalse(claim_bench_open(os.path.join(tempfile.gettempdir(), "no-such-folder-form-u3", "x")))


class ChatJobSaysItsAgent(unittest.TestCase):
    def test_public_carries_agent_and_model(self):
        src = (ROOT / "form" / "chat.py").read_text(encoding="utf-8")
        self.assertIn('"agent": self.agent, "model": self.model', src)


class WebPage(unittest.TestCase):
    def setUp(self):
        self.talk = (WEB / "talk.js").read_text(encoding="utf-8")
        self.app = (WEB / "app.js").read_text(encoding="utf-8")
        self.css = (WEB / "style.css").read_text(encoding="utf-8")

    def test_no_fixed_claude(self):
        for line in self.talk.splitlines():
            if line.strip().startswith("//"):
                continue
            self.assertNotIn("'Claude", line, line)
        self.assertIn("agentNow()", self.talk)

    def test_page_keeps_its_design(self):
        self.assertIn("Open it in a new page", self.talk)
        self.assertIn("if (!S.pid)", self.talk)
        self.assertIn("history.replaceState", self.app)

    def test_stale_in_words_with_rebuild(self):
        self.assertNotIn("line-through", self.css)
        self.assertNotIn("Stale · made for", self.app)
        self.assertIn("Click to rebuild", self.app)

    def test_parts_hide_and_see_through(self):
        v = (WEB / "viewer.js").read_text(encoding="utf-8")
        self.assertIn("setParts(", v)
        self.assertIn("See through", self.app)
        self.assertIn("X-ray", self.app)


class Workspace(unittest.TestCase):
    def test_nothing_folds_the_conversation_but_the_person(self):
        ws = (QML / "Form" / "Workspace.qml").read_text(encoding="utf-8")
        main = (QML / "Main.qml").read_text(encoding="utf-8")
        self.assertNotIn("Store.talkCalm = true", ws)
        self.assertNotIn("Store.talkCalm = true", main)

    def test_wheel_stops_at_the_conversation(self):
        talk = (QML / "Form" / "Talk.qml").read_text(encoding="utf-8")
        self.assertIn('objectName: "talkWheelStop"', talk)

    def test_reply_words_are_selectable(self):
        md = (QML / "Form" / "Md.qml").read_text(encoding="utf-8")
        prose = (QML / "Form" / "Prose.qml").read_text(encoding="utf-8")
        self.assertIn("Prose {", md)  # the selectable words over the label
        self.assertIn("selectByMouse: true", prose)
        self.assertIn("readOnly: true", prose)


if __name__ == "__main__":
    unittest.main()
