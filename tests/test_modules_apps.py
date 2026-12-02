"""Programs and data from Form Studio's module mirror (form/modules/apps.py, data.py, mirror.py): installed into Form
Studio's own folder at the pinned version, split files joined and checked, a wrong hash refused, the person's own
copy left as it is and usable instead, and a platform without a pinned build keeping its earlier route. Every test
serves a file:// mirror from a temp folder (tests/modules_fixture.py) and blocks the network."""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import modules_fixture  # noqa: E402

from form import config, installer  # noqa: E402
from form.modules import apps, data, lock, mirror  # noqa: E402

POSIX = os.name != "nt"
HERE = lock.platform_key()
ELSEWHERE = next(p for p in lock.PLATFORMS if p != HERE)


class IO:
    def __init__(self):
        self.lines = []

    def say(self, t):
        self.lines.append(t)

    def cancelled(self):
        return False


def _no_network(*a, **k):
    raise AssertionError("a test tried to use the network")


def cfg_for(tmp: Path) -> dict:
    c = {k: dict(v) for k, v in config.DEFAULTS.items()}
    c["data"]["dir"] = str(tmp / "data")
    c["_path"] = str(tmp / "studio.toml")
    return c


EXE = "#!/bin/sh\necho 'Program 2.5.1'\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-apps-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = cfg_for(self.tmp)
        self.m = modules_fixture.make(self.tmp / "modules", modules=())
        self.lk = self.m["lk"]
        self.env = mock.patch.dict(os.environ, {"FORM_MODULES_LOCK": self.m["lock"], "FORM_MODULES_MIRROR": self.m["mirror"],
                                                "FORM_CONFIG": str(self.tmp / "studio.toml"),
                                                "FORM_DATA": str(self.tmp / "data"),
                                                # the compatibility list is fetched in the background; not here
                                                "FORM_NO_COMPAT_CHECK": "1"})
        self.env.start()
        os.environ.pop("FORM_MODULES_DIR", None)
        self.net = mock.patch("urllib.request.urlopen", _no_network)
        self.net.start()

    def tearDown(self):
        self.net.stop()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def app(self, aid="slicer.orca", part_size=0, **kw):
        payload = modules_fixture.zip_of({"Prog/orca-slicer": EXE.encode(), "Prog/readme.txt": b"x" * 5000},
                                         {"Prog/orca-slicer": 0o755})
        return modules_fixture.add_app(self.tmp / "modules", self.lk, aid, payload, "zip", ["*/orca-slicer"],
                                       version="2.5.1", part_size=part_size, **kw)


