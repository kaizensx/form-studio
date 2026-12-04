"""Checking Live content: the signed index, the pack it points at, and every section in it.
docs/plans/2026-12-04-live-channel.md §3, §4, §6, §7, §9.

The app and the publisher (scripts/live/build.py) run these same checks, so a pack that builds is a pack the app
reads, and a pack the app refuses is one the publisher would have refused.

    verify_index(envelope, keys, now, min_serial)   the index body, or LiveError(why)
    select(index, version, ...)                     the pack entry for this app version, or None
    open_pack(raw, entry)                           the pack body after its SHA-256, size and gzip checks
    sections(pack, ...)                             {section: cleaned data}, and the sections dropped with why

Reader rules (the same as the compatibility list's, form/modules/compat.py): a field this version does not know is
ignored; an unknown section is ignored; a higher schema is read the same way (fields are only ever added); an action
type it does not know shows the remedy's text with no button. A section that fails its check is dropped alone; the
other sections still apply.
"""
from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import io
import json
import re

from . import actions
from .keys import key_id

INDEX_KIND = "form-live-index"
PACK_KIND = "form-live-pack"
RECIPES_KIND = "form-live-recipes"
PACK_SCHEMA = 1                     # the pack schema this reader understands
INDEX_MAX = 16 * 1024               # bytes of the index envelope
PACK_MAX = 2 * 1024 * 1024          # bytes of a pack, packed or unpacked
MAX_REMEDIES = 300
MAX_GUIDE_FILE = 128 * 1024
MAX_INSTRUCTIONS = 1500
MAX_PROMPT = 4000
MAX_ADAPTER = 1500
MAX_MESSAGE = 300
MAX_HINT = 600
MAX_REGEX = 200
MAX_REGEX_TEXT = 1000          # a remedy's regex is tried on at most the last 1000 characters of the error text
MAX_WIDE = 2                   # wide repeats (unbounded, or more than WIDE_HI) one pattern may hold
WIDE_HI = 100
MAX_WORDS = 20
MAX_WORD = 200
MAX_NOTICE = 300
SURFACES = ("chat", "connect", "provider", "setup", "slicer", "study", "update", "any")
OSES = ("windows", "darwin", "linux")
IDENT = re.compile(r"^[a-z][a-z0-9_]{0,47}\Z")                   # a remedy id (telemetry.IDENT)
NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,47}\Z")               # adapter, software, step and error-class names
SKILL = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\Z")               # form/guidance _NAME
GUIDE_REL = re.compile(r"^(SKILL\.md|references/[a-z0-9-]+\.md)\Z")
VERSION = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,4}\Z")
SHA = re.compile(r"^[0-9a-f]{64}\Z")
PACK_FILE = re.compile(r"^pack-([0-9a-f]{12,64})\.json\.gz\Z")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}\Z")
TAG = re.compile(r"^v?\d{1,4}\.\d{1,4}\.\d{1,4}\Z")
MODULES_TAG = re.compile(r"^[a-z0-9][a-z0-9._-]{0,47}\Z")
CLASS = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,47}\Z")


class LiveError(ValueError):
    """Why Live content was refused: `why` is a short code shown in the status (bad_signature, expired, ...)."""

    def __init__(self, why: str, detail: str = ""):
        super().__init__(detail or why)
        self.why = why


# ---- versions and times ---------------------------------------------------------------------------------------------

def vt(v: str) -> tuple:
    """(1, 1, 0) for "1.1.0", "v1.1.0" and "1.1.0-dev": the numbers only."""
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", str(v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else ()


def is_dev(v: str) -> bool:
    return bool(re.search(r"[-_.+]?dev", str(v or ""), re.I))


def app_range(r) -> dict | None:
    """{"min", "below"} with both versions plain X.Y.Z and min below `below`; None otherwise."""
    if not isinstance(r, dict):
        return None
    lo, hi = r.get("min"), r.get("below")
    if not (isinstance(lo, str) and VERSION.match(lo) and isinstance(hi, str) and VERSION.match(hi)):
        return None
    if vt(lo) >= vt(hi):
        return None
    return {"min": lo, "below": hi}


def in_range(version: str, r: dict | None) -> bool:
    v = vt(version)
    return bool(r and v) and vt(r["min"]) <= v < vt(r["below"])


