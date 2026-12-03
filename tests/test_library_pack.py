"""The study library download (form/exemplars/library_pack.py): checked before anything is unpacked, resumable,
never written over or removing a folder Form Studio did not install. Served from an in-memory stand-in release."""
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from form import config, installer, use
from form.exemplars import library, library_pack as lp


class Io:
    def __init__(self, stop_after=None):
        self.lines, self.prog, self.stop_after = [], [], stop_after

    def say(self, s):
        self.lines.append(s)

    def progress(self, done, total):
        self.prog.append((done, total))

    def cancelled(self):
        return self.stop_after is not None and len(self.prog) >= self.stop_after


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-libpack-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dest = self.tmp / "FORM-library"
        self.env = mock.patch.dict(os.environ, {"FORM_CONFIG": str(self.tmp / "studio.toml"),
                                                "FORM_DATA": str(self.tmp / "data"), "FORM_LIBRARY": str(self.dest)})
        self.env.start()
        for k in list(os.environ):
            if k.startswith("FORM_USE_") or k == "FORM_INSTALL_MOCK_DOWNLOADS":
                os.environ.pop(k)
        library.reset()
        lp._LATEST.clear()

    def tearDown(self):
        library.reset()
        lp._LATEST.clear()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def install(self, assets, io_=None, calls=None):
        return lp.install(self.dest, io_ or Io(), tag="v1.0.0", opener=lp.mock_opener(assets, calls))


class Install(Base):
    def test_installs_and_checks_every_file(self):
        msg = self.install(lp.mock_release())
        self.assertIn("every SHA-256 checked", msg)
        self.assertTrue(library.installed(self.dest))
        self.assertTrue(lp.ours(self.dest))
        st = lp.status(self.dest)
        self.assertEqual((st["version"], st["rows"]), ("1.0.0", 2))
        self.assertFalse(lp._download_dir(self.dest).exists())         # the archives are gone once installed

    def test_a_corrupted_archive_is_never_unpacked(self):
        assets = lp.mock_release(corrupt="form-library-1.0.0-core.tar.gz")
        opened = []
        real = tarfile.open
        with mock.patch.object(lp.tarfile, "open", lambda *a, **k: opened.append(a) or real(*a, **k)):
            with self.assertRaises(lp.PackError) as e:
                self.install(assets)
        self.assertIn("SHA-256", str(e.exception))
        self.assertIn("nothing was unpacked", str(e.exception))
        self.assertEqual(opened, [], "no archive was opened for unpacking")
        self.assertFalse(self.dest.exists(), "nothing was installed")
        dl = lp._download_dir(self.dest)
        self.assertEqual(list(dl.glob("*")) if dl.exists() else [], [], "the partial file was deleted")
        self.assertEqual(list(self.tmp.glob(".FORM-library.staging-*")), [])

    def test_a_manifest_that_does_not_match_its_sums_stops_before_any_download(self):
        assets = lp.mock_release(corrupt="manifest.json")
        calls = []
        with self.assertRaises(lp.PackError):
            self.install(assets, calls=calls)
        self.assertNotIn("form-library-1.0.0-core.tar.gz", [c[0] for c in calls])

    def test_a_file_that_does_not_match_the_manifest_installs_nothing(self):
        assets = lp.mock_release()
        man = json.loads(assets["manifest.json"])
        man["files"][0]["sha256"] = "0" * 64
        raw = json.dumps(man).encode()
        assets["manifest.json"] = raw
        name = man["archives"][0]["name"]
        assets["SHA256SUMS"] = (f"{man['archives'][0]['sha256']}  {name}\n{hashlib.sha256(raw).hexdigest()}  manifest.json\n").encode()
        with self.assertRaises(lp.PackError):
            self.install(assets)
        self.assertFalse(self.dest.exists())

    def test_a_member_outside_the_manifest_or_a_link_is_refused(self):
        assets = lp.mock_release()
        man = json.loads(assets["manifest.json"])
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            info = tarfile.TarInfo("../evil.py")
            info.size = 1
            tf.addfile(info, io.BytesIO(b"x"))
        arc = buf.getvalue()
        name = man["archives"][0]["name"]
        man["archives"][0].update(size=len(arc), sha256=hashlib.sha256(arc).hexdigest())
        raw = json.dumps(man).encode()
        assets.update({name: arc, "manifest.json": raw,
                       "SHA256SUMS": f"{hashlib.sha256(arc).hexdigest()}  {name}\n{hashlib.sha256(raw).hexdigest()}  manifest.json\n".encode()})
        with self.assertRaises(lp.PackError):
            self.install(assets)
        self.assertFalse((self.tmp / "evil.py").exists())
        self.assertFalse(self.dest.exists())

    def test_an_interrupted_download_resumes_with_a_range_request(self):
        assets = lp.mock_release()
        name = next(k for k in assets if k.endswith(".tar.gz"))
        dl = lp._download_dir(self.dest)
        dl.mkdir(parents=True)
        (dl / (name + ".part")).write_bytes(assets[name][:100])
        calls = []
        self.install(assets, calls=calls)
        self.assertIn((name, 100), calls)
        self.assertTrue(library.installed(self.dest))

    def test_a_folder_form_studio_did_not_install_is_left_alone(self):
        self.dest.mkdir()
        (self.dest / "index.sqlite").write_text("hand-built", encoding="utf-8")
        with self.assertRaises(lp.PackError):
            self.install(lp.mock_release())
        with self.assertRaises(lp.PackError):
            lp.remove(self.dest)
        self.assertEqual((self.dest / "index.sqlite").read_text(encoding="utf-8"), "hand-built")

    def test_an_update_keeps_the_study_sets_and_asks_for_them_again(self):
        self.install(lp.mock_release("1.0.0"))
        (self.dest / "raw" / "study_only").mkdir(parents=True)
        (self.dest / "raw" / "study_only" / "x.py").write_text("study", encoding="utf-8")
        (self.dest / "study.json").write_text("{}", encoding="utf-8")
        self.install(lp.mock_release("1.1.0"))
        self.assertEqual(lp.status(self.dest)["version"], "1.1.0")
        self.assertTrue((self.dest / "raw" / "study_only" / "x.py").is_file())
        self.assertFalse((self.dest / "study.json").exists())

    def test_remove_deletes_the_folder(self):
        self.install(lp.mock_release())
        self.assertGreater(lp.remove(self.dest), 0)
        self.assertFalse(self.dest.exists())

    def test_versions(self):
        self.assertTrue(lp.newer("1.1.0", "1.0.0"))
        self.assertFalse(lp.newer("1.0.0", "1.0.0"))
        self.assertFalse(lp.newer("", "1.0.0"))
        op = lambda url: io.BytesIO(json.dumps({"tag_name": "v1.2.0"}).encode())
        self.assertEqual(lp.latest(opener=op, refresh=True)["version"], "1.2.0")


