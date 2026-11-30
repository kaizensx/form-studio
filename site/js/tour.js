// The tour: Form Studio's window drawn in code, one chapter per thing it does. The layout follows the app as it is
// built today (direction I: four modes, the ribbon, the Bench as the pane, results drawn on the part, the legend strip
// under it). The part is the motor mount of site/tools/mount_design.py, and every number, row, result and map in the
// window is what Form Studio's engine returned for it (site/tools/export_mount.py writes mount.json and
// mount-field.bin). The plain looks (studio, clay, technical, X-ray, silhouette) are drawn as SVG from the same
// dimensions; the strength field and the analysis maps are drawn from the engine's own meshes.
//
// Desktop: one window, pinned, with a layer per chapter (site/css/tour.css). Narrow screens and reduced motion: each
// chapter has its own window, cropped to the part of the window it is about.
import { reducedMotion, fresh } from "./data.js?v=0e5625ba";

const W = 1440, H = 900;
const RM = reducedMotion();
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

// ---------------------------------------------------------------- icons (24 px grid, stroked) ----------
const P = {
  select: "M5 4l6.5 15 2.2-6.3L20 10.5z", measure: "M3 16L16 3l5 5L8 21zM7 12l2 2M10 9l2 2M13 6l2 2",
  section: "M6 3.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5zM6 15.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5zM8 8l12 10.5M8 16L20 5.5",
  annotate: "M12 21s-6.5-5.6-6.5-10.5a6.5 6.5 0 0113 0C18.5 15.4 12 21 12 21zM12 8.5a2 2 0 100 4 2 2 0 000-4z",
  sketch: "M12 19l7-7 3 3-7 7zM18 13l-1.5-7.5L2 2l3.5 14.5L13 18zM2 2l7.6 7.6M11 13a2 2 0 100-4 2 2 0 000 4z",
  extrude: "M12 19V5M5 12l7-7 7 7", cut: "M12 3v12M6 9l6 6 6-6M5 21h14",
  revolve: "M20 12a8 8 0 11-3-6.2M20 4v4h-4M12 9v6M9 12h6", sweep: "M4 18c4 0 4-12 8-12s4 12 8 12",
  loft: "M12 3l8 4-8 4-8-4zM4 12l8 4 8-4M4 17l8 4 8-4", fillet: "M20 20H10A6 6 0 014 14V4", chamfer: "M4 20V9l5-5h11",
  hole: "M12 4a8 8 0 100 16 8 8 0 000-16zM12 11a1 1 0 100 2 1 1 0 000-2z", pattern: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
  shell: "M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9", mirror: "M12 3v18M8 7l-5 5 5 5zM16 7l5 5-5 5z",
  draft: "M8 4h8l3 16H5z", plane: "M12 3l9 9-9 9-9-9z", part: "M14.7 6.3a4 4 0 00-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 005.4-5.4l-2.5 2.5-2.5-.5-.5-2.5z",
  text: "M4 7V4h16v3M9 20h6M12 4v16", analyze: "M4 8V5h3M17 5h3v3M20 16v3h-3M7 19H4v-3M7 12h10",
  mass: "M6 9h12l2 11H4zM12 9a2.5 2.5 0 100-5 2.5 2.5 0 000 5z", strength: "M12 14l4-4M3.5 17a9 9 0 1117 0",
  dfm: "M3 20V10l5 3V10l5 3V6h3l1 14zM3 20h18", fit: "M21 3l-7 7M21 3h-5M21 3v5M3 21l7-7M3 21v-5M3 21h5",
  stack: "M4 3h16M4 21h16M12 7v10M9 10l3-3 3 3M9 14l3 3 3-3", motion: "M12 9a3 3 0 100 6 3 3 0 000-6zM3 12a9 4 0 1018 0 9 4 0 10-18 0",
  history: "M4.5 12A7.5 7.5 0 1012 4.5 7.6 7.6 0 006.6 6.9L4.5 9M4.5 4.5V9H9M12 8v4.2l2.8 1.6",
  slice: "M12 3.5l8.5 4.5-8.5 4.5L3.5 8zM3.5 12l8.5 4.5 8.5-4.5M3.5 16l8.5 4.5 8.5-4.5", plates: "M4 4h16v16H4zM4 9.3h16M4 14.6h16M9.3 4v16M14.6 4v16",
  cam: "M10 3h4v4h-4zM9 7h6l-1 5h-4zM12 12v6l-1 3", flat: "M3 12h18M7 8l-4 4 4 4M17 8l4 4-4 4",
  render: "M4 8h3.2l1.6-2.5h6.4L16.8 8H20v11H4zM12 10.2a3.3 3.3 0 100 6.6 3.3 3.3 0 000-6.6z",
  drawing: "M12 5a2 2 0 100-4 2 2 0 000 4zM11 5L5 21M13 5l6 16M7 15h10", views: "M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8",
  dims: "M3 7h18M3 4v6M21 4v6M7 15h10M7 12v6M17 12v6", pmi: "M12 3v4M12 17v4M3 12h4M17 12h4M12 8a4 4 0 100 8 4 4 0 000-8z",
  bom: "M8 6h13M8 12h13M8 18h13M3.5 6h.5M3.5 12h.5M3.5 18h.5", report: "M14 3H6v18h12V7zM14 3v4h4M9 14l2 2 4-4",
  frame: "M8 3H3v5M16 3h5v5M21 16v5h-5M3 16v5h5", search: "M11 4.5a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM20 20l-4.4-4.4",
  gear: "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5", bench: "M9 6h11M9 12h11M9 18h11M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2",
  home: "M4 10l8-6 8 6v10h-5v-6h-6v6H4z", trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13", panel: "M4 4h16v16H4zM9 4v16",
  spark: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z", person: "M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0",
  down: "M6 9l6 6 6-6", check: "M5 12.5l4.5 4.5L19 7.5", enter: "M19 5v7a3 3 0 01-3 3H6M10 11l-4 4 4 4", clip: "M20 11.2l-8.4 8.4a5 5 0 01-7.1-7.1L13 4a3.3 3.3 0 014.7 4.7l-8.3 8.4a1.7 1.7 0 01-2.4-2.4L14.8 7",
  lock: "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 017 0v3", x: "M6 6l12 12M18 6L6 18", hide: "M3 3l18 18M10.6 6.1A9.9 9.9 0 0112 6c5 0 9 6 9 6a17 17 0 01-2.6 3.3M6.6 6.6C4.3 8.2 3 12 3 12s4 6 9 6a9 9 0 004.4-1.1",
  lattice: "M12 3l8 4.6v9.2L12 21l-8-4.2V7.6zM12 3v18M4 7.6l16 9.2M20 7.6L4 16.8", game: "M6 12h4M8 10v4M15 11h.5M17 13h.5M3 9a3 3 0 013-3h12a3 3 0 013 3v6a3 3 0 01-3 3H6a3 3 0 01-3-3z",
  board: "M4 4h16v16H4zM9 9h6v6H9zM9 4v5M15 4v5M4 12h5M15 12h5",
};
const I = (n, s = 18, w = 1.6) => `<svg class="ic" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${P[n]}"/></svg>`;
const MARK = `<svg class="mark" viewBox="0 0 98 98" aria-hidden="true"><path class="f" fill-rule="evenodd" d="M46 0H84L98 14V98H14L0 84V46Z M30 23H76V39H47V47H66V62H47V77H30Z"/><path class="o" d="M0 0H18V18H0Z"/></svg>`;   // the Matriz (brand/ROLLOUT.md)

// ---------------------------------------------------------------- the part: a motor mount, in millimetres ----------
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => mul(a, 1 / Math.hypot(...a));
const CAM = norm([-0.62, -1, 0.74]), RIGHT = norm(cross([0, 0, 1], CAM)), UP = cross(CAM, RIGHT);
const KEY = norm([-0.55, -0.45, 1.1]);
const proj = (p) => [dot(p, RIGHT), -dot(p, UP), dot(p, CAM)];

