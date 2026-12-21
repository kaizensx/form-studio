import QtQuick
import QtCore
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Shapes as QS
import FormNative
import "F.js" as F

// The conversation. In a workspace it is one bar under the part (`bar`): a status line, numbered suggestions, the
// prompt. It opens upward into a glass transcript sheet with everything a conversation has (cards, revisions,
// Compare, attachments, concepts, questions), and folds back to the bar while a build plays, so the part and its cue
// have the room. On Home it is a glass column. Conversations are saved and switchable; each message runs the agent you chose (an agent app such
// as Claude Code or Codex, a model provider's API, or a local model) with Form Studio's tools. The same column shows
// what any other agent does to your designs.
Rectangle {
    id: talk
    objectName: "talk"
    readonly property var attachFilters: pick.nameFilters     // what the attach dialog offers (tests/journeys/open_conv.py)
    color: "transparent"
    property bool bar: false                 // one bar under the part that opens upward (a workspace); false: a column (Home)
    property bool docked: false              // the column of a workspace (Main.qml): it folds to the bar under the part
    property real veil: 1                    // 0..1: its words, while the pane travels between the bar and the column (Main.qml)
    property bool onScreen: true             // false while it is parked beside the window (Home with no conversation open): nothing in it ticks
    property real roomAbove: 600             // how tall something that opens upward from the bar may be (Main.qml)
    // a build is playing: the bar is slim and the transcript waits, so the cue has the room
    readonly property bool cueing: bar && (!!Store.building || Store.revealing.length > 0)
    // the bar opens upward into a drawer only where there is no column for the conversation (while a design is being
    // made); in a workspace it opens into the column instead, and upward only for the list of conversations
    property bool drawer: true
    readonly property bool expanded: !bar || (((drawer && Store.talkOpen && !empty) || list.opened) && !cueing)
    // the bar takes as little of the stage as it can (the stage is the hero): while nothing is being written it is one
    // line, 52 px. The suggestions, the agent and model and the hints come when the prompt is taken up.
    readonly property bool typing: ta.activeFocus || ta.text !== "" || Store.chatAttach.length > 0 || Store.chatLinks.length > 0
    // (the column's composer keeps the same rule: one line while idle; the agent and model row and the hint come with
    // the focus, and stay while the agent works or asks, so what it is doing is said)
    readonly property bool slim: (bar && !expanded && (!empty || cueing || !typing))          // just the prompt, on one line
                                 || (docked && !bar && !typing && !Store.chatBusy && !Store.chatAsking)
    readonly property bool suggOn: bar && empty && !cueing && typing && Store.chat.available && !!Store.project && forProject.length > 0
    // the status line says what the agent is doing, or that none is connected; "Ask about this design" is what the
    // empty prompt already says, so with nothing going on there is no line over the bar
    readonly property bool leadOn: !(empty && !Store.chatBusy && !Store.chatAsking && Store.chat.available)
    readonly property int leadH: bar && !cueing && leadOn ? 32 : 0      // while a build plays the cue says what is happening
    readonly property real barHeight: leadH + foot.height                          // folded
    // how tall the folded bar is once no build plays (while one plays it is one line): the camera frames a part
    // mid-build over this, so nothing moves when the build is in
    readonly property real restHeight: (empty && Store.chat.available ? 0 : 32) + 64
    readonly property real popRoom: bar ? roomAbove : height
    // what the open transcript wants above the prompt: its header, the strips under it, and what was said
    readonly property real bodyWant: head.height + 8 + (rsteps.visible ? rsteps.height : 0) + feed.fullHeight + 6
    function pickSuggestion(m) { if (m.sheet) Store.openSheet(m.sheet); else if (m.review) Store.askReview(); else Store.send(m.prompt) }
    function toggle() { if (empty) { ta.forceActiveFocus(); return } Store.toggleTalk() }
    onXChanged: pane.place(); onYChanged: pane.place()
    // the folded project rail stands in this glass at its left (Main.qml, owner-fix-1): the glass reaches out to it
    property real glassLeft: 0
    Behavior on glassLeft { enabled: !Theme.reduced; NumberAnimation { duration: Theme.move(220); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
    // A wheel turned over the conversation stays in it: what scrolls in it scrolls, and nothing reaches the 3D view
    // underneath (a list at its end, the header, the prompt). It used to zoom the part (owner feedback 12-05).
    MouseArea { objectName: "talkWheelStop"; z: -2; anchors.fill: parent; acceptedButtons: Qt.NoButton; onWheel: function (w) { w.accepted = true } }
    Glass { id: pane; source: Store.backdrop; z: -1; y: talk.leadH; x: -talk.glassLeft; width: parent.width + talk.glassLeft; height: parent.height - talk.leadH; radius: talk.bar ? 26 : Theme.rPane }
    readonly property bool empty: Store.chatItems.length === 0 && !Store.chatBusy
    property var openGroups: ({})             // step group key → unfolded
    // suggestions for the open design, from its real state
    readonly property var forProject: {
        var d = Store.data, out = []
        if (!d || !Store.project) return out
        var roll = d.checks ? d.checks.rollup : null, rev = F.pad(Store.project.head)
        if (roll && roll.FAIL) out.push({ label: "Fix what fails in " + rev, prompt: "The checks on " + rev + " of this design report " + roll.FAIL + " failure(s). Read them with Form Studio's tools, explain each in one line, and preview the smallest change that fixes them. Do not commit until I say so." })
        else if (roll && roll.WARN) out.push({ label: "Explain the " + F.plural(roll.WARN, "warning") + " on " + rev, prompt: "Explain the warnings on " + rev + " of this design: what each one means for " + (!Store.printUi ? "the part" : "the print or the fit") + ", and which I can safely acknowledge." })
        var model = !Store.printUi
        out.push({ label: "Review " + rev + (model ? ": design and engineering" : ": design, engineering, print"), review: true })
        out.push({ label: "Make it lighter without failing a check", sheet: "lighter" })
        if (model) out.push({ label: "Which dimensions are still assumed?", prompt: "Which numbers in this design are assumed rather than measured or specified? Tell me which matter most and how to confirm each." })
        else out.push({ label: "What should I measure before printing?", prompt: "Which numbers in this design are assumed rather than measured, and which of them matter for the fit? Tell me exactly what to measure and with what." })
        if (d.fit && d.fit.yield < 0.95) out.push({ label: "Improve the modelled fit yield", prompt: "The modelled fit yield is " + Math.round(d.fit.yield * 100) + "%. What drives it, and what change would raise it? It is a model, so say what a test print should confirm." })
        return out.slice(0, 4)
    }
    Component.onCompleted: { sync(); try { Store.savedPrompts = JSON.parse(kept.prompts) } catch (e) { Store.savedPrompts = [] } }
    // the messages saved as commands outlive the session
    Settings { id: kept; category: "talk"; property string prompts: "[]" }
    Connections { target: Store; function onSavedPromptsChanged() { kept.prompts = JSON.stringify(Store.savedPrompts) } }
    // the step the agent is on in this turn: every tool call since your message
    readonly property int stepNow: { var n = 0, it = Store.chatItems; for (var i = it.length - 1; i >= 0 && it[i].t !== "user"; i--) if (it[i].t === "tool") n++; return n }
    // Chat.progress (form/chat.py): what the message waits on now. The live block reads it before the stream's own
    // phase: a tool that runs for minutes says which feature it builds, or that it exports, proves or waits for a
    // kernel worker or for the network.
    function waitSay() {
        var P = Store.chatProgress, w = P ? P.waiting : null
        if (!w || w.kind === "model" || w.kind === "person") return ""
        if (w.kind === "network") return "Waiting for the network" + (w.next_s !== undefined && w.next_s > 0 ? " · next try in " + w.next_s + " s" : " · trying again")
        return w.text + (w.of && w.i !== undefined ? " (" + (w.i + 1) + " of " + w.of + ")" : "")
    }
    function waitTime() {
        var P = Store.chatProgress, w = P ? P.waiting : null, t = P ? P.tool : null
        var parts = []
        if (t && t.name) parts.push(t.name + " " + talk.secs(t.s))
        if (w && w.s !== undefined && w.kind !== "model" && w.kind !== "person" && w.kind !== "tool" && w.kind !== "network")
            parts.push(w.limit ? talk.secs(w.s) + " of up to " + talk.secs(w.limit) : talk.secs(w.s))
        if (P && P.plan && P.plan.of) parts.push("plan " + P.plan.n + "/" + P.plan.of)
        return parts.join(" · ")
    }
    // the calls that finished last, with their times: "get_project 0.4 s · edit_design 3 min 32 s"
    function recentSay() {
        var P = Store.chatProgress, r = P && P.recent ? P.recent : []
        return r.slice(-3).map(function (x) { return x.name + " " + talk.took(x.s) + (x.ok ? "" : " ✕") }).join(" · ")
    }
    // how long the agent has sent nothing, and how long Form Studio waits before it stops it as stuck
    // (form/chat.py progress "quiet"): "quiet 3 min 10 s of up to 20 min"; "" while it shows life
    function quietSay() {
        var P = Store.chatProgress, q = P ? P.quiet : null
        if (!q || q.s === undefined) return ""
        return "quiet " + talk.secs(q.s) + (q.limit ? " of up to " + talk.secs(q.limit) : "")
    }
    function liveDetail() {
        var L = Store.chatLive, b = Store.building, q = talk.quietSay()
        if (talk.waitTime()) return talk.waitTime() + (q ? " · " + q : "")
        if (q) return q
        if (b && b.of) return (b.index !== undefined ? b.index + 1 : b.at) + " of " + b.of
        if (L && L.kind === "tool") return L.name + " · step " + (talk.stepNow + 1)
        if (L && (L.kind === "thinking" || L.kind === "text") && L.chars) return (L.chars / 1000).toFixed(1) + " kB"
        return talk.stepNow ? F.plural(talk.stepNow, "step") : ""
    }

    function liveText() {
        var L = Store.chatLive, who = Store.chatAgentLabel
        if (Store.chatAsking) return who + " is waiting for your answer"
        if (talk.waitSay()) return talk.waitSay()
        if (!L) return who + (talk.quietSay() ? " is still thinking…" : " is thinking…")
        if (Store.building && Store.building.label) return "Building " + Store.building.label
        if (L.kind === "tool") return F.toolSay(L.name)
        if (L.kind === "text") return "Writing…"
        if (L.kind === "thinking") return "Thinking…" + (L.chars ? " " + (L.chars / 1000).toFixed(1) + " kB" : "")
        return "Working…"
    }
    // how tall a block is likely to be before it has been laid out (FeedView keeps the measured height from then on)
    function guess(row) {
        var m
        try { m = JSON.parse(row.j) } catch (e) { return 80 }
        var w = Math.max(160, feed.width - 32)
        function lines(t, px) {
            var n = 0, parts = String(t || "").split("\n")
            for (var i = 0; i < parts.length; i++) n += Math.max(1, Math.ceil(parts[i].length * px / w))
            return n }
        switch (m.t) {
        case "user": return 18 + lines(m.text, 8.4) * 19 + (m.attachments && m.attachments.length ? 96 : 0)
        case "text": return lines(m.text, 9.2) * 21 + (String(m.text).split("\n\n").length - 1) * 9 + (m.who ? 24 : 0)
        case "steps": return 26 + Math.min(m.steps.length, 3) * 48 + (m.who ? 24 : 0)
        case "end": return m.change ? 96 : 20
        case "plan": return 54 + m.steps.length * 24
        case "sources": return 44
        case "suggest": return 34
        case "concepts": return 260
        case "ask": return 140
        case "resumed": return 26
        case "wait": return 30
        }
        return 56
    }
    function showList() { list.open() }
    function showModels() { mchip.open() }
    function money(v) { return v == null ? "" : v < 0.01 ? "under $0.01" : "$" + v.toFixed(2) }
    function tokens(u) {
        if (!u) return ""
        var n = (u.input_tokens || 0) + (u.output_tokens || 0)
        if (!n) return ""
        return (n >= 1000 ? (n / 1000).toFixed(n >= 100000 ? 0 : 1) + "k" : String(n)) + " tokens"
    }
    function costText(m) {
        if (m.cost != null) return " · " + talk.money(m.cost)
        if (m.stopped) return ""
        var t = talk.tokens(m.usage)
        return t ? " · " + t : " · cost not reported"
    }
    // the plan's usage for the ring by the send button, from the newest reply: the windows its agent reported
    // (form/agents/limits.py: Claude Code, Codex), or, for any agent, a usage limit it hit in that reply
    readonly property var planLimits: {
        var items = Store.chatItems
        for (var i = items.length - 1; i >= 0; i--) {
            var e = items[i]
            if (e.t === "error" && e.kind === "usage_limit") return { reached: Store.usageLimit(e).again }
            if (e.t !== "end") continue
            if (e.limits) return e.limits
            for (var j = i - 1; j >= 0 && items[j].t !== "user"; j--)
                if (items[j].t === "error" && items[j].kind === "usage_limit") return { reached: Store.usageLimit(items[j]).again }
            return null
        }
        return null
    }
    // the fullest window: the one that stops the agent first
    readonly property real planUsed: {
        if (!planLimits) return 0
        if (planLimits.reached !== undefined) return 1
        var m = 0; for (var k in planLimits) m = Math.max(m, planLimits[k].used || 0); return m
    }
    // "Plan usage\n49% of 5 h, resets 14:30\n88% of week, resets Fri 09:00", or the limit that was hit
    function limitsText(l) {
        if (!l) return ""
        if (l.reached !== undefined) return "Usage limit reached\nIt can work again " + (l.reached || "once the limit resets")
        var names = { five_hour: "5 h", seven_day: "week" }, out = []
        for (var k in l) {
            var r = l[k].resets_at ? new Date(l[k].resets_at * 1000) : null
            var when = !r ? "" : ", resets " + Qt.formatDateTime(r, r.toDateString() === new Date().toDateString() ? "HH:mm" : "ddd HH:mm")
            out.push(Math.round(l[k].used * 100) + "% of " + (names[k] || k.replace(/_/g, " ")) + when)
        }
        return out.length ? "Plan usage\n" + out.join("\n") : ""
    }
    Connections { target: Store; function onModelPickWanted() { Qt.callLater(function () { mchip.open() }) } }
    function tryAnother() { Store.retryAfterPick = true; Qt.callLater(function () { mchip.open() }) }   // after the click ends: the menu may open under the pointer
    function secs(s) { return s == null ? "" : s < 90 ? Math.round(s) + " s" : Math.floor(s / 60) + " min " + Math.round(s % 60) + " s" }
    // a step's time: tenths under ten seconds (a quick read is not "0 s")
    function took(s) { return s == null ? "" : s < 10 ? Number(s).toFixed(1) + " s" : talk.secs(s) }

    // ── the feed as blocks: messages, folded step groups, footers ──
    ListModel { id: blocks }
    function build() {
        var out = [], items = Store.chatItems, group = null, model = "", agent = "", answers = ({})
        // what this turn's reply rests on: the tool calls whose results say how they are known (form/cite.py), in the
        // order they were made; `said` are the turn's reply blocks, which get the indices once the turn has ended
        var srcs = [], said = [], plan = null, lead = null, groups = ({}), live = null, again = ({})
        // calls the person ran again (retry_of): the call they repeat no longer offers Retry
        for (var r0 = 0; r0 < items.length; r0++) if (items[r0].t === "tool" && items[r0].retry_of) again[items[r0].retry_of] = true
        // the step of the newest plan a call serves, as the engine's stream says it (form/chat.py): under way while
        // its call runs, then done or failed by its result; features a partial build left out are steps that failed
        function mark(ev, got) {
            if (!live) return
            var st = got && got.step ? got.step : ev.step
            if (st && st.n) live.states[st.n] = { status: got ? (got.step ? got.step.status : (got.ok ? "done" : "failed")) : (Store.chatBusy || ev.retry_of ? "active" : "pending"),
                                                  why: got && !got.ok && got.text ? String(got.text).replace(/^Error executing tool [A-Za-z0-9_]+:\s*/, "").split("\n")[0] : "" }
            var pm = got && got.plan_marks ? got.plan_marks : []
            for (var m = 0; m < pm.length; m++) live.states[pm[m].n] = { status: pm[m].status, why: pm[m].why || "" }
        }
        // the agent's tag stands over the first thing it says or does in a turn (TalkWho.qml)
        function put(b) { if (lead) { b.who = lead; lead = null } out.push(b); return b }
        function closeTurn(ended, more) {
            more = more || []          // given but not opened, opened earlier, model knowledge: rows without a number
            if (ended && (srcs.length || more.length)) {
                var cites = srcs.map(function (x) { return [x.n, x.figures] })
                said.forEach(function (b) { b.cites = cites })
                out.push({ t: "sources", k: "src" + out.length, count: srcs.length,
                           list: srcs.map(function (x) { return { n: x.n, title: x.title, how: x.how } }).concat(more.map(function (x) { return { n: 0, title: x.title, how: x.how } })) })
            }
            srcs = []; said = []; plan = null
        }
        for (var a = 0; a < items.length; a++) if (items[a].t === "answer") answers[items[a].id] = items[a]
        // the features the build on screen has finished: the stages before the one drawn now, as the Designing screen
        // ticks them (Store.building, Store.stageLog). A step of the live plan whose feature is finished is done before
        // the call that builds it has returned
        var builtNow = {}
        for (var bl = 0; Store.building && bl < Store.stageLog.length; bl++)
            if (Store.stageLog[bl].draft === Store.building.draft && Store.stageLog[bl].feature && Store.stageLog[bl].at < Store.building.at) builtNow[Store.stageLog[bl].feature] = true
        for (var i = 0; i < items.length; i++) {
            var ev = items[i]
            if (ev.t === "tool" && ev.name === "suggest_replies") continue      // shown as the follow-up chips, not as a step
            if (ev.t === "tool") {
                if (!group) group = put({ t: "steps", k: "s" + i, steps: [] })
                group.steps.push({ id: ev.id, tool: ev.name, input: ev.input, ts: ev.ts || 0, retry: !!ev.retry && !again[ev.id], again: !!ev.retry_of })
                var got = Store.chatTools[ev.id]
                mark(ev, got)
                if (got && got.source && !srcs.some(function (x) { return x.title === got.source.title && x.how === got.source.how }))
                    srcs.push({ n: srcs.length + 1, title: got.source.title, how: got.source.how, figures: got.source.figures || [] })
                // its plan (plan_design), as a card: an approval the agent asks for next is answered on it
                if (ev.name === "plan_design" && got && got.plan && got.plan.length) { group = null; plan = live = put({ t: "plan", k: "p" + i, steps: got.plan, ids: (got.plan_steps || []).map(function (r) { return r.id || "" }), q: null, states: ({}) }) }
                // the concepts it proposed, right here in the conversation: what they look like, and a pick
                var res = ev.name === "propose_concepts" ? Store.chatTools[ev.id] : null
                // (one card per group, where it was first proposed: concepts the agent adds in a later call join the
                // same group, and a second card would show the same concepts again)
                if (res && res.concepts && res.concepts.group && !groups[res.concepts.group]) {
                    groups[res.concepts.group] = true
                    group = null; put({ t: "concepts", k: "cg" + res.concepts.group, group: res.concepts.group }) }
                continue
            }
            if (ev.t === "start") {
                model = Store.modelName(ev); agent = ev.agent || ""
                var ai = Store.agentInfo(agent)
                lead = { label: ai ? ai.label : (agent || "Agent"), model: model, live: false }
                // effort raised for a hard task (form/agents/effort.py): said in the conversation, Settings turns it off
                if (ev.effort_why) { group = null; out.push({ t: "act", k: "f" + i, by: "Form Studio", text: ev.effort_why }) }
                continue
            }
            if (ev.t === "answer") continue
            group = null
            if (ev.t === "ask") {
                var q = { id: ev.id, question: ev.question, choices: ev.choices || [], multi: !!ev.multi, free: ev.free !== false,
                          why: ev.why || "", kind: ev.kind || "question", answer: answers[ev.id] || null,
                          open: !!Store.chatAsking && Store.chatAsking.id === ev.id && !answers[ev.id] }
                if (q.kind === "measure")                // a guided measurement: where, the picture, the unit and tolerance
                    ["project", "param", "unit", "tolerance_mm", "where", "diagram", "image_url", "mark", "current"].forEach(function (f) { q[f] = ev[f] === undefined ? null : ev[f] })
                if (plan && !plan.q && q.kind === "confirm") { plan.q = q; continue }
                put({ t: "ask", k: "q" + i, q: q })
                continue
            }
            if (ev.t === "suggest") { out.push({ t: "suggest", k: "g" + i, options: ev.options || [] }); continue }
            if (ev.t === "user" && ev.resume) {
                // Retry or the end of a network wait continued the request: a marker, never the brief again
                closeTurn(false); lead = null
                out.push({ t: "resumed", k: "r" + i, step: ev.resume.step || "", head: ev.resume.head || 0, auto: !!ev.resume.auto,
                           why: ev.resume.why || "", again: !!ev.resume.again, waited: ev.resume.waited_s || 0 })
            }
            else if (ev.t === "wait") out.push({ t: "wait", k: "w" + i, text: ev.text || "Waiting for the network… resumes on its own", detail: ev.detail || "" })
            else if (ev.t === "user") { closeTurn(false); lead = null; out.push({ t: "user", k: "u" + i, text: ev.text, attachments: ev.attachments || [], local: !!ev.local, n: ev.n === undefined ? -1 : ev.n }) }
            else if (ev.t === "text" && ev.stub) continue      // a line about the reply buttons only (form/reply.py): never the reply
            else if (ev.t === "text") { var tb = { t: "text", k: "t" + i, text: ev.text, n: ev.n === undefined ? -1 : ev.n, cites: [] }; said.push(tb); put(tb) }
            else if (ev.t === "act" && ev.change && String(ev.by).toLowerCase() === "you") {
                // changes made by hand since the last reply: one note that names them, and the newest revision's card
                var hn = out.length && out[out.length - 1].t === "hand" ? out[out.length - 1] : null
                if (!hn) { hn = { t: "hand", k: "h" + i, edits: [], change: null }; out.push(hn) }
                hn.edits.push({ text: ev.text, to: ev.change.to })
                if (ev.change.from !== ev.change.to) hn.change = ev.change       // a card only for a revision that was made
            }
            else if (ev.t === "act") out.push({ t: "act", k: "a" + i, by: ev.by, text: ev.text, change: ev.change || null })
            else if (ev.t === "end") closeTurn(true, ev.cite_rows), out.push({ t: "end", k: "e" + i, cost: ev.cost_usd, steps: ev.steps, seconds: ev.seconds, stopped: !!ev.stopped,
                                                model: Store.modelName(ev) || model, agent: ev.agent || agent, change: ev.change || null,
                                                usage: ev.usage || null })
            else if (ev.t === "error") put({ t: "error", k: "x" + i, text: ev.text, hint: ev.hint || "", agent: ev.agent || agent, kind: ev.kind || "", remedy: ev.remedy || null })
        }
        // follow-ups: only the newest, only until you write again, and shown under the reply's footer
        var sg = -1
        for (var g = 0; g < out.length; g++) if (out[g].t === "suggest") sg = g
        var keep = sg >= 0 && !Store.chatBusy && !out.slice(sg).some(function (b) { return b.t === "user" || b.t === "error" })
        var tip = keep ? out[sg] : null
        out = out.filter(function (b) { return b.t !== "suggest" })
        if (tip && tip.options.length) out.push(tip)
        // a network wait that is over (resumed, or ended in its error card) says so instead of waiting
        for (var wi = 0; wi < out.length; wi++) if (out[wi].t === "wait") out[wi].over = wi < out.length - 1 || !Store.chatBusy
        if (out.length) {
            var last = out[out.length - 1]
            if (last.t === "suggest" && out.length > 1) last = out[out.length - 2]
            if (last.t === "steps") last.running = Store.chatBusy
            if (last.t === "end" || last.t === "error") last.last = !Store.chatBusy
            // the newest turn: its tag breathes while it is written; once it has stopped, a failed step can be tried again
            var turn = out.length - 1
            while (turn > 0 && out[turn].t !== "user") turn--
            for (var w = out.length - 1; w >= turn; w--) {
                if (out[w].who) { out[w].who.live = Store.chatBusy; break }
            }
        }
        if (live && live.ids) for (var pi = 0; pi < live.ids.length; pi++) {
            var was = live.states[pi + 1]
            if (live.ids[pi] && builtNow[live.ids[pi]] && !(was && (was.status === "done" || was.status === "failed")))
                live.states[pi + 1] = { status: "done", why: "" }
        }
        return out
    }
    // A block that arrives while you watch (a reply, a step, your message) fades in where it lands. A saved
    // conversation that opens arrives all at once and is drawn as it is: nothing fades, so nothing can be left
    // half-drawn when the feed jumps to its end (a ListView add transition stopped by that jump left whole
    // messages at opacity 0: an empty column with only the last footer).
    readonly property int arrivals: 3            // at most this many new blocks at once count as arriving live
    function sync() {
        var b = build(), live = b.length - blocks.count <= talk.arrivals && blocks.count > 0, now = Date.now()
        for (var i = 0; i < b.length; i++) {
            var j = JSON.stringify(b[i])
            if (i < blocks.count) { if (blocks.get(i).j !== j) blocks.set(i, { k: b[i].k, j: j }) }
            else blocks.append({ k: b[i].k, j: j, born: live && !(b[i].t === "text" && talk.wrote > 0) ? now : 0 })
            // what a revision changed, asked for before its card is scrolled to: the card is made at its full height
            var c = b[i].change
            if (c && c.from != null) {
                var ck = c.project + ":" + c.from + ":" + c.to
                if (!talk._asked[ck]) { talk._asked[ck] = true; Store.revDiff(c.project, c.from, c.to).then(function () {}, function () {}) }
            }
        }
        while (blocks.count > b.length) blocks.remove(blocks.count - 1)
        talk.wrote = 0
        talk.turnBare = Store.chatBusy && (b.length === 0 || b[b.length - 1].t === "user")
    }
    property bool turnBare: false            // the agent has been asked and nothing of its turn is in the feed yet: its tag stands over the live line
    property int wrote: 0                    // characters of the reply the live line has shown: they land as a block without fading in again
    property var _asked: ({})
    Connections { target: Store
        function onChatItemsChanged() { talk.sync() }
        function onChatToolsChanged() { talk.sync() }
        // a message sent (the agent starts) brings the transcript to its end: the reply is followed as it is written,
        // wherever the reader had scrolled to
        function onChatBusyChanged() { talk.sync(); if (Store.chatBusy && feed.visible) feed.latest() }
        function onChatAskingChanged() { talk.sync() }
        function onStageLogChanged() { if (Store.building) talk.sync() }       // a feature built: the plan ticks
        function onBuildingChanged() { talk.sync() }
        function onConvIdChanged() { talk.openGroups = ({}); feed.stick = true }
        function onChatFocusChanged() { ta.forceActiveFocus() }
        function onChatRecallChanged() { if (Store.chatRecall) { ta.text = Store.chatRecall; ta.cursorPosition = ta.text.length } } }

    FileDialog { id: pick; title: "Attach files"; fileMode: FileDialog.OpenFiles
        nameFilters: Bridge.fileFilters("attach")      // one table of formats for every way in (form/formats.py)
        onAccepted: Store.attachFiles(selectedFiles) }

    readonly property int branchCount: Store.convBranches.length
    readonly property int branchAt: { for (var i = 0; i < Store.convBranches.length; i++) if (Store.convBranches[i].id === Store.convId) return i; return -1 }
    // ── header: the conversation switcher ──
    Item {
        id: head; width: parent.width; height: 40; z: 3; y: talk.leadH + (talk.bar ? 4 : 0)
        opacity: (talk.expanded ? 1 : 0) * talk.veil; visible: opacity > 0.01; enabled: talk.expanded
        Behavior on opacity { enabled: talk.veil === 1; NumberAnimation { duration: talk.expanded ? Theme.base : Theme.exit } }
        Item { id: sw; objectName: "convSwitch"; x: 8; width: parent.width - 16 - tools.width; height: 28; anchors.verticalCenter: parent.verticalCenter
            Rectangle { anchors.fill: parent; radius: Theme.rSm; color: swm.pressed ? Theme.washPress : swm.containsMouse || list.opened ? Theme.washHover : "transparent"; Behavior on color { Tint {} } }
            Rectangle { id: sdot; x: 8; width: 7; height: 7; radius: 3.5; anchors.verticalCenter: parent.verticalCenter
                color: Store.chatAsking ? Theme.amber : Store.chatBusy ? Theme.datum : Store.chatReady ? Theme.pass : Theme.ink4
                SequentialAnimation on opacity { running: Store.chatBusy; loops: Animation.Infinite; alwaysRunToEnd: true
                    NumberAnimation { to: 0.3; duration: 600 } NumberAnimation { to: 1; duration: 600 } } }
            Txt { id: ttl; x: 23; anchors.verticalCenter: parent.verticalCenter; font.weight: Theme.wSemi; wrapMode: Text.NoWrap; elide: Text.ElideRight
                width: Math.min(implicitWidth, parent.width - 23 - 22); text: Store.convTitle() }
            Icon { anchors.left: ttl.right; anchors.leftMargin: 4; name: "chevron_down"; size: 13; color: Theme.ink3; anchors.verticalCenter: parent.verticalCenter }
            MouseArea { id: swm; anchors.fill: parent; hoverEnabled: true; onClicked: list.opened ? list.close() : list.open() }
            Tip { show: swm.containsMouse && !list.opened; text: "Conversations" } }
        Row { id: tools; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; spacing: 0
            // a conversation with more than one design: which is in front, and the others (DesignSwitch.qml)
            Item { visible: headSwitch.on; width: headSwitch.width + 6; height: 28; anchors.verticalCenter: parent.verticalCenter
                DesignSwitch { id: headSwitch; objectName: "designSwitchHead"; anchors.verticalCenter: parent.verticalCenter } }
            // a conversation with branches: which one this is, and the others
            Btn { id: branchBtn; objectName: "branchSwitch"; small: true; kind: "quiet"; icon: "git_branch"; visible: talk.branchCount > 1
                text: talk.branchAt >= 0 ? "Branch " + (talk.branchAt + 1) + " of " + talk.branchCount : F.plural(talk.branchCount, "branch")
                tip: "Branches of this conversation"; active: branchMenu.opened
                anchors.verticalCenter: parent.verticalCenter; onClicked: branchMenu.opened ? branchMenu.close() : branchMenu.open()
                PopMenu { id: branchMenu; objectName: "branchMenu"; y: branchBtn.height + 6; x: branchBtn.width - width; width: 300
                    model: Store.convBranches.map(function (b, i) {
                        return { icon: i === 0 ? "message_square" : "git_branch", checked: b.id === Store.convId,
                                 text: (i === 0 ? "Original" : "Branch " + (i + 1)) + (b.fork_reason ? " · " + b.fork_reason : "") + " · " + F.ago(b.updated),
                                 run: function () { if (b.id !== Store.convId) Store.openConv(b.id) } } }) } }
            Btn { objectName: "talkNewChat"; kind: "quiet"; icon: "message_square_plus"; tip: "New conversation"; keys: "Ctrl+Shift+O"
                visible: !talk.empty || Store.convId !== ""; onClicked: Store.newChat() }
            Btn { objectName: "talkFold"; kind: "quiet"; icon: "panel_left_close"; tip: Store.talkWide ? "Hide the conversation" : "Fold the conversation to the bar"; keys: "Ctrl+J"
                visible: talk.docked; onClicked: Store.talkOpen = false } }
        Rectangle { anchors.bottom: parent.bottom; x: 14; width: parent.width - 28; height: 1; color: Theme.rule }
        Pop {
            id: list; x: 8; y: head.height + 2; width: Math.max(talk.width - 17, 320); padding: 6; origin: Popup.TopLeft
            height: Math.min(cl.implicitHeight + 12, Math.max(200, talk.height - 90))
            onOpened: { Store.loadConvs(); cl.reset() }
            Flickable { anchors.fill: parent; clip: true; contentHeight: cl.implicitHeight; boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { width: 6 }
                ConversationList { id: cl; width: parent.width; onChosen: list.close() } }
        }
    }

    // ── Replace a broken part: where the agent is in the four steps (Store.replaceProgress) ──
    Rectangle { id: rsteps; visible: Store.replaceActive && !talk.empty && talk.expanded; z: 2
        anchors.top: head.bottom; width: parent.width - 1; height: visible ? 62 : 0; color: "transparent"
        ReplaceSteps { x: 14; y: 9; width: parent.width - 28; done: Store.replaceProgress.done; active: Store.replaceProgress.active }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.rule } }

    // ── nothing open yet: what you can ask ──
    Column {
        id: intro
        visible: talk.empty && !talk.bar
        x: 16; width: parent.width - 2 * x; spacing: 10
        anchors.top: head.bottom; anchors.topMargin: 24
        Txt { kind: "h3"; width: parent.width; lineHeight: 1.08; font.weight: Theme.wSemi
            text: Store.project ? "Ask about this design,\nor describe a change." : "Describe a change,\nor a new part." }
        Txt { tone: 2; width: parent.width; lineHeight: 1.4
            text: "The agent works on the design with Form Studio's tools. Changes arrive as a draft or a new revision you can compare and undo." }
        // no working agent: connect one right here (form/connect.py), not in Settings
        ConnectCard { visible: !Store.chatReady && !!Store.studio; width: parent.width; compact: true
            onUseFromApp: Store.openSettings("chat", "group:apps") }
        Txt { visible: !Store.chatReady && !!Store.studio; kind: "fine"; tone: 3; width: parent.width; wrapMode: Text.Wrap
            text: "Without chat you can still start a blank design and edit everything by hand." }
    }
    // suggestions for the open design fill the space the feed will use
    Flickable {
        id: start
        visible: talk.empty && !talk.bar
        anchors.left: parent.left; anchors.right: parent.right
        anchors.top: intro.bottom; anchors.topMargin: 16
        anchors.bottom: foot.top
        contentHeight: sc.implicitHeight + 20; clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { width: 6 }
        Column {
            id: sc; x: 16; width: parent.width - 2 * x; spacing: 6
            Repeater {
                model: !Store.chat.available || !Store.project ? [] : talk.forProject
                Rectangle {
                    id: idea
                    required property var modelData
                    required property int index
                    objectName: "talkColumnIdea"
                    width: sc.width; height: 34; radius: Theme.rMd
                    color: im.pressed ? Theme.plate1 : im.containsMouse ? Theme.plate3 : Theme.plate2; border.color: im.containsMouse ? Theme.rule2 : Theme.rule
                    scale: im.pressed ? Theme.from(0.985) : 1
                    Behavior on scale { Glide { duration: Theme.press } }
                    Behavior on color { Tint {} }
                    // each suggestion arrives a beat after the one above
                    opacity: 0; Component.onCompleted: arrive.start()
                    SequentialAnimation { id: arrive; PauseAnimation { duration: 80 + idea.index * Theme.stagger }
                        ParallelAnimation { Glide { target: idea; property: "opacity"; to: 1; duration: Theme.slow } Glide { target: slide; property: "y"; from: Theme.shift(6); to: 0; duration: Theme.slow } } }
                    transform: Translate { id: slide }
                    Txt { x: 12; width: parent.width - 40; text: idea.modelData.label; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight; wrapMode: Text.NoWrap; tone: im.containsMouse ? 1 : 2 }
                    Icon { name: "arrow_right"; size: 13; anchors.right: parent.right; anchors.rightMargin: im.containsMouse ? 8 : 10; anchors.verticalCenter: parent.verticalCenter; color: im.containsMouse ? Theme.datum : Theme.ink4
                        Behavior on anchors.rightMargin { Glide { duration: Theme.fast } } }
                    MouseArea { id: im; anchors.fill: parent; hoverEnabled: true
                        onClicked: idea.modelData.sheet ? Store.openSheet(idea.modelData.sheet) : idea.modelData.review ? Store.askReview() : Store.send(idea.modelData.prompt) }
                }
            }
        }
    }

    // ── the feed ──
    // (FeedView.qml: every block keeps its place, so nothing on screen moves except by the reader's hand)
    FeedView {
        id: feed; objectName: "talkFeed"
        visible: !talk.empty && opacity > 0.01; enabled: talk.expanded
        opacity: (talk.expanded ? 1 : 0) * talk.veil
        Behavior on opacity { enabled: talk.veil === 1; NumberAnimation { duration: talk.expanded ? Theme.cross : Theme.exit } }
        anchors.top: rsteps.visible ? rsteps.bottom : head.bottom; anchors.bottom: foot.top; anchors.left: parent.left; anchors.right: parent.right
        padTop: 16; padBottom: 12; spacing: 14
        model: blocks
        estimate: talk.guess
        hold: talk.veil < 1                    // (while the pane travels nobody scrolled)
        glide: Store.chatBusy                  // a reply being written pushes the view along, it does not jump a line at a time
        // a question that waits is shown: the feed goes to it, wherever the reader had scrolled
        Connections { target: Store; function onChatAskingChanged() { if (Store.chatAsking) Qt.callLater(feed.latest) } }
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded; width: 6 }
        delegate: Component { Item {
            id: it
            required property string j
            required property string k
            required property int index
            required property real born
            property real rise: 0
            transform: Translate { y: it.rise }
            // a new message, step group or footer fades in where it lands and rises the last few pixels into place
            // (a transform, so the rows around it never re-lay out). The delegate runs it itself, so the view moving
            // can never stop it half-way; made again later (scrolled back to), it is simply there.
            Component.onCompleted: if (born > 0 && Date.now() - born < 400) arrive.start()
            ParallelAnimation { id: arrive; alwaysRunToEnd: true
                Glide { target: it; property: "opacity"; from: 0; to: 1; duration: Theme.base }
                Glide { target: it; property: "rise"; from: Theme.shift(Theme.rise); to: 0; duration: Theme.move(Theme.panel) } }
            readonly property var m: JSON.parse(j)
            readonly property real tagH: tag.active ? 24 : 0
            // The width of what a block holds. Each block takes it from here, not from its Loader: a Loader with a
            // width of its own sizes its item once more after the item is made, and a reply's text was laid out
            // again for it (10 ms instead of 4 for a thousand characters, measured).
            readonly property real bodyW: width - 32
            width: feed.width; implicitHeight: tagH + (body.item ? body.item.implicitHeight : 0); height: implicitHeight
            HoverHandler { id: hh }
            Loader { id: tag; x: 16; width: parent.width - 32; active: !!it.m.who
                sourceComponent: TalkWho { label: it.m.who ? it.m.who.label : ""; model: it.m.who ? it.m.who.model : ""; live: !!it.m.who && !!it.m.who.live } }
            Loader { id: body; x: 16; y: it.tagH
                sourceComponent: it.m.t === "user" ? cUser : it.m.t === "text" ? cText : it.m.t === "steps" ? cSteps : it.m.t === "act" ? cAct
                               : it.m.t === "end" ? cEnd : it.m.t === "ask" ? cAsk : it.m.t === "suggest" ? cSuggest
                               : it.m.t === "concepts" ? cConcepts : it.m.t === "sources" ? cSources : it.m.t === "plan" ? cPlan
                               : it.m.t === "hand" ? cHand : it.m.t === "resumed" ? cResumed : it.m.t === "wait" ? cWait : cErr }
            // actions on hover: copy, fork from here, and for your own message, edit and send again. They are made the
            // first time the pointer comes to the message (four buttons for every block of a long conversation are
            // most of what a block costs to make), and stay from then on.
            readonly property bool acts: (it.m.t === "user" || it.m.t === "text") && !it.m.local
            property bool met: false
            Connections { target: hh; enabled: it.acts && !it.met; function onHoveredChanged() { if (hh.hovered) it.met = true } }
            // (at the message's lower right corner, half in the gap under it: a reply's last line is rarely full, and
            // the buttons that send a reply again stand at the left of the line below)
            Loader { active: it.met; z: 2; x: parent.width - 14 - width; y: it.height - (it.m.t === "user" ? 6 : 10)
                sourceComponent: Rectangle { id: pill; objectName: "msgActions"
                    readonly property bool want: (hh.hovered || cb.hovered || eb.hovered || fb.hovered || sb.hovered) && it.acts
                    opacity: 0; visible: opacity > 0
                    Component.onCompleted: opacity = Qt.binding(function () { return pill.want ? 1 : 0 })
                    Behavior on opacity { NumberAnimation { duration: pill.want ? Theme.fast : Theme.exit } }
                    transform: Translate { y: pill.want ? 0 : Theme.shift(3); Behavior on y { Glide { duration: Theme.move(Theme.fast) } } }
                    width: ar.implicitWidth + 4; height: 28; radius: 14; color: Theme.plate3; border.color: Theme.rule2
                    Shadow { radius: 14; spread: 12; drop: 4; strength: Theme.dark ? 0.6 : 0.35 }
                    Row { id: ar; anchors.centerIn: parent
                        Btn { id: cb; objectName: "msgCopy"; small: true; kind: "quiet"; icon: "copy"; tip: "Copy"; onClicked: { Bridge.copy(it.m.text); Store.toast("Copied") } }
                        Btn { id: fb; objectName: "msgFork"; small: true; kind: "quiet"; icon: "git_branch"; tip: "Fork from here: a new branch with the conversation up to this message"
                            visible: it.m.n >= 0 && !Store.chatBusy; onClicked: Store.forkConv(it.m.n) }
                        Btn { id: eb; small: true; kind: "quiet"; icon: "pencil"; tip: "Edit and send again"; visible: it.m.t === "user"; onClicked: Store.recallChat(it.m.text) }
                        Btn { id: sb; objectName: "msgSave"; small: true; kind: "quiet"; icon: "bookmark"; active: Store.promptSaved(it.m.text)
                            tip: Store.promptSaved(it.m.text) ? "Saved as a command: remove it" : "Save as a command: it appears in the palette (Ctrl+K)"
                            visible: it.m.t === "user"; onClicked: Store.togglePrompt(it.m.text) } } } }

            Component { id: cUser; Item { width: it.bodyW; implicitHeight: ub.height
                Rectangle { id: ub; objectName: "userBubble"; anchors.right: parent.right; radius: Theme.rLg; bottomRightRadius: Theme.rXs
                    color: Theme.plate3; border.color: Theme.rule; opacity: it.m.local ? 0.7 : 1
                    width: Math.min(parent.width - 28, Math.max(ut.implicitWidth, af.visible ? af.implicitWidth : 0) + 26)
                    height: uc.implicitHeight + 18
                    Column { id: uc; x: 13; y: 9; width: parent.width - 26; spacing: 8
                        Flow { id: af; visible: it.m.attachments.length > 0; width: it.bodyW - 54; spacing: 6
                            readonly property int pics: it.m.attachments.filter(function (a) { return a.kind === "image" }).length
                            Repeater { model: it.m.attachments
                                Item { id: ach; objectName: "msgAttachment"; required property var modelData
                                    readonly property bool pic: modelData.kind === "image"
                                    // one photo is shown large enough to recognise; several stand as a row of tiles
                                    width: pic ? (af.pics === 1 ? Math.min(184, af.width) : 76) : Math.min(af.width, acl.implicitWidth + 36)
                                    height: pic ? (af.pics === 1 ? Math.round(width * 0.68) : 76) : 28
                                    scale: ah.pressed && pic ? Theme.from(0.98) : 1
                                    Behavior on scale { Glide { duration: Theme.press } }
                                    Accessible.role: pic ? Accessible.Graphic : Accessible.StaticText; Accessible.name: (pic ? "Photo: " : "File: ") + modelData.name
                                    // The address is fixed when the thumbnail is made. Bound to Store.convId it would be asked for
                                    // again under the next conversation's id while this message is being removed.
                                    Rectangle { anchors.fill: parent; radius: Theme.rXs; color: Theme.plate1; visible: ach.pic }
                                    RoundImage { id: aimg; visible: ach.pic; anchors.fill: parent; radius: Theme.rXs; sourceSize.width: 384
                                        opacity: status === Image.Ready ? 1 : 0; Behavior on opacity { NumberAnimation { duration: Theme.cross } }
                                        property string cid: ""
                                        function arm() { if (!cid && ach.pic && Store.convId) { cid = Store.convId; source = Store.attachmentUrl(ach.modelData.file, cid) } }
                                        Component.onCompleted: arm()
                                        Connections { target: Store; function onConvIdChanged() { aimg.arm() } } }
                                    Rectangle { visible: ach.pic; anchors.fill: parent; radius: Theme.rXs; color: "transparent"; border.width: 1; border.color: Theme.rule3
                                        opacity: ah.containsMouse ? 1 : 0; Behavior on opacity { NumberAnimation { duration: Theme.fast } } }
                                    Rectangle { visible: !ach.pic; anchors.fill: parent; radius: Theme.rXs; color: Theme.plate1; border.width: 1; border.color: Theme.rule }
                                    Icon { visible: !ach.pic; x: 9; size: 13; anchors.verticalCenter: parent.verticalCenter; name: ach.modelData.kind === "cad" ? "box" : "file_text"; color: Theme.ink2 }
                                    Txt { id: acl; visible: !ach.pic; x: 28; width: parent.width - 36; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 12; wrapMode: Text.NoWrap; elide: Text.ElideMiddle; text: ach.modelData.name }
                                    MouseArea { id: ah; anchors.fill: parent; hoverEnabled: true; cursorShape: ach.pic ? Qt.PointingHandCursor : Qt.ArrowCursor
                                        onClicked: if (ach.pic) Store.showImage(Store.attachmentUrl(ach.modelData.file, aimg.cid), ach.modelData.name, "Attached to this message") }
                                    Tip { show: ah.containsMouse; text: ach.pic ? "Open " + ach.modelData.name : ach.modelData.name } } } }
                        Prose { id: ut; objectName: "userText"; width: Math.min(utw.advanceWidth(it.m.text.split("\n").reduce(function (a, l) { return l.length > a.length ? l : a }, "")) + 2, it.bodyW - 54); words: it.m.text; lineHeight: 1.4
                            // (as wide as its longest line, measured once: a TextEdit's own implicit width follows its width)
                            FontMetrics { id: utw; font: ut.font } } } } } }
            // Retry, or the end of a network wait, continued the request from its last finished step
            Component { id: cResumed; Item { objectName: "chatResumed"; width: it.bodyW; height: 22; implicitHeight: 22
                Row { spacing: 8; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    Icon { name: "rotate_cw"; size: 12; color: Theme.ink3; anchors.verticalCenter: parent.verticalCenter }
                    Txt { kind: "fine"; tone: 3; wrapMode: Text.NoWrap; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                        width: Math.min(implicitWidth, it.bodyW - 24)
                        text: (it.m.again ? "Sent again" : "Resumed") + (it.m.step && !it.m.again ? " after " + it.m.step : "")
                            + (it.m.head ? " · " + F.pad(it.m.head) : "")
                            + (it.m.why === "network" ? " · the network was back" + (it.m.waited ? " after " + talk.secs(it.m.waited) : "") : "") } } } }
            // the network went: a calm line, not an error; it turns into "Network back" or the error card
            Component { id: cWait; Item { objectName: "chatNetworkWait"; width: it.bodyW; height: 24; implicitHeight: 24
                Row { spacing: 8; anchors.verticalCenter: parent.verticalCenter
                    Icon { name: "clock"; size: 13; color: it.m.over ? Theme.ink3 : Theme.amber; anchors.verticalCenter: parent.verticalCenter }
                    Txt { kind: "fine"; tone: it.m.over ? 3 : 2; wrapMode: Text.NoWrap; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                        width: Math.min(implicitWidth, it.bodyW - 24)
                        text: "The network dropped" + (it.m.over ? "" : " · waiting for it") } }
                Tip { show: wth.hovered && !!it.m.detail; text: it.m.detail }
                HoverHandler { id: wth } } }
            Component { id: cSources; TalkSources { width: it.bodyW; list: it.m.list; count: it.m.count } }
            Component { id: cPlan; TalkPlan { width: it.bodyW; steps: it.m.steps; states: it.m.states || ({}); q: it.m.q; onEdit: ta.forceActiveFocus() } }
            // by hand since the last reply: what you changed, named, and the newest revision's card
            Component { id: cHand; Column { objectName: "handNote"; spacing: 8
                Item { width: it.bodyW; height: hnt.implicitHeight
                    Icon { x: 1; y: 3; name: "user"; size: 14; color: Theme.ink3 }
                    Txt { id: hnt; objectName: "handNoteText"; x: 24; width: parent.width - 24; tone: 2; font.pixelSize: 13; lineHeight: 1.35; textFormat: Text.StyledText
                        text: "By hand since the last reply: " + it.m.edits.map(function (e) {
                            var s = String(e.text).replace(/&/g, "&amp;").replace(/</g, "&lt;"), c = s.indexOf(":")
                            return (c > 0 ? "<b><font color=\"" + Theme.ink + "\">" + s.slice(0, c) + "</font></b>," + s.slice(c + 1) : s) + (e.to != null ? " (" + F.pad(e.to) + ")" : "") }).join("; ") + "." } }
                TalkChange { visible: !!it.m.change; width: it.bodyW; change: it.m.change } } }
            Component { id: cText; Reply { objectName: "replyText"; source: it.m.text; width: it.bodyW; revs: true; cites: it.m.cites || []
                caret: Store.chatBusy && it.index === feed.count - 1 && !(Store.chatLive && Store.chatLive.kind === "text" && Store.chatLive.text) } }
            Component { id: cAsk; Loader { width: it.bodyW; sourceComponent: it.m.q.kind === "measure" ? cMeasure : cQuestion
                Component { id: cQuestion; TalkAsk { width: it.bodyW; q: it.m.q } }
                Component { id: cMeasure; MeasureAsk { width: it.bodyW; q: it.m.q } } } }
            // what you might say next, offered by the agent (suggest_replies): one click sends it
            Component { id: cSuggest; Flow { objectName: "suggestions"; width: it.bodyW; spacing: 6
                Repeater { model: it.m.options
                    Rectangle { id: sgc; objectName: "suggestChip"; required property string modelData; required property int index
                        width: Math.min(it.bodyW, sgt.implicitWidth + 40); height: 28; radius: 14
                        color: sgm.pressed ? Theme.washPress : sgm.containsMouse ? Theme.plate3 : "transparent"; border.color: sgm.containsMouse ? Theme.rule3 : Theme.rule2
                        Behavior on color { Tint {} }
                        scale: sgm.pressed ? Theme.from(0.97) : 1
                        Behavior on scale { Glide { duration: Theme.press } } Behavior on border.color { Tint {} }
                        opacity: 0; Component.onCompleted: sgIn.start()
                        transform: Translate { id: sgRise; y: Theme.shift(5) }
                        SequentialAnimation { id: sgIn; PauseAnimation { duration: 60 + sgc.index * Theme.stagger }
                            ParallelAnimation { Glide { target: sgc; property: "opacity"; to: 1; duration: Theme.base }
                                Glide { target: sgRise; property: "y"; to: 0; duration: Theme.move(Theme.base) } } }
                        Accessible.role: Accessible.Button; Accessible.name: "Reply: " + modelData; Accessible.onPressAction: if (Store.chatReady) Store.send(modelData)
                        Icon { x: 11; name: "corner_down_left"; size: 11; color: sgm.containsMouse ? Theme.datum : Theme.ink4; anchors.verticalCenter: parent.verticalCenter }
                        Txt { id: sgt; x: 27; width: parent.width - 38; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 12; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            text: sgc.modelData; tone: sgm.containsMouse ? 1 : 2 }
                        MouseArea { id: sgm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; enabled: Store.chatReady
                            onClicked: Store.send(sgc.modelData) }
                        Tip { show: sgm.containsMouse && sgt.truncated; text: sgc.modelData } } } } }
            Component { id: cSteps; TalkSteps { objectName: "stepGroup"; width: it.bodyW; steps: it.m.steps; running: !!it.m.running
                expanded: !!talk.openGroups[it.k]
                onToggle: { var o = Object.assign({}, talk.openGroups); o[it.k] = !o[it.k]; talk.openGroups = o } } }
            // concepts the agent proposed (propose_concepts): each a real design, side by side; Pick continues with one,
            // the card opens the concepts sheet. A group already decided says which one was picked.
            Component { id: cConcepts; Rectangle { id: cc; objectName: "chatConcepts"
                readonly property string gid: it.m.group
                readonly property var listed: { var l = Store.concepts; for (var i = 0; i < l.length; i++) if (l[i].id === cc.gid) return l[i]; return null }
                property var board: null            // a group no longer open: read once, to say what became of it
                readonly property var g: listed || board
                readonly property bool waiting: !!listed
                readonly property var members: g ? g.members.filter(function (m) { return !m.error && !m.trashed }) : []
                function look() { if (!cc.listed && !cc.board) Store.get("/concepts/" + cc.gid).then(function (r) { cc.board = r }, function () {}) }
                Component.onCompleted: look()
                onListedChanged: if (!listed) { board = null; look() }
                width: it.bodyW; implicitHeight: ccol.implicitHeight + 26; radius: Theme.rLg
                color: Theme.plate2; border.color: cch.hovered && cc.waiting ? Theme.alpha(Theme.datum, 0.5) : Theme.alpha(Theme.datum, cc.waiting ? 0.28 : 0.12)
                Behavior on border.color { Tint {} }
                HoverHandler { id: cch }
                Column { id: ccol; x: 13; y: 13; width: parent.width - 26; spacing: 10
                    Item { id: cchead; objectName: "chatConceptsHead"; width: parent.width; height: 22
                        // in a narrow column the action is its icon alone (its words are in its tip), and the caption is cut
                        // with an ellipsis before it could reach it
                        readonly property bool tight: width < 320
                        Row { spacing: 8; anchors.verticalCenter: parent.verticalCenter
                            Rectangle { width: 7; height: 7; radius: 3.5; color: cc.waiting ? Theme.datum : Theme.ink4; anchors.verticalCenter: parent.verticalCenter }
                            Txt { objectName: "chatConceptsCap"; kind: "cap"; color: cc.waiting ? Theme.datum : Theme.ink3; anchors.verticalCenter: parent.verticalCenter
                                wrapMode: Text.NoWrap; elide: Text.ElideRight
                                width: Math.min(implicitWidth, cchead.width - 15 - (ccopen.visible ? ccopen.width + 8 : 0))
                                text: !cc.g ? "Concepts" : cc.waiting ? F.plural(cc.members.length, "concept") + " · pick one"
                                    : cc.g.state === "picked" ? "Concept picked" : "Concepts closed" } }
                        Btn { id: ccopen; objectName: "chatConceptsOpen"; visible: cc.waiting; small: true; kind: "quiet"; icon: "maximize_2"; text: cchead.tight ? "" : "Side by side"
                            anchors.right: parent.right; anchors.rightMargin: -4; anchors.verticalCenter: parent.verticalCenter
                            tip: "Side by side: open the concepts, turning, with their sizes"; onClicked: Store.openConcepts(cc.gid) } }
                    Txt { visible: !!cc.g; width: parent.width; font.weight: Theme.wSemi; elide: Text.ElideRight; wrapMode: Text.NoWrap; text: cc.g ? cc.g.name : "" }
                    Row { id: tiles; spacing: 8; width: parent.width
                        readonly property real tw: Math.floor((width - (cc.members.length - 1) * spacing) / Math.max(1, cc.members.length))
                        Repeater { model: cc.members
                            Rectangle { id: tile; objectName: "chatConcept"; required property var modelData; required property int index
                                readonly property bool picked: !!cc.g && cc.g.picked === modelData.project
                                width: tiles.tw; height: ttc.y + ttc.implicitHeight + 10; radius: Theme.rMd + 2; clip: true
                                color: Theme.plate1; border.color: tile.picked ? Theme.alpha(Theme.datum, 0.7) : th2.hovered && cc.waiting ? Theme.rule3 : Theme.rule
                                opacity: cc.waiting || tile.picked ? 1 : 0.55
                                Behavior on border.color { Tint {} }
                                HoverHandler { id: th2 }
                                RoundClip { id: tv; x: 1; y: 1; width: parent.width - 2; height: Math.round(width * 0.78); topRadius: Theme.rMd + 1; bottomRadius: 0
                                    MiniView { anchors.fill: parent; projectId: tile.modelData.project; turning: th2.hovered }
                                    Txt { x: 8; y: 6; text: tile.modelData.letter; font.weight: Theme.wBold; color: Theme.datum; font.pixelSize: 12 } }
                                Column { id: ttc; x: 8; y: tv.height + 8; width: parent.width - 16; spacing: 6
                                    Txt { width: parent.width; font.pixelSize: 12; font.weight: Theme.wSemi; elide: Text.ElideRight; wrapMode: Text.NoWrap; text: tile.modelData.title }
                                    Txt { visible: !!tile.modelData.rationale; width: parent.width; kind: "fine"; tone: 3; maximumLineCount: 2; elide: Text.ElideRight
                                        wrapMode: Text.WordWrap; text: tile.modelData.rationale || "" }
                                    Btn { objectName: "chatConceptPick"; visible: cc.waiting; small: true; kind: "quiet"; icon: "check"; text: "Pick"
                                        tip: "Continue with " + tile.modelData.letter + ": " + tile.modelData.title
                                        onClicked: Store.pickConcept(cc.gid, tile.modelData.project, false) }
                                    Txt { visible: tile.picked; kind: "fine"; color: Theme.datum; text: "Picked" } }
                                Tip { show: th2.hovered && !!tile.modelData.rationale; text: tile.modelData.title + ". " + (tile.modelData.rationale || "") } } } }
                } } }
            Component { id: cAct; Column { spacing: 8
              Row { spacing: 6
                Icon { name: it.m.change ? "pencil_ruler" : "zap"; size: 12; color: Theme.blueprint; anchors.verticalCenter: parent.verticalCenter }
                Prose { kind: "fine"; width: it.bodyW - 20; words: it.m.by + "  " + it.m.text; color: Theme.ink2 } }
              // a change made by hand (form/modelling.py): the same revision card an agent's reply gets
              TalkChange { visible: !!it.m.change; width: it.bodyW; change: it.m.change } } }
            Component { id: cEnd; Column { spacing: 8
              // the revision this reply made: what changed, compare it, or go back
              TalkChange { visible: !!it.m.change; width: it.bodyW; change: it.m.change }
              // a reply the person stopped is marked: half an answer is never mistaken for a whole one
              Item { objectName: "replyStopped"; visible: !!it.m.stopped; width: it.bodyW; height: visible ? 26 : 0
                  Rectangle { x: 1; width: 7; height: 7; radius: 1.5; color: Theme.ink4; anchors.verticalCenter: parent.verticalCenter }
                  Txt { x: 16; kind: "cap"; text: "Stopped"; anchors.verticalCenter: parent.verticalCenter; wrapMode: Text.NoWrap }
                  Btn { objectName: "replyContinue"; visible: !!it.m.last && Store.chatReady; small: true; kind: "quiet"; icon: "play"; text: "Continue"
                      anchors.right: parent.right; anchors.rightMargin: -4; anchors.verticalCenter: parent.verticalCenter
                      tip: "Ask the agent to carry on from where it stopped"; onClicked: Store.send("Continue from where you stopped.") } }
              // how the reply was made, small and out of the way at the right; on the newest reply, send it again
              Item { width: it.bodyW; height: 20
                Row { id: rb; visible: !!it.m.last; spacing: 2; x: -4; anchors.verticalCenter: parent.verticalCenter
                    Btn { small: true; kind: "quiet"; icon: "rotate_cw"; tip: Store.retryTip(); onClicked: Store.retryChat() }
                    Btn { small: true; kind: "quiet"; icon: "repeat"; tip: "Send it again with another model"; onClicked: talk.tryAnother() } }
                // in a narrow column the line gives up its parts from the end (the model, then the cost), never its start:
                // an elided start left a bare "…" where the step count was
                Txt { id: ft; objectName: "replyMeta"; mono: true; tone: 4; font.pixelSize: Theme.tCap; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    readonly property real room: parent.width - (rb.visible ? rb.width + 6 : 0)
                    readonly property string head: (it.m.stopped ? "stopped · " : "") + F.plural(it.m.steps || 0, "step") + " · " + talk.secs(it.m.seconds)
                    readonly property string withCost: head + talk.costText(it.m)
                    readonly property string full: withCost + (it.m.model ? " · " + it.m.model : "")
                    FontMetrics { id: ftm; font: ft.font }
                    horizontalAlignment: Text.AlignRight; width: Math.min(implicitWidth, room); elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: ftm.advanceWidth(full) <= room ? full : ftm.advanceWidth(withCost) <= room ? withCost : head } } } }
            Component { id: cErr; Column { id: ec; spacing: 6
                // a usage limit is not a failure: a calm card that says which agent, until when, and what is kept
                readonly property var limit: Store.usageLimit(it.m)
                readonly property string who: { var a = Store.agentInfo(it.m.agent || Store.chatAgent); return a ? a.label : "The agent" }
                property bool later: false
                Rectangle { objectName: "usageLimitCard"; visible: !!ec.limit; width: it.bodyW; height: visible ? lc2.implicitHeight + 26 : 0
                    radius: Theme.rLg; color: Theme.plate2; border.color: Theme.rule2
                    Column { id: lc2; x: 14; y: 13; width: parent.width - 28; spacing: 6
                        Row { spacing: 8
                            Icon { name: "clock"; size: 14; color: Theme.amber; anchors.verticalCenter: parent.verticalCenter }
                            Txt { font.weight: Theme.wSemi; anchors.verticalCenter: parent.verticalCenter
                                text: ec.who + " has reached its usage limit" } }
                        Txt { tone: 2; width: parent.width; wrapMode: Text.WordWrap; lineHeight: 1.35
                            text: (ec.limit && ec.limit.again ? "It can work again " + ec.limit.again + ". " : "It can work again once the limit resets. ")
                                + (Store.liveDesignsHere.length ? "Everything committed so far is saved: " + Store.liveDesignsHere.map(function (d) { return d.name }).join(", ") + "."
                                                                : "Nothing was lost; what it committed before the limit is saved.") }
                        Row { visible: !!it.m.last && !ec.later; spacing: 6; topPadding: 4
                            Btn { objectName: "limitSwitch"; small: true; kind: "primary"; icon: "repeat"; text: "Use another agent…"; onClicked: talk.tryAnother() }
                            Btn { objectName: "limitLater"; small: true; kind: "quiet"; text: "Continue later"; onClicked: ec.later = true } }
                        Btn { visible: ec.later && !!it.m.last; small: true; kind: "quiet"; icon: "rotate_cw"; text: "Send my last message again"; onClicked: Store.retryChat() } } }
                Note { visible: !ec.limit; kind: "red"; text: it.m.text + (it.m.hint ? "\n" + it.m.hint : ""); width: it.bodyW }
                // a Form Studio Live remedy: the text above is published guidance; tagged so support can tell it apart
                Tag { objectName: "errorRemedyTag"; visible: !ec.limit && !!it.m.remedy; text: "updated guidance" }
                // what the request had done when it stopped: the last steps with their times
                Prose { objectName: "errorSteps"; visible: !ec.limit && !!it.m.last && ec.steps !== ""; width: it.bodyW; kind: "fine"; tone: 3
                    words: "Done before it stopped: " + ec.steps }
                readonly property string steps: {
                    var it2 = Store.chatItems, done = []
                    for (var i = it2.length - 1; i >= 0 && done.length < 4; i--) {
                        var e = it2[i]
                        if (e.t === "user" && !e.resume) break
                        var r = e.t === "tool" ? Store.chatTools[e.id] : null
                        if (r && r.ok) done.unshift(e.name + (r.s !== undefined ? " " + talk.took(r.s) : ""))
                    }
                    return done.join(" · ")
                }
                Row { visible: !!it.m.last && !ec.limit; spacing: 6
                    // not signed in (or the key was refused): sign in right here, in a terminal window
                    Btn { objectName: "chatSignin"; visible: it.m.kind === "signin" && !!it.m.agent
                        small: true; kind: "primary"; icon: "user"; text: "Sign in"
                        onClicked: Store.connectSignIn(it.m.agent) }
                    // its own Retry and Sign in are beside it: a remedy's retry is that Retry (no second button)
                    RemedyBtn { objectName: "errorRemedy"; remedy: it.m.remedy || null; surface: "chat"
                        visible: can && !(act.type === "signin" && it.m.kind === "signin")
                        onSwitchAgent: talk.tryAnother() }
                    Btn { objectName: "chatRetry"; small: true; icon: "rotate_cw"; text: Store.retryFrom ? "Continue" : "Retry"; tip: Store.retryTip(); onClicked: Store.retryChat() }
                    Btn { small: true; kind: "quiet"; icon: "repeat"; text: "Try another model…"; onClicked: talk.tryAnother() } } } }
        } }
        // what is being written right now
        // (not while a question waits: its card says so, and in a column the card needs the room)
        footer: Component { Item { id: live; objectName: "liveBlock"
            readonly property bool on: Store.chatBusy && !Store.chatAsking
            // The reply as it is written. The engine hands over the words in gulps; they are shown at a steady pace
            // that catches up with what has arrived (a fifth of what is waiting, every 30th of a second), so the text
            // flows instead of landing a sentence at a time. With reduced motion the words are simply there.
            readonly property string full: Store.chatLive && Store.chatLive.kind === "text" && Store.chatLive.text ? Store.chatLive.text : ""
            property int upto: 0
            onFullChanged: { if (Theme.reduced || full.length < upto || !talk.onScreen) upto = full.length; talk.wrote = Math.min(upto, full.length) }
            Timer { interval: 33; repeat: true; running: live.on && live.upto < live.full.length && talk.onScreen
                onTriggered: { var n = Math.min(live.full.length, live.upto + Math.max(2, Math.ceil((live.full.length - live.upto) / 5)))
                    // (not in the middle of a word once the rest of it is there)
                    var sp = live.full.indexOf(" ", n); if (sp >= 0 && sp - n < 8) n = sp
                    live.upto = n; talk.wrote = n } }
            width: feed.width; visible: on; height: on ? lc.implicitHeight + 22 : 0
            Column { id: lc; x: 16; y: 14; width: parent.width - 32; spacing: 12
                // the agent's tag, until the first block of its turn carries it
                Item { visible: talk.turnBare; width: parent.width; height: 12
                    TalkWho { width: parent.width; y: -2; label: Store.chatAgentLabel === "your agent" ? "Agent" : Store.chatAgentLabel; live: true } }
                Reply { id: lt; objectName: "liveText"; visible: live.full !== ""; width: parent.width; caret: true
                    source: live.upto >= live.full.length ? live.full : live.full.slice(0, live.upto) }
                // what it does and for how long, never cut short: on one line when both fit, else the detail goes
                // under the words and each wraps (a narrow column showed "Test agent is stil…")
                Item { id: lst; objectName: "liveStatus"; width: parent.width
                    readonly property string say: talk.liveText()
                    readonly property string det: talk.liveDetail() + (Store.chatSeconds >= 1 ? (talk.liveDetail() ? " · " : "") + talk.secs(Store.chatSeconds) : "")
                    readonly property bool stacked: mSay.advanceWidth + (det ? mDet.advanceWidth + 10 : 0) + 24 > width
                    height: stacked ? Math.max(20, lsay.height) + (det ? 2 + ldet.height : 0) : 20
                    TextMetrics { id: mSay; font: lsay.font; text: lst.say }
                    TextMetrics { id: mDet; font: ldet.font; text: lst.det }
                    Accessible.role: Accessible.StaticText; Accessible.name: lst.say + (lst.det ? ", " + lst.det : "")
                    // the agent's phase in its glyph: reading, building, checking, writing or waiting for you (Spinner)
                    Item { id: ldot; width: 14; height: 14; y: 3
                        Spinner { objectName: "agentPhase"; anchors.centerIn: parent; size: 14; phase: Store.chatPhase || "read"
                            running: live.on && talk.onScreen; color: Theme.agent } }
                    Txt { id: lsay; objectName: "liveSay"; x: 24; y: lst.stacked ? 1 : (20 - height) / 2; font.pixelSize: 13; tone: 2; text: lst.say
                        width: lst.stacked ? parent.width - 24 : Math.ceil(mSay.advanceWidth) + 2
                        wrapMode: lst.stacked ? Text.Wrap : Text.NoWrap }
                    Txt { id: ldet; objectName: "liveDetail"; mono: true; tone: 3; font.pixelSize: Theme.tCap; text: lst.det; visible: text !== ""
                        x: lst.stacked ? 24 : parent.width - width
                        y: lst.stacked ? Math.max(20, lsay.height) + 2 : (20 - height) / 2
                        width: lst.stacked ? parent.width - 24 : Math.ceil(mDet.advanceWidth) + 2
                        wrapMode: lst.stacked ? Text.Wrap : Text.NoWrap; horizontalAlignment: lst.stacked ? Text.AlignLeft : Text.AlignRight } }
                // the steps that finished last, with their times (a long request is never a blank wait)
                Txt { objectName: "liveRecent"; visible: text !== ""; x: 24; width: parent.width - 24; mono: true; tone: 4
                    font.pixelSize: Theme.tCap; wrapMode: Text.NoWrap; elide: Text.ElideLeft; text: talk.recentSay() } } } }
    }
    // the way back to the newest message, once the reader has scrolled away from it (TalkJump.qml)
    TalkJump { z: 2; anchors.horizontalCenter: feed.horizontalCenter; anchors.bottom: feed.bottom; anchors.bottomMargin: 10
        on: feed.visible && talk.expanded && !feed.stick && feed.fromEnd > 80; unseen: feed.unseen
        opacity: (on ? 1 : 0) * talk.veil
        onJump: feed.latest() }

    // ── the bar's status line: what the agent is doing, or what you can do; click it to open or fold the transcript ──
    Item {
        id: lead; objectName: "talkLead"; visible: talk.bar && !talk.cueing && talk.leadOn; width: parent.width; height: 22; z: 3; opacity: talk.veil
        readonly property string say: Store.chatAsking ? (Store.chatAsking.kind === "measure" ? "The agent is waiting for a measurement" : "The agent is waiting for your answer")
            : Store.chatBusy ? talk.liveText()
            : !Store.chatReady && !!Store.studio && Store.chatBlocker ? Store.chatBlocker.title + ". Everything can still be edited by hand."
            : talk.empty ? (Store.project ? "Ask about this design, or describe a change." : "Describe a change, or a new part.")
            : talk.expanded ? "Fold the conversation" : Store.convTitle() + " · " + F.plural(Store.chatItems.filter(function (e) { return e.t === "user" || e.t === "text" }).length, "message")
        Row { id: leadRow; anchors.horizontalCenter: parent.horizontalCenter; anchors.verticalCenter: parent.verticalCenter; spacing: 9
            Item { width: 14; height: 14; anchors.verticalCenter: parent.verticalCenter
                // the accent: this is where the conversation is (amber while it waits for you, grey with no agent)
                readonly property color c: Store.chatAsking ? Theme.amber : Store.chatReady || Store.chatBusy ? Theme.datum : Theme.ink4
                Rectangle { anchors.centerIn: parent; width: 14; height: 14; radius: 7; color: Theme.alpha(parent.c, 0.22)
                    SequentialAnimation on scale { running: Store.chatBusy && talk.bar && !Theme.reduced; loops: Animation.Infinite; alwaysRunToEnd: true
                        NumberAnimation { to: 1.4; duration: 700; easing.type: Easing.InOutSine } NumberAnimation { to: 1; duration: 700; easing.type: Easing.InOutSine } } }
                Rectangle { anchors.centerIn: parent; width: 6; height: 6; radius: 3; color: parent.c; Behavior on color { Tint {} } } }
            Txt { id: leadTxt; anchors.verticalCenter: parent.verticalCenter; tone: lm.containsMouse && !talk.empty ? 1 : 2; font.pixelSize: 13; wrapMode: Text.NoWrap
                width: Math.min(implicitWidth, talk.width - 150); elide: Text.ElideRight; text: lead.say }
            Icon { visible: !talk.empty; anchors.verticalCenter: parent.verticalCenter; size: 13; color: Theme.ink3; name: "chevron_up"
                rotation: talk.expanded ? 180 : 0; Behavior on rotation { NumberAnimation { duration: Theme.move(Theme.base); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } } } }
        MouseArea { id: lm; x: leadRow.x - 10; width: leadRow.width + 20; height: parent.height; hoverEnabled: true
            cursorShape: talk.empty ? Qt.ArrowCursor : Qt.PointingHandCursor; onClicked: talk.toggle() }
        Tip { show: lm.containsMouse && !talk.empty; keys: "Ctrl+J"; text: talk.cueing ? "The conversation opens again when the build is in" : talk.expanded ? "Fold the conversation" : "Open the conversation" }
        // folded: the conversations and a new one stay one click away
        Row { visible: !talk.expanded; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; spacing: 0
            Btn { objectName: "barConversations"; small: true; kind: "quiet"; icon: "history"; tip: "Conversations"; onClicked: talk.showList() }
            Btn { objectName: "barNewChat"; small: true; kind: "quiet"; icon: "message_square_plus"; tip: "New conversation"; keys: "Ctrl+Shift+O"
                visible: !talk.empty || Store.convId !== ""; onClicked: Store.newChat() } }
    }

    // ── composer ──
    Item {
        id: foot; width: parent.width; height: comp.height + sugg.height + (talk.bar || talk.slim ? 12 : talk.docked ? 42 : 36); z: 2; opacity: talk.veil
        y: talk.height - height
        // numbered suggestions for the open design, from its real state; keys 1 to 4 pick them while the prompt is empty
        // An empty conversation is this prompt under the part. Taken up, it offers what can be asked of this design,
        // from its real state (a failing check first), as chips: 1 to 4 pick them while nothing is typed. They rise
        // in one after the other and wrap to as many lines as the bar's width needs.
        Flow {
            id: sugg; objectName: "talkSuggestions"; x: 10; y: 10; width: parent.width - 20; spacing: 6
            visible: talk.suggOn; height: visible ? implicitHeight + 10 : 0
            Repeater {
                model: talk.suggOn ? talk.forProject : []
                Rectangle {
                    id: idea; objectName: "talkSuggestion"
                    required property var modelData
                    required property int index
                    width: Math.min(sugg.width, key.width + lbl.implicitWidth + 31); height: 30; radius: 15
                    color: im.pressed ? Theme.washPress : im.containsMouse ? Theme.glass2 : Theme.alpha(Theme.lineBase, Theme.dark ? 0.05 : 0.035)
                    border.width: 1; border.color: im.containsMouse ? Theme.rule3 : Theme.rule2
                    scale: im.pressed ? Theme.from(0.97) : 1
                    Behavior on color { Tint {} } Behavior on border.color { Tint {} } Behavior on scale { Glide { duration: Theme.press } }
                    opacity: 0; Component.onCompleted: arrive.start()
                    transform: Translate { id: lift; y: Theme.shift(5) }
                    SequentialAnimation { id: arrive; PauseAnimation { duration: 40 + idea.index * Theme.stagger }
                        ParallelAnimation { Glide { target: idea; property: "opacity"; to: 1; duration: Theme.base }
                            Glide { target: lift; property: "y"; to: 0; duration: Theme.move(Theme.base) } } }
                    Accessible.role: Accessible.Button; Accessible.name: modelData.label; Accessible.onPressAction: talk.pickSuggestion(modelData)
                    Kbd { id: key; x: 6; anchors.verticalCenter: parent.verticalCenter; keys: String(idea.index + 1) }
                    Txt { id: lbl; x: key.x + key.width + 8; width: parent.width - x - 12; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 13; text: idea.modelData.label
                        elide: Text.ElideRight; wrapMode: Text.NoWrap; tone: im.containsMouse ? 1 : 2 }
                    MouseArea { id: im; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: talk.pickSuggestion(idea.modelData) }
                    Tip { show: im.containsMouse && lbl.truncated; text: idea.modelData.label }
                }
            }
        }
        Rectangle {
            id: comp; x: talk.bar ? 6 : 12; y: (talk.bar ? 6 : 8) + sugg.height; width: parent.width - 2 * x; height: inner.implicitHeight; radius: 20
            color: Theme.glassWell; border.width: 1; border.color: ta.activeFocus ? Theme.alpha(Theme.datum, 0.55) : ch.hovered ? Theme.rule2 : Theme.rule
            Behavior on border.color { Tint {} }
            HoverHandler { id: ch }
            // the prompt: an accent "›" before whatever is typed
            // (22 px mono: its line box is 28.6 px; it stands on the middle of the first line of the prompt, as the caret does)
            Rectangle { id: scope; objectName: "promptScope"; visible: Store.selScope !== "" && sv.contentItem.contentY < 4
                x: 12; y: sv.y + ta.topPadding - 3; height: 26; radius: 13; width: visible ? scopeTxt.implicitWidth + 22 : 0
                color: Theme.alpha(Theme.datum, 0.12); border.width: 1; border.color: Theme.alpha(Theme.datum, 0.22)
                Txt { id: scopeTxt; anchors.centerIn: parent; mono: true; font.pixelSize: 12; color: Theme.strong(Theme.datum); wrapMode: Text.NoWrap; text: Store.selScope }
                HoverHandler { id: sch }
                Tip { show: sch.hovered; text: "Your message goes with what is picked on the part, with its numbers. Clear the selection to ask about the whole design." } }
            Text { x: 16; y: sv.y + ta.topPadding - 5; visible: sv.contentItem.contentY < 4 && !scope.visible; text: "›"; color: Theme.datum; font.family: Theme.mono; font.pixelSize: 22; font.weight: Theme.wBody; renderType: Theme.textRender }
            // the caret, standing in the empty prompt while the keyboard is elsewhere (with it here, the field draws its own)
            Caret { id: restCaret; objectName: "promptCaret"; field: ta; resting: true; x: ta.leftPadding; y: sv.y + ta.topPadding; height: ta.cursorRectangle.height
                visible: !ta.activeFocus && ta.text === "" && ta.enabled }
            Rectangle { anchors.fill: parent; anchors.margins: -3; radius: parent.radius + 3; color: "transparent"; border.width: 3; border.color: Theme.alpha(Theme.datum, 0.13)
                opacity: ta.activeFocus ? 1 : 0; Behavior on opacity { NumberAnimation { duration: Theme.fast } } }
            // what an empty prompt says, after the caret: one line, cut with an ellipsis where the controls begin
            Txt { objectName: "promptPlaceholder"; visible: ta.text === "" && ta.preeditText === ""; x: ta.leftPadding + 9; y: sv.y + ta.topPadding + (ta.contentHeight - height) / 2
                width: comp.width - x - ta.rightPadding; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1
                font.pixelSize: ta.font.pixelSize; font.letterSpacing: -0.1; color: Theme.ink3; text: ta.placeholder }
            Column {
                id: inner; width: parent.width
                // a file on its way in
                FetchProgress { x: 12; width: parent.width - 24 }
                // what the brief's parser reads in the words being typed (ReqChips.qml), over the words
                Item { visible: reqs.count > 0 && !talk.slim; width: parent.width; height: visible ? reqs.height + 10 : 0
                    ReqChips { id: reqs; x: 12; y: 10; width: parent.width - 24; text: talk.slim ? "" : ta.text } }
                // files that go with the next message
                Item { visible: Store.chatAttach.length > 0 || Store.chatLinks.length > 0; width: parent.width; height: visible ? chips.implicitHeight + 10 : 0
                    Flow { id: chips; x: 10; y: 10; width: parent.width - 20; spacing: 6
                        Repeater { model: Store.chatAttach
                            Rectangle { id: chip; objectName: "attachChip"; required property var modelData
                                readonly property bool pic: modelData.kind === "image"
                                width: Math.min(chips.width, (pic ? 30 : 26) + cn.implicitWidth + 30); height: 30; radius: Theme.rSm; color: Theme.plate2; border.color: Theme.rule2
                                Rectangle { visible: chip.pic; x: 3; y: 3; width: 24; height: 24; radius: 4; color: Theme.plate
                                    RoundImage { anchors.fill: parent; radius: 4; sourceSize.width: 64
                                        source: chip.pic && Store.convId ? Store.attachmentUrl(chip.modelData.file) : "" } }
                                Icon { visible: !chip.pic; x: 8; size: 13; anchors.verticalCenter: parent.verticalCenter; name: chip.modelData.kind === "cad" ? "box" : "file_text" }
                                Txt { id: cn; x: chip.pic ? 33 : 27; width: parent.width - x - 26; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 12; elide: Text.ElideMiddle; wrapMode: Text.NoWrap; text: chip.modelData.name }
                                Btn { small: true; kind: "quiet"; icon: "x"; anchors.right: parent.right; anchors.rightMargin: 2; anchors.verticalCenter: parent.verticalCenter
                                    tip: chip.modelData.kind === "cad" ? "Remove. The agent is told to import this part as a reference." : "Remove"
                                    onClicked: Store.dropAttachment(chip.modelData.id) } } }
                        // a page link (not a file): it goes with the message; nothing is downloaded
                        Repeater { model: Store.chatLinks
                            Rectangle { id: lchip; objectName: "linkChip"; required property var modelData
                                width: Math.min(chips.width, ln.implicitWidth + 56); height: 30; radius: Theme.rSm; color: Theme.plate2; border.color: Theme.rule2
                                Icon { x: 8; size: 13; anchors.verticalCenter: parent.verticalCenter; name: "globe"; color: Theme.blueprint }
                                Txt { id: ln; x: 27; width: parent.width - x - 26; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 12; elide: Text.ElideMiddle; wrapMode: Text.NoWrap
                                    text: lchip.modelData.host || lchip.modelData.url }
                                HoverHandler { id: lh }
                                Tip { show: lh.hovered; text: lchip.modelData.url + "\n" + (lchip.modelData.reason ? lchip.modelData.reason + (lchip.modelData.how ? " " + lchip.modelData.how : "") : "A page: it goes with the message as a link. Nothing is downloaded.") }
                                Btn { small: true; kind: "quiet"; icon: "x"; anchors.right: parent.right; anchors.rightMargin: 2; anchors.verticalCenter: parent.verticalCenter
                                    tip: "Remove"; onClicked: Store.dropLink(lchip.modelData.url) } } } } }
                ScrollView {
                    // It is one line only while idle and empty (slim). Holding words it grows to show all of them,
                    // measured on the wrapped text at its own width (owner-fix-1: a request written into it was cut
                    // after two lines), up to a cap, and scrolls after that.
                    id: sv; width: parent.width; clip: true
                    contentWidth: availableWidth
                    readonly property real cap: Math.max(120, Math.min(260, Math.round(talk.popRoom * 0.4)))
                    readonly property real need: Math.ceil(Math.max(ta.contentHeight, ta.font.pixelSize * 1.3) + ta.topPadding + ta.bottomPadding)
                    // while the agent waits on its question the prompt is one line until an answer needs more: the
                    // question above gets the room (a long one in a low window reads from nearer its start)
                    height: Math.min(cap, Math.max(talk.slim ? 52 : talk.bar || Store.chatAsking ? 44 : 2 * 19 + 18, need, ta.implicitHeight))
                    Behavior on height { NumberAnimation { duration: Theme.move(Theme.fast); easing.type: Easing.OutQuad } }
                    TextArea {
                        id: ta
                        objectName: "composer"
                        // The prompt under the part is a place to write: taking it up leaves the column folded and the part
                        // its room (Store.talkCalm, Focus). Sending brings the conversation back (Store.send).
                        // "Ask about this feature…" from the viewport's context menu lands here
                        Connections { target: Store; function onChatPrefill(text) { Store.talkOpen = true; ta.text = text; ta.cursorPosition = text.length; ta.forceActiveFocus() } }
                        wrapMode: TextArea.Wrap; color: Theme.ink; font.family: Theme.sans; font.pixelSize: talk.slim ? 14 : 15; font.letterSpacing: -0.1
                        // the caret is the thin accent line of a command line: it stands after the words and blinks once they are still
                        cursorDelegate: Caret { objectName: "composerCaret" }
                        readonly property string placeholder: !Store.chatReady && Store.chatBlocker ? Store.chatBlockerLine : Store.chatAsking && Store.chatAsking.free && Store.chatAsking.kind !== "measure" ? "Answer the question above…" : Store.project ? "Ask about " + Store.project.name + ", or describe a change…" : "Describe what you want to make…"
                        enabled: Store.chat.available
                        selectionColor: Theme.alpha(Theme.datum, 0.3); selectedTextColor: Theme.ink; selectByMouse: true
                        // on one line (slim) the controls stand right of the words, so the words stop before them
                        leftPadding: scope.visible ? scope.width + 24 : 39; rightPadding: talk.slim ? footRow.width + 62 : 14; topPadding: talk.slim ? 17 : 13; bottomPadding: talk.slim ? 16 : 6; background: null; renderType: Theme.textRender
                        function submit() {
                            if (!text.trim()) return
                            if (Store.chatAsking && Store.chatAsking.free && Store.chatAsking.kind !== "measure") { Store.answerAsk(Store.chatAsking.id, text.trim(), []); text = ""; return }
                            if (!Store.chatBusy && Store.chatReady) { Store.sendWithLinks(Store.scoped(text)); text = "" } }
                        Keys.onTabPressed: nextItemInFocusChain(true).forceActiveFocus(Qt.TabFocusReason)
                        Keys.onBacktabPressed: nextItemInFocusChain(false).forceActiveFocus(Qt.BacktabFocusReason)
                        Keys.onPressed: function (e) {
                            // 1 to 4 pick a suggestion while nothing is typed
                            if (talk.suggOn && text === "" && !(e.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) && e.text >= "1" && e.text <= "4") {
                                var sg = talk.forProject[parseInt(e.text) - 1]
                                if (sg) { e.accepted = true; talk.pickSuggestion(sg); return } }
                            if (e.matches(StandardKey.Paste)) {         // a pasted link is fetched like one added on Home; a pasted photo is attached
                                var clip = String(Bridge.clipboardText()).trim()
                                if (/^https?:\/\/\S+$/i.test(clip)) { e.accepted = true; Store.fetchLink(clip); return }
                                if (!clip) { var img = Bridge.clipboardImage(); if (String(img)) { e.accepted = true; Store.attachFiles([img]); return } }
                            }
                            if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !(e.modifiers & Qt.ShiftModifier)) { e.accepted = true; submit() }
                            else if (e.key === Qt.Key_Up && text === "") {            // edit the last message: bring it back
                                var t = Store.lastUserText()
                                if (t) { e.accepted = true; text = t; cursorPosition = t.length }
                            }
                        }
                    }
                }
                // what the agent may use for the next message: kernel, web, your files (AgentReach.qml, as under Home's
                // prompt). The Web chip leaves the web out of the next messages, or allows it again. While the agent waits on
                // its question the words go to that question, not to a new request: the row gives its room to the card.
                Item { visible: !talk.slim && talkReach.chips.length > 0 && !(Store.chatAsking && !talk.bar); width: parent.width; height: visible ? 28 : 0
                    AgentReach { id: talkReach; objectName: "talkAgentReach"; x: 12; y: 4 } }
                // attach, the agent, send: a row under the words, or right of them when the bar is one line
                // (it lies at the foot of the well whatever the column above holds; the column only keeps its room)
                Item { width: parent.width; height: talk.slim ? 0 : 46
                  Item { id: ctl; parent: comp; z: 2; width: comp.width; height: talk.slim ? 52 : 46; y: comp.height - height
                    Row { id: footRow; x: talk.slim ? parent.width - width - 52 : 8; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                        // the conversations, here while there is no status line over the bar to hold them
                        Btn { objectName: "barConversations"; visible: talk.bar && !lead.visible && !talk.expanded; small: true; kind: "quiet"; icon: "history"
                            iconSize: 16; width: 30; height: 30; anchors.verticalCenter: parent.verticalCenter; tip: "Conversations"; onClicked: talk.showList() }
                        Btn { small: true; kind: "quiet"; icon: "paperclip"; iconSize: 16; width: 30; height: 30; anchors.verticalCenter: parent.verticalCenter; tip: "Attach a photo, a PDF drawing, or a STEP, STL, 3MF or OBJ part. You can also drop files here, or paste a link."
                            enabled: Store.chat.available; onClicked: Store.ask(pick) }
                        // agent and model for this conversation
                        // (the same chip and menu as Home's composer: ModelChip.qml)
                        ModelChip { id: mchip; objectName: "modelChip"; visible: !talk.slim || ta.activeFocus || mchip.popOpen; height: 30; anchors.verticalCenter: parent.verticalCenter
                            room: comp.width - (talk.slim ? 300 : 190) + 58; chevron: !talk.slim
                            popX: -34; popW: Math.min(380, talk.width - 24); popMaxH: talk.popRoom - 70; upOnly: true
                            tipText: "Agent and model for this conversation" }
                    }
                    // the plan's usage as a ring left of send, filled by the fullest window; the tip says each window and its reset
                    Item { id: planRing; objectName: "planUsageRing"; visible: !!talk.planLimits; width: 20; height: 20
                        anchors.right: sendBtn.left; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                        QS.Shape { anchors.fill: parent; preferredRendererType: QS.Shape.CurveRenderer
                            QS.ShapePath { strokeColor: Theme.rule2; strokeWidth: 2.5; fillColor: "transparent"
                                PathAngleArc { centerX: 10; centerY: 10; radiusX: 8; radiusY: 8; startAngle: 0; sweepAngle: 360 } }
                            QS.ShapePath { strokeColor: talk.planUsed >= 0.8 ? Theme.amber : Theme.ink3; strokeWidth: 2.5; fillColor: "transparent"; capStyle: QS.ShapePath.RoundCap
                                PathAngleArc { centerX: 10; centerY: 10; radiusX: 8; radiusY: 8; startAngle: -90; sweepAngle: 360 * Math.min(1, talk.planUsed) } } }
                        MouseArea { id: prm; anchors.fill: parent; anchors.margins: -4; hoverEnabled: true }
                        Tip { show: prm.containsMouse; text: talk.limitsText(talk.planLimits) } }
                    // send, or stop while a reply is being written: one round button in one place
                    Rectangle { id: sendBtn; objectName: "sendBtn"
                        readonly property bool answering: !!Store.chatAsking && !!Store.chatAsking.free && Store.chatAsking.kind !== "measure" && ta.text.trim() !== ""
                        readonly property bool stops: Store.chatBusy && !answering
                        readonly property bool can: Store.chatBusy || (Store.chatReady && ta.text.trim() !== "")
                        anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                        // send is the one filled thing in the bar; while a reply is written it turns into stop: the disc
                        // goes to glass and the arrow gives way to a square
                        width: 36; height: 36; radius: 18
                        color: stops ? (sbm.containsMouse ? Theme.alpha(Theme.lineBase, 0.22) : Theme.glass2) : can || Store.chatReady ? (sbm.containsMouse ? Theme.sendHi : Theme.send) : Theme.alpha(Theme.lineBase, Theme.dark ? 0.1 : 0.07)
                        border.width: 0
                        scale: sbm.pressed && can ? Theme.from(0.92) : 1
                        Behavior on scale { Glide { duration: Theme.press } }
                        Behavior on color { Tint {} }
                        Icon { anchors.centerIn: parent; size: 17; name: "corner_down_left"; color: sendBtn.can || Store.chatReady ? Theme.sendInk : Theme.ink4
                            opacity: sendBtn.stops ? 0 : 1; scale: sendBtn.stops ? Theme.from(0.4) : 1; rotation: sendBtn.stops && !Theme.reduced ? -90 : 0
                            Behavior on opacity { Glide { duration: Theme.base } } Behavior on scale { Glide { duration: Theme.base } } Behavior on rotation { Glide { duration: Theme.base } } }
                        Rectangle { anchors.centerIn: parent; width: 11; height: 11; radius: 3; color: Theme.ink
                            opacity: sendBtn.stops ? 1 : 0; scale: sendBtn.stops ? 1 : Theme.from(0.3)
                            Behavior on opacity { Glide { duration: Theme.base } } Behavior on scale { NumberAnimation { duration: Theme.move(Theme.cross); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeSpring } } }
                        // the ring that turns while it can be stopped
                        Rectangle { anchors.fill: parent; radius: 18; color: "transparent"; border.width: 1; border.color: Theme.alpha(Theme.datum, 0.55); visible: sendBtn.stops }
                        MouseArea { id: sbm; anchors.fill: parent; hoverEnabled: true; onClicked: { if (sendBtn.stops) Store.stopChat(); else if (ta.text.trim() === "") ta.forceActiveFocus(); else ta.submit() } }
                        Tip { show: sbm.containsMouse; keys: sendBtn.stops ? "" : "Return"
                            text: sendBtn.answering ? "Send your answer" : Store.chatBusy ? "Stop this reply. What was already committed stays." : sendBtn.can ? "Send" : !Store.chatReady ? (Store.chatBlocker ? Store.chatBlocker.title : "Chat cannot answer yet") : "Write a message first" } }
                  }
                }
            }
        }
        Txt { id: hint; kind: "fine"; elide: Text.ElideRight; wrapMode: Text.NoWrap; tone: 3
            x: talk.bar ? comp.x + footRow.x + footRow.width + 14 : 16; width: talk.bar ? comp.width - (footRow.x + footRow.width + 14) - 56 - (planRing.visible ? 30 : 0) : parent.width - 2 * x
            y: talk.bar ? comp.y + comp.height - 23 - height / 2 : comp.y + comp.height + 7; horizontalAlignment: talk.bar ? Text.AlignRight : Text.AlignLeft
            visible: !talk.slim && (!talk.bar || width > 150)
            color: Store.chatAsking ? Theme.amber : Theme.ink3
            text: Store.chatAsking ? (Store.chatAsking.kind === "measure" ? "The agent is waiting for a measurement: answer on the card above." : "The agent is waiting for your answer. Enter sends it.")
                : Store.chatBusy ? "Working. Other conversations can run meanwhile."
                : Store.conv && Store.conv.messages ? "Enter sends · ↑ brings back your last message"
                : "Enter sends · Shift+Enter for a new line · drop files to attach" }
    }

    EdgeLamp { radius: talk.radius }      // a dragged file: the column's rim lights toward it (EdgeLamp.qml)
    // drop photos, sketches, PDFs, parts, meshes, scans and zips anywhere on the column
    DropArea {
        id: drop; anchors.fill: parent; z: 5
        onEntered: function (d) { d.accepted = d.hasUrls || (d.hasText && /^https?:\/\/\S+$/i.test(String(d.text).trim())); Feel.dragMove(drop, d.x, d.y) }
        onPositionChanged: function (d) { Feel.dragMove(drop, d.x, d.y) }
        onExited: Feel.dragEnd()
        onDropped: function (d) {
            var files = [], links = []
            for (var i = 0; i < (d.urls || []).length; i++) { var u = String(d.urls[i]); if (/^file:/i.test(u)) files.push(d.urls[i]); else if (/^https?:/i.test(u)) links.push(u) }
            if (!files.length && !links.length && d.hasText && /^https?:\/\/\S+$/i.test(String(d.text).trim())) links.push(String(d.text).trim())
            if (files.length) Store.attachFiles(files)
            links.forEach(function (l) { Store.fetchLink(l) })
            d.accepted = files.length + links.length > 0 }
        Rectangle { anchors.fill: parent; anchors.margins: 6; visible: drop.containsDrag; radius: Theme.rLg
            color: Theme.alpha(Theme.plate, 0.86); border.width: 1; border.color: Theme.datum
            Column { anchors.centerIn: parent; spacing: 8
                Icon { name: "paperclip"; size: 22; color: Theme.datum; anchors.horizontalCenter: parent.horizontalCenter }
                Txt { text: "Drop to attach"; font.weight: Theme.wSemi; anchors.horizontalCenter: parent.horizontalCenter }
                Txt { kind: "fine"; text: "Photos, PDFs, parts, meshes, scans, zips or a link"; anchors.horizontalCenter: parent.horizontalCenter } } }
    }
}
