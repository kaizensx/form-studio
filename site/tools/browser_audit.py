"""Open every page of the site in a headless browser at ten widths, 390 to 1920 and run site/tools/audit.js in it: nothing
clipped, nothing wider than the viewport, no text left at opacity 0 after load, no broken image. With --shots DIR it
also saves one picture of each page and width (the first screen, after the page has settled).

    python site/tools/browser_audit.py [--shots DIR] [--only PATH ...]

Needs Playwright with Chromium (`pip install playwright && python -m playwright install chromium-headless-shell`);
site/tools/check_site.py runs it when Playwright is there and says so when it is not. The site is served from this
checkout under /form-studio/, as GitHub Pages serves it (404.html has <base href="/form-studio/">).
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import sys
import tempfile
import threading
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
AUDIT = (SITE / "tools" / "audit.js").read_text(encoding="utf-8")
# a phone, a tablet, and the laptop and desktop widths people have (1280 and 1366 are the common laptops)
SIZES = [("390", 390, 844), ("768", 768, 1024), ("1024", 1024, 768), ("1280", 1280, 800), ("1366", 1366, 768),
         ("1440", 1440, 900), ("1512", 1512, 982), ("1536", 1536, 864), ("1728", 1728, 1117), ("1920", 1920, 1080)]


def pages() -> list[str]:
    out = []
    for f in sorted(SITE.rglob("*.html")):
        rel = f.relative_to(SITE).as_posix()
        if rel.startswith(("tools/", "vendor/", "node_modules/")) or "/." in rel:
            continue
        out.append(rel)
    return out


def serve() -> tuple[http.server.ThreadingHTTPServer, str]:
    root = Path(tempfile.mkdtemp(prefix="site-audit-"))
    (root / "form-studio").symlink_to(SITE)

    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=str(root)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/form-studio/"


ENGINES = ("chromium", "webkit")        # Chrome and Safari's engine: a Mac reader is most likely on Safari


def run(only: list[str] | None = None, shots: Path | None = None, sizes: list[str] | None = None,
        engines: tuple[str, ...] = ENGINES) -> list[str]:
    from playwright.sync_api import sync_playwright
    srv, base = serve()
    problems = []
    try:
        with sync_playwright() as p:
          for engine in engines:
            browser = getattr(p, engine).launch()
            for label, w, h in [x for x in SIZES if not sizes or x[0] in sizes]:
                mobile = w < 800 and engine == "chromium"          # WebKit on a desktop has no mobile emulation
                ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if (w < 800 or shots) else 1,
                                          color_scheme="dark", is_mobile=mobile, has_touch=w < 800)
                page = ctx.new_page()
                for rel in only or pages():
                    url = base + ("" if rel == "index.html" else rel.removesuffix("index.html"))
                    page.goto(url, wait_until="load")
                    page.evaluate("document.documentElement.style.scrollBehavior = 'auto'")     # jumps, not glides
                    found = []
                    if page.evaluate("!!document.querySelector('.rv, .sc-spec, .hx-view')"):
                        # sections that rise as they arrive: one screen at a time, each judged once it has settled
                        # steps of 0.7 screen: every block passes through the reveal line, as it does when a reader scrolls
                        n = page.evaluate("Math.ceil(document.documentElement.scrollHeight / (innerHeight * 0.7))")
                        for k in range(n):
                            page.evaluate(f"scrollTo(0, {k} * innerHeight * 0.7)")
                            page.wait_for_timeout(2200)      # a rise and its stagger end by 1.7 s
                            found += page.evaluate(AUDIT, {"inView": True})
                        page.evaluate("scrollTo(0, 0)")
                        page.wait_for_timeout(1400)
                    else:
                        # every lazy image once, then the whole page judged from the top
                        page.evaluate("""async () => { const H = document.documentElement.scrollHeight;
                            for (let y = 0; y < H; y += innerHeight * 0.8) { scrollTo(0, y); await new Promise(r => setTimeout(r, 40)); }
                            scrollTo(0, 0); await new Promise(r => setTimeout(r, 1500)); }""")
                        found += page.evaluate(AUDIT, {})
                    for x in {(x["kind"], x["el"], x["detail"]): x for x in found}.values():
                        problems.append(f"{rel} @{label} {engine}: {x['kind']} {x['el']} ({x['detail']})")
                    if shots:
                        shots.mkdir(parents=True, exist_ok=True)
                        name = rel.removesuffix(".html").replace("/index", "").replace("/", "-") or "home"
                        page.screenshot(path=str(shots / f"{name}-{label}-{engine}.png"))
                        if page.evaluate("!!document.querySelector('.prose .tablewrap')"):     # and its first table
                            page.evaluate("(() => { const t = document.querySelector('.prose .tablewrap'); scrollTo(0, t.getBoundingClientRect().top + scrollY - 120); })()")
                            page.wait_for_timeout(300)
                            page.screenshot(path=str(shots / f"{name}-table-{label}-{engine}.png"))
                            page.evaluate("scrollTo(0, 0)")
                ctx.close()
            browser.close()
    finally:
        srv.shutdown()
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", type=Path)
    ap.add_argument("--only", action="append")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--sizes", default="", help="comma-separated widths from SIZES (default: all)")
    ap.add_argument("--engines", default=",".join(ENGINES), help="chromium,webkit (default: both)")
    a = ap.parse_args(argv)
    sizes = [x for x in a.sizes.split(",") if x] or None
    problems = run(a.only, a.shots, sizes, tuple(x for x in a.engines.split(",") if x))
    if a.json:
        print(json.dumps(problems, indent=1))
    else:
        for p in problems:
            print(p)
        print(f"browser audit: {len(problems)} problem{'s' if len(problems) != 1 else ''} on {len(a.only or pages())} pages at "
              + ", ".join(sizes or [x[0] for x in SIZES]))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