class InstallIntoTheOwnFolder(Base):
    def test_install_and_remove_stay_inside_the_modules_folder(self):
        self.app()
        before = {p for p in self.tmp.rglob("*")}
        msg = apps.install("slicer.orca", self.cfg, IO())
        self.assertIn("2.5.1 is ready", msg)
        folder = Path(self.cfg["data"]["dir"]) / ".modules" / "apps" / "slicer.orca" / "2.5.1"
        m = apps.installed("slicer.orca", self.cfg)
        self.assertEqual(Path(m["folder"]), folder)
        self.assertEqual(Path(m["exe"]), folder / "Prog" / "orca-slicer")
        self.assertEqual(json.loads((folder / apps.MARKER).read_text(encoding="utf-8"))["sha256"], self.lk["apps"]["slicer.orca"] and
                         next(f for f in self.lk["files"] if f["kind"] == "program")["sha256"])
        if POSIX:
            self.assertTrue(os.access(m["exe"], os.X_OK))
        new = {p for p in self.tmp.rglob("*")} - before
        root = Path(self.cfg["data"]["dir"]) / ".modules"
        self.assertTrue(all(root in p.parents or p == root or p in root.parents for p in new), sorted(map(str, new)))
        self.assertFalse((root / ".cache").exists())                 # the fetched files are gone after the install
        self.assertEqual(apps.pinned("slicer.orca", self.cfg), m["exe"])
        self.assertEqual(apps.state("slicer.orca", self.cfg), "ready")
        gone = apps.remove("slicer.orca", self.cfg)
        self.assertEqual(gone, [root / "apps" / "slicer.orca"])
        self.assertFalse((root / "apps" / "slicer.orca").exists())
        self.assertIsNone(apps.pinned("slicer.orca", self.cfg))
        self.assertEqual(apps.state("slicer.orca", self.cfg), "missing")

    def test_the_installer_uses_the_mirror_and_the_adapter_runs_the_pinned_copy(self):
        self.app()
        rows = {r["id"]: r for r in installer.survey(self.cfg, only=["slicer.orca"])}
        plan = rows["slicer.orca"]["plan"]
        self.assertEqual(plan["id"], "mirror")
        self.assertTrue(any("SHA-256" in c for c in plan["commands"]), plan["commands"])
        self.assertTrue(any("yourself stays as it is" in c for c in plan["commands"]), plan["commands"])
        job = installer.Installer(self.cfg).install(["slicer.orca"], start=False)
        job.run()
        self.assertEqual(job.state, "done", job.public()["log"])
        from form import slicer
        self.assertEqual(slicer.adapter("orca").find_app(self.cfg), apps.installed("slicer.orca", self.cfg)["exe"])
        row = installer.survey(self.cfg, only=["slicer.orca"])[0]
        self.assertEqual(row["module"]["state"], "ready")
        self.assertEqual(row["program"]["pinned"], {"version": "2.5.1", "available": True, "installed": True, "why": ""})
        self.assertTrue(row["removable"])
        out = installer.remove("slicer.orca", self.cfg)
        self.assertIn("Removed", out["message"])
        self.assertFalse(apps.installed("slicer.orca", self.cfg))

    def test_a_new_install_replaces_an_older_version_and_says_update_before(self):
        self.app()
        old = apps.app_dir("slicer.orca", self.cfg) / "2.4.0"
        (old / "Prog").mkdir(parents=True)
        (old / "Prog" / "orca-slicer").write_text(EXE, encoding="utf-8")
        (old / apps.MARKER).write_text(json.dumps({"id": "slicer.orca", "version": "2.4.0", "exe": "Prog/orca-slicer"}), encoding="utf-8")
        self.assertEqual(apps.state("slicer.orca", self.cfg), "update")
        apps.install("slicer.orca", self.cfg, IO())
        self.assertEqual(apps.state("slicer.orca", self.cfg), "ready")
        self.assertFalse(old.exists())

    def test_unpacking_refuses_paths_that_leave_the_folder(self):
        payload = modules_fixture.zip_of({"../escape": b"x", "Prog/orca-slicer": EXE.encode()})
        modules_fixture.add_app(self.tmp / "modules", self.lk, "slicer.orca", payload, "zip", ["*/orca-slicer"],
                                version="2.5.1")
        with self.assertRaises(apps.AppError):
            apps.install("slicer.orca", self.cfg, IO())
        self.assertFalse((self.tmp / "data" / "escape").exists() or (self.tmp / "escape").exists())
        self.assertIsNone(apps.installed("slicer.orca", self.cfg))

    def test_an_archive_without_its_program_installs_nothing(self):
        payload = modules_fixture.zip_of({"Prog/readme.txt": b"x"})
        modules_fixture.add_app(self.tmp / "modules", self.lk, "slicer.orca", payload, "zip", ["*/orca-slicer"],
                                version="2.5.1")
        with self.assertRaises(apps.AppError) as e:
            apps.install("slicer.orca", self.cfg, IO())
        self.assertIn("is not in it", str(e.exception))
        base = apps.app_dir("slicer.orca", self.cfg)
        self.assertEqual([p.name for p in base.iterdir()] if base.exists() else [], [])


