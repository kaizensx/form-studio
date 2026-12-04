"""The start window has drawn itself when start_window returns: on Windows a frameless window stays a black box until
its first paint, and the slow part of the start blocks the event loop right after (form/app/launch.py)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


try:
    import PySide6  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "the desktop app's Qt is not installed")
class StartWindow(unittest.TestCase):
    def test_drawn_before_it_returns(self):
        from PySide6.QtGui import QGuiApplication
        app = QGuiApplication.instance() or QGuiApplication([])
        if not isinstance(app, QGuiApplication) or not app.screens():   # a core-only app or no screen: no window here
            self.skipTest("no screen in this process")
        from form.app import launch
        icon = Path(launch.__file__).resolve().parent / "assets" / "icon-256.png"
        w = launch.start_window(icon)
        try:
            self.assertTrue(w.painted, "the start window must paint before the slow part of the start")
        finally:
            w.close()
        del app


if __name__ == "__main__":
    unittest.main()
