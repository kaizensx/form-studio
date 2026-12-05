"""A design's outputs folder: the files a person (and the agent's reply) hands on, for the head revision only.

    <data>/<project>/outputs/
        <id>_rNN.step .stl .obj .glb .3mf .usdz     the head's exports (as the pipeline made them)
        parts/<id>_rNN_<part>.step .stl             one pair per part of a design with several parts
        <id>_rNN.gcode, <id>_rNN_sliced.3mf          the head's slice, when it was sliced
        <id>_rNN_<kind>.csv .md .json .pdf           documents: parts list, cost, plate plan, tolerance stack,
                                                     studies, manufacturability, ... (written by the tool that made them)
        game/<preset>/...                            a game asset of the head
        cam/ drawing/ board/ robot/ images/ ...      a tool's take-away set (deliver): G-code and setup sheet, drawing
                                                     sheets, fab files, robot files, renders, ...; see DELIVERS
        history/rNN/...                              every file above once its revision stopped being the head
        .index.json                                  which file is which: kind, revision, what made it

Artifacts under artifacts/ stay the keyed cache the pipeline reuses; this folder is what is delivered. Files are
copies (never links: a person who saves over a delivered file must not change the cache). history/ keeps the
KEEP_HISTORY newest revisions.

Rule: the folder holds only files of the head revision. When the head moves (a commit, a checkout, an edit), every
file of another revision moves to history/rNN/ at the next save (archive), so a stale drawing, G-code or the STEP of a
discarded variant never sits beside the current ones. A document made again for the same revision replaces its
earlier file of the same kind.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

INDEX = ".index.json"
HISTORY = "history"

#: kinds the pipeline owns: published together, replaced together
MODEL_KINDS = ("model", "part", "slice")
KEEP_HISTORY = 10           # revisions kept under history/ (the oldest go first)
_LOCK = threading.RLock()   # the index is read, changed and written whole: one writer at a time in this process


def folder(st, pid: str) -> Path:
    return Path(st.dir(pid)) / "outputs"


def _index_path(d: Path) -> Path:
    return d / INDEX


def _read(d: Path) -> dict:
    try:
        x = json.loads(_index_path(d).read_text(encoding="utf-8"))
        if isinstance(x, dict) and isinstance(x.get("files"), dict):
            return x
    except (OSError, ValueError):
        pass
    return {"files": {}}


def _write(d: Path, idx: dict) -> None:
    d.mkdir(parents=True, exist_ok=True)
    tmp = _index_path(d).with_suffix(".tmp")
    tmp.write_text(json.dumps(idx, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, _index_path(d))


def safe(name: str) -> str:
    """A file-name-safe form of a part label or a document kind."""
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(name)).strip("_.")[:60] or "file"


def _place(src, dst: Path) -> None:
    """dst gets src's bytes: a file is copied, bytes or str are written (atomically: a reader never sees half)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    if tmp.exists():
        tmp.unlink()
    if isinstance(src, (bytes, bytearray)):
        tmp.write_bytes(bytes(src))
    elif isinstance(src, str) and not os.path.isfile(src):
        tmp.write_text(src, encoding="utf-8")
    else:
        shutil.copyfile(src, tmp)
    os.replace(tmp, dst)


def _archive_one(d: Path, rel: str, rev) -> None:
    f = d / rel
    if not f.is_file():
        return
    tag = f"r{int(rev):02d}" if isinstance(rev, int) or str(rev).isdigit() else "older"
    dst = d / HISTORY / tag / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    os.replace(f, dst)
    try:                                              # an emptied parts/ or game/ folder goes too
        parent = f.parent
        while parent != d and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent
    except OSError:
        pass


def archive(st, pid: str, head: int | None = None) -> list[str]:
    """Move every file of a revision other than `head` (default: the project's head) to history/rNN/. Returns the
    files moved. Cheap when there is nothing to move (one small JSON read): called on every save."""
    with _LOCK:
        return _archive(st, pid, head)


