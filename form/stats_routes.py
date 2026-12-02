"""Settings › Privacy over the engine API (form/telemetry.py, form/tuning.py). form/setup_app.py hands these over.

    GET  /api/stats                    consent, whether the card should ask, the endpoint, the tuning pack in use
    GET  /api/stats/pending            the exact JSON the next batch would send ("See what is sent")
    POST /api/stats/consent {share}    the card's or the switch's answer, written to studio.toml
    POST /api/stats/delete             "Delete my data": the Worker deletes this install id's rows; a new id is made
    POST /api/stats/forget-local       delete the local log (<data>/.metrics/events-*.jsonl)
    POST /api/stats/tuning {on}        use the community tuning pack, or not
    POST /api/stats/note {event, fmt}  a file the person saved out of the app, by format (form/usage_signal.py)
    POST /api/stats/count {on}         the anonymous daily count (form/ping.py), on by default
    POST /api/stats/noticed            the consent card or Settings › Privacy was shown: the count may go from now on
    GET  /api/stats/problems           Recent problems (form/crash.py): exactly the records a batch would carry
    GET  /api/stats/report-url         "Report a problem": a GitHub issue prefilled with version, OS, latest signature
    POST /api/stats/ui {event, item, value, ms…}   how the interface is used (form/usage_app.py), fixed ids only
    POST /api/stats/question {which, value}       the two optional questions (heard, nps); null skips
"""
from __future__ import annotations

from .studio import StudioError


def route_get(st, path: str, q: dict):
    from . import telemetry
    if path == "/api/stats":
        return telemetry.status(st.cfg)
    if path == "/api/stats/pending":
        return telemetry.pending(st.cfg)
    if path == "/api/stats/problems":                  # Settings › Privacy › Recent problems (form/crash.py)
        from . import crash
        sent = set(telemetry.load_state(st.cfg).get("crash_sent") or [])
        return {"problems": crash.recent(telemetry.data_dir(st.cfg), sent=sent)[:50], "sharing": telemetry.sharing(st.cfg),
                "kinds": list(telemetry.consented(st.cfg))}
    if path == "/api/stats/report-url":                # "Report a problem": a prefilled GitHub issue
        from . import crash
        return {"url": crash.report_url(st.cfg)}
    return None


def route_post(st, path: str, body: dict):
    from . import config_edit, telemetry, tuning, usage_log
    cfg = st.cfg
    if path == "/api/stats/consent":
        if not isinstance(body.get("share"), bool):
            raise StudioError("Send {share: true} or {share: false}.")
        try:
            return telemetry.set_consent(cfg, body["share"])
        except config_edit.ConfigError as e:
            raise StudioError(e.message, hint=e.hint)
    if path == "/api/stats/delete":
        return telemetry.delete(cfg)
    if path == "/api/stats/forget-local":
        from . import crash
        crash.forget(telemetry.data_dir(cfg))           # the problems kept here too
        return {"removed": usage_log.forget(telemetry.data_dir(cfg)), **telemetry.status(cfg)}
    if path == "/api/stats/note":                       # the app's own moments: a file saved out, by format
        from . import usage_signal
        if body.get("event") == "export":
            usage_signal.on_export(str(body.get("fmt") or ""), st=st)
        return {"ok": True}
    if path == "/api/stats/ui":                         # the interface's moments (form/usage_app.py): fixed ids only
        from . import usage_app
        ev = body.get("event")
        nums = {k: body[k] for k in ("ms", "ms2", "p50", "p95", "mb", "n") if k in body}
        if ev == "screen" and isinstance(body.get("now"), str):
            usage_app.CURRENT["screen"] = body["now"] if body["now"] in usage_app.SCREENS else ""
        if ev == "funnel":
            ok = usage_app.funnel(str(body.get("item") or ""), telemetry.data_dir(cfg))
        elif ev == "discover":
            ok = usage_app.discover(str(body.get("item") or ""), telemetry.data_dir(cfg))
        elif ev == "panel":
            ok = usage_app.panel(str(body.get("item") or ""), telemetry.data_dir(cfg))
        elif ev == "screen" and "ms" not in body:
            ok = True                                   # only the screen in front changed
        else:
            ok = usage_app.record(str(ev or ""), body.get("item"), body.get("value"), telemetry.data_dir(cfg), **nums)
        return {"ok": bool(ok)}
    if path == "/api/stats/question":                   # "How did you hear…", "How likely…": kept only when sharing
        from . import usage_app
        which, value = body.get("which"), body.get("value")
        if which not in ("heard", "nps") or not (value is None or isinstance(value, (str, int))):
            raise StudioError("Send {which: heard|nps, value: an answer, or null to skip}.")
        usage_app.answer(cfg, which, value)
        return telemetry.status(cfg)
    if path == "/api/stats/noticed":                    # the card or Settings › Privacy was shown (form/ping.py)
        from . import ping
        ping.mark_noticed(cfg)
        return telemetry.status(cfg)
    if path == "/api/stats/count":
        if not isinstance(body.get("on"), bool):
            raise StudioError("Send {on: true} or {on: false}.")
        try:
            config_edit.set_values(cfg, {"stats.count": body["on"]})
        except config_edit.ConfigError as e:
            raise StudioError(e.message, hint=e.hint)
        from . import ping
        ping.mark_noticed(cfg)
        return telemetry.status(cfg)
    if path == "/api/stats/tuning":
        if not isinstance(body.get("on"), bool):
            raise StudioError("Send {on: true} or {on: false}.")
        try:
            config_edit.set_values(cfg, {"stats.tuning": body["on"]})
        except config_edit.ConfigError as e:
            raise StudioError(e.message, hint=e.hint)
        if body["on"]:
            import threading
            threading.Thread(target=tuning.refresh, args=(cfg, True), daemon=True, name="form-tuning").start()
        return telemetry.status(cfg)
    return None


def start(cfg, ready=lambda: True) -> None:
    from . import telemetry
    telemetry.start(cfg, ready)