// faces: { pts, n, f: feature index, kind }, holes cut into a face: { near, far } outlines
function part(h = 62) {
  const F = [];
  const quad = (pts, n, f, kind = "flat", extra = {}) => F.push({ pts, n, f, kind, ...extra });
  const box = (x0, x1, y0, y1, z0, z1, f, skip = []) => {
    const c = (x, y, z) => [x, y, z];
    const faces = {
      "-x": [[c(x0, y0, z0), c(x0, y1, z0), c(x0, y1, z1), c(x0, y0, z1)], [-1, 0, 0]],
      "+x": [[c(x1, y0, z0), c(x1, y1, z0), c(x1, y1, z1), c(x1, y0, z1)], [1, 0, 0]],
      "-y": [[c(x0, y0, z0), c(x1, y0, z0), c(x1, y0, z1), c(x0, y0, z1)], [0, -1, 0]],
      "+y": [[c(x0, y1, z0), c(x1, y1, z0), c(x1, y1, z1), c(x0, y1, z1)], [0, 1, 0]],
      "-z": [[c(x0, y0, z0), c(x1, y0, z0), c(x1, y1, z0), c(x0, y1, z0)], [0, 0, -1]],
      "+z": [[c(x0, y0, z1), c(x1, y0, z1), c(x1, y1, z1), c(x0, y1, z1)], [0, 0, 1]],
    };
    const out = {};
    for (const k in faces) if (!skip.includes(k)) { quad(faces[k][0], faces[k][1], f); out[k] = F[F.length - 1]; }
    return out;
  };
  const circle = (c, u, v, r, n = 40) => Array.from({ length: n }, (_, i) => { const t = (i / n) * Math.PI * 2; return add(c, add(mul(u, r * Math.cos(t)), mul(v, r * Math.sin(t)))); });
  const slot = (c, along, across, len, w, n = 16) => {
    const r = w / 2, s = len / 2 - r, pts = [];
    for (let i = 0; i <= n; i++) { const t = -Math.PI / 2 + (i / n) * Math.PI; pts.push(add(c, add(mul(along, s + r * Math.cos(t)), mul(across, r * Math.sin(t))))); }
    for (let i = 0; i <= n; i++) { const t = Math.PI / 2 + (i / n) * Math.PI; pts.push(add(c, add(mul(along, -s + r * Math.cos(t)), mul(across, r * Math.sin(t))))); }
    return pts;
  };
  const base = box(0, 56, 0, 52, 0, 6, 0);
  base["+z"].holes = [14, 42].map((x) => ({ near: slot([x, 24, 6], [0, 1, 0], [1, 0, 0], 16, 5.5), far: slot([x, 24, 0], [0, 1, 0], [1, 0, 0], 16, 5.5), f: 5 }));
  const up = box(0, 56, 46, 52, 6, h, 1, ["-z"]);
  const zc = 6 + (h - 6) * 30 / 56;                // as mount_design.py places the bore
  up["-y"].holes = [{ near: circle([28, 46, zc], [1, 0, 0], [0, 0, 1], 11), far: circle([28, 52, zc], [1, 0, 0], [0, 0, 1], 11), f: 3, bore: true },
    ...[[-15.5, -15.5], [15.5, -15.5], [15.5, 15.5], [-15.5, 15.5]].map(([dx, dz]) => ({ near: circle([28 + dx, 46, zc + dz], [1, 0, 0], [0, 0, 1], 1.7, 16), far: circle([28 + dx, 52, zc + dz], [1, 0, 0], [0, 0, 1], 1.7, 16), f: 4 }))];
  // the root fillet, r 4, between the gussets: concave strips from the base's top to the upright's face
  const strips = 7;
  for (let i = 0; i < strips; i++) {
    const t0 = (i / strips) * Math.PI / 2, t1 = ((i + 1) / strips) * Math.PI / 2, tm = (t0 + t1) / 2;
    const at = (x, t) => [x, 42 + 4 * Math.sin(t), 10 - 4 * Math.cos(t)];
    quad([at(5, t0), at(51, t0), at(51, t1), at(5, t1)], [0, -Math.sin(tm), Math.cos(tm)], 6, "fillet");
  }
  // gussets: triangular prisms 5 mm thick, from the base's top to the upright
  for (const x0 of [0, 51]) {
    const x1 = x0 + 5, g = h - 6, tri = (x) => [[x, 6, 6], [x, 46, 6], [x, 46, g]];
    quad(tri(x0), [-1, 0, 0], 2); quad(tri(x1), [1, 0, 0], 2);
    quad([[x0, 6, 6], [x1, 6, 6], [x1, 46, g], [x0, 46, g]], norm([0, -(g - 6), 40]), 2);
  }
  return F;
}

const sorted = (F) => {
  const layer = (f) => (f.f === 0 ? 0 : f.f === 1 ? 1 : f.kind === "fillet" ? 2 : 3);
  const depth = (f) => f.pts.reduce((s, p) => s + proj(p)[2], 0) / f.pts.length;
  return F.map((f) => ({ f, l: layer(f), d: depth(f) })).sort((a, b) => a.l - b.l || a.d - b.d).map((o) => o.f);
};

// the part as SVG. look: studio | clay | technical | xray | silhouette
// opts.sel: a feature index lit as selected; opts.box: fixed bounds so variants line up
function drawPart(look, opts = {}) {
  const F = part(opts.h || 62), S = opts.scale || 7.2;
  const P2 = (p) => { const [x, y] = proj(p); return [x * S, y * S]; };
  const pt = (ps) => ps.map((p) => P2(p).map((v) => v.toFixed(1)).join(",")).join(" ");
  const front = F.filter((f) => dot(f.n, CAM) > 0.001), back = F.filter((f) => dot(f.n, CAM) <= 0.001);
  let svg = "";
  const lit = (n) => 0.22 + 0.78 * Math.max(0, dot(n, KEY)) + 0.08 * Math.max(0, dot(n, CAM));
  for (const f of sorted(front)) {
    const sel = opts.top ? f.f === opts.sel && f.n[2] > 0.9 : opts.sel === f.f, edge = f.kind === "fillet" ? "" : " e";
    let fill = "";
    {
      if (look === "clay") {
        fill = `style="--b:${Math.min(1, 0.3 + 0.75 * Math.pow(Math.max(0, dot(f.n, CAM)), 0.7)).toFixed(3)}" class="lf"`;
      } else {
        fill = `style="--b:${Math.min(1, lit(f.n)).toFixed(3)}" class="lf${sel ? " sel" : ""}${look === "xray" && opts.keep !== f.f ? " xr" : ""}"`;
      }
      svg += `<polygon points="${pt(f.pts)}" ${fill}${edge ? ` data-e="1"` : ""}/>`;
    }
    for (const hl of f.holes || []) {
      const s = opts.sel === hl.f;
      svg += `<polygon class="hw${s ? " sel" : ""}${opts.keep === hl.f ? " keep" : ""}" points="${pt(hl.near)}" style="--b:${Math.min(1, lit(f.n) * 0.55).toFixed(3)}"/><polygon class="hf" points="${pt(hl.far)}"/><polygon class="hn" points="${pt(hl.near)}"/>`;
    }
  }
  // edges: visible outlines, and for technical and x-ray the hidden ones through the part
  let hidden = "";
  if (look === "technical" || look === "xray") for (const f of back) hidden += `<polygon points="${pt(f.pts)}"/>`;
  const sb = opts.box || bounds(F, S);
  const [x0, y0, w, h] = sb;
  return { svg: `<svg class="tw-part look-${look}" viewBox="${x0} ${y0} ${w} ${h}" width="${w}" height="${h}" aria-hidden="true">
    <g class="faces">${svg}</g>${hidden ? `<g class="hid">${hidden}</g>` : ""}</svg>`, box: sb, P2 };
}
const bounds = (F, S) => {
  let a = 1e9, b = 1e9, c = -1e9, d = -1e9;
  for (const f of F) for (const p of f.pts) { const [x, y] = proj(p); a = Math.min(a, x * S); b = Math.min(b, y * S); c = Math.max(c, x * S); d = Math.max(d, y * S); }
  const m = 24;
  return [a - m, b - m - 60, c - a + 2 * m, d - b + 2 * m + 60];
};

