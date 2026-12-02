"""Build every Form Studio brand file from the owner's masters (brand/masters/, the "Matriz" mark).

    .venv/bin/python brand/build.py              # everything in brand/ and the app's own assets
    .venv/bin/python brand/build.py --site       # also copy the web files into site/ (for whoever owns the site)

The masters are the owner's drawings and are never redrawn here: the plate (a chamfered square with the F cut out
as negative space) and the datum square are read from brand/masters/form-studio-matriz.svg, and the wordmark from
brand/masters/form-studio-matriz-assinatura.svg. build.py checks that the geometry it draws is exactly theirs and
stops if a master changed shape without build.py being told.

Writes:
  brand/                 mark, mark-light, mark-mono, mark-16/24/32 (pixel-snapped), icon, lockup(-light, -mono),
                         wordmark(-light), animated-mark(-light), animated-lockup(-light), animated-mark-static(-light)
  brand/web/             favicon.ico, favicon.svg, favicon-32.png, apple-touch-icon.png, icon-192.png, icon-512.png,
                         icon-maskable-512.png, og.png (1200x630)
  brand/readme/          lockup-dark.svg/png, lockup-light.svg/png (the README header), banner.png and
                         banner-light.png (2400x1260)
  brand/upload/          the files the owner uploads by hand (brand/OWNER_STEPS.md)
  brand/previews/        sheets to look at: the mark at sizes, the app icon at Dock sizes, the reveal's frames
  form/app/assets/       icon.svg, icon.png, icon-16...512.png, icon.icns (macOS only), icon.ico
  form/app/qml/Form/     LogoPaths.js (the wordmark and the plate, drawn by Logo.qml)
Needs PySide6, Pillow, fonttools (Geist for the social card's lines) and, for the .icns, macOS's iconutil.
"""
from __future__ import annotations

import importlib.util
import io
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ASSETS = ROOT / "form" / "app" / "assets"
SITE = ROOT / "site"
MASTERS = HERE / "masters"
WEB, README_DIR, UPLOAD, PREVIEWS = HERE / "web", HERE / "readme", HERE / "upload", HERE / "previews"

_spec = importlib.util.spec_from_file_location("brand_options", HERE / "options" / "build.py")
O = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(O)            # sets QT_QPA_PLATFORM=offscreen: nothing here opens a window

from PySide6.QtCore import QByteArray, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

# ── the owner's geometry (brand/masters/form-studio-matriz.svg), in its own 98-unit square ──────────────────────
PLATE_D = "M46 0H84L98 14V98H14L0 84V46Z M30 23H76V39H47V47H66V62H47V77H30Z"     # plate with the F pocket (even-odd)
DATUM_D = "M0 0H18V18H0Z"                                                          # the datum square
OUTER = [(46, 0), (84, 0), (98, 14), (98, 98), (14, 98), (0, 84), (0, 46)]
POCKET = [(30, 23), (76, 23), (76, 39), (47, 39), (47, 47), (66, 47), (66, 62), (47, 62), (47, 77), (30, 77)]
DATUM_SQ = (0, 0, 18, 18)
SIDE = 98                                   # the mark is 98 x 98 units, the datum inside that square
MARK_VB = "-5 -5 108 108"                   # the owner's viewBox: 5 units of air on every side
# the lockup, as the owner set it (form-studio-matriz-assinatura.svg): the wordmark at (139, 24), scale 0.067
LOCK_VB, WORD_AT, WORD_K = "-6 -6 529 110", (139, 24), 0.067

# ── colours: Theme.qml's tokens (the owner's files use the same values) ────────────────────────────────────────
ROOM, PAPER = "#0b0b0c", "#eeece8"          # Theme.plate dark / light
CLAY, INK_L = "#d8d3c8", "#161616"          # the plate: Theme.markPart dark / light
DATUM = "#3ee6ff"                           # Theme.markOrigin on dark (the owner's masters)
DATUM_L = "#06708d"                         # Theme.markOrigin on light = Theme.datum light (owner's decision, 2026-11-29):
                                            # the light masters' #3EE6FF is replaced by it in every derived light file
INK, INK2 = "#f4f3f1", "#a9a8a5"            # "Form", "Studio" on dark (Theme.markInk, markInk2)
INK_P, INK2_P = "#161616", "#5d5c59"        # the same on paper
DARK = {"plate": CLAY, "datum": DATUM, "ink": INK, "ink2": INK2}
LIGHT = {"plate": INK_L, "datum": DATUM_L, "ink": INK_P, "ink2": INK2_P}
MONO = {"plate": INK_L, "datum": INK_L, "ink": INK_L, "ink2": INK_L}
DATUM_TOP, DATUM_FOOT = "#7df0ff", "#22d2f4"   # the datum on the app icon: lit from above
CLAY_TOP, CLAY_FOOT = "#e7e2d8", "#cbc5b8"     # the plate on the app icon

# ── the reveal: the datum lands, then the plate is machined (chamfers, then the F pocket) ─────────────────────
# Times in ms, shared by the SVG/CSS reveal, the GIF and Splash.qml (which carries the same numbers).
EASE = (0.23, 1, 0.32, 1)                   # Theme.easeOut
TIMELINE = {"stock": (0, 120), "datum": (0, 240), "big": (160, 420), "small": (220, 440),
            "stem": (400, 580), "top": (520, 720), "mid": (560, 760), "word": (600, 860)}
REVEAL_MS = 860


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    print("  ", path.relative_to(ROOT))


