"""A workspace let go of is freed (launch B8): into a design and Home again, CYCLES times, with its conversation.

After each return to Home, once Home is in front and the old workspace has been taken down:

- Store.workspacesAlive (Workspace.qml counts itself in Component.onCompleted and out in onDestruction) is 0: the
  workspace was destroyed, not only hidden or unparented; Store.homesAlive (Home.qml, the same way) is 0 in a design
  and 1 on Home;
- the window's item tree is the size it was the first time (no workspace items left in it);
- the Python objects of the types QML makes from Python (the viewport's geometry, the code highlighter: form/app
  qmlfree.py) are as many as after the second cycle: none is left behind;
- the process's resident memory grows at most GROW_MB a cycle after the first two (caches, shaders, fonts and the
  kernel's first answers are made in those), by the median of the slopes between every two of cycles 3 to CYCLES
  (steady_slope: a one-time step does not count as growth, a leak does). On Linux; macOS and Windows are judged on
  the allocators' bytes in use and the objects, with room for what the allocators keep (MAC_RESIDENT_MB,
  WIN_PRIVATE_MB, below).

The design is opened and left with run_js_queued, from the event loop as a click is handled: run from the journey's
own frame (run_js), everything Qt deletes later because of it stays alive until the journey ends, which once read as
220 Text items, 300 QML objects and 6-7 MB a cycle that the app never keeps.

GROW_MB is the noise floor measured on a Mac (M-series, 12-01, 12 to 40 cycles): 1.0 to 1.7 MB a cycle with nothing
left behind, all of it the allocator keeping freed pages (macOS `heap`: the bytes in use fall from cycle 3 to the
last). With the Python geometry left behind it was 2.3 to 2.5 MB. The numbers go to workspace-freed.txt.

The 3D renderer's per-window caches (shader resource bindings and pipelines keyed by a dead View3D's buffers) once
kept about 0.9 MB of heap a cycle and, with glibc holding the freed pages, 3 to 8 MB of resident memory on Linux and
Windows runners (nightly 12-02). Main.qml releases them, and gives freed pages back, once the workspace is gone; the
heap in use is then level (Mac +0.02, Linux -0.08 MB a cycle over 14 to 18 cycles) and Linux's resident memory grows
about 1 MB a cycle. The journey's own polling once compiled a QML expression each time (form/app/uitest.py _expr).
FORM_FREED_LAX=1 reports without holding; FORM_FREED_HEAP=<folder> writes macOS `heap -s` and `vmmap -summary` at
cycle 3 and the last.

On Windows the growth is judged on private bytes (the memory the process has committed: what its allocators, the
graphics driver and the JavaScript engine hold), not the working set. The working set is what the memory manager
keeps resident and trims on its own: on the runners it swung by 100 MB between cycles (12-04: 785.8, 832.8, 805.5,
948.4, 843.2, 958.6 MB...) and then sat level at 960 to 976 MB, a curve whose median slope read as 2.9 and 9.9 MB a
cycle on two runs of the same build. Both are written every cycle, with what says where a growth is (probe): the
heaps' bytes in use and committed, handles, GDI and USER objects and threads on Windows; Python's allocated blocks and
objects and the QObjects under the window everywhere; and at the end which Python types and QObject classes grew
between cycle 3 and the last.

12-04, Windows: private bytes +2.25 and +2.57 MB a cycle. The heaps' bytes in use were level (233.5 to 233.3 MB) while
what they kept committed grew 1.4 to 1.8 MB a cycle: the low-fragmentation heaps keep their free subsegments, which
HeapCompact does not decommit; trim_heap now asks for HeapOptimizeResources as well (form/app/qmlfree.py). The Python
types that grew there (a PyCStructType, its PyCPointerType, 5 CField, StgDicts and weak references a cycle) were the
probe's own: heap_report declared its structure on every call. Elsewhere the few Python objects a cycle are bounded
caches filling (urllib's urlsplit cache of 128, the 50 pipeline jobs kept in memory) and the census's own QMetaObject
wrappers.

12-04 evening, Windows, after HeapOptimizeResources: private bytes +2.07 and +2.49 MB a cycle, the heaps' bytes in
use level (228 to 235 MB, no trend), Python objects +5 a cycle, QObjects level, committed +1.2 to +1.6 MB a cycle. So
Windows is judged on what a leak moves (the bytes in use, the Python objects, the QObjects) at the tight limits, and on
the private bytes at WIN_PRIVATE_MB, which holds the allocator's retained commit and still catches a real leak.

Last, Store.opening (a design on its way: Main.qml keeps the GPU caches while it is true) ends without a change of
screen, well before its 20 s guard: a design that fails to open from Home, the conversation of the design already in
front opened again, and the design in front opened again. It once stayed true in each, and the caches were then never
let go of for the rest of the session.
"""
import ctypes
import gc
import os
import subprocess
import sys
from pathlib import Path

