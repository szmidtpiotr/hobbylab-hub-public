/* The chat panel (stage 2, P2.1-P2.7).
 *
 * A round button on every screen opens a panel with the conversation. The
 * button and the panel live in their own host element in <body>, outside
 * #app / #view / #sheet, so hub.js's full redraws never touch them: the typed
 * text, the scroll position and a streaming answer survive navigation and any
 * render(). The panel paints its own parts (header, message list, status
 * line, composer, footer) and its actions return false, so the global click
 * dispatcher never redraws the page for them.
 *
 * Wire format: docs of the contract in `bom_agent/web_chat*.py` (one JSON
 * object per line from POST .../messages). Nothing here is wrapped in
 * core.js `guarded()`: that would block every button on the page while an
 * answer streams.
 */

import {BASE} from './base.js';
import {esc, getJson, hooks, icon, secHead, send, state} from './core.js';
import {HM, dateTime, fixed, language, t} from './i18n.js';
import {activeFilters, workingList} from './find.js';
import {pj} from './projects.js';
import {MENUS, menuTrigger} from './menu.js';
import {collapse, fadeOut, play} from './fx.js';
import {answerFix, loadFixTotals, onFixesChanged, rowsHtml, sourceHtml, totals as fixTotals} from './fixes.js';

const CHAT_OPEN_KEY = 'hub2-chat-open';
const CHAT_CONV_KEY = 'hub2-chat-conversation';
const CHAT_DRAFT_KEY = 'hub2-chat-draft';
const API = '/api/chat';
const PHONE = '(max-width:700px)';
const MAX_BUTTONS = 40;
const POLL_MS = 2000;
// The words the model writes between double brackets: [[part:126]].
const LINK_TOKEN = /\[\[[^[\]\n]{1,80}\]\]/g;
const TIER_FAMILY = {fast: 'haiku', careful: 'sonnet', design: 'opus'};
const ERROR_TEXT = {auth: 'chat.err.auth', overloaded: 'chat.err.overloaded', rate: 'chat.err.rate'};
// Route names the screen chip knows a word for (chat.screen.<name>).
const GRIPS = ['n', 's', 'e', 'w', 'ne', 'nw', 'se', 'sw'];
const SCREENS = ['find', 'boxes', 'sort', 'projects', 'shopping', 'module', 'settings', 'welcome', 'assistant', 'history', 'recovery', 'manual', 'series', 'add', 'soon', 'notfound'];

const phone = () => Boolean(window.matchMedia?.(PHONE).matches);
const coarse = () => Boolean(window.matchMedia?.('(pointer: coarse)').matches);

const memory = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) {
    try {
      if (value == null || value === '') localStorage.removeItem(key); else localStorage.setItem(key, String(value));
    } catch { /* storage blocked or full: the chat works without it */ }
  },
};

const chat = {
  open: false,
  view: 'chat', // 'chat' | 'list'
  lang: '',
  info: null, // GET /api/chat/state
  convId: Number(memory.get(CHAT_CONV_KEY)) || null,
  messages: [],
  loaded: false,
  loading: false,
  list: null, // older conversations
  stream: null, // the answer being produced here: {text, tool, thinking, tier, model, proposals}
  busy: false,
  stopping: false,
  remoteBusy: false, // another device or tab is producing an answer
  controller: null,
  running: null,
  pollTimer: 0,
  draft: memory.get(CHAT_DRAFT_KEY) || '',
  noteDraft: '',
  note: false, // the input is in "note to this screen" mode
  noteBusy: false,
  // The part card's assistant jobs (stage 3B, P3.13): the chip row and the
  // "note for this job" mode of the input (`jobNote` = {job, partId, label}).
  offer: null, // {partId, chips: [{job, label, note}], focus}
  jobNote: null,
  jobDraft: '',
  jobBusy: false,
  jobParts: new Map(), // proposal id -> the part its job is for
  spend: null,
  unread: false,
  scrollTop: 0,
  stick: true,
  cardBusy: new Set(),
  cardNote: new Map(),
  seq: 0,
};

let host;
let fab;
let panel;
let log;
let convs;
let statusEl;
let offBox;
let composeBox;
let inRow;
let ta;
let sendBtn;
let stopBtn;
let ctxEl;
let noteMark;
let jobMark;
let chipsEl;
let noteBtn;
let spendEl;
let titleEl;
let streamFrame = 0;
let chipPending = false;

/* --- screen context ------------------------------------------------------- */

const route = () => (hooks.route ? hooks.route() : {name: 'find'});

function shellVersion() {
  const src = document.querySelector(`script[src*="${BASE}hub.js"]`)?.src || '';
  return new URL(src || location.href, location.href).searchParams.get('v') || '';
}

function heading() {
  const el = document.querySelector('#view h1, #view .h1, #view h2, #view .h2');
  return (el?.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 120);
}

/** Visible button labels of the page behind the panel (for a note to the screen). */
function visibleButtons() {
  const seen = new Set();
  const out = [];
  for (const root of ['#view', '#sheet']) {
    for (const el of document.querySelectorAll(`${root} .btn, ${root} button[data-act], ${root} a[data-act], ${root} a.btn`)) {
      if (!el.getClientRects().length || el.closest('[hidden]')) continue;
      const label = (el.getAttribute('aria-label') || el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 80);
      if (!label || seen.has(label)) continue;
      seen.add(label);
      out.push(label);
      if (out.length >= MAX_BUTTONS) return out;
    }
  }
  return out;
}

