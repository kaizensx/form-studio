// The docs pages: copy buttons on code blocks, On this page following the scroll, and the menu folded on a phone.

// code: the button copies the block's text
for (const box of document.querySelectorAll(".code")) {
  const btn = box.querySelector(".copy"), code = box.querySelector("code");
  if (!btn || !code || !navigator.clipboard) continue;
  btn.hidden = false;
  btn.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(code.textContent); } catch { return; }
    btn.textContent = "Copied"; btn.classList.add("done");
    setTimeout(() => { btn.textContent = "Copy"; btn.classList.remove("done"); }, 1600);
  });
}

// on this page: the section being read is lit
{
  const links = [...document.querySelectorAll(".toc a[href^='#']")];
  const heads = links.map((a) => document.getElementById(decodeURIComponent(a.hash.slice(1)))).filter(Boolean);
  if (heads.length) {
    const lit = () => {
      const y = innerHeight * 0.28;
      let k = 0;
      heads.forEach((h, i) => { if (h.getBoundingClientRect().top < y) k = i; });
      links.forEach((a, i) => a.classList.toggle("on", i === k));
    };
    addEventListener("scroll", lit, { passive: true }); lit();
  }
}

// the menu: open beside the page, folded above it on a phone
{
  const dn = document.querySelector(".dn");
  if (dn && matchMedia("(max-width: 860px)").matches) dn.open = false;
}

// a page's own list of its sections, when On this page already shows it beside the text
{
  const toc = document.querySelector(".toc ol");
  const list = [...document.querySelectorAll(".prose > ul")].slice(0, 2)
    .find((ul) => ul.children.length > 2 && [...ul.children].every((li) => li.children.length >= 1 && li.firstElementChild.matches("a[href^='#']")));
  if (toc && list) list.classList.add("md-toc");
}

// search: the docs' titles and headings (docs/search.json, written by site/build.py); "/" focuses it
{
  const q = document.getElementById("docs-q"), out = document.getElementById("docs-results");
  if (q && out) {
    let rows = null, hits = [], k = 0;
    const load = async () => (rows ||= await fetch("search.json").then((r) => r.json()).catch(() => []));
    const esc = (t) => t.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
    const run = async () => {
      const terms = q.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      if (!terms.length) { out.hidden = true; out.innerHTML = ""; return; }
      const all = await load();
      hits = [];
      for (const p of all) {
        const page = `${p.title} ${p.group} ${p.desc}`.toLowerCase();
        if (terms.every((t) => page.includes(t))) hits.push({ href: `${p.slug}.html`, t: p.title, s: p.group, w: 3 });
        for (const h of p.h) {
          const text = `${h.t} ${p.title}`.toLowerCase();
          if (terms.every((t) => text.includes(t))) hits.push({ href: `${p.slug}.html#${h.id}`, t: h.t, s: p.title, w: terms.every((t) => h.t.toLowerCase().includes(t)) ? 2 : 1 });
        }
      }
      hits.sort((a, b) => b.w - a.w);
      hits = hits.slice(0, 14); k = 0;
      out.innerHTML = hits.length ? hits.map((h, i) => `<li><a href="${h.href}"${i === 0 ? ' class="on"' : ""}>${esc(h.t)}<span>${esc(h.s)}</span></a></li>`).join("")
        : '<li class="none">Nothing in the docs matches that.</li>';
      out.hidden = false;
    };
    q.addEventListener("input", run);
    q.addEventListener("focus", load, { once: true });
    q.addEventListener("keydown", (e) => {
      const links = [...out.querySelectorAll("a")];
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault(); if (!links.length) return;
        k = (k + (e.key === "ArrowDown" ? 1 : -1) + links.length) % links.length;
        links.forEach((a, i) => a.classList.toggle("on", i === k)); links[k].scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter" && links[k]) { e.preventDefault(); location.href = links[k].href; }
      else if (e.key === "Escape") { q.value = ""; run(); q.blur(); }
    });
    addEventListener("keydown", (e) => {
      if (e.key === "/" && !/input|textarea|select/i.test(document.activeElement?.tagName || "")) { e.preventDefault(); q.focus(); }
    });
  }
}

// a code block or table wider than the column scrolls inside its own box; its right edge fades while more is hidden
// there, so a line that goes on never looks cut off
const edges = () => document.querySelectorAll(".prose .code pre, .prose .tablewrap").forEach((el) => {
  const more = el.scrollWidth - el.clientWidth - el.scrollLeft > 2;
  el.classList.toggle("more", more);
  if (!el.dataset.edge) { el.dataset.edge = "1"; el.addEventListener("scroll", edges, { passive: true }); }
});
edges();
addEventListener("resize", edges);
