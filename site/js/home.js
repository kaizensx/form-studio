// Form Studio website, home page. Plain modules, no build step, no third-party requests.
// The hero and the drawing read only site/assets/showcase (its README is the data contract).
import "./nav.js";
import { scrub, reveals, countUp, easeInOut, span, clamp, reduced } from "./motion.js";
import { loadGLB } from "./data.js";

const $ = (s) => document.querySelector(s);
const SHOW = "assets/showcase/";
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const onTheme = (fn) => {
  new MutationObserver(fn).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", fn);
};
const manifest = fetch(SHOW + "hero.json").then((r) => r.json());

reveals();

// =====================================================================================================
// The hero: the showcase assembly as a feature stack. Scrolling through the track takes it apart: first the
// parts along their explode vectors, then each part's features along their lifts. Cut features are the material
// they removed, drawn as a translucent ghost that rises out of the part. Labels follow the meshes on screen.
// =====================================================================================================
function labelList(m, ol) {
  ol.innerHTML = m.features.map((f) => {
    const vals = (f.values || []).map((v) => `${v.label} ${v.value}${v.unit ? " " + v.unit : ""}`).join(", ");
    return `<li class="${f.kind === "cut" ? "cut" : "add"}" data-node="${esc(f.node)}" title="${esc(vals)}">` +
      `<span class="n">${String(f.n).padStart(2, "0")}</span><b>${esc(f.label)}</b>` +
      (f.text ? `<span class="v">${esc(f.text)}</span>` : "") + `</li>`;
  }).join("");
  return [...ol.children];
}

