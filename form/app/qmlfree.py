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


class _HeapSummary(ctypes.Structure):
    """HEAP_SUMMARY (HeapSummary). Declared once here: a ctypes structure declared inside a function is a new type on
    every call, and ctypes keeps every one of them for good (its POINTER cache holds each type and its pointer type),
    so heap_report, read once a cycle by the workspace_freed journey, left 3 types and 27 Python objects behind a
    cycle on Windows (12-04)."""
    _fields_ = [("cb", ctypes.c_uint32), ("allocated", ctypes.c_size_t), ("committed", ctypes.c_size_t),
                ("reserved", ctypes.c_size_t), ("max_reserve", ctypes.c_size_t)]


class _HeapOptimize(ctypes.Structure):
    """HEAP_OPTIMIZE_RESOURCES_INFORMATION (HeapSetInformation's HeapOptimizeResources, Windows 8.1 and later)."""
    _fields_ = [("version", ctypes.c_uint32), ("flags", ctypes.c_uint32)]


_K32: list = []


def _kernel32():
    """Windows: kernel32 with the heap calls typed, made once (every call made a library object and typed it again)."""
    if not _K32:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle, dword = ctypes.c_void_p, ctypes.c_uint32
        k32.GetProcessHeaps.argtypes = [dword, ctypes.POINTER(handle)]
        k32.GetProcessHeaps.restype = dword
        k32.GetProcessHeap.restype = handle
        k32.HeapQueryInformation.argtypes = [handle, ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t,
                                             ctypes.POINTER(ctypes.c_size_t)]
        k32.HeapQueryInformation.restype = ctypes.c_int
        k32.HeapCompact.argtypes = [handle, dword]
        k32.HeapCompact.restype = ctypes.c_size_t
        k32.HeapSummary.argtypes = [handle, dword, ctypes.POINTER(_HeapSummary)]
        k32.HeapSummary.restype = ctypes.c_int
        k32.HeapSetInformation.argtypes = [handle, ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t]
        k32.HeapSetInformation.restype = ctypes.c_int
        _K32.append(k32)
    return _K32[0]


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
    (_compact_heaps), not only the C runtime's, and the low-fragmentation heaps give back the pages they keep free
    (_optimize_heaps).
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
            how = "_heapmin+HeapCompact" if n else "_heapmin"
            if _optimize_heaps():
                _STATS["heaps_optimized"] = _STATS.get("heaps_optimized", 0) + 1
                how += "+HeapOptimizeResources"
            return how
    except (OSError, AttributeError):       # another C library (musl), or no such call: nothing to give back
        pass
    return ""


class _MallocStats(ctypes.Structure):
    """malloc_statistics_t (<malloc/malloc.h>). Declared once: a structure declared per call is a new ctypes type each
    time, kept for good."""
    _fields_ = [("blocks_in_use", ctypes.c_uint), ("size_in_use", ctypes.c_size_t),
                ("max_size_in_use", ctypes.c_size_t), ("size_allocated", ctypes.c_size_t)]


def _mac_malloc_report() -> dict:
    """macOS: the malloc zones' bytes in use and allocated from the system, in MB ({} when it cannot be read)."""
    try:
        libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        libc.malloc_zone_statistics.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MallocStats)]
        libc.malloc_zone_statistics.restype = None
        st = _MallocStats()
        libc.malloc_zone_statistics(None, ctypes.byref(st))          # NULL: every zone of the process, summed
        mb = 1024.0 * 1024.0
        return {"allocated_mb": round(st.size_in_use / mb, 1), "committed_mb": round(st.size_allocated / mb, 1)}
    except (OSError, AttributeError):
        return {}


def _win_heaps() -> list:
    """Windows: the handles of every heap in this process (the C runtime's, Qt's and the graphics driver's own)."""
    k32 = _kernel32()
    n = k32.GetProcessHeaps(0, None)
    buf = (ctypes.c_void_p * max(1, n + 8))()
    got = k32.GetProcessHeaps(len(buf), buf)
    return [buf[i] for i in range(min(got, len(buf)))]