class Module(Base):
    def cfg(self):
        return config.load()

    def test_the_switch_is_off_by_default_and_installing_turns_it_on(self):
        self.assertFalse(use.on("exemplars.library", self.cfg()))
        row = installer.survey(self.cfg(), only=["exemplars.library"])[0]
        self.assertEqual(row["status"], "missing")
        self.assertTrue(row["installable"])
        self.assertNotIn("exemplars.library", installer.auto_ids(installer.survey(self.cfg())))  # never forced
        with mock.patch.dict(os.environ, {"FORM_INSTALL_MOCK_DOWNLOADS": "1"}):
            job = installer.Installer(self.cfg()).install(["exemplars.library"], start=False)
            job.run()
        self.assertEqual(job.after["exemplars.library"]["status"], "ok")
        self.assertTrue(use.on("exemplars.library"))
        row = installer.survey(self.cfg(), only=["exemplars.library"])[0]
        self.assertEqual(row["module"]["state"], "ready")
        self.assertTrue(row["removable"])
        installer.remove("exemplars.library", self.cfg())
        self.assertFalse(self.dest.exists())
        self.assertFalse(use.on("exemplars.library"))

    def test_an_update_shows_on_the_row(self):
        self.install(lp.mock_release("1.0.0"))
        with mock.patch.object(lp, "cached_latest", lambda: {"version": "1.1.0"}):
            row = installer.survey(self.cfg(), only=["exemplars.library"])[0]
        self.assertEqual((row["status"], row["module"]["state"]), ("warn", "update"))
        self.assertIn("1.1.0 is available", row["detail"])

    def test_the_study_sets_ask_for_their_licence_and_need_the_library(self):
        row = installer.survey(self.cfg(), only=["exemplars.library", "exemplars.library.study"])
        st = {r["id"]: r for r in row}["exemplars.library.study"]
        self.assertTrue(st["noncommercial"])
        self.assertIn("Pressing Install accepts", st["licence_notice"])
        self.assertFalse(st["installable"])
        self.assertEqual(st["blocked_by"], ["exemplars.library"])


class RunIo(Io):
    """The installer's io, with run() recorded instead of started: the study sets are never fetched in tests."""
    def __init__(self, stop_after=None):
        super().__init__(stop_after)
        self.ran = []

    def run(self, argv, env=None, timeout=None):
        self.ran.append(list(argv))


