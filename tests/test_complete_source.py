"""Complete source archives: a program's source with its git submodules in it.

GitHub's archive of a ref leaves every submodule out (OpenSCAD 2026.11.30: submodules/manifold, Clipper2, OpenCSG,
mimalloc and sanitizers-cmake were empty folders in SOURCE-OpenSCAD-2026.11.30-edbc49b3.tar.gz). The mirror keeps a
complete archive next to it; build_mirror stages it and the watch's bump names it for a new version.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "compat"))
sys.path.insert(0, str(ROOT / "scripts" / "modules"))

import build_mirror  # noqa: E402
import complete_source  # noqa: E402
import upstream  # noqa: E402
import watch  # noqa: E402

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
           "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z", "GIT_CONFIG_COUNT": "2",
           "GIT_CONFIG_KEY_0": "protocol.file.allow", "GIT_CONFIG_VALUE_0": "always",
           "GIT_CONFIG_KEY_1": "init.defaultBranch", "GIT_CONFIG_VALUE_1": "main"}


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env={**os.environ, **GIT_ENV})


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class Build(unittest.TestCase):
    """A local repository with a submodule (and one inside it) stands in for GitHub."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="complete-src-test-"))
        self.env = dict(os.environ)
        os.environ.update(GIT_ENV)
        base = self.tmp / "gh"
        inner, lib, app = base / "o" / "inner", base / "o" / "lib", base / "o" / "app.git"
        for d in (inner, lib, app):
            d.mkdir(parents=True)
            git(d, "init", "-q")
        (inner / "deep.c").write_text("int deep;\n")
        git(inner, "add", "-A")
        git(inner, "commit", "-q", "-m", "inner")
        (lib / "lib.c").write_text("int lib;\n")
        git(lib, "add", "-A")
        git(lib, "commit", "-q", "-m", "lib")
        git(lib, "submodule", "add", "-q", f"file://{inner}", "third/inner")
        git(lib, "commit", "-q", "-m", "inner in lib")
        (app / "main.c").write_text("int main;\n")
        (app / "run.sh").write_text("#!/bin/sh\n")
        (app / "run.sh").chmod(0o755)
        git(app, "add", "-A")
        git(app, "commit", "-q", "-m", "app")
        git(app, "submodule", "add", "-q", f"file://{lib}", "submodules/lib")
        git(app, "commit", "-q", "-m", "lib in app")
        git(app, "tag", "v1.0")
        self.old_base = complete_source.GIT_BASE
        complete_source.GIT_BASE = f"file://{base}/"

    def tearDown(self):
        complete_source.GIT_BASE = self.old_base
        os.environ.clear()
        os.environ.update(self.env)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_complete_archive_holds_every_submodule_recursively(self):
        dest = self.tmp / "out" / "SOURCE-app-1.0-complete.tar.gz"
        complete_source.build("o/app", "v1.0", dest, workdir=self.tmp)
        with tarfile.open(dest) as t:
            names = t.getnames()
            self.assertIn("app-1.0/main.c", names)
            self.assertIn("app-1.0/submodules/lib/lib.c", names)               # the submodule
            self.assertIn("app-1.0/submodules/lib/third/inner/deep.c", names)  # its own submodule
            self.assertFalse(any("/.git/" in n or n.endswith("/.git") for n in names))
            self.assertEqual(t.getmember("app-1.0/run.sh").mode, 0o755)
            self.assertEqual({m.uid for m in t.getmembers()}, {0})

    def test_the_same_ref_gives_the_same_bytes(self):
        a, b = self.tmp / "a.tar.gz", self.tmp / "b.tar.gz"
        complete_source.build("o/app", "v1.0", a, workdir=self.tmp)
        complete_source.build("o/app", "v1.0", b, workdir=self.tmp)
        self.assertEqual(hashlib.sha256(a.read_bytes()).hexdigest(), hashlib.sha256(b.read_bytes()).hexdigest())


class Names(unittest.TestCase):
    def test_github_refs_and_names(self):
        self.assertEqual(complete_source.github_ref("https://github.com/supermerill/SuperSlicer/archive/refs/tags/2.5.59.13.tar.gz"),
                         ("supermerill/SuperSlicer", "2.5.59.13"))
        self.assertEqual(complete_source.github_ref("https://github.com/openscad/openscad/archive/" + "ab" * 20 + ".tar.gz"),
                         ("openscad/openscad", "ab" * 20))
        self.assertIsNone(complete_source.github_ref("https://github.com/FreeCAD/FreeCAD/releases/download/1.1.4/x.tar.gz"))
        self.assertEqual(complete_source.complete_name("SOURCE-OpenSCAD-2026.11.30-edbc49b3.tar.gz"),
                         "SOURCE-OpenSCAD-2026.11.30-edbc49b3-complete.tar.gz")

    def test_gitmodules_paths(self):
        text = '[submodule "a"]\n\tpath = submodules/manifold\n\turl = x\n[submodule "b"]\n  path = src/Clipper2\n'
        self.assertEqual(complete_source.submodules_at("o/r", "v1", fetch=lambda u: text),
                         ["submodules/manifold", "src/Clipper2"])
        self.assertEqual(complete_source.submodules_at("o/r", "v1", fetch=lambda u: None), [])


class Tools(unittest.TestCase):
    """The pinned tools.json: every GitHub source whose ref has submodules names its complete archive."""

    def test_openscad_and_superslicer_name_their_complete_sources(self):
        t = upstream.tools()
        for aid in ("openscad", "slicer.superslicer"):
            p = next((x for x in t["programs"] if x["id"] == aid), None)
            if p is None:
                p = next(x for x in t["programs"] if x["name"] == "SuperSlicer")
            c = p["sources"][0].get("complete")
            self.assertTrue(c and c["name"].endswith("-complete.tar.gz") and len(c["sha256"]) == 64, aid)


