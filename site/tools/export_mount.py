"""Export the design the home page's tour draws: the motor mount, built and studied by Form Studio's own engine.

    FORM_DATA=.dev/web/mount FORM_CONFIG=/nonexistent PYTHONPATH=. .venv/bin/python site/tools/export_mount.py

Needs the Strength module (Settings › Modules, or FORM_FEA_PYTHON / FORM_ENGINES_DIR pointing at one). The design's
source is site/tools/mount_design.py; the script creates it in the scratch data folder (when it is not there yet), sets
its material (6061-T6), runs the pipeline, the mass, a linear static strength study (250 N along -X on the pilot bore,
the underside fixed) and the CNC manufacturability check, and writes what the engine returned. Nothing the tour shows
is typed by hand: a number the engine did not compute is not in the file, and the page leaves it out.

Writes site/assets/data/mount.json and mount-field.bin:
    design    name, revision, features with their values, size, volume, checks with their rollup
    mass      the mass headline with its material and evidence
    strength  the study's definition, headline, safety factor (and its lower value under the stated error), peak
              stress and where, displacement, the discretisation error, convergence, singularities and evidence
    field     how to read mount-field.bin: the strength study's surface mesh as little-endian arrays (positions int16 in
              0.01 mm, triangles uint16, the B-rep face of each triangle uint16), von Mises stress per vertex (uint16 of
              the field's largest value), which vertices lie in a singular zone the study left out (uint8), and the
              engine's draft and curvature map colours at each triangle corner (RGB uint8), sampled from the maps'
              own finer mesh at a point just inside that corner, on the map vertex whose normal agrees
    maps      the draft, curvature and zebra maps' legends, stats and evidence as the engine gave them
    drag      the engine's preview of the upright 6 mm taller (the value a face drag sets): volume and size
    knowledge the Overview's Knowledge page as the engine reads it back: what the design is, decisions and notes with
              their evidence (recorded here by this script as the agent: specified ones name their source, the rest
              are assumed; nothing is measured, which only a person records), open questions and the documents made
              from the templates, the FMEA with how many of its rows a passing check covers
    bench     every entry of the Bench with its chapter, state, row and evidence
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "site" / "assets" / "data" / "mount.json"
BIN = OUT.with_name("mount-field.bin")
NAME = "Motor mount"
BRIEF = "A NEMA 17 motor mount for a 2020 rail, machined from 6061-T6."
STUDY = {"kind": "static", "name": "Belt pull, 250 N",
         "fixtures": [{"type": "fixed", "faces": [[28.0, 10.0, 0.0]]}],
         "loads": [{"type": "force", "faces": [[17.0, 49.0, 36.0]], "vector": [-250.0, 0.0, 0.0]}],
         "material": "AL-6061"}


RUN = ["dfm_cnc", "map.thickness", "drawing", "drawing.pmi", "doc.bom", "views", "doc.measurement_plan", "cam_3axis",
       "cost.process"]
# what the page reads of a strength result
KEEP = ["headline", "evidence", "how_known", "converged", "model", "seconds", "max_displacement_mm", "peak_von_mises_MPa",
        "peak_at", "safety_factor", "discretisation_error", "singularities", "assumptions", "mesh", "units"]


def summ_volume(s, p) -> float:
    return float((s.head_summary(p) or {}).get("volume_mm3") or 0)


def sample(m: dict, pts, normals):
    """The map's colour at each point: of the 8 nearest map vertices, the one whose normal agrees best (a vertex on an
    edge belongs to each face it bounds, with that face's normal and colour)."""
    import base64

    import numpy as np
    from scipy.spatial import cKDTree
    P = np.frombuffer(base64.b64decode(m["positions"]), "<f4").reshape(-1, 3)
    N = np.frombuffer(base64.b64decode(m["normals"]), "<f4").reshape(-1, 3)
    C = np.frombuffer(base64.b64decode(m["colors"]), "u1").reshape(-1, 4)[:, :3]
    d, i = cKDTree(P).query(pts, k=8)
    agree = np.einsum("nkj,nj->nk", N[i], normals) - d * 0.05
    best = i[np.arange(len(i)), np.argmax(agree, axis=1)]
    return C[best].astype("u1")


def wait_job(s, jid, limit=900):
    t0 = time.time()
    while jid in s.jobs and s.jobs[jid]["state"] == "running" and time.time() - t0 < limit:
        time.sleep(0.5)
    return s.jobs[jid] if jid in s.jobs else None


