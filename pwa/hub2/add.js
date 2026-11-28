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
  backLink, byName, confirmTap, disarm, esc, fold, getJson, guarded, hideToast, hooks, icon, isToday, partLink, partRow, peekBtn, qtyChip, rating, replaceRow, runWrite, secHead, sections, selectAll, send, state, thumb, tickBox, toast, undoToast, loading,
} from './core.js';
import {MENUS, menuTrigger} from './menu.js';
import {HM, dateTime, number, t} from './i18n.js';
import {boxField, isCell, openBoxParent} from './boxes.js';
import {discardSending, dropSent, dropWaiting, flushOutbox, loadWaiting, outbox, progressText, queuePhotos, retrySending, sending, sendPhotos} from './outbox-hub.js';
import {smallPreview} from './photo-preview.js';
import {animateNext, motionOn, play} from './fx.js';
import {cameraOpen, openPhoneCamera, preciseCamera} from './phonecam.js';
import {modeSwitch} from './series.js';
import {openChooser} from './choose.js';
import {matchParts} from './choose-part.js';
import {alternativeRows, blockedOf, canWalk, destinationSuggest, inlinePick, otherPlace, partSuggest, placeFirst, placeSummary, walkRow} from './choose-place.js';
import {catByText} from './choose-cat.js';
import {MORE, partFieldsHtml, readPartFields, registerPartForm} from './part-form.js';
import {qtyControl, qtyFromPayload, qtyToPayload, readQty} from './qty.js';
import {measText, shotsBlock} from './thing.js';
import {badge as wholeBoxBadge} from './wholebox.js';

// On a phone the form is four short screens, one question each (manual-add
// mock-ups 03-07); wider screens keep one form with a card preview.
const PHONE = window.matchMedia('(max-width: 700px)');
PHONE.addEventListener?.('change', () => hooks.render());

export const add = {
  looseItems: new Set(), // "Loose" chosen for these items (no box)
  looseLines: new Set(), // … and for these order lines
  lastBox: '', // the box code of the last approval in this session ("same as before", P1.7)
  loaded: false,
  stamp: null, // the hub's change stamp at the last full load (P5.9)
  waitSig: '', // the photos waiting in this browser's outbox at the last full load
  loading: false,
  asked: false, // the first load was asked for (a redraw before its answer must not ask again)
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


/** A bar of bulk actions over a list: one tri-state "select all" box, then
 * `buttons` once something is ticked (the hint until then). */
function bulkBar(sel, ids, all, buttons, hint, none) {
  for (const id of [...sel]) if (!ids.includes(id)) sel.delete(id);
  const n = sel.size;
  return `<div class="sortbar bulk">
      ${selectAll({ids, selected: [...sel], actAll: all, actNone: none})}
      ${n ? buttons(n) : `<span class="grow sm mut">${esc(hint)}</span>`}</div>`;
}

const EMPTY_FIELDS = {name: '', section: '', category: '', mpn: '', manufacturer: '', package: '', mount: '', description: '', notes: '', datasheet_url: '', shop_url: ''};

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
    more: keep.more ?? false, // phone: "More fields" unfolded (kept for the next part)
    pending: null, // direct add stopped by a similar part: {id, go} (the proposal waits for the answer)
  };
}

function dropPhotos() {
  for (const p of manual.photos) if (p.url) URL.revokeObjectURL(p.url);
  manual.photos = [];
}
let manual = freshManual();

/* --- data ---------------------------------------------------------------- */

async function text(url) {
  const response = await fetch(url, {cache: 'no-store'});
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
  return response.text();
}

export const itemOf = (id) => add.items.find((i) => i.id === id);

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

/** The hub's change stamp (P5.9): opaque, only compared with the previous one. null = the
 * endpoint is not there (an older server) or failed: the screen then reloads as it always did. */
async function readStamp() {
  try {
    const answer = JSON.parse(await text('/api/hub/changes'));
    return typeof answer.stamp === 'string' && answer.stamp ? answer.stamp : null;
  } catch {
    return null;
  }
}

/** Motion for the next redraw of the lists (P7.2): set by an approve / reject right after its write,
 * used by load() just before it redraws, so the removed card fades out where it stood and the rows
 * below slide up. A background load asks for it only when it found a real change (below). */
let moveNext = false;
const askMove = () => { moveNext = true; };