def save(im: QImage, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    assert im.save(str(path)), path
    print("  ", path.relative_to(ROOT), f"{im.width()}x{im.height()}")


def to_pil(im: QImage):
    from PIL import Image
    from PySide6.QtCore import QBuffer
    buf = QBuffer()
    buf.open(QBuffer.OpenModeFlag.ReadWrite)
    im.save(buf, "PNG")
    return Image.open(io.BytesIO(bytes(buf.data()))).convert("RGBA")


def render(svg: str, w: int, h: int | None = None) -> QImage:
    return O.render(svg, w, h)


# ── the masters, checked ──────────────────────────────────────────────────────────────────────────────────────
def _masters():
    """The owner's files, read and compared with the geometry above. Returns the wordmark's two outlines."""
    mark = (MASTERS / "form-studio-matriz.svg").read_text()
    ds = re.findall(r' d="([^"]+)"', mark)
    assert ds == [PLATE_D, DATUM_D], "brand/masters/form-studio-matriz.svg changed shape: ask the owner, then update build.py"
    assert f'viewBox="{MARK_VB}"' in mark
    for name, plate in (("form-studio-matriz.svg", "#D8D3C8"), ("form-studio-matriz-claro.svg", "#161616")):
        t = (MASTERS / name).read_text()
        assert re.findall(r' d="([^"]+)"', t) == [PLATE_D, DATUM_D] and plate in t and "#3EE6FF" in t, name
    lock = (MASTERS / "form-studio-matriz-assinatura.svg").read_text()
    ld = re.findall(r' d="([^"]+)"', lock)
    assert ld[:2] == [PLATE_D, DATUM_D] and f'viewBox="{LOCK_VB}"' in lock
    assert f'translate({WORD_AT[0]} {WORD_AT[1]}) scale({WORD_K})' in lock
    light = re.findall(r' d="([^"]+)"', (MASTERS / "form-studio-matriz-assinatura-claro.svg").read_text())
    assert light == ld, "the two lockups differ in shape"
    return ld[2], ld[3]


def poly_d(pts, fmt=lambda v: f"{v:g}") -> str:
    return "M" + "L".join(f"{fmt(x)} {fmt(y)}" for x, y in pts) + "Z"


def _check_polys():
    """OUTER and POCKET, traced as the owner's H/V/L commands, must give the owner's path."""
    def trace(pts):
        out, (px, py) = [f"M{pts[0][0]:g} {pts[0][1]:g}"], pts[0]
        for x, y in pts[1:]:
            out.append(f"H{x:g}" if y == py else f"V{y:g}" if x == px else f"L{x:g} {y:g}")
            px, py = x, y
        return "".join(out) + "Z"
    assert trace(OUTER) + " " + trace(POCKET) == PLATE_D, (trace(OUTER), trace(POCKET))


# ── drawing the mark ─────────────────────────────────────────────────────────────────────────────────────────
def mark_body(c: dict, plate_fill=None, datum_fill=None) -> str:
    return (f'<path d="{PLATE_D}" fill="{plate_fill or c["plate"]}" fill-rule="evenodd"/>'
            f'<path d="{DATUM_D}" fill="{datum_fill or c["datum"]}"/>')


def svg(vb: str, w, h, body: str, title="Form Studio", extra="") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" width="{w:g}" height="{h:g}" role="img" '
            f'aria-label="{title}"{extra}><title>{title}</title>{body}</svg>\n')


def mark_svg(c: dict, px=108) -> str:
    return svg(MARK_VB, px, px, mark_body(c))


def snapped(k: float, ox: float = 0, oy: float = 0):
    """The mark at k px per unit, every corner moved to the nearest whole pixel (the same shape, sharp at 1x).
    Returns (plate path, datum rect) in pixels."""
    def p(x, y):
        return round(ox + x * k), round(oy + y * k)
    d = poly_d([p(*q) for q in OUTER], fmt=lambda v: f"{v:d}") + poly_d([p(*q) for q in POCKET], fmt=lambda v: f"{v:d}")
    x0, y0 = p(0, 0)
    x1, y1 = p(18, 18)
    return d, (x0, y0, x1 - x0, y1 - y0)


def snapped_body(c, k, ox=0, oy=0, plate_fill=None, datum_fill=None) -> str:
    d, (x, y, w, h) = snapped(k, ox, oy)
    return (f'<path d="{d}" fill="{plate_fill or c["plate"]}" fill-rule="evenodd"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{datum_fill or c["datum"]}"/>')


def mark_small_svg(c: dict, px: int) -> str:
    """mark-16/24/32: the mark filling a px square, snapped to its pixels."""
    return svg(f"0 0 {px} {px}", px, px, snapped_body(c, px / SIDE))


def lockup_svg(c: dict, wm, scale=1.0) -> str:
    form_d, studio_d = wm
    v = [float(x) for x in LOCK_VB.split()]
    body = (f'<g>{mark_body(c)}</g><g transform="translate({WORD_AT[0]} {WORD_AT[1]}) scale({WORD_K})">'
            f'<path fill="{c["ink"]}" d="{form_d}"/><path fill="{c["ink2"]}" d="{studio_d}"/></g>')
    return svg(LOCK_VB, v[2] * scale, v[3] * scale, body)


def wordmark_svg(c: dict, wm) -> str:
    form_d, studio_d = wm
    w, cap = 5667.4, 720
    o = cap * 0.02
    return svg(f"0 {-o - 11:.1f} {w:g} {cap + 2 * o + 11:.1f}", math.ceil(w), math.ceil(cap + 2 * o + 11),
               f'<path fill="{c["ink"]}" d="{form_d}"/><path fill="{c["ink2"]}" d="{studio_d}"/>')


# ── app icons, one per system ─────────────────────────────────────────────────────────────────────────────────
# macOS: Apple's app-icon template. A 1024 canvas, the body 824 x 824 centred (100 px of transparent margin), a
# continuous-corner rounded rectangle with a 185.4 px corner (22.5 % of the body), and a soft drop shadow that stays
# inside the margin. Windows: a subtly rounded square (no squircle), small sizes snapped by hand. Linux (freedesktop
# hicolor): the mark's own silhouette, no tile.
MAC_BODY, MAC_RADIUS = 824, 185.4
MAC_SHADOW = (0, 10, 10, 0.30)          # y offset, blur, opacity of the drop shadow at 1024
MARK_IN_ICON = 0.60                     # the plate's share of the macOS body at 64 px and up, like first-party glyphs
MARK_IN_SMALL = 0.70                    # and below 64 px, where the pocket would otherwise close up
_K = (1.52866483, 1.08849323, 0.86840689, 0.63149399, 0.07491100, 0.37282392, 0.16906001)


