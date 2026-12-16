// Talk: chat with the agent chosen in Form Studio (Claude, Codex, Gemini, a local model…) inside the bench, and a live feed of what any agent is doing to your designs.
import { S, A, h, api, toast, hasDraft, head } from './core.js';

const $ = id => document.getElementById(id);
const T = {
  open: localStorage.getItem('form.talk') !== '0',
  session: localStorage.getItem('form.session') || null,
  job: null, next: 0, items: [], busy: false, actTs: Date.now() / 1000, tools: {},
};
const VIEW = { iso: 'iso', sheet: 'iso', front: 'front', back: 'back', iso_back: 'back', left: 'side', right: 'side', top: 'top', bottom: 'under' };
const IDEAS = [
  'Design a case for a Raspberry Pi 5 with a snap-on lid',
  'Make me a Gridfinity bin 3×1 for screwdrivers',
  'The lightest wall hook that holds 5 kg safely',
  'A headphone stand that fits my desk edge',
];
const md = s => {
  const esc = s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  return esc
    .replace(/```[\s\S]*?```/g, m => `<pre>${m.slice(3, -3).replace(/^\w*\n/, '')}</pre>`)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/^\s*[-*] (.*)$/gm, '<li>$1</li>')
    .replace(/(<li>[\s\S]*?<\/li>)(?!\s*<li>)/g, '<ul>$1</ul>')
    .replace(/\n{2,}/g, '<br><br>').replace(/\n/g, '<br>');
};

export function initTalk(viewer) {
  T.viewer = viewer;
  document.body.classList.toggle('talk-open', T.open);
  $('talk-toggle').onclick = () => {
    T.open = !T.open;
    localStorage.setItem('form.talk', T.open ? '1' : '0');
    document.body.classList.toggle('talk-open', T.open);
    window.dispatchEvent(new Event('resize'));
    renderTalk();
  };
  renderTalk();
  setInterval(pollActivity, 1200);
}

function chatInfo() { return (S.studio && S.studio.chat) || { available: false }; }
// The agent that answers here, by its own name: the one running this message, else the default chosen in Form Studio
// (form/chat.py status). Never a fixed "Claude": the page said Claude while Gemini answered (owner feedback 12-05).
function agentRow(id) { return (chatInfo().agents || []).find(a => a.id === id) || null; }
export function agentNow() {
  const c = chatInfo(), id = T.agent || (c.default && c.default.agent) || '';
  const row = agentRow(id);
  const label = (row && row.label) || (c.available ? c.label : '') || 'Agent';
  const model = T.model || (row && (row.resolved_model || row.model)) || c.model || '';
  return { id, label, model, ready: !!(row ? row.available : c.available) };
}

export function renderTalk() {
  const c = chatInfo();
  $('talk-toggle').classList.toggle('on', T.open);
  const ag = agentNow();
  $('talk-toggle').replaceChildren(h('span.dot', { class: T.busy ? 'busy' : (c.available && ag.ready ? '' : 'off') }), ag.label);
  $('talk-toggle').title = 'Chat with ' + ag.label;
  $('talk').setAttribute('aria-label', 'Chat with ' + ag.label);
  if (!T.open) return;
  const last = T.items[T.items.length - 1];
  const waiting = T.busy && !(last && last.t === 'tool' && !T.tools[last.id]);
  const feed = h('div.feed', { id: 'feed' }, T.items.length ? T.items.map(item) : intro(c),
    waiting ? h('div.thinking', null, h('i'), h('i'), h('i'), ' ' + liveText()) : null);
  const input = h('textarea', {
    id: 'talk-in', rows: 3, disabled: !c.available,
    placeholder: c.available ? (S.pid ? `Ask about ${S.data?.project.name || 'this design'}, or describe something new…` : 'Describe what you want to print…') : c.note,
    onkeydown: e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(input.value); } },
  });
  $('talk').replaceChildren(
    h('div.talk-head', null,
      h('span.cap', null, ag.label), h('span.fine', null, c.available ? `${ag.model ? ag.model + ' · ' : ''}your account${c.web ? ' · web lookup on' : ''}` : 'unavailable'),
      h('span', { style: 'flex:1' }),
      T.busy ? h('button.btn.quiet', { onclick: stop }, 'Stop') : null,
      h('button.btn.quiet', { title: 'Start a fresh conversation', onclick: () => { T.session = null; localStorage.removeItem('form.session'); T.items = []; renderTalk(); } }, 'New chat')),
    feed,
    h('div.talk-foot', null, input,
      h('div.btns', null,
        h('span.fine', null, T.busy ? ag.label + ' is working. Watch the model change on the right.' : 'Enter to send · Shift+Enter for a new line'),
        h('span.send', null, planRing(),
          h('button.btn', { disabled: T.busy || !c.available, onclick: () => send(input.value) }, T.busy ? 'Working…' : 'Send')))));
  feed.scrollTop = feed.scrollHeight;
}

