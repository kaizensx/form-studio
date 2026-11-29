// What every 3D view on the home page shares: loading a showcase design (site/assets/showcase/<slug>.json + .glb,
// written by site/tools/export_showcase.py), turning its nodes into meshes, the page's inks, and fitting a camera.
// Every vertex comes from the engine's tessellation of the solid; nothing here makes geometry.
import * as THREE from "three";
import { loadGLB } from "./data.js";

export const SHOW = "assets/showcase/";
const cache = new Map();
export function loadDesign(slug) {
  if (!cache.has(slug)) {
    cache.set(slug, (async () => {
      const m = await fetch(SHOW + slug + ".json").then((r) => r.json());
      const nodes = await loadGLB(SHOW + m.glb);
      return { m, nodes };
    })());
  }
  return cache.get(slug);
}

export function geometry(node, normals = true) {
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(node.pos, 3));
  if (node.index) g.setIndex(new THREE.BufferAttribute(node.index, 1));
  if (normals && !node.lines) g.computeVertexNormals();
  g.computeBoundingBox();
  return g;
}

export const isLight = () => {
  const t = document.documentElement.dataset.theme;
  return t ? t === "light" : matchMedia("(prefers-color-scheme: light)").matches;
};
export const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
export function onTheme(fn) {
  new MutationObserver(fn).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", fn);
}

// inks by what a part is made of (the design's own `material`); bought parts (no material) are graphite
export function inks() {
  const L = isLight();
  return {
    light: L,
    alu: L ? 0xd4d6d9 : 0xc3c8ce, steel: L ? 0xb8bcc2 : 0xa4aab2, bought: L ? 0x4a4e55 : 0x33363c, rubber: 0x1f2023,
    edge: L ? 0x2b2b2b : 0x0e1013, datum: new THREE.Color(css("--datum") || "#3ee6ff"),
    cut: L ? 0x0a6f8b : 0x3ee6ff, cap: L ? 0x8fbfcc : 0x2f6573,
  };
}
export function inkFor(material, k) {
  const m = (material || "").toUpperCase();
  if (!m) return k.bought;
  if (m.startsWith("AL")) return k.alu;
  if (m.startsWith("NBR") || m.startsWith("EPDM")) return k.rubber;
  return k.steel;
}

// the studio: a soft warm key, a cool rim like the app's key light (#cfe5ff), a low fill. Lights for shading, and a
// small room of glowing panels prefiltered into an environment map for the reflections metal needs
export function lights(scene, renderer = null) {
  const hemi = new THREE.HemisphereLight(0xeef3ff, 0x1d2024, 0.7); hemi.position.set(0, 0, 1); scene.add(hemi);
  const key = new THREE.DirectionalLight(0xfff3e6, 2.2); key.position.set(-180, -260, 320); scene.add(key);
  const rim = new THREE.DirectionalLight(0xcfe5ff, 2.4); rim.position.set(240, 220, 140); scene.add(rim);
  const fill = new THREE.DirectionalLight(0xdfe6f0, 0.45); fill.position.set(260, -120, -60); scene.add(fill);
  if (renderer) scene.environment = studioEnv(renderer);
  return { hemi, key, rim, fill };
}
const envs = new WeakMap();
export function studioEnv(renderer) {
  if (envs.has(renderer)) return envs.get(renderer);
  const room = new THREE.Scene();
  room.add(new THREE.Mesh(new THREE.BoxGeometry(10, 10, 10), new THREE.MeshBasicMaterial({ color: 0x15171a, side: THREE.BackSide })));
  const panel = (w, h, color, pos, look) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color, side: THREE.DoubleSide }));
    m.position.set(...pos); m.lookAt(...look); room.add(m);
  };
  panel(6, 3, 0xfff1df, [-2.5, -3.5, 4.5], [0, 0, 0]);       // the key softbox, above and in front
  panel(1.2, 7, 0xcfe5ff, [4.6, 3, 1], [0, 0, 0]);            // the cool rim strip, behind and to the right
  panel(8, 1.5, 0x5a6270, [0, -4.8, -2], [0, 0, 0]);          // a low, dim bounce
  panel(4, 4, 0x8a93a3, [0, 0, 4.9], [0, 0, 0]);              // the ceiling
  const pm = new THREE.PMREMGenerator(renderer);
  const tex = pm.fromScene(room, 0.03).texture;
  pm.dispose();
  envs.set(renderer, tex);
  return tex;
}

