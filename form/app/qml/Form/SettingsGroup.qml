import QtQuick

// A titled group on a Settings page: its title, a mono note for what applies at once, one quiet line, then its
// content. `anchor` names the group for the search and for links ("group:updates"): Settings scrolls to it and
// lights it for a moment (SettingsSheet.jump). `actions` sit at the right end of the title line.
Column {
    id: grp
    property string title: ""
    property string sub: ""
    property string applies: ""          // "Applies at once" for things that do not wait for Save
    property string anchor: ""
    readonly property string settingsAnchor: anchor
    default property alias content: inner.data
    property alias actions: acts.data
    width: parent ? parent.width : 0; spacing: 12
    Item { width: parent.width; height: head.implicitHeight; visible: grp.title !== "" || grp.sub !== ""
        Column { id: head; width: parent.width - (acts.width ? acts.width + 16 : 0); spacing: 3
            Row { spacing: 10
                Txt { text: grp.title; font.pixelSize: 15; font.weight: Theme.wSemi; font.letterSpacing: -0.15; lineHeight: 1.0; height: 20; verticalAlignment: Text.AlignVCenter }
                Txt { kind: "fine"; mono: true; tone: 3; visible: text !== ""; text: grp.applies; anchors.verticalCenter: parent.verticalCenter } }
            Txt { tone: 2; font.pixelSize: 12; width: Math.min(parent.width, 860); visible: text !== ""; text: grp.sub } }
        Row { id: acts; anchors.right: parent.right; y: 0; spacing: 6 } }
    Column { id: inner; width: parent.width; spacing: 10 }
}
