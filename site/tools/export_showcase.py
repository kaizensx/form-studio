"""Export a showcase design for the home page, from Form Studio's own engine. Nothing the page shows is typed by hand.

    FORM_DATA=.dev/web/showcase FORM_CONFIG=/nonexistent PYTHONPATH=. .venv/bin/python site/tools/export_showcase.py \\
        pan-tilt-head showcase/pan-tilt-head/design.py [--drawing] [--variants span=110,132,155,178,200] [--tol 0.03]

The design is created (or reused) in the scratch data folder FORM_DATA, built by the kernel, and written to
site/assets/showcase/<slug>.json and <slug>.glb in the shape site/assets/showcase/README.md describes:

- the GLB holds one mesh per (part, feature): the faces that feature made on that part, in the assembled pose (each
  part's placement applied), and with --edges each part's B-rep edges as lines;
- the JSON holds the parts with the engine's explode vectors and joints, every feature in build order with its
  parameters at that revision, the declared parameters, the build log, the checks of the head revision and the size
  of each exported file.

--drawing also writes the engine's drawing of the design (<slug>-drawing.svg / .json, via drawing_svg.py).
--variants KEY=a,b,c commits each value as a revision, builds it, and writes <slug>-variants.json / .glb: the parts
whose geometry the parameter changes, per value, and what the engine measured at each (volume, size).
Labels for the hero (which features, and how their parameters read) are LABELS below, by feature id; a feature the
design does not have is skipped.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_more import neutral  # noqa: E402
from export_site_data import GLB, weld  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "site" / "assets" / "showcase"

# the hero's labels: feature id -> how its parameters read ({key} is the value at the revision, as the engine has it)
LABELS = {
    "planetary-gearbox": {
        "cover": "{cover_t} thick",
        "ring1": "module {m1}, Ø{hd}",
        "input_shaft": "sun {zs1} teeth",
        "planets1": "3 × {zp1} teeth, {t1} wide",
        "ring2": "module {m2}",
        "planets2": "3 × {zp2} teeth, {t2} wide",
        "flange": "Ø{flange_d} × {flange_t}",
        "flange_holes": "4 × Ø{flange_hole} on Ø{flange_pcd}",
        "output_shaft": "Ø{shaft_d}, {shaft_out} out",
        "keyway": "{key_b} × {key_t1} deep",
    },
    "precision-vise": {
        "body": "jaw {jaw_w} wide",
        "moving_jaw": "opening {opening}",
        "tslot": "neck {slot_w}, undercut {under_w}",
        "end_block": "{end_t} thick",
    },
    "pan-tilt-head": {
        "base": "Ø{base_d}, wall {wall}",
        "column": "Ø{boss_d}, bore Ø{cav_d}",
        "cover": "{cover_t} thick",
        "yoke": "{span} inside, plate {plate_t}",
        "arms": "{arm_t} thick, axis {axis_h} up",
        "arm_ribs": "{rib_h} deep",
        "arm_channels": "{chan_w} wide",
        "cradle": "drop {drop}, depth {cradle_d}",
        "edges": "{edge}",
    },
}


# the engine draws one solid; for an assembly, the drawing is of one of its parts, built by the same source with
# every other part left out of the result (same features, same parameters)
PART_ONLY = '''

class Design(_Showcase):
    """One part of the design on its own, for its drawing: the same features and parameters, every other part left
    out of the result."""
    title = "{title}"
    KEEP = "{part}"
    BASE_SOLIDS = _Showcase.solids
    solids = 1

    def build(self, v):
        from form.craft.assemble import named_parts
        from form.recipes.base import Stage
        out = []
        type(self).solids = self.BASE_SOLIDS      # the whole design is built as it is; only the result keeps one part
        try:
            stages = super().build(v)
        finally:
            type(self).solids = 1
        for st in stages:
            try:
                named = named_parts(st.shape)
            except Exception:
                named = {{}}
            if self.KEEP in named:
                out.append(Stage(st.feature, named[self.KEEP]))
        return out

    def assembly(self, v):
        return None

del _Showcase
'''


def f32(b64: str) -> np.ndarray:
    return np.frombuffer(base64.b64decode(b64), "<f4").astype(np.float64).reshape(-1, 3)


def u32(b64: str) -> np.ndarray:
    return np.frombuffer(base64.b64decode(b64), "<u4").astype(np.int64).reshape(-1, 3)


def num(x):
    x = float(x)
    return int(x) if x == int(x) else round(x, 3)


def place(P: np.ndarray, m) -> np.ndarray:
    M = np.asarray(m, float)
    return P @ M[:, :3].T + M[:, 3]


def project(s, slug: str, design: Path):
    found = [x["id"] for x in s.list() if x.get("name") == slug]
    if found:
        return s.load(found[0])
    return s.load(s.create_design(slug, design.read_text(encoding="utf-8"), purpose="model")["id"])


def export_mesh(v: dict, out: Path, extras: dict, edges: bool) -> dict:
    asm = v.get("assembly") or {}
    placement = {pt["id"]: pt["placement"]["m"] for pt in asm.get("parts", [])}
    groups: dict = {}
    for m in v["mesh"]:
        key = (m.get("part") or "", m["feature"])
        P = place(f32(m["positions"]), placement[key[0]]) if key[0] in placement else f32(m["positions"])
        g = groups.setdefault(key, [[], [], 0])
        g[0].append(P); g[1].append(u32(m["indices"]) + g[2]); g[2] += len(P)
    allP = np.concatenate([np.concatenate(g[0]) for g in groups.values()])
    lo, hi = allP.min(0) - 1, allP.max(0) + 1
    glb, nodes = GLB(), {}
    for (part, feat), (Ps, Ts, _n) in groups.items():
        P, T = weld(np.concatenate(Ps), np.concatenate(Ts))
        name = f"{part}/{feat}"
        # each mesh quantised over its own box (finer than the design's box, and a translated copy of a shape, a keycap
        # or a switch, comes out byte for byte the same, so the GLB stores it once: export_site_data.GLB.add)
        plo = P.min(0)
        glb.add(name, P, T, plo, np.maximum(P.max(0) - plo, 1e-3), {"part": part, "feature": feat})
        nodes.setdefault(feat, []).append(name)
    if edges and not asm.get("parts") and v.get("edges"):        # one solid: the design's own B-rep edges
        glb.add("/#edges", f32(v["edges"]), None, lo, hi - lo, {"part": "", "edges": True}, lines=True)
    if edges:
        for pt in asm.get("parts", []):
            if pt.get("edges"):
                E = place(f32(pt["edges"]), pt["placement"]["m"])
                glb.add(f"{pt['id']}/#edges", E, None, lo, hi - lo, {"part": pt["id"], "edges": True}, lines=True)
    n = glb.write(out, extras)
    return {"nodes": nodes, "bytes": n, "bbox": [lo.round(2).tolist(), hi.round(2).tolist()]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("design", type=Path)
    ap.add_argument("--drawing", default="", help="draw this part on its own (the engine draws one solid)")
    ap.add_argument("--edges", action="store_true")
    ap.add_argument("--variants", default="")
    ap.add_argument("--tol", type=float, default=0.03)
    ap.add_argument("--provisional", action="store_true", help="the design is still being written: the page says so")
    ap.add_argument("--run", action="store_true", help="run the pipeline (exports, checks) and record its results")
    a = ap.parse_args()
    from form import config
    from form.studio import Studio

    OUT.mkdir(parents=True, exist_ok=True)
    s = Studio(config.load())
    try:
        p = project(s, a.slug, a.design)
        rev = s.rev(p, 1)
        rec = s.recipe(p, 1)
        vals = rev["values"]
        v = s.view(p, 1, tol=a.tol)
        asm = v.get("assembly") or {}
        meta = export_mesh(v, OUT / f"{a.slug}.glb", {"project": p["id"], "rev": 1}, a.edges)

        declared = {q.key for q in type(rec).params} if hasattr(type(rec), "params") else set()
        params = [{"key": q.key, "label": q.label, "value": num(vals[q.key]), "unit": q.unit, "min": num(q.min),
                   "max": num(q.max), "group": q.group, "feature": q.feature,
                   "source": (rev["provenance"].get(q.key) or {}).get("source", "assumed")
                   if isinstance(rev["provenance"].get(q.key), dict) else rev["provenance"].get(q.key) or "assumed"}
                  for q in rec.params if not q.doc.startswith("Lifted from the code:")]
        unit = {q.key: q.unit for q in rec.params}
        labels = LABELS.get(a.slug, {})
        log = {b["feature"]: b for b in v.get("build_log") or []}
        feats = []
        for i, f in enumerate(rec.features):
            used = sorted(set(re.findall(r"\{(\w+)\}", labels.get(f.id, ""))))
            ok = f.id in labels and all(k in vals for k in used)
            text = labels[f.id].format(**{k: num(vals[k]) for k in used}) if ok else ""
            feats.append({"n": i + 1, "id": f.id, "label": f.label, "role": f.role,
                          "kind": "add" if f.role == "structure" else "cut", "nodes": meta["nodes"].get(f.id, []),
                          "labelled": ok, "text": text,
                          "values": [{"param": k, "value": num(vals[k]), "unit": unit.get(k, "")} for k in used],
                          "build_s": (log.get(f.id) or {}).get("s"), "dvol_mm3": (log.get(f.id) or {}).get("dvol")})
        out = {
            "schema": 1, "slug": a.slug, "name": rec.title, "summary": rec.summary, "rev": 1, "project": p["id"],
            "source": f"showcase/{a.slug}/design.py", "units": "mm", "up": [0, 0, 1], "glb": f"{a.slug}.glb",
            "kernel": v.get("kernel"), "faces": v.get("faces"), "triangles": v.get("triangles"),
            "volume_mm3": round(v["volume_mm3"], 1), "bbox": v["bbox"], "glb_bbox": meta["bbox"],
            "build_s": round(sum((b.get("s") or 0) for b in v.get("build_log") or []), 2),
            "parts": [{"id": pt["id"], "label": pt["label"], "explode": [round(x, 2) for x in pt["explode_total"]],
                       "parent": pt.get("parent") or "", "joint": pt.get("joint") or "", "attach": pt.get("attach") or "",
                       "material": pt.get("material") or "", "volume_mm3": round(pt["volume_mm3"], 1),
                       "bbox": pt["bbox"]} for pt in asm.get("parts", [])],
            "joints": asm.get("joints") or [], "couplings": asm.get("couplings") or [], "mates": asm.get("mates") or [],
            "hardware": asm.get("hardware") or [],
            "bbox_exploded": asm.get("bbox_exploded"),
            "features": feats, "params": params,
        }
        if a.provisional:
            out["provisional"] = True
        if a.drawing:
            from form import drawing
            import drawing_svg
            src = a.design.read_text(encoding="utf-8").replace("class Design(", "class _Showcase(", 1)
            src += PART_ONLY.format(part=a.drawing, title=f"{rec.title}: {a.drawing}")
            name = f"{a.slug}--{a.drawing}"
            found = [x["id"] for x in s.list() if x.get("name") == name]
            dp = s.load(found[0] if found else s.create_design(name, src, purpose="model")["id"])
            d = drawing.build(s, dp, 1, sheet="A3", formats=("svg",), prove=False)
            sheet = json.loads((Path(d["dir"]) / "sheet.json").read_text(encoding="utf-8"))
            # the key sizes: every dimension the engine placed, except those bound to numbers lifted from the code
            lifted = {q.key for q in rec.params if q.doc.startswith("Lifted from the code:")}
            # and the location chains, which crowd a page-sized sheet; the sizes themselves stay
            svg, dmeta = drawing_svg.convert(sheet, drop_params=lifted, drop_kinds={"location"}, landscape=True)
            (OUT / f"{a.slug}-drawing.svg").write_text(svg + "\n", encoding="utf-8")
            plabel = next((pt["label"] for pt in asm.get("parts", []) if pt["id"] == a.drawing), a.drawing)
            dmeta = {"schema": 1, "part": plabel, "design": rec.title, "rev": 1, "svg": f"{a.slug}-drawing.svg", **dmeta}
            (OUT / f"{a.slug}-drawing.json").write_text(neutral(json.dumps(dmeta, indent=1, ensure_ascii=False)) + "\n", encoding="utf-8")
            out["drawing"] = f"{a.slug}-drawing.json"
        if a.variants:
            # on the drawn part's own design (one solid, so each value's geometry is that part, nothing else)
            vp = dp if a.drawing else p
            vrec = s.recipe(vp, 1)
            vvals = s.rev(vp, 1)["values"]
            key, _, vs = a.variants.partition("=")
            q = next(q for q in vrec.params if q.key == key)
            rows, g, per = [], GLB(), []
            for val in [float(x) for x in vs.split(",")]:
                vp = s.load(vp["id"])
                have = [r["n"] for r in vp["revisions"] if abs(float(r["values"].get(key, -1e9)) - val) < 1e-9
                        and all(r["values"].get(k) == vvals.get(k) for k in vvals if k != key)]
                if have:
                    n = have[0]
                else:
                    s.commit(vp, {**vvals, key: val}, note=f"site variant {key}={val}", expect_head=vp["head"])
                    vp = s.load(vp["id"])
                    n = vp["head"]
                vv = s.view(vp, n, tol=a.tol)
                P = np.concatenate([f32(m["positions"]) for m in vv["mesh"]])
                offs = np.cumsum([0] + [len(f32(m["positions"])) for m in vv["mesh"]])
                T = np.concatenate([u32(m["indices"]) + o for m, o in zip(vv["mesh"], offs)])
                per.append((val, n, vv, P, T))
            lo = np.min([x[3].min(0) for x in per], axis=0) - 1
            hi = np.max([x[3].max(0) for x in per], axis=0) + 1
            for val, n, vv, P, T in per:
                P, T = weld(P, T)
                g.add(f"{num(val)}", P, T, lo, hi - lo, {"value": num(val)})
                b = np.asarray(vv["bbox"])
                rows.append({"value": num(val), "rev": n, "volume_mm3": round(vv["volume_mm3"], 1), "faces": vv.get("faces"),
                             "size": [round(float(x), 1) for x in b[1] - b[0]]})
            nb = g.write(OUT / f"{a.slug}-variants.glb", {"param": key})
            (OUT / f"{a.slug}-variants.json").write_text(json.dumps({
                "schema": 1, "slug": a.slug, "part": a.drawing or "", "param": {"key": key, "label": q.label, "unit": q.unit,
                "min": num(q.min), "max": num(q.max)}, "base": num(vvals[key]), "variants": rows,
                "glb": f"{a.slug}-variants.glb", "bytes": nb}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            out["variants"] = f"{a.slug}-variants.json"
        if a.run:
            if s.rev(s.load(p["id"]))["values"] != vals:          # the variants moved the head: put the design back
                p = s.load(p["id"])
                s.commit(p, dict(vals), note="site: back to the showcase values", expect_head=p["head"])
            s.run_sync(p["id"])
            st = s.state(p["id"])
            out["checks"] = [{"id": c.get("id"), "label": c.get("label"), "status": c.get("status"), "value": c.get("value"),
                              "detail": c.get("detail"), "evidence": c.get("evidence")}
                             for c in (st.get("checks") or {}).get("checks") or []]
            out["exports"] = st.get("exports")
        (OUT / f"{a.slug}.json").write_text(neutral(json.dumps(out, indent=1, ensure_ascii=False, default=str)) + "\n", encoding="utf-8")
        print(a.slug, "glb", meta["bytes"], "bytes;", len(out["parts"]), "parts;", len(feats), "features")
        import showcase_index                         # the page's list of designs: a new one joins the gallery
        showcase_index.main([])
    finally:
        if hasattr(s, "close"):
            s.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