def _archive(st, pid: str, head: int | None = None) -> list[str]:
    d = folder(st, pid)
    if not _index_path(d).is_file():
        return []
    if head is None:
        try:
            head = int(st.load(pid)["head"])
        except Exception:                             # noqa: BLE001 - no head to compare with: nothing moves
            return []
    idx = _read(d)
    moved = []
    for rel, e in list(idx["files"].items()):
        if e.get("rev") != head:
            try:
                _archive_one(d, rel, e.get("rev"))
            except OSError:
                continue
            idx["files"].pop(rel, None)
            moved.append(rel)
    if moved or idx.get("head") != head:
        idx["head"] = head
        _write(d, idx)
    if moved:
        _prune_history(d)
    return moved


def _prune_history(d: Path) -> None:
    h = d / HISTORY
    try:
        revs = sorted((x for x in h.iterdir() if x.is_dir() and re.fullmatch(r"r\d+", x.name)),
                      key=lambda x: int(x.name[1:]))
    except OSError:
        return
    for x in revs[:-KEEP_HISTORY]:
        shutil.rmtree(x, ignore_errors=True)


def publish(st, p: dict, files: dict, kind: str, rev: int | None = None, source: str = "",
            replace_kind: bool = True) -> dict:
    """Put files into the outputs folder for revision `rev` (default the head): {relative name: path | bytes | text}.
    replace_kind: earlier files of the same kind (and revision) that are not in `files` are removed first, so a
    parts list made again replaces the old one. Returns {relative name: absolute path}."""
    with _LOCK:
        return _publish(st, p, files, kind, rev, source, replace_kind)


def _publish(st, p: dict, files: dict, kind: str, rev, source: str, replace_kind: bool) -> dict:
    pid = p["id"]
    rev = int(p["head"] if rev is None else rev)
    d = folder(st, pid)
    _archive(st, pid, int(p["head"]))
    idx = _read(d)
    if replace_kind:
        for rel, e in list(idx["files"].items()):
            if e.get("kind") == kind and rel not in files:
                try:
                    (d / rel).unlink()
                except OSError:
                    pass
                idx["files"].pop(rel, None)
    out = {}
    now = time.time()
    for rel, src in files.items():
        rel = str(rel).replace("\\", "/").lstrip("/")
        if not rel or ".." in rel.split("/") or rel.startswith(HISTORY + "/") or rel == INDEX:
            continue
        dst = d / rel
        _place(src, dst)
        idx["files"][rel] = {"kind": kind, "rev": rev, "source": source, "bytes": dst.stat().st_size, "made": round(now, 3)}
        out[rel] = str(dst)
    idx["head"] = int(p["head"])
    _write(d, idx)
    return out


def document(st, p: dict, kind: str, data, ext: str = "json", source: str = "", rev: int | None = None,
             also: dict | None = None) -> dict:
    """Write a tool's result as a document in the outputs folder: <id>_rNN_<kind>.<ext>, and `also` ({ext: data})
    beside it (a CSV with the JSON, a Markdown summary). An `also` key may carry a name before its extension
    ("curve.png" is written as <id>_rNN_<kind>.curve.png). data: a dict or list (written as JSON for ext json, else as
    Markdown for md), str, bytes or a path. Returns {ext: absolute path}."""
    rev = int(p["head"] if rev is None else rev)
    stem = f"{p['id']}_r{rev:02d}_{safe(kind)}"
    items = {ext: data, **(also or {})}
    files = {}
    for e, x in items.items():
        if isinstance(x, (dict, list)):
            x = json.dumps(x, indent=1, default=str) if e == "json" else to_markdown(kind.replace("_", " ").capitalize(), x)
        files[f"{stem}.{e}"] = x if not isinstance(x, Path) else str(x)
    pub = publish(st, p, files, kind=f"doc:{kind}", rev=rev, source=source)
    return {k[len(stem) + 1:]: v for k, v in pub.items()}          # "json", "md", "csv", "curve.png", ...


