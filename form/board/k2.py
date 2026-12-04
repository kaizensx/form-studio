"""Schematic, placement and routing for a design's board (wave K2), and for a board file on its own.

    schematic(st, action, project=... | file=...)     read, netlist, erc, edit (operations), symbols, to_board
    place(st, project=... | file=...)                 parts against the enclosure's keep-outs, openings and lid
    route(st, project=... | file=..., engine="form")  Form Studio's router, or the person's Freerouting
    copper_check(st, p)                               Form Studio's geometric check of the copper as it is

In a design, the files worked on are the copies in <project>/board/ (board_import made them); the person's own
files are never opened for writing. Every change keeps the version it replaced in <project>/board/history/, the
board model (board.json) is read again from the changed file, and the Bench entries that depend on the board go
stale. On a file outside a design, the result is written to a new file beside it (or to out=) and the file given
is left as it was.

Who checked what is always said: "Form Studio geometric check" and "Form Studio ERC" are Form Studio's own; "KiCad
DRC" and "KiCad ERC" are KiCad's reports, run only when kicad-cli is installed. Nothing here calls a result clean
on KiCad's behalf.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path

from . import api, drc as drc_mod, kicad_cli, model, place as place_mod, route as route_mod, specctra
from .pcb import Pcb, from_netlist, library_dirs
from .schematic import Libraries, Schematic

VERSION = 1


def _err(msg, hint="", status=400):
    from ..studio import StudioError
    return StudioError(msg, hint, status=status)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _keep(path: Path) -> str | None:
    """Copy the file as it is into history/ beside it before it is changed. Returns the copy's name."""
    if not path.is_file():
        return None
    h = path.parent / "history"
    h.mkdir(exist_ok=True)
    n = len(list(h.glob(f"*-{path.name}"))) + 1
    name = f"{n:03d}-{_sha(path)[:8]}-{path.name}"
    shutil.copyfile(path, h / name)
    return name


def _project_files(st, pid: str) -> tuple[dict, dict, Path, Path]:
    p = st.load(pid)
    board = api.load(st, p)
    if board is None:
        raise _err("This design has no board.", "board_import(file=..., project=...) brings one in.", 409)
    if board["format"] != "kicad_pcb":
        raise _err("The design's board is an IDF file: schematic, placement and routing work on KiCad files.",
                   "Import the board's .kicad_pcb.", 409)
    d = api.board_dir(st, p["id"])
    pcb = d / board["file"]
    if not pcb.is_file():
        raise _err(f"The board file {board['file']} is missing from the design's folder.", "Import the board again.", 409)
    return p, board, pcb, pcb.with_suffix(".kicad_sch")


def _refresh(st, p: dict, pcb: Path, prev: dict, text: str, follow: bool = False) -> tuple[dict, dict | None]:
    """Read the board model again from the changed file (in the same frame), and record it on the design. follow:
    the parts moved, so the board is measured again against the enclosure (api.after_change: the enclosure's code is
    never rewritten; each misfit says what moved by how much); the board drawn in the design is made again either
    way. Returns (board, after_change's result)."""
    board = api.read(pcb, origin=prev.get("origin"))
    known = {c["ref"]: c["height"] for c in prev["components"] if (c.get("height") or {}).get("provenance") in ("given", "measured")}
    for c in board["components"]:
        if c["ref"] in known and (c.get("height") or {}).get("value") is None:
            c["height"] = known[c["ref"]]
    if prev.get("connector_overrides"):
        board["connector_overrides"] = prev["connector_overrides"]
    if prev.get("face_overrides"):
        board["face_overrides"] = prev["face_overrides"]
    board["connectors"] = model.connectors(board, board.get("connector_overrides"))
    board["imported"] = {**(prev.get("imported") or {}), "changed": time.time(), "changed_by": text}
    d = pcb.parent
    tmp = d / "board.json.tmp"
    tmp.write_text(json.dumps(board, indent=1, default=str), encoding="utf-8")
    from .. import fsutil
    fsutil.replace(tmp, d / "board.json")
    with st.lock(p["id"]):
        p = st.load(p["id"])
        p["board"] = {**(p.get("board") or {}), "file": pcb.name, "format": "kicad_pcb", "sha256": board["sha256"],
                      "ts": time.time(), "key": api.board_key(board)}
        st.decide(p, "board", text)
        st.save(p)
    api._companion(st, st.load(p["id"]), board, _fresh_step(st, pcb))   # the board drawn as it is now
    fol = api.after_change(st, st.load(p["id"]), board) if follow else None
    return board, fol


def _fresh_step(st, pcb: Path) -> Path | None:
    """KiCad's STEP of the board as it is now (the parts' real bodies for the drawing), or None without KiCad."""
    exe = kicad_cli.find(st.cfg)
    if not exe:
        return None
    try:
        tmp = pcb.parent / ".step-export"
        r = kicad_cli.export(exe, pcb, "step", tmp)
        if not (r.get("ok") and r.get("files")):
            return None
        out = pcb.with_suffix(".step")
        shutil.copyfile(r["files"][0], out)
        shutil.rmtree(tmp, ignore_errors=True)
        return out
    except Exception:                                    # noqa: BLE001 - the drawing falls back to the board model
        return None


def _out_path(src: Path, out: str | None, suffix: str, overwrite: bool) -> Path:
    o = Path(out).expanduser().resolve() if out else src.with_name(f"{src.stem}-{suffix}{src.suffix}")
    if o == src.resolve():
        raise _err("The result would overwrite the file you gave.", "Give out= a different path; the file given is never changed.")
    if o.exists() and not overwrite:
        raise _err(f"{o.name} already exists.", "Give another out=, or overwrite=True.", 409)
    for ext in (".kicad_pro",):                       # the rules travel with the board
        s, t = src.with_suffix(ext), o.with_suffix(ext)
        if s.is_file() and not t.exists():
            shutil.copyfile(s, t)
    return o


