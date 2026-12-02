import QtQuick

// The tools of the mode you are in, labelled and grouped, in one slim band of glass at the head of the stage
// (docs/design/directions/i/IA.md, "Built so far": the pro frame). Each group has a caption lettered like a
// drawing's; each tool an icon and its label. Nothing ever wraps: when the stage is narrow the groups give up their
// labels one by one from the right (icons only, the label in the tooltip), the tools used least move into More, the
// captions go, and only then does the first group lose its labels (see `plan`). The band ends with Hide, which folds it
// toward its own right end (remembered): a small capsule on the same row, its right edge on the capsules' above, with
// the four universal tools, More (every tool of the mode, by group) and Show; the glass narrows to it and widens back.
//
// Its width (owner-fix-1): one width in every mode, the widest mode's natural width with up to `spreadMax` more at each
// rule, never wider than its band, and centred in the band. Inside it every mode's groups are distributed evenly: the
// room the mode does not use is shared by all the rules, the one before Hide included, so the gaps between the groups
// and before Hide are equal (within a pixel) and there is never an empty stretch before Hide. The first group (the
// four universal tools) starts at the left end in every mode, so it never moves when the mode changes.
// Captions, icons and labels stand on one centre line: an icon's middle, and the middle of a word's capital letters.
//
//   groups  [{ id, caption, tools: [{ id, icon, label, keys, hint }] }], already cut to what this design can use
//   host    toolState(id) -> { active, marked, enabled, toggle, label, hint }; toolRun(id)
Glass {
    id: rb
    objectName: "toolRibbon"
    property var groups: []
    property Item host: null
    // the band it stands in: from the conversation's column (or the folded rail) to the view cube. It is centred in
    // it, and when the band has room to spare its groups stand further apart (up to 16 px more at each rule).
    property real bandL: 0
    property real bandR: 800
    readonly property real maxWidth: Math.max(200, bandR - bandL)
    property string modeKey: ""                // the mode: the tools cross-fade when it changes
    property var pinned: []                    // Bench rows starred (Store.benchStarredEntries): listed in More, after the tools
    signal hideAsked()
    signal showAsked()
    // Folded (Workspace: the eye, remembered): the band narrows toward its right end, to `foldW`, on the same row.
    // `_f` is the state drawn; it follows `folded` in onFoldedChanged so the block's own glide stays off for a fold
    // (the glass's width is what moves), and so a plan and its block width always change together.
    property bool folded: false
    property bool _f: false
    property bool _flip: false
    onFoldedChanged: { _flip = true; _glide = settled && !Theme.reduced; _f = folded; _flip = false; if (!foldGlide.running) _glide = false; if (settled && !Theme.reduced) fadeIn.restart() }
    height: 40; radius: 20

    // ── how much fits: labels, then captions, then More ──
    FontMetrics { id: fmLabel; font.family: Theme.sans; font.pixelSize: 12; font.weight: Theme.wMedium }
    FontMetrics { id: fmCap; font.family: Theme.mono; font.pixelSize: Theme.tCap; font.weight: Theme.wMedium; font.letterSpacing: 1.1; font.capitalization: Font.AllUppercase }
    readonly property int pad: 4
    readonly property int sp: 2               // between tools
    readonly property int sepBase: 17         // a group's rule and the room either side of it, at its narrowest
    readonly property int tail: 32 + sepBase  // Hide and the rule before it
    readonly property int spreadMax: 24       // the most each rule may grow when the band has room to spare
    // the middle of a capital letter above the baseline, for the captions' and the labels' fonts: a word stands with
    // that middle on the band's centre line, as the icons do
    readonly property real capMidCap: -fmCap.tightBoundingRect("H").y - fmCap.tightBoundingRect("H").height / 2
    readonly property real capMidLabel: -fmLabel.tightBoundingRect("H").y - fmLabel.tightBoundingRect("H").height / 2
    // a tool's width with its label: the label it shows now (a switch says "Hide dimensions"), as RibbonBtn draws it
    function _full(t) { var s = rb.host ? rb.host.toolState(t.id) : null; return Math.ceil(fmLabel.advanceWidth((s && s.label) || t.label)) + 44 }
    function _capW(g) { if (!g.caption) return 0; return Math.ceil(fmCap.advanceWidth(g.caption.toUpperCase()) + 1.1 * g.caption.length) + 10 }
    function _width(gs, compact, caps, shown, more) {
        var w = 2 * pad + tail, n = 0
        for (var i = 0; i < gs.length; i++) {
            var k = shown[i]
            if (!k.length) continue
            if (n) w += sepBase
            n++
            if (caps) w += _capW(gs[i])
            for (var j = 0; j < k.length; j++) w += (compact[i] ? 32 : _full(k[j])) + (j ? sp : 0)
        }
        if (more) w += (n ? sepBase : 0) + 32
        return w
    }
    // In this order, until it fits: the groups after the first give up their labels, from the right; the tools used
    // least (`extra` in ToolSet.js: sweep, loft, rib, mirror, draft, split, move face, the planes) go into More, from
    // the end; the captions go; the first group gives up its labels; then the last tools go into More. A `fixed` group (the four tools of every
    // mode, first) is icons only from the start and never gives a tool to More.
    readonly property var plan: planFor(groups)
    function planFor(list) {
        var gs = list || [], room = maxWidth, n = gs.length
        var compact = gs.map(function (g) { return !!g.fixed }), shown = gs.map(function (g) { return g.tools.slice() })
        var f0 = n && gs[0].fixed ? 1 : 0
        var caps = true, more = []
        function fits() { return rb._width(gs, compact, caps, shown, more.length > 0 || rb.pinned.length > 0) <= room }
        function out(i, j) { more.push({ group: gs[i].caption, gi: i, ti: gs[i].tools.indexOf(shown[i][j]), tool: shown[i][j] }); shown[i].splice(j, 1) }
        for (var i = n - 1; i >= f0 + 1 && !fits(); i--) compact[i] = true
        for (var g = n - 1; g >= f0 && !fits(); g--)
            for (var j = shown[g].length - 1; j >= 0 && !fits(); j--) if (shown[g][j].extra) out(g, j)
        if (!fits()) caps = false
        if (!fits() && n > f0) compact[f0] = true
        for (var q = n - 1; q >= f0 && !fits(); q--)
            while (shown[q].length && !fits()) out(q, shown[q].length - 1)
        more.sort(function (x, y) { return x.gi - y.gi || x.ti - y.ti })
        var r = 0
        for (var k = 0; k < shown.length; k++) if (shown[k].length) r++
        r = Math.max(0, r - 1) + (more.length || rb.pinned.length ? 1 : 0) + 1      // the rules: between groups, before More, before Hide
        var nat = Math.min(room, rb._width(gs, compact, caps, shown, more.length > 0 || rb.pinned.length > 0))
        return { compact: compact, caps: caps, shown: shown, more: more, rules: r, natural: nat }
    }
    // Folded: the four universal tools (icons), More with every other tool of the mode by group (and the starred
    // rows), Show. Nothing else; its width is what that draws.
    readonly property var foldPlan: {
        var gs = groups || [], n = gs.length, f0 = n && gs[0].fixed ? 1 : 0, more = []
        var shown = gs.map(function (g, i) { return i < f0 ? g.tools.slice() : [] })
        for (var i = f0; i < n; i++) for (var j = 0; j < gs[i].tools.length; j++) more.push({ group: gs[i].caption, gi: i, ti: j, tool: gs[i].tools[j] })
        var compact = gs.map(function () { return true }), hasMore = more.length > 0 || rb.pinned.length > 0
        var w = rb._width(gs, compact, false, shown, hasMore)
        return { compact: compact, caps: false, shown: shown, more: more, rules: Math.max(0, f0 - 1) + (hasMore ? 1 : 0) + 1, natural: w }
    }
    readonly property int foldW: Math.round(Math.min(maxWidth, foldPlan.natural))
    // the plan drawn now: the band's, or the folded capsule's
    readonly property var cur: _f ? foldPlan : plan
    // the ribbon is one width in every mode (the widest mode's, each rule grown by up to spreadMax), so it stands in one
    // place and the four tools of every mode never move when the mode changes
    property var peers: []                    // every mode's groups (Workspace.ribbonPeers); [] = this mode alone
    readonly property real slot: {
        var ps = peers && peers.length ? peers : [groups], s = 0
        for (var i = 0; i < ps.length; i++) { var p = i === 0 && !(peers && peers.length) ? plan : planFor(ps[i]); s = Math.max(s, p.natural + p.rules * spreadMax) }
        return Math.min(maxWidth, Math.max(s, plan.natural))
    }
    readonly property real natural: plan.natural
    readonly property int rules: cur.rules
    // The glass spans its whole band (the window's gutters, owner-fix-1: the second row of the frame); the tools stand
    // in a block of `slot` width centred in it, one width in every mode, so the four never move.
    property int blockW: Math.round(_f ? foldW : slot)
    // the band: centred in the glass; folded: at its right end, where Hide was, so it never moves while the glass
    // narrows to it
    readonly property int blockX: _f ? width - blockW : Math.round((width - blockW) / 2)
    // the glass: the whole row, or the folded capsule at the row's right end (x follows: the right edge never moves).
    // It glides between the two with the drawer's easing; the tools fade in as it lands (ribbonFold journey).
    width: Math.round(_f ? foldW : maxWidth)
    x: Math.round(bandR - width)
    // (only for a fold: a window resized moves the band at once, as before)
    property bool _glide: false
    Behavior on width { enabled: rb._glide; NumberAnimation { id: foldGlide; duration: 320; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeDrawer
        onRunningChanged: if (!running) rb._glide = false } }
    // The room this mode leaves in the block, shared evenly by its rules (the first rules take the odd pixels). It is
    // measured on what is drawn (each group's caption and tools, More), not on the plan's estimate, so a label a pixel
    // wider than its estimate never piles up before Hide.
    // _made: a group made later than the count says (the workspace is built a slice per frame, form/app/incubate.py,
    // and itemAt() is no dependency of its own) counts again when it arrives
    property int _made: 0
    readonly property real bodies: {
        var w = 0, n = groupRep.count, made = _made
        for (var i = 0; i < n; i++) { var g = groupRep.itemAt(i); if (g && g.visible) w += g.bodyW }
        return w + (moreBtn.visible ? moreBtn.width : 0)
    }
    readonly property int free: Math.max(0, blockW - 2 * pad - 32 - Math.round(bodies))
    readonly property int extra: Math.max(0, free - rules * sepBase)
    // A sparse mode does not scatter (owner-fix-1): a gap between the mode's groups grows to capGap at most; then the
    // four universal tools stay at the left end, Hide at the right, and the mode's groups stand together in the middle
    // of the room between them (the first rule and the one before Hide take the rest, half each).
    readonly property int capGap: 44
    readonly property bool capped: rules > 2 && Math.floor(free / rules) > capGap
    readonly property int sideW: capped ? Math.floor((free - (rules - 2) * capGap) / 2) : 0
    function sepAt(k) {
        if (capped) return k === 0 ? sideW : capGap
        return rules > 0 ? Math.floor(free / rules) + (k < free % rules ? 1 : 0) : sepBase
    }
    readonly property int spread: rules ? Math.floor(extra / rules) : 0
    Behavior on blockW { enabled: rb.settled && !rb._flip; NumberAnimation { duration: Theme.move(Theme.base); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
    property bool settled: false
    Component.onCompleted: { _f = folded; Qt.callLater(function () { rb.settled = true }) }

    // the mode changed: the new tools fade in where the old ones stood (180 ms, as the dock)
    onModeKeyChanged: if (settled && !Theme.reduced) fadeIn.restart()
    NumberAnimation { id: fadeIn; target: body; property: "opacity"; from: 0; to: 1; duration: Theme.base; easing.type: Easing.OutCubic }

    // While the glass widens, the full band's tools stand in it as they will at rest; they are cut at the glass's ends
    // and come in over the last part of the glide, so no tool shows outside the capsule.
    Item {
        id: clipper; objectName: "ribbonClip"; anchors.fill: parent; clip: rb.width < rb.maxWidth - 0.5
        opacity: rb._f || rb.maxWidth - rb.foldW < 1 ? 1 : Math.max(0, Math.min(1, ((rb.width - rb.foldW) / (rb.maxWidth - rb.foldW) - 0.55) / 0.45))
    Item {
        id: body; objectName: "ribbonBody"; x: rb.blockX; width: rb.blockW; height: parent.height; clip: true
        Row {
            id: row; x: rb.pad; height: parent.height; spacing: 0
            Repeater {
                id: groupRep
                model: rb.groups
                onItemAdded: rb._made++
                onItemRemoved: rb._made++
                Row {
                    id: grp
                    // what it draws besides its rule: the caption and the tools
                    readonly property real bodyW: (capItem.visible ? capItem.width : 0) + toolRow.width
                    required property var modelData
                    required property int index
                    readonly property var tools: rb.cur.shown[index] || []
                    // how many shown groups stand before this one: its rule is that one (the first has none)
                    readonly property int before: { var n = 0; for (var i = 0; i < index; i++) if ((rb.cur.shown[i] || []).length) n++; return n }
                    readonly property bool first: before === 0
                    objectName: "ribbonGroup-" + modelData.id
                    visible: tools.length > 0
                    height: parent.height; spacing: 0
                    Item { objectName: "ribbonRule-" + grp.modelData.id; visible: !grp.first; width: rb.sepAt(grp.before - 1); height: parent.height
                        Rectangle { x: Math.floor(parent.width / 2); anchors.verticalCenter: parent.verticalCenter; width: 1; height: 20; color: Theme.rule } }
                    Item { id: capItem; visible: rb.cur.caps && !!grp.modelData.caption; width: rb._capW(grp.modelData); height: parent.height
                        Txt { objectName: "ribbonCaption-" + grp.modelData.id; kind: "cap"; text: grp.modelData.caption; x: 6
                            // the middle of its capitals on the band's centre line, where the icons' middles are
                            readonly property real capMid: baselineOffset - rb.capMidCap
                            y: Math.round(parent.height / 2 - capMid); wrapMode: Text.NoWrap } }
                    Row {
                        id: toolRow; spacing: rb.sp; anchors.verticalCenter: parent.verticalCenter
                        Repeater {
                            model: grp.tools
                            RibbonBtn { tipTo: rb
                                required property var modelData
                                readonly property var st: rb.host ? rb.host.toolState(modelData.id) : ({})
                                objectName: "ribbon-" + modelData.id
                                icon: modelData.icon; label: st.label || modelData.label; keys: modelData.keys || ""
                                hint: st.hint !== undefined ? st.hint : (modelData.hint || "")
                                compact: !!rb.cur.compact[grp.index]
                                active: !!st.active; marked: !!st.marked; toggle: !!st.toggle; can: st.enabled !== false
                                onRefused: Store.toast(label + " is not available now", hint || "")
                                onClicked: if (rb.host) rb.host.toolRun(modelData.id)
                            }
                        }
                    }
                }
            }
            // More: the tools that did not fit, by group
            Item { objectName: "ribbonRule-more"; visible: rb.cur.more.length > 0 || rb.pinned.length > 0; width: rb.sepAt(rb.rules - 2); height: parent.height
                Rectangle { x: Math.floor(parent.width / 2); anchors.verticalCenter: parent.verticalCenter; width: 1; height: 20; color: Theme.rule } }
            RibbonBtn {
                id: moreBtn; objectName: "ribbonMore"; tipTo: rb; visible: rb.cur.more.length > 0 || rb.pinned.length > 0; anchors.verticalCenter: parent.verticalCenter
                icon: "ellipsis"; label: "More"; compact: true; hint: rb.cur.more.map(function (m) { return m.tool.label }).concat(rb.pinned.map(function (e) { return e.label })).join(", ")
                active: moreMenu.opened
                marked: { if (!rb.host) return false; for (var i = 0; i < rb.cur.more.length; i++) if (rb.host.toolState(rb.cur.more[i].tool.id).active) return true; return false }
                onClicked: moreMenu.opened ? moreMenu.close() : moreMenu.open()
                PopMenu { id: moreMenu; y: moreBtn.height + 10; x: Math.min(0, rb.width - moreBtn.mapToItem(rb, 0, 0).x - width); width: 240
                    model: {
                        var out = [], last = ""
                        for (var i = 0; i < rb.cur.more.length; i++) {
                            var m = rb.cur.more[i], s = rb.host ? rb.host.toolState(m.tool.id) : ({})
                            if (last && m.group !== last) out.push({ sep: true })
                            last = m.group
                            out.push({ name: "ribbonMore-" + m.tool.id, icon: m.tool.icon, text: s.label || m.tool.label, keys: m.tool.keys || "",
                                       enabled: s.enabled !== false, checked: !!s.active, run: (function (id) { return function () { rb.host.toolRun(id) } })(m.tool.id) })
                        }
                        // the Bench rows starred: each opens its row in its chapter, as its tool would
                        if (rb.pinned.length) {
                            if (out.length) out.push({ sep: true })
                            for (var k = 0; k < rb.pinned.length; k++) {
                                var e = rb.pinned[k]
                                out.push({ name: "ribbonStar-" + e.id, icon: "star", text: e.label, keys: "", enabled: true, checked: false,
                                           run: (function (en) { return function () { var ch = Store.benchChapter(en); if (Store.mode !== Store.benchModeOf(ch)) Store.setStage(Store.benchModeOf(ch)); Store.benchPick(ch, en) } })(e) })
                            }
                        }
                        return out
                    } }
            }
        }
        // the rule before Hide, in the middle of the room between the last tool and Hide (the same room as every
        // other rule, give or take a pixel of the labels' rounding)
        Item { objectName: "ribbonRule-hide"; x: row.x + row.width; width: Math.max(0, hideBtn.x - x); height: parent.height
            Rectangle { x: Math.floor(parent.width / 2); anchors.verticalCenter: parent.verticalCenter; width: 1; height: 20; color: Theme.rule } }
        // Hide: the band folds toward its right end; folded, the same button unfolds it
        RibbonBtn {
            id: hideBtn; objectName: "ribbonHide"; tipTo: rb; anchors.right: parent.right; anchors.rightMargin: rb.pad; anchors.verticalCenter: parent.verticalCenter
            icon: rb._f ? "eye" : "eye_off"; label: rb._f ? "Show tools" : "Hide tools"; compact: true
            hint: rb._f ? "Unfold the tools across the row: every tool of the mode, labelled and grouped."
                        : "Fold the tools into a small capsule at this row’s right end: the four tools, and the rest under More."
            onClicked: rb._f ? rb.showAsked() : rb.hideAsked()
        }
    }
    }

    // ── the tooltip of the tool under the pointer: under the band, its key beside the name ──
    // The first waits for the pointer to rest; moving along the band the next ones show at once (as in the dock).
    property Item tipBtn: null
    function tipFor(btn, on) {
        if (on) { tipBtn = btn; tipCool.stop(); if (tip.on) return; tipRest.restart() }
        else if (tipBtn === btn) { tipRest.stop(); if (tip.on) tipCool.restart(); tip.on = false; tipBtn = null }
    }
    Timer { id: tipRest; interval: Ws.tipWarm ? 0 : 380; onTriggered: { tip.on = true; Ws.tipWarm = true } }
    Timer { id: tipCool; interval: 420; onTriggered: Ws.tipWarm = false }
    Rectangle {
        id: tip; objectName: "ribbonTip"
        property bool on: false
        readonly property real cx: rb.tipBtn ? rb.tipBtn.mapToItem(rb, rb.tipBtn.width / 2, 0).x : 0
        x: Math.round(Math.max(0, Math.min(rb.width - width, cx - width / 2))); y: rb.height + 8; z: 20
        width: Math.min(tc.implicitWidth + 22, 320); height: tc.implicitHeight + 14; radius: Theme.rMd
        color: Theme.plate3; border.color: Theme.rule2
        visible: on && !!rb.tipBtn
        Column { id: tc; x: 11; y: 7; spacing: 2
            Row { spacing: 8
                Txt { text: rb.tipBtn ? rb.tipBtn.label : ""; font.pixelSize: 12; font.weight: Theme.wSemi; wrapMode: Text.NoWrap }
                Kbd { visible: !!rb.tipBtn && rb.tipBtn.keys !== ""; keys: rb.tipBtn ? rb.tipBtn.keys : ""; quiet: true; anchors.verticalCenter: parent.verticalCenter } }
            Txt { visible: !!rb.tipBtn && rb.tipBtn.hint !== ""; text: rb.tipBtn ? rb.tipBtn.hint : ""; kind: "fine"; tone: 2
                width: Math.min(implicitWidth, 298) } }
    }
}
