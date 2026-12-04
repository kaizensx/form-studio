---
name: texture
description: Put a knurl, ribs, cells, grain, leather, a weave or an image relief on a Form Studio design, choosing between a B-rep texture (in the CAD solid and the STEP) and a mesh texture (in STL, OBJ, GLB, a release's 3MF and renders only), or texture a mesh file. Use when a design needs a textured, knurled, ribbed or patterned surface. For where a hand needs grip and how to size it, start with grips-and-ergonomics.
---

# Texture

FORM tools: `texture()`, `design_guide()`, `add_feature()`, `edit_design()`, `render_photo()`, `get_project()`,
`refine_design()`.

1. Read `references/texture.md` (also `design_guide(topic="texture")`): the B-rep helpers (knurls, spiral ribs,
   wrapped ribs, embossed cells, `form.patterns`) and the mesh texture kinds with their amplitude, scale, regions and
   exclusions.
2. Choose the tier. Seen from a metre away or doing work (grip, alignment, torque): B-rep. Felt or seen up close: a
   mesh texture, and say "mesh texture; STEP carries the smooth body".
3. A mesh texture is one call: `texture(project, kind=, depth=, scale=, features=[...], expect_head=)` writes it as
   a feature with the parameters `tex_depth` and `tex_scale` (one revision); `remove=True` takes it out. `kind`
   with no value lists the catalogue (knurl, hex, leather, wood, carbon, brick, voronoi, noise, grain, ribs,
   heightmap with `image=`). Masks: `features=`, `region=`, `exclude=`, `skip_up_deg`, `skip_down_deg`.
   `texture(file=, out=)` textures a mesh file and audits the result (closed, oriented, no self-intersection);
   places where it would cross itself are damped ("unfolded"), and one too fine for the budget is refused with the
   scale that fits. A 3D model's exports (purpose "model") include a 3MF with each body's colour and material,
   built from the textured STL; a design for printing gets its 3MF from the slice. `texture(project, ...,
   out="x.3mf")` writes the textured 3MF at once, and a release adds one.
   Set the look with it: a carbon texture needs `{"finish": "carbon", "color": "#2a2c30"}` on those features in
   the design's `appearance` method (carbon and weave get it by default when the design names none; wood gets oak). Relief alone in
   clay grey reads as rough plastic, not as the material asked for.
4. A B-rep texture is its own feature, added last with `edit_design(ops=[{"op": "insert", "feature": ..., "role": "finish"}])`, so it can be
   removed or retried without touching the rest. Keep logo fields, seal faces and mating faces smooth, and leave the
   wall under a cut texture its minimum plus the cut depth (`craft.finish_cut`).
5. Look at it in `render_photo()` close-ups; the six-view sheet is too coarse for fine texture. Do not deepen it past
   what the material could hold just to make it visible.
6. For a print, texture survives only above about two nozzle widths in plan and 0.3 mm in depth.

`refine_design(action="propose")` can offer a grip texture among its proposals; nothing is added until you apply it, and `action="undo"` takes it out.
