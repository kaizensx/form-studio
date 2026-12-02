"""Check the built website before it is published. Standard library only.

    python site/build.py && python site/tools/check_site.py

Fails (exit 1) when:
- a page links to a local file that does not exist, or to an #anchor that is not on the page
- an <img> has no alt text, or no width and height (layout shift)
- the exported data (site.json, toolpath.bin) does not match its own layout, or shows a slice the sample does not have
- a page asks another host for a script, a stylesheet, a font or an image (the one exception: the Web Analytics
  beacon in chrome.py, when its token is set)
- the first view is heavier than the budget
- the site holds a video, a GIF or an animated image (the app is drawn in code instead)
- a page's navigation bar or footer differs from the shared one in site/tools/chrome.py
"""
from __future__ import annotations

import json
import re
import os
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import versions  # noqa: E402  cache-busting versions on every sheet, script and asset
import chrome  # noqa: E402  the shared nav and footer, and what counts as moving media
BUDGET_FIRST_VIEW = 1_200_000        # bytes, uncompressed: page, CSS, fonts, scripts and the drawn app in the hero
FIRST_VIEW = ["index.html", "css/site.css", "css/home.css", "fonts/Geist.woff2", "fonts/GeistMono.woff2", "fonts/lucide-form.woff2",
              "assets/lockup.svg", "js/home.js", "js/nav.js", "js/theme.js", "js/motion.js", "js/data.js"]
# the hero's model loads after the page: three.js and the showcase gearbox, one mesh per (part, feature). Its gear
# teeth are most of the bytes (involute flanks on two rings and six planets), so the budget is the model's, stated here
HERO = "planetary-gearbox"
BUDGET_APP = 1_850_000
APP_VIEW = [f for f in ["js/hero.js", "js/showcase.js", "vendor/three.module.js", f"assets/showcase/{HERO}.json",
                        f"assets/showcase/{HERO}.glb"] if (SITE / f).exists()]
BUDGET_GLB = {f"{HERO}.glb": 1_000_000}           # every other showcase file loads when its section is near
BUDGET_GLB_OTHER = 1_500_000          # curved skins (headphones) tessellate finer; each loads only when its section is near


