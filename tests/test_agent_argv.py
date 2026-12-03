"""Agent runs never put FORM's instructions or the message on the command line (patch 1.0.2).

On Windows an npm-installed agent CLI is a .cmd shim run through cmd.exe, which refuses a command line over 8191
characters ("The input line is too long."): Gemini CLI answered "input too long" to a two-word message, because its
10,800-character system prompt went in argv. Each adapter now hands the text over on stdin or in a file; chat writes
stdin and closes it; a command line that is still too long is refused before the process starts, plainly.
"""
import json
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import chat  # noqa: E402
from form.agents import ADAPTERS, base  # noqa: E402
from form.agents.base import (ARG_TEXT_MAX, Adapter, CommandTooLong, Run, check_command_line,  # noqa: E402
                              command_line_length, opening)
from form.agents.claude import ClaudeParser  # noqa: E402

STDIN_AGENT = Path(__file__).resolve().parent / "fixtures" / "stdin_agent.py"
SYSTEM = "Standing instructions. " * 900                       # about 20,700 characters
MESSAGE = "make a box"
LONG_MESSAGE = "A long message with a pasted spec.\n" * 600       # about 21,000 characters, with line breaks
CLIS = ("claude", "codex", "gemini", "qwen", "opencode", "cursor", "copilot", "antigravity")


def wait(job, timeout=20):
    t0 = time.time()
    while job.state == "running" and time.time() - t0 < timeout:
        time.sleep(0.02)
    return job


class AdapterArgv(unittest.TestCase):
    def run_for(self, message=MESSAGE, **kw):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "conv").mkdir()
        (tmp / "scratch").mkdir()
        return Run(message=message, system=SYSTEM, cwd=tmp / "conv", scratch=tmp / "scratch",
                   mcp={"command": "/x/form-mcp", "args": ["--no-bench"], "env": {"FORM_DATA": "/d"}},
                   tool_timeout_s=1200, **kw)

    def command(self, aid, run):
        base._HELP[("/x/" + aid, ())] = ""                     # no --help to read: the adapter's default flags
        return ADAPTERS[aid].command(run, "/x/" + aid)

    def delivered(self, aid, run, cmd) -> str:
        """Everything the CLI gets as its prompt, by the channel its adapter chose."""
        got = run.stdin or ""
        if aid == "antigravity":                               # one stream-json user event: its content is the prompt
            got = "".join(json.loads(x)["message"]["content"] for x in got.splitlines())
        if "--append-system-prompt-file" in cmd:
            got += Path(cmd[cmd.index("--append-system-prompt-file") + 1]).read_text(encoding="utf-8")
        for f in (run.cwd / ".cursor" / "rules").glob("*.mdc") if aid == "cursor" else ():
            got += f.read_text(encoding="utf-8")
        if aid == "cursor" and (run.cwd / ".cursor" / "form-message.md").exists():
            got += (run.cwd / ".cursor" / "form-message.md").read_text(encoding="utf-8")
        return got + "\n".join(cmd)

    def check(self, aid, run):
        cmd = self.command(aid, run)
        longest = max(cmd, key=len)
        self.assertLessEqual(len(longest), ARG_TEXT_MAX, f"{aid}: an argument of {len(longest)} characters")
        with mock.patch.object(base.os, "name", "nt"):
            check_command_line(cmd, aid)                        # fits cmd.exe, with room for the shim
            self.assertLess(command_line_length(cmd), 4000)
        got = self.delivered(aid, run, cmd)
        self.assertIn(run.message, got, f"{aid}: the message reaches the CLI")
        if not run.session:
            self.assertIn(SYSTEM.strip(), got, f"{aid}: the instructions reach the CLI")
        return cmd

    def test_every_cli_adapter_keeps_long_text_off_the_command_line(self):
        for aid in CLIS:
            with self.subTest(agent=aid):
                self.check(aid, self.run_for())
                self.check(aid, self.run_for(LONG_MESSAGE))
                self.check(aid, self.run_for(session="s-1", model="m"))

    def test_the_channel_of_each_cli(self):
        stdin_first = ("codex", "gemini", "qwen", "opencode", "copilot")        # instructions open the first message
        for aid in stdin_first:
            run = self.run_for()
            self.command(aid, run)
            self.assertEqual(run.stdin, opening(run), aid)
            self.assertTrue(run.stdin.startswith("Standing instructions.") and run.stdin.endswith(MESSAGE), aid)
        run = self.run_for(session="s-1")
        self.command("gemini", run)
        self.assertEqual(run.stdin, MESSAGE, "a resumed session already has the instructions")
        run = self.run_for()
        cmd = self.command("claude", run)
        self.assertEqual(run.stdin, MESSAGE)
        self.assertNotIn("--append-system-prompt", cmd)
        self.assertEqual(Path(cmd[cmd.index("--append-system-prompt-file") + 1]).read_text(encoding="utf-8"), SYSTEM)
        self.assertEqual(self.command("codex", self.run_for())[-1], "-", "codex exec reads the prompt from stdin")

    def test_claude_without_the_file_option_falls_back(self):
        run = self.run_for()
        base._HELP[("/x/old-claude", ())] = "  --append-system-prompt <prompt>   Append a system prompt\n"
        cmd = ADAPTERS["claude"].command(run, "/x/old-claude")
        self.assertEqual(cmd[cmd.index("--append-system-prompt") + 1], SYSTEM)

    def test_cursor_message_on_the_command_line_only_when_short_and_plain(self):
        run = self.run_for()
        cmd = self.command("cursor", run)
        self.assertEqual(cmd[cmd.index("-p") + 1], MESSAGE)
        self.assertIsNone(run.stdin)
        rule = (run.cwd / ".cursor" / "rules" / "form-studio.mdc").read_text(encoding="utf-8")
        self.assertIn("alwaysApply: true", rule)
        for msg in (LONG_MESSAGE, 'say "hi" & exit', "one\ntwo", "100% sure"):
            run = self.run_for(msg)
            cmd = self.command("cursor", run)
            self.assertNotIn(msg, cmd[cmd.index("-p") + 1])
            self.assertEqual((run.cwd / ".cursor" / "form-message.md").read_text(encoding="utf-8"), msg)
            perms = json.loads((run.cwd / ".cursor" / "cli.json").read_text(encoding="utf-8"))["permissions"]
            self.assertIn("Read(.cursor/form-message.md)", perms["allow"])
        cmd = self.command("cursor", run.__class__(**dict(run.__dict__, message="short", stdin=None)))
        self.assertFalse((run.cwd / ".cursor" / "form-message.md").exists(), "an old message file is removed")


