"""Community tuning: what everyone's shared statistics teach, as a small signed pack, used beside the local learning.

The statistics Worker (services/telemetry/, `GET /v1/tuning`) turns the daily summaries people chose to share into a
pack once a day and signs it with an Ed25519 key that only the Worker holds. This copy fetches it once a day, also
when its owner shares nothing: fetching sends no id and nothing about this computer (a plain GET), so it needs no
consent. The pack is used only when its signature verifies against PUBKEY, the public key kept in this file.

    {"body": "<the pack, as JSON text>", "sig": "<Ed25519 signature of body's UTF-8 bytes, hex>"}

    the pack: {"schema": 1, "generated": "2026-12-01", "min_samples": 50,
      "deadlines": {"faces": {"100-999": {"p90": 9000, "p99": 21000, "coef": 1.4, "n": 240}}, "solids": {...}},
      "routes":    {"prismatic": {"route": "kernel", "rate": 0.93, "n": 120}},
      "refine_off": {"parting_line": {"undo_rate": 0.62, "n": 80}},
      "hints":     {"KernelTimeout": {"n": 300}}}

Every value in it already has at least min_samples behind it (the Worker leaves out the rest). Nothing identifies
anyone: no install id, no day of a single install, only identifiers from Form Studio's own code and numbers;
parse() drops anything else.

How it is used: as a prior. Local data (form/usage_log.py, the refine ledger) wins as soon as it has LOCAL_MIN
samples of its own. Missing, unsigned, badly signed or malformed pack: the built-in defaults, as before.

    deadline_ms(cfg, "faces", "1k-9k")        p90 milliseconds for that size, or None (use the built-in deadline)
    route_for(cfg, "prismatic")               the route that succeeds most for that kind of brief, or ""
    refine_off(cfg, "parting_line", tries)    True when people undo it so often it is turned off here
    hints(cfg)                                error classes that recur, for preflight to warn about

Off switches: [stats] tuning = false (Settings › Privacy), or FORM_NO_TUNING=1. The pack is kept in
<data>/.metrics/tuning-pack.json and checked again every time it is read; a pack fetched more than MAX_AGE_DAYS ago
is no longer used (the built-in defaults again until a fresh one verifies).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.request
from pathlib import Path

from . import __version__, usage_log
from .modules import ed25519

SCHEMA = 1
# The Ed25519 public key the pack is signed with (hex). Empty until the owner makes the key pair
# (scripts/telemetry/keygen.py) and sets the private half as the Worker secret TUNING_SIGNING_KEY. While it is empty no
# pack is ever used. FORM_TUNING_PUBKEY overrides it (tests, a staging Worker).
PUBKEY = "03184f90cb96365aaf53c90c985cd659dd99da7727aa126ce2872ffa1036b9aa"
CACHE = "tuning-pack.json"
DAY = 24 * 3600
TIMEOUT = 8.0
LOCAL_MIN = 20                      # samples of its own after which local data decides
MAX_AGE_DAYS = 14                   # a cached pack older than this is not used
MAX_BYTES = 64_000
DIMS = ("solids", "faces")
_lock = threading.Lock()
_memo: dict = {}


def _stats(cfg) -> dict:
    return (cfg or {}).get("stats") or {}


def enabled(cfg) -> bool:
    if os.environ.get("FORM_NO_TUNING", "").strip() not in ("", "0", "false", "no"):
        return False
    return bool(_stats(cfg).get("tuning", True))


def pubkey() -> str:
    return (os.environ.get("FORM_TUNING_PUBKEY") or PUBKEY).strip().lower()


def _cache_path(cfg) -> Path:
    from .telemetry import data_dir
    return usage_log.folder(data_dir(cfg)) / CACHE


# ---- checking a pack ------------------------------------------------------------------------------------------------

def _num(v, lo=0.0, hi=1e9):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return v if lo <= v <= hi else None


def parse(body: str | bytes) -> dict | None:
    """The pack in the shape this reader relies on, keeping only known keys, identifiers and numbers; None when it is
    not a pack."""
    try:
        d = json.loads(body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else body)
    except (ValueError, UnicodeDecodeError, AttributeError):
        return None
    if not isinstance(d, dict) or d.get("schema") != SCHEMA:
        return None
    gen = d.get("generated")
    out = {"schema": SCHEMA, "generated": gen if isinstance(gen, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", gen) else "",
           "min_samples": int(_num(d.get("min_samples"), 1, 1e6) or 0),
           "deadlines": {}, "routes": {}, "refine_off": {}, "hints": {},
           "topic_order": {}, "feature_hints": {}, "part_routes": {}, "model_hint": {}, "perf": {}}
    if not out["generated"] or not out["min_samples"]:
        return None
    need = out["min_samples"]
    from . import telemetry as tm
    buckets = {"solids": {b for _, b in tm.SOLIDS}, "faces": {b for _, b in tm.FACES}}
    for dim in DIMS:
        rows = ((d.get("deadlines") or {}).get(dim) or {}) if isinstance(d.get("deadlines"), dict) else {}
        for b, r in (rows.items() if isinstance(rows, dict) else []):
            if not isinstance(r, dict) or b not in buckets[dim]:
                continue
            p90, n = _num(r.get("p90"), 1, 86_400_000), _num(r.get("n"), 0, 1e12)
            if p90 is None or n is None or n < need:
                continue
            row = {"p90": int(p90), "n": int(n)}
            for k in ("p99", "coef"):
                if _num(r.get(k), 0, 86_400_000) is not None:
                    row[k] = r[k]
            out["deadlines"].setdefault(dim, {})[str(b)] = row
    for kind, r in (d.get("routes") or {}).items() if isinstance(d.get("routes"), dict) else []:
        if isinstance(r, dict) and kind in tm.BRIEFS and r.get("route") in tm.ROUTES \
                and _num(r.get("rate"), 0, 1) is not None and (_num(r.get("n"), 0, 1e12) or 0) >= need:
            out["routes"][kind] = {"route": r["route"], "rate": r["rate"], "n": int(r["n"])}
    for op, r in (d.get("refine_off") or {}).items() if isinstance(d.get("refine_off"), dict) else []:
        if isinstance(r, dict) and tm.IDENT.match(str(op)) and _num(r.get("undo_rate"), 0, 1) is not None \
                and (_num(r.get("n"), 0, 1e12) or 0) >= need:
            out["refine_off"][op] = {"undo_rate": r["undo_rate"], "n": int(r["n"])}
    for err, r in (d.get("hints") or {}).items() if isinstance(d.get("hints"), dict) else []:
        if isinstance(r, dict) and tm.ERROR.match(str(err)) and (_num(r.get("n"), 0, 1e12) or 0) >= need:
            out["hints"][err] = {"n": int(r["n"])}
    # from the design outcomes (form/usage_signal.py): every key on its fixed list, every count at least `need`
    from . import usage_signal as us
    topics = us.known_topics()

    def section(name):
        v = d.get(name)
        return v.items() if isinstance(v, dict) else []
    for part, lst in section("topic_order"):
        if part in us.PART_KINDS and isinstance(lst, list):
            keep = [t for t in lst if isinstance(t, str) and us.TOPIC_RE.match(t) and t in topics][:12]
            if keep:
                out["topic_order"][part] = keep
    for feat, lst in section("feature_hints"):
        if feat in us.FEATURE_KINDS and isinstance(lst, list):
            keep = [{"error": h["error"], "n": int(h["n"])} for h in lst if isinstance(h, dict)
                    and isinstance(h.get("error"), str) and us.error_allowed(h["error"]) and h["error"] != "OtherError"
                    and (_num(h.get("n"), 0, 1e12) or 0) >= need][:3]
            if keep:
                out["feature_hints"][feat] = keep
    for part, r in section("part_routes"):
        if part in us.PART_KINDS and isinstance(r, dict) and r.get("route") in tm.BRIEFS + tm.ROUTES \
                and _num(r.get("rate"), 0, 1) is not None and (_num(r.get("n"), 0, 1e12) or 0) >= need:
            out["part_routes"][part] = {"route": r["route"], "rate": r["rate"], "n": int(r["n"])}
    for part, r in section("model_hint"):
        if part in us.PART_KINDS and isinstance(r, dict) and (_num(r.get("n"), 0, 1e12) or 0) >= need \
                and _num(r.get("rate"), 0, 1) is not None:
            m = us.clean_model(r.get("agent"), r.get("model"), r.get("effort"))
            if m["agent"] and m["model"] and m["agent"] == r.get("agent") and m["model"] == r.get("model") \
                    and m["model"] != "other":
                out["model_hint"][part] = {**m, "rate": r["rate"], "n": int(r["n"])}
    # default performance per hardware class (form/usage_app.py: GPU vendor class and RAM bucket)
    from . import usage_app as ua
    rams = set(ua.names(ua.RAM))
    for cls, r in section("perf"):
        g, _, ram = str(cls).partition("|")
        if g in ua.GPU and ram in rams and isinstance(r, dict) and isinstance(r.get("simple_animation"), bool) \
                and _num(r.get("slow_share"), 0, 1) is not None and (_num(r.get("n"), 0, 1e12) or 0) >= need:
            out["perf"][cls] = {"simple_animation": r["simple_animation"], "slow_share": r["slow_share"], "n": int(r["n"])}
    return out


def verify(envelope, key: str | None = None) -> dict | None:
    """The pack inside a signed envelope, or None when the key is missing, the signature does not verify, or the pack
    is malformed."""
    key = (key if key is not None else pubkey()).strip()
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


# ---- fetching and reading -------------------------------------------------------------------------------------------

def refresh(cfg, force: bool = False, fetch=None) -> dict:
    """Once a day: GET <endpoint>/v1/tuning, keep it when it verifies. Never raises."""
    from .telemetry import endpoint
    url = endpoint(cfg)
    if not enabled(cfg) or not url or not pubkey():
        return status(cfg)
    p = _cache_path(cfg)
    try:
        cached = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cached = {}
    if not force and time.time() - max(float(cached.get("fetched", 0) or 0), float(cached.get("tried", 0) or 0)) < DAY:
        return status(cfg)
    try:
        env = (fetch or _get)(f"{url}/v1/tuning", cfg)
    except Exception:                                  # noqa: BLE001 - offline: keep what we had
        env = None
    with _lock:
        if verify(env) is not None:
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
                tmp.write_text(json.dumps({"fetched": time.time(), "envelope": env}), encoding="utf-8")
                os.replace(tmp, p)
            except OSError:
                pass
        elif cached:                                   # a bad or missing answer: try again tomorrow, keep the last good pack
            cached["tried"] = time.time()            # the pack keeps its own age (MAX_AGE_DAYS)
            try:
                p.write_text(json.dumps(cached), encoding="utf-8")
            except OSError:
                pass
        _memo.clear()
    return status(cfg)


def _get(url: str, cfg=None):
    from .telemetry import guard
    guard(url)                                         # a test run reaches this computer's addresses only
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": f"FormStudio/{__version__}"})
    from . import net
    with net.urlopen(req, timeout=TIMEOUT, cfg=cfg) as r:
        raw = r.read(MAX_BYTES * 2)
    return json.loads(raw.decode("utf-8"))


def pack(cfg) -> dict | None:
    """The verified pack in use, or None (built-in defaults)."""
    if not enabled(cfg):
        return None
    p = _cache_path(cfg)
    try:
        mt = p.stat().st_mtime
    except OSError:
        return None
    k = (str(p), mt, pubkey(), int(time.time() // DAY))
    if k in _memo:
        return _memo[k]
    try:
        cached = json.loads(p.read_text(encoding="utf-8"))
        fetched = cached.get("fetched")
        fresh = isinstance(fetched, (int, float)) and not isinstance(fetched, bool) \
            and time.time() - float(fetched) <= MAX_AGE_DAYS * DAY
        got = verify(cached.get("envelope")) if fresh else None
    except (OSError, ValueError, AttributeError):
        got = None
    _memo.clear()
    _memo[k] = got
    return got


def status(cfg) -> dict:
    pk = pack(cfg) if enabled(cfg) else None
    return {"on": enabled(cfg), "key_set": bool(pubkey()), "in_use": pk is not None,
            "date": pk["generated"] if pk else ""}


# ---- local first, then the pack, then the defaults -------------------------------------------------------------------

def local_durations(cfg, dim: str, bucket: str, days: int = 30) -> list[int]:
    """Milliseconds of this computer's builds and tool calls in that size bucket over the last `days` days."""
    from . import telemetry
    table = telemetry.SOLIDS if dim == "solids" else telemetry.FACES
    d = telemetry.data_dir(cfg)
    out = []
    for day in usage_log.days(d)[-days:]:
        for r in usage_log.read_day(d, day):
            n = r.get(dim)
            if r.get("kind") in ("tool", "build") and isinstance(n, int) and r.get("ms") \
                    and telemetry.bucket(n, table) == bucket:
                out.append(int(r["ms"]))
    return out


