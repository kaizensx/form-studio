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
            r = subprocess.run([sys.executable, "-c", PROBE, str(ROOT)], capture_output=True, text=True,
                               timeout=180, env=env, cwd=str(ROOT))
        except subprocess.TimeoutExpired:
            self.fail("the process did not end within 180 s")
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertIn("ready 1", r.stdout, r.stderr[-800:])
        self.assertIn("late: refused closed", r.stdout, r.stderr[-800:])


if __name__ == "__main__":
    unittest.main()
