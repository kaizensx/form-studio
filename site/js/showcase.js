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
    alu: L ? 0xd9d8d4 : 0xaeb3b9, steel: L ? 0xaeb2b7 : 0x878d95, bought: L ? 0x5f636b : 0x40444b, rubber: 0x2a2b2e,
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

export function lights(scene) {
  const hemi = new THREE.HemisphereLight(0xffffff, 0x2a2e34, 1.6); hemi.position.set(0, 0, 1); scene.add(hemi);
  scene.add(new THREE.AmbientLight(0xffffff, 0.3));
  const key = new THREE.DirectionalLight(0xfff6ec, 2.6); key.position.set(-160, -240, 300); scene.add(key);
  const rim = new THREE.DirectionalLight(0xdfe8ff, 1.3); rim.position.set(260, 160, 60); scene.add(rim);
  return { hemi, key, rim };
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
    const ink = inkFor(P.info.material, k);
    const key = ink + (double ? "d" : "");
    mat[key] ||= new THREE.MeshStandardMaterial({ color: ink, roughness: 0.55, metalness: 0.08, side: double ? THREE.DoubleSide : THREE.FrontSide,
      polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, clippingPlanes: clipping });
    const mesh = new THREE.Mesh(geometry(n), mat[key]);
    mesh.userData = { part, feature, role: roleOf[feature] || "structure" };
    P.meshes.push(mesh); P.group.add(mesh);
  }
  return { parts, edgeMat, mats: mat };
}

export function boxOf(obj) { return new THREE.Box3().setFromObject(obj); }

export function makeRenderer(canvas, opts = {}) {
  const r = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, ...opts });
  r.setPixelRatio(Math.min(devicePixelRatio, 2));
  r.outputColorSpace = THREE.SRGBColorSpace;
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