class SplitFiles(Base):
    def test_a_split_program_is_joined_and_checked(self):
        whole = self.app(part_size=700)
        self.assertGreater(len(whole["parts"]), 2)
        self.assertEqual(lock.validate(self.lk), [])
        apps.install("slicer.orca", self.cfg, IO())
        self.assertIsNotNone(apps.installed("slicer.orca", self.cfg))

    def test_a_split_data_file_is_joined_into_the_module_folder(self):
        blob = os.urandom(5000)
        modules_fixture.add_data(self.tmp / "modules", self.lk, "recon.learned",
                                 {"model.safetensors": blob, "tokenizer/vocab.json": b"{}"}, part_size=1500)
        dest = self.tmp / "data" / "models" / "cad-recode"
        info = data.install("recon.learned", dest, IO())
        self.assertEqual((dest / "model.safetensors").read_bytes(), blob)
        self.assertEqual((dest / "tokenizer" / "vocab.json").read_bytes(), b"{}")
        self.assertEqual(info["sha256"]["model.safetensors"], hashlib.sha256(blob).hexdigest())
        self.assertTrue((dest / data.MARKER).is_file())
        self.assertEqual(sorted(p.name for p in dest.parent.iterdir()), ["cad-recode"])   # no parts, no cache left

    def test_a_part_with_another_hash_is_refused(self):
        whole = self.app(part_size=700)
        (self.tmp / "modules" / "mirror" / whole["parts"][1]).write_bytes(b"tampered")
        with self.assertRaises(apps.AppError) as e:
            apps.install("slicer.orca", self.cfg, IO())
        self.assertIn("not the pinned", str(e.exception))
        self.assertIsNone(apps.installed("slicer.orca", self.cfg))
        self.assertFalse((Path(self.cfg["data"]["dir"]) / ".modules" / ".cache").exists())

    def test_parts_that_do_not_join_to_the_whole_file_are_refused(self):
        """Every part is the pinned one, but the whole file's hash in the lock is another: nothing is used."""
        whole = self.app(part_size=700)
        whole["sha256"] = "0" * 64
        (self.tmp / "modules" / "lock.json").write_text(json.dumps(self.lk), encoding="utf-8")
        with self.assertRaises(apps.AppError) as e:
            apps.install("slicer.orca", self.cfg, IO())
        self.assertIn("put together from its", str(e.exception))
        self.assertIsNone(apps.installed("slicer.orca", self.cfg))

    def test_the_lock_refuses_an_asset_over_the_limit_and_parts_that_do_not_add_up(self):
        lk = json.loads(json.dumps(self.lk))
        whole = self.app(part_size=700)
        lk = json.loads(json.dumps(self.lk))
        f = next(x for x in lk["files"] if x["name"] == whole["name"])
        f["size"] += 1
        self.assertTrue(any("do not add up" in b for b in lock.validate(lk)))
        big = dict(next(x for x in lk["files"] if x["kind"] == "source"), name="huge.bin", size=lock.PART_MAX + 1)
        big["url"] = big["url"].rsplit("/", 1)[0] + "/huge.bin"
        lk["files"].append(big)
        self.assertTrue(any("split it" in b for b in lock.validate(lk)))


class HashMismatch(Base):
    def test_a_program_with_another_hash_is_refused_and_deleted(self):
        whole = self.app()
        (self.tmp / "modules" / "mirror" / whole["name"]).write_bytes(b"not the pinned program")
        with self.assertRaises(apps.AppError) as e:
            apps.install("slicer.orca", self.cfg, IO())
        self.assertRegex(str(e.exception), "not the pinned|bytes, not the pinned")
        self.assertIsNone(apps.installed("slicer.orca", self.cfg))
        self.assertFalse(any((Path(self.cfg["data"]["dir"]) / ".modules").rglob("*.zip")))


