LARGE ASSEMBLIES: many parts (an engine, a gearbox, a machine, a conveyor)

A design of tens or hundreds of solids costs time in three places: every feature that works on the whole body, every
solid that is meshed and written, and every part the checks measure. Plan for it before the first create_design.

BUILD PART BY PART
  Skeleton first, then one feature per kind of part: @feature("Pistons", parts=12), @feature("Valves", parts=48).
  Each feature adds its parts to the body and leaves the others alone: take the body's solids and append, never
  fuse the whole assembly or cut through it. A feature that unions, cuts or fillets across every part repacks all of
  them and is the one that runs out of its budget.
  Cut and finish a part before it is placed: holes, grooves and fillets on the one shape, then its copies.
  Build up with run=False on edit_design, add_feature and commit_change while parts are still coming: no exports,
  no checks, one build per call. Run the pipeline once the assembly is complete.

IDENTICAL PARTS: MAKE ONE, PLACE COPIES
  Build a repeated part once and move it into place:
      piston = make_piston(v)                                  # once
      out += [Pos(x, 0, z) * Rot(0, 0, a) * piston for x, z, a in places]
  Copies of one shape share their geometry. Form Studio finds them, and also parts built again with the same
  numbers (same volume, area, faces and moments, and a rotation that carries one onto the other; a mirror image is a
  different part), and does the work once per shape: the STEP is an assembly with each shape written once and
  every copy an instance of it, the STL and 3MF mesh each shape once and place the copies, and the wall-thickness
  check measures one of each. The export's "instances" says what was found ({"solids": 208, "unique": 10, ...}).
  A part built again inside the loop is still found, but each copy costs its own build time: make it once.

KEEP FEATURES SMALL
  A feature's default budget grows with the parts already in the body (one more per 40 solids, up to four times);
  a feature you know is slow gets its own: @feature("Crankshaft", budget=240). A feature that ran out names itself:
  suppress it (edit_design op "suppress") and go on, or split it (op "split").

CHECK PER PART
  export_part(project) lists the parts (and how many copies each has); export_part(project, part="piston_1")
  writes that part's STEP and STL in seconds. mass_properties(project, part=...) and measure(project, at=[...])
  work on one part. render(view="exploded") shows them apart.

WHEN THE FULL EXPORT OR CHECKS DO NOT FINISH
  The limits of the export and the checks grow with the design's solids and faces and its measured build time. If
  they still run out, the pipeline runs a light check at once: each part valid, and an interference sample (the part
  pairs whose boxes overlap most, intersected on the B-rep). get_project shows it as rows, with a WARN row that the
  full exports or checks were deferred. It is not the full checks: say so.

TIMEOUTS
  A call that runs out of time says which cheaper call to make next (one part, a section map instead of a full map,
  fewer parameters, a background job and get_job) and whether other work was running meanwhile. The identical call is
  refused for ten minutes with that advice; force=True runs it anyway. A call whose size says it cannot finish is
  refused before it starts.

BUDGET (a Mac, a V12-like assembly of 208 solids, 2,492 faces: tests/fixtures/assemblies/v12_like.py)
  Build about 10 s. Exports (STEP, STL, OBJ, GLB, 3MF) about 12 s with its copies found, 31 s without. The checks about
  20 s with one of each part measured, 130 s or more without.
