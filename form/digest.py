"""Compact, agent-friendly views of engine state. Shared by the MCP server and the JSON CLI."""
from __future__ import annotations

from typing import Any

from .studio import NODES


def _fmt(v: float) -> str:
    return f"{v:g}"


def check_line(c: dict) -> str:
    """One check as get_project lists it: "FAIL  Thinnest wall: 0.40 mm (min 1.20 mm)  [computed]". The limit, when
    the check has one, is said beside the value, so a failing row reads in words without its detail."""
    lim = f" ({c['limit']})" if c.get("limit") and c.get("status") in ("FAIL", "WARN") else ""
    return f"{c['status']}  {c['label']}: {c['value']}{lim}  [{c['evidence']}]"


def digest(st, pid: str, bench: str | None = None) -> dict:
    s = st.state(pid)
    p = s["project"]
    recipe = st.recipe(p)
    head = st.rev(p)
    params = {}
    for k, v in head["values"].items():
        sp = recipe.spec(k)
        src = head["provenance"].get(k, {}).get("source", "assumed")
        params[k] = f"{_fmt(v)} {sp.unit} ({src})"
    out: dict[str, Any] = {
        "project": p["id"], "name": p["name"], "head": head["n"],
        "recipe": p["recipe"] if not p["recipe"].startswith(("src:", "scad:")) else
                  ("design written in OpenSCAD" if p["recipe"].startswith("scad:") else "design written as code"),
        "brief": p["brief"]["text"],
        "parameters": params,
        "outputs": {n: s["status"][n]["state"] + (f" (last made for r{s['status'][n]['last_rev']})" if s["status"][n].get("last_rev") else "")
                    for n in NODES},
        "release_gate": {"ready": s["gate"]["ready"], "blocking": s["gate"]["reasons"],
                         "warnings_to_acknowledge": [f"{w['label']}: {w['value']}" for w in s["gate"]["warnings"]],
                         "evidence": s["gate"]["evidence_level"].replace(" · ", "; ")},
        "approval": s["approval"],
        "orientation": p["orientation"],
        "purpose": s["purpose"],
    }
    if head.get("partial"):                          # a partial build: what did not build, and why
        pa = head["partial"]
        out["partial"] = {k: pa[k] for k in ("failed", "built", "skipped", "message", "hint") if pa.get(k)}
    if s["purpose"]["purpose"] == "model":           # not for printing: say so, so an agent never asks for a printer
        del out["orientation"]
        out["purpose"]["note"] = ("A 3D model, not for 3D printing: no printer, slicer, orientation or filament applies. "
                                  "Do not ask the person about a printer. Print checks are not run.")
    if s["purpose"]["purpose"] != "print" and p.get("material"):   # a model in a material: its computed mass
        from . import materials
        try:
            m = materials.mass(p, (st.head_summary(p) or {}).get("volume_mm3"))
        except Exception:                            # noqa: BLE001 - the mass is a convenience; the record stands
            m = None
        if m:
            out["mass"] = f"{m['grams']:g} g in {m['label']}, {m['density_g_cm3']:g} g/cm³ (computed: {m['source']})"
    if getattr(recipe, "mesh", False):
        out["mesh_design"] = recipe.public().get("notes", [])
    parts = [r for r in p["brief"].get("references", []) if r.get("kind") == "part"]
    if parts:
        out["reference_parts"] = [f"{r['file']}: " + " × ".join(f"{b - a:.1f}" for a, b in zip(*r["bbox"])) + " mm (computed); "
                                  f"use self.reference({r['file']!r}) in a Python design" for r in parts]
    if s["status"]["slice"].get("unavailable"):
        out["slicer_unavailable"] = s["status"]["slice"]["unavailable"]
    if s["checks"]:
        out["checks"] = [check_line(c) for c in s["checks"]["checks"]]
    else:                                            # the full checks did not fit: the light verdict, said as such
        lv = st.light_verdict(p) if hasattr(st, "light_verdict") else None
        if lv:
            out["checks"] = [check_line(c) for c in lv["checks"]]
            out["light_verdict"] = (f"The full {lv['deferred']} did not finish; this verdict is the light check "
                                    "(per-part validity, an interference sample).")
    if s["fit"]:
        f = s["fit"]
        out["fit_model"] = {
            "interface": f["label"], "expected_gap_mm": round(f["expected_gap"], 3), "window_mm": f["window"],
            "modelled_yield": f"{f['yield'] * 100:.0f}%", "p_too_tight": f"{f['p_tight'] * 100:.0f}%",
            "p_too_loose": f"{f['p_loose'] * 100:.0f}%",
            "uncertainty_from": {k: f"{v['source']} ±{v['sigma']:.2f} mm ({v['share'] * 100:.0f}% of variance)"
                                 for k, v in f["sources"].items()},
            "note": "Statistical model, not a measurement.",
        }
    if s["actions"]:
        out["next_best_actions"] = [{"do": a["title"], "why": a["why"], "cost": a["cost"],
                                     "yield_after": f"{a['after'] * 100:.0f}%", **({"change": a["change"]} if a.get("change") else {})}
                                    for a in s["actions"][:4]]
    try:
        notes = (st.read(p, "geometry", st.keys(p)["geometry"]) or {}).get("craft_notes") or []   # cached only
    except Exception:                                # a design that does not build has no summary; checks say why
        notes = []
    if notes:
        out["craft_fallbacks"] = {"notes": notes, "why": "form.craft could not build these as asked and used the "
                                  "fallback named; the solid has what the note says. Fix them or tell the person."}
    if s["slice"]:
        sl = s["slice"]
        out["slice_simulated"] = {"time_min": round(sl["time_s"] / 60) if sl.get("time_s") is not None else None, "filament_g": sl["filament_g"], "layers": sl["layers"],
                                  "supports": sl.get("support_used"), "slicer": f"{sl.get('slicer_version')}",
                                  "presets": " / ".join(v["name"] for v in sl["presets"].values())}
    files = {}
    if s["exports"]:
        d = st.apath(p, "exports", s["status"]["exports"]["key"])
        for kind, f in s["exports"]["files"].items():
            files[kind] = str(d / f["name"])
    if s["slice"]:
        d = st.apath(p, "slice", s["status"]["slice"]["key"])
        files["gcode"] = str(d / s["slice"]["gcode"])
        if s["slice"].get("threemf"):
            files["3mf"] = str(d / s["slice"]["threemf"])
    try:                                             # the delivered copies in outputs/ (form/outputs.py), by name
        from pathlib import Path

        from . import meshio, outputs as outputs_mod
        ol = outputs_mod.listing(st, p)
        byname = {Path(r["file"]).name: r["path"] for r in ol["files"]}
        stem = f"{p['id']}_r{head['n']:02d}"
        rename = {"gcode": f"{stem}.gcode"}
        if s["slice"] and s["slice"].get("threemf"):
            rename["3mf"] = f"{stem}_sliced.3mf"
        for kind, path in list(files.items()):
            n = rename.get(kind) if kind in rename and s["slice"] else Path(path).name
            if n in byname:
                files[kind] = byname[n]
        if ol["files"]:
            out["output_files"] = {"folder": ol["folder"], "revision": ol["revision"],
                                   "files": [r["path"] for r in ol["files"]],
                                   **({"history": ol["history"]} if ol.get("history") else {}),
                                   **({"units": meshio.UNITS_NOTE} if any(str(f).endswith(".glb") for f in byname) else {}),
                                   "note": "The head revision's files only; earlier revisions' files are under history/. "
                                           "Name these paths in your reply."}
        else:
            out["output_files"] = {"folder": ol["folder"], "revision": ol["revision"], "files": [],
                                   "note": f"No files for r{head['n']:02d} yet: run_pipeline(project) writes them."}
    except Exception:                                # noqa: BLE001 - the digest is a view; the keyed paths stand
        pass
    if files:
        out["files"] = files
    try:                                             # the proof sheet of this revision, when it has been measured
        from . import contract
        sheet = contract.prove(st, p, compute=False)
        if sheet:
            out["proof"] = {"summary": contract.summary(sheet), "green": sheet["green"], "rows": contract.table(sheet),
                            "note": sheet["note"]}
        elif contract.of(p):
            out["proof"] = {"summary": "The contract has not been measured for this revision.", "green": False,
                            "rows": [], "stale": True}
    except Exception:                                # noqa: BLE001 - the digest is a view; the gate says what blocks
        pass
    cl = (s["exports"] or {}).get("closure") if s["exports"] else None
    if cl and (not cl.get("closed") or cl.get("rung") not in ("mesh", "texture")):
        out["export_mesh"] = ("closed" if cl.get("closed") else "OPEN") + f" (rung: {cl.get('rung')}" + (
            f", within {cl['deviation_mm']:g} mm of the CAD surface" if cl.get("deviation_mm") is not None else "") + ")" + (
            f": {cl['why']}" if cl.get("why") else "")
    out["recent_revisions"] = [f"r{r['n']:02d} [{r.get('origin', 'user')}] {r['note']}" for r in p["revisions"][-5:]]
    try:                                             # what is known besides the geometry (form/knowledge.py)
        from . import knowledge
        kn = knowledge.for_agent(st, pid)
        if kn:
            out["knowledge"] = kn
    except Exception:                                # noqa: BLE001 - the digest is a view
        pass
    if s["releases"]:
        out["releases"] = s["releases"]
    if s.get("recovered"):
        out["recovered"] = s["recovered"]
    if bench:
        out["bench"] = f"{bench}/#p={pid}"
    from .verdict import lead
    return lead(out)                                 # verdict and blocking first: a FAIL is the first thing read


