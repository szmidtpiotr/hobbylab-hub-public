/* Pins of a module or IC on the part card, and the hub's KiCad libraries
 * in Settings (stage 13, ADR-034).
 *
 * A description is shared: parts only point at it. KiCad first ("Find in
 * KiCad" lists symbols with pins and row pitch), the assistant for modules
 * KiCad does not know (now or at a chosen moment), a person confirms a draft
 * with "Mark verified".
 */

import {MENUS, menuTrigger} from './menu.js';
import {confirmTap, esc, getJson, guarded, hooks, icon, send, state, toast, when} from './core.js';
import {fixed, t} from './i18n.js';
import {wakeToast} from './settings.js';

const pins = {partId: null, data: null, error: '', candidates: null, defs: null};
const kicad = {data: null, loading: false, timer: 0};

/** Read the part's pins (description, waiting jobs) again — also after a
 * "describe the pins" job came through the chat. */
export async function loadPins(partId) {
  pins.partId = partId;
  pins.data = null;
  pins.error = '';
  pins.candidates = null;
  try {
    pins.data = await getJson(`/api/hub/parts/${partId}/pins`);
  } catch (error) {
    pins.error = error.status === 409 ? '' : error.message;
  }
  hooks.render();
}

function pinGrid(list) {
  const half = Math.ceil(list.length / 2);
  const rows = [];
  for (let i = 0; i < half; i += 1) {
    const j = list.length - 1 - i;
    const right = j >= half ? `<span class="pr">${esc(list[j])}</span><span class="pn">${j + 1}</span>` : '<span></span><span></span>';
    rows.push(`<span class="pn">${i + 1}</span><span class="pl">${esc(list[i])}</span>${right}`);
  }
  return `<div class="pingrid" style="display:grid;grid-template-columns:auto 1fr 1fr auto;gap:2px 10px;font-family:monospace">${rows.join('')}</div>`;
}

function defBlock(d) {
  const badge = d.status === 'verified'
    ? `<span class="st on">${esc(t('pins.verified'))}</span>`
    : `<span class="st busy">${esc(t('pins.draft'))}</span>`;
  const pitch = d.row_pitch
    ? t('pins.pitch', {n: d.row_pitch, mm: fixed(d.row_pitch * 2.54, 2)})
    : t('pins.no_pitch');
  const shared = (d.parts || []).filter((p) => p !== state.card?.id);
  return `<div class="row wrap"><b>${esc(d.name)}</b>${badge}<span class="sm mut">${esc(t('pins.version', {v: d.version}))}</span></div>
    <p class="sm">${esc(pitch)}</p>
    ${d.kicad_symbol ? `<p class="sm mut">KiCad: ${esc(d.kicad_symbol)}${d.kicad_footprint ? ` / ${esc(d.kicad_footprint)}` : ''}</p>` : ''}
    <p class="sm mut">${esc(t('pins.source', {s: d.source || '-'}))}${d.verified_by ? ` &middot; ${esc(t('pins.verified_by', {who: d.verified_by, at: when(d.verified_at)}))}` : ''}</p>
    ${d.pins?.length ? pinGrid(d.pins) : `<p class="mut sm">${esc(t('pins.no_pins'))}</p>`}
    ${shared.length ? `<p class="sm mut">${esc(t('pins.shared', {parts: shared.map((p) => `#${p}`).join(', ')}))}</p>` : ''}
    ${d.notes ? `<p class="sm">${esc(d.notes)}</p>` : ''}`;
}

function candidatesBlock() {
  const c = pins.candidates;
  if (!c) return '';
  if (!c.installed) return `<p class="sm mut">${esc(t('pins.kicad_missing'))}</p>`;
  if (!c.candidates.length) return `<p class="sm mut">${esc(t('pins.kicad_none'))}</p>`;
  return `<div class="col" style="gap:6px"><span class="lbl">${esc(t('pins.kicad_found'))}</span>
    ${c.candidates.map((x) => `<div class="row wrap" style="gap:8px"><b class="grow">${esc(x.kicad_symbol)}</b>
      <span class="sm mut">${esc(t('pins.cand', {n: x.pins.length, p: x.row_pitch ?? '-'}))}</span>
      <button class="btn" data-act="pins-take" data-v="${esc(x.kicad_symbol)}">${esc(t('pins.use'))}</button></div>`).join('')}</div>`;
}

/** Can the pins be described by the assistant now? The same condition the old
 * "Describe with the assistant" button had: the section shows (no error) and
 * the description is not verified. */
