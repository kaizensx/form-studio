# The home page's showcase designs

Every 3D picture on the home page is drawn from the files in this folder, and every file here is written by
`site/tools/export_showcase.py` from Form Studio's own engine: the showcase design's source (branch `showcase`,
`showcase/<name>/design.py`) is created in a scratch data folder, built by the kernel, checked, drawn and exported.
Nothing is typed by hand. `site/tools/check_site.py` validates the folder against this contract.

| Design | Where the page uses it |
|---|---|
| `planetary-gearbox` | the hero (feature stack), the drawing (its output carrier and shaft), the gearbox demo (couplings and a section plane), the kernel and assembly pictures |
| `pan-tilt-head` | the joint demo (pan and tilt), the parameter demo (yoke inside width), the feature and check pictures |
| `precision-vise` | the vise demo (the jaw's slide driven by the lead screw) |
| `keyboard-65`, `headphones`, `desk-lamp` | the Designs gallery |

Every design with the `showcase` role is also a specimen on the Showcase page (`site/showcase/`, `js/specimens.js`).

Only showcase designs go here. Never a built-in recipe.

## Adding a design

Export it (below). `export_showcase.py` then runs `site/tools/showcase_index.py`, which lists every exported design in
`index.json`; a new one gets the `gallery` role and appears in the Designs gallery as a card that turns and comes apart
on hover (on a phone, when it is in the middle of the screen), and the `showcase` role, which makes it a specimen on
the Showcase page. Nothing on the page names a design. Roles: `hero` (exactly one; `check_site.py` budgets its
file), `gallery`, `demo`, `showcase`. Change them with
`python site/tools/showcase_index.py --role SLUG=hero,gallery --order a,b,c`.

## index.json (schema 1)

`designs[]` in page order: `slug`, `name`, `summary`, `rev`, `json`, `glb`, `glb_bytes`, `parts`, `features`, `joints`,
`build_s`, `checks_pass`, `checks`, `provisional`, `source_url`, `step_url`, `roles`. Everything but `roles` is read
from the design's export. `source_url` and `step_url` link the design's `design.py` and STEP file on GitHub's
`showcase` branch, and are empty until those files are pushed there (`git ls-tree origin/showcase`).

## Refreshing

```
FORM_DATA=.dev/web/sc-g FORM_CONFIG=/nonexistent PYTHONPATH=. .venv/bin/python site/tools/export_showcase.py \
    planetary-gearbox <showcase>/planetary-gearbox/design.py --drawing carrier2 --run --tol 0.3
FORM_DATA=.dev/web/sc-p FORM_CONFIG=/nonexistent PYTHONPATH=. .venv/bin/python site/tools/export_showcase.py \
    pan-tilt-head <showcase>/pan-tilt-head/design.py --drawing yoke --edges --run --tol 0.08 --variants span=110,132,155,178,200
FORM_DATA=.dev/web/sc-v FORM_CONFIG=/nonexistent PYTHONPATH=. .venv/bin/python site/tools/export_showcase.py \
    precision-vise <showcase>/precision-vise/design.py --edges --run --tol 0.1
FORM_DATA=.dev/web/sc-k ... export_showcase.py keyboard-65 <showcase>/keyboard-65/design.py --run --tol 0.3
FORM_DATA=.dev/web/sc-h ... export_showcase.py headphones <showcase>/headphones/design.py --run --tol 0.5
FORM_DATA=.dev/web/sc-l ... export_showcase.py desk-lamp <showcase>/desk-lamp/design.py --run --tol 0.25
```

Each mesh is quantised over its own box, and a shape that appears again elsewhere (a keycap, a switch) is stored once
and placed by its node (site/tools/export_site_data.py `GLB.add`): a copy is reused only when its triangles and box
are the same and every position is within one quantisation step (0.0003 mm on a keycap). The keyboard's 153 parts
are 1.06 MB that way, where they were 2.39 MB stored one by one. Never the Blender `photo-*.png` renders: the site
draws the CAD look only.

Use a fresh FORM_DATA folder when the design's source changed: an existing project of the same name is reused.

## `<slug>.json` (schema 1)

- `schema` 1 (keys are only ever added); `slug`, `name`, `summary`, `rev`, `project`, `source`, `units` (mm), `up`.
- `glb`: the mesh file. `kernel`, `faces`, `triangles`, `volume_mm3`, `bbox`, `build_s` (sum of the feature build times).
- `parts[]`: `id`, `label`, `explode` (mm, assembled frame, resolved through parents), `parent`, `joint`, `attach`,
  `material` (empty for a bought part), `volume_mm3`, `bbox`.
- `joints[]`, `couplings[]`, `mates[]`, `hardware[]`: as the engine's assembly returns them (axis, origin, range,
  parent, the parts each joint moves; follower = ratio × driver + offset).
- `features[]` in build order: `n`, `id`, `label`, `role` (`structure`, `interface`, `access`, `finish`), `kind`
  (`add` for structure, `cut` otherwise), `nodes` (the GLB nodes holding the faces it made, `<part>/<feature>`),
  `labelled`, `text` (the hero's label, composed by the exporter from `values`), `values[]` (`param`, `value`,
  `unit` at revision `rev`), `build_s`, `dvol_mm3`.
- `params[]`: the parameters the design declares (lifted numbers left out): `key`, `label`, `value`, `unit`, `min`,
  `max`, `group`, `feature`, `source` (measured, specified or assumed).
- with `--run`: `checks[]` (`id`, `label`, `status`, `value`, `detail`, `evidence`) and `exports` (files with bytes
  and SHA-256) of the head revision.
- `drawing` and `variants`: the names of the files below, when made. `provisional: true` marks a design still being
  written; the page says so.

## `<slug>.glb`

Binary glTF 2.0 as `site/tools/export_site_data.py`'s `GLB` writes it: one node per (part, feature) named
`<part>/<feature>` with `extras` `{part, feature}`, the faces that feature made on that part, in the assembled pose
(each part's placement applied), int16 with `KHR_mesh_quantization`; with `--edges`, one line node per part,
`<part>/#edges`, its B-rep edges. No normals or materials: the page shades it. Budget: 1.0 MB for the hero's file (the gear
teeth are most of it), 1.1 MB for the others (they load when their section is near).

## `<slug>-drawing.json` / `.svg`

The engine draws one solid, so the drawing is of one part (`--drawing <part>`): the same source with every other
part left out of the result. `drawing_svg.py` converts the sheet scene; dimensions bound to numbers lifted from the
code are left out (`dimensions` shown of `dimensions_on_sheet` placed). Keys: `schema`, `part`, `design`, `rev`,
`svg`, `size_mm`, `scale`, `projection`, `sheet`, `views[]` (`id`, `role`, `box` in mm from the top left),
`dimensions`, `dimensions_on_sheet`, `params`.

## `<slug>-variants.json` / `.glb`

`--variants KEY=a,b,c` commits each value as a revision of the drawn part's own design and builds it. The GLB has one
node per value; the JSON has `param` (`key`, `label`, `unit`, `min`, `max`), `base`, and per value `rev`,
`volume_mm3`, `faces` and `size` as the engine measured them.
