"""Textures, process meshes and scan checks over MCP: `texture`, `mesh_quality`, `scan_check`.

    texture(project=..., kind=...)        a texture feature on a design (one revision), or file=... on a mesh file
    mesh_quality(project=... | step=...)  a process-grade mesh of the B-rep with its quality numbers
    scan_check(action=..., ...)           check, fit, measure, thickness, flatbed, clean, to_step
"""
from __future__ import annotations

import time

import anyio
from mcp.server.mcpserver import Context

_FITS: dict = {}                     # fits made in this server's life, by id, so measure can name two of them


def _wrap(fn, *a, **k):
    from . import ScanError
    from ..procmesh import MeshError
    from ..texturing import TextureError
    from ..phototrace import PhotoError
    try:
        return fn(*a, **k)
    except (ScanError, MeshError, TextureError, PhotoError) as e:
        from ..studio import StudioError
        raise StudioError(str(e), getattr(e, "hint", "")) from None


def texture_call(st, project="", file="", kind="", depth=0.4, scale=3.0, out="", remove=False, pick=None,
                 expect_head=None, origin="agent", progress=None, **opts):
    from .. import texturing as T
    opts = {k: v for k, v in opts.items() if v is not None}
    if file:
        if not kind:
            return T.catalogue()
        return T.on_mesh(file, kind, depth, scale, out=out or None, pick_points=pick, progress=progress, **opts)
    if not project:
        return T.catalogue()
    r = T.on_design(st, project, kind, depth, scale, remove=remove, expect_head=expect_head, origin=origin, **opts)
    if out and kind and not remove:                     # the textured export mesh as STL or 3MF, audited
        r["export"] = T.export_audit(st, st.load(project), out=out)
    return r


def mesh_call(st, project="", step="", target_mm=0.0, chord_mm=0.02, adaptive=True, out=""):
    from .. import procmesh as M
    if step:
        return M.mesh_step(st, step, target_mm, chord_mm, adaptive, out or None)
    if not project:
        from ..studio import StudioError
        raise StudioError("Give project= (the head's B-rep) or step= (a STEP file).")
    return M.mesh_design(st, project, target_mm, chord_mm, adaptive, out or None)


def scan_call(st, action="check", project="", scan="", kind="", at=None, radius=None, a="", b="", what="distance",
              tolerance=0.1, accuracy_mm=None, image="", reference=None, dpi=None, out="", max_error_mm=None,
              cap_planar=False):
    from .. import scan as S
    from ..studio import StudioError
    if action == "check":
        if not project:
            raise StudioError("A check is against a design: give project= (and scan= the first time).")
        return S.check(st, project, scan or None, tolerance, accuracy_mm)
    if action == "fit":
        path = scan
        if not path and project:
            rec = S.latest(st, st.load(project))
            path = str(S._dir(st, st.load(project)) / rec["file"]) if rec else ""
        if not path:
            raise StudioError("Which scan? Give scan=<path> (or a project with a scan attached).")
        f = S.fit(path, kind, at=at, radius=radius, accuracy_mm=accuracy_mm)
        fid = f"{kind}-{len(_FITS) + 1}"
        _FITS[fid] = f
        return {"id": fid, **S.strip(f)}
    if action == "measure":
        if a not in _FITS or b not in _FITS:
            raise StudioError("measure needs two fit ids from action=\"fit\" (a=, b=).", "Known: " + (", ".join(_FITS) or "none yet"))
        return S.measure(_FITS[a], _FITS[b], what, accuracy_mm)
    if action == "thickness":
        from .deviation import thickness
        V, F, _ = S.load(scan)
        r = thickness(V, F)
        r.pop("values")
        return r
    if action == "flatbed":
        from .flatbed import measure
        return measure(image or scan, reference=reference, dpi=dpi)
    if action == "clean":
        return S.clean_file(scan, out or None, max_error_mm, cap_planar)
    if action == "to_step":
        return S.to_step(st, scan, tolerance=tolerance if tolerance != 0.1 else 0.05, max_error_mm=max_error_mm)
    if action == "attach":
        return S.attach(st, project, scan, accuracy_mm)
    raise StudioError(f"Unknown action “{action}”.", "check, attach, fit, measure, thickness, flatbed, clean, to_step.")


