"""Project knowledge (wave P): what is known about a design besides its geometry, kept with the design.

    <project>/knowledge.json            notes, decisions, questions, measurements and references, each with its
                                        evidence class and where it came from
    <project>/knowledge/files/          files attached to the design (a datasheet, a photo, a drawing), by content hash
    <project>/knowledge/docs/<slug>.md  documents made from a template: requirements, PRD, FMEA, design review

The folder travels with the design (export, duplicate, backup and the trash move the whole project folder).

Evidence is said honestly. A note is "specified" (it has a source someone can check: the person's words, a datasheet,
a standard, a link) or "assumed". "measured" is only for what the person measured and recorded themselves, with how;
an agent can never write it (it asks with ask_measurement, and the person's answer is committed with the instrument).

overview() is what the Overview's Knowledge section and the agent read: the brief and its contract, the decisions
(recorded ones, the engine's own log, and the questions the person answered in a conversation, each with its source
line), open questions, files by kind and the design's family. search() looks across every design, its features,
parameters, knowledge, documents, files and conversations, and matches a design by what it is (describe()). It runs
on this computer; nothing is sent anywhere.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import shutil
import time
from pathlib import Path

KINDS = ("note", "decision", "question", "measurement", "reference")
EVIDENCE = ("specified", "assumed", "measured")
SOURCES = ("person", "agent", "conversation", "document", "link", "standard", "file")
SOURCE_KEYS = ("type", "ref", "quote", "conversation", "page")      # a note's source={...}; _source reads these
MAX_TEXT = 2000
MAX_NOTES = 500
MAX_FILE = 50_000_000


class KnowledgeError(ValueError):
    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint

    def public(self) -> dict:
        return {"message": str(self), "hint": self.hint}


# ── storage ──────────────────────────────────────────────────────────────────────────────────────────────
def _file(st, pid: str) -> Path:
    return st.dir(pid) / "knowledge.json"


def _folder(st, pid: str) -> Path:
    return st.dir(pid) / "knowledge"


def read(st, pid: str) -> dict:
    st.load(pid)                                   # an unknown design is a 404, not an empty store
    f = _file(st, pid)
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            raise ValueError
    except FileNotFoundError:
        doc = {}
    except (ValueError, OSError):
        bak = f.with_suffix(".json.bak")
        doc = json.loads(bak.read_text(encoding="utf-8")) if bak.exists() else {}
    doc.setdefault("schema", 1)
    doc.setdefault("notes", [])
    doc.setdefault("docs", [])
    doc.setdefault("files", [])
    return doc


def _write(st, pid: str, doc: dict) -> None:
    f = _file(st, pid)
    if f.exists():
        shutil.copyfile(f, f.with_suffix(".json.bak"))
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def _clean(text) -> str:
    t = re.sub(r"[ \t]+", " ", str(text or "")).strip()
    if not t:
        raise KnowledgeError("A note needs some text.", "Write what is known, decided or still open.")
    if len(t) > MAX_TEXT:
        raise KnowledgeError(f"That note is longer than {MAX_TEXT} characters.", "Attach a longer text as a document.")
    return t


def _evidence(evidence: str, by: str, source: dict, instrument: str) -> str:
    ev = (evidence or "").strip().lower() or ("specified" if source.get("ref") or source.get("quote") else "assumed")
    if ev not in EVIDENCE:
        raise KnowledgeError(f"Unknown evidence class “{evidence}”.", "Use specified, assumed or measured.")
    if ev == "measured":
        if by != "person":
            raise KnowledgeError("Only the person records a measurement.",
                                 "Ask them with ask_measurement; their answer is committed with how it was measured. "
                                 "Until then the value is assumed.")
        if not instrument.strip():
            raise KnowledgeError("A measurement says how it was measured.", "Name the instrument, e.g. calipers.")
    if ev == "specified" and not (source.get("ref") or source.get("quote")):
        raise KnowledgeError("A specified note names its source.",
                             "Give the datasheet, standard, link or the person's words; without one it is assumed.")
    return ev


def _source(source, by: str) -> dict:
    s = dict(source) if isinstance(source, dict) else ({"ref": str(source)} if source else {})
    kind = str(s.get("type") or ("person" if by == "person" else "agent")).lower()
    if kind not in SOURCES:
        raise KnowledgeError(f"Unknown source type “{kind}”.", "Use " + ", ".join(SOURCES) + ".")
    out = {"type": kind}
    for k in SOURCE_KEYS[1:]:
        if s.get(k):
            out[k] = str(s[k])[:400]
    return out


def add(st, pid: str, text: str, kind: str = "note", evidence: str = "", source=None, by: str = "person",
        instrument: str = "", links: list | None = None, answer: str = "") -> dict:
    """Record one piece of knowledge. by: "person" (the app) or the agent's name. Returns the note."""
    kind = (kind or "note").strip().lower()
    if kind not in KINDS:
        raise KnowledgeError(f"Unknown kind “{kind}”.", "Use " + ", ".join(KINDS) + ".")
    by = (by or "person").strip()[:60]
    src = _source(source, "person" if by == "person" else "agent")
    ev = _evidence(evidence, "person" if by == "person" else "agent", src, instrument)
    if kind == "measurement" and ev != "measured":
        kind = "note"                               # a number nobody measured is a note, never a measurement
    note = {"id": secrets.token_hex(4), "kind": kind, "text": _clean(text), "evidence": ev, "source": src, "by": by,
            "at": time.time()}
    if instrument.strip():
        note["instrument"] = instrument.strip()[:80]
    if links:
        note["links"] = [str(x)[:80] for x in links][:12]
    if kind == "question":
        note["status"] = "answered" if answer.strip() else "open"
        if answer.strip():
            note["answer"] = answer.strip()[:MAX_TEXT]
    with st.lock(pid):
        doc = read(st, pid)
        if len(doc["notes"]) >= MAX_NOTES:
            raise KnowledgeError(f"This design already holds {MAX_NOTES} notes.", "Remove old ones first.")
        doc["notes"].append(note)
        _write(st, pid, doc)
    return note


