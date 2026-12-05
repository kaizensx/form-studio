"""The export ladder's mesh steps (form/meshclose.py) on small meshes with the defects seen in real exports: a crack
between faces (T-junction), a face with no triangles, two walls touching along an edge, near-coincident vertices.
numpy only; the OCCT rungs are covered by tests/test_chat_failures.py and scripts/export_corpus.py."""
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))      # tests/machine.py

from form import mesh_audit, meshclose as mc  # noqa: E402

CUBE_P = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]], float) * 10
CUBE_F = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
                   [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])


class Topology(unittest.TestCase):
    def test_closed_cube(self):
        self.assertTrue(mc.closed(mc.topology(CUBE_P, CUBE_F)))

    def test_missing_face_is_filled_flat(self):
        P, F, info = mc.repair(CUBE_P, CUBE_F[2:], time.time() + 10)          # the bottom face got no triangles
        self.assertTrue(mc.closed(mc.topology(P, F)), mc.topology(P, F))
        self.assertEqual(info["holes_filled"], 1)
        self.assertAlmostEqual(info["fill_deviation_mm"], 0.0, places=9)     # the hole is flat: so is the fill
        self.assertGreater(mc._volume(P, F), 999.0)

    def test_t_junction_is_stitched(self):
        """The bottom face's edge 0-1 gets a midpoint the side face does not have: a crack, closed by splitting."""
        P = np.vstack([CUBE_P, [[5, 0, 0]]])
        F = CUBE_F.copy().tolist()
        F[0] = [0, 2, 8]
        F.append([8, 2, 1])
        F = np.array(F)
        self.assertFalse(mc.closed(mc.topology(P, F)))
        F2, n = mc.stitch(P, F, 1e-3)
        self.assertEqual(n, 1)
        self.assertTrue(mc.closed(mc.topology(P, F2)), mc.topology(P, F2))

    def test_walls_touching_along_an_edge_are_split_apart(self):
        P = np.vstack([CUBE_P, CUBE_P + [10, 10, 0]])                       # two cubes sharing the edge x=y=10
        F = np.vstack([CUBE_F, CUBE_F + 8])
        P, F = mc.weld(P[F])
        self.assertGreater(mc.topology(P, F)["nonmanifold"], 0)
        P2, F2, n = mc.split_touching(P, F)
        self.assertEqual(n, 2)
        self.assertTrue(mc.closed(mc.topology(*mc.weld(P2[F2]))))
        self.assertLessEqual(np.linalg.norm(P2[len(P):][:, None] - P[None], axis=2).min(axis=1).max(), mc.SPLIT_MM * 1.01)

    def test_cluster_merges_vertices_across_grid_cells(self):
        V = np.array([[[0.0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0.00049, 0, 0], [0, 1, 0], [0, 0, 1]]])
        _, F = mc.cluster(V, 1e-3)
        self.assertEqual(F[0][0], F[1][0])


