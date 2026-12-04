"""Security advisories for the versions in use: the libraries of every module Python installed here, looked up on OSV
(https://osv.dev), the open vulnerability database.

    check(cfg, force=False)    at most once a day (cached in <modules>/advisories.json), and only when asked: the
                               Updates & network page, or the daily update check. Offline: the last answer, or none.

What is sent: one POST to api.osv.dev/v1/querybatch with package names and versions (the pins every copy of this
Form Studio version carries, the same for everyone), then one GET per advisory found. Nothing about this computer,
its designs or its paths.

Each advisory: {"id", "package", "version", "modules", "summary", "severity", "fixed", "action"}. The action says how
it is fixed for this person: a newer Form Studio whose modules carry a fixed version ("update"), or that no release
carries the fix yet ("wait"). A module Python's libraries change only with a Form Studio update (form/modules/lockindex.py).
Programs (slicers, Blender, ...) have no common advisory database; the compatibility watch's upstream radar follows
their advisories for the owner.
"""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

OSV_BATCH = "https://api.osv.dev/v1/querybatch"
OSV_VULN = "https://api.osv.dev/v1/vulns/"
DAY = 24 * 3600
FILE = "advisories.json"
TIMEOUT = 10


def packages(cfg: dict | None) -> dict[tuple[str, str], list[str]]:
    """(package, version) -> [module ids] for every module Python installed here, from the lock it was built with."""
    from . import envs, lock, registry
    out: dict[tuple[str, str], list[str]] = {}
    for m in registry.MODULES:
        if m.kind != "env" or envs.python(m.id, cfg) is None:
            continue
        try:
            files = lock.module_files(m.id)
        except lock.LockError:
            continue
        for f in files:
            if f.get("kind") == "wheel" and f.get("package") and f.get("version"):
                out.setdefault((f["package"], f["version"]), []).append(m.id)
    return out


def _post(url: str, body: bytes) -> bytes:
    from .. import net
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "form-studio"})
    with net.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()


def _get(url: str) -> bytes:
    from .. import net
    with net.urlopen(urllib.request.Request(url, headers={"User-Agent": "form-studio"}), timeout=TIMEOUT) as r:
        return r.read()


def _vt(v: str) -> tuple:
    import re
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def lookup(pkgs: dict, post=_post, get=_get) -> list[dict]:
    keys = sorted(pkgs)
    if not keys:
        return []
    body = json.dumps({"queries": [{"package": {"name": n, "ecosystem": "PyPI"}, "version": v} for n, v in keys]})
    res = json.loads(post(OSV_BATCH, body.encode()).decode("utf-8")).get("results") or []
    out = []
    for (name, ver), r in zip(keys, res):
        for hit in (r or {}).get("vulns") or []:
            vid = hit.get("id", "")
            try:
                v = json.loads(get(OSV_VULN + vid).decode("utf-8"))
            except Exception:                            # noqa: BLE001 (the id alone is still worth showing)
                v = {"id": vid}
            fixed = sorted({ev["fixed"] for a in v.get("affected") or [] for rg in a.get("ranges") or []
                            for ev in rg.get("events") or [] if "fixed" in ev}, key=_vt)
            sev = ((v.get("database_specific") or {}).get("severity") or
                   next((s.get("score") for s in v.get("severity") or []), "") or "")
            out.append({"id": vid, "aliases": v.get("aliases") or [], "package": name, "version": ver,
                        "modules": pkgs[(name, ver)], "summary": v.get("summary") or (v.get("details") or "")[:240],
                        "severity": str(sev), "fixed": fixed, "url": f"https://osv.dev/vulnerability/{vid}"})
    return out


def _actions(items: list[dict], app_update: dict | None) -> list[dict]:
    for a in items:
        if app_update and app_update.get("available"):
            a["action"] = "update"
            a["action_text"] = f"Update to Form Studio {app_update.get('latest')}; its modules may carry the fix."
        elif a["fixed"]:
            a["action"] = "wait"
            a["action_text"] = (f"Fixed in {a['package']} {a['fixed'][0]}. A Form Studio update brings it; none is "
                                "out yet.")
        else:
            a["action"] = "wait"
            a["action_text"] = "No fixed version is published yet."
    return items


def check(cfg: dict, force: bool = False, app_update: dict | None = None, post=_post, get=_get) -> dict:
    from . import apps
    p = apps.root(cfg) / FILE
    pkgs = packages(cfg)
    try:
        c = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        c = None
    same = c is not None and c.get("packages") == sorted(f"{n}=={v}" for n, v in pkgs)
    if c is not None and same and not force and time.time() - float(c.get("checked", 0)) < DAY:
        return {**c, "items": _actions(c.get("items", []), app_update), "cached": True}
    try:
        items = lookup(pkgs, post, get)
    except Exception as e:                               # noqa: BLE001 (offline: the last answer, said to be old)
        from .. import net
        base = c or {"items": [], "checked": 0}
        return {**base, "items": _actions(base.get("items", []), app_update), "cached": True,
                "error": net.plain_error(e, "osv.dev")}
    out = {"checked": time.time(), "packages": sorted(f"{n}=={v}" for n, v in pkgs), "items": items,
           "looked_up": len(pkgs)}
    try:
        Path(p).parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    except OSError:
        pass
    return {**out, "items": _actions(items, app_update), "cached": False}