class StudyScript(Base):
    """Study-only sets › Install needs the release's fetch_study.py. It was looked up only inside the library folder,
    so a library that Settings reports Ready but that did not come from the release (one built on this computer)
    failed at once with "Install the study library first"."""

    CORE = "form-library-1.0.0-core.tar.gz"
    SCRIPT = "fetch_study.py"

    def built_here(self):
        """A library built on this computer: index, arrays and code, but no marker, no manifest, no fetch script."""
        assets = lp.mock_release()
        self.dest.mkdir(parents=True)
        with tarfile.open(fileobj=io.BytesIO(assets[self.CORE])) as tf:
            for m in tf:
                if m.isfile() and m.name != self.SCRIPT:
                    (self.dest / m.name).parent.mkdir(parents=True, exist_ok=True)
                    (self.dest / m.name).write_bytes(tf.extractfile(m).read())
        self.assertTrue(library.installed(self.dest))
        self.assertFalse(lp.ours(self.dest))
        return assets

    def fetch(self, assets, calls=None, io_=None):
        from form.modules import items
        io_ = io_ or RunIo()
        with mock.patch.object(lp, "_http", lp.mock_opener(assets, calls)), \
                mock.patch.object(lp, "latest", lambda **k: {"version": "1.0.0", "tag": "v1.0.0", "checked": 1}):
            msg = items._library_study_action(config.load())(io_)
        return msg, io_

    def script_bytes(self, assets):
        with tarfile.open(fileobj=io.BytesIO(assets[self.CORE])) as tf:
            return tf.extractfile(self.SCRIPT).read()

    def test_a_library_built_here_gets_the_checked_script_from_the_release(self):
        assets, calls = self.built_here(), []
        msg, io_ = self.fetch(assets, calls)
        self.assertEqual(len(io_.ran), 1, io_.lines)
        argv = io_.ran[0]
        self.assertEqual(argv[0], sys.executable)               # Form Studio's own Python, never python3 on the PATH
        self.assertEqual(argv[1], "-I")
        self.assertEqual(argv[3:], ["--library", str(self.dest), "--accept-licence"])
        script = Path(argv[2])
        self.assertEqual(script.read_bytes(), self.script_bytes(assets))
        self.assertNotEqual(script.parent, self.dest)            # the person's own folder gets no file of ours
        self.assertFalse((self.dest / self.SCRIPT).exists())
        self.assertFalse(lp.ours(self.dest))
        self.assertIn(self.CORE, [n for n, _ in calls])
        self.assertFalse((script.parent / self.CORE).exists())   # the archive is not kept once the script is out
        self.assertTrue(any("SHA-256" in s for s in io_.lines), io_.lines)
        self.assertIn("Fetched the study sets", msg)
        # again: the checked copy is used, and only the small manifest and sums are read to check it
        calls2 = []
        _, io2 = self.fetch(assets, calls2)
        self.assertEqual(io2.ran[0][2], str(script))
        self.assertNotIn(self.CORE, [n for n, _ in calls2])

    def test_an_installed_pack_uses_its_own_script_and_downloads_nothing(self):
        assets = lp.mock_release()
        self.install(assets)
        calls = []
        _, io_ = self.fetch(assets, calls)
        self.assertEqual(io_.ran[0][2], str(self.dest / self.SCRIPT))
        self.assertEqual(calls, [])

    def fetch_with_latest(self, assets, version, calls=None):
        from form.modules import items
        io_ = RunIo()
        with mock.patch.object(lp, "_http", lp.mock_opener(assets, calls)), \
                mock.patch.object(lp, "latest", lambda **k: {"version": version, "tag": "v" + version, "checked": 1}):
            items._library_study_action(config.load())(io_)
        return io_

    def test_a_newer_release_brings_its_fixed_script_without_a_pack_update(self):
        """Library 1.0.3 fixed the fetch (a deleted repository stopped it on Windows). A pack 1.0.2 already installed
        ran its own old script; now the newest release's script is taken, checked the same way."""
        self.install(lp.mock_release("1.0.0"))
        new = lp.mock_release("1.1.0")
        calls = []
        io_ = self.fetch_with_latest(new, "1.1.0", calls)
        script = Path(io_.ran[0][2])
        self.assertNotEqual(script, self.dest / self.SCRIPT)
        self.assertIn("form-library-1.1.0-core.tar.gz", [n for n, _ in calls])
        self.assertEqual(lp.manifest(self.dest)["version"], "1.0.0")           # the pack itself is not touched

    def test_a_newer_release_that_cannot_be_read_falls_back_to_the_installed_script(self):
        self.install(lp.mock_release("1.0.0"))
        io_ = self.fetch_with_latest({}, "1.1.0")                                 # nothing served: every asset fails
        self.assertEqual(io_.ran[0][2], str(self.dest / self.SCRIPT))
        self.assertTrue(any("could not be read" in s for s in io_.lines), io_.lines)

    def test_skipped_sets_show_on_the_row(self):
        from form.modules import items
        self.install(lp.mock_release())
        (self.dest / "study.json").write_text(json.dumps({"sets": ["deepcad"], "skipped": [
            {"set": "github_repos", "reason": "HTTP 404"}]}), encoding="utf-8")
        f = items._d_library_study(config.load(), {})
        self.assertEqual(f.status, "ok")
        self.assertIn("github repos", f.detail)

    def test_a_changed_script_in_the_pack_is_not_run(self):
        assets = lp.mock_release()
        self.install(assets)
        (self.dest / self.SCRIPT).write_text("print('changed')\n", encoding="utf-8")
        _, io_ = self.fetch(assets)
        script = Path(io_.ran[0][2])
        self.assertNotEqual(script, self.dest / self.SCRIPT)
        self.assertEqual(script.read_bytes(), self.script_bytes(assets))

    def test_a_corrupted_core_archive_gives_no_script_and_runs_nothing(self):
        self.built_here()
        io_ = RunIo()
        with self.assertRaises(lp.PackError) as e:
            self.fetch(lp.mock_release(corrupt=self.CORE), io_=io_)
        self.assertIn("SHA-256", str(e.exception))
        self.assertEqual(io_.ran, [])
        self.assertFalse(any(p.name == self.SCRIPT for p in self.tmp.rglob("*")))

    def test_without_the_library_it_asks_for_it_first(self):
        io_ = RunIo()
        with self.assertRaises(RuntimeError) as e:
            self.fetch(lp.mock_release(), io_=io_)
        self.assertIn("Install the study library first", str(e.exception))
        self.assertEqual(io_.ran, [])

    def test_the_stand_in_runs_the_same_path_and_fetches_nothing(self):
        self.built_here()
        from form.modules import items
        with mock.patch.dict(os.environ, {"FORM_INSTALL_MOCK_DOWNLOADS": "1"}), \
                mock.patch.object(lp, "_http", side_effect=AssertionError("no network")):
            io_ = RunIo()
            items._library_study_action(config.load())(io_)
        self.assertEqual(len(io_.ran), 1)
        self.assertEqual(Path(io_.ran[0][2]).read_bytes(), self.script_bytes(lp.mock_release()))



