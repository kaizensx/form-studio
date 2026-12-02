"""The release system (docs/RELEASING.md, *The release system*): the release gate, the next-version proposal, the
CycloneDX SBOM, the published status records and the Status page, and the rules every workflow keeps (actions pinned
by SHA, scheduled work wired to its record and its alerts). No network: every outside read is a stand-in."""
import shutil
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts" / "ci"))
sys.path.insert(0, str(ROOT / "site" / "tools"))

import next_version  # noqa: E402
import release_gate  # noqa: E402
import sbom  # noqa: E402
import status_data  # noqa: E402
import status_page  # noqa: E402

WF = ROOT / ".github" / "workflows"
NOW = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
SHA = "a" * 40
OLD = "b" * 40


def BK(a, b):
    """A diff that is release bookkeeping only."""
    return {"CHANGELOG.md": None}


def rel(tag, days_ago, pre=None, draft=False):
    return {"tag_name": tag, "draft": draft, "prerelease": ("-" in tag) if pre is None else pre,
            "published_at": (NOW - dt.timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "html_url": f"https://example.invalid/{tag}"}


CHANGELOG = "# Changelog\n\n## Unreleased\n\n### Added\n\n- A thing.\n\n### Fixed\n\n- A bug.\n\n## 1.1.0\n\n- Old.\n"


# ---- next_version ---------------------------------------------------------------------------------------------------

class NextVersion(unittest.TestCase):
    def p(self, kind, releases, changelog=CHANGELOG, subjects=(), dev=(1, 2, 0), tags=None):
        tags = tags if tags is not None else [r["tag_name"] for r in releases]
        return next_version.propose(kind, dev, tags, releases, changelog, list(subjects), now=NOW)

    def test_the_release_of_the_version_dev_carries(self):
        # one release line: no preview first, no soak; dev carries the plain number of the release it leads to
        p = self.p("stable", [rel("v1.1.0", 20)])
        self.assertEqual((p["tag"], p["version"], p["ready"]), ("v1.2.0", "1.2.0", True))
        p = self.p("stable", [rel("v1.1.0", 20), rel("v1.2.0", 1)])
        self.assertFalse(p["ready"])
        self.assertIn("already released", " ".join(p["reasons"]))

    def test_no_preview_kind(self):
        with self.assertRaises(ValueError):
            self.p("preview", [rel("v1.1.0", 20)])
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "ci" / "next_version.py"), "--kind", "preview"],
                           capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertEqual(r.returncode, 2)                                     # argparse: not a choice

    def test_auto_picks_the_release_or_a_patch(self):
        self.assertEqual(self.p("auto", [rel("v1.1.0", 20)])["kind"], "stable")
        fixes = "## Unreleased\n\n### Fixed\n\n- A crash.\n\n## 1.2.0\n"
        p = self.p("auto", [rel("v1.1.0", 20), rel("v1.2.0", 2)], changelog=fixes)
        self.assertEqual((p["kind"], p["tag"], p["ready"]), ("patch", "v1.2.1", True))

    def test_a_patch_carries_fixes_only(self):
        self.assertFalse(self.p("patch", [rel("v1.1.0", 20)])["ready"])          # Unreleased adds features
        fixes = "## Unreleased\n\n### Fixed\n\n- A crash.\n\n## 1.1.0\n"
        p = self.p("patch", [rel("v1.1.0", 20)], changelog=fixes)
        self.assertEqual((p["tag"], p["ready"]), ("v1.1.1", True))

    def test_breaking_changes_make_the_next_version_major(self):
        brk = "## Unreleased\n\n### Breaking\n\n- The archive format changed.\n\n## 1.1.0\n"
        p = self.p("stable", [rel("v1.1.0", 20)], changelog=brk)
        self.assertEqual(p["tag"], "v2.0.0")
        self.assertFalse(p["ready"])                                          # dev must say 2.0.0 first
        self.assertTrue(any("to 2.0.0 first" in n for n in p["notes"]))
        p = self.p("stable", [rel("v1.1.0", 20)], subjects=["BREAKING: MCP tool renamed"])
        self.assertEqual(p["version"], "2.0.0")
        self.assertTrue(self.p("stable", [rel("v1.1.0", 20)], changelog=brk, dev=(2, 0, 0))["ready"])

    def test_old_suffixed_tags_and_drafts_never_count(self):
        p = self.p("stable", [rel("v1.1.0", 20), rel("v1.2.0-dev.57", 0), rel("v1.2.0-preview.1", 0),
                              rel("v1.2.0", 0, draft=True)], tags=["v1.1.0"])
        self.assertEqual((p["tag"], p["ready"], p["latest_stable"]), ("v1.2.0", True, "1.1.0"))

    def test_no_unreleased_notes_is_not_ready(self):
        self.assertFalse(self.p("stable", [rel("v1.1.0", 20)], changelog="## 1.1.0\n")["ready"])

    def test_the_command_line_on_this_checkout(self):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "ci" / "next_version.py"), "--json"],
                           capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertIn(r.returncode, (0, 3), r.stderr)
        p = json.loads(r.stdout)
        self.assertRegex(p["tag"], r"^v\d+\.\d+\.\d+$")


# ---- the release gate -----------------------------------------------------------------------------------------------

def nightly_doc(*runs):
    return json.dumps({"schema": 1, "runs": [{"commit": c, "result": r, "date": "2026-12-09T01:20:00Z"} for c, r in runs]}).encode()


def compat_doc(entries, generated="2026-12-10T05:00:00Z"):
    return json.dumps({"schema": 1, "generated": generated, "entries": entries}).encode()


VERSION_PATCH = ('diff --git a/form/__init__.py b/form/__init__.py\n--- a/form/__init__.py\n+++ b/form/__init__.py\n'
                 '@@ -1 +1 @@\n-__version__ = "1.1.0"\n+__version__ = "1.2.0"\n')


class FakeEnv:
    """Everything the gate reads from outside, set per test."""

    def __init__(self, **kw):
        self.sha = SHA
        self.files = {"form/__init__.py": '__version__ = "1.2.0"\n',
                      "CHANGELOG.md": CHANGELOG.replace("## Unreleased", "## 1.2.0"),
                      "form/modules/lock.json": json.dumps({"apps": {"slicer.prusa": {"version": "2.9.7"}}})}
        self.states = {"ci.yml": "passed", "ui.yml": "passed"}
        self.urls = {release_gate.NIGHTLY_URL: nightly_doc((SHA, "passed"))}
        body = compat_doc([{"program": "slicer.prusa", "version": "2.9.7", "platform": "linux-x86_64", "app": "dev",
                            "verdict": "works"}])
        self.set_compat(body)
        self.ancestors = {OLD}
        self.diff = ["CHANGELOG.md", "form/__init__.py"]
        self.patches = {"form/__init__.py": VERSION_PATCH}
        self.main_nightly = True
        self.neutral = (True, "OK")
        self.mirror_ok = (True, "430 assets resolve")
        self.main = True
        self.published = ["1.1.0"]
        self.sign = None
        self.__dict__.update(kw)

    def set_compat(self, body):
        self.urls[release_gate.COMPAT_URL] = body
        self.urls[release_gate.COMPAT_URL + ".sha256"] = hashlib.sha256(body).hexdigest().encode()

    def now(self):
        return NOW

    def file(self, p):
        return self.files.get(p)

    def is_ancestor(self, a, b):
        return a in self.ancestors

    def changes(self, a, b):
        return {p: self.patches.get(p) for p in self.diff}

    def shards_of(self, r):
        return r.get("shards") or {}

    def on_main(self):
        return self.main

    def releases(self):
        return list(self.published)

    def signing(self):
        return self.sign

    def fetch(self, url):
        return self.urls.get(url)

    def workflow_state(self, wf):
        return self.states.get(wf, "waiting")

    def main_has(self, path):
        return self.main_nightly

    def neutral_names(self):
        return self.neutral

    def mirror(self):
        return self.mirror_ok


def cond(res, name):
    return next(r for r in res["conditions"] if r["name"] == name)


