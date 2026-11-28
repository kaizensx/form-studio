// The tour: Form Studio's window drawn in code, one chapter per thing it does. The layout follows the app as it is
// built today (direction I: four modes, the ribbon, the Bench as the pane, results drawn on the part, the legend strip
// under it). The part is a motor mount drawn from its own geometry in this file: every face is projected from 3D, and
// each map colours the faces from that geometry (draft from the normals, curvature from the radii). The study numbers
// are an illustration of the layout; the hero above the tour is a real engine run.
//
// Desktop: one window, pinned, with a layer per chapter (site/css/tour.css). Narrow screens and reduced motion: each
// chapter has its own window, cropped to the part of the window it is about.
import { reducedMotion } from "./data.js";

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
const MARK = `<svg class="mark" viewBox="8 8 48 48" aria-hidden="true"><path class="f" d="M26 8H52V20H26Z M12 22H24V28H44V40H24V56H12Z"/><path class="o" d="M12 8H24V20H12Z"/></svg>`;

// ---------------------------------------------------------------- the part: a motor mount, in millimetres ----------
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => mul(a, 1 / Math.hypot(...a));
const CAM = norm([-0.62, -1, 0.74]), RIGHT = norm(cross([0, 0, 1], CAM)), UP = cross(CAM, RIGHT);
const KEY = norm([-0.55, -0.45, 1.1]);
const proj = (p) => [dot(p, RIGHT), -dot(p, UP), dot(p, CAM)];

const FEATS = [
  ["Base plate", "56 × 52 × 6", "spark"], ["Upright", "62 tall", "spark"], ["Gussets", "5.0", "spark"], ["Pilot bore", "Ø22.0", "spark"],
  ["Motor screws", "Ø3.4", "spark"], ["Base slots", "5.5 × 16", "person"], ["Root fillet", "r 4.0", "spark"],
];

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
  const zc = 36 + (h - 62) * 0.5;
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
    const x1 = x0 + 5, tri = (x) => [[x, 6, 6], [x, 46, 6], [x, 46, 56]];
    quad(tri(x0), [-1, 0, 0], 2); quad(tri(x1), [1, 0, 0], 2);
    quad([[x0, 6, 6], [x1, 6, 6], [x1, 46, 56], [x0, 46, 56]], norm([0, -50, 40]), 2);
  }
  return F;
}

// colour ramps for the maps
const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
const ramp = (stops) => (t) => { t = Math.min(1, Math.max(0, t)); const k = t * (stops.length - 1), i = Math.min(stops.length - 2, Math.floor(k)); const c = mix(hex(stops[i]), hex(stops[i + 1]), k - i); return `rgb(${c})`; };
const STRESS = ramp(["#2b3f8f", "#2f7fd6", "#3ee6ff", "#7bd88f", "#f2c36b", "#ff6f51"]);
const CURV = ramp(["#3b6fe0", "#7fb4ff", "#9b9890", "#ffb37a", "#ff6f51"]);
const stress = (p) => {
  const d = Math.hypot(p[1] - 44, p[2] - 8);                    // from the root of the upright
  const along = 1 - Math.abs(p[0] - 28) / 34;
  return Math.min(1, Math.exp(-d / 10) * (0.62 + 0.38 * along) + (p[0] < 5 || p[0] > 51 ? 0.05 : 0));
};

// subdivide a 3- or 4-cornered face into cells, for a map that varies across it
function cells(pts, n) {
  const q = pts.length === 3 ? [pts[0], pts[1], pts[2], pts[2]] : pts, out = [];
  const at = (u, v) => add(add(mul(q[0], (1 - u) * (1 - v)), mul(q[1], u * (1 - v))), add(mul(q[2], u * v), mul(q[3], (1 - u) * v)));
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
    const u0 = i / n, u1 = (i + 1) / n, v0 = j / n, v1 = (j + 1) / n;
    out.push({ pts: [at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)], c: at((u0 + u1) / 2, (v0 + v1) / 2) });
  }
  return out;
}

const sorted = (F) => {
  const layer = (f) => (f.f === 0 ? 0 : f.f === 1 ? 1 : f.kind === "fillet" ? 2 : 3);
  const depth = (f) => f.pts.reduce((s, p) => s + proj(p)[2], 0) / f.pts.length;
  return F.map((f) => ({ f, l: layer(f), d: depth(f) })).sort((a, b) => a.l - b.l || a.d - b.d).map((o) => o.f);
};

