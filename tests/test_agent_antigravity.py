"""Antigravity CLI (agy) as a chat agent (patch 1.0.2).

The stream parser is checked with recorded agy 1.5.23 output (tests/fixtures/agy: a live run up to the account's own
error, the unknown-model refusal, `agy models`) and with samples in the documented shape for what a live run has not
shown yet (reply text, tool steps, the result). The command line never carries Form Studio's instructions or the
message; a fake agy runs through chat's real spawn path, and a run that hangs after its reply (agy#318) ends with a
plain error instead of a chat that never finishes.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import chat  # noqa: E402
from form.agents import ADAPTERS, CLI_IDS, antigravity as agy, base  # noqa: E402
from form.agents.antigravity import Antigravity, AntigravityParser, fit_effort, parse_models  # noqa: E402
from form.agents.base import ARG_TEXT_MAX, Run, check_command_line, command_line_length  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"
FAKE = FIX / "fake_agy.py"
# the fake ends with a real answer: a bare "Done." after work is a stub reply, and Form Studio asks for the answer
DONE = 'Done: the box is rendered from the iso view, 40 x 30 x 20 mm at r01, and nothing is left open.'
SYSTEM = "Standing instructions for Form Studio. " * 540          # about 20,500 characters
MESSAGE = 'make a box "50 x 30" & a lid\nwith 2 mm walls'


def feed(lines) -> list[dict]:
    p = AntigravityParser()
    out = []
    for line in lines:
        out += p.feed(line if isinstance(line, str) else json.dumps(line))
    return out + p.finish()


def ev(kind, cid="c-1", **body):
    return {"event": kind, kind: dict({"conversation_id": cid}, **body)}


def wait(job, timeout=30):
    t0 = time.time()
    while job.state == "running" and time.time() - t0 < timeout:
        time.sleep(0.05)
    return job


class Registry(unittest.TestCase):
    def test_listed_as_a_cli_agent(self):
        self.assertIn("antigravity", CLI_IDS)
        a = ADAPTERS["antigravity"]
        self.assertEqual((a.label, a.cli, a.kind), ("Antigravity CLI (Google)", "agy", "cli"))
        self.assertIn("antigravity, gemini", Path(chat.__file__).read_text(encoding="utf-8"), "`form chat --agent` help")

    def test_status_without_the_cli(self):
        with mock.patch.object(Antigravity, "executable", return_value=None):
            st = ADAPTERS["antigravity"].status({})
        self.assertFalse(st["available"])
        self.assertIn("agy", st["why"])


class StreamParser(unittest.TestCase):
    def test_a_documented_reply(self):
        call = {"server_name": "form", "tool_name": "render", "arguments": {"project": "box", "view": "iso"}}
        out = feed([
            {"event": "init", "conversation_id": "c-1", "init": {"cwd": "/w", "tools": ["call_mcp_tool"],
                                                                 "permission_mode": "request-review", "model": "gemini-4-neon"}},
            ev("step_update", step_index=0, state="DONE", step_type="user_input"),
            ev("step_update", step_index=1, state="ACTIVE", step_type="agent_response", text_delta="Let me "),
            ev("step_update", step_index=1, state="ACTIVE", step_type="agent_response", text_delta="look."),
            ev("step_update", step_index=1, state="DONE", step_type="agent_response"),
            ev("step_update", step_index=2, state="ACTIVE", step_type="tool", tool_name="call_mcp_tool",
               tool_info={"name": "call_mcp_tool", "parameters": call}),
            ev("step_update", step_index=2, state="DONE", step_type="tool", tool_name="call_mcp_tool",
               tool_info={"name": "call_mcp_tool", "parameters": call,
                          "output": [{"type": "text", "text": "Rendered box."}]}),
            ev("step_update", step_index=3, state="DONE", step_type="tool", tool_name="view_file",
               tool_info={"name": "view_file", "parameters": {"path": "x"}, "error": {"type": "denied", "message": "Not allowed"}}),
            ev("step_update", step_index=4, state="ACTIVE", step_type="agent_response", text_delta="Here it is."),
            ev("step_update", step_index=4, state="DONE", step_type="agent_response"),
            {"event": "result", "result": {"conversation_id": "c-1", "status": "SUCCESS", "response": "Here it is.",
                                           "num_turns": 1, "usage": {"input_tokens": 10, "output_tokens": 4,
                                                                     "thinking_tokens": 1, "cache_read_tokens": 2,
                                                                     "total_tokens": 17}}},
        ])
        kinds = [e["t"] for e in out if e["t"] != "live"]
        self.assertEqual(kinds, ["start", "text", "tool", "result", "tool", "result", "text", "end"])
        start, text1, tool, res, tool2, res2, text2, end = [e for e in out if e["t"] != "live"]
        self.assertEqual((start["model"], start["session"]), ("gemini-4-neon", "c-1"))
        self.assertEqual(text1["text"], "Let me look.")
        self.assertEqual((tool["name"], tool["args"]), ("render", {"project": "box", "view": "iso"}))
        self.assertIn("view=iso", tool["input"])
        self.assertEqual((res["id"], res["ok"], res["full"]), (tool["id"], True, "Rendered box."))
        self.assertEqual((tool2["name"], res2["ok"], res2["text"]), ("view_file", False, "Not allowed"))
        self.assertEqual(text2["text"], "Here it is.", "the result's response is not said twice")
        self.assertIsNone(end["error"])
        self.assertEqual((end["turns"], end["session"]), (2, "c-1"))
        self.assertEqual(chat._tokens(end), 16)
        live = [e["live"] for e in out if e["t"] == "live" and e["live"]]
        self.assertEqual(live[1]["text"], "Let me look.", "reply text streams live")

    def test_the_response_when_no_step_carried_text(self):
        out = feed([ev("init"), {"event": "result", "result": {"conversation_id": "c-1", "status": "SUCCESS",
                                                               "response": "Only here."}}])
        self.assertEqual([e["text"] for e in out if e["t"] == "text"], ["Only here."])

    def test_recorded_account_error(self):
        lines = (FIX / "agy" / "api_disabled.jsonl").read_text(encoding="utf-8").splitlines()
        out = feed(lines)
        self.assertEqual([e["t"] for e in out], ["start", "end"])
        end = out[-1]
        self.assertIn("Agent Platform API has not been used", end["error"])
        self.assertEqual(end["session"], "8d099e07-b4e6-4f6a-be8a-f1bc181afb77")
        card = ADAPTERS["antigravity"].explain(end["error"])
        self.assertEqual(card["kind"], "signin")
        self.assertIn("example-project", card["message"])
        self.assertTrue(card["link"].startswith("https://console.developers.google.com/apis/api/aiplatform"))
        self.assertIn(card["link"], card["hint"])
        stderr = (FIX / "agy" / "api_disabled.stderr").read_text(encoding="utf-8")
        self.assertEqual(ADAPTERS["antigravity"].explain(stderr)["kind"], "signin", "the stderr form too")

    def test_recorded_unknown_model(self):
        out = feed((FIX / "agy" / "unknown_model.jsonl").read_text(encoding="utf-8").splitlines())
        self.assertEqual([e["t"] for e in out], ["end"])
        self.assertIsNone(out[0]["session"], "no conversation was made")
        self.assertTrue(chat._model_unavailable(out[0]["error"]), "chat moves the conversation to another model")

    def test_other_statuses_and_junk(self):
        for status, word in (("CANCELED", "cancelled"), ("WAITING", "approval"), ("INVALID", "INVALID")):
            out = feed([{"event": "result", "result": {"status": status}}])
            self.assertIn(word, out[-1]["error"])
        self.assertEqual(feed(["not json", "[]", '{"event": "something_new"}', ""]), [])

    def test_known_errors(self):
        a = ADAPTERS["antigravity"]
        self.assertEqual(a.explain("error getting token source: You are not logged into Antigravity.")["kind"], "signin")
        self.assertEqual(a.explain("authentication required")["kind"], "signin")
        self.assertIn("effort", a.explain('invalid model selection (--model "gemini-4-carbon" --effort "max"): '
                                          'gemini-4-carbon has no "max" effort')["message"])
        self.assertIn("agy usage", a.explain("RESOURCE_EXHAUSTED (code 429): quota")["hint"])
        self.assertIsNone(a.explain("something else"))

    def test_silence_limit(self):
        p = AntigravityParser(stall_s=300)
        p.feed(json.dumps(ev("init")))
        self.assertEqual(p.silence_limit(), 300)
        p.feed(json.dumps(ev("step_update", step_index=2, state="ACTIVE", step_type="tool",
                             tool_info={"name": "call_mcp_tool", "parameters": {"server_name": "form", "tool_name": "ask_user"}})))
        self.assertIsNone(p.silence_limit(), "a tool may take as long as it needs (ask_user waits for a person)")
        p.feed(json.dumps(ev("step_update", step_index=2, state="DONE", step_type="tool",
                             tool_info={"name": "call_mcp_tool", "output": "ok"})))
        self.assertEqual(p.silence_limit(), 300)
        p.feed(json.dumps({"event": "result", "result": {"status": "SUCCESS"}}))
        self.assertIsNone(p.silence_limit())
        with mock.patch.dict(os.environ, {"FORM_AGY_STALL_S": "7"}):
            self.assertEqual(AntigravityParser().silence_limit(), 7)
        self.assertIsNone(base.Parser().silence_limit(), "other agents get no watch")


class Models(unittest.TestCase):
    def test_agy_models_output(self):
        rows = parse_models((FIX / "agy" / "models.txt").read_text(encoding="utf-8"))
        by = {r["id"]: r for r in rows}
        self.assertEqual(by["gemini-4-neon"]["efforts"], ["low", "medium", "high", "xhigh"])
        self.assertEqual(by["gemini-4-neon"]["label"], "Gemini 4 Neon")
        self.assertEqual(by["gemini-3.1-pro"]["efforts"], ["low", "high"])
        self.assertEqual(by["gemini-pro-orchestrator"]["efforts"], [])
        self.assertNotIn("gemini-4-neon-high", by)
        self.assertFalse(any("Fetching" in r["id"] for r in rows))

    def test_model_list_and_labels(self):
        a = Antigravity()
        agy._LISTS["/x/agy"] = parse_models((FIX / "agy" / "models.txt").read_text(encoding="utf-8"))
        self.addCleanup(agy._LISTS.pop, "/x/agy", None)
        with mock.patch.object(agy, "home", return_value=Path(tempfile.mkdtemp())):
            ms = a.models({}, "/x/agy")
        self.assertEqual(ms[0]["id"], "default")
        self.assertIn("gemini-4-carbon", [m["id"] for m in ms])
        self.assertEqual(a.efforts({}, "/x/agy"), ["low", "medium", "high", "xhigh", "max"])
        self.assertEqual(a.model_label("gemini-4-neon-high"), "Gemini 4 Neon (high)")
        self.assertEqual(a.model_label("gemini-4-carbon"), "Gemini 4 Carbon")

    def test_fit_effort(self):
        self.assertEqual(fit_effort("xhigh", ("low", "medium", "high")), "high")
        self.assertEqual(fit_effort("medium", ("low", "high")), "low")
        self.assertEqual(fit_effort("high", ()), "")
        self.assertEqual(fit_effort("", ("low",)), "")
        self.assertEqual(fit_effort("max", ("low", "medium", "high", "xhigh", "max")), "max")


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = self.tmp / "home"
        self.home.mkdir()
        p = mock.patch.object(agy, "home", return_value=self.home / ".gemini" / "antigravity-cli")
        p.start()
        self.addCleanup(p.stop)
        agy._LISTS["/x/agy"] = parse_models((FIX / "agy" / "models.txt").read_text(encoding="utf-8"))
        self.addCleanup(agy._LISTS.pop, "/x/agy", None)

    def run_for(self, **kw):
        d = Path(tempfile.mkdtemp(dir=self.tmp))
        (d / "conv").mkdir()
        (d / "scratch").mkdir()
        kw.setdefault("message", MESSAGE)
        return Run(system=SYSTEM, cwd=d / "conv", scratch=d / "scratch",
                   mcp={"command": "/x/form-mcp", "args": ["--no-bench"], "env": {"FORM_DATA": "/d"}},
                   tool_timeout_s=1500, **kw)

    def test_no_long_text_on_the_command_line(self):
        for kw in ({}, {"session": "c-1", "model": "gemini-4-neon", "effort": "high"},
                   {"message": "x" * 25000}):
            run = self.run_for(**kw)
            cmd = Antigravity().command(run, "/x/agy")
            self.assertLessEqual(max(len(c) for c in cmd), ARG_TEXT_MAX)
            joined = "\n".join(cmd)
            self.assertNotIn("Standing instructions", joined)
            self.assertNotIn(run.message[:40], joined)
            self.assertNotIn("-p", cmd, "stream-json input mode ignores -p")
            with mock.patch.object(base.os, "name", "nt"):
                check_command_line(cmd, "Antigravity CLI")
                self.assertLess(command_line_length(cmd), 2000)
            lines = run.stdin.splitlines()
            self.assertEqual(len(lines), 1, "one NDJSON user event, then stdin closes")
            event = json.loads(lines[0])
            self.assertEqual(event["event"], "user")
            if kw.get("session"):
                self.assertEqual(event["message"]["content"], run.message, "a resumed conversation has the instructions")
            else:
                self.assertEqual(event["message"]["content"], SYSTEM + "\n\n" + run.message)

    def test_flags_mcp_and_permissions(self):
        run = self.run_for(model="gemini-4-neon", effort="max", session="c-1", files=[Path("/a.png")])
        cmd = Antigravity().command(run, "/x/agy")
        self.assertEqual(cmd[:5], ["/x/agy", "--input-format", "stream-json", "--output-format", "stream-json"])
        self.assertEqual(cmd[cmd.index("--model") + 1], "gemini-4-neon")
        self.assertEqual(cmd[cmd.index("--effort") + 1], "xhigh", "max is not offered for Neon: the next one down")
        self.assertEqual(cmd[cmd.index("--conversation") + 1], "c-1")
        mcp = json.loads((run.cwd / ".agents" / "mcp_config.json").read_text(encoding="utf-8"))
        self.assertEqual(mcp["mcpServers"]["form"], {"command": "/x/form-mcp", "args": ["--no-bench"],
                                                     "env": {"FORM_DATA": "/d"}, "timeoutSeconds": 1500})
        settings = json.loads(Path(cmd[cmd.index("--settings") + 1]).read_text(encoding="utf-8"))
        self.assertTrue(Path(cmd[cmd.index("--settings") + 1]).is_relative_to(run.scratch))
        perms = settings["permissions"]
        self.assertIn("mcp(form/*)", perms["allow"])
        self.assertIn("read_url(*)", perms["allow"])
        self.assertIn("read_file(" + run.cwd.as_posix() + ")", perms["allow"])
        for rule in ("command(*)", "write_file(*)"):
            self.assertIn(rule, perms["deny"])
        self.assertEqual(settings["toolPermission"], "request-review", "the user's always-proceed is not used")
        self.assertFalse((self.home / ".gemini").exists(), "nothing written to the user's Antigravity folders")

    def test_no_web_and_efforts_per_model(self):
        run = self.run_for(web=False, model="gemini-4-neon-high", effort="low")
        cmd = Antigravity().command(run, "/x/agy")
        self.assertNotIn("--effort", cmd, "a suffixed model id conflicts with --effort")
        perms = json.loads(Path(cmd[cmd.index("--settings") + 1]).read_text(encoding="utf-8"))["permissions"]
        self.assertIn("read_url(*)", perms["deny"])
        cmd = Antigravity().command(self.run_for(model="gemini-pro-orchestrator", effort="high"), "/x/agy")
        self.assertNotIn("--effort", cmd, "--effort is not supported for the orchestrator")
        cmd = Antigravity().command(self.run_for(effort="xhigh"), "/x/agy")
        self.assertEqual(cmd[cmd.index("--effort") + 1], "high", "Default: an effort every family offers")
        self.assertNotIn("--model", cmd)


class SignIn(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        for p in (mock.patch.object(Path, "home", return_value=self.home),
                  mock.patch.dict(os.environ, {"HOME": str(self.home), "USERPROFILE": str(self.home),
                                               "FORM_HOST_HOME": str(self.home)})):   # a test run is isolated
            p.start()
            self.addCleanup(p.stop)
        self.dir = self.home / ".gemini" / "antigravity-cli"

    def write(self, rel, data):
        f = self.dir / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def signin(self):
        return Antigravity().signin({}, "/x/agy")

    def test_never_run(self):
        s = self.signin()
        self.assertIs(s["signed_in"], False)
        self.assertIn("Press Sign in", s["how"])          # Form Studio's own button, not a terminal command

    def test_google_account(self):
        self.write("cache/onboarding.json", {"consumerOnboardingComplete": True, "onboardingComplete": True,
                                             "previousAuthMethod": "oauth"})
        s = self.signin()
        self.assertIs(s["signed_in"], True)
        self.assertIn("Google account", s["how"])

    def test_cloud_project(self):
        self.write("cache/onboarding.json", {"consumerOnboardingComplete": False, "enterpriseOnboardingComplete": True,
                                             "onboardingComplete": False, "previousAuthMethod": "gcp"})
        self.write("cache/default_project_id.txt", "my-project\n")
        s = self.signin()
        self.assertIs(s["signed_in"], True)
        self.assertIn("Google Cloud project", s["how"])
        self.assertNotIn("my-project", s["how"], "agy's cached default project is not always the billed one")

    def test_onboarding_not_finished(self):
        self.write("cache/onboarding.json", {"consumerOnboardingComplete": False, "onboardingComplete": False})
        self.assertIs(self.signin()["signed_in"], False)

    def test_api_key(self):
        self.write("settings.json", {"modelProvider": "gemini"})
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            self.assertIs(self.signin()["signed_in"], False)
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            self.assertIs(self.signin()["signed_in"], True)


class FakeAgy(Antigravity):
    """Antigravity's real command line, run by tests/fixtures/fake_agy.py instead of agy."""

    def __init__(self, record: Path, mode: str):
        self.record, self.mode = record, mode

    def executable(self, cfg):
        return sys.executable

    def command(self, run, exe):
        cmd = super().command(run, exe)
        return [sys.executable, str(FAKE), str(self.record), self.mode] + cmd[1:]


