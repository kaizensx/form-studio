.pragma library
// A whole set of Theme tokens from three colours (wave W), and the high-contrast set. Plain JavaScript: Theme.qml
// reads tokens(look, seeds, dark) and uses a token only where it is given, so the standard theme is untouched.
//
//   seeds: { surface, ink, accent } as "#rrggbb". The surface sets the room and decides dark or light (isDark); the
//   panes step from it towards white (higher = nearer the light, in both). Text, the accent and the meaning colours
//   are moved towards white or black, in small steps, until they reach their contrast on the panes they sit on
//   (WCAG 2.x contrast ratio, relative luminance in linear light). Every pair checked is in `checks`, with the ratio
//   reached and the ratio needed, so Settings can show it and a test can prove it.
//
//   Needed: body text 7:1 (AAA) on every pane, secondary text 4.5:1, quiet text 3:1, the accent and the meaning
//   colours 3:1 against the panes (a non-text mark, WCAG 1.4.11) and 4.5:1 for words written in them, ink on a filled
//   accent button 4.5:1.

var NEED = { ink: 7.0, ink2: 4.5, ink3: 3.0, mark: 3.0, markText: 4.5, onFill: 4.5 }

function _clamp(x) { return Math.max(0, Math.min(1, x)) }
function parse(hex) {
    var h = String(hex || "").trim().replace(/^#/, "")
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2]
    if (!/^[0-9a-fA-F]{6}$/.test(h)) return null
    return [parseInt(h.slice(0, 2), 16) / 255, parseInt(h.slice(2, 4), 16) / 255, parseInt(h.slice(4, 6), 16) / 255]
}
function valid(hex) { return parse(hex) !== null }
function hex(c) {
    function two(v) { var s = Math.round(_clamp(v) * 255).toString(16); return s.length < 2 ? "0" + s : s }
    return "#" + two(c[0]) + two(c[1]) + two(c[2])
}
function _lin(v) { return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4) }
function _srgb(v) { return v <= 0.0031308 ? 12.92 * v : 1.055 * Math.pow(v, 1 / 2.4) - 0.055 }
function luminance(c) { c = typeof c === "string" ? parse(c) : c; return 0.2126 * _lin(c[0]) + 0.7152 * _lin(c[1]) + 0.0722 * _lin(c[2]) }
function contrast(a, b) {
    var la = luminance(a), lb = luminance(b)
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05)
}
// a mix in linear light (what the eye adds), t of b into a
function mix(a, b, t) {
    a = typeof a === "string" ? parse(a) : a; b = typeof b === "string" ? parse(b) : b
    return [0, 1, 2].map(function (i) { return _srgb(_lin(a[i]) * (1 - t) + _lin(b[i]) * t) })
}
function isDark(surface) { var c = parse(surface); return c ? luminance(c) < 0.18 : true }

// c moved towards white or black (the way that parts it from every background) until it reaches `need` against
// all of them; the first step that does is taken, so the colour stays as near the seed as the contrast allows
function ensure(c, bgs, need) {
    c = typeof c === "string" ? parse(c) : c
    var lumBg = bgs.map(luminance), lmax = Math.max.apply(null, lumBg), lmin = Math.min.apply(null, lumBg)
    var toward = (luminance(c) >= (lmax + lmin) / 2) ? [1, 1, 1] : [0, 0, 0]
    // a pale colour on a pale room cannot go whiter than white: then darken instead
    if (toward[0] === 1 && (1.05) / (lmax + 0.05) < need) toward = [0, 0, 0]
    if (toward[0] === 0 && (lmin + 0.05) / 0.05 < need) toward = [1, 1, 1]
    for (var k = 0; k <= 40; k++) {
        var t = k / 40, m = parse(hex(mix(c, toward, t)))          // measured as it will be drawn: 8 bits a channel
        if (bgs.every(function (b) { return contrast(m, b) >= need })) return m
    }
    return toward
}
function _worst(c, bgs) { return Math.min.apply(null, bgs.map(function (b) { return contrast(c, b) })) }

function _alpha(c, a) { var s = Math.round(_clamp(a) * 255).toString(16); return "#" + (s.length < 2 ? "0" + s : s) + hex(c).slice(1) }

