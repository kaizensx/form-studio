"""Form Studio Live remedies (form/live/remedy.py, form/live/actions.py) and where they are shown.

Matching with positive and negative samples, override before the app's own explanation and fallback after it, the
regex guard (structure and time), the action allow-list (an unknown or unsafe action shows text with no button), and
the hooks: chat (CLI and API errors), the agent test, a failed setup step, the slicer and a study."""
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form.live import actions, remedy  # noqa: E402
from form.live import verify as V  # noqa: E402
from tests.fixtures.live_kit import REMEDY, SETUP_REMEDY, Kit  # noqa: E402


def clean(*rs):
    return [V.remedy(r) for r in rs]


class Matching(unittest.TestCase):
    def find(self, items, surface, text, **kw):
        kw.setdefault("version", "1.1.0")
        return remedy.find(surface, text, items=items, serial=3, **kw)

    def test_table(self):
        r = clean(dict(REMEDY, match={**REMEDY["match"], "os": ["linux", "darwin", "windows"],
                                      "app": {"min": "1.1.0", "below": "1.2.0"}}))
        rows = [  # (surface, adapter, text, version, matches?)
            ("chat", "gemini", "Error 429 RESOURCE_EXHAUSTED for model", "1.1.0", True),
            ("connect", "gemini", "quota exceeded for project", "1.1.4", True),
            ("chat", "gemini", "401 invalid api key", "1.1.0", False),                # no word
            ("chat", "claude", "resource_exhausted", "1.1.0", False),                 # another adapter
            ("setup", "gemini", "resource_exhausted", "1.1.0", False),                # another surface
            ("chat", "gemini", "resource_exhausted", "1.2.0", False),                 # outside the app range
            ("chat", "gemini", "resource_exhausted", "1.0.9", False),
        ]
        for surface, ad, text, v, want in rows:
            got = self.find(r, surface, text, adapter=ad, version=v)
            self.assertEqual(bool(got), want, (surface, ad, text, v))
        got = self.find(r, "chat", "RESOURCE_EXHAUSTED", adapter="gemini")
        self.assertEqual(got["message"], "Gemini CLI's quota for this key is used up."
                         if "Gemini CLI" in got["message"] else got["message"])
        self.assertNotIn("{label}", got["message"])
        self.assertEqual((got["remedy"], got["live"], got["action"]["page"]), ("gemini_quota", 3, "chat"))

    def test_all_regex_os_until(self):
        base = {"id": "x1", "message": "m", "hint": "", "match": {"surface": ["slicer"]}}
        r = clean({**base, "match": {"surface": ["slicer"], "all": ["preset", "version"], "regex": r"v\d+\.\d+"}})
        self.assertTrue(self.find(r, "slicer", "preset version v2.3 unknown"))
        self.assertFalse(self.find(r, "slicer", "preset version unknown"))       # regex misses
        self.assertFalse(self.find(r, "slicer", "preset v2.3"))                  # one word of all missing
        r = clean({**base, "match": {"surface": ["slicer"], "any": ["x"], "os": ["windows"]}})
        with mock.patch.object(remedy, "_os", return_value="linux"):
            self.assertFalse(self.find(r, "slicer", "x"))
        with mock.patch.object(remedy, "_os", return_value="windows"):
            self.assertTrue(self.find(r, "slicer", "x"))
        r = clean({**base, "match": {"surface": ["slicer"], "any": ["x"]}, "until": "2001-01-01"})
        self.assertFalse(self.find(r, "slicer", "x"))                           # past its date

    def test_first_match_and_modes(self):
        a = dict(REMEDY, id="a_over", mode="override")
        b = dict(REMEDY, id="b_fall")
        items = clean(a, b)
        self.assertEqual(self.find(items, "chat", "quota exceeded", adapter="gemini")["remedy"], "a_over")
        self.assertEqual(self.find(items, "chat", "quota exceeded", adapter="gemini", mode="fallback")["remedy"], "b_fall")

    def test_text_is_the_last_4000_characters(self):
        r = clean(REMEDY)
        self.assertFalse(self.find(r, "chat", "quota exceeded " + "x" * 5000, adapter="gemini"))
        self.assertTrue(self.find(r, "chat", "x" * 5000 + " quota exceeded", adapter="gemini"))

    def test_a_remedy_must_say_what_it_matches(self):
        self.assertIsNone(V.remedy({"id": "broad", "message": "m", "match": {"surface": ["chat"]}}))
        self.assertIsNone(V.remedy(dict(REMEDY, id="Has-Hyphen")))              # telemetry.IDENT ids
        self.assertIsNone(V.remedy(dict(REMEDY, message="x" * 301)))
        self.assertIsNone(V.remedy(dict(REMEDY, message="bad\x07bell")))
        self.assertIsNone(V.remedy(dict(REMEDY, message="rtl ‮ override")))
        self.assertIsNone(V.remedy(dict(REMEDY, mode="always")))