class ChatSpawn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir()
        self.record = Path(self.tmp.name) / "record.json"

    def chat_with(self, mode, model="default"):
        a = FakeAgy(self.record, mode)
        cfg = {"chat": {"agent": a.id, "model": model, "effort": "", "auto_effort": False},
               "_path": str(Path(self.tmp.name) / "studio.toml")}
        return chat.Chat(cfg, self.data, "/nonexistent/form-mcp", adapters={a.id: a})

    def items(self, c, job):
        return c.conversation(job.conversation)["items"]

    def test_a_reply_through_the_real_spawn_path(self):
        c = self.chat_with("reply")
        long = "Please read this spec. ü\n" + "x" * 30000
        job = wait(c.send(long, ask=False))
        self.assertEqual(job.state, "done", job.error)
        rec = json.loads(self.record.read_text(encoding="utf-8"))
        self.assertEqual(len(rec["events"]), 1)
        content = rec["events"][0]["message"]["content"]
        self.assertIn(long, content, "the whole message, on stdin")
        self.assertIn("Form Studio", content.split(long)[0], "Form Studio's instructions open the first message")
        self.assertTrue(all(len(a) < 1000 for a in rec["argv"]))
        items = self.items(c, job)
        self.assertEqual([e["text"] for e in items if e["t"] == "text"], [f"Got {len(content)} characters.", DONE])
        tools = [e for e in items if e["t"] == "tool"]
        self.assertEqual([t["name"] for t in tools], ["render"])
        self.assertTrue(any(e["t"] == "result" and e.get("ok") for e in items))
        self.assertEqual(job.session, "11111111-2222-3333-4444-555555555555")
        conv = self.data / ".conversations"
        self.assertTrue(list(conv.rglob(".agents/mcp_config.json")), "the MCP config is in the conversation's folder")
        # the next message resumes the same agy conversation, with the message only
        job2 = wait(c.send("and a lid", conversation=job.conversation, ask=False))
        self.assertEqual(job2.state, "done", job2.error)
        rec = json.loads(self.record.read_text(encoding="utf-8"))
        argv = rec["argv"]
        self.assertEqual(argv[argv.index("--conversation") + 1], "11111111-2222-3333-4444-555555555555")
        content = rec["events"][0]["message"]["content"]
        self.assertIn("and a lid", content)
        self.assertLess(len(content), len(long), "a resumed conversation gets the message, not the instructions again")

    def test_a_hang_becomes_a_plain_error(self):
        c = self.chat_with("hang")
        t0 = time.time()
        with mock.patch.dict(os.environ, {"FORM_AGY_STALL_S": "1.5"}), mock.patch.object(chat, "STALL_POLL_S", 0.2):
            job = wait(c.send("make a box", ask=False), timeout=40)
        self.assertEqual(job.state, "failed")
        self.assertLess(time.time() - t0, 30, "stopped by the watch, not by the fake's own end")
        errs = [e for e in self.items(c, job) if e["t"] == "error"]
        self.assertEqual(len(errs), 1, errs)
        self.assertEqual(errs[0]["kind"], "stalled")
        self.assertRegex(errs[0]["text"], r"Antigravity CLI \(Google\) sent nothing for [\d.]+ seconds")
        self.assertIn("Send the message again", errs[0]["hint"])
        self.assertIn("Stop a silent agent after", errs[0]["hint"], "where to give a long request more time")
        texts = [e["text"] for e in self.items(c, job) if e["t"] == "text"]
        self.assertEqual(texts[-1], DONE, "what it said before the hang is kept")

    def test_the_quiet_limit_comes_from_settings(self):
        c = self.chat_with("hang")
        c.cfg["chat"]["quiet_limit_s"] = 1.5                     # Settings › Agents › Stop a silent agent after
        env = {k: v for k, v in os.environ.items() if k != "FORM_AGY_STALL_S"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(chat, "STALL_POLL_S", 0.2):
            job = wait(c.send("make a box", ask=False), timeout=40)
        self.assertEqual(job.state, "failed")
        self.assertEqual([e["kind"] for e in self.items(c, job) if e["t"] == "error"], ["stalled"])

    def test_the_account_error_is_a_card(self):
        c = self.chat_with("apierror")
        job = wait(c.send("make a box", ask=False))
        self.assertEqual(job.state, "failed")
        errs = [e for e in self.items(c, job) if e["t"] == "error"]
        self.assertEqual(len(errs), 1, errs)
        self.assertEqual(errs[0]["kind"], "signin")
        self.assertIn("Agent Platform API is not turned on", errs[0]["text"])
        self.assertTrue(errs[0]["link"].startswith("https://console.developers.google.com/"))
        self.assertNotIn("then retry", errs[0]["text"], "the CLI's raw words are not the card")


if __name__ == "__main__":
    unittest.main()
