/* Settings, the assistant's jobs and the history with undo (step U5).
 *
 * Supplier keys are typed here by the user, never in files on the server
 * (Piotr's requirement): a saved key comes back only as its last 4 chars.
 */

import {esc, fold, getJson, guarded, hideToast, hooks, icon, send, smooth, state, toast, loading} from './core.js';
import {LANGUAGES, fixed, language, number, setLanguage, t} from './i18n.js';
import {modulesSettings} from './modules.js';
import {kicadCard} from './pins.js';
import {githubCard} from './github-settings.js';
import {preciseCamera, setPreciseCamera} from './phonecam.js';
import {legendChanged} from './boxes.js';

const THEME_KEY = 'hub-theme';

const st = {
  loaded: false,
  loading: false,
  error: '',
  suppliers: [],
  prices: {order: [], available: []},
  instructions: null,
  profile: null,
  recovery: [],
  // inventory settings (mock-up 28): box level names, approximate thresholds
  inv: {box_levels: ['Karton', 'Kuweta', 'Przegroda'], approx: {few: 10, lots: 100, low: 8}},
  catSel: null, // selected category id
  catMode: '', // '' | rename | move | merge | new
  lastBatch: '', // the last inventory-settings write, for its Undo button
  data: null, // Data and backups: {now, store_schema, kept}
  restore: null, // an uploaded backup waiting for the confirmation: {upload, manifest, now}
  restoring: false,
  tests: {}, // supplier key → test result
  showBase: false,
};

const jobs = {loaded: false, list: [], pending: {}, error: '', filter: '', more: {}};
// The assistant on the user's computer, scheduled by the hub (ADR-031).
const ast = {data: null, error: ''};
const KINDS = ['recognize', 'rate', 'enrich', 'project_draft'];

export async function loadAssistant() {
  try {
    ast.data = await getJson('/api/assistant');
    ast.error = '';
  } catch (error) {
    ast.error = error.message;
  }
  hooks.render();
}
// what: '' | 'added' | 'changed' | 'removed'; find: text filter; oldest: oldest first.
const HIST_PAGE = 50;
export const hist = {loaded: false, entries: [], error: '', actor: '', part: null, what: '', find: '', oldest: false, limit: HIST_PAGE};

export async function loadSettings() {
  if (st.loading) return;
  st.loading = true;
  try {
    const [suppliers, prices, instructions, profile, recovery, inv] = await Promise.all([
      getJson('/api/settings/suppliers'),
      getJson('/api/settings/prices'),
      getJson('/api/settings/agent-instructions'),
      getJson('/api/rating/profile').catch(() => null),
      getJson('/api/settings/recovery-boxes'),
      getJson('/api/settings/inventory').catch(() => null),
    ]);
    if (inv) st.inv = inv;
    st.data = await getJson('/api/settings/backups').catch(() => null);
    st.suppliers = suppliers.suppliers || [];
    st.prices = prices;
    st.instructions = instructions;
    st.profile = profile;
    st.recovery = recovery.boxes || [];
    st.error = '';
    loadAssistant();
  } catch (error) {
    st.error = error.message;
  }
  st.loaded = true;
  st.loading = false;
  hooks.render();
}

export async function loadJobs() {
  loadAssistant();
  try {
    const out = await getJson('/api/jobs?limit=100');
    jobs.list = out.jobs || [];
    jobs.pending = out.pending || {};
    jobs.error = '';
  } catch (error) {
    jobs.error = error.message;
  }
  jobs.loaded = true;
  hooks.render();
}

export async function loadHistory() {
  try {
    const actor = hist.actor ? `&actor=${hist.actor}` : '';
    const part = hist.part ? `&part=${hist.part}` : '';
    // 300, not 100: the filters below work on what was read.
    hist.entries = (await getJson(`/api/history?limit=300${actor}${part}`)).entries || [];
    hist.error = '';
  } catch (error) {
    hist.error = error.message;
  }
  hist.loaded = true;
  hooks.render();
}

const when = (iso) => {
  if (!iso) return '';
  const date = new Date(iso.includes('T') ? iso : `${iso.replace(' ', 'T')}Z`);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString(language(), {dateStyle: 'medium', timeStyle: 'short'});
};

/* --- settings ------------------------------------------------------------ */

function supplierState(s) {
  if (!s.enabled) return ['off', t('set.sup.disabled')];
  if (!s.needs_key) return ['on', t(s.unofficial ? 'set.sup.unofficial' : 'set.sup.no_key_needed')];
  return s.configured ? ['on', t('set.sup.connected')] : ['off', t('set.sup.no_key')];
}

const GIVES = ['price', 'photo', 'datasheet', 'params', 'stock'];

/** What the supplier gives you (mock-ups 24, 25), as declared by its client. */
function givesChips(s) {
  if (!s.gives) return '';
  return `<div class="col" style="gap:6px"><span class="lbl">${esc(t('set.sup.gives'))}</span><div class="row wrap" style="gap:6px">
    ${GIVES.map((g) => `<span class="chip${s.gives.includes(g) ? ' gives' : ' nogive'}">${esc(t(`set.sup.give.${g}`))}</span>`).join('')}</div></div>`;
}

function supplierCard(s) {
  const [cls, label] = supplierState(s);
  const test = st.tests[s.key];
  const fields = Object.keys(s.fields || {}).length ? Object.keys(s.fields) : (s.needs_key ? (s.key === 'tme' ? ['token', 'secret'] : ['api_key']) : []);
  const inputs = fields.map((f) => `<label class="fld"><span>${esc(t(`set.sup.field.${f}`))}</span>
      <input class="inp" type="password" name="${f}" autocomplete="off" placeholder="${esc(s.fields?.[f] || t('set.sup.empty'))}"></label>`).join('');
  return `<form class="card col" style="gap:12px" data-form="supplier" data-key="${s.key}">
    <div class="row wrap" style="justify-content:space-between"><h3 class="h3">${esc(s.name)}</h3>
      <span class="st ${cls}">${esc(label)}</span></div>
    <p class="sm mut">${esc(s.where || '')}</p>
    ${givesChips(s)}
    ${inputs ? `<div class="two">${inputs}</div><p class="sm mut">${esc(t('set.sup.keys_hint'))}</p>` : ''}
    ${test ? `<p class="sm ${test.ok ? 'tt' : 'vt'}">${esc(test.ok
      ? t('set.sup.test_ok', {n: test.found, price: test.price ? `${test.price.price} ${test.price.currency}` : '—'})
      : t('set.sup.test_bad', {error: test.error || '—'}))}</p>` : ''}
    <div class="row wrap">
      ${inputs ? `<button class="btn pri" type="submit">${esc(t('card.save'))}</button>` : ''}
      <button class="btn" type="button" data-act="sup-test" data-v="${s.key}">${esc(t('set.sup.test'))}</button>
      <button class="btn quiet" type="button" data-act="sup-enable" data-v="${s.key}">${esc(t(s.enabled ? 'set.sup.disable' : 'set.sup.enable'))}</button>
    </div></form>`;
}

function pricesCard() {
  const names = Object.fromEntries((st.prices.available || []).map((p) => [p.key, p.name]));
  const order = st.prices.order || [];
  const rest = (st.prices.available || []).map((p) => p.key).filter((k) => !order.includes(k));
  const row = (key, i, on) => `<div class="row" style="gap:8px">
      <span class="chip no">${on ? i + 1 : '–'}</span><b class="grow">${esc(names[key] || key)}</b>
      ${on ? `<button class="btn quiet icon" data-act="price-up" data-v="${key}" aria-label="↑" ${i === 0 ? 'disabled' : ''}>↑</button>
        <button class="btn quiet" data-act="price-off" data-v="${key}">${esc(t('set.prices.off'))}</button>`
        : `<button class="btn quiet" data-act="price-on" data-v="${key}">${esc(t('set.prices.on'))}</button>`}</div>`;
  return `<section class="card col" style="gap:8px"><h3 class="h3">${esc(t('set.prices.title'))}</h3>
    <p class="sm mut">${esc(t('set.prices.hint'))}</p>
    ${order.map((k, i) => row(k, i, true)).join('')}${rest.map((k) => row(k, 0, false)).join('')}</section>`;
}