def continuous_rect(x, y, w, h, r, fmt=lambda v: f"{v:.2f}") -> str:
    """A rounded rectangle with continuous (curvature-matched) corners, the shape of macOS and iOS app icons: each
    corner is three cubic segments that ease from the straight edge into the arc (the widely used reconstruction of
    UIKit's continuous corner curve). r is the nominal corner radius."""
    a, b, c, d, e, f, g = (k * r for k in _K)
    X, Y = x + w, y + h
    P = lambda px, py: f"{fmt(px)} {fmt(py)}"  # noqa: E731
    return ("M" + P(x + a, y) + "L" + P(X - a, y)
            + "C" + P(X - b, y) + " " + P(X - c, y) + " " + P(X - d, y + e)
            + "C" + P(X - f, y + g) + " " + P(X - g, y + f) + " " + P(X - e, y + d)
            + "C" + P(X, y + c) + " " + P(X, y + b) + " " + P(X, y + a)
            + "L" + P(X, Y - a)
            + "C" + P(X, Y - b) + " " + P(X, Y - c) + " " + P(X - e, Y - d)
            + "C" + P(X - g, Y - f) + " " + P(X - f, Y - g) + " " + P(X - d, Y - e)
            + "C" + P(X - c, Y) + " " + P(X - b, Y) + " " + P(X - a, Y)
            + "L" + P(x + a, Y)
            + "C" + P(x + b, Y) + " " + P(x + c, Y) + " " + P(x + d, Y - e)
            + "C" + P(x + f, Y - g) + " " + P(x + g, Y - f) + " " + P(x + e, Y - d)
            + "C" + P(x, Y - c) + " " + P(x, Y - b) + " " + P(x, Y - a)
            + "L" + P(x, y + a)
            + "C" + P(x, y + b) + " " + P(x, y + c) + " " + P(x + e, y + d)
            + "C" + P(x + g, y + f) + " " + P(x + f, y + g) + " " + P(x + d, y + e)
            + "C" + P(x + c, y) + " " + P(x + b, y) + " " + P(x + a, y) + "Z")


def _area_centroid(pts):
    A = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        k = x0 * y1 - x1 * y0
        A += k
        cx += (x0 + x1) * k
        cy += (y0 + y1) * k
    A /= 2
    return abs(A), cx / (6 * A), cy / (6 * A)


def optical_centre():
    """Where the mark's weight sits: the area centroid of plate minus pocket plus datum, halfway towards the middle of
    its square (a full shift to the centroid over-corrects: the eye reads the square's edges too)."""
    parts = [(_area_centroid(OUTER), 1), (_area_centroid(POCKET), -1),
             (_area_centroid([(0, 0), (18, 0), (18, 18), (0, 18)]), 1)]
    A = sum(s * a for (a, _, _), s in parts)
    cx = sum(s * a * x for (a, x, _), s in parts) / A
    cy = sum(s * a * y for (a, _, y), s in parts) / A
    return (cx + SIDE / 2) / 2, (cy + SIDE / 2) / 2


def mac_icon_svg() -> str:
    """macOS, 64 px and up: the template's body in the dark of the room, lit from above, the plate lifted a little."""
    m = (1024 - MAC_BODY) / 2
    body = continuous_rect(m, m, MAC_BODY, MAC_BODY, MAC_RADIUS)
    s = MAC_BODY * MARK_IN_ICON / SIDE
    ox, oy = optical_centre()
    fx, fy = 512 - ox * s, 512 - oy * s
    face = mark_body(DARK, "url(#clay)", "url(#datum)")
    shadow = mark_body(DARK, "#000", "#000")
    _, dy, blur, op = MAC_SHADOW
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024"><title>Form Studio</title>
<defs>
  <filter id="drop" x="-10%" y="-10%" width="120%" height="120%"><feGaussianBlur stdDeviation="{blur / 2:g}"/></filter>
  <filter id="lift" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="{8 / s:.3f}"/></filter>
  <linearGradient id="body" x1="0" y1="{m}" x2="0" y2="{1024 - m}" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="#2c2c2f"/><stop offset="0.5" stop-color="#18181a"/><stop offset="1" stop-color="#0c0c0d"/></linearGradient>
  <radialGradient id="lamp" cx="380" cy="250" r="640" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="#fff" stop-opacity="0.06"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
  <linearGradient id="rim" x1="0" y1="{m}" x2="0" y2="{1024 - m}" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="#fff" stop-opacity="0.26"/><stop offset="0.3" stop-color="#fff" stop-opacity="0.06"/>
    <stop offset="1" stop-color="#fff" stop-opacity="0.04"/></linearGradient>
  <linearGradient id="clay" x1="0" y1="0" x2="0" y2="98" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="{CLAY_TOP}"/><stop offset="1" stop-color="{CLAY_FOOT}"/></linearGradient>
  <linearGradient id="datum" x1="0" y1="0" x2="0" y2="18" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="{DATUM_TOP}"/><stop offset="1" stop-color="{DATUM_FOOT}"/></linearGradient>
