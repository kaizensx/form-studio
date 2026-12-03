"""Tests for the automation scripts, on the fixtures in scripts/ci/fixtures. Standard library only; no CAD kernel, no
network, nothing written to GitHub (every script runs in its dry-run mode).

    python3 scripts/ci/selftest.py
"""
from __future__ import annotations

import contextlib
import io
import json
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

import common  # noqa: E402
import compat  # noqa: E402
import issue_recipe  # noqa: E402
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


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    unittest.main(verbosity=2)