def _file(path: str, suffix: str) -> Path:
    f = Path(path).expanduser().resolve()
    if not f.is_file():
        raise _err(f"File not found: {f}", f"Give the absolute path of a {suffix} file.", 404)
    if f.suffix.lower() != suffix:
        raise _err(f"{f.name} is not a {suffix} file.")
    return f


# ---- schematic -----------------------------------------------------------------------------------------------------------
ACTIONS = ("read", "netlist", "erc", "edit", "symbols", "to_board")


SCH_OPS = {"place": ("lib_id", "at", "ref", "value", "footprint", "rot", "mirror", "unit", "props"),
           "wire": ("points",), "connect": ("from", "to"), "net": ("name", "pins", "kind"),
           "label": ("name", "at", "pin", "kind", "rot"), "power": ("lib_id", "pin", "rot"), "junction": ("at",),
           "no_connect": ("pin",), "set": ("ref", "name", "value"), "remove": ("ref",), "annotate": ()}


def check_ops(ops, where: str = "board_schematic ops") -> list:
    """Schematic operations read strictly, before the file is opened: an operation, a key or a label kind the
    editor does not know is refused and named, never dropped."""
    from ..strict import strict_choice, strict_keys
    if ops is None:
        return []
    if not isinstance(ops, (list, tuple)):
        raise _err(f"{where} is a list of operations, such as [{{\"op\": \"net\", \"name\": \"VBUS\", \"pins\": [\"J1.1\"]}}].")
    for i, op in enumerate(ops):
        if not isinstance(op, dict):
            raise _err(f"{where}[{i}] is an object with an \"op\".")
        k = strict_choice(op.get("op"), list(SCH_OPS), f"{where}[{i}].op")
        strict_keys(op, ("op", *SCH_OPS[k]), f"{where}[{i}] ({k})")
        if "kind" in op:
            strict_choice(op["kind"], ("local", "global"), f"{where}[{i}].kind")
        if "mirror" in op and op["mirror"] not in ("", None):
            strict_choice(op["mirror"], ("x", "y"), f"{where}[{i}].mirror")
    return list(ops)


def schematic(st, action: str = "read", project: str | None = None, file: str | None = None, ops: list | None = None,
              libraries: list | None = None, query: str = "", out: str | None = None, size: list | None = None,
              overwrite: bool = False, kicad: bool = True) -> dict:
    a = (action or "read").lower()
    if a not in ACTIONS:
        raise _err(f"Unknown action “{action}”.", ", ".join(ACTIONS) + ".")
    check_ops(ops)
    cfg = st.cfg
    if a == "symbols":
        libs = Libraries(libraries, cfg)
        res = {"libraries": libs.status()}
        if query:
            res["symbols"] = libs.search(query)
            if ":" in query and len(res["symbols"]) == 1 or any(s["lib_id"] == query for s in res["symbols"]):
                from .schematic import lib_pins
                try:
                    res["pins"] = [{k: p[k] for k in ("number", "name", "type", "x", "y")} for p in lib_pins(libs.symbol(query))]
                except KeyError:
                    pass
        return res
    p = None
    if project:
        p, board, pcb, sch_path = _project_files(st, project)
    elif file:
        sch_path = _file(file, ".kicad_sch") if (a != "edit" or Path(file).expanduser().is_file()) else Path(file).expanduser().resolve()
        pcb = sch_path.with_suffix(".kicad_pcb")
    else:
        raise _err("Give project= (a design with a board) or file= (a .kicad_sch).")
    try:
        if sch_path.is_file():
            sch = Schematic.load(sch_path)
        elif a == "edit":
            sch = Schematic.new(sch_path.stem)
            sch.path = sch_path
        else:
            raise _err(f"There is no schematic ({sch_path.name}).", 'action="edit" starts one; or import the board with its .kicad_sch beside it.', 404)
    except ValueError as e:
        raise _err(f"Could not read {sch_path.name}: {e}")
    if a == "read":
        nl = sch.netlist()
        return {"file": str(sch_path), "symbols": [{k: s[k] for k in ("ref", "value", "footprint", "lib_id", "at", "rot", "unit")}
                                                    for s in sch.symbols() if not s["power"]],
                "power_symbols": sorted({s["value"] for s in sch.symbols() if s["power"]}),
                "nets": [{"name": n["name"], "pins": [f"{x['ref']}.{x['pin']}" for x in n["nodes"]]} for n in nl["nets"]],
                "sheets": nl["sheets"], "notes": nl["notes"]}
    if a == "netlist":
        return {"file": str(sch_path), **Schematic.public(sch.netlist())}
    if a == "erc":
        res = {"file": str(sch_path), "form": sch.erc()}
        ks = kicad_cli.status(cfg)
        if not kicad:
            res["kicad"] = {"ran": False, "why": "Not asked for (kicad=False)."}
        elif ks["available"]:
            res["kicad"] = kicad_cli.erc(ks["path"], sch_path, sch_path.parent / "kicad" / "erc")
        else:
            res["kicad"] = {"ran": False, "why": f"{ks['reason']} Form Studio's own subset is above; KiCad's ERC needs "
                                                 f"KiCad: {ks['install']['how']}."}
        res["headline"] = res["form"]["headline"] + (
            f"; KiCad ERC: {res['kicad']['total']} findings" if res["kicad"].get("ran") else "; KiCad ERC not run")
        return res
    if a == "edit":
        if not ops:
            raise _err("edit needs ops.", "For example [{\"op\": \"place\", \"lib_id\": \"Device:R\", \"at\": [100, 50]}].")
        libs = Libraries((libraries or []) + ([sch_path.parent] if sch_path.parent.is_dir() else []), cfg)
        try:
            done = sch.apply(ops, libs)
        except ValueError as e:
            raise _err(str(e), "Symbols come from the KiCad libraries on this computer; action=\"symbols\" lists them.")
        if p is not None:
            kept = _keep(sch_path)
            sch.save(sch_path)
            with st.lock(p["id"]):
                p2 = st.load(p["id"])
                st.decide(p2, "board", f"Schematic {sch_path.name} changed: {len(done)} operation(s).")
                st.save(p2)
            target = sch_path
        else:
            # a schematic that exists is never written over: the result goes to out= (or <name>-edited.kicad_sch)
            target = _out_path(sch_path, out, "edited", overwrite) if sch_path.exists() else sch_path
            kept = None
            target.parent.mkdir(parents=True, exist_ok=True)
            sch.save(target)
        check = Schematic.load(target).erc()
        return {"file": str(target), "done": done, "kept_previous": kept, "erc": {k: check[k] for k in ("by", "headline", "total", "counts", "rows")}}
    # to_board: the netlist as a new board with footprints from the person's KiCad libraries
    if not size or len(size) != 2:
        raise _err("to_board needs size=[width, depth] in mm for the new board's outline.")
    if p is not None:
        raise _err("This design already has a board.", "to_board makes a new board from a schematic file: give file= and "
                   "out=, then board_import the result.", 409)
    nl = sch.netlist()
    dirs = [Path(x).expanduser() for x in (libraries or []) if Path(x).expanduser().is_dir()] + library_dirs(cfg, "footprints")
    doc, info = from_netlist(nl, (float(size[0]), float(size[1])), dirs)
    target = Path(out).expanduser().resolve() if out else pcb
    if target.exists() and not overwrite:
        raise _err(f"{target.name} already exists.", "Give out= another path, or overwrite=True.", 409)
    target.parent.mkdir(parents=True, exist_ok=True)
    doc.save(target)
    return {"file": str(target), **info, "footprint_folders": [str(d) for d in dirs],
            "next": "board_place places the parts; board_route routes them; board_import gives the board's facts and a skeleton to design the enclosure on."}