def sync_pipeline(st, pid: str) -> dict:
    """After a pipeline run: the head's exports (and its parts and slice) into the outputs folder, older files to
    history. Only files whose node is current for the head are published. Returns {relative name: path}."""
    p = st.load(pid)
    archive(st, pid, int(p["head"]))
    keys = st.keys(p)
    ex = st.read(p, "exports", keys["exports"])
    out = {}
    if ex and ex.get("rev") == p["head"]:
        d = st.apath(p, "exports", keys["exports"])
        files = {f["name"]: d / f["name"] for f in (ex.get("files") or {}).values() if (d / f["name"]).is_file()}
        out.update(publish(st, p, files, "model", source="pipeline exports"))
        parts = {}
        for row in ex.get("parts") or []:
            for k in ("step", "stl"):
                if row.get(k) and (d / row[k]).is_file():
                    parts[row[k]] = d / row[k]
        out.update(publish(st, p, parts, "part", source="pipeline exports, one file per part"))
    try:
        sl = st.read(p, "slice", keys["slice"])
    except Exception:                                 # noqa: BLE001 - no slice key (design only): nothing to add
        sl = None
    if sl:
        d = st.apath(p, "slice", keys["slice"])
        stem = f"{p['id']}_r{int(p['head']):02d}"
        files = {}
        if sl.get("plates"):
            for pl in sl["plates"]:
                for k, name in (("gcode", f"{stem}_plate{pl['n']}.gcode"), ("threemf", f"{stem}_plate{pl['n']}_sliced.3mf")):
                    if pl.get(k) and (d / pl[k]).is_file():
                        files[name] = d / pl[k]
        else:
            for k, name in (("gcode", f"{stem}.gcode"), ("threemf", f"{stem}_sliced.3mf")):
                if sl.get(k) and (d / sl[k]).is_file():
                    files[name] = d / sl[k]
        out.update(publish(st, p, files, "slice", source="slicer (a simulation)"))
    return out


def listing(st, p: dict) -> dict:
    """What the outputs folder holds for the head: {"folder", "revision", "files": [{file, path, kind}], "history"}.
    Files whose bytes are missing are left out."""
    d = folder(st, p["id"])
    idx = _read(d)
    rows = []
    for rel, e in sorted(idx["files"].items()):
        if e.get("rev") != p["head"] or not (d / rel).is_file():
            continue
        rows.append({"file": rel, "path": str(d / rel), "kind": e.get("kind", "")})
    out = {"folder": str(d), "revision": int(p["head"]), "files": rows}
    h = d / HISTORY
    if h.is_dir() and any(h.iterdir()):
        out["history"] = str(h)
    return out


def head_path(st, p: dict, name: str) -> str | None:
    """The outputs copy of a head export named `name` (e.g. keycap_r05.step), or None."""
    d = folder(st, p["id"])
    e = _read(d)["files"].get(name)
    return str(d / name) if e and e.get("rev") == p["head"] and (d / name).is_file() else None


def to_markdown(title: str, data, depth: int = 0) -> str:
    """A readable Markdown page of a tool's result: scalars as "key: value" lines, a list of flat dicts as a table,
    nested dicts as sections. Generic, so every tool's result reads the same way."""
    lines = [f"# {title}", ""] if depth == 0 else []
    lines += _md(data, depth + 1)
    return "\n".join(lines).rstrip() + "\n"


def _cell(v) -> str:
    if isinstance(v, float):
        v = f"{v:.4g}"
    elif isinstance(v, (dict, list)):
        v = json.dumps(v, default=str)
        v = v if len(v) <= 80 else v[:77] + "..."
    return str(v).replace("|", "\\|").replace("\n", " ")


def _flat(rows) -> bool:
    return bool(rows) and all(isinstance(r, dict) for r in rows) and \
        all(not isinstance(v, (dict, list)) or len(json.dumps(v, default=str)) <= 80 for r in rows for v in r.values())


def _md(x, level: int) -> list:
    out = []
    if isinstance(x, dict):
        simple = [(k, v) for k, v in x.items() if not isinstance(v, (dict, list))]
        for k, v in simple:
            out.append(f"- **{k}**: {_cell(v)}")
        if simple:
            out.append("")
        for k, v in x.items():
            if isinstance(v, (dict, list)) and v:
                out.append("#" * min(6, level + 1) + f" {k}")
                out.append("")
                out += _md(v, level + 1)
    elif isinstance(x, list):
        if _flat(x):
            cols = list(dict.fromkeys(k for r in x for k in r))
            out.append("| " + " | ".join(cols) + " |")
            out.append("|" + "---|" * len(cols))
            for r in x:
                out.append("| " + " | ".join(_cell(r.get(c, "")) for c in cols) + " |")
            out.append("")
        else:
            for i, v in enumerate(x):
                if isinstance(v, (dict, list)):
                    out.append("#" * min(6, level + 1) + f" {i + 1}")
                    out.append("")
                    out += _md(v, level + 1)
                else:
                    out.append(f"- {_cell(v)}")
            out.append("")
    else:
        out += [_cell(x), ""]
    return out