async function initHero() {
  const view = $("#hx-view"), canvas = $("#hx-c"), ol = $("#hx-labels"), lead = $("#hx-lead"), meta = $("#hx-meta"), bar = $("#hx-bar");
  if (!view) return;
  const m = await manifest;
  const lis = labelList(m, ol);
  const nParts = m.parts.length, nFeat = m.features.length;
  meta.innerHTML = `${esc(m.name)} · rev ${esc(m.rev)} · ${nParts} part${nParts === 1 ? "" : "s"} · ${nFeat} features` +
    (m.provisional ? ` · <span class="prov">stand-in, not the showcase export</span>` : "");

  let THREE, renderer;
  try {
    THREE = await import("three");
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  } catch { view.classList.add("flat"); return; }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const nodes = await loadGLB(SHOW + m.glb);
  const scene = new THREE.Scene();
  const hemi = new THREE.HemisphereLight(0xffffff, 0x3a3f44, 2.2); hemi.position.set(0, 0, 1); scene.add(hemi);
  scene.add(new THREE.AmbientLight(0xffffff, 0.5));
  const key = new THREE.DirectionalLight(0xfff6ec, 3.4); key.position.set(-160, -240, 300); scene.add(key);
  const rim = new THREE.DirectionalLight(0xdfe8ff, 1.4); rim.position.set(260, 160, 60); scene.add(rim);

  const part = Object.fromEntries(m.parts.map((p) => [p.id, p]));
  const V = (a) => new THREE.Vector3(...(a || [0, 0, 0]));
  const mats = { add: new THREE.MeshStandardMaterial({ roughness: 0.58, metalness: 0.08, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }),
    cut: new THREE.MeshStandardMaterial({ roughness: 0.4, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide }) };
  const edgeMat = { add: new THREE.LineBasicMaterial({ transparent: true, opacity: 0.55 }), cut: new THREE.LineBasicMaterial({ transparent: true, opacity: 0 }) };

  const feats = m.features.map((f, i) => {
    const node = nodes.find((n) => n.name === f.node);
    const g = new THREE.Group();
    if (node) {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(node.pos, 3));
      if (node.index) geo.setIndex(new THREE.BufferAttribute(node.index, 1));
      geo.computeVertexNormals();
      const mesh = new THREE.Mesh(geo, mats[f.kind] || mats.add);
      mesh.renderOrder = f.kind === "cut" ? 2 : 0;
      g.add(mesh, new THREE.LineSegments(new THREE.EdgesGeometry(geo, 28), edgeMat[f.kind] || edgeMat.add));
    }
    scene.add(g);
    // a few hundred of its vertices, to anchor the label on the feature's right-hand silhouette
    const P = node ? node.pos : new Float32Array(3), step = Math.max(1, Math.floor(P.length / 3 / 300)), sample = [];
    for (let k = 0; k < P.length / 3; k += step) sample.push(new THREE.Vector3(P[k * 3], P[k * 3 + 1], P[k * 3 + 2]));
    return { f, g, li: lis[i], ex: V(part[f.part] && part[f.part].explode), lift: V(f.lift), sample, box: new THREE.Box3().setFromPoints(sample) };
  });

  const theme = () => {
    const light = css("color-scheme") === "light" || document.documentElement.dataset.theme === "light" ||
      (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: light)").matches);
    mats.add.color.set(light ? 0xe2e1dd : 0xc9cbcc);
    edgeMat.add.color.set(light ? 0x2a2a2a : 0x0b0b0c);
    const datum = new THREE.Color(css("--datum") || "#3ee6ff");
    mats.cut.color.copy(datum); edgeMat.cut.color.copy(datum);
    hemi.groundColor.set(light ? 0x8c8a86 : 0x2a2e32);
  };
  theme();

  const az = THREE.MathUtils.degToRad((m.view && m.view.azimuth) ?? -38), el = THREE.MathUtils.degToRad((m.view && m.view.elevation) ?? 24);
  const up = V(m.up || [0, 0, 1]);
  const dir = new THREE.Vector3(Math.cos(el) * Math.sin(az), -Math.cos(el) * Math.cos(az), Math.sin(el)).normalize();
  const camera = new THREE.PerspectiveCamera(20, 1, 1, 10000); camera.up.copy(up);
  const fwd = dir.clone().negate(), right = new THREE.Vector3().crossVectors(fwd, up).normalize(), camUp = new THREE.Vector3().crossVectors(right, fwd);
  const tmp = new THREE.Vector3(), box = new THREE.Box3(), moved = new THREE.Box3(), corner = new THREE.Vector3();
  let W = 1, H = 1, narrow = false, progress = 0, top0 = 0, top1 = 0, bottom = 0;
  const copy = $(".hx-copy"), foot = $(".hx-foot");

  const resize = () => {
    const r = canvas.getBoundingClientRect();
    W = Math.max(1, r.width); H = Math.max(1, r.height); narrow = innerWidth < 720;
    renderer.setSize(W, H, false);
    lead.setAttribute("viewBox", `0 0 ${W} ${H}`);
    // on a wide screen the model has the whole stage: below the copy at first, then (the copy gone) below the bar
    const v = r.top, c = copy.getBoundingClientRect(), fo = foot.getBoundingClientRect();
    copy.style.transform = ""; 
    top0 = c.bottom - v + (narrow ? 12 : 24); top1 = c.top - v;
    if (narrow) { ol.style.setProperty("--lb", `${(r.bottom - fo.top + 8).toFixed(0)}px`); bottom = ol.getBoundingClientRect().top - v - 16; }
    else { ol.style.removeProperty("--lb"); bottom = fo.top - v - 8; }
  };

  const draw = (p) => {
    progress = p;
    const a = easeInOut(span(p, 0.06, 0.5)), b = easeInOut(span(p, 0.42, 0.86));
    box.makeEmpty();
    for (const it of feats) {
      it.g.position.copy(it.ex).multiplyScalar(a).addScaledVector(it.lift, b);
      if (it.f.kind !== "cut" || b > 0.02) { moved.copy(it.box).translate(it.g.position); box.union(moved); }
    }
    mats.cut.opacity = 0.32 * clamp(b * 4); edgeMat.cut.opacity = 0.9 * clamp(b * 4);
    // fit the box into a rectangle of the stage: the left part on a wide screen (labels to its right), and once
    // the copy has gone, the full height
    const fade = easeInOut(span(p, 0.02, 0.2));
    copy.style.opacity = (1 - fade).toFixed(3); copy.style.transform = `translateY(${(-36 * fade).toFixed(1)}px)`; copy.style.visibility = fade > 0.99 ? "hidden" : "";
    const ry0 = top0 + (top1 - top0) * fade, rh = Math.max(40, bottom - ry0);
    const rw = narrow ? W * 0.92 : W * 0.56, rcx = narrow ? W / 2 : W * 0.36, rcy = ry0 + rh / 2;
    const centre = box.getCenter(new THREE.Vector3());
    let hx = 0, hy = 0, depth = 0;
    for (let i = 0; i < 8; i++) {
      corner.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(centre);
      hx = Math.max(hx, Math.abs(corner.dot(right))); hy = Math.max(hy, Math.abs(corner.dot(camUp))); depth = Math.max(depth, Math.abs(corner.dot(fwd)));
    }
    const t = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)), fill = 0.9;
    // half the frame's height in world units at distance d is d * t; the rectangle is rh / H of it
    const dist = Math.max(hy / (t * fill * rh / H), hx / (t * fill * (rw / H))) + depth;
    camera.aspect = W / H;
    camera.position.copy(centre).addScaledVector(dir, dist);
    camera.lookAt(centre);
    camera.near = Math.max(1, dist - depth * 4); camera.far = dist + depth * 4;
    camera.setViewOffset(W, H, W / 2 - rcx, H / 2 - rcy, W, H);
    camera.updateProjectionMatrix();
    renderer.render(scene, camera);
    bar.style.transform = `scaleX(${p.toFixed(4)})`;
    place(b);
  };

  // labels: each anchored at its feature's rightmost visible point; a column to the right on a wide screen, numbered
  // points on the model (and the list beneath it) on a phone
  const place = (b) => {
    const pts = feats.map((it) => {
      let best = null;
      for (const s of it.sample) {
        tmp.copy(s).add(it.g.position).project(camera);
        const x = (tmp.x + 1) / 2 * W, y = (1 - tmp.y) / 2 * H;
        if (!best || x > best.x) best = { x, y };
      }
      return best || { x: W / 2, y: H / 2 };
    });
    let svg = "";
    if (narrow) {
      const o = clamp((b - 0.25) * 3);
      if (o > 0) pts.forEach((pt, i) => { svg += `<g opacity="${o.toFixed(3)}"><circle cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="8"/><text x="${pt.x.toFixed(1)}" y="${pt.y.toFixed(1)}">${feats[i].f.n}</text></g>`; });
      lead.innerHTML = svg;
      return;
    }
    const col = Math.min(W - 340, Math.max(...pts.map((q) => q.x)) + 56);
    const order = pts.map((q, i) => ({ i, y: q.y })).sort((u, v) => u.y - v.y), gap = 28;
    for (let k = 1; k < order.length; k++) order[k].y = Math.max(order[k].y, order[k - 1].y + gap);
    const over = order.length ? order[order.length - 1].y - (H - 24) : 0;
    if (over > 0) for (const o of order) o.y -= over;
    for (let k = 0; k < order.length; k++) if (order[k].y < 24) order[k].y = 24 + k * gap;
    for (const o of order) {
      const it = feats[o.i], pt = pts[o.i];
      it.li.style.setProperty("--x", `${col.toFixed(1)}px`); it.li.style.setProperty("--y", `${o.y.toFixed(1)}px`);
      const dim = it.f.kind === "cut" && b < 0.05;
      it.li.style.opacity = dim ? "0.55" : "1";
      const ex = col - 12, mid = Math.max(pt.x + 12, ex - 26);
      svg += `<path d="M${pt.x.toFixed(1)} ${pt.y.toFixed(1)} H${mid.toFixed(1)} L${ex.toFixed(1)} ${o.y.toFixed(1)}"${dim ? ' opacity=".5"' : ""}/><circle class="dot" cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="2.2"/>`;
    }
    lead.innerHTML = svg;
  };

  resize();
  const sc = scrub($("#hx-track"), draw, { mode: "pin", smooth: reduced ? 1000 : 9 });
  addEventListener("resize", () => { resize(); draw(progress); });
  onTheme(() => { theme(); draw(progress); });
  view.classList.add("ready");
  sc && sc.redraw();
}
initHero().catch((e) => { console.error(e); $("#hx-view")?.classList.add("flat"); });

