"""The Connect card in the app, offscreen, on a computer with no agent (an empty HOME and a bare PATH): the agent chip
by the prompt opens it in place (no trip to Settings), it recommends one agent with one button, and Settings › Agents
& models shows both ways to connect. Nothing is installed, no terminal or app is opened: nothing is pressed."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _why_not() -> str:
    if os.environ.get("FORM_SKIP_UI") == "1":
        return "FORM_SKIP_UI=1"
    if importlib.util.find_spec("PySide6") is None:
        return "PySide6 is not installed"
    if sys.platform.startswith("win"):
        return "a bare PATH is a POSIX setup"
    return ""


def _tree(tmp: Path, js: str, toml: str = "") -> dict:
    data, home = tmp / "data", tmp / "home"
    if toml:
        (tmp / "studio.toml").write_text(toml, encoding="utf-8")
    data.mkdir()
    (home / ".cursor").mkdir(parents=True)                       # Cursor's config folder: the app is "found"
    (data / ".form-setup.json").write_text(json.dumps({"ts": 1, "version": "test", "how": "done"}), encoding="utf-8")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "FORM_DATA": str(data), "FORM_CONFIG": str(tmp / "studio.toml"),
           "FORM_NO_UPDATE_CHECK": "1", "FORM_NO_AUTO_SETUP": "1", "FORM_PROVIDERS_OFFLINE": "1",
           "FORM_SECRETS": str(tmp / "secrets.json"), "FORM_STATS_ENDPOINT": "off", "FORM_NO_STATS_THREAD": "1",
           "FORM_NO_PATH_WIDEN": "1",                            # a bare PATH stays bare (no Homebrew, no ~/.local/bin)
           "PYTHONPATH": str(ROOT), "QT_QPA_PLATFORM": "offscreen"}
    out = tmp / "tree.json"
    r = subprocess.run([sys.executable, "-m", "form.app", "--tree", str(out), "--wait", "5000", "--eval", js, "--after", "3500"],
                       cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=600)
    if r.returncode or not out.exists():
        raise AssertionError((r.stdout + r.stderr)[-3000:])
    if "ok: 0 warning" not in r.stdout + r.stderr:
        raise AssertionError("QML warnings:\n" + (r.stdout + r.stderr)[-3000:])
    return json.loads(out.read_text(encoding="utf-8"))


def _names(node, out=None) -> list:
    out = [] if out is None else out
    if isinstance(node, dict):
        if node.get("objectName"):
            out.append(node["objectName"])
        for v in node.values():
            _names(v, out)
    elif isinstance(node, list):
        for v in node:
            _names(v, out)
    return out


@unittest.skipIf(_why_not(), _why_not())
class ConnectOffscreen(unittest.TestCase):
    def test_chip_opens_the_card_in_place(self):
        with tempfile.TemporaryDirectory(prefix="form-connect-ui-") as tmp:
            names = _names(_tree(Path(tmp), "Store.connectWanted('')"))
        self.assertIn("chipConnect", names)
        self.assertIn("connectRecommended", names)
        self.assertIn("connectGo", names)

    def test_settings_shows_both_ways(self):
        with tempfile.TemporaryDirectory(prefix="form-connect-ui-") as tmp:
            tree = _tree(Path(tmp), "Store.openSettings('chat')")
        names = _names(tree)
        for n in ("connectCard", "appsCard", "appRow", "appAdd"):
            self.assertIn(n, names)
        # the two ways since the Settings redesign (the old "twoWays" intro is gone): chat here (connectCard) and
        # Form Studio's tools in another app (appsCard, the Connected apps group)


def _texts(node, name: str) -> list[str]:
    """Every text of the items called `name` and of what they hold."""
    out = []

    def walk(n, inside):
        if isinstance(n, dict):
            inside = inside or n.get("objectName") == name
            if inside:
                if isinstance(n.get("text"), dict):
                    out.extend(str(v) for v in n["text"].values())
            for v in n.values():
                walk(v, inside)
        elif isinstance(n, list):
            for v in n:
                walk(v, inside)
    walk(node, False)
    return out


@unittest.skipIf(_why_not(), _why_not())
class ChatOff(unittest.TestCase):
    """Reported on GitHub (#21): with "Chat with an agent in Form Studio" off, a tested agent still read as "No agent
    is connected yet" by the prompt and "No agent" in the selector. The real reason shows, with its one action."""

    def test_chat_off_says_so_with_turn_on_chat(self):
        with tempfile.TemporaryDirectory(prefix="form-connect-ui-") as tmp:
            t = _tree(Path(tmp), "Store.connectWanted('')", toml="[chat]\nenabled = false\n")
            names = _names(t)
            self.assertIn("connectBlocker", names)
            card = " ".join(_texts(t, "connectBlocker"))
            self.assertIn("Chat is off", card)
            self.assertIn("Turn on chat", card)
            chip = " ".join(_texts(t, "startModelLabel"))
            self.assertIn("Chat is off", chip)
            every = json.dumps(t, ensure_ascii=False)
            self.assertNotIn("No agent is connected", every)

    def test_turn_on_chat_writes_the_setting(self):
        with tempfile.TemporaryDirectory(prefix="form-connect-ui-") as tmp:
            _tree(Path(tmp), "Store.turnOnChat()", toml="[chat]\nenabled = false\n")
            text = (Path(tmp) / "studio.toml").read_text(encoding="utf-8")
        self.assertRegex(text, r"enabled\s*=\s*true")


if __name__ == "__main__":
    unittest.main()