def update(st, pid: str, nid: str, by: str = "person", **fields) -> dict:
    """Change a note: text, kind, evidence, source, answer (answers a question), instrument. Evidence rules hold."""
    with st.lock(pid):
        doc = read(st, pid)
        n = next((x for x in doc["notes"] if x["id"] == nid), None)
        if n is None:
            raise KnowledgeError("No such note.", "List the knowledge to see the notes' ids.")
        who = "person" if by == "person" else "agent"
        if n["evidence"] == "measured" and who != "person":
            raise KnowledgeError("A measurement is the person's record.", "Only they change it, in Form Studio.")
        if fields.get("text") is not None:
            n["text"] = _clean(fields["text"])
        if fields.get("kind"):
            k = str(fields["kind"]).lower()
            if k not in KINDS:
                raise KnowledgeError(f"Unknown kind “{k}”.", "Use " + ", ".join(KINDS) + ".")
            n["kind"] = k
        if fields.get("source") is not None:
            n["source"] = _source(fields["source"], who)
        if fields.get("instrument") is not None:
            n["instrument"] = str(fields["instrument"]).strip()[:80]
        if fields.get("evidence") is not None or fields.get("source") is not None:
            n["evidence"] = _evidence(fields.get("evidence") or n["evidence"], who, n["source"], n.get("instrument", ""))
        if n["kind"] == "measurement" and n["evidence"] != "measured":
            n["kind"] = "note"
        if fields.get("answer") is not None:
            a = str(fields["answer"]).strip()[:MAX_TEXT]
            n["answer"], n["status"] = a, "answered" if a else "open"
            if a and who == "person":                # the person's own answer is their word: specified, by them
                n["source"], n["evidence"] = {"type": "person", "quote": a[:400]}, "specified"
                n["answered_by"] = "person"
            elif a:
                n["answered_by"] = by[:60]
        n["edited"] = time.time()
        _write(st, pid, doc)
        return n


def remove(st, pid: str, nid: str, by: str = "person") -> dict:
    with st.lock(pid):
        doc = read(st, pid)
        n = next((x for x in doc["notes"] if x["id"] == nid), None)
        if n is None:
            raise KnowledgeError("No such note.")
        if n["evidence"] == "measured" and by != "person":
            raise KnowledgeError("A measurement is the person's record.", "Only they remove it, in Form Studio.")
        doc["notes"].remove(n)
        _write(st, pid, doc)
        return {"removed": nid}