// ---------------------------------------------------------------- the engine's data ----------
// site/assets/data/mount.json and mount-field.bin, written by site/tools/export_mount.py from a real run: the design,
// its checks, mass, the strength study and its field, the analysis maps, the drag preview, the Bench and Knowledge.
let D = null, FIELD = null, M = {};
async function load() {
  const [j, b, m] = await Promise.all([fresh("assets/data/mount.json").then((r) => r.json()), fresh("assets/data/mount-field.bin").then((r) => r.arrayBuffer()),
    fresh("assets/data/more.json").then((r) => r.json())]);
  D = j; M = m;
  const V = j.field.vertices, T = j.field.triangles;
  let o = 0;
  const take = (Type, n) => { const a = new Type(b, o, n); o += n * Type.BYTES_PER_ELEMENT; return a; };
  const pos = take(Int16Array, V * 3), tri = take(Uint16Array, T * 3), face = take(Uint16Array, T), vm = take(Uint16Array, V);
  const sing = take(Uint8Array, V), draft = take(Uint8Array, T * 9), curv = take(Uint8Array, T * 9);
  FIELD = { V, T, pos: Float32Array.from(pos, (v) => v / 100), tri, face, vm, sing, draft, curv, vmMax: j.field.vm_max_MPa };
}
const R = () => D.strength.result;
const entry = (id) => D.bench.find((e) => e.id === id);
const word = (ev) => String(ev || "").split(/[ ,(]/)[0].toUpperCase();
const rev = () => `r${String(D.design.rev).padStart(2, "0")}`;
const f2 = (v, k = 2) => Number(v).toFixed(k);
const BAD = /fail|not proven|review/i;
// one row of the Bench, as the engine listed it: state mark, name, its row (or "not run"), the evidence word
const brow = (id, cls = "") => {
  const e = entry(id);
  if (!e) return "";
  const run = e.state === "current" || e.state === "stale";
  const dot = !run ? "" : BAD.test(e.row || "") ? "warn" : "pass";
  return row(dot, esc(e.label), esc(run ? e.row || e.state : e.row || "not run"), run ? word(e.evidence) : "", cls);
};
const chapterCount = (ch) => D.bench.filter((e) => e.chapter === ch).length;
const current = (ch) => D.bench.filter((e) => e.chapter === ch && e.state === "current").length;
const ofChapter = (ch) => D.bench.filter((e) => e.chapter === ch).map((e) => e.id);
// a docked pane: its rows, the count of them in the header and how many of them are current
const ROWS = { Check: ["checks", "mass", "strength", "map.thickness", "dfm_cnc", "stack", "critique"],
               Make: ["release", "exports", "drawing.pmi", "threemf", "freecad", "sheet_flat"],
               Document: ["drawing", "views", "doc.bom", "doc.measurement_plan", "testplan", "report"] };
const head = (m) => { const ids = ROWS[m].filter(entry); return `<header><b>${m}</b><span class="n">${ids.length}</span><span class="meta">${rev()} · ${ids.filter((id) => entry(id).state === "current").length} current</span></header>
    <ul class="tw-rows">${ids.map((id) => brow(id)).join("")}</ul>`; };

// ---------------------------------------------------------------- the window's parts ----------
const MODES = ["Design", "Check", "Make", "Document"];
const modeLine = (m) => {
  if (m === "Design") return [`${D.design.features.length} features`, ""];
  if (m === "Check") { const w = D.design.rollup.WARN || 0, f = D.design.rollup.FAIL || 0; return [f ? `${f} failed` : w ? `${w} to review` : "All pass", f || w ? "warn" : "pass"]; }
  if (m === "Make") { const r = entry("release"); return [r && r.row ? r.row[0].toUpperCase() + r.row.slice(1) : "Not ready", ""]; }
  return [`${current("document")} current`, ""];
};
const RIBBON = {
  Design: [["Create", [["sketch", "Sketch"], ["extrude", "Extrude"], ["cut", "Cut"], ["revolve", "Revolve"], ["loft", "Loft"]]],
    ["Modify", [["fillet", "Fillet"], ["chamfer", "Chamfer"], ["hole", "Hole"], ["pattern", "Pattern"], ["shell", "Shell"]]],
    ["Insert", [["part", "Part here"], ["text", "Text"]]]],
  Check: [["Inspect", [["analyze", "Analyze"], ["mass", "Mass"]]], ["Studies", [["strength", "Strength"], ["dfm", "DFM"], ["stack", "Stack-up"]]], ["Review", [["part", "Assembly"], ["history", "History"]]]],
  Make: [["Print", [["revolve", "Print orient"], ["plates", "Plates"], ["slice", "Slice"]]], ["Machine", [["cam", "CAM"], ["flat", "Flat pattern"]]], ["Output", [["game", "Game asset"], ["render", "Photo render"]]]],
  Document: [["Sheets", [["drawing", "Drawing"], ["views", "Views"], ["dims", "Dimensions"], ["pmi", "PMI"]]], ["Lists", [["bom", "BOM"], ["report", "Report"]]], ["Picture", [["frame", "Frame"], ["render", "Photo render"]]]],
};
const top = (mode) => `
  <div class="d-cap tl d-glass tw-cap">${MARK}<b>${esc(D.design.name)}</b><span class="mono rev">${rev()}</span><span class="d-tag">Unreleased</span>${I("down", 14)}</div>
  <nav class="d-stages d-glass tw-modes">${MODES.map((m) => { const [s, c] = modeLine(m); return `<button type="button" class="d-seg${m === mode ? " on" : ""}" data-mode="${m}" tabindex="-1" title="${esc(s)}"><b>${m}</b><span class="${c}">${esc(s)}</span></button>`; }).join("")}</nav>
  <div class="d-cap tr d-glass tw-app"><span class="d-b">${I("search", 16)}<kbd>⌘K</kbd></span><span class="d-b">${I("bench", 16)}<kbd>⌘B</kbd></span><span class="d-b">${I("gear", 16)}</span></div>`;
const ribbon = (mode, opts = {}) => `<div class="tw-ribbon d-glass${opts.col ? " col" : ""}">${["select", "measure", "section", "annotate"].map((t, i) => `<span class="tw-tool ic-only${i === 0 && !opts.tool ? " on" : ""}">${I(t, 17)}</span>`).join("")}<i class="rule"></i>${RIBBON[mode].map(([cap, tools]) => `<span class="tw-cap-t">${cap}</span>${tools.map(([ic, l]) => `<span class="tw-tool${opts.tool === l ? " on" : ""}${opts.hint === l ? " hint" : ""}">${I(ic, 16)}<em>${l}</em></span>`).join("")}<i class="rule"></i>`).join("")}<span class="tw-tool ic-only end">${I("hide", 16)}</span></div>`;
// the project rail: a floating capsule on the left, or (in) a strip at the head of the open conversation's column
const rail = (inCol = false) => `<div class="tw-rail${inCol ? " in" : " d-glass"}">${["panel", "home", "bench"].map((i) => `<span>${I(i, 17)}</span>`).join("")}<hr><span class="me">M</span><hr>${["trash", "gear"].map((i) => `<span>${I(i, 17)}</span>`).join("")}</div>`;
const cube = (open = false, on = 0) => `<div class="tw-cube d-glass"><svg viewBox="0 0 40 40" aria-hidden="true"><path class="t" d="M20 6l13 7-13 7-13-7z"/><path class="l" d="M7 13l13 7v15L7 28z"/><path class="r" d="M33 13L20 20v15l13-7z"/></svg></div>
  <div class="tw-ball d-glass${open ? " open" : ""}"><i></i>${open ? `<ul>${["Studio", "Clay", "Technical", "X-ray", "Silhouette"].map((s, i) => `<li class="${i === on ? "on" : ""}" data-i="${i}"><b class="sw sw${i}"></b>${s}${i === on ? I("check", 14, 2) : ""}</li>`).join("")}</ul>` : ""}</div>`;
const bar = (ph, col = false) => `<div class="tw-bar d-glass${col ? " col" : ""}"><span class="gt mono">›</span><i class="caret"></i><span class="ph">${esc(ph || `Ask about ${D.design.name}, or describe a change…`)}</span>${I("history", 17)}${I("clip", 17)}<span class="send">${I("enter", 17, 2)}</span></div>`;
const dims = (bb) => [0, 1, 2].map((i) => f2(bb[1][i] - bb[0][i], 1)).join(" × ");
const sizeLine = () => {
  const m = D.mass, how = (m.headline || "").split(" · ").slice(1).join(" · ");
  return `<p class="tw-size mono">${dims(D.design.bbox)} mm<i>·</i>${f2(D.design.volume_cm3)} cm³<i>·</i>${Math.round(m.mass_g)} g<em>${esc(how)}</em></p>`;
};
const ev = (w) => (w ? `<span class="ev">${w}</span>` : "");
const row = (dot, name, num, w, cls = "") => `<li class="br ${cls}"><i class="dot ${dot}"></i><b>${name}</b><span class="num mono">${num}</span>${ev(w)}</li>`;

const PANES = {
  Design: (up) => `<header><b>Tree</b><span class="n">${D.design.features.length}</span><span class="seg"><i class="on">Values</i><i>Source</i></span></header>
    <ol class="tw-tree">${D.design.features.map((f, i) => `<li data-f="${i}"${up && f.id === "upright" ? ' class="sel"' : ""}><span class="mono no">0${i + 1}</span><b>${esc(f.label)}</b><i></i><span class="mono v">${esc(up && f.id === "upright" ? up : f.value)}</span></li>`).join("")}</ol>
    <p class="tw-rb"><i></i></p>`,
  Check: () => `${head("Check")}
    <div class="tw-sum"><div class="p"><b>${D.design.rollup.PASS || 0}</b><span>Pass</span></div><div class="${D.design.rollup.WARN ? "w" : ""}"><b>${D.design.rollup.WARN || 0}</b><span>To review</span></div><div><b>${D.design.rollup.FAIL || 0}</b><span>Failed</span></div></div>`,
  Make: () => head("Make"),
  Document: () => head("Document"),
};
const pipe = () => `<footer class="tw-pipe"><i></i><i></i><i></i><i></i><i class="off"></i><span class="mono">${rev()} · ${D.design.rollup.PASS} pass</span><span class="sw"></span></footer>`;
const pane = (mode, extra = "", arg, cls = "") => `<aside class="tw-pane d-glass ${cls}">${PANES[mode](arg)}${extra}${pipe()}</aside>`;

// where the part stands: the stage between the column, the pane and the ribbon
const STAGE = { x: 20, y: 122, w: 1056, h: 760 };
function place(box, col) {
  const [, , w, h] = box;
  const s = Math.min((STAGE.w - 140 - (col ? 340 : 0)) / w, 640 / h);
  const cx = STAGE.x + (col ? 340 : 0) + (STAGE.w - (col ? 340 : 0)) / 2, cy = 470;
  return { s, left: cx - (w * s) / 2, top: cy - (h * s) / 2, w: w * s, h: h * s };
}
const SCALE = 7.2;
function stagePart(look, opts = {}) {
  const r = drawPart(look, { ...opts, scale: SCALE }), g = place(r.box, opts.col);
  const at = (p) => { const [x, y] = r.P2(p); return [g.left + (x - r.box[0]) * g.s, g.top + (y - r.box[1]) * g.s]; };
  return { html: `<div class="tw-stagepart" style="left:${g.left.toFixed(1)}px;top:${g.top.toFixed(1)}px;width:${g.w.toFixed(1)}px;height:${g.h.toFixed(1)}px">${r.svg}</div>`, at, box: r.box };
}
// a canvas in the same frame, painted later from the engine's mesh (paintAll)
const meshLayer = (look, col = false) => { const g = place(BOX, col); return `<canvas class="tw-mesh" data-look="${look}" data-col="${col ? 1 : 0}" style="left:${g.left.toFixed(1)}px;top:${g.top.toFixed(1)}px;width:${g.w.toFixed(1)}px;height:${g.h.toFixed(1)}px"></canvas>`; };
let BOX = null;

const dimLines = (at, bb) => {
  const [x0, y0, z0] = bb[0], [x1, y1, z1] = bb[1];
  const seg = (a, b, txt) => { const [ax, ay] = at(a), [bx, by] = at(b); return `<line x1="${ax}" y1="${ay}" x2="${bx}" y2="${by}"/><circle cx="${ax}" cy="${ay}" r="3"/><circle cx="${bx}" cy="${by}" r="3"/><foreignObject x="${(ax + bx) / 2 - 40}" y="${(ay + by) / 2 - 12}" width="80" height="24"><span class="tw-dim">${txt}</span></foreignObject>`; };
  return `<svg class="tw-dims" viewBox="0 0 ${W} ${H}" aria-hidden="true">${seg([x0 - 9, y1, z0], [x0 - 9, y1, z1], f2(z1 - z0, 1))}${seg([x0 - 9, y1, z0], [x0 - 9, y0, z0], f2(y1 - y0, 1))}${seg([x0, y0 - 9, z0], [x1, y0 - 9, z0], f2(x1 - x0, 1))}</svg>`;
};

// ---------------------------------------------------------------- the engine's mesh, drawn ----------
// A small z-buffered rasteriser: the strength study's surface mesh with the field interpolated across each triangle
// (no bands), and the draft and curvature maps' own colours at each corner, interpolated the same way. Zebra stripes
// are the engine's formula (form/analysis.py zebra_field) for this view, on the mesh's normals. Face edges are drawn
// where two B-rep faces meet, hidden where the part is in front of them.
const STRESS = [[43, 63, 143], [47, 127, 214], [62, 230, 255], [123, 216, 143], [242, 195, 107], [255, 111, 81]];
const rampC = (stops, t) => { t = Math.min(1, Math.max(0, t)); const k = t * (stops.length - 1), i = Math.min(stops.length - 2, Math.floor(k)), f = k - i; return [0, 1, 2].map((c) => stops[i][c] + (stops[i + 1][c] - stops[i][c]) * f); };
const CACHE = {};
function render(look, w, h) {
  const key = `${look}:${w}x${h}`;
  if (CACHE[key]) return CACHE[key];
  const F = FIELD, K = w / (BOX[2]);
  const sx = new Float32Array(F.V), sy = new Float32Array(F.V), sz = new Float32Array(F.V);
  for (let v = 0; v < F.V; v++) {
    const p = [F.pos[v * 3], F.pos[v * 3 + 1], F.pos[v * 3 + 2]], q = proj(p);
    sx[v] = (q[0] * SCALE - BOX[0]) * K; sy[v] = (q[1] * SCALE - BOX[1]) * K; sz[v] = q[2];
  }
  // a normal per corner, smooth within one B-rep face
  const acc = new Map(), tn = new Float32Array(F.T * 3);
  for (let t = 0; t < F.T; t++) {
    const a = F.tri[t * 3], b = F.tri[t * 3 + 1], c = F.tri[t * 3 + 2];
    const u = [F.pos[b * 3] - F.pos[a * 3], F.pos[b * 3 + 1] - F.pos[a * 3 + 1], F.pos[b * 3 + 2] - F.pos[a * 3 + 2]];
    const v = [F.pos[c * 3] - F.pos[a * 3], F.pos[c * 3 + 1] - F.pos[a * 3 + 1], F.pos[c * 3 + 2] - F.pos[a * 3 + 2]];
    const n = cross(u, v);
    tn.set(n, t * 3);
    for (const x of [a, b, c]) { const k = x * 65536 + F.face[t]; const s = acc.get(k) || [0, 0, 0]; s[0] += n[0]; s[1] += n[1]; s[2] += n[2]; acc.set(k, s); }
  }
  const cn = (x, t) => { const s = acc.get(x * 65536 + F.face[t]); const l = Math.hypot(...s) || 1; return [s[0] / l, s[1] / l, s[2] / l]; };
  const img = new ImageData(w, h), px = img.data, zb = new Float32Array(w * h).fill(-1e9);
  const peak = R().peak_von_mises_MPa / F.vmMax, fwd = mul(CAM, -1);
  const shade = (n) => 0.6 + 0.4 * Math.max(0, dot(n, KEY));
  for (let t = 0; t < F.T; t++) {
    const id = [F.tri[t * 3], F.tri[t * 3 + 1], F.tri[t * 3 + 2]];
    const [a, b, c] = id;
    const area = (sx[b] - sx[a]) * (sy[c] - sy[a]) - (sx[c] - sx[a]) * (sy[b] - sy[a]);
    if (Math.abs(area) < 1e-9) continue;
    const ns = id.map((x) => cn(x, t));
    const col = id.map((x, k) => {
      if (look === "strength") return rampC(STRESS, F.vm[x] / 65535 / peak);
      if (look === "draft") return [F.draft[t * 9 + k * 3], F.draft[t * 9 + k * 3 + 1], F.draft[t * 9 + k * 3 + 2]];
      if (look === "curvature") return [F.curv[t * 9 + k * 3], F.curv[t * 9 + k * 3 + 1], F.curv[t * 9 + k * 3 + 2]];
      return null;
    });
    const x0 = Math.max(0, Math.floor(Math.min(sx[a], sx[b], sx[c]))), x1 = Math.min(w - 1, Math.ceil(Math.max(sx[a], sx[b], sx[c])));
    const y0 = Math.max(0, Math.floor(Math.min(sy[a], sy[b], sy[c]))), y1 = Math.min(h - 1, Math.ceil(Math.max(sy[a], sy[b], sy[c])));
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
      const X = x + 0.5, Y = y + 0.5;
      const w0 = ((sx[b] - X) * (sy[c] - Y) - (sx[c] - X) * (sy[b] - Y)) / area;
      const w1 = ((sx[c] - X) * (sy[a] - Y) - (sx[a] - X) * (sy[c] - Y)) / area;
      const w2 = 1 - w0 - w1;
      if (w0 < -1e-4 || w1 < -1e-4 || w2 < -1e-4) continue;
      const z = w0 * sz[a] + w1 * sz[b] + w2 * sz[c], i = y * w + x;
      if (z <= zb[i]) continue;
      zb[i] = z;
      const n = norm([w0 * ns[0][0] + w1 * ns[1][0] + w2 * ns[2][0], w0 * ns[0][1] + w1 * ns[1][1] + w2 * ns[2][1], w0 * ns[0][2] + w1 * ns[1][2] + w2 * ns[2][2]]);
      let rgb;
      if (look === "zebra") {
        const vv = mul(fwd, -1), d2 = 2 * dot(n, vv), r = [d2 * n[0] - vv[0], d2 * n[1] - vv[1], d2 * n[2] - vv[2]];
        const ph = ((Math.acos(Math.max(-1, Math.min(1, dot(r, UP)))) * 180 / Math.PI) / 180 * D.maps.zebra.zebra.stripes) % 1;
        rgb = ph < 0.5 ? [238, 236, 230] : [28, 28, 30];
      } else {
        const s = shade(n);
        rgb = [0, 1, 2].map((k) => (w0 * col[0][k] + w1 * col[1][k] + w2 * col[2][k]) * s);
      }
      px[i * 4] = rgb[0]; px[i * 4 + 1] = rgb[1]; px[i * 4 + 2] = rgb[2]; px[i * 4 + 3] = 255;
    }
  }
  // edges between B-rep faces, depth-tested against the surface
  const edges = new Map();
  for (let t = 0; t < F.T; t++) for (let k = 0; k < 3; k++) {
    const a = F.tri[t * 3 + k], b = F.tri[t * 3 + (k + 1) % 3], key = a < b ? a * 65536 + b : b * 65536 + a;
    const e = edges.get(key);
    if (e === undefined) edges.set(key, F.face[t]); else if (e !== F.face[t] && e >= 0) edges.set(key, -1 - e);
  }
  const ink = look === "zebra" ? [62, 230, 255] : [16, 15, 14];
  for (const [key, e] of edges) {
    if (e >= 0) continue;
    const a = Math.floor(key / 65536), b = key % 65536;
    const n = Math.ceil(Math.hypot(sx[b] - sx[a], sy[b] - sy[a]) * 1.5) + 1;
    for (let s = 0; s <= n; s++) {
      const f = s / n, x = Math.round(sx[a] + (sx[b] - sx[a]) * f - 0.5), y = Math.round(sy[a] + (sy[b] - sy[a]) * f - 0.5);
      if (x < 0 || y < 0 || x >= w || y >= h) continue;
      const i = y * w + x, z = sz[a] + (sz[b] - sz[a]) * f;
      if (z < zb[i] - 0.25) continue;
      const al = 0.55;
      for (let c = 0; c < 3; c++) px[i * 4 + c] = px[i * 4 + c] * (1 - al) + ink[c] * al;
      px[i * 4 + 3] = Math.max(px[i * 4 + 3], 200);
    }
  }
  const cv = document.createElement("canvas"); cv.width = w; cv.height = h; cv.getContext("2d").putImageData(img, 0, 0);
  return (CACHE[key] = cv);
}
function paintAll(root) {
  root.querySelectorAll("canvas.tw-mesh").forEach((c) => {
    const lw = parseFloat(c.style.width), lh = parseFloat(c.style.height), k = 1.5;
    const src = render(c.dataset.look, Math.round(lw * k), Math.round(lh * k));
    c.width = src.width; c.height = src.height; c.getContext("2d").drawImage(src, 0, 0);
  });
}

