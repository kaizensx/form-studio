"""Wave W: a theme from three colours, and the high-contrast theme (form/app/qml/Form/ThemeSeeds.js). The file is
plain JavaScript, run here in Qt's own engine; no window, no display. Every contrast is measured again here with the
WCAG formula written out in Python, so the test does not trust the code it checks."""
import json
import random
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "form" / "app" / "qml" / "Form" / "ThemeSeeds.js"
THEME = ROOT / "form" / "app" / "qml" / "Form" / "Theme.qml"

try:
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtQml import QJSEngine
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


def lum(h: str) -> float:
    h = h.lstrip("#")[-6:]
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a: str, b: str) -> float:
    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


@unittest.skipUnless(HAVE_QT, "PySide6 is not installed")
class Seeds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])
        cls.js = QJSEngine()
        src = "\n".join(line for line in SRC.read_text(encoding="utf-8").splitlines() if not line.startswith(".pragma"))
        r = cls.js.evaluate(src, str(SRC))
        assert not r.isError(), r.toString()

    def call(self, expr):
        r = self.js.evaluate("JSON.stringify(%s)" % expr)
        self.assertFalse(r.isError(), r.toString())
        return json.loads(r.toString())

    def assert_readable(self, t, label):
        panes = [t["plate"], t["plate1"], t["plate2"], t["plate3"]]
        for tok, need in (("ink", 7.0), ("ink2", 4.5), ("ink3", 3.0), ("datum", 4.5), ("pass", 4.5), ("amber", 4.5),
                          ("signal", 4.5)):
            worst = min(ratio(t[tok], p) for p in panes)
            self.assertGreaterEqual(worst + 1e-6, need, f"{label}: {tok} {t[tok]} reaches {worst:.2f}:1, needs {need}")
        self.assertGreaterEqual(ratio(t["datumInk"], t["datum"]) + 1e-6, 4.5, label)
        self.assertGreaterEqual(ratio(t["sendInk"], t["send"]) + 1e-6, 4.5, label)
        self.assertTrue(all(c["pass"] for c in t["checks"]), (label, [c for c in t["checks"] if not c["pass"]]))
        for k, v in t.items():
            if isinstance(v, str) and v.startswith("#"):
                self.assertRegex(v, r"^#([0-9a-f]{6}|[0-9a-f]{8})$", (label, k))

    def test_the_standard_theme_is_untouched(self):
        self.assertEqual(self.call('tokens("standard", {}, true)'), {})

    def test_every_preset_reads(self):
        for p in self.call("PRESETS"):
            t = self.call(f'fromSeeds({json.dumps(p)})')
            self.assert_readable(t, p["name"])
            self.assertEqual(t["dark"], lum(p["surface"]) < 0.18, p["name"])

    def test_any_three_colours_are_made_readable(self):
        rnd = random.Random(7)
        for i in range(60):
            seeds = {k: "#%06x" % rnd.randrange(0x1000000) for k in ("surface", "ink", "accent")}
            self.assert_readable(self.call(f"fromSeeds({json.dumps(seeds)})"), json.dumps(seeds))

    def test_a_low_contrast_choice_is_moved_only_as_far_as_needed(self):
        t = self.call('fromSeeds({surface: "#101114", ink: "#555555", accent: "#202a30"})')
        self.assertGreaterEqual(min(ratio(t["ink"], t[p]) for p in ("plate", "plate3")), 7.0 - 1e-6)
        # the accent stays its hue: brighter, not grey
        a = t["datum"].lstrip("#")
        r, g, b = (int(a[i:i + 2], 16) for i in (0, 2, 4))
        self.assertGreater(b, r)

    def test_high_contrast_in_both_appearances(self):
        for dark in (True, False):
            t = self.call(f"tokens('contrast', null, {str(dark).lower()})")
            self.assert_readable(t, f"contrast dark={dark}")
            self.assertTrue(t["solid"])
            self.assertGreaterEqual(min(ratio(t["ink"], t["plate"]), ratio(t["ink"], t["plate3"])), 15.0)

    def test_theme_reads_every_token_it_derives(self):
        """A token the seeds derive but Theme.qml never reads would be a silent no-op."""
        theme = THEME.read_text(encoding="utf-8")
        t = self.call('fromSeeds({surface: "#101114", ink: "#f2f1ee", accent: "#3ee6ff"})')
        for k in t:
            if k in ("checks", "dark", "solid", "surfaceMoved"):
                continue
            self.assertRegex(theme, r"_c\.%s\b" % re.escape(k), k)


if __name__ == "__main__":
    unittest.main()