# ---- placement -----------------------------------------------------------------------------------------------------------
def _enclosure(st, p: dict) -> tuple[dict | None, dict | None]:
    try:
        r = st.rev(p)
        rec = st.recipe(p)
        if not hasattr(rec, "board_layout"):
            return None, None
        v = rec.validate(r["values"])
        return rec.board_layout(v), dict(v)
    except Exception:                                    # noqa: BLE001 - a design without the enclosure's layout
        return None, None


def place(st, project: str | None = None, file: str | None = None, out: str | None = None, fixed: dict | None = None,
          keepouts: list | None = None, max_height: float | None = None, rotate: bool = True, only: list | None = None,
          check_only: bool = False, overwrite: bool = False, gap: float | None = None) -> dict:
    keepouts = place_mod.check_keepouts(keepouts)          # read strictly before any file is opened
    if gap is not None:
        from ..strict import strict_positive
        strict_positive(gap, "board_place gap (mm between courtyards)", allow_zero=True)
    if project:
        p, board, pcb, _sch = _project_files(st, project)
        layout, values = _enclosure(st, p)
    elif file:
        p, pcb = None, _file(file, ".kicad_pcb")
        board = api.read(pcb)
        layout = values = None
    else:
        raise _err("Give project= (a design with a board) or file= (a .kicad_pcb).")
    doc = Pcb.load(pcb)
    if only:
        refs = {f["ref"] for f in doc.footprints()}
        bad = [r for r in only if r not in refs]
        if bad:
            raise _err(f"board_place only: the board has no part {', '.join(map(str, bad))}.",
                       "Parts: " + ", ".join(sorted(refs)) + ".")
    cons = place_mod.constraints(doc, board, layout, values, fixed, keepouts, max_height, gap=gap)
    if check_only:
        chk = place_mod.check(doc, cons)
        return {"file": str(pcb), "constraints": cons.describe(), "check": chk, "silk": place_mod.silk_check(doc),
                "findings": findings(doc, placement=chk)}
    res = place_mod.place(doc, cons, rotate=rotate, only=only)
    cleared = 0
    fol = None
    if res["moved"]:
        refs = {m["ref"] for m in res["moved"]}
        nets = {pd["net"] for f in doc.footprints() if f["ref"] in refs for pd in f["pads"] if pd["net"] > 0}
        cleared = doc.clear_routes(nets) if nets else 0
    if p is not None:
        kept = _keep(pcb)
        doc.save(pcb)
        new, fol = _refresh(st, p, pcb, board, f"Board parts placed: {len(res['moved'])} moved (Form Studio placement).",
                            follow=bool(res["moved"]))
        res["changes"] = api.changes(board, new)
        if fol:
            res["enclosure"] = fol
        target = pcb
    else:
        target = _out_path(pcb, out, "placed", overwrite)
        doc.save(target)
        kept = None
    res.update({"file": str(target), "kept_previous": kept, "tracks_removed": cleared})
    res["findings"] = findings(doc, placement=res["check"])
    if cleared:
        res["note"] = (f"{cleared} tracks and vias of the nets of the moved parts were removed: they no longer reach their "
                       "pads. board_route routes them again.")
    if p is not None and res["moved"]:
        res["next"] = ((fol or {}).get("next") or 'board_check(what="fit") measures the moved parts against the enclosure.') + \
            " board_route routes."
    return res


