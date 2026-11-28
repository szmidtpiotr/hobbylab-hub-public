/* Units under a part (stage 14.1, ADR-041): the "Units" section of the part
 * card, the unit's own card (#/unit/A5) and the unit's label.
 *
 * Units are optional. A part without units shows no section — only the
 * "Track units" button among the card's buttons; after a click the section
 * appears with "Add units".
 */

import {backLink, esc, getJson, guarded, hooks, icon, send, state, toast, undoToast, loading, when} from './core.js';
import {number, t} from './i18n.js';
import {openLabel} from './labels.js';
import {MENUS, menuTrigger} from './menu.js';

const STATUSES = ['unknown', 'good', 'weak', 'bad', 'retired'];
const STATUS_DOT = {good: 'on', weak: 'busy', bad: 'err', unknown: 'off', retired: 'off'};

const units = {partId: null, list: null, error: '', tracking: false, full: {}};
const MAX_INLINE = 3;

async function loadFull(unitId) {
  if (units.full[unitId] !== undefined) return;
  units.full[unitId] = null;
  try {
    units.full[unitId] = await getJson(`/api/hub/units/${unitId}`);
  } catch {
    units.full[unitId] = {history: []};
  }
  hooks.render();
}
const unit = {key: null, data: null, error: '', loading: false};
let all = null; // every unit (number → part), for the search
let allLoading = false;

/** A translation, or `fallback` when the key has none (values named by the source). */
const tOr = (key, fallback) => { const v = t(key); return v === key ? fallback : v; };

export const statusChip = (s) => `<span class="st ${STATUS_DOT[s] || 'off'}">${esc(t(`unit.status.${s}`))}</span>`;

function lastResult(u) {
  const m = u.last;
  if (!m) return `<span class="mut">${esc(t('unit.no_measurement'))}</span>`;
  const result = m.result || (m.outcome ? t(`unit.outcome.${m.outcome}`) : t(`unit.kind.${m.kind || 'other'}`));
  return `<span>${esc(result)}</span>`;
}

async function loadUnits(partId) {
  units.partId = partId;
  units.list = null;
  units.full = {};
  units.error = '';
  units.tracking = false;
  try {
    units.list = (await getJson(`/api/hub/parts/${partId}/units`)).units;
  } catch (error) {
    units.error = error.status === 409 ? '' : error.message;
    units.list = [];
  }
  hooks.render();
}

/** What the units section shows — part of the part pop-up's redraw key, so the
 *  pop-up redraws when the units arrive or change. */
export function unitsKey() {
  return [units.partId, units.tracking, units.error, (units.list || []).map((u) => `${u.label}:${u.status}:${u.measurements}`).join(','),
    Object.keys(units.full).filter((k) => units.full[k]).join(',')].join('|');
}

/** True when the part card should offer "Track units" (no units yet). */
export function canTrack() {
  return false; // every card has the Units section now (owner, 2026-11-24)
}

/** How many pieces the card says are on hand (an exact count), else 0. */
function exactCount(card) {
  const q = card.row?.q || {};
  return q.k === 'exact' ? Number(q.n) || 0 : 0;
}

/** The one "Add units…" button (one sheet for one or several pieces, P3.12). */
const addUnitsButton = () => `<button type="button" class="btn" data-act="unit-new">${icon('plus')}<span>${esc(t('unit.add_units'))}</span></button>`;

