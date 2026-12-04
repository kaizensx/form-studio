"""The stack-up over MCP: `tolerance_stack` (compute, and optionally keep) and `get_tolerance_stack` (read).

    call(st, P, a=..., b=...)                    a stack, nothing saved
    call(st, P, a=..., b=..., save=True)         also kept with the design (the Bench lists it, a commit makes it stale)
    call(st, P, stack="s1a2b3")                  a kept stack computed for the head revision and stored
    read(st, P)                                  every kept stack with its state;  read(st, P, "s1a2b3") its result
"""
from __future__ import annotations

from mcp.server.mcpserver import Context

from . import AN, FIELDS, StackError, _serr, compute, define, definitions, listing, run, stored


def call(st, project: str, a=None, b=None, save: bool = False, stack: str = "", on_progress=None, rows=None,
         **opts) -> dict:
    try:
        if rows is not None:
            from . import rows as rows_mod
            if a is not None or b is not None or stack:
                raise StackError("Give rows, or faces a and b of a design: not both.")
            o = {k: v for k, v in opts.items() if v is not None}
            extra = sorted(set(o) - {"spec", "samples", "seed", "name"})
            if extra:
                raise StackError(f"With rows, {', '.join(extra)} do not apply.",
                                 "rows take spec, samples, seed and name; tolerances and distributions go in each row.")
            try:
                return rows_mod.run(st, rows, o.get("spec"), int(o.get("samples") or AN.DEFAULT_SAMPLES),
                                    int(o.get("seed") if o.get("seed") is not None else AN.DEFAULT_SEED),
                                    o.get("name") or "", project or "")
            except (rows_mod.RowsError, ValueError) as e:
                raise StackError(str(e), getattr(e, "hint", "")) from None
        if not project:
            raise StackError("A stack from a design needs its project; a stack of dimensions you know needs rows.",
                             'rows=[{"name": "Pocket", "nominal": 22.3, "tol": 0.08, "sign": 1}, ...], spec=[LSL, USL]')
        p = st.load(project)
        if stack and a is None and b is None:
            return run(st, project, stack, on_progress=on_progress)
        if a is None or b is None:
            raise StackError("Pick the two faces of the gap: a and b.",
                             'a={"at": [x, y, z]} (a point on the face, as built; add "part" and "frame": "assembled" '
                             'if you picked it assembled) or {"face": i}. stack= runs a kept one.')
        d = {k: v for k, v in {"a": a, "b": b, **opts}.items() if v is not None and k in FIELDS}
        if save:
            sd = define(st, project, d, sid=stack)
            return {**run(st, project, sd["id"], on_progress=on_progress), "saved": sd["id"]}
        return compute(st, p, **{k: v for k, v in d.items()}, on_progress=on_progress)
    except StackError as e:
        raise _serr(e) from None


def lean(out):
    """What an agent reads: the loop's faces without their triangles (those are for the viewport)."""
    d = out.get("draw") if isinstance(out, dict) else None
    if isinstance(d, dict) and d.get("faces"):
        out = {**out, "draw": {**d, "faces": [{k: v for k, v in f.items() if k != "mesh"} for f in d["faces"]]}}
    return out


def _keep(st, project: str, res, name: str = ""):
    """The stack's result as a document in the design's outputs folder (form/outputs.py): JSON, a readable page and
    the contributors as CSV, so it can be read and run again without the conversation."""
    from .. import outputs
    rows = [c for c in (res or {}).get("contributors") or [] if isinstance(c, dict)] if isinstance(res, dict) else []
    kind = "tolerance_stack" + (f"_{outputs.safe(name)}" if name else "")
    return outputs.attach(st, project, kind, res, csv_rows=rows or None, source="tolerance_stack")


def read(st, project: str, stack: str = "") -> dict:
    try:
        p = st.load(project)
        if not stack:
            return {"stacks": listing(st, p), "definitions": definitions(st, project)}
        cur, newest = stored(st, p, stack)
        if cur is not None:
            return {"state": "current", **cur}
        if newest is not None:
            return {"state": "stale", "why": f"computed for r{newest.get('rev')}; run it again for the head", **newest}
        return {"state": "never", "stack": stack, "next": f"tolerance_stack(project='{project}', stack='{stack}')"}
    except StackError as e:
        raise _serr(e) from None


