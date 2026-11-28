"""The Bench rows' example pictures, rendered by Form Studio from bundled sample designs (run at build time).

Each picture is a sample building block built in the kernel and drawn by Form Studio's own renderer (form/render.py),
in a temporary data folder: the analysis maps are the map computed on the sample (the result itself), the assembly
pictures are the sample assembled or pulled apart, the rest the sample the entry works on. Written to
form/app/assets/bench/ with manifest.json, which says for every picture what it shows, from which sample, and the
key it was made under (the samples' recipe sources and values, the renderer's and the maps' versions): --check fails
when a picture is missing or its key moved; --if-stale renders only then (the build runs it so).

    .venv/bin/python scripts/bench_examples.py [--check | --if-stale]
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "form" / "app" / "assets" / "bench"
SIZE = (720, 440)                     # drawn at twice the card's 360 × 220
VERSION = 1

# a bundled sample written as code, for the maps that need something to find: walls of 1 and 0.6 mm, a 1 mm pin and
# a 1.2 mm hole (with a 0.4 mm nozzle: under three perimeters is marginal, under two fails)
THIN = '''
"""A sample for the Bench pictures: a plate with a thin rib, a thinner fin, a small pin and a small hole."""
from build123d import Align, Box, Cylinder, Pos
from form.recipes.base import Feature, Param, Recipe, Stage

A = (Align.CENTER, Align.CENTER, Align.MIN)


class Design(Recipe):
    title, summary = "Thin-rib sample", "A plate with a 1 mm rib, a 0.6 mm fin, a 1 mm pin and a 1.2 mm hole."
    params = [Param("rib_t", "Rib", 1.0, 0.4, 4, 0.1, "mm", "form", "rib")]
    features = [Feature("plate", "Plate", "structure"), Feature("rib", "Rib", "structure"),
                Feature("fin", "Fin", "structure"), Feature("pin", "Pin", "interface"), Feature("hole", "Hole", "interface")]

    def build(self, v):
        s = Box(48, 32, 4, align=A)
        st = [Stage("plate", s)]
        s = s + Pos(-8, 0, 4) * Box(v["rib_t"], 28, 18, align=A)
        st.append(Stage("rib", s))
        s = s + Pos(8, 0, 4) * Box(0.6, 24, 12, align=A)
        st.append(Stage("fin", s))
        s = s + Pos(18, 10, 4) * Cylinder(0.5, 3, align=A)
        st.append(Stage("pin", s))
        s = s - Pos(18, -10, 0) * Cylinder(0.6, 4, align=A)
        st.append(Stage("hole", s))
        return st
'''
SOURCES = {"thin": THIN}

# picture id: (sample: a building block's id or a bundled source's, what, caption)
PICTURES = {
    "map-thickness": ("thin", "map:thickness", "The wall-thickness map, computed on a sample plate with a 1 mm rib and a 0.6 mm fin"),
    "map-overhang": ("hose_adapter", "map:overhang", "The overhang map, computed on the sample hose adapter"),
    "map-section": ("storage_box", "map:section", "The layer cross-section map, computed on the sample storage box"),
    "map-features": ("thin", "map:features", "The small-features map, computed on a sample plate with a 1 mm pin and a 1.2 mm hole"),
    "assembled": ("storage_box", "pose:assembled", "Works on parts like these: the sample storage box, assembled"),
    "exploded": ("storage_box", "pose:exploded", "Works on parts like these: the sample storage box, pulled apart"),
    "sheet": ("hose_adapter", "sheet", "Works on a part like this: the sample hose adapter, four views"),
    "part": ("hose_adapter", "iso", "Works on a part like this: the sample hose adapter"),
    "box": ("storage_box", "iso", "Works on a part like this: the sample storage box"),
}
ENTRIES = {
    "map.thickness": "map-thickness", "map.overhang": "map-overhang", "map.section": "map-section",
    "map.features": "map-features",
    "assembly": "assembled", "motion": "assembled", "doc.motion_checks": "assembled", "robot": "assembled",
    "stack": "assembled", "doc.bom": "assembled",
    "instructions": "exploded", "sequence": "exploded", "doc.assembly": "exploded",
    "views": "sheet", "drawing": "sheet", "drawing.pmi": "sheet", "doc.measurement_plan": "sheet", "testplan": "sheet",
    "slice": "box", "simulation": "box", "print.orientation": "box", "orientation": "box", "print.orient": "box",
    "print.warp": "box", "cost": "box", "printers": "box", "lighter": "box", "slicer_project": "box", "threemf": "box",
    "dfm_fdm": "box", "dfm_sla": "box", "dfm_sls": "box", "dfm_mjf": "box", "dfm_injection": "box",
}


def _key(pic: str) -> str:
    from form import analysis, render
    from form.recipes import registry
    rid, what, _ = PICTURES[pic]
    src = SOURCES[rid].encode() if rid in SOURCES else Path(sys.modules[type(registry()[rid]).__module__].__file__).read_bytes()
    h = hashlib.sha256()
    for x in (VERSION, pic, rid, what, SIZE, render.VERSION, analysis.ANALYSIS_VERSION if what.startswith("map:") else 0):
        h.update(repr(x).encode())
    h.update(src)
    return h.hexdigest()[:16]


def entries() -> dict:
    """Every Bench entry id → its picture id (the rest: the sample hose adapter)."""
    from form import studies
    return {s.id: ENTRIES.get(s.id, "part") for s in studies.registry()}


def _render_all(only: list[str]) -> dict:
    os.environ["FORM_DATA"] = tempfile.mkdtemp(prefix="form-bench-examples-")
    from form import analysis, config, render
    from form.studio import Studio
    cfg = config.load()
    cfg.setdefault("general", {})["capabilities"] = ["print"]          # the print maps need a nozzle
    cfg["general"]["new_designs"] = "print"
    st = Studio(cfg)
    made, projects = {}, {}
    try:
        for pic in only:
            rid, what, caption = PICTURES[pic]
            if rid not in projects:
                projects[rid] = (st.create_design("Sample " + rid, SOURCES[rid]) if rid in SOURCES
                                 else st.create("Sample " + rid.replace("_", " "), rid))
            p = st.load(projects[rid]["id"])
            feats = [{"id": f.id, "label": f.label} for f in st.recipe(p).features]
            v = st.view(p)
            if what.startswith("map:"):
                m = analysis.run_map(st, p, what[4:])
                v = {**v, "mesh": [{"feature": "map", "positions": m["positions"], "indices": m["indices"], "colors": m["colors"]}],
                     "edges": v.get("edges")}
                feats = [{"id": "map", "label": m.get("legend", {}).get("title", what[4:])}]
                png = render.render_png(v, feats, "iso", size=SIZE, overlay=False)
            elif what.startswith("pose:"):
                png = render.render_png(render.posed(v, what[5:]), feats, "iso", size=SIZE, overlay=False)
            elif what == "sheet":
                small = (SIZE[0] // 2, SIZE[1] // 2)
                png = render.contact_sheet([render.render_png(v, feats, w, size=small, overlay=False) for w in ("iso", "front", "top", "right")])
            else:
                png = render.render_png(v, feats, what, size=SIZE, overlay=False)
            from PIL import Image
            im = Image.open(io.BytesIO(png)).convert("RGB")
            if im.size != SIZE:
                im = im.resize(SIZE, Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "PNG", optimize=True)
            (OUT / f"{pic}.png").write_bytes(buf.getvalue())
            made[pic] = {"file": f"{pic}.png", "caption": caption, "sample": rid, "what": what,
                         "result": what.startswith("map:"), "key": _key(pic),
                         "evidence": "rendered by Form Studio (form/render.py) from the sample built in the kernel"}
            print(f"{pic}: {len(buf.getvalue()) / 1024:.0f} KB", flush=True)
    finally:
        st.kernel.stop()
    return made


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail when a picture is missing or stale")
    ap.add_argument("--if-stale", action="store_true", help="render only the pictures that are missing or stale")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        man = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        man = {}
    pics = man.get("pictures") or {}
    stale = [k for k in PICTURES if k not in pics or pics[k].get("key") != _key(k) or not (OUT / f"{k}.png").is_file()]
    if a.check:
        if stale:
            print("stale or missing: " + ", ".join(stale))
            return 1
        print("every picture is current")
        return 0
    todo = stale if a.if_stale else list(PICTURES)
    if todo:
        pics.update(_render_all(todo))
    man = {"version": VERSION, "size": list(SIZE), "pictures": {k: pics[k] for k in PICTURES if k in pics},
           "entries": entries(),
           "rule": "Every picture is rendered by Form Studio from a bundled sample design; none is a stock image."}
    (OUT / "manifest.json").write_text(json.dumps(man, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(todo)} rendered, {len(PICTURES) - len(todo)} current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