/** The "Units" section of the part card; '' for parts without units. */
export function unitsSection(card) {
  if (units.partId !== card.id) {
    loadUnits(card.id);
    return '';
  }
  if (units.error) return `<section class="card col" style="gap:8px"><span class="lbl">${esc(t('unit.title'))}</span><p class="sm mut">${esc(units.error)}</p></section>`;
  const list = units.list || [];
  // Every card (owner, 2026-11-24: "why is it not the default?"): a second
  // receiver that may be broken is added here, with its own state and note.
  if (!list.length) {
    const q = card.row?.q || {};
    const n = q.k === 'exact' && Number(q.n) >= 2 && Number(q.n) <= 200 ? Number(q.n) : 0;
    return `<section class="card col" style="gap:10px"><span class="lbl">${esc(t('unit.title'))}</span>
      <p class="sm mut">${esc(t(n ? 'unit.offer_n' : 'unit.offer', {n: number(n)}))}</p>
      <div class="row wrap">
        ${n ? `<button class="btn" data-act="unit-add-all" data-v="${n}">${icon('plus')}${esc(t('unit.number_all', {n: number(n)}))}</button>` : ''}
        ${addUnitsButton()}
      </div></section>`;
  }
  const rows = list.map((u) => `<a class="unitrow row" href="#/unit/${esc(u.label)}" style="gap:12px;padding:8px 0;border-top:1px solid var(--line)">
      <b class="chip no" style="min-width:3.2em;justify-content:center">${esc(u.label)}</b>
      ${statusChip(u.status)}
      <span class="grow">${lastResult(u)}</span>
      <span class="sm mut">${esc(u.last ? when(u.last.taken_at, {style: 'date'}) : '')}</span>${icon('next')}</a>`).join('');
  const good = list.filter((u) => u.status === 'good').length;
  // A part with few units (a charger, a cable) shows their newest measurement
  // right here, chart included — no need to open each unit.
  const latest = list.length <= MAX_INLINE ? list.filter((u) => u.measurements).map((u) => {
    const full = units.full[u.id];
    if (!full) { loadFull(u.id); return ''; }
    const m = (full.history || []).at(-1);
    return m ? `<div class="col" style="gap:6px"><a class="lbl" href="#/unit/${esc(u.label)}">${esc(t('unit.latest_of', {label: u.label}))}</a>
      ${measurementBlock(m, {canDelete: false})}</div>` : '';
  }).join('') : '';
  return `<section class="card col" style="gap:10px"><span class="lbl">${esc(t('unit.title'))}</span>
    ${list.length ? `<span class="sm mut">${esc(t('unit.count', {n: number(list.length), good: number(good)}))}</span>` : ''}
    ${list.length ? `<div class="col">${rows}</div>` : `<p class="sm mut">${esc(t('unit.none_yet'))}</p>`}
    ${latest}
    <div class="row wrap">${addUnitsButton()}</div></section>`;
}

/* --- the unit's card ------------------------------------------------------ */

/** An Undo from the history came back: what this module cached is old now. */
export async function unitsUndone() {
  units.partId = null;
  all = null;
  if (unit.key && currentUnitPage()) await loadUnit(unit.key, true);
}
const currentUnitPage = () => /^#\/unit\//i.test(location.hash);

export async function loadUnit(key, force = false) {
  // A failed read stays failed until the page is opened again (no loop of retries).
  if (!force && unit.key === key && (unit.data || unit.error || unit.loading)) return;
  unit.key = key;
  unit.error = '';
  unit.loading = true;
  if (unit.data?.label?.toUpperCase() !== String(key).toUpperCase()) unit.data = null;
  try {
    unit.data = await getJson(`/api/hub/units/${encodeURIComponent(key)}`);
  } catch (error) {
    unit.error = error.status === 404 ? t('unit.missing', {label: key}) : t('state.error', {msg: error.message});
  }
  unit.loading = false;
  hooks.render();
}

export function measurementBlock(m, {canDelete = true} = {}) {
  const params = (m.params || []).filter((p) => p.display);
  const charts = (m.files || []).filter((f) => f.kind === 'chart');
  const others = (m.files || []).filter((f) => f.kind !== 'chart');
  const outcome = m.kind === 'capacity' && m.outcome
    ? `<span class="chip ${m.outcome === 'cutoff' ? 'q-x' : 'ck'}">${esc(t(`unit.outcome.${m.outcome}`))}</span>` : '';
  return `<section class="card col" style="gap:10px">
    <div class="row wrap" style="gap:10px"><b>${esc(t(`unit.kind.${m.kind || 'other'}`))}</b>${outcome}
      <span class="grow"></span><span class="sm mut">${esc(when(m.taken_at))}</span></div>
    ${m.result ? `<p class="h2" style="margin:0">${esc(m.result)}</p>` : ''}
    ${params.length ? `<div class="params">${params.map((p) => `<div class="param"><span class="k">${esc(tOr(`unit.param.${p.key}`, p.name || p.key))}</span><span class="v">${esc(p.display)}</span></div>`).join('')}</div>` : ''}
    ${m.note ? `<p class="sm">${esc(m.note)}</p>` : ''}
    ${charts.map((f) => `<a href="${esc(f.url)}" target="_blank" rel="noopener"><img src="${esc(f.url)}" alt="${esc(f.name)}" loading="lazy" style="width:100%;max-width:720px;border-radius:8px;background:var(--photo-bg)"></a>`).join('')}
    ${others.length ? `<div class="row wrap">${others.map((f) => `<a class="btn" href="${esc(f.url)}" download="${esc(f.name)}">${icon('file')}${esc(f.name)}</a>`).join('')}</div>` : ''}
    <div class="row wrap" style="gap:10px">
      ${m.source ? `<span class="sm mut grow">${esc(t('unit.source', {s: tOr(`unit.src.${m.source}`, m.source)}))}</span>` : '<span class="grow"></span>'}
      ${canDelete ? `<button class="btn quiet icon" data-act="unit-m-delete" data-v="${m.id}" aria-label="${esc(t('unit.m_delete'))}" data-tip="${esc(t('unit.m_delete'))}">${icon('trash')}</button>` : ''}
    </div>
  </section>`;
}

