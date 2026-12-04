"""Concepts first: a new idea starts as a few genuinely different designs, built for real, and the person picks one.

    <data>/.concepts/<gid>.json   {"id", "name", "brief", "state": "open" | "picked" | "dismissed" | "closed",
                                   "picked", "created",
                                   "members": [{"project", "letter", "title", "rationale", "trashed"}], "failed": [...]}

Each concept is an ordinary project (written as code, built in the kernel), named "<name> · A", "· B", ..., whose
project.json carries {"concept": {"group", "letter", "title", "rationale"}}. One conversation has one open group at a
time: concepts it proposes while a group of its own is open join that group (the person sees one picker that fills
in, never a second one). Picking one renames it to the group's name, records the decision on it, makes it the
conversation's chosen design, and keeps the others as its alternatives (form/alternatives.py: in its family, never a
separate design on Home, nothing deleted) unless they are kept as designs of their own. A group can also be dismissed
without a pick: its concepts stay as ordinary designs (keep="all") or all go to the trash (keep="none"). A group
whose concepts are all gone closes by itself; an open group that a newer one or a pick in the same conversation
answered is "superseded". The numbers on the board come from the kernel's own summary of each design; when it is not available they are
left out, never estimated.
"""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path

from .studio import StudioError

DIR = ".concepts"
LETTERS = "ABCDEF"
MAX_PER_CALL = 4
MAX_TOTAL = len(LETTERS)
GID_RE = re.compile(r"[0-9a-f]{10}")


def _dir(st) -> Path:
    return Path(st.root) / DIR


def _file(st, gid: str) -> Path:
    if not GID_RE.fullmatch(str(gid or "")):
        raise StudioError("Unknown concept group.", status=404)
    return _dir(st) / f"{gid}.json"


