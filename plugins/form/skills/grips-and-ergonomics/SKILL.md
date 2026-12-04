---
name: grips-and-ergonomics
description: Design the parts of a Form Studio design a hand touches — tool handles, pull handles, knobs, finger scoops, thumb rests and grip surfaces — sized from the hand, shaped so they do not turn or slip, and textured in a way that stays editable and can be made. Use when a design is held, pulled, turned, pressed or carried, when the person asks for a grip, handle, knob or "more comfortable", or when choosing between a knurl, ribs and a surface texture for grip. For texture as decoration use texture; for whole organic bodies use surfacing-organic.
---

# Grips and ergonomics

FORM tools: `design_brief()`, `plan_design()`, `create_design()`, `add_feature()`, `edit_design()`, `texture()`,
`ask_measurement()`, `render()`, `render_photo()`, `measure()`, `critique()`.

Size it from the hand, shape it for the force, then add grip as its own feature. Dimensions with their sources,
the helpers and a worked handle: `references/grips.md`, the same text as `design_guide(topic="grips")`.

1. **Name the grip:** power (the whole hand closes round it: a tool handle), pull (fingers hook under: a drawer or
   carry handle), turn (a knob), pinch (a tab, a thumbscrew), press (a button, a pad). Each has its own size.
2. **Start from the hand, and say whose.** Form Studio carries the ANSUR II mean hand (length 194 mm, breadth
   90 mm) and the 31 to 38 mm range for a power grip. Those are specified; every other ergonomic number is assumed
   until the person confirms it or measures their own hand with `ask_measurement()`.
3. **Shape before texture.** An oval section stops a handle turning in the hand, a swell at the palm locates it,
   a guard or flare stops it sliding. `craft.grip`, `craft.grip_sections` and `craft.handle` build these; a handle
   or grip is an organic form for the staged gate, so `design_brief()` and `plan_design()` come first.
4. **Then grip, as its own last feature, chosen by what it does:** a B-rep knurl or ribs where the hand applies
   torque or force (it is in the STEP and stays a parameter); a mesh texture where it is only felt, with
   `texture(project, kind=, depth=, scale=, features=[...])` (one feature, removable, the STEP stays smooth).
   A knob for a shaft: design it yourself; `references/grips.md` gives the turn-grip sizes and the D-shaft fit.
5. **Keep it away from interfaces.** Sockets, bores and mating faces get `role="interface"` and stay smooth and
   exact; texture goes on named grip features only.
6. **Round what the hand meets:** no edge under about 1 mm radius where a palm or finger presses, and no knurl
   sharp enough to cut. Look at it in `render_photo()` close-ups; the sheet is too coarse for texture.
7. **Check the numbers that matter with `measure()`** (largest and smallest diameter, clearance under a pull
   handle), and say that comfort is judged by a hand, not by a check: ask for a printed or mocked-up try.

Never claim a grip is ergonomic or comfortable as a result. Say what it was sized from.
