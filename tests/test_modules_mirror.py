"""Modules install only from Form Studio's mirror and only files whose size and SHA-256 match the lock
(form/modules/mirror.py, envs.py). Every test serves a file:// mirror from a temp folder (tests/modules_fixture.py);
the network is blocked, and uv is a stand-in script."""
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import modules_fixture  # noqa: E402

from form import engines  # noqa: E402
from form.modules import lock, mirror  # noqa: E402

POSIX = os.name != "nt"


class IO:
    def __init__(self, cancel_after: int | None = None):
        self.lines, self.cmds, self.pct = [], [], []
        self.cancel_after = cancel_after

    def say(self, t):
        self.lines.append(t)

    def cancelled(self):
        return self.cancel_after is not None and len(self.lines) >= self.cancel_after

    def progress(self, done, total):
        self.pct.append(int(100 * done / total))

    def run(self, argv, env=None, timeout=None):
        argv = [str(a) for a in argv]
        self.cmds.append(argv)
        if argv[1] == "venv":                                    # the uv stand-in: a venv that links this Python
            d = Path(argv[-1])
            (d / "bin").mkdir(parents=True)
            (d / "bin" / "python").symlink_to(sys.executable)
        elif argv[1] == "pip":
            req = Path(argv[argv.index("-r") + 1]).read_text(encoding="utf-8")
            if "--require-hashes" not in argv or "--no-index" not in argv:
                raise RuntimeError("an install that could reach an index")
            if getattr(self, "pip_fails", False):
                raise RuntimeError("uv exited with 1")
            self.req = req


def _blocked(*a, **k):
    raise AssertionError("a test tried to use the network")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-mirror-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.m = modules_fixture.make(self.tmp / "modules", modules=("game.coacd",))
        env = mock.patch.dict(os.environ, {"FORM_ENGINES_DIR": str(self.tmp / "engines"), "FORM_MODULES_LOCK": self.m["lock"],
                                           "FORM_MODULES_MIRROR": self.m["mirror"]})
        env.start()
        self.addCleanup(env.stop)
        for p in (mock.patch("urllib.request.urlopen", _blocked),
                  mock.patch.object(engines, "ensure_uv", lambda r, io: Path("/stand-in/uv")),
                  mock.patch.dict(engines.SPECS["game.coacd"], {"check": "import json"})):
            p.start()
            self.addCleanup(p.stop)
        self.r = self.tmp / "engines"

    def wheel(self) -> Path:
        return self.m["dir"] / lock.module_files("game.coacd")[0]["name"]

    def leftovers(self) -> list[str]:
        return sorted(p.name for p in self.r.iterdir() if p.name not in (".python",)) if self.r.exists() else []


