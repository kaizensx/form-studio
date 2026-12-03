// The worker against a fake Discord and a fake KV, with real Ed25519 signatures.  node scripts/discord/worker/test.mjs
import assert from "node:assert/strict";
import worker, { levelOf, tick, cache, authorized } from "./src/index.js";
import C from "./config.json" with { type: "json" };
import { COMMANDS } from "./commands.mjs";
import D from "./data.json" with { type: "json" };
import { searchDocs, findSpam, helpReply, searchIssues, words, issuesText } from "./src/features.js";

const GUILD = "100", BOT = "900";
const N = (k) => C.names[k];
const roles = Object.values(C.roles).filter((v, i, a) => a.indexOf(v) === i).map((name, n) => ({ id: `r${n}`, name }));
const R = (name) => roles.find((r) => r.name === name).id;
const channels = [
  ...Object.entries(C.names).map(([k, name], n) => ({ id: `c${n}`, name, type: ["showcase", "guides", "help", "ideas", "challenges", "bugs"].includes(k) ? 15 : 0,
      permission_overwrites: k === "mod-log" ? [{ id: GUILD, deny: "1024" }] : [] })),
];
const ch = (k) => channels.find((c) => c.name === N(k));
ch("help").available_tags = [{ id: "tSolved", name: "Solved" }, { id: "tInstall", name: "Install" }];
ch("showcase").available_tags = [{ id: "t3d", name: "3D model" }];
ch("challenges").available_tags = [{ id: "tOpen", name: "Open" }, { id: "tClosed", name: "Closed" }];
ch("general").last_message_id = "5000";
const calls = [];
const members = [];
const failures = [];               // [method, path regex, status, body]: answers that fail, for the tests that need them
const OWNER = "uOwner";
const helpThreads = [];
const messages = { [ch("general").id]: [
  { id: "4000", type: 0, author: { id: "u1" }, timestamp: "2026-11-19T10:00:00Z" },
  { id: "4500", type: 0, author: { id: "u1" }, timestamp: "2026-11-19T10:00:30Z" },     // inside the cooldown
  { id: "5000", type: 0, author: { id: "u2" }, timestamp: "2026-11-19T10:02:00Z" },
  { id: "4900", type: 0, author: { id: BOT, bot: true }, timestamp: "2026-11-19T10:01:00Z" }] };

globalThis.fetch = async (url, init = {}) => {
  url = String(url);
  const method = init.method || "GET";
  const json = (b, status = 200) => new Response(b === null ? null : JSON.stringify(b), { status: b === null ? 204 : status });
  const path = url.replace("https://discord.com/api/v10", "");
  const body = init.body ? JSON.parse(init.body) : undefined;
  calls.push([method, path, body]);
  for (const [fm, re, st, fb] of failures) if (fm === method && re.test(path)) return new Response(fb, { status: st });
  if (path === `/guilds/${GUILD}` && method === "GET") return json({ id: GUILD, owner_id: OWNER });
  if (path === `/guilds/${GUILD}/channels`) return json(channels);
  if (path === `/guilds/${GUILD}/roles`) return json(roles);
  if (path === `/guilds/${GUILD}/threads/active`) return json({ threads: [{ id: "g1", parent_id: ch("guides").id, name: C.guides[0][0] }, ...helpThreads] });
  if (path.includes("/threads/archived/public")) return json({ threads: [] });
  if (method === "POST" && path.endsWith("/threads")) return json({ id: "th1" });
  const m = path.match(/^\/channels\/(\w+)\/messages\?limit=100&after=(\w+)/);
  if (m) return json((messages[m[1]] || []).filter((x) => BigInt(x.id) > BigInt(m[2])));
  if (path === "/channels/hthread") return json({ id: "hthread", name: "Export fails on Windows", parent_id: ch("help").id, owner_id: "u1", applied_tags: ["tInstall"] });
  if (path === "/channels/hthread/messages/hthread") return json({ id: "hthread", content: "STEP export fails with an error", author: { id: "u1" } });
  if (path.startsWith(`/guilds/${GUILD}/members?`)) {        // 1000 at a time, by user id, after the cursor
    const q = new URLSearchParams(path.split("?")[1]);
    const after = q.get("after") || "0", limit = Number(q.get("limit") || 1);
    const byId = (x) => x.user.id.padStart(24, "0");
    return json([...members].sort((a, b) => (byId(a) < byId(b) ? -1 : 1)).filter((x) => byId(x) > after.padStart(24, "0")).slice(0, limit));
  }
  if (path.match(/^\/guilds\/\w+\/members\/\w+$/) && method === "GET") return json({ roles: [] });
  if (path === "/users/@me/channels") return json({ id: "dm1" });
  if (/^\/channels\/\d+\/messages\?limit=20$/.test(path)) return json([{ id: path.split("/")[2], content: "What does Form Studio send about me?", author: { id: "u4" } }]);
  if (path.startsWith("/channels/c") && method === "GET" && !path.includes("/messages")) return json(channels.find((c) => path.endsWith(c.id)));
  if (method === "PUT" || method === "DELETE") return json(null);
  return json({ id: "m1" });
};