// a material per part, with the slight differences real parts have: anodised aluminium, ground steel, bought parts
const hash = (s) => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return ((h >>> 0) % 1000) / 1000; };
export function partMaterial(part, material, k, opts = {}) {
  const m = (material || "").toUpperCase(), j = hash(part) - 0.5;
  let color = k.bought, metalness = 0.35, roughness = 0.5;
  if (m.startsWith("AL")) { color = k.alu; metalness = 0.55; roughness = 0.36 + j * 0.12; }
  else if (m.startsWith("NBR") || m.startsWith("EPDM")) { color = k.rubber; metalness = 0; roughness = 0.85; }
  else if (m) { color = k.steel; metalness = 0.85; roughness = 0.26 + j * 0.1; }
  else { roughness = 0.5 + j * 0.15; }
  return new THREE.MeshStandardMaterial({ color, metalness, roughness, envMapIntensity: 0.9, polygonOffset: true, polygonOffsetFactor: 1,
    polygonOffsetUnits: 1, ...opts });
}

// a soft contact shadow: a radial gradient on the floor under a model
let shadowTex = null;
export function contactShadow() {
  if (!shadowTex) {
    const c = document.createElement("canvas"); c.width = c.height = 256;
    const g = c.getContext("2d"), r = g.createRadialGradient(128, 128, 0, 128, 128, 128);
    r.addColorStop(0, "rgba(0,0,0,0.62)"); r.addColorStop(0.45, "rgba(0,0,0,0.28)"); r.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = r; g.fillRect(0, 0, 256, 256);
    shadowTex = new THREE.CanvasTexture(c);
  }
  const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }));
  m.renderOrder = -1;
  return m;
}

// fit by points (the model's own vertices, sampled), not by its box: a round part fills the frame it is given
export function fitPoints(camera, pts, dir, W, H, rect, fill = 0.9) {
  const up = camera.up, fwd = dir.clone().negate();
  const right = new THREE.Vector3().crossVectors(fwd, up).normalize(), camUp = new THREE.Vector3().crossVectors(right, fwd);
  let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9, d0 = 1e9, d1 = -1e9;
  for (const p of pts) {
    const a = p.dot(right), b = p.dot(camUp), c = p.dot(fwd);
    if (a < x0) x0 = a; if (a > x1) x1 = a; if (b < y0) y0 = b; if (b > y1) y1 = b; if (c < d0) d0 = c; if (c > d1) d1 = c;
  }
  const centre = right.clone().multiplyScalar((x0 + x1) / 2).addScaledVector(camUp, (y0 + y1) / 2).addScaledVector(fwd, (d0 + d1) / 2);
  const hx = (x1 - x0) / 2, hy = (y1 - y0) / 2, depth = (d1 - d0) / 2;
  const t = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  // perspective: the near half is larger on screen, so the distance is solved against the front of the model
  const dist = Math.max(hy / (t * fill * rect.h / H), hx / (t * fill * (rect.w / H))) + depth;
  camera.aspect = W / H;
  camera.position.copy(centre).addScaledVector(dir, dist);
  camera.lookAt(centre);
  camera.near = Math.max(0.5, dist - depth * 3); camera.far = dist + depth * 3;
  camera.setViewOffset(W, H, W / 2 - rect.cx, H / 2 - rect.cy, W, H);
  camera.updateProjectionMatrix();
  return centre;
}

// a camera looking from azimuth/elevation (degrees; Z up), placed so `box` fills a rectangle of the frame
export function viewDir(az = -38, el = 24) {
  const a = THREE.MathUtils.degToRad(az), e = THREE.MathUtils.degToRad(el);
  return new THREE.Vector3(Math.cos(e) * Math.sin(a), -Math.cos(e) * Math.cos(a), Math.sin(e)).normalize();
}
const _c = new THREE.Vector3();
export function fit(camera, box, dir, W, H, rect = null, fill = 0.88) {
  const up = camera.up, fwd = dir.clone().negate();
  const right = new THREE.Vector3().crossVectors(fwd, up).normalize(), camUp = new THREE.Vector3().crossVectors(right, fwd);
  const centre = box.getCenter(new THREE.Vector3());
  let hx = 0, hy = 0, depth = 0;
  for (let i = 0; i < 8; i++) {
    _c.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(centre);
    hx = Math.max(hx, Math.abs(_c.dot(right))); hy = Math.max(hy, Math.abs(_c.dot(camUp))); depth = Math.max(depth, Math.abs(_c.dot(fwd)));
  }
  const r = rect || { cx: W / 2, cy: H / 2, w: W, h: H };
  const t = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const dist = Math.max(hy / (t * fill * r.h / H), hx / (t * fill * (r.w / H))) + depth;
  camera.aspect = W / H;
  camera.position.copy(centre).addScaledVector(dir, dist);
  camera.lookAt(centre);
  camera.near = Math.max(0.5, dist - depth * 4); camera.far = dist + depth * 4;
  camera.setViewOffset(W, H, W / 2 - r.cx, H / 2 - r.cy, W, H);
  camera.updateProjectionMatrix();
  return dist;
}