function assistantCard() {
  const ins = st.instructions;
  if (!ins) return '';
  return `<section class="card col" style="gap:12px">
    <div class="row wrap" style="justify-content:space-between"><h3 class="h3">${esc(t('set.ai.base'))}</h3>
      <span class="chip no">${esc(t('set.ai.version', {v: ins.version}))}</span></div>
    <p class="sm mut">${esc(t('set.ai.base_hint'))}</p>
    <div><button class="btn ghost" data-act="ai-base">${esc(t(st.showBase ? 'set.ai.hide' : 'set.ai.show'))}</button></div>
    ${st.showBase ? `<pre class="pre">${esc(ins.base)}</pre>` : ''}
    <form class="col form" data-form="ai-user">
      <label class="fld"><span>${esc(t('set.ai.user'))}</span>
        <textarea class="inp" name="user" rows="6" placeholder="${esc(t('set.ai.user_ph'))}">${esc(ins.user || '')}</textarea></label>
      <div class="row end"><button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>
    ${st.profile ? `<div class="hr"></div><div class="row wrap" style="justify-content:space-between"><b>${esc(t('set.ai.profile'))}</b>
      <span class="chip no">${esc(t('set.ai.version', {v: st.profile.version}))}</span></div>
      <p class="sm mut">${esc(t('set.ai.profile_hint'))}</p>` : ''}
    </section>${engineCard()}${scheduleCard()}`;
}

function agentLine(a) {
  if (a.engine === 'api' && a.api?.ready) {
    if (a.paused) return ['off', t('ast.paused')];
    if (a.busy) return ['busy', t('ast.busy', {kind: t(`jobs.kind.${a.busy.kind}`)})];
    if (!a.bench_id || !a.online || !a.agent?.ok) return ['on', t('ast.api_only')];
  }
  if (!a.bench_id) return ['off', t('ast.no_bench')];
  if (!a.online) return ['off', t('ast.offline')];
  if (!a.agent?.ok) return ['err', t('ast.no_agent', {error: a.agent?.error || '—'})];
  if (a.paused) return ['off', t('ast.paused')];
  if (a.busy) return ['busy', t('ast.busy', {kind: t(`jobs.kind.${a.busy.kind}`)})];
  return ['on', t('ast.ready', {v: a.agent.version || ''})];
}

/** Who recognises photos (ADR-039): the bench assistant or the hub with an API key. */
function engineCard() {
  const a = ast.data;
  if (!a) return '';
  const api = a.engine === 'api';
  const opt = (v, label, hint) => `<label class="row" style="align-items:flex-start;gap:8px"><input type="radio" name="engine" value="${v}"${(api ? 'api' : 'agent') === v ? ' checked' : ''}>
    <span class="col"><b>${esc(t(label))}</b><span class="sm mut">${esc(t(hint))}</span></span></label>`;
  return `<div class="setgrid"><form class="card col" style="gap:12px" data-form="ai-engine">
      <h3 class="h3">${esc(t('ast.engine'))}</h3>
      ${opt('agent', 'ast.engine_agent', 'ast.engine_agent_hint')}
      ${opt('api', 'ast.engine_api', 'ast.engine_api_hint')}
      <label class="fld"><span>${esc(t('ast.api_model'))}</span><input class="inp" name="api_model" value="${esc(a.api_model || '')}" placeholder="${esc(a.api?.default_model || '')}"></label>
      ${api && !a.api?.ready ? `<p class="sm" style="color:var(--verm-t)">${esc(t('ast.api_no_key'))}</p>` : ''}
      <div class="row end"><button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>
    <form class="card col" style="gap:12px" data-form="ai-key">
      <h3 class="h3">${esc(t('ast.api_key'))}</h3>
      <p class="sm mut">${esc(a.api?.key ? t('ast.api_key_set', {hint: a.api.key}) : t('ast.api_key_none'))}</p>
      <input class="inp" name="key" type="password" autocomplete="off" aria-label="${esc(t('ast.api_key'))}" placeholder="sk-ant-…">
      <p class="sm mut">${esc(t('ast.api_key_hint'))}</p>
      <div class="row end">${a.api?.key ? `<button class="btn ghost" type="submit" name="clear" value="1">${esc(t('ast.api_key_clear'))}</button>` : ''}
        <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form></div>`;
}

function scheduleCard() {
  const a = ast.data;
  if (!a) return ast.error ? `<div class="empty">${esc(ast.error)}</div>` : '';
  const [cls, label] = agentLine(a);
  const benches = [`<option value="">${esc(t('ast.bench_none'))}</option>`, ...a.benches.map((b) => `<option value="${esc(b.id)}"${b.id === a.bench_id ? ' selected' : ''}>${esc(b.name)}${b.online ? '' : ` (${esc(t('ast.offline_short'))})`}</option>`)].join('');
  const rows = KINDS.map((k) => {
    const r = a.schedule[k];
    return `<div class="col" style="gap:6px"><label class="row"><input type="checkbox" name="${k}.enabled"${r.enabled ? ' checked' : ''}> <b>${esc(t(`jobs.kind.${k}`))}</b></label>
      <div class="row wrap" style="gap:8px">
        <label class="row sm">${esc(t('ast.from'))} <input class="inp" type="time" name="${k}.start" value="${esc(r.start)}"></label>
        <label class="row sm">${esc(t('ast.to'))} <input class="inp" type="time" name="${k}.end" value="${esc(r.end)}"></label>
        <label class="row sm">${esc(t('ast.every'))} <input class="inp num" type="number" min="5" max="1440" name="${k}.every_min" value="${r.every_min}"> min</label>
        <label class="row sm">${esc(t('ast.limit'))} <input class="inp num" type="number" min="1" name="${k}.limit" value="${r.limit}"></label>
        <label class="row sm">${esc(t('ast.per_day'))} <input class="inp num" type="number" min="1" max="100" name="${k}.per_day" value="${r.per_day ?? ''}"></label></div>
      <span class="sm mut">${esc(t('ast.day_max', {n: (r.per_day || 0) * r.limit, today: a.today?.[k] ?? 0, of: r.per_day ?? '—'}))}</span></div>`;
  }).join('');
  return `<form class="card col" style="gap:12px" data-form="ai-schedule">
    <div class="row wrap" style="justify-content:space-between"><h3 class="h3">${esc(t('ast.title'))}</h3><span class="st ${cls}">${esc(label)}</span></div>
    <p class="sm mut">${esc(t('ast.hint'))}</p>
    <label class="fld"><span>${esc(t('ast.bench'))}</span><select class="inp" name="bench_id">${benches}</select></label>
    <p class="sm mut">${esc(t('ast.bench_hint'))}</p>
    <div class="hr"></div>${rows}
    <p class="sm mut">${esc(t('ast.window_hint', {tz: a.timezone}))}</p>
    <label class="row"><input type="checkbox" name="sweep"${a.sweep ? ' checked' : ''}> ${esc(t('ast.sweep'))}</label>
    <label class="row"><input type="checkbox" name="paused"${a.paused ? ' checked' : ''}> ${esc(t('ast.pause'))}</label>
    <div class="row end"><button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
}

const WAKE_MSG = {daily_limit: 'ast.w.daily_limit', started: 'ast.w.started', after_current: 'ast.w.after', offline: 'ast.w.offline', no_bench: 'ast.w.no_bench',
  no_agent: 'ast.w.no_agent', paused: 'ast.w.paused', nothing: 'ast.w.nothing'};

export function wakeToast(out, created = null) {
  if (!out) return;
  const head = created != null ? `${t('ast.ds_created', {n: created})} ` : '';
  toast(head + t(WAKE_MSG[out.status] || 'ast.w.after'));
  loadAssistant();
}

function runsLog(a) {
  const runs = a?.runs || [];
  if (!runs.length) return `<div class="empty">${esc(t('ast.runs_none'))}</div>`;
  const cls = {done: 'on', failed: 'err', lost: 'err', running: 'busy', sent: 'busy'};
  return runs.map((r) => `<div class="job"><span class="st ${cls[r.state] || 'off'}"></span>
    <div class="col grow" style="gap:4px"><div class="row wrap"><b>${esc(t(`jobs.kind.${r.kind}`))}</b>
      <span class="chip no">${esc(t(`ast.trigger.${r.trigger}`))}</span>
      <span class="sm mut">${esc(t(`ast.state.${r.state}`))} · ${esc(when(r.started_at))}${r.finished_at ? ` → ${esc(when(r.finished_at))}` : ''}
        · ${esc(t('ast.counts', {a: r.pending_before, b: r.pending_after ?? '…'}))}</span></div>
      ${r.summary ? `<p class="sm">${esc(r.summary)}</p>` : ''}
      ${r.log ? `<details><summary class="sm mut">${esc(t('ast.show_log'))}</summary><pre class="pre">${esc(r.log)}</pre></details>` : ''}</div></div>`).join('');
}

function storageCard() {
  const rows = st.recovery.map((b, i) => `<div class="row"><span class="chip bx">${esc(t('rec.box', {n: b.box}))}</span>
      <span class="grow"></span>
      <label class="row sm">${esc(t('set.store.slots'))}
        <input class="inp num" type="number" min="1" max="99" value="${b.slots}" data-recbox="${i}"></label></div>`).join('');
  return `<section class="card col" style="gap:10px"><h3 class="h3">${esc(t('set.store.recovery'))}</h3>
    <p class="sm mut">${esc(t('set.store.recovery_hint'))}</p>${rows}
    <div class="row wrap"><button class="btn" data-act="recbox-add">${icon('plus')}${esc(t('rec.add_box'))}</button>
      ${st.recovery.length > 1 ? `<button class="btn quiet" data-act="recbox-remove">${esc(t('set.store.remove_last'))}</button>` : ''}
      <button class="btn pri" data-act="recbox-save">${esc(t('card.save'))}</button></div></section>`;
}

/* --- inventory settings (mock-up 28) --------------------------------------- */

function undoLine() {
  return st.lastBatch ? `<div class="row wrap sm"><span class="mut grow">${esc(t('set.inv.undo_hint'))}</span>
    <button class="btn quiet" data-act="inv-undo">${esc(t('hist.undo'))}</button></div>` : '';
}

function boxNamingCard() {
  const lv = st.inv.box_levels;
  const codes = ['set.inv.code1', 'set.inv.code2', 'set.inv.code3'];
  const fields = lv.map((name, i) => `<label class="fld"><span>${esc(t('set.inv.level', {n: i + 1}))}</span>
      <input class="inp" name="l${i}" value="${esc(name)}" maxlength="40" required>
      <span class="sm mut">${esc(t('set.inv.code'))}: ${esc(t(codes[i]))}</span></label>`).join('');
  return `<form class="card col" style="gap:12px" data-form="inv-levels"><h3 class="h3">${esc(t('set.inv.naming'))}</h3>
    <div class="three">${fields}</div>
    <div class="row wrap sm"><span class="mut">${esc(t('set.inv.preview'))}</span><span class="chip bx">A/A3/07</span>
      <span class="mut">“${esc(`${lv[0]} A · ${lv[1]} A3 · ${lv[2]} 07`)}”</span></div>
    <p class="sm mut">${esc(t('set.inv.naming_hint'))}</p>
    <div class="row wrap"><button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
}