# ---- routing -------------------------------------------------------------------------------------------------------------
def _kicad_drc(st, pcb: Path, use: bool) -> dict:
    if not use:
        return {"ran": False, "why": "Not asked for (kicad=False)."}
    ks = kicad_cli.status(st.cfg)
    if not ks["available"]:
        return {"ran": False, "why": f"{ks['reason']} The result above is Form Studio's own geometric check, not KiCad's "
                                     f"DRC. To run KiCad's: {ks['install']['how']}."}
    return kicad_cli.drc(ks["path"], pcb, pcb.parent / "kicad" / ("drc-" + _sha(pcb)[:16]))


CLASS_KEYS = ("track_width", "clearance", "via_diameter", "via_drill", "nets")
CLASS_SIZES = ("track_width", "clearance", "via_diameter", "via_drill")
# IPC-2221 (section 6.2): I = k * dT^0.44 * A^0.725, A in square mils, k = 0.048 for an external layer
IPC_K_EXTERNAL = 0.048
IPC_TEMP_RISE_C = 10.0                       # assumed temperature rise over ambient
IPC_COPPER_UM = 35.0                         # assumed 1 oz/ft^2 copper
IPC_SOURCE = (f"IPC-2221 external-layer conductor width (I = 0.048 dT^0.44 A^0.725), at an assumed {IPC_TEMP_RISE_C:g} °C "
              f"rise and {IPC_COPPER_UM:g} um (1 oz) copper")


def check_classes(classes, where: str = "board_route net_classes") -> dict:
    """net_classes read strictly, before any file is touched: each class is {track_width, clearance, via_diameter,
    via_drill, nets}; a key it does not know or a size that is not more than zero is refused and named."""
    from ..strict import strict_keys, strict_positive
    if classes is None:
        return {}
    if not isinstance(classes, dict):
        raise _err(f"{where} is {{class name: {{track_width, clearance, via_diameter, via_drill, nets}}}}, not "
                   f"{type(classes).__name__}.")
    out = {}
    for name, c in classes.items():
        c = strict_keys(c, CLASS_KEYS, f"{where}.{name}")
        for k in CLASS_SIZES:
            if c.get(k) is not None:
                c[k] = strict_positive(c[k], f"{where}.{name}.{k} (mm)")
        nets = c.get("nets")
        if nets is not None:
            if isinstance(nets, str) or not isinstance(nets, (list, tuple)) or not all(isinstance(n, str) and n for n in nets):
                raise _err(f"{where}.{name}.nets is a list of net names or patterns, such as [\"VBUS\", \"/USB_D*\"].")
            c["nets"] = list(nets)
        out[str(name)] = c
    return out


def check_currents(currents, where: str = "board_route currents") -> dict:
    from ..strict import strict_positive
    if currents is None:
        return {}
    if not isinstance(currents, dict):
        raise _err(f"{where} is {{net: amps}}, such as {{\"VBUS\": 2.0}}.")
    return {str(n): strict_positive(a, f"{where}.{n} (A)") for n, a in currents.items()}


def ipc2221_width(amps: float, temp_rise: float = IPC_TEMP_RISE_C, copper_um: float = IPC_COPPER_UM) -> float:
    """The external-layer track width (mm) IPC-2221 gives for a current, rounded up to 0.01 mm."""
    import math
    area_mil2 = (amps / (IPC_K_EXTERNAL * temp_rise ** 0.44)) ** (1 / 0.725)
    width_mil = area_mil2 / (copper_um / 25.4)
    return math.ceil(width_mil * 0.0254 * 100 - 1e-9) / 100


def _matches(pat: str, net: str) -> bool:
    import fnmatch
    import re
    if fnmatch.fnmatchcase(net, pat):
        return True
    try:
        return re.fullmatch(pat, net) is not None
    except re.error:
        return False


def resolve_nets(pattern: str, board_nets: list[str]) -> tuple[list[str], str]:
    """(the board's nets a name or pattern means, how): its own matches first; otherwise the nets whose last
    hierarchical part matches (KiCad names a schematic's local label "/VBUS", "/sheet/VBUS"); [] when none does."""
    hit = [n for n in board_nets if _matches(pattern, n)]
    if hit:
        return hit, "as written"
    leaf = [n for n in board_nets if "/" in n and _matches(pattern, n.rsplit("/", 1)[-1])]
    return leaf, ("hierarchical name" if leaf else "")


def board_net(name: str, board_nets: list[str], where: str) -> list[str]:
    """The board nets one name means (its hierarchical name included); refused, with the nearest, when none."""
    hit, _how = resolve_nets(name, board_nets)
    if not hit:
        import difflib
        near = difflib.get_close_matches(name, board_nets, n=3, cutoff=0.4)
        raise _err(f"{where}: the board has no net “{name}”.",
                   ("Nearest: " + ", ".join(near) + ". " if near else "") + f"The board's nets: "
                   + ", ".join(sorted(board_nets)[:40]) + ("..." if len(board_nets) > 40 else "") + ".")
    return hit


