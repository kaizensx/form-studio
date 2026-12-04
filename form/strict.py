"""Strict reading of the dicts and choices a tool is given: a key or value the tool does not know is refused, never
dropped. A dropped key is the worst kind of error: the agent states the right number, the tool uses another, and the
result reads as success (audit 2026-12-04: about 25 parsers read with .get() and ignored the rest).

    strict_keys(fixture, {"type", "faces", "dir"}, "strength_study fixtures[0]")
    strict_choice(zero, ("top", "bottom", "part_top"), "cam_plan zero")
    strict_positive(width, "board_route net_classes.Power.track_width")

Each raises a StudioError naming where, what was wrong, and what is accepted (closest name first), so the agent can
fix its call in one step."""

from __future__ import annotations

import difflib
from collections.abc import Iterable, Mapping


def _err(message: str, hint: str):
    from .studio import StudioError
    return StudioError(message, hint=hint)


def _closest(word: str, allowed: Iterable[str]) -> list[str]:
    allowed = sorted(str(a) for a in allowed)
    near = difflib.get_close_matches(str(word), allowed, n=3, cutoff=0.5)
    return near + [a for a in allowed if a not in near]


def strict_keys(d, allowed: Iterable[str], where: str, required: Iterable[str] = ()) -> dict:
    """Return d (a dict) when every key is in `allowed` and every `required` key is present; else raise."""
    if d is None:
        d = {}
    if not isinstance(d, Mapping):
        raise _err(f"{where} must be an object, not {type(d).__name__}.",
                   f"Give {where} as {{key: value}} with keys from: {', '.join(sorted(allowed))}.")
    allowed = set(allowed)
    unknown = [k for k in d if k not in allowed]
    if unknown:
        parts = []
        for k in unknown:
            near = difflib.get_close_matches(str(k), sorted(allowed), n=1, cutoff=0.5)
            parts.append(f"{k!r}" + (f" (did you mean {near[0]!r}?)" if near else ""))
        raise _err(f"{where}: unknown key{'s' if len(unknown) > 1 else ''} {', '.join(parts)}; nothing was used.",
                   f"Accepted keys: {', '.join(sorted(allowed))}.")
    missing = [k for k in required if k not in d]
    if missing:
        raise _err(f"{where}: missing {', '.join(repr(k) for k in missing)}.",
                   f"Accepted keys: {', '.join(sorted(allowed))}.")
    return dict(d)


def strict_choice(value, choices: Iterable, where: str):
    """Return value when it is one of `choices`; else raise naming the closest."""
    choices = list(choices)
    if value in choices:
        return value
    raise _err(f"{where}: {value!r} is not one of the accepted values.",
               f"Accepted: {', '.join(repr(c) for c in _closest(value, [str(c) for c in choices]))}.")


def strict_positive(value, where: str, allow_zero: bool = False) -> float:
    """Return value as a float when it is a finite number > 0 (or >= 0 with allow_zero); else raise."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise _err(f"{where}: {value!r} is not a number.", "Give a number in the documented unit.") from None
    if v != v or v in (float("inf"), float("-inf")) or v < 0 or (v == 0 and not allow_zero):
        raise _err(f"{where}: {value!r} must be {'zero or more' if allow_zero else 'more than zero'}.",
                   "Give a number in the documented unit.")
    return v
