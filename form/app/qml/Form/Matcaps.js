.pragma library
// The matcap library (wave M): looks for reading a form, each lit from the eye so it never changes as you orbit.
// The order is the shader's: shaders/clay.frag draws matcap i at uShade = 5 + i with uFlat = base, and its own table
// of highlight, wrap and reflection per i (tests/test_matcaps.py keeps the two the same length).
var LIST = [
    { id: "pearl", name: "Pearl", base: "#e9e4da", note: "Soft and warm, a satin highlight" },
    { id: "graphite", name: "Graphite", base: "#3b3e44", note: "Dark with a sharp highlight: edges and creases" },
    { id: "wax", name: "Red wax", base: "#b0413e", note: "Glossy wax: curvature in the highlight" },
    { id: "jade", name: "Jade", base: "#5f9e86", note: "Wrapped light, a stone's depth" },
    { id: "steel", name: "Steel", base: "#9aa0a6", note: "A studio's reflection: flatness and waviness" },
    { id: "blueclay", name: "Blue clay", base: "#6c8fb3", note: "Matte, no highlight: the silhouette of the form" },
    { id: "gold", name: "Gold", base: "#c9a24a", note: "A warm reflection: continuity across blends" }
]
function index(id) { for (var i = 0; i < LIST.length; i++) if (LIST[i].id === id) return i; return 0 }
function base(id) { return LIST[index(id)].base }
function byId(id) { return LIST[index(id)] }