def parse_time(s) -> float | None:
    if not isinstance(s, str) or len(s) > 40:
        return None
    try:
        t = _dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=_dt.timezone.utc)
    return t.timestamp()


# ---- the index ------------------------------------------------------------------------------------------------------

def _sig_ok(body: bytes, sigs, keys: tuple[str, ...]) -> bool:
    from ..modules import ed25519
    if not isinstance(sigs, list) or not keys:
        return False
    for s in sigs[:8]:
        if not isinstance(s, dict) or not isinstance(s.get("sig"), str) or not isinstance(s.get("key"), str):
            continue
        for k in keys:
            if key_id(k) != s["key"].lower():
                continue
            try:
                if ed25519.verify(bytes.fromhex(k), body, bytes.fromhex(s["sig"])):
                    return True
            except ValueError:
                continue
    return False


def verify_index(envelope, keys: tuple[str, ...], now: float, min_serial: int = 0) -> dict:
    """The index body when its signature verifies with one of `keys`, it is a Live index, its serial is not below
    min_serial (no rollback) and it has not expired; LiveError otherwise."""
    if not keys:
        raise LiveError("no_key")
    if not isinstance(envelope, dict):
        raise LiveError("parse", "The index is not a signed envelope.")
    body = envelope.get("body")
    if not isinstance(body, str) or len(body.encode("utf-8")) > INDEX_MAX:
        raise LiveError("parse", "The index body is missing or too large.")
    if not _sig_ok(body.encode("utf-8"), envelope.get("sigs"), keys):
        raise LiveError("bad_signature")
    try:
        d = json.loads(body)
    except ValueError:
        raise LiveError("parse", "The index body is not JSON.") from None
    if not isinstance(d, dict) or d.get("kind") != INDEX_KIND:
        raise LiveError("wrong_kind")
    schema, serial = d.get("schema"), d.get("serial")
    if not isinstance(schema, int) or isinstance(schema, bool) or schema < 1:
        raise LiveError("parse", "The index has no schema.")
    if not isinstance(serial, int) or isinstance(serial, bool) or serial < 0:
        raise LiveError("parse", "The index has no serial.")
    if serial < int(min_serial or 0):
        raise LiveError("rollback", f"Serial {serial} is below {min_serial}, already seen here.")
    issued, expires = parse_time(d.get("issued")), parse_time(d.get("expires"))
    if issued is None or expires is None or expires <= issued:
        raise LiveError("parse", "The index has no valid issued and expires times.")
    if now >= expires:
        raise LiveError("expired")
    if issued > now + 2 * 86400:                          # a clock two days behind still reads it
        raise LiveError("parse", "The index was issued in the future.")
    revoked = [x for x in (d.get("revoked") or []) if isinstance(x, str) and SHA.match(x)] \
        if isinstance(d.get("revoked"), list) else []
    packs = [e for e in (_entry(x) for x in (d.get("packs") or [])[:64]) if e] if isinstance(d.get("packs"), list) else []
    notice = actions.plain(d.get("notice") or "", MAX_NOTICE) or ""
    return {"schema": schema, "serial": serial, "issued": d["issued"], "expires": d["expires"],
            "issued_t": issued, "expires_t": expires, "packs": packs, "revoked": revoked, "notice": notice}


def _entry(e) -> dict | None:
    if not isinstance(e, dict):
        return None
    r = app_range(e.get("app"))
    sha, size, url, ps = e.get("sha256"), e.get("size"), e.get("url"), e.get("pack_schema", 1)
    if r is None or not (isinstance(sha, str) and SHA.match(sha)):
        return None
    if not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= PACK_MAX:
        return None
    if not isinstance(ps, int) or isinstance(ps, bool) or ps < 1:
        return None
    m = PACK_FILE.match(url) if isinstance(url, str) else None   # a file name beside the index's packs folder only
    if not m or not sha.startswith(m.group(1)):
        return None
    try:
        rollout = int(e.get("rollout", 100))
    except (TypeError, ValueError):
        return None
    return {"app": r, "pack_schema": ps, "sha256": sha, "size": size, "url": url, "rollout": max(0, min(100, rollout))}


