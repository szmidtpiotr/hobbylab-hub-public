/* Add: the assistant's proposals, the photo queue, and adding by hand (step U3).
 *
 * The Add screen works like Warsztat's: ways to add on top (phone photo,
 * several from the gallery, bench camera, a typed list, the manual form),
 * then the queue in sections — To approve, To put away, To finish, Being
 * recognised by the agent, Done today / History. While the screen is open it
 * refreshes itself every 5 s (`liveTick`), but never while you type, a form
 * or a camera is open: a redraw would take the text or the stream away.
 *
 * The manual form is one screen on every width (the mock-up's phone wizard
 * has the same four questions; on a phone they stack). Inputs are not
 * redrawn while typing: the form is read back into state before any redraw
 * (`readForm`), and only the result lists refresh as you type.
 */

import {
  byName, esc, fold, getJson, guarded, hideToast, hooks, icon, partRow, qtyChip, rating, replaceBoxes, replaceRow, sections as invSections, send, state, thumb, toast, loading,
} from './core.js';
import {HM, dateTime, number, t} from './i18n.js';
import {boxField, boxMini, openBoxPicker, pickers, rootBox} from './boxes.js';
import {dropWaiting, flushOutbox, loadWaiting, outbox, sendPhotos} from './outbox-hub.js';
import {cameraOpen, openPhoneCamera, preciseCamera} from './phonecam.js';
import {modeSwitch} from './series.js';
import {benchPhoto} from './viewfinder.js';
import {measText, shotsBlock} from './thing.js';

// On a phone the form is four short screens, one question each (manual-add
// mock-ups 03-07); wider screens keep one form with a card preview.
const PHONE = window.matchMedia('(max-width: 700px)');
PHONE.addEventListener?.('change', () => hooks.render());

export const add = {
  looseItems: new Set(), // "Loose" chosen for these items (no box)
  looseLines: new Set(), // … and for these order lines
  loaded: false,
  loading: false,
  items: [], // pending items and the latest 200 of any status (Done today, History)
  proposals: [],
  slots: [], // recovery slots in use: stage 'check' (in the queue) or 'place' (to put away)
  used: [],
  slotSuggestion: '', // first free recovery slot, for the item sheet
  error: '',
  sig: '', // the last server answers, to redraw only on a change
  sel: null, // proposal selected with the keyboard (desktop)
  queuedOpen: false,
  doneOpen: false,
  history: false,
  routed: null, // the order last opened by its address (#/add/orders/123)
  orderFind: '', // filter of order lines: shop number, name, bag number
  openOrders: new Set(), // order items whose lines are shown
  assistant: null, // /api/assistant: running now, next run, last runs
  selP: new Set(), // ticked proposals (bulk approve / reject)
  selQ: new Set(), // ticked queue items (bulk recognise / remove)
};

const tickBox = (act, id, on) => `<label class="tick"><input type="checkbox" data-act="${act}" data-v="${id}"${on ? ' checked' : ''} aria-label="${esc(t('sort.select'))}"></label>`;

/** A bar of bulk actions over a list: `buttons` show once something is ticked. */
function bulkBar(sel, ids, all, buttons, hint, none) {
  for (const id of [...sel]) if (!ids.includes(id)) sel.delete(id);
  const n = sel.size;
  return `<div class="sortbar bulk">
      ${n ? `<b>${esc(t('sort.selected', {n}))}</b>${buttons(n)}
        <button class="btn ghost" data-act="${none}">${esc(t('sort.select_none'))}</button>`
      : `<span class="grow sm mut">${esc(hint)}</span>`}
      <span class="grow"></span>
      <button class="btn quiet" data-act="${all}" data-v="${ids.join(',')}">${esc(t('sort.select_all', {n: ids.length}))}</button></div>`;
}

const EMPTY_FIELDS = {name: '', section: '', category: '', mpn: '', manufacturer: '', package: '', mount: '', description: '', notes: ''};

function freshManual(keep = {}) {
  return {
    q: '',
    supHits: [],
    supErrors: [],
    supLoading: false,
    supAsked: '',
    chosen: null, // {kind: 'supplier', hit} | {kind: 'existing', id}
    // The section stays for the next part: drone things come in a row.
    fields: {...EMPTY_FIELDS, section: keep.section ?? ''},
    qty: {kind: 'exact', n: 1},
    box: keep.box ?? null,
    label: true,
    nextLabel: '',
    photos: [], // [{file, url}] — shown as previews, sent with the add
    done: null,
    step: 0, // phone wizard: index into phoneSteps()
  };
}

function dropPhotos() {
  for (const p of manual.photos) URL.revokeObjectURL(p.url);
  manual.photos = [];
}
let manual = freshManual();

/* --- data ---------------------------------------------------------------- */

async function text(url) {
  const response = await fetch(url, {cache: 'no-store'});
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
  return response.text();
}

const itemOf = (id) => add.items.find((i) => i.id === id);

/** True while a redraw would hurt: typing, a form or a camera open, a write running. */
function busy() {
  if (state.busy || outbox.flushing || cameraOpen()) return true;
  const vf = document.getElementById('vf');
  if (vf && !vf.hidden) return true;
  const a = document.activeElement;
  if (a && a.matches?.('textarea, select, [contenteditable], input:not([type=checkbox]):not([type=radio]):not([type=file]):not([type=button])')) return true;
  const sheet = document.getElementById('sheet');
  return Boolean(sheet && !sheet.hidden && sheet.querySelector('form, textarea'));
}

async function load(quiet) {
  add.loading = true;
  try {
    const [pending, recent, proposals, slots, assistant] = await Promise.all([
      text('/api/intake?status=pending&limit=200'),
      text('/api/intake?limit=200'),
      text('/api/proposals?status=pending&limit=500'),
      text('/api/recovery/slots').catch(() => '{}'),
      text('/api/assistant').catch(() => 'null'),
    ]);
    const waiting = await loadWaiting();
    const sig = [pending, recent, proposals, slots, assistantSig(assistant), JSON.stringify(waiting)].join('|');
    if (quiet && (sig === add.sig || busy())) return false;
    const shown = String(state.sheet?.kind || '').startsWith('thing') ? JSON.stringify(itemOf(state.sheet.iid) || null) : null;
    const committed = add.items.filter((i) => i.status === 'committed').length;
    // Pending items first (all of them), then the rest of the latest 200.
    const items = new Map(JSON.parse(pending).items.map((i) => [i.id, i]));
    for (const i of JSON.parse(recent).items) if (!items.has(i.id)) items.set(i.id, i);
    add.items = [...items.values()];
    add.proposals = JSON.parse(proposals).proposals || [];
    add.assistant = JSON.parse(assistant);
    const sl = JSON.parse(slots);
    add.slots = sl.slots || [];
    add.used = sl.used || [];
    add.slotSuggestion = sl.suggestion || '';
    add.error = '';
    add.sig = sig;
    if (add.sel != null && !add.proposals.some((p) => p.id === add.sel)) add.sel = null;
    if (add.sel == null && add.proposals.length) add.sel = add.proposals[0].id;
    // An open item sheet shows queue data: redraw it with the fresh items
    // (the shell redraws a sheet only when the sheet object changes). In the
    // background only when that item really changed.
    if (shown !== null && (!quiet || shown !== JSON.stringify(itemOf(state.sheet.iid) || null))) {
      const host = document.getElementById('sheet');
      if (host) host.dataset.kind = '';
    }
    // Something approved elsewhere is a new part: read the inventory again.
    if (quiet && add.loaded && add.items.filter((i) => i.status === 'committed').length !== committed) hooks.reload?.();
  } catch (error) {
    if (quiet) return false;
    add.error = error.message;
  } finally {
    add.loading = false;
  }
  add.loaded = true;
  hooks.render();
  return true;
}

let chain = Promise.resolve(false);
/** Load the queue. Calls run one after another, so a write is always followed by fresh data. */
export function loadAdd(quiet = false) {
  if (quiet && add.loading) return Promise.resolve(false);
  chain = chain.then(() => load(quiet), () => load(quiet));
  return chain;
}

const onAddScreen = () => /^#\/add(\/item\/\d+|\/orders(\/\d+)?)?$/.test(location.hash);

/** Every 5 s on the Add screen: a new photo from the bench camera, a proposal from the assistant. */
async function liveTick() {
  if (document.hidden || !navigator.onLine || !onAddScreen() || !add.loaded) return;
  await loadAdd(true);
}
setInterval(liveTick, 5000);
// Back to the app after a while in the pocket: show the current state.
document.addEventListener('visibilitychange', () => { if (!document.hidden) liveTick(); });
hooks.addChanged = () => loadAdd();

async function loadNextLabel() {
  try {
    manual.nextLabel = (await getJson('/api/hub/next-label')).label;
  } catch { manual.nextLabel = ''; }
  hooks.render();
}

/* --- sending photos ------------------------------------------------------ */

/** New photos: each one its own item. One photo opens its sheet, more get a toast. */
async function newPhotos(files) {
  const sent = await sendPhotos(files);
  await loadAdd();
  if (sent.length === 1) {
    toast(t('add.photo_sent', {label: sent[0].label ? ` ${sent[0].label}` : ''}));
    // Straight to the item: more shots, a note, the box — as in Warsztat.
    state.sheet = {kind: 'thing', iid: sent[0].id};
  } else if (sent.length > 1) {
    toast(t('add.gallery_sent', {n: sent.length}));
  }
}

/** A photo from the in-app camera: a new item, or one more shot of an item. */
export async function handleShot(files, purpose) {
  if (purpose.kind !== 'shot') return newPhotos(files);
  const back = state.sheet?.kind === 'prop-edit' ? state.sheet : null;
  const sent = await sendPhotos(files, purpose.iid);
  if (sent.length) toast(t('thing.shot_added', {n: sent.length}));
  await loadAdd();
  state.sheet = back || {kind: 'thing', iid: purpose.iid};
  const host = document.getElementById('sheet');
  if (host) host.dataset.kind = '';
  return undefined;
}

/* --- add screen ---------------------------------------------------------- */

const isToday = (iso) => iso && new Date(iso).toDateString() === new Date().toDateString();
// Our photos scale on the server; a shop's picture (order lines) is used as it is.
const small = (url, edge = 160) => (!url ? '' : /^https?:/.test(url) ? url
  : `${url}${url.includes('?') ? '&' : '?'}w=${edge}`);

function timeLabel(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  return isToday(iso) ? dateTime(d, HM) : dateTime(d, {dateStyle: 'medium'});
}

/** Words of a box name, folded, without its leading code („M03”). */
function boxWords(text) {
  const words = fold(text).match(/[a-z0-9]+/g) || [];
  if (words.length && /^[a-z]{1,2}\d+$/.test(words[0])) words.shift();
  return new Set(words);
}

/** A box the assistant named (not the recovery slots): exactly by name or
 * code, else the one box whose name holds every word („MOSFET” → „M03 MOSFET
 * / TRIAKI”); several such boxes = no guess. Same rule as the server's `find_box`. */
function boxByName(name) {
  const low = String(name || '').trim().toLowerCase();
  if (!low || !state.snap) return null;
  const boxes = state.snap.boxes.filter((b) => !b.recovery);
  const exact = boxes.find((b) => (b.name || '').toLowerCase() === low || (b.code || '').toLowerCase() === low);
  if (exact) return exact;
  const want = boxWords(name);
  if (!want.size) return null;
  const hits = boxes.filter((b) => {
    if (b.full) return false;
    const have = boxWords(b.name);
    return [...want].every((w) => have.has(w));
  });
  return hits.length === 1 ? hits[0] : null;
}

const isOrder = (item) => item?.kind === 'order';
const orderProposals = () => add.proposals.filter((p) => isOrder(itemOf(p.item_id)));

function sections() {
  const daily = add.items.filter((i) => !isOrder(i));
  const withProposals = new Set(add.proposals.map((p) => p.item_id));
  const open = daily.filter((i) => (i.status === 'pending' || i.status === 'processing') && !withProposals.has(i.id));
  return {
    proposals: add.proposals.filter((p) => !isOrder(itemOf(p.item_id))),
    todo: open.filter((i) => i.status === 'pending' && !i.recognize_requested_at),
    queued: open.filter((i) => i.status === 'processing' || i.recognize_requested_at),
    place: add.slots.filter((e) => e.stage === 'place'),
    done: daily.filter((i) => i.status === 'committed' && (add.history || isToday(i.processed_at))),
  };
}