</defs><path d="{continuous_rect(m, m + dy, MAC_BODY, MAC_BODY, MAC_RADIUS)}" fill="#000" fill-opacity="{op}" filter="url(#drop)"/>
<path d="{body}" fill="url(#body)"/><path d="{body}" fill="url(#lamp)"/>
<g transform="translate({fx:.2f} {fy:.2f}) scale({s:.4f})"><g transform="translate(0 {8 / s:.3f})" filter="url(#lift)" opacity="0.5">{shadow}</g>{face}</g>
<path d="{continuous_rect(m + 1.5, m + 1.5, MAC_BODY - 3, MAC_BODY - 3, MAC_RADIUS - 1.5)}" fill="none" stroke="url(#rim)" stroke-width="3"/>
</svg>
"""


def mac_icon_small_svg(px: int) -> str:
    """macOS below 64 px (16, 32 and their @2x 32): the body snapped to whole pixels (an even size, centred), flat,
    a one-pixel shadow line under it, and the plate larger and snapped."""
    b = max(2, round(MAC_BODY / 1024 * px / 2) * 2)
    o = (px - b) / 2
    body = continuous_rect(o, o, b, b, MAC_RADIUS / MAC_BODY * b)
    k = b * MARK_IN_SMALL / SIDE
    ox, oy = optical_centre()
    mx, my = px / 2 - ox * k, px / 2 - oy * k
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {px} {px}" width="{px}" height="{px}"><title>Form Studio</title>'
            f'<path d="{continuous_rect(o, o + 1, b, b, MAC_RADIUS / MAC_BODY * b)}" fill="#000" fill-opacity="0.22"/>'
            f'<path d="{body}" fill="#18181a"/>{snapped_body(DARK, k, mx, my)}</svg>\n')


def icon_at(px: int) -> QImage:
    """The macOS icon at px (the app's own PNGs, the .icns)."""
    return render(mac_icon_svg(), px) if px >= 64 else render(mac_icon_small_svg(px), px)


icon_svg = mac_icon_svg                 # brand/icon.svg, form/app/assets/icon.svg


WIN_SIZES = (16, 20, 24, 32, 40, 48, 64, 256)


def win_icon_svg(px: int) -> str:
    """Windows: a subtly rounded square (corner 1/8 of the side, as Fluent's app tiles) in the room's dark, a pixel of
    air on every side at the small sizes; the plate on it, snapped to the icon's pixels up to 64 px."""
    pad = 1 if px <= 32 else round(px / 32)
    side = px - 2 * pad
    r = max(1.5, side / 8)
    k = side * (0.72 if px <= 32 else 0.64) / SIDE
    ox, oy = optical_centre()
    mx, my = px / 2 - ox * k, px / 2 - oy * k
    plate = snapped_body(DARK, k, mx, my) if px <= 64 else \
        f'<g transform="translate({mx:.3f} {my:.3f}) scale({k:.5f})">{mark_body(DARK)}</g>'
    grad = ("" if px <= 32 else
            f'<defs><linearGradient id="t" x1="0" y1="0" x2="0" y2="{px}" gradientUnits="userSpaceOnUse">'
            '<stop offset="0" stop-color="#2a2a2d"/><stop offset="1" stop-color="#111112"/></linearGradient></defs>')
    fill = "#1b1b1d" if px <= 32 else "url(#t)"
    edge = ("" if px <= 32 else
            f'<rect x="{pad + .5}" y="{pad + .5}" width="{side - 1}" height="{side - 1}" rx="{r - .5:g}" fill="none" '
            f'stroke="#fff" stroke-opacity="0.12" stroke-width="1"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {px} {px}" width="{px}" height="{px}"><title>Form Studio</title>'
            f'{grad}<rect x="{pad}" y="{pad}" width="{side}" height="{side}" rx="{r:g}" fill="{fill}"/>{edge}{plate}</svg>\n')


LINUX_SIZES = (16, 22, 24, 32, 48, 64, 128, 256, 512)


def linux_icon_svg(px: int | None = None) -> str:
    """Linux (freedesktop hicolor): the mark's own silhouette, no tile: the clay plate and the cyan datum, with a soft
    shadow under it so it reads on light and dark panels. px=None is the scalable SVG; small sizes are snapped."""
    if px is None or px > 48:
        n = px or 256
        k = n * 0.86 / SIDE
        ox, oy = optical_centre()
        mx, my = n / 2 - ox * k, n / 2 - oy * k
        sh = mark_body(DARK, "#000", "#000")
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{n}" height="{n}"><title>Form Studio</title>'
                f'<defs><filter id="s" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="1.4"/></filter>'
                f'<linearGradient id="c" x1="0" y1="0" x2="0" y2="98" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{CLAY_TOP}"/>'
                f'<stop offset="1" stop-color="{CLAY_FOOT}"/></linearGradient></defs>'
                f'<g transform="translate({mx:.3f} {my:.3f}) scale({k:.5f})">'
                f'<g transform="translate(0 2)" filter="url(#s)" opacity="0.45">{sh}</g>'
                f'<path d="{PLATE_D}" fill="none" stroke="#000" stroke-opacity="0.28" stroke-width="2.2" stroke-linejoin="round"/>'
                f'{mark_body(DARK, "url(#c)")}</g></svg>\n')
    k = px * 0.90 / SIDE
    o = (px - SIDE * k) / 2
    d, _ = snapped(k, o, o + 1)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {px} {px}" width="{px}" height="{px}"><title>Form Studio</title>'
            f'<path d="{d}" fill="#000" fill-opacity="0.35" fill-rule="evenodd"/>{snapped_body(DARK, k, o, o)}</svg>\n')


def tile_svg(px: int, share: float, radius: float = 0, bg: str = ROOM) -> str:
    """The mark on a near-black square (favicons, touch icons, avatars): `share` of the side, snapped when small."""
    k = px * share / SIDE
    o = (px - SIDE * k) / 2
    body = snapped_body(DARK, k, o, o) if px < 64 else \
        f'<g transform="translate({o:.3f} {o:.3f}) scale({k:.5f})">{mark_body(DARK)}</g>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {px} {px}" width="{px}" height="{px}"><title>Form Studio</title>'
            f'<rect width="{px}" height="{px}" rx="{radius * px / 64:g}" fill="{bg}"/>{body}</svg>\n')


# ── the reveal ───────────────────────────────────────────────────────────────────────────────────────────────
def _bezier(p, t):
    """y of the cubic-bezier easing p = (x1, y1, x2, y2) at time fraction t (Newton on x)."""
    x1, y1, x2, y2 = p
    u = t
    for _ in range(12):
        x = 3 * (1 - u) ** 2 * u * x1 + 3 * (1 - u) * u * u * x2 + u ** 3 - t
        dx = 3 * (1 - u) ** 2 * x1 + 6 * (1 - u) * u * (x2 - x1) + 3 * u * u * (1 - x2)
        if abs(dx) < 1e-9:
            break
        u = min(1.0, max(0.0, u - x / dx))
    return 3 * (1 - u) ** 2 * u * y1 + 3 * (1 - u) * u * u * y2 + u ** 3


def progress(name: str, ms: float) -> float:
    a, b = TIMELINE[name]
    t = min(1.0, max(0.0, (ms - a) / (b - a)))
    return _bezier(EASE, t)


