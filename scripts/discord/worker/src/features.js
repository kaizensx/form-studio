// The bot's searches and texts, as pure functions (no Discord, no KV): the docs search, /faq, /tool, /recipe,
// /release, /status, /issue search, the help desk's first answer and the cross-channel spam check. index.js calls
// them; test.mjs tests them directly. Data: config.json (from server.py) and data.json (export_config.py: the docs'
// headings, docs/MCP.md's tools and the building blocks' parameters).

const STOP = new Set(("a an and are as at be by can do does for from how i in is it my of on or the to what when " +
  "where which why with you your this that it's i'm").split(" "));

export function words(text) {
  return String(text || "").toLowerCase().normalize("NFKD").replace(/[^\p{L}\p{N}]+/gu, " ").split(" ")
    .filter((w) => w.length > 1 && !STOP.has(w));
}

// a word matches a word that starts with it (mesh -> meshes), and both ways for longer stems (printing ~ print)
function hit(q, w) { return w === q || (q.length >= 4 && (w.startsWith(q) || q.startsWith(w) && w.length >= 4)); }

/** Score a document's words against the query's: a title word counts three, a snippet word one. */
export function score(qw, title, body = "") {
  const tw = words(title), bw = words(body);
  let s = 0, matched = 0;
  for (const q of qw) {
    const t = tw.some((w) => hit(q, w)), b = bw.some((w) => hit(q, w));
    if (t || b) matched++;
    s += (t ? 3 : 0) + (b ? 1 : 0);
  }
  if (!qw.length || !matched) return 0;
  return s * (matched / qw.length) + (words(title).join(" ").includes(qw.join(" ")) ? 2 : 0);
}

/** The docs index's best matches: [{page, heading, url, snippet, score}]. */
export function searchDocs(index, query, n = 5) {
  const qw = words(query);
  return index.map(([page, heading, url, snippet], i) => ({ i, page, heading, url, snippet,
    score: score(qw, `${heading} ${page === heading ? "" : page}`, snippet) }))
    .filter((r) => r.score > 0).sort((a, b) => b.score - a.score || a.i - b.i).slice(0, n);
}

export function searchFaq(faq, query, n = 3) {
  const qw = words(query);
  return faq.map(([key, q, a]) => ({ key, q, a, score: score(qw, `${key} ${q}`, a) }))
    .filter((r) => r.score > 0).sort((a, b) => b.score - a.score).slice(0, n);
}

export function searchTools(tools, query, n = 25) {
  const q = String(query || "").toLowerCase().trim();
  if (!q) return tools.slice(0, n);
  const qw = words(q.replace(/_/g, " "));
  return tools.map((t, i) => ({ t, i, s: (t[0].includes(q) ? 10 : 0) + (t[0] === q ? 10 : 0) + score(qw, t[0].replace(/_/g, " "), t[1]) }))
    .filter((x) => x.s > 0).sort((a, b) => b.s - a.s || a.i - b.i).slice(0, n).map((x) => x.t);
}

export function searchRecipes(recipes, query, n = 25) {
  const qw = words(query);
  if (!qw.length) return recipes.slice(0, n);
  return recipes.map((r, i) => ({ r, i, s: score(qw, `${r.id.replace(/_/g, " ")} ${r.title}`, `${r.summary} ${r.category}`) }))
    .filter((x) => x.s > 0).sort((a, b) => b.s - a.s || a.i - b.i).slice(0, n).map((x) => x.r);
}