def select(index: dict, version: str, pack_schema: int = PACK_SCHEMA, bucket=None) -> dict | None:
    """The first entry whose app range holds this version and whose pack schema this reader knows, not revoked and
    (with a rollout below 100) taking this copy's bucket. bucket(sha) -> 0..99 for this install, never sent."""
    for e in index.get("packs") or []:
        if not in_range(version, e["app"]) or e["pack_schema"] > pack_schema or e["sha256"] in index.get("revoked", []):
            continue
        if e["rollout"] < 100 and (bucket is None or bucket(e["sha256"]) >= e["rollout"]):
            continue
        return e
    return None


# ---- a pack ---------------------------------------------------------------------------------------------------------

def open_pack(raw: bytes, entry: dict) -> dict:
    """The pack body: the fetched bytes must have the index's SHA-256 and size, unpack to at most PACK_MAX, be a Live
    pack, and name the same app range as the index entry."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) != entry["size"]:
        raise LiveError("hash_mismatch", "The pack's size is not the index's.")
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise LiveError("hash_mismatch")
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(bytes(raw))) as g:
            data = g.read(PACK_MAX + 1)
    except (OSError, EOFError):
        raise LiveError("parse", "The pack is not gzip.") from None
    if len(data) > PACK_MAX:
        raise LiveError("too_large")
    try:
        d = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise LiveError("parse", "The pack is not JSON.") from None
    if not isinstance(d, dict) or d.get("kind") != PACK_KIND:
        raise LiveError("wrong_kind")
    if app_range(d.get("app")) != entry["app"]:
        raise LiveError("parse", "The pack's app range is not the index's.")
    if not isinstance(d.get("serial"), int) or isinstance(d.get("serial"), bool):
        raise LiveError("parse", "The pack has no serial.")
    return d


def pack_bytes(body: dict) -> bytes:
    """A pack body as the publisher writes it: compact JSON, gzip with a fixed time (the same body, the same bytes)."""
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=9) as g:
        g.write(raw)
    return buf.getvalue()


# ---- section checks -------------------------------------------------------------------------------------------------

def _names(v, pat=NAME, cap: int = 40) -> list[str] | None:
    if v is None:
        return []
    if not isinstance(v, list) or len(v) > cap or not all(isinstance(x, str) and pat.match(x) for x in v):
        return None
    return list(v)


def _words(v) -> list[str] | None:
    if v is None:
        return []
    if not isinstance(v, list) or len(v) > MAX_WORDS:
        return None
    out = []
    for w in v:
        s = actions.plain(w, MAX_WORD)
        if not s:
            return None
        out.append(s.lower())
    return out


try:
    import re._parser as _sp                              # Python 3.11+
except ImportError:                                       # pragma: no cover - 3.10
    import sre_parse as _sp                               # type: ignore[no-redef]

_REPEATS = {_sp.MAX_REPEAT, _sp.MIN_REPEAT} | ({_sp.POSSESSIVE_REPEAT} if hasattr(_sp, "POSSESSIVE_REPEAT") else set())
# backreferences, lookaround, conditionals, and atomic groups and possessive repeats (Python 3.11+): the last two
# were not walked into, so (?>(a+)+b) carried a nested repeat past the check
_BANNED = {_sp.GROUPREF, _sp.GROUPREF_EXISTS, _sp.ASSERT, _sp.ASSERT_NOT} \
    | {getattr(_sp, n) for n in ("GROUPREF_IGNORE", "ATOMIC_GROUP", "POSSESSIVE_REPEAT") if hasattr(_sp, n)}


def _walk(items):
    """Every (op, arg) in a parsed pattern, depth first."""
    for op, arg in items:
        yield op, arg
        if op in _REPEATS:
            yield from _walk(list(arg[2]))
        elif op is _sp.SUBPATTERN:
            yield from _walk(list(arg[-1]))
        elif op is _sp.BRANCH:
            for sub in arg[1]:
                yield from _walk(list(sub))
        elif op in (_sp.ASSERT, _sp.ASSERT_NOT):
            yield from _walk(list(arg[1]))


def _many(hi) -> bool:
    return hi == _sp.MAXREPEAT or hi > 1


def safe_regex(pattern) -> re.Pattern | None:
    """The pattern compiled (case-insensitive) when it is short and cannot backtrack badly: no backreference, no
    lookaround, no conditional, no atomic group or possessive repeat, no bound above 1000, no repeat inside a repeat
    or around an alternation, and at most MAX_WIDE wide repeats (+, *, {n,} or a bound above WIDE_HI) in the whole
    pattern: each one more multiplies the work by the length of the text (.*.*.*.*.*z ran for minutes on 4000
    characters; two take about half a second on the MAX_REGEX_TEXT the matcher gives it). None otherwise; the
    publisher's lint is this same function."""
    if not isinstance(pattern, str) or not pattern or len(pattern) > MAX_REGEX:
        return None
    try:
        tree = _sp.parse(pattern, re.IGNORECASE)
    except (re.error, RecursionError, OverflowError):
        return None
    wide = 0
    for op, arg in _walk(list(tree)):
        if op in _BANNED:
            return None
        if op in _REPEATS:
            lo, hi, sub = arg
            if hi != _sp.MAXREPEAT and hi > 1000:
                return None
            if hi == _sp.MAXREPEAT or hi > WIDE_HI:
                wide += 1
                if wide > MAX_WIDE:
                    return None
            if _many(hi):
                for op2, arg2 in _walk(list(sub)):
                    if (op2 in _REPEATS and _many(arg2[1])) or op2 is _sp.BRANCH:
                        return None
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error:
        return None


