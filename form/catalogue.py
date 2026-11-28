"""The catalogue sheet: every standard and maker part as one searchable list, by category, with a picture of the part
standing in its mating cut, its dimensions with their documents, and the parts-list row it would make.

It reads form.catalog (the ISO tables, form/makerparts.py and the vendor STEP files the person attached); placing a
part is form.placement.place, the same one action as the standard parts: snap, cut, record, check the fit.

    catalogue.categories()                   # [{id, label, count}]
    catalogue.search("raspberry pi 5")       # ranked items with spec, designation, category, sources
    catalogue.item({"family": "board", "size": "rpi5"})    # dims with sources, mating, the parts-list row
    catalogue.preview(st, spec)              # PNG path: the part over a plate with its cut (worker builds it)

Local tables only: nothing is sent anywhere.
"""
from __future__ import annotations

import functools
import hashlib
import json
import re
from pathlib import Path

from . import catalog

VERSION = 1
CATEGORY_LABELS = {"fasteners": "Fasteners", "inserts": "Inserts", "nuts": "Nuts and washers", "motion": "Motion",
                   "frame": "Frame", "electronics": "Electronics", "seals": "Seals", "magnets": "Magnets",
                   "vendor": "Vendor STEP files"}


def _items(st=None) -> list:
    """Every part, the tables' ones resolved once per process (the Bench lists this on every poll), then the vendor
    STEP files of this studio."""
    out = list(_table_items())
    if st is not None:
        from . import vendorparts
        f = catalog.family("vendor_step")
        for rec in vendorparts.list_parts(st):
            try:
                out.append(_row(f, f.resolve(rec["spec"]), rec))
            except Exception:                          # noqa: BLE001
                continue
    return out


@functools.lru_cache(maxsize=1)
def _table_items() -> tuple:
    out = []
    for f in catalog.FAMILIES.values():
        if f.id == "din912":                         # ordered as ISO 4762 today: search still finds it
            continue
        sizes = f.sizes()
        for s in sizes:
            it = {"family": f.id, "size": s}
            if "length" in f.options and isinstance(f, catalog._Screw):
                L = f.lengths({"size": s})
                if not L:
                    continue
                it["length"] = L[min(len(L) - 1, 3)]
            try:
                r = catalog.resolve(it)
            except Exception:                          # noqa: BLE001 - a size with no stock length is not listed
                continue
            out.append(_row(f, r))
    return tuple(out)


def _row(f, it: dict, rec: dict | None = None) -> dict:
    srcs = f.sources(it) if hasattr(f, "sources") else [{"title": f.source()}]
    if rec:
        srcs = [{"title": f.item_source(it), "url": rec.get("url"), "read": rec.get("attached")}]
    entry = f.entry(it) if hasattr(f, "entry") else {}
    return {"spec": it, "designation": f.designation(it), "family": f.id, "label": f.label, "category": f.category,
            "category_label": CATEGORY_LABELS.get(f.category, f.category.title()), "standard": f.standard,
            "maker": bool(getattr(f, "fam", "")) or f.id == "nema", "model": entry.get("model", ""),
            "sources": srcs, "mate": f.mate}


def categories(st=None) -> list:
    n: dict = {}
    for r in _items(st):
        n[r["category"]] = n.get(r["category"], 0) + 1
    return [{"id": k, "label": CATEGORY_LABELS.get(k, k.title()), "count": v} for k, v in sorted(n.items())]


def _words(s: str) -> list:
    return [w for w in re.split(r"[\s,;/()×x\-_]+", s.lower()) if w]


def search(query: str = "", category: str = "", limit: int = 60, st=None) -> list:
    """Ranked items. Every query word must match a word of the item (whole, or its start for words of 3+ letters);
    the size and the maker's model count double. An empty query lists the category."""
    q = _words(query)
    out = []
    for r in _items(st):
        if category and r["category"] != category:
            continue
        f = catalog.family(r["family"])
        hay = set(_words(" ".join([r["designation"], r["label"], r["standard"], r["model"], r["spec"]["size"],
                                   " ".join(getattr(f, "keywords", ()))])))
        strong = set(_words(r["spec"]["size"] + " " + r["model"]))
        score = 0
        for w in q:
            if w in hay:
                score += 3 if w in strong else 2
            elif len(w) >= 3 and any(h.startswith(w) for h in hay):
                score += 1
            else:
                score = -1
                break
        if score < 0:
            continue
        out.append({**r, "score": score})
    out.sort(key=lambda r: (-r["score"], r["category"], r["family"], r["designation"]))
    return out[:limit]