// =====================================================================================================
// The drawing: the engine's sheet, inked by the stylesheet. The title block is filled from drawing.json and
// the engine's own sheet scene (views in first- or third-angle arrangement, a section with its own label).
// =====================================================================================================
async function initDrawing() {
  const host = $("#dw-svg");
  if (!host) return;
  const d = await fetch(SHOW + "drawing.json").then((r) => r.json());
  const svgText = await fetch(SHOW + (d.svg || "drawing.svg")).then((r) => r.text());
  host.innerHTML = svgText;
  const svg = host.querySelector("svg");
  svg.removeAttribute("width"); svg.removeAttribute("height");
  // outlines draw in view by view
  [...svg.querySelectorAll('g[data-role="view"], g[data-role="section"], g[data-role="detail"]')].forEach((g, i) =>
    g.querySelectorAll(".ly-visible, .ly-section").forEach((el) => el.style.setProperty("--o", String(i * 160))));
  const [Wmm, Hmm] = d.size_mm;
  host.style.maxWidth = `min(100%, calc(70vh * ${(Wmm / Hmm).toFixed(3)}))`;
  const k = () => svg.style.setProperty("--k", (svg.getBoundingClientRect().width / Wmm).toFixed(4));
  k(); addEventListener("resize", k);
  const sc = Array.isArray(d.scale) ? d.scale.join(":") : d.scale || "1:1";
  $("#dw-part").textContent = d.part || "";
  $("#dw-rev").textContent = d.rev ?? "";
  $("#dw-scale").textContent = sc;
  $("#dw-proj").textContent = d.projection === "third" ? "Third angle" : "First angle";
  $("#dw-sheetname").textContent = d.sheet || "";
  $("#dw-dims").textContent = d.dimensions ?? "";
  if (d.provisional) $("#dw-cap").insertAdjacentHTML("beforeend", ' <span class="prov">This sheet is a stand-in until the showcase export lands.</span>');
}
initDrawing().catch(console.error);

