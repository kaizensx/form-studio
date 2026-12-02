"""The modules section of /compat/: which program version works with which Form Studio version on which platform, from
the compatibility watch's compat.json. Standard library only.

site/build.py stamps it into site/compat/index.html between <!--programs--> and <!--/programs--> from
site/compat/programs.json (pages.yml copies compat.json there before the build; without it the section says the watch
has not run and shows the pinned versions only). site/js/compat.js draws the same section again in the browser from the
same file, so how old the results are is judged when the page is read: a result older than STALE_DAYS is shown as
"worked on <date>", never as current.

Modules are named as the app names them (slicers by printer brand), never by the project they are built on; a failure
shows the step of our own test that failed, never the program's own message. Python libraries are not shown.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLATFORMS = [("macos-arm64", "macOS · Apple silicon"), ("macos-x86_64", "macOS · Intel"), ("windows-x86_64", "Windows"),
             ("linux-x86_64", "Linux")]
STALE_DAYS = 2
ROWS_PER_PROGRAM = 3
HISTORY = 20


def _e(s) -> str:
    return html.escape(str(s or ""), quote=True)


def _date(iso: str) -> str:
    return (iso or "")[:10]


def _parse(iso: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat((iso or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def dev_version() -> str:
    m = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "form" / "__init__.py").read_text(encoding="utf-8"))
    return m.group(1) if m else ""


def _vt(v: str) -> tuple:
    main, _, build = (v or "").partition("+")
    n = [int(x) for x in re.findall(r"\d+", main)]
    return tuple(n + [0] * max(0, 6 - len(n))) + tuple(int(x) for x in re.findall(r"\d+", build))


EXTRA = {"kicad": "Board module", "freerouting": "Routing module", "runtime.java": "Routing module's Java runtime",
         "blender": "Render module", "freecad": "CAD exchange module", "openscad": "Script CAD module"}


def labels() -> dict:
    """Each program's module name (scripts/compat/watch.py label() writes the same into compat.json)."""
    import sys
    sys.path.insert(0, str(ROOT))
    from form.modules import registry
    out = dict(EXTRA)
    for m in registry.MODULES:
        if m.id.startswith("slicer."):
            out[m.id] = m.label.replace("Slicing module", "Slicing")
    return out


def _label(aid: str, doc: dict | None) -> str:
    p = ((doc or {}).get("programs") or {}).get(aid) or {}
    return p.get("label") or labels().get(aid) or aid


def _pinned_from_lock(lock: dict) -> dict:
    out = {}
    for aid, a in (lock.get("apps") or {}).items():
        if a.get("kind", "app") == "helper":
            continue
        plats = set(a.get("platforms") or {})
        out[aid] = {"version": a.get("version", ""), "platforms": [p for p, _ in PLATFORMS] if "all" in plats else sorted(plats)}
    return out


def cell(e: dict | None, pinned: bool, offered: bool, stale: bool) -> str:
    if e and e.get("verdict") == "works":
        head = "✅ Worked" if stale else "✅ Works"
        return f'<div class="ci-cell ok{" stale" if stale else ""}"><b>{head}</b><span>{_e(_date(e.get("date")))}</span></div>'
    if e and e.get("verdict") == "not_working":
        sub = " · ".join(x for x in (e.get("step") or "", f"last good {e['last_good']}" if e.get("last_good") else "") if x)
        return f'<div class="ci-cell bad"><b>❌ Not working on this version</b><span>{_e(sub)}</span></div>'
    if not offered and not e:
        return '<div class="ci-cell err"><b>—</b><span>no build here</span></div>'
    if e and e.get("step") == "adapter":
        return '<div class="ci-cell err"><b>—</b><span>not in this Form Studio version</span></div>'
    if e and e.get("step") == "no build":
        return '<div class="ci-cell err"><b>⚠️ Not tested yet</b><span>no build for this platform</span></div>'
    if pinned and not e:
        return '<div class="ci-cell pin"><b>Pinned version</b><span>not run by the watch yet</span></div>'
    return '<div class="ci-cell warn"><b>⚠️ Not tested yet</b><span></span></div>'