# ── files ────────────────────────────────────────────────────────────────────────────────────────────────
FILE_KINDS = {"pdf": "document", "md": "document", "txt": "document", "csv": "document", "png": "image",
              "jpg": "image", "jpeg": "image", "webp": "image", "step": "cad", "stp": "cad", "stl": "mesh",
              "3mf": "mesh", "obj": "mesh", "dxf": "drawing", "svg": "drawing", "kicad_pcb": "board"}


def attach(st, pid: str, path: str, note: str = "", by: str = "person") -> dict:
    """Copy a file the person gave into the design's knowledge (kept by content hash; the original is untouched)."""
    src = Path(path).expanduser()
    if not src.is_file():
        raise KnowledgeError(f"No such file: {path}")
    if src.stat().st_size > MAX_FILE:
        raise KnowledgeError("That file is larger than 50 MB.", "Attach a smaller copy or a link.")
    data = src.read_bytes()
    ext = src.suffix.lower().lstrip(".")
    out = _folder(st, pid) / "files" / f"{hashlib.sha256(data).hexdigest()[:16]}{('.' + ext) if ext else ''}"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        out.write_bytes(data)
    rec = {"name": src.name[:120], "stored": out.name, "kind": FILE_KINDS.get(ext, "file"), "bytes": len(data),
           "at": time.time(), "by": by[:60]}
    if note.strip():
        rec["note"] = note.strip()[:400]
    with st.lock(pid):
        doc = read(st, pid)
        doc["files"] = [f for f in doc["files"] if f["stored"] != out.name] + [rec]
        _write(st, pid, doc)
    return rec


