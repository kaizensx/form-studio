# Where the mark appears: the audit (2026-11-29, site and README rows brought up to date 2026-11-30)

Every place in the repository that draws, ships or pictures the logo, checked on the `brand-matriz` branch for the
old mark (the F drawn as a frame, with a separate cyan origin square) and the older "FORM" art. Text was searched for
the old path data (`M26 8H52…`, `M12 8H24…`, `viewBox="8 8 48 48"`), the old Logo code and every icon, favicon and
lockup reference; pictures were opened and looked at. **Old** means the file still shows the old mark or art;
**new** means it shows the Matriz; **none** means it has no mark at all.

The spinner (`Spinner.qml`) drew the old mark from rectangles, not path data, so the text search above missed it; it
was found in the running app on 2026-11-30 and redrawn. Pictures and animations were searched for by eye as well.

## Fixed on this branch

| Surface | File | Now | How |
|---|---|---|---|
| macOS app icon (Dock, Finder) | `form/app/assets/icon.icns` | new, Apple's template | `brand/build.py`; the built bundle's `icon.icns` is byte-identical |
| Windows exe, taskbar and window icon | `form/app/assets/icon.ico`, `form/app/assets/windows/` | new, rounded square | `brand/build.py` (`packaging/form.spec`, `form/app/main.py`) |
| Linux icons (hicolor) and window icon | `form/app/assets/linux/hicolor/` | new, the mark's silhouette | `brand/build.py` (`form/app/main.py`) |
| macOS window icons | `form/app/assets/icon.png`, `icon-16…512.png` | new | `brand/build.py` |
| App icon source | `form/app/assets/icon.svg`, `brand/icon.svg` | new | `brand/build.py` |
| Top bar, Home lockup and design capsule | `form/app/qml/Form/Logo.qml`, `LogoPaths.js`, `TopBar.qml` | new | rewritten; journeys `lightdesk`, `lightdesk_light` |
| About, Settings › software, first run | `AboutSheet.qml`, `SetupPage.qml`, `Welcome.qml` | new | `Logo` sizes; journeys `settings_tour(_light)`, `first_run` |
| Opening screen | `form/app/qml/Form/Splash.qml` | new | the reveal |
| Theme tokens | `form/app/qml/Form/Theme.qml` (`markPart`, `markOrigin`) | new | |
| Share card (`share_card` tool, the app's Share) | `form/share.py`, `form/app/assets/lockup-share.png` | new | the lockup instead of the name set in bold; `docs/images/share-card.webp` retaken |
| Claude Code plugin icon | `plugins/form/.claude-plugin/icon.png` | new (was the 2026 "FORM" clay block) | `brand/build.py` copies the app icon |
| Old icon maker | `scripts/make_icon.py` | removed | it drew the "FORM" clay-block icon over `form/app/assets` if run |
| Docs social preview | `docs/assets/social-preview.png` | new (was the "FORM" card) | copy of `brand/upload/github-social-preview-1280x640.png`; `scripts/make_media.py` now copies it |
| Docs pictures of the app | `docs/images/*.webp`: annotate, app-chat, app-palette, app-timeline, app-variants, appearance, assembly, assembly-exploded, concepts, measure-this, model-picker, model-prove, model-release, plates, prove, provider-added, settings-agents, settings-general, settings-printing, share-card, sketch, start-photo | new | retaken with `scripts/media/docs_shots.py` (invisible window) |
| Docs animations: a hinge through its range, an orbit | `docs/images/assembly-joint.webp`, `app-orbit.webp` | new | retaken with `scripts/make_app_media.py --clips hinge,orbit` (invisible window) |
| Docs: Home, a design being built | `docs/images/home.webp`, `docs/images/building.webp` | new | from the invisible journeys `home` and `lightdesk` (no docs_shots scene draws them) |
| Discord guide covers, server banner, bot profile banner | `scripts/discord/art/guides/*.png`, `banner.png`, `banner.html`, `profile-banner.png` | new lockup | `render.py` with `FORM_HEADLESS_CHROME` (new: a headless Chromium, no window); rendered again 2026-11-30 from the regenerated drawings (below) |
| Discord bot default avatar | `scripts/discord/art/icon.png` | new | `brand/upload/discord-server-icon-512.png` |
| README drawings' logo code | `scripts/readme_art.py` (`logo()`) | new | the drawings change when the script is next run |
| Design direction text | `docs/design/DIRECTION.md` | new | the datum's colours; it held no path data on this branch |
| Brand files, web, README and upload drop-ins | `brand/**` | new | `brand/build.py` |
| Social card, README banner | `brand/web/og.png`, `brand/readme/banner(-light).png`, `brand/upload/*` | new | CAD look, `brand/cad_part.py` |
| The app's busy mark (every spinner: installs, busy buttons, loading pictures and views) | `form/app/qml/Form/Spinner.qml` | new (was the earlier mark, building its arms) | the Matriz cut in a loop, the Splash reveal's steps (2026-11-30) |
| Discord #welcome animation | `scripts/discord/art/welcome.gif` | new | `art/frames_headless.mjs`: a headless Chromium on a virtual clock, no window (2026-11-30) |

## Fixed since, on the site and README branch (pass 1.3, checked 2026-11-30)

Checked by comparing the files with `brand/` and by searching `site/`, `docs/readme/`, `scripts/discord/` and
`README.md` for the old path data (`M26 8H52…`, `M12 8H24…`, `viewBox="8 8 48 48"`): none of it is left there.

| Surface | File | Now | How |
|---|---|---|---|
| Website favicons, touch icons, manifest icons | `site/favicon.ico`, `site/assets/{favicon.svg,favicon.png,apple-touch-icon.png,icon-192.png,icon-512.png,icon-maskable-512.png}` | new | byte-identical to `brand/web/` |
| Website og:image | `site/assets/og.png` | new | the Matriz lockup with the gearbox; a different render from `brand/web/og.png` (the CAD look), both new |
| Website lockups (header, footer, every page) | `site/assets/lockup.svg`, `lockup-light.svg`, `animated-lockup.svg`, `animated-lockup-light.svg` | new | byte-identical to `brand/` |
| Website replicas of the app | `site/js/tour.js` (`MARK`); `site/index.html` no longer draws a mark inline | new | the Matriz path from `LogoPaths.js` |
| Bench page published to the site | `form/bench/publish.py` links `favicon.ico`, `assets/favicon.svg` | new | through the site's files |
| README header and banner | `README.md`, `docs/readme/banner.png`, `banner-light.png` | new | byte-identical to `brand/readme/` |
| README drawings of the app | `docs/readme/*.svg` (the mark in the drawn top bar of `hero-*`, `building-*`) | new | `scripts/readme_art.py` run again |
| The same drawings inside the Discord art | `scripts/discord/art/guides/*.png`, `banner.png`, `profile-banner.png` | new | `render.py` run again headless after the drawings |

## Still old: no script on this branch can retake them

Not rechecked on the site and README branch: these are app pictures and Discord motion, swept with the app's assets.

| Surface | File | Now | Why, and what to do |
|---|---|---|---|
| Docs: release, print simulation | `docs/images/release.webp`, `print-sim.webp` | old | no `docs_shots.py` scene takes them; add scenes, or retake by hand in the app |
| Docs animation: the print played | `docs/images/print-sim-play.webp` (unreferenced) | old | `make_app_media.py --clips print` fails on this branch waiting for "Simulate the print" (the Make stage changed; not the brand) |
| Docs: fit, measure, overhang, thickness maps | `docs/images/app-fit.webp`, `app-measure.webp`, `app-overhang.webp`, `app-thickness.webp` | old | `docs_shots.py maps` fails on this branch, twice, waiting for an item reading "Thickness" (a change in the Check stage, not the brand; not investigated here) |
| Unreferenced docs pictures | `docs/images/` app-print-layers, app-print, app-render, app-share, app-slicers, app-whats-new, hero, home-composer, home-designs, home-empty, home-model-menu, render-studio | old where they show the app | nothing links to them and no script writes them: keep or delete (the owner's call) |
| Unreferenced 2026 screenshots | `docs/screenshots/*.jpg`, `*.png` (41 files, "FORM" era) | old | nothing links to them; delete them or keep them as history: the owner's call |

## Checked, no mark

| Surface | Result |
|---|---|
| macOS DMG background and volume icon | none: releases ship as zips (`.github/workflows/app-build.yml`), no DMG is made |
| Windows installer | none: a zip; the exe's icon is `icon.ico` (above) |
| Linux `.desktop` file | none in the repository; the window icon comes from `icon-*.png` |
| Tray or menu-bar icon, notification icons | none: the app has no tray item and posts no system notifications with an icon |
| File-type icons for project files | none: no document types are declared in `packaging/form.spec` |
| Release notes, download page | `docs/releases/1.2.0.md` has no pictures; the download buttons are `docs/readme/download-*.svg` (no mark) |
| Drawings, PDFs (title block, parts list, instructions, test plan, results report) | text only: "Form Studio" as creator and in foot lines (`form/drawing/qtpaint.py`, `form/pdfdoc.py`, `form/bom.py`, `form/instructions.py`, `form/reports.py`); no mark is drawn |
| Turntable and morph animations | `form/animate.py`: a text caption, no mark; `docs/assets/*.gif` none |
| HTML bench report | `form/bench/publish.py`: favicons from the site (above), no drawn mark |
| Bench example pictures | `form/app/assets/bench/*.png`: parts only |
| Design records | `brand/options/`, `docs/design/directions/` keep the old mark on purpose: the record of how the brand was chosen |
