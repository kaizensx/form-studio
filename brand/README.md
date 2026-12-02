# Form Studio brand

The mark is the **Matriz**: a plate of stock with its corners chamfered and the letter F cut out of it as a pocket,
and beside it the datum square, in the accent, electric cyan. Every part Form Studio makes is measured from a datum
and cut from stock; the mark is both. It evolves the earlier mark (an F drawn as a coordinate frame with a cyan
origin): the datum stays, and the F is now the negative space of a machined plate.

The mark and its lockup are the owner's drawings, kept as they were delivered in [`masters/`](masters/). Nothing here
redraws them: `build.py` reads the masters, checks that the geometry it draws is exactly theirs, and stops if a
master changes shape. Any change of shape goes to the owner first.

The earlier directions (option 1, "Frame", was the mark before the Matriz) are kept in [`options/`](options/) as the
record of the choice.

## Files

| File | Use |
|---|---|
| `masters/` | The owner's four SVGs and their preview, unchanged. The source of every other file. |
| `lockup.svg` | Mark + wordmark on the room (near-black and other dark grounds). **The primary logo.** |
| `lockup-light.svg` | The same on paper, white and other light grounds |
| `lockup-mono.svg` | One colour (ink `#161616`), for print, engraving, embossing, single-colour stickers |
| `mark.svg`, `mark-light.svg` | The mark alone, 32 px and up, on dark and on light |
| `mark-16.svg`, `mark-24.svg`, `mark-32.svg` (and `-light`) | The mark for exactly 16, 24 and 32 px: the same shape with every corner on a whole pixel |
| `mark-mono.svg` | The mark in one colour; the datum stays a separate square, so it reads without colour |
| `wordmark.svg`, `wordmark-light.svg` | "Form Studio" alone, when the mark is already on screen |
| `icon.svg` | The macOS app icon (below) |
| `animated-mark.svg`, `animated-lockup.svg` (and `-light`) | The reveal, in SVG and CSS (below) |
| `animated-mark-static.svg` (and `-light`) | The reveal's last frame, for reduced motion or where nothing should move |
| `web/` | Favicons, touch and manifest icons, the 1200 × 630 social card |
| `readme/` | The README's header lockups (dark and light) and banner (`banner.png` on the workspace room `#22282f` to `#17181a`, `banner-light.png` on paper) |
| `upload/` | What the owner uploads by hand: GitHub, Discord ([`OWNER_STEPS.md`](OWNER_STEPS.md)) |
| `previews/` | Sheets to look at: the mark at 16 to 256 px, the app icon at Dock sizes, the reveal frame by frame |
| `cad-part.png`, `cad_part.py` | The build on the social card and the README banner: the two-stage planetary gearbox from the engine's showcase export (branch `showcase`, `showcase/planetary-gearbox/features.glb` and `explode.json`, exploded to 0.45), drawn in the app's CAD look (flat light grey, crisp edges, orthographic; no photoreal render). Redraw it with `.venv/bin/python brand/cad_part.py features.glb explode.json --explode-k=0.45 --size 1400x1000` |
| `build.py` | Builds all of the above, the app's icons and the outlines `Logo.qml` draws |

Where each surface takes its files from: [`ROLLOUT.md`](ROLLOUT.md). Every place the mark appears, and what is still
old: [`AUDIT.md`](AUDIT.md).

Rebuild everything with `QT_QPA_PLATFORM=offscreen .venv/bin/python brand/build.py` (PySide6, Pillow and fonttools
from the dev environment; macOS for `iconutil`). `--site` also copies the web files into `site/`. Never edit an
output by hand: change `build.py` and rebuild.

## Geometry

The mark is drawn in a 98-unit square (`masters/form-studio-matriz.svg`, viewBox `-5 -5 108 108`):

- **The plate** is the square with three chamfers: a large one at the top left, from (0, 46) to (46, 0), and two of
  14 units at the top right and the bottom left. The bottom right corner is square.
- **The F pocket** is cut through the plate: stem 17 units wide from y 23 to 77, top arm 16 units tall to x 76,
  middle arm 15 units tall to x 66.
