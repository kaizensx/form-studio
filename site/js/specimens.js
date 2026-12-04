// The Showcase page (site/showcase/): every design in site/assets/showcase/index.json with the `showcase` role, as
// a specimen. One stage stays on screen while the designs scroll past it: the current one turns and comes apart
// along the engine's explode vectors as its section passes, in a drafting frame with its overall size. Drag turns
// it; the bar below takes it apart by hand, looks through it (X-ray), cuts it (Section) or colours it by feature.
// The drawer lists its feature tree, as the app's Tree panel does, and its checks. Every number on the page is
// read from the design's own export (site/tools/export_showcase.py); nothing is typed by hand.
import * as THREE from "three";
import { clamp, easeInOut } from "./motion.js?v=3fdd9e2c";
import { reducedMotion as reduced, fresh } from "./data.js?v=3fdd9e2c";
import { setShowBase, loadDesign, buildParts, sectionCaps, inks, lights, viewDir, fitPoints, makeRenderer, onTheme, esc, fmtBytes } from "./showcase.js?v=3fdd9e2c";

setShowBase("../assets/showcase/");
const BASE = "../assets/showcase/";
const $ = (s, r = document) => r.querySelector(s);
const PALETTE = [0x5fb3c9, 0xd9a35b, 0x8fb57a, 0xc97a6b, 0x9a8fd0, 0xc9c27a, 0x6fa0d8, 0xd08fb4, 0x7ac9b0, 0xb0a08f, 0x8aa1b5, 0xd8b98a];
const ROLE_C = { structure: "#8a929b", interface: "#3ee6ff", access: "#d9a35b", finish: "#8fb57a" };
const phone = () => innerWidth <= 900;
const num = (v) => (typeof v === "number" ? (Math.abs(v) >= 100 ? Math.round(v) : +v.toFixed(2)).toLocaleString("en-GB") : esc(v));

const stage = $("#sc-stage"), canvas = $("#sc-canvas"), list = $("#sc-list"), strip = $("#sc-strip");
const apart = $("#sc-apart"), drawer = $("#sc-drawer");
const renderer = makeRenderer(canvas);
renderer.localClippingEnabled = true;
const camera = new THREE.PerspectiveCamera(26, 1, 1, 10000);
camera.up.set(0, 0, 1);

let k = inks();
const specs = [];             // { d, sec, m, built, loading }
let cur = -1, amount = 0, manual = null, az = -38, el = 22, dragAz = 0, dragEl = 0, dirty = true, hl = null, raf = 0;
const modes = { xray: false, section: false, features: false };

// ---------- the page: one card per design, one button in the strip ----------
const idx = await fresh(BASE + "index.json").then((r) => r.json());
let items = idx.designs.filter((d) => (d.roles || []).includes("showcase"));
if (!items.length) items = idx.designs;
const N = items.length, two = (i) => String(i + 1).padStart(2, "0");

list.innerHTML = items.map((d, i) => `<section class="sc-spec" id="${esc(d.slug)}" data-i="${i}" aria-labelledby="sc-t-${i}">
  <article class="sc-card">
    <p class="no"><span>${two(i)}</span> / ${two(N - 1)} &nbsp;·&nbsp; rev ${esc(d.rev)}</p>
    <h2 id="sc-t-${i}">${esc(d.name)}</h2>
    <p class="sum">${esc(d.summary)}</p>
    <dl class="sc-n"><div><dt>Parts</dt><dd>${d.parts}</dd></div><div><dt>Features</dt><dd>${d.features}</dd></div>
      <div><dt>Joints</dt><dd>${d.joints}</dd></div><div><dt>Build</dt><dd>${num(d.build_s)}<small>s</small></dd></div></dl>
    <p class="sc-built"></p>
    <ul class="sc-p" aria-label="Key parameters"></ul>
    <div class="sc-proof"></div>
    <div class="sc-act">
      <button type="button" class="btn small primary" data-tree="${i}">Feature tree and checks</button>
      <a class="btn small" href="${BASE}${esc(d.glb)}" download>Mesh · GLB ${fmtBytes(d.glb_bytes)}</a>
      ${d.step_url ? `<a class="btn small" href="${esc(d.step_url)}">STEP</a>` : ""}
    </div>
    ${d.source_url ? `<p class="src">Source: <a href="${esc(d.source_url)}">design.py on GitHub</a></p>` : ""}
    ${d.provisional ? '<p class="src mono">Still being written</p>' : ""}
  </article>
</section>`).join("");
strip.innerHTML = items.map((d, i) => `<li><button type="button" data-go="${i}"><b>${two(i)}</b>${esc(d.name)}</button></li>`).join("");

