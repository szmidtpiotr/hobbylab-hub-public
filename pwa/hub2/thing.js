/* One item in the Add queue: the "This item · P736" sheet (ported from Warsztat).
 *
 * Everything you do to a photo before the assistant recognises it: more shots
 * (phone, file or the bench camera), the main shot, a note, the quantity, a
 * tester measurement, the box it goes to, then "Done — recognise".
 *
 * The sheet shows data from `add.items`. The shell redraws a sheet only when
 * `state.sheet` changes, so after reloading the queue `redraw()` forces it.
 */

import {backBtn, confirmTap, esc, guarded, hooks, icon, runWrite, send, state, toast} from './core.js';
import {dateTime, number, t} from './i18n.js';
import {add, itemOf, itemStamp, loadAdd, propDraft} from './add.js';
import {boxField} from './boxes.js';
import {openChooser} from './choose.js';
import {openCard} from './card.js';
import {sendPhotos} from './outbox-hub.js';
import {itemBlock as wholeBoxBlock} from './wholebox.js';
import {qtyControl, readQty} from './qty.js';

const shotUrl = (url, w) => (url ? `${url}${url.includes('?') ? '&' : '?'}w=${w}` : '');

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
      ${many && main ? `<span class="tbadge on" title="${esc(t('thing.shot_is_main'))}">${icon('star')}</span>` : ''}
    </div>`;
  }).join('');
  // The round icons stand on the big photo and act on the shot shown there (the
  // thumbnails are too small for a touch target): make it the main one, delete it.
  const name = (key) => `aria-label="${esc(t(key))}" data-tip="${esc(t(key))}"`;
  const canMain = many && sel.id && sel.id !== item.id && !noMain;
  const tools = many && sel.id ? `<div class="ptools" role="toolbar" aria-label="${esc(t('card.photo_tools'))}">
      ${canMain ? `<button type="button" class="btn icon onphoto" data-act="thing-shot-main" data-v="${sel.id}" ${name('thing.shot_main')}>${icon('star')}</button>` : ''}
      <button type="button" class="btn icon onphoto" data-act="thing-shot-del" data-v="${sel.id}" data-arm="tap" ${name('thing.shot_del')}>${icon('trash')}</button></div>` : '';
  return `<div class="tphoto"><img src="${esc(shotUrl(sel.url, 1024))}" alt="">
      <span class="chip">${esc(t('thing.shots', {n: shots.length}))}</span>${tools}</div>
    <div class="row wrap tstrip">${strip}</div>
    <div class="row wrap"><button type="button" class="btn" data-act="thing-shot-add">${icon('camera')}${esc(t('thing.shot_add'))}</button></div>
    <p class="sm mut">${esc(t('thing.shot_hint'))}</p>`;
}

function noteBlock(item, sheet) {
  const note = item.payload_text || '';
  if (sheet.note) {
    return `<form class="col form" data-form="thing-note">
      <textarea class="inp" name="text" rows="3" aria-label="${esc(t('thing.note'))}" placeholder="${esc(t('thing.note_ph'))}">${esc(note)}</textarea>
      <div class="row wrap end"><button type="button" class="btn icon" data-act="thing-note" data-v="0" aria-label="${esc(t('common.cancel'))}" data-tip="${esc(t('common.cancel'))}">${icon('close')}</button>
        <button class="btn" type="submit">${esc(t('thing.note_save'))}</button></div></form>`;
  }
  if (note) {
    return `<div class="tline"><div class="col"><small>${esc(t('thing.note'))}</small><span>${esc(note)}</span></div>
      <button class="btn" data-act="thing-note" data-v="1">${esc(t('thing.change'))}</button></div>`;
  }
  return `<button class="btn" data-act="thing-note" data-v="1">${icon('edit')}${esc(t('thing.note_add'))}</button>
    <p class="sm mut">${esc(t('thing.note_hint'))}</p>`;
}

/** The amount (stage 5, P5.2): the shared quantity control in its own form, one "Save";
 * the shortcuts change the field only. Empty = not given (the assistant counts it). */
function qtyBlock(item) {
  const kind = item.qty_kind === 'approx' || item.qty_kind === 'some' ? item.qty_kind : 'exact';
  const said = kind === 'some' ? t('card.q.some')
    : item.qty ? `${kind === 'approx' ? '~' : ''}${t('thing.qty_n', {n: number(item.qty)})}` : t('thing.qty_none');
  return `<form class="col" data-form="thing-qty" autocomplete="off" style="gap:8px">
      <div class="col"><small>${esc(t('card.quantity'))}</small><span>${esc(said)}</span></div>
      <div class="row wrap">${qtyControl({kind, n: kind === 'some' ? '' : item.qty || ''}, {min: 1, approx10: true})}
        <button class="btn" type="submit">${esc(t('card.save'))}</button></div>
    </form>`;
}

/** The amount typed in the sheet and not saved yet: {qty, kind}, else null. */
function typedQty() {
  const form = document.querySelector('#sheet form[data-form="thing-qty"]');
  if (!form) return null;
  const changed = [...form.querySelectorAll('input[name=qkind], input[name=n]')]
    .some((el) => (el.type === 'radio' ? el.checked !== el.defaultChecked : el.value !== el.defaultValue));
  return changed ? qtyBody(readQty(new FormData(form))) : null;
}

/** What `POST /api/intake/{id}/qty` gets: a number from 1 up (else null = not given) and the kind. */
function qtyBody(q) {
  const n = q.kind === 'some' || q.n == null || !Number.isFinite(q.n) ? null : Math.round(q.n);
  return {qty: n && n > 0 ? n : null, kind: q.kind};
}

export function measText(r) {
  if (!r) return '';
  return r.summary || (r.lines || []).join(' · ');
}

function measureBlock(item) {
  if (item.measurement && Object.keys(item.measurement).length) {
    return `<div class="tline"><div class="col"><small>${esc(t('thing.meas'))}</small><span class="mono sm">${esc(measText(item.measurement))}</span></div>
      <button class="btn" data-act="thing-measure">${icon('bolt')}${esc(t('add.measured'))}</button></div>`;
  }
  return `<button class="btn" data-act="thing-measure">${icon('bolt')}${esc(t('thing.meas_btn'))}</button>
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

