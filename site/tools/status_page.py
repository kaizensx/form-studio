"""The Status page (/status/): the released versions, the last nightly run per system, the compatibility summary and
the mirror's health, from site/status/status.json. Standard library only.

pages.yml writes status.json before the build (scripts/ci/status_data.py refresh: the release lists, and status/ on
the ci-assets branch). site/build.py stamps the page between <!--status--> and <!--/status--> from it; site/js/status.js
draws the same again in the browser from the same file, deployed beside the page (no request to another host), so
each part's age is judged when the page is read. A part older than its limit (STALE_DAYS) says when it last ran and
never reads as current; a part with no data says so.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path

SYSTEMS = [("linux", "Linux"), ("macos", "macOS"), ("windows", "Windows")]
STALE_DAYS = {"nightly": 2, "compat": 2, "mirror": 8}
WORD = {"passed": ("ok", "Passed"), "failed": ("bad", "Failed"), "skipped": ("err", "Skipped"),
        "missing": ("err", "Did not run")}


def _e(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def _parse(iso: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(iso or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def age_days(iso: str, now: dt.datetime) -> int | None:
    t = _parse(iso)
    return None if t is None else (now - t).days


def _day(iso: str) -> str:
    return str(iso or "")[:10]


def cell(state: str, date: str, stale: bool) -> str:
    cls, word = WORD.get(state, ("err", "Unknown"))
    if stale and state == "passed":
        word = "Passed then"
    return f'<div class="ci-cell {cls}{" stale" if stale else ""}"><b>{_e(word)}</b><span>{_e(_day(date))}</span></div>'


def dev_version() -> str:
    m = re.search(r'__version__\s*=\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / "form" / "__init__.py")
                  .read_text(encoding="utf-8"))
    return m.group(1) if m else ""


def versions(v: dict | None) -> str:
    known = bool(v)
    v = v or {}
    st, pr, dv = v.get("stable"), v.get("preview"), dict(v.get("dev") or {})
    here = dev_version()
    dv["version"] = dv.get("version") or (here if "-" in here else "")

    def one(label, r, none, why):
        if not r:
            return f'<div class="none"><span class="k">{label}</span><b>{none}</b><span class="d">{why}</span></div>'
        return (f'<div><span class="k">{label}</span><b><a href="{_e(r.get("url"))}">{_e(r.get("version"))}</a></b>'
                f'<span class="d">Released {_e(_day(r.get("date")))}</span></div>')
    build = dv.get("build")
    dvv = _e(dv.get("version") or "")
    devs = (f'<div{"" if dvv else " class=\"none\""}><span class="k">Dev</span><b>{dvv or "Not set"}</b><span class="d">'
            + (f'Latest build <a href="{_e(build.get("url"))}">{_e(build.get("version"))}</a>, {_e(_day(build.get("date")))}'
               if build else "Next version; no dev build published yet") + "</span></div>")
    return (f'<div class="ci-versions" id="st-versions">{one("Stable", st, "Not published", "No stable release yet")}'
            f'{one("Preview", pr, "None", "No preview newer than stable" if known else "No preview published")}{devs}</div>')


def nightly(n: dict | None, now: dt.datetime) -> str:
    systems = (n or {}).get("systems") or {}
    last = (n or {}).get("last")
    if not systems:
        return ('<p class="ci-stamp" id="st-nightly-stamp">The nightly run has not run yet. It tests dev on Linux, macOS '
                'and Windows every night once it is part of a release.</p>')
    rows = []
    for key, name in SYSTEMS:
        s = systems.get(key)
        if not s:
            rows.append(f'<tr><th scope="row">{name}</th><td colspan="2"><div class="ci-cell err"><b>No run yet</b>'
                        '<span></span></div></td><td></td></tr>')
            continue
        a = age_days(s.get("date"), now)
        stale = a is None or a >= STALE_DAYS["nightly"]
        commit = _e(str(s.get("commit") or "")[:7])
        link = f'<a href="{_e(s.get("run_url"))}">{commit}</a>' if s.get("run_url") else commit
        rows.append(f'<tr><th scope="row">{name}</th><td>{cell(s.get("unit"), s.get("date"), stale)}</td>'
                    f'<td>{cell(s.get("journeys"), s.get("date"), stale)}</td><td><span class="fine">{_e(s.get("version"))} · {link}</span></td></tr>')
    txt = f"Last run {_e(_day((last or {}).get('date')))}: <b>{_e((last or {}).get('result') or '—')}</b>"
    a = age_days((last or {}).get("date"), now)
    if a is None or a >= STALE_DAYS["nightly"]:
        txt += f" · no nightly run for {a if a is not None else '?'} days, so these are past results, not current ones"
    return (f'<p class="ci-stamp" id="st-nightly-stamp">{txt}</p>'
            '<div class="ci-scroll" tabindex="0" role="region" aria-label="The last nightly run per system">'
            '<table class="ci-matrix"><thead><tr><th scope="col">System</th><th scope="col">Unit suite</th>'
            '<th scope="col">Interface journeys</th><th scope="col">Version · commit</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def compat(c: dict | None, now: dt.datetime) -> str:
    if not c:
        return ('<p class="ci-stamp" id="st-compat-stamp">The compatibility watch has not published results yet. '
                '<a href="../compat/">Compatibility</a> shows the pinned versions.</p>')
    a = age_days(c.get("date"), now)
    stale = a is None or a >= STALE_DAYS["compat"]
    txt = f"Checked {_e(_day(c.get('date')))}"
    if stale:
        txt += f" · the watch has not run for {a if a is not None else '?'} days, so these are past results"
    rows = []
    for app, k in sorted((c.get("apps") or {}).items(), key=lambda kv: (kv[0] != "dev", kv[0])):
        bad = k.get("not_working", 0)
        rows.append(f'<tr><th scope="row">Form Studio {_e(app)}</th>'
                    f'<td><div class="ci-cell ok{" stale" if stale else ""}"><b>{int(k.get("works", 0))} work</b><span></span></div></td>'
                    f'<td><div class="ci-cell {"bad" if bad else "ok"}{" stale" if stale else ""}"><b>{int(bad)} not working</b><span></span></div></td>'
                    f'<td><div class="ci-cell warn"><b>{int(k.get("untested", 0))} not tested</b><span></span></div></td></tr>')
    return (f'<p class="ci-stamp" id="st-compat-stamp">{txt} · <a href="../compat/">every module and platform</a></p>'
            '<div class="ci-scroll" tabindex="0" role="region" aria-label="Compatibility per Form Studio version">'
            '<table class="ci-matrix"><thead><tr><th scope="col">Version</th><th scope="col">Works</th>'
            '<th scope="col">Not working</th><th scope="col">Not tested</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def mirror(m: dict | None, now: dt.datetime) -> str:
    if not m:
        return ('<p class="ci-stamp" id="st-mirror-stamp">The weekly mirror check has not run yet. It runs once it is '
                'part of a release.</p>')
    a = age_days(m.get("date"), now)
    stale = a is None or a >= STALE_DAYS["mirror"]
    res = str(m.get("result") or "")
    txt = f"Checked {_e(_day(m.get('date')))}"
    if stale:
        txt += f" · not checked for {a if a is not None else '?'} days, so this is a past result"
    n_res, n_all = int(m.get("resolved") or 0), int(m.get("assets") or 0)
    n_ok, n_smp = int(m.get("verified") or 0), int(m.get("sampled") or 0)
    parts = [("Files resolve", f"{n_res} of {n_all}", n_all > 0 and n_res == n_all),
             ("Sampled and hashed", f"{n_ok} of {n_smp} match", n_smp > 0 and n_ok == n_smp),
             ("Modules index", "readable" if m.get("index") == "ok" else "a problem", m.get("index") == "ok"),
             ("Compatibility list", "matches its checksum" if m.get("compat") == "ok" else "a problem",
              m.get("compat") == "ok")]
    cells = "".join(f'<div class="ci-cell {"ok" if ok else "bad"}{" stale" if stale else ""}">'
                    f'<b>{_e(v)}</b><span>{_e(k)}</span></div>' for k, v, ok in parts)
    return f'<p class="ci-stamp" id="st-mirror-stamp">{txt}: <b>{_e(res or "—")}</b></p><div class="st-mirror">{cells}</div>'


def render(doc: dict | None, now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now(dt.timezone.utc)
    doc = doc or {}
    gen = _e(_day(doc.get("generated"))) if doc else ""
    head = (f'<p class="ci-stamp" id="st-generated">Published data as of {gen}.</p>' if gen else
            '<p class="ci-stamp" id="st-generated">No status data was published with this build.</p>')
    return "\n".join([
        head,
        card("versions", "Versions", versions(doc.get("versions"))),
        card("nightly", "Nightly tests of dev", nightly(doc.get("nightly"), now)),
        card("compat", "Compatibility", compat(doc.get("compat"), now)),
        card("mirror", "Modules mirror", mirror(doc.get("mirror"), now))])


def card(key: str, title: str, body: str) -> str:
    """One part of the page as one card; a part with nothing published yet says so in one line (site/js/status.js
    draws the same)."""
    empty = not any(m in body for m in ("<table", "st-mirror", "ci-versions"))
    return (f'<section class="st-card{" empty" if empty else ""}" aria-labelledby="{key}">'
            f'<h2 class="ci-sub" id="{key}">{title}</h2>{body}</section>')


def load(site: Path) -> dict | None:
    try:
        d = json.loads((site / "status" / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and int(d.get("schema", 0) or 0) >= 1 else None


def stamp(site: Path, now: dt.datetime | None = None) -> bool:
    page = site / "status" / "index.html"
    text = page.read_text(encoding="utf-8")
    body = render(load(site), now)
    new = re.sub(r"<!--status-->.*?<!--/status-->", lambda _m: f"<!--status-->\n{body}\n<!--/status-->", text,
                 count=1, flags=re.S)
    if new != text:
        page.write_text(new, encoding="utf-8")
        return True
    return False