def file_path(st, pid: str, stored: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{16}(\.[a-z0-9_]{1,10})?", stored or ""):
        raise KnowledgeError("No such file.")
    p = _folder(st, pid) / "files" / stored
    if not p.is_file():
        raise KnowledgeError("No such file.")
    return p


# ── templates ────────────────────────────────────────────────────────────────────────────────────────────
TEMPLATES = {
    "requirements": "Requirements",
    "prd": "Product requirements (PRD)",
    "fmea": "Failure modes and effects (FMEA)",
    "review": "Design review",
}


def _template_text(kind: str, p: dict, ctx: dict) -> str:
    name, brief = p["name"], (p.get("brief") or {}).get("text") or ""
    reqs = ctx.get("requirements") or []
    req_rows = "\n".join(f"| R{i + 1} | {r['text']} | {r.get('status', 'not measured')} |" for i, r in enumerate(reqs)) \
        or "| R1 | (what it must do) | not measured |"
    if kind == "requirements":
        return (f"# Requirements: {name}\n\n{brief}\n\n| # | Requirement | Status |\n|---|---|---|\n{req_rows}\n\n"
                "Status comes from the proof sheet when the brief has a contract; edit the text, not the status.\n")
    if kind == "prd":
        return (f"# {name}: product requirements\n\n## Problem\n\n{brief or '(who has it, and when)'}\n\n## Users\n\n-\n\n"
                f"## Must\n\n| # | Requirement | Status |\n|---|---|---|\n{req_rows}\n\n## Should\n\n-\n\n## Not in scope\n\n-\n\n"
                "## Open questions\n\n" + ("\n".join(f"- {q}" for q in ctx.get("open") or []) or "-") + "\n")
    if kind == "fmea":
        checks = ctx.get("checks") or []
        rows = "\n".join(f"| {c['label']} | (how it fails) | (effect) | 5 | (cause) | 3 | check:{c['id']} | 4 |"
                         for c in checks[:6]) or "| (function) | (failure mode) | (effect) | 5 | (cause) | 3 | check:(id) | 4 |"
        return (f"# FMEA: {name}\n\nS, O and D run 1 to 10. A control written as `check:<id>` or `study:<id>` is looked "
                "up on the design: the row says whether that check passes on the current revision.\n\n"
                "| Function | Failure mode | Effect | S | Cause | O | Control | D |\n|---|---|---|---|---|---|---|---|\n"
                f"{rows}\n")
    if kind == "review":
        dec = "\n".join(f"- {d['text']}" for d in (ctx.get("decisions") or [])[:8]) or "-"
        return (f"# Design review: {name}\n\nRevision r{p['head']:02d}.\n\n## What it must do\n\n"
                f"| # | Requirement | Status |\n|---|---|---|\n{req_rows}\n\n## Decisions so far\n\n{dec}\n\n"
                "## Findings\n\n| # | Finding | Severity | Owner | Closed |\n|---|---|---|---|---|\n| 1 | | | | |\n\n"
                "## Verdict\n\n(approved / approved with changes / not approved), by whom and when.\n")
    raise KnowledgeError(f"Unknown template “{kind}”.", "Use " + ", ".join(TEMPLATES) + ".")


def make_doc(st, pid: str, template: str, by: str = "person") -> dict:
    """Write a document from a template, filled from the brief, the contract, the checks and the decisions."""
    template = (template or "").strip().lower()
    if template not in TEMPLATES:
        raise KnowledgeError(f"Unknown template “{template}”.", "Use " + ", ".join(TEMPLATES) + ".")
    p = st.load(pid)
    ov = overview(st, pid, deep=False)
    text = _template_text(template, p, {"requirements": ov["brief"]["requirements"], "checks": ov["checks"],
                                        "open": [q["text"] for q in ov["open_questions"]], "decisions": ov["decisions"]})
    with st.lock(pid):
        doc = read(st, pid)
        n = sum(1 for d in doc["docs"] if d["template"] == template)
        slug = template + (f"-{n + 1}" if n else "")
        f = _folder(st, pid) / "docs" / f"{slug}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        rec = {"slug": slug, "template": template, "title": TEMPLATES[template], "at": time.time(), "by": by[:60]}
        doc["docs"].append(rec)
        _write(st, pid, doc)
    return {**rec, "text": text}


def doc_text(st, pid: str, slug: str) -> str:
    if not re.fullmatch(r"[a-z]+(-\d+)?", slug or ""):
        raise KnowledgeError("No such document.")
    f = _folder(st, pid) / "docs" / f"{slug}.md"
    if not f.is_file():
        raise KnowledgeError("No such document.")
    return f.read_text(encoding="utf-8")


def save_doc(st, pid: str, slug: str, text: str) -> dict:
    doc_text(st, pid, slug)
    if len(text) > 200_000:
        raise KnowledgeError("That document is too long.")
    with st.lock(pid):
        (_folder(st, pid) / "docs" / f"{slug}.md").write_text(str(text), encoding="utf-8")
    return {"slug": slug, "saved": True}


def fmea_coverage(text: str, checks: list[dict]) -> list[dict]:
    """The FMEA rows of a document and whether each one's control is covered on the current revision: a check that
    passes is "covered", one that warns or fails is "not covered", an unknown id or no current checks "unknown"."""
    by = {c["id"]: c for c in checks}
    out = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 8 or cells[0] in ("Function", "") or set(cells[0]) <= set("-: "):
            continue
        m = re.search(r"\b(check|study):([A-Za-z0-9_.\-]+)", cells[6])
        state, why = "unknown", "no control named"
        if m and m.group(1) == "check":
            c = by.get(m.group(2))
            if c is None:
                why = "no current check with that id"
            else:
                state = "covered" if c["status"] == "PASS" else "not covered"
                why = f"{c['label']}: {c['status']}"
        elif m:
            why = "studies are read in the Bench"
        try:
            rpn = int(cells[3]) * int(cells[5]) * int(cells[7])
        except ValueError:
            rpn = None
        out.append({"function": cells[0], "mode": cells[1], "control": cells[6], "rpn": rpn, "state": state, "why": why})
    return out


# ── reading: the overview ───────────────────────────────────────────────────────────────────────────────
def _checks(st, p: dict) -> list[dict]:
    try:
        ch = st.read(p, "checks", st.keys(p)["checks"])
    except Exception:                                # noqa: BLE001 - not run yet, or the recipe no longer loads
        return []
    rows = (ch or {}).get("checks") or (ch or {}).get("items") or []
    out = []
    for r in rows:
        if isinstance(r, dict) and r.get("id"):
            out.append({"id": str(r["id"]), "label": str(r.get("label") or r.get("name") or r["id"]),
                        "status": str(r.get("status") or r.get("result") or "").upper()})
    return out


def _answered(st, pid: str) -> list[dict]:
    """Questions the person answered in this design's conversations, each with the conversation it came from."""
    try:
        from .conversations import Conversations
        store = Conversations(st.root)
        convs = store.list(involving=pid, limit=40)
    except Exception:                                # noqa: BLE001 - a view: no conversations is no answers
        return []
    out = []
    for c in convs:
        try:
            evs = store.events(c["id"])
        except Exception:                            # noqa: BLE001
            continue
        asks = {e.get("id"): e for e in evs if e.get("t") == "ask"}
        for e in evs:
            if e.get("t") != "answer" or e.get("closed") or not (e.get("text") or e.get("choices")):
                continue
            q = asks.get(e.get("id")) or {}
            ans = e.get("text") or ", ".join(str(x) for x in e.get("choices") or [])
            out.append({"text": f"{q.get('question') or 'Asked'} → {ans}", "kind": "decision", "evidence": "specified",
                        "source": {"type": "conversation", "conversation": c["id"], "ref": c.get("title") or "",
                                   "quote": str(ans)[:200]},
                        "by": "person", "at": e.get("ts") or c.get("updated") or 0})
    return out


def _files_by_kind(st, p: dict, doc: dict) -> dict:
    pid = p["id"]
    d = st.dir(pid)
    out: dict[str, list] = {"attached": [], "documents": [], "exports": [], "references": [], "releases": []}
    for f in doc["files"]:
        out["attached"].append({"name": f["name"], "kind": f["kind"], "stored": f["stored"], "bytes": f["bytes"]})
    for x in doc["docs"]:
        out["documents"].append({"name": x["title"], "slug": x["slug"], "kind": "document"})
    try:
        ex = st.read(p, "exports", st.keys(p)["exports"]) or {}
        for k, v in (ex.get("files") or {}).items():
            if isinstance(v, dict) and (v.get("name") or v.get("path")):
                out["exports"].append({"name": v.get("name") or Path(v["path"]).name, "kind": k, "bytes": v.get("bytes")})
    except Exception:                                # noqa: BLE001 - outputs not current: none listed
        pass
    for r in (p.get("brief") or {}).get("references") or []:
        out["references"].append({"name": Path(str(r.get("path") or r.get("name") or r)).name if isinstance(r, dict) else Path(str(r)).name,
                                  "kind": "reference"})
    rel = d / "releases"
    if rel.is_dir():
        out["releases"] = [{"name": x.name, "kind": "release"} for x in sorted(rel.glob("r*"))]
    return out


def _requirements(st, p: dict) -> list[dict]:
    try:
        from . import contract
        sheet = contract.prove(st, p, compute=False)
        if sheet:
            return [{"text": str(r.get("requirement") or r.get("text") or ""), "status": str(r.get("status") or "")}
                    for r in contract.table(sheet) if isinstance(r, dict)]
        c = contract.of(p)
        if c:
            return [{"text": str(a.get("text") or a.get("kind") or ""), "status": "not measured"}
                    for a in (c.get("assertions") or []) if isinstance(a, dict)]
    except Exception:                                # noqa: BLE001
        pass
    return []


def overview(st, pid: str, deep: bool = True) -> dict:
    """Everything known about one design, newest first within each part."""
    p = st.load(pid)
    doc = read(st, pid)
    notes = sorted(doc["notes"], key=lambda n: -n.get("at", 0))
    engine = [{"text": d["text"], "kind": "decision", "evidence": "recorded", "source": {"type": "engine", "ref": d.get("kind", "")},
               "by": "Form Studio", "at": d.get("ts", 0), "rev": d.get("rev")}
              for d in (p.get("decisions") or []) if d.get("kind") not in ("partial",)]
    answered = _answered(st, pid) if deep else []
    settled = [n for n in notes if n["kind"] == "decision" or (n["kind"] == "question" and n.get("status") == "answered")]
    decisions = sorted(settled + answered + engine[-40:], key=lambda n: -n.get("edited", n.get("at", 0)))
    brief = p.get("brief") or {}
    unknowns = [{"text": str(u), "kind": "question", "evidence": "assumed", "source": {"type": "agent", "ref": "brief"},
                 "status": "open"} for u in (brief.get("unknowns") or [])]
    open_q = [n for n in notes if n["kind"] == "question" and n.get("status") != "answered"] + unknowns
    fam = []
    try:
        root = (p.get("lineage") or {}).get("root") or pid
        fam = [{"id": r["id"], "name": r["name"], "via": (r.get("lineage") or {}).get("via")}
               for r in st.list() if not r.get("error") and r["id"] != pid
               and ((r.get("lineage") or {}).get("root") or r["id"]) == root]
    except Exception:                                # noqa: BLE001
        pass
    checks = _checks(st, p)
    docs = []
    for x in doc["docs"]:
        row = dict(x)
        if x["template"] == "fmea":
            try:
                cov = fmea_coverage(doc_text(st, pid, x["slug"]), checks)
                row["coverage"] = {"rows": len(cov), "covered": sum(1 for r in cov if r["state"] == "covered"),
                                   "items": cov}
            except KnowledgeError:
                pass
        docs.append(row)
    counts = {k: sum(1 for n in notes if n["kind"] == k) for k in KINDS}
    return {"project": pid, "name": p["name"], "head": p["head"],
            "description": describe(st, p),
            "brief": {"text": brief.get("text") or "", "requirements": _requirements(st, p)},
            "notes": notes, "decisions": decisions[:60], "open_questions": open_q,
            "files": _files_by_kind(st, p, doc), "docs": docs, "templates": [{"id": k, "title": v} for k, v in TEMPLATES.items()],
            "family": fam, "checks": checks, "counts": counts,
            "evidence_rule": ("A note is specified (it names a source) or assumed. Measured is only what the person "
                              "measured and recorded, with how.")}


def for_agent(st, pid: str, limit: int = 12) -> list[str]:
    """The knowledge as short lines for an agent (get_project's `knowledge`, the in-app agent's instructions):
    the person's and the agent's notes first, then open questions; each with its evidence class."""
    try:
        doc = read(st, pid)
    except Exception:                                # noqa: BLE001
        return []
    notes = sorted(doc["notes"], key=lambda n: (n["kind"] == "question" and n.get("status") == "answered", -n.get("at", 0)))
    out = []
    for n in notes[:limit]:
        src = n.get("source") or {}
        where = src.get("ref") or src.get("type") or ""
        tag = n["kind"] + (" (open)" if n["kind"] == "question" and n.get("status") == "open" else "")
        line = f"[{tag}, {n['evidence']}{', ' + n['instrument'] if n.get('instrument') else ''}] {n['text']}"
        if n.get("answer"):
            line += f" → {n['answer']}"
        if where and where not in ("person", "agent"):
            line += f" (source: {where})"
        out.append(line[:300])
    rest = len(doc["notes"]) - len(out)
    if rest > 0:
        out.append(f"… {rest} more: project_knowledge(project) lists them all.")
    return out


# ── describing and searching ────────────────────────────────────────────────────────────────────────────
_COLOURS = {"red": (200, 40, 40), "orange": (230, 130, 30), "yellow": (230, 210, 40), "green": (50, 160, 70),
            "blue": (40, 90, 200), "purple": (130, 60, 170), "pink": (230, 120, 170), "brown": (120, 80, 45),
            "black": (25, 25, 25), "white": (240, 240, 240), "grey": (128, 128, 128)}


def _colour_name(hexv: str) -> str:
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(hexv or "").strip())
    if not m:
        return ""
    v = int(m.group(1), 16)
    rgb = ((v >> 16) & 255, (v >> 8) & 255, v & 255)
    return min(_COLOURS, key=lambda k: sum((a - b) ** 2 for a, b in zip(rgb, _COLOURS[k])))


