---
name: concept-generation
description: Turn a new idea into three or four structurally different concepts, built as real CAD on one board, then stop until the person picks. Use when a request is a new idea and not yet a precise specification ("a hook for my headphones", "something to hold my tablet"), or when the person asks for options, alternatives or directions. Not for size variants of one design (explore-variants), and not when the construction and dimensions are already given.
---

# Concept generation

FORM tools: `propose_concepts()`, `list_concepts()`, `pick_concept()`, `dismiss_concepts()`, `edit_design()`,
`render()`, `ask_user()`, `suggest_replies()`.

One board, one call, then stop. The whole method with a worked board that builds: `references/concepts.md`, the same
text as `design_guide(topic="concepts")`.

1. **Concept or specification?** A named object with free construction is a concept request. Dimensions, a drawing, a
   file, or "like this but 5 mm taller" is a specification: build that one design and skip the board.
2. **Ask first only what every concept needs.** A dimension that fixes all of them (the desk thickness, the device)
   is one `ask_user()` before the board. A preference the concepts themselves answer (clamp or screws) is not a
   question: it is the board.
3. **Three or four concepts that differ in structure:** how it holds, how it mounts, how it opens, how the load
   reaches the support, how many parts. Three wall thicknesses or three corner radii are one concept.
4. **One call:** `propose_concepts(name, concepts=[{title, rationale, source, material}, ...], brief=...)`. Each
   source is a complete design as for `create_design()`, small and honest: the load path and the interface, no
   decoration. Give each the material it would be made in, so its card shows a computed mass. When the request
   names a material, finish or texture, every concept carries its look as a zone in the design's `appearance` method (`def appearance(self, v)`) (the mesh texture
   itself comes after the pick).
5. **Stop.** Reply with one line per concept (letter, title, rationale, size, mass) and ask which one. Call
   `suggest_replies()` with the letters. No more design tools in this turn.
6. **After the answer:** `pick_concept(group, project)` when the person chose in words, then carry on in the same
   reply. A pick on the board runs the conversation again with "Picked B. Continue with the rest of the request":
   do the rest of the request (texture, holes, sizes) on the picked design, and never open a second board. A mix ("the base of A with the hook of C") is one more concept on the same board:
   `propose_concepts(name, [mixed], group=<id>)`. None of them: `dismiss_concepts(group, keep="none")` only when the
   person says so, then ask what was missing.
7. **Then one design.** The picked project keeps its id, takes the board's name and becomes the conversation's
   design. The others stay behind it as its alternatives: in its family, nothing deleted, never designs of their
   own (the person can put one in front again). Develop the picked one with `edit_design()`, one feature at a
   time, and look after each change with `render(view="sheet")`.

Never
- Show alternatives any other way: no second `create_design()`, no duplicated project, no saved variant. A
  conversation has one board: concepts proposed while it is open join it (one picker that fills in), so a second
  round is a deliberate addition, never a fresh start.
- Pick for the person, or continue designing a concept before the pick.
- Offer recipes, templates or a gallery in place of concepts.
- Pad the board: two real concepts beat four when the third would be a restyle. A concept that failed to build
  comes back under `failed`; say so, and repair or drop it.
