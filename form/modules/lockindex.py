"""Module updates between app updates: a newer lock, taken only when it is meant for this app version and the compat
record says the new versions work with it.

The mirror carries an index (index_url(): index.json on the `index` branch of the mirror repository, as compat.json
is on `compat`, so its URL never changes and every earlier index stays in the branch's history) that
scripts/modules/publish_index.py publishes after each new modules tag:

    {"schema": 1, "updated": "…", "locks": [{"tag": "modules-1.1.0", "app": ">=1.2.0", "sha256": "…", "size": 123,
                                             "date": "…", "url": "…/modules-1.1.0/lock.json" (optional)}]}

The index is add-only: a published entry keeps its tag, range and SHA-256; new tags and new fields are added beside
them, and readers ignore fields they do not know, so an older app reads a newer index. `"app"` is never empty (an
empty range holds every version); a tag that serves no app version says "<0".

    check(cfg)     reads the index (at most once a day, cached; offline: nothing changes) and says what a newer lock
                   would change for this app version: each program's version from → to, with its compat verdict
    accept(cfg)    takes those program changes: the lock this copy uses becomes the shipped lock with only the allowed
                   programs replaced (<modules>/locks/accepted-<tag>.json). Their files keep the tag they live under.
    activate(cfg)  at start: uses the accepted lock only when it was accepted for exactly this app version, so an
                   app update (or an older app on the same data folder) goes back to its own shipped lock
    revert(cfg)    back to the shipped lock

Rules, so a module update never breaks an app:
  * a lock is offered only when its "app" range holds this version: an older app keeps being served the lock meant
    for it, however many newer ones exist;
  * a program changes only when verdicts.verdict(program, new version, this app version) is "works"; untested or not
    working stays where it is and the result says why;
  * module Pythons and data modules change only with an app update (they share one folder per data folder, and an
    older app on the same folder would see them change under it); a program installs side by side, by version, and
    the version an app's shipped lock pins is never deleted (form/modules/apps.py).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path

from . import lock as _lock
from . import mirror as _mirror

INDEX_BRANCH = "index"
INDEX_FILE = "index.json"
SCHEMA = 1
DAY = 24 * 3600
TIMEOUT = 8


def index_url() -> str:
    return os.environ.get("FORM_MODULES_INDEX", "").strip() or \
        f"https://raw.githubusercontent.com/{_mirror.MIRROR_REPO}/{INDEX_BRANCH}/{INDEX_FILE}"


def _dir(cfg: dict | None) -> Path:
    from . import apps
    return apps.root(cfg) / "locks"


def _get(url: str) -> bytes:
    if url.startswith("file://"):
        return Path(urllib.request.url2pathname(url[7:])).read_bytes()
    from .. import net
    req = urllib.request.Request(url, headers={"User-Agent": "form-studio"})
    with net.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()


def matches(app_version: str, spec: str) -> bool:
    """'>=1.1.0,<1.3.0' holds for app_version? A -dev or -preview build counts as its release."""
    from ..updates import parse
    v = parse(str(app_version).split("-", 1)[0])
    if v is None:
        return False
    for part in (p.strip() for p in str(spec or "").split(",")):
        if not part:
            continue
        for op in (">=", "<=", "==", ">", "<"):
            if part.startswith(op):
                w = parse(part[len(op):].strip())
                if w is None:
                    return False
                ok = {">=": v >= w, "<=": v <= w, "==": v == w, ">": v > w, "<": v < w}[op]
                if not ok:
                    return False
                break
        else:
            return False
    return True


def _tag_key(tag: str):
    from ..updates import parse
    return parse(tag.split("-", 1)[-1]) or (0,)


def choose(index: dict, app_version: str) -> dict | None:
    best = None
    for e in (index or {}).get("locks", []):
        if isinstance(e, dict) and e.get("tag") and matches(app_version, e.get("app", "")):
            if best is None or _tag_key(e["tag"]) > _tag_key(best["tag"]):
                best = e
    return best


def read_index(cfg: dict | None, force: bool = False) -> dict | None:
    d = _dir(cfg)
    cache = d / "index.json"
    try:
        c = json.loads(cache.read_text(encoding="utf-8"))
        if not force and time.time() - float(c.get("checked", 0)) < DAY:
            return c.get("index")
    except (OSError, ValueError):
        c = None
    try:
        idx = json.loads(_get(index_url()))
    except Exception:                                    # noqa: BLE001 (offline, not published yet): nothing changes
        return (c or {}).get("index")
    try:
        d.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"checked": time.time(), "index": idx}), encoding="utf-8")
    except OSError:
        pass
    return idx


def _fetch_lock(cfg: dict | None, entry: dict) -> dict:
    d = _dir(cfg)
    p = d / f"{entry['tag']}.json"
    if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == entry.get("sha256"):
        return json.loads(p.read_text(encoding="utf-8"))
    raw = _get(entry.get("url") or (_mirror.base_url(entry["tag"]) + "lock.json"))
    if hashlib.sha256(raw).hexdigest() != entry.get("sha256"):
        raise _lock.LockError(f"The lock of {entry['tag']} does not match the index's SHA-256; it was not used.")
    lk = json.loads(raw)
    bad = _lock.validate(lk)
    if lk.get("schema") not in _lock.READS or bad:
        raise _lock.LockError(f"The lock of {entry['tag']} is not one this Form Studio reads: {'; '.join(bad[:3])}")
    d.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
    return lk


def changes(base: dict, new: dict, app_version: str, plat: str | None = None) -> list[dict]:
    from . import verdicts
    plat = plat or _lock.platform_key()
    out = []
    for aid in sorted(set(base.get("apps") or {}) | set(new.get("apps") or {})):
        a = _lock.app_version(aid, plat, base)
        b = _lock.app_version(aid, plat, new)
        if not b or a == b:
            continue
        v = verdicts.verdict(aid, b, app_version)
        out.append({"id": aid, "label": _label(aid), "from": a, "to": b, "verdict": v, "allowed": v == verdicts.WORKS,
                    "kind": "program",
                    "why": "" if v == verdicts.WORKS else ("not tested with this version of Form Studio" if v ==
                                                           verdicts.UNTESTED else "known not to work with this version")})
    for mid in sorted(set(base.get("modules") or {}) | set(new.get("data") or {})):
        if _lock.digest(mid, plat, base) != _lock.digest(mid, plat, new) and _lock.digest(mid, plat, new):
            out.append({"id": mid, "label": _label(mid), "from": base.get("tag", ""), "to": new.get("tag", ""),
                        "verdict": "", "allowed": False, "kind": "python",
                        "why": "changes with the next Form Studio update, never on its own"})
    return out


def _label(i: str) -> str:
    from . import registry
    return registry.label(i, i)


def check(cfg: dict | None, force: bool = False, app_version: str | None = None) -> dict:
    from .. import __version__
    app_version = app_version or __version__
    base = _lock.read_bundled()
    out = {"app_version": app_version, "shipped": base.get("tag", ""), "using": _lock.load().get("tag", ""),
           "accepted": accepted(cfg), "offered": None, "changes": [], "allowed": [],
           "index": False, "serves": None, "state": "unknown"}
    idx = read_index(cfg, force)
    out["index"] = isinstance(idx, dict) and isinstance(idx.get("locks"), list)
    e = choose(idx or {}, app_version)
    out["serves"] = e["tag"] if e else None
    if e is None or e["tag"] == base.get("tag"):
        # "unknown" without an index (offline, not published yet); else the shipped lock is the newest for this version
        out["state"] = "up to date" if out["index"] else "unknown"
        return out
    try:
        new = _fetch_lock(cfg, e)
    except Exception as err:                             # noqa: BLE001
        out["error"] = str(err)
        return out
    ch = changes(base, new, app_version)
    out.update(offered=e["tag"], changes=ch, allowed=[c["id"] for c in ch if c["allowed"]], state="newer")
    return out


def merged(base: dict, new: dict, ids: list[str]) -> dict:
    """The shipped lock with only these programs (and what they need) taken from `new`; their files keep new's tag."""
    out = json.loads(json.dumps(base))
    names = {f["name"] for f in out.get("files", [])}
    nb = {f["name"]: f for f in new.get("files", [])}
    take: set = set()

    def add(aid):
        if aid in take or aid not in (new.get("apps") or {}):
            return
        take.add(aid)
        for need in new["apps"][aid].get("needs", []):
            add(need)
    for i in ids:
        add(i)
    for aid in take:
        a = new["apps"][aid]
        out.setdefault("apps", {})[aid] = a
        want = [*a.get("sources", []), *a.get("licences", [])]
        for pe in (a.get("platforms") or {}).values():
            want += [pe.get("file"), *pe.get("with", [])]
        for n in filter(None, want):
            f = nb.get(n)
            if f is None:
                continue
            for x in [f, *[nb[p] for p in f.get("parts") or [] if p in nb]]:
                if x["name"] not in names:
                    out["files"].append({**x, "tag": new.get("tag", "")})
                    names.add(x["name"])
    out["accepted_from"] = new.get("tag", "")
    return out