def item(spec: dict, depth: float | None = None) -> dict:
    """describe() plus the documents as records and the parts-list row this part makes."""
    it = catalog.resolve(spec)
    f = catalog.family(it["family"])
    d = catalog.describe(it, depth)
    d["sources"] = f.sources(it) if hasattr(f, "sources") else [{"title": f.source()}]
    d["bom_row"] = {"designation": d["designation"], "standard": f.standard,
                    "source": f.item_source(it) if hasattr(f, "item_source") else f.source(),
                    "supplier_part_number": it.get("part_number") or None, "price": None,
                    "note": "Supplier numbers only from the person or a page they linked; never a price."}
    counts = {"specified": 0, "assumed": 0, "computed": 0}
    for v in d["dims"].values():
        counts[v.get("provenance", "specified")] = counts.get(v.get("provenance", "specified"), 0) + 1
    d["evidence"] = counts
    return d


# ---- the picture: the part over a plate with its mating cut (worker) ----------------------------------------------
def op_catalogue_preview(spec: dict, depth: float | None = None) -> dict:
    """Kernel op: the part as fitted and a plate around it with the part's mating cut, as two meshes."""
    import numpy as np
    from build123d import Box, Pos
    from .kernel import _b64, _tessellate
    it = catalog.resolve(spec)
    f = catalog.family(it["family"])
    dep = float(depth if depth is not None else f.default_depth(it))
    part = catalog.build(it).shape
    under = hasattr(f, "fitted_z") and f.fitted_z(it) is None
    if under:
        part = Pos(0, 0, -dep) * part
    cut = None
    try:
        c = catalog.mating(it, dep)
        cut = c.shape if c is not None else None
    except Exception:                                  # noqa: BLE001 - a part without a cut still has a picture
        cut = None
    bb = part.bounding_box()
    m = 8.0
    w, h = (bb.max.X - bb.min.X) + 2 * m, (bb.max.Y - bb.min.Y) + 2 * m
    plate = Pos((bb.min.X + bb.max.X) / 2, (bb.min.Y + bb.max.Y) / 2, -dep / 2) * Box(w, h, dep)
    if cut is not None:
        plate = plate - cut
    # pulled apart along the cut's axis so the cut shows: up for a part on the surface, down for one under it
    pb = part.bounding_box()
    lift = max(4.0, 0.35 * (pb.max.Z - pb.min.Z))
    part = Pos(0, 0, -lift if under else lift) * part
    mesh = []
    for name, shape in (("host", plate), ("part", part)):
        tol = max(0.05, float(shape.bounding_box().diagonal) / 300)
        P, T = _tessellate(shape, tol)
        mesh.append({"feature": name, "positions": _b64(P.astype(np.float32)), "indices": _b64(T.astype(np.uint32))})
    return {"mesh": mesh, "cut": cut is not None, "depth": dep, "under": bool(under), "exploded_mm": round(lift, 2)}


KERNEL_OPS = {"catalogue_preview": op_catalogue_preview}


def preview(st, spec: dict, depth: float | None = None, size=(640, 480)) -> Path:
    """A PNG of the part over a plate with its cut, cached by the spec and the tables' versions."""
    from . import makerparts, render
    it = catalog.resolve(spec)
    key = hashlib.sha256(json.dumps([VERSION, catalog.VERSION, makerparts.digest(), it, depth, list(size)],
                                    sort_keys=True).encode()).hexdigest()[:24]
    path = Path(st.root) / ".catalog" / "preview" / f"{key}.png"
    if path.is_file():
        return path
    vd = st._k("catalogue_preview", timeout=180, spec=it, depth=depth)
    png = render.render_png(vd, [{"id": "host", "label": "Host with the mating cut" if vd.get("cut") else "Host"},
                                 {"id": "part", "label": catalog.designation(it)}], view="iso", size=size,
                            camera=(35.0, -28.0) if vd.get("under") else None,
                            title=catalog.designation(it), overlay=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(png)
    tmp.replace(path)
    return path
