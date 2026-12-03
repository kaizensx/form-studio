"""The anonymous daily count (docs/PRIVACY.md, "The anonymous count"). On by default; one switch turns it off.

Once a day, after the app has started, one small request says that a copy of Form Studio ran that day:

    POST <endpoint>/v1/ping   {"day": "2026-12-01", "app_version": "1.0.0", "os": "macos", "arch": "arm64",
                               "started_ok": true, "first_day": false}

That is all of it, and FIELDS is the whole list. There is no install id and no random id of any kind, so two pings can
never be linked to each other or to a computer; the statistics service only adds one to a counter for that day,
version, system and outcome, and keeps no row per request and no IP address. started_ok: the CAD kernel answered
when the app started (False when it did not, so broken starts on a version or a system show up). first_day: this
is the first day this copy sends the count (a local flag in ping-state.json, never an id), so first launches can be
counted without knowing who launched.

It is separate from the opt-in usage statistics (form/telemetry.py) and sends nothing they send.

Not before the person was told: the first count waits until the consent card on Home (ConsentCard.qml, which says
the count is on and has its own switch) has been shown once, or Settings › Privacy was opened (POST
/api/stats/noticed). A copy that only ever runs headless (MCP, CLI) never sends it.

Off: Settings › Privacy › "Send an anonymous daily count", the switch on the card, [stats] count = false, or
FORM_NO_TELEMETRY=1. While the endpoint is the placeholder ([stats] endpoint) nothing is sent. What is kept on this
computer (<data>/.metrics/ping-state.json): the day of the last count, so it is sent at most once a day, the day of
the first, and the day the notice was shown.
"""
from __future__ import annotations

import json
import os
import time

from . import __version__, telemetry, usage_log

FIELDS = ("day", "app_version", "os", "arch", "started_ok", "first_day")
STATE = "ping-state.json"


def enabled(cfg) -> bool:
    """On unless turned off, and never with the kill switch."""
    return bool(telemetry._stats(cfg).get("count", True)) and not telemetry.killed()


def payload(started_ok: bool, now: float | None = None, first_day: bool = False) -> dict:
    return {"day": telemetry.today(now), "app_version": telemetry.app_version(__version__), "os": telemetry.os_name(),
            "arch": telemetry.arch(), "started_ok": bool(started_ok), "first_day": bool(first_day)}


def _state(cfg) -> dict:
    try:
        d = json.loads(_state_path(cfg).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def first_day(cfg, day: str) -> bool:
    """True on the first day this copy sends the count, and only then. A copy that counted before this flag existed
    (a "last" day and no "first") is not new."""
    st = _state(cfg)
    first = str(st.get("first") or "")
    if first:
        return first == day
    return not st.get("last")


def _state_path(cfg):
    return usage_log.folder(telemetry.data_dir(cfg)) / STATE


def last_day(cfg) -> str:
    return str(_state(cfg).get("last") or "")


def noticed(cfg) -> bool:
    """The person has been told about the count: the consent card was shown, or Settings › Privacy was opened."""
    return bool(_state(cfg).get("noticed"))


def _write(cfg, st: dict) -> None:
    p = _state_path(cfg)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(st), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def mark_noticed(cfg, now: float | None = None) -> None:
    """The card or Settings › Privacy was in front of the person: from now on the count may go."""
    st = _state(cfg)
    if not st.get("noticed"):
        st["noticed"] = telemetry.today(now)
        _write(cfg, st)


def _mark(cfg, day: str) -> None:
    st = _state(cfg)
    first = str(st.get("first") or "") or (day if not st.get("last") else "before")
    _write(cfg, {**st, "last": day, "first": first})


def send(cfg, ready=lambda: True, now: float | None = None, sleep=time.sleep) -> dict:
    """The day's count, at most once a day. ready(): whether this start went well (the CAD kernel answered). Never
    raises; failures are silent and tried again on the next hourly round."""
    if not enabled(cfg):
        return {"sent": False, "skipped": "off"}
    try:                                              # the owner's schedule may turn the count off, never on
        from . import stats_schedule
        if stats_schedule.current(cfg, now).get("count") == "off":
            return {"sent": False, "skipped": "off by schedule"}
    except Exception:                                 # noqa: BLE001
        pass
    if not noticed(cfg):
        return {"sent": False, "skipped": "not shown yet"}
    if not telemetry.app_version(__version__):
        return {"sent": False, "skipped": "no version"}
    url = telemetry.endpoint(cfg)
    if not url:
        return {"sent": False, "skipped": "no endpoint"}
    day = telemetry.today(now)
    if last_day(cfg) == day:
        return {"sent": False, "skipped": "already today"}
    try:
        ok = bool(ready())
    except Exception:                                  # noqa: BLE001
        ok = False
    body = payload(ok, now, first_day(cfg, day))
    if telemetry._try(lambda: telemetry._request("POST", f"{url}/v1/ping", body, cfg=cfg), sleep):
        _mark(cfg, day)
        return {"sent": True, "payload": body}
    return {"sent": False, "skipped": "unreachable"}


def status(cfg) -> dict:
    return {"on": enabled(cfg), "setting": bool(telemetry._stats(cfg).get("count", True)), "last": last_day(cfg),
            "noticed": noticed(cfg), "example": payload(True)}
