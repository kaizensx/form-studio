"""Is a design done? One answer, computed by the server, the same for every agent.

    from form import done
    done.of(st, pid, d)      # {"done": False, "open": [{"kind": "fail", "text": "Thinnest wall: 0.4 mm", "do": ...}]}

`d` is get_project's digest (form/digest.py). A design is done only when nothing below is open:

    fail          a check or a proof row FAILs
    unchecked     no checks have run on the head revision (or they are still running)
    proof         the brief's proof sheet is being measured, is stale, or a row is UNPROVEN
    skipped       a feature did not build, or was skipped (a partial revision)
    fallback      form.craft built a feature differently from what the code asked
    export        the exports of the head are missing, stale or failed (nothing current to hand over)
    timed_out     a check or the proof ran out of time
    critique      a briefed design has no critique pass on its head revision

The in-app chat gate (form/chat.py) and verify(project) read this; an agent reports every open item before it says
the design is done. Plain data: no kernel.
"""
from __future__ import annotations

import json
import re

KINDS = ("fail", "unchecked", "proof", "skipped", "fallback", "export", "timed_out", "critique", "lost")

_DO = {
    "fail": "fix it (edit_design), or say plainly that it fails and what that means",
    "unchecked": "run_pipeline(project) or get_job, then read the checks",
    "proof": "verify(project) waits for the proof; an UNPROVEN row is not a pass: say so",
    "skipped": "repair_feature, or name the feature that is missing in the reply",
    "fallback": "fix the feature, or tell the person what was built instead",
    "export": "run_pipeline(project) makes the exports of this revision",
    "timed_out": "say which check did not finish; a smaller or simpler design finishes",
    "critique": "critique(project) records a pass",
    "lost": "call the tool again with a smaller result (verbose=False), or read get_project",
}


def _item(kind: str, text: str) -> dict:
    return {"kind": kind, "text": text, "do": _DO[kind]}


def of(st, pid: str, d: dict | None = None) -> dict:
    """{"done": bool, "open": [{"kind", "text", "do"}]} for a design, from its digest d (computed when not given)."""
    if d is None:
        from .digest import digest
        d = digest(st, pid)
    out: list = []
    for b in d.get("blocking") or []:
        if not str(b).startswith("Partial build"):
            out.append(_item("fail", str(b)))
    if d.get("verdict") == "UNCHECKED":
        out.append(_item("unchecked", f"no checks have run on r{d.get('head', 0):02d}"))
    proof = d.get("proof")
    if isinstance(proof, dict):
        if proof.get("pending"):
            out.append(_item("proof", "the brief's proof sheet is still being measured"))
        elif proof.get("stale"):
            out.append(_item("proof", "the brief's proof sheet has not been measured for this revision"))
        for r in proof.get("rows") or []:
            if isinstance(r, dict) and str(r.get("status")).upper() == "UNPROVEN":
                why = str(r.get("why") or "")
                kind = "timed_out" if "too large to prove" in why or "time" in why.lower() else "proof"
                out.append(_item(kind, f"UNPROVEN: {r.get('requirement', r.get('id', 'requirement'))}"
                                       + (f" ({why})" if why else "")))
    part = d.get("partial") or {}
    if isinstance(part, dict):
        if part.get("failed"):
            out.append(_item("skipped", f"feature {part['failed']} did not build"))
        for f in part.get("skipped") or []:
            out.append(_item("skipped", f"feature {f.get('feature', f) if isinstance(f, dict) else f} was skipped"))
    fb = (d.get("craft_fallbacks") or {}).get("notes") if isinstance(d.get("craft_fallbacks"), dict) else None
    for n in (fb or [])[:6]:
        out.append(_item("fallback", str(n)[:200]))
    try:
        p = st.load(pid)
        status = st.status(p)
    except Exception:                                # noqa: BLE001 - a view: what cannot be read is not invented
        p, status = None, {}
    ex = status.get("exports") or {}
    if ex and ex.get("state") in ("missing", "stale", "failed"):
        out.append(_item("export", f"the exports of r{d.get('head', 0):02d} are {ex['state']}"))
    for node in ("checks", "exports"):
        e = (status.get(node) or {}).get("error")
        if e and ("timeout" in json.dumps(e, default=str).lower() or "timed out" in json.dumps(e, default=str).lower()):
            out.append(_item("timed_out", f"{node} timed out on r{d.get('head', 0):02d}"))
    if p is not None:
        from .staged import needs_critique
        c = needs_critique(p)
        if c:
            out.append(_item("critique", c))
    seen, uniq = set(), []
    for o in out:
        k = (o["kind"], o["text"])
        if k not in seen:
            seen.add(k)
            uniq.append(o)
    return {"done": not uniq, "open": uniq}


def line(o: dict) -> str:
    """One open item as a line the gate sends."""
    return f"- {o['kind']}: {o['text']} ({o['do']})"


_EVIDENCE = re.compile(r"\s*\[[^\]]*\]\s*$")


def say(o: dict | str) -> str:
    """One open item in words, for the person: what it is, its measured value against its limit, and that it is open
    ("Fails: Thinnest wall 0.40 mm (min 1.20 mm)"), never a check id or a kind ("FAIL c1", "unchecked: ..."). A
    string is a FAIL row (verdict blocking line)."""
    if isinstance(o, str):
        o = {"kind": "fail", "text": o}
    kind, text = o.get("kind", ""), _EVIDENCE.sub("", str(o.get("text") or "")).strip()
    if kind == "fail":
        label, _, value = text.partition(":")
        label, value = label.strip(), value.strip()
        return "Fails: " + label + ((", " if value.startswith("measured") else " ") + value if value else "")
    if text.upper().startswith("UNPROVEN:"):
        text = "not proven: " + text.split(":", 1)[1].strip()
    if kind == "unchecked" and text.startswith("no checks have run"):
        text = "checks have not run" + text[len("no checks have run"):] + " yet"
    if kind == "timed_out" and not text.lower().startswith(("did not", "the ")):
        text = text.replace(" timed out", " did not finish (timed out)")
    return text[:1].upper() + text[1:]


def acknowledged(item: dict, reply: str) -> bool:
    """Does the reply state this open item? Its kind's word, or the item's own label, in the reply."""
    low = (reply or "").lower()
    words = {"fail": ("fail",), "unchecked": ("not checked", "unchecked", "checks have not", "no checks"),
             "proof": ("unproven", "not proven", "not measured", "proof"),
             "skipped": ("skipped", "did not build", "missing", "deferred", "left out"),
             "fallback": ("fallback", "instead", "could not", "simplified"),
             "export": ("export",), "timed_out": ("timed out", "time out", "ran out of time", "did not finish"),
             "critique": ("critique",), "lost": ("lost", "too large", "truncated"),
             # form/selfcheck.py: parts with no joint, a fit with no clearance, a hand part with no grip
             "completeness": ("joint", "locat", "clearance", "gap", "grip", "knurl", "flute", "texture")
             }.get(item.get("kind"), ())
    if not words:                                     # a kind this list does not know: the item's own opening words
        head = " ".join(re.findall(r"[a-z0-9]+", str(item.get("text") or "").lower())[:3])
        return bool(head) and head in " ".join(re.findall(r"[a-z0-9]+", low))
    if item["kind"] == "fail":
        label = item["text"].split(":")[0].strip().lower()
        return bool(label) and label in low and any(w in low for w in ("fail", "does not", "doesn't", "not pass"))
    return any(w in low for w in words)
