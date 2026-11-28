/* One item in the Add queue: the "This item · P736" sheet (ported from Warsztat).
 *
 * Everything you do to a photo before the assistant recognises it: more shots
 * (phone, file or the bench camera), the main shot, a note, the quantity, a
 * tester measurement, the box it goes to, then "Done — recognise".
 *
 * The sheet shows data from `add.items`. The shell redraws a sheet only when
 * `state.sheet` changes, so after reloading the queue `redraw()` forces it.
 */

import {esc, guarded, hooks, icon, send, state, toast} from './core.js';
import {dateTime, number, t} from './i18n.js';
import {add, handleShot, loadAdd, propDraft} from './add.js';
import {boxField, openBoxPicker} from './boxes.js';
import {benchPhoto} from './viewfinder.js';
import {openCard} from './card.js';
import {sendPhotos} from './outbox-hub.js';
import {openPhoneCamera, preciseCamera} from './phonecam.js';

const shotUrl = (url, w) => (url ? `${url}${url.includes('?') ? '&' : '?'}w=${w}` : '');

function itemOf(iid) {
  return add.items.find((i) => i.id === iid);
}

function redraw() {
  const host = document.getElementById('sheet');
  if (host) host.dataset.kind = '';
  hooks.render();
}

async function reload() {
  await loadAdd();
  redraw();
}

/** Open the sheet of a queue item (from the queue, after a photo, from a link). */
export function openThing(iid) {
  const p = proposalOf(iid);
  if (p) { state.sheet = {kind: 'prop-edit', id: p.id, iid: Number(iid)}; return; }
  state.sheet = {kind: 'thing', iid: Number(iid)};
  if (!itemOf(Number(iid))) reload();
}

function title(item) {
  const r = item.recovery;
  if (r) return t('thing.title_recovery', {slot: item.location_hint || item.label || ''});
  return item.label ? t('thing.title_label', {label: item.label}) : t('thing.title');
}

function labelBlock(item) {
  const r = item.recovery;
  const src = r ? {board: r.board || t('thing.board'), photo: r.photo || '', k: r.k ?? ''} : null;
  if (r && r.bag) {
    return `<div class="lblbig"><b class="mono">${esc(item.label || '')}</b><span>${esc(t('thing.rec_bag', src))}</span></div>`;
  }
  if (r && r.manual) {
    return `<div class="lblbig"><b class="mono">${esc(item.location_hint || '')}</b><span>${esc(t('thing.rec_manual'))}</span></div>`;
  }
  if (r) {
    const guess = [r.name, r.mpn, r.package].filter(Boolean).join(' · ') || '—';
    return `<div class="lblbig"><b class="mono">${esc(item.location_hint || '')}</b><span>${esc(t('thing.rec_slot', src))}</span></div>
      <div class="tline"><div class="col"><small>${esc(t('thing.rec_guess'))}</small>
        <span>${esc(guess)}${r.uncertain ? ` <b>(${esc(t('thing.uncertain'))})</b>` : ''}</span>
        ${r.notes ? `<span class="sm mut">${esc(r.notes)}</span>` : ''}</div></div>
      <p class="sm mut">${esc(t('thing.rec_hint'))}</p>`;
  }
  if (!item.label) return '';
  return `<div class="lblbig"><b class="mono">${esc(item.label)}</b><span>${esc(t('thing.label_hint'))}</span></div>`;
}

/** Where to go back after a shot, a measurement or a box: the merged
 * proposal sheet when that is where the person was (2026-11-24), else the
 * item's own sheet. */
export function sheetOf(iid) {
  const s = state.sheet;
  if (s?.kind === 'prop-edit') return {...s, iid, shot: undefined, draft: propDraft()};
  if (s?.back?.kind === 'prop-edit') return {...s.back, iid};
  return {kind: 'thing', iid};
}

/** A queue item with exactly one proposal waiting: its sheet is the proposal's. */
export function proposalOf(iid) {
  const mine = add.proposals.filter((x) => x.item_id === Number(iid));
  return mine.length === 1 ? mine[0] : null;
}

