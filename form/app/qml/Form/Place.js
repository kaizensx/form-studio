.pragma library
// Collision-aware placement for anything that floats beside a point (a pointer, a row), one axis at a time:
//     along(p, size, room, gap, margin)
// stands `gap` after p; if that would cross the far edge, `gap` before it; then it is kept `margin` inside both
// edges (a card larger than the room starts at the margin). RowPreview uses it; Pop and Tip get the same from
// Popup.margins.
function along(p, size, room, gap, margin) {
    if (!(room > 0)) return p + gap
    var v = p + gap
    if (v + size > room - margin) v = p - gap - size
    return Math.max(margin, Math.min(v, room - size - margin))
}