// ---------------------------------------------------------------- the chapters ----------
const SCENES = [];
const scene = (id, focus, fn) => SCENES.push({ id, focus, fn });

// 1. four modes: the capsule cycles, and the ribbon and the pane follow it
scene("modes", [330, 4, 780, 540], () => {
  const sp = stagePart("studio", { box: BOX });
  return `${MODES.map((m, i) => `<div class="tw-cv${i ? "" : " on"}" data-cv="${i}">${top(m)}${ribbon(m)}${pane(m)}</div>`).join("")}
    ${rail()}${cube()}${sp.html}${dimLines(sp.at, D.design.bbox)}${sizeLine()}${bar()}`;
});

// 2. the ribbon: captioned groups, a tool's hint, the tool's options for the root fillet
scene("ribbon", [14, 60, 700, 420], () => {
  const sp = stagePart("studio", { box: BOX, sel: 6 }), fl = D.design.features.find((f) => f.id === "fillet");
  return `${top("Design")}${ribbon("Design", { tool: "Fillet", hint: "Fillet" })}${pane("Design")}${rail()}${cube()}${sp.html}${sizeLine()}${bar()}
    <div class="tw-tip d-glass" data-at="Fillet" style="top:166px"><b>Fillet <kbd>Shift F</kbd></b><span>Pick the edges to round.</span></div>
    <div class="tw-optcap d-glass"><b>${esc(fl.label)}</b><span>1 edge</span><span class="fld mono">${esc(fl.value.replace("r ", ""))}<em>mm</em></span><span class="btn">OK</span></div>`;
});

