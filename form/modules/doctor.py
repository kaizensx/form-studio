"""The health check: are the modules still what was installed, do the programs start, is there room to work?

    run(cfg, smoke=True)     check now; the result is kept in <modules>/health.json
    last(cfg)                the last result (or None);  due(cfg): older than a day
    write_manifest(folder)   the SHA-256 of every file of a fresh install (form-manifest.json), written by the installs

What is checked:

    files       every installed module folder against the manifest written when it was installed: a changed or missing
                file makes the module "broken". A data module is checked against the hashes in its own marker (the
                lock's). A folder installed before manifests existed gets one now: that first check is a baseline, and
                the result says so (it proves nothing about the past).
    smoke       each program Form Studio installed or uses: started once with a harmless argument (--version, --help),
                SMOKE_S seconds at most. No answer in time is a warning, not a break (a first start can be slow); an
                exit with an error is a break. Each module Python runs its own import check (IMPORT_S at most).
    folder      the data folder can be written to, and has DISK_LOW_BYTES free.

Repair (repair_ids) names what to reinstall and why; the install itself is an ordinary install job (form/installer.py
Installer.repair), built in a temporary folder and moved into place only when it worked. A copy the person installed
themselves is never touched: the result says to reinstall it themselves.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

MANIFEST = "form-manifest.json"
FILE = "health.json"
SMOKE_S = 5.0
IMPORT_S = 20.0
DISK_LOW_BYTES = 2 * 1024 ** 3
DUE_S = 24 * 3600
SKIP_PARTS = ("__pycache__",)
CHUNK = 1 << 20


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(CHUNK), b""):
            h.update(b)
    return h.hexdigest()


def _files(folder: Path):
    for p in sorted(folder.rglob("*")):
        if p.name == MANIFEST or p.suffix == ".pyc" or any(s in p.parts for s in SKIP_PARTS):
            continue
        try:
            if p.is_file() and not p.is_symlink():
                yield p
        except OSError:
            continue


def write_manifest(folder: Path) -> dict:
    folder = Path(folder)
    files = {p.relative_to(folder).as_posix(): [p.stat().st_size, _sha(p)] for p in _files(folder)}
    m = {"ts": time.time(), "files": files}
    (folder / MANIFEST).write_text(json.dumps(m), encoding="utf-8")
    return m


def verify_folder(folder: Path) -> dict:
    """{"ok", "checked", "changed": [...], "missing": [...], "baseline": bool}."""
    folder = Path(folder)
    try:
        m = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        try:
            m = write_manifest(folder)
        except OSError as e:
            return {"ok": False, "checked": 0, "changed": [], "missing": [], "baseline": False, "error": str(e)}
        return {"ok": True, "checked": len(m["files"]), "changed": [], "missing": [], "baseline": True}
    changed, missing = [], []
    for rel, (size, sha) in m.get("files", {}).items():
        p = folder.joinpath(*rel.split("/"))
        try:
            if not p.is_file():
                missing.append(rel)
            elif p.stat().st_size != size or _sha(p) != sha:
                changed.append(rel)
        except OSError:
            missing.append(rel)
    return {"ok": not changed and not missing, "checked": len(m.get("files", {})), "changed": changed[:20],
            "missing": missing[:20], "baseline": False}


def verify_data(folder: Path) -> dict:
    """A data module against the SHA-256 of each file in its marker (the lock's own hashes)."""
    from . import data
    try:
        mk = json.loads((Path(folder) / data.MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return verify_folder(folder)
    changed, missing = [], []
    for rel, sha in (mk.get("sha256") or {}).items():
        p = Path(folder).joinpath(*rel.split("/"))
        if not p.is_file():
            missing.append(rel)
        elif _sha(p) != sha:
            changed.append(rel)
    return {"ok": not changed and not missing, "checked": len(mk.get("sha256") or {}), "changed": changed,
            "missing": missing, "baseline": False}


# ---- what is installed ------------------------------------------------------------------------------------------

def installed_folders(cfg: dict) -> list[dict]:
    """[{"id", "kind", "folder"}] for every module Form Studio installed here."""
    from . import apps, envs, lock, registry
    out = []
    for m in registry.MODULES:
        if m.kind == "env" and envs.python(m.id, cfg) is not None:
            out.append({"id": m.id, "kind": "env", "folder": envs.env_dir(m.id, cfg)})
        elif m.kind == "app":
            got = apps.installed(m.id, cfg)
            if got:
                out.append({"id": m.id, "kind": "app", "folder": Path(got["folder"]), "exe": got["exe"]})
    try:
        from . import items
        for mid, d in (("exemplars.cadevolve", items._corpus_dir(cfg)), ("recon.learned", items._weights_dir(cfg))):
            from . import data
            if (Path(d) / data.MARKER).is_file():
                out.append({"id": mid, "kind": "data", "folder": Path(d)})
    except Exception:                                    # noqa: BLE001
        pass
    del lock
    return out


def _smoke_argv(aid: str, exe: str) -> list[str] | None:
    if aid.startswith("slicer."):
        return [exe, "--help"]
    if aid == "freecad":                                 # its command-line program, never the window one (no Dock icon)
        from ..cad_bridges import headless_freecad
        return [headless_freecad(exe), "--version"]
    if aid == "blender":                                 # headless: Blender never opens its window for this
        return [exe, "-b", "--version"]
    if aid == "openscad":
        return [exe, "--version"]
    if aid == "kicad":
        return [exe, "version"]
    return None                                          # freerouting: a window program, no command-line check


def smoke(aid: str, exe: str, timeout: float = SMOKE_S) -> dict:
    argv = _smoke_argv(aid, exe)
    if argv is None:
        return {"state": "skipped", "message": "no command-line check for this program"}
    t0 = time.time()
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                           encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
    except subprocess.TimeoutExpired:
        return {"state": "slow", "message": f"did not answer in {timeout:.0f} s", "seconds": timeout}
    except OSError as e:
        return {"state": "failed", "message": f"could not start: {e}", "seconds": round(time.time() - t0, 2)}
    out = (r.stdout + r.stderr).strip()
    ok = r.returncode == 0 or bool(out) and r.returncode in (1,)        # some print their help and exit 1
    return {"state": "ok" if ok else "failed", "seconds": round(time.time() - t0, 2),
            "message": out.splitlines()[0][:120] if ok and out else f"exited with {r.returncode}: {out[-200:]}"}


def _import_check(eid: str, cfg: dict) -> dict:
    from . import envs
    py = envs.python(eid, cfg)
    spec = envs.SPECS.get(eid) or {}
    if py is None or not spec.get("check"):
        return {"state": "skipped", "message": ""}
    t0 = time.time()
    try:
        r = subprocess.run([str(py), "-c", spec["check"]], capture_output=True, text=True, timeout=IMPORT_S,
                           env=envs.child_env(), stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
    except subprocess.TimeoutExpired:
        return {"state": "slow", "message": f"its import check took over {IMPORT_S:.0f} s"}
    except OSError as e:
        return {"state": "failed", "message": str(e)}
    if r.returncode:
        return {"state": "failed", "message": (r.stdout + r.stderr).strip()[-300:] or f"exited with {r.returncode}",
                "seconds": round(time.time() - t0, 2)}
    return {"state": "ok", "message": "imports", "seconds": round(time.time() - t0, 2)}


# ---- the check --------------------------------------------------------------------------------------------------

def _file(cfg: dict) -> Path:
    from . import apps
    return apps.root(cfg) / FILE


def run(cfg: dict, smoke_tests: bool = True, own_programs: dict | None = None) -> dict:
    """Check now. own_programs: {program id: path} of the person's own copies to start too (never repaired)."""
    from . import inventory, registry
    t0 = time.time()
    checks, broken, warnings = [], [], []
    for it in installed_folders(cfg):
        label = registry.label(it["id"])
        v = verify_data(it["folder"]) if it["kind"] == "data" else verify_folder(it["folder"])
        row = {"id": it["id"], "label": label, "kind": it["kind"], "files": v}
        if not v["ok"]:
            why = (f"{len(v['changed'])} file{'s' if len(v['changed']) != 1 else ''} changed" if v["changed"] else "") + \
                  (", " if v["changed"] and v["missing"] else "") + \
                  (f"{len(v['missing'])} missing" if v["missing"] else "") or v.get("error", "files do not match")
            broken.append({"id": it["id"], "label": label, "why": why + " since it was installed", "ours": True})
        if smoke_tests and it["kind"] == "app":
            row["smoke"] = smoke(it["id"], it["exe"])
            if row["smoke"]["state"] == "failed":
                broken.append({"id": it["id"], "label": label, "why": "it did not start: " + row["smoke"]["message"],
                               "ours": True})
            elif row["smoke"]["state"] == "slow":
                warnings.append(f"{label} {row['smoke']['message']}.")
        if smoke_tests and it["kind"] == "env":
            row["smoke"] = _import_check(it["id"], cfg)
            if row["smoke"]["state"] == "failed":
                broken.append({"id": it["id"], "label": label, "why": "its Python no longer imports its libraries",
                               "ours": True})
        checks.append(row)
    for aid, path in (own_programs or {}).items():
        if smoke_tests and path:
            s = smoke(aid, path)
            checks.append({"id": aid, "label": registry.label(aid), "kind": "own", "smoke": s})
            if s["state"] == "failed":
                broken.append({"id": aid, "label": registry.label(aid), "ours": False,
                               "why": "your own copy did not start: " + s["message"] + ". Reinstall it yourself, or "
                                      "install the tested copy under Settings › Modules."})
    data = Path(cfg["data"]["dir"]).expanduser()
    free, _ = inventory.disk(data)
    folder = {"writable": inventory.writable(data), "free_bytes": free, "low": free < DISK_LOW_BYTES}
    if not folder["writable"]:
        warnings.insert(0, f"The data folder {inventory._tilde(data)} cannot be written to. Check its permissions, or "
                           "choose another folder in Settings › General.")
    if folder["low"]:
        warnings.append(f"Only {free / 1e9:.1f} GB is free at the data folder.")
    seen = set()
    broken = [b for b in broken if not (b["id"] in seen or seen.add(b["id"]))]
    out = {"ts": time.time(), "seconds": round(time.time() - t0, 1), "checks": checks, "broken": broken,
           "warnings": warnings, "folder": folder, "ok": not broken and folder["writable"],
           "repairable": [b["id"] for b in broken if b["ours"]]}
    try:
        p = _file(cfg)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    except OSError:
        pass
    return out


def last(cfg: dict) -> dict | None:
    try:
        return json.loads(_file(cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def due(cfg: dict) -> bool:
    if os.environ.get("FORM_NO_DOCTOR") == "1":
        return False
    d = last(cfg)
    return not d or time.time() - float(d.get("ts", 0)) > DUE_S


def own_programs(rows: list[dict]) -> dict:
    """{id: path} of the person's own copies Form Studio uses (Settings › Modules rows)."""
    out = {}
    for r in rows:
        pg = r.get("program") or {}
        own = pg.get("own") or {}
        if r["status"] == "ok" and own.get("path") and (own.get("on") or not (pg.get("pinned") or {}).get("installed")):
            out[r["id"]] = str(Path(os.path.expanduser(own["path"])))
    return out


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="form doctor", description="Check what is installed: hashes, a start of each "
                                 "program, the data folder. Prints JSON.")
    ap.add_argument("--quick", action="store_true", help="hashes and the folder only, no program starts")
    ap.add_argument("--repair", action="store_true", help="reinstall what the check finds broken (Form Studio's own "
                                                         "copies only), then check again")
    a = ap.parse_args(argv)
    from .. import config, installer
    cfg = config.load()
    rows = installer.survey(cfg)
    res = run(cfg, smoke_tests=not a.quick, own_programs=own_programs(rows))
    out: dict = {"health": res}
    if a.repair and res["repairable"]:
        job = installer.Installer(cfg).repair(res["repairable"], start=False)
        job.run()
        out["repair"] = {"state": job.state, "steps": [{k: s.get(k) for k in ("id", "label", "state", "message")}
                                                       for s in job.steps]}
        out["health"] = run(cfg, smoke_tests=not a.quick, own_programs=own_programs(installer.survey(cfg)))
    print(json.dumps(out, indent=1, ensure_ascii=False, default=str))
    return 0 if out["health"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
