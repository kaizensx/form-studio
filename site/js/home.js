// Form Studio website, home page. Plain modules, no build step, no third-party requests.
// The 3D views read site/assets/showcase (its README is the data contract) and site/assets/data.
import "./nav.js?v=3fdd9e2c";
import { reveals, countUp, scrub, span } from "./motion.js?v=3fdd9e2c";
import { fresh } from "./data.js?v=3fdd9e2c";

const $ = (s) => document.querySelector(s);
const SHOW = "assets/showcase/";
// the hero is the design index.json gives the `hero` role (site/tools/showcase_index.py)
const index = fresh(SHOW + "index.json").then((r) => r.json());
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
    // the grid repeats every 48 px, so a drift of less than one cell is the same picture as any drift
    addEventListener("scroll", () => { if (q) return; q = true; requestAnimationFrame(() => { q = false; grid.style.setProperty("--gy", `${(-(scrollY * 0.08) % 48).toFixed(1)}px`); }); }, { passive: true });
  }
}


// ---------- round the headline: three results of the hero design's last build, read from its export ----------
// Each card is a row the app shows for this revision (a check, the mesh against the solid, the STEP file and its
// hash), not a claim written for the page. They drift a few pixels at different depths and give way as the
// take-apart begins, when the feature labels need the room.
const esc = (s) => String(s).replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[ch]);
heroSlug.then(async (slug) => {
  const host = $("#hx-cards");
  if (!host) return;
  const { m } = await import("./showcase.js?v=3fdd9e2c").then((s) => s.loadDesign(slug));      // the hero's own load, shared
  const check = (id) => (m.checks || []).find((c) => c.id === id && c.status === "PASS");
  const a = check("asm_interference"), c = check("conversion"), step = m.exports?.files?.step;
  const tag = (t, cls) => `<span class="tag ${cls}">${t}</span>`;
  const rows = [];
  if (a) rows.push(`${tag("Pass", "t-pass")}<b>${esc(a.label)}</b><span class="mono">${esc(a.value)} · ${esc(m.parts?.length ?? "")} parts</span>`);
  if (c) rows.push(`${tag("Pass", "t-pass")}<b>${esc(c.label)}</b><span class="mono">${esc(c.value)}</span>`);
  if (step) rows.push(`${tag("STEP", "t-datum")}<b>${esc(step.name)}</b><span class="mono">${(step.bytes / 1e6).toFixed(1)} MB · sha256 ${esc(step.sha256.slice(0, 8))}</span>`);
  if (!rows.length) return;
  host.innerHTML = rows.map((r, j) => `<li class="hx-card c${j + 1}">${r}</li>`).join("");
  host.setAttribute("aria-label", `Results of the ${m.name.toLowerCase()}'s last build`);
  host.hidden = false;
  // gone means gone: once faded out the cards leave the layout, so no text is left drawn at opacity 0
  scrub($("#hx-track"), (p) => {
    const v = 1 - span(p, 0.015, 0.06);
    host.style.setProperty("--hc", v.toFixed(3));
    host.style.display = v < 0.06 ? "none" : "";
  }, { mode: "pin", smooth: 9 });
}).catch(console.error);

Promise.all([import("./hero.js?v=3fdd9e2c"), heroSlug]).then(([m, slug]) => m.initHero(slug)).catch((e) => { console.error(e); $("#hx-view")?.classList.add("flat"); });
near($("#history"), () => import("./history.js?v=3fdd9e2c").then((m) => m.initHistory()).catch(console.error));
near($("#designs"), () => import("./gallery.js?v=3fdd9e2c").then((m) => m.initGallery()).catch(console.error));
near($("#demos"), () => import("./demos.js?v=3fdd9e2c").then((m) => m.initDemos()).catch(console.error));
near($("#capabilities"), () => import("./caps.js?v=3fdd9e2c").then((m) => m.initCaps()).catch(console.error));
near($("#agent"), () => import("./session.js?v=3fdd9e2c").then((m) => m.initSession()).catch(console.error));

// ---------- the drawing: the engine's sheet of one part of the hero's design, inked by the stylesheet ----------
async function initDrawing() {
  const host = $("#dw-svg");
  if (!host) return;
  const hero = await fresh(SHOW + (await heroSlug) + ".json").then((r) => r.json());
  const d = await fresh(SHOW + hero.drawing).then((r) => r.json());
  host.innerHTML = await fresh(SHOW + d.svg).then((r) => r.text());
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
  if (hero.provisional) $("#dw-cap").insertAdjacentHTML("beforeend", ' <span class="prov">From the design\'s current revision; the design is not finished.</span>');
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