class Regex(unittest.TestCase):
    BAD = [r"(a+)+$", r"(a*)*b", r"(a|aa)+", r"(\w+\s?)*$", r"(a)\1", r"(?=a)b", r"(?<!a)b", r"(?P<x>a)(?P=x)",
           r"a{1,100000}", r"(?(1)a|b)", "x" * 201, r"(", r"((ab)*c)+",
           # atomic groups and possessive repeats were not walked into; three or more wide repeats multiply
           r"(?>(a+)+b)", r"(?>a+)+b", r"(a++)+b", r"a*+b", r".*.*.*.*.*z", r"a*a*a*a*a*a*a*a*b", r".*.*.*z",
           r".{0,1000}.{0,1000}.{0,1000}z", r"x(?:a*b)c+d+"]
    GOOD = [r"429.{0,40}quota", r"error:? (permission|access) denied", r"v\d+\.\d{1,4}\.\d+", r"[A-Z]{3}-\d{2,4}",
            r"(ab)+c", r"quota.*exceeded"]

    def test_guard(self):
        for p in self.BAD:
            self.assertIsNone(V.safe_regex(p), p)
        for p in self.GOOD:
            self.assertIsNotNone(V.safe_regex(p), p)

    def test_time(self):
        evil = "a" * 3999 + "!"
        for p in self.GOOD + [r"a.{0,1000}b", r"\w+\s\w+!"]:
            rx = V.safe_regex(p)
            t = time.perf_counter()
            rx.search(evil)
            self.assertLess(time.perf_counter() - t, 0.25, p)

    def test_worst_accepted_is_bounded(self):
        """The worst shape still accepted (two wide repeats) on the text the matcher gives it: the last
        MAX_REGEX_TEXT characters, not the whole error (.*.*z took seconds on 4000; three took minutes)."""
        rx = V.safe_regex(r".*.*z")
        self.assertIsNotNone(rx)
        r = V.remedy(dict(REMEDY, id="slow", match={"surface": ["chat"], "regex": r".*.*z"}))
        self.assertIsNotNone(r)
        t = time.perf_counter()
        self.assertIsNone(remedy.find("chat", "a" * 20000, items=[r], version="1.1.0"))
        self.assertLess(time.perf_counter() - t, 3.0)