def accept(cfg: dict | None, ids: list[str] | None = None) -> dict:
    from .. import __version__
    c = check(cfg)
    if not c.get("offered"):
        return {**c, "accepted": None, "message": "No newer modules for this version."}
    allowed = [i for i in (ids or c["allowed"]) if i in c["allowed"]]
    if not allowed:
        return {**c, "accepted": None, "message": "Nothing in the newer modules is known to work with this version."}
    new = _fetch_lock(cfg, {"tag": c["offered"], **next(e for e in (read_index(cfg) or {}).get("locks", [])
                                                          if e.get("tag") == c["offered"])})
    lk = merged(_lock.read_bundled(), new, allowed)
    d = _dir(cfg)
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"accepted-{c['offered']}.json"
    p.write_text(json.dumps(lk, indent=1), encoding="utf-8")
    (d / "accepted.json").write_text(json.dumps({"tag": c["offered"], "app": __version__, "file": p.name,
                                                 "ids": allowed, "ts": time.time()}), encoding="utf-8")
    activate(cfg)
    return {**c, "accepted": {"tag": c["offered"], "ids": allowed},
            "message": "Accepted: " + ", ".join(_label(i) for i in allowed) + ". Update them under Settings › Modules."}


def accepted(cfg: dict | None) -> dict | None:
    try:
        return json.loads((_dir(cfg) / "accepted.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def activate(cfg: dict | None) -> Path | None:
    from .. import __version__
    rec = accepted(cfg)
    p = _dir(cfg) / rec["file"] if rec and rec.get("file") else None
    _lock.ACCEPTED = p if rec and rec.get("app") == __version__ and p is not None and p.is_file() else None
    return _lock.ACCEPTED


def revert(cfg: dict | None) -> dict:
    (_dir(cfg) / "accepted.json").unlink(missing_ok=True)
    _lock.ACCEPTED = None
    return {"using": _lock.load().get("tag", "")}


# ---- writing the index (scripts/modules/publish_index.py) --------------------------------------------------------

# The fields every reader since the first one relies on; a published entry never loses or changes them.
FIXED = ("tag", "app", "sha256")
_OPS = (">=", "<=", "==", ">", "<")


def entry(tag: str, app: str, raw_lock: bytes, date: str, url: str = "", **extra) -> dict:
    """One index entry for a modules tag, from the exact bytes of its published lock.json."""
    e = {"tag": tag, "app": app, "sha256": hashlib.sha256(raw_lock).hexdigest(), "size": len(raw_lock), "date": date,
         "url": url or (_mirror.MIRROR_BASE.format(tag=tag) + "lock.json")}
    e.update({k: v for k, v in extra.items() if v not in (None, "")})
    return e


def problems(index: dict) -> list[str]:
    """What would make an index unsafe for any reader, old or new."""
    if not isinstance(index, dict) or not isinstance(index.get("locks"), list):
        return ["no list of locks"]
    out = []
    if index.get("schema") != SCHEMA:
        out.append(f"schema is {index.get('schema')!r}, not {SCHEMA} (a change that is not additive is a new file)")
    seen: set = set()
    for e in index["locks"]:
        e = e if isinstance(e, dict) else {}
        t = str(e.get("tag", ""))
        if not t.startswith("modules-"):
            out.append(f"{t!r}: not a modules tag")
        if t in seen:
            out.append(f"{t}: listed twice")
        seen.add(t)
        spec = str(e.get("app") or "").strip()
        if not spec:
            out.append(f"{t}: no app range (an empty range would hold every app version)")
        elif not all(p.strip().startswith(_OPS) for p in spec.split(",")):
            out.append(f"{t}: app range {spec!r} is not a list of comparisons")
        if len(str(e.get("sha256", ""))) != 64:
            out.append(f"{t}: no SHA-256 of its lock")
    return out


def add_only(old: dict | None, new: dict) -> list[str]:
    """An index only grows: every published entry stays, with its tag, range and SHA-256 unchanged."""
    if not old:
        return []
    now = {e.get("tag"): e for e in new.get("locks", [])}
    out = []
    for e in old.get("locks", []):
        n = now.get(e.get("tag"))
        if n is None:
            out.append(f"{e.get('tag')}: would be removed")
            continue
        out += [f"{e['tag']}: {k} would change from {e.get(k)!r} to {n.get(k)!r}" for k in FIXED if e.get(k) != n.get(k)]
    return out


def merge(old: dict | None, add: list[dict], updated: str) -> dict:
    """The old index with the new entries appended; an entry already there stays as it was published."""
    locks = [dict(e) for e in (old or {}).get("locks", [])]
    have = {e.get("tag") for e in locks}
    locks += [e for e in add if e["tag"] not in have]
    locks.sort(key=lambda e: _tag_key(e["tag"]))
    rest = {k: v for k, v in (old or {}).items() if k not in ("schema", "updated", "repo", "locks")}
    return {"schema": SCHEMA, "updated": updated, "repo": _mirror.MIRROR_REPO, **rest, "locks": locks}
