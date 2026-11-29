# The home page's showcase design

The home page draws one engineered assembly twice: in the hero, as a feature stack that comes apart as the page
scrolls (`site/js/home.js`, three.js), and in the drawing section, as the engine's own four-view drawing. Both read
the four files in this folder and nothing else, so putting a new design on the page is a file copy:

| File | What it is | Written by |
|---|---|---|
| `hero.json` | The manifest: parts, explode vectors, features with their parameter values | the showcase export |
| `hero.glb` | One mesh per feature, assembled pose | the showcase export |
| `drawing.svg` | The drawing's views and dimensions, inked by the page's stylesheet | `site/tools/drawing_svg.py` |
| `drawing.json` | The drawing's title-block facts and view boxes | `site/tools/drawing_svg.py`, plus three keys |

`site/tools/check_site.py` validates all four against this contract and fails the build on any mismatch.

Only showcase designs go here (branch `showcase`, outputs in `showcase/<name>/`). Never a built-in recipe.

## hero.json (schema 1)

```json
{
  "schema": 1,
  "name": "Bench vice",
  "brief": "The person's words the design was made from.",
  "rev": 7,
  "source": "showcase/bench-vice @ <commit>",
  "units": "mm",
  "up": [0, 0, 1],
  "glb": "hero.glb",
  "drawing": "drawing.svg",
  "view": {"azimuth": -38, "elevation": 24},
  "parts": [
    {"id": "jaw", "label": "Moving jaw", "explode": [0, 0, 60], "parent": "body", "joint": {"kind": "prismatic"}}
  ],
  "features": [
    {"n": 1, "id": "holes", "part": "jaw", "label": "Bolt holes", "kind": "cut", "node": "jaw/holes",
     "text": "4 × Ø5.2 on Ø60",
     "values": [{"param": "hole_d", "label": "Bolt hole", "value": 5.2, "unit": "mm"}],
     "lift": [0, 0, 18]}
  ],
  "proof": {"rev": 7, "proved": 9, "total": 9}
}
```

- `schema` is 1. Keys are only ever added.
- `name`, `rev`, `brief`, `source`: shown in the hero's caption and the drawing's title block. `source` says where the
  export came from (the showcase design and commit).
- `units` is `mm`; `up` is the model's up axis (Form Studio designs are Z up).
- `view` (optional): the camera's azimuth and elevation in degrees. Default -38 and 24.
- `parts[]`: every part once. `explode` is the part's offset in mm when the assembly is fully apart, in world axes
  (the engine's explode vectors; a part's offset is already resolved through its parents). `parent` and `joint` are
  shown as text only (`kind`: `fixed`, `revolute`, `prismatic`, `cylindrical`, `ball`).
- `features[]`: in build order, `n` from 1. `id` is the feature id in the design's source; `part` names a part;
  `kind` is `add` (material the feature adds) or `cut` (material it removes, drawn as a translucent ghost that rises
  out of the part). `node` is the GLB node holding its mesh. `lift` is the feature's offset in mm within its part
  when the stack is fully spread.
- `text` is the label after the feature's name. It is composed from `values` by the exporter, never typed by hand;
  `values[]` are the parameters the feature reads, with the value of revision `rev`.
- `proof` (optional): the proof sheet's count at `rev`.
- `provisional: true` marks a stand-in. The page then says so under the hero and the drawing. A real export leaves
  the key out.

## hero.glb

Binary glTF 2.0, as `site/tools/export_site_data.py`'s `GLB` class writes it: one node per feature named
`<part>/<feature>` (the manifest's `node`), `extras` `{"part", "feature", "kind"}`, positions in mm in the assembled
pose, int16 normalised with `KHR_mesh_quantization` and the node's translation and scale undoing it, triangles as
`uint16` or `uint32` indices. No normals, materials or textures: the page shades it.

A feature's mesh is what that feature changed: for `add`, the material it added that is still in the final solid;
for `cut`, the material it removed. Keep the file under 600 kB (the page's budget, checked).

## drawing.svg and drawing.json

Run the engine's drawing of the same design (`form drawing <project> --sheet A3`) and convert its sheet scene:

```
python site/tools/drawing_svg.py <drawing folder>/sheet.json site/assets/showcase/drawing.svg
```

`drawing_svg.py` writes both files. Then add to `drawing.json`: `"schema": 1`, `"part"` (the name in the title
block) and `"rev"`. Its own keys are `size_mm`, `scale`, `projection` (`first` or `third`), `sheet`, `views[]`
(`id`, `role`, `box` in mm from the top left) and `dimensions` (a count). The page draws the sheet as it is: views
in the projection's arrangement, unlabelled as on the engine's sheet, and a section with its own label.

## The stand-in in this folder now

`provisional: true`. The flange is the proof-sheet design of `scripts/proof_demo.py` (holes at Ø5.2); the shaft was
written only to test the motion. Neither is a built-in recipe. Replace all four files with a showcase export.
