"""Typed access to the Live pack in use, for the hooks that let it override bundled data.
docs/plans/2026-12-04-live-channel.md §6.

Every accessor returns the bundled behaviour's neutral value (empty dict, "", the list unchanged) when Live is off, the
section is switched off ([live] <section> = false), absent or dropped, and never raises.

    guidance_files()                {"<skill>/<rel>": text}   form/guidance read_bytes, files, skills (T1)
    instructions_append()           text appended to the MCP server's instructions (T1, append-only)
    prompt_append(adapter_id)       text appended to the chat prompt after it is formatted (T1, append-only)
    material_patch()                {material: {prop: record}}  form/material_library._data (T0)
    pointers()                      {"library_min_tag", "modules_bad_tags"}  (T0)
    apply_recipes(sw_id, plat, ms)  the installer's methods after the root-signed changes (T2)
"""
from __future__ import annotations


def _section(name: str):
    try:
        from . import section
        return section(name)
    except Exception:                                     # noqa: BLE001
        return None


def guidance_files() -> dict:
    return dict(_section("guidance") or {})


def instructions_append() -> str:
    t = (_section("agent_text") or {}).get("instructions_append") or ""
    return ("\n\n" + t) if t else ""


def prompt_append(adapter_id: str = "") -> str:
    at = _section("agent_text") or {}
    parts = [at.get("prompt_append") or "", (at.get("adapter_append") or {}).get(adapter_id or "", "")]
    t = "\n\n".join(p for p in parts if p)
    return ("\n\n" + t) if t else ""


def material_patch() -> dict:
    return dict(_section("materials") or {})


def pointers() -> dict:
    return dict(_section("pointers") or {})


def apply_recipes(sw_id: str, platform: str, methods: list) -> list:
    """The methods with the recipe changes for this program and platform applied: a method disabled with its reason,
    the order changed (methods not named keep their place after the named ones), a note replaced, an "open" method's
    page replaced by another on the same host. Nothing adds a method, a command or a host, or changes a kind."""
    ops = _section("recipes") or []
    if not ops:
        return methods
    try:
        from urllib.parse import urlsplit
        mine = [o for o in ops if o["software"] == sw_id and o["platform"] == platform]
        if not mine:
            return methods
        by_id = {m.id: m for m in methods}
        for o in mine:
            m = by_id.get(o.get("method", ""))
            if o["op"] == "disable" and m is not None:
                m.available, m.reason = False, o["reason"]
            elif o["op"] == "note" and m is not None:
                m.note = o["note"]
            elif o["op"] == "open_url" and m is not None and m.kind == "open" and m.url \
                    and (urlsplit(m.url).hostname or "").lower() == (urlsplit(o["url"]).hostname or "").lower():
                m.url = o["url"]
            elif o["op"] == "order":
                named = [by_id[i] for i in o["order"] if i in by_id]
                rest = [x for x in methods if x.id not in o["order"]]
                methods = named + rest
        return methods
    except Exception:                                     # noqa: BLE001 - the bundled methods, unchanged
        return methods
