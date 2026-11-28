"""Does a program at a version work with this Form Studio? One small interface the setup and the updates read:

    verdict(program_id, version, app_version) -> "works" | "not_working" | "untested"

The answer comes from form/modules/compat.py (compat.json: the daily watch's record of which versions were run against
which Form Studio) when that module is installed in this copy, through its own verdict() function. Until then, and
for anything compat.json does not cover, only what is certain is said:

    the version the shipped lock pins for this platform     works      (Form Studio was tested with exactly it)
    anything else                                           untested

Nothing here reaches the network.
"""
from __future__ import annotations

WORKS, NOT_WORKING, UNTESTED = "works", "not_working", "untested"
VERDICTS = (WORKS, NOT_WORKING, UNTESTED)


def _compat():
    try:
        from . import compat              # the compat watch's module (form/modules/compat.py), when it is here
    except Exception:                     # noqa: BLE001 (not merged yet, or a broken compat.json)
        return None
    return compat if callable(getattr(compat, "verdict", None)) else None


def _norm(v: str) -> str:
    return str(v or "").strip().lstrip("vV")


def verdict(program_id: str, version: str, app_version: str | None = None) -> str:
    from .. import __version__
    app_version = app_version or __version__
    c = _compat()
    if c is not None:
        try:
            got = c.verdict(program_id, version, app_version)
            if got in VERDICTS and got != UNTESTED:
                return got
        except Exception:                 # noqa: BLE001 (its record must never break setup)
            pass
    try:
        from . import lock
        pinned = lock.app_version(program_id, None, lock.read_bundled())
    except Exception:                     # noqa: BLE001
        pinned = ""
    if pinned and _norm(version) and _norm(version) == _norm(pinned):
        return WORKS
    return UNTESTED


def label(v: str) -> str:
    return {WORKS: "Works with this version", NOT_WORKING: "Known not to work with this version",
            UNTESTED: "Not tested with this version"}.get(v, "Not tested with this version")
