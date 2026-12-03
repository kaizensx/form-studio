"""How often each kind of statistics is sent: a small signed schedule the owner sets in the statistics dashboard.

The schedule only sets the frequency of what the person already allowed. It never turns anything on: the anonymous
count follows its own switch ([stats] count) and the shared summaries follow the yes and the kinds it covered
([stats] share, kinds; form/telemetry.py). "off" wins from either side: off here, or off in the schedule, is off.

    GET <endpoint>/v1/schedule  ->  {"body": "<JSON text>", "sig": "<Ed25519 signature of body's UTF-8 bytes, hex>"}

    the body: {"schema": 1, "kind": "form-schedule", "issued": "2026-12-03T10:00:00Z",
               "categories": {"count": "daily", "design_use": "hourly", "app_use": "hourly", "problems": "hourly"}}

It is signed with the same Worker key as the tuning pack (form/tuning.py PUBKEY, Worker secret TUNING_SIGNING_KEY);
"kind" keeps a schedule from ever being read as a pack and a pack from being read as a schedule. Fetching it is a
plain GET with no id and nothing about this computer, at most once every REFRESH_S, in the statistics thread, and only
when something could be sent (the count is on, or the person shares). It is kept in <data>/.metrics/stats-schedule.json
and verified again on every read. A schedule that is missing, unsigned, badly signed, malformed, older than the one
kept, or kept for more than MAX_AGE_S: the built-in DEFAULTS.

    hourly  the finished days, and today so far (replaced on the service each hour until the day is done)
    daily   the finished days only, once a day (the behaviour before 1.0.1)
    off     not sent at all

The anonymous count is one per day by its nature: "hourly" reads as "daily" for it.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from . import __version__, usage_log
from .modules import ed25519

SCHEMA = 1
KIND = "form-schedule"
CACHE = "stats-schedule.json"
FREQS = ("hourly", "daily", "off")
CATEGORIES = ("count", "design_use", "app_use", "problems")      # the anonymous count, then telemetry.DATA_KINDS
DEFAULTS = {"count": "daily", "design_use": "hourly", "app_use": "hourly", "problems": "hourly"}
INTERVAL_S = {"hourly": 3600, "daily": 86400}
SLACK_S = 120                        # the statistics thread wakes every hour; a round that runs a little early still counts
REFRESH_S = 6 * 3600                 # the schedule is asked for at most this often
MAX_AGE_S = 14 * 86400               # a kept schedule older than this is no longer used
MAX_BYTES = 4096
TIMEOUT = 8.0
_ISSUED = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,3})?Z$")
_lock = threading.Lock()


# ---- checking a schedule ---------------------------------------------------------------------------------------------

def parse(body) -> dict | None:
    """The schedule as {"issued", "categories"}, every category present (DEFAULTS for one it does not name), or None
    when it is not a schedule."""
    try:
        d = json.loads(body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else body)
    except (ValueError, UnicodeDecodeError, AttributeError, TypeError):
        return None
    if not isinstance(d, dict) or d.get("schema") != SCHEMA or d.get("kind") != KIND:
        return None
    issued, cats = d.get("issued"), d.get("categories")
    if not isinstance(issued, str) or not _ISSUED.match(issued) or not isinstance(cats, dict):
        return None
    out = dict(DEFAULTS)
    for k, v in cats.items():
        if k in CATEGORIES:
            if v not in FREQS:
                return None                            # a value this copy does not know: the whole schedule is unread
            out[k] = v
    if out["count"] == "hourly":
        out["count"] = "daily"
    return {"issued": issued, "categories": out}


def verify(envelope, key: str | None = None) -> dict | None:
    """The schedule inside a signed envelope, or None (no key, a signature that does not verify, malformed)."""
    from . import tuning
    key = (key if key is not None else tuning.pubkey()).strip()
    if not key or not isinstance(envelope, dict):
        return None
    body, sig = envelope.get("body"), envelope.get("sig")
    if not isinstance(body, str) or not isinstance(sig, str) or len(body) > MAX_BYTES:
        return None
    try:
        if not ed25519.verify(bytes.fromhex(key), body.encode("utf-8"), bytes.fromhex(sig)):
            return None
    except ValueError:
        return None
    return parse(body)


# ---- keeping and reading it ------------------------------------------------------------------------------------------

def _path(cfg) -> Path:
    from .telemetry import data_dir
    return usage_log.folder(data_dir(cfg)) / CACHE


def _kept(cfg) -> dict:
    try:
        d = json.loads(_path(cfg).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(cfg, d: dict) -> None:
    p = _path(cfg)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def current(cfg, now: float | None = None) -> dict:
    """{category: frequency} from the service's schedule as kept (verified again here), else DEFAULTS."""
    now = time.time() if now is None else now
    kept = _kept(cfg)
    got = verify(kept.get("envelope"))
    fetched = kept.get("fetched")
    if got and isinstance(fetched, (int, float)) and not isinstance(fetched, bool) and 0 <= now - fetched <= MAX_AGE_S:
        return dict(got["categories"])
    return dict(DEFAULTS)


