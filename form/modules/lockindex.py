"""Module updates between app updates: a newer lock, taken only when it is meant for this app version and the compat
record says the new versions work with it.

The mirror carries an index (INDEX_URL: the release "modules-index" of the mirror repository, file index.json) that
the owner publishes next to each new modules tag:

    {"schema": 1, "locks": [{"tag": "modules-1.1.0", "app": ">=1.1.0,<1.3.0", "sha256": "…", "size": 123,
                             "url": "…/modules-1.1.0/lock.json" (optional)}]}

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

INDEX_TAG = "modules-index"
DAY = 24 * 3600
TIMEOUT = 8


def index_url() -> str:
    return os.environ.get("FORM_MODULES_INDEX", "").strip() or \
        "https://github.com/" + _mirror.MIRROR_REPO + f"/releases/download/{INDEX_TAG}/index.json"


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
           "accepted": accepted(cfg), "offered": None, "changes": [], "allowed": []}
    idx = read_index(cfg, force)
    e = choose(idx or {}, app_version)
    if e is None or e["tag"] == base.get("tag"):
        return out
    try:
        new = _fetch_lock(cfg, e)
    except Exception as err:                             # noqa: BLE001
        out["error"] = str(err)
        return out
    ch = changes(base, new, app_version)
    out.update(offered=e["tag"], changes=ch, allowed=[c["id"] for c in ch if c["allowed"]])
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
