"""Is it a complete product? The things a design can build and pass every check without, and still not be one.

In the head-to-head runs (2026-12-04) the designs a helper or a tool made passed their checks and still lost to hand
written code on what an engineer looks for first: two mouse shells that met at a flat butt joint with nothing to
locate or hold them, a desk clamp whose jaw was exactly the desk's 25 mm (it will not go on, or it slips off), and a
knob that was a plain puck. None of those is a failed check; each is a missing piece. This module names them from
what the design says about itself, without the kernel:

  joint      two or more parts that rest on each other, and no joint in the code: no lip or rebate, no snap, no
             screw and boss, no pin, magnet, dowel, thread, bayonet or hinge
  clearance  a part that goes over, onto or around something of a given size (a desk, a shaft, a tube, a board)
             sized to that number with no clearance in the code
  grip       a knob, dial, handle or cap turned or held by hand with nothing to hold on to (no flutes, knurl, ribs,
             wings, a grip texture or a skirt). Only the part itself counts: its name, or its request when the name
             does not say what it is. Hardware and process words are not the part ("socket head cap screw", "pull
             direction", "vise grip"), and a part named as something bolted down or built in (a plate, a bracket, an
             enclosure, a mount, a block, a housing) is never held by hand (h2h 11_cnc: "cap screw" in a mounting
             plate's brief asked for a grip on the plate).

Each finding is a prompt with its reason and the helper that fixes it, not a verdict: critique lists them in its
checklist and verify lists them as open, so the agent fixes them or says why not.
"""
from __future__ import annotations

import ast
import re

JOINT = re.compile(r"lip_joint|shell_lip|rebate|tongue|groove|\blip\b|_lip\b|lip_|snap|hook|latch|clip|screw|boss|"
                   r"heat.?set|insert|\bpin\b|pin_|dowel|magnet|thread|bayonet|hinge|dovetail|detent|rivet|bolt|"
                   r"press.?fit|interference|glue|adhesive|weld", re.I)
CLEAR = re.compile(r"clear|gap|play|allow|toler|\btol\b|_tol|fit|slack|backlash|interference", re.I)
MATING = re.compile(r"desk|table|shelf|board|panel|plank|door|worktop|counter|rail|rod|tube|pipe|shaft|bar\b|"
                    r"handlebar|axle|spindle|dowel|post|pole|mast|edge_t|plate_t|sheet_t|card|phone|bottle|cup|"
                    r"cable|wire|battery|pcb", re.I)
HELD = re.compile(r"\bknob|\bdial\b|\bhandle|\bgrip\b|\bcap\b|lid that (twists|unscrews)|thumb.?wheel|\bcrank\b|"
                  r"\blever\b|\bpull\b|drawer pull", re.I)
GRIP = re.compile(r"knurl|flute|fluted|grip|\brib|ribs|ridge|scallop|serrat|wing|lobe|texture|craft\.grip|"
                  r"craft\.handle|skirt|indent|dimple|finger|thumb|polar|PolarLocations|teeth|star", re.I)
# words that name hardware, a process or a direction, not the part: "socket head cap screw", "pull direction"
NOT_HELD = re.compile(r"\b(?:socket|button|pan|flat|hex|cheese|low)?[\s-]*head[\s-]+cap[\s-]+screws?\b|\bcap[\s-]*screws?\b|"
                      r"\bshcs\b|\bbhcs\b|\bend[\s-]+caps?\b|\bhub[\s-]*caps?\b|\bcap\s+nuts?\b|"
                      r"\bpull[\s-]+(?:direction|out|off|force|test|strength|through)\b|\b(?:mould|mold|die)\s+pull\b|"
                      r"\b(?:vise|vice|jaw|chuck|collet)[\s-]+grip\b|\bgrip[\s-]+(?:depth|length|range|force)\b|"
                      r"\bhandl(?:e|es|ed|ing)\s+(?:the|a|an|loads?|forces?|heat|torque)\b|\blever[\s-]+arm\b", re.I)