// the part as SVG. look: studio | clay | technical | xray | silhouette | strength | zebra | curvature | draft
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
    let fill = "", body = "";
    if (look === "strength") {
      for (const c of cells(f.pts, f.kind === "fillet" ? 3 : 15)) body += `<polygon points="${pt(c.pts)}" style="fill:${STRESS(stress(c.c))};stroke:${STRESS(stress(c.c))}" class="cell"/>`;
      svg += `<g class="pf${edge}">${body}<polygon class="ol" points="${pt(f.pts)}"/></g>`;
    } else {
      if (look === "draft") {
        const a = Math.asin(Math.max(-1, Math.min(1, f.n[2]))) * 180 / Math.PI;   // draft angle from the pull, +Z
        fill = a > 1 ? "var(--tw-ok)" : a < -1 ? "var(--tw-bad)" : "var(--tw-warn)";
        fill = `style="--m:${fill};--b:${Math.min(1, lit(f.n)).toFixed(3)}" class="mapf"`;
      } else if (look === "curvature") {
        const k = f.kind === "fillet" ? -0.125 : 0;                                // mean curvature, 1/mm: concave fillet r 4
        fill = `style="--m:${CURV(0.5 + k * 4)};--b:${Math.min(1, lit(f.n)).toFixed(3)}" class="mapf"`;
      } else if (look === "zebra") {
        const ang = Math.round((Math.atan2(f.n[1] + f.n[0] * 0.6, f.n[2] + 0.2) * 180) / Math.PI / 15) * 15;
        fill = `style="--b:${lit(f.n).toFixed(3)}" class="zf" data-a="${ang}" fill="url(#zb${(ang + 360) % 180})"`;
      } else if (look === "clay") {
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
    <defs>${[0, 15, 30, 45, 60, 75, 90, 105, 120, 135, 150, 165].map((a) => `<pattern id="zb${a}" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(${a})"><rect width="14" height="14" class="zb0"/><rect width="7" height="14" class="zb1"/></pattern>`).join("")}</defs>
    <g class="faces">${svg}</g>${hidden ? `<g class="hid">${hidden}</g>` : ""}</svg>`, box: sb, P2 };
}
const bounds = (F, S) => {
  let a = 1e9, b = 1e9, c = -1e9, d = -1e9;
  for (const f of F) for (const p of f.pts) { const [x, y] = proj(p); a = Math.min(a, x * S); b = Math.min(b, y * S); c = Math.max(c, x * S); d = Math.max(d, y * S); }
  const m = 24;
  return [a - m, b - m - 60, c - a + 2 * m, d - b + 2 * m + 60];
};

// ---------------------------------------------------------------- the window's parts ----------
const MODES = [["Design", "7 features"], ["Check", "1 to review"], ["Make", "2 routes ready"], ["Document", "1 sheet"]];
const RIBBON = {
  Design: [["Create", [["sketch", "Sketch"], ["extrude", "Extrude"], ["cut", "Cut"], ["revolve", "Revolve"], ["loft", "Loft"]]],
    ["Modify", [["fillet", "Fillet"], ["chamfer", "Chamfer"], ["hole", "Hole"], ["pattern", "Pattern"], ["shell", "Shell"]]],
    ["Insert", [["part", "Part here"], ["text", "Text"]]]],
  Check: [["Inspect", [["analyze", "Analyze"], ["mass", "Mass"]]], ["Studies", [["strength", "Strength"], ["dfm", "DFM"], ["fit", "Fit"], ["stack", "Stack-up"], ["motion", "Motion"]]], ["Review", [["history", "History"]]]],
  Make: [["Print", [["revolve", "Print orient"], ["plates", "Plates"], ["slice", "Slice"]]], ["Machine", [["cam", "CAM"], ["flat", "Flat pattern"]]], ["Output", [["game", "Game asset"], ["render", "Photo render"]]]],
  Document: [["Sheets", [["drawing", "Drawing"], ["views", "Views"], ["dims", "Dimensions"], ["pmi", "PMI"]]], ["Lists", [["bom", "BOM"], ["report", "Report"]]], ["Picture", [["frame", "Frame"], ["render", "Photo render"]]]],
};
const top = (mode, opts = {}) => `
  <div class="d-cap tl d-glass tw-cap">${MARK}<b>Motor mount</b><span class="mono rev">r${opts.rev || "07"}</span><span class="d-tag">Unreleased</span>${I("down", 14)}</div>
  <nav class="d-stages d-glass tw-modes" data-m="${MODES.findIndex((m) => m[0] === mode)}">${MODES.map(([m, s], i) => `<button type="button" class="d-seg${m === mode ? " on" : ""}" data-mode="${m}" tabindex="-1"><b>${m}</b><span class="${i === 1 ? "warn" : ""}">${s}</span></button>`).join("")}<i class="glide"></i></nav>
  <div class="d-cap tr d-glass tw-app"><span class="d-b">${I("search", 16)}<kbd>⌘K</kbd></span><span class="d-b">${I("bench", 16)}<kbd>⌘B</kbd></span><span class="d-b">${I("gear", 16)}</span></div>`;
const ribbon = (mode, opts = {}) => `<div class="tw-ribbon d-glass${opts.col ? " col" : ""}">${["select", "measure", "section", "annotate"].map((t, i) => `<span class="tw-tool ic-only${i === 0 && !opts.tool ? " on" : ""}">${I(t, 17)}</span>`).join("")}<i class="rule"></i>${RIBBON[mode].map(([cap, tools]) => `<span class="tw-cap-t">${cap}</span>${tools.map(([ic, l]) => `<span class="tw-tool${opts.tool === l ? " on" : ""}${opts.hint === l ? " hint" : ""}">${I(ic, 16)}<em>${l}</em></span>`).join("")}<i class="rule"></i>`).join("")}<span class="tw-tool ic-only end">${I("hide", 16)}</span></div>`;
const rail = () => `<div class="tw-rail d-glass">${["panel", "home", "bench"].map((i) => `<span>${I(i, 17)}</span>`).join("")}<span class="me">F</span>${["trash", "gear"].map((i) => `<span>${I(i, 17)}</span>`).join("")}</div>`;
const cube = (shade = "Studio", open = false, on = 0) => `<div class="tw-cube d-glass"><svg viewBox="0 0 40 40" aria-hidden="true"><path class="t" d="M20 6l13 7-13 7-13-7z"/><path class="l" d="M7 13l13 7v15L7 28z"/><path class="r" d="M33 13L20 20v15l13-7z"/></svg></div>
  <div class="tw-ball d-glass${open ? " open" : ""}"><i></i>${open ? `<ul>${["Studio", "Clay", "Technical", "X-ray", "Silhouette"].map((s, i) => `<li class="${i === on ? "on" : ""}" data-i="${i}"><b class="sw sw${i}"></b>${s}${i === on ? I("check", 14, 2) : ""}</li>`).join("")}</ul>` : ""}</div>`;
const bar = (ph = "Ask about Motor mount, or describe a change…", col = false) => `<div class="tw-bar d-glass${col ? " col" : ""}"><span class="gt mono">›</span><i class="caret"></i><span class="ph">${esc(ph)}</span>${I("history", 17)}${I("clip", 17)}<span class="send">${I("enter", 17, 2)}</span></div>`;
const sizeLine = (h = 62) => `<p class="tw-size mono">56.0 × 52.0 × ${h.toFixed(1)} mm<i>·</i>${(42.97 + (h - 62) * 0.336).toFixed(2)} cm³<i>·</i>${(116.0 + (h - 62) * 0.907).toFixed(1)} g<em>6061-T6 at 2.70 g/cm³ <b>COMPUTED</b></em></p>`;
const ev = (w) => `<span class="ev">${w}</span>`;
const row = (dot, name, num, word, cls = "") => `<li class="br ${cls}"><i class="dot ${dot}"></i><b>${name}</b><span class="num mono">${num}</span>${word ? ev(word) : ""}</li>`;

const PANES = {
  Design: (up = "62 tall") => `<header><b>Tree</b><span class="n">${FEATS.length}</span><span class="seg"><i class="on">Values</i><i>Source</i></span></header>
    <ol class="tw-tree">${FEATS.map(([n, v, a], i) => `<li data-f="${i}"${i === 1 && up !== "62 tall" ? ' class="sel"' : ""}><span class="mono no">0${i + 1}</span><b>${n}</b>${I(a, 13)}<span class="mono v">${i === 1 ? up : v}</span></li>`).join("")}</ol>
    <p class="tw-rb"><i></i></p>`,
  Check: () => `<header><b>Check</b><span class="n">12</span><span class="meta">r07 · 3 current</span></header>
    <ul class="tw-rows">${row("pass", "Checks", "14 pass", "COMPUTED")}${row("pass", "Mass", "116.0 g", "COMPUTED")}${row("pass", "Strength", "SF 19.4", "SIMULATED")}${row("pass", "Wall thickness", "6.0 mm", "COMPUTED")}${row("warn", "CNC machining check", "1 to review", "HEURISTIC")}${row("", "Tolerance stack-up", "not run", "")}${row("", "Fit", "not run", "")}${row("", "Motion", "does not apply", "", "na")}</ul>
    <div class="tw-sum"><div class="p"><b>14</b><span>Pass</span></div><div class="w"><b>1</b><span>To review</span></div><div><b>0</b><span>Failed</span></div></div>`,
  Make: () => `<header><b>Make</b><span class="n">6</span><span class="meta">2 routes ready</span></header>
    <ul class="tw-rows">${row("pass", "Release gate", "ready", "")}${row("pass", "CAM, 3-axis", "18 min", "SIMULATED")}${row("pass", "Print orient", "3 on the front", "COMPUTED")}${row("", "Slice", "not run", "")}${row("", "Photo render", "not run", "")}${row("", "Flat pattern", "does not apply", "", "na")}</ul>`,
  Document: () => `<header><b>Document</b><span class="n">5</span><span class="meta">1 sheet</span></header>
    <ul class="tw-rows">${row("pass", "Drawing", "A3 · 1 sheet", "COMPUTED")}${row("pass", "PMI", "18 dimensions", "COMPUTED")}${row("pass", "BOM", "3 lines", "SPECIFIED")}${row("", "Report", "not run", "")}${row("", "Assembly instructions", "does not apply", "", "na")}</ul>`,
};
const pipe = () => `<footer class="tw-pipe"><i></i><i></i><i></i><i></i><i class="off"></i><span class="mono">r07 · 14 pass · 1 review</span><span class="sw"></span></footer>`;
const pane = (mode, extra = "", arg) => `<aside class="tw-pane d-glass">${PANES[mode](arg)}${extra}${pipe()}</aside>`;

// where the part stands: the stage between the column, the pane and the ribbon
const STAGE = { x: 20, y: 122, w: 1056, h: 760 };
function stagePart(look, opts = {}) {
  const r = drawPart(look, opts), [, , w, h] = r.box;
  const s = Math.min((STAGE.w - 140 - (opts.col ? 340 : 0)) / w, 640 / h);
  const cx = STAGE.x + (opts.col ? 340 : 0) + (STAGE.w - (opts.col ? 340 : 0)) / 2, cy = 470;
  const left = cx - (w * s) / 2, topY = cy - (h * s) / 2;
  const at = (p) => { const [x, y] = r.P2(p); return [left + (x - r.box[0]) * s, topY + (y - r.box[1]) * s]; };
  return { html: `<div class="tw-stagepart" style="left:${left.toFixed(1)}px;top:${topY.toFixed(1)}px;width:${(w * s).toFixed(1)}px;height:${(h * s).toFixed(1)}px">${r.svg}</div>`, at, box: r.box };
}
const BOX = (() => { const r = drawPart("studio", { h: 68 }); return r.box; })();   // one frame for every look, room for the taller upright

const dimLines = (at, h = 62) => {
  const seg = (a, b, txt, cls = "") => { const [x1, y1] = at(a), [x2, y2] = at(b); return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/><circle cx="${x1}" cy="${y1}" r="3"/><circle cx="${x2}" cy="${y2}" r="3"/><foreignObject x="${(x1 + x2) / 2 - 40}" y="${(y1 + y2) / 2 - 12}" width="80" height="24"><span class="tw-dim ${cls}">${txt}</span></foreignObject>`; };
  return `<svg class="tw-dims" viewBox="0 0 ${W} ${H}" aria-hidden="true">${seg([-9, 52, 0], [-9, 52, h], h.toFixed(1))}${seg([-9, 52, 0], [-9, 0, 0], "52.0")}${seg([0, -9, 0], [56, -9, 0], "56.0")}</svg>`;
};

