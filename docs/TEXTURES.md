# Displacement textures

A texture is fine relief on the surface: a knurl on a grip, hex tiles, leather grain, wood grain, a carbon twill,
brick, Voronoi cells, or any grayscale image. Form Studio puts it on a design as a **feature with parameters**, or on
any mesh you bring, and checks that the result can still be printed.

## On a design

The texture is one feature of the design's source: a `mesh_texture()` method and two parameters, **Texture depth**
(`tex_depth`, mm along the normal; negative presses in) and **Texture size** (`tex_scale`, mm). Nothing is baked:

- the STEP is the smooth solid, so CAD exchange, drawings and checks see the real body;
- the STL, OBJ, GLB, the stage and the renders carry the texture; a design's exports have no 3MF, but a release's
  3MF carries the texture, and `texture(project, ..., out="part.3mf")` writes the textured 3MF (audited) at once;
- change a parameter and the texture follows; remove it and the exports are the smooth body again.

```
form texture design grip knurl depth=0.4 scale=2 skip_up_deg=20 skip_down_deg=20
form texture design grip --remove
```

Over MCP: `texture(project, kind, depth, scale, ...)` (pass `expect_head`).

## On a mesh file

```
form texture mesh part.stl hex depth=0.3 scale=2.5 out=part-hex.3mf pick=10,0,0
```

The mesh is welded, split into regions at creases sharper than 30°, textured and written as STL or 3MF. `pick=` is a
point on each face to texture; without it, every face is.

## Kinds

| Kind | What it is | `scale` is |
|---|---|---|
| `knurl` | diamond knurl about `axis` | the pitch |
| `hex` | hexagon tiles with grooves | the tile size |
| `leather` | soft cells over two octaves of noise | the grain size |
| `wood` | growth rings about `axis`, bent by noise, with fibres along it | the ring spacing |
| `carbon` | 2 × 2 twill of rounded tows (same as `weave`) | the tow width |
| `brick` | running bond, mortar grooves | the course height |
| `voronoi` | raised cells with grooves (same as `cells`) | the cell size |
| `noise`, `grain`, `ribs` | sand-cast, grain, rings or flutes | the wavelength or pitch |
| `heightmap` | a grayscale image, `image=` (`blur_px` softens it) | the tile size |

## How it stays seam-free and printable

- **No UV seam.** Noise, cells, leather and wood are solid patterns: the value at a point depends only on where it
  is. Hex, carbon, brick and a triplanar image blend three planar projections by the normal (|n|⁴), so a curved face
  shows no seam. Knurl and flutes round their repeats to a whole number about the axis, so they close.
- **Adaptive subdivision.** Edges are split until they are a quarter of the pattern's period (two texels of an
  image), only on the faces that get the texture; flat slivers are flipped into better triangles as it goes. A
  design's export grows its edges to stay within the triangle budget and says so ("coarser"); a mesh file whose
  texture would need more is refused with the `scale` that fits, instead of running for an hour.
- **Masks.** Faces by feature (or by picked region on a mesh), boxes to keep or leave smooth, and an angle mask that
  leaves faces near flat (the top skin, the underside) smooth. Boxes are decided on the subdivided triangles, so a
  band cuts a long CAD triangle where it should. Every border and every crease fades the depth out over
  `edge_falloff` (1.5 mm by default), so seams stay closed and edges stay crisp.
- **No folds.** Where the displaced surface would cross itself (a steep groove next to a fold, a texture pressed into
  a thin wall), the depth is damped around that place until it does not; the result says how many places
  ("unfolded").
- **The audit.** Computed on the displaced triangles: every edge has two triangles, they agree about the outside,
  the shells are the shells there were (the same definition as the pipeline's "Export mesh is closed" check), and
  no two triangles cross (a grid over the triangles' boxes, then an exact segment-triangle test; triangles that
  share a vertex and coplanar overlaps are not tested, and the result says so). It has a time limit and says when it
  was cut short. Only then is it called printable.
- **Progress.** A long texture reports what it is doing (subdividing, displacing, the self-intersection test), so
  an agent's call is never silent.

## In the app

The Bench's **Texture** row (Design) shows the audit of the design's textured export mesh. The stage draws the
textured part.