/** What the person is looking at, as the contract's Context. */
function context(withButtons = false) {
  const r = route();
  const peek = Number(state.peek) || null;
  const find = r.name === 'find' && state.snap ? (() => {
    const ids = workingList();
    return {
      q: state.q, cat: state.cat, list: state.list, mount: state.mount, pkg: state.pkg,
      count: ids ? ids.length : state.snap.parts.length, ids: ids ? ids.slice(0, 30) : [],
    };
  })() : null;
  // The Add screen and the bench camera: the thing, the order, the tab and the card that are open
  // (the routes carry the item only for #/add/item/N; the order is read from the address).
  const orders = location.hash.match(/^#\/add\/orders(?:\/(\d+))?/);
  const photo = r.name === 'module' && r.key === 'camera' ? String(r.sub || '').match(/^(?:photo|recovery)\/(Z\d+)$/) : null;
  const ctx = {
    route: location.hash || '#/find',
    name: r.name || '',
    item_id: r.name === 'add' && r.item ? r.item : null,
    order_id: orders && orders[1] ? Number(orders[1]) : null,
    add_tab: r.name === 'add' ? (orders ? 'orders' : 'daily') : '',
    proposal_id: state.sheet?.kind === 'prop-edit' ? Number(state.sheet.id) || null : null,
    photo: photo ? photo[1] : '',
    part_id: r.name === 'part' ? r.id : peek,
    box_id: r.name === 'box' ? r.id : null,
    project_id: ['project', 'pick', 'assembly'].includes(r.name) ? r.id : null,
    unit: r.name === 'unit' ? String(r.key || '') : '',
    find,
    sheet: state.sheet?.kind || (peek ? 'part-peek' : ''),
    lang: language(),
    version: shellVersion(),
    viewport: {w: window.innerWidth, h: window.innerHeight},
    title: heading(),
  };
  if (withButtons) ctx.buttons = visibleButtons();
  return ctx;
}

/** The small label of the context that goes with a message. */
function chipOf(ctx) {
  const row = ctx.part_id ? state.byId.get(ctx.part_id) : null;
  if (ctx.part_id) return `${t('chat.chip.part', {id: ctx.part_id})}${row?.lbl?.[0] ? ` · ${row.lbl[0]}` : ''}`;
  if (ctx.unit) return t('chat.chip.unit', {key: ctx.unit});
  if (ctx.box_id) return t('chat.chip.box', {code: state.boxById.get(ctx.box_id)?.code || `#${ctx.box_id}`});
  if (ctx.project_id) {
    const ref = pj.current?.id === ctx.project_id ? pj.current.ref : `#${ctx.project_id}`;
    if (ctx.name === 'pick') return t('chat.chip.pick', {ref});
    if (ctx.name === 'assembly') return t('chat.chip.assembly', {ref});
    return t('chat.chip.project', {ref});
  }
  if (ctx.item_id) return t('chat.chip.item', {id: ctx.item_id});
  if (ctx.order_id) return t('chat.chip.order', {id: ctx.order_id});
  if (ctx.photo) return t('chat.chip.photo', {id: ctx.photo});
  if (ctx.find) {
    const narrowed = ctx.find.q.trim() || activeFilters() > 0;
    if (!narrowed) return t('chat.chip.find_all');
    return `${t('chat.chip.find', {q: ctx.find.q.trim() || t('chat.chip.filters')})} · ${ctx.find.count}`;
  }
  return t('chat.chip.screen', {name: t(`chat.screen.${SCREENS.includes(ctx.name) ? ctx.name : 'other'}`)});
}

function refreshChip() {
  chipPending = false;
  if (!ctxEl || !chat.open) return;
  const text = chipOf(context());
  if (ctxEl.textContent !== text) ctxEl.textContent = text;
  ctxEl.title = t('chat.ctx_aria', {what: text});
  paintChips();
}

function scheduleChip() {
  if (!chat.open || chipPending) return;
  chipPending = true;
  // A frame is the usual moment; the timer is the net for a page whose frames are paused.
  requestAnimationFrame(refreshChip);
  setTimeout(() => { if (chipPending) refreshChip(); }, 150);
}

/* --- text ----------------------------------------------------------------- */

const plain = (text) => esc(text).replace(/\n/g, '<br>');

/** An error text the person can read: never raw JSON, a trace or something key-like. */
function humanize(text) {
  const s = String(text || '').trim();
  if (!s || s.length > 200 || /sk-[\w-]{6,}|traceback|^\s*[{[]|\bline \d+|\.(py|js):\d+/i.test(s)) return t('chat.err.api');
  return s;
}

function errorFor(code) {
  return t(ERROR_TEXT[code] || 'chat.err.api');
}

function chipHtml(link) {
  const href = String(link?.href || '');
  const label = esc(link?.label || href);
  // Only addresses inside the hub become links.
  if (!/^#\//.test(href)) return `<span class="chat-link off">${label}</span>`;
  const kind = String(link.kind || '').replace(/[^a-z]/g, '');
  return `<a class="chat-link k-${kind}" href="${esc(href)}" data-act="chat-link">${label}</a>`;
}

const inline = (s) => esc(s).replace(/\*\*([^*]+?)\*\*/g, '<strong>$1</strong>');

/** The answer's plain text as safe HTML: paragraphs, "- " lists, **bold** and
 * link chips. HTML is escaped before anything else is added. */
export function format(text, links = [], streaming = false) {
  let src = String(text || '').replace(/[]/g, '');
  if (streaming) src = src.replace(/\[\[[^\]]*$/, ''); // an unfinished token
  const chips = [];
  src = src.replace(LINK_TOKEN, (raw) => {
    const found = (links || []).filter((l) => l && l.raw === raw);
    const inner = raw.slice(2, -2);
    let html;
    if (found.length) html = found.map(chipHtml).join(' ');
    else if (streaming) html = `<span class="chat-pending">${esc(inner)}</span>`;
    else html = esc(inner);
    chips.push(html);
    return `${chips.length - 1}`;
  });
  let out = '';
  let para = [];
  let list = [];
  const flushPara = () => { if (para.length) out += `<p>${para.join('<br>')}</p>`; para = []; };
  const flushList = () => { if (list.length) out += `<ul>${list.map((i) => `<li>${i}</li>`).join('')}</ul>`; list = []; };
  for (const line of src.split(/\r?\n/)) {
    const item = /^\s*[-*]\s+(.*)$/.exec(line);
    if (item) { flushPara(); list.push(inline(item[1])); }
    else if (!line.trim()) { flushPara(); flushList(); }
    else { flushList(); para.push(inline(line.trim())); }
  }
  flushPara();
  flushList();
  return out.replace(/(\d+)/g, (m, i) => chips[Number(i)] ?? '');
}

/** "Haiku" for claude-haiku-5-5; the id itself when it names no known family. */
function modelName(m) {
  const id = String(m?.model || '');
  const family = /haiku|sonnet|opus/i.exec(id)?.[0].toLowerCase() || (id ? '' : TIER_FAMILY[m?.tier] || '');
  return family ? t(`chat.model.${family}`) : id;
}

/* --- messages ------------------------------------------------------------- */

const isLocal = (m) => Boolean(m.local);

/** What the list shows: replaced answers and error notices that a later answer
 * already made good are left out (nothing is lost on the server). */
function visible(list) {
  return list.filter((m, i) => {
    if (m.superseded) return false;
    if (m.role === 'assistant' && m.kind === 'notice' && ['error', 'network'].includes(m.code)) {
      return !list.slice(i + 1).some((n) => n.role === 'assistant' && n.kind === 'answer' && !n.superseded && !n.local);
    }
    return true;
  });
}

function expiry(p) {
  return p.expires_at ? t('chat.card.expires', {time: dateTime(p.expires_at, HM)}) : '';
}

function cardHtml(p) {
  const busy = chat.cardBusy.has(p.id);
  const note = chat.cardNote.get(p.id);
  const lines = (p.lines || []).map((l) => `<li>${esc(l)}</li>`).join('');
  const result = p.result?.text ? `<p class="chat-card-res">${esc(p.result.text)}</p>` : '';
  const dis = busy ? ' disabled aria-busy="true"' : '';
  let foot;
  if (p.state === 'pending') {
    foot = `<div class="chat-card-act"><button class="btn pri" type="button" data-act="chat-confirm" data-v="${p.id}"${dis}>${esc(t('chat.card.do'))}</button>
      <button class="btn" type="button" data-act="chat-reject" data-v="${p.id}"${dis}>${esc(t('chat.card.no'))}</button></div>
      ${p.expires_at ? `<span class="chat-card-sub">${esc(expiry(p))}</span>` : ''}`;
  } else if (p.state === 'done') {
    const url = /^https:\/\//.test(p.result?.url || '') ? p.result.url : '';
    foot = `${result || `<p class="chat-card-res">${esc(t('chat.card.done'))}</p>`}
      <div class="chat-card-act">
        ${url ? `<a class="linkish" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(t('chat.card.issue'))}${icon('next')}</a>` : ''}
        ${p.can_undo ? `<button class="btn" type="button" data-act="chat-undo" data-v="${p.id}"${dis}>${esc(t('chat.card.undo'))}</button>` : ''}</div>`;
  } else {
    const label = {rejected: 'chat.card.rejected', expired: 'chat.card.expired', failed: 'chat.card.failed', undone: 'chat.card.undone'}[p.state];
    foot = `${result || (label ? `<p class="chat-card-res">${esc(t(label))}</p>` : '')}`;
  }
  return `<div class="chat-card st-${esc(p.state)}" data-pid="${p.id}" data-state="${esc(p.state)}">
    <b class="chat-card-t">${esc(p.title)}</b>
    ${lines ? `<ul class="chat-card-l">${lines}</ul>` : ''}${foot}
    ${note ? `<p class="chat-card-err" role="alert">${esc(note)}</p>` : ''}</div>`;
}

const cardsOf = (list) => (list || []).map(cardHtml).join('');

function metaHtml(m, last) {
  const name = modelName(m);
  const parts = [];
  if (name) parts.push(`<span class="chat-model" title="${esc(t('chat.model_tip', {tier: t(`chat.tier.${m.tier || 'fast'}`), model: m.model || ''}))}">${esc(name)}</span>`);
  if (m.escalated?.from) parts.push(`<span>${esc(t('chat.escalated', {from: modelName({tier: m.escalated.from})}))}</span>`);
  if (m.stopped) parts.push(`<span>${esc(t('chat.stopped_tag'))}</span>`);
  const stronger = last && !m.local && m.tier !== 'design' && !chat.busy && !chat.remoteBusy
    ? `<button class="chat-quiet" type="button" data-act="chat-stronger">${esc(t('chat.stronger'))}</button>` : '';
  if (!parts.length && !stronger) return '';
  return `<div class="chat-meta">${parts.join('<span aria-hidden="true">·</span>')}${stronger}</div>`;
}

function msgHtml(m, last) {
  if (m.role === 'user') {
    return `<div class="chat-msg u${m.kind === 'screen_note' ? ' note' : ''}"><div class="chat-bub">${m.kind === 'screen_note' ? `<span class="chat-tag">${esc(t('chat.note_tag'))}</span>` : ''}${plain(m.text)}</div>
      ${m.chip ? `<span class="chat-chip">${esc(m.chip)}</span>` : ''}</div>`;
  }
  if (m.kind === 'notice') {
    const text = m.code === 'error' ? (m.errCode ? errorFor(m.errCode) : humanize(m.text)) : String(m.text || '');
    const retry = last && ['error', 'network'].includes(m.code)
      ? `<button class="btn chat-retry" type="button" data-act="chat-retry">${esc(t('chat.retry'))}</button>` : '';
    return `<div class="chat-msg n code-${esc(m.code || 'none')}"><p class="chat-note">${esc(text)}</p>${cardsOf(m.proposals)}${retry}</div>`;
  }
  return `<div class="chat-msg a${m.stopped ? ' stopped' : ''}"><div class="chat-text">${format(m.text, m.links)}</div>${cardsOf(m.proposals)}${metaHtml(m, last)}</div>`;
}

function streamInner() {
  const s = chat.stream;
  if (!s) return '';
  let body;
  if (s.thinking) body = `<p class="chat-think">${esc(t('chat.status.think'))}</p>`;
  else if (s.text) body = `<div class="chat-text">${format(s.text, [], true)}</div>`;
  else body = `<span class="chat-dots" aria-hidden="true"><i></i><i></i><i></i></span>`;
  const name = modelName(s);
  return `${body}${cardsOf(s.proposals)}${name ? `<div class="chat-meta"><span class="chat-model">${esc(name)}</span></div>` : ''}`;
}

function logHtml() {
  const list = visible(chat.messages);
  const parts = list.map((m, i) => msgHtml(m, i === list.length - 1 && !chat.stream));
  if (chat.stream) parts.push(`<div class="chat-msg a streaming" data-stream>${streamInner()}</div>`);
  if (parts.length) return parts.join('');
  if (chat.loading) return '';
  return `<p class="chat-empty">${esc(t('chat.hint_empty'))}</p>`;
}

/* --- questions from the assistant (P8.1, docs/pytania-asystenta-hub2.md) ------ */

const Q_API = '/api/hub/questions';
const Q_POLL_MS = 60000;
const Q_CHIPS = 3; // a collective question shows this many things, the rest folds into "and N more"
const Q_SETTLE_MS = 10000; // an answered card stays folded this long, then goes
const Q_OTHER_MAX = 500;

const qs = {
  open: 0, // how many wait (the server's count)
  list: [], // the cards on screen: open ones as the server gave them, folded answered ones in place
  settled: new Map(), // id -> the question as answered (kept folded for a while)
  timers: new Map(), // id -> the timer that lets a folded card go
  expanded: new Set(), // collective questions whose whole list is shown
  other: new Set(), // cards whose "other..." field is open
  draft: new Map(), // id -> the text typed in "other..."
  busy: new Set(),
  note: new Map(), // id -> an error line of the card
  folded: false, // the whole section folded away
  raw: '', // the last list as the server sent it (a poll that brings nothing new repaints nothing)
  pending: false, // a repaint waits for the field to lose focus
  shown: new Set(), // ids that were drawn (only a new card fades in)
  timer: 0,
  loading: false,
  again: false,
};

let qsEl;
let badge;
let micErrEl;
let moreEl;

const qLang = () => (language() === 'en' ? 'en' : 'pl');
const qOf = (id) => qs.list.find((q) => q.id === id);

function qThingsHtml(q) {
  const things = q.things || [];
  const cut = q.collective && !qs.expanded.has(q.id) ? Q_CHIPS : things.length;
  const chips = things.slice(0, cut).map((th) => (th.gone
    ? `<span class="chat-link off gone"><s>${esc(th.label || th.code)}</s> · ${esc(t('chat.q.gone'))}</span>`
    : chipHtml({href: th.href, label: th.label || th.code, kind: th.kind}))).join(' ');
  let more = '';
  if (things.length > Q_CHIPS && q.collective) {
    more = qs.expanded.has(q.id)
      ? `<button class="chat-quiet" type="button" data-act="chat-q-more" data-v="${q.id}" aria-expanded="true">${esc(t('chat.q.fewer'))}</button>`
      : `<button class="chat-quiet" type="button" data-act="chat-q-more" data-v="${q.id}" aria-expanded="false">${esc(t('chat.q.more', {n: things.length - Q_CHIPS}))}</button>`;
  }
  return chips || more ? `<div class="chat-q-things">${chips}${more ? ` ${more}` : ''}</div>` : '';
}

function qWhen(q) {
  const who = q.origin?.kind === 'external' && q.origin.name
    ? t('chat.q.from_external', {name: q.origin.name})
    : t(q.source === 'api' ? 'chat.q.src_api' : 'chat.q.src_mcp');
  const when = dateTime(q.created_at, {day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit'});
  return `${who} · ${when}`;
}

/** An external agent's card fix (P9.5): it is not drawn as a card of its own any more. */
const isFix = (q) => String(q.source || '').startsWith('ext:') && q.action?.kind === 'card_fix';

/** An open question: text, things, (for a change) what will happen, the answers, "other...", "skip". */
function qOpenHtml(q) {
  const busy = qs.busy.has(q.id);
  const dis = busy ? ' disabled' : '';
  const action = q.action ? `<div class="chat-q-act"><b>${esc(q.action.title)}</b>${(q.action.lines || []).length
    ? `<ul class="chat-card-l">${q.action.lines.map((l) => `<li>${esc(l)}</li>`).join('')}</ul>` : ''}</div>` : '';
  // A yes/no that carries a change: "Yes" is the main button. Plain answers are equal choices: all quiet.
  const answers = (q.answers || []).map((a, i) => `<button class="btn multiline${q.action && i === 0 ? ' pri' : ''}" type="button" data-act="chat-q-answer" data-v="${q.id}:${i}"${dis}${busy ? ' aria-busy="true"' : ''}>${esc(a)}</button>`);
  if (q.allow_other) {
    answers.push(`<button class="btn multiline" type="button" data-act="chat-q-other" data-v="${q.id}" aria-expanded="${qs.other.has(q.id)}"${dis}>${esc(t('chat.q.other'))}</button>`);
  }
  const field = q.allow_other && qs.other.has(q.id)
    ? `<form class="chat-q-other" data-qid="${q.id}"><input class="inp chat-q-in" type="text" maxlength="${Q_OTHER_MAX}" value="${esc(qs.draft.get(q.id) || '')}" aria-label="${esc(t('chat.q.other_label'))}" placeholder="${esc(t('chat.q.other_label'))}" autocomplete="off"${dis}>
        <button class="btn" type="button" data-act="chat-q-send" data-v="${q.id}"${dis}>${esc(t('chat.q.send'))}</button></form>` : '';
  const err = qs.note.get(q.id);
  return `<div class="chat-card chat-q" data-qid="${q.id}" data-state="open" role="group" aria-label="${esc(t('chat.q.card_label'))}">
    <div class="chat-q-top"><b class="chat-card-t">${esc(q.text)}</b>
      <button class="chat-quiet chat-q-skip" type="button" data-act="chat-q-skip" data-v="${q.id}"${dis}>${esc(t('chat.q.skip'))}</button></div>
    ${qThingsHtml(q)}${action}
    <div class="chat-card-act chat-q-answers">${answers.join('')}</div>${field}
    <span class="chat-card-sub">${esc(qWhen(q))}</span>
    ${err ? `<p class="chat-card-err" role="alert">${esc(err)}</p>` : ''}</div>`;
}

/** An answered (or failed) question, folded: what was answered, what it did, "Undo" where there is one. */
function qDoneHtml(q) {
  const busy = qs.busy.has(q.id);
  const failed = q.status !== 'answered' || q.effect?.state === 'failed';
  const what = q.action && q.answer_index === 0 ? q.action.title : '';
  const head = failed ? t('chat.q.failed') : t('chat.q.answered', {answer: q.answer || ''});
  const undo = q.can_undo && !failed
    ? `<button class="btn" type="button" data-act="chat-q-undo" data-v="${q.id}" aria-label="${esc(t('chat.q.undo_what', {what: what || q.text}))}"${busy ? ' disabled aria-busy="true"' : ''}>${icon('undo')}${esc(t('chat.q.undo'))}</button>` : '';
  const err = qs.note.get(q.id);
  return `<div class="chat-card chat-q ${failed ? 'st-failed' : 'st-done'}" data-qid="${q.id}" data-state="${failed ? 'failed' : 'answered'}">
    <b class="chat-card-t">${esc(head)}</b>
    <p class="chat-card-res chat-q-text">${esc(q.text)}</p>
    ${what ? `<p class="chat-card-res">${esc(what)}</p>` : ''}
    ${q.effect?.text ? `<p class="chat-card-res">${esc(q.effect.text)}</p>` : ''}
    ${undo ? `<div class="chat-card-act">${undo}</div>` : ''}
    ${err ? `<p class="chat-card-err" role="alert">${esc(err)}</p>` : ''}</div>`;
}

/* --- card fixes of external agents: a summary line per agent and a review (P9.5) ------------ */

// The review: one proposal at a time. `items` are read once when it opens (oldest first); a proposal
// somebody else answered meanwhile is skipped by the server's 409.
let review = null; // {key, name, items, i, did, no, skipped, busy, err, done}

const openOf = (key) => fixTotals.agents.find((a) => a.key === key);

function fixSummaryHtml(a) {
  const mine = review?.key === a.key;
  return `<div class="chat-fixsum" data-agent="${a.key}">
    <span class="chat-fixsum-t">${esc(t('fix.summary', {name: a.name, n: a.count}))}</span>
    <button class="btn${mine ? '' : ' pri'}" type="button" data-act="chat-fix-review" data-v="${a.key}"${mine ? ' disabled' : ''}>${esc(t('fix.review'))}</button></div>`;
}

function reviewHtml() {
  const r = review;
  if (r.done) {
    return `<div class="chat-card chat-q fix chat-review" data-state="done" role="group" aria-label="${esc(t('fix.review_label'))}">
      <b class="chat-card-t">${esc(t('fix.ready'))}</b>
      <p class="chat-card-res">${esc(t('fix.ready_stats', {did: r.did, no: r.no, skipped: r.skipped}))}</p>
      <div class="chat-card-act"><button class="btn pri" type="button" data-act="chat-fix-close">${esc(t('fix.close'))}</button></div></div>`;
  }
  const p = r.items[r.i];
  const name = String(p.part.name || p.part.code);
  const part = p.part.gone
    ? `<span class="chat-link off gone"><s>${esc(name)}</s> \u00b7 ${esc(t('chat.q.gone'))}</span>`
    : `<a class="chat-link k-part" href="${esc(p.part.href)}" data-act="chat-link">${esc(name)}</a>`;
  const dis = r.busy ? ' disabled aria-busy="true"' : '';
  const [yes, no] = [p.answers?.[0] || t('fix.do'), p.answers?.[1] || t('fix.no')];
  return `<div class="chat-card chat-q fix chat-review" data-state="open" data-qid="${p.id}" role="group" aria-label="${esc(t('fix.review_label'))}">
    <div class="chat-q-top"><div class="chat-q-head"><b class="chat-card-t">${esc(t('chat.q.fix_title', {name: p.agent.name, id: p.part.id}))}</b>
        <span class="chat-q-part">${part}</span></div>
      <button class="chat-quiet chat-q-skip" type="button" data-act="chat-fix-close">${esc(t('fix.close'))}</button></div>
    <span class="chat-card-sub">${esc(t('fix.position', {i: r.i + 1, n: r.items.length}))}</span>
    ${sourceHtml(p.source)}${rowsHtml(p.rows)}
    ${p.note ? `<p class="fix-note"><span class="mut">${esc(t('fix.note'))}</span> ${esc(p.note)}</p>` : ''}
    <div class="chat-card-act chat-q-answers">
      <button class="btn multiline pri" type="button" data-act="chat-fix-do" data-v="${p.id}"${dis}>${esc(yes)}</button>
      <button class="btn multiline" type="button" data-act="chat-fix-no" data-v="${p.id}"${dis}>${esc(no)}</button>
      <button class="btn multiline" type="button" data-act="chat-fix-skip" data-v="${p.id}"${dis}>${esc(t('fix.skip'))}</button></div>
    ${r.err ? `<p class="chat-card-err" role="alert">${esc(r.err)}</p>` : ''}</div>`;
}

function fixesHtml() {
  const agents = fixTotals.agents.filter((a) => a.count > 0);
  const out = [];
  for (const a of agents) {
    out.push(fixSummaryHtml(a));
    if (review?.key === a.key) out.push(reviewHtml());
  }
  // The review outlives its summary line (the last proposal was answered): keep showing the end state.
  if (review && !agents.some((a) => a.key === review.key)) out.push(reviewHtml());
  return out.join('');
}

async function openReview(key) {
  const out = await getJson(`/api/hub/fix-proposals?lang=${qLang()}&limit=200`).catch(() => null);
  const items = (out?.proposals || []).filter((p) => p.agent.key === key);
  if (!items.length) { loadFixTotals(); return; }
  review = {key, name: items[0].agent.name, items, i: 0, did: 0, no: 0, skipped: 0, busy: false, err: '', done: false};
  paintQs();
  focusReview();
}

function focusReview() {
  qsEl?.querySelector('.chat-review [data-act="chat-fix-do"], .chat-review [data-act="chat-fix-close"]')?.focus({preventScroll: true});
}

/** Next proposal, or the end ("Wszystkie przejrzane"). */
function stepReview() {
  review.err = '';
  review.i += 1;
  if (review.i >= review.items.length) review.done = true;
  paintQs();
  focusReview();
}

async function reviewAnswer(id, choice) {
  if (!review || review.busy || review.items[review.i]?.id !== id) return;
  review.busy = true;
  paintQs();
  const res = await answerFix(id, choice);
  if (!review) return;
  review.busy = false;
  if (res.ok) {
    if (choice === 0) review.did += 1; else review.no += 1;
    stepReview();
  } else if (res.status === 409 || res.status === 404) {
    review.skipped += 1; // answered or withdrawn somewhere else: on to the next one
    stepReview();
  } else {
    review.err = res.error || '';
    paintQs();
  }
}

function paintQs() {
  if (!qsEl) return;
  qs.pending = false;
  const fixes = chat.view === 'list' ? '' : fixesHtml();
  if ((!qs.list.length && !fixes) || chat.view === 'list') { qsEl.hidden = true; qsEl.innerHTML = ''; return; }
  const own = qs.list.filter((q) => q.status === 'open').length;
  const head = qs.list.length ? secHead({id: 'chat-qs', act: 'chat-qs-fold', v: 'q', open: !qs.folded,
    title: esc(t('chat.q.title', {n: own}))}) : '';
  qsEl.hidden = false;
  qsEl.innerHTML = `${head}${qs.list.length ? `<div class="chat-qs-list" id="sec-chat-qs"${qs.folded ? ' hidden' : ''}>${qs.list.map((q) => (q.status === 'open' ? qOpenHtml(q) : qDoneHtml(q))).join('')}</div>` : ''}${fixes}`;
  for (const card of qsEl.querySelectorAll('.chat-q:not(.chat-review)')) {
    const id = Number(card.dataset.qid);
    if (!qs.shown.has(id)) { qs.shown.add(id); play(card, 'fx-enter'); }
  }
}

/** Repaint, unless a field in the section has the keyboard (typed text must not be lost). */
function repaintQs() {
  if (qsEl?.contains(document.activeElement) && document.activeElement.matches('input')) { qs.pending = true; return; }
  paintQs();
}

function paintBadge(was) {
  if (!badge) return;
  const n = qs.open;
  badge.textContent = n > 9 ? '9+' : String(n);
  for (const a of badge.getAnimations?.() || []) a.cancel();
  if (n > 0) {
    const showing = badge.hidden;
    badge.hidden = false;
    if (showing && !was) play(badge, 'fx-enter');
  } else if (!badge.hidden) {
    fadeOut(badge).then(() => { if (!qs.open) badge.hidden = true; });
  }
  paintFab();
}

function setQuestionCount(n) {
  const was = qs.open;
  if (n === was) return;
  qs.open = n;
  paintBadge(was);
  // The panel shows the list: a new count means a new list.
  if (chat.open) loadQuestions();
}

async function loadQuestionCount() {
  if (document.visibilityState === 'hidden') return;
  try {
    const out = await getJson(`${Q_API}/count`);
    setQuestionCount(Number(out.open) || 0);
  } catch { /* offline, or not on the hub's own database: the badge keeps its last number */ }
}

function mergeQuestions(serverOpen) {
  const byId = new Map(serverOpen.map((q) => [q.id, q]));
  const out = [];
  for (const q of qs.list) {
    if (qs.settled.has(q.id)) out.push(qs.settled.get(q.id));
    else if (byId.has(q.id)) { out.push(byId.get(q.id)); byId.delete(q.id); }
  }
  for (const [id, q] of byId) if (!qs.settled.has(id)) out.push(q);
  return out;
}

async function loadQuestions({force = false} = {}) {
  if (qs.loading) { qs.again = true; return; }
  qs.loading = true;
  try {
    // External agents' card fixes are not cards here (P9.5): the summary lines and the review show them.
    const out = await getJson(`${Q_API}?status=open&lang=${qLang()}&limit=50&exclude=fix_proposals`);
    out.questions = (out.questions || []).filter((q) => !isFix(q));
    loadFixTotals();
    const raw = JSON.stringify(out.questions);
    const changed = force || raw !== qs.raw;
    qs.raw = raw;
    const was = qs.open;
    qs.open = Number(out.open) || 0;
    if (changed) {
      qs.list = mergeQuestions(out.questions || []);
      for (const id of [...qs.draft.keys()]) if (!qs.list.some((q) => q.id === id)) qs.draft.delete(id);
      repaintQs();
    }
    paintBadge(was);
  } catch { /* keep what is shown */ } finally {
    qs.loading = false;
    if (qs.again) { qs.again = false; loadQuestions(); }
  }
}

/** A folded card goes after a while (fades, then the list closes up). */
function letGo(id, ms = Q_SETTLE_MS) {
  clearTimeout(qs.timers.get(id));
  qs.timers.set(id, setTimeout(async () => {
    qs.timers.delete(id);
    const card = qsEl?.querySelector(`.chat-q[data-qid="${id}"]`);
    if (card && qsEl.contains(document.activeElement)) { letGo(id, 2000); return; } // do not pull a button from under a hand
    await collapse([card]);
    qs.settled.delete(id);
    qs.list = qs.list.filter((q) => q.id !== id);
    repaintQs();
  }, ms));
}

/** After a write: the card as the server now has it, and a fresh count. */
function takeQuestion(q, open) {
  qs.open = Number(open) || 0;
  qs.list = qs.list.map((x) => (x.id === q.id ? q : x));
  if (q.status === 'open') qs.settled.delete(q.id); else qs.settled.set(q.id, q);
  paintBadge(qs.open + 1);
  paintQs();
}

function dropSettled() {
  for (const timer of qs.timers.values()) clearTimeout(timer);
  qs.timers.clear();
  if (!qs.settled.size) return;
  qs.list = qs.list.filter((q) => !qs.settled.has(q.id));
  qs.settled.clear();
}

async function qWrite(id, path, body) {
  if (qs.busy.has(id)) return;
  qs.busy.add(id);
  qs.note.delete(id);
  paintQs();
  try {
    const out = await send('POST', `${Q_API}/${id}/${path}`, {...(body || {}), lang: qLang()});
    qs.busy.delete(id);
    qs.other.delete(id);
    qs.draft.delete(id);
    if (path === 'dismiss') {
      const card = qsEl?.querySelector(`.chat-q[data-qid="${id}"]`);
      qs.open = Number(out.open) || 0;
      paintBadge(qs.open + 1);
      await collapse([card]);
      qs.list = qs.list.filter((q) => q.id !== id);
      qs.settled.delete(id);
      paintQs();
    } else {
      takeQuestion(out.question, out.open);
      if (out.question.status !== 'open') letGo(id);
      else clearTimeout(qs.timers.get(id));
    }
    // An answer that applied a change (or an undo of one) changed the inventory under the screen.
    if (path !== 'dismiss' && out.question.action) hooks.refreshData?.();
  } catch (error) {
    qs.busy.delete(id);
    if (error.status === 409 || error.status === 404) {
      qs.note.set(id, error.body?.detail || t('chat.err.api'));
      paintQs();
      await loadQuestions({force: true});
    } else {
      qs.note.set(id, error.status === 400 && error.body?.detail ? error.body.detail : t(error.status ? 'chat.err.api' : 'chat.err.offline'));
      paintQs();
    }
  } finally {
    qs.busy.delete(id);
  }
}

function startQuestions() {
  onFixesChanged(() => { if (qsEl) paintQs(); loadQuestionCount(); });
  loadQuestionCount();
  clearInterval(qs.timer);
  qs.timer = setInterval(() => (chat.open ? loadQuestions() : loadQuestionCount()), Q_POLL_MS);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') (chat.open ? loadQuestions() : loadQuestionCount());
  });
}

/* --- painting ------------------------------------------------------------- */

const nearBottom = () => log.scrollHeight - log.scrollTop - log.clientHeight < 60;

function toBottom() {
  log.scrollTop = log.scrollHeight;
}

function paintLog(force = false) {
  if (!log) return;
  const top = log.scrollTop;
  log.innerHTML = logHtml();
  log.setAttribute('aria-busy', String(chat.busy));
  if (!chat.open) return;
  if (force || chat.stick) toBottom(); else log.scrollTop = top;
}

function paintStream() {
  streamFrame = 0;
  if (!log || !chat.stream) return;
  const el = log.querySelector('[data-stream]');
  if (!el) { paintLog(); return; }
  el.innerHTML = streamInner();
  if (chat.open && chat.stick) toBottom();
}

function scheduleStream() {
  if (!streamFrame) streamFrame = requestAnimationFrame(paintStream);
}

function statusText() {
  if (chat.stopping && chat.busy) return t('chat.status.stopping');
  const s = chat.stream;
  if (s) {
    if (s.tool) return t('chat.status.tool');
    if (!s.text && !s.thinking) return t('chat.status.wait');
    return '';
  }
  if (chat.remoteBusy) return t('chat.status.remote');
  if (chat.loading) return t('chat.status.loading');
  return '';
}

function paintStatus() {
  if (!statusEl) return;
  const text = statusText();
  if (statusEl.textContent !== text) statusEl.textContent = text;
}

const ready = () => chat.info?.ready !== false;

/** Can the chat really answer now? Unknown (not loaded yet) counts as no. */
export const chatReady = () => chat.info?.ready === true && !(chat.spend || chat.info?.spend)?.over;

const OFF_REASONS = ['disabled', 'engine', 'no_key', 'store', 'unavailable', 'bench_offline', 'bench_claude', 'bench_old'];
const offKey = (reason) => (OFF_REASONS.includes(reason) ? reason : 'unavailable');

/** Why the chat cannot work, short (the first sentence of the panel's own
 * explanation, or the daily limit) — for the part card's fallback menu. */
export function chatOffReason() {
  // The reason goes inside another sentence (in brackets), so it starts in lower case.
  const first = (key) => {
    const text = t(key).split(/(?<=[.!?])\s/)[0].replace(/[.!]$/, '');
    return text.charAt(0).toLowerCase() + text.slice(1);
  };
  if (chat.info?.ready === false) return first(`chat.off.${offKey(chat.info.reason)}`);
  if ((chat.spend || chat.info?.spend)?.over) return t('chat.spend_over');
  return first('chat.off.unavailable');
}

// The part card draws its "Asystent" button by chatReady(): redraw when it flips.
// Unknown counts as "cannot work", so a chat that is off never causes a redraw,
// and only a page with a part card on it is redrawn.
let readyWas = false;
function syncReady() {
  const now = chatReady();
  if (now === readyWas) return;
  readyWas = now;
  if (state.card) hooks.render?.();
}

function paintOff() {
  if (!offBox) return;
  const reason = chat.info?.ready === false ? (chat.info.reason || 'unavailable') : '';
  offBox.hidden = !reason;
  if (!reason) return;
  const known = offKey(reason);
  offBox.innerHTML = `<p>${esc(t(`chat.off.${known}`))}</p>
    ${known === 'store' || known === 'unavailable' ? '' : `<a class="linkish" href="#/settings/assistant" data-act="chat-link">${icon('gear')}${esc(t('chat.off.settings'))}</a>`}`;
}

/** What the input is for now: a chat question, a note to the screen, or the note of a job. */
const inputMode = () => (chat.jobNote ? 'job' : chat.note ? 'note' : 'chat');

function paintSendState() {
  if (!sendBtn) return;
  const text = ta.value.trim();
  const mode = inputMode();
  const allowed = mode === 'job' ? !chat.jobBusy && !chat.busy && !chat.noteBusy
    : mode === 'note' ? !chat.noteBusy && !chat.busy : ready() && !chat.remoteBusy;
  sendBtn.disabled = !text || !allowed;
}

function autogrow() {
  ta.style.height = 'auto';
  ta.style.height = `${Math.min(ta.scrollHeight, 150)}px`;
}

function paintComposer() {
  if (!composeBox) return;
  const mode = inputMode();
  inRow.hidden = !(ready() || mode !== 'chat');
  noteMark.hidden = mode !== 'note';
  jobMark.hidden = mode !== 'job';
  if (chat.jobNote) jobMark.querySelector('span').textContent = chat.jobNote.label;
  noteBtn.hidden = mode !== 'chat';
  noteBtn.disabled = chat.busy;
  ta.placeholder = t(mic.rec ? 'chat.mic.ph' : mic.working ? 'chat.mic.working' : {job: 'chat.job.note_ph', note: 'chat.note_ph', chat: 'chat.input_ph'}[mode]);
  paintMic();
  sendBtn.hidden = chat.busy && mode === 'chat';
  stopBtn.hidden = !(chat.busy && mode === 'chat');
  paintSendState();
  paintChips();
}

/* --- the part card's jobs (stage 3B, P3.13) -------------------------------- */

/** The chips of the offer, as the card sees them now (its state may have changed). */
function offerChips() {
  if (!chat.offer) return [];
  return hooks.assistantChips?.(chat.offer.partId) || chat.offer.chips || [];
}

let chipsHtml = '';

/** The row of one-tap jobs for the part on screen. Shown only while the screen
 * still shows that part: once it does not, the offer is forgotten. */
function paintChips() {
  if (!chipsEl) return;
  if (chat.offer && context().part_id !== chat.offer.partId) {
    chat.offer = null;
    if (chat.jobNote) setJobNote(null);
  }
  const chips = offerChips();
  const show = chips.length > 0 && chat.view === 'chat';
  chipsEl.hidden = !show;
  const off = chat.busy || chat.remoteBusy || chat.noteBusy || chat.jobBusy;
  const html = show ? chips.map((c) => {
    const on = c.job === chat.offer.focus || c.job === chat.jobNote?.job;
    // A job the assistant already has: the chip says since when and cannot be tapped (P8.8).
    if (c.busy) return `<button type="button" class="chat-jobchip busy" data-v="${esc(c.job)}" disabled>${esc(t('card.job_busy', {job: c.label, at: c.busy}))}</button>`;
    return `<button type="button" class="chat-jobchip${on ? ' on' : ''}" data-act="chat-job" data-v="${esc(c.job)}"${on ? ' aria-current="true"' : ''}${off ? ' disabled' : ''}>${esc(c.label)}</button>`;
  }).join('') : '';
  chipsEl.setAttribute('aria-label', t('chat.job.chips'));
  if (html === chipsHtml) return;
  const had = chipsEl.contains(document.activeElement) ? document.activeElement.dataset.v : '';
  chipsEl.innerHTML = html;
  chipsHtml = html;
  if (had) chipsEl.querySelector(`[data-v="${had}"]`)?.focus({preventScroll: true});
}

/** Open the panel with this part as context and a row of one-tap jobs.
 *  chips: [{job: 'review'|'rate'|'datasheet'|'pins'|'box', label, note: boolean}];
 *  focus: the job to highlight (the "Ask the Assistant" link of an empty section). */
export async function openChat({partId, chips = [], focus = null} = {}) {
  mount();
  chat.offer = {partId: Number(partId), chips, focus: focus || null};
  if (chat.jobNote && chat.jobNote.partId !== chat.offer.partId) setJobNote(null);
  chat.view = 'chat';
  const opening = openPanel({focus: !focus});
  paintChips();
  if (focus) chipsEl.querySelector(`[data-v="${focus}"]`)?.focus({preventScroll: true});
  await opening;
}

/** The input takes the note for a job (modelled on the note to the screen). */
function askJobNote(chip) {
  if (!chat.offer) return;
  setJobNote({job: chip.job, partId: chat.offer.partId, label: chip.label});
  chat.messages = chat.messages.filter((m) => !(isLocal(m) && m.code === 'ask_note'));
  notice(t('chat.job.ask_note'), 'ask_note');
  chat.stick = true;
  paintLog();
  if (!coarse()) ta.focus({preventScroll: true});
}

/** Post a job of the part card: the server answers with the person's chip and
 * one "Do it / No" card (no model is called). A refusal is said as a local
 * notice and nothing stays half done. */
async function submitJob(job, partId, note = '') {
  if (chat.busy || chat.noteBusy || chat.jobBusy) return;
  chat.jobBusy = true;
  paintComposer();
  const body = {job, part_id: partId, context: context()};
  if (note) body.note = note;
  try {
    let out;
    try {
      await ensureConversation();
      out = await send('POST', `${API}/conversations/${chat.convId}/job`, body);
    } catch (error) {
      if (error.status !== 404) throw error;
      // The conversation is gone: make a new one and try once more.
      forgetConversation();
      await ensureConversation();
      out = await send('POST', `${API}/conversations/${chat.convId}/job`, body);
    }
    dropLocal();
    for (const m of out.messages || []) {
      chat.messages.push(m);
      for (const p of m.proposals || []) chat.jobParts.set(p.id, partId);
    }
    if (chat.jobNote) { chat.jobDraft = ''; setJobNote(null); }
    chat.stick = true;
  } catch (error) {
    dropLocal();
    notice(error.status ? humanize(error.message) : t('chat.err.offline'), 'local');
    if (chat.jobNote) chat.messages.push({role: 'assistant', kind: 'notice', code: 'ask_note', text: t('chat.job.ask_note'), local: true});
    chat.stick = true;
  } finally {
    chat.jobBusy = false;
    paintAll();
  }
}

function paintFooter() {
  if (!spendEl) return;
  const s = chat.spend || chat.info?.spend;
  if (!s) { spendEl.textContent = ''; return; }
  const today = Number(s.today_usd) || 0;
  const spent = today > 0 && today < 0.01 ? `<${fixed(0.01)}` : fixed(today);
  const limit = Number(s.limit_usd) || 0;
  let text = limit > 0 ? t('chat.spend', {spent, limit: fixed(limit)}) : t('chat.spend_free', {spent});
  if (s.over) text += ` · ${t('chat.spend_over')}`;
  spendEl.textContent = text;
  spendEl.classList.toggle('over', Boolean(s.over));
}

function paintFab() {
  if (!fab) return;
  const base = chat.open ? t('chat.close') : t(chat.unread ? 'chat.open_unread' : 'chat.open');
  const label = qs.open > 0 ? `${base} — ${t('chat.q.fab', {n: qs.open})}` : base;
  fab.setAttribute('aria-label', label);
  fab.title = label;
  fab.setAttribute('aria-expanded', String(chat.open));
  fab.classList.toggle('unread', chat.unread && !chat.open);
}

function paintHeader() {
  titleEl.textContent = t(chat.view === 'list' ? 'chat.history_title' : 'chat.title');
  const set = (act, key, pressed) => {
    const b = panel.querySelector(`[data-act="${act}"]`);
    b.setAttribute('aria-label', t(key));
    b.title = t(key);
    b.dataset.tip = t(key);
    if (pressed != null) b.setAttribute('aria-pressed', String(pressed));
  };
  set('chat-new', 'chat.new');
  set('chat-list', chat.view === 'list' ? 'chat.history_back' : 'chat.history', chat.view === 'list');
  // The icon says what the control does now: the list of talks, or back to the talk.
  panel.querySelector('[data-act="chat-list"]').innerHTML = icon(chat.view === 'list' ? 'back' : 'clock');
  set('chat-close', 'chat.close');
  const more = menuTrigger('chat-more', '', {icon: 'recycle', tip: t('chat.win.reset_tip')});
  if (moreEl.innerHTML !== more) moreEl.innerHTML = more;
  panel.setAttribute('aria-label', t('chat.title'));
  panel.querySelector('.chat-hd').title = phone() ? '' : t('chat.win.drag');
  panel.classList.toggle('listing', chat.view === 'list');
  log.hidden = chat.view === 'list';
  convs.hidden = chat.view !== 'list';
}

function paintLabels() {
  chat.lang = language();
  noteBtn.innerHTML = `${icon('edit')}<span>${esc(t('chat.note_open'))}</span>`;
  noteMark.querySelector('span').textContent = t('chat.note_mode');
  noteMark.querySelector('button').setAttribute('aria-label', t('chat.note_cancel'));
  noteMark.querySelector('button').title = t('chat.note_cancel');
  noteMark.querySelector('button').dataset.tip = t('chat.note_cancel');
  jobMark.querySelector('button').setAttribute('aria-label', t('chat.job.note_cancel'));
  jobMark.querySelector('button').title = t('chat.job.note_cancel');
  jobMark.querySelector('button').dataset.tip = t('chat.job.note_cancel');
  sendBtn.setAttribute('aria-label', t('chat.send'));
  sendBtn.title = t('chat.send');
  sendBtn.dataset.tip = t('chat.send');
  stopBtn.setAttribute('aria-label', t('chat.stop'));
  stopBtn.title = t('chat.stop');
  stopBtn.dataset.tip = t('chat.stop');
  ta.setAttribute('aria-label', t('chat.input_label'));
}

function paintConvs() {
  if (!convs) return;
  if (chat.list == null) { convs.innerHTML = `<p class="chat-empty">${esc(t('chat.status.loading'))}</p>`; return; }
  if (!chat.list.length) { convs.innerHTML = `<p class="chat-empty">${esc(t('chat.history_empty'))}</p>`; return; }
  convs.innerHTML = chat.list.map((c) => `<button class="chat-conv" type="button" data-act="chat-pick" data-v="${c.id}"${c.id === chat.convId ? ' aria-current="true"' : ''}>
      <b>${esc(c.title || t('chat.conv_untitled'))}</b>
      <span>${esc(dateTime(c.updated_at, {dateStyle: 'medium', timeStyle: 'short'}))} · ${esc(t('chat.conv_count', {n: c.messages}))}</span></button>`).join('');
}

function paintAll() {
  if (!host) return;
  paintChips();
  paintHeader();
  paintLog();
  paintConvs();
  paintStatus();
  paintOff();
  paintComposer();
  paintFooter();
  paintFab();
  paintQs();
}

/* --- placement ------------------------------------------------------------ */

/** The fixed camera box of the pick screen sits in the same corner: the button
 * (and on a desk the panel) stand above it. */
function placeFab() {
  if (!host) return;
  const cam = document.getElementById('pick-cam');
  if (cam) host.style.setProperty('--chat-bottom', `${Math.round(window.innerHeight - cam.getBoundingClientRect().top + 8)}px`);
  else host.style.removeProperty('--chat-bottom');
  document.body.classList.toggle('chat-cam', Boolean(cam));
}

/** Phone: the sheet follows the visible part of the screen (the keyboard). */
function fitViewport() {
  if (!panel) return;
  const vv = window.visualViewport;
  if (phone() && chat.open && vv) {
    panel.style.setProperty('--chat-vh', `${Math.round(vv.height)}px`);
    panel.style.setProperty('--chat-top', `${Math.round(vv.offsetTop)}px`);
  } else {
    panel.style.removeProperty('--chat-vh');
    panel.style.removeProperty('--chat-top');
  }
}

/* --- the desk window: move and resize (P9.4, docs/czat-stanowisko-mowa-hub2.md 3B) ---------
   By default the panel is anchored by CSS (bottom right). Once the user moves or resizes it, the
   geometry {x, y, w, h} is applied as inline styles, kept in `localStorage`, and clamped to the
   view every time it is applied (so a smaller browser window never loses the panel). A phone
   ignores all of it: the panel is the full-screen sheet. */

const WIN_KEY = 'hub2.chat.window';
const WIN_MIN_W = 320;
const WIN_MIN_H = 360;
const WIN_MARGIN = 8;

MENUS['chat-more'] = () => ({title: t('chat.win.reset'), items: [
  {act: 'chat-win-reset', label: t('chat.win.reset'), icon: 'recycle'},
]});

function readGeom() {
  try {
    const g = JSON.parse(memory.get(WIN_KEY) || 'null');
    return ['x', 'y', 'w', 'h'].every((k) => Number.isFinite(g?.[k])) ? {x: g.x, y: g.y, w: g.w, h: g.h} : null;
  } catch { return null; }
}

let geom = readGeom();
let gesture = null;

/** The geometry inside the view: at least the minimum size (unless the view is smaller), at most
 * the view minus the margin, never partly outside. */
function clampGeom(g) {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const w = Math.min(Math.max(g.w, WIN_MIN_W), Math.max(vw - 2 * WIN_MARGIN, 1));
  const h = Math.min(Math.max(g.h, WIN_MIN_H), Math.max(vh - 2 * WIN_MARGIN, 1));
  const x = Math.min(Math.max(g.x, WIN_MARGIN), vw - WIN_MARGIN - w);
  const y = Math.min(Math.max(g.y, WIN_MARGIN), vh - WIN_MARGIN - h);
  return {x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(h)};
}

function applyWindow() {
  if (!panel) return;
  const style = panel.style;
  if (phone() || !geom) {
    for (const prop of ['left', 'top', 'width', 'height', 'right', 'bottom']) style.removeProperty(prop);
    panel.classList.remove('moved');
    return;
  }
  const g = clampGeom(geom);
  style.left = `${g.x}px`;
  style.top = `${g.y}px`;
  style.width = `${g.w}px`;
  style.height = `${g.h}px`;
  style.right = 'auto';
  style.bottom = 'auto';
  panel.classList.add('moved');
}

function startGesture(event, mode) {
  if (phone() || (event.pointerType === 'mouse' && event.button !== 0) || gesture) return;
  const r = panel.getBoundingClientRect();
  gesture = {mode, id: event.pointerId, el: event.currentTarget, sx: event.clientX, sy: event.clientY, r: {x: r.left, y: r.top, w: r.width, h: r.height}};
  try { event.currentTarget.setPointerCapture(event.pointerId); } catch { /* the pointer is gone */ }
  event.preventDefault();
}

function moveGesture(event) {
  if (!gesture || event.pointerId !== gesture.id) return;
  const {mode, r} = gesture;
  const dx = event.clientX - gesture.sx;
  const dy = event.clientY - gesture.sy;
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  let g;
  if (mode === 'move') {
    g = {...r, x: r.x + dx, y: r.y + dy};
  } else {
    // The edges that move follow the pointer; the opposite ones stay, the minimum and the view stop it.
    let left = r.x;
    let right = r.x + r.w;
    let top = r.y;
    let bottom = r.y + r.h;
    if (mode.includes('w')) left = Math.min(Math.max(left + dx, WIN_MARGIN), right - WIN_MIN_W);
    if (mode.includes('e')) right = Math.max(Math.min(right + dx, vw - WIN_MARGIN), left + WIN_MIN_W);
    if (mode.includes('n')) top = Math.min(Math.max(top + dy, WIN_MARGIN), bottom - WIN_MIN_H);
    if (mode.includes('s')) bottom = Math.max(Math.min(bottom + dy, vh - WIN_MARGIN), top + WIN_MIN_H);
    g = {x: left, y: top, w: right - left, h: bottom - top};
  }
  geom = clampGeom(g);
  applyWindow();
}

function endGesture(event) {
  if (!gesture || event.pointerId !== gesture.id) return;
  try { gesture.el.releasePointerCapture(event.pointerId); } catch { /* already released */ }
  gesture = null;
  if (geom) memory.set(WIN_KEY, JSON.stringify(geom));
}

function wireWindow() {
  // The title bar moves the panel, its buttons do not.
  panel.querySelector('.chat-hd').addEventListener('pointerdown', (event) => {
    if (event.target.closest('button, a, input, select, textarea')) return;
    startGesture(event, 'move');
  });
  for (const grip of panel.querySelectorAll('.chat-grip')) {
    grip.addEventListener('pointerdown', (event) => startGesture(event, grip.dataset.grip));
  }
  panel.addEventListener('pointermove', moveGesture);
  panel.addEventListener('pointerup', endGesture);
  panel.addEventListener('pointercancel', endGesture);
}

/* --- the microphone (P9.2, docs/czat-stanowisko-mowa-hub2.md 2.3) --------------------------- */

const MIC_TYPES = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'];
const MIC_MAX_S = 120;
/* Stop by itself after silence. Ported from AI-GM (frontend/front-v2/src/lib/voice.ts, startLevelMonitor):
   adaptive threshold = max(MIN_RMS, noiseFloor * NOISE_MUL), the floor starts at 0.004 and follows
   floor*0.92 + rms*0.08 on non-speech frames only, `hadSpeech` flag, start grace. Differences: 1500 ms of
   silence (AI-GM 2000), and a no-speech cancel after 8000 ms. Tests may override via window.__hubMicTiming. */
const MIC_VAD = {silenceMs: 1500, noSpeechMs: 8000, graceMs: 800, minRms: 0.01, noiseMul: 2.0, floor0: 0.004, pollMs: 50, paintMs: 100};
const mic = {vad: null, rec: null, stream: null, chunks: [], t0: 0, tick: 0, working: false, discard: false, shown: ''};

const micOk = () => chat.info?.stt === true && Boolean(navigator.mediaDevices?.getUserMedia) && typeof window.MediaRecorder !== 'undefined';
const micSecs = () => Math.min(MIC_MAX_S, Math.floor((Date.now() - mic.t0) / 1000));

/** The pure decision of the detector: `state` = {t0, floor, hadSpeech, lastVoice}; returns the next state, the
    frame's level (0..1), whether it is speech, and the action: 'none' | 'stop' | 'cancel'. */
export function micVadStep(state, rms, now, timing = MIC_VAD) {
  const threshold = Math.max(timing.minRms, state.floor * timing.noiseMul);
  const speech = rms >= threshold;
  const next = {...state, speech};
  if (speech) { next.lastVoice = now; next.hadSpeech = true; } else { next.floor = state.floor * 0.92 + rms * 0.08; }
  next.level = Math.min(1, rms * 8);
  let action = 'none';
  if (next.hadSpeech) {
    if (now - state.t0 >= timing.graceMs && !speech && now - next.lastVoice >= timing.silenceMs) action = 'stop';
  } else if (now - state.t0 >= timing.noSpeechMs) {
    action = 'cancel';
  }
  return {state: next, action};
}

/** Web Audio level monitor on the microphone stream. Returns null when unavailable (then: manual stop only). */
function vadOpen() {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  try {
    const ctx = new Ctx();
    try { ctx.resume?.()?.catch?.(() => {}); } catch { /* noop */ }
    return {ctx, src: null, an: null, iv: 0, state: null, timing: {...MIC_VAD, ...(window.__hubMicTiming || {})}, lastPaint: 0, speaking: false};
  } catch {
    return null;
  }
}

function vadAttach(vad, stream) {
  try {
    vad.an = vad.ctx.createAnalyser();
    vad.an.fftSize = 2048;
    vad.src = vad.ctx.createMediaStreamSource(stream);
    vad.src.connect(vad.an);
    const buf = new Float32Array(vad.an.fftSize);
    vad.state = {t0: Date.now(), floor: MIC_VAD.floor0, hadSpeech: false, lastVoice: Date.now()};
    vad.iv = setInterval(() => {
      if (mic.vad !== vad) return;
      // A suspended context (iOS Safari can keep it so) reads zeros: no decision then, and the clock of
      // the no-speech cancel starts only once audio really flows — silence must never be invented.
      if (vad.ctx.state && vad.ctx.state !== 'running') {
        try { vad.ctx.resume?.()?.catch?.(() => {}); } catch { /* noop */ }
        vad.state = {...vad.state, t0: Date.now(), lastVoice: Date.now()};
        return;
      }
      vad.an.getFloatTimeDomainData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i += 1) sum += buf[i] * buf[i];
      const now = Date.now();
      const out = micVadStep(vad.state, Math.sqrt(sum / buf.length), now, vad.timing);
      vad.state = out.state;
      const button = inRow?.querySelector('#chat-mic');
      if (button && now - vad.lastPaint >= vad.timing.paintMs) {
        vad.lastPaint = now;
        button.style.setProperty('--mic-level', out.state.level.toFixed(2));
      }
      if (out.state.speech !== vad.speaking) { vad.speaking = out.state.speech; mic.shown = ''; paintMic(); }
      if (out.action === 'stop') {
        stopMic();
      } else if (out.action === 'cancel') {
        stopMic({discard: true});
        micError(t('chat.mic.nospeech'));
      }
    }, vad.timing.pollMs);
  } catch {
    vadClose();
  }
}

function vadClose() {
  const vad = mic.vad;
  mic.vad = null;
  if (!vad) return;
  clearInterval(vad.iv);
  for (const node of [vad.src, vad.an]) { try { node?.disconnect?.(); } catch { /* noop */ } }
  try { vad.ctx.close?.()?.catch?.(() => {}); } catch { /* noop */ }
}

function micError(text) {
  if (!micErrEl) return;
  micErrEl.textContent = text || '';
  micErrEl.hidden = !text;
}

/** The button exists only when the microphone can work (no empty slot otherwise). */
function paintMic() {
  if (!inRow) return;
  let button = inRow.querySelector('#chat-mic');
  if (!micOk()) {
    if (mic.rec) stopMic({discard: true});
    button?.remove();
    mic.shown = '';
    micError('');
    return;
  }
  if (!button) {
    button = document.createElement('button');
    button.id = 'chat-mic';
    button.type = 'button';
    button.dataset.act = 'chat-mic';
    inRow.insertBefore(button, sendBtn);
  }
  const hearing = Boolean(mic.rec && mic.vad?.speaking);
  const mode = mic.rec ? `rec${micSecs()}${mic.vad ? (hearing ? 'h' : 'l') : ''}` : mic.working ? 'work' : 'idle';
  if (mic.shown === mode) return;
  mic.shown = mode;
  const state = mic.rec && mic.vad ? t(hearing ? 'chat.mic.hearing' : 'chat.mic.listening') : '';
  const label = state ? `${state} ${t('chat.mic.stop')}` : t(mic.rec ? 'chat.mic.stop' : 'chat.mic.start');
  button.className = `btn icon chat-mic${mic.rec ? ' rec' : ''}${state ? (hearing ? ' speaking' : ' listening') : ''}`;
  if (!mic.rec) button.style.removeProperty('--mic-level');
  button.disabled = mic.working;
  button.setAttribute('aria-label', label);
  button.setAttribute('aria-pressed', String(Boolean(mic.rec)));
  button.title = label;
  button.dataset.tip = label;
  if (mic.working) button.setAttribute('aria-busy', 'true'); else button.removeAttribute('aria-busy');
  button.innerHTML = mic.rec ? `<i class="chat-mic-dot" aria-hidden="true"></i><span class="chat-mic-t">${esc(t('chat.mic.secs', {n: micSecs()}))}</span>` : icon('mic');
}

function stopMic({discard = false} = {}) {
  if (!mic.rec) return;
  vadClose();
  mic.discard = discard;
  try { mic.rec.stop(); } catch { finishMic(mic.rec, ''); }
}

async function startMic() {
  micError('');
  const vad = vadOpen(); // inside the tap's call chain, before any await (iOS keeps the context locked otherwise)
  mic.vad = vad;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio: true});
  } catch (error) {
    vadClose();
    micError(t(['NotAllowedError', 'SecurityError', 'PermissionDeniedError'].includes(error?.name) ? 'chat.mic.denied' : 'chat.mic.failed'));
    return;
  }
  const type = MIC_TYPES.find((x) => window.MediaRecorder.isTypeSupported?.(x)) || '';
  let rec;
  try {
    rec = new window.MediaRecorder(stream, type ? {mimeType: type} : undefined);
  } catch {
    for (const track of stream.getTracks()) track.stop();
    vadClose();
    micError(t('chat.mic.failed'));
    return;
  }
  Object.assign(mic, {rec, stream, chunks: [], t0: Date.now(), discard: false, shown: ''});
  rec.ondataavailable = (event) => { if (event.data?.size) mic.chunks.push(event.data); };
  rec.onstop = () => finishMic(rec, type);
  rec.start();
  if (vad) vadAttach(vad, stream);
  mic.tick = setInterval(() => {
    if (micSecs() >= MIC_MAX_S) stopMic();
    paintMic();
  }, 250);
  paintMic();
  paintComposer();
}

