"""The window's side of the parts catalogue and the cut-service preflight (form/server.py routes here), and their two
Bench rows: Design › Catalogue parts and Make › Service preflight.

    GET  /api/projects/<id>/catalogue?q=&category=        ranked items and the categories
    GET  /api/projects/<id>/catalogue/item?spec=<json>    dimensions with sources, the mating cut, the parts-list row
    GET  /api/projects/<id>/catalogue/preview.png?spec=   a picture of the part over its mating cut
    GET  /api/projects/<id>/service?material=&thickness=&service=&fetched=   the preflight rows (✅ ❌ ❓)
    GET  /api/projects/<id>/service/specs                 the pages a fetch would request (nothing is requested)
    POST /api/projects/<id>/service_specs {confirm}       read the pages again (only when the person clicked)
    POST /api/projects/<id>/vendor_attach {file, name, vendor, url, part_number}
"""
from __future__ import annotations

import json

VERSION = 1


def _err(msg: str, hint: str = "", status: int = 400):
    from .studio import StudioError
    return StudioError(msg, hint, status=status)


def _spec(q: dict) -> dict:
    try:
        sp = json.loads(q.get("spec") or "")
    except ValueError:
        raise _err("spec is the part as JSON ({\"family\": ..., \"size\": ...}).")
    if not isinstance(sp, dict):
        raise _err("spec is a JSON object.")
    return sp


def get(st, p, rest: str, q: dict):
    from . import catalogue
    if rest == "/catalogue":
        return {"results": catalogue.search(q.get("q") or "", q.get("category") or "", int(q.get("limit") or 80), st=st),
                "categories": catalogue.categories(st), "note": "Local tables only; nothing was sent anywhere."}
    if rest == "/catalogue/item":
        return catalogue.item(_spec(q), float(q["depth"]) if q.get("depth") else None)
    if rest == "/catalogue/preview.png":
        return catalogue.preview(st, _spec(q)).read_bytes()
    if rest == "/service":
        from . import sheet
        return sheet.service_preflight(st, p, q.get("service") or "sendcutsend", q.get("material") or None,
                                       float(q["thickness"]) if q.get("thickness") else None,
                                       fetched=q.get("fetched") in ("1", "true"))
    if rest == "/service/specs":
        from .sheet import specs, tables
        out = specs.plan(q.get("service") or "sendcutsend")
        out["services"] = [{"id": s, "label": tables.service(s)["service"]["label"],
                            "materials": [{"id": m["id"], "label": m["label"],
                                           "thicknesses_mm": [round(x * 25.4, 3) for x in m["thicknesses_in"]]}
                                          for m in tables.service(s)["materials"].values()]} for s in tables.services()]
        return out
    raise _err(f"No route {rest}.", status=404)


def post(st, p, action: str, body: dict) -> dict:
    if action == "service_specs":
        from .sheet import specs
        return specs.fetch(st, str(body.get("service") or "sendcutsend"), confirm=body.get("confirm") is True)
    if action == "vendor_attach":
        from . import vendorparts
        return vendorparts.attach(st, str(body.get("file") or ""), str(body.get("name") or ""), str(body.get("vendor") or ""),
                                  str(body.get("url") or ""), str(body.get("part_number") or ""))
    raise _err(f"Unknown action {action}.", status=404)


# ---- the Bench --------------------------------------------------------------------------------------------------
def _cat_run(ctx) -> dict:
    from . import catalog, catalogue, placement
    placed = placement.list_parts(ctx.st, ctx.p)
    mine = [q for q in placed if q["spec"].get("family") in catalog.FAMILIES]
    n = len(catalogue._items(ctx.st))
    head = f"{n} parts in the catalogue · {len(mine)} placed on this design"
    return {"headline": head, "evidence": "specified (maker drawings and standards, each dated)",
            "data": {"catalogue": n, "placed": [{"id": q["id"], "designation": catalog.designation(q["spec"])} for q in mine],
                     "categories": catalogue.categories(ctx.st)}}


def _cat_key(ctx) -> str:
    from . import catalog, makerparts
    from .studio import H
    return H("catalogue", VERSION, catalog.VERSION, makerparts.digest(), ctx.keys["geometry"])


def _svc_run(ctx) -> dict:
    from . import sheet
    o = (getattr(ctx, "opts", None) or {}).get("options") or {}
    r = sheet.service_preflight(ctx.st, ctx.p, o.get("service") or "sendcutsend", o.get("material") or None,
                                float(o["thickness"]) if o.get("thickness") else None, fetched=bool(o.get("fetched")))
    n = {s: sum(x["status"] == s for x in r["rows"]) for s in ("pass", "fail", "warn", "not_checked")}
    detail = f"✅ {n['pass']} · ❌ {n['fail']} · ❓ {n['warn'] + n['not_checked']}"
    return {"headline": r["headline"], "evidence": "rule tables with sources (dated)", "detail": detail, "data": r,
            "files": [r["dxf"]] if r.get("dxf") else []}


def _svc_key(ctx) -> str:
    from .sheet import tables
    from .studio import H
    o = (getattr(ctx, "opts", None) or {}).get("options") or {}
    return H("service-preflight", VERSION, ctx.keys["geometry"], tables.service_digest("sendcutsend"),
             json.dumps(o, sort_keys=True, default=str))


def register_studies(register) -> None:
    from .studies import Study
    register(Study("parts.catalogue", "study", "Catalogue parts",
                   "Maker hardware and standard parts from dated datasheets, placed with their mating cut; what is "
                   "placed here.", "specified", run=_cat_run, key=_cat_key, live=True,
                   inputs=("geometry", "catalogue tables"), app="catalogue", tool="catalogue_parts", order=73,
                   extra={"chapter": "design"}))
    register(Study("make.service_preflight", "route", "Service preflight",
                   "The flat pattern and DXF against a cut service's dated limits: size, holes, flanges, bend radius, "
                   "each row ✅ ❌ ❓ with its page. Nothing is uploaded or ordered.", "rule tables with sources",
                   run=_svc_run, key=_svc_key, inputs=("geometry", "service tables", "material and thickness"),
                   app="servicePreflight", tool="service_preflight", order=62))
