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
}

// blocks after the first screen fade up once as they come into view
const blocks = [...document.querySelectorAll(".prose > h2, .prose > .tablewrap, .prose > .code, .ci-tiles, .ci-scroll, .ci-charts, .ci-modules, .docs-start, .pager")];
const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }),
  { rootMargin: "0px 0px -8% 0px" });
for (const b of blocks) {
  if (b.getBoundingClientRect().top < innerHeight) continue;          // what is already on screen stays put
  b.classList.add("pg-rise"); io.observe(b);
}
