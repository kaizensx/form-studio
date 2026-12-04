"""Long jobs on large designs: time limits sized by geometry and learned on this computer, timeouts that say what
really happened, exports that never make a call wait and never pile up, a proof that is skipped once it is known to be
too large, and a kernel call that stops at once when newer work replaces it.

The sizes are those of the real case of 2026-12-01: a 257-solid V12 (5,626 faces, 426,112 triangles), exported in 184 s
and checked for over 300 s, whose proof timed out on every call."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from form import metrics  # noqa: E402

V12 = {"solids": 257, "faces": 5626, "triangles": 426112}
BRACKET = {"solids": 1, "faces": 40, "triangles": 2000}


class Metrics(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_prior_then_learned(self):
        e = metrics.estimate(self.d, "export", V12, "assembly")
        self.assertEqual((e["source"], e["n"]), ("prior", 0))
        self.assertGreater(e["seconds"], 60)                    # an engine is not a bracket
        self.assertLess(metrics.estimate(self.d, "export", BRACKET)["seconds"], 5)
        for s in (184.3, 190.0):
            metrics.record(self.d, "export", s, True, V12, "assembly")
        e = metrics.estimate(self.d, "export", V12, "assembly")
        self.assertEqual((e["source"], e["n"]), ("learned", 2))
        self.assertAlmostEqual(e["seconds"], 190.0, delta=1.0)
        # a bracket is never sized from the engine's class while it has none of its own... but the operation's
        # other classes are the last resort, scaled by its size
        self.assertLess(metrics.estimate(self.d, "export", BRACKET)["seconds"], 5)

    def test_a_timeout_makes_the_next_limit_larger(self):
        metrics.record(self.d, "prove", 150.0, True, V12, "assembly")
        before = metrics.estimate(self.d, "prove", V12, "assembly")["seconds"]
        metrics.timed_out(self.d, "prove", 162.0, V12, "assembly")
        after = metrics.estimate(self.d, "prove", V12, "assembly")["seconds"]
        self.assertGreater(after, before)
        self.assertGreaterEqual(after, 162.0 * 1.5 - 1)          # it needed more than its limit
        self.assertEqual(metrics.failures(self.d, "prove", V12, "assembly"), 1)

    def test_nothing_that_names_a_design(self):
        metrics.record(self.d, "export", 12.0, True, V12, "assembly", queued=3.0)
        raw = (self.d / ".metrics" / "timings.jsonl").read_text()
        row = json.loads(raw)
        self.assertEqual(set(row), {"ts", "op", "s", "ok", "w", "b", "k", "q"})
        self.assertEqual(row["b"], "s200+-f<10k")
        from form import usage_log                               # the shared local log has the same observation
        lines = [x for d in usage_log.days(self.d) for x in usage_log.read_day(self.d, d)]
        self.assertEqual([(x["kind"], x["name"], x["ms"], x["solids"], x["faces"]) for x in lines],
                         [("export", "export", 12000, 257, 5626)])
        s = metrics.summary(self.d)
        self.assertTrue(s["kept_on_this_computer"])
        self.assertEqual(s["ops"]["export"]["s200+-f<10k"]["n"], 1)
        self.assertTrue(metrics.forget(self.d))
        self.assertEqual(metrics.rows(self.d), [])

    def test_off(self):
        with mock.patch.dict(os.environ, {"FORM_METRICS": "0"}):
            metrics.record(self.d, "export", 12.0, True, V12)
        self.assertFalse((self.d / ".metrics").exists())


class TimeoutWords(unittest.TestCase):
    def test_limit_text(self):
        from form import worker
        t = worker.limit_text(243.0, {"base": 180.0, "stretch": 1.35, "queued": 12.0})
        self.assertIn("limit 243 s", t)
        self.assertIn("180 s on a quiet machine, ×1.35 for the load", t)
        self.assertIn("waited 12 s in the queue", t)
        t = worker.limit_text(412.0, {"base": 412.0, "stretch": 1.0, "why": "sized for 257 solids and 5626 faces"})
        self.assertIn("sized for 257 solids", t)

    def test_timeout_message_has_elapsed_limit_and_queue(self):
        from form import worker
        from test_feature_cache import _Conn, _Proc
        k = worker.Kernel()
        k._proc = _Proc()
        k._conn = _Conn([])
        with self.assertRaises(worker.KernelFailure) as cm:
            k.call("export", timeout=0.4, _limit={"base": 0.3, "stretch": 1.35, "queued": 7.0})
        info = cm.exception.info
        self.assertEqual(info["kind"], "timeout")
        # the elapsed time is the runner's: a slow one rounds it to 1 s (a macOS runner in the 1.0.0 release check)
        self.assertRegex(info["message"], r"did not finish export in \d+ s \(limit 0 s: 0 s on a quiet machine, ×1\.35")
        self.assertEqual(info["queued_s"], 7.0)
        self.assertIn("elapsed_s", info)

    def test_a_cancelled_call_stops_at_once(self):
        from form import worker
        from test_feature_cache import _Conn, _Proc
        k = worker.Kernel()
        k._proc = _Proc()
        k._conn = _Conn([])
        t0 = time.monotonic()
        stop = {"v": False}

        def later():
            time.sleep(0.3)
            stop["v"] = True
        import threading
        threading.Thread(target=later, daemon=True).start()
        with self.assertRaises(worker.KernelFailure) as cm:
            k.call("export", timeout=60, _cancel=lambda: stop["v"])
        self.assertEqual(cm.exception.info["kind"], "cancelled")
        self.assertLess(time.monotonic() - t0, 3.0)              # not the 60 s it was allowed


class Sized(unittest.TestCase):
    """Studio.deadline from the geometry, and the exports folder kept tidy (no kernel)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        os.environ["FORM_DATA"] = str(self.root)
        from form import config
        from form.studio import Studio
        self.st = Studio(config.load())

    def tearDown(self):
        self.st.kernel.shutdown()
        self.tmp.cleanup()

    def _geometry(self, pid, size, key="g1"):
        d = self.root / pid / "artifacts" / "geometry"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{key}.json").write_text(json.dumps({"faces": size["faces"], "triangles": size["triangles"],
                                                   "build_log": [{"feature": "rods", "status": "built",
                                                                  "solids": size["solids"]}],
                                                   "timing": {"build_s": 17.0}}))

    def test_export_limit_follows_size(self):
        from form import studio as S
        p = {"id": "v12", "recipe": "src:x"}
        self._geometry("v12", V12)
        with mock.patch.object(self.st, "keys", side_effect=S.StudioError("x")), \
                mock.patch.object(self.st, "recipe", side_effect=S.StudioError("x")):
            self.assertEqual(self.st.size_of(p), V12)
            big = self.st.deadline("export", p)
            self.assertGreater(big, S.EXPORT_MIN_S)              # was the 180 s floor, which it ran out of
            self.assertIn("257 solids", self.st.limit_why("export", p))
            for s in (184.0, 186.0):                            # what it took here: the limit follows
                metrics.record(self.root, "export", s, True, V12, "assembly")
            learned = self.st.deadline("export", p)
            self.assertAlmostEqual(learned, S.SIZE_FACTOR * 186.0 + S.DEADLINE_PAD, delta=2.0)
            self.assertIn("from 2 earlier runs here", self.st.limit_why("export", p))
            # the build-sized operations keep their own rule
            self.assertEqual(self.st.deadline("summary", p), max(S.DEADLINE_MIN, 3.0 * 17.0 + S.DEADLINE_PAD))

    def test_sweep_keeps_head_approved_and_newest(self):
        d = self.root / "v12" / "artifacts" / "exports"
        now = time.time()
        for i, name in enumerate(["old1", "old2", "old3", "approved", "newer1", "newer2", "head"]):
            (d / name).mkdir(parents=True)
            (d / name / "meta.json").write_text("{}")
            (d / name / "x.stl").write_bytes(b"0" * 1000)
            os.utime(d / name, (now - 1000 + i * 10, now - 1000 + i * 10))
        os.utime(d / "head", (now - 5000, now - 5000))
        os.utime(d / "approved", (now - 6000, now - 6000))
        (d / "stale.tmp").mkdir()
        os.utime(d / "stale.tmp", (now - 3600, now - 3600))
        (d / "fresh.tmp").mkdir()                               # an export being written now: never touched
        p = {"id": "v12", "approvals": [{"rev": 3}]}
        keys = {None: {"exports": "head"}, 3: {"exports": "approved"}}
        with mock.patch.object(self.st, "keys", side_effect=lambda q, n=None: keys[n]):
            got = self.st._sweep_exports(p)
        self.assertEqual(got["tmp"], 1)
        self.assertEqual(got["pruned"], 3)
        self.assertGreater(got["bytes"], 2000)
        self.assertEqual(sorted(x.name for x in d.iterdir()), ["approved", "fresh.tmp", "head", "newer1", "newer2"])


