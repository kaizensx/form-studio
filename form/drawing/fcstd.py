"""The solid of a FreeCAD document (.FCStd), read without FreeCAD.

An .FCStd file is a zip: Document.xml lists the objects, and each shape is stored beside it as an OCCT BRep file
(<Object>.Shape.brp, or .bin when FreeCAD writes binary). The solid of the document is its PartDesign Body's shape
(the Tip's result, as FreeCAD saved it at the last recompute). With several Bodies, all are taken (a compound) and
the result says so; with none, the shapes that no other object uses (the tree's leaves seen from the top).

    path, info = fcstd.solid_file("part.FCStd", cache_dir)   # a .brp file the kernel reads, and what was taken
"""
from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


MAX_XML_BYTES = 64_000_000         # Document.xml unpacked: far above any real document's
MAX_SHAPE_BYTES = 512_000_000      # one shape file unpacked
SHAPE_SUFFIXES = (".brp", ".brep", ".bin")   # what FreeCAD names its shape files; nothing else is read as a shape


class FcstdError(ValueError):
    pass


def _read(z: zipfile.ZipFile, name: str, cap: int) -> bytes:
    """A member's bytes, never more than cap: the size the zip states is checked first, and the read is bounded
    too (a zip can state a small size and unpack to far more)."""
    info = z.getinfo(name)
    too_big = FcstdError(f"{name} inside the document unpacks to more than {cap // 1_000_000} MB: not read (a "
                         "damaged or hostile file). Save the document again in FreeCAD, or export the part as STEP.")
    if info.file_size > cap:
        raise too_big
    with z.open(info) as f:
        data = f.read(cap + 1)
    if len(data) > cap:
        raise too_big
    return data


def objects(z: zipfile.ZipFile) -> list:
    """[{"name", "type", "shape_file", "links": [names], "visible": bool | None}] from Document.xml."""
    try:
        root = ET.fromstring(_read(z, "Document.xml", MAX_XML_BYTES))
    except KeyError:
        raise FcstdError("not a FreeCAD document (no Document.xml inside)") from None
    except ET.ParseError as e:
        raise FcstdError(f"Document.xml cannot be read: {e}") from None
    types = {o.get("name"): o.get("type") for o in root.iter("Object") if o.get("type")}
    out = []
    data = root.find("ObjectData")
    for o in (data if data is not None else []):
        name = o.get("name")
        shape, links, vis = None, [], None
        for prop in o.iter("Property"):
            pn = prop.get("name")
            if pn == "Shape":
                part = prop.find("Part")
                if part is not None and part.get("file"):
                    shape = part.get("file")
            elif pn == "Visibility":
                b = prop.find("Bool")
                vis = (b.get("value") == "true") if b is not None else None
            for ln in prop.iter("Link"):
                if ln.get("value"):
                    links.append(ln.get("value"))
            for ln in prop.iter("LinkSub"):
                if ln.get("value"):
                    links.append(ln.get("value"))
        out.append({"name": name, "type": types.get(name, ""), "shape_file": shape, "links": links, "visible": vis})
    return out


def solid_file(path, cache_dir: Path) -> tuple[Path, dict]:
    p = Path(path)
    try:
        z = zipfile.ZipFile(p)
    except zipfile.BadZipFile:
        raise FcstdError(f"{p.name} is not an .FCStd file (not a zip)") from None
    with z:
        objs = objects(z)
        names = set(z.namelist())

        def has(o):
            f = o["shape_file"]
            return (bool(f) and f in names and Path(f).suffix.lower() in SHAPE_SUFFIXES
                    and z.getinfo(f).file_size > 0)
        bodies = [o for o in objs if o["type"] == "PartDesign::Body" and has(o)]
        if bodies:
            pick, how = bodies, ("the PartDesign Body's shape" if len(bodies) == 1 else
                                 f"{len(bodies)} PartDesign Bodies, taken together")
        else:
            used = {ln for o in objs for ln in o["links"]}
            shaped = [o for o in objs if has(o) and not o["type"].startswith(("App::", "Sketcher::", "Spreadsheet::"))]
            pick = [o for o in shaped if o["name"] not in used] or shaped[-1:]
            how = "no PartDesign Body: the shapes no other object uses"
        if not pick:
            raise FcstdError(f"{p.name} holds no saved solid (an empty Body, or a document never recomputed)")
        blobs = [(o["name"], o["shape_file"], _read(z, o["shape_file"], MAX_SHAPE_BYTES)) for o in pick]
    key = hashlib.sha256(b"".join(b for _, _, b in blobs)).hexdigest()[:16]
    cache_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i, (name, f, data) in enumerate(blobs):
        out = cache_dir / f"{key}-{i}{Path(f).suffix.lower()}"      # a shape suffix only (has() checked it)
        if not out.exists():
            out.write_bytes(data)
        files.append(out)
    info = {"read": how, "objects": [n for n, _, _ in blobs], "note": "the shape FreeCAD saved at its last "
            "recompute; a document saved without recomputing shows its older solid"}
    if len(files) == 1:
        return files[0], info
    listing = cache_dir / f"{key}.list"
    listing.write_text("\n".join(str(f) for f in files), encoding="utf-8")
    return listing, info