def table(doc: dict | None, app: str, pins: dict, stale: bool) -> str:
    entries = [e for e in (doc or {}).get("entries", []) if isinstance(e, dict) and e.get("app") == app]
    progs = sorted(set(pins) | {e.get("program") for e in entries if e.get("program")},
                   key=lambda a: (0 if a.startswith("slicer.") else 1, _label(a, doc)))
    rows = []
    for aid in progs:
        pv = (((doc or {}).get("programs") or {}).get(aid) or {}).get("pinned", {}).get(app) or \
            (pins.get(aid, {}).get("version") if app == "dev" else "")
        vers = sorted({e["version"] for e in entries if e.get("program") == aid} | ({pv} if pv else set()),
                      key=_vt, reverse=True)[:ROWS_PER_PROGRAM]
        for v in vers:
            tag = '<span class="tag">Pinned</span>' if v == pv else ""
            tds = []
            for plat, _name in PLATFORMS:
                e = next((x for x in entries if x.get("program") == aid and _vt(x.get("version", "")) == _vt(v)
                          and x.get("platform") == plat), None)
                offered = plat in pins.get(aid, {}).get("platforms", [p for p, _ in PLATFORMS])
                tds.append(f"<td>{cell(e, v == pv, offered, stale)}</td>")
            rows.append(f'<tr><th scope="row">{_e(_label(aid, doc))} · {_e(v)}{tag}</th>{"".join(tds)}</tr>')
    if not rows:          # nothing recorded for this version: one calm line, not an empty table (site/js/compat.js too)
        return (f'<div class="ci-empty"><b>Nothing recorded for Form Studio {_e(app)} yet</b><span>The watch adds a row '
                'for each module it runs with this version.</span></div>')
    head = "".join(f'<th scope="col">{_e(n)}</th>' for _p, n in PLATFORMS)
    return (f'<div class="ci-scroll" tabindex="0" role="region" aria-label="Modules with Form Studio {_e(app)}">'
            f'<table class="ci-matrix ci-programs"><thead><tr><th scope="col">Module · version</th>{head}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def published_stable(site: Path) -> str:
    """The newest stable release as published: the release record the deploy writes (status/status.json, from the
    GitHub releases), else "" (the page shows "—"). Never this checkout's own version, which may be one not yet out,
    nor a local tag: a tag can outlive its release (the releases before the 1.0.0 launch were deleted)."""
    try:
        v = json.loads((site / "status" / "status.json").read_text(encoding="utf-8"))["versions"]["stable"]["version"]
        if v:
            return str(v)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return ""


def render(doc: dict | None, lock: dict, now: dt.datetime | None = None, published: str = "") -> str:
    now = now or dt.datetime.now(dt.timezone.utc)
    pins = _pinned_from_lock(lock)
    fs = (doc or {}).get("form_studio") or {}
    here = dev_version()
    stable = fs.get("stable") or published
    dev = fs.get("dev") or (here if here and here != stable else "")
    gen = _parse((doc or {}).get("generated", ""))
    stale = bool(gen and (now - gen).days >= STALE_DAYS)
    out = ['<div class="ci-versions">'
           f'<span>Form Studio stable <b>{_e(stable) if stable else "—"}</b></span>'
           f'<span>dev <b>{_e(dev) if dev else "—"}</b></span></div>']
    if not doc:
        out.append('<p class="ci-stamp" id="prog-stamp">The compatibility watch has not run yet. Each module shows the '
                   'version Form Studio pins; none of them is a result.</p>')
    else:
        txt = f"Last checked {_e(_date(doc.get('generated')))}"
        if stale:
            txt += f" · the watch has not run for {(now - gen).days} days, so these are past results, not current ones"
        out.append(f'<p class="ci-stamp" id="prog-stamp">{txt}</p>')
    sections = [("dev", f"With Form Studio dev ({dev})" if dev else "With Form Studio dev")]
    if stable:
        sections.insert(0, (stable, f"With Form Studio {stable}"))
    for app, title in sections:
        out.append(f'<h3 class="ci-sub">{_e(title)}</h3>')
        out.append(table(doc, app, pins, stale))
    hist = [h for h in (doc or {}).get("history", []) if isinstance(h, dict) and h.get("program")][-HISTORY:][::-1]
    if hist:
        items = "".join(f"<li><span>{_e(_date(h.get('date')))}</span> {_e(_label(h['program'], doc))} · {_e(h.get('version'))}"
                        f" · {_e(dict(PLATFORMS).get(h.get('platform'), h.get('platform')))} · Form Studio {_e(h.get('app'))}: "
                        f"<b>{_e({'works': 'works', 'not_working': 'not working'}.get(h.get('verdict'), 'not tested'))}</b></li>"
                        for h in hist)
        out.append(f'<h3 class="ci-sub">History</h3><ul class="ci-history">{items}</ul>')
    # what the browser needs to draw this again (site/js/compat.js): the platforms each pinned program has a build for
    out.append('<script type="application/json" id="prog-pins">' +
               json.dumps({"pins": pins, "dev": dev, "labels": labels()}, sort_keys=True).replace("</", "<\\/") + "</script>")
    return "\n".join(out)


def load(site: Path) -> dict | None:
    f = site / "compat" / "programs.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and int(d.get("schema", 0) or 0) >= 1 else None


def stamp(site: Path, now: dt.datetime | None = None) -> bool:
    page = site / "compat" / "index.html"
    text = page.read_text(encoding="utf-8")
    lock = json.loads((ROOT / "form" / "modules" / "lock.json").read_text(encoding="utf-8"))
    # without the watch's results and the release record (pages.yml writes both before the published build) the page
    # says "—" for the release: never a version left over from an earlier build
    doc, published = load(site), published_stable(site)
    body = render(doc, lock, now, published)
    new = re.sub(r"<!--programs-->.*?<!--/programs-->", lambda _m: f"<!--programs-->\n{body}\n<!--/programs-->", text,
                 count=1, flags=re.S)
    if new != text:
        page.write_text(new, encoding="utf-8")
        return True
    return False