def frame_body(c: dict, ms: float, word=None) -> str:
    """The reveal at `ms`, as plain geometry (for the GIF and the frame sheet): the same timeline as the CSS."""
    big, small = progress("big", ms), progress("small", ms)
    outer = [(46 * big, 0), (98 - 14 * small, 0), (98, 14 * small), (98, 98), (14 * small, 98), (0, 98 - 14 * small), (0, 46 * big)]
    stem, top, mid = progress("stem", ms), progress("top", ms), progress("mid", ms)
    y = 23 + 54 * stem
    xa, xb = 47 + 29 * top, 47 + 19 * mid
    pocket = [(30, 23), (xa, 23), (xa, min(39, y)), (47, min(39, y)), (47, min(47, y)), (xb, min(47, y)),
              (xb, min(62, y)), (47, min(62, y)), (47, y), (30, y)] if stem > 0 else []
    f = lambda v: f"{v:.3f}"   # noqa: E731
    d = poly_d(outer, f) + (poly_d(pocket, f) if pocket else "")
    stock = progress("stock", ms)
    dt = progress("datum", ms)
    da = min(1.0, max(0.0, ms / (TIMELINE["datum"][1] * 0.6)))
    out = (f'<g opacity="{stock:.3f}"><path d="{d}" fill="{c["plate"]}" fill-rule="evenodd"/></g>'
           f'<rect x="0" y="{-14 * (1 - dt):.3f}" width="18" height="18" fill="{c["datum"]}" opacity="{da:.3f}"/>')
    if word:
        w = progress("word", ms)
        out += (f'<g opacity="{w:.3f}" transform="translate({WORD_AT[0] - 10 * (1 - w):.3f} {WORD_AT[1]}) scale({WORD_K})">'
                f'<path fill="{c["ink"]}" d="{word[0]}"/><path fill="{c["ink2"]}" d="{word[1]}"/></g>')
    return out


def animated_svg(c: dict, wm=None, light=False) -> str:
    """The reveal in SVG + CSS, for <img> or inline use. Reduced motion shows the finished mark. The plate is a
    rectangle of stock under a mask; the cuts are the mask's black shapes growing from their corners, so when they
    finish, what is left is exactly the owner's plate."""
    T = TIMELINE
    ez = "cubic-bezier(%g,%g,%g,%g)" % EASE

    def anim(sel, name, key, origin=None):
        a, b = T[key]
        o = f"transform-box:fill-box;transform-origin:{origin};" if origin else ""
        return f"{sel}{{{o}animation:{name} {b - a}ms {ez} {a}ms both}}"
    css = "\n".join([
        anim("#stock", "fs-in", "stock"),
        anim("#datum", "fs-land", "datum"),
        anim("#c1", "fs-cut", "big", "0% 0%"),
        anim("#c2", "fs-cut", "small", "100% 0%"),
        anim("#c3", "fs-cut", "small", "0% 100%"),
        anim("#stem", "fs-plunge", "stem", "50% 0%"),
        anim("#arm1", "fs-feed", "top", "0% 50%"),
        anim("#arm2", "fs-feed", "mid", "0% 50%"),
        anim("#word", "fs-word", "word") if wm else "",
        "@keyframes fs-in{from{opacity:0}}",
        "@keyframes fs-land{from{transform:translateY(-14px);opacity:0}60%{opacity:1}}",
        "@keyframes fs-cut{from{transform:scale(0)}}",
        "@keyframes fs-plunge{from{transform:scaleY(0)}}",
        "@keyframes fs-feed{from{transform:scaleX(0)}}",
        "@keyframes fs-word{from{transform:translateX(-10px);opacity:0}}",
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}",
    ])
    mid = "fs-m-light" if light else "fs-m"
    # the cuts reach 2 units past the plate's edges, on the owner's chamfer lines (x+y=46, x-y=84, y-x=84), so no
    # hairline of stock is left along an edge; the arms overlap the stem by a unit for the same reason
    mask = (f'<mask id="{mid}" maskUnits="userSpaceOnUse" x="-6" y="-6" width="110" height="110">'
            '<rect x="-6" y="-6" width="110" height="110" fill="#fff"/>'
            '<path id="c1" d="M-2 -2H48L-2 48Z" fill="#000"/>'
            '<path id="c2" d="M82 -2H100V16Z" fill="#000"/>'
            '<path id="c3" d="M-2 82V100H16Z" fill="#000"/>'
            '<rect id="stem" x="30" y="23" width="17" height="54" fill="#000"/>'
            '<rect id="arm1" x="46" y="23" width="30" height="16" fill="#000"/>'
            '<rect id="arm2" x="46" y="47" width="20" height="15" fill="#000"/></mask>')
    body = (f"<defs><style>{css}</style>{mask}</defs>"
            f'<g mask="url(#{mid})"><rect id="stock" width="98" height="98" fill="{c["plate"]}"/></g>'
            f'<rect id="datum" width="18" height="18" fill="{c["datum"]}"/>')
    if wm:
        body += (f'<g id="word"><g transform="translate({WORD_AT[0]} {WORD_AT[1]}) scale({WORD_K})">'
                 f'<path fill="{c["ink"]}" d="{wm[0]}"/><path fill="{c["ink2"]}" d="{wm[1]}"/></g></g>')
        v = [float(x) for x in LOCK_VB.split()]
        return svg(LOCK_VB, v[2], v[3], body)
    return svg(MARK_VB, 108, 108, body)


# ── outputs ──────────────────────────────────────────────────────────────────────────────────────────────────
def build_sources(wm):
    print("brand/")
    write(HERE / "mark.svg", mark_svg(DARK))
    write(HERE / "mark-light.svg", mark_svg(LIGHT))
    write(HERE / "mark-mono.svg", mark_svg(MONO))
    for px in (16, 24, 32):
        write(HERE / f"mark-{px}.svg", mark_small_svg(DARK, px))
        write(HERE / f"mark-{px}-light.svg", mark_small_svg(LIGHT, px))
    write(HERE / "lockup.svg", lockup_svg(DARK, wm))
    write(HERE / "lockup-light.svg", lockup_svg(LIGHT, wm))
    write(HERE / "lockup-mono.svg", lockup_svg(MONO, wm))
    write(HERE / "wordmark.svg", wordmark_svg(DARK, wm))
    write(HERE / "wordmark-light.svg", wordmark_svg(LIGHT, wm))
    write(HERE / "icon.svg", icon_svg())
    write(HERE / "animated-mark.svg", animated_svg(DARK))
    write(HERE / "animated-mark-light.svg", animated_svg(LIGHT, light=True))
    write(HERE / "animated-lockup.svg", animated_svg(DARK, wm))
    write(HERE / "animated-lockup-light.svg", animated_svg(LIGHT, wm, light=True))
    write(HERE / "animated-mark-static.svg", mark_svg(DARK))
    write(HERE / "animated-mark-static-light.svg", mark_svg(LIGHT))