// ---------------------------------------------------------------- the chapters ----------
const SCENES = [];
const scene = (id, focus, fn) => SCENES.push({ id, focus, fn });

// 1. four modes: the capsule cycles, and the ribbon and the pane follow it
scene("modes", [330, 4, 780, 540], () => {
  const sp = stagePart("studio", { box: BOX });
  return `${MODES.map(([m], i) => `<div class="tw-cv${i ? "" : " on"}" data-cv="${i}">${top(m)}${ribbon(m)}${pane(m)}</div>`).join("")}
    ${rail()}${cube()}${sp.html}${dimLines(sp.at)}${sizeLine()}${bar()}`;
});

// 2. the ribbon: captioned groups, a tool's hint
scene("ribbon", [14, 60, 700, 420], () => {
  const sp = stagePart("studio", { box: BOX, sel: 6 });
  return `${top("Design")}${ribbon("Design", { tool: "Fillet", hint: "Fillet" })}${pane("Design")}${rail()}${cube()}${sp.html}${sizeLine()}${bar()}
    <div class="tw-tip d-glass" data-at="Fillet" style="top:124px"><b>Fillet <kbd>Shift F</kbd></b><span>Pick the edges to round.</span></div>
    <div class="tw-optcap d-glass" data-at="Fillet" style="top:186px"><b>Fillet</b><span>2 edges</span><span class="fld mono">4.0<em>mm</em></span><span class="btn">OK</span></div>`;
});
function ribbonX(mode, label) {                    // the x of a ribbon tool, as the CSS lays it out (approximate)
  let x = 20 + 8 + 4 * 34 + 14;
  for (const [cap, tools] of RIBBON[mode]) {
    x += cap.length * 7.4 + 18;
    for (const [, l] of tools) { if (l === label) return x; x += 34 + l.length * 7.3; }
    x += 14;
  }
  return x;
}