def table_csv(rows: list, cols: list | None = None) -> str:
    """CSV text of a list of dicts (columns: `cols`, else every key in order of first appearance)."""
    import csv
    import io
    cols = cols or list(dict.fromkeys(k for r in rows for k in r))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for r in rows:
        w.writerow(["" if r.get(c) is None else (json.dumps(r[c], default=str) if isinstance(r[c], (dict, list)) else r[c])
                    for c in cols])
    return buf.getvalue()


def ensure(st, pid: str, quiet_s: float = 0.0) -> dict | None:
    """A finished design leaves its files without being asked: when the head's exports are not current and no
    pipeline is running for it, start one (exports, checks; slice for a print). Returns {"job", "note"} when a run was
    started or is running, None when the files are already current. Never raises: the design stands either way."""
    try:
        p = st.load(pid)
        if (st.status(p).get("exports") or {}).get("state") == "current":
            try:
                if not listing(st, p)["files"]:
                    sync_pipeline(st, pid)           # made before outputs/ existed: publish what is there
            except Exception:                        # noqa: BLE001
                pass
            return None
        running = [j for j in list(getattr(st.jobs, "_mem", {}).values())
                   if j.get("project") == pid and j.get("state") == "running" and j.get("kind", "pipeline") == "pipeline"]
        jid = running[-1]["id"] if running else st.run(pid, supersede=True, quiet_s=float(quiet_s))
        return {"job": jid, "note": f"STEP, STL and the other files of r{int(p['head']):02d} are being written to "
                                    f"{folder(st, pid)} (get_job(project='{pid}', job='{jid}') waits for them)."}
    except Exception:                                # noqa: BLE001
        return None


def _rev_of(result) -> int | None:
    if isinstance(result, dict):
        for k in ("rev", "revision"):
            v = result.get(k)
            if isinstance(v, int) and not isinstance(v, bool):
                return v
    return None


def attach(st, project: str, kind: str, result, csv_rows: list | None = None, source: str = "",
           extra: dict | None = None):
    """A tool's result kept as a document in the design's outputs folder, and its paths added to the result as
    "document": <id>_rNN_<kind>.json (the result as returned) and .md (the same, readable), plus .csv of csv_rows
    and any `extra` files ({ext: path | bytes | text}). A result that describes another revision than the head is not
    written (it says so). Never fails the tool: a write that fails says why in "document"."""
    if not isinstance(result, dict):
        return result
    try:
        p = st.load(project)
        rv = _rev_of(result)
        if rv is not None and rv != p["head"]:
            result["document"] = (f"not written: this result describes r{rv:02d}, not the head r{int(p['head']):02d}; "
                                  "run it again for the head")
            return result
        body = {k: v for k, v in result.items() if k not in ("document", "png", "image_b64")}
        also = {"md": body}
        if csv_rows:
            also["csv"] = table_csv(csv_rows)
        also.update(extra or {})
        paths = document(st, p, kind, body, "json", source=source or kind, also=also)
        result["document"] = {"folder": str(folder(st, project)), **paths}
    except Exception as e:                           # noqa: BLE001 - the result stands; the file is a convenience
        result["document"] = f"not written: {type(e).__name__}: {e}"[:200]
    return result


