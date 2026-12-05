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
        if plat == "win32":         # every serialised heap compacted, the LFH's free pages decommitted, and read
            self.assertEqual(how, "_heapmin+HeapCompact+HeapOptimizeResources")
            rep = qmlfree.heap_report()
            self.assertGreaterEqual(rep["heaps"], 1)
            self.assertGreater(rep["allocated_mb"], 0)
            self.assertGreaterEqual(rep["optimized"], 1)
            self.assertLessEqual(rep["committed_other_mb"], rep["committed_mb"])
        elif plat == "darwin":      # the malloc zones' bytes in use and what they hold from the system
            rep = qmlfree.heap_report()
            self.assertGreater(rep["allocated_mb"], 0)
            # the zones' two sums are not ordered: some zones count what they hand out beyond what they report as
            # taken from the system (macOS runner, 12-05: 296.7 MB in use, 235.0 MB allocated)
            self.assertGreater(rep["committed_mb"], 0)
        else:
            self.assertEqual(qmlfree.heap_report(), {})
        blocks = [bytearray(64 * 1024) for _ in range(200)]           # memory still held stays intact
        del blocks[::2]
        qmlfree.trim_heap()
        self.assertTrue(all(len(b) == 64 * 1024 and b[-1] == 0 for b in blocks))


    def test_reading_and_trimming_leave_no_types_behind(self):
        """heap_report and trim_heap run once a cycle (workspace_freed); each call declared its structure again, and
        ctypes keeps every type it makes: 3 types and 27 Python objects a cycle on Windows (12-04)."""
        import ctypes
        from form.app import qmlfree

        def types():
            gc.collect()
            return sum(1 for o in gc.get_objects() if isinstance(o, type) and issubclass(o, (ctypes.Structure, ctypes._Pointer)))
        qmlfree.heap_report()
        qmlfree.trim_heap()
        before = types()
        for _ in range(5):
            qmlfree.heap_report()
            qmlfree.trim_heap()
        self.assertEqual(types(), before)

    def test_windows_trim_decommits_the_low_fragmentation_heaps(self):
        """On Windows trim_heap also asks HeapSetInformation(NULL, HeapOptimizeResources) to decommit what the
        low-fragmentation heaps keep (HeapCompact leaves their free subsegments committed): driven here through a
        stand-in kernel32 so the call and its arguments are checked on every system."""
        import ctypes
        from unittest import mock
        from form.app import qmlfree
        calls = []

        class K32:
            def GetProcessHeaps(self, n, buf):
                if buf is not None:
                    buf[0], buf[1] = 11, 22
                return 2

            def GetProcessHeap(self):
                return 11

            def HeapQueryInformation(self, h, cls, out, size, ret):
                ctypes.cast(out, ctypes.POINTER(ctypes.c_ulong))[0] = 0          # neither is LFH: only 11 compacted
                return 1

            def HeapCompact(self, h, flags):
                calls.append(("compact", h))
                return 0

            def HeapSetInformation(self, h, cls, info, size):
                got = ctypes.cast(info, ctypes.POINTER(qmlfree._HeapOptimize))[0]
                calls.append(("set", h, cls, got.version, got.flags, size))
                return 1

        class Crt:
            def _heapmin(self):
                calls.append(("heapmin",))
        with mock.patch.object(qmlfree.sys, "platform", "win32"), mock.patch.object(qmlfree, "_K32", [K32()]), \
                mock.patch.object(qmlfree.ctypes, "CDLL", lambda name: Crt()):
            how = qmlfree.trim_heap()
        self.assertEqual(how, "_heapmin+HeapCompact+HeapOptimizeResources")
        self.assertEqual(calls, [("heapmin",), ("compact", 11), ("set", None, 3, 1, 0, 8)])


class NoStructureTypePerCall(unittest.TestCase):
    def test_ctypes_structures_are_declared_once(self):
        """A ctypes Structure or Union declared inside a function is a new type each call, and ctypes keeps every one
        (its pointer-type cache holds the type for good): the class of leak heap_report had. They are declared at
        module level everywhere in the app, its journeys and scripts."""
        import ast
        found = []
        for top in ("form", "tests/journeys", "scripts"):
            for f in sorted((ROOT / top).rglob("*.py")):
                try:
                    tree = ast.parse(f.read_text(encoding="utf-8"))
                except (SyntaxError, UnicodeDecodeError):
                    continue
                for fn in ast.walk(tree):
                    if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    for c in ast.walk(fn):
                        if isinstance(c, ast.ClassDef) and any(
                                ast.unparse(b).split(".")[-1] in ("Structure", "Union", "BigEndianStructure",
                                                                  "LittleEndianStructure") for b in c.bases):
                            found.append(f"{f.relative_to(ROOT)}:{c.lineno} {c.name} in {fn.name}()")
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
