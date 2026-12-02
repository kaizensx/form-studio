"""A windowed build on Windows starts with no console: sys.stdout, sys.stderr and sys.stdin are None. The app must
start anyway (packaging/entry.py gives each missing stream the null device), and importing the setup checks must not
touch a stream that is not there (form/setup.py's colours)."""
import importlib
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class NoConsole(unittest.TestCase):
    def test_setup_imports_and_colours_with_no_stdout(self):
        saved = sys.stdout
        try:
            sys.stdout = None
            setup = importlib.reload(importlib.import_module("form.setup"))
            self.assertEqual(setup._c("32", "x"), "x")
        finally:
            sys.stdout = saved
            importlib.reload(importlib.import_module("form.setup"))

    def test_entry_gives_missing_streams_the_null_device(self):
        code = (
            "import sys, runpy\n"
            "sys.stdout = sys.stderr = sys.stdin = None\n"
            "sys.argv = ['entry', 'cli', '--help']\n"
            "try:\n"
            "    runpy.run_path(%r, run_name='__main__')\n"
            "except SystemExit as e:\n"
            "    open(%r, 'w').write(repr((e.code, sys.stdout is not None, sys.stderr is not None, sys.stdin is not None)))\n"
        )
        out = Path(os.environ.get("TMPDIR", "/tmp")) / f"form-no-console-{os.getpid()}.txt"
        env = {**os.environ, "PYTHONPATH": str(ROOT)}
        subprocess.run([sys.executable, "-c", code % (str(ROOT / "packaging" / "entry.py"), str(out))],
                       env=env, timeout=120, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        try:
            got = eval(out.read_text(encoding="utf-8"))
        finally:
            out.unlink(missing_ok=True)
        self.assertEqual(got[1:], (True, True, True))
        self.assertIn(got[0], (0, None))


if __name__ == "__main__":
    unittest.main()