const kv = new Map();
const env = { GUILD_ID: GUILD, APP_ID: "app", DISCORD_BOT_TOKEN: "t",
  STATE: { get: async (k, t) => (kv.has(k) ? (t === "json" ? JSON.parse(kv.get(k)) : kv.get(k)) : null),
           put: async (k, v) => kv.set(k, v), delete: async (k) => kv.delete(k),
           list: async ({ prefix }) => ({ keys: [...kv.keys()].filter((k) => k.startsWith(prefix)).map((name) => ({ name })) }) } };

const keys = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
env.PUBLIC_KEY = Buffer.from(await crypto.subtle.exportKey("raw", keys.publicKey)).toString("hex");
async function send(i, sign = true) {
  const body = JSON.stringify(i), ts = "1700000000";
  const sig = Buffer.from(await crypto.subtle.sign("Ed25519", keys.privateKey, new TextEncoder().encode(ts + body))).toString("hex");
  const pending = [];
  const r = await worker.fetch(new Request("https://bot/", { method: "POST", body,
    headers: { "X-Signature-Ed25519": sign ? sig : "00".repeat(64), "X-Signature-Timestamp": ts } }), env,
    { waitUntil: (p) => pending.push(p) });
  if (r.status !== 200) return r.status;
  const out = await r.json();
  if (out.type !== 5) return out;
  await Promise.all(pending);                    // a deferred reply: what the follow-up edited in
  const edit = calls.filter(([m, p]) => m === "PATCH" && p.includes("/messages/@original")).pop();
  return { type: 4, deferred: out.data, data: { ...edit[2], flags: out.data.flags } };
}
const member = (id, rs = []) => ({ user: { id, username: id }, roles: rs });
const cmd = (name, options = [], extra = {}) => ({ type: 2, guild_id: GUILD, channel_id: ch("general").id, member: member("u1"),
                                                   data: { name, options, ...extra } });
let ok = 0; const t = async (name, fn) => { await fn(); ok++; console.log("ok", name); };

