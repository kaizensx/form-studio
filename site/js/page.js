// Every page that is not the home page: the shared nav, and the home page's quiet motion. The title rises a word at
// a time under a small eyebrow (where the page sits on the site); the page's blocks fade up as they arrive.
import "./nav.js";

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
document.querySelectorAll(".prose :not(pre) > code").forEach((c) => { if (c.textContent.length > 36) c.classList.add("long"); });

// each cell carries its column's name, so a phone can show a table as stacked rows (pages.css; the docs get this
// from site/build.py already)
document.querySelectorAll(".prose table").forEach((t) => {
  const heads = [...t.querySelectorAll("thead th")].map((th) => th.textContent.trim());
  if (!heads.length) return;
  t.querySelectorAll("tbody tr").forEach((tr) => [...tr.children].forEach((td, i) => {
    if (td.tagName === "TD" && !td.hasAttribute("data-label")) td.dataset.label = heads[i] || "";
  }));
});