class Gate(unittest.TestCase):
    def test_every_condition_green_passes(self):
        res = release_gate.gate("v1.2.0", FakeEnv())
        self.assertTrue(res["passed"], release_gate.report(res))
        self.assertEqual({r["name"] for r in res["conditions"]},
                         {"on main", "version", "changelog", "neutral names", "full suite", "release check", "nightly",
                          "compat", "mirror", "signing"})

    def test_each_condition_alone_refuses(self):
        cases = {
            "version": dict(files={**FakeEnv().files, "form/__init__.py": '__version__ = "1.2.0-dev"\n'}),
            "changelog": dict(files={**FakeEnv().files, "CHANGELOG.md": "## 1.1.0\n- old\n"}),
            "neutral names": dict(neutral=(False, "FAILED (failures=1)")),
            "full suite": dict(states={"ci.yml": "failed", "ui.yml": "passed"}),
            "mirror": dict(mirror_ok=(False, "MISSING 404")),
            "on main": dict(main=False),
        }
        for name, kw in cases.items():
            with self.subTest(name):
                res = release_gate.gate("v1.2.0", FakeEnv(**kw))
                self.assertFalse(res["passed"])
                self.assertFalse(cond(res, name)["ok"])

    def test_a_stable_release_needs_its_own_section(self):
        env = FakeEnv(files={**FakeEnv().files, "CHANGELOG.md": CHANGELOG})
        self.assertFalse(release_gate.gate("v1.2.0", env)["passed"])            # only Unreleased: refused
        env.files["CHANGELOG.md"] = CHANGELOG.replace("## Unreleased", "## 1.2.0")
        self.assertTrue(release_gate.gate("v1.2.0", env)["passed"])

    def test_nightly_on_an_ancestor_counts_only_across_release_bookkeeping(self):
        env = FakeEnv(urls={**FakeEnv().urls, release_gate.NIGHTLY_URL: nightly_doc((OLD, "passed"))})
        self.assertTrue(cond(release_gate.gate("v1.2.0", env), "release check")["ok"])
        env.diff = ["CHANGELOG.md", "form/app/qml/Main.qml"]
        r = cond(release_gate.gate("v1.2.0", env), "release check")
        self.assertFalse(r["ok"])
        self.assertIn("Main.qml", r["detail"])
        # the release tooling is not in the app and CI on the commit tests it: it keeps the ancestor's nightly
        env.diff = ["CHANGELOG.md", "scripts/ci/release_gate.py", "scripts/compat/watch.py"]
        self.assertTrue(cond(release_gate.gate("v1.2.0", env), "release check")["ok"])
        env.diff = ["scripts/ci/release_gate.py", "form/studio.py"]
        self.assertFalse(cond(release_gate.gate("v1.2.0", env), "release check")["ok"])

    def test_the_bookkeeping_exemption_is_narrow(self):
        env = FakeEnv(urls={**FakeEnv().urls, release_gate.NIGHTLY_URL: nightly_doc((OLD, "passed"))})
        # the version line alone in form/__init__.py and pyproject.toml is bookkeeping; anything else in them is not
        env.diff = ["form/__init__.py", "pyproject.toml"]
        env.patches = {"form/__init__.py": VERSION_PATCH,
                       "pyproject.toml": '@@ -3 +3 @@\n-version = "1.1.0"\n+version = "1.2.0"\n'}
        self.assertTrue(cond(release_gate.gate("v1.2.0", env), "release check")["ok"])
        env.patches["form/__init__.py"] = VERSION_PATCH + '@@ -9 +9 @@\n-DEBUG = False\n+DEBUG = True\n'
        r = cond(release_gate.gate("v1.2.0", env), "release check")
        self.assertFalse(r["ok"])
        self.assertIn("form/__init__.py", r["detail"])
        env.patches = {"pyproject.toml": '@@ -20 +20 @@\n-  "numpy<3",\n+  "numpy<4",\n'}
        self.assertFalse(cond(release_gate.gate("v1.2.0", env), "release check")["ok"])
        # tooling by exact name: a new file under scripts/ci/ or scripts/compat/ is not tooling
        for path in ("scripts/ci/ui_shards.py", "scripts/ci/sign_macos.sh", "scripts/compat/new_adapter.py"):
            env.diff, env.patches = ["CHANGELOG.md", path], {}
            self.assertFalse(cond(release_gate.gate("v1.2.0", env), "release check")["ok"], path)
        self.assertEqual(release_gate.beyond_bookkeeping({"docs/RELEASING.md": None, "CHANGELOG.md": None}), [])
        self.assertEqual(release_gate.beyond_bookkeeping(None), ["(the diff could not be read)"])

    def test_the_local_diff_has_no_renames(self):
        seen = []
        env = release_gate.Env.__new__(release_gate.Env)
        env.git = lambda *a: seen.append(a) or ("form/__init__.py\0x.py\0" if "--name-only" in a else "@@\n")
        got = env.changes("a1", "b2")
        self.assertEqual(set(got), {"form/__init__.py", "x.py"})
        self.assertTrue(all("--no-renames" in a for a in seen))
        self.assertIsNone(got["x.py"])

    def test_a_partial_nightly_names_what_it_carried_and_from_an_ancestor_only(self):
        old = {"commit": OLD, "result": "passed", "date": "2026-12-08T01:20:00Z", "run_url": "u",
               "shards": {"journeys:Linux x64:1/6": "passed", "journeys:macOS arm64:2/6": "passed"}}
        rec = {"commit": SHA, "result": "passed", "date": "2026-12-09T01:20:00Z", "partial": ["journeys:Windows x64:6/6"],
               "carried": {"journeys:Linux x64:1/6": {"commit": OLD, "run_url": "u"},
                           "journeys:macOS arm64:2/6": {"commit": OLD, "run_url": "u"}}}
        env = FakeEnv(urls={**FakeEnv().urls,
                            release_gate.NIGHTLY_URL: json.dumps({"schema": 1, "runs": [old, rec]}).encode()})
        r = cond(release_gate.gate("v1.2.0", env), "release check")
        self.assertTrue(r["ok"], r)
        self.assertIn(f"Linux x64:1/6, macOS arm64:2/6 from {OLD[:10]}", r["detail"])
        env.ancestors = set()                                   # carried from a commit that is not an ancestor
        r = cond(release_gate.gate("v1.2.0", env), "release check")
        self.assertFalse(r["ok"])
        self.assertIn("not an ancestor", r["detail"])

    def test_a_failed_newer_nightly_refuses(self):
        env = FakeEnv(urls={**FakeEnv().urls, release_gate.NIGHTLY_URL: nightly_doc((OLD, "passed"), (OLD, "failed"))})
        self.assertFalse(cond(release_gate.gate("v1.2.0", env), "release check")["ok"])
        env = FakeEnv(urls={**FakeEnv().urls, release_gate.NIGHTLY_URL: nightly_doc((SHA, "failed"))})
        self.assertFalse(release_gate.gate("v1.2.0", env)["passed"])

    def test_the_nightly_row_reports_and_never_refuses(self):
        """The full night (every journey, timing and memory too) is reported from this commit or an ancestor; a
        release needs only the release check on its own commit (the unit suites and the essentials)."""
        full = {"commit": OLD, "result": "failed", "release": "passed", "date": "2026-12-08T01:20:00Z",
                "run_url": "https://github.com/x/actions/runs/1",
                "systems": {"Linux x64": {"unit": "passed", "essentials": "passed", "journeys": "failed",
                                          "required": ["unit", "essentials", "journeys"]}}}
        check = {"commit": SHA, "result": "failed", "release": "passed", "date": "2026-12-09T01:20:00Z",
                 "partial": ["essentials:Linux x64", "essentials:Windows x64", "essentials:macOS arm64"], "carried": {}}
        env = FakeEnv(urls={**FakeEnv().urls,
                            release_gate.NIGHTLY_URL: json.dumps({"schema": 1, "runs": [full, check]}).encode()},
                      diff=["form/app/qml/Main.qml"])
        res = release_gate.gate("v1.2.0", env)
        self.assertTrue(res["passed"], release_gate.report(res))
        self.assertTrue(cond(res, "release check")["ok"])
        n = cond(res, "nightly")
        self.assertEqual(n["ok"], "noted")
        self.assertIn(f"failed on an ancestor, {OLD[:10]}", n["detail"])
        self.assertIn("Linux x64 journeys", n["detail"])
        self.assertIn("runs/1", n["detail"])
        # no full night anywhere: still noted, never a refusal
        env.urls[release_gate.NIGHTLY_URL] = json.dumps({"schema": 1, "runs": [check]}).encode()
        self.assertEqual(cond(release_gate.gate("v1.2.0", env), "nightly")["ok"], "noted")
        # but the release check is this commit's own: an ancestor's pass does not carry across code changes
        env.urls[release_gate.NIGHTLY_URL] = json.dumps({"schema": 1, "runs": [{**full, "result": "passed"}]}).encode()
        res = release_gate.gate("v1.2.0", env)
        self.assertFalse(res["passed"])
        self.assertFalse(cond(res, "release check")["ok"])
        self.assertEqual(cond(res, "nightly")["ok"], "noted")

    def test_no_nightly_record_refuses(self):
        env = FakeEnv(urls={k: v for k, v in FakeEnv().urls.items() if k != release_gate.NIGHTLY_URL})
        res = release_gate.gate("v1.2.0", env)
        self.assertFalse(res["passed"])
        self.assertIsNone(cond(res, "release check")["ok"])

    def test_a_not_working_pinned_program_refuses(self):
        env = FakeEnv()
        env.set_compat(compat_doc([{"program": "slicer.prusa", "version": "2.9.7", "platform": "windows-x86_64",
                                    "app": "dev", "verdict": "not_working"}]))
        r = cond(release_gate.gate("v1.2.0", env), "compat")
        self.assertFalse(r["ok"])
        self.assertIn("slicer.prusa 2.9.7", r["detail"])

    def test_a_not_working_the_last_release_has_too_is_noted_not_refused(self):
        env = FakeEnv()
        env.set_compat(compat_doc([
            {"program": "slicer.prusa", "version": "2.9.7", "platform": "windows-x86_64", "app": "dev", "verdict": "not_working"},
            {"program": "slicer.prusa", "version": "2.9.7", "platform": "windows-x86_64", "app": "1.1.0", "verdict": "not_working"}]))
        r = cond(release_gate.gate("v1.2.0", env), "compat")
        self.assertTrue(r["ok"])
        self.assertIn("already ❌ with 1.1.0", r["detail"])
        # the same program working with the last release: new with this one, so it refuses
        env.set_compat(compat_doc([
            {"program": "slicer.prusa", "version": "2.9.7", "platform": "windows-x86_64", "app": "dev", "verdict": "not_working"},
            {"program": "slicer.prusa", "version": "2.9.7", "platform": "windows-x86_64", "app": "1.1.0", "verdict": "works"}]))
        self.assertFalse(cond(release_gate.gate("v1.2.0", env), "compat")["ok"])

    def test_a_not_working_newer_or_other_app_version_does_not_refuse(self):
        env = FakeEnv()
        env.set_compat(compat_doc([
            {"program": "slicer.prusa", "version": "2.9.8", "platform": "linux-x86_64", "app": "dev", "verdict": "not_working"},
            {"program": "slicer.prusa", "version": "2.9.7", "platform": "linux-x86_64", "app": "dev", "verdict": "works"},
            {"program": "slicer.prusa", "version": "2.9.7", "platform": "linux-x86_64", "app": "1.0.0", "verdict": "not_working"}]))
        self.assertTrue(cond(release_gate.gate("v1.2.0", env), "compat")["ok"])

    def test_compat_list_must_match_its_hash_and_be_recent(self):
        env = FakeEnv()
        env.urls[release_gate.COMPAT_URL + ".sha256"] = b"0" * 64
        self.assertFalse(cond(release_gate.gate("v1.2.0", env), "compat")["ok"])
        env = FakeEnv()
        env.set_compat(compat_doc([], generated="2026-11-01T00:00:00Z"))
        self.assertIn("days old", cond(release_gate.gate("v1.2.0", env), "compat")["detail"])

    def test_bootstrap_only_while_main_has_no_nightly(self):
        missing = {k: v for k, v in FakeEnv().urls.items() if k not in (release_gate.NIGHTLY_URL, release_gate.COMPAT_URL,
                                                                          release_gate.COMPAT_URL + ".sha256")}
        env = FakeEnv(urls=dict(missing), main_nightly=False)
        res = release_gate.gate("v1.2.0", env, bootstrap=True)
        self.assertTrue(res["passed"], release_gate.report(res))
        self.assertEqual(cond(res, "compat")["ok"], "noted")
        self.assertIn("Interface tests", cond(res, "release check")["detail"])
        env.states["ui.yml"] = "failed"                                       # the stand-in must pass too
        self.assertFalse(release_gate.gate("v1.2.0", env, bootstrap=True)["passed"])
        env = FakeEnv(urls=dict(missing), main_nightly=True)                  # the bootstrap is over
        res = release_gate.gate("v1.2.0", env, bootstrap=True)
        self.assertFalse(res["passed"])
        self.assertFalse(cond(res, "bootstrap")["ok"])

    def test_only_release_tags(self):
        for bad in ("v1.2.0-dev.57", "v1.2.0-preview.1", "v1.2.1-preview.1", "1.2.0", "v1.2"):
            with self.subTest(bad), self.assertRaises(ValueError):
                release_gate.kind_of(bad)
        self.assertEqual(release_gate.kind_of("v1.1.1")[0], "patch")
        self.assertEqual(release_gate.main(["--tag", "v1.2.0-dev.57"]), 1)

    def test_a_non_empty_unreleased_refuses(self):
        text = "## Unreleased\n\n### Fixed\n\n- A late fix.\n\n## 1.2.0\n\n- The release.\n"
        r = cond(release_gate.gate("v1.2.0", FakeEnv(files={**FakeEnv().files, "CHANGELOG.md": text})), "changelog")
        self.assertFalse(r["ok"])
        self.assertIn("fold them into ## 1.2.0", r["detail"])
        for ok in ("## Unreleased\n\n## 1.2.0\n\n- The release.\n", "## Unreleased\n\n### Fixed\n\n## 1.2.0\n\n- x\n"):
            env = FakeEnv(files={**FakeEnv().files, "CHANGELOG.md": ok})
            self.assertTrue(cond(release_gate.gate("v1.2.0", env), "changelog")["ok"], ok)
        env = FakeEnv(files={**FakeEnv().files, "form/__init__.py": '__version__ = "1.2.1"\n',
                             "CHANGELOG.md": "## Unreleased\n\n- x\n\n## 1.2.1\n\n- fix\n"})
        self.assertFalse(cond(release_gate.gate("v1.2.1", env), "changelog")["ok"])          # a patch too

    def test_zero_verdicts_is_not_available_except_for_the_first_of_a_line(self):
        env = FakeEnv()
        env.set_compat(compat_doc([{"program": "slicer.prusa", "version": "2.9.7", "platform": "linux-x86_64",
                                    "app": "0.9.0", "verdict": "works"}]))
        r = cond(release_gate.gate("v1.2.0", env), "compat")
        self.assertIsNone(r["ok"])                                    # 1.1.0 is out: 1.2.0 needs verdicts
        self.assertFalse(release_gate.gate("v1.2.0", env)["passed"])
        env.published = []                                            # the launch: no release of 1.x is published
        r = cond(release_gate.gate("v1.2.0", env), "compat")
        self.assertEqual(r["ok"], "noted")
        self.assertIn("first release of the 1.x line", r["detail"])
        env.published = ["0.9.0"]                                     # a new major line
        self.assertEqual(cond(release_gate.gate("v1.2.0", env), "compat")["ok"], "noted")

    def test_verdicts_of_a_deleted_release_never_count(self):
        # compat.json still has the old 1.1.0's ❌, but 1.1.0 is not on GitHub any more: dev's ❌ is new, and refuses
        entries = [
            {"program": "slicer.prusa", "version": "2.9.7", "platform": "windows-x86_64", "app": "dev", "verdict": "not_working"},
            {"program": "slicer.prusa", "version": "2.9.7", "platform": "windows-x86_64", "app": "1.1.0", "verdict": "not_working"}]
        env = FakeEnv(published=[])
        env.set_compat(compat_doc(entries))
        self.assertFalse(cond(release_gate.gate("v1.0.0", FakeEnv(
            published=[], urls=env.urls, files={**env.files, "form/__init__.py": '__version__ = "1.0.0"\n',
                                                "CHANGELOG.md": "## Unreleased\n\n## 1.0.0\n\n- Launch.\n"})), "compat")["ok"])
        env.published = ["1.1.0"]
        self.assertTrue(cond(release_gate.gate("v1.2.0", env), "compat")["ok"])

    def test_signing_is_shown_and_never_refuses(self):
        res = release_gate.gate("v1.2.0", FakeEnv(sign={"macos": False, "notarized": False, "windows": False}))
        self.assertTrue(res["passed"])
        r = cond(res, "signing")
        self.assertEqual(r["ok"], "noted")
        self.assertIn("unsigned", r["detail"])
        self.assertIn("⚠️ noted", release_gate.report(res))
        self.assertTrue(cond(release_gate.gate("v1.2.0", FakeEnv(sign={"macos": True, "notarized": True, "windows": True})),
                             "signing")["ok"])
        self.assertEqual(cond(release_gate.gate("v1.2.0", FakeEnv()), "signing")["ok"], "noted")    # a local run
        import release_notes
        st = release_notes.signing_state({"FORM_SIGN_MACOS": "false", "FORM_SIGN_NOTARY": "false",
                                          "FORM_SIGN_WINDOWS": "false"})
        self.assertEqual(st, {"macos": False, "notarized": False, "windows": False})
        self.assertIsNone(release_notes.signing_state({}))
        notes = release_notes.notes_for("v1.2.0", "## 1.2.0\n\n- x\n", st)
        self.assertIn("### Signing", notes)
        self.assertIn("not signed with an Apple Developer ID", notes)
        self.assertIn("not code-signed", notes)
        self.assertNotIn("### Signing", release_notes.notes_for("v1.2.0", "## 1.2.0\n\n- x\n",
                                                                {"macos": True, "notarized": True, "windows": True}))
        y = (WF / "app.yml").read_text(encoding="utf-8")
        self.assertEqual(y.count("FORM_SIGN_MACOS: ${{ secrets.MACOS_CERTIFICATE_P12 != '' }}"), 2)   # gate and notes


