"""What a reply rests on, read from the tool log: never from what the model says about itself.

A reply in the conversation ends in Sources. Each source is one tool call of that turn whose result says how its
content is known, numbered in the order the calls were made. This module decides, from a tool's name, its input and
its result, whether the call is a source, what to call it and which evidence class it carries.

The class comes from the result's own `evidence` field when it has one (the engine writes it: computed, simulated,
specified, measured, assumed, opened). A few tools have a class by what they are, whatever they return: a document
or a link that was read is OPENED, a measurement the person answered is MEASURED, a number the kernel read off the
solid is COMPUTED, a slice or a stock run is SIMULATED. A call that failed, or whose result names no class and whose
tool has none, is not a source: the block would rather be short than invented.

`figures` are the numbers that stand in the result (with a decimal point, or three digits and more), kept without
thousands separators. The conversation marks a number in the reply with a source's index only when it is among them:
the same value as written ("7,960" is 7960, "276.0" is 276), or the result's value rounded to the decimals the reply
gives ("0.84" for 0.8432). Every result of the turn, a source or not, keeps its figures, so a reply whose figures
come from any tool result is never called "model knowledge".
"""
from __future__ import annotations

import json
import re
from pathlib import PurePosixPath
from urllib.parse import urlparse

CLASSES = ("simulated", "computed", "specified", "opened", "measured", "assumed")

# tool -> (what the source is called, its class by nature or None: then the result must name one)
TOOLS = {
    "read_document": ("{file}", "opened"),
    "fetch_link": ("{host}", "opened"),
    "import_reference": ("{file}", "opened"),
    "resolve_model_page": ("{host}", "opened"),
    "ask_measurement": ("Your measurement", "measured"),
    "measure": ("Measured on the solid", "computed"),
    "mass_properties": ("Mass properties", "computed"),
    "geometry_diff": ("Geometry compared between revisions", "computed"),
    "compare_to_reference": ("Compared with the reference", "computed"),
    "analyze": ("Analysis of the solid", "computed"),
    "analyze_selection": ("Analysis of the selection", "computed"),
    "print_simulation": ("Print simulation", "simulated"),
    "cam_simulate": ("Stock simulation", "simulated"),
    "strength_study": ("Strength study", None),
    "get_strength_study": ("Strength study", None),
    "run_study": ("Study", None),
    "get_study": ("Study", None),
    "get_project": ("Checks and state", None),
    "verify": ("Verification", None),
    "calculate": ("Calculation", None),
    "standard_part": ("Standard part", None),
    "manufacturability": ("Manufacturability", None),
    "estimate_cost": ("Cost estimate", None),
    "motion_study": ("Motion study", None),
    "bom": ("Parts list", None),
    "drawing": ("Drawing", None),
    "reconstruct": ("Reconstruction", None),
    "compare_reconstructions": ("Reconstruction routes compared", "computed"),
    "triage": ("Triage", None),
    "compare_revisions": ("Revisions compared", "computed"),
    "game_asset": ("Game asset", "computed"),
}
_WORD = re.compile(r"\b(" + "|".join(CLASSES) + r")\b", re.I)
# a figure in a result (JSON: never grouped, "[8000,4000]" is two): a decimal, or three digits and more
_FIGURE = re.compile(r"(?<![\w.])(?:\d+\.\d+|\d{3,})(?![\w]|\.\d|-[A-Za-z])")
# a figure in a reply's prose may group its thousands ("7,960"; "12 500" with a thin or no-break space)
_SEP = ",\u202f\u2009\u00a0"
PROSE_FIGURE = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:[" + _SEP + r"]\d{3})+(?:\.\d+)?|\d+\.\d+|\d{3,})(?![\w]|[.,]\d|-[A-Za-z])")
_TITLE_KEYS = ("title", "study", "name", "label")
MAX_FIGURES = 200


def figure_key(text: str) -> str:
    """A figure as it is kept: without thousands separators ("7,960" -> "7960")."""
    return re.sub("[" + _SEP + "]", "", text)


def _value(fig: str):
    try:
        return float(figure_key(fig))
    except ValueError:
        return None


def stands_in(fig: str, figs) -> bool:
    """Whether a figure written in a reply stands among a result's figures: the same value, or a result's value
    rounded to the decimals the reply writes (at least one: "120" is never 119.6)."""
    v = _value(fig)
    if v is None:
        return False
    key = figure_key(fig)
    places = len(key.split(".", 1)[1]) if "." in key else 0
    for f in figs or ():
        w = _value(str(f))
        if w is None:
            continue
        if w == v or (places and abs(round(w, places) - v) < 10 ** -(places + 3)):
            return True
    return False


