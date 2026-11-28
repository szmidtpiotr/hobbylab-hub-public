/* Recovery: pieces desoldered from boards, waiting in temporary slots (step U4).
 *
 * A slot holds a piece "to check" (a queue item the assistant has not turned
 * into a part yet — approved on the Add screen) or "to put away" (a part
 * whose stock sits in the slot until it moves to its real box). Putting away
 * asks the server where the piece should go (`destinations`) and moves it.
 */

import {esc, getJson, guarded, hooks, icon, partLink, peekBtn, replaceRow, selectAll, send, state, thumb, tickBox, toast, undoToast, loading} from './core.js';
import {number, t} from './i18n.js';
import {ensureLegend, isBagBox, isCell, loadPlan, suggestBox} from './boxes.js';
import {openChooser} from './choose.js';
import {animateNext} from './fx.js';
import {blockedOf, canWalk, destinationSuggest, hasCells, openPlace, otherPlace, placeFirst, placeSummary, walkRow} from './choose-place.js';
import {openWizard} from './boxwizard.js';
import {menuTrigger, MENUS} from './menu.js';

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
  pick: null, // the place chosen on the page (a hint until "Put away"): {box, cell, code}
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
  slideCard();
  hooks.render();
}

/** After a piece was put away the next one comes in: the card slides (set by the action, spent by the
 * redraw that shows the new card, so a poll never slides). */
let slide = 0;
function slideCard() {
  if (!slide) return;
  animateNext('slide', {key: 'rec-current', dir: slide});
  slide = 0;
}

async function choose(lotId) {
  rec.current = lotId;
  rec.dest = null;
  rec.pick = null;
  if (lotId == null) return;
  try {
    rec.dest = await getJson(`/api/recovery/lots/${lotId}/destinations`);
  } catch (error) {
    rec.dest = {error: error.message, options: []};
  }
}

/* --- view ---------------------------------------------------------------- */

