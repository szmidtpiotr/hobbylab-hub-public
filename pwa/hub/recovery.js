/* Recovery: pieces desoldered from boards, waiting in temporary slots (step U4).
 *
 * A slot holds a piece "to check" (a queue item the assistant has not turned
 * into a part yet — approved on the Add screen) or "to put away" (a part
 * whose stock sits in the slot until it moves to its real box). Putting away
 * asks the server where the piece should go (`destinations`) and moves it.
 */

import {esc, getJson, guarded, hooks, icon, replaceBoxes, replaceRow, send, state, thumb, toast, loading} from './core.js';
import {number, t} from './i18n.js';
import {boxMini, cellsOf, isBagBox, loadPlan, openBoxPicker, pickers, rootBox} from './boxes.js';
// A cycle (boxwizard.js imports this file): fine, the function is called only on a click.
import {openWizard} from './boxwizard.js';

const rec = {
  loaded: false,
  loading: false,
  error: '',
  slots: [],
  suggestion: '',
  boxes: [], // [{box, slots}] from the settings
  counts: {}, // on_board (null = camera not here), check, place, placed
  current: null, // lot_id being put away
  dest: null, // destinations of the current lot
  choice: null, // index into dest.options, or 'other'
  otherBox: null,
  sel: new Set(), // ticked pieces to put away (lot ids)
  selCheck: new Set(), // ticked pieces to check (queue item ids)
  asking: null, // {done, total, stop} while the assistant is asked about boxes again
};

export async function loadRecovery() {
  if (rec.loading) return;
  rec.loading = true;
  try {
    const [slots, boxes] = await Promise.all([
      getJson('/api/recovery/slots'),
      getJson('/api/settings/recovery-boxes'),
    ]);
    rec.slots = slots.slots || [];
    rec.suggestion = slots.suggestion || '';
    rec.counts = slots.counts || {};
    rec.boxes = boxes.boxes || [];
    rec.error = '';
    const toPlace = rec.slots.filter((s) => s.stage === 'place');
    if (!toPlace.some((s) => s.lot_id === rec.current)) await choose(toPlace[0]?.lot_id ?? null);
  } catch (error) {
    rec.error = error.message;
  }
  rec.loaded = true;
  rec.loading = false;
  hooks.render();
}

async function choose(lotId) {
  rec.current = lotId;
  rec.dest = null;
  rec.choice = null;
  rec.otherBox = null;
  rec.cell = null; // a compartment tapped on the small box of the chosen option
  if (lotId == null) return;
  try {
    rec.dest = await getJson(`/api/recovery/lots/${lotId}/destinations`);
    rec.choice = rec.dest.options?.length ? 0 : 'other';
  } catch (error) {
    rec.dest = {error: error.message, options: []};
  }
}

/* --- view ---------------------------------------------------------------- */

function slotGrid(box) {
  const prefix = `P${box.box}-`;
  const taken = new Map(rec.slots.filter((s) => s.slot.startsWith(prefix)).map((s) => [s.slot, s]));
  const cells = [];
  for (let i = 1; i <= box.slots; i += 1) {
    const name = `${prefix}${String(i).padStart(2, '0')}`;
    const slot = taken.get(name);
    const cls = slot ? (slot.stage === 'place' ? 'place' : 'check') : (name === rec.suggestion ? 'next' : 'free');
    const title = slot ? `${name} · ${slot.name}` : name;
    const act = slot?.stage === 'place' ? `data-act="rec-pick" data-v="${slot.lot_id}"` : '';
    // A piece still to approve opens its own sheet.
    cells.push(slot?.stage === 'check' && slot.item_id
      ? `<a class="slot ${cls}" href="#/add/item/${slot.item_id}" title="${esc(title)}" aria-label="${esc(title)}">${String(i).padStart(2, '0')}</a>`
      : `<button class="slot ${cls}" ${act} title="${esc(title)}" aria-label="${esc(title)}">${String(i).padStart(2, '0')}</button>`);
  }
  return `<section class="card col" style="gap:10px">
    <div class="row" style="justify-content:space-between"><h3 class="h3">${esc(t('rec.box', {n: box.box}))}</h3>
      <span class="sm mut">${esc(t('rec.taken', {n: taken.size, all: box.slots}))}</span></div>
    <div class="slots">${cells.join('')}</div>
    <form class="row wrap" data-form="rec-box-slots" data-box="${box.box}" style="gap:8px">
      <label class="row sm" style="gap:8px">${esc(t('rec.slots_label'))}
        <input class="inp num small" name="slots" type="number" min="1" max="99" value="${box.slots}"></label>
      <button class="btn" type="submit">${esc(t('card.save'))}</button>
    </form>
    ${isLast(box) && !taken.size && rec.boxes.length > 1 ? `<div class="row end apart"><button class="btn quiet" type="button" data-act="rec-remove-box">${icon('trash')}${esc(t('rec.remove_box'))}</button></div>` : ''}</section>`;
}