/** Which letters are collecting containers for bags (ADR-043): a part put in
 * one is found by the # on its bag label, so the hub does not ask for a compartment. */
function bagChecks() {
  const codes = st.inv.box_codes || [];
  if (!codes.length) return '';
  const boxes = codes.map((c) => `<label class="row sm" style="gap:6px"><input type="checkbox" name="bags" value="${esc(c.code)}"${c.bags ? ' checked' : ''}>
      <b>${esc(c.code)}</b></label>`).join('');
  return `<div class="col" style="gap:6px"><b class="sm">${esc(t('set.inv.bags_title'))}</b>
    <div class="row wrap" style="gap:14px">${boxes}</div>
    <p class="sm mut">${esc(t('set.inv.bags_hint'))}</p></div>`;
}

/** What the letters of box codes mean — the legend on the boxes screen. */
function boxCodesCard() {
  const lines = (st.inv.box_codes || []).map((c) => `${c.code} = ${c.text}`).join('\n');
  return `<form class="card col" style="gap:12px" data-form="inv-codes"><h3 class="h3">${esc(t('set.inv.codes'))}</h3>
    <p class="sm mut">${esc(t('set.inv.codes_hint'))}</p>
    <textarea class="inp" name="codes" rows="7" placeholder="${esc(t('set.inv.codes_ph'))}">${esc(lines)}</textarea>
    ${bagChecks()}
    <div class="row wrap"><button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
}

function catKids() {
  const kids = new Map();
  for (const c of state.snap?.categories || []) {
    if (!kids.has(c.parent ?? null)) kids.set(c.parent ?? null, []);
    kids.get(c.parent ?? null).push(c);
  }
  for (const list of kids.values()) list.sort((a, b) => a.name.localeCompare(b.name, language()));
  return kids;
}

/** Category ids under `id` (the category itself included). */
function subtree(id, kids) {
  const out = new Set([id]);
  const walk = (x) => { for (const c of kids.get(x) || []) { out.add(c.id); walk(c.id); } };
  walk(id);
  return out;
}

function catOptions(kids, skip = new Set(), selected = null) {
  const rows = [];
  const walk = (parent, depth) => {
    for (const c of kids.get(parent) || []) {
      if (skip.has(c.id)) continue;
      rows.push(`<option value="${c.id}"${c.id === selected ? ' selected' : ''}>${' '.repeat(depth)}${esc(c.name)}</option>`);
      walk(c.id, depth + 1);
    }
  };
  walk(null, 0);
  return rows.join('');
}

function categoriesCard() {
  const cats = state.snap?.categories || [];
  const kids = catKids();
  const rows = [];
  const walk = (parent, depth) => {
    for (const c of kids.get(parent) || []) {
      const on = c.id === st.catSel;
      rows.push(`<button class="catrow${on ? ' on' : ''}" style="padding-left:${12 + depth * 20}px" data-act="inv-cat" data-v="${c.id}">
        <span class="grow">${esc(c.name)}</span><span class="sm mut">${number(c.total ?? c.n ?? 0)}</span></button>`);
      walk(c.id, depth + 1);
    }
  };
  walk(null, 0);
  const sel = state.catById.get(st.catSel);
  let panel = '';
  if (st.catMode === 'new') {
    panel = `<form class="col" style="gap:8px" data-form="inv-cat-new">
      <label class="fld"><span>${esc(t('set.inv.cat_name'))}</span><input class="inp" name="name" maxlength="80" required></label>
      <label class="fld"><span>${esc(t('set.inv.cat_parent'))}</span><select class="inp" name="parent">
        <option value="">${esc(t('set.inv.top'))}</option>${catOptions(kids, new Set(), st.catSel)}</select></label>
      <div class="row wrap end"><button class="btn ghost" type="button" data-act="inv-cat-mode" data-v="">${esc(t('common.cancel'))}</button>
        <button class="btn pri" type="submit">${esc(t('set.inv.create'))}</button></div></form>`;
  } else if (sel) {
    const head = `<div class="row wrap"><span class="col grow" style="gap:0"><b>${esc(sel.name)}</b><span class="sm mut">${esc(t('set.inv.selected'))}</span></span>
      <button class="btn${st.catMode === 'rename' ? ' on' : ''}" data-act="inv-cat-mode" data-v="rename">${esc(t('set.inv.rename'))}</button>
      <button class="btn${st.catMode === 'move' ? ' on' : ''}" data-act="inv-cat-mode" data-v="move">${esc(t('set.inv.move'))}</button>
      <button class="btn${st.catMode === 'merge' ? ' on' : ''}" data-act="inv-cat-mode" data-v="merge">${esc(t('set.inv.merge'))}</button>
      ${(state.snap?.sections || []).length > 1 ? `<button class="btn${st.catMode === 'section' ? ' on' : ''}" data-act="inv-cat-mode" data-v="section">${esc(t('set.inv.section'))}: ${esc((state.snap.sections.find((x) => x.id === sel.sec) || state.snap.sections[0]).name)}</button>` : ''}</div>`;
    let body = '';
    if (st.catMode === 'rename') {
      body = `<form class="row wrap" data-form="inv-cat-rename"><input class="inp grow" name="name" value="${esc(sel.name)}" maxlength="80" required aria-label="${esc(t('set.inv.rename'))}" autocomplete="off" spellcheck="false">
        <button class="btn pri" type="submit">${esc(t('card.save'))}</button></form>`;
    } else if (st.catMode === 'move') {
      body = `<form class="row wrap" data-form="inv-cat-move"><select class="inp grow" name="parent" aria-label="${esc(t('set.inv.move'))}">
          <option value="">${esc(t('set.inv.top'))}</option>${catOptions(kids, subtree(sel.id, kids), sel.parent)}</select>
        <button class="btn pri" type="submit">${esc(t('set.inv.move_here'))}</button></form>`;
    } else if (st.catMode === 'section') {
      body = `<form class="col" style="gap:8px" data-form="inv-cat-section"><div class="row wrap"><select class="inp grow" name="section" aria-label="${esc(t('set.inv.section'))}">
          <option value=""${sel.own_sec == null ? ' selected' : ''}>${esc(t(sel.parent == null ? 'set.inv.section_first' : 'set.inv.section_inherit'))}</option>
          ${state.snap.sections.map((x) => `<option value="${x.id}"${sel.own_sec === x.id ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}</select>
        <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div>
        <p class="sm mut">${esc(t('set.inv.section_hint'))}</p></form>`;
    } else if (st.catMode === 'merge') {
      const moving = sel.n || 0;
      body = `<form class="col" style="gap:8px" data-form="inv-cat-merge"><select class="inp" name="into" required aria-label="${esc(t('set.inv.merge'))}">
          <option value="">${esc(t('set.inv.merge_pick'))}</option>${catOptions(kids, subtree(sel.id, kids))}</select>
        <p class="sm mut">${esc(t('set.inv.merge_hint', {name: sel.name, n: moving}))}</p>
        <div class="row wrap end"><button class="btn pri" type="submit">${esc(t('set.inv.merge_go'))}</button></div></form>`;
    }
    panel = `<div class="card col inset" style="gap:10px">${head}${body}</div>`;
  }
  return `<section class="card col" style="gap:10px">
    <div class="row wrap"><h3 class="h3 grow">${esc(t('set.inv.categories', {n: cats.length}))}</h3>
      <button class="btn quiet" data-act="inv-cat-mode" data-v="new">${icon('plus')}${esc(t('set.inv.new'))}</button></div>
    ${cats.length ? `<div class="catlist">${rows.join('')}</div>` : `<p class="mut">${esc(t('set.inv.no_cats'))}</p>`}
    ${panel}${undoLine()}</section>`;
}