@unittest.skipUnless(POSIX, "the own copy is a shell script")
class OwnCopy(Base):
    def setUp(self):
        super().setUp()
        self.app()
        self.mine = self.tmp / "mine" / "orca-slicer"
        self.mine.parent.mkdir()
        self.mine.write_text("#!/bin/sh\necho mine\n", encoding="utf-8")
        self.mine.chmod(0o755)
        self.cfg["slicer"]["orca"] = {"app": str(self.mine)}
        self.mine_sha = hashlib.sha256(self.mine.read_bytes()).hexdigest()

    def test_the_pinned_copy_runs_by_default_and_the_own_copy_on_request(self):
        from form import slicer
        a = slicer.adapter("orca")
        self.assertEqual(a.find_app(self.cfg), str(self.mine))          # nothing pinned yet: theirs, as before
        apps.install("slicer.orca", self.cfg, IO())
        pinned = apps.installed("slicer.orca", self.cfg)["exe"]
        self.assertEqual(a.find_app(self.cfg), pinned)                  # installed: the tested copy
        self.assertEqual(apps.own_copy("slicer.orca", self.cfg, apps.finder("slicer.orca")), str(self.mine))
        self.cfg["own"]["orca"] = True                                  # Settings › Modules: use my own copy
        self.assertEqual(a.find_app(self.cfg), str(self.mine))
        self.cfg["own"]["orca"] = False
        self.assertEqual(a.find_app(self.cfg), pinned)
        apps.remove("slicer.orca", self.cfg)
        self.assertEqual(hashlib.sha256(self.mine.read_bytes()).hexdigest(), self.mine_sha)   # never touched
        self.assertEqual(a.find_app(self.cfg), str(self.mine))

    def test_the_modules_page_shows_the_own_copy_with_its_version_and_the_tested_one(self):
        apps.install("slicer.orca", self.cfg, IO())
        with mock.patch.object(apps, "own_version", lambda aid, p: "2.4.0"):
            row = installer.survey(self.cfg, only=["slicer.orca"])[0]
        own = row["program"]["own"]
        self.assertEqual((own["version"], own["tested"], own["on"], own["key"]), ("2.4.0", "2.5.1", False, "own.orca"))
        self.assertTrue(own["path"].endswith("mine/orca-slicer"))
        self.assertEqual(row["module"]["state"], "ready")

    def test_before_the_tested_copy_is_installed_the_row_offers_it_and_keeps_theirs(self):
        row = installer.survey(self.cfg, only=["slicer.orca"])[0]
        self.assertEqual(row["status"], "ok")                           # their copy is found
        self.assertEqual(row["module"]["state"], "own")
        self.assertTrue(row["installable"])                             # and the tested one can be added beside it
        self.assertEqual(row["plan"]["id"], "mirror")
        self.assertFalse(row["default"])                                # never pre-ticked: theirs works

    def test_the_switch_is_a_setting(self):
        from form import config_edit
        r = config_edit.set_values(self.cfg, {"own.orca": True}, path=self.tmp / "studio.toml")
        self.assertEqual(r["changed"], {"own.orca": True})
        self.assertTrue(apps.own_on("slicer.orca", self.cfg))
        self.assertIn("[own]\norca = true", (self.tmp / "studio.toml").read_text(encoding="utf-8"))


class MissingPlatform(Base):
    def test_a_platform_without_a_pinned_build_keeps_the_earlier_route(self):
        payload = modules_fixture.zip_of({"Prog/orca-slicer": EXE.encode()})
        modules_fixture.add_app(self.tmp / "modules", self.lk, "kicad", payload, "zip", ["*/orca-slicer"],
                                version="10.0.8", plat=ELSEWHERE,
                                missing={HERE: "upstream ships this platform only as distribution packages"})
        with self.assertRaises(lock.LockError) as e:
            lock.app_platform("kicad")
        self.assertIn("only as distribution packages", str(e.exception))
        self.assertEqual(lock.app_version("kicad"), "")
        with self.assertRaises(apps.AppError):
            apps.install("kicad", self.cfg, IO())
        sw = installer.get("kicad")
        ms = installer.methods_for(sw, ctx={"cfg": self.cfg})
        self.assertNotIn("mirror", [m.id for m in ms])                  # the package manager or the download page
        self.assertIn("download", [m.id for m in ms])
        row = installer.survey(self.cfg, only=["kicad"])[0]
        self.assertFalse(row["program"]["pinned"]["available"])
        self.assertIn("distribution packages", row["program"]["pinned"]["why"])


