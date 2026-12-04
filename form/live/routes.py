"""Live over the engine API (form/setup_app.py hands these over).

    GET  /api/live                 status(): the one line in Settings › Updates & network
    POST /api/live/refresh         "Check now": fetch the index (and its pack) now, in the background
    POST /api/live/hit {id, event} a remedy was shown or its button pressed: one line in the local usage log
"""
from __future__ import annotations

import threading

from ..studio import StudioError


def route_get(st, path: str, q: dict):
    if path == "/api/live":
        from . import status
        return status(st.cfg)
    return None


def route_post(st, path: str, body: dict):
    if path == "/api/live/refresh":
        from . import enabled, refresh, status
        if enabled(st.cfg):
            threading.Thread(target=refresh, args=(st.cfg, True), daemon=True, name="form-live").start()
        return {**status(st.cfg), "checking": enabled(st.cfg)}
    if path == "/api/live/hit":
        from ..telemetry import IDENT, data_dir
        rid, ev = body.get("id"), body.get("event")
        if not (isinstance(rid, str) and IDENT.match(rid)) or ev not in ("shown", "action"):
            raise StudioError("Send {id: a remedy id, event: shown | action}.")
        from .. import usage_log
        usage_log.record("live", "remedy_" + ev, data_dir=data_dir(st.cfg), item=rid)
        return {"ok": True}
    return None