from _lib import make

DATA = "fresh"
CYCLES = max(10, int(os.environ.get("FORM_FREED_CYCLES", "12")))
GROW_MB = 2.0
# Windows: a leak shows in the heaps' bytes in use and in the objects; the commit the low-fragmentation heaps keep for
# their free subsegments (reused by the next design, never given back by HeapCompact) shows in the private bytes only.
WIN_INUSE_MB = 0.5           # heaps' bytes in use, MB a cycle
WIN_PRIVATE_MB = 3.0         # private bytes, MB a cycle: the retained commit (12-04 CI: +2.07 and +2.49 with in use level)
WIN_PY_OBJECTS = 50          # Python objects a cycle (bounded caches filling: a few)
# macOS: judged as Windows, on what a leak moves (the malloc zones' bytes in use, the Python objects, the QObjects) at
# the tight limits, and on resident memory at MAC_RESIDENT_MB. 12-05, macOS arm64 runners (ghost window, 2 to 2.8 times
# slower): resident memory +2.93, +3.31 (morning) and +4.09, +4.12 MB a cycle (evening) with the QObjects level (7659
# every cycle), the Python objects +6 a cycle (the bounded caches as on Windows), no workspace or Home left alive and
# no QObject class grown; on this Mac the same build read +0.24 to +0.26 MB a cycle resident, the zones' bytes in use
# +0.02 MB a cycle (285.3 to 285.5 MB) and what the zones hold +0.5. What moves on the runner is what the zones and the
# system keep resident, not what anything holds.
MAC_RESIDENT_MB = 6.0


class _Counters(ctypes.Structure):
    """PROCESS_MEMORY_COUNTERS_EX (K32GetProcessMemoryInfo). Declared once: a structure declared in the function read
    every cycle is a new ctypes type each time, kept for good (form/app/qmlfree.py _HeapSummary)."""
    _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32), ("peak", ctypes.c_size_t),
                ("ws", ctypes.c_size_t), ("a", ctypes.c_size_t), ("b", ctypes.c_size_t),
                ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", ctypes.c_size_t), ("f", ctypes.c_size_t),
                ("private", ctypes.c_size_t)]