def register_tools(mcp, studio, run_async, RO, RW, origin) -> None:
    @mcp.tool(annotations=RW)
    async def texture(project: str = "", file: str = "", kind: str = "", depth: float = 0.4, scale: float = 3.0,
                      features: list[str] | None = None, pick: list[list[float]] | None = None,
                      projection: str | None = None, axis: list[float] | None = None, center: list[float] | None = None,
                      image: str | None = None, region: list[list[float]] | None = None,
                      exclude: list[list[list[float]]] | None = None, skip_up_deg: float | None = None,
                      skip_down_deg: float | None = None, edge_falloff: float | None = None,
                      symmetric: bool | None = None, max_edge: float | None = None, out: str = "",
                      remove: bool = False, expect_head: int | None = None, ctx: Context = None) -> dict:
        """Put a displacement texture on a design or a mesh. kind: knurl, hex, leather, wood, carbon, brick, voronoi,
        noise, cells, grain, weave, ribs or heightmap (image= a grayscale PNG/JPEG). depth: mm along the normal
        (negative presses in); scale: mm (cell, pitch, ring or tile size). With project=: one feature in the
        design's source (a mesh_texture() method and the parameters tex_depth, tex_scale), one new revision; the
        STEP keeps the smooth body; the STL, OBJ, GLB and the stage carry the texture (a design's exports have no 3MF:
        a release adds one, and out= writes one now); remove=True takes it out; pass expect_head; out= (.stl or .3mf)
        also writes the textured export mesh, audited. With file= (STL, OBJ, PLY, 3MF): textured and written to out=.
        A texture too fine for the triangle budget is refused with the scale that fits; a place where the texture
        would cross itself is damped until it does not ("unfolded" says where); progress is reported as it goes.
        On a design, features= ids that are not the design's features, masks that cover nothing, or a texture too fine
        for the export's budget are refused before any revision is made. Projection is triplanar or solid noise (no UV seam); masks: features= (the design's feature ids), pick=
        [[x, y, z]] (a bare mesh's regions under those points, split at creases), region=[[lo], [hi]], exclude=
        [box, ...], skip_up_deg / skip_down_deg (leave faces near flat smooth), with edge_falloff mm at every border;
        max_edge: the triangle edge (mm) the surface is split to (default a quarter of the scale).
        A file result carries an audit computed on the triangles: closed, oriented, shells, self-intersections
        (exact test), min angle; "printable" only when all hold. No kind: the catalogue."""
        st = studio()
        said = [0.0]

        def progress(frac, text):                   # what it is doing, to the client (a long call is not silent)
            if ctx is None or time.monotonic() - said[0] < 2.0:
                return
            said[0] = time.monotonic()
            try:
                anyio.from_thread.run(ctx.report_progress, float(frac), 1.0, f"Texture: {text}")
            except Exception:                       # noqa: BLE001 - progress never fails the call
                pass
        return await run_async(_wrap, texture_call, st, project, file, kind, depth, scale, out, remove, pick,
                               expect_head, origin(ctx), progress=progress, features=features, projection=projection, axis=axis,
                               center=center, image=image, region=region, exclude=exclude, skip_up_deg=skip_up_deg,
                               skip_down_deg=skip_down_deg, edge_falloff=edge_falloff, symmetric=symmetric,
                               max_edge=max_edge)

    @mcp.tool(annotations=RO)
    async def mesh_quality(project: str = "", step: str = "", target_mm: float = 0.0, chord_mm: float = 0.02,
                           adaptive: bool = True, out: str = "") -> dict:
        """Mesh a design's B-rep (project=) or a STEP file (step=) as a process-grade mesh: watertight, conforming
        across faces, near-equilateral and sliver-free (isotropic remeshing with the B-rep's edges and corners
        kept), at target_mm (0: 1/60 of the part's size) shortened where the surface curves so it stays within
        chord_mm (adaptive). Returns the quality numbers (min angle, aspect, sliver share, edge length against the
        target), watertight and shells, the deviation measured against the reference tessellation, and the kernel
        tessellation's own numbers beside them; out= writes the mesh (.stl or .3mf). Saves nothing in the design."""
        st = studio()
        return await run_async(_wrap, mesh_call, st, project, step, target_mm, chord_mm, adaptive, out)

    @mcp.tool(annotations=RW)
    async def scan_check(action: str = "check", project: str = "", scan: str = "", kind: str = "",
                         at: list[float] | None = None, radius: float | None = None, a: str = "", b: str = "",
                         what: str = "distance", tolerance: float = 0.1, accuracy_mm: float | None = None,
                         image: str = "", reference: dict | None = None, dpi: float | None = None, out: str = "",
                         max_error_mm: float | None = None, cap_planar: bool = False) -> dict:
        """Check a 3D scan (STL, PLY, OBJ, 3MF, point clouds) against what it should be. action:
        "check" (project=, scan= the first time: attached by SHA-256) aligns it by principal axes and point-to-plane
        ICP, maps its signed deviation (+ extra material, - missing) with the share within ±tolerance, the regions
        beyond it and the scan's wall thickness; the Bench entry "Scan check" and the stage show it.
        "fit" (scan= or project=, kind plane | sphere | cylinder, at=[x, y, z] on the surface, radius= to limit):
        a least-squares fit with residuals and each parameter's standard uncertainty; returns an id.
        "measure" (a=, b= fit ids, what distance | angle): with a Monte Carlo uncertainty.
        "thickness" (scan=): wall thickness, no reference needed. "flatbed" (image=, reference= {"kind": "card"} or
        {"kind": "scale", "points": [[x, y], [x, y]], "length_mm": L}, or dpi=): a flat part measured on a flatbed
        scan, every dimension with its pixel uncertainty (UNCALIBRATED on dpi alone). "clean" (scan=, out=,
        max_error_mm= to reduce within a measured bound, cap_planar= to close a flat open underside). "to_step"
        (scan=): cleaned, then a design through the reconstruction route. Every number is MEASURED from the scan;
        the scan's accuracy is ASSUMED (0.1 mm) unless accuracy_mm is given, and the answer says which."""
        st = studio()
        return await run_async(_wrap, scan_call, st, action, project, scan, kind, at, radius, a, b, what, tolerance,
                               accuracy_mm, image, reference, dpi, out, max_error_mm, cap_planar)