const isLast = (box) => rec.boxes[rec.boxes.length - 1]?.box === box.box;

/** Highest slot number in use in this box — fewer slots than that would hide pieces. */
function highestTaken(boxNo) {
  const prefix = `P${boxNo}-`;
  return Math.max(0, ...rec.slots.filter((s) => s.slot.startsWith(prefix)).map((s) => Number(s.slot.slice(prefix.length)) || 0));
}

async function saveBoxes(boxes, done) {
  const out = await guarded(() => send('PUT', '/api/settings/recovery-boxes', {boxes}), done);
  if (out) { rec.boxes = out.boxes; await loadRecovery(); }
  return out;
}

export const forms = {
  'rec-box-slots': async (data, sheet, event) => {
    const boxNo = Number(event.target.dataset.box);
    const slots = Number(data.get('slots'));
    if (!(slots >= 1 && slots <= 99)) return;
    const used = highestTaken(boxNo);
    if (slots < used) { toast(t('rec.slots_too_few', {n: used}), true); return; }
    await saveBoxes(rec.boxes.map((b) => (b.box === boxNo ? {...b, slots} : b)), t('card.saved'));
  },
  'rec-add-box': async (data) => {
    const slots = Number(data.get('slots'));
    if (!(slots >= 1 && slots <= 99)) return;
    const last = rec.boxes[rec.boxes.length - 1];
    if (await saveBoxes([...rec.boxes, {box: (last?.box || 0) + 1, slots}], t('rec.box_added'))) state.sheet = null;
  },
};

export const sheets = {
  'rec-add-box': () => {
    const last = rec.boxes[rec.boxes.length - 1];
    return `<h2 class="h2">${esc(t('rec.add_box'))}</h2>
      <p class="mut">${esc(t('rec.add_box_hint', {n: (last?.box || 0) + 1}))}</p>
      <form class="col form" data-form="rec-add-box">
        <label class="fld"><span>${esc(t('rec.slots_label'))}</span><input class="inp num" name="slots" type="number" min="1" max="99" value="${last?.slots || 24}"></label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('rec.add_box'))}</button></div></form>`;
  },
};

/** The assistant's sorting plan for a piece, as a chip. */
function planChip(slot) {
  const plan = slot.plan;
  if (!plan) return '';
  const box = plan.box_id != null ? state.boxById.get(plan.box_id) : null;
  const text = box ? t('rec.plan_chip', {code: box.path || box.name || box.code}) : plan.new_name ? t('rec.plan_new_chip', {name: plan.new_name}) : '';
  return text ? `<span class="chip ai" title="${esc(plan.why || '')}">${icon('spark')}${esc(text)}</span>` : '';
}

const tick = (act, id, on) => `<label class="tick"><input type="checkbox" data-act="${act}" data-v="${id}"${on ? ' checked' : ''} aria-label="${esc(t('sort.select'))}"></label>`;

/** Bulk bar over the pieces to put away: by the assistant's plan, or all into one box. */
function placeBulk(toPlace) {
  if (toPlace.length < 2) return '';
  for (const id of [...rec.sel]) if (!toPlace.some((s) => s.lot_id === id)) rec.sel.delete(id);
  const n = rec.sel.size;
  const planned = toPlace.filter((s) => rec.sel.has(s.lot_id) && s.plan).length;
  return `<div class="sortbar bulk">
      ${n ? `<b>${esc(t('sort.selected', {n}))}</b>
        <button class="btn pri" data-act="rec-many-plan"${planned ? '' : ' disabled'}>${icon('spark')}${esc(t('rec.many_plan', {n: planned}))}</button>
        <button class="btn" data-act="rec-many-box">${icon('box')}${esc(t('rec.many_box'))}</button>
        <button class="btn ghost" data-act="rec-sel-none">${esc(t('sort.select_none'))}</button>`
      : `<span class="grow sm mut">${esc(t('rec.bulk_hint'))}</span>`}
      <span class="grow"></span>
      ${askManyButton(n ? toPlace.filter((s) => rec.sel.has(s.lot_id)) : toPlace, n)}
      <button class="btn quiet" data-act="rec-sel-all" data-v="${toPlace.map((s) => s.lot_id).join(',')}">${esc(t('sort.select_all', {n: toPlace.length}))}</button></div>`;
}