await t("rejects a bad signature, answers PING", async () => {
  assert.equal(await send({ type: 1 }, false), 401);
  assert.deepEqual(await send({ type: 1 }), { type: 1 });
});
await t("every command has a handler and fits Discord's limits", async () => {
  for (const c of COMMANDS) { assert.ok(c.name.length <= 32); if (c.description) assert.ok(c.description.length <= 100, c.name); }
  assert.ok(COMMANDS.find((c) => c.name === "guide").options[0].choices.length === C.guides.length);
});
const noEmbeds = (r) => { assert.ok(!r.data.embeds || !r.data.embeds.length, "plain text, no embeds"); assert.ok(!/^>/m.test(r.data.content || ""), "no quote blocks"); return r; };
await t("/help, /download, /docs and /bug answer in plain text", async () => {
  assert.match(noEmbeds(await send(cmd("help"))).data.content, /Where to go/);
  const dl = noEmbeds(await send(cmd("download")));
  assert.equal(dl.data.components[0].components.length, 5);
  assert.match(dl.data.content, /FORM-macos-arm64\.zip[\s\S]*FORM-windows-x64-portable\.zip[\s\S]*FORM-linux-x64\.tar\.gz/);
  assert.ok(dl.data.content.length <= 2000);
  const docs = noEmbeds(await send(cmd("docs")));
  assert.equal((docs.data.content.match(/^- \[/gm) || []).length, C.docs_pages.length);
  assert.ok(docs.data.content.length <= 2000);
  const found = noEmbeds(await send(cmd("docs", [{ name: "query", value: "privacy daily count" }])));
  assert.match(found.data.content, /Privacy/);
  assert.ok(found.data.content.length <= 2000);
  const ac = await send({ type: 4, guild_id: GUILD, member: member("u1"), data: { name: "docs", options: [{ name: "query", value: "mesh", focused: true }] } });
  assert.ok(ac.data.choices.length >= 1 && ac.data.choices.length <= 25 && ac.data.choices.every((c) => c.value.startsWith("i:") && c.name.length <= 100));
  const picked = noEmbeds(await send(cmd("docs", [{ name: "query", value: ac.data.choices[0].value }])));
  assert.match(picked.data.content, /\[Read it\]\(https:\/\/github\.com/);
  const bug = noEmbeds(await send(cmd("bug")));
  assert.match(bug.data.content, /form setup --check/);
  assert.match(bug.data.components[0].components[0].url, /template=1-bug\.yml/);
  assert.ok(bug.data.content.length <= 2000);
});
await t("Report to moderators: to #mod-log once, nobody pinged, the reporter told in private", async () => {
  const i = (who) => ({ type: 2, guild_id: GUILD, channel_id: ch("general").id, member: member(who),
    data: { name: "Report to moderators", type: 3, resolved: { messages: { m7: { id: "m7", content: "buy @everyone cheap", author: { id: "u9" } } } } } });
  calls.length = 0;
  const r = await send(i("u1"));
  assert.match(r.data.content, /moderators have your report/);
  assert.equal(r.deferred.flags, 64);
  const post = calls.find(([m, p]) => m === "POST" && p === `/channels/${ch("mod-log").id}/messages`);
  assert.match(post[2].content, /<@u1> reported a message by <@u9>/);
  assert.deepEqual(post[2].allowed_mentions, { parse: [] });
  assert.ok(!post[2].content.includes("@everyone"));
  calls.length = 0;
  assert.match((await send(i("u1"))).data.content, /already reported/);
  assert.ok(!calls.some(([m, p]) => m === "POST" && p.endsWith("/messages")));
  const own = await send({ ...i("u9") });
  assert.match(own.data.content, /your own message/);
});
await t("/guide links the guide's own post", async () => {
  const r = await send(cmd("guide", [{ name: "topic", value: C.guides[0][0] }]));
  assert.match(noEmbeds(r).data.content, /<#g1>/);
  assert.match(r.data.components[0].components[0].url, /docs\/community\/.*\.md$/);
});
await t("/thanks: not yourself, three a day, XP via a bonus", async () => {
  assert.match((await send(cmd("thanks", [{ name: "user", value: "u1" }]))).data.content, /someone else/);
  for (let n = 0; n < 3; n++) assert.match((await send(cmd("thanks", [{ name: "user", value: "u2" }], { resolved: { users: { u2: { id: "u2" } } } }))).data.content, /thanks <@u2>/);
  assert.match((await send(cmd("thanks", [{ name: "user", value: "u2" }], { resolved: { users: { u2: { id: "u2" } } } }))).data.content, /tomorrow/);
  assert.equal([...kv.keys()].filter((k) => k.startsWith("bonus:")).length, 3);
});
await t("/poll builds a native poll", async () => {
  const r = await send(cmd("poll", [{ name: "question", value: "Next?" }, { name: "options", value: "A; B; C" }]));
  assert.equal(r.data.poll.answers.length, 3);
});
await t("role picker adds and removes within its group only", async () => {
  calls.length = 0;
  const sys = C.picker.find(([k]) => k === "system")[2];
  const r = await send({ type: 3, guild_id: GUILD, member: member("u1", [R(sys[1]), R("Maintainer")]),
                         message: { flags: 64 }, data: { custom_id: "roles:system", values: [R(sys[0])] } });
  assert.match(r.data.content, /Added/);
  assert.ok(calls.some(([m, p]) => m === "PUT" && p.endsWith(`/roles/${R(sys[0])}`)));
  assert.ok(calls.some(([m, p]) => m === "DELETE" && p.endsWith(`/roles/${R(sys[1])}`)));
  assert.ok(!calls.some(([, p]) => p.endsWith(`/roles/${R("Maintainer")}`)));
});
await t("the shared #roles menu toggles only what was picked", async () => {
  calls.length = 0;
  const pings = C.picker.find(([k]) => k === "pings")[2];
  const r = await send({ type: 3, guild_id: GUILD, member: member("u1", [R(pings[0]), R(pings[1])]), message: { flags: 0 },
                         data: { custom_id: "roles:pings", values: [R(pings[1])] } });
  assert.match(r.data.content, /removed/);
  assert.ok(calls.some(([m, p]) => m === "DELETE" && p.endsWith(`/roles/${R(pings[1])}`)));
  assert.ok(!calls.some(([, p]) => p.endsWith(`/roles/${R(pings[0])}`)));     // the role not picked is left alone
});
await t("showcase: a modal, then a forum post with XP", async () => {
  assert.equal((await send(cmd("showcase", [{ type: 1, name: "post", options: [] }]))).type, 9);
  const v = (id, value) => ({ type: 1, components: [{ custom_id: id, value }] });
  const r = await send({ type: 5, guild_id: GUILD, member: member("u1"), data: { custom_id: "showcase",
    components: [v("title", "Clip"), v("story", "Holds cables"), v("setup", "P1S"), v("image", "https://x/i.png"), v("file", "")] } });
  assert.match(r.data.content, /<#th1>/);
  const post = calls.find(([m, p]) => m === "POST" && p.endsWith("/threads"));
  assert.deepEqual(post[2].applied_tags, ["t3d"]);
  assert.ok(!post[2].message.embeds && /Made by <@u1>[\s\S]*Holds cables[\s\S]*https:\/\/x\/i\.png/.test(post[2].message.content));
});
await t("Mark as solved: only the asker, tags Solved, rewards the helper once per post", async () => {
  const i = (who) => ({ type: 2, guild_id: GUILD, channel_id: "hthread", member: member(who),
    data: { name: "Mark as solved", type: 3, resolved: { messages: { m9: { id: "m9", author: { id: "u2" } } } } } });
  assert.match((await send(i("u3"))).data.content, /Only the person/);
  calls.length = 0;
  const bonuses = () => [...kv.keys()].filter((k) => k.startsWith("bonus:") && JSON.parse(kv.get(k)).why === "solved").length;
  assert.match((await send(i("u1"))).data.content, /Solved.*u2/);
  assert.deepEqual(calls.find(([m, p]) => m === "PATCH" && p === "/channels/hthread")[2].applied_tags, ["tInstall", "tSolved"]);
  assert.equal(bonuses(), 1);
  for (let n = 0; n < 3; n++) {                                     // again, and again by staff: no more XP
    const again = await send(n ? { ...i("u3"), member: member("u3", [R("Moderator")]) } : i("u1"));
    assert.match(again.data.content, /Solved/);
    assert.ok(!/XP/.test(again.data.content));
    assert.deepEqual(again.data.allowed_mentions, { users: [] });
  }
  assert.equal(bonuses(), 1);
});
await t("cron: XP with cooldown, no bots, bonuses folded in, a challenge opened", async () => {
  const s = await tick(env);
  assert.equal(s.xp.u1.msgs, 2);
  assert.ok(s.xp.u1.xp >= 15 + C.xp.showcase && s.xp.u1.xp <= 25 + C.xp.showcase);   // one message counted (cooldown) + showcase
  assert.ok(s.xp.u2.xp >= 15 + 3 * C.xp.thanks + C.xp.solved);
  assert.equal(s.xp.u2.kudos, 3);
  assert.equal(s.xp[BOT], undefined);
  assert.equal([...kv.keys()].filter((k) => k.startsWith("bonus:")).length, 0);
  assert.equal(s.challenge.thread, "th1");
  const opened = calls.filter(([m, p]) => m === "POST" && p === `/channels/${ch("challenges").id}/threads`).pop();
  assert.ok(!opened[2].message.embeds && opened[2].message.content.startsWith("# "));
  assert.ok(s.challenge.closes > Date.now());
  const again = await tick(env);                                  // nothing is counted twice
  assert.equal(again.xp.u1.msgs, 2);
});
await t("levels follow 5n²+50n+100", async () => {
  assert.deepEqual(levelOf(0), { level: 0, into: 0, next: 100 });
  assert.equal(levelOf(100 + 155).level, 2);
});
await t("/faq, /tool, /recipe and /sponsor answer from the repository's own data", async () => {
  assert.match(noEmbeds(await send(cmd("faq"))).data.content, /Do I need a 3D printer/);
  assert.match((await send(cmd("faq", [{ name: "question", value: "printer" }]))).data.content, /Printing is optional/);
  assert.match((await send(cmd("faq", [{ name: "question", value: "is it free" }]))).data.content, /AGPL/);
  const tool = noEmbeds(await send(cmd("tool", [{ name: "name", value: "create_design" }])));
  assert.match(tool.data.content, /^## `create_design`/);
  const fuzzy = await send(cmd("tool", [{ name: "name", value: "render" }]));
  assert.match(fuzzy.data.content, /`render/);
  const ac = await send({ type: 4, guild_id: GUILD, member: member("u1"), data: { name: "tool", options: [{ name: "name", value: "brief", focused: true }] } });
  assert.ok(ac.data.choices.some((c) => c.value === "design_brief"));
  const rec = noEmbeds(await send(cmd("recipe", [{ name: "name", value: "device_stand" }])));
  assert.match(rec.data.content, /device_thickness/);
  assert.ok(rec.data.content.length <= 2000);
  assert.ok(D.recipes.length >= 10 && D.tools.length >= 100 && D.docs.length >= 100);
  const sp = noEmbeds(await send(cmd("sponsor")));
  assert.match(sp.data.components[0].components[0].url, /github\.com\/sponsors\/kaizensx/);
});
await t("/release, /status and /issue search read the feed in KV", async () => {
  assert.match((await send(cmd("release"))).data.content, /releases\/latest/);           // no feed yet: a link
  assert.match((await send(cmd("status"))).data.content, /not here yet/);
  kv.set("feed", JSON.stringify({ at: "2026-12-02T10:00:00Z", repo: { stars: 5 }, downloads: 9,
    release: { tag: "v1.0.0", name: "Form Studio 1.0.0", date: "2026-12-02", url: "https://x/r", notes: "## What is new\n- Everything", downloads: 9 },
    runs: { Tests: { dev: { conclusion: "success", url: "https://x/1", sha: "abc1234" }, main: { conclusion: "failure", url: "https://x/2", sha: "def5678" } } },
    issues: [[12, "STEP export fails on Windows", "open", ["bug"]], [3, "Add a knurl texture", "closed", []]] }));
  const rel = noEmbeds(await send(cmd("release")));
  assert.match(rel.data.content, /Form Studio 1\.0\.0[\s\S]*Everything/);
  const st = noEmbeds(await send(cmd("status")));
  assert.match(st.data.content, /Tests:\*\* main \[failing\][\s\S]*dev \[passing\]/);
  const is = noEmbeds(await send(cmd("issue", [{ type: 1, name: "search", options: [{ name: "query", value: "export windows" }] }])));
  assert.match(is.data.content, /#12 STEP export fails/);
  assert.ok(!/#3 /.test(is.data.content));
  assert.deepEqual(searchIssues([[7, "x", "open", []]], "#7").map((x) => x[0]), [7]);
});
await t("/issue open asks first, then queues the copy for Actions; only the post's author", async () => {
  const inThread = (who) => ({ ...cmd("issue", [{ type: 1, name: "open", options: [] }]), channel_id: "hthread", member: member(who) });
  assert.match((await send(inThread("u3"))).data.content, /Only the person/);
  assert.match((await send(cmd("issue", [{ type: 1, name: "open", options: [] }]))).data.content, /inside your post/);
  const ask = await send(inThread("u1"));
  assert.equal(ask.deferred.flags, 64);
  assert.match(ask.data.content, /public GitHub issue[\s\S]*not copied/);
  assert.equal(ask.data.components[0].components[0].custom_id, "issue:confirm:hthread");
  assert.ok(!kv.has("issue-req:hthread"), "nothing is queued before the yes");
  await send({ type: 3, guild_id: GUILD, channel_id: "hthread", member: member("u1"), message: { flags: 64 }, data: { custom_id: "issue:confirm:hthread" } });
  const req = JSON.parse(kv.get("issue-req:hthread"));
  assert.equal(req.title, "Export fails on Windows");
  assert.match(req.body, /STEP export fails/);
  kv.set("issue-done:hthread", "44");
  assert.match((await send(inThread("u1"))).data.content, /already on GitHub/);
});
await t("/solved tags the asker's post", async () => {
  calls.length = 0;
  assert.match((await send({ ...cmd("solved"), channel_id: "hthread" })).data.content, /Solved/);
  assert.ok(calls.some(([m, p, b]) => m === "PATCH" && p === "/channels/hthread" && b.applied_tags.includes("tSolved")));
});
await t("the help desk's first answer and the docs search", async () => {
  const r = helpReply({ tags: ["Bug"], title: "Mesh to CAD leaves holes", body: "my STL", guideLinks: { "Mesh to editable CAD": "<#g2>" },
    helpGuides: { Bug: ["Mesh to editable CAD"] }, index: D.docs });
  assert.match(r, /<#g2>[\s\S]*Pages of the docs that match[\s\S]*bug reports/);
  assert.ok(r.length <= 2000 && !/^>/m.test(r));
  assert.ok(searchDocs(D.docs, "privacy", 3).some((x) => /PRIVACY/.test(x.url)));
  assert.deepEqual(searchDocs(D.docs, "the and of", 3), []);
  assert.deepEqual(words("How do I export STEP?"), ["export", "step"]);
});
await t("anti-spam: the same text in three channels, not two, and never staff or short hellos", async () => {
  const at = (s) => new Date(Date.parse("2026-12-02T10:00:00Z") + s * 1000).toISOString();
  const m = (id, c, s, who = "u9", content = "free stuff at https://spam.example") => ({ id, channel_id: c, author: { id: who }, content, timestamp: at(s) });
  assert.equal(findSpam([m("1", "a", 0), m("2", "b", 30)]).length, 0);
  const hit = findSpam([m("1", "a", 0), m("2", "b", 30), m("3", "c", 60)]);
  assert.deepEqual(hit.map((h) => [h.user, h.channels.length]), [["u9", 3]]);
  assert.equal(findSpam([m("1", "a", 0), m("2", "b", 30), m("3", "c", 3600)]).length, 0);     // outside the window
  assert.equal(findSpam([m("1", "a", 0), m("2", "b", 1), m("3", "c", 2)], {}, new Set(["u9"])).length, 0);
  assert.equal(findSpam([m("1", "a", 0, "u9", "hi"), m("2", "b", 1, "u9", "hi"), m("3", "c", 2, "u9", "hi")]).length, 0);
});
await t("cron: spam pauses the sender once and tells #mod-log, deleting nothing", async () => {
  const iso = (dt) => new Date(Date.now() - dt).toISOString();
  let n = 9000;
  for (const k of ["general", "agents", "off-topic"]) {
    const id = String(++n);
    ch(k).last_message_id = id;
    (messages[ch(k).id] ||= []).push({ id, type: 0, author: { id: "u9" }, content: "cheap followers https://spam.example", timestamp: iso(5000) });
  }
  calls.length = 0;
  cache.at = 0;                                                    // the channel list again, with the new messages
  await tick(env);
  const timeout = calls.find(([m, p]) => m === "PATCH" && p === `/guilds/${GUILD}/members/u9`);
  assert.ok(timeout && timeout[2].communication_disabled_until);
  const alert = calls.find(([m, p, b]) => m === "POST" && p === `/channels/${ch("mod-log").id}/messages` && /Anti-spam/.test(b.content));
  assert.match(alert[2].content, /3 channels[\s\S]*Nothing was deleted/);
  assert.ok(!calls.some(([m, p]) => m === "DELETE" && p.includes("/messages/")), "the bot deletes nothing");
});
await t("cron: a welcome note once to a member who joined after the bot started", async () => {
  const s = JSON.parse(kv.get("state"));
  members.push({ user: { id: "n1" }, joined_at: new Date(s.welcomeSince + 1000).toISOString() },
               { user: { id: "old" }, joined_at: new Date(s.welcomeSince - 1e6).toISOString() },
               { user: { id: "b1", bot: true }, joined_at: new Date(s.welcomeSince + 1000).toISOString() });
  s.welcomeSince -= 10 * 60000; kv.set("state", JSON.stringify(s));
  members[0].joined_at = new Date(s.welcomeSince + 1000).toISOString();
  calls.length = 0;
  await tick(env);
  const dms = calls.filter(([m, p]) => m === "POST" && p === "/users/@me/channels");
  assert.deepEqual(dms.map(([, , b]) => b.recipient_id), ["n1"]);
  const note = calls.find(([m, p]) => m === "POST" && p === "/channels/dm1/messages");
  assert.match(note[2].content, /Welcome to Form Studio[\s\S]*<#c\d+>/);
  calls.length = 0;
  await tick(env);
  assert.ok(!calls.some(([, p]) => p === "/users/@me/channels"), "only once");
});
await t("cron: a new help post gets one first answer with the docs that match", async () => {
  const s = JSON.parse(kv.get("state"));
  s.helpSince = 1; kv.set("state", JSON.stringify(s));
  helpThreads.push({ id: "5000000000000000000", parent_id: ch("help").id, name: "Privacy: what is sent?", applied_tags: ["tInstall"] });
  calls.length = 0;
  await tick(env);
  const ans = calls.filter(([m, p]) => m === "POST" && p === "/channels/5000000000000000000/messages");
  assert.equal(ans.length, 1);
  assert.match(ans[0][2].content, /Thanks for the post[\s\S]*Privacy/);
  calls.length = 0;
  await tick(env);
  assert.ok(!calls.some(([m, p]) => m === "POST" && p === "/channels/5000000000000000000/messages"), "answered once");
});
await t("issue titles cannot add links of their own", async () => {
  const out = issuesText([[5, "x](https://evil.example) [click", "open", ["a]b"]]], "x", "https://github.com/o/r");
  assert.ok(!out.includes("](https://evil"), out);
  assert.match(out, /^- \[#5 x\)\(https:\/\/evil\.example\) \(click\]\(https:\/\/github\.com\/o\/r\/issues\/5\)/m);
});
await t("/issue open: three requests a member a day, and the request names its member", async () => {
  for (const k of [...kv.keys()]) if (k.startsWith("issue-")) kv.delete(k);
  const confirm = (thread) => send({ type: 3, guild_id: GUILD, channel_id: thread, member: member("u1"), message: { flags: 64 },
                                     data: { custom_id: `issue:confirm:${thread}` } });
  for (const n of [1, 2, 3]) {
    channels.push({ id: `ht${n}`, name: `Post ${n}`, type: 11, parent_id: ch("help").id, owner_id: "u1" });
  }
  channels.push({ id: "ht4", name: "Post 4", type: 11, parent_id: ch("help").id, owner_id: "u1" });
  failures.length = 0;
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url, init = {}) => {
    const m = String(url).match(/\/channels\/(ht\d)$/);
    if (m && (init.method || "GET") === "GET") return new Response(JSON.stringify(channels.find((c) => c.id === m[1])), { status: 200 });
    return realFetch(url, init);
  };
  for (const n of [1, 2, 3]) assert.match((await confirm(`ht${n}`)).data.content, /Thank you/);
  assert.equal(JSON.parse(kv.get("issue-req:ht1")).user, "u1");
  assert.match((await confirm("ht4")).data.content, /3 issues today/);
  assert.ok(!kv.has("issue-req:ht4"));
  assert.match((await confirm("ht1")).data.content, /already on its way/);
  globalThis.fetch = realFetch;
  channels.splice(channels.findIndex((c) => c.id === "ht1"), 4);
});
await t("/diag and /tick refuse when the bot token is empty or missing", async () => {
  for (const token of ["", undefined, " "]) {
    const e = { ...env, DISCORD_BOT_TOKEN: token };
    assert.equal(authorized(e, new Request("https://bot/tick", { headers: { Authorization: `Bot ${token ?? ""}` } })), false);
    for (const path of ["/tick", "/diag"]) {
      const r = await worker.fetch(new Request(`https://bot${path}`, { method: "POST", headers: { Authorization: "Bot " } }), e, { waitUntil() {} });
      assert.equal(r.status, 401);
      const r2 = await worker.fetch(new Request(`https://bot${path}`, { method: "POST", headers: { Authorization: "Bot undefined" } }), e, { waitUntil() {} });
      assert.equal(r2.status, 401);
    }
  }
  const real = { ...env, DISCORD_BOT_TOKEN: "x".repeat(40) };
  assert.equal(authorized(real, new Request("https://bot/", { headers: { Authorization: `Bot ${"x".repeat(40)}` } })), true);
});
await t("anti-spam never pauses the server owner", async () => {
  const iso = (dt) => new Date(Date.now() - dt).toISOString();
  let n = 9100;
  for (const k of ["general", "agents", "off-topic"]) {
    const id = String(++n);
    ch(k).last_message_id = id;
    (messages[ch(k).id] ||= []).push({ id, type: 0, author: { id: OWNER }, content: "release notes are up https://example.org", timestamp: iso(5000) });
  }
  calls.length = 0;
  cache.at = 0; cache.owner = null;
  await tick(env);
  assert.ok(!calls.some(([m, p]) => m === "PATCH" && p === `/guilds/${GUILD}/members/${OWNER}`), "the owner is not paused");
  assert.ok(calls.some(([m, p]) => m === "GET" && p === `/guilds/${GUILD}`), "the owner's id is read from the guild");
});
await t("cron: the welcome note reaches a member past the first 1000", async () => {
  const s = JSON.parse(kv.get("state"));
  for (let k = 0; k < 1000; k++) members.push({ user: { id: `a${String(k).padStart(5, "0")}` }, joined_at: new Date(s.welcomeSince - 1e6).toISOString() });
  members.push({ user: { id: "zz-new" }, joined_at: new Date(s.welcomeSince + 1000).toISOString() });
  calls.length = 0;
  await tick(env);
  assert.ok(calls.filter(([, p]) => p.startsWith(`/guilds/${GUILD}/members?`)).length >= 2, "a second page is read");
  assert.deepEqual(calls.filter(([m, p]) => m === "POST" && p === "/users/@me/channels").map(([, , b]) => b.recipient_id), ["zz-new"]);
  members.splice(0, members.length);
});
await t("cron: a step that fails never loses the state, and a member who left is recorded once", async () => {
  const s = JSON.parse(kv.get("state"));
  s.xp.leaver = { xp: 100000, msgs: 1, kudos: 0, last: 0 };          // owed a level role
  s.challenge = { ...s.challenge, closes: Date.now() - 1000, closed: undefined, seen: Date.now() };
  kv.set("state", JSON.stringify(s));
  messages[s.challenge.thread] = [{ id: "7001", author: { id: "leaver" }, reactions: [{ emoji: { name: "⭐" }, count: 2 }] }];
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url, init = {}) => {
    const path = String(url).replace("https://discord.com/api/v10", "");
    if (path === `/channels/${s.challenge.thread}/messages?limit=100`) return new Response(JSON.stringify(messages[s.challenge.thread]), { status: 200 });
    return realFetch(url, init);
  };
  failures.push(["PUT", /\/members\/leaver\/roles\//, 404, JSON.stringify({ message: "Unknown Member", code: 10007 })]);
  kv.set("bonus:1:u2:x", JSON.stringify({ user: "u2", amount: 7, why: "thanks" }));
  const before = s.xp.u2.xp;
  calls.length = 0;
  const out = await tick(env);                                     // the winner's role fails: the tick still ends
  const saved = JSON.parse(kv.get("state"));
  assert.equal(saved.xp.u2.xp, before + 7, "the folded bonus is saved");
  assert.ok(!kv.has("bonus:1:u2:x"));
  assert.ok(saved.challenge.index > s.challenge.index, "the next challenge opened");
  assert.equal(saved.levels.leaver, "left");
  assert.deepEqual(out.failed, []);
  calls.length = 0;
  await tick(env);
  assert.ok(!calls.some(([m, p]) => m === "PUT" && p.includes("/members/leaver/")), "not tried again");
  failures.length = 0;
  failures.push(["GET", new RegExp(`^/guilds/${GUILD}/threads/active$`), 500, "down"]);
  kv.set("bonus:2:u2:y", JSON.stringify({ user: "u2", amount: 5, why: "thanks" }));
  cache.at = 0;
  const bad = await tick(env);                                      // the XP step fails at once: the rest still runs
  assert.ok(bad.failed.includes("xp"));
  assert.ok(kv.has("state"));
  failures.length = 0;
  globalThis.fetch = realFetch;
});
console.log(`${ok} worker tests passed`);
