import QtQuick
import FormNative
import "DesignSteps.js" as DS

// A run of tool calls, folded into one tidy group: "7 steps". A step that changes the design (a new design, a code
// rewrite, a commit) is a compact card: an icon, one sentence, and the 64 px picture of the render the agent took of
// it, which opens large. A render on its own is the same card. The rest are one-line rows that unfold on click.
// A step that failed opens by itself into a small card that says what failed in the engine's own sentence. Retry
// runs that one call again with the arguments it had (Store.retryStep: the engine kept them), not the message; a
// call whose arguments were not kept, or one that may not be repeated, offers no Retry.
//
// The rows are kept in a model that is brought up to date in place: a step the agent takes is added under the ones
// already there, which stay as they are. (As a plain list every new call made all the rows again, and each one's
// picture and entrance with it: the group flickered for as long as the agent worked.)
Column {
    id: sg
    property var steps: []                 // [{ id, tool, input, ts, retry, again }]
    property bool running: false           // this group is still being added to
    property bool expanded: false
    signal toggle()
    spacing: 2

    function res(s) { return Store.chatTools[s.id] || null }
    function arg(s, key) { var m = new RegExp("(?:^| )" + key + "=(\\S+)").exec(s.input || ""); return m ? m[1] : "" }
    // the steps worth a sentence: [icon, text]
    function rich(s) {
        switch (s.tool) {
        case "create_design": return ["cuboid", "Wrote a new design"]
        case "create_project": return ["cuboid", "Started a design from a building block"]
        case "update_design": return ["pencil_ruler", "Rewrote the design code"]
        case "commit_change": return ["git_commit_horizontal", "Committed a revision"]
        case "render": return ["eye", "Looked at the " + (arg(s, "view") || "iso").replace("_", " ") + " view" + (arg(s, "highlight") ? ", " + arg(s, "highlight") : "")]
        case "render_photo": return ["camera", "Rendered an illustration in Blender"]
        case "import_reference": return ["box", "Imported a reference part"]
        case "read_document": return ["file_text", "Read a document"]
        case "Read": return ["paperclip", "Looked at an attached file"]
        case "WebSearch": case "web_search": return ["search", "Searched the web"]
        case "ask_user": return ["message_square", "Asked you a question"]
        case "run_pipeline": return ["play", "Ran the pipeline"]
        }
        return null
    }
    // a failed call's text as a person reads it: the engine's sentence without the tool layer's preamble, and the
    // hint that came with it on a line of its own
    function why(text) {
        var t = String(text || "").replace(/^Error executing tool [A-Za-z0-9_]+:\s*/, ""), i = t.indexOf("\nHint:")
        return [(i >= 0 ? t.slice(0, i) : t).trim(), i >= 0 ? t.slice(i + 6).replace(/\s+/g, " ").trim() : ""]
    }
    readonly property int failed: steps.filter(function (s) { var r = sg.res(s); return r && !r.ok }).length
    function changes(s) { return s.tool === "create_design" || s.tool === "create_project" || s.tool === "update_design" || s.tool === "commit_change" }
    function pic(s) { var r = sg.res(s); return r && r.ok && r.img ? r.img : null }
    // The picture of a change is the first render taken after it, before the next change. That render is then part
    // of the card and does not get a row of its own while the group is folded.
    readonly property var plan: {
        var own = {}, taken = {}
        for (var i = 0; i < steps.length; i++) {
            if (!sg.changes(steps[i])) continue
            for (var j = i + 1; j < steps.length && !sg.changes(steps[j]); j++)
                if (steps[j].tool === "render" && sg.pic(steps[j])) { own[steps[i].id] = steps[j]; taken[steps[j].id] = true; break }
        }
        return { own: own, taken: taken }
    }
    readonly property var shown: steps.filter(function (s, i) {
        if (sg.expanded) return true
        var r = sg.res(s)
        if (sg.plan.taken[s.id]) return false
        return !!sg.rich(s) || (r && !r.ok) || s.again || (!r && (sg.running || s.again) && i === sg.steps.length - 1)
    })
    // the rows on screen, kept in step with `shown`: a row that is still wanted is left alone
    property bool ready: false
    ListModel { id: rows }
    function syncRows() {
        var want = sg.shown, now = sg.ready ? Date.now() : 0
        for (var i = 0; i < want.length; i++) {
            var j = JSON.stringify(want[i])
            if (i >= rows.count) rows.append({ sid: String(want[i].id), j: j, born: now })
            else if (rows.get(i).j !== j) rows.set(i, { sid: String(want[i].id), j: j, born: rows.get(i).sid === String(want[i].id) ? rows.get(i).born : now })
        }
        while (rows.count > want.length) rows.remove(rows.count - 1)
    }
    onShownChanged: syncRows()
    Component.onCompleted: { syncRows(); ready = true }

    // header
    Item {
        id: hd; objectName: "stepHeader"; width: sg.width; height: 24
        Accessible.role: Accessible.Button
        Accessible.name: sg.steps.length + (sg.steps.length === 1 ? " step" : " steps") + (sg.failed ? ", " + sg.failed + " failed" : "") + (sg.expanded ? ", unfolded" : ", folded")
        Accessible.onPressAction: sg.toggle()
        Rectangle { anchors.fill: parent; radius: Theme.rXs; color: hm.pressed ? Theme.washPress : hm.containsMouse ? Theme.washHover : "transparent"; Behavior on color { Tint {} } }
        Icon { x: 2; name: "chevron_right"; size: 13; color: hm.containsMouse ? Theme.ink2 : Theme.ink3; anchors.verticalCenter: parent.verticalCenter
            rotation: sg.expanded ? 90 : 0; Behavior on rotation { Glide { duration: Theme.move(Theme.ui) } } }
        Row { x: 20; spacing: 8; anchors.verticalCenter: parent.verticalCenter
            Txt { kind: "fine"; tone: 2; font.weight: 550; count: true; text: sg.steps.length + (sg.steps.length === 1 ? " step" : " steps") }
            Txt { kind: "fine"; visible: sg.failed > 0; color: Theme.signal; text: sg.failed + " failed" }
            Txt { kind: "fine"; tone: 4; visible: !sg.expanded && sg.shown.length < sg.steps.length; text: (sg.steps.length - sg.shown.length) + " folded" } }
        MouseArea { id: hm; anchors.fill: parent; hoverEnabled: true; onClicked: sg.toggle() }
    }
    Repeater {
        model: rows
        Column {
            id: st
            required property string j
            required property real born
            required property int index
            readonly property var step: JSON.parse(j)
            readonly property var r: sg.res(step)
            readonly property var how: sg.rich(step)
            readonly property bool bad: !!st.r && !st.r.ok
            // the step's words and its mark come from one field, its result: done says what it did, under way what it is
            // doing (DesignSteps.js, the Designing screen's own sentences), with the spinner
            readonly property bool done: !!st.r
            readonly property string says: !st.how ? "" : st.done ? st.how[1] : DS.say(st.step.tool)
            // the render whose picture this step shows: its own, or the one taken of the change it made
            readonly property var shot: sg.pic(step) ? step : (sg.plan.own[step.id] || null)
            readonly property var img: shot ? sg.pic(shot) : null
            readonly property bool card: (!st.r || st.r.ok) && !!st.how && (sg.changes(step) || !!st.img)
            readonly property string imgUrl: img ? Bridge.baseUrl + "/api/conversations/render/" + img.project + "/" + img.file : ""
            readonly property string elapsed: { var t = (Store.chatSeconds, Date.now() / 1000 - (step.ts || 0))
                return st.r || !sg.running || !step.ts || t < 3 ? "" : t < 90 ? Math.round(t) + " s" : Math.floor(t / 60) + " min " + Math.round(t % 60) + " s" }
            width: sg.width; spacing: 4
            topPadding: card || bad ? 3 : 0; bottomPadding: card || bad ? 3 : 0
            // a step the agent just took, or one unfolded by hand, fades in where it lands, a beat after the one above;
            // one that is simply made again (scrolled back to) is there
            opacity: 0; transform: Translate { id: stIn; y: Theme.shift(-4) }
            Component.onCompleted: { if (born > 0 && Date.now() - born < 600) stArrive.start(); else { opacity = 1; stIn.y = 0 } }
            SequentialAnimation { id: stArrive
                PauseAnimation { duration: Math.max(0, Math.min(st.index, 10)) * (Theme.stagger / 2) }
                ParallelAnimation { Glide { target: st; property: "opacity"; to: 1; duration: Theme.ui }
                    Glide { target: stIn; property: "y"; to: 0; duration: Theme.move(Theme.ui) } } }
            // ── a change to the design, or a look at it: the compact card ──
            Rectangle {
                id: cd; objectName: "stepCard"; visible: st.card
                width: parent.width; height: visible ? (st.img ? 80 : 44) : 0; radius: Theme.rMd + 2
                color: Theme.dark ? Theme.alpha(Theme.lineBase, ch.hovered ? 0.06 : 0.04) : Theme.alpha(Theme.plate3, ch.hovered ? 0.85 : 0.6); border.color: ch.hovered ? Theme.rule2 : Theme.rule
                Behavior on color { Tint {} } Behavior on border.color { Tint {} }
                Rectangle { id: tile; x: 8; y: 8; width: 28; height: 28; radius: Theme.rSm - 2; color: Theme.washOn
                    Icon { anchors.centerIn: parent; size: 14; visible: !!st.r; name: st.how ? st.how[0] : "check"; color: Theme.ink2 }
                    Spinner { objectName: "stepCardSpinner"; anchors.centerIn: parent; size: 13; visible: !st.done && sg.running; color: Theme.datum } }
                Column { x: 46; width: parent.width - 46 - (st.img ? 80 : 10) - (el.visible ? el.width + 8 : 0); spacing: 2
                    y: st.img ? 10 : Math.round((parent.height - height) / 2)
                    Txt { width: parent.width; font.weight: Theme.wMedium; maximumLineCount: st.img ? 2 : 1; elide: Text.ElideRight; lineHeight: 1.25
                        objectName: "stepCardText"; wrapMode: st.img ? Text.WordWrap : Text.NoWrap; text: st.says }
                    Txt { width: parent.width; visible: st.img || sg.expanded; mono: true; font.pixelSize: Theme.tCap; tone: 3; elide: Text.ElideRight; wrapMode: Text.NoWrap
                        text: sg.expanded || !st.shot || st.shot === st.step ? st.step.tool : "then looked at the " + (sg.arg(st.shot, "view") || "iso").replace("_", " ") + " view" } }
                Txt { id: el; objectName: "stepElapsed"; visible: st.card && text !== ""; mono: true; font.pixelSize: 11; tone: 3
                    anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter; text: st.elapsed }
                // the picture: 64 px, its corners cut with the card's (14 less the 8 it stands in), the whole render one click away
                Item { id: th; objectName: "stepThumb"; visible: !!st.img; x: parent.width - 72; y: 8; width: 64; height: 64
                    scale: tm.pressed ? Theme.from(0.97) : tm.containsMouse ? Theme.from(1.03) : 1
                    Behavior on scale { Glide { duration: Theme.press } }
                    Rectangle { anchors.fill: parent; radius: Theme.rXs; color: Theme.plate }
                    RoundImage { id: im; anchors.fill: parent; radius: Theme.rXs; sourceSize.width: 256; source: st.imgUrl
                        opacity: status === Image.Ready ? 1 : 0; Behavior on opacity { NumberAnimation { duration: Theme.cross } } }
                    Rectangle { anchors.fill: parent; radius: Theme.rXs; color: "transparent"; border.width: 1; border.color: Theme.rule3
                        opacity: tm.containsMouse ? 1 : 0; Behavior on opacity { NumberAnimation { duration: Theme.fast } } }
                    Icon { anchors.centerIn: parent; visible: im.status === Image.Error; name: "circle_alert"; size: 14; color: Theme.ink4 }
                    MouseArea { id: tm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; enabled: im.status === Image.Ready
                        onClicked: Store.showImage(st.imgUrl, st.how ? st.how[1] : "Render", "Rendered by Form Studio from the kernel geometry") }
                    Tip { show: tm.containsMouse; text: im.status === Image.Error ? "This render is no longer on disk" : "Open the render" } }
                // turn the 3D view to the same angle, or open the design it shows
                Btn { id: vb; visible: !!st.img && (ch.hovered || hovered); x: parent.width - 72 - width - 6; y: parent.height - height - 8; small: true; kind: "quiet"
                    icon: st.img && st.img.project !== Store.pid ? "arrow_up_right" : "rotate_3d"
                    tip: st.img && st.img.project !== Store.pid ? "Open this design" : "Show this view in 3D"
                    onClicked: if (st.img.project !== Store.pid) Store.open(st.img.project); else if (sg.arg(st.shot, "view") && Store._viewMap[sg.arg(st.shot, "view")]) Store.setView(Store._viewMap[sg.arg(st.shot, "view")]) }
                HoverHandler { id: ch }
            }
            // ── a step that failed: what failed, in the engine's words, and what can be done ──
            Rectangle {
                id: fc; objectName: "stepFailed"; visible: st.bad
                width: parent.width; height: visible ? fcol.implicitHeight + 20 : 0; radius: Theme.rMd + 2
                color: Theme.alpha(Theme.signal, Theme.dark ? 0.07 : 0.05); border.width: 1; border.color: Theme.alpha(Theme.signal, 0.3)
                Accessible.role: Accessible.Grouping
                Accessible.name: "Failed: " + (st.how ? st.how[1] : st.step.tool) + ". " + (st.r && st.r.text ? st.r.text : "")
                Column { id: fcol; x: 12; y: 10; width: parent.width - 24; spacing: 5
                    Item { width: parent.width; height: 16
                        Txt { id: fcap; objectName: "stepFailedCap"; kind: "cap"; color: Theme.strong(Theme.signal); text: "Failed"; anchors.verticalCenter: parent.verticalCenter; wrapMode: Text.NoWrap }
                        Txt { x: fcap.width + 8; width: parent.width - x; anchors.baseline: fcap.baseline; mono: true; font.pixelSize: Theme.tCap; tone: 3
                            elide: Text.ElideRight; wrapMode: Text.NoWrap; text: st.step.tool + (st.step.again ? " · run again by you" : "") } }
                    Txt { objectName: "stepFailedText"; width: parent.width; font.pixelSize: 13; lineHeight: 1.35; wrapMode: Text.WordWrap
                        maximumLineCount: sg.expanded ? 10 : 3; elide: Text.ElideRight
                        readonly property var said: sg.why(st.r && st.r.text ? st.r.text : "")
                        text: said[0] !== "" ? said[0] : (st.how ? st.how[1] : "This step") + " did not go through." }
                    Txt { objectName: "stepFailedHint"; visible: text !== ""; width: parent.width; kind: "fine"; tone: 2; wrapMode: Text.WordWrap
                        maximumLineCount: 3; elide: Text.ElideRight; text: sg.why(st.r && st.r.text ? st.r.text : "")[1] }
                    Row { spacing: 2; x: -6
                        Btn { objectName: "stepRetry"; visible: !!st.step.retry && !Store.chatBusy; small: true; kind: "quiet"; icon: "rotate_cw"; text: "Retry"
                            busyText: "Running"
                            tip: "Run this one call again, with the same arguments"; onClicked: run(function () { return Store.retryStep(st.step.id) }) }
                        Btn { objectName: "stepCopyError"; small: true; kind: "quiet"; icon: "copy"; text: "Copy"
                            tip: "Copy what the step reported"
                            onClicked: { Bridge.copy(st.step.tool + (st.step.input ? " " + st.step.input : "") + "\n" + (st.r && st.r.text ? st.r.text : "")); Store.toast("Copied") } } } }
            }
            // ── any other step: one line ──
            Item {
                visible: !st.card && !st.bad
                width: parent.width; height: visible ? 22 : 0
                Rectangle { x: 8; width: 1; height: parent.height; color: Theme.rule2 }
                Icon { x: 18; anchors.verticalCenter: parent.verticalCenter; size: 12; visible: !!st.r || !(sg.running || st.step.again)
                    name: !st.r ? "circle_dashed" : st.how ? st.how[0] : "check"
                    color: st.how && st.r ? Theme.ink2 : Theme.ink4 }
                Spinner { x: 17; anchors.verticalCenter: parent.verticalCenter; size: 13; visible: !st.r && (sg.running || !!st.step.again); color: Theme.datum }
                Txt { id: lbl; x: 38; anchors.verticalCenter: parent.verticalCenter; wrapMode: Text.NoWrap
                    mono: !st.how; font.pixelSize: st.how ? 12 : 11; tone: st.how ? 2 : 3
                    objectName: "stepRowText"; text: st.how ? st.says : st.step.tool }
                // a step still running says for how long (pipelines, renders and questions can take a while)
                Txt { id: el2; objectName: "stepElapsed"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    visible: !st.card && text !== ""; mono: true; font.pixelSize: 11; tone: 3; text: st.elapsed }
                Txt { anchors.left: lbl.right; anchors.leftMargin: 8; anchors.right: el2.visible ? el2.left : parent.right; anchors.rightMargin: el2.visible ? 8 : 0; anchors.verticalCenter: parent.verticalCenter
                    visible: !st.how || sg.expanded || !!st.step.again; mono: true; font.pixelSize: 11; tone: 4; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: st.step.again ? "run again by you" : st.how ? st.step.tool : (st.step.input || "") }
            }
            // features a partial build left out for now (form/chat.py left_out): one calm line each, with the reason
            // the build measured; the design itself was saved
            Repeater { model: st.r && st.r.left_out ? st.r.left_out : []
                Row { required property var modelData; objectName: "leftOut"; x: st.card ? 10 : 38; width: st.width - x; spacing: 6
                    Icon { name: "circle_dashed"; size: 12; color: Theme.ink3; y: 2 }
                    // the whole reason (form/chat.py left_out keeps it to whole sentences): never cut mid-sentence
                    Txt { objectName: "leftOutReason"; width: parent.width - 18; kind: "fine"; tone: 2; wrapMode: Text.WordWrap
                        text: "Left out for now: " + parent.modelData.feature + (parent.modelData.reason ? " · " + parent.modelData.reason : "") } } }
        }
    }
}