function liveText() {
  const L = T.live;
  if (!L) return agentNow().label + ' is thinking…';
  if (L.kind === 'tool') return L.name === 'create_design' || L.name === 'update_design'
    ? `Writing design code… ${(L.chars / 1000).toFixed(1)} kB` : `Preparing ${L.name}…`;
  if (L.kind === 'text') return L.text ? L.text.slice(-140) : 'Writing…';
  if (L.kind === 'thinking') return `Thinking… (${(L.chars / 1000).toFixed(1)} kB)`;
  return 'Working…';
}

function intro(c) {
  return [h('div.intro', null,
    h('h3', null, 'Describe the part you need.'),
    h('p', null, agentNow().label + ' designs it in the CAD kernel. You watch it appear here, with checks, fit and a real slice. Nothing prints or uploads.'),
    c.available ? h('div.ideas', null, IDEAS.map(t => h('button.idea', { onclick: () => send(t) }, t))) : h('div.note.amber', null, c.note))];
}

// the plan's usage as a ring by Send, from the newest reply: the windows its agent reported (form/agents/limits.py:
// Claude Code, Codex), filled by the fullest, or, for any agent, a usage limit it hit in that reply
function planRing() {
  let l = null;
  for (let i = T.items.length - 1; i >= 0 && !l; i--) {
    const e = T.items[i];
    if (e.t === 'error' && e.kind === 'usage_limit') l = { reached: e.again || '' };
    else if (e.t === 'end') {
      l = e.limits || null;
      for (let j = i - 1; !l && j >= 0 && T.items[j].t !== 'user'; j--)
        if (T.items[j].t === 'error' && T.items[j].kind === 'usage_limit') l = { reached: T.items[j].again || '' };
      break;
    }
  }
  if (!l) return null;
  const used = 'reached' in l ? 1 : Math.min(1, Math.max(...Object.values(l).map(w => w.used || 0)));
  return h('span.planring', { title: limitsText(l), class: used >= 0.8 ? 'high' : null, style: `--p:${Math.round(used * 100)}` });
}

// "Plan usage\n49% of 5 h, resets 14:30\n88% of week, resets Fri 09:00", or the limit that was hit
function limitsText(l) {
  if ('reached' in l) return 'Usage limit reached\nIt can work again ' + (l.reached || 'once the limit resets');
  const names = { five_hour: '5 h', seven_day: 'week' };
  return 'Plan usage\n' + Object.entries(l).map(([k, w]) => {
    const r = w.resets_at ? new Date(w.resets_at * 1000) : null;
    const when = !r ? '' : ', resets ' + r.toLocaleString([], r.toDateString() === new Date().toDateString()
      ? { hour: '2-digit', minute: '2-digit' } : { weekday: 'short', hour: '2-digit', minute: '2-digit' });
    return `${Math.round(w.used * 100)}% of ${names[k] || k.replace(/_/g, ' ')}${when}`;
  }).join('\n');
}

function item(it) {
  if (it.t === 'user') return h('div.msg.you', null, it.text);
  if (it.t === 'text') { const d = h('div.msg.ai'); d.innerHTML = md(it.text); return d; }
  if (it.t === 'tool') {
    const r = T.tools[it.id];
    return h('div.toolrow', { class: r ? (r.ok ? 'ok' : 'bad') : 'run', title: (it.input || '') + (r && r.text ? '\n\n' + r.text : '') },
      h('span.k', null, it.name), h('span.v', null, it.input || ''),
      h('span.s', null, r ? (r.ok ? (r.image ? 'looked' : 'done') : 'error') : '…'));
  }
  if (it.t === 'act') return h('div.actrow', null, h('b', null, it.by), ' ', it.text);
  if (it.t === 'end') return h('div.endrow', null, `${it.turns || ''} steps · $${(it.cost_usd || 0).toFixed(2)}${it.model ? ' · ' + it.model : ''}`);
  if (it.t === 'error') return h('div.note.red', null, it.text);
  return null;
}