class Guard(unittest.TestCase):
    def test_a_line_too_long_for_cmd_is_refused_plainly(self):
        cmd = ["gemini.cmd", "-p", "x" * 7500]
        with mock.patch.object(base.os, "name", "nt"):
            with self.assertRaises(CommandTooLong) as e:
                check_command_line(cmd, "Gemini CLI")
        self.assertIn("Gemini CLI", str(e.exception))
        self.assertIn("not started", str(e.exception))
        with mock.patch.object(base.os, "name", "posix"):
            check_command_line(cmd, "Gemini CLI")              # elsewhere the limit is far higher

    def test_windows_length_counts_quoting(self):
        with mock.patch.object(base.os, "name", "nt"):
            self.assertEqual(command_line_length(["a b", "c"]), len('"a b" c'))


class StdinAgent(Adapter):
    """tests/fixtures/stdin_agent.py through chat's real spawn path: the prompt on stdin, as Gemini CLI takes it."""
    id, label, cli = "stdinfake", "Stdin agent", "python"

    def __init__(self, record: Path, read: bool = True, argv_text: str = ""):
        self.record, self.read, self.argv_text = record, read, argv_text

    def executable(self, cfg):
        return sys.executable

    def command(self, run, exe):
        run.stdin = opening(run)
        return [exe, str(STDIN_AGENT), str(self.record)] + ([] if self.read else ["noread"]) + (
            [self.argv_text] if self.argv_text else [])

    def parser(self):
        return ClaudeParser()


