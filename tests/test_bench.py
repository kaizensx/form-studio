"""The benchmark harness (form/bench): own suites as rows, Parametric CAD Bench v3 plumbing with the stand-in agent,
the leaderboard's scoring rule, the publish page, and scorer parity on real tasks when they and Docker are here.

The fixture task (tests/fixtures/cadbench/fixture-block) has a Harbor task's layout and is not a CAD Bench task.
Scorer parity needs FORM_CADBENCH_TASKS (a `harbor download` export) and a running Docker; it is skipped otherwise.
"""
import json
import re
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path, PureWindowsPath
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import bench  # noqa: E402
from form.bench import cadbench, publish, suites  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "cadbench"


class Aggregate(unittest.TestCase):
    """The leaderboard's rule (cad-bench-submission CONTRIBUTING.md): failures count zero, mode means over 30/30/40."""

    def test_missing_rewards_count_zero_and_modes_use_their_counts(self):
        trials = ([{"mode": "create", "reward": 1.0}] * 3 + [{"mode": "create", "reward": None}] * 27
                  + [{"mode": "create_edit", "reward": 0.5}] * 30 + [{"mode": "image_to_cad", "reward": 0.0}] * 40)
        s = cadbench.aggregate(trials, {"create": 30, "create_edit": 30, "image_to_cad": 40})
        self.assertTrue(s["complete"])
        self.assertEqual(s["errors"], 27)
        self.assertAlmostEqual(s["mean_reward"], (3 * 1.0 + 30 * 0.5) / 100)
        self.assertAlmostEqual(s["modes"]["create"]["mean_reward"], 0.1)
        self.assertAlmostEqual(s["modes"]["create_edit"]["mean_reward"], 0.5)
        self.assertEqual(s["perfect"], 3)

    def test_a_subset_says_so(self):
        s = cadbench.aggregate([{"mode": "create", "reward": 0.4}])
        self.assertFalse(s["complete"])
        self.assertEqual(s["modes"]["create"]["mean_reward"], 0.4)


class Readiness(unittest.TestCase):
    """--check runs nothing and says what blocks a score; a run with a model needs --yes."""

    def test_a_model_run_names_its_cap_and_what_blocks_it(self):
        r = cadbench.readiness(None, "claude-code", "", 10.0, docker_exe="", which=lambda n: None, sandbox="host")
        self.assertFalse(r["ready"])
        ids = {x["id"] for x in r["rows"] if not x["ok"]}
        self.assertTrue({"tasks", "docker", "agent", "model"} <= ids)
        # in the task's container the agent's CLI and FreeCAD come from the image: Docker is what they need
        r = cadbench.readiness(None, "claude-code", "", 10.0, docker_exe="", which=lambda n: None)
        ids = {x["id"] for x in r["rows"] if not x["ok"]}
        self.assertTrue({"tasks", "docker", "freecad", "model"} <= ids)
        self.assertEqual(cadbench.readiness(None, "oracle", docker_exe="/d", which=lambda n: None)["spend_cap_usd"], 0.0)
        self.assertEqual(r["spend_cap_usd"], 1000.0)                    # $10 a task, the published 100 tasks
        self.assertIn("--yes", r["spend_note"])

    def test_ready_with_tasks_docker_agent_and_model(self):
        with mock.patch("form.cad_bridges.find_freecad", return_value="/opt/freecadcmd"):
            r = cadbench.readiness(FIXTURES, "claude-code", "m1", 2.5, docker_exe="/usr/bin/docker",
                                   which=lambda n: "/usr/bin/" + n)
        self.assertTrue(r["ready"], r["blocks"])
        self.assertEqual((r["tasks"], r["spend_cap_usd"]), (1, 2.5))

    def test_the_standin_spends_nothing(self):
        r = cadbench.readiness(FIXTURES, "standin", docker_exe="/usr/bin/docker", which=lambda n: None)
        self.assertEqual(r["spend_cap_usd"], 0.0)
        self.assertTrue(r["standin"])

    def test_a_model_run_without_yes_is_refused_before_anything_runs(self):
        with mock.patch.object(cadbench, "run", side_effect=AssertionError("must not run")), \
                mock.patch("sys.stdout", new_callable=__import__("io").StringIO) as out:
            code = bench.main_cli(["cadbench", "--tasks", str(FIXTURES), "--model", "m1", "--no-publish"])
        self.assertEqual(code, 2)
        self.assertIn("--yes", out.getvalue())


