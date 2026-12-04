"""Which copies may send statistics, and what the numbers mean (the production dashboard of 4 December 2026).

Only a packaged release build sends; tests, CI, checkouts, worktrees and bundles built on a developer's computer never
do, and the lines they write in a shared data folder are never summarised by a release build. A test's own agent
("fake") is never logged or sent. A tool's refusal is counted apart from a real failure. A packaged app's problem
reports keep Form Studio's own frames."""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import form
from form import crash, telemetry, usage_log, usage_signal

ROOT = Path(__file__).resolve().parents[1]
YESTERDAY = time.time() - 86400
REMOTE = "https://form-telemetry.form-studio-bot.workers.dev"


class Data(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = self.tmp.name
        self.addCleanup(self.tmp.cleanup)
        form._build.clear()
        self.addCleanup(form._build.clear)


class ReleaseBuild(Data):
    def stamp(self, d):
        folder = Path(self.data) / "bundle" / "form"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / form.BUILD_STAMP).write_text(json.dumps(d), encoding="utf-8")
        return folder / "__init__.py"

    def release(self, d, frozen=True) -> bool:
        form._build.clear()
        fake_init = self.stamp(d)
        with mock.patch.object(form, "__file__", str(fake_init)), mock.patch.object(sys, "frozen", frozen, create=True):
            return form.release_build()

    def test_only_a_frozen_bundle_stamped_release_for_this_version(self):
        self.assertTrue(self.release({"release": True, "version": form.__version__}))
        self.assertFalse(self.release({"release": True, "version": form.__version__}, frozen=False), "a checkout")
        self.assertFalse(self.release({"release": False, "version": form.__version__}), "deploy_mac.sh, main")
        self.assertFalse(self.release({"release": True, "version": "0.0.1"}), "a stale stamp")
        self.assertFalse(self.release({"release": "yes", "version": form.__version__}))

    def test_this_checkout_is_not_a_release(self):
        self.assertFalse(form.release_build())
        self.assertEqual(form.build_kind(), "test")

    def test_the_bundle_is_stamped_release_only_on_its_release_tag(self):
        spec = (ROOT / "packaging" / "form.spec").read_text(encoding="utf-8")
        i = spec.index("_release = (")
        rule = spec[i:spec.index("datas += [(str(_stamp_dir", i)]
        for must in ('GITHUB_ACTIONS") == "true"', 'GITHUB_REF_TYPE") == "tag"', 'GITHUB_REF_NAME") == f"v{VERSION}"'):
            self.assertIn(must, rule)
        self.assertIn("tempfile.mkdtemp", spec, "written outside the source tree, so no stale stamp is collected")
        self.assertIn('"form")]', spec[i:])
        self.assertFalse((ROOT / "form" / form.BUILD_STAMP).exists())


class OnlyReleaseBuildsSend(Data):
    def refusal(self, kind, env=None, url=REMOTE):
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("CI", "GITHUB_ACTIONS", "FORM_TESTING", telemetry.SEND_ANY_BUILD)}
        with mock.patch.dict(os.environ, {**clean, **(env or {})}, clear=True), \
                mock.patch.object(form, "build_kind", return_value=kind):
            return telemetry.send_refusal(url)

    def test_who_may_send(self):
        self.assertEqual(self.refusal("release"), "")
        self.assertEqual(self.refusal("dev"), "not a release build")
        self.assertEqual(self.refusal("test"), "a test or CI run")
        for var in ("CI", "GITHUB_ACTIONS", "FORM_TESTING"):
            self.assertEqual(self.refusal("release", {var: "true" if var != "FORM_TESTING" else "1"}), "a test or CI run",
                             var)
        # the opt-in for the Worker's own end-to-end checks from a checkout: never in a test or CI
        self.assertEqual(self.refusal("dev", {telemetry.SEND_ANY_BUILD: "1"}), "")
        self.assertEqual(self.refusal("dev", {telemetry.SEND_ANY_BUILD: "1", "CI": "true"}), "a test or CI run")
        self.assertEqual(self.refusal("test", {telemetry.SEND_ANY_BUILD: "1"}), "a test or CI run")
        # this computer's own address (a test's listener, a local Worker): always
        self.assertEqual(self.refusal("dev", url="http://127.0.0.1:8788"), "")

    def test_a_checkout_posts_nothing_but_may_still_delete(self):
        from form import net
        calls = []

        class Answer:
            status = 200

            def read(self, n):
                return b"{}"

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opened(req, timeout=None, cfg=None):
            calls.append((req.get_method(), req.full_url))
            return Answer()
        with mock.patch.object(form, "build_kind", return_value="dev"), mock.patch.object(telemetry, "guard"), \
                mock.patch.object(net, "urlopen", side_effect=opened):
            for path in ("/v1/ping", "/v1/ingest"):
                with self.assertRaises(PermissionError):
                    telemetry._request("POST", REMOTE + path, {})
            self.assertEqual(telemetry._request("DELETE", REMOTE + "/v1/install/" + "0" * 32)[0], 200)
        self.assertEqual(calls, [("DELETE", REMOTE + "/v1/install/" + "0" * 32)])

    def test_status_says_whether_this_copy_sends(self):
        cfg = {"data": {"dir": self.data}, "stats": {"endpoint": REMOTE}}
        st = telemetry.status(cfg)
        self.assertEqual(st["build"], "test")
        self.assertFalse(st["sends"])


