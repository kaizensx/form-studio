"""form/procs.py run_bounded: a detection call's timeout holds even when the program leaves a child holding its output
(an npm .cmd wrapper and its node on Windows), and everything it started is stopped."""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from form import procs


class RunBounded(unittest.TestCase):
    def test_output_and_exit_code(self):
        r = procs.run_bounded([sys.executable, "-c", "import sys; print('v1.2'); sys.stderr.write('e'); sys.exit(3)"],
                              timeout=30)
        self.assertEqual((r.returncode, r.stdout.strip(), r.stderr), (3, "v1.2", "e"))

    def test_a_child_holding_the_pipes_does_not_hold_the_call(self):
        pidf = Path(tempfile.mkdtemp(prefix="form-procs-")) / "child.pid"
        child = f"import os,time; open(r'{pidf}','w').write(str(os.getpid())); time.sleep(30)"
        parent = (f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child!r}]); time.sleep(30)")
        t0 = time.time()
        with self.assertRaises(subprocess.TimeoutExpired):
            procs.run_bounded([sys.executable, "-c", parent], timeout=2)
        self.assertLess(time.time() - t0, 10)
        for _ in range(50):
            if pidf.exists() and pidf.read_text():
                break
            time.sleep(0.1)
        pid = int(pidf.read_text())
        for _ in range(30):                      # the child is stopped with it
            if not procs.pid_alive(pid):
                break
            time.sleep(0.1)
        self.assertFalse(procs.pid_alive(pid))

    def test_an_interrupt_stops_what_it_started(self):
        """The command runs in a new session, so Ctrl+C in the terminal never reached it: a KeyboardInterrupt while
        waiting left it (and its children) running. Now the group is stopped before the interrupt goes on."""
        from unittest import mock
        pidf = Path(tempfile.mkdtemp(prefix="form-procs-")) / "child.pid"
        child = f"import os,time; open(r'{pidf}','w').write(str(os.getpid())); time.sleep(60)"
        parent = (f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child!r}]); time.sleep(60)")
        real = procs.popen_tree
        started = []

        def popen(cmd, **kw):
            p = real(cmd, **kw)
            started.append(p)
            def interrupted(*a, **k):
                for _ in range(100):                      # the child is up before the interrupt comes
                    if pidf.exists() and pidf.read_text():
                        break
                    time.sleep(0.1)
                raise KeyboardInterrupt
            p.communicate = interrupted
            return p
        with mock.patch.object(procs, "popen_tree", popen), self.assertRaises(KeyboardInterrupt):
            procs.run_bounded([sys.executable, "-c", parent], timeout=60)
        pid = int(pidf.read_text())
        for _ in range(50):
            if not procs.pid_alive(pid) and started[0].poll() is not None:
                break
            time.sleep(0.1)
        self.assertIsNotNone(started[0].poll(), "the command is stopped")
        self.assertFalse(procs.pid_alive(pid), "and what it started")


if __name__ == "__main__":
    unittest.main()
