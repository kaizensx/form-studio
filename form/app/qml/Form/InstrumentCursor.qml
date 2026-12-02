import QtQuick
import "F.js" as F

// The pointer as an instrument, in the tools where position is the point (Measure, Section, a sketch): two hairlines
// across the view through the pointer with a gap round it, a short ruler of ticks in real millimetres (1, 5, 10, 50 or
// 100 mm a tick, whichever lands 6-12 px apart at this zoom), a dot on the exact spot and a live readout with the
// snap word. It follows pointer events (no timer, no loop); on a GPU with one frame of easing, in software it snaps.
// Everything it says is also in the Measure panel or the sketch, so nothing exists only here.
Item {
    id: ic
    property point at: Qt.point(0, 0)        // the pointer, in this item's pixels
    property real mmPerPx: 0.1               // the scale at the depth of what is under the pointer
    property string readout: ""              // "X 12.40  Y 0.00  Z 8.00 mm"
    property string snap: ""                 // VERTEX, MIDPOINT, ON FACE...
    enabled: false
    Accessible.ignored: true
    readonly property bool soft: !Theme.reduced && GraphicsInfo.api !== GraphicsInfo.Software
    // the shown position: eased by one frame where frames are cheap
    property real px: at.x
    property real py: at.y
    Behavior on px { enabled: ic.soft; NumberAnimation { duration: 16 } }
    Behavior on py { enabled: ic.soft; NumberAnimation { duration: 16 } }
    readonly property real step: { var s = [0.1, 0.5, 1, 5, 10, 50, 100, 500]; for (var i = 0; i < s.length; i++) if (s[i] / Math.max(1e-6, mmPerPx) >= 6) return s[i]; return 1000 }
    readonly property real stepPx: step / Math.max(1e-6, mmPerPx)
    readonly property color hair: Theme.alpha(Theme.ink, 0.22)
    readonly property int gap: Theme.s2
    // the free stage the hairlines run across (the panes and the top row stay clean)
    property real l: 0
    property real t: 0
    property real r: width
    property real b: height
    // hairlines, broken round the pointer
    Rectangle { x: ic.l; y: Math.round(ic.py); width: Math.max(0, ic.px - ic.gap - ic.l); height: 1; color: ic.hair }
    Rectangle { x: ic.px + ic.gap; y: Math.round(ic.py); width: Math.max(0, ic.r - x); height: 1; color: ic.hair }
    Rectangle { x: Math.round(ic.px); y: ic.t; width: 1; height: Math.max(0, ic.py - ic.gap - ic.t); color: ic.hair }
    Rectangle { x: Math.round(ic.px); y: ic.py + ic.gap; width: 1; height: Math.max(0, ic.b - y); color: ic.hair }
    // the ruler: ticks along each hairline within s16 of the pointer; every fifth one longer
    Repeater {
        model: Math.max(0, 2 * Math.floor(Theme.s16 / Math.max(1, ic.stepPx)))
        Item {
            required property int index
            readonly property int n: Math.floor(Theme.s16 / Math.max(1, ic.stepPx))
            readonly property int k: index < n ? index - n : index - n + 1        // -n..-1, 1..n
            readonly property real off: k * ic.stepPx
            readonly property int len: k % 5 === 0 ? 7 : 4
            Rectangle { x: Math.round(ic.px + parent.off); y: Math.round(ic.py) - parent.len; width: 1; height: parent.len; color: ic.hair }
            Rectangle { x: Math.round(ic.px) - parent.len; y: Math.round(ic.py + parent.off); width: parent.len; height: 1; color: ic.hair }
        }
    }
    Rectangle { x: ic.px - 2.5; y: ic.py - 2.5; width: 5; height: 5; radius: 2.5; color: Theme.datum }
    // the readout: lower right, flipped to stay inside, on a plate so it reads over the part
    Rectangle { x: rd.x - 5; y: rd.y - 3; width: rd.width + 10; height: rd.height + 6; radius: Theme.rXs
        color: Theme.alpha(Theme.frame, Theme.dark ? 0.7 : 0.78) }
    Column {
        id: rd
        readonly property bool flipX: ic.px + 16 + width > ic.width - 8
        readonly property bool flipY: ic.py + 14 + height > ic.height - 8
        x: flipX ? ic.px - 16 - width : ic.px + 16; y: flipY ? ic.py - 14 - height : ic.py + 14
        spacing: 1
        Txt { objectName: "instrumentRead"; visible: ic.readout !== ""; text: ic.readout; mono: true; kind: "fine"; color: Theme.ink2; wrapMode: Text.NoWrap }
        Row { spacing: 8
            Txt { visible: ic.snap !== ""; text: ic.snap; mono: true; color: Theme.datum; wrapMode: Text.NoWrap
                font.pixelSize: Theme.tEv; font.letterSpacing: Theme.evTrack }
            Txt { text: F.fmt(ic.step, ic.step < 1 ? 1 : 0) + " mm / tick"; mono: true; kind: "fine"; color: Theme.ink3; wrapMode: Text.NoWrap } }
    }
}
