"""Build the /docs pages of the Form Studio website from the repository's markdown.

    python site/build.py            (needs the `markdown` package: pip install markdown)

Reads the markdown listed in PAGES and writes site/docs/*.html, site/sitemap.xml and site/robots.txt. The home
page, How we measure, Build timings, Compatibility and Status are hand-written; only their shared nav and footer are stamped (and, on
Compatibility, the modules section from site/compat/programs.json: site/tools/compat_programs.py; on Status, everything
below the heading from site/status/status.json: site/tools/status_page.py). The GitHub Pages workflow runs this before it
uploads site/.
"""
from __future__ import annotations

import datetime as _dt
import html
import posixpath
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import chrome  # noqa: E402  the shared nav and footer

try:
    import markdown
except ImportError:                                    # pragma: no cover
    sys.exit("site/build.py needs the 'markdown' package. Install it with: pip install markdown")

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
OUT = SITE / "docs"
BASE = "https://kaizensx.github.io/form-studio/"
REPO = "https://github.com/kaizensx/form-studio"
SPONSOR = "https://github.com/sponsors/kaizensx"

# slug, source, nav title, one line for the index
PAGES = [
    ("features", "docs/FEATURES.md", "Features", "Everything Form Studio does, from the first idea to editable CAD and the release."),
    ("app", "docs/APP.md", "The desktop app", "Install, the window, the four modes, keys and settings."),
    ("cli", "docs/CLI.md", "Command line", "Every form command, with its arguments."),
    ("mcp", "docs/MCP.md", "MCP tools", "Every tool an agent can call, generated from the server itself."),
    ("architecture", "docs/ARCHITECTURE.md", "Architecture", "The engine, the kernel worker, adapters, staleness and the fit model."),
    ("strength", "docs/STRENGTH.md", "Strength studies", "Stress, displacement and a safety factor with a stated error, and the verification table."),
    ("print-physics", "docs/PRINT_PHYSICS.md", "Print physics", "Orientation as a Pareto front, strength as printed with a layered material, and a warp-risk indicator, each number with how it is known."),
    ("optimisation", "docs/OPTIMISATION.md", "Inverse design and topology", "A Pareto front of variants each built and solved, and topology optimisation written back as features, with the verification."),
    ("cost", "docs/COST.md", "Cost per process", "Printing, CNC, moulding, sheet metal and bought parts from sourced, dated rates, with quantity curves and crossovers."),
    ("tolerances", "docs/TOLERANCES.md", "Tolerance stack-up", "The loop found through the mates; worst case, RSS, Monte Carlo and temperature, each tolerance with its source."),
    ("lattices", "docs/LATTICES.md", "Lattices and TPMS", "Strut lattices and TPMS infill in a region with a skin: B-rep or mesh and why, density, stiffness by scaling law, printability."),
    ("photo-and-linkages", "docs/PHOTO_AND_LINKAGES.md", "Photo and linkage starts", "A dimensioned profile from a photo with a reference object, and four-bar synthesis checked by simulation."),
    ("setup", "docs/SETUP_AND_UPDATES.md", "Setup and updates", "What this computer has and needs, modules from Form Studio's own mirror, health checks, offline installs and app updates."),
    ("calculators", "docs/CALCULATORS.md", "Engineering calculators", "Snap fits, springs, bolted joints, gears, cams and fits sized from a standard's equations, and written as the part."),
    ("manufacturability", "docs/MANUFACTURABILITY.md", "Manufacturability", "CNC, moulding and printing checks per face, with fixes that are proved by checking again."),
    ("cam", "docs/CAM.md", "CNC toolpaths", "3-axis toolpaths and G-code, read back and run on a stock model that measures gouge and leftover."),
    ("sheet-metal", "docs/SHEET_METAL.md", "Sheet metal", "Flanges, hems and reliefs, a flat pattern proved by folding back, and a cut service's dated rules."),
    ("textures", "docs/TEXTURES.md", "Textures", "Displacement textures as one feature with two parameters, on a design or on any mesh, audited closed."),
    ("meshing", "docs/MESHING.md", "Process meshes", "Watertight, sliver-free meshes of the solid at a target edge length, with their quality numbers."),
    ("scan-check", "docs/SCAN_CHECK.md", "Scan check", "A 3D scan of the made part against the design: deviation, regions, fits and uncertainties."),
    ("parts-catalogue", "docs/PARTS_CATALOGUE.md", "Parts catalogue", "Maker hardware from the makers' own drawings, placed on a picked hole with its mating cut."),
    ("makers", "docs/MAKERS.md", "Makers' generators", "Name tags, lithophanes, bins, knobs, hooks, boxes, jars and gears in one click, still editable."),
    ("boards", "docs/BOARDS.md", "Boards", "Enclosures made around a circuit board and proved to fit, and the board itself on its own files."),
    ("verification", "docs/VERIFICATION.md", "Compatibility", "Platforms, agents, programs and slicers, and what CI exercises."),
    ("changelog", "CHANGELOG.md", "Changelog", "What each release brings, from 1.0.0 on."),
    ("releasing", "docs/RELEASING.md", "Releases", "One release line from main, patch releases, and how versions are numbered."),
    ("privacy", "docs/PRIVACY.md", "Privacy", "Opt-in usage statistics and crash reports: what is sent and why, what never is, 12-month retention in the EU, deletion."),
    ("bench-recon", "docs/RECON_BENCH.md", "Bench: mesh to CAD", "Mesh to editable CAD on synthetic parts: B-rep share, editable share, deviation and time."),
    ("bench-creation", "docs/CREATION_BENCH.md", "Bench: refinement", "Twenty-two creation briefs with design refinement on and off."),
    ("bench-game", "docs/GAME_BENCH.md", "Bench: game assets", "Six game-asset briefs and a control: validation, levels of detail and the visual rubric."),
]
BY_SOURCE = {src: slug for slug, src, _, _ in PAGES}
# the sections of the docs menu; a page not named here is listed under "More"
GROUPS = [
    ("Start", ["features", "app", "setup"]),
    ("Agents", ["cli", "mcp"]),
    ("Engines", ["strength", "calculators", "manufacturability", "cam", "sheet-metal", "print-physics", "optimisation", "cost",
                 "tolerances", "lattices", "textures", "meshing", "scan-check", "photo-and-linkages"]),
    ("Parts", ["parts-catalogue", "makers", "boards"]),
    ("Project", ["architecture", "verification", "changelog", "releasing", "privacy"]),
    ("Benchmarks", ["bench-recon", "bench-creation", "bench-game"]),
]


