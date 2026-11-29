"""The published sources the design rules are read from: title, publisher, URL, the page or table, and the date read.

A rule names one of these ids and quotes the line it uses. A limit nobody published is not a rule here: it is left
out, or the rule says "computed" (geometry or a stated equation) and shows its working.
"""
from __future__ import annotations

SOURCES = {
    "stratasys-im": {
        "title": "Injection Molding Design Guidelines",
        "publisher": "Stratasys Direct Manufacturing",
        "url": "https://stratasys.com/siteassets/sdm/resources/design-guidelines/injection-molding/"
               "injection_molding_design_guidelines_2017.pdf",
        "published": "2017", "read": "2026-11-29",
    },
    "protolabs-ribs": {
        "title": "Design Stronger Molded Parts with Ribs, Gussets, and Durable Materials",
        "publisher": "Protolabs (design tip)",
        "url": "https://www.protolabs.com/resources/design-tips/design-stronger-molded-parts/",
        "published": "undated", "read": "2026-11-29",
    },
    "protolabs-im": {          # also form/dfm/rules/injection.toml
        "title": "Plastic Injection Molding Design Guidelines",
        "publisher": "Protolabs",
        "url": "https://protolabs.com/services/injection-molding/plastic-injection-molding/design-guidelines",
        "published": "undated", "read": "2026-11-28",
    },
    "hubs-3dp": {              # also form/dfm/rules/fdm.toml
        "title": "What are the key design elements for 3D printing?",
        "publisher": "Protolabs Network (formerly Hubs), knowledge base",
        "url": "https://www.hubs.com/knowledge-base/key-design-considerations-3d-printing/",
        "published": "undated", "read": "2026-11-28",
    },
    "iso273": {                # also form/hardware_tables.py
        "title": "ISO 273: Fasteners, clearance holes for bolts and screws",
        "publisher": "ISO", "url": "https://www.iso.org/standard/4166.html", "published": "1979", "read": "2026-11-28",
    },
    "iso286": {                # also form/iso286.py
        "title": "ISO 286-1:2010 and ISO 286-2:2010, limits and fits",
        "publisher": "ISO", "url": "https://www.iso.org/standard/45975.html", "published": "2010", "read": "2026-11-28",
    },
    "bayer-snap": {            # also form/calc/snapfit.py
        "title": "Snap-Fit Joints for Plastics: A Design Guide (Table 1, design 1; Table 2)",
        "publisher": "Bayer MaterialScience",
        "url": "https://fab.cba.mit.edu/classes/S62.12/people/vernelle.noel/Plastic_Snap_fit_design.pdf",
        "published": "undated", "read": "2026-11-28",
    },
    "pta-hinge": {             # also form/calc/hinge.py
        "title": "Injection Molding Living Hinge Design: Dimensions, Materials, and Process Rules",
        "publisher": "Plastics Technology Alliance",
        "url": "https://plasticstechnologyalliance.com/injection-molding-living-hinge/",
        "published": "undated", "read": "2026-11-28",
    },
    "cnckitchen-insert": {     # also form/hardware_tables.py
        "title": "Heat-set insert datasheets (recommended hole, least wall)",
        "publisher": "CNC Kitchen", "url": "https://cnckitchen.store", "published": "undated", "read": "2026-11-28",
    },
}


def cite(sid: str, where: str = "") -> str:
    """One line: publisher, title (where), URL."""
    s = SOURCES[sid]
    return f"{s['publisher']}, {s['title']}" + (f", {where}" if where else "") + f" ({s['url']})"