/** Bulk bar over the pieces to check: ask the assistant to recognise several. */
function checkBulk(toCheck) {
  for (const id of [...rec.selCheck]) if (!toCheck.some((s) => s.item_id === id)) rec.selCheck.delete(id);
  const n = rec.selCheck.size;
  return `<div class="sortbar bulk">
      ${n ? `<b>${esc(t('sort.selected', {n}))}</b>
        <button class="btn" data-act="rec-check-recognize">${icon('spark')}${esc(t('rec.check_recognize', {n}))}</button>
        <button class="btn ghost" data-act="rec-check-sel-none">${esc(t('sort.select_none'))}</button>`
      : `<span class="grow sm mut">${esc(t('rec.check_bulk_hint'))}</span>`}
      <span class="grow"></span>
      <button class="btn quiet" data-act="rec-check-sel-all" data-v="${toCheck.map((s) => s.item_id).join(',')}">${esc(t('sort.select_all', {n: toCheck.length}))}</button></div>`;
}

/** "Ask the assistant about the boxes again": the ticked pieces, or all of them. */
function askManyButton(slots, ticked) {
  if (rec.asking) {
    return `<button class="btn on" data-act="rec-ask-stop">${icon('close')}${esc(t('rec.ask_running', {done: rec.asking.done, total: rec.asking.total}))}</button>`;
  }
  const parts = [...new Set(slots.map((s) => s.part_id))];
  return `<button class="btn" data-act="rec-ask-many" data-v="${parts.join(',')}">${icon('spark')}${esc(t(ticked ? 'rec.ask_sel' : 'rec.ask_all', {n: parts.length}))}</button>`;
}

/** One question to the assistant (API): which box for this part. Saved as its plan. */
async function askBox(partId) {
  return guarded(() => send('POST', `/api/hub/parts/${partId}/suggest-box`));
}

/** The new plan on the screen: chips in the list, the current piece's options. */
async function afterAsk() {
  await loadPlan(true);
  const current = rec.current;
  await loadRecovery();
  if (current != null && rec.current === current) { await choose(current); hooks.render(); }
}

async function placeMany(body) {
  const ids = [...rec.sel];
  if (!ids.length) return;
  const out = await guarded(() => send('POST', '/api/recovery/place-many', {lots: ids, ...body}));
  if (!out) return;
  const skipped = out.skipped || [];
  toast(skipped.length
    ? t('rec.many_some', {n: out.done.length, m: skipped.length, why: skipped[0].why})
    : t('rec.many_done', {n: out.done.length}), Boolean(skipped.length && !out.done.length));
  for (const d of out.done) rec.sel.delete(d.lot_id);
  rec.current = null;
  await hooks.reload?.();
  await loadRecovery();
}


