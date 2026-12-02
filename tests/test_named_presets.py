"""Named presets behind the app's detent sliders (form/studio.py EXPORT_PRESETS and LAYER_PRESETS): each stop is what
the engine really does, and the standard stop keeps every existing key."""
import unittest

from form import studio
from form.studio import EXPORT_PRESETS, LAYER_PRESETS, STL_TOL, stl_tol


class NamedPresets(unittest.TestCase):
    def test_export_presets_are_chord_tolerances(self):
        self.assertEqual(stl_tol({}), STL_TOL, "a design with no preset exports as before")
        self.assertEqual(stl_tol({"export_quality": "standard"}), STL_TOL)
        self.assertGreater(stl_tol({"export_quality": "draft"}), STL_TOL)
        self.assertLess(stl_tol({"export_quality": "fine"}), STL_TOL)
        self.assertEqual(stl_tol({"export_quality": "nonsense"}), STL_TOL)
        tols = [v["stl_tolerance_mm"] for v in EXPORT_PRESETS.values()]
        self.assertEqual(tols, sorted(tols, reverse=True), "coarse to fine, in order")

    def test_layer_override_is_written_into_the_process(self):
        st = studio.Studio.__new__(studio.Studio)
        s = {"available": True, "summary": {}, "presets": {"process": {"name": "0.20mm Standard", "sha": "x",
                                                                        "data": {"layer_height": "0.2", "wall_loops": "2"}}}}
        out = st._with_print_overrides(s, {"print_overrides": {"layer": LAYER_PRESETS["fine"]["layer_mm"]}})
        proc = out["presets"]["process"]
        self.assertEqual(proc["data"]["layer_height"], "0.12")
        self.assertNotEqual(proc["sha"], "x", "a new preset: the slice is redone")
        self.assertIn("0.12 mm layers", proc["name"])
        self.assertEqual(out["print_overrides"], {"layer": 0.12})


if __name__ == "__main__":
    unittest.main()
