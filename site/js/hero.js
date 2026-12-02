// The hero: the showcase assembly as a feature stack. Scrolling through the track fades the copy, takes the parts
// apart along the engine's explode vectors, then spreads each part's features (the faces each one made) along the
// part's own direction: structure in the part's ink, cuts and finishes as a translucent ghost. Labels carry the
// parameter values the exporter read from the revision.
import * as THREE from "three";
import { scrub, easeInOut, span, clamp, reduced } from "./motion.js?v=f10c8131";
import { loadDesign, buildParts, inks, inkFor, lights, viewDir, fit, makeRenderer, onTheme, esc } from "./showcase.js?v=f10c8131";

const $ = (s) => document.querySelector(s);

export async function initHero(slug = "planetary-gearbox") {
  const view = $("#hx-view"), canvas = $("#hx-c"), ol = $("#hx-labels"), lead = $("#hx-lead"), meta = $("#hx-meta"), bar = $("#hx-bar");
  const copy = $(".hx-copy"), foot = $(".hx-foot");
  const { m, nodes } = await loadDesign(slug);
  const labelled = m.features.filter((f) => f.labelled);
  ol.innerHTML = labelled.map((f, i) => `<li><span class="n">${String(i + 1).padStart(2, "0")}</span><b>${esc(f.label)}</b>` +
    (f.text ? `<span class="v">${esc(f.text)}</span>` : "") + `</li>`).join("");
  const lis = [...ol.children];
  { const btn = $("#hx-list"); $("#hx-list-n").textContent = String(lis.length).padStart(2, "0");
    btn.addEventListener("click", () => { const open = btn.getAttribute("aria-expanded") !== "true"; btn.setAttribute("aria-expanded", String(open)); view.classList.toggle("list-open", open); }); }
  meta.innerHTML = `${esc(m.name)} · rev ${m.rev} · ${m.parts.length} parts · ${m.features.length} features · built in ${m.build_s} s` +
    (m.provisional ? ` · <span class="prov">showcase design, still being written</span>` : "");

  let renderer;
  try { renderer = makeRenderer(canvas); } catch { view.classList.add("flat"); return; }
  const scene = new THREE.Scene();
  lights(scene, renderer);
  let k = inks();
  const { parts, edgeMat, mats } = buildParts(m, nodes, k);
  // a design that comes apart along X is stood on end, so its stack reads upwards beside the labels (a view turn only)
  // turn: a slow, small yaw about the vertical while the page rests at the top (the model stays upright)
  const turn = new THREE.Group(), pivot = new THREE.Group(); scene.add(turn); turn.add(pivot);
  const root = new THREE.Group(); pivot.add(root);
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
  { // the idle turn is about the model's own vertical through the middle of its parts
    const mid = new THREE.Box3().setFromObject(root).getCenter(new THREE.Vector3()); mid.z = 0;
    turn.position.copy(mid); pivot.position.copy(mid).negate();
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

  const camera = new THREE.PerspectiveCamera(20, 1, 1, 10000); camera.up.set(0, 0, 1);
  const dir = viewDir(m.view?.azimuth ?? -34, m.view?.elevation ?? 18);
  let W = 1, H = 1, narrow = false, progress = 0, cTop = 0, cBot = 0, navB = 0, footT = 0, legendT = 0;
  const box = new THREE.Box3(), tmp = new THREE.Vector3(), bb = new THREE.Box3(), sbox = { x0: 0, y0: 0, x1: 0, y1: 0 };
  // a few thousand of the model's own vertices: what the camera centres on screen
  const samples = [];
  for (const it of items) {
    const pos = it.mesh.geometry.attributes.position, st = Math.max(1, Math.floor(pos.count / 70));
    for (let i = 0; i < pos.count; i += st) samples.push({ ms: it.mesh, v: new THREE.Vector3().fromBufferAttribute(pos, i) });
  }

  const resize = () => {
    const r = canvas.getBoundingClientRect();
    W = Math.max(1, r.width); H = Math.max(1, r.height); narrow = innerWidth < 900;      // a tablet too: no room for labels beside the model
    renderer.setSize(W, H, false);
    lead.setAttribute("viewBox", `0 0 ${W} ${H}`);
    copy.style.setProperty("--fy", "0px");
    const c = copy.getBoundingClientRect(), fo = foot.getBoundingClientRect();
    cTop = c.top - r.top; cBot = c.bottom - r.top; footT = fo.top - r.top; navB = 76;
    if (narrow) {
      // the list of features is a sheet over the stage on a phone, opened by its button above the caption
      ol.style.setProperty("--lb", `${(r.bottom - fo.top + 8).toFixed(0)}px`);
      legendT = $("#hx-list").getBoundingClientRect().top - r.top;
    }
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
    // the model's rectangle: beside the copy at first (a phone shows the copy alone), then the stage left of the labels
    let r0, r1;
    if (narrow) {
      const bottom = legendT - 12;
      r0 = { cx: W / 2, cy: (cBot + bottom) / 2 + 40, w: W * 0.9, h: Math.max(40, bottom - cBot) };
      const half = Math.min(H / 2 - navB, bottom - H / 2);              // centred in the viewport, clear of bar and button
      r1 = { cx: W / 2, cy: H / 2, w: W * 0.92, h: Math.max(60, 2 * half) };
    } else {
      r0 = { cx: W * 0.71, cy: (navB + footT) / 2, w: W * 0.46, h: footT - navB - 10 };
      r1 = { cx: W / 2, cy: H / 2, w: W * 0.46, h: footT - navB - 10 };      // the middle of the viewport
    }
    const r = { cx: r0.cx + (r1.cx - r0.cx) * fade, cy: r0.cy + (r1.cy - r0.cy) * fade, w: r0.w + (r1.w - r0.w) * fade, h: r0.h + (r1.h - r0.h) * fade };
    // framed by the box of the parts as they stand (without the idle turn), so the size does not breathe with it
    const yaw = turn.rotation.z; turn.rotation.z = 0; turn.updateMatrixWorld(true);
    box.makeEmpty(); for (const P of parts.values()) { bb.setFromObject(P.group); box.union(bb); }
    turn.rotation.z = yaw; turn.updateMatrixWorld(true);
    fit(camera, box, dir, W, H, r, 0.9);
    camera.updateMatrixWorld();          // project() reads the world matrix, which render() alone refreshes
    // centre what is drawn, not the box: project the model's own vertices and move the view by what is left over
    sbox.x0 = sbox.y0 = 1e9; sbox.x1 = sbox.y1 = -1e9;
    for (const q of samples) {
      tmp.copy(q.v).applyMatrix4(q.ms.matrixWorld).project(camera);
      const x = (tmp.x + 1) / 2 * W, y = (1 - tmp.y) / 2 * H;
      if (x < sbox.x0) sbox.x0 = x; if (x > sbox.x1) sbox.x1 = x; if (y < sbox.y0) sbox.y0 = y; if (y > sbox.y1) sbox.y1 = y;
    }
    const dx = (sbox.x0 + sbox.x1) / 2 - r.cx, dy = (sbox.y0 + sbox.y1) / 2 - r.cy;
    const vo = camera.view;
    camera.setViewOffset(W, H, vo.offsetX + dx, vo.offsetY + dy, W, H); camera.updateProjectionMatrix();
    sbox.x0 -= dx; sbox.x1 -= dx; sbox.y0 -= dy; sbox.y1 -= dy;
    view.dataset.bbox = [sbox.x0, sbox.y0, sbox.x1, sbox.y1].map((v) => v.toFixed(1)).join(",");   // the model on screen, for checks
    // the key light (home.css .hx-key): its pool under the part's foot and its cone down to the part's top, both moved
    // and scaled by a transform, so following the part repaints nothing
    view.style.setProperty("--kx", `${((sbox.x0 + sbox.x1) / 2).toFixed(1)}px`);
    view.style.setProperty("--ky", `${sbox.y1.toFixed(1)}px`);
    view.style.setProperty("--kw", ((sbox.x1 - sbox.x0) / 600).toFixed(3));
    view.style.setProperty("--kt", Math.max(0.05, sbox.y0 / 1000).toFixed(3));
    canvas.style.opacity = narrow ? String(0.0 + fade) : "";
    renderer.render(scene, camera);
    bar.style.transform = `scaleX(${p.toFixed(4)})`;
    place(fade, b);
  };

  let leftPts = [];
  const place = (fade, b) => {
    leftPts = [];
    const pts = anchors.map((list, i) => {
      let best = null, left = null;
      for (const { it, v } of list) {
        tmp.copy(v).applyMatrix4(it.mesh.matrixWorld).project(camera);
        const x = (tmp.x + 1) / 2 * W, y = (1 - tmp.y) / 2 * H;
        if (!best || x > best.x) best = { x, y };
        if (!left || x < left.x) left = { x, y };
      }
      leftPts[i] = left || { x: W / 2, y: H / 2 };
      return best || { x: W / 2, y: H / 2 };
    });
    let svg = "";
    // before the labels fade in they are not laid out at all (nothing waits off screen, or at opacity 0)
    ol.style.display = fade < 0.05 ? "none" : "";
    if (narrow) {
      ol.style.opacity = fade.toFixed(3);
      const lb = $("#hx-list"); lb.style.opacity = fade.toFixed(3); lb.style.visibility = fade < 0.05 ? "hidden" : "";
      const o = clamp((b - 0.2) * 3);
      if (o > 0) pts.forEach((pt, i) => { svg += `<g opacity="${o.toFixed(3)}"><circle cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="8"/><text x="${pt.x.toFixed(1)}" y="${pt.y.toFixed(1)}">${i + 1}</text></g>`; });
      lead.innerHTML = svg;
      return;
    }
    ol.style.opacity = fade.toFixed(3);
    lead.style.opacity = fade.toFixed(3);
    // the labels: in a column right of the model when it fits, otherwise half on each side; the model never moves for them
    const LW = 330, roomR = W - sbox.x1 - 32, roomL = sbox.x0 - 32;
    const both = roomR < LW && roomL > 180;
    const colR = Math.min(W - 24 - LW * (both ? 0.5 : 1), sbox.x1 + 32), colL = sbox.x0 - 32;
    const gap = 27;
    const side = pts.map((q, i) => (both && i % 2 === 1 ? "L" : "R"));
    for (const S of ["R", "L"]) {
      const ord = pts.map((q, i) => ({ i, y: q.y })).filter((o) => side[o.i] === S).sort((u, v) => u.y - v.y);
      for (let j = 1; j < ord.length; j++) ord[j].y = Math.max(ord[j].y, ord[j - 1].y + gap);
      const over = ord.length ? ord[ord.length - 1].y - (footT - 20) : 0;
      if (over > 0) for (const o of ord) o.y -= over;
      for (let j = 0; j < ord.length; j++) if (ord[j].y < navB + 10) ord[j].y = navB + 10 + j * gap;
      for (const o of ord) {
        const li = lis[o.i];
        // the leader starts where the feature is on screen; on the left side, at its leftmost point
        const pt = S === "R" ? pts[o.i] : leftPts[o.i];
        li.classList.toggle("left", S === "L");
        const col = S === "R" ? colR : colL;
        li.style.setProperty("--x", `${col.toFixed(1)}px`); li.style.setProperty("--y", `${o.y.toFixed(1)}px`);
        // a label never runs past the edge of the screen: where its line does not fit, it wraps inside the room left
        const room = Math.max(150, S === "R" ? W - 16 - col : col - 16);
        li.style.maxWidth = `${room.toFixed(0)}px`;
        li.style.whiteSpace = li.scrollWidth > room + 1 || li.style.whiteSpace === "normal" && li.offsetHeight > 22 ? "normal" : "";
        li.style.flexWrap = li.style.whiteSpace ? "wrap" : "";
        const ex = S === "R" ? col - 12 : col + 12, mid = S === "R" ? Math.max(pt.x + 12, ex - 26) : Math.min(pt.x - 12, ex + 26);
        svg += `<path d="M${pt.x.toFixed(1)} ${pt.y.toFixed(1)} H${mid.toFixed(1)} L${ex.toFixed(1)} ${o.y.toFixed(1)}"/><circle class="dot" cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="2.2"/>`;
      }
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
  if (!reduced) {
    let t0 = performance.now(), on = true, raf = 0, drawn = 0;
    const go = () => { if (!raf) raf = requestAnimationFrame(idle); };
    new IntersectionObserver(([e]) => { on = e.isIntersecting; if (on) go(); }).observe(view);
    function idle(now) {
      raf = 0;
      if (!on) return;
      // ±7° over about fifteen seconds; it fades out as soon as the page scrolls into the take-apart. Under a tenth
      // of a degree a frame: 30 frames a second look the same as 60, at half the work
      const w = 1 - clamp(progress / 0.06);
      if (w > 0 && now - drawn >= 32) {
        drawn = now;
        turn.rotation.z = THREE.MathUtils.degToRad(7) * Math.sin((now - t0) / 2400) * w;
        draw(progress);
      }
      go();
    }
    go();
  }
  addEventListener("resize", () => { resize(); draw(progress); });
  onTheme(retheme);
  view.classList.add("ready");
  sc && sc.redraw();
  return { mats };
}