def main() -> int:
    from form import config, massprops, materials, studies
    from form.fea import study as study_mod, tools as fea_tools
    from form.studio import Studio

    s = Studio(config.load())
    found = [x["id"] for x in s.list() if x.get("name") == NAME]
    if found:
        pid = found[0]
    else:
        src = (ROOT / "site" / "tools" / "mount_design.py").read_text(encoding="utf-8")
        pid = s.create_design(NAME, src, BRIEF, None, "python", None, "model", "cnc", False, None)["id"]
    materials.set_appearance(s, pid, "", "keep", "AL-6061", by="person")
    s.run_sync(pid)
    p = s.load(pid)
    rev = s.rev(p)
    st = s.state(pid)
    recipe = s.recipe(p)
    summ = s.head_summary(p) or {}

    from form import knowledge
    if not knowledge.read(s, pid)["notes"]:
        by = "site exporter"
        knowledge.add(s, pid, "Machined from 6061-T6", "decision", source={"type": "document", "quote": BRIEF}, by=by)
        knowledge.add(s, pid, "Pilot bore Ø22 and Ø3.4 screws on a 31 mm square, for a NEMA 17 motor", "decision",
                      source={"type": "standard", "ref": "NEMA ICS 16, frame 17"}, by=by)
        knowledge.add(s, pid, "Walls 6 mm", "note", by=by)
        knowledge.add(s, pid, "Which side does the belt leave from?", "question", by=by)
    made = {d["template"] for d in knowledge.read(s, pid)["docs"]}
    for tpl in ("requirements", "prd", "fmea", "review"):
        if tpl not in made:
            knowledge.make_doc(s, pid, tpl, by="site exporter")
    ov = knowledge.overview(s, pid)
    know = {"description": ov["description"],
            "decisions": [{"text": n["text"], "evidence": n["evidence"], "source": (n.get("source") or {}).get("ref") or (n.get("source") or {}).get("type"),
                           "by": n.get("by")} for n in ov["decisions"] if n.get("by") != "Form Studio"],
            "notes": [{"text": n["text"], "evidence": n["evidence"], "by": n.get("by")} for n in ov["notes"] if n["kind"] == "note"],
            "open": [{"text": q["text"], "evidence": q.get("evidence")} for q in ov["open_questions"]],
            "docs": [{"title": d["title"], "template": d["template"], "coverage": {k: v for k, v in (d.get("coverage") or {}).items() if k != "items"} or None}
                     for d in ov["docs"]]}
    from form import analysis
    maps = {m: analysis.run_map(s, p, m) for m in ("draft", "curvature", "zebra")}
    pv = s.preview(p, {"h": 68.0})
    drag = {"param": "h", "label": "Height", "feature": "upright", "from": 62.0, "to": 68.0,
            "volume_cm3": round(pv["volume_mm3"] / 1000, 2), "dvol_cm3": round((pv["volume_mm3"] - (summ_volume(s, p))) / 1000, 2),
            "bbox": pv["bbox"], "evidence": "computed (a preview built in the kernel; nothing saved)"}
    mass = massprops.compute(s, p)
    mass_head = massprops.headline(mass)

    # the strength study, defined once and solved for this revision
    have = [d for d in study_mod.listing(s, p) if (d.get("study") or d).get("name") == STUDY["name"]] if hasattr(study_mod, "listing") else []
    sid = ((have[0].get("study") or have[0]).get("id")) if have else ""
    r = fea_tools.study_call(s, pid, None if sid else STUDY, sid, True, False, False, "person")
    sid = r["study"]["id"]
    if r.get("job"):
        wait_job(s, r["job"])
    res = fea_tools.read_call(s, pid, sid, 5, field=True, full=False)
    if (res.get("state") or {}).get("state") != "current":
        print("strength study is not current:", json.dumps(res.get("state"))[:400], file=sys.stderr)
        return 1

    # more Bench entries the engine runs on its own: manufacturability, wall thickness, the drawing, PMI, parts list,
    # the four-view sheet, the measurement plan, CNC toolpaths and cost. One that cannot run here stays "not run".
    for eid in RUN:
        try:
            j = studies.start(s, pid, eid)
            if isinstance(j.get("job"), str):
                wait_job(s, j["job"], 900)
        except Exception as e:                               # noqa: BLE001 - leave it out, say why
            print(eid, ":", str(e)[:200], file=sys.stderr)

    p = s.load(pid)
    bench = studies.listing(s, p, None)["entries"]
    values = rev.get("values") or {}
    params = {pp.key: pp for pp in recipe.params}

    def val(key, fmt="{:g}"):
        return fmt.format(values.get(key, params[key].default))

    shown = {"base": f"{val('w')} × {val('d')} × {val('t')}", "upright": f"{val('h')} tall", "gussets": val("g"),
             "bore": f"Ø{val('bore')}", "screws": f"Ø{val('screw')}", "slots": f"{val('slot_w')} × {val('slot_l')}",
             "fillet": f"r {val('r')}"}
    feats = [{"id": f.id, "label": f.label, "value": shown.get(f.id, "")} for f in recipe.features]
    checks = (st.get("checks") or {})
    fld = res.get("field") or {}
    result = res.get("result") or {}

    field = None
    if fld:
        import base64

        import numpy as np
        dec = lambda b, t: np.frombuffer(base64.b64decode(b), dtype=t)
        pos = dec(fld["positions"], "<f4").reshape(-1, 3)
        tri = dec(fld["indices"], "<u4").reshape(-1, 3)
        vm = dec(fld["fields"]["von_mises"]["data"], "<f4")
        sing = dec(fld["fields"]["singular"]["data"], "u1")
        top = float(vm.max())
        assert len(pos) < 65536
        face = dec(fld["face"], "<u4")
        corner = (pos[tri] * 0.8 + pos[tri].mean(axis=1, keepdims=True) * 0.2).reshape(-1, 3)
        tn = np.cross(pos[tri[:, 1]] - pos[tri[:, 0]], pos[tri[:, 2]] - pos[tri[:, 0]])
        tn = np.repeat(tn / np.maximum(np.linalg.norm(tn, axis=1, keepdims=True), 1e-12), 3, axis=0)
        cols = [sample(maps[m], corner, tn) for m in ("draft", "curvature")]
        parts = [np.round(pos * 100).astype("<i2"), tri.astype("<u2"), face.astype("<u2"),
                 np.round(vm / top * 65535).astype("<u2"), sing.astype("u1")] + cols
        BIN.write_bytes(b"".join(a.tobytes() for a in parts))
        field = {"file": BIN.name, "vertices": int(len(pos)), "triangles": int(len(tri)), "vm_max_MPa": top,
                 "layout": ["pos int16 x3 (0.01 mm)", "tri uint16 x3", "face uint16", "vm uint16 (of vm_max_MPa)",
                            "singular uint8", "draft rgb uint8 x3 per corner", "curvature rgb uint8 x3 per corner"],
                 "evidence": fld.get("evidence"), "frame": fld.get("frame"), "rev": fld.get("rev")}
    out = {
        "generated": "site/tools/export_mount.py",
        "design": {"name": NAME, "project": pid, "rev": p["head"], "purpose": "model", "process": "cnc",
                   "features": feats, "bbox": summ.get("bbox"), "volume_cm3": round(summ.get("volume_mm3", 0) / 1000, 2),
                   "checks": [{k: c.get(k) for k in ("id", "label", "status", "value", "evidence")} for c in checks.get("checks", [])],
                   "rollup": checks.get("rollup", {})},
        "mass": {"headline": mass_head, "evidence": mass.get("evidence"), "materials": list((mass.get("materials") or {}).keys()),
                 "mass_g": (mass.get("total") or {}).get("mass_g", mass.get("mass_g"))},
        "strength": {"definition": STUDY, "state": (res.get("state") or {}).get("state"), "rev": result.get("rev"),
                     "result": {k: result.get(k) for k in KEEP if k in result and k != "mesh"} | {"elements": (result.get("mesh") or {}).get("tets")}},
        "field": field,
        # the entries that apply to this design (a "does not apply" row says nothing about it)
        "maps": {m: {**{k: maps[m].get(k) for k in ("label", "evidence", "stats", "verdict", "draft", "zebra", "variant", "rev")}, "legend": {k: v for k, v in (maps[m].get("legend") or {}).items() if k != "what"}}
                 for m in maps},
        "drag": drag,
        "knowledge": know,
        "bench": [{k: e.get(k) for k in ("id", "label", "chapter", "state", "row", "evidence", "rev")} for e in bench if e.get("state") != "n/a"],
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), default=str), encoding="utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
