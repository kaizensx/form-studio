"""The reply a turn ends with: is it an answer, and what is still open after it. Plain text, no kernel, any agent.

The chat (form/chat.py) reads a turn's events (form/conversations.py kinds: "text", "tool", "result", ...) with these:

    answer(events)        the text the person reads as the answer: what was said after the last real tool call
    stub(events, moved)   the answer is missing: empty, only a line about the suggested-reply buttons, or a word or
                          two after the design changed. One continuation asks for it (ask_answer); a second stub gets
                          an answer composed from the turn's results (compose)
    closing(text)         a line written after suggest_replies that only points at the buttons: hidden, never the reply
    still_open(items)     the short section the chat appends to the answer for open items it did not state
    fresh(text, earlier)  the text without the paragraphs the turn already said (a continuation never repeats one)

Head-to-head runs (Claude alone against Claude with Form Studio) lost on this: 16 of 86 turns ended on "I've added
buttons below" with the result only in the agent's reasoning, and a reply gate that named stale rows ("FAIL c1")
replaced the answer with an explanation of them.
"""
from __future__ import annotations

import re

#: tools that are not work on the design: a reply after only these still needs an answer, never a long one
QUIET_TOOLS = ("suggest_replies", "ToolSearch", "load_tools", "ask_user", "TodoWrite")
#: a turn whose design changed needs more than this many characters of answer (a word or two is not a result)
MOVED_MIN = 80
#: a turn that ran tools needs at least this many characters of answer
WORK_MIN = 20
#: what is written only after suggest_replies is a closing line unless it is at least this long ("Should I do both
#: tidy-ups now?" after three comparison tools is not the comparison)
AFTER_BUTTONS_MIN = 160

_BUTTONS = re.compile(r"\b(buttons?|chips?|suggest(?:ed|ions?)|next steps?|follow[- ]ups?)\b", re.I)
_POINT = re.compile(r"\b(below|under|above|beneath|click|tap|shown|added|put|offer(?:ed)?)\b", re.I)
_TRAIL = re.compile(r"^(one|two|three|both|they|each|either|pick|click|tap|or|the first|the second)\b", re.I)
#: a sentence that only sends the person to a view of the app ("You can compare the three in Form Studio's variants
#: view."): no result in it unless it carries a measurement
_VIEW = re.compile(r"\b(view|tab|panel|pane|viewport|board)\b", re.I)
_LOOK = re.compile(r"\b(compare|see|look|open|find|check|shown?|are in|is in)\b", re.I)
_MEASURE = re.compile(r"\d+(?:[.,]\d+)?\s?(?:mm|cm|m|g|kg|%|°|deg|N|MPa|s|min|h|USD|\$|€)\b")
_ITEM = re.compile(r"^([-*•]|\d+[.)])\s")
_SENT = re.compile(r"(?<=[.!?])\s+|\n+")


def bare(name: str) -> str:
    return str(name or "").split("__")[-1]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(text or "") if s.strip()]


def substance(text: str) -> str:
    """The text without its sentences about the suggested-reply buttons (and the short ones that only go on about
    them: "One of them starts on the DXF.", the list of what they do) and without sentences that only point at a
    view of the app ("All four are in the variants view.")."""
    keep, about = [], False
    for s in _sentences(text):
        if _BUTTONS.search(s) and _POINT.search(s):
            about = True
            continue
        if _VIEW.search(s) and _LOOK.search(s) and not _MEASURE.search(s) and len(s) < 160:
            continue
        if about and (_TRAIL.match(s) or _ITEM.match(s)) and len(s) < 240:
            continue                                  # "One of them starts on the DXF.", "- widen the hole to 4 mm"
        about = False
        keep.append(s)
    return " ".join(keep).strip()


def closing(text: str) -> bool:
    """A text that only points at the buttons (nothing else in it): never shown as the reply."""
    return bool(_BUTTONS.search(text or "")) and not substance(text)


def _work(e: dict) -> bool:
    return e.get("t") == "tool" and bare(e.get("name", "")) not in QUIET_TOOLS


def answer(events: list) -> str:
    """The texts said after the last tool call that worked on something (suggest_replies, ToolSearch and the like
    do not count), hidden closing lines left out: what the person reads as this turn's answer."""
    last = max((i for i, e in enumerate(events) if _work(e)), default=-1)
    return "\n\n".join(str(e.get("text", "")) for e in events[last + 1:]
                       if e.get("t") == "text" and not e.get("stub") and str(e.get("text", "")).strip())


