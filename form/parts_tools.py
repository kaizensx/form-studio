"""MCP tools for the parts catalogue and the cut-service specs: catalogue_parts and service_specs.

form/mcp_server.py calls register_tools(mcp, studio, run, RO, RW, origin) the way it does for the lattice and linkage
tools. The catalogue reads local tables (form/catalogue.py); the specs fetch requests the service's public pages only
with confirm=True, after the person asked for it (form/sheet/specs.py).
"""
from __future__ import annotations


def register_tools(mcp, studio, run, RO, RW, origin) -> None:
    from mcp.types import ToolAnnotations
    from .studio import StudioError
    net = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=True)

    @mcp.tool(annotations=RW)
    async def catalogue_parts(action: str = "search", query: str = "", category: str = "", spec: dict | None = None,
                              project: str = "", at: list[float] | None = None, normal: list[float] | None = None,
                              depth: float | None = None, qty: int = 1, file: str = "", name: str = "", vendor: str = "",
                              url: str = "", part_number: str = "", from_person: bool = False,
                              expect_head: int | None = None) -> dict:
        """The parts catalogue: ISO fasteners and maker hardware modelled from the maker's drawing or datasheet
        (NEMA 8-23 steppers, MISUMI 3030/4040 T-slot profiles, nuts and brackets, V-Slot 2020/2040, HIWIN MGN7-15
        rails and blocks, LM bushings and rods, 6xx/68x bearings, GT2 pulleys and idlers, heat-set inserts, Raspberry
        Pi 4/5/Zero 2 W, Pico, Arduino Uno/Nano, ESP32-DevKitC, USB-C breakout, SG90/MG996R servos, 4010/5015 fans,
        Omron micro switches and B3F buttons, DC jacks), every dimension with its document and the date it was read
        (specified) or marked assumed with why. Local tables; nothing is sent anywhere.
        action: "categories"; "search" (query, category) -> items with spec; "describe" (spec) -> dimensions with
        sources, mating cut, the parts-list row; "preview" (spec, project) -> a PNG of the part over its mating cut;
        "place" (project, spec, at, optional normal, depth, qty) -> one action: snap, cut the mating holes or pocket,
        record it in the parts list, check the fit (same as standard_part place); "attach_step" (project, file: a
        McMaster-Carr or MISUMI STEP the person attached, name, vendor, url and part_number only as the person gave
        them, from_person=True) -> a vendor part with its link and date; "vendor_list". Never invent a part number or
        a price."""
        st = studio()

        def go():
            from . import catalogue, placement, vendorparts
            a = (action or "search").strip().lower()
            if a == "categories":
                return {"categories": catalogue.categories(st)}
            if a == "search":
                return {"results": catalogue.search(query, category, st=st), "note": "Local tables only; nothing was sent anywhere."}
            if a == "vendor_list":
                return {"vendor_parts": vendorparts.list_parts(st)}
            if a == "attach_step":
                if not file:
                    raise StudioError("attach_step needs file: the STEP the person attached.")
                if (url or part_number) and not from_person:
                    raise StudioError("A link or part number comes only from the person.",
                                      "Pass from_person=True when the person gave them; never look one up.")
                return vendorparts.attach(st, file, name, vendor, url, part_number)
            if not spec:
                raise StudioError(f'action "{a}" needs spec (search finds one).')
            if a == "describe":
                return catalogue.item(spec, depth)
            if a == "preview":
                return {"png": str(catalogue.preview(st, spec, depth)), "evidence": "computed (B-rep, then rendered)"}
            if a == "place":
                if not project or at is None:
                    raise StudioError("place needs project and at (a point on a hole or a flat face).")
                return placement.place(st, st.load(project), spec, at, normal, depth, qty, True, True, None, expect_head,
                                       origin="agent")
            raise StudioError(f"Unknown action “{action}”.",
                              "categories, search, describe, preview, place, attach_step, vendor_list.")
        return await run(go)

    @mcp.tool(annotations=net)
    async def service_specs(service: str = "sendcutsend", confirm: bool = False) -> dict:
        """Read a cut service's published specs again (size per material and thickness, bending chart, K-factors),
        only when the person asked for it. Without confirm: the pages it would request and nothing else (show them to
        the person). With confirm=True: one plain GET per page, the rows read again, kept with today's date, and what
        changed against the shipped table; service_preflight(fetched=True) then uses them. Nothing is uploaded and
        nothing is ordered."""
        st = studio()

        def go():
            from .sheet import specs
            return specs.fetch(st, service, confirm=bool(confirm))
        return await run(go)
