"""What a Bench row says when it is opened: Works on, You give, You get, Needs (with sizes), an example picture, and
the starter that makes a design it works on when the open one has nothing for it.

Everything here is read from the entry's own declaration (form/studies.py: its needs, inputs, evidence, who runs it)
and from the module table (form/modules/registry.py: neutral names and sizes). The example pictures are rendered by
Form Studio from bundled sample designs at build time (scripts/bench_examples.py, form/app/assets/bench/); a card
names the sample and says whether the picture is the result itself (a map computed on the sample) or the sample the
entry works on. Nothing is a stock image.
"""
from __future__ import annotations

import json
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "app" / "assets" / "bench"

# what a design needs to have for the entry to work on it (the first applies-when need of the entry)
WORKS_ON = {
    "print": "A design made for 3D printing",
    "assembly": "An assembly: parts with an assembly() declaration",
    "joints": "An assembly with joints",
    "fit": "A printed design with a declared fit",
    "contract": "A design with a brief's requirements",
    "step": "A solid (a mesh design has no STEP)",
    "game": "A game asset",
    "board": "A design with a circuit board imported",
    "board_kicad": "A design whose board is a board file",
    "board_sch": "A board with its schematic",
    "features": "A design written as code, with features",
}

# the starter a row's Start opens when the design has nothing it works on: a brief Home's composer is filled with
STARTERS = {
    "assembly": "A box with a hinged lid, as two parts that go together, with the hinge declared",
    "joints": "A desk lamp arm with two hinged joints and a base, as parts that go together",
    "print": "A cable clip for a 6 mm cord, made for 3D printing",
    "fit": "A box with a snap-fit lid made for 3D printing, with the fit between them declared",
    "contract": "A wall bracket that holds a 2 kg shelf, with its requirements written as a brief first",
    "game": "A low-poly treasure chest as a game asset, with LODs and collision",
    "board": "An enclosure for a circuit board: I will attach the board file",
    "board_kicad": "An enclosure for a circuit board: I will attach the board file",
    "board_sch": "An enclosure for a circuit board: I will attach the board file and its schematic",
    "features": "A bracket written as code, feature by feature",
}

# the modules an entry runs (form/modules/registry.py ids)
MODULES = {
    "strength": ["fea"], "print.strength": ["fea"], "topology": ["fea"], "inverse": ["fea"],
    "robot": ["robot.mujoco"], "board.fit": ["kicad"], "board.checks": ["kicad"], "doc.board_fab": ["kicad"],
    "board.copper": ["kicad", "freerouting"], "board.placement": ["kicad"], "board.schematic": ["kicad"],
    "game": ["game.coacd"], "parts.standard": ["parts"],
}

# needs that are software or a step done first (studies.READY), in words
READY_WORDS = {
    "slice": ("A current slice", "run Slice first"),
    "exports": ("Current STEP and STL", "run Exports first; seconds"),
    "slicer": ("A slicing module", "Settings › Modules"),
    "blender": ("Blender, installed by you", "about 1 GB"),
    "freecad": ("FreeCAD, installed by you", "about 1 GB"),
    "warp_material": ("The material's expansion and glass transition", "sourced, or from your datasheet"),
}

# inputs a person gives (the rest of an entry's inputs are read from the design)
GIVEN = ("supports and loads", "the stacks defined", "your prices", "your shop's rates", "specification",
         "cosmetic faces", "supplier references", "physical results", "the board file", "the schematic file",
         "the drawing spec", "options", "tools", "the budget", "calibration")


def _manifest() -> dict:
    try:
        return json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _module(mid: str) -> dict:
    from .modules import registry
    m = registry.get(mid)
    if not m:
        return {"label": mid, "size": ""}
    size = m.size
    try:
        from .modules import lock
        n = lock.size(mid)
        if n:
            size = (f"about {n / 1e6:.0f} MB" if n < 1e9 else f"about {n / 1e9:.1f} GB") + " download"
    except Exception:                                  # noqa: BLE001 - the table's rough size is the fallback
        pass
    return {"label": m.label, "size": "" if m.kind == "builtin" and size == "in the app" else size,
            "kind": m.kind, "id": mid}


