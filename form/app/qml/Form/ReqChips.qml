import QtQuick

// What the brief's parser reads in what is being typed, as chips under the prompt: "4 x Ø5.2 on a 60 mm bolt circle,
// 2.4 mm wall" becomes BOLT CIRCLE and WALL, each with the requirement as the contract will state it. They are the
// numbers the kernel will be asked to check, shown before the agent starts, when a misread one costs nothing to fix.
// Asked from the engine a moment after the typing rests (POST /contract/parse: the same parser design_brief uses, on
// the text alone); what it does not recognise stays plain words and shows no chip. Nothing is shown for a prompt
// without quantities, so the row takes no room until there is something to say.
Flow {
    id: rc
    objectName: "reqChips"
    property string text: ""
    readonly property int count: rows.count
    spacing: 6
    visible: rows.count > 0
    height: visible ? implicitHeight : 0
    property int _seq: 0
    Timer { id: rest; interval: 260; onTriggered: rc.ask() }
    onTextChanged: { if (text.trim().length < 5 || !/\d/.test(text)) { rest.stop(); _seq++; take([]) } else rest.restart() }
    function ask() {
        var n = ++_seq
        Store.parseBrief(text).then(function (r) { if (n === rc._seq) rc.take(r && r.chips ? r.chips : []) }, function () {})
    }
    // the chips are brought up to date in place: one that is still read stays as it is while the typing goes on
    ListModel { id: rows }
    function take(chips) {
        for (var i = 0; i < chips.length; i++) {
            var c = { key: chips[i].kind + ":" + chips[i].text, kind: chips[i].kind, name: chips[i].name, say: chips[i].text, quote: chips[i].quote, how: chips[i].how }
            if (i >= rows.count) rows.append(c)
            else if (rows.get(i).key !== c.key) rows.set(i, c)
        }
        while (rows.count > chips.length) rows.remove(rows.count - 1)
    }
    Repeater {
        model: rows
        Rectangle {
            id: chip
            objectName: "reqChip"
            required property string name
            required property string say
            required property string quote
            required property string how
            required property int index
            readonly property string title: name
            width: Math.min(rc.width, cn.implicitWidth + cv.implicitWidth + 27); height: 24; radius: 12
            color: Theme.alpha(Theme.datum, ch.hovered ? 0.16 : 0.1); border.width: 1; border.color: Theme.alpha(Theme.datum, 0.24)
            Behavior on color { Tint {} }
            // a chip arrives with a fade and a short rise; one that is no longer read simply goes
            opacity: 0; transform: Translate { id: up; y: Theme.shift(4) }
            Component.onCompleted: arrive.start()
            ParallelAnimation { id: arrive
                Glide { target: chip; property: "opacity"; to: 1; duration: Theme.pop }
                Glide { target: up; property: "y"; to: 0; duration: Theme.move(Theme.pop) } }
            Accessible.role: Accessible.StaticText
            Accessible.name: name + ": " + say + ", " + how
            Txt { id: cn; x: 10; anchors.verticalCenter: parent.verticalCenter; kind: "cap"; color: Theme.strong(Theme.datum); wrapMode: Text.NoWrap; text: chip.name }
            Txt { id: cv; x: cn.x + cn.implicitWidth + 7; width: parent.width - x - 10; anchors.verticalCenter: parent.verticalCenter
                mono: true; font.pixelSize: Theme.tCap; tone: 2; wrapMode: Text.NoWrap; elide: Text.ElideRight; text: chip.say }
            HoverHandler { id: ch }
            Tip { show: ch.hovered; text: "Read from “" + chip.quote + "”: " + chip.how + ". The design will be checked against it." }
        }
    }
}
