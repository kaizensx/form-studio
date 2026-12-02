"""Raster drawings (a PNG or JPEG of a sheet, a scanned PDF): crops an agent can read, the views on the sheet and an
optional reading of the text.

A drawing sent as a picture is usually 1500-3000 px across with dimension text 8-12 px high: readable only when the
reader can look closer. Everything here is about looking closer, never about guessing:

    from form.drawing import raster
    pg = raster.load("sheet.png")                      # or a PDF page: raster.load("sheet.pdf", page=2)
    img, info = raster.crop(pg, [0.1, 0.2, 0.4, 0.5], scale=3)   # fractions or pixels of the page
    found = raster.views(pg)                           # view rectangles, the title block, notes, names by layout
    words = raster.ocr(pg)                             # {"available": False, "why", "how"} without an OCR module

Coordinates are the page image's pixels, origin top left, y down; a region given with every number at most 1 is a
fraction of the page. A PDF page is addressed in the pixels of its render at PDF_BASE_PX on the long side (the image
read_document shows), and a crop of a PDF is rendered again at the higher resolution, so it holds real detail.

What each step trusts:
- Views: ink is grouped into blocks by the white space between them; the sheet frame and its zone marks are taken
  off first. A block is the title block when it sits in the frame's lower right corner, notes when it holds no long
  straight lines, an isometric when its lines run at 30 degrees, a section when it carries 45-degree hatching. Names
  (front, top, side) come from how the blocks line up and are always marked as read from the layout.
- OCR is an optional module (an ONNX text detector and recogniser, or a Tesseract program when one is installed).
  Every word has its box and the engine's confidence; a word below CONFIDENT, or one whose digits could be letters,
  is marked unsure. Symbols (diameter, plus-minus, degree) are often dropped by OCR engines: each result says so.
"""
from __future__ import annotations

import hashlib
import io
import math
import re
from pathlib import Path

import numpy as np

PDF_BASE_PX = 2000                 # documents.render's max_px: the full page read_document returns
MAX_OUT_PX = 2400                  # the long side of a crop sent back (a vision model sees about 1600 px anyway)
CONFIDENT = 0.9                    # an OCR word below this confidence is marked unsure
MAX_PAGE_EDGE = 8000               # a picture larger than this (long side) is read at a reduced size
MAX_PAGE_PIXELS = 40_000_000       # ... and so is one with more pixels than this (about 600 dpi on A3)
RASTER = (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".gif")


class RasterError(ValueError):
    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint


# ── the page ───────────────────────────────────────────────────────────────

class Page:
    """One page as an image: a raster file at its own pixels, or a PDF page rendered at PDF_BASE_PX."""

    def __init__(self, path: Path, kind: str, number: int, image, pages: int = 1, pt_size=None, base=1.0):
        self.downscaled = None              # {"factor", "original_px", "page_px"} when the picture was too large
        was = list(image.size)
        image, k = _capped(image)
        if k > 1:
            self.downscaled = {"factor": round(k, 4), "original_px": was,
                               "page_px": list(image.size),
                               "note": "the picture was larger than Form Studio reads at once; it was reduced and "
                                       "every pixel coordinate is of the reduced page"}
            base = base / k
        self.path, self.kind, self.number, self.image, self.pages = path, kind, number, image, pages
        self.pt_size = pt_size              # a PDF page's size in points
        self.base = base                    # a PDF page: pixels per point of the page image
        self.size = image.size              # (W, H) px

    @property
    def mm_per_px(self) -> float | None:
        """Sheet millimetres per page pixel when the page says (a PDF); None for a picture (its dpi is unknown)."""
        return 25.4 / 72.0 / self.base if self.kind == "pdf" else None

    def key(self) -> str:
        h = hashlib.sha256(self.path.read_bytes()).hexdigest()[:12]
        return f"{h}-p{self.number}"


def _capped(im):
    """The image reduced (area average) to at most MAX_PAGE_EDGE on its long side and MAX_PAGE_PIXELS in all,
    and the factor it was reduced by (1.0 when it fits)."""
    from PIL import Image
    W, H = im.size
    k = max(1.0, max(W, H) / MAX_PAGE_EDGE, math.sqrt(W * H / MAX_PAGE_PIXELS))
    if k <= 1.0:
        return im, 1.0
    w, h = max(1, int(W / k)), max(1, int(H / k))
    return im.resize((w, h), Image.BOX), max(W / w, H / h)


def depth8(im):
    """A 16-bit or 32-bit grey picture as 8-bit grey, stretched over the values it really holds (a 16-bit scan
    often uses only part of its range: clipping it at 255 would read the whole sheet as white)."""
    from PIL import Image
    if im.mode not in ("I", "F") and not im.mode.startswith("I;16"):
        return im
    a = np.asarray(im).astype(np.float64)
    lo, hi = float(a.min()), float(a.max())
    if hi <= lo:
        return Image.new("L", im.size, 255 if hi > 0 else 0)
    return Image.fromarray(np.round((a - lo) * (255.0 / (hi - lo))).astype(np.uint8), "L")


def _flat(im):
    from PIL import Image
    im = depth8(im)
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        return bg.convert("RGB")
    return im.convert("RGB")