class Proof(unittest.TestCase):
    def test_too_large_skips_with_a_reason(self):
        from form import contract
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)

        class St:
            def dir(self, pid):
                return root / pid

            def size_of(self, p):
                return V12

            def deadline(self, op, p):
                return 180.0
        st, p = St(), {"id": "v12", "head": 14, "revisions": [{"n": 14}]}
        self.addCleanup(tmp.cleanup)
        self.assertIsNone(contract.too_large(st, p))
        contract._note_too_large(st, p, 162.0)
        big = contract.too_large(st, p)
        self.assertEqual((big["limit_s"], big["solids"]), (162, 257))
        sheet = contract._skipped_sheet(p, [{"id": "a1", "text": "bore 86 mm", "kind": "cylinder"}], None, big)
        self.assertEqual(sheet["rows"][0]["status"], "UNPROVEN")
        self.assertIn("too large to prove within 162 s", sheet["rows"][0]["why"])
        self.assertFalse(sheet["green"])
        # a design that changed materially (smaller) tries again
        st.size_of = lambda p: {"solids": 100, "faces": 2000, "triangles": 100000}
        self.assertIsNone(contract.too_large(st, p))
        # a longer limit alone never retries: the timeout itself raised the learned limit (120 s, 495 s, 1200 s once)
        st.size_of = lambda p: V12
        st.deadline = lambda op, p: 400.0
        self.assertIsNotNone(contract.too_large(st, p))
        st.deadline = lambda op, p: 1200.0
        self.assertIsNotNone(contract.too_large(st, p))


