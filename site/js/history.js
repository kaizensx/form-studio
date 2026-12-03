// The feature history, exploded: one part of a showcase design (the pan-tilt head's yoke), each feature of its design
// code standing as its own plate, in the order the code builds them. The plates are the faces each feature made, from
// the engine's per-feature tessellation (site/assets/showcase, one mesh per part and feature); a feature that adds is
// drawn in the part's ink, one that cuts in the cut ink. Scrolling puts them back together into the part; pointing at
// a plate, or at its row, lifts it and shows what it is and the values it reads. Drawn only when something changes.
// Reduced motion: the part assembled, with the same rows.
import * as THREE from "three";
import { scrub, span, easeInOut, reduced } from "./motion.js?v=928b9200";
import { loadDesign, geometry, inks, lights, viewDir, fit, makeRenderer, onTheme, esc } from "./showcase.js?v=928b9200";
import { fresh } from "./data.js?v=928b9200";

const SLUG = "pan-tilt-head", PART = "yoke";
const $ = (s) => document.querySelector(s);
const fmt = (v) => (Math.abs(v) >= 100 ? Math.round(v) : +(+v).toPrecision(3)).toLocaleString("en");

export async function initHistory() {
  const sec = $("#history"), canvas = $("#hs-c"), list = $("#hs-list"), card = $("#hs-card");
  if (!sec || !canvas) return;
  const idx = await fresh("assets/showcase/index.json").then((r) => r.json());
  if (!idx.designs.some((d) => d.slug === SLUG)) { sec.hidden = true; return; }
  const { m, nodes } = await loadDesign(SLUG);
  const feats = m.features.filter((f) => f.nodes.includes(`${PART}/${f.id}`)).sort((a, b) => a.n - b.n);
  const params = Object.fromEntries(m.params.map((p) => [p.key, p]));
  const partName = (m.parts || []).find((p) => p.id === PART)?.label || "Yoke";
  $("#hs-part").textContent = `${partName}, ${m.name.toLowerCase()} · ${feats.length} features · r${String(m.rev).padStart(2, "0")}`;

  // the rows: number, name, what it does, the values it reads
  const reads = (f) => (f.values || []).map((v) => `${params[v.param]?.label || v.param} ${fmt(v.value)}${v.unit ? " " + v.unit : ""}`);
  list.innerHTML = feats.map((f, i) => `<li data-i="${i}" tabindex="0"><span class="n mono">${String(f.n).padStart(2, "0")}</span>` +
    `<b>${esc(f.label)}</b><span class="tag ${f.kind === "cut" ? "t-datum" : "t-ink"}">${f.kind === "cut" ? "cut" : "add"}</span></li>`).join("");
  const rows = [...list.children];

  // the plates
  const renderer = makeRenderer(canvas);
  const scene = new THREE.Scene(); lights(scene, renderer);
  let k = inks();
  const mats = { add: new THREE.MeshStandardMaterial({ color: k.alu, roughness: 0.56, metalness: 0.08, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }),
                 cut: new THREE.MeshStandardMaterial({ color: k.cut, roughness: 0.5, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }) };
  const edge = new THREE.LineBasicMaterial({ color: k.edge, transparent: true, opacity: 0.6 });
  const lit = new THREE.LineBasicMaterial({ color: k.datum });
  const root = new THREE.Group(); scene.add(root);
  const plates = feats.map((f) => {
    const g = new THREE.Group();
    for (const n of nodes) {
      if (n.lines || n.extras.part !== PART || n.extras.feature !== f.id) continue;
      const ms = new THREE.Mesh(geometry(n), mats[f.kind === "cut" ? "cut" : "add"]);
      ms.userData.plate = g;
      ms.add(new THREE.LineSegments(new THREE.EdgesGeometry(ms.geometry, 30), edge));
      g.add(ms);
    }
    root.add(g);
    return g;
  });
  const assembled = new THREE.Box3().setFromObject(root);
  const size = assembled.getSize(new THREE.Vector3());
  const dir = viewDir(-34, 26);
  // the plates fan out across the view (to the camera's right and a little up), so a tall part still reads as a deck
  const right = new THREE.Vector3().crossVectors(dir.clone().negate(), new THREE.Vector3(0, 0, 1)).normalize();
  const fan = right.clone().multiplyScalar(-1).addScaledVector(new THREE.Vector3(0, 0, 1), 0.38).normalize();
  const gap = Math.max(size.x, size.y, size.z) * 0.2;
  plates.forEach((g, i) => g.position.copy(fan).multiplyScalar(i * gap));
  const stack = new THREE.Box3().setFromObject(root);
  const view = new THREE.Box3();
  const camera = new THREE.PerspectiveCamera(22, 1, 1, 10000); camera.up.set(0, 0, 1);
  let W = 1, H = 1, apart = reduced ? 0 : 1, hot = -1, raf = 0;
  const resize = () => { const r = canvas.getBoundingClientRect(); W = Math.max(1, r.width); H = Math.max(1, r.height); renderer.setSize(W, H, false); draw(); };
  const frame = () => {
    raf = 0;
    plates.forEach((g, i) => {
      const lift = i === hot && !reduced ? gap * 0.45 : 0;
      g.position.copy(fan).multiplyScalar(i * gap * apart).z += lift;
      g.traverse((o) => { if (o.isLineSegments) o.material = i === hot ? lit : edge; });
    });
    // framed on the stack as it stands now: closing up, the part grows to fill the view
    view.min.lerpVectors(assembled.min, stack.min, apart); view.max.lerpVectors(assembled.max, stack.max, apart);
    fit(camera, view, dir, W, H, null, 0.86);
    renderer.render(scene, camera);
  };
  const draw = () => { if (!raf) raf = requestAnimationFrame(frame); };

  const show = (i) => {
    if (i === hot) return;
    hot = i;
    rows.forEach((r, j) => r.classList.toggle("on", j === i));
    const f = feats[i];
    if (!f) { card.hidden = true; draw(); return; }
    const vals = reads(f);
    card.innerHTML = `<p class="mono">${String(f.n).padStart(2, "0")} · ${f.kind === "cut" ? "cuts" : "adds"} · ${esc(f.role)}</p><b>${esc(f.label)}</b>` +
      (vals.length ? `<ul>${vals.map((v) => `<li>${esc(v)}</li>`).join("")}</ul>` : `<span>Reads no named value: its sizes follow the features before it.</span>`) +
      `<span class="mono">${fmt(f.dvol_mm3 / 1000)} cm³ ${f.kind === "cut" ? "removed" : "added"} · built in ${(f.build_s * 1000).toFixed(0)} ms</span>`;
    card.hidden = false;
    draw();
  };
  rows.forEach((r, i) => { r.addEventListener("pointerenter", () => show(i)); r.addEventListener("focus", () => show(i)); });
  list.addEventListener("pointerleave", () => show(-1));
  list.addEventListener("focusout", (e) => { if (!list.contains(e.relatedTarget)) show(-1); });
  // pointing at a plate on the canvas
  const ray = new THREE.Raycaster(), ptr = new THREE.Vector2();
  canvas.addEventListener("pointermove", (e) => {
    const r = canvas.getBoundingClientRect();
    ptr.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ptr, camera);
    const hit = ray.intersectObjects(root.children, true).find((h) => h.object.isMesh);
    show(hit ? plates.indexOf(hit.object.userData.plate) : -1);
  });
  canvas.addEventListener("pointerleave", () => show(-1));

  if (!reduced) scrub($("#hs-stage"), (p) => { apart = 1 - easeInOut(span(p, 0.1, 0.42)); draw(); }, { mode: "pass", smooth: 9 });
  onTheme(() => { k = inks(); mats.add.color.set(k.alu); mats.cut.color.set(k.cut); edge.color.set(k.edge); lit.color.set(k.datum); draw(); });
  addEventListener("resize", resize);
  resize();
  sec.classList.add("ready");
}