def _read(st, gid: str) -> dict:
    try:
        return json.loads(_file(st, gid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise StudioError("Unknown concept group.", "List the open groups with list_concepts or `form concepts`.", status=404)


def _write(st, g: dict) -> None:
    f = _file(st, g["id"])
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(g, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, f)


def _clean(s, n: int) -> str:
    return " ".join(str(s or "").split())[:n]


def open_group_of(st, conversation: str | None) -> str | None:
    """The newest concept group of a conversation that is still open, or None."""
    if not conversation:
        return None
    from .conversations import Conversations, ConversationError
    try:
        meta = Conversations(st.root).meta(conversation)
    except ConversationError:
        return None
    ids = [e.get("group") for e in meta.get("designs") or [] if isinstance(e, dict) and e.get("group")]
    ids += [g for g in meta.get("concepts") or [] if g not in ids]
    for gid in reversed(ids):
        try:
            if _read(st, gid).get("state") == "open":
                return gid
        except StudioError:
            continue
    return None


CONCEPT_KEYS = ("title", "rationale", "source", "language", "values", "material")   # one entry of concepts=[...]


def create(st, name: str, concepts: list, brief: str = "", group: str | None = None, purpose: str | None = None,
           by: str = "agent", conversation: str | None = None) -> dict:
    """Build 2-4 concepts as real projects (with group=an open group's id: add 1-4 more, at most 6 in a group).
    concepts: [{"title", "rationale", "source", "language": "python", "values": None}]. A concept that fails to
    build is reported with its error and the others go on; if none builds, nothing is kept.
    conversation: the conversation proposing them. When it already has an open group with room, they join that group
    (one picker that fills in, never a second one); without room the new group supersedes the old one."""
    from . import start
    from .strict import strict_keys
    for i, c in enumerate(concepts if isinstance(concepts, list) else []):
        strict_keys(c, CONCEPT_KEYS, f"propose_concepts concepts[{i}]")       # a key no concept reads: refused
    done = picked_in_this_request(st, conversation)
    if done:                                           # the person picked; this run continues it: no second board
        raise StudioError(f"The person already picked “{done['name']}” from the concepts; this request continues it.",
                          f"Work on the picked design ({done.get('picked')}) with edit_design: add what the concept left "
                          "out (material, texture, holes, sizes). Do not propose concepts again.", status=409)
    if not group and conversation:
        old = open_group_of(st, conversation)
        if old:
            g0 = _read(st, old)
            n = len([m for m in g0["members"] if not m.get("trashed")])
            if isinstance(concepts, list) and 1 <= len(concepts) <= MAX_PER_CALL and n + len(concepts) <= MAX_TOTAL:
                group = old
            else:
                g0.update(state="superseded", superseded_at=time.time())
                _write(st, g0)
    name = _clean(name, 70)
    if not name:
        raise StudioError("Concepts need a name.", "Name the thing being designed, e.g. \"Headphone hook\".")
    if not isinstance(concepts, list) or not concepts:
        raise StudioError("Give the concepts to build.", "2 to 4 entries of {title, rationale, source}.")
    if group:
        g = _read(st, group)
        if g["state"] != "open":
            raise StudioError("A concept has already been picked from this group.", "Refine the picked design with update_design.",
                              status=409)
        if not 1 <= len(concepts) <= MAX_PER_CALL:
            raise StudioError(f"Add 1 to {MAX_PER_CALL} concepts at a time.")
        if len([m for m in g["members"] if not m.get("trashed")]) + len(concepts) > MAX_TOTAL:
            raise StudioError(f"A group holds at most {MAX_TOTAL} concepts.", "Let the person pick, or start a new group.")
    else:
        if not 2 <= len(concepts) <= MAX_PER_CALL:
            raise StudioError(f"Propose 2 to {MAX_PER_CALL} concepts.", "Three or four genuinely different approaches work best.")
        g = {"id": uuid.uuid4().hex[:10], "name": name, "brief": str(brief or "")[:4000], "state": "open", "picked": None,
             "created": time.time(), "members": [], "failed": []}
    purpose = purpose or start.env_purpose()
    used = {m["letter"] for m in g["members"]} | {f.get("letter") for f in g.get("failed", [])}
    free = [c for c in LETTERS if c not in used]
    if len(free) < len(concepts):
        raise StudioError(f"A group holds at most {MAX_TOTAL} concepts.", "Let the person pick, or start a new group.")
    built, failed = [], []
    asked = _asked_look(st, g, conversation)       # a look the request names (carbon, wood): every concept carries it
    early = _prebuild(st, concepts)                 # every concept built at the same time, one kernel worker each
    for i, (c, letter) in enumerate(zip(concepts, free)):
        c = c if isinstance(c, dict) else {}
        title, why = _clean(c.get("title"), 80) or f"Concept {letter}", _clean(c.get("rationale"), 300)
        if i in early:                               # it did not build: report it, the others go on
            failed.append({"letter": letter, "title": title, "error": early[i]})
            continue
        try:
            if not str(c.get("source") or "").strip():
                raise StudioError("This concept has no source code.")
            vals = {k: float(v) for k, v in (c.get("values") or {}).items()}
            p = st.create_design(f"{g['name']} · {letter}", str(c["source"]), g["brief"], vals or None,
                                 str(c.get("language") or "python"), purpose=purpose or None)
        except StudioError as e:
            failed.append({"letter": letter, "title": title, "error": e.public()})
            continue
        except (TypeError, ValueError) as e:
            failed.append({"letter": letter, "title": title, "error": {"message": f"values: {e}", "hint": "Values are numbers."}})
            continue
        mat_err = None
        if c.get("material"):                       # the material it would be made in: its card shows the mass
            from . import materials
            try:
                materials.set_appearance(st, p["id"], "", "keep", str(c["material"]), by=by)
            except StudioError as e:
                mat_err = e.public()
        look = _carry_look(st, p, asked, by) if asked else None
        info = {"group": g["id"], "letter": letter, "title": title, "rationale": why}
        with st.lock(p["id"]):
            q = st.load(p["id"])
            q["concept"] = info
            st.decide(q, "concept", f"Concept {letter} of “{g['name']}”: {title}." + (f" {why}" if why else ""))
            st.save(q)
        built.append({"project": p["id"], "letter": letter, "title": title, "rationale": why, "trashed": False,
                      **({"material_error": mat_err} if mat_err else {}), **({"look": look} if look else {})})
    if not built:
        raise StudioError("None of the concepts built.",
                          "; ".join(f"{f['letter']} ({f['title']}): {f['error'].get('message')}" for f in failed)[:1500]
                          + " Fix the one closest to building (each error names the line and a repair) and propose "
                            "again; the concepts are built in parallel, so a failing one costs no extra time.",
                          failed=failed)
    g["members"] += built
    g["failed"] = g.get("failed", []) + [{k: v for k, v in f.items()} for f in failed]
    _write(st, g)
    st.activity(built[0]["project"], "concepts", f"{len(built)} concepts for {g['name']}"
                + (f" ({len(failed)} did not build: {', '.join(f['letter'] for f in failed)})" if failed else ""),
                group=g["id"], by=by)
    out = {**board(st, g["id"]), "failed": failed}
    if asked:
        given = [b["letter"] for b in built if (b.get("look") or {}).get("by") == "board"]
        out["look"] = {"asked": asked[0], "given_by_the_board": given,
                       "note": f"The request asks for a {asked[0]} look. Each concept shows it: its own appearance() or "
                               "mesh texture, or" + (f" (concepts {', '.join(given)}) " if given else " ")
                               + "the look's colour set on the design. The full texture is added to the picked concept "
                                 "after the pick."}
    if failed:
        out["next"] = (f"{len(built)} of {len(built) + len(failed)} concepts built and are on the board. The others "
                       "failed with the diagnosis shown: fix one and add it with propose_concepts(group=\"" + g["id"]
                       + "\", concepts=[...]), or leave the person to pick from what built.")
    return out


def _asked_look(st, g: dict, conversation: str | None):
    """(kind, look) when the group's name, its brief or the conversation's request names a look a texture implies
    (form/appearance.py asked_look), else None."""
    from . import appearance
    words = [g.get("name") or "", g.get("brief") or ""]
    if conversation:
        from .conversations import Conversations, ConversationError
        try:
            store = Conversations(st.root)
            i = store.request_index(conversation)
            evs = store.events(conversation)
            if i is not None and i < len(evs):
                words.append(str(evs[i].get("text") or ""))
        except ConversationError:
            pass
    return appearance.asked_look(" ".join(words))


def _carry_look(st, p: dict, asked, by: str) -> dict | None:
    """Make a concept show the look its request asked for. A concept whose design gives it (an appearance() zone or a
    mesh texture that implies it) keeps its own; one that gives none gets the look's colour on the design (the person
    can change it), so no concept of a "carbon handle" shows as grey clay. Returns what was done, or None."""
    from . import appearance, materials
    kind, look = asked
    try:
        r = st.recipe(p)
        zones = appearance.declared(r, r.validate(st.rev(p)["values"]))
    except Exception:                                  # noqa: BLE001 - a broken appearance() counts as none
        zones = []
    if any((look.get("finish") and z.get("finish") == look["finish"])
           or (look.get("material") and z.get("material") == look["material"]) for z in zones):
        return {"kind": kind, "by": "design"}
    col = appearance.look_color(look)
    if not col:
        return None
    try:
        materials.set_appearance(st, p["id"], "", col, "keep", by=by)
    except StudioError:
        return None
    return {"kind": kind, "by": "board", "color": col}


def _prebuild(st, concepts: list) -> dict:
    """Build every concept's source in parallel over the kernel pool, before any project is made; the builds land in
    the workers' caches, so create_design then finds them. Returns {index: error} for those that did not build."""
    from concurrent.futures import ThreadPoolExecutor
    from .studio import H
    errors, jobs = {}, []
    for i, c in enumerate(concepts):
        c = c if isinstance(c, dict) else {}
        if not str(c.get("source") or "").strip():
            continue                               # reported by the loop with its own message
        try:
            vals = {k: float(v) for k, v in (c.get("values") or {}).items()}
            rid = st._load_design(str(c["source"]), str(c.get("language") or "python"))
            jobs.append((i, rid, vals))
        except StudioError as e:
            errors[i] = e.public()
        except (TypeError, ValueError):
            continue                               # bad values: the loop reports them

    def one(job):
        i, rid, vals = job
        try:
            full = {**st.recipes[rid].defaults(), **vals}
            st._check_assembly(rid, full)
            st._k("summary", key="pv-" + H(rid, vals or {}), recipe_id=rid, values=full, tol=0.1, timeout=180)
        except StudioError as e:
            errors[i] = e.public()
    if hasattr(st.kernel, "warm") and len(jobs) > 1:
        st.kernel.warm(len(jobs))
    with ThreadPoolExecutor(max_workers=max(1, min(len(jobs), getattr(st.kernel, "size", 1)))) as ex:
        list(ex.map(one, jobs))
    return errors


def _numbers(st, p: dict, compute: bool) -> dict | None:
    """Size and volume from the kernel's summary of the head revision (computed), or None when there is none."""
    try:
        if compute:
            s = st.head_summary(p)
        else:
            s = st.read(p, "geometry", st.keys(p)["geometry"])
        if not s or not s.get("bbox"):
            return None
        lo, hi = s["bbox"]
        out = {"size_mm": [round(b - a, 1) for a, b in zip(lo, hi)], "evidence": "computed"}
        if isinstance(s.get("volume_mm3"), (int, float)):
            out["volume_cm3"] = round(s["volume_mm3"] / 1000, 2)
        out.update(_mass(st, p, compute))
        return out
    except Exception:
        return None


def _mass(st, p: dict, compute: bool) -> dict:
    """Mass and material for a card (form/massprops.py, on the B-rep): in the concept's material; a print concept with
    none is shown in PLA, marked assumed; a model with none shows no mass. {} when it is not measured (and compute is
    off) or cannot be."""
    from . import massprops
    from . import purpose as purpose_mod
    if not compute and not massprops.stored(st, p):
        return {}
    try:
        r = massprops.compute(st, p, assume=None if purpose_mod.is_model(p) else "PLA")
    except Exception:                                  # noqa: BLE001 - the card keeps its size and volume
        return {}
    mats = {x["material"]["id"]: x["material"] for x in r["parts"] if x.get("material")}
    out = {"material": None, "mass_evidence": r["evidence"]}
    if len(mats) == 1:
        m = next(iter(mats.values()))
        out["material"] = {"id": m["id"], "label": m["label"], "kind": m["kind"], "why": m["why"], "density_kg_m3": m["density_kg_m3"],
                           "source": m["density_source"]}
    elif mats:
        out["material"] = {"id": "mixed", "label": f"{len(mats)} materials", "why": "chosen per part"}
    if r["total"]:
        out["mass_g"] = round(r["total"]["mass_g"], 1)
        out["mass_text"] = massprops.headline(r)
        out["com_mm"] = [round(x, 1) for x in r["total"]["com_mm"]]
    return out


def board(st, gid: str, compute: bool = True) -> dict:
    """A group with each concept's project, name and computed numbers."""
    g = _read(st, gid)
    members = []
    for m in g["members"]:
        row = {"project": m["project"], "letter": m["letter"], "title": m["title"], "rationale": m.get("rationale", ""),
               "name": None, "error": None, "trashed": bool(m.get("trashed"))}
        if m.get("trashed"):
            members.append(row)
            continue
        try:
            p = st.load(m["project"])
            row["name"] = p["name"]
            nums = _numbers(st, p, compute)
            if nums:
                row["numbers"] = nums
        except StudioError as e:
            row["error"] = "This concept is no longer in your projects." if getattr(e, "status", 400) == 404 else str(e)
        members.append(row)
    return {"id": g["id"], "name": g["name"], "brief": g.get("brief", ""), "state": g["state"], "picked": g.get("picked"),
            "created": g["created"], "members": members}


def _close_if_empty(st, g: dict) -> dict:
    """An open group whose concepts are all gone (deleted, trashed elsewhere) closes: nothing is left to pick."""
    if g.get("state") != "open" or not g.get("members"):
        return g
    for m in g["members"]:
        if m.get("trashed"):
            continue
        try:
            st.load(m["project"])
            return g
        except StudioError as e:
            if getattr(e, "status", 400) != 404:
                return g
    g.update(state="closed", closed_at=time.time())
    try:
        _write(st, g)
    except OSError:
        pass
    return g


def groups(st, state: str = "open") -> list:
    """Concept groups, newest first. state: "open", "picked", "dismissed", "closed" or "all"."""
    out = []
    d = _dir(st)
    if not d.is_dir():
        return out
    for f in d.glob("*.json"):
        if not GID_RE.fullmatch(f.stem):
            continue
        try:
            g = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        g = _close_if_empty(st, g)
        if state != "all" and g.get("state") != state:
            continue
        out.append((g.get("created", 0), f.stem))
    out.sort(reverse=True)
    return [board(st, gid, compute=False) for _, gid in out]


def group_of(st, project: str) -> str | None:
    """The concept group a project belongs to, if any."""
    try:
        c = st.load(project).get("concept") or {}
    except StudioError:
        return None
    return c.get("group") if GID_RE.fullmatch(str(c.get("group") or "")) else None


def pick(st, gid: str, project: str, keep_others: bool = False, by: str = "you") -> dict:
    """The person's choice: the picked design takes the group's name, keeps a record of the choice and becomes the
    chosen design of the conversation that proposed it. The other concepts become its alternatives (in its family,
    recoverable, never a separate design on Home; nothing is deleted) unless keep_others keeps them as designs of their
    own. In that conversation, an earlier attempt of the same request and any other open group of it follow the pick
    the same way."""
    from . import alternatives
    g = _read(st, gid)
    if g["state"] != "open":
        if g.get("picked") == project:            # picking the one already picked again: the same answer, no error
            return {"picked": project, "trashed": [], "kept": [], "alternatives": [], "already": True,
                    "group": board(st, gid, compute=False)}
        raise StudioError("A concept has already been picked from this group.", status=409, picked=g.get("picked"))
    mem = next((m for m in g["members"] if m["project"] == project and not m.get("trashed")), None)
    if mem is None:
        raise StudioError("That design is not one of this group's concepts.", "Pick one of the projects the board lists.",
                          status=404)
    live = [m for m in g["members"] if not m.get("trashed")]
    from . import usage_signal                         # which place was picked, out of how many (form/usage_signal.py)
    usage_signal.on_pick(next((i for i, m in enumerate(live) if m["project"] == project), 0) + 1, len(live), st)
    st.rename_project(project, g["name"])
    with st.lock(project):
        p = st.load(project)
        p["concept"] = dict(p.get("concept") or {}, picked=True)
        p["lineage"] = {"root": project, "parent": None, "parent_rev": None, "via": "concept", "group": gid}
        p.pop("alternative", None)                  # the chosen design is nobody's alternative
        st.decide(p, "concept", f"Picked concept {mem['letter']}: {mem['title']} from {len(live)} concepts.")
        st.save(p)
    # the group is decided before anything else reads it: Home and the concepts view never show it open again
    g.update(state="picked", picked=project, picked_at=time.time())
    _write(st, g)
    kept, alts = [], []
    for m in live:
        if m["project"] == project:
            continue
        if keep_others:                             # designs of their own: the concept tag goes, as with dismiss
            try:
                with st.lock(m["project"]):
                    q = st.load(m["project"])
                    q.pop("concept", None)
                    st.decide(q, "concept", f"Kept concept {m['letter']} ({m['title']}) of “{g['name']}” as a design of its own.")
                    st.save(q)
                kept.append(m["project"])
            except StudioError as e:
                if getattr(e, "status", 400) == 404:
                    m["trashed"] = True
            continue
        if alternatives.live(st.root, m["project"]):
            alternatives.mark(st.root, m["project"], project, "concept", None, gid)
            m["alternative"] = True
            alts.append(m["project"])
        else:
            m["trashed"] = True                     # already gone
    _write(st, g)
    # the conversation that proposed the concepts carries on with the one picked: it is linked, not left behind
    from .conversations import Conversations
    store = Conversations(st.root)
    members = {m["project"] for m in g["members"]}
    for c in store.list(limit=100000):
        if (c.get("project") in members or gid in (c.get("concepts") or [])
                or any(e.get("group") == gid for e in c.get("designs") or [])):
            try:                                # the picked one is what this conversation made; the group is closed
                before = c.get("project")
                store.link(c["id"], project, role="made", group=gid, tool="pick_concept")
                store.record(c["id"], None, "concept", group=gid, front=False, state="picked")
                alts += _follow_pick(st, store, c["id"], gid, project, before, keep_others)
            except Exception:
                pass
    st.activity(project, "concepts", f"Picked concept {mem['letter']} for {g['name']}", group=gid, picked=project, by=by)
    return {"picked": project, "trashed": [], "kept": kept, "alternatives": alts, "group": board(st, gid, compute=False)}


def _follow_pick(st, store, cid: str, gid: str, project: str, before: str | None, keep_others: bool) -> list:
    """In conversation cid, after concept `project` of group gid was picked: the design that was in front before the
    pick, when the same request made it (a first attempt), and the concepts of any other group this conversation
    left open, become alternatives of the pick; those groups close as superseded. Returns the alternatives made."""
    from . import alternatives
    meta = store.meta(cid)
    ds = [e for e in meta.get("designs") or [] if isinstance(e, dict)]
    req = next((e.get("request") for e in ds if e.get("group") == gid and not e.get("project")), None)
    out = []
    if before and before != project and not keep_others:
        e = next((x for x in ds if x.get("project") == before), None)
        if e and e.get("role") == "made" and req is not None and e.get("request") == req \
                and alternatives.mark(st.root, before, project, "replaced", cid):
            out.append(before)
    others = [e.get("group") for e in ds if e.get("group") and not e.get("project") and e.get("group") != gid]
    for og in dict.fromkeys(others):
        try:
            o = _read(st, og)
        except StudioError:
            continue
        if o.get("state") not in ("open", "superseded"):
            continue
        for m in o["members"]:
            if not m.get("trashed") and m["project"] != project and alternatives.live(st.root, m["project"]):
                alternatives.mark(st.root, m["project"], project, "concept", cid, og)
                m["alternative"] = True
                out.append(m["project"])
        o.update(state="superseded", superseded_at=o.get("superseded_at") or time.time(), superseded_by=project)
        _write(st, o)
        store.record(cid, None, "concept", group=og, front=False, state="superseded")
    return out


def proposer(st, gid: str) -> str | None:
    """The conversation that proposed group gid (the newest one listing it), or None."""
    from .conversations import Conversations
    store = Conversations(st.root)
    for c in store.list(limit=100000):
        if any(isinstance(e, dict) and e.get("group") == gid for e in c.get("designs") or []) \
                or gid in (c.get("concepts") or []):
            return c["id"]
    return None


def _request_text(store, cid: str, gid: str) -> str:
    """The words of the request that asked for group gid (its user event), or of the conversation's first request."""
    try:
        meta = store.meta(cid)
        evs = store.events(cid)
    except Exception:                                  # noqa: BLE001 - the message then names no request
        return ""
    idx = next((e.get("request") for e in meta.get("designs") or [] if isinstance(e, dict) and e.get("group") == gid
                and e.get("request") is not None), None)
    if isinstance(idx, int) and 0 <= idx < len(evs) and evs[idx].get("t") == "user":
        return str(evs[idx].get("text") or "").strip()
    return next((str(e.get("text") or "").strip() for e in evs if e.get("t") == "user" and not e.get("resume")), "")


def continue_message(letter: str, title: str, request: str) -> str:
    """What the agent is told after the person picks a concept on the board: carry on with the rest of the request."""
    req = " ".join(request.split())[:600]
    return (f"Picked {letter} ({title}). Continue with the rest of the request" + (f" (“{req}”)" if req else "")
            + ": add on this design what the concept left out (material, finish or texture, holes, sizes, features). "
              "The pick is made: do not propose concepts again.")


def continue_after_pick(st, gid: str, project: str) -> dict:
    """After the person picks concept `project` of group gid on the board, run the conversation that proposed it once
    more, so what the concepts left out gets done. Once per group: a second call (or a pick the agent made with
    pick_concept, which never comes here) sends nothing. Returns {"sent": bool, "conversation", "message", "why"}."""
    g = _read(st, gid)
    if g.get("state") != "picked" or g.get("picked") != project:
        return {"sent": False, "why": "not picked"}
    if g.get("continued"):
        return {"sent": False, "why": "already continued", "conversation": g["continued"].get("conversation")}
    cid = proposer(st, gid)
    if not cid:
        return {"sent": False, "why": "no conversation proposed these concepts"}
    from .conversations import Conversations
    store = Conversations(st.root)
    mem = next((m for m in g["members"] if m["project"] == project), {})
    msg = continue_message(mem.get("letter") or "?", mem.get("title") or "", _request_text(store, cid, gid))
    chat = getattr(st, "chat", None)
    out = {"sent": False, "conversation": cid, "message": msg}
    if chat is None:
        return {**out, "why": "no chat engine"}
    if chat.running(cid):                              # the agent is still answering: the app puts it in the box
        return {**out, "why": "running"}
    # recorded before the run starts, so a second pick request (a double click) cannot send it twice, and with the
    # index the message's user event will have, so the run it starts can never open a second board
    try:
        nxt = len(store.events(cid))
    except Exception:                                  # noqa: BLE001
        nxt = None
    g["continued"] = {"conversation": cid, "ts": time.time(), "request": nxt}
    _write(st, g)
    try:
        job = chat.send(msg, conversation=cid, project=project)
    except Exception as e:                             # noqa: BLE001 - the pick stands; the app offers the message
        g.pop("continued", None)
        _write(st, g)
        return {**out, "why": str(e)}
    try:                                               # the user event just written: the request that continues
        g["continued"]["request"] = store.request_index(cid)
        _write(st, g)
    except Exception:                                  # noqa: BLE001 - the index written before stands
        pass
    return {**out, "sent": True, "job": job.id}


def picked_in_this_request(st, conversation: str | None) -> dict | None:
    """The group whose pick this conversation's current request is continuing (continue_after_pick), or None: such a
    request carries on with the picked design and never proposes concepts again."""
    if not conversation:
        return None
    from .conversations import Conversations, ConversationError
    store = Conversations(st.root)
    try:
        meta = store.meta(conversation)
        now = store.request_index(conversation)
    except ConversationError:
        return None
    for e in meta.get("designs") or []:
        gid = e.get("group") if isinstance(e, dict) else None
        if not gid or e.get("project"):
            continue
        try:
            g = _read(st, gid)
        except StudioError:
            continue
        c = g.get("continued") or {}
        if c.get("conversation") == conversation and c.get("request") is not None and c.get("request") == now:
            return g
    return None


def dismiss(st, gid: str, keep: str = "all", by: str = "you") -> dict:
    """Close an open group without picking. keep="all": every concept stays as an ordinary design (it leaves the
    group and keeps its own name); keep="none": every concept goes to the trash (recoverable from <data>/.trash)."""
    if keep not in ("all", "none"):
        raise StudioError("keep is \"all\" or \"none\".", "Keep every concept as a design, or move them all to the trash.")
    g = _read(st, gid)
    if g["state"] != "open":
        raise StudioError("This concept group is already closed.", status=409, state=g["state"], picked=g.get("picked"))
    kept, trashed = [], []
    for m in g["members"]:
        if m.get("trashed"):
            continue
        if keep == "none":
            try:
                st.delete_project(m["project"])
                m["trashed"] = True
                trashed.append(m["project"])
            except StudioError as e:
                if getattr(e, "status", 400) == 404:
                    m["trashed"] = True
                else:
                    m["kept_because"] = str(e)
                    kept.append(m["project"])
            continue
        try:
            with st.lock(m["project"]):
                p = st.load(m["project"])
                p.pop("concept", None)
                st.decide(p, "concept", f"Kept concept {m['letter']} ({m['title']}) of “{g['name']}” as a design of its own.")
                st.save(p)
            kept.append(m["project"])
        except StudioError as e:
            if getattr(e, "status", 400) == 404:
                m["trashed"] = True
            else:
                raise
    g.update(state="dismissed", dismissed=keep, dismissed_at=time.time())
    _write(st, g)
    from .conversations import Conversations
    store = Conversations(st.root)
    for c in store.list(limit=100000):              # the conversations that proposed them say the group is closed
        if any(e.get("group") == gid and not e.get("project") for e in c.get("designs") or []):
            try:
                store.record(c["id"], None, "concept", group=gid, front=False, state="dismissed")
            except Exception:
                pass
    if kept:
        st.activity(kept[0], "concepts", f"Kept {len(kept)} concepts of {g['name']} as designs", group=gid, by=by)
    return {"dismissed": gid, "keep": keep, "kept": kept, "trashed": trashed, "group": board(st, gid, compute=False)}


# ---- command line: form concepts [<group-or-project> | pick <group> <project> [--keep-others]
#                                   | dismiss <group> [--discard]] ---------------------------------------------

def main(argv: list[str]) -> int:
    from . import config
    from .studio import Studio

    def out(obj):
        print(json.dumps(obj, indent=1, default=str, ensure_ascii=False))
    st = Studio(config.load())
    try:
        if not argv:
            out({"groups": groups(st, "open")})
        elif argv[0] == "pick":
            rest = [a for a in argv[1:] if not a.startswith("--")]
            if len(rest) != 2:
                out({"error": {"message": "Usage: form concepts pick <group> <project> [--keep-others]"}})
                return 2
            out(pick(st, rest[0], rest[1], "--keep-others" in argv, by="cli"))
        elif argv[0] == "dismiss":
            rest = [a for a in argv[1:] if not a.startswith("--")]
            if len(rest) != 1:
                out({"error": {"message": "Usage: form concepts dismiss <group> [--discard]"}})
                return 2
            out(dismiss(st, rest[0], "none" if "--discard" in argv else "all", by="cli"))
        elif argv[0] in ("--all", "all"):
            out({"groups": groups(st, "all")})
        else:
            arg = argv[0]
            gid = arg if GID_RE.fullmatch(arg) and _file(st, arg).exists() else group_of(st, arg)
            if not gid:
                raise StudioError(f"“{arg}” is neither a concept group nor a concept's project.",
                                  "List the open groups with `form concepts`.", status=404)
            out(board(st, gid))
    except StudioError as e:
        out({"error": e.public()})
        return 2
    finally:
        st.kernel.stop()
    return 0
