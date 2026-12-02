"""The strength study's second opinion (form/fea/ccx.py): the deck, the result file and the comparison. The parts that
need the solver libraries and the independent solver (`ccx`) are skipped when either is missing; nothing here pretends
it ran."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form.fea import ccx  # noqa: E402

FRD = """    1C
    1UTEST
 -4  DISP        4    1
 -5  D1          1    2    1    0
 -5  D2          1    2    2    0
 -5  D3          1    2    3    0
 -5  ALL         1    2    0    0    1ALL
 -1         1 1.00000E-03-2.00000E-03 0.00000E+00
 -1         2-5.00000E-01 2.50000E-01 1.25000E-01
 -3
 -4  STRESS      6    1
 -1         1 1.00000E+02 0.00000E+00 0.00000E+00 0.00000E+00 0.00000E+00 0.00000E+00
 -1         2 0.00000E+00 0.00000E+00 0.00000E+00 5.00000E+01 0.00000E+00 0.00000E+00
 -3
 9999
"""


def engine_python():
    """The solver libraries' Python, only when it is named for this run (FORM_FEA_PYTHON) or is this one."""
    env = os.environ.get("FORM_FEA_PYTHON")
    if env and Path(env).exists():
        return env
    try:
        import netgen  # noqa: F401
        import pyamg  # noqa: F401
        import skfem  # noqa: F401
        return sys.executable
    except ImportError:
        return None


class Pure(unittest.TestCase):
    def test_the_result_file_is_read_by_its_columns(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "r.frd"
            f.write_text(FRD, encoding="utf-8")
            r = ccx.parse_frd(f)
        self.assertEqual(r["U"][1], [1e-3, -2e-3, 0.0])            # values that touch (no space between) still split
        self.assertEqual(r["U"][2], [-0.5, 0.25, 0.125])
        self.assertEqual(r["S"][2][3], 50.0)

    def test_von_mises_of_tension_and_shear(self):
        import numpy as np
        vm = ccx._von_mises(np.array([[100, 0, 0, 0, 0, 0], [0, 0, 0, 50, 0, 0]], float))
        self.assertAlmostEqual(vm[0], 100.0)
        self.assertAlmostEqual(vm[1], 50.0 * 3 ** 0.5)

    def test_two_held_directions_become_equations_on_different_freedoms(self):
        import numpy as np
        A, piv = ccx._rref([np.array([0.6, 0.8, 0.0]), np.array([0.0, 0.6, 0.8])])
        self.assertEqual(len(set(piv)), 2)
        for row, p in zip(A, piv):
            self.assertAlmostEqual(row[p], 1.0)

    def test_switched_off_or_missing_says_so(self):
        old = os.environ.get("FORM_CCX")
        os.environ["FORM_CCX"] = "none"
        try:
            self.assertIsNone(ccx.find())
        finally:
            if old is None:
                os.environ.pop("FORM_CCX")
            else:
                os.environ["FORM_CCX"] = old
        r = ccx.cross_check(None, [], [], None, [], None)
        self.assertFalse(r["ran"])
        self.assertIn("nothing was compared", r["why"])
        self.assertEqual(ccx.summary(r), r["why"])


@unittest.skipUnless(engine_python(), "the strength engine's libraries are not installed (set FORM_FEA_PYTHON)")
@unittest.skipUnless(ccx.find(), "no independent solver (ccx) is installed")
class AgainstTheSecondSolver(unittest.TestCase):
    def test_a_cantilever_and_a_plate_on_rollers_agree(self):
        code = ("import json\nfrom form.fea import verify, core, mesh, ccx\nout = {}\n"
                "for cid in ('cantilever', 'plate_with_hole'):\n"
                "    shape, spec, check = verify.CASES[cid]()\n"
                "    spec['cross_check'] = {'ccx': ccx.find()}\n"
                "    res, _ = core.run(mesh.from_shape(shape), spec)\n"
                "    out[cid] = res['cross_check']\n"
                "print(json.dumps(out))\n")
        r = subprocess.run([engine_python(), "-c", code], capture_output=True, text=True, encoding="utf-8", timeout=600,
                           env=dict(os.environ, PYTHONPATH=str(ROOT)), cwd=str(ROOT))
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = json.loads(r.stdout.strip().splitlines()[-1])
        for cid, cc in out.items():
            self.assertTrue(cc["ran"], (cid, cc))
            self.assertTrue(cc["agrees"], (cid, cc))
            self.assertLess(cc["displacement_field_difference"], ccx.DISP_TOL)
        self.assertGreater(out["plate_with_hole"]["mesh"]["equations"], 0)       # rollers became equations
        self.assertEqual(out["cantilever"]["mesh"]["equations"], 0)
        print(f"\nCROSSCHECK {json.dumps({k: [v['max_displacement_mm']['difference'], (v.get('peak_von_mises_MPa') or {}).get('difference')] for k, v in out.items()})}")


if __name__ == "__main__":
    unittest.main()
