import unittest

from form.strict import strict_choice, strict_keys, strict_positive
from form.studio import StudioError


class Strict(unittest.TestCase):
    def test_unknown_key_is_refused_and_named(self):
        with self.assertRaises(StudioError) as c:
            strict_keys({"typ": "roller"}, {"type", "faces"}, "fixtures[0]")
        self.assertIn("'typ'", str(c.exception))
        self.assertIn("did you mean 'type'", str(c.exception))

    def test_known_and_required(self):
        self.assertEqual(strict_keys({"type": "fixed"}, {"type", "faces"}, "f"), {"type": "fixed"})
        with self.assertRaises(StudioError):
            strict_keys({"faces": []}, {"type", "faces"}, "f", required=("type",))

    def test_choice_and_positive(self):
        self.assertEqual(strict_choice("top", ("top", "bottom"), "zero"), "top")
        with self.assertRaises(StudioError):
            strict_choice("part_top", ("top", "bottom"), "zero")
        self.assertEqual(strict_positive("0.8", "w"), 0.8)
        for bad in (-1, 0, "x", float("nan")):
            with self.assertRaises(StudioError):
                strict_positive(bad, "w")
        self.assertEqual(strict_positive(0, "w", allow_zero=True), 0.0)


if __name__ == "__main__":
    unittest.main()
