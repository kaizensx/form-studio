"""The board and enclosure loop: read a board, give the agent what an enclosure must respect, check the agent's own
enclosure against it, make fab files.

    imp = import_board(st, "board.kicad_pcb")                       # the board's facts, the fit contract, a skeleton
    p = st.create_design(name, imp["skeleton"] + features)          # the agent's enclosure; the board comes with it
    imp = import_board(st, "board.kicad_pcb", project=pid)          # the board changed: the code is kept, "moved" says what
    imp = import_board(st, "board.kicad_pcb", starting_point=True)  # Form Studio's generic box (never the default)
    fit(st, p)                                                      # the board against the enclosure (computed)
    checks(st, p, fabs=["jlcpcb"])                                  # KiCad's DRC/ERC (when installed) and fab limits
    fab_files(st, p, kinds=["gerbers", "drill", "pos", "bom", "step"])

The board's files are copied into the project (<project>/board/), never changed where they are. The board model is
<project>/board/board.json; p["board"] records the file, its SHA-256 and when it came in. The Bench lists "Board
and enclosure", "Board checks" and "Board fab files" for a design with a board.
"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from . import enclosure, fabs as fabs_mod, kicad_cli, model, skeleton

VERSION = 2
FORMATS = {".kicad_pcb": "kicad_pcb", ".emn": "idf"}
STEP = (".step", ".stp")


def _err(msg, hint="", status=400):
    from ..studio import StudioError
    return StudioError(msg, hint, status=status)


def read(path: str | Path, origin=None) -> dict:
    """The board model of a board file. origin: the frame's origin in the file's coordinates (a re-import keeps the
    first import's, so a part that moved reads as moved)."""
    p = Path(path).expanduser()
    if not p.is_file():
        raise _err(f"File not found: {p}", "Give the absolute path of a .kicad_pcb or an IDF .emn board file.", 404)
    kind = FORMATS.get(p.suffix.lower())
    try:
        if kind == "kicad_pcb":
            from . import kicad
            return kicad.read(p, origin=origin)
        if kind == "idf":
            from . import idf
            return idf.read(p, origin=origin)
    except ValueError as e:
        raise _err(f"Could not read {p.name}: {e}", "Check that the file is a complete board export.")
    if p.suffix.lower() in STEP:
        raise _err("A board STEP gives heights, not the board itself.",
                   "Give the .kicad_pcb (or IDF .emn) as file and the STEP as step=.")
    raise _err(f"{p.name} is not a board file Form Studio reads.", "KiCad .kicad_pcb, or IDF 3.0 .emn (with its .emp).")


def board_dir(st, pid: str) -> Path:
    return st.dir(pid) / "board"


def load(st, p: dict) -> dict | None:
    f = board_dir(st, p["id"]) / "board.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    except (OSError, ValueError):
        return None


def board_key(board: dict) -> str:
    from ..studio import H
    return H("board", VERSION, json.dumps(board, sort_keys=True, default=str))


def check_refs(board: dict, heights: dict | None, connectors: dict | None, faces: dict | None) -> None:
    """heights=, connectors= and faces= name parts of this board. A reference it does not have was dropped (a height
    "not used", an override never applied) while the import read as done (audit 2026-12-04): refused, naming it."""
    refs = {c["ref"] for c in board["components"]}
    for where, given in (("heights", heights), ("connectors", connectors), ("faces", faces)):
        bad = [k for k in (given or {}) if k not in refs]
        if bad:
            from ..strict import _closest
            raise _err(f"{where}: {', '.join(map(repr, bad))} {'is not a part' if len(bad) == 1 else 'are not parts'} "
                       "of this board; nothing was imported.",
                       "References on the board: " + ", ".join(_closest(bad[0], refs)[:12])
                       + (" …" if len(refs) > 12 else "") + ".")


def _apply(board: dict, heights: dict | None, connectors: dict | None, height_source: str) -> list:
    notes = []
    if connectors:
        board["connector_overrides"] = {k: dict(v) for k, v in connectors.items()}
    if heights:
        bad = model.set_heights(board, heights, height_source)
        if bad:
            notes.append(f"Not on the board, so not used: {', '.join(bad)}.")
    board["connectors"] = model.connectors(board, board.get("connector_overrides"))
    return notes


def _step_heights(st, board: dict, step: Path, out: Path | None) -> dict:
    r = st._k("board_step", timeout=300, path=str(step), board=board, z0=0.0, out=str(out) if out else None)
    return r


def staged_dir(st, sha: str) -> Path:
    """Where a board read without a project waits for the design the agent writes around it (by its SHA-256)."""
    return st.root / ".cache" / "board-import" / sha[:16]


def import_board(st, file: str, project: str | None = None, name: str = "", step: str | None = None,
                 heights: dict | None = None, connectors: dict | None = None, regenerate: bool = False,
                 faces: dict | None = None, starting_point: bool = False,
                 expect_head: int | None = None, lid_screw: float = 3.0, purpose: str | None = None,
                 use_kicad_step: bool | None = None) -> dict:
    """Read a board and give the agent what an enclosure for it must respect: the board model, its plug envelopes,
    the parts the person uses (faces), mounting holes with their screws and inserts, keep-outs, the fit contract and
    a skeleton design source with no geometry. The agent designs the enclosure itself (create_design from the
    skeleton); the design picks the board up by the BOARD constant in its code, and board_check is the gate.

    Without project: no design is made; the board waits (by its SHA-256) for the design whose code holds it.
    With project: the board replaces that design's board; the design's code is never changed, and board_check says
    what no longer fits ("changes" and "moved" list what moved). starting_point=True (regenerate=True is the same):
    Form Studio's generic enclosure (form/board/enclosure.py: a rounded box and lid around the board), as a new
    design or written over the project's code; never the default."""
    starting_point = bool(starting_point or regenerate)
    src = Path(file).expanduser().resolve()
    board = read(src)
    notes = list(board["notes"])
    prev = None
    if project:
        p0 = st.load(project)
        prev = load(st, p0)
        if prev and prev.get("origin") and board["format"] == prev.get("format"):
            # the same frame as before (where the old board's centre was), so a moved part reads as moved
            board = read(src, origin=prev["origin"])
    check_refs(board, heights, connectors, faces)
    step_path = Path(step).expanduser().resolve() if step else None
    tmp_step = None
    asked = use_kicad_step
    if step_path is None and use_kicad_step is None and board["format"] == "kicad_pcb":
        use_kicad_step = bool(kicad_cli.find(st.cfg))        # KiCad is here: its STEP measures heights and draws the parts
    if step_path is None and use_kicad_step:
        exe = kicad_cli.find(st.cfg)
        if not exe:
            raise _err("KiCad is not installed, so it cannot export the board STEP.", kicad_cli.INSTALL["how"])
        tmp_dir = st.root / ".cache" / "board-step" / board["sha256"][:16]
        r = kicad_cli.export(exe, src, "step", tmp_dir)
        if r["ok"] and r.get("files"):
            step_path = tmp_step = Path(r["files"][0])
        elif asked:
            raise _err("KiCad could not export the board STEP.", r.get("log", "")[-400:])
        else:
            notes.append("KiCad could not export the board's STEP, so heights come from the board file alone.")
    hs = {}
    if step_path:
        if not step_path.is_file():
            raise _err(f"File not found: {step_path}", "Give the board STEP KiCad exported (File > Export > STEP).")
        r = _step_heights(st, board, step_path, None)
        hs = r["heights"]
        notes += _apply(board, hs, None, f"measured on the board STEP {step_path.name} (computed)")
    notes += _apply(board, heights, connectors, "given by the person")
    if faces:
        board["face_overrides"] = {k: dict(x) for k, x in faces.items()}
    elif prev and prev.get("face_overrides"):
        board["face_overrides"] = prev["face_overrides"]
    out_faces = model.faces(board, board.get("face_overrides"))
    board["imported"] = {"from": src.name, "ts": time.time(), "step": step_path.name if step_path else None,
                         "step_heights": len(hs)}

    created = False
    made = None
    p = None
    if project:
        p = st.load(project)
        if starting_point:
            text, defaults = enclosure.source(board, p["name"], lid_screw)
            p = st.update_design(p, text, note=f"Generic enclosure (starting point) for the board {src.name}",
                                 origin="agent", expect_head=expect_head, values=_follow_values(st, p, defaults))
            made = (text, defaults)
    elif starting_point:
        text, defaults = enclosure.source(board, name or f"Enclosure for {src.stem}", lid_screw)
        p = st.create_design(name or f"Enclosure for {src.stem}", text, purpose=purpose,
                             brief=f"A generic enclosure (Form Studio's starting point) for the board {src.name}.")
        created, made = True, (text, defaults)
    d = board_dir(st, p["id"]) if p else staged_dir(st, board["sha256"])
    if p is None:
        shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True, exist_ok=True)
    for f in [src] + [src.with_suffix(s) for s in (".kicad_pro", ".kicad_sch", ".emp")]:
        if f.is_file():
            shutil.copyfile(f, d / f.name)
    sch = schematic_for(src)                 # a board saved as <name>-placed-routed: its schematic is <name>.kicad_sch
    if sch is not None and sch != src.with_suffix(".kicad_sch"):
        shutil.copyfile(sch, d / (src.stem + ".kicad_sch"))
        notes.append(f"The schematic {sch.name} was taken with the board (for the BOM and KiCad's ERC).")
    if step_path:
        shutil.copyfile(step_path, d / step_path.name)
    if tmp_step:
        shutil.rmtree(tmp_step.parent, ignore_errors=True)
    _write_board(d, board)
    skel = skeleton.source(board, name or (p["name"] if p else f"Enclosure for {src.stem}"))
    out = {"project": p["id"] if p else None, "created": created, "board": model.summary(board),
           "connectors": [{k: c[k] for k in ("ref", "side_name", "side_from", "plug")} for c in board["connectors"]],
           "faces": [{k: f.get(k) for k in ("ref", "kind", "label", "looks", "how", "x", "y", "u", "face", "size", "w",
                                             "h", "z_mid", "height") if f.get(k) is not None} for f in out_faces],
           "facts": skeleton.facts(board), "contract": skeleton.contract(board),
           "missing_heights": model.missing_heights(board), "notes": notes}
    if p is None:
        out["skeleton"] = skel
        out["staged"] = {"sha256": board["sha256"][:16], "file": src.name}
        out["next"] = ("Design the enclosure yourself for this request: where and how it is mounted (handheld, wall, "
                       "DIN rail, windshield, desk), how it opens, its style. Start from the skeleton (BOARD, FIT, "
                       "openings(), extent(), board_layout(), std_parts(); no geometry) and add your own features with "
                       "create_design(name, source=<skeleton + your features>); the board comes into that design by the "
                       "BOARD constant in its code (or board_import(file, project=<id>) after). Cut every opening from "
                       "openings() (each connector's plug envelope, each part the person sees or presses), then run "
                       "board_check(project, what=\"fit\") and fix every FAIL before you say it is done. "
                       "starting_point=True gives Form Studio's generic box instead (not for a real request).")
        return out
    out["head"] = st.load(p["id"])["head"]
    p = _attach(st, p, board, src.name, step_path.name if step_path else None, made, created, prev)
    kept_step = (d / step_path.name) if step_path else None      # the copy in the design: a KiCad export's folder is gone
    out["companion"] = _companion(st, p, board, kept_step)
    if made is not None:
        out["generic"] = ("This is Form Studio's generic enclosure, a starting point that knows nothing of the request "
                          "(where it goes, how it is held, its style): change it, or design one from the skeleton.")
    else:
        out["skeleton"] = skel
    if prev and made is None:
        out["changes"] = changes(prev, board)
        mv = _moved(st, p, board)
        if mv is not None:
            out["moved"] = mv["moved"]
            if mv.get("edit"):
                out["board_constant_edit"] = mv["edit"]
        out["next"] = ("The design's code was kept as it is. board_check(project, what=\"fit\") measures it against this "
                       "board; \"moved\" says which opening, standoff or face the design must follow and by how much. "
                       "Change the design (edit_design) yourself; board_constant_edit puts the new board into BOARD.")
    if out["missing_heights"]:
        out["next"] = (out.get("next", "") + " " if out.get("next") else "") + (
            "Some parts have no height, so they are not checked against the lid: give heights={ref: mm}, a board "
            "STEP (step=), or use_kicad_step=True when KiCad is installed.")
    return out