for (const [i, sec] of [...list.children].entries()) specs.push({ d: items[i], sec, m: null, built: null, loading: null });

// what the card says once the design's own export is read: how it is built, its first parameters, its checks
function fillCard(S) {
  const { m, sec } = S, c = $(".sc-card", sec);
  const kinds = new Set(m.features.map((f) => f.role));
  $(".sc-built", c).textContent = `${m.features.length} named features on ${m.parts.length} parts` +
    (m.joints?.length ? `, ${m.joints.length} joint${m.joints.length > 1 ? "s" : ""}` : "") +
    `: ${[...kinds].join(", ")}. Built by the CAD kernel; ${m.triangles.toLocaleString("en-GB")} triangles in the mesh.`;
  $(".sc-p", c).innerHTML = m.params.slice(0, 4).map((p) =>
    `<li><span>${esc(p.label)}</span><b>${num(p.value)}${p.unit ? " " + esc(p.unit) : ""}</b></li>`).join("");
  const st = (s) => m.checks.filter((x) => x.status === s).length;
  const pass = st("PASS"), warn = st("WARN"), fail = st("FAIL"), na = m.checks.length - pass - warn - fail, n = m.checks.length;
  $(".sc-proof", c).innerHTML = n ? `<span class="bar" aria-hidden="true"><i class="ok" style="width:${(pass / n) * 100}%"></i><i class="warn" style="width:${(warn / n) * 100}%"></i></span>
    <span><b>${pass} of ${n}</b> checks pass${warn ? `, ${warn} warn` : ""}${fail ? `, ${fail} fail` : ""}${na ? `, ${na} not applicable` : ""}</span>` : "";
}

// ---------- loading: the current design first, then the next; every JSON is small, every mesh waits ----------
function load(i) {
  const S = specs[i];
  if (!S || S.loading) return S?.loading;
  S.loading = loadDesign(S.d.slug).then(({ m, nodes }) => { S.m = m; S.nodes = nodes; fillCard(S); build(S); if (i === cur) show(i); return S; });
  return S.loading;
}
for (const S of specs) fresh(BASE + S.d.json).then((r) => r.json()).then((m) => { if (!S.m) { S.m = m; fillCard(S); } });

