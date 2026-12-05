import QtQuick
import FormNative

// Words a person reads and may want to keep: a reply, a message, a log, a result, a note. The same type as Txt (kind,
// tone, mono, lineHeight, lead), but the words can be selected with the mouse and copied (Ctrl+C / ⌘C, or the menu
// of a right click), and a link in them opens. Txt stays for labels, buttons and numbers, which are read, not kept.
// (Owner feedback 12-05: "cannot select or click text in the chat… an issue everywhere in the app".)
//
//   Prose { words: entry.text; tone: 2; width: parent.width }           plain words; a web address in them is a link
//   Prose { textFormat: TextEdit.RichText; text: html }                  rich text (Md.qml is Markdown on top of it)
//
// QML's TextEdit has no line height: Bridge.lineHeight sets it on every block of the document, so a Prose stands
// exactly where the Txt it replaces stood.
TextEdit {
    id: pr
    property string kind: "body"
    property bool mono: false
    property bool count: false
    property int tone: 1
    property real lineHeight: kind === "fine" || kind === "body" ? 1.25 : kind === "lead" ? 1.3 : 1.1
    // Plain words: shown as they are, with every web address in them a link (the words themselves are unchanged).
    // Set `words`, not `text`, for that; `text` is the TextEdit's own (plain or rich, as textFormat says).
    property string words: ""
    function _linked(w) {
        var esc = String(w).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        return esc.replace(/https?:\/\/[^\s<>"']*[^\s<>"'.,;:!?)\]]/g, function (u) {
            return "<a href=\"" + u.replace(/"/g, "&quot;") + "\" style=\"color:" + String(Theme.datum) + ";\">" + u + "</a>" })
            .replace(/\n/g, "<br>").replace(/  /g, " &nbsp;")
    }
    // Rich text to show: set `rich`, not `text`. A TextEdit given the same rich text again lays its document out anew
    // (it compares the new text with its own HTML, which never matches): a binding to `text` that was evaluated again
    // for any reason (a width read in it) dropped a selection being made and changed the height twice. `rich` only
    // reaches the document when it is different.
    property string rich: ""
    onRichChanged: { textFormat = TextEdit.RichText; text = rich }
    property bool _byWords: false
    function _apply() {
        if (!_byWords && words === "") return
        _byWords = true
        if (/https?:\/\//.test(words)) { textFormat = TextEdit.RichText; text = _linked(words) }
        else { textFormat = TextEdit.PlainText; text = words }
    }
    onWordsChanged: _apply()
    color: kind === "cap" ? Theme.ink3 : kind === "fine" ? (tone === 1 ? Theme.ink3 : [Theme.ink, Theme.ink2, Theme.ink3, Theme.ink4][tone - 1])
         : [Theme.ink, Theme.ink2, Theme.ink3, Theme.ink4][tone - 1]
    font.family: (mono || kind === "cap") && !count ? Theme.mono : Theme.sans
    font.pixelSize: ({ body: Theme.tBody, fine: Theme.tFine, cap: Theme.tCap, lead: Theme.tLead, h3: Theme.tH3, h2: Theme.tH2, h1: Theme.tH1, hero: Theme.tHero })[kind] || Theme.tBody
    font.weight: kind === "cap" ? Theme.wMedium : (kind === "h1" || kind === "h2" || kind === "h3" || kind === "hero") ? Theme.wSemi : Theme.wBody
    font.letterSpacing: kind === "cap" ? 1.1 : kind === "hero" ? -1.8 : kind === "h1" ? -1.0 : kind === "h2" ? -0.5 : kind === "h3" ? -0.3 : mono ? -0.1 : kind === "lead" ? -0.1 : 0
    font.capitalization: kind === "cap" ? Font.AllUppercase : Font.MixedCase
    font.features: count ? { "tnum": 1 } : ({})
    readonly property real lead: Math.round((lineHeight - 1) * Theme.lineBox * font.pixelSize) / 2
    topPadding: lead
    bottomPadding: -lead
    textFormat: TextEdit.PlainText
    wrapMode: TextEdit.WordWrap
    renderType: Theme.textRender
    readOnly: true
    selectByMouse: true
    selectByKeyboard: true
    persistentSelection: false
    selectionColor: Theme.alpha(Theme.datum, 0.3)
    selectedTextColor: Theme.ink
    // the plain words, whatever the format: what a test reads and what "Copy all" copies
    readonly property string plain: textFormat === TextEdit.PlainText ? text : getText(0, length)
    // false: the text carries its own line height (Md.qml writes it into its rich text)
    property bool fixLines: true
    function _lh() { if (fixLines && pr.textDocument) Bridge.lineHeight(pr.textDocument, pr.lineHeight) }
    onTextChanged: _lh()
    onLineHeightChanged: _lh()
    onWidthChanged: if (width > 0) _lh()
    Component.onCompleted: { if (rich !== "") { textFormat = TextEdit.RichText; text = rich } _apply(); _lh() }
    // a click elsewhere leaves the words unselected, as on a page
    onActiveFocusChanged: if (!activeFocus) deselect()
    onLinkActivated: function (l) { if (l.indexOf("form:rev/") === 0) Store.openRevRef(parseInt(l.slice(9))); else Bridge.openLink(l) }
    HoverHandler { enabled: pr.hoveredLink !== ""; cursorShape: Qt.PointingHandCursor }
    // right click: Copy (the selection, or all of it) and Select all
    TapHandler { acceptedButtons: Qt.RightButton
        onTapped: function (ep) { menuLd.active = true; menuLd.item.openAt(pr, ep.position.x, ep.position.y) } }
    Loader { id: menuLd; active: false
        sourceComponent: PopMenu { objectName: "proseMenu"; width: 180
            model: [{ icon: "copy", text: pr.selectedText !== "" ? "Copy" : "Copy all", keys: Theme.mac ? "⌘C" : "Ctrl+C", name: "proseCopy",
                      run: function () { if (pr.selectedText !== "") pr.copy(); else Bridge.copy(pr.plain) } },
                    { icon: "type", text: "Select all", name: "proseSelectAll", run: function () { pr.forceActiveFocus(); pr.selectAll() } }] } }
}