def _write_board(d: Path, board: dict) -> None:
    tmp = d / "board.json.tmp"
    tmp.write_text(json.dumps(board, indent=1, default=str), encoding="utf-8")
    from .. import fsutil
    fsutil.replace(tmp, d / "board.json")


def _attach(st, p: dict, board: dict, file: str, step: str | None, made, created: bool, prev) -> dict:
    """Record the board (already in <project>/board/) on the design."""
    with st.lock(p["id"]):
        p = st.load(p["id"])
        p["board"] = {**{k: x for k, x in (p.get("board") or {}).items() if k in ("enclosure_sha", "enclosure_text_sha")},
                      "file": file, "format": board["format"], "sha256": board["sha256"], "ts": time.time(),
                      "step": step, "key": board_key(board)}
        if made is not None:
            _mark_made(st, p, *made)
        st.decide(p, "board", f"Board {file} " + ("brought in" if created or not prev else "brought in again") +
                  f": {board['size'][0]:g} × {board['size'][1]:g} mm, {len(board['components'])} parts, "
                  f"{len(board['mounting_holes'])} mounting holes (read from the file).")
        st.save(p)
    return st.load(p["id"])


_SHA_IN_SOURCE = re.compile(r"""['"]sha256['"]\s*:\s*['"]([0-9a-f]{16})['"]""")


