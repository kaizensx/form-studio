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
