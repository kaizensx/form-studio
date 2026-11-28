"""The release system (docs/RELEASING.md, *The release system*): the release gate, the next-version proposal, the
CycloneDX SBOM, the published status records and the Status page, and the rules every workflow keeps (actions pinned
by SHA, scheduled work wired to its record and its alerts). No network: every outside read is a stand-in."""
import datetime as dt
import hashlib
import json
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

    def test_the_first_preview_of_the_version_dev_carries(self):
        p = self.p("preview", [rel("v1.1.0", 20), rel("v1.1.0-preview.1", 25)])
        self.assertEqual((p["tag"], p["ready"]), ("v1.2.0-preview.1", True))

    def test_a_number_is_spent_only_when_its_release_is_published(self):
        # preview.2 was tagged but its build never became a release: the proposal is preview.2 again, moved
        p = self.p("preview", [rel("v1.1.0", 20), rel("v1.2.0-preview.1", 9)],
                   tags=["v1.1.0", "v1.2.0-preview.1", "v1.2.0-preview.2"])
        self.assertEqual(p["tag"], "v1.2.0-preview.2")
        self.assertTrue(any("never published" in n for n in p["notes"]))

    def test_previews_at_most_once_a_week(self):
        p = self.p("preview", [rel("v1.1.0", 20), rel("v1.2.0-preview.1", 3)])
        self.assertEqual(p["tag"], "v1.2.0-preview.2")
        self.assertFalse(p["ready"])
        self.assertIn("once a week", " ".join(p["reasons"]))

    def test_stable_needs_a_preview_that_ran_three_days(self):
        self.assertFalse(self.p("stable", [rel("v1.1.0", 20)])["ready"])
        self.assertFalse(self.p("stable", [rel("v1.1.0", 20), rel("v1.2.0-preview.1", 1)])["ready"])
        p = self.p("stable", [rel("v1.1.0", 20), rel("v1.2.0-preview.1", 4)])
        self.assertEqual((p["tag"], p["ready"]), ("v1.2.0", True))

    def test_auto_picks_stable_once_the_preview_soaked(self):
        self.assertEqual(self.p("auto", [rel("v1.1.0", 20), rel("v1.2.0-preview.1", 4)])["kind"], "stable")
        self.assertEqual(self.p("auto", [rel("v1.1.0", 20), rel("v1.2.0-preview.1", 1)])["kind"], "preview")
        self.assertEqual(self.p("auto", [rel("v1.1.0", 20)])["kind"], "preview")

    def test_a_patch_carries_fixes_only(self):
        self.assertFalse(self.p("patch", [rel("v1.1.0", 20)])["ready"])          # Unreleased adds features
        fixes = "## Unreleased\n\n### Fixed\n\n- A crash.\n\n## 1.1.0\n"
        p = self.p("patch", [rel("v1.1.0", 20)], changelog=fixes)
        self.assertEqual((p["tag"], p["ready"]), ("v1.1.1", True))

    def test_breaking_changes_make_the_next_version_major(self):
        brk = "## Unreleased\n\n### Breaking\n\n- The archive format changed.\n\n## 1.1.0\n"
        p = self.p("preview", [rel("v1.1.0", 20)], changelog=brk)
        self.assertEqual(p["tag"], "v2.0.0-preview.1")
        self.assertFalse(p["ready"])                                          # dev must say 2.0.0-dev first
        p = self.p("preview", [rel("v1.1.0", 20)], subjects=["BREAKING: MCP tool renamed"])
        self.assertEqual(p["version"], "2.0.0-preview.1")
        self.assertTrue(self.p("preview", [rel("v1.1.0", 20)], changelog=brk, dev=(2, 0, 0))["ready"])

    def test_dev_builds_and_drafts_never_count(self):
        p = self.p("preview", [rel("v1.1.0", 20), rel("v1.2.0-dev.57", 0), rel("v1.2.0-preview.1", 0, draft=True)],
                   tags=["v1.1.0"])
        self.assertEqual((p["tag"], p["ready"]), ("v1.2.0-preview.1", True))

    def test_no_unreleased_notes_is_not_ready(self):
        self.assertFalse(self.p("preview", [rel("v1.1.0", 20)], changelog="## 1.1.0\n")["ready"])

    def test_the_command_line_on_this_checkout(self):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "ci" / "next_version.py"), "--json"],
                           capture_output=True, text=True, cwd=ROOT)
        self.assertIn(r.returncode, (0, 3), r.stderr)
        p = json.loads(r.stdout)
        self.assertRegex(p["tag"], r"^v\d+\.\d+\.\d+(-preview\.\d+)?$")