def attach_staged(st, p: dict) -> dict | None:
    """A design whose code holds a BOARD that board_import read without a project: bring that board into it (the
    board model, its files, the board drawn in the design). Called after create_design and update_design; returns
    what was done, or None when there is nothing to attach."""
    if p.get("board"):
        return None
    src = st.source_text(p) or ""
    m = _SHA_IN_SOURCE.search(src)
    if not m or "board_layout" not in src:
        return None
    sd = staged_dir(st, m.group(1))
    if not (sd / "board.json").is_file():
        return None
    try:
        rec = st.recipe(p)
        if not hasattr(rec, "board_layout"):
            return None
    except Exception:                                    # noqa: BLE001
        return None
    board = json.loads((sd / "board.json").read_text(encoding="utf-8"))
    d = board_dir(st, p["id"])
    d.mkdir(parents=True, exist_ok=True)
    for f in sd.iterdir():
        if f.is_file():
            shutil.copyfile(f, d / f.name)
    step = (board.get("imported") or {}).get("step")
    p = _attach(st, p, board, board["file"], step, None, True, None)
    comp = _companion(st, p, board, (d / step) if step and (d / step).is_file() else None)
    return {"board": board["file"], "companion": comp}


def schematic_for(pcb: Path) -> Path | None:
    """The schematic that goes with a board file: the .kicad_sch of the same name, else the one in the same folder
    whose name the board's name starts with (board_place and board_route write <name>-placed, <name>-routed)."""
    same = pcb.with_suffix(".kicad_sch")
    if same.is_file():
        return same
    best = None
    for f in pcb.parent.glob("*.kicad_sch"):
        if pcb.stem.startswith(f.stem) and (best is None or len(f.stem) > len(best.stem)):
            best = f
    return best