// =====================================================================================================
// The proof sheet: one real run in three moments. It plays once when it arrives; a click takes over.
// =====================================================================================================
{
  const win = $("#proof-win");
  if (win) {
    const tabs = [...win.querySelectorAll(".pf-tabs button")], rev = $("#pf-rev"), order = tabs.map((b) => b.dataset.at);
    let timer = 0;
    const show = (k) => {
      win.dataset.at = k;
      tabs.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.at === k)));
      if (rev) rev.textContent = k;
    };
    const stop = () => { clearTimeout(timer); win.classList.remove("pf-play"); };
    tabs.forEach((b) => b.addEventListener("click", () => { stop(); show(b.dataset.at); }));
    if (!reduced) {
      const dwell = 3400;
      win.style.setProperty("--dwell", `${dwell}ms`);
      show(order[0]);
      const io = new IntersectionObserver(([e]) => {
        if (!e.isIntersecting) return; io.disconnect();
        win.classList.add("pf-play");
        const step = (i) => { show(order[i]); timer = setTimeout(i < order.length - 1 ? () => step(i + 1) : stop, dwell); };
        step(0);
      }, { threshold: 0.55 });
      io.observe(win);
    }
  }
}

// docs/MCP.md: N tools (site/tools/check_site.py keeps the number in step)
countUp($("#why-tools"), +$("#why-tools").dataset.count);
countUp($("#why-skills"), +$("#why-skills").dataset.count);   // plugins/form/skills: one folder per skill

// ---------- downloads: point the hero button at the visitor's system ----------
{
  const ua = navigator.userAgent, plat = (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || "";
  const os = /Win/i.test(plat + ua) ? "win" : /Linux|X11/i.test(plat) && !/Android/i.test(ua) ? "linux" : /Mac/i.test(plat + ua) && !/iPhone|iPad/i.test(ua) ? "mac" : "";
  (async () => {
    let key = os;
    if (os === "mac") {
      key = "mac-arm";
      try { const h = await navigator.userAgentData?.getHighEntropyValues?.(["architecture"]); if (h && h.architecture === "x86") key = "mac-intel"; } catch { /* Safari: Apple Silicon is the default */ }
    }
    const card = key && document.querySelector(`#dl a[data-os="${key}"]`);
    if (!card) return;
    card.classList.add("yours");
    const cta = $("#cta-dl");
    cta.href = card.href;
    cta.querySelector("span").textContent = { "mac-arm": "Download for macOS", "mac-intel": "Download for macOS (Intel)", win: "Download for Windows", linux: "Download for Linux" }[key];
  })();
}

// ---------- mesh to CAD, when it comes near ----------
{
  const el = $("#recon");
  if (el) {
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); import("./recon.js").then((m) => m.initRecon()).catch(console.error); } }, { rootMargin: "120% 0px" });
    io.observe(el);
  }
}