def load(path, page: int = 1) -> Page:
    """The page of a PNG, JPEG, WebP, TIFF or BMP file, or of a PDF (rendered as read_document shows it)."""
    from PIL import Image, ImageOps
    p = Path(path).expanduser()
    if not p.is_file():
        raise RasterError(f"there is no file at {path}", "Give the absolute path of the drawing.")
    head = p.read_bytes()[:8]
    if p.suffix.lower() == ".pdf" or head.startswith(b"%PDF"):
        import pypdfium2 as pdfium
        try:
            doc = pdfium.PdfDocument(str(p))
        except Exception as e:  # noqa: BLE001  (pdfium raises its own error types)
            raise RasterError(f"not a readable PDF: {e}", "Export the drawing again as PDF or PNG.") from e
        if not 1 <= page <= len(doc):
            raise RasterError(f"the PDF has {len(doc)} page(s), not page {page}")
        pg = doc[page - 1]
        w, h = pg.get_size()
        base = min(3.0, PDF_BASE_PX / max(w, h))
        im = pg.render(scale=base).to_pil().convert("RGB")
        return Page(p, "pdf", page, im, len(doc), (w, h), base)
    try:
        im = Image.open(p)
        im.load()
    except Exception as e:  # noqa: BLE001  (PIL's errors for a damaged or unknown file)
        raise RasterError(f"not an image Form Studio can open: {e}", "Send PNG, JPEG, WebP or PDF.") from e
    n = getattr(im, "n_frames", 1)
    if page > 1:
        if page > n:
            raise RasterError(f"the image has {n} page(s), not page {page}")
        im.seek(page - 1)
    im = ImageOps.exif_transpose(im)           # a phone photo stored sideways: turned as its EXIF says
    return Page(p, "image", page, _flat(im), n)


def parse_region(region, size) -> tuple[int, int, int, int]:
    """[x0, y0, x1, y1] as page pixels; every number at most 1 means fractions of the page."""
    W, H = size
    try:
        r = [float(v) for v in region]
    except (TypeError, ValueError):
        raise RasterError("region must be four numbers [x0, y0, x1, y1]") from None
    if len(r) != 4 or any(not math.isfinite(v) for v in r):
        raise RasterError("region must be four numbers [x0, y0, x1, y1]")
    if all(0.0 <= v <= 1.0 for v in r):
        r = [r[0] * W, r[1] * H, r[2] * W, r[3] * H]
    x0, x1 = sorted((r[0], r[2]))
    y0, y1 = sorted((r[1], r[3]))
    x0, y0 = max(0, int(math.floor(x0))), max(0, int(math.floor(y0)))
    x1, y1 = min(W, int(math.ceil(x1))), min(H, int(math.ceil(y1)))
    if x1 - x0 < 2 or y1 - y0 < 2:
        raise RasterError(f"the region {list(region)} holds nothing of the {W} x {H} px page",
                          "Give pixels of the page image or fractions (0 to 1) from its top left.")
    return x0, y0, x1, y1


def crop(pg: Page, region, scale: float = 2.0):
    """The region enlarged `scale` times (1 to 6). A PDF is rendered again at that resolution (real detail); a picture
    is resampled (Lanczos: larger, not sharper). The long side is held to MAX_OUT_PX. Returns (PIL image, info)."""
    from PIL import Image
    x0, y0, x1, y1 = parse_region(region, pg.size)
    s = min(max(float(scale or 1.0), 1.0), 6.0)
    s_eff = min(s, MAX_OUT_PX / max(x1 - x0, y1 - y0))
    if pg.kind == "pdf":
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(pg.path))
        page = doc[pg.number - 1]
        Wp, Hp = pg.pt_size
        b = pg.base
        cut = (x0 / b, Hp - y1 / b, Wp - x1 / b, y0 / b)          # (left, bottom, right, top) points cut off
        im = page.render(scale=b * s_eff, crop=cut).to_pil().convert("RGB")
        how = "rendered again from the PDF at this resolution"
        text = ""
        try:
            text = page.get_textpage().get_text_bounded(x0 / b, Hp - y1 / b, x1 / b, Hp - y0 / b).strip()
        except Exception:  # noqa: BLE001  (a page without a text layer)
            text = ""
    else:
        im = pg.image.crop((x0, y0, x1, y1))
        if abs(s_eff - 1.0) > 1e-6:
            im = im.resize((max(1, round((x1 - x0) * s_eff)), max(1, round((y1 - y0) * s_eff))), Image.LANCZOS)
        how = "resampled from the picture (larger, not sharper)"
        text = ""
    W, H = pg.size
    info = {"page": pg.number, "page_px": [W, H], "region_px": [x0, y0, x1, y1],
            "region_frac": [round(x0 / W, 4), round(y0 / H, 4), round(x1 / W, 4), round(y1 / H, 4)],
            "scale": round(s_eff, 3), "out_px": list(im.size), "how": how}
    if s_eff < s - 1e-6:
        info["scale_note"] = f"scale held to {s_eff:.2f} so the image stays within {MAX_OUT_PX} px; ask for a smaller region"
    if text:
        info["text"] = text[:3000]
    return im, info


def with_grid(im, page_size=None):
    """The page with a faint pixel grid and labelled ticks, so a region can be chosen by eye. Labels are page pixels
    (page_size: the page's own size when `im` is a reduced copy)."""
    from PIL import ImageDraw, ImageFont
    im = im.convert("RGB").copy()
    W, H = im.size
    PW, PH = page_size or (W, H)
    k = W / PW
    raw = max(PW, PH) / 16
    step = next(s for s in (25, 50, 100, 200, 250, 500, 1000, 2000, 5000) if s >= raw)
    d = ImageDraw.Draw(im, "RGBA")
    try:
        font = ImageFont.load_default(size=max(10, int(min(W, H) / 60)))
    except TypeError:                                  # Pillow before 10.1
        font = ImageFont.load_default()
    for x in range(0, PW + 1, step):
        X = x * k
        d.line([(X, 0), (X, H)], fill=(0, 120, 255, 60), width=1)
        d.text((X + 2, 2), str(x), fill=(0, 90, 220, 255), font=font)
    for y in range(0, PH + 1, step):
        Y = y * k
        d.line([(0, Y), (W, Y)], fill=(0, 120, 255, 60), width=1)
        d.text((2, Y + 2), str(y), fill=(0, 90, 220, 255), font=font)
    return im