def _sha(text: str | None) -> str:
    import hashlib
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


def _mark_made(st, p: dict, text: str, defaults: dict) -> None:
    """Record on p (saved by the caller) that its code is the enclosure board_import wrote: the code as stored, the
    text written and the values it was written with, so follow() knows whether it has been edited since and which
    values are still the generated ones."""
    p["board"]["enclosure_sha"] = _sha(st.source_text(p))
    p["board"]["enclosure_text_sha"] = _sha(text)
    p["board"]["enclosure_defaults"] = dict(defaults)


def _follow_values(st, p: dict, defaults: dict) -> dict:
    """The new generated values (headroom, standoffs, lid fixing) for every parameter still at the value generated
    before; a value the person or the agent changed is kept."""
    old = (p.get("board") or {}).get("enclosure_defaults")
    cur = st.rev(p)["values"]
    if old is None:                          # made before the values were recorded: take the new ones
        return {k: float(x) for k, x in defaults.items()}
    return {k: float(x) for k, x in defaults.items() if k in cur and k in old and abs(cur[k] - float(old[k])) < 1e-9}


def design_board(st, p: dict) -> dict | None:
    """The BOARD constant the design's code was written for (the skeleton's, or the generic enclosure's), or None."""
    try:
        rec = st.recipe(p)
        fn = getattr(type(rec), "board_layout", None)       # a design's module is not in sys.modules: its globals
        b = (getattr(fn, "__globals__", None) or {}).get("BOARD")
        return b if isinstance(b, dict) and "holes" in b and "faces" in b else None
    except Exception:                                    # noqa: BLE001 - a design that does not load has no BOARD
        return None


def _moved(st, p: dict, board: dict) -> dict | None:
    """What moved from the board the design's code was written for to the board as it is now, and the edit that
    would put the new board into the code's BOARD (for the agent to apply; nothing is changed here)."""
    old = design_board(st, p)
    if old is None:
        return None
    new = enclosure.board_constant(board)
    mv = skeleton.deltas(old, new)
    return {"moved": mv, "edit": skeleton.constant_edit(st.source_text(p), old, new) if mv else None}


