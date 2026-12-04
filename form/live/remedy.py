"""Live remedies: published {match, message, hint, one action} entries, matched here against an error where it is shown.
docs/plans/2026-12-04-live-channel.md §6.4, §7.

    find(surface, text, adapter=, step=, software=, error_class=, mode=)   the first remedy that matches, or None
    attach(err, surface, text, ...)                                        err with err["remedy"] when one matches

A match needs every field it gives: surface, adapter, step, software, os, the app version range, the error class,
`any` (one of these lower-case substrings), `all` (every one), and `regex` (checked safe, verify.safe_regex). An
empty list means any. The text is the last 4,000 characters of the error. The first match in the pack's order wins.

mode "override" is asked before the app's own explanation, "fallback" (the default) only when the app has none. The
result has the shape the app's explanations already have, plus the remedy's id, its one action (actions.py; None
when this version cannot run it: the text is shown with no button) and "live": the pack serial, so the interface can
tag the text as updated guidance.
"""
from __future__ import annotations

import datetime as _dt
import sys

from . import actions
from . import verify as _v

MAX_TEXT = 4000


def _os() -> str:
    p = sys.platform
    return "darwin" if p == "darwin" else "windows" if p.startswith("win") else "linux"


def _hit(m: dict, k: str, v: str) -> bool:
    return not m.get(k) or (v or "") in m[k]


def matches(r: dict, surface: str, text: str, adapter: str = "", step: str = "", software: str = "",
            error_class: str = "", version: str = "", os_name: str = "") -> bool:
    m = r["match"]
    if m.get("surface") and surface not in m["surface"] and "any" not in m["surface"]:
        return False
    if not (_hit(m, "adapter", adapter) and _hit(m, "step", step) and _hit(m, "software", software)
            and _hit(m, "error_class", error_class) and _hit(m, "os", os_name or _os())):
        return False
    if m.get("app") and not _v.in_range(version, m["app"]):
        return False
    if r.get("until") and _dt.date.today().isoformat() > r["until"]:
        return False
    low = (text or "")[-MAX_TEXT:].lower()
    if m.get("any") and not any(w in low for w in m["any"]):
        return False
    if m.get("all") and not all(w in low for w in m["all"]):
        return False
    if m.get("regex"):
        rx = _v.safe_regex(m["regex"])
        if rx is None or not rx.search((text or "")[-_v.MAX_REGEX_TEXT:]):
            return False
    return True


def _label(adapter: str, software: str) -> str:
    try:
        if adapter:
            from ..agents import ADAPTERS
            if adapter in ADAPTERS:
                return str(getattr(ADAPTERS[adapter], "label", "") or adapter)
        if software:
            from .. import installer
            return installer.get(software).label
    except Exception:                                     # noqa: BLE001
        pass
    return adapter or software or "it"


def find(surface: str, text: str, adapter: str = "", step: str = "", software: str = "", error_class: str = "",
         mode: str | None = None, cfg=None, items: list | None = None, serial=None, version: str = "") -> dict | None:
    """{"message", "hint", "kind", "remedy": id, "action": {...} | None, "live": serial} or None. mode: "override"
    or "fallback" to ask for one kind only (None: either). items/serial: a list of cleaned remedies to use instead of
    the pack in use (tests, scripts/live/try.py)."""
    try:
        if items is None:
            from . import pack, section
            items = section("remedies", cfg) or []
            serial = (pack(cfg) or {}).get("serial") if items else None
        if not items:
            return None
        if not version:
            from . import version as _ver
            version = _ver()
        for r in items:
            if mode and r["mode"] != mode:
                continue
            if not matches(r, surface, text, adapter, step, software, error_class, version):
                continue
            lab = _label(adapter, software)
            act = r.get("action")
            return {"message": r["message"].replace("{label}", lab), "hint": r["hint"].replace("{label}", lab),
                    "kind": r.get("kind") or "remedy", "remedy": r["id"],
                    "action": act if actions.fits(act, surface) else None, "live": serial}
        return None
    except Exception:                                     # noqa: BLE001 - a remedy never breaks the error it explains
        return None


def attach(err: dict | None, surface: str, text: str = "", **ctx) -> dict | None:
    """err with err["remedy"] = {id, message, hint, action, live} when a remedy matches its text (err's message and
    hint when text is not given). err itself is returned unchanged otherwise."""
    if not isinstance(err, dict):
        return err
    try:
        got = find(surface, text or f"{err.get('message', '')} {err.get('hint', '')}", **ctx)
    except Exception:                                     # noqa: BLE001
        got = None
    if got:
        err = {**err, "remedy": public(got)}
    return err


def public(found: dict) -> dict:
    """What the interface reads: {id, message, hint, action, live}."""
    return {"id": found["remedy"], "message": found["message"], "hint": found["hint"], "action": found.get("action"),
            "live": found.get("live")}