def deadline_ms(cfg, dim: str, bucket: str, local: list[int] | None = None) -> int | None:
    """The p90 duration for a design of that size: this computer's own once it has LOCAL_MIN samples, else the
    pack's, else None (the caller keeps its built-in deadline)."""
    if local is None:
        local = local_durations(cfg, dim, bucket)
    if len(local) >= LOCAL_MIN:
        s = sorted(local)
        return int(s[min(len(s) - 1, int(0.9 * len(s)))])
    pk = pack(cfg)
    row = ((pk or {}).get("deadlines") or {}).get(dim, {}).get(bucket)
    return int(row["p90"]) if row else None


def route_for(cfg, brief: str, local: dict | None = None) -> str:
    """The construction route that succeeds most for that kind of brief. local: {route: {"n", "ok"}} from this
    computer; it decides when it has LOCAL_MIN tries. "" when nothing is known."""
    local = local or {}
    if sum(int(v.get("n", 0)) for v in local.values()) >= LOCAL_MIN:
        best = max(local.items(), key=lambda kv: (kv[1].get("ok", 0) / max(1, kv[1].get("n", 0)), kv[1].get("n", 0)))
        return best[0]
    row = ((pack(cfg) or {}).get("routes") or {}).get(brief)
    return row["route"] if row else ""


