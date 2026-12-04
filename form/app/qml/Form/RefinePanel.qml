import QtQuick
import QtQuick.Controls
import "F.js" as F

// Design refinement (form/refine), asked for: Refine proposes candidate changes (fillet tiers, an edge break, a grip
// zone, ribs ...), each built, gated and measured in the engine with a picture of it; the head does not change. You
// tick the ones you want and Apply lands exactly those as one new revision. Below them, the refine changes the head
// carries, each with its own undo. When the person turned automatic refinement on in Settings, the job that runs
// after a build shows its stage here too. It lives in the viewport's dock (top right); collapsed it is its header,
// with Refine on it while there is nothing else to say.
// Data: Store.refine (GET /api/projects/<id>/refine, form/refine/jobs.py status). Nothing here changes a design
// except Apply and the undo buttons, each a new revision.
Rectangle {
    id: rp
    objectName: "refinePanel"
    readonly property var rec: Store.refine || ({})
    readonly property var list: rec.changes || []
    readonly property var props: rec.proposals || []
    readonly property bool running: rec.state === "running"
    readonly property bool proposing: rec.state === "proposing"
    readonly property bool busy: running || proposing
    readonly property bool idle: !busy && !list.length && !props.length
    property var picked: ({})                       // proposal name -> true
    readonly property var pickedNames: { var out = []; for (var i = 0; i < props.length; i++) if (picked[props[i].name]) out.push(props[i].name); return out }
    onPropsChanged: picked = ({})
    property bool collapsed: false
    property real maxHeight: 420
    signal toggled()
    width: 252; radius: Theme.rMd
    height: collapsed ? 36 : Math.min(maxHeight, 36 + col.implicitHeight + 12)
    color: Theme.alpha(Theme.plate1, 0.95); border.color: busy ? Theme.alpha(Theme.blueprint, 0.45) : Theme.rule
    Behavior on height { NumberAnimation { duration: Motion.move(160); easing.type: Easing.OutCubic } }
    Behavior on border.color { ColorAnimation { duration: Motion.ui } }

    readonly property string headWord: proposing ? "Proposing" : running ? "Refining"
        : props.length ? F.plural(props.length, "proposal")
        : list.length ? F.plural(list.length, "change")
        : rec.state === "failed" ? "Failed" : ""

    function propose() { if (rp.collapsed) rp.toggled(); Store.refinePropose() }
    function delta(m) {                             // the measured change in a few words
        if (!m) return ""
        var out = []
        if (m.volume_change_mm3 !== undefined && Math.abs(m.volume_change_mm3) >= 0.5) out.push((m.volume_change_mm3 > 0 ? "+" : "−") + (Math.abs(m.volume_change_mm3) / 1000).toFixed(2) + " cm³")
        if (m.faces && m.faces[0] !== m.faces[1]) out.push("faces " + m.faces[0] + " → " + m.faces[1])
        if (m.checks && m.checks !== "unchanged") out.push(F.plural(m.checks.length, "check") + " moved")
        return out.join(" · ")
    }

    Item { id: head; width: parent.width; height: 36
        Rectangle { anchors.fill: parent; anchors.margins: 3; radius: Theme.rSm; color: hm.containsMouse ? Theme.washHover : "transparent" }
        MouseArea { id: hm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: rp.toggled() }
        Spinner { x: 12; anchors.verticalCenter: parent.verticalCenter; size: 13; visible: rp.busy; running: visible }
        Txt { kind: "cap"; x: rp.busy ? 32 : 14; anchors.verticalCenter: parent.verticalCenter; text: "Refinement"; wrapMode: Text.NoWrap }
        Row { anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter; spacing: 8
            Txt { objectName: "refineHeadWord"; kind: "fine"; tone: rp.busy ? 1 : 2; anchors.verticalCenter: parent.verticalCenter; wrapMode: Text.NoWrap
                visible: text !== ""; color: rp.busy ? Theme.strong(Theme.blueprint) : Theme.ink2; text: rp.headWord }
            // Refine on the header while there is nothing else to say: proposals, never a change by itself
            Btn { objectName: "refinePropose"; small: true; kind: "quiet"; icon: "sparkles"; text: "Refine"; visible: rp.idle
                anchors.verticalCenter: parent.verticalCenter; enabled: !Store.refineBusy && rp.rec.can_propose !== false
                tip: rp.rec.can_propose === false ? (rp.rec.why_not || "This design cannot take refine features.")
                    : "Propose refinements to pick from. Nothing changes until you apply one."
                onClicked: rp.propose() }
            Icon { name: "chevron_down"; size: 12; color: Theme.ink3; anchors.verticalCenter: parent.verticalCenter; rotation: rp.collapsed ? -90 : 0
                Behavior on rotation { NumberAnimation { duration: Motion.move(140); easing.type: Easing.OutCubic } } } }
    }

    Flickable {
        visible: !rp.collapsed
        y: 36; width: parent.width; height: parent.height - 36 - 2
        contentHeight: col.implicitHeight + 10; clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { width: 5 }
        Column {
            id: col; x: 14; width: parent.width - 28; spacing: 8
            // what a job is doing, or how the last one ended
            Txt { objectName: "refineStage"; kind: "fine"; tone: 2; width: parent.width; visible: text !== ""
                text: rp.busy ? (rp.rec.stage || "Measuring the design")
                    : rp.rec.state === "failed" ? (rp.rec.error || "Refinement failed.")
                    : rp.idle && rp.rec.stage && rp.rec.state !== "off" ? rp.rec.stage
                    : rp.idle ? "Refine proposes changes to pick from: each built, checked and measured. Your design stays as it is until you apply one." : "" }
            // ── proposals: tick, then Apply ──
            Column { width: parent.width; visible: rp.props.length > 0 && !rp.busy; spacing: 0
                Txt { kind: "cap"; text: "Proposals"; bottomPadding: 4 }
                Repeater {
                    model: rp.props
                    Item { id: prow
                        required property var modelData
                        required property int index
                        objectName: "refineProposal_" + modelData.name
                        width: parent.width; height: Math.max(pc.implicitHeight, thumb.height) + 12
                        Rectangle { x: -8; width: parent.width + 16; height: parent.height; radius: Theme.rSm; color: pHover.hovered ? Theme.washHover : "transparent"
                            Behavior on color { Tint {} } }
                        HoverHandler { id: pHover }
                        TapHandler { onTapped: pick.toggled(!pick.checked) }
                        Rectangle { visible: prow.index > 0; width: parent.width; height: 1; color: Theme.rule }
                        Check { id: pick; objectName: "refinePick_" + prow.modelData.name; y: 8; checked: !!rp.picked[prow.modelData.name]
                            onToggled: function (on) { var m = Object.assign({}, rp.picked); if (on) m[prow.modelData.name] = true; else delete m[prow.modelData.name]; rp.picked = m } }
                        Column { id: pc; x: 24; y: 6; width: parent.width - 24 - thumb.width - 6; spacing: 2
                            Txt { font.pixelSize: 13; font.weight: Theme.wMedium; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                                text: prow.modelData.label }
                            Txt { kind: "fine"; tone: 2; width: parent.width; maximumLineCount: 3; elide: Text.ElideRight
                                text: prow.modelData.reason || "" }
                            Txt { kind: "fine"; tone: 3; width: parent.width; visible: text !== ""; elide: Text.ElideRight; wrapMode: Text.NoWrap
                                text: rp.delta(prow.modelData.measured) } }
                        // its picture, the change picked out (drawn in the engine from the candidate's solid)
                        Rectangle { id: thumb; anchors.right: parent.right; y: 6; width: 56; height: 40; radius: Theme.rSm - 2; color: Theme.plate; border.color: Theme.rule2
                            visible: !!prow.modelData.render
                            RoundImage { anchors.fill: parent; anchors.margins: 1; radius: Theme.rSm - 3; asynchronous: true
                                source: Store.fileUrl(prow.modelData.render || ""); sourceSize.width: 160 } }
                    }
                }
                Row { spacing: 6; topPadding: 6
                    Btn { objectName: "refineApply"; small: true; icon: "check"; kind: rp.pickedNames.length ? "primary" : "quiet"
                        text: rp.pickedNames.length ? "Apply " + rp.pickedNames.length : "Apply"
                        enabled: rp.pickedNames.length > 0 && !Store.refineBusy
                        tip: "Apply the ticked proposals as one new revision; each stays undoable"
                        onClicked: Store.refineApply(rp.pickedNames) }
                    Btn { objectName: "refineAgain"; small: true; kind: "quiet"; icon: "refresh_cw"; text: "Propose again"
                        enabled: !Store.refineBusy; onClicked: rp.propose() } }
            }
            // ── the refine changes the head carries, each undoable ──
            Column { width: parent.width; visible: rp.list.length > 0
                Txt { kind: "cap"; text: "In this design"; bottomPadding: 4; visible: rp.props.length > 0 }
                Repeater {
                    model: rp.list
                    Item { id: row
                        required property var modelData
                        required property int index
                        objectName: "refineChange_" + modelData.id
                        width: parent.width; height: rc.implicitHeight + 12
                        // pointing at a change shows what it changed: its feature lights up on the part
                        Rectangle { x: -8; width: parent.width + 16; height: parent.height; radius: Theme.rSm; color: rowHover.hovered ? Theme.washHover : "transparent"
                            Behavior on color { Tint {} } }
                        HoverHandler { id: rowHover
                            onHoveredChanged: if (row.modelData.kind === "feature") Store.hover(hovered ? row.modelData.id : "") }
                        Rectangle { visible: row.index > 0; width: parent.width; height: 1; color: Theme.rule }
                        Column { id: rc; y: 6; width: parent.width - 26; spacing: 2
                            Txt { font.pixelSize: 13; font.weight: Theme.wMedium; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                                text: row.modelData.label }
                            Txt { kind: "fine"; tone: 2; width: parent.width; maximumLineCount: 3; elide: Text.ElideRight
                                text: row.modelData.reason || "" } }
                        Btn { objectName: "refineUndo_" + row.modelData.id; anchors.right: parent.right; anchors.rightMargin: -6; y: 4
                            small: true; kind: "quiet"; icon: "rotate_ccw"; tip: "Undo this change (a new revision)"
                            enabled: !Store.refineBusy; onClicked: Store.refineUndo(row.modelData.id) }
                    }
                }
            }
            // hold to see the design as it was before these changes; let go and the refined one is back
            Btn { id: peekBtn; objectName: "refinePeek"; small: true; icon: "eye"; width: parent.width
                visible: rp.list.length > 0 && !rp.busy && Store.refineBase > 0 && !Store.hasDraft
                text: Store.peek && Store.peek.on ? "Before · " + F.pad(Store.peek.rev) : "Hold for Before / After"
                tip: "Hold to see " + F.pad(Store.refineBase) + ", before the refinement. Nothing changes."
                active: !!Store.peek && Store.peek.on
                onDownChanged: Store.peekBefore(down) }
            Row { spacing: 6; visible: !rp.busy && !rp.props.length
                Btn { objectName: "refineUndoAll"; small: true; kind: "quiet"; text: "Undo all"; visible: rp.list.length > 1
                    enabled: !Store.refineBusy; onClicked: Store.refineUndo("") }
                Btn { objectName: "refineProposeMore"; small: true; kind: "quiet"; icon: "sparkles"; text: "Refine"
                    visible: !rp.idle; enabled: !Store.refineBusy && rp.rec.can_propose !== false; onClicked: rp.propose() } }
            Txt { kind: "fine"; tone: 3; width: parent.width
                text: "Each change is a named feature, offered only when the checks, the brief and your features' faces still hold. Measured with heuristics: pick what serves the design." }
        }
    }
}