# ---- the release gate -----------------------------------------------------------------------------------------------

def nightly_doc(*runs):
    return json.dumps({"schema": 1, "runs": [{"commit": c, "result": r, "date": "2026-12-09T01:20:00Z"} for c, r in runs]}).encode()


def compat_doc(entries, generated="2026-12-10T05:00:00Z"):
    return json.dumps({"schema": 1, "generated": generated, "entries": entries}).encode()


class FakeEnv:
    """Everything the gate reads from outside, set per test."""

    def __init__(self, **kw):
        self.sha = SHA
        self.files = {"form/__init__.py": '__version__ = "1.2.0-preview.1"\n', "CHANGELOG.md": CHANGELOG,
                      "form/modules/lock.json": json.dumps({"apps": {"slicer.prusa": {"version": "2.9.7"}}})}
        self.states = {"ci.yml": "passed", "ui.yml": "passed"}
        self.urls = {release_gate.NIGHTLY_URL: nightly_doc((SHA, "passed"))}
        body = compat_doc([{"program": "slicer.prusa", "version": "2.9.7", "platform": "linux-x86_64", "app": "dev",
                            "verdict": "works"}])
        self.set_compat(body)
        self.ancestors = {OLD}
        self.diff = ["CHANGELOG.md", "form/__init__.py"]
        self.main_nightly = True
        self.neutral = (True, "OK")
        self.mirror_ok = (True, "430 assets resolve")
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

    def changed(self, a, b):
        return list(self.diff)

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
        res = release_gate.gate("v1.2.0-preview.1", FakeEnv())
        self.assertTrue(res["passed"], release_gate.report(res))
        self.assertEqual({r["name"] for r in res["conditions"]},
                         {"version", "changelog", "neutral names", "full suite", "nightly", "compat", "mirror"})

    def test_each_condition_alone_refuses(self):
        cases = {
            "version": dict(files={**FakeEnv().files, "form/__init__.py": '__version__ = "1.2.0-dev"\n'}),
            "changelog": dict(files={**FakeEnv().files, "CHANGELOG.md": "## 1.1.0\n- old\n"}),
            "neutral names": dict(neutral=(False, "FAILED (failures=1)")),
            "full suite": dict(states={"ci.yml": "failed", "ui.yml": "passed"}),
            "mirror": dict(mirror_ok=(False, "MISSING 404")),
        }
        for name, kw in cases.items():
            with self.subTest(name):
                res = release_gate.gate("v1.2.0-preview.1", FakeEnv(**kw))
                self.assertFalse(res["passed"])
                self.assertFalse(cond(res, name)["ok"])

    def test_a_stable_release_needs_its_own_section(self):
        env = FakeEnv(files={**FakeEnv().files, "form/__init__.py": '__version__ = "1.2.0"\n'})
        self.assertFalse(release_gate.gate("v1.2.0", env)["passed"])            # only Unreleased: refused
        env.files["CHANGELOG.md"] = CHANGELOG.replace("## Unreleased", "## 1.2.0")
        self.assertTrue(release_gate.gate("v1.2.0", env)["passed"])

    def test_nightly_on_an_ancestor_counts_only_across_release_bookkeeping(self):
        env = FakeEnv(urls={**FakeEnv().urls, release_gate.NIGHTLY_URL: nightly_doc((OLD, "passed"))})
        self.assertTrue(cond(release_gate.gate("v1.2.0-preview.1", env), "nightly")["ok"])
        env.diff = ["CHANGELOG.md", "form/app/qml/Main.qml"]
        r = cond(release_gate.gate("v1.2.0-preview.1", env), "nightly")
        self.assertFalse(r["ok"])
        self.assertIn("Main.qml", r["detail"])

    def test_a_failed_newer_nightly_refuses(self):
        env = FakeEnv(urls={**FakeEnv().urls, release_gate.NIGHTLY_URL: nightly_doc((OLD, "passed"), (OLD, "failed"))})
        self.assertFalse(cond(release_gate.gate("v1.2.0-preview.1", env), "nightly")["ok"])
        env = FakeEnv(urls={**FakeEnv().urls, release_gate.NIGHTLY_URL: nightly_doc((SHA, "failed"))})
        self.assertFalse(release_gate.gate("v1.2.0-preview.1", env)["passed"])

    def test_no_nightly_record_refuses(self):
        env = FakeEnv(urls={k: v for k, v in FakeEnv().urls.items() if k != release_gate.NIGHTLY_URL})
        res = release_gate.gate("v1.2.0-preview.1", env)
        self.assertFalse(res["passed"])
        self.assertIsNone(cond(res, "nightly")["ok"])

    def test_a_not_working_pinned_program_refuses(self):
        env = FakeEnv()
        env.set_compat(compat_doc([{"program": "slicer.prusa", "version": "2.9.7", "platform": "windows-x86_64",
                                    "app": "dev", "verdict": "not_working"}]))
        r = cond(release_gate.gate("v1.2.0-preview.1", env), "compat")
        self.assertFalse(r["ok"])
        self.assertIn("slicer.prusa 2.9.7", r["detail"])

    def test_a_not_working_newer_or_other_app_version_does_not_refuse(self):
        env = FakeEnv()
        env.set_compat(compat_doc([
            {"program": "slicer.prusa", "version": "2.9.8", "platform": "linux-x86_64", "app": "dev", "verdict": "not_working"},
            {"program": "slicer.prusa", "version": "2.9.7", "platform": "linux-x86_64", "app": "1.0.0", "verdict": "not_working"}]))
        self.assertTrue(cond(release_gate.gate("v1.2.0-preview.1", env), "compat")["ok"])

    def test_compat_list_must_match_its_hash_and_be_recent(self):
        env = FakeEnv()
        env.urls[release_gate.COMPAT_URL + ".sha256"] = b"0" * 64
        self.assertFalse(cond(release_gate.gate("v1.2.0-preview.1", env), "compat")["ok"])
        env = FakeEnv()
        env.set_compat(compat_doc([], generated="2026-11-01T00:00:00Z"))
        self.assertIn("days old", cond(release_gate.gate("v1.2.0-preview.1", env), "compat")["detail"])

    def test_bootstrap_only_while_main_has_no_nightly(self):
        missing = {k: v for k, v in FakeEnv().urls.items() if k not in (release_gate.NIGHTLY_URL, release_gate.COMPAT_URL,
                                                                          release_gate.COMPAT_URL + ".sha256")}
        env = FakeEnv(urls=dict(missing), main_nightly=False)
        res = release_gate.gate("v1.2.0-preview.1", env, bootstrap=True)
        self.assertTrue(res["passed"], release_gate.report(res))
        self.assertEqual(cond(res, "compat")["ok"], "noted")
        self.assertIn("Interface tests", cond(res, "nightly")["detail"])
        env.states["ui.yml"] = "failed"                                       # the stand-in must pass too
        self.assertFalse(release_gate.gate("v1.2.0-preview.1", env, bootstrap=True)["passed"])
        env = FakeEnv(urls=dict(missing), main_nightly=True)                  # the bootstrap is over
        res = release_gate.gate("v1.2.0-preview.1", env, bootstrap=True)
        self.assertFalse(res["passed"])
        self.assertFalse(cond(res, "bootstrap")["ok"])

    def test_only_release_tags(self):
        for bad in ("v1.2.0-dev.57", "v1.2.1-preview.1", "1.2.0", "v1.2"):
            with self.subTest(bad), self.assertRaises(ValueError):
                release_gate.kind_of(bad)
        self.assertEqual(release_gate.kind_of("v1.1.1")[0], "patch")
        self.assertEqual(release_gate.main(["--tag", "v1.2.0-dev.57"]), 1)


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
        (Path(d.name) / "freeze-FORM-macos-arm64.zip.txt").write_text("PySide6==6.12.0\nnumpy==2.5.5\n-e file:///x\n")
        (Path(d.name) / "freeze-FORM-windows-x64.zip.txt").write_text("numpy==2.5.5\npywin32==311\n")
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
        {"name": "Record and report", "conclusion": None, "status": "in_progress"}]


