// Demonstrations on real engine output, one stage for five panels:
//  param  the yoke of the pan-tilt head at five values of its inside width, each built by the kernel (variants file)
//  joint  the head on its own joints (axes, origins, ranges from the design), beside the engine's sweep checks
//  gear   the planetary gearbox driven through its declared couplings, with a section plane through it
//  recon  mesh to CAD (site/js/recon.js, its own canvas)
//  proof  a real run of scripts/proof_demo.py, its rows measured on the solid of each revision (assets/data/proof.json)
import * as THREE from "three";
import { reduced } from "./motion.js?v=92f29b4a";
import { SHOW, loadDesign, buildParts, geometry, inks, inkFor, lights, viewDir, fit, fitPoints, sectionCaps, makeRenderer, onTheme, visible, esc } from "./showcase.js?v=92f29b4a";
import { loadGLB, fresh } from "./data.js?v=92f29b4a";

const $ = (s) => document.querySelector(s);
// a range's filled part follows its value, set by hand or by a panel playing itself
const sync = () => document.querySelectorAll(".dm-ctl input[type=range]").forEach((r) => {
  const p = ((+r.value - +r.min) / ((+r.max - +r.min) || 1)) * 100;
  r.style.setProperty("--p", `${p.toFixed(2)}%`);
});

export async function initDemos() {
  const tabs = [...document.querySelectorAll(".dm-tabs [role=tab]")];
  const stage3d = $("#dm-3d"), canvas = $("#dm-c"), over = { recon: $("#wipe"), proof: $("#pf-sheet") };
  const renderer = makeRenderer(canvas);
  renderer.localClippingEnabled = true;
  const camera = new THREE.PerspectiveCamera(22, 1, 1, 10000); camera.up.set(0, 0, 1);
  const vis = visible($("#dm"));
  let W = 1, H = 1, cur = null, raf = 0, last = 0;
  const panels = {};
  const resize = () => { const r = canvas.getBoundingClientRect(); W = Math.max(1, r.width); H = Math.max(1, r.height); renderer.setSize(W, H, false); cur && panels[cur]?.frame?.(0, true); };
  addEventListener("resize", resize);

  const loop = (now) => {
    raf = 0;
    const dt = Math.min(0.05, (now - (last || now)) / 1000); last = now;
    if (cur && panels[cur]?.frame && vis.on) { panels[cur].frame(dt); sync(); }
    if (cur && panels[cur]?.animating) raf = requestAnimationFrame(loop); else last = 0;
  };
  const kick = () => { if (!raf) raf = requestAnimationFrame(loop); };

  async function show(id) {
    cur = id;
    tabs.forEach((t) => {
      const on = t.id === "dt-" + id;
      t.setAttribute("aria-selected", String(on)); t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
    });
    over.recon.hidden = id !== "recon"; over.proof.hidden = id !== "proof";
    stage3d.style.visibility = id === "recon" || id === "proof" ? "hidden" : "";
    if (!panels[id]) {
      stage3d.classList.remove("ready");
      panels[id] = await MAKERS[id]({ renderer, camera, kick });
    }
    if (cur !== id) return;
    resize();
    stage3d.classList.add("ready");
    panels[id].enter?.();
    kick();
  }
  tabs.forEach((t, i) => {
    t.addEventListener("click", () => show(t.id.slice(3)));
    t.addEventListener("keydown", (e) => {
      const d = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
      if (!d) return;
      e.preventDefault(); const n = tabs[(i + d + tabs.length) % tabs.length]; n.focus(); n.click();
    });
  });
  onTheme(() => { Object.values(panels).forEach((p) => p.retheme?.()); cur && panels[cur]?.frame?.(0, true); });
  new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) kick(); }).observe($("#dm"));
  document.querySelectorAll(".dm-ctl input[type=range]").forEach((r) => r.addEventListener("input", sync));
  await show("param");
  sync();
}

