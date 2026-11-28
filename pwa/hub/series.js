/* Add by hand, series mode: a whole tray typed row by row (manual-add
 * mock-up 12).
 *
 * The box is chosen once; with "next compartment" on, every row goes into the
 * next empty compartment of that box (made when there is none). A row that
 * matches a part you already have adds stock to it at once (history, undo);
 * anything new goes to the assistant like a part typed by hand. Typing does
 * not redraw the screen — only the hint line under the field refreshes.
 */

import {esc, fold, guarded, hooks, icon, qtyChip, replaceBoxes, replaceRow, sections, send, state, toast, loading} from './core.js';
import {t} from './i18n.js';
import {openBoxPicker, pickers} from './boxes.js';

const ser = {
  box: null, // chosen box id
  perSlot: true, // every row into the next compartment of the box
  section: '', // section of the new things of this series ('' = the assistant picks)
  text: '',
  qty: '',
  other: false, // "it is a different part" — ignore the hint
  rows: [], // added in this series, newest first
};

/** "5" → exact, "~20" → about, "" → some; anything else → null. */
export function parseQty(raw) {
  const text = String(raw || '').trim().replace(',', '.');
  if (!text) return {kind: 'some'};
  const m = text.match(/^(~|ok\.?|about)?\s*(\d+(?:\.\d+)?)$/i);
  if (!m) return null;
  return {kind: m[1] ? 'approx' : 'exact', n: Number(m[2])};
}

/** The part you most likely mean, from what is typed (the shortest name wins). */
function hint(q) {
  const tokens = fold(q).split(/\s+/).filter(Boolean);
  if (!state.snap || fold(q).replace(/\s+/g, '').length < 3) return null;
  const label = q.trim().toUpperCase();
  if (/^P\d+$/.test(label)) return state.snap.parts.find((p) => (p.lbl || []).includes(label)) || null;
  return state.snap.parts
    .filter((p) => tokens.every((tok) => state.hay.get(p.id)?.[0].includes(tok)))
    .sort((a, b) => a.name.length - b.name.length)[0] || null;
}

function hintHtml() {
  const p = ser.other ? null : hint(ser.text);
  if (!ser.text.trim()) return `<p class="sm mut">${esc(t('series.qty_hint'))}</p>`;
  if (!p) return `<p class="sm mut">${esc(t('series.new_hint'))}</p>`;
  return `<div class="row wrap sm"><span class="mut">${esc(t('series.hint'))}</span>
      <span class="chip">${esc(p.name)} · ${esc(t('series.have', {id: p.id}))}</span>
      <button type="button" class="btn quiet" data-act="series-other">${esc(t('series.different'))}</button></div>`;
}

export function onSeriesInput(value) {
  ser.text = value;
  ser.other = false;
  const box = document.getElementById('series-hint');
  if (box) box.innerHTML = hintHtml();
}

function boxLine() {
  const box = ser.box != null ? state.boxById.get(ser.box) : null;
  if (!box) {
    return `<section class="card row wrap" style="gap:12px"><span class="lbl grow">${esc(t('series.box_first'))}</span>
      <button class="btn pri" data-act="series-pick">${icon('box')}${esc(t('series.pick_box'))}</button></section>`;
  }
  const deepest = box.code.split('/').length >= 3;
  return `<section class="card row wrap" style="gap:12px"><span class="lbl">${esc(t('series.all_into'))}</span>
      <span class="chip bx">${esc(box.code)}</span>
      <span class="sm mut grow">${esc(box.name)}${ser.perSlot && !deepest ? ` · ${esc(t('series.slots_in_order'))}` : ''}</span>
      ${deepest ? '' : `<label class="row sm"><input type="checkbox" data-act="series-perslot"${ser.perSlot ? ' checked' : ''}>${esc(t('series.per_slot'))}</label>`}
      <button class="btn" data-act="series-pick">${esc(t('series.change_box'))}</button></section>`;
}

function rowHtml(r, i) {
  const code = r.code || state.boxById.get(r.box)?.code || '';
  const what = r.undone ? t('series.undone')
    : r.kind === 'stock' ? t('series.added_to', {id: r.part_id}) : t('series.to_assistant', {label: r.label});
  return `<div class="card row wrap qrow${r.undone ? ' gone' : ''}"><span class="dia${r.kind === 'stock' ? ' t' : ' amber'}"></span>
    <div class="col grow" style="gap:4px"><b>${esc(r.name)}</b>
      <div class="row wrap sm">${code ? `<span class="chip bx">${esc(code)}</span>` : `<span class="chip bx loose">${esc(t('box.loose'))}</span>`}
        <span class="mut">${esc(what)}</span></div></div>
    ${r.q.kind === 'some' ? qtyChip({k: 'some'}) : qtyChip({k: r.q.kind, n: r.q.n})}
    ${r.undone ? '' : `<button class="btn quiet icon" data-act="series-undo" data-v="${i}" aria-label="${esc(t('hist.undo'))}" title="${esc(t('hist.undo'))}">${icon('back')}</button>`}</div>`;
}