def with_classes(pcb: Path, classes: dict | None, fab: str = "", nets: list[str] | None = None, layers: int = 2,
                 currents: dict | None = None, report: dict | None = None) -> dict | None:
    """The board's project settings (.kicad_pro beside it, or a new one) with these net classes written in:
    {"Power": {"track_width": 0.8, "clearance": 0.2, "via_diameter": 0.8, "via_drill": 0.4, "nets": ["+5V", "GND"]},
    "Default": {...}}. nets: the board's net names; a class's net that the board names hierarchically ("VBUS" for
    "/VBUS") is written as the board's name, and one that matches nothing is listed in report["unmatched_nets"].
    currents: {net: amps}: each net's class at least the IPC-2221 external-layer width (report["currents"]).
    fab: every class raised to the fab's minimum track, spacing, via drill and the via ring it recommends, for its
    process at this many copper layers (form/board/fabs.py); each change in report["raised"].
    None when there is nothing to change."""
    classes = check_classes(classes)
    currents = check_currents(currents)
    report = report if report is not None else {}
    if not classes and not fab and not currents:
        return None
    pro_f = pcb.with_suffix(".kicad_pro")
    try:
        pro = json.loads(pro_f.read_text(encoding="utf-8")) if pro_f.is_file() else {}
    except (OSError, ValueError):
        pro = {}
    ns = pro.setdefault("net_settings", {})
    have = {str(c.get("name") or "Default"): c for c in ns.get("classes") or []}
    have.setdefault("Default", {"name": "Default"})
    pats = [x for x in ns.get("netclass_patterns") or []]
    board_nets = [n for n in (nets or []) if n]
    resolved, unmatched = [], []

    def assign(net_pattern: str, name: str):
        nonlocal pats
        targets = [net_pattern]
        if board_nets:
            hit, how = resolve_nets(net_pattern, board_nets)
            if not hit:
                unmatched.append({"class": name, "pattern": net_pattern})
            elif how == "hierarchical name":
                targets = hit
            resolved.append({"class": name, "pattern": net_pattern, "nets": hit, "matched": how or "nothing"})
        for t in targets:
            pats = [x for x in pats if x.get("pattern") != t] + [{"pattern": str(t), "netclass": name}]

    for name, c in classes.items():
        cur = have.setdefault(name, {"name": name})
        for k in CLASS_SIZES:
            if c.get(k) is not None:
                cur[k] = float(c[k])
        for net in c.get("nets") or []:
            assign(net, name)
    raised = []

    def lift(name, cur, key, low, why):
        old = float(cur.get(key, pcb_defaults()[key]))
        if old < low - 1e-9:
            raised.append({"class": name, "key": key, "from": round(old, 4), "to": round(low, 4), "why": why})
            cur[key] = round(low, 4)
        else:
            cur[key] = old

    if currents:
        from .pcb import Rules
        rules = Rules({"net_settings": {"classes": list(have.values()), "netclass_patterns": pats}}, pro_f.name)
        rows = []
        for net, amps in currents.items():
            names = board_net(net, board_nets, "board_route currents") if board_nets else [net]
            need = ipc2221_width(amps)
            for nm in names:
                cl = rules.class_of(nm)
                if cl == "Default" and (rules.classes["Default"]["track_width"] < need - 1e-9):
                    cl = ("I_" + "".join(ch if ch.isalnum() else "_" for ch in nm).strip("_"))[:40] or "I_net"
                    have.setdefault(cl, {"name": cl, **{k: float(have["Default"].get(k, pcb_defaults()[k]))
                                                          for k in CLASS_SIZES}})
                    pats = [x for x in pats if x.get("pattern") != nm] + [{"pattern": nm, "netclass": cl}]
                lift(cl, have[cl], "track_width", need, f"{amps:g} A on {nm}: {IPC_SOURCE}")
                rows.append({"net": nm, "amps": amps, "ipc_width_mm": need, "class": cl,
                             "track_width_mm": have[cl]["track_width"], "temperature_rise_c": IPC_TEMP_RISE_C,
                             "copper_um": IPC_COPPER_UM, "layer": "external",
                             "evidence": f"computed ({IPC_SOURCE}; the rise and the copper are assumptions)"})
        report["currents"] = rows
    if fab:
        from ..strict import strict_choice
        from . import fabs as fabs_mod
        strict_choice(fab, list(fabs_mod.FABS), "board_route fab")
        pr = fabs_mod.process_for(fab, layers)
        f = fabs_mod.FABS[fab]
        url = pr.get("url", f["url"])

        def rule(k):
            v = pr.get(k)
            return (v[0], f"{f['name']} {pr['label']}: “{v[1]}” ({url}, read {fabs_mod.READ})") if v else (None, "")
        ring = pr.get("annular_rec") or pr.get("annular")
        for name, cur in have.items():
            for key, fk in (("track_width", "trace"), ("clearance", "space"), ("via_drill", "drill")):
                v, why = rule(fk)
                if v:
                    lift(name, cur, key, v, why)
            if ring:
                drill = float(cur.get("via_drill", pcb_defaults()["via_drill"]))
                cur["via_drill"] = drill
                lift(name, cur, "via_diameter", round(drill + 2 * ring[0], 3),
                     f"{f['name']} {pr['label']}: via drill + 2 × ring “{ring[1]}” ({url}, read {fabs_mod.READ})")
        report["fab"] = {"fab": f["name"], "process": pr["label"], "layers": layers, "url": url}
    ns["classes"] = list(have.values())
    ns["netclass_patterns"] = pats
    report["raised"] = raised
    if board_nets:
        report["nets_resolved"] = resolved
        report["unmatched_nets"] = unmatched
    return pro


def pcb_defaults() -> dict:
    from .pcb import KICAD_DEFAULTS
    return KICAD_DEFAULTS