def _json(text: str):
    text = (text or "").strip()
    if not text or text[0] not in "{[":
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _evidence_values(obj, depth: int = 0):
    """Every `evidence` string in a result, the outermost first."""
    if depth > 6:
        return
    if isinstance(obj, dict):
        for k in ("evidence", "evidence_class"):
            if isinstance(obj.get(k), str):
                yield obj[k]
        for v in obj.values():
            if isinstance(v, (dict, list)):
                yield from _evidence_values(v, depth + 1)
    elif isinstance(obj, list):
        for v in obj[:40]:
            yield from _evidence_values(v, depth + 1)


def evidence_class(full: str) -> str:
    """The class a result gives itself: one of CLASSES, another word the engine used (shown as it is), or ""."""
    obj = _json(full)
    if obj is not None:
        other = ""
        for v in _evidence_values(obj):
            m = _WORD.search(v)
            if m:
                return m.group(1).lower()
            other = other or re.sub(r"[^a-z ]", "", v.strip().lower().split(";")[0].split("(")[0]).strip()[:18]
        return other
    m = re.search(r"evidence\W{1,3}(" + "|".join(CLASSES) + r")\b", full or "", re.I)
    return m.group(1).lower() if m else ""


def _input(inp) -> dict:
    if isinstance(inp, dict):
        return inp
    obj = _json(str(inp or ""))
    if isinstance(obj, dict):
        return obj
    out = {}
    # the agent's parser shortens arguments to "key=value key=value" (form/agents/base.py short)
    for m in re.finditer(r"(?:^|\s)(\w+)=(.*?)(?=\s+\w+=|$)", str(inp or "")):
        out.setdefault(m.group(1), m.group(2).strip().strip('"'))
    return out


def _title(name: str, pattern: str, inp: dict, obj) -> str:
    file = str(inp.get("path") or inp.get("file") or inp.get("source") or "")
    url = str(inp.get("url") or inp.get("link") or "")
    if "{file}" in pattern:
        base = PurePosixPath(file.replace("\\", "/")).name if file else ""
        base = re.sub(r"^[0-9a-f]{6}-", "", base)             # an attachment's id prefix (form/conversations.py)
        page = inp.get("page") or inp.get("pages")
        return (base + (f", page {page}" if base and page else "")) or "A file"
    if "{host}" in pattern:
        return (urlparse(url).netloc or url)[:60] or "A link"
    said = ""
    if isinstance(obj, dict):
        for k in _TITLE_KEYS:
            if isinstance(obj.get(k), str) and obj[k].strip():
                said = obj[k].strip()
                break
    title = said if said and len(said) <= 64 else pattern          # the result's own name for itself, else the tool's
    rev = obj.get("rev", obj.get("head")) if isinstance(obj, dict) else None
    if isinstance(rev, int) and not re.search(r"\br\d\d\b", title):
        title += f" on r{rev:02d}"
    return title[:80]


def figures(full: str, prose: bool = False) -> list[str]:
    """The figures of a result (or, prose=True, of a reply), each once, in order, without thousands separators."""
    seen, out = set(), []
    for m in (PROSE_FIGURE if prose else _FIGURE).finditer(full or ""):
        f = figure_key(m.group(0))
        if f not in seen:
            seen.add(f)
            out.append(f)
            if len(out) >= MAX_FIGURES:
                break
    return out


def source_of(name: str, inp, full: str, ok: bool) -> dict | None:
    """The source one tool call is, or None when it is not one. {"title", "how", "figures"}."""
    if not ok or name not in TOOLS:
        return None
    pattern, by_nature = TOOLS[name]
    obj = _json(full)
    if name == "ask_measurement":            # only a number the person gave is a measurement
        if not (isinstance(obj, dict) and obj.get("answered") and obj.get("value") is not None):
            return None
    how = by_nature or evidence_class(full)
    if not how:
        return None
    return {"title": _title(name, pattern, _input(inp), obj), "how": how, "figures": figures(full)}


