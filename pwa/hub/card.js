/* Part card: reading (step U1) and editing (step U2).
 *
 * Every write goes to the same endpoints Warsztat uses and gets the fresh
 * card back, list row included — the list swaps that one row instead of
 * loading the whole inventory again.
 */

import {
  boxChip, boxTip, dropRow, esc, fold, getJson, guarded, hideToast, hooks, icon, partRow, qtyChip, rating, replaceRow, send, state, thumb, toast, undoToast, loading,
} from './core.js';
import {money, number, t} from './i18n.js';
import {cellsOf, isBagBox, loadPlan, openBoxPicker, planDone, planFor} from './boxes.js';
import {wakeToast} from './settings.js';
import {benchPhoto} from './viewfinder.js';
import {openPhoneCamera} from './phonecam.js';
import {canTrack, unitsSection} from './units.js';
import {actions as pinActions, forms as pinForms, pinsSection, sheets as pinSheets} from './pins.js';
import {actions as reviewActions, aiNoteSection, forms as reviewForms, reviewBadge, sheets as reviewSheets} from './review.js';
import {actions as insideActions, canMount, forms as insideForms, insideSection, sheets as insideSheets} from './inside.js';

export {onInsideFind} from './inside.js';

export async function openCard(id, force = false) {
  if (!force && state.card?.id === id) return;
  if (state.card?.id !== id) {
    state.card = null;
    state.photo = 0;
    state.qKind = null;
  }
  state.cardError = '';
  const fresh = !state.card;
  try {
    state.card = await getJson(`/api/warsztat/parts/${id}`);
    replaceRow(state.card.row);
    if (fresh) state.photo = Math.max(0, (state.card.photos || []).findIndex((p) => p.main));
  } catch (error) {
    state.cardError = error.status === 404 ? t('card.missing') : t('state.error', {msg: error.message});
  }
  hooks.render();
}
// The "Note for the assistant" section reloads the card when the analysis is done.
hooks.reloadCard = (id) => openCard(id, true);

/** After a job for the assistant (rating, datasheet): look at the part every
 * few seconds and show the result as soon as it lands — no page reload. */
let watching = 0;
function cardMark(card) {
  return JSON.stringify([card.rating, card.datasheets, card.datasheet, card.offers, card.params, card.photos?.length]);
}
function watchCard(id) {
  const run = ++watching;
  const before = state.card?.id === id ? cardMark(state.card) : '';
  let tries = 0;
  const tick = async () => {
    if (run !== watching || state.card?.id !== id || tries++ >= 60) return;
    const card = await getJson(`/api/warsztat/parts/${id}`).catch(() => null);
    if (run !== watching || state.card?.id !== id) return;
    if (card && cardMark(card) !== before) {
      useCard(card);
      toast(t('card.assistant_done'));
      hooks.render();
      return;
    }
    setTimeout(tick, 4000);
  };
  setTimeout(tick, 4000);
}

function useCard(card) {
  state.card = card;
  replaceRow(card.row);
}

async function write(method, path, body, done = '') {
  const id = state.card.id;
  const card = await guarded(() => send(method, `/api/warsztat/parts/${id}${path}`, body), done);
  if (card) useCard(card);
  return card;
}

/* --- view ---------------------------------------------------------------- */

const KINDS = ['exact', 'approx', 'some'];

/** Where a parameter came from (mock-up 08): "TME", "TESTER", "ME", "ASSISTANT". */
function srcLabel(src) {
  if (!src) return '';
  const text = src.kind === 'supplier' ? src.name : t(`card.src.${src.kind}`);
  const cls = {tester: ' tst', agent: ' ai'}[src.kind] || '';
  return `<span class="src${cls}">${esc(text)}</span>`;
}

function quantityBlock(card) {
  const r = card.row;
  const stock = card.stock || [];
  const total = stock.reduce((sum, s) => sum + (Number(s.q.n) || 0), 0);
  const single = stock.length <= 1;
  const kind = state.qKind || (r.q.k === 'none' ? 'exact' : r.q.k);
  const seg = KINDS.map((k) => `<button data-act="q-kind" data-v="${k}" class="${kind === k ? 'on' : ''}">${esc(t(`card.q.${k}`))}</button>`).join('');
  const editor = single
    ? `<div class="seg">${seg}</div>
       <div class="row wrap">
         ${kind === 'some' ? '' : `<input class="inp num" id="qn" type="number" min="0" step="1" inputmode="numeric" value="${esc(r.q.n ?? '')}" aria-label="${esc(t('card.quantity'))}">`}
         <button class="btn" data-act="q-save">${icon('check')}${esc(t('card.save'))}</button>
       </div>`
    : `<p class="sm mut">${esc(t('card.q.per_box'))}</p>`;
  const take = canTake(card) ? `<span class="grow"></span><button class="btn pri" data-act="take">${icon('minus')}${esc(t('card.take_one'))}</button>` : '';
  return `<section class="card col" data-k="qty" style="gap:12px"><span class="lbl">${esc(t('card.quantity'))}</span>
    <div class="row wrap">${qtyChip(r.q, r.low, true)}
      ${stock.length ? `<span class="mut">${esc(t('card.pieces_in_boxes', {n: number(total), b: stock.length}))}</span>` : ''}${take}</div>
    ${stock.length ? '' : `<p class="mut sm">${esc(t('card.no_stock'))}</p>`}
    ${editor}
    ${single && stock.length ? `<div class="row wrap"><button class="btn${r.low ? ' on' : ''}" data-act="low" aria-pressed="${r.low}">${esc(t(r.low ? 'card.low_off' : 'card.low_on'))}</button></div>` : ''}
    </section>`;
}

/** A part number (#742) or a bag number (P764): a click copies it. */
function copyChip(kind, text) {
  const what = kind === 'no' ? t('tip.part_no', {n: text.replace('#', '')}) : t('tip.bag', {code: text});
  return `<button type="button" class="chip ${kind} copyable" data-act="copy-text" data-v="${esc(text)}" aria-label="${esc(t('card.copy_number', {text}))}" data-tip="${esc(`${what} ${t('tip.click_copy')}`)}">${esc(text)}</button>`;
}

const canTake = (card) => (card.stock || []).some((s) => s.q.k === 'exact' && Number(s.q.n) > 0);

/** A box code in large type, "M06 / 03" for a compartment, with its path under it.
 * In a collecting container (ADR-043) the bag follows: "K01 → bag #770". */