def after_change(st, p: dict, board: dict) -> dict:
    """The board changed under a design (board_place, board_route): its code is never rewritten. The fit is
    measured again on the solids and each misfit says which opening, standoff or face moved and by how much."""
    p = st.load(p["id"])
    out: dict = {"rewritten": False,
                 "why": "The enclosure's code is the design's own: Form Studio never rewrites it when the board changes."}
    mv = _moved(st, p, board)
    if mv is not None:
        out["moved"] = mv["moved"]
        if mv.get("edit"):
            out["board_constant_edit"] = mv["edit"]
    try:
        rec = st.recipe(p)
        if not hasattr(rec, "board_layout"):
            out["fit"] = None
            out["next"] = "The design has no board_layout(), so the board cannot be measured against it."
            return out
        r = fit(st, p)
    except Exception as e:                               # noqa: BLE001 - the change is made; the check says why it did not run
        out["fit_error"] = str(e)[:400]
        out["next"] = "board_check(project, what=\"fit\") measures the moved board against the enclosure."
        return out
    out["fit"] = {"ok": r["ok"], "headline": r["headline"], "rev": r["rev"]}
    out["misfits"] = r.get("misfits", [])
    if r["ok"] and not mv:
        out["next"] = "The enclosure still fits the board (computed)."
    else:
        out["next"] = ("Change the enclosure (edit_design) for what moved: " +
                       ("; ".join(x["text"] for x in (mv or {}).get("moved", [])[:8]) or "see misfits") +
                       (". Apply board_constant_edit with edit_design first so the code's BOARD is the board as it is now"
                        if out.get("board_constant_edit") else "") +
                       "; then board_check(project, what=\"fit\") again.")
    return out


def changes(old: dict, new: dict, tol: float = 0.01) -> list:
    """What moved between two readings of a board (computed on the two board models, both in the same frame)."""
    out = []
    if abs(old["size"][0] - new["size"][0]) > tol or abs(old["size"][1] - new["size"][1]) > tol:
        out.append({"what": "outline", "was": old["size"], "now": new["size"], "text":
                    f"Board size {old['size'][0]:g} × {old['size'][1]:g} → {new['size'][0]:g} × {new['size'][1]:g} mm."})
    oc = {c["ref"]: c for c in old["components"]}
    for c in new["components"]:
        o = oc.pop(c["ref"], None)
        if o is None:
            out.append({"what": "part", "ref": c["ref"], "text": f"{c['ref']} is new."})
            continue
        dx, dy = c["x"] - o["x"], c["y"] - o["y"]
        if (dx * dx + dy * dy) ** 0.5 > tol or abs((c["rot"] or 0) - (o["rot"] or 0)) > 0.01:
            out.append({"what": "part", "ref": c["ref"], "moved_mm": [round(dx, 4), round(dy, 4)],
                        "text": f"{c['ref']} moved {dx:+.2f}, {dy:+.2f} mm" +
                                (f" and turned {c['rot'] - o['rot']:+g}°" if abs((c['rot'] or 0) - (o['rot'] or 0)) > 0.01 else "") + "."})
        oh, nh = (o.get("height") or {}).get("value"), (c.get("height") or {}).get("value")
        if oh != nh:
            out.append({"what": "height", "ref": c["ref"], "text": f"{c['ref']} height {oh} → {nh} mm."})
    for ref in oc:
        out.append({"what": "part", "ref": ref, "text": f"{ref} is gone."})
    om = sorted((round(h["x"], 2), round(h["y"], 2), h["screw"]) for h in old["mounting_holes"])
    nm = sorted((round(h["x"], 2), round(h["y"], 2), h["screw"]) for h in new["mounting_holes"])
    if om != nm:
        out.append({"what": "mounting_holes", "text": f"Mounting holes changed: {om} → {nm}."})
    return out


def _companion(st, p: dict, board: dict, step: Path | None) -> dict | None:
    """The board drawn with the design, in the enclosure's frame: a coloured part (form/board/view.py: solder mask,
    component bodies, connector shells, tracks and pads) that the app shows inside the box and that follows the box
    assembled and pulled apart. Also kept as a reference part (board.step) a design can read with
    self.reference("board.step"): the board STEP moved into place, or Form Studio's plain board model (slab and part
    boxes) when no STEP was given."""
    try:
        r = st.rev(p)
        rec = st.recipe(p)
        if not hasattr(rec, "board_layout"):
            return None
        lay = rec.board_layout(rec.validate(r["values"]))
        z0 = float(lay["board_z"])
    except Exception:                                    # noqa: BLE001 - the drawing is a convenience, never a failure
        return None
    attach = _holder(st, p, lay)
    out = board_dir(st, p["id"]) / "board-in-enclosure.step"
    res: dict = {"board_z": z0, "attach": attach}
    try:
        if step:
            st._k("board_step", timeout=300, path=str(step), board=board, z0=z0, out=str(out))
            what = f"the board STEP {step.name}, moved into the enclosure"
        else:
            st._k("board_model", timeout=300, board=board, z0=z0, out=str(out))
            what = "Form Studio's plain board model: the slab and a box per part of known height"
        res.update({"file": "board.step", "what": what})
    except Exception as e:                               # noqa: BLE001
        res["error"] = f"The board could not be drawn beside the design: {e}"
        out = None
    try:
        from . import view
        v = view.make(st, p, board, z0, step=out if step and out else None)
        res["drawn"] = {k: v.get(k) for k in ("source", "parts", "tracks", "unknown_heights")}
    except Exception as e:                               # noqa: BLE001
        res.setdefault("error", f"The board could not be drawn in the enclosure: {e}")
    if out is not None:
        try:
            st.import_reference(p, out, name="board.step")
        except Exception as e:                           # noqa: BLE001
            res.setdefault("error", f"The board could not be kept as a reference part: {e}")
    with st.lock(p["id"]):                               # drawn as the board itself, not as a blueprint outline
        q = st.load(p["id"])
        for x in q["brief"].get("references", []):
            if x.get("kind") == "part" and x.get("file") == "board.step":
                x["role"] = "board"
        if q.get("board"):                               # where it was drawn: drawn again when the design moves it
            q["board"]["drawn"] = {"z": round(z0, 4), "attach": attach, "key": board_key(board)}
        st.save(q)
    return res


