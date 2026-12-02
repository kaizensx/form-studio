OpenSCAD designs (design_guide(topic="openscad")). The core contract is design_guide(topic="core").

OPENSCAD (create_design(..., language="openscad"))
  The source is a .scad file. Each top-level number with a Customizer range comment becomes a Form Studio parameter:
      // Inner width (mm)          <- the comment line above is the label; "(deg)" sets the unit to degrees
      width = 40; // [20:1:120]    <- [min:step:max] or [min:max]; /* [Hidden] */ ends the parameters
  Form Studio runs `openscad -o part.stl -D width=...` and brings the mesh into the pipeline. It is a mesh design:
  no STEP export, no B-rep validity check, one feature only (no per-feature picking or impact), no FreeCAD
  re-check. Those are reported as "not available for mesh designs", never faked. Mesh volume, closed-mesh,
  wall thickness (ray-cast on the triangles), overhangs, build volume and the slice still run. Prefer Python
  (build123d) when the part needs STEP, feature-level edits or a fit interface.