def remedy(r) -> dict | None:
    """One remedy, cleaned; None when it is not one this version can show safely."""
    if not isinstance(r, dict):
        return None
    rid, mode, m = r.get("id"), r.get("mode", "fallback"), r.get("match")
    if not (isinstance(rid, str) and IDENT.match(rid)) or mode not in ("override", "fallback") or not isinstance(m, dict):
        return None
    match = {}
    for k, pat in (("surface", NAME), ("adapter", NAME), ("step", NAME), ("software", NAME), ("error_class", CLASS)):
        got = _names(m.get(k), pat)
        if got is None:
            return None
        match[k] = got
    osl = _names(m.get("os"))
    if osl is None or any(o not in OSES for o in osl):
        return None
    match["os"] = osl
    for k in ("any", "all"):
        got = _words(m.get(k))
        if got is None:
            return None
        match[k] = got
    if m.get("app") is not None:
        rng = app_range(m["app"])
        if rng is None:
            return None
        match["app"] = rng
    if m.get("regex") not in (None, ""):
        if safe_regex(m["regex"]) is None:
            return None
        match["regex"] = m["regex"]
    # a remedy always says what it matches: never every error of a surface
    if not (match["any"] or match["all"] or match.get("regex") or match["error_class"]):
        return None
    msg, hint = actions.plain(r.get("message"), MAX_MESSAGE), actions.plain(r.get("hint", ""), MAX_HINT)
    if not msg or hint is None:
        return None
    until = r.get("until")
    if until is not None and not (isinstance(until, str) and DAY.match(until)):
        return None
    kind = r.get("kind", "")
    out = {"id": rid, "mode": mode, "match": match, "message": msg, "hint": hint,
           "kind": kind if isinstance(kind, str) and NAME.match(kind or "x") else "",
           "action": actions.validate(r.get("action")) if r.get("action") is not None else None}
    if until:
        out["until"] = until
    return out


def remedies(v) -> list[dict]:
    if not isinstance(v, list) or len(v) > MAX_REMEDIES:
        raise LiveError("parse", f"remedies must be a list of at most {MAX_REMEDIES}.")
    out, seen = [], set()
    for r in v:
        c = remedy(r)
        if c and c["id"] not in seen:
            seen.add(c["id"])
            out.append(c)
    return out