class WindowsNames(Base):
    """Windows refuses <>:"|?*, a trailing dot or space, and device names. The study library once shipped
    "Wheel-RC-1:8-17mm-hex" and failed with WinError 267. On Windows every part is made safe on disk; the manifest and
    the index keep the pack's names. Run on every OS with Windows switched on (the rule is pure)."""
    BAD = "raw/ship/standin/Wheel-RC-1:8-17mm-hex/CON.py"
    SAFE = "raw/ship/standin/Wheel-RC-1-8-17mm-hex/_CON.py"

    def test_the_rule(self):
        self.assertEqual(lp.win_safe("Wheel-RC-1:8-17mm-hex"), "Wheel-RC-1-8-17mm-hex")
        self.assertEqual(lp.win_safe('a<b>c:d"e|f?g*h'), "a-b-c-d-e-f-g-h")
        self.assertEqual(lp.win_safe("name. . "), "name")
        for r in ("CON", "con", "NUL.txt", "COM1", "lpt9.step", "AUX"):
            self.assertEqual(lp.win_safe(r), "_" + r, r)
        for ok in ("CONSOLE", "COM10", "nul-box", "box.py", "_CON.py", "Wheel-RC-1-8-17mm-hex"):
            self.assertEqual(lp.win_safe(ok), ok, "a name already safe comes back unchanged")
        self.assertEqual(lp.win_safe(lp.win_safe("CON:.")), lp.win_safe("CON:."), "applying it twice changes nothing")
        self.assertEqual(lp.local(self.BAD, windows=True), self.SAFE)
        self.assertEqual(lp.local(self.BAD, windows=False), self.BAD, "other systems keep the pack's names")

    def test_unpack_check_and_update_use_the_safe_names(self):
        body = b"result = 'wheel'\n"
        with mock.patch.object(lp, "_on_windows", return_value=True):
            self.install(lp.mock_release(extra={self.BAD: body}))
            self.assertEqual((self.dest / self.SAFE).read_bytes(), body)
            self.assertFalse((self.dest / "raw/ship/standin/Wheel-RC-1:8-17mm-hex").exists())
            self.assertIn(self.BAD, [f["path"] for f in lp.manifest(self.dest)["files"]], "the manifest keeps its name")
            # the index reads the file under its pack name
            row = {"code": None, "path": self.BAD, "format": "cadquery"}
            self.assertEqual(library._code(row, self.dest.resolve()), body.decode())
            # an update without the file removes the safe-named copy
            self.install(lp.mock_release("1.0.1"))
            self.assertFalse((self.dest / self.SAFE).exists())
            self.assertTrue((self.dest / "raw/ship/standin/box.py").is_file())


if __name__ == "__main__":
    unittest.main()
