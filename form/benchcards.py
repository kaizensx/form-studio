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
