"""The MCP tools of the strength studies: strength_study (define and run) and get_strength_study (read, wait, cancel).

Registered by form/mcp_server.py with register_tools(...). The same calls serve `form strength` (form/fea/cli.py).
"""
from __future__ import annotations

import time

from mcp.server.mcpserver import Context

from . import study as study_mod


def digest(r: dict, full: bool = False) -> dict:
    """What an agent reads of a stored result: the verdict, how it is known and what limits it. full adds the
    convergence levels and the whole record."""
    if r is None:
        return None
    if full:
        return r
    keep = ("id", "name", "kind", "rev", "headline", "evidence", "how_known", "converged", "not_converged_because",
            "stopped_because", "stale", "model", "assumptions", "bonding", "frame", "seconds",
            "max_displacement_mm", "max_displacement_at", "peak_von_mises_MPa", "peak_at", "safety_factor",
            "peak_max_principal_MPa", "peak_max_principal_at", "criterion", "load_cases", "governing_case",
            "max_displacement_case", "reactions",
            "safety_factor_withheld", "discretisation_error", "singularities", "equilibrium", "loads", "hand_estimate", "cross_check",
            "frequencies_Hz", "modes", "free_body", "mass_g", "load_factor", "load_factor_extrapolated", "load_factors",
            "thermal", "t_max_C", "t_min_C", "t_max_at", "t_min_at", "heat_through_W", "conditions", "heat_balance",
            "meaning", "mesh", "materials", "layers", "material_notes", "units", "faces", "versions")
    out = {k: r[k] for k in keep if k in r}
    conv = r.get("convergence") or {}
    out["convergence"] = {"method": conv.get("method"), "tolerance": conv.get("tolerance"),
                          "levels": [{k: lv.get(k) for k in ("level", "unknowns", "h_mean_mm", "max_displacement_mm",
                                                               "peak_von_mises_MPa", "strain_energy_mJ", "error_indicator",
                                                               "frequencies_Hz", "load_factors", "t_max_C", "t_min_C",
                                                               "heat_through_W", "seconds") if k in lv}
                                     for lv in conv.get("levels") or []]}
    return out


def body_of(fixtures=None, loads=None, thermal=None, kind="", material=None, materials=None, modes=None, mesh=None,
            name="", reference_C=None, load_cases=None, criterion=None) -> tuple[dict | None, dict]:
    """The tool's arguments as (a whole definition | None, the inputs given without one). A definition is given by
    fixtures, loads, load cases or thermal conditions; the other arguments alone change a saved study (study=...)."""
    given = {k: v for k, v in {"kind": kind or None, "material": material, "materials": materials, "modes": modes,
                               "mesh": mesh, "name": name or None, "reference_C": reference_C,
                               "criterion": criterion or None}.items() if v is not None}
    if fixtures is None and loads is None and thermal is None and load_cases is None:
        return None, given
    body = {"kind": kind or "static", "fixtures": fixtures or [], "loads": loads or [], "material": material,
            "materials": materials or {}, "modes": modes, "mesh": mesh or {}, "name": name, "thermal": thermal or []}
    if reference_C is not None:
        body["reference_C"] = reference_C
    if load_cases is not None:
        body["load_cases"] = load_cases
    if criterion:
        body["criterion"] = criterion
    return body, {}


def merged(p: dict, study: str, changes: dict) -> dict:
    """A saved study's definition with some of its inputs changed: mesh options are merged, the rest replaced."""
    body = study_mod.as_body(study_mod.get(p, study))
    for k, v in changes.items():
        body[k] = {**(body.get(k) or {}), **v} if k == "mesh" and isinstance(v, dict) else v
    return body