#: what a build tool's short status keeps of the digest, as it is (everything else: verbose=True or get_project)
SHORT_KEEP = ("verdict", "blocking", "done", "open", "project", "name", "head", "partial", "proof", "craft_fallbacks", "export_mesh",
             "light_verdict",
              "fit_model", "slice_simulated", "mass", "mesh_design", "reference_parts", "slicer_unavailable",
              "recovered")


#: get_project lists this many parameters; the rest are one get_result away (a design with hundreds of parameters spent most of
#: its get_project result on the list)
PARAMS_SHOWN = 24


def compact_parameters(st, pid: str, d: dict, rest: str, limit: int = PARAMS_SHOWN) -> dict:
    """The digest with its parameters summarised when there are more than `limit`: the ones changed from their
    default or given a source (measured, specified, calibrated) first, then the rest in order up to `limit`, and
    "parameters_more" saying how many are left and the call (`rest`) that reads them all."""
    params = d.get("parameters") or {}
    if len(params) <= limit:
        return d
    p = st.load(pid)
    recipe, head = st.recipe(p), st.rev(p)

    def changed(k: str) -> bool:
        try:
            sp = recipe.spec(k)
        except KeyError:
            return True
        src = (head["provenance"].get(k) or {}).get("source", "assumed")
        return head["values"].get(k) != sp.default or src not in ("assumed", sp.provenance)
    first = [k for k in params if changed(k)]
    shown = (first + [k for k in params if k not in first])[:limit]
    out = {k: ({n: params[n] for n in shown} if k == "parameters" else v) for k, v in d.items()}
    out["parameters_more"] = {"shown": len(shown), "of": len(params), "changed_or_sourced": len(first),
                              "order": "changed from the default or given a source first, then in order",
                              "all": rest}
    return out