def png(im) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


# ── ink, runs and blocks ───────────────────────────────────────────────────

def gray(im) -> np.ndarray:
    g = np.asarray(im.convert("L"), dtype=np.uint8)
    if float(np.median(g)) < 110:                      # a dark sheet (light lines): read it as paper
        g = 255 - g
    return g


def ink_of(g: np.ndarray) -> np.ndarray:
    paper = float(np.percentile(g, 90))
    t = min(210.0, max(100.0, paper - 55.0))
    return g < t


def _runs(mask: np.ndarray):
    """Horizontal runs of True: (row, start, end) arrays, end exclusive."""
    m = np.pad(mask, ((0, 0), (1, 1))).astype(np.int8)
    d = np.diff(m, axis=1)
    ys, xs = np.nonzero(d == 1)
    _, xe = np.nonzero(d == -1)
    return ys, xs, xe


def long_run_mask(mask: np.ndarray, min_len: int) -> np.ndarray:
    """Pixels that lie on a horizontal or vertical straight run at least min_len long."""
    out = np.zeros_like(mask)
    ys, xs, xe = _runs(mask)
    keep = (xe - xs) >= min_len
    for y, a, b in zip(ys[keep], xs[keep], xe[keep]):
        out[y, a:b] = True
    ys, xs, xe = _runs(mask.T)
    keep = (xe - xs) >= min_len
    for x, a, b in zip(ys[keep], xs[keep], xe[keep]):
        out[a:b, x] = True
    return out


def _frame(ink: np.ndarray):
    """The sheet's border lines (runs longer than 55 % of the page near its edges) and the area inside the innermost
    of them. Returns (content box [x0, y0, x1, y1], mask of the border's pixels)."""
    H, W = ink.shape
    border = np.zeros_like(ink)
    box = [0, 0, W, H]
    ys, xs, xe = _runs(ink)
    keep = (xe - xs) >= 0.55 * W
    rows = sorted(set(int(y) for y in ys[keep]))
    for y, a, b in zip(ys[keep], xs[keep], xe[keep]):
        border[y, a:b] = True
    cs, ys2, ye2 = _runs(ink.T)
    keep2 = (ye2 - ys2) >= 0.55 * H
    cols = sorted(set(int(x) for x in cs[keep2]))
    for x, a, b in zip(cs[keep2], ys2[keep2], ye2[keep2]):
        border[a:b, x] = True
    top = [y for y in rows if y < 0.15 * H]
    bot = [y for y in rows if y > 0.85 * H]
    lef = [x for x in cols if x < 0.15 * W]
    rig = [x for x in cols if x > 0.85 * W]
    if top:
        box[1] = max(top) + 1
    if bot:
        box[3] = min(bot)
    if lef:
        box[0] = max(lef) + 1
    if rig:
        box[2] = min(rig)
    return box, border, bool(top or bot or lef or rig)