// ---------- 01 a parameter: the yoke at each built value ----------
async function param({ renderer, camera }) {
  const info = await fresh(SHOW + "pan-tilt-head-variants.json").then((r) => r.json());
  const nodes = await loadGLB(SHOW + info.glb);
  const scene = new THREE.Scene(); lights(scene, renderer);
  let k = inks();
  const mat = new THREE.MeshStandardMaterial({ color: k.alu, roughness: 0.55, metalness: 0.08, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
  const edge = new THREE.LineBasicMaterial({ color: k.edge, transparent: true, opacity: 0.35 });
  const meshes = info.variants.map((v) => {
    const n = nodes.find((x) => String(x.extras.value) === String(v.value));
    const g = geometry(n), mesh = new THREE.Mesh(g, mat);
    mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(g, 40), edge));
    mesh.visible = false; scene.add(mesh); return mesh;
  });
  const all = new THREE.Box3(); meshes.forEach((m) => all.expandByObject(m));
  const dir = viewDir(-30, 26);
  const r = $("#pv-r"), val = $("#pv-val");
  r.max = String(info.variants.length - 1);
  let idx = Math.max(0, info.variants.findIndex((v) => v.value === info.base));
  r.value = String(idx);
  $("#pv-label").textContent = info.param.label;
  const fmt = (x) => x.toLocaleString("en-US", { maximumFractionDigits: 1 });
  const read = () => {
    const v = info.variants[idx];
    val.textContent = `${v.value} ${info.param.unit}`;
    $("#pv-w").textContent = `${fmt(v.size[0])} mm`;
    $("#pv-vol").textContent = `${fmt(v.volume_mm3 / 1000)} cm³`;
    $("#pv-rev").textContent = `r${String(v.rev).padStart(2, "0")}`;
  };
  read();
  const p = {
    animating: false,
    frame() {
      meshes.forEach((m, i) => { m.visible = i === idx; });
      fit(camera, all, dir, renderer.domElement.clientWidth || 1, renderer.domElement.clientHeight || 1, null, 0.9);
      renderer.render(scene, camera);
    },
    retheme() { k = inks(); mat.color.set(k.alu); edge.color.set(k.edge); },
  };
  r.addEventListener("input", () => { idx = +r.value; read(); p.frame(); });
  return p;
}

// ---------- 02 joints: pan and tilt on the design's own axes ----------
async function joint({ renderer, camera }) {
  const { m, nodes } = await loadDesign("pan-tilt-head");
  const scene = new THREE.Scene(); lights(scene, renderer);
  let k = inks();
  const { parts, edgeMat, mats } = buildParts(m, nodes, k);
  const J = Object.fromEntries(m.joints.map((j) => [j.id, j]));
  const pan = J.pan, tilt = J.tilt;
  const panPivot = new THREE.Group(), tiltPivot = new THREE.Group(), tiltInner = new THREE.Group();
  scene.add(panPivot); panPivot.add(tiltPivot); tiltPivot.add(tiltInner);
  tiltPivot.position.set(...tilt.origin); tiltInner.position.set(...tilt.origin.map((x) => -x));
  for (const P of parts.values()) (tilt.moves.includes(P.id) ? tiltInner : pan.moves.includes(P.id) ? panPivot : scene).add(P.group);
  const box = new THREE.Box3().setFromObject(scene);
  const dir = viewDir(-32, 20);
  const pr = $("#jp-r"), tr = $("#jt-r");
  pr.min = pan.range[0]; pr.max = pan.range[1]; tr.min = tilt.range[0]; tr.max = tilt.range[1];
  const ck = m.checks || [];
  $("#jt-checks").innerHTML = ["asm_motion_pan", "asm_motion_tilt", "asm_clearance", "asm_interference"].map((id) => ck.find((c) => c.id === id)).filter(Boolean)
    .map((c) => `<li><span class="tag ${c.status === "PASS" ? "t-pass" : c.status === "FAIL" ? "t-signal" : "t-ink"}">${esc(c.status)}</span><span><b>${esc(c.label)}</b>: ${esc(c.value)} <span class="tag t-ink">${esc(c.evidence)}</span></span></li>`).join("");
  let a = 0, b = 0, auto = !reduced, time = 0;
  const stop = () => { auto = false; };
  pr.addEventListener("input", () => { stop(); a = +pr.value; p.frame(0, true); });
  tr.addEventListener("input", () => { stop(); b = +tr.value; p.frame(0, true); });
  const ax = (j) => new THREE.Vector3(...j.axis).normalize();
  const p = {
    get animating() { return auto; },
    frame(dt) {
      if (auto) { time += dt || 0; a = Math.round(40 * Math.sin(time * 0.5)); b = Math.round(35 * Math.sin(time * 0.8 + 1)); pr.value = a; tr.value = b; }
      $("#jp-val").textContent = `${a}°`; $("#jt-val").textContent = `${b}°`;
      panPivot.setRotationFromAxisAngle(ax(pan), THREE.MathUtils.degToRad(a));
      tiltPivot.setRotationFromAxisAngle(ax(tilt), THREE.MathUtils.degToRad(b));
      fit(camera, box, dir, renderer.domElement.clientWidth || 1, renderer.domElement.clientHeight || 1, null, 0.86);
      renderer.render(scene, camera);
    },
    retheme() { k = inks(); for (const P of parts.values()) for (const ms of P.meshes) ms.material.color.set(inkFor(P.info.material, k)); edgeMat.color.set(k.edge); },
    enter() { if (!reduced && !p.touched) auto = true; },
  };
  [pr, tr].forEach((el) => el.addEventListener("pointerdown", () => { p.touched = true; }));
  return p;
}