class Status(unittest.TestCase):
    def test_a_night_passes_only_when_every_required_part_passed(self):
        r = status_data.nightly_record(JOBS, SHA, "1.2.0-dev", "u")
        self.assertEqual(r["result"], "passed")
        jobs = [dict(j) for j in JOBS]
        jobs[5]["conclusion"] = "failure"
        r = status_data.nightly_record(jobs, SHA, "1.2.0-dev", "u")
        self.assertEqual((r["result"], r["systems"]["linux"]["journeys"]), ("failed", "failed"))
        self.assertEqual(status_data.failure_summary(r), ["linux: journeys failed"])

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
        self.assertEqual(doc["versions"]["stable"]["version"], "1.1.0")
        self.assertEqual(doc["versions"]["preview"]["version"], "1.2.0-preview.1")
        self.assertEqual(doc["versions"]["dev"], {"version": "1.2.0-dev", "build": doc["versions"]["dev"]["build"]})
        self.assertEqual(doc["versions"]["dev"]["build"]["version"], "1.2.0-dev.9")
        self.assertEqual(doc["nightly"]["systems"]["macos"]["journeys"], "passed")
        self.assertEqual(doc["compat"]["apps"]["dev"], {"works": 1, "not_working": 1, "untested": 0})
        self.assertEqual(doc["compat"]["apps"]["1.1.0"]["untested"], 1)          # an unknown verdict is not tested
        self.assertEqual(doc["mirror"]["result"], "passed")
        # a preview older than the stable release is not shown as the preview
        doc = status_data.build([rel("v1.2.0", 1), rel("v1.2.0-preview.1", 9)], [], None, None, None, "1.3.0-dev")
        self.assertIsNone(doc["versions"]["preview"])
        self.assertIsNone(doc["nightly"]["last"])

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
        self.assertIn("name: journeys (${{ matrix.name }}, ${{ matrix.shard }}/4)", y)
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
        self.assertIn('KIND=(--draft)', y)                                    # a stable release is a draft only

    def test_dev_builds_carry_provenance_and_an_sbom(self):
        y = (WF / "dev-builds.yml").read_text(encoding="utf-8")
        self.assertIn("actions/attest-build-provenance@", y)
        self.assertIn("actions/attest-sbom@", y)
        self.assertIn("id-token: write", y)
        self.assertIn("scripts/ci/sbom.py", y)

    def test_signing_reads_secrets_and_skips_without_them(self):
        y = (WF / "app-build.yml").read_text(encoding="utf-8")
        for s in ("MACOS_CERTIFICATE_P12", "MACOS_SIGNING_IDENTITY", "APPLE_NOTARY_KEY_P8", "WINDOWS_CERTIFICATE_PFX"):
            self.assertIn(s, y)
            for caller in ("app.yml", "dev-builds.yml"):
                self.assertIn(f"{s}: ${{{{ secrets.{s} }}}}", (WF / caller).read_text(encoding="utf-8"), caller)
        self.assertNotIn("secrets: inherit", y + (WF / "app.yml").read_text() + (WF / "dev-builds.yml").read_text())
        for script, var in (("sign_windows.sh", "CERT_PFX"),):
            d = tempfile.TemporaryDirectory()
            self.addCleanup(d.cleanup)
            r = subprocess.run(["bash", str(ROOT / "scripts" / "ci" / script), d.name], capture_output=True, text=True,
                               env={"PATH": "/usr/bin:/bin"})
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


if __name__ == "__main__":
    unittest.main()
