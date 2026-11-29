# site/assets

The website's own files: the brand (from `brand/`, see `brand/ROLLOUT.md`), the showcase designs (`showcase/`, see
its README), the data the home page draws (`data/`) and the icons. The Pages workflow leaves this file out of the
published site.

## TODO: docs screenshots to retake

These eight pictures in `docs/images/` still show the old five-stage window (Describe, Design, Fit, Review, Make).
`site/build.py` leaves them out of the docs pages (`OLD_UI`), so the website shows no old layout; `docs/FEATURES.md`
still links them. Retake each one in the current window once the Home and brand branches are merged, then delete its
name from `OLD_UI` in `site/build.py` and tick it here.

| Picture | Used in | Its caption |
|---|---|---|
| [ ] `home.webp` | `docs/FEATURES.md` › Start from anything | Home: one composer for words, photos, sketches, files and links, with every design below |
| [ ] `building.webp` | `docs/FEATURES.md` › Start from anything | A design being built, feature by feature |
| [ ] `app-thickness.webp` | `docs/FEATURES.md` › Analysis, measurement and annotations | Wall-thickness map |
| [ ] `app-overhang.webp` | `docs/FEATURES.md` › Analysis, measurement and annotations | Overhang map |
| [ ] `app-measure.webp` | `docs/FEATURES.md` › Analysis, measurement and annotations | Measure: a distance across the part, snapped to its faces |
| [ ] `release.webp` | `docs/FEATURES.md` › Release | Release: the gate, the frozen files with hashes, and the history |
| [ ] `app-fit.webp` | `docs/FEATURES.md` › 3D printing (optional) | Fit: a section through the pocket and the modelled chance of fitting |
| [ ] `print-sim.webp` | `docs/FEATURES.md` › 3D printing (optional) | The print simulated from the slicer's G-code, layer by layer |

`render-desk-blue.webp` is a render with no window in it and stays.