class Laundering(unittest.TestCase):
    """B3: a partial nightly never carries a shard over a newer failure of it, nor across code changes."""
    A, B = "a" * 39 + "1", SHA

    def jobs(self, **fail):
        return _jobs(**fail)

    def anc(self, a, b):
        return (a, b) == (self.A, self.B)

    def test_a_passes_b_fails_essentials_a_partial_run_on_b_does_not_pass(self):
        n = 4
        a = status_data.nightly_record(self.jobs(), self.A, "v", "u-a")
        b = status_data.nightly_record(self.jobs(**{"essentials (Linux x64)": "failure"}), self.B, "v", "u-b")
        self.assertEqual((a["release"], b["release"]), ("passed", "failed"))
        # the partial run re-runs a journey shard only; the essentials must not be carried from A over B's failure
        sel = status_data.parse_selection("journeys:Windows x64:1", n)
        units = [j for j in JOBS if "test (" in j["name"]]
        part = status_data.nightly_record(units + [{"name": "journeys (Windows x64, 1/4)", "conclusion": "success"}],
                                          self.B, "v", "u-p", selection=sel, journey_shards=n, prev_runs=[a, b],
                                          is_ancestor=self.anc, changes=lambda x, y: {})
        self.assertNotIn("essentials:Linux x64", part["carried"])
        self.assertEqual(part["shards"]["essentials:Linux x64"], "missing")
        self.assertEqual(part["release"], "failed")
        self.assertIn("essentials:Windows x64", part["carried"])         # passed on B itself: carried
        self.assertEqual(part["carried"]["essentials:Windows x64"]["commit"], self.B)
        # the gate refuses it, and refuses a record that claims the laundered carry too
        doc = {"schema": 1, "runs": [dict(a, date="2026-12-08T01:00:00Z"), dict(b, date="2026-12-09T01:00:00Z"),
                                     dict(part, date="2026-12-09T05:00:00Z")]}
        env = FakeEnv(urls={**FakeEnv().urls, release_gate.NIGHTLY_URL: json.dumps(doc).encode()}, ancestors={self.A})
        self.assertFalse(cond(release_gate.gate("v1.2.0", env), "release check")["ok"])
        forged = dict(part, release="passed", result="passed",
                      carried={**part["carried"], "essentials:Linux x64": {"commit": self.A, "run_url": "u-a"}})
        doc["runs"][-1] = forged
        env.urls[release_gate.NIGHTLY_URL] = json.dumps(doc).encode()
        r = cond(release_gate.gate("v1.2.0", env), "release check")
        self.assertFalse(r["ok"])
        self.assertIn("essentials:Linux x64", r["detail"])

    def test_a_failure_on_a_commit_between_is_never_skipped_even_if_older(self):
        mid = "c" * 40
        anc = lambda a, b: (a, b) in {(self.A, mid), (self.A, self.B), (mid, self.B)}     # noqa: E731
        k = "essentials:Linux x64"
        fail_mid = {"commit": mid, "shards": {k: "failed"}}
        pass_a = {"commit": self.A, "shards": {k: "passed"}}
        sel = status_data.parse_selection("journeys:Windows x64:1", 4)
        # mid's failure was recorded before A's (re-run) pass: still in between, still no carry
        r = status_data.carry_from(k, self.B, [fail_mid, pass_a], anc, lambda x, y: [], lambda r: r["shards"])
        self.assertIsNone(r)
        self.assertIsNotNone(sel)
        # no failure in between and only bookkeeping since A: carried; code changed since A: not
        self.assertIs(status_data.carry_from(k, self.B, [pass_a], anc, lambda x, y: [], lambda r: r["shards"]), pass_a)
        self.assertIsNone(status_data.carry_from(k, self.B, [pass_a], anc, lambda x, y: ["form/studio.py"],
                                                 lambda r: r["shards"]))
        # a failure on A itself after its pass: the newer verdict wins
        self.assertIsNone(status_data.carry_from(k, self.B, [pass_a, {"commit": self.A, "shards": {k: "failed"}}],
                                                 anc, lambda x, y: [], lambda r: r["shards"]))
        # without a diff to read, only the same commit carries
        part = status_data.nightly_record([j for j in JOBS if "test (" in j["name"]], self.B, "v", "u",
                                          selection=sel, journey_shards=4, prev_runs=[pass_a], is_ancestor=anc)
        self.assertNotIn(k, part["carried"])


