"""One chosen design per conversation, and the alternatives behind it.

A conversation is about one design at a time: its chosen design, `project` in the conversation's meta ("the design
in front"). Other designs that answered the same request stay on disk as its alternatives:

    - the concepts not picked, when one concept of a group is picked (form/concepts.py pick);
    - an earlier attempt that a later design of the same request took over from (a first build that came out badly,
      then a better one: conversations.made with a tool in REPLACING);
    - the design that was chosen before, when the person selects another one in the conversation (select).

An alternative carries, in its project.json,

    "alternative": {"of": <the chosen design>, "why": "concept" | "replaced" | "set_aside",
                    "conversation": <id or null>, "group": <concept group or absent>, "ts": <when>}

and sits in the chosen design's family (lineage via "alternative"), so Home shows the family once with the chosen
design as its face and never lists an alternative as a design of its own. Nothing is deleted or moved to the trash;
select() brings any alternative back as the chosen design. Writes go through project.json under the project's lock
without touching `updated`, so marking a design never reorders Home.

settle_once() tidies a data folder written before this existed (once, recorded in .form-migrations.json): concepts
that were never picked and first attempts that were replaced become alternatives of the design their conversation
went on with; open concept groups a later pick in the same conversation made moot are closed as "superseded".
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

from . import fsutil

_log = logging.getLogger("form.alternatives")

PID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,60}")
GID_RE = re.compile(r"[0-9a-f]{10}")
WHY = ("concept", "replaced", "set_aside")
#: tools whose new design takes over from the design in front made by the same request (an earlier attempt)
REPLACING = ("create_design", "build_candidates", "create_project", "pick_concept")
MIGRATION_KEY = "conversation_alternatives"


def _file(data: Path, pid: str) -> Path | None:
    if not PID_RE.fullmatch(str(pid or "")):
        return None
    f = Path(data) / pid / "project.json"
    return f if f.is_file() else None


def _read(f: Path) -> dict | None:
    try:
        p = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return p if isinstance(p, dict) else None


def _write(f: Path, p: dict) -> None:
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(p, indent=1), encoding="utf-8")
    fsutil.replace(tmp, f)


def _lock(data: Path, pid: str):
    from .studio import ProjectLock
    return ProjectLock(Path(data) / ".locks" / f"{pid}.lock")


def live(data: Path, pid: str | None) -> bool:
    return bool(pid) and _file(data, pid) is not None


def of(data: Path, pid: str) -> dict | None:
    """The alternative record of a design, or None when it is a design of its own (or not there)."""
    f = _file(data, pid)
    p = _read(f) if f else None
    a = (p or {}).get("alternative")
    return a if isinstance(a, dict) and a.get("of") else None


def mark(data: Path, pid: str, chosen: str, why: str = "replaced", conversation: str | None = None,
         group: str | None = None) -> bool:
    """Make design `pid` an alternative of `chosen`: recorded on pid, and pid joins chosen's family when it is in
    another one. Returns True when project.json changed. A design is never an alternative of itself."""
    data = Path(data)
    if why not in WHY or not pid or pid == chosen:
        return False
    f, fc = _file(data, pid), _file(data, chosen)
    if f is None or fc is None:
        return False
    c = _read(fc) or {}
    root = (c.get("lineage") or {}).get("root") or chosen
    with _lock(data, pid):
        p = _read(f)
        if p is None:
            return False
        rec = {"of": chosen, "why": why, "conversation": conversation, "ts": time.time()}
        if group:
            rec["group"] = group
        old = p.get("alternative") if isinstance(p.get("alternative"), dict) else {}
        changed = old.get("of") != chosen or old.get("why") != why
        if changed:
            p["alternative"] = rec
        if ((p.get("lineage") or {}).get("root") or pid) != root:
            p["lineage"] = {"root": root, "parent": chosen, "parent_rev": c.get("head"), "via": "alternative"}
            changed = True
        if changed:
            _write(f, p)
        return changed


def clear(data: Path, pid: str) -> bool:
    """The design is chosen again: it is no longer anyone's alternative. Returns True when project.json changed."""
    data = Path(data)
    f = _file(data, pid)
    if f is None:
        return False
    with _lock(data, pid):
        p = _read(f)
        if p is None or "alternative" not in p:
            return False
        p.pop("alternative", None)
        _write(f, p)
        return True


def repoint(data: Path, old: str, new: str, projects) -> int:
    """Alternatives of `old` among `projects` become alternatives of `new` (one chosen design, a flat list)."""
    n = 0
    for pid in projects:
        a = of(data, pid)
        if a and a.get("of") == old and pid != new:
            n += mark(data, pid, new, a.get("why") or "replaced", a.get("conversation"), a.get("group"))
    return n


