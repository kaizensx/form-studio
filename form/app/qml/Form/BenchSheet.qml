import QtQuick
import QtQuick.Controls
import "F.js" as F

// The Bench, open (direction I, decision 5): the pane widened into all four chapters at once, over the stage. No tabs:
// every study, route and document of the open design is on one sheet, each with its state; a row that cannot run is
// dimmed and says what it needs. Filters by state, a find field ("/": Enter runs the first match that fits the design
// in front), stars that pin a row to the head of its chapter, and the selected row opened at the foot: an example
// picture (rendered by Form Studio from a bundled sample at build time: form/benchcards.py, scripts/bench_examples.py),
// Works on, You give, You get, Needs (with sizes), and the exact request Run makes. A row the design has nothing for
// has Start instead of Run: Home's composer, filled with a starter that makes a design it works on. A sheet is for reading, so its glass is denser than a pane's (80 % plate).
// Ctrl+B, the button in the top right or Esc close it.
Glass {
    id: bs
    objectName: "benchSheet"
    property bool on: false
    readonly property var b: Store.bench && Store.bench.project === Store.pid ? Store.bench : null
    readonly property var es: b ? b.entries : []
    function count(k) { return es.filter(function (e) { return k === "" ? e.state !== "n/a" : Store.benchClass(e) === k }).length }
    readonly property var sel: Store.benchSheetSel ? Store.benchEntry(Store.benchSheetSel) : null
    readonly property int cols: width >= 980 ? 4 : width >= 560 ? 2 : 1
    property string only: ""
    // list: the four columns of rows | tiles: the chapters tiled Analysis / Manufacturing / Documents (BenchTiles.qml)
    property string look: "list"
    onLookChanged: fl.contentY = 0
    radius: Theme.rPane
    opacity: on ? 1 : 0; visible: opacity > 0.01
    Behavior on opacity { NumberAnimation { duration: bs.on ? Theme.base : Theme.exit; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeMode } }
    // it opens from the pane: the sheet's left edge travels from the pane's to the stage's
    property real from: 0
    property real slide: on ? 0 : Theme.shift(Math.min(from, 220))
    Behavior on slide { NumberAnimation { duration: Theme.move(bs.on ? Theme.benchOpen : Theme.exit); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeMode } }
    transform: Translate { x: bs.slide }
    Rectangle { anchors.fill: parent; radius: bs.radius; color: Theme.alpha(Theme.plate1, bs.blurred ? 0.8 : 0.9) }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; hoverEnabled: true; onWheel: function (w) { w.accepted = true } }
    onOnChanged: { if (on) { Store.loadBench(); only = ""; Store.benchFind = ""; finder.text = ""; bs.forceActiveFocus() } }
    Keys.onEscapePressed: Store.benchOpen = false
    Shortcut { sequence: "/"; enabled: bs.on && !!bs.Window.window && !finder.input.activeFocus; onActivated: finder.input.forceActiveFocus() }

    Item { id: head; x: 28; y: 22; width: parent.width - 56; height: 40
        Txt { id: nm; kind: "h2"; text: "Bench"; anchors.verticalCenter: parent.verticalCenter }
        Txt { id: meta; visible: bs.width >= 700; anchors.left: nm.right; anchors.leftMargin: 14; anchors.baseline: nm.baseline; mono: true; font.pixelSize: 12; tone: 3; wrapMode: Text.NoWrap
            text: Store.project ? Store.project.name + " · " + F.pad(Store.project.head) : "" }
        Seg { id: filt; objectName: "benchFilter"; visible: bs.cols >= 2; anchors.left: meta.visible ? meta.right : nm.right; anchors.leftMargin: 24; anchors.verticalCenter: parent.verticalCenter
            model: [{ value: "", text: "All " + bs.count("") }, { value: "current", text: "Current " + bs.count("current") }, { value: "stale", text: "Stale " + bs.count("stale") },
                    { value: "never", text: "Not run " + bs.count("never") }, { value: "needs", text: (bs.width >= 1180 ? "Needs something " : "Needs ") + bs.count("needs") }]
            value: bs.only; onPicked: function (v) { bs.only = v } }
        Btn { id: close; objectName: "benchClose"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; kind: "quiet"; small: true; icon: "x"; tip: "Close the Bench"; keys: "Ctrl+B"
            onClicked: Store.benchOpen = false }
        Seg { id: lookSeg; objectName: "benchLook"; anchors.right: close.left; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; implicitHeight: 28
            model: [{ value: "list", text: "List", tip: "Four columns of rows" }, { value: "tiles", text: "Tiles", tip: "Each chapter tiled: Analysis, Manufacturing, Documents" }]
            value: bs.look; onPicked: function (v) { bs.look = v } }
        Field { id: finder; objectName: "benchFind"; visible: bs.cols >= 4; anchors.right: lookSeg.left; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; width: bs.width >= 1180 ? 220 : 136; height: 32
            placeholder: "Find a job   /"; onEdited: function (t) { Store.benchFind = t }
            onAccepted: function (t) { if (t.trim() !== "") Store.benchEnter(t) }
            // Esc (Main.qml) clears the find first, then closes the sheet
            Connections { target: Store; function onBenchFindChanged() { if (finder.text !== Store.benchFind) finder.text = Store.benchFind } } } }

    Flickable { id: fl; x: 20; y: 76; width: parent.width - 40; height: parent.height - y - foot.height - legend.height - 22 - 20
        contentHeight: (bs.look === "tiles" ? tiles.implicitHeight : grid.implicitHeight) + 8; clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { width: 6 }
        BenchTiles { id: tiles; visible: bs.look === "tiles"; x: 8; width: parent.width - 24; find: Store.benchFind; only: bs.only }
        // The chapters flow into columns (frame-fit). Four columns side by side when they are of a size; when one
        // chapter is less than half the longest (Design with three rows beside Check with thirteen), it stands under
        // the chapter that leaves the columns most even, when the stacked column still stands whole in the view.
        // In two columns each chapter goes under the shorter column. Chapters keep their order down each column.
        Item { id: grid; visible: bs.look === "list"; width: parent.width - 8
            readonly property int gapX: 14
            readonly property int gapY: 18
            readonly property var hs: { var o = [], m = rep.made; for (var i = 0; i < rep.count; i++) { var it = rep.itemAt(i); o.push(it ? it.height : 0) } return o }
            // the columns, each a list of chapter indexes
            readonly property var layout: {
                var h = hs, n = h.length
                if (n < 4) return [[0], [1], [2], [3]].slice(0, Math.max(1, n))
                if (bs.cols < 2) return [[0, 1, 2, 3]]
                if (bs.cols < 4) {                    // two columns: each chapter under the shorter one
                    var cs = [[], []], t = [0, 0]
                    for (var i = 0; i < n; i++) { var k = t[0] <= t[1] ? 0 : 1; cs[k].push(i); t[k] += h[i] + gapY }
                    return cs
                }
                var hi = Math.max.apply(null, h), lo = Math.min.apply(null, h), s = h.indexOf(lo)
                if (lo * 2 >= hi) return [[0], [1], [2], [3]]
                var best = -1, bestMax = 1e9
                for (var j = 0; j < n; j++) { if (j === s) continue; var m = Math.max(h[j] + gapY + lo, Math.max.apply(null, h.filter(function (x, q) { return q !== j && q !== s })))
                    if (m < bestMax) { bestMax = m; best = j } }
                // never at the cost of a row: stacked, the column must still stand whole in the view (or be no longer than
                // the longest chapter already is); else the four columns stay
                if (bestMax > Math.max(hi, fl.height - 8)) return [[0], [1], [2], [3]]
                var out = []
                for (var c = 0; c < n; c++) { if (c === s) continue; out.push(c === best ? [Math.min(c, s), Math.max(c, s)] : [c]) }
                return out.sort(function (a, b) { return a[0] - b[0] })
            }
            readonly property int ncol: layout.length
            readonly property real cw: Math.floor((width - (ncol - 1) * gapX) / ncol)
            readonly property var pos: { var p = [], tall = 0
                for (var c = 0; c < layout.length; c++) { var y = 0
                    for (var r = 0; r < layout[c].length; r++) { var i = layout[c][r]; p[i] = { x: c * (cw + gapX), y: y }; y += (hs[i] || 0) + gapY }
                    tall = Math.max(tall, y - gapY) }
                return { at: p, tall: tall } }
            implicitHeight: pos.tall; height: implicitHeight
            Repeater { id: rep; model: ["design", "check", "make", "document"]; property int made: 0; onItemAdded: made++; onItemRemoved: made++   // itemAt() readers depend on this
                Bench { required property string modelData; required property int index
                    x: grid.pos.at[index] ? grid.pos.at[index].x : 0; y: grid.pos.at[index] ? grid.pos.at[index].y : 0
                    objectName: "benchCol-" + modelData; chapter: modelData; sheet: true; width: grid.cw; find: Store.benchFind; only: bs.only
                    opacity: bs.on ? 1 : 0
                    Behavior on opacity { SequentialAnimation { PauseAnimation { duration: Theme.move(100 + index * 20) } NumberAnimation { duration: Theme.move(120) } } } } } } }

    // what the marks mean, once
    Row { id: legend; x: 28; anchors.bottom: foot.top; anchors.bottomMargin: 12; height: visible ? 20 : 0; spacing: 18; visible: bs.cols >= 2 && bs.height >= 520      // a short sheet keeps its rows
        Repeater { model: [["ok", "current for " + (bs.b ? F.pad(bs.b.head) : "the head")], ["stale", "stale: describes an older revision"], ["none", "not run"], ["dim", "dimmed: says what it needs"]]
            Row { required property var modelData; spacing: 7; opacity: modelData[0] === "dim" ? 0.6 : 1
                Rectangle { width: 6; height: 6; radius: 3; anchors.verticalCenter: parent.verticalCenter
                    color: modelData[0] === "ok" ? Theme.pass : "transparent"; border.width: modelData[0] === "ok" ? 0 : 1; border.color: modelData[0] === "stale" ? Theme.amber : Theme.ink3 }
                Txt { kind: "fine"; tone: 3; text: modelData[1]; anchors.verticalCenter: parent.verticalCenter; wrapMode: Text.NoWrap } } } }

    // the selected row, opened: the exact request, and the buttons
    Rectangle { id: foot; objectName: "benchFoot"; x: 28; width: parent.width - 56; anchors.bottom: parent.bottom; anchors.bottomMargin: 22
        height: bs.sel ? Math.max(84, fc.implicitHeight + 28, pic.visible ? pic.height + 28 : 0) : 0; visible: !!bs.sel; radius: 14; color: Theme.alpha(Theme.lineBase, Theme.dark ? 0.045 : 0.035); border.color: Theme.rule
        readonly property bool off: !!bs.sel && (bs.sel.state === "unavailable" || bs.sel.state === "n/a")
        readonly property var card: bs.sel && bs.sel.card ? bs.sel.card : null
        readonly property var step: bs.sel ? Store.benchStep(bs.sel) : null
        readonly property var ex: card && card.example ? card.example : null
        // the example: a picture Form Studio rendered from a bundled sample (never a stock image), with what it shows
        Rectangle { id: pic; objectName: "benchExample"; x: 14; y: 14; visible: !!foot.ex && bs.width >= 760
            width: 180; height: 110 + capT.implicitHeight + 6; radius: 10; color: "transparent"
            Rectangle { width: parent.width; height: 110; radius: 10; clip: true; color: Theme.plate2; border.color: Theme.rule
                RoundImage { anchors.fill: parent; anchors.margins: 1; radius: 9
                    source: foot.ex ? Qt.resolvedUrl("../../assets/" + foot.ex.image) : "" } }
            Txt { id: capT; y: 116; width: parent.width; kind: "fine"; tone: 3; maximumLineCount: 3; elide: Text.ElideRight
                text: foot.ex ? (foot.ex.result ? "Example result: " : "") + foot.ex.caption : "" } }
        Column { id: fc; x: pic.visible ? pic.x + pic.width + 16 : 16; y: 14; width: parent.width - x - 16 - fb.width - 16; spacing: 6
            Item { width: parent.width; height: 16
                Txt { id: fl1; mono: true; font.pixelSize: 11; font.weight: Theme.wMedium; font.letterSpacing: 1.0; font.capitalization: Font.AllUppercase; tone: 2; text: bs.sel ? bs.sel.label : ""; wrapMode: Text.NoWrap }
                Txt { anchors.left: fl1.right; anchors.leftMargin: 12; anchors.baseline: fl1.baseline; mono: true; font.pixelSize: 11; tone: 3; wrapMode: Text.NoWrap
                    text: !bs.sel ? "" : [Store.benchSays(bs.sel), bs.sel.by === "agent" ? "uses your agent" : bs.sel.by === "person" ? "only you" : "", bs.sel.heavy ? "takes minutes" : "",
                                          bs.sel.headline && bs.sel.state !== "never" ? bs.sel.headline + " " + bs.sel.evidence : ""].filter(function (x) { return x !== "" }).join(" · ") } }
            Txt { width: parent.width; tone: 2; text: bs.sel ? (foot.off ? "Needs: " + (bs.sel.why || "") + ". " : "") + (bs.sel.doc || "") : "" }
            // nothing for it to work on yet (no stack, no lattice, no scan): what it needs, in place of a Run
            Txt { objectName: "benchFootWhy"; visible: text !== ""; width: parent.width; color: Theme.strong(Theme.amber)
                text: bs.sel && !foot.off && foot.step && foot.step.kind === "none" ? foot.step.why || "" : "" }
            // Works on · You give · You get · Needs, with sizes (form/benchcards.py)
            Column { objectName: "benchFacts"; visible: !!foot.card; spacing: 3; width: parent.width
                Repeater { model: foot.card ? [["Works on", foot.card.works_on], ["You give", foot.card.you_give], ["You get", foot.card.you_get],
                                                ["Needs", foot.card.needs.map(function (n) { return n.label + (n.size ? " (" + n.size + ")" : "") }).join(" · ")]] : []
                    Row { required property var modelData; required property int index
                        objectName: "benchFact" + index
                        spacing: 10
                        Txt { width: 64; kind: "fine"; tone: 3; text: modelData[0]; wrapMode: Text.NoWrap }
                        Txt { width: fc.width - 74; kind: "fine"; color: Theme.ink; wrapMode: Text.WordWrap; text: modelData[1] } } } }
            Txt { objectName: "benchFootRequest"; visible: text !== ""; width: parent.width; mono: true; font.pixelSize: 11; tone: 3; wrapMode: Text.WrapAnywhere
                text: bs.sel && !foot.off ? Store.benchRequest(bs.sel).split("\n")[0] : "" } }
        Row { id: fb; anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; spacing: 8
            Btn { objectName: "benchFootRun"; kind: "primary"; visible: !!bs.sel && (!foot.off || !!foot.step && foot.step.kind !== "start") && !(foot.step && foot.step.kind === "none") && bs.sel.state !== "running"
                text: !bs.sel ? "" : foot.step ? foot.step.label || "Run" : bs.sel.by === "agent" ? "Ask your agent" : bs.sel.by === "person" ? "Go to the release" : bs.sel.state === "current" ? "Run again" : "Run"
                // a step that is done on the part or in Settings (a setup, an install) closes the sheet first
                onClicked: { var e = bs.sel; if (e.by !== "engine" || foot.step) Store.benchOpen = false; Store.benchAct(e) } }
            Btn { objectName: "benchFootStart"; kind: "primary"; visible: !!bs.sel && bs.sel.state === "n/a" && !!bs.sel.start; text: "Start"
                tip: bs.sel && bs.sel.start ? "Opens a new design with this written for you: “" + bs.sel.start.text + "”" : ""
                onClicked: Store.benchStart(bs.sel) }
            Btn { objectName: "benchFootStar"; kind: "quiet"; small: true; icon: "star"; visible: !!bs.sel && bs.sel.state !== "n/a"
                active: !!bs.sel && Store.benchStarred(bs.sel.id); tip: bs.sel && Store.benchStarred(bs.sel.id) ? "Unstar" : "Star: lead the chapter, and in the ribbon's More"
                onClicked: Store.benchStar(bs.sel.id) }
            Btn { kind: "quiet"; visible: !!bs.sel && bs.sel.state === "running"; busy: true; text: "Running…"; enabled: false }
            Btn { objectName: "benchFootOpen"; visible: !!bs.sel; text: "Open in " + (bs.sel ? ({ design: "Design", check: "Check", make: "Make", document: "Document" })[Store.benchChapter(bs.sel)] : "")
                onClicked: { var e = bs.sel, ch = Store.benchChapter(e); Store.benchOpen = false; Store.setStage(Store.benchModeOf(ch)); if (ch !== "design" || Results.draws(e)) Store.benchPick(ch, e); else Store.openStudy(e) } } } }
}
