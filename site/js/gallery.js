// The designs gallery: one card per design in site/assets/showcase/index.json with the `gallery` role, however many
// there are. Each card turns and comes apart along the engine's explode vectors when hovered or focused, or, on a
// touch screen, when it is the card in the middle of the screen. One off-screen renderer draws every card.
import * as THREE from "three";
import { reduced } from "./motion.js";
import { SHOW, loadDesign, buildParts, inks, inkFor, lights, viewDir, fitPoints, contactShadow, makeRenderer, onTheme, esc } from "./showcase.js";

const $ = (s) => document.querySelector(s);
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

export async function initGallery() {
  const list = $("#gal");
  if (!list) return;
  const idx = await fetch(SHOW + "index.json").then((r) => r.json());
  const items = idx.designs.filter((d) => (d.roles || []).includes("gallery"));
  list.innerHTML = items.map((d) => `<li class="gal-card" tabindex="0" data-slug="${esc(d.slug)}" aria-label="${esc(d.name)}">
    <div class="gal-v"><canvas aria-hidden="true"></canvas><span class="gal-hint mono">Hover to take it apart</span></div>
    <div class="gal-t"><h3>${esc(d.name)}</h3><p>${esc(d.summary)}</p>
    <dl class="gal-n mono"><div><dt>Parts</dt><dd>${d.parts}</dd></div><div><dt>Features</dt><dd>${d.features}</dd></div><div><dt>Joints</dt><dd>${d.joints}</dd></div>` +
    (d.checks ? `<div><dt>Checks passed</dt><dd>${d.checks_pass} of ${d.checks}</dd></div>` : "") +
    `</dl>${d.provisional ? '<p class="prov mono">Still being written</p>' : ""}</div></li>`).join("");
  const touch = matchMedia("(hover: none)").matches;
  if (touch) list.querySelectorAll(".gal-hint").forEach((h) => (h.textContent = "Scroll it to the middle to take it apart"));

  const off = document.createElement("canvas");
  const renderer = makeRenderer(off, { preserveDrawingBuffer: true });
  let k = inks();
  const cards = [];
  for (const [i, li] of [...list.children].entries()) {
    const d = items[i];
    const card = { li, d, c: li.querySelector("canvas"), t: 0, target: 0, spin: 0, ready: false, dirty: true };
    cards.push(card);
    loadDesign(d.slug).then(({ m, nodes }) => {
      const scene = new THREE.Scene(); lights(scene, renderer);
      const { parts } = buildParts(m, nodes, k, { edges: false });
      const root = new THREE.Group(); scene.add(root);
      for (const P of parts.values()) root.add(P.group);
      const pts = [];
      for (const P of parts.values()) for (const ms of P.meshes) {
        const pos = ms.geometry.attributes.position, st = Math.max(1, Math.floor(pos.count / 40));
        for (let j = 0; j < pos.count; j += st) pts.push({ ms, v: new THREE.Vector3().fromBufferAttribute(pos, j), w: new THREE.Vector3() });
      }
      const shadow = contactShadow(); scene.add(shadow);
      Object.assign(card, { scene, root, parts, pts, shadow, camera: new THREE.PerspectiveCamera(22, 1, 1, 10000), ready: true, dirty: true });
      card.camera.up.set(0, 0, 1);
      kick();
    }).catch(console.error);
    const on = () => { card.target = 1; kick(); }, offF = () => { card.target = 0; kick(); };
    if (!touch) { li.addEventListener("pointerenter", on); li.addEventListener("pointerleave", offF); }
    li.addEventListener("focus", on); li.addEventListener("blur", offF);
  }
  // on a touch screen: the card nearest the middle of the screen comes apart
  if (touch) {
    const io = new IntersectionObserver((es) => es.forEach((e) => {
      const card = cards.find((c) => c.li === e.target); if (!card) return;
      card.target = e.isIntersecting ? 1 : 0; kick();
    }), { rootMargin: "-38% -30% -38% -30%" });
    cards.forEach((c) => io.observe(c.li));
  }

  const box = new THREE.Box3(), bb = new THREE.Box3(), tmp = new THREE.Vector3();
  const dir = viewDir(-34, 20);
  const draw = (card) => {
    const { c, li } = card, el = c.parentElement, w = el.clientWidth, h = el.clientHeight;
    if (!w || !h) return;
    const a = ease(card.t);
    for (const P of card.parts.values()) P.group.position.set(...P.info.explode).multiplyScalar(a);
    card.root.rotation.z = card.spin;
    card.root.updateMatrixWorld(true);
    box.makeEmpty();
    for (const P of card.parts.values()) { bb.setFromObject(P.group); box.union(bb); }
    const world = card.pts.map((q) => q.w.copy(q.v).applyMatrix4(q.ms.matrixWorld));
    const dpr = Math.min(devicePixelRatio, 2);
    renderer.setPixelRatio(dpr); renderer.setSize(w, h, false);
    renderer.setClearColor(0x000000, 0);
    fitPoints(card.camera, world, dir, w, h, { cx: w / 2, cy: h / 2, w, h }, 0.86);
    const sz = box.getSize(tmp), s = Math.max(sz.x, sz.y) * 1.7;
    card.shadow.scale.set(s, s, 1); card.shadow.position.set((box.min.x + box.max.x) / 2, (box.min.y + box.max.y) / 2, box.min.z - 0.5);
    card.shadow.material.opacity = (k.light ? 0.5 : 0.85) * (1 - 0.6 * a);
    renderer.render(card.scene, card.camera);
    c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    const ctx = c.getContext("2d"); ctx.clearRect(0, 0, c.width, c.height); ctx.drawImage(off, 0, 0, c.width, c.height);
    li.classList.toggle("open", card.target > 0);
  };
  let raf = 0, last = 0;
  const frame = (now) => {
    raf = 0;
    const dt = Math.min(0.05, (now - (last || now)) / 1000); last = now;
    let moving = false;
    for (const card of cards) {
      if (!card.ready) continue;
      const goal = card.target;
      if (reduced) card.t = goal; else card.t += (goal - card.t) * (1 - Math.exp(-dt * 4));
      if (Math.abs(goal - card.t) < 0.002) card.t = goal;
      const active = card.target > 0 && !reduced;
      if (active) card.spin += dt * 0.35;
      if (card.dirty || active || card.t !== goal || card.t !== card.drawnT) { draw(card); card.drawnT = card.t; card.dirty = false; }
      if (active || card.t !== goal) moving = true;
    }
    if (moving) raf = requestAnimationFrame(frame); else last = 0;
  };
  function kick() { if (!raf) raf = requestAnimationFrame(frame); }
  let rt = 0;
  addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => { cards.forEach((c) => (c.dirty = true)); kick(); }, 150); });
  onTheme(() => {
    k = inks();
    for (const card of cards) if (card.ready) for (const P of card.parts.values()) for (const ms of P.meshes) ms.material.color.set(inkFor(P.info.material, k));
    cards.forEach((c) => (c.dirty = true)); kick();
  });
}