function boxLine(item, p) {
  const inSlot = item.recovery && !item.recovery.bag;
  const hint = item.box_hint || '';
  if (inSlot) return hint ? `<p class="sm">${esc(t('add.box.after_place', {name: hint}))}</p>` : '';
  const other = (label) => `<button class="btn quiet" data-act="item-box-other" data-v="${item.id}">${icon('box')}${esc(t(label))}</button>`;
  // "Loose" (Piotr, 2026-11-19): no box now — approve, print the bag label, sort later.
  const loose = `<button class="btn quiet" data-act="item-loose" data-v="${item.id}">${esc(t('add.box.loose'))}</button>`;
  if (item.location_hint) {
    // The chosen place looks like a proposed one (owner, 2026-11-24): the box
    // drawn, its name large on the right — with the boxes it lies in.
    // The hint keeps the box's own code ("T09") also after the box went into
    // another one and its full code became "K03/T09".
    const chosen = state.snap.boxes.find((b) => b.code === item.location_hint)
      || state.snap.boxes.find((b) => b.code.split('/').pop() === item.location_hint);
    if (chosen) {
      const chain = [];
      for (let b = chosen; b; b = b.parent != null ? state.boxById.get(b.parent) : null) chain.unshift(b);
      const cell = chain.length > 1 && (chain[chain.length - 2].layout?.cells || []).length ? chain.pop() : null;
      const home = chain[chain.length - 1];
      const name = `${chain.map((b) => b.name).join(' → ')}${cell ? ` · ${t('add.box.slot', {slot: cell.name})}` : ''}`;
      return `<div class="pboxhint sug">${cell ? boxMini(home, cell.code, 'prop-box', item.id) : ''}<div class="pboxsug">
        <b class="pboxname">${esc(name)}</b>
        <span class="sm"><span class="src tst">${esc(t('add.box.chosen_badge'))}</span> ${esc(t('add.box.goes_to', {code: item.location_hint}))}</span>
        <div class="row wrap">${other('add.box.change')}${loose}</div>
      </div></div>`;
    }
    return `<div class="row wrap pboxhint"><span class="sm grow">${esc(t('add.box.goes_to', {code: item.location_hint}))}</span>${other('add.box.change')}${loose}</div>`;
  }
  if (add.looseItems.has(item.id)) {
    return `<div class="row wrap pboxhint"><span class="sm grow">${esc(t('add.box.stays_loose'))}</span>
      <button class="btn quiet" data-act="item-loose-undo" data-v="${item.id}">${esc(t('add.box.change'))}</button></div>`;
  }
  // The place is saved on the item, so a compartment is offered only when the item is one card.
  const alone = add.proposals.filter((x) => x.item_id === item.id).length === 1;
  // The inventory already keeps this thing somewhere: that place comes first,
  // whatever box the assistant proposed (Piotr, 2026-11-22) — as in Recovery.
  const have = alone && p?.slot_hint?.known ? p.slot_hint : null;
  if (have) {
    const home = rootBox(state.boxById.get(have.id));
    return `<div class="pboxhint sug">${home ? boxMini(home, have.code, 'prop-box', item.id) : ''}<div class="pboxsug">
      <b class="pboxname">${esc(have.box)}${have.slot ? ` · ${esc(t('add.box.slot', {slot: have.slot}))}` : ''}</b>
      <span class="sm"><span class="src tst">${esc(t('add.box.known_badge'))}</span> ${esc(t('add.box.same_here', {part: have.part}))}</span>
      <div class="row wrap">
        <button class="btn" data-act="prop-box" data-v="${item.id}" data-slot="${esc(have.code)}">${icon('box')}${esc(t('add.box.put'))}</button>${other('add.box.other')}${loose}</div>
    </div></div>`;
  }
  if (!hint) return `<div class="row wrap pboxhint"><span class="sm grow"></span>${other('add.box.other')}</div>`;
  const known = boxByName(hint);
  const slot = known && alone ? p?.slot_hint : null;
  // The box name large on the right, above its buttons (Piotr, 2026-11-22).
  return `<div class="pboxhint sug">${known ? boxMini(known, slot?.code, 'prop-box', item.id) : ''}<div class="pboxsug">
    <b class="pboxname">${esc(hint)}${slot ? ` · ${esc(t('add.box.slot', {slot: slot.slot}))}` : ''}${known ? '' : ` ${esc(t('add.box.new'))}`}</b>
    <span class="sm"><span class="src ai">${esc(t('add.box.assistant_badge'))}</span>${slot ? ` ${esc(slot.free ? t('add.box.slot_free') : t('add.box.same_here', {part: slot.part}))}` : ''}${p?.box_state === 'full' ? ` <b class="warn-t">${esc(t('add.box.full'))}</b>` : ''}</span>
    <div class="row wrap">
      <button class="btn" data-act="prop-box" data-v="${item.id}"${slot ? ` data-slot="${esc(slot.code)}"` : ''}>${icon('box')}${esc(t(known ? 'add.box.put' : 'add.box.create'))}</button>${other('add.box.other')}${loose}</div>
  </div></div>`;
}

/** The card's picture. An order line has no shot of its own: a click adds one
 (bench camera, this device, a file — as on a part card). Empty = a camera icon. */
function photoSlot(p, item, photo) {
  const inner = photo ? `<img src="${esc(photo)}" alt="" loading="lazy">` : `<span class="nophoto">${icon('camera')}</span>`;
  if (item.kind === 'order') {
    return `<button type="button" class="prop-photo" data-act="line-photo-src" data-v="${p.id}" title="${esc(t('add.line_photo'))}" aria-label="${esc(t('add.line_photo'))}">${inner}</button>`;
  }
  return `<button type="button" class="prop-photo" data-act="prop-edit" data-v="${p.id}" title="${esc(t('add.open_item'))}">${inner}</button>`;
}

function proposalCard(p) {
  const pay = p.payload || {};
  const item = itemOf(p.item_id) || {};
  const photo = p.photo_url ? small(p.photo_url, 480) : '';
  const merge = p.action === 'merge' && p.existing;
  const amount = pay.amount != null && !pay.instock_unknown
    ? qtyChip({k: pay.bucket ? 'approx' : 'exact', n: pay.amount}, false)
    : qtyChip({k: 'some'}, false);
  const r = item.recovery;
  const from = r ? `<p class="sm mut">${esc(r.bag ? t('add.rec_bag', {label: item.label || ''}) : t('add.rec_slot', {slot: item.location_hint || ''}))}</p>` : '';
  const rate = item.rating ? `<p class="row wrap sm">${rating(item.rating)}<span>${esc(item.rating.why || '')}</span>
      ${item.rating.project ? `<i class="mut">${esc(item.rating.project)}</i>` : ''}</p>` : '';
  const sel = add.sel === p.id ? ' sel' : '';
  return `<article class="prop card${sel}" data-act="prop-select" data-v="${p.id}">
    ${photoSlot(p, item, photo)}
    <div class="col grow" style="gap:8px">
      <div class="row wrap">
        ${tickBox('prop-tick', p.id, add.selP.has(p.id))}
        <span class="src ai">${esc(t('add.from_assistant'))}</span>
        ${pay.label || item.label ? `<span class="chip pt">${esc(pay.label || item.label)}</span>` : ''}
        ${merge ? `<span class="chip q-h">${esc(t('add.already_have', {name: p.existing.name}))}</span>` : `<span class="chip bx loose">${esc(t('add.new_part'))}</span>`}
        ${pay.needs_review ? `<span class="chip ck">${esc(t('chip.check'))}</span>` : ''}
        ${checkChip(p.check, pay.supplier)}
      </div>
      <h3 class="h3"><button type="button" class="plain linkish" data-act="prop-edit" data-v="${p.id}">${esc(pay.name || '')}</button></h3>
      <div class="row wrap">${amount}
        ${pay.category ? `<span class="chip q-h">${esc(t('add.category', {name: pay.category}))}${p.new_category ? ` ${esc(t('add.category_new'))}` : ''}</span>` : ''}
        ${pay.size_mm ? `<span class="chip" data-tip="${esc(t('add.size_tip'))}">${esc(t('add.size', {size: pay.size_mm}))}</span>` : ''}
        ${p.location ? `<span class="chip bx">${esc(p.location)}</span>` : ''}</div>
      ${from}${rate}${orderLine(pay, item, p.id)}${item.kind === 'order' ? '' : boxLine(item, p)}
      ${pay.description ? `<p class="sm mut clamp">${esc(pay.description)}</p>` : ''}
      ${item.measurement && Object.keys(item.measurement).length ? `<p class="sm mono">⚡ ${esc(item.measurement.summary || '')}</p>` : ''}
      ${sourceLine(pay.source)}
      ${pay.note ? `<p class="sm"><span class="src ai">${esc(t('add.assistant_note'))}</span> ${esc(pay.note)}</p>` : ''}
      ${item.kind === 'order' && item.delivery !== 'arrived' ? `<p class="sm mut">${esc(t('add.order.wait_arrival'))}</p>` : ''}
      <div class="row wrap">
        <button class="btn pri" data-act="prop-approve" data-v="${p.id}"${lockedOrder(item)}>${icon('check')}${esc(t('add.approve'))}</button>
        <button class="btn" data-act="prop-approve-print" data-v="${p.id}"${lockedOrder(item)}>${icon('check')}${esc(t('add.approve_print'))}</button>
        <button class="btn" data-act="prop-edit" data-v="${p.id}">${icon('edit')}${esc(t('add.edit'))}</button>
        ${item.kind === 'order' ? '' : `<button class="btn" data-act="prop-measure" data-v="${p.item_id}">⚡ ${esc(t(item.measurement && Object.keys(item.measurement).length ? 'add.measured' : 'add.measure'))}</button>`}
        <button class="btn quiet" data-act="prop-reject" data-v="${p.id}">${esc(t('add.reject'))}</button>
      </div>
    </div></article>`;
}

/** What the assistant read on the product page and will save with the part. */
function sourceLine(src) {
  if (!src || !(src.product_url || src.picture_url || (src.parameters || []).length)) return '';
  const params = src.parameters || [];
  const bits = [];
  if (params.length) bits.push(t('add.source.params', {n: params.length}));
  if (src.picture_url) bits.push(t('add.source.picture'));
  const tip = params.map((x) => `${x.name}: ${x.value}`).join('\n');
  return `<p class="sm"${tip ? ` title="${esc(tip)}"` : ''}><span class="src ai">${esc(t('add.source'))}</span> ${esc(bits.join(' · '))}
    ${src.product_url ? `<a href="${esc(src.product_url)}" target="_blank" rel="noopener">${esc(src.supplier || t('add.source.page'))}</a>` : ''}
    ${params.length ? `<span class="mut">${esc(params.slice(0, 4).map((x) => `${x.name}: ${x.value}`).join(' · '))}${params.length > 4 ? ' …' : ''}</span>` : ''}</p>`;
}

/** What the supplier catalogue said about an order line (ADR-042). */
function checkChip(check, shop) {
  if (!check) return '';
  if (check.status === 'ok') return `<span class="chip q-h">${icon('check')}${esc(t('add.order.check_ok', {shop: shop || ''}))}</span>`;
  if (check.status === 'mismatch') return `<span class="chip ck">${esc(t('add.order.check_mismatch', {mpn: check.catalog_mpn || '?'}))}</span>`;
  if (check.status === 'not_found') return `<span class="chip ck">${esc(t('add.order.check_missing', {shop: shop || ''}))}</span>`;
  return '';
}

/** Shop, its number, price and the document an order line came from. */
function orderLine(pay, item, id) {
  if (item.kind !== 'order') return '';
  const shop = [pay.supplier, pay.supplier_part_number].filter(Boolean).join(' ');
  // Unit prices of small parts are fractions of a cent: no rounding to 2 places.
  const price = pay.price != null
    ? `${number(pay.price, {maximumFractionDigits: 5})} ${pay.currency || ''}`.trim() : '';
  const bits = [shop, pay.mpn && pay.mpn !== pay.name ? pay.mpn : '', [pay.mount, pay.package].filter(Boolean).join(' '), price].filter(Boolean);
  const doc = item.document_url
    ? ` · <a href="${esc(item.document_url)}" target="_blank" rel="noopener">${esc(t('add.order.document'))}</a>` : '';
  const known = boxByName(pay.box_hint);
  const other = (label) => `<button class="btn quiet" data-act="prop-line-other" data-v="${id}">${icon('box')}${esc(t(label))}</button>`;
  const loose = `<button class="btn quiet" data-act="line-loose" data-v="${id}">${esc(t('add.box.loose'))}</button>`;
  const box = pay.location
    ? `<div class="row wrap pboxhint"><span class="sm grow">${esc(t('add.box.goes_to', {code: pay.location}))}</span>${other('add.box.change')}${loose}</div>`
    : add.looseLines.has(id)
      ? `<div class="row wrap pboxhint"><span class="sm grow">${esc(t('add.box.stays_loose'))}</span>
        <button class="btn quiet" data-act="line-loose-undo" data-v="${id}">${esc(t('add.box.change'))}</button></div>`
      : `<div class="row wrap pboxhint"><span class="sm grow">${pay.box_hint ? esc(t(known ? 'add.box.suggest' : 'add.box.suggest_new', {name: pay.box_hint})) : ''}</span>
      ${pay.box_hint ? `<button class="btn" data-act="prop-line-box" data-v="${id}">${icon('box')}${esc(t(known ? 'add.box.put' : 'add.box.create'))}</button>` : ''}${other('add.box.other')}${pay.box_hint ? loose : ''}</div>`;
  return `<p class="sm mut">${esc(bits.join(' · '))}${doc}</p>${box}`;
}

function itemTitle(item) {
  const r = item.recovery;
  if (r) return `${item.location_hint || ''} · ${r.name || t('add.rec_piece')}${r.uncertain ? ' (?)' : ''}`;
  if (item.kind === 'order') return t('add.order.title', {name: item.order_name || item.document_name || ''});
  if (item.kind !== 'photo') return (item.payload_text || '').split('\n')[0].slice(0, 60);
  return '';
}

