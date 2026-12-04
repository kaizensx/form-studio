"""Form Studio Live: a signed content channel that fixes guidance, explanations and known errors without an app release.
The design is docs/plans/2026-12-04-live-channel.md; what a person sees is in docs/SETUP_AND_UPDATES.md.

Once a day, in the engine's background thread (form/telemetry.py), this copy fetches one small signed index

    https://raw.githubusercontent.com/kaizensx/form-studio/main/live/v1/index.json

and, when the index has a pack for this version, that pack (an immutable file beside it, live/packs/pack-<sha>.json.gz,
checked against the SHA-256 the signed index gives). The request is a plain GET with no id, no query string and
nothing about this computer. Any failure (no key, offline, a bad signature, an older serial, an expired index, a revoked
or mismatched pack) leaves every reader on the data bundled with the app.

    enabled(cfg)            Live may be used here (keys set, not switched off)
    refresh(cfg, force)     fetch when the last try is a day old (or force); never raises; returns status()
    pack(cfg)               the verified pack in use ({"serial", "sections", ...}) or None: re-checked on every read
    section(name, cfg)      one section's cleaned data, or None (off, absent or dropped)
    status(cfg)             {enabled, serial, issued, expires, source: live | bundled, sections, why, ...}

Off switches: FORM_NO_LIVE=1; [updates] live = false (`form live off`); and whenever the update check is off
([updates] check = false, FORM_NO_UPDATE_CHECK=1). One section alone: [live] <section> = false (remedies, guidance,
agent_text, materials, pointers, recipes). Development builds (-dev) use Live only with FORM_LIVE_DEV=1.

FORM_LIVE_URL replaces the index URL (a file:// path to try a pack locally, or in tests); packs are then read from the
`packs` folder beside the index's folder, exactly as on GitHub.

The MCP server and the chat read the cache only (pack()); only the engine's daily thread and "Check now"
(POST /api/live/refresh) fetch. Nothing here runs at import.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import keys as _keys
from . import verify as _v

URL = "https://raw.githubusercontent.com/kaizensx/form-studio/main/live/v1/index.json"
DAY = 24 * 3600
TIMEOUT_S = 5.0
CACHE = ".live"
_lock = threading.Lock()
_memo: dict = {}
_cfg_cache: dict = {}


class _NotModified(Exception):
    pass


def _off(v) -> bool:
    return str(v).strip().lower() in ("0", "false", "no", "off")


def _config_sig():
    """Which settings file is in use and when it last changed (one stat): `form live off`, the Settings switch or an
    edit by hand takes effect on the next read, not minutes later."""
    try:
        from .. import config
        p = config._find_config()
        try:
            st = p.stat() if p is not None else None
        except OSError:                                   # not there (yet): the defaults
            st = None
        return (str(p), st.st_mtime_ns if st else None, st.st_size if st else None,
                os.environ.get("FORM_DATA", ""), os.environ.get("FORM_NO_UPDATE_CHECK", ""))
    except Exception:                                     # noqa: BLE001 - unreadable: load it again
        return None


def _cfg(cfg):
    if cfg is not None:
        return cfg
    sig = _config_sig()
    if "cfg" not in _cfg_cache or sig is None or _cfg_cache.get("sig") != sig \
            or time.time() - _cfg_cache.get("at", 0) > 300:
        try:
            from .. import config
            _cfg_cache.update(cfg=config.load(), at=time.time(), sig=sig)
        except Exception:                                 # noqa: BLE001 - no settings: Live stays off
            return {}
    return _cfg_cache["cfg"]


def url() -> str:
    return os.environ.get("FORM_LIVE_URL", "").strip() or URL


def version() -> str:
    from .. import __version__
    return __version__


def why_off(cfg=None) -> str:
    """"" when Live may be used here, else the reason it is off: off_env, off_setting, updates_off, dev_build, no_key."""
    if os.environ.get("FORM_NO_LIVE", "").strip() not in ("", "0", "false", "no"):
        return "off_env"
    cfg = _cfg(cfg)
    if _off(((cfg or {}).get("updates") or {}).get("live", True)):
        return "off_setting"
    try:
        from .. import updates
        if not updates.enabled(cfg):
            return "updates_off"
    except Exception:                                     # noqa: BLE001
        pass
    if _v.is_dev(version()) and os.environ.get("FORM_LIVE_DEV", "").strip() != "1":
        return "dev_build"
    if not _keys.live_keys(url()):
        return "no_key"
    return ""


def enabled(cfg=None) -> bool:
    return not why_off(cfg)


def section_on(name: str, cfg=None) -> bool:
    return not _off(((_cfg(cfg) or {}).get("live") or {}).get(name, True))


def cache_dir(cfg=None) -> Path:
    from ..telemetry import data_dir
    return data_dir(_cfg(cfg)) / CACHE


def _read_json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_json(p: Path, d: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    os.replace(tmp, p)


def _bucket(cfg):
    from .. import updates
    from ..telemetry import data_dir
    d = data_dir(_cfg(cfg))
    return lambda sha: updates.bucket(d, "live-" + sha)


# ---- fetching -------------------------------------------------------------------------------------------------------

def _get(u: str, cap: int, etag: str = "", cfg=None) -> tuple[bytes, str]:
    """(bytes, etag) over https or file:// only; at most cap bytes. _NotModified on 304."""
    p = urllib.parse.urlsplit(u)
    if p.scheme == "file":
        f = Path(urllib.request.url2pathname(p.path))
        if not f.is_file():
            raise _v.LiveError("not_published")
        data = f.read_bytes()
        if len(data) > cap:
            raise _v.LiveError("too_large")
        return data, ""
    if p.scheme != "https":
        raise _v.LiveError("parse", f"Live content comes over https:// or file:// only, not {p.scheme}.")
    from ..telemetry import guard
    guard(u)                                              # a test run reaches this computer's addresses only
    headers = {"User-Agent": f"FormStudio/{version()}", "Accept": "application/json"}
    if etag:
        headers["If-None-Match"] = etag
    from .. import net
    try:
        with net.urlopen(urllib.request.Request(u, headers=headers), timeout=TIMEOUT_S, cfg=cfg) as r:
            data = r.read(cap + 1)
            tag = r.headers.get("ETag", "") or ""
    except urllib.error.HTTPError as e:
        if e.code == 304:
            raise _NotModified() from None
        if e.code == 404:                                 # nothing published yet: bundled only, quietly
            raise _v.LiveError("not_published") from None
        raise _v.LiveError("offline", f"HTTP {e.code}") from None
    if len(data) > cap:
        raise _v.LiveError("too_large")
    return data, tag[:200]