// 3. direct manipulation: the upright's top face dragged up, the readout beside the pointer
scene("direct", [300, 100, 700, 700], () => {
  const layers = [62, 68].map((h, i) => {
    const sp = stagePart("studio", { box: BOX, h, sel: 1, top: true });
    const [hx, hy] = sp.at([28, 49, h]), [gx, gy] = sp.at([28, 49, h + 18]);
    return `<div class="tw-cv${i ? "" : " on"}" data-cv="${i}">${pane("Design", "", `${h} tall`)}${sp.html}
      <svg class="tw-handle" viewBox="0 0 ${W} ${H}" aria-hidden="true"><line x1="${hx}" y1="${hy}" x2="${gx}" y2="${gy}"/><path d="M${gx - 7} ${gy + 10}L${gx} ${gy - 2}L${gx + 7} ${gy + 10}z"/><circle cx="${hx}" cy="${hy}" r="6"/></svg>
      <div class="tw-read d-glass" style="left:${gx + 26}px;top:${gy - 22}px"><b>Upright · height</b><span class="mono">62.0 → <em>${h.toFixed(1)}</em> mm</span><span class="mono dim">1.00 mm per mm · ${h > 62 ? "+2.02" : "+0.00"} cm³</span></div>
      ${sizeLine(h)}</div>`;
  }).join("");
  return `${top("Design")}${ribbon("Design")}${rail()}${cube()}${layers}
    <div class="tw-hint"><kbd>⇧</kbd> snaps to whole steps <i>·</i> release keeps one revision, r08</div>`;
});

