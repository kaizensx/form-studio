import QtQuick

// Dark to light (and back) as one change of light in the room: the window is photographed as it is, laid over
// everything, the appearance switches underneath, and the photograph fades out over Theme.screen. So panes, text and
// the 3D floor never disagree for a moment, whatever their own colour Behaviors do (Feel.switching lets them skip).
// Software rendering grabs the window slowly, so it switches at once there. Reduced motion keeps the cross-fade (it is
// opacity only). A switch made by the system itself (Match system) has nothing to photograph first: it is instant.
Item {
    id: af
    property Item target                       // what to photograph: the window's content
    anchors.fill: parent
    enabled: false
    z: 999
    Image { id: shot; anchors.fill: parent; visible: opacity > 0.001; opacity: 0; cache: false; smooth: false }
    NumberAnimation { id: fade; target: shot; property: "opacity"; from: 1; to: 0; duration: Theme.screen; easing.type: Easing.OutCubic
        onFinished: { shot.source = ""; Feel.switching = false } }
    function run(value) {
        if (!target || GraphicsInfo.api === GraphicsInfo.Software || !target.visible || target.width < 1) { Theme.appearance = value; return }
        var ok = target.grabToImage(function (r) {
            shot.source = r.url; shot.opacity = 1; Feel.switching = true
            Theme.appearance = value
            Qt.callLater(function () { fade.restart() })
        })
        if (!ok) Theme.appearance = value
    }
    Component.onCompleted: Theme.switcher = af
    Component.onDestruction: if (Theme.switcher === af) Theme.switcher = null
}