function currentCard() {
  const slot = rec.slots.find((s) => s.lot_id === rec.current);
  if (!slot) return '';
  const dest = rec.dest;
  isBagBox(null); // loads the box legend early: "Put away" needs it to know bag boxes
  const row = state.byId.get(slot.part_id);
  const other = rec.otherBox != null ? state.boxById.get(rec.otherBox) : null;
  // A compartment tapped on the small box wins, whichever option it belongs to.
  const target = rec.cell != null ? (state.boxById.get(rec.cell)?.code || '') : rec.choice === 'other'
    ? (other ? other.code : '')
    : (() => {
      const o = dest?.options?.[rec.choice];
      if (!o) return '';
      if (o.slot) return o.slot.code;
      return o.box_id != null ? (state.boxById.get(o.box_id)?.code || o.path) : o.new_name;
    })();
  // The same card as a proposal on the Add screen (Piotr, 2026-11-22): photo
  // on the left, what it is, and on the right the place — the box in small,
  // its name large, whose word it is — with the buttons under it.
  const chosen = rec.choice === 'other' ? (other ? {box_id: other.id, picked: true} : null) : dest?.options?.[rec.choice];
  const category = state.snap.categories?.find((c) => c.id === (row?.cat ?? slot.category))?.name || '';
  const alts = (dest?.options || []).map((o, i) => {
    if (i === rec.choice) return '';
    const box = o.box_id != null ? state.boxById.get(o.box_id) : null;
    const name = box ? (box.path || box.name || box.code) : o.new_name ? t('rec.new_box', {name: o.new_name}) : o.path;
    return `<button class="btn quiet${o.full ? ' mut' : ''}" data-act="rec-choice" data-v="${i}" title="${esc(o.why || '')}">${icon(o.agent ? 'spark' : o.kind === 'new' ? 'plus' : 'box')}${esc(o.slot ? `${name} · ${o.slot.slot}` : name)}</button>`;
  }).join('');
  return `<article class="prop card current" data-k="rec-current">
    <button type="button" class="prop-photo" data-act="part-peek" data-v="${slot.part_id}" title="${esc(slot.name)}">${row?.thumb ? `<img src="${esc(row.thumb)}" alt="" loading="lazy">` : `<span class="nophoto">${icon('camera')}</span>`}</button>
    <div class="col grow" style="gap:8px;min-width:0">
      <div class="row wrap">
        ${rec.slots.filter((s) => s.stage === 'place').length > 1 ? tick('rec-sel', slot.lot_id, rec.sel.has(slot.lot_id)) : ''}
        <span class="chip bx" data-tip="${esc(t('tip.rec_slot', {code: slot.slot}))}">${esc(slot.slot)}</span>
        ${slot.label ? `<span class="chip pt">${esc(slot.label)}</span>` : ''}
        ${row?.chk ? `<span class="chip ck">${esc(t('chip.check'))}</span>` : ''}
        <button class="linkish sm" data-act="part-peek" data-v="${slot.part_id}">#${slot.part_id}</button>
      </div>
      <h3 class="h3">${esc(slot.name)}</h3>
      <div class="row wrap">${slot.unknown ? '' : `<span class="chip q-x">${esc(number(slot.amount))}</span>`}
        ${category ? `<span class="chip q-h">${esc(t('add.category', {name: category}))}</span>` : ''}</div>
      ${row?.s ? `<p class="sm mut clamp">${esc(row.s)}</p>` : ''}
      ${dest?.error ? `<p class="vt sm">${esc(dest.error)}</p>` : ''}
      ${dest ? chosenPlace(chosen) : loading(1)}
      ${dest && alts ? `<div class="row wrap sm recalts"><span class="mut">${esc(t('rec.alts'))}</span>${alts}</div>` : ''}
      <div class="row wrap"><span class="actbar">
        <button class="btn pri" data-act="rec-place" ${target ? '' : 'disabled'}>${icon('check')}${esc(target ? t('rec.place_to', {code: target}) : t('rec.choose'))}</button>
        <button class="btn" data-act="rec-ask-one" data-v="${slot.part_id}"${rec.asking ? ' disabled' : ''}>${icon('spark')}${esc(t('card.sug_again'))}</button>
        <button class="btn quiet" data-act="rec-skip">${esc(t('rec.skip'))}</button>
      </span></div>
    </div></article>`;
}

/** Four steps of a piece (on the board, check, put away, done); `n` = this tile's step. */
const stage = (n) => `<span class="stage">${[1, 2, 3, 4].map((i) => `<i class="${i < n ? 'd' : i === n ? 'c' : ''}"></i>`).join('')}</span>`;

