"""The update check (form/updates.py _check): a check that got no answer is not remembered as "no newer version" for a
day. Nothing here touches the network."""
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from form import updates


class FailedCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="form-upd-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.dict(os.environ, {"FORM_NO_UPDATE_CHECK": "", "FORM_FAKE_LATEST": ""}),
                  mock.patch.object(updates, "in_rollout", lambda *a, **k: (True, 0, 100))):
            p.start()
            self.addCleanup(p.stop)

    def check(self, fetch):
        with mock.patch.object(updates, "_fetch", fetch):
            return updates._check({}, data_dir=self.tmp)

    def test_a_first_failure_is_tried_again_soon(self):
        calls = []

        def offline(chan="stable"):
            calls.append(1)
            raise OSError("offline")
        self.assertFalse(self.check(offline)["available"])
        cache = json.loads((Path(self.tmp) / updates.CACHE).read_text())
        self.assertTrue(cache["failed"])
        newer = {"version": "999.0.0", "assets": []}
        got = self.check(lambda chan="stable": calls.append(2) or newer)    # within RETRY_S: not asked yet
        self.assertEqual(calls, [1])
        self.assertFalse(got["available"])
        cache["checked"] = time.time() - updates.RETRY_S - 1            # RETRY_S later: asked again, and found
        (Path(self.tmp) / updates.CACHE).write_text(json.dumps(cache))
        got = self.check(lambda chan="stable": calls.append(2) or newer)
        self.assertEqual(calls, [1, 2])
        self.assertTrue(got["available"])
        self.assertNotIn("failed", json.loads((Path(self.tmp) / updates.CACHE).read_text()))

    def test_a_known_answer_is_kept_through_a_failure(self):
        newer = {"version": "999.0.0", "assets": []}
        self.assertTrue(self.check(lambda chan="stable": newer)["available"])
        cache = json.loads((Path(self.tmp) / updates.CACHE).read_text())
        cache["checked"] = time.time() - updates.DAY - 1
        (Path(self.tmp) / updates.CACHE).write_text(json.dumps(cache))

        def offline(chan="stable"):
            raise OSError("offline")
        self.assertTrue(self.check(offline)["available"])                # what was known still shows


class WindowsSignature(unittest.TestCase):
    """The update's signature check on Windows: FORM.exe by name, and the path outside the script's text."""

    def test_form_exe_and_an_apostrophe_in_the_path(self):
        import subprocess
        from form import appupdate
        d = Path(tempfile.mkdtemp(prefix="form-o'brien-"))
        self.addCleanup(shutil.rmtree, d, True)
        for n in ("Aaa-helper.exe", "FORM.exe"):
            (d / n).write_bytes(b"MZ")
        seen = {}

        def run(argv, **kw):
            seen["argv"], seen["env"] = argv, kw.get("env") or {}
            return subprocess.CompletedProcess(argv, 0, "Valid\n", "")
        with mock.patch.object(appupdate.sys, "platform", "win32"), mock.patch.object(appupdate.subprocess, "run", run):
            sig = appupdate.signature(d)
        self.assertEqual(sig["valid"], True)
        self.assertEqual(seen["env"]["FU_SIGNED_FILE"], str(d / "FORM.exe"))
        self.assertNotIn(str(d), " ".join(seen["argv"]))                 # never in the script text


if __name__ == "__main__":
    unittest.main()