export function canDescribePins(card) {
  if (pins.partId !== card.id || pins.error) return false;
  const p = pins.data;
  if (!p || (!p.eligible && !p.module_def)) return false;
  return p.module_def?.status !== 'verified';
}

/** "Ask the Assistant": a plain link in an empty section's sentence. It opens
 * the card's "Asystent" control with that job picked — it never queues anything
 * by itself (coordinator's decision 2, docs/przyciski-hub2.md). */
export function askLink(partId, job) {
  return `<button type="button" class="linkish" data-act="assistant" data-v="${partId}:${job}">${esc(t('card.ask_assistant'))}</button>`;
}

/** The "Pins" section of the part card ('' for parts that have no pins to describe). */
export function pinsSection(card) {
  if (pins.partId !== card.id) {
    loadPins(card.id);
    return '';
  }
  if (pins.error) return `<section class="card col" style="gap:8px"><span class="lbl">${esc(t('pins.title'))}</span><p class="sm mut">${esc(pins.error)}</p></section>`;
  const p = pins.data;
  if (!p || (!p.eligible && !p.module_def)) return '';
  const d = p.module_def;
  const jobs = (p.jobs || []).map((j) => `<div class="row wrap" style="gap:8px"><span class="chip no">${esc(t('pins.job'))}</span>
      <span class="sm">${esc(j.run_at ? t('pins.planned_at', {at: when(j.run_at)}) : t('pins.waiting'))}</span>
      ${j.run_at ? `<button class="btn quiet" data-act="pins-cancel" data-v="${j.id}">${esc(t('common.call_off'))}</button>` : ''}</div>`).join('');
  const verified = d?.status === 'verified';
  return `<section class="card col" style="gap:10px"><span class="lbl">${esc(t('pins.title'))}</span>
    ${d ? defBlock(d) : `<p class="mut sm">${esc(t('pins.none'))} ${askLink(card.id, 'pins')}</p>`}
    ${jobs}
    ${candidatesBlock()}
    <div class="row wrap">
      ${d && !verified ? `<button class="btn" data-act="pins-verify" data-v="${d.id}">${icon('check')}${esc(t('pins.mark_verified'))}</button>` : ''}
      ${verified ? '' : (p.kicad?.installed ? `<button class="btn" data-act="pins-kicad">${icon('search')}${esc(t('pins.find_kicad'))}</button>` : '')}
      <button class="btn" data-act="pins-share">${esc(t('pins.same_as'))}</button>
      ${menuTrigger('pins-more', card.id, {tip: t('menu.more_pins')})}
    </div></section>`;
}

/** "⋯ More: pins": the planning of a description (not a chat job: it sets a
 * time, and works without the chat) and, below a line, deleting the description
 * (a second tap, inside the open menu). A menu of one harmless item is that item as a button. */
MENUS['pins-more'] = (v) => {
  const d = pins.partId === Number(v) ? pins.data?.module_def : null;
  const later = !(pins.partId === Number(v)) || d?.status !== 'verified';
  return {title: t('menu.more_pins'), items: [
    {act: 'pins-plan', label: t('pins.describe_later'), hidden: !later},
    {sep: later, act: 'pins-unlink', label: t('pins.unlink'), icon: 'trash', danger: true, arm: 'tap', hidden: !d},
  ]};
};

/* --- Settings: KiCad libraries ------------------------------------------- */

async function loadKicad() {
  kicad.loading = true;
  try {
    kicad.data = await getJson('/api/settings/kicad');
  } catch (error) {
    kicad.data = {state: 'failed', error: error.message};
  }
  kicad.loading = false;
  clearTimeout(kicad.timer);
  if (kicad.data?.running) kicad.timer = setTimeout(loadKicad, 3000);
  hooks.render();
}

/** Settings card: install or update KiCad's libraries on the hub's server. */
export function kicadCard() {
  if (!kicad.data && !kicad.loading) loadKicad();
  const k = kicad.data || {};
  const [cls, label] = k.running ? ['busy', t('kicad.running', {step: k.step || ''})]
    : k.state === 'failed' ? ['err', t('kicad.failed', {error: k.error || '-'})]
      : k.installed ? ['on', t('kicad.done', {n: k.symbols ?? '?', at: when(k.finished_at)})]
        : ['off', t('kicad.none')];
  return `<section class="card col" style="gap:10px">
    <div class="row wrap" style="justify-content:space-between"><h3 class="h3">${esc(t('kicad.title'))}</h3><span class="st ${cls}">${esc(label)}</span></div>
    <p class="sm mut">${esc(t('kicad.hint'))}</p>
    <div><button class="btn" data-act="kicad-install"${k.running ? ' disabled' : ''}>${icon('file')}${esc(t(k.installed ? 'kicad.update' : 'kicad.install'))}</button></div></section>`;
}

