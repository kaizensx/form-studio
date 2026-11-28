# Process-grade meshes

A mesh that looks right in a viewer can still break the work done with it. The kernel's own tessellation is tuned for
drawing: long needles across flat faces and slivers down cylinders. Displacement, lattices, slicing and FEA
preparation need the opposite: a closed mesh of near-equilateral triangles. **Mesh quality** makes that mesh from the
solid and says how good it is.

```
form mesh quality bracket target=1.0 chord=0.02 out=bracket.stl
form mesh quality --step part.step target=0.8
```

Over MCP: `mesh_quality(project=... | step=..., target_mm, chord_mm, adaptive, out)`.

## What you get

- **Watertight and conforming.** Every edge between two faces of the solid is cut once and shared by both, so the
  mesh is closed across face boundaries.
- **The solid's edges and corners kept.** A triangle never crosses from one face of the solid to the next, and every
  triangle still knows its face. A box stays a box.
- **A target edge length that shortens where the surface curves.** The edge that keeps a triangle within the chord
  `chord_mm` of a surface of curvature k is about √(6 · chord / k); the target is the smaller of that and
  `target_mm` (`--uniform` turns this off).
- **Near-equilateral triangles.** Isotropic remeshing in five passes: long edges split, short ones collapsed (never
  when a triangle would turn over or a feature curve would move further than the chord), edges flipped inside each
  face to the Delaunay criterion, vertices relaxed along the surface and put back on it.

## The numbers

Every result states, beside the kernel tessellation's own numbers:

| Number | Meaning |
|---|---|
| min angle, 1st percentile | the smallest triangle angle, and the 1 % worst |
| aspect | longest edge over the shortest altitude × √3/2 (1 = equilateral) |
| slivers | triangles with an angle under 5° |
| edge against target | the share of edges between half and one and a half times their target |
| watertight, shells | every edge has two triangles; connected pieces |
| deviation | vertices, edge midpoints and centroids against the reference surface (exact distance) |

For example, a 40 × 30 × 20 mm block with a Ø12 hole and R3 corners at a 2 mm target: about 10,800 triangles, min
angle 11°, no slivers, aspect at most 5.7, within 0.023 mm of the reference; the kernel's tessellation of the same
block has 93 % slivers.

## In the app

The Bench's **Mesh quality** row (Make) runs it at 1/60 of the part's size and keeps the mesh as STL.
