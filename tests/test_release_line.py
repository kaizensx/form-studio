"""One release line (docs/RELEASING.md): the releases on main, numbered vX.Y.Z (a fix is a patch release). No Dev or
Preview channel, no previews, no dev builds. The workflows build and announce only vX.Y.Z tags, nothing publishes to
another repository, and the release draft and the Discord bot ignore a pre-release or a suffixed tag."""
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "ci"))

WF = ROOT / ".github" / "workflows"


class Workflows(unittest.TestCase):
    def test_no_dev_builds_workflow_and_nothing_publishes_elsewhere(self):
        self.assertFalse((WF / "dev-builds.yml").exists())
        for f in WF.glob("*.yml"):
            text = f.read_text(encoding="utf-8")
            self.assertNotIn("form-studio-dev", text, f.name)
            self.assertNotIn("--prerelease", text, f.name)
            self.assertNotRegex(text, r"v\d[^ ]*-preview\.|-preview\.N", f.name)

    def test_only_release_tags_build_and_release(self):
        app = (WF / "app.yml").read_text(encoding="utf-8")
        self.assertIn('tags: ["v[0-9]+.[0-9]+.[0-9]+"]', app)
        self.assertIn('[[ "$TAG" =~ ^v[0-9]+\\.[0-9]+\\.[0-9]+$ ]]', app)
        self.assertIn("branches: [main]", app)
        build = (WF / "app-build.yml").read_text(encoding="utf-8")
        self.assertNotIn("inputs.version", build)                       # no dev build's number stamped in
        smoke = (WF / "release-smoke.yml").read_text(encoding="utf-8")
        self.assertNotIn("channel", smoke)
        self.assertIn("releases/latest", smoke)

    def test_discord_announces_only_releases(self):
        y = (WF / "discord.yml").read_text(encoding="utf-8")
        self.assertIn("github.event.release.prerelease || contains(github.event.release.tag_name, '-')", y)
        self.assertNotIn("Dev builds", re.search(r"workflow_run:\s*\n\s*workflows: \[([^\]]*)\]", y).group(1))


class Scripts(unittest.TestCase):
    def test_the_release_draft_starts_from_the_latest_release(self):
        import release_notes

        class GH:
            repo = "kaizensx/form-studio"
            posted = []

            def __init__(self, dry_run=False):
                pass

            def r(self, p):
                return p

            def paginate(self, path, limit):
                return [{"tag_name": "v1.2.0-dev.9", "published_at": "2026-12-05T00:00:00Z", "prerelease": True},
                        {"tag_name": "v1.2.0-preview.1", "published_at": "2026-12-04T00:00:00Z"},
                        {"tag_name": "v1.1.0", "published_at": "2026-11-20T00:00:00Z"}]

            def request(self, method, path, body=None):
                GH.posted.append((method, path))
                return {"items": []} if method == "GET" else {}
        with mock.patch.object(release_notes, "GitHub", GH):
            release_notes.cmd_draft(type("A", (), {"dry_run": True, "base": "dev"})())
        q = next(p for m, p in GH.posted if "search" in p)
        self.assertIn("2026-11-20", q)                                  # since v1.1.0, never a suffixed tag

    def test_ci_state_lives_in_common(self):
        import common
        self.assertEqual(common.ci_state([]), "waiting")
        self.assertEqual(common.ci_state([{"event": "push", "status": "in_progress"}]), "waiting")
        self.assertEqual(common.ci_state([{"event": "push", "status": "completed", "conclusion": "success"}]), "passed")
        self.assertEqual(common.ci_state([{"event": "push", "status": "completed", "conclusion": "failure"}]), "failed")
        self.assertEqual(common.ci_state([{"event": "schedule", "status": "completed", "conclusion": "success"}]),
                         "waiting")                                     # only the push of this commit counts
        rerun = [{"event": "push", "status": "completed", "conclusion": "failure", "run_attempt": 1, "id": 5},
                 {"event": "push", "status": "completed", "conclusion": "success", "run_attempt": 2, "id": 5}]
        self.assertEqual(common.ci_state(rerun), "passed")


class TheApp(unittest.TestCase):
    def test_the_version_is_plain(self):
        from form import __version__, shown_version
        self.assertRegex(shown_version(), r"^\d+\.\d+\.\d+$")
        self.assertEqual(shown_version(), shown_version(__version__))
        main = (ROOT / "form" / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn("setApplicationVersion(shown_version())", main)
        self.assertIn('cfg["data"]["dir"], shown_version())', main)     # Bridge.version, read by the QML


if __name__ == "__main__":
    unittest.main()
