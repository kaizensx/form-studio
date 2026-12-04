"""craft.parts measures each pair of solids once (form/craft/assemble.py _PAIRS, _MESHES).

t10: a gearbox adds its 18 parts feature by feature, and each feature calls parts() with every part so far; every pair
was measured again by every later feature, so the last features took 60-70 s each and the whole build 213 s (and the
FreeCAD export, which builds it again, 537 s). A solid that passes through unchanged is the same TopoDS shape, so its
pairs are found again; a solid that was cut or moved is measured anew, and the answer is the same either way.
"""
import unittest
from unittest import mock

from build123d import Box, Pos

from form.craft import assemble


class PairsOnce(unittest.TestCase):
    def setUp(self):
        assemble._PAIRS.clear()
        assemble._MESHES.clear()

    def test_a_later_feature_measures_only_its_new_pairs(self):
        touch = [("a", "b"), ("a", "c"), ("b", "c")]
        a, b, c = Box(10, 10, 10), Pos(10.1, 0, 0) * Box(10, 10, 10), Pos(0, 10.1, 0) * Box(10, 10, 10)
        r1 = assemble.parts(touching=touch, a=a, b=b)
        first = dict(r1.part_gaps)
        with mock.patch.object(assemble, "_gap", wraps=assemble._gap) as g:
            r2 = assemble.parts(touching=touch, **assemble.named_parts(r1), c=c)
        self.assertEqual(g.call_count, 2, "a-b was measured by the first feature; only a-c and b-c are new")
        self.assertEqual(r2.part_gaps["a-b"], first["a-b"])
        self.assertAlmostEqual(r2.part_gaps["a-b"], 0.1, places=3)

        moved = Pos(0.05, 0, 0) * assemble.named_parts(r2)["b"]          # a feature that moves b: measured again
        with mock.patch.object(assemble, "_gap", wraps=assemble._gap) as g:
            r3 = assemble.parts(touching=touch, a=assemble.named_parts(r2)["a"], b=moved, c=assemble.named_parts(r2)["c"])
        self.assertEqual(g.call_count, 2, "the moved part's two pairs, not a-c")
        self.assertAlmostEqual(r3.part_gaps["a-b"], 0.15, places=3)

    def test_an_overlap_is_still_refused_from_the_memo(self):
        a, b = Box(10, 10, 10), Pos(9, 0, 0) * Box(10, 10, 10)
        for _ in range(2):
            with self.assertRaises(Exception) as cm:
                assemble.parts(a=a, b=b)
            self.assertIn("overlap", str(cm.exception))

    def test_the_stores_are_bounded(self):
        with mock.patch.object(assemble, "PAIRS_MAX", 3):
            for i in range(6):
                assemble._memo_put(assemble._PAIRS, ("k", i), (Box(1, 1, 1).wrapped,), i, assemble.PAIRS_MAX)
        self.assertEqual(len(assemble._PAIRS), 3)


if __name__ == "__main__":
    unittest.main()
