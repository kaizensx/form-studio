"""The first second of a person's start: one app per person, a window at once, and the right taskbar entry.

    single instance   a second start of the app hands over to the running one (its window comes to the front) and
                      ends. Keyed per user and data folder, over a local socket (a named pipe on Windows) only this
                      user can open. Development runs (--check, --shot, --tree, --uitest), `-m form.*`, `cli` and the
                      kernel workers never take part; FORM_MULTI_INSTANCE=1 turns it off.
    start window      a small native window with the logo and "Starting…", shown before the heavy imports and the
                      interface load, closed when the real window has drawn. A normal window, so Windows gives it a
                      taskbar button from the first second.
    AppUserModelID    Windows groups the windows and the pinned shortcut under Form Studio's own ID and icon, not
                      under the Python host's.
"""
from __future__ import annotations

import getpass
import hashlib
import os
import sys
from pathlib import Path

APP_ID = "FormStudio.FormStudio"
ACTIVATE = b"activate\n"


def instance_name(data_dir: str, user: str | None = None) -> str:
    if user is None:
        try:
            user = getpass.getuser()
        except Exception:                              # noqa: BLE001
            user = os.environ.get("USERNAME") or os.environ.get("USER") or "user"
    digest = hashlib.sha256(f"{user}\0{os.path.normcase(os.path.abspath(data_dir))}".encode("utf-8")).hexdigest()
    return f"form-studio-{digest[:16]}"


def single_instance_wanted(dev: bool, env=None) -> bool:
    env = os.environ if env is None else env
    return not dev and env.get("FORM_MULTI_INSTANCE") != "1"


def set_app_id(platform: str | None = None, windll=None) -> bool:
    """Windows: Form Studio's own AppUserModelID, before any window exists."""
    if (sys.platform if platform is None else platform) != "win32":
        return False
    try:
        if windll is None:
            import ctypes
            windll = ctypes.windll
        return windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID) == 0      # S_OK
    except Exception:                                  # noqa: BLE001
        return False


def hand_over(name: str, timeout_ms: int = 1000) -> bool:
    """Ask a running app to come to the front. True when one answered (this start then ends)."""
    from PySide6.QtNetwork import QLocalSocket
    s = QLocalSocket()
    s.connectToServer(name)
    if not s.waitForConnected(timeout_ms):
        return False
    if sys.platform == "win32":
        try:                                           # this start has the foreground: let the running one take it
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)               # ASFW_ANY
        except Exception:                              # noqa: BLE001
            pass
    s.write(ACTIVATE)
    s.flush()
    s.waitForBytesWritten(timeout_ms)
    s.disconnectFromServer()
    return True


class Instance:
    """The running app's end of the single-instance socket. on_activate() is called for each later start."""

    def __init__(self, name: str):
        from PySide6.QtNetwork import QLocalServer
        self.name = name
        self.on_activate = None
        self.pending = False                           # a start asked before the window existed
        self.server = QLocalServer()
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not self.server.listen(name):               # a socket file a crashed run left (macOS, Linux)
            QLocalServer.removeServer(name)
            self.server.listen(name)
        self.server.newConnection.connect(self._accept)

    def _accept(self):
        while self.server.hasPendingConnections():
            c = self.server.nextPendingConnection()
            c.readyRead.connect(lambda c=c: self._read(c))
            c.disconnected.connect(c.deleteLater)
            if c.bytesAvailable():
                self._read(c)

    def _read(self, c):
        if bytes(c.readAll().data()).startswith(ACTIVATE.strip()):
            if self.on_activate is not None:
                self.on_activate()
            else:
                self.pending = True

    def close(self):
        try:
            self.server.close()
        except Exception:                              # noqa: BLE001
            pass


def bring_to_front(win) -> None:
    from PySide6.QtGui import QWindow
    if win.visibility() in (QWindow.Visibility.Minimized, QWindow.Visibility.Hidden):
        win.showNormal()
    win.show()
    win.raise_()
    win.requestActivate()
    win.alert(0)                                       # flashes the taskbar button if Windows refuses the front


def start_window(icon_path: Path, text: str = "Starting Form Studio…"):
    """A small window drawn by Qt's raster painter (no GPU, no QML): shown at once, before the slow part."""
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QRasterWindow

    class StartWindow(QRasterWindow):
        def __init__(self):
            super().__init__()
            self.setTitle("Form Studio")
            self.setFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
            self.img = QImage(str(icon_path))
            self.painted = False
            self.resize(380, 220)
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                g = screen.availableGeometry()
                self.setPosition(g.x() + (g.width() - 380) // 2, g.y() + (g.height() - 220) // 2)

        def paintEvent(self, _ev):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillRect(QRect(0, 0, self.width(), self.height()), QColor("#16171a"))   # QRasterWindow has no rect()
            if not self.img.isNull():
                p.drawImage(QRect(158, 48, 64, 64), self.img)
            p.setPen(QColor("#e6e6e6"))
            f = QFont()
            f.setPixelSize(14)
            p.setFont(f)
            p.drawText(QRect(0, 132, 380, 30), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, text)
            p.end()
            self.painted = True

    w = StartWindow()
    w.show()
    # Windows shows a frameless window as a black box until its first paint, and the paint only happens once the event
    # loop runs; the slow part of the start then blocks that loop, so the box stayed black until the app appeared.
    # Turn the loop here until the window has drawn itself (at most half a second).
    from PySide6.QtCore import QCoreApplication, QElapsedTimer, QEventLoop
    t = QElapsedTimer()
    t.start()
    while not w.painted and t.elapsed() < 500:
        QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        if not w.painted:
            w.requestUpdate()
    return w