export function recoveryView() {
  if (!rec.loaded) {
    loadRecovery();
    return `${loading()}`;
  }
  const toPlace = rec.slots.filter((s) => s.stage === 'place');
  const toCheck = rec.slots.filter((s) => s.stage === 'check');
  const capacity = rec.boxes.reduce((sum, b) => sum + b.slots, 0);
  const free = Math.max(0, capacity - rec.slots.filter((s) => /^P\d+-\d+$/.test(s.slot)).length);
  const others = toPlace.filter((s) => s.lot_id !== rec.current);
  return `<div class="row wrap" style="justify-content:space-between;gap:16px">
      <div class="col" style="gap:6px"><span class="lbl">${esc(t('rec.kicker'))}</span>
        <h1 class="h1">${esc(t('rec.title', {n: toPlace.length}))}</h1></div>
      <div class="row wrap">${toPlace.length ? `<button class="btn nophone" data-act="rec-skip">${icon('next')}${esc(t('rec.next_one'))}</button>` : ''}
        <a class="btn" href="#/module/camera/recovery">${icon('camera')}${esc(t('rec.new_board'))}</a></div></div>
    ${rec.error ? `<div class="empty">${esc(t('state.error', {msg: rec.error}))}</div>` : ''}
    <div class="tiles four">
      <a class="tile" href="#/module/camera/recovery"><span class="lbl">${esc(t('rec.tile.board'))}</span><b class="big">${rec.counts.on_board == null ? '—' : number(rec.counts.on_board)}</b>
        <span class="sm mut">${esc(t(rec.counts.on_board == null ? 'rec.tile.board_off' : 'rec.tile.board_hint'))}</span>${stage(1)}</a>
      <a class="tile" href="#/add"><span class="lbl">${esc(t('rec.tile.check'))}</span><b class="big">${number(toCheck.length)}</b><span class="sm mut">${esc(t('rec.tile.check_hint'))}</span>${stage(2)}</a>
      <div class="tile on"><span class="lbl">${esc(t('rec.tile.place'))}</span><b class="big">${number(toPlace.length)}</b><span class="sm mut">${esc(t('rec.tile.place_hint'))}</span>${stage(3)}</div>
      <div class="tile"><span class="lbl">${esc(t('rec.tile.placed'))}</span><b class="big">${number(rec.counts.placed ?? 0)}</b><span class="sm mut">${esc(t('rec.tile.placed_hint'))}</span>${stage(4)}</div>
    </div>
    <p class="sm mut">${esc(t('rec.tile.free'))}: ${number(free)} · ${esc(rec.suggestion ? t('rec.first_free', {slot: rec.suggestion}) : t('rec.full'))}</p>
    <div class="rec">
      <div class="col" style="gap:10px">
        ${placeBulk(toPlace)}
        ${toPlace.length ? currentCard() : `<div class="empty">${esc(t('rec.nothing_to_place'))}</div>`}
        ${others.map((s) => {
          const row = state.byId.get(s.part_id);
          return `<div class="qrow card">${tick('rec-sel', s.lot_id, rec.sel.has(s.lot_id))}<button class="qopen row grow" data-act="part-peek" data-v="${s.part_id}" style="gap:12px">${thumb(row?.thumb)}<div class="col grow" style="gap:4px"><b>${esc(s.name)}</b>
            <div class="row wrap"><span class="chip bx">${esc(s.slot)}</span>${s.unknown ? '' : `<span class="chip q-x">${esc(number(s.amount))}</span>`}${s.label ? `<span class="chip pt">${esc(s.label)}</span>` : ''}${planChip(s)}</div></div></button>
            <button class="btn" data-act="rec-pick" data-v="${s.lot_id}">${esc(t('rec.place'))}</button></div>`;
        }).join('')}
        ${toCheck.length ? `<h2 class="h2" style="margin-top:12px">${esc(t('rec.to_check', {n: toCheck.length}))}</h2>
          <p class="sm mut">${esc(t('rec.to_check_hint'))}</p>
          ${toCheck.length > 1 ? checkBulk(toCheck) : ''}
          <div class="card col" style="gap:4px;padding:8px">${toCheck.slice(0, rec.allCheck ? undefined : 12).map((s) => `<div class="qrow">${toCheck.length > 1 ? tick('rec-check-sel', s.item_id, rec.selCheck.has(s.item_id)) : ''}<a class="row grow qopen" style="gap:12px" href="#/add/item/${s.item_id}">${thumb(s.photo_url ? `${s.photo_url}&w=160` : '')}
            <div class="col grow" style="gap:4px"><b>${esc(s.name || t('rec.unnamed'))}</b><div class="row wrap"><span class="chip bx">${esc(s.slot)}</span>
              ${s.source?.photo ? `<span class="sm mut">${esc(t('rec.from_photo', {photo: s.source.photo, k: s.source.k}))}</span>` : ''}</div></div></a></div>`).join('')}
            ${toCheck.length > 12 && !rec.allCheck ? `<button class="btn quiet" data-act="rec-all-check">${esc(t('find.more', {n: number(toCheck.length - 12)}))}</button>` : ''}</div>
          <a class="btn" href="#/add">${esc(t('rec.go_add'))}</a>` : ''}
      </div>
      <aside class="col" style="gap:12px">${rec.boxes.map(slotGrid).join('')}
        <div class="row wrap legend sm mut"><span class="slot place"></span>${esc(t('rec.legend.place'))}<span class="slot check"></span>${esc(t('rec.legend.check'))}<span class="slot next"></span>${esc(t('rec.legend.next'))}</div>
        <button class="btn ghost" data-act="rec-add-box">${icon('plus')}${esc(t('rec.add_box'))}</button></aside>
    </div>`;
}