def describe(st, p: dict) -> str:
    """A short description of what the design is, written from its brief, its building block, its features, its
    size, its colours and materials and its purpose (no model; what Search matches by description)."""
    bits = []
    try:
        r = st.recipe(p).public()
        title = r.get("title") or ""
        feats = [f["label"] for f in r.get("features") or [] if f.get("label")]
    except Exception:                                # noqa: BLE001
        title, feats = "", []
    brief = ((p.get("brief") or {}).get("text") or "").strip()
    what = title if title and not str(p.get("recipe", "")).startswith(("src:", "scad:")) else "a design written as code"
    bits.append(f"{p['name']}: {what.lower() if what[0:1].isupper() and what[1:2].islower() else what}")
    try:
        ex = st.read(p, "exports", st.keys(p)["exports"]) or {}
        bb = ex.get("print_bbox")
        if bb and len(bb) == 3:
            bits.append("about " + " × ".join(f"{float(x):.0f}" for x in bb) + " mm")
    except Exception:                                # noqa: BLE001
        pass
    looks = []
    for z in p.get("appearance") or []:
        if isinstance(z, dict):
            for w in (_colour_name(z.get("color", "")), z.get("material", ""), z.get("finish", "")):
                if w and w not in looks:
                    looks.append(str(w))
    if looks:
        bits.append(", ".join(looks[:4]))
    from . import purpose as purpose_mod
    bits.append("for 3D printing" if purpose_mod.of(p) == "print" else "a 3D model")
    text = "; ".join(bits) + "."
    if brief:
        text += " " + (brief if len(brief) <= 220 else brief[:217].rstrip() + "…")
    if feats:
        text += " Features: " + ", ".join(feats[:8]) + "."
    return text