def choices(data: Path, meta: dict) -> list[dict]:
    """A conversation's designs the person can switch between: its chosen design and every live design it made,
    continued or picked, and the alternatives of them (unpicked concepts of a picked group included), oldest first.
    Concepts of a group still open are left out: they wait in the concepts view."""
    data = Path(data)
    front = meta.get("project")
    out, seen = [], set()
    for e in meta.get("designs") or []:
        pid = e.get("project") if isinstance(e, dict) else None
        if not pid or pid in seen or not live(data, pid) or (e.get("role") == "reference-study"):
            continue
        a = of(data, pid)
        if e.get("role") == "concept" and not a and pid != front:
            continue
        seen.add(pid)
        out.append({"project": pid, "role": e.get("role"), "alternative": a, "active": pid == front})
    if front and front not in seen and live(data, front):
        out.append({"project": front, "role": "continued", "alternative": of(data, front), "active": True})
    return out


def select(data: Path, cid: str, pid: str) -> dict:
    """The person chose `pid` in conversation `cid` (the ‹ › switcher): it becomes the chosen design, the one before
    becomes its alternative (set aside, nothing deleted), and the other alternatives follow it. Returns the meta."""
    from .conversations import Conversations, ConversationError
    data = Path(data)
    if not live(data, pid):
        raise ConversationError("That design is not in your projects any more.")
    store = Conversations(data)
    meta = store.meta(cid)
    before = meta.get("project")
    listed = {e.get("project") for e in meta.get("designs") or [] if isinstance(e, dict)} | {before}
    if pid not in listed:
        raise ConversationError("That design is not one of this conversation's designs.")
    clear(data, pid)
    if before and before != pid:
        from . import usage_signal                     # switching to an alternative (form/usage_signal.py)
        usage_signal.on_switch(type("S", (), {"root": data})())
    if before and before != pid and live(data, before):
        mark(data, before, pid, "set_aside", cid)
        repoint(data, before, pid, [p for p in listed if p])
    return store.link(cid, pid, role="continued")


def took_over(data: Path, cid: str, new: str, before: str | None, request: int | None, tool: str) -> bool:
    """A tool of REPLACING put `new` in front of conversation `cid`: the design that was in front, when the same
    request made it, is the attempt `new` took over from. It becomes an alternative of `new` (still in the
    conversation's list, never a separate design on Home). Returns True when one was set aside."""
    data = Path(data)
    if tool not in REPLACING or not before or before == new or request is None or not live(data, before):
        return False
    from .conversations import Conversations
    try:
        meta = Conversations(data).meta(cid)
    except Exception:                                  # noqa: BLE001 - linking never fails a tool
        return False
    e = next((d for d in meta.get("designs") or [] if isinstance(d, dict) and d.get("project") == before), None)
    if not e or e.get("role") != "made" or e.get("request") != request:
        return False
    clear(data, new)
    mark(data, before, new, "replaced", cid)
    repoint(data, before, new, [d.get("project") for d in meta.get("designs") or [] if isinstance(d, dict)])
    return True


# ---- tidying a data folder written before alternatives existed -------------------------------------------------