let cells = null; // known cell models, for "% of new" (stage 14.3)

function modelRow(u) {
  if (!cells) {
    cells = [];
    getJson('/api/hub/battery/profiles').then((p) => { cells = p.cells || []; hooks.render(); }).catch(() => {});
  }
  return `<div class="row wrap" style="gap:10px"><span class="lbl">${esc(t('bat.model_short'))}</span>
    <select class="inp" data-unit-model data-nodirty aria-label="${esc(t('bat.model_short'))}">
      <option value="">${esc(t('bat.model_none'))}</option>
      ${cells.map((c) => `<option value="${c.key}"${c.key === u.model ? ' selected' : ''}>${esc(c.name)} — ${esc(number(c.mah))} mAh</option>`).join('')}
    </select></div>`;
}

/** The unit page's "⋯": the history of the part and removing the unit (done at once, "Undo" in the toast). */
MENUS['unit-more'] = (v) => ({title: t('menu.more_unit'), items: [
  {href: `#/history/part/${v}`, label: t('card.history'), icon: 'clock'},
  {sep: true, act: 'unit-delete', label: t('unit.delete'), icon: 'trash', danger: true},
]});

export function unitView(key) {
  const u = unit.data && unit.data.label.toUpperCase() === String(key).toUpperCase() ? unit.data : null;
  if (!u) {
    if (unit.error) return `<nav class="crumb">${backLink('#/find')}</nav><div class="empty">${esc(unit.error)}</div>`;
    return `${loading()}`;
  }
  const seg = STATUSES.map((s) => `<button data-act="unit-status" data-v="${s}" class="${u.status === s ? 'on' : ''}">${esc(t(`unit.status.${s}`))}</button>`).join('');
  const stock = u.part.stock || [];
  const place = stock.length > 1
    ? `<select class="inp" data-unit-place data-nodirty aria-label="${esc(t('unit.place'))}">
        <option value="">${esc(t('unit.place_none'))}</option>
        ${stock.map((s) => `<option value="${s.id}"${s.id === u.stock_id ? ' selected' : ''}>${esc(s.place || t('unit.loose'))}${s.label ? ` · ${esc(s.label)}` : ''}</option>`).join('')}</select>`
    : `<span>${esc(u.place || (stock[0]?.place) || t('unit.loose'))}</span>`;
  const measured = [...(u.history || [])].reverse();
  return `<nav class="crumb">${backLink(`#/part/${u.part.id}`)}<a href="#/part/${u.part.id}">${esc(u.part.name)}</a> › <span>${esc(t('unit.title'))}</span></nav>
    <div class="col" style="gap:16px;max-width:900px">
      <div class="row wrap" style="gap:12px;align-items:center">
        <h1 class="h1" style="margin:0">${esc(u.label)}</h1>${statusChip(u.status)}
        <a class="chip no" href="#/part/${u.part.id}">#${u.part.id}</a>
        ${u.retired_at ? `<span class="sm mut">${esc(t('unit.retired_on', {at: when(u.retired_at, {style: 'date'})}))}</span>` : ''}
      </div>
      <p class="what">${esc(u.part.name)}</p>
      <section class="card col" style="gap:12px">
        <span class="lbl">${esc(t('unit.state'))}</span><div class="seg wrap">${seg}</div>
        <div class="row wrap" style="gap:10px"><span class="lbl">${esc(t('unit.place'))}</span>${place}</div>
        ${u.part.battery ? modelRow(u) : ''}
        <div class="col" style="gap:6px"><span class="lbl">${esc(t('unit.note'))}</span>
          ${u.note ? `<p class="sm notes">${esc(u.note)}</p>` : `<p class="sm mut">${esc(t('unit.no_note'))}</p>`}</div>
        <div class="row wrap">
          <button class="btn" data-act="unit-edit">${icon('edit')}${esc(t('unit.edit'))}</button>
          <button class="btn" data-act="unit-label">${icon('tag')}${esc(t('unit.label'))}</button>
          ${menuTrigger('unit-more', String(u.part.id), {tip: t('menu.more_unit')})}
        </div>
      </section>
      <div class="row wrap" style="justify-content:space-between"><h2 class="h2" style="margin:0">${esc(t('unit.measurements'))}</h2>
        <span class="sm mut">${esc(number(measured.length))}</span></div>
      ${measured.length ? measured.map(measurementBlock).join('') : `<p class="mut">${esc(t('unit.no_measurement'))}</p>`}
    </div>`;
}

/* --- search: a unit by its number ------------------------------------------- */

async function loadAll() {
  allLoading = true;
  try {
    all = (await getJson('/api/hub/units')).units;
  } catch {
    all = [];
  }
  allLoading = false;
  hooks.render();
}

/** A link to the unit when the search is a unit's number ("A5"), else ''. */
export function unitHit(query) {
  const q = String(query || '').trim().toUpperCase();
  if (!/^[A-OQ-Z]\d{1,6}$/.test(q)) return '';
  if (!all) {
    if (!allLoading) loadAll();
    return '';
  }
  const label = `${q[0]}${Number(q.slice(1))}`;
  const found = all.find((u) => u.label.toUpperCase() === label);
  if (!found) return '';
  const part = state.byId?.get(found.part_id);
  return `<a class="card row" href="#/unit/${esc(found.label)}" style="gap:10px">${icon('tag')}
    <b class="grow">${esc(t('unit.open', {label: found.label, part: part ? part.name : `#${found.part_id}`}))}</b>${statusChip(found.status)}${icon('next')}</a>`;
}

/* --- sheets, forms, actions -------------------------------------------------- */

function stockOptions(stock, selected) {
  return `<option value="">${esc(t('unit.place_none'))}</option>${(stock || []).map((s) => `<option value="${s.id}"${s.id === selected ? ' selected' : ''}>${esc(s.place || t('unit.loose'))}${s.label ? ` · ${esc(s.label)}` : ''}</option>`).join('')}`;
}

export const sheets = {
  // One sheet for "Add units…" (P3.12; it replaces "Add a unit" and "Add several"):
  // how many, where they come from (they just arrived and the quantity goes up,
  // or they are on hand already and only get numbers), their state, own numbers
  // and a note. `unit-add-many` opens it with two.
  'unit-new': (sheet) => {
    const card = state.card || {};
    const have = exactCount(card);
    const numbered = (units.list || []).length;
    const count = Math.max(1, Math.min(200, Number(sheet?.count) || 1));
    // A piece on hand can be numbered unless the card says all of them have numbers already.
    const canHave = !(have > 0 && have <= numbered);
    return `<h2 class="h2">${esc(t('unit.add_units_title'))}</h2>
    <p class="sm mut">${esc(t('unit.add_hint'))}</p>
    <form class="col form" data-form="unit-new">
      <label class="fld"><span>${esc(t('unit.how_many_new'))}</span><input class="inp num" type="number" name="count" min="1" max="200" value="${count}" inputmode="numeric"></label>
      <label class="pick"><input type="radio" name="kind" value="new" checked>
        <span class="col grow"><b>${esc(t('unit.new_arrives'))}</b><span class="sm mut">${esc(t('unit.new_arrives_sub', {from: number(have), to: number(have + 1)}))}</span></span></label>
      <label class="pick"><input type="radio" name="kind" value="have"${canHave ? '' : ' disabled'}>
        <span class="col grow"><b>${esc(t('unit.new_have'))}</b><span class="sm mut">${esc(t('unit.new_have_sub'))}</span></span></label>
      ${!numbered && have ? `<label class="row" style="gap:8px"><input type="checkbox" name="existing" value="${have}" checked>
        <span class="sm">${esc(t('unit.new_number_rest', {n: number(have)}))}</span></label>` : ''}
      <label class="fld"><span>${esc(t('unit.state'))}</span><select class="inp" name="status">
        ${STATUSES.filter((s) => s !== 'retired').map((s) => `<option value="${s}">${esc(t(`unit.status.${s}`))}</option>`).join('')}</select></label>
      <label class="fld"><span>${esc(t('unit.own_labels'))}</span><input class="inp" name="labels" placeholder="A1 A2 A3" autocomplete="off"></label>
      <label class="fld"><span>${esc(t('unit.note'))}</span><textarea class="inp" name="note" rows="3" placeholder="${esc(t('unit.new_note_ph'))}"></textarea></label>
      <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" type="submit">${esc(t('unit.add'))}</button></div></form>`;
  },
  'unit-edit': () => {
    const u = unit.data;
    return `<h2 class="h2">${esc(t('unit.edit'))}</h2>
      <form class="col form" data-form="unit-edit">
        <label class="fld"><span>${esc(t('unit.number'))}</span><input class="inp" name="label" value="${esc(u.label)}" required autocomplete="off"></label>
        <p class="sm mut">${esc(t('unit.number_hint'))}</p>
        <label class="fld"><span>${esc(t('unit.place'))}</span><select class="inp" name="stock_id">${stockOptions(u.part.stock, u.stock_id)}</select></label>
        <label class="fld"><span>${esc(t('unit.note'))}</span><textarea class="inp" name="note" rows="3">${esc(u.note)}</textarea></label>
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
  },
};

async function afterAdd(out) {
  if (!out) return;
  units.list = out.units;
  units.tracking = false;
  all = null;
  toast(t('unit.added', {labels: out.added.map((u) => u.label).join(', ')}));
}

async function patchUnit(body, done = t('card.saved')) {
  const out = await guarded(() => send('PATCH', `/api/hub/units/${unit.data.id}`, body), done);
  if (out) {
    unit.data = out;
    unit.key = out.label;
    all = null;
    units.partId = null; // the part card reads its units again
    if (body.label && location.hash !== `#/unit/${out.label}`) history.replaceState(history.state, '', `#/unit/${out.label}`);
  }
  return out;
}