def plan_steps(full: str) -> list[str]:
    """The steps of a plan_design result, as lines a person reads. [] when the result carries none."""
    obj = _json(full)
    steps = obj.get("steps") if isinstance(obj, dict) else None
    out = []
    for s in steps if isinstance(steps, list) else []:
        if isinstance(s, str):
            line = s
        elif isinstance(s, dict):
            line = next((str(s[k]) for k in ("label", "title", "do", "feature", "name", "text", "step") if s.get(k)), "")
        else:
            line = ""
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            out.append(line[:140])
    return out[:12]


def brief_requirements(full: str) -> list[dict]:
    """What a design_brief result's contract will check, as rows the Designing screen shows while the plan forms:
    [{"kind", "text", "how"}], with "size" [x, y, z] in mm on the row that states the overall size. `how` is how the
    value is known (specified when the brief stated it, measured, else assumed). [] when the result carries none."""
    obj = _json(full)
    con = obj.get("contract") if isinstance(obj, dict) else None
    rows = con.get("assertions") if isinstance(con, dict) else None
    out = []
    for a in rows if isinstance(rows, list) else []:
        if not isinstance(a, dict) or not a.get("kind") or not a.get("text"):
            continue
        text = re.sub(r"\s+", " ", str(a["text"])).strip()
        basis = str((a.get("provenance") or {}).get("basis") or "")
        row = {"kind": str(a["kind"]), "text": text[:80],
               "how": "specified" if basis in ("stated", "specified") else "measured" if basis == "measured" else "assumed"}
        if row["kind"] == "bbox":
            m = re.search(r"([0-9.]+) x ([0-9.]+) x ([0-9.]+) mm", text)
            size = [float(m.group(i)) for i in (1, 2, 3)] if m else []
            if size and all(0 < v < 1e5 for v in size):
                row["size"] = size
        out.append(row)
    return out[:12]


def plan_rows(full: str) -> list[dict]:
    """The steps of a plan_design result as records the conversation ticks while the agent works:
    [{"n", "id", "label", "tool"}]. `id` is the feature the step builds ("" for a step that names none) and `tool` the
    call the plan asks for ("" when it names none). Same order and count as plan_steps."""
    obj = _json(full)
    steps = obj.get("steps") if isinstance(obj, dict) else None
    out = []
    for s in steps if isinstance(steps, list) else []:
        if isinstance(s, str):
            line, fid, tool = s, "", ""
        elif isinstance(s, dict):
            line = next((str(s[k]) for k in ("label", "title", "do", "feature", "name", "text", "step") if s.get(k)), "")
            fid = str(s.get("id") or "")
            call = s.get("call")
            tool = str(call.get("tool") or "") if isinstance(call, dict) else ""
        else:
            continue
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            out.append({"n": len(out) + 1, "id": fid if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", fid) else "",
                        "label": line[:140], "tool": tool})
    return out[:12]


# the calls that write a design's features: the ones a plan's steps are built with
_BUILDS = ("create_design", "update_design", "edit_design", "add_feature", "redefine_feature", "build_candidates", "model_mesh")


def _features_named(args) -> list[str]:
    """The feature ids a call's arguments name, in order: `feature`, and the features of its ops or candidates."""
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return re.findall(r"(?:^|[\s{,\"'])feature[\"']?\s*[=:]\s*[\"']?([A-Za-z_][A-Za-z0-9_]*)", args)
    if not isinstance(args, dict):
        return []
    out = []
    if isinstance(args.get("feature"), str) and args["feature"]:
        out.append(args["feature"])
    for key in ("ops", "candidates"):
        for row in args.get(key) if isinstance(args.get(key), list) else []:
            if isinstance(row, dict) and isinstance(row.get("feature"), str) and row["feature"]:
                out.append(row["feature"])
    return out


def step_for(rows: list[dict], name: str, args, done=()) -> dict | None:
    """The step of the plan this call serves, {"n", "id"}, or None. Never a guess: a call that names a feature serves
    that feature's step; create_design serves the first step when the plan asks for it there and that step is not
    done yet (the skeleton). Any other call serves no step."""
    if not rows or name not in _BUILDS:
        return None
    by_id = {r["id"]: r for r in rows if r.get("id")}
    for fid in _features_named(args):
        if fid in by_id:
            return {"n": by_id[fid]["n"], "id": fid}
    first = rows[0]
    if name == "create_design" and first.get("tool") == "create_design" and first["n"] not in set(done):
        return {"n": first["n"], "id": first.get("id", "")}
    return None