function fromSeeds(seeds) {
    var S = parse(seeds.surface) || parse("#101114"), I = parse(seeds.ink) || parse("#f2f1ee"), A = parse(seeds.accent) || parse("#3ee6ff")
    var dark = luminance(S) < 0.18, W = [1, 1, 1], K = [0, 0, 0]
    // the panes' steps, in linear light: small on graphite (each a few per cent nearer white), large on paper
    var up = dark ? [0.0, 0.005, 0.009, 0.016, 0.03] : [0.0, 0.3, 0.55, 0.92, -0.06]
    function step(t) { return parse(hex(t >= 0 ? mix(S, W, t) : mix(S, K, -t))) }     // as drawn: 8 bits a channel
    // a mid-tone surface leaves no text colour 7:1 on it: the surface itself moves (darker for a dark room, lighter
    // for a light one) until white or black text can reach it on every pane, and the result says it moved
    var moved = false
    for (var k0 = 0; k0 < 60; k0++) {
        var ok = dark ? luminance(step(up[3])) <= 0.1 : luminance(S) >= 0.31
        if (ok) break
        S = dark ? mix(S, K, 0.12) : mix(S, W, 0.12)
        moved = true
    }
    var t = {}
    t.dark = dark
    t.surfaceMoved = moved
    S = parse(hex(S))
    var plate = S, plate1 = step(up[1]), plate2 = step(up[2]), plate3 = step(up[3]), plate4 = step(up[4])
    var panes = [plate, plate1, plate2, plate3]
    t.frame = hex(plate); t.plate = hex(plate); t.plate1 = hex(plate1); t.plate2 = hex(plate2); t.plate3 = hex(plate3); t.plate4 = hex(plate4)
    t.well = hex(dark ? mix(S, K, 0.12) : mix(S, W, 0.85))
    var ink = ensure(I, panes, NEED.ink)
    t.ink = hex(ink)
    t.ink2 = hex(ensure(mix(ink, S, 0.4), panes, NEED.ink2))
    t.ink3 = hex(ensure(mix(ink, S, 0.58), panes, NEED.ink3))
    t.ink4 = hex(mix(ink, S, 0.72))
    t.lineBase = hex(dark ? W : mix(ink, K, 0.4))
    var accent = ensure(A, panes, NEED.markText)
    t.datum = hex(accent); t.blueprint = t.datum
    t.datumHi = hex(dark ? mix(accent, W, 0.3) : mix(accent, K, 0.18))
    t.datumInk = hex(contrast(accent, K) >= contrast(accent, W) ? mix(S, K, 0.6) : W)
    if (contrast(parse(t.datumInk), accent) < NEED.onFill) t.datumInk = hex(contrast(accent, K) >= contrast(accent, W) ? K : W)
    t.send = t.ink; t.sendInk = hex(contrast(ink, plate) >= 7 ? plate : (luminance(ink) > 0.5 ? K : W))
    t.sendHi = hex(dark ? mix(ink, W, 0.5) : mix(ink, W, 0.12))
    // the meaning colours keep their hue and their meaning; only their lightness moves to read on these panes
    var base = dark ? { pass: "#7bd88f", amber: "#f2c36b", signal: "#ff6f51", annotate: "#c7b2ff" }
                    : { pass: "#1a7a3a", amber: "#a86a00", signal: "#cf3a1c", annotate: "#6f49cc" }
    for (var k in base) t[k] = hex(ensure(parse(base[k]), panes, NEED.markText))
    t.glassSolid = _alpha(mix(S, W, dark ? 0.06 : 0.4), 0.95)
    t.room = [hex(mix(S, K, dark ? 0.1 : 0.04)), hex(plate), hex(step(dark ? 0.06 : 0.3)), hex(mix(S, K, dark ? 0.06 : 0.05))]
    t.benchGround = hex(mix(S, K, dark ? 0.35 : 0.04))
    t.benchPool = hex(dark ? mix(S, accent, 0.06) : mix(S, W, 0.85))
    t.benchPlate = hex(dark ? step(0.08) : mix(S, K, 0.14))
    t.benchGrid = hex(dark ? step(0.14) : mix(S, K, 0.22))
    t.benchEdge = hex(mix(ink, S, 0.6))
    t.checks = checks(t, panes)
    return t
}

