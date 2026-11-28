"""Does a program at a version work with this Form Studio? The one question the setup plan and the module updates ask,
answered by the compatibility watch's list (form/modules/compat.py):

    verdict(program_id, version, app_version) -> "works" | "not_working" | "untested"
    of_row(survey row)                        -> the verdict of the copy that runs, as Settings › Modules shows it

The list is read from compat.py's cache (fetched at most once a day, in the background); when it is missing, offline
or does not name the version, the answer is "untested": never a pass that did not run. The words a person reads come
from compat.summary(), so the setup page and Settings › Modules say the same thing.
"""
from __future__ import annotations

WORKS, NOT_WORKING, UNTESTED = "works", "not_working", "untested"
VERDICTS = (WORKS, NOT_WORKING, UNTESTED)


def _compat():
    try:
        from . import compat
        return compat
    except Exception:                     # noqa: BLE001
        return None


def verdict(program_id: str, version: str, app_version: str | None = None, cfg: dict | None = None,
            plat: str | None = None) -> str:
    c = _compat()
    if c is None or not version:
        return UNTESTED
    try:
        doc = c.current(cfg)
        v = c.verdict(doc, program_id, version, plat, c.app_key(app_version))["verdict"]
    except Exception:                     # noqa: BLE001 (the list is optional; setup must not break)
        return UNTESTED
    return v if v in VERDICTS else UNTESTED


def of_row(row: dict) -> str:
    """The verdict on the copy that runs, from a survey row's program.compat (compat.row)."""
    pg = row.get("program") or {}
    c = pg.get("compat") or {}
    own = pg.get("own") or {}
    pick = c.get("own") if own.get("on") or pg.get("state") == "own" else c.get("pinned")
    v = (pick or {}).get("verdict", UNTESTED)
    return v if v in VERDICTS else UNTESTED


def label(v: str) -> str:
    c = _compat()
    if c is not None:
        try:
            return c.summary({"verdict": v, "date": "", "step": "", "last_good": ""})
        except Exception:                 # noqa: BLE001
            pass
    return {WORKS: "Works with this Form Studio", NOT_WORKING: "Not working with this Form Studio"}.get(
        v, "Not tested yet with this Form Studio")