def route(st, project: str | None = None, file: str | None = None, out: str | None = None, engine: str = "form",
          nets: list | None = None, skip: list | None = None, layers: list | None = None, pitch: float | None = None,
          strategy: str = "auto", algorithm: str = "auto", keep_existing: bool = True, vias: bool = True,
          smooth: bool = True, passes: int = 20, time_limit: float = 120.0, kicad: bool = True,
          overwrite: bool = False, net_classes: dict | None = None, fab: str = "", currents: dict | None = None) -> dict:
    eng = (engine or "form").lower()
    if eng not in ("form", "freerouting"):
        raise _err(f"Unknown engine “{engine}”.", "form (Form Studio's router) or freerouting (yours, when installed).")
    check_classes(net_classes)                   # read strictly before any file is opened
    check_currents(currents)
    if fab:
        from ..strict import strict_choice
        from . import fabs as fabs_mod
        strict_choice(fab, list(fabs_mod.FABS), "board_route fab")
    if project:
        p, board, pcb, _sch = _project_files(st, project)
    elif file:
        p, board, pcb = None, None, _file(file, ".kicad_pcb")
    else:
        raise _err("Give project= (a design with a board) or file= (a .kicad_pcb).")
    doc = Pcb.load(pcb)
    cu = doc.cu_layers()
    if layers:
        from ..strict import strict_choice
        layers = [strict_choice(x, cu, "board_route layers (the board's copper layers)") for x in layers]
    board_nets = [n for n in doc.nets().values() if n]
    if nets:
        nets = [m for n in nets for m in board_net(str(n), board_nets, "board_route nets")]
    if skip:
        skip = [m for n in skip for m in board_net(str(n), board_nets, "board_route skip")]
    report: dict = {}
    pro = with_classes(pcb, net_classes, fab, nets=board_nets, layers=len(cu), currents=currents, report=report)
    if pro is not None:                      # the router and KiCad's DRC read the same classes
        from .pcb import Rules
        doc.rules = Rules(pro, pcb.with_suffix(".kicad_pro").name)
    try:
        if eng == "form":
            res = route_mod.route(doc, pitch=pitch, layers=tuple(layers or ("F.Cu", "B.Cu")), nets=nets, skip=skip,
                                  strategy=strategy, algorithm=algorithm, keep_existing=keep_existing, vias=vias,
                                  smooth=smooth, time_limit=float(time_limit), check=False)
        else:
            if not keep_existing:
                doc.clear_routes()
            work = (pcb.parent / "freerouting") if p is not None else (Path(out).expanduser().resolve().parent if out else pcb.parent)
            res = specctra.run(doc, work, st.cfg, passes=passes, nets=nets)
            if not res["ran"]:
                return {"file": str(pcb), "changed": False, **res, "next": 'engine="form" routes with Form Studio\'s own router.'}
    except ValueError as e:
        raise _err(str(e))
    res["references"] = place_mod.place_references(doc)       # the silkscreen too: references clear of the pads
    if p is not None:
        kept = _keep(pcb)
        doc.save(pcb)
        target = pcb
    else:
        target = _out_path(pcb, out, "routed", overwrite)
        doc.save(target)
        kept = None
    if pro is not None:
        target.with_suffix(".kicad_pro").write_text(json.dumps(pro, indent=2), encoding="utf-8")
        res["net_classes"] = doc.rules.describe()
        res.update(report)
    if p is not None:
        _refresh(st, p, pcb, board, f"Board routed by {res['by']}: {res.get('segments', 0)} segments, {res.get('vias', 0)} vias.")
    # the checks read the file as it was written, not the router's memory of it
    written = Pcb.load(target)
    res["check"] = drc_mod.check(written)
    res["kicad_drc"] = _kicad_drc(st, target, kicad)
    res["findings"] = findings(written, res["check"], kicad_drc=res["kicad_drc"])
    un = res["check"]["unconnected_total"]
    res.update({"file": str(target), "kept_previous": kept, "changed": True,
                "checked_by": [drc_mod.BY] + ([res["kicad_drc"]["by"]] if res["kicad_drc"].get("ran") else []),
                "headline": (f"{res.get('segments', 0)} segments and {res.get('vias', 0)} vias by {res['by']}" +
                             _rules_line(doc.rules, report) + "; " +
                             res["check"]["headline"] + ("; KiCad DRC: " + str(res["kicad_drc"]["total"]) + " findings"
                                                         if res["kicad_drc"].get("ran") else "; KiCad DRC not run")),
                "complete": un == 0 and (res.get("complete", True) if eng == "form" else True)})
    return res


def _rules_line(rules, report: dict) -> str:
    """What the widths were, said in the headline: assumed when nothing gave them."""
    out = ""
    if str(rules.source).startswith("assumed"):
        d = rules.classes["Default"]
        out += (f" (all nets at assumed {d['track_width']:g} mm tracks, {d['clearance']:g} mm clearance: KiCad's Default "
                "class; no net classes given)")
    if report.get("raised"):
        out += f"; {len(report['raised'])} class sizes raised (see raised)"
    if report.get("unmatched_nets"):
        out += "; class nets matching no board net: " + ", ".join(u["pattern"] for u in report["unmatched_nets"])
    return out


def copper_check(st, p: dict, kicad: bool = False) -> dict:
    _p, _board, pcb, _sch = _project_files(st, p["id"])
    doc = Pcb.load(pcb)
    res = drc_mod.check(doc)
    res["file"] = pcb.name
    if kicad:
        res["kicad_drc"] = _kicad_drc(st, pcb, True)
    res["findings"] = findings(doc, res, kicad_drc=res.get("kicad_drc"))
    return res