/** Sections above the category tree (ADR-044): rename, change what matters
 * about their things, add your own. */
function sectionsCard() {
  const secs = state.snap?.sections || [];
  if (!secs.length) return '';
  const cats = state.snap?.categories || [];
  const used = (id) => cats.filter((c) => (c.sec ?? secs[0].id) === id).length;
  const modes = (sel) => ['quantity', 'capability'].map((m) => `<option value="${m}"${sel === m ? ' selected' : ''}>${esc(t(`set.sec.mode.${m}`))}</option>`).join('');
  const rows = secs.map((x) => `<form class="secrow" data-form="inv-sec"><input type="hidden" name="id" value="${x.id}">
      <input class="inp" name="name" value="${esc(x.name)}" maxlength="40" required aria-label="${esc(t('set.sec.name'))}" autocomplete="off">
      <select class="inp" name="mode" aria-label="${esc(t('set.sec.mode'))}">${modes(x.mode)}</select>
      <label class="row sm"><input type="checkbox" name="for_projects"${x.for_projects ? ' checked' : ''}>${esc(t('set.sec.for_projects'))}</label>
      <span class="row"><span class="sm mut">${esc(t('set.sec.cats', {n: used(x.id)}))}</span>
        <button class="btn pri" type="submit">${esc(t('card.save'))}</button>
        ${used(x.id) || secs.length < 2 ? '' : `<button class="btn ghost" type="button" data-act="inv-sec-del" data-v="${x.id}" aria-label="${esc(t('set.sec.delete'))}">${icon('trash')}</button>`}</span></form>`).join('');
  return `<section class="card col" style="gap:10px">
    <h3 class="h3">${esc(t('set.sec.title', {n: secs.length}))}</h3>
    <p class="sm mut">${esc(t('set.sec.hint'))}</p>
    <div class="col" style="gap:0">${rows}</div>
    <form class="secrow" data-form="inv-sec-new">
      <input class="inp" name="name" maxlength="40" required placeholder="${esc(t('set.sec.new'))}" aria-label="${esc(t('set.sec.new'))}" autocomplete="off">
      <select class="inp" name="mode" aria-label="${esc(t('set.sec.mode'))}">${modes('quantity')}</select>
      <label class="row sm"><input type="checkbox" name="for_projects" checked>${esc(t('set.sec.for_projects'))}</label>
      <button class="btn" type="submit">${icon('plus')}${esc(t('set.inv.create'))}</button></form>
    ${undoLine()}</section>`;
}

async function secWrite(method, url, body) {
  const out = await guarded(() => send(method, url, body), t('card.saved'));
  if (!out) return null;
  // The answer carries the fresh sections and every category's section.
  if (state.snap) {
    state.snap.sections = out.sections;
    for (const c of out.categories || []) {
      const cat = state.catById.get(c.id);
      if (cat) { cat.sec = c.sec; cat.own_sec = c.own_sec; }
    }
  }
  st.lastBatch = out.batch || '';
  hooks.reload?.();
  return out;
}

