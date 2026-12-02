"""The first modules-index reader, frozen: matches() and choose() exactly as form/modules/lockindex.py shipped them
in the smart-setup merge (be904cd6), with the version parser of that release inlined. tests/test_modules_index.py
reads every index publish_index.py builds with it, so a newer index can never break an app that has this reader.
Do not update this file when lockindex.py changes; add a v2 reader beside it instead."""
from __future__ import annotations

import re

_PRE = {"dev": -4, "a": -3, "alpha": -3, "b": -2, "beta": -2, "rc": -1, "c": -1, "pre": -1, "preview": -1}


def parse(v: str) -> tuple | None:
    m = re.fullmatch(r"[vV]?(\d+(?:\.\d+)*)(?:[-_.]?([A-Za-z]+)[-_.]?(\d*))?(?:\+.*)?", (v or "").strip())
    if not m:
        return None
    rel = [int(x) for x in m.group(1).split(".")]
    rel = (rel + [0, 0, 0, 0])[:4]
    if m.group(2):
        tag = m.group(2).lower()
        if tag in ("post", "r", "rev"):
            return (*rel, 1, int(m.group(3) or 0))
        rank = _PRE.get(tag)
        if rank is None:
            return None
        return (*rel, rank, int(m.group(3) or 0))
    return (*rel, 0, 0)


def matches(app_version: str, spec: str) -> bool:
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
    return parse(tag.split("-", 1)[-1]) or (0,)


def choose(index: dict, app_version: str) -> dict | None:
    best = None
    for e in (index or {}).get("locks", []):
        if isinstance(e, dict) and e.get("tag") and matches(app_version, e.get("app", "")):
            if best is None or _tag_key(e["tag"]) > _tag_key(best["tag"]):
                best = e
    return best