/* --- sheets, forms, actions ------------------------------------------------ */

function localNow(hoursAhead) {
  const d = new Date(Date.now() + hoursAhead * 3600e3);
  d.setMinutes(0, 0, 0);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export const sheets = {
  'pins-plan': () => `<h2 class="h2">${esc(t('pins.describe_later'))}</h2><p class="sm mut">${esc(t('pins.plan_hint'))}</p>
    <form class="col form" data-form="pins-plan">
      <label class="fld"><span>${esc(t('pins.plan_at'))}</span><input class="inp" type="datetime-local" name="at" value="${localNow(3)}" required></label>
      <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" type="submit">${esc(t('pins.plan_ok'))}</button></div></form>`,
  'pins-share': () => {
    const defs = pins.defs || [];
    const options = defs.map((d) => `<option value="${d.id}">${esc(d.name)} (${esc(d.status === 'verified' ? t('pins.verified') : t('pins.draft'))}${d.parts.length ? `, ${d.parts.map((p) => `#${p}`).join(' ')}` : ''})</option>`).join('');
    return `<h2 class="h2">${esc(t('pins.same_as'))}</h2><p class="sm mut">${esc(t('pins.share_hint'))}</p>
      ${defs.length ? `<form class="col form" data-form="pins-share">
        <label class="fld"><span>${esc(t('pins.title'))}</span><select class="inp" name="def">${options}</select></label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('pins.use'))}</button></div></form>` : `<p class="mut">${esc(t('pins.share_none'))}</p>`}`;
  },
};

const partUrl = () => `/api/hub/parts/${state.card.id}`;

export const forms = {
  'pins-plan': async (data) => {
    const at = new Date(String(data.get('at') || ''));
    if (Number.isNaN(at.getTime())) return;
    const out = await guarded(() => send('POST', `${partUrl()}/module-def/describe`, {at: at.toISOString()}));
    if (!out) return;
    state.sheet = null;
    toast(out.status === 'kicad' ? t('pins.from_kicad') : t('pins.planned_at', {at: when(out.job?.run_at)}));
    await loadPins(state.card.id);
  },
  'pins-share': async (data) => {
    const out = await guarded(() => send('PUT', `${partUrl()}/module-def`, {module_def_id: Number(data.get('def'))}), t('card.saved'));
    if (!out) return;
    state.sheet = null;
    await loadPins(state.card.id);
  },
};

export const actions = {
  'pins-kicad': async () => {
    const out = await guarded(() => getJson(`${partUrl()}/module-def/kicad`));
    if (out) pins.candidates = out;
  },
  'pins-take': async (v) => {
    const out = await guarded(() => send('POST', `${partUrl()}/module-def/kicad`, {kicad_symbol: v}), t('card.saved'));
    if (out) await loadPins(state.card.id);
  },
  'pins-verify': async (v) => {
    const out = await guarded(() => send('POST', `/api/hub/module-defs/${Number(v)}/verify`, {by: 'person'}), t('card.saved'));
    if (out) await loadPins(state.card.id);
  },
  // From the "Asystent" fallback menu (the chat cannot work): the old button's request.
  'pins-describe': async () => {
    const out = await guarded(() => send('POST', `${partUrl()}/module-def/describe`, {}));
    if (!out) return;
    if (out.status === 'kicad') toast(t('pins.from_kicad'));
    else wakeToast(out);
    await loadPins(state.card.id);
    hooks.assistantRefresh?.();
  },
  'pins-plan': () => { state.sheet = {kind: 'pins-plan'}; },
  'pins-share': async () => {
    const out = await guarded(() => getJson('/api/hub/module-defs'));
    if (!out) return;
    pins.defs = out.module_defs || [];
    state.sheet = {kind: 'pins-share'};
  },
  'pins-unlink': async (v, el) => {
    if (!confirmTap(el)) return false;
    const out = await guarded(() => send('PUT', `${partUrl()}/module-def`, {module_def_id: null}), t('card.saved'));
    if (out) await loadPins(state.card.id);
  },
  'pins-cancel': async (v, el) => {
    if (!confirmTap(el)) return false;
    const out = await guarded(() => send('DELETE', `/api/hub/module-def-jobs/${Number(v)}`), t('card.saved'));
    if (out) await loadPins(state.card.id);
  },
  'kicad-install': async () => {
    const out = await guarded(() => send('POST', '/api/settings/kicad/install'));
    if (out) { kicad.data = out; loadKicad(); }
  },
};