async function send(text) {
  text = (text || '').trim();
  if (!text || T.busy) return;
  T.busy = true;
  T.items.push({ t: 'user', text });
  renderTalk();
  try {
    const r = await api('/chat', { message: text, project: S.pid, session: T.session });
    T.job = r.id; T.next = 1;
    poll();
  } catch (e) { T.busy = false; T.items.push({ t: 'error', text: e.message }); renderTalk(); }
}

async function poll() {
  if (!T.job) return;
  let r;
  try { r = await api(`/chat/${T.job}?from=${T.next}`); } catch { setTimeout(poll, 1500); return; }
  for (const ev of r.events) {
    if (ev.t === 'result') T.tools[ev.id] = ev; else if (ev.t !== 'start') T.items.push(ev);
  }
  T.next = r.next;
  T.live = r.live;
  if (r.agent) T.agent = r.agent;
  if (r.model) T.model = r.model;
  if (r.session) { T.session = r.session; localStorage.setItem('form.session', r.session); }
  if (r.state === 'running') { renderTalk(); setTimeout(poll, 700); return; }
  T.busy = false; T.job = null;
  if (r.state === 'failed') T.items.push({ t: 'error', text: r.error || agentNow().label + ' stopped with an error.' });
  renderTalk();
  await A.reloadStudio();
  if (S.pid) await A.refresh(true);
}

async function stop() { if (T.job) await api(`/chat/${T.job}/stop`, {}); }

// ── follow agents: Claude here, Claude Code, Codex, CLI — anything that writes the activity log ──
async function pollActivity() {
  if (document.hidden) return;
  let r;
  try { r = await api('/activity?since=' + T.actTs); } catch { return; }
  for (const ev of r.events) {
    T.actTs = Math.max(T.actTs, ev.ts);
    if (ev.by === 'you') continue;
    if (!T.busy) { T.items.push({ t: 'act', by: ev.by, text: ev.text }); if (T.open) renderTalk(); }
    await follow(ev);
  }
}

// Each page keeps its own design: an agent working on another design (a second concept, a new project) never takes
// this page over. It is named once with a link that opens it in a page of its own, so two designs can be looked at
// side by side (owner feedback 12-05: two pages opened for two concepts and one overwrote the other). Only a page
// with no design open yet follows the agent to the design it makes.
const named = new Set();
async function follow(ev) {
  if (!ev.project) return;
  if (ev.project !== S.pid && ['commit', 'draft', 'look', 'search'].includes(ev.kind)) {
    if (!S.pid) {
      await A.reloadStudio();
      await A.open(ev.project);
      toast(`Following ${ev.by}`, ev.text);
      return;
    }
    if (named.has(ev.project)) return;
    named.add(ev.project);
    await A.reloadStudio();
    const row = (S.studio.projects || []).find(p => p.id === ev.project);
    toast(h('span', null, `${ev.by} is working on ${row ? row.name : 'another design'}. `,
      h('a', { href: `${location.pathname}#p=${encodeURIComponent(ev.project)}`, target: '_blank', rel: 'noopener', class: 'follow-link' }, 'Open it in a new page')),
      'This page stays on its own design.');
    return;
  }
  if (ev.project !== S.pid) return;
  const userDraft = hasDraft() && !S.draft.agent;
  if (ev.kind === 'commit') {
    if (S.draft.agent) A.discard();
    await A.refresh(true);
  } else if (ev.values && Object.keys(ev.values).length && !userDraft) {
    A.loadDraft({ ...head().values, ...ev.values });
    S.draft.agent = ev.by;
    S.draft.origin = 'agent:' + ev.by;
  } else if (userDraft && ev.values) {
    toast(`${ev.by} is trying a change`, 'Your own draft is kept; discard it to watch.');
  }
  if (ev.kind === 'look' && ev.view && VIEW[ev.view]) T.viewer.setView(VIEW[ev.view]);
  if (ev.kind === 'look' && ev.highlight) A.select(ev.highlight);
}
