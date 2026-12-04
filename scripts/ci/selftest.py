"""Tests for the automation scripts, on the fixtures in scripts/ci/fixtures. Standard library only; no CAD kernel, no
network, nothing written to GitHub (every script runs in its dry-run mode).

    python3 scripts/ci/selftest.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures"
sys.path.insert(0, str(HERE))

import bot_commits  # noqa: E402
import common  # noqa: E402
import compat  # noqa: E402
import dependabot_land  # noqa: E402
import issue_recipe  # noqa: E402
import ops_report  # noqa: E402
import pr_preview  # noqa: E402
import release_notes  # noqa: E402
import test_shards  # noqa: E402
import triage  # noqa: E402


def png(path: Path, w: int = 4, h: int = 3) -> Path:
    raw = b"".join(b"\x00" + b"\x80\x80\x80" * w for _ in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return path


def run(fn, *args) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        rc = fn(list(args))
    assert rc in (0, None), rc
    return buf.getvalue()


class Untrusted(unittest.TestCase):
    def test_md_is_inert(self):
        s = common.md("<img src=x onerror=alert(1)> @someone [link](https://evil) `x`\n# head")
        self.assertNotIn("<img", s)
        self.assertNotIn("@someone", s)
        self.assertNotIn("](", s)
        self.assertNotIn("https://", s)
        self.assertNotIn("\n", s)

    def test_png_check(self):
        d = Path(tempfile.mkdtemp())
        self.assertEqual(common.png_info(png(d / "a.png")), (4, 3))
        (d / "b.png").write_bytes(b"<svg onload=alert(1)>")
        self.assertIsNone(common.png_info(d / "b.png"))
        self.assertIsNone(common.safe_name("../etc/passwd"))


class IssueParsing(unittest.TestCase):
    def ev(self, name):
        return json.loads((FIX / name).read_text(encoding="utf-8"))["issue"]

    def test_source_field(self):
        out = Path(tempfile.mkdtemp())
        r = issue_recipe.extract(self.ev("issue-recipe-source.json"), out, allow_download=False)
        self.assertTrue(r["found"] and r["wants_check"])
        self.assertEqual((r["mode"], r["origin"], r["file"], r["recipe_id"]), ("source", "field", "recipe.py", "cable-clip-mini"))
        self.assertEqual(r["tags"], ["desk", "cable management", "snap fit"])        # "<script>" dropped
        self.assertIn("class ", (out / "recipe.py").read_text(encoding="utf-8"))

    def test_not_a_recipe_and_foreign_link(self):
        r = issue_recipe.extract(self.ev("issue-recipe-missing.json"), Path(tempfile.mkdtemp()), allow_download=False)
        self.assertFalse(r["found"])
        self.assertTrue(any("not fetched" in n for n in r["notes"]))

    def test_links(self):
        self.assertEqual(issue_recipe.raw_link("https://github.com/a/b/blob/main/x/recipe.py"),
                         "https://raw.githubusercontent.com/a/b/main/x/recipe.py")
        self.assertIsNone(issue_recipe.raw_link("https://evil.example/recipe.py"))
        self.assertIsNone(issue_recipe.raw_link("http://raw.githubusercontent.com/a/b/c.py"))
        self.assertIsNone(issue_recipe.raw_link("https://github.com/a/b/settings"))

    def test_zip_with_traversal_name_is_read_not_extracted(self):
        import zipfile
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("../../recipe.py", (FIX.parent.parent.parent / "tests/fixtures/recipes/cable_clip.py").read_text(encoding="utf-8"))
        r = issue_recipe.from_bytes("x.zip", b.getvalue())
        self.assertEqual(r.get("mode"), "source")


class Reports(unittest.TestCase):
    def test_pr_comment(self):
        tmp = Path(tempfile.mkdtemp())
        shutil.copytree(FIX / "pr-preview", tmp / "p")
        for side in ("before", "after"):
            png(tmp / "p" / "recipes" / "builtin-hook" / side / "preview.png")
        text = run(pr_preview.main, "comment", "--dir", str(tmp / "p"), "--head-sha", "abc123def456", "--dry-run")
        self.assertIn("Wall hook", text)
        self.assertIn("builtin-hook-after.png", text)
        with self.assertRaises(SystemExit):
            run(pr_preview.main, "comment", "--dir", str(tmp / "p"), "--head-sha", "not-the-run", "--dry-run")

    def test_affected(self):
        a = pr_preview.affected(["form/recipes/hook.py", "form/app/qml/Main.qml"], FIX.parent.parent.parent)
        self.assertEqual((a["recipes"], a["ui"]), (["hook"], True))
        a = pr_preview.affected(["form/checks.py"], FIX.parent.parent.parent)
        self.assertGreaterEqual(len(a["recipes"]), 9)


class Data(unittest.TestCase):
    def test_compat_merge(self):
        out = Path(tempfile.mkdtemp())
        run(compat.main, "merge", "--in", str(FIX / "compat"), "--out", str(out))
        latest = json.loads((out / "latest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(latest["slicers"]), 2)
        self.assertEqual(latest["totals"]["cells"], 20)
        self.assertEqual(json.loads((out / "badge.json").read_text(encoding="utf-8"))["schemaVersion"], 1)

    def test_release_notes(self):
        text = release_notes.notes_for("v1.0.0", (FIX.parent.parent.parent / "CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertIn("SHA256SUMS", text)
        self.assertIn("The proof sheet", text)                                        # the 1.0.0 section, and only it
        self.assertNotIn("\n## ", "\n" + text.split("### Verify")[0])         # no heading of another section
        self.assertNotIn("Preview", release_notes.notes_for("v99.0.0", "## 99.0.0\n\n- x\n"))    # one release line
        self.assertIn("See the [changelog]", release_notes.notes_for("v99.0.0", "## Unreleased\n\n- x\n"))
        cl = ("## 1.1.0\n\nA summary.\n\n### New\n\n- **A thing.** Done.\n\n### Known limits\n\n- One.\n\n"
              "### Details\n\n" + "- Every change.\n" * 50)
        pre = release_notes.notes_for("v1.1.0", cl)                     # the summary only, never the details
        self.assertIn("### Known limits", pre)
        self.assertNotIn("### Details", pre)
        self.assertIn("CHANGELOG.md", pre.split("### Verify")[0])
        self.assertLess(len(pre), 125_000 // 4)
        big = "## 9.9.0\n\n### New\n\n" + "".join(f"- **Item {i}.** " + "x" * 300 + "\n" for i in range(400))
        short = release_notes.notes_for("v9.9.0", big)        # a summary that is too long is cut at a bullet
        self.assertLess(len(short), release_notes.NOTES_MAX + 2000)
        self.assertTrue(short.split("\n\nEvery change")[0].rstrip().endswith("x"))
        body = release_notes.draft_body([{"number": 3, "title": "Fix it", "labels": [{"name": "type:bug"}], "user": {"login": "a"}}], "v1")
        self.assertIn("### Fixed", body)

    def test_draft_author(self):
        """The owner's token writes the draft (and replaces the bot's); a refusal falls back to the workflow's token."""
        calls = []

        def fake(self, method, path, body=None, **_):
            calls.append((self.token, method, path))
            if self.token == "refused" and method != "GET":
                raise RuntimeError(f"GitHub API {method} {path}: HTTP 403 no")
            return {}

        import os
        from unittest import mock
        bot = {"id": 7, "author": {"login": "github-actions[bot]"}}
        cases = [("owner", None, [("owner", "POST", "/repos/r/releases")]),
                 ("owner", bot, [("owner", "POST", "/repos/r/releases"), ("bot", "DELETE", "/repos/r/releases/7")]),
                 ("owner", {"id": 8, "author": {"login": "kaizensx"}}, [("owner", "PATCH", "/repos/r/releases/8")]),
                 ("refused", bot, [("refused", "POST", "/repos/r/releases"), ("bot", "PATCH", "/repos/r/releases/7")]),
                 ("", None, [("bot", "POST", "/repos/r/releases")])]
        with mock.patch.object(common.GitHub, "request", fake):
            for token, existing, want in cases:
                calls.clear()
                with mock.patch.dict(os.environ, {"FORM_OWNER_TOKEN": token}), contextlib.redirect_stderr(io.StringIO()):
                    release_notes.write_draft(common.GitHub(token="bot", repo="r"), existing, "b", "dev")
                self.assertEqual(calls, want, token)

    def test_triage(self):
        p = triage.plan({"title": "fix(slicer): presets", "additions": 5, "deletions": 1, "labels": [],
                         "author_association": "CONTRIBUTOR", "user": {"login": "x"}, "assignees": []})
        self.assertEqual((p["add"], p["assign"]), (["size/XS", "type:bug"], []))