def build_app_icon():
    print("form/app/assets/")
    v = [float(x) for x in LOCK_VB.split()]
    h = round(32 * v[3] / SIDE)                       # the share card's lockup: the mark 32 px tall on the 1600x900 card
    save(render(lockup_svg(DARK, _masters()), round(h * v[2] / v[3]), h), ASSETS / "lockup-share.png")
    write(ASSETS / "icon.svg", icon_svg())
    save(icon_at(1024), ASSETS / "icon.png")
    save(icon_at(1024), ROOT / "plugins" / "form" / ".claude-plugin" / "icon.png")   # the Claude Code plugin's icon
    for px in (512, 256, 128, 64, 32, 16):
        save(icon_at(px), ASSETS / f"icon-{px}.png")
    if sys.platform == "darwin":
        with tempfile.TemporaryDirectory() as tmp:
            iset = Path(tmp) / "icon.iconset"
            iset.mkdir()
            for base in (16, 32, 128, 256, 512):          # 16 to 1024 px: every slot of an iconset, @1x and @2x
                icon_at(base).save(str(iset / f"icon_{base}x{base}.png"))
                icon_at(base * 2).save(str(iset / f"icon_{base}x{base}@2x.png"))
            subprocess.run(["iconutil", "-c", "icns", str(iset), "-o", str(ASSETS / "icon.icns")], check=True)
        print("   form/app/assets/icon.icns (iconutil: 16, 32, 128, 256, 512 at @1x and @2x)")
    else:
        print("   icon.icns not rebuilt: iconutil is macOS only")
    print("form/app/assets/windows/, icon.ico")
    imgs = {px: render(win_icon_svg(px), px) for px in WIN_SIZES}
    for px, im in imgs.items():
        save(im, ASSETS / "windows" / f"icon-{px}.png")
    pil = {px: to_pil(im) for px, im in imgs.items()}
    pil[256].save(ASSETS / "icon.ico", sizes=[(s, s) for s in WIN_SIZES], append_images=[pil[s] for s in WIN_SIZES[:-1]])
    print("   form/app/assets/icon.ico", list(WIN_SIZES))
    print("form/app/assets/linux/hicolor/")
    hic = ASSETS / "linux" / "hicolor"
    write(hic / "scalable" / "apps" / "form-studio.svg", linux_icon_svg())
    for px in LINUX_SIZES:
        save(render(linux_icon_svg(px), px), hic / f"{px}x{px}" / "apps" / "form-studio.png")