class ChatSpawn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir()
        self.record = Path(self.tmp.name) / "record.json"

    def chat_with(self, adapter):
        cfg = {"chat": {"agent": adapter.id, "model": "default", "effort": ""}, "_path": str(Path(self.tmp.name) / "studio.toml")}
        return chat.Chat(cfg, self.data, "/nonexistent/form-mcp", adapters={adapter.id: adapter})

    def test_the_prompt_reaches_the_cli_on_stdin(self):
        c = self.chat_with(StdinAgent(self.record))
        long = "Please read this spec. ü\n" + "x" * 30000         # far beyond a pipe's buffer and cmd.exe's limit
        job = wait(c.send(long, ask=False))
        self.assertEqual(job.state, "done", job.error)
        rec = json.loads(self.record.read_text(encoding="utf-8"))
        got = rec["stdin"]
        self.assertIn(long, got, "the whole message, on stdin")
        self.assertIn("Form Studio", got.split(long)[0], "FORM's instructions open the first message")
        self.assertTrue(all(len(a) < 1000 for a in rec["argv"]))
        texts = [e["text"] for e in c.conversation(job.conversation)["items"] if e["t"] == "text"]
        self.assertEqual(texts, [f"Received {len(rec['stdin'])} characters."])

    def test_a_cli_that_never_reads_stdin_still_finishes(self):
        c = self.chat_with(StdinAgent(self.record, read=False))
        job = wait(c.send("y" * 200000, ask=False))
        self.assertEqual(job.state, "done", job.error)

    def test_a_command_line_too_long_fails_with_a_clear_message(self):
        c = self.chat_with(StdinAgent(self.record, argv_text="z" * 7500))
        with mock.patch.object(base, "COMMAND_LINE_MAX", base.COMMAND_LINE_MAX_WINDOWS), \
                mock.patch.object(base, "COMMAND_LINE_MAX_WINDOWS", base.COMMAND_LINE_MAX_WINDOWS):
            job = wait(c.send("hello", ask=False))
        self.assertEqual(job.state, "failed")
        self.assertIn("command line for Stdin agent", job.error)
        self.assertFalse(self.record.exists(), "the process was never started")


class OtherCallers(unittest.TestCase):
    def test_the_advisor_sends_its_request_on_stdin(self):
        from types import SimpleNamespace as NS
        from form import advisor
        par = NS(key="w", label="Width", value=1, unit="mm", min=0, max=10, feature="body", doc="d" * 3000)
        recipe = NS(title="Box", features=[NS(id="body", label="Body", role="", doc="")], params=[par] * 6)
        seen = {}

        def run(cmd, **kw):
            seen.update(cmd=cmd, input=kw.get("input"))
            return NS(stdout=json.dumps({"structured_output": {"changes": [], "summary": "ok"}}), stderr="", returncode=0)
        cfg = {"models": {"cli": "claude", "default": "m", "specialist": "", "timeout_s": 5, "specialist_budget_usd": 1}}
        with mock.patch.object(advisor.shutil, "which", return_value="/x/claude"), \
                mock.patch.object(advisor.subprocess, "run", run):
            out = advisor.consult(cfg, recipe, {"w": 1}, {}, "make it wider", None)
        self.assertEqual(out["summary"], "ok")
        self.assertIn("make it wider", seen["input"])
        self.assertTrue(all(len(a) <= ARG_TEXT_MAX for a in seen["cmd"]), "nothing long on the command line")

    def test_form_chat_reads_the_message_from_stdin(self):
        import io
        sent = {}

        class Stop(Exception):
            pass

        def send(self, message, *a, **kw):
            sent["message"] = message
            raise Stop
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.object(chat.Chat, "send", send), mock.patch("sys.stdin", io.StringIO("long\nmessage")), \
                mock.patch("form.config.load", return_value={"data": {"dir": tmp}, "chat": {}}):
            with self.assertRaises(Stop):
                chat.main_chat(["-", "--json"])
        self.assertEqual(sent["message"], "long\nmessage")



class TurnNotes(unittest.TestCase):
    """Codex, Gemini, Antigravity, Qwen, OpenCode and Copilot have no system-prompt option: Form Studio's instructions
    open the first message of a session. What a later message adds (the beauty protocol for "make it premium") never
    reached them; Claude Code and Cursor got it with every message. Found in the agent audit."""

    def test_a_resumed_session_gets_what_this_message_adds(self):
        from form.agents.base import opening
        beauty = chat.beauty_protocol("Make it look premium and beautiful", None)
        self.assertTrue(beauty)
        first = Run(message="m1", system="SYS", turn=beauty)
        self.assertEqual(opening(first), "SYS\n\nm1")                 # the first message: the whole instructions
        later = Run(message="m2", system="SYS", turn=beauty, session="s1")
        self.assertEqual(opening(later), beauty.strip() + "\n\nm2")   # later: what this message adds, not all again
        plain = Run(message="m3", system="SYS", turn="", session="s1")
        self.assertEqual(opening(plain), "m3")


if __name__ == "__main__":
    unittest.main()
