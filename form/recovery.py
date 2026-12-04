"""After a timeout, the next call: what to do instead of the same call again.

A quarter of the tool time in the owner's agent runs went to calls that ran out of time, and the same calls were then
made again unchanged (analyze three times, 626 + 678 + 510 s; an identical tolerance_stack twice, 300 s each). A
timeout's result said only "Nothing was saved". Now it says:

    next          [{"call": "analyze(project='p', map='section')", "why": "..."}, ...]  cheaper calls, best first
    competing     [{"op": "export", "project": "q", "s": 212.0}, ...]  other kernel work that was running meanwhile
    retry         when the same call may be tried again (it is refused before then unless force=True)

    recovery.next_calls("analyze", {"project": "p", "map": "thickness"}, info, size)
    recovery.remember(call_key, message, next, competing)      # the MCP server, on a timeout
    recovery.refused(call_key, force)                          # before running a call: the cached failure, or None

The same call (the tool and a digest of its arguments, force left out) is refused for RETRY_S after it timed out,
with the cached failure and the cheaper calls, unless force=True or the work that competed with it has finished
since (then the same call may well fit). Kept in memory for this server process only."""
from __future__ import annotations

import threading
import time

RETRY_S = 600.0              # an identical call is refused this long after it timed out
_lock = threading.Lock()
_seen: dict = {}             # call key -> {"t", "message", "next", "competing", "tool"}

# Per tool: cheaper calls, in the order to try them. {p} is the project id; {feature} the feature that ran out.
_NEXT: dict[str, list[tuple[str, str]]] = {
    "analyze": [
        ("analyze(project='{p}', map='section')", "a section map reads layer slices, not every face of the solid"),
        ("measure(project='{p}', at=[x, y, z])", "one place on one part: the nearest face and its wall, in a second"),
        ("run_pipeline(project='{p}', wait_s=5) then get_job(project='{p}', job=...)",
         "the checks (the thinnest wall among them) run as a background job with their own, longer limit"),
    ],
    "tolerance_stack": [
        ("tolerance_stack(project='{p}', ..., params=[the two or three parameters you suspect])",
         "fewer parameters: each one is a rebuild of the loop's parts"),
        ("tolerance_stack(project='{p}', ..., samples=2000)", "fewer Monte Carlo samples"),
        ("tolerance_stack(project='{p}', a=..., b=... on one part pair)", "a shorter loop: two parts, not the chain"),
    ],
    "run_pipeline": [
        ("export_part(project='{p}', part='<part id>')", "one part's STEP and STL, in seconds"),
        ("design_guide(topic='large')", "large assemblies: identical parts written once, small parts, export per part"),
        ("get_job(project='{p}', job=...)", "a pipeline still running: wait for it instead of starting it again"),
    ],
    "strength_study": [
        ("strength_study(project='{p}', ..., mesh={{'levels_max': 1, 'dof_max': 60000}})", "one mesh level, fewer unknowns: a first answer, refined after"),
        ("strength_study(project='{p}', ..., run_now=False) then run_study(...)", "set it up, then run it as a job"),
    ],
    "mass_properties": [
        ("mass_properties(project='{p}', part='<part id>')", "one part, not the whole assembly"),
    ],
    "analyze_assembly": [
        ("analyze_assembly(project='{p}', references=[two parts])", "one pair of parts first"),
    ],
    "motion_study": [
        ("motion_study(project='{p}', ..., frames=13, clearance=False)", "fewer frames, no clearance sweep"),
    ],
    "drawing": [
        ("drawing(project='{p}', prove=False)", "the views first, the proof of the dimensions after"),
    ],
    "render": [
        ("render(project='{p}', view='iso')", "one view, not a sheet"),
    ],
}
_BUILD_TOOLS = ("create_design", "update_design", "edit_design", "commit_change", "preview_change", "add_feature",
                "intent_edit", "repair_feature", "redefine_feature", "place_part", "refine_design")
