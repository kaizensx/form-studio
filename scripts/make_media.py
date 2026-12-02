"""Regenerate every image and animation in docs/assets from real kernel builds.

Nothing here is drawn by hand: each frame is a recipe built by build123d/OCCT and
rasterised by form/render.py. Run:  .venv/bin/python scripts/make_media.py
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "assets"


def main():
    tmp = tempfile.mkdtemp(prefix="form-media-")
    os.environ["FORM_DATA"] = tmp
    from PIL import Image, ImageDraw
    from form import animate, config, optimize, render
    from form.studio import Studio
    OUT.mkdir(parents=True, exist_ok=True)
    st = Studio(config.load())
    log = {}
    t0 = time.time()

    def proj(name, rid, **vals):
        return st.create(name, rid, values=vals)

    # --- motion: real builds between two designs -------------------------------------------------
    bin_ = proj("Workshop bin", "gridfinity")
    a = st.rev(bin_)["values"]
    b = {**a, "grid_x": 3, "grid_y": 2, "height_u": 4, "dividers_x": 2, "dividers_y": 1, "label_w": 14}
    log["bin_morph"] = animate.morph(st, bin_, a, b, OUT / "morph-gridfinity.gif", frames=18, title="Gridfinity bin: 2x1 to 3x2",
                                     size=(560, 400))
    pl = proj("Twist planter", "planter")
    a = {**st.rev(pl)["values"], "twist": 0}
    b = {**a, "twist": 150, "sides": 7, "bulge": 0.16}
    log["planter_morph"] = animate.morph(st, pl, a, b, OUT / "morph-planter.gif", frames=22, title="Planter: twist 0 to 150 deg",
                                         size=(560, 400), elevation=18)
    dock = proj("Phone dock", "dock")
    a = st.rev(dock)["values"]
    b = {**a, "lean": 22, "depth": 96, "relief_width": 36, "back_height": 44}
    log["dock_morph"] = animate.morph(st, dock, a, b, OUT / "morph-dock.gif", frames=18, title="Phone dock: lean 15 to 22 deg",
                                      size=(560, 400))

    # --- turntables ---------------------------------------------------------------------------------
    hook = proj("Coat hook", "hook")
    for p, name in ((bin_, "gridfinity"), (hook, "hook"), (pl, "planter"), (dock, "dock")):
        log[f"turntable_{name}"] = animate.turntable(st, p, OUT / f"turntable-{name}.gif", frames=30, size=(420, 320))

    # --- gallery ------------------------------------------------------------------------------------
    coupon = proj("Fit coupon", "coupon")
    tiles = []
    for p in (dock, bin_, hook, pl, coupon):
        r = st.recipes[p["recipe"]]
        v = st.view(p)
        tiles.append(render.render_png(v, [{"id": f.id, "label": f.label} for f in r.features], "iso", size=(520, 420),
                                       title=r.title, as_image=True))
    W, H = tiles[0].size
    sheet = Image.new("RGB", (W * 3, H * 2), render.PAPER)
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % 3) * W, (i // 3) * H))
    d = ImageDraw.Draw(sheet)
    f1, f2 = render._font(30), render._font(16)
    d.text((2 * W + 30, H + 140), "Your recipe here.", fill=render.INK, font=f1)
    d.text((2 * W + 30, H + 186), "About 200 lines of build123d.", fill=render.MUTED, font=f2)
    d.text((2 * W + 30, H + 210), "See docs/RECIPES.md", fill=render.MUTED, font=f2)
    sheet.save(OUT / "gallery.png", optimize=True)

    # --- optimizer before / after -------------------------------------------------------------------
    res = optimize.run(st, hook, [{"key": "arm_t", "min": 4, "max": 20}, {"key": "plate_w", "min": 14, "max": 40}],
                       {"minimize": "solid_mass_g"}, ["statics.safety_factor >= 3"], budget=36)
    log["optimize"] = res
    r = st.recipes["hook"]
    feats = [{"id": f.id, "label": f.label} for f in r.features]
    before = st.view(hook)
    after = st.preview(hook, res["best"]["values"])
    cur = res["current"]
    imgs = [render.render_png(before, feats, "iso", size=(560, 440), title=f"Before: {cur['solid_mass_g']:.1f} g, safety {cur['statics.safety_factor']:.1f}x",
                              highlight="arm", as_image=True),
            render.render_png(after, feats, "iso", size=(560, 440), title=f"After: {res['best']['solid_mass_g']:.1f} g, safety {res['best']['statics.safety_factor']:.1f}x",
                              highlight="arm", as_image=True)]
    pair = Image.new("RGB", (1120, 500), render.PAPER)
    pair.paste(imgs[0], (0, 0))
    pair.paste(imgs[1], (560, 0))
    d = ImageDraw.Draw(pair)
    d.text((18, 456), f"optimize: minimize solid_mass_g subject to statics.safety_factor >= 3   ·   {res['evaluated']} designs built by the kernel",
           fill=render.MUTED, font=render._font(15))
    pair.save(OUT / "optimize-hook.png", optimize=True)

    # --- social preview (1280 x 640): the brand's card (brand/build.py), not drawn here ---------------------------
    import shutil
    shutil.copyfile(Path(__file__).resolve().parents[1] / "brand" / "upload" / "github-social-preview-1280x640.png",
                    OUT / "social-preview.png")

    st.kernel.stop()
    log["seconds"] = round(time.time() - t0, 1)
    (OUT / "MEDIA_LOG.json").write_text(json.dumps(log, indent=1, default=str)
                                     .replace(str(ROOT), "<repo>").replace(tmp, "<tmp>").replace(str(Path.home()), "~"), encoding="utf-8")
    print(json.dumps({k: (v.get("bytes") if isinstance(v, dict) else v) for k, v in log.items() if k != "optimize"}, indent=1))


if __name__ == "__main__":
    main()