def set_names(p: dict, kind: str, files, rev: int, keep_names: bool = False) -> dict:
    """{name in the outputs folder: source path} for a tool's set of files. files: {name: path} or a list of paths.
    A top-level name is made <id>_rNN_<kind><ext> when its stem is the kind, <id>_rNN_<kind><name> when it starts with
    "." or "_" (a suffix: ".pdf", "_setup-sheet.md"), kept when it already starts with <id>_rNN, else
    <id>_rNN_<kind>_<name>. A name with a folder in it (meshes/link.stl, a script folder) is kept as it is, so the
    files of a set that point at each other (a URDF at its meshes, a Fusion script at its steps) still find them;
    keep_names keeps every name."""
    items = files.items() if isinstance(files, dict) else ((Path(f).name, f) for f in files)
    pre = f"{p['id']}_r{int(rev):02d}"
    k = safe(kind)
    out = {}
    for name, src in items:
        if src is None or not Path(str(src)).is_file():
            continue
        name = str(name).replace("\\", "/").lstrip("/")
        if not keep_names and "/" not in name:
            stem = Path(name).stem
            if name.startswith((".", "_")):
                name = f"{pre}_{k}{name}"
            elif stem == k:
                name = f"{pre}_{k}{Path(name).suffix}"
            elif not name.startswith(pre):
                name = f"{pre}_{k}_{name}"
        out[name] = Path(str(src))
    return out


def deliver_files(st, project: str, kind: str, files, subdir: str = "", source: str = "", rev: int | None = None,
                  keep_names: bool = False):
    """Deliver a tool's take-away files (G-code, drawing sheets, fab files, robot files, renders, ...) into the
    design's outputs folder: <subdir>/<id>_rNN_<kind>... (set_names), replacing the set of the same kind the head
    had, earlier revisions' files to history/ (archive). rev: the revision the files are of (None: the head). Files of
    another revision than the head are not delivered. Returns {"folder", "files": [absolute paths]} or, when nothing
    was delivered, a string saying why. Never raises: the tool's own files stand either way."""
    try:
        p = st.load(project)
        head = int(p["head"])
        if rev is not None and int(rev) != head:
            return (f"not delivered: these files are of r{int(rev):02d}, not the head r{head:02d}; "
                    "make them again for the head")
        sub = "/".join(safe(x) for x in str(subdir).replace("\\", "/").split("/") if x) if subdir else ""
        names = set_names(p, kind, files, head, keep_names)
        if not names:
            return "not delivered: the tool wrote no file"
        pub = publish(st, p, {(f"{sub}/{n}" if sub else n): f for n, f in names.items()}, kind=f"set:{kind}",
                      rev=head, source=source or kind)
        return {"folder": str(folder(st, project) / sub) if sub else str(folder(st, project)),
                "files": sorted(pub.values())}
    except Exception as e:                           # noqa: BLE001 - a convenience copy never fails the tool
        return f"not delivered: {type(e).__name__}: {e}"[:200]


def deliver(st, project: str, kind: str, result, files, subdir: str = "", source: str = "", rev: int | None = None,
            keep_names: bool = False):
    """deliver_files for a tool whose result is a dict: the delivered paths go in result["delivered"] (the files the
    agent's reply names). The revision is rev, else the result's own "rev"/"revision"; a result of another revision
    than the head says it was not delivered."""
    if not isinstance(result, dict):
        return result
    rv = rev if rev is not None else _rev_of(result)
    result["delivered"] = deliver_files(st, project, kind, files, subdir, source, rv, keep_names)
    return result


def _cam_set(r: dict):
    files = {q["filename"]: q["file"] for pg in r.get("programs") or [] for q in [pg] + pg.get("per_tool", [])}
    files["_setup-sheet.md"] = r.get("setup_sheet")
    return "cam", "cam", files, False


def _drawing_set(r: dict):
    files = [v for k, v in (r.get("paths") or {}).items() if k in ("pdf", "svg", "dxf", "png")]
    if (r.get("dwg") or {}).get("written"):
        files.append(r["dwg"]["path"])
    return "drawing", "drawing", files, False


def _drawing_assembly_set(r: dict):
    fs = r.get("files") or {}
    files = [s[k] for s in fs.get("sheets") or [] for k in ("pdf", "svg", "png") if s.get(k)]
    return "drawing_assembly", "drawing", files + ([fs["pdf"]] if fs.get("pdf") else []), False


def _robot_set(r: dict):
    d = Path(r["dir"])
    files = {v: d / v for v in (r.get("files") or {}).values()}
    files.update({f.relative_to(d).as_posix(): f for f in sorted((d / "meshes").rglob("*")) if f.is_file()})
    return "robot", "robot", files, False