// 3. direct manipulation: the upright's top face dragged up; the readout is the engine's preview of that value
scene("direct", [300, 100, 700, 700], () => {
  const g = D.drag;
  const layers = [[g.from, null], [g.to, g]].map(([h, pv], i) => {
    const sp = stagePart("studio", { box: BOX, h, sel: 1, top: true });
    const [hx, hy] = sp.at([28, 49, h]), [gx, gy] = sp.at([28, 49, h + 18]);
    const size = pv ? `<p class="tw-size mono">${dims(pv.bbox)} mm<i>·</i>${f2(pv.volume_cm3)} cm³<em>a preview built in the kernel <b>COMPUTED</b></em></p>` : sizeLine();
    return `<div class="tw-cv${i ? "" : " on"}" data-cv="${i}">${pane("Design", "", pv ? `${g.to} tall` : null)}${sp.html}
      <svg class="tw-handle" viewBox="0 0 ${W} ${H}" aria-hidden="true"><line x1="${hx}" y1="${hy}" x2="${gx}" y2="${gy}"/><path d="M${gx - 7} ${gy + 10}L${gx} ${gy - 2}L${gx + 7} ${gy + 10}z"/><circle cx="${hx}" cy="${hy}" r="6"/></svg>
      <div class="tw-read d-glass" style="left:${gx + 26}px;top:${gy - 22}px"><b>Upright · ${esc(g.label)}</b><span class="mono">${f2(g.from, 1)} → <em>${f2(h, 1)}</em> mm</span>${pv ? `<span class="mono dim">${pv.dvol_cm3 >= 0 ? "+" : ""}${f2(pv.dvol_cm3)} cm³</span>` : ""}</div>
      ${size}</div>`;
  }).join("");
  return `${top("Design")}${ribbon("Design")}${rail()}${cube()}${layers}
    <div class="tw-hint"><kbd>⇧</kbd> snaps to whole steps <i>·</i> release keeps one revision</div>`;
});

// 4. a result drawn on the part: the strength study the engine ran, its field, legend strip and card
scene("results", [370, 96, 700, 790], () => {
  const r = R(), sf = r.safety_factor, src = sf.strength_source.design, def = D.strength.definition;
  const sp = stagePart("studio", { box: BOX, col: true });
  const lp = def.loads[0].faces[0];
  const arrows = [-6, 0, 6].map((dz) => { const [x, y] = sp.at([lp[0], lp[1], lp[2] + dz]); return `<line x1="${x + 8}" y1="${y}" x2="${x + 64}" y2="${y - 8}"/><path d="M${x + 8} ${y}l11 -5 -3 9z"/>`; }).join("");
  const fx = def.fixtures[0].faces[0], [lx, ly] = sp.at(fx);
  const [px, py] = sp.at(r.peak_at);
  const err = r.discretisation_error.stress * 100;
  const card = `<div class="tw-card"><header><span class="mono no">${esc(def.name)}</span>${ev(word(r.evidence))}</header>
    <p class="verdict">Safety factor <b class="mono">${f2(sf.value)}</b>, at least <b class="mono">${f2(sf.low)}</b> under the stated error, against the yield strength.</p>
    <dl><div><dt>Peak von Mises</dt><dd class="mono">${f2(r.peak_von_mises_MPa)} MPa</dd></div><div><dt>Yield, ${esc(src.condition.split(",")[0])}</dt><dd class="mono">${src.value} ${src.unit}</dd></div>
      <div><dt>Max displacement</dt><dd class="mono">${f2(r.max_displacement_mm, 5)} mm</dd></div><div><dt>Discretisation error</dt><dd class="mono">${f2(err, 1)} %</dd></div>
      <div><dt>Elements</dt><dd class="mono">${Number(r.elements).toLocaleString("en")}</dd></div></dl>
    <p class="fine">${esc(r.evidence)}. Singular zones left out: ${r.singularities.length}.</p></div>`;
  return `${top("Check")}${ribbon("Check", { tool: "Strength" })}${pane("Check", card, null, "card")}${cube()}${rail(true)}
    <section class="tw-col d-glass"><header><i class="dot pass"></i><b>${esc(D.design.name)}</b></header>
      <p class="you">Will it hold a ${Math.abs(def.loads[0].vector[0])} N belt pull?</p><p class="tool">${I("strength", 14)}Ran the strength study on ${rev()}<span class="mono">${Math.round(r.seconds)} s</span></p>
      <p class="say">Yes. The peak von Mises stress is <b class="mono">${f2(r.peak_von_mises_MPa)} MPa</b><sup>1</sup> by the pilot bore, against a yield of <b class="mono">${src.value} MPa</b><sup>2</sup>: a safety factor of <b class="mono">${f2(sf.value)}</b>, at least ${f2(sf.low)}. Simulated, linear static, converged to ${f2(err, 1)} %.</p>
      <div class="src"><b>Sources</b><span class="mono">2 · from the tool log</span><ol><li><span>Strength study on ${rev()}</span>${ev("SIMULATED")}</li><li><span>6061-T6 yield, ${esc(src.source.split(",")[0])}</span>${ev(word(src.evidence))}</li></ol></div>
      ${bar("Take mass out, keep the factor above 4", true).replace("tw-bar", "tw-bar in")}</section>
    ${sp.html}<div class="tw-develop" style="--px:${px}px;--py:${py}px">${meshLayer("strength", true)}</div>
    <svg class="tw-loads" viewBox="0 0 ${W} ${H}" aria-hidden="true">${arrows}</svg>
    <span class="tw-lock" style="left:${lx}px;top:${ly + 18}px">${I("lock", 12, 2)}Underside fixed</span>
    <span class="tw-peak" style="left:${px}px;top:${py}px"><i></i>Peak ${f2(r.peak_von_mises_MPa)} MPa</span>
    <div class="tw-legend d-glass col"><span class="mono">0</span><i class="grad stress"></i><span class="mono">${f2(r.peak_von_mises_MPa)} MPa</span><span class="sep"></span><span>Error ${f2(err, 1)} %</span>${ev("SIMULATED")}<span class="sep"></span><span class="not">Not told here: yielding, creep or fatigue</span></div>`;
});