# ---- what is left, grouped, each with what fixes it -----------------------------------------------------------------
# KiCad's DRC types (and Form Studio's own checks') -> what to do. A finding is never hidden: the groups list every
# type with its count, a few examples and the fix.
FIXES = {
    "clearance": "Copper of two nets is too close: board_route(keep_existing=False) routes it again at the rule, or give "
                 "the nets a class with more clearance (net_classes).",
    "shorting_items": "Two nets touch: board_route(keep_existing=False) routes them again.",
    "tracks_crossing": "Two tracks cross on one layer: board_route(keep_existing=False) routes them again.",
    "edge": "Copper is too near the board edge: board_route(keep_existing=False) keeps tracks the edge clearance away; "
            "a connector's pads at the edge are there by design (allow them with a rule in KiCad's Board Setup).",
    "copper_edge_clearance": "Copper is too near the board edge: board_place keeps courtyards the board's "
                             "copper-to-edge clearance inside the outline, board_route keeps tracks off it; a connector "
                             "that mates through the edge has its pads there by design (allow them with a rule).",
    "hole_to_hole": "Two drilled holes are too close: board_route(keep_existing=False) keeps vias the hole-to-hole "
                    "distance away; move the parts apart (board_place) when it is two parts' holes.",
    "hole_clearance": "Copper is too near a hole: board_route(keep_existing=False) routes it again.",
    "keepout": "Copper is in a keep-out: board_route(keep_existing=False) routes around it.",
    "track_width": "A track is narrower than the board's minimum: route again with net_classes at the minimum or more.",
    "via_size": "A via is smaller than the board's minimum: route again with net_classes (via_diameter, via_drill).",
    "unconnected": "A net is not joined: board_route routes what is missing; a pad no way reaches is named in unrouted.",
    "unconnected_items": "A net is not joined: board_route routes what is missing.",
    "via_dangling": "A via joins nothing on one side: board_route(keep_existing=False) routes the net again.",
    "track_dangling": "A track ends on nothing: board_route(keep_existing=False) routes the net again.",
    "overlap": "Two parts' courtyards are closer than the gap: board_place moves them apart.",
    "courtyards_overlap": "Two parts' courtyards overlap: board_place moves them apart.",
    "outside": "A part is not inside the board outline by the margin: board_place moves it in.",
    "cutout": "A part is over a cut-out: board_place moves it.",
    "keepout_part": "A part is in a keep-out: board_place moves it out.",
    "height": "A part is taller than the room over the board: a taller enclosure (headroom), or another part.",
    "silk_over_copper": "A reference is over pads: board_place moves each reference clear of the pads (the parts stay).",
    "silk_overlap": "Two references overlap: board_place moves them apart.",
    "silk_edge_clearance": "A reference is at or over the board edge: board_place moves it inside.",
    "solder_mask_bridge": "Two nets' pads are closer than the solder mask can bridge: space the parts (board_place gap=) "
                          "or set the mask web in KiCad's Board Setup.",
    "lib_footprint_issues": "A footprint is not in the KiCad libraries the project knows (Form Studio's own synthetic "
                            "footprints are not): assign library footprints in KiCad, or add the library.",
    "lib_footprint_mismatch": "A footprint differs from its library copy: update it from the library in KiCad.",
    "text_height": "A text is smaller than the board's minimum: board_place writes references at 0.8 mm or more.",
    "text_thickness": "A text's stroke is thinner than the board's minimum: board_place writes references at 0.15 mm.",
}


def with_findings(st, p: dict, out: dict) -> dict:
    """board_check(what="board"): out with "findings", the board's remaining findings grouped with their fix (KiCad's
    DRC rows among them when it ran). Unchanged for a board that is not a KiCad file."""
    try:
        _p, board, pcb, _sch = _project_files(st, p["id"])
        if (board or {}).get("format") != "kicad_pcb" or not pcb.is_file():
            return out
        out["findings"] = findings(Pcb.load(pcb), kicad_drc=out.get("drc"))
    except Exception as e:                               # noqa: BLE001 - the KiCad report stands; why this did not
        out["findings"] = {"ok": None, "why": f"the board's own checks could not run: {type(e).__name__}: {e}"[:300]}
    return out


def dangling(doc: Pcb) -> list:
    """Tracks that end on nothing and vias that join nothing on a layer (KiCad's track_dangling and via_dangling),
    measured on the copper shapes."""
    from . import geom
    from .pcb import pad_copper
    rows = []
    shapes = []                                      # (shape, net, layers, kind, id)
    for f in doc.footprints():
        for p in f["pads"]:
            if p["layers"] and p["kind"] != "np_thru_hole":
                shapes.append((pad_copper(p)[0], p["net"], set(p["layers"]), "pad", id(p["node"])))
    ts = doc.tracks()
    for i, t in enumerate(ts):
        shapes.append((geom.capsule(t["a"], t["b"], t["w"]), t["net"], {t["layer"]}, "track", ("t", i)))
    vs = doc.vias()
    for i, v in enumerate(vs):
        shapes.append((geom.circle(v["at"], v["size"]), v["net"], set(v["layers"]), "via", ("v", i)))

    def touches(pt, net, layer, own, r):
        return any(n == net and layer in ls and k != own and geom.pt_gap(pt, s) <= r + 1e-6
                   for s, n, ls, _kind, k in shapes)
    for i, t in enumerate(ts):
        for end in (t["a"], t["b"]):
            if not touches(end, t["net"], t["layer"], ("t", i), t["w"] / 2):
                rows.append({"type": "track_dangling", "text": f"a track of {doc.nets().get(t['net'], '?')} ends on "
                                                               f"nothing at {end[0]:.3f}, {end[1]:.3f} ({t['layer']})"})
    for i, v in enumerate(vs):
        cu = [x for x in v["layers"] if x.endswith(".Cu")] or list(v["layers"])
        joined = [la for la in cu if touches(v["at"], v["net"], la, ("v", i), v["size"] / 2)]
        if len(joined) < 2:
            rows.append({"type": "via_dangling", "text": f"a via of {doc.nets().get(v['net'], '?')} at "
                                                         f"{v['at'][0]:.3f}, {v['at'][1]:.3f} joins copper on "
                                                         f"{len(joined)} layer(s)"})
    return rows