class StageInBuildMirror(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp(prefix="complete-stage-"))
        build_mirror._PREV.clear()

    def tearDown(self):
        shutil.rmtree(self.out, ignore_errors=True)
        build_mirror._PREV.clear()

    def fake_build(self, payload=b"complete"):
        calls = []

        def build(repo, ref, dest):
            calls.append((repo, ref))
            dest.write_bytes(payload)
            return "0" * 40
        return build, calls

    def test_a_ref_with_submodules_gets_a_complete_source(self):
        build, calls = self.fake_build()
        s = {"url": "https://github.com/o/app/archive/refs/tags/v1.0.tar.gz", "name": "SOURCE-app-1.0.tar.gz"}
        got = build_mirror._complete_source(s, self.out, submodules=lambda r, ref: ["submodules/lib"], build=build)
        self.assertEqual(got, ("SOURCE-app-1.0-complete.tar.gz", hashlib.sha256(b"complete").hexdigest()))
        self.assertEqual(calls, [("o/app", "v1.0")])

    def test_no_submodules_no_complete_source(self):
        build, calls = self.fake_build()
        s = {"url": "https://github.com/o/app/archive/refs/tags/v1.0.tar.gz", "name": "SOURCE-app-1.0.tar.gz"}
        self.assertIsNone(build_mirror._complete_source(s, self.out, submodules=lambda r, ref: [], build=build))
        self.assertEqual(calls, [])

    def test_a_staged_file_at_its_pin_is_kept_and_other_bytes_stop_the_build(self):
        sha = hashlib.sha256(b"complete").hexdigest()
        s = {"url": "https://github.com/o/app/archive/refs/tags/v1.0.tar.gz", "name": "SOURCE-app-1.0.tar.gz",
             "complete": {"name": "SOURCE-app-1.0-complete.tar.gz", "sha256": sha}}
        (self.out / "SOURCE-app-1.0-complete.tar.gz").write_bytes(b"complete")
        build, calls = self.fake_build()
        self.assertEqual(build_mirror._complete_source(s, self.out, build=build)[1], sha)
        self.assertEqual(calls, [])
        (self.out / "SOURCE-app-1.0-complete.tar.gz").unlink()
        build, _ = self.fake_build(b"other bytes")
        with self.assertRaises(SystemExit):
            build_mirror._complete_source(s, self.out, build=build)


class Bump(unittest.TestCase):
    def tools(self) -> dict:
        return {"programs": [{"id": "x", "name": "X", "version": "1.0", "licence": "GPL-3.0-or-later",
                              "platforms": {"all": {"url": "https://example.invalid/x-1.0.jar", "format": "jar",
                                                    "exe": ["x-1.0.jar"], "sha256": "ab" * 32}},
                              "sources": [{"url": "https://github.com/o/x/archive/refs/tags/v1.0.tar.gz",
                                           "name": "SOURCE-x-1.0.tar.gz",
                                           "complete": {"name": "SOURCE-x-1.0-complete.tar.gz",
                                                        "sha256": "cd" * 32}}]}]}

    def promo(self):
        return [{"program": "x", "from": "1.0", "to": "2.0", "platforms": ["macos-arm64"],
                 "files": {"all": {"url": "https://example.invalid/x-2.0.jar", "name": "x-2.0.jar",
                                   "sha256": "ef" * 32}}}]

    def test_a_bump_names_the_new_complete_source_and_drops_the_old_pin(self):
        t = watch.bump_tools(self.tools(), self.promo(), submodules=lambda r, ref: ["lib"] if ref == "v2.0" else [])
        s = t["programs"][0]["sources"][0]
        self.assertEqual(s["url"], "https://github.com/o/x/archive/refs/tags/v2.0.tar.gz")
        self.assertEqual(s["complete"], {"name": "SOURCE-x-2.0-complete.tar.gz"})   # pinned on its first build

    def test_a_new_version_without_submodules_has_no_complete_source(self):
        t = watch.bump_tools(self.tools(), self.promo(), submodules=lambda r, ref: [])
        self.assertNotIn("complete", t["programs"][0]["sources"][0])

    def test_an_unreadable_gitmodules_refuses_the_bump(self):
        def down(repo, ref):
            raise upstream.UpstreamError("HTTP 503")
        refused = []
        t = watch.bump_tools(self.tools(), self.promo(), submodules=down, refused=refused)
        self.assertEqual([x for x, _ in refused], ["x"])
        self.assertEqual(t["programs"][0]["version"], "1.0")

    def test_the_watch_reads_gitmodules_through_its_recorded_fetcher(self):
        seen = []

        def fetch(url, accept=None):
            seen.append(url)
            if url.endswith("/v2.0/.gitmodules"):
                return b'[submodule "a"]\n\tpath = lib\n'
            raise upstream.UpstreamError(f"{url}: HTTP 404")
        upstream.set_fetcher(fetch)
        try:
            self.assertEqual(watch.ref_submodules("o/x", "v2.0"), ["lib"])
            self.assertEqual(watch.ref_submodules("o/x", "v1.0"), [])
        finally:
            upstream.set_fetcher(None)
        self.assertEqual(seen[0], "https://raw.githubusercontent.com/o/x/v2.0/.gitmodules")
        json.dumps(seen)


if __name__ == "__main__":
    unittest.main()