class SharedDataFolder(Data):
    """A checkout and the release app on one computer share the data folder: the release app never sends what the
    checkout logged."""

    def test_each_line_says_which_kind_of_copy_wrote_it(self):
        usage_log.record("tool", "create_design", 900, data_dir=self.data, t=YESTERDAY)
        with mock.patch.object(form, "build_kind", return_value="release"):
            usage_log.record("tool", "create_design", 900, data_dir=self.data, t=YESTERDAY)
        lines = usage_log.read_day(self.data, usage_log.day_of(YESTERDAY))
        self.assertEqual([r.get("b") for r in lines], ["test", None])

    def test_a_release_build_summarises_only_its_own_lines(self):
        env = {"os": "macos", "arch": "arm64", "renderer": "gpu"}
        lines = [{"v": 1, "t": 0, "app": "1.1.0", "kind": "tool", "name": "create_design", "ms": 900, "ok": True},
                 {"v": 1, "t": 0, "app": "1.1.0", "kind": "tool", "name": "create_design", "ms": 900, "ok": False,
                  "error": "KeyError", "b": "dev"},
                 {"v": 1, "t": 0, "app": "1.1.0", "kind": "tool", "name": "create_design", "ms": 900, "ok": True,
                  "b": "test"}]
        with mock.patch.object(form, "build_kind", return_value="release"):
            day = telemetry.summarise(lines, "DAY", env)[0]
        self.assertEqual(day["tools"]["create_design"]["n"], 1)
        self.assertEqual(day["errors"], {})
        with mock.patch.object(form, "build_kind", return_value="dev"):    # what Settings › Privacy shows a checkout
            self.assertEqual(telemetry.summarise(lines, "DAY", env)[0]["tools"]["create_design"]["n"], 3)


class TestAgents(Data):
    def test_a_tests_own_agent_is_never_logged_or_sent(self):
        for a in usage_signal.SYNTHETIC_AGENTS:
            self.assertEqual(usage_signal.clean_model(a, "default", "")["agent"], "", a)
        self.assertEqual(usage_signal.clean_model("codex", "default", "")["agent"], "codex")
        st = mock.Mock(cfg={"data": {"dir": self.data}})
        with mock.patch.object(usage_signal, "_data", return_value=Path(self.data)):
            usage_signal.on_chat("p1", "fake", "default", "", cost_usd=0.1, tokens=10, st=st)
            usage_signal.on_chat(None, "FAKE", "default", "", st=st)
        self.assertEqual(usage_log.read_day(self.data, telemetry.today()), [])
        # a line an older copy logged is not counted either
        rows = [{"kind": "chat", "name": "run", "agent": "fake", "model": "default", "effort": "default", "part": "other"}]
        self.assertEqual(telemetry.signal(rows)["agents"], {})

    def test_the_worker_refuses_the_same_agents(self):
        js = (ROOT / "services" / "telemetry" / "src" / "index.js").read_text(encoding="utf-8")
        m = re.search(r"export const SYNTHETIC_AGENTS = \[(.*?)\];", js)
        self.assertEqual(tuple(re.findall(r'"([a-z]+)"', m.group(1))), usage_signal.SYNTHETIC_AGENTS)

    def test_the_journeys_agent_is_on_the_list(self):
        src = (ROOT / "form" / "app" / "uitest.py").read_text(encoding="utf-8")
        for agent in re.findall(r'agent="([a-z]+)"', src):
            self.assertIn(agent, usage_signal.SYNTHETIC_AGENTS)


