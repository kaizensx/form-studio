"""What this person needs, from what they do: You have · You need · Optional, each with its size, a time and why.

    usage(cfg)                     what the designs say: purposes, printers, boards, assemblies, the studies used
    compute(cfg, rows, inv)        the plan: {"have", "need", "optional", "run", "bytes", "seconds", "disk", ...}

What counts, and where it comes from:

    "Set up for" (form/capabilities.py)    render: the Rendering app; exchange: the CAD apps; print: one slicing module
    printers (form/printers.py, designs)   the slicing module for the brand of the printer ("slicers by printer brand");
                                           a brand without its own module gets the one for most printers
    designs with a circuit board           the Board module (and the Routing module, optional)
    designs that are assemblies            the Robot simulation module, optional
    the Bench rows used                    a strength study used once makes the Strength module needed
    game assets                            the Collision module, optional
    always                                 the CAD kernel and the standard parts (in the app)

Sizes are the lock's (exact bytes for this platform); the time is the size over the speed the last downloads ran at
(<modules>/speed.json), or an assumed 8 MB/s that the plan says is assumed, plus a fixed time to unpack. The disk check
counts the download and what it unpacks to (DISK_FACTOR) with a margin, against the free space at the data folder,
before anything downloads.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

ASSUMED_BPS = 8e6
DISK_FACTOR = {"env": 3.0, "app": 2.6, "download": 2.0, "builtin": 0}
DISK_MARGIN = 512 * 1024 ** 2
UNPACK_S = {"env": 60, "app": 25, "download": 5, "builtin": 0}
SPEED_FILE = "speed.json"
SCAN_LIMIT = 500

# printer brand -> slicing module (the one place a slicer is picked by brand)
BRANDS = (("bambu", ("bambu", "x1c", "x1e", "p1s", "p1p", "a1 mini", "h2d")), ("prusa", ("prusa", "mk4", "mk3", "core one", "xl ")),
          ("qidi", ("qidi",)), ("elegoo", ("elegoo", "neptune", "centauri")), ("snapmaker", ("snapmaker", "artisan")),
          ("orca", ("creality", "ender", "voron", "anycubic", "sovol", "flashforge", "artillery", "ratrig", "kobra")))
BRAND_LABEL = {"bambu": "Bambu", "prusa": "Prusa", "qidi": "QIDI", "elegoo": "Elegoo", "snapmaker": "Snapmaker",
               "orca": "other brands"}


def brand_of(name: str) -> str:
    n = f" {str(name or '').lower()} "
    for brand, words in BRANDS:
        if any(w in n for w in words):
            return brand
    return ""


def slicer_for(brand: str) -> str:
    return f"slicer.{brand}" if brand in BRAND_LABEL else "slicer.orca"


# ---- what the designs say -----------------------------------------------------------------------------------------

def usage(cfg: dict) -> dict:
    root = Path(cfg["data"]["dir"]).expanduser()
    out = {"designs": 0, "purposes": {}, "machines": [], "boards": 0, "assemblies": 0, "studies": {}, "games": 0,
           "references": 0}
    try:
        dirs = sorted((d for d in root.iterdir() if d.is_dir() and not d.name.startswith(".")), key=lambda d: d.name)
    except OSError:
        return out
    srcdir = root / ".sources"
    for d in dirs[:SCAN_LIMIT]:
        f = d / "project.json"
        if not f.is_file():
            continue
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(p, dict):
            continue
        out["designs"] += 1
        pur = str(p.get("purpose") or "print")
        out["purposes"][pur] = out["purposes"].get(pur, 0) + 1
        if pur == "game":
            out["games"] += 1
        pr = p.get("printer")
        if isinstance(pr, dict) and pr.get("machine"):
            out["machines"].append(str(pr["machine"]))
        if p.get("board"):
            out["boards"] += 1
        rid = str(p.get("recipe") or "")
        if rid.startswith("src:"):
            for sp in (srcdir / (rid[4:] + ".py"),):
                try:
                    if "def assembly(" in sp.read_text(encoding="utf-8", errors="replace"):
                        out["assemblies"] += 1
                except OSError:
                    pass
        try:
            for s in (d / "artifacts" / "studies").iterdir():
                k = s.name.split(".", 1)[0]
                out["studies"][k] = out["studies"].get(k, 0) + 1
        except OSError:
            pass
    try:
        out["references"] = sum(1 for _ in (root / ".references").iterdir())
    except OSError:
        pass
    return out


# ---- speed and sizes -------------------------------------------------------------------------------------------------

def speed(cfg: dict) -> tuple[float, bool]:
    """(bytes per second, measured?)."""
    from . import apps
    try:
        d = json.loads((apps.root(cfg) / SPEED_FILE).read_text(encoding="utf-8"))
        bps = float(d.get("bps") or 0)
        if bps > 1e4:
            return bps, True
    except (OSError, ValueError, TypeError):
        pass
    return ASSUMED_BPS, False


def record_speed(cfg: dict, nbytes: int, seconds: float) -> None:
    if nbytes < 2e6 or seconds <= 0.2:
        return
    from . import apps
    try:
        p = apps.root(cfg) / SPEED_FILE
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"bps": nbytes / seconds, "ts": time.time(), "bytes": nbytes}), encoding="utf-8")
    except OSError:
        pass


def _bytes(row: dict) -> int:
    m = row.get("module") or {}
    n = int(m.get("size_bytes") or 0)
    if n:
        return n
    hit = re.search(r"(\d[\d.,]*)\s*(MB|GB)", str(m.get("size") or row.get("size") or ""))
    return int(float(hit.group(1).replace(",", "")) * (1e9 if hit.group(2) == "GB" else 1e6)) if hit else 0


def _kind(row: dict) -> str:
    m = row.get("module") or {}
    return m.get("kind") or ("app" if row.get("group") in ("slicer", "cad") else "env")


# ---- the plan -----------------------------------------------------------------------------------------------------

def _wants(cfg: dict, use: dict, inv: dict, rows: dict) -> dict:
    """id -> ("need" | "optional", why)."""
    from .. import capabilities
    caps = set(capabilities.of(cfg))
    w: dict[str, tuple[str, str]] = {"kernel": ("need", "Builds every design"),
                                     "parts": ("need", "Real screws, threads, bearings and gears")}
    if "render" in caps:
        w["blender"] = ("need", "You set Form Studio up for photoreal renders")
    if "exchange" in caps:
        w["freecad"] = ("need", "You set Form Studio up for CAD exchange")
        w["openscad"] = ("need", "You set Form Studio up for CAD exchange")
    if "print" in caps:
        chosen = str((cfg.get("setup") or {}).get("printer_brand") or "")
        # the brand the person picked wins; otherwise the printers set up in the slicers and the designs' printers
        brands = [chosen] if chosen else list(dict.fromkeys([*((inv.get("printers") or {}).get("brands") or []),
                                                             *filter(None, (brand_of(m) for m in use.get("machines", [])))]))
        have = [r for r in rows.values() if r["id"].startswith("slicer.") and r["status"] == "ok"]
        for b in brands:
            sid = slicer_for(b)
            if sid in rows:
                w[sid] = ("need", "Slices for most printers, yours included" if b == "orca" else f"Slices for your {BRAND_LABEL.get(b, b)} printer")
        if not brands:
            if have:
                w[have[0]["id"]] = ("need", "Slices designs made for printing")
            else:
                w["slicer.orca"] = ("need", "Slices for most printers; pick your printer's brand to get its own")
    if use.get("boards"):
        n = use["boards"]
        w["kicad"] = ("need", f"{n} of your designs carr{'ies' if n == 1 else 'y'} a circuit board")
        w["freerouting"] = ("optional", "A second autorouter for your boards")
    else:
        w.setdefault("kicad", ("optional", "For designs made around a circuit board"))
    if use.get("studies", {}).get("strength"):
        w["fea"] = ("need", f"You ran {use['studies']['strength']} strength stud{'y' if use['studies']['strength'] == 1 else 'ies'}")
    else:
        w["fea"] = ("optional", "Answers “will it hold?”: stress, displacement, safety factor")
    if use.get("assemblies"):
        w["robot.mujoco"] = ("optional", f"{use['assemblies']} of your designs are assemblies: load their robot files")
    if use.get("games"):
        w["game.coacd"] = ("optional", "Tighter collision for your game assets")
    if "mesh" in caps:
        w["recon.cadfit"] = ("optional", "One more way to turn meshes into editable CAD")
        w["recon.learned"] = ("optional", "A learned model for simple, boxy meshes")
    w["exemplars.cadevolve"] = ("optional", "Construction ideas for the agent to read")
    return w


def compute(cfg: dict, rows: list[dict] | None = None, inv: dict | None = None, use: dict | None = None) -> dict:
    from .. import capabilities, installer
    from . import inventory
    rows = installer.survey(cfg) if rows is None else rows
    inv = inventory.get(cfg, rows=rows) if inv is None else inv
    use = usage(cfg) if use is None else use
    by = {r["id"]: r for r in rows}
    broken = {m["id"] for m in inv.get("modules", []) if m.get("state") == "broken"}
    bps, measured = speed(cfg)
    wants = _wants(cfg, use, inv, by)
    have, need, opt = [], [], []
    for sid, (level, why) in wants.items():
        r = by.get(sid)
        if r is None:
            continue
        m = r.get("module") or {}
        state = m.get("state") or ("ready" if r["status"] == "ok" else "missing")
        if sid in broken:
            state = "broken"
        kind = _kind(r)
        n = _bytes(r) if kind != "builtin" else 0
        item = {"id": sid, "label": (m.get("label") or r["label"]), "why": why, "state": state, "kind": kind,
                "size_bytes": n, "seconds": round(n / bps + UNPACK_S.get(kind, 20)) if n else UNPACK_S.get(kind, 0),
                "installable": bool(r.get("installable")) or state in ("broken", "update"),
                "noncommercial": bool(m.get("noncommercial") or r.get("noncommercial")),
                "verdict": "", "level": level}
        if r["group"] in ("slicer", "cad"):
            from . import verdicts
            item["verdict"] = verdicts.of_row(r)            # the same words as Settings › Modules (compat.row)
            item["verdict_text"] = ((r.get("program") or {}).get("compat") or {}).get("text", "")
        ok = r["status"] == "ok" and state not in ("broken", "update", "missing")
        if ok or kind == "builtin" and r["status"] == "ok":
            item["status"] = "have"
            have.append(item)
        elif level == "need":
            item["status"] = "need"
            if state == "broken":
                item["why"] = why + ". Its files no longer match: it is reinstalled"
            elif state == "update":
                item["why"] = why + ". This version pins a newer copy"
            need.append(item)
        else:
            item["status"] = "optional"
            opt.append(item)
    run = [i["id"] for i in need if i["installable"] and not i["noncommercial"]]
    total = sum(i["size_bytes"] for i in need if i["id"] in run)
    secs = sum(i["seconds"] for i in need if i["id"] in run)
    d = disk_check(cfg, [i for i in need if i["id"] in run])
    return {"have": have, "need": need, "optional": opt, "run": run, "bytes": total, "seconds": secs,
            "speed": {"bps": bps, "measured": measured}, "disk": d, "usage": use,
            "manual": [i["id"] for i in need if not i["installable"]],
            "licence_first": [i["id"] for i in need if i["installable"] and i["noncommercial"]],
            "printing": "print" in capabilities.of(cfg),
            "brands": sorted(BRAND_LABEL), "brand_labels": BRAND_LABEL, "ts": time.time()}


def disk_check(cfg: dict, items: list[dict]) -> dict:
    """Is there room for these downloads and what they unpack to? {"ok", "need_bytes", "free_bytes", "message"}."""
    from . import inventory
    free, _ = inventory.disk(Path(cfg["data"]["dir"]).expanduser())
    want = int(sum(i.get("size_bytes", 0) * DISK_FACTOR.get(i.get("kind", "env"), 2.5) for i in items))
    want = want + DISK_MARGIN if want else 0
    ok = not want or free >= want
    msg = "" if ok else (f"Not enough room: this needs about {want / 1e9:.1f} GB at the data folder, and "
                         f"{free / 1e9:.1f} GB is free. Free some space, or move the data folder (Settings › General).")
    return {"ok": ok, "need_bytes": want, "free_bytes": free, "message": msg}