# a part that is bolted down, built in or carries something: never held or turned by hand, whatever its brief says
FIXED = re.compile(r"\b(?:plate|bracket|mount|mounting|enclosure|housing|case|chassis|panel|frame|base|baseplate|block|"
                   r"flange|adapter|adaptor|spacer|standoff|clamp|bezel|rail|beam|gusset|shim|manifold|fixture|jig|"
                   r"hinge|boss|duct|tray|shelf|stand|holder|clip)s?\b", re.I)
SPLIT = re.compile(r"[\"']split[\"']|parting|\bsplit\(|top_?shell|bottom_?shell|\bhalves\b|\blid\b", re.I)
OVER = re.compile(r"\b(over|onto|around|on|fits?|clamps?|clips?|slides?|hangs?|mounts?)\b", re.I)


def _params(source: str) -> dict:
    """{key: {"label", "default", "group", "doc"}} of the design's Param list (read from the source)."""
    out = {}
    try:
        tree = ast.parse(source or "")
    except SyntaxError:
        return out
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "Param" and n.args \
                and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            a = [x.value if isinstance(x, ast.Constant) else None for x in n.args]
            kw = {k.arg: (k.value.value if isinstance(k.value, ast.Constant) else None) for k in n.keywords if k.arg}
            out[a[0]] = {"label": str(a[1] if len(a) > 1 else kw.get("label") or ""),
                         "default": a[2] if len(a) > 2 else kw.get("default"),
                         "group": str(a[7] if len(a) > 7 else kw.get("group") or ""),
                         "doc": str(a[9] if len(a) > 9 and a[9] else kw.get("doc") or "")}
    return out


def _code(source: str) -> str:
    """The source without its params list and docstrings: what the build does."""
    try:
        tree = ast.parse(source or "")
    except SyntaxError:
        return source or ""
    lines = (source or "").splitlines()
    drop = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "params" for t in n.targets):
            drop.update(range(n.lineno, n.end_lineno + 1))
        if isinstance(n, ast.Expr) and isinstance(getattr(n, "value", None), ast.Constant) \
                and isinstance(n.value.value, str):
            drop.update(range(n.lineno, n.end_lineno + 1))
    return "\n".join(ln for i, ln in enumerate(lines, 1) if i not in drop and not ln.lstrip().startswith("#"))


def _numbers(text: str) -> set:
    return {float(x) for x in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)\s*mm", text or "")}