def group_of(slug: str) -> str:
    return next((name for name, slugs in GROUPS if slug in slugs), "More")


def ordered() -> list[tuple[str, list[tuple]]]:
    """The pages by section, in the menu's order (unknown pages last, in PAGES order)."""
    out = []
    for name in [g for g, _ in GROUPS] + ["More"]:
        rows = [p for p in PAGES if group_of(p[0]) == name]
        if name != "More":
            rows.sort(key=lambda p: dict(GROUPS)[name].index(p[0]))
        if rows:
            out.append((name, rows))
    return out
PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Form Studio docs</title>
<meta name="description" content="{desc}">
<meta name="theme-color" content="#1c1d20" media="(prefers-color-scheme: dark)">
<meta name="theme-color" content="#eeece8" media="(prefers-color-scheme: light)">
<link rel="canonical" href="{base}docs/{file}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Form Studio">
<meta property="og:title" content="{title} · Form Studio docs">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="{base}assets/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="../favicon.ico" sizes="48x48">
<link rel="icon" type="image/svg+xml" href="../assets/favicon.svg">
<link rel="icon" type="image/png" href="../assets/favicon.png">
<link rel="apple-touch-icon" href="../assets/apple-touch-icon.png">
<link rel="manifest" href="../manifest.webmanifest">
<link rel="preload" href="../fonts/Geist.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="../css/site.css">
<link rel="stylesheet" href="../css/docs.css">
<link rel="stylesheet" href="../css/pages.css">
<script>document.documentElement.classList.add("js");try{{var t=localStorage.getItem("theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}}catch(e){{}}</script>
<script type="module" src="../js/page.js"></script>
<script type="module" src="../js/docs.js"></script>
</head>
<body>
{navhtml}
<div class="wrap docs">
  <nav class="docs-nav" aria-label="Docs">
    <label class="docs-search"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></svg><input type="search" id="docs-q" placeholder="Search the docs" aria-label="Search the docs" aria-controls="docs-results" autocomplete="off" spellcheck="false"><kbd aria-hidden="true">/</kbd></label>
    <ul class="docs-results" id="docs-results" hidden></ul>
    <details class="dn" open><summary><span class="cap">Docs</span><b>{title}</b></summary>
{nav}
    </details>
  </nav>
  <main id="main" class="docs-main">
    <p class="crumbs"><a href="./">Docs</a><span aria-hidden="true">/</span>{group}</p>
    <article class="prose">
{body}
    </article>
{pager}
    <p class="docs-sponsor"><svg class="ic" aria-hidden="true"><use href="#ic-heart"/></svg>Form Studio is free and open source. <a href="https://github.com/sponsors/kaizensx">Sponsor the work</a></p>
  </main>
  <aside class="toc" aria-label="On this page">
{toc}
    {src}
  </aside>
</div>
{foothtml}
</body>
</html>
"""


NAVHTML = chrome.nav("../", "docs")
FOOTHTML = chrome.foot("../")


def nav(current: str) -> str:
    cur = lambda slug: ' aria-current="page"' if slug == current else ""
    out = [f'      <ul><li><a href="./"{cur("index")}>Overview</a></li></ul>']
    for name, rows in ordered():
        items = "".join(f'<li><a href="{slug}.html"{cur(slug)}>{html.escape(title)}</a></li>' for slug, _, title, _ in rows)
        out.append(f'      <p class="grp">{name}</p><ul>{items}</ul>')
    return "\n".join(out)


def toc(tokens: list) -> str:
    """On this page: the second-level headings, with the third level under the current one's."""
    rows = []
    for t in tokens:
        for h in t.get("children", []) if t.get("level") == 1 else [t]:
            if h.get("level") != 2:
                continue
            rows.append(f'<li><a href="#{h["id"]}">{h["name"]}</a></li>')
    if len(rows) < 2:
        return ""
    return f'    <p class="cap">On this page</p>\n    <ol>{"".join(rows)}</ol>'


def pager(slug: str) -> str:
    flat = [p for _, rows in ordered() for p in rows]
    i = next((k for k, p in enumerate(flat) if p[0] == slug), None)
    if i is None:
        return ""
    prev = flat[i - 1] if i > 0 else None
    nxt = flat[i + 1] if i + 1 < len(flat) else None
    cell = lambda p, cls, word: (f'<a class="{cls}" href="{p[0]}.html"><span>{word}</span><b>{html.escape(p[2])}</b></a>' if p else "<span></span>")
    return f'    <nav class="pager" aria-label="Next and previous">{cell(prev, "prev", "Previous")}{cell(nxt, "next", "Next")}</nav>'


def headings(body: str) -> str:
    """A link on each section heading, shown on hover and focus."""
    return re.sub(r'<(h[23]) id="([^"]+)">(.*?)</\1>',
                  lambda m: f'<{m.group(1)} id="{m.group(2)}">{m.group(3)}<a class="h-link" href="#{m.group(2)}" aria-label="Link to this section">#</a></{m.group(1)}>', body)


def image_size(f: Path) -> tuple[int, int] | None:
    """Width and height of a PNG, GIF or WebP file, from its header (standard library only)."""
    b = f.read_bytes()[:40]
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return int.from_bytes(b[6:8], "little"), int.from_bytes(b[8:10], "little")
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        kind = b[12:16]
        if kind == b"VP8X":
            return 1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little")
        if kind == b"VP8 ":
            return int.from_bytes(b[26:28], "little") & 0x3FFF, int.from_bytes(b[28:30], "little") & 0x3FFF
        if kind == b"VP8L":
            v = int.from_bytes(b[21:25], "little")
            return (v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1
    return None


def is_moving(f: Path) -> bool:
    """A video, a GIF or an animated WebP: the website draws the app in code instead (see site/tools/check_site.py)."""
    return chrome.is_moving(f.name, f.read_bytes())


# screenshots that still show the old app (the five-stage window, or the old F mark before the Matriz): the site leaves
# them out until docs/images has them retaken in the current window (site/assets/README.md lists them)
OLD_UI = {"app-fit.webp", "app-measure.webp", "release.webp", "print-sim.webp"}         # the five-stage window


def label_cells(m: re.Match) -> str:
    """Each cell carries its column's name (data-label), so a phone can show a table as stacked rows (pages.css)."""
    t = m.group(0)
    heads = [re.sub(r"<[^>]+>", "", h).strip() for h in re.findall(r"<th[^>]*>(.*?)</th>", t.split("</thead>")[0], re.S)]
    if not heads or "</thead>" not in t:
        return t
    head, rest = t.split("</thead>", 1)

    def row(r: re.Match) -> str:
        i = iter(heads)
        return re.sub(r"<td(\s[^>]*)?>", lambda c: f'<td data-label="{html.escape(next(i, ""), quote=True)}"{c.group(1) or ""}>', r.group(0))
    return head + "</thead>" + re.sub(r"<tr>.*?</tr>", row, rest, flags=re.S)


def rewrite(body: str, source: str) -> str:
    """Point relative links at the generated pages or at GitHub, and copy local images next to the pages."""
    here = posixpath.dirname(source)

    def link(m: re.Match) -> str:
        attr, url = m.group(1), m.group(2)
        if re.match(r"^(?:[a-z][a-z0-9+.-]*:|#|//)", url, re.I):
            return m.group(0)
        path, _, frag = url.partition("#")
        target = posixpath.normpath(posixpath.join(here, path)) if path else source
        frag = "#" + frag if frag else ""
        if attr == "src":
            f = ROOT / target
            if f.name in OLD_UI:
                return 'src="" data-moving'           # an old app layout: left out until it is retaken
            if f.is_file() and is_moving(f):
                return 'src="" data-moving'           # removed below: the website shows no animated images or video
            if f.is_file():
                (OUT / "media").mkdir(parents=True, exist_ok=True)
                shutil.copy(f, OUT / "media" / f.name)
                wh = image_size(f)
                size = f' width="{wh[0]}" height="{wh[1]}"' if wh else ""
                return f'src="media/{f.name}"{size} loading="lazy" decoding="async"'
            return f'src="{REPO}/raw/main/{target}"'
        if target in BY_SOURCE:
            return f'href="{BY_SOURCE[target]}.html{frag}"'
        kind = "tree" if (ROOT / target).is_dir() else "blob"
        return f'href="{REPO}/{kind}/main/{target}{frag}"'

    body = re.sub(r'\b(href|src)="([^"]+)"', link, body)
    body = re.sub(r"<(?:img|video|source)\b[^>]*\bdata-moving\b[^>]*>", "", body)
    body = re.sub(r"<p>\s*</p>", "", body)
    body = re.sub(r"<table>.*?</table>", label_cells, body, flags=re.S)
    body = re.sub(r"<table>", '<div class="tablewrap"><table>', body)
    body = body.replace("</table>", "</table></div>")
    # code blocks: a header with the language and a copy button (site/js/docs.js turns it on)
    head = lambda lang: (f'<div class="code"><div class="code-h"><span>{lang}</span>'
                         '<button type="button" class="copy" hidden>Copy</button></div><pre tabindex="0"><code>')
    body = re.sub(r'<pre><code class="language-([\w-]+)">', lambda m: head({"sh": "shell", "bash": "shell", "console": "shell"}.get(m.group(1), m.group(1))), body)
    body = body.replace("<pre><code>", head(""))
    body = body.replace("</code></pre>", "</code></pre></div>")

    # every code block shows in full at the column's width (no sideways scroll on a desk):
    # - shell: each command with its comment in two columns; a long command wraps with a hanging indent, a long
    #   comment wraps under itself
    # - text that reads as prose (the MCP server's instructions): paragraphs and lists, hard-wrapped lines joined
    # - a drawing made of box lines: its lines kept, the type sized so the longest line fits the column
    # - anything else: soft-wrapped with a hanging indent
    # The copy button copies the block's original text (data-copy).
    def block(m: re.Match) -> str:
        head, inner = m.group(1), m.group(2)
        code = html.unescape(re.sub(r"<[^>]+>", "", inner))
        lang = (re.search(r"<span>([^<]*)</span>", head) or [None, ""])[1]
        copy = f' data-copy="{html.escape(code, quote=True)}"'
        lines = code.split("\n")
        drawing = re.search(r"[+|][-=]{3,}|[-=]{3,}[+|]|[│─┌┐└┘├┤┬┴┼]", code) or sum(ln.count("|") >= 2 for ln in lines) >= 3
        if drawing:
            longest = max(len(ln) for ln in lines)          # pages.css sizes the type so this many columns fit
            return head.replace('<div class="code">', f'<div class="code drawing" style="--cols:{max(longest, 1)}"{copy}>', 1) + inner + m.group(3)
        if lang == "shell":
            rows = []
            for ln in lines:
                c = re.match(r"^(.*?\S)(\s{2,})(#.*)$", ln)
                if c:
                    rows.append(f'<span class="cmd">{html.escape(c.group(1))}</span><span class="cmt">{html.escape(c.group(3))}</span>')
                else:
                    rows.append(f'<span class="cmd all">{html.escape(ln) or " "}</span>')
            return head.replace('<div class="code">', f'<div class="code shell"{copy}>', 1) + "".join(rows) + m.group(3)
        sentences = sum(bool(re.search(r"[a-z][.:;]( |$)", ln)) for ln in lines)
        if lang in ("", "text") and sentences >= max(3, len([x for x in lines if x.strip()]) * 0.3):
            out, para, items = [], [], []

            def flush():
                if para:
                    out.append("<p>" + html.escape(" ".join(para)) + "</p>")
                    para.clear()
                if items:
                    out.append("<ul>" + "".join("<li>" + html.escape(i) + "</li>" for i in items) + "</ul>")
                    items.clear()
            for ln in lines:
                t = ln.strip()
                if not t:
                    flush()
                elif t.startswith(("- ", "* ")):
                    if para:
                        flush()
                    items.append(t[2:])
                elif items and ln.startswith((" ", "\t")):
                    items[-1] += " " + t
                elif items:
                    flush()
                    para.append(t)
                else:
                    para.append(t)
            flush()
            return (head.replace('<div class="code">', f'<div class="code reflow"{copy}>', 1)
                    .replace('<pre tabindex="0"><code>', '<div class="reflow-body">', 1) + "".join(out) + "</div></div>")
        rows = "".join(f'<span class="ln">{html.escape(ln) or " "}</span>' for ln in lines)
        return head.replace('<div class="code">', f'<div class="code softwrap"{copy}>', 1) + rows + m.group(3)
    body = re.sub(r'(<div class="code">.*?<pre tabindex="0"><code>)(.*?)(</code></pre></div>)', block, body, flags=re.S)
    # the copy text rides in a hidden <code> inside the block, not in an attribute: it is code a reader copies, and
    # an attribute would carry it out of the code into the page's text (js/docs.js reads it back)
    body = re.sub(r'(<div class="code[^"]*"[^>]*?) data-copy="([^"]*)">',
                  lambda m: f'{m.group(1)}><code class="copy-src" hidden>{m.group(2)}</code>', body)
    return body


def render(text: str) -> tuple[str, list]:
    md = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists", "toc"], output_format="html")
    out = md.convert(text)
    return out, md.toc_tokens


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    urls = ["", "showcase/", "docs/", "measure/", "benchmarks.html", "status/"]
    index_rows = []                     # the docs search: each page's title and its headings, as the pages have them
    for slug, source, title, desc in PAGES:
        text = (ROOT / source).read_text(encoding="utf-8")
        out, tokens = render(text)
        body = headings(rewrite(out, source))
        src = (f'<p class="src"><a href="{REPO}/blob/main/{source}">Edit this page</a> · <a href="{REPO}/issues/new?template=6-docs.yml">Report a mistake</a></p>'
               f'<p class="src sponsor"><a href="{SPONSOR}"><svg class="ic" aria-hidden="true"><use href="#ic-heart"/></svg>Sponsor the work</a></p>')
        page = PAGE.format(title=html.escape(title), desc=html.escape(desc), file=f"{slug}.html", base=BASE, repo=REPO,
                           nav=nav(slug), src=src, body=body, navhtml=NAVHTML, foothtml=FOOTHTML, group=group_of(slug),
                           toc=toc(tokens), pager=pager(slug))
        (OUT / f"{slug}.html").write_text(page, encoding="utf-8")
        heads = []
        def walk(ts):
            for t in ts:
                if t.get("level") in (2, 3):
                    heads.append({"id": t["id"], "t": html.unescape(re.sub(r"<[^>]+>", "", t["name"]))})
                walk(t.get("children", []))
        walk(tokens)
        index_rows.append({"slug": slug, "title": title, "group": group_of(slug), "desc": desc, "h": heads})
        urls.append(f"docs/{slug}.html")
        print("docs", slug, "<-", source)

    sections = "\n".join(
        f'<h2 id="{name.lower()}">{name}</h2>\n<ul class="docs-index">'
        + "".join(f'<li><a href="{slug}.html"><b>{html.escape(title)}</b><span>{html.escape(desc)}</span></a></li>' for slug, _, title, desc in rows)
        + "</ul>" for name, rows in ordered())
    index = (f"<h1>Documentation</h1>\n<p class=\"lede\">How to use Form Studio, from the desktop app to the command line and the "
             f'MCP server. Spotted something wrong? <a href="{REPO}/issues/new?template=6-docs.yml">Tell us</a>.</p>\n'
             f'<div class="docs-start"><a href="features.html"><span class="cap">Start here</span><b>Features</b><span>Everything it does, from the first idea to the release.</span></a>'
             f'<a href="app.html#install"><span class="cap">Install</span><b>The desktop app</b><span>Download, first launch and the window.</span></a>'
             f'<a href="mcp.html"><span class="cap">For agents</span><b>MCP tools</b><span>Every tool, generated from the server.</span></a></div>\n{sections}')
    (OUT / "index.html").write_text(PAGE.format(title="Docs", desc="Form Studio documentation: features, the desktop app, the command line, MCP tools, architecture and compatibility.",
                                                file="", base=BASE, repo=REPO, nav=nav("index"), src="", body=index, navhtml=NAVHTML, foothtml=FOOTHTML,
                                                group="Overview", toc="", pager=""), encoding="utf-8")

    import json
    (OUT / "search.json").write_text(json.dumps(index_rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    today = _dt.date.today().isoformat()
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f"  <url><loc>{BASE}{u}</loc><lastmod>{today}</lastmod></url>" for u in urls]
    sm.append("</urlset>")
    (SITE / "sitemap.xml").write_text("\n".join(sm) + "\n", encoding="utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}sitemap.xml\n", encoding="utf-8")
    for page in chrome.stamp(SITE):
        print("nav and footer ->", page)
    import compat_programs                             # /compat/: the compatibility watch's verdicts (programs.json)
    if compat_programs.stamp(SITE):
        print("modules ->", "compat/index.html", "(from compat/programs.json)" if compat_programs.load(SITE) else
              "(the watch has not run: pinned versions only)")
    import status_page                                 # /status/: versions, nightly, compat, mirror (status.json)
    if status_page.stamp(SITE):
        print("status ->", "status/index.html", "(from status/status.json)" if status_page.load(SITE) else
              "(no status data: each part says it has not run)")
    import samples                                     # the samples' public numbers (append only)
    samples.update(SITE)
    import versions                                    # last: every sheet, script and asset URL carries its version
    print("version", versions.stamp(SITE), "-> every page, script and importmap")
    print("wrote", OUT, "and sitemap.xml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
