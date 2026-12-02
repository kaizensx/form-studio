"""The engineered showcase designs (showcase/<name>/design.py), built and exported by Form Studio's own engine.

    FORM_DATA=.dev/showcase-data .venv/bin/python scripts/media/showcase/engineered.py build <name>
    FORM_DATA=.dev/showcase-data .venv/bin/python scripts/media/showcase/engineered.py export <name>
    .venv/bin/python scripts/media/showcase/engineered.py summary <name>     # the README's tables, from the exports

build: over real MCP stdio, the staged workflow an agent follows: design_brief (showcase/<name>/brief.json) and
plan_design (plan.json), create_design with the skeleton feature only, then one edit_design per feature in build order,
then the derived values, appearance and assembly, then run_pipeline and critique. State goes to
.dev/showcase-data/<name>.state.json, so an interrupted build continues where it stopped.

export: writes into showcase/<name>/ what the engine built and measured:
    <name>.step                    the head revision (the engine's STEP export)
    parts/<part>.stl, .glb         each part, placed as assembled (mm)
    features.glb                   one mesh per feature and part (the faces that feature made), placed as assembled
    explode.json                   per part: the declared offset (relative to its parent) and the resolved offset
    features.json                  the feature tree in build order and every parameter with its value and provenance
    proof.json                     the proof sheet rows (requirement, measured, tolerance, evidence, status)
    checks.json                    every check row of the head revision, as the engine wrote it
    drawing.svg, drawing.png       with DRAWING=1 only: the engine's A3 drawing (see the note in export())
    assembled.png, exploded.png, iso.png    the engine's renders

Every number in these files is what the engine returned; nothing is typed by hand.
"""
from __future__ import annotations

import ast
import asyncio
import base64
import json
import os
import shutil
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SHOW = ROOT / "showcase"
DATA = Path(os.environ.get("FORM_DATA") or ROOT / ".dev" / "showcase-data")
LATE = ("derived", "appearance", "assembly")


# ---- build: the staged workflow over MCP ----------------------------------------------------------------------------
def split(src: str):
    """(skeleton source, [(feature id, method source)], [late def names]): the skeleton keeps the first feature only
    and leaves out derived(), appearance() and assembly(), which name parts the later features make."""
    tree = ast.parse(src)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Design")
    lines = src.splitlines()
    feats, late = [], []
    for n in cls.body:
        if not isinstance(n, ast.FunctionDef):
            continue
        a = n.decorator_list[0].lineno if n.decorator_list else n.lineno
        code = "\n".join(ln[4:] if ln.startswith("    ") else ln for ln in lines[a - 1:n.end_lineno])
        if any(isinstance(d, ast.Call) and getattr(d.func, "id", "") == "feature" for d in n.decorator_list):
            feats.append((n.name, a, n.end_lineno, code))
        elif n.name in LATE:
            late.append((n.name, a, n.end_lineno, code))
    drop = set()
    for _n, a, b, _c in feats[1:] + late:
        k = a - 1
        while k - 1 >= 0 and (not lines[k - 1].strip() or lines[k - 1].strip().startswith("# ----")):
            k -= 1
        drop.update(range(k, b))
    return "\n".join(ln for i, ln in enumerate(lines) if i not in drop) + "\n", feats, [n for n, *_ in late]


def _body(r):
    sc = r.structured_content
    if isinstance(sc, dict) and set(sc) == {"result"}:
        sc = sc["result"]
    if sc is None:
        t = [x.text for x in r.content if getattr(x, "type", "") == "text"]
        try:
            return json.loads(t[0])
        except (ValueError, IndexError):
            return t
    return sc


class Session:
    def __init__(self, c):
        self.c = c

    async def __call__(self, tool, args, images=None):
        r = await self.c.call_tool(tool, args)
        if r.is_error:
            t = [x.text for x in r.content if getattr(x, "type", "") == "text"]
            raise RuntimeError(f"{tool}: {t[0] if t else r}"[:4000])
        if images is not None:
            images += [base64.b64decode(x.data) for x in r.content if getattr(x, "type", "") == "image"]
        return _body(r)


async def _session(fn):
    from mcp import Client, StdioServerParameters
    env = {**os.environ, "FORM_DATA": str(DATA), "PYTHONPATH": str(ROOT)}
    env.pop("FORM_WINDOW_SHOW", None)                    # nothing is ever shown on screen
    params = StdioServerParameters(command=sys.executable, args=["-m", "form.mcp_server", "--no-bench"], env=env,
                                   cwd=str(ROOT))
    async with Client(params) as c:
        return await fn(Session(c))


