"""Verdicts: what a tool result says about a design, read the same way whatever tool produced it.

A tool result that reports checks leads with two keys (form/digest.py):

    verdict   "FAIL" | "WARN" | "PASS" | "UNCHECKED"   the worst check status (UNCHECKED: no checks have run)
    blocking  ["Thinnest wall: 0.00 mm [computed]", ...] one line per FAIL row, empty when nothing fails

The chat's end-of-run gate (form/chat.py) reads tool results with `fails()`: it takes `verdict`/`blocking` where a
result has them, and otherwise finds the FAIL rows itself, in any of the shapes results use: digest check lines
("FAIL  label: value  [evidence]"), check dicts ({"status": "FAIL", "label", "value"}), and a proof sheet when one is
present ({"proof": {"rows"|"checks"|"claims": [{"verdict"|"status": "FAIL", ...}]}}). Nothing here knows a check by
name: a new check, or a new proof row, is gated the moment it reports FAIL.
"""
from __future__ import annotations

import json
import re

ORDER = ("PASS", "WARN", "FAIL")
_LINE = re.compile(r"^\s*FAIL\s+(.+?)\s*$")


def of_checks(checks: list) -> tuple[str, list[str]]:
    """(verdict, blocking) of a check list: rows as dicts ({"status", "label", "value", "evidence"}) or as digest
    lines ("FAIL  label: value  [evidence]")."""
    worst, blocking, seen = None, [], False
    for c in checks or []:
        st, text = _row(c)
        if st is None:
            continue
        seen = True
        if st in ORDER and (worst is None or ORDER.index(st) > ORDER.index(worst)):
            worst = st
        if st == "FAIL":
            blocking.append(text)
    if not seen:
        return "UNCHECKED", []
    return worst or "PASS", blocking


def _row(c) -> tuple[str | None, str]:
    if isinstance(c, str):
        m = re.match(r"^\s*(PASS|WARN|FAIL|N/A)\s+(.+?)\s*$", c)
        return (m.group(1), m.group(2)) if m else (None, c)
    if isinstance(c, dict):
        st = str(c.get("verdict") or c.get("status") or "").upper() or None
        # a row in words: a proof row's requirement, what was measured and what was wanted ("walls at least 2 mm:
        # measured 1.5 mm thinnest of 10 samples (wanted at least 2 mm)"), never its id alone ("c1": the reply gate
        # named rows so); a check with a limit says it beside its value ("Thinnest wall: 0.40 mm (min 1.20 mm)")
        label = (c.get("label") or c.get("claim") or c.get("requirement") or c.get("text") or c.get("id")
                 or "check")
        value = c.get("value")
        if value in (None, "") and c.get("measured") not in (None, ""):
            value = f"measured {c['measured']}"
        lim = c.get("limit") or ((c.get("why") or c.get("tolerance")) if c.get("requirement") else None)
        if value not in (None, "") and lim and st in ("FAIL", "WARN"):
            value = f"{value} ({lim})"
        ev = c.get("evidence")
        return st, f"{label}: {value}" + (f" [{ev}]" if ev else "") if value not in (None, "") else str(label)
    return None, ""


def lead(result: dict) -> dict:
    """The result with `verdict` and `blocking` as its first keys, from its `checks` (and its proof sheet when it has
    one). A result without checks gets verdict UNCHECKED."""
    rows = list(result.get("checks") or [])
    proof = result.get("proof")
    if isinstance(proof, dict):
        rows += _proof_rows(proof)
    v, b = of_checks(rows)
    part = result.get("partial") or {}
    if isinstance(part, dict) and part.get("failed"):
        b = b + [f"Partial build: {part['failed']} did not build"]
        v = "FAIL"
    rest = {k: x for k, x in result.items() if k not in ("verdict", "blocking")}
    return {"verdict": v, "blocking": b, **rest}


def _proof_rows(proof: dict) -> list:
    for k in ("rows", "checks", "claims", "items"):
        if isinstance(proof.get(k), list):
            return proof[k]
    return []