def _memory_counters():
    """Windows without psutil: this process's memory counters, or None when they cannot be read."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Counters), ctypes.c_uint32]
    k32.K32GetProcessMemoryInfo.restype = ctypes.c_int
    c = _Counters()
    c.cb = ctypes.sizeof(_Counters)
    return c if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb) else None


def rss_mb() -> float:
    """The resident memory of this process now, in MB: psutil where it is installed (the CI runners: on Windows its
    working set), else ps; Windows without psutil asks GetProcessMemoryInfo with its handle typed as a handle. The
    untyped call read 0.0 MB on every cycle on Windows runners (12-03, 12-04), so growth was never measured there; a
    reading of 0 is now a failure, not a pass."""
    try:
        import psutil
        return psutil.Process().memory_info().rss / (1024.0 * 1024.0)
    except ImportError:
        pass
    if sys.platform == "win32":
        c = _memory_counters()
        return c.ws / (1024.0 * 1024.0) if c is not None else 0.0
    import resource
    try:
        out = subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True, text=True, timeout=5).stdout
        return int(out.strip()) / 1024.0
    except (OSError, ValueError, subprocess.SubprocessError):
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return r / (1024.0 * 1024.0) if sys.platform == "darwin" else r / 1024.0


def private_mb() -> float:
    """Windows: the private bytes of this process now (commit charge, psutil's `private`), in MB; 0.0 elsewhere or when
    it cannot be read. Unlike the working set it moves only when memory is committed or freed, never because the
    memory manager trimmed or paged something in."""
    if sys.platform != "win32":
        return 0.0
    try:
        import psutil
        return psutil.Process().memory_info().private / (1024.0 * 1024.0)
    except (ImportError, AttributeError):
        pass
    c = _memory_counters()
    return c.private / (1024.0 * 1024.0) if c is not None else 0.0


def probe(ui) -> dict:
    """What the process holds besides its resident memory, so that a growth says where it is: Python's allocated
    blocks and objects, the QObjects under the window (items and everything else: timers, connections, models), and on
    Windows the heaps (form/app/qmlfree.py heap_report), handles, GDI and USER objects and threads."""
    from form.app import qmlfree
    gc.collect()
    out = {"py_blocks": sys.getallocatedblocks(), "py_objects": len(gc.get_objects()),
           "qobjects": sum(1 for _ in qobjects(ui)) - 1}
    if sys.platform == "darwin":
        out.update(qmlfree.heap_report())          # the malloc zones' bytes in use and from the system
    if sys.platform == "win32":
        out.update(qmlfree.heap_report())
        try:
            import psutil
            proc = psutil.Process()
            out["handles"] = proc.num_handles()
            out["threads"] = proc.num_threads()
            u32 = ctypes.WinDLL("user32")
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            u32.GetGuiResources.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            out["gdi"] = u32.GetGuiResources(k32.GetCurrentProcess(), 0)
            out["user"] = u32.GetGuiResources(k32.GetCurrentProcess(), 1)
        except (ImportError, OSError, AttributeError):
            pass
    return out


def qobjects(ui):
    """Every QObject under the window (items and everything else: timers, connections, animations), walked through
    children(). Not QObject.findChildren: PySide makes each object it returns a child of the caller's Python object and
    never lets go of it, so every call left one Python object per QObject behind, dead ones included once the
    workspace that held them was gone (about 2800 a cycle here before; tests/test_qmlfree.py)."""
    todo = [ui.win]
    while todo:
        o = todo.pop()
        yield o
        todo.extend(o.children())


def census(ui) -> tuple:
    """Python objects by type and QObjects under the window by class, to compare cycle 3 with the last."""
    from collections import Counter
    gc.collect()
    py = Counter(type(o).__qualname__ for o in gc.get_objects())
    qt = Counter(o.metaObject().className() for o in qobjects(ui))
    return py, qt


def grown(before, after, top=12) -> str:
    """The kinds that grew most from one census to the other: 'name +n' each, or 'none'."""
    d = sorted(((after[k] - before.get(k, 0), k) for k in after if after[k] > before.get(k, 0)), reverse=True)[:top]
    return ", ".join(f"{k} +{n}" for n, k in d) or "none"


def park_pointer(ui):
    """The pointer on the window's empty left margin, where no control is, before Home is made. On Linux and Windows
    runners the window is a real one on the runner's desktop (not the Mac's ghost), and Qt Quick sends a hover to
    whatever lies under the last pointer position as items are made: a control with a tooltip under it makes its tip
    once (form/app/qml/Form/Tip.qml: one more item from then on). Which control was under it, and whether Home's
    controls had arrived by the frame the hover was sent, varied from cycle to cycle: 3050 and 3051 items in turn on
    Windows (12-02 to 12-04), with no workspace item left behind. A journey's own click is where the pointer is then."""
    ui.hover((2, ui.win.height() - 2))
    ui.settle(100)


def items(ui) -> int:
    """The window's item tree on Home: the least of a few counts over about a second. An item left behind is in every
    count; one that comes and goes on its own within that second is not a leak. (The tip made by a hover is not one of
    those: it stays, and park_pointer keeps the pointer off Home's controls.)"""
    least = None
    for _ in range(6):
        n = sum(1 for _ in ui._walk(ui.win.contentItem()))
        least = n if least is None else min(least, n)
        ui.settle(150)
    return least


def qml_made(ui) -> int:
    """Python objects of the types QML makes from Python (@QmlElement in form/app), alive or left behind."""
    from form.app import codesyntax, geometry, resultgeo
    kinds = (geometry.MeshGeometry, geometry.LineGeometry, geometry.WideLineGeometry, geometry.GameGeometry,
             geometry.ToolpathGeometry, resultgeo.ResultGeometry, resultgeo.PathGeometry, codesyntax.CodeHighlighter)
    gc.collect()
    return sum(1 for o in gc.get_objects() if type(o) in kinds)


