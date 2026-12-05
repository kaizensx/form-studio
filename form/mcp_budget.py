"""A result budget for the MCP tools: what an agent reads stays small enough to read whole.

Every tool result an agent gets over stdio passes through `budget()` (form/mcp_server.py registers each tool with it):

- JSON is compact (no indentation): a pretty-printed result costs 15-35 % more for nothing.
- A result over CAP characters is never cut blindly, and never left for the client to swap for "saved to a file" (an
  in-app agent cannot read that file): the agent gets a summary that leads with the verdicts, states and numbers,
  lists and long texts shortened with a pointer to the rest (an absolute file path is never shortened: cut, it
  names no file), and `get_result(id, path=)` reads any part of the full
  result, a page at a time.
- A poll (get_job, get_strength_study, get_study, ...) answers with what changed since the same poll last answered;
  the keys that did not change are named, and the whole result stays readable with get_result.
- A design's warnings (preflight findings, warnings) are said once: the next result for the same design names how
  many it repeats instead of repeating them.

The budget is on for the stdio server agents use (form/mcp_server.py main()) and with FORM_RESULT_BUDGET=1; `form
tool` and the HTTP API, which read whole results in code, keep them whole."""
from __future__ import annotations

import json
import os
import re
import threading
from collections import OrderedDict
from typing import Any

CAP = 20_000                 # characters of one result an agent reads at once
#: reference texts an agent reads whole to write code from (a guide, a design's source, an exemplar): a contract cut
#: in two costs a turn and its thread, so they get twice the room (still far below what a client moves to a file)
READ_CAP = 40_000
READS = {"design_guide", "get_design_source", "design_examples"}
KEEP = 64                    # full results kept for get_result (the oldest go first)

#: tools that are asked again and again for the same thing while it runs: they answer with what changed
POLLS = {"get_job", "get_strength_study", "get_study", "get_inverse_design", "get_topology", "list_studies"}
#: the arguments that name what a poll is about (the rest, such as wait_s, do not)
_POLL_KEYS = ("project", "job", "study", "id", "search", "run", "kind")
#: keys a poll's answer always carries, changed or not
_ALWAYS = ("state", "status", "job", "study", "project", "progress", "fraction", "done", "verdict", "headline",
           "error", "rev", "revision", "next")
#: keys said once per design: their items are not repeated in the next result for the same design
_ONCE = ("preflight", "warnings")
#: what a summary leads with
_FIRST = ("verdict", "ok", "passed", "pass", "state", "status", "headline", "summary", "blocking", "failing", "error",
          "reasons", "completeness", "result", "converged", "safety_factor", "evidence", "next")

_lock = threading.Lock()
_store: OrderedDict[str, Any] = OrderedDict()
_polls: dict[str, Any] = {}
_said: dict[str, set] = {}
_n = [0]
ON = {"on": False}


def active() -> bool:
    return ON["on"] or os.environ.get("FORM_RESULT_BUDGET", "").strip().lower() in ("1", "on", "true", "yes")


def reset() -> None:
    """Forget every kept result, poll and warning (tests)."""
    with _lock:
        _store.clear()
        _polls.clear()
        _said.clear()


def compact(obj: Any) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False, default=str)


def keep(obj: Any) -> str:
    """Keep a full result for get_result; returns its id."""
    with _lock:
        _n[0] += 1
        rid = f"r{_n[0]}"
        _store[rid] = obj
        while len(_store) > KEEP:
            _store.popitem(last=False)
        return rid


def kept(rid: str) -> Any:
    with _lock:
        if rid not in _store:
            raise KeyError(rid)
        return _store[rid]


# ---- shaping before the budget ---------------------------------------------------------------------------------------

def _poll_key(name: str, args: dict) -> str:
    return name + ":" + compact({k: args.get(k) for k in _POLL_KEYS if args.get(k) not in (None, "")})


def poll_delta(name: str, args: dict, out: dict) -> dict:
    """The poll's answer as what changed since the same poll last answered. A first answer, or one asked for in
    full (full=True, field=True), is whole."""
    if name not in POLLS or not isinstance(out, dict) or args.get("full") or args.get("field"):
        return out
    key = _poll_key(name, args)
    with _lock:
        prev = _polls.get(key)
        _polls[key] = out
    if not isinstance(prev, dict):
        return out
    same = [k for k in out if k in prev and prev[k] == out[k] and k not in _ALWAYS]
    if not same:
        return out
    rid = keep(out)
    delta = {k: v for k, v in out.items() if k not in same}
    gone = [k for k in prev if k not in out]
    delta["delta"] = {"unchanged_since_last_poll": same, **({"gone": gone} if gone else {}),
                      "full": f"get_result(id='{rid}')"}
    return delta