def guidance(v, bundled=None) -> dict:
    """{"<skill>/<rel>": text}. bundled(skill, rel) -> bytes | None gives the file this build ships; a file whose
    base_sha256 is not that file's hash was written against another build and is left out, as is a file of a skill
    this build does not have unless the pack brings that skill's SKILL.md."""
    from .. import guidance as g
    files = v.get("files") if isinstance(v, dict) else None
    if not isinstance(files, dict) or len(files) > 400:
        raise LiveError("parse", "guidance.files must be an object.")
    bundled = bundled or _bundled
    out: dict[str, str] = {}
    for key, f in files.items():
        skill, _, rel = str(key).partition("/")
        if not SKILL.match(skill) or not GUIDE_REL.match(rel) or not isinstance(f, dict):
            continue
        text = f.get("text")
        if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_GUIDE_FILE or "\x00" in text:
            continue
        base = bundled(skill, rel)
        want = f.get("base_sha256")
        if want is not None:
            if not (isinstance(want, str) and SHA.match(want)) or base is None or hashlib.sha256(base).hexdigest() != want:
                continue
        if rel == "SKILL.md":
            try:
                fm = g.frontmatter(text)
            except ValueError:
                continue
            if fm.get("name") != skill or not fm.get("description"):
                continue
        out[f"{skill}/{rel}"] = text
    # a new skill needs its SKILL.md in the pack
    return {k: t for k, t in out.items()
            if bundled(k.split("/", 1)[0], "SKILL.md") is not None or f"{k.split('/', 1)[0]}/SKILL.md" in out}


def _bundled(skill: str, rel: str) -> bytes | None:
    from .. import guidance as g
    try:
        return g.read_bytes(skill, rel, bundled=True)
    except (KeyError, OSError):
        return None


def agent_text(v) -> dict:
    if not isinstance(v, dict):
        raise LiveError("parse", "agent_text must be an object.")
    out = {"instructions_append": "", "prompt_append": "", "adapter_append": {}}
    for k, cap in (("instructions_append", MAX_INSTRUCTIONS), ("prompt_append", MAX_PROMPT)):
        if v.get(k) not in (None, ""):
            s = actions.plain(v[k], cap, newlines=True)
            if s is None:
                raise LiveError("parse", f"agent_text.{k} is not plain text within {cap} characters.")
            out[k] = s
    ad = v.get("adapter_append") or {}
    if not isinstance(ad, dict) or len(ad) > 40:
        raise LiveError("parse", "agent_text.adapter_append must be an object.")
    for aid, text in ad.items():
        s = actions.plain(text, MAX_ADAPTER, newlines=True)
        if not (isinstance(aid, str) and NAME.match(aid)) or s is None:
            raise LiveError("parse", f"agent_text.adapter_append.{aid} is not plain text within {MAX_ADAPTER} characters.")
        out["adapter_append"][aid] = s
    return out


def materials(v) -> dict:
    """{material: {prop: record}}: every property with its value, the library's own unit, a source, an https url and
    the quote it was read from (material_data.py: no rule-of-thumb values). Materials this build does not have are
    left out."""
    from .. import material_library as ml
    from ..material_data import DATA
    patch = v.get("patch") if isinstance(v, dict) else None
    if not isinstance(patch, dict):
        raise LiveError("parse", "materials.patch must be an object.")
    out: dict = {}
    for key, rec in patch.items():
        props = rec.get("properties") if isinstance(rec, dict) else None
        if key not in DATA or not isinstance(props, dict):
            continue
        for prop, p in props.items():
            if prop not in ml.PROPERTY_UNITS or not isinstance(p, dict):
                continue
            val = p.get("value")
            if isinstance(val, bool) or not isinstance(val, (int, float)) or val != val or abs(val) > 1e12:
                continue
            if p.get("unit") != ml.PROPERTY_UNITS[prop] or not actions.plain(p.get("source"), 200) \
                    or not actions.plain(p.get("quote"), 500) or not actions.https_url(p.get("url")):
                continue
            row = {"value": val, "unit": p["unit"], "source": actions.plain(p["source"], 200),
                   "url": p["url"], "quote": actions.plain(p["quote"], 500)}
            for extra in ("condition", "converted_from"):
                if actions.plain(p.get(extra), 300):
                    row[extra] = actions.plain(p[extra], 300)
            out.setdefault(key, {})[prop] = row
    return out


def pointers(v) -> dict:
    if not isinstance(v, dict):
        raise LiveError("parse", "pointers must be an object.")
    out: dict = {}
    t = v.get("library_min_tag")
    if t is not None:
        if not (isinstance(t, str) and TAG.match(t)):
            raise LiveError("parse", "pointers.library_min_tag is not a version tag.")
        out["library_min_tag"] = t
    bad = _names(v.get("modules_bad_tags"), MODULES_TAG, 50)
    if bad is None:
        raise LiveError("parse", "pointers.modules_bad_tags must be a list of tags.")
    out["modules_bad_tags"] = bad
    return out