// 5. analysis maps: draft, curvature and zebra, from the engine's maps of this revision
scene("maps", [330, 96, 760, 790], () => {
  const M = D.maps, st = (m) => M[m].legend.stops;
  const key = (s) => `<span class="key"><i style="background:${s.color}"></i>${esc(s.label)}</span>`;
  const looks = [["draft", "Draft", `<span>Pull ${esc(M.draft.draft.pull)} · ${f2(M.draft.draft.min_deg, 1)}°</span>${st("draft").map(key).join("")}`],
    ["curvature", "Curvature", `<span>${esc(M.curvature.legend.title)}</span>${st("curvature").map(key).join("")}`],
    ["zebra", "Zebra", `<span>${esc(st("zebra")[0].label)}</span>`]];
  return `${top("Check")}${ribbon("Check", { tool: "Analyze" })}${pane("Check")}${rail()}${cube()}
    <div class="tw-optcap d-glass tw-maptabs"><b>Analyze</b>${looks.map(([, l], i) => `<button type="button" tabindex="-1" class="${i ? "" : "on"}" data-go="${i}">${l}</button>`).join("")}</div>
    ${looks.map(([look, , leg], i) => `<div class="tw-cv${i ? "" : " on"}" data-cv="${i}">${meshLayer(look)}<div class="tw-legend d-glass">${leg}${ev(word(M[look].evidence))}</div></div>`).join("")}
    ${bar()}`;
});

// 6. shading presets on the ball under the view cube
scene("shading", [370, 64, 720, 760], () => {
  const looks = ["studio", "clay", "technical", "xray", "silhouette"];
  return `${top("Design")}${ribbon("Design")}${pane("Design")}${rail()}
    ${looks.map((l, i) => `<div class="tw-cv${i ? "" : " on"}" data-cv="${i}">${stagePart(l, { box: BOX, keep: 3 }).html}${cube(true, i)}</div>`).join("")}
    ${sizeLine()}${bar()}<div class="tw-hint">Hold <kbd>X</kbd> for X-ray while it is down</div>`;
});

// 7. the Bench: the engine's own listing of this design's studies, routes and documents
scene("bench", [150, 80, 760, 700], () => {
  // the sheet lists every entry of each chapter that applies to this design, so a chapter's count is its rows
  const col = (name, ch) => `<section><header><b>${name}</b><span class="n">${chapterCount(ch)}</span></header><ul class="tw-rows">${ofChapter(ch).map((id) => brow(id, id === "strength" ? "on" : "")).join("")}</ul></section>`;
  const r = R(), def = D.strength.definition;
  return `${top("Check")}${ribbon("Check")}${rail()}${cube()}${stagePart("studio", { box: BOX }).html}
    <div class="tw-sheet d-glass bench"><header><b>The Bench</b><span class="seg"><i class="on">List</i><i>Tiles</i></span><span class="chips"><i class="on">All</i><i>Current</i><i>Not run</i></span><span class="find">${I("search", 14)}Find</span><kbd>⌘B</kbd></header>
      <div class="cols">
        ${col("Design", "design")}${col("Check", "check")}${col("Make", "make")}${col("Document", "document")}
      </div>
      <footer><i class="dot pass"></i><b>Strength</b><span class="mono">SF ${f2(r.safety_factor.value)}</span>${ev("SIMULATED")}<span class="req">Linear static · ${Math.abs(def.loads[0].vector[0])} N along −X on the pilot bore · the underside fixed · 6061-T6</span><span class="btn">Run again</span><span class="btn on">Show on the part</span></footer></div>`;
});

// 8. project knowledge: the Overview's Knowledge page as the engine reads it back
scene("knowledge", [150, 80, 760, 720], () => {
  const k = D.knowledge, EVW = (e) => e.toUpperCase();
  const docs = k.docs.map((d) => `<li>${I("report", 15)}${esc(d.title)}${d.coverage ? `<span class="mono">${d.coverage.rows} rows · ${d.coverage.covered} covered by a passing check</span>` : ""}</li>`).join("");
  return `${top("Design")}${ribbon("Design")}${pane("Design")}${rail()}${stagePart("studio", { box: BOX }).html}
  <div class="tw-sheet d-glass know"><header><b>${esc(D.design.name)}</b><span class="seg"><i>Brief</i><i class="on">Knowledge</i></span><span class="meta">${rev()}</span></header>
    <div class="kn">
      <section class="what"><h4>What it is</h4><p>${esc(k.description)}</p></section>
      <section><h4>Decisions <span class="n">${k.decisions.length}</span></h4><ul class="tw-rows">${k.decisions.map((n) => `<li class="br"><i class="dot pass"></i><b>${esc(n.text)}</b><span class="num">${esc(n.source)}</span>${ev(EVW(n.evidence))}</li>`).join("")}</ul>
        <h4 class="sub">Notes <span class="n">${k.notes.length}</span></h4><ul class="tw-rows">${k.notes.map((n) => `<li class="br"><i class="dot"></i><b>${esc(n.text)}</b><span class="num">agent</span>${ev(EVW(n.evidence))}</li>`).join("")}</ul></section>
      <section><h4>Open questions <span class="n">${k.open.length}</span></h4>${k.open.map((q) => `<div class="q"><b>${esc(q.text)}</b><span class="ans">Answer…</span></div>`).join("")}</section>
      <section class="d"><h4>Documents <span class="n">${k.docs.length}</span></h4><ul class="docs">${docs}</ul></section>
    </div>
    <footer><span>The agent reads this page before it answers.</span><span class="btn">Add a note</span></footer></div>`;
});

// 9. first run: four steps on a pane of glass over Home (form/firstrun.py)
scene("firstrun", [330, 130, 780, 640], () => {
  const steps = [
    ["Welcome", `${MARK}<h4>Describe anything.</h4><p>Form Studio builds it as real, editable CAD, checks every revision on the solid, and keeps the record on your computer.</p>`],
    ["Your agent", `<h4>Who designs with you</h4><ul class="tw-rows">${["Claude Code", "Codex", "Gemini CLI", "A model API key", "A local model"].map((a) => row("", a, "", "")).join("")}</ul><p class="fine">The agents found on this computer are listed first.</p>`],
    ["What you make", `<h4>3D models or 3D printing?</h4><div class="tiles"><span class="on"><b>3D models</b><em>STEP, meshes, renders, drawings</em></span><span><b>3D printing</b><em>The same, and a printer and its slicer</em></span></div>`],
    ["Try a part", `<h4>Three parts to try</h4><div class="tiles three"><span><b>A shelf bracket</b><em>Holds an 18 mm shelf to a wall, two screws</em></span><span class="on"><b>An enclosure</b><em>A two-part case for a small circuit board</em></span><span><b>A hinged case</b><em>Prints in one piece, hinge and latch included</em></span></div><p class="fine">Each a real brief, built in the kernel.</p>`],
  ];
  return `<div class="tw-home"><p class="greet">Good afternoon</p><h3>What do you want to make?</h3><div class="comp"></div></div>
    <div class="tw-first d-glass"><ol class="steps">${steps.map(([s], i) => `<li class="${i ? "" : "on"}" data-go="${i}"><span class="mono">${i + 1}</span>${s}</li>`).join("")}</ol>
      ${steps.map(([, b], i) => `<div class="tw-cv body${i ? "" : " on"}" data-cv="${i}">${b}</div>`).join("")}
      <footer><span>Skip</span><span class="btn on">Next</span></footer></div>`;
});
// ---------------------------------------------------------------- 1.2: more of the window (site/assets/data/more.json) ----------
// What these chapters show is what site/tools/export_more.py asked the engine about the same motor mount: its
// parameters, the design rules and the score, an intent edit, and the catalogue's NEMA 17 with its documents.
const pr = (k) => (M.params || []).find((q) => q.key === k);
const num = (v) => (Number.isInteger(+v) ? String(v) : f2(v, 2).replace(/0$/, ""));