FAVICON_SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="{MARK_VB}" width="32" height="32"><title>Form Studio</title>
<style>.p{{fill:{INK_L}}}.d{{fill:{DATUM_L}}}@media (prefers-color-scheme:dark){{.p{{fill:{CLAY}}}.d{{fill:{DATUM}}}}}</style>
<path class="p" d="{PLATE_D}" fill-rule="evenodd"/><path class="d" d="{DATUM_D}"/></svg>
"""


def build_web(wm):
    print("brand/web/")
    write(WEB / "favicon.svg", FAVICON_SVG)          # follows the browser's light or dark tab
    save(render(tile_svg(32, 0.78, 14), 32), WEB / "favicon-32.png")
    ico = {px: to_pil(render(tile_svg(px, 0.78, 14), px)) for px in (16, 32, 48)}
    ico[48].save(WEB / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)], append_images=[ico[16], ico[32]])
    print("   brand/web/favicon.ico [16, 32, 48]")
    for px, name in ((180, "apple-touch-icon.png"), (192, "icon-192.png"), (512, "icon-512.png")):
        save(render(tile_svg(px, 0.56), px), WEB / name)
    save(render(tile_svg(512, 0.46), 512), WEB / "icon-maskable-512.png")   # inside the 80 % safe circle
    save(og_card(wm, 1200, 630), WEB / "og.png")
    print("brand/readme/")
    for name, c in (("lockup-dark", DARK), ("lockup-light", LIGHT)):
        t = lockup_svg(c, wm)
        write(README_DIR / f"{name}.svg", t)
        v = [float(x) for x in LOCK_VB.split()]
        save(render(t, round(v[2] * 192 / v[3]), 192), README_DIR / f"{name}.png")    # 96 px tall at 2x
    save(og_card(wm, 1200, 630, scale=2), README_DIR / "banner.png")
    save(og_card(wm, 1200, 630, scale=2, light=True), README_DIR / "banner-light.png")


def build_upload(wm):
    print("brand/upload/")
    save(og_card(wm, 1280, 640), UPLOAD / "github-social-preview-1280x640.png")
    save(render(tile_svg(500, 0.56), 500), UPLOAD / "avatar-500.png")
    save(render(tile_svg(512, 0.56), 512), UPLOAD / "discord-server-icon-512.png")
    save(discord_banner(wm), UPLOAD / "discord-banner-960x540.png")
    emoji = render(mark_svg(DARK), 128)
    save(emoji, UPLOAD / "discord-emoji-formstudio-128.png")
    save(render(mark_svg(LIGHT), 128), UPLOAD / "discord-emoji-formstudio-light-128.png")
    gif_reveal(UPLOAD / "discord-server-icon-animated-512.gif")


# ── the social card (1200x630, GitHub's 1280x640, the README banner at 2x) ────────────────────────────────────


def _geist(weight: int, px: int, mono: bool = False):
    """Geist (the website's copy, SIL OFL 1.1) at one weight, or the app's Geist Mono, as a QFont."""
    from PySide6.QtGui import QFont, QFontDatabase
    if mono:
        f = O._font("mono", weight, 0)
    else:
        from fontTools.ttLib import TTFont
        from fontTools.varLib import instancer
        tmp = Path(tempfile.gettempdir()) / f"form-geist-{weight}.ttf"
        if not tmp.exists():
            ft = instancer.instantiateVariableFont(TTFont(ASSETS / "fonts" / "Geist.ttf"), {"wght": weight})
            ft.save(tmp)
        fam = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(str(tmp)))[0]
        f = QFont(fam)
    f.setPixelSize(px)
    return f


def _painter(im: QImage, scale=1) -> QPainter:
    p = QPainter(im)
    p.scale(scale, scale)
    for h in (QPainter.RenderHint.Antialiasing, QPainter.RenderHint.SmoothPixmapTransform, QPainter.RenderHint.TextAntialiasing):
        p.setRenderHint(h)
    return p


WORKSPACE = ("#22282f", "#17181a")            # the workspace room, top to bottom (the app's 3D view)
WORKSPACE_LIGHT = ("#f4f2ee", "#e2dfd9")      # the same on paper


def _workspace(p: QPainter, W, H, light=False):
    top, foot = WORKSPACE_LIGHT if light else WORKSPACE
    g = QLinearGradient(0, 0, 0, H)
    g.setColorAt(0, QColor(top))
    g.setColorAt(1, QColor(foot))
    p.fillRect(QRectF(0, 0, W, H), g)


def og_card(wm, W: int, H: int, scale: int = 1, mark: float = 96, light: bool = False) -> QImage:
    """The lockup on the workspace room, two lines, and a real build drawn in the app's CAD look (brand/cad-part.png:
    the planetary gearbox from the engine's showcase export, flat grey with crisp edges; brand/cad_part.py).
    `mark` is the mark's height in px on the card."""
    from PySide6.QtGui import QFont
    c = LIGHT if light else DARK
    im = QImage(W * scale, H * scale, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(QColor(PAPER if light else ROOM))
    p = _painter(im, scale)
    _workspace(p, W, H, light)
    lk = lockup_svg(c, wm)
    left = 72 * W / 1200
    v = [float(x) for x in LOCK_VB.split()]
    lh = float(mark) * v[3] / SIDE                    # the lockup's box, so the plate itself is `mark` tall
    lw = lh * v[2] / v[3]
    part = HERE / "cad-part.png"
    if part.exists():
        pim = QImage(str(part))
        tw = 600 * W / 1200                           # the whole build, clear of the wordmark and the edge
        th = tw * pim.height() / pim.width()
        x, top = max(W - tw - 12 * W / 1200, left + lw + 8), (H - th) / 2 + 4
        p.drawImage(QRectF(x, top, tw, th), pim)
    size = 34
    lead = round(size * 1.38)
    cap = round(size * 0.4)
    block = lh + size * 1.6 + lead + cap * 3.4
    y = (H - block) / 2 - 2
    QSvgRenderer(QByteArray(lk.encode())).render(p, QRectF(left - 6 * lh / v[3], y, lw, lh))
    p.setFont(_geist(450, size))
    base = round(y + lh + size * 1.6)
    p.setPen(QColor(c["ink"]))
    p.drawText(round(left), base, "Describe anything.")
    p.setPen(QColor(c["ink2"]))
    p.drawText(round(left), base + lead, "The open-source AI CAD studio.")
    f = _geist(500, cap, mono=True)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, cap * 0.16)
    p.setFont(f)
    cy = base + lead + cap * 3.4
    accent = QColor(c["datum"])
    halo = QColor(accent)
    halo.setAlpha(56)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(halo)
    p.drawEllipse(QRectF(left - 4, cy - cap * 0.36 - 7, 14, 14))
    p.setBrush(accent)
    p.drawEllipse(QRectF(left, cy - cap * 0.36 - 3, 6, 6))
    p.setPen(accent)
    p.drawText(round(left + 20), round(cy), "AGPL-3.0 · MACOS · WINDOWS · LINUX")
    p.end()
    return im


def discord_banner(wm) -> QImage:
    """960x540: the lockup on the workspace room. Discord crops the banner's edges in places, so everything that
    matters sits in the middle half."""
    W, H = 960, 540
    im = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(QColor(ROOM))
    p = _painter(im)
    _workspace(p, W, H)
    v = [float(x) for x in LOCK_VB.split()]
    lh = 84 * v[3] / SIDE
    lw = lh * v[2] / v[3]
    QSvgRenderer(QByteArray(lockup_svg(DARK, wm).encode())).render(p, QRectF((W - lw) / 2, (H - lh) / 2, lw, lh))
    p.end()
    return im


def reveal_frame(ms: float, c=DARK, px=512, share=0.56, bg=ROOM, wm=None) -> QImage:
    """One frame of the reveal, drawn from the timeline (the same numbers the CSS uses)."""
    if wm:
        v = [float(x) for x in LOCK_VB.split()]
        body = f'<rect x="{v[0]}" y="{v[1]}" width="{v[2]}" height="{v[3]}" fill="{bg}"/>' + frame_body(c, ms, wm)
        t = svg(LOCK_VB, v[2], v[3], body)
        return render(t, px, round(px * v[3] / v[2]))
    k = px * share / SIDE
    o = (px - SIDE * k) / 2
    t = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {px} {px}" width="{px}" height="{px}">'
         f'<rect width="{px}" height="{px}" fill="{bg}"/>'
         f'<g transform="translate({o:.3f} {o:.3f}) scale({k:.5f})">{frame_body(c, ms)}</g></svg>')
    return render(t, px)


def gif_reveal(path: Path, px=512, fps=50, hold_ms=3000):
    """The animated Discord icon: the reveal, then the finished mark held, looping."""
    step = 1000 / fps
    frames, durations = [], []
    t = 0.0
    while t <= REVEAL_MS:
        frames.append(to_pil(reveal_frame(t, px=px)).convert("RGB"))
        durations.append(round(step))
        t += step
    frames.append(to_pil(reveal_frame(REVEAL_MS, px=px)).convert("RGB"))
    durations.append(hold_ms)
    pal = [f.quantize(colors=64, method=2) for f in frames]
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True, disposal=1)
    print("  ", path.relative_to(ROOT), f"{px}x{px}, {len(frames)} frames, {path.stat().st_size // 1024} KB")


