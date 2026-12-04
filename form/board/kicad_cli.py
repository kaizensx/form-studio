"""The person's own KiCad, through `kicad-cli` (KiCad 8 and later): design-rule and electrical-rule checks, Gerbers,
drill files, pick-and-place, BOM and the board STEP.

Form Studio never ships KiCad and never claims its results: each result is KiCad's report file, kept as it came, and
read into rows that say "KiCad DRC" or "KiCad ERC". When kicad-cli is not installed the result says so and names the
install route (Settings > Modules, `form install kicad`), which the person starts.

    find(cfg)                      the kicad-cli path, or None ([cad].kicad_cli, $FORM_KICAD_CLI, PATH, the usual places)
    drc(exe, pcb, out_dir)         KiCad's DRC as JSON: violations, unconnected items, schematic parity
    erc(exe, sch, out_dir)         KiCad's ERC as JSON
    export(exe, pcb, kind, out)    gerbers | drill | pos | step | bom (from the schematic)
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from ..isolation import host_home

TIMEOUT_S = 600
INSTALL = {"id": "kicad", "how": "Settings > Modules > Board module, or `form install kicad` (the tested official release from "
                                 "Form Studio's mirror on macOS and Windows; Flathub or the download page on Linux)",
           "page": "https://www.kicad.org/download/"}


def _candidates() -> list[str]:
    """Where KiCad's installers put kicad-cli, newest first: /Applications and ~/Applications on macOS; Program Files
    and the per-user Programs folder on Windows; the system and Snap places on Linux (a Flatpak's kicad-cli only
    runs inside its sandbox)."""
    if sys.platform == "darwin":
        apps = ["/Applications/KiCad/KiCad.app"] + sorted(glob.glob("/Applications/KiCad*/KiCad.app"), reverse=True) + \
            sorted(glob.glob("/Applications/KiCad*.app"), reverse=True) + \
            sorted(glob.glob(str(host_home() / "Applications" / "KiCad*" / "KiCad.app")), reverse=True)
        return [f"{a}/Contents/MacOS/kicad-cli" for a in apps]       # a macOS path, written as one (as pcb's)
    if sys.platform.startswith("win"):
        roots = []
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramW6432", ""),
                     str(Path(os.environ["LOCALAPPDATA"]) / "Programs") if os.environ.get("LOCALAPPDATA") else ""):
            if base:
                roots += sorted(glob.glob(str(Path(base) / "KiCad" / "*")), reverse=True)
        return [str(Path(r) / "bin" / "kicad-cli.exe") for r in roots]
    return ["/usr/bin/kicad-cli", "/usr/local/bin/kicad-cli", "/snap/bin/kicad.kicad-cli"]


def find(cfg: dict | None = None) -> str | None:
    from ..modules import apps
    pinned = apps.pinned("kicad", cfg)                 # the tested copy in Form Studio's folder comes first
    if pinned:
        return pinned
    conf = ((cfg or {}).get("cad") or {}).get("kicad_cli", "") or os.environ.get("FORM_KICAD_CLI", "")
    if conf:
        return shutil.which(conf) or (conf if Path(conf).is_file() else None)
    if os.environ.get("FORM_SETUP_PRETEND_MISSING", "") and "kicad" in os.environ["FORM_SETUP_PRETEND_MISSING"].split(","):
        return None
    p = shutil.which("kicad-cli")
    return p or next((c for c in _candidates() if Path(c).is_file()), None)


def version(exe: str) -> str:
    try:
        r = subprocess.run([exe, "version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, stdin=subprocess.DEVNULL)
        return (r.stdout or r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr).strip() else "unknown version"
    except (OSError, subprocess.SubprocessError, IndexError):
        return "unknown version"


def status(cfg: dict | None = None) -> dict:
    from .. import use
    if find(cfg) and not use.on("kicad", cfg):
        return {"available": False, "reason": "The Board module is installed but switched off (Settings > Modules, "
                                              "Use in Form Studio).", "install": INSTALL}
    exe = find(cfg)
    if not exe:
        return {"available": False, "reason": "KiCad's kicad-cli is not installed on this computer.", "install": INSTALL}
    return {"available": True, "path": exe, "version": version(exe)}


def _run(cmd: list[str], timeout: int = TIMEOUT_S) -> dict:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": None, "log": f"kicad-cli did not finish in {timeout} s.", "cmd": cmd}
    except OSError as e:
        return {"ok": False, "code": None, "log": f"kicad-cli could not start: {e}", "cmd": cmd}
    return {"ok": r.returncode == 0, "code": r.returncode, "log": ((r.stdout or "") + (r.stderr or ""))[-4000:], "cmd": cmd}


# ---- rule checks ---------------------------------------------------------------------------------------------------
def _items(v: dict) -> list:
    out = []
    for it in v.get("items") or []:
        pos = it.get("pos") or {}
        out.append({"description": it.get("description", ""), "x": pos.get("x"), "y": pos.get("y"), "uuid": it.get("uuid", "")})
    return out


def parse_drc(report: dict) -> dict:
    """KiCad's DRC JSON report as rows. Only what the report says: type, severity, description, items."""
    rows = []
    for group, label in (("violations", "violation"), ("unconnected_items", "unconnected"), ("schematic_parity", "parity")):
        for v in report.get(group) or []:
            rows.append({"group": label, "type": v.get("type", ""), "severity": v.get("severity", ""),
                         "description": v.get("description", ""), "items": _items(v)})
    sev = {}
    for r in rows:
        sev[r["severity"] or "unknown"] = sev.get(r["severity"] or "unknown", 0) + 1
    return {"by": "KiCad DRC", "kicad_version": report.get("kicad_version", ""), "date": report.get("date", ""),
            "units": report.get("coordinate_units", ""), "rows": rows, "counts": sev, "total": len(rows)}


