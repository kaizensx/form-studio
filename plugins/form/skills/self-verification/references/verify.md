SELF-VERIFICATION: result, look, measure, prove, compare, then report

THE LOOP (after every create_design, edit_design, add_feature, commit_change)
  Step      Call                                          Read
  result    the call you just made                        head; verdict and blocking; changed[] status per feature
                                                          (built | skipped) and reused (loaded from checkpoints);
                                                          partial; proof.summary and proof.green; pipeline state
  look      render(project, view="sheet")                 six views and a section. Through the CLI the pictures are
                                                          paths under "images": open them
            render(view="bottom"), render(view="iso_back")   the faces the sheet shows small
            render(view="assembled" | "exploded")         several parts: in place, and pulled apart
            render(highlight="<feature id>")              one feature picked out
            render(upto="<feature id>")                   the body as it stood after that feature
            render_photo(view="three_quarter")            close-ups: texture, small rounds, appearance zones
  measure   measure(project, at=[x, y, z])                the face under the point (type, area, normal), the nearest
                                                          edge, and for a hole or boss its exact diameter and axis
            measure(from_point=[...], to_point=[...])     distance with dX, dY, dZ, and how far each point is from
                                                          the surface (off_surface_mm: 0 means you hit it)
            analyze(project, map="thickness")             stats.min_mm and where; median; share under two perimeters
            analyze(map="draft", pull="+z")               draft against a pull direction (moulding)
            analyze(map="overhang")                       only for a print
            analyze_selection(items=[{"kind": "face", "at": [...]}])   name a face before using it as a pick
  prove     get_project(project)                          verdict, blocking; proof.rows (requirement, measured,
                                                          tolerance, evidence, status, feature); checks with their
                                                          evidence class; craft_fallbacks; release_gate.blocking
  compare   geometry_diff(project, a=<previous rev>)      added and removed volume, regions and their boxes; a picture
            compare_revisions(project, a, b)              what changed: parameters, features, interfaces, fit
  critique  critique(project, notes=...)                  close-ups per feature, metrics, a checklist to answer by
                                                          looking; records the pass a briefed design needs

WHICH DESIGN, WHICH REVISION
  Verify the design in front of the conversation at its head, not the one you remember. The person can put another
  of the conversation's designs in front, edit the source in the app's code pane, pick a feature's geometry again
  or run one of your calls again; each moves the head. The result of every write names the head it made: quote
  that number, and read get_project again when a note says the person changed something.

WHERE TO PUT THE POINT
  measure(at=...) reads what is at the point, so the point must be on the thing:
  * a hole: a point on its wall. For a Ø5.2 hole centred at (30, 0) that is at=[32.6, 0, z_mid], which returns
    circle {diameter_mm: 5.2, hole: true, center: [30, 0, 0]}. A point on the axis is in the air.
  * a flat face: a point on it away from edges; the result's face.type is "plane" and its normal tells you which.
  * the result's feature names the feature that made that face: the fastest check that a pick is what you think.
  Coordinates are the design frame of the head revision. Read the bounding box from the sheet's caption or from
  analyze's bbox before guessing: a Cylinder or Box without align= is centred on the origin, so its top is at +h/2.

WHAT LOOKING CATCHES THAT CHECKS DO NOT
  * A part that is valid and wrong: a hook mirrored to point down, a hole on the wrong face, a lid upside down.
  * A feature that is present and useless: a slot too short for the cable, a boss with no way to reach its screw.
  * A silhouette that reads as a primitive. If a view looks like a box, a puck or an egg, it is not designed yet.
  * A feature missing after a skip. The legend under each view lists the features drawn; count them.
  Say what you saw in one line per view when it matters ("front: both hooks stand up, lips outward").

READING THE PROOF SHEET
  PASS        measured on this revision's solid, inside the tolerance. The only rows you may claim.
  FAIL        measured, outside. The row names the feature to repair and "where": never met, or lost at a later
              feature. Fix it before anything else.
  UNPROVEN    not measured on this revision. An open question; say so.
  evidence    computed (read off the B-rep) or heuristic (for example a thread's presence).
  A sheet can be green while the design is wrong: it proves only what the brief asserted. Requirements that were
  never written as assertions are checked by looking and measuring.

EVIDENCE WORDS (use the word the tool used)
  computed     geometry read off the solid or mesh           "measured on the model"
  heuristic    a rule or a detector                          "likely", with the rule named
  model        a statistical or simple physical model        "modelled", never "will"
  simulated    a slice, an FEA study, a CAM run              "simulated, not made"
  specified    a datasheet or standard, named                "per <source>"
  assumed      yours                                         "assumed"
  measured     only what the person measured and told you    "measured by you"
  Nothing in Form Studio is a physical result unless the person reported it.

THREE CATCHES FROM REAL BUILDS
  * A snap cover asserted as 60 x 40 x 19.1 mm built 33.4 mm tall: one hook was mirrored about the wrong plane and
    pointed down. The build was valid and every geometry check passed. The proof row failed and the front view
    showed it; one edit_design op fixed it (r02: 60 x 40 x 18.9 mm, PASS).
  * A parameter change (hole 5.2 -> 5.0) made the bolt holes miss their expects. The edit is refused and names
    the feature ("measured 0 hole(s) Ø5.2"); with partial=True it is saved with the holes skipped, and changed
    shows {"feature": "holes", "status": "skipped"}. Reading only "head: 2" would report a flange with no holes as
    done.
  * A reamed hole added by a pick left 2.3 mm to its neighbour: "walls at least 3 mm" turned FAIL on that revision,
    while the add_feature call itself reported saved: true.

BEFORE YOU SAY IT
  You want to say            You need
  "done"                     verdict PASS, blocking empty, no skipped or deferred feature unmentioned
  "I changed X"              the new head number, and the diff or the measurement that shows X
  "it is 80 mm wide"         a measure or a check row on this revision, not the parameter's value
  "it fits"                  the mating dimension measured or specified, the clearance stated per side, and the
                             word "modelled" unless the person tried it
  "it will hold"             a strength study's lower safety factor and evidence class, or do not say it
  "it prints fine"           the verify-print skill: checks, a slice read as a simulation
  "it looks good"            pictures you looked at, and for a styled design a critique pass
  When a row is missing, say what is not verified instead of softening the claim.

THE REPLY
  Lead with the result and the revision ("r04: flange with four Ø5.2 holes on a Ø60 circle"). Then the key numbers as
  measured, what is assumed, what failed or was deferred, what the person should check themselves. Short.