function bigCode(s, extra = '', partId = null) {
  // Mounted inside another thing (ADR-044): that thing is the place.
  if (s.host != null) {
    return `<div class="col grow loc"><div class="row codeline"><a class="loccode hostcode" href="#/part/${s.host}" data-act="peek-full">${esc(t('chip.inside', {name: s.host_name || `#${s.host}`}))}</a>${extra}</div>
      <span class="sm mut clamp1">${esc(t('card.mounted_hint'))}</span></div>`;
  }
  if (s.box == null) return `<div class="col grow loc"><div class="row codeline">${boxChip('')}${extra}</div></div>`;
  const box = state.boxById.get(s.box);
  const path = box?.path || '';
  const bag = partId != null && isBagBox(box) ? `<b class="loccode bagno">→ ${esc(t('card.in_bag', {n: partId}))}</b>` : '';
  return `<div class="col grow loc"><div class="row codeline"><b class="loccode" data-tip="${esc(boxTip(s.code))}">${esc(String(s.code).split('/').join(' / '))}</b>${bag}${extra}</div>
      ${path && path !== s.code ? `<span class="sm mut clamp1">${esc(path)}</span>` : ''}</div>`;
}

// "Where it is" leads the card: the box in large type and "Took one" next to
// it, because finding the part and taking one is what the card is opened for.
function whereBlock(card) {
  const stock = card.stock || [];
  const boxed = stock.some((s) => s.box != null);
  // A tool is not mounted in models; the agent can still do it (mount_part).
  const mountBtn = canMount(card) && card.section?.mode !== 'capability' ? `<button class="btn ghost" data-act="inside-into">${icon('move')}${esc(t('inside.into'))}</button>` : '';
  // Owner, 2026-11-20: "is this still the right box?" is an icon by the box
  // code; "Put in a box" sits on the line of Move and Take out; "Took one"
  // went to the quantity block.
  const recheck = boxed && !stock.some((s) => s.box == null && s.host == null)
    ? `<button class="btn quiet icon recheck" data-act="part-suggest" data-v="${card.id}" aria-label="${esc(t('card.sug_check'))}" data-tip="${esc(t('card.sug_check'))}">${icon('help')}</button>` : '';
  const putBtn = `<button class="btn ghost" data-act="put-box">${icon('plus')}${esc(t('card.put_in_box'))}</button>`;
  // One place: the amount and the bag number are in "Quantity" and under the
  // name already (owner, 2026-11-20). Several places: each keeps its own.
  const many = stock.length > 1;
  const right = (i) => (i === 0 && card.labeled ? `<span class="grow"></span>${labeledChip(card)}` : '');
  const lots = stock.map((s, i) => `<div class="lot">
      <div class="row lotmain">${bigCode(s, (i === 0 ? recheck : '') + right(i), card.id)}</div>
      ${many || s.note ? `<div class="row wrap lotmeta">${many ? qtyChip(s.q, s.low) : ''}
        ${many && s.label ? copyChip('pt', s.label) : ''}
        ${s.note ? `<span class="sm mut">${esc(s.note)}</span>` : ''}</div>` : ''}
      <div class="row lotbtns">
          ${s.box != null
            ? `<button class="btn" data-act="move-box" data-v="${s.box}">${esc(t('card.move'))}</button>
               <button class="btn ghost" data-act="unbox" data-v="${s.box}" data-tip="${esc(t('card.unbox'))}">${icon('close')}${esc(t('card.take_out'))}</button>`
            : s.host != null ? `<button class="btn" data-act="inside-out" data-v="${s.id}">${icon('close')}${esc(t('inside.take_out'))}</button>` : ''}
          ${i === 0 ? putBtn + mountBtn : ''}</div>
      ${s.desc && !inNotes(card, s.desc) ? `<p class="sm mut lotdesc">${esc(s.desc)}</p>` : ''}</div>`).join('');
  return `<section class="card col where" data-k="where" style="gap:10px"><span class="lbl">${esc(t('card.where'))}</span>
    ${lots || `<div class="lot"><div class="row lotmain">${bigCode({box: null}, card.labeled ? `<span class="grow"></span>${labeledChip(card)}` : '')}</div>
      <div class="row lotbtns">${putBtn}${mountBtn}</div></div>`}
    ${stock.every((s) => s.box != null || s.host != null) && stock.length ? '' : suggestion(card)}</section>`;
}

/** The stock note repeats the part's notes (recovery pieces copy them):
 * shown once, in Notes (owner, 2026-11-20). */
function inNotes(card, text) {
  const flat = (x) => String(x || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const desc = flat(text);
  return Boolean(desc) && flat(card.notes).includes(desc);
}

/** "Has a label" — printed already; shown where the part lies (owner, 2026-11-20). */
function labeledChip(card) {
  return card.labeled ? `<span class="chip q-x" title="${esc(card.labeled.printed_at)}">${esc(t('label.has_label'))}</span>` : '';
}

/* --- right column: fold and order, remembered in this browser (owner, 2026-11-20) --- */

const SIDE_KEY = 'hub.card.side';
const SIDE_DEFAULT = ['where', 'inside', 'qty', 'rate', 'units', 'pins', 'files'];

function sidePrefs() {
  try {
    const raw = JSON.parse(localStorage.getItem(SIDE_KEY) || '{}');
    return {order: Array.isArray(raw.order) ? raw.order : [], folded: Array.isArray(raw.folded) ? raw.folded : []};
  } catch {
    return {order: [], folded: []};
  }
}

function saveSide(prefs) {
  try { localStorage.setItem(SIDE_KEY, JSON.stringify(prefs)); } catch { /* private mode: not remembered */ }
}

/** A right-column section with a fold button and a drag handle on its title.
 * `html` is a `<section …>` whose first `.lbl` is its title. */
function sideBox(key, html, folded) {
  if (!html) return '';
  let done = false;
  const out = html.replace(/<span class="lbl">([\s\S]*?)<\/span>/, (m, title) => {
    done = true;
    return `<div class="row sidehead">
      <button class="row disc grow" data-act="side-fold" data-v="${key}" aria-expanded="${!folded}">
        <span class="tw" aria-hidden="true">${icon('next')}</span><span class="lbl">${title}</span></button>
      <button class="dragh" data-drag="${key}" aria-label="${esc(t('card.side_drag'))}" title="${esc(t('card.side_drag'))}"><svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><path d="M3 5h14M3 10h14M3 15h14" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg></button></div>`;
  });
  if (!done) return html;
  return out.replace(/^(\s*)<section class="/, `$1<section data-side="${key}" class="sbox${folded ? ' folded' : ''} `);
}

function sideColumn(boxes) {
  const prefs = sidePrefs();
  const order = [...prefs.order.filter((k) => SIDE_DEFAULT.includes(k)), ...SIDE_DEFAULT.filter((k) => !prefs.order.includes(k))];
  return order.map((k) => sideBox(k, boxes[k], prefs.folded.includes(k))).join('');
}

/** What the right column looks like now — part of the pop-up's redraw key. */
export function sideKey() {
  try { return localStorage.getItem(SIDE_KEY) || ''; } catch { return ''; }
}

export const sideActions = {
  'side-fold': (v) => {
    const prefs = sidePrefs();
    prefs.folded = prefs.folded.includes(v) ? prefs.folded.filter((k) => k !== v) : [...prefs.folded, v];
    saveSide(prefs);
  },
};

function saveOrderFrom(column) {
  const prefs = sidePrefs();
  prefs.order = [...column.querySelectorAll(':scope > [data-side]')].map((el) => el.dataset.side);
  saveSide(prefs);
}

// Drag by the handle (mouse, pen or finger); arrows on a focused handle move too.
let drag = null;
document.addEventListener('pointerdown', (event) => {
  const handle = event.target.closest('.dragh');
  if (!handle) return;
  const box = handle.closest('[data-side]');
  if (!box) return;
  event.preventDefault();
  handle.setPointerCapture?.(event.pointerId);
  drag = {box, column: box.parentElement};
  box.classList.add('dragging');
});
document.addEventListener('pointermove', (event) => {
  if (!drag) return;
  const others = [...drag.column.querySelectorAll(':scope > [data-side]')].filter((el) => el !== drag.box);
  const before = others.find((el) => {
    const r = el.getBoundingClientRect();
    return event.clientY < r.top + r.height / 2;
  });
  if (before) { if (drag.box.nextElementSibling !== before) drag.column.insertBefore(drag.box, before); }
  else if (drag.column.lastElementChild !== drag.box) drag.column.appendChild(drag.box);
});
const dragEnd = () => {
  if (!drag) return;
  drag.box.classList.remove('dragging');
  saveOrderFrom(drag.column);
  drag = null;
};
document.addEventListener('pointerup', dragEnd);
document.addEventListener('pointercancel', dragEnd);
document.addEventListener('keydown', (event) => {
  const handle = event.target.closest?.('.dragh');
  if (!handle || (event.key !== 'ArrowUp' && event.key !== 'ArrowDown')) return;
  event.preventDefault();
  const box = handle.closest('[data-side]');
  const column = box.parentElement;
  const sibling = event.key === 'ArrowUp' ? box.previousElementSibling : box.nextElementSibling;
  if (!sibling?.dataset.side) return;
  if (event.key === 'ArrowUp') column.insertBefore(box, sibling); else column.insertBefore(sibling, box);
  handle.focus();
  saveOrderFrom(column);
});

/** The assistant's box for a loose part (ADR-038), from recognition or a plan. */
function suggestion(card) {
  if (!(card.stock || []).some((s) => s.box == null)) {
    // In a box already: one question "is this still the right box?" (after a category change).
    if (!(card.stock || []).length) return '';
    return `<div class="row wrap"><button class="btn quiet" data-act="part-suggest" data-v="${card.id}">${icon('spark')}${esc(t('card.sug_check'))}</button></div>`;
  }
  const sug = planFor(card.id);
  const ask = `<button class="btn quiet" data-act="part-suggest" data-v="${card.id}">${icon('spark')}${esc(t(sug ? 'card.sug_again' : 'card.sug_ask'))}</button>`;
  if (!sug) return `<div class="row wrap">${ask}</div>`;
  const action = sug.isNew
    ? (sug.worth
      ? `<button class="btn" data-act="sort-new-box" data-v="${esc(sug.name)}">${icon('plus')}${esc(t('card.sug_create', {name: sug.name, n: sug.count}))}</button>`
      : `<span class="sm mut">${esc(t('card.sug_small', {n: sug.count, min: sug.min}))}</span>`)
    : `<button class="btn${canTake(card) ? '' : ' pri'}" data-act="put-suggested" data-v="${sug.box.id}">${icon('move')}${esc(t('card.sug_put', {code: sug.box.code}))}</button>`;
  return `<div class="col" style="gap:6px"><span class="sm mut">${esc(t(sug.isNew ? 'card.sug_new' : 'card.sug'))}</span>
    <div class="row wrap">${sug.isNew ? `<span class="chip">${esc(sug.name)}</span>` : boxChip(sug.box.code)}${sug.why ? `<span class="sm mut">${esc(sug.why)}</span>` : ''}</div>
    <div class="row wrap">${action}${ask}</div></div>`;
}

/** The photo large at the top of the left column (owner, 2026-11-19: the
 * photo is what finds the item in a box); a tap opens the photo tools.
 * "Where it is" and the quantity lead the right column, level with the photo
 * (owner, 2026-11-20); on a phone they follow the photo. */
function photoHero(card) {
  const items = pictures(card);
  const photo = items[Math.min(state.photo, items.length - 1)];
  if (!photo) return `<button class="pbig none" data-act="part-photo-src" aria-label="${esc(t('card.photo_add'))}">${icon('camera')}<span class="sm">${esc(t('card.photo_add'))}</span></button>`;
  // Thumbnails right under the picture (owner, 2026-11-20): a tap changes
  // the picture here; a tap on the picture opens it large.
  const strip = items.length > 1 ? `<div class="pstrip">${items.map((p, i) => `<button data-act="photo" data-v="${i}" class="${p === photo ? 'on' : ''}${p.schem ? ' tstpic' : ''}" aria-label="${esc(p.schem ? t('card.schematic') : String(i + 1))}">${thumb(p.url)}</button>`).join('')}</div>` : '';
  return `<div class="col phero"><button class="pbig${photo.schem ? ' schemhero' : ''}" data-act="part-photos" aria-label="${esc(t('card.photo_open'))}" data-tip="${esc(t('card.photo_open'))}"><img src="${esc(photo.url)}" alt="">
        ${items.length > 1 ? `<span class="chip pcount">${items.indexOf(photo) + 1} / ${items.length}</span>` : ''}</button>${strip}
      ${photoTools(photo)}</div>`;
}

/** Add / main / remove right under the picture on the card (owner, 2026-11-24:
 * hidden behind a tap on the picture, they were not found). */
function photoTools(photo) {
  const own = photo && !photo.schem;
  return `<div class="row wrap ptools">
    <button class="btn quiet" data-act="part-photo-src">${icon('camera')}${esc(t('card.photo_add'))}</button>
    ${own && !photo.main ? `<button class="btn quiet" data-act="photo-main" data-v="${photo.id}">${esc(t('card.photo_main'))}</button>` : ''}
    <span class="grow"></span>
    ${own ? `<button class="btn quiet" data-act="photo-del" data-v="${photo.id}">${icon('trash')}${esc(t('card.photo_remove'))}</button>` : ''}</div>`;
}

/** Photos, then the tester's picture (owner, 2026-11-20: among the photos,
 * where it can be opened large, not as a small box on the card). */
function pictures(card) {
  const photos = card.photos || [];
  return card.schematic ? [...photos, {url: card.schematic, schem: true}] : photos;
}

/** The pictures large, with "main photo", "add" and "remove" for photos. */
function gallery(card) {
  const items = pictures(card);
  const photo = items[Math.min(state.photo, items.length - 1)];
  const strip = items.map((p, i) => `<button data-act="photo" data-v="${i}" class="${p === photo ? 'on' : ''}${p.schem ? ' tstpic' : ''}" aria-label="${esc(p.schem ? t('card.schematic') : String(i + 1))}">${thumb(p.url)}</button>`).join('');
  const tools = photo && !photo.schem
    ? `${photo.main ? '' : `<button class="btn" data-act="photo-main" data-v="${photo.id}">${esc(t('card.photo_main'))}</button>`}
       <span class="grow"></span>
       <button class="btn quiet" data-act="photo-del" data-v="${photo.id}">${icon('trash')}${esc(t('card.photo_remove'))}</button>`
    : photo?.schem ? `<span class="src tst">${esc(t('card.schematic'))}</span>` : '';
  return `<div class="gallery">
    <div class="big${photo?.schem ? ' schembig' : ''}">${photo ? `<img src="${esc(photo.url)}" alt="">` : esc(t('card.no_photo'))}
      ${items.length > 1 ? `<span class="chip pcount">${items.indexOf(photo) + 1} / ${items.length}</span>` : ''}</div>
    <div class="strip">${strip}
      <button class="btn" data-act="part-photo-src">${icon('camera')}${esc(t('card.photo_add'))}</button></div>
    <div class="row wrap">${tools}</div></div>`;
}

/** What the photo sheet shows: a new value redraws it. */
function photoSheet() {
  return {kind: 'part-photos', at: state.photo, ids: (state.card?.photos || []).map((p) => `${p.id}${p.main ? '*' : ''}`).join(',')};
}

/** The category, in plain sight under the name: a tap changes it (owner,
 * 2026-11-21: it was only grey text in the breadcrumb and a field deep in
 * "Edit fields"). The link next to it lists the other parts of that category. */
function categoryRow(card) {
  return `<div class="row wrap pcat"><span class="lbl">${esc(t('field.category'))}</span>
      <button class="chip-btn" data-act="card-cat-pick" data-tip="${esc(t('card.cat_change'))}">${esc(card.cat_path || t('card.cat_none'))}${icon('edit')}</button>
      ${card.cat != null ? `<a class="linkish sm" href="#/find?cat=${card.cat}" data-act="peek-full">${esc(t('card.cat_others'))}</a>` : ''}</div>`;
}

/** What a tool can do (ADR-044): one plain field, a capability per line,
 * written by the person or by the assistant. Always on a tool's card. */
function capabilitiesBlock(card) {
  const text = card.capabilities || '';
  const lines = text.split('\n').filter((l) => l.trim()).length;
  return `<form class="card col caps" data-k="caps" data-form="caps" style="gap:10px">
      <label class="lbl" for="caps-text">${esc(lines ? t('card.can_n', {n: lines}) : t('card.can'))}</label>
      <textarea class="inp" id="caps-text" name="text" rows="${Math.min(14, Math.max(4, lines + 2))}" maxlength="4000" placeholder="${esc(t('card.can_ph'))}">${esc(text)}</textarea>
      <p class="sm capnote">${esc(t(lines ? 'card.can_hint' : 'card.can_empty'))}</p>
      <div class="row wrap"><button class="btn pri" type="submit">${icon('check')}${esc(t('card.save'))}</button></div>
    </form>`;
}

export function cardView(id, peek = false) {
  const row = state.byId.get(id);
  const card = state.card && state.card.id === id ? state.card : null;
  if (!card) {
    if (state.cardError) return `<div class="empty">${esc(state.cardError)}</div>`;
    return `${row ? `<p class="mut">${esc(row.name)}</p>` : ''}${loading()}`;
  }
  const r = card.row;
  const fixed = [
    ['card.manufacturer', card.edit.manufacturer],
    ['card.mpn', card.edit.mpn],
    ['card.package', card.edit.package],
    ['card.mount', card.edit.mount],
  ].filter(([, v]) => v).map(([k, v]) => ({name: t(k), value: v}));
  const params = [...fixed, ...(card.params || [])];

  const datasheet = card.datasheets?.length
    ? card.datasheets.map((d) => `<a class="btn" href="${esc(d.url)}" target="_blank" rel="noopener">${icon('file')}${esc(t('card.open_datasheet'))}</a>`).join('')
    : card.datasheet === 'none'
      ? `<span class="mut">${esc(t('card.no_datasheet'))}</span>`
      : `<button class="btn" data-act="ast-datasheet-one">${icon('spark')}${esc(t('ast.datasheet_one'))}</button>
        <a class="btn ghost" target="_blank" rel="noopener" href="https://www.google.com/search?q=${encodeURIComponent(`${card.edit.mpn || card.name} datasheet pdf`)}">${icon('search')}${esc(t('card.search_datasheet'))}</a>`;
  const offers = (card.offers || []).filter((o) => o.url || o.price != null);
  const offerRows = offers.length
    ? offers.map((o) => `<div class="offer"><b class="d">${esc(o.supplier)}</b>
        <span>${o.price != null ? esc(money(o.price, o.currency)) : ''}</span>
        ${o.url ? `<a class="olink" href="${esc(o.url)}" target="_blank" rel="noopener" aria-label="${esc(o.supplier)}">${icon('link')}</a>` : '<span></span>'}</div>`).join('')
    : `<p class="mut sm">${esc(t('card.no_shops'))}</p>`;

  const rt = card.rating;
  const rateBtn = `<button class="btn quiet icon recheck" data-act="rate-again" aria-label="${esc(t(rt ? 'card.rate_again' : 'card.rate'))}" data-tip="${esc(t(rt ? 'card.rate_again' : 'card.rate'))}">${icon('help')}</button>`;
  const usefulness = rt
    ? `<div class="row wrap codeline">${rating(rt)}<b>${esc(t(`card.rating.${Math.max(1, Math.min(3, rt.stars))}`))}</b>${rateBtn}</div>
       <p class="sm">${esc(rt.why || '')}</p>
       <span class="src ai">${esc(t('card.rating.by', {when: (rt.when || '').split(' ')[0]}))}</span>
       ${rt.stale ? `<p class="sm mut">${esc(t('card.rated_stale'))}</p>` : ''}`
    : `<div class="row wrap codeline"><span class="mut">${esc(t('card.not_rated'))}</span>${rateBtn}</div>`;

  // A tool (a section where capabilities matter): its parameters are what it
  // can do, so they are open, and their absence is said out loud.
  const tool = card.section?.mode === 'capability';
  const paramsOpen = state.paramsOpen;
  const paramList = params.length ? `<section class="col pdisc" style="gap:8px">
      <button class="row disc" data-act="params-fold" aria-expanded="${paramsOpen}">
        <span class="tw" aria-hidden="true">${icon('next')}</span><span class="lbl grow">${esc(t('card.params_n', {n: params.length}))}</span></button>
      ${paramsOpen ? `<div class="params">${params.map((p) => `<div class="param"><span class="k">${esc(p.name)}</span><span class="v">${esc(p.value)}</span>${srcLabel(p.src)}</div>`).join('')}</div>` : ''}</section>` : '';
  const capNote = tool ? capabilitiesBlock(card) : '';
  const insideBtn = insideSection(card) ? '' : `<button class="btn" data-act="inside-add">${icon('plus')}${esc(t('inside.add'))}</button>`;
  const head = `<div class="col phead" style="gap:8px">
      <div class="row wrap">${copyChip('no', `#${card.id}`)}
        ${(r.lbl || []).map((l) => copyChip('pt', l)).join('')}
        ${card.chk ? `<span class="chip ck">${esc(t('chip.check'))}</span>
          <button class="btn" data-act="checked">${icon('check')}${esc(t('card.mark_checked'))}</button>` : ''}
        ${reviewBadge(card)}</div>
      <h1 class="h1">${peek
        ? `<a class="plain ptitle" href="#/part/${card.id}" data-act="peek-full" data-tip="${esc(t('card.open_page'))}">${esc(card.name)}</a>`
        : esc(card.name)}</h1>
      ${categoryRow(card)}</div>`;
  // The description goes right under the photo, the parameters under it.
  const what = card.what ? `<p class="what">${esc(card.what)}</p>` : '';
  const top = peek ? '' : `<nav class="crumb"><a href="#/find" data-act="back">${esc(t('card.back'))}</a></nav>`;
  // In the pop-up the title leads to the full page (owner, 2026-11-20).
  return `${top}
    <div class="pcard${peek ? ' peeked' : ''}">
      ${head}
      <div class="col pmain">
        ${photoHero(card)}
        ${what}
        ${paramList}
        ${capNote}
        ${aiNoteSection(card)}
        <div class="row wrap pacts">
          <button class="btn" data-act="fields">${icon('edit')}${esc(t('card.edit_fields'))}</button>
          <button class="btn" data-act="part-measure" data-v="${card.id}">⚡ ${esc(t('card.measure'))}</button>
          <a class="btn" href="#/history/part/${card.id}">${icon('clock')}${esc(t('card.history'))}</a>
          ${canTrack(card) ? `<button class="btn" data-act="unit-track">${icon('plus')}${esc(t('unit.track'))}</button>` : ''}
          <button class="btn" data-act="label-open">${icon('tag')}${esc(t('label.button'))}</button>
          ${navigator.share ? `<button class="btn" data-act="share-part">${icon('next')}${esc(t('card.share'))}</button>` : ''}
          <button class="btn" data-act="merge-open">${icon('move')}${esc(t('card.merge'))}</button>
          ${insideBtn}
          <button class="btn danger" data-act="delete-ask">${esc(t('card.delete'))}</button>
        </div>
      </div>
      <div class="col pside">
        ${sideColumn({
          where: whereBlock(card),
          inside: insideSection(card),
          qty: quantityBlock(card),
          // "Useful for projects" says nothing about a tool: tools are not stock (ADR-044).
          rate: tool ? '' : `<section class="card col prate" style="gap:10px"><span class="lbl">${esc(t('card.usefulness'))}</span>${usefulness}</section>`,
          units: unitsSection(card),
          pins: pinsSection(card),
          files: `<section class="card col" style="gap:12px"><span class="lbl">${esc(t('card.files_shops'))}</span><div class="row wrap">${datasheet}</div><div>${offerRows}</div></section>`,
        })}
      </div>
    </div>`;
}

/* --- sheets -------------------------------------------------------------- */

/** Every category as [id, "Parent › Child"], sorted by that path. */
function categoryPaths() {
  const path = (c) => {
    const names = [];
    for (let cat = c; cat; cat = state.catById.get(cat.parent)) names.unshift(cat.name);
    return names.join(' › ');
  };
  return [...state.snap.categories].map((c) => [c.id, path(c)]).sort((a, b) => a[1].localeCompare(b[1]));
}

function categoryOptions(selected) {
  return categoryPaths().map(([id, name]) => `<option value="${id}"${id === selected ? ' selected' : ''}>${esc(name)}</option>`).join('');
}

function field(name, label, value, type = 'text') {
  const input = type === 'area'
    ? `<textarea class="inp" name="${name}" rows="3">${esc(value)}</textarea>`
    : `<input class="inp" name="${name}" type="${type}" value="${esc(value)}">`;
  return `<label class="fld"><span>${esc(label)}</span>${input}</label>`;
}

/* --- merge with another part (Piotr, 2026-11-22) ------------------------- */

const MERGE_MAX = 8;
// What is typed, kept across redraws; it belongs to one card.
const merging = {id: null, text: ''};
const mergeText = (id) => (merging.id === id ? merging.text : '');

/** Words of a name that tell one chip from another: letters with a digit. */
const chipWords = (name) => fold(name).split(/[^a-z0-9]+/).filter((w) => w.length >= 4 && /\d/.test(w) && /[a-z]/.test(w));

/** Parts that may be the same thing as the open one: a chip word of one
 name starts a chip word of the other (BC557 and BC557B). */
function lookalikes(card) {
  const own = chipWords(card.name);
  if (!own.length) return [];
  return state.snap.parts.filter((p) => p.id !== card.id
    && chipWords(p.name).some((w) => own.some((o) => w.startsWith(o) || o.startsWith(w))));
}

function mergeHits(value) {
  const card = state.card;
  const typed = fold(value).replace(/\s+/g, '').length >= 2;
  const tokens = fold(value).split(/\s+/).filter(Boolean);
  const hits = (typed
    ? state.snap.parts.filter((p) => p.id !== card.id && tokens.every((tok) => state.hay.get(p.id)?.[0].includes(tok)))
    : lookalikes(card)).sort((a, b) => a.name.length - b.name.length);
  if (!hits.length) return typed ? `<p class="sm mut">${esc(t('boxes.find_none'))}</p>` : '';
  const head = typed ? '' : `<span class="lbl">${esc(t('card.merge_alike'))}</span>`;
  return head + hits.slice(0, MERGE_MAX).map((p) => `<div class="row" style="gap:8px"><div class="grow" style="min-width:0">${partRow(p)}</div>
      <button class="btn" data-act="merge-pick" data-v="${p.id}">${icon('move')}${esc(t('card.merge_pick'))}</button></div>`).join('')
    + (hits.length > MERGE_MAX ? `<p class="sm mut">${esc(t('boxes.find_more', {n: hits.length - MERGE_MAX}))}</p>` : '');
}

export function onMergeFind(value) {
  merging.id = state.card?.id ?? null;
  merging.text = value;
  const host = document.getElementById('merge-find-hits');
  if (host) host.innerHTML = mergeHits(value);
}

export const sheets = {
  ...pinSheets,
  ...reviewSheets,
  ...insideSheets,
  // The part card in a pop-up (Recovery): the same card, the screen stays.
  'part-photo-src': () => `<h2 class="h2">${esc(t('card.photo_src'))}</h2>
      <div class="col picks">
        <button class="pick" data-act="part-photo-bench">${icon('camera')}<span class="col grow"><b>${esc(t('boxes.photo_bench'))}</b><span class="sm mut">${esc(t('boxes.photo_bench_sub'))}</span></span></button>
        <button class="pick" data-act="part-photo-device">${icon('camera')}<span class="col grow"><b>${esc(t('boxes.photo_device'))}</b><span class="sm mut">${esc(t('boxes.photo_device_sub'))}</span></span></button>
        <label class="pick">${icon('image')}<span class="col grow"><b>${esc(t('boxes.photo_file'))}</b><span class="sm mut">${esc(t('boxes.photo_file_sub'))}</span></span>
          <input type="file" accept="image/*" data-upload="part-photo" hidden></label>
      </div>`,
  'part-photos': () => (state.card ? `<h2 class="h2">${esc(state.card.name)}</h2>${gallery(state.card)}` : ''),
  'part-peek': (sheet) => `<div class="peekcard">${cardView(sheet.id, true)}</div>`,
  // The category list: a tap saves at once (as in the old Workshop).
  'part-cat': () => {
    const c = state.card;
    const rows = categoryPaths().map(([id, name]) => `<button class="pick${id === c.cat ? ' on' : ''}" data-act="cat-set" data-v="${id}" data-hay="${esc(fold(name))}">
        <span class="grow">${esc(name)}</span>${id === c.cat ? icon('check') : ''}</button>`).join('');
    return `<h2 class="h2">${esc(t('field.category'))}</h2>
      <p class="sm mut">${esc(c.name)} · ${esc(t('card.cat_hint'))}</p>
      <label class="search">${icon('search')}<input data-filter="pick" placeholder="${esc(t('card.cat_filter'))}" autocomplete="off"></label>
      <div class="col picks">${rows}</div>`;
  },
  fields: () => {
    const c = state.card;
    const mount = ['', 'SMD', 'THT', 'MODULE'].map((m) => `<option value="${m}"${(c.edit.mount || '') === m ? ' selected' : ''}>${esc(m ? t(`mount.${m}`) : t('mount.unknown'))}</option>`).join('');
    return `<h2 class="h2">${esc(t('card.edit_fields'))}</h2>
      <form class="col form" data-form="fields">
        ${field('name', t('field.name'), c.name)}
        ${field('what', t('field.what'), c.what, 'area')}
        <label class="fld"><span>${esc(t('field.category'))}</span><select class="inp" name="category">${categoryOptions(c.cat)}</select></label>
        <div class="two">${field('manufacturer', t('card.manufacturer'), c.edit.manufacturer)}${field('mpn', t('card.mpn'), c.edit.mpn)}</div>
        <div class="two">${field('package', t('card.package'), c.edit.package)}
          <label class="fld"><span>${esc(t('card.mount'))}</span><select class="inp" name="mount">${mount}</select></label></div>
        ${field('notes', t('ai_note.title'), c.notes, 'area')}
        ${(c.stock || []).map((s) => field(`lot_${s.id}`, t('card.lot_note', {where: [s.code, s.label].filter(Boolean).join(' · ') || t('card.lot_loose')}), s.desc || '', 'area')).join('')}
        ${field('datasheet_url', t('field.datasheet_url'), '', 'url')}
        ${field('shop_url', t('field.shop_url'), '', 'url')}
        <label class="row"><input type="checkbox" name="datasheet_na"${c.edit.datasheet_na ? ' checked' : ''}> ${esc(t('field.datasheet_na'))}</label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div>
      </form>`;
  },
  // Step 1: which part this one is the same as.
  'merge-part': () => {
    const c = state.card;
    return `<h2 class="h2">${esc(t('card.merge_title'))}</h2>
      <p class="sm mut">${esc(t('card.merge_hint', {name: c.name, id: c.id}))}</p>
      <input class="inp" id="merge-find" type="search" autocomplete="off" placeholder="${esc(t('boxes.find_ph'))}" value="${esc(mergeText(c.id))}">
      <div id="merge-find-hits" class="list col" style="gap:8px">${mergeHits(mergeText(c.id))}</div>
      <div class="row wrap end"><button class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button></div>`;
  },
  // Step 2: say what happens, then one tap. The history can take it back.
  'merge-confirm': (sheet) => {
    const from = state.byId.get(sheet.from);
    const into = state.byId.get(sheet.into);
    if (!from || !into) return '';
    return `<h2 class="h2">${esc(t('card.merge_title'))}</h2>
      <div class="col" style="gap:8px">
        <span class="lbl">${esc(t('card.merge_goes'))}</span>${partRow(from)}
        <span class="lbl">${esc(t('card.merge_stays'))}</span>${partRow(into)}
      </div>
      <p>${esc(t('card.merge_body', {from: from.id, into: into.id}))}</p>
      <div class="row wrap end"><button class="btn ghost" data-act="merge-open">${esc(t('card.merge_back'))}</button>
        <button class="btn ghost" data-act="merge-swap">${esc(t('card.merge_swap'))}</button>
        <button class="btn pri" data-act="merge-go">${icon('check')}${esc(t('card.merge_go'))}</button></div>`;
  },
  'delete-part': () => `<h2 class="h2">${esc(t('card.delete_title'))}</h2>
      <p>${esc(t('card.delete_body'))}</p>
      <p class="d"><b>${esc(state.card.name)}</b></p>
      <form class="col form" data-form="delete-part">
        ${field('confirm', t('card.delete_type'), '')}
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn danger" type="submit">${esc(t('card.delete'))}</button></div>
      </form>`,
};

/* --- actions ------------------------------------------------------------- */

export const forms = {
  ...pinForms,
  ...reviewForms,
  ...insideForms,
  fields: async (data) => {
    const c = state.card;
    const changes = {};
    for (const key of ['name', 'what', 'notes', 'manufacturer', 'mpn', 'package', 'mount']) {
      const before = key === 'name' ? c.name : key === 'what' ? c.what : key === 'notes' ? c.notes : c.edit[key];
      if ((data.get(key) ?? '') !== (before ?? '')) changes[key] = data.get(key);
    }
    if (Number(data.get('category')) !== c.cat) changes.category = Number(data.get('category'));
    const na = data.get('datasheet_na') === 'on';
    if (na !== Boolean(c.edit.datasheet_na)) changes.datasheet_na = na;
    for (const key of ['datasheet_url', 'shop_url']) if (data.get(key)) changes[key] = data.get(key);
    // The note on each stock entry (what was said at intake) — fixable here.
    const lots = {};
    for (const s of c.stock || []) {
      const v = data.get(`lot_${s.id}`);
      if (v != null && v !== (s.desc || '')) lots[s.id] = v;
    }
    if (Object.keys(lots).length) changes.stock_notes = lots;
    if (!Object.keys(changes).length) { state.sheet = null; return; }
    if (!await write('POST', '', changes, t('card.saved'))) return;
    state.sheet = null;
    if ('category' in changes) await afterCategoryChange();
  },
  caps: async (data) => {
    const id = state.card.id;
    const card = await guarded(() => send('PUT', `/api/hub/parts/${id}/capabilities`, {text: String(data.get('text') || '')}), t('card.saved'));
    if (card) useCard(card);
  },
  'delete-part': async (data) => {
    const id = state.card.id;
    const done = await guarded(() => send('POST', `/api/warsztat/parts/${id}/delete`, {confirm: data.get('confirm')}), t('card.deleted'));
    if (!done) return;
    dropRow(id);
    state.sheet = null;
    state.card = null;
    location.hash = '#/find';
  },
};

export const actions = {
  ...sideActions,
  'copy-text': async (v) => {
    try {
      await navigator.clipboard.writeText(v);
    } catch {
      // Older browsers and plain-http pages: the textarea way.
      const ta = document.createElement('textarea');
      ta.value = v;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
    }
    toast(t('card.copied', {text: v}));
    return false;
  },
  // A part photo from the bench camera, this device's camera or a file (as for boxes).
  'part-photo-src': () => { state.sheet = {kind: 'part-photo-src'}; },
  'part-photo-bench': () => { benchPhoto({kind: 'part', pid: state.card.id}); return false; },
  'part-photo-device': () => {
    state.sheet = null;
    openPhoneCamera({kind: 'part', pid: state.card.id}, (files) => files[0] && uploads['part-photo'](files[0]));
  },
  'part-peek': (v, el, event) => { event?.preventDefault(); state.peek = Number(v); openCard(Number(v), true); },
  'peek-full': () => { state.peek = null; return false; },
  ...pinActions,
  ...reviewActions,
  ...insideActions,
  'ast-datasheet-one': async () => {
    const id = state.card.id;
    const out = await guarded(() => send('POST', '/api/assistant/datasheets', {part_ids: [id]}));
    if (out) { wakeToast(out, out.created); watchCard(id); }
  },
  photo: (v) => { state.photo = Number(v); if (state.sheet?.kind === 'part-photos') state.sheet = photoSheet(); },
  'part-photos': () => { state.sheet = photoSheet(); },
  'params-fold': () => { state.paramsOpen = !state.paramsOpen; },
  'q-kind': (v) => { state.qKind = v; },
  'q-save': async () => {
    const kind = state.qKind || (state.card.row.q.k === 'none' ? 'exact' : state.card.row.q.k);
    const n = kind === 'some' ? null : Number(document.getElementById('qn')?.value);
    if (kind !== 'some' && !(n >= 0)) { return; }
    if (await write('POST', '/quantity', {kind, n, low: state.card.row.low}, t('card.saved'))) state.qKind = null;
  },
  take: async () => { const card = await write('POST', '/take'); if (card) undoToast(t('card.took'), card); },
  low: () => {
    const r = state.card.row;
    const kind = r.q.k === 'none' ? 'exact' : r.q.k;
    return write('POST', '/quantity', {kind, n: r.q.n ?? 0, low: !r.low});
  },
  checked: () => write('POST', '', {checked: true}, t('card.saved')),
  'put-box': () => openBoxPicker({purpose: 'put'}),
  // One question to the assistant through the API: which box for this part.
  'part-suggest': async (v) => { await askBox(Number(v)); },
  'part-move-suggested': (v) => {
    hideToast();
    const [to, from] = String(v).split(':').map(Number);
    const box = state.boxById.get(to);
    const prev = {kind: 'box-pick', purpose: 'move', from};
    if (box && cellsOf(box).length) { state.sheet = {kind: 'cell-pick', box: to, prev}; return; }
    return cardBoxChosen(to, prev);
  },
  'put-suggested': async (v) => {
    const box = state.boxById.get(Number(v));
    if (box && !isBagBox(box) && cellsOf(box).length) {
      state.sheet = {kind: 'cell-pick', box: box.id, prev: {kind: 'box-pick', purpose: 'put'}};
      return;
    }
    await cardBoxChosen(Number(v), {purpose: 'put'});
  },
  'move-box': (v) => openBoxPicker({purpose: 'move', from: Number(v)}),
  unbox: async (v) => {
    const code = state.boxById.get(Number(v))?.code || '';
    const card = await write('DELETE', `/box/${Number(v)}`);
    if (card) undoToast(t('card.unboxed', {code}), card);
  },
  'photo-main': async (v) => {
    await write('POST', `/photos/${Number(v)}/main`);
    if (state.sheet?.kind === 'part-photos') state.sheet = photoSheet();
  },
  'photo-del': async (v) => {
    const card = await write('DELETE', `/photos/${Number(v)}`);
    if (!card) return;
    state.photo = 0;
    if (state.sheet?.kind === 'part-photos') state.sheet = card.photos?.length ? photoSheet() : null;
    undoToast(t('card.photo_removed'), card);
  },
  'rate-again': async () => {
    const id = state.card.id;
    // `wake`: the assistant starts now instead of at its next hour.
    const out = await guarded(() => send('POST', '/api/rating/requests', {scope: 'ids', part_ids: [id], wake: true}));
    if (!out) return;
    if (out.wake) wakeToast(out.wake); else toast(t('card.rate_queued'));
    watchCard(id);
  },
  fields: () => { state.sheet = {kind: 'fields'}; },
  'card-cat-pick': () => { state.sheet = {kind: 'part-cat'}; },
  'cat-set': async (v) => {
    const cat = Number(v);
    if (cat === state.card.cat) { state.sheet = null; return; }
    if (!await write('POST', '', {category: cat}, t('card.cat_saved', {name: state.catById.get(cat)?.name || ''}))) return;
    state.sheet = null;
    await afterCategoryChange();
  },
  'delete-ask': () => { state.sheet = {kind: 'delete-part'}; },
  'merge-open': () => { state.sheet = {kind: 'merge-part'}; },
  'merge-pick': (v) => { state.sheet = {kind: 'merge-confirm', from: state.card.id, into: Number(v)}; },
  // The other way round: the part that was to stay goes into the other one.
  'merge-swap': () => { const {from, into} = state.sheet; state.sheet = {kind: 'merge-confirm', from: into, into: from}; },
  'merge-go': async () => {
    const {from, into} = state.sheet;
    const out = await guarded(() => send('POST', `/api/warsztat/parts/${from}/merge`, {into}));
    if (!out) return;
    dropRow(from);
    replaceRow(out.row);
    merging.id = null;
    state.sheet = null;
    undoToast(t('card.merged', {name: out.name}), out);
    // The card that stays: read fresh when it is the open one, opened otherwise.
    if (state.card?.id === out.id) await openCard(out.id, true);
    else location.hash = `#/part/${out.id}`;
  },
  'share-part': async () => {
    // The phone's own share sheet (mock-up 08, "Share").
    const url = `${location.origin}/hub/#/part/${state.card.id}`;
    try { await navigator.share({title: state.card.row.name, url}); } catch { /* cancelled */ }
    return false;
  },
  'copy-link': async () => {
    const url = `${location.origin}/hub/#/part/${state.card.id}`;
    try { await navigator.clipboard.writeText(url); } catch { /* old browser: the toast still shows it */ }
    toast(url);
    return false;
  },
};