def pack_url(index_url: str, name: str) -> str:
    """live/v1/index.json -> live/packs/<name>: the packs folder beside the index's folder."""
    return urllib.parse.urljoin(index_url, "../packs/" + name)


def refresh(cfg=None, force: bool = False, fetch=None) -> dict:
    """Fetch the index once a day (or now with force), verify it, fetch its pack for this version when it is not
    cached yet, and keep both. Offline or refused: keep what was there, try again tomorrow. Never raises."""
    try:
        return _refresh(_cfg(cfg), force, fetch)
    except Exception:                                     # noqa: BLE001 - Live never breaks the engine
        return status(cfg)


def _refresh(cfg, force: bool, fetch) -> dict:
    if not enabled(cfg):
        return status(cfg)
    d = cache_dir(cfg)
    ip, sp = d / "index.json", d / "state.json"
    cached, state = _read_json(ip), _read_json(sp)
    last = max(float(cached.get("fetched", 0) or 0), float(state.get("tried", 0) or 0))
    if not force and time.time() - last < DAY:
        return status(cfg)
    get = fetch or (lambda u, cap, etag="": _get(u, cap, etag, cfg))
    u = url()
    keys = _keys.live_keys(u)
    now = time.time()
    state["tried"] = now
    with _lock:
        try:
            try:
                raw, etag = get(u, _v.INDEX_MAX * 2, cached.get("etag", "") if cached.get("envelope") else "")
                env = json.loads(raw.decode("utf-8"))
            except _NotModified:
                env, etag = cached.get("envelope"), cached.get("etag", "")
            except _v.LiveError:
                raise
            except (ValueError, UnicodeDecodeError):
                raise _v.LiveError("parse", "The index is not JSON.") from None
            except Exception as e:                        # noqa: BLE001 - offline, refused, a proxy
                raise _v.LiveError("offline", str(e)[:200]) from None
            idx = _v.verify_index(env, keys, now, int(state.get("serial", 0) or 0))
            entry = _v.select(idx, version(), bucket=_bucket(cfg))
            if entry is not None:
                pf = d / entry["url"]
                have = None
                try:
                    have = pf.read_bytes()
                except OSError:
                    pass
                if have is None or len(have) != entry["size"] or _sha(have) != entry["sha256"]:
                    # missing, or a file of the right size that is not this pack (a partial write, a copy left by
                    # another index): fetched again rather than refused until the next index
                    try:
                        have, _ = get(pack_url(u, entry["url"]), _v.PACK_MAX)
                    except _v.LiveError:
                        raise
                    except Exception as e:                # noqa: BLE001
                        raise _v.LiveError("offline", str(e)[:200]) from None
                _v.open_pack(have, entry)                 # SHA-256, size, gzip, kind, app range
                d.mkdir(parents=True, exist_ok=True)
                tmp = pf.with_name(pf.name + f".{os.getpid()}.tmp")
                tmp.write_bytes(have)
                os.replace(tmp, pf)
            prev = cached.get("pack", "")
            _write_json(ip, {"envelope": env, "fetched": now, "etag": etag, "url": u,
                             "pack": entry["url"] if entry else "", "previous": prev if prev != (entry or {}).get("url") else cached.get("previous", "")})
            state.update(serial=idx["serial"], why="ok" if entry else "no_pack_for_version", checked=now)
            _prune(d, {(entry or {}).get("url", ""), prev})
        except _v.LiveError as e:
            state.update(why=e.why, detail=str(e)[:300])
        finally:
            try:
                _write_json(sp, state)
            except OSError:
                pass
            _memo.clear()
    return status(cfg)