def _objects(text: str) -> list:
    """Every JSON value in a tool result's text (results are one JSON document, or JSON after a line of prose)."""
    text = (text or "").strip()
    if not text:
        return []
    try:
        return [json.loads(text)]
    except ValueError:
        pass
    out, dec, i = [], json.JSONDecoder(), 0
    while True:
        j = min([x for x in (text.find("{", i), text.find("[", i)) if x >= 0], default=-1)
        if j < 0:
            return out
        try:
            obj, end = dec.raw_decode(text, j)
            out.append(obj)
            i = end
        except ValueError:
            i = j + 1


def fails(text: str) -> list[dict]:
    """[{"project": id | None, "rows": [blocking line, ...], "verdict": str}] for every report of checks in a tool
    result's text (one per project reported). A report with no FAIL row is returned with rows=[]: it clears that
    project's earlier failures (the agent fixed them)."""
    out = []
    for obj in _objects(text):
        _walk(obj, None, out, 0)
    return out


def _walk(o, project, out: list, depth: int) -> None:
    if depth > 6:
        return
    if isinstance(o, list):
        for x in o:
            _walk(x, project, out, depth + 1)
        return
    if not isinstance(o, dict):
        return
    pid = o.get("project") if isinstance(o.get("project"), str) else project
    rev = _rev(o)
    if "verdict" in o and isinstance(o.get("blocking"), list):
        out.append({"project": pid, "verdict": str(o["verdict"]), "rows": [str(x) for x in o["blocking"]], "head": rev})
    elif isinstance(o.get("checks"), list) or isinstance(o.get("proof"), dict):
        led = lead(o)
        if led["verdict"] != "UNCHECKED":
            out.append({"project": pid, "verdict": led["verdict"], "rows": led["blocking"], "head": rev})
    for k, x in o.items():
        if k in ("checks", "blocking", "proof"):
            continue
        if isinstance(x, (dict, list)):
            _walk(x, pid, out, depth + 1)


def _rev(o: dict) -> int | None:
    """The revision a report is about ("head": 3, "rev": 3 or "r03"), or None when it does not say."""
    for k in ("head", "rev", "revision"):
        v = o.get(k)
        if isinstance(v, bool):
            continue
        if isinstance(v, int):
            return v
        if isinstance(v, str) and re.fullmatch(r"r?0*\d+", v.strip()):
            return int(v.strip().lstrip("r"))
    return None


_FAILWORD = re.compile(r"\bfail(?:s|ed|ing|ure|ures)?\b|\bdoes(?:n't| not) pass\b|\bnot pass(?:ing)?\b|n[ãa]o passa|falha",
                       re.I)
_LABEL_STOP = {"check", "checks", "the", "and", "with", "from", "this", "that", "computed", "measured"}


def acknowledged(rows: list[str], reply: str) -> bool:
    """The agent's reply states every failing row: it names the row's label, or says a word of the label and that it
    fails in the same sentence ("the wall check fails at 0.00 mm"). The word "fail" somewhere in the reply is not
    enough: a reply about a fail-safe, or one FAIL of three, does not report the others."""
    if not rows:
        return True
    text = reply or ""
    low = text.lower()
    sentences = [s for s in re.split(r"(?<=[.!?\n;:])\s+", low) if s.strip()]
    for r in rows:
        label = r.split(":")[0].strip().lower()
        if not label or label in low:
            continue
        words = [w for w in re.findall(r"[a-z][a-z\-]{3,}", label) if w not in _LABEL_STOP]
        if not any(_FAILWORD.search(s) and any(w in s for w in words) for s in sentences):
            return False
    return True


def continuation(open_fails: dict, open_items: dict | None = None) -> str:
    """The one message the gate sends when a reply ended without stating FAIL rows or open items (form/done.py)."""
    lines = []
    for pid in list(dict.fromkeys([*open_fails, *(open_items or {})])):
        lines.append(f"{pid or 'the design'}:")
        lines += [f"- FAIL {r}" for r in open_fails.get(pid) or []]
        lines += [f"- {r}" for r in (open_items or {}).get(pid) or []]
    what = "these checks FAIL" if open_fails and not open_items else (
        "these items are still open" if not open_fails else "these checks FAIL and these items are still open")
    return (f"Form Studio check before this reply ends: {what}, and your reply did not state them.\n"
            + "\n".join(lines) + "\n"
            "Fix them (change the design, then verify(project) again) or tell the person plainly, one by one, what is "
            "open and what that means for the design. Do not call the design done while anything is open. This "
            "reminder is sent once.")