def source(cfg, now: float | None = None) -> str:
    """"service" when a verified schedule is in use, else "default"."""
    now = time.time() if now is None else now
    kept = _kept(cfg)
    fetched = kept.get("fetched")
    ok = verify(kept.get("envelope")) and isinstance(fetched, (int, float)) and 0 <= now - fetched <= MAX_AGE_S
    return "service" if ok else "default"


def refresh(cfg, now: float | None = None, fetch=None, force: bool = False) -> dict:
    """At most every REFRESH_S: ask the service for its schedule and keep it when it verifies and is not older than
    the one kept. Never raises; an answer that does not verify keeps what was there."""
    from .telemetry import endpoint
    now = time.time() if now is None else now
    url = endpoint(cfg)
    if not url:
        return current(cfg, now)
    kept = _kept(cfg)
    last = max(float(kept.get("fetched", 0) or 0), float(kept.get("tried", 0) or 0))
    if not force and 0 <= now - last < REFRESH_S:
        return current(cfg, now)
    try:
        env = (fetch or _get)(f"{url}/v1/schedule", cfg)
    except Exception:                                  # noqa: BLE001 - offline: keep what we had
        env = None
    with _lock:
        got = verify(env)
        old = verify(kept.get("envelope"))
        if got and (not old or got["issued"] >= old["issued"]):
            _write(cfg, {"fetched": now, "envelope": env})
        else:
            kept["tried"] = now
            if old and got and got["issued"] == old["issued"]:
                kept["fetched"] = now                  # the same schedule again: still current
            _write(cfg, kept)
    return current(cfg, now)


def _get(url: str, cfg=None):
    from .telemetry import guard
    guard(url)                                         # a test run reaches this computer's addresses only
    import urllib.request
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": f"FormStudio/{__version__}"})
    from . import net
    with net.urlopen(req, timeout=TIMEOUT, cfg=cfg) as r:
        raw = r.read(MAX_BYTES * 2)
    return json.loads(raw.decode("utf-8"))


# ---- the decision ----------------------------------------------------------------------------------------------------

def effective(cfg, schedule: dict | None = None, now: float | None = None) -> dict:
    """{category: frequency} after the person's own settings: a category they did not allow is "off", whatever the
    schedule says; one they allowed takes the schedule's frequency (which may be "off")."""
    from . import ping, telemetry
    sched = dict(DEFAULTS, **(schedule if schedule is not None else current(cfg, now)))
    allowed = {"count": ping.enabled(cfg), **{k: k in telemetry.consented(cfg) for k in telemetry.DATA_KINDS}}
    out = {}
    for k in CATEGORIES:
        v = sched.get(k) if sched.get(k) in FREQS else DEFAULTS[k]
        if k == "count" and v == "hourly":
            v = "daily"                                # one count per day, whatever the schedule says
        out[k] = v if allowed.get(k) else "off"
    return out


def combine(*freqs: str) -> str:
    """The most frequent of several frequencies ("off" when all are off)."""
    on = [f for f in freqs if f in INTERVAL_S]
    return min(on, key=INTERVAL_S.get) if on else "off"


def due(freq: str, last_t, now: float | None = None, last_day: str = "") -> bool:
    """Whether a round with this frequency should send now. last_t: the time of the last try (seconds); last_day:
    the UTC day of the last try, for "daily" (once per UTC day, as before)."""
    if freq not in INTERVAL_S:
        return False
    now = time.time() if now is None else now
    if freq == "daily":
        return last_day != usage_log.day_of(now)
    if not isinstance(last_t, (int, float)) or isinstance(last_t, bool):
        return True
    return now - float(last_t) >= INTERVAL_S[freq] - SLACK_S or now < float(last_t)


def status(cfg, now: float | None = None) -> dict:
    return {"source": source(cfg, now), "schedule": current(cfg, now), "effective": effective(cfg, now=now)}
