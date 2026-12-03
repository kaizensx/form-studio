// The Sending page: how often the app sends each kind of statistics (GET and POST /v1/stats/schedule), and which
// versions are in use (only 1.0.1 and later read the schedule). The schedule never turns anything on in the app: a kind
// the person did not allow stays off there, and "off" here turns it off for everyone.
import { bars, card, empty, entries, h, num, pct, section, table, token } from "./common.js";

const KINDS = [
  ["count", "Anonymous daily count", "One per copy per day; on by default, with its own switch in the app. Never hourly."],
  ["design_use", "Design use (opt-in)", "Tool timings, design outcomes and how they fail."],
  ["app_use", "App use (opt-in)", "Screens, start and frame times, hardware class, the two optional answers."],
  ["problems", "Problems (opt-in)", "Problem and crash counts, with Form Studio's own frames."],
];
const WORDS = { hourly: "Hourly", daily: "Daily", off: "Off" };
const FIRST = [1, 0, 1]; // the first version that reads the schedule

const vparts = (v) => String(v).split(".").map(Number);
const atLeast = (v, min = FIRST) => {
  const a = vparts(v);
  for (let i = 0; i < 3; i++) if ((a[i] || 0) !== min[i]) return (a[i] || 0) > min[i];
  return true;
};

async function save(categories) {
  const r = await fetch("/v1/stats/schedule", {
    method: "POST", cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer",
    headers: { authorization: `Bearer ${token.get()}`, "content-type": "application/json" },
    body: JSON.stringify({ categories }),
  });
  const out = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(out.error || `The service answered ${r.status}.`);
  return out;
}

function scheduleCard(s) {
  const chosen = { ...s.categories };
  const note = h("p", { class: "status", role: "status", "aria-live": "polite",
    text: s.set ? `Set ${String(s.updated ?? "").slice(0, 16).replace("T", " ")} UTC.` : "Not set yet: the app uses the defaults." });
  const rows = KINDS.map(([key, label, desc]) => {
    const seg = h("div", { class: "seg", role: "group", "aria-label": label });
    const draw = () => seg.replaceChildren(...(s.freqs[key] || []).map((f) => h("button", {
      type: "button", "aria-pressed": String(chosen[key] === f), text: WORDS[f] ?? f,
      onclick: () => { chosen[key] = f; draw(); },
    })));
    draw();
    return [h("div", {}, h("b", { text: label }), h("div", { class: "quiet", text: desc })), seg,
      h("span", { class: "quiet", text: `default ${WORDS[s.defaults[key]] ?? s.defaults[key]}` })];
  });
  const btn = h("button", { class: "btn primary", type: "button", text: "Save and sign", disabled: s.signing ? null : "" });
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    note.className = "status";
    note.textContent = "Saving…";
    try {
      const out = await save(chosen);
      note.textContent = `Saved and signed ${String(out.updated ?? "").slice(0, 16).replace("T", " ")} UTC. Copies pick it up within 6 hours.`;
    } catch (e) {
      note.className = "status bad";
      note.textContent = e.message || "Could not reach the service.";
    } finally {
      btn.disabled = false;
    }
  });
  return card({ title: "How often each kind is sent", wide: true,
    desc: "Hourly: the finished days and today so far, each hour. Daily: the finished days, once a day. Off: nothing. " +
      "This only sets the pace of what each person allowed: the app never turns a kind on because of it, and Off here always wins.",
    body: h("div", {}, table(["Kind", "Frequency", ""], rows),
      s.signing ? null : h("p", { class: "status bad", text: "The Worker has no TUNING_SIGNING_KEY, so it cannot sign a schedule; the app keeps its defaults." }),
      h("p", {}, btn), note) });
}

function versionsCard(lv) {
  const t = lv?.today?.installs ? lv.today : lv?.yesterday?.installs ? lv.yesterday : null;
  if (!t) return card({ title: "Versions in use", body: empty("No data yet", "Appears with the first anonymous count of the day.") });
  const total = Object.values(t.by_version || {}).reduce((a, b) => a + b, 0) || 1;
  const rows = entries(t.by_version).sort((a, b) => b[1] - a[1]).map(([v, n]) => ({ label: v, value: n, valueText: `${num(n)} · ${pct(n / total)}` }));
  const reads = entries(t.by_version).filter(([v]) => atLeast(v)).reduce((a, [, n]) => a + n, 0);
  return card({ title: "Versions in use", meta: t === lv.today ? "today so far" : "yesterday",
    desc: `${pct(reads / total)} of these copies run 1.0.1 or later and follow this schedule; older ones send once a day.`,
    csv: () => [["version", "installs"], ...entries(t.by_version).map(([v, n]) => [v, n])],
    body: bars(rows) });
}

export async function sendingPage(ctx) {
  const [s, lv] = await Promise.all([ctx.schedule(), ctx.live().catch(() => null)]);
  return [
    h("div", { class: "head" }, h("div", { class: "eyebrow", text: "Sending" }), h("h1", { text: "How often copies send" }),
      h("p", { text: "A small schedule the app reads at most every 6 hours, signed with the service's key. Copies that cannot read it, or find it badly signed, keep the defaults." })),
    section("Schedule", "Per kind of data", null, scheduleCard(s)),
    section("Adoption", "Which versions read it", null, versionsCard(lv)),
  ];
}
