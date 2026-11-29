// Form Studio website, home page. Plain modules, no build step, no third-party requests.
// The 3D views read site/assets/showcase (its README is the data contract) and site/assets/data.
import "./nav.js";
import { reveals, countUp } from "./motion.js";

const $ = (s) => document.querySelector(s);
const SHOW = "assets/showcase/";
const HERO = "planetary-gearbox";
const near = (el, fn, margin = "100% 0px") => {
  if (!el) return;
  const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); fn(); } }, { rootMargin: margin });
  io.observe(el);
};

reveals();

import("./hero.js").then((m) => m.initHero(HERO)).catch((e) => { console.error(e); $("#hx-view")?.classList.add("flat"); });
near($("#demos"), () => import("./demos.js").then((m) => m.initDemos()).catch(console.error));
near($("#capabilities"), () => import("./caps.js").then((m) => m.initCaps()).catch(console.error));
near($("#agent"), () => import("./session.js").then((m) => m.initSession()).catch(console.error));

// ---------- the drawing: the engine's sheet of one part of the hero's design, inked by the stylesheet ----------
async function initDrawing() {
  const host = $("#dw-svg");
  if (!host) return;
  const hero = await fetch(SHOW + HERO + ".json").then((r) => r.json());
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
initDrawing().catch(console.error);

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