def short(d: dict) -> dict:
    """A build tool's default result: the verdict, what blocks, the checks that did not pass, the proof sheet and the
    design's id and head, in a few hundred bytes instead of the whole digest (P9: an agent that builds forty times
    reads forty of these). The parameters, files, revisions and next actions are one get_project away."""
    out = {k: d[k] for k in SHORT_KEEP if k in d}
    pur = d.get("purpose") or {}
    if pur.get("purpose"):
        out["purpose"] = pur["purpose"] + (": not for printing; no printer, slicer or orientation applies"
                                           if pur["purpose"] == "model" else "")
    checks = d.get("checks") or []
    passed = [c for c in checks if c.startswith("PASS")]
    if checks:
        out["checks"] = [c for c in checks if not c.startswith("PASS")] + [f"{len(passed)} of {len(checks)} passed"]
    proof = out.get("proof")
    if isinstance(proof, dict) and proof.get("green"):
        out["proof"] = {"summary": proof.get("summary"), "green": True}
    if d.get("parameters") is not None:
        out["parameters"] = len(d["parameters"])
    if (d.get("files") or {}).get("step"):
        out["step"] = d["files"]["step"]
    of = d.get("output_files") or {}
    if of.get("files"):                              # what the reply names: the head's files, where they are
        out["output_files"] = {"folder": of["folder"], "files": of["files"][:16],
                               **({"units": of["units"]} if of.get("units") else {})}
        if len(of["files"]) > 16:
            out["output_files"]["more"] = f"{len(of['files']) - 16} more in the folder"
    if d.get("next_best_actions"):
        out["next_best_action"] = d["next_best_actions"][0]
    out["more"] = "verbose=True, or get_project, for the parameters, files, revisions and next actions"
    return out


