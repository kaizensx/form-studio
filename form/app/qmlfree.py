"""Python types that QML makes (@QmlElement) are let go of when QML destroys them.

PySide 6.12 keeps one reference to the Python object of every instance QML creates (createInto in the QML type
registration) and never gives it back: when QML destroys the C++ object, its Python side stays, with everything it
holds. A workspace made about 220 geometry objects (each with its vertex arrays, decoded numpy copies and a cached
signal instance per Qt signal), and every trip into a design and back left all of them behind: about 2 MB a cycle
(launch B8, tests/journeys/workspace_freed.py).

`free_on_destroy(self)` in the type's __init__ answers the C++ object's `destroyed`:

- at once, the object's own attributes are dropped (the arrays, the cached signal instances): that is the memory;
- a moment later, the empty Python object itself is released, but only for an object QML made (it had a QML
  context once it was built; one made from Python is never touched), and only when nothing but that one stray
  reference still holds it and its C++ object is gone. A PySide that no longer keeps the stray reference has freed it already
  (the weak reference is empty), and an object something else still holds is left alone, so this is never a double
  release.
"""
from __future__ import annotations

import ctypes
import sys
import weakref

_STATS = {"cleared": 0, "released": 0}


def stats() -> dict:
    """How many Python objects QML let go of were cleared and released (for the workspace_freed journey)."""
    return dict(_STATS)


def _release(ref) -> None:
    try:
        import shiboken6
        obj = ref()
        if obj is None or shiboken6.isValid(obj):
            return
        # the references now: `obj` here, getrefcount's argument, and the one PySide kept (3). Anything more is a
        # holder that still wants it: leave it to that holder.
        if sys.getrefcount(obj) != 3:
            return
        ctypes.pythonapi.Py_DecRef(ctypes.py_object(obj))
        _STATS["released"] += 1
        del obj
    except Exception:                       # noqa: BLE001 - freeing is best effort; it must never break the app
        pass


def free_on_destroy(obj) -> None:
    """Call from the __init__ of a Python type QML creates (see the module's note)."""
    from PySide6.QtCore import QCoreApplication, QTimer
    attrs = obj.__dict__
    try:
        ref = weakref.ref(obj)
    except TypeError:
        ref = None
    made_by_qml = [False]

    def look():                             # QML gives what it made its context right after making it
        o = ref() if ref is not None else None
        if o is not None:
            try:
                import shiboken6
                from PySide6.QtQml import QQmlEngine
                made_by_qml[0] = shiboken6.isValid(o) and QQmlEngine.contextForObject(o) is not None
            except Exception:               # noqa: BLE001
                pass

    def gone(*_):
        attrs.clear()
        _STATS["cleared"] += 1
        if made_by_qml[0]:
            QTimer.singleShot(0, lambda: _release(ref))
    obj.destroyed.connect(gone)
    if ref is not None and QCoreApplication.instance() is not None:
        QTimer.singleShot(0, look)


def trim_heap() -> str:
    """Give the pages the C allocator holds free back to the system; returns how ("" when it cannot here).

    Called once a workspace is gone (Main.qml). What a design's 3D view and its QML used is freed then, but glibc
    keeps freed pages in its arenas: on Linux the heap in use stayed level over 14 trips into a design and back while
    the arenas' free space grew from 229 to 303 MB, and resident memory with it (launch B8). macOS and Windows have
    the same kind of call for their own allocators; on Windows every serialised heap of the process is compacted too
    (_compact_heaps), not only the C runtime's.
    """
    try:
        if sys.platform.startswith("linux"):
            ctypes.CDLL("libc.so.6").malloc_trim(0)
            return "malloc_trim"
        if sys.platform == "darwin":
            libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
            libc.malloc_zone_pressure_relief.restype = ctypes.c_size_t
            libc.malloc_zone_pressure_relief(None, ctypes.c_size_t(0))
            return "malloc_zone_pressure_relief"
        if sys.platform == "win32":
            ctypes.CDLL("ucrtbase")._heapmin()          # the C runtime's heap (the process heap since VS 2015)
            n = _compact_heaps()
            _STATS["heaps_compacted"] = _STATS.get("heaps_compacted", 0) + n
            return "_heapmin+HeapCompact" if n else "_heapmin"
    except (OSError, AttributeError):       # another C library (musl), or no such call: nothing to give back
        pass
    return ""


def _win_heaps() -> list:
    """Windows: the handles of every heap in this process (the C runtime's, Qt's and the graphics driver's own)."""
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetProcessHeaps.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    k32.GetProcessHeaps.restype = wintypes.DWORD
    n = k32.GetProcessHeaps(0, None)
    buf = (wintypes.HANDLE * max(1, n + 8))()
    got = k32.GetProcessHeaps(len(buf), buf)
    return [buf[i] for i in range(min(got, len(buf)))]


def _compact_heaps() -> int:
    """Windows: coalesce the free blocks of this process's other heaps and decommit what is free (HeapCompact), the
    counterpart of glibc's malloc_trim for heaps the C runtime does not own. Direct3D on WARP (the CPU device of the
    Windows runners and of PCs without a GPU) and Qt's renderer allocate from heaps of their own, and _heapmin reaches
    only the C runtime's. Only heaps with the low-fragmentation front end are compacted: those always take the heap's
    own lock (a heap made with HEAP_NO_SERIALIZE cannot have it), so compacting one never races the thread that owns it.
    Returns how many were compacted."""
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.HeapQueryInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t,
                                         ctypes.POINTER(ctypes.c_size_t)]
    k32.HeapQueryInformation.restype = wintypes.BOOL
    k32.HeapCompact.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k32.HeapCompact.restype = ctypes.c_size_t
    k32.GetProcessHeap.restype = wintypes.HANDLE
    process = k32.GetProcessHeap()
    n = 0
    for h in _win_heaps():
        mode = ctypes.c_ulong(0)
        if not k32.HeapQueryInformation(h, 0, ctypes.byref(mode), ctypes.sizeof(mode), None):   # HeapCompatibilityInformation
            continue
        if h == process or mode.value == 2:                                                   # 2: low-fragmentation heap
            k32.HeapCompact(h, 0)
            n += 1
    return n


def heap_report() -> dict:
    """Windows: what the heaps of this process hold, in MB (HeapSummary: allocated, the bytes in use; committed, what
    they keep from the system), with how many heaps there are; {} elsewhere or when the system cannot say. The
    workspace_freed journey writes it every cycle: allocated growing is memory something still holds, committed
    growing with allocated level is the heaps keeping freed pages, neither growing while private bytes do is memory
    taken outside the heaps (the graphics driver, the JavaScript engine's own pages)."""
    if sys.platform != "win32":
        return {}
    try:
        from ctypes import wintypes

        class Summary(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("allocated", ctypes.c_size_t), ("committed", ctypes.c_size_t),
                        ("reserved", ctypes.c_size_t), ("max_reserve", ctypes.c_size_t)]
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.HeapSummary.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(Summary)]
        k32.HeapSummary.restype = wintypes.BOOL
        heaps = _win_heaps()
        alloc = committed = 0
        for h in heaps:
            s = Summary()
            s.cb = ctypes.sizeof(Summary)
            if k32.HeapSummary(h, 0, ctypes.byref(s)):
                alloc += s.allocated
                committed += s.committed
        mb = 1024.0 * 1024.0
        return {"heaps": len(heaps), "allocated_mb": round(alloc / mb, 1), "committed_mb": round(committed / mb, 1),
                "compacted": _STATS.get("heaps_compacted", 0)}
    except (OSError, AttributeError):
        return {}