def study_call(st, project: str, definition: dict | None, study: str = "", run: bool = True, force: bool = False,
               remove: bool = False, by: str = "agent", changes: dict | None = None) -> dict:
    """Define and/or start; returns {"study", "state", "job"?} or the listing. changes: inputs given without a whole
    definition (material, mesh, ...): applied to saved study `study`, which then runs again; never dropped."""
    p = st.load(project)
    if remove:
        if definition is not None or changes:
            raise study_mod._err("remove=True deletes a study; it takes no definition or inputs.",
                                 "Call remove=True with project and study only.")
        return study_mod.remove(st, p, study)
    if changes:
        if not study:
            raise study_mod._err(f"{', '.join(sorted(changes))} without fixtures, loads or thermal conditions defines no "
                                 "study, and changes no saved one: nothing was used.",
                                 "Give the whole definition (fixtures and loads), or study=\"<id>\" to change that "
                                 "study's " + ", ".join(sorted(changes)) + " and run it again.")
        definition = merged(p, study, changes)
    if definition is None and not study:
        return {"studies": study_mod.listing(st, p), "engine_installed": study_mod.python(st.cfg) is not None,
                "next": "Give fixtures and loads to define a study; study=\"<id>\" runs one again."}
    if definition is not None:
        d = study_mod.define(st, p, definition, by=by, sid=study or None)
        p = st.load(project)
    else:
        d = study_mod.get(p, study)
    out = {"study": d, "state": study_mod.state(st, p, d["id"])}
    if not run:
        return out
    if out["state"]["state"] == "current" and not force:
        out["result"] = digest(study_mod.result(st, p, d["id"]).get("result"))
        out["note"] = "A current result is stored for this revision and these inputs; force=True solves it again."
        return out
    job = study_mod.start(st, project, d["id"], force=force)
    out["job"] = job["id"]
    out["state"] = {**out["state"], "state": "running", "job": job["id"]}
    out["next"] = f"get_strength_study(project='{project}', study='{d['id']}', wait_s=60)"
    return out


def combined(st, project: str, studies: list, wait_s: float = 0) -> dict:
    """Several static studies read as load cases of one: the lowest safety factor governs and is named. Every study
    must be current and converged for the combined factor; one that is not withholds it, with why."""
    if not studies or len(studies) > 12:
        raise study_mod._err("study=[...] names one to twelve static studies to read together.")
    rows = []
    t0 = time.time()
    for sid in studies:
        left = max(0.0, wait_s - (time.time() - t0))
        r = read_call(st, project, sid, left)
        res = r.get("result") or {}
        if res and res.get("kind") != "static":
            raise study_mod._err(f"Study “{sid}” is a {res.get('kind')} study: studies read together are static ones.")
        sf = res.get("safety_factor")
        rows.append({"study": sid, "name": (r.get("study") or {}).get("name"), "state": (r.get("state") or {}).get("state"),
                     "converged": bool(res.get("converged")), "safety_factor": sf,
                     "safety_factor_withheld": res.get("safety_factor_withheld"),
                     "peak_von_mises_MPa": res.get("peak_von_mises_MPa"), "max_displacement_mm": res.get("max_displacement_mm"),
                     "evidence": res.get("evidence"), "headline": res.get("headline")})
    missing = [x for x in rows if x["state"] != "current" or not x["converged"] or not x["safety_factor"]]
    out = {"studies": rows}
    if missing:
        out["safety_factor"] = None
        out["safety_factor_withheld"] = ("Not every study has a current, converged safety factor: " + "; ".join(
            f"{x['study']}: " + (x["safety_factor_withheld"] or (x["state"] if x["state"] != "current" else "not converged"))
            for x in missing) + ". No combined factor is given.")
        return out
    g = min(rows, key=lambda x: x["safety_factor"]["low"])
    out["safety_factor"] = {"value": g["safety_factor"]["value"], "low": g["safety_factor"]["low"], "study": g["study"],
                            "against": g["safety_factor"].get("against")}
    out["governing"] = {"study": g["study"], "name": g["name"], "why": "the lowest safety factor (its lower value)"}
    out["headline"] = (f"safety factor {g['safety_factor']['value']:.2f} (at least {g['safety_factor']['low']:.2f}); "
                       f"study “{g['name'] or g['study']}” governs (of {len(rows)})")
    out["evidence"] = "; ".join(sorted({x["evidence"] for x in rows if x["evidence"]}))
    return out


