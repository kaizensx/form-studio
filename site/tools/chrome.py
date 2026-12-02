"""The website's shared chrome: one navigation bar and one footer for every page. Standard library only.

site/build.py writes them into the generated docs pages and stamps them into the hand-written pages between
<!--nav-->...<!--/nav--> and <!--foot-->...<!--/foot-->, so every page carries the same menu. site/tools/check_site.py
fails when a page's copy differs from what this module produces.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = "https://github.com/kaizensx/form-studio"
SPONSOR = "https://github.com/sponsors/kaizensx"
# Cloudflare Web Analytics for the site: cookieless, no consent banner, aggregates only (docs/PRIVACY.md). The token is
# public by design (every page carries it). Empty: no beacon, and no request to another host at all.
WEB_ANALYTICS_TOKEN = "7a0fd7ab26464893928f41a7b0e842fc"
BEACON_SRC = "https://static.cloudflareinsights.com/beacon.min.js"


def beacon() -> str:
    """The Web Analytics beacon, at the end of every page's footer block."""
    if not WEB_ANALYTICS_TOKEN:
        return ""
    return f"""\n<script defer src="{BEACON_SRC}" data-cf-beacon='{{"token": "{WEB_ANALYTICS_TOKEN}"}}'></script>"""

# key, label, path from the site root; a list instead of a path is a group (a menu in the bar, a section in the sheet)
LINKS = [
    ("drawing", "Drawing", "#drawing"),
    ("showcase", "Showcase", "showcase/"),
    ("demos", "See it work", "#demos"),
    ("capabilities", "Capabilities", "#capabilities"),
    ("agent", "Agents", "#agent"),
    ("docs", "Docs", "docs/"),
]

ICONS = """<svg width="0" height="0" style="position:absolute" aria-hidden="true" focusable="false"><defs>
<symbol id="ic-sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6"/></symbol>
<symbol id="ic-chev" viewBox="0 0 24 24"><path d="M6.5 9.5l5.5 5.5 5.5-5.5"/></symbol>
<symbol id="ic-moon" viewBox="0 0 24 24"><path d="M19.5 14.5A8 8 0 019.5 4.5a8 8 0 1010 10z"/></symbol>
<symbol id="ic-gh" viewBox="0 0 24 24"><path d="M9 19c-4 1.3-4-2-6-2.5m12 4.5v-3.4a3 3 0 00-.8-2.3c2.7-.3 5.5-1.3 5.5-6a4.6 4.6 0 00-1.3-3.2 4.3 4.3 0 00-.1-3.2s-1-.3-3.4 1.3a11.6 11.6 0 00-6 0C6.5 2.6 5.5 2.9 5.5 2.9a4.3 4.3 0 00-.1 3.2A4.6 4.6 0 004 9.3c0 4.6 2.8 5.6 5.5 6a3 3 0 00-.8 2.3V21"/></symbol>
<symbol id="ic-heart" viewBox="0 0 24 24"><path d="M12 20s-7.5-4.6-9.2-9.3C1.7 7.6 3.8 4.5 7 4.5c2 0 3.6 1.2 5 3 1.4-1.8 3-3 5-3 3.2 0 5.3 3.1 4.2 6.2C19.5 15.4 12 20 12 20z"/></symbol>
<symbol id="ic-dc" viewBox="0 0 24 24"><path d="M8.5 7.5a12 12 0 017 0M7 17c3 1.3 7 1.3 10 0M8.6 4.8A16 16 0 004.5 6.5C2.8 9.4 2 12.5 2.3 16.2a15.6 15.6 0 004.8 2.3l1.1-1.9M15.4 4.8a16 16 0 014.1 1.7c1.7 2.9 2.5 6 2.2 9.7a15.6 15.6 0 01-4.8 2.3l-1.1-1.9"/><circle cx="9" cy="12.5" r="1.2"/><circle cx="15" cy="12.5" r="1.2"/></symbol>
</defs></svg>"""


MOVING_EXT = (".gif", ".mp4", ".webm", ".mov", ".m4v", ".ogv", ".apng")


def is_moving(name: str, data: bytes) -> bool:
    """True for video, GIF and animated WebP or PNG. The website never shows them: the app is drawn in code."""
    low = name.lower()
    if low.endswith(MOVING_EXT):
        return True
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return b"ANIM" in data[12:4096]
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return b"acTL" in data[:4096]
    return False


