"""Pictures of the website, for review: every page at a few widths, dark and light, in Qt WebEngine (headless).

    python -m http.server 8811 --bind 127.0.0.1 --directory site &
    QT_QPA_PLATFORM=offscreen python site/tools/shots.py                       # every page, 1440/1024/390, dark and light
    QT_QPA_PLATFORM=offscreen python site/tools/shots.py --pages index.html --widths 1440 --themes dark
    QT_QPA_PLATFORM=offscreen python site/tools/shots.py --pages index.html --widths 1440 --at "#tour-track:0.35"

Writes .dev/craft/site/<page>-<width>-<theme>.jpg: the whole page, taken one screen at a time and stitched (the
navigation bar is kept on the first screen only), so pinned sections show the moment each screen scrolled to.
--at SELECTOR[:FRACTION] takes one screen instead, scrolled to that element (FRACTION of the way through it).
A picture of the website, for checking the layout; it is not a picture of the app.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
OUT = SITE.parent / ".dev" / "craft" / "site"


def pages() -> list[str]:
    out = ["index.html", "docs/index.html"] + sorted(f"docs/{p.name}" for p in (SITE / "docs").glob("*.html") if p.name != "index.html")
    return out + ["measure/index.html", "bench/index.html", "compat/index.html", "benchmarks.html", "404.html"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8811/")
    ap.add_argument("--pages", nargs="*", default=None)
    ap.add_argument("--widths", nargs="*", type=int, default=[1440, 1024, 390])
    ap.add_argument("--themes", nargs="*", default=["dark", "light"])
    ap.add_argument("--height", type=int, default=0, help="screen height (default: 900, or 844 under 600 wide)")
    ap.add_argument("--at", default="")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--query", default="", help="appended to each URL, e.g. reduce")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtWebEngineCore import QWebEngineScript
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication
    from PIL import Image

    app = QApplication(sys.argv[:1])
    view = QWebEngineView()
    from PySide6.QtWebEngineCore import QWebEngineProfile
    view.page().profile().setHttpCacheType(QWebEngineProfile.NoCache)   # always the files as they are now
    jobs = [(p, w, t) for p in (a.pages or pages()) for w in a.widths for t in a.themes]
    state: dict = {}

    def script(theme):
        s = QWebEngineScript()
        s.setName("theme"); s.setInjectionPoint(QWebEngineScript.DocumentCreation); s.setWorldId(QWebEngineScript.MainWorld)
        s.setSourceCode(f"try{{localStorage.setItem('theme','{theme}')}}catch(e){{}}")
        sc = view.page().scripts()
        for old in sc.find("theme"):
            sc.remove(old)
        sc.insert(s)

    def run(js, cb):
        view.page().runJavaScript(js, 0, cb)

    def next_job():
        if not jobs:
            app.quit(); return
        page, w, theme = jobs.pop(0)
        h = a.height or (844 if w < 600 else 900)
        state.update(page=page, w=w, h=h, theme=theme, tiles=[], y=0)
        script(theme)
        view.resize(w, h)
        q = ("?" + a.query) if a.query else ""
        view.setUrl(QUrl(a.base + page + q))

    def loaded(_ok):
        QTimer.singleShot(3200, start)

    def start():
        if a.at:
            sel, _, frac = a.at.partition(":")
            js = (f"(function(){{var e=document.querySelector({sel!r}); if(!e) return 0; var r=e.getBoundingClientRect();"
                  f" scrollTo(0, scrollY + r.top + Math.max(0, r.height - innerHeight) * {float(frac or 0)}); return 1;}})()")
            run(js, lambda _r: QTimer.singleShot(1600, lambda: grab_one(final=True)))
        else:
            run("document.documentElement.scrollHeight", total)

    def total(hgt):
        state["total"] = int(hgt or state["h"])
        step()

    def step():
        y = state["y"]
        run(f"scrollTo(0,{y}); if({y}>0){{var n=document.getElementById('nav'); if(n) n.style.visibility='hidden';}} scrollY", lambda real: QTimer.singleShot(600, lambda: grab_one(real=real)))

    def grab_one(final=False, real=None):
        img = view.grab().toImage()
        k = img.devicePixelRatio()
        tmp = out / "_tile.png"
        img.save(str(tmp))
        tile = Image.open(tmp).convert("RGB")
        if k != 1:
            tile = tile.resize((state["w"], int(tile.height / k)))
        name = state["page"].replace("/", "-").replace(".html", "")
        if final:
            dst = out / f"{name}-{state['w']}-{state['theme']}-at.jpg"
            tile.save(dst, quality=86); print(dst.name, flush=True)
            return next_job()
        state["tiles"].append((int(real if real is not None else state["y"]), tile))
        state["y"] += state["h"]
        if state["y"] < state["total"] and len(state["tiles"]) < 70:
            return step()
        total_h = min(state["total"], 65000)
        sheet = Image.new("RGB", (state["w"], total_h))
        for y, t in state["tiles"]:
            sheet.paste(t, (0, y))
        dst = out / f"{name}-{state['w']}-{state['theme']}.jpg"
        sheet.save(dst, quality=82); print(dst.name, sheet.size, flush=True)
        next_job()

    view.loadFinished.connect(loaded)
    from PySide6.QtCore import Qt
    view.setAttribute(Qt.WA_ShowWithoutActivating, True)
    view.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
    view.move(-20000, -20000)                      # a ghost window: drawn, never on screen and never focused
    view.show()
    next_job()
    app.exec()
    (out / "_tile.png").unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