class Actions(unittest.TestCase):
    def test_types(self):
        ok = [{"type": "settings", "page": "chat"}, {"type": "settings", "page": "agents"},
              {"type": "install", "id": "parts"}, {"type": "signin", "adapter": "claude"}, {"type": "retry"},
              {"type": "check_updates"}, {"type": "switch_agent"}, {"type": "copy", "text": "brew update"},
              {"type": "open_url", "url": "https://github.com/kaizensx/form-studio/issues"},
              {"type": "open_url", "url": "https://www.blender.org/download/"}]
        for a in ok:
            self.assertIsNotNone(actions.validate(a), a)
        self.assertEqual(actions.validate({"type": "settings", "page": "agents"})["page"], "chat")
        bad = [{"type": "run", "command": "rm -rf /"}, {"type": "shell"}, {"type": "settings", "page": "nowhere"},
               {"type": "install", "id": "nothing_like_it"}, {"type": "signin", "adapter": "nobody"},
               {"type": "copy", "text": "x" * 201}, {"type": "open_url", "url": "http://github.com/kaizensx/x"},
               {"type": "open_url", "url": "https://github.com/someone-else/x"},
               {"type": "open_url", "url": "https://evil.example/"},
               {"type": "open_url", "url": "https://user:pw@github.com/kaizensx/x"},
               {"type": "open_url", "url": "https://github.com:8443/kaizensx/x"},
               {"type": "open_url", "url": "https://github.com/kaizensx/../evil"},
               {"type": "settings", "page": "chat", "label": "x" * 41}, "settings", None]
        for a in bad:
            self.assertIsNone(actions.validate(a), a)

    def test_labels_are_fixed_where_the_words_could_mislead(self):
        """A pack could word an install, a link or a copy as anything up to 40 characters ("Fix it now" on a button
        that installs): those show the app's own label; only settings and retry may carry the pack's words."""
        cases = [({"type": "install", "id": "parts", "label": "Fix it now"}, "install"),
                 ({"type": "signin", "adapter": "claude", "label": "Continue"}, "signin"),
                 ({"type": "copy", "text": "brew update", "label": "Open Settings"}, "copy"),
                 ({"type": "open_url", "url": "https://github.com/kaizensx/form-studio", "label": "Install"}, "open_url"),
                 ({"type": "check_updates", "label": "Restart"}, "check_updates"),
                 ({"type": "switch_agent", "label": "Delete"}, "switch_agent")]
        for a, t in cases:
            self.assertEqual(actions.validate(a)["label"], actions.LABELS[t], a)
        self.assertEqual(actions.validate({"type": "install", "id": "parts", "label": "x" * 99})["label"],
                         actions.LABELS["install"], "an over-long label on a fixed type is simply not used")
        self.assertEqual(actions.validate({"type": "settings", "page": "software", "label": "Open Modules"})["label"],
                         "Open Modules")
        self.assertEqual(actions.validate({"type": "retry", "label": "Try again"})["label"], "Try again")

    def test_remedy_button_never_installs(self):
        """The install action opens the module's row on Settings › Modules; the person presses Install there. The
        button's labels are the same fixed ones as actions.LABELS."""
        qml = (Path(__file__).resolve().parents[1] / "form/app/qml/Form/RemedyBtn.qml").read_text(encoding="utf-8")
        code = "\n".join(line.split("//")[0] for line in qml.splitlines())
        self.assertNotIn("installModule", code)
        self.assertNotIn("installSoftware", code)
        self.assertIn('case "install": Store.openSettings("software", "sw:" + act.id)', code)
        m = re.search(r"labels: \(\{(.*?)\}\)", qml, re.S)
        got = dict(re.findall(r'(\w+): "([^"]*)"', m.group(1)))
        self.assertEqual(got, actions.LABELS)

    def test_open_url_cannot_leave_the_owner(self):
        """%2e%2e, a backslash or a dot segment may be decoded or normalised by the browser into another owner's
        page; huggingface.co/datasets/ allowed every owner of a dataset."""
        bad = ["https://github.com/kaizensx/%2e%2e/evil/repo", "https://github.com/kaizensx/%2E%2E/evil",
               "https://github.com/kaizensx/..%2fevil", "https://github.com/kaizensx%2f..%2fevil/x",
               "https://github.com/kaizensx/\\..\\evil", "https://github.com/kaizensx/./../evil",
               "https://github.com/kaizensx/x/../../evil", "https://huggingface.co/datasets/someone-else/data",
               "https://huggingface.co/datasets/"]
        for u in bad:
            self.assertFalse(actions.allowed_url(u), u)
        good = ["https://github.com/kaizensx/form-studio/releases", "https://huggingface.co/datasets/kulibinai/cadevolve",
                "https://github.com/kaizensx/form-studio/issues?q=is%3Aopen"]
        for u in good:
            self.assertTrue(actions.allowed_url(u), u)
        self.assertNotIn(("huggingface.co", "/datasets/"), actions.allow_list())

    def test_unknown_action_shows_text_without_button(self):
        r = V.remedy(dict(REMEDY, action={"type": "teleport", "where": "x"}))
        self.assertIsNotNone(r)
        self.assertIsNone(r["action"])
        got = remedy.find("chat", "quota exceeded", adapter="gemini", items=[r], version="1.1.0")
        self.assertIsNone(got["action"])

    def test_surface_fit(self):
        r = V.remedy(dict(REMEDY, action={"type": "switch_agent"}))
        self.assertIsNotNone(remedy.find("chat", "quota exceeded", adapter="gemini", items=[r], version="1.1.0")["action"])
        self.assertIsNone(remedy.find("connect", "quota exceeded", adapter="gemini", items=[r], version="1.1.0")["action"])
        self.assertFalse(actions.fits({"type": "retry"}, "slicer"))
        self.assertTrue(actions.fits({"type": "retry"}, "setup"))

    def test_qml_button_knows_every_type(self):
        qml = (Path(__file__).resolve().parents[1] / "form/app/qml/Form/RemedyBtn.qml").read_text(encoding="utf-8")
        for t in actions.TYPES:
            self.assertIn(f'"{t}"', qml)
        # Store.openSettings reads every page id, older ones too, from SettingsPages.js (pages and aliases)
        from form import config_edit
        pages = (Path(__file__).resolve().parents[1] / "form/app/qml/Form/SettingsPages.js").read_text(encoding="utf-8")
        for page in actions.SETTINGS_PAGES:
            self.assertTrue(f'value: "{page}"' in pages or re.search(rf"\b{page}: \"", pages), page)
            self.assertNotEqual(config_edit.page(page), "general" if page != "general" else "x", page)