def card(e: dict) -> dict:
    """The opened row of entry e (a studies.entry dict): works_on, you_give, you_get, needs [{label, size}],
    example {image, caption, result} or None."""
    needs = list(e.get("needs") or [])
    from .studies import APPLIES, READY
    works = next((WORKS_ON.get(n, APPLIES[n][1].replace("Only for ", "").rstrip(".").capitalize())
                  for n in needs if n in APPLIES), "Any design")
    by = e.get("by")
    given = [i for i in e.get("inputs") or [] if any(g in i for g in GIVEN)]
    if by == "agent":
        give = "Nothing: your agent looks at the design and writes what it sees"
    elif by == "person":
        give = "Your approval, after reading the checks"
    elif given:
        give = "; ".join(given)[:1].upper() + "; ".join(given)[1:] + (" (picked on the part or typed)" if "loads" in " ".join(given) else "")
    else:
        give = "Nothing: it reads the design"
    get = (e.get("doc") or "").rstrip(".")
    ev = e.get("evidence") or ""
    if ev:
        get += f". Evidence: {ev}"
    need = []
    for n in needs:
        if n in READY and n in READY_WORDS:
            lab, size = READY_WORDS[n]
            need.append({"label": lab, "size": size})
    for mid in MODULES.get(e.get("id", ""), []):
        m = _module(mid)
        need.append({"label": m["label"], "size": m["size"] or ("installed by you" if m.get("kind") == "app" else "built in")})
    if not need:
        need.append({"label": "Nothing to install", "size": ""})
    man = _manifest().get("entries", {}).get(e.get("id", ""))
    pics = _manifest().get("pictures", {})
    ex = None
    if man and man in pics and (ASSETS / pics[man]["file"]).is_file():
        p = pics[man]
        ex = {"image": "bench/" + p["file"], "caption": p["caption"], "result": bool(p.get("result")),
              "sample": p.get("sample", "")}
    return {"works_on": works, "you_give": give, "you_get": get, "needs": need, "example": ex}


def starter(e: dict, cfg: dict | None = None) -> dict | None:
    """When the design has nothing entry e works on (it is n/a): the starter brief that makes one, or None (the
    reason is a setting, not the design: printing turned off, a mesh design)."""
    if e.get("state") != "n/a":
        return None
    from .studies import APPLIES
    first = next((n for n in e.get("needs") or [] if n in APPLIES), None)
    if first is None:
        return None
    if first in ("print", "fit") and cfg is not None:
        from . import purpose
        if not purpose.printing(cfg):
            return None                      # 3D printing is off: the way in is Settings, not a new design
    text = STARTERS.get(first)
    return {"text": text, "need": first, "label": WORKS_ON.get(first, "")} if text else None


# entries whose Run needs something the person gives first, and the setup in the window that takes it
# (form/app/qml/Form/StrengthSetup.qml): with nothing defined, Run opens the setup on the part instead of running empty
SETUPS = {"strength": "strength", "print.strength": "strength"}
SETUP_LABEL = {"strength": "Set up supports and loads"}
# what a READY need (studies.READY) asks for, as the one step that clears it, and how its reason reads
READY_FIX = {
    "slice": ({"kind": "run", "id": "slice", "label": "Slice it first"}, ("slice",)),
    "exports": ({"kind": "run", "id": "exports", "label": "Export STEP and STL first"}, ("step and stl",)),
    "slicer": ({"kind": "settings", "page": "software", "label": "Set up a slicer in Settings"}, ("slicer",)),
    "blender": ({"kind": "settings", "page": "software", "label": "Set up Blender in Settings"}, ("blender",)),
    "freecad": ({"kind": "settings", "page": "software", "label": "Set up FreeCAD in Settings"}, ("freecad",)),
    # the warp risk reads the material's expansion and glass transition: the step is the design's material
    "warp_material": ({"kind": "open", "id": "materials", "label": "Set the material"}, ("material",)),
}


_SEEN: dict = {}                                       # module id -> (time, installed): the Bench asks per row


def _installed(mid: str, cfg: dict | None) -> bool:
    """Is module mid installed here? (installer detection, kept 5 s; False when it cannot tell)"""
    import time
    hit = _SEEN.get(mid)
    if hit and time.monotonic() - hit[0] < 5:
        return hit[1]
    try:
        from . import config, installer
        ok = installer.get(mid).detect(cfg if cfg is not None else config.load(), {}).status == "ok"
    except Exception:                                  # noqa: BLE001 - unknown: offer the install, as before
        ok = False
    _SEEN[mid] = (time.monotonic(), ok)
    return ok