export function shotsBlock(item, sheet, {noMain = false} = {}) {
  const shots = item.shots?.length ? item.shots : [{id: item.id, url: item.photo_url}];
  const sel = shots.find((s) => s.id === sheet.shot) || shots[0];
  const many = shots.length > 1;
  const strip = shots.map((s) => {
    const main = s.id === item.id;
    return `<div class="tshot${s === sel ? ' on' : ''}">
      <button class="tshot-img" data-act="thing-shot-view" data-v="${s.id}" aria-label="${esc(t('thing.shot_view'))}"><img src="${esc(shotUrl(s.url, 160))}" alt="" loading="lazy"></button>
      ${many && main ? `<span class="tbadge on" title="${esc(t('thing.shot_is_main'))}">★</span>` : ''}
      ${many && !main && s.id && !noMain ? `<button class="tbadge" data-act="thing-shot-main" data-v="${s.id}" title="${esc(t('thing.shot_main'))}" aria-label="${esc(t('thing.shot_main'))}">★</button>` : ''}
      ${many && s.id ? `<button class="tdel" data-act="thing-shot-del" data-v="${s.id}" title="${esc(t('thing.shot_del'))}" aria-label="${esc(t('thing.shot_del'))}">×</button>` : ''}
    </div>`;
  }).join('');
  const bench = (state.status?.modules || []).some((m) => m.key === 'camera');
  return `<div class="tphoto"><img src="${esc(shotUrl(sel.url, 1024))}" alt="">
      <span class="chip">${esc(t('thing.shots', {n: shots.length}))}</span></div>
    <div class="row wrap tstrip">${strip}</div>
    <div class="row wrap">
      ${preciseCamera() ? `<button class="btn" data-act="thing-shot-pcam">${icon('camera')}${esc(t('thing.shot_add'))}</button>`
        : `<label class="btn">${icon('camera')}${esc(t('thing.shot_add'))}
        <input type="file" accept="image/*" capture="environment" data-upload="thing-shot" hidden></label>`}
      <label class="btn">${icon('file')}${esc(t('thing.shot_file'))}
        <input type="file" accept="image/*" multiple data-upload="thing-shot" hidden></label>
      ${bench ? `<button class="btn" data-act="thing-shot-bench">${icon('chip')}${esc(t('thing.shot_bench'))}</button>` : ''}
    </div>
    <p class="sm mut">${esc(t('thing.shot_hint'))}</p>`;
}

function noteBlock(item, sheet) {
  const note = item.payload_text || '';
  if (sheet.note) {
    return `<form class="col form" data-form="thing-note">
      <textarea class="inp" name="text" rows="3" aria-label="${esc(t('thing.note'))}" placeholder="${esc(t('thing.note_ph'))}">${esc(note)}</textarea>
      <div class="row wrap end"><button type="button" class="btn ghost" data-act="thing-note" data-v="0">${esc(t('common.cancel'))}</button>
        <button class="btn pri" type="submit">${esc(t('thing.note_save'))}</button></div></form>`;
  }
  if (note) {
    return `<div class="tline"><div class="col"><small>${esc(t('thing.note'))}</small><span>${esc(note)}</span></div>
      <button class="btn quiet" data-act="thing-note" data-v="1">${esc(t('thing.change'))}</button></div>`;
  }
  return `<button class="btn" data-act="thing-note" data-v="1">${icon('edit')}${esc(t('thing.note_add'))}</button>
    <p class="sm mut">${esc(t('thing.note_hint'))}</p>`;
}