def showcase_errors() -> list[str]:
    """site/assets/showcase against its contract (site/assets/showcase/README.md)."""
    import struct
    errs, d = [], SITE / "assets" / "showcase"
    designs = [f for f in sorted(d.glob("*.json")) if f.name != "index.json" and not f.stem.endswith(("-drawing", "-variants"))]
    if not (d / f"{HERO}.json").exists():
        errs.append(f"assets/showcase: the hero's design {HERO}.json is missing")
    # the page's list of designs (site/tools/showcase_index.py): every export listed, one hero, the one budgeted here
    try:
        idx = json.loads((d / "index.json").read_text(encoding="utf-8"))
        listed = {x["slug"] for x in idx["designs"]}
        for f in designs:
            if f.stem not in listed:
                errs.append(f"assets/showcase/index.json: {f.stem} is exported but not listed (run site/tools/showcase_index.py)")
        for x in idx["designs"]:
            if not (d / x["json"]).exists():
                errs.append(f"assets/showcase/index.json: {x['slug']} is listed but {x['json']} is missing")
        heroes = [x["slug"] for x in idx["designs"] if "hero" in x.get("roles", [])]
        if heroes != [HERO]:
            errs.append(f"assets/showcase/index.json: the hero is {heroes}, check_site.py budgets {HERO}")
    except (OSError, ValueError, KeyError) as e:
        errs.append(f"assets/showcase/index.json: {e}")
    for f in designs:
        rel = f"assets/showcase/{f.name}"
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as e:
            errs.append(f"{rel}: {e}"); continue
        if m.get("schema") != 1:
            errs.append(f"{rel}: schema must be 1")
        for k in ("name", "rev", "glb", "parts", "features", "params"):
            if k not in m:
                errs.append(f"{rel}: no '{k}'")
        if any(k not in m for k in ("glb", "parts", "features")):
            continue
        glb = (d / m["glb"]).read_bytes() if (d / m["glb"]).exists() else b""
        if glb[:4] != b"glTF":
            errs.append(f"{rel}: {m['glb']} is missing or not a binary glTF file"); continue
        cap = BUDGET_GLB.get(m["glb"], BUDGET_GLB_OTHER)
        if len(glb) > cap:
            errs.append(f"assets/showcase/{m['glb']}: {len(glb):,} bytes, over the {cap:,} budget")
        jl = struct.unpack("<I", glb[12:16])[0]
        nodes = {n.get("name") for n in json.loads(glb[20:20 + jl])["nodes"]}
        parts = {p["id"] for p in m["parts"]}
        for p in m["parts"]:
            if len(p.get("explode", [])) != 3:
                errs.append(f"{rel}: part {p['id']} has no explode [x, y, z]")
        for i, ft in enumerate(m["features"]):
            if ft.get("n") != i + 1:
                errs.append(f"{rel}: feature {ft.get('id')}: n is {ft.get('n')}, expected {i + 1} (build order)")
            for n in ft.get("nodes", []):
                if n not in nodes:
                    errs.append(f"{rel}: feature {ft.get('id')}: node {n} is not in {m['glb']}")
                elif parts and n.split("/")[0] not in parts:
                    errs.append(f"{rel}: node {n} names a part the design does not have")
            if ft.get("labelled") and not (ft.get("text") and ft.get("values")):
                errs.append(f"{rel}: feature {ft.get('id')} is labelled but its text has no values")
        for key in ("drawing", "variants"):
            if m.get(key) and not (d / m[key]).exists():
                errs.append(f"{rel}: {key} file {m[key]} is missing")
        if m.get("drawing"):
            dw = json.loads((d / m["drawing"]).read_text(encoding="utf-8"))
            for k in ("schema", "size_mm", "views", "projection", "part", "rev", "svg"):
                if k not in dw:
                    errs.append(f"assets/showcase/{m['drawing']}: no '{k}'")
            if not (d / dw.get("svg", "")).is_file():
                errs.append(f"assets/showcase/{m['drawing']}: its svg is missing")
    return errs


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids, self.imgs, self.remote = [], set(), [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        for key in ("href", "src"):
            if a.get(key):
                self.links.append((tag, a[key]))
        if tag == "source" and a.get("srcset"):
            self.links.append((tag, a["srcset"].split()[0]))
        if tag == "img":
            self.imgs.append(a)
        if tag in ("script", "img", "source") or (tag == "link" and a.get("rel") in ("stylesheet", "preload", "icon")):
            url = a.get("src") or a.get("href") or ""
            if re.match(r"^(https?:)?//", url):
                self.remote.append(url)


def main() -> int:
    errors: list[str] = []
    pages = sorted(SITE.glob("*.html")) + sorted((SITE / "docs").glob("*.html"))
    pages += sorted((SITE / "compat").glob("*.html")) + sorted((SITE / "bench").glob("*.html")) + sorted((SITE / "measure").glob("*.html"))
    pages += sorted((SITE / "status").glob("*.html")) + sorted((SITE / "showcase").glob("*.html"))
    # the Status page's data, when the build has it: a status.json the page's readers understand (schema 1, add-only)
    st = SITE / "status" / "status.json"
    if st.exists():
        try:
            sd = json.loads(st.read_text(encoding="utf-8"))
            if not isinstance(sd, dict) or sd.get("schema") != 1 or not sd.get("generated"):
                errors.append("status/status.json: not schema 1 with a generated date")
        except ValueError as e:
            errors.append(f"status/status.json: not JSON ({e})")
    if not (SITE / "docs" / "index.html").exists():
        errors.append("site/docs is missing: run python site/build.py first")
    # the number of MCP tools on the home page is the one docs/MCP.md states (scripts/gen_mcp_docs.py writes it)
    m = re.search(r"^(\d+) tools\.", (SITE.parent / "docs" / "MCP.md").read_text(encoding="utf-8"), re.M)
    shown = re.search(r'id="why-tools"[^>]*>(\d+)<|data-count="(\d+)" id="why-tools"', (SITE / "index.html").read_text(encoding="utf-8"))
    if m and shown and (shown.group(1) or shown.group(2)) != m.group(1):
        errors.append(f"index.html says {shown.group(1) or shown.group(2)} MCP tools; docs/MCP.md says {m.group(1)}")
    facts = re.search(r'id="facts-tools">(\d+)<', (SITE / "index.html").read_text(encoding="utf-8"))
    if m and facts and facts.group(1) != m.group(1):
        errors.append(f"index.html's facts strip says {facts.group(1)} MCP tools; docs/MCP.md says {m.group(1)}")
    parsed = {}
    for f in pages:
        p = Page()
        p.feed(f.read_text(encoding="utf-8"))
        parsed[f] = p
    for f, p in parsed.items():
        rel = f.relative_to(SITE).as_posix()
        if rel == "404.html":
            continue                                   # served from any path, with <base href="/form-studio/">
        for tag, url in p.links:
            u = urlparse(url)
            if u.scheme or url.startswith("//"):
                continue
            target = f if not u.path else (f.parent / unquote(u.path)).resolve()
            if target.is_dir():
                target = target / "index.html"
            if not target.exists():
                errors.append(f"{rel}: <{tag}> points at a missing file: {url}")
            elif u.fragment and target in parsed and u.fragment not in parsed[target].ids:
                errors.append(f"{rel}: no element with id '{u.fragment}' for {url}")
        for img in p.imgs:
            src = img.get("src", "?")
            if "alt" not in img:
                errors.append(f"{rel}: image without alt text: {src}")
            if not (img.get("width") and img.get("height")):
                errors.append(f"{rel}: image without width and height: {src}")
        for url in p.remote:
            if url == chrome.BEACON_SRC and chrome.WEB_ANALYTICS_TOKEN:
                continue                               # the site's cookieless Web Analytics beacon (docs/PRIVACY.md)
            errors.append(f"{rel}: loads from another host: {url}")

    data = SITE / "assets" / "data"
    site = json.loads((data / "site.json").read_text(encoding="utf-8"))
    sample = site["sample"]
    tp = sample.get("toolpath")
    if bool(tp) != bool(sample.get("slice_meta")) or bool(tp) != (data / "toolpath.bin").exists():
        errors.append("site.json: a toolpath is published only with a slice, and toolpath.bin only with both")
    if tp and sample.get("purpose") != "print":
        errors.append("site.json: the sample has a slice but is not a print design")
    if tp:
        size = (data / "toolpath.bin").stat().st_size
        if size != tp["bytes"]:
            errors.append(f"toolpath.bin: {size} bytes, site.json says {tp['bytes']}")
        widths = {"points": 2, "run_count": 2, "run_type": 1, "layer_runs": 4}
        for name, (off, count) in tp["layout"].items():
            if off + count * widths[name] > size:
                errors.append(f"toolpath.bin: {name} reads past the end of the file")
    for glb in ("sample.glb",):
        head = (data / glb).read_bytes()[:12]
        if head[:4] != b"glTF":
            errors.append(f"{glb}: not a binary glTF file")

    # the app is drawn in code: no video, GIF or animated image anywhere on the site
    for f in SITE.rglob("*"):
        if f.is_file() and ".venv" not in f.parts and chrome.is_moving(f.name, f.read_bytes()[:4096]):
            errors.append(f"{f.relative_to(SITE).as_posix()}: video or animated image; draw the app in code instead")
    for f in pages:
        if re.search(r"<video\b", f.read_text(encoding="utf-8")):
            errors.append(f"{f.relative_to(SITE).as_posix()}: has a <video>; draw the app in code instead")

    # one navigation bar and one footer, the same on every page (site/tools/chrome.py)
    for f in pages:
        rel = f.relative_to(SITE).as_posix()
        text = f.read_text(encoding="utf-8")
        want = chrome.expected(rel)
        if rel.startswith("docs/"):
            want = (chrome.nav("../", "docs"), chrome.foot("../"))
        if want is None:
            errors.append(f"{rel}: not in site/tools/chrome.py STAMPED, so it has no shared nav")
            continue
        bare = versions.VQ.sub("", text)                # the shared nav, compared without its stamped versions
        for part, name in zip(want, ("nav", "footer")):
            if part not in bare:
                errors.append(f"{rel}: the shared {name} is missing or out of date: run python site/build.py")

    errors += showcase_errors()
    errors += versions.check(SITE)
    # a stylesheet whose braces do not balance drops every rule after the break, silently
    for f in sorted((SITE / "css").glob("*.css")):
        depth = low = 0
        for ch in re.sub(r"/\*.*?\*/", "", f.read_text(encoding="utf-8"), flags=re.S):
            depth += (ch == "{") - (ch == "}")
            low = min(low, depth)
        if depth or low < 0:
            errors.append(f"css/{f.name}: braces do not balance ({depth:+d}), so the rules after the break are lost")
    weight = sum((SITE / f).stat().st_size for f in FIRST_VIEW)
    if weight > BUDGET_FIRST_VIEW:
        errors.append(f"first view is {weight:,} bytes, over the {BUDGET_FIRST_VIEW:,} budget")
    app = sum((SITE / f).stat().st_size for f in APP_VIEW)
    if app > BUDGET_APP:
        errors.append(f"the drawn app is {app:,} bytes, over the {BUDGET_APP:,} budget")

    # what a reader sees: every page in a headless browser at nine widths from 390 to 1920 (site/tools/browser_audit.py): nothing
    # clipped, nothing wider than the screen, no text left invisible, no broken image. CI installs Playwright for it.
    if os.environ.get("SITE_AUDIT", "1") != "0":
        try:
            import browser_audit
            import playwright  # noqa: F401
        except ImportError:
            print("browser audit skipped: Playwright is not installed (pip install playwright && "
                  "python -m playwright install chromium-headless-shell)")
        else:
            errors += browser_audit.run()

    for e in errors:
        print("FAIL", e)
    print(f"{len(pages)} pages, {sum(len(p.links) for p in parsed.values())} links, first view {weight:,} bytes uncompressed: "
          + ("ok" if not errors else f"{len(errors)} problem(s)"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
