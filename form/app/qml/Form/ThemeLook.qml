import QtQuick
import "ThemeSeeds.js" as Seeds

// Settings › Appearance, the theme (wave W): the standard bench, a theme from three colours (the room, the text, the
// accent; every other colour derived from them with its contrast checked, ThemeSeeds.js) or high contrast (black and
// white, solid panes). Applies at once. Under it, the contrasts the theme reaches, each against what it needs.
Column {
    id: tl
    objectName: "themeLook"
    width: parent ? parent.width : 0
    spacing: 12
    readonly property var seedRows: [{ key: "seedSurface", text: "Room", note: "The window and its panes; it decides light or dark" },
                                     { key: "seedInk", text: "Text", note: "Words and numbers" },
                                     { key: "seedAccent", text: "Accent", note: "Where you are: the selection, the focus, links" }]
    Column { width: parent.width; spacing: 3
        Row { spacing: 10
            Txt { text: "Theme"; font.pixelSize: 15; font.weight: Theme.wSemi; font.letterSpacing: -0.15; lineHeight: 1.0; height: 20; verticalAlignment: Text.AlignVCenter }
            Txt { kind: "fine"; mono: true; tone: 3; text: "Applies at once"; anchors.verticalCenter: parent.verticalCenter } }
        Txt { tone: 2; font.pixelSize: 12; width: Math.min(parent.width, 860)
              text: Theme.look === "seeds" ? "Three colours; every other colour is made from them and moved, as little as it takes, until it reads."
                  : Theme.look === "contrast" ? "Black and white, solid panes and firm edges. Follows Dark or Light above."
                  : "The bench as it ships." } }
    Seg { objectName: "lookSeg"; value: Theme.look
          model: [{ value: "standard", text: "Standard" }, { value: "seeds", text: "Three colours" }, { value: "contrast", text: "High contrast" }]
          onPicked: function (v) { Theme.setLook(v) } }

    // the three colours: a few starting points, then each colour as a swatch and its hex
    Column { width: parent.width; spacing: 10; visible: Theme.look === "seeds"
        Flow { width: parent.width; spacing: 8
            Repeater { model: Seeds.PRESETS
                Rectangle { id: pc; required property var modelData
                    objectName: "lookPreset_" + modelData.name.replace(/ /g, "")
                    readonly property bool on: Theme.seedSurface === modelData.surface && Theme.seedInk === modelData.ink && Theme.seedAccent === modelData.accent
                    width: pr.implicitWidth + 24; height: 30; radius: 15
                    color: on ? Theme.glass2 : pm.containsMouse ? Theme.washHover : "transparent"
                    border.width: 1; border.color: on ? Theme.alpha(Theme.datum, 0.5) : Theme.rule
                    Row { id: pr; anchors.centerIn: parent; spacing: 6
                        Row { spacing: -4; anchors.verticalCenter: parent.verticalCenter
                            Repeater { model: [pc.modelData.surface, pc.modelData.ink, pc.modelData.accent]
                                Rectangle { required property var modelData; width: 12; height: 12; radius: 6; color: modelData; border.width: 1; border.color: Theme.rule2 } } }
                        Txt { text: pc.modelData.name; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter } }
                    MouseArea { id: pm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: { Theme.seedSurface = pc.modelData.surface; Theme.seedInk = pc.modelData.ink; Theme.seedAccent = pc.modelData.accent } } } } }
        Repeater { model: tl.seedRows
            Rectangle { id: sr; required property var modelData; required property int index
                width: tl.width; height: 52; radius: 14; color: index % 2 === 0 ? Theme.alpha(Theme.lineBase, Theme.dark ? 0.035 : 0.03) : "transparent"
                Rectangle { id: sw; x: 14; anchors.verticalCenter: parent.verticalCenter; width: 26; height: 26; radius: 8
                    color: Theme[sr.modelData.key]; border.width: 1; border.color: Theme.rule2 }
                Column { anchors.left: sw.right; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 200 - 52; spacing: 2
                    Txt { text: sr.modelData.text; font.weight: Theme.wMedium }
                    Txt { kind: "fine"; tone: 3; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap; text: sr.modelData.note } }
                Field { objectName: "seed_" + sr.modelData.key; width: 120; mono: true; anchors.right: parent.right; anchors.rightMargin: 14
                    anchors.verticalCenter: parent.verticalCenter; text: Theme[sr.modelData.key]
                    error: ""
                    onEdited: function (t) { if (Seeds.valid(t)) Theme[sr.modelData.key] = "#" + t.trim().replace(/^#/, "").toLowerCase() } } } } }

    // what the theme reaches: each contrast against what it needs (WCAG 2 contrast ratio)
    Column { objectName: "lookChecks"; width: parent.width; spacing: 0; visible: Theme.look !== "standard" && Theme.lookChecks.length > 0
        Txt { kind: "fine"; tone: 2; width: parent.width; visible: Theme.lookMoved; bottomPadding: 6
              text: "The room was made " + (Theme.dark ? "darker" : "lighter") + " than the colour given, so text can reach 7 : 1 on it." }
        Repeater { model: Theme.lookChecks
            Item { required property var modelData; width: tl.width; height: 26
                Icon { id: ci; name: modelData.pass ? "circle_check" : "circle_alert"; size: 13; color: modelData.pass ? Theme.pass : Theme.signal
                    anchors.verticalCenter: parent.verticalCenter }
                Txt { anchors.left: ci.right; anchors.leftMargin: 8; anchors.verticalCenter: parent.verticalCenter; text: modelData.what; font.pixelSize: 12 }
                Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; mono: true; font.pixelSize: 12; tone: 2
                      text: modelData.ratio.toFixed(1) + " : 1   needs " + modelData.need + " : 1" } } } }
}