export function searchIssues(issues, query, n = 8) {
  const q = String(query || "").trim();
  const num = q.match(/^#?(\d+)$/);
  if (num) return issues.filter((x) => String(x[0]) === num[1]);
  const qw = words(q);
  return issues.map((x, i) => ({ x, i, s: score(qw, x[1], x[3].join(" ")) + (x[2] === "open" ? 0.5 : 0) }))
    .filter((y) => y.s > 0.5).sort((a, b) => b.s - a.s || a.i - b.i).slice(0, n).map((y) => y.x);
}

// ---- texts ------------------------------------------------------------------------------------------------------------
export function docsText(results, query) {
  if (!results.length) return `Nothing in the docs matches **${clip(query, 80)}**. Try other words, or ask in the help forum.`;
  return `## Docs: ${clip(query, 80)}\n` + results.map((r) =>
    `- [${r.page === r.heading ? r.page : `${r.page} › ${r.heading}`}](${r.url})${r.snippet ? `\n  ${clip(r.snippet, 150)}` : ""}`).join("\n");
}

export function toolText(t) {
  return `## \`${t[0]}\`${t[2] ? " · read-only" : ""}\n${t[1]}\n\nEvery tool, with its arguments: [docs/MCP.md](https://github.com/kaizensx/form-studio/blob/main/docs/MCP.md#${t[0]})`;
}

export function recipeText(r) {
  const fmt = (v) => (typeof v === "number" ? +v.toFixed(3) : v);
  const params = r.params.slice(0, 14).map(([key, label, def, lo, hi, unit]) =>
    `- \`${key}\` ${label}: ${fmt(def)}${unit ? ` ${unit}` : ""} (${fmt(lo)} to ${fmt(hi)})`).join("\n");
  const more = r.params.length > 14 ? `\n…and ${r.params.length - 14} more.` : "";
  return clip(`## ${r.title} · \`${r.id}\`\n${r.summary}\n\n**Parameters**\n${params}${more}\n\n` +
    `A building block the engine's agents start from when it fits; every parameter stays editable. ` +
    `\`describe_recipe\` gives the full list over MCP.`, 1990);
}

const RUN_MARK = { success: "passing", failure: "failing", cancelled: "cancelled", timed_out: "timed out",
                   in_progress: "running", queued: "queued", skipped: "skipped" };

export function statusText(feed) {
  if (!feed) return "The build status is not here yet: the bot reads it from GitHub every half hour.";
  const lines = Object.entries(feed.runs || {}).map(([label, b]) => {
    const one = (br) => b[br] ? `${br} [${RUN_MARK[b[br].conclusion] || b[br].conclusion}](${b[br].url}) \`${b[br].sha}\`` : null;
    return `- **${label}:** ${[one("main"), one("dev")].filter(Boolean).join(" · ") || "no runs"}`;
  });
  const rel = feed.release ? `\n\n**Latest release:** [${feed.release.name}](${feed.release.url}), ${feed.release.date}` : "";
  return `## Builds and tests\n${lines.join("\n")}${rel}\n\n-# From GitHub at ${feed.at.slice(0, 16).replace("T", " ")} UTC.`;
}

export function releaseText(feed, repo) {
  if (!feed?.release) return `## Latest release\n[All releases on GitHub](${repo}/releases/latest)`;
  const r = feed.release;
  return clip(`## ${r.name}\nReleased ${r.date} · ${r.downloads.toLocaleString("en")} downloads so far\n\n${r.notes}`, 1800) +
    `\n\n[Full notes and downloads](${r.url})`;
}

export function issuesText(found, query, repo) {
  if (!found.length) return `No issue matches **${clip(query, 80)}**. [Search on GitHub](${repo}/issues?q=${encodeURIComponent(query)})`;
  return `## Issues: ${clip(query, 80)}\n` + found.map(([n, title, state, labels]) =>
    `- [#${n} ${brackets(clip(title, 90))}](${repo}/issues/${n}) · ${state}${labels.length ? ` · ${brackets(labels.join(", "))}` : ""}`).join("\n");
}

/** The help desk's first answer in a new help post: the guides for its tags and the docs that match its words. */
export function helpReply({ tags, title, body, guideLinks, helpGuides, index }) {
  const links = [...new Set(tags.flatMap((t) => helpGuides[t] || []).filter((g) => guideLinks[g]).map((g) => guideLinks[g]))];
  const docs = searchDocs(index, `${title} ${clip(body, 300)}`, 3);
  let text = "**Thanks for the post.** A person will answer here. So they can help at once, add whatever is missing:\n" +
    "- your system and your Form Studio version (About, or `form update --check`)\n" +
    "- your agent and model, and what you asked for\n" +
    "- what you did, what you expected and what happened\n" +
    "- for setup problems: the output of `form setup --check`";
  if (links.length) text += `\n\n**Guides that may already answer it**\n${links.map((l) => `- ${l}`).join("\n")}`;
  if (docs.length) text += `\n\n**Pages of the docs that match**\n${docs.map((r) => `- [${r.page === r.heading ? r.page : `${r.page} › ${r.heading}`}](${r.url})`).join("\n")}`;
  if (tags.includes("Bug")) text += "\n\n**A bug you can reproduce?** Post it in the bug reports forum, where `/issue open` copies it to GitHub with your consent.";
  return clip(text + "\n\nWhen it is solved, use `/solved` here.", 1990);
}

/** Members who posted the same text in several channels within the window: [{user, channels, messages}]. */
export function findSpam(messages, { channels = 3, window_s = 600, min_chars = 12 } = {}, staff = new Set()) {
  const groups = new Map();
  for (const m of messages) {
    if (m.author?.bot || staff.has(m.author?.id)) continue;
    const text = String(m.content || "").toLowerCase().replace(/\s+/g, " ").trim();
    const linky = /https?:\/\//.test(text);
    if (text.length < min_chars && !linky) continue;
    const k = `${m.author.id}\u0000${text}`;
    (groups.get(k) || groups.set(k, []).get(k)).push(m);
  }
  const out = [];
  for (const [k, ms] of groups) {
    ms.sort((a, b) => Date.parse(a.timestamp) - Date.parse(b.timestamp));
    for (let i = 0; i < ms.length; i++) {
      const inWindow = ms.filter((x) => Date.parse(x.timestamp) - Date.parse(ms[i].timestamp) <= window_s * 1000 &&
                                        Date.parse(x.timestamp) >= Date.parse(ms[i].timestamp));
      const chans = new Set(inWindow.map((x) => x.channel_id));
      if (chans.size >= channels) { out.push({ user: k.split("\u0000")[0], channels: [...chans], messages: inWindow }); break; }
    }
  }
  return out;
}

/** Text that goes inside a link's [label]: brackets become parentheses, so a title cannot close the label and add a
 *  link of its own ("x](https://elsewhere) [y"); masked links, @ pings and backslashes are neutralised too. */
export function brackets(s) { return String(s || "").replace(/\[/g, "(").replace(/\]/g, ")").replace(/\\/g, "/").replace(/@/g, "@\u200b"); }

export function clip(s, n) { s = String(s || ""); return s.length <= n ? s : s.slice(0, n - 1).replace(/\s+\S*$/, "") + "…"; }
