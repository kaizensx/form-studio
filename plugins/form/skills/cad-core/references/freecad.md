FREECAD FILES (.FCStd)
  Before you finish any FreeCAD PartDesign file (one your own FreeCAD script wrote, or freecad_partdesign's export),
  run inspect_fcstd(path, dimensions=[{"name": ..., "value": ...}, ...]) with the dimensions of the brief (CLI:
  form fcstd lint part.FCStd --dims '[...]'). Fix every error it reports the native way it names (one Body; one
  solid backed by the Tip; sketches with Pad, Pocket, Revolution, Groove, Hole and patterns instead of a baked
  Part::Feature, a Part primitive or a second Body), and every feature that "changed nothing" (a Pocket cutting air
  or pointing the wrong way). A dimension "not carried" is a value the model lacks: compare it with the nearest
  candidates; "solid only" means no sketch or feature holds it, so constrain it in a sketch where it is a design
  value. Run it again after each fix.
  A file with scripted objects (FeaturePython, Python proxies, a type from a module that is not FreeCAD's own) is
  refused before FreeCAD opens it, since opening it runs their code. Pass allow_python=True (CLI --allow-python) only for a file the person says they trust.
  freecad_partdesign is strict by default: a step with no native form, or a design of several solids, is refused,
  and nothing is written or replaced. Rebuild each refused step with the construction it names (refused[].use), or
  make the design one solid. strict=False (CLI --not-strict) writes such steps as frozen solids: a file to look at,
  not native PartDesign. Say so when you hand it over.
  An export of a large design (an assembly of many parts) takes minutes. Send quick calls first (backup,
  export_project): an agent's changing calls run one at a time, so a call sent after it waits for it.