def impact_digest(imp: dict) -> dict:
    return {
        "changes": [f"{c['label']}: {_fmt(c['from'])} -> {_fmt(c['to'])} {c['unit']}" for c in imp["params"]],
        "features": [f"{f['label']} ({f['role']}): {f['change']}" for f in imp["features"]],
        "interfaces_touched": imp["interfaces_touched"],
        "derived": [f"{d['label']}: {_fmt(round(d['from'], 3))} -> {_fmt(round(d['to'], 3))} {d['unit']}" for d in imp["derived"]],
        "metrics": [f"{m['label']}: {m['from']:.2f} -> {m['to']:.2f} {m['unit']}" for m in imp["metrics"]],
        "would_invalidate": imp["invalidates"],
        "revokes_current_approval": imp["revokes_approval"],
    }


def job_digest(job: dict) -> dict:
    import time
    now = time.time()
    out = {"job": job.get("id"), "state": job["state"],
           "steps": [f"{s['label']}: {s['state']}" + (f" ({s['seconds']} s)" if s.get("seconds") is not None else "")
                     + (f" ({now - s['started']:.0f} s so far)" if s.get("state") == "running" and s.get("started")
                        and s.get("seconds") is None else "")
                     + (f" - {s['error']['message']}" if s.get("error") else "")
                     + (f" [{s['progress'].get('label')}" + (f" at {s['progress']['value']}" if s['progress'].get('value') is not None else "")
                        + f", {s['progress'].get('seconds')} s]" if s.get("progress") and s["state"] == "running" else "")
                     for s in job.get("steps", [])]}
    if job.get("error"):
        out["error"] = job["error"]
    if job.get("outputs"):                            # the head's files as this run left them (form/outputs.py)
        out["output_files"] = job["outputs"]
    for s in job.get("steps", []):                    # a step that ran out of time: the cheaper next calls
        e = s.get("error") or {}
        if e.get("kind") == "timeout":
            from . import recovery
            out["next"] = recovery.next_calls("run_pipeline", {"project": job.get("project")}, e, e.get("size"))
            if e.get("competing"):
                out["competing"] = e["competing"]
        if s.get("light_verdict"):
            out["light_verdict"] = s["light_verdict"]
    if job.get("quiet_until") and job["state"] == "running":
        left = max(0.0, float(job["quiet_until"]) - now)
        out["waiting_on"] = {"kind": "quiet", "text": f"Starts once commits stop for a moment (in {left:.0f} s, or now "
                                                       "when get_job or run_pipeline asks for it)"}
    if job.get("superseded_by"):
        out["superseded_by"] = job["superseded_by"]
    if job.get("started") and job["state"] == "running":
        out["seconds"] = round(now - float(job["started"]), 1)
    return out
