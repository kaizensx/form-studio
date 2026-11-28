"""Fetch a cut service's current published specs, only when a person asks for it.

The service tables Form Studio ships (form/sheet/services/<id>.toml) are dated copies of the service's charts. A
person can ask for the charts to be read again: ``plan`` says which pages would be requested (plain GET requests,
nothing else is sent), ``fetch(confirm=True)`` requests them, reads the same rows again (size per material and
thickness, the bending chart, the bending calculator's K-factors), and keeps the result beside the studio's data with
the date it was read, together with what changed against the shipped table. Nothing is uploaded and nothing is
ordered; the preflight uses a fetched table only when asked (``fetched=True``).

    specs.plan("sendcutsend")                       # {"urls": [...], "sends": "..."}
    specs.fetch(st, "sendcutsend", confirm=True)    # {"read": "2026-11-28", "changes": [...], "rows": {...}}
"""
from __future__ import annotations

import copy
import datetime as _dt
import html as _html
import json
import re
from pathlib import Path

from . import tables

PAGES = {"cut_size": "scs-minmax", "bend": "scs-processing", "calc": "scs-bend-calc"}
UA = "Mozilla/5.0 (compatible; FormStudio specs check)"
_IN = r"(\d*\.\d+|\d+)″"


def _err(msg: str, hint: str = ""):
    from ..studio import StudioError
    return StudioError(msg, hint)


def _names(svc: dict) -> dict:
    return dict((svc.get("rules") or {}).get("page_names") or {"al_5052_h32": "5052 Aluminum", "steel_mild": "Mild Steel"})


def plan(service: str = "sendcutsend") -> dict:
    svc = tables.service(service)
    src = svc["sources"]
    urls = [src[s]["url"] for s in PAGES.values() if s in src]
    return {"service": service, "label": svc["service"]["label"], "urls": urls, "confirm_needed": True,
            "sends": "One plain GET request to each of these pages, with no cookies, no account and no file. "
                     "Nothing is uploaded and nothing is ordered.",
            "shipped_table_read": svc["service"]["read"]}


def text(page: str) -> str:
    """A page's visible text in one line (scripts and styles dropped)."""
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S | re.I)
    t = _html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t)


def parse_cut_sizes(t: str, names: dict) -> list:
    """Rows of the Min/Max Part Size Chart: thickness, max instant, max custom, min size, process."""
    row = re.compile(r"\s*(\.\d+)″ —\S* ?[\d.]+mm (\d+(?:\.\d+)?)″ x (\d+(?:\.\d+)?)″ —\S* [\d. x]+mm (\d+(?:\.\d+)?)″ x "
                     r"(\d+(?:\.\d+)?)″ —\S* [\d. x]+mm ([\d.]+)″ x ([\d.]+)″ —\S* [\d. x]+mm (Fiber Laser|Water Jet|CNC Router)")
    out = []
    for mid, name in names.items():
        i = t.find(name + " .")
        while i >= 0:
            pos = i + len(name)
            got = 0
            while True:
                m = row.match(t, pos)
                if not m:
                    break
                th, a, b, c, d, e, f, proc = m.groups()
                out.append({"material": mid, "t_in": float(th), "max_instant_in": [float(a), float(b)],
                            "max_custom_in": [float(c), float(d)], "min_in": [float(e), float(f)], "process": proc,
                            "source": PAGES["cut_size"]})
                pos = m.end()
                got += 1
            if got:
                break
            i = t.find(name + " .", i + 1)
    return out


def parse_bend(t: str, calc: str, names: dict) -> list:
    """Rows of the bending chart (min/max flat, radius, max bend length, min flange before and after the bend),
    joined by thickness with the bending calculator's K-factor and bend deduction."""
    head = "Min Flange Length (After Bend) 90° or less (obtuse)"
    if head in t:
        t = t[t.index(head):]
    H = ("Material Thickness K Factor Bend Deduction @ 90° Effective Bend Radius @ 90° Die Width Min Formed Flange "
         "Length @ 90° Min Corner Relief Distance from Bend Line Bend Relief Depth")
    cal: dict = {}
    for part in calc.split(H)[1:]:
        for mid, name in names.items():
            if part.strip().startswith(name):
                toks = part.strip()[len(name):].split()
                q = 0
                while q + 8 <= len(toks) and re.fullmatch(r"\d*\.\d+″", toks[q]):
                    cal.setdefault(mid, {})[toks[q]] = toks[q:q + 8]
                    q += 8
    num = lambda x: None if x == "N/A" else float(x.replace("″", ""))      # noqa: E731
    out = []
    for mid, name in names.items():
        i = t.find(name + " .")
        if i < 0:
            continue
        seg = t[i + len(name):].split()
        q = 0
        while q < len(seg) and re.fullmatch(r"\d*\.\d+″", seg[q]):
            th = seg[q]
            if seg[q + 1] == "N/A":
                out.append({"material": mid, "t_in": num(th), "bendable": False, "source": PAGES["bend"]})
                q += 7
                continue
            try:
                r = {"material": mid, "t_in": num(th), "bendable": True,
                     "min_flat_in": [num(seg[q + 1]), num(seg[q + 3])], "max_flat_in": [num(seg[q + 4]), num(seg[q + 6])],
                     "radius_in": num(seg[q + 7]), "max_bend_length_in": num(seg[q + 8]),
                     "min_flange_flat_in": num(seg[q + 9]), "min_flange_formed_in": num(seg[q + 10]),
                     "source": PAGES["bend"]}
            except (IndexError, ValueError):
                break
            c = cal.get(mid, {}).get(th)
            if c:
                r.update(k=num(c[1]), bend_deduction_in=num(c[2]), calc_radius_in=num(c[3]), calc_min_flange_in=num(c[5]))
            out.append(r)
            q += 11
    return out


