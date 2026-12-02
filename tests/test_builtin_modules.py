"""A module inside the app reads ready in Settings › Modules, whatever else the engine is asked at the same time
(launch B3).

The packaged app showed "Standard parts module: Not installed" with Get it, while `FORM cli install --list` said
"included in this app". The GUI's engine answers each request on its own thread, and Settings asks for the survey and
the capabilities (a second survey) at once. Both ran importlib.invalidate_caches(), which deletes entries from
sys.path_importer_cache while walking a snapshot of it: run from two threads, one raises KeyError, the parts row
became "Could not check", and every row that is not ok was drawn as "Not installed".
"""
import importlib
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import installer  # noqa: E402
from form.modules import status  # noqa: E402

HAVE_PARTS = all(importlib.util.find_spec(m) is not None for m in ("bd_warehouse", "py_gearworks"))


class TwoAtOnce:
    """importlib.invalidate_caches as it behaves when two threads run it together: the second one raises KeyError
    (as the real one does on an entry the first has just deleted). Deterministic: each call takes 20 ms."""

    def __init__(self):
        self.inside, self.lock, self.overlaps = 0, threading.Lock(), 0

    def __call__(self):
        with self.lock:
            self.inside += 1
            clash = self.inside > 1
        try:
            time.sleep(0.02)
            if clash:
                self.overlaps += 1
                raise KeyError("/nonexistent/entry")
        finally:
            with self.lock:
                self.inside -= 1


class LookupsOneAtATime(unittest.TestCase):
    def test_the_real_race_exists(self):
        """The cause, shown with the real function: concurrent invalidate_caches raises KeyError (most runs)."""
        saved = list(sys.path)
        sys.path += [f"/nonexistent/form-b3-{i}" for i in range(200)]
        errors, stop = [], threading.Event()

        def churn():                                 # imports put the entries back, as the app's threads do
            while not stop.is_set():
                try:
                    importlib.import_module("form_b3_no_such_module")
                except ImportError:
                    pass

        def inv():
            for _ in range(2000):
                try:
                    importlib.invalidate_caches()
                except KeyError as e:
                    errors.append(e)
        old = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        try:
            ts = [threading.Thread(target=churn)] + [threading.Thread(target=inv) for _ in range(3)]
            for t in ts:
                t.start()
            for t in ts[1:]:
                t.join()
        finally:
            stop.set()
            ts[0].join()
            sys.setswitchinterval(old)
            sys.path[:] = saved
        if not errors:
            self.skipTest("this interpreter did not interleave the calls this time (the race is timing-dependent)")
        self.assertIsInstance(errors[0], KeyError)

    @unittest.skipUnless(HAVE_PARTS, "the standard parts libraries are not in this Python")
    def test_surveys_at_once_all_say_ok(self):
        fake = TwoAtOnce()
        with mock.patch("importlib.invalidate_caches", fake), mock.patch.object(installer, "frozen", return_value=False):
            with ThreadPoolExecutor(6) as ex:
                got = list(ex.map(lambda _: installer._d_parts({}, {}).status, range(24)))
        self.assertEqual(fake.overlaps, 0, "invalidate_caches ran on two threads at once")
        self.assertEqual(set(got), {"ok"})

    @unittest.skipUnless(HAVE_PARTS, "the standard parts libraries are not in this Python")
    def test_packaged_app_only_looks(self):
        """A packaged app cannot gain libraries while it runs: no cache to forget, so nothing to race on."""
        fake = TwoAtOnce()
        with mock.patch("importlib.invalidate_caches", fake), mock.patch.object(installer, "frozen", return_value=True):
            f = installer._d_parts({}, {})
        self.assertEqual(f.status, "ok")
        self.assertIn("included in this app", f.detail)
        self.assertEqual(fake.overlaps, 0)

    def test_missing_modules(self):
        self.assertEqual(installer.missing_modules(("json", "form_b3_no_such_module")), ["form_b3_no_such_module"])


class BuiltinNeverGetIt(unittest.TestCase):
    def row(self, st):
        return {"id": "parts", "status": st, "version": "", "manual": "https://example.invalid/releases", "installable": False}

    def test_ready_when_ok(self):
        self.assertEqual(status.module(self.row("ok"), {})["state"], "ready")

    def test_packaged_without_it_is_not_for_this_computer(self):
        with mock.patch.object(installer, "frozen", return_value=True):
            for st in ("warn", "missing"):
                m = status.module(self.row(st), {})
                self.assertEqual(m["kind"], "builtin")
                self.assertEqual(m["state"], "unavailable", st)

    def test_source_checkout_without_it_installs_from_the_row(self):
        with mock.patch.object(installer, "frozen", return_value=False):
            self.assertEqual(status.module(self.row("missing"), {})["state"], "missing")

    def test_panel_never_offers_get_it_for_a_builtin(self):
        qml = (Path(installer.__file__).resolve().parent / "app" / "qml" / "Form" / "ModulesPanel.qml").read_text(encoding="utf-8")
        i = qml.index('objectName: "moduleGet"')
        self.assertIn('row.m.kind !== "builtin"', qml[i:i + 400])


if __name__ == "__main__":
    unittest.main()
