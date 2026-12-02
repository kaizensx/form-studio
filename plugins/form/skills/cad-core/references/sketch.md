Sketch features: add_feature(kind="extrude" | "cut" | "revolve" | "groove", sketch=...) (design_guide(topic="sketch")).
The core contract is design_guide(topic="core").

WHY A SKETCH
  A feature made from a sketch is a profile with constraints and named dimensions, extruded, cut or revolved. Its
  named dimensions become parameters ("<feature>_<name>"), get_sketch / edit_sketch read and change it, and it
  exports as a native sketch feature (Pad, Pocket, Revolution, Groove) instead of a frozen solid. Use it for
  prismatic profiles, turned parts (a revolve of a half section) and holes; write code (kind="code") for what a
  profile cannot say. The design must exist first: create_design with the skeleton, then add_feature.

THE SCHEMA (exactly this; indexes are positions in the lists, from 0)
  sketch = {
    "plane": {"datum": "XY" | "XZ" | "YZ", "offset": mm},     # or {"ref": "<datum plane feature id>"}
    "points": [[x, y], ...],                                 # mm, in the plane's own x and y
    "entities": [
      {"k": "line", "p": [i, j]},                            # from point i to point j
      {"k": "circle", "p": [c], "r": mm},                    # centre point c
      {"k": "arc", "p": [c, s, e]},                          # centre, start, end: counter-clockwise from s to e
      {"k": "line", "p": [i, j], "construction": true}],     # an axis or guide: not part of the profile
    "constraints": [                                         # optional; the points are where they are drawn
      {"k": "horizontal" | "vertical", "e": [entity]},
      {"k": "coincident", "p": [i, j]}, {"k": "parallel" | "perpendicular" | "tangent" | "equal", "e": [a, b]},
      {"k": "length", "e": [entity], "value": mm, "name": "w"},       # a name makes it a parameter
      {"k": "radius" | "diameter", "e": [circle or arc], "value": mm, "name": "hole_d"},
      {"k": "distance", "p": [i], "e": [line], "value": mm}, {"k": "hdist" | "vdist", "p": [i, j], "value": mm},
      {"k": "angle", "e": [a, b], "value": deg}]}
  Plane axes: XY: x = X, y = Y, normal +Z. XZ: x = X, y = Z, normal -Y. YZ: x = Y, y = Z, normal +X. "offset" moves
  the plane along its normal (XY offset 10 is the plane z = 10).
  On a flat face of the part instead: leave the plane out and give picks=[{"at": [x, y, z]}] (a point on that face);
  the face's plane replaces the datum and is found again on every rebuild.
  The profile is every closed loop of non-construction entities: lines joined end to end (the same point index),
  circles, arcs. Several loops in one sketch are several profiles (holes in a pattern are one sketch).

  Also read, and written back in this form: "type" or "kind" for k; "a"/"b", "p1"/"p2", "from"/"to",
  "start"/"end" or "points" for a line's p; "center" for a circle's p and "center", "start", "end" for an arc's;
  "radius", "d" or "diameter" for r; {"x": x, "y": y} for a point; [x, y] in place of a point index; "entities" /
  "points" for a constraint's e / p; plane "XZ". Anything else is refused with the field's name.

THE OTHER ARGUMENTS
  extrude: depth (mm, along the plane's normal); cut: depth (0 = through all), into the part; revolve (adds) and
  groove (cuts: a revolve that removes material, PartDesign's Groove): angle (degrees, default 360) and axis_entity, the index of the line it turns about (a profile edge on the axis, or a
  line with "construction": true; with exactly one construction line it may be left out). options= end conditions:
  end blind | through | next | face | vertex | offset | mid, end2, depth2, reverse, draft, thin, new_body (see
  add_feature). preview=True builds and reports, saves nothing: use it for the first try of every sketch.

EXAMPLE 1: A TURNED HUB (revolve of a half section)
  Draw half the section on XZ (x = radius, y = height) against the axis x = 0, and turn it about that edge:
    add_feature(project, kind="revolve", feature="hub", angle=360, axis_entity=5, preview=True, sketch={
      "plane": {"datum": "XZ", "offset": 0},
      "points": [[0, 0], [30, 0], [30, 8], [12, 8], [12, 40], [0, 40]],
      "entities": [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]}, {"k": "line", "p": [2, 3]},
                   {"k": "line", "p": [3, 4]}, {"k": "line", "p": [4, 5]}, {"k": "line", "p": [5, 0]}],
      "constraints": [{"k": "length", "e": [1], "value": 8, "name": "flange_t"},
                      {"k": "length", "e": [3], "value": 32, "name": "boss_h"}]})
  Entity 5 runs from (0, 40) to (0, 0): the Z axis. A revolve adds material; kind="groove" takes the same half
  section and axis and cuts it from the part instead (an O-ring groove, a turned recess). A turned groove, a chamfer
  or a stepped bore can also be drawn into the half section itself (the outline goes in and out where the groove is; the bore is
  the outline leaving the axis: start at [4, 0] instead of [0, 0] and turn about a construction line on x = 0). A
  straight bore through the axis is also a cut of a circle (example 3) on the end face.

EXAMPLE 2: A SLOT CUT INTO A PLATE (cut)
  A plate 80 x 60, its top face at z = 10. A rectangle on XY at the top, cut 4 mm deep:
    add_feature(project, kind="cut", feature="slot", depth=4, preview=True, sketch={
      "plane": {"datum": "XY", "offset": 10},
      "points": [[-25, -5], [25, -5], [25, 5], [-25, 5]],
      "entities": [{"k": "line", "p": [0, 1]}, {"k": "line", "p": [1, 2]},
                   {"k": "line", "p": [2, 3]}, {"k": "line", "p": [3, 0]}],
      "constraints": [{"k": "horizontal", "e": [0]}, {"k": "vertical", "e": [1]},
                      {"k": "length", "e": [0], "value": 50, "name": "slot_l"},
                      {"k": "length", "e": [1], "value": 10, "name": "slot_w"}]})
  depth=0 cuts through everything; picks=[{"at": [0, 0, 10]}] instead of the plane puts it on that face.

EXAMPLE 3: FOUR HOLES THROUGH THE PLATE (cut of circles)
    add_feature(project, kind="cut", feature="holes", depth=0, preview=True, sketch={
      "plane": {"datum": "XY", "offset": 10},
      "points": [[-30, -20], [30, -20], [30, 20], [-30, 20]],
      "entities": [{"k": "circle", "p": [0], "r": 2.6}, {"k": "circle", "p": [1], "r": 2.6},
                   {"k": "circle", "p": [2], "r": 2.6}, {"k": "circle", "p": [3], "r": 2.6}],
      "constraints": [{"k": "diameter", "e": [0], "value": 5.2, "name": "hole_d"},
                      {"k": "equal", "e": [0, 1]}, {"k": "equal", "e": [0, 2]}, {"k": "equal", "e": [0, 3]}]})
  A standard clearance, tapped or counterbored hole on a picked face is add_feature(kind="hole") instead.

WHEN IT IS REFUSED
  The refusal names the field: "Entity 2 (arc) needs 3 existing point(s) in p", "Point 4 is [1, 2, 3], not two
  numbers", "A revolve needs axis_entity", "The sketch has no closed profile" (an end that meets nothing: join the
  lines with the same point index). Change that field; the same call fails the same way. get_sketch(project,
  feature) shows a saved sketch in this form; a feature written as code has none (its refusal says how to redraw
  it as a sketch feature).
