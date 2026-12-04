"""Every tool's dicts, lists and choices are read strictly at the MCP entry, before a project is opened or anything is
built (form/strict.py does the reading). A tool registers a check here with @check("tool"); form/mcp_server._explained
runs it with the call's arguments. A check raises a StudioError naming the argument, the unknown key or value and what
is accepted; it never changes the arguments.

A check reads only what it can know without the design: keys, choices, types, signs. What only the design knows (a
part id, a feature id, a parameter name) is checked by the tool itself after it opens the project; tests probe those
with a real project (tests/test_no_silent_keys.py PROBES).

The accepted keys come from the module that reads them (one list, imported here), so a check and its reader cannot
drift apart."""
from __future__ import annotations

from collections.abc import Callable

CHECKS: dict[str, list[Callable[[dict], None]]] = {}
_LOADED = False


def check(*tools: str):
    """Register fn(args) as the entry check of each tool in `tools`."""
    def deco(fn):
        for t in tools:
            CHECKS.setdefault(t, []).append(fn)
        return fn
    return deco


def _load() -> None:
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    import importlib
    import pkgutil
    for m in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{m.name}")


def run(tool: str, args: dict) -> None:
    """Run the entry checks of `tool` on its arguments (None values are left out: an argument not given)."""
    _load()
    fns = CHECKS.get(tool)
    if not fns:
        return
    given = {k: v for k, v in args.items() if v is not None}
    for fn in fns:
        fn(given)