function queueRow(item, ticks = false) {
  const asked = Boolean(item.recognize_requested_at) || item.status === 'processing';
  const photo = item.photo_url ? small(item.photo_url) : '';
  const when = asked ? t('add.queue.asked_at', {at: timeLabel(item.recognize_requested_at)}) : timeLabel(item.created_at);
  const title = itemTitle(item);
  return `<div class="qrow">${ticks ? tickBox('q-tick', item.id, add.selQ.has(item.id)) : ''}
    <button class="qopen" data-act="thing-open" data-v="${item.id}" aria-label="${esc(t('add.queue.open'))}">${photo ? thumb(photo) : `<span class="th none txt">${esc(t(item.kind === 'order' ? 'add.queue.order' : 'add.queue.text'))}</span>`}</button>
    <button class="qopen col grow" data-act="thing-open" data-v="${item.id}" style="gap:4px">
      <div class="row wrap">${item.label ? `<span class="chip pt">${esc(item.label)}</span>` : ''}
        ${item.location_hint && !item.recovery ? `<span class="chip bx">${esc(item.location_hint)}</span>` : ''}
        ${item.qty ? qtyChip({k: 'exact', n: item.qty}, false) : ''}</div>
      ${title ? `<span class="sm"><b>${esc(title)}</b></span>` : ''}
      ${item.payload_text && item.kind === 'photo' ? `<span class="sm">${esc(item.payload_text)}</span>` : ''}
      <span class="sm mut">${esc([when, item.note].filter(Boolean).join(' · '))}${item.shots?.length > 1 ? ` · ${esc(t('thing.shots', {n: item.shots.length}))}` : ''}${item.measurement && Object.keys(item.measurement).length ? ' · ⚡' : ''}</span>
    </button>
    ${item.status === 'processing' ? '' : `<button class="btn${asked ? ' on' : ''}" data-act="item-recognize" data-v="${item.id}" aria-pressed="${asked}">${icon('spark')}${esc(t(asked ? 'add.queue.asked_btn' : 'add.queue.ask'))}</button>`}
    <button class="btn quiet icon" data-act="item-delete" data-v="${item.id}" aria-label="${esc(t('add.queue.remove'))}" title="${esc(t('add.queue.remove'))}">${icon('trash')}</button>
  </div>`;
}

function waitingRow(w) {
  return `<div class="qrow">
    <span class="th none txt">${esc(t('out.tag'))}</span>
    <div class="col grow" style="gap:4px"><b class="sm">${esc(t('out.title'))}</b><span class="sm mut">${esc(t('out.number_later'))}</span>
      <span class="sm ${w.blocked ? 'vt' : 'mut'}">${esc(w.blocked ? t('out.blocked', {why: w.note || ''}) : t('out.will_send'))}</span></div>
    ${w.blocked
      ? `<button class="btn" data-act="outbox-drop" data-v="${w.id}">${icon('trash')}${esc(t('out.drop'))}</button>`
      : `<button class="btn" data-act="outbox-retry">${esc(t('out.retry'))}</button>`}
  </div>`;
}

/** Approving an order line waits for the parcel (ADR-042). */
function lockedOrder(item) {
  return item?.kind === 'order' && item.delivery !== 'arrived' ? ' disabled' : '';
}

function assistantSig(raw) {
  try {
    const a = JSON.parse(raw);
    return a ? JSON.stringify([a.busy, a.next?.recognize, a.runs?.[0]?.id, a.runs?.[0]?.state]) : '';
  } catch { return ''; }
}

/** What the assistant is doing now — so a waiting row does not look forgotten. */
function assistantLine() {
  const a = add.assistant;
  if (!a) return t('add.queued.hint');
  const run = (a.runs || []).find((r) => r.kind === 'recognize');
  if (a.busy && (a.busy.kind || 'recognize') === 'recognize') {
    return t('add.assistant.busy', {at: timeLabel(a.busy.started_at || run?.started_at)});
  }
  if (run && run.state === 'running') return t('add.assistant.busy', {at: timeLabel(run.started_at)});
  if (a.paused) return t('add.assistant.paused');
  const parts = [];
  if (run?.finished_at) parts.push(t(run.state === 'done' ? 'add.assistant.last' : 'add.assistant.last_failed', {at: timeLabel(run.finished_at)}));
  if (a.next?.recognize) parts.push(t('add.assistant.next', {at: timeLabel(a.next.recognize)}));
  return parts.join(' · ') || t('add.queued.hint');
}

const lineText = (p) => {
  const pay = p.payload || {};
  return fold([pay.name, pay.supplier_part_number, pay.mpn, pay.label, pay.category, pay.box_hint].join(' '));
};

/** One order document: its parcel state, its lines. */
function orderGroup(item) {
  const lines = add.proposals.filter((p) => p.item_id === item.id);
  const find = fold(add.orderFind.trim());
  const shown = find ? lines.filter((p) => lineText(p).includes(find)) : lines;
  const arrived = item.delivery === 'arrived';
  const open = find || add.openOrders.has(item.id);
  const asked = !lines.length && (item.recognize_requested_at || item.status === 'processing');
  const done = item.status === 'committed';
  const state = done ? t('add.order.done')
    : asked ? assistantLine()
      : !lines.length ? (item.note || t('add.order.not_asked')) : '';
  return `<section class="card col" id="order-${item.id}" style="gap:10px;padding:12px">
    <div class="row wrap" style="gap:8px">
      <span class="chip ${arrived ? 'q-h' : 'ck'}">${esc(t(arrived ? 'add.order.arrived' : 'add.order.in_transit'))}</span>
      <a class="grow plain" href="#/add/orders/${item.id}"><b>${esc(item.order_name || item.document_name || '')}</b>${item.order_name ? ` <span class="sm mut">${esc(item.document_name || '')}</span>` : ''}</a>
      <button class="btn quiet" data-act="order-name" data-v="${item.id}">${icon('edit')}${esc(t(item.order_name ? 'add.order.rename' : 'add.order.name_btn'))}</button>
      ${item.order_ref ? `<span class="chip no">${esc(item.order_ref)}</span>` : ''}
      <span class="sm mut">${esc(timeLabel(item.created_at))}</span>
      ${item.document_url ? `<a class="btn quiet" href="${esc(item.document_url)}" target="_blank" rel="noopener">${icon('file')}${esc(t('add.order.document'))}</a>` : ''}
    </div>
    ${state ? `<p class="sm ${item.note ? 'vt' : 'mut'}">${esc(state)}</p>` : ''}
    ${item.note && lines.length ? `<p class="sm vt">${esc(item.note)}</p>` : ''}
    <div class="row wrap">
      ${done ? '' : `<button class="btn${arrived ? '' : ' pri'}" data-act="order-delivery" data-v="${item.id}" data-to="${arrived ? 'in_transit' : 'arrived'}">${esc(t(arrived ? 'add.order.mark_transit' : 'add.order.mark_arrived'))}</button>`}
      ${lines.length ? `<button class="btn" data-act="order-toggle" data-v="${item.id}">${esc(t(open ? 'add.hide' : 'add.order.show_lines', {n: lines.length}))}</button>` : ''}
      ${lines.length > 1 && arrived ? `<button class="btn" data-act="order-approve-all" data-v="${item.id}">${icon('check')}${esc(t('add.approve_all', {n: lines.length}))}</button>` : ''}
      ${!lines.length && !done && !asked ? `<button class="btn" data-act="item-recognize" data-v="${item.id}">${icon('spark')}${esc(t('add.queue.ask'))}</button>` : ''}
      ${done ? '' : `<button class="btn quiet icon" data-act="item-delete" data-v="${item.id}" aria-label="${esc(t('add.queue.remove'))}" title="${esc(t('add.queue.remove'))}">${icon('trash')}</button>`}
    </div>
    ${open && lines.length ? (shown.map(proposalCard).join('') || `<p class="sm mut">${esc(t('add.order.no_match'))}</p>`) : ''}
  </section>`;
}

function orderList() {
  const orders = add.items.filter((i) => isOrder(i) && (i.status !== 'committed' || isToday(i.processed_at) || add.history))
    .sort((a, b) => b.id - a.id);
  return orders.length ? orders.map(orderGroup).join('') : `<div class="empty col" style="gap:6px"><b>${esc(t('add.order.empty_title'))}</b><span class="sm mut">${esc(t('add.order.empty_body'))}</span></div>`;
}

function ordersView() {
  const lines = orderProposals().length;
  return `<div class="ways">${orderWay()}</div>
    ${lines > 6 ? `<input class="inp" type="search" id="order-find" aria-label="${esc(t('add.order.find'))}" value="${esc(add.orderFind)}" placeholder="${esc(t('add.order.find'))}">` : ''}
    <div class="col" id="order-list" style="gap:inherit">${orderList()}</div>`;
}

let orderFindTimer = 0;

/** Typing in the order filter: only the list below is redrawn, a moment
 * after the last key — the field (focus, cursor, phone keyboard) is never
 * touched, so typing stays smooth with hundreds of lines. */
export function onOrderFind(value) {
  add.orderFind = value;
  clearTimeout(orderFindTimer);
  orderFindTimer = setTimeout(() => {
    const list = document.getElementById('order-list');
    if (list) list.innerHTML = orderList(); else hooks.render();
  }, 120);
}

function orderWay() {
  return `<label class="way">${icon('file')}<b>${esc(t('add.way.order'))}</b><span class="sm mut">${esc(t('add.way.order_hint'))}</span>
    <input type="file" accept="application/pdf,image/*" multiple data-upload="intake-order" hidden></label>`;
}

