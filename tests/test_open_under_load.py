"""A design opens promptly while background work runs: the reads its opening waits for (the studio, the design's state
and view, its Bench and refine changes) answer in well under 2 s with ~20 background jobs queued.

Found by every_action on a Linux runner (12-04): the design reopened after a Bench row's Start took more than 12 s to
show its workspace. Store.open shows the workspace (Main.qml workLd) once /projects/<id> and its /view have answered,
and the app asked them through one shared pool of request threads (form/app/bridge.py): 8 on a 4-vCPU runner, all of
them held by reads the kernel answers only after the jobs ahead of it (analysis maps, mass, drawings). Measured on a
Mac with the runner's 8 threads, 2 kernel workers, 20 Bench jobs and 18 such reads asked: 8.7 to 11.3 s to open;
with the quick lane, 0.08 to 0.15 s. The engine's side is held here too: none of those reads waits for a project's locks or for a
kernel worker busy with background work.
"""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except ImportError:
    HAS_QT = False

LIMIT_S = 2.0                     # a design open, every read of it answered
SLOW_S = 20.0                     # a read the kernel answers behind the background jobs (released when the test ends)


def _open_paths(pid: str) -> list[str]:
    """What Store.open asks (form/app/qml/Form/Store.qml open, refresh, loadBench, loadRefine)."""
    return ["/studio", f"/projects/{pid}", f"/projects/{pid}/view", f"/projects/{pid}/bench", f"/projects/{pid}/refine"]


