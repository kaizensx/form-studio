"""External tools start in a folder that exists, even when the caller's own folder was deleted.

OpenSCAD 2026.10 aborts at start (std::filesystem::current_path throws) when it inherits a deleted working
directory, and macOS then shows a crash dialog. Every probe and launch of an outside program passes its own cwd.
"""
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import cad_bridges, installer, setup  # noqa: E402

FAKE = """#!/bin/sh
/bin/pwd -P >/dev/null 2>&1 || {{ echo "cwd gone" >&2; exit 134; }}
echo "FakeTool version 1.0"
"""

@unittest.skipIf(sys.platform.startswith("win"), "a deleted working directory cannot happen on Windows")
class DeletedCwd(unittest.TestCase):
    def setUp(self):
        self.tools = Path(tempfile.mkdtemp(prefix="form-tool-"))
        self.addCleanup(shutil.rmtree, self.tools, True)
        self.exe = self.tools / "faketool"
        self.exe.write_text(FAKE.format(), encoding="utf-8")
        self.exe.chmod(self.exe.stat().st_mode | stat.S_IEXEC)
        self.home = os.getcwd()
        gone = Path(tempfile.mkdtemp(prefix="form-gone-"))
        self.addCleanup(shutil.rmtree, gone, True)
        os.chdir(gone)
        gone.rmdir()

    def tearDown(self):
        os.chdir(self.home)
        shutil.rmtree(self.tools, ignore_errors=True)

    def test_version_probe(self):
        self.assertEqual(cad_bridges.version(str(self.exe)), "FakeTool version 1.0")

    def test_setup_run(self):
        rc, out = setup._run([str(self.exe)])
        self.assertEqual((rc, out), (0, "FakeTool version 1.0"))

    def test_installer_run(self):
        rc, out = installer._run([str(self.exe)])
        self.assertEqual((rc, out), (0, "FakeTool version 1.0"))

    @unittest.skipUnless(cad_bridges.find_openscad() if hasattr(cad_bridges, "find_openscad") else None,
                         "OpenSCAD is not installed")
    def test_real_openscad_version(self):
        v = cad_bridges.version(cad_bridges.find_openscad())
        self.assertNotEqual(v, "unknown version")


if __name__ == "__main__":
    unittest.main()