@unittest.skipUnless(POSIX, "the stand-in environment links this interpreter")
class InstallFromTheMirror(Base):
    def test_installs_offline_from_hashed_files(self):
        io = IO()
        msg = engines.build("game.coacd", None, io)
        self.assertIn("Collision module is ready", msg)
        self.assertIsNotNone(engines.python("game.coacd"))
        pip = next(c for c in io.cmds if c[1] == "pip")
        for flag in ("--offline", "--no-index", "--require-hashes", "--no-deps", "--no-build", "--find-links"):
            self.assertIn(flag, pip)
        for f in lock.module_files("game.coacd"):
            self.assertIn(f"{f['package']}==1.0 --hash=sha256:{f['sha256']}", io.req)
        marker = json.loads((self.r / "game.coacd" / engines.MARKER).read_text(encoding="utf-8"))
        self.assertEqual((marker["lock"], marker["digest"]), ("modules-test", lock.digest("game.coacd")))
        self.assertEqual(engines.state("game.coacd"), "ready")
        self.assertEqual(self.leftovers(), ["game.coacd"])          # no partial folder, no cache
        self.assertEqual(io.pct[-1], 100)
        venv = next(c for c in io.cmds if c[1] == "venv")
        self.assertIn("cpython-3.12.99-test", venv[venv.index("--python") + 1])  # the mirror's Python, not uv's download

    def test_a_wheel_whose_hash_differs_is_refused(self):
        self.wheel().write_bytes(b"wheel game.coacd X")                 # same size, other bytes
        with self.assertRaises(engines.EngineError) as e:
            engines.build("game.coacd", None, IO())
        self.assertIn("SHA-256", str(e.exception))
        self.assertIn("not used", str(e.exception))
        self.assertIsNone(engines.python("game.coacd"))
        self.assertEqual(self.leftovers(), [])

    def test_a_file_of_another_size_is_refused(self):
        self.wheel().write_bytes(b"a longer file than the lock says it is")
        with self.assertRaises(engines.EngineError) as e:
            engines.build("game.coacd", None, IO())
        self.assertRegex(str(e.exception), "larger than the pinned|not the pinned")
        self.assertEqual(self.leftovers(), [])

    def test_a_missing_file_is_refused(self):
        self.wheel().unlink()
        with self.assertRaises(engines.EngineError) as e:
            engines.build("game.coacd", None, IO())
        self.assertIn("The module mirror has no", str(e.exception))
        self.assertEqual(self.leftovers(), [])

    def test_a_python_build_whose_hash_differs_is_refused(self):
        py = self.m["dir"] / lock.runtime_files()["python"]["name"]
        data = bytearray(py.read_bytes())
        data[-1] ^= 1
        py.write_bytes(bytes(data))
        with self.assertRaises(engines.EngineError):
            engines.build("game.coacd", None, IO())
        self.assertFalse(any((self.r / ".python").glob("cpython-*")) if (self.r / ".python").exists() else False)

    def test_offline_is_refused_cleanly_and_never_falls_back(self):
        os.environ.pop("FORM_MODULES_MIRROR")
        tried = []

        def down(req, timeout=None, **kw):
            tried.append(req.full_url)
            raise urllib.error.URLError("nodename nor servname provided")
        with mock.patch("urllib.request.urlopen", down):
            with self.assertRaises(engines.EngineError) as e:
                engines.build("game.coacd", None, IO())
        self.assertIn("could not be reached", str(e.exception))
        self.assertIn("Nothing was installed", str(e.exception))
        self.assertEqual(len(tried), 1)                              # one try, then stop: no other host
        self.assertTrue(tried[0].startswith(mirror.MIRROR_BASE.format(tag="modules-test")), tried)
        self.assertEqual(self.leftovers(), [])

    def test_a_mirror_that_answers_404_is_refused(self):
        os.environ.pop("FORM_MODULES_MIRROR")

        def gone(req, timeout=None, **kw):
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
        with mock.patch("urllib.request.urlopen", gone), self.assertRaises(engines.EngineError) as e:
            engines.build("game.coacd", None, IO())
        self.assertIn("404", str(e.exception))

    def test_only_https_or_file_mirrors(self):
        os.environ["FORM_MODULES_MIRROR"] = "http://example.invalid/"
        with self.assertRaises(engines.EngineError) as e:
            engines.build("game.coacd", None, IO())
        self.assertIn("https://", str(e.exception))

    def test_a_failed_install_keeps_the_working_environment(self):
        engines.build("game.coacd", None, IO())
        before = (self.r / "game.coacd" / engines.MARKER).read_text(encoding="utf-8")
        io = IO()
        io.pip_fails = True
        with self.assertRaises(RuntimeError):
            engines.build("game.coacd", None, io)
        self.assertEqual((self.r / "game.coacd" / engines.MARKER).read_text(encoding="utf-8"), before)
        self.assertEqual(self.leftovers(), ["game.coacd"])

    def test_a_new_install_replaces_the_old_one_in_one_move(self):
        engines.build("game.coacd", None, IO())
        (self.r / "game.coacd" / "left-by-the-old-one").write_text("x", encoding="utf-8")
        engines.build("game.coacd", None, IO())
        self.assertFalse((self.r / "game.coacd" / "left-by-the-old-one").exists())
        self.assertEqual(self.leftovers(), ["game.coacd"])

    def test_cancel_leaves_nothing(self):
        with self.assertRaises(Exception):
            engines.build("game.coacd", None, IO(cancel_after=0))
        self.assertEqual(self.leftovers(), [])

    def test_a_module_not_in_the_lock_for_this_platform(self):
        with self.assertRaises(engines.EngineError) as e:
            engines.build("fea", None, IO())
        self.assertIn("Strength module", str(e.exception))