// 4. a result drawn on the part: a strength study, its legend strip and its card
scene("results", [370, 96, 700, 790], () => {
  const sp = stagePart("strength", { box: BOX, col: true });
  const arrows = [[28 - 11, 46, 36], [28 - 11, 46, 30], [28 - 11, 46, 42]].map((p) => { const [x, y] = sp.at(p); return `<line x1="${x - 64}" y1="${y + 8}" x2="${x - 8}" y2="${y}"/><path d="M${x - 8} ${y}l-11 -5 3 9z"/>`; }).join("");
  const locks = [[14, 24, 6], [42, 24, 6]].map((p) => { const [x, y] = sp.at(p); return `<span class="tw-lock" style="left:${x}px;top:${y + 26}px">${I("lock", 12, 2)}Fixed</span>`; }).join("");
  const [px, py] = sp.at([28, 44, 8]);
  const card = `<div class="tw-card"><header><span class="mono no">03</span><b>Strength</b>${ev("SIMULATED")}</header>
    <p class="verdict">Holds the 250 N belt pull with a safety factor of <b class="mono">19.4</b>, at least <b class="mono">18.8</b> with the stated error.</p>
    <dl><div><dt>Peak stress</dt><dd class="mono">14.2 MPa</dd></div><div><dt>Yield, 6061-T6</dt><dd class="mono">276 MPa</dd></div><div><dt>Max displacement</dt><dd class="mono">0.011 mm</dd></div><div><dt>Discretisation error</dt><dd class="mono">≤ 2.8 %</dd></div></dl>
    <div class="scale"><span>Load</span><i><b style="left:40%"></b></i><span class="mono">1 ×</span></div><p class="fine">Linear static: exact for this model.</p></div>`;
  return `${top("Check")}${ribbon("Check", { tool: "Strength", col: true })}${pane("Check", card).replace('class="tw-pane d-glass"', 'class="tw-pane d-glass card"')}${cube()}
    <section class="tw-col d-glass"><header><i class="dot pass"></i><b>NEMA 17 mount for a 2020 rail</b></header>
      <p class="you">Will it hold a 250 N belt pull?</p><p class="tool">${I("strength", 14)}Ran the strength study on r07<span class="mono">41 s</span></p>
      <p class="say">Yes. Peak stress is <b class="mono">14.2 MPa</b><sup>1</sup> at the root fillet, against a yield of <b class="mono">276 MPa</b><sup>2</sup>: a safety factor of <b class="mono">19.4</b>. Simulated, linear static; discretisation error ≤ 2.8 %.</p>
      <div class="src"><b>Sources</b><span class="mono">2 · from the tool log</span><ol><li><span>Strength study on r07</span>${ev("SIMULATED")}</li><li><span>6061-T6 yield, material library</span>${ev("SPECIFIED")}</li></ol></div>
      ${bar("Take mass out, keep the factor above 4", true).replace("tw-bar", "tw-bar in")}</section>
    ${stagePart("studio", { box: BOX, col: true }).html}<div class="tw-develop" style="--px:${px}px;--py:${py}px">${sp.html}</div>
    <svg class="tw-loads" viewBox="0 0 ${W} ${H}" aria-hidden="true">${arrows}</svg>${locks}
    <span class="tw-peak" style="left:${px}px;top:${py}px"><i></i>Peak 14.2 MPa</span>
    <div class="tw-legend d-glass col"><span class="mono">0</span><i class="grad stress"></i><span class="mono">14.2 MPa</span><span class="sep"></span><span>Error ≤ 2.8 %</span>${ev("SIMULATED")}<span class="sep"></span><span class="not">Not told here: fatigue, the screws</span></div>`;
});