def _get(url: str, opener=None) -> str:
    if opener is not None:
        return opener(url)
    import urllib.request
    from .. import net
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with net.urlopen(req, timeout=30) as r:
        return r.read(8_000_000).decode("utf-8", errors="replace")


def _key(r: dict) -> tuple:
    return (r["material"], round(float(r["t_in"]), 4))


def changes(old: list, new: list, kind: str) -> list:
    a = {_key(r): r for r in old}
    b = {_key(r): r for r in new}
    out = []
    for k in sorted(set(a) | set(b)):
        if k not in b:
            out.append({"kind": kind, "material": k[0], "t_in": k[1], "change": "gone from the page"})
        elif k not in a:
            out.append({"kind": kind, "material": k[0], "t_in": k[1], "change": "new on the page"})
        else:
            diff = {f: [a[k].get(f), b[k].get(f)] for f in set(a[k]) | set(b[k]) if f != "source" and a[k].get(f) != b[k].get(f)}
            if diff:
                out.append({"kind": kind, "material": k[0], "t_in": k[1], "change": "changed", "fields": diff})
    return out


def _path(st, service: str) -> Path:
    return Path(st.root) / "sheet_specs" / f"{service}.json"


def fetch(st, service: str = "sendcutsend", confirm: bool = False, opener=None, today: _dt.date | None = None) -> dict:
    """Read the service's charts again. Without confirm, only the plan (the URLs): nothing is requested."""
    p = plan(service)
    if not confirm:
        return {**p, "fetched": False, "note": "Nothing was requested. Ask again with confirm to read these pages."}
    svc = tables.service(service)
    src = svc["sources"]
    names = _names(svc)
    pages, errors = {}, []
    for kind, sid in PAGES.items():
        if sid not in src:
            continue
        try:
            pages[kind] = text(_get(src[sid]["url"], opener))
        except Exception as e:                           # noqa: BLE001 - a page that fails is said, not hidden
            errors.append({"url": src[sid]["url"], "error": f"{type(e).__name__}: {e}"[:300]})
    cut = parse_cut_sizes(pages.get("cut_size", ""), names)
    bend = parse_bend(pages.get("bend", ""), pages.get("calc", ""), names)
    read = (today or _dt.date.today()).isoformat()
    out = {**p, "fetched": True, "read": read, "errors": errors, "rows": {"cut_size": len(cut), "bend": len(bend)},
           "changes": changes(svc.get("cut_size") or [], cut, "cut_size") + changes(svc.get("bend") or [], bend, "bend"),
           "sent": False, "ordered": False}
    if not cut and not bend:
        out["kept"] = False
        out["note"] = "No rows could be read from the pages (their layout may have changed): nothing was kept."
        return out
    data = {"service": service, "read": read, "cut_size": cut or svc.get("cut_size") or [],
            "bend": bend or svc.get("bend") or [], "errors": errors,
            "partial": [k for k, v in (("cut_size", cut), ("bend", bend)) if not v]}
    f = _path(st, service)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=1), encoding="utf-8")
    out.update(kept=True, path=str(f))
    return out


def table(st, service: str = "sendcutsend") -> dict:
    """The shipped table with the rows a person last fetched in place of the shipped ones, dated as fetched."""
    if st is None:
        raise _err("A fetched table lives in a studio's data.")
    f = _path(st, service)
    if not f.is_file():
        raise _err("No fetched specs for this service yet.", "Fetch them first (it shows the pages before reading them).")
    got = json.loads(f.read_text(encoding="utf-8"))
    svc = copy.deepcopy(tables.service(service))
    svc["cut_size"], svc["bend"] = got["cut_size"], got["bend"]
    for sid in PAGES.values():
        if sid in svc["sources"]:
            svc["sources"][sid] = {**svc["sources"][sid], "read": got["read"]}
    svc["service"] = {**svc["service"], "read": got["read"]}
    svc["table_kind"] = f"fetched {got['read']}"
    svc["digest"] = "fetched-" + got["read"]
    return svc
