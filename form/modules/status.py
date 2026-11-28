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
    else:
        # a short number for the row ("200 MB"); a module in the app has none, its state says so
        hit = re.search(r"(\d[\d.,]*)\s*(MB|GB)", m.size or "")
        out["size"] = "" if m.kind == "builtin" or not hit else f"{float(hit.group(1)):g} {hit.group(2)}"
        if m.kind == "download" and hit:
            out["size"] = f"{float(hit.group(1)):.1f} {hit.group(2)}"
        out["state"] = "ready" if row.get("status") == "ok" else "missing"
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
            "own": {"label": "Form Studio", "licence": "MIT"}}