class ReleaseWorkflow(unittest.TestCase):
    def test_the_tag_gate_never_bootstraps_and_the_flag_stays_for_its_one_use(self):
        y = (WF / "app.yml").read_text(encoding="utf-8")
        runs = [ln for ln in y.splitlines() if "release_gate.py" in ln and not ln.strip().startswith("#")]
        self.assertTrue(runs)
        self.assertFalse(any("--bootstrap" in ln for ln in runs), runs)
        self.assertIn("--bootstrap", release_gate.__doc__)                 # documented, and still parsed
        ap_ok = release_gate.main.__code__.co_consts
        self.assertTrue(any(isinstance(c, str) and "--bootstrap" in c for c in ap_ok))

    def test_only_a_draft_release_is_updated(self):
        y = (WF / "app.yml").read_text(encoding="utf-8")
        step = y[y.index("Create or update the release"):]
        self.assertIn('gh release view "$TAG" --json isDraft --jq .isDraft', step)
        self.assertLess(step.index("isDraft"), step.index("gh release upload"))
        self.assertIn('[ "$DRAFT" = "true" ] || {', step)

    def test_the_site_never_shows_a_version_from_before_the_launch(self):
        import compat_programs
        from form.bench import publish
        with tempfile.TemporaryDirectory() as d:                     # no status.json: "—", never a local tag
            self.assertEqual(compat_programs.published_stable(Path(d)), "")
        page = (ROOT / "site" / "compat" / "index.html").read_text(encoding="utf-8")
        stable = re.search(r"Form Studio stable <b>([^<]*)</b>", page).group(1)
        self.assertNotIn(stable, ("1.1.0", "1.2.0"))
        self.assertEqual(publish._shown_version("1.0.0"), "1.0.0")
        self.assertTrue(publish._shown_version("1.2.0-dev").startswith("—"))
        for f in ("site/benchmarks.html", "docs/BENCHMARKS.md"):
            self.assertNotRegex((ROOT / f).read_text(encoding="utf-8"), r"Form Studio \d+\.\d+\.\d+-dev", f)

    def test_the_cla_links_the_agreement_on_main(self):
        y = (WF / "cla.yml").read_text(encoding="utf-8")
        for url in re.findall(r"https://github.com/kaizensx/form-studio/blob/(\w+)/(\S+?)[)\s]", y):
            self.assertEqual(url, ("main", "CLA.md"))
        self.assertTrue((ROOT / "CLA.md").is_file())


# ---- the SBOM -------------------------------------------------------------------------------------------------------