class Shards(unittest.TestCase):
    def test_every_module_once_longest_first_into_the_lightest_shard(self):
        times = {"a": 100, "b": 60, "c": 50, "d": 10}
        got = test_shards.plan(2, ["a", "b", "c", "d", "e"], times)            # e is unlisted: DEFAULT seconds
        self.assertEqual(got, [["a", "d", "e"], ["b", "c"]])                 # 120 s and 110 s
        self.assertEqual(sorted(sum(got, [])), ["a", "b", "c", "d", "e"])

    def test_the_real_suite_splits_with_nothing_lost(self):
        for os_name in test_shards.OSES:
            times = test_shards.timings(os_name=os_name)
            for n in (4, 5, 10):
                got = test_shards.plan(n, times=times)
                self.assertEqual(sorted({u.split(".")[0] for u in sum(got, [])}), test_shards.modules())
                self.assertEqual(len(sum(got, [])), len(set(sum(got, []))))
                self.assertTrue(all(got))

    def test_the_light_scope_leaves_out_only_the_heavy_modules(self):
        got = {u.split(".")[0] for u in sum(test_shards.plan(4, light=True), [])}
        self.assertEqual(got, set(test_shards.modules()) - set(test_shards.HEAVY))
        self.assertTrue(set(test_shards.HEAVY) <= set(test_shards.modules()))

    def test_a_long_module_timed_by_class_is_split_into_all_its_classes(self):
        times = {"test_recon.OrganicBlob": 400}
        got = test_shards.units(["test_fsutil", "test_recon"], times)
        self.assertEqual(got[0], "test_fsutil")
        self.assertEqual(set(got[1:]), {f"test_recon.{c}" for c in test_shards.classes("test_recon")})
        self.assertIn("test_recon.SteppedBracket", got)
        self.assertNotIn("test_recon._Edits", got)                             # a mixin without tests of its own
        self.assertEqual(test_shards.units(["test_recon"], {"test_recon.Readers": 30}), ["test_recon"])   # short: whole

    def test_classes_include_those_that_inherit_their_tests(self):
        self.assertIn("Detection", test_shards.classes("test_api_agents"))     # class Detection(Env)

    def test_scope(self):
        light = ["README.md", "docs/RELEASING.md", "site/index.html", "brand/logo.svg", ".github/workflows/links.yml",
                 "scripts/gen_mcp_docs.py"]
        self.assertEqual(test_shards.scope(light), "light")
        for p in ("form/recon/pipeline.py", "tests/test_recon.py", ".github/workflows/ci.yml", "requirements.lock",
                  "scripts/ci/test_shards.py", ".github/ci-studio.toml", "pyproject.toml", "docs/../form/x.py"):
            self.assertEqual(test_shards.scope(light + [p]), "full", p)
        self.assertEqual(test_shards.scope([]), "full")

    def test_merge_keeps_each_os_apart(self):
        d = Path(tempfile.mkdtemp())
        (d / "times-ubuntu-latest-1.json").write_text('{"test_a.A": 5, "test_b.B": 2}', encoding="utf-8")
        (d / "times-ubuntu-latest-2.json").write_text('{"test_a.A": 7}', encoding="utf-8")
        (d / "times-macos-latest-1.json").write_text('{"test_a.A": 9}', encoding="utf-8")
        got = test_shards.merge(sorted(d.glob("*.json")))
        self.assertEqual(got, {"macos-latest": {"test_a.A": 9.0}, "ubuntu-latest": {"test_a.A": 7.0, "test_b.B": 2.0}})
        (d / "t.json").write_text(json.dumps(got), encoding="utf-8")
        self.assertEqual(test_shards.timings(d / "t.json", "macos-latest"), {"test_a.A": 9.0})
        self.assertEqual(test_shards.cost("test_b", test_shards.timings(d / "t.json", "ubuntu-latest")), 2.0)


