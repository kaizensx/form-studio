"""A design's outputs folder: the files a person (and the agent's reply) hands on, for the head revision only.

    <data>/<project>/outputs/
        <id>_rNN.step .stl .obj .glb .3mf .usdz     the head's exports (as the pipeline made them)
        parts/<id>_rNN_<part>.step .stl             one pair per part of a design with several parts
        <id>_rNN.gcode, <id>_rNN_sliced.3mf          the head's slice, when it was sliced
        <id>_rNN_<kind>.csv .md .json .pdf           documents: parts list, cost, plate plan, tolerance stack,
                                                     studies, manufacturability, ... (written by the tool that made them)
        game/<preset>/...                            a game asset of the head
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
