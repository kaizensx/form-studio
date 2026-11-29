# Rolling out the Matriz

Which file each surface uses. Everything is built by `brand/build.py` from `brand/masters/`; never copy an old file
forward. Surfaces marked **done** changed on the `brand-matriz` branch; the others are drop-ins for whoever owns them.

## The app (done on this branch)

| Surface | File | Read by |
|---|---|---|
| macOS app icon (Dock, Finder, Cmd-Tab) | `form/app/assets/icon.icns` (Apple's template; 16 to 1024, @1x and @2x) | `packaging/form.spec` (`icon=`) |
| macOS window icon | `form/app/assets/icon.png`, `icon-512/256/128/64/32/16.png` | `form/app/main.py` (`QIcon`) |
| Windows exe, taskbar, Explorer, window | `form/app/assets/icon.ico` (16, 20, 24, 32, 40, 48, 64, 256), `form/app/assets/windows/icon-*.png` | `packaging/form.spec`, `form/app/main.py` |
| Linux window and icon theme | `form/app/assets/linux/hicolor/<size>/apps/form-studio.png`, `scalable/apps/form-studio.svg` | `form/app/main.py`; a future `.desktop` file (`Icon=form-studio`) |
| Top bar: lockup on Home, mark beside a design's name | `Logo { size: 24 }` / `Logo { size: 18 }` | `form/app/qml/Form/TopBar.qml` |
| The mark and wordmark in QML | `form/app/qml/Form/Logo.qml`, `LogoPaths.js` (generated) | About, Settings › software, first run |
| Opening screen | `form/app/qml/Form/Splash.qml`: the reveal, then it lands on the top bar's logo | `form/app/qml/Main.qml` |
| Theme tokens | `Theme.markPart` (clay / `#161616`), `Theme.markOrigin` (`#3ee6ff` / `#06708d`) | `Logo.qml`, `Splash.qml` |
| README drawings of the app | `scripts/readme_art.py` `logo()` draws the Matriz (the drawings change when that script is next run) | `docs/readme/*.svg` |
| Discord bot's default avatar | `scripts/discord/art/icon.png` (= `brand/upload/discord-server-icon-512.png`) | `scripts/discord/setup_server.py` |

## The website (`site/`, owned by the site branch)

Run `QT_QPA_PLATFORM=offscreen .venv/bin/python brand/build.py --site` to copy these in, or copy them by hand:

| Site file | From |
|---|---|
| `site/favicon.ico` | `brand/web/favicon.ico` (16, 32, 48; the mark on a dark tile) |
| `site/assets/favicon.svg` | `brand/web/favicon.svg` (follows a light or dark tab: ink plate and `#06708d` datum on light, clay and `#3ee6ff` on dark) |
| `site/assets/favicon.png` | `brand/web/favicon-32.png` |
| `site/assets/apple-touch-icon.png` | `brand/web/apple-touch-icon.png` (180) |
| `site/assets/icon-192.png`, `icon-512.png` | `brand/web/icon-192.png`, `brand/web/icon-512.png` |
| a new `"purpose": "maskable"` entry in `site/manifest.webmanifest` | `brand/web/icon-maskable-512.png` (the mark inside Android's 80 % safe circle) |
| `site/assets/og.png` (og:image, twitter:image) | `brand/web/og.png` (1200 × 630) |
| `site/assets/lockup.svg`, `lockup-light.svg` (header, footer) | `brand/lockup.svg`, `brand/lockup-light.svg` |
| the hero or page-load reveal | `brand/animated-lockup.svg` / `animated-lockup-light.svg` (or `animated-mark*.svg`) as `<img>`; it honours `prefers-reduced-motion` itself; `brand/animated-mark-static*.svg` where nothing should move |

The site also draws the old mark inline, in its replicas of the app (`site/index.html` `.hw-mark`, `site/js/desk.js`
and `site/js/tour.js` `MARK`, all `viewBox="8 8 48 48"` with the F as a frame). Replace each with the Matriz in its
own square, keeping the classes (`.f` is the plate, `.o` the datum):

```html
<svg class="mark" viewBox="0 0 98 98" aria-hidden="true"><path class="f" fill-rule="evenodd" d="M46 0H84L98 14V98H14L0 84V46Z M30 23H76V39H47V47H66V62H47V77H30Z"/><path class="o" d="M0 0H18V18H0Z"/></svg>
```

The plate is clay `#d8d3c8` on the room and `#161616` on paper; the datum is `#3ee6ff` on the room and `#06708d` on paper. The Matriz is square
where the old F was 40 × 48, so a replica's mark box goes from 15 × 18 to 18 × 18 px at the same height.

## The README (`README.md`, owned by the README branch)

| README element | File |
|---|---|
| Header lockup, dark theme | `brand/readme/lockup-dark.svg` (or `.png`, 923 × 192, shown at 96 px tall) |
| Header lockup, light theme | `brand/readme/lockup-light.svg` (or `.png`) |
| The banner at the top (`docs/readme/banner.png`) | `brand/readme/banner.png` (2400 × 1260, the social card at 2x); `brand/readme/banner-light.png` for GitHub's light theme |
| Discord #welcome art (`scripts/discord/setup_server.py` reads `docs/readme/banner.png`) | the same banner, once the README branch copies it |

For a header that follows GitHub's theme:

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/readme/lockup-dark.svg">
  <img src="brand/readme/lockup-light.svg" alt="Form Studio" height="48">
</picture>
```

## By hand (brand/OWNER_STEPS.md)

GitHub's social preview and avatar, and Discord's server icon, banner, emoji and bot: `brand/upload/`.

## Left as they are, on purpose

- `brand/options/` and `docs/design/directions/` keep the earlier mark: they are the record of how the brand was
  chosen, not surfaces anyone sees in the product.
- `scripts/discord/art/welcome.gif` still has the old lockup (its recorder opens a window; OWNER_STEPS.md). The guide
  covers and banners are redrawn, but their drawings of the app come from `docs/readme/*.svg` (old until the README
  branch reruns `scripts/readme_art.py`).
- The full list, surface by surface, with what is still old and why: [`AUDIT.md`](AUDIT.md).
- `docs/readme/*.svg` are redrawn only when `scripts/readme_art.py` is run (the README branch owns that run).