async def build(name: str) -> None:
    d = SHOW / name
    src = (d / "design.py").read_text(encoding="utf-8")
    brief = json.loads((d / "brief.json").read_text(encoding="utf-8"))
    plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    stf = DATA / f"{name}.state.json"
    DATA.mkdir(parents=True, exist_ok=True)
    state = json.loads(stf.read_text(encoding="utf-8")) if stf.exists() else {}
    skel, feats, _late = split(src)

    def save():
        stf.write_text(json.dumps(state, indent=1, default=str), encoding="utf-8")

    async def go(call):
        if "brief" not in state:
            b = await call("design_brief", brief)
            state["brief"] = b["brief"]
            await call("plan_design", {"brief": b["brief"], **plan})
            save()
        if "project" not in state:
            r = await call("create_design", {"name": brief["name"], "source": skel, "plan": state["brief"],
                                             "purpose": "model", "process": "cnc", "run": False, "refine": "off",
                                             "partial": False})
            state.update(project=r["project"], head=r["head"], done=[feats[0][0]])
            print("created", r["project"], flush=True)
            save()
        pid, prev = state["project"], state["done"][-1]
        for fid, _a, _b, code in feats[1:]:
            if fid in state["done"]:
                prev = fid
                continue
            r = await call("edit_design", {"project": pid, "expect_head": state["head"], "look": False, "run": False,
                                           "ops": [{"op": "insert", "feature": fid, "code": code, "after": prev}]})
            state["head"], prev = r["head"], fid
            state["done"].append(fid)
            print(f"+ {fid}: r{r['head']}", [(x.get("feature"), x.get("status")) for x in r.get("changed", [])], flush=True)
            save()
        if not state.get("late"):
            r = await call("update_design", {"project": pid, "expect_head": state["head"], "source": src, "run": False,
                                             "note": "Derived values, appearance and assembly"})
            state.update(head=r["head"], late=True)
            save()
        job = await call("run_pipeline", {"project": pid, "wait_s": 300})
        while isinstance(job, dict) and job.get("next"):
            jid = job["next"].split("job='")[1].split("'")[0]
            job = await call("get_job", {"project": pid, "job": jid, "wait_s": 300})
            if job.get("state") != "running":
                break
        print("pipeline", job.get("state") if isinstance(job, dict) else job, flush=True)
    await _session(go)


# ---- export: what the engine built, measured and drew -------------------------------------------------------------
def _glb(meshes: list, path: Path) -> int:
    """meshes: [(name, P float32 (n, 3) mm, T uint32 (m, 3), extras)] -> a binary glTF, positions in metres."""
    import numpy as np
    binb = bytearray()
    views, accs, ms, nodes = [], [], [], []
    for name, P, T, extras in meshes:
        P = np.asarray(P, "<f4") / 1000.0
        T = np.asarray(T, "<u4")
        for data, target in ((P.tobytes(), 34962), (T.tobytes(), 34963)):
            while len(binb) % 4:
                binb += b"\0"
            views.append({"buffer": 0, "byteOffset": len(binb), "byteLength": len(data), "target": target})
            binb += data
        accs.append({"bufferView": len(views) - 2, "componentType": 5126, "count": len(P), "type": "VEC3",
                     "min": P.min(axis=0).tolist(), "max": P.max(axis=0).tolist()})
        accs.append({"bufferView": len(views) - 1, "componentType": 5125, "count": int(T.size), "type": "SCALAR"})
        ms.append({"name": name, "primitives": [{"attributes": {"POSITION": len(accs) - 2}, "indices": len(accs) - 1}]})
        nodes.append({"name": name, "mesh": len(ms) - 1, "extras": extras})
    doc = {"asset": {"version": "2.0", "generator": "Form Studio scripts/media/showcase/engineered.py"},
           "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": ms,
           "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(binb)}]}
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    bn = bytes(binb) + b"\0" * (-len(binb) % 4)
    out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bn))
    out += struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(bn), 0x004E4942) + bn
    path.write_bytes(out)
    return len(out)