def read_call(st, project: str, study, wait_s: float = 0, field: bool = False, full: bool = False,
              cancel: bool = False) -> dict:
    if isinstance(study, (list, tuple)):
        if cancel or field or full:
            raise study_mod._err("cancel, field and full read one study; study=[...] reads several together.")
        return combined(st, project, [str(x) for x in study], wait_s)
    p = st.load(project)
    study_mod.get(p, study)
    job = study_mod._running_job(st, project, study)
    if cancel:
        if job is None:
            return {"cancelled": False, "note": "The study is not running."}
        st.jobs.request_cancel(job["id"])
        wait_s = max(wait_s, 5)
    t0 = time.time()
    while job is not None and time.time() - t0 < wait_s:
        if st.jobs[job["id"]]["state"] != "running":
            break
        time.sleep(0.2)
    p = st.load(project)
    r = study_mod.result(st, p, study)
    out = {"study": r["study"], "state": r["state"], "result": digest(r.get("result"), full)}
    if job is not None:
        j = st.jobs[job["id"]]
        out["job"] = {"id": j["id"], "state": j["state"], "error": j.get("error"),
                      "progress": (j.get("steps") or [{}])[0].get("progress")}
        if cancel:
            out["cancelled"] = j["state"] == "cancelled"
    path = study_mod.field_path(st, p, study)
    if path is not None:
        out["field_file"] = str(path)
        if field:
            out["field"] = study_mod.field(st, p, study)
    return out


def _keep(st, project: str, res):
    """A finished study's result as a document in the design's outputs folder (form/outputs.py): only a current
    result (a study still running, stale or failed is not a result to hand on)."""
    if not isinstance(res, dict) or not res.get("result"):
        return res
    state = res.get("state")
    if (state.get("state") if isinstance(state, dict) else state) != "current":
        return res
    from .. import outputs
    sid = res.get("study")
    sid = sid.get("id") if isinstance(sid, dict) else sid
    kind = "strength_" + outputs.safe(sid if isinstance(sid, str) and sid else "study")
    kept = outputs.attach(st, project, kind, {k: v for k, v in res.items() if k != "field"}, source="strength_study")
    return kept | ({"field": res["field"]} if "field" in res else {})