export function seriesView() {
  if (!state.snap) return `${loading()}`;
  const live = ser.rows.filter((r) => !r.undone).length;
  return `<nav class="crumb"><a href="#/add">${esc(t('nav.add_queue'))}</a> › <span>${esc(t('add.way.manual'))}</span></nav>
    <div class="row wrap" style="justify-content:space-between;gap:16px">
      <div class="col" style="gap:6px"><span class="lbl">${esc(t('series.kicker'))}</span><h1 class="h1">${esc(t('series.title'))}</h1></div>
      ${modeSwitch('series')}</div>
    ${boxLine()}
    <form class="card col" style="gap:10px" data-form="series" autocomplete="off">
      <div class="row wrap seriesrow">
        <label class="search big grow">${icon('search')}<input id="series-text" name="text" value="${esc(ser.text)}" placeholder="${esc(t('series.placeholder'))}" autocomplete="off"></label>
        <input class="inp" name="qty" id="series-qty" value="${esc(ser.qty)}" placeholder="~20" inputmode="text" aria-label="${esc(t('card.quantity'))}" style="width:140px">
        <button class="btn pri" type="submit"${ser.box == null ? ' disabled' : ''}>${icon('plus')}${esc(t('series.add'))}</button></div>
      ${sections().length > 1 ? `<label class="row wrap sm"><span class="mut">${esc(t('series.section'))}</span>
        <select class="inp" name="section" id="series-section" style="width:auto"><option value="">${esc(t('manual.category_assistant'))}</option>
          ${sections().map((s) => `<option value="${s.id}"${String(s.id) === ser.section ? ' selected' : ''}>${esc(s.name)}</option>`).join('')}</select></label>` : ''}
      <div id="series-hint">${hintHtml()}</div>
      <p class="sm mut">${esc(t('series.keys'))}</p></form>
    ${ser.rows.length ? `<span class="lbl">${esc(t('series.added', {n: live}))}</span>
      <div class="col" style="gap:8px">${ser.rows.map(rowHtml).join('')}</div>
      <div class="row wrap end"><button class="btn" data-act="series-finish">${esc(t('series.finish'))}</button></div>` : ''}`;
}

/** "One part | Series" switch, shared with the one-part form. */
export function modeSwitch(on) {
  return `<div class="seg"><a href="#/add/manual" class="${on === 'one' ? 'on' : ''}" role="button">${esc(t('series.one'))}</a>
    <a href="#/add/series" class="${on === 'series' ? 'on' : ''}" role="button">${esc(t('series.mode'))}</a></div>`;
}

async function addRow(data) {
  ser.text = String(data.get('text') || '');
  ser.qty = String(data.get('qty') || '');
  ser.section = String(data.get('section') || '');
  const q = parseQty(ser.qty);
  if (!q) { toast(t('series.bad_qty'), true); return; }
  const match = ser.other ? null : hint(ser.text);
  if (!match && !ser.text.trim()) return;
  const taken = ser.rows.filter((r) => !r.undone).map((r) => r.box).filter((b) => b != null);
  const out = await guarded(() => send('POST', '/api/hub/series/row', {
    text: ser.text.trim(), quantity: q, box: ser.box, per_slot: ser.perSlot, taken, part_id: match?.id ?? null,
    section: ser.section === '' ? null : Number(ser.section),
  }));
  if (!out) return;
  if (out.boxes) replaceBoxes(out.boxes);
  if (out.card) replaceRow(out.card.row);
  ser.rows.unshift({...out, name: match ? match.name : ser.text.trim(), q, code: state.boxById.get(out.box)?.code || ''});
  ser.text = '';
  ser.qty = '';
  ser.other = false;
  setTimeout(() => document.getElementById('series-text')?.focus(), 0);
}

export const forms = {series: async (data) => addRow(data)};

export function makeActions() {
  pickers.series = async (id) => { ser.box = id; state.sheet = null; };
  const keep = () => {
    ser.text = document.getElementById('series-text')?.value ?? ser.text;
    ser.qty = document.getElementById('series-qty')?.value ?? ser.qty;
    ser.section = document.getElementById('series-section')?.value ?? ser.section;
  };
  return {
    'series-pick': () => { keep(); openBoxPicker({purpose: 'series'}); },
    'series-perslot': (v, el) => { keep(); ser.perSlot = el.checked; },
    'series-other': () => { keep(); ser.other = true; },
    'series-undo': async (v) => {
      const r = ser.rows[Number(v)];
      if (!r) return;
      if (r.kind === 'review') {
        const gone = await guarded(() => send('DELETE', `/api/intake/${r.item_id}`));
        if (!gone) return;
      }
      if (r.kind === 'stock' || r.created_box) {
        const out = await guarded(() => send('POST', `/api/history/${r.batch}/undo`));
        if (!out) return;
      }
      r.undone = true;
      toast(t('series.undone'));
      state.card = null;
      hooks.reload?.();
    },
    'series-finish': () => {
      ser.rows = [];
      ser.text = '';
      ser.qty = '';
      location.hash = '#/add';
      return false;
    },
  };
}
