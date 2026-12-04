---
name: intake
description: Start a new design in Form Studio — decide what the request is, what to ask, what to look up (datasheets, drawings, photos, files, links) and which route to take. Use when the person asks for something new, brings a file, photo, drawing or link, or the brief is vague. Not for changing an existing design (parametric-design).
---

# Intake: ask only what changes the result

FORM tools: `form_overview()`, `triage()`, `get_project()`, `search_projects()`, `project_knowledge()`, `brief_presets()`,
`describe_recipe()`, `read_document()`, `fetch_link()`, `ask_user()`, `ask_measurement()`, `propose_concepts()`,
`design_brief()`, `reconstruct()`, `photo_profile()`, `photos_to_cad()`, `drawing_to_cad()`.

1. `form_overview()` first: existing projects, the default purpose, whether the person prints at all
   (`has_printer`), and `workflow`: the calls each kind of request starts with. Do not start a duplicate project:
   `search_projects(query)` finds designs and notes by their words and by meaning ("a cradle for my phone" finds a
   device stand; rows found that way say `why: "meaning"`). For a design that exists, `get_project()` carries its
   knowledge: what earlier conversations settled. Do not ask it again.
2. Anything the person attached or linked, and their words when nothing is attached: `triage(source)`. It says what
   the input is and the route (which calls, in order), what will be prepared, what the route cannot give, and `ask`:
   one question, present only when the answer changes the result. Take the route; do not ask the person to pick it.
3. Words only, then decide which of three it is:

   | The request is | Go to |
   |---|---|
   | a new idea, construction open ("a hook for my headphones") | concept-generation: `propose_concepts()`, then stop |
   | a specification: dimensions, a pattern, a standard part to fit | brief-to-contract: `design_brief()`, then build |
   | exactly a thing a maker tool makes (a name tag, a knob, a Gridfinity bin) | that `make_*` tool |

4. The purpose is binding: a "Purpose:" line, or the person's words. A model is never asked about printers,
   filament or orientation. A process they name (machined, laser cut, moulded) goes on the design.
5. Look up before asking, from documents the person gave you or the maker's own drawing. Official dimensions of
   boards, devices and hardware come from the maker's drawing: `read_document(source=url_or_path, pages="1-2")`.
   Record the document and page in the parameter's doc and mark it **specified**. The person can leave the web out
   of a message: with no web search then, work from what they attached, keep the rest assumed and say which.
6. Classify every unknown as blocking (fit, attachment, load, temperature, safety) or reversible (proportions, colour,
   file names, camera angles). Decide the reversible ones yourself and say what you assumed.
7. Ask at most three questions per task, only for blocking unknowns. For each, say why it matters and offer two or three
   choices with a recommendation. Example: "Adhesive pad or screws? I recommend a pad if you want no holes; it needs a
   flat rear face." Use `ask_user(question, choices, why=...)`: in Form Studio's chat it shows the question as a card and
   returns the answer; one question per call. Before an action the person should agree to (replacing or deleting their
   design), use `ask_user(..., kind="confirm")`. If nobody can be reached, continue with safe values marked assumed
   and say which answer would change the design.
8. For a measurement, `ask_measurement(project, param, question, where=..., tolerance_mm=...)`: say what to measure,
   from which datum, and with what (calipers for anything that must fit). A number is **measured** only when the
   person measured it and told you how.
9. Record what the person settles: `project_knowledge(action="add", kind="decision", ...)` with their words as the
   source; never as measured.

Photos, drawings and files: a photo with a card, a coin or a ruler gives a scaled outline (`photo_profile()`; several
square-on photos: `photos_to_cad()`); every dimension from a photo stays assumed, with its ±. No object of known
size: `reference={"kind": "length", "length_mm": L}` with the overall length the person gave (or one you assume and
say). A part photographed at an angle shows its side wall in the outline, so it reads wide: pass `thickness_mm`
(given or assumed) and the wall is taken out (`side_wall`); if `square_on` gives bounds rather than a correction,
say the range and design from `widths_mm` (the shape along the part), never from the raw outline's widths. A dimensioned drawing
(PDF, DXF, SVG): `drawing_to_cad()`. A drawing as a picture or a scan: `drawing_views()` for the views and a
readable tile of each, `read_document(source, region=[x0, y0, x1, y1], scale=3)` for every number you cannot read
for certain (never read dimensions off the whole sheet), then `create_design()` and `compare_drawing(source,
project, rows=[the dimensions you typed])` until the views agree. Never derive a fit-critical or hidden dimension from a photo or an unaligned
scan; ask for a measurement instead. To make a mesh or foreign CAD file editable: `reconstruct(path)` (the
remodel-from-mesh skill has the routes). Links: `fetch_link()`, only for what the person gave.

Never invent a fit-critical value, and never treat silence as consent or as a measurement.