async function finishMic(rec, type) {
  clearInterval(mic.tick);
  vadClose();
  for (const track of mic.stream?.getTracks?.() || []) track.stop();
  const {chunks, discard} = mic;
  Object.assign(mic, {rec: null, stream: null, chunks: [], shown: ''});
  if (discard) { paintMic(); paintComposer(); return; }
  const blob = new Blob(chunks, {type: rec.mimeType || type || 'audio/webm'});
  if (!blob.size) { micError(t('chat.mic.empty')); paintMic(); paintComposer(); return; }
  mic.working = true;
  paintMic();
  paintComposer();
  try {
    const out = await send('POST', `${API}/transcribe`, blob);
    const text = String(out?.text || '').trim();
    if (!text) {
      micError(t('chat.mic.empty'));
    } else {
      ta.value = ta.value && !/\s$/.test(ta.value) ? `${ta.value} ${text}` : `${ta.value}${text}`;
      keepDraft(ta.value);
      autogrow();
      paintSendState();
      ta.focus({preventScroll: true});
      ta.setSelectionRange(ta.value.length, ta.value.length);
    }
  } catch (error) {
    micError(error?.body?.detail && typeof error.body.detail === 'string' ? error.body.detail : t('chat.mic.failed'));
  } finally {
    mic.working = false;
    mic.shown = '';
    paintMic();
    paintComposer();
  }
}