// the high-contrast set: black and white panes, text at the extremes, solid panes (no glass), firm rules
function contrastSet(dark) {
    var t = { dark: dark, solid: true }
    if (dark) {
        t.frame = t.plate = "#000000"; t.plate1 = "#0a0a0a"; t.plate2 = "#111111"; t.plate3 = "#1a1a1a"; t.plate4 = "#2a2a2a"; t.well = "#000000"
        t.ink = "#ffffff"; t.ink2 = "#e8e8e8"; t.ink3 = "#c4c4c4"; t.ink4 = "#9a9a9a"; t.lineBase = "#ffffff"
        t.datum = t.blueprint = "#3ef0ff"; t.datumHi = "#9af7ff"; t.datumInk = "#000000"
        t.pass = "#7dff9b"; t.amber = "#ffd166"; t.signal = "#ff8a70"; t.annotate = "#d9c8ff"
        t.send = "#ffffff"; t.sendInk = "#000000"; t.sendHi = "#e8e8e8"
        t.glassSolid = "#f2000000"; t.room = ["#000000", "#000000", "#0a0a0a", "#000000"]
        t.benchGround = "#000000"; t.benchPool = "#0b1418"; t.benchPlate = "#1a1a1a"; t.benchGrid = "#3a3a3a"; t.benchEdge = "#bdbdbd"
        t.rule = "#59ffffff"; t.rule2 = "#80ffffff"; t.rule3 = "#b3ffffff"
    } else {
        t.frame = t.plate = "#ffffff"; t.plate1 = "#ffffff"; t.plate2 = "#ffffff"; t.plate3 = "#ffffff"; t.plate4 = "#e6e6e6"; t.well = "#ffffff"
        t.ink = "#000000"; t.ink2 = "#1f1f1f"; t.ink3 = "#3d3d3d"; t.ink4 = "#6b6b6b"; t.lineBase = "#000000"
        t.datum = t.blueprint = "#004a5e"; t.datumHi = "#00303d"; t.datumInk = "#ffffff"
        t.pass = "#0b5a25"; t.amber = "#6e4500"; t.signal = "#a3240b"; t.annotate = "#4a2a9e"
        t.send = "#000000"; t.sendInk = "#ffffff"; t.sendHi = "#2b2b2b"
        t.glassSolid = "#f8ffffff"; t.room = ["#f2f2f2", "#ffffff", "#ffffff", "#f2f2f2"]
        t.benchGround = "#f2f2f2"; t.benchPool = "#ffffff"; t.benchPlate = "#d0d0d0"; t.benchGrid = "#9a9a9a"; t.benchEdge = "#404040"
        t.rule = "#59000000"; t.rule2 = "#80000000"; t.rule3 = "#b3000000"
    }
    t.checks = checks(t, [parse(t.plate), parse(t.plate1), parse(t.plate2), parse(t.plate3)])
    return t
}

function checks(t, panes) {
    function row(name, what, fg, need, bgs) {
        var r = _worst(parse(fg), bgs || panes)
        return { name: name, what: what, ratio: Math.round(r * 10) / 10, need: need, pass: r >= need - 1e-6 }
    }
    return [row("ink", "Text on every pane", t.ink, NEED.ink),
            row("ink2", "Secondary text", t.ink2, NEED.ink2),
            row("ink3", "Quiet text", t.ink3, NEED.ink3),
            row("datum", "The accent, as words", t.datum, NEED.markText),
            row("pass", "Pass", t.pass, NEED.markText),
            row("amber", "Review", t.amber, NEED.markText),
            row("signal", "Fail", t.signal, NEED.markText),
            row("datumInk", "Text on the accent", t.datumInk, NEED.onFill, [parse(t.datum)]),
            row("sendInk", "Text on a filled button", t.sendInk, NEED.onFill, [parse(t.send)])]
}

// the set Theme.qml reads: {} for the standard theme (every token keeps its own value)
function tokens(look, seeds, dark) {
    if (look === "seeds") return fromSeeds(seeds || {})
    if (look === "contrast") return contrastSet(!!dark)
    return {}
}

// starting points for the three colours
var PRESETS = [
    { name: "Graphite", surface: "#101114", ink: "#f2f1ee", accent: "#3ee6ff" },
    { name: "Paper", surface: "#eeece8", ink: "#161616", accent: "#06708d" },
    { name: "Ink blue", surface: "#0d1626", ink: "#e9eef7", accent: "#7aa2ff" },
    { name: "Workshop", surface: "#1a1714", ink: "#f4ede2", accent: "#ff9f43" },
    { name: "Sage", surface: "#e7ece6", ink: "#17211b", accent: "#2f7d55" },
    { name: "Plum", surface: "#17111c", ink: "#f3ecf7", accent: "#d38cff" }
]