def slope(ys) -> float:
    """MB a cycle: the least-squares line through ys (one a cycle)."""
    n = len(ys)
    if n < 2:
        return 0.0
    mx, my = (n - 1) / 2, sum(ys) / n
    return sum((i - mx) * (y - my) for i, y in enumerate(ys)) / sum((i - mx) ** 2 for i in range(n))


def steady_slope(ys) -> float:
    """MB a cycle, the median of the slopes between every two cycles (Theil-Sen). A leak adds about the same to every
    cycle and gives the same answer as the least-squares line; a single step (a cache the 3D renderer or the allocator
    makes once, seen at cycle 4 on macOS runners: +26 to +30 MB, then level) moves only the pairs across it, and no
    longer reads as growth on every cycle."""
    pairs = sorted((ys[j] - ys[i]) / (j - i) for i in range(len(ys)) for j in range(i + 1, len(ys)))
    if not pairs:
        return 0.0
    m = len(pairs) // 2
    return pairs[m] if len(pairs) % 2 else (pairs[m - 1] + pairs[m]) / 2


def settle_home(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home" and not ui.js("Store.workHeld"), 20, "Home")
    ui.wait_until(lambda: ui.js("Store.workspacesAlive") == 0, 10, "the old workspace destroyed")
    ui.engine.collectGarbage()
    ui.settle(1200)
    ui.engine.collectGarbage()
    ui.settle(300)


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    pid = make(ui, "dock", "Freed dock", open=False)
    store = ui.studio.chat.store
    c = store.create(project=pid, title="Freed dock")
    for i in range(6):
        store.append(c["id"], {"t": "user", "text": f"Make the lip {6 + i} mm"})
        store.append(c["id"], {"t": "text", "text": "Changed the lip and rebuilt it; the fit check passes."})
    ui.run_js("Store.reloadStudio(); Store.loadConvs()")
    ui.settle(800)
    park_pointer(ui)
    rows, probes, censuses = [], [], {}
    for i in range(CYCLES):
        ui.run_js_queued("Store.talkOpen = true; Store.openConv(%r)" % c["id"])
        ui.wait_until(lambda: ui.js("Store.screen === 'work' && !!Store.viewer && !!Store.view && !!Store.data") is True, 60, "the design")
        ui.wait_until(lambda: ui.js("Store.workspacesAlive") == 1, 10, "one workspace")
        homes_in_design = ui.js("Store.homesAlive")
        ui.idle(60)
        ui.settle(700)
        park_pointer(ui)
        ui.run_js_queued("Store.home()")
        settle_home(ui)
        rows.append((i + 1, round(rss_mb(), 1), items(ui), ui.js("Store.workspacesAlive"), homes_in_design,
                     ui.js("Store.homesAlive"), qml_made(ui), round(private_mb(), 1)))
        probes.append(probe(ui))
        if i + 1 in (3, CYCLES):
            censuses[i + 1] = census(ui)
        if os.environ.get("FORM_FREED_HEAP") and i + 1 in (3, CYCLES):      # malloc'd objects by class (macOS)
            folder = Path(os.environ["FORM_FREED_HEAP"])
            for tool, args in (("heap", ["-s"]), ("vmmap", ["-summary"])):
                out = subprocess.run([tool, *args, str(os.getpid())], capture_output=True, text=True, timeout=600).stdout
                (folder / f"{tool}-{i + 1}.txt").write_text(out, encoding="utf-8")
    win = sys.platform == "win32"
    lines = [f"cycle {n}: resident {m} MB" + (f" (working set), private {pv} MB" if win else "")
             + f", {k} items in the window, workspaces alive {a}; Homes alive in the design {hd}, "
             f"on Home {hh}; Python objects QML made {q}; " + ", ".join(f"{key} {val}" for key, val in pr.items())
             for (n, m, k, a, hd, hh, q, pv), pr in zip(rows, probes)]
    judged = "private bytes" if win else "resident memory"
    after = [r[7] if win else r[1] for r in rows[2:]]
    per = steady_slope(after)
    lines.append(f"growth of {judged} after the first two cycles: {per:+.2f} MB a cycle, median of pairwise slopes over "
                 f"{len(after)} cycles (least squares {slope(after):+.2f}; {after[0]} to {after[-1]} MB; at most "
                 f"{WIN_PRIVATE_MB if win else MAC_RESIDENT_MB if sys.platform == 'darwin' else GROW_MB})")
    if win:
        ws = [r[1] for r in rows[2:]]
        lines.append(f"working set (reported, not judged): {steady_slope(ws):+.2f} MB a cycle (least squares {slope(ws):+.2f}; "
                     f"{min(ws)} to {max(ws)} MB)")
    for key in ("py_blocks", "py_objects", "qobjects", "allocated_mb", "committed_mb", "handles", "gdi", "user", "threads"):
        vals = [p[key] for p in probes[2:] if key in p]
        if len(vals) >= 2:
            lines.append(f"{key} after the first two cycles: {steady_slope(vals):+.2f} a cycle ({vals[0]} to {vals[-1]})")
    if 3 in censuses and CYCLES in censuses:
        lines.append(f"Python types grown from cycle 3 to {CYCLES}: {grown(censuses[3][0], censuses[CYCLES][0])}")
        lines.append(f"QObject classes grown from cycle 3 to {CYCLES}: {grown(censuses[3][1], censuses[CYCLES][1])}")
    print("measure " + "\nmeasure ".join(lines), flush=True)
    ui.out.mkdir(parents=True, exist_ok=True)
    (ui.out / "workspace-freed.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    ui.check(all(r[1] > 0 for r in rows), f"the resident memory is read: {[r[1] for r in rows]} MB")
    if win:
        ui.check(all(r[7] > 0 for r in rows), f"the private bytes are read: {[r[7] for r in rows]} MB")
    ui.check(all(r[3] == 0 for r in rows), f"every workspace destroyed once Home is in front: {[r[3] for r in rows]}")
    ui.check(all(r[4] == 0 and r[5] == 1 for r in rows), f"Home is destroyed in a design and made once on Home: {[(r[4], r[5]) for r in rows]}")
    ui.check(len({r[2] for r in rows}) == 1, f"the item tree on Home is the same size every time: {[r[2] for r in rows]}")
    ui.check(len({r[6] for r in rows[1:]}) == 1, f"no Python object QML made is left behind: {[r[6] for r in rows]}")
    if os.environ.get("FORM_FREED_LAX") != "1":
        if win or sys.platform == "darwin":
            def per_cycle(key):
                vals = [p[key] for p in probes[2:] if key in p]
                return steady_slope(vals) if len(vals) >= 2 else None
            inuse, objs, qobjs = per_cycle("allocated_mb"), per_cycle("py_objects"), per_cycle("qobjects")
            ui.check(inuse is not None, "the heaps' bytes in use are read")
            ui.check(inuse <= WIN_INUSE_MB, f"the heaps' bytes in use grow {inuse:.2f} MB a cycle (at most {WIN_INUSE_MB})")
            ui.check(objs is None or objs <= WIN_PY_OBJECTS, f"Python objects grow {objs} a cycle (at most {WIN_PY_OBJECTS})")
            ui.check(qobjs is None or qobjs <= 2, f"QObjects grow {qobjs} a cycle (at most 2)")
            cap = WIN_PRIVATE_MB if win else MAC_RESIDENT_MB
            ui.check(per <= cap, f"{judged} grow {per:.2f} MB a cycle after the first two (at most {cap})")
        else:
            ui.check(per <= GROW_MB, f"{judged} grow {per:.2f} MB a cycle after the first two (at most {GROW_MB})")
    opening_ends(ui, c["id"])
    ui.no_warnings()


def opening_ends(ui, conv):
    """Store.opening ends when nothing changes screen (each well inside its 20 s safety guard)."""
    def ended(what):
        ui.wait_until(lambda: ui.js("Store.opening") is False, 5, f"Store.opening ends: {what}")
        ui.check(ui.js("Store.opening") is False, f"Store.opening ends: {what}")
    ui.run_js_queued("Store.open('no-such-design')")
    ended("a design that fails to open from Home")
    ui.wait_until(lambda: ui.store.get("screen") == "home", 10, "Home after the failed open")
    ui.run_js_queued("Store.talkOpen = true; Store.openConv(%r)" % conv)
    ui.wait_until(lambda: ui.js("Store.screen === 'work' && !!Store.viewer && !!Store.data") is True, 60, "the design")
    ended("the design's conversation")
    ui.run_js_queued("Store.openConv(%r)" % conv)
    ended("the conversation of the design in front, opened again")
    ui.run_js_queued("Store.open(Store.pid)")
    ended("the design in front, opened again")
    ui.run_js_queued("Store.home()")
    settle_home(ui)