/** The sheet's footer: [delete] ... [hold] [the primary]. Before the recognition is asked for,
 * the primary is "Recognise"; once asked, it is "Close" and "Hold" takes the thing back. */
function doneBlock(item) {
  const r = item.recovery;
  const asked = item.recognize_requested_at;
  const slot = r && !r.bag ? item.location_hint || '' : '';
  const discard = `<button class="btn danger" data-act="thing-discard" data-arm="tap"${slot ? ` data-tip="${esc(t('thing.discard_slot_tip', {slot}))}"` : ''}>${icon('trash')}${esc(t('thing.discard'))}</button>`;
  const finish = asked
    ? `<button class="btn" data-act="thing-recognize" data-v="0" data-tip="${esc(t('thing.hold_tip'))}">${esc(t('thing.hold'))}</button>
      <button class="btn pri" data-act="sheet-close">${esc(t('thing.done'))}</button>`
    : `<button class="btn pri" data-act="thing-recognize" data-v="1">${esc(t('thing.recognize'))}</button>`;
  return `<p class="sm mut center">${esc(t(asked ? 'thing.asked' : 'thing.recognize_hint'))}</p>
    <div class="row wrap end">${discard}<span class="grow"></span>${finish}</div>`;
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
  return `${sheet.back ? backBtn('meas-back') : sheet.from === 'thing' ? backBtn('thing-back') : ''}<h2 class="h2">${esc(t('meas.title'))}</h2>
    <p class="mut">${esc(msg)}</p>
    ${res ? `<img class="schem" alt="" src="/api/schematic.svg?measurement=${encodeURIComponent(JSON.stringify(res))}">
      <p class="sm mono mut">${esc(measText(res))}</p>` : ''}
    <div class="col" style="gap:8px">
      ${m.stage === 'off'
        ? `<button class="btn big" data-act="meas-check">${esc(t('meas.retry'))}</button>`
        : `<button class="btn big${m.stage === 'result' ? '' : ' pri'}" data-act="meas-run" ${busy ? 'disabled' : ''}>⚡ ${esc(t(m.result ? 'meas.again' : 'meas.run'))}</button>`}
      ${m.stage === 'result' && !nothing ? `<button class="btn pri big" data-act="meas-attach">${icon('check')}${esc(t(sheet.pid ? 'meas.part_save' : 'meas.attach'))}</button>` : ''}
      ${!sheet.pid && had ? `<button class="btn quiet" data-act="meas-detach">${esc(t('meas.detach'))}</button>` : ''}
      ${sheet.back || sheet.from === 'thing' ? '' : `<button class="btn ghost" data-act="sheet-close">${esc(t('common.close'))}</button>`}
    </div>`;
}