async function load(quiet) {
  add.loading = true;
  try {
    // Taken BEFORE the lists: a change made while they load makes the next tick load again.
    const stamp = await readStamp();
    const [pending, recent, proposals, slots, assistant] = await Promise.all([
      text('/api/intake?status=pending&limit=200'),
      text('/api/intake?limit=200'),
      text('/api/proposals?status=pending&limit=500'),
      text('/api/recovery/slots').catch(() => '{}'),
      text('/api/assistant').catch(() => 'null'),
    ]);
    const waiting = await loadWaiting();
    const sig = [pending, recent, proposals, slots, assistantSig(assistant), JSON.stringify(waiting)].join('|');
    if (quiet && sig === add.sig) {
      add.stamp = stamp; // changed, but nothing this screen shows: do not load again for it
      add.waitSig = JSON.stringify(waiting);
      return false;
    }
    if (quiet && busy()) return false;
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
    add.stamp = stamp;
    add.waitSig = JSON.stringify(waiting);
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
    add.asked = false;
  }
  add.loaded = true;
  dropSent();
  // A background load reaches this point only when the lists really changed (an unchanged one returned
  // above), so a new row may fade in; a load that found nothing new never gets here. Never on a plain load.
  if (moveNext) animateNext('move', {leave: true});
  else if (quiet) animateNext('move');
  moveNext = false;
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

/** Every 5 s on the Add screen: a new photo from the bench camera, a proposal from the assistant.
 * One tick asks only for the change stamp (about a millisecond, P5.9) and loads the lists when it
 * moved; the bench camera's photos arrive through the queue, so they move the stamp too. */
export async function liveTick() {
  if (document.hidden || !navigator.onLine || !onAddScreen() || !add.loaded) return;
  const stamp = await readStamp();
  // No stamp (an older server, the network): the old behaviour, a full load.
  // The outbox of this browser is local (no request) and the stamp does not cover it.
  if (stamp !== null && stamp === add.stamp && JSON.stringify(await loadWaiting()) === add.waitSig) return;
  await loadAdd(true);
}
/** `auto: false` lets a test drive the ticks by hand. */
export const ticker = {auto: true};
setInterval(() => { if (ticker.auto) liveTick(); }, 5000);
// Back to the app after a while in the pocket: show the current state.
document.addEventListener('visibilitychange', () => { if (!document.hidden) liveTick(); });
// `leave`: an outbox row went (sent, dropped): it fades out where it stood and the rows below close up.
hooks.addChanged = (leave = false) => { if (leave === true) askMove(); return loadAdd(); };

async function loadNextLabel() {
  try {
    manual.nextLabel = (await getJson('/api/hub/next-label')).label;
  } catch { manual.nextLabel = ''; }
  hooks.render();
}

/* --- sending photos ------------------------------------------------------ */

/** New photos: each one its own item. They are queued and sent in the background (outbox-hub.js),
 * so the next photo is one tap away; each shows as a row under the buttons with its progress and,
 * once the server has it, the number to write on the bag (a toast). No sheet opens by itself: it would
 * cover the button for the next photo; the row opens the item when you want it. */
function newPhotos(files) {
  queuePhotos(files);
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

// Our photos scale on the server; a shop's picture (order lines) is used as it is.
const small = (url, edge = 160) => (!url ? '' : /^https?:/.test(url) ? url
  : `${url}${url.includes('?') ? '&' : '?'}w=${edge}`);

/** "asystent: 26.11, 20:43" — when the assistant last wrote to this queue item (quiet, '' if never). */
export function itemStamp(item) {
  if (!item?.assistant_at) return '';
  const at = dateTime(new Date(item.assistant_at), {day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'});
  return `<span class="sm mut aistamp" data-tip="${esc(t('card.ast_stamp_tip'))}">${esc(t('card.ast_stamp', {at}))}</span>`;
}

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

function queueSections() {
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

/** A box (or compartment) by its code as the item keeps it ("T09" also after the box
 * went into another one and its full code became "K03/T09"). */
const boxOfCode = (code) => state.snap.boxes.find((b) => b.code === code)
  || state.snap.boxes.find((b) => b.code.split('/').pop() === code) || null;

/** The assistant's box is no place for this card (full, missing, of another section): the card
 * carries `place_alternatives` (docs/okna-wyboru-hub2.md section 8). */
const placeUnusable = (p) => Boolean(p?.place_alternatives) || p?.box_state === 'other_section';

/** Where a proposal would go on one tap, when that place is already known (P1.2):
 * `chosen` = the place is on the card already (approving puts it there),
 * `set-item` / `set-line` = the place shown as known or proposed, which "Put it
 * there" would save first. null = no place known: the plain approve stays primary. */
function readyPlace(p, item) {
  if (!item || (item.recovery && !item.recovery.bag)) return null;
  const pay = p.payload || {};
  if (item.kind === 'order') {
    if (pay.location && boxOfCode(pay.location)) return {mode: 'chosen', code: pay.location};
    if (add.looseLines.has(p.id) || pay.location) return null;
    // The assistant's box is no place now (full, other section, missing): the person picks one first.
    if (placeUnusable(p)) return null;
    const known = boxByName(pay.box_hint);
    return known ? {mode: 'set-line', code: known.code} : null;
  }
  if (item.location_hint) return boxOfCode(item.location_hint) ? {mode: 'chosen', code: item.location_hint} : null;
  if (add.looseItems.has(item.id)) return null;
  // Alternatives (P5.7): never the assistant's full box, never a new box by itself — only what the person picked.
  if (placeUnusable(p)) return null;
  const alone = add.proposals.filter((x) => x.item_id === item.id).length === 1;
  if (alone && p.slot_hint?.known) return {mode: 'set-item', code: p.slot_hint.code};
  const known = boxByName(item.box_hint);
  // A box the assistant says is full is not what one tap should fill: the person decides.
  if (!known || p.box_state === 'full') return null;
  return {mode: 'set-item', code: (alone && p.slot_hint?.code) || known.code};
}

/** "Same box as last time" (P1.7): one tap puts this card where the previous
 * approval went. Not offered when it is the place already chosen or suggested.
 * A menu item (null = not offered); `line` = an order line, whose id travels as `line:{id}`. */
function prevBoxItem(id, current, line = false) {
  const code = add.lastBox;
  if (!code || code === current || !boxOfCode(code)) return null;
  return {act: 'prop-prev-box', v: line ? `line:${id}` : String(id), label: t('add.box.same_as_prev', {code}), icon: 'box'};
}

/** The "⋯ More: place" menus of the cards on the screen, by their `item:{id}` / `line:{id}`
 * key: the card draws its items, the menu component reads them back. */
const placeMenus = new Map();
MENUS['prop-box-more'] = (v) => ({title: t('menu.more_place'), items: placeMenus.get(String(v)) || []});

/** The place row's last control: "Same as last time" and "No box" in a menu; one
 * item left = a quiet text button instead of a menu of one. */
function placeMore(key, items) {
  placeMenus.set(key, items.filter(Boolean));
  return menuTrigger('prop-box-more', key, {tip: t('menu.more_place'), plain: true});
}

/** "Another place" in the "⋯ More: place" menu (P5.6): while a place is proposed and the person has
 * not chosen one themselves. v = the card key (`item:{id}` / `line:{id}`). */
function walkItem(key, o) {
  return canWalk(key, o) ? {act: 'prop-place-walk', v: key, label: t('choose.place.other_place'), icon: 'box'} : null;
}

/** The place of an everyday item (a recovered piece in a bag too), as the shared place
 * card and its window (stage 4, step 5): a hint saved on the item — POST …/location —
 * until "Approve" puts the part there; "Undo" writes the previous hint back. */
function itemPlaceOpts(item, p) {
  // The place is saved on the item, so a compartment is offered only when the item is one card.
  const alone = add.proposals.filter((x) => x.item_id === item.id).length === 1;
  const loose = add.looseItems.has(item.id);
  const suggest = [];
  // The inventory already keeps this thing somewhere: that place comes first,
  // whatever box the assistant proposed (Piotr, 2026-11-22) — as in Recovery.
  const have = alone && p?.slot_hint?.known ? p.slot_hint : null;
  if (have) suggest.push({kind: 'known', box: have.id, why: t('add.box.same_here', {part: have.part})});
  const hint = item.box_hint || '';
  const alts = p?.place_alternatives || null;
  const known = hint && !placeUnusable(p) ? boxByName(hint) : null;
  if (placeUnusable(p)) {
    // The assistant's box stays in sight (`blocked`) but is not offered; the rows are the server's.
    suggest.push(...alternativeRows(alts));
  } else if (known) {
    const slot = alone && p?.slot_hint && !p.slot_hint.known ? p.slot_hint : null;
    const why = [slot ? (slot.free ? t('add.box.slot_free') : t('add.box.same_here', {part: slot.part})) : '',
      p?.box_state === 'full' ? t('add.box.full') : ''].filter(Boolean).join(' · ');
    suggest.push({kind: 'assistant', box: slot?.id ?? known.id, why});
  } else if (hint) {
    suggest.push({kind: 'new', name: hint, ai: true});
  }
  // "Another place" put a new box on the card: it is the proposal now.
  const walked = walkRow(`item:${item.id}`);
  if (walked) suggest.splice(0, suggest.length, walked);
  // The hint keeps the box's own code ("T09") also after the box went into another one.
  const at = item.location_hint ? boxOfCode(item.location_hint) : null;
  return {
    mode: 'hint', title: t('pick.title_where'), note: p?.payload?.name || '',
    suggest: loose ? [] : suggest,
    blocked: loose || !alts ? null : blockedOf(alts),
    current: item.location_hint ? (at ? {box: at.id} : {code: item.location_hint}) : null,
    empty: item.location_hint ? t('add.box.goes_to', {code: item.location_hint}) : loose ? t('add.box.stays_loose') : '',
    onPick: async ({box, cell}) => {
      const before = {code: item.location_hint || '', loose};
      return (await itemBoxChosen(item.id, cell ?? box)) ? before : null;
    },
    done: ({code}) => t('add.box.set', {code}),
    undo: async (result, before) => {
      const form = new FormData();
      form.append('text', before.code);
      if (!await guarded(() => send('POST', `/api/intake/${item.id}/location`, form))) return;
      if (before.loose) add.looseItems.add(item.id);
      await loadAdd();
    },
  };
}

/** The code a card's place card shows (chosen or first proposed), '' for none. */
function shownCode(o) {
  const s = placeFirst(o);
  return s && s.kind !== 'new' ? state.boxById.get(s.cell ?? s.box)?.code || '' : '';
}

function itemPlace(item, p) {
  const inSlot = item.recovery && !item.recovery.bag;
  const hint = item.box_hint || '';
  if (inSlot) return hint ? `<p class="sm">${esc(t('add.box.after_place', {name: hint}))}</p>` : '';
  const key = `item:${item.id}`;
  const o = itemPlaceOpts(item, p);
  const prev = (current) => prevBoxItem(item.id, current);
  // "Loose" (Piotr, 2026-11-19): no box now — approve, print the bag label, sort later.
  const looseItem = {act: 'item-loose', v: String(item.id), label: t('add.box.loose'), icon: 'box'};
  const more = add.looseItems.has(item.id)
    ? `<button class="btn" data-act="item-loose-undo" data-v="${item.id}">${esc(t('hist.undo'))}</button>${placeMore(key, [prev('')])}`
    : placeMore(key, [prev(item.location_hint || shownCode(o)), walkItem(key, o), item.location_hint || o.suggest.length ? looseItem : null]);
  return placeSummary(key, {...o, more});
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
  return `<article class="prop card${sel}" data-act="prop-select" data-v="${p.id}" data-fx="add-p${p.id}">
    ${photoSlot(p, item, photo)}
    <div class="col grow" style="gap:8px">
      <div class="row wrap">
        ${tickBox('prop-tick', p.id, add.selP.has(p.id))}
        <span class="src ai">${esc(t('add.from_assistant'))}</span>
        ${pay.label || item.label ? `<span class="chip pt">${esc(pay.label || item.label)}</span>` : ''}
        ${merge ? haveChip(p.existing) : `<span class="chip bx loose">${esc(t('add.new_part'))}</span>`}
        ${pay.needs_review ? `<span class="chip ck">${esc(t('chip.check'))}</span>` : ''}
        ${checkChip(p.check, pay.supplier)}
      </div>
      <h3 class="h3">${esc(pay.name || '')}</h3>
      <div class="row wrap">${amount}
        ${pay.category ? `<span class="chip q-h">${esc(t('add.category', {name: pay.category}))}${p.new_category ? ` ${esc(t('add.category_new'))}` : ''}</span>` : ''}
        ${pay.size_mm ? `<span class="chip" data-tip="${esc(t('add.size_tip'))}">${esc(t('add.size', {size: pay.size_mm}))}</span>` : ''}
        ${p.location ? `<span class="chip bx">${esc(p.location)}</span>` : ''}</div>
      ${from}${rate}${orderLine(pay, item, p.id)}${item.kind === 'order' ? '' : itemPlace(item, p)}
      ${pay.description ? `<p class="sm mut clamp">${esc(pay.description)}</p>` : ''}
      ${item.measurement && Object.keys(item.measurement).length ? `<p class="sm mono">⚡ ${esc(item.measurement.summary || '')}</p>` : ''}
      ${sourceLine(pay.source)}
      ${pay.note ? `<p class="sm"><span class="src ai">${esc(t('add.assistant_note'))}</span> ${esc(pay.note)}</p>` : ''}
      ${item.kind === 'order' && item.delivery !== 'arrived' ? `<p class="sm mut">${esc(t('add.order.wait_arrival'))}</p>` : ''}
      ${propActions(p, item)}
    </div></article>`;
}

/** The card's action row: [one primary] [Fix] [⋯]. With the place known the primary
 * is "Approve, put in and print"; without, plain "Approve" (P1.2). In an order of
 * several lines the primary belongs to the group ("Approve all"), so the line
 * cards approve with a quiet button (owner's answer to question 4). */
function propActions(p, item) {
  const lock = lockedOrder(item);
  const kind = approveKind(p, item);
  const go = readyPlace(p, item);
  const tip = go ? ` data-tip="${esc(t(kind === 'put-print' ? 'add.approve_put_print_tip' : 'add.approve_put_tip', {code: go.code}))}"` : '';
  const grouped = orderLinesOf(item) > 1 || lock;
  // The primary belongs to the group in an order of several lines: its lines approve quietly.
  const cls = grouped ? 'btn' : 'btn pri';
  const lead = kind === 'plain'
    ? `<button class="${cls}" data-act="prop-approve" data-v="${p.id}"${lock}>${esc(t('add.approve'))}</button>`
    : kind === 'put-print'
      ? `<button class="${cls}" data-act="prop-place-approve" data-v="${p.id}"${tip}${lock}>${esc(t('add.approve_put_print'))}</button>`
      : `<button class="${cls}" data-act="prop-put" data-v="${p.id}"${tip}${lock}>${esc(t('add.approve_put'))}</button>`;
  return `<div class="row wrap propacts">${lead}
    <button class="btn" data-act="prop-edit" data-v="${p.id}">${icon('edit')}${esc(t('add.edit'))}</button>
    ${menuTrigger('prop-more', p.id, {tip: t('menu.more_proposal')})}</div>`;
}

/** What the card's approve does with the place it shows (P5.8): `plain` = no place is shown,
 * the thing is approved as it is; `put` = put it into the shown place, no label (a compartment
 * is too small for a bag label; also the quiet approve of an order line); `put-print` = put it
 * into the shown place and print the bag label (a box without compartments). */
function approveKind(p, item) {
  const go = readyPlace(p, item);
  if (!go) return 'plain';
  if (orderLinesOf(item) > 1 || lockedOrder(item)) return 'put';
  const box = boxOfCode(go.code);
  return box && isCell(box) ? 'put' : 'put-print';
}

/** How many lines the order of this item holds (0 = not an order). */
const orderLinesOf = (item) => (isOrder(item) ? add.proposals.filter((x) => x.item_id === item.id).length : 0);

/** "⋯ More: proposal": what the old row of buttons held beside the primary — the
 * approve variants not drawn as the primary, the tester, and (below the line) reject,
 * which opens its window with the reason. An order line waiting for its parcel gets
 * the approvals as disabled items (no action), as the buttons were. */
MENUS['prop-more'] = (v) => {
  const title = t('menu.more_proposal');
  const p = add.proposals.find((x) => x.id === Number(v));
  if (!p) return {title, items: []};
  const item = itemOf(p.item_id) || {};
  const locked = lockedOrder(item) !== '';
  const go = readyPlace(p, item);
  const kind = approveKind(p, item);
  const gated = (act, label, ic) => (locked ? {label, icon: ic} : {act, v: String(p.id), label, icon: ic});
  const measured = Boolean(item.measurement && Object.keys(item.measurement).length);
  // The variants the card's lead button is not (P5.8): with a place shown, "put in" with and
  // without the label, and "without a place" on purpose; without a place, the label variant.
  return {title, items: [
    kind === 'put-print' ? gated('prop-put', t('add.approve_put'), 'check') : null,
    go && kind !== 'put-print' ? gated('prop-place-approve', t('add.approve_put_print'), 'tag') : null,
    go ? gated('prop-approve-bare', t('add.approve_bare'), 'check') : gated('prop-approve-print', t('add.approve_print'), 'tag'),
    isOrder(item) ? null : {act: 'prop-measure', v: String(p.item_id), label: t(measured ? 'add.measured' : 'add.measure'), icon: 'bolt'},
    {sep: true, act: 'prop-reject', v: String(p.id), label: t('add.reject'), icon: 'trash', danger: true},
  ].filter(Boolean)};
};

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
  const key = `line:${id}`;
  const o = linePlaceOpts(id);
  const prev = (current) => prevBoxItem(id, current, true);
  const looseLine = {act: 'line-loose', v: String(id), label: t('add.box.loose'), icon: 'box'};
  const more = add.looseLines.has(id)
    ? `<button class="btn" data-act="line-loose-undo" data-v="${id}">${esc(t('hist.undo'))}</button>${placeMore(key, [prev('')])}`
    : placeMore(key, [prev(pay.location || shownCode(o)), walkItem(key, o), pay.location || pay.box_hint ? looseLine : null]);
  const box = placeSummary(key, {...o, more});
  return `<p class="sm mut">${esc(bits.join(' · '))}${doc}</p>${box}`;
}

/** The place of an order line, as the shared place card and its window: a hint saved on
 * the line's proposal — PATCH {location} — until approval; "Undo" writes the previous one back. */
function linePlaceOpts(id) {
  const p = add.proposals.find((x) => x.id === id);
  const pay = p?.payload || {};
  const loose = add.looseLines.has(id);
  const alts = p?.place_alternatives || null;
  const known = placeUnusable(p) ? null : boxByName(pay.box_hint);
  const suggest = placeUnusable(p) ? alternativeRows(alts)
    : known ? [{kind: 'assistant', box: known.id}] : pay.box_hint ? [{kind: 'new', name: pay.box_hint, ai: true}] : [];
  const walked = walkRow(`line:${id}`);
  if (walked) suggest.splice(0, suggest.length, walked);
  const at = pay.location ? boxOfCode(pay.location) : null;
  return {
    mode: 'hint', title: t('pick.title_where'), note: pay.name || '',
    suggest: loose ? [] : suggest,
    blocked: loose || !alts ? null : blockedOf(alts),
    current: pay.location ? (at ? {box: at.id} : {code: pay.location}) : null,
    empty: pay.location ? t('add.box.goes_to', {code: pay.location}) : loose ? t('add.box.stays_loose') : '',
    onPick: async ({box, cell}) => {
      const before = {code: pay.location || '', loose};
      return (await lineBoxChosen(id, cell ?? box)) ? before : null;
    },
    done: ({code}) => t('add.box.set', {code}),
    undo: async (result, before) => {
      if (!await guarded(() => send('PATCH', `/api/proposals/${id}`, {location: before.code}))) return;
      if (before.loose) add.looseLines.add(id);
      await loadAdd();
    },
  };
}

/** One box for the whole order: the shared place window picks a whole box (project boxes
 * first), then order-place writes it into every waiting line and, when `arrive`, the parcel
 * is marked as arrived. One toast with "Undo" gives the old places and the old state back. */
function orderPlace(id, arrive) {
  const item = itemOf(id);
  if (!item) return;
  openChooser('place', {
    mode: 'hint', title: t('add.order.box_title'), note: item.order_name || item.document_name || '',
    cells: false, first: (b) => Boolean(b.project_box),
    onPick: async ({box}) => {
      const code = state.boxById.get(box)?.code;
      if (!code) return null;
      const placed = await guarded(() => send('POST', `/api/intake/${id}/order-place`, {location: code}));
      if (!placed) return null;
      const turned = arrive && item.delivery !== 'arrived';
      if (turned && !await guarded(() => send('POST', `/api/intake/${id}/delivery`, {delivery: 'arrived'}))) {
        await guarded(() => send('POST', `/api/intake/${id}/order-place`, {restore: placed.previous}));
        return null;
      }
      add.openOrders.add(id);
      await loadAdd();
      return {n: placed.changed, previous: placed.previous, turned};
    },
    done: ({code}, out) => t('add.order.place_toast', {n: out.n, box: code}),
    undo: async (result, out) => {
      await guarded(() => send('POST', `/api/intake/${id}/order-place`, {restore: out.previous}));
      if (out.turned) await guarded(() => send('POST', `/api/intake/${id}/delivery`, {delivery: 'in_transit'}));
      await loadAdd();
    },
  });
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
  // One button opens the item: the thumbnail and the text are two parts of it, not two buttons.
  return `<div class="qrow" data-fx="add-q${item.id}">${ticks ? tickBox('q-tick', item.id, add.selQ.has(item.id)) : ''}
    <button type="button" class="qopen row grow" data-act="thing-open" data-v="${item.id}" title="${esc(t('add.queue.open'))}" style="gap:12px">
      ${photo ? thumb(photo) : `<span class="th none txt">${esc(t(item.kind === 'order' ? 'add.queue.order' : 'add.queue.text'))}</span>`}
      <span class="col grow" style="gap:4px;min-width:0">
        <span class="row wrap">${item.label ? `<span class="chip pt">${esc(item.label)}</span>` : ''}
          ${item.whole_box ? wholeBoxBadge(item) : item.location_hint && !item.recovery ? `<span class="chip bx">${esc(item.location_hint)}</span>` : ''}
          ${item.qty ? qtyChip({k: 'exact', n: item.qty}, false) : ''}</span>
        ${title ? `<span class="sm"><b>${esc(title)}</b></span>` : ''}
        ${item.payload_text && item.kind === 'photo' ? `<span class="sm">${esc(item.payload_text)}</span>` : ''}
        <span class="sm mut">${esc([when, item.note].filter(Boolean).join(' · '))}${item.shots?.length > 1 ? ` · ${esc(t('thing.shots', {n: item.shots.length}))}` : ''}${item.measurement && Object.keys(item.measurement).length ? ' · ⚡' : ''}</span>
      </span>
    </button>
    <span class="qbtns row">
    ${item.status === 'processing' ? '' : `<button class="btn" data-act="item-recognize" data-v="${item.id}" aria-pressed="${asked}">${icon('spark')}${esc(t('add.queue.ask'))}</button>`}
    <button class="btn icon danger" data-act="item-delete" data-v="${item.id}" data-arm="tap" aria-label="${esc(t('add.queue.remove'))}" data-tip="${esc(t('add.queue.remove'))}">${icon('trash')}</button></span>
  </div>`;
}

function outboxRow(w) {
  return `<div class="qrow" data-fx="add-o${w.id}">
    <span class="th none txt">${esc(t('out.tag'))}</span>
    <div class="col grow" style="gap:4px"><b class="sm">${esc(t('out.title'))}</b><span class="sm mut">${esc(t('out.number_later'))}</span>
      <span class="sm ${w.blocked ? 'vt' : 'mut'}">${esc(w.blocked ? t('out.blocked', {why: w.note || ''}) : t('out.will_send'))}</span></div>
    ${w.blocked
      ? `<button class="btn danger" data-act="outbox-drop" data-v="${w.id}" data-arm="tap">${icon('trash')}${esc(t('out.drop'))}</button>`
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

/** Is the assistant reading photos right now (the same test as the line below)? */
function assistantWorking() {
  const a = add.assistant;
  if (!a) return false;
  const run = (a.runs || []).find((r) => r.kind === 'recognize');
  return Boolean((a.busy && (a.busy.kind || 'recognize') === 'recognize') || (run && run.state === 'running'));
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
  // The group is one unit of work with one primary: "The parcel came" while it is on
  // the way, "Approve all" once it is here and holds several lines. A single line keeps
  // its own primary on its card.
  const lead = done ? '' : !arrived
    ? `<button class="btn pri" data-act="order-delivery" data-v="${item.id}" data-to="arrived">${esc(t('add.order.mark_arrived'))}</button>`
    : lines.length > 1 ? `<button class="btn pri" data-act="order-approve-all" data-v="${item.id}">${esc(t('add.approve_all', {n: lines.length}))}</button>` : '';
  const renameLabel = esc(t(item.order_name ? 'add.order.rename' : 'add.order.name_btn'));
  return `<section class="card col" id="order-${item.id}" style="gap:10px;padding:12px">
    <div class="row wrap" style="gap:8px">
      <span class="chip ${arrived ? 'q-h' : 'ck'}">${esc(t(arrived ? 'add.order.arrived' : 'add.order.in_transit'))}</span>
      <a class="grow plain" href="#/add/orders/${item.id}"><b>${esc(item.order_name || item.document_name || '')}</b>${item.order_name ? ` <span class="sm mut">${esc(item.document_name || '')}</span>` : ''}</a>
      <button class="btn icon" data-act="order-name" data-v="${item.id}" aria-label="${renameLabel}" data-tip="${renameLabel}">${icon('edit')}</button>
      ${item.order_ref ? `<span class="chip no">${esc(item.order_ref)}</span>` : ''}
      <span class="sm mut">${esc(timeLabel(item.created_at))}</span>
    </div>
    ${state ? `<p class="sm ${item.note ? 'vt' : 'mut'}">${esc(state)}</p>` : ''}
    ${item.note && lines.length ? `<p class="sm vt">${esc(item.note)}</p>` : ''}
    <div class="row wrap">
      ${lead}
      ${!lines.length && !done && !asked ? `<button class="btn" data-act="item-recognize" data-v="${item.id}">${icon('spark')}${esc(t('add.queue.ask'))}</button>` : ''}
      ${menuTrigger('order-more', item.id, {tip: t('menu.more_order'), plain: true})}
    </div>
    ${lines.length ? secHead({id: `order-lines-${item.id}`, act: 'order-toggle', v: item.id, title: esc(t('add.order.show_lines', {n: lines.length})), open}) : ''}
    ${open && lines.length ? `<div class="col" id="sec-order-lines-${item.id}" style="gap:inherit">${shown.map(proposalCard).join('') || `<p class="sm mut">${esc(t('add.order.no_match'))}</p>`}</div>` : ''}
  </section>`;
}

/** "⋯ More: order": the document (a link), "Still on the way" once the parcel is marked
 * as arrived, and — below the line — delete, which asks for a second tap as before. */
MENUS['order-more'] = (v) => {
  const item = itemOf(Number(v));
  const title = t('menu.more_order');
  if (!item) return {title, items: []};
  const done = item.status === 'committed';
  return {title, items: [
    item.document_url ? {href: item.document_url, blank: true, label: t('add.order.document'), icon: 'file'} : null,
    !done && add.proposals.some((p) => p.item_id === item.id) ? {act: 'order-place', v: String(item.id), label: t('add.order.place_menu'), icon: 'box'} : null,
    item.delivery === 'arrived' && !done ? {act: 'order-delivery', v: `${item.id}:in_transit`, label: t('add.order.mark_transit'), icon: 'undo'} : null,
    done ? null : {sep: true, act: 'item-delete', v: String(item.id), label: t('add.order.delete'), icon: 'trash', danger: true, arm: 'tap'},
  ].filter(Boolean)};
};

function orderList() {
  const orders = add.items.filter((i) => isOrder(i) && (i.status !== 'committed' || isToday(i.processed_at) || add.history))
    .sort((a, b) => b.id - a.id);
  return orders.length ? orders.map(orderGroup).join('') : `<div class="empty col" style="gap:6px"><b>${esc(t('add.order.empty_title'))}</b><span class="sm mut">${esc(t('add.order.empty_body'))}</span></div>`;
}

function ordersView() {
  const lines = orderProposals().length;
  return `<div class="ways">${orderWay()}</div>
    ${lines > 6 ? `<input class="inp" type="search" id="order-find" data-nodirty aria-label="${esc(t('add.order.find'))}" value="${esc(add.orderFind)}" placeholder="${esc(t('add.order.find'))}">` : ''}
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

/** The four equal tiles of a desk (the bench camera is a desk thing). No "phone photo" tile here: on a
 * computer it opened the same file picker as the gallery (P8D.5); the phone has its own "Take photo". */
function deskWays() {
  return `<div class="ways">
      <label class="way">${icon('file')}<b>${esc(t('add.way.gallery'))}</b><span class="sm mut">${esc(t('add.way.gallery_hint'))}</span>
        <input type="file" accept="image/*" multiple data-upload="intake-gallery" hidden></label>
      <button class="way" data-act="vf-add">${icon('chip')}<b>${esc(t('add.way.bench'))}</b><span class="sm mut">${esc(t('add.way.bench_hint'))}</span></button>
      <button class="way" data-act="add-text">${icon('edit')}<b>${esc(t('add.way.text'))}</b><span class="sm mut">${esc(t('add.way.text_hint'))}</span></button>
      <a class="way" href="#/add/manual">${icon('plus')}<b>${esc(t('add.way.manual'))}</b><span class="sm mut">${esc(t('add.way.manual_hint'))}</span></a>
    </div>
    <div class="row"><button type="button" class="btn quiet" data-act="wb-add">${icon('box')}${esc(t('wb.add'))}</button></div>`;
}

/** The phone (P6.8): one obvious "Take photo" in the bar above the tab bar (it stays while the queue grows
 * under it, so the next photo is one tap away) and three quiet ways in one row. No bench camera here. */
function phoneWays() {
  const take = preciseCamera()
    ? `<button type="button" class="btn pri big" data-act="phone-cam">${icon('camera')}${esc(t('add.phone.take'))}</button>`
    : `<label class="btn pri big">${icon('camera')}${esc(t('add.phone.take'))}<input type="file" accept="image/*" capture="environment" data-upload="intake-photo" hidden></label>`;
  return `<div class="actbar addbar">${take}</div>
    <div class="row addother" role="group" aria-label="${esc(t('add.phone.other'))}">
      <label class="btn quiet">${icon('file')}${esc(t('add.way.gallery'))}<input type="file" accept="image/*" multiple data-upload="intake-gallery" hidden></label>
      <button type="button" class="btn quiet" data-act="add-text">${icon('edit')}${esc(t('add.way.text'))}</button>
      <a class="btn quiet" href="#/add/manual">${icon('plus')}${esc(t('add.way.manual'))}</a>
    </div>
    <div class="row addwb"><button type="button" class="btn quiet" data-act="wb-add">${icon('box')}${esc(t('wb.add'))}</button></div>`;
}

/** The photos on their way (and, until the lists are read again, the ones just sent). */
function sendRow(e) {
  const failed = e.state === 'error';
  return `<div class="qrow sendrow" data-send="${e.key}" data-state="${e.state}">
    ${e.thumb ? `<span class="th"><img src="${esc(e.thumb)}" alt="" width="56" height="56"></span>` : `<span class="th none txt">${icon('image')}</span>`}
    <div class="col grow" style="gap:4px;min-width:0"><b class="sm">${esc(e.name)}</b>
      <span class="pgbar" aria-hidden="true"><i style="width:${Math.round(e.pct * 100)}%"></i></span>
      <span class="sm ${failed ? 'vt' : 'mut'} pgtext" role="status">${esc(progressText(e))}</span></div>
    ${failed ? `<button class="btn" data-act="send-retry" data-v="${e.key}">${esc(t('out.retry'))}</button>
      <button class="btn danger" data-act="send-discard" data-v="${e.key}" data-arm="tap">${icon('trash')}${esc(t('out.drop'))}</button>` : ''}
  </div>`;
}

function sendingRows() {
  if (!sending.list.length) return '';
  return `<div class="card col sendbox" style="gap:4px;padding:8px">${sending.list.map(sendRow).join('')}</div>`;
}

/** Redraw only the box of photos on their way (not the whole screen: with a long queue that is 0.2-0.3 s
 * on a phone). Anywhere but on Add the rows wait; they are drawn with the screen when you come back. */
hooks.drawSending = () => {
  if (!onAddScreen() || !add.loaded) return;
  const html = sendingRows();
  const box = document.querySelector('#view .sendbox');
  if (!html) { box?.remove(); return; }
  // A row that was not there a moment ago fades in; a progress update (the same rows again) never does.
  const had = new Set([...(box?.querySelectorAll('[data-send]') || [])].map((r) => r.dataset.send));
  if (box) box.outerHTML = html;
  else {
    const anchor = document.querySelector('#view .addother, #view .ways');
    if (!anchor) { hooks.render(); return; }
    anchor.insertAdjacentHTML('afterend', html);
  }
  for (const row of document.querySelectorAll('#view .sendbox [data-send]')) {
    if (!had.has(row.dataset.send)) play(row, 'fx-enter');
  }
};

export function addView() {
  if (!add.loaded) {
    // Every redraw before the first answer used to queue another full load (the five lists twice on a cold open).
    if (!add.loading && !add.asked) { add.asked = true; loadAdd(); }
    return `${loading()}`;
  }
  const s = queueSections();
  const groups = new Set(s.proposals.map((p) => p.item_id));
  const checking = add.slots.filter((e) => e.stage === 'check').length;
  const todoCount = s.todo.length + outbox.waiting.length;
  const empty = !s.proposals.length && !todoCount && !s.queued.length && !s.place.length;
  const box = (rows, id = '') => `<div class="card col"${id ? ` id="sec-${id}"` : ''} style="gap:4px;padding:8px">${rows}</div>`;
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
    ${PHONE.matches ? phoneWays() : deskWays()}
    ${sendingRows()}
    ${empty ? '' : `<div class="qstrip" aria-label="${esc(t('add.strip.title'))}">
      <span class="lbl">${esc(t('add.strip.title'))}</span>
      <span class="qs"><span class="st busy${assistantWorking() && motionOn() ? ' working' : ''}"></span>${esc(t('add.strip.recognizing'))} <b>${number(s.queued.length)}</b></span>
      <span class="qs"><span class="dia"></span>${esc(t('add.strip.ready'))} <b>${number(s.proposals.length)}</b></span>
      <span class="qs"><span class="ring"></span>${esc(t('add.strip.phone'))} <b>${number(outbox.waiting.length)}</b></span>
      <span class="qs"><span class="ring dashed"></span>${esc(t('add.strip.waiting'))} <b>${number(s.todo.length)}</b></span></div>`}
    ${empty ? `<div class="empty col" style="gap:6px"><b>${esc(t('add.empty_title'))}</b><span class="sm mut">${esc(t('add.empty_body'))}</span></div>` : ''}
    ${s.proposals.length ? `<section class="col" style="gap:12px">
      <div class="row wrap" style="justify-content:space-between">
        <h2 class="h2">${esc(t('add.sec.approve', {n: s.proposals.length}))}</h2>
        <span class="row wrap">
          ${s.proposals.length > 1 ? `<button class="btn" data-act="prop-approve-all">${esc(t('add.approve_all', {n: s.proposals.length}))}</button>` : ''}
          <button class="btn" data-act="prop-places" data-tip="${esc(t('add.places.tip'))}">${icon('box')}${esc(t('add.places.btn'))}</button>
        </span>
      </div>
      <p class="sm mut kbdhint">${esc(t('add.keys'))}</p>
      ${s.proposals.length > 1 ? bulkBar(add.selP, s.proposals.map((p) => p.id), 'prop-tick-all', (n) => `
        <button class="btn pri" data-act="prop-approve-sel">${esc(t('add.approve_sel', {n}))}</button>
        <button class="btn" data-act="prop-reject-sel">${esc(t('add.reject_sel', {n}))}</button>`, t('add.bulk_hint'), 'prop-tick-none') : ''}
      ${s.proposals.map(proposalCard).join('')}
    </section>` : ''}
    ${add.used.length ? `<p class="sm mut">${esc(t('add.slots_line', {used: add.used.length, check: checking, place: s.place.length, next: add.slotSuggestion || '—'}))}</p>` : ''}
    ${todoCount ? `<section class="col" style="gap:8px">
      <h2 class="h2">${esc(t('add.sec.todo', {n: todoCount}))}</h2>
      <p class="sm mut">${esc(t('add.queue.hint'))}</p>
      ${s.todo.length > 1 ? bulkBar(add.selQ, s.todo.map((i) => i.id), 'q-tick-all', (n) => `
        <button class="btn" data-act="q-recognize-sel">${icon('spark')}${esc(t('add.recognize_sel', {n}))}</button>
        <button class="btn danger" data-act="q-delete-sel" data-v="${n}" data-arm="tap">${icon('trash')}${esc(t('add.delete_sel', {n}))}</button>`, t('add.bulk_q_hint'), 'q-tick-none') : ''}
      ${box(outbox.waiting.map(outboxRow).join('') + s.todo.map((i) => queueRow(i, s.todo.length > 1)).join(''))}</section>` : ''}
    ${s.queued.length ? `<section class="col" style="gap:8px">
      <h2 class="h2">${esc(t('add.sec.queued', {n: s.queued.length}))}</h2>
      ${secHead({id: 'queued', act: 'queued-toggle', v: '', open: add.queuedOpen, cls: 'card addfold',
        title: `<b>${esc(t('add.queued.count', {n: s.queued.length}))}</b><span class="sm mut">${esc(assistantLine())}</span>`})}
      ${add.queuedOpen ? box(s.queued.map((i) => queueRow(i)).join(''), 'queued') : ''}</section>` : ''}
    ${s.done.length || add.history ? `<section class="col" style="gap:8px">
      ${secHead({id: 'done', act: 'done-toggle', v: '', open: add.doneOpen, cls: 'card addfold', title: esc(t(add.history ? 'add.sec.history' : 'add.sec.done', {n: s.done.length}))})}
      ${add.doneOpen ? box(`${s.done.flatMap((i) => (i.created_parts || [])
        .map((r) => (r.part_id
          ? `<div class="qrow" data-act="part-peek" data-v="${r.part_id}">${icon('check')}<span class="grow">${partLink(r.part_id, r.name || '')}</span>${peekBtn(r.part_id, r.name || '')}</div>`
          : `<div class="qrow">${icon('check')}<span class="grow">${esc(r.name || '')}</span></div>`))).join('') || `<p class="mut sm" style="padding:8px">${esc(t('add.done_empty'))}</p>`}
        ${add.history ? '' : `<button class="btn" data-act="add-history">${esc(t('add.history'))}</button>`}`, 'done') : ''}</section>` : ''}`;
}

/* --- manual add ---------------------------------------------------------- */

function readForm() {
  const form = document.querySelector('form[data-form="manual"]');
  if (!form) return;
  const data = new FormData(form);
  for (const key of Object.keys(EMPTY_FIELDS)) if (data.has(key)) manual.fields[key] = String(data.get(key));
  if (data.has('qkind')) {
    const q = readQty(data);
    manual.qty = {kind: q.kind, n: q.n ?? ''};
  }
  const more = form.querySelector('details[data-pf-more]');
  if (more) manual.more = more.open;
  if (form.querySelector('[name=label]')) manual.label = data.get('label') === 'on';
  const q = document.getElementById('what');
  if (q) manual.q = q.value;
}

// The same search and order as every part finder (choose-part.js); one character is enough here.
function localHits(q) {
  return matchParts(q, {min: 1}).slice(0, 5);
}

function supplierRow(hit, i) {
  const on = manual.chosen?.kind === 'supplier' && manual.chosen.hit === hit;
  return `<button type="button" class="hit${on ? ' on' : ''}" data-act="manual-supplier" data-v="${i}">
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
        <button type="button" class="btn" data-act="manual-existing" data-v="${p.id}">${esc(t('manual.add_to_this'))}</button></div>`).join('')}</div>
      <p class="sm mut">${esc(t('manual.same_part_hint'))}</p>` : ''}
    <div class="row wrap" style="justify-content:space-between"><span class="lbl">${esc(t('manual.from_suppliers'))}</span>
      ${manual.supAsked === q ? '' : `<button type="button" class="btn" data-act="manual-search">${icon('search')}${esc(t('manual.search_suppliers'))}</button>`}</div>
    ${manual.supLoading ? `${loading(1)}` : ''}
    <div class="col" style="gap:6px">${sup.map(supplierRow).join('')}</div>
    ${manual.supAsked === q && !manual.supLoading && !sup.length ? `<p class="sm mut">${esc(t('manual.no_supplier_hits'))}</p>` : ''}
    ${errors.map((e) => `<p class="sm vt">${esc(t('manual.supplier_failed', {name: e.name, error: e.error}))}</p>`).join('')}`;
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

// The box where most parts of the category lie is the place window's proposed row
// (stage 4, P4.5), no longer a chip under the field.
function boxChoices() {
  const chosen = manual.box != null ? state.boxById.get(manual.box) : null;
  return boxField({box: chosen, pick: 'manual-pick', clear: 'manual-box', v: ''});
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
        <button class="btn pri" data-act="manual-next" data-tip="${esc(t('manual.add_next_tip'))}">${esc(t('manual.add_next'))}</button>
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
      ${done.direct && !done.merged ? `<p class="sm mut">${esc(t('manual.done_assistant'))}</p>` : ''}
      ${partRow(card.row)}
      <div class="row wrap">
        <a class="btn" href="#/part/${card.id}">${esc(t('manual.open_card'))}</a>
        <button class="btn pri" data-act="manual-next" data-tip="${esc(t('manual.add_next_tip'))}">${esc(t('manual.add_next'))}</button>
      </div></div>`;
}

function photosBlock() {
  return `<section class="card col" style="gap:10px"><span class="lbl">${esc(t('manual.step.photos'))}</span>
    <p class="sm mut">${esc(t('manual.photos_hint'))}</p>
    <div class="strip row wrap">${manual.photos.map((p, i) => `<span class="shot">${`<span class="th lg">${p.url ? `<img src="${esc(p.url)}" alt="">` : ''}</span>`}
      <button type="button" class="btn icon" data-act="manual-photo-del" data-v="${i}" aria-label="${esc(t('card.photo_remove'))}" data-tip="${esc(t('card.photo_remove'))}">${icon('close')}</button></span>`).join('')}
      <button type="button" class="btn quiet" data-act="manual-photo-add">${icon('camera')}${esc(t('manual.photo_add'))}</button></div></section>`;
}

/** What a direct add still lacks (step 7): the name, a box, a department (a chosen category implies
 * it; a hub with one department needs no choice). */
function directMissing() {
  const missing = [];
  if (!(manual.fields.name.trim() || manual.q.trim())) missing.push('name');
  if (manual.box == null) missing.push('box');
  if (manual.fields.section === '' && manual.fields.category === '' && sections().length !== 1) missing.push('section');
  return missing;
}

/** Which way the submit goes: more pieces of a part you have, a new part written at once
 * ('direct', P5.3) or a new part sent to the assistant ('review'). */
function submitPath() {
  if (manual.chosen?.kind === 'existing') return 'existing';
  return directMissing().length ? 'review' : 'direct';
}

/** The texts of the path: [first button, second button, the line above them, the preview line]. */
function pathWords(path) {
  if (path === 'existing') return ['manual.save_existing_next', 'manual.save_existing', 'manual.check_existing', ''];
  if (path === 'direct') return ['manual.direct_next', 'manual.direct_save', 'manual.direct_hint', 'manual.preview_direct'];
  return ['manual.save_next', 'manual.save', '', 'manual.preview_review'];
}

function pathHint(path) {
  const key = pathWords(path)[2];
  if (key) return t(key);
  return t('manual.missing', {what: directMissing().map((k) => t(`manual.missing_${k}`)).join(t('manual.missing_join'))});
}

/** The two submit buttons and the line above them, for the path the form is on now. */
function submitBar() {
  const path = submitPath();
  const words = pathWords(path);
  // The first submit button is what Enter in a field presses: "…and the next one" (fast typing).
  return `<p class="sm mut" id="manual-path">${esc(pathHint(path))}</p>
    <div class="row wrap end"><div class="actbar manualbar">
      <button type="submit" class="btn" name="go" value="next" data-tip="${esc(t('manual.add_next_tip'))}">${esc(t(words[0]))}</button>
      <button type="submit" class="btn pri" name="go" value="done">${esc(t(words[1]))}</button></div></div>`;
}

/** The preview card's line "At once in the inventory" / "For review" (desk). */
function previewMode(path) {
  const key = pathWords(path)[3];
  return key ? `<p class="sm" id="manual-mode">${esc(t(key))}</p>` : '';
}

/** Typing the name or switching the department changes the buttons, the line above them and the
 * preview line in place (no redraw: the focus stays in the field). */
function patchSubmitBar() {
  const bar = document.querySelector('.manualbar');
  if (!bar) return;
  const path = submitPath();
  const words = pathWords(path);
  const set = (sel, text) => { const el = document.querySelector(sel); if (el && el.textContent !== text) el.textContent = text; };
  set('#manual-path', pathHint(path));
  set('.manualbar > .btn[value=next]', t(words[0]));
  set('.manualbar > .btn[value=done]', t(words[1]));
  const mode = document.getElementById('manual-mode');
  if (mode) mode.textContent = words[3] ? t(words[3]) : '';
}

/** "Together N in this box" for more pieces of a part you have, from the amount typed now. */
function totalText(existing) {
  if (!existing || manual.qty.kind === 'some' || existing.q.n == null || manual.box == null) return '';
  if (!existing.locs.some((l) => l.box === manual.box)) return '';
  return t('manual.total', {n: number(existing.q.n + (Number(manual.qty.n) || 0))});
}

/** Typing in the form (the amount, the name) changes only the lines that depend on it. */
export function manualLive() {
  readForm();
  const existing = manual.chosen?.kind === 'existing' ? state.byId.get(manual.chosen.id) : null;
  const total = document.getElementById('manual-total');
  if (total) total.textContent = totalText(existing);
  patchSubmitBar();
}

registerPartForm('manual', {
  sync: () => readForm(),
  // (only the keys the add sends: the category window also gives the label as `categoryText`)
  patch: (changes) => {
    readForm(); // (the name typed so far counts for the direct path)
    for (const [k, v] of Object.entries(changes)) if (k in EMPTY_FIELDS) manual.fields[k] = v;
    patchSubmitBar();
  },
  note: () => manual.fields.name || manual.q || '',
  assistant: true,
});

export function manualView() {
  if (!state.snap) return `${loading()}`;
  if (manual.done) return doneView();
  if (!manual.nextLabel) loadNextLabel();
  const existing = manual.chosen?.kind === 'existing' ? state.byId.get(manual.chosen.id) : null;
  const chosenHit = manual.chosen?.kind === 'supplier' ? manual.chosen.hit : null;
  const box = manual.box != null ? state.boxById.get(manual.box) : null;
  const phone = PHONE.matches;
  const opts = {form: 'manual', catAssistant: true, sectionNone: true, rows: 2};

  const what = existing
    ? `<div class="row wrap">${partRow(existing)}<button type="button" class="btn" data-act="manual-unchoose">${esc(t('manual.other_part'))}</button></div>`
    : `<label class="search">${icon('search')}<input id="what" value="${esc(manual.q)}" placeholder="${esc(t('manual.what_placeholder'))}" autocomplete="off"></label>
       ${chosenHit ? `<p class="row wrap sm"><span class="dia t"></span>${esc(t('manual.from_catalogue', {name: chosenHit.supplier_name, mpn: chosenHit.mpn || chosenHit.name}))}
         <button type="button" class="btn" data-act="manual-unchoose">${esc(t('manual.other_result'))}</button></p>` : ''}
       <div class="col" id="hits" style="gap:8px">${hitsHtml()}</div>
       ${partFieldsHtml(manual.fields, {...opts, group: 'main'})}`;

  // The rarer fields: a card on a desk; on a phone the same fields fold behind "More fields",
  // unfolded by themselves when one of them has a value (e.g. from a supplier's record).
  const filled = MORE.some((k) => String(manual.fields[k] || '').trim());
  const details = existing ? '' : phone
    ? partFieldsHtml(manual.fields, {...opts, group: 'more', fold: true, open: manual.more || filled})
    : `<section class="card col" style="gap:12px"><span class="lbl">${esc(t('manual.step.details'))}</span>
        ${partFieldsHtml(manual.fields, {...opts, group: 'more'})}</section>`;

  const qtyCard = `<section class="card col" style="gap:12px"><span class="lbl">${esc(t('manual.step.qty'))}</span>
      ${qtyControl(manual.qty, {approx10: true})}
      <p class="sm" id="manual-total">${esc(totalText(existing))}</p></section>`;
  const whereCard = `<section class="card col" style="gap:8px"><span class="lbl">${esc(t('manual.step.where'))}</span>${boxChoices()}
            ${existing ? `<label class="row sm"><input type="checkbox" name="label"${manual.label ? ' checked' : ''}>
              ${esc(t('manual.label', {label: manual.nextLabel || 'P…'}))}</label>`
              : `<p class="sm">${esc(t('manual.label_review', {label: manual.nextLabel || 'P…'}))}</p>`}</section>`;
  const head = `<nav class="crumb">${backLink('#/add')}<a href="#/add">${esc(t('nav.add_queue'))}</a> › <span>${esc(t('add.way.manual'))}</span></nav>`;

  if (phone) {
    // One screen (P5.4): name, department, category, amount, box, photo; the rest folded.
    return `${head}
      <div class="col" style="gap:6px"><span class="lbl">${esc(t('add.way.manual'))}</span>
        <h1 class="h1">${esc(t(existing ? 'manual.title_existing' : 'manual.title'))}</h1></div>
      <form class="manual phone" data-form="manual" autocomplete="off"><div class="col" style="gap:16px">
        <section class="card col" style="gap:12px"><span class="lbl">${esc(t('manual.step.what'))}</span>${what}</section>
        ${qtyCard}${whereCard}
        ${existing ? '' : photosBlock()}
        ${details}
        ${submitBar()}</div></form>`;
  }

  return `${head}
    <div class="row wrap" style="justify-content:space-between;gap:16px"><div class="col" style="gap:6px"><span class="lbl">${esc(t('add.way.manual'))}</span>
      <h1 class="h1">${esc(t(existing ? 'manual.title_existing' : 'manual.title'))}</h1></div>${modeSwitch('one')}</div>
    <form class="manual" data-form="manual" autocomplete="off">
      <div class="col" style="gap:16px">
        <section class="card col" style="gap:12px"><span class="lbl">${esc(t('manual.step.what'))}</span>${what}</section>
        ${existing ? '' : photosBlock()}
        <div class="blocks">${qtyCard}${whereCard}</div>
        ${details}
        ${submitBar()}
      </div>
      <aside class="card col preview" style="gap:10px"><span class="lbl">${esc(t('manual.preview'))}</span>
        <h3 class="h3">${esc(existing ? existing.name : manual.fields.name || manual.q || '—')}</h3>
        <div class="row wrap">${manual.qty.kind === 'some' ? qtyChip({k: 'some'}) : qtyChip({k: manual.qty.kind, n: Number(manual.qty.n) || 0})}
          ${box ? `<span class="chip bx">${esc(box.code)}</span>` : `<span class="chip bx loose">${esc(t('box.loose'))}</span>`}
          ${manual.label && manual.nextLabel ? `<span class="chip pt">${esc(manual.nextLabel)}</span>` : ''}</div>
        ${existing ? '' : previewMode(submitPath())}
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
  patchSubmitBar();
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
      manual = freshManual({box: manual.box, section: manual.fields.section, more: manual.more});
      loadNextLabel();
    } else manual.done = out;
    return;
  }
  // A new part goes to the assistant for a proposal, like a photo does, or (direct) to the inventory.
  if (!manual.fields.name.trim()) manual.fields.name = manual.q.trim();
  const hit = manual.chosen?.kind === 'supplier' ? manual.chosen.hit : null;
  const direct = submitPath() === 'direct';
  const only = sections().length === 1 ? sections()[0].id : null;
  const spec = {
    ...manual.fields,
    section: manual.fields.section !== '' ? Number(manual.fields.section)
      : direct && manual.fields.category === '' ? only : null,
    category: manual.fields.category === '' ? null : Number(manual.fields.category),
    quantity,
    box: manual.box,
    supplier: hit ? {key: hit.supplier, id: hit.id, url: hit.url, name: hit.supplier_name} : null,
  };
  const body = new FormData();
  body.append('spec', JSON.stringify(spec));
  for (const p of manual.photos) body.append('photos', p.file, p.file.name || 'photo.jpg');
  if (direct) { await submitDirect(body, go); return; }
  const item = await guarded(() => send('POST', '/api/hub/parts', body));
  if (!item) return;
  add.loaded = false; // the Add screen shows the new item next time
  dropPhotos();
  if (go === 'next') {
    toast(t('manual.sent_toast', {label: item.label}));
    manual = freshManual({box: manual.box, section: manual.fields.section, more: manual.more});
    loadNextLabel();
  } else {
    manual.done = {review: item};
  }
}

/** A new part written at once (P5.3). A similar part (409) opens the window that asks whether it is
 * the same one; any other refusal is the red toast of `guarded` and the form keeps everything typed. */
async function submitDirect(body, go) {
  let stop = null;
  const out = await guarded(async () => {
    try {
      return await send('POST', '/api/hub/parts/direct', body);
    } catch (error) {
      if (error.status === 409 && error.body?.similar?.length && error.body.proposal_id != null) { stop = error.body; return null; }
      throw error;
    }
  });
  if (stop) {
    manual.pending = {id: stop.proposal_id, go};
    state.sheet = {kind: 'prop-similar', id: stop.proposal_id, similar: stop.similar, name: manual.fields.name};
    redrawSheet();
    return;
  }
  if (out) finishDirect(out, go);
}

/** The part is in the inventory: the done screen (or a fresh form) and the "Undo" toast. */
function finishDirect(out, go) {
  add.loaded = false;
  dropPhotos();
  replaceRow(out.card.row);
  undoToast(t('manual.added_toast', {name: out.card.name, label: out.label || ''}), out);
  manual.pending = null;
  if (go === 'next') {
    manual = freshManual({box: manual.box, section: manual.fields.section, more: manual.more});
    loadNextLabel();
  } else manual.done = {...out, direct: true};
}

/** The similar-part window of a direct add belongs to the manual form while that is on screen. */
const pendingHere = (id) => manual.pending?.id === id && /^#\/add\/manual/.test(location.hash);

hooks.sheetClosing = (sheet) => {
  if (sheet?.kind !== 'prop-similar' || !pendingHere(sheet.id)) return;
  // The part lives on the Add screen now: a form that kept everything would send it a second time.
  dropPhotos();
  manual = freshManual({box: manual.box, section: manual.fields.section, more: manual.more});
  loadNextLabel();
  toast(t('manual.waits'));
};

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

/** "You have it: X — adds to its stock": a link to that part's card when the
 * proposal's reference names a part (P3.4), else the plain chip. */
function haveChip(existing) {
  const text = esc(t('add.already_have', {name: existing.name}));
  const id = partFrom([existing.iri]);
  return id != null && state.byId.has(id)
    ? `<a class="chip q-h have" href="#/part/${id}" data-act="peek-full">${text}</a>`
    : `<span class="chip q-h have">${text}</span>`;
}

/** Our own photo for one card (an order line): replaces the shop's picture on it. */
export async function linePhoto(pid, file) {
  const form = new FormData();
  form.append('photo', file, file.name || 'photo.jpg');
  const out = await guarded(() => send('POST', `/api/proposals/${pid}/photo`, form), t('card.saved'));
  await loadAdd();
  return out || null;
}

/** A bag label for the part just approved (ADR-040), from the bench printer.
 * Returns `{ok, reason}`; `quiet` leaves both toasts to the caller (the approval says it all in one).
 * A failure offers "Print label" again, so the label is not lost when the printer was off (P5.8). */
async function printBag(partId, quiet = false) {
  let reason = '';
  const out = await runWrite(
    () => send('POST', '/api/hub/labels/print', {part_id: partId, template: 'bag'}),
    {hub: true, onError: (error) => { reason = error.message; }},
  );
  if (!quiet) {
    if (out) toast(t('add.label_printed'));
    else toast(t('add.label_failed', {reason: reason || '?'}), true, retryPrint(partId));
  }
  return {ok: Boolean(out), reason};
}

const retryPrint = (partId) => ({label: t('add.label_retry'), act: 'prop-print-retry', v: partId});

/** Save the place the card shows (P5.8) so that approving puts the thing there. A place that is
 * already saved (`chosen`) needs nothing; one only shown as known or proposed is written first,
 * the same request "Put it there" sends. `done` (a Set of item ids) keeps a shared hint of
 * one item from being written twice. Throws like `send`. Returns true when a place goes with it. */
async function savePlace(p, item, done = new Set()) {
  const go = item ? readyPlace(p, item) : null;
  if (!go) return false;
  if (go.mode === 'set-item' && !done.has(item.id)) {
    const form = new FormData();
    form.append('text', go.code);
    await send('POST', `/api/intake/${item.id}/location`, form);
    done.add(item.id);
  } else if (go.mode === 'set-line') {
    await send('PATCH', `/api/proposals/${p.id}`, {location: go.code});
  }
  return true;
}

/** One card's approve with the shown place (P5.8): place first, then approve, with or without the label. */
async function placeThenApprove(id, print) {
  const p = add.proposals.find((x) => x.id === id);
  const item = p ? itemOf(p.item_id) : null;
  const go = p && item ? readyPlace(p, item) : null;
  if (go && go.mode !== 'chosen') {
    if (!await guarded(() => savePlace(p, item))) return;
    await loadAdd();
  }
  await approve(id, undefined, print);
}

/** What the card's primary does (the button, and Enter on the selected card). */
async function approvePrimary(id) {
  const p = add.proposals.find((x) => x.id === id);
  const kind = p ? approveKind(p, itemOf(p.item_id)) : 'plain';
  if (kind === 'plain') { await approve(id); return; }
  await placeThenApprove(id, kind === 'put-print');
}

/** How many of these cards have a place shown that approving puts them into, and how many do not. */
function placeCounts(proposals) {
  const placed = proposals.filter((p) => readyPlace(p, itemOf(p.item_id))).length;
  return {placed, bare: proposals.length - placed};
}

async function approve(id, decision, print = false) {
  const p = add.proposals.find((x) => x.id === id);
  const item = p ? itemOf(p.item_id) : null;
  // Where it goes, for "same box as last time" on the next card (P1.7). A piece
  // from recovery goes to its temporary slot, which is no choice of a box.
  const placed = !item || (item.recovery && !item.recovery.bag) ? ''
    : item.kind === 'order' ? String(p?.payload?.location || '') : String(item.location_hint || '');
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
  if (similar) { state.sheet = {kind: 'prop-similar', id, similar, name: state.sheet?.name}; redrawSheet(); return; }
  if (!out) return;
  state.sheet = null;
  // The answer of a direct add stopped by a similar part: the same done screen as an add without a stop.
  if (out.direct && pendingHere(id)) { finishDirect(out.direct, manual.pending.go); return; }
  if (placed) add.lastBox = placed;
  const name = p?.payload?.name || '';
  const merged = p?.action === 'merge';
  const part = partFrom(out.created);
  // A new part with no box yet: offer to put it in one, as Warsztat does.
  const offer = part && !merged && !item?.location_hint && !item?.recovery;
  // Print first, then one toast: a second toast would replace this one and take
  // its "Put in a box" button away — the bag could not go into K01 (Piotr, 2026-11-20).
  let printed = false;
  let failed = null;
  const target = part || partFrom([p?.existing?.iri]);
  if (print && target) {
    const result = await printBag(target, true);
    printed = result.ok;
    if (!printed) failed = result.reason || '?';
  }
  let message = merged ? t('add.approved_merge', {name: p.existing?.name || name}) : t('add.approved_new', {name});
  if (printed) message += ` · ${t('add.label_printed')}`;
  // One toast that says both: approved and placed, label not printed — with the way to print it later.
  if (failed !== null) message += ` · ${t('add.label_failed', {reason: failed})} ${t('add.label_later')}`;
  const warnings = out.warnings || [];
  if (warnings.length) message += ` · ${warnings.join(' · ')}`;
  toast(message, warnings.length > 0 || failed !== null,
    failed !== null ? retryPrint(target)
      : offer ? {label: t('add.assign_box'), act: 'prop-assign', v: part, stay: printed} : null);
  askMove();
  await loadAdd();
  hooks.reload?.();
}

async function placeLot(lot, body) {
  const e = add.slots.find((x) => x.lot_id === lot) || {};
  const out = await guarded(() => send('POST', `/api/recovery/lots/${lot}/place`, body));
  if (!out) return null;
  // One history operation (also when merged): "Undo" puts the piece back in its slot.
  undoToast(t(out.merged ? 'add.place.done_merged' : 'add.place.done', {box: out.box || '', slot: e.slot || ''}), out);
  state.sheet = null;
  if (e.part_id) {
    const card = await getJson(`/api/warsztat/parts/${e.part_id}`).catch(() => null);
    if (card) replaceRow(card.row);
  }
  await loadAdd();
  return out;
}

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
    await approvePrimary(add.sel); // the selected card's primary, as its button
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

/* The shared place window and card (stage 4, P4.5) answer "Assign a box", "Here" and
   "Other…" with the same requests the box list sent. */

// A place for an order line: the box goes into that line's card (a hint until approval).
async function lineBoxChosen(pid, target) {
  const box = state.boxById.get(target);
  const out = await guarded(() => send('PATCH', `/api/proposals/${pid}`, {location: box?.code || ''}));
  if (!out) return null;
  add.looseLines.delete(pid);
  await loadAdd();
  return out;
}

// A place for an everyday item: where the thing lies (a hint until approval).
async function itemBoxChosen(iid, target) {
  const box = state.boxById.get(target);
  const form = new FormData();
  form.append('text', box?.code || '');
  const out = await guarded(() => send('POST', `/api/intake/${iid}/location`, form));
  if (!out) return null;
  add.looseItems.delete(iid);
  await loadAdd();
  // A bag or a box without compartments that lies in nothing yet: the same
  // window once more — "Close", or the box this container goes into (owner,
  // 2026-11-24: two things in bag T09, the bag into a box, in one go).
  if (box && box.parent == null && !(box.layout?.cells || []).length && !box.recovery) {
    openBoxParent(box.id, {
      title: box.name, note: `${t('pick.bag_set', {code: box.code})} ${t('pick.bag_into', {code: box.code})}`,
      none: false, current: null, doneButton: t('pick.bag_done'),
    });
  }
  return out;
}

export function makeActions() {
  return {
    // Every approve variant puts the thing into the place the card shows (P5.8): they differ
    // in the label only. Without a shown place they approve as they are.
    'prop-approve': async (v) => { await placeThenApprove(Number(v), false); },
    'prop-put': async (v) => { await placeThenApprove(Number(v), false); },
    // "Approve without a place": on purpose. A hint already saved on the card goes first
    // (what "Without a box" does); a place only shown is simply not saved.
    'prop-approve-bare': async (v) => {
      const id = Number(v);
      const p = add.proposals.find((x) => x.id === id);
      const item = p ? itemOf(p.item_id) : null;
      const go = p && item ? readyPlace(p, item) : null;
      if (go?.mode === 'chosen') {
        const clear = item.kind === 'order'
          ? () => send('PATCH', `/api/proposals/${id}`, {location: ''})
          : () => { const form = new FormData(); form.append('text', ''); return send('POST', `/api/intake/${item.id}/location`, form); };
        if (!await guarded(clear)) return;
        await loadAdd();
      }
      await approve(id);
    },
    'prop-print-retry': async (v) => { await printBag(Number(v)); },
    // The shared photo window (stage 4, P4.1); the photo goes to the order line as before.
    'line-photo-src': (v) => {
      const pid = Number(v);
      openChooser('photo', {title: t('add.line_photo'), onPick: async ({files}) => (await linePhoto(pid, files[0])) || null});
    },
    'prop-approve-print': async (v) => { await placeThenApprove(Number(v), true); },
    // The primary button when the place is known: save the place if it was only shown
    // as known or proposed, then approve and print the bag label in one go (P1.2).
    'prop-place-approve': async (v) => { await placeThenApprove(Number(v), true); },
    // "Same box as last time" (P1.7): the place of the previous approval goes onto this card.
    // Menu item (v = the item id, or `line:{id}` for an order line); a button of the old kind sent data-line.
    'prop-prev-box': async (v, el) => {
      const code = add.lastBox;
      if (!code) return false;
      const line = Boolean(el?.dataset.line) || String(v).startsWith('line:');
      const id = Number(String(v).replace(/^line:/, ''));
      let out;
      if (line) {
        out = await guarded(() => send('PATCH', `/api/proposals/${id}`, {location: code}), t('add.box.set', {code}));
      } else {
        const form = new FormData();
        form.append('text', code);
        out = await guarded(() => send('POST', `/api/intake/${id}/location`, form), t('add.box.set', {code}));
      }
      if (out) { (line ? add.looseLines : add.looseItems).delete(id); await loadAdd(); }
      return undefined;
    },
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
    // The primary button names the target in data-to; the menu item carries `{id}:{target}` in v.
    'order-delivery': async (v, el) => {
      const [id, named] = String(v).split(':');
      const to = el.dataset.to || named;
      // "The parcel came" first asks where the parcel lies (one question, then the call).
      if (to === 'arrived') { state.sheet = {kind: 'order-arrive', item: Number(id)}; return undefined; }
      const out = await guarded(() => send('POST', `/api/intake/${id}/delivery`, {delivery: to}));
      if (out) {
        if (to === 'arrived') add.openOrders.add(Number(id));
        toast(t(to === 'arrived' ? 'add.order.arrived_toast' : 'add.order.transit_toast'));
        await loadAdd();
      }
      return undefined;
    },
    'order-arrive-each': async (v) => {
      state.sheet = null;
      const id = Number(v);
      const out = await guarded(() => send('POST', `/api/intake/${id}/delivery`, {delivery: 'arrived'}));
      if (out) {
        add.openOrders.add(id);
        toast(t('add.order.arrived_toast'));
        await loadAdd();
      }
      return undefined;
    },
    'order-arrive-box': (v) => { state.sheet = null; orderPlace(Number(v), true); return undefined; },
    'order-place': (v) => { orderPlace(Number(v), false); return undefined; },
    'order-approve-all': async (v, el) => {
      if (!confirmTap(el, {label: t('common.tap_again_approve'), icon: 'check'})) return false;
      // Places shown on its lines go in first (P5.8), the same rule as everywhere; no labels.
      const out = await guarded(async () => {
        const lines = add.proposals.filter((x) => x.item_id === Number(v));
        for (const p of lines) await savePlace(p, itemOf(Number(v)));
        return send('POST', `/api/intake/${v}/approve`);
      });
      if (out) {
        toast(`${t('add.approved')} ${t('add.where_counts', placeCounts(add.proposals.filter((x) => x.item_id === Number(v))))}`);
        for (const w of out.warnings || []) toast(w, true);
      }
      await loadAdd();
      hooks.reload?.();
      return undefined;
    },
    // "Put it there" for one order line (the place card's "Here"): the box goes into
    // that line's card. A proposed new box goes through the creator (P4.6).
    'prop-line-box': async (v) => {
      const id = Number(v);
      if (!add.proposals.some((x) => x.id === id)) return false;
      await inlinePick(`line:${id}`, null, linePlaceOpts(id));
      return false;
    },
    // "Another place" (P5.6): the server's next place for this thing; v = `item:{id}` / `line:{id}`.
    'prop-place-walk': async (v) => {
      const [kind, raw] = String(v).split(':');
      const id = Number(raw);
      let p;
      let o;
      if (kind === 'line') {
        p = add.proposals.find((x) => x.id === id);
        o = p && linePlaceOpts(id);
      } else {
        const item = itemOf(id);
        p = add.proposals.find((x) => x.item_id === id);
        o = item && p && itemPlaceOpts(item, p);
      }
      if (!p || !o) return false;
      await otherPlace(v, `/api/proposals/${p.id}/place-alternatives`, o);
      return false;
    },
    'prop-same': async (v, el) => { await approve(Number(v), {merge_into: el.dataset.ref}); },
    'prop-new': async (v) => { await approve(Number(v), {force_new: true}); },
    'prop-select': (v) => {
      if (add.sel === Number(v)) return false;
      add.sel = Number(v);
      return undefined;
    },
    // "Assign a box" in the toast after approval: put the new part in (the history has it: Undo).
    'prop-assign': (v) => {
      hideToast();
      const pid = Number(v);
      openChooser('place', {
        title: t('pick.title_put'), note: state.byId.get(pid)?.name || '', suggest: () => partSuggest(pid),
        onPick: async ({box, cell}) => {
          const target = cell ?? box;
          const card = await guarded(() => send('POST', `/api/warsztat/parts/${pid}/box`, {box: target}));
          if (!card) return null;
          replaceRow(card.row);
          return card;
        },
        done: ({code}) => t('add.box.assigned', {code}),
      });
    },
    // "Put it there" for an item (the place card's "Here"; data-cell = a compartment of its
    // small box). A proposed new box goes through the creator (P4.6), never by name only.
    'prop-box': async (v, el) => {
      const item = itemOf(Number(v));
      if (!item) return false;
      const p = add.proposals.find((x) => x.item_id === item.id);
      await inlinePick(`item:${item.id}`, el?.dataset?.cell ? el : null, itemPlaceOpts(item, p));
      return false;
    },
    'add-text': () => openTextSheet(''),
    'phone-cam': () => { openPhoneCamera({kind: 'new'}, handleShot); return false; },
    // A recovered piece to put away: the shared place window, the server's destinations
    // as its proposed rows (where it lies, the assistant's box, boxes of its category, a
    // new box — through the creator); the same request as the old list, "Undo" in the toast.
    'place-open': async (v) => {
      const lot = Number(v);
      const e = add.slots.find((x) => x.lot_id === lot) || {};
      let d;
      try {
        d = await getJson(`/api/recovery/lots/${lot}/destinations`);
      } catch (error) {
        toast(error.message, true);
        return false;
      }
      openChooser('place', {
        title: t('add.place.title', {slot: e.slot || ''}), note: t('add.place.body', {name: e.name || d.name || ''}),
        suggest: destinationSuggest(d.options),
        onPick: async ({box, cell}) => placeLot(lot, {box_id: cell ?? box}),
      });
      return undefined;
    },
    'outbox-retry': async () => { await flushOutbox(); askMove(); await loadAdd(); },
    'send-retry': (v) => { retrySending(v); return false; },
    'send-discard': (v, el) => {
      if (!confirmTap(el)) return false;
      discardSending(v);
      return false;
    },
    'outbox-drop': async (v, el) => {
      if (!confirmTap(el)) return false;
      await dropWaiting(v);
      askMove();
      await loadAdd();
      return undefined;
    },
    'queued-toggle': () => { add.queuedOpen = !add.queuedOpen; },
    'done-toggle': () => { add.doneOpen = !add.doneOpen; },
    'add-history': () => { add.history = true; add.doneOpen = true; },
    // "Where to put it" once more (Piotr, 2026-11-22): boxes fill up while things wait.
    'prop-places': async () => {
      const out = await guarded(() => send('POST', '/api/proposals/places'));
      if (!out) return false;
      await loadAdd();
      // Nothing is moved any more (ADR-047): the assistant's box stays, `no_room` things get alternatives.
      const base = t('add.places.same', out);
      toast(out.no_room ? `${base} · ${t('add.places.no_room', out)}` : base, Boolean(out.no_room));
      return undefined;
    },
    'prop-approve-all': () => { state.sheet = {kind: 'approve-all'}; },
    'prop-approve-all-yes': async () => {
      state.sheet = null;
      const all = queueSections().proposals;
      const items = [...new Set(all.map((p) => p.item_id))];
      const counts = placeCounts(all);
      let failed = false;
      for (const id of items) {
        // The places shown go in first (P5.8); no labels in bulk. One item = one approve request.
        const out = await guarded(async () => {
          const done = new Set();
          for (const p of all.filter((x) => x.item_id === id)) await savePlace(p, itemOf(id), done);
          return send('POST', `/api/intake/${id}/approve`);
        });
        if (!out) { failed = true; break; }
      }
      if (!failed) toast(`${t('add.approved')} ${t('add.where_counts', counts)}`);
      askMove();
      await loadAdd();
      hooks.reload?.();
    },
    'prop-edit': (v) => { state.sheet = {kind: 'prop-edit', id: Number(v)}; },
    // The box for a proposal is chosen in the box picker (search, compartment,
    // new box); what was typed in the form so far travels with it.
    // Not 'prop-box': that name is "Put it there" on the proposal card above.
    'prop-edit-box': (v) => {
      const p = add.proposals.find((x) => x.id === Number(v));
      if (!p) return;
      const now = propDraft().location ?? p.location ?? '';
      const hint = p.payload?.box_hint || '';
      const known = hint ? boxByName(hint) : null;
      openChooser('place', {
        mode: 'field', title: t('pick.title_where'), note: propDraft().name || p.payload?.name || '', none: 'clear',
        current: now ? {code: now} : null,
        suggest: [
          ...(add.lastBox ? [{kind: 'last', code: add.lastBox}] : []),
          ...(known ? [{kind: 'assistant', box: known.id}] : hint ? [{kind: 'new', name: hint}] : []),
        ],
        // Back in the form: the place goes into its draft; what was typed comes back by itself.
        onPick: ({code}) => {
          const sheet = state.sheet;
          if (sheet?.kind === 'prop-edit') state.sheet = {...sheet, draft: {...(sheet.draft || {}), location: code}};
          return true;
        },
      });
    },
    'prop-edit-box-clear': (v) => {
      state.sheet = {kind: 'prop-edit', id: Number(v), draft: {...propDraft(), location: ''}};
    },
    'prop-reject': (v) => { state.sheet = {kind: 'prop-reject', id: Number(v)}; },
    'prop-tick': (v) => { const id = Number(v); if (add.selP.has(id)) add.selP.delete(id); else add.selP.add(id); },
    'prop-tick-all': (v) => { for (const id of String(v).split(',').filter(Boolean)) add.selP.add(Number(id)); },
    'prop-tick-none': () => { add.selP.clear(); },
    'prop-approve-sel': () => runWrite(async () => {
      // One by one, so one part that needs a decision (a similar part already
      // in the inventory) does not stop the rest — it stays ticked. One lock
      // round the whole loop: a second tap meanwhile would post the same ids again.
      let done = 0;
      let left = 0;
      let placed = 0;
      for (const id of [...add.selP]) {
        const p = add.proposals.find((x) => x.id === id);
        try {
          // The shown place goes in first (P5.8), no label in bulk.
          if (p && await savePlace(p, itemOf(p.item_id))) placed += 1;
          await send('POST', `/api/proposals/${id}/approve`);
          add.selP.delete(id);
          done += 1;
        } catch {
          left += 1;
        }
      }
      const where = done ? ` ${t('add.where_counts', {placed, bare: done - placed})}` : '';
      toast((left ? t('add.approved_some', {n: done, m: left}) : t('add.approved_n', {n: done})) + where, Boolean(left && !done));
      askMove();
      await loadAdd();
      hooks.reload?.();
    }, {lock: 'add:approve-sel'}),
    'prop-reject-sel': () => { state.sheet = {kind: 'prop-reject-many'}; },
    // A changed selection is a different "delete N": the armed first tap of the old one is over. (Without this
    // the armed look came back by itself when a later tick restored the same count, and the next tap deleted.)
    'q-tick': (v) => { disarm(); const id = Number(v); if (add.selQ.has(id)) add.selQ.delete(id); else add.selQ.add(id); },
    'q-tick-all': (v) => { disarm(); for (const id of String(v).split(',').filter(Boolean)) add.selQ.add(Number(id)); },
    'q-tick-none': () => { disarm(); add.selQ.clear(); },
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
    'q-delete-sel': async (v, el) => {
      if (!confirmTap(el)) return false;
      let n = 0;
      for (const id of [...add.selQ]) {
        if (!await guarded(() => send('DELETE', `/api/intake/${id}`))) break;
        add.selQ.delete(id);
        n += 1;
      }
      toast(t('add.deleted_n', {n}));
      await loadAdd();
      return undefined;
    },
    'item-recognize': async (v) => {
      const item = add.items.find((i) => i.id === Number(v));
      const wanted = !item?.recognize_requested_at;
      const out = await guarded(() => send('POST', `/api/intake/${Number(v)}/recognize?wanted=${wanted}`));
      if (out) Object.assign(item, out);
    },
    'item-delete': async (v, el) => {
      if (!confirmTap(el)) return false;
      const out = await guarded(() => send('DELETE', `/api/intake/${Number(v)}`), t('add.queue.removed'));
      if (!out) return false;
      await loadAdd();
      return undefined;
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
    },
    'manual-unchoose': () => { readForm(); manual.chosen = null; },
    'manual-box': (v) => { readForm(); manual.box = v === '' ? null : Number(v); },
    // The shared place window as a field of the form; the box where most parts of the
    // category lie is its proposed row.
    'manual-pick': () => {
      readForm();
      const guess = suggestedBox(manual.fields.category);
      openChooser('place', {
        mode: 'field', title: t('pick.title_put'), none: 'clear',
        current: manual.box != null ? {box: manual.box} : null,
        suggest: guess ? [{kind: 'assistant', box: guess.id, why: t('choose.place.why_category')}] : [],
        onPick: ({box, cell}) => { manual.box = box == null ? null : cell ?? box; return true; },
      });
    },
    'manual-next': () => { dropPhotos(); manual = freshManual({box: manual.box, section: manual.fields.section, more: manual.more}); loadNextLabel(); },
    // The shared photo window in field mode: the picked photos join the form's list.
    'manual-photo-add': () => {
      readForm();
      openChooser('photo', {mode: 'field', multiple: true, title: t('manual.step.photos'), onPick: ({files}) => {
        for (const f of files) {
          const shot = {file: f, url: ''};
          manual.photos.push(shot);
          // a small preview, not the full photo as an <img>; `gone` rows revoke it on arrival
          smallPreview(f).then((url) => {
            if (!url) return;
            if (!manual.photos.includes(shot)) { URL.revokeObjectURL(url); return; }
            shot.url = url;
            hooks.render();
          });
        }
        return true;
      }});
      // (drawn by the usual redraw after the action: the window used to appear only because the
      // bench cameras' reply redrew it, which a phone no longer asks for)
      return undefined;
    },
    'manual-photo-del': (v) => {
      readForm();
      const [gone] = manual.photos.splice(Number(v), 1);
      if (gone?.url) URL.revokeObjectURL(gone.url);
    },
  };
}

/* --- sheets -------------------------------------------------------------- */

/** A proposal as the values of the shared part fields (part-form.js). The category is the
 * assistant's text ("Section → Name", or a new one); the extra fields of stage 5 sit in
 * `payload.fields` (only hub2 writes them). */
function propValues(p) {
  const pay = p.payload || {};
  const f = pay.fields || {};
  const known = catByText(pay.category || '', p.new_category);
  return {
    name: pay.name || '', section: known?.sec != null ? String(known.sec) : '', category: known ? String(known.id) : '',
    categoryText: pay.category || '', description: pay.description || '', manufacturer: f.manufacturer ?? pay.manufacturer ?? '',
    mpn: pay.mpn || '', package: f.package || '', mount: f.mount || '', notes: pay.note || '',
    datasheet_url: f.datasheet_url || '', shop_url: f.shop_url || '',
  };
}

const EXTRA_FIELDS = ['manufacturer', 'package', 'mount', 'datasheet_url', 'shop_url'];

/** What the proposal form holds now (the shared fields, the amount, the place): it goes with
 * the sheet over the category and place windows, a new shot and the tester. */
export function propDraft() {
  const form = document.querySelector('form[data-form="prop-edit"]');
  if (!form) return {};
  const data = new FormData(form);
  const q = readQty(data);
  return {...readPartFields(data), qkind: q.kind, n: q.n ?? '', location: String(data.get('location') ?? '')};
}

registerPartForm('prop-edit', {
  patch: (changes) => {
    if (state.sheet?.kind !== 'prop-edit') return;
    state.sheet = {...state.sheet, draft: {...(state.sheet.draft || {}), ...changes}};
  },
  note: () => {
    const p = add.proposals.find((x) => x.id === state.sheet?.id);
    return propDraft().name || p?.payload?.name || '';
  },
  proposed: () => add.proposals.find((x) => x.id === state.sheet?.id)?.payload?.category || '',
  current: (now) => {
    const p = add.proposals.find((x) => x.id === state.sheet?.id);
    return catByText(now.categoryText || '', p?.new_category)?.id ?? null;
  },
});

export const sheets = {
  // "The parcel came": where does it lie — each line to its own place, or one box.
  'order-arrive': (sheet) => {
    const item = itemOf(sheet.item) || {};
    return `<h2 class="h2">${esc(t('add.order.where_title'))}</h2>
      <p class="sm mut">${esc(item.order_name || item.document_name || '')}</p>
      <div class="col picks">
        <button type="button" class="pick" data-act="order-arrive-each" data-v="${sheet.item}">${icon('check')}<span class="grow">${esc(t('add.order.each_own'))}</span></button>
        <button type="button" class="pick" data-act="order-arrive-box" data-v="${sheet.item}">${icon('box')}<span class="grow">${esc(t('add.order.one_box'))}</span></button>
      </div>`;
  },
  // The person's own name for an order (Piotr, 2026-11-22).
  'order-name': (sheet) => {
    const item = itemOf(sheet.item) || {};
    return `<form class="col form" data-form="order-name">
      <h2 class="h2">${esc(t('add.order.name_title'))}</h2>
      <p class="sm mut">${esc(t('add.order.name_hint', {file: item.document_name || ''}))}</p>
      <input class="inp" name="name" value="${esc(item.order_name || '')}" maxlength="80" placeholder="${esc(t('add.order.name_ph'))}" autocomplete="off">
      <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" type="submit">${esc(t('add.order.name_save'))}</button></div>
    </form>`;
  },
  // One sheet for a proposal (owner, 2026-11-24): its photos, the fields,
  // the tester, a note for the assistant with "analyse again", reject.
  'prop-edit': (sheet) => {
    const p = add.proposals.find((x) => x.id === sheet.id);
    if (!p) return `<h2 class="h2">${esc(t('add.edit_title'))}</h2><p class="mut">${esc(add.loaded ? t('thing.gone') : t('state.loading'))}</p>`;
    const item = itemOf(p.item_id);
    // A draft comes back from the category and box windows or a new shot: what was typed before.
    const draft = sheet.draft || {};
    const orig = propValues(p);
    const values = {...orig};
    for (const k of Object.keys(orig)) if (k in draft) values[k] = draft[k];
    const qty = draft.qkind ? {kind: draft.qkind, n: draft.n ?? ''} : qtyFromPayload(p.payload || {});
    const where = draft.location ?? p.location ?? '';
    const box = where ? state.snap.boxes.find((b) => b.code === where) : null;
    const label = p.payload?.label || item?.label || '';
    const shots = item && (item.kind === 'photo' || item.photo_url) ? shotsBlock(item, {...sheet, iid: item.id}, {noMain: true}) : '';
    const meas = item?.measurement && Object.keys(item.measurement).length ? measText(item.measurement) : '';
    return `<div class="col" style="gap:2px"><h2 class="h2">${esc(t('add.edit_title'))}${label ? ` · ${esc(label)}` : ''}</h2>
        <span class="sm mut">${esc(t('add.from_assistant'))}${p.item_id ? ` · #${p.item_id}` : ''}</span>${itemStamp(item)}</div>
      <div class="col thing" style="gap:12px">
        ${shots}
        <form class="col form" data-form="prop-edit">
          ${partFieldsHtml(values, {form: 'prop-edit', group: 'main', orig})}
          <div class="fld"><span>${esc(t('card.quantity'))}</span>${qtyControl(qty)}</div>
          <div class="fld"${where !== (p.location || '') ? ' data-changed' : ''}><span>${esc(t('card.where'))}</span><input type="hidden" name="location" value="${esc(where)}">
            ${boxField({box, code: where, pick: 'prop-edit-box', v: sheet.id, clear: 'prop-edit-box-clear'})}</div>
          ${partFieldsHtml(values, {form: 'prop-edit', group: 'more', orig})}
          <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
            <button class="btn" type="submit">${esc(t('card.save'))}</button>
            <button class="btn pri" type="submit" name="then" value="approve">${esc(t('add.save_approve'))}</button></div>
        </form>
        ${item?.kind === 'order' ? '' : `<div class="tline"><div class="col"><small>${esc(t('thing.meas'))}</small>
          <span class="${meas ? 'mono sm' : 'sm mut'}">${esc(meas || t('add.no_measure'))}</span></div>
          <button type="button" class="btn" data-act="prop-measure" data-v="${p.item_id}">${icon('bolt')}${esc(t(meas ? 'add.measured' : 'add.measure'))}</button></div>`}
        <form class="col form" data-form="prop-reanalyse">
          <label class="fld"><span>${esc(t('add.again_title'))}</span>
            <textarea class="inp" name="note" rows="2" placeholder="${esc(t('add.again_ph'))}"></textarea></label>
          <div class="row wrap"><span class="sm mut grow">${esc(t('add.again_hint'))}</span>
            <button class="btn" type="submit">${esc(t('add.again'))}</button></div>
        </form>
        <div class="row wrap"><span class="grow"></span>
          <button type="button" class="btn danger" data-act="prop-reject" data-v="${p.id}">${icon('trash')}${esc(t('add.reject'))}</button></div>
      </div>`;
  },
  'prop-reject': () => `<h2 class="h2">${esc(t('add.reject_title'))}</h2>
      <p class="mut">${esc(t('add.reject_body'))}</p>
      <form class="col form" data-form="prop-reject">
        <label class="fld"><span>${esc(t('add.reject_why'))}</span><input class="inp" name="note"></label>
        <div class="row wrap end"><button class="btn danger" type="submit">${icon('trash')}${esc(t('add.reject_go'))}</button><span class="grow"></span>
          <button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button></div>
      </form>`,
  'prop-similar': (sheet) => {
    const p = add.proposals.find((x) => x.id === sheet.id);
    return `<h2 class="h2">${esc(t('add.similar.title'))}</h2>
      <p>${esc(t('add.similar.body', {name: p?.payload?.name || sheet.name || ''}))}</p>
      <div class="col" style="gap:8px">${sheet.similar.map((c) => `<div class="row wrap simline" style="gap:8px;align-items:center"><button class="btn grow" data-act="prop-same" data-v="${sheet.id}" data-ref="${esc(c.ref)}">${esc(t('add.similar.same', {id: c.id ?? '', name: c.name}))}</button>${c.id != null ? `<a class="linkish sm" href="#/part/${c.id}" data-act="peek-full">${esc(t('manual.open_card'))}</a>` : ''}</div>`).join('')}
      </div>
      <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" data-act="prop-new" data-v="${sheet.id}">${esc(t('add.similar.new'))}</button></div>`;
  },
  'approve-all': () => `<h2 class="h2">${esc(t('add.approve_all_title', {n: queueSections().proposals.length}))}</h2>
      <p>${esc(t('add.approve_all_body'))}</p>
      <p id="approve-all-where">${esc(t('add.approve_all_where', placeCounts(queueSections().proposals)))}</p>
      <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" data-act="prop-approve-all-yes">${esc(t('add.approve_all', {n: queueSections().proposals.length}))}</button></div>`,
  'add-text': (sheet) => {
    const items = splitList(sheet.text);
    return `<h2 class="h2">${esc(t('add.text.title'))}</h2>
      <p class="mut">${esc(t('add.text.sub'))}</p>
      <form class="col form" data-form="add-text">
        <textarea id="add-text" aria-labelledby="sheet-title" class="inp mono" name="text" rows="5" placeholder="${esc(t('add.text.ph'))}">${esc(sheet.text || '')}</textarea>
        <p class="sm mut">${esc(t('add.text.hint'))}</p>
        <div class="col" id="add-text-chips" style="gap:6px">${chipsHtml(items)}</div>
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit" id="add-text-send"${items.length ? '' : ' disabled'}>${esc(t('thing.recognize'))}</button></div>
      </form>`;
  },
  'prop-reject-many': () => `<h2 class="h2">${esc(t('add.reject_sel_go', {n: add.selP.size}))}</h2>
      <p class="mut">${esc(t('add.reject_body'))}</p>
      <form class="col form" data-form="prop-reject-many">
        <label class="fld"><span>${esc(t('add.reject_why'))}</span><input class="inp" name="note"></label>
        <div class="row wrap end"><button class="btn danger" type="submit">${icon('trash')}${esc(t('add.reject_sel_go', {n: add.selP.size}))}</button><span class="grow"></span>
          <button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button></div>
      </form>`,
};

Object.assign(forms, {
  'prop-edit': async (data, sheet) => {
    const p = add.proposals.find((x) => x.id === sheet.id);
    const pay = p.payload || {};
    const changes = {};
    // The keys of before, in their order; the shared fields call the note `notes`.
    for (const key of ['name', 'category', 'manufacturer', 'mpn', 'description', 'note', 'location']) {
      const before = key === 'location' ? (pay.location ?? p.location ?? '') : (pay[key] ?? '');
      const now = data.get(key === 'note' ? 'notes' : key);
      if (String(now ?? '') !== String(before)) changes[key] = now;
    }
    // The amount: a changed number or kind goes as amount + instock_unknown (+ the bucket word cleared).
    const was = qtyFromPayload(pay);
    const q = readQty(data);
    const counted = q.kind === 'some' || q.n != null;
    if (counted && (q.kind !== was.kind || (q.kind !== 'some' && Number(q.n) !== Number(was.n)))) Object.assign(changes, qtyToPayload(q));
    // Package, mount and links have no place in the old payload: `fields`, only when one changed.
    const before = propValues(p);
    if (EXTRA_FIELDS.some((k) => String(data.get(k) ?? '') !== String(before[k] ?? ''))) {
      changes.fields = Object.fromEntries(EXTRA_FIELDS.map((k) => [k, String(data.get(k) ?? '')]));
    }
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
    askMove();
    await loadAdd();
  },
  'prop-reject': async (data, sheet) => {
    const form = new FormData();
    form.append('note', String(data.get('note') || '').trim());
    const out = await guarded(() => send('POST', `/api/proposals/${sheet.id}/reject`, form), t('add.rejected'));
    if (!out) return;
    state.sheet = null;
    askMove();
    await loadAdd();
  },
});

export const uploads = {
  // false: the rows draw themselves (drawSending), the screen is not redrawn for it
  'intake-photo': (file, el) => { newPhotos([...el.files]); return false; },
  'intake-gallery': (file, el) => { newPhotos([...el.files]); return false; },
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