def _stl(P, T, path: Path) -> None:
    import numpy as np
    tri = np.asarray(P, "<f4")[np.asarray(T)]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    L = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.where(L > 0, n / np.where(L > 0, L, 1), 0).astype("<f4")
    rec = np.zeros(len(tri), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n, tri
    path.write_bytes(b"Form Studio part".ljust(80, b" ") + struct.pack("<I", len(tri)) + rec.tobytes())


def export_local(name: str, pid: str) -> dict:
    """The meshes, explode vectors and the feature table, read from the studio (the same engine the MCP server runs)."""
    import numpy as np

    from form import assembly as A
    from form import config
    from form.studio import Studio
    d = SHOW / name
    s = Studio(config.load())
    p = s.load(pid)
    v = s.view(p)
    recipe = s.recipe(p)
    rev = s.rev(p)
    model = s.model(p) if hasattr(s, "model") else None
    spec = recipe.assembly(rev["values"])
    feats = {f.id: {"label": f.label, "role": f.role} for f in recipe.features}
    by_part: dict = {}
    by_feat: dict = {}
    for m in v["mesh"]:
        P = np.frombuffer(base64.b64decode(m["positions"]), "<f4").reshape(-1, 3)
        T = np.frombuffer(base64.b64decode(m["indices"]), "<u4").reshape(-1, 3)
        part = m.get("part") or ""
        for key, store in ((part, by_part), ((m["feature"], part), by_feat)):
            g = store.setdefault(key, [[], [], 0])
            g[0].append(P)
            g[1].append(T + g[2])
            g[2] += len(P)
    ids = [x.id for x in spec.parts]

    def placed(part, P):
        if part not in ids:
            return P
        M = np.asarray(spec.world(part, {}))
        return P @ M[:3, :3].T + M[:3, 3]
    out = d / "parts"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    labels = {x.id: x.label for x in spec.parts}
    parts_rows = []
    for part, (Ps, Ts, _n) in by_part.items():
        P, T = placed(part, np.concatenate(Ps)), np.concatenate(Ts)
        _stl(P, T, out / f"{part}.stl")
        _glb([(part, P, T, {"label": labels.get(part, part)})], out / f"{part}.glb")
        parts_rows.append({"id": part, "label": labels.get(part, part), "triangles": int(len(T))})
    meshes = []
    for (fid, part), (Ps, Ts, _n) in by_feat.items():
        P, T = placed(part, np.concatenate(Ps)), np.concatenate(Ts)
        meshes.append((f"{fid}:{part}", P, T, {"feature": fid, "label": feats.get(fid, {}).get("label", fid),
                                                "role": feats.get(fid, {}).get("role", ""), "part": part}))
    _glb(meshes, d / "features.glb")
    ex = [{"part": x.id, "label": x.label, "parent": (spec.link(x.id)[0] if hasattr(spec, "link") else ""),
           "explode_declared_mm": list(x.explode), "explode_resolved_mm": [round(c, 4) for c in spec.explode_total(x.id)],
           "note": x.note} for x in spec.parts]
    (d / "explode.json").write_text(json.dumps({"frame": "assembled, mm", "parts": ex,
                                                "joints": [{"id": j.id, "label": j.label, "part": j.part, "kind": j.kind,
                                                            "axis": list(j.axis), "origin": list(j.origin),
                                                            "range": list(j.range), "parent": j.parent}
                                                           for j in spec.joints],
                                                "couplings": [{"driver": c.driver, "follower": c.follower,
                                                               "ratio": c.ratio, "kind": c.kind, "label": c.label}
                                                              for c in spec.couplings]}, indent=1), encoding="utf-8")
    del model
    derived = [{k: r.get(k) for k in ("key", "label", "value", "unit", "formula", "feature")}
               for r in recipe.derived(rev["values"])]
    hardware = [{"name": h.name, "size": h.size, "qty": h.qty, "source": h.source, "after": h.after}
                for h in spec.hardware]
    return {"parts": parts_rows, "feature_meshes": len(meshes), "derived": derived, "hardware": hardware,
            "values": rev["values"]}


async def export(name: str) -> None:
    d = SHOW / name
    state = json.loads((DATA / f"{name}.state.json").read_text(encoding="utf-8"))
    pid = state["project"]

    async def go(call):
        g = await call("get_project", {"project": pid})
        src = await call("get_design_source", {"project": pid})
        for view, fname in (("assembled", "assembled.png"), ("exploded", "exploded.png"), ("iso", "iso.png")):
            imgs: list = []
            await call("render", {"project": pid, "view": view}, imgs)
            (d / fname).write_bytes(imgs[0])
        dr = (await call("drawing", {"project": pid, "sheet": "A3", "projection": "first", "prove": False})
              if os.environ.get("DRAWING") == "1" else None)
        return g, src, dr
    g, src, dr = await _session(go)
    files = g.get("files") or {}
    if files.get("step"):
        shutil.copyfile(files["step"], d / f"{name}.step")
    svg = (dr.get("paths") or {}).get("svg") if isinstance(dr, dict) else None
    # The drawing is kept only with DRAWING=1: on these assemblies the engine places every lifted size parameter as a
    # dimension, no scale fits the A3 sheet and the views come out at 1:100 as points (a drawing defect to fix in
    # form/drawing, not something to publish).
    if svg and os.environ.get("DRAWING") == "1":
        shutil.copyfile(svg, d / "drawing.svg")
        png = (dr.get("paths") or {}).get("png")
        if png:
            shutil.copyfile(png, d / "drawing.png")
    (d / "proof.json").write_text(json.dumps(g.get("proof"), indent=1, default=str), encoding="utf-8")
    import glob
    ck = sorted(glob.glob(str(DATA / pid / "artifacts" / "checks" / "*.json")), key=os.path.getmtime)
    if ck:
        rows = json.loads(Path(ck[-1]).read_text(encoding="utf-8"))
        (d / "checks.json").write_text(json.dumps({"rev": rows.get("rev"), "checks": rows.get("checks")}, indent=1,
                                                  default=str), encoding="utf-8")
    loc = export_local(name, pid)
    feats = {"project": pid, "head": g.get("head"), "parameters": g.get("parameters"), "values": loc["values"],
             "tree": src.get("tree") if isinstance(src, dict) else None, "parts": loc["parts"],
             "derived": loc["derived"], "hardware": loc["hardware"],
             "drawing_report": (dr.get("report") if isinstance(dr, dict) else None)}
    if isinstance(src, dict) and src.get("source"):
        (d / "design.py").write_text(src["source"], encoding="utf-8")       # the engine's canonical source
    (d / "features.json").write_text(json.dumps(feats, indent=1, default=str), encoding="utf-8")
    print(name, "exported:", loc, "drawing", bool(svg), flush=True)


def summary(name: str) -> str:
    """Markdown tables for showcase/README.md, read from the exported files (nothing typed by hand)."""
    d = SHOW / name
    proof = json.loads((d / "proof.json").read_text(encoding="utf-8"))
    checks = json.loads((d / "checks.json").read_text(encoding="utf-8"))["checks"]
    feats = json.loads((d / "features.json").read_text(encoding="utf-8"))
    out = ["| Requirement | Measured | Tolerance | Evidence | Status |", "|---|---|---|---|---|"]
    out += [f"| {r['requirement']} | {r['measured']} | {r.get('tolerance', '')} | {r.get('evidence', '')} | {r['status']} |"
            for r in proof["rows"]]
    out += ["", f"Proof sheet: {proof['summary']}", "", "| Check | Value | Status |", "|---|---|---|"]
    fits = [c for c in checks if str(c.get("id", "")).startswith("asm_fit_")]
    out += [f"| {c['label']} | {c.get('value', '')} | {c['status']} |" for c in checks
            if not (len(fits) > 12 and c in fits)]
    if len(fits) > 12:                                   # a keyboard's 200-odd mates, as one row
        st = sorted({c["status"] for c in fits})
        out.append(f"| Joined pairs (mates), each measured at rest | {len(fits)} rows | {', '.join(st)} |")
    out += ["", "| Derived value | Value | Formula |", "|---|---|---|"]
    for r in feats.get("derived") or []:
        val = r["value"]
        val = f"{val:.4g}" if isinstance(val, float) else val
        out.append(f"| {r['label']} | {val} {r.get('unit') or ''} | {r.get('formula', '')} |")
    return "\n".join(out)


def main(argv=None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    if len(a) != 2 or a[0] not in ("build", "export", "summary"):
        print(__doc__)
        return 2
    if a[0] == "summary":
        print(summary(a[1]))
        return 0
    t = time.time()
    asyncio.run(build(a[1]) if a[0] == "build" else export(a[1]))
    print(f"{a[0]} {a[1]}: {time.time() - t:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
