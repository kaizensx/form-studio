"""Wave R: competing reconstructions side by side (form/recon/compare.py). The ranking, the common colouring of the
deviation maps, a failed route kept as a row, the cache; then two routes run for real through the kernel on a known
part (an exact solid and fitted surfaces), measured against the mesh."""
import shutil
import base64
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from form.recon import compare, verify  # noqa: E402


def tetra(dev_max: float):
    P = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], float)
    T = np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]], np.uint32)
    dev = np.array([0.0, dev_max / 3, dev_max / 2, dev_max])
    return P, T, dev


class FakeStudio:
    """A Studio whose kernel answers `reconstruct` with a report and a deviation map written as the pipeline writes them."""

    def __init__(self, root, results):
        self.root, self.results, self.calls = Path(root), results, []

    def _k(self, op, timeout=None, **kw):
        self.calls.append(kw)
        r = self.results[(kw["layer"], round(kw["tolerance"], 6))]
        if isinstance(r, Exception):
            raise r
        out = Path(kw["out_dir"])
        P, T, dev = tetra(r["h"])
        (out / "part_deviation.json").write_text(json.dumps(verify.deviation_map(P, T, dev, kw["tolerance"])), encoding="utf-8")
        res = {"layer": r["layer"], "step": "part.step", "hausdorff_mm": r["h"], "parametric_area_pct": r["analytic"],
               "freeform_area_pct": 0.0, "frozen_area_pct": 100.0 - r["analytic"], "driven_by_params_pct": r["params"],
               "recipe_verified": r["params"] > 0, "volume_delta_pct": 0.01, "deviation_map": "part_deviation.json"}
        return {"result": res, "layer_achieved": r["layer"], "layer_requested": kw["layer"], "tolerance_mm": kw["tolerance"],
                "layers": {"1": {"skipped": "Layer 1 was stopped after 12 s (the time budget); Layer 0 is the result."}}}


class Ranking(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-rc-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.mesh = self.tmp / "m.stl"
        self.mesh.write_bytes(b"solid x\nendsolid x\n")

    def test_the_side_by_side_ranks_by_the_rule_and_colours_on_one_scale(self):
        st = FakeStudio(self.tmp, {
            (0, 0.02): {"layer": 0, "h": 0.0, "analytic": 0.0, "params": 0.0},
            (1, 0.02): {"layer": 1, "h": 0.004, "analytic": 100.0, "params": 0.0},
            (2, 0.02): {"layer": 0, "h": 0.0, "analytic": 0.0, "params": 0.0},
            (2, 0.04): {"layer": 2, "h": 0.03, "analytic": 100.0, "params": 80.0},
        })
        r = compare.compare(st, self.mesh, 0.02, budget_s=30, out_dir=self.tmp / "cmp")
        by = {c["id"]: c for c in r["candidates"]}
        self.assertEqual(r["best"], "surfaces")                 # within, no Params anywhere: analytic faces win over facets
        self.assertEqual(r["ranking"][-1], "loose")             # 80 % Params, but 0.03 mm is over the 0.02 asked
        self.assertFalse(by["loose"]["within_tolerance"])
        self.assertIn("Layer 1 was stopped", by["features"]["note"])   # the full route stopped short says why
        # the loose route's map is coloured against 0.02 mm, not its own 0.04: its worst corner is red
        d = json.loads(Path(by["loose"]["deviation"]["map"]).read_text(encoding="utf-8"))
        cols = np.frombuffer(base64.b64decode(d["colors"]), np.uint8).reshape(-1, 4)
        self.assertEqual(d["tolerance_mm"], 0.02)
        self.assertGreater(by["loose"]["deviation"]["over_tolerance_pct"], 0)
        self.assertGreater(len({tuple(c[:3]) for c in cols}), 1)
        self.assertTrue(Path(r["sheet"]).is_file() and all(Path(c["image"]).is_file() for c in r["candidates"]))
        self.assertEqual([c["tolerance"] for c in st.calls], [0.02, 0.02, 0.02, 0.04])
        n = len(st.calls)
        again = compare.compare(st, self.mesh, 0.02, budget_s=30, out_dir=self.tmp / "cmp")
        self.assertEqual(len(st.calls), n)                      # cached by the mesh, tolerance, routes and budget
        self.assertEqual(again["best"], "surfaces")

    def test_a_failed_route_is_a_row_that_says_so(self):
        st = FakeStudio(self.tmp, {(0, 0.02): RuntimeError("the kernel stopped"),
                                   (1, 0.02): {"layer": 1, "h": 0.01, "analytic": 90.0, "params": 0.0}})
        r = compare.compare(st, self.mesh, 0.02, routes=["exact", "surfaces"], budget_s=30, out_dir=self.tmp / "c2")
        by = {c["id"]: c for c in r["candidates"]}
        self.assertFalse(by["exact"]["ok"])
        self.assertIn("the kernel stopped", by["exact"]["error"])
        self.assertEqual(r["best"], "surfaces")

    def test_unknown_routes_are_refused(self):
        with self.assertRaises(compare.CompareError):
            compare.compare(FakeStudio(self.tmp, {}), self.mesh, routes=["magic"], out_dir=self.tmp / "c3")


try:
    import build123d  # noqa: F401
    HAVE_KERNEL = True
except ImportError:
    HAVE_KERNEL = False


@unittest.skipUnless(HAVE_KERNEL, "the CAD kernel is not installed")
class ThroughTheKernel(unittest.TestCase):
    def test_exact_and_surfaces_on_a_box_with_holes(self):
        import recon_fixtures as fx

        from form import config
        from form.studio import Studio
        tmp = Path(tempfile.mkdtemp(prefix="form-rc-k-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        old = {k: os.environ.get(k) for k in ("FORM_DATA", "FORM_CONFIG")}
        os.environ.update(FORM_DATA=str(tmp / "data"), FORM_CONFIG=str(tmp / "s.toml"))
        try:
            stl, _s, _f = fx.export("box_with_holes", tmp)
            r = compare.compare(Studio(config.load()), stl, 0.02, routes=["exact", "surfaces"], budget_s=60)
        finally:
            for k, v in old.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        by = {c["id"]: c for c in r["candidates"]}
        self.assertTrue(by["exact"]["ok"] and by["surfaces"]["ok"], r)
        self.assertLessEqual(by["exact"]["hausdorff_mm"], 0.02)
        self.assertEqual(by["exact"]["frozen_area_pct"], 100.0)
        self.assertEqual(by["surfaces"]["layer"], 1)
        self.assertGreater(by["surfaces"]["parametric_area_pct"], 90.0)
        self.assertEqual(r["best"], "surfaces")
        print(f"\nRECON-COMPARE {json.dumps({c['id']: [c['hausdorff_mm'], c['parametric_area_pct'], c['seconds']] for c in r['candidates']})}")


if __name__ == "__main__":
    unittest.main()
