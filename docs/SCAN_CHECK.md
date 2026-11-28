# Scan check

Check a 3D scan of the made part against what it should be: its deviation from the design, fitted spheres,
cylinders and planes and the distances between them, its wall thickness, a flatbed image measured like a measuring
microscope, cleanup and reduction, and a solid from the scan.

**Every number is measured from the scan.** The scan's own accuracy is *assumed* (0.1 mm, a usual figure for a
desktop structured-light scanner, not a property of your scan) until you give it (`accuracy=` on the command line,
`accuracy_mm` over MCP), and every answer says which.

## Deviation from the design

```
form scan check bracket bracket-scan.stl tol=0.1 accuracy=0.05
```

1. **Aligned.** The principal axes of both surfaces give the coarse pose (each of the four ways an axis frame can be
   turned is tried); point-to-plane ICP refines it, leaving out pairs far from the rest so a fixture or overspray
   does not pull the fit. When another pose fits as well, the part is symmetric and the answer says that the scan's
   orientation is not known from its shape.
2. **Mapped.** Every scan vertex gets its signed distance to the design: + where the scan is outside (extra
   material), − inside (missing material), signed correctly at edges and corners.
3. **Regions.** Connected pieces beyond ±tol, largest first, with area, peak and where.
4. **Wall thickness** of the scan itself (below).

The uncertainty of a deviation (k = 1) is √(scan accuracy² + alignment² + the design's tessellation chord²), stated
with the map. The Bench's **Scan check** row (Check) draws the scan on the part on a diverging scale (missing
material blue, extra warm, the surface itself in the part's colour) with the tolerance marked. It is current only
for the head's geometry and the newest scan: a new revision or a new scan makes it stale.

## Fits and measurements

```
form scan fit ballbar.stl sphere at=0,0,10
form scan measure ballbar.stl sphere at=0,0,10 sphere at=148,0,10 what=distance
```

Least-squares fits of the orthogonal distances (the Gaussian fit of coordinate metrology): plane by total least
squares, sphere from the linear fit then Gauss-Newton, cylinder with the axis started from the normals. The surface
under the point is the smooth region of the scan that contains it (`radius=` limits it). Points further than 3σ are
dropped (counted). Each fit reports its residuals (RMS, largest, form error), each parameter's standard uncertainty,
and the scan accuracy. A distance or angle between two fits carries a Monte Carlo uncertainty over both fits, with
the scan's accuracy added for a distance.

## Wall thickness

```
form scan thickness hood.stl
```

From every vertex a ray inward to the nearest opposite face within 30° of parallel. A ray that leaves through an
opening of the scan has no answer: the share that has one is reported, nothing is guessed.

## Flatbed scans

```
form scan flatbed gasket.png dpi=1200
form scan flatbed gasket.png scale=120,80,2480,80,50
```

Sub-pixel edges, lines, arcs and circles fitted to them, every length, radius, diameter and hole-to-hole distance
with its uncertainty (k = 2) from the edge (0.5 px, assumed) and the scale. On the file's dpi alone the result is
**UNCALIBRATED** (a scanner's stated resolution is not a measured one; 0.5 % assumed). A reference on the glass
calibrates it: a bank card (`card`) or two marks of a ruler a known distance apart (`scale=x0,y0,x1,y1,length`).
Not included, and said so: the part's thickness above the glass, the carriage's non-uniformity, dust.

## Cleanup and reduction

```
form scan clean scan.stl out=clean.stl max_error=0.02 --cap
```

The safe repairs (fins, non-manifold edges, orientation, small holes; `--cap` closes a flat open underside; loose
debris), each listed. `max_error` reduces the mesh by edge collapse that keeps it closed, with the tolerance searched
until the deviation **measured** both ways stays within the bound.

## A solid from the scan

```
form scan step scan.stl tolerance=0.05
```

The scan is cleaned, then made into a design by the reconstruction route its triage picks (a parametric part, a
surface body, or a mesh body), whose pipeline exports STEP when the route gives a B-rep.

Over MCP all of it is `scan_check(action=check | attach | fit | measure | thickness | flatbed | clean | to_step)`.
