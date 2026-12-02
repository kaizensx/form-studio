"""The benchmark harness's credentials and leftovers: no model key in the files a run keeps (they are uploaded as
artifacts), no key on a docker command line, the egress proxy and its network removed when a run ends or raises,
inputs reaching the workflow's scripts through the environment, and the images and Claude Code pinned.

No docker and no network: docker is replaced by fakes that record what would run. Keys here are made up.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form.bench import cadbench, container as C  # noqa: E402

FAKE_KEY = "fake-bench-key-0123456789abcdefXYZ"
SHAPED = "sk-ant-api03-AbC_def-123456789"
WORKFLOW = ROOT / ".github" / "workflows" / "cadbench.yml"


def _client(env: dict, k: str):
    """A variable as the docker client reads it: Windows' environment ignores case (os.environ there keeps one
    upper-case copy of each name), so a copy of it answers for https_proxy under HTTPS_PROXY."""
    if os.name == "nt":
        return {a.upper(): b for a, b in env.items()}.get(k.upper())
    return env.get(k)


def _tasks(root: Path, n: int = 1) -> list[Path]:
    out = []
    for i in range(n):
        t = root / f"t{i:03d}"
        (t / "environment").mkdir(parents=True)
        (t / "task.toml").write_text('artifacts = ["/app/answer.FCStd"]\n', encoding="utf-8")
        (t / "instruction.md").write_text("x", encoding="utf-8")
        out.append(t)
    return out


class Scrub(unittest.TestCase):
    """HIGH 5: the key's value and anything shaped like an Anthropic key leave every kept file, text or binary."""

    def test_values_and_shapes_replaced_everywhere(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "trials" / "a").mkdir(parents=True)
            (root / "trials" / "a" / "agent.log").write_text(f"env ANTHROPIC_API_KEY={FAKE_KEY}\nok\n", encoding="utf-8")
            (root / "trials" / "a" / "trajectory.jsonl").write_text(f'{{"text": "{SHAPED}"}}\n', encoding="utf-8")
            (root / "blob.bin").write_bytes(b"\x00\xff" + FAKE_KEY.encode() + b"\x00")
            (root / "clean.txt").write_text("nothing here, short=abc\n", encoding="utf-8")
            n = cadbench.scrub_secrets(root, {"ANTHROPIC_API_KEY": FAKE_KEY, "CLAUDE_CODE_OAUTH_TOKEN": "abc"})
            self.assertEqual(n, 3)
            for f in root.rglob("*"):
                if f.is_file():
                    data = f.read_bytes()
                    self.assertNotIn(FAKE_KEY.encode(), data, f)
                    self.assertNotIn(b"sk-ant-", data, f)
            self.assertIn("[redacted]", (root / "trials" / "a" / "agent.log").read_text(encoding="utf-8"))
            self.assertEqual((root / "clean.txt").read_text(encoding="utf-8"), "nothing here, short=abc\n")   # short values left
            self.assertEqual(cadbench.scrub_secrets(root / "clean.txt", {}), 0)                            # one file

    def test_run_scrubs_its_folder_even_when_it_raises(self):
        with tempfile.TemporaryDirectory() as d:
            _tasks(Path(d) / "tasks")
            out = Path(d) / "out"

            def leaky(meta, task, trial, *a, **k):
                (Path(trial) / "agent.log").write_text(f"key {FAKE_KEY} {SHAPED}", encoding="utf-8")
                raise RuntimeError("agent crashed")

            with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": FAKE_KEY}), \
                    mock.patch.object(cadbench, "run_agent", leaky), self.assertRaises(RuntimeError):
                cadbench.run(Path(d) / "tasks", "standin", out=out, sandbox="host")
            log = (out / "trials" / "t000" / "agent.log").read_text(encoding="utf-8")
            self.assertNotIn(FAKE_KEY, log)
            self.assertNotIn("sk-ant-", log)

    def test_a_read_only_file_is_still_scrubbed(self):
        """MEDIUM 4: a write error never leaves the key in a kept file."""
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "agent.log"
            f.write_text(f"key {FAKE_KEY}", encoding="utf-8")
            f.chmod(0o444)
            self.assertEqual(cadbench.scrub_secrets(Path(d), {"ANTHROPIC_API_KEY": FAKE_KEY}), 1)
            self.assertNotIn(FAKE_KEY, f.read_text(encoding="utf-8"))

    def test_a_file_that_cannot_be_rewritten_is_deleted_or_the_scrub_fails(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "agent.log"
            f.write_text(f"key {FAKE_KEY}", encoding="utf-8")
            env = {"ANTHROPIC_API_KEY": FAKE_KEY}
            no = mock.Mock(side_effect=PermissionError("read-only"))
            with mock.patch.object(Path, "write_bytes", no), mock.patch.object(Path, "chmod", no), \
                    mock.patch.object(cadbench.tempfile, "mkstemp", no):
                with mock.patch.object(Path, "unlink", no), self.assertRaises(cadbench.BenchError):
                    cadbench.scrub_secrets(Path(d), env)
                self.assertTrue(f.exists())
                self.assertEqual(cadbench.scrub_secrets(Path(d), env), 1)
            self.assertFalse(f.exists())

    def test_a_run_that_raises_keeps_its_results(self):
        """MEDIUM 4: results.json is written even when the run raises, the unfinished task listed to run again."""
        with tempfile.TemporaryDirectory() as d:
            _tasks(Path(d) / "tasks", 2)
            out = Path(d) / "out"

            def boom(*a, **k):
                raise KeyboardInterrupt

            with mock.patch.object(cadbench, "run_agent", boom), self.assertRaises(KeyboardInterrupt):
                cadbench.run(Path(d) / "tasks", "standin", out=out, sandbox="host")
            res = json.loads((out / "results.json").read_text(encoding="utf-8"))
            self.assertEqual(sorted(res["requeue"]), ["t000", "t001"])
            self.assertTrue(res["stopped"])

    def test_workflow_uploads_only_what_was_scrubbed(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        scrub = text.index("scrub_secrets('out')")
        step = text[text.rindex("- name:", 0, scrub):scrub]
        self.assertIn("id: scrub", step)
        upload = text.index("name: cadbench-task-${{ matrix.task }}")
        head = text[text.rindex("- if:", 0, upload):upload]
        self.assertIn("steps.scrub.outcome == 'success'", head)

    def test_workflow_scrubs_before_upload(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        scrub = text.index("scrub_secrets('out')")
        upload = text.index("name: cadbench-task-${{ matrix.task }}")
        self.assertLess(scrub, upload)
        step = text[text.rindex("- name:", 0, scrub):scrub]
        self.assertIn("if: always()", step)
        self.assertIn("ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}", step)


class DockerEnv(unittest.TestCase):
    """MEDIUM 13a: `docker exec` gets `-e NAME` only; the value rides in docker's own environment."""

    def _box(self):
        box = C.Box.__new__(C.Box)
        box.name, box.image, box.alive = "form-cadbench-test", "img", False
        return box

    def test_sh_keeps_values_off_the_command_line(self):
        seen = {}

        def fake_run(argv, **kw):
            seen["argv"], seen["env"] = argv, kw.get("env")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with mock.patch.object(C, "docker", lambda: "/usr/bin/docker"), \
                mock.patch.object(C.subprocess, "run", fake_run):
            self._box().sh("true", env={"ANTHROPIC_API_KEY": FAKE_KEY, "HOME": "/home/agent"})
        self.assertFalse(any(FAKE_KEY in a for a in seen["argv"]))
        self.assertIn("ANTHROPIC_API_KEY", seen["argv"])
        self.assertEqual(seen["env"]["ANTHROPIC_API_KEY"], FAKE_KEY)
        # HOME is the docker client's own variable: the container's value goes inline, the client keeps its own.
        i = seen["argv"].index("HOME=/home/agent")
        self.assertEqual(seen["argv"][i - 1], "-e")
        self.assertEqual(seen["env"].get("HOME"), os.environ.get("HOME"))

    def test_proxy_variables_stay_the_clients(self):
        """The egress proxy is the container's; the docker client keeps its own proxy settings."""
        seen = {}

        def fake_run(argv, **kw):
            seen["argv"], seen["env"] = argv, kw.get("env")
            return subprocess.CompletedProcess(argv, 0, "", "")

        proxy = "http://form-egress:3128"
        env = {"ANTHROPIC_API_KEY": FAKE_KEY, "HTTPS_PROXY": proxy, "https_proxy": proxy, "HTTP_PROXY": proxy,
               "http_proxy": proxy, "NO_PROXY": "localhost", "no_proxy": "localhost"}
        mine = {"HTTPS_PROXY": "http://corp:8080", "NO_PROXY": "docker.local"}
        with mock.patch.object(C, "docker", lambda: "/usr/bin/docker"), \
                mock.patch.object(C.subprocess, "run", fake_run), mock.patch.dict(os.environ, mine):
            self._box().sh("true", env=env)
            for k in ("HTTPS_PROXY", "NO_PROXY"):
                self.assertEqual(_client(seen["env"], k), mine[k])
            for k in ("https_proxy", "HTTP_PROXY", "http_proxy", "no_proxy"):
                self.assertEqual(_client(seen["env"], k), os.environ.get(k))
        self.assertIn(f"HTTPS_PROXY={proxy}", seen["argv"])
        self.assertIn("no_proxy=localhost", seen["argv"])

    def test_a_proxy_with_a_password_never_goes_on_the_command_line(self):
        with mock.patch.object(C, "docker", lambda: "/usr/bin/docker"), \
                mock.patch.object(C.subprocess, "run", mock.Mock()) as run:
            with self.assertRaises(C.ContainerError):
                self._box().sh("true", env={"HTTPS_PROXY": "http://me:s3cret@proxy:3128"})
        run.assert_not_called()

    def test_popen_keeps_values_off_the_command_line(self):
        seen = {}

        def fake_popen(argv, **kw):
            seen["argv"], seen["env"] = argv, kw.get("env")
            return mock.Mock()

        with mock.patch.object(C, "docker", lambda: "/usr/bin/docker"), \
                mock.patch.object(C.subprocess, "Popen", fake_popen):
            self._box().popen(["claude", "-p", "x"], env={"ANTHROPIC_API_KEY": FAKE_KEY})
        self.assertFalse(any(FAKE_KEY in a for a in seen["argv"]))
        i = seen["argv"].index("ANTHROPIC_API_KEY")
        self.assertEqual(seen["argv"][i - 1], "-e")
        self.assertEqual(seen["env"]["ANTHROPIC_API_KEY"], FAKE_KEY)
        self.assertEqual(seen["argv"][-3:], ["claude", "-p", "x"])


class EgressCleanup(unittest.TestCase):
    """MEDIUM 13b: the proxy container and the internal network go when the run ends, and when it raises."""

    def _run(self, agent_container):
        calls = []

        def fake_dk(*args, check=True, timeout=None, input=None, env=None):
            calls.append(args)
            return subprocess.CompletedProcess(args, 1 if args[:2] == ("network", "inspect") else 0, "", "")

        with tempfile.TemporaryDirectory() as d:
            _tasks(Path(d) / "tasks")
            with mock.patch.object(C, "_dk", fake_dk), mock.patch.object(C.time, "sleep", lambda s: None), \
                    mock.patch.object(C, "agent_image", lambda *a, **k: "img"), \
                    mock.patch.object(cadbench, "run_agent_container", agent_container), \
                    mock.patch.object(cadbench, "_score_trial", lambda *a, **k: {"reward": 0.0}):
                try:
                    cadbench.run(Path(d) / "tasks", "claude-code", model="m", out=Path(d) / "out")
                except RuntimeError:
                    pass
        return calls

    def _assert_removed(self, calls):
        started = [c for c in calls if c[:2] == ("run", "-d")]
        self.assertEqual(len(started), 1)
        proxy = started[0][started[0].index("--name") + 1]
        self.assertIn(("rm", "-f", proxy), calls[calls.index(started[0]):])
        self.assertIn(("network", "rm", C.NETWORK), calls)

    def test_removed_when_the_run_raises(self):
        def boom(*a, **k):
            raise RuntimeError("harness bug")
        self._assert_removed(self._run(boom))

    def test_removed_after_a_normal_run(self):
        self._assert_removed(self._run(lambda *a, **k: {"cost_usd": 0.0, "denials_inside": []}))

    def test_removed_when_the_proxy_fails_to_start(self):
        calls = []

        def fake_dk(*args, check=True, timeout=None, input=None, env=None):
            calls.append(args)
            if args[:2] == ("network", "connect"):
                raise C.ContainerError("connect failed")
            return subprocess.CompletedProcess(args, 0, "", "")

        with mock.patch.object(C, "_dk", fake_dk), self.assertRaises(C.ContainerError):
            C.egress("img", ["api.anthropic.com:443"])
        proxy = [c for c in calls if c[:2] == ("run", "-d")][0]
        self.assertEqual(calls[-2], ("rm", "-f", proxy[proxy.index("--name") + 1]))
        self.assertEqual(calls[-1], ("network", "rm", C.NETWORK))


class WorkflowInputs(unittest.TestCase):
    """MEDIUM 13c: the whole-run stop reads TOTAL_USD from the environment, not pasted into Python source."""

    def test_total_usd_not_interpolated_into_python(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        step = text[text.index("name: Whole-run stop"):text.index("- name: Task ${{ matrix.task }}")]
        for line in step.splitlines():
            if "python3 -c" in line:
                self.assertNotIn("$TOTAL_USD", line)
                self.assertNotIn("${{", line)
                self.assertNotIn("'$spent'", line)
                self.assertIn("os.environ['TOTAL_USD']", line)


class Pins(unittest.TestCase):
    """LOW: uv's image by digest (here and in the headless image), Claude Code pinned to the workflow's version."""

    def test_uv_image_by_digest(self):
        self.assertRegex(C.UV_IMAGE, r"^ghcr\.io/astral-sh/uv:0\.9\.5@sha256:[0-9a-f]{64}$")
        self.assertIn(f"COPY --from={C.UV_IMAGE} ", C.runtime_layers(""))
        headless = (ROOT / "scripts" / "headless" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn(C.UV_IMAGE, headless)

    def test_claude_code_pinned_to_the_workflow_default(self):
        with mock.patch.dict("os.environ", {}, clear=False) as env:
            env.pop("FORM_BENCH_CLAUDE_VERSION", None)
            self.assertEqual(C.default_claude(), C.CLAUDE_VERSION)
        self.assertRegex(C.CLAUDE_VERSION, r"^\d+\.\d+\.\d+$")
        wf = WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"inputs\.claude_version \|\| '([^']+)'", wf)), {C.CLAUDE_VERSION})


if __name__ == "__main__":
    unittest.main()
