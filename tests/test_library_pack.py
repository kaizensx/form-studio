"""The study library download (form/exemplars/library_pack.py): checked before anything is unpacked, resumable,
never written over or removing a folder Form Studio did not install. Served from an in-memory stand-in release."""
import hashlib
import io
import json
import os
import shutil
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
        (self.dest / "index.sqlite").write_text("hand-built")
        with self.assertRaises(lp.PackError):
            self.install(lp.mock_release())
        with self.assertRaises(lp.PackError):
            lp.remove(self.dest)
        self.assertEqual((self.dest / "index.sqlite").read_text(), "hand-built")

    def test_an_update_keeps_the_study_sets_and_asks_for_them_again(self):
        self.install(lp.mock_release("1.0.0"))
        (self.dest / "raw" / "study_only").mkdir(parents=True)
        (self.dest / "raw" / "study_only" / "x.py").write_text("study")
        (self.dest / "study.json").write_text("{}")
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


if __name__ == "__main__":
    unittest.main()