class Sidecar(unittest.TestCase):
    def test_parts_are_audited_one_by_one(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        a, b = CUBE_P[CUBE_F], (CUBE_P + [10, 0, 0])[CUBE_F]                # two cubes sharing a face
        mc.write(d / "two.stl", [a, b])
        tris, _fmt, _sha = mesh_audit.read_stl(d / "two.stl")
        self.assertEqual(tris.parts, [12, 12])
        self.assertEqual(mesh_audit.audit(tris, expected_components=2)["status"], "PASS_LIMITED_SCREEN")
        self.assertIn("nonmanifold_edges", mesh_audit.audit(list(tris), expected_components=2)["failures"])
        mc.write(d / "two.stl", [np.concatenate([a, b])])                  # one piece: the sidecar goes
        self.assertFalse((d / "two.stl.parts.json").exists())


class GuardedMesher(unittest.TestCase):
    """The mesher in a child process (form/meshguard.py), as a shape with many faces is meshed."""

    def test_starting_the_child_is_not_the_meshers_time(self):
        """The time limit is for the mesher. Loading the kernel in the child took longer than a rung's limit on a
        Windows runner, so every rung "did not finish" and no STL was made: here the limit (1 s) is shorter than any
        start, and the box is meshed all the same."""
        try:
            from build123d import Box
        except Exception:                                   # pragma: no cover
            self.skipTest("needs build123d")
        from form import meshguard
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        meshguard.write_brep(Box(10, 20, 30), d / "box.brep")
        stats: dict = {}
        t = time.monotonic()
        res = meshguard.run(d / "box.brep", -1, 0.01, 0.1, False, 1.0, stats)
        took = time.monotonic() - t
        self.assertIsNotNone(res)
        V, missing = res[0]
        self.assertEqual((len(V), missing), (12, 0))
        self.assertGreater(stats["start_s"], 0.0)
        self.assertLessEqual(stats["start_s"], took)

    def test_the_budget_does_not_pay_for_the_start(self):
        try:
            from build123d import Box, Cylinder, Pos
        except Exception:                                   # pragma: no cover
            self.skipTest("needs build123d")
        from form import meshguard
        shape = Box(40, 40, 6)
        for i in range(4):
            for j in range(4):
                shape = shape - Pos(-15 + 10 * i, -15 + 10 * j, 0) * Cylinder(2, 6)
        self.assertGreater(len(shape.faces()), mc.GUARD_FACES // 4)
        real = meshguard.run

        def slow(*a, **k):                                  # a machine where the child takes 3 s longer to start
            time.sleep(3.0)
            r = real(*a, **k)
            if len(a) > 6 and isinstance(a[6], dict):
                a[6]["start_s"] = a[6].get("start_s", 0.0) + 3.0
            return r
        M = mc._Mesher(shape, guard=True)
        meshguard.run = slow
        try:
            t0 = time.time()
            out, rep = mc._close(M, shape, 0.01, 0.1, 4.0, t0, t0 + 4.0)     # a 4 s budget, less than one such start
        finally:
            meshguard.run = real
            M.close()
        self.assertTrue(rep["per_solid"][0]["closed"], rep)
        self.assertGreaterEqual(M.start_s, 3.0)


def _sleeve():
    """A 16-face flanged sleeve with six holes and a slot."""
    from build123d import Box, Cylinder, Pos, Rot
    p = Pos(0, 0, 15) * Cylinder(14, 30) + Pos(0, 0, 2) * Cylinder(24, 4)
    p -= Pos(0, 0, 15) * Cylinder(8, 40)
    for k in range(6):
        p -= Rot(0, 0, 60 * k) * Pos(19, 0, 2) * Cylinder(2, 8)
    return p - Pos(0, 14, 25) * Box(6, 8, 10)


class CopiesThatNeedRepair(unittest.TestCase):
    """Many copies of a part whose mesh always comes out one triangle short, so every copy climbs to the repaired
    rung. Each per-solid rung started a child process that read every copy again: 4 copies took 53 s and 48 copies
    145 s for a 35 s budget. Now a solid of few faces is meshed in this process, a big one's child reads that solid
    alone, and only the first child's start is outside the budget."""

    def _patched(self, start_s=0.0):
        from form import meshguard
        real_tri, real_run = mc._triangles, meshguard.run
        calls = {"child": 0, "here": 0}

        def tri(s):
            V, miss = real_tri(s)
            calls["here"] += 1
            return V[1:], miss                              # one triangle short, every time

        def run(*a, **k):
            calls["child"] += 1
            time.sleep(start_s)                             # a machine where a child starts that much slower
            r = real_run(*a, **k)
            if len(a) > 6 and isinstance(a[6], dict):
                a[6]["start_s"] = a[6].get("start_s", 0.0) + start_s
            return None if r is None else [(V[1:], m) for V, m in r]
        mc._triangles, meshguard.run = tri, run

        def undo():
            mc._triangles, meshguard.run = real_tri, real_run
        self.addCleanup(undo)
        return calls

    def _copies(self, n):
        try:
            from build123d import Compound, Pos, Rot
        except Exception:                                   # pragma: no cover
            self.skipTest("needs build123d")
        return Compound([Pos(60 * (i % 8), 60 * (i // 8), 0) * Rot(0, 0, 15 * i) * _sleeve() for i in range(n)])

    def test_cost_is_linear_in_the_copies(self):
        # the 35 s budget is the reference machine's (tests/machine.py): on a slower one (a Windows runner took 26 s
        # for 24 copies) the mesh rungs' share of a fixed 35 s ran out before the last copy, which then got fewer
        # tries, and the count below measured the clock rather than the work
        import machine
        budget = 35.0 * machine.speed()
        rows = {}
        for n in (6, 24):
            shape = self._copies(n)
            calls = self._patched()
            t = time.time()
            _out, rep = mc.close(shape, 0.01, 0.1, budget)
            rows[n] = (time.time() - t, dict(calls))
            self.assertTrue(rep["closed"], rep.get("why"))
            self.assertEqual({r["rung"] for r in rep["per_solid"]}, {"repaired"})
            self.assertEqual(calls["child"], 1, "the whole shape once in a child; each 16-face solid in this process")
        self.assertEqual(rows[24][1]["here"], 4 * rows[6][1]["here"], rows)
        self.assertLess(rows[24][0], budget, rows)

    def test_the_budget_holds_when_every_solid_goes_to_a_child(self):
        from build123d import Box
        from form import meshguard
        shape = self._copies(6)
        calls = self._patched(start_s=0.5)
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        meshguard.write_brep(Box(1, 1, 1), d / "box.brep")
        one: dict = {}
        meshguard.run(d / "box.brep", -1, 0.01, 0.1, False, 5.0, one)     # what one start takes here, now
        M = mc._Mesher(shape, guard=True)
        self.addCleanup(M.close)
        t0 = time.time()
        _out, rep = mc._close(M, shape, 0.01, 0.1, 4.0, t0, t0 + 4.0)
        took = time.time() - t0
        print(f"\nbudget 4 s, every solid in a child: {took:.1f} s (one start {one['start_s']:.1f} s, "
              f"{calls['child']} children)")
        # the budget, the first start (free), and what may run past the end: one rung already started (a start and
        # its limit, here 1 s at most) and the short margin of the repair of the solid it reached (budget / 3).
        # Before, every start was free: 23 s here, for 11 children.
        self.assertLess(took, 4.0 + 2 * one["start_s"] + 1.0 + 4.0 / 3 + 2.0, (took, one, calls))
        self.assertLessEqual(M.start_s, 2 * one["start_s"] + 1.0)
        self.assertIn("per_solid", rep)

if __name__ == "__main__":
    unittest.main()