RECIPE_OPS = ("disable", "order", "note", "open_url")
PLATFORMS = ("darwin", "windows", "linux")


def recipes(v, pack: dict, keys: tuple[str, ...]) -> list[dict]:
    """The install recipe changes (T2): a root-signed envelope {body, sig} whose body repeats the pack's serial and app
    range (so it cannot be replayed into another pack line). Only operations that cannot add a command or a host:
    disable a method, reorder methods, replace a method's note, or point an "open" method at another page on the
    same host. An operation this version does not know is left out."""
    if not keys:
        raise LiveError("no_key", "No root key: install recipe changes are off.")
    if not isinstance(v, dict) or not isinstance(v.get("body"), str) or not isinstance(v.get("sig"), str):
        raise LiveError("parse", "recipes must be a root-signed envelope.")
    from ..modules import ed25519
    body = v["body"]
    if len(body) > 64_000:
        raise LiveError("too_large")
    ok = False
    for k in keys:
        try:
            ok = ok or ed25519.verify(bytes.fromhex(k), body.encode("utf-8"), bytes.fromhex(v["sig"]))
        except ValueError:
            pass
    if not ok:
        raise LiveError("bad_signature", "The recipes are not signed with the root key.")
    try:
        d = json.loads(body)
    except ValueError:
        raise LiveError("parse") from None
    if not isinstance(d, dict) or d.get("kind") != RECIPES_KIND or d.get("serial") != pack.get("serial") \
            or app_range(d.get("app")) is None or app_range(d.get("app")) != app_range(pack.get("app")):
        raise LiveError("wrong_kind", "The recipes belong to another pack.")
    ops = d.get("ops")
    if not isinstance(ops, list) or len(ops) > 200:
        raise LiveError("parse")
    out = []
    for o in ops:
        if not isinstance(o, dict) or o.get("op") not in RECIPE_OPS:
            continue
        sw, plat = o.get("software"), o.get("platform")
        if not (isinstance(sw, str) and NAME.match(sw)) or plat not in PLATFORMS:
            continue
        row = {"op": o["op"], "software": sw, "platform": plat}
        if o["op"] == "order":
            order = _names(o.get("order"), NAME, 20)
            if not order or len(set(order)) != len(order):
                continue
            row["order"] = order
        else:
            mid = o.get("method")
            if not (isinstance(mid, str) and NAME.match(mid)):
                continue
            row["method"] = mid
            if o["op"] == "disable":
                reason = actions.plain(o.get("reason"), 200)
                if not reason:
                    continue
                row["reason"] = reason
            elif o["op"] == "note":
                note = actions.plain(o.get("note"), 400)
                if note is None:
                    continue
                row["note"] = note
            elif o["op"] == "open_url":
                if not actions.allowed_url(o.get("url")):
                    continue
                row["url"] = o["url"]
        out.append(row)
    return out


SECTIONS = ("remedies", "guidance", "agent_text", "materials", "pointers", "recipes")


def sections(pack: dict, root_keys: tuple[str, ...] = (), bundled=None) -> tuple[dict, dict]:
    """({section: cleaned}, {section: why it was dropped}). A section that fails is dropped alone."""
    got, dropped = {}, {}
    for name in SECTIONS:
        if name not in pack or pack[name] is None:
            continue
        try:
            if name == "remedies":
                got[name] = remedies(pack[name])
            elif name == "guidance":
                got[name] = guidance(pack[name], bundled)
            elif name == "agent_text":
                got[name] = agent_text(pack[name])
            elif name == "materials":
                got[name] = materials(pack[name])
            elif name == "pointers":
                got[name] = pointers(pack[name])
            elif name == "recipes":
                got[name] = recipes(pack[name], pack, root_keys)
        except LiveError as e:
            dropped[name] = e.why
        except Exception as e:                            # noqa: BLE001 - one bad section never takes the others
            dropped[name] = type(e).__name__
    return got, dropped