function qtyBlock(item) {
  return `<div class="tline"><div class="col"><small>${esc(t('thing.qty'))}</small>
      <span>${item.qty ? esc(t('thing.qty_n', {n: number(item.qty)})) : esc(t('thing.qty_none'))}</span></div>
    <form class="row tqty" data-form="thing-qty">
      <button type="button" class="btn icon" data-act="thing-qty" data-v="-1" aria-label="${esc(t('thing.less'))}">${icon('minus')}</button>
      <input class="inp num" name="qty" type="number" min="1" step="1" value="${item.qty || ''}" placeholder="?" aria-label="${esc(t('thing.qty'))}">
      <button type="button" class="btn icon" data-act="thing-qty" data-v="1" aria-label="${esc(t('thing.more'))}">${icon('plus')}</button>
      <button class="btn quiet icon" type="submit" aria-label="${esc(t('thing.qty_save'))}" data-tip="${esc(t('thing.qty_save'))}">${icon('check')}</button>
    </form></div>`;
}

export function measText(r) {
  if (!r) return '';
  return r.summary || (r.lines || []).join(' · ');
}

function measureBlock(item) {
  if (item.measurement && Object.keys(item.measurement).length) {
    return `<div class="tline"><div class="col"><small>${esc(t('thing.meas'))}</small><span class="mono sm">${esc(measText(item.measurement))}</span></div>
      <button class="btn quiet" data-act="thing-measure">${esc(t('thing.change'))}</button></div>`;
  }
  return `<button class="btn" data-act="thing-measure">⚡ ${esc(t('thing.meas_btn'))}</button>
    <p class="sm mut">${esc(t('thing.meas_hint'))}</p>`;
}

function boxBlock(item) {
  const r = item.recovery;
  if (r && !r.bag && !r.manual) return '';
  const hint = item.location_hint || '';
  const box = hint ? state.snap?.boxes.find((b) => b.code === hint) : null;
  const where = `<div class="col" style="gap:6px"><small>${esc(t('thing.box'))}</small>
      ${boxField({box, code: hint, pick: 'thing-box', clear: 'thing-box-clear'})}
      ${hint ? '' : `<p class="sm mut">${esc(t('thing.box_hint'))}</p>`}</div>`;
  if (r) return where;
  return `${where}
    <button class="btn" data-act="thing-slot">${icon('recycle')}${esc(t('thing.slot', {slot: add.slotSuggestion || 'P1-01'}))}</button>
    <p class="sm mut">${esc(t('thing.slot_hint'))}</p>`;
}

function doneBlock(item) {
  const r = item.recovery;
  const asked = item.recognize_requested_at;
  const finish = asked
    ? `<p class="sm mut center">${esc(t('thing.asked'))}</p>
      <button class="btn pri big" data-act="sheet-close">${icon('check')}${esc(t('thing.done'))}</button>
      <button class="btn quiet" data-act="thing-recognize" data-v="0">${esc(t('thing.hold'))}</button>`
    : `<button class="btn pri big" data-act="thing-recognize" data-v="1">${icon('spark')}${esc(t('thing.recognize'))}</button>
      <p class="sm mut center">${esc(t('thing.recognize_hint'))}</p>
      <button class="btn quiet" data-act="sheet-close">${esc(t('thing.later'))}</button>`;
  return `${finish}
    <button class="btn quiet danger" data-act="thing-discard">${esc(r && !r.bag ? t('thing.discard_slot', {slot: item.location_hint || ''}) : t('thing.discard'))}</button>`;
}

/** Is there a measurement already? On a queue item it is the attached one; on a
 * part from stock (`sheet.pid`) the card's tester parameters. */
function hasMeasurement(sheet, item) {
  if (sheet.pid) return Boolean(state.card?.id === sheet.pid && (state.card.params || []).some((p) => p.src?.kind === 'tester'));
  return Boolean(item?.measurement && Object.keys(item.measurement).length);
}