class Tasks(unittest.TestCase):
    def test_modes_and_prompt(self):
        tasks = cadbench.find_tasks(FIXTURES)
        self.assertEqual([t.name for t in tasks], ["fixture-block"])
        self.assertEqual(cadbench.mode_of(tasks[0]), "create")
        ws = Path("/tmp/trial/app")
        p = cadbench.prompt_for(tasks[0], ws, "/opt/freecadcmd")          # the host path (development only)
        self.assertNotIn("`/app/", p)
        self.assertIn("/tmp/trial/app/answer.py", p)
        self.assertIn("block_length = 40.0 mm", p)              # the published text is kept
        self.assertIn("/opt/freecadcmd", p)
        # in the task's container: the frozen preamble, then instruction.md exactly as published
        c = cadbench.prompt_for(tasks[0])
        text = (tasks[0] / "instruction.md").read_text(encoding="utf-8")
        self.assertEqual(c, cadbench.PREAMBLE.format(folder="/app") + text)

    def test_the_preamble_is_neutral_and_frozen(self):
        """H5: where the folder is, that Form Studio's tools are there, that nobody answers, that the task is the
        contract. Nothing else: no chat product prompt, no route, no scoring thresholds, no feature advice, no task."""
        import hashlib
        pre = cadbench.PREAMBLE.format(folder="/app")
        self.assertEqual(cadbench.PREAMBLE_SHA256, hashlib.sha256(cadbench.PREAMBLE.encode()).hexdigest())
        for must in ("/app", "Form Studio", "mcp__form__", "Nobody will answer", "whole contract"):
            self.assertIn(must, pre)
        banned = ["freecad_partdesign", "partdesign", "as you would for a person", "reply briefly", "suggest_replies",
                  "no shell", "looking at form studio", "threshold", "face count", "faces", "vertex", "bounding box",
                  "obb", "icp", "10%", "50%", "0.1 mm", "failure budget", "spec.json", "param_check", "reference",
                  "validator", "verifier", "grader", "score", "reward", "pad", "pocket", "revolution", "groove",
                  "fillet", "chamfer", "sketch", "body", "feature tree", "freecad", "export", "frozen", "zoom", "crop",
                  "image", "drawing", "check your", "verify", "simplif", "detail", "freecad-", "cad bench",
                  "benchmark", "leaderboard"]
        low = pre.lower()
        for b in banned:
            self.assertNotRegex(low, r"(?<![a-z])" + re.escape(b), f"banned phrase in the preamble: {b!r}")
        self.assertNotRegex(pre, r"[0-9a-f]{10}")                            # no task id
        self.assertLess(len(pre), 600)

    def test_unknown_or_unwired_agents_are_refused(self):
        with self.assertRaises(cadbench.BenchError):
            cadbench.adapter_for("nobody")
        with self.assertRaises(cadbench.BenchError):
            cadbench.adapter_for("codex")