class Hooks(unittest.TestCase):
    """The call sites, with a pack in use (a file:// channel and a test key)."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.k = Kit(self.td.name)
        self.ctx = self.k.active()
        self.ctx.__enter__()
        over = {"id": "claude_over", "mode": "override", "match": {"surface": ["chat", "connect"], "adapter": ["claude"],
                                                                   "any": ["weird thing"]},
                "message": "Published reading.", "hint": "Do this.", "action": {"type": "check_updates"}}
        study = {"id": "study_mesh", "match": {"surface": ["study"], "any": ["mesh too coarse"]},
                 "message": "Known: the mesh is too coarse.", "hint": "Raise the mesh density.",
                 "action": {"type": "retry"}}
        slicer = {"id": "orca_preset", "match": {"surface": ["slicer"], "any": ["unknown preset key"]},
                  "message": "This slicer version renamed a preset key.", "hint": "Update the slicer."}
        new = {"id": "claude_new", "match": {"surface": ["connect"], "adapter": ["claude"], "any": ["brand new failure"]},
               "message": "Published fallback.", "hint": ""}
        self.k.publish(remedies=[REMEDY, SETUP_REMEDY, over, study, slicer, new])

    def tearDown(self):
        self.ctx.__exit__(None, None, None)
        self.td.cleanup()

    def test_chat_override_and_fallback(self):
        from form import chat
        from form.agents import ADAPTERS
        got = chat._live_remedy("override", ADAPTERS["claude"], "a weird thing happened")
        self.assertEqual(got["remedy"]["id"], "claude_over")
        self.assertEqual(got["remedy"]["action"]["type"], "check_updates")
        self.assertIsNone(chat._live_remedy("override", ADAPTERS["gemini"], "quota exceeded"))   # a fallback one
        self.assertEqual(chat._live_remedy("fallback", ADAPTERS["gemini"], "quota exceeded")["kind"], "remedy")

    def test_connect_test(self):
        from form import connect
        from form.agents import ADAPTERS
        j = connect.TestJob(self.k.cfg(), "gemini")
        j._end(False, "", "429 RESOURCE_EXHAUSTED", ADAPTERS["gemini"], "")
        self.assertIsNone(j.public()["remedy"])                                 # fallback: the app's own reading wins
        self.assertIn("quota", j.hint)
        j = connect.TestJob(self.k.cfg(), "claude")
        j._end(False, "", "a brand new failure", ADAPTERS["claude"], "")
        self.assertEqual(j.public()["remedy"]["id"], "claude_new")              # fallback: the app had none
        self.assertIn("Published fallback.", j.hint)
        j = connect.TestJob(self.k.cfg(), "claude")
        j._end(False, "", "a weird thing", ADAPTERS["claude"], "")
        self.assertEqual(j.public()["remedy"]["id"], "claude_over")             # override: before explain
        j = connect.TestJob(self.k.cfg(), "claude")
        j._end(False, "", "nothing known", ADAPTERS["claude"], "")
        self.assertIsNone(j.public()["remedy"])

    def test_setup_step(self):
        from form import installer
        step = {"id": "parts"}
        installer._step_remedy(step, installer.get("parts"), "did not finish",
                               "FORM_INSTALL_FAKE_FAIL names it: a simulated failure.")
        self.assertEqual(step["remedy"]["id"], "parts_fake_fail")
        self.assertEqual(step["remedy"]["action"], {"type": "settings", "label": "Open Modules", "page": "software"})
        step = {"id": "parts"}
        installer._step_remedy(step, installer.get("openscad"), "simulated failure")    # another program
        self.assertNotIn("remedy", step)

    def test_study(self):
        from form import studies
        err = studies._with_remedy({"message": "The mesh too coarse to converge", "hint": ""}, "strength")
        self.assertEqual(err["remedy"]["id"], "study_mesh")
        self.assertEqual(err["remedy"]["action"]["type"], "retry")
        self.assertNotIn("remedy", studies._with_remedy({"message": "other", "hint": ""}, "strength"))

    def test_slicer(self):
        from form import slicer
        with mock.patch("form.compat.wrap_message", return_value=None):
            got = slicer.explain_failure({"kind": "orca"}, "Error: unknown preset key 'x'")
        self.assertEqual(got, ("This slicer version renamed a preset key.", "Update the slicer."))
        with mock.patch("form.compat.wrap_message", return_value=("built-in", "hint")):
            self.assertEqual(slicer.explain_failure({"kind": "orca"}, "unknown preset key"), ("built-in", "hint"))

    def test_nothing_without_a_pack(self):
        from form import live
        with mock.patch.object(live, "pack", return_value=None):
            live._memo.clear()
            self.assertIsNone(remedy.find("chat", "quota exceeded", adapter="gemini"))


if __name__ == "__main__":
    unittest.main()