def _compact_heaps() -> int:
    """Windows: coalesce the free blocks of this process's other heaps and decommit what is free (HeapCompact), the
    counterpart of glibc's malloc_trim for heaps the C runtime does not own. Direct3D on WARP (the CPU device of the
    Windows runners and of PCs without a GPU) and Qt's renderer allocate from heaps of their own, and _heapmin reaches
    only the C runtime's. Only heaps with the low-fragmentation front end are compacted: those always take the heap's
    own lock (a heap made with HEAP_NO_SERIALIZE cannot have it), so compacting one never races the thread that owns it.
    Returns how many were compacted."""
    k32 = _kernel32()
    n = 0
    for h in _win_heaps():
        if _compactable(k32, h):
            k32.HeapCompact(h, 0)
            n += 1
    return n


def _compactable(k32, h) -> bool:
    """Windows: the process heap, or a heap with the low-fragmentation front end (always serialised)."""
    mode = ctypes.c_ulong(0)
    if not k32.HeapQueryInformation(h, 0, ctypes.byref(mode), ctypes.sizeof(mode), None):   # HeapCompatibilityInformation
        return False
    return h == k32.GetProcessHeap() or mode.value == 2                                     # 2: low-fragmentation heap


def _optimize_heaps() -> bool:
    """Windows 8.1 and later: decommit what the low-fragmentation heaps keep (HeapSetInformation, HeapOptimizeResources,
    for every heap of the process). HeapCompact coalesces a heap's free blocks but leaves the LFH's own free
    subsegments committed: on the Windows runners the heaps' bytes in use stayed level over ten trips into a design
    and back (233.5 to 233.3 MB) while what they kept committed grew 1.4 to 1.8 MB a trip (312.9 to 328.8 MB), most of
    the private bytes that grew (workspace_freed, 12-04). The call is the system's own, takes each heap's lock, and
    gives back only pages no block uses. False where the system does not have it."""
    info = _HeapOptimize(1, 0)                          # HEAP_CURRENT_OPTIMIZE_RESOURCES_INFORMATION_VERSION
    return bool(_kernel32().HeapSetInformation(None, 3, ctypes.byref(info), ctypes.sizeof(info)))


def heap_report() -> dict:
    """Windows: what the heaps of this process hold, in MB (HeapSummary: allocated, the bytes in use; committed, what
    they keep from the system), with how many heaps there are; {} elsewhere or when the system cannot say. The
    workspace_freed journey writes it every cycle: allocated growing is memory something still holds, committed
    growing with allocated level is the heaps keeping freed pages, neither growing while private bytes do is memory
    taken outside the heaps (the graphics driver, the JavaScript engine's own pages). committed_other_mb is what the
    heaps trim_heap does not compact keep (neither the process heap nor low-fragmentation ones); optimized counts
    the HeapOptimizeResources calls that took.

    macOS: the same two numbers from the malloc zones (malloc_zone_statistics over every zone): allocated_mb, the bytes
    in use; committed_mb, what the zones hold from the system. Resident memory there also moves with what the zones
    keep after a free and with the pages the system has not taken back yet."""
    if sys.platform == "darwin":
        return _mac_malloc_report()
    if sys.platform != "win32":
        return {}
    try:
        k32 = _kernel32()
        heaps = _win_heaps()
        alloc = committed = other = 0
        for h in heaps:
            s = _HeapSummary()
            s.cb = ctypes.sizeof(_HeapSummary)
            if k32.HeapSummary(h, 0, ctypes.byref(s)):
                alloc += s.allocated
                committed += s.committed
                if not _compactable(k32, h):
                    other += s.committed
        mb = 1024.0 * 1024.0
        return {"heaps": len(heaps), "allocated_mb": round(alloc / mb, 1), "committed_mb": round(committed / mb, 1),
                "committed_other_mb": round(other / mb, 1), "compacted": _STATS.get("heaps_compacted", 0),
                "optimized": _STATS.get("heaps_optimized", 0)}
    except (OSError, AttributeError):
        return {}