/* --- server --------------------------------------------------------------- */

async function loadInfo() {
  try {
    chat.info = await getJson(`${API}/state`);
  } catch {
    chat.info = {ready: false, reason: 'unavailable', spend: chat.info?.spend};
  }
  if (chat.info.spend && !chat.busy) chat.spend = chat.info.spend;
  paintOff();
  paintComposer();
  paintFooter();
  syncReady();
  return chat.info;
}

function forgetConversation() {
  chat.convId = null;
  chat.messages = [];
  chat.loaded = false;
  chat.remoteBusy = false;
  memory.set(CHAT_CONV_KEY, null);
}

async function ensureConversation() {
  if (chat.convId) return chat.convId;
  const made = await send('POST', `${API}/conversations`);
  chat.convId = made.id;
  chat.messages = [];
  chat.loaded = true;
  memory.set(CHAT_CONV_KEY, made.id);
  return made.id;
}

function schedulePoll() {
  clearTimeout(chat.pollTimer);
  if (!chat.open || !chat.remoteBusy) return;
  chat.pollTimer = setTimeout(() => loadConversation(chat.convId, {quiet: true}), POLL_MS);
}

async function loadConversation(id, {quiet = false, force = false} = {}) {
  if (!id || (chat.busy && !force)) return;
  if (!quiet) { chat.loading = true; paintLog(); paintStatus(); }
  try {
    const out = await getJson(`${API}/conversations/${id}`);
    if (chat.convId !== id || (chat.busy && !force)) return;
    chat.messages = out.messages || [];
    chat.loaded = true;
    chat.remoteBusy = Boolean(out.busy);
  } catch (error) {
    // The stored conversation is gone: start fresh without a word.
    if (error.status === 404 && chat.convId === id) forgetConversation();
  } finally {
    chat.loading = false;
    if (chat.convId === id || !chat.convId) {
      paintLog();
      paintStatus();
      paintComposer();
      schedulePoll();
    }
  }
}