class FakeOps:
    """A stand-in for the GitHub client: the operations repository's issues in memory, every write recorded."""

    def __init__(self, repo="kaizensx/form-studio-ops", private=True, issues=None, fail=False):
        self.repo, self.private, self.fail = repo, private, fail
        self.issues = issues or []
        self.calls = []

    def r(self, path):
        return f"/repos/{self.repo}{path}"

    def request(self, method, path, body=None, **kw):
        if self.fail and method != "GET":
            raise RuntimeError("GitHub API: HTTP 403 Resource not accessible by personal access token")
        self.calls.append((method, path, body))
        if method == "GET" and path == f"/repos/{self.repo}":
            return {"private": self.private, "full_name": self.repo}
        if method == "GET" and path.startswith("/search/issues"):
            return {"items": self.issues}
        if method == "POST" and path.endswith("/issues"):
            n = 100 + len(self.issues)
            self.issues.append({"number": n, "title": body["title"], "state": "open"})
            return {"number": n}
        return {}

    def paginate(self, path, limit=1000):
        return [i for i in self.issues if i.get("state") == "open"]


class OpsReports(unittest.TestCase):
    """Failure reports go to the private operations repository, or only to the job summary; never a public issue."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.env = {k: os.environ.get(k) for k in ("GITHUB_STEP_SUMMARY", "OPS_TOKEN", "OPS_REPO")}
        os.environ["GITHUB_STEP_SUMMARY"] = str(self.tmp / "summary.md")
        os.environ.pop("OPS_REPO", None)

    def tearDown(self):
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def quiet(self, fn, *a, **kw):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            res = fn(*a, **kw)
        return res, out.getvalue()

    def test_failure_opens_then_comments_then_closes(self):
        gh = FakeOps()
        ops, _ = self.quiet(ops_report.Ops.open, gh=gh)
        self.assertIsNotNone(ops)
        r, _ = self.quiet(ops_report.report, "Nightly: dev fails", "fail", "details", ops)
        self.assertEqual(r, "opened #100")
        r, _ = self.quiet(ops_report.report, "Nightly: dev fails", "fail", "again", ops)
        self.assertEqual(r, "commented on #100")
        r, _ = self.quiet(ops_report.report, "Nightly: dev fails", "pass", "", ops)
        self.assertEqual(r, "closed #100")
        self.assertIn(("PATCH", "/repos/kaizensx/form-studio-ops/issues/100", {"state": "closed", "state_reason": "completed"}), gh.calls)
        self.assertTrue(all(p.startswith("/repos/kaizensx/form-studio-ops") for _, p, _ in gh.calls))
        text = (self.tmp / "summary.md").read_text(encoding="utf-8")
        self.assertIn("### Nightly: dev fails", text)
        self.assertIn("details", text)

    def test_no_token_means_summary_and_warning_only(self):
        os.environ["OPS_TOKEN"] = ""
        ops, out = self.quiet(ops_report.Ops.open)
        self.assertIsNone(ops)
        self.assertIn("::warning::FORM_OPS_TOKEN is not set", out)
        r, _ = self.quiet(ops_report.report, "Broken links", "fail", "a.md: 404", None)
        self.assertEqual(r, "summary only")
        self.assertIn("a.md: 404", (self.tmp / "summary.md").read_text(encoding="utf-8"))

    def test_never_the_public_repository_nor_a_public_one(self):
        ops, out = self.quiet(ops_report.Ops.open, token="t", repo="kaizensx/form-studio")
        self.assertIsNone(ops)
        self.assertIn("never go to the public repository", out)
        ops, out = self.quiet(ops_report.Ops.open, gh=FakeOps(private=False))
        self.assertIsNone(ops)
        self.assertIn("is not private", out)

    def test_a_refused_token_keeps_the_summary_and_never_fails_the_step(self):
        ops, _ = self.quiet(ops_report.Ops.open, gh=FakeOps(fail=True))
        r, out = self.quiet(ops_report.report, "Mirror integrity", "fail", "bad hash", ops)
        self.assertEqual(r, "not written")
        self.assertIn("::warning::The operations issue could not be written", out)
        self.assertIn("bad hash", (self.tmp / "summary.md").read_text(encoding="utf-8"))

    def test_batch_dedupes_by_title(self):
        gh = FakeOps(issues=[{"number": 5, "title": "compat: a 2 does not work", "state": "open"},
                             {"number": 6, "title": "radar: b 3", "state": "closed"}])
        ops, _ = self.quiet(ops_report.Ops.open, gh=gh)
        items = [{"title": "compat: a 2 does not work", "body": "x"}, {"title": "compat: c 1 does not work", "body": "y"}]
        res, _ = self.quiet(ops_report.batch, items, ops, False)
        self.assertEqual(res, ["already open", "opened #102"])
        res, _ = self.quiet(ops_report.batch, [{"title": "radar: b 3", "body": "z"}], ops, True)
        self.assertEqual(res, ["reported before"])

    def test_no_workflow_opens_an_issue_on_this_repository(self):
        wf = HERE.parents[1] / ".github" / "workflows"
        for name in ("nightly", "release-smoke", "links", "mirror-integrity", "compat-watch", "upstream-radar"):
            y = (wf / f"{name}.yml").read_text(encoding="utf-8")
            self.assertNotIn("gh issue create", y, name)
            self.assertNotIn("issues: write", y, name)
            self.assertIn("scripts/ci/ops_report.py", y, name)
            self.assertIn("OPS_REPO: kaizensx/form-studio-ops", y, name)


class BotCommits(unittest.TestCase):
    OWNER = {"name": "kaizensx", "email": "186626266+kaizensx@users.noreply.github.com"}
    WEB = {"name": "GitHub", "email": "noreply@github.com", "login": "web-flow"}
    DEP = {"name": "dependabot[bot]", "email": "49699333+dependabot[bot]@users.noreply.github.com"}
    GHA = {"name": "github-actions[bot]", "email": "41898282+github-actions[bot]@users.noreply.github.com"}

    def c(self, author, committer):
        return {"sha": "abc1234567", "subject": "x", "author": author, "committer": committer}

    def test_owner_and_web_flow_squash_pass(self):
        self.assertEqual(bot_commits.problems([self.c(self.OWNER, self.OWNER), self.c(self.OWNER, self.WEB)]), [])

    def test_bots_fail(self):
        self.assertEqual(len(bot_commits.problems([self.c(self.DEP, self.WEB)])), 1)
        self.assertEqual(len(bot_commits.problems([self.c(self.OWNER, self.GHA)])), 1)
        self.assertEqual(len(bot_commits.problems([self.c({"name": "x", "email": "x@y", "login": "renovate[bot]",
                                                          "type": "Bot"}, self.OWNER)])), 1)
        self.assertEqual(len(bot_commits.problems([self.c({"name": "Someone", "email": "s@example.com"}, self.WEB)])), 1)
        self.assertTrue(bot_commits.is_bot("Form Studio automation", common.BOT_EMAIL))
        self.assertFalse(bot_commits.is_bot("kaizensx", "186626266+kaizensx@users.noreply.github.com", "kaizensx", "User"))

    def test_the_guard_runs_on_dev_and_main(self):
        y = (HERE.parents[1] / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("scripts/ci/bot_commits.py api", y)
        self.assertIn("bot_commits.py git", (HERE.parents[1] / "scripts" / "premerge.sh").read_text(encoding="utf-8"))


class DependabotLand(unittest.TestCase):
    MSG = ("CI: Bump the actions group with 2 updates\n\n---\nupdated-dependencies:\n- dependency-name: actions/checkout\n"
           "  update-type: version-update:semver-minor\n- dependency-name: x/y\n  update-type: version-update:semver-patch\n")

    def test_policy(self):
        self.assertEqual(dependabot_land.ecosystem("dependabot/github_actions/dev/actions-1"), "github_actions")
        self.assertTrue(dependabot_land.automatic("dependabot/github_actions/dev/actions-1", self.MSG))
        self.assertFalse(dependabot_land.automatic("dependabot/pip/dev/python-1", self.MSG))
        self.assertFalse(dependabot_land.automatic("dependabot/github_actions/x",
                                                   self.MSG + "  update-type: version-update:semver-major\n"))
        self.assertFalse(dependabot_land.automatic("dependabot/github_actions/x", "no metadata"))

    def test_green(self):
        ok = {"name": "CI", "id": 1, "status": "completed", "conclusion": "success"}
        self.assertEqual(dependabot_land.green([ok], [])[0], True)
        self.assertEqual(dependabot_land.green([], [])[0], False)
        self.assertEqual(dependabot_land.green([ok, {"name": "B", "id": 2, "status": "in_progress"}], [])[0], False)
        rerun = [{"name": "CI", "id": 1, "status": "completed", "conclusion": "failure"}, dict(ok, id=3)]
        self.assertEqual(dependabot_land.green(rerun, [])[0], True)
        self.assertEqual(dependabot_land.green([ok], [{"context": "x", "state": "pending"}])[0], False)

    def test_the_workflow_commits_as_kaizensx_and_never_merges_dependabot(self):
        wf = HERE.parents[1] / ".github" / "workflows"
        self.assertFalse((wf / "dependabot-auto-merge.yml").exists())
        y = (wf / "dependabot-land.yml").read_text(encoding="utf-8")
        self.assertIn("owner_git_identity", y)
        self.assertIn("owner_only git_push", y)
        self.assertIn("gh pr close", y)
        self.assertNotIn("github.token }}\n          REPO", y)
        sh = (HERE / "as_owner.sh").read_text(encoding="utf-8")
        self.assertIn('git config user.email "186626266+kaizensx@users.noreply.github.com"', sh)
        for name in ("compat-watch", "upstream-radar"):
            y = (wf / f"{name}.yml").read_text(encoding="utf-8")
            self.assertNotIn("as_owner git_push", y, name)
            self.assertNotIn("as_owner gh pr create", y, name)
            self.assertIn("owner_git_identity", y, name)


class LivePublish(unittest.TestCase):
    """scripts/live: every line of live/ builds (a copy), and the index is signed and verified with a test key."""

    def test_build_and_sign_a_copy(self):
        import subprocess
        root = HERE.parents[1]
        with tempfile.TemporaryDirectory() as td:
            shutil.copytree(root / "live", Path(td) / "live")
            env = {**os.environ, "PYTHONPATH": str(root)}
            for line in sorted(p.name for p in (root / "live" / "lines").iterdir() if p.is_dir()):
                r = subprocess.run([sys.executable, str(root / "scripts/live/build.py"), "--line", line, "--root",
                                    str(Path(td) / "live")], capture_output=True, text=True, env=env, timeout=120)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            sys.path.insert(0, str(root))
            from form.live import publish
            seed = os.urandom(32)
            env["LIVE_SIGNING_KEY"] = seed.hex()
            r = subprocess.run([sys.executable, str(root / "scripts/live/sign.py"), "--root", str(Path(td) / "live"),
                                "--pubkey", publish.public_key(seed)], capture_output=True, text=True, env=env, timeout=120)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    unittest.main(verbosity=2)