function measureSheet(sheet) {
  const item = sheet.iid ? itemOf(sheet.iid) : null;
  const m = sheet.m || {stage: 'checking'};
  const res = m.result || (item && item.measurement && Object.keys(item.measurement).length ? item.measurement : null);
  const had = hasMeasurement(sheet, item);
  // ic-tester says part=none when nothing conducts on pins 1-3 — a chip looks the same.
  const isIc = res && !res.part && (/^->\|-\s*\d+$/.test(res.type || '') || (res.lines || []).some((l) => /^\d{3}=.*x/.test(l)));
  const nothing = res && (res.part === 'none' || (res.part === 'ic' && !(res.chip_names || []).length) || /No component/i.test(res.type || ''));
  const msg = {
    checking: t('meas.checking'),
    off: t('meas.off', {error: m.error || t('meas.no_answer')}),
    ready: had && !m.result ? t(sheet.pid ? 'meas.part_has_one' : 'meas.has_one') : t(sheet.pid ? 'meas.part_ready' : 'meas.ready'),
    measuring: t('meas.measuring'),
    error: t('meas.error', {error: m.error || ''}),
    result: nothing ? (res.hint || t('meas.nothing')) : isIc ? t('meas.ic') : t(sheet.pid ? 'meas.part_save_q' : 'meas.attach_q'),
  }[m.stage];
  const busy = m.stage === 'checking' || m.stage === 'measuring';
  return `<h2 class="h2">${esc(t('meas.title'))}</h2>
    <p class="mut">${esc(msg)}</p>
    ${res ? `<img class="schem" alt="" src="/api/schematic.svg?measurement=${encodeURIComponent(JSON.stringify(res))}">
      <p class="sm mono mut">${esc(measText(res))}</p>` : ''}
    <div class="col" style="gap:8px">
      ${m.stage === 'off'
        ? `<button class="btn big" data-act="meas-check">${esc(t('meas.retry'))}</button>`
        : `<button class="btn big${m.stage === 'result' ? '' : ' pri'}" data-act="meas-run" ${busy ? 'disabled' : ''}>⚡ ${esc(t(m.result ? 'meas.again' : 'meas.run'))}</button>`}
      ${m.stage === 'result' && !nothing ? `<button class="btn pri big" data-act="meas-attach">${icon('check')}${esc(t(sheet.pid ? 'meas.part_save' : 'meas.attach'))}</button>` : ''}
      ${!sheet.pid && had ? `<button class="btn quiet" data-act="meas-detach">${esc(t('meas.detach'))}</button>` : ''}
      ${sheet.back ? `<button class="btn ghost" data-act="meas-back">${icon('back')}${esc(t('thing.back'))}</button>`
        : sheet.from === 'thing' ? `<button class="btn ghost" data-act="thing-back">${icon('back')}${esc(t('thing.back'))}</button>`
        : `<button class="btn ghost" data-act="sheet-close">${esc(t('common.close'))}</button>`}
    </div>`;
}

export const sheets = {
  thing: (sheet) => {
    const item = itemOf(sheet.iid);
    if (!item) return `<h2 class="h2">${esc(t('thing.title'))}</h2><p class="mut">${esc(add.loaded ? t('thing.gone') : t('state.loading'))}</p>`;
    return `<div class="col" style="gap:2px"><h2 class="h2">${esc(title(item))}</h2>
        <span class="sm mut">#${item.id}${item.created_at ? ` · ${esc(dateTime(item.created_at, {dateStyle: 'short', timeStyle: 'short'}))}` : ''}</span></div>
      <div class="col thing" style="gap:12px">
        ${labelBlock(item)}
        ${item.kind === 'photo' || item.photo_url ? shotsBlock(item, sheet) : `<div class="tline"><span>${esc(item.payload_text || '')}</span></div>`}
        ${item.kind === 'photo' || item.photo_url ? noteBlock(item, sheet) : ''}
        ${qtyBlock(item)}
        ${measureBlock(item)}
        ${boxBlock(item)}
        ${doneBlock(item)}
      </div>`;
  },
  'thing-measure': measureSheet,
  'thing-slot-typed': (sheet) => `<h2 class="h2">${esc(t('thing.slot_typed_title'))}</h2>
    <p class="mut">${esc(t('thing.slot_typed_hint'))}</p>
    <form class="col form" data-form="thing-slot-typed">
      <input class="inp mono" name="slot" aria-label="${esc(t('thing.slot_typed'))}" autocomplete="off" spellcheck="false" placeholder="P1-07" pattern="[Pp]\\d+-\\d+" required>
      <div class="row wrap end"><button type="button" class="btn ghost" data-act="thing-back">${esc(t('common.cancel'))}</button>
        <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`,
};