// the gizmo on the body (a one-body design): arrows along X, Y and Z, rings about them through its middle, the square
// that scales it; then a face dragged with the value typed, and the engine's preview of that value
scene("move", [300, 100, 760, 700], () => {
  const g = D.drag, bb = D.design.bbox, mid = [0, 1, 2].map((i) => (bb[0][i] + bb[1][i]) / 2);
  const giz = (() => {
    const sp = stagePart("studio", { box: BOX });
    const [cx, cy] = sp.at(mid), L = 40, R0 = 30;
    const ax = (d, c, l) => { const [x, y] = sp.at([mid[0] + d[0] * L, mid[1] + d[1] * L, mid[2] + d[2] * L]); return `<line class="${c}" x1="${cx}" y1="${cy}" x2="${x}" y2="${y}"/><circle class="${c} tip" cx="${x}" cy="${y}" r="7"/><text x="${x + 11}" y="${y - 9}" class="${c}">${l}</text>`; };
    const ring = (c, f) => `<polyline class="${c} ring" points="${Array.from({ length: 49 }, (_, i) => { const t = (i / 48) * Math.PI * 2; return sp.at(f(R0 * Math.cos(t), R0 * Math.sin(t))).map((v) => v.toFixed(1)).join(","); }).join(" ")}"/>`;
    return `<div class="tw-cv on" data-cv="0">${pane("Design")}${sp.html}
      <svg class="tw-gizmo" viewBox="0 0 ${W} ${H}" aria-hidden="true">${ring("z", (a, b) => [mid[0] + a, mid[1] + b, mid[2]])}${ring("x", (a, b) => [mid[0], mid[1] + a, mid[2] + b])}${ax([1, 0, 0], "x", "X")}${ax([0, 1, 0], "y", "Y")}${ax([0, 0, 1], "z", "Z")}<rect class="sq" x="${cx - 8}" y="${cy - 8}" width="16" height="16" rx="3"/></svg>
      <div class="tw-optcap d-glass"><b>Move</b><span class="seg"><i class="on">Move</i><i>Rotate</i><i>Scale</i></span><span>Body</span><span class="mono">written into the design as a Placement</span></div>${sizeLine()}</div>`;
  })();
  const drags = [[g.from, null], [g.to, g]].map(([h, pv], i) => {
    const sp = stagePart("studio", { box: BOX, h, sel: 1, top: true });
    const [hx, hy] = sp.at([28, 49, h]), [gx, gy] = sp.at([28, 49, h + 18]);
    const size = pv ? `<p class="tw-size mono">${dims(pv.bbox)} mm<i>·</i>${f2(pv.volume_cm3)} cm³<em>a preview built in the kernel <b>COMPUTED</b></em></p>` : sizeLine();
    const typed = num(g.to);
    return `<div class="tw-cv" data-cv="${i + 1}">${pane("Design", "", pv ? `${g.to} tall` : null)}${sp.html}
      <svg class="tw-handle" viewBox="0 0 ${W} ${H}" aria-hidden="true"><line x1="${hx}" y1="${hy}" x2="${gx}" y2="${gy}"/><path d="M${gx - 7} ${gy + 10}L${gx} ${gy - 2}L${gx + 7} ${gy + 10}z"/><circle cx="${hx}" cy="${hy}" r="6"/></svg>
      <div class="tw-read d-glass tw-typed" style="left:${gx + 26}px;top:${gy - 22}px"><b>Upright · ${esc(g.label)}</b><span class="mono">${f2(g.from, 1)} → <em class="fld">${typed}${pv ? "" : '<i class="caret"></i>'}</em> mm</span>${pv ? `<span class="mono dim">${pv.dvol_cm3 >= 0 ? "+" : ""}${f2(pv.dvol_cm3)} cm³ · exactly ${typed} mm</span>` : `<span class="dim">typed while dragging · Enter sets it</span>`}</div>
      ${size}</div>`;
  }).join("");
  return `${top("Design")}${ribbon("Design")}${rail()}${cube()}${giz}${drags}
    <div class="tw-hint"><kbd>Q</kbd> gizmo <i>·</i> type a number while you drag, <kbd>Enter</kbd> sets it <i>·</i> one revision</div>`;
});

// the property card of a code feature: each operation's numbers as values (lifted into parameters)
scene("cards", [640, 110, 780, 780], () => {
  const up = (M.params || []).filter((q) => q.feature === "upright");
  const f = D.design.features.find((x) => x.id === "upright");
  const field = (q, on) => `<li class="${on ? "on" : ""}"><span>${esc(q.label.replace(/^Upright: (.)/, (_, c) => c.toUpperCase()))}</span><span class="fld mono">${num(q.value)}<em>${esc(q.unit)}</em></span><span class="rng mono">${num(q.min)} – ${num(q.max)}</span></li>`;
  const h = up.find((q) => q.key === "h"), rest = up.filter((q) => q.key !== "h");
  const card = `<div class="tw-card tw-fc"><header><span class="mono no">02</span><b>${esc(f.label)}</b><span class="ev">code feature</span></header>
      <section><h5>Box</h5><ul>${field(h, true)}${rest.filter((q) => /box/.test(q.key)).map((q) => field(q)).join("")}</ul></section>
      <section><h5>Move</h5><ul>${rest.filter((q) => /pos/.test(q.key)).map((q) => field(q)).join("")}</ul></section>
      <p class="fine">Every number in the feature is a parameter. A value previews in the kernel with its change in volume.</p>
      <footer><span class="btn">Cancel</span><span class="btn on">OK</span></footer></div>`;
  const sp = stagePart("studio", { box: BOX, sel: 1 });
  return `${top("Design")}${ribbon("Design")}${rail()}${cube()}${sp.html}${sizeLine()}${bar()}
    <aside class="tw-pane d-glass card">${PANES.Design(null).replace("<li data-f=\"1\">", "<li data-f=\"1\" class=\"sel\">")}${card}${pipe()}</aside>`;
});

// design intelligence: the score with its axes and sourced deductions, and an intent edit in the conversation
scene("intel", [380, 110, 1040, 780], () => {
  const r = M.rules, sc = r.score, ax = sc.axes || {};
  const AX = [["manufacturability", "Manufacturability"], ["strength", "Strength"], ["aesthetics", "Aesthetics"], ["editability", "Editability"]];
  const bars = AX.filter(([k]) => ax[k] && ax[k].score != null).map(([k, l]) => `<li><span>${l}</span><i><b style="width:${ax[k].score}%"></b></i><span class="mono">${f2(ax[k].score, 1)}</span><span class="ev">${esc(word(ax[k].evidence))}</span></li>`).join("");
  const ded = AX.flatMap(([k]) => ((ax[k] || {}).deductions || []).map((d) => `<li><span class="mono">−${f2(d.points, 1)}</span><span>${esc(d.why)}</span></li>`)).slice(0, 3).join("");
  const rows = (r.rows || []).map((x) => `<li class="br"><i class="dot${x.status === "pass" ? " pass" : ""}"></i><b>${esc(x.title)}</b><span class="num">${esc(x.status === "n/a" ? "n/a" : x.status.replace("_", " "))}</span>${ev("SPECIFIED")}</li>`).join("");
  const card = `<div class="tw-card tw-score"><header><b>Design critique</b><span class="mono big">${f2(sc.overall, 1)}</span>${ev("HEURISTIC")}</header>
      <ul class="bars">${bars}</ul><ul class="ded">${ded}</ul><ul class="tw-rows">${rows}</ul>
      <p class="fine">${(r.fixes || []).length ? `${r.fixes.length} fixes ranked as edits.` : "No safe fix to apply here."} Each deduction names its cause and source. Not a verdict.</p></div>`;
  const e = M.intent, ch = (e.changes || []).filter((c) => c.to !== c.from);
  const lbl = (k) => (pr(k) || {}).label || k;
  const kept = [...new Set((e.kept || []).map((k) => k.param).filter((k) => pr(k) && !pr(k).label.includes(":")))].map(lbl);
  return `${top("Check")}${ribbon("Check")}${pane("Check", card, null, "card").replace(/<header>[\s\S]*?<\/ul>/, "<header><b>Check</b></header>")}${cube()}${rail(true)}
    <section class="tw-col d-glass"><header><i class="dot pass"></i><b>${esc(D.design.name)}</b></header>
      <p class="you">${esc(e.text)}</p><p class="tool">${I("spark", 14)}intent_edit<span class="mono">keeps ratios</span></p>
      <div class="tw-chg">${ch.map((c) => `<div class="c"><b>${esc(lbl(c.param))}</b><span class="mono">${num(c.from)} → <em>${num(c.to)}</em> mm</span><small>${esc(c.why)}</small></div>`).join("")}</div>
      <p class="say">Kept as they are: ${kept.map((k) => `<b>${esc(k)}</b>`).join(", ")}. How the part meets another stays.</p>
      ${bar("Apply it as one revision", true).replace("tw-bar", "tw-bar in")}</section>
    ${stagePart("studio", { box: BOX, col: true }).html}`;
});

