// The designs gallery: one card per design in site/assets/showcase/index.json with the `gallery` role, however many
// there are. Each card turns and comes apart along the engine's explode vectors when hovered or focused, or, on a
// touch screen, when it is the card in the middle of the screen. One off-screen renderer draws every card; a card
// off the screen is not drawn (it is drawn again as it comes back), and nothing moves with reduced motion.
import * as THREE from "three";
import { reduced } from "./motion.js?v=928b9200";
import { SHOW, loadDesign, buildParts, inks, inkFor, lights, viewDir, fit, makeRenderer, onTheme, esc } from "./showcase.js?v=928b9200";
import { fresh } from "./data.js?v=928b9200";

const $ = (s) => document.querySelector(s);
const YAW = THREE.MathUtils.degToRad(18);
const APART = 0.6;          // how far along its explode vectors a card goes: far enough to read, near enough to stay large
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

export async function initGallery() {
  const list = $("#gal");
  if (!list) return;
  const idx = await fresh(SHOW + "index.json").then((r) => r.json());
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
    const card = { li, d, c: li.querySelector("canvas"), t: 0, target: 0, spin: 0, ready: false, dirty: true, vis: true };
    cards.push(card);
    loadDesign(d.slug).then(({ m, nodes }) => {
      const scene = new THREE.Scene(); lights(scene, renderer);
      const { parts, edgeMat } = buildParts(m, nodes, k);
      // the yaw turns about the design's own vertical through the middle of its parts, as assembled
      const root = new THREE.Group(), inner = new THREE.Group(); scene.add(root); root.add(inner);
      for (const P of parts.values()) inner.add(P.group);
      const mid = new THREE.Box3().setFromObject(inner).getCenter(new THREE.Vector3()); mid.z = 0;
      root.position.copy(mid); inner.position.copy(mid).negate();
      // one frame for the whole motion: the box over assembled and apart, across the yaw it swings through, so the
      // design never changes size or direction on screen while it moves
      // two frames, each over the whole yaw swing: assembled, and 60% apart; the camera eases from one to the other as
      // the design comes apart, so it fills the card at rest and nothing clips when it opens
      const boxes = [0, 1].map((t) => {
        const b = new THREE.Box3(), bb2 = new THREE.Box3();
        for (const yaw of [-YAW, 0, YAW]) {
          for (const P of parts.values()) P.group.position.set(...P.info.explode).multiplyScalar(t * APART);
          root.rotation.z = yaw; root.updateMatrixWorld(true);
          for (const P of parts.values()) { bb2.setFromObject(P.group); b.union(bb2); }
        }
        return b;
      });
      Object.assign(card, { scene, root, parts, edgeMat, boxes, frameBox: new THREE.Box3(), camera: new THREE.PerspectiveCamera(22, 1, 1, 10000), ready: true, dirty: true });
      card.camera.up.set(0, 0, 1);
      kick();
    }).catch(console.error);
    const on = () => { card.target = 1; kick(); }, offF = () => { card.target = 0; kick(); };
    if (!touch) { li.addEventListener("pointerenter", on); li.addEventListener("pointerleave", offF); }
    li.addEventListener("focus", on); li.addEventListener("blur", offF);
  }
  // a card off the screen is left as it is: no drawing, no spin, until it is back
  const seen = new IntersectionObserver((es) => es.forEach((e) => {
    const card = cards.find((c) => c.li === e.target); if (!card) return;
    card.vis = e.isIntersecting; if (card.vis) { card.dirty = true; kick(); }
  }));
  cards.forEach((c) => seen.observe(c.li));
  // on a touch screen: the card nearest the middle of the screen comes apart
  if (touch) {
    const io = new IntersectionObserver((es) => es.forEach((e) => {
      const card = cards.find((c) => c.li === e.target); if (!card) return;
      card.target = e.isIntersecting ? 1 : 0; kick();
    }), { rootMargin: "-38% -30% -38% -30%" });
    cards.forEach((c) => io.observe(c.li));
  }

  const size = { w: 0, h: 0, dpr: 0 };
  const dir = viewDir(-34, 20);
  const draw = (card) => {
    const { c, li } = card, el = c.parentElement, w = el.clientWidth, h = el.clientHeight;
    if (!w || !h) return;
    const a = ease(card.t);
    for (const P of card.parts.values()) P.group.position.set(...P.info.explode).multiplyScalar(a * APART);
    card.root.rotation.z = YAW * Math.sin(card.spin);            // a gentle yaw about the vertical only
    card.root.updateMatrixWorld(true);
    const dpr = Math.min(devicePixelRatio, 2);
    // the buffers are sized only when the card's size changes: resizing a canvas reallocates it, on every frame
    if (size.w !== w || size.h !== h || size.dpr !== dpr) { renderer.setPixelRatio(dpr); renderer.setSize(w, h, false); Object.assign(size, { w, h, dpr }); }
    renderer.setClearColor(0x000000, 0);
    const [b0, b1] = card.boxes;
    card.frameBox.min.lerpVectors(b0.min, b1.min, a); card.frameBox.max.lerpVectors(b0.max, b1.max, a);
    fit(card.camera, card.frameBox, dir, w, h, { cx: w / 2, cy: h / 2, w, h }, 0.92);
    renderer.render(card.scene, card.camera);
    const cw = Math.round(w * dpr), ch = Math.round(h * dpr);
    if (c.width !== cw || c.height !== ch) { c.width = cw; c.height = ch; }
    const ctx = card.ctx || (card.ctx = c.getContext("2d")); ctx.clearRect(0, 0, cw, ch); ctx.drawImage(off, 0, 0, cw, ch);
    li.classList.toggle("open", card.target > 0);
  };
  let raf = 0, last = 0;
  const frame = (now) => {
    raf = 0;
    const dt = Math.min(0.05, (now - (last || now)) / 1000); last = now;
    let moving = false;
    for (const card of cards) {
      if (!card.ready || !card.vis) continue;
      const goal = card.target;
      if (reduced) card.t = goal; else card.t += (goal - card.t) * (1 - Math.exp(-dt * 4));
      if (Math.abs(goal - card.t) < 0.002) card.t = goal;
      const active = card.target > 0 && !reduced;
      if (active) card.spin += dt * 0.6;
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
    for (const card of cards) if (card.ready) { card.edgeMat.color.set(k.edge); for (const P of card.parts.values()) for (const ms of P.meshes) ms.material.color.set(inkFor(P.info.material, k)); }
    cards.forEach((c) => (c.dirty = true)); kick();
  });
}