def _href(prefix: str, path: str) -> str:
    if path.startswith("#"):
        return f"{prefix or './'}{path}"
    return f"{prefix}{path}"


def lockup(prefix: str, animated: bool = False) -> str:
    """The Matriz lockup (brand/lockup*.svg, brand/ROLLOUT.md), dark and light. On the home page the nav plays the
    reveal (brand/animated-lockup*.svg); where motion is reduced, and on every other page, it is the still lockup."""
    def one(cls, name, alt):
        still = f'<img class="{cls}" src="{prefix}assets/{name}.svg" alt="{alt}" width="115" height="24">'
        if not animated:
            return still
        return (f'<picture class="{cls}"><source media="(prefers-reduced-motion: reduce)" srcset="{prefix}assets/{name}.svg">'
                f'<img src="{prefix}assets/animated-{name}.svg" alt="{alt}" width="115" height="24"></picture>')
    return one("lk-d", "lockup", "Form Studio") + one("lk-l", "lockup-light", "")


def nav(prefix: str, current: str = "", animated: bool = False) -> str:
    """The top bar. prefix leads from the page to the site root ("" at the root, "../" one level down)."""
    cur = ' aria-current="page"'

    def link(key, label, path):
        return f'<li><a href="{_href(prefix, path)}"{cur if key == current else ""}>{label}</a></li>'

    items, sheet = "", ""
    for key, label, path in LINKS:
        if isinstance(path, list):
            inner = "".join(link(*sub) for sub in path)
            here = ' data-current="1"' if any(sub[0] == current for sub in path) else ""
            items += (f'<li class="grp"{here}><button type="button" class="grp-btn" aria-expanded="false" '
                      f'aria-controls="grp-{key}">{label}<svg class="ic chev" aria-hidden="true"><use href="#ic-chev"/></svg></button>'
                      f'<ul class="grp-menu" id="grp-{key}">{inner}</ul></li>')
            sheet += f'<li class="grp-cap"><span>{label}</span><ul>{inner}</ul></li>'
        else:
            items += link(key, label, path)
            sheet += link(key, label, path)
    home = prefix or "./"
    return f"""<!--nav-->
{ICONS}
<a class="skip" href="#main">Skip to content</a>
<header class="nav" id="nav">
  <div class="wrap">
    <a class="brand" href="{home}">{lockup(prefix, animated)}</a>
    <nav class="nav-links" aria-label="Site"><ul>{items}</ul></nav>
    <div class="end">
      <button class="theme" type="button" id="theme" aria-label="Switch between light and dark"><svg class="ic sun" aria-hidden="true"><use href="#ic-sun"/></svg><svg class="ic moon" aria-hidden="true"><use href="#ic-moon"/></svg></button>
      <a class="gh" href="https://discord.gg/b6ZgyndkmS"><svg class="ic" aria-hidden="true"><use href="#ic-dc"/></svg><span>Discord</span></a>
      <a class="gh" href="{REPO}"><svg class="ic" aria-hidden="true"><use href="#ic-gh"/></svg><span>GitHub</span></a>
      <a class="btn primary small dl-btn" href="{home}#download">Download</a>
      <button class="menu-btn" type="button" id="menu-btn" aria-expanded="false" aria-controls="menu" aria-label="Menu"><i></i><i></i></button>
    </div>
  </div>
  <div class="menu" id="menu" hidden>
    <ul>{sheet}<li><a href="https://discord.gg/b6ZgyndkmS">Discord</a></li><li><a href="{REPO}">GitHub</a></li><li><a href="{SPONSOR}">Sponsor</a></li></ul>
  </div>
  <span class="scrolled-bar" id="scroll-bar" aria-hidden="true"></span>
</header>
<!--/nav-->"""