// the parts catalogue: the NEMA 17 the mount is for, every number with its document
scene("parts", [640, 110, 780, 780], () => {
  const p = M.part, LBL = { frame: "Frame", hole_spacing: "Hole spacing", hole_d: "Mounting hole", pilot_d: "Pilot", pilot_h: "Pilot height", shaft_d: "Shaft", body_length: "Body length", shaft_length: "Shaft length",
    pilot_pocket_d: "Pilot pocket", pilot_pocket_depth: "Pocket depth", shaft_hole_d: "Shaft hole", screw_hole_d: "Screw holes" };
  const li = (d) => `<li class="br"><b>${esc(LBL[d.key] || d.key)}</b><span class="num mono">${num(d.value)} ${esc(d.unit || "")}</span>${ev(String(d.provenance || "").toUpperCase())}</li>`;
  const card = `<div class="tw-card tw-cat"><header><b>${esc(p.label)}</b><span class="ev">${esc(p.standard)}</span></header>
      <p class="verdict">${esc(p.designation)}</p>
      <ul class="tw-rows">${p.dims.filter((d) => ["frame", "hole_spacing", "pilot_d", "pilot_h", "shaft_d"].includes(d.key)).map(li).join("")}</ul>
      <h5>The cut it makes</h5><ul class="tw-rows">${p.mating.filter((d) => ["pilot_pocket_d", "screw_hole_d", "hole_spacing"].includes(d.key)).map(li).join("")}</ul>
      <p class="fine">${esc(p.dims.find((d) => d.key === "pilot_d").source)}. What no document gave is marked assumed.</p>
      <footer><span class="btn">Preview</span><span class="btn on">Place on the picked hole</span></footer></div>`;
  const sp = stagePart("studio", { box: BOX, sel: 3 });
  const [bx, by] = sp.at([28, 46, 36]);
  return `${top("Design")}${ribbon("Design", { tool: "Part here" })}${rail()}${cube()}${sp.html}
    <span class="tw-peak" style="left:${bx}px;top:${by}px"><i></i>Pilot bore Ø${num(pr("bore").value)} · screws on a ${num(pr("pitch").value)} mm square</span>
    <aside class="tw-pane d-glass card"><header><b>Catalogue parts</b><span class="n">Motion</span></header>${card}${pipe()}</aside>${sizeLine()}${bar()}`;
});

// Settings › Modules: the programs the lock pins, from Form Studio's own mirror
scene("setup", [84, 100, 1356, 790], () => {
  const m = M.modules, PL = { "macos-arm64": "Mac", "macos-x86_64": "Intel Mac", "windows-x86_64": "Windows", "linux-x86_64": "Linux" };
  const rows = m.programs.filter((x) => !/^runtime\./.test(x.id)).map((x) => `<li><b>${esc(x.name)}</b><span class="mono v">${esc(x.version)}</span><span class="pl">${Object.keys(PL).filter((q) => x.platforms.includes(q)).map((q) => `<i>${PL[q]}</i>`).join("")}</span><span class="st"><i class="dot pass"></i>Pinned</span></li>`).join("");
  return `${top("Design")}${ribbon("Design")}${rail()}${stagePart("studio", { box: BOX }).html}
    <div class="tw-sheet d-glass tw-set"><nav><b>Settings</b>${["General", "Agents & models", "Modules", "Costs", "Other apps", "Appearance", "Backups", "Setup & Updates", "Advanced", "About"].map((n) => `<span class="${n === "Modules" ? "on" : ""}">${n}</span>`).join("")}</nav>
      <div class="body"><header><h4>Modules</h4><p>Every file a module uses is listed in the lock this version ships with, checked by size and SHA-256, and installed from Form Studio’s own mirror: <b class="mono">${esc(m.tag)}</b>, <b class="mono">${m.files}</b> files.</p></header>
        <ul class="tw-mods">${rows}</ul>
        <p class="fine">A daily compatibility watch runs each new release of these programs through Form Studio’s adapters on macOS, Windows and Linux; a version that passes everywhere moves into the next lock.</p></div></div>`;
});
// ---------------------------------------------------------------- mount ----------
function windowHTML(s) { return `<div class="d-room"></div><div class="d-pool"></div>${s.fn()}`; }

// a window: the .desk scaled to its frame; with a focus, cropped to that box
function mount(frame, s, crop) {
  const desk = document.createElement("div");
  desk.className = `desk tw tws-${s.id}`;
  desk.dataset.scene = s.id;
  desk.innerHTML = windowHTML(s);
  frame.appendChild(desk);
  // a tool's hint and options sit under the tool itself, wherever the ribbon laid it out
  desk.querySelectorAll(".tw-tip[data-at]").forEach((el) => {
    const t = [...desk.querySelectorAll(".tw-ribbon .tw-tool")].find((b) => b.textContent.trim() === el.dataset.at);
    if (t) el.style.left = `${t.offsetLeft + t.parentElement.offsetLeft - 6}px`;
  });
  const fit = () => {
    if (crop) {
      const [x, y, w, h] = s.focus, k = frame.clientWidth / w;
      frame.style.aspectRatio = `${w} / ${h}`;
      desk.style.transform = `scale(${k}) translate(${-x}px, ${-y}px)`;
    } else desk.style.transform = `scale(${frame.clientWidth / W})`;
  };
  fit(); new ResizeObserver(fit).observe(frame);
  return desk;
}

// chapters that cycle (modes, maps, shading, first run, direct): every few seconds while in front; a click takes over
function cycler(desk, ms) {
  const cvs = () => [...desk.querySelectorAll(":scope > .tw-cv, .tw-first > .tw-cv")];
  if (cvs().length < 2) return { start() {}, stop() {} };
  let i = 0, timer = 0, held = false;
  const show = (k) => {
    i = k; cvs().forEach((el) => el.classList.toggle("on", +el.dataset.cv === k));
    desk.querySelectorAll("[data-go]").forEach((b) => b.classList.toggle("on", +b.dataset.go === k));
    desk.querySelectorAll(".tw-modes").forEach((m) => (m.dataset.m = k));
  };
  desk.addEventListener("click", (e) => {
    const t = e.target.closest("[data-go],[data-mode],.tw-ball li");
    if (!t) return;
    held = true; clearInterval(timer);
    if (t.dataset.go) show(+t.dataset.go);
    else if (t.dataset.mode) show(MODES.indexOf(t.dataset.mode));
    else show(+t.dataset.i);
  });
  return {
    start() { if (RM || held || timer) return; timer = setInterval(() => show((i + 1) % cvs().length), ms); },
    stop() { clearInterval(timer); timer = 0; },
  };
}
const CYCLE = { modes: 2600, maps: 2800, shading: 2200, firstrun: 2600, direct: 1700, move: 1600 };
// the chapters in the order the page lists them (.tour-copy)
const ORDER = ["modes", "ribbon", "direct", "move", "cards", "results", "maps", "shading", "bench", "intel", "parts", "knowledge", "setup", "firstrun"];

export async function initTour() {
  const sec = document.getElementById("tour");
  if (!sec) return;
  await load();
  SCENES.sort((a, b) => ORDER.indexOf(a.id) - ORDER.indexOf(b.id));
  BOX = drawPart("studio", { h: 68, scale: SCALE }).box;     // one frame for every look, room for the taller upright
  const big = document.getElementById("tw-frame");
  const items = [...sec.querySelectorAll(".tour-copy > li")];
  const desks = SCENES.map((s) => mount(big, s, false));
  const cyc = desks.map((d, i) => cycler(d, CYCLE[SCENES[i].id] || 3000));
  // one small window per chapter, for narrow screens (CSS shows one set or the other)
  const minis = items.map((li, i) => {
    const f = document.createElement("div");
    f.className = "desk-frame tw-frame tw-mini";
    f.setAttribute("aria-hidden", "true");
    li.appendChild(f);
    return mount(f, SCENES[i], true);
  });
  const mcyc = minis.map((d, i) => cycler(d, CYCLE[SCENES[i].id] || 3000));
  // the engine's meshes are drawn once, after the windows are up, then copied into every canvas that shows them
  setTimeout(() => { paintAll(big); minis.forEach(paintAll); }, 60);
  const tabs = [...sec.querySelectorAll(".tour-tabs button")];

  let cur = -1;
  const go = (k) => {
    if (k === cur) return;
    if (cur >= 0) cyc[cur].stop();
    cur = k;
    desks.forEach((d, i) => d.classList.toggle("on", i === k));
    items.forEach((li, i) => li.classList.toggle("on", i === k));
    tabs.forEach((b, i) => b.setAttribute("aria-current", String(i === k)));
    sec.style.setProperty("--k", k);
    cyc[k].start();
  };
  go(0);
  const track = document.getElementById("tour-track");
  const wide = () => matchMedia("(min-width: 900px)").matches;
  const onScroll = () => {
    if (!wide()) return;
    const r = track.getBoundingClientRect(), span = r.height - innerHeight;
    const q = Math.min(0.9999, Math.max(0, -r.top / Math.max(1, span)));
    go(Math.floor(q * SCENES.length));
    sec.style.setProperty("--q", (q * SCENES.length) % 1);
  };
  addEventListener("scroll", onScroll, { passive: true }); addEventListener("resize", onScroll); onScroll();
  tabs.forEach((b, i) => b.addEventListener("click", () => {
    if (!wide()) { items[i].scrollIntoView({ behavior: RM ? "auto" : "smooth", block: "start" }); return; }
    const r = track.getBoundingClientRect(), span = r.height - innerHeight;
    scrollTo({ top: scrollY + r.top + span * ((i + 0.5) / SCENES.length), behavior: RM ? "auto" : "smooth" });
  }));
  // narrow: each small window comes alive when it is in view
  const io = new IntersectionObserver((es) => es.forEach((e) => {
    const i = minis.indexOf(e.target);
    e.target.classList.toggle("on", e.isIntersecting);
    if (e.isIntersecting) mcyc[i].start(); else mcyc[i].stop();
  }), { threshold: 0.4 });
  minis.forEach((m) => io.observe(m));
}