def _board_set(r: dict):
    import zipfile
    made = r.get("files") or {}
    files = [f for v in made.values() if v.get("ok") for f in v.get("files") or [] if Path(f).is_file()]
    named = {Path(f).name: f for f in files}
    fab = [f for k in ("gerbers", "drill") for f in (made.get(k) or {}).get("files") or [] if Path(f).is_file()]
    if fab:                                           # what a fab asks for: the Gerbers and drill files in one zip
        z = Path(r["folder"]) / "gerbers-drill.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in fab:
                zf.write(f, Path(f).name)
        named["_gerbers-drill.zip"] = str(z)
    return "board", "board", named, False


def _instructions_set(r: dict):
    return "assembly_instructions", "", {".pdf": r.get("pdf_path")}, False


def _pmi_set(r: dict):
    return "pmi", "", [r["path"]], False


#: the take-away files of a result that several callers make (the MCP tool, the CLI, the app's own calls):
#: what -> (result -> (kind, subfolder, files, keep_names))
SETS = {"cam": _cam_set, "drawing": _drawing_set, "drawing_assembly": _drawing_assembly_set, "robot": _robot_set,
        "board": _board_set, "assembly_instructions": _instructions_set, "pmi": _pmi_set}


def deliver_result(st, project: str, what: str, result, rev: int | None = None, source: str = ""):
    """deliver for one of SETS: the files of `result` picked out the same way wherever the result was made, so a
    CNC program posted from the chat, the CLI or the app lands in the same place. Returns the result."""
    if not isinstance(result, dict):
        return result
    try:
        kind, sub, files, keep = SETS[what](result)
    except Exception as e:                           # noqa: BLE001 - a result without its files: say so, never fail
        result["delivered"] = f"not delivered: {type(e).__name__}: {e}"[:200]
        return result
    return deliver(st, project, kind, result, files, subdir=sub, source=source or what, rev=rev, keep_names=keep)


def delivered_line(d) -> str:
    """One line naming the delivered files, for a tool that answers in text (a picture and a caption)."""
    if isinstance(d, dict) and d.get("files"):
        return "Delivered to the outputs folder: " + ", ".join(d["files"])
    return str(d) if d else ""


#: Every MCP tool that writes files a person takes away, and where the call that delivers them into the design's
#: outputs folder lives ("" = the tool's own function; else "module:function"). tests/test_outputs.py checks this
#: against the server: a tool whose docstring names a file it writes must be here or in NOT_DELIVERED with a reason.
DELIVERS = {
    "run_pipeline": "form.outputs:sync_pipeline",           # STEP, STL, OBJ, GLB, 3MF, parts, slice
    "cam_post": "",                                          # cam/: G-code per setup (and per tool), setup sheet
    "drawing": "",                                           # drawing/: PDF, SVG, DXF, PNG, DWG; assembly sheets
    "export_pmi": "",                                        # <id>_rNN_pmi_AP242.step
    "check_drawing": "",                                     # the check as a document (JSON, Markdown)
    "board_fab": "",                                         # board/: Gerbers, drill, pick-and-place, BOM, STEP, zip
    "robot_files": "",                                       # robot/: URDF, SRDF, MJCF, meshes/
    "game_asset": "form.game:game_asset",                    # game/<preset>/: GLB/FBX, LODs, textures
    "render_photo": "",                                      # images/: the render
    "turntable": "",                                         # images/: the animation
    "animate": "",                                           # images/: turntable, morph or motion film
    "share_card": "",                                        # images/: the card
    "motion_study": "",                                      # images/: the MP4 film when video=True
    "assembly_instructions": "",                             # <id>_rNN_assembly_instructions.pdf
    "export_part": "",                                       # parts/: one part's STEP and STL
    "freecad_macro": "",                                     # <id>_rNN_freecad_macro.FCMacro beside the STEP
    "freecad_partdesign": "",                                # freecad/: .FCStd, its script, the states
    "fusion_script": "",                                     # fusion/<id>_rNN/: the script folder
    "test_plan": "",                                        # TEST_PLAN.pdf, .md, TEST_CHECKLIST.csv
    "results_report": "",                                   # RESULTS_REPORT.pdf, .md
    "open_in_slicer": "",                                    # slicer/: the project 3MF(s)
    "slice_test_piece": "",                                  # test_piece STL and G-code
    "plate_plan": "",                                        # plates/: the plates' 3MF, the plan as a document
    "flat_pattern": "",                                      # DXF, flat blank STEP, PNG, the result as a document
    "bom": "",                                               # parts list CSV, Markdown, JSON (PDF when asked)
    "tolerance_stack": "form.stack.tools:_keep",              # the stack as a document (JSON, Markdown, CSV)
    "strength_study": "form.fea.tools:_keep",                 # the finished study as a document
    "estimate_cost": "",                                     # cost document
    "cost_compare": "",                                      # cost comparison document
    "manufacturability": "",                                 # the DFM report as a document
}