def _delta(prev: Any, now: Any, depth: int) -> tuple[Any, bool]:
    """(what changed in `now` since `prev`, whether anything did): dicts key by key down to `depth` levels, anything
    else whole."""
    if prev == now:
        return None, False
    if depth > 0 and isinstance(prev, dict) and isinstance(now, dict):
        out = {}
        for k, v in now.items():
            d, ch = _delta(prev.get(k, _MISSING), v, depth - 1) if k in prev else (v, True)
            if ch:
                out[k] = d
        gone = [k for k in prev if k not in now]
        if gone:
            out["_gone"] = gone
        return out, True
    return now, True


_MISSING = object()


def pass_delta(key: str, out: dict, full: bool = False, always: tuple = ()) -> dict:
    """A repeated pass of the same work (a critique of the same design) as what changed since the last pass, two
    levels deep: a metric that moved is said, the ones that did not are named. The first pass, and full=True, are
    whole; the whole pass stays readable with get_result."""
    with _lock:
        prev = _polls.get("pass:" + key)
        _polls["pass:" + key] = out
    if full or not isinstance(prev, dict):
        return out
    rid = keep(out)
    delta, _ = _delta(prev, out, 2)
    delta = delta if isinstance(delta, dict) else {}
    res = {k: out[k] for k in always if k in out}
    res.update({k: v for k, v in delta.items() if k not in res})
    res["since_last_pass"] = {"unchanged": [k for k in out if k not in delta and k not in always],
                              "whole_pass": f"get_result(id='{rid}')",
                              "note": "Only what changed since the last pass of this design is shown; within "
                                      "metrics and aesthetic only the entries that changed."}
    return res


def _item_key(x: Any) -> str:
    if isinstance(x, dict):
        x = {k: x.get(k) for k in ("rule", "kind", "feature", "message", "id", "label") if k in x} or x
    return compact(x)


def once(project: str | None, out: dict) -> dict:
    """Warnings already said for this design are not said again: the result names how many it repeats. A warning
    that went away and comes back is said again."""
    if not project or not isinstance(out, dict):
        return out
    hit = [k for k in _ONCE if isinstance(out.get(k), list) and out[k]]
    if not hit:
        return out
    out = dict(out)
    with _lock:
        for k in hit:
            sk = f"{project}\x00{k}"
            now = {_item_key(x): x for x in out[k]}
            before = _said.get(sk, set()) & set(now)           # forget the ones that went away
            new = [x for key, x in now.items() if key not in before]
            _said[sk] = before | set(now)
            if len(new) < len(now):
                out[k] = new
                out[f"{k}_said_before"] = len(now) - len(new)
                if not new:
                    out.pop(k)
    return out


# ---- the summary of a result over the cap ---------------------------------------------------------------------------

def _path(base: str, k) -> str:
    return f"{base}.{k}" if base else str(k)


#: what names an item of a list: kept in every summarised item, so a summary can still be searched by id
_IDENT = ("id", "ref", "name", "key", "kind", "label", "state", "status", "verdict")


def _order(d: dict) -> list:
    first = [k for k in _IDENT if k in d and not isinstance(d[k], (dict, list))]
    first += [k for k in _FIRST if k in d and k not in first]
    small = [k for k in d if k not in first and not isinstance(d[k], (dict, list))]
    rest = [k for k in d if k not in first and k not in small]
    return first + small + rest


def _tally(items: list) -> dict | None:
    """PASS / FAIL counts of a list of rows that carry a status, so a summary still says how many failed."""
    for f in ("status", "verdict", "result", "ok", "pass", "passed"):
        vals = [it.get(f) for it in items if isinstance(it, dict) and f in it]
        if len(vals) >= 2 and all(isinstance(v, (str, bool)) for v in vals):
            out: dict = {}
            for v in vals:
                out[str(v)] = out.get(str(v), 0) + 1
            return {f: out}
    return None


_ABS = re.compile(r"^(/|~/|[A-Za-z]:[\\/]|\\\\)[^\n]*$")


def is_path(x: str) -> bool:
    """Whether a string is one absolute file path: a path cut short names no file, so it is never shortened."""
    return len(x) <= 1024 and bool(_ABS.match(x))


