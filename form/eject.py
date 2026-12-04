"""Eject: a built-in recipe project becomes a design written as code, the agent's to edit.

A project made from a built-in recipe (create_project, a maker's one-click start) is parameter-only: its code lives in
form/recipes/<id>.py and an edit can only move its sliders. edit_design(ops=[{"op": "eject"}]) turns it into a design
source of its own:

  1. the recipe file is copied, its relative imports made absolute (from .base -> from form.recipes.base);
  2. the house-style helpers it imports from form/recipes/style.py (rbox, teardrop, foot_chamfer, the FOOT and CORNER
     numbers, ...) are written into the file, so the edges, feet and holes are the design's own code and not a hidden
     library choice (the style module stays for the built-in standards);
  3. build() is lifted into one method per Stage (form/canon.py), the skeleton form when it cannot be split, or the
     plain file when neither keeps the solid;
  4. the result is built once at the head's values and accepted only when its volume, face count and bounding box
     equal the head's (computed, form/edits.py same_solid). Nothing is saved otherwise.

The values carry over unchanged; the new revision is an ordinary code design from then on.

    from form import eject
    eject.source("device_stand")          # the ejected text, not lifted, not built
    eject.eject(st, project)              # verified, saved as one revision
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

RECIPES = Path(__file__).resolve().parent / "recipes"
STYLE = RECIPES / "style.py"
MARK = "# form.eject: copied from the built-in recipe “{rid}” (form/recipes/{rid}.py); this code is now the design's own."
STYLE_MARK = "# House style, written in from form/recipes/style.py: these helpers are this design's own code now."


class EjectError(ValueError):
    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint


def _pos(src: str):
    """Line/column -> character offset."""
    starts = [0]
    for line in src.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    return lambda line, col: starts[line - 1] + col


def _style_defs() -> tuple[dict, list]:
    """(name -> (order, text, names it reads), the style module's import statements)."""
    src = STYLE.read_text(encoding="utf-8")
    tree = ast.parse(src)
    lines = src.splitlines(keepends=True)
    defs: dict = {}
    imports: list = []
    for i, stmt in enumerate(tree.body):
        text = "".join(lines[stmt.lineno - 1:stmt.end_lineno])
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            if not (isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__"):
                imports.append(stmt)
            continue
        names = []
        if isinstance(stmt, (ast.FunctionDef, ast.ClassDef)):
            names = [stmt.name]
        elif isinstance(stmt, ast.Assign):
            names = [t.id for t in stmt.targets if isinstance(t, ast.Name)]
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            names = [stmt.target.id]
        if not names:
            continue
        reads = {n.id for n in ast.walk(stmt) if isinstance(n, ast.Name)}
        for nm in names:
            defs[nm] = (i, text, reads)
    return defs, imports


def _style_block(wanted: list) -> str:
    """The style definitions `wanted` needs (and what they need, in the style module's order), with the imports
    they use."""
    defs, imports = _style_defs()
    need: set = set()
    todo = list(wanted)
    while todo:
        nm = todo.pop()
        if nm in need or nm not in defs:
            continue
        need.add(nm)
        todo += [r for r in defs[nm][2] if r in defs and r not in need]
    missing = [w for w in wanted if w not in defs]
    if missing:
        raise EjectError(f"The recipe imports {', '.join(missing)} from the house style, which does not define them.")
    chosen = sorted({defs[n][0]: defs[n][1] for n in need}.items())
    used = set().union(*(defs[n][2] for n in need)) if need else set()
    head = []
    for stmt in imports:
        if isinstance(stmt, ast.Import):
            names = [a for a in stmt.names if (a.asname or a.name).split(".")[0] in used]
            if names:
                head.append("import " + ", ".join(a.name + (f" as {a.asname}" if a.asname else "") for a in names))
        else:
            names = [a for a in stmt.names if (a.asname or a.name) in used]
            if names:
                head.append(f"from {stmt.module} import (" + ", ".join(
                    a.name + (f" as {a.asname}" if a.asname else "") for a in names) + ")")
    body = "\n\n".join(t.rstrip("\n") for _, t in chosen)
    return STYLE_MARK + "\n" + "\n".join(head) + "\n\n" + body + "\n"


def builtin_path(rid: str) -> Path:
    from .recipes import LEGACY, LIBRARY
    if rid not in LIBRARY + LEGACY:
        raise EjectError(f"“{rid}” is not a built-in recipe.", "Only a project made from a built-in recipe is ejected.")
    return RECIPES / f"{rid}.py"


def source(rid: str) -> str:
    """The built-in recipe `rid` as a standalone design file: absolute imports, the house style written in.
    Plain text work: nothing is imported or built."""
    src = builtin_path(rid).read_text(encoding="utf-8")
    tree = ast.parse(src)
    at = _pos(src)
    edits = []
    top = set(map(id, tree.body))
    for stmt in ast.walk(tree):                         # top-level imports and the ones inside a method
        if not (isinstance(stmt, ast.ImportFrom) and stmt.level):
            continue
        a, b = at(stmt.lineno, stmt.col_offset), at(stmt.end_lineno, stmt.end_col_offset)
        if stmt.level == 1 and stmt.module == "style" and id(stmt) in top:
            if any(n.asname for n in stmt.names):
                raise EjectError(f"form/recipes/{rid}.py renames a house-style helper on import.")
            edits.append((a, b, _style_block([n.name for n in stmt.names])))
            continue
        pkg = "form.recipes" if stmt.level == 1 else "form" if stmt.level == 2 else None
        if pkg is None:
            raise EjectError(f"form/recipes/{rid}.py imports from outside Form Studio's packages.")
        mod = pkg + ("." + stmt.module if stmt.module else "")
        seg = src[a:b]
        edits.append((a, b, re.sub(r"^from\s+\.+\s*[\w.]*\s+import", f"from {mod} import", seg, count=1)))
    for a, b, t in sorted(edits, reverse=True):
        src = src[:a] + t + src[b:]
    return MARK.format(rid=rid) + "\n" + src


def eject(st, p: dict, expect_head: int | None = None, note: str = "", origin: str = "agent") -> dict:
    """Turn the head of a built-in recipe project into the design's own code, verified to build the same solid.

    Returns {"project", "head", "source_sha", "ejected": {"from", "mode", "why", "checks", "volume_mm3", "faces"}}.
    Refused (nothing saved) when the head is already code or no form of the copy keeps the solid."""
    from . import canon
    from .recipes import SCAD_PREFIX, is_source
    from .studio import StudioError, moved_on
    p = st.load(p["id"])
    if expect_head is not None and p["head"] != expect_head:
        raise moved_on(p, expect_head)
    rid = st.rid(p)
    if is_source(rid):
        raise StudioError("This design is already code" + (" (OpenSCAD)" if rid.startswith(SCAD_PREFIX) else "")
                          + "; there is nothing to eject.", "Edit it with edit_design ops (get_design_source shows it).",
                          status=409, kind="eject")
    try:
        plain = source(rid)
    except EjectError as e:
        raise StudioError(str(e), e.hint, status=422, kind="eject") from None
    from . import edits
    vals = st.rev(p)["values"]
    tries = []
    lifted = canon.lift(plain)
    if lifted["mode"] in ("features", "native"):
        tries.append(("features", lifted["source"], lifted.get("why", "")))
    try:
        from .refine import adapter
        w = adapter.wrap(plain)
    except Exception:                                   # noqa: BLE001 - the skeleton is one more try, never a refusal
        w = None
    if w:
        tries.append(("skeleton", w, "build() kept as one feature"))
    tries.append(("plain", plain, "the recipe file as it is"))
    why = []
    for mode, text, reason in tries:
        same = edits.same_solid(st, p, text, vals)
        if not same["same"]:
            why.append(f"{mode}: {same['why']}")
            continue
        p2 = st.update_design(p, text, note or f"Ejected from the built-in recipe {rid}: the design's own code now",
                              None, origin, p["head"], "python", lift_only=[])
        return {"project": p2, "head": p2["head"], "source_sha": st.rid(p2).split(":", 1)[-1],
                "ejected": {"from": rid, "mode": mode, "why": reason, "checks": same["checks"],
                            "volume_mm3": same.get("volume_mm3"), "faces": same.get("faces")}}
    raise StudioError(f"The recipe {rid} could not be ejected: no copy builds the same solid ("
                      + "; ".join(why)[:400] + "). Nothing was saved.",
                      "Start a design of your own with create_design; get_design_source shows the recipe's code.",
                      status=422, kind="eject")