_SYN = {"box": ["enclosure", "case", "housing", "box"], "case": ["enclosure", "box", "housing"],
        "enclosure": ["box", "case", "housing"], "hinge": ["hinged", "hinge", "pivot"], "bracket": ["bracket", "mount", "brace"],
        "mount": ["bracket", "holder", "mount"], "holder": ["stand", "holder", "mount", "dock"], "stand": ["holder", "stand", "dock"],
        "screw": ["screw", "bolt", "fastener"], "hole": ["hole", "bore"], "lid": ["lid", "cover", "cap"],
        "grey": ["gray", "grey"], "gray": ["grey", "gray"]}


def _stem(w: str) -> str:
    for suf in ("ings", "ing", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)]
    return w


_STOP = {"for", "the", "of", "with", "to", "in", "on", "my", "an", "and", "or", "that", "this", "it", "is", "at", "by", "from"}


def _words(text: str, query: bool = False) -> list[str]:
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", str(text or "").lower())
            if len(w) > 1 and not (query and w in _STOP)]


def _score(query: list[str], hay: str) -> float:
    """Every query word (or a near word) must be in the text; earlier and whole-word hits count more."""
    words = _words(hay)
    if not words or not query:
        return 0.0
    bag = set(words)
    total = 0.0
    for q in query:
        alts = {q} | {_stem(s) for s in _SYN.get(q, [])}
        hit = alts & bag
        if hit:
            pos = min(words.index(h) for h in hit)
            total += 2.0 + 1.0 / (1 + pos)
        elif any(w.startswith(q) for w in bag if len(q) >= 3):
            total += 1.0
        else:
            return 0.0
    return total