class ClaudeCommand(unittest.TestCase):
    def test_extra_tools_reach_the_allowed_list(self):
        from form.agents.base import Run
        from form.agents.claude import Claude
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        try:
            run = Run(message="m", scratch=tmp, cwd=tmp, mcp={"command": "x"}, web=False,
                      extra_tools=["Write(//w/**)", "Bash(/fc:*)"])
            cmd = Claude().command(run, "/nonexistent/claude")
            tools = cmd[cmd.index("--tools") + 1].split(",")
            allowed = cmd[cmd.index("--allowedTools") + 1].split(",")
            self.assertIn("Write", tools)
            self.assertIn("Bash", tools)
            self.assertIn("Write(//w/**)", allowed)
            self.assertIn("Bash(/fc:*)", allowed)
            self.assertNotIn("Bash", allowed)                    # only the rule, never the bare tool
            plain = Claude().command(Run(message="m", scratch=tmp, cwd=tmp, mcp={"command": "x"}), "/nonexistent/claude")
            self.assertNotIn("Bash", plain[plain.index("--tools") + 1].split(","))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ClaudeSandboxed(unittest.TestCase):
    """H1/H2: inside the task's container Claude Code gets its own tools, an unrestricted shell, edits accepted in the
    folder by an absolute rule, no chat system prompt and no --restricted (which would remove the shell and confine
    reads)."""

    def test_command_in_the_container(self):
        from form.agents.base import Run
        from form.agents.claude import Claude
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        run = Run(message="m", system="", scratch=tmp, cwd=Path("/app"), mcp={"command": "x"}, web=False,
                  sandboxed=True, permission_mode="acceptEdits", effort="max", model="m1",
                  cli_help="--effort <level> (low, medium, high, xhigh, max)\n--restricted")
        cmd = Claude().command(run, "claude")
        allowed = cmd[cmd.index("--allowedTools") + 1].split(",")
        for rule in ("Bash", "Read", "Write(//app/**)", "Edit(//app/**)", "mcp__form__*"):
            self.assertIn(rule, allowed)
        self.assertEqual(cmd[cmd.index("--permission-mode") + 1], "acceptEdits")
        self.assertNotIn("--restricted", cmd)
        self.assertNotIn("--append-system-prompt", cmd)
        self.assertNotIn("--tools", cmd)                                  # the CLI's own tools, as they come
        self.assertEqual(cmd[cmd.index("--effort") + 1], "max")
        with self.assertRaises(ValueError):
            Claude().command(Run(message="m", scratch=tmp, cwd=Path("app"), mcp={}, sandboxed=True), "claude")

    def test_host_rules_are_absolute_even_from_a_relative_out(self):
        """The bug of the first run: `--out out` gave `Write(/out/trials/<id>/app/**)`, which matched nothing."""
        cwd = os.getcwd()
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        try:
            os.chdir(tmp)
            rules = cadbench.rules_for(Path("out/trials/t1/app"), "/fc")
        finally:
            os.chdir(cwd)
        real = (tmp.resolve() / "out/trials/t1/app").as_posix()
        if real[1:2] == ":":                                            # Windows: C:/x is /c/x to Claude Code
            real = "/" + real[0].lower() + real[2:]
        real = "/" + real
        self.assertIn(f"Write({real}/**)", rules)
        self.assertIn(f"Edit({real}/**)", rules)
        self.assertTrue(all(r.startswith(("Read(//", "Write(//", "Edit(//", "Bash(")) for r in rules), rules)


    def test_a_windows_drive_is_its_first_folder(self):
        """Claude Code matches C:\\x as /c/x, so the rule is //c/x/** (the first Windows nightly gave /C:/x)."""
        with mock.patch.object(cadbench.Path, "resolve", lambda self: PureWindowsPath("C:/Users/r/out/trials/t1/app")):
            rules = cadbench.rules_for(Path("out/trials/t1/app"), None)
        self.assertEqual(rules[1], "Write(//c/Users/r/out/trials/t1/app/**)")


def _trajectory(path: Path, calls: list) -> None:
    """A stream-json trajectory shaped like Claude Code's: tool_use, tool_result, and the result's denials."""
    lines = [{"type": "system", "subtype": "init", "cwd": "/app"}]
    denied = []
    for i, (tool, inp, refused) in enumerate(calls):
        lines.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{i}", "name": tool,
                                                                    "input": inp}]}})
        text = ("Claude requested permissions to write to x, but you haven't granted it yet." if refused else "ok")
        lines.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}",
                                                               "is_error": refused, "content": text}]}})
        if refused:
            denied.append({"tool_name": tool, "tool_use_id": f"t{i}", "tool_input": inp})
    lines.append({"type": "result", "total_cost_usd": 0.0, "num_turns": 1, "permission_denials": denied})
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")