def refine_off(cfg, op: str, local_tries: int = 0) -> bool:
    """True when the pack turns this refine operator off and this computer has not tried it LOCAL_MIN times itself
    (from then on the local ledger decides)."""
    if local_tries >= LOCAL_MIN:
        return False
    return op in ((pack(cfg) or {}).get("refine_off") or {})


def hints(cfg) -> list[str]:
    """Error classes that recur across Form Studio installs, most frequent first (for preflight warnings)."""
    h = (pack(cfg) or {}).get("hints") or {}
    return sorted(h, key=lambda k: -h[k]["n"])


# ---- from the design outcomes (E9) ---------------------------------------------------------------------------------------

def topics_first(cfg, part: str) -> list[str]:
    """design_guide topics in the order that goes with passing, accepted designs of this kind of part ([] when the
    pack has none)."""
    return list(((pack(cfg) or {}).get("topic_order") or {}).get(part) or [])


def feature_hints(cfg, feat: str) -> list[str]:
    """The failure classes a feature kind most often meets across installs, for preflight to warn about."""
    return [h["error"] for h in ((pack(cfg) or {}).get("feature_hints") or {}).get(feat) or []]


def route_for_part(cfg, part: str, local: dict | None = None) -> str:
    """The construction route that works most often for this kind of part; this computer's own record ({route: {"n",
    "ok"}}) decides once it has LOCAL_MIN tries."""
    local = local or {}
    if sum(int(v.get("n", 0)) for v in local.values()) >= LOCAL_MIN:
        return max(local.items(), key=lambda kv: (kv[1].get("ok", 0) / max(1, kv[1].get("n", 0)), kv[1].get("n", 0)))[0]
    row = ((pack(cfg) or {}).get("part_routes") or {}).get(part)
    return row["route"] if row else ""