@unittest.skipUnless(POSIX, "the stand-in Java is a shell script")
class Runtime(Base):
    def test_freerouting_installs_its_java_first_and_runs_on_it(self):
        java = modules_fixture.tar_of({"jdk-25-jre/Contents/Home/bin/java": b"#!/bin/sh\necho java\n",
                                       "jdk-25-jre/bin/java": b"#!/bin/sh\necho java\n"},
                                      {"jdk-25-jre/Contents/Home/bin/java": 0o755, "jdk-25-jre/bin/java": 0o755})
        modules_fixture.add_app(self.tmp / "modules", self.lk, "runtime.java", java, "tar",
                                ["*/Contents/Home/bin/java", "*/bin/java"], version="25.0.5.1+2", kind="runtime")
        modules_fixture.add_app(self.tmp / "modules", self.lk, "freerouting", b"PK jar bytes", "jar",
                                ["freerouting-2.5.0.jar"], version="2.5.0", needs=("runtime.java",),
                                name="freerouting-2.5.0.jar")
        apps.install("freerouting", self.cfg, IO())
        self.assertIsNotNone(apps.installed("runtime.java", self.cfg))
        from form.board import specctra
        self.cfg["use"]["freerouting"] = True
        st = specctra.status(self.cfg)
        self.assertTrue(st["available"], st)
        self.assertTrue(st["path"].endswith("freerouting-2.5.0.jar"))
        cmd = specctra.command(st["path"], Path("b.dsn"), Path("b.ses"), 5, self.cfg)
        self.assertEqual(cmd[0], apps.java(self.cfg))
        self.assertEqual(cmd[1:3], ["-jar", st["path"]])
        apps.remove("freerouting", self.cfg)                             # nothing else needs the runtime: it goes too
        self.assertIsNone(apps.installed("runtime.java", self.cfg))


@unittest.skipUnless(POSIX, "the stand-in 7-Zip is a shell script")
class SevenZip(Base):
    def test_an_installer_is_unpacked_with_the_pinned_7zip_and_never_run(self):
        """Windows' .7z archives and installers are opened with the pinned 7-Zip (`7z x -y -o<folder> <file>`), which
        is installed first; the installer itself is never started."""
        sz = ("#!/bin/sh\nfor a; do case \"$a\" in -o*) out=\"${a#-o}\";; esac; done\n"
              "mkdir -p \"$out/bin\"; printf 'cli' > \"$out/bin/kicad-cli.exe\"; echo \"$@\" > \"$out/args\"\n")
        modules_fixture.add_app(self.tmp / "modules", self.lk, "helper.7zip",
                                modules_fixture.tar_of({"7z/7z.exe": sz.encode()}, {"7z/7z.exe": 0o755}), "tar",
                                ["*/7z.exe"], version="26.06", kind="helper")
        modules_fixture.add_app(self.tmp / "modules", self.lk, "kicad", b"MZ not to be run", "nsis",
                                ["bin/kicad-cli.exe"], version="10.0.8", name="kicad-10.0.8-x86_64.exe")
        apps.install("kicad", self.cfg, IO())
        m = apps.installed("kicad", self.cfg)
        self.assertTrue(m["exe"].endswith("bin/kicad-cli.exe"))
        args = (Path(m["folder"]) / "args").read_text(encoding="utf-8").split()
        self.assertEqual(args[:2], ["x", "-y"])
        self.assertTrue(args[-1].endswith("kicad-10.0.8-x86_64.exe"))
        self.assertIsNotNone(apps.installed("helper.7zip", self.cfg))
        apps.remove("kicad", self.cfg)
        self.assertIsNone(apps.installed("helper.7zip", self.cfg))     # nothing else needs it


class LearnedWeights(Base):
    def test_the_weights_come_from_the_mirror_and_say_so(self):
        modules_fixture.add_data(self.tmp / "modules", self.lk, "recon.learned",
                                 {"model.safetensors": b"w" * 300, "config.json": b"{}",
                                  "tokenizer/tokenizer.json": b"{}", "tokenizer/tokenizer_config.json": b"{}",
                                  "tokenizer/vocab.json": b"{}", "tokenizer/merges.txt": b"m"}, part_size=128)
        from form.recon.learned import __main__ as dl
        folder = self.tmp / "data" / "models" / "cad-recode"
        info = dl.download(folder, echo=lambda s: None)
        self.assertEqual(info["lock"], "modules-test")
        self.assertTrue(info["mirror"].startswith("file:"))
        from form.recon import learned
        self.assertFalse(learned.status(folder).get("missing_weights"), learned.status(folder))


if __name__ == "__main__":
    unittest.main()