/** The chosen destination as on the Add screen (Piotr, 2026-11-22: the two
 must work the same): the box in small with its compartments, its name large,
 and whose word it is — the inventory's ("you have it") or the assistant's. */
function chosenPlace(o) {
  const otherBtn = `<button class="btn quiet" data-act="rec-other">${icon('box')}${esc(t('add.box.other'))}</button>`;
  if (!o) return `<div class="pboxhint sug"><div class="pboxsug"><div class="row wrap">${otherBtn}</div></div></div>`;
  const badge = o.known ? `<span class="src tst">${esc(t('add.box.known_badge'))}</span>`
    : o.agent ? `<span class="src ai">${esc(t('add.box.assistant_badge'))}</span>` : '';
  if (o.box_id == null) {
    return `<div class="pboxhint sug"><div class="pboxsug">
      <b class="pboxname">${esc(o.new_name || '')} ${esc(t('add.box.new'))}</b>
      <span class="sm">${badge} ${esc(o.why || '')}</span><div class="row wrap">${otherBtn}</div></div></div>`;
  }
  const at = state.boxById.get(o.box_id);
  const home = rootBox(at);
  if (!home) return '';
  const cell = rec.cell != null ? state.boxById.get(rec.cell)
    : o.slot ? state.boxById.get(o.slot.id) : (at !== home ? at : null);
  const why = rec.cell != null ? '' : o.slot ? (o.slot.free ? t('add.box.slot_free') : t('add.box.same_here', {part: o.slot.part})) : (o.why || '');
  return `<div class="pboxhint sug">${isBagBox(home) ? '' : boxMini(home, cell?.code, 'rec-cell')}<div class="pboxsug">
      <b class="pboxname">${esc(home.name)}${cell ? ` · ${esc(t('add.box.slot', {slot: cell.name}))}` : ''}</b>
      <span class="sm">${badge} ${esc(why)}${o.full && rec.cell == null ? ` <b class="warn-t">${esc(t('add.box.full'))}</b>` : ''}</span>
      <div class="row wrap">${otherBtn}</div>
    </div></div>`;
}

/* --- actions ------------------------------------------------------------- */

/** The current piece goes from its slot to the box (or compartment) in `body`. */
async function placeCurrent(body) {
  const slot = rec.slots.find((s) => s.lot_id === rec.current);
  const out = await guarded(() => send('POST', `/api/recovery/lots/${rec.current}/place`, body),
    t('rec.placed', {name: slot?.name || ''}));
  if (!out) return;
  if (body.new_name) {
    const snap = await getJson('/api/warsztat/snapshot').catch(() => null);
    if (snap) replaceBoxes(snap.boxes);
  }
  const card = await getJson(`/api/warsztat/parts/${slot.part_id}`).catch(() => null);
  if (card) replaceRow(card.row);
  rec.current = null;
  await loadRecovery();
}

/** Into box `id`: one with compartments asks which one first. */
async function askCell(id) {
  const box = state.boxById.get(id);
  if (box && !isBagBox(box) && cellsOf(box).length) {
    state.sheet = {kind: 'cell-pick', box: id, prev: {kind: 'box-pick', purpose: 'rec-place'}};
    return;
  }
  state.sheet = null;
  await placeCurrent({box_id: id});
}