function recSlotGrid(box) {
  const prefix = `P${box.box}-`;
  const taken = new Map(rec.slots.filter((s) => s.slot.startsWith(prefix)).map((s) => [s.slot, s]));
  const cells = [];
  for (let i = 1; i <= box.slots; i += 1) {
    const name = `${prefix}${String(i).padStart(2, '0')}`;
    const slot = taken.get(name);
    const cls = slot ? (slot.stage === 'place' ? 'place' : 'check') : (name === rec.suggestion ? 'next' : 'free');
    const title = slot ? `${name} · ${slot.name}` : name;
    const act = slot?.stage === 'place' ? `data-act="rec-pick" data-v="${slot.lot_id}"` : '';
    // A piece still to approve opens its own sheet; a place to put away picks the piece;
    // an empty cell (and the next free one) does nothing, so it is no button.
    cells.push(slot?.stage === 'check' && slot.item_id
      ? `<a class="slot ${cls}" href="#/add/item/${slot.item_id}" title="${esc(title)}" aria-label="${esc(title)}">${String(i).padStart(2, '0')}</a>`
      : slot
        ? `<button class="slot ${cls}" ${act} title="${esc(title)}" aria-label="${esc(title)}">${String(i).padStart(2, '0')}</button>`
        : `<span class="slot ${cls}" title="${esc(title)}">${String(i).padStart(2, '0')}</span>`);
  }
  const removable = isLast(box) && !taken.size && rec.boxes.length > 1;
  return `<section class="card col" style="gap:10px">
    <div class="row" style="justify-content:space-between"><h3 class="h3">${esc(t('rec.box', {n: box.box}))}</h3>
      <span class="sm mut grow" style="text-align:right">${esc(t('rec.taken', {n: taken.size, all: box.slots}))}</span>
      ${removable ? `<button class="btn icon danger" type="button" data-act="rec-remove-box" aria-label="${esc(t('rec.remove_box'))}" data-tip="${esc(t('rec.remove_box'))}">${icon('trash')}</button>` : ''}</div>
    <div class="slots">${cells.join('')}</div>
    <form class="row wrap" data-form="rec-box-slots" data-box="${box.box}" style="gap:8px">
      <label class="row sm" style="gap:8px">${esc(t('rec.slots_label'))}
        <input class="inp num small" name="slots" type="number" min="1" max="99" value="${box.slots}"></label>
      <button class="btn" type="submit">${esc(t('card.save'))}</button>
    </form>
  </section>`;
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
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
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


/** Bulk bar over the pieces to put away: one select-all box, then (with ticks) put away by the
 * assistant's plan or all into one box, and always "Suggest boxes" for the ticked pieces or all of them. */
function placeBulk(toPlace) {
  if (toPlace.length < 2) return '';
  for (const id of [...rec.sel]) if (!toPlace.some((s) => s.lot_id === id)) rec.sel.delete(id);
  const n = rec.sel.size;
  const planned = toPlace.filter((s) => rec.sel.has(s.lot_id) && s.plan).length;
  return `<div class="sortbar bulk">
      ${selectAll({ids: toPlace.map((s) => s.lot_id), selected: [...rec.sel], actAll: 'rec-sel-all', actNone: 'rec-sel-none'})}
      ${n ? `<button class="btn" data-act="rec-many-plan"${planned ? '' : ' disabled'}>${esc(t('rec.many_plan', {n: planned}))}</button>
        <button class="btn" data-act="rec-many-box">${esc(t('rec.many_box'))}</button>`
      : `<span class="grow sm mut">${esc(t('rec.bulk_hint'))}</span>`}
      ${askManyButton(n ? toPlace.filter((s) => rec.sel.has(s.lot_id)) : toPlace, n)}</div>`;
}

/** Bulk bar over the pieces to check: ask the assistant to recognise several. */
function checkBulk(toCheck) {
  for (const id of [...rec.selCheck]) if (!toCheck.some((s) => s.item_id === id)) rec.selCheck.delete(id);
  const n = rec.selCheck.size;
  return `<div class="sortbar bulk">
      ${selectAll({ids: toCheck.map((s) => s.item_id), selected: [...rec.selCheck], actAll: 'rec-check-sel-all', actNone: 'rec-check-sel-none'})}
      ${n ? `<button class="btn" data-act="rec-check-recognize">${icon('spark')}${esc(t('rec.check_recognize', {n}))}</button>`
      : `<span class="grow sm mut">${esc(t('rec.check_bulk_hint'))}</span>`}</div>`;
}

/** "Suggest boxes": the ticked pieces, or all of them (one wording for both). While it runs
 * the same place holds "Stop (3 of 40)". */
function askManyButton(slots, ticked) {
  if (rec.asking) {
    return `<button class="btn" data-act="rec-ask-stop">${icon('close')}${esc(t('rec.ask_running', {done: rec.asking.done, total: rec.asking.total}))}</button>`;
  }
  const parts = [...new Set(slots.map((s) => s.part_id))];
  return `<button class="btn" data-act="rec-ask-many" data-v="${parts.join(',')}">${icon('spark')}${esc(t(ticked ? 'rec.ask_sel' : 'rec.ask_all', {n: parts.length}))}</button>`;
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
  if (!out) return null;
  const skipped = out.skipped || [];
  const msg = skipped.length
    ? t('rec.many_some', {n: out.done.length, m: skipped.length, why: skipped[0].why})
    : t('rec.many_done', {n: out.done.length});
  // One history operation for the whole lot: "Undo" puts every piece back in its slot.
  if (out.done.length) undoToast(msg, out); else toast(msg, Boolean(skipped.length));
  for (const d of out.done) rec.sel.delete(d.lot_id);
  rec.current = null;
  await hooks.reload?.();
  slide = 1;
  await loadRecovery();
  slide = 0;
  return out;
}


/** The current piece's place, as the shared place card and its window (the same card as
 * on the Add screen, Piotr 2026-11-22): the server's destinations are the proposed rows —
 * where the part lies first, then the assistant's. A choice is a hint remembered on the
 * page; "Put away" does the write, "Undo" brings the earlier choice back. */
function placeOpts(slot) {
  const alts = rec.dest?.place_alternatives || null;
  const walked = walkRow(`rec:${slot.lot_id}`);
  return {
    mode: 'hint', title: t('pick.title_put'), note: slot.name,
    suggest: walked ? [walked] : destinationSuggest(rec.dest?.options, alts),
    blocked: blockedOf(alts),
    current: rec.pick ? {box: rec.pick.box, cell: rec.pick.cell} : null,
    onPick: (result) => {
      const before = rec.pick;
      rec.pick = result;
      return {before};
    },
    done: ({code}) => t('add.box.goes_to', {code}),
    undo: (result, out) => { rec.pick = out.before; hooks.render(); },
  };
}

/** Where "Put away" goes: the place chosen, else the first proposal (null = none). */
function target(slot) {
  const o = placeOpts(slot);
  // The assistant's box is no place (P5.7): "Put away" waits until the person picks one.
  if (o.blocked && !o.current) return {o, s: null};
  return {o, s: placeFirst(o)};
}

/** "⋯ More: place" of the card: "Another place" (P5.6) while the person has not chosen one. */
MENUS['rec-place-more'] = (v) => {
  const slot = rec.slots.find((x) => x.lot_id === Number(v));
  const o = slot && rec.dest ? placeOpts(slot) : null;
  return {title: t('menu.more_place'), items: o && canWalk(`rec:${v}`, o)
    ? [{act: 'rec-place-walk', v: String(v), label: t('choose.place.other_place'), icon: 'box'}] : []};
};

function currentCard() {
  const slot = rec.slots.find((s) => s.lot_id === rec.current);
  if (!slot) return '';
  const dest = rec.dest;
  isBagBox(null); // loads the box legend early: "Put away" needs it to know bag boxes
  const row = state.byId.get(slot.part_id);
  const {o, s} = dest ? target(slot) : {o: null, s: null};
  const code = !s ? '' : s.kind === 'new' ? s.name : state.boxById.get(s.cell ?? s.box)?.code || '';
  // The same card as a proposal on the Add screen (Piotr, 2026-11-22): photo
  // on the left, what it is, and the place card — the box in small, its name,
  // whose word it is — with "Here" and "Other…".
  const category = state.snap.categories?.find((c) => c.id === (row?.cat ?? slot.category))?.name || '';
  return `<article class="prop card current activec" data-k="rec-current">
    <button type="button" class="prop-photo" data-act="part-peek" data-v="${slot.part_id}" title="${esc(slot.name)}">${row?.thumb ? `<img src="${esc(row.thumb)}" alt="" loading="lazy">` : `<span class="nophoto">${icon('camera')}</span>`}</button>
    <div class="col grow" style="gap:8px;min-width:0">
      <div class="row wrap">
        ${rec.slots.filter((x) => x.stage === 'place').length > 1 ? tickBox('rec-sel', slot.lot_id, rec.sel.has(slot.lot_id)) : ''}
        <span class="chip bx" data-tip="${esc(t('tip.rec_slot', {code: slot.slot}))}">${esc(slot.slot)}</span>
        ${slot.label ? `<span class="chip pt">${esc(slot.label)}</span>` : ''}
        ${row?.chk ? `<span class="chip ck">${esc(t('chip.check'))}</span>` : ''}
        ${peekBtn(slot.part_id, slot.name)}
      </div>
      <h3 class="h3">${partLink(slot.part_id, slot.name)}</h3>
      <div class="row wrap">${slot.unknown ? '' : `<span class="chip q-x">${esc(number(slot.amount))}</span>`}
        ${category ? `<span class="chip q-h">${esc(t('add.category', {name: category}))}</span>` : ''}</div>
      ${row?.s ? `<p class="sm mut clamp">${esc(row.s)}</p>` : ''}
      ${dest?.error ? `<p class="vt sm">${esc(dest.error)}</p>` : ''}
      ${dest ? placeSummary(`rec:${slot.lot_id}`, {...o, more: menuTrigger('rec-place-more', slot.lot_id, {tip: t('menu.more_place'), plain: true})}) : loading(1)}
      ${o?.blocked && !s ? `<p class="sm vt" data-k="rec-pick-first">${esc(t('rec.pick_first', {why: o.blocked.why}))}</p>` : ''}
      <div class="row wrap"><span class="actbar">
        <button class="btn pri" data-act="rec-place" ${code ? '' : 'disabled'}>${esc(code ? t('rec.place_to', {code}) : t('rec.choose'))}</button>
        <button class="btn" data-act="rec-ask-one" data-v="${slot.part_id}"${rec.asking ? ' disabled' : ''}>${esc(t('chat.job.box'))}</button>
        <button class="btn" data-act="rec-skip">${esc(t('rec.next_one'))}</button>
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
      <div class="row wrap"><a class="btn" href="#/module/camera/recovery">${icon('camera')}${esc(t('rec.new_board'))}</a></div></div>
    ${rec.error ? `<div class="empty">${esc(t('state.error', {msg: rec.error}))}</div>` : ''}
    <div class="tiles four">
      <a class="tile" data-k="rec-count-board" href="#/module/camera/recovery"><span class="lbl">${esc(t('rec.tile.board'))}</span><b class="big">${rec.counts.on_board == null ? '—' : number(rec.counts.on_board)}</b>
        <span class="sm mut">${esc(t(rec.counts.on_board == null ? 'rec.tile.board_off' : 'rec.tile.board_hint'))}</span>${stage(1)}</a>
      <a class="tile" data-k="rec-count-check" href="#/add"><span class="lbl">${esc(t('rec.tile.check'))}</span><b class="big">${number(toCheck.length)}</b><span class="sm mut">${esc(t('rec.tile.check_hint'))}</span>${stage(2)}</a>
      <div class="tile on" data-k="rec-count-place"><span class="lbl">${esc(t('rec.tile.place'))}</span><b class="big">${number(toPlace.length)}</b><span class="sm mut">${esc(t('rec.tile.place_hint'))}</span>${stage(3)}</div>
      <div class="tile" data-k="rec-count-placed"><span class="lbl">${esc(t('rec.tile.placed'))}</span><b class="big">${number(rec.counts.placed ?? 0)}</b><span class="sm mut">${esc(t('rec.tile.placed_hint'))}</span>${stage(4)}</div>
    </div>
    <p class="sm mut" data-k="rec-count-free">${esc(t('rec.tile.free'))}: ${number(free)} · ${esc(rec.suggestion ? t('rec.first_free', {slot: rec.suggestion}) : t('rec.full'))}</p>
    <div class="rec">
      <div class="col" style="gap:10px">
        ${placeBulk(toPlace)}
        ${toPlace.length ? currentCard() : `<div class="empty">${esc(t('rec.nothing_to_place'))}</div>`}
        ${others.map((s) => {
          const row = state.byId.get(s.part_id);
          // The row opens the part's pop-up and its name the card (P3.4); the arrow button puts this piece away next.
          return `<div class="qrow card recrow">${tickBox('rec-sel', s.lot_id, rec.sel.has(s.lot_id))}<div class="qopen row grow" data-act="part-peek" data-v="${s.part_id}" style="gap:12px">${thumb(row?.thumb)}<div class="col grow" style="gap:4px"><b>${partLink(s.part_id, s.name)}</b>
            <div class="row wrap"><span class="chip bx">${esc(s.slot)}</span>${s.unknown ? '' : `<span class="chip q-x">${esc(number(s.amount))}</span>`}${s.label ? `<span class="chip pt">${esc(s.label)}</span>` : ''}${planChip(s)}${peekBtn(s.part_id, s.name)}</div></div></div>
            <button class="btn icon" data-act="rec-pick" data-v="${s.lot_id}" aria-label="${esc(t('rec.place'))}" data-tip="${esc(t('rec.place'))}">${icon('next')}</button></div>`;
        }).join('')}
        ${toCheck.length ? `<h2 class="h2" style="margin-top:12px">${esc(t('rec.to_check', {n: toCheck.length}))}</h2>
          <p class="sm mut">${esc(t('rec.to_check_hint'))}</p>
          ${toCheck.length > 1 ? checkBulk(toCheck) : ''}
          <div class="card col" style="gap:4px;padding:8px">${toCheck.slice(0, rec.allCheck ? undefined : 12).map((s) => `<div class="qrow">${toCheck.length > 1 ? tickBox('rec-check-sel', s.item_id, rec.selCheck.has(s.item_id)) : ''}<a class="row grow qopen" style="gap:12px" href="#/add/item/${s.item_id}">${thumb(s.photo_url ? `${s.photo_url}&w=160` : '')}
            <div class="col grow" style="gap:4px"><b>${esc(s.name || t('rec.unnamed'))}</b><div class="row wrap"><span class="chip bx">${esc(s.slot)}</span>
              ${s.source?.photo ? `<span class="sm mut">${esc(t('rec.from_photo', {photo: s.source.photo, k: s.source.k}))}</span>` : ''}</div></div></a></div>`).join('')}
            ${toCheck.length > 12 && !rec.allCheck ? `<button class="btn" data-act="rec-all-check">${esc(t('find.more', {n: number(toCheck.length - 12)}))}</button>` : ''}</div>
          <a class="linkish" href="#/add">${esc(t('rec.go_add'))}</a>` : ''}
      </div>
      <aside class="col" style="gap:12px">${rec.boxes.map(recSlotGrid).join('')}
        <div class="row wrap legend sm mut"><span class="slot place"></span>${esc(t('rec.legend.place'))}<span class="slot check"></span>${esc(t('rec.legend.check'))}<span class="slot next"></span>${esc(t('rec.legend.next'))}</div>
        <button class="btn" data-act="rec-add-box">${icon('plus')}${esc(t('rec.add_box'))}</button></aside>
    </div>`;
}

/* --- actions ------------------------------------------------------------- */

/** The current piece goes from its slot to the box (or compartment) in `body`. */
async function placeCurrent(body) {
  const slot = rec.slots.find((s) => s.lot_id === rec.current);
  const out = await guarded(() => send('POST', `/api/recovery/lots/${rec.current}/place`, body));
  if (!out) return null;
  // One history operation (also when merged into a part): "Undo" puts it back in its slot.
  undoToast(t('rec.placed', {name: slot?.name || ''}), out);
  const card = await getJson(`/api/warsztat/parts/${slot.part_id}`).catch(() => null);
  if (card) replaceRow(card.row);
  rec.current = null;
  slide = 1;
  await loadRecovery();
  slide = 0;
  return out;
}

/** Into box `id`: one with compartments asks which one first — the shared place
 * window with that box unfolded (owner, 2026-11-21); any other is put away at once. */
async function putAway(id, o) {
  await ensureLegend();
  const box = state.boxById.get(id);
  if (box && !isCell(box) && hasCells(box)) {
    await openPlace({...o, mode: 'save', sel: id, done: null, undo: null,
      onPick: async ({box: b, cell}) => placeCurrent({box_id: cell ?? b})});
    return;
  }
  await placeCurrent({box_id: id});
}

export function makeActions() {
  return {
    'rec-pick': async (v) => {
      const same = Number(v) === rec.current;
      await choose(Number(v));
      if (!same) animateNext('slide', {key: 'rec-current', dir: 1}); // the card comes in from the side (no tint on top of it: fx.js)
      window.scrollTo(0, 0);
    },
    'rec-all-check': () => { rec.allCheck = true; },
    'rec-skip': async () => {
      const toPlace = rec.slots.filter((s) => s.stage === 'place');
      const at = toPlace.findIndex((s) => s.lot_id === rec.current);
      const next = toPlace[(at + 1) % toPlace.length];
      const slot0 = rec.current;
      await choose(next?.lot_id ?? null);
      // Asked after the awaited read, right before the redraw: a second click does not wait for the slide.
      if (next && next.lot_id !== slot0) animateNext('slide', {key: 'rec-current', dir: 1});
    },
    // The card's one primary button: the place chosen (or the first proposal) gets the piece.
    'rec-place': async () => {
      const slot = rec.slots.find((x) => x.lot_id === rec.current);
      if (!slot || !rec.dest) return;
      const {o, s} = target(slot);
      if (!s) return;
      if (s.kind === 'new') {
        // A new box goes through the creator (size, compartments, code), as "Add box"
        // does everywhere; then the same question about the compartment.
        openWizard({name: s.name, then: {done: async (id) => { await putAway(id, o); hooks.render(); }}});
        return;
      }
      await putAway(s.cell ?? s.box, o);
    },
    // "Another place" (P5.6): the server's next place for this piece, as the card's hint.
    'rec-place-walk': async (v) => {
      const slot = rec.slots.find((x) => x.lot_id === Number(v));
      if (!slot || !rec.dest) return false;
      await otherPlace(`rec:${slot.lot_id}`, `/api/recovery/lots/${slot.lot_id}/place-alternatives`, placeOpts(slot));
      return false;
    },
    'rec-ask-one': async (v) => {
      const out = await suggestBox(Number(v));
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
        if (run.stop || !await suggestBox(id)) break;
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
      openChooser('place', {
        title: t('pick.title_put'), note: t('rec.many_box'),
        onPick: async ({box, cell}) => placeMany({box_id: cell ?? box}),
      });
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