class Refusals(Data):
    """create_design 'failed' 3 of 7 in production: refusals (preflight, a brief without a plan, a design's own error)
    were counted as failures. A refusal is now counted apart."""

    def run_tool(self, exc):
        async def create_design(name: str) -> dict:
            raise exc
        with mock.patch.dict(os.environ, {"FORM_DATA": self.data}):
            with self.assertRaises(type(exc)):
                asyncio.run(usage_log.wrap_tool(create_design)("x"))

    def test_refused_is_not_failed(self):
        from mcp.server.mcpserver.exceptions import ToolError

        from form.recipes.base import RecipeError
        from form.studio import StudioError
        refused = [StudioError("A complex brief needs a plan."), ToolError('preflight is "block"'),
                   RecipeError("the wall is thinner than 0.8 mm")]
        for e in refused:
            self.assertTrue(usage_log.refusal(e), e)
        for e in (KeyError("job"), AttributeError("x"), ValueError("y")):
            self.assertFalse(usage_log.refusal(e), e)
        for e in [*refused, KeyError("job")]:
            self.run_tool(e)
        lines = usage_log.read_day(self.data, telemetry.today())
        self.assertEqual([(r["error"], r.get("refused", False)) for r in lines],
                         [("StudioError", True), ("ToolError", True), ("RecipeError", True), ("KeyError", False)])
        day = telemetry.summarise(lines, "DAY", {"os": "macos", "arch": "arm64", "renderer": "gpu"})[0]
        self.assertEqual({k: day["tools"]["create_design"][k] for k in ("n", "fail", "refused")},
                         {"n": 4, "fail": 1, "refused": 3})
        self.assertEqual(day["errors"], {"KeyError": 1, "RecipeError": 1, "StudioError": 1, "ToolError": 1})

    def test_a_success_is_never_refused(self):
        line = usage_log.clean("tool", "x", ok=True, refused=True)
        self.assertNotIn("refused", line)


class GoneJobs(unittest.TestCase):
    """A KeyError path: a pipeline job cleared from memory (and its file gone) made _wait_job and get_job raise
    KeyError. It is a refusal that says what to do now, and create_design still returns its design."""

    def test_an_unknown_job_is_a_refusal(self):
        from form import mcp_server
        from form.studio import StudioError
        st = mock.Mock(jobs={})
        with self.assertRaises(StudioError) as e:
            asyncio.run(mcp_server._wait_job(st, "gone", 1.0))
        self.assertIn("run_pipeline", e.exception.hint)

    def test_the_pipeline_after_a_build_survives_a_gone_job(self):
        from form import mcp_server
        st = mock.Mock(jobs={})
        st.load.return_value = {}
        st.pipeline_estimate.return_value = 1.0
        st.run.return_value = "gone"
        out = asyncio.run(mcp_server._pipeline_after(st, "p1"))
        self.assertEqual((out["job"], out["state"]), ("gone", "unknown"))
        self.assertIn("run_pipeline", out["next"])

    def test_get_job_stays_on_the_last_known_job(self):
        src = (ROOT / "form" / "mcp_server.py").read_text(encoding="utf-8")
        body = src[src.index("async def get_job("):]
        body = body[:body.index("@mcp.tool", 10)]
        self.assertIn('st.jobs[job]["superseded_by"] in st.jobs', body)
        self.assertIn("rec = _job(st, job)", body)


class PackagedFrames(unittest.TestCase):
    """The 1.0.1 UI AttributeError (7 times, 2 installs) came without frames: in a packaged app every code object's
    file is relative to the bundle ("form/app/main.py"), and it was read against the working folder, so no frame was
    Form Studio's own. They are read against the folder that holds the package now."""

    def test_a_relative_file_inside_the_package_is_own(self):
        self.assertEqual(crash._own_path("form/app/main.py"), "form.app.main")
        self.assertEqual(crash._own_path("form/crash.py"), "form.crash")
        self.assertEqual(crash._own_path("form/__init__.py"), "form")
        self.assertEqual(crash._own_path("build123d/topology.py"), "")
        self.assertEqual(crash._own_path("../form/app/main.py"), "")
        self.assertEqual(crash._own_path(str(Path(crash.__file__))), "form.crash")

    def test_an_exception_in_packaged_code_keeps_its_frames(self):
        src = "def slot(bridge):\n    return bridge.no_such_attribute\n"
        code = compile(src, "form/app/bridge.py", "exec")            # as PyInstaller writes it into the bundle
        g = {"__name__": "form.app.bridge"}
        exec(code, g)
        old = os.getcwd()
        try:
            os.chdir(tempfile.gettempdir())                           # a Finder start: the working folder is /
            try:
                g["slot"](object())
            except AttributeError as e:
                frames, dropped = crash.frames_of_tb(e.__traceback__)
        finally:
            os.chdir(old)
        self.assertIn("form.app.bridge:slot:2", frames)
        self.assertTrue(all(crash.FRAME_RE.match(f) for f in frames))

    def test_the_ui_hook_records_them(self):
        with tempfile.TemporaryDirectory() as d:
            src = "def slot(bridge):\n    return bridge.no_such_attribute\n"
            g = {"__name__": "form.app.bridge"}
            exec(compile(src, "form/app/bridge.py", "exec"), g)
            try:
                g["slot"](object())
            except AttributeError as e:
                sig = crash.record_exception(e, "ui", d)
            s = crash.sample(sig, d)
            self.assertEqual((s["kind"], s["where"], s["error"]), ("exception", "ui", "AttributeError"))
            self.assertIn("form.app.bridge:slot:2", s["frames"])


if __name__ == "__main__":
    unittest.main()
