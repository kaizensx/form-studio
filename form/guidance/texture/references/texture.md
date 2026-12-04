TEXTURE, two honest tiers
  B-rep (the CAD solid carries it; STEP, STL, checks and slices all include it). Capped at about 2000 elements:
    craft.knurl(diameter, height, pitch, depth, kind="diamond"|"straight")      exact faceted knurl, chamfered ends
    craft.spiral_ribbed_body([(r, z), ...], ribs, rib_depth, twist, fade=(0.1, 0.2))   one skin with spiral ribs;
        fade eases the ribs into a plain foot and collar; past 80 deg of twist it lofts in runs (noted)
    craft.wrapped_ribs(radius, height, count, rib_w, rib_h, twist)             ribs to fuse onto a cylinder
    craft.emboss_cells(w, d, cell, height, kind="hex"|"diamond"|"dots"|"pyramids", base=0)   raised tiles for a flat face
    craft.cylinder_cells(radius, z0, z1, cell, depth, wall, kind="hex"|"diamond"|"square", inward=True)
        a regular pattern wrapped round a cylinder about Z: subtract it for pockets exactly `depth` deep (a honeycomb
        grip: body - craft.cylinder_cells(15, 5, 55, cell=4, depth=0.6)), fuse it with inward=False for raised cells;
        whole cells round, rows trimmed at z0 / z1. A regular pattern with a stated depth (hex, diamond, grid) is
        B-rep: the depth is exact and the STEP carries it. A mesh texture is for fine, irregular surface.
    form.patterns: hex_vents, perforation_grid, slot_array, knurl, grip_ribs (cutters / adds with computed webs)
  Mesh texture (fine surface: leather grain, stone, carbon-like cells, sand-cast): declare it on the design; the STL,
  OBJ, GLB and the renders carry it, the STEP keeps the smooth body. Say so: "mesh texture; STEP carries the smooth body".
  A 3D model's exports include a 3MF (from the textured STL); a design for printing gets its 3MF from the slice, a release adds a textured one, and texture(project, ..., out="x.3mf") writes one now.
    from form.craft import MeshTexture
    def mesh_texture(self, v):
        return [MeshTexture("cells", amplitude=0.4, scale=5, features=["shell"])]
    The MCP tool texture(project, kind, depth, scale, ...) writes exactly this as a feature with the parameters
    tex_depth and tex_scale (one revision); texture(file=...) textures a mesh file and audits it (closed, oriented,
    no self-intersection; "closed" is the same as the "Export mesh is closed" check). Masks: features=, region=,
    exclude=, skip_up_deg / skip_down_deg (the angle mask); boxes are decided on the subdivided triangles.
    Where the texture would cross itself it is damped there ("unfolded" in the result): no need to make it shallower
    by hand. The result's "measured" holds the depth as made on the export mesh (max, mean, share of the textured
    surface at full depth): report those numbers, never the depth asked. hex, brick and weave on a cylinder are laid
    cylindrically (whole tiles round); projection="planar" lays them flat. A mesh file whose texture needs more triangles than the budget is refused with the scale that fits:
    take the hint, never repeat the call. Never use texture(file=...) as an audit of a design's export: get_project's
    "Export mesh is closed" check and texture(project, ..., out=) are that audit.
    kinds: knurl, hex, leather, wood, carbon (= weave), brick, voronoi (= cells), noise, grain, ribs,
    heightmap (image=, projection=triplanar|planar|
    cylindrical|spherical). amplitude mm (negative presses in), scale mm, features = which feature ids,
    facing="out" = only the outside of a shell, edge_falloff mm at borders and creases.
    region=((x0, y0, z0), (x1, y1, z1)) keeps it to a box (the flanks of a mouse, a band on a lofted face that is one
    feature), exclude=(box, ...) keeps areas smooth (a logo field, a seal face).
    The look goes with it. A texture is relief, not colour: a carbon weave in clay grey reads as rough grey
    plastic. Give the textured features their material's look in appearance():
        def appearance(self, v):
            return [{"features": ["grip"], "finish": "carbon", "color": "#2a2c30"}]
    carbon/weave -> finish "carbon" (#2a2c30, clear coat); wood -> {"material": "oak"} or "walnut". When the design
    names none for those features, carbon and weave textures get the carbon look and wood gets oak by default
    (form/appearance.py TEXTURE_LOOKS), in the viewport, the GLB, photos and game assets; a zone of the design's own
    for those features overrides it. Leather, knurl, cells and the other patterns imply no material: set one.
    Seeing it: the six-view sheet draws a 270 mm helmet at about 0.5 mm a pixel, so a 0.25 mm weave is invisible
    there; it shows in render_photo close-ups and in the app. Do not deepen it past what the material would have
    to make it show in the sheet.
Walls first: a B-rep texture cut into a wall (flutes, grooves, knurl rings) must leave the print minimum under it
(1.2 mm on a 0.4 nozzle). Add it last, role="finish", with craft.finish_cut(body, [lambda d: tool_at(d), ...], depth)
so each cut is only as deep as its wall allows; a finish feature that thins a wall below the minimum is left out of
the build, and its message names the wall and where. Raised textures (ribs, cells) do not thin anything.
Choose: if a person sees it from a metre away or it does work (grip, alignment), make it B-rep. If it is felt or seen
up close, make it a mesh texture. Printed texture needs >= 2 nozzle widths in plan and >= 0.3 mm depth to survive.