def model_hint(cfg, part: str) -> dict | None:
    """A suggested agent, model and effort for this kind of part: shown as a hint, never applied by itself."""
    row = ((pack(cfg) or {}).get("model_hint") or {}).get(part)
    return dict(row) if row else None


def simple_animation(cfg, hw_class: str, local_p95: list[int] | None = None) -> bool:
    """Whether the interface should start with the clock-driven animation driver on this hardware class (most
    sessions on it drew the workspace at 33 ms or slower). This computer's own frame times decide once it has
    LOCAL_MIN sessions of them; then the pack; else no (the default)."""
    local = list(local_p95 or [])
    if len(local) >= LOCAL_MIN:
        return sum(1 for ms in local if ms > 33) / len(local) >= 0.5
    row = ((pack(cfg) or {}).get("perf") or {}).get(hw_class)
    return bool(row and row.get("simple_animation"))


def brief_hint(cfg, words: str) -> dict | None:
    """What the community pack says for a brief's kind of part (design_brief shows it as `community`), or None."""
    from . import usage_signal
    part = usage_signal.part_kind(None, words)
    out = {"part_kind": part, "read_first": topics_first(cfg, part), "route": route_for_part(cfg, part),
           "model_hint": model_hint(cfg, part),
           "watch": {f: feature_hints(cfg, f) for f in usage_signal.FEATURE_KINDS if feature_hints(cfg, f)}}
    if not (out["read_first"] or out["route"] or out["model_hint"] or out["watch"]):
        return None
    out["note"] = ("From Form Studio's community tuning pack (shared statistics, at least the minimum samples): a hint "
                   "to weigh, never a rule. Your brief and the person's words come first.")
    return out
