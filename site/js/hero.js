// The hero: the showcase assembly as a feature stack. Scrolling through the track fades the copy, takes the parts
// apart along the engine's explode vectors, then spreads each part's features (the faces each one made) along the
// part's own direction: structure in the part's ink, cuts and finishes as a translucent ghost. Labels carry the
// parameter values the exporter read from the revision.
import * as THREE from "three";
import { scrub, easeInOut, span, clamp, reduced } from "./motion.js";
import { loadDesign, buildParts, inks, inkFor, lights, viewDir, fitPoints, contactShadow, makeRenderer, onTheme, esc } from "./showcase.js";

const $ = (s) => document.querySelector(s);

export async function initHero(slug = "planetary-gearbox") {
  const view = $("#hx-view"), canvas = $("#hx-c"), ol = $("#hx-labels"), lead = $("#hx-lead"), meta = $("#hx-meta"), bar = $("#hx-bar");
  const copy = $(".hx-copy"), foot = $(".hx-foot");
  const { m, nodes } = await loadDesign(slug);
  const labelled = m.features.filter((f) => f.labelled);
  ol.innerHTML = labelled.map((f, i) => `<li><span class="n">${String(i + 1).padStart(2, "0")}</span><b>${esc(f.label)}</b>` +
    (f.text ? `<span class="v">${esc(f.text)}</span>` : "") + `</li>`).join("");
  const lis = [...ol.children];
  meta.innerHTML = `${esc(m.name)} · rev ${m.rev} · ${m.parts.length} parts · ${m.features.length} features · built in ${m.build_s} s` +
    (m.provisional ? ` · <span class="prov">showcase design, still being written</span>` : "");

  let renderer;
  try { renderer = makeRenderer(canvas); } catch { view.classList.add("flat"); return; }
  const scene = new THREE.Scene();
  lights(scene, renderer);
  let k = inks();
  const { parts, edgeMat, mats } = buildParts(m, nodes, k);
  // a design that comes apart along X is stood on end, so its stack reads upwards beside the labels (a view turn only)
  const root = new THREE.Group(); scene.add(root);
  const sum = [0, 0, 0]; m.parts.forEach((p) => p.explode.forEach((x, i) => (sum[i] += Math.abs(x))));
  if (sum[0] > sum[2] && sum[0] > sum[1]) root.rotation.y = -Math.PI / 2;
  const ghost = new THREE.MeshStandardMaterial({ color: k.cut, transparent: true, opacity: 0.3, depthWrite: false, side: THREE.DoubleSide, roughness: 0.4 });
  const order = Object.fromEntries(m.features.map((f, i) => [f.id, i]));
  const items = [];                                     // every feature mesh with its part's explode and its own lift
  for (const P of parts.values()) {
    root.add(P.group);
    const ex = new THREE.Vector3(...P.info.explode);
    const dir = ex.lengthSq() > 1e-6 ? ex.clone().normalize() : root.rotation.y ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 0, 1);
    P.group.updateMatrixWorld();
    const size = new THREE.Box3().setFromObject(P.group).getSize(new THREE.Vector3()).length();
    // the part's own features stay together; what it cuts, seats and finishes rises out of it, one layer each
    const step = clamp(size * 0.06, 5, 10);
    const cuts = [...new Set(P.meshes.filter((x) => x.userData.role !== "structure").map((x) => x.userData.feature))]
      .sort((a, b) => (order[a] ?? 99) - (order[b] ?? 99));
    for (const mesh of P.meshes) {
      const kIdx = cuts.indexOf(mesh.userData.feature);
      mesh.userData.base = mesh.material;
      items.push({ mesh, P, lift: dir.clone().multiplyScalar(kIdx < 0 ? 0 : (kIdx + 1) * step), cut: kIdx >= 0 });
    }
    P.ex = ex;
  }
  const anchors = labelled.map((f) => {
    const pts = [];
    // a feature can leave faces on several parts; when one part bears the feature's own name, it is the one to point at
    const own = items.some((it) => it.mesh.userData.feature === f.id && it.P.id === f.id);
    for (const it of items) if (it.mesh.userData.feature === f.id && (!own || it.P.id === f.id)) {
      const pos = it.mesh.geometry.attributes.position, st = Math.max(1, Math.floor(pos.count / 160));
      for (let i = 0; i < pos.count; i += st) pts.push({ it, v: new THREE.Vector3().fromBufferAttribute(pos, i) });
    }
    return pts;
  });

  // a few thousand of the model's own vertices, to fit the camera to what is drawn
  const fitPts = [];
  for (const it of items) {
    const pos = it.mesh.geometry.attributes.position, st = Math.max(1, Math.floor(pos.count / 90));
    for (let i = 0; i < pos.count; i += st) fitPts.push({ it, v: new THREE.Vector3().fromBufferAttribute(pos, i), w: new THREE.Vector3() });
  }
  const shadow = contactShadow(); scene.add(shadow);
  const camera = new THREE.PerspectiveCamera(20, 1, 1, 10000); camera.up.set(0, 0, 1);
  const dir = viewDir(m.view?.azimuth ?? -34, m.view?.elevation ?? 18);
  let W = 1, H = 1, narrow = false, progress = 0, cTop = 0, cBot = 0, navB = 0, footT = 0, legendT = 0;
  const box = new THREE.Box3(), tmp = new THREE.Vector3(), bb = new THREE.Box3();

  const resize = () => {
    const r = canvas.getBoundingClientRect();
    W = Math.max(1, r.width); H = Math.max(1, r.height); narrow = innerWidth < 720;
    renderer.setSize(W, H, false);
    lead.setAttribute("viewBox", `0 0 ${W} ${H}`);
    copy.style.setProperty("--fy", "0px");
    const c = copy.getBoundingClientRect(), fo = foot.getBoundingClientRect();
    cTop = c.top - r.top; cBot = c.bottom - r.top; footT = fo.top - r.top; navB = 76;
    if (narrow) { ol.style.setProperty("--lb", `${(r.bottom - fo.top + 8).toFixed(0)}px`); legendT = ol.getBoundingClientRect().top - r.top; }
  };

  const draw = (p) => {
    progress = p;
    const fade = easeInOut(span(p, 0.02, 0.18)), a = easeInOut(span(p, 0.12, 0.55)), b = easeInOut(span(p, 0.5, 0.88));
    copy.style.opacity = (1 - fade).toFixed(3);
    copy.style.setProperty("--fy", `${(-40 * fade).toFixed(1)}px`);
    copy.style.visibility = fade > 0.99 ? "hidden" : "";
    box.makeEmpty();
    for (const P of parts.values()) P.group.position.copy(P.ex).multiplyScalar(a);
    for (const it of items) {
      it.mesh.position.copy(it.lift).multiplyScalar(b);
      it.mesh.material = it.cut && b > 0.03 ? ghost : it.mesh.userData.base;
    }
    ghost.opacity = 0.32 * clamp(b * 4);
    root.updateMatrixWorld(true);
    for (const P of parts.values()) { bb.setFromObject(P.group); box.union(bb); }
    const world = fitPts.map((q) => (it => q.w.copy(q.v).applyMatrix4(it.mesh.matrixWorld))(q.it));
    // the model's rectangle: beside the copy at first (a phone shows the copy alone), then the stage left of the labels
    let r0, r1;
    if (narrow) {
      const bottom = legendT - 12;
      r0 = { cx: W / 2, cy: (cBot + bottom) / 2 + 40, w: W * 0.9, h: Math.max(40, bottom - cBot) };
      r1 = { cx: W / 2, cy: (navB + bottom) / 2, w: W * 0.92, h: Math.max(60, bottom - navB) };
    } else {
      r0 = { cx: W * 0.72, cy: (navB + footT) / 2 + 10, w: W * 0.5, h: footT - navB - 20 };
      r1 = { cx: W * 0.36, cy: (navB + footT) / 2, w: W * 0.6, h: footT - navB - 10 };
    }
    const r = { cx: r0.cx + (r1.cx - r0.cx) * fade, cy: r0.cy + (r1.cy - r0.cy) * fade, w: r0.w + (r1.w - r0.w) * fade, h: r0.h + (r1.h - r0.h) * fade };
    fitPoints(camera, world, dir, W, H, r, 0.94);
    // the contact shadow sits on the floor under the model, as wide as the model, fading as it comes apart
    const sz = box.getSize(tmp);
    shadow.scale.set(Math.max(sz.x, sz.y) * 1.7, Math.max(sz.x, sz.y) * 1.7, 1);
    shadow.position.set((box.min.x + box.max.x) / 2, (box.min.y + box.max.y) / 2, box.min.z - 0.5);
    shadow.material.opacity = (k.light ? 0.55 : 0.9) * (1 - 0.6 * a);
    canvas.style.opacity = narrow ? String(0.0 + fade) : "";
    renderer.render(scene, camera);
    bar.style.transform = `scaleX(${p.toFixed(4)})`;
    place(fade, b);
  };

  const place = (fade, b) => {
    const pts = anchors.map((list) => {
      let best = null;
      for (const { it, v } of list) {
        tmp.copy(v).applyMatrix4(it.mesh.matrixWorld).project(camera);
        const x = (tmp.x + 1) / 2 * W, y = (1 - tmp.y) / 2 * H;
        if (!best || x > best.x) best = { x, y };
      }
      return best || { x: W / 2, y: H / 2 };
    });
    let svg = "";
    if (narrow) {
      ol.style.opacity = fade.toFixed(3);
      const o = clamp((b - 0.2) * 3);
      if (o > 0) pts.forEach((pt, i) => { svg += `<g opacity="${o.toFixed(3)}"><circle cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="8"/><text x="${pt.x.toFixed(1)}" y="${pt.y.toFixed(1)}">${i + 1}</text></g>`; });
      lead.innerHTML = svg;
      return;
    }
    ol.style.opacity = fade.toFixed(3);
    lead.style.opacity = fade.toFixed(3);
    let maxX = -1e9;                                   // right of the whole model on screen, not only the labelled parts
    for (let i = 0; i < 8; i++) {
      tmp.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).project(camera);
      maxX = Math.max(maxX, (tmp.x + 1) / 2 * W);
    }
    const col = Math.min(W - 330, Math.max(maxX, ...pts.map((q) => q.x)) + 32);
    const ord = pts.map((q, i) => ({ i, y: q.y })).sort((u, v) => u.y - v.y), gap = 27;
    for (let j = 1; j < ord.length; j++) ord[j].y = Math.max(ord[j].y, ord[j - 1].y + gap);
    const over = ord.length ? ord[ord.length - 1].y - (footT - 20) : 0;
    if (over > 0) for (const o of ord) o.y -= over;
    for (let j = 0; j < ord.length; j++) if (ord[j].y < navB + 10) ord[j].y = navB + 10 + j * gap;
    for (const o of ord) {
      const pt = pts[o.i], li = lis[o.i];
      li.style.setProperty("--x", `${col.toFixed(1)}px`); li.style.setProperty("--y", `${o.y.toFixed(1)}px`);
      const ex = col - 12, mid = Math.max(pt.x + 12, ex - 26);
      svg += `<path d="M${pt.x.toFixed(1)} ${pt.y.toFixed(1)} H${mid.toFixed(1)} L${ex.toFixed(1)} ${o.y.toFixed(1)}"/><circle class="dot" cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="2.2"/>`;
    }
    lead.innerHTML = svg;
  };

  const retheme = () => {
    k = inks();
    for (const P of parts.values()) for (const mesh of P.meshes) mesh.userData.base.color.set(inkFor(P.info.material, k));
    edgeMat.color.set(k.edge); ghost.color.set(k.cut);
    draw(progress);
  };
  resize();
  const sc = scrub($("#hx-track"), draw, { mode: "pin", smooth: reduced ? 1000 : 9 });
  addEventListener("resize", () => { resize(); draw(progress); });
  onTheme(retheme);
  view.classList.add("ready");
  sc && sc.redraw();
  return { mats };
}
