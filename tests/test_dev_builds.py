"""Dev builds (.github/workflows/dev-builds.yml, scripts/ci/devbuild.py): built after CI passed on a push to dev,
published only on kaizensx/form-studio-dev, the newest 10 kept, read by the Dev update channel alone, and never
announced: the Discord bot, its workflow and the release draft all ignore -dev. tags."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts" / "ci"))

import devbuild  # noqa: E402

from form import updates  # noqa: E402

WF = ROOT / ".github" / "workflows"


def rel(tag, pre=True, i=0):
    return {"tag_name": tag, "prerelease": pre, "draft": False, "id": i, "name": tag, "html_url": "u", "assets": []}


class Version(unittest.TestCase):
    def test_tag_from_the_dev_version_and_the_run(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        tmp = Path(d.name) / "__init__.py"
        tmp.write_text('__version__ = "1.2.0-dev"\n')
        self.assertEqual(devbuild.version(57, tmp), "v1.2.0-dev.57")
        tmp.write_text('__version__ = "1.2.0"\n')
        with self.assertRaises(SystemExit):                    # a release commit is never a dev build
            devbuild.version(1, tmp)

    def test_a_dev_build_is_newer_than_dev_and_older_than_the_preview(self):
        self.assertTrue(updates.newer("1.2.0-dev.57", "1.2.0-dev"))
        self.assertTrue(updates.newer("1.2.0-dev.58", "1.2.0-dev.57"))
        self.assertFalse(updates.newer("1.2.0-dev.57", "1.2.0-dev.57"))
        self.assertTrue(updates.newer("1.2.0-preview.1", "1.2.0-dev.99"))


class Gate(unittest.TestCase):
    def test_ci_state(self):
        self.assertEqual(devbuild.ci_state([]), "waiting")
        self.assertEqual(devbuild.ci_state([{"event": "push", "status": "in_progress"}]), "waiting")
        self.assertEqual(devbuild.ci_state([{"event": "push", "status": "completed", "conclusion": "success"}]), "passed")
        self.assertEqual(devbuild.ci_state([{"event": "push", "status": "completed", "conclusion": "failure"}]), "failed")
        self.assertEqual(devbuild.ci_state([{"event": "schedule", "status": "completed", "conclusion": "success"}]),
                         "waiting")                                    # only the push of this commit counts
        rerun = [{"event": "push", "status": "completed", "conclusion": "failure", "run_attempt": 1, "id": 5},
                 {"event": "push", "status": "completed", "conclusion": "success", "run_attempt": 2, "id": 5}]
        self.assertEqual(devbuild.ci_state(rerun), "passed")

    def test_wait_ci_exit_codes(self):
        class GH:
            def __init__(self, runs):
                self.runs = runs

            def request(self, *a, **k):
                return {"workflow_runs": self.runs.pop(0)}
        done = [{"event": "push", "status": "completed", "conclusion": "success"}]
        self.assertEqual(devbuild.wait_ci(GH([[], done]), "a" * 40, every=0), 0)
        bad = [{"event": "push", "status": "completed", "conclusion": "cancelled"}]
        self.assertEqual(devbuild.wait_ci(GH([bad]), "a" * 40, every=0), devbuild.NOT_PASSED)


class Prune(unittest.TestCase):
    def test_keeps_the_newest_ten_dev_builds_and_nothing_else_is_touched(self):
        rs = [rel(f"v1.2.0-dev.{n}", i=n) for n in range(1, 16)] + [rel("v1.2.0"), rel("v1.3.0-preview.1")]
        gone = [r["tag_name"] for r in devbuild.to_prune(rs)]
        self.assertEqual(gone, [f"v1.2.0-dev.{n}" for n in range(5, 0, -1)])
        self.assertEqual(devbuild.to_prune(rs[:10]), [])

    def test_only_the_dev_repository(self):
        with self.assertRaises(SystemExit):
            devbuild.prune(mock.Mock(), "kaizensx/form-studio")
        with self.assertRaises(SystemExit):
            devbuild.prune(mock.Mock(), "kaizensx/form-studio-modules")       # the mirror is append-only
        gh = mock.Mock()
        gh.paginate.return_value = [rel(f"v1.2.0-dev.{n}", i=n) for n in range(1, 13)]
        self.assertEqual(devbuild.prune(gh, devbuild.DEV_REPO), ["v1.2.0-dev.2", "v1.2.0-dev.1"])
        paths = [c.args[1] for c in gh.request.call_args_list]
        self.assertEqual(paths, [f"/repos/{devbuild.DEV_REPO}/releases/2", f"/repos/{devbuild.DEV_REPO}/git/refs/tags/v1.2.0-dev.2",
                                 f"/repos/{devbuild.DEV_REPO}/releases/1", f"/repos/{devbuild.DEV_REPO}/git/refs/tags/v1.2.0-dev.1"])


class Channel(unittest.TestCase):
    def fetch(self, chan, lists):
        seen = []

        def get(url):
            seen.append(url)
            v = lists[url]
            if isinstance(v, Exception):
                raise v
            return v
        with mock.patch.object(updates, "_get", side_effect=get):
            out = updates._fetch(chan)
        return out, seen

    def test_only_dev_reads_the_dev_repository(self):
        self.assertEqual(updates.DEV_REPO, devbuild.DEV_REPO)
        self.assertNotIn(updates.DEV_LIST_API, updates.sources("stable") + updates.sources("preview"))
        self.assertIn(updates.DEV_LIST_API, updates.sources("dev"))
        main = [rel("v1.1.0", pre=False), rel("v1.2.0-preview.1")]
        dev = [rel("v1.2.0-dev.5"), rel("v1.2.0-dev.7")]
        lists = {updates.LIST_API: main, updates.DEV_LIST_API: dev, updates.API: main[0]}
        self.assertEqual(self.fetch("stable", lists)[1], [updates.API])
        out, seen = self.fetch("preview", lists)
        self.assertEqual((out["version"], seen), ("1.2.0-preview.1", [updates.LIST_API]))
        out, seen = self.fetch("dev", {**lists, updates.LIST_API: [rel("v1.1.0", pre=False)]})
        self.assertEqual(out["version"], "1.2.0-dev.7")
        self.assertIn(updates.DEV_LIST_API, seen)

    def test_the_dev_repository_offers_dev_builds_only_and_one_list_may_fail(self):
        lists = {updates.LIST_API: OSError("offline"), updates.DEV_LIST_API: [rel("v9.0.0", pre=False), rel("v1.2.0-dev.3")]}
        out, _ = self.fetch("dev", lists)
        self.assertEqual(out["version"], "1.2.0-dev.3")                     # v9.0.0 there is never offered
        with self.assertRaises(OSError):
            self.fetch("dev", {updates.LIST_API: OSError("x"), updates.DEV_LIST_API: OSError("y")})


class Workflows(unittest.TestCase):
    def test_dev_builds_run_on_push_to_dev_after_ci_and_publish_only_to_the_dev_repository(self):
        y = (WF / "dev-builds.yml").read_text(encoding="utf-8")
        on = y.split("\non:\n", 1)[1].split("\n\n", 1)[0]
        self.assertIn("push:\n    branches: [dev]", on)
        for t in ("workflow_run", "schedule", "workflow_dispatch", "release:"):   # these would run main's copy
            self.assertNotIn(t, on)
        self.assertIn("uses: ./.github/workflows/app-build.yml", y)
        self.assertIn("needs: gate", y)
        self.assertEqual(y.count("if: needs.gate.outputs.ok == 'true'"), 2)    # build and publish wait for CI
        self.assertEqual(set(re.findall(r"--repo (\S+)", y)), {"kaizensx/form-studio-dev"})
        self.assertIn("--prerelease", y)
        self.assertIn("SHA256SUMS", y)
        self.assertIn("prune --repo kaizensx/form-studio-dev --keep 10", y)

    def test_the_desktop_app_build_is_shared_and_dev_is_built_once(self):
        app = (WF / "app.yml").read_text(encoding="utf-8")
        self.assertIn("uses: ./.github/workflows/app-build.yml", app)
        self.assertIn("branches: [main]", app)                              # dev: dev-builds.yml
        self.assertIn("workflow_call:", (WF / "app-build.yml").read_text(encoding="utf-8"))

    def test_discord_and_the_release_draft_ignore_dev_builds(self):
        y = (WF / "discord.yml").read_text(encoding="utf-8")
        self.assertIn("!(github.event_name == 'release' && contains(github.event.release.tag_name, '-dev.'))", y)
        sys.path.insert(0, str(ROOT / "scripts" / "discord"))
        import post
        self.assertTrue(post.is_dev_build("v1.2.0-dev.57"))
        self.assertFalse(post.is_dev_build("v1.2.0-preview.1"))
        self.assertFalse(post.is_dev_build("v1.2.0"))
        import release_notes

        class GH:
            repo = "kaizensx/form-studio"
            posted = []

            def __init__(self, dry_run=False):
                pass

            def r(self, p):
                return p

            def paginate(self, path, limit):
                return [{"tag_name": "v1.2.0-dev.9", "published_at": "2026-12-05T00:00:00Z"},
                        {"tag_name": "v1.1.0", "published_at": "2026-11-20T00:00:00Z"}]

            def request(self, method, path, body=None):
                GH.posted.append((method, path))
                return {"items": []} if method == "GET" else {}
        with mock.patch.object(release_notes, "GitHub", GH):
            release_notes.cmd_draft(type("A", (), {"dry_run": True, "base": "dev"})())
        q = next(p for m, p in GH.posted if "search" in p)
        self.assertIn("2026-11-20", q)                       # since v1.1.0, not since the dev build

    def test_only_the_dev_builds_workflow_writes_to_the_dev_repository(self):
        for f in WF.glob("*.yml"):
            if re.search(r"--repo[ =]kaizensx/form-studio-dev\b", f.read_text(encoding="utf-8")):
                self.assertEqual(f.name, "dev-builds.yml", f.name)


if __name__ == "__main__":
    unittest.main()