@unittest.skipUnless(HAS_QT, "PySide6 is not installed")
class QuickLane(unittest.TestCase):
    """The app's side: the reads a screen waits for have a lane of their own (Bridge.quick)."""

    def test_the_open_reads_and_polls_go_in_the_quick_lane(self):
        from form.app.bridge import quick_read
        for p in _open_paths("shelf-bracket") + ["/projects/shelf-bracket/job/0123abcd99", "/activity?since=17.5",
                                                 "/conversations?involving=shelf-bracket", "/photos", "/boot",
                                                 "/projects/shelf-bracket/stamp"]:
            self.assertTrue(quick_read("GET", p), p)
        # what the kernel answers (behind background work), writes, and anything not named stay in the shared pool
        for m, p in (("GET", "/projects/shelf-bracket/analysis?map=thickness"), ("GET", "/projects/shelf-bracket/mass"),
                     ("GET", "/projects/shelf-bracket/thumb.png?rev=1"), ("POST", "/projects/shelf-bracket/drawing"),
                     ("POST", "/projects/shelf-bracket/view"), ("GET", "/projects/shelf-bracket/view/extra"),
                     ("POST", "/studio"), ("GET", "/projects/Shelf/../x")):
            self.assertFalse(quick_read(m, p), (m, p))

    def test_a_design_opens_while_slow_reads_fill_the_pool(self):
        from PySide6.QtCore import Qt

        from form.app.bridge import Bridge
        gate = threading.Event()

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                if "/analysis" in self.path or "/mass" in self.path:
                    gate.wait(SLOW_S)
                body = json.dumps({"ok": True}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        b = Bridge("127.0.0.1", srv.server_address[1], tempfile.mkdtemp(), "test")
        b.pool.setMaxThreadCount(8)            # a 4-vCPU runner: max(8, cores)
        got = {}
        b.reply.connect(lambda rid, ok, obj: got.__setitem__(rid, time.perf_counter()), Qt.DirectConnection)
        try:
            slow = []
            for i, m in enumerate(["thickness", "overhang", "section", "features", "zebra", "curvature"] * 2):
                slow.append(100 + i)
                b.request(100 + i, "GET", f"/projects/p{i % 2}/analysis?map={m}&rev={i}", None)
            for i in range(8):
                slow.append(200 + i)
                b.request(200 + i, "GET", f"/projects/p{i % 2}/mass?material=m{i}", None)
            time.sleep(0.2)
            t0 = time.perf_counter()
            ids = list(range(1, 6))
            for rid, path in zip(ids, _open_paths("p0")):
                b.request(rid, "GET", path, None)
            while not all(i in got for i in ids) and time.perf_counter() - t0 < SLOW_S:
                time.sleep(0.01)
            took = {p: round(got[i] - t0, 3) if i in got else None for i, p in zip(ids, _open_paths("p0"))}
            self.assertTrue(all(v is not None and v < LIMIT_S for v in took.values()),
                            f"the open's reads waited behind slow ones: {took}")
            self.assertFalse(any(i in got for i in slow), "the slow reads were not in flight")
        finally:
            gate.set()
            b.pool.waitForDone(10000)
            b.quick.waitForDone(10000)
            srv.shutdown()
            srv.server_close()


class EngineOpenUnderLoad(unittest.TestCase):
    """The engine's side: with ~20 background kernel calls queued (every worker busy) and a pipeline holding the
    design's locks, the open's reads answer at once. The design's view is cached, as for a design opened before."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="form-open-load-")
        cls.env = mock.patch.dict(os.environ, {"FORM_DATA": cls.tmp, "FORM_KERNEL_WORKERS": "2"})
        cls.env.start()
        from form import config
        from form.server import EngineServer, make_handler
        from form.studio import Studio
        cls.st = Studio(config.load())
        cls.pid = cls.st.create("Open under load", "storage_box")["id"]
        cls.st.view(cls.st.load(cls.pid))               # opened before: its view is kept
        cls.httpd = EngineServer(("127.0.0.1", 0), make_handler(cls.st))
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}/api"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.st.kernel.stop()
        cls.env.stop()
        shutil.rmtree(cls.tmp, True)

    def get(self, path):
        a = time.perf_counter()
        with urllib.request.urlopen(self.base + path, timeout=60) as r:
            json.loads(r.read())
        return time.perf_counter() - a

    def test_the_open_reads_answer_with_twenty_jobs_queued(self):
        from form.worker import Kernel, KernelPool
        for p in _open_paths(self.pid):                   # warm: the first answer of each imports what it needs
            self.get(p)
        gate, started = threading.Event(), []
        real = Kernel.call

        def call(kernel, op, *a, **kw):                   # background work holds its worker until the test ends
            if op not in KernelPool.INTERACTIVE and op != "ping":
                started.append(op)
                gate.wait(SLOW_S)
                return {}
            return real(kernel, op, *a, **kw)
        jobs = [threading.Thread(target=lambda i=i: self.st.kernel.call(("export", "analyse", "mass", "dfm")[i % 4],
                                                                         key=f"bg{i}", timeout=60), daemon=True)
                for i in range(20)]
        held = threading.Event()

        def pipeline():                                   # a pipeline of this design between its steps
            with self.st.run_lock(self.pid), self.st.lock(self.pid):
                held.set()
                gate.wait(SLOW_S)
        with mock.patch.object(Kernel, "call", call):
            try:
                threading.Thread(target=pipeline, daemon=True).start()
                for t in jobs:
                    t.start()
                held.wait(5)
                deadline = time.monotonic() + 5
                while len(started) < self.st.kernel.size and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertGreaterEqual(len(started), self.st.kernel.size, "every worker busy with background work")
                took = {}
                t0 = time.perf_counter()
                took["/studio"] = self.get("/studio")
                both = [threading.Thread(target=lambda p=p: took.__setitem__(p, self.get(p)))
                        for p in _open_paths(self.pid)[1:3]]  # the state and the view at once, as Store.refresh asks
                for t in both:
                    t.start()
                for t in both:
                    t.join(30)
                for p in _open_paths(self.pid)[3:]:
                    took[p] = self.get(p)
                total = time.perf_counter() - t0
                self.assertLess(total, LIMIT_S, {k: round(v, 3) for k, v in took.items()})
                self.assertEqual(len(started), self.st.kernel.size, "a read of the open waited for a kernel worker")
            finally:
                gate.set()
                for t in jobs:
                    t.join(10)


if __name__ == "__main__":
    unittest.main()
