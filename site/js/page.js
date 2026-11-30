// the floating nav's real bottom, for every sticky table head (pages.css, ci.css: --nav-b)
const navB = () => { const n = document.querySelector(".nav > .wrap") || document.querySelector(".nav");
  if (n) document.documentElement.style.setProperty("--nav-b", `${Math.ceil(n.getBoundingClientRect().bottom)}px`); };
// Every page that is not the home page: the shared nav, and the home page's quiet motion. The title rises a word at
// a time under a small eyebrow (where the page sits on the site); the page's blocks fade up as they arrive.
import "./nav.js?v=0e5625ba";

const title = document.querySelector("main h1, .prose h1");
if (title) {
  const where = document.querySelector(".crumbs") ? null : document.body.dataset.eyebrow ||
    (/\/docs\//.test(location.pathname) ? "Docs" : document.querySelector(".lost") ? "404" : "Measured");
  if (where) {
    const eye = document.createElement("p"); eye.className = "pg-eye";
    eye.innerHTML = `<span aria-hidden="true">/</span>${where}`;
    title.before(eye);
    setTimeout(() => eye.classList.add("in"), 80);
  }
  let i = 0;
  for (const n of [...title.childNodes]) {
    if (n.nodeType !== 3) continue;
    const frag = document.createDocumentFragment();
    n.textContent.split(/(\s+)/).forEach((part) => {
      if (!part) return;
      if (/^\s+$/.test(part)) { frag.append(part); return; }
      const w = document.createElement("span"); w.className = "w";
      const s = document.createElement("span"); s.textContent = part; s.style.setProperty("--i", i++);
      w.append(s); frag.append(w);
    });
    n.replaceWith(frag);
  }
  title.classList.add("pg-title");
  setTimeout(() => title.classList.add("in"), 80);
  // the mask that lets each word rise is only there while it rises; after it, nothing on the title is clipped
  setTimeout(() => title.classList.add("done"), 80 + 900 + i * 55 + 120);
}

// nothing else on these pages waits for motion: the docs and the data pages are for reading, so every block is
// there from the first paint (in print, in a background tab, after an anchor jump, in a screenshot)

// a code chip stays whole on its line; only one longer than a short line may wrap (pages.css)
document.querySelectorAll(".prose :not(pre) > code").forEach((c) => {
  if (c.textContent.length <= 36) return;
  c.classList.add("long");
  // a long option list has no spaces ("fdm|sla|sls|..."): it may break after | , = or /, never inside a word
  if (c.children.length) return;
  const parts = c.textContent.split(/(?<=[|,=/])/);
  if (parts.length < 2) return;
  c.textContent = "";
  parts.forEach((t, i) => { c.append(t); if (i < parts.length - 1) c.append(document.createElement("wbr")); });
});

// each cell carries its column's name, so a phone can show a table as stacked rows (pages.css; the docs get this
// from site/build.py already)
const labelTables = () => document.querySelectorAll(".prose table, table.ci-matrix").forEach((t) => {
  const heads = [...t.querySelectorAll("thead th")].map((th) => th.textContent.trim());
  if (!heads.length) return;
  if (heads.length >= 8) t.classList.add("stack");
  // a docs table of seven columns or more cannot be read in the docs' reading column: it shows as cards at any width
  if (heads.length >= 7 && t.closest(".docs")) t.classList.add("stack-all");
  t.querySelectorAll("tbody tr").forEach((tr) => [...tr.children].forEach((td, i) => {
    if (td.tagName === "TD" && !td.hasAttribute("data-label")) td.dataset.label = heads[i] || "";
  }));
});
labelTables();

// a code block or table wider than its column scrolls inside its own box; its right edge fades while more is hidden
// there, so a line that goes on never looks cut off (pages.css .more)
const edges = () => document.querySelectorAll(".prose .code pre, .prose .tablewrap, .ci-scroll, main.prose > pre, .prose code.long").forEach((el) => {
  const more = el.scrollWidth - el.clientWidth - el.scrollLeft > 2;
  el.classList.toggle("more", more);
  if (!el.dataset.edge) { el.dataset.edge = "1"; el.addEventListener("scroll", edges, { passive: true }); }
});
edges();
addEventListener("resize", edges);
addEventListener("load", edges);
// the data pages draw their tables after their data arrives
let edgeT = 0;
new MutationObserver(() => { clearTimeout(edgeT); edgeT = setTimeout(() => { labelTables(); if (typeof fitTables === "function") fitTables(); edges(); if (typeof fits === "function") fits(); }, 120); }).observe(document.querySelector("main") || document.body, { childList: true, subtree: true });

// a table whose layout squeezes a long cell into a narrow column (a row over 120 px whose tallest cell is under 30 %
// of the row's width, the case site/tools/audit.js flags) shows as cards instead; measured again on resize
const fitTables = () => document.querySelectorAll(".prose table:not(.stack-all), table.ci-matrix:not(.stack-all)").forEach((t) => {
  const squeezed = [...t.querySelectorAll("tbody tr")].some((tr) => {
    const r = tr.getBoundingClientRect();
    if (r.height <= 120 || getComputedStyle(tr).display !== "table-row") return false;
    // a cell's own content height (every cell of a row is as tall as the row)
    const h = (c) => { const q = document.createRange(); q.selectNodeContents(c); return q.getBoundingClientRect().height; };
    const cells = [...tr.children].map((c) => ({ c, h: h(c) })), hs = cells.map((x) => x.h).sort((a, b) => a - b);
    const tall = cells.reduce((a, x) => (x.h > a.h ? x : a), cells[0]);
    return tall && hs[Math.floor(hs.length / 2)] < r.height * 0.35 && tall.c.getBoundingClientRect().width < r.width * 0.3;
  });
  const wrap = t.closest(".tablewrap, .ci-scroll");
  const overflow = wrap && wrap.scrollWidth > wrap.clientWidth * 1.25;     // over a quarter hidden: cards instead
  if (squeezed || overflow) t.classList.add("stack-all", "fit");
});
let fitT = 0;
fitTables();
addEventListener("resize", () => { clearTimeout(fitT); fitT = setTimeout(() => { document.querySelectorAll("table.fit").forEach((t) => t.classList.remove("stack-all", "fit")); fitTables(); }, 150); });

// a long table shows ten rows at a time, with "Show 10 more" and "Show all" (a row's reason line goes with its row)
document.querySelectorAll(".prose table").forEach((t) => {
  const rows = [...t.querySelectorAll("tbody > tr:not(.note)")];
  if (rows.length <= 12) return;
  let shown = 10;
  const groups = rows.map((r) => [r, ...(r.nextElementSibling?.classList.contains("note") ? [r.nextElementSibling] : [])]);
  const bar = document.createElement("div"); bar.className = "bm-more";
  const more = document.createElement("button"), all = document.createElement("button");
  more.type = all.type = "button";
  const draw = () => {
    groups.forEach((g, i) => g.forEach((r) => r.classList.toggle("more-hidden", i >= shown)));
    const left = rows.length - shown;
    more.textContent = `Show ${Math.min(10, left)} more`; all.textContent = `Show all ${rows.length}`;
    bar.hidden = left <= 0;
  };
  more.addEventListener("click", () => { shown += 10; draw(); });
  all.addEventListener("click", () => { shown = rows.length; draw(); });
  bar.append(more, all);
  (t.closest(".tablewrap") || t).after(bar);
  draw();
});

// a link to a suite or a heading inside a closed section opens it
const openTo = () => {
  const id = decodeURIComponent(location.hash.slice(1)); if (!id) return;
  const el = document.getElementById(id); if (!el) return;
  const d = el.matches("details") ? el : el.querySelector(":scope > details") || el.closest("details");
  if (d && !d.open) { d.open = true; requestAnimationFrame(() => el.scrollIntoView()); }
};
addEventListener("hashchange", openTo);
openTo();

// a table that fits its box keeps its head in view as it scrolls (pages.css .fits); one that scrolls sideways cannot
const fits = () => document.querySelectorAll(".prose .tablewrap, .ci-scroll").forEach((w) => w.classList.toggle("fits", w.scrollWidth <= w.clientWidth + 1 && !w.querySelector("table.stack-all")));
fits();
addEventListener("resize", fits);
document.querySelectorAll(".prose details").forEach((d) => d.addEventListener("toggle", () => { fits(); edges(); }));

navB(); addEventListener("resize", navB); addEventListener("load", navB);
