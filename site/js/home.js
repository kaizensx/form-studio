// Form Studio website, home page. Plain modules, no build step, no third-party requests.
// The 3D views read site/assets/showcase (its README is the data contract) and site/assets/data.
import "./nav.js";
import { reveals, countUp } from "./motion.js";

const $ = (s) => document.querySelector(s);
const SHOW = "assets/showcase/";
// the hero is the design index.json gives the `hero` role (site/tools/showcase_index.py)
const index = fetch(SHOW + "index.json").then((r) => r.json());
const heroSlug = index.then((i) => (i.designs.find((d) => (d.roles || []).includes("hero")) || i.designs[0]).slug);
const near = (el, fn, margin = "100% 0px") => {
  if (!el) return;
  const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); fn(); } }, { rootMargin: margin });
  io.observe(el);
};

// headings arrive a word at a time (the text stays in the DOM as it is; only spans are added around words)
document.querySelectorAll(".h-head h2").forEach((h) => {
  let i = 0;
  const wrap = (node) => {
    for (const n of [...node.childNodes]) {
      if (n.nodeType === 3) {
        const frag = document.createDocumentFragment();
        n.textContent.split(/(\s+)/).forEach((part) => {
          if (!part) return;
          if (/^\s+$/.test(part)) { frag.append(part); return; }
          const w = document.createElement("span"); w.className = "w";
          const inner = document.createElement("span"); inner.textContent = part; inner.style.setProperty("--i", i++);
          w.append(inner); frag.append(w);
        });
        n.replaceWith(frag);
      } else if (n.nodeType === 1) wrap(n);
    }
  };
  wrap(h);
});
document.querySelectorAll(".h-eye").forEach((e) => e.classList.add("rv"));
reveals();

// the hero's drafting grid lights up around the pointer, and drifts a little as the page scrolls
{
  const grid = $("#hx-grid"), stage = $(".hx-stage");
  if (grid && stage) {
    const fine = matchMedia("(hover: hover) and (pointer: fine)").matches;
    if (fine) {
      stage.addEventListener("pointermove", (e) => {
        const r = grid.getBoundingClientRect();
        grid.style.setProperty("--mx", `${e.clientX - r.left}px`); grid.style.setProperty("--my", `${e.clientY - r.top}px`);
        grid.style.setProperty("--glow", "1");
      });
      stage.addEventListener("pointerleave", () => grid.style.setProperty("--glow", "0"));
    }
    let q = false;
    addEventListener("scroll", () => { if (q) return; q = true; requestAnimationFrame(() => { q = false; grid.style.setProperty("--gy", `${(-scrollY * 0.08).toFixed(1)}px`); }); }, { passive: true });
  }
}

// panels catch a soft light where the pointer is
if (matchMedia("(hover: hover) and (pointer: fine)").matches) {
  addEventListener("pointermove", (e) => {
    const el = e.target.closest && e.target.closest(".gal-card, .cap-grid > li, .dm-stage, .ss");
    if (!el) return;
    const r = el.getBoundingClientRect();
    el.style.setProperty("--px", `${e.clientX - r.left}px`); el.style.setProperty("--py", `${e.clientY - r.top}px`);
  }, { passive: true });
}

Promise.all([import("./hero.js"), heroSlug]).then(([m, slug]) => m.initHero(slug)).catch((e) => { console.error(e); $("#hx-view")?.classList.add("flat"); });
near($("#designs"), () => import("./gallery.js").then((m) => m.initGallery()).catch(console.error));
near($("#demos"), () => import("./demos.js").then((m) => m.initDemos()).catch(console.error));
near($("#capabilities"), () => import("./caps.js").then((m) => m.initCaps()).catch(console.error));
near($("#agent"), () => import("./session.js").then((m) => m.initSession()).catch(console.error));

// ---------- the drawing: the engine's sheet of one part of the hero's design, inked by the stylesheet ----------
async function initDrawing() {
  const host = $("#dw-svg");
  if (!host) return;
  const hero = await fetch(SHOW + (await heroSlug) + ".json").then((r) => r.json());
  const d = await fetch(SHOW + hero.drawing).then((r) => r.json());
  host.innerHTML = await fetch(SHOW + d.svg).then((r) => r.text());
  const svg = host.querySelector("svg");
  svg.removeAttribute("width"); svg.removeAttribute("height");
  [...svg.querySelectorAll('g[data-role="view"], g[data-role="section"], g[data-role="detail"]')].forEach((g, i) =>
    g.querySelectorAll(".ly-visible, .ly-section").forEach((el) => el.style.setProperty("--o", String(i * 180))));
  const [Wmm, Hmm] = d.size_mm;
  host.style.maxWidth = `min(100%, calc(74vh * ${(Wmm / Hmm).toFixed(3)}))`;
  const k = () => svg.style.setProperty("--k", (svg.getBoundingClientRect().width / Wmm).toFixed(4));
  k(); addEventListener("resize", k);
  $("#dw-part").textContent = d.design ? `${d.part}, ${d.design}` : d.part;
  $("#dw-rev").textContent = d.rev ?? "";
  $("#dw-scale").textContent = Array.isArray(d.scale) ? d.scale.join(":") : d.scale || "";
  $("#dw-proj").textContent = d.projection === "third" ? "Third angle" : "First angle";
  $("#dw-sheetname").textContent = d.sheet || "";
  $("#dw-dims").textContent = d.dimensions ?? "";
  if (d.dimensions_on_sheet && d.dimensions_on_sheet > d.dimensions)
    $("#dw-cap").insertAdjacentHTML("beforeend", ` Shown: ${d.dimensions} of the ${d.dimensions_on_sheet} dimensions the engine placed; left out: those bound to numbers lifted from the code rather than declared parameters, and the chains that locate holes.`);
  if (hero.provisional) $("#dw-cap").insertAdjacentHTML("beforeend", ' <span class="prov">The design is still being written on the showcase branch; this sheet is drawn from its current revision.</span>');
}
// the sheet arrives after the page and makes its section taller: a link to an anchor below it lands where it meant to
const landedAt = scrollY;
initDrawing().then(() => {
  const t = location.hash && document.querySelector(location.hash);
  if (t && Math.abs(scrollY - landedAt) < 4 && performance.now() < 6000) t.scrollIntoView({ behavior: "instant" });
}).catch(console.error);

// docs/MCP.md: N tools (site/tools/check_site.py keeps the number in step); plugins/form/skills: one folder per skill
countUp($("#why-tools"), +$("#why-tools").dataset.count);
countUp($("#why-skills"), +$("#why-skills").dataset.count);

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
