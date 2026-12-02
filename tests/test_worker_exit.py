"""Once the interpreter starts to exit, the kernel pool starts no worker again (form/worker.py _close_at_exit).

Found in a full run of the unit suite: test_feature_redefine finished its tests in 6 s and then never exited (6 runs
in 16 on a loaded machine). Its Studio's background jobs (daemon threads) were still calling the kernel as the
interpreter exited; one was half-way through starting a worker when multiprocessing's exit handler ran, and Python
then waited at exit for its resource tracker, which waited for that worker, which waited for its parent.

The race itself is a matter of timing, so the test checks the rule that removes it, deterministically: an exit
handler that runs after the pool's own (as a job thread still running at exit does) is refused a worker, and the
process ends."""
import os
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PROBE = textwrap.dedent("""
    import atexit, sys
    sys.path.insert(0, sys.argv[1])
    import multiprocessing.util  # noqa: F401  multiprocessing's exit handler first, as in any Form Studio process
    pool = None

    def late_call():                       # runs after the pool's exit handler (atexit: last in, first out)
        try:
            pool.call("ping", timeout=120)
            print("late: a worker was started", flush=True)
        except Exception as e:
            print("late: refused", getattr(e, "info", {}).get("kind"), flush=True)
    atexit.register(late_call)

    from form import worker
    pool = worker.KernelPool(size=1)
    pool.call("ping", timeout=120)
    print("ready", pool.status()["started"], flush=True)
""")


class ExitClosesThePool(unittest.TestCase):
    def test_no_worker_starts_once_the_interpreter_exits(self):
        env = {**os.environ, "FORM_SKIP_UI": "1"}
        try:
            r = subprocess.run([sys.executable, "-c", PROBE, str(ROOT)], capture_output=True, text=True, encoding="utf-8",
                               timeout=180, env=env, cwd=str(ROOT))
        except subprocess.TimeoutExpired:
            self.fail("the process did not end within 180 s")
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertIn("ready 1", r.stdout, r.stderr[-800:])
        self.assertIn("late: refused closed", r.stdout, r.stderr[-800:])


LEFT = textwrap.dedent("""
    import os, sys, tempfile
    sys.path.insert(0, sys.argv[1])
    tempfile.tempdir = sys.argv[2]            # this run's own temp folder: only its files are counted
    from form import worker

    def left():
        return sorted(f for f in os.listdir(sys.argv[2]) if f.startswith("form-kernel"))
    k = worker.Kernel()
    k.call("ping", timeout=120)
    print("running", len(left()), flush=True)          # the live worker's stack file
    k.stop()
    print("stopped", len(left()), flush=True)
    k.call("ping", timeout=120)                        # a new worker after a stop
    k.call("ping", timeout=120)
    print("again", len(left()), flush=True)
    # the process ends with the worker still running: the exit handler removes its file
""")


class NothingLeftInTemp(unittest.TestCase):
    """A kernel worker's stack file (form-kernel-*.crash) is removed when the worker stops and when the process
    ends; one was left in the temp folder per worker start (27,600 of them on a developer's Mac)."""

    def test_a_kernel_leaves_no_form_kernel_file_behind(self):
        import tempfile
        with tempfile.TemporaryDirectory(prefix="form-test-left-") as tmp:
            r = subprocess.run([sys.executable, "-c", LEFT, str(ROOT), tmp], capture_output=True, text=True, encoding="utf-8",
                               timeout=240, env={**os.environ, "FORM_SKIP_UI": "1"}, cwd=str(ROOT))
            self.assertEqual(r.returncode, 0, r.stderr[-1500:])
            self.assertEqual(r.stdout.split(), ["running", "1", "stopped", "0", "again", "1"], r.stderr[-800:])
            self.assertEqual([f for f in os.listdir(tmp) if f.startswith("form-kernel")], [])


if __name__ == "__main__":
    unittest.main()