async function loadList() {
  try {
    chat.list = (await getJson(`${API}/conversations`)).conversations || [];
  } catch {
    chat.list = [];
  }
  paintConvs();
}

/* --- sending -------------------------------------------------------------- */

const lastUserText = () => [...chat.messages].reverse().find((m) => m.role === 'user' && m.kind === 'text')?.text || '';

function dropLocal() {
  chat.messages = chat.messages.filter((m) => !isLocal(m) || m.role === 'user');
}

function upsert(list, item) {
  const at = list.findIndex((x) => x.id === item.id);
  if (at >= 0) list[at] = item; else list.push(item);
}

function adoptUser(message) {
  const at = chat.messages.findIndex((m) => m.role === 'user' && (m.id === message.id || isLocal(m)));
  if (at >= 0) chat.messages[at] = message; else chat.messages.push(message);
}

function partial(s) {
  return {role: 'assistant', kind: 'answer', local: true, partial: true, text: s.text, links: [], proposals: s.proposals, tier: s.tier, model: s.model};
}

function onEvent(ev, run) {
  const s = chat.stream;
  if (!s || !ev || typeof ev !== 'object') return;
  switch (ev.t) {
    case 'start':
      s.tier = ev.tier || '';
      s.model = ev.model || '';
      if (ev.user_message) adoptUser(ev.user_message);
      paintLog();
      return;
    case 'delta':
      if (typeof ev.text === 'string') { s.text += ev.text; s.thinking = false; s.tool = ''; paintStatus(); }
      break;
    case 'tool':
      s.tool = String(ev.name || 'tool');
      paintStatus();
      break;
    case 'escalate':
      // The answer so far is thrown away; a stronger model starts again.
      s.text = '';
      s.proposals = []; // the server drops the weaker model's cards, too
      s.thinking = true;
      s.tool = '';
      s.tier = ev.tier || s.tier;
      s.model = ev.model || s.model;
      paintStatus();
      break;
    case 'proposal':
      if (ev.proposal) upsert(s.proposals, ev.proposal);
      break;
    case 'done': {
      const msg = ev.message || {role: 'assistant', kind: 'answer', text: s.text, links: [], proposals: []};
      const proposals = [...(msg.proposals || [])];
      for (const p of s.proposals) upsert(proposals, p);
      if (run.replaces) for (const m of chat.messages) if (m.role === 'assistant' && m.kind === 'answer' && m.id !== msg.id && m.id === run.replaces) m.superseded = true;
      chat.messages.push({...msg, proposals});
      if (ev.spend) chat.spend = ev.spend;
      chat.stream = null;
      run.ended = 'done';
      if (!chat.open) chat.unread = true;
      return;
    }
    case 'error':
      if (s.text) chat.messages.push(partial(s));
      chat.messages.push({...(ev.message || {role: 'assistant', kind: 'notice', code: 'error', text: ''}), errCode: ev.code || 'api'});
      if (ev.spend) chat.spend = ev.spend;
      chat.stream = null;
      run.ended = 'error';
      if (ev.code === 'auth') loadInfo();
      return;
    default:
      return;
  }
  scheduleStream();
}

