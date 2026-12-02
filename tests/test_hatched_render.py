"""The hatched illustration style (form/render.py, docs/plans/2026-11-30-horizonx-ideas.md idea 33): faces are ink
on paper, denser where the light falls off, and the shaded style is unchanged."""
import base64
import io
import unittest

import numpy as np
from PIL import Image

from form import render


def _cube(size=20.0):
    v = np.array([[x, y, z] for x in (0, size) for y in (0, size) for z in (0, size)], dtype=np.float32)
    faces = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    t = np.array(faces, dtype=np.uint32)
    return {"mesh": [{"positions": base64.b64encode(v.tobytes()).decode(), "indices": base64.b64encode(t.tobytes()).decode(),
                      "feature": "box"}]}


class HatchedRender(unittest.TestCase):
    def test_hatched_is_ink_on_paper(self):
        png = render.render_png(_cube(), [{"id": "box", "label": "Box"}], "iso", size=(320, 240), overlay=False, style="hatched")
        im = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).reshape(-1, 3)
        colours = {tuple(c) for c in im[::7]}
        # paper, ink and the antialiased greys between them: never the feature palette
        for c in colours:
            self.assertLess(max(c) - min(c), 40, f"a hatched render has no hue: {c}")
        dark = (im.sum(axis=1) < 200).mean()
        self.assertGreater(dark, 0.02, "the faces carry hatching")

    def test_darker_faces_get_denser_hatching(self):
        light = np.array([1.0, 0.8, 0.6, 0.42] * 2500)
        rows = np.repeat(np.arange(100), 100)
        cols = np.tile(np.arange(100), 100)
        out = render.hatch(light, (rows, cols), ss=2)
        ink = (out.sum(axis=1) < 300)
        share = [ink[light == v].mean() for v in (1.0, 0.8, 0.6, 0.42)]
        self.assertEqual(share[0], 0.0, "full light is bare paper")
        self.assertTrue(all(a < b for a, b in zip(share, share[1:])), f"denser as the light falls: {share}")

    def test_unknown_style_refused(self):
        with self.assertRaises(ValueError):
            render.render_png(_cube(), [], "iso", size=(100, 80), style="sketchy")


if __name__ == "__main__":
    unittest.main()
