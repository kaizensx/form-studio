import QtQuick
import QtQuick.Controls

// The transcript's scroller: a column of blocks of very different heights (a line, a page of code, a card with a
// picture), of which only those near the view exist.
//
// A ListView guesses the height of every row it has not made from the average of those it has, and guesses again on
// every move: over a long conversation the content's height swung by tens of thousands of pixels while scrolling,
// the scroll bar's thumb jumped with it, "at the end" was true long before the end, and a view sent to its end
// landed short of it. Here every block has a place that is kept:
//
//   - a block not made yet has an estimate (`estimate(row)`), and its measured height from then on;
//   - when a block's height turns out different, the blocks on the far side of it from the reader move, never what
//     is on screen: one that starts above the view grows upward, any other grows downward. The place the view looks
//     at (contentY) is never rewritten for it, so a hand on the trackpad is never fought;
//   - what the view shows is made at once; a little beyond it is made ahead, one block a frame, so a scroll at
//     reading speed rarely waits for a block to be laid out;
//   - `stick`: at its end the view follows what is added (with a short glide while a reply is being written); a
//     reader who has scrolled away is left where they are and `unseen` counts what arrived meanwhile.
//
// The model is a ListModel whose rows are changed in place, added at the end and removed from the end
// (Talk.qml sync). The delegate is made with { index, k, j, born } and owns its height.
Flickable {
    id: fv
    property var model: null
    property Component delegate: null
    property Component footer: null          // one item after the last block (what is being written right now)
    property real spacing: 14
    property real padTop: 16
    property real padBottom: 12
    property var estimate: null              // function (row) → px, for a block that was never made at this width
    property bool stick: true                // follow the newest block; false once the reader scrolls away from it
    property bool glide: false               // follow with a short glide instead of at once
    property bool hold: false                // the pane is travelling: nobody scrolled, `stick` stays
    property int unseen: 0                   // blocks added while the reader was elsewhere
    property real ahead: 700                 // blocks are made this far beyond the view
    property real keep: 2200                 // and kept until this far from it
    readonly property int count: _n
    readonly property real fullHeight: _end - _start
    readonly property real fromEnd: Math.max(0, _end - height - contentY)

    property int _n: 0
    property var _top: []                    // where each block starts, in content coordinates
    property var _h: []                      // its height: measured, or the estimate
    property var _it: []                     // its item while it exists
    property int _lo: 0                      // blocks [_lo, _hi) exist
    property int _hi: 0
    property real _start: 0                  // the top of everything (the first block's top less padTop)
    property real _end: 0
    property Item _foot: null
    property bool _auto: false               // this view is moving itself
    property bool _busy: false
    property bool _making: false
    property real _wasY: 0
    property int _dir: 1                     // which way the reader last went: blocks are made ahead on that side first

    clip: true
    boundsBehavior: Flickable.StopAtBounds
    pixelAligned: true
    contentWidth: width
    // (contentHeight and topMargin are set by _bounds, not bound: the view answers a new height by moving, which
    // makes blocks, which changes the height again, and a binding would call that a loop)

    function _gap() { return Math.max(0, _end - height - contentY) }      // (not `fromEnd`: a handler can run before that binding is brought up to date)
    function _est(i) { var e = estimate ? estimate(model.get(i)) : 80; return Math.max(1, Math.round(e || 80)) }
    function _footH() { return _foot ? Math.ceil(_foot.height) : 0 }
    function _bounds() {
        var base = _n ? _top[_n - 1] + _h[_n - 1] : _start + padTop
        if (_foot && _foot.y !== base) _foot.y = base
        var s = _n ? _top[0] - padTop : _start, e = base + _footH() + padBottom
        if (s !== _start) _start = s
        if (e !== _end) _end = e
        if (topMargin !== -s) topMargin = -s
        if (contentHeight !== e) contentHeight = e
    }
    function _shift(from, to, d) {
        for (var i = from; i < to; i++) { _top[i] += d; var it = _it[i]; if (it) it.y = _top[i] }
    }
    // a block's height is now h: what is on screen stays where it is
    function _resize(i, h) {
        h = Math.ceil(h)
        var d = h - _h[i]
        if (d === 0) return
        _h[i] = h
        if (!stick && _top[i] < contentY) _shift(0, i + 1, -d)
        else _shift(i + 1, _n, d)
        _bounds()
        _settle()
    }
    function _took(it) { var i = it.index; if (_it[i] === it) _resize(i, it.height) }
    function _make(i) {
        var row = model.get(i)
        _making = true
        var it = delegate.createObject(contentItem, { index: i, k: row.k, j: row.j, born: row.born || 0 })
        _making = false
        _it[i] = it
        it.y = _top[i]
        it.heightChanged.connect(function () { if (!fv._making) fv._took(it) })
        _took(it)
    }
    function _kill(i) { var it = _it[i]; if (it) { it.visible = false; it.destroy(); _it[i] = undefined } }
    function _first(y) {           // the first block that ends at or after y
        var a = 0, b = _n - 1
        while (a < b) { var m = (a + b) >> 1; if (_top[m] + _h[m] >= y) b = m; else a = m + 1 }
        return a
    }
    function _last(y) {            // the last block that starts at or before y
        var a = 0, b = _n - 1
        while (a < b) { var m = (a + b + 1) >> 1; if (_top[m] <= y) a = m; else b = m - 1 }
        return a
    }
    function _snap() {
        var to = Math.max(_start, _end - height)
        if (Math.abs(to - contentY) < 0.5) return
        follow.stop(); _auto = true; contentY = to; _auto = false
    }
    // Make what the view shows, now; `budget` blocks beyond it; let go of what is far. True while more could be made.
    function _realise(budget) {
        if (_busy || !model || !delegate || height <= 0) return false
        _busy = true
        var more = false
        if (_n > 0) {
            for (var pass = 0; pass < 12; pass++) {
                var va = _first(contentY - 24), vb = _last(contentY + height + 24), made = false
                if (_hi <= va || _lo > vb) { for (var x = _lo; x < _hi; x++) _kill(x); _lo = _hi = va }
                while (_lo > va) { _make(--_lo); made = true }
                while (_hi <= vb) { _make(_hi++); made = true }
                if (stick && !follow.running) _snap()
                if (!made) break
            }
            var ba = _first(contentY - ahead), bb = _last(contentY + height + ahead)
            while (budget > 0 && (_lo > ba || _hi <= bb)) {
                if (_hi <= bb && (_dir > 0 || _lo <= ba)) _make(_hi++); else _make(--_lo)
                budget--
                if (stick && !follow.running) _snap()
                ba = _first(contentY - ahead); bb = _last(contentY + height + ahead)
            }
            more = _lo > ba || _hi <= bb
            while (_lo < _hi && _top[_lo] + _h[_lo] < contentY - keep) _kill(_lo++)
            while (_hi > _lo && _top[_hi - 1] > contentY + height + keep) _kill(--_hi)
        }
        _busy = false
        if (more && !warm.running) warm.start()
        return more
    }
    Timer { id: warm; interval: 12; repeat: true; onTriggered: if (!fv._realise(1)) stop() }
    NumberAnimation { id: follow; target: fv; property: "contentY"; duration: 180; easing.type: Easing.OutCubic }

    // the content changed: follow it if the reader is at its end, and make what is now in view
    function _settle() {
        if (stick && !dragging && !hold) toEnd(glide)
        _realise(0)
    }
    function toEnd(soft) {
        var to = Math.max(_start, _end - height)
        if (Math.abs(to - contentY) < 0.5) { if (!follow.running) return }
        if (soft && !Theme.reduced && Math.abs(to - contentY) < height * 0.6) { follow.to = to; follow.restart() }
        else _snap()
    }
    function latest() { stick = true; unseen = 0; toEnd(_gap() < height * 1.5); _realise(0); if (!follow.running) _snap() }
    function positionViewAtEnd() { _snap(); _realise(0); _snap() }
    function positionViewAtBeginning() { positionViewAtIndex(0) }
    function positionViewAtIndex(i, mode) {
        if (_n === 0) return
        i = Math.max(0, Math.min(_n - 1, i))
        for (var p = 0; p < 4; p++) {
            if (_it[i] && _top[i] >= contentY && _top[i] + _h[i] <= contentY + height) break
            var to = Math.max(_start, Math.min(_top[i] - padTop, Math.max(_start, _end - height)))
            follow.stop(); _auto = true; contentY = to; _auto = false
            _realise(0)
        }
    }
    function itemAtIndex(i) { return _it[i] || null }
    function itemAt(x, y) {
        for (var i = _lo; i < _hi; i++) if (y >= _top[i] && y < _top[i] + _h[i]) return _it[i] || null
        return null
    }

    function rebuild() {
        follow.stop()
        for (var x = _lo; x < _hi; x++) _kill(x)
        _top = []; _h = []; _it = []; _lo = _hi = 0
        _n = model ? model.count : 0
        var y = padTop
        for (var i = 0; i < _n; i++) { _h[i] = _est(i); _top[i] = y; y += _h[i] + spacing }
        _start = 0; unseen = 0
        _bounds()
        if (stick) _snap(); else { _auto = true; contentY = Math.max(_start, Math.min(contentY, _end - height)); _auto = false }
        _realise(0)
    }
    function _added(first, last) {
        if (first !== _n) { rebuild(); return }
        for (var i = first; i <= last; i++) {
            _n = i + 1
            _h[i] = _est(i)
            _top[i] = i ? _top[i - 1] + _h[i - 1] + spacing : _start + padTop
        }
        if (!stick) unseen += last - first + 1
        _bounds()
        _soon()
    }
    // Rows come one at a time (a saved conversation of 180 blocks is 180 additions): the view is brought up to date
    // once they are all in, not after each. Made after each, every block of the conversation was laid out as it
    // passed the end of the view, and opening a long conversation held the window for over a second.
    function _soon() { Qt.callLater(_settle) }
    function _removed(first, last) {
        if (last !== _n - 1) { rebuild(); return }
        for (var i = first; i <= last; i++) _kill(i)
        _top.length = first; _h.length = first; _it.length = first
        _n = first
        _hi = Math.min(_hi, _n); _lo = Math.min(_lo, _hi)
        if (_n === 0) _start = 0
        _bounds()
        if (!stick && contentY > Math.max(_start, _end - height)) _snap()
        _soon()
    }
    function _changed(a, b) {
        for (var i = a; i <= b && i < _n; i++) {
            var it = _it[i], row = model.get(i)
            if (it) { if (it.k !== row.k) it.k = row.k; if (it.j !== row.j) it.j = row.j }
            else _resize(i, _est(i))
        }
    }
    Connections { target: fv.model; ignoreUnknownSignals: true
        function onRowsInserted(parent, first, last) { fv._added(first, last) }
        function onRowsRemoved(parent, first, last) { fv._removed(first, last) }
        function onDataChanged(tl, br) { fv._changed(tl.row, br.row) }
        function onModelReset() { fv.rebuild() } }

    onContentYChanged: {
        if (contentY !== _wasY) { _dir = contentY > _wasY ? 1 : -1; _wasY = contentY }
        // any move this view did not make itself is the reader's
        if (!_auto && !follow.running && !hold) {
            var s = _gap() < 2
            if (s !== stick) stick = s
            if (s && unseen) unseen = 0
        }
        _realise(0)
    }
    onMovingChanged: if (moving && follow.running) { follow.stop(); stick = _gap() < 2 }
    // (a new height is answered a moment later, not inside the change: blocks made for it change fullHeight, which
    // the pane that holds this view grows by, which changed this height again inside its own handler: a loop)
    onHeightChanged: Qt.callLater(_settle)
    onWidthChanged: _settle()
    onHoldChanged: if (!hold) _settle()
    onModelChanged: rebuild()
    Component.onCompleted: {
        if (footer) {
            _foot = footer.createObject(contentItem)
            _foot.heightChanged.connect(function () { fv._bounds(); fv._settle() })
        }
        rebuild()
    }
}