def register_tools(mcp, studio, run, RO, RW, origin) -> None:
    """Add strength_study and get_strength_study to the MCP server."""
    @mcp.tool(annotations=RW)
    async def strength_study(project: str, kind: str = "", fixtures: list[dict] | None = None,
                             loads: list[dict] | None = None, material: str | dict | None = None,
                             materials: dict | None = None, modes: int | None = None, mesh: dict | None = None,
                             name: str = "", study: str = "", run_now: bool = True, force: bool = False,
                             remove: bool = False, thermal: list[dict] | None = None, reference_C: float | None = None,
                             load_cases: list[dict] | None = None, criterion: str = "", ctx: Context = None) -> dict:
        """Run a strength study on the design: will it hold? Finite elements on the B-rep (quadratic tetrahedra),
        refined until the answer stops changing, the discretisation error stated. kind: "static" (stress,
        displacement, safety factor), "modal" (frequencies; no supports = free body), "buckling" (the load factor),
        "thermal" (steady conduction) or "thermal_stress" (with any loads; reference_C: stress-free temperature).
        Faces are points [x, y, z] in design mm, each part as printed. An unknown key, or two names of one value
        ("faces" and "at"), is refused and named.
        fixtures: {"type": "fixed" | "roller" (slides in the face) | "pin" (turns about a bore's axis) | "hold"
        ("directions": [[x, y, z]] held, others free), "faces"}; {"type": "displacement", "faces", "vector": [ux,
        uy, uz]} mm (null: free; result.reactions); {"type": "spring", "faces", "k_N_mm3", "k_tangent_N_mm3"} or
        "stiffness_N_mm", "stiffness_tangent_N_mm" for the whole face.
        loads: {"type": "force", "faces", "vector": [Fx, Fy, Fz]} N spread over the faces (or "magnitude",
        "direction"); {"type": "pressure", "faces", "value_MPa"}; {"type": "preload", "faces" (under the head),
        "faces_b" (under the nut), "force_N"}; {"type": "gravity", "g": 1, "direction"}; {"type": "moment", "faces",
        "vector": [Mx, My, Mz]} N mm, a torque or bending couple that adds no force; {"type": "remote_force", "faces",
        "vector", "point": [x, y, z]} a force at a point off the part (lever, handle, arm); {"type": "bearing",
        "faces": [the bore], "vector", "axis"?} a pin on a hole, cosine pressure on the loaded half.
        thermal: {"type": "temperature", "faces", "value_C"}, {"type": "convection", "faces", "h_W_m2K",
        "ambient_C"}, {"type": "heat", "faces", "value_W"}, {"type": "heat_flux", "faces", "value_W_m2"}; a face with
        none is insulated; needs "k_W_mK" (and "cte_per_K" for thermal stress).
        load_cases: [{"name", "loads"}] each solved alone (loads above are added to each); result.safety_factor is the
        lowest, governing_case names it, load_cases lists each. Several saved studies as cases:
        get_strength_study(study=["a", "b"]).
        criterion: "auto" (von Mises against yield for a ductile material; largest principal against uts_MPa and
        smallest against ucs_MPa for a brittle one: cast iron, glass, ceramics, resin prints, "brittle": true),
        "von_mises" or "max_principal"; result.criterion gives both factors when both can be judged.
        material: a library key ("AL-6061", "PLA": sourced values; PETG, ASA, TPU need "poisson" with its source) or
        {"key", "name", "E_GPa" | "E_MPa", "poisson", "yield_MPa", "uts_MPa", "ucs_MPa", "brittle", "density_kg_m3",
        "k_W_mK", "cte_per_K", "source"}, each finite and (but Poisson) above zero; left out: the design's material.
        materials: {part id: material} for an assembly() of several parts; parts are bonded only where they touch
        (result.bonding; no contact model: a part with a gap and no support is refused). Without E or Poisson's ratio
        the study is refused; without a yield (or, brittle, tensile) strength there is no safety factor.
        mesh: {"h0" mm, "levels_max", "dof_max", "budget_s", "tol_stress" 0.05, "tol_disp" 0.01, "singular_radius"}.
        Saved in the project and run in the background: get_strength_study(project, study, wait_s). study="<id>"
        alone runs it again; with fixtures, loads or thermal it replaces it; with other inputs only it changes those
        and runs again. remove=True deletes it. Only project: the studies and their states. Evidence: simulated (FEA,
        <kind>, converged to N %), or "not converged": no safety factor. Stress at singular zones (sharp inside
        corners, a support's or load's edge) is left out and said. Linear elastic, small strain; a print is solved
        solid and isotropic. Needs the optional strength engine. design_guide(topic="strength")."""
        st = studio()
        body, changes = body_of(fixtures, loads, thermal, kind, material, materials, modes, mesh, name, reference_C,
                                load_cases, criterion)
        by = origin(ctx).replace("agent:", "") or "agent"
        return await run(_keep, st, project, await run(study_call, st, project, body, study, run_now, force, remove, by,
                                                        changes))

    @mcp.tool(annotations=RO)
    async def get_strength_study(project: str, study: str | list[str], wait_s: float = 30, full: bool = False,
                                 field: bool = False, cancel: bool = False) -> dict:
        """Read a strength study: its state (never, running with progress, current, stale with the revision the
        stored result describes, failed with why), and the result. Waits up to wait_s seconds for a running study.
        The result gives the headline, the evidence class, the safety factor with its lower value under the stated
        error and the source of the strength it is against, peak von Mises stress and where, largest displacement,
        natural frequencies or the buckling load factor, the discretisation error, every singularity that was left
        out (where, why, how the stress there grew with refinement), the balance of reactions and loads, the mesh, the
        material's numbers with their sources and the assumptions. converged=false means the tolerance was not
        reached: the numbers are reported with why, and no safety factor is given. full=True adds every refinement
        level's record. field_file is the path of the field data for a viewer (per-vertex displacement, von Mises
        stress and safety factor on the surface mesh; docs/STRENGTH.md); field=True returns it inline (large).
        cancel=True stops a running study; nothing is stored for a cancelled run. study=["a", "b"] reads several
        static studies as load cases of one: the lowest safety factor governs and is named (withheld, with why, when
        one is not current or not converged). A study with load_cases gives result.load_cases and
        result.governing_case; result.criterion gives the failure criterion used and both factors side by side;
        result.reactions the force each support carries."""
        st = studio()
        return await run(_keep, st, project, await run(read_call, st, project, study, max(0.0, min(float(wait_s), 300.0)),
                                                        field, full, cancel))