def _install(e: dict, cfg: dict | None = None) -> dict | None:
    """The module entry e runs, as the one step that makes it run here: {kind: install, module, label, size}. None when
    every module it runs is installed: then the reason is something else (a material value, say), never "install"
    (a user saw "Install the Strength module" with the module installed, while PETG's Poisson's ratio was missing)."""
    for mid in MODULES.get(e.get("id", ""), []):
        m = _module(mid)
        if m.get("kind") == "builtin" or _installed(mid, cfg):
            continue
        size = (m.get("size") or "").replace(" download", "")
        why = e.get("why") or ""
        if not why or _material_reason(why.lower()):     # its own reason, never another step's
            why = f"The {m['label']} is not installed on this computer."
        return {"kind": "install", "module": mid, "label": f"Install the {m['label']}" + (f" · {size}" if size else ""),
                "why": why}
    return None


MATERIAL_WORDS = ("poisson", "young's modulus", "material", "thermal conductivity", "thermal expansion")


def _material_reason(low: str) -> bool:
    return any(w in low for w in MATERIAL_WORDS)


def next_step(e: dict, cfg: dict | None = None) -> dict:
    """What the Bench row's main button does now, so that no button is a silent no-op (owner-fix-1). kind:

    open      another entry's surface opens (id: that entry; the design's material, for the warp risk)
    run       Run starts the entry (a job the activity bar tracks, or a result at once); with "id", that entry first
    setup     nothing is defined yet: Run opens the setup the entry needs on the part (setup: its name); "then" is
              the step after it when the entry also cannot run here yet (an install)
    install   a module it runs is not installed here: the button installs it (the label names it and its size)
    settings  a setting or a program outside the design (page: the Settings page)
    start     the design has nothing it works on: Home with a starter brief
    agent     the agent does it; release: a person approves; running: it is running
    none      nothing can be done from this row: `why` says why, and the row says it in place
    """
    sid, state, by = e.get("id", ""), e.get("state"), e.get("by")
    why = e.get("why") or ""
    if state == "n/a":
        if e.get("start"):
            return {"kind": "start", "label": "Start a design it works on", "why": why}
        if "3D printing is off" in why:
            return {"kind": "settings", "page": "general", "label": "Turn on 3D printing", "why": why}
        return {"kind": "none", "why": why}
    if by == "agent":
        return {"kind": "agent", "label": "Ask your agent"}
    if by == "person":
        return {"kind": "release", "label": "Go to the release"}
    if state == "running":
        return {"kind": "running", "label": "Running…"}
    setup = SETUPS.get(sid)
    if setup and not (e.get("studies") or []):
        out = {"kind": "setup", "setup": setup, "label": SETUP_LABEL[setup], "layers": sid == "print.strength",
               "why": "Nothing is defined yet: say which faces are held and which are loaded, and with what."}
        then = _install(e, cfg) if state == "unavailable" else None
        if then:
            out["then"] = then
        return out
    if state == "never" and e.get("empty"):
        # nothing defined for it to work on: never a Run that ends "done" and changes nothing. Its setup in the
        # window when it has one (a static strength study, for inverse design and topology), else the reason in place
        if e.get("setup") in SETUP_LABEL:
            return {"kind": "setup", "setup": e["setup"], "label": "Set up a strength study", "why": why}
        return {"kind": "none", "why": why or "There is nothing for it to work on yet."}
    if state == "unavailable":
        low = why.lower()
        for n in e.get("needs") or []:
            if n in READY_FIX and any(w in low for w in READY_FIX[n][1]):
                return {**READY_FIX[n][0], "why": why}
        if setup and _material_reason(low):
            # a material value no source gives: the setup is where the material (and a value with its source) is set.
            # Said first, with the install as the step after it when the module is missing too: the reason beside
            # the button is the button's own (a material reason beside "Install the Strength module" misled)
            out = {"kind": "setup", "setup": setup, "label": "Set the material", "layers": sid == "print.strength",
                   "why": why}
            if e.get("edit"):
                out["edit"] = e["edit"]
            then = _install(e, cfg)
            if then:
                out["then"] = then
            return out
        inst = _install(e, cfg)
        if inst:
            return inst
        return {"kind": "none", "why": why or "It cannot run on this computer yet."}
    return {"kind": "run"}