/** #/add/orders and #/add/orders/123 — the Orders tab, and one order opened. */
function orderRoute() {
  const m = location.hash.match(/^#\/add\/orders(?:\/(\d+))?/);
  return m ? {id: m[1] ? Number(m[1]) : null} : null;
}

function tabs() {
  const n = orderProposals().length;
  const waiting = add.items.filter((i) => isOrder(i) && i.status === 'pending').length;
  const on = orderRoute() ? 'orders' : 'daily';
  return `<div class="seg"><a href="#/add" role="button" class="${on === 'daily' ? 'on' : ''}">${esc(t('add.tab.daily'))}</a>
    <a href="#/add/orders" role="button" class="${on === 'orders' ? 'on' : ''}">${esc(t('add.tab.orders', {n: n || waiting}))}</a></div>`;
}

function phoneWay() {
  const body = `${icon('camera')}<b>${esc(t('add.way.photo'))}</b><span class="sm mut">${esc(t(preciseCamera() ? 'add.way.photo_precise' : 'add.way.photo_hint'))}</span>`;
  return preciseCamera()
    ? `<button class="way" data-act="phone-cam">${body}</button>`
    : `<label class="way">${body}<input type="file" accept="image/*" capture="environment" data-upload="intake-photo" hidden></label>`;
}

export function addView() {
  if (!add.loaded) {
    loadAdd();
    return `${loading()}`;
  }
  const s = sections();
  const groups = new Set(s.proposals.map((p) => p.item_id));
  const checking = add.slots.filter((e) => e.stage === 'check').length;
  const todoCount = s.todo.length + outbox.waiting.length;
  const empty = !s.proposals.length && !todoCount && !s.queued.length && !s.place.length;
  const box = (rows) => `<div class="card col" style="gap:4px;padding:8px">${rows}</div>`;
  const head = `<div class="col" style="gap:6px"><span class="lbl">${esc(t('nav.add_queue'))}</span>
      <h1 class="h1">${esc(t('add.title'))}</h1></div>
    ${add.error ? `<div class="empty">${esc(t('state.error', {msg: add.error}))}</div>` : ''}
    ${tabs()}`;
  const route = orderRoute();
  if (route) {
    if (route.id && add.routed !== route.id) {
      // A link to one order: open its lines and bring it into view, once.
      add.routed = route.id;
      add.openOrders.add(route.id);
      setTimeout(() => document.getElementById(`order-${route.id}`)?.scrollIntoView({block: 'start'}), 0);
    }
    return head + ordersView();
  }
  return `${head}
    <div class="ways">
      ${phoneWay()}
      <label class="way">${icon('file')}<b>${esc(t('add.way.gallery'))}</b><span class="sm mut">${esc(t('add.way.gallery_hint'))}</span>
        <input type="file" accept="image/*" multiple data-upload="intake-gallery" hidden></label>
      <button class="way" data-act="vf-add">${icon('chip')}<b>${esc(t('add.way.bench'))}</b><span class="sm mut">${esc(t('add.way.bench_hint'))}</span></button>
      <button class="way" data-act="add-text">${icon('edit')}<b>${esc(t('add.way.text'))}</b><span class="sm mut">${esc(t('add.way.text_hint'))}</span></button>
      <a class="way pri" href="#/add/manual">${icon('plus')}<b>${esc(t('add.way.manual'))}</b><span class="sm mut">${esc(t('add.way.manual_hint'))}</span></a>
    </div>
    ${empty ? '' : `<div class="qstrip" aria-label="${esc(t('add.strip.title'))}">
      <span class="lbl">${esc(t('add.strip.title'))}</span>
      <span class="qs"><span class="st busy"></span>${esc(t('add.strip.recognizing'))} <b>${number(s.queued.length)}</b></span>
      <span class="qs"><span class="dia"></span>${esc(t('add.strip.ready'))} <b>${number(s.proposals.length)}</b></span>
      <span class="qs"><span class="ring"></span>${esc(t('add.strip.phone'))} <b>${number(outbox.waiting.length)}</b></span>
      <span class="qs"><span class="ring dashed"></span>${esc(t('add.strip.waiting'))} <b>${number(s.todo.length)}</b></span></div>`}
    ${empty ? `<div class="empty col" style="gap:6px"><b>${esc(t('add.empty_title'))}</b><span class="sm mut">${esc(t('add.empty_body'))}</span></div>` : ''}
    ${s.proposals.length ? `<section class="col" style="gap:12px">
      <div class="row wrap" style="justify-content:space-between">
        <h2 class="h2">${esc(t('add.sec.approve', {n: s.proposals.length}))}</h2>
        <span class="row wrap">
          <button class="btn" data-act="prop-places" data-tip="${esc(t('add.places.tip'))}">${icon('box')}${esc(t('add.places.btn'))}</button>
          ${s.proposals.length > 1 ? `<button class="btn" data-act="prop-approve-all">${icon('check')}${esc(t('add.approve_all', {n: s.proposals.length}))}</button>` : ''}
        </span>
      </div>
      <p class="sm mut kbdhint">${esc(t('add.keys'))}</p>
      ${s.proposals.length > 1 ? bulkBar(add.selP, s.proposals.map((p) => p.id), 'prop-tick-all', (n) => `
        <button class="btn pri" data-act="prop-approve-sel">${icon('check')}${esc(t('add.approve_sel', {n}))}</button>
        <button class="btn" data-act="prop-reject-sel">${esc(t('add.reject_sel', {n}))}</button>`, t('add.bulk_hint'), 'prop-tick-none') : ''}
      ${s.proposals.map(proposalCard).join('')}
    </section>` : ''}
    ${add.used.length ? `<p class="sm mut">${esc(t('add.slots_line', {used: add.used.length, check: checking, place: s.place.length, next: add.slotSuggestion || '—'}))}</p>` : ''}
    ${todoCount ? `<section class="col" style="gap:8px">
      <h2 class="h2">${esc(t('add.sec.todo', {n: todoCount}))}</h2>
      <p class="sm mut">${esc(t('add.queue.hint'))}</p>
      ${s.todo.length > 1 ? bulkBar(add.selQ, s.todo.map((i) => i.id), 'q-tick-all', (n) => `
        <button class="btn" data-act="q-recognize-sel">${icon('spark')}${esc(t('add.recognize_sel', {n}))}</button>
        <button class="btn quiet" data-act="q-delete-sel">${icon('trash')}${esc(t('add.delete_sel', {n}))}</button>`, t('add.bulk_q_hint'), 'q-tick-none') : ''}
      ${box(outbox.waiting.map(waitingRow).join('') + s.todo.map((i) => queueRow(i, s.todo.length > 1)).join(''))}</section>` : ''}
    ${s.queued.length ? `<section class="col" style="gap:8px">
      <h2 class="h2">${esc(t('add.sec.queued', {n: s.queued.length}))}</h2>
      <button class="card row toggle" data-act="queued-toggle"><span class="ring"></span>
        <span class="col grow" style="gap:2px"><b>${esc(t('add.queued.count', {n: s.queued.length}))}</b><span class="sm mut">${esc(assistantLine())}</span></span>
        <span class="btn quiet">${esc(t(add.queuedOpen ? 'add.hide' : 'add.show'))}</span></button>
      ${add.queuedOpen ? box(s.queued.map((i) => queueRow(i)).join('')) : ''}</section>` : ''}
    ${s.done.length || add.history ? `<section class="col" style="gap:8px">
      <button class="card row toggle" data-act="done-toggle"><b class="grow">${esc(t(add.history ? 'add.sec.history' : 'add.sec.done', {n: s.done.length}))}</b>
        <span class="btn quiet">${esc(t(add.doneOpen ? 'add.hide' : 'add.show'))}</span></button>
      ${add.doneOpen ? box(`${s.done.flatMap((i) => (i.created_parts || [])
        .map((r) => (r.part_id
          ? `<a class="qrow" href="#/part/${r.part_id}" data-act="part-peek" data-v="${r.part_id}">${icon('check')}<span class="grow">${esc(r.name || '')}</span><span class="chip no">#${r.part_id}</span></a>`
          : `<div class="qrow">${icon('check')}<span class="grow">${esc(r.name || '')}</span></div>`))).join('') || `<p class="mut sm" style="padding:8px">${esc(t('add.done_empty'))}</p>`}
        ${add.history ? '' : `<button class="btn quiet" data-act="add-history">${esc(t('add.history'))}</button>`}`) : ''}</section>` : ''}`;
}

/* --- manual add ---------------------------------------------------------- */

function readForm() {
  const form = document.querySelector('form[data-form="manual"]');
  if (!form) return;
  const data = new FormData(form);
  for (const key of Object.keys(EMPTY_FIELDS)) if (data.has(key)) manual.fields[key] = String(data.get(key));
  if (data.has('n')) manual.qty.n = data.get('n') === '' ? '' : Number(data.get('n'));
  if (form.querySelector('[name=label]')) manual.label = data.get('label') === 'on';
  const q = document.getElementById('what');
  if (q) manual.q = q.value;
}

function localHits(q) {
  const tokens = fold(q).split(/\s+/).filter(Boolean);
  if (!tokens.length || !state.snap) return [];
  const label = q.trim().toUpperCase();
  if (/^P\d+$/.test(label)) return state.snap.parts.filter((p) => (p.lbl || []).includes(label)).slice(0, 5);
  return state.snap.parts
    .filter((p) => tokens.every((tok) => state.hay.get(p.id)?.[0].includes(tok)))
    .sort((a, b) => a.name.length - b.name.length)
    .slice(0, 5);
}

function supplierRow(hit, i) {
  const on = manual.chosen?.kind === 'supplier' && manual.chosen.hit === hit;
  return `<button class="hit${on ? ' on' : ''}" data-act="manual-supplier" data-v="${i}">
    ${hit.image ? `<span class="th sm"><img src="${esc(hit.image)}" alt="" loading="lazy" referrerpolicy="no-referrer"></span>` : '<span class="th sm none"></span>'}
    <span class="col grow" style="gap:2px"><b>${esc(hit.mpn || hit.name)}${hit.manufacturer ? ` · ${esc(hit.manufacturer)}` : ''}</b>
      <span class="sm mut clamp1">${esc(hit.description)}</span></span>
    <span class="src">${esc(hit.supplier_name)}</span></button>`;
}

function hitsHtml() {
  const q = manual.q.trim();
  if (!q) return `<p class="sm mut">${esc(t('manual.what_hint'))}</p>`;
  const local = localHits(q);
  const sup = manual.supAsked === q ? manual.supHits : [];
  const errors = manual.supAsked === q ? manual.supErrors : [];
  return `${local.length ? `<span class="lbl">${esc(t('manual.in_inventory', {n: local.length}))}</span>
      <div class="col" style="gap:6px">${local.map((p) => `<div class="row wrap hitrow">${partRow(p)}
        <button class="btn" data-act="manual-existing" data-v="${p.id}">${icon('plus')}${esc(t('manual.add_to_this'))}</button></div>`).join('')}</div>
      <p class="sm mut">${esc(t('manual.same_part_hint'))}</p>` : ''}
    <div class="row wrap" style="justify-content:space-between"><span class="lbl">${esc(t('manual.from_suppliers'))}</span>
      ${manual.supAsked === q ? '' : `<button class="btn ghost" data-act="manual-search">${icon('search')}${esc(t('manual.search_suppliers'))}</button>`}</div>
    ${manual.supLoading ? `${loading(1)}` : ''}
    <div class="col" style="gap:6px">${sup.map(supplierRow).join('')}</div>
    ${manual.supAsked === q && !manual.supLoading && !sup.length ? `<p class="sm mut">${esc(t('manual.no_supplier_hits'))}</p>` : ''}
    ${errors.map((e) => `<p class="sm vt">${esc(t('manual.supplier_failed', {name: e.name, error: e.error}))}</p>`).join('')}`;
}

function categoryOptions(selected) {
  const path = (c) => {
    const names = [];
    for (let cat = c; cat; cat = state.catById.get(cat.parent)) names.unshift(cat.name);
    return names.join(' › ');
  };
  // With a section chosen only its categories are offered (ADR-044).
  const section = manual.fields.section;
  const all = state.snap.categories.filter((c) => section === '' || String(c.sec) === String(section))
    .map((c) => [c.id, path(c)]).sort((a, b) => a[1].localeCompare(b[1]));
  return `<option value="">${esc(t('manual.category_assistant'))}</option>`
    + all.map(([id, name]) => `<option value="${id}"${String(id) === String(selected) ? ' selected' : ''}>${esc(name)}</option>`).join('');
}

/** The section the thing belongs to ("Drony FPV") — chosen by the person, or
 * left to the assistant. Nothing to choose on an inventory with one section. */
function sectionField() {
  if (invSections().length < 2) return '';
  return `<label class="fld"><span>${esc(t('field.section'))}</span><select class="inp" name="section">
      <option value="">${esc(t('manual.category_assistant'))}</option>
      ${invSections().map((s) => `<option value="${s.id}"${String(s.id) === String(manual.fields.section) ? ' selected' : ''}>${esc(s.name)}</option>`).join('')}</select></label>`;
}

/** Box where most parts of this category already lie — the mock-up's hint. */
function suggestedBox(categoryId) {
  if (!categoryId || !state.snap) return null;
  const counts = new Map();
  for (const p of state.snap.parts) {
    if (String(p.cat) !== String(categoryId)) continue;
    for (const l of p.locs) {
      const box = state.boxById.get(l.box);
      if (box && !box.recovery) counts.set(l.box, (counts.get(l.box) || 0) + 1);
    }
  }
  const best = [...counts.entries()].sort((a, b) => b[1] - a[1])[0];
  return best ? state.boxById.get(best[0]) : null;
}

function boxChoices() {
  const chosen = manual.box != null ? state.boxById.get(manual.box) : null;
  const suggestion = chosen ? null : suggestedBox(manual.fields.category);
  return `${boxField({box: chosen, pick: 'manual-pick', clear: 'manual-box', v: ''})}
    ${suggestion ? `<div class="row wrap"><button type="button" class="btn quiet" data-act="manual-box" data-v="${suggestion.id}">${esc(t('boxf.suggested', {code: suggestion.code}))}</button></div>` : ''}`;
}

function qtyEditor() {
  const seg = ['exact', 'approx', 'some'].map((k) => `<button type="button" data-act="manual-qkind" data-v="${k}" class="${manual.qty.kind === k ? 'on' : ''}">${esc(t(`card.q.${k}`))}</button>`).join('');
  const steps = manual.qty.kind === 'approx' ? [10, 50, 100, 200] : [1, 5, 10, 50];
  return `<div class="seg">${seg}</div>
    ${manual.qty.kind === 'some' ? `<p class="sm mut">${esc(t('manual.some_hint'))}</p>` : `<div class="row wrap">
      <button type="button" class="btn icon" data-act="manual-step" data-v="-1" aria-label="-1">${icon('minus')}</button>
      <input class="inp num" name="n" type="number" min="0" step="1" inputmode="numeric" value="${esc(manual.qty.n)}" aria-label="${esc(t('card.quantity'))}">
      <button type="button" class="btn icon" data-act="manual-step" data-v="1" aria-label="+1">${icon('plus')}</button>
      ${steps.map((s) => `<button type="button" class="btn quiet" data-act="manual-${manual.qty.kind === 'approx' ? 'set' : 'step'}" data-v="${s}">${manual.qty.kind === 'approx' ? `~${s}` : `+${s}`}</button>`).join('')}
    </div>`}`;
}

function field(name, label, type = 'text') {
  const value = manual.fields[name] ?? '';
  return type === 'area'
    ? `<label class="fld"><span>${esc(label)}</span><textarea class="inp" name="${name}" rows="2">${esc(value)}</textarea></label>`
    : `<label class="fld"><span>${esc(label)}</span><input class="inp" name="${name}" value="${esc(value)}"></label>`;
}

function doneView() {
  const done = manual.done;
  if (done.review) {
    return `<div class="done card col">
      <span class="dia big-dia amber"></span>
      <h1 class="h1">${esc(t('manual.sent'))}</h1>
      <p>${esc(t('manual.sent_body', {label: done.review.label}))}</p>
      <p class="sm mut">${esc(t('manual.sent_hint'))}</p>
      <div class="row wrap">
        <a class="btn" href="#/add">${esc(t('manual.go_review'))}</a>
        <button class="btn pri" data-act="manual-next">${icon('plus')}${esc(t('manual.add_next'))}</button>
      </div></div>`;
  }
  const card = done.card;
  const stock = (card.stock || []).find((s) => !done.label || s.label === done.label) || card.stock?.[0];
  const where = stock?.code || t('box.loose');
  return `<div class="done card col">
      <span class="dia big-dia"></span>
      <h1 class="h1">${esc(t(done.merged ? 'manual.done_merged' : 'manual.done'))}</h1>
      <p>${esc(t(done.label ? 'manual.done_where_label' : 'manual.done_where', {name: card.name, box: where, label: done.label}))}</p>
      ${done.warnings?.length ? done.warnings.map((w) => `<p class="sm vt">${esc(w)}</p>`).join('') : ''}
      ${partRow(card.row)}
      <div class="row wrap">
        <a class="btn" href="#/part/${card.id}">${esc(t('manual.open_card'))}</a>
        <button class="btn pri" data-act="manual-next">${icon('plus')}${esc(t('manual.add_next'))}</button>
      </div></div>`;
}

function photosBlock() {
  return `<section class="card col" style="gap:10px"><span class="lbl">${esc(t('manual.step.photos'))}</span>
    <p class="sm mut">${esc(t('manual.photos_hint'))}</p>
    <div class="strip row wrap">${manual.photos.map((p, i) => `<span class="shot">${`<span class="th lg"><img src="${esc(p.url)}" alt=""></span>`}
      <button type="button" class="btn quiet icon" data-act="manual-photo-del" data-v="${i}" aria-label="${esc(t('card.photo_remove'))}">${icon('close')}</button></span>`).join('')}
      <label class="btn">${icon('camera')}${esc(t('manual.photo_camera'))}
        <input type="file" accept="image/*" capture="environment" data-upload="manual-photo" hidden></label>
      <label class="btn ghost">${icon('file')}${esc(t('manual.photo_files'))}
        <input type="file" accept="image/*" multiple data-upload="manual-photo" hidden></label></div></section>`;
}

/** The phone wizard's screens: a part you already have skips the details. */
function phoneSteps() {
  return manual.chosen?.kind === 'existing' ? ['what', 'qty', 'where', 'check'] : ['what', 'qty', 'where', 'details', 'check'];
}

/** "Everything right?" — the phone's last screen, each line with a way back. */
function checkStep(existing, box) {
  const steps = phoneSteps();
  const line = (key, label, value) => `<div class="row checkline"><span class="col grow" style="gap:2px"><span class="lbl">${esc(label)}</span><b>${value}</b></span>
      <button type="button" class="btn quiet" data-act="manual-go" data-v="${steps.indexOf(key)}">${esc(t('manual.change'))}</button></div>`;
  const qty = manual.qty.kind === 'some' ? qtyChip({k: 'some'}) : qtyChip({k: manual.qty.kind, n: Number(manual.qty.n) || 0});
  const where = `${box ? `<span class="chip bx">${esc(box.code)}</span>` : `<span class="chip bx loose">${esc(t('box.loose'))}</span>`}${manual.label && manual.nextLabel ? ` <span class="chip pt">${esc(manual.nextLabel)}</span>` : ''}`;
  const cat = [manual.fields.section ? invSections().find((s) => String(s.id) === String(manual.fields.section))?.name : '',
    manual.fields.category ? state.catById.get(Number(manual.fields.category))?.name : ''].filter(Boolean).join(' › ');
  const extra = [manual.fields.manufacturer, manual.fields.mpn, manual.fields.package, manual.photos.length ? t('manual.photos_n', {n: manual.photos.length}) : '']
    .filter(Boolean).join(' · ');
  return `<section class="card col" style="gap:4px"><span class="lbl">${esc(t('manual.check_title'))}</span>
      ${line('what', t('manual.step.what'), esc(existing ? existing.name : manual.fields.name || manual.q || '—') + (cat ? ` <span class="sm mut">${esc(cat)}</span>` : ''))}
      ${line('qty', t('manual.step.qty'), qty)}
      ${line('where', t('manual.step.where'), where)}
      ${existing ? '' : line('details', t('manual.step.details'), esc(extra || t('manual.nothing_more')))}
      <p class="sm mut">${esc(t(existing ? 'manual.check_existing' : 'manual.check_hint'))}</p></section>`;
}

export function manualView() {
  if (!state.snap) return `${loading()}`;
  if (manual.done) return doneView();
  if (!manual.nextLabel) loadNextLabel();
  const existing = manual.chosen?.kind === 'existing' ? state.byId.get(manual.chosen.id) : null;
  const chosenHit = manual.chosen?.kind === 'supplier' ? manual.chosen.hit : null;
  const box = manual.box != null ? state.boxById.get(manual.box) : null;

  const what = existing
    ? `<div class="row wrap">${partRow(existing)}<button type="button" class="btn quiet" data-act="manual-unchoose">${esc(t('manual.other_part'))}</button></div>`
    : `<label class="search big">${icon('search')}<input id="what" value="${esc(manual.q)}" placeholder="${esc(t('manual.what_placeholder'))}" autocomplete="off"></label>
       ${chosenHit ? `<p class="row wrap sm"><span class="dia t"></span>${esc(t('manual.from_catalogue', {name: chosenHit.supplier_name, mpn: chosenHit.mpn || chosenHit.name}))}
         <button type="button" class="btn quiet" data-act="manual-unchoose">${esc(t('manual.other_result'))}</button></p>` : ''}
       <div class="col" id="hits" style="gap:8px">${hitsHtml()}</div>
       ${sectionField() ? field('name', t('field.name')) : ''}
       <div class="two">${sectionField() || field('name', t('field.name'))}
         <label class="fld"><span>${esc(t('field.category'))}</span><select class="inp" name="category">${categoryOptions(manual.fields.category)}</select></label></div>`;

  const details = existing ? '' : `<section class="card col" style="gap:12px"><span class="lbl">${esc(t('manual.step.details'))}</span>
      <div class="two">${field('manufacturer', t('card.manufacturer'))}${field('mpn', t('card.mpn'))}</div>
      ${field('package', t('card.package'))}
      <label class="fld"><span>${esc(t('card.mount'))}</span><select class="inp" name="mount">${['', 'SMD', 'THT', 'MODULE'].map((m) => `<option value="${m}"${manual.fields.mount === m ? ' selected' : ''}>${esc(m ? t(`mount.${m}`) : t('mount.unknown'))}</option>`).join('')}</select></label>
      ${field('description', t('field.what'), 'area')}
      ${field('notes', t('card.notes'), 'area')}</section>`;

  const total = existing && manual.qty.kind !== 'some' && existing.q.n != null && manual.box != null
    && existing.locs.some((l) => l.box === manual.box) ? existing.q.n + (Number(manual.qty.n) || 0) : null;

  const qtyCard = `<section class="card col" style="gap:12px"><span class="lbl">${esc(t('manual.step.qty'))}</span>${qtyEditor()}
            ${total != null ? `<p class="sm">${esc(t('manual.total', {n: number(total)}))}</p>` : ''}</section>`;
  const whereCard = `<section class="card col" style="gap:8px"><span class="lbl">${esc(t('manual.step.where'))}</span>${boxChoices()}
            ${existing ? `<label class="row sm"><input type="checkbox" name="label"${manual.label ? ' checked' : ''}>
              ${esc(t('manual.label', {label: manual.nextLabel || 'P…'}))}</label>`
              : `<p class="sm">${esc(t('manual.label_review', {label: manual.nextLabel || 'P…'}))}</p>`}</section>`;

  if (PHONE.matches) {
    const steps = phoneSteps();
    const at = Math.min(manual.step, steps.length - 1);
    const key = steps[at];
    const body = {
      what: `<section class="card col" style="gap:12px"><span class="lbl">${esc(t('manual.step.what'))}</span>${what}</section>`,
      qty: qtyCard,
      where: whereCard,
      details: `${photosBlock()}${details}`,
      check: checkStep(existing, box),
    }[key];
    const counted = steps.length - 1;
    const nav = key === 'check'
      ? `<div class="row wrap end"><button type="submit" class="btn" name="go" value="next">${esc(t('manual.save_next'))}</button>
          <button type="submit" class="btn pri" name="go" value="done">${icon('check')}${esc(t('manual.save'))}</button></div>`
      : `<div class="row wrap end">${at ? `<button type="button" class="btn ghost" data-act="manual-go" data-v="${at - 1}">${esc(t('manual.back'))}</button>` : ''}
          <button type="button" class="btn pri" data-act="manual-go" data-v="${at + 1}">${esc(t(key === 'details' ? 'manual.to_check' : 'manual.next'))}${icon('next')}</button></div>`;
    return `<nav class="crumb"><a href="#/add">${esc(t('nav.add_queue'))}</a> › <span>${esc(t('add.way.manual'))}</span></nav>
      <div class="col" style="gap:6px"><span class="lbl">${esc(key === 'check' ? t('manual.check_kicker') : t('manual.step_of', {n: at + 1, of: counted}))}</span>
        <div class="stage">${steps.map((s, i) => `<i class="${i < at ? 'd' : i === at ? 'c' : ''}"></i>`).join('')}</div></div>
      <form class="manual phone" data-form="manual" autocomplete="off"><div class="col" style="gap:16px">${body}${nav}</div></form>`;
  }

  return `<nav class="crumb"><a href="#/add">${esc(t('nav.add_queue'))}</a> › <span>${esc(t('add.way.manual'))}</span></nav>
    <div class="row wrap" style="justify-content:space-between;gap:16px"><div class="col" style="gap:6px"><span class="lbl">${esc(t('add.way.manual'))}</span>
      <h1 class="h1">${esc(t(existing ? 'manual.title_existing' : 'manual.title'))}</h1></div>${modeSwitch('one')}</div>
    <form class="manual" data-form="manual" autocomplete="off">
      <div class="col" style="gap:16px">
        <section class="card col" style="gap:12px"><span class="lbl">${esc(t('manual.step.what'))}</span>${what}</section>
        ${existing ? '' : photosBlock()}
        <div class="blocks">${qtyCard}${whereCard}</div>
        ${details}
        <div class="row wrap end">
          <button type="submit" class="btn" name="go" value="next">${esc(t('manual.save_next'))}</button>
          <button type="submit" class="btn pri" name="go" value="done">${icon('check')}${esc(t('manual.save'))}</button>
        </div>
      </div>
      <aside class="card col preview" style="gap:10px"><span class="lbl">${esc(t('manual.preview'))}</span>
        <h3 class="h3">${esc(existing ? existing.name : manual.fields.name || manual.q || '—')}</h3>
        <div class="row wrap">${manual.qty.kind === 'some' ? qtyChip({k: 'some'}) : qtyChip({k: manual.qty.kind, n: Number(manual.qty.n) || 0})}
          ${box ? `<span class="chip bx">${esc(box.code)}</span>` : `<span class="chip bx loose">${esc(t('box.loose'))}</span>`}
          ${manual.label && manual.nextLabel ? `<span class="chip pt">${esc(manual.nextLabel)}</span>` : ''}</div>
        <p class="sm mut">${esc(t('manual.rating_later'))}</p>
      </aside>
    </form>`;
}

/* --- actions ------------------------------------------------------------- */

let searchTimer = 0;

/** Typing in "What is it?": refresh only the hit lists, keep the focus. */
/** Find found nothing: "Add this part" opens manual add with the search text
 * in "What is it?" and asks the suppliers at once. */
export function prefillManual(text) {
  manual.q = text;
  manual.chosen = null;
  setTimeout(() => searchSuppliers(), 300);
}

export function onWhatInput(value) {
  manual.q = value;
  const box = document.getElementById('hits');
  if (box) box.innerHTML = hitsHtml();
  clearTimeout(searchTimer);
  if (value.trim().length >= 3) searchTimer = setTimeout(() => searchSuppliers(), 700);
}

async function searchSuppliers() {
  const q = manual.q.trim();
  if (q.length < 2 || manual.supAsked === q) return;
  manual.supLoading = true;
  manual.supAsked = q;
  const box = document.getElementById('hits');
  if (box) box.innerHTML = hitsHtml();
  try {
    const out = await getJson(`/api/hub/suppliers/search?q=${encodeURIComponent(q)}`);
    if (manual.supAsked !== q) return;
    manual.supHits = out.hits;
    manual.supErrors = out.errors;
  } catch (error) {
    manual.supHits = [];
    manual.supErrors = [{name: '', error: error.message}];
  }
  manual.supLoading = false;
  const again = document.getElementById('hits');
  if (again) again.innerHTML = hitsHtml();
}

function guessCategory(hit) {
  // A part of ours with the same catalogue number or name knows the category.
  const same = localHits(hit.mpn || hit.name)[0];
  return same?.cat ?? '';
}

async function submitManual(go) {
  readForm();
  const existing = manual.chosen?.kind === 'existing' ? manual.chosen.id : null;
  const quantity = manual.qty.kind === 'some' ? {kind: 'some'} : {kind: manual.qty.kind, n: manual.qty.n};
  if (existing) {
    const out = await guarded(() => send('POST', `/api/hub/parts/${existing}/stock`, {quantity, box: manual.box, label: manual.label}));
    if (!out) return;
    replaceRow(out.card.row);
    if (go === 'next') {
      toast(t('manual.added_toast', {name: out.card.name, label: out.label || ''}));
      manual = freshManual({box: manual.box, section: manual.fields.section});
      loadNextLabel();
    } else manual.done = out;
    return;
  }
  // A new part goes to the assistant for a proposal, like a photo does.
  if (!manual.fields.name.trim()) manual.fields.name = manual.q.trim();
  const hit = manual.chosen?.kind === 'supplier' ? manual.chosen.hit : null;
  const spec = {
    ...manual.fields,
    section: manual.fields.section === '' ? null : Number(manual.fields.section),
    category: manual.fields.category === '' ? null : Number(manual.fields.category),
    quantity,
    box: manual.box,
    supplier: hit ? {key: hit.supplier, id: hit.id, url: hit.url, name: hit.supplier_name} : null,
  };
  const body = new FormData();
  body.append('spec', JSON.stringify(spec));
  for (const p of manual.photos) body.append('photos', p.file, p.file.name || 'photo.jpg');
  const item = await guarded(() => send('POST', '/api/hub/parts', body));
  if (!item) return;
  add.loaded = false; // the Add screen shows the new item next time
  dropPhotos();
  if (go === 'next') {
    toast(t('manual.sent_toast', {label: item.label}));
    manual = freshManual({box: manual.box, section: manual.fields.section});
    loadNextLabel();
  } else {
    manual.done = {review: item};
  }
}

export const forms = {
  manual: async (data, sheet, event) => submitManual(event?.submitter?.value || 'done'),
};

/** The part a proposal made: refs look like `part/123` (or an old `/api/parts/123`). */
function partFrom(refs) {
  for (const ref of refs || []) {
    const m = String(ref).match(/(?:^|\/)parts?\/(\d+)$/);
    if (m) return Number(m[1]);
  }
  return null;
}

/** Our own photo for one card (an order line): replaces the shop's picture on it. */
export async function linePhoto(pid, file) {
  const form = new FormData();
  form.append('photo', file, file.name || 'photo.jpg');
  const out = await guarded(() => send('POST', `/api/proposals/${pid}/photo`, form), t('card.saved'));
  if (out && state.sheet?.kind === 'line-photo-src') state.sheet = null;
  await loadAdd();
}

/** A bag label for the part just approved (ADR-040), from the bench printer. */
async function printBag(partId, quiet = false) {
  const out = await guarded(() => send('POST', '/api/hub/labels/print', {part_id: partId, template: 'bag'}));
  if (out && !quiet) toast(t('add.label_printed'));
  return Boolean(out);
}

async function approve(id, decision, print = false) {
  const p = add.proposals.find((x) => x.id === id);
  const item = p ? itemOf(p.item_id) : null;
  let similar = null;
  const out = await guarded(async () => {
    try {
      return await send('POST', `/api/proposals/${id}/approve`, decision);
    } catch (error) {
      // A similar part is already in the inventory (ADR-036): the person
      // decides here whether it is the same thing or a new one.
      if (error.status === 409 && error.body?.similar?.length) { similar = error.body.similar; return null; }
      throw error;
    }
  });
  if (similar) { state.sheet = {kind: 'prop-similar', id, similar}; redrawSheet(); return; }
  if (!out) return;
  state.sheet = null;
  const name = p?.payload?.name || '';
  const merged = p?.action === 'merge';
  const part = partFrom(out.created);
  // A new part with no box yet: offer to put it in one, as Warsztat does.
  const offer = part && !merged && !item?.location_hint && !item?.recovery;
  // Print first, then one toast: a second toast would replace this one and take
  // its "Put in a box" button away — the bag could not go into K01 (Piotr, 2026-11-20).
  let printed = false;
  if (print) {
    const target = part || partFrom([p?.existing?.iri]);
    if (target) printed = await printBag(target, true);
  }
  let message = merged ? t('add.approved_merge', {name: p.existing?.name || name}) : t('add.approved_new', {name});
  if (printed) message += ` · ${t('add.label_printed')}`;
  const warnings = out.warnings || [];
  if (warnings.length) message += ` · ${warnings.join(' · ')}`;
  toast(message, warnings.length > 0,
    offer ? {label: t('add.assign_box'), act: 'prop-assign', v: part, stay: printed} : null);
  await loadAdd();
  hooks.reload?.();
}

async function placeLot(lot, body) {
  const e = add.slots.find((x) => x.lot_id === lot) || {};
  const out = await guarded(() => send('POST', `/api/recovery/lots/${lot}/place`, body));
  if (!out) return;
  toast(t(out.merged ? 'add.place.done_merged' : 'add.place.done', {box: out.box || '', slot: e.slot || ''}));
  state.sheet = null;
  if (body.new_name) {
    const snap = await getJson('/api/warsztat/snapshot').catch(() => null);
    if (snap) replaceBoxes(snap.boxes);
  }
  if (e.part_id) {
    const card = await getJson(`/api/warsztat/parts/${e.part_id}`).catch(() => null);
    if (card) replaceRow(card.row);
  }
  await loadAdd();
}

const places = new Map(); // lot id -> its destinations (or {error})

function redrawSheet() {
  const host = document.getElementById('sheet');
  if (host) host.dataset.kind = '';
  hooks.render();
}


/* Desktop: Enter approves the selected proposal, arrows move the selection. */
const DESK = window.matchMedia('(min-width: 701px)');
document.addEventListener('keydown', async (event) => {
  if (!['Enter', 'ArrowDown', 'ArrowUp'].includes(event.key)) return;
  if (!DESK.matches || !onAddScreen() || state.sheet || cameraOpen() || event.target.closest?.('input, textarea, select, button, a, [contenteditable]')) return;
  const vf = document.getElementById('vf');
  if (vf && !vf.hidden) return;
  const list = add.proposals;
  const at = list.findIndex((p) => p.id === add.sel);
  if (event.key === 'Enter') {
    if (add.sel == null) return;
    event.preventDefault();
    await approve(add.sel);
    return;
  }
  const next = list[at + (event.key === 'ArrowDown' ? 1 : -1)];
  if (!next) return;
  event.preventDefault();
  add.sel = next.id;
  hooks.render();
  document.querySelector(`.prop[data-v="${next.id}"]`)?.scrollIntoView({block: 'nearest'});
});

const splitList = (text) => String(text || '').split(/[\n,;]+/).map((x) => x.trim()).filter(Boolean);
const chipsHtml = (items) => (items.length
  ? `<span class="lbl">${esc(t('add.text.count', {n: items.length}))}</span>
    <div class="row wrap">${items.map((x) => `<span class="chip q-h">${esc(x)}</span>`).join('')}</div>` : '');

/** Open "Type a list" (also with a text shared from another app). */
export function openTextSheet(text = '') {
  state.sheet = {kind: 'add-text', text};
}

// Typing a list: only the preview below the field changes, the field keeps its focus.
document.addEventListener('input', (event) => {
  if (event.target.id !== 'add-text') return;
  const items = splitList(event.target.value);
  const chips = document.getElementById('add-text-chips');
  if (chips) chips.innerHTML = chipsHtml(items);
  const go = document.getElementById('add-text-send');
  if (go) go.disabled = !items.length;
});

/* The box picker answers here for "Assign a box" and "Other box…" (registered
   from makeActions: boxes.js is not evaluated yet when this module is). */
function registerPickers() {
  pickers.assign = async (id, sheet) => {
    const box = state.boxById.get(id);
    const card = await guarded(() => send('POST', `/api/warsztat/parts/${sheet.pid}/box`, {box: id}), t('add.box.assigned', {code: box?.code || ''}));
    if (!card) return;
    replaceRow(card.row);
    state.sheet = null;
  };
  pickers.place = async (id, sheet) => { await placeLot(sheet.lot, {box_id: id}); };
  // "Other box…" on an order line: the box goes into that line's card.
  pickers.linebox = async (id, sheet) => {
    const box = state.boxById.get(id);
    const out = await guarded(() => send('PATCH', `/api/proposals/${sheet.pid}`, {location: box?.code || ''}), t('add.box.set', {code: box?.code || ''}));
    if (!out) return;
    state.sheet = null;
    await loadAdd();
  };
  // "Other box…" on an everyday item: where the thing lies, as "Put it there" does.
  pickers.itembox = async (id, sheet) => {
    const box = state.boxById.get(id);
    const form = new FormData();
    form.append('text', box?.code || '');
    const out = await guarded(() => send('POST', `/api/intake/${sheet.iid}/location`, form), t('add.box.set', {code: box?.code || ''}));
    if (!out) return;
    state.sheet = null;
    await loadAdd();
    // A bag or a box without compartments that lies in nothing yet: the same
    // list once more — "done", or the box this container goes into (owner,
    // 2026-11-24: two things in bag T09, the bag into a box, in one go).
    if (box && box.parent == null && !(box.layout?.cells || []).length && !box.recovery) {
      openBoxPicker({purpose: 'boxparent', box: box.id, optional: true});
    }
  };
}

export function makeActions() {
  registerPickers();
  return {
    'prop-approve': async (v) => { await approve(Number(v)); },
    'line-photo-src': (v) => { state.sheet = {kind: 'line-photo-src', pid: Number(v)}; },
    'line-photo-bench': (v) => { benchPhoto({kind: 'line', pid: Number(v)}); return false; },
    'line-photo-device': (v) => {
      const pid = Number(v);
      state.sheet = null;
      openPhoneCamera({kind: 'line', pid}, (files) => files[0] && linePhoto(pid, files[0]));
    },
    'prop-line-other': (v) => { openBoxPicker({purpose: 'linebox', pid: Number(v)}); },
    'item-box-other': (v) => { openBoxPicker({purpose: 'itembox', iid: Number(v)}); },
    'prop-approve-print': async (v) => { await approve(Number(v), undefined, true); },
    // "Loose": drop the box this item would go to; the part is approved without one.
    'item-loose': async (v) => {
      const id = Number(v);
      if (itemOf(id)?.location_hint) {
        const form = new FormData();
        form.append('text', '');
        if (!await guarded(() => send('POST', `/api/intake/${id}/location`, form))) return;
        await loadAdd();
      }
      add.looseItems.add(id);
    },
    'item-loose-undo': (v) => { add.looseItems.delete(Number(v)); },
    'line-loose': async (v) => {
      const pid = Number(v);
      const p = add.proposals.find((x) => x.id === pid);
      if (p?.payload?.location) {
        if (!await guarded(() => send('PATCH', `/api/proposals/${pid}`, {location: ''}))) return;
        await loadAdd();
      }
      add.looseLines.add(pid);
    },
    'line-loose-undo': (v) => { add.looseLines.delete(Number(v)); },
    'order-name': (v) => { state.sheet = {kind: 'order-name', item: Number(v)}; },
    'order-toggle': (v) => {
      const id = Number(v);
      if (add.openOrders.has(id)) add.openOrders.delete(id); else add.openOrders.add(id);
    },
    'order-delivery': async (v, el) => {
      const out = await guarded(() => send('POST', `/api/intake/${v}/delivery`, {delivery: el.dataset.to}));
      if (out) {
        if (el.dataset.to === 'arrived') add.openOrders.add(Number(v));
        toast(t(el.dataset.to === 'arrived' ? 'add.order.arrived_toast' : 'add.order.transit_toast'));
        await loadAdd();
      }
      return undefined;
    },
    'order-approve-all': async (v) => {
      const n = add.proposals.filter((p) => p.item_id === Number(v)).length;
      if (!window.confirm(t('add.approve_all_title', {n}))) return false;
      const out = await guarded(() => send('POST', `/api/intake/${v}/approve`));
      if (out) {
        toast(t('add.approved'));
        for (const w of out.warnings || []) toast(w, true);
      }
      await loadAdd();
      hooks.reload?.();
      return undefined;
    },
    // "Put it there" for one order line: the box goes into that line's card
    // (the order item is shared by all lines, so not into the item).
    'prop-line-box': async (v) => {
      const p = add.proposals.find((x) => x.id === Number(v));
      const name = p?.payload?.box_hint || '';
      if (!name) return false;
      let box = boxByName(name);
      if (!box) {
        if (!window.confirm(t('add.box.create_q', {name}))) return false;
        const made = await guarded(() => send('POST', '/api/warsztat/boxes', {parent: null, name}));
        if (!made) return false;
        replaceBoxes(made.boxes);
        box = state.boxById.get(made.created);
      }
      const out = await guarded(() => send('PATCH', `/api/proposals/${p.id}`, {location: box.code}), t('add.box.set', {code: box.code}));
      if (out) await loadAdd();
      return undefined;
    },
    'prop-same': async (v, el) => { await approve(Number(v), {merge_into: el.dataset.ref}); },
    'prop-new': async (v) => { await approve(Number(v), {force_new: true}); },
    'prop-select': (v) => {
      if (add.sel === Number(v)) return false;
      add.sel = Number(v);
      return undefined;
    },
    'prop-assign': (v) => { hideToast(); openBoxPicker({purpose: 'assign', pid: Number(v)}); },
    'prop-box': async (v, el) => {
      const item = itemOf(Number(v));
      const name = item?.box_hint || '';
      const slot = el?.dataset.slot || ''; // a compartment named on the card: no box to look up or make
      if (!name && !slot) return false;
      let box = slot ? null : boxByName(name);
      if (!box && !slot) {
        if (!window.confirm(t('add.box.create_q', {name}))) return false;
        const made = await guarded(() => send('POST', '/api/warsztat/boxes', {parent: null, name}));
        if (!made) return false;
        replaceBoxes(made.boxes);
        box = state.boxById.get(made.created);
      }
      const code = slot || box.code;
      const form = new FormData();
      form.append('text', code);
      const out = await guarded(() => send('POST', `/api/intake/${item.id}/location`, form), t('add.box.set', {code}));
      if (out) await loadAdd();
      return undefined;
    },
    'add-text': () => openTextSheet(''),
    'phone-cam': () => { openPhoneCamera({kind: 'new'}, handleShot); return false; },
    'place-open': async (v) => {
      const lot = Number(v);
      state.sheet = {kind: 'add-place', lot};
      places.delete(lot);
      hooks.render();
      try {
        places.set(lot, await getJson(`/api/recovery/lots/${lot}/destinations`));
      } catch (error) {
        places.set(lot, {error: error.message, options: []});
      }
      if (state.sheet?.kind === 'add-place' && state.sheet.lot === lot) redrawSheet();
      return false;
    },
    'place-to': async (v) => { await placeLot(state.sheet.lot, {box_id: Number(v)}); },
    'place-other': () => { openBoxPicker({purpose: 'place', lot: state.sheet.lot}); },
    'outbox-retry': async () => { await flushOutbox(); await loadAdd(); },
    'outbox-drop': async (v) => { await dropWaiting(v); await loadAdd(); },
    'queued-toggle': () => { add.queuedOpen = !add.queuedOpen; },
    'done-toggle': () => { add.doneOpen = !add.doneOpen; },
    'add-history': () => { add.history = true; add.doneOpen = true; },
    // "Where to put it" once more (Piotr, 2026-11-22): boxes fill up while things wait.
    'prop-places': async () => {
      const out = await guarded(() => send('POST', '/api/proposals/places'));
      if (!out) return false;
      await loadAdd();
      const base = t(out.moved ? 'add.places.moved' : 'add.places.same', out);
      toast(out.no_room ? `${base} · ${t('add.places.no_room', out)}` : base, Boolean(out.no_room));
      return undefined;
    },
    'prop-approve-all': () => { state.sheet = {kind: 'approve-all'}; },
    'prop-approve-all-yes': async () => {
      state.sheet = null;
      const items = [...new Set(sections().proposals.map((p) => p.item_id))];
      for (const id of items) {
        const out = await guarded(() => send('POST', `/api/intake/${id}/approve`));
        if (!out) break;
      }
      toast(t('add.approved'));
      await loadAdd();
      hooks.reload?.();
    },
    'prop-edit': (v) => { state.sheet = {kind: 'prop-edit', id: Number(v)}; },
    // The box for a proposal is chosen in the box picker (search, compartment,
    // new box); what was typed in the form so far travels with it.
    // Not 'prop-box': that name is "Put it there" on the proposal card above.
    'prop-edit-box': (v) => {
      pickers.propbox = propBoxChosen;
      openBoxPicker({purpose: 'propbox', back: {kind: 'prop-edit', id: Number(v), draft: propDraft()}});
    },
    'prop-edit-box-clear': (v) => {
      state.sheet = {kind: 'prop-edit', id: Number(v), draft: {...propDraft(), location: ''}};
    },
    'prop-reject': (v) => { state.sheet = {kind: 'prop-reject', id: Number(v)}; },
    'prop-tick': (v) => { const id = Number(v); if (add.selP.has(id)) add.selP.delete(id); else add.selP.add(id); },
    'prop-tick-all': (v) => { for (const id of String(v).split(',').filter(Boolean)) add.selP.add(Number(id)); },
    'prop-tick-none': () => { add.selP.clear(); },
    'prop-approve-sel': async () => {
      // One by one, so one part that needs a decision (a similar part already
      // in the inventory) does not stop the rest — it stays ticked.
      let done = 0;
      let left = 0;
      for (const id of [...add.selP]) {
        try {
          await send('POST', `/api/proposals/${id}/approve`);
          add.selP.delete(id);
          done += 1;
        } catch {
          left += 1;
        }
      }
      toast(left ? t('add.approved_some', {n: done, m: left}) : t('add.approved_n', {n: done}), Boolean(left && !done));
      await loadAdd();
      hooks.reload?.();
    },
    'prop-reject-sel': () => { state.sheet = {kind: 'prop-reject-many'}; },
    'q-tick': (v) => { const id = Number(v); if (add.selQ.has(id)) add.selQ.delete(id); else add.selQ.add(id); },
    'q-tick-all': (v) => { for (const id of String(v).split(',').filter(Boolean)) add.selQ.add(Number(id)); },
    'q-tick-none': () => { add.selQ.clear(); },
    'q-recognize-sel': async () => {
      let n = 0;
      for (const id of [...add.selQ]) {
        const out = await guarded(() => send('POST', `/api/intake/${id}/recognize?wanted=true`));
        if (!out) break;
        const item = add.items.find((i) => i.id === id);
        if (item) Object.assign(item, out);
        add.selQ.delete(id);
        n += 1;
      }
      if (n) toast(t('add.recognize_asked', {n}));
    },
    'q-delete-sel': () => { state.sheet = {kind: 'q-delete-many', n: add.selQ.size}; },
    'q-delete-many-yes': async () => {
      let n = 0;
      for (const id of [...add.selQ]) {
        if (!await guarded(() => send('DELETE', `/api/intake/${id}`))) break;
        add.selQ.delete(id);
        n += 1;
      }
      state.sheet = null;
      toast(t('add.deleted_n', {n}));
      await loadAdd();
    },
    'item-recognize': async (v) => {
      const item = add.items.find((i) => i.id === Number(v));
      const wanted = !item?.recognize_requested_at;
      const out = await guarded(() => send('POST', `/api/intake/${Number(v)}/recognize?wanted=${wanted}`));
      if (out) Object.assign(item, out);
    },
    'item-delete': (v) => { state.sheet = {kind: 'item-delete', id: Number(v)}; },
    'item-delete-yes': async () => {
      const id = state.sheet.id;
      const out = await guarded(() => send('DELETE', `/api/intake/${id}`), t('add.queue.removed'));
      if (!out) return;
      state.sheet = null;
      await loadAdd();
    },
    // manual form
    'manual-search': () => { readForm(); searchSuppliers(); return false; },
    'manual-supplier': (v) => {
      readForm();
      const hit = manual.supHits[Number(v)];
      manual.chosen = {kind: 'supplier', hit};
      const f = manual.fields;
      f.name = f.name || [hit.mpn || hit.name, hit.description].filter(Boolean).join(' · ').slice(0, 120);
      f.mpn = hit.mpn || f.mpn;
      f.manufacturer = hit.manufacturer || f.manufacturer;
      f.description = f.description || hit.description;
      if (f.category === '') {
        const guess = state.catById.get(Number(guessCategory(hit)));
        // A guess from another section than the chosen one is no guess.
        if (guess && (f.section === '' || String(guess.sec) === String(f.section))) {
          f.category = String(guess.id);
          if (guess.sec != null) f.section = String(guess.sec);
        }
      }
    },
    'manual-existing': (v) => {
      readForm();
      const part = state.byId.get(Number(v));
      manual.chosen = {kind: 'existing', id: part.id};
      if (manual.box == null && part.locs.length) manual.box = part.locs[0].box;
      if (part.q.k === 'approx' || part.q.k === 'some') manual.qty.kind = part.q.k;
      if (PHONE.matches) manual.step = 1; // a part you have: straight to "how many"
    },
    'manual-unchoose': () => { readForm(); manual.chosen = null; },
    'manual-qkind': (v) => { readForm(); manual.qty.kind = v; if (v === 'approx' && !(manual.qty.n > 1)) manual.qty.n = 10; },
    'manual-step': (v) => { readForm(); manual.qty.n = Math.max(0, (Number(manual.qty.n) || 0) + Number(v)); },
    'manual-set': (v) => { readForm(); manual.qty.n = Number(v); },
    'manual-box': (v) => { readForm(); manual.box = v === '' ? null : Number(v); },
    'manual-pick': () => { readForm(); openBoxPicker({purpose: 'manual'}); },
    'manual-next': () => { dropPhotos(); manual = freshManual({box: manual.box, section: manual.fields.section}); loadNextLabel(); },
    'manual-go': (v) => {
      readForm();
      const to = Number(v);
      if (to > manual.step && phoneSteps()[manual.step] === 'what') {
        if (!manual.fields.name.trim()) manual.fields.name = manual.q.trim();
        if (manual.chosen?.kind !== 'existing' && !manual.fields.name.trim()) { toast(t('manual.name_first'), true); return false; }
      }
      manual.step = Math.max(0, Math.min(to, phoneSteps().length - 1));
      window.scrollTo(0, 0);
      return undefined;
    },
    'manual-photo-del': (v) => {
      readForm();
      const [gone] = manual.photos.splice(Number(v), 1);
      if (gone) URL.revokeObjectURL(gone.url);
    },
  };
}

/** The box picker answers here when it was opened from the manual form. */
export function manualBoxChosen(id) {
  manual.box = id;
  state.sheet = null;
}

/** Section and category go together: a category brings its section, and a
 * changed section drops a category that is not its own. */
export function manualCategoryChanged(changed = 'category') {
  readForm();
  const f = manual.fields;
  const cat = f.category === '' ? null : state.catById.get(Number(f.category));
  if (!cat) return;
  if (changed === 'section') {
    if (f.section !== '' && String(cat.sec) !== String(f.section)) f.category = '';
  } else if (cat.sec != null && invSections().length > 1) f.section = String(cat.sec);
}

/* --- sheets -------------------------------------------------------------- */

/** "Section → Category" when there is more than one section — the way the
 * assistant writes it, so the hub finds the same category again. */
function categoryLabel(c) {
  const secs = invSections();
  const sec = secs.length > 1 && c.sec != null ? secs.find((s) => String(s.id) === String(c.sec)) : null;
  return sec ? `${sec.name} → ${c.name}` : c.name;
}

/** Category of a proposal: a list of the existing ones (a datalist showed
 * nothing once the field held a name it did not know) and a field for a new one. */
function propCategoryField(current, isNew) {
  const labels = [...new Set(state.snap.categories.map(categoryLabel))].sort((a, b) => a.localeCompare(b));
  const known = labels.find((l) => fold(l) === fold(current))
    || (isNew ? null : state.snap.categories.map((c) => [c.name, categoryLabel(c)]).find(([n]) => fold(n) === fold(current))?.[1]);
  const fresh = known ? '' : current;
  return `<div class="two"><label class="fld"><span>${esc(t('field.category'))}</span><select class="inp" name="category">
      ${fresh ? `<option value="${esc(fresh)}" selected>${esc(fresh)} ${esc(t('add.category_new'))}</option>` : ''}
      ${labels.map((l) => `<option value="${esc(l)}"${l === known ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select></label>
    <label class="fld"><span>${esc(t('add.category_other'))}</span><input class="inp" name="category_new" value="" placeholder="${esc(t('add.category_other_ph'))}"></label></div>`;
}

export function propDraft() {
  const form = document.querySelector('form[data-form="prop-edit"]');
  if (!form) return {};
  const data = new FormData(form);
  return Object.fromEntries(['name', 'amount', 'location', 'category', 'manufacturer', 'mpn', 'description', 'note']
    .map((k) => [k, String(data.get(k) ?? '')]));
}

// Registered when the picker opens: add.js and boxes.js import each other,
// so `pickers` is not ready while this module loads.
function propBoxChosen(boxId, sheet) {
  const box = state.boxById.get(boxId);
  state.sheet = {...sheet.back, draft: {...sheet.back.draft, location: box?.code || ''}};
}

export const sheets = {
  // The person's own name for an order (Piotr, 2026-11-22).
  'order-name': (sheet) => {
    const item = itemOf(sheet.item) || {};
    return `<form class="col form" data-form="order-name">
      <h2 class="h2">${esc(t('add.order.name_title'))}</h2>
      <p class="sm mut">${esc(t('add.order.name_hint', {file: item.document_name || ''}))}</p>
      <input class="inp" name="name" value="${esc(item.order_name || '')}" maxlength="80" placeholder="${esc(t('add.order.name_ph'))}" autocomplete="off">
      <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" type="submit">${icon('check')}${esc(t('add.order.name_save'))}</button></div>
    </form>`;
  },
  'line-photo-src': (sheet) => `<h2 class="h2">${esc(t('add.line_photo'))}</h2>
      <div class="col picks">
        <button class="pick" data-act="line-photo-bench" data-v="${sheet.pid}">${icon('camera')}<span class="col grow"><b>${esc(t('boxes.photo_bench'))}</b><span class="sm mut">${esc(t('boxes.photo_bench_sub'))}</span></span></button>
        <button class="pick" data-act="line-photo-device" data-v="${sheet.pid}">${icon('camera')}<span class="col grow"><b>${esc(t('boxes.photo_device'))}</b><span class="sm mut">${esc(t('boxes.photo_device_sub'))}</span></span></button>
        <label class="pick">${icon('image')}<span class="col grow"><b>${esc(t('boxes.photo_file'))}</b><span class="sm mut">${esc(t('boxes.photo_file_sub'))}</span></span>
          <input type="file" accept="image/*" data-upload="line-photo" hidden></label>
      </div>`,
  // One sheet for a proposal (owner, 2026-11-24): its photos, the fields,
  // the tester, a note for the assistant with "analyse again", reject.
  'prop-edit': (sheet) => {
    const p = add.proposals.find((x) => x.id === sheet.id);
    if (!p) return `<h2 class="h2">${esc(t('add.edit_title'))}</h2><p class="mut">${esc(add.loaded ? t('thing.gone') : t('state.loading'))}</p>`;
    const item = itemOf(p.item_id);
    // A draft comes back from the box picker or a new shot: what was typed before.
    const pay = {...(p.payload || {}), location: p.location, ...(sheet.draft || {})};
    const f = (name, label, value, type = 'text') => (type === 'area'
      ? `<label class="fld"><span>${esc(label)}</span><textarea class="inp" name="${name}" rows="3">${esc(value ?? '')}</textarea></label>`
      : `<label class="fld"><span>${esc(label)}</span><input class="inp" name="${name}" type="${type}" value="${esc(value ?? '')}"></label>`);
    const where = pay.location || '';
    const box = where ? state.snap.boxes.find((b) => b.code === where) : null;
    const label = pay.label || item?.label || '';
    const shots = item && (item.kind === 'photo' || item.photo_url) ? shotsBlock(item, {...sheet, iid: item.id}, {noMain: true}) : '';
    const meas = item?.measurement && Object.keys(item.measurement).length ? measText(item.measurement) : '';
    return `<div class="col" style="gap:2px"><h2 class="h2">${esc(t('add.edit_title'))}${label ? ` · ${esc(label)}` : ''}</h2>
        <span class="sm mut">${esc(t('add.from_assistant'))}${p.item_id ? ` · #${p.item_id}` : ''}</span></div>
      <div class="col thing" style="gap:12px">
        ${shots}
        <form class="col form" data-form="prop-edit">
          ${f('name', t('field.name'), pay.name)}
          <div class="two">${f('amount', t('card.quantity'), pay.amount, 'number')}
            <div class="fld"><span>${esc(t('card.where'))}</span><input type="hidden" name="location" value="${esc(where)}">
              ${boxField({box, code: where, pick: 'prop-edit-box', v: sheet.id, clear: 'prop-edit-box-clear'})}</div></div>
          ${propCategoryField(pay.category ?? '', p.new_category)}
          <div class="two">${f('manufacturer', t('card.manufacturer'), pay.manufacturer)}${f('mpn', t('card.mpn'), pay.mpn)}</div>
          ${f('description', t('field.what'), pay.description, 'area')}
          ${f('note', t('card.notes'), pay.note, 'area')}
          <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
            <button class="btn" type="submit">${esc(t('card.save'))}</button>
            <button class="btn pri" type="submit" name="then" value="approve">${icon('check')}${esc(t('add.save_approve'))}</button></div>
        </form>
        ${item?.kind === 'order' ? '' : `<div class="tline"><div class="col"><small>${esc(t('thing.meas'))}</small>
          <span class="${meas ? 'mono sm' : 'sm mut'}">${esc(meas || t('add.no_measure'))}</span></div>
          <button type="button" class="btn quiet" data-act="prop-measure" data-v="${p.item_id}">⚡ ${esc(t(meas ? 'add.measured' : 'add.measure'))}</button></div>`}
        <form class="col form" data-form="prop-reanalyse">
          <label class="fld"><span>${esc(t('add.again_title'))}</span>
            <textarea class="inp" name="note" rows="2" placeholder="${esc(t('add.again_ph'))}"></textarea></label>
          <div class="row wrap"><span class="sm mut grow">${esc(t('add.again_hint'))}</span>
            <button class="btn" type="submit">${icon('spark')}${esc(t('add.again'))}</button></div>
        </form>
        <div class="row wrap"><span class="grow"></span>
          <button type="button" class="btn quiet danger" data-act="prop-reject" data-v="${p.id}">${icon('trash')}${esc(t('add.reject'))}</button></div>
      </div>`;
  },
  'prop-reject': () => `<h2 class="h2">${esc(t('add.reject_title'))}</h2>
      <p class="mut">${esc(t('add.reject_body'))}</p>
      <form class="col form" data-form="prop-reject">
        <label class="fld"><span>${esc(t('add.reject_why'))}</span><input class="inp" name="note"></label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn danger" type="submit">${esc(t('add.reject'))}</button></div>
      </form>`,
  'prop-similar': (sheet) => {
    const p = add.proposals.find((x) => x.id === sheet.id);
    return `<h2 class="h2">${esc(t('add.similar.title'))}</h2>
      <p>${esc(t('add.similar.body', {name: p?.payload?.name || ''}))}</p>
      <div class="col" style="gap:8px">${sheet.similar.map((c) => `<button class="btn" data-act="prop-same" data-v="${sheet.id}" data-ref="${esc(c.ref)}">${icon('check')}${esc(t('add.similar.same', {id: c.id ?? '', name: c.name}))}</button>`).join('')}
        <button class="btn pri" data-act="prop-new" data-v="${sheet.id}">${icon('plus')}${esc(t('add.similar.new'))}</button></div>
      <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button></div>`;
  },
  'approve-all': () => `<h2 class="h2">${esc(t('add.approve_all_title', {n: sections().proposals.length}))}</h2>
      <p>${esc(t('add.approve_all_body'))}</p>
      <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" data-act="prop-approve-all-yes">${icon('check')}${esc(t('add.approve_all', {n: sections().proposals.length}))}</button></div>`,
  'add-text': (sheet) => {
    const items = splitList(sheet.text);
    return `<h2 class="h2">${esc(t('add.text.title'))}</h2>
      <p class="mut">${esc(t('add.text.sub'))}</p>
      <form class="col form" data-form="add-text">
        <textarea id="add-text" aria-labelledby="sheet-title" class="inp mono" name="text" rows="5" placeholder="${esc(t('add.text.ph'))}">${esc(sheet.text || '')}</textarea>
        <p class="sm mut">${esc(t('add.text.hint'))}</p>
        <div class="col" id="add-text-chips" style="gap:6px">${chipsHtml(items)}</div>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit" id="add-text-send"${items.length ? '' : ' disabled'}>${icon('spark')}${esc(t('thing.recognize'))}</button></div>
      </form>`;
  },
  'add-place': (sheet) => {
    const e = add.slots.find((x) => x.lot_id === sheet.lot) || {};
    const d = places.get(sheet.lot);
    const head = `<h2 class="h2">${esc(t('add.place.title', {slot: e.slot || ''}))}</h2>
      <div class="lblbig"><b class="mono">${esc(e.slot || '')}</b><span>${esc(t('add.place.body', {name: e.name || ''}))}</span></div>
      ${d?.category ? `<p class="sm mut">${esc(t('add.place.category', {name: d.category}))}</p>` : ''}`;
    if (!d) return `${head}<p class="mut">${esc(t('add.place.looking'))}</p>`;
    if (d.error) return `${head}<p class="vt">${esc(d.error)}</p>`;
    const options = (d.options || []).map((o) => (o.kind === 'new'
      ? `<form class="col form" data-form="add-place-new"><span class="lbl">${esc(t('add.place.new', {why: o.why || ''}))}</span>
          <input class="inp" name="name" value="${esc(o.new_name || '')}" required maxlength="80">
          <button class="btn pri" type="submit">${icon('plus')}${esc(t('add.place.new_btn'))}</button></form>`
      : `<button class="pick" data-act="place-to" data-v="${o.slot ? o.slot.id : o.box_id}"><span class="chip bx">${esc(o.slot ? o.slot.code : state.boxById.get(o.box_id)?.code || '')}</span>
          <span class="col grow"><b>${esc(o.path || '')}${o.slot ? ` · ${esc(t('add.box.slot', {slot: o.slot.slot}))}` : ''}</b>
            <span class="sm mut">${esc(o.why || '')}${o.slot ? ` · ${esc(o.slot.free ? t('add.box.slot_free') : t('add.box.same_here', {part: o.slot.part}))}` : ''}</span>
            ${o.full ? `<b class="sm warn-t">${esc(t('add.box.full'))}</b>` : ''}</span></button>`)).join('');
    return `${head}<span class="lbl">${esc(t('add.place.where'))}</span>
      <div class="col picks">${options}</div>
      <div class="row wrap">
        <button class="btn" data-act="place-other">${icon('box')}${esc(t('rec.other_box'))}</button>
        ${e.part_id ? `<a class="btn ghost" href="#/part/${e.part_id}">${esc(t('add.place.card', {id: e.part_id}))}</a>` : ''}</div>`;
  },
  'prop-reject-many': () => `<h2 class="h2">${esc(t('add.reject_sel', {n: add.selP.size}))}</h2>
      <p class="mut">${esc(t('add.reject_body'))}</p>
      <form class="col form" data-form="prop-reject-many">
        <label class="fld"><span>${esc(t('add.reject_why'))}</span><input class="inp" name="note"></label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn danger" type="submit">${esc(t('add.reject_sel', {n: add.selP.size}))}</button></div>
      </form>`,
  'q-delete-many': (sheet) => `<h2 class="h2">${esc(t('add.delete_sel', {n: sheet.n}))}</h2>
      <p>${esc(t('add.queue.remove_body'))}</p>
      <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn danger" data-act="q-delete-many-yes">${esc(t('add.delete_sel', {n: sheet.n}))}</button></div>`,
  'item-delete': () => `<h2 class="h2">${esc(t('add.queue.remove_title'))}</h2>
      <p>${esc(t('add.queue.remove_body'))}</p>
      <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn danger" data-act="item-delete-yes">${esc(t('add.queue.remove'))}</button></div>`,
};

Object.assign(forms, {
  'prop-edit': async (data, sheet) => {
    const p = add.proposals.find((x) => x.id === sheet.id);
    const pay = p.payload || {};
    const changes = {};
    const typed = String(data.get('category_new') ?? '').trim();
    if (typed) data.set('category', typed);  // a new category, typed, wins over the list
    for (const key of ['name', 'category', 'manufacturer', 'mpn', 'description', 'note', 'location']) {
      const before = key === 'location' ? (pay.location ?? p.location ?? '') : (pay[key] ?? '');
      if (String(data.get(key) ?? '') !== String(before)) changes[key] = data.get(key);
    }
    const amount = data.get('amount');
    if (amount !== '' && Number(amount) !== Number(pay.amount)) changes.amount = Number(amount);
    const andApprove = data.get('then') === 'approve';
    if (Object.keys(changes).length) {
      const out = await guarded(() => send('PATCH', `/api/proposals/${sheet.id}`, changes), t('card.saved'));
      if (!out) return;
    }
    state.sheet = null;
    await loadAdd();
    if (andApprove) await approve(Number(sheet.id));
  },
  'prop-reanalyse': async (data, sheet) => {
    const p = add.proposals.find((x) => x.id === sheet.id);
    if (!p) return;
    const form = new FormData();
    form.append('note', String(data.get('note') || '').trim());
    const out = await guarded(() => send('POST', `/api/intake/${p.item_id}/reanalyse`, form), t('add.again_done'));
    if (!out) return;
    state.sheet = null;
    await loadAdd();
  },
  'add-text': async (data) => {
    const value = String(data.get('text') || '').trim();
    if (!value) return;
    const form = new FormData();
    form.append('text', value);
    const out = await guarded(() => send('POST', '/api/intake/voice', form), t('add.text.sent'));
    if (!out) return;
    state.sheet = null;
    await loadAdd();
  },
  'order-name': async (data, sheet) => {
    const out = await guarded(() => send('POST', `/api/intake/${sheet.item}/order-name`, {name: String(data.get('name') || '')}));
    if (!out) return;
    state.sheet = null;
    await loadAdd();
  },
  'add-place-new': async (data, sheet) => {
    const name = String(data.get('name') || '').trim();
    if (name) await placeLot(sheet.lot, {new_name: name});
  },
  'prop-reject-many': async (data) => {
    const note = String(data.get('note') || '').trim();
    let n = 0;
    for (const id of [...add.selP]) {
      const form = new FormData();
      form.append('note', note);
      if (!await guarded(() => send('POST', `/api/proposals/${id}/reject`, form))) break;
      add.selP.delete(id);
      n += 1;
    }
    state.sheet = null;
    toast(t('add.rejected_n', {n}));
    await loadAdd();
  },
  'prop-reject': async (data, sheet) => {
    const form = new FormData();
    form.append('note', String(data.get('note') || '').trim());
    const out = await guarded(() => send('POST', `/api/proposals/${sheet.id}/reject`, form), t('add.rejected'));
    if (!out) return;
    state.sheet = null;
    await loadAdd();
  },
});

export const uploads = {
  'manual-photo': async (file, el) => {
    readForm();
    for (const f of el.files) manual.photos.push({file: f, url: URL.createObjectURL(f)});
  },
  'intake-photo': async (file, el) => { await newPhotos([...el.files]); },
  'intake-gallery': async (file, el) => { await newPhotos([...el.files]); },
  'line-photo': async (file) => { await linePhoto(state.sheet?.pid, file); },
  'intake-order': async (file, el) => {
    let sent = 0;
    for (const f of el.files) {
      const form = new FormData();
      form.append('document', f, f.name);
      const out = await guarded(() => send('POST', '/api/intake/order', form));
      if (!out) break;
      sent += 1;
    }
    if (sent) { toast(t('add.order.sent', {n: sent})); location.hash = '#/add/orders'; }
    await loadAdd();
  },
};