def _holder(st, p: dict, lay: dict) -> str:
    """The assembly part the board is fixed in: board_layout()'s board_part, else "box", else the first part; ""
    for a design of one part."""
    try:
        rec = st.recipe(p)
        a = rec.assembly(rec.validate(st.rev(p)["values"])) if hasattr(rec, "assembly") else None
        ids = [x.id for x in (a.parts if a else [])]
    except Exception:                                    # noqa: BLE001
        ids = []
    want = lay.get("board_part") or ""
    if want in ids:
        return want
    return "box" if "box" in ids else (ids[0] if ids else "")


def refresh_drawing(st, p: dict) -> None:
    """Draw the board again when the design has moved it (its board_z or the part holding it changed) or the board
    changed: the drawing always sits where the head revision's board_layout() says."""
    b = p.get("board") or {}
    try:
        rec = st.recipe(p)
        if not hasattr(rec, "board_layout"):
            return
        lay = rec.board_layout(rec.validate(st.rev(p)["values"]))
        want = {"z": round(float(lay["board_z"]), 4), "attach": _holder(st, p, lay), "key": b.get("key")}
    except Exception:                                    # noqa: BLE001
        return
    if b.get("drawn") == want:
        return
    board = load(st, p)
    if board is None:
        return
    step = board_dir(st, p["id"]) / b["step"] if b.get("step") else None
    _companion(st, p, board, step if step and step.is_file() else None)


# ---- checks --------------------------------------------------------------------------------------------------------
def _need(st, p: dict) -> dict:
    b = load(st, p)
    if b is None:
        raise _err("This design has no board.", "board_import(file=..., project=...) brings one in.", 409)
    return b


def fit(st, p: dict) -> dict:
    """The board as it is now in the project against the head revision's enclosure, measured on the solids."""
    from ..studio import H
    board = _need(st, p)
    r = st.rev(p)
    gk = st.keys(p)["geometry"]
    key = H("board-fit", VERSION, gk, board_key(board))
    cache = board_dir(st, p["id"]) / f"fit-{key}.json"
    if cache.is_file():
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except ValueError:
            pass
    raw = st._k("board_fit", timeout=600, key=gk, recipe_id=st.rid(p), values=r["values"], p=p, board=board)
    rows = raw["rows"]
    bad = sum(x["status"] == "FAIL" for x in rows)
    warn = sum(x["status"] == "WARN" for x in rows)
    nc = sum(x["status"] == "NOT CHECKED" for x in rows)
    made_for = None
    try:
        made_for = st.recipe(p).board_layout(st.recipe(p).validate(r["values"])).get("board_sha256")
    except Exception:                                    # noqa: BLE001
        pass
    out = {"rev": r["n"], "board": board["file"], "board_sha256": board["sha256"], "rows": rows,
           "ok": bad == 0, "evidence": "computed (B-rep)", "layout": raw.get("layout"),
           "headline": (f"{bad} do not fit" if bad else "the board fits") +
                       (f", {warn} to look at" if warn else "") + (f", {nc} not checked" if nc else "")}
    mv = _moved(st, p, board)
    by_id: dict = {}
    for m in (mv or {}).get("moved", []):
        by_id.setdefault(m["id"], []).append(m)
    for x in rows:                                   # what moved since the design's BOARD, on the row it explains
        if x["id"] in by_id:
            x["moved"] = [m["moved"] or m["text"] for m in by_id[x["id"]]]
    out["misfits"] = [{"id": x["id"], "status": x["status"], "value": x.get("value"), "detail": x.get("detail"),
                       **({"moved": by_id[x["id"]][0]["text"]} if x["id"] in by_id else {})}
                      for x in rows if x["status"] in ("FAIL", "WARN")]
    if mv and mv["moved"]:
        out["moved"] = mv["moved"]
        if mv.get("edit"):
            out["board_constant_edit"] = mv["edit"]
    if made_for and not board["sha256"].startswith(made_for):
        out["made_for_other_board"] = True
        out["note"] = ("The design's code was written for an earlier version of this board; these checks measure it "
                       "against the board as it is now, and \"moved\" says what moved by how much. Change the design "
                       "for it (board_constant_edit puts the new board into its BOARD).")
    cache.write_text(json.dumps(out, default=str), encoding="utf-8")
    return out