_BUILD = [
    ("edit_design(project='{p}', ops=[{{'op': 'suppress', 'feature': '{feature}'}}])",
     "leave the feature that ran out in the source, not built, and go on with the rest"),
    ("edit_design(project='{p}', ops=[one feature at a time], partial=True)",
     "one feature per call: the features before it load from their checkpoints; partial keeps what built"),
    ("design_guide(topic='large')", "large assemblies: build part by part, copy identical parts, keep features small"),
]


def next_calls(tool: str, args: dict | None, info: dict | None = None, size: dict | None = None) -> list[dict]:
    """Cheaper calls for a call that ran out of time, best first: [{"call", "why"}]."""
    args = args or {}
    info = info or {}
    p = str(args.get("project") or "<project>")
    feature = str(info.get("feature") or "<feature>")
    rows = list(_NEXT.get(tool, []))
    if tool in _BUILD_TOOLS or (info.get("feature") and tool not in _NEXT):
        rows = [r for r in _BUILD if info.get("feature") or "{feature}" not in r[0]] + rows
    if tool == "analyze" and str(args.get("map") or "thickness") == "section":
        rows = [r for r in rows if "map='section'" not in r[0]]
    if (size or {}).get("solids", 1) and int((size or {}).get("solids") or 1) > 1 and tool not in ("run_pipeline",):
        rows.append(("export_part(project='{p}', part='<part id>')",
                     f"this design has {int(size['solids'])} solids: work on one part at a time"))
    if not rows:
        rows = [("run_pipeline(project='{p}', wait_s=5) then get_job(project='{p}', job=...)",
                 "run it as a background job and poll it, instead of waiting on one call")]
    out, seen = [], set()
    for call, why in rows:
        c = call.format(p=p, feature=feature)
        if c not in seen:
            seen.add(c)
            out.append({"call": c, "why": why})
    return out


def text(next_: list[dict], competing: list[dict] | None = None) -> str:
    """The lines a timeout's message ends with."""
    lines = []
    if next_:
        lines.append("Do not repeat this call unchanged. Cheaper next: " +
                     "; or ".join(f"{n['call']} ({n['why']})" for n in next_[:3]) + ".")
    if competing:
        lines.append("Other kernel work was running meanwhile: " + ", ".join(
            f"{c.get('op')}{(' of ' + c['project']) if c.get('project') else ''} ({c.get('s', 0):.0f} s)"
            for c in competing[:4]) + "; when it ends the same call may fit (get_job says when).")
    return " ".join(lines)


def remember(key: str, message: str, next_: list[dict], competing: list[dict] | None = None, tool: str = "") -> None:
    if not key:
        return
    now = time.time()
    with _lock:
        for k in [k for k, v in _seen.items() if now - v["t"] > RETRY_S]:
            del _seen[k]
        _seen[key] = {"t": now, "message": message, "next": next_, "competing": list(competing or []), "tool": tool}


def forget(key: str) -> None:
    with _lock:
        _seen.pop(key, None)


def refused(key: str, force: bool = False, busy_now: list | None = None) -> dict | None:
    """The cached timeout of this exact call when it is to be refused now, else None. Not refused: force=True, more
    than RETRY_S since, or the work that competed with it has finished (busy_now: the kernel work running now)."""
    if not key or force:
        return None
    with _lock:
        hit = _seen.get(key)
    if hit is None:
        return None
    age = time.time() - hit["t"]
    if age > RETRY_S:
        forget(key)
        return None
    if hit["competing"] and busy_now is not None and not busy_now:
        forget(key)                                  # it competed with work that is over: let it try again
        return None
    return {**hit, "age_s": round(age, 1), "retry_in_s": round(RETRY_S - age, 0)}


def refusal_text(hit: dict, has_force: bool) -> str:
    return (f"This exact call timed out {hit['age_s']:.0f} s ago and would very likely time out again: "
            f"{hit['message']}\n" + text(hit.get("next") or []) +
            (f" To run it again anyway, pass force=True (or wait {hit['retry_in_s']:.0f} s)."
             if has_force else f" Change an argument, or wait {hit['retry_in_s']:.0f} s to try it unchanged."))