# ── previews, to look at ─────────────────────────────────────────────────────────────────────────────────────
def build_previews(wm):
    from PySide6.QtGui import QFont
    print("brand/previews/")
    lab = _geist(500, 13, mono=True)

    def sheet(bg, ink, c, name):
        sizes = (16, 24, 32, 64, 256)
        W, H = 1260, 520
        im = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
        im.fill(QColor(bg))
        p = _painter(im)
        p.setFont(lab)
        x = 40
        for px in sizes:
            m = render(mark_small_svg(c, px) if px <= 32 else svg(f"0 0 {SIDE} {SIDE}", px, px, mark_body(c)), px)
            p.drawImage(x, 300 - px, m)           # 1:1, as it shows on screen
            zw = 0
            if px <= 32:                          # and magnified (nearest neighbour, whole pixels) to see the pixels
                zw = px * {16: 8, 24: 6, 32: 5}[px]
                p.drawImage(x, 330, m.scaled(zw, zw, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation))
            p.setPen(QColor(ink))
            p.drawText(x, 318, f"{px} px" + (f"  (x{zw // px} below)" if zw else ""))
            x += max(px, zw, 120) + 40
        p.end()
        save(im, PREVIEWS / name)
    sheet(ROOM, INK2, DARK, "mark-sizes-dark.png")
    sheet(PAPER, INK2_P, LIGHT, "mark-sizes-light.png")

    # the app icon at Dock sizes (1x and 2x of 16, 32, 64, 128, 256), on a dark and a light desktop
    W, H = 1260, 620
    im = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(QColor("#1c1c1e"))
    p = _painter(im)
    p.fillRect(QRectF(0, H / 2, W, H / 2), QColor("#e9e7e3"))
    p.setFont(lab)
    for row, (y0, ink) in enumerate(((20, "#a9a8a5"), (H / 2 + 20, "#5d5c59"))):
        x = 30
        for px in (16, 32, 64, 128, 256):
            p.drawImage(round(x), round(y0 + 256 - px), icon_at(px))
            p.setPen(QColor(ink))
            p.drawText(round(x), round(y0 + 256 + 22), f"{px}")
            x += max(px, 60) + 36
        x += 40
        for px in (48, 64, 96, 128):          # Dock tile sizes (pt) as drawn at 2x and shown at 1x
            img = icon_at(px * 2).scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            p.drawImage(round(x), round(y0 + 256 - px), img)
            p.setPen(QColor(ink))
            p.drawText(round(x), round(y0 + 256 + 22), f"Dock {px}")
            x += px + 36
    p.end()
    save(im, PREVIEWS / "app-icon-dock-sizes.png")

    # the reveal, frame by frame (mark and lockup, dark and light)
    times = (0, 80, 160, 240, 320, 420, 500, 580, 660, 760, 860)
    cell = 150
    im = QImage(cell * len(times), cell * 2 + 260, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(QColor(ROOM))
    p = _painter(im)
    p.setFont(lab)
    for i, t in enumerate(times):
        p.drawImage(i * cell, 0, reveal_frame(t, DARK, cell, 0.56))
        p.drawImage(i * cell, cell, reveal_frame(t, LIGHT, cell, 0.56, PAPER))
        p.setPen(QColor(INK2))
        p.drawText(i * cell + 8, 16, f"{t} ms")
    lw = cell * len(times) // 2
    for j, t in enumerate((420, 860)):
        p.drawImage(j * lw, cell * 2, reveal_frame(t, DARK, lw, wm=wm))
    p.end()
    save(im, PREVIEWS / "reveal-frames.png")
    build_os_previews()
    del QFont


def build_os_previews():
    """brand/previews/os-icons.png: each system's icon at its common sizes, 1:1, on a light and a dark desktop."""
    rows = [("macOS", [16, 32, 64, 128, 256], icon_at, ("#e8e6e3", "#1e1e20")),
            ("Windows", list(WIN_SIZES), lambda px: render(win_icon_svg(px), px), ("#f3f3f3", "#202020")),
            ("Linux", [16, 22, 24, 32, 48, 64, 128, 256], lambda px: render(linux_icon_svg(px), px), ("#fafafa", "#242424"))]
    lab = _geist(500, 13, mono=True)
    W, rh = 1400, 300
    im = QImage(W, rh * 6, QImage.Format.Format_ARGB32_Premultiplied)
    p = _painter(im)
    p.setFont(lab)
    y = 0
    for name, sizes, draw, grounds in rows:
        for g, ground in enumerate(grounds):
            p.fillRect(QRectF(0, y, W, rh), QColor(ground))
            ink = QColor("#5d5c59" if g == 0 else "#a9a8a5")
            p.setPen(ink)
            p.drawText(24, y + 28, f"{name} · {'light' if g == 0 else 'dark'}")
            x = 24
            for px in sizes:
                p.drawImage(x, y + 270 - px, draw(px))
                p.drawText(x, y + rh - 10, f"{px}")
                x += max(px, 34) + 22
            y += rh
    p.end()
    save(im, PREVIEWS / "os-icons.png")


def build_qml(wm):
    form_d, studio_d = wm
    write(ROOT / "form" / "app" / "qml" / "Form" / "LogoPaths.js",
          "// Generated by brand/build.py from brand/masters/ (the Matriz mark and its lockup). Do not edit by hand.\n"
          "// The wordmark is \"Form Studio\" in Instrument Sans (SIL OFL 1.1) as outlines; the plate is in its own 98-unit square.\n"
          ".pragma library\n"
          f'var form = "{form_d}"\n'
          f'var studio = "{studio_d}"\n'
          "var width = 5667.4\n"
          "var capHeight = 720.0\n"
          f"var outer = {[list(q) for q in OUTER]}\n"
          f"var pocket = {[list(q) for q in POCKET]}\n"
          f"var side = {SIDE}\n"
          f"var wordX = {WORD_AT[0]}\nvar wordY = {WORD_AT[1]}\nvar wordK = {WORD_K}\n")


def copy_to_site():
    """Only with --site: the web files into site/ (the site's owner runs this; brand/ROLLOUT.md)."""
    print("site/")
    for src, dst in (("web/favicon.svg", "assets/favicon.svg"), ("web/favicon-32.png", "assets/favicon.png"),
                     ("web/apple-touch-icon.png", "assets/apple-touch-icon.png"), ("web/icon-192.png", "assets/icon-192.png"),
                     ("web/icon-512.png", "assets/icon-512.png"), ("web/og.png", "assets/og.png"),
                     ("web/favicon.ico", "favicon.ico"), ("lockup.svg", "assets/lockup.svg"),
                     ("lockup-light.svg", "assets/lockup-light.svg")):
        shutil.copyfile(HERE / src, SITE / dst)
        print("  ", (SITE / dst).relative_to(ROOT))


def main():
    QGuiApplication(sys.argv[:1])
    _check_polys()
    wm = _masters()
    build_sources(wm)
    build_app_icon()
    build_web(wm)
    build_upload(wm)
    build_previews(wm)
    build_qml(wm)
    if "--site" in sys.argv:
        copy_to_site()


if __name__ == "__main__":
    main()
