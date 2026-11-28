"""FROZEN: the schema-1 reader of the compatibility list as Form Studio 1.2.0 ships it (form/modules/compat.py:
parse and verdict). Never edit this file. tests/test_compat_watch.py runs today's compat.json through it, so a writer
change that would break the readers already out there fails the tests."""
from __future__ import annotations

import json
import re

VERDICTS = ("works", "not_working", "untested")


class CompatError(RuntimeError):
    pass


def _s(v) -> str:
    return v if isinstance(v, str) else ("" if v is None else str(v))


def parse(data) -> dict:
    """The list in a shape this reader relies on. Unknown fields are ignored and unknown verdicts read as untested;
    anything that is not a list of entries raises CompatError."""
    if isinstance(data, (bytes, bytearray)):
        data = data.decode("utf-8")
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError as e:
            raise CompatError(f"The compatibility list is not JSON: {e}") from None
    if not isinstance(data, dict):
        raise CompatError("The compatibility list is not an object.")
    try:
        schema = int(data.get("schema", 0))
    except (TypeError, ValueError):
        schema = 0
    if schema < 1:
        raise CompatError("The compatibility list has no schema number.")
    entries = []
    for e in data.get("entries") or []:
        if not isinstance(e, dict) or not e.get("program") or not e.get("version"):
            continue
        v = _s(e.get("verdict"))
        entries.append({"program": _s(e["program"]), "version": _s(e["version"]), "platform": _s(e.get("platform")),
                        "app": _s(e.get("app")), "verdict": v if v in VERDICTS else "untested",
                        "date": _s(e.get("date")), "step": _s(e.get("step")), "message": _s(e.get("message")),
                        "last_good": _s(e.get("last_good"))})
    programs = {}
    for k, p in (data.get("programs") or {}).items():
        if isinstance(p, dict):
            programs[_s(k)] = {"label": _s(p.get("label")),
                               "pinned": {_s(a): _s(v) for a, v in (p.get("pinned") or {}).items()},
                               "latest": _s(p.get("latest"))}
    fs = data.get("form_studio") if isinstance(data.get("form_studio"), dict) else {}
    return {"schema": schema, "generated": _s(data.get("generated")), "run_url": _s(data.get("run_url")),
            "form_studio": {k: _s(fs.get(k)) for k in ("stable", "previous_stable", "dev")},
            "apps": [a for a in (data.get("apps") or []) if isinstance(a, dict)],
            "programs": programs, "entries": entries,
            "history": [h for h in (data.get("history") or []) if isinstance(h, dict)]}


def _vt(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def _same(a: str, b: str) -> bool:
    """1.2.3 and "OrcaSlicer 1.2.3" and 01.02.03 are one version: compare the numbers."""
    return bool(_vt(a)) and _vt(a) == _vt(b)


def verdict(doc: dict | None, aid: str, version: str, plat: str = "", app: str = "dev") -> dict:
    """The watch's verdict on `version` of program `aid` for this Form Studio on this platform. A version the list
    does not have, or a list that is missing, is untested: never a pass that did not run."""
    out = {"verdict": "untested", "version": version, "date": "", "step": "", "message": "", "last_good": "",
           "app": app, "known": False}
    if not doc or not version:
        return out
    for e in doc.get("entries", []):
        if e["program"] == aid and e["platform"] == plat and e["app"] == app and _same(e["version"], version):
            return {**out, **{k: e[k] for k in ("verdict", "date", "step", "message", "last_good")}, "known": True}
    goods = [e for e in doc.get("entries", []) if e["program"] == aid and e["platform"] == plat and e["app"] == app
             and e.get("last_good")]
    if goods:
        out["last_good"] = goods[-1]["last_good"]
    return out