def foot(prefix: str) -> str:
    home = prefix or "./"
    return f"""<!--foot-->
<footer class="foot">
  <div class="wrap">
    <div class="foot-top">
      <div class="foot-brand">
        <a class="brand" href="{home}">{lockup(prefix)}</a>
        <p>Describe a part, get editable CAD. Open source, AGPL-3.0 licence.</p>
      </div>
      <nav aria-label="Product"><span class="cap">Product</span><a href="{home}#top">Overview</a><a href="{home}#drawing">Drawing</a><a href="{prefix}showcase/">Showcase</a><a href="{home}#designs">Designs</a><a href="{home}#demos">See it work</a><a href="{home}#capabilities">Capabilities</a><a href="{home}#agent">Agents</a><a href="{home}#download">Download</a><a href="{home}#faq">Questions</a></nav>
      <nav aria-label="Measured"><span class="cap">Measured</span><a href="{prefix}measure/">How we measure</a><a href="{prefix}benchmarks.html">Benchmarks</a><a href="{prefix}bench/">Build timings</a><a href="{prefix}compat/">Compatibility</a><a href="{prefix}status/">Status</a></nav>
      <nav aria-label="Docs"><span class="cap">Docs</span><a href="{prefix}docs/features.html">Features</a><a href="{prefix}docs/app.html">The app</a><a href="{prefix}docs/cli.html">Command line</a><a href="{prefix}docs/mcp.html">MCP tools</a><a href="{prefix}docs/changelog.html">Changelog</a></nav>
      <nav aria-label="Community"><span class="cap">Community</span><a class="sponsor" href="{SPONSOR}"><svg class="ic" aria-hidden="true"><use href="#ic-heart"/></svg>Sponsor</a><a href="https://discord.gg/b6ZgyndkmS">Discord</a><a href="{REPO}/discussions">Discussions</a><a href="{REPO}/issues/new/choose">Report an issue</a><a href="{REPO}/blob/main/CONTRIBUTING.md">Contributing</a></nav>
    </div>
    <p class="foot-note">{"No cookies or trackers. Visits are counted by Cloudflare Web Analytics, cookieless and in aggregate." if WEB_ANALYTICS_TOKEN else "No cookies, trackers or third-party requests."} Form Studio runs on your computer and never uploads your files or sends them to a machine on its own.</p>
    <p class="foot-note"><a href="{prefix}docs/privacy.html">Privacy</a> · <a href="{REPO}/blob/main/THIRD_PARTY_NOTICES.md">Open-source licences</a></p>
  </div>
</footer>{beacon()}
<!--/foot-->"""


# hand-written pages: path from site/, prefix to the root, current nav key
STAMPED = [
    ("index.html", "", ""),
    ("showcase/index.html", "../", "showcase"),
    ("compat/index.html", "../", "compat"),
    ("status/index.html", "../", "status"),
    ("bench/index.html", "../", "bench"),
    ("measure/index.html", "../", "measure"),
    ("benchmarks.html", "", ""),               # written by form bench publish (form/bench/publish.py)
    ("404.html", "", ""),                       # served from any path, with <base href="/form-studio/">
]


def expected(rel: str) -> tuple[str, str] | None:
    for path, prefix, cur in STAMPED:
        if path == rel:
            return nav(prefix, cur, path == "index.html"), foot(prefix)
    return None


def page_assets(text: str, prefix: str) -> str:
    """Every page but the home page carries the shared page language: css/pages.css after its own sheets and
    js/page.js (the nav, and the quiet motion)."""
    css = f'<link rel="stylesheet" href="{prefix}css/pages.css">'
    js = f'<script type="module" src="{prefix}js/page.js"></script>'
    for tag in (css, js):
        # a tag counts once, with or without the version site/tools/versions.py stamps into it; copies are removed
        pat = re.compile(re.escape(tag).replace(r"\.css", r"\.css(?:\?v=[0-9a-f]{8})?").replace(r"\.js", r"\.js(?:\?v=[0-9a-f]{8})?") + r"\n?")
        found = pat.findall(text)
        if not found:
            text = text.replace("</head>", f"{tag}\n</head>", 1)
        elif len(found) > 1:
            first = text.find(found[0]) + len(found[0])
            text = text[:first] + pat.sub("", text[first:])
    return text


def stamp(site: Path) -> list[str]:
    """Write the shared nav and footer into each hand-written page. Returns the pages it changed."""
    changed = []
    for path, prefix, cur in STAMPED:
        f = site / path
        text = f.read_text(encoding="utf-8")
        new = re.sub(r"<!--nav-->.*?<!--/nav-->", lambda _m: nav(prefix, cur, path == "index.html"), text, count=1, flags=re.S)
        new = re.sub(r"<!--foot-->.*?<!--/foot-->", lambda _m: foot(prefix), new, count=1, flags=re.S)
        if path != "index.html":
            new = page_assets(new, prefix)
        if new != text:
            f.write_text(new, encoding="utf-8")
            changed.append(path)
    return changed