def _kicad_files(st, p: dict, board: dict) -> tuple[Path | None, Path | None]:
    d = board_dir(st, p["id"])
    pcb = d / board["file"] if board["format"] == "kicad_pcb" else None
    sch = (d / board["file"]).with_suffix(".kicad_sch") if pcb else None
    return (pcb if pcb and pcb.is_file() else None), (sch if sch and sch.is_file() else None)


def checks(st, p: dict, fabs: list[str] | None = None, kicad: bool = True) -> dict:
    """KiCad's own DRC and ERC when kicad-cli is installed (its report, as KiCad wrote it), and the fabs' published
    limits against the board's sizes. "findings": what is left on the board, grouped by type, each with its fix
    (Form Studio's copper, silkscreen and dangling-copper checks, and KiCad's DRC rows when it ran)."""
    from . import k2
    board = _need(st, p)
    out = {"board": board["file"], "fab": fabs_mod.check(board, fabs)}
    ks = kicad_cli.status(st.cfg)
    out["kicad"] = ks
    if not kicad:
        out["drc"] = out["erc"] = {"ran": False, "why": "Not asked for (kicad=False)."}
        return _headline(k2.with_findings(st, p, out))
    if not ks["available"]:
        why = f"{ks['reason']} Install it from {ks['install']['how']} to run KiCad's own DRC and ERC; nothing is run in its place."
        out["drc"] = out["erc"] = {"ran": False, "why": why}
        return _headline(k2.with_findings(st, p, out))
    pcb, sch = _kicad_files(st, p, board)
    d = board_dir(st, p["id"]) / "kicad" / board["sha256"][:16]
    out["drc"] = kicad_cli.drc(ks["path"], pcb, d) if pcb else {"ran": False, "why": "The board is not a KiCad file."}
    out["erc"] = kicad_cli.erc(ks["path"], sch, d) if sch else {
        "ran": False, "why": "No schematic (.kicad_sch) beside the board, so there is no ERC to run."}
    return _headline(k2.with_findings(st, p, out))


def _headline(out: dict) -> dict:
    parts = []
    for k in ("drc", "erc"):
        r = out[k]
        if r.get("ran"):
            parts.append(f"{r['by']}: {r['total']} " + ("finding" if r["total"] == 1 else "findings"))
        else:
            parts.append(f"KiCad {k.upper()} not run")
    fb = [f"{f['fab']} {f['headline']}" for f in out["fab"]["fabs"]]
    if (out.get("findings") or {}).get("headline"):
        parts.append("left on the board: " + out["findings"]["headline"])
    out["headline"] = " · ".join(parts + fb)
    out["note"] = ("No findings from KiCad is KiCad's result, not a manufacturability approval; fab limits are the fabs' "
                   "published claims, quoted with their page and date.")
    return out