def search(st, q: str, limit: int = 30) -> dict:
    """Search everything on this computer: designs (by name and by description), features, parameters, notes,
    documents, attached files and conversations. Returns {"q", "results": [{group, project, name, text, ...}]}."""
    query = _words(q, query=True)
    if not query:
        return {"q": q, "results": []}
    res = []
    by_meaning = []                                  # what the words missed, read again by meaning (form/meaning.py)
    for row in st.list():
        if row.get("error"):
            continue
        pid = row["id"]
        try:
            p = st.load(pid)
        except Exception:                            # noqa: BLE001
            continue
        name = p["name"]
        s = _score(query, name) * 2
        desc = describe(st, p)
        sd = _score(query, desc)
        if s or sd:
            res.append({"group": "Designs", "project": pid, "name": name, "text": desc[:160],
                        "why": "name" if s else "description", "score": 40 + s + sd})
        else:
            by_meaning.append(({"group": "Designs", "project": pid, "name": name, "text": desc[:160], "why": "meaning"},
                               name + ". " + desc, 30))
        try:
            r = st.recipe(p).public()
            vals = st.rev(p)["values"]
        except Exception:                            # noqa: BLE001
            r, vals = {}, {}
        for f in r.get("features") or []:
            sc = _score(query, f"{f.get('label', '')} {f.get('id', '')} {f.get('doc', '')}")
            if sc:
                res.append({"group": "Features", "project": pid, "name": name, "feature": f["id"], "text": f.get("label") or f["id"],
                            "score": 20 + sc})
        for prm in r.get("params") or []:
            sc = _score(query, f"{prm.get('label', '')} {prm.get('key', '')}")
            if sc:
                v = vals.get(prm["key"], prm.get("default"))
                res.append({"group": "Parameters", "project": pid, "name": name, "param": prm["key"],
                            "text": f"{prm.get('label') or prm['key']} = {v:g} {prm.get('unit') or ''}".strip() if isinstance(v, (int, float)) else prm.get("label"),
                            "score": 18 + sc})
        try:
            doc = read(st, pid)
        except Exception:                            # noqa: BLE001
            continue
        for n in doc["notes"]:
            sc = _score(query, n["text"] + " " + (n.get("answer") or ""))
            if sc:
                res.append({"group": "Knowledge", "project": pid, "name": name, "note": n["id"], "kind": n["kind"],
                            "evidence": n["evidence"], "text": n["text"][:160], "score": 25 + sc})
            else:
                by_meaning.append(({"group": "Knowledge", "project": pid, "name": name, "note": n["id"], "kind": n["kind"],
                                    "evidence": n["evidence"], "text": n["text"][:160], "why": "meaning"},
                                   n["text"] + " " + (n.get("answer") or ""), 18))
        for x in doc["docs"]:
            try:
                body = doc_text(st, pid, x["slug"])
            except KnowledgeError:
                body = ""
            sc = _score(query, x["title"] + " " + body)
            if sc:
                res.append({"group": "Documents", "project": pid, "name": name, "doc": x["slug"], "text": x["title"], "score": 15 + sc})
        for f in doc["files"]:
            sc = _score(query, f["name"] + " " + (f.get("note") or ""))
            if sc:
                res.append({"group": "Files", "project": pid, "name": name, "file": f["stored"], "text": f["name"], "score": 15 + sc})
    try:
        from .conversations import Conversations
        for c in Conversations(st.root).list(q=" ".join(re.findall(r"[a-z0-9]+", q.lower())), limit=8):
            if c.get("messages"):
                res.append({"group": "Conversations", "conversation": c["id"], "project": c.get("project"),
                            "name": c.get("title") or "", "text": c.get("match") or c.get("preview") or "", "score": 10})
    except Exception:                                # noqa: BLE001
        pass
    from . import meaning
    how = meaning.method(st.cfg)
    if by_meaning:
        cut = meaning.threshold(st.cfg)
        for (row, _text, base), sim in zip(by_meaning, meaning.similar(q, [t for _r, t, _b in by_meaning], st.cfg)):
            if sim >= cut:
                res.append({**row, "similarity": round(sim, 3), "score": base + 10 * sim})
    res.sort(key=lambda r: -r["score"])
    return {"q": q, "results": res[:limit], "where": "on this computer", "meaning": how}


