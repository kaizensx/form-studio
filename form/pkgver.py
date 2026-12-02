"""An installed package's version, remembered for a minute.

importlib.metadata.version() searches every folder on sys.path and parses the package's METADATA each time: a few
milliseconds per call, and the Bench, the parts catalogue and every design view asked it hundreds of times while a
design opened, on the engine's threads, holding the interpreter lock the interface's own Python waits on. A version
changes only when a package is installed or removed (Settings › Engines & software), so a minute is fresh enough and
forget() makes it fresh at once.
"""
from __future__ import annotations

import threading
import time

TTL_S = 60.0
_lock = threading.Lock()
_seen: dict[str, tuple[float, str | None]] = {}


def version(name: str, default: str | None = None) -> str | None:
    """The installed version of `name`, or `default` when it is not installed."""
    now = time.monotonic()
    with _lock:
        hit = _seen.get(name)
    if hit is not None and now - hit[0] < TTL_S:
        v = hit[1]
    else:
        from importlib import metadata
        try:
            v = metadata.version(name)
        except metadata.PackageNotFoundError:
            v = None
        except Exception:                      # noqa: BLE001 - a broken install reads as not installed
            v = None
        with _lock:
            _seen[name] = (now, v)
    return default if v is None else v


def forget() -> None:
    """After installing or removing packages: ask the next time."""
    with _lock:
        _seen.clear()
