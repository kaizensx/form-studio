import QtQuick
import FormNative

// Settings › About › This computer: GET /setup/inventory, measured here without the network (kept for a few hours;
// Look again measures now): the system, memory, GPU, free room at the project folder, and counts of what was found.
Column {
    id: sp
    width: parent ? parent.width : 0
    property var inv: null
    readonly property color glass3: Theme.dark ? Qt.rgba(1, 1, 1, 0.04) : Qt.rgba(1, 1, 1, 0.42)
    function size(n) { n = Number(n) || 0; return n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : n >= 1e6 ? Math.round(n / 1e6) + " MB" : n > 0 ? Math.max(1, Math.round(n / 1e3)) + " kB" : "" }
    function loadInv(refresh) { return Store.get("/setup/inventory" + (refresh ? "?refresh=1" : "")).then(function (r) { sp.inv = r; return r }, function () {}) }
    Component.onCompleted: loadInv(false)
    readonly property var mach: sp.inv ? sp.inv.machine : null
    function gpuText(m) {
        if (!m || !m.gpu || !m.gpu.length) return "No GPU reported"
        return m.gpu.map(function (g) { return g.name + (g.api ? " · " + g.api : "") }).join(", ") }
    function countOf(list, pred) { return list ? list.filter(pred).length : 0 }
    SettingsGroup { title: "This computer"; anchor: "group:machine"; sub: "Measured here, without the network. It is kept for a few hours; Look again measures now."
        Rectangle { objectName: "setupMachine"; width: parent.width; height: 96; radius: 16; color: Theme.glass
            Rectangle { x: 18; y: 18; width: 38; height: 38; radius: Theme.rMd; color: Theme.glass2
                Icon { anchors.centerIn: parent; name: "monitor"; size: 17; color: Theme.ink2 } }
            Column { x: 70; y: 16; width: parent.width - 70 - lookBtn.width - 36; spacing: 4
                Txt { width: parent.width; font.weight: Theme.wSemi; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: !sp.mach ? "Measuring…" : sp.mach.os + " " + sp.mach.os_version + "  ·  " + sp.mach.arch + "  ·  " + (sp.mach.cpu || "") }
                Txt { width: parent.width; kind: "fine"; tone: 2; elide: Text.ElideRight; wrapMode: Text.NoWrap
                    text: !sp.mach ? "" : Math.round(sp.mach.ram_bytes / 1073741824) + " GB memory  ·  " + sp.gpuText(sp.mach) }
                Txt { width: parent.width; kind: "fine"; elide: Text.ElideMiddle; wrapMode: Text.NoWrap
                    color: sp.mach && !sp.mach.writable ? Theme.amber : Theme.ink3
                    text: !sp.mach ? "" : sp.size(sp.mach.disk_free_bytes) + " free at " + sp.mach.data_dir + (sp.mach.writable ? "" : "  ·  cannot be written to") } }
            Btn { id: lookBtn; objectName: "setupLookAgain"; small: true; kind: "quiet"; icon: "refresh_cw"; text: "Look again"
                anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter
                onClicked: run(function () { return sp.loadInv(true) }) } }
        Row { spacing: 8; visible: !!sp.inv
            Repeater { model: sp.inv ? [
                    { k: "Programs", v: sp.countOf(sp.inv.programs, function (p) { return p.found }) + " of " + sp.inv.programs.length + " found" },
                    { k: "Agents", v: sp.countOf(sp.inv.agents, function (a) { return a.found }) + " found" },
                    { k: "Modules", v: sp.countOf(sp.inv.modules, function (m) { return m.state === "ready" || m.state === "builtin" }) + " ready"
                                       + (sp.countOf(sp.inv.modules, function (m) { return m.state === "broken" }) ? "  ·  " + sp.countOf(sp.inv.modules, function (m) { return m.state === "broken" }) + " broken" : "") },
                    { k: "Printers", v: sp.inv.purpose.printing ? (sp.inv.printers.count + " set up") : "printing is off" }] : []
                Rectangle { required property var modelData; height: 30; radius: 15; width: chip.implicitWidth + 24; color: sp.glass3; border.color: Theme.rule
                    Txt { id: chip; anchors.centerIn: parent; kind: "fine"; tone: 2; text: modelData.k + "  " + modelData.v } } } }
    }
}