// one Group per part, each holding a Mesh per (part, feature) node and the part's B-rep edges
export function buildParts(m, nodes, k, { edges = true, double = false, clipping = null, partFilter = null } = {}) {
  const parts = new Map(), roleOf = Object.fromEntries(m.features.map((f) => [f.id, f.role])), mat = {};
  const partInfo = Object.fromEntries((m.parts || []).map((p) => [p.id, p]));
  const edgeMat = new THREE.LineBasicMaterial({ color: k.edge, transparent: true, opacity: 0.7, clippingPlanes: clipping });
  const get = (id) => {
    if (!parts.has(id)) parts.set(id, { id, info: partInfo[id] || { id, explode: [0, 0, 0] }, group: new THREE.Group(), meshes: [], edges: null });
    return parts.get(id);
  };
  for (const n of nodes) {
    const part = n.extras.part ?? "", feature = n.extras.feature;
    if (partFilter && !partFilter(part)) continue;
    const P = get(part);
    if (n.lines) {
      if (!edges) continue;
      const ls = new THREE.LineSegments(geometry(n, false), edgeMat);
      P.edges = ls; P.group.add(ls);
      continue;
    }
    mat[part] ||= partMaterial(part, P.info.material, k, { side: double ? THREE.DoubleSide : THREE.FrontSide, clippingPlanes: clipping });
    const mesh = new THREE.Mesh(geometry(n), mat[part]);
    mesh.userData = { part, feature, role: roleOf[feature] || "structure" };
    P.meshes.push(mesh); P.group.add(mesh);
  }
  return { parts, edgeMat, mats: mat };
}

// a section: each part's inside (its back faces, seen through the cut) in its own tint, hatched at 45° in screen space
// as a drawing hatches a cut, and its crease edges as lines, all clipped by the same plane
const TINTS = [0x5fb3c9, 0xd9a35b, 0x8fb57a, 0xc97a6b, 0x9a8fd0, 0xc9c27a, 0x6fa0d8, 0xd08fb4, 0x7ac9b0, 0xb0a08f];
export function sectionCaps(parts, plane, k, { edges = true } = {}) {
  const made = [];
  let i = 0;
  for (const P of parts.values()) {
    const tint = new THREE.Color(TINTS[i++ % TINTS.length]).lerp(new THREE.Color(k.light ? 0xffffff : 0x1a1d21), k.light ? 0.25 : 0.35);
    const cap = new THREE.MeshBasicMaterial({ color: tint, side: THREE.BackSide, clippingPlanes: [plane] });
    cap.onBeforeCompile = (sh) => {
      sh.fragmentShader = sh.fragmentShader.replace("#include <dithering_fragment>",
        "#include <dithering_fragment>\n  float hz = mod(gl_FragCoord.x + gl_FragCoord.y, 9.0);\n  gl_FragColor.rgb *= hz < 1.6 ? 0.62 : 1.0;");
    };
    const line = new THREE.LineBasicMaterial({ color: k.edge, transparent: true, opacity: k.light ? 0.55 : 0.75, clippingPlanes: [plane] });
    for (const ms of [...P.meshes]) {
      P.group.add(new THREE.Mesh(ms.geometry, cap));
      if (edges) P.group.add(new THREE.LineSegments(new THREE.EdgesGeometry(ms.geometry, 32), line));
    }
    made.push({ P, cap, line, base: TINTS[(i - 1) % TINTS.length] });
  }
  return made;
}

export function boxOf(obj) { return new THREE.Box3().setFromObject(obj); }

export function makeRenderer(canvas, opts = {}) {
  const r = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, ...opts });
  r.setPixelRatio(Math.min(devicePixelRatio, 2));
  r.outputColorSpace = THREE.SRGBColorSpace;
  r.toneMapping = THREE.ACESFilmicToneMapping; r.toneMappingExposure = 1.05;
  return r;
}

// run fn the first time el comes near the viewport
export function near(el, fn, margin = "100% 0px") {
  if (!el) return;
  const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); fn(); } }, { rootMargin: margin });
  io.observe(el);
}
// whether el is on screen now (for loops that should rest while it is not)
export function visible(el) {
  const st = { on: false };
  new IntersectionObserver((es) => { st.on = es.some((e) => e.isIntersecting); }, { rootMargin: "10% 0px" }).observe(el);
  return st;
}
export const fmtBytes = (n) => (n >= 1e6 ? `${(n / 1e6).toFixed(2)} MB` : `${Math.round(n / 1e3)} kB`);
export const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