export const forms = {
  // The body is what the two old sheets sent: one piece (`count` 1) as "Add a
  // unit" did, several as "Add several" did (they are on hand: `grow` false).
  'unit-new': async (data) => {
    const grow = data.get('kind') !== 'have';
    const count = Math.max(1, Math.min(200, Number(data.get('count')) || 1));
    const labels = String(data.get('labels') || '').split(/[\s,;]+/).filter(Boolean);
    const body = {count, grow, status: String(data.get('status') || 'unknown'), note: String(data.get('note') || '').trim()};
    if (labels.length) body.labels = labels;
    if (grow && data.get('existing')) body.existing = Number(data.get('existing'));
    const out = await guarded(() => send('POST', `/api/hub/parts/${state.card.id}/units`, body));
    if (!out) return;
    state.sheet = null;
    await afterAdd(out);
    // The quantity changed: the card reads it again.
    if (grow) await hooks.reloadCard?.(state.card.id);
  },
  'unit-edit': async (data) => {
    const stock = String(data.get('stock_id') || '');
    const out = await patchUnit({
      label: String(data.get('label') || '').trim(),
      note: String(data.get('note') || ''),
      stock_id: stock ? Number(stock) : null,
    });
    if (out) state.sheet = null;
  },
};

export const actions = {
  // Both removals are one operation in the history, files and all (tests/test_stage3_undo.py):
  // they go at once and the toast offers Undo.
  'unit-m-delete': async (v) => {
    const out = await guarded(() => send('DELETE', `/api/hub/measurements/${Number(v)}`));
    if (!out) return;
    undoToast(t('unit.m_deleted'), out);
    units.partId = null;
    all = null;
    await loadUnit(unit.key, true);
  },
  'unit-delete': async () => {
    const u = unit.data;
    const out = await guarded(() => send('DELETE', `/api/hub/units/${u.id}`));
    if (!out) return;
    undoToast(t('unit.deleted', {label: u.label}), out);
    units.partId = null;
    all = null;
    unit.data = null;
    location.hash = `#/part/${u.part.id}`;
  },
  'unit-track': () => { units.tracking = true; },
  'unit-new': () => { state.sheet = {kind: 'unit-new'}; },
  'unit-add-one': async () => {
    await afterAdd(await guarded(() => send('POST', `/api/hub/parts/${state.card.id}/units`, {count: 1})));
  },
  // The old "Add several": the same sheet, with two.
  'unit-add-many': () => { state.sheet = {kind: 'unit-new', count: 2}; },
  // One number for every piece the part has ("Number all 4").
  'unit-add-all': async (v) => {
    const count = Math.max(1, Math.min(200, Number(v) || 1));
    await afterAdd(await guarded(() => send('POST', `/api/hub/parts/${state.card.id}/units`, {count})));
  },
  'unit-status': async (v) => { await patchUnit({status: v}); },
  'unit-edit': () => { state.sheet = {kind: 'unit-edit'}; },
  // The one label sheet (labels.js) serves units too (P3.6).
  'unit-label': () => openLabel({unitId: unit.data.id}),
};

/** The place select on the unit card saves at once. */
export function onUnitInput(event) {
  const model = event.target.closest('[data-unit-model]');
  if (model) {
    patchUnit({model: model.value});
    return true;
  }
  const el = event.target.closest('[data-unit-place]');
  if (!el) return false;
  patchUnit({stock_id: el.value ? Number(el.value) : null});
  return true;
}