# What may be run again from the conversation, one call at a time: reads, and the calls that build or change a design
# (a failed one changed nothing). Never a release, an export, an install, a download, a question or anything that
# sends data out.
RETRYABLE = frozenset((
    "form_overview get_project get_design_source describe_recipe design_guide design_examples design_brief plan_design "
    "render measure analyze analyze_selection analyze_reference analyze_assembly critique geometry_diff "
    "compare_revisions compare_to_reference reference_residual mass_properties estimate_cost manufacturability "
    "suggest_orientation mesh_preflight read_document setup_status list_variants list_concepts list_annotations "
    "preview_change commit_change create_design update_design edit_design add_feature remove_feature add_text "
    "remove_text redefine_feature place_part run_pipeline reconstruct fit_params build_candidates set_appearance").split())


def retry_note(events: list[dict]) -> str:
    """Calls the person ran again from the conversation since the agent's last reply, as the lines the agent reads
    with the next message. "" when there were none."""
    out = []
    for e in reversed(events):
        if e.get("t") in ("end", "text"):
            break
        if e.get("t") == "act" and e.get("retried"):
            out.append("- " + str(e.get("text", "")))
    if not out:
        return ""
    return ("Since your last reply the person ran these calls again from Form Studio (same arguments):\n"
            + "\n".join(out[::-1]) + "\nRead the design again before you rely on what you saw before.")


def hand_edits(events: list[dict]) -> list[dict]:
    """What the person changed by hand since the agent's last reply: the act events with a revision that follow the
    last `end` (form/modelling_api.py writes them). [{"text", "to"}], oldest first."""
    out = []
    for e in reversed(events):
        if e.get("t") in ("end", "text"):
            break
        if e.get("t") == "act" and e.get("change") and str(e.get("by", "")).lower() == "you":
            out.append({"text": str(e.get("text", "")), "to": e["change"].get("to")})
    return out[::-1]


def hand_note(events: list[dict]) -> str:
    """The same, as the lines the agent reads with the next message. "" when nothing was changed by hand."""
    edits = hand_edits(events)
    if not edits:
        return ""
    lines = ["- " + e["text"] + (f" (r{e['to']:02d})" if isinstance(e["to"], int) else "") for e in edits]
    return ("By hand since your last reply, the person changed the design in Form Studio:\n" + "\n".join(lines)
            + "\nRead the design again with Form Studio's tools before you change it; keep these edits.")


_URL = re.compile(r"https?://[^\s<>\"'`)\]]+", re.I)


def extra_rows(events: list[dict]) -> list[dict]:
    """What the last turn's Sources say beyond the numbered rows, read from the log as the others are:

    - a document, a part or a link the person gave with the message that no tool opened this turn: "opened earlier"
      when a tool of an earlier turn opened it, else "not opened" (a picture goes to the model as it is, so it is
      never listed);
    - "model knowledge" when the reply states figures, no tool result of the turn is a source and none of the reply's
      figures stands in any tool result of the turn (a result keeps its figures in "figures", form/chat.py).
    [{"title", "how"}], without a number: they are not something the reply can point at."""
    last = max((i for i, e in enumerate(events) if e.get("t") == "user"), default=-1)
    if last < 0:
        return []
    user, turn, before = events[last], events[last + 1:], events[:last]

    def opened(evs):
        return [str(e["source"].get("title", "")).lower() for e in evs if e.get("t") == "result" and (e.get("source") or {}).get("how") == "opened"]
    now, earlier = opened(turn), opened(before)
    given = [str(a.get("name") or "") for a in (user.get("attachments") or []) if a.get("kind") in ("pdf", "cad") and a.get("name")]
    for u in _URL.findall(str(user.get("text", ""))):
        host = urlparse(u.rstrip(".,;:!?")).netloc
        if host and host not in given:
            given.append(host)
    rows = []
    for name in given:
        key = name.lower()
        if any(t.startswith(key) for t in now):
            continue
        rows.append({"title": name, "how": "opened earlier" if any(t.startswith(key) for t in earlier) else "not opened"})
    results = [e for e in turn if e.get("t") == "result" and e.get("ok", True)]
    has_source = any(e.get("source") for e in results)
    said = figures(" ".join(str(e.get("text", "")) for e in turn if e.get("t") == "text"), prose=True)
    known = [f for e in results for f in (e.get("figures") or (e.get("source") or {}).get("figures") or figures(str(e.get("text", ""))))]
    if said and not has_source and not any(stands_in(f, known) for f in said):
        rows.append({"title": "No tool result is behind this reply's figures", "how": "model knowledge"})
    return rows