export function makeActions() {
  return {
    'rec-pick': async (v) => { await choose(Number(v)); window.scrollTo(0, 0); },
    'rec-choice': (v) => { rec.choice = Number(v); rec.cell = null; },
    // A compartment tapped on the small box: "Put away" goes there.
    'rec-cell': (v, el) => { rec.cell = Number(el.dataset.cell); },
    'rec-all-check': () => { rec.allCheck = true; },
    'rec-other': () => { rec.choice = 'other'; openBoxPicker({purpose: 'recovery'}); },
    'rec-skip': async () => {
      const toPlace = rec.slots.filter((s) => s.stage === 'place');
      const at = toPlace.findIndex((s) => s.lot_id === rec.current);
      const next = toPlace[(at + 1) % toPlace.length];
      await choose(next?.lot_id ?? null);
    },
    'rec-place': async () => {
      let body;
      if (rec.cell != null) { await placeCurrent({box_id: rec.cell}); return; }
      if (rec.choice === 'other') body = {box_id: rec.otherBox};
      else {
        const o = rec.dest?.options?.[rec.choice];
        if (!o) return;
        // The compartment named on the option: straight there, no second question.
        if (o.slot) { await placeCurrent({box_id: o.slot.id}); return; }
        body = o.box_id != null ? {box_id: o.box_id} : {new_name: o.new_name};
      }
      if (body.box_id == null && !body.new_name) return;
      // A suggested box with compartments: which one, as everywhere else
      // (owner, 2026-11-21). "Another box" has asked already in the picker.
      // Registered here, not at load: see 'rec-many-box' below.
      pickers['rec-place'] = async (id) => { state.sheet = null; await placeCurrent({box_id: id}); };
      if (body.new_name) {
        // A new box goes through the creator (size, compartments, code), as
        // "New box" does elsewhere; then the same question about the compartment.
        openWizard({name: body.new_name, then: {done: async (id) => { await askCell(id); hooks.render(); }}});
        return;
      }
      if (rec.choice === 'other') await placeCurrent(body);
      else await askCell(body.box_id);
    },
    'rec-ask-one': async (v) => {
      const out = await askBox(Number(v));
      if (!out) return;
      toast(t('card.sug_answer', {box: out.box || out.new_box || '—', why: out.reason || ''}));
      await afterAsk();
    },
    // One by one, so a failure (no key, API down) stops after the first piece.
    'rec-ask-many': async (v) => {
      const ids = String(v).split(',').filter(Boolean).map(Number);
      if (!ids.length || rec.asking) return;
      const run = {done: 0, total: ids.length, stop: false};
      rec.asking = run;
      hooks.render();
      for (const id of ids) {
        if (run.stop || !await askBox(id)) break;
        run.done += 1;
        hooks.render();
      }
      rec.asking = null;
      if (run.done) toast(t('rec.ask_done', {done: run.done, total: run.total}), run.done < run.total);
      await afterAsk();
    },
    'rec-ask-stop': () => { if (rec.asking) rec.asking.stop = true; },
    'rec-sel': (v) => { const id = Number(v); if (rec.sel.has(id)) rec.sel.delete(id); else rec.sel.add(id); },
    'rec-sel-all': (v) => { for (const id of String(v).split(',').filter(Boolean)) rec.sel.add(Number(id)); },
    'rec-sel-none': () => { rec.sel.clear(); },
    'rec-many-plan': async () => { await placeMany({by_plan: true}); },
    'rec-many-box': () => {
      // Registered here, not at load: boxes.js → boxwizard.js → recovery.js
      // is a cycle, and `pickers` does not exist yet while this module loads.
      pickers['rec-many'] = async (id) => { state.sheet = null; await placeMany({box_id: id}); };
      openBoxPicker({purpose: 'rec-many'});
    },
    'rec-check-sel': (v) => { const id = Number(v); if (rec.selCheck.has(id)) rec.selCheck.delete(id); else rec.selCheck.add(id); },
    'rec-check-sel-all': (v) => { for (const id of String(v).split(',').filter(Boolean)) rec.selCheck.add(Number(id)); },
    'rec-check-sel-none': () => { rec.selCheck.clear(); },
    'rec-check-recognize': async () => {
      let n = 0;
      for (const id of [...rec.selCheck]) {
        const out = await guarded(() => send('POST', `/api/intake/${id}/recognize?wanted=true`));
        if (!out) break;
        n += 1;
        rec.selCheck.delete(id);
      }
      if (n) toast(t('rec.check_asked', {n}));
    },
    'rec-add-box': () => { state.sheet = {kind: 'rec-add-box'}; },
    'rec-remove-box': async () => { await saveBoxes(rec.boxes.slice(0, -1), t('card.saved')); },
  };
}

/** The box picker answers here when it was opened for a recovery piece. */
export function recoveryBoxChosen(id) {
  rec.otherBox = id;
  rec.choice = 'other';
  rec.cell = null;
  state.sheet = null;
}
