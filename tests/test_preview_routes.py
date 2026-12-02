"""The pictures the app's hover previews read (form/server.py): a revision's still is rendered once and kept, a map's
preview is drawn only from a map already computed (a hover never computes one), and a reference rebuild's progress
is read back from the pipeline's own reports."""
import shutil
import atexit
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from form import config
from form.studio import Studio

TMP = tempfile.mkdtemp(prefix="form-preview-")
atexit.register(shutil.rmtree, TMP, True)


class PreviewRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FORM_DATA"] = TMP
        cls.st = Studio(config.load())
        cls.pid = cls.st.create("Preview box", "storage_box")["id"]
        from form.server import make_handler
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.st))
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}/api/projects/{cls.pid}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.st.kernel.stop()

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=300) as r:
            return r.read(), r.headers["Content-Type"]

    def test_thumb_is_rendered_once_and_kept(self):
        png, kind = self.get("/thumb.png?rev=1")
        self.assertEqual(kind, "image/png")
        self.assertTrue(png.startswith(b"\x89PNG"))
        kept = list((self.st.dir(self.pid) / "artifacts" / "thumbs").glob("r01-*.png"))
        self.assertEqual(len(kept), 1)
        t0 = kept[0].stat().st_mtime_ns
        self.get("/thumb.png?rev=1")
        self.assertEqual(kept[0].stat().st_mtime_ns, t0, "the second hover reads the kept picture")
        hatched, _ = self.get("/thumb.png?rev=1&style=hatched&w=600")
        self.assertTrue(hatched.startswith(b"\x89PNG"))

    def test_map_preview_never_computes(self):
        adir = self.st.dir(self.pid) / "artifacts" / "analysis"
        before = sorted(adir.glob("thickness-*.json")) if adir.exists() else []
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.get("/analysis_preview.png?map=thickness")
        self.assertEqual(cm.exception.code, 404)
        after = sorted(adir.glob("thickness-*.json")) if adir.exists() else []
        self.assertEqual(before, after, "a hover does not run the map")
        # once the map is computed (the Bench's Run), the preview is drawn from it and kept
        from form import analysis
        analysis.run_map(self.st, self.st.load(self.pid), "thickness")
        png, _ = self.get("/analysis_preview.png?map=thickness")
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertEqual(len(list(adir.glob("thickness-*-preview*.png"))), 1)

    def test_recon_progress_is_empty_at_rest(self):
        body, _ = self.get("/recon_progress")
        self.assertEqual(json.loads(body), {"progress": None})


if __name__ == "__main__":
    unittest.main()