// ---------- 03 the vise: a slide driven by a screw, through the coupling the design declares ----------
async function vise({ renderer, camera }) {
  const { m, nodes } = await loadDesign("precision-vise");
  const scene = new THREE.Scene(); lights(scene, renderer);
  let k = inks();
  const { parts, edgeMat } = buildParts(m, nodes, k);
  const slideJ = m.joints.find((j) => j.kind === "slide"), turnJ = m.joints.find((j) => j.kind === "hinge");
  const cpl = m.couplings.find((c) => c.driver === turnJ?.id && c.follower === slideJ?.id);
  const slideG = new THREE.Group(), turnOuter = new THREE.Group(), turnInner = new THREE.Group();
  scene.add(slideG, turnOuter); turnOuter.add(turnInner);
  turnOuter.position.set(...turnJ.origin); turnInner.position.set(...turnJ.origin.map((x) => -x));
  for (const P of parts.values()) (turnJ.moves.includes(P.id) ? turnInner : slideJ.moves.includes(P.id) ? slideG : scene).add(P.group);
  const box = new THREE.Box3().setFromObject(scene);
  const dir = viewDir(-34, 28), ax = new THREE.Vector3(...slideJ.axis).normalize(), tax = new THREE.Vector3(...turnJ.axis).normalize();
  const r = $("#vj-r");
  r.min = slideJ.range[0]; r.max = slideJ.range[1]; r.step = "0.5";
  const pitch = cpl ? cpl.ratio * 360 : null;              // mm per turn
  $("#vp-val").textContent = pitch ? `${pitch.toLocaleString("en-US", { maximumFractionDigits: 2 })} mm / turn` : "—";
  const ck = m.checks || [];
  $("#vj-checks").innerHTML = ck.filter((c) => /^asm_motion|^asm_interference|^asm_clearance/.test(c.id || "")).slice(0, 4)
    .map((c) => `<li><span class="tag ${c.status === "PASS" ? "t-pass" : c.status === "FAIL" ? "t-signal" : "t-ink"}">${esc(c.status)}</span><span><b>${esc(c.label)}</b>: ${esc(c.value)} <span class="tag t-ink">${esc(c.evidence)}</span></span></li>`).join("");
  let d = 0, auto = !reduced, time = 0;
  r.value = d;
  r.addEventListener("input", () => { auto = false; d = +r.value; p.frame(0); });
  r.addEventListener("pointerdown", () => { p.touched = true; });
  const p = {
    get animating() { return auto; },
    frame(dt) {
      if (auto) { time += dt || 0; d = slideJ.range[0] + (slideJ.range[1] - slideJ.range[0]) * (0.5 - 0.5 * Math.cos(time * 0.45)); r.value = d; }
      const turn = cpl ? (d - (cpl.offset || 0)) / cpl.ratio : 0;   // degrees of the screw for this travel
      slideG.position.copy(ax).multiplyScalar(d);
      turnOuter.setRotationFromAxisAngle(tax, THREE.MathUtils.degToRad(turn));
      $("#vj-val").textContent = `${d.toFixed(1)} mm`;
      $("#vs-val").textContent = `${Math.round(turn)}°`;
      $("#vt-val").textContent = (turn / 360).toFixed(2);
      fit(camera, box, dir, renderer.domElement.clientWidth || 1, renderer.domElement.clientHeight || 1, null, 0.86);
      renderer.render(scene, camera);
    },
    retheme() { k = inks(); for (const P of parts.values()) for (const ms of P.meshes) ms.material.color.set(inkFor(P.info.material, k)); edgeMat.color.set(k.edge); },
    enter() { if (!reduced && !p.touched) auto = true; },
  };
  return p;
}