def findings(doc: Pcb, copper: dict | None = None, placement: dict | None = None, kicad_drc: dict | None = None) -> dict:
    """Every finding left on the board, grouped by type, each group with its count, up to three examples, who found
    it and the fix: Form Studio's copper check, its silkscreen and dangling-copper checks, the placement check when
    given, and KiCad's DRC when it ran (KiCad's rows are KiCad's own words)."""
    copper = copper if copper is not None else drc_mod.check(doc)
    rows = [(r["type"], r.get("description", ""), drc_mod.BY) for r in copper.get("rows") or []]
    rows += [("unconnected", f"{u['net']}: {u['missing_connections']} connection(s) not made", drc_mod.BY)
             for u in copper.get("unconnected") or []]
    sc = place_mod.silk_check(doc)
    rows += [(r["type"], r["text"], sc["by"]) for r in sc["rows"]]
    rows += [(r["type"], r["text"], "Form Studio dangling-copper check") for r in dangling(doc)]
    if placement:
        rows += [("keepout_part" if r["type"] == "keepout" else r["type"], r["text"], "Form Studio placement check")
                 for r in placement.get("rows") or []]
    if kicad_drc and kicad_drc.get("ran"):
        rows += [(str(r.get("type") or "kicad"), str(r.get("description") or ""), "KiCad DRC") for r in kicad_drc.get("rows") or []]
    groups: dict = {}
    for t, text, by in rows:
        g = groups.setdefault((t, by), {"type": t, "by": by, "count": 0, "examples": [],
                                        "fix": FIXES.get(t, "See the examples; KiCad's DRC explains this type in its report.")})
        g["count"] += 1
        if len(g["examples"]) < 3:
            g["examples"].append(text)
    out = sorted(groups.values(), key=lambda g: (-g["count"], g["type"]))
    return {"groups": out, "total": len(rows), "ok": not rows,
            "headline": ("no findings" if not rows else
                         f"{len(rows)} finding(s) in {len(out)} group(s): " + ", ".join(f"{g['type']} ×{g['count']}" for g in out)),
            "checked": ["Form Studio copper check", "silkscreen (references)", "dangling copper"] +
                       (["placement"] if placement else []) + (["KiCad DRC"] if kicad_drc and kicad_drc.get("ran") else []),
            **({} if kicad_drc and kicad_drc.get("ran") else
               {"note": "KiCad's DRC did not run: these are Form Studio's checks of the same rules (copper, edge, holes, "
                        "courtyards, silkscreen, dangling copper), not KiCad's report."})}


# ---- the Bench -----------------------------------------------------------------------------------------------------------
def _is_kicad(ctx) -> bool:
    return api._has_board(ctx) and (ctx.p.get("board") or {}).get("format") == "kicad_pcb"


def _has_sch(ctx) -> bool:
    b = ctx.p.get("board") or {}
    return _is_kicad(ctx) and (api.board_dir(ctx.st, ctx.p["id"]) / b.get("file", "")).with_suffix(".kicad_sch").is_file()


def _key(name):
    def key(ctx):
        from ..studio import H
        extra = ""
        if name == "sch":
            f = (api.board_dir(ctx.st, ctx.p["id"]) / (ctx.p.get("board") or {}).get("file", "x")).with_suffix(".kicad_sch")
            extra = _sha(f) if f.is_file() else ""
        if name == "place":
            extra = ctx.keys["geometry"]
        return H("board-k2", name, VERSION, (ctx.p.get("board") or {}).get("key"), extra)
    return key


def _copper_run(ctx):
    r = copper_check(ctx.st, ctx.p)
    return {"headline": r["headline"], "evidence": "computed (Form Studio's own check; not KiCad's DRC)", "data": r}


def _place_run(ctx):
    r = place(ctx.st, project=ctx.p["id"], check_only=True)
    return {"headline": r["check"]["headline"], "evidence": "computed (courtyards in the plane)", "data": r}


def _sch_run(ctx):
    r = schematic(ctx.st, "erc", project=ctx.p["id"], kicad=False)
    return {"headline": r["form"]["headline"], "evidence": "computed (Form Studio's ERC subset; not KiCad's ERC)", "data": r}


def register_studies(register) -> None:
    from ..studies import APPLIES, Study
    APPLIES["board_kicad"] = (_is_kicad, "Only for a design whose board is a KiCad file.")
    APPLIES["board_sch"] = (_has_sch, "Only for a design whose board has its schematic (.kicad_sch).")
    register(Study("board.copper", "study", "Board copper",
                   "Form Studio's own geometric check of the board's tracks, vias and pads: clearances, the board "
                   "edge, keep-outs and the connections not yet made. Not KiCad's DRC.", "computed", run=_copper_run,
                   key=_key("copper"), needs=("board_kicad",), inputs=("the board file", "its net classes"), app="board",
                   tool="board_route", order=78))
    register(Study("board.placement", "study", "Board placement",
                   "Every part against the enclosure's constraints: connectors on their openings, the standoffs and "
                   "screw heads, the room under the lid, the board's keep-outs.", "computed", run=_place_run,
                   key=_key("place"), needs=("board_kicad",), inputs=("the board file", "geometry"), app="board",
                   tool="board_place", order=79))
    register(Study("board.schematic", "study", "Schematic checks",
                   "Form Studio's electrical checks of the schematic: pins left open, power pins nothing drives, "
                   "outputs that fight. A subset; not KiCad's ERC.", "computed", run=_sch_run, key=_key("sch"),
                   needs=("board_sch",), inputs=("the schematic file",), app="board", tool="board_schematic", order=80))