def _shrink(x: Any, lv: dict, rid: str, path: str, depth: int) -> Any:
    more = lambda: f"get_result(id='{rid}', path='{path}')"          # noqa: E731
    if isinstance(x, str):
        if len(x) <= lv["str"] or is_path(x):
            return x
        return x[:lv["str"]] + f"… (+{len(x) - lv['str']:,} chars: {more()})"
    if isinstance(x, dict):
        if depth >= lv["depth"]:
            ident = {k: x[k] if not isinstance(x[k], str) or is_path(x[k]) else x[k][:80] for k in _IDENT
                     if k in x and not isinstance(x[k], (dict, list))}
            return {**ident, "…": f"{len(x)} keys: {more()}"} if ident else f"{{{len(x)} keys: {more()}}}"
        out = {}
        for i, k in enumerate(_order(x)):
            if i >= lv["keys"]:
                out["…"] = f"{len(x) - i} more keys ({', '.join(map(str, list(_order(x))[i:i + 8]))}…): {more()}"
                break
            out[k] = _shrink(x[k], lv, rid, _path(path, k), depth + 1)
        return out
    if isinstance(x, list):
        if depth >= lv["depth"]:
            return f"[{len(x)} items: {more()}]"
        n = lv["list"]
        out = [_shrink(v, lv, rid, _path(path, i), depth + 1) for i, v in enumerate(x[:n])]
        if len(x) > n:
            t = _tally(x)
            out.append({"…": f"{len(x) - n} more of {len(x)}", **({"all_counted": t} if t else {}), "read": more()})
        return out
    return x


_LEVELS = ({"str": 16000, "list": 400, "depth": 10, "keys": 200}, {"str": 8000, "list": 100, "depth": 9, "keys": 120},
           {"str": 4000, "list": 60, "depth": 8, "keys": 100}, {"str": 2000, "list": 40, "depth": 8, "keys": 80}, {"str": 600, "list": 16, "depth": 6, "keys": 50},
           {"str": 240, "list": 8, "depth": 5, "keys": 40}, {"str": 140, "list": 5, "depth": 4, "keys": 30},
           {"str": 100, "list": 3, "depth": 3, "keys": 24}, {"str": 80, "list": 2, "depth": 2, "keys": 20},
           {"str": 60, "list": 1, "depth": 1, "keys": 16})


def summarise(obj: Any, rid: str, cap: int = CAP, base: str = "") -> Any:
    """obj shortened to fit cap: verdicts, states and numbers first, every cut naming the get_result call that
    reads it."""
    for lv in _LEVELS:
        s = _shrink(obj, lv, rid, base, 0)
        if len(compact(s)) <= cap - 400:
            return s
    return _shrink(obj, {"str": 40, "list": 0, "depth": 1, "keys": 10}, rid, base, 0)


def _plan_step(s: Any) -> Any:
    if not isinstance(s, dict):
        return s
    out = {k: s[k] for k in ("step", "id", "label", "risk", "risk_why", "retries", "then") if k in s}
    if s.get("how"):
        out["how"] = str(s["how"])[:200]
    r = s.get("route")
    if r:
        out["route"] = r.get("route") if isinstance(r, dict) else r
    if s.get("helpers"):
        out["helpers"] = s["helpers"]
    if isinstance(s.get("fallback"), list):
        out["fallback"] = [str(x)[:120] for x in s["fallback"][:3]]
    c = s.get("call")
    if isinstance(c, dict):
        out["call"] = {"tool": c.get("tool"), "with": str(c.get("with") or "")[:200],
                       **{k: (v.get("tool") if isinstance(v, dict) else v) for k, v in c.items()
                          if k not in ("tool", "with")}}
    return out


def _plan_design(out: Any) -> Any:
    """plan_design over the cap: every step stays (the chat ticks them off), each with its id, label, construction,
    risk, fallback and call; the long route plans and the echoed features are what get_result reads."""
    if not isinstance(out, dict):
        return out
    out = dict(out)
    if isinstance(out.get("steps"), list):
        out["steps"] = [_plan_step(x) for x in out["steps"]]
    plan = out.get("plan")
    if isinstance(plan, dict):
        out["plan"] = {k: v for k, v in plan.items() if k not in ("features", "feature_routes", "steps")}
        if isinstance(plan.get("features"), list):
            out["plan"]["features"] = [f.get("id") if isinstance(f, dict) else f for f in plan["features"]]
    return out


_STUDY_KEYS = ("id", "label", "group", "stage", "state", "headline", "evidence", "rev", "head", "why", "tool", "heavy")


def _list_studies(out: Any) -> Any:
    """list_studies over the cap: every entry stays, by its id, state and headline (what an agent picks a study by
    and checks); each entry's card, documentation and inputs are what get_result reads."""
    if not isinstance(out, dict) or not isinstance(out.get("entries"), list):
        return out
    out = dict(out)
    rows = []
    for e in out["entries"]:
        if not isinstance(e, dict):
            rows.append(e)
            continue
        r = {k: e[k] for k in _STUDY_KEYS if k in e}
        nx = e.get("next")
        if isinstance(nx, dict):
            r["next"] = {k: nx[k] for k in ("kind", "label") if k in nx}
        rows.append(r)
    out["entries"] = rows
    return out


#: a tool's own lighter form, tried before the generic summary: what its result is for stays whole
LIGHTER = {"plan_design": _plan_design, "list_studies": _list_studies}