async function readStream(res, run) {
  const feed = (line) => {
    const text = line.trim();
    if (!text) return;
    let ev;
    try { ev = JSON.parse(text); } catch { return; } // a damaged line is skipped
    onEvent(ev, run);
  };
  if (!res.body?.getReader) {
    for (const line of (await res.text()).split('\n')) feed(line);
    return;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const {value, done} = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, {stream: true});
    let nl = buffer.indexOf('\n');
    while (nl >= 0) {
      feed(buffer.slice(0, nl));
      buffer = buffer.slice(nl + 1);
      nl = buffer.indexOf('\n');
    }
    // `done` or `error` is the last event: do not wait for the connection to close.
    if (run.ended) { reader.cancel().catch(() => {}); return; }
  }
  feed(buffer + decoder.decode());
}

/** What the server said before the stream began (HTTP errors of the contract). */
async function refusal(res, sentRetry) {
  let body = {};
  try { body = (await res.json()) || {}; } catch { /* no JSON */ }
  if (res.status === 404) return 'gone';
  if (res.status === 409 && body.code === 'busy') return 'busy';
  if (res.status === 409 && body.code === 'not_ready') return 'not_ready';
  if (sentRetry && [400, 422].includes(res.status)) return 'unsupported';
  if (res.status === 400) return 'bad';
  return 'http';
}

