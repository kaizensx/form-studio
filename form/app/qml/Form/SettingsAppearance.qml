import QtQuick
import FormNative

// Settings › Appearance: dark, light or the system's (it applies at once), the theme (ThemeLook.qml), Reduce Motion,
// and the instruments and sound (FeelSettings).
Column {
    id: pg
    property var sheet: null
    spacing: 26
    width: parent ? parent.width : 0
    SettingsGroup { title: "Appearance"; anchor: "group:appearance"; applies: "Applies at once"
        sub: Bridge.appearanceOverride ? "Set to " + Bridge.appearanceOverride + " for this run by FORM_APPEARANCE."
           : Theme.appearance === "system" ? "Follows the system: " + (Theme.dark ? "dark" : "light") + " now." : "The same bench, at night or by day."
        Row { id: looks; objectName: "appearanceSeg"; spacing: 10; enabled: !Bridge.appearanceOverride; opacity: enabled ? 1 : 0.5
            Repeater {
                model: [{ value: "dark", text: "Dark" }, { value: "light", text: "Light" }, { value: "system", text: "Match system" }]
                Rectangle {
                    id: look
                    required property var modelData
                    readonly property bool on: (Bridge.appearanceOverride || Theme.appearance) === modelData.value
                    objectName: "appearance_" + modelData.value
                    width: Math.floor((looks.parent.width - 20) / 3); height: 104; radius: 16
                    color: on ? Theme.glass2 : lm.containsMouse ? Theme.glass : pg.sheet.glass3
                    border.width: 1; border.color: on ? Theme.alpha(Theme.datum, 0.45) : Theme.rule
                    Behavior on color { Tint {} }
                    // a small picture of the bench in that appearance
                    Item { id: pic; x: 12; y: 12; width: parent.width - 24; height: 52; clip: true
                        Repeater {
                            model: look.modelData.value === "system" ? [true, false] : [look.modelData.value === "dark"]
                            Rectangle {
                                required property bool modelData
                                required property int index
                                readonly property bool dk: modelData
                                x: index * pic.width / 2; width: look.modelData.value === "system" ? pic.width / 2 : pic.width; height: pic.height
                                radius: Theme.rSm; color: dk ? "#0b0b0c" : "#eeece8"; border.color: dk ? "#2a2a2c" : "#d9d6d1"; clip: true
                                Rectangle { x: 8; y: 8; width: 26; height: parent.height - 16; radius: 5; color: dk ? "#1c1c1e" : "#ffffff" }
                                Rectangle { x: 42; y: 10; width: Math.max(10, parent.width - 62); height: 5; radius: 2.5; color: dk ? "#f4f3f1" : "#161616"; opacity: 0.8 }
                                Rectangle { x: 42; y: 21; width: Math.max(8, parent.width - 84); height: 4; radius: 2; color: dk ? "#74736f" : "#8b8a86"; opacity: 0.7 }
                                Rectangle { x: 42; y: 33; width: 22; height: 9; radius: 4.5; color: dk ? "#3ee6ff" : "#06708d" } } } }
                    Txt { x: 14; anchors.bottom: parent.bottom; anchors.bottomMargin: 12; text: look.modelData.text
                        font.weight: look.on ? Theme.wSemi : Theme.wMedium; color: look.on ? Theme.ink : Theme.ink2 }
                    Icon { visible: look.on; name: "circle_check"; size: 15; color: Theme.datum; anchors.right: parent.right; anchors.rightMargin: 12
                        anchors.bottom: parent.bottom; anchors.bottomMargin: 12 }
                    MouseArea { id: lm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: Theme.setAppearance(look.modelData.value) } }
            } } }
    ThemeLook {}                       // wave W: standard, three colours or high contrast (ThemeLook.qml)
    // Reduce Motion: every movement becomes a short fade (Theme.move, Theme.shift). The system's own
    // setting turns it on too, and then this switch only says so.
    SettingsGroup { title: "Motion"; anchor: "group:motion"; applies: "Applies at once"
        Rectangle { objectName: "settingsReduceMotion"; width: parent.width; height: 62; radius: 16; color: Theme.glass
            Column { x: 18; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 36 - rmT.width - 16; spacing: 3
                Txt { text: "Reduce motion"; font.weight: Theme.wMedium }
                Txt { kind: "fine"; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: Bridge.reducedMotion ? "On: this computer asks apps to reduce motion." : "Panes, the build and results arrive with a short fade instead of moving. Follows the system's setting too." } }
            Toggle { id: rmT; objectName: "reduceMotionToggle"; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                checked: Theme.reduced; enabled: !Bridge.reducedMotion; opacity: enabled ? 1 : 0.5
                onToggled: function (on) { Theme.reduceMotion = on } } } }
    FeelSettings { }          // instruments and sound (Feel.qml)
}
