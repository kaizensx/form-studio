import QtQuick

// The one row of Settings for anything that has a state: a module, an app on this computer, a slicer, a mesh
// generator, an agent, a connected app. Every one reads the same way, left to right:
//
//   dot · its name and one line of what it is · its size (mono) · where it stands (Tag) · the one thing to do now · ⌄
//
// The state is always a Tag in the same column, the action always a button in the next one, so a page of rows reads
// as a table. `below` holds what belongs to the row while it lasts: the install log, a licence line to accept, the
// reason it cannot be installed, an error. The chevron (or a click on the name) opens `detail`: the "Use in Form
// Studio" switch, paths, versions, and the quieter actions (Remove…, How to remove, Make default).
// `anchor` is the row's place for the search and for links (SettingsSheet.jump scrolls to it and lights it).
Item {
    id: sr
    property string name: ""
    property string line: ""
    property color lineColor: Theme.ink2
    property string meta: ""                // a size or a version, in mono
    property string tag: ""
    property color tagTint: Theme.ink2
    property color dot: "transparent"
    property bool ring: true                // an empty ring: nothing installed or nothing on
    property bool busy: false               // a spinner before the tag: something runs for this row
    property bool first: false              // no hairline above the first row of a plate
    property bool open: false
    property bool hasDetail: true
    property string anchor: ""
    readonly property string settingsAnchor: anchor
    property string sid: ""
    property string tip: ""
    property string moreName: "rowMore"     // the chevron's objectName, for the journeys (with sid)
    property real tagW: 150
    property real actW: 104
    default property alias detail: det.data
    property alias action: act.data
    property alias below: bel.data
    readonly property bool narrow: width < 680
    readonly property real headH: Math.max(54, Math.ceil(names.implicitHeight) + 20)
    readonly property real belH: bel.implicitHeight > 0 ? bel.implicitHeight + 12 : 0
    width: parent ? parent.width : 0
    height: headH + belH + (open ? det.implicitHeight + 18 : 0)

    Rectangle { visible: !sr.first; x: 16; width: parent.width - 32; height: 1; color: Theme.rule }
    Rectangle { x: 4; y: 4; width: parent.width - 8; height: sr.headH - 8; radius: 12
        color: hit.pressed && sr.hasDetail ? Theme.washPress : hit.containsMouse && sr.hasDetail ? Theme.washHover : "transparent"
        Behavior on color { Tint {} } }
    Rectangle { x: 16; y: Math.round(sr.headH / 2 - 4); width: 8; height: 8; radius: 4; color: sr.dot
        border.width: sr.ring ? 1.5 : 0; border.color: Theme.ink3 }
    Column { id: names; x: 36; y: Math.round((sr.headH - implicitHeight) / 2); width: Math.max(80, right.x - 36 - 16); spacing: 2
        Txt { width: parent.width; text: sr.name; font.weight: Theme.wMedium; elide: Text.ElideRight; wrapMode: Text.NoWrap; lineHeight: 1.0 }
        Txt { width: parent.width; visible: text !== ""; text: sr.line; font.pixelSize: 12; color: sr.lineColor
            wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; lineHeight: 1.1 } }
    MouseArea { id: hit; x: 0; width: right.x; height: sr.headH; hoverEnabled: true; enabled: sr.hasDetail || sr.tip !== ""
        cursorShape: sr.hasDetail ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: if (sr.hasDetail) sr.open = !sr.open }
    Tip { show: hit.containsMouse && sr.tip !== ""; text: sr.tip }
    // the columns at the right: size, state, the one action, the chevron
    Row { id: right; anchors.right: parent.right; anchors.rightMargin: 12; y: Math.round((sr.headH - height) / 2); height: 28; spacing: 10
        Txt { visible: !sr.narrow; width: 76; anchors.verticalCenter: parent.verticalCenter; mono: true; tone: 3; font.pixelSize: 11
            text: sr.meta; elide: Text.ElideRight; wrapMode: Text.NoWrap; horizontalAlignment: Text.AlignRight; lineHeight: 1.0 }
        Item { width: sr.tagW; height: parent.height
            Row { anchors.verticalCenter: parent.verticalCenter; spacing: 6
                Spinner { visible: sr.busy; size: 12; anchors.verticalCenter: parent.verticalCenter }
                Tag { objectName: "rowState"; readonly property string sid: sr.sid; visible: sr.tag !== ""; text: sr.tag; tint: sr.tagTint
                    anchors.verticalCenter: parent.verticalCenter } } }
        Item { width: Math.max(sr.actW, act.implicitWidth); height: parent.height
            Row { id: act; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 6 } }
        Item { width: 28; height: parent.height
            Btn { objectName: sr.moreName; readonly property string sid: sr.sid; visible: sr.hasDetail; small: true; kind: "quiet"
                anchors.centerIn: parent; icon: sr.open ? "chevron_up" : "chevron_down"; tip: sr.open ? "Less" : "More about it"
                onClicked: sr.open = !sr.open } } }
    Column { id: bel; x: 36; y: sr.headH - 6; width: parent.width - 36 - 16; spacing: 8 }
    Column { id: det; x: 36; y: sr.headH + sr.belH; width: parent.width - 36 - 16; spacing: 10; visible: sr.open
        opacity: sr.open ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.fast } } }
}
