import QtQuick
import FormNative

// Markdown as agents write it (replies, release notes). `source` is the Markdown; it is turned into rich text by
// form/app/markdown.py, which lays lists out on the app's grid: Qt's own Markdown gives every list a 40 px indent.
// Links open outside. `text` holds the rich text, so the words of a reply are still found by the interface tests.
// A Prose: the words can be selected and copied (owner feedback 12-05).
Prose {
    id: md
    property string source: ""
    property bool revs: false            // "r04" in a reply links to that revision (agent replies only)
    property var cites: []               // [[index, [figures]]]: numbers that stand in a source's tool result get its index (form/cite.py)
    readonly property var look: ({ revs: revs, mono: Theme.mono, code_bg: String(Theme.well), rule: String(Theme.plate4), muted: String(Theme.ink3), link: String(Theme.datum),
                                   code_px: Theme.tBody - 1, head_px: Theme.tLead, cites: cites, fig_bg: String(Theme.plate3) })
    // while a reply is being written a caret stands after its last word. It is part of the text (a mark the words
    // carry to the end of the last line), so it costs nothing to place and never lags the words.
    property bool caret: false
    readonly property string _mark: "\uE000"
    function _cut(html) {
        if (!caret) return html
        var bar = "<span style=\"color:" + String(Theme.datum) + ";\">\u258F</span>"
        return html.indexOf(_mark) >= 0 ? html.replace(_mark, bar) : html
    }
    textFormat: TextEdit.RichText
    wrapMode: TextEdit.Wrap                    // words where it can, anywhere where it must: a long line of code stays inside the column
    // The words are given to the text once, when everything else about it is set (its font, its line height, its
    // width). Rich text that already holds its words is laid out again for each of those as the item is being made,
    // and at width 0 it breaks after every word: a reply of a thousand characters took 20 to 55 ms to make instead
    // of 4 (measured: scratch profile of this item, made ten times), which is what made a long conversation stutter
    // as its replies scrolled into view.
    property bool _made: false
    Component.onCompleted: _made = true
    // The line height is written into the rich text block by block (fixLines false), so a reply is laid out once at
    // its final height; and it is given as `rich`, which reaches the document only when it really changed
    fixLines: false
    function _lines(html) {
        var pct = Math.round(lineHeight * 100)
        return html.replace(/<(p|td|th|h[1-6]|pre|div|li|blockquote)(\s[^>]*)?>/g, function (m, tag, rest) {
            rest = rest || ""
            return "<" + tag + (rest.indexOf('style="') >= 0 ? rest.replace('style="', 'style="line-height:' + pct + '%;') : rest + ' style="line-height:' + pct + '%;"') + ">" })
    }
    rich: !_made || source === "" || width <= 0 ? "" : _lines(_cut(Bridge.markdown(caret ? source + (/```\s*$/.test(source) && (source.match(/```/g) || []).length % 2 === 0 ? "\n\n" : "") + _mark : source, look)))
    lineHeight: 1.45
    color: Theme.ink
}