function build(S) {
  const { m, nodes } = S;
  const scene = new THREE.Scene(); lights(scene);
  const { parts, edgeMat, mats } = buildParts(m, nodes, k);
  const inner = new THREE.Group(); scene.add(inner);
  const order = m.features.map((f) => f.id);
  const pts = [];
  for (const P of parts.values()) {
    inner.add(P.group);
    const off = new THREE.Vector3(...(P.info.explode || [0, 0, 0]));
    // sampled vertices per part (fit by the model's own points, assembled and apart)
    for (const ms of P.meshes) {
      const a = ms.geometry.attributes.position, step = Math.max(1, Math.floor(a.count / 60));
      for (let j = 0; j < a.count; j += step) pts.push({ p: new THREE.Vector3(a.getX(j), a.getY(j), a.getZ(j)), off });
      ms.userData.base = ms.material;
      ms.userData.feat = new THREE.MeshStandardMaterial({ color: PALETTE[Math.max(0, order.indexOf(ms.userData.feature)) % PALETTE.length], roughness: 0.6, metalness: 0.05,
        polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
    }
  }
  const glass = new THREE.MeshStandardMaterial({ color: k.light ? 0x9fb3bd : 0x6d8a98, transparent: true, opacity: 0.13, depthWrite: false, side: THREE.DoubleSide });
  const hlMat = new THREE.MeshStandardMaterial({ color: k.datum, emissive: k.datum, emissiveIntensity: 0.35, roughness: 0.5 });
  const box = new THREE.Box3(...[m.bbox[0], m.bbox[1]].map((v) => new THREE.Vector3(...v)));
  const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -box.getCenter(new THREE.Vector3()).y);
  S.built = { scene, parts, edgeMat, mats, inner, pts, glass, hlMat, box, plane, caps: null, edgeBase: edgeMat.color.clone() };
}

// ---------- the view ----------
function applyModes(S) {
  const B = S?.built; if (!B) return;
  const clip = modes.section ? [B.plane] : null;
  if (modes.section && !B.caps) B.caps = sectionCaps(B.parts, B.plane, k);
  if (B.caps) for (const c of B.caps) c.P.group.children.forEach((o) => { if (o.material === c.cap || o.material === c.line) o.visible = modes.section && !modes.xray; });
  for (const P of B.parts.values()) for (const ms of P.meshes) {
    let mat = modes.xray ? B.glass : modes.features ? ms.userData.feat : ms.userData.base;
    if (hl && ms.userData.feature === hl) mat = B.hlMat;
    mat.clippingPlanes = modes.xray ? null : clip;
    mat.needsUpdate = true;
    ms.material = mat;
  }
  B.edgeMat.clippingPlanes = modes.xray ? null : clip;
  B.edgeMat.color.copy(modes.xray ? k.datum : B.edgeBase);
  B.edgeMat.opacity = modes.xray ? 0.65 : 0.7;
  B.edgeMat.needsUpdate = true;
  wake();
}

// the free room the model may fill: right of the card on a desk, the top of the screen on a phone
// (below the strip: while the page's heading is on screen the room is lower and smaller, and it grows as it goes)
function room(W, H) {
  // the strip only pushes the room down while the stage is pinned at the top; at the page's end the stage scrolls away
  const st = stage.getBoundingClientRect().top, below = st < 0 ? 0 : strip.getBoundingClientRect().bottom - st;
  if (phone()) {
    const y = Math.max(126, below + 40), bottom = H * 0.56;
    stage.classList.toggle("hold", y > bottom - 160);       // the page's heading is still up: the bar waits below it
    return { x: 16, y, w: W - 32, h: Math.max(120, bottom - y) };
  }
  const card = specs[0] && $(".sc-card", specs[0].sec).getBoundingClientRect();
  const left = card ? Math.max(card.right, 0) + 56 : W * 0.4;
  // the frame's label (26 px above the room) lines up with the card's top (sticky at 130 px, showcase.css)
  const card0 = specs[0] ? parseFloat(getComputedStyle($(".sc-card", specs[0].sec)).top) || 130 : 130;
  const y = Math.max(card0 + 26, below + 56);
  return { x: left, y, w: Math.max(240, W - left - 56), h: Math.max(160, H - y - 108) };
}

const _v = new THREE.Vector3(), _p = [];
function frame() {
  const S = specs[cur], B = S?.built;
  const W = stage.clientWidth, H = stage.clientHeight;
  if (canvas.width !== Math.round(W * renderer.getPixelRatio()) || canvas.height !== Math.round(H * renderer.getPixelRatio())) renderer.setSize(W, H, false);
  const R = room(W, H);
  stage.style.setProperty("--fx", R.x + "px"); stage.style.setProperty("--fy", R.y + "px");
  stage.style.setProperty("--fw", R.w + "px"); stage.style.setProperty("--fh", R.h + "px");
  if (!B) { renderer.clear(); return; }
  const t = easeInOut(clamp(amount));
  for (const P of B.parts.values()) P.group.position.set(...(P.info.explode || [0, 0, 0])).multiplyScalar(t);
  _p.length = 0;
  for (const q of B.pts) _p.push(_v.clone().copy(q.p).addScaledVector(q.off, t));
  const dir = viewDir(az + dragAz, clamp(el + dragEl, -20, 75));
  const rect = { cx: R.x + R.w / 2, cy: R.y + R.h / 2, w: R.w, h: R.h };
  fitPoints(camera, _p, dir, W, H, rect, 0.9);
  camera.updateMatrixWorld();          // project() reads the camera's world matrix, which render() alone refreshes
  // the projected bounds' middle on the room's middle (perspective moves it a little from the fit's centre)
  let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
  for (const p of _p) { _v.copy(p).project(camera); x0 = Math.min(x0, _v.x); x1 = Math.max(x1, _v.x); y0 = Math.min(y0, _v.y); y1 = Math.max(y1, _v.y); }
  // screen error of the bounds' middle against the room's middle; a larger view offset moves the picture left / up
  const ex = ((x0 + x1) / 2) * W / 2 + W / 2 - rect.cx, ey = -((y0 + y1) / 2) * H / 2 + H / 2 - rect.cy;
  camera.setViewOffset(W, H, W / 2 - rect.cx + ex, H / 2 - rect.cy + ey, W, H);
  camera.updateProjectionMatrix();
  let a0 = 1e9, a1 = -1e9, b0 = 1e9, b1 = -1e9;
  for (const p of _p) { _v.copy(p).project(camera); a0 = Math.min(a0, _v.x); a1 = Math.max(a1, _v.x); b0 = Math.min(b0, _v.y); b1 = Math.max(b1, _v.y); }
  stage.dataset.bbox = `${(((a0 + a1) / 2) * W / 2 + W / 2 - rect.cx).toFixed(1)},${(-((b0 + b1) / 2) * H / 2 + H / 2 - rect.cy).toFixed(1)}`;
  renderer.render(B.scene, camera);
}

// one frame per change: nothing runs while nothing moves
function loop() { raf = 0; if (dirty) { dirty = false; frame(); } }
function wake() { dirty = true; if (!raf) raf = requestAnimationFrame(loop); }
wake();

// ---------- which specimen, and how far through it ----------
function show(i) {
  const S = specs[i]; if (!S) return;
  $("#sc-id").innerHTML = `Specimen <span>${two(i)}</span> &nbsp;${esc(S.d.name)}`;
  if (S.m) {
    const [a, b] = S.m.bbox, f = (j) => Math.round(b[j] - a[j]);
    $("#sc-dims").textContent = `${f(0)} × ${f(1)} × ${f(2)} mm overall, assembled`;
  }
  $("#sc-load").hidden = !!S.built;
  applyModes(S);
  wake();
}
function activate(i) {
  if (i === cur) return;
  const first = cur < 0;
  cur = i; manual = null; dragAz = 0; dragEl = 0; hl = null;
  strip.querySelectorAll("button").forEach((b, j) => b.setAttribute("aria-current", j === i ? "true" : "false"));
  strip.querySelector(`[data-go="${i}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  specs.forEach((S, j) => S.sec.classList.toggle("on", j === i));
  load(i); load(i + 1);
  if (first || reduced()) { show(i); return; }
  canvas.classList.add("out");
  setTimeout(() => { show(i); canvas.classList.remove("out"); }, 240);
  if (!drawer.hidden) openTree(i);
}
function onScroll() {
  const H = innerHeight, mid = H * 0.5;
  let i = 0, p = 0;
  for (const [j, S] of specs.entries()) {
    const r = S.sec.getBoundingClientRect();
    if (r.top <= mid) { i = j; p = clamp((mid - r.top) / Math.max(1, r.height - H * 0.3)); }
  }
  activate(i);
  // scrolling takes it apart and turns it a little: assembled at the start, apart through the middle
  if (manual == null) {
    amount = reduced() ? 0 : clamp((p - 0.12) / 0.45);
    apart.value = Math.round(amount * 1000);
  }
  az = -38 + (reduced() ? 0 : p * 34);
  wake();
}
addEventListener("scroll", onScroll, { passive: true });
addEventListener("resize", () => { wake(); onScroll(); });
onScroll();

// ---------- the controls ----------
apart.addEventListener("input", () => { manual = apart.value / 1000; amount = manual; wake(); });
document.querySelectorAll(".sc-btns [data-mode]").forEach((b) => b.addEventListener("click", () => {
  const m = b.dataset.mode; modes[m] = !modes[m];
  if (m === "xray" && modes.xray) modes.features = false;
  if (m === "features" && modes.features) modes.xray = false;
  document.querySelectorAll(".sc-btns [data-mode]").forEach((x) => x.setAttribute("aria-pressed", String(modes[x.dataset.mode])));
  applyModes(specs[cur]);
}));
$("#sc-reset").addEventListener("click", () => {
  dragAz = 0; dragEl = 0; manual = null; Object.keys(modes).forEach((m) => (modes[m] = false));
  document.querySelectorAll(".sc-btns [data-mode]").forEach((x) => x.setAttribute("aria-pressed", "false"));
  applyModes(specs[cur]); onScroll();
});
// drag to turn (a touch that moves mostly up and down still scrolls the page)
let drag = null;
canvas.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, az: dragAz, el: dragEl, id: e.pointerId, on: e.pointerType !== "touch" }; if (drag.on) { canvas.setPointerCapture(e.pointerId); canvas.classList.add("grab"); } });
canvas.addEventListener("pointermove", (e) => {
  if (!drag) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (!drag.on) { if (Math.abs(dx) > 8 && Math.abs(dx) > Math.abs(dy)) { drag.on = true; canvas.setPointerCapture(drag.id); } else return; }
  dragAz = drag.az - dx * 0.35; dragEl = drag.el + dy * 0.25; wake();
});
const end = () => { drag = null; canvas.classList.remove("grab"); };
canvas.addEventListener("pointerup", end); canvas.addEventListener("pointercancel", end);
canvas.addEventListener("keydown", (e) => { if (e.key === "ArrowLeft") dragAz += 8; else if (e.key === "ArrowRight") dragAz -= 8; else return; wake(); e.preventDefault(); });
canvas.tabIndex = 0;

strip.addEventListener("click", (e) => {
  const b = e.target.closest("[data-go]"); if (!b) return;
  const sec = specs[+b.dataset.go].sec, y = sec.getBoundingClientRect().top + scrollY - innerHeight * 0.5 + 4;
  scrollTo({ top: Math.max(0, y), behavior: reduced() ? "auto" : "smooth" });
});

// ---------- the drawer: the feature tree and the checks ----------
function openTree(i) {
  const S = specs[i]; if (!S?.m) return;
  const m = S.m, order = m.features.map((f) => f.id);
  $("#sc-drawer-t").textContent = `${m.name} · tree`;
  const roleN = (r) => m.features.filter((f) => f.role === r).length;
  $("#sc-drawer-b").innerHTML = `<h3><span>Features in build order</span><span>${m.features.length}</span></h3>
  <ul class="sc-tree">${m.features.map((f) => `<li tabindex="0" data-f="${esc(f.id)}" style="--c:${modes.features ? "#" + PALETTE[order.indexOf(f.id) % PALETTE.length].toString(16).padStart(6, "0") : ROLE_C[f.role] || "#8a929b"}">
    <span class="n">${f.n}</span><span class="l">${esc(f.label)}</span><span class="r">${esc(f.role)}</span>
    ${(f.values || []).length ? `<span class="v">${f.values.map((v) => `${esc(v.param)} ${num(v.value)}${v.unit ? " " + esc(v.unit) : ""}`).join(" · ")}</span>` : ""}</li>`).join("")}</ul>
  <h3><span>Checks</span><span>${m.checks.filter((c) => c.status === "PASS").length} of ${m.checks.length} pass</span></h3>
  <ul class="sc-checks">${m.checks.map((c) => `<li><span class="st ${c.status === "N/A" ? "NA" : esc(c.status)}">${esc(c.status)}</span><span class="t">${esc(c.label)}</span>
    ${c.detail || c.value != null ? `<span class="d">${esc(c.detail || "")}${c.value != null && c.value !== "" && !c.detail ? esc(c.value) : ""}</span>` : ""}</li>`).join("")}</ul>
  <h3><span>Roles</span><span></span></h3>
  <p class="d" style="margin:0 10px;font-size:12.5px;color:var(--ink2)">${["structure", "interface", "access", "finish"].filter(roleN).map((r) => `${roleN(r)} ${r}`).join(" · ")}. Hover a feature to light its faces.</p>`;
  drawer.hidden = false;
}
list.addEventListener("click", (e) => { const b = e.target.closest("[data-tree]"); if (b) openTree(+b.dataset.tree); });
$("#sc-drawer-x").addEventListener("click", () => { drawer.hidden = true; hl = null; applyModes(specs[cur]); });
addEventListener("keydown", (e) => { if (e.key === "Escape" && !drawer.hidden) { drawer.hidden = true; hl = null; applyModes(specs[cur]); } });
const light = (e) => { const li = e.target.closest?.("[data-f]"); const f = li ? li.dataset.f : null; if (f !== hl) { hl = f; applyModes(specs[cur]); } };
$("#sc-drawer-b").addEventListener("pointerover", light);
$("#sc-drawer-b").addEventListener("focusin", light);
$("#sc-drawer-b").addEventListener("pointerleave", () => { hl = null; applyModes(specs[cur]); });

onTheme(() => {
  k = inks();
  for (const S of specs) if (S.built) build(S);
  applyModes(specs[cur]);
});