// 5. analysis maps: zebra, curvature, draft, from the faces' own geometry
scene("maps", [330, 96, 760, 790], () => {
  const looks = [["draft", "Draft", `<span>Pull +Z · 1.0°</span><span class="key"><i style="background:var(--tw-ok)"></i>Drafted</span><span class="key"><i style="background:var(--tw-warn)"></i>Under 1°</span><span class="key"><i style="background:var(--tw-bad)"></i>Undercut</span>`],
    ["curvature", "Curvature", `<span class="mono">−0.125</span><i class="grad curv"></i><span class="mono">+0.125 /mm</span><span class="sep"></span><span>Mean</span>`],
    ["zebra", "Zebra", `<span>Stripes kink where faces meet without tangency</span>`]];
  return `${top("Check")}${ribbon("Check", { tool: "Analyze" })}${pane("Check")}${rail()}${cube()}
    <div class="tw-optcap d-glass tw-maptabs" data-at="Analyze" style="top:124px"><b>Analyze</b>${looks.map(([, l], i) => `<button type="button" tabindex="-1" class="${i ? "" : "on"}" data-go="${i}">${l}</button>`).join("")}</div>
    ${looks.map(([look, , leg], i) => { const sp = stagePart(look, { box: BOX }); return `<div class="tw-cv${i ? "" : " on"}" data-cv="${i}">${sp.html}<div class="tw-legend d-glass">${leg}${ev("COMPUTED")}</div></div>`; }).join("")}
    ${bar()}`;
});