export const sheets = {
  thing: (sheet) => {
    const item = itemOf(sheet.iid);
    if (!item) return `<h2 class="h2">${esc(t('thing.title'))}</h2><p class="mut">${esc(add.loaded ? t('thing.gone') : t('state.loading'))}</p>`;
    return `<div class="col" style="gap:2px"><h2 class="h2">${esc(title(item))}</h2>
        <span class="sm mut">#${item.id}${item.created_at ? ` · ${esc(dateTime(item.created_at, {dateStyle: 'short', timeStyle: 'short'}))}` : ''}</span>${itemStamp(item)}</div>
      <div class="col thing" style="gap:12px">
        ${labelBlock(item)}
        ${item.kind === 'photo' || item.photo_url ? shotsBlock(item, sheet) : `<div class="tline"><span>${esc(item.payload_text || '')}</span></div>`}
        ${wholeBoxBlock(item)}
        ${item.kind === 'photo' || item.photo_url ? noteBlock(item, sheet) : ''}
        ${qtyBlock(item)}
        ${measureBlock(item)}
        ${boxBlock(item)}
        ${doneBlock(item)}
      </div>`;
  },
  'thing-measure': measureSheet,
  'thing-slot-typed': (sheet) => `${backBtn('thing-back')}<h2 class="h2">${esc(t('thing.slot_typed_title'))}</h2>
    <p class="mut">${esc(t('thing.slot_typed_hint'))}</p>
    <form class="col form" data-form="thing-slot-typed">
      <input class="inp mono" name="slot" aria-label="${esc(t('thing.slot_typed'))}" autocomplete="off" spellcheck="false" placeholder="P1-07" pattern="[Pp]\\d+-\\d+" required>
      <div class="row wrap end"><button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`,
};

/* --- writes -------------------------------------------------------------- */

async function setQty(iid, {qty, kind}) {
  const done = qty ? t('thing.qty_saved', {n: number(qty)}) : kind === 'some' ? t('card.saved') : t('thing.qty_cleared');
  const out = await guarded(() => send('POST', `/api/intake/${iid}/qty`, {qty, kind}), done);
  if (out) await reload();
  return out;
}

async function setBox(iid, code) {
  const out = await saveBox(iid, code, code ? t('thing.box_saved', {code}) : t('thing.box_cleared'));
  state.sheet = {kind: 'thing', iid};
  if (out) await reload();
}

