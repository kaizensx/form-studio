"""Draw a sheet scene: SVG (here), PDF and PNG (Qt, in a child process), DXF (ezdxf).

The PDF is vector, written by Qt's QPdfWriter with the font embedded; the PNG is the same painter on an image. Qt
runs in its own process with the offscreen platform, so the engine, the MCP server and the CLI never need a GUI
thread. Line widths and dash patterns are ISO 128-2's (form/drawing/standards.py).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from html import escape
from pathlib import Path

from . import scene as S
from . import standards as STD

FONT_FAMILY = "Helvetica, Arial, 'DejaVu Sans', sans-serif"
QT_FONTS = ("Helvetica", "Arial", "DejaVu Sans")


def _color(sheet, layer):
    c = sheet.get("colors") or S.THEMES[sheet.get("theme", "night")]
    return c.get(layer, c["visible"])


def themed(sheet: dict, theme: str) -> dict:
    out = dict(sheet)
    out["theme"] = theme
    out["colors"] = S.THEMES[theme]
    return out


def svg(sheet: dict) -> str:
    W, H = sheet["size"]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">',
           f'<rect width="{W}" height="{H}" fill="{_color(sheet, "paper")}"/>',
           f'<g transform="translate(0,{H}) scale(1,-1)" fill="none" stroke-linecap="round" stroke-linejoin="round">']

    def stroke(layer):
        w = STD.LINES.get(layer, 0.18)
        dash = STD.DASH.get(layer)
        d = f' stroke-dasharray="{",".join(str(x) for x in dash)}"' if dash else ""
        return f'stroke="{_color(sheet, layer)}" stroke-width="{w}"{d}'

    def node(n):
        k = n["kind"]
        if k == "group":
            out.append(f'<g data-role="{escape(n["role"])}" id="{escape(n["id"] or "")}">')
            for c in n["children"]:
                node(c)
            out.append("</g>")
        elif k == "line":
            out.append(f'<line x1="{n["a"][0]}" y1="{n["a"][1]}" x2="{n["b"][0]}" y2="{n["b"][1]}" {stroke(n["layer"])}/>')
        elif k == "polyline":
            pts = " ".join(f"{p[0]},{p[1]}" for p in n["pts"])
            tag = "polygon" if n.get("closed") else "polyline"
            out.append(f'<{tag} points="{pts}" {stroke(n["layer"])}/>')
        elif k == "polygon":
            pts = " ".join(f"{p[0]},{p[1]}" for p in n["pts"])
            out.append(f'<polygon points="{pts}" fill="{_color(sheet, n["layer"])}" stroke="none"/>')
        elif k == "circle":
            fill = _color(sheet, n["layer"]) if n.get("fill") else "none"
            out.append(f'<circle cx="{n["c"][0]}" cy="{n["c"][1]}" r="{n["r"]}" fill="{fill}" {stroke(n["layer"])}/>')
        elif k == "arc":
            import math
            a0, a1 = math.radians(n["a0"]), math.radians(n["a1"])
            while a1 <= a0:
                a1 += 2 * math.pi
            x0, y0 = n["c"][0] + n["r"] * math.cos(a0), n["c"][1] + n["r"] * math.sin(a0)
            x1, y1 = n["c"][0] + n["r"] * math.cos(a1), n["c"][1] + n["r"] * math.sin(a1)
            large = 1 if a1 - a0 > math.pi else 0
            out.append(f'<path d="M{x0:.3f},{y0:.3f} A{n["r"]},{n["r"]} 0 {large} 1 {x1:.3f},{y1:.3f}" {stroke(n["layer"])}/>')
        elif k == "text":
            x, y = n["at"]
            anchor = n.get("anchor", "middle")
            base = {"baseline": "alphabetic", "middle": "central", "top": "hanging"}[n.get("valign", "baseline")]
            size = n["h"] / 0.72                         # cap height -> font size (Helvetica caps are 0.72 em)
            rot = -n.get("rot", 0.0)
            out.append(f'<text transform="translate({x},{y}) scale(1,-1) rotate({rot})" font-family="{FONT_FAMILY}" '
                       f'font-size="{size:.3f}" text-anchor="{anchor}" dominant-baseline="{base}" '
                       f'fill="{_color(sheet, n["layer"])}" stroke="none">{escape(n["s"])}</text>')

    for c in sheet["children"]:
        node(c)
    out.append("</g></svg>")
    return "\n".join(out)


def dxf(sheet: dict, path: str) -> str:
    """The sheet as DXF (R2013, mm): one layer per line type, text as TEXT with its height."""
    import ezdxf
    doc = ezdxf.new("R2013", setup=True)
    doc.units = ezdxf.units.MM
    msp = doc.modelspace()
    lt = {"hidden": "DASHED", "center": "CENTER"}
    for layer in ("visible", "hidden", "thin", "center", "dimension", "hatch", "section", "frame", "text", "gdt", "title"):
        doc.layers.add(layer.upper(), linetype=lt.get(layer, "CONTINUOUS"),
                       lineweight=int(round(STD.LINES.get(layer, 0.18) * 100)))

    def node(n, role):
        k = n["kind"]
        L = {"layer": n.get("layer", "visible").upper()}
        if k == "group":
            for c in n["children"]:
                node(c, n["role"])
        elif k == "line":
            msp.add_line(n["a"], n["b"], dxfattribs=L)
        elif k == "polyline":
            msp.add_lwpolyline(n["pts"], close=n.get("closed", False), dxfattribs=L)
        elif k == "polygon":
            h = msp.add_hatch(dxfattribs=L)
            h.paths.add_polyline_path(n["pts"], is_closed=True)
        elif k == "circle":
            msp.add_circle(n["c"], n["r"], dxfattribs=L)
        elif k == "arc":
            msp.add_arc(n["c"], n["r"], n["a0"], n["a1"], dxfattribs=L)
        elif k == "text":
            align = {"start": "LEFT", "middle": "CENTER", "end": "RIGHT"}[n.get("anchor", "middle")]
            v = {"baseline": "BOTTOM", "middle": "MIDDLE", "top": "TOP"}[n.get("valign", "baseline")]
            if v == "BOTTOM":
                v = "BASELINE" if False else "BOTTOM"
            from ezdxf.enums import TextEntityAlignment
            al = getattr(TextEntityAlignment, f"{v}_{align}" if v != "BASELINE" else align)
            t = msp.add_text(n["s"], height=n["h"], rotation=n.get("rot", 0.0), dxfattribs=L)
            t.set_placement(n["at"], align=al)
    for c in sheet["children"]:
        node(c, "")
    doc.saveas(path)
    return path


def qt_ready() -> bool:
    """Whether Qt (PySide6, the app extra) is installed: PDF and PNG sheets are drawn by it; SVG and DXF are not."""
    import importlib.util
    return importlib.util.find_spec("PySide6") is not None


QT_FORMATS = ("pdf", "png")


def qt_pages(sheets: list, pdf: str) -> dict:
    """One PDF with every sheet as a page, by Qt in a child process."""
    return _qt_job({"pages": sheets, "pdf": pdf})


def qt(sheet: dict, pdf: str | None = None, png: str | None = None, dpi: int = 150, crops: list | None = None) -> dict:
    """PDF and/or PNG of the sheet by Qt, in a child process. crops: [{"box": [x0,y0,x1,y1] sheet mm, "out": png}]."""
    return _qt_job({"sheet": sheet, "pdf": pdf, "png": png, "dpi": dpi, "crops": crops or []})


def _qt_job(payload: dict) -> dict:
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        json.dump(payload, fh)
        job = fh.name
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    root = str(Path(__file__).resolve().parents[2])
    env["PYTHONPATH"] = root + os.pathsep + env.get("PYTHONPATH", "")
    try:
        r = subprocess.run([sys.executable, "-m", "form.drawing.qtpaint", job], env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=180)
    finally:
        try:
            os.unlink(job)
        except OSError:
            pass
    if r.returncode != 0:
        raise RuntimeError("Qt could not draw the sheet: " + (r.stderr or r.stdout)[-800:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def pil(sheet: dict, png: str | None = None, px_per_mm: float = 4.0):
    """The sheet as a picture drawn by Pillow (no Qt): ISO line widths and dashes, text in Pillow's own font. A
    stand-in for a scanned or exported raster drawing (tests, examples); the PDF and PNG of record are Qt's.
    Returns the PIL image (and writes it when png is given)."""
    import math

    from PIL import Image, ImageDraw, ImageFont
    W, H = sheet["size"]
    k = float(px_per_mm)
    im = Image.new("RGB", (max(1, round(W * k)), max(1, round(H * k))), _color(sheet, "paper"))
    d = ImageDraw.Draw(im)
    fonts = {}

    def font(px):
        px = max(6, int(round(px)))
        if px not in fonts:
            try:
                fonts[px] = ImageFont.load_default(size=px)
            except TypeError:                       # Pillow before 10.1: one bitmap size
                fonts[px] = ImageFont.load_default()
        return fonts[px]

    def T(p):
        return (p[0] * k, (H - p[1]) * k)

    def width(layer):
        return max(1, round(STD.LINES.get(layer, 0.18) * k))

    def seg(a, b, layer):
        dash = STD.DASH.get(layer)
        A, B = T(a), T(b)
        if not dash:
            d.line([A, B], fill=_color(sheet, layer), width=width(layer))
            return
        L = math.dist(A, B)
        if L < 1e-9:
            return
        ux, uy = (B[0] - A[0]) / L, (B[1] - A[1]) / L
        pat = [v * k for v in dash]
        t, i = 0.0, 0
        while t < L:
            n = min(L, t + pat[i % len(pat)])
            if i % 2 == 0:
                d.line([(A[0] + ux * t, A[1] + uy * t), (A[0] + ux * n, A[1] + uy * n)], fill=_color(sheet, layer),
                       width=width(layer))
            t, i = n, i + 1

    def curve(c, r, a0, a1, layer):
        span = (a1 - a0) % 360 or 360
        n = max(8, int(span / 360 * 2 * math.pi * r * k / 2))
        pts = [(c[0] + r * math.cos(math.radians(a0 + span * j / n)), c[1] + r * math.sin(math.radians(a0 + span * j / n)))
               for j in range(n + 1)]
        for a, b in zip(pts, pts[1:]):
            seg(a, b, layer)

    def node(n):
        kd = n["kind"]
        if kd == "group":
            for ch in n["children"]:
                node(ch)
        elif kd == "line":
            seg(n["a"], n["b"], n["layer"])
        elif kd == "polyline":
            pts = list(n["pts"]) + ([n["pts"][0]] if n.get("closed") and n["pts"] else [])
            for a, b in zip(pts, pts[1:]):
                seg(a, b, n["layer"])
        elif kd == "polygon":
            if len(n["pts"]) >= 3:
                d.polygon([T(p) for p in n["pts"]], fill=_color(sheet, n["layer"]))
        elif kd == "circle":
            if n.get("fill"):
                c, r = T(n["c"]), n["r"] * k
                d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=_color(sheet, n["layer"]))
            else:
                curve(n["c"], n["r"], 0.0, 360.0, n["layer"])
        elif kd == "arc":
            curve(n["c"], n["r"], n["a0"], n["a1"], n["layer"])
        elif kd == "text":
            f = font(n["h"] / 0.72 * k)
            l, t, r, b = d.textbbox((0, 0), n["s"], font=f)
            tw, th = r - l, b - t
            tile = Image.new("L", (max(1, tw + 4), max(1, th + 4)), 0)
            ImageDraw.Draw(tile).text((2 - l, 2 - t), n["s"], fill=255, font=f)
            rot = round(n.get("rot", 0.0)) % 360
            if rot:
                tile = tile.rotate(rot, expand=True)
            x, y = T(n["at"])
            # the tile's centre from the anchor in the text's own frame (x along the text, y down), then rotated
            ax = {"start": 0.0, "middle": -tw / 2, "end": -tw}[n.get("anchor", "middle")]
            ay = {"baseline": -th, "middle": -th / 2, "top": 0.0}[n.get("valign", "baseline")]
            cx, cy = ax + tw / 2, ay + th / 2
            ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            px_, py_ = x + cx * ca + cy * sa, y - cx * sa + cy * ca
            im.paste(Image.new("RGB", tile.size, _color(sheet, n["layer"])),
                     (round(px_ - tile.size[0] / 2), round(py_ - tile.size[1] / 2)), tile)

    for ch in sheet["children"]:
        node(ch)
    if png:
        im.save(png, "PNG")
    return im