def fab_files(st, p: dict, kinds: list[str] | None = None, schematic: str | None = None,
              options: dict | None = None) -> dict:
    """Gerbers, drill files, pick-and-place, BOM and the board STEP through the person's KiCad, into
    <project>/board/fab/<board hash>/. Without KiCad only the board STEP can be made, from Form Studio's plain model.
    options: {kind: {option: value}} passed to kicad-cli (kicad_cli.OPTIONS), read strictly before anything runs."""
    options = kicad_cli.check_options(options)
    kinds = list(kinds or ["gerbers", "drill", "pos", "bom", "step"])
    for k in kinds:
        if k not in kicad_cli.KINDS:
            raise _err(f"Unknown fab file “{k}”.", ", ".join(kicad_cli.KINDS))
    for k in options:
        if k not in kinds:
            raise _err(f"board_fab options.{k}: {k} is not among the kinds asked for ({', '.join(kinds)}).",
                       f"Add \"{k}\" to kinds, or leave its options out.")
    board = _need(st, p)
    out_dir = board_dir(st, p["id"]) / "fab" / board["sha256"][:16]
    ks = kicad_cli.status(st.cfg)
    res = {"board": board["file"], "folder": str(out_dir), "kicad": ks, "files": {}}
    pcb, sch = _kicad_files(st, p, board)
    if schematic:                            # the schematic the BOM comes from, kept with the board from now on
        f = Path(schematic).expanduser().resolve()
        if not f.is_file() or f.suffix.lower() != ".kicad_sch":
            raise _err(f"Not a schematic: {f}", "Give the absolute path of the board's .kicad_sch.")
        if pcb is not None:
            sch = pcb.with_suffix(".kicad_sch")
            shutil.copyfile(f, sch)
    for k in kinds:
        if ks["available"] and pcb:
            res["files"][k] = kicad_cli.export(ks["path"], pcb, k, out_dir, sch, options=options.get(k))
            res["files"][k]["by"] = f"KiCad ({ks['version']})"
        elif k == "step":
            if options.get(k):
                raise _err("The step options need KiCad; Form Studio's plain board model takes none.")
            out_dir.mkdir(parents=True, exist_ok=True)
            f = out_dir / (Path(board["file"]).stem + "-form-model.step")
            st._k("board_model", timeout=300, board=board, z0=0.0, out=str(f))
            res["files"][k] = {"kind": k, "ok": True, "files": [str(f)], "by": "Form Studio",
                               "note": "Form Studio's plain board model (the slab and a box per part of known height), "
                                       "not KiCad's STEP: measure the real parts before designing to them."}
        else:
            res["files"][k] = {"kind": k, "ok": False, "files": [],
                               "why": (f"{ks['reason']} {k} files come from KiCad: install it from {ks['install']['how']}."
                                       if not ks["available"] else "The board is not a KiCad file.")}
    made = sum(1 for v in res["files"].values() if v.get("ok"))
    res["headline"] = f"{made} of {len(kinds)} made" + ("" if ks["available"] else " (KiCad is not installed)")
    return res


# ---- the Bench (form/studies.py) -----------------------------------------------------------------------------------
def _has_board(ctx) -> bool:
    return bool(ctx.p.get("board")) and (board_dir(ctx.st, ctx.p["id"]) / "board.json").is_file()


def _fit_key(ctx):
    from ..studio import H
    return H("board-fit", VERSION, ctx.keys["geometry"], (ctx.p.get("board") or {}).get("key"))


def _fit_run(ctx):
    r = fit(ctx.st, ctx.p)
    return {"headline": r["headline"], "evidence": "computed", "data": r}


def _checks_key(ctx):
    from ..studio import H
    ks = kicad_cli.status(ctx.st.cfg)
    return H("board-checks", VERSION, (ctx.p.get("board") or {}).get("key"), ks.get("version"), fabs_mod.READ)


def _checks_run(ctx):
    r = checks(ctx.st, ctx.p)
    files = [x["report"] for x in (r["drc"], r["erc"]) if x.get("report")]
    return {"headline": r["headline"], "evidence": "KiCad's own report; rule (fab pages, read " + fabs_mod.READ + ")",
            "files": files, "data": r}


def _fab_run(ctx):
    r = fab_files(ctx.st, ctx.p)
    files = [f for v in r["files"].values() for f in v.get("files", [])]
    return {"headline": r["headline"], "evidence": "made by KiCad" if r["kicad"]["available"] else "Form Studio's board model",
            "files": files, "data": r}


def register_studies(register) -> None:
    from ..studies import APPLIES, Study
    APPLIES["board"] = (_has_board, "Only for a design with a board (board_import).")
    register(Study("board.fit", "study", "Board and enclosure",
                   "The board against its enclosure on the solids: walls, standoffs, connector plugs, part heights "
                   "under the lid, screwdriver access.", "computed", run=_fit_run, key=_fit_key, needs=("board",),
                   inputs=("geometry", "the board file"), app="board", tool="board_check", order=76))
    register(Study("board.checks", "study", "Board checks",
                   "KiCad's own DRC and ERC through the person's kicad-cli, and the board against JLCPCB, PCBWay and "
                   "OSH Park's published limits.", "KiCad's report; rule (fab pages)", run=_checks_run, key=_checks_key,
                   needs=("board",), inputs=("the board file", "KiCad's version", "the fab pages' date"), app="board",
                   tool="board_check", order=77))
    register(Study("doc.board_fab", "document", "Board fab files",
                   "Gerbers, drill files, pick-and-place, BOM and the board STEP from the person's KiCad.",
                   "made by KiCad", run=_fab_run, key=_checks_key, needs=("board",),
                   inputs=("the board file", "KiCad's version"), app="board", tool="board_fab", order=30))
    from . import k2
    k2.register_studies(register)                    # wave K2: copper, placement and schematic checks