def register_tools(mcp, studio, run_async, RO, RW, origin, progress_reporter=None) -> None:
    @mcp.tool(annotations=RW)
    async def tolerance_stack(project: str = "", a: dict | None = None, b: dict | None = None,
                              direction: list[float] | None = None, tolerances: dict | None = None,
                              dist: dict | None = None, spec: list | None = None, t_min: float | None = None,
                              t_max: float | None = None, alpha: dict | None = None,
                              samples: int = AN.DEFAULT_SAMPLES, seed: int = AN.DEFAULT_SEED,
                              params: list[str] | None = None, exclude: list[str] | None = None, name: str = "",
                              save: bool = False, stack: str = "", force: bool = False, rows: list | None = None,
                              ctx: Context = None) -> dict:
        """Tolerance stack-up of a gap. From dimensions the person gives, no design needed: rows=[{"name",
        "nominal" (mm), "tol": ±t | [lower, upper] (deviations) | "+0/-0.12", or "plus" and "minus", "sign": +1 opens
        the gap | -1 closes it, "dist": normal | uniform}], spec=[LSL, USL]: worst case, RSS, Monte Carlo (seeded),
        Cpk, each row's share, whether the gap can go negative, and what keeps it in spec (centring with the nominal
        change per row, or the tolerance to remove, row by row); written as report.md, stack.csv, histogram.png and
        input.json (files), beside the design when project is given, else under the data folder. From a design:
        the gap between two faces of an assembly. a, b: the faces, each {"at": [x, y, z]} (a
        point on the face as built, the frame analyze_selection uses; add "part", or "frame": "assembled") or
        {"face": model face index}. direction: the gap's direction (default: face A's outward normal). Form Studio
        finds the loop itself: the chain of parts from A's part to B's through the declared mates that hold them
        along the direction (seats: opposite faces; radial fits: a pin square to it, whose clearance is a float), each
        part's link between the faces it is entered and left by, and d(link)/d(parameter) per part by finite
        differences on the rebuilt CAD (so angles count). Tolerances, first that applies: tolerances= ({param: ±t |
        [lower, upper] | {"lower", "upper"}}, or "part:param"), the drawing's ISO 286 fits, the parameter's provenance
        tolerance, then its sigma (±3 sigma), the drawing's ISO 2768 class, the process (printed: printer calibration,
        else FDM ±0.2 mm assumed), else ISO 2768-m assumed (a size outside the ISO 2768 table is refused: give it its
        own); a tolerances= or dist= key that names no parameter, or a part not in the design, is refused before
        anything is built, and one whose parameter does not move this gap is listed in tolerances_unused;
        declared position and profile tolerances on faces of the loop are converted (±zone/2 along the gap). dist:
        {param | "part:param" | "float:a/b": normal | uniform} (default normal at ±3 sigma = tolerance; assumed ones uniform). spec: [LSL, USL] of
        the gap (default LSL 0, assumed). t_min, t_max (°C): the gap over a temperature span from each part's sourced
        expansion (alpha={part: 1/K} for a part without one; never assumed). Returns the gap and its loop (closure),
        contributors with evidence and rule, worst case, RSS, Monte Carlo (seeded) with histogram, Cpk and share out
        of spec, the contribution chart (percent of variance), suggestions (what to tighten, cost hints labelled
        assumed), thermal, and draw (the loop's faces and segments for the viewport). save=True keeps it with the
        design (the Bench entry 'stack'); stack= alone runs a kept one for the head. After a timeout the identical
        call is refused for a while with cheaper calls (fewer params, fewer samples); force=True runs it anyway."""
        del force                                       # read by the server's retry guard (form/recovery.py)
        st = studio()
        if rows is not None:
            return await run_async(call, st, project, a, b, save, stack, rows=rows, spec=spec, samples=samples,
                                   seed=seed, name=name, direction=direction, tolerances=tolerances, dist=dist,
                                   t_min=t_min, t_max=t_max, alpha=alpha, params=params, exclude=exclude)
        prog = progress_reporter(st, project, ctx) if progress_reporter else None
        res = lean(await run_async(call, st, project, a, b, save, stack, direction=direction, tolerances=tolerances,
                                   dist=dist, spec=spec, t_min=t_min, t_max=t_max, alpha=alpha, samples=samples, seed=seed,
                                   params=params, exclude=exclude, name=name, on_progress=prog))
        return await run_async(_keep, st, project, res, name or stack or (res or {}).get("saved") or "")

    @mcp.tool(annotations=RO)
    async def get_tolerance_stack(project: str, stack: str = "") -> dict:
        """Read the tolerance stacks kept with a design. No stack: each with its state (current for the head,
        stale with the revision it describes, never). stack=: its stored result (as tolerance_stack returns it).
        Reads only."""
        st = studio()
        res = lean(await run_async(read, st, project, stack))
        if stack and isinstance(res, dict) and res.get("state") == "current":
            res = await run_async(_keep, st, project, res, stack)
        return res


__all__ = ["call", "read", "register_tools"]
