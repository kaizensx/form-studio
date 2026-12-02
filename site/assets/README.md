# site/assets

The website's own files: the brand (from `brand/`, see `brand/ROLLOUT.md`), the showcase designs (`showcase/`, see
its README), the data the home page draws (`data/`) and the icons. The Pages workflow leaves this file out of the
published site.

## TODO: docs screenshots to retake

These pictures in `docs/images/` still show the old app: the five-stage window (Describe, Design, Fit, Review, Make)
or the old F mark from before the Matriz. `site/build.py` leaves them out of the docs pages (`OLD_UI`), so the website
shows no old window and no old mark; `docs/FEATURES.md` still links them. Retake each one from the 1.2 app, with the
new Home and the Matriz, then delete its name from `OLD_UI` and tick it here.

| Picture | Used in | Its caption | What is old |
|---|---|---|---|
| [ ] `app-fit.webp` | `docs/FEATURES.md` › 3D printing (optional) | Fit: a section through the pocket and the modelled chance of fitting | five-stage window, old mark |
| [ ] `app-measure.webp` | `docs/FEATURES.md` › Analysis, measurement and annotations | Measure: a distance across the part, snapped to its faces | five-stage window, old mark |
| [ ] `release.webp` | `docs/FEATURES.md` › Release | Release: the gate, the frozen files with hashes, and the history | five-stage window, old mark |
| [ ] `print-sim.webp` | `docs/FEATURES.md` › 3D printing (optional) | The print simulated from the slicer's G-code, layer by layer | five-stage window, old mark |
| [ ] `app-overhang.webp` | `docs/FEATURES.md` › Analysis, measurement and annotations | Overhang map | old mark |
| [ ] `app-thickness.webp` | `docs/FEATURES.md` › Analysis, measurement and annotations | Wall-thickness map | old mark |

Done: `home.webp` and `building.webp` were retaken in the new window with the Matriz and are back on the site.
Not on the site (not linked from a built page): `print-sim-play.webp` also shows the old mark. The try-it pictures
of the old site's replica were removed with the replica.

`render-desk-blue.webp` is a render with no window in it and stays.