/** The item's place hint as it is sent today; returns the answer or null. */
function saveBox(iid, code, done = '') {
  const form = new FormData();
  form.append('text', code || '');
  return guarded(() => send('POST', `/api/intake/${iid}/location`, form), done);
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

/** "Box" of an item: the shared place window (a hint until the item is approved —
 * "Undo" puts the previous hint back). Extra rows: the first free recovery
 * compartment and "Recovery compartment…" (typed). */
function pickBox(iid) {
  const item = itemOf(iid);
  if (!item) return;
  const before = item.location_hint || '';
  const slot = add.slotSuggestion || 'P1-01';
  const back = {kind: 'thing', iid};
  openChooser('place', {
    mode: 'hint', title: t('pick.title_put'), none: 'clear',
    current: before ? {code: before} : null,
    extra: [
      {label: t('thing.slot', {slot}), icon: 'recycle'},
      {label: `${t('thing.slot_typed')}…`, icon: 'recycle'},
    ],
    onPick: async (r) => {
      if (r.extra === 1) { state.sheet = {kind: 'thing-slot-typed', iid}; return true; }
      const code = r.extra === 0 ? slot : r.code;
      const out = await saveBox(iid, code);
      if (!out) return null;
      state.sheet = back;
      await reload();
      return out;
    },
    done: (r) => {
      if (r.extra === 1) return '';
      const code = r.extra === 0 ? slot : r.code;
      return code ? t('thing.box_saved', {code}) : t('thing.box_cleared');
    },
    undo: async () => {
      if (!await saveBox(iid, before)) return;
      await loadAdd();
      if (state.sheet?.kind === 'thing' && state.sheet.iid === iid) redraw();
    },
  });
}

export function thingActions() {
  return {
    'thing-open': (v) => openThing(v),
    'thing-back': () => { state.sheet = {kind: 'thing', iid: state.sheet.iid}; },
    // Another shot or the note editor opened/closed: a typed amount or note stays (P3.3).
    'thing-shot-view': (v) => { hooks.keepTyped?.(); state.sheet = {...state.sheet, shot: Number(v)}; },
    'thing-shot-del': async (v, el) => {
      const iid = state.sheet.iid;
      if (!confirmTap(el)) return false;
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
    // "Add shot…": the shared photo window (stage 4, P4.1); the sheet it was opened from comes back by itself.
    'thing-shot-add': () => {
      hooks.keepTyped?.();
      const iid = state.sheet.iid;
      openChooser('photo', {title: t('thing.shot_src'), multiple: true, onPick: async ({files}) => {
        // Through the outbox: a shot taken without signal waits on the phone.
        const sent = await sendPhotos(files, iid);
        if (sent.length) toast(t('thing.shot_added', {n: sent.length}));
        await reload();
        return sent;
      }});
    },
    'thing-note': (v) => { hooks.keepTyped?.(); state.sheet = {...state.sheet, note: v === '1'}; },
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
      const before = sheet.m?.result;
      // The sheet's own "measuring" stage is the screen's state; a failure is a toast.
      await runWrite(async () => {
        sheet.m = {stage: 'measuring', result: before};
        redraw();
        sheet.m = {stage: 'result', result: await send('POST', '/api/tester/measure')};
      }, {lock: 'thing:measure', onError: (error) => {
        sheet.m = before ? {stage: 'result', result: before} : {stage: 'ready'};
        toast(error.message, true);
      }});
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
    'meas-detach': async (v, el) => {
      if (!confirmTap(el)) return false;
      const sheet = state.sheet;
      const out = await guarded(() => send('POST', `/api/intake/${sheet.iid}/measurement`, {}), t('meas.detached'));
      if (!out) return false;
      state.sheet = sheet.back || (sheet.from === 'thing' ? {kind: 'thing', iid: sheet.iid} : null);
      await reload();
      return false;
    },
    'thing-box': () => { pickBox(state.sheet.iid); },
    'thing-box-clear': async () => { await setBox(state.sheet.iid, ''); return false; },
    'thing-slot': async () => { await setBox(state.sheet.iid, add.slotSuggestion || 'P1-01'); return false; },
    'thing-recognize': async (v) => {
      const iid = state.sheet.iid;
      const wanted = v === '1';
      // An amount typed and not saved goes first: the assistant reads it with the photo.
      const typed = wanted ? typedQty() : null;
      if (typed && !await setQty(iid, typed)) return false;
      const out = await guarded(() => send('POST', `/api/intake/${iid}/recognize?wanted=${wanted}`),
        t(wanted ? 'thing.asked_toast' : 'thing.held_toast'));
      if (!out) return false;
      state.sheet = null;
      await loadAdd();
      return undefined;
    },
    'thing-discard': async (v, el) => {
      if (!confirmTap(el)) return false;
      const out = await guarded(() => send('DELETE', `/api/intake/${state.sheet.iid}`), t('add.queue.removed'));
      if (!out) return false;
      state.sheet = null;
      await loadAdd();
      return undefined;
    },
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
    await setQty(sheet.iid, qtyBody(readQty(data)));
  },
  'thing-slot-typed': async (data, sheet) => {
    await setBox(sheet.iid, String(data.get('slot') || '').trim().toUpperCase());
  },
};

// (the extra shots go through the shared photo window: see 'thing-shot-add')
export const uploads = {};
