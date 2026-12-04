"""Reasoning effort chosen from facts about the task, never from its words: a mesh attached, or the design in front
and what its source builds (form/staged.source_facts: lofts, sweeps, an assembly with joints, a texture, its size).
A keyword list ("knurled", "hinge", "handle") raised a one-line edit of a hinge to high effort and cost the person
for nothing. Effort is only ever raised, never lowered below what the person picked.

    from form.agents import effort
    effort.task_class("make these three STLs editable", ["a.stl", "b.stl"])           # "hard": a mesh is attached
    effort.task_class("make the wall 2 mm", [], {"complex": True, "reasons": ["lofted sections"]})   # "edit"
    effort.pick("design a desk hook", [], "low", ["low", "medium", "high"])          # ("medium", "...")
"""
from __future__ import annotations

ORDER = ["minimal", "low", "medium", "high", "xhigh", "max"]
SHORT_EDIT = 200                    # characters: a message this short, on a design in front, is an edit of it
from ..formats import PART_KINDS as _PK, extensions as _exts   # noqa: E402
_MESH = _exts(*_PK, "archive")


def _files(attachments) -> list[str]:
    return [str(a.get("file") if isinstance(a, dict) else a).lower() for a in attachments or []]


def task_class(message: str, attachments: list | None = None, facts: dict | None = None) -> str:
    """"hard" (a mesh or a CAD archive attached; or a long request on a design in front whose source is complex),
    "design" (a new design: no design in front) or "edit" (a change to the design in front). facts: source_facts of
    the design in front, or None when there is none."""
    if any(f.endswith(_MESH) for f in _files(attachments)):
        return "hard"
    if facts is None:
        return "design"
    if facts.get("complex") and len(message or "") > SHORT_EDIT:
        return "hard"
    return "edit"


def pick(message: str, attachments: list | None, chosen: str, available: list[str],
         facts: dict | None = None) -> tuple[str, str]:
    """(effort, reason). chosen is the conversation's effort ("" = the CLI's default); available the agent's levels.
    A hard task gets at least "high", a new design at least "medium"; chosen stays when it is already higher, and when
    the agent lists no levels nothing changes."""
    cls = task_class(message, attachments, facts)
    want = {"hard": "high", "design": "medium"}.get(cls)
    avail = [e for e in ORDER if e in (available or [])]
    if not want or not avail:
        return chosen, ""
    if want not in avail:                                  # the highest level this agent has, up to the target
        lower = [e for e in avail if ORDER.index(e) <= ORDER.index(want)]
        want = lower[-1] if lower else avail[-1]
    cur = chosen if chosen in ORDER else ""
    if cur and ORDER.index(cur) >= ORDER.index(want):
        return chosen, ""
    if not cur and cls == "design":                        # the CLI's own default is usually medium already
        return chosen, ""
    return want, f"Using {want} effort for this task: {reason(message, attachments, cls, facts)}"


def reason(message: str, attachments: list | None, cls: str, facts: dict | None = None) -> str:
    """What made the task hard, as a fact: "a mesh attached", "the design has lofted sections"."""
    if cls == "design":
        return "a new design"
    if any(f.endswith(_MESH) for f in _files(attachments)):
        return "a mesh attached"
    if facts and facts.get("reasons"):
        return "the design has " + ", ".join(facts["reasons"][:2])
    return "a larger change"