/** Ask the assistant which box (API). A loose part gets the answer as its
 * proposal; a part in a box gets "Move there" when the answer is another box. */
/** A new category may mean another box: ask at once (API), else a hint. */
async function afterCategoryChange() {
  // The category tiles in Find count parts: refresh them quietly.
  hooks.reload?.();
  if (!(state.card.stock || []).some((x) => x.box != null)) return;
  if (await getJson('/api/assistant').then((a) => a?.api?.ready).catch(() => false)) await askBox(state.card.id);
  else toast(t('card.sug_cat_hint'));
}

async function askBox(id) {
  const out = await guarded(() => send('POST', `/api/hub/parts/${id}/suggest-box`));
  if (!out) return;
  await loadPlan(true);
  const msg = t('card.sug_answer', {box: out.box || out.new_box || '—', why: out.reason || ''});
  if (out.in_box && !out.same && out.box_id && out.from) {
    toast(msg, false, {label: t('card.sug_move'), act: 'part-move-suggested', v: `${out.box_id}:${out.from}`});
  } else {
    toast(out.in_box && out.same ? `${msg} ${t('card.sug_same')}` : msg);
  }
}

/** Box chosen in the picker for this card (put in, or move from another box). */
export async function cardBoxChosen(boxId, sheet) {
  const body = {box: boxId};
  if (sheet.purpose === 'move') body.from = sheet.from;
  const card = await write('POST', '/box', body);
  if (card) {
    const code = state.boxById.get(boxId)?.code || '';
    undoToast(t(sheet.purpose === 'move' ? 'sort.moved' : 'card.put_in', {code}), card);
    state.sheet = null;
    // A bag in a collecting container is found by its label: offer to print one (ADR-043).
    if (isBagBox(state.boxById.get(boxId)) && !card.labeled) {
      state.sheet = {kind: 'bag-label-ask', part: state.card.id, code};
    }
    if (sheet.purpose !== 'move') planDone(state.card.id);
  }
}

export const uploads = {
  'part-photo': async (file) => {
    const form = new FormData();
    form.append('photo', file);
    const card = await write('POST', '/photos', form, t('card.saved'));
    if (card) state.photo = Math.max(0, card.photos.length - 1);
    if (state.sheet?.kind === 'part-photo-src') state.sheet = null;
    hooks.render();
  },
};