# ── HTTP (form/server.py hands /api/knowledge* and /api/search here) ─────────────────────────────────────
def route(st, method: str, path: str, q: dict, body: dict | None):
    m = re.fullmatch(r"/api/knowledge/([a-z0-9-]+)(/.*)?", path)
    if path == "/api/search" and method == "GET":
        return search(st, q.get("q", ""), int(q.get("limit") or 30))
    if not m:
        return None
    pid, rest = m.group(1), m.group(2) or ""
    body = body or {}
    try:
        if method == "GET" and rest == "":
            return overview(st, pid)
        if method == "GET" and rest.startswith("/docs/"):
            return {"slug": rest[6:], "text": doc_text(st, pid, rest[6:])}
        if method == "GET" and rest.startswith("/files/"):
            f = file_path(st, pid, rest[7:])
            return f.read_bytes(), "application/octet-stream", f.name
        if method == "POST" and rest == "/notes":
            return add(st, pid, body.get("text", ""), body.get("kind", "note"), body.get("evidence", ""), body.get("source"),
                       "person", str(body.get("instrument") or ""), body.get("links"), str(body.get("answer") or ""))
        mm = re.fullmatch(r"/notes/([0-9a-f]{8})", rest)
        if method == "POST" and mm:
            if body.get("remove"):
                return remove(st, pid, mm.group(1))
            return update(st, pid, mm.group(1), "person", **{k: body.get(k) for k in ("text", "kind", "evidence", "source", "answer", "instrument")})
        if method == "POST" and rest == "/files":
            return attach(st, pid, str(body.get("path") or ""), str(body.get("note") or ""))
        if method == "POST" and rest == "/docs":
            return make_doc(st, pid, str(body.get("template") or ""))
        if method == "POST" and rest.startswith("/docs/"):
            return save_doc(st, pid, rest[6:], str(body.get("text") or ""))
    except KnowledgeError as e:
        from .studio import StudioError
        raise StudioError(str(e), e.hint, status=404 if str(e).startswith("No such") else 400) from None
    return None