// 6. shading presets on the ball under the view cube
scene("shading", [370, 64, 720, 760], () => {
  const looks = ["studio", "clay", "technical", "xray", "silhouette"];
  return `${top("Design")}${ribbon("Design")}${pane("Design")}${rail()}
    ${looks.map((l, i) => `<div class="tw-cv${i ? "" : " on"}" data-cv="${i}">${stagePart(l, { box: BOX, keep: 3 }).html}${cube(["Studio", "Clay", "Technical", "X-ray", "Silhouette"][i], true, i)}</div>`).join("")}
    ${sizeLine()}${bar()}<div class="tw-hint">Hold <kbd>X</kbd> for X-ray while it is down</div>`;
});

// 7. the Bench: every study, route and document in four chapters, one row grammar
scene("bench", [150, 80, 760, 700], () => {
  const col = (name, n, rows) => `<section><header><b>${name}</b><span class="n">${n}</span></header><ul class="tw-rows">${rows.join("")}</ul></section>`;
  return `${top("Check")}${ribbon("Check")}${rail()}${cube()}${stagePart("studio", { box: BOX }).html}
    <div class="tw-sheet d-glass bench"><header><b>The Bench</b><span class="seg"><i class="on">List</i><i>Tiles</i></span><span class="chips"><i class="on">All</i><i>Run</i><i>Not run</i><i>Does not apply</i></span><span class="find">${I("search", 14)}Find</span><kbd>⌘B</kbd></header>
      <div class="cols">
        ${col("Design", 4, [row("pass", "Tree", "7 features", ""), row("", "Inverse design", "not run", ""), row("", "Topology", "not run", ""), row("", "Lattice infill", "not run", "")])}
        ${col("Check", 9, [row("pass", "Checks", "14 pass", "COMPUTED"), row("pass", "Strength", "SF 19.4", "SIMULATED", "on"), row("pass", "Mass", "116.0 g", "COMPUTED"), row("pass", "Wall thickness", "6.0 mm", "COMPUTED"), row("warn", "CNC machining", "1 to review", "HEURISTIC"), row("", "Stack-up", "not run", ""), row("", "Fit", "not run", ""), row("", "Print strength", "not run", ""), row("", "Motion", "does not apply", "", "na")])}
        ${col("Make", 6, [row("pass", "Release gate", "ready", ""), row("pass", "CAM, 3-axis", "18 min", "SIMULATED"), row("pass", "Print orient", "3 on the front", "COMPUTED"), row("", "Slice", "not run", ""), row("", "Cost", "not run", ""), row("", "Flat pattern", "does not apply", "", "na")])}
        ${col("Document", 5, [row("pass", "Drawing", "A3 · 1 sheet", "COMPUTED"), row("pass", "PMI", "18 dimensions", "COMPUTED"), row("pass", "BOM", "3 lines", "SPECIFIED"), row("", "Report", "not run", ""), row("", "Test plan", "not run", "")])}
      </div>
      <footer><i class="dot pass"></i><b>Strength</b><span class="mono">SF 19.4</span>${ev("SIMULATED")}<span class="req">Linear static · 250 N on the bore along −X · fixed at the base slots · 6061-T6</span><span class="btn">Run again</span><span class="btn on">Show on the part</span></footer></div>`;
});

