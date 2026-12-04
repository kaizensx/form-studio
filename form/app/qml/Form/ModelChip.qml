import QtQuick
import QtQuick.Controls
import FormNative

// The agent and model (and effort) that answer: one chip and its menu, the same in the conversation's composer
// (Talk.qml, "modelChip") and in Home's composer (StartComposer.qml, "startModel"). The menu is TalkModelPicker:
// only the agents and models the app reports, never a made-up one. Without an agent the same menu is the Connect
// card (ConnectCard.qml): connect one right here, no trip to Settings; when the agent needs a model picked before it can answer (Store.chatNeedsModel) the
// chip says "Choose a model" before anything is sent.
//   room     the width it may take: its words shorten first, and under 110 only the icon and the chevron stay
//   chevron  the chevron after the words (the slim bar leaves it out)
//   popX     where the menu's left edge stands (NaN: its right edge on the chip's)
//   popMaxH  the tallest the menu may be
Item {
    id: mchip
    property real room: 320
    property bool chevron: true
    property real popW: 380
    property real popX: NaN
    property real popMaxH: (mchip.Window.height || 800) * 0.6
    property bool upOnly: false              // the menu always opens above (the conversation's bar)
    property string tipText: "The agent and model that answer. Click to change them."
    readonly property bool bare: room < 110
    readonly property alias popOpen: mpop.opened
    readonly property bool needsModel: Store.chatNeedsModel
    function pick() { if (Store.chatReady && !mpop.opened) mpop.open() }      // opened from elsewhere (Store.modelPickWanted)
    function open() { if (!mpop.opened) mpop.open() }
    Connections { target: Store; function onConnectWanted(chip) {
        if (Store.chatReady || !mchip.visible || mpop.opened) return
        if ((chip || (Store.pid ? "modelChip" : "startModel")) === mchip.objectName) mpop.open() } }
    function act() { if (mpop.opened) mpop.close(); else mpop.open() }
    width: (bare ? 0 : ml.width + 9) + (chevron ? 49 : 37); height: 34
    activeFocusOnTab: true
    Keys.onPressed: function (e) { if (e.key === Qt.Key_Space || e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { e.accepted = true; mchip.act() } }
    Rectangle { anchors.fill: parent; radius: height / 2; color: mcm.pressed ? Theme.washPress : mcm.containsMouse || mpop.opened ? Theme.washHover : "transparent"; Behavior on color { Tint {} }
        border.width: mchip.needsModel ? 1 : 0; border.color: Theme.alpha(Theme.amber, 0.45) }
    Icon { x: 10; name: "sparkles"; size: 15; color: mchip.needsModel ? Theme.amber : Theme.ink2; anchors.verticalCenter: parent.verticalCenter }
    Txt { id: ml; objectName: mchip.objectName + "Label"; visible: !mchip.bare; x: 34; tone: 2; wrapMode: Text.NoWrap; lineHeight: 1.0
        font.pixelSize: 12
        height: parent.height; verticalAlignment: Text.AlignVCenter
        width: Math.min(Math.ceil(implicitWidth), Math.max(0, mchip.room - 58)); elide: Text.ElideRight
        color: mchip.needsModel ? Theme.amber : Theme.ink2
        text: !Store.chatReady ? (!Store.chatBlocker || Store.chatBlocker.kind === "install" ? "Connect an agent" : Store.chatBlocker.title)
            : Store.chatAgentLabel + " · " + (mchip.needsModel ? "Choose a model" : Store.modelShort(Store.chatAgent, Store.chatModel) + (Store.chatEffort ? " · " + Store.chatEffort : "")) }
    Icon { visible: mchip.chevron; x: mchip.width - 10 - 12; name: Store.chatReady ? "chevron_down" : "chevron_right"; size: 12; color: Theme.ink3; anchors.verticalCenter: parent.verticalCenter }
    FocusRing { on: mchip.activeFocus; radius: mchip.height / 2 + 2 }
    MouseArea { id: mcm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: mchip.act() }
    Tip { show: mcm.containsMouse && !mpop.opened
        text: !Store.chatReady ? (Store.chatBlocker ? Store.chatBlocker.title + ". " + Store.chatBlocker.text : "Connect an agent here")
            : mchip.needsModel ? Store.chatAgentLabel + " has no default model yet: pick one before you send" : mchip.tipText }
    Pop {
        id: mpop; objectName: mchip.objectName + "Pop"; width: mchip.popW; padding: 6
        // above the chip when there is more room there (the bar at the window's foot), under it otherwise
        property bool up: false
        x: isNaN(mchip.popX) ? Math.round(mchip.width - width) : mchip.popX
        y: up ? -height - 6 : mchip.height + 6
        origin: up ? (isNaN(mchip.popX) ? Popup.BottomRight : Popup.BottomLeft) : (isNaN(mchip.popX) ? Popup.TopRight : Popup.TopLeft)
        height: Math.min((Store.chatReady ? mp.implicitHeight : cc.implicitHeight + 24) + 12, mchip.popMaxH)
        onAboutToShow: { var at = mchip.mapToItem(null, 0, 0).y, h = mchip.Window.height || 800
            up = mchip.upOnly || h - (at + mchip.height + 6) - 8 < height && at - 6 - 8 > h - (at + mchip.height + 6) - 8
            if (Store.chatReady) mp.reset(); else Store.loadConnect() }
        onOpened: if (Store.chatReady) mp.opened()
        onClosed: Qt.callLater(function () {     // after a pick in the same moment has had its turn: it sends the message
            Store.retryAfterPick = false
            if (Store.pendingSend) { Store.chatPrefill(Store.pendingSend); Store.pendingSend = "" } })
        Flickable { anchors.fill: parent; clip: true; contentHeight: Store.chatReady ? mp.implicitHeight : cc.implicitHeight + 24
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { width: 6 }
            TalkModelPicker { id: mp; visible: Store.chatReady; width: parent.width; onDone: mpop.close() }
            ConnectCard { id: cc; objectName: "chipConnect"; visible: !Store.chatReady; x: 12; y: 12; width: parent.width - 24; compact: true
                onUseFromApp: { mpop.close(); Store.openSettings("chat", "group:apps") } } } }
}
