import QtQuick

// What an agent wrote, as it is drawn in the conversation: its prose as Markdown (Md.qml) and each fenced block of
// code as an item of its own (CodeBlock.qml), one under the other. The split is on the fences alone (a line of three
// backticks opens a block, the next one closes it; a block still open at the end is code, which is what a reply being
// written looks like). The pieces are counted, not listed: while a reply grows, the piece being written gets its new
// words and the ones above it are left as they are.
Column {
    id: rp
    property string source: ""
    property bool revs: false
    property var cites: []
    property bool caret: false               // a caret after the last word, while the reply is being written
    // what its pieces draw, one after the other (the rich text of its prose, the code of its blocks): what the
    // interface tests read as the reply's text
    property int _rev: 0
    readonly property string text: {
        _rev
        var t = ""
        for (var i = 0; i < pieces.count; i++) { var it = pieces.itemAt(i); if (it && it.item) t += it.item.text }
        return t
    }
    spacing: 9
    readonly property var segs: split(source)
    function split(src) {
        var out = [], lines = String(src || "").split("\n"), buf = [], code = false, lang = ""
        function flush(isCode, open) {
            var t = buf.join("\n")
            if (isCode ? (t !== "" || open) : t.trim() !== "") out.push({ code: isCode, lang: isCode ? lang : "", text: isCode ? t : t.replace(/^\n+|\n+$/g, "") })
            buf = []
        }
        for (var i = 0; i < lines.length; i++) {
            var m = /^ {0,3}```+\s*([A-Za-z0-9_+.#-]*)\s*$/.exec(lines[i])
            if (!code && m) { flush(false, false); code = true; lang = m[1] }
            else if (code && m && m[1] === "") { flush(true, false); code = false }
            else buf.push(lines[i])
        }
        flush(code, code)
        return out
    }
    Repeater {
        id: pieces
        model: rp.segs.length
        // (no width on the Loader: one that has a width sizes its item once more, and rich text is laid out again)
        Loader {
            id: piece
            required property int index
            readonly property var seg: rp.segs[index] || ({ code: false, lang: "", text: "" })
            readonly property bool last: index === rp.segs.length - 1
            // a reply being written is a label (MdLive), one written is selectable text (Md)
            sourceComponent: seg.code ? cCode : rp.caret ? cLive : cProse
            onLoaded: rp._rev++
            Connections { target: piece.item; function onTextChanged() { rp._rev++ } }
            Component { id: cProse; Md { objectName: "replyProse"; width: rp.width; source: piece.seg.text; revs: rp.revs; cites: rp.cites; caret: rp.caret && piece.last } }
            Component { id: cLive; MdLive { objectName: "replyProse"; width: rp.width; source: piece.seg.text; revs: rp.revs; cites: rp.cites; caret: piece.last } }
            Component { id: cCode; CodeBlock { width: rp.width; code: piece.seg.text; lang: piece.seg.lang; caret: rp.caret && piece.last } }
        }
    }
}