// 8. project knowledge: what the design is, decisions with their evidence, open questions
scene("knowledge", [150, 80, 760, 720], () => `${top("Design")}${ribbon("Design")}${pane("Design")}${rail()}${stagePart("studio", { box: BOX }).html}
  <div class="tw-sheet d-glass know"><header><b>Motor mount</b><span class="seg"><i>Brief</i><i class="on">Knowledge</i></span><span class="meta">r07 · 3 conversations</span></header>
    <div class="kn">
      <section class="what"><h4>What it is</h4><p>A NEMA 17 motor mount for a 2020 rail, machined from 6061-T6. The belt pulls along the rail.</p></section>
      <section><h4>Decisions <span class="n">4</span></h4><ul class="tw-rows">
        <li class="br"><i class="dot pass"></i><b>Bore Ø22 for the motor's pilot</b><span class="num">NEMA ICS 16</span>${ev("SPECIFIED")}</li>
        <li class="br"><i class="dot pass"></i><b>Rail slot spacing 20 mm</b><span class="num">calipers</span>${ev("MEASURED")}</li>
        <li class="br"><i class="dot"></i><b>Walls 6 mm</b><span class="num">agent</span>${ev("ASSUMED")}</li>
        <li class="br"><i class="dot pass"></i><b>Machined, not printed</b><span class="num">you, in chat</span>${ev("SPECIFIED")}</li></ul></section>
      <section><h4>Open questions <span class="n">1</span></h4><div class="q"><b>Which side does the belt leave from?</b><span class="ans">Answer…</span></div><h4 class="sub">Notes <span class="n">2</span></h4><ul class="tw-rows"><li class="br"><i class="dot pass"></i><b>The rail is 2020 V-slot; M5 T-nuts</b><span class="num">you</span>${ev("SPECIFIED")}</li><li class="br"><i class="dot"></i><b>Belt tension about 250 N</b><span class="num">agent</span>${ev("ASSUMED")}</li></ul></section>
      <section class="d"><h4>Documents <span class="n">4</span></h4><ul class="docs"><li>${I("report", 15)}Requirements</li><li>${I("report", 15)}PRD</li><li>${I("report", 15)}FMEA<span class="mono">6 rows · 4 covered by a passing check</span></li><li>${I("report", 15)}Design review</li></ul></section>
    </div>
    <footer><span>The agent reads this page before it answers.</span><span class="btn">Add a note</span></footer></div>`);

// 9. first run: four steps on a pane of glass over Home
scene("firstrun", [330, 130, 780, 640], () => {
  const steps = [
    ["Welcome", `${MARK}<h4>Describe anything.</h4><p>Form Studio builds it as real, editable CAD, checks every revision on the solid, and keeps the record on your computer.</p>`],
    ["Your agent", `<h4>Agents on this computer</h4><ul class="tw-rows">${row("pass", "Claude Code", "found", "")}${row("pass", "Codex", "found", "")}${row("", "Gemini CLI", "not found", "")}${row("", "A local model", "set up later", "")}</ul>`],
    ["What you make", `<h4>3D models or 3D printing?</h4><div class="tiles"><span class="on"><b>3D models</b><em>STEP, meshes, renders, drawings</em></span><span><b>3D printing</b><em>The same, and a printer and its slicer</em></span></div>`],
    ["Try a part", `<h4>Three parts to try</h4><div class="tiles three"><span><b>Cable clip</b><em>for a 6 mm cable</em></span><span class="on"><b>Phone stand</b><em>for a 75.6 mm phone</em></span><span><b>Hinged box</b><em>two parts, one joint</em></span></div><p class="fine">Each a real brief, built in the kernel.</p>`],
  ];
  return `<div class="tw-home"><p class="greet">Good afternoon</p><h3>What do you want to make?</h3><div class="comp"></div></div>
    <div class="tw-first d-glass"><ol class="steps">${steps.map(([s], i) => `<li class="${i ? "" : "on"}" data-go="${i}"><span class="mono">${i + 1}</span>${s}</li>`).join("")}</ol>
      ${steps.map(([, b], i) => `<div class="tw-cv body${i ? "" : " on"}" data-cv="${i}">${b}</div>`).join("")}
      <footer><span>Skip</span><span class="btn on">Next</span></footer></div>`;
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
  desk.querySelectorAll("[data-at]").forEach((el) => {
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
    else if (t.dataset.mode) show(MODES.findIndex((m) => m[0] === t.dataset.mode));
    else show(+t.dataset.i);
  });
  return {
    start() { if (RM || held || timer) return; timer = setInterval(() => show((i + 1) % cvs().length), ms); },
    stop() { clearInterval(timer); timer = 0; },
  };
}
const CYCLE = { modes: 2600, maps: 2800, shading: 2200, firstrun: 2600, direct: 1700 };

export function initTour() {
  const sec = document.getElementById("tour");
  if (!sec) return;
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