#: Tools whose docstring names a file kind but that deliver nothing to a design's outputs folder, and why.
NOT_DELIVERED = {
    "apply_topology": "makes a new revision; its exports are the pipeline's (run_pipeline)",
    "ask_measurement": "a picture to show the person, not a file to keep",
    "board_import": "reads the person's board into the design (input)",
    "board_schematic": "edits the board's own source (.kicad_sch) in place or a file the person named; fab files "
                       "are board_fab's",
    "build_candidates": "candidates are not a design's head; the picked one's files come from its pipeline",
    "cam_plan": "a plan, no file; cam_post writes and delivers the G-code",
    "cam_simulate": "re-simulates the delivered G-code; writes only the viewport's file",
    "catalogue_parts": "a catalogue of bought parts, not a design's files",
    "compare_drawing": "compares a person's drawing with a model; nothing of a design to deliver",
    "compare_reconstructions": "pictures of routes to choose from, not the design's files",
    "constrain_sketch": "edits a sketch of the design (a new revision); its exports are the pipeline's",
    "create_design": "makes a design; its files come from the pipeline it starts (outputs.ensure)",
    "cut_file_check": "reads and checks a DXF; writes nothing to keep",
    "drawing_to_cad": "makes a design from a drawing; its files come from its pipeline",
    "drawing_views": "reads a person's drawing (input)",
    "edit_design": "a new revision; its exports are the pipeline's",
    "export_recipe": "a recipe (code), not a design's files; written where the person asked",
    "fetch_link": "downloads the person's link (input)",
    "get_project": "lists the delivered files (output_files)",
    "import_reference": "reads the person's file (input)",
    "inspect_fcstd": "reads a FreeCAD file (input)",
    "lattice_fill": "a new revision; its exports are the pipeline's",
    "make_lithophane": "makes a design; its files come from the pipeline it starts",
    "mesh_quality": "measures a mesh (input)",
    "open_in": "opens the delivered files in another program",
    "pack_plate": "a layout, no file; plate_plan(write_3mf=true) writes and delivers it",
    "plan_design": "a plan, no file",
    "print_simulation": "a picture of a layer to look at, not a file to keep",
    "read_document": "reads the person's document (input)",
    "reconstruct": "makes a design from a mesh; its files come from its pipeline (reconstruction/ keeps the routes)",
    "render": "a picture to look at, not a file to keep (render_photo delivers renders)",
    "repair_sketch": "edits a sketch of the design (a new revision); its exports are the pipeline's",
    "request_release": "writes the release folder the person approves, its own deliverable",
    "scan_check": "measures a scan (input)",
    "service_preflight": "checks a DXF against a service's rules; writes nothing",
    "set_appearance": "a setting; the 3MF with colours comes from the pipeline",
    "set_part_print": "a setting; plates and slices come from the pipeline",
    "set_print_setup": "a setting; the slice comes from the pipeline",
    "standard_part": "makes a design; its files come from its pipeline",
    "suggest_orientation": "a picture of orientations to choose from",
    "texture": "on a design: a new revision (its exports are the pipeline's); on a file: written to out=, the "
               "person's path",
    "triage": "reads what the person brings (input)",
    "export_project": "the whole project as one archive (outputs included), written where the person asked",
    "geometry_diff": "a picture of what changed between two revisions, to look at",
    "analyze": "an analysis map to look at",
    "refine_design": "a new revision; its exports are the pipeline's",
    "get_strength_study": "reads a study that strength_study delivered",
}