- **The datum** is an 18-unit square at (0, 0), in the space the large chamfer leaves. It never touches the plate.

In the lockup (`masters/form-studio-matriz-assinatura.svg`), the wordmark starts 139 units from the mark's left edge
(a gap of 41 units, 0.42 × the mark) and 24 units down; its cap height is 48.2 units, about half the mark, centred
on it.

**Pixel snapping.** At 16, 24 and 32 px the corners of the plate, the pocket and the datum are moved to the nearest
whole pixel (`mark-16/24/32.svg`, the favicons, the app icon below 64 px). In the app, `Logo.qml` does the same at any
size, on the device's own pixels. This is the only change made to the shape, and it is at most half a pixel.

## App icons, one per system

`build.py` draws each system's icon from the masters (`previews/os-icons.png` shows them at their common sizes on a
light and a dark desktop):

- **macOS** (`form/app/assets/icon.icns`, `icon.png`, `icon-16…512.png`): Apple's app-icon template. A 1024 canvas,
  the body 824 × 824 centred (100 px of transparent margin), a continuous-corner rounded rectangle with a 185.4 px
  corner (22.5 % of the body), and a soft drop shadow inside the margin (10 px down, 10 px blur, 30 % black). The body
  is the room's dark, lit from above; the plate is 60 % of the body, placed on its optical centre (the weight of plate
  and datum, halfway towards the middle of their square). Every slot of the iconset, 16 to 1024 at @1x and @2x; below
  64 px the body and the mark are snapped to whole pixels and the plate is 70 % of the body.
- **Windows** (`form/app/assets/icon.ico`: 16, 20, 24, 32, 40, 48, 64, 256; the PNGs in `form/app/assets/windows/`):
  no squircle. A subtly rounded square (corner 1/8 of the side) in the room's dark, a pixel of air at the small
  sizes, the plate snapped to the icon's pixels up to 64 px.
- **Linux** (`form/app/assets/linux/hicolor/`: `16…512` PNGs and `scalable/apps/form-studio.svg`, the freedesktop
  icon theme layout, icon name `form-studio`): the mark's own silhouette, no tile, with a soft edge and shadow so the
  clay plate reads on light and dark panels; small sizes snapped. No `.desktop` file or AppStream metainfo ships yet;
  one would say `Icon=form-studio`.

The running app uses the same files for its windows: `form/app/main.py` picks each system's set.

## Clear space and minimum size

- **Clear space:** keep the height of the datum square (18 units, about a fifth of the mark) empty on every side of
  the mark or the lockup. Nothing else enters that space: text, edges, other logos.
- **Minimum size:** the mark alone is 16 px on screen (use `mark-16.svg`) and 5 mm in print. The lockup is 18 px tall
  on screen and 6 mm in print; below that, use the mark alone. Below 16 px, use the app icon or nothing.
- **In the app:** `Logo { size: 18 }` beside a design's name in the top bar, `24` for the lockup on Home, `28` to `32`
  in About, Settings and on first run, `98` on the opening screen (one pixel per unit).

## Colours

The colours are the app's own tokens (`form/app/qml/Form/Theme.qml`). On dark they are the owner's masters' values.

| Role | Token | On the room (dark) | On paper (light) |
|---|---|---|---|
| Ground | `Theme.plate` | Room `#0b0b0c` | Paper `#eeece8`, or white |
| The plate | `Theme.markPart` | Clay `#d8d3c8` | Ink `#161616` |
| The datum | `Theme.markOrigin` | Cyan `#3ee6ff` | Deep cyan `#06708d` |
| "Form" | `Theme.markInk` | `#f4f3f1` | `#161616` |
| "Studio" | `Theme.markInk2` | `#a9a8a5` | `#5d5c59` |
| One colour | | Ink `#161616`, or white on a dark photo | |

Cyan is the only accent. In the logo it is the datum and nothing else.

