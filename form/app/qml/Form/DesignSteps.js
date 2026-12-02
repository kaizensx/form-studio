.pragma library
// The Designing screen's live plan: what the agent is doing, as steps a person reads. Every row comes from something
// that happened (a tool call and its result, a stage the kernel built, what is streaming now); nothing is predicted.

// a tool call, as the step it is
var SAYS = { design_guide: "Reading the design guide", design_examples: "Studying a similar design", design_brief: "Writing the brief",
    plan_design: "Planning the features", create_design: "Writing the design", update_design: "Rewriting the design",
    edit_design: "Editing a feature", add_feature: "Adding a feature", propose_concepts: "Building concepts", render: "Looking at the part",
    read_document: "Reading the drawing", import_reference: "Importing the reference part", mesh_preflight: "Checking the mesh",
    reconstruct: "Rebuilding the mesh as CAD", analyze_reference: "Measuring the reference", analyze_assembly: "Measuring the parts",
    compare_to_reference: "Comparing with the reference", ask_user: "Asking you", ask_measurement: "Asking you to measure",
    create_project: "Starting from a building block", describe_recipe: "Reading a building block", preview_change: "Trying a change",
    commit_change: "Keeping a change", run_pipeline: "Building and checking", get_project: "Checking the design", fetch_link: "Opening a link",
    critique: "Reviewing the design", measure: "Measuring the solid", mass_properties: "Working out the mass",
    strength_study: "Running the strength study", get_strength_study: "Reading the strength study", manufacturability: "Checking it can be made",
    form_overview: "Looking around the studio", triage: "Assessing what you brought", calculate: "Sizing it from the standard",
    standard_part: "Finding a standard part", redefine_feature: "Changing a feature", place_part: "Placing a part",
    compare_reconstructions: "Comparing rebuild routes", Read: "Looking at an attached file", WebSearch: "Searching the web", web_search: "Searching the web" }
var WRITES = { create_design: 1, update_design: 1, edit_design: 1, add_feature: 1, redefine_feature: 1, place_part: 1, reconstruct: 1 }

function bare(name) { return String(name || "").replace(/^mcp__form__/, "") }
function say(name) {
    var n = bare(name)
    if (SAYS[n]) return SAYS[n]
    var t = n.replace(/[_-]+/g, " ").trim()                  // a tool with no sentence yet: its own name, as words
    return t ? t.charAt(0).toUpperCase() + t.slice(1) : "Working"
}
// A failed call's text, as one plain sentence and the hint that came with it.
function why(text) {
    var t = String(text || "").replace(/^Error executing tool [A-Za-z0-9_]+:\s*/, "")
    var i = t.indexOf("\nHint:"), hint = i >= 0 ? t.slice(i + 6).replace(/\s+/g, " ").trim() : ""
    var s = (i >= 0 ? t.slice(0, i) : t).replace(/\s+/g, " ").trim()
    if (s.length > 150) { var cut = s.slice(0, 150), dot = cut.lastIndexOf(". "); s = dot > 60 ? cut.slice(0, dot + 1) : cut.slice(0, cut.lastIndexOf(" ")) + "…" }
    if (hint.length > 120) hint = hint.slice(0, hint.slice(0, 120).lastIndexOf(" ")) + "…"
    return [s, hint]
}

// rows: [{ key, label, st: done | now | wait | failed | idle, why, hint, n }]
//   items, tools  the conversation's events and its tool results (Store.chatItems, Store.chatTools)
//   live, busy, asking  what is streaming (Store.chatLive), whether the reply is running, the open question
//   stages  the stages the kernel has drawn for the build on screen, in order: [{ at, label }];  at  the one arriving now
function rows(items, tools, live, busy, asking, stages, at) {
    var out = [], from = 0, i, writer = -1
    for (i = items.length - 1; i >= 0; i--) if (items[i].t === "user") { from = i + 1; break }
    out.push({ key: "request", label: "Reading your request", st: "done", why: "", hint: "", n: 1 })
    for (i = from; i < items.length; i++) {
        var e = items[i]
        if (e.t !== "tool" || bare(e.name) === "suggest_replies") continue
        var name = bare(e.name), r = tools[e.id], label = say(name), last = out[out.length - 1]
        if (name === "plan_design" && r && r.plan && r.plan.length) label = "Planning " + r.plan.length + (r.plan.length === 1 ? " step" : " steps")
        var st = !r ? (busy ? "now" : "idle") : r.ok ? "done" : "failed", y = st === "failed" ? why(r.text) : ["", ""]
        if (st === "done" && last.st === "done" && last.label === label) { last.n++; continue }      // the same step again: one row
        out.push({ key: String(e.id || i), label: label, st: st, why: y[0], hint: y[1], n: 1 })
        if (WRITES[name]) writer = out.length - 1
    }
    // the stages the kernel built stand under the step that wrote them; that step is done once its first stage is in
    if (stages && stages.length) {
        var built = []
        for (i = 0; i < stages.length; i++)
            built.push({ key: "stage" + stages[i].at, label: "Building " + stages[i].label, st: stages[i].at < at ? "done" : busy ? "now" : "done", why: "", hint: "", n: 1 })
        if (writer >= 0 && out[writer].st === "now") out[writer].st = "done"
        if (writer < 0) {                                    // the call is still being written out by the agent's CLI
            out.push({ key: "writer", label: SAYS.create_design, st: "done", why: "", hint: "", n: 1 }); writer = out.length - 1 }
        out = out.slice(0, writer + 1).concat(built, out.slice(writer + 1))
    }
    if (busy) {
        var running = false
        for (i = 0; i < out.length; i++) if (out[i].st === "now") running = true
        if (asking) {                                        // the question is the step: it waits
            var q = out[out.length - 1]
            if (q.st === "now") { q.label = "Waiting for your answer"; q.st = "wait" }
            else out.push({ key: "ask", label: "Waiting for your answer", st: "wait", why: "", hint: "", n: 1 })
        }
        else if (!running) {
            if (!live && out.length === 1) out[0].st = "now"
            else out.push({ key: "live", label: live && live.kind === "tool" ? say(live.name) : live && live.kind === "text" ? "Writing to you" : "Thinking it through",
                            st: "now", why: "", hint: "", n: 1 })
        }
    }
    return out
}
// the row that is happening now ("" when nothing is)
function current(rs) {
    for (var i = rs.length - 1; i >= 0; i--) if (rs[i].st === "now" || rs[i].st === "wait") return rs[i].label
    return ""
}