def parse_erc(report: dict) -> dict:
    rows = []
    for sheet in report.get("sheets") or []:
        for v in sheet.get("violations") or []:
            rows.append({"sheet": sheet.get("path", ""), "type": v.get("type", ""), "severity": v.get("severity", ""),
                         "description": v.get("description", ""), "items": _items(v)})
    sev = {}
    for r in rows:
        sev[r["severity"] or "unknown"] = sev.get(r["severity"] or "unknown", 0) + 1
    return {"by": "KiCad ERC", "kicad_version": report.get("kicad_version", ""), "date": report.get("date", ""),
            "rows": rows, "counts": sev, "total": len(rows)}


def _check(exe: str, kind: str, src: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    rep = out_dir / f"{kind}.json"
    rep.unlink(missing_ok=True)
    sub = ["pcb", "drc"] if kind == "drc" else ["sch", "erc"]
    cmd = [exe, *sub, "--format", "json", "--severity-all", "--units", "mm", "--output", str(rep), str(src)]
    if kind == "erc":
        cmd.remove("--units")
        cmd.remove("mm")
    run = _run(cmd)
    if not rep.is_file():
        return {"ran": False, "by": f"KiCad {kind.upper()}", "error": "kicad-cli wrote no report.", "log": run["log"],
                "cmd": run["cmd"]}
    try:
        data = json.loads(rep.read_text(encoding="utf-8"))
    except ValueError:
        return {"ran": False, "by": f"KiCad {kind.upper()}", "error": "KiCad's report is not JSON.", "log": run["log"]}
    res = parse_drc(data) if kind == "drc" else parse_erc(data)
    return {"ran": True, **res, "report": str(rep), "cmd": run["cmd"], "exit_code": run["code"]}


def drc(exe: str, pcb: Path, out_dir: Path) -> dict:
    return _check(exe, "drc", Path(pcb), Path(out_dir))


def erc(exe: str, sch: Path, out_dir: Path) -> dict:
    return _check(exe, "erc", Path(sch), Path(out_dir))


# ---- fab outputs ---------------------------------------------------------------------------------------------------
KINDS = ("gerbers", "drill", "pos", "step", "bom")
# Options passed to kicad-cli (KiCad 8 and 9 `kicad-cli pcb export ... --help`), per kind: key -> (flag, kind of value)
# where the value is True (a switch), "int", or a tuple of the accepted words. Defaults stay KiCad's, except the ones
# this module always set: drill excellon with a PDF map, pos as CSV in mm for both sides.
OPTIONS = {
    "gerbers": {"layers": ("--layers", "layers"), "precision": ("--precision", (5, 6)),
                "no_x2": ("--no-x2", True), "no_netlist": ("--no-netlist", True),
                "subtract_soldermask": ("--subtract-soldermask", True),
                "disable_aperture_macros": ("--disable-aperture-macros", True),
                "use_drill_file_origin": ("--use-drill-file-origin", True),
                "include_border_title": ("--include-border-title", True), "no_protel_ext": ("--no-protel-ext", True),
                "exclude_refdes": ("--exclude-refdes", True), "exclude_value": ("--exclude-value", True)},
    "drill": {"format": ("--format", ("excellon", "gerber")), "units": ("--excellon-units", ("mm", "in")),
              "zeros": ("--excellon-zeros-format", ("decimal", "suppressleading", "suppresstrailing", "keep")),
              "oval": ("--excellon-oval-format", ("route", "alternate")),
              "origin": ("--drill-origin", ("absolute", "plot")), "mirror_y": ("--excellon-mirror-y", True),
              "min_header": ("--excellon-min-header", True), "separate_th": ("--excellon-separate-th", True),
              "map": ("--generate-map", "bool"), "map_format": ("--map-format", ("pdf", "gerberx2", "ps", "dxf", "svg")),
              "gerber_precision": ("--gerber-precision", (5, 6))},
    "pos": {"side": ("--side", ("front", "back", "both")), "format": ("--format", ("ascii", "csv", "gerber")),
            "units": ("--units", ("in", "mm")), "bottom_negate_x": ("--bottom-negate-x", True),
            "use_drill_file_origin": ("--use-drill-file-origin", True), "smd_only": ("--smd-only", True),
            "exclude_th": ("--exclude-fp-th", True), "exclude_dnp": ("--exclude-dnp", True)},
    "step": {}, "bom": {},
}
FIXED = {"drill": {"format": "excellon", "map": True, "map_format": "pdf"},
         "pos": {"format": "csv", "units": "mm", "side": "both"}}


def check_options(options, where: str = "board_fab options") -> dict:
    """{kind: {option: value}} read strictly: a kind, an option or a value kicad-cli does not take is refused and named."""
    from ..strict import strict_choice, strict_keys
    out = {}
    for kind, o in strict_keys(options, KINDS, where).items():
        o = strict_keys(o, OPTIONS[kind], f"{where}.{kind}")
        for k, v in o.items():
            spec = OPTIONS[kind][k][1]
            if spec is True or spec == "bool":
                if not isinstance(v, bool):
                    from ..studio import StudioError
                    raise StudioError(f"{where}.{kind}.{k} is true or false, not {v!r}.")
            elif spec == "layers":
                if isinstance(v, str):
                    v = [x.strip() for x in v.split(",") if x.strip()]
                if not isinstance(v, list) or not v or not all(isinstance(x, str) and x for x in v):
                    from ..studio import StudioError
                    raise StudioError(f"{where}.{kind}.layers is a list of layer names, such as [\"F.Cu\", \"Edge.Cuts\"].")
                o[k] = v
            else:
                o[k] = strict_choice(v, spec, f"{where}.{kind}.{k}")
        out[kind] = o
    return out


def _flags(kind: str, given: dict | None) -> list[str]:
    o = {**FIXED.get(kind, {}), **(given or {})}
    if kind == "drill" and not o.get("map"):
        o.pop("map_format", None)
    out = []
    for k, v in o.items():
        flag, spec = OPTIONS[kind][k]
        if spec is True:
            if v:
                out.append(flag)
        elif spec == "bool":
            if v:
                out.append(flag)
        elif spec == "layers":
            out += [flag, ",".join(v)]
        else:
            out += [flag, str(v)]
    return out


def export(exe: str, pcb: Path, kind: str, out_dir: Path, sch: Path | None = None, options: dict | None = None) -> dict:
    """One kicad-cli export into out_dir. Returns the files it made and kicad-cli's log. options: this kind's options
    from OPTIONS (check_options read them), passed to kicad-cli as its own flags and listed in the result."""
    pcb, out_dir = Path(pcb), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = pcb.stem
    if kind == "gerbers":
        d = out_dir / "gerbers"
        d.mkdir(exist_ok=True)
        cmd = [exe, "pcb", "export", "gerbers", *_flags(kind, options), "--output", str(d) + os.sep, str(pcb)]
    elif kind == "drill":
        d = out_dir / "drill"
        d.mkdir(exist_ok=True)
        cmd = [exe, "pcb", "export", "drill", *_flags(kind, options), "--output", str(d) + os.sep, str(pcb)]
    elif kind == "pos":
        fmt = (options or {}).get("format", "csv")
        d = out_dir / f"{stem}-pos.{ {'csv': 'csv', 'ascii': 'pos', 'gerber': 'gbr'}[fmt]}"
        cmd = [exe, "pcb", "export", "pos", *_flags(kind, options), "--output", str(d), str(pcb)]
    elif kind == "step":
        d = out_dir / f"{stem}.step"
        cmd = [exe, "pcb", "export", "step", "--force", "--subst-models", "--output", str(d), str(pcb)]
    elif kind == "bom":
        if sch is None or not Path(sch).is_file():
            return {"kind": kind, "ok": False, "files": [], "error": "A BOM comes from the schematic: no .kicad_sch beside the board."}
        d = out_dir / f"{stem}-bom.csv"
        cmd = [exe, "sch", "export", "bom", "--output", str(d), str(sch)]
    else:
        raise ValueError(f"kind is one of {', '.join(KINDS)}")
    # what an earlier export of this board left is taken away first: a second export of the same board then lists
    # the files it wrote (it once read "0 files" and failed, the old Gerbers being there already), and a failed
    # export never reads as made because an old file is still there
    from .. import fsutil
    if Path(d).is_dir():
        for f in Path(d).iterdir():
            if f.is_dir():
                fsutil.rmtree(f)
            else:
                fsutil.unlink(f)
    elif Path(d).is_file():
        fsutil.unlink(d)
    before = set(out_dir.rglob("*"))
    run = _run(cmd)
    made = sorted(str(f) for f in set(out_dir.rglob("*")) - before if f.is_file())
    if not made and Path(d).is_file():
        made = [str(d)]
    out = {"kind": kind, "ok": run["ok"] and bool(made), "files": made, "cmd": run["cmd"], "log": run["log"]}
    if options:
        out["options"] = options
    if kind == "gerbers" and made and not any("edge_cuts" in Path(f).name.lower() or f.lower().endswith(".gm1") for f in made):
        out["warning"] = "No Edge.Cuts Gerber was made: a fab needs the board outline."
    return out
