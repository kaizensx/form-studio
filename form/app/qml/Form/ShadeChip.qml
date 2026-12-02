import QtQuick

// The shading chip under the view cube: how the part is shaded and what it stands on. The ball is the preset itself
// in miniature (Store.shading: Studio, Clay, Technical, X-ray, Silhouette); its menu lists the five, Before / after
// against the revision before the head, then the studio floor or the build plate, the 10 mm grid and the overall
// dimensions.
Glass {
    id: sc
    objectName: "shadeChip"
    // a small round chip under the cube, the ball alone (the stage is the hero); its name is in the tooltip and at the
    // head of its menu. `compact: false` gives the pill with the name, as it was.
    property bool compact: true
    height: 32; radius: 16; width: compact ? 32 : row.implicitWidth + 19
    readonly property bool plate: Store.stageMode === "plate"
    // a design made for printing shows the plate in Check and Make anyway; in Design and Document it is a choice
    readonly property bool plateChoice: Store.printUi && Store.mode !== "prove" && Store.mode !== "release"
    readonly property alias menu: menu
    readonly property string shade: Store.shadingShown
    readonly property string shadeText: { var m = Store.shadings.filter(function (x) { return x.value === sc.shade })[0]; return m ? m.text : "Studio" }
    Rectangle { anchors.fill: parent; anchors.margins: 3; radius: height / 2; color: sm.pressed ? Theme.washPress : sm.containsMouse || menu.opened ? Theme.washHover : "transparent"
        Behavior on color { Tint {} } }
    Row { id: row; x: 9; anchors.verticalCenter: parent.verticalCenter; spacing: 7
        // the ball: the preset in miniature
        Item { objectName: "shadeBall"; width: 14; height: 14; anchors.verticalCenter: parent.verticalCenter
            // studio and clay: the part's material under the key light (clay softer, lit from the eye)
            Rectangle { anchors.fill: parent; radius: 7; visible: sc.shade === "studio" || sc.shade === "clay"
                gradient: Gradient {
                    GradientStop { position: 0; color: sc.shade === "clay" ? "#efe9de" : "#f1ece2" }
                    GradientStop { position: 0.7; color: sc.shade === "clay" ? "#b9b2a6" : "#a39d92" }
                    GradientStop { position: 1; color: sc.shade === "clay" ? "#8d877d" : "#5e5a54" } } }
            // technical: flat paper with an ink outline and a dashed hidden line across it
            Rectangle { anchors.fill: parent; radius: 7; visible: sc.shade === "technical"; color: Theme.dark ? "#262a2f" : "#f7f5f0"
                border.width: 1.2; border.color: Theme.dark ? "#e4e6e8" : "#1b1c1e"
                Row { anchors.centerIn: parent; spacing: 1.5
                    Repeater { model: 3; Rectangle { width: 2; height: 1; color: Theme.dark ? "#e4e6e8" : "#1b1c1e"; opacity: 0.6 } } } }
            // x-ray: a veil with its outline
            Rectangle { anchors.fill: parent; radius: 7; visible: sc.shade === "xray"; color: Theme.alpha(Theme.ink, 0.16); border.width: 1; border.color: Theme.alpha(Theme.ink, 0.7) }
            // silhouette: one ink
            Rectangle { anchors.fill: parent; radius: 7; visible: sc.shade === "silhouette"; color: Theme.dark ? "#e7e3da" : "#1f2023" }
            // matcap: the chosen one in miniature (MatcapBall.qml)
            MatcapBall { anchors.fill: parent; visible: sc.shade === "matcap"; matcap: Store.matcap } }
        Txt { objectName: "shadeName"; visible: !sc.compact; font.pixelSize: 12; tone: 2; text: sc.shadeText; anchors.verticalCenter: parent.verticalCenter; wrapMode: Text.NoWrap }
        Icon { visible: !sc.compact; name: "chevron_down"; size: 12; color: Theme.ink3; anchors.verticalCenter: parent.verticalCenter } }
    MouseArea { id: sm; anchors.fill: parent; hoverEnabled: true; onClicked: menu.opened ? menu.close() : menu.open() }
    Tip { show: sm.containsMouse && !menu.opened; below: true; text: sc.shadeText + " shading · " + (sc.plate ? "on the build plate" : "on the studio floor") }
    // the matcap library under the chip, while Matcap is the shading
    MatcapStrip { anchors.top: parent.bottom; anchors.topMargin: 8; anchors.horizontalCenter: parent.horizontalCenter
        shown: sc.shade === "matcap" && !menu.opened }
    PopMenu { id: menu; y: parent.height + 8; x: parent.width - width; width: 268
        model: Store.shadings.map(function (m) {
            return { name: ["shade", m.value].join("_"), icon: ({ studio: "circle", clay: "circle_dot", technical: "drafting_compass", xray: "box_select", silhouette: "shapes", matcap: "palette" })[m.value],
                     text: m.text, keys: m.value === "xray" ? "hold X" : "", checked: Store.shading === m.value, run: function () { Store.shading = m.value } }
        }).concat([
            { sep: true },
            { name: "beforeAfter", icon: "git_compare", text: Store.compare ? "End before / after" : "Before / after: the revision before",
              enabled: !!Store.project && Store.project.head > 1, run: function () { if (Store.compare) Store.endCompare(); else Store.beforeAfter() } },
            { sep: true },
            { name: "showPlate", icon: "printer", text: "Build plate" + (Store.printing.available ? ": " + Store.printing.presets.machine.name : ""),
              checked: Store.showPlate || (Store.printUi && !sc.plateChoice), enabled: sc.plateChoice, run: function () { Store.showPlate = !Store.showPlate } },
            { name: "floorGrid", icon: "grid_3x3", text: "Floor grid, a line every 10 mm", checked: Store.floorGrid && !Store.plateWanted, enabled: !Store.plateWanted,
              run: function () { Store.floorGrid = !Store.floorGrid } },
            { sep: true },
            { name: "showDims", icon: "ruler", text: "Overall dimensions", checked: Store.dims, run: function () { Store.toggleDims() } },
            // a familiar object beside the part, at true scale (ScaleObject.qml); not part of the design
            { name: "scaleCard", icon: "square", text: "Beside it: a bank card", checked: Feel.scaleObject === "card", run: function () { Feel.scaleObject = Feel.scaleObject === "card" ? "" : "card" } },
            { name: "scaleCoin", icon: "coins", text: "Beside it: a coin", checked: Feel.scaleObject === "coin", run: function () { Feel.scaleObject = Feel.scaleObject === "coin" ? "" : "coin" } },
            { name: "scaleCell", icon: "scale", text: "Beside it: an AA cell", checked: Feel.scaleObject === "aa", run: function () { Feel.scaleObject = Feel.scaleObject === "aa" ? "" : "aa" } },
            { name: "scaleHand", icon: "scale", text: "Beside it: a hand", checked: Feel.scaleObject === "hand", run: function () { Feel.scaleObject = Feel.scaleObject === "hand" ? "" : "hand" } }
        ]).filter(function (e) { return e.name !== "showPlate" || Store.printUi }) }
}
