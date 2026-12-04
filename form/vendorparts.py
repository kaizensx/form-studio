"""Vendor parts: a STEP file the person attached (from McMaster-Carr, MISUMI or another supplier) used as a purchased
part, with the link it came from and the date it was attached.

Form Studio never downloads a vendor's file and never looks a part up: the person gives the file (and, if they want,
the page it came from and the part number on it). The file is copied into the studio's data under its SHA-256 (one
copy per file; one record per file, name, supplier, link and part number), so a
placement keeps working when the original moves; the record says who supplied what and when. A part number appears
only when the person gave one; there is never a price.

    rec = vendorparts.attach(st, "/path/91290A115.step", name="M3 socket head screw", vendor="McMaster-Carr",
                             url="https://www.mcmaster.com/91290A115/", part_number="91290A115")
    rec["spec"]       # {"family": "vendor_step", "size": "<sha12>", ...}: search, describe, place like any part
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import shutil
from pathlib import Path

from . import catalog as C
from .catalog import SPECIFIED, Family

VENDORS = ("McMaster-Carr", "MISUMI", "other")


def _err(msg: str, hint: str = ""):
    from .studio import StudioError
    return StudioError(msg, hint)


def _dir(st) -> Path:
    return Path(st.root) / "vendor_parts"


def vendor_name(v: str) -> str:
    k = str(v or "").strip().lower().replace("-", "").replace(" ", "")
    if k in ("mcmaster", "mcmastercarr", "mcmc"):
        return "McMaster-Carr"
    if k == "misumi":
        return "MISUMI"
    return str(v or "").strip() or "other"


def attach(st, file: str, name: str, vendor: str = "", url: str = "", part_number: str = "", note: str = "",
           today: _dt.date | None = None) -> dict:
    """Keep a STEP file the person gave as a vendor part. url and part_number only as the person gave them."""
    src = Path(str(file)).expanduser()
    if not src.is_file():
        raise _err(f"No file at {file}.", "Give the STEP file the person attached.")
    if src.suffix.lower() not in (".step", ".stp"):
        raise _err("A vendor part is a STEP file (.step or .stp).", "Attach the supplier's STEP download.")
    head = src.read_bytes()[:4096].decode("ascii", errors="replace")
    if "ISO-10303-21" not in head:
        raise _err("That file is not a STEP file (no ISO-10303-21 header).")
    if not str(name or "").strip():
        raise _err("Name the part (what it is, as the person calls it).")
    u = str(url or "").strip()
    if u and not re.match(r"^https?://", u):
        raise _err("The link must be an http(s) address.")
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    d = _dir(st)
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{sha[:12]}.step"
    if not dst.is_file():
        shutil.copyfile(src, dst)
    vn, pn = vendor_name(vendor), str(part_number or "").strip()
    rid = hashlib.sha256("\n".join([sha, str(name).strip(), vn, u, pn]).encode()).hexdigest()[:12]
    rec = {"id": rid, "sha256": sha, "name": str(name).strip(), "vendor": vendor_name(vendor), "url": u,
           "part_number": str(part_number or "").strip(), "note": str(note or "").strip(),
           "attached": (today or _dt.date.today()).isoformat(), "file": str(dst), "original_name": src.name,
           "supplied_by": "the person", "price": None}
    (d / f"{rid}.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    rec["spec"] = spec(rec)
    return rec


def spec(rec: dict) -> dict:
    return {"family": "vendor_step", "size": rec["id"], "path": rec["file"], "name": rec["name"], "vendor": rec["vendor"],
            "url": rec.get("url", ""), "part_number": rec.get("part_number", ""), "attached": rec["attached"]}


def list_parts(st) -> list:
    d = _dir(st)
    out = []
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        rec["spec"] = spec(rec)
        out.append(rec)
    return out


def remove(st, pid: str) -> dict:
    d = _dir(st)
    j = d / f"{pid}.json"
    if not j.is_file():
        raise _err(f"No vendor part {pid}.")
    j.unlink()
    return {"removed": pid, "note": "The STEP copy is kept so designs that place it still build."}


class VendorStep(Family):
    id, label, standard, category = "vendor_step", "Vendor part (attached STEP)", "vendor STEP", "vendor"
    keywords = ("vendor", "step", "mcmaster", "misumi", "attached")
    mate = "surface"
    options = {"origin": {"default": "base", "choices": ("base", "file"),
                          "doc": "base: centred, standing on the surface; file: the vendor's own origin."}}

    def sizes(self):
        return []

    def source(self):
        return "STEP files the person attached, each with its link and the date it was attached"

    def resolve(self, it):
        from .strict import strict_keys
        strict_keys(it, ("family", "size", "path", "name", "vendor", "url", "part_number", "attached", "origin"),
                    "vendor part spec")
        sid = str(it.get("size") or "").strip().lower()
        if not re.fullmatch(r"[0-9a-f]{12}", sid):
            raise _err("A vendor part is named by its file's id (12 hex characters).", "Attach the STEP first.")
        out = {"family": self.id, "size": sid}
        for k in ("path", "name", "vendor", "url", "part_number", "attached"):
            out[k] = str(it.get(k) or "")
        if not out["path"] or not out["name"]:
            raise _err("A vendor part spec carries its file and its name (attach returns it).")
        o = str(it.get("origin") or "base")
        if o not in ("base", "file"):
            raise _err("origin is base or file.")
        out["origin"] = o
        return out

    def item_source(self, it) -> str:
        return (f"{it['vendor']} STEP attached by the person on {it['attached']}"
                + (f", {it['url']}" if it.get("url") else ", no link given"))

    def designation(self, it):
        pn = f" {it['part_number']}" if it.get("part_number") else ""
        return f"{it['name']} ({it['vendor']}{pn})" if pn else f"{it['name']} ({it['vendor']} STEP)"

    def dims(self, it):
        where = it.get("url") or "no link given"
        return {"file": C._dim(0, f"{it['vendor']} STEP attached by the person on {it['attached']} ({where}); "
                                  f"geometry as the file has it", SPECIFIED, "")}

    def build(self, it):
        from build123d import Pos, import_step
        from . import parts
        p = Path(it["path"])
        if not p.is_file():
            raise _err(f"The vendor file {p.name} is gone from the studio's data.", "Attach it again.")
        shape = import_step(str(p))
        if it.get("origin", "base") == "base":
            bb = shape.bounding_box()
            shape = Pos(-(bb.min.X + bb.max.X) / 2, -(bb.min.Y + bb.max.Y) / 2, -bb.min.Z) * shape
        return parts.HardwarePart(self.designation(it), shape, "hardware", self.dims(it), None, "", it["vendor"],
                                  it.get("part_number") or it["name"])

    def mating_dims(self, it, depth):
        return {"cut": C._dim(0, "a vendor file brings no mating table: cut its hole with a feature (add_feature hole)",
                              "assumed", "")}


def register(families: dict) -> None:
    families["vendor_step"] = VendorStep()
