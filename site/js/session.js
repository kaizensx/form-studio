// The agent session, replayed from a real run of scripts/proof_demo.py over MCP (site/tools/export_session.py):
// each tool call appears with what it sent and what came back, paced by the seconds it took (with a floor so it can
// be read). Beside it the design builds feature by feature: the faces each feature made, from the engine's
// tessellation of the revision the run ended on (site/assets/data/session-flange.glb).
import * as THREE from "three";
import { reduced } from "./motion.js?v=928b9200";
import { geometry, inks, lights, viewDir, fit, makeRenderer, onTheme, esc } from "./showcase.js?v=928b9200";
import { loadGLB, fresh } from "./data.js?v=928b9200";

const $ = (s) => document.querySelector(s);

export async function initSession() {
  const [d, nodes] = await Promise.all([fresh("assets/data/session.json").then((r) => r.json()), loadGLB("assets/data/session-flange.glb")]);
  const ol = $("#ss-steps"), chips = $("#ss-feats"), proofEl = $("#ss-proof"), canvas = $("#ss-c");
  $("#ss-cap").innerHTML = `Replayed from a run of <code>${esc(d.script)}</code> over ${esc(d.transport)} on ${esc(d.date)}, ${d.wall_s} s end to end. ` +
    `The script stands in for the agent; no model runs. The model is the design at the run's last revision, shown as the faces each feature made.`;
  const argText = (a) => Object.entries(a || {}).map(([k2, v]) => `<span class="a">${esc(k2)}=</span>${esc(typeof v === "string" ? `"${v}"` : v)}`).join(", ");
  ol.innerHTML = d.steps.map((s, i) => `<li><span class="n">${String(i + 1).padStart(2, "0")}</span><span class="call"><code>${esc(s.tool)}</code>(${argText(s.args)})</span>` +
    `<span class="t">${s.s} s</span>${(s.result || []).map((r) => `<span class="res ${s.error ? "err" : s.tone || ""}">${esc(r)}</span>`).join("") || `<span class="res">${s.error ? "error" : "ok"}</span>`}</li>`).join("");
  const lis = [...ol.children];
  const feats = [...new Set(nodes.filter((n) => !n.lines).map((n) => n.extras.feature))];
  const order = ["disc", "bore", "holes", "edges"].filter((f) => feats.includes(f)).concat(feats.filter((f) => !["disc", "bore", "holes", "edges"].includes(f)));
  chips.innerHTML = order.map((f) => `<li data-f="${esc(f)}">${esc(f)}</li>`).join("");

  // the 3D view
  const renderer = makeRenderer(canvas);
  const scene = new THREE.Scene(); lights(scene, renderer);
  let k = inks();
  const mat = new THREE.MeshStandardMaterial({ color: k.alu, roughness: 0.55, metalness: 0.08, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
  const hot = new THREE.MeshStandardMaterial({ color: k.cut, roughness: 0.5, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
  const byF = {};
  const root = new THREE.Group(); scene.add(root);
  for (const n of nodes) {
    if (n.lines) { const e = new THREE.LineSegments(geometry(n, false), new THREE.LineBasicMaterial({ color: k.edge, transparent: true, opacity: 0.45 })); e.visible = false; root.add(e); byF["#edges"] = e; continue; }
    const ms = new THREE.Mesh(geometry(n), mat); ms.visible = false; root.add(ms); (byF[n.extras.feature] ||= []).push(ms);
  }
  const box = new THREE.Box3().setFromObject(root.children.length ? (root.children.forEach((c) => (c.visible = true)), root) : root);
  root.children.forEach((c) => (c.visible = false));
  const dir = viewDir(-30, 38);
  let spin = 0, raf = 0, last = 0, drawn = 0, W = 1, H = 1;
  const size = () => { const r = canvas.getBoundingClientRect(); W = Math.max(1, r.width); H = Math.max(1, r.height); renderer.setSize(W, H, false); };
  const render = () => {
    root.rotation.z = spin;
    fit(camera, box, dir, W, H, null, 0.82);
    renderer.render(scene, camera);
  };
  const camera = new THREE.PerspectiveCamera(22, 1, 1, 5000); camera.up.set(0, 0, 1);
  // a slow turn (a quarter radian a second) reads the same at 30 frames a second, at half the work; off screen it stops
  const loop = (now) => {
    raf = 0; const dt = Math.min(0.05, (now - (last || now)) / 1000); last = now;
    spin += dt * 0.25;
    if (now - drawn >= 32) { drawn = now; render(); }
    if (onScreen) raf = requestAnimationFrame(loop); else last = 0;
  };
  const go = () => { if (!raf && !reduced) raf = requestAnimationFrame(loop); };

  const showF = (f, on, isHot = false) => { (byF[f] || []).forEach((ms) => { ms.visible = on; ms.material = isHot ? hot : mat; }); const c = chips.querySelector(`[data-f="${f}"]`); if (c) { c.classList.toggle("built", on); c.classList.toggle("hot", isHot); } };
  const rows = (list) => list.map((r) => `<div class="pr ${r.status === "PASS" ? "" : "bad"}"><span class="tag ${r.status === "PASS" ? "t-pass" : "t-signal"}">${esc(r.status)}</span><span class="req">${esc(r.requirement)}</span><span class="meas">${esc(r.measured)}</span></div>`).join("");

  let timers = [];
  const play = () => {
    timers.forEach(clearTimeout); timers = [];
    const at = (ms, fn) => timers.push(setTimeout(fn, reduced ? 0 : ms));
    lis.forEach((li) => li.classList.remove("on", "now"));
    order.forEach((f) => showF(f, false)); if (byF["#edges"]) byF["#edges"].visible = false; proofEl.innerHTML = "";
    let t = 300;
    d.steps.forEach((s, i) => {
      at(t, () => { lis.forEach((li) => li.classList.remove("now")); lis[i].classList.add("on", "now"); });
      const dur = Math.max(1100, Math.min(3200, s.s * 600));      // paced by the real seconds, readable either way
      if (s.build) {
        const first = i === d.steps.findIndex((q) => q.build);
        s.build.forEach((f, j) => at(t + 250 + j * (dur / (s.build.length + 1)), () => { showF(f, true, true); if (first && byF["#edges"]) byF["#edges"].visible = true; }));
        at(t + dur, () => s.build.forEach((f) => showF(f, true, false)));
      }
      if (s.rows) at(t + dur * 0.8, () => { proofEl.innerHTML = rows(s.rows); });
      t += dur + 500;
    });
    at(t, () => lis.forEach((li) => li.classList.remove("now")));
  };
  $("#ss-replay").addEventListener("click", play);
  onTheme(() => { k = inks(); mat.color.set(k.alu); hot.color.set(k.cut); if (byF["#edges"]) byF["#edges"].material.color.set(k.edge); render(); });
  addEventListener("resize", () => { size(); render(); });
  size(); render();
  let onScreen = false;
  new IntersectionObserver(([e]) => { onScreen = e.isIntersecting; if (onScreen) go(); }, { rootMargin: "10% 0px" }).observe(canvas);
  const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { io.disconnect(); play(); } }, { threshold: 0.35 });
  io.observe($("#ss"));
}
