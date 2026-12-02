"""A release an agent asked for waits on a person (form/studio.py request_release): the approval state says so for
the head revision, and stops saying so once the head moves on (the app's waiting ring follows it)."""
import shutil
import atexit
import os
import tempfile
import unittest

from form import config
from form.studio import Studio

TMP = tempfile.mkdtemp(prefix="form-release-request-")
atexit.register(shutil.rmtree, TMP, True)


class ReleaseRequest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = TMP
        cls.st = Studio(config.load())
        cls.pid = cls.st.create("Request box", "storage_box")["id"]

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_request_marks_the_head_until_it_moves(self):
        st = self.st
        p = st.load(self.pid)
        self.assertNotIn("requested", st.approval_state(p))
        req = st.request_release(p)
        self.assertEqual(req["rev"], p["head"])
        self.assertEqual(st.approval_state(st.load(self.pid))["requested"]["rev"], p["head"])
        spec = [x for x in st.recipe(p).params if x.key == "wall"][0]
        st.commit(st.load(self.pid), {"wall": spec.default + 0.4}, note="thicker")
        self.assertNotIn("requested", st.approval_state(st.load(self.pid)), "a new head is not what was asked for")


if __name__ == "__main__":
    unittest.main()