BOX = {"solids": 1, "faces": 6, "triangles": 12}


class ReviewFixes(unittest.TestCase):
    """The senior review of 1.0.0's long jobs: estimates across size classes, a cancel before the op is sent, queue
    time per call, unique checkpoint temp files."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_box_rate_never_sizes_an_engine(self):
        for _ in range(3):
            metrics.record(self.d, "export", 1.5, True, BOX, "prismatic")
        e = metrics.estimate(self.d, "export", V12, "assembly")
        self.assertEqual(e["source"], "prior")                  # the engine's size class has no samples of its own
        prior = metrics.prior("export", V12)
        self.assertLess(e["seconds"], prior * 3.0 + 1)          # was 3,393 s
        self.assertGreater(e["seconds"], prior * 0.5 - 1)
        self.assertEqual(metrics.estimate(self.d, "export", BOX, "prismatic")["source"], "learned")
        for s in (184.0, 186.0):                                # its own samples: learned
            metrics.record(self.d, "export", s, True, V12, "assembly")
        e = metrics.estimate(self.d, "export", V12, "assembly")
        self.assertEqual((e["source"], e["n"]), ("learned", 2))
        self.assertLessEqual(e["seconds"], 6 * 3600)

    def test_cancel_before_the_op_is_sent(self):
        from form import worker
        from test_feature_cache import _Conn, _Proc

        class Conn(_Conn):
            sent = []

            def send(self, msg):
                self.sent.append(msg)
        k = worker.Kernel()
        k._proc = _Proc()
        k._conn = Conn([])
        with self.assertRaises(worker.KernelFailure) as cm:
            k.call("export", timeout=3, _cancel=lambda: True)
        self.assertEqual(cm.exception.info["kind"], "cancelled")
        self.assertEqual(Conn.sent, [])                         # never sent: nothing to stop in the worker
        self.assertEqual(k.restarts, 0)                         # and the worker was not killed for it

    def test_queue_time_is_per_call(self):
        import threading
        from form import worker
        pool = worker.KernelPool(size=2)
        try:
            pool.last_queued = 42.0                             # another thread's call waited 42 s
            seen = {}
            t = threading.Thread(target=lambda: seen.setdefault("q", pool.last_queued))
            t.start()
            t.join()
            self.assertEqual(seen["q"], 0.0)                    # this thread's call waited nothing
            self.assertEqual(pool.last_queued, 42.0)
        finally:
            pool.shutdown()

    def _spy(self):
        real = os.replace
        srcs = []

        def spy(a, b):
            srcs.append(Path(a).name)
            return real(a, b)
        return srcs, spy

    def test_checkpoint_temp_names_are_unique(self):
        from form import featureprog
        srcs, spy = self._spy()
        f = self.d / "x.deps.json"
        with mock.patch.object(featureprog.os, "replace", spy):
            featureprog._jwrite(f, [["a"]])
            featureprog._jwrite(f, [["b"]])
        self.assertEqual(len(set(srcs)), 2)                     # two writers never share a temp file
        self.assertTrue(all(str(os.getpid()) in n for n in srcs))
        self.assertEqual(json.loads(f.read_text()), [["b"]])
        self.assertEqual([x.name for x in self.d.iterdir()], ["x.deps.json"])   # nothing left behind

    def test_checkpoint_put_publishes_whole_files(self):
        from build123d import Solid
        from form import featureprog
        srcs, spy = self._spy()
        with mock.patch.object(featureprog.os, "replace", spy):
            featureprog.checkpoint_put("k1", Solid.make_box(1, 2, 3), d=self.d)
            featureprog.checkpoint_put("k1", Solid.make_box(1, 2, 3), d=self.d)
        self.assertEqual(len(set(srcs)), len(srcs))
        self.assertTrue(all(n.endswith(".tmp") and str(os.getpid()) in n for n in srcs))
        self.assertEqual(sorted(x.name for x in self.d.iterdir()), ["k1.bin", "k1.json"])
        self.assertIsNotNone(featureprog.checkpoint_get("k1", d=self.d))


class Supersede(unittest.TestCase):
    """Studio.run(supersede=True): the same work is found, not restarted; photos and studies are left alone; a
    closing server records its running jobs as cancelled."""

    def setUp(self):
        import threading
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        os.environ["FORM_DATA"] = str(self.root)
        from form import config
        from form.studio import Studio
        self.st = Studio(config.load())
        self.p = {"id": "v12", "head": 3, "name": "V12"}
        self.gate = threading.Event()

        def fake_run(job, nodes, force):
            while not self.gate.is_set() and not self.st._job_cancelled(job):
                time.sleep(0.02)
            job["state"] = "cancelled" if self.st._job_cancelled(job) else "done"
        self.patches = [mock.patch.object(self.st, "load", side_effect=lambda pid: dict(self.p)),
                        mock.patch.object(self.st, "keys", side_effect=lambda p, n=None: {"exports": f"e{p['head']}"}),
                        mock.patch.object(self.st, "_run", fake_run)]
        for x in self.patches:
            x.start()

    def tearDown(self):
        self.gate.set()
        for x in self.patches:
            x.stop()
        self.st.kernel.shutdown()
        self.tmp.cleanup()

    def test_polling_the_same_head_reuses_the_running_job(self):
        a = self.st.run("v12", supersede=True)
        b = self.st.run("v12", supersede=True)                  # run_pipeline polled again: wait_s ran out
        self.assertEqual(a, b)
        self.assertFalse(self.st.jobs.cancel_requested(a))
        self.assertNotIn("superseded_by", self.st.jobs[a])
        self.p["head"] = 4                                      # a newer head: that one replaces it
        c = self.st.run("v12", supersede=True)
        self.assertNotEqual(c, a)
        self.assertEqual(self.st.jobs[a]["superseded_by"], c)
        self.assertTrue(self.st.jobs.cancel_requested(a))

    def test_a_reused_job_waiting_for_quiet_starts_when_asked_now(self):
        a = self.st.run("v12", supersede=True, quiet_s=600)
        self.assertEqual(self.st.run("v12", supersede=True), a)
        self.assertLessEqual(self.st.jobs[a]["quiet_until"], time.time())

    def test_photos_and_studies_are_not_superseded(self):
        for jid, kind in (("ph1", "photo"), ("st1", "study")):
            self.st.jobs[jid] = {"id": jid, "project": "v12", "kind": kind, "state": "running", "started": time.time()}
        self.st.run("v12", supersede=True)
        for jid in ("ph1", "st1"):
            self.assertNotIn("superseded_by", self.st.jobs[jid])
            self.assertFalse(self.st.jobs.cancel_requested(jid))

    def test_stop_jobs_records_cancelled_not_a_crash(self):
        from form import studio as S
        for x in self.patches:
            x.stop()
        self.patches = []
        recorded = []
        p = {"id": "v12", "head": 3, "auto_slice": False}

        def export_until_closed(*a):                            # the kernel call a closing server cuts short
            while not self.st.kernel._closed:
                time.sleep(0.02)
            raise S.StudioError("The geometry kernel stopped unexpectedly and was restarted.", "", kind="crash")
        with mock.patch.object(self.st, "load", return_value=p), \
                mock.patch.object(self.st, "slice_mode", return_value={"on": False}), \
                mock.patch.object(self.st, "keys", return_value={n: "k" + n for n in S.NODES}), \
                mock.patch.object(self.st, "rev", return_value={"n": 3, "values": {}}), \
                mock.patch.object(self.st, "read", return_value=None), \
                mock.patch.object(self.st, "save"), \
                mock.patch.object(self.st, "_record", side_effect=lambda *a, **k: recorded.append(a)), \
                mock.patch.object(self.st, "_make_geometry", side_effect=export_until_closed):
            jid = self.st.run("v12", nodes=["geometry"])
            t0 = time.time()
            while not self.st.jobs[jid].get("steps") and time.time() - t0 < 5:
                time.sleep(0.02)
            self.assertEqual(self.st.stop_jobs(wait_s=5), [jid])
        job = self.st.jobs[jid]
        self.assertEqual(job["state"], "cancelled")
        self.assertEqual(recorded, [])                          # no "stopped unexpectedly" on the head
        self.assertNotIn("error", job["steps"][0])


class Progress(unittest.TestCase):
    def test_now_file_for_the_conversation(self):
        from form import progress
        tmp = tempfile.TemporaryDirectory()
        conv = Path(tmp.name) / ".conversations" / "abc"
        conv.mkdir(parents=True)
        # only this test's calls: a pipeline an earlier test started in this process (a design made is delivered,
        # form/outputs.py) may still be exporting, and the longest call is the one shown
        with mock.patch.dict(os.environ, {"FORM_DATA": tmp.name, "FORM_CONVERSATION": "abc"}), \
                mock.patch.object(progress, "_calls", {}), mock.patch.object(progress, "_step", {}):
            tok = progress.kernel("prove", "v12", 470.0)
            got = progress.read(conv)
            self.assertEqual(got["waiting"]["text"], "Proving the brief")
            self.assertEqual(got["waiting"]["limit"], 470.0)
            progress.step("STEP + STL", "v12", "j1")
            progress.kernel_done(tok)
            got = progress.read(conv)
            self.assertIsNone(got["waiting"])
            self.assertEqual(got["step"]["label"], "STEP + STL")
            progress.step(None)
            self.assertIsNone(progress.read(conv))
        tmp.cleanup()



class EveryExitStopsJobs(unittest.TestCase):
    """S4: every process that serves the engine cancels its running jobs (st.stop_jobs()) before the kernel stops, so
    a job ends as cancelled, never as "the geometry kernel stopped unexpectedly"."""

    def test_stop_jobs_before_kernel_shutdown(self):
        root = Path(__file__).resolve().parents[1]
        for rel, n in (("form/app/main.py", 2), ("form/server.py", 1), ("form/http_api.py", 1),
                       ("form/__main__.py", 1)):
            lines = (root / rel).read_text(encoding="utf-8").splitlines()
            shut = [i for i, s in enumerate(lines) if "st.kernel.shutdown()" in s]
            self.assertEqual(len(shut), n, rel)
            for i in shut:
                near = " ".join(lines[max(0, i - 1):i + 1])
                head = near[:near.rindex("st.kernel.shutdown()")]
                self.assertIn("st.stop_jobs()", head, f"{rel}:{i + 1}")


if __name__ == "__main__":
    unittest.main()