def findings(name: str, brief: str, source: str, parts: int = 1, touching: bool | None = None) -> list[dict]:
    """[{"id", "text", "fix"}] for a design: its name, its brief and request text, its source, how many parts it
    has and whether any of them touch (None: not measured; the source's touching= or Mate says)."""
    out = []
    code = _code(source)
    prm = _params(source)
    words = f"{name}\n{brief}"
    # 1. parts that rest on each other with nothing between them
    # parts that meet: declared touching, mated, or one body split into shells (a parting line, a lid, two halves;
    # a 0.2 mm gap at the split does not make them a joint)
    touch = touching if touching is not None else bool(re.search(r"touching\s*=\s*\[|Mate\(|rests on", code)
                                                        or SPLIT.search(code))
    if parts >= 2 and touch and not JOINT.search(code) and not JOINT.search(" ".join(prm)):
        out.append({"id": "joint", "text": f"{parts} parts rest on each other and nothing locates or holds them: a flat "
                    "butt joint opens into a gap, slides, and has no way to be fastened.",
                    "fix": "Give the parting line a joint: craft.lip_joint (box-like shells) or craft.shell_lip (any "
                           "form) with the clearance from craft.clearance(\"lip\", process, material), then screws "
                           "and bosses, snaps (craft.cantilever_snap) or magnets to hold it."})
    # 2. sized to something it goes over, with no clearance
    have_clear = any(CLEAR.search(k) or CLEAR.search(p["label"]) for k, p in prm.items()) or bool(
        re.search(r"clearance\(|craft\.clearance|\+\s*v\[[\"'][^\"']*(clear|gap|play)", code, re.I))
    if not have_clear:
        given = _numbers(words)
        for k, p in prm.items():
            d = p.get("default")
            if not isinstance(d, (int, float)) or isinstance(d, bool) or d <= 0:
                continue
            what = f"{k} {p['label']}"
            if MATING.search(what) and (p["group"] == "brief" or float(d) in given) and OVER.search(words + " " + what):
                out.append({"id": "clearance", "text": f"{p['label'] or k} is {d:g} mm and the part is sized to it with "
                            "no clearance: a jaw or a bore that is exactly the size of what it goes on does not go on, "
                            "or slips off when it does.",
                            "fix": f"Add a clearance parameter (craft.clearance(\"slide\", process, material): 0.2 mm "
                                   f"per side for FDM) and size the opening {k} + 2 x clearance; a clamp also needs a "
                                   "screw, a wedge or a pad to hold."})
                break
    # 3. held by hand with nothing to hold: the part's own name says so, or (a name that does not say what the part
    # is) its request does; never for a part named as fixed (a plate, a bracket, an enclosure)
    if held_by_hand(name, brief) and not GRIP.search(code):
        out.append({"id": "grip", "text": "It is turned or held by hand and its surface is smooth all round: nothing "
                    "for the fingers to bear on, so it slips and reads as a plain puck.",
                    "fix": "Give it a grip: flutes or lobes (PolarLocations of round cuts), a knurl (design_examples "
                           "name=\"knurled_knob\"), ribs or wings, and a skirt or a pointer; craft.grip for a handle."})
    return out


def held_by_hand(name: str, brief: str) -> bool:
    """Whether the part itself is turned or held by hand: a held word (knob, dial, handle, ...) in its name, or in
    its request when the name names no fixed part. Hardware and process phrases are taken out first."""
    nm = NOT_HELD.sub(" ", name or "")
    if HELD.search(nm):
        return True
    if FIXED.search(nm):
        return False
    return bool(HELD.search(NOT_HELD.sub(" ", brief or "")))


def brief_text(p: dict) -> str:
    """What the person asked for, as the project keeps it: the brief's text and a staged brief's goal and lists."""
    b = p.get("brief") or {}
    text = b.get("text", "") if isinstance(b, dict) else str(b)
    d = (p.get("design") or {}).get("brief") or {}
    if isinstance(d, dict):
        text += " " + " ".join(str(d.get(k) or "") for k in ("goal", "requirements", "constraints"))
    return text


def for_project(st, p: dict, parts: int | None = None) -> list[dict]:
    """The findings for a project's head revision (source, name, brief text, parts)."""
    try:
        source = st.source_text(p) or ""
    except Exception:                                   # noqa: BLE001 - a built-in recipe: its code is ours
        return []
    if not source:
        return []
    if parts is None:
        parts = parts_in(source)
    return findings(p.get("name", ""), brief_text(p), source, parts)


def parts_in(source: str) -> int:
    """How many parts the source declares: craft.parts(a=..., b=...), @feature(parts=N), solids = N."""
    n = 1
    try:
        tree = ast.parse(source or "")
    except SyntaxError:
        return n
    for x in ast.walk(tree):
        if isinstance(x, ast.Call) and getattr(x.func, "attr", getattr(x.func, "id", "")) == "parts":
            n = max(n, len([k for k in x.keywords if k.arg not in (None, "clearance", "touching")]))
        if isinstance(x, ast.Call):
            for k in x.keywords:
                if k.arg in ("parts", "min_solids") and isinstance(k.value, ast.Constant) \
                        and isinstance(k.value.value, int):
                    n = max(n, k.value.value)
        if isinstance(x, ast.Assign) and any(getattr(t, "id", "") == "solids" for t in x.targets) \
                and isinstance(x.value, ast.Constant) and isinstance(x.value.value, int):
            n = max(n, x.value.value)
    return n