def stub(events: list, moved: bool = False) -> bool:
    """The turn ended without an answer: nothing said after the work, only lines about the buttons, or (after tools
    ran) a word or two, or (after the design changed) less than a sentence of result."""
    worked = any(_work(e) for e in events)
    marks = [i for i, e in enumerate(events) if e.get("t") == "tool" and bare(e.get("name", "")) == "suggest_replies"]
    said = substance(answer(events))
    if not worked and not marks:
        return False                                  # a conversation turn: "Hello!" is an answer
    if not said:
        return True
    if worked and marks:                              # nothing said between the work and the buttons: only after them
        last = max(i for i, e in enumerate(events) if _work(e))
        before = [e for e in events[last + 1:marks[-1]] if e.get("t") == "text" and not e.get("stub")
                  and substance(str(e.get("text", "")))]
        if marks[-1] > last and not before and len(said) < AFTER_BUTTONS_MIN:
            return True
    if moved:
        return len(said) < MOVED_MIN
    return worked and len(said) < WORK_MIN


def ask_answer(open_lines: list[str] | None = None) -> str:
    """The one continuation sent when a turn ended without its answer. Starts with the gate's words (one prefix for
    every continuation the gate sends)."""
    items = "".join(f"\n- {x}" for x in open_lines or [])
    return ("Form Studio check before this reply ends: your reply did not give the person the answer; a line about "
            "the buttons, or a word or two, is not one. Write the answer now, as text: what you made or changed, the "
            "key numbers (sizes, the revision, measured results), the files, what is assumed"
            + (", and these open items, each in words:" + items if items else ", and anything still open.")
            + "\nDo not repeat what you already wrote, and do not call suggest_replies again: the buttons are shown. "
            "This reminder is sent once.")


def still_open(items: list[str], head: int | None = None) -> str:
    """The section appended to the answer for open items it did not state, one line each, in words."""
    rev = f" on r{head:02d}" if isinstance(head, int) else ""
    return f"**Still open{rev}** (Form Studio's checks):\n" + "\n".join(f"- {x}" for x in items)


def _norm(p: str) -> str:
    return re.sub(r"\s+", " ", p).strip().lower()


def fresh(text: str, earlier: list[str]) -> str:
    """The text without the paragraphs already said earlier in the turn, word for word (a short one, a heading or
    "Done.", may come again)."""
    seen = {_norm(b) for t in earlier for b in re.split(r"\n\s*\n", t or "") if len(_norm(b)) > 20}
    keep = [b for b in re.split(r"\n\s*\n", text or "") if _norm(b) and _norm(b) not in seen]
    return "\n\n".join(b.strip("\n") for b in keep).strip()


def repeats(text: str, earlier: list[str], ratio: float = 0.8) -> bool:
    """The text is the answer given earlier in the turn again, reworded a little (an agent writing its whole answer a
    second time after the buttons): nothing new in it, or 80 % or more the same as one earlier text of similar length."""
    import difflib
    if not fresh(text, earlier):
        return True
    a = _norm(text)
    if len(a) < 200:
        return False
    for t in earlier:
        b = _norm(t)
        if len(b) >= 0.6 * len(a) and difflib.SequenceMatcher(None, a, b, autojunk=False).quick_ratio() >= ratio \
                and difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= ratio:
            return True
    return False


def compose(facts: dict) -> str:
    """An answer from the turn's results when the agent gave none twice: the design, its revision, what the checks
    and the proof say, the files, and what is open. Every line is read from a result; nothing is invented."""
    lines = []
    name = facts.get("name") or facts.get("project")
    if name:
        h0, h1 = facts.get("from"), facts.get("head")
        rev = (f" is now r{h1:02d}" + (f" (was r{h0:02d})" if isinstance(h0, int) and h0 != h1 else "")) \
            if isinstance(h1, int) else ""
        lines.append(f"**{name}**{rev}.")
    for n in facts.get("notes") or []:
        lines.append(f"- {n}")
    if facts.get("checks"):
        lines.append(f"Checks: {facts['checks']}.")
    if facts.get("proof"):
        lines.append(f"Requirements: {facts['proof']}.")
    for k, f in (facts.get("files") or {}).items():
        lines.append(f"- {k.upper()}: {f}")
    if not lines:
        return ""
    return ("The agent ended this turn without writing its answer; this is what Form Studio's results say.\n\n"
            + "\n".join(lines))
