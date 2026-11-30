// The capabilities' pictures, drawn here from the engine's output with one off-screen renderer: each 3D picture is
// rendered once at its card's size and copied into the card's canvas (again on resize and on a theme change).
import * as THREE from "three";
import { SHOW, loadDesign, buildParts, geometry, inks, inkFor, lights, viewDir, fit, sectionCaps, makeRenderer, onTheme, fmtBytes, esc } from "./showcase.js?v=b03c8da2";
import { loadGLB, fresh } from "./data.js?v=b03c8da2";

const $ = (s) => document.querySelector(s);
const PALETTE = [0x5fb3c9, 0xd9a35b, 0x8fb57a, 0xc97a6b, 0x9a8fd0, 0xc9c27a, 0x6fa0d8, 0xd08fb4, 0x7ac9b0, 0xb0a08f, 0x8aa1b5, 0xd8b98a];

export async function initCaps() {
  const off = document.createElement("canvas");
  const renderer = makeRenderer(off, { preserveDrawingBuffer: true });
  renderer.localClippingEnabled = true;
  const camera = new THREE.PerspectiveCamera(22, 1, 1, 10000); camera.up.set(0, 0, 1);
  const cards = Object.fromEntries([...document.querySelectorAll(".cap-v")].map((el) => [el.dataset.v, el]));
  const [head, box] = await Promise.all([loadDesign("pan-tilt-head"), loadDesign("planetary-gearbox")]);
  const proof = await fresh("assets/data/proof.json").then((r) => r.json());
  const reconNodes = await loadGLB("assets/data/recon.glb");

  // ---- the HTML pictures: values the engine wrote ----
  const m = box.m;
  cards.params.innerHTML = `<p class="cap-sub">${esc(m.name)} · r${String(m.rev).padStart(2, "0")}</p><div class="kv">` +
    m.params.filter((q) => q.group === "brief" || q.group === "interface" || q.group === "form").slice(0, 9).map((q) => `<span>${esc(q.label)}</span><b>${q.value} ${esc(q.unit)}</b><i>${esc(q.source)}</i>`).join("") + "</div>";
  cards.proof.innerHTML = `<p class="cap-sub">Bolted flange · r02</p>` + proof.repaired.rows.map((r) =>
    `<div class="pr"><span class="tag ${r.status === "PASS" ? "t-pass" : "t-signal"}">${esc(r.status)}</span><span class="req">${esc(r.requirement)}</span></div>`).join("");
  const ex = (m.exports && m.exports.files) || {};
  cards.exports.innerHTML = `<p class="cap-sub">${esc(m.name)}, files from one revision</p><div class="kv">` +
    Object.entries(ex).map(([kk, f]) => `<span>${esc(kk.toUpperCase())}</span><b>${fmtBytes(f.bytes)}</b><i>${esc(f.sha256 ? "sha-256 " + f.sha256.slice(0, 8) : "")}</i>`).join("") + "</div>";
  cards.mcp.innerHTML = `<p class="cap-sub">${$("#why-tools")?.dataset.count || ""} tools</p><div class="kv">` +
    [["design_brief", "a contract from the brief"], ["create_design", "code to a built design"], ["edit_design", "one feature or parameter"],
      ["get_project", "checks and the proof sheet"], ["drawing", "the engineering drawing"], ["render", "views of the real solid"]]
      .map(([t, d]) => `<span>${esc(d)}</span><b>${t}</b><i></i>`).join("") + "</div>";
  const ck = head.m.checks || [];
  const pick = (id) => ck.find((c) => c.id === id);
  $("#cap-checks").innerHTML = ["asm_interference", "asm_motion_pan", "asm_motion_tilt"].map(pick).filter(Boolean)
    .map((c) => `<span>${esc(c.status)} · ${esc(c.label)}: <b>${esc(c.value)}</b></span>`).join("");

  // the drawing: the front view of the engine's sheet, with its dimensions
  {
    const d = await fresh(SHOW + box.m.drawing).then((r) => r.json());
    const txt = await fresh(SHOW + d.svg).then((r) => r.text());
    cards.drawing.innerHTML = txt;
    const svg = cards.drawing.querySelector("svg");
    const v = d.views.find((q) => q.id === "view_front") || d.views[0];
    const pad = 28;
    svg.setAttribute("viewBox", `${v.box[0] - pad} ${v.box[1] - pad} ${v.box[2] + 2 * pad} ${v.box[3] + 2 * pad}`);
    svg.removeAttribute("width"); svg.removeAttribute("height");
    cards.drawing.classList.add("dw-svg");
    const setK = () => svg.style.setProperty("--k", (svg.getBoundingClientRect().width / (v.box[2] + 2 * pad)).toFixed(4));
    setK(); addEventListener("resize", setK);
  }

  // ---- the 3D pictures ----
  const pics = {};
  let k = inks();
  const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  pics.kernel = () => {
    const s = new THREE.Scene(); lights(s, renderer);
    const { parts } = buildParts(box.m, box.nodes, k, { edges: false, clipping: [plane] });
    for (const P of parts.values()) s.add(P.group);
    sectionCaps(parts, plane, k);
    return { s, dir: viewDir(-40, 20), fill: 1.0 };
  };
  pics.features = () => {
    const s = new THREE.Scene(); lights(s, renderer);
    const { parts } = buildParts(head.m, head.nodes, k, { partFilter: (p) => p === "yoke" });
    const order = head.m.features.map((f) => f.id);
    for (const P of parts.values()) {
      s.add(P.group);
      for (const ms of P.meshes) ms.material = new THREE.MeshStandardMaterial({ color: PALETTE[order.indexOf(ms.userData.feature) % PALETTE.length], roughness: 0.6,
        polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
    }
    return { s, dir: viewDir(-40, 26), fill: 0.9 };
  };
  pics.xray = () => {
    const s = new THREE.Scene(); lights(s, renderer);
    const { parts, edgeMat } = buildParts(head.m, head.nodes, k);
    const glass = new THREE.MeshStandardMaterial({ color: k.light ? 0x9fb3bd : 0x6d8a98, transparent: true, opacity: 0.14, depthWrite: false, side: THREE.DoubleSide });
    edgeMat.color.copy(k.datum); edgeMat.opacity = k.light ? 0.75 : 0.6;
    for (const P of parts.values()) { s.add(P.group); for (const ms of P.meshes) ms.material = glass; }
    return { s, dir: viewDir(-36, 20), fill: 0.9 };
  };
  pics.exploded = () => {
    const s = new THREE.Scene(); lights(s, renderer);
    const { parts } = buildParts(box.m, box.nodes, k, { edges: false });
    for (const P of parts.values()) { s.add(P.group); P.group.position.set(...P.info.explode); }
    return { s, dir: viewDir(-12, 16), fill: 1.0 };
  };
  pics.recon = () => {
    const s = new THREE.Scene(); lights(s, renderer);
    const node = (n) => reconNodes.find((x) => x.name === n);
    const mesh = geometry(node("mesh"));
    const left = new THREE.Group(), right = new THREE.Group();
    left.add(new THREE.Mesh(mesh, new THREE.MeshStandardMaterial({ color: k.light ? 0xb9bec3 : 0x4a5250, roughness: 0.9, flatShading: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 })));
    left.add(new THREE.LineSegments(new THREE.WireframeGeometry(mesh), new THREE.LineBasicMaterial({ color: k.light ? 0x5d6266 : 0xb4beba, transparent: true, opacity: 0.6 })));
    right.add(new THREE.Mesh(geometry(node("cad")), new THREE.MeshStandardMaterial({ color: k.alu, roughness: 0.7, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 })));
    right.add(new THREE.LineSegments(geometry(node("cad_edges"), false), new THREE.LineBasicMaterial({ color: k.edge, transparent: true, opacity: 0.7 })));
    s.add(left, right);
    return { s, dir: viewDir(-35, 36), fill: 0.9, split: [left, right] };
  };

  // each picture is built once (again on a theme change) and drawn at a yaw: still at rest, turning gently while
  // the pointer is over its card. The frame is fixed at rest, so a turning model never changes size
  const built = {};
  const build = (id) => {
    const b = pics[id]();
    const inner = new THREE.Group(); for (const ch of [...b.s.children]) if (!ch.isLight) inner.add(ch);
    const c = new THREE.Box3().setFromObject(inner).getCenter(new THREE.Vector3());
    const turn = new THREE.Group(); turn.position.copy(c); inner.position.copy(c).negate(); turn.add(inner); b.s.add(turn);
    b.turn = turn; b.box = new THREE.Box3().setFromObject(turn);       // about its own centre, upright
    return (built[id] = b);
  };
  const drawOne = (id, yaw = 0) => {
    const el = cards[id]; if (!el) return;
    const c = el.querySelector("canvas"), w = el.clientWidth, h = el.clientHeight;
    if (!w || !h) return;
    const { s, dir, fill, split, turn, box } = built[id] || build(id);
    turn.rotation.z = yaw;
    const dpr = Math.min(devicePixelRatio, 2);
    renderer.setPixelRatio(dpr); renderer.setSize(w, h, false);
    fit(camera, box, dir, w, h, { cx: w / 2, cy: h / 2, w, h }, fill);
    renderer.setClearColor(0x000000, 0);
    if (split) {
      renderer.setScissorTest(true);
      renderer.setScissor(0, 0, w / 2, h); split[0].visible = true; split[1].visible = false; renderer.render(s, camera);
      renderer.autoClear = false;
      renderer.setScissor(w / 2, 0, w / 2, h); split[0].visible = false; split[1].visible = true; renderer.clear(); renderer.render(s, camera);
      renderer.autoClear = true; renderer.setScissorTest(false);
    } else renderer.render(s, camera);
    if (c.width !== Math.round(w * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
    const ctx = c.getContext("2d");
    ctx.clearRect(0, 0, c.width, c.height);
    ctx.drawImage(off, 0, 0, c.width, c.height);
    if (split) { ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--datum"); ctx.fillRect(c.width / 2 - dpr, 0, 2 * dpr, c.height); }
  };
  const drawAll = (rebuild = false) => { k = inks(); for (const id in pics) { if (rebuild) delete built[id]; drawOne(id, 0); } };
  drawAll();
  // hover: a ±16° yaw about the vertical, eased in and back out
  const YAW = THREE.MathUtils.degToRad(16);
  for (const id in pics) {
    const li = cards[id]?.closest("li"); if (!li) continue;
    let on = false, a = 0, ph = 0, raf = 0, last = 0;
    const step = (now) => {
      raf = 0; const dt = Math.min(0.05, (now - (last || now)) / 1000); last = now;
      a += ((on ? 1 : 0) - a) * (1 - Math.exp(-dt * 5)); ph += dt * 0.9;
      drawOne(id, YAW * a * Math.sin(ph));
      if (on || a > 0.002) raf = requestAnimationFrame(step); else { a = 0; ph = 0; last = 0; drawOne(id, 0); }
    };
    li.addEventListener("pointerenter", () => { on = true; if (!raf) raf = requestAnimationFrame(step); });
    li.addEventListener("pointerleave", () => { on = false; if (!raf) raf = requestAnimationFrame(step); });
  }
  let t = 0;
  addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => drawAll(false), 200); });
  onTheme(() => drawAll(true));
}