def over(obj: Any, cap: int = CAP, name: str = "") -> Any:
    """A result over cap as a summary with its id; within cap, unchanged."""
    if name in READS:
        cap = max(cap, READ_CAP)
    size = len(compact(obj))
    if size <= cap:
        return obj
    rid = keep(obj)
    head = {"result_id": rid, "summarised": f"{size:,} characters in full; this is a summary. "
                                            f"get_result(id='{rid}', path='a.b.0') reads any part, a page at a time."}
    light = LIGHTER[name](obj) if name in LIGHTER else obj
    if light is not obj and len(compact(light)) <= cap - 400:
        return {**head, **light} if isinstance(light, dict) else {**head, "result": light}
    s = summarise(light, rid, cap)
    if isinstance(s, dict):
        return {**head, **s}
    return {**head, "result": s}


def read(rid: str, path: str = "", offset: int = 0, limit: int = CAP) -> dict:
    """get_result: one part of a kept result, itself within the budget."""
    obj = kept(rid)
    at = obj
    parts = [p for p in path.replace("[", ".").replace("]", "").split(".") if p != ""]
    for i, p in enumerate(parts):
        if isinstance(at, list):
            try:
                at = at[int(p)]
                continue
            except (ValueError, IndexError):
                raise KeyError(f"{'.'.join(parts[:i + 1])}: a list of {len(at)} items is read by its index") from None
        if isinstance(at, dict) and p in at:
            at = at[p]
            continue
        keys = list(at)[:30] if isinstance(at, dict) else []
        raise KeyError(f"no '{p}' at '{'.'.join(parts[:i])}'" + (f"; keys: {', '.join(map(str, keys))}" if keys else ""))
    limit = max(500, min(int(limit or CAP), CAP))
    offset = max(0, int(offset or 0))
    out: dict = {"id": rid, "path": path}
    if isinstance(at, str):
        out["value"] = at[offset:offset + limit]
        out["chars"] = len(at)
        if offset + limit < len(at):
            out["next_offset"] = offset + limit
        return out
    if isinstance(at, list) and (offset or len(compact(at)) > limit):
        page, size = [], 0
        for v in at[offset:]:
            n = len(compact(v)) + 1
            if page and size + n > limit - 600:
                break
            page.append(v)
            size += n
        end = offset + len(page)
        out.update({"items": f"{offset}-{end - 1} of {len(at)}", "value": page})
        if end < len(at):
            out["next_offset"] = end
        if len(compact(out)) > limit:
            out["value"] = summarise(page, rid, limit, path)
        return out
    if len(compact(at)) > limit:
        out["value"] = summarise(at, rid, limit, path)
        out["note"] = "Summarised: read a deeper path for the rest."
    else:
        out["value"] = at
    return out


# ---- the wrapper ----------------------------------------------------------------------------------------------------

def _as_json(text: str):
    t = text.lstrip()
    if not t or t[0] not in "{[":
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def shape(name: str, args: dict, out: Any) -> Any:
    """One payload (a dict or list) after the poll and the once-per-design rules, within the cap."""
    if isinstance(out, dict):
        out = poll_delta(name, args, out)
        out = once(args.get("project") if isinstance(args.get("project"), str) else None, out)
    return over(out, CAP, name)


def budget(name: str, args: dict, result: Any) -> Any:
    """A tool's return value within the budget: dicts and JSON text compact and capped, images and plain text as
    they are."""
    if not active() or name == "get_result":
        return result
    if isinstance(result, (dict, list)) and not _has_blocks(result):
        return compact(shape(name, args, result))
    if isinstance(result, str):
        j = _as_json(result)
        return compact(shape(name, args, j)) if j is not None else _cap_text(result)
    if isinstance(result, (list, tuple)):
        out = []
        for x in result:
            if isinstance(x, (dict,)):
                out.append(compact(shape(name, args, x)))
            elif isinstance(x, str):
                j = _as_json(x)
                out.append(compact(shape(name, args, j)) if j is not None else _cap_text(x))
            else:
                out.append(x)
        return out
    return result


def _has_blocks(x) -> bool:
    """A list that holds images or content blocks (a tool's mixed result), not data. A list of text alone is content
    too (each string one text block: edit_design(look=False) returns [its JSON]); it is budgeted item by item, never
    turned into the JSON of a list of strings."""
    if not isinstance(x, list):
        return False
    if x and all(isinstance(v, str) for v in x):
        return True
    return any(not isinstance(v, (dict, list, str, int, float, bool, type(None))) for v in x)


def _cap_text(text: str) -> str:
    if len(text) <= CAP:
        return text
    rid = keep(text)
    return (text[:CAP - 300] + f"\n… ({len(text) - CAP + 300:,} more characters: get_result(id='{rid}', "
                               f"offset={CAP - 300}) reads on)")