**The light files are derived, not copied.** The owner's light masters (`masters/*-claro.svg`) draw the datum in the
full cyan `#3EE6FF`. By the owner's decision (2026-11-29), every light file built from them uses the app's own light
datum token instead, `Theme.datum` on paper, `#06708d` (4.8:1 on paper, 5.7:1 on white; `#3ee6ff` is 1.3:1): the
light mark, lockups, size variants, favicon, README header, reveal and previews. Shape and every other colour are the
masters' own. The masters themselves stay untouched in `masters/`.

The app icon lights the plate from above (`#e7e2d8` to `#cbc5b8`) and the datum (`#7df0ff` to `#22d2f4`), on a tile
that runs `#2b2b2e` to `#0b0b0c`. Those shades are the icon's only.

## The reveal

A short reveal for the website and the app's opening screen, 0.86 s, all with the app's `Theme.easeOut`
(`cubic-bezier(0.23, 1, 0.32, 1)`):

| ms | What happens |
|---|---|
| 0–240 | The datum lands: it comes down 14 units and settles, over square stock that fades in (0–120). |
| 160–440 | The plate is machined: the large chamfer is cut from the top-left corner, then the two small ones. |
| 400–760 | The F pocket is cut: the stem plunges top to bottom, then the top and middle arms are fed out. |
| 600–860 | The name sets beside it (lockup only). |

The timeline is `TIMELINE` in `build.py`; `Splash.qml` carries the same numbers, and the frames in
`previews/reveal-frames.png` are drawn from it. In the SVG the cuts are a mask on a rectangle of stock, so the last
frame is exactly the master. With *reduce motion* (`prefers-reduced-motion`, or the app's own setting) nothing moves:
the finished mark is shown at once. `animated-mark-static.svg` is that frame as its own file. It plays once and does
not loop, except the Discord icon, which holds the finished mark three seconds between plays.

## Type

The wordmark is **Instrument Sans**, "Form" heavier and "Studio" lighter, as outlines (no font needed). It is not
Geist: the outlines in the owner's lockup are byte for byte the Instrument Sans outlines the app already drew
(`form/app/qml/Form/LogoPaths.js`, made by the earlier `build.py` from `form/app/assets/fonts/InstrumentSans.ttf`).
`build.py` checks this.

The licence is the **SIL Open Font License 1.1**, © 2022 The Instrument Sans Project Authors
(`form/app/assets/fonts/InstrumentSans-LICENSE.txt`). The OFL allows the font to be used, embedded and
redistributed in any project, open source or commercial; it may not be sold on its own. Logo artwork made from it is
not covered by the OFL and is under AGPL-3.0-or-later, like the rest of this repository. Geist and Geist Mono, used for the lines on the
social card and in the interface, are also OFL 1.1 (`form/app/assets/fonts/Geist-LICENSE.txt`,
`GeistMono-LICENSE.txt`).

## Do

- Use `lockup.svg` on the room wherever there is room for it. Use the mark alone where the name is already visible
  (title bar, app icon, favicon, avatar).
- Keep the two-tone mark: the plate in clay or ink, the datum in cyan. In one colour, use the `-mono` files.
- Use the size-specific files at 16, 24 and 32 px.
- Write the name "Form Studio" in text, in sentence case, as two words.

## Don't

- Don't redraw, stretch, rotate, outline, add shadows to or put a gradient on the mark or the lockup. The app icon's
  soft light is part of the icon only.
- Don't fill the F pocket, move the datum onto the plate, or change a chamfer.
- Don't colour any part of the plate cyan, or the datum anything but cyan (or the one colour of a mono file).
- Don't re-typeset the wordmark in another font or weight, and don't set it in capitals ("FORM STUDIO") or as one
  word.
- Don't put the mark inside another shape, except the app icon squircle and the square tiles of the favicon, touch
  icons and avatars.
- Don't place the light lockup on the room or the dark lockup on paper or white.

## What keeps the old name

The command `form`, the Python package, `FORM_*` environment variables, the data folder `~/FORM`, the release
assets (`FORM-macos-arm64.zip` …) and the executable name (`FORM`) stay as they are, so updates, CI and existing
installs keep working. The macOS bundle is "Form Studio.app" (`packaging/form.spec`).
