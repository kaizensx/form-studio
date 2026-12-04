"""The lithophane is a mesh body read by its own triangles: built and edited in seconds, the picture's grey levels
mapped to the same thicknesses at every sample.

A 140 x 105 sample lithophane is 62,780 planar triangle faces. Its build used OCCT's validity check on each stage,
its volume integration four times and a face-by-face surface test to tell the frame from the picture: about 20 s, a
minute on a slower machine, for every edit. The kernel now reads a mesh body's facets from the triangles it was made
from (checked on a sample of its faces), attributes them by the triangles each stage had, and takes volume, area and
centre of mass from them; the template declares mesh = True (no STEP, no B-rep check)."""
import importlib.util
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from form import makers  # noqa: E402
from test_makers import picture  # noqa: E402


def _module(src: str, tmp: Path):
    f = tmp / "litho_design.py"
    f.write_text(src, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("litho_design", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PixelToThickness(unittest.TestCase):
    """The template on its own (no studio): every sample's height is its grey level's thickness."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        src, made = makers.source_for("lithophane", image=picture(Path(cls.tmp.name) / "rings.png"))
        cls.mod = _module(src, Path(cls.tmp.name))
        cls.D = cls.mod.Design()
        # levels off: the file's black and white are the thickest and thinnest (test_lithophane_range covers levels)
        cls.v = cls.D.validate({**{p.key: p.default for p in cls.D.params}, "levels": 0})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_a_mesh_design(self):
        self.assertTrue(getattr(self.D, "mesh", False))

    def test_every_sample_stands_at_its_grey_levels_thickness(self):
        nx, ny, W, D, pitch, z = self.D._grid(self.v)
        nx_, ny_, data = makers.decode_grid(self.mod.MAKE)
        self.assertEqual((nx, ny), (nx_, ny_))
        body = self.D._body(self.v, False)
        T3 = body._form_facets
        top = T3.reshape(-1, 3)
        top = top[top[:, 2] > 1e-9]
        got = {(round(x, 6), round(y, 6)): h for x, y, h in top.tolist()}
        lo, hi = self.v["min_t"], self.v["max_t"]
        worst = 0.0
        for j in range(ny):
            for i in range(nx):
                x, y = -W / 2 + i * pitch, D / 2 - j * pitch
                want = lo + (hi - lo) * (1 - data[j * nx + i] / 255.0)        # a lithophane: dark is thick
                worst = max(worst, abs(got[(round(x, 6), round(y, 6))] - want))
        self.assertLess(worst, 1e-9)
        self.assertAlmostEqual(z[0][0], lo + (hi - lo) * (1 - data[0] / 255.0))

    def test_the_solid_is_closed_outward_and_its_volume_is_its_triangles(self):
        body = self.D._body(self.v, True)
        T3 = body._form_facets
        vol = float(np.einsum("ij,ij->i", T3[:, 0], np.cross(T3[:, 1], T3[:, 2])).sum() / 6)
        self.assertGreater(vol, 0)
        self.assertAlmostEqual(body.volume, vol, delta=1e-6 * vol)            # OCCT agrees: outward, closed
        self.assertEqual(len(body.faces()), len(T3))


class OnTheKernel(unittest.TestCase):
    """Through the studio and its kernel workers: a lithophane is made and edited in seconds, and its frame is still
    the frame."""

    @classmethod
    def setUpClass(cls):
        from test_studio import make_studio
        cls.tmp = tempfile.TemporaryDirectory()
        cls.st = make_studio(Path(cls.tmp.name))
        r = makers.make(cls.st, "lithophane", purpose="print", image=picture(Path(cls.tmp.name) / "rings.png"))
        cls.pid = r["project"]

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.shutdown()
        cls.tmp.cleanup()

    def test_an_edit_builds_in_seconds_and_the_frame_is_its_own_feature(self):
        st = self.st
        p = st.commit(st.load(self.pid), {"max_t": 3.2})
        t = time.time()
        job = st.run_sync(self.pid, ["geometry"])
        took = time.time() - t
        self.assertEqual(job["state"], "done", job)
        p = st.load(self.pid)
        s = st.head_summary(p)
        print(f"LITHO-EDIT {took:.1f} s, {s['faces']} faces")
        self.assertGreater(s["faces"], 200_000)          # a 300-sample grid (0.33 mm on a 100 mm panel)
        self.assertLess(took, 45.0, "an edit of a lithophane took over 45 s")
        v = st.view(p)
        feats = {m["feature"] for m in v["mesh"]}
        self.assertEqual({"surface", "frame"} & feats, {"surface", "frame"})
        self.assertGreater(s["volume_mm3"], 0)


if __name__ == "__main__":
    unittest.main()