def _sha(b: bytes) -> str:
    import hashlib
    return hashlib.sha256(b).hexdigest()


def _prune(d: Path, keep: set) -> None:
    """Keep the pack in use and the one before it (one cycle back); remove older pack files."""
    try:
        for f in d.glob("pack-*.json.gz"):
            if f.name not in keep:
                f.unlink(missing_ok=True)
    except OSError:
        pass


# ---- reading --------------------------------------------------------------------------------------------------------

def pack(cfg=None) -> dict | None:
    """The verified pack in use, or None (every reader then uses the bundled data). The index signature, its expiry,
    the serial, the revoked list and the pack's SHA-256 are checked again on every read, memoised per day."""
    cfg = _cfg(cfg)
    if not enabled(cfg):
        return None
    d = cache_dir(cfg)
    ip = d / "index.json"
    try:
        mt = ip.stat().st_mtime
    except OSError:
        return None
    k = (str(ip), mt, _keys.live_keys(url()), _keys.root_keys(url()), version(), int(time.time() // DAY))
    with _lock:
        if k in _memo:
            return _memo[k]
    got = _load(cfg, d, ip)
    with _lock:
        _memo.clear()
        _memo[k] = got
    return got


def _load(cfg, d: Path, ip: Path) -> dict | None:
    cached, state = _read_json(ip), _read_json(d / "state.json")
    u = cached.get("url") or url()
    if u != url():                                         # fetched from another address: not this one's to use
        return None
    try:
        idx = _v.verify_index(cached.get("envelope"), _keys.live_keys(u), time.time(),
                              int(state.get("serial", 0) or 0))
        entry = _v.select(idx, version(), bucket=_bucket(cfg))
        if entry is None or entry["url"] != cached.get("pack"):
            return None
        body = _v.open_pack((d / entry["url"]).read_bytes(), entry)
        secs, dropped = _v.sections(body, _keys.root_keys(u))
    except (_v.LiveError, OSError):
        return None
    return {"serial": idx["serial"], "issued": idx["issued"], "expires": idx["expires"], "notice": idx["notice"],
            "sha256": entry["sha256"], "sections": secs, "dropped": dropped}


def section(name: str, cfg=None):
    """One section of the pack in use, cleaned, or None (Live off, the section switched off, absent or dropped)."""
    try:
        if not section_on(name, cfg):
            return None
        pk = pack(cfg)
        return (pk or {}).get("sections", {}).get(name)
    except Exception:                                     # noqa: BLE001 - a reader never fails because of Live
        return None


WHY = {"off_env": "Off: FORM_NO_LIVE is set.", "off_setting": "Off in Settings › Updates & network.",
       "updates_off": "Off, because the update check is off.", "dev_build": "Off in a development build.",
       "no_key": "Not active in this version.", "not_fetched": "Not checked yet.",
       "bad_signature": "The last update did not verify; bundled guidance is in use.",
       "expired": "The last update expired; bundled guidance is in use.",
       "rollback": "An older update was refused; the newer one stays.",
       "no_pack_for_version": "Nothing published for this version.",
       "not_published": "Nothing published yet; bundled guidance is in use.",
       "hash_mismatch": "The last update did not verify; bundled guidance is in use.",
       "offline": "Could not be reached; bundled guidance is in use.", "too_large": "The last update was refused.",
       "wrong_kind": "The last update was refused.", "parse": "The last update was refused.", "ok": "Up to date."}


def status(cfg=None) -> dict:
    """What Settings › Updates & network shows in one line, and `form live status` prints."""
    try:
        cfg = _cfg(cfg)
        off = why_off(cfg)
        state = _read_json(cache_dir(cfg) / "state.json") if not off else {}
        pk = pack(cfg) if not off else None
        why = off or ("ok" if pk else state.get("why") or "not_fetched")
        if pk is None and why == "ok":
            why = "no_pack_for_version"
        secs = sorted(k for k in (pk or {}).get("sections", {}) if section_on(k, cfg))
        line = WHY.get(why, "")
        if pk:
            line = f"Live guidance {pk['serial']} in use" + (f": {', '.join(secs)}" if secs else "") + "."
        return {"enabled": not off, "source": "live" if pk else "bundled", "serial": (pk or {}).get("serial"),
                "issued": (pk or {}).get("issued", ""), "expires": (pk or {}).get("expires", ""),
                "sections": secs, "dropped": (pk or {}).get("dropped", {}), "notice": (pk or {}).get("notice", ""),
                "why": why, "line": line, "checked": state.get("checked") or state.get("tried") or 0,
                "url": url()}
    except Exception:                                     # noqa: BLE001
        return {"enabled": False, "source": "bundled", "serial": None, "sections": [], "why": "error",
                "line": "", "checked": 0, "url": url()}


def forget(cfg=None) -> None:
    """Remove the cached index and packs (the next refresh starts over; the highest serial seen is kept)."""
    d = cache_dir(cfg)
    for f in list(d.glob("pack-*.json.gz")) + [d / "index.json"]:
        try:
            f.unlink(missing_ok=True)
        except OSError:
            pass
    _memo.clear()