function submit(opts = {}) {
  if (chat.busy) return null;
  chat.running = run(opts).catch(() => {
    // Never leave the panel stuck in "answering".
    chat.busy = false;
    chat.stream = null;
    notice(t('chat.err.api'), 'error');
    paintAll();
  }).finally(() => { chat.running = null; });
  return chat.running;
}

async function run({text = '', regenerate = false, retry = false, again = false}) {
  chat.busy = true;
  dropLocal();
  const ctx = context();
  try {
    await ensureConversation();
  } catch (error) {
    chat.busy = false;
    notice(error.status ? t('chat.err.api') : t('chat.err.offline'), 'local');
    paintAll();
    return;
  }
  chat.stopping = false;
  chat.stick = true;
  const replaces = regenerate ? [...chat.messages].reverse().find((m) => m.role === 'assistant' && m.kind === 'answer' && !m.superseded)?.id : null;
  chat.stream = {text: '', tool: '', thinking: false, tier: '', model: '', proposals: []};
  if (!regenerate && !retry) {
    chat.messages.push({id: `local-${++chat.seq}`, role: 'user', kind: 'text', text, chip: chipOf(ctx), local: true});
    setDraft('');
  }
  paintAll();
  chat.controller = new AbortController();
  const body = {text: regenerate || retry ? lastUserText() : text, context: ctx, regenerate};
  if (retry) body.retry = true;
  const progress = {ended: '', replaces};
  let outcome = 'interrupted';
  try {
    const res = await fetch(`${API}/conversations/${chat.convId}/messages`, {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body), signal: chat.controller.signal,
    });
    if (!res.ok) outcome = await refusal(res, retry);
    else {
      await readStream(res, progress);
      outcome = progress.ended || 'interrupted';
    }
  } catch (error) {
    outcome = error?.name === 'AbortError' ? 'aborted' : 'interrupted';
  }
  const s = chat.stream;
  chat.stream = null;
  chat.controller = null;
  chat.busy = false;
  const optimistic = chat.messages.findIndex((m) => m.role === 'user' && isLocal(m));
  const takeBack = () => {
    // The message was not accepted: it goes back into the field.
    if (optimistic >= 0) chat.messages.splice(optimistic, 1);
    if (!regenerate && !retry && !ta.value.trim()) setDraft(text);
  };
  if (outcome === 'aborted') {
    if (s?.text) chat.messages.push({...partial(s), stopped: true});
  } else if (outcome === 'interrupted') {
    if (s?.text) chat.messages.push(partial(s));
    notice(t('chat.err.network'), 'network');
  } else if (outcome === 'busy') {
    takeBack();
    chat.remoteBusy = true;
    schedulePoll();
  } else if (outcome === 'not_ready') {
    takeBack();
    notice(t('chat.err.not_ready'), 'local');
    loadInfo();
  } else if (outcome === 'bad') {
    takeBack();
  } else if (outcome === 'gone') {
    takeBack();
    forgetConversation();
    paintAll();
    if (!again) { await run({text, regenerate, retry, again: true}); return; }
  } else if (outcome === 'unsupported') {
    takeBack();
    paintAll();
    // The server does not know "retry": answer the last question again instead.
    await run({regenerate: true, again: true});
    return;
  } else if (outcome === 'http') {
    notice(t('chat.err.api'), 'error');
  }
  if (outcome === 'done' || outcome === 'error') chat.stick = true;
  paintAll();
  syncReady(); // the answer may have used up the daily limit
}

/** A local (not stored) quiet message at the end of the list. */
function notice(text, code) {
  chat.messages.push({role: 'assistant', kind: 'notice', code, text, local: true});
}

async function submitNote(text) {
  if (chat.busy || chat.noteBusy) return;
  chat.noteBusy = true;
  paintComposer();
  dropLocal();
  try {
    let out;
    try {
      await ensureConversation();
      out = await send('POST', `${API}/conversations/${chat.convId}/screen-note`, {text, context: context(true)});
    } catch (error) {
      if (error.status !== 404) throw error;
      // The conversation is gone: make a new one and try once more.
      forgetConversation();
      await ensureConversation();
      out = await send('POST', `${API}/conversations/${chat.convId}/screen-note`, {text, context: context(true)});
    }
    chat.messages.push(...(out.messages || []));
    chat.noteDraft = '';
    setNote(false);
    chat.stick = true;
  } catch (error) {
    notice(error.status ? t('chat.err.note') : t('chat.err.offline'), 'local');
  } finally {
    chat.noteBusy = false;
    paintAll();
  }
}

async function stopAnswer() {
  if (!chat.busy || chat.stopping) return;
  chat.stopping = true;
  paintStatus();
  const id = chat.convId;
  const pending = chat.running;
  chat.controller?.abort();
  try { await send('POST', `${API}/conversations/${id}/stop`); } catch { /* it may have ended already */ }
  try { await pending; } catch { /* handled inside */ }
  chat.stopping = false;
  // The server keeps the partial text as the answer: read what it stored.
  await loadConversation(id, {quiet: true, force: true});
  paintStatus();
}

/** Confirm, reject or undo a proposal card. */
async function decide(kind, pid) {
  let owner = null;
  for (const m of [...chat.messages, {proposals: chat.stream?.proposals}]) {
    for (const p of m.proposals || []) if (p.id === pid) owner = p;
  }
  if (!owner || chat.cardBusy.has(pid)) return;
  const cid = owner.conversation_id || chat.convId;
  chat.cardBusy.add(pid);
  chat.cardNote.delete(pid);
  paintLog();
  try {
    const out = await send('POST', `${API}/conversations/${cid}/proposals/${pid}/${kind}`);
    for (const m of chat.messages) {
      const at = (m.proposals || []).findIndex((p) => p.id === pid);
      if (at >= 0) m.proposals[at] = out.proposal;
    }
    if ((kind === 'confirm' && out.proposal.state === 'done') || kind === 'undo') await hooks.refreshData?.();
    // A job of the part card: the card shows what the old button showed after it.
    if (kind === 'confirm' && out.proposal.state === 'done') hooks.chatDone?.(out.proposal, chat.jobParts.get(pid) ?? null);
  } catch (error) {
    if (error.status === 409) {
      chat.cardNote.set(pid, error.body?.detail || t('chat.err.api'));
      await loadConversation(chat.convId, {quiet: true});
    } else chat.cardNote.set(pid, error.status ? t('chat.err.api') : t('chat.err.offline'));
  } finally {
    chat.cardBusy.delete(pid);
    paintLog();
  }
}

/* --- the input ------------------------------------------------------------ */

/** Keep the typed text in the draft of the mode it was typed in. */
function keepDraft(text, persist = true) {
  const mode = inputMode();
  if (mode === 'job') chat.jobDraft = text;
  else if (mode === 'note') chat.noteDraft = text;
  else { chat.draft = text; if (persist) memory.set(CHAT_DRAFT_KEY, text); }
}

function setDraft(text) {
  ta.value = text;
  keepDraft(text);
  autogrow();
  paintSendState();
}

function setNote(on) {
  if (chat.note === on && !chat.jobNote) return;
  // Each mode keeps its own text: a half-written question is not turned into a note.
  keepDraft(ta.value, false);
  chat.jobNote = null;
  chat.note = on;
  ta.value = on ? chat.noteDraft : chat.draft;
  autogrow();
  paintComposer();
}

/** Enter (job = {job, partId, label}) or leave (null) the "note for a job" mode. */
function setJobNote(job) {
  if (!job && !chat.jobNote) return;
  keepDraft(ta.value, false);
  chat.note = false;
  chat.jobNote = job;
  ta.value = job ? chat.jobDraft : chat.draft;
  autogrow();
  paintComposer();
}

function sendFromInput() {
  const text = ta.value.trim();
  if (!text) return;
  if (chat.jobNote) { submitJob(chat.jobNote.job, chat.jobNote.partId, text); return; }
  if (chat.note) { submitNote(text); return; }
  if (!ready() || chat.busy || chat.remoteBusy) return;
  submit({text});
}

/* --- panel ---------------------------------------------------------------- */

const FOCUSABLE = 'a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])';

export async function openPanel({focus = true} = {}) {
  mount();
  chat.open = true;
  chat.unread = false;
  memory.set(CHAT_OPEN_KEY, '1');
  host.classList.add('open');
  panel.hidden = false;
  applyWindow();
  document.body.classList.toggle('chat-sheet', phone());
  panel.setAttribute('aria-modal', String(phone()));
  fitViewport();
  paintAll();
  loadQuestions();
  refreshChip();
  if (chat.stick) toBottom(); else log.scrollTop = chat.scrollTop;
  if (focus) {
    if (!inRow.hidden && !coarse()) ta.focus({preventScroll: true}); else panel.focus({preventScroll: true});
  }
  await Promise.all([loadInfo(), chat.convId && !chat.busy ? loadConversation(chat.convId, {quiet: chat.loaded}) : null]);
  if (chat.open && focus && document.activeElement === panel && !inRow.hidden && !coarse()) ta.focus({preventScroll: true});
}

export function closePanel({focus = true} = {}) {
  if (!panel || !chat.open) return;
  chat.scrollTop = log.scrollTop;
  chat.stick = nearBottom();
  chat.open = false;
  if (mic.rec) stopMic({discard: true});
  memory.set(CHAT_OPEN_KEY, '0');
  clearTimeout(chat.pollTimer);
  dropSettled();
  paintQs();
  host.classList.remove('open');
  panel.hidden = true;
  document.body.classList.remove('chat-sheet');
  paintFab();
  if (focus) fab.focus({preventScroll: true});
}