// ---------- 04 the gearbox: couplings and a section plane ----------
async function gear({ renderer, camera }) {
  const { m, nodes } = await loadDesign("planetary-gearbox");
  const scene = new THREE.Scene(); lights(scene, renderer);
  let k = inks();
  const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);      // keeps the far side; the cut faces the camera
  const { parts, mats } = buildParts(m, nodes, k, { edges: false, clipping: [plane] });
  // the cut faces: each part's own tint, hatched, with its edges
  let caps = sectionCaps(parts, plane, k);
  // joints as pivots: a joint turns its parts about its axis through its origin, inside its parent's pivot
  const piv = {}, J = m.joints;
  const pivotFor = (j) => {
    if (piv[j.id]) return piv[j.id];
    const outer = new THREE.Group(), inner = new THREE.Group();
    outer.position.set(...j.origin); inner.position.set(...j.origin.map((x) => -x)); outer.add(inner);
    const parent = j.parent ? J.find((q) => q.part === j.parent || q.id === j.parent) : null;
    (parent ? pivotFor(parent).inner : scene).add(outer);
    return (piv[j.id] = { j, outer, inner, axis: new THREE.Vector3(...j.axis).normalize() });
  };
  J.forEach(pivotFor);
  const owner = {};
  for (const j of J) for (const id of j.moves) if (!owner[id] || j.moves.length < J.find((q) => q.id === owner[id]).moves.length) owner[id] = j.id;
  for (const P of parts.values()) (owner[P.id] ? piv[owner[P.id]].inner : scene).add(P.group);
  const box = new THREE.Box3().setFromObject(scene);
  scene.updateMatrixWorld(true);
  const pts = [];                       // the model's own vertices (at rest), to frame what is drawn rather than its box
  for (const P of parts.values()) for (const ms of P.meshes) {
    const pos = ms.geometry.attributes.position, st = Math.max(1, Math.floor(pos.count / 60));
    for (let i = 0; i < pos.count; i += st) pts.push(new THREE.Vector3().fromBufferAttribute(pos, i).applyMatrix4(ms.matrixWorld));
  }
  const dir = viewDir(-30, 20);
  // angles from the couplings: follower = ratio × driver + offset, starting from the input
  const driver = J[0].id;
  const angles = (th) => {
    const out = { [driver]: th };
    for (let pass = 0; pass < 6; pass++) for (const c of m.couplings) if (c.driver in out && !(c.follower in out)) out[c.follower] = c.ratio * out[c.driver] + (c.offset || 0);
    return out;
  };
  const chain = [];               // driver to output through the couplings, for the ratio readout
  { let at = driver; for (let i = 0; i < 6; i++) { const c = m.couplings.find((q) => q.driver === at && !q.follower.startsWith("planet")); if (!c) break; chain.push(c); at = c.follower; } }
  const ratio = chain.reduce((r, c) => r * c.ratio, 1);
  $("#g-ratio").textContent = ratio ? `${(1 / Math.abs(ratio)).toLocaleString("en-US", { maximumFractionDigits: 2 })} : 1` : "—";
  const gi = $("#gi-r"), gs = $("#gs-r");
  let th = 0, auto = !reduced, cut = 0.5;
  const ymin = box.min.y, ymax = box.max.y;
  const setCut = () => {
    cut = +gs.value / 100;
    const y = ymin - 0.01 + (ymax - ymin) * cut;
    plane.constant = -y;
    $("#gs-val").textContent = cut <= 0.005 ? "off" : `y = ${(Math.abs(y) < 0.05 ? 0 : y).toFixed(1)} mm`;
  };
  gs.addEventListener("input", () => { setCut(); p.frame(0); });
  gi.addEventListener("input", () => { auto = false; th = +gi.value; p.frame(0); });
  gi.addEventListener("pointerdown", () => { p.touched = true; });
  setCut();
  const ids = { c1: chain[0]?.follower, out: chain[1]?.follower };
  const p = {
    get animating() { return auto; },
    frame(dt) {
      if (auto) { th = (th + (dt || 0) * 90) % 1800; gi.value = th; }
      const ang = angles(th);
      for (const id in piv) piv[id].outer.setRotationFromAxisAngle(piv[id].axis, THREE.MathUtils.degToRad(ang[id] || 0));
      $("#gi-val").textContent = `${Math.round(th)}°`;
      if (ids.c1) $("#g-c1").textContent = `${(ang[ids.c1] || 0).toFixed(1)}°`;
      if (ids.out) $("#g-out").textContent = `${(ang[ids.out] || 0).toFixed(1)}°`;
      const cw = renderer.domElement.clientWidth || 1, ch = renderer.domElement.clientHeight || 1;
      fitPoints(camera, pts, dir, cw, ch, { cx: cw / 2, cy: ch / 2, w: cw, h: ch }, 0.94);
      renderer.render(scene, camera);
    },
    retheme() {
      k = inks();
      for (const P of parts.values()) for (const ms of P.meshes) ms.material.color.set(inkFor(P.info.material, k));
      for (const c of caps) { c.cap.color.set(c.base).lerp(new THREE.Color(k.light ? 0xffffff : 0x1a1d21), k.light ? 0.25 : 0.35); c.line.color.set(k.edge); }
    },
    enter() { if (!reduced && !p.touched) auto = true; },
  };
  return p;
}

