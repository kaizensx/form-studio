"""Design intelligence: the design's intent, the rules it implies, a critique that proposes edits, and repairs.

  graph    the intent graph of a source: each parameter's role (wall, height, rib, clearance, hole...), axis, the
           features that read it, frozen or free, and the ratios between them (static, no kernel)
  rules    design rules from the brief, purpose, process and material, each with a published source, guidance for
           the agent before it writes code, a check on the parameters and a fix as edit_design ops
  score    the self-critique: manufacturability, strength proxies, aesthetics, editability (ergonomics is not scored:
           no sourced table), ranked fixes, the safe ones combined into one set of values
  edits    intent-aware edits: "a little taller", "stronger", "lighter" to set_param ops that keep the ratios and
           never move a fit
  repair   a failing feature: its diagnosis (form/build_diag.py) to known rewrites tried in order
  family   a design table: rows of values, each checked against the design's constraints and the rules
  explain  what the design is, in words, from its graph, features and rules
  api      the same for a project in a Studio (MCP tools and the CLI call these)
  local    an in-process build for the benchmark and the tests (imports the kernel; nothing else imports it)

Everything except local and score's kernel op is importable without OCCT.
"""
