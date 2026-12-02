// What a reader would see as broken, measured in the page itself (site/tools/browser_audit.py runs it in a headless
// browser on every page at 1440 and 390 wide; it can also be pasted into a browser's console). Returns a list of
// {kind, el, detail}:
//   clipped    an element that hides its overflow and has text cut off (more content than box), unless the cut is
//              meant to show (text-overflow: ellipsis, a line clamp) or the element is a scroller
//   wide       the page, or an element outside any scroller, is wider than the viewport
//   invisible  text that is laid out but drawn at opacity 0 (after load: nothing may wait for a reveal)
//   image      an image that failed to load, or has no source
//   sliced     a box that scrolls sideways has content hidden past its edge with nothing to show it (no fading edge),
//              unless it is a strip meant to scroll (the showcase index, the gallery, the docs menu and results)
//   cut        a filled or outlined element (a pill, a field, a card) runs past the left or right edge of a box that
//              clips it, so part of it is not drawn (the docs menu's current-page pill was)
//   too-wide   a box that scrolls sideways holds over a quarter more than it shows: a fading edge is not enough
//   tall-row   a table row over 120 px tall whose cells mostly hold far less than that (a squeezed column)
//   brand      the nav shows other than exactly one lockup (one per theme)
//   code       a code chip in a table broken over lines (a file name must never break per character)
// With {inView: true} only what is on screen now is judged for clipping and opacity (a page whose sections rise as
// they arrive is walked one screen at a time). A heading's # link (.h-link) shows on hover and focus; it is not text.
(opts = {}) => {
  const W = document.documentElement.clientWidth, H = innerHeight, out = [];
  const onScreen = (r) => r.bottom > 0 && r.top < H * 0.85;      // a reveal starts 10% above the bottom edge
  const name = (e) => e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") +
    (typeof e.className === "string" && e.className.trim() ? "." + e.className.trim().split(/\s+/).slice(0, 3).join(".") : "");
  const quiet = (e) => e.closest('[hidden], [aria-hidden="true"], .menu, .sr-only, .skip, svg, canvas, noscript, template, dialog:not([open])');
  const shown = (e) => {
    const cs = getComputedStyle(e);
    if (cs.display === "none" || cs.visibility === "hidden") return false;
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  const ownText = (e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
  const scroller = (e) => {
    for (let a = e.parentElement; a && a !== document.body; a = a.parentElement) {
      const cs = getComputedStyle(a);
      if (/(auto|scroll|hidden|clip)/.test(cs.overflowX)) return a;
    }
    return null;
  };
  const logos = [...document.querySelectorAll(".nav .brand img")].filter((i) => i.getBoundingClientRect().width > 0);
  if (logos.length !== 1) out.push({ kind: "brand", el: ".nav .brand", detail: `${logos.length} lockups shown, not one` });
  if (document.documentElement.scrollWidth > W + 1)
    out.push({ kind: "wide", el: "page", detail: `page is ${document.documentElement.scrollWidth} px wide in a ${W} px viewport` });
  for (const e of document.body.querySelectorAll("*")) {
    if (quiet(e) || !shown(e) || e.closest(".h-link")) continue;
    const cs = getComputedStyle(e);
    const r = e.getBoundingClientRect(), judge = !opts.inView || onScreen(r);
    // clipped: a box that hides overflow and has text that does not fit
    const hidY = /(hidden|clip)/.test(cs.overflowY), hidX = /(hidden|clip)/.test(cs.overflowX);
    const srOnly = e.clientWidth <= 1 && e.clientHeight <= 1;                 // visually hidden on purpose, for screen readers
    if (judge && !srOnly && (hidY || hidX) && e.textContent.trim() && cs.textOverflow !== "ellipsis" && cs.webkitLineClamp === "none" && !e.matches(".sr-only")) {
      const dy = hidY ? e.scrollHeight - e.clientHeight : 0, dx = hidX ? e.scrollWidth - e.clientWidth : 0;
      if (dy > 1 || dx > 1) out.push({ kind: "clipped", el: name(e), detail: `${e.scrollWidth}x${e.scrollHeight} in ${e.clientWidth}x${e.clientHeight}: ${e.textContent.trim().slice(0, 50)}` });
    }
    // wide: outside the viewport and not inside a box that scrolls or clips it
    if ((r.right > W + 1 || r.left < -1) && !scroller(e) && cs.position !== "fixed")
      out.push({ kind: "wide", el: name(e), detail: `${Math.round(r.left)}..${Math.round(r.right)} in ${W}` });
    // invisible: own text drawn at opacity 0 (through every ancestor)
    if (judge && ownText(e)) {
      let o = 1;
      for (let a = e; a && a !== document.documentElement; a = a.parentElement) o *= Number(getComputedStyle(a).opacity);
      if (o < 0.05) out.push({ kind: "invisible", el: name(e), detail: e.textContent.trim().slice(0, 60) });
    }
    const scrollsX = /(auto|scroll)/.test(cs.overflowX);
    if (judge && scrollsX && e.scrollWidth - e.clientWidth > 2 && !e.classList.contains("more") && e.scrollLeft + e.clientWidth < e.scrollWidth - 2
        && !e.closest(".sc-strip, .gal, .docs-results, .docs-nav, .toc, .hx-labels, .nav, [data-scroll]") && e.textContent.trim())
      out.push({ kind: "sliced", el: name(e), detail: `${e.scrollWidth} in ${e.clientWidth} with no fading edge: ${e.textContent.trim().slice(0, 40)}` });
    const filled = cs.backgroundColor !== "rgba(0, 0, 0, 0)" || cs.boxShadow !== "none" || parseFloat(cs.borderLeftWidth) > 0;
    if (judge && filled && r.width > 0) {
      for (let a = e.parentElement; a && a !== document.body; a = a.parentElement) {
        const ac = getComputedStyle(a);
        if (!/(hidden|clip|auto|scroll)/.test(ac.overflowX)) continue;
        if (a.matches(".more, [data-scroll], .sc-strip ol, .gal, .tablewrap, .ci-scroll") || a.closest("[data-scroll]")) break;
        const ar = a.getBoundingClientRect();
        if (ar.width <= 1 || ar.height <= 1) break;            // a box hidden on purpose (a stacked table's header row)
        if (r.left < ar.left - 1 || r.right > ar.right + 1)
          out.push({ kind: "cut", el: name(e), detail: `${Math.round(r.left)}..${Math.round(r.right)} in a box ${Math.round(ar.left)}..${Math.round(ar.right)} (${name(a)})` });
        break;
      }
    }
    if (judge && scrollsX && e.scrollWidth > e.clientWidth * 1.25 && e.matches(".tablewrap, .ci-scroll")
        && !e.closest(".sc-strip, .gal, [data-scroll]"))
      out.push({ kind: "too-wide", el: name(e), detail: `${e.scrollWidth} in ${e.clientWidth}: ${e.textContent.trim().slice(0, 40)}` });
    if (judge && e.tagName === "TR" && r.height > 120 && getComputedStyle(e).display === "table-row") {
      const cells = [...e.children].map((c) => { const q = document.createRange(); q.selectNodeContents(c); return { h: q.getBoundingClientRect().height, w: c.getBoundingClientRect().width }; });
      const hs = cells.map((c) => c.h).sort((a, b) => a - b), med = hs[Math.floor(hs.length / 2)] || 0;
      const tall = cells.reduce((a, c) => (c.h > a.h ? c : a), { h: 0, w: 0 });
      if (med < r.height * 0.35 && tall.w < r.width * 0.3) out.push({ kind: "tall-row", el: name(e), detail: `${Math.round(r.height)} px row, half its cells under ${Math.round(med)} px: ${e.textContent.trim().slice(0, 40)}` });
    }
    // (a chip that wraps only at its spaces, white-space normal with no break inside words, leaves whole words)
    if (e.tagName === "CODE" && !e.closest("pre") && e.getClientRects().length > 1 && !(cs.whiteSpace === "normal" && cs.overflowWrap === "normal" && cs.wordBreak === "normal")) {
      // a chip may wrap at a word; a piece narrower than three characters is the per-character break
      const em = parseFloat(cs.fontSize) || 13, thin = [...e.getClientRects()].filter((q) => q.width < em * 1.8).length;
      if (thin) out.push({ kind: "code", el: name(e), detail: `${thin} of ${e.getClientRects().length} lines under 3 characters: ${e.textContent.slice(0, 40)}` });
    }
    if (e.tagName === "IMG") {
      const src = e.getAttribute("src");
      if (!src) out.push({ kind: "image", el: name(e), detail: "no src" });
      else if (e.complete && e.naturalWidth === 0) out.push({ kind: "image", el: name(e), detail: `failed: ${src}` });
    }
  }
  // the same element can be reported once per kind
  const seen = new Set();
  return out.filter((x) => { const k = x.kind + x.el + x.detail; if (seen.has(k)) return false; seen.add(k); return true; });
}
