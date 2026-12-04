"""Python types QML makes are let go of when QML destroys them (form/app/qmlfree.py, launch B8).

PySide 6.12 keeps one reference to every Python object QML creates and never gives it back. The test makes the app's
own geometry type from QML fifty times and destroys each: without free_on_destroy all fifty Python objects (and their
arrays) stay alive; with it none does. One made from Python is never touched. Skipped without PySide6 or Qt Quick 3D.
"""
import gc
import importlib.util
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

HAVE = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(HAVE, "PySide6 is not installed")
class QmlFree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtGui import QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        try:
            from form.app import geometry
        except ImportError as e:                         # no Qt Quick 3D in this PySide
            raise unittest.SkipTest(str(e))
        cls.G = geometry

    def _spin(self):
        from PySide6.QtCore import QCoreApplication, QEvent
        for _ in range(3):
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            self.app.processEvents()

    def _alive(self):
        gc.collect()
        return [o for o in gc.get_objects() if type(o) is self.G.MeshGeometry]

    def test_made_by_qml_and_destroyed_is_freed(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from form.app import qmlfree
        before = len(self._alive())
        start = qmlfree.stats()
        eng = QQmlEngine()
        c = QQmlComponent(eng)
        c.setData(b"import QtQuick3D; import FormNative; Node { Model { geometry: MeshGeometry {} } }", QUrl("file:///t.qml"))
        self.assertTrue(c.isReady(), [e.toString() for e in c.errors()])
        for _ in range(50):
            o = c.create()
            self.app.processEvents()                 # QML gives it its context (free_on_destroy looks then)
            o.deleteLater()
            del o
            self._spin()
        eng.collectGarbage()
        self._spin()
        left = [o for o in self._alive()][before:]
        now = qmlfree.stats()
        self.assertEqual(now["cleared"] - start["cleared"], 50, now)
        self.assertEqual(now["released"] - start["released"], 50, now)
        self.assertEqual(len(left), 0, f"{len(left)} MeshGeometry objects QML made are still alive")

    def test_made_from_python_is_left_alone(self):
        g = self.G.MeshGeometry()
        self._spin()
        g._pos = "x"
        self.assertEqual(g._pos, "x")              # its attributes are its own while it lives
        del g
        self._spin()


class TrimHeap(unittest.TestCase):
    def test_gives_freed_pages_back_where_the_allocator_can(self):
        from form.app import qmlfree
        how = qmlfree.trim_heap()                    # Main.qml calls it once a workspace is gone
        expect = {"linux": "malloc_trim", "darwin": "malloc_zone_pressure_relief", "win32": "_heapmin"}
        plat = "linux" if sys.platform.startswith("linux") else sys.platform
        if plat in expect and not (plat == "linux" and how == ""):     # musl has no malloc_trim: nothing to do
            self.assertEqual(how.split("+")[0], expect[plat])
        if plat == "win32":                                           # every serialised heap compacted, and read
            self.assertEqual(how, "_heapmin+HeapCompact")
            rep = qmlfree.heap_report()
            self.assertGreaterEqual(rep["heaps"], 1)
            self.assertGreater(rep["allocated_mb"], 0)
        else:
            self.assertEqual(qmlfree.heap_report(), {})
        blocks = [bytearray(64 * 1024) for _ in range(200)]           # memory still held stays intact
        del blocks[::2]
        qmlfree.trim_heap()
        self.assertTrue(all(len(b) == 64 * 1024 and b[-1] == 0 for b in blocks))


if __name__ == "__main__":
    unittest.main()
