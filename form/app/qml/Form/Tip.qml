import QtQuick
import QtQuick.Controls

// Tooltip: appears after a short rest, never steals focus. Once one tooltip has shown, its neighbours open at once.
// `keys` adds a shortcut hint ("Ctrl+K"). A small pane of glass, made only while it shows.
// The tooltip itself is made the first time it is wanted, not with its control: a workspace has about 550 controls
// with a tip, and making each one's popup, row, text, key caps and transitions up front was a fifth of the objects
// opening a design made (launch B5).
Item {
    id: t
    property string text: ""
    property string keys: ""
    property bool show: false
    property bool below: false           // under the control instead of over it (controls right under the top bar)
    // below, it starts no higher than this window y: the top row's tips stand under the ribbon, never over its tools
    // (Frame.topClear; -1 = right under the control)
    property real clearTo: -1
    property int rest: 450               // ms the pointer rests before it shows (the top row's: 600)
    anchors.fill: parent
    readonly property bool want: show && text !== ""
    property bool _made: false
    // the popup shows once it is made: a control built a slice per frame (form/app/incubate.py) makes it on a later
    // frame, not inside this handler, and a hover that came first shows it when it arrives
    function _open() {
        if (!made.item) return
        var tt = made.item.popup
        tt.warm = Date.now() - Theme.tipSeen < 600; tt.delay = tt.warm ? 0 : t.rest; tt.dropY = t.clearTo >= 0 ? Math.max(0, t.clearTo - t.mapToItem(null, 0, 0).y - t.height) : 0; tt.visible = true
    }
    onWantChanged: {
        if (want) { _made = true; _open() }
        else if (made.item) { if (made.item.popup.opened) Theme.tipSeen = Date.now(); made.item.popup.visible = false }
    }
    Loader { id: made; anchors.fill: parent; active: t._made; onLoaded: if (t.want) t._open()
        sourceComponent: Item { property alias popup: tt
            ToolTip {
                id: tt
                property bool warm: false
                property real dropY: 0           // how much further down it stands to clear the ribbon
                timeout: 8000; padding: 0; margins: 6
                // a tip never takes the pointer: it stands over the control above the one it explains (the row above
                // in a list), and a press there went to the tip, fading or not, instead of to that control. The
                // overlay keeps a press that lands inside a popup's item (QQuickPopupPrivate::blockInput asks its
                // contains()), so the item contains no point at all
                QtObject { id: noHit; function contains(point: point): bool { return false } }
                Component.onCompleted: if (background && background.parent) background.parent.containmentMask = noHit
                y: t.below ? t.height + 6 + dropY : -implicitHeight - 6; x: Math.round((t.width - implicitWidth) / 2)
                transformOrigin: t.below ? Popup.Top : Popup.Bottom
                contentItem: Row { padding: 7; leftPadding: 10; rightPadding: 10; spacing: 8
                    Txt { text: t.text; font.pixelSize: 12; width: Math.min(implicitWidth, 280); lineHeight: 1.2 }
                    Loader { active: t.keys !== ""; visible: active; anchors.verticalCenter: parent.verticalCenter
                        sourceComponent: Kbd { keys: t.keys; quiet: true } } }
                background: Item {
                    Loader { anchors.fill: parent; active: tt.visible
                        sourceComponent: Glass { source: Store.backdrop; radius: 10; shadow: false
                            Shadow { radius: 10; spread: 10; drop: 4; strength: 0.7 }
                            Rectangle { anchors.fill: parent; radius: 10; color: Theme.alpha(Theme.plate4, blurred ? 0.62 : 0.85) } } } }
                enter: Transition { enabled: !tt.warm
                    Glide { property: "opacity"; from: 0; to: 1; duration: Theme.pop }
                    Glide { property: "scale"; from: Theme.from(0.96); to: 1; duration: Theme.pop } }
                exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: tt.warm ? 0 : Theme.exit } }
            }
        }
    }
}