def _group(data: Path, gid: str) -> dict | None:
    if not GID_RE.fullmatch(str(gid or "")):
        return None
    try:
        g = json.loads((Path(data) / ".concepts" / f"{gid}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return g if isinstance(g, dict) else None


def _write_group(data: Path, g: dict) -> None:
    f = Path(data) / ".concepts" / f"{g['id']}.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(g, indent=1, ensure_ascii=False), encoding="utf-8")
    fsutil.replace(tmp, f)


def settle(data: Path, dry_run: bool = False) -> dict:
    """Tidy conversations saved before alternatives existed (see the module's docstring). Idempotent: running it
    again changes nothing. Returns what it did (or, with dry_run, would do)."""
    from .conversations import Conversations
    data = Path(data)
    store = Conversations(data)
    rep = {"conversations": 0, "alternatives": [], "superseded": [], "front": []}
    if not store.root.is_dir():
        return rep
    for d in sorted(store.root.iterdir()):
        if not re.fullmatch(r"[0-9a-f]{12}", d.name):
            continue
        try:
            meta = store.meta(d.name)
        except Exception:                              # noqa: BLE001 - one unreadable conversation never stops it
            continue
        rep["conversations"] += 1
        try:
            _settle_one(data, store, meta, rep, dry_run)
        except Exception as e:                         # noqa: BLE001
            _log.warning("tidying conversation %s stopped: %s", d.name, e)
    # groups picked outside a conversation (the CLI, an outside agent): what was left unpicked joins the pick
    cdir = data / ".concepts"
    if cdir.is_dir():
        for f in sorted(cdir.glob("*.json")):
            g = _group(data, f.stem)
            if not g or g.get("state") != "picked" or not live(data, g.get("picked")):
                continue
            for m in g.get("members") or []:
                pid = m.get("project")
                if pid and pid != g["picked"] and not m.get("trashed") and live(data, pid) and not of(data, pid):
                    p = _read(_file(data, pid)) or {}
                    if (p.get("concept") or {}).get("group") != g["id"]:
                        continue                       # kept as a design of its own (no concept tag any more)
                    rep["alternatives"].append(pid)
                    if not dry_run:
                        mark(data, pid, g["picked"], "concept", None, g["id"])
    return rep


def _settle_one(data: Path, store, meta: dict, rep: dict, dry_run: bool) -> None:
    designs = [e for e in meta.get("designs") or [] if isinstance(e, dict)]
    front = meta.get("project") if live(data, meta.get("project")) else None
    groups = [(e, _group(data, e.get("group"))) for e in designs if e.get("group") and not e.get("project")]
    picked = [(e, g) for e, g in groups if g and g.get("state") == "picked" and live(data, g.get("picked"))]
    # the person's pick is the conversation's chosen design for the request that proposed it
    if picked:
        e_last, g_last = max(picked, key=lambda x: x[1].get("picked_at") or 0)
        chosen = g_last["picked"]
        fe = next((x for x in designs if x.get("project") == front), None) if front else None
        fr, gr = (fe or {}).get("request"), e_last.get("request")
        # a design a LATER request made stays in front: the person went on to something else after the pick
        if front != chosen and (fr is None or gr is None or fr <= gr):
            rep["front"].append({"conversation": meta["id"], "from": front, "to": chosen})
            if not dry_run:
                store.link(meta["id"], chosen, role="made", group=g_last["id"], tool="pick_concept")
            front = chosen
    if not front:
        return
    fe = next((x for x in designs if x.get("project") == front), None)
    req = fe.get("request") if fe else None
    for e, g in groups:
        if not g:
            continue
        same = req is not None and e.get("request") == req
        if g.get("state") == "open" and picked and same and g["id"] not in {x[1]["id"] for x in picked}:
            rep["superseded"].append(g["id"])            # a later pick in this conversation answered it
            if not dry_run:
                g.update(state="superseded", superseded_at=time.time(), superseded_by=front)
                _write_group(data, g)
        if g.get("state") in ("picked", "superseded") or (g.get("state") == "open" and g["id"] in rep["superseded"]):
            for m in g.get("members") or []:
                pid = m.get("project")
                if pid and pid != front and not m.get("trashed") and live(data, pid) and not of(data, pid):
                    p = _read(_file(data, pid)) or {}
                    if (p.get("concept") or {}).get("group") != g["id"]:
                        continue
                    rep["alternatives"].append(pid)
                    if not dry_run:
                        mark(data, pid, front, "concept", meta["id"], g["id"])
    # an earlier attempt of the same request that the chosen design took over from
    for e in designs:
        pid = e.get("project")
        if (pid and pid != front and e.get("role") == "made" and req is not None and e.get("request") == req
                and e.get("tool") in REPLACING and live(data, pid) and not of(data, pid)):
            rep["alternatives"].append(pid)
            if not dry_run:
                mark(data, pid, front, "replaced", meta["id"])


def settle_once(data: Path) -> dict | None:
    """settle() once per data folder, recorded in <data>/.form-migrations.json. Returns the report, or None when it
    already ran."""
    f = Path(data) / ".form-migrations.json"
    try:
        done = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        done = {}
    if not isinstance(done, dict) or MIGRATION_KEY in done:
        return None
    try:
        rep = settle(data)
        row = {"ts": time.time(), "conversations": rep["conversations"], "alternatives": len(rep["alternatives"]),
               "superseded": len(rep["superseded"]), "front": len(rep["front"])}
    except Exception as e:                             # noqa: BLE001 - recorded: it never fails again at every start
        _log.warning("tidying alternatives stopped: %s", e)
        rep, row = None, {"ts": time.time(), "error": f"{type(e).__name__}: {e}"}
    try:                                               # re-read: another one-time change may have been recorded meanwhile
        done = json.loads(f.read_text(encoding="utf-8"))
        done = done if isinstance(done, dict) else {}
    except (OSError, ValueError):
        done = {}
    done[MIGRATION_KEY] = row
    try:
        tmp = f.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(done), encoding="utf-8")
        fsutil.replace(tmp, f)
    except OSError:
        pass
    return rep