// ---------- 04 mesh to CAD: its own canvas ----------
async function recon() {
  const m = await import("./recon.js?v=92f29b4a");
  await m.initRecon();
  return {};
}

// ---------- 05 the proof sheet, played as it ran ----------
async function proof() {
  const d = await fresh("assets/data/proof.json").then((r) => r.json());
  const host = $("#pf-sheet");
  const row = (r, state) => `<div class="pr ${state}"><span class="tag ${state === "wait" ? "t-ink" : r.status === "PASS" ? "t-pass" : "t-signal"}">${state === "wait" ? "…" : esc(r.status)}</span>` +
    `<span class="req">${esc(r.requirement)}</span><span class="meas">${state === "wait" ? "measuring on the solid" : esc(r.measured)}</span><span class="feat">${esc(r.feature)}</span></div>`;
  let timers = [];
  const play = () => {
    timers.forEach(clearTimeout); timers = [];
    const at = (ms, fn) => timers.push(setTimeout(fn, reduced ? 0 : ms));
    const a = d.audit_trap;
    const sheet = (label, rows, n, extra = "") => `<p class="pr-head"><b>${label}</b>${extra}</p>` + rows.map((r, i) => row(r, i < n ? (r.status === "PASS" ? "" : "bad") : "wait")).join("");
    host.innerHTML = `<p class="pr-head"><b>The brief</b><span>“${esc(d.brief_goal)}”</span></p><div class="pr bad"><span class="tag t-signal">Conflict</span><span class="req" style="grid-column: 2 / -1">${esc(a.conflicting[0].why)}</span></div><p class="dm-note">${esc(a.evidence)}.</p>`;
    let t = 2600;
    const first = d.first.rows, fixed = d.repaired.rows;
    for (let i = 0; i <= first.length; i++) at(t + i * 650, () => { host.innerHTML = sheet("r01 · first build", first, i) + (i === first.length ? `<p class="pr-sum"><i></i>${esc(d.first.summary)}</p>` : ""); });
    t += first.length * 650 + 2200;
    const op = `<code>edit_design</code><span class="mono">${esc(d.repair_op.op)} ${esc(d.repair_op.param)} = ${esc(d.repair_op.default ?? d.repair_op.value)}</span><span>rebuilt: ${esc(d.repair_edit.changed.map((c) => c.feature).join(", "))} · reused: ${d.repair_edit.reused}</span>`;
    for (let i = 0; i <= fixed.length; i++) at(t + i * 650, () => { host.innerHTML = `<p class="pr-head">${op}</p>` + sheet("r02 · one edit", fixed, i) + (i === fixed.length ? `<p class="pr-sum green"><i></i>${esc(d.repaired.summary)}</p>` : ""); });
  };
  $("#pf-play").addEventListener("click", play);
  return { enter: play };
}

const MAKERS = { param, joint, vise, gear, recon, proof };
