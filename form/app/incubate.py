"""How fast asynchronous QML (Loader { asynchronous: true }) is built.

Qt Quick's own incubation controller builds an asynchronous screen in slices of about a third of a frame, and only
right after a frame was drawn: Home or a design's workspace (100 to 150 ms of objects) took 40 to 60 frames, most of a
second, to appear. This controller waits for the next frame (the click that asked returns at once and its frame is
drawn), then builds in slices of about a frame, one after another, with the event loop running between them, so input
and frames are never held up by more than one slice and the screen is there in a few frames.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer
from PySide6.QtQml import QQmlIncubationController


def slice_ms(refresh_hz: float) -> int:
    """Milliseconds of building per slice for a display refreshing at refresh_hz: one frame, 6 to 12 ms."""
    hz = refresh_hz if refresh_hz and refresh_hz > 1 else 60.0
    return max(6, min(12, int(1000.0 / hz)))


def frame_ms(refresh_hz: float) -> int:
    """One frame at refresh_hz, in whole milliseconds (an unknown rate is 60 Hz)."""
    hz = refresh_hz if refresh_hz and refresh_hz > 1 else 60.0
    return max(4, int(round(1000.0 / hz)))


class Incubator(QQmlIncubationController):
    def __init__(self, refresh_hz: float = 60.0, win=None):
        super().__init__()
        self.budget = slice_ms(refresh_hz)
        self.win = win
        self._owner = QObject()                  # the timers' parent: the controller itself is not a QObject
        self._timer = QTimer(self._owner)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._step)
        # the first slice waits for the next frame: the click that asked for a screen returns at once, and the
        # frame it changed (a fade starting, the top bar) is drawn before anything is built. A window that draws
        # nothing (hidden, nothing changed) starts after a few frames' time anyway.
        self._waiting = False
        self._late = QTimer(self._owner)
        self._late.setSingleShot(True)
        self._late.setInterval(4 * frame_ms(refresh_hz))
        self._late.timeout.connect(self._go)

    def incubatingObjectCountChanged(self, count: int) -> None:      # noqa: N802 - Qt's name
        if count > 0 and not self._timer.isActive() and not self._waiting:
            if self.win is None:
                self._timer.start()
                return
            self._waiting = True
            self.win.frameSwapped.connect(self._go)        # only while waiting: nothing runs on every frame
            self._late.start()
            self.win.update()

    def _go(self) -> None:
        if not self._waiting:
            return
        self._waiting = False
        self._late.stop()
        try:
            self.win.frameSwapped.disconnect(self._go)
        except (RuntimeError, TypeError):
            pass
        self._timer.start()

    def _step(self) -> None:
        if self.incubatingObjectCount() <= 0:
            self._timer.stop()
            return
        self.incubateFor(self.budget)


def install(engine, win) -> Incubator | None:
    """Put the controller on the engine (replacing the window's). Returns it (keep a reference), or None when this
    Qt has no way to (the window's own controller stays)."""
    try:
        scr = win.screen()
        inc = Incubator(scr.refreshRate() if scr is not None else 60.0, win)
        engine.setIncubationController(inc)
        return inc
    except Exception:                            # noqa: BLE001 - the default controller still builds everything
        return None