class PermissionSelfTest(unittest.TestCase):
    """H1: a refused file tool inside the trial folder (or a refused shell command in the container) breaks the trial:
    it is listed to run again and never counted as the agent's zero."""

    def test_denials_inside_the_folder_fail_the_trial(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "trajectory.jsonl"
            _trajectory(t, [("Write", {"file_path": "/app/answer.py"}, True),
                            ("Write", {"file_path": "/etc/x"}, True),
                            ("Edit", {"file_path": "answer.py"}, True),
                            ("Bash", {"command": "freecadcmd answer.py"}, True),
                            ("Write", {"file_path": "/app/ok.py"}, False)])
            found = cadbench.denials(t)
            self.assertEqual(len(found), 4)
            inside = cadbench.denials_inside(found, "/app", cwd="/app", shell_free=True)
            self.assertEqual(sorted(d["tool"] for d in inside), ["Bash", "Edit", "Write"])
            self.assertEqual(len(cadbench.denials_inside(found, "/app", cwd="/app")), 2)
            # the agent's paths are compared as the agent names them on every host, never with the host's os.path
            win = [{"tool": "Write", "path": "C:\\Users\\r\\trial\\app\\a.py"}, {"tool": "Edit", "path": "b.py"},
                   {"tool": "Write", "path": "c:/Users/r/trial/other.py"}, {"tool": "Write", "path": "../escape.py"}]
            self.assertEqual([d["path"] for d in cadbench.denials_inside(win, "C:/Users/r/trial/app",
                                                                          cwd="C:/Users/r/trial/app")],
                             ["C:\\Users\\r\\trial\\app\\a.py", "b.py"])
            row = {"agent": {"denials_inside": inside}, "reward": 0.0}
            self.assertIn("harness", cadbench._invalid(row))
            self.assertIsNone(cadbench._invalid({"agent": {"denials_inside": []}}))

    def test_a_clean_trajectory_has_none(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "trajectory.jsonl"
            _trajectory(t, [("Write", {"file_path": "/app/answer.py"}, False), ("Bash", {"command": "ls"}, False)])
            self.assertEqual(cadbench.denials(t), [])


class AgentImage(unittest.TestCase):
    """H2: the agent image is the task's own environment Dockerfile, with only the lines that bake the task's files
    into /app taken out (they are copied in when the trial starts)."""

    def test_split_keeps_everything_but_the_task_files(self):
        from form.bench import container
        text = ("FROM base@sha256:abc\nRUN mamba install freecad=1.1.0\nWORKDIR /app\nCOPY LICENSES/ /app/LICENSES/\n"
                "RUN apt-get install tesseract-ocr\n# The engineering drawing is the agent's only spec.\n"
                "COPY 066c381c7c.png /app/066c381c7c.png\n")
        body, own = container.split_dockerfile(text)
        self.assertEqual(own, ["066c381c7c.png"])
        self.assertNotIn("066c381c7c.png /app", body)
        self.assertIn("COPY LICENSES/ /app/LICENSES/", body)
        self.assertIn("RUN mamba install freecad=1.1.0", body)
        full = container.agent_dockerfile(text, "1.2.3")
        self.assertTrue(full.startswith("# ----") and "FROM base@sha256:abc\n" in full)
        self.assertIn("@anthropic-ai/claude-code@1.2.3", full)
        self.assertNotIn("tests/", full)
        self.assertNotIn("solution", full)
        self.assertNotIn("grader", full)

    def test_task_files_are_the_environment_files(self):
        from form.bench import container
        names = [p.name for p in container.task_files(FIXTURES / "fixture-block")]
        self.assertEqual(names, ["note.txt"])



class DockerClientEnv(unittest.TestCase):
    """The container's environment reaches `docker exec` without breaking the docker client: HOME=/home/agent set
    for the container once became the client's HOME too, so it lost its context (Colima, Docker Desktop) and every
    exec failed with "failed to connect to the docker API". Secrets still never go on the command line."""

    def test_client_variables_inline_secrets_by_name(self):
        from form.bench import container
        with mock.patch.dict(os.environ, {"HOME": "/Users/me", "DOCKER_HOST": "unix:///colima.sock"}):
            args, env = container.env_args({"HOME": "/home/agent", "ANTHROPIC_API_KEY": "sk-secret", "FORM_DATA": "/d"})
        self.assertIn("HOME=/home/agent", args)
        self.assertEqual(env["HOME"], "/Users/me")                       # the client keeps its own
        self.assertEqual(env["DOCKER_HOST"], "unix:///colima.sock")
        self.assertIn("ANTHROPIC_API_KEY", args)
        self.assertNotIn("sk-secret", " ".join(args))                     # the key only in the client's environment
        self.assertEqual(env["ANTHROPIC_API_KEY"], "sk-secret")
        self.assertEqual(env["FORM_DATA"], "/d")
        self.assertEqual(container.env_args({}), ([], None))

@unittest.skipUnless(os.environ.get("FORM_CADBENCH_CONTAINER") and os.environ.get("FORM_CADBENCH_TASKS")
                     and cadbench.docker(),
                     "needs Docker, FORM_CADBENCH_TASKS and FORM_CADBENCH_CONTAINER=1 (builds the agent image: minutes, "
                     "several GB)")
class StandInInTheContainer(unittest.TestCase):
    """H2/H6/H9 end to end without a model: the stand-in in the task's environment image (FreeCAD 1.1.0), Form
    Studio's MCP server beside it, no network, the isolation search clean, no refused call, answer.py run again
    alone. The verifier is replaced by a check of the files (ScorerParity runs the real one)."""

    def test_a_real_task(self):
        out = Path(tempfile.mkdtemp(prefix="form-bench-ctest-"))
        self.addCleanup(shutil.rmtree, out, True)

        def fake_score(task, trial, meta, app=None, ver=None):
            app = Path(app or trial / "app")
            return {"reward": 0.5 if (app / "answer.FCStd").is_file() else 0.0, "details": {}}

        with mock.patch.object(cadbench, "score", fake_score):
            tasks = Path(os.environ["FORM_CADBENCH_TASKS"])
            first = next(t for t in cadbench.stratified(cadbench.find_tasks(tasks)) if cadbench.mode_of(t) == "create")
            res = cadbench.run(tasks, "standin", ids=[first.name], out=out, timeout=900)
        t = res["trials"][0]
        trial = out / "trials" / first.name
        self.assertIsNone(t.get("invalid"), t)
        self.assertTrue(json.loads((trial / "isolation.json").read_text())["clean"])
        self.assertEqual(t["agent"]["denials"], 0)
        self.assertIn("create_design", t["agent"]["form_tools"])
        self.assertEqual(t["reward_as_left"], 0.5)
        self.assertIn("clean", t)
        self.assertEqual(res["network"], "none")
        self.assertTrue((trial / "tool_timings.json").is_file())
        self.assertGreater((t["agent"].get("mcp_peak") or {}).get("tree_bytes", 0), 0)


class StandInPlumbing(unittest.TestCase):
    """The stand-in agent through the real harness: Form Studio's MCP server, an isolated data folder, FreeCAD when
    installed. The scorer is replaced by a check of the files (the real one needs Docker; see ScorerParity)."""

    def test_one_task_end_to_end(self):
        out = Path(tempfile.mkdtemp(prefix="form-bench-test-"))
        self.addCleanup(shutil.rmtree, out, True)
        seen = {}

        def fake_score(task, trial, meta, app=None, ver=None):
            seen["files"] = sorted(p.name for p in (trial / "app").iterdir())
            return {"reward": 0.25 if (trial / "app" / "answer.py").is_file() else 0.0, "details": {"score": 0.25}}

        try:
            with mock.patch.object(cadbench, "score", fake_score), \
                    mock.patch.dict(os.environ, {"FORM_UITEST_AGENT": ""}):
                res = cadbench.run(FIXTURES, "standin", out=out, timeout=600, sandbox="host")
            t = res["trials"][0]
            self.assertTrue(res["standin"])
            self.assertEqual(t["reward"], 0.25)
            self.assertEqual(t["agent"]["exit"], 0)
            self.assertIn("create_design", t["agent"]["form_tools"])        # it went through Form Studio's MCP server
            self.assertIn("note.txt", seen["files"])                         # the environment files, nothing else
            self.assertNotIn("SECRET.txt", seen["files"])
            self.assertNotIn("Dockerfile", seen["files"])
            trial = out / "trials" / "fixture-block"
            self.assertTrue((trial / "trajectory.jsonl").is_file())
            self.assertTrue(any((trial / "form-data").iterdir()))           # the design landed in the trial's data
            self.assertTrue((out / "results.json").is_file())
            if cadbench._git("rev-parse", "HEAD"):
                self.assertTrue(res["commit"])
            from form import cad_bridges
            if os.environ.get("FORM_FREECADCMD") or cad_bridges.find_freecad({}):
                self.assertIn("answer.FCStd", t["answers"])
                # the answer came from Form Studio's PartDesign export, not from a script the agent wrote
                self.assertIn("freecad_partdesign", t["agent"]["form_tools"])
                self.assertIn("answer_steps", seen["files"])
                self.assertIn("FreeCAD PartDesign export written by Form Studio",
                              (trial / "app" / "answer.py").read_text(encoding="utf-8"))
        finally:
            shutil.rmtree(out, ignore_errors=True)


@unittest.skipUnless(os.environ.get("FORM_CADBENCH_TASKS") and cadbench.docker(), "needs FORM_CADBENCH_TASKS and Docker")
class ScorerParity(unittest.TestCase):
    """Each mode's held-back reference, scored through the harness by the task's own verifier, is 1.0."""

    def test_reference_scores_one_in_every_mode(self):
        tasks = cadbench.find_tasks(Path(os.environ["FORM_CADBENCH_TASKS"]))
        pick = {}
        for t in tasks:
            pick.setdefault(cadbench.mode_of(t), t)
        out = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, out, True)
        try:
            for mode, t in pick.items():
                self.assertEqual(cadbench.oracle(t, out)["reward"], 1.0, f"{mode}: {t.name}")
        finally:
            shutil.rmtree(out, ignore_errors=True)


class Suites(unittest.TestCase):
    def test_threshold_probes(self):
        pts = suites._probe_points(">=", 1.0, 2.0)
        self.assertIn((1.0, "warn", "at the fail limit"), pts)
        self.assertTrue(any(w == "fail" and v < 1.0 for v, w, _ in pts))
        self.assertIn((2.0, "pass", "at the warn limit"), pts)
        pts = suites._probe_points("<=", 30.0, 4.0)
        self.assertTrue(any(w == "fail" and v > 30.0 for v, w, _ in pts))
        self.assertTrue(any(w == "warn" and v > 4.0 for v, w, _ in pts))

    def test_iso286_on_this_checkout(self):
        r = bench.run_suite("iso286")
        self.assertTrue(r["available"])
        self.assertGreater(len(r["rows"]), 0)
        self.assertEqual(r["failed"], 0, [x for x in r["rows"] if not x["pass"]])
        self.assertTrue(r["commit"])

    def test_a_suite_without_its_code_says_so(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        try:
            (tmp / "form").mkdir()
            (tmp / "form" / "__init__.py").write_text("", encoding="utf-8")
            env = {**os.environ, "PYTHONPATH": str(tmp)}
            import subprocess
            r = subprocess.run([sys.executable, str(bench.RUNNER), "strength"], capture_output=True, text=True, encoding="utf-8", env=env)
            rep = json.loads(r.stdout)
            self.assertFalse(rep["available"])
            self.assertEqual(rep["rows"], [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class Publish(unittest.TestCase):
    def test_failures_are_printed_and_the_pending_score_is_said(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        row = lambda ok: {"group": "g", "item": "q", "expected": 1.0, "got": 1.0 if ok else 2.0, "unit": "mm",  # noqa: E731
                          "tolerance": 0.01, "error": 0.0 if ok else 1.0, "relative": True, "pass": ok, "source": "s",
                          "note": ""}
        suites_json = {"suites": {"dfm": {"suite": "dfm", "available": True, "rows": [row(True), row(False)], "passed": 1,
                                          "failed": 1, "commit": "abc", "branch": "b", "machine": "m", "date": "d",
                                          "seconds": 1}}}
        (tmp / "s.json").write_text(json.dumps(suites_json), encoding="utf-8")
        (tmp / "c.json").write_text(json.dumps({"runs": []}), encoding="utf-8")
        try:
            with mock.patch.object(publish, "SUITES_JSON", tmp / "s.json"), \
                    mock.patch.object(publish, "CADBENCH_JSON", tmp / "c.json"):
                md = publish.markdown()
                page = publish.page()
            self.assertIn("**FAIL**", md)
            self.assertIn("pending a run with a real model", md)
            self.assertIn("form bench cadbench --tasks", md)
            self.assertIn('class="r-fail"', page)
            self.assertIn("<!--nav-->", page)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()


class CadBenchBudgetTest(unittest.TestCase):
    """The budget-driven run: modes interleaved, shards disjoint, the cap stops before a task, shards merge into
    one score over the whole set with untried tasks counting zero."""

    def _tasks(self, root, modes):
        out = []
        for i, m in enumerate(modes):
            t = root / f"t{i:03d}"
            (t / "environment").mkdir(parents=True)
            arts = '["/app/answer_base.FCStd"]' if m == "create_edit" else '["/app/answer.FCStd"]'
            (t / "task.toml").write_text(f"artifacts = {arts}\n", encoding="utf-8")
            (t / "instruction.md").write_text("x", encoding="utf-8")
            if m == "image_to_cad":
                (t / "environment" / "d.png").write_bytes(b"x")
            out.append(t)
        return out

    def test_stratified_shard_merge(self):
        from form.bench import cadbench
        with tempfile.TemporaryDirectory() as d:
            tasks = self._tasks(Path(d), ["create"] * 3 + ["create_edit"] * 3 + ["image_to_cad"] * 4)
            order = [cadbench.mode_of(t) for t in cadbench.stratified(tasks)]
            self.assertEqual(sorted(order[:3]), ["create", "create_edit", "image_to_cad"])
            a, b = cadbench.shard_of(tasks, "1/2"), cadbench.shard_of(tasks, "2/2")
            self.assertEqual(len(a) + len(b), 10)
            self.assertFalse(set(a) & set(b))
        t = lambda i, m, r, **k: {"id": f"t{i}", "task": f"t{i}", "mode": m, "reward": r, **k}
        p1 = {"agent": "a", "model": "m", "spent_usd": 3.0, "stopped": None, "trials": [t(1, "create", 1.0)]}
        p2 = {"agent": "a", "model": "m", "spent_usd": 2.0, "stopped": "spending cap",
              "trials": [t(2, "create", 0.5), t(3, "create", None, not_run="spending cap")]}
        with self.assertRaises(cadbench.BenchError) as no:                 # H3: no silent drops
            cadbench.merge([p1, p2])
        self.assertIn("t3", str(no.exception))
        with self.assertRaises(cadbench.BenchError):                           # all ran, but 3 of the published 100
            cadbench.merge([p1, {**p2, "trials": p2["trials"][:1]}])
        self.assertEqual(cadbench.merge([p1, {**p2, "trials": p2["trials"][:1]}], expected=2)["incomplete"], False)
        # a later shard that ran the task replaces the not-run row
        p3 = {"agent": "a", "model": "m", "spent_usd": 1.0, "trials": [t(3, "create", 0.25)]}
        self.assertFalse(cadbench.merge([p1, p2, p3], expected=3)["incomplete"])
        res = cadbench.merge([p1, p2], allow_incomplete=True)
        self.assertTrue(res["incomplete"])
        self.assertEqual(res["requeue"], ["t3"])
        self.assertEqual(res["spent_usd"], 5.0)
        self.assertEqual(res["summary"]["attempted"], 2)
        self.assertEqual(res["summary"]["not_run"], 1)
        self.assertEqual(res["summary"]["errors"], 0)
        self.assertAlmostEqual(res["summary"]["modes"]["create"]["mean_reward"], 1.5 / 30)
        self.assertAlmostEqual(res["summary"]["mean_reward_attempted"], 0.75)


class WholeRunStop(unittest.TestCase):
    """H3/H4: the whole-run stop lists the tasks it skipped to run again (requeue.json); it never drops them."""

    def test_stop_requeues(self):
        with tempfile.TemporaryDirectory() as d:
            tasks = CadBenchBudgetTest()._tasks(Path(d) / "tasks", ["create"] * 3)
            calls = []

            def fake_agent(meta, task, trial, *a, **k):
                calls.append(task.name)
                return {"cost_usd": 15.0, "denials_inside": []}

            with mock.patch.object(cadbench, "run_agent", fake_agent), \
                    mock.patch.object(cadbench, "score", lambda *a, **k: {"reward": 0.5, "details": {}}):
                res = cadbench.run(Path(d) / "tasks", "standin", out=Path(d) / "out", budget=20.0, total_usd=30.0,
                                   sandbox="host")
            self.assertEqual(len(calls), 1)                                  # $15 spent + $20 cap > $30: stop
            self.assertEqual(res["requeue"], [t.name for t in tasks[1:]])
            self.assertEqual(json.loads((Path(d) / "out" / "requeue.json").read_text()), res["requeue"])
            self.assertTrue(all(t.get("requeue") for t in res["trials"][1:]))
            self.assertEqual(res["effort"], "max")                              # the leaderboard's defaults
            self.assertEqual(cadbench.DEFAULT_BUDGET_USD, 20.0)
            with self.assertRaises(cadbench.BenchError):
                cadbench.merge([res], expected=3)


class Replay(unittest.TestCase):
    """3c: a recorded trajectory becomes the replay's ops: Form Studio calls and the agent's own carried-out writes,
    edits and shell commands, paths moved into the container, refused calls left out."""

    def test_ops_from_a_recording(self):
        from form.bench import replay
        root = "/home/runner/work/form-studio/form-studio"
        cwd = f"{root}/out/trials/freecad-x/app"
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "trajectory.jsonl"
            calls = [("Read", {"file_path": f"{cwd}/x.png"}, False),
                     ("Write", {"file_path": f"{cwd}/answer.py", "content": "a"}, True),
                     ("mcp__form__create_design", {"name": "P", "source": "s"}, False),
                     ("mcp__form__freecad_partdesign", {"project": "p", "out": f"{cwd}/answer.FCStd"}, False),
                     ("Bash", {"command": f"cd {cwd} && /home/runner/work/_temp/squashfs-root/usr/bin/freecadcmd a.py"},
                      False),
                     ("Edit", {"file_path": f"{cwd}/answer.py", "old_string": "a", "new_string": "b"}, False)]
            _trajectory(t, calls)
            text = t.read_text().replace('"cwd": "/app"', json.dumps({"cwd": cwd})[1:-1])
            t.write_text(text)
            ops = replay.ops_of(replay.read_trajectory(t))
        self.assertEqual([o["op"] for o in ops], ["mcp", "mcp", "bash", "edit"])
        self.assertEqual(ops[1]["args"]["out"], "/app/answer.FCStd")
        self.assertEqual(ops[2]["command"], "cd /app && /opt/conda/bin/freecadcmd a.py")
        self.assertEqual(ops[3]["path"], "/app/answer.py")

    def test_ids_map_from_the_recorded_answers_to_the_fresh_ones(self):
        from form.bench import replay
        ids = {}
        replay.map_ids('{"brief": "b-2fadc790", "complex": true}', '{"brief": "b-00ae543b"}', ids)
        replay.map_ids('{"verdict": "PASS", "project": "rim"}', '{"project": "rim-2"}', ids)
        replay.map_ids('{"project": "cut-short', '{"project": "x"}', ids)            # a cut recording: no id
        self.assertEqual(ids, {"b-2fadc790": "b-00ae543b", "rim": "rim-2"})

    def test_reproduction_needs_every_recorded_subscore(self):
        from form.bench import replay
        rec = {"score": 0.0, "geometry_similarity": 0.0, "cad_spec_consistency": 0.3}
        self.assertTrue(replay.same_scores(rec, dict(rec, geometry_similarity_reason="x")))
        self.assertFalse(replay.same_scores(rec, {"score": 0.0, "reason": "no answer.py"}))
        self.assertFalse(replay.same_scores(rec, dict(rec, cad_spec_consistency=0.4)))