@unittest.skipUnless(POSIX, "the stand-in environment links this interpreter")
class NeedsUpdate(Base):
    def test_a_new_lock_marks_the_module_for_update(self):
        engines.build("game.coacd", None, IO())
        self.assertEqual(engines.state("game.coacd"), "ready")
        lk = json.loads(Path(self.m["lock"]).read_text(encoding="utf-8"))
        f = next(f for f in lk["files"] if f["name"] == lk["modules"]["game.coacd"][lock.platform_key()][0])
        f["sha256"] = "0" * 64
        Path(self.m["lock"]).write_text(json.dumps(lk), encoding="utf-8")
        os.utime(self.m["lock"], (1, 1))                            # a new mtime: the lock is read again
        self.assertEqual(engines.state("game.coacd"), "update")

    def test_an_environment_from_before_the_mirror_is_ready_when_its_pins_match(self):
        engines.build("game.coacd", None, IO())
        mk = self.r / "game.coacd" / engines.MARKER
        d = json.loads(mk.read_text(encoding="utf-8"))
        d.pop("lock"), d.pop("digest")
        mk.write_text(json.dumps(d), encoding="utf-8")
        self.assertEqual(engines.state("game.coacd"), "ready")
        d["pins"] = ["coacd==0.9"]
        mk.write_text(json.dumps(d), encoding="utf-8")
        self.assertEqual(engines.state("game.coacd"), "update")


class Fetch(Base):
    def test_a_verified_file_is_reused_and_a_bad_one_replaced(self):
        e = lock.module_files("game.coacd")[0]
        cache = self.tmp / "cache"
        p = mirror.fetch(e, cache, "modules-test")
        self.assertTrue(mirror.verified(p, e))
        p.write_bytes(b"tampered with in the cache!")
        p2 = mirror.fetch(e, cache, "modules-test")
        self.assertTrue(mirror.verified(p2, e))
        self.assertEqual(sorted(x.name for x in cache.iterdir()), [e["name"]])

    def test_a_wheel_is_saved_under_its_own_name(self):
        e = dict(lock.module_files("game.coacd")[0])
        local = e["name"].replace("-1.0-", "-1.0+cpu-")
        e["file"] = local
        p = mirror.fetch(e, self.tmp / "cache", "modules-test")
        self.assertEqual(p.name, local)                                  # the asset name on the mirror stays plain
        self.assertTrue(mirror.verified(p, e))

    def test_the_base_url_is_one_constant_on_the_mirror_repo(self):
        os.environ.pop("FORM_MODULES_MIRROR")
        self.assertEqual(mirror.base_url("t1"), "https://github.com/kaizensx/form-studio-modules/releases/download/t1/")
        os.environ["FORM_MODULES_MIRROR"] = "file:///staged/mirror"          # a staged copy replaces it
        self.assertEqual(mirror.base_url("t1"), "file:///staged/mirror/")


if __name__ == "__main__":
    unittest.main()


class DroppedConnection(unittest.TestCase):
    """A transfer cut off part way: the row says so in plain words, and Retry goes on from where it stopped."""

    def setUp(self):
        import hashlib
        self.tmp = Path(tempfile.mkdtemp(prefix="form-mirror-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data = os.urandom(3 * mirror.CHUNK + 123)
        self.entry = {"name": "big.tar.gz", "size": len(self.data), "sha256": hashlib.sha256(self.data).hexdigest(),
                      "url": "https://mirror.example/big.tar.gz"}

    def stream(self, start, break_after):
        import io as _io
        data, test = self.data, self

        class S(_io.BytesIO):
            def __init__(self):
                super().__init__(data[start:])
                self.n = 0

            def read(self, n=-1):
                self.n += 1
                if break_after is not None and self.n > break_after:
                    raise ConnectionResetError(10054, "An existing connection was forcibly closed by the remote host")
                return super().read(n)
        test.offsets.append(start)
        return S(), len(data) - start, start > 0

    def test_the_part_is_kept_and_resumed(self):
        self.offsets = []
        with mock.patch.object(mirror, "_open", lambda url, have: self.stream(have, 1)):
            with self.assertRaises(mirror.MirrorError) as e:
                mirror.fetch(self.entry, self.tmp, "t", IO())
        msg = str(e.exception)
        self.assertIn("stopped part way", msg)
        self.assertIn("cut off", msg)                                    # net.plain_error, not the socket text
        self.assertNotIn("10054", msg)
        part = self.tmp / "big.tar.gz.part"
        self.assertEqual(part.stat().st_size, mirror.CHUNK)
        with mock.patch.object(mirror, "_open", lambda url, have: self.stream(have, None)):
            got = mirror.fetch(self.entry, self.tmp, "t", IO())
        self.assertEqual(self.offsets, [0, mirror.CHUNK])               # Retry asked only for the rest
        self.assertEqual(got.read_bytes(), self.data)
        self.assertFalse(part.exists())