def _maxpool(mask: np.ndarray, c: int) -> np.ndarray:
    H, W = mask.shape
    Hc, Wc = -(-H // c), -(-W // c)
    m = np.zeros((Hc * c, Wc * c), bool)
    m[:H, :W] = mask
    return m.reshape(Hc, c, Wc, c).any(axis=(1, 3))


def _dilate(G: np.ndarray, r: int) -> np.ndarray:
    if r <= 0:
        return G.copy()
    S = np.pad(G.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    H, W = G.shape
    y0 = np.clip(np.arange(H) - r, 0, H)
    y1 = np.clip(np.arange(H) + r + 1, 0, H)
    x0 = np.clip(np.arange(W) - r, 0, W)
    x1 = np.clip(np.arange(W) + r + 1, 0, W)
    tot = S[y1][:, x1] - S[y0][:, x1] - S[y1][:, x0] + S[y0][:, x0]
    return tot > 0


def label(G: np.ndarray) -> tuple[np.ndarray, int]:
    """8-connected components of a boolean grid."""
    try:
        from scipy import ndimage
        lab, n = ndimage.label(G, structure=np.ones((3, 3), int))
        return lab, int(n)
    except ImportError:
        pass
    from collections import deque
    H, W = G.shape
    lab = np.zeros((H, W), np.int32)
    n = 0
    for y0, x0 in zip(*np.nonzero(G)):
        if lab[y0, x0]:
            continue
        n += 1
        lab[y0, x0] = n
        q = deque([(y0, x0)])
        while q:
            y, x = q.popleft()
            for dy in (-1, 0, 1):
                yy = y + dy
                if yy < 0 or yy >= H:
                    continue
                for dx in (-1, 0, 1):
                    xx = x + dx
                    if 0 <= xx < W and G[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n
                        q.append((yy, xx))
    return lab, n


def _slant(sub: np.ndarray, deg: float, L: int) -> float:
    """Share of the ink that lies on straight runs at least L long at `deg` degrees (the block turned so those lines
    run across, then its horizontal runs counted). Text and circles have none; hatching and isometric edges do."""
    from PIL import Image
    if sub.shape[0] < 4 or sub.shape[1] < 4 or not sub.any():
        return 0.0
    im = Image.fromarray((sub * 255).astype(np.uint8)).rotate(deg, resample=Image.BILINEAR, expand=True)
    m = np.asarray(im) > 60
    m = m | np.roll(m, 1, axis=0)                         # a stepped line keeps its run across two rows
    ys, xs, xe = _runs(m)
    long = (xe - xs) >= L
    return float(np.sum((xe - xs)[long])) / (2.0 * max(1, int(sub.sum())))


def views(pg: Page) -> dict:
    """The blocks on the sheet: {"blocks": [{"id", "kind", "box", "box_frac", ...}], "names", "frame", ...}.
    kind: view (orthographic), isometric, section (hatched view), title_block, table, notes. Names by layout only."""
    g = gray(pg.image)
    ink = ink_of(g)
    H, W = ink.shape
    content, border, framed = _frame(ink)
    work = ink & ~border
    keep = np.zeros_like(work)
    x0, y0, x1, y1 = content
    keep[y0:y1, x0:x1] = True
    work &= keep
    total = int(work.sum())
    out = {"page_px": [W, H], "frame": {"found": framed, "content_px": content}, "blocks": [], "names": {},
           "evidence": "computed from the picture: ink grouped by the white space between blocks"}
    if pg.downscaled:
        out["downscaled"] = pg.downscaled
    if total < 0.0002 * W * H:
        out["empty"] = True
        return out
    c = max(1, round(max(W, H) / 3000))
    G = _maxpool(work, c)
    lab, n = label(G)                                      # touching strokes: a view's outline is one piece
    rr, cc = np.nonzero(lab)
    ll = lab[rr, cc]
    big = np.iinfo(np.int64).max
    mnr, mnc = np.full(n + 1, big), np.full(n + 1, big)
    mxr, mxc = np.full(n + 1, -1), np.full(n + 1, -1)
    np.minimum.at(mnr, ll, rr)
    np.minimum.at(mnc, ll, cc)
    np.maximum.at(mxr, ll, rr)
    np.maximum.at(mxc, ll, cc)
    cnt = np.bincount(ll, minlength=n + 1)
    pieces = []
    for k in range(1, n + 1):
        if mxr[k] < 0:
            continue
        bx = [int(mnc[k] * c), int(mnr[k] * c), int(min(W, (mxc[k] + 1) * c)), int(min(H, (mxr[k] + 1) * c))]
        pieces.append({"box": bx, "ink": int(cnt[k]) * c * c, "k": k})
    M = max(W, H)
    top_ink = max(q["ink"] for q in pieces)
    cores, rest = [], []
    for q in pieces:
        bw, bh = q["box"][2] - q["box"][0], q["box"][3] - q["box"][1]
        ok = bw >= 0.035 * M and bh >= 0.035 * M and q["ink"] >= 0.04 * top_ink
        if ok:      # an outline encloses its part's area; a dimension's lines and extension lines enclose nothing
            r0, c0 = mnr[q["k"]], mnc[q["k"]]
            sub = lab[r0:mxr[q["k"]] + 1, c0:mxc[q["k"]] + 1] == q["k"]
            share, ib = _enclosed(sub, box=True)
            ok = share >= 0.08
            if ok and ib:   # the outline's own extent: the area it closes, not a leader drawn off it
                q["core"] = [int((c0 + ib[0]) * c), int((r0 + ib[1]) * c), int((c0 + ib[2]) * c), int((r0 + ib[3]) * c)]
        (cores if ok else rest).append(q)
    cores = _merge_contained(cores)
    for v in cores:
        v.setdefault("core", list(v["box"]))
    reach = 0.035 * M
    for _ in range(2):                                     # dimensions, then their numbers, join the nearest view
        left = []
        for q in sorted(rest, key=lambda q: min((_gap(v["box"], q["box"]) for v in cores), default=1e9)):
            host = min(cores, key=lambda v: _gap(v["box"], q["box"])) if cores else None
            if host is not None and _gap(host["box"], q["box"]) <= reach:
                hb, bb = host["box"], q["box"]
                host["box"] = [min(hb[0], bb[0]), min(hb[1], bb[1]), max(hb[2], bb[2]), max(hb[3], bb[3])]
                host["ink"] += q["ink"]
            else:
                left.append(q)
        rest = left
    # what joined nothing: notes when it is a sizeable block of text, else dropped as marks
    if rest:
        c2 = max(1, round(M / 400))
        lab2, n2 = label(_dilate(_maxpool(_paint(rest, W, H), c2), 3))
        for k in range(1, n2 + 1):
            rr, cc = np.nonzero(lab2 == k)
            bx = [int(cc.min() * c2), int(rr.min() * c2), int(min(W, (cc.max() + 1) * c2)), int(min(H, (rr.max() + 1) * c2))]
            if (bx[2] - bx[0]) * (bx[3] - bx[1]) >= 0.0015 * W * H:
                cores.append({"box": bx, "ink": int(work[bx[1]:bx[3], bx[0]:bx[2]].sum()), "loose": True})
    blocks = _merge_contained(cores)
    L = max(8, round(0.006 * M))
    cw, ch = x1 - x0, y1 - y0
    for b in blocks:
        bx = b["box"]
        sub = work[bx[1]:bx[3], bx[0]:bx[2]]
        cb = b.get("core") or bx
        core = work[cb[1]:cb[3], cb[0]:cb[2]]
        lr = long_run_mask(sub, L)
        b["straight"] = round(float(lr.sum()) / max(1, int(sub.sum())), 3)
        bw, bh = bx[2] - bx[0], bx[3] - bx[1]
        near_r = bx[2] >= x1 - 0.03 * cw
        near_b = bx[3] >= y1 - 0.03 * ch
        near_t = bx[1] <= y0 + 0.03 * ch
        near_l = bx[0] <= x0 + 0.03 * cw
        Ls = max(2 * L, round(0.015 * M))                  # longer than a turned axis line's stair step
        sl = {d: _slant(core, float(d), Ls) for d in (0, 15, 30, 45, 75, 90, 105, 135, 150, 165)}
        base = float(np.median([sl[15], sl[75], sl[105], sl[165]])) + 0.01
        b["slant"] = {str(k): round(v, 3) for k, v in sl.items()}
        if b.get("loose"):
            kind = "notes"
        elif near_r and near_b and bw < 0.6 * cw and bh < 0.45 * ch and b["straight"] > 0.25:
            kind = "title_block"
        elif (near_t or near_b) and (near_r or near_l) and b["straight"] > 0.35 and bw < 0.5 * cw and bh < 0.3 * ch \
                and _gridlike(sub):
            kind = "table"
        elif (sl[30] > 2.5 * base and sl[150] > 2.5 * base and sl[30] + sl[150] > 0.12) or (
                min(sl[0], sl[90]) < 0.15 * max(sl[0], sl[90]) and sl[15] + sl[30] + sl[150] + sl[165] > 0.15):
            kind = "isometric"
        elif max(sl[45], sl[135]) > 4 * base and max(sl[45], sl[135]) > 0.12:
            kind = "section"
        elif b["straight"] < 0.15:
            # one connected drawing of curves (ellipses of a turned part seen at an angle) is a pictorial view; a
            # block of loose glyphs is text
            kind = "isometric" if "core" in b and b["ink"] > 0 else "notes"
        else:
            kind = "view"
        b["kind"] = kind
        b.pop("loose", None)
        if "core" in b:
            b["outline_px"] = b.pop("core")
    blocks = [b for b in blocks if b["kind"] != "mark"]
    blocks.sort(key=lambda b: (b["kind"] not in ("view", "section", "isometric"), b["box"][1] // max(1, H // 8),
                               b["box"][0]))
    for i, b in enumerate(blocks, 1):
        b["id"] = f"V{i}" if b["kind"] in ("view", "section", "isometric") else f"B{i}"
        bx = b["box"]
        b["box_frac"] = [round(bx[0] / W, 4), round(bx[1] / H, 4), round(bx[2] / W, 4), round(bx[3] / H, 4)]
        for k in ("k", "ink", "slant"):                     # the reader's own working
            b.pop(k, None)
    out["blocks"] = blocks
    out["names"] = name_views(blocks)
    return out


def _enclosed(mask: np.ndarray, box: bool = False):
    """Share of a piece's box that its strokes close off from the outside (a view's outline: most of it). box=True
    also returns the box of that closed-off area, padded by 2 px for the strokes ([x0, y0, x1, y1] in the mask)."""
    P = 5
    m = _dilate(np.pad(mask, P), 2)              # corners a low-resolution picture leaves a pixel open
    lab, _ = label(~m)
    inner = (~m) & (lab != lab[0, 0])
    share = int(inner.sum()) / max(1, mask.size)
    if not box:
        return share
    if not inner.any():
        return share, None
    rr, cc = np.nonzero(inner)
    h, w = mask.shape
    return share, [max(0, cc.min() - P - 4), max(0, rr.min() - P - 4), min(w, cc.max() - P + 5), min(h, rr.max() - P + 5)]


def _paint(pieces: list, W: int, H: int) -> np.ndarray:
    m = np.zeros((H, W), bool)
    for q in pieces:
        b = q["box"]
        m[b[1]:b[3], b[0]:b[2]] = True
    return m


def _gap(a, b) -> float:
    dx = max(0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0, max(a[1], b[1]) - min(a[3], b[3]))
    return math.hypot(dx, dy)


def _gridlike(sub: np.ndarray) -> bool:
    """A table: several long horizontal lines across most of its width."""
    if sub.shape[1] < 10:
        return False
    rows = (sub.sum(1) > 0.7 * sub.shape[1]).astype(np.int8)
    return int(np.sum(np.diff(np.pad(rows, 1)) == 1)) >= 3


def _merge_contained(blocks: list) -> list:
    blocks = sorted(blocks, key=lambda b: -(b["box"][2] - b["box"][0]) * (b["box"][3] - b["box"][1]))
    out = []
    for b in blocks:
        x0, y0, x1, y1 = b["box"]
        a = (x1 - x0) * (y1 - y0)
        host = None
        for o in out:
            ox0, oy0, ox1, oy1 = o["box"]
            iw = max(0, min(x1, ox1) - max(x0, ox0))
            ih = max(0, min(y1, oy1) - max(y0, oy0))
            if a and iw * ih >= 0.8 * a:
                host = o
                break
        if host:
            hb = host["box"]
            host["box"] = [min(hb[0], x0), min(hb[1], y0), max(hb[2], x1), max(hb[3], y1)]
            host["ink"] += b["ink"]
            if "core" in b:
                hc = host.get("core") or b["core"]
                host["core"] = [min(hc[0], b["core"][0]), min(hc[1], b["core"][1]), max(hc[2], b["core"][2]),
                                max(hc[3], b["core"][3])]
        else:
            out.append(dict(b))
    return out


def name_views(blocks: list, projection: str | None = None) -> dict:
    """Names from the layout: the front view lines up with one view above or below it and one beside it. First angle
    (ISO E) puts the top view below the front and the view from the right on the left; third angle the reverse.
    Without a stated projection the names are given for both, and none is certain."""
    vs = [b for b in blocks if b["kind"] in ("view", "section")]
    if not vs:
        return {}
    M = max(max(b["box"][2], b["box"][3]) for b in vs)
    tol = 0.012 * M

    def ob(b):
        return b.get("outline_px") or b["box"]

    def same(a, b, i):            # projected views share their outline's extent along the axis they line up on
        if abs(ob(a)[i] - ob(b)[i]) < tol and abs(ob(a)[i + 2] - ob(b)[i + 2]) < tol:
            return True           # a leader or centre line drawn past one edge: most of both extents shared
        return ov(ob(a)[i], ob(a)[i + 2], ob(b)[i], ob(b)[i + 2]) > 0.85 and (
            abs(ob(a)[i] - ob(b)[i]) < tol or abs(ob(a)[i + 2] - ob(b)[i + 2]) < tol)

    def ov(a0, a1, b0, b1):
        return max(0, min(a1, b1) - max(a0, b0)) / max(1, min(a1 - a0, b1 - b0))
    stacked = {(a["id"], b["id"]) for a in vs for b in vs if a is not b and same(a, b, 0)}
    beside = {(a["id"], b["id"]) for a in vs for b in vs if a is not b and same(a, b, 1)}
    if not stacked and not beside:            # outlines that do not line up exactly: boxes that overlap
        stacked = {(a["id"], b["id"]) for a in vs for b in vs
                   if a is not b and ov(a["box"][0], a["box"][2], b["box"][0], b["box"][2]) > 0.6}
        beside = {(a["id"], b["id"]) for a in vs for b in vs
                  if a is not b and ov(a["box"][1], a["box"][3], b["box"][1], b["box"][3]) > 0.6}
    by = {b["id"]: b for b in vs}
    front = None
    for b in sorted(vs, key=lambda b: -(b["box"][2] - b["box"][0]) * (b["box"][3] - b["box"][1])):
        if any(p[0] == b["id"] for p in stacked) and any(p[0] == b["id"] for p in beside):
            front = b
            break
    if front is None:
        if not vs:
            return {}
        front = max(vs, key=lambda b: (sum(p[0] == b["id"] for p in stacked | beside),
                                       (b["box"][2] - b["box"][0]) * (b["box"][3] - b["box"][1])))
    out = {}
    for method in (("first", "third") if projection is None else (projection,)):
        names = {"front": front["id"]}
        for a, b in stacked:
            if a != front["id"]:
                continue
            below = by[b]["box"][1] > front["box"][3] - 1
            nm = "top" if below == (method == "first") else "bottom"
            names.setdefault(nm, b)
        for a, b in beside:
            if a != front["id"]:
                continue
            left = by[b]["box"][2] < front["box"][0] + 1
            nm = "right" if left == (method == "first") else "left"
            names.setdefault(nm, b)
        out[method] = names
    out["read_from"] = "the layout of the views (how they line up), not from any label on the sheet"
    return out


# ── tiles ──────────────────────────────────────────────────────────────────

def tile_scale(region_px, target: int = 1400) -> float:
    w, h = region_px[2] - region_px[0], region_px[3] - region_px[1]
    return round(min(4.0, max(1.0, target / max(w, h, 1))), 2)


def padded(box, size, pad: float = 0.015) -> list:
    W, H = size
    p = pad * max(W, H)
    return [max(0, int(box[0] - p)), max(0, int(box[1] - p)), min(W, int(box[2] + p)), min(H, int(box[3] + p))]


def tiles(pg: Page, found: dict) -> list:
    """One tile per block (padded) at a scale that makes its text readable, then a 3 x 2 grid over the whole page
    (overlapping by 8 %) for anything the blocks missed."""
    out = []
    for b in found.get("blocks", []):
        r = padded(b["box"], pg.size)
        out.append({"id": b["id"], "kind": b["kind"], "region_px": r, "scale": tile_scale(r)})
    W, H = pg.size
    ov = 0.08
    for j in range(2):
        for i in range(3):
            fx0, fx1 = max(0.0, i / 3 - ov), min(1.0, (i + 1) / 3 + ov)
            fy0, fy1 = max(0.0, j / 2 - ov), min(1.0, (j + 1) / 2 + ov)
            r = [int(fx0 * W), int(fy0 * H), int(fx1 * W), int(fy1 * H)]
            out.append({"id": f"G{j * 3 + i + 1}", "kind": "grid", "region_px": r, "scale": tile_scale(r)})
    return out


def overview(pg: Page, found: dict, max_px: int = 1600):
    """The page with each block outlined and named (V1, V2 ... for views, B for the rest)."""
    from PIL import ImageDraw, ImageFont
    im = pg.image.copy()
    k = min(1.0, max_px / max(im.size))
    if k < 1:
        im = im.resize((round(im.size[0] * k), round(im.size[1] * k)))
    d = ImageDraw.Draw(im, "RGBA")
    try:
        font = ImageFont.load_default(size=max(12, int(max(im.size) / 70)))
    except TypeError:
        font = ImageFont.load_default()
    col = {"view": (0, 110, 255), "section": (150, 60, 220), "isometric": (0, 150, 120), "title_block": (220, 120, 0),
           "table": (220, 120, 0), "notes": (120, 120, 120)}
    names = {}
    for method, nm in (found.get("names") or {}).items():
        if isinstance(nm, dict):
            for n, i in nm.items():
                names.setdefault(i, []).append(f"{n} ({method[:2]})" if len(found["names"]) > 2 else n)
    for b in found.get("blocks", []):
        x0, y0, x1, y1 = [v * k for v in b["box"]]
        c = col.get(b["kind"], (200, 0, 0))
        d.rectangle([x0, y0, x1, y1], outline=c + (230,), width=3)
        tag = b["id"] + " " + b["kind"].replace("_", " ")
        if names.get(b["id"]):
            tag += ": " + ", ".join(names[b["id"]][:2])
        tw = d.textlength(tag, font=font)
        d.rectangle([x0, max(0, y0 - font.size - 4), x0 + tw + 6, max(font.size + 4, y0)], fill=c + (220,))
        d.text((x0 + 3, max(0, y0 - font.size - 3)), tag, fill=(255, 255, 255, 255), font=font)
    return im


def looks_like_drawing(path) -> dict | None:
    """A cheap look at a picture: line art on plain paper with two or more views. None when it is not."""
    try:
        pg = load(path)
    except (RasterError, OSError):
        return None
    g = gray(pg.image)
    small = g[:: max(1, g.shape[0] // 400), :: max(1, g.shape[1] // 400)]
    paper = float(np.percentile(small, 90))
    flat = float(np.mean((small > paper - 25) | (small < 90)))
    if paper < 170 or flat < 0.9:
        return None
    found = views(pg)
    vs = [b for b in found["blocks"] if b["kind"] in ("view", "section", "isometric")]
    if len(vs) < 2:
        return None
    return {"views": len(vs), "page_px": list(pg.size), "blocks": [b["kind"] for b in found["blocks"]]}


# ── OCR (optional module) ──────────────────────────────────────────────────

_ENGINE = None


def ocr_engine():
    """(name, reader) of the first OCR module installed, or (None, why)."""
    global _ENGINE
    if _ENGINE is not None:
        return _ENGINE
    try:
        from rapidocr_onnxruntime import RapidOCR  # Apache-2.0, ONNX models bundled
        eng = RapidOCR()

        def read(im):
            res, _ = eng(np.asarray(im.convert("RGB")))
            out = []
            for box, text, conf in res or []:
                xs, ys = [p[0] for p in box], [p[1] for p in box]
                out.append((text, [min(xs), min(ys), max(xs), max(ys)], float(conf)))
            return out
        _ENGINE = ("onnx-ocr", read)
        return _ENGINE
    except Exception:  # noqa: BLE001  (not installed, or its runtime cannot load here)
        pass
    try:
        import shutil

        import pytesseract  # Apache-2.0; drives an installed Tesseract program
        if not shutil.which("tesseract"):
            raise ImportError("no tesseract program")

        def read_t(im):
            d = pytesseract.image_to_data(im, output_type=pytesseract.Output.DICT, config="--psm 11")
            out = []
            for i, t in enumerate(d["text"]):
                t = (t or "").strip()
                if not t:
                    continue
                c = float(d["conf"][i])
                if c < 0:
                    continue
                x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
                out.append((t, [x, y, x + w, y + h], c / 100.0))
            return out
        _ENGINE = ("tesseract", read_t)
        return _ENGINE
    except Exception:  # noqa: BLE001
        pass
    _ENGINE = (None, "no OCR module is installed")
    return _ENGINE


OCR_HOW = ("Install the optional OCR module into Form Studio's environment: pip install \"form-studio[ocr]\" "
           "(or rapidocr_onnxruntime), then read again.")
_AMBIG = re.compile(r"[OoIlSBZg]")


def _normal(t: str) -> str:
    t = t.strip().replace("⌀", "Ø").replace("ø", "Ø").replace("Φ", "Ø").replace("φ", "Ø").replace("，", ",")
    t = re.sub(r"^@\s*(?=\d)", "Ø", t)
    t = t.replace("+-", "±").replace("+/-", "±")
    return re.sub(r"\s+", " ", t)


def _word(text, box, conf, W, H, rotated):
    from . import check
    t = _normal(text)
    unsure, why = False, []
    if conf < CONFIDENT:
        unsure = True
        why.append(f"OCR confidence {conf:.2f}")
    digits = sum(ch.isdigit() for ch in t)
    if digits and _AMBIG.search(t):
        unsure = True
        why.append("letters where digits could be (O/0, l/1, S/5, B/8)")
    dim = check.parse(t) if digits else None
    if dim and re.match(r"^0\d", t.replace(" ", "")):
        unsure = True
        why.append("a leading 0 may be a diameter sign read as a digit")
    if dim and dim.get("class") and re.match(r"^\d+[A-Za-z]", t):
        unsure = True                                           # "2R5" is 2 x R5 with its sign lost, not 2 R5
        why.append("letters straight after the number: a fit class, or a count with its x sign lost")
    x0, y0, x1, y1 = box
    return {"text": t, "raw": text, "box": [round(x0), round(y0), round(x1), round(y1)],
            "box_frac": [round(x0 / W, 4), round(y0 / H, 4), round(x1 / W, 4), round(y1 / H, 4)],
            "confidence": round(conf, 3), "rotated": rotated, "unsure": unsure, "why": "; ".join(why),
            "dimension": dim}


def ocr(pg: Page, region=None) -> dict:
    """The text on the page (or in a region) with boxes in page pixels. Horizontal text first, then the page turned a
    quarter for vertical dimension text (read bottom to top). Without a module: {"available": False, "why", "how"}."""
    from PIL import Image
    name, read = ocr_engine()
    if name is None:
        return {"available": False, "why": read, "how": OCR_HOW, "words": []}
    W, H = pg.size
    x0, y0, x1, y1 = parse_region(region, pg.size) if region is not None else (0, 0, W, H)
    if pg.kind == "pdf":
        up = min(3.0, max(1.0, 3000 / max(x1 - x0, y1 - y0)))
        im, _ = crop(pg, [x0, y0, x1, y1], up)
        up = im.size[0] / (x1 - x0)
    else:
        im = pg.image.crop((x0, y0, x1, y1))
        up = min(3.0, max(1.0, 2600 / max(im.size)))
        if up > 1.01:
            im = im.resize((round(im.size[0] * up), round(im.size[1] * up)), Image.LANCZOS)
    words = []
    for text, b, conf in read(im):
        words.append(_word(text, [x0 + b[0] / up, y0 + b[1] / up, x0 + b[2] / up, y0 + b[3] / up], conf, W, H, False))
    rot = im.transpose(Image.ROTATE_270)                       # clockwise: bottom-to-top text reads left to right
    w_im, h_im = im.size
    for text, b, conf in read(rot):
        # rotated (x', y') -> original (x, y) = (y', h_im - 1 - x')
        ox0, ox1 = b[1], b[3]
        oy0, oy1 = h_im - 1 - b[2], h_im - 1 - b[0]
        box = [x0 + ox0 / up, y0 + oy0 / up, x0 + ox1 / up, y0 + oy1 / up]
        if (box[3] - box[1]) <= (box[2] - box[0]):              # wide in the page: the first pass read it already
            continue
        same = [w for w in words if _iou(box, w["box"]) > 0.3]
        if any(w["confidence"] >= conf for w in same):
            continue                                            # read as well or better the first time
        words = [w for w in words if w not in same]             # vertical text the first pass misread
        words.append(_word(text, box, conf, W, H, True))
    words.sort(key=lambda w: (w["box"][1], w["box"][0]))
    return {"available": True, "engine": name, "words": words,
            "dimensions": [w for w in words if w["dimension"]],
            "note": "Read by OCR: every word carries the engine's confidence; unsure ones say why. Diameter, "
                    "plus-minus and degree signs are often dropped or read as 0, @ or o: check each number against "
                    "its view with read_document(region=box) before using it."}


def _iou(a, b) -> float:
    iw = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    ih = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = iw * ih
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


# ── the whole reading, for drawing_views and drawing_to_cad ────────────────

def read_sheet(pg: Page, out_dir: Path | None = None, want_ocr: bool | str = "auto", projection: str | None = None) -> dict:
    """Views, tiles (written as PNG files when out_dir is given) and, when asked or available, OCR."""
    found = views(pg)
    if projection in ("first", "third"):
        found["names"] = name_views(found["blocks"], projection)
    ts = tiles(pg, found)
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        for t in ts:
            if t["kind"] == "grid":
                continue
            f = out_dir / f"{t['id']}.png"
            if not f.exists():
                im, _ = crop(pg, t["region_px"], t["scale"])
                im.save(f, "PNG")
            t["file"] = str(f)
        ov = out_dir / "overview.png"
        if not ov.exists():
            overview(pg, found).save(ov, "PNG")
        found["overview_file"] = str(ov)
    found["tiles"] = ts
    if want_ocr is True or (want_ocr == "auto" and ocr_engine()[0] is not None):
        found["ocr"] = ocr(pg)
    else:
        name = ocr_engine()[0]
        found["ocr"] = {"available": name is not None, "ran": False,
                        **({"why": "not asked (ocr=false)"} if name else {"why": "no OCR module is installed",
                                                                         "how": OCR_HOW})}
    found["page"] = pg.number
    found["pages"] = pg.pages
    if pg.mm_per_px:
        found["mm_per_px"] = round(pg.mm_per_px, 5)
    return found


def assist(path, page: int = 1, out_dir: Path | None = None) -> dict:
    """drawing_to_cad on a picture: what can be read for certain (the views, the tiles to look at, OCR candidates),
    and the route for the agent. Nothing is built from it."""
    try:
        pg = load(path, page)
    except RasterError as e:
        return {"status": "unreadable", "reason": str(e), "hint": e.hint, "source_file": str(path)}
    found = read_sheet(pg, out_dir)
    vs = [b for b in found["blocks"] if b["kind"] in ("view", "section", "isometric")]
    if not vs:
        return {"status": "unreadable", "reason": "no drawing was found in the picture (no block of lines that "
                "could be a view)", "hint": "Send the drawing as PDF, DXF or SVG, or a sharper picture of the sheet.",
                "source_file": str(path)}
    return {"status": "raster", "source_file": str(path),
            "reason": "a picture of a drawing: its lines and numbers are pixels, so the design is not written from it "
                      "automatically; the views and the places to look at are below",
            "views": found, "steps": [
                "look at each view's tile (drawing_views returns them; read_document(source, region=box, scale=3) "
                "for any part of the sheet), and write down every dimension with the view it belongs to",
                "OCR candidates, when present, are a reading aid: check each against its tile, never use an unsure one "
                "unchecked",
                "design_guide -> create_design with every size a parameter (specified when it is written on the sheet)",
                "compare_drawing(source, project, rows=[the dimensions you typed]): the model's views beside and over "
                "the drawing's, and each typed dimension against the model; fix what disagrees"]}