/* --- writes -------------------------------------------------------------- */

async function setQty(iid, qty) {
  const out = await guarded(() => send('POST', `/api/intake/${iid}/qty`, {qty}),
    qty ? t('thing.qty_saved', {n: number(qty)}) : t('thing.qty_cleared'));
  if (out) await reload();
}

async function setBox(iid, code) {
  const form = new FormData();
  form.append('text', code || '');
  const out = await guarded(() => send('POST', `/api/intake/${iid}/location`, form),
    code ? t('thing.box_saved', {code}) : t('thing.box_cleared'));
  state.sheet = {kind: 'thing', iid};
  if (out) await reload();
}

async function checkTester() {
  const sheet = state.sheet;
  sheet.m = {stage: 'checking'};
  redraw();
  try {
    const st = await (await fetch('/api/tester/status', {cache: 'no-cache'})).json();
    sheet.m = st.available ? {stage: 'ready'} : {stage: 'off', error: st.error};
  } catch (error) { sheet.m = {stage: 'off', error: error.message}; }
  if (state.sheet === sheet) redraw();
}

/** The box picker answers here when it was opened from an item. */
export async function thingBoxChosen(id, sheet) {
  const box = state.boxById.get(id);
  await setBox(sheet.iid, box?.code || '');
}

export function thingActions() {
  return {
    'thing-open': (v) => openThing(v),
    'thing-back': () => { state.sheet = {kind: 'thing', iid: state.sheet.iid}; },
    'thing-shot-view': (v) => { state.sheet = {...state.sheet, shot: Number(v)}; },
    'thing-shot-del': async (v) => {
      const iid = state.sheet.iid;
      if (!window.confirm(t('thing.shot_del_q'))) return false;
      const out = await guarded(() => send('DELETE', `/api/intake/${iid}/shots/${Number(v)}`), t('thing.shot_deleted'));
      if (out) {
        state.sheet = sheetOf(out.id || iid);
        await reload();
      }
      return false;
    },
    'thing-shot-main': async (v) => {
      const iid = state.sheet.iid;
      const out = await guarded(() => send('POST', `/api/intake/${iid}/shots/${Number(v)}/main`), t('thing.shot_main_set'));
      if (out) {
        // The main shot becomes the item: its id may change.
        if (out.id && out.id !== iid) state.sheet = {kind: 'thing', iid: out.id};
        await reload();
      }
      return false;
    },
    'thing-shot-bench': () => { if (state.sheet.kind === 'prop-edit') state.sheet = sheetOf(state.sheet.iid); benchPhoto({kind: 'shot', iid: state.sheet.iid}); return false; },
    'thing-shot-pcam': () => { if (state.sheet.kind === 'prop-edit') state.sheet = sheetOf(state.sheet.iid); openPhoneCamera({kind: 'shot', iid: state.sheet.iid}, handleShot); return false; },
    'thing-note': (v) => { state.sheet = {...state.sheet, note: v === '1'}; },
    'thing-qty': async (v) => {
      const item = itemOf(state.sheet.iid) || {};
      await setQty(item.id, Math.max(1, (item.qty || 1) + Number(v)));
      return false;
    },
    'thing-measure': () => {
      state.sheet = {kind: 'thing-measure', iid: state.sheet.iid, from: 'thing'};
      checkTester();
    },
    // The same tester sheet for a proposal waiting for approval (its queue item)
    // and for a part already in stock (2026-11-19: "measure both").
    'prop-measure': (v) => {
      const back = state.sheet?.kind === 'prop-edit' ? sheetOf(Number(v)) : null;
      state.sheet = {kind: 'thing-measure', iid: Number(v), from: 'prop', back};
      checkTester();
    },
    'meas-back': () => { state.sheet = state.sheet.back; },
    'part-measure': (v) => {
      state.sheet = {kind: 'thing-measure', pid: Number(v), from: 'card'};
      checkTester();
    },
    'meas-check': () => { checkTester(); return false; },
    'meas-run': async () => {
      const sheet = state.sheet;
      sheet.m = {stage: 'measuring', result: sheet.m?.result};
      redraw();
      try {
        const r = await send('POST', '/api/tester/measure');
        sheet.m = {stage: 'result', result: r};
      } catch (error) { sheet.m = {stage: 'error', error: error.message}; }
      if (state.sheet === sheet) redraw();
      return false;
    },
    'meas-attach': async () => {
      const sheet = state.sheet;
      if (sheet.pid) {
        const card = await guarded(() => send('POST', `/api/warsztat/parts/${sheet.pid}/measurement`, sheet.m.result), t('meas.part_saved'));
        if (!card) return false;
        state.sheet = null;
        await openCard(sheet.pid, true);
        return false;
      }
      const out = await guarded(() => send('POST', `/api/intake/${sheet.iid}/measurement`, sheet.m.result), t('meas.attached'));
      if (!out) return false;
      state.sheet = sheet.back || (sheet.from === 'thing' ? {kind: 'thing', iid: sheet.iid} : null);
      await reload();
      return false;
    },
    'meas-detach': async () => {
      const sheet = state.sheet;
      const out = await guarded(() => send('POST', `/api/intake/${sheet.iid}/measurement`, {}), t('meas.detached'));
      if (!out) return false;
      state.sheet = sheet.back || (sheet.from === 'thing' ? {kind: 'thing', iid: sheet.iid} : null);
      await reload();
      return false;
    },
    'thing-box': () => {
      const item = itemOf(state.sheet.iid);
      openBoxPicker({purpose: 'thing', iid: item.id});
    },
    'thing-box-clear': async () => { await setBox(state.sheet.iid, ''); return false; },
    'thing-slot': async () => { await setBox(state.sheet.iid, add.slotSuggestion || 'P1-01'); return false; },
    'thing-slot-type': () => { state.sheet = {kind: 'thing-slot-typed', iid: state.sheet.iid}; },
    'thing-recognize': async (v) => {
      const iid = state.sheet.iid;
      const wanted = v === '1';
      const out = await guarded(() => send('POST', `/api/intake/${iid}/recognize?wanted=${wanted}`),
        t(wanted ? 'thing.asked_toast' : 'thing.held_toast'));
      if (!out) return false;
      state.sheet = null;
      await loadAdd();
      return undefined;
    },
    'thing-discard': () => { state.sheet = {kind: 'item-delete', id: state.sheet.iid}; },
  };
}

export const forms = {
  'thing-note': async (data, sheet) => {
    const form = new FormData();
    form.append('text', String(data.get('text') || '').trim());
    const out = await guarded(() => send('POST', `/api/intake/${sheet.iid}/note`, form), t('thing.note_saved'));
    if (!out) return;
    state.sheet = {kind: 'thing', iid: sheet.iid};
    await reload();
  },
  'thing-qty': async (data, sheet) => {
    const n = parseInt(String(data.get('qty') || ''), 10);
    await setQty(sheet.iid, Number.isFinite(n) && n > 0 ? n : null);
  },
  'thing-slot-typed': async (data, sheet) => {
    await setBox(sheet.iid, String(data.get('slot') || '').trim().toUpperCase());
  },
};

export const uploads = {
  'thing-shot': async (file, el) => {
    const iid = state.sheet?.iid;
    if (!iid) return;
    // Through the outbox: a shot taken without signal waits on the phone.
    const keep = state.sheet?.kind === 'prop-edit' ? sheetOf(iid) : null;
    const sent = await sendPhotos([...el.files], iid);
    if (sent.length) toast(t('thing.shot_added', {n: sent.length}));
    if (keep) state.sheet = keep;
    await reload();
  },
};