function onKeydown(event) {
  if (event.key === 'Escape') {
    // An open sheet or pop-up of the page is closed by the shell first.
    // (also while the sheet is still sliding away: its state is gone, it is on screen)
    if (state.sheet || state.peek || !document.getElementById('sheet').hidden) return;
    if (chat.view === 'list') { chat.view = 'chat'; paintHeader(); return; }
    event.preventDefault();
    closePanel();
    return;
  }
  // On a phone the panel is a modal sheet: Tab goes round inside it.
  if (event.key === 'Tab' && phone()) {
    const all = [...panel.querySelectorAll(FOCUSABLE)].filter((el) => !el.disabled && !el.hidden && !el.closest('[hidden]') && el.getClientRects().length);
    if (!all.length) return;
    const at = all.indexOf(document.activeElement);
    const to = event.shiftKey ? (at <= 0 ? all.at(-1) : null) : (at === -1 || at === all.length - 1 ? all[0] : null);
    if (to) { event.preventDefault(); to.focus(); }
  }
}

function mount() {
  if (host) return;
  host = document.createElement('div');
  host.id = 'chat-host';
  host.className = 'chat-host';
  host.innerHTML = `<button class="chat-fab" id="chat-fab" type="button" data-act="chat-toggle" aria-controls="chat-panel" aria-haspopup="dialog">${icon('chat')}<span class="chat-badge" id="chat-badge" aria-hidden="true" hidden></span></button>
    <section class="chat-panel" id="chat-panel" role="dialog" aria-modal="false" tabindex="-1" hidden>
      <header class="chat-hd">
        <h2 class="chat-title" id="chat-title"></h2>
        <button class="btn quiet icon" type="button" data-act="chat-new">${icon('plus')}</button>
        <button class="btn quiet icon" type="button" data-act="chat-list">${icon('clock')}</button>
        <span class="chat-more" id="chat-more"></span>
        <button class="btn quiet icon" type="button" data-act="chat-close">${icon('close')}</button>
      </header>
      <div class="chat-main">
        <section class="chat-qs" id="chat-qs" hidden></section>
        <div class="chat-log" id="chat-log" role="log" aria-live="polite" aria-relevant="additions text"></div>
        <div class="chat-convs" id="chat-convs" hidden></div>
      </div>
      <div class="chat-status" id="chat-status" role="status"></div>
      <div class="chat-chips" id="chat-chips" role="group" hidden></div>
      <div class="chat-off" id="chat-off" hidden></div>
      <div class="chat-compose" id="chat-compose">
        <div class="chat-ctxrow">
          <span class="chat-ctx" id="chat-ctx"></span>
          <span class="chat-notemark" id="chat-notemark" hidden><span></span><button class="chat-x" type="button" data-act="chat-note-off">${icon('close')}</button></span>
          <span class="chat-notemark chat-jobmark" id="chat-jobmark" hidden><span></span><button class="chat-x" type="button" data-act="chat-job-off">${icon('close')}</button></span>
          <button class="chat-quiet chat-notebtn" id="chat-notebtn" type="button" data-act="chat-note"></button>
        </div>
        <div class="chat-inrow" id="chat-inrow">
          <textarea class="chat-ta" id="chat-input" rows="1" enterkeyhint="send" autocomplete="off" autocapitalize="sentences"></textarea>
          <button class="btn pri icon chat-send" id="chat-send" type="button" data-act="chat-send">${icon('send')}</button>
          <button class="btn icon chat-stop" id="chat-stop" type="button" data-act="chat-stop" hidden>${icon('stop')}</button>
        </div>
        <p class="chat-micerr" id="chat-micerr" role="alert" hidden></p>
      </div>
      <footer class="chat-foot" id="chat-spend"></footer>
      ${GRIPS.map((g) => `<span class="chat-grip g-${g}" data-grip="${g}" aria-hidden="true"></span>`).join('')}
    </section>`;
  document.body.append(host);
  fab = host.querySelector('#chat-fab');
  badge = host.querySelector('#chat-badge');
  qsEl = host.querySelector('#chat-qs');
  panel = host.querySelector('#chat-panel');
  titleEl = host.querySelector('#chat-title');
  log = host.querySelector('#chat-log');
  convs = host.querySelector('#chat-convs');
  statusEl = host.querySelector('#chat-status');
  offBox = host.querySelector('#chat-off');
  composeBox = host.querySelector('#chat-compose');
  inRow = host.querySelector('#chat-inrow');
  ta = host.querySelector('#chat-input');
  sendBtn = host.querySelector('#chat-send');
  stopBtn = host.querySelector('#chat-stop');
  ctxEl = host.querySelector('#chat-ctx');
  noteMark = host.querySelector('#chat-notemark');
  jobMark = host.querySelector('#chat-jobmark');
  chipsEl = host.querySelector('#chat-chips');
  noteBtn = host.querySelector('#chat-notebtn');
  spendEl = host.querySelector('#chat-spend');
  micErrEl = host.querySelector('#chat-micerr');
  moreEl = host.querySelector('#chat-more');
  ta.value = chat.draft;
  panel.addEventListener('keydown', onKeydown);
  wireWindow();
  applyWindow();
  ta.addEventListener('input', () => {
    keepDraft(ta.value);
    autogrow();
    paintSendState();
  });
  ta.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
    // On a phone the keyboard's Enter is a new line; the Send button sends.
    if (coarse()) return;
    event.preventDefault();
    sendFromInput();
  });
  qsEl.addEventListener('input', (event) => {
    const form = event.target.closest('.chat-q-other');
    if (form) qs.draft.set(Number(form.dataset.qid), event.target.value);
  });
  qsEl.addEventListener('submit', (event) => {
    event.preventDefault();
    const form = event.target.closest('.chat-q-other');
    if (form) sendOther(Number(form.dataset.qid), form.querySelector('input').value);
  });
  qsEl.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || !event.target.matches?.('.chat-q-in')) return;
    event.stopPropagation(); // the field closes first, the panel on the next Escape
    const id = Number(event.target.closest('.chat-q-other').dataset.qid);
    qs.other.delete(id);
    paintQs();
    qsEl.querySelector(`[data-act="chat-q-other"][data-v="${id}"]`)?.focus({preventScroll: true});
  });
  qsEl.addEventListener('focusout', () => {
    setTimeout(() => { if (qs.pending && !qsEl.contains(document.activeElement)) paintQs(); }, 0);
  });
  log.addEventListener('scroll', () => { if (chat.open) chat.stick = nearBottom(); }, {passive: true});
  paintLabels();
  paintAll();
  autogrow();
}

/* --- actions -------------------------------------------------------------- */

export const actions = {
  'chat-toggle': () => {
    if (chat.open) closePanel(); else openPanel();
    return false;
  },
  'chat-close': () => { closePanel(); return false; },
  'chat-new': () => {
    if (chat.busy) return false;
    clearTimeout(chat.pollTimer);
    forgetConversation();
    chat.view = 'chat';
    chat.list = null;
    setNote(false);
    paintAll();
    if (!coarse()) ta.focus({preventScroll: true});
    return false;
  },
  'chat-list': () => {
    chat.view = chat.view === 'list' ? 'chat' : 'list';
    paintHeader();
    if (chat.view === 'list') { chat.list = null; paintConvs(); loadList(); }
    return false;
  },
  'chat-pick': async (v) => {
    const id = Number(v);
    if (!id || chat.busy) return false;
    chat.convId = id;
    memory.set(CHAT_CONV_KEY, id);
    chat.messages = [];
    chat.remoteBusy = false;
    chat.view = 'chat';
    chat.stick = true;
    paintAll();
    await loadConversation(id);
    return false;
  },
  'chat-send': () => { sendFromInput(); return false; },
  'chat-stop': async () => { await stopAnswer(); return false; },
  'chat-retry': () => { submit({retry: true}); return false; },
  'chat-stronger': () => { submit({regenerate: true}); return false; },
  'chat-confirm': async (v) => { await decide('confirm', Number(v)); return false; },
  'chat-reject': async (v) => { await decide('reject', Number(v)); return false; },
  'chat-undo': async (v) => { await decide('undo', Number(v)); return false; },
  'chat-note': () => {
    setNote(true);
    ta.focus({preventScroll: true});
    return false;
  },
  'chat-note-off': () => {
    setNote(false);
    ta.focus({preventScroll: true});
    return false;
  },
  // A chip of the part card's jobs: a note first (review), else the card at once.
  'chat-job': (v) => {
    const chip = offerChips().find((c) => c.job === v);
    if (!chip || !chat.offer) return false;
    if (chip.note) askJobNote(chip); else submitJob(chip.job, chat.offer.partId, '');
    return false;
  },
  'chat-job-off': () => {
    setJobNote(null);
    ta.focus({preventScroll: true});
    return false;
  },
  'chat-mic': () => { if (mic.working) return false; if (mic.rec) stopMic(); else startMic(); return false; },
  'chat-win-reset': () => {
    geom = null;
    memory.set(WIN_KEY, null);
    applyWindow();
    return false;
  },
  'chat-qs-fold': () => { qs.folded = !qs.folded; paintQs(); return false; },
  'chat-q-more': (v) => {
    const id = Number(v);
    if (qs.expanded.has(id)) qs.expanded.delete(id); else qs.expanded.add(id);
    paintQs();
    return false;
  },
  'chat-q-answer': (v) => {
    const [id, choice] = String(v).split(':').map(Number);
    qWrite(id, 'answer', {choice});
    return false;
  },
  'chat-q-other': (v) => {
    const id = Number(v);
    if (qs.other.has(id)) qs.other.delete(id); else qs.other.add(id);
    paintQs();
    qsEl.querySelector(`.chat-q-other[data-qid="${id}"] input`)?.focus({preventScroll: true});
    return false;
  },
  'chat-q-send': (v, el) => {
    sendOther(Number(v), el.closest('.chat-q-other')?.querySelector('input')?.value);
    return false;
  },
  'chat-q-skip': (v) => { qWrite(Number(v), 'dismiss'); return false; },
  'chat-fix-review': (v) => { openReview(Number(v)); return false; },
  'chat-fix-do': (v) => { reviewAnswer(Number(v), 0); return false; },
  'chat-fix-no': (v) => { reviewAnswer(Number(v), 1); return false; },
  'chat-fix-skip': (v) => {
    if (review && !review.busy && review.items[review.i]?.id === Number(v)) { review.skipped += 1; stepReview(); }
    return false;
  },
  'chat-fix-close': () => { review = null; paintQs(); loadFixTotals(); return false; },
  'chat-q-undo': (v) => { qWrite(Number(v), 'undo'); return false; },
  // A link chip: the browser follows the address; on a phone the sheet steps
  // aside so the screen is visible. The same address again replays the highlight.
  'chat-link': (v, el) => {
    if (el.getAttribute('href') === location.hash) hooks.replayHighlight?.();
    if (phone()) closePanel({focus: false});
    return false;
  },
};

/* --- start ---------------------------------------------------------------- */

function sendOther(id, text) {
  const value = String(text || '').trim();
  if (!value || value.length > Q_OTHER_MAX) return;
  qWrite(id, 'answer', {other: value});
}

function onRender() {
  if (!host) return;
  if (chat.lang !== language()) { paintLabels(); paintAll(); loadQuestions({force: true}); }
  scheduleChip();
}

export function initChat() {
  mount();
  document.body.classList.add('chat-on');
  hooks.afterRender = onRender;
  window.addEventListener('hashchange', scheduleChip);
  window.addEventListener('resize', () => { placeFab(); fitViewport(); applyWindow(); if (chat.open) { document.body.classList.toggle('chat-sheet', phone()); panel.setAttribute('aria-modal', String(phone())); } });
  window.visualViewport?.addEventListener('resize', fitViewport);
  window.visualViewport?.addEventListener('scroll', fitViewport);
  const cams = new ResizeObserver(placeFab);
  new MutationObserver(() => {
    placeFab();
    const cam = document.getElementById('pick-cam');
    if (cam) cams.observe(cam);
  }).observe(document.body, {childList: true});
  placeFab();
  loadInfo();
  startQuestions();
  // A desk keeps the panel open across a reload; a phone starts on the page.
  if (memory.get(CHAT_OPEN_KEY) === '1' && !phone()) openPanel({focus: false});
}
