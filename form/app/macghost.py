"""An invisible window on macOS for journeys, screenshots and checks (form/app/main.py, ghost mode).

The window is real and drawn by the real GPU path, so a journey's grab is the app as a person sees it, but nobody at
the desk sees it, and it never takes the keyboard, the pointer or the front:

  - the process is an accessory application: no Dock icon, not in Cmd-Tab, and never activated (its window is never
    made key and ignores the mouse, so nothing can make it the active app). Not "prohibited": a prohibited app's
    windows are taken off screen by the window server on some systems (a GitHub macOS runner, macOS 26: isVisible and
    the occlusion state went false within 0.3 s of the show, so Qt never exposed the window and nothing was drawn),
    while an accessory app's ordered-in window stays on screen there and on a desk;
  - the NSWindow is made before it is shown and set up then: alpha 0, no shadow, ignoring the mouse, out of Mission
    Control and the window cycle (transient, stationary, ignores-cycle, full-screen auxiliary);
  - it is ordered in with orderFrontRegardless at the floating level, so the window server counts it as on screen and
    keeps the display link (and so the rendering) running; at alpha 0 and deaf to the mouse it covers nothing;
  - it is never made key and the application is never activated (no requestActivate, no raise).

Plain ctypes over the Objective-C runtime: no PyObjC needed. scripts/check_invisible.py proves it from outside.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import sys

_objc = None
NSApplicationActivationPolicyAccessory = 1
NSApplicationActivationPolicyProhibited = 2
# NSWindowCollectionBehavior
TRANSIENT, STATIONARY, IGNORES_CYCLE, FULLSCREEN_AUXILIARY = 1 << 3, 1 << 4, 1 << 6, 1 << 8
NSFloatingWindowLevel = 3


def _lib():
    global _objc
    if _objc is None:
        _objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        _objc.objc_getClass.restype = ctypes.c_void_p
        _objc.objc_getClass.argtypes = [ctypes.c_char_p]
        _objc.sel_registerName.restype = ctypes.c_void_p
        _objc.sel_registerName.argtypes = [ctypes.c_char_p]
        ctypes.cdll.LoadLibrary("/System/Library/Frameworks/AppKit.framework/AppKit")
    return _objc


def send(obj, sel: str, *args, restype=ctypes.c_void_p, argtypes=()):
    """[obj sel...]: objc_msgSend called through a prototype of its own (arm64 needs the exact one, not varargs)."""
    lib = _lib()
    proto = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes)
    fn = proto(ctypes.cast(lib.objc_msgSend, ctypes.c_void_p).value)
    return fn(obj, lib.sel_registerName(sel.encode()), *args)


def cls(name: str):
    return _lib().objc_getClass(name.encode())


def background_only() -> bool:
    """No Dock icon, no Cmd-Tab, never activated (the accessory policy; see the module text). Called after
    QGuiApplication exists and again once the event loop runs (Qt may set the policy when the application finishes
    launching)."""
    if sys.platform != "darwin":
        return False
    try:
        app = send(cls("NSApplication"), "sharedApplication")
        send(app, "setActivationPolicy:", NSApplicationActivationPolicyAccessory, restype=ctypes.c_bool,
             argtypes=(ctypes.c_long,))
        return send(app, "activationPolicy", restype=ctypes.c_long) == NSApplicationActivationPolicyAccessory
    except Exception:                                   # noqa: BLE001 - the window stays transparent either way
        return False


def nswindow(win):
    """The NSWindow behind a QWindow (made by create(), before anything is shown)."""
    view = ctypes.c_void_p(int(win.winId()))
    return send(view, "window")


def prepare(win) -> bool:
    """Set the NSWindow up before its first show: alpha 0, no shadow, deaf to the mouse, out of Mission Control."""
    if sys.platform != "darwin":
        return False
    try:
        w = nswindow(win)
        if not w:
            return False
        send(w, "setAlphaValue:", 0.0, restype=None, argtypes=(ctypes.c_double,))
        send(w, "setHasShadow:", False, restype=None, argtypes=(ctypes.c_bool,))
        send(w, "setIgnoresMouseEvents:", True, restype=None, argtypes=(ctypes.c_bool,))
        send(w, "setCollectionBehavior:", TRANSIENT | STATIONARY | IGNORES_CYCLE | FULLSCREEN_AUXILIARY,
             restype=None, argtypes=(ctypes.c_ulong,))
        send(w, "setExcludedFromWindowsMenu:", True, restype=None, argtypes=(ctypes.c_bool,))
        return True
    except Exception:                                   # noqa: BLE001
        return False


def order_in(win) -> bool:
    """After Qt's show: alpha 0 again (Qt sets its own), the floating level, ordered in without becoming key."""
    if sys.platform != "darwin":
        return False
    try:
        w = nswindow(win)
        send(w, "setAlphaValue:", 0.0, restype=None, argtypes=(ctypes.c_double,))
        send(w, "setLevel:", NSFloatingWindowLevel, restype=None, argtypes=(ctypes.c_long,))
        send(w, "orderFrontRegardless", restype=None)
        return send(w, "alphaValue", restype=ctypes.c_double) == 0.0
    except Exception:                                   # noqa: BLE001
        return False


def state(win) -> dict:
    """What the window server is told about the window, for the journeys' log."""
    w = nswindow(win)
    return {"alpha": send(w, "alphaValue", restype=ctypes.c_double),
            "visible": bool(send(w, "isVisible", restype=ctypes.c_bool)),
            "key": bool(send(w, "isKeyWindow", restype=ctypes.c_bool)),
            "level": send(w, "level", restype=ctypes.c_long),
            "occlusion_visible": bool(send(w, "occlusionState", restype=ctypes.c_ulong) & (1 << 1)),
            "app_active": bool(send(send(cls("NSApplication"), "sharedApplication"), "isActive", restype=ctypes.c_bool))}