function approxCard() {
  const a = st.inv.approx;
  const num = (name, value) => `<input class="inp num" type="number" min="0" max="100000" name="${name}" value="${value}">`;
  return `<form class="card col" style="gap:12px" data-form="inv-approx"><h3 class="h3">${esc(t('set.inv.approx'))}</h3>
    <p class="sm mut">${esc(t('set.inv.approx_hint'))}</p>
    <div class="row wrap" style="gap:16px">
      <label class="row sm">${esc(t('set.inv.few'))} &lt; ${num('few', a.few)}</label>
      <label class="row sm">${esc(t('set.inv.plenty'))}</label>
      <label class="row sm">${esc(t('set.inv.lots'))} &gt; ${num('lots', a.lots)}</label></div>
    <label class="row sm"><b>~</b>${num('low', a.low)}<span class="mut">${esc(t('set.inv.low_hint'))}</span></label>
    <div class="row wrap"><button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
}

async function invWrite(method, url, body) {
  const out = await guarded(() => send(method, url, body), t('card.saved'));
  if (!out) return null;
  st.inv = {box_levels: out.box_levels, approx: out.approx, box_codes: out.box_codes || []};
  legendChanged(st.inv.box_codes);
  st.lastBatch = out.batch || '';
  hooks.reload?.();
  return out;
}

/* --- data and backups (mock-up 29) ----------------------------------------- */

const COUNT_KEYS = ['part', 'stock', 'location', 'category', 'media', 'project', 'intake_item', 'history'];

function countsTable(before, after) {
  const rows = COUNT_KEYS.filter((k) => before?.[k] != null || after?.[k] != null)
    .map((k) => `<tr><td>${esc(t(`set.data.count.${k}`))}</td><td class="num">${number(before?.[k] ?? 0)}</td><td class="num">${number(after?.[k] ?? 0)}</td></tr>`).join('');
  return `<table class="counts"><thead><tr><th></th><th class="num">${esc(t('set.data.now'))}</th><th class="num">${esc(t('set.data.in_backup'))}</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function dataCards() {
  const now = st.data?.now?.counts || {};
  const kept = st.data?.kept || [];
  const r = st.restore;
  const mb = (b) => `${fixed(b / 1048576, 1)} MB`;
  const backupCard = `<section class="card col" style="gap:12px"><span class="lbl">${esc(t('set.data.backup'))}</span>
    <p class="sm mut">${esc(t('set.data.now_line', {parts: number(now.part ?? 0), media: number(now.media ?? 0), items: number(now.intake_item ?? 0)}))}</p>
    <div class="row wrap"><a class="btn pri lg" href="/api/settings/backup" download>${icon('file')}${esc(t('set.data.download'))}</a>
      <a class="btn lg" href="/api/settings/export.csv" download>${esc(t('set.data.csv'))}</a></div>
    <p class="sm mut">${esc(t('set.data.backup_hint'))}</p>
    ${kept.length ? `<span class="lbl">${esc(t('set.data.kept'))}</span><div class="col" style="gap:4px">${kept.map((k) => `<div class="row wrap sm">
      <span class="grow">${esc(when(k.at))} · ${esc(k.name)} · ${esc(mb(k.bytes))}</span>
      <a class="btn quiet" href="/api/settings/backups/${encodeURIComponent(k.name)}" download>${esc(t('set.data.get'))}</a></div>`).join('')}</div>` : ''}</section>`;
  let restoreBody;
  if (!r) {
    restoreBody = `<div class="banner warnb"><span class="wtri"></span><span class="grow sm"><b>${esc(t('set.data.restore'))}</b> ${esc(t('set.data.restore_warn'))}</span>
      <label class="btn">${esc(t('set.data.restore_pick'))}<input type="file" accept=".zip,application/zip" data-upload="restore-zip" hidden></label></div>`;
  } else {
    const m = r.manifest;
    restoreBody = `<form class="col" style="gap:12px" data-form="restore">
      <p class="sm">${esc(t('set.data.backup_from', {when: when(m.created_at), version: m.app_version || '?', schema: m.store_schema, here: st.data?.store_schema ?? '?'}))}</p>
      ${m.migrate ? `<p class="sm mut">${esc(t('set.data.will_migrate'))}</p>` : ''}
      ${countsTable(r.now?.counts, m.counts)}
      <p class="sm vt">${esc(t('set.data.replace_warn'))}</p>
      <label class="fld"><span>${esc(t('set.data.type_word', {word: t('set.data.word')}))}</span>
        <input class="inp" name="confirm" autocomplete="off" required></label>
      <div class="row wrap end"><button class="btn ghost" type="button" data-act="restore-cancel">${esc(t('common.cancel'))}</button>
        <button class="btn danger" type="submit"${st.restoring ? ' disabled' : ''}>${esc(t(st.restoring ? 'set.data.restoring' : 'set.data.restore_go'))}</button></div></form>`;
  }
  const restoreCard = `<section class="card col" style="gap:12px"><span class="lbl">${esc(t('set.data.restore_title'))}</span>${restoreBody}</section>`;
  const later = `<section class="card col" style="gap:6px"><span class="lbl">${esc(t('set.data.import'))}</span>
    <p class="sm mut">${esc(t('set.data.import_later'))}</p></section>`;
  return `${backupCard}${restoreCard}${later}`;
}

export const uploads = {
  'restore-zip': async (file) => {
    const body = new FormData();
    body.append('file', file, file.name || 'backup.zip');
    toast(t('set.data.checking'));
    const out = await guarded(() => send('POST', '/api/settings/restore/upload', body));
    hideToast();
    if (out) st.restore = out;
  },
};

function lookCard() {
  const langs = LANGUAGES.map((code) => `<button data-act="lang" data-v="${code}" class="${code === language() ? 'on' : ''}">${esc(t(`lang.${code}`))}</button>`).join('');
  const theme = localStorage.getItem(THEME_KEY) || 'dark';
  const big = document.body.classList.contains('bigtext');
  const bench = document.body.classList.contains('benchmode');
  return `<section class="card col" style="gap:12px">
    <div class="row wrap"><b class="grow">${esc(t('lang.label'))}</b><div class="seg">${langs}</div></div>
    <p class="sm mut">${esc(t('set.look.translate'))}</p>
    <div class="row wrap"><b class="grow">${esc(t('set.look.theme'))}</b><div class="seg">
      <button data-act="set-theme" data-v="dark" class="${theme === 'dark' ? 'on' : ''}">${esc(t('set.look.dark'))}</button>
      <button data-act="set-theme" data-v="light" class="${theme === 'light' ? 'on' : ''}">${esc(t('set.look.light'))}</button>
      <button data-act="set-theme" data-v="system" class="${theme === 'system' ? 'on' : ''}">${esc(t('set.look.system'))}</button></div></div>
    <div class="row wrap"><b class="grow">${esc(t('set.look.text'))}</b><div class="seg">
      <button data-act="set-text" data-v="normal" class="${big ? '' : 'on'}" aria-label="${esc(t('set.look.text_normal'))}">A</button>
      <button data-act="set-text" data-v="big" class="${big ? 'on' : ''}" aria-label="${esc(t('set.look.text_big'))}" style="font-size:20px">A</button></div></div>
    <div class="row wrap"><div class="col grow" style="gap:2px"><b>${esc(t('set.look.bench'))}</b>
        <span class="sm mut">${esc(t('set.look.bench_hint'))}</span></div><div class="seg">
      <button data-act="set-bench" data-v="off" class="${bench ? '' : 'on'}">${esc(t('set.look.off'))}</button>
      <button data-act="set-bench" data-v="on" class="${bench ? 'on' : ''}">${esc(t('set.look.on'))}</button></div></div>
    <div class="row wrap"><b class="grow">${esc(t('set.look.camera'))}</b><div class="seg">
      <button data-act="set-pcam" data-v="0" class="${preciseCamera() ? '' : 'on'}">${esc(t('set.look.camera_system'))}</button>
      <button data-act="set-pcam" data-v="1" class="${preciseCamera() ? 'on' : ''}">${esc(t('set.look.camera_precise'))}</button></div></div>
    <p class="sm mut">${esc(t(preciseCamera() ? 'set.look.camera_precise_hint' : 'set.look.camera_system_hint'))}</p></section>`;
}

const GROUPS = [
  ['suppliers', 'cart'], ['assistant', 'spark'], ['modules', 'camera'], ['storage', 'box'], ['data', 'file'], ['look', 'theme'],
];

/** One line of state per group, and whether it needs the user. */
function groupState(key) {
  if (key === 'suppliers') {
    const on = st.suppliers.filter((s) => s.enabled);
    const bad = on.some((s) => s.needs_key && !s.configured) || Object.values(st.tests).some((r) => !r.ok);
    return [bad ? 'off' : 'on', on.map((s) => `${s.name} ${supplierState(s)[1]}`).join(' · ') || t('set.sup.none_on')];
  }
  if (key === 'assistant') {
    if (!ast.data) return ['off', ast.error || t('state.loading')];
    return agentLine(ast.data);
  }
  if (key === 'modules') {
    const mods = state.status?.modules || [];
    if (!mods.length) return ['off', t('top.bench.none')];
    const off = mods.filter((m) => !m.online);
    const line = [t('set.home.online', {n: mods.length - off.length}), ...off.map((m) => `${t(`module.${m.key}`)} ${t('module.offline')}`)];
    return [off.length ? 'off' : 'on', line.join(' · ')];
  }
  if (key === 'data') {
    const kept = st.data?.kept || [];
    return ['on', kept.length ? t('set.data.home_kept', {when: when(kept[0].at)}) : t('set.data.home_none')];
  }
  if (key === 'storage') {
    const cats = state.snap?.categories?.length || 0;
    return ['on', `${t('set.home.recovery_boxes', {n: st.recovery.length})} · ${t('set.home.categories', {n: cats})}`];
  }
  const choice = localStorage.getItem(THEME_KEY) || 'dark';
  const theme = t(choice === 'system' ? 'set.look.system' : choice === 'light' ? 'set.look.light' : 'set.look.dark');
  const bench = document.body.classList.contains('benchmode') ? ` · ${t('set.look.bench')}` : '';
  return ['on', `${t(`lang.${language()}`)} · ${theme}${bench}`];
}

/** "Needs attention": each problem with one amber action (mock-ups 22, 32). */
function attention() {
  const items = [];
  for (const s of st.suppliers) {
    if (s.enabled && s.needs_key && !s.configured) {
      items.push({text: t('set.home.no_key', {name: s.name}), act: t('set.home.enter_key'), href: '#/settings/suppliers'});
    } else if (st.tests[s.key] && !st.tests[s.key].ok) {
      items.push({text: t('set.home.key_bad', {name: s.name, error: st.tests[s.key].error || '—'}), act: t('set.home.enter_key'), href: '#/settings/suppliers'});
    }
  }
  for (const m of state.status?.modules || []) {
    if (!m.online) items.push({text: t('set.home.module_off', {name: t(`module.${m.key}`)}), act: t('mod.retry'), href: '#/settings/modules', quiet: true});
  }
  const a = ast.data;
  if (a && (!a.bench_id || !a.online || !a.agent?.ok)) {
    items.push({text: `${t('set.home.assistant_off')} · ${agentLine(a)[1]}`, act: t('set.home.connect'), href: '#/settings/assistant'});
  }
  return items;
}

function groupBody(key) {
  if (key === 'suppliers') return `<div class="setgrid">${st.suppliers.map(supplierCard).join('')}${githubCard()}</div>${pricesCard()}`;
  if (key === 'assistant') return assistantCard();
  if (key === 'modules') return `${modulesSettings()}${kicadCard()}`;
  if (key === 'data') return dataCards();
  if (key === 'storage') return `${storageCard()}${boxNamingCard()}${boxCodesCard()}${sectionsCard()}<div class="setgrid">${categoriesCard()}${approxCard()}</div>`;
  return lookCard();
}

function groupTile(key, ic, compact = false, on = false) {
  const [cls, line] = groupState(key);
  return `<a class="settile${compact ? ' compact' : ''}${on ? ' on' : ''}" href="#/settings/${key}"${on ? ' aria-current="page"' : ''}>
      ${compact ? '' : `<span class="setic">${icon(ic)}</span>`}
      <span class="col grow" style="gap:2px"><b>${esc(t(`set.g.${key}`))}</b>
        <span class="sm mut row" style="gap:6px"><span class="st ${cls}"></span><span class="grow">${esc(line)}</span></span></span>
      ${compact ? '' : icon('next')}</a>`;
}

/** Settings: a home screen with the state of each group, one page per group. */
export function settingsView(group = '') {
  if (!st.loaded) {
    loadSettings();
    return `${loading()}`;
  }
  const error = st.error ? `<div class="empty">${esc(t('state.error', {msg: st.error}))}</div>` : '';
  const known = GROUPS.find(([k]) => k === group);
  if (!known) {
    const items = attention();
    return `<div class="col" style="gap:6px"><span class="lbl">${esc(t('nav.settings'))}</span><h1 class="h1">${esc(t('set.home.title'))}</h1></div>
      ${error}
      ${items.length ? `<section class="card col attn" style="gap:4px"><span class="lbl">${esc(t('set.home.attention', {n: items.length}))}</span>
        ${items.map((i) => `<div class="attn-row"><span class="${i.quiet ? 'ring' : 'tri'}"></span><span class="grow">${esc(i.text)}</span>
          <a class="btn${i.quiet ? '' : ' pri'}" href="${i.href}">${esc(i.act)}</a></div>`).join('')}</section>` : ''}
      <div class="settiles">${GROUPS.map(([k, ic]) => groupTile(k, ic)).join('')}
        <a class="settile" href="#/welcome" data-act="welcome-start"><span class="setic">${icon('next')}</span>
          <span class="col grow" style="gap:2px"><b>${esc(t('welcome.tile'))}</b><span class="sm mut">${esc(t('welcome.tile_hint'))}</span></span>${icon('next')}</a></div>
      <p class="sm mut">${esc(t('set.home.foot'))}</p>`;
  }
  return `<div class="col" style="gap:6px"><nav class="crumb"><a href="#/settings">${esc(t('nav.settings'))}</a> › <span>${esc(t(`set.g.${group}`))}</span></nav>
      <h1 class="h1">${esc(t(`set.g.${group}`))}</h1></div>
    ${error}
    <div class="setpage">
      <nav class="setnav card">${GROUPS.map(([k, ic]) => groupTile(k, ic, true, k === group)).join('')}</nav>
      <div class="col" style="gap:16px;min-width:0" id="set-${group}">${groupBody(group)}</div>
    </div>`;
}

/* --- assistant ----------------------------------------------------------- */

export function assistantView() {
  if (!jobs.loaded) {
    loadJobs();
    return `${loading()}`;
  }
  const kinds = KINDS;
  const a = ast.data;
  return `<div class="col" style="gap:6px"><span class="lbl">${esc(t('nav.assistant'))}</span><h1 class="h1">${esc(t('jobs.title'))}</h1></div>
    <p class="mut">${esc(t('jobs.hint'))}</p>
    <div class="row wrap">
      <button class="btn" data-act="rate-unrated">${icon('spark')}${esc(t('jobs.rate_unrated', {n: number((state.snap?.parts || []).filter((p) => !p.rt).length)}))}</button>
      <button class="btn ghost" data-act="rate-all-ask">${esc(t('jobs.rate_all', {n: number(state.snap?.parts.length || 0)}))}</button></div>
    ${a ? `<div class="row wrap"><span class="st ${agentLine(a)[0]}">${esc(agentLine(a)[1])}</span>
      <a class="btn quiet" href="#/settings/assistant">${esc(t('ast.to_settings'))}</a></div>` : ''}
    <div class="tiles">${kinds.map((k) => `<div class="tile"><span class="lbl">${esc(t(`jobs.kind.${k}`))}</span>
      <b class="big">${number(jobs.pending[k] || 0)}</b><span class="sm mut">${esc(t('jobs.waiting'))}</span>
      ${a?.today ? `<span class="sm mut">${esc(t('ast.today', {n: a.today[k] ?? 0, of: a.schedule?.[k]?.per_day ?? '—'}))}</span>` : ''}
      ${a?.next?.[k] ? `<span class="sm mut">${esc(t('ast.next', {at: when(a.next[k])}))}</span>` : a ? `<span class="sm mut">${esc(t('ast.off'))}</span>` : ''}
      ${jobs.pending[k]
        ? `<button class="btn pri runnow" data-act="ast-run" data-v="${k}">${icon('next')}${esc(t('ast.run_now'))}</button>`
        : `<button class="btn runnow" data-act="ast-run" data-v="${k}" disabled>${esc(t('ast.run_nothing'))}</button>`}</div>`).join('')}</div>
    <div class="row wrap"><button class="btn" data-act="ast-datasheets">${icon('file')}${esc(t('ast.datasheets'))}</button></div>
    ${jobs.error ? `<div class="empty">${esc(jobs.error)}</div>` : ''}
    <h2 class="h2">${esc(t('ast.runs'))}</h2>
    <div class="col" style="gap:8px">${runsLog(a)}</div>
    ${jobLog()}`;
}

const JOB_STATES = ['open', 'taken', 'done', 'failed'];
// Groups of the log, in the order the mock-up shows them (mock-up 15).
const JOB_GROUPS = [['taken', 'jobs.g.now'], ['failed', 'jobs.g.failed'], ['done', 'jobs.g.done'], ['open', 'jobs.g.waiting']];

function jobRow(j) {
  const cls = {done: 'on', failed: 'err', taken: 'busy'}[j.state] || 'off';
  return `<div class="job"><span class="st ${cls}"></span>
    <div class="col grow" style="gap:4px"><div class="row wrap"><b>${esc(t(`jobs.kind.${j.kind}`))}</b>
      <span class="chip no">#${j.id}</span><span class="chip st ${cls}">${esc(t(`jobs.state.${j.state}`))}</span>
      <span class="sm mut">${esc(when(j.updated_at))}</span></div>
      ${j.result ? `<p class="sm">${esc(j.result)}</p>` : ''}</div></div>`;
}

function isToday(iso) {
  const d = new Date(iso || '');
  const now = new Date();
  return !Number.isNaN(d.getTime()) && d.toDateString() === now.toDateString();
}

function jobLog() {
  const counts = Object.fromEntries(JOB_STATES.map((k) => [k, jobs.list.filter((j) => j.state === k).length]));
  const filter = JOB_STATES.includes(jobs.filter) ? jobs.filter : '';
  const seg = ['', ...JOB_STATES].map((k) => `<button data-act="jobs-filter" data-v="${k}" class="${filter === k ? 'on' : ''}">${esc(t(`jobs.f.${k || 'all'}`))} · ${number(k ? counts[k] : jobs.list.length)}</button>`).join('');
  const groups = JOB_GROUPS.filter(([k]) => !filter || filter === k).map(([k, label]) => {
    const list = jobs.list.filter((j) => j.state === k);
    if (!list.length) return '';
    const shown = list.slice(0, jobs.more?.[k] ? list.length : 10);
    return `<section class="col" style="gap:8px"><span class="lbl">${esc(t(label, {n: list.length}))}</span>
      ${shown.map(jobRow).join('')}
      ${list.length > shown.length ? `<button class="btn ghost" data-act="jobs-more" data-v="${k}" style="align-self:flex-start">${esc(t('find.more', {n: number(list.length - shown.length)}))}</button>` : ''}</section>`;
  }).join('');
  const today = jobs.list.filter((j) => j.state === 'done' && isToday(j.updated_at));
  const byKind = KINDS.concat(['pinout']).map((k) => [k, today.filter((j) => j.kind === k).length]).filter(([, n]) => n);
  return `<h2 class="h2">${esc(t('jobs.log'))}</h2>
    <div class="jobgrid">
      <div class="col" style="gap:16px;min-width:0">
        <div class="seg wrap">${seg}</div>
        ${groups || `<div class="empty">${esc(t('jobs.none'))}</div>`}
      </div>
      <aside class="card col" style="gap:8px"><span class="lbl">${esc(t('jobs.today'))}</span>
        ${byKind.length ? byKind.map(([k, n]) => `<div class="row"><span class="grow">${esc(t(`jobs.kind.${k}`))}</span><b>${number(n)}</b></div>`).join('')
          : `<p class="sm mut">${esc(t('jobs.today_none'))}</p>`}
        <div class="row"><span class="grow mut">${esc(t('jobs.f.failed'))}</span><b>${number(jobs.list.filter((j) => j.state === 'failed' && isToday(j.updated_at)).length)}</b></div>
      </aside>
    </div>`;
}

/* --- history ------------------------------------------------------------- */

const FIELDS = new Set(['name', 'description', 'notes', 'amount', 'accuracy', 'location_id', 'label', 'low', 'category_id',
  'mpn', 'manufacturer', 'package', 'mount', 'needs_review', 'stars', 'why', 'value', 'display', 'parent_id', 'value_json']);

function fieldValue(key, value, entity = '') {
  if (value == null || value === '') return '—';
  if (key === 'parent_id' && entity === 'category') return state.catById.get(value)?.name || `#${value}`;
  if (key === 'location_id' || key === 'parent_id') return state.boxById.get(value)?.code || `#${value}`;
  if (key === 'category_id') return state.catById.get(value)?.name || `#${value}`;
  if (key === 'low' || key === 'needs_review') return t(value ? 'hist.yes' : 'hist.no');
  return String(value).slice(0, 40);
}

function changeLine(c) {
  const row = c.after || c.before || {};
  const partId = c.entity === 'part' ? c.id : row.part_id;
  const name = row.name || (row.key ? t(`hist.setting.${row.key}`) : '') || state.byId.get(partId)?.name || '';
  const ref = partId != null ? `#${partId}` : `#${c.id}`;
  const plain = `${t(`hist.entity.${c.entity}`)}${name ? ` · ${name}` : ''} ${ref}`;
  // A part that still exists opens in a pop-up card (from there: the full card).
  const live = partId != null && state.byId.has(partId);
  const what = live
    ? `${esc(t(`hist.entity.${c.entity}`))} · <button type="button" class="linkish" data-act="part-peek" data-v="${partId}">${esc(name || ref)}</button> ${esc(ref)}`
    : esc(plain);
  if (c.op === 'insert') return `<li><span class="tt">${esc(t('hist.added'))}</span> ${what}</li>`;
  if (c.op === 'delete') return `<li><span class="vt">${esc(t('hist.removed'))}</span> ${what}</li>`;
  const fields = Object.entries(c.fields || {}).filter(([k]) => FIELDS.has(k)).slice(0, 4)
    .map(([k, [a, b]]) => `${esc(t(`hist.field.${k}`))}: <s>${esc(fieldValue(k, a, c.entity))}</s> → ${esc(fieldValue(k, b, c.entity))}`).join(', ');
  return `<li>${what}${fields ? ` — <span class="diff">${fields}</span>` : ''}</li>`;
}

/** History entries by day: Today, Yesterday, then dates (mock-up 16). */
function dayGroups(entries) {
  const groups = [];
  const today = new Date();
  const yesterday = new Date(Date.now() - 86_400_000);
  for (const e of entries) {
    const d = new Date(e.at?.includes('T') ? e.at : `${String(e.at || '').replace(' ', 'T')}Z`);
    let label;
    if (Number.isNaN(d.getTime())) label = '—';
    else if (d.toDateString() === today.toDateString()) label = t('hist.today');
    else if (d.toDateString() === yesterday.toDateString()) label = t('hist.yesterday');
    else label = d.toLocaleDateString(language(), {dateStyle: 'medium'});
    const last = groups[groups.length - 1];
    if (last && last[0] === label) last[1].push(e); else groups.push([label, [e]]);
  }
  return groups;
}

/** The one part an operation is about (the whole row opens it), or null. */
function histPart(e) {
  const ids = new Set(e.changes.map((c) => (c.entity === 'part' ? c.id : (c.after || c.before || {}).part_id)).filter((id) => id != null));
  if (ids.size !== 1) return null;
  const [id] = ids;
  return state.byId.has(id) ? id : null;
}

/** Does an operation pass the "what" filter and the text filter? */
function histShown(e) {
  const ops = new Set(e.changes.map((c) => c.op));
  if (hist.what === 'added' && !ops.has('insert')) return false;
  if (hist.what === 'changed' && !ops.has('update')) return false;
  if (hist.what === 'removed' && !ops.has('delete')) return false;
  const find = fold(hist.find.trim());
  if (!find) return true;
  const hay = fold(e.changes.map((c) => {
    const row = c.after || c.before || {};
    const partId = c.entity === 'part' ? c.id : row.part_id;
    return [row.name, row.label, row.mpn, state.byId.get(partId)?.name, partId != null ? `#${partId}` : ''].join(' ');
  }).join(' ') + ` ${e.reason || ''}`);
  return find.split(/\s+/).every((tok) => hay.includes(tok));
}

let histFindTimer = 0;

/** Typing in the history filter: only the list below is redrawn, a moment
 * after the last key; the field keeps its focus, cursor and keyboard. */
export function onHistFind(value) {
  hist.find = value;
  hist.limit = HIST_PAGE;
  clearTimeout(histFindTimer);
  histFindTimer = setTimeout(() => {
    const list = document.getElementById('hist-list');
    if (list) list.innerHTML = histList(); else hooks.render();
  }, 120);
}

export function historyView() {
  if (!hist.loaded) {
    loadHistory();
    return `${loading()}`;
  }
  const who = ['', 'person', 'agent', 'module'].map((a) => `<button data-act="hist-actor" data-v="${a}" class="${hist.actor === a ? 'on' : ''}">${esc(t(a === 'module' ? 'hist.f.module' : `hist.actor.${a || 'all'}`))}</button>`).join('');
  return `<div class="col" style="gap:6px"><span class="lbl">${esc(t('nav.history'))}</span><h1 class="h1">${esc(t('hist.title'))}</h1></div>
    <p class="mut">${esc(t('hist.hint'))}</p>
    <div class="seg">${who}</div>
    <div class="row wrap">
      <div class="seg">${['', 'added', 'changed', 'removed'].map((w) => `<button data-act="hist-what" data-v="${w}" class="${hist.what === w ? 'on' : ''}">${esc(t(`hist.what.${w || 'all'}`))}</button>`).join('')}</div>
      <button class="btn quiet" data-act="hist-order">${icon('sort')}${esc(t(hist.oldest ? 'hist.oldest_first' : 'hist.newest_first'))}</button>
    </div>
    <input class="inp" type="search" id="hist-find" aria-label="${esc(t('hist.find'))}" value="${esc(hist.find)}" placeholder="${esc(t('hist.find'))}">
    ${hist.part ? `<div class="row wrap"><span class="chip pt">${esc(t('hist.only_part', {id: hist.part, name: state.byId.get(hist.part)?.name || ''}))}</span>
      <a class="btn quiet" href="#/part/${hist.part}">${esc(t('hist.to_part'))}</a>
      <button class="btn quiet" data-act="hist-all">${icon('close')}${esc(t('hist.all_parts'))}</button></div>` : ''}
    ${hist.error ? `<div class="empty">${esc(hist.error)}</div>` : ''}
    <div class="col" id="hist-list" style="gap:inherit">${histList()}</div>`;
}

/** The operations that pass the filters: 50 at a time, grouped by day;
 * "Show more" adds the next 50. */
function histList() {
  const all = hist.entries.filter(histShown);
  if (hist.oldest) all.reverse();
  const shown = all.slice(0, hist.limit);
  const left = all.length - shown.length;
  return `${shown.length ? dayGroups(shown).map(([day, list]) => `<section class="col" style="gap:8px"><span class="lbl">${esc(day)}</span>
      <div class="card col" style="padding:8px 20px">${list.map((e) => `<div class="hist${histPart(e) != null ? ' open' : ''}"${histPart(e) != null ? ` data-act="part-peek" data-v="${histPart(e)}"` : ''}>
      <span class="who ${e.actor === 'agent' ? 'ai' : e.actor === 'module' ? 'mod' : ''}">${esc(t(`hist.actor_short.${e.actor}`) || '?')}</span>
      <div class="col grow" style="gap:4px"><span class="sm mut">${esc(when(e.at))} · ${esc(t(`hist.actor.${e.actor}`))}${e.reason ? ` · ${esc(e.reason)}` : ''}</span>
        <ul class="changes">${e.changes.slice(0, 6).map(changeLine).join('')}${e.changes.length > 6 ? `<li class="mut">${esc(t('hist.more', {n: e.changes.length - 6}))}</li>` : ''}</ul></div>
      <button class="btn" data-act="hist-undo" data-v="${e.batch}">${esc(t('hist.undo'))}</button></div>`).join('')}</div></section>`).join('')
      : `<div class="card"><p class="mut" style="padding:12px 0">${esc(t(hist.entries.length ? 'hist.none_match' : 'hist.none'))}</p></div>`}
    ${left > 0 ? `<button class="btn ghost" data-act="hist-more" style="align-self:flex-start">${esc(t('find.more', {n: number(Math.min(left, HIST_PAGE))}))}</button>` : ''}`;
}

/* --- actions ------------------------------------------------------------- */

export const sheets = {
  'rate-all': () => `<h2 class="h2">${esc(t('jobs.rate_all_title'))}</h2><p>${esc(t('jobs.rate_all_body'))}</p>
    <div class="row wrap end"><button class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
      <button class="btn pri" data-act="rate-all-yes">${esc(t('jobs.rate_all', {n: number(state.snap?.parts.length || 0)}))}</button></div>`,
};

export const forms = {
  supplier: async (data, sheet, event) => {
    const key = event.target.dataset.key;
    const body = {};
    for (const [k, v] of data.entries()) if (String(v).trim()) body[k] = String(v).trim();
    if (!Object.keys(body).length) return;
    const out = await guarded(() => send('PUT', `/api/settings/suppliers/${key}`, body), t('card.saved'));
    if (out) { delete st.tests[key]; await loadSettings(); }
  },
  'ai-engine': async (data) => {
    const out = await guarded(() => send('PUT', '/api/assistant', {engine: data.get('engine') || 'agent',
      api_model: String(data.get('api_model') || '').trim()}), t('card.saved'));
    if (out) ast.data = out;
  },
  'ai-key': async (data, sheet, event) => {
    const clear = event?.submitter?.name === 'clear';
    const key = clear ? '' : String(data.get('key') || '').trim();
    if (!clear && !key) return;
    const out = await guarded(() => send('POST', '/api/assistant/api-key', {key}), t('card.saved'));
    if (out) ast.data = out;
  },
  'ai-schedule': async (data) => {
    const schedule = {};
    for (const k of KINDS) {
      schedule[k] = {enabled: data.get(`${k}.enabled`) === 'on', start: data.get(`${k}.start`), end: data.get(`${k}.end`),
        every_min: Number(data.get(`${k}.every_min`)), limit: Number(data.get(`${k}.limit`)),
        per_day: Number(data.get(`${k}.per_day`))};
    }
    const out = await guarded(() => send('PUT', '/api/assistant', {schedule, bench_id: data.get('bench_id') || '',
      sweep: data.get('sweep') === 'on', paused: data.get('paused') === 'on'}), t('card.saved'));
    if (out) ast.data = out;
  },
  'inv-levels': async (data) => {
    await invWrite('PUT', '/api/settings/inventory', {box_levels: [0, 1, 2].map((i) => String(data.get(`l${i}`) || '').trim())});
  },
  'inv-codes': async (data) => {
    const bags = new Set(data.getAll('bags').map(String));
    const codes = String(data.get('codes') || '').split('\n').map((line) => line.trim()).filter(Boolean)
      .map((line) => { const [code, ...rest] = line.split(/\s*[=:–-]\s*/); return {code: code.trim(), text: rest.join(' - ').trim()}; })
      .map((c) => ({...c, bags: bags.has(c.code.toUpperCase())}));
    await invWrite('PUT', '/api/settings/inventory', {box_codes: codes});
  },
  'inv-approx': async (data) => {
    await invWrite('PUT', '/api/settings/inventory', {approx: {few: Number(data.get('few')), lots: Number(data.get('lots')), low: Number(data.get('low'))}});
  },
  'inv-cat-new': async (data) => {
    const out = await invWrite('POST', '/api/settings/categories', {name: data.get('name'), parent: data.get('parent') || null});
    if (out) { st.catSel = out.result?.id ?? null; st.catMode = ''; }
  },
  'inv-cat-rename': async (data) => {
    const out = await invWrite('POST', `/api/settings/categories/${st.catSel}`, {name: data.get('name')});
    if (out) st.catMode = '';
  },
  'inv-cat-move': async (data) => {
    const out = await invWrite('POST', `/api/settings/categories/${st.catSel}`, {parent: data.get('parent') || null});
    if (out) st.catMode = '';
  },
  'inv-cat-section': async (data) => {
    const out = await secWrite('PUT', `/api/hub/categories/${st.catSel}/section`, {section: data.get('section') ? Number(data.get('section')) : null});
    if (out) st.catMode = '';
  },
  'inv-sec': async (data) => {
    await secWrite('PATCH', `/api/hub/sections/${Number(data.get('id'))}`,
      {name: String(data.get('name') || '').trim(), mode: data.get('mode'), for_projects: data.get('for_projects') === 'on'});
  },
  'inv-sec-new': async (data) => {
    await secWrite('POST', '/api/hub/sections',
      {name: String(data.get('name') || '').trim(), mode: data.get('mode'), for_projects: data.get('for_projects') === 'on'});
  },
  'inv-cat-merge': async (data) => {
    if (!data.get('into')) return;
    const out = await invWrite('POST', `/api/settings/categories/${st.catSel}/merge`, {into: Number(data.get('into'))});
    if (out) { toast(t('set.inv.merged', {n: out.result?.moved ?? 0})); st.catSel = out.result?.into ?? null; st.catMode = ''; }
  },
  restore: async (data) => {
    if (!st.restore || st.restoring) return;
    st.restoring = true;
    hooks.render();
    const out = await guarded(() => send('POST', '/api/settings/restore', {upload: st.restore.upload, confirm: String(data.get('confirm') || '')}));
    st.restoring = false;
    if (!out) return;
    st.restore = null;
    toast(t('set.data.restored', {parts: number(out.after?.part ?? 0)}));
    state.card = null;
    hooks.reload?.();
    st.data = await getJson('/api/settings/backups').catch(() => null);
  },
  'ai-user': async (data) => {
    const out = await guarded(() => send('PUT', '/api/settings/agent-instructions', {user: data.get('user')}), t('card.saved'));
    if (out) st.instructions.user = out.user;
  },
};

export function makeActions() {
  return {
    'jobs-filter': (v) => { jobs.filter = v || ''; },
    'jobs-more': (v) => { jobs.more[v] = true; },
    jump: (v) => { document.getElementById(`set-${v}`)?.scrollIntoView({behavior: smooth()}); return false; },
    'sup-test': async (v) => {
      const out = await guarded(() => send('POST', `/api/settings/suppliers/${v}/test`));
      if (out) st.tests[v] = out;
    },
    'sup-enable': async (v) => {
      const s = st.suppliers.find((x) => x.key === v);
      const out = await guarded(() => send('PUT', `/api/settings/suppliers/${v}`, {enabled: !s.enabled}), t('card.saved'));
      if (out) await loadSettings();
    },
    'price-up': async (v) => {
      const order = [...st.prices.order];
      const i = order.indexOf(v);
      if (i > 0) [order[i - 1], order[i]] = [order[i], order[i - 1]];
      const out = await guarded(() => send('PUT', '/api/settings/prices', {order}));
      if (out) st.prices.order = out.order;
    },
    'price-off': async (v) => {
      const out = await guarded(() => send('PUT', '/api/settings/prices', {order: st.prices.order.filter((k) => k !== v)}));
      if (out) st.prices.order = out.order;
    },
    'price-on': async (v) => {
      const out = await guarded(() => send('PUT', '/api/settings/prices', {order: [...st.prices.order, v]}));
      if (out) st.prices.order = out.order;
    },
    'ai-base': () => { st.showBase = !st.showBase; },
    'ast-run': async (v) => {
      wakeToast(await guarded(() => send('POST', '/api/assistant/run', {kind: v})));
      await loadJobs();
    },
    'ast-datasheets': async () => {
      const out = await guarded(() => send('POST', '/api/assistant/datasheets', {}));
      if (out) wakeToast(out, out.created);
      await loadJobs();
    },
    'recbox-add': () => {
      const last = st.recovery[st.recovery.length - 1];
      st.recovery.push({box: (last?.box || 0) + 1, slots: last?.slots || 24});
    },
    'recbox-remove': () => { st.recovery.pop(); },
    'recbox-save': async () => {
      for (const input of document.querySelectorAll('[data-recbox]')) st.recovery[Number(input.dataset.recbox)].slots = Number(input.value);
      const out = await guarded(() => send('PUT', '/api/settings/recovery-boxes', {boxes: st.recovery}), t('card.saved'));
      if (out) st.recovery = out.boxes;
    },
    'restore-cancel': () => { st.restore = null; },
    'inv-sec-del': async (v) => { await secWrite('DELETE', `/api/hub/sections/${Number(v)}`); },
    'inv-cat': (v) => { const id = Number(v); st.catMode = st.catSel === id ? st.catMode : ''; st.catSel = id; },
    'inv-cat-mode': (v) => { st.catMode = st.catMode === v ? '' : v; },
    'inv-undo': async () => {
      const out = await guarded(() => send('POST', `/api/history/${st.lastBatch}/undo`));
      if (!out) return;
      toast(t('hist.undone', {n: out.changes ?? ''}));
      st.lastBatch = '';
      state.card = null;
      const inv = await getJson('/api/settings/inventory').catch(() => null);
      if (inv) st.inv = inv;
      hooks.reload?.();
    },
    'set-pcam': (v) => { setPreciseCamera(v === '1'); },
    'set-theme': (v) => {
      localStorage.setItem(THEME_KEY, v);
      const light = v === 'system' ? window.matchMedia?.('(prefers-color-scheme: light)').matches : v === 'light';
      document.body.classList.toggle('light', Boolean(light));
    },
    'set-text': (v) => {
      localStorage.setItem('hub-text', v);
      document.body.classList.toggle('bigtext', v === 'big');
    },
    'set-bench': (v) => {
      localStorage.setItem('hub-bench', v);
      document.body.classList.toggle('benchmode', v === 'on');
    },
    'rate-unrated': async () => {
      const out = await guarded(() => send('POST', '/api/rating/requests', {scope: 'unrated'}));
      if (out) { toast(t('jobs.rate_queued', {n: out.total ?? ''})); await loadJobs(); }
    },
    'rate-all-ask': () => { state.sheet = {kind: 'rate-all'}; },
    'rate-all-yes': async () => {
      state.sheet = null;
      const out = await guarded(() => send('POST', '/api/rating/requests', {scope: 'all'}));
      if (out) { toast(t('jobs.rate_queued', {n: out.total ?? ''})); await loadJobs(); }
    },
    'hist-actor': async (v) => { hist.actor = v; hist.limit = HIST_PAGE; await loadHistory(); },
    'hist-what': (v) => { hist.what = v; hist.limit = HIST_PAGE; },
    'hist-order': () => { hist.oldest = !hist.oldest; hist.limit = HIST_PAGE; },
    'hist-more': () => { hist.limit += HIST_PAGE; },
    'hist-all': () => { location.hash = '#/history'; return false; },
    'hist-undo': async (v) => {
      const out = await guarded(() => send('POST', `/api/history/${v}/undo`));
      if (!out) return;
      toast(t('hist.undone', {n: out.changes ?? ''}));
      // The undone change may touch any part: load the inventory again and
      // forget the open card, so it is read fresh next time.
      state.card = null;
      hooks.reload?.();
      await loadHistory();
    },
  };
}

export {setLanguage};