class Sbom(unittest.TestCase):
    def setUp(self):
        self.lock_raw = (ROOT / "form" / "modules" / "lock.json").read_bytes()
        self.lock = json.loads(self.lock_raw)
        import tomllib
        self.pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def doc(self, pins):
        return sbom.build("1.2.0-dev.5", self.pyproject, self.lock, self.lock_raw, pins, "test", "2026-12-10T00:00:00Z")

    def test_the_app_and_the_lock_are_described_and_valid(self):
        d = self.doc({"*": sbom.read_pins((ROOT / "requirements.lock").read_text(encoding="utf-8"))})
        self.assertEqual(sbom.problems(d), [])
        self.assertEqual(d["specVersion"], "1.6")
        self.assertEqual(d["metadata"]["component"]["version"], "1.2.0-dev.5")
        names = {c["name"] for c in d["components"]}
        self.assertIn("build123d", names)
        mods = d["components"][-1]
        self.assertEqual((mods["name"], mods["version"]), ("form-studio-modules", self.lock["tag"]))
        self.assertEqual(mods["hashes"][0]["content"], hashlib.sha256(self.lock_raw).hexdigest())
        # every file the lock names is there once, with the lock's SHA-256 (a split file whole, not its parts)
        want = {f["name"]: f["sha256"] for f in self.lock["files"] if not f.get("part_of")}
        got = {}
        for c in mods["components"]:
            fname = next((p["value"] for p in c.get("properties", []) if p["name"] == "form-studio:file"), c["name"])
            got[fname] = c["hashes"][0]["content"]
        self.assertEqual(got, want)

    def test_freeze_files_name_the_platforms(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        (Path(d.name) / "freeze-FORM-macos-arm64.zip.txt").write_text("PySide6==6.12.0\nnumpy==2.5.5\n-e file:///x\n", encoding="utf-8")
        (Path(d.name) / "freeze-FORM-windows-x64.zip.txt").write_text("numpy==2.5.5\npywin32==311\n", encoding="utf-8")
        pins = sbom.freezes([d.name])
        self.assertEqual(set(pins), {"macos-arm64", "windows-x86_64"})
        doc = self.doc(pins)
        self.assertEqual(sbom.problems(doc), [])
        np_ = next(c for c in doc["components"] if c["name"] == "numpy")
        self.assertEqual({p["value"] for p in np_["properties"]}, {"macos-arm64", "windows-x86_64"})
        self.assertTrue(any(c["purl"] == "pkg:pypi/pyside6@6.12.0" for c in doc["components"] if "purl" in c))

    def test_same_inputs_same_document(self):
        pins = {"*": {"numpy": "2.5.5"}}
        self.assertEqual(self.doc(pins)["serialNumber"], self.doc(pins)["serialNumber"])
        self.assertNotEqual(self.doc(pins)["serialNumber"], self.doc({"*": {"numpy": "2.5.6"}})["serialNumber"])

    def test_the_checker_finds_what_a_reader_would_refuse(self):
        d = self.doc({"*": {"numpy": "2.5.5"}})
        d["components"].append(dict(d["components"][0]))                     # a bom-ref twice
        d["components"][0]["hashes"] = [{"alg": "MD5", "content": "x"}]
        d["dependencies"][0]["dependsOn"].append("nothing")
        bad = " ".join(sbom.problems(d))
        for word in ("twice", "hash", "unknown bom-ref"):
            self.assertIn(word, bad)

    def test_the_command_line_writes_and_checks(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        out = Path(d.name) / "x.cdx.json"
        self.assertEqual(sbom.main(["--out", str(out), "--version", "1.2.0"]), 0)
        self.assertEqual(sbom.main(["--check", str(out)]), 0)


# ---- the status records and the Status page -------------------------------------------------------------------------

JOBS = [{"name": "unit / test (ubuntu-latest)", "conclusion": "success"},
        {"name": "unit / test (macos-latest)", "conclusion": "success"},
        {"name": "test (windows-latest)", "conclusion": "success"},
        {"name": "shard (windows-latest, 1/5)", "conclusion": "success"},
        {"name": "journeys (Linux x64, 1/4)", "conclusion": "success"},
        {"name": "journeys (Linux x64, 2/4)", "conclusion": "success"},
        {"name": "journeys (Windows x64, 1/4)", "conclusion": "success"},
        {"name": "journeys (macOS arm64, 1/4)", "conclusion": "success"},
        {"name": "essentials (Linux x64)", "conclusion": "success"},
        {"name": "essentials (Windows x64)", "conclusion": "success"},
        {"name": "essentials (macOS arm64)", "conclusion": "success"},
        {"name": "Record and report", "conclusion": None, "status": "in_progress"}]


class Status(unittest.TestCase):
    def test_a_night_passes_only_when_every_required_part_passed(self):
        r = status_data.nightly_record(JOBS, SHA, "1.2.0-dev", "u")
        self.assertEqual(r["result"], "passed")
        jobs = [dict(j) for j in JOBS]
        jobs[5]["conclusion"] = "failure"
        r = status_data.nightly_record(jobs, SHA, "1.2.0-dev", "u")
        self.assertEqual((r["result"], r["systems"]["linux"]["journeys"]), ("failed", "failed"))
        self.assertEqual(r["release"], "passed", "a journey shard reports; it never holds a release")
        self.assertEqual(status_data.failure_summary(r), ["release (unit suites and essential journeys): passed",
                                                          "linux: journeys failed (report only)"])

    def test_a_part_that_did_not_run_is_never_a_pass(self):
        r = status_data.nightly_record([j for j in JOBS if "Windows" not in j["name"]], SHA, "v", "u")
        self.assertEqual((r["systems"]["windows"]["journeys"], r["result"]), ("missing", "failed"))
        running = [dict(j) for j in JOBS]
        running[0] = {"name": "unit / test (ubuntu-latest)", "conclusion": None, "status": "in_progress"}
        self.assertEqual(status_data.nightly_record(running, SHA, "v", "u")["systems"]["linux"]["unit"], "failed")

    def test_macos_journeys_can_be_advisory(self):
        jobs = [dict(j) for j in JOBS]
        jobs[7]["conclusion"] = "failure"
        self.assertEqual(status_data.nightly_record(jobs, SHA, "v", "u")["result"], "failed")
        r = status_data.nightly_record(jobs, SHA, "v", "u", required={"macos.journeys": False})
        self.assertEqual((r["result"], r["systems"]["macos"]["journeys"]), ("passed", "failed"))

    def test_records_only_grow_and_keep_unknown_fields(self):
        prev = {"schema": 1, "runs": [{"commit": OLD, "result": "passed", "date": "d", "later": 1}], "extra": "kept"}
        rec = status_data.nightly_record(JOBS, SHA, "v", "u", date="2026-12-10T01:00:00Z")
        doc = status_data.add_run(prev, rec)
        self.assertEqual(doc["schema"], 1)
        self.assertEqual(doc["extra"], "kept")
        self.assertEqual([r["commit"] for r in doc["runs"]], [OLD, SHA])
        self.assertEqual(doc["runs"][0]["later"], 1)
        self.assertEqual(status_data.nightly_for(doc, SHA)["result"], "passed")
        many = {"schema": 1, "runs": [{"commit": str(i)} for i in range(500)]}
        self.assertEqual(len(status_data.add_run(many, rec)["runs"]), status_data.NIGHTLY_KEEP)

    def test_a_partial_run_carries_the_shards_it_did_not_run_from_an_ancestor(self):
        n = 2
        keys = status_data.all_journey_keys(n)
        units = [{"name": "unit / test (ubuntu-latest)", "conclusion": "success"},
                 {"name": "unit / test (macos-latest)", "conclusion": "success"},
                 {"name": "test (windows-latest)", "conclusion": "success"}]
        full = units + [{"name": f"journeys ({k.split(':')[1]}, {k.split(':')[2]})", "conclusion": "success"} for k in keys]
        full += [{"name": f"essentials ({k.split(':')[1]})", "conclusion": "success"} for k in status_data.all_essentials_keys()]
        mac = status_data.journey_key("macOS arm64", 2, n)
        others = [k for k in status_data.all_rerun_keys(n) if k != mac]
        full = [dict(j, conclusion="failure") if j["name"] == "journeys (macOS arm64, 2/2)" else j for j in full]   # failed on OLD
        first = status_data.nightly_record(full, OLD, "v", "u-old")
        self.assertEqual(first["shards"][mac], "failed")
        self.assertEqual(first["result"], "failed")
        anc = lambda a, b: (a, b) == (OLD, SHA)
        sel = status_data.parse_selection("journeys:macOS arm64:2, unit:windows:2", n)
        self.assertEqual(sel, [mac])
        again = units + [{"name": "journeys (macOS arm64, 2/2)", "conclusion": "success"}]
        r = status_data.nightly_record(again, SHA, "v", "u-new", selection=sel, journey_shards=n, prev_runs=[first],
                                       is_ancestor=anc, changes=BK)
        self.assertEqual(r["result"], "passed")
        self.assertEqual(r["partial"], [mac])
        self.assertEqual(sorted(r["carried"]), sorted(others))
        self.assertTrue(all(v["commit"] == OLD and v["run_url"] == "u-old" for v in r["carried"].values()))
        self.assertEqual(r["shards"][mac], "passed")
        self.assertIn(f"{others[0]}: carried from {OLD[:10]} (u-old)", status_data.failure_summary(r))
        # the shard it ran failed again: failed
        bad = units + [{"name": "journeys (macOS arm64, 2/2)", "conclusion": "failure"}]
        r = status_data.nightly_record(bad, SHA, "v", "u", selection=sel, journey_shards=n, prev_runs=[first],
                                       is_ancestor=anc, changes=BK)
        self.assertEqual((r["result"], r["systems"]["macos"]["journeys"]), ("failed", "failed"))
        # a unit suite failed on this commit: failed, whatever the journeys did
        r = status_data.nightly_record([dict(units[0], conclusion="failure")] + units[1:] + again[3:], SHA, "v", "u",
                                       selection=sel, journey_shards=n, prev_runs=[first], is_ancestor=anc, changes=BK)
        self.assertEqual((r["result"], r["systems"]["linux"]["unit"]), ("failed", "failed"))
        # nothing to carry from a commit that is not an ancestor, nor from a shard that did not pass there
        r = status_data.nightly_record(again, SHA, "v", "u", selection=sel, journey_shards=n, prev_runs=[first],
                                       is_ancestor=lambda a, b: False)
        self.assertEqual((r["result"], r["carried"], r["shards"][others[0]]), ("failed", {}, "missing"))
        sel2 = status_data.parse_selection("journeys:Linux x64:1", n)
        r = status_data.nightly_record(units + [{"name": "journeys (Linux x64, 1/2)", "conclusion": "success"}], SHA,
                                       "v", "u", selection=sel2, journey_shards=n, prev_runs=[first], is_ancestor=anc, changes=BK)
        self.assertEqual((r["result"], r["shards"][mac]), ("failed", "missing"))
        # the newest passing record of each shard is the one carried; a record without `shards` is read through shards_of
        legacy = {"commit": OLD, "run_url": "u-legacy", "result": "failed"}
        r = status_data.nightly_record(again, SHA, "v", "u", selection=sel, journey_shards=n, prev_runs=[first, legacy],
                                       is_ancestor=anc, changes=BK, shards_of=lambda x: x.get("shards") or {k: "passed" for k in others})
        self.assertEqual({v["run_url"] for v in r["carried"].values()}, {"u-legacy"})

    def test_the_shards_input_is_checked(self):
        self.assertIsNone(status_data.parse_selection(" ", 6))
        self.assertEqual(status_data.parse_selection("unit:linux", 6), [])
        for bad in ("journeys:Linux:1", "journeys:Linux x64:7", "journeys:Linux x64", "e2e:Linux x64:1"):
            with self.assertRaises(ValueError):
                status_data.parse_selection(bad, 6)

    def test_the_summary(self):
        nightly = status_data.add_run({}, status_data.nightly_record(JOBS, SHA, "1.2.0-dev", "u", date="2026-12-10T01:00:00Z"))
        mirror = status_data.add_check({}, {"date": "2026-12-07T05:00:00Z", "result": "passed", "assets": 3,
                                            "resolved": 3, "sampled": 2, "verified": 2, "index": "ok", "compat": "ok"})
        compat = {"generated": "2026-12-10T04:00:00Z", "form_studio": {"stable": "1.1.0"},
                  "entries": [{"app": "dev", "verdict": "works"}, {"app": "dev", "verdict": "not_working"},
                              {"app": "1.1.0", "verdict": "strange"}]}
        rels = [rel("v1.1.0", 13), rel("v1.2.0-preview.1", 5), rel("v1.2.0-dev.3", 0), rel("unreleased", 0, draft=True)]
        doc = status_data.build(rels, [rel("v1.2.0-dev.9", 1)], nightly, mirror, compat, "1.2.0-dev",
                                now="2026-12-10T12:00:00Z")
        self.assertEqual(doc["schema"], 1)
        # one release line: the release, and the version dev carries; "preview" and the dev build stay in the record
        # (it only grows) and are always None
        self.assertEqual(doc["versions"]["stable"]["version"], "1.1.0")
        self.assertIsNone(doc["versions"]["preview"])
        self.assertEqual(doc["versions"]["dev"], {"version": "1.2.0-dev", "build": None})
        self.assertEqual(doc["nightly"]["systems"]["macos"]["journeys"], "passed")
        self.assertEqual(doc["compat"]["apps"]["dev"], {"works": 1, "not_working": 1, "untested": 0})
        self.assertEqual(doc["compat"]["apps"]["1.1.0"]["untested"], 1)          # an unknown verdict is not tested
        self.assertEqual(doc["mirror"]["result"], "passed")
        # a newer pre-release is never the release
        doc = status_data.build([rel("v1.2.0", 9), rel("v1.3.0-preview.1", 1)], [], None, None, None, "1.3.0")
        self.assertEqual((doc["versions"]["stable"]["version"], doc["versions"]["preview"]), ("1.2.0", None))
        self.assertIsNone(doc["nightly"]["last"])
        page = status_page.render(doc, now=NOW)
        self.assertIn("<span class=\"k\">Release</span>", page)
        self.assertIn("<span class=\"k\">Next</span><b>1.3.0</b>", page)
        self.assertNotIn("Preview", page)
        self.assertIn("<b>1.4.0</b>", status_page.versions({"dev": {"version": "1.4.0-dev"}}))   # shown plain

    def test_the_page_never_shows_old_results_as_current(self):
        doc = status_data.build([rel("v1.1.0", 13)], [],
                                status_data.add_run({}, status_data.nightly_record(JOBS, SHA, "1.2.0-dev", "u",
                                                                                   date="2026-12-10T01:00:00Z")),
                                None, None, "1.2.0-dev")
        fresh = status_page.render(doc, now=NOW)
        self.assertIn("Passed", fresh)
        self.assertNotIn("past results", fresh)
        old = status_page.render(doc, now=NOW + dt.timedelta(days=5))
        self.assertIn("past results, not current ones", old)
        self.assertIn("Passed then", old)
        self.assertNotIn("<b>Passed</b>", old)
        empty = status_page.render(None, now=NOW)
        self.assertIn("has not run yet", empty)

    def test_the_page_and_its_script_use_neutral_names(self):
        import test_neutral_names
        for f in (ROOT / "site" / "status" / "index.html", ROOT / "site" / "js" / "status.js"):
            text = f.read_text(encoding="utf-8")
            self.assertIsNone(test_neutral_names.NAMES.search(text), f.name)

    def test_the_page_reads_only_its_own_origin(self):
        js = (ROOT / "site" / "js" / "status.js").read_text(encoding="utf-8")
        self.assertIn('loadJSON("status.json")', js)
        self.assertNotRegex(js, r"fetch\(\s*[\"']https?:")
        self.assertEqual(status_page.STALE_DAYS, {k: int(v) for k, v in re.findall(r"(\w+): (\d+)",
                                                  re.search(r"const STALE = \{([^}]*)\}", js).group(1))})


# ---- the workflows --------------------------------------------------------------------------------------------------

class Workflows(unittest.TestCase):
    def files(self):
        return sorted(WF.glob("*.yml")) + sorted((ROOT / ".github" / "actions").glob("*/action.yml"))

    def test_every_action_is_pinned_by_sha(self):
        bad = []
        for f in self.files():
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                m = re.match(r"^\s*-?\s*uses:\s*(\S+)", line)
                if not m or m.group(1).startswith("./"):
                    continue
                if not re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", m.group(1)) or "#" not in line:
                    bad.append(f"{f.name}:{n}: {line.strip()}")
        self.assertEqual(bad, [], "pin every action by its full commit SHA, with the version in a comment")
        dep = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
        self.assertIn("package-ecosystem: github-actions", dep)
        self.assertRegex(dep, r"groups:\s*\n\s*#[^\n]*\n(\s*#[^\n]*\n)*\s*actions:")
        self.assertIn('"*": hash-pin', (ROOT / ".github" / "zizmor.yml").read_text(encoding="utf-8"))

    def test_nightly_tests_every_system_and_reports(self):
        y = (WF / "nightly.yml").read_text(encoding="utf-8")
        self.assertIn("schedule:", y)
        self.assertIn("uses: ./.github/workflows/ci.yml", y)
        for name in ("Linux x64", "Windows x64", "macOS arm64"):
            self.assertIn(name, y)
        self.assertIn("scripts/ui_headless.sh", y)
        self.assertIn("FORM_WINDOW_GHOST=1", y)
        self.assertIn("status_data.py nightly", y)
        self.assertIn("kaizensx/form-studio-ops", y)
        # the record's job names are the ones status_data.py looks for
        self.assertIn("name: test (windows-latest)", y)
        self.assertIn("format('essentials ({0})', matrix.name)", y)
        self.assertIn("format('journeys ({0}, {1}/6)', matrix.name, matrix.shard)", y)
        self.assertIn("ui_shards.py --essential", y)
        self.assertIn("sd.all_rerun_keys(N)", y)
        ci = (WF / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_call:", ci)
        self.assertNotIn("schedule:", ci)                                    # one nightly run, not two
        self.assertIn("name: test (ubuntu-latest)", ci)
        discord = (WF / "discord.yml").read_text(encoding="utf-8")
        for wf in ("Nightly", "Mirror integrity"):
            self.assertIn(wf, re.search(r"workflow_run:\s*\n\s*workflows: \[([^\]]*)\]", discord).group(1))

    def test_a_release_needs_the_gate_and_carries_its_sbom(self):
        y = (WF / "app.yml").read_text(encoding="utf-8")
        self.assertRegex(y, r"release:\n(.*\n)*?\s+needs: \[gate, build\]")
        self.assertIn("scripts/ci/release_gate.py", y)
        self.assertIn("scripts/ci/sbom.py", y)
        self.assertGreaterEqual(y.count("actions/attest-sbom@"), 2)
        self.assertIn("actions/attest-build-provenance@", y)
        self.assertIn('--notes-file "$RUNNER_TEMP/notes.md" --draft', y)       # a release is a draft only
        self.assertNotIn("--prerelease", y)

    def test_signing_reads_secrets_and_skips_without_them(self):
        y = (WF / "app-build.yml").read_text(encoding="utf-8")
        for s in ("MACOS_CERTIFICATE_P12", "MACOS_SIGNING_IDENTITY", "APPLE_NOTARY_KEY_P8", "WINDOWS_CERTIFICATE_PFX"):
            self.assertIn(s, y)
            self.assertIn(f"{s}: ${{{{ secrets.{s} }}}}", (WF / "app.yml").read_text(encoding="utf-8"))
        self.assertNotIn("secrets: inherit", y + (WF / "app.yml").read_text(encoding="utf-8"))
        for script, var in (("sign_windows.sh", "CERT_PFX"),):
            d = tempfile.TemporaryDirectory()
            self.addCleanup(d.cleanup)
            # no secrets in the environment; on Windows Git's bash by its full path (a bare "bash" there can be WSL's
            # launcher in System32) with the system's own variables, which it needs to start
            env, bash = {"PATH": "/usr/bin:/bin"}, "bash"
            if os.name == "nt":
                bash = shutil.which("bash") or "bash"
                env = {k: v for k, v in os.environ.items() if not k.startswith(("CERT_", "WINDOWS_CERTIFICATE", "TIMESTAMP"))}
            r = subprocess.run([bash, str(ROOT / "scripts" / "ci" / script), d.name], capture_output=True, text=True,
                               encoding="utf-8", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("unsigned", r.stdout)
        mac = (ROOT / "scripts" / "ci" / "sign_macos.sh").read_text(encoding="utf-8")
        self.assertIn('if [ -z "${CERT_P12:-}" ]', mac)
        self.assertIn("codesign --force --deep --sign -", mac)               # ad hoc, as before, without it

    def test_mirror_integrity_runs_weekly_and_reports(self):
        y = (WF / "mirror-integrity.yml").read_text(encoding="utf-8")
        self.assertIn("schedule:", y)
        self.assertIn("watch.py mirror-integrity", y)
        self.assertIn("kaizensx/form-studio-ops", y)

    def test_the_headless_runner_keeps_the_journeys_exit_code(self):
        s = (ROOT / "scripts" / "ui_headless.sh").read_text(encoding="utf-8")
        self.assertIn('echo $? > "$OUT/rc"', s)
        self.assertIn('exit "$(cat "$OUT/rc"', s)


# ---- the weekly mirror check ----------------------------------------------------------------------------------------

class GatePython(unittest.TestCase):
    """scripts/ci/pyver.py: a gate started with an older python3 runs again on 3.12 (a Mac's 3.9 got spurious 500s)."""

    def test_an_older_python_runs_the_script_again_on_312(self):
        import pyver
        tmp = Path(tempfile.mkdtemp(prefix="gate-py-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        script = tmp / "probe.py"
        script.write_text("import sys; print(sys.version_info[:2] >= (3, 12)); print(sys.argv[1:])\n", encoding="utf-8")
        calls = []
        old = (pyver.sys.version_info, pyver.candidates, pyver._version, pyver.subprocess.call)
        try:
            pyver.sys.version_info = (3, 9, 6, "final", 0)
            pyver.candidates = lambda root: [["/old/python3.11"], ["/venv/python"]]
            pyver._version = lambda exe: (3, 11) if "3.11" in exe else (3, 12)
            pyver.subprocess.call = lambda cmd, env: calls.append((cmd, env.get(pyver.GUARD))) or 7
            with self.assertRaises(SystemExit) as ex:
                pyver.ensure(script, tmp, ["--tag", "v1.3.0"])
        finally:
            pyver.sys.version_info, pyver.candidates, pyver._version, pyver.subprocess.call = old
        self.assertEqual(ex.exception.code, 7, "its exit code is the run's")
        self.assertEqual(calls, [(["/venv/python", str(script), "--tag", "v1.3.0"], "1")], "3.11 skipped, once")

    def test_312_or_a_second_hop_runs_as_is(self):
        import os
        import pyver
        self.assertIsNone(pyver.ensure("x.py", ROOT, []))           # the suite itself runs on 3.12
        old = pyver.sys.version_info
        os.environ[pyver.GUARD] = "1"
        try:
            pyver.sys.version_info = (3, 9, 6, "final", 0)
            self.assertIsNone(pyver.ensure("x.py", ROOT, []))
        finally:
            pyver.sys.version_info = old
            del os.environ[pyver.GUARD]

    def test_the_gate_scripts_ask_for_it(self):
        for f in (ROOT / "scripts" / "ci" / "release_gate.py", ROOT / "scripts" / "compat" / "watch.py"):
            self.assertIn("pyver.ensure(__file__, ROOT)", f.read_text(encoding="utf-8"), f.name)


class MirrorIntegrity(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / "scripts" / "compat"))
        import watch
        self.watch = watch
        self.lock = {"tag": "modules-9.9.9", "files": [
            {"name": "a.whl", "sha256": hashlib.sha256(b"a").hexdigest(), "size": 1},
            {"name": "b.whl", "sha256": hashlib.sha256(b"b").hexdigest(), "size": 1},
            {"name": "big.bin", "sha256": "c" * 64, "size": 10 ** 12},
            {"name": "whole.bin", "sha256": "d" * 64, "size": 2, "parts": ["whole.bin.part1"]}]}
        raw = json.dumps(self.lock).encode()
        self.index = {"schema": 1, "locks": [{"tag": "modules-9.9.9", "app": ">=1.2.0", "url": "L",
                                              "sha256": hashlib.sha256(raw).hexdigest()}]}
        body = json.dumps({"schema": 1, "entries": []}).encode()
        self.urls = {watch.INDEX_URL: json.dumps(self.index).encode(), "L": raw, watch.COMPAT_URL: body,
                     watch.COMPAT_URL + ".sha256": hashlib.sha256(body).hexdigest().encode()}
        self.content = {"a.whl": b"a", "b.whl": b"b"}

    def fetch(self, url, *a, **k):
        if url not in self.urls:
            raise OSError("404")
        return self.urls[url]

    def hasher(self, url):
        data = self.content[url.rsplit("/", 1)[1]]
        return hashlib.sha256(data).hexdigest(), len(data)

    def test_a_clean_mirror_passes_and_skips_what_is_too_large(self):
        res = self.watch.integrity(5, 1000, "seed", self.fetch, self.hasher, locks={})
        self.assertEqual(res["result"], "passed", res["problems"])
        self.assertEqual((res["sampled"], res["verified"]), (2, 2))
        self.assertEqual(sorted(res["tags"][0]["sampled"]), ["a.whl", "b.whl"])

    def test_a_changed_file_fails(self):
        self.content["b.whl"] = b"B"
        res = self.watch.integrity(5, 1000, "seed", self.fetch, self.hasher, locks={})
        self.assertEqual(res["result"], "failed")
        self.assertIn("b.whl: SHA-256", " ".join(res["problems"]))

    def test_a_lock_that_does_not_match_the_index_fails(self):
        self.urls["L"] = self.urls["L"] + b" "
        res = self.watch.integrity(5, 1000, "seed", self.fetch, self.hasher, locks={})
        self.assertIn("does not match the index", " ".join(res["problems"]))

    def test_compat_list_must_match_its_hash(self):
        self.urls[self.watch.COMPAT_URL + ".sha256"] = b"0" * 64
        res = self.watch.integrity(5, 1000, "seed", self.fetch, self.hasher, locks={})
        self.assertEqual(res["compat"], "failed")

    def test_the_sample_is_reproducible_from_its_seed(self):
        files = [{"name": f"f{i}", "sha256": "e" * 64, "size": 1} for i in range(40)]
        import random
        a = [f["name"] for f in self.watch.sample(files, 3, 10, random.Random("2026-12-06"))]
        b = [f["name"] for f in self.watch.sample(files, 3, 10, random.Random("2026-12-06"))]
        self.assertEqual(a, b)


# ---- the slim gate: what blocks a release and what only reports (docs/RELEASING.md, The release gate) --------------

def _jobs(**fail):
    """A night's jobs, every one passed except the names given (name -> conclusion)."""
    return [dict(j, conclusion=fail.get(j["name"], j["conclusion"])) for j in JOBS]


class SlimGate(unittest.TestCase):
    def _gate(self, rec):
        doc = json.dumps({"schema": 1, "runs": [rec]}).encode()
        env = FakeEnv(urls={**FakeEnv().urls, release_gate.NIGHTLY_URL: doc})
        res = release_gate.gate("v1.2.0", env)
        return res, cond(res, "release check")

    def test_a_speed_or_timing_journey_that_fails_only_reports(self):
        rec = status_data.nightly_record(_jobs(**{"journeys (Windows x64, 1/4)": "failure"}), SHA, "1.2.0-dev", "u")
        self.assertEqual((rec["result"], rec["release"]), ("failed", "passed"))
        res, row = self._gate(rec)
        self.assertTrue(res["passed"], release_gate.report(res))
        self.assertTrue(row["ok"])
        self.assertIn("report only", row["detail"])
        self.assertIn("windows journeys", row["detail"])

    def test_the_unit_suite_or_an_essential_journey_blocks_on_every_system(self):
        for name in ("unit / test (ubuntu-latest)", "unit / test (macos-latest)", "test (windows-latest)",
                     "essentials (Linux x64)", "essentials (Windows x64)", "essentials (macOS arm64)"):
            with self.subTest(name):
                rec = status_data.nightly_record(_jobs(**{name: "failure"}), SHA, "1.2.0-dev", "u")
                self.assertEqual(rec["release"], "failed")
                res, row = self._gate(rec)
                self.assertFalse(res["passed"])
                self.assertFalse(row["ok"])

    def test_essentials_that_did_not_run_are_never_a_pass(self):
        rec = status_data.nightly_record([j for j in JOBS if not j["name"].startswith("essentials (macOS")], SHA, "v", "u")
        self.assertEqual((rec["systems"]["macos"]["essentials"], rec["release"]), ("missing", "failed"))

    def test_a_record_from_before_the_slim_gate_is_read_by_its_whole_night(self):
        self.assertFalse(self._gate({"commit": SHA, "result": "failed", "date": "2026-12-09T01:20:00Z"})[1]["ok"])
        self.assertTrue(self._gate({"commit": SHA, "result": "passed", "date": "2026-12-09T01:20:00Z"})[1]["ok"])
        self.assertEqual(status_data.release_verdict({"result": "failed"}), "failed")

    def test_a_newer_failed_essential_on_an_ancestor_refuses_a_failed_report_does_not(self):
        bad = dict(status_data.nightly_record(_jobs(**{"essentials (Linux x64)": "failure"}), OLD, "v", "u"),
                   date="2026-12-09T01:20:00Z")
        rep = dict(status_data.nightly_record(_jobs(**{"journeys (Linux x64, 2/4)": "failure"}), OLD, "v", "u"),
                   date="2026-12-09T01:20:00Z")
        for rec, ok in ((bad, False), (rep, True)):
            doc = json.dumps({"schema": 1, "runs": [rec]}).encode()
            env = FakeEnv(urls={**FakeEnv().urls, release_gate.NIGHTLY_URL: doc})
            self.assertEqual(cond(release_gate.gate("v1.2.0", env), "release check")["ok"], ok)

    def test_a_partial_run_reruns_a_failed_essentials_job_and_carries_the_rest(self):
        n = 4
        first = status_data.nightly_record(_jobs(**{"essentials (Windows x64)": "failure"}), OLD, "v", "u-old")
        self.assertEqual(first["release"], "failed")
        sel = status_data.parse_selection("essentials:Windows x64", n)
        self.assertEqual(sel, ["essentials:Windows x64"])
        units = [j for j in JOBS if "test (" in j["name"]]
        again = units + [{"name": "essentials (Windows x64)", "conclusion": "success"}]
        r = status_data.nightly_record(again, SHA, "v", "u-new", selection=sel, journey_shards=n, prev_runs=[first],
                                       is_ancestor=lambda a, b: (a, b) == (OLD, SHA), changes=BK)
        self.assertEqual(r["release"], "passed")
        self.assertEqual(r["shards"]["essentials:Windows x64"], "passed")
        self.assertIn("essentials:Linux x64", r["carried"])
        with self.assertRaises(ValueError):
            status_data.parse_selection("essentials:Windows", n)

    def test_the_essential_journeys_exist_and_none_is_about_speed(self):
        import ui_shards
        names = ui_shards.essential()
        self.assertEqual([n.rsplit(".", 1)[1] for n in names], list(ui_shards.ESSENTIAL))
        for n in ui_shards.ESSENTIAL:
            self.assertNotRegex(n, r"speed|timing|frame|fps|stage|perf|open_time|results", n)
        self.assertNotIn("test_nav_speed", ui_shards.ESSENTIAL)
        self.assertNotIn("test_results", ui_shards.ESSENTIAL)

    def test_the_gate_resolves_a_branch_or_head_to_its_commit(self):
        seen = {}

        def fake_gate(tag, env, bootstrap=False):
            seen["sha"] = env.sha
            return {"tag": tag, "kind": "stable", "commit": env.sha, "bootstrap": False, "passed": True, "conditions": []}
        import contextlib
        import io
        old = release_gate.gate, release_gate.Env, release_gate.summary
        release_gate.gate, release_gate.Env = fake_gate, lambda sha, wait: type("E", (), {"sha": sha})()
        release_gate.summary = lambda text: None
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(release_gate.main(["--tag", "v1.2.0", "--sha", "HEAD"]), 0)
                self.assertEqual(release_gate.main(["--tag", "v1.2.0", "--sha", "no-such-ref-x"]), 1)
        finally:
            release_gate.gate, release_gate.Env, release_gate.summary = old
        self.assertRegex(seen["sha"], r"^[0-9a-f]{40}$")


class LocalPython(unittest.TestCase):
    """Every script a person runs from scripts/ci (and status.py, the compat tools) runs on 3.12 when started with an
    older python3 (a Mac's system 3.9): scripts/ci/pyver.py."""

    def test_every_script_with_a_command_line_asks_for_312(self):
        files = [*sorted((ROOT / "scripts" / "ci").glob("*.py")), ROOT / "scripts" / "status.py",
                 *sorted((ROOT / "scripts" / "compat").glob("*.py"))]
        missing = [f.name for f in files if f.name not in ("pyver.py", "smoke.py")
                   and 'if __name__ == "__main__":' in f.read_text(encoding="utf-8")
                   and "pyver.ensure(__file__" not in f.read_text(encoding="utf-8")]
        self.assertEqual(missing, [])

    def test_they_parse_on_39(self):
        import ast
        for f in [*sorted((ROOT / "scripts" / "ci").glob("*.py")), ROOT / "scripts" / "status.py"]:
            ast.parse(f.read_text(encoding="utf-8"), feature_version=(3, 9))


if __name__ == "__main__":
    unittest.main()
