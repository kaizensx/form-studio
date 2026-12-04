"""A lithophane uses the whole thickness range it was asked for, its frame may stand flush with the picture's
thickest point, its panel can be given as an outside size, and what it reports is measured on the mesh's heights.

The head-to-head that found it: a 0.8 to 3.0 mm lithophane with a 3 mm frame came out 1.39 to 2.95 mm thick (the
picture's tones were averaged and blurred to a 0.7 mm grid and mapped from file black and white), its frame 3.4 mm
because the frame had to stand 0.4 mm proud, and the reply said 0.8 mm (the request, not the part)."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form import makers  # noqa: E402


def low_contrast(path: Path, w=400, h=300) -> Path:
    """A soft photo-like picture whose tones only span grey 60..200 (no true black or white)."""
    from PIL import Image
    y, x = np.mgrid[0:h, 0:w]
    g = 130 + 70 * np.sin(x / 23.0) * np.cos(y / 31.0)
    Image.fromarray(np.clip(g, 0, 255).astype(np.uint8), "L").save(path)
    return path


def module(src: str, tmp: Path):
    f = tmp / "litho_range.py"
    f.write_text(src, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("litho_range", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Range(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        src, cls.make = makers.source_for("lithophane", image=low_contrast(Path(cls.tmp.name) / "soft.png"))
        cls.mod = module(src, Path(cls.tmp.name))
        cls.D = cls.mod.Design()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def values(self, **kw):
        v = {p.key: p.default for p in self.D.params}
        v.update(kw)
        return self.D.validate(v)

    def heights(self, v):
        return np.asarray(self.D._grid(v)[5], dtype=float)

    def test_the_full_range_is_used(self):
        Z = self.heights(self.values(min_t=0.8, max_t=3.0))
        self.assertAlmostEqual(Z.min(), 0.8, places=6)
        self.assertAlmostEqual(Z.max(), 3.0, places=6)

    def test_levels_off_maps_file_black_and_white(self):
        Z = self.heights(self.values(min_t=0.8, max_t=3.0, levels=0))
        self.assertGreater(Z.min(), 0.9)                 # the picture has no white: never as thin as asked
        self.assertLess(Z.max(), 2.9)

    def test_the_grid_is_finer_than_a_nozzle(self):
        nx, ny, W, D, pitch, _ = self.D._grid(self.values(width=100))
        self.assertLessEqual(pitch, 0.4)

    def test_a_flush_frame_is_allowed_and_is_the_default(self):
        v = self.values(min_t=0.8, max_t=3.0, frame=3)
        self.assertEqual(self.D.constraints(v), [])
        self.assertEqual(self.D.frame_top(v), 3.0)
        bad = {**v, "frame_t": 2.5}
        self.assertTrue(self.D.constraints(bad))

    def test_the_whole_body_stays_within_the_maximum(self):
        v = self.values(min_t=0.8, max_t=3.0, frame=3, outer_w=70, outer_h=100)
        T3 = self.D._body(v, True)._form_facets
        P = T3.reshape(-1, 3)
        self.assertAlmostEqual(float(P[:, 2].max()), 3.0, places=6)
        self.assertAlmostEqual(float(np.ptp(P[:, 0])), 70.0, places=6)
        self.assertAlmostEqual(float(np.ptp(P[:, 1])), 100.0, places=6)

    def test_gamma_bends_the_curve_without_changing_the_ends(self):
        a = self.heights(self.values(gamma=1.0))
        b = self.heights(self.values(gamma=2.0))
        self.assertAlmostEqual(a.min(), b.min(), places=6)
        self.assertAlmostEqual(a.max(), b.max(), places=6)
        self.assertGreater(b.mean(), a.mean())           # lithophane: darker tones (squared) are thicker

    def test_the_report_is_measured(self):
        v = self.values(min_t=0.8, max_t=3.0, frame=3, outer_w=70, outer_h=100)
        m = makers.litho_measured(self.make, v)
        Z = self.heights(v)
        self.assertEqual(m["thinnest_mm"], round(float(Z.min()), 3))
        self.assertEqual(m["thickest_mm"], round(float(Z.max()), 3))
        self.assertEqual(m["panel_mm"], [70.0, 100.0])
        self.assertEqual(m["frame_thickness_mm"], 3.0)
        d = {r["key"]: r["value"] for r in self.D.derived(v)}
        self.assertEqual(d["thinnest_built"], m["thinnest_mm"])
        self.assertGreaterEqual(d["range_used"], 99.9)


if __name__ == "__main__":
    unittest.main()
