"""What Settings › Modules and Settings › About › Licences show.

    module(row, cfg)   the module half of an installer survey row: label, purpose, size, state
                       (missing | installing | ready | update | unavailable), kind
    licences()         the Licences view: Form Studio's own licence, the notices in THIRD_PARTY_NOTICES.md section by
                       section, and the licence and source files the module mirror carries

The Modules page reads the survey (GET /api/install), so one request gives both the rows and their state.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import envs, lock, mirror, registry

ROOT = Path(__file__).resolve().parents[2]


def _notices_path() -> Path | None:
    # the packaged app keeps it in its form/ folder (packaging/form.spec); a checkout at its root
    for p in (Path(__file__).resolve().parents[1] / "THIRD_PARTY_NOTICES.md", ROOT / "THIRD_PARTY_NOTICES.md"):
        if p.is_file():
            return p
    return None


def size_text(n: int) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{max(1, round(n / 1e6))} MB" if n else ""


def module(row: dict, cfg: dict) -> dict | None:
    m = registry.get(row["id"])
    if m is None:
        return None
    out = {"label": m.label, "purpose": m.purpose, "kind": m.kind, "group": m.group, "noncommercial": m.noncommercial}
    if m.kind == "env":
        n = lock.size(m.id)
        if m.id == "recon.learned" and n:               # its weights come with it
            from ..recon import learned
            n += learned.WEIGHTS_BYTES
        out["size"] = size_text(n) or m.size
        out["size_bytes"] = n
        st = envs.state(m.id, cfg)
        if st == "missing" and row.get("status") == "ok":      # a source checkout that carries the libraries itself
            st = "ready"
        if st == "missing" and not lock.available(m.id):
            st = "unavailable"
        out["state"] = st
    elif m.kind == "app":
        out.update(_app(m, row, cfg))
    else:
        # a short number for the row ("200 MB"); a module in the app has none, its state says so
        hit = re.search(r"(\d[\d.,]*)\s*(MB|GB)", m.size or "")
        out["size"] = "" if m.kind == "builtin" or not hit else f"{float(hit.group(1)):g} {hit.group(2)}"
        if m.kind == "download":
            n = lock.data_size(m.id)
            out["size"] = size_text(n) if n else (f"{float(hit.group(1)):.1f} {hit.group(2)}" if hit else "")
            out["size_bytes"] = n
        out["state"] = ("ready" if row.get("status") == "ok" else
                        "update" if m.kind == "download" and row.get("status") == "warn" and row.get("version") else "missing")
        if m.kind == "builtin" and out["state"] != "ready":
            # it ships inside the app: there is nothing to download for it. A packaged app without it says so ("Not for
            # this computer"); a source checkout installs it from its row (pip), never from a download page
            from .. import installer
            out["state"] = "unavailable" if installer.frozen() else "missing"
    return out


def _tilde(p: str) -> str:
    home = str(Path.home())
    return "~" + p[len(home):] if p and len(home) > 1 and p.startswith(home) else p


def _folder_of(p: str) -> str:
    """The folder a program sits in, outside its app bundle (/Applications for /Applications/X.app/Contents/MacOS/x)."""
    parts = Path(p).parts
    for i, s in enumerate(parts):
        if s.endswith(".app"):
            return str(Path(*parts[:i])) if i else str(Path(p).parent)
    return str(Path(p).parent)


def _app(m, row: dict, cfg: dict) -> dict:
    return program(m.id, row, cfg, m.size)


def program(aid: str, row: dict, cfg: dict, size_hint: str = "") -> dict:
    """A program's row: the tested version the lock pins here, whether that copy is installed in Form Studio's folder,
    and the person's own copy (with its version) when there is one, for "use my own copy instead"."""
    from types import SimpleNamespace

    from . import apps
    m = SimpleNamespace(id=aid, size=size_hint)
    pv = lock.app_version(m.id)
    out: dict = {}
    n = lock.app_size(m.id)
    hit = re.search(r"(\d[\d.,]*)\s*(MB|GB)", m.size or "")
    out["size"] = size_text(n) if n else (f"{float(hit.group(1)):g} {hit.group(2)}" if hit else "")
    out["size_bytes"] = n
    inst = apps.installed(m.id, cfg) if pv else None
    why = ""
    if not pv:
        try:
            lock.app_platform(m.id)
        except lock.LockError as e:
            why = str(e)
    out["pinned"] = {"version": pv, "available": bool(pv), "installed": bool(inst), "why": why}
    own_path, own_version = "", ""
    if pv and (inst or row.get("status") == "ok"):      # the person's own installation, never the tested copy
        own_path = apps.own_copy(m.id, cfg, apps.finder(m.id)) or ""
        if own_path:                                     # the row's version is theirs unless the tested copy runs
            own_version = (row.get("version", "") if not inst or apps.own_on(m.id, cfg) else "") or \
                apps.own_version(m.id, own_path)
    on = apps.own_on(m.id, cfg)
    out["own"] = ({"path": _tilde(own_path), "where": _tilde(_folder_of(own_path)), "version": own_version, "on": on,
                   "key": "own." + apps.short(m.id), "tested": pv} if own_path and pv else None)
    if inst and not on:
        out["state"] = "ready"
    elif pv and apps.state(m.id, cfg) == "update" and not on:
        out["state"] = "update"
    elif row.get("status") == "ok":
        out["state"] = "own" if pv else "ready"         # no tested copy for this platform: theirs is the one
    else:
        out["state"] = "missing"
    out["compat"] = None
    if pv:                                              # the compatibility watch's verdict (form/modules/compat.py)
        try:
            from . import compat
            out["compat"] = compat.row(m.id, cfg, {"path_full": own_path, "version": own_version} if own_path else None,
                                       bool(inst))
        except Exception:                               # noqa: BLE001 (the list is optional; the page must not break)
            out["compat"] = None
    return out


def _sections(text: str) -> list[dict]:
    out, cur = [], None
    for line in text.splitlines():
        h = re.match(r"^##\s+(.*)", line)
        if h:
            cur = {"title": h.group(1).strip(), "text": ""}
            out.append(cur)
        elif cur is not None:
            cur["text"] += line + "\n"
    for s in out:
        s["text"] = s["text"].strip()
        s["names"] = [n for n in re.findall(r"^- \*\*([^*]+)\*\*", s["text"], re.M) if not n.endswith(".") and len(n) < 48]
    return out


def licences() -> dict:
    p = _notices_path()
    text = p.read_text(encoding="utf-8") if p else ""
    try:
        lk = lock.load()
        files = lock.licences(lk)
        tag = lk.get("tag", "")
    except lock.LockError:
        files, tag = [], ""
    lic = sorted({f"{f['package']} {f['version']}" for f in files if f["kind"] == "licence"})
    src = [{"name": f["name"], "package": f["package"], "version": f["version"], "url": mirror.url_of(f, tag)}
           for f in files if f["kind"] == "source"]
    return {"notices": _sections(text), "notices_found": bool(text),
            "mirror": {"repo": mirror.MIRROR_REPO, "tag": tag, "base": mirror.base_url(tag), "licence_files": len(lic),
                       "components": lic, "sources": src},
            "own": {"label": "Form Studio", "licence": "AGPL-3.0-or-later"}}
