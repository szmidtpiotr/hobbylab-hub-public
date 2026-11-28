/* Boxes: the tree, one box, the box picker and sort mode (step U2).
 *
 * Sort mode is for the "no box" pile: choose a box once, then every tap on a
 * part puts it there and the part leaves the list.
 */

import {
  byName, esc, fold, isLoose, onHand, placed, getJson, guarded, hideToast, hooks, icon, partRow, replaceBoxes, replaceRow, send, state, thumb, toast, undoToast, loading,
} from './core.js';
import {collapse, flashAfterRender} from './fx.js';
import {number, t} from './i18n.js';
import {thingBoxChosen} from './thing.js';
import {benchPhoto} from './viewfinder.js';
import {openPhoneCamera} from './phonecam.js';
import {openWizard} from './boxwizard.js';

const RECENT_KEY = 'hub-recent-boxes';
const PHOTO_KEY = 'hub-box-photo'; // '1' = show the box photo under the grid
const MAX_DEPTH = 3; // carton → tray → compartment

export function recentBoxes() {
  try { return JSON.parse(localStorage.getItem(RECENT_KEY) || '[]'); } catch { return []; }
}

function rememberBox(id) {
  const list = [id, ...recentBoxes().filter((b) => b !== id)].slice(0, 5);
  localStorage.setItem(RECENT_KEY, JSON.stringify(list));
}

/** A compartment made by the box creator: its box has a layout (ADR-037). */
const isCell = (box) => Boolean(box.parent != null && state.boxById.get(box.parent)?.layout);
const children = (id) => state.snap.boxes.filter((b) => b.parent === id).sort((a, b) => a.code.localeCompare(b.code, undefined, {numeric: true}));
const depth = (box) => box.code.split('/').length;

/* --- the tree ----------------------------------------------------------- */

// Boxes the user unfolded or folded by hand; the path to the open box is
// always unfolded on top of that.
const folded = {open: new Set(), shut: new Set(), last: null};

/** Parts in a box and in every box below it, by box id. */
function subtreeCounts() {
  const own = new Map();
  for (const b of state.snap.boxes) own.set(b.id, b.n || 0);
  const total = new Map();
  const walk = (box) => {
    if (total.has(box.id)) return total.get(box.id);
    let sum = own.get(box.id) || 0;
    for (const kid of children(box.id)) sum += walk(kid);
    total.set(box.id, sum);
    return sum;
  };
  for (const b of state.snap.boxes) walk(b);
  return total;
}

function ancestors(id) {
  const list = [];
  for (let b = state.boxById.get(id); b; b = state.boxById.get(b.parent)) list.unshift(b);
  return list;
}

function isOpen(box, path) {
  if (folded.shut.has(box.id)) return false;
  return folded.open.has(box.id) || path.has(box.id);
}

/* Pieces lying in a recovery slot but not approved yet are not parts, so the
 * snapshot does not know them; the recovery list does (fix list 2026-11-17,
 * item 7). Read it when a recovery box is on screen, at most every 10 s. */
const pending = {bySlot: new Map(), boxes: [], at: 0, loading: false};

function loadPending() {
  if (pending.loading || Date.now() - pending.at < 10000) return;
  pending.loading = true;
  getJson('/api/recovery/slots').then((data) => {
    const map = new Map();
    for (const s of data.slots || []) {
      if (s.stage !== 'check' || !s.slot) continue;
      if (!map.has(s.slot)) map.set(s.slot, []);
      map.get(s.slot).push(s);
    }
    const boxes = data.boxes || [];
    const changed = JSON.stringify([...map]) !== JSON.stringify([...pending.bySlot])
      || JSON.stringify(boxes) !== JSON.stringify(pending.boxes);
    pending.bySlot = map;
    pending.boxes = boxes;
    pending.at = Date.now();
    if (changed) hooks.render();
  }).catch(() => { pending.at = Date.now(); }).finally(() => { pending.loading = false; });
}

/** Unapproved pieces in a recovery compartment ("P1-06"). */
const waitingIn = (box) => (box.recovery ? pending.bySlot.get(box.name) || [] : []);

/** A recovery box is full when every slot holds something. */
function slotsTaken(box) {
  const slots = children(box.id);
  return [slots.filter((s) => s.n > 0 || waitingIn(s).length).length, Math.max(slots.length, recoverySlots(box))];
}

function treeNode(box, level, ctx) {
  // Recovery boxes and boxes from the creator show their grid on the right,
  // not one tree row per compartment.
  const kids = box.recovery || box.layout ? [] : children(box.id);
  const open = kids.length && isOpen(box, ctx.path);
  const on = box.id === ctx.selected || (box.layout && state.boxById.get(ctx.selected)?.parent === box.id);
  const count = ctx.counts.get(box.id) || 0;
  const leaf = !kids.length;
  let right;
  if (box.recovery || box.layout) {
    const [taken, all] = slotsTaken(box);
    right = `<span class="ct">${esc(`${number(taken)} / ${number(all)}`)}</span>`;
  } else if (level === 0 && kids.length) {
    right = `<span class="ct">${esc(t(depth(box) === 1 ? 'boxes.trays' : 'boxes.subboxes', {n: kids.length}))}</span>`;
  } else {
    right = `<span class="ct">${count ? esc(number(count)) : esc(t('boxes.empty_short'))}</span>`;
  }
  const toggle = kids.length
    ? `<button class="bt-fold${open ? ' open' : ''}" data-act="box-fold" data-v="${box.id}" aria-expanded="${open ? 'true' : 'false'}" aria-label="${esc(t(open ? 'boxes.fold' : 'boxes.unfold'))}">${icon('next')}</button>`
    : '<span class="bt-fold none"></span>';
  const glyph = leaf && depth(box) >= MAX_DEPTH && !box.layout ? '' : `<span class="bt-ic${kids.length > 4 || box.recovery || box.layout ? ' grid' : ''}"></span>`;
  return `<div class="bt-row${on ? ' on' : ''}" style="--lvl:${level}">${toggle}
      <a class="bt-link" href="#/box/${box.id}"${on ? ' aria-current="true"' : ''}>${glyph}
        <span class="grow nm">${esc(box.name)}</span>
        ${box.code !== box.name && !box.recovery ? `<span class="bt-code">${esc(box.code)}</span>` : ''}
        ${right}</a></div>
    ${open ? kids.map((k) => treeNode(k, level + 1, ctx)).join('') : ''}`;
}


/* --- sections: top boxes grouped by the letter of their code ------------- */
// "M07" → M, "SD01" → SD; a name without a code letter goes to "Other".
// The section title is the letter's meaning from Settings → Inventory.
const SECTIONS_KEY = 'hub-box-sections-shut';
const OTHER = '·';
const shutSections = new Set((() => { try { return JSON.parse(localStorage.getItem(SECTIONS_KEY) || '[]'); } catch { return []; } })());

function sectionOf(box) {
  return /^([A-Za-z]+)\d/.exec(box.code)?.[1]?.toUpperCase() || OTHER;
}

function sections(boxes) {
  loadLegend();
  const by = new Map();
  for (const b of boxes) {
    const k = sectionOf(b);
    if (!by.has(k)) by.set(k, []);
    by.get(k).push(b);
  }
  const order = (legend.codes || []).map((c) => String(c.code).toUpperCase());
  const rank = (k) => (k === OTHER ? 1e6 : order.includes(k) ? order.indexOf(k) : 1e3);
  return [...by.entries()]
    .sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
    .map(([key, list]) => {
      const meaning = legend.codes?.find((c) => String(c.code).toUpperCase() === key)?.text;
      return {key, code: key === OTHER ? '' : key, title: key === OTHER ? t('boxes.section_other') : meaning || '', boxes: list};
    });
}

function sectionHead(sec, open, count) {
  return `<button class="row disc bsec-head" data-act="box-section" data-v="${esc(sec.key)}" aria-expanded="${open}" title="${esc(sec.title)}">
      <span class="tw" aria-hidden="true">${icon('next')}</span>
      ${sec.code ? `<b class="bsec-code">${esc(sec.code)}</b>` : ''}<span class="grow bsec-title">${esc(sec.title)}</span>
      <span class="ct">${esc(count)}</span></button>`;
}

function treePane(selected, counts) {
  const ctx = {selected, counts, path: new Set(selected != null ? ancestors(selected).map((b) => b.id) : [])};
  const tops = children(null).filter((b) => !b.recovery);
  const recRoots = children(null).filter((b) => b.recovery);
  // Recovery: the numbered boxes (P1, P2…) under the "Recovery" root.
  const recBoxes = recRoots.flatMap((r) => children(r.id));
  const loose = state.snap.parts.filter(isLoose).length;
  return `<aside class="card btree" aria-label="${esc(t('boxes.tree'))}">
      <div class="row"><span class="lbl grow">${esc(t('boxes.levels'))}</span>
        <button class="btn quiet icon sm-ic" data-act="box-fold-all" aria-label="${esc(t('boxes.fold_all'))}" title="${esc(t('boxes.fold_all'))}">${icon('minus')}</button></div>
      ${tops.length ? sections(tops).map((sec) => {
        // The section with the open box stays open, so the tree shows where you are.
        const open = !shutSections.has(sec.key) || sec.boxes.some((b) => ctx.path.has(b.id) || b.id === selected);
        return `<div class="bsec">${sectionHead(sec, open, number(sec.boxes.length))}${open ? `<div class="bt-list">${sec.boxes.map((b) => treeNode(b, 0, ctx)).join('')}</div>` : ''}</div>`;
      }).join('') : `<p class="mut sm">${esc(t('boxes.none'))}</p>`}
      ${recBoxes.length ? `<hr class="hr"><span class="lbl">${esc(t('nav.recovery'))}</span>
        <div class="bt-list">${recBoxes.map((b) => treeNode(b, 0, ctx)).join('')}</div>` : ''}
      <hr class="hr">
      <a class="bt-row bt-loose" href="#/sort"><span class="chip bx loose">${esc(t('box.loose'))}</span>
        <span class="grow mut">${esc(t('boxes.no_box'))}</span><span class="ct">${esc(number(loose))}</span></a>
    </aside>`;
}

/** The last part of a code: "A/A3/07" → "07", "Odzysk/1/P1-07" → "P1-07". */
const shortCode = (box) => {
  const last = box.code.split('/').pop();
  // Recovery slots read "P1-07"; inside box P1 the "07" is enough.
  return last.match(/^P\d+-(\d+)$/)?.[1] || last;
};

/** Recovery box "Odzysk/3" → its slot count from the settings (all slots,
 * also those not made in the database yet — ADR-037 point 6). */
function recoverySlots(host) {
  const no = Number(host.code.split('/')[1]);
  const conf = pending.boxes.find((b) => b.box === no);
  return conf && host.code.split('/').length === 2 ? conf.slots : 0;
}

/** First picture of what lies in a compartment: a part's thumbnail, or the
 * queue photo of a piece still waiting for approval. */
function cellPicture(c) {
  const part = state.snap.parts.find((p) => p.thumb && p.locs.some((l) => l.box === c.id));
  if (part) return part.thumb;
  const w = waitingIn(c).find((x) => x.photo_url);
  return w ? `${w.photo_url}&w=160` : '';
}

function cellHtml(c, box, counts, style = '') {
  const n = counts.get(c.id) || 0;
  const wait = waitingIn(c).length;
  const title = wait ? `${c.path} · ${t('boxes.waiting_n', {n: wait})}` : c.path;
  const pic = n || wait ? cellPicture(c) : '';
  // An empty compartment opens the "which part goes here" search (Piotr, 2026-11-22).
  const find = n || wait || c.recovery ? '' : ` data-act="box-find-open" data-v="${c.id}"`;
  return `<a class="bcell${c.id === box.id ? ' on' : ''}${n || wait ? '' : ' free'}${wait ? ' wait' : ''}${pic ? ' pic' : ''}" href="#/box/${c.id}" data-drop="${c.id}"${find} title="${esc(title)}"${style ? ` style="${style}"` : ''}>
    ${pic ? `<img class="bcell-th" src="${esc(pic)}" alt="" loading="lazy" draggable="false">` : ''}
    <b>${esc(shortCode(c))}</b>${n || wait ? `<span class="sm">${esc(number(n + wait))}</span>` : ''}</a>`;
}

/** The selected box's compartments as a grid; a compartment shows its siblings. */
function slotGrid(box, counts) {
  const kids = children(box.id);
  const host = kids.length || box.layout || (box.recovery && recoverySlots(box)) ? box : state.boxById.get(box.parent);
  if (!host) return '';
  const cells = children(host.id);
  const layout = host.layout;
  const slots = host.recovery ? recoverySlots(host) : 0;
  let html;
  let cols;
  if (layout) {
    // The box creator's grid (ADR-037): merged compartments span cells.
    cols = layout.cols;
    const byName = new Map(cells.map((c) => [c.name, c]));
    html = layout.cells.map((cell) => {
      const area = `grid-row:${cell.r + 1} / span ${cell.h};grid-column:${cell.c + 1} / span ${cell.w};aspect-ratio:auto`;
      const c = byName.get(String(cell.n).padStart(2, '0'));
      return c ? cellHtml(c, box, counts, area) : `<span class="bcell free" style="${area}"><b>${String(cell.n).padStart(2, '0')}</b></span>`;
    }).join('');
  } else if (slots) {
    // A recovery box: every slot from the settings, made or not.
    const prefix = `P${host.code.split('/')[1]}-`;
    const byName = new Map(cells.map((c) => [c.name, c]));
    const total = Math.max(slots, cells.length);
    cols = Math.min(total, total > 16 ? 6 : 4);
    html = Array.from({length: total}, (_, i) => {
      const name = `${prefix}${String(i + 1).padStart(2, '0')}`;
      const c = byName.get(name);
      return c ? cellHtml(c, box, counts) : `<span class="bcell free"><b>${String(i + 1).padStart(2, '0')}</b></span>`;
    }).join('');
  } else {
    if (!cells.length) return '';
    cols = Math.min(cells.length, cells.length > 16 ? 6 : 4);
    html = cells.map((c) => cellHtml(c, box, counts)).join('');
  }
  // The box photo is hidden by default (it muddies the grid); one button shows it.
  const photo = host.photo || box.photo;
  const shown = photo && localStorage.getItem(PHOTO_KEY) === '1';
  return `<div class="bgrid-wrap">
      ${shown ? `<img class="bgrid-photo" src="${esc(photo.replace(/w=\d+/, 'w=480'))}" alt="">` : ''}
      <div class="bgrid" style="--cols:${cols}">${html}</div>
      ${photo ? `<button class="chip bgrid-cap" data-act="box-photo-toggle">${icon('image')}${esc(t(shown ? 'boxes.photo_hide' : 'boxes.photo_show'))}</button>` : ''}
    </div>`;
}

function inSubtree(boxId) {
  const ids = new Set([boxId]);
  const walk = (id) => { for (const k of children(id)) { ids.add(k.id); walk(k.id); } };
  walk(boxId);
  return state.snap.parts.filter((p) => p.locs.some((l) => ids.has(l.box))).sort(byBagNumber);
}

/** The number written on the bag (P412 → 412), or null when the part has none. */
function bagNumber(p) {
  for (const label of p.lbl || []) {
    const m = /^P(\d+)$/i.exec(label.trim());
    if (m) return Number(m[1]);
  }
  return null;
}

/** Inside a box: by bag number, smallest first, the way they lie on the shelf;
 *  parts without a number go last, by name. */
function byBagNumber(a, b) {
  const na = bagNumber(a);
  const nb = bagNumber(b);
  if (na !== null && nb !== null && na !== nb) return na - nb;
  if ((na === null) !== (nb === null)) return na === null ? 1 : -1;
  return byName(a, b);
}

function detailPane(box, counts) {
  const crumbs = ancestors(box.id);
  const crumb = crumbs.map((b) => (b === box ? `<span>${esc(b.name)}</span>` : `<a href="#/box/${b.id}">${esc(b.name)}</a>`)).join(' › ');
  const kids = children(box.id);
  const bags = isBagBox(box);
  // A collecting container lists its bags by the # on the label, smallest first.
  const parts = bags ? inSubtree(box.id).sort((a, b) => a.id - b.id) : inSubtree(box.id);
  const waiting = box.recovery ? [box, ...state.snap.boxes.filter((b) => b.recovery && b.id !== box.id && ancestors(b.id).includes(box))]
    .flatMap((b) => waitingIn(b).map((w) => ({...w, at: b}))) : [];
  const childLabel = depth(box) === 1 ? 'boxes.add_tray' : 'boxes.add_compartment';
  const grid = slotGrid(box, counts);
  const photo = !grid
    ? `<button type="button" class="bphoto" data-act="box-photo-src" data-v="${box.id}" title="${esc(t(box.photo ? 'boxes.photo_new' : 'boxes.photo_add'))}" aria-label="${esc(t(box.photo ? 'boxes.photo_new' : 'boxes.photo_add'))}">${box.photo ? `<img src="${esc(box.photo.replace(/w=\d+/, 'w=1024'))}" alt="">` : `<span class="nophoto">${icon('camera')}</span>`}</button>`
    : '';
  return `<section class="col bdetail" style="gap:16px">
      <nav class="crumb"><a href="#/boxes">${esc(t('nav.boxes'))}</a> › ${crumb}</nav>
      <div class="bhead">
        ${grid || photo}
        <div class="col binfo" style="gap:12px">
          <div class="row wrap"><span class="chip bx lg">${esc(box.code)}</span>${bags ? `<span class="chip">${esc(t('boxes.bags'))}</span>` : ''}${box.full ? `<span class="chip">${esc(t('boxes.full'))}</span>` : ''}</div>
          ${box.name !== box.code ? `<h2 class="h2">${esc(box.name)}</h2>` : ''}
          <p class="mut">${esc(t('boxes.summary', {n: parts.length + waiting.length}))}${kids.length ? ` · ${esc(t(box.layout || box.recovery ? 'boxes.compartments' : 'boxes.subboxes', {n: kids.length}))}` : ''}</p>
          <div class="row wrap">
            <button class="btn" data-act="box-rename" data-v="${box.id}">${icon('edit')}${esc(t('boxes.rename'))}</button>
            <button class="btn" data-act="label-open-box" data-v="${box.id}">${icon('tag')}${esc(t('label.button'))}</button>
            ${grid ? `<button class="btn" data-act="box-photo-src" data-v="${box.id}">${icon('camera')}${esc(t(box.photo ? 'boxes.photo_new' : 'boxes.photo_add'))}</button>` : ''}
            ${box.recovery || isCell(box) ? '' : `<button class="btn" data-act="box-parent" data-v="${box.id}">${icon('move')}${esc(t('boxf.move_box'))}</button>`}
            ${box.recovery || isCell(box) ? '' : `<button class="btn${box.full ? ' on' : ''}" data-act="box-full" data-v="${box.id}" aria-pressed="${box.full ? 'true' : 'false'}" title="${esc(t('boxes.full_hint'))}">${esc(t(box.full ? 'boxes.full_off' : 'boxes.full_on'))}</button>`}
          </div>
          ${box.full ? `<p class="sm mut">${esc(t('boxes.full_note'))}</p>` : ''}
          ${boxSectionRow(box)}
          ${box.recovery || isCell(box) ? '' : `<button class="btn" data-act="box-wizard" data-v="${box.id}">${icon('sort')}${esc(t('wiz.open'))}</button>`}
          ${box.recovery ? '' : `<button class="btn" data-act="box-find-open" data-v="${box.id}">${icon('search')}${esc(t('boxes.find_btn'))}</button>`}
          ${box.recovery ? '' : `<button class="btn" data-act="sort-into" data-v="${box.id}">${icon('plus')}${esc(t('boxes.fill_from_loose'))}</button>`}
          ${depth(box) < MAX_DEPTH && !box.recovery && !box.layout && !isCell(box) ? (depth(box) === 1
            ? `<button class="btn ghost" data-act="box-wizard" data-v="" data-parent="${box.id}">${icon('plus')}${esc(t(childLabel))}</button>`
            : `<button class="btn ghost" data-act="box-new" data-v="${box.id}">${icon('plus')}${esc(t(childLabel))}</button>`) : ''}
        </div>
      </div>
      <span class="lbl">${esc(t(bags ? 'boxes.bags_inside' : 'boxes.inside'))}</span>
      ${bags ? `<p class="sm mut">${esc(t('boxes.bags_hint'))}</p>` : ''}
      ${grid && parts.length ? `<p class="sm mut">${esc(t('boxes.drag_hint'))}</p>` : ''}
      ${parts.length || waiting.length ? `<div class="list col" style="gap:8px">${waiting.map(waitingRow).join('')}${parts.map((p) => dragRow(p, box)).join('')}</div>`
        : `<div class="empty">${esc(t('boxes.empty'))}</div>`}
    </section>`;
}

/* --- put a part from the inventory into this box (Piotr, 2026-11-22) ------- */

const FIND_MAX = 8;

/** Typing in the box's own search field: the parts that match, as rows with
 "Put here". No redraw — the field keeps its focus (as in the series mode). */
// What is typed, kept across redraws (the screen redraws by itself on new
// data); it belongs to one box and is dropped on another.
const found = {box: null, text: ''};
const findText = (boxId) => (found.box === Number(boxId) ? found.text : '');

function findHits(value, boxId) {
  const tokens = fold(value).split(/\s+/).filter(Boolean);
  if (fold(value).replace(/\s+/g, '').length < 2) return '';
  const hits = state.snap.parts
    .filter((p) => tokens.every((tok) => state.hay.get(p.id)?.[0].includes(tok)))
    .sort((a, b) => a.name.length - b.name.length);
  if (!hits.length) return `<p class="sm mut">${esc(t('boxes.find_none'))}</p>`;
  return hits.slice(0, FIND_MAX).map((p) => {
    const here = p.locs.some((l) => l.box === Number(boxId));
    const btn = here
      ? `<span class="sm mut">${esc(t('boxes.find_here'))}</span>`
      : `<button class="btn" data-act="box-put" data-v="${p.id}" data-box="${boxId}">${icon('plus')}${esc(t('boxes.find_put'))}</button>`;
    return `<div class="row" style="gap:8px"><div class="grow" style="min-width:0">${partRow(p)}</div>${btn}</div>`;
  }).join('') + (hits.length > FIND_MAX ? `<p class="sm mut">${esc(t('boxes.find_more', {n: hits.length - FIND_MAX}))}</p>` : '');
}

export function onBoxFind(value, boxId) {
  found.box = Number(boxId);
  found.text = value;
  const host = document.getElementById('box-find-hits');
  if (host) host.innerHTML = findHits(value, boxId);
}

/** Put the part into the box. A part lying in one other place is moved from
 there (the usual case: it was catalogued without its compartment); a loose
 one is just put in; one lying in several places gets this as another place.
 The toast takes it back. */
async function putFound(partId, boxId) {
  const p = state.snap.parts.find((x) => x.id === partId);
  const body = {box: boxId};
  if (p?.locs.length === 1) body.from = p.locs[0].box;
  const card = await guarded(() => send('POST', `/api/warsztat/parts/${partId}/box`, body));
  if (!card) return;
  if (card.row) replaceRow(card.row);
  state.sheet = null;
  const code = state.boxById.get(boxId)?.code || '';
  const was = body.from ? state.boxById.get(body.from)?.code : '';
  undoToast(was ? t('boxes.find_moved', {code, from: was}) : t('boxes.moved', {code}), card);
}

/* --- drag a part onto a compartment -------------------------------------- */

/** Where the part lies inside this box (the box itself or one compartment). */
function fromIn(p, box) {
  const ids = new Set([box.id, ...state.snap.boxes.filter((b) => ancestors(b.id).includes(box)).map((b) => b.id)]);
  return p.locs.find((l) => ids.has(l.box))?.box ?? null;
}

function dragRow(p, box) {
  return `<div class="dragrow" draggable="true" data-part="${p.id}" data-from="${fromIn(p, box) ?? ''}">${partRow(p)}</div>`;
}

let dragging = null;
document.addEventListener('dragstart', (event) => {
  const row = event.target.closest?.('.dragrow');
  if (!row) return;
  dragging = {part: Number(row.dataset.part), from: Number(row.dataset.from) || null};
  event.dataTransfer.effectAllowed = 'move';
  event.dataTransfer.setData('text/plain', row.dataset.part);
  document.body.classList.add('dragging');
});
document.addEventListener('dragend', () => {
  dragging = null;
  document.body.classList.remove('dragging');
  for (const el of document.querySelectorAll('.bcell.drop')) el.classList.remove('drop');
});
document.addEventListener('dragover', (event) => {
  const cell = dragging && event.target.closest?.('[data-drop]');
  if (!cell) return;
  event.preventDefault();
  for (const el of document.querySelectorAll('.bcell.drop')) if (el !== cell) el.classList.remove('drop');
  cell.classList.add('drop');
});
document.addEventListener('drop', async (event) => {
  const cell = dragging && event.target.closest?.('[data-drop]');
  if (!cell) return;
  event.preventDefault();
  const {part, from} = dragging;
  const to = Number(cell.dataset.drop);
  cell.classList.remove('drop');
  if (to === from) return;
  const body = {box: to};
  if (from) body.from = from;
  const card = await guarded(() => send('POST', `/api/warsztat/parts/${part}/box`, body));
  if (!card) return;
  replaceRow(card.row);
  undoToast(t('boxes.moved', {code: state.boxById.get(to)?.code || ''}), card);
  hooks.render();
});

/** A piece in the slot that still waits for approval on the Add screen. */
function waitingRow(w) {
  return `<a class="prow waiting" href="#/add/item/${w.item_id}">
      ${w.photo_url ? `<img class="th" src="${esc(w.photo_url)}&w=160" alt="" loading="lazy">` : '<span class="th none"></span>'}
      <span class="col grow" style="gap:4px"><b>${esc(w.name || '')}</b>
        <span class="row wrap"><span class="chip bx">${esc(w.slot)}</span><span class="chip wait">${esc(t('boxes.waiting'))}</span></span></span></a>`;
}

function overviewPane(counts) {
  // No box chosen yet: the top boxes as big tiles, so one tap opens a carton.
  const tops = children(null).filter((b) => !b.recovery);
  if (!tops.length) {
    return `<section class="col" style="gap:16px"><div class="empty col" style="gap:12px;align-items:center">
        <b>${esc(t('boxes.none'))}</b><span>${esc(t('boxes.none_hint'))}</span>
        <button class="btn pri" data-act="box-wizard" data-v="">${icon('plus')}${esc(t('boxes.new_top'))}</button></div></section>`;
  }
  const tile = (b) => `<a class="btile" href="#/box/${b.id}">
        ${b.photo ? thumb(b.photo) : '<span class="th none"></span>'}
        <span class="col grow" style="gap:4px"><b>${esc(b.name)}</b>
          <span class="sm mut">${esc(t('boxes.parts', {n: counts.get(b.id) || 0}))}${children(b.id).length ? ` · ${esc(t('boxes.subboxes', {n: children(b.id).length}))}` : ''}</span></span></a>`;
  const secs = sections(tops);
  const allShut = secs.every((sec) => shutSections.has(sec.key));
  return `<section class="col" style="gap:12px">
      <div class="row"><span class="lbl grow">${esc(t('boxes.pick_one'))}</span>
        <button class="btn quiet sm" data-act="box-sections-all" data-v="${allShut ? 'open' : 'shut'}">${esc(t(allShut ? 'boxes.sections_open' : 'boxes.sections_shut'))}</button></div>
      ${secs.map((sec) => {
        const open = !shutSections.has(sec.key);
        const parts = sec.boxes.reduce((n, b) => n + (counts.get(b.id) || 0), 0);
        return `<div class="bsec card">${sectionHead(sec, open, `${t('boxes.title', {n: sec.boxes.length})} · ${t('boxes.parts', {n: parts})}`)}
          ${open ? `<div class="btiles">${sec.boxes.map(tile).join('')}</div>` : ''}</div>`;
      }).join('')}
    </section>`;
}

/** Boxes as the Boxes screen counts them: no recovery boxes, no compartments.
 * The navigation badge uses the same count, so the two agree. */
export function ownBoxes() {
  return state.snap ? state.snap.boxes.filter((b) => !b.recovery && !isCell(b)) : [];
}

/* --- screens ------------------------------------------------------------- */

/** Boxes: the tree on the left, the chosen box on the right (mock-up 12). */
export function boxesView(selected = null) {
  if (!state.snap) return `${loading()}`;
  const box = selected != null ? state.boxById.get(selected) : null;
  if (selected != null && !box) return `<div class="empty">${esc(t('boxes.missing'))}</div>`;
  if (selected !== folded.last) {
    // A newly opened box: unfold the way to it, even if it was folded by hand.
    folded.last = selected;
    if (box) for (const b of ancestors(box.id)) folded.shut.delete(b.id);
  }
  const counts = subtreeCounts();
  if (state.snap.boxes.some((b) => b.recovery)) loadPending();
  const own = ownBoxes();
  const inBoxes = state.snap.parts.filter((p) => p.locs.some((l) => !state.boxById.get(l.box)?.recovery)).length;
  return `<div class="row wrap" style="justify-content:space-between;gap:16px">
      <div class="col" style="gap:6px"><span class="lbl">${esc(t('nav.boxes'))}</span>
        <h1 class="h1">${esc(t('boxes.title', {n: own.length}))} · ${esc(t('boxes.parts_inside', {n: inBoxes}))}</h1></div>
      <div class="row wrap">
        <button class="btn" data-act="box-wizard" data-v="">${icon('plus')}${esc(t('boxes.new_top'))}</button>
        <span class="actbar"><a class="btn pri" href="#/sort">${icon('sort')}${esc(t('boxes.sort_mode'))}</a></span></div></div>
    <div class="bxwrap${box ? ' picked' : ''}">
      ${treePane(selected, counts)}
      ${box ? detailPane(box, counts) : overviewPane(counts)}
    </div>`;
}

export function boxView(id) {
  return boxesView(id);
}

/* --- sort mode with the assistant's plan (ADR-038) -------------------------- */

// part id → {box, why}; read when sort mode is on screen, at most every 15 s.
const plan = {byPart: new Map(), at: 0, loading: false, minNew: 5};

export function loadPlan(force = false) {
  if (plan.loading || (!force && Date.now() - plan.at < 15000)) return Promise.resolve();
  plan.loading = true;
  return getJson('/api/hub/placements').then((data) => {
    plan.byPart = new Map((data.placements || []).map((x) => [x.part, x]));
    plan.minNew = data.min_new || plan.minNew;
    plan.at = Date.now();
    hooks.render();
  }).catch(() => { plan.at = Date.now(); }).finally(() => { plan.loading = false; });
}

/** The box a proposal points at: its box, or a box created since under the
 * proposed name (the server relinks it on the next read). */
function proposedBox(proposal) {
  if (!proposal) return null;
  if (proposal.box != null) return state.boxById.get(proposal.box) || null;
  const name = fold(proposal.new || '');
  return state.snap.boxes.find((b) => !b.recovery && !isCell(b) && fold(b.name) === name) || null;
}

/** The assistant's proposal for a part: `{box, name, why, isNew}` or null. */
export function planFor(partId) {
  loadPlan();
  const proposal = plan.byPart.get(partId);
  if (!proposal) return null;
  const box = proposedBox(proposal);
  // How many loose parts wait for the same new box: a box for one part is
  // not worth creating (ADR-038 pt 8).
  const count = box ? 0 : [...plan.byPart.values()].filter((x) => x.new === proposal.new && x.box == null
    && state.byId.get(x.part) && !placed(state.byId.get(x.part))).length;
  return {box, name: box ? box.code : proposal.new, why: proposal.why, isNew: !box, worth: count >= plan.minNew, count, min: plan.minNew};
}

/** Forget a proposal locally after the part went into a box. */
export function planDone(partId) { plan.byPart.delete(partId); }


// Bulk work in sort mode: ticked parts, and "show only what is planned for box X".
const pick = {sel: new Set(), only: null};

/** Loose parts registered from the same queue photo as `p` (with `p`). */
function photoGroup(p) {
  if (p.grp == null) return [p];
  return state.snap.parts.filter((x) => x.grp === p.grp && isLoose(x));
}

/** The top box a compartment (or the box itself) belongs to. */
export function rootBox(box) {
  let b = box;
  while (b && b.parent != null && state.boxById.get(b.parent)) b = state.boxById.get(b.parent);
  return b || null;
}

/** A box in small: its compartments with their numbers, taken ones filled,
 the one named by `onCode` marked — to find the place at a glance (Piotr,
 2026-11-22). A click runs `act` with the compartment in data-slot (its code)
 and data-cell (its id). '' = the box has no layout. */
export function boxMini(box, onCode, act, v = '') {
  const cells = cellsOf(box);
  if (!cells.length) return '';
  const html = cells.map(({cell, c}) => {
    const area = `grid-row:${cell.r + 1} / span ${cell.h};grid-column:${cell.c + 1} / span ${cell.w}`;
    const no = String(cell.n).padStart(2, '0');
    if (!c) return `<span class="free" style="${area}">${esc(no)}</span>`;
    const cls = `${c.n ? '' : 'free'}${c.code === onCode ? ' on' : ''}`.trim();
    return `<button type="button" class="${cls}" style="${area}" data-act="${act}" data-v="${esc(v)}" data-slot="${esc(c.code)}" data-cell="${c.id}"
      title="${esc(t('add.box.slot', {slot: no}))}">${esc(no)}</button>`;
  }).join('');
  return `<div class="bmini" style="--cols:${box.layout.cols}" aria-label="${esc(box.name)}">${html}</div>`;
}

/** Compartments of a box made by the creator, in label order; [] = none. */
export function cellsOf(box) {
  if (!box?.layout) return [];
  const byName = new Map(children(box.id).map((c) => [c.name, c]));
  return box.layout.cells.map((cell) => ({cell, c: byName.get(String(cell.n).padStart(2, '0'))}));
}

function sortRow(p, box) {
  const proposal = plan.byPart.get(p.id);
  const target = proposedBox(proposal);
  const group = photoGroup(p);
  const tags = [];
  if (target && target !== box) tags.push(`<button class="chip bx" data-act="sort-only" data-v="${target.id}" title="${esc(t('sort.only_hint', {code: target.code}))}">${esc(t('sort.plan_for', {code: target.code}))}</button>`);
  if (proposal && !target) tags.push(`<span class="chip">${esc(t('sort.plan_new', {name: proposal.new}))}</span>`);
  if (group.length > 1) tags.push(`<span class="chip">${esc(t('sort.group_n', {n: group.length}))}</span>`);
  const buttons = box ? `<div class="row wrap sortbtns">
      <button class="btn" data-act="sort-put" data-v="${p.id}">${icon('move')}${esc(t('sort.put'))}</button>
      ${group.length > 1 ? `<button class="btn" data-act="sort-put-group" data-v="${p.id}">${esc(t('sort.put_group', {n: group.length}))}</button>` : ''}
      ${proposal && target === box ? `<button class="btn ghost" data-act="sort-plan-drop" data-v="${p.id}">${esc(t('sort.not_here'))}</button>` : ''}
    </div>` : '';
  const why = proposal?.why && target === box ? `<p class="sm mut">${esc(proposal.why)}</p>` : '';
  // One line: tick, part, buttons on the right (Piotr, 2026-11-19: "compress the rows").
  return `<div class="card sortrow col${pick.sel.has(p.id) ? ' on' : ''}">
      <div class="row sortline">
        <label class="tick"><input type="checkbox" data-act="sort-sel" data-v="${p.id}"${pick.sel.has(p.id) ? ' checked' : ''} aria-label="${esc(t('sort.select'))}"></label>
        <div class="grow" style="min-width:0">${partRow(p)}</div>${buttons}</div>
      ${why || tags.length ? `<div class="row wrap sortmeta">${tags.join('')}${why}</div>` : ''}</div>`;
}

// "In this box": what already went into the sort box, so a wrong compartment
// can be put right (Piotr, 2026-11-19). Folded by default.
const inbox = {open: false};
// Sort mode screen state: the assistant's plan folded to one line.
const sortUi = {planOpen: false};

function inBoxParts(box) {
  const ids = new Set([box.id, ...children(box.id).map((c) => c.id)]);
  const out = [];
  for (const p of state.snap.parts) {
    for (const loc of p.locs) if (ids.has(loc.box)) out.push({p, at: loc.box});
  }
  const code = (x) => state.boxById.get(x.at)?.code || '';
  return out.sort((a, b) => code(a).localeCompare(code(b), undefined, {numeric: true}) || byName(a.p, b.p));
}

function inBoxBlock(box) {
  if (!box) return '';
  const rows = inBoxParts(box);
  const cells = cellsOf(box).length > 0;
  const head = `<button class="row inbox-head" data-k="inbox" data-act="sort-inbox" aria-expanded="${inbox.open}">
      <span class="inbox-tw" aria-hidden="true">${inbox.open ? '▾' : '▸'}</span><span class="lbl grow">${esc(t('sort.in_box', {code: box.code, n: rows.length}))}</span></button>`;
  if (!inbox.open) return `<div class="card col inbox">${head}</div>`;
  const list = rows.map(({p, at}) => `<div class="row sortline inbox-row">
      <span class="chip bx">${esc(state.boxById.get(at)?.code || '')}</span>
      <a class="grow clamp1" href="#/part/${p.id}" data-act="part-peek" data-v="${p.id}" style="min-width:0">${esc(p.name)} <span class="mut sm">#${p.id}${(p.lbl || []).length ? ` · ${esc(p.lbl.join(', '))}` : ''}</span></a>
      <div class="row wrap sortbtns">
        ${cells ? `<button class="btn" data-act="sort-move" data-v="${p.id}" data-from="${at}">${icon('move')}${esc(t('sort.move_cell'))}</button>` : ''}
        <button class="btn ghost" data-act="sort-takeout" data-v="${p.id}" data-from="${at}">${esc(t('sort.take_out'))}</button>
      </div></div>`).join('');
  return `<div class="card col inbox">${head}${rows.length ? list : `<p class="sm mut">${esc(t('sort.in_box_empty'))}</p>`}</div>`;
}

export function sortView() {
  if (!state.snap) return `${loading()}`;
  loadPlan();
  const stocked = state.snap.parts.filter(onHand);
  const loose = stocked.filter((p) => !placed(p));
  const left = loose.length;
  const q = fold(state.q.trim());
  const match = (p) => !q || q.split(/\s+/).every((tok) => state.hay.get(p.id)?.[0].includes(tok));
  const done = stocked.length - left;
  const pct = stocked.length ? Math.round((done / stocked.length) * 100) : 100;
  const box = state.sortBox != null ? state.boxById.get(state.sortBox) : null;

  // The plan, box by box: only parts that are still loose.
  const perBox = new Map();
  const perNew = new Map();
  for (const p of loose) {
    const proposal = plan.byPart.get(p.id);
    const target = proposedBox(proposal);
    if (target) {
      if (!perBox.has(target.id)) perBox.set(target.id, []);
      perBox.get(target.id).push(p);
    } else if (proposal?.new) {
      if (!perNew.has(proposal.new)) perNew.set(proposal.new, []);
      perNew.get(proposal.new).push(p);
    }
  }
  const worth = [...perNew].filter(([, ps]) => ps.length >= plan.minNew).sort((a, b) => b[1].length - a[1].length);
  const small = [...perNew].filter(([, ps]) => ps.length < plan.minNew);
  const newChips = perNew.size ? `<div class="col" style="gap:10px">
      <span class="lbl">${esc(t('sort.new_title'))}</span>
      ${worth.length ? `<div class="row wrap">${worth.map(([name, ps]) => `<button class="btn" data-act="sort-new-box" data-v="${esc(name)}">${icon('plus')}${esc(name)} · ${esc(number(ps.length))}</button>`).join('')}</div>` : ''}
      ${small.length ? `<p class="sm mut">${esc(t('sort.new_small', {min: plan.minNew, list: small.map(([name, ps]) => `${name} (${ps.length})`).join(', ')}))}</p>` : ''}
    </div>` : '';
  const planBoxes = [...perBox.keys()].map((id) => state.boxById.get(id))
    .sort((a, b) => a.code.localeCompare(b.code, undefined, {numeric: true}));
  const planGrid = planBoxes.length ? `<div class="col" style="gap:10px">
      <span class="lbl">${esc(t('sort.plan_title'))}</span>
      <div class="row wrap">${planBoxes.map((b) => `<button class="btn${box?.id === b.id ? ' on' : ''}" aria-pressed="${box?.id === b.id}" data-act="sort-plan-box" data-v="${b.id}" title="${esc(b.path)}">${icon('box')}${esc(b.code)} · ${esc(number(perBox.get(b.id).length))}</button>`).join('')}</div></div>` : '';
  // The plan (often ~60 boxes) is one folded line until asked for (UI audit 2026-11-19).
  const planChips = planBoxes.length || perNew.size ? `<div class="card col planfold" style="gap:12px">
      <button class="row disc" data-act="sort-plan-fold" aria-expanded="${sortUi.planOpen}">
        <span class="tw" aria-hidden="true">${icon('next')}</span>
        <span class="grow">${esc(t('sort.plan_line', {n: planBoxes.length}))}${worth.length ? ` · ${esc(t('sort.plan_new_n', {n: worth.length}))}` : ''}</span></button>
      ${sortUi.planOpen ? `${planGrid}${newChips}` : ''}</div>` : '';

  const bar = box
    ? `<div class="sortbar"><span class="lbl">${esc(t('sort.putting_into'))}</span>
        <button class="sortbox grow" data-act="box-quick" data-v="${box.id}" title="${esc(t('quick.open_hint'))}"><span class="chip bx lg">${esc(box.code)}</span><span class="mut">${esc(box.path)}</span>${icon('edit')}</button>
        <span class="actbar"><button class="btn" data-act="sort-pick">${esc(t('sort.change'))}</button>
        <button class="btn ghost" data-act="sort-stop">${esc(t('sort.finish'))}</button></span></div>`
    : `<div class="sortbar"><span class="grow">${esc(t(planBoxes.length ? 'sort.choose_plan' : 'sort.choose_first'))}</span>
        <span class="actbar"><button class="btn pri" data-act="sort-pick">${icon('box')}${esc(t('sort.choose'))}</button></span></div>`;

  const planned = box ? (perBox.get(box.id) || []).filter(match).sort(byName) : [];
  const plannedIds = new Set(planned.map((p) => p.id));
  const onlyBox = pick.only != null ? state.boxById.get(pick.only) : null;
  const rest = loose.filter((p) => !plannedIds.has(p.id) && match(p)
    && (!onlyBox || proposedBox(plan.byPart.get(p.id)) === onlyBox)).sort(byName);
  const visible = [...planned, ...rest.slice(0, 200)].map((p) => p.id);
  // Ticks stay only on parts still in the pile.
  for (const id of [...pick.sel]) if (!loose.some((p) => p.id === id)) pick.sel.delete(id);
  const n = pick.sel.size;
  const bulk = `<div class="sortbar bulk">
      ${n ? `<b>${esc(t('sort.selected', {n}))}</b>
        ${box ? `<button class="btn pri" data-act="sort-put-sel">${icon('move')}${esc(t('sort.put_sel', {code: box.code}))}</button>` : ''}
        <button class="btn" data-act="sort-replan">${esc(t('sort.replan'))}</button>
        <button class="btn ghost" data-act="sort-sel-none">${esc(t('sort.select_none'))}</button>`
      : `<span class="grow sm mut">${esc(t('sort.select_hint'))}</span>`}
      <span class="grow"></span>
      ${onlyBox ? `<button class="chip bx" data-act="sort-only" data-v="">${esc(t('sort.only_off', {code: onlyBox.code}))} ✕</button>` : ''}
      <button class="btn quiet" data-act="sort-sel-all" data-v="${visible.join(',')}">${esc(t('sort.select_all', {n: visible.length}))}</button></div>`;
  const allBtn = box && planned.length > 1
    ? `<button class="btn" data-act="sort-put-all">${esc(t('sort.put_all', {n: planned.length}))}</button>` : '';
  const planList = box && planned.length ? `<div class="row wrap" style="justify-content:space-between">
        <span class="lbl">${esc(t('sort.plan_box', {code: box.code, n: planned.length}))}</span>${allBtn}</div>
      <div class="list col" style="gap:8px">${planned.map((p) => sortRow(p, box)).join('')}</div>
      <span class="lbl">${esc(t('sort.rest'))}</span>` : '';
  return `<div class="col" style="gap:6px"><span class="lbl">${esc(t('sort.kicker'))}</span>
      <h1 class="h1">${esc(t('sort.title', {n: left}))}</h1></div>
    <div class="card col" style="gap:10px">
      <p class="sm">${esc(t('sort.progress', {done: number(done), all: number(stocked.length)}))}</p>
      <div class="meter"><b style="width:${pct}%"></b></div></div>
    ${planChips}
    ${bar}
    ${inBoxBlock(box)}
    ${bulk}
    ${planList}
    <div class="list col" style="gap:8px">${rest.length
      ? rest.slice(0, 200).map((p) => sortRow(p, box)).join('')
      : `<div class="empty">${esc(t(left ? 'find.empty' : 'sort.all_done'))}</div>`}</div>`;
}

/** Put parts into the sort box: a box with compartments asks which one. */
async function putParts(ids) {
  const box = state.boxById.get(state.sortBox);
  if (!box || !ids.length) return;
  if (cellsOf(box).length) {
    state.sheet = {kind: 'sort-cell', box: box.id, parts: ids};
    return;
  }
  await putInto(box.id, ids);
}

async function putInto(target, ids) {
  const where = state.boxById.get(target);
  const out = await guarded(() => send('POST', '/api/hub/sort/put', {parts: ids, box: target}));
  if (!out) return;
  // The rows put away fold out of the pile; "In <box>" lights up.
  await collapse(out.done.map((id) => document.querySelector(`.sortrow input[data-v="${id}"]`)?.closest('.sortrow')));
  flashAfterRender('inbox');
  for (const row of out.rows) replaceRow(row);
  for (const id of out.done) { plan.byPart.delete(id); pick.sel.delete(id); }
  state.sheet = null;
  const msg = out.skipped.length
    ? t('sort.put_some', {n: out.done.length, code: where?.code || '', m: out.skipped.length})
    : t('sort.put_many', {n: out.done.length, code: where?.code || ''});
  const failed = Boolean(out.skipped.length && !out.done.length);
  // A wrong tap is taken back from the toast: the whole put is one operation.
  toast(msg, failed, out.done.length && out.batch ? {label: t('hist.undo'), act: 'sort-undo', v: out.batch} : null);
}

/** Move one part from compartment `from` to `target` (the card's "Move"). */
async function moveInto(target, partId, from) {
  const out = await guarded(() => send('POST', `/api/warsztat/parts/${partId}/box`, {box: target, from}));
  if (!out) return;
  undoToast(t('sort.moved', {code: state.boxById.get(target)?.code || ''}), out);
  if (out.row) replaceRow(out.row);
  state.sheet = null;
}

/* What the box code letters mean (Settings → Inventory), shown as a legend. */
const legend = {codes: null, loading: false};

function loadLegend() {
  if (legend.codes || legend.loading) return;
  legend.loading = true;
  getJson('/api/settings/inventory').then((d) => { legend.codes = d.box_codes || []; hooks.render(); })
    .catch(() => { legend.codes = []; }).finally(() => { legend.loading = false; });
}

export function legendHtml() {
  loadLegend();
  if (!legend.codes?.length) return '';
  return `<p class="sm mut" style="margin:0">${legend.codes.map((c) => `<b>${esc(c.code)}</b> ${esc(c.text)}`).join(' · ')}</p>`;
}

export function legendChanged(codes) { legend.codes = codes; }

/** A collecting container for bags (ADR-043): the letter of the box's own code
 * ("K01" → K, "K01/T03" → T, "SD04" → SD) is marked `bags` in Settings → Inventory.
 * Parts in it are found by the `#` on the bag label, not by a compartment. */
export function isBagBox(box) {
  loadLegend();
  const letters = /^[A-Za-z]+/.exec(String(box?.code || '').split('/').pop())?.[0]?.toUpperCase();
  return Boolean(letters && legend.codes?.some((c) => c.bags && c.code === letters));
}

/** The compartments of a creator box as buttons, plus "the box itself". */
function cellGrid(box, act) {
  const html = cellsOf(box).map(({cell, c}) => {
    const area = `grid-row:${cell.r + 1} / span ${cell.h};grid-column:${cell.c + 1} / span ${cell.w};aspect-ratio:auto`;
    const no = String(cell.n).padStart(2, '0');
    return c
      ? `<button class="bcell${c.n ? '' : ' free'}" data-act="${act}" data-v="${c.id}" style="${area}"><b>${esc(no)}</b>${c.n ? `<span class="sm">${esc(number(c.n))}</span>` : ''}</button>`
      : `<span class="bcell free" style="${area}"><b>${esc(no)}</b></span>`;
  }).join('');
  return `<div class="bgrid" style="--cols:${box.layout.cols}">${html}</div>
    <div class="row wrap end">
      ${box.recovery ? '' : `<button class="btn ghost" data-act="cell-layout" data-v="${box.id}">${icon('sort')}${esc(t('wiz.open'))}</button>`}
      <button class="btn ghost" data-act="${act}" data-v="${box.id}">${esc(t('sort.cell_none'))}</button></div>`;
}

/* --- box picker ---------------------------------------------------------- */

/** Other screens answer a pick here: `pickers[purpose] = async (boxId, sheet) => …`. */
export const pickers = {};

async function setParent(boxId, parent) {
  const out = await guarded(() => send('POST', `/api/warsztat/boxes/${boxId}/parent`, {parent}), t('card.saved'));
  if (!out) return;
  replaceBoxes(out.boxes);
  state.sheet = null;
}
pickers.boxparent = async (id, sheet) => { await setParent(sheet.box, id); };
// The same picker everywhere (Piotr 2026-11-17): search → box → compartment,
// and "New box" through the creator. Only these choose a whole box on purpose.
const BOX_ONLY = ['sort', 'replan', 'boxparent'];

/** One look for "which box" in every form: the chosen box (code and path),
 * a button that opens the picker, and ✕ for "no box". */
export function boxField({box = null, code = '', pick, v = '', clear = null, none = 'box.loose'}) {
  const label = box ? box.code : code;
  return `<div class="row wrap" style="gap:8px;align-items:center">
    ${label ? `<span class="chip bx lg">${esc(label)}</span><span class="sm mut grow" style="min-width:0">${esc(box?.path || '')}</span>`
      : `<span class="sm mut grow">${esc(t(none))}</span>`}
    <button type="button" class="btn" data-act="${pick}" data-v="${esc(String(v))}">${icon('box')}${esc(t(label ? 'boxf.change' : 'boxf.pick'))}</button>
    ${label && clear ? `<button type="button" class="btn quiet icon" data-act="${clear}" data-v="${esc(String(v))}" aria-label="${esc(t('boxf.clear'))}" title="${esc(t('boxf.clear'))}">${icon('close')}</button>` : ''}
  </div>`;
}

// "Change the plan" for ticked parts: the person names another box.
pickers.replan = async (boxId) => {
  const ids = [...pick.sel];
  const where = state.boxById.get(boxId);
  const out = await guarded(() => send('POST', '/api/hub/placements', {parts: ids, box: boxId}),
    t('sort.replanned', {n: ids.length, code: where?.code || ''}));
  if (!out) return;
  for (const id of ids) plan.byPart.set(id, {part: id, box: boxId, new: '', why: t('sort.replan_why')});
  pick.sel.clear();
  state.sheet = null;
};


/** Open the picker. `sheet.purpose`: put | move (card), sort (sort mode). */
export function openBoxPicker(sheet) {
  state.sheet = {kind: 'box-pick', ...sheet};
}

function pickRow(box) {
  const hay = fold(`${box.code} ${box.name} ${box.path}`);
  return `<button class="pick" data-act="pick-box" data-v="${box.id}" data-hay="${esc(hay)}">
    <span class="chip bx">${esc(box.code)}</span><span class="grow">${esc(box.path)}</span>
    <span class="ct">${box.n ? esc(number(box.n)) : ''}</span></button>`;
}

/** Which section the box is for (ADR-044): chosen here, else read from what
 * lies in it. Things of another section are never proposed into it. */
function boxSectionRow(box) {
  const secs = state.snap?.sections || [];
  if (secs.length < 2 || box.recovery || isCell(box)) return '';
  const guess = secs.find((x) => x.id === box.sec);
  const auto = box.own_sec == null
    ? (guess ? t('boxes.section_auto_is', {name: guess.name}) : t('boxes.section_auto_empty'))
    : t('boxes.section_auto');
  return `<label class="row wrap boxsec"><span class="lbl">${esc(t('boxes.section'))}</span>
      <select class="inp" data-box-section="${box.id}" aria-label="${esc(t('boxes.section'))}">
        <option value=""${box.own_sec == null ? ' selected' : ''}>${esc(auto)}</option>
        ${secs.map((x) => `<option value="${x.id}"${box.own_sec === x.id ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}</select>
      <span class="sm mut">${esc(t('boxes.section_hint'))}</span></label>`;
}

/** The section <select> on a box page; hub.js passes change events here. */
export async function onBoxSection(boxId, value) {
  const out = await guarded(() => send('PUT', `/api/hub/boxes/${boxId}/section`, {section: value ? Number(value) : null}), t('card.saved'));
  if (out) replaceBoxes(out.boxes);
}

export const sheets = {
  // Which part from the inventory goes into this box or compartment.
  'box-find': (sheet) => {
    const box = state.boxById.get(sheet.box);
    if (!box) return '';
    return `<h2 class="h2">${esc(t('boxes.find_title', {code: box.code}))}</h2>
      <input class="inp" id="box-find" data-box="${box.id}" type="search" autocomplete="off" placeholder="${esc(t('boxes.find_ph'))}" value="${esc(findText(box.id))}">
      <div id="box-find-hits" class="list col" style="gap:8px">${findHits(findText(box.id), box.id)}</div>
      <div class="row wrap end"><a class="btn ghost" href="#/box/${box.id}">${esc(t('boxes.find_open', {code: box.code}))}</a>
        <button class="btn ghost" data-act="sheet-close">${esc(t('boxes.find_close'))}</button></div>`;
  },
  // Which compartment of the sort box the parts go to (ADR-038).
  'sort-cell': (sheet) => {
    const box = state.boxById.get(sheet.box);
    const names = sheet.parts.map((id) => state.byId.get(id)?.name).filter(Boolean);
    return `<h2 class="h2">${esc(t('sort.cell_title', {code: box.code}))}</h2>
      <p class="sm mut">${esc(names.length > 1 ? t('sort.cell_many', {n: names.length, first: names[0]}) : names[0] || '')}</p>
      ${cellGrid(box, 'sort-cell')}`;
  },
  // A part put in a collecting container without a printed label (ADR-043).
  'bag-label-ask': (sheet) => `<h2 class="h2">${esc(t('bag.ask_title', {n: sheet.part, code: sheet.code}))}</h2>
      <p class="mut">${esc(t('bag.ask_text'))}</p>
      <div class="row wrap end"><button class="btn ghost" data-act="sheet-close">${esc(t('bag.ask_skip'))}</button>
        <button class="btn pri" data-act="label-open">${icon('tag')}${esc(t('bag.ask_print'))}</button></div>`,
  // A box with compartments chosen in the picker: which compartment.
  'cell-pick': (sheet) => {
    const box = state.boxById.get(sheet.box);
    return `<h2 class="h2">${esc(t('sort.cell_title', {code: box.code}))}</h2>${cellGrid(box, 'cell-pick')}`;
  },
  // Quick edit of the box being filled, without leaving sorting.
  'box-quick': (sheet) => {
    const box = state.boxById.get(sheet.box);
    if (!box) return '';
    const back = `data-back="${box.id}"`;
    const layout = box.layout ? t('quick.layout_now', {rows: box.layout.rows, cols: box.layout.cols}) : t('quick.layout_none');
    return `<h2 class="h2"><span class="chip bx lg">${esc(box.code)}</span> ${esc(box.name)}</h2>
      <div class="quick">
        <button type="button" class="bphoto" data-act="box-photo-src" data-v="${box.id}" ${back} title="${esc(t(box.photo ? 'boxes.photo_new' : 'boxes.photo_add'))}" aria-label="${esc(t(box.photo ? 'boxes.photo_new' : 'boxes.photo_add'))}">${box.photo ? `<img src="${esc(box.photo.replace(/w=\d+/, 'w=640'))}" alt="">` : `<span class="nophoto">${icon('camera')}</span>`}</button>
        <div class="col picks">
          <button class="pick" data-act="box-rename" data-v="${box.id}" ${back}>${icon('edit')}<span class="col grow"><b>${esc(t('boxes.rename'))}</b><span class="sm mut">${esc(box.name)}</span></span></button>
          ${box.recovery || isCell(box) ? '' : `<button class="pick" data-act="box-wizard-quick" data-v="${box.id}">${icon('sort')}<span class="col grow"><b>${esc(t('wiz.open'))}</b><span class="sm mut">${esc(layout)}</span></span></button>`}
          <button class="pick" data-act="label-open-box" data-v="${box.id}">${icon('tag')}<span class="col grow"><b>${esc(t('label.button'))}</b><span class="sm mut">${esc(t('quick.label_sub'))}</span></span></button>
          <button class="pick" data-act="box-photo-src" data-v="${box.id}" ${back}>${icon('camera')}<span class="col grow"><b>${esc(t(box.photo ? 'boxes.photo_new' : 'boxes.photo_add'))}</b><span class="sm mut">${esc(t('quick.photo_sub'))}</span></span></button>
        </div>
      </div>
      <div class="row wrap end"><button class="btn ghost" data-act="box-quick-page" data-v="${box.id}">${esc(t('quick.open_page'))}</button>
        <button class="btn pri" data-act="sheet-close">${esc(t('quick.done'))}</button></div>`;
  },
  // Where the box photo comes from: the bench camera, this device's camera, a file.
  'box-photo-src': (sheet) => `<h2 class="h2">${esc(t('boxes.photo_src'))}</h2>
      <div class="col picks">
        <button class="pick" data-act="box-photo-bench" data-v="${sheet.box}">${icon('camera')}<span class="col grow"><b>${esc(t('boxes.photo_bench'))}</b><span class="sm mut">${esc(t('boxes.photo_bench_sub'))}</span></span></button>
        <button class="pick" data-act="box-photo-device" data-v="${sheet.box}">${icon('camera')}<span class="col grow"><b>${esc(t('boxes.photo_device'))}</b><span class="sm mut">${esc(t('boxes.photo_device_sub'))}</span></span></button>
        <label class="pick">${icon('image')}<span class="col grow"><b>${esc(t('boxes.photo_file'))}</b><span class="sm mut">${esc(t('boxes.photo_file_sub'))}</span></span>
          <input type="file" accept="image/*" data-upload="box-photo" data-v="${sheet.box}"${sheet.back ? ` data-back="${sheet.back}"` : ''} hidden></label>
      </div>`,
  'box-pick': (sheet) => {
    const recent = recentBoxes().map((id) => state.boxById.get(id)).filter((b) => b && !b.recovery && !isCell(b));
    const skip = new Set(sheet.purpose === 'move' ? [sheet.from] : []);
    if (sheet.purpose === 'boxparent') {
      skip.add(sheet.box);
      for (const b of state.snap.boxes) if (ancestors(b.id).some((a) => a.id === sheet.box)) skip.add(b.id);
    }
    const all = [...state.snap.boxes].filter((b) => !skip.has(b.id) && !b.recovery && !isCell(b))
      .sort((a, b) => a.code.localeCompare(b.code, undefined, {numeric: true}));
    const title = t(sheet.purpose === 'move' ? 'pick.title_move' : sheet.purpose === 'sort' ? 'pick.title_sort' : sheet.purpose === 'replan' ? 'pick.title_replan' : sheet.purpose === 'propbox' ? 'pick.title_where' : sheet.purpose === 'boxparent' ? 'pick.title_parent' : 'pick.title_put');
    // From an Add-queue item: also "no box" and a typed recovery slot (P1-07).
    const thing = sheet.purpose === 'thing' ? `<div class="row wrap">
        <button class="btn quiet" data-act="thing-back">${icon('back')}${esc(t('thing.back'))}</button>
        <button class="btn" data-act="thing-box-clear">${esc(t('thing.box_none'))}</button>
        <button class="btn" data-act="thing-slot-type">${icon('recycle')}${esc(t('thing.slot_typed'))}</button></div>` : '';
    // Putting a recovered piece away: a new box goes through the creator (ADR-037).
    // After choosing a loose bag for a new thing (Add): done, or the bag's own box.
    const chosen = sheet.optional ? state.boxById.get(sheet.box) : null;
    const rec = chosen
      ? `<p class="sm">${esc(t('pick.bag_set', {code: chosen.code}))}</p>
         <div class="row wrap"><button class="btn pri" data-act="sheet-close">${icon('check')}${esc(t('pick.bag_done'))}</button></div>
         <span class="lbl">${esc(t('pick.bag_into', {code: chosen.code}))}</span>`
      : sheet.purpose === 'boxparent'
        ? `<div class="row wrap"><button class="btn" data-act="box-parent-top">${esc(t('boxf.top'))}</button></div>` : '';
    const fresh = `<div class="row wrap"><button class="btn" data-act="pick-new-box">${icon('plus')}${esc(t('pick.new_box'))}</button></div>`;
    return `<h2 class="h2">${esc(chosen ? chosen.name : title)}</h2>${thing}${rec}${fresh}
      <label class="search">${icon('search')}<input data-filter="pick" placeholder="${esc(t('pick.search'))}" autocomplete="off"></label>
      ${recent.length ? `<span class="lbl">${esc(t('pick.recent'))}</span><div class="col picks">${recent.filter((b) => !skip.has(b.id)).map(pickRow).join('')}</div>` : ''}
      <span class="lbl">${esc(t('pick.all'))}</span>
      <div class="col picks" id="pick-all">${all.map(pickRow).join('')}</div>`;
  },
  'box-name': (sheet) => `<h2 class="h2">${esc(t(sheet.box ? 'boxes.rename' : 'boxes.new_title'))}</h2>
      ${sheet.code ? `<p class="mut">${esc(t('boxes.new_code', {code: sheet.code}))}</p>` : ''}
      ${sheet.box ? `<p class="sm mut">${esc(t('boxes.rename_hint'))}</p>` : ''}
      <form class="col form" data-form="box-name">
        <label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="name" value="${esc(sheet.name || '')}" required maxlength="80"></label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div>
      </form>`,
};

export const forms = {
  'box-name': async (data, sheet) => {
    const name = String(data.get('name') || '').trim();
    if (sheet.box) {
      const out = await guarded(() => send('POST', `/api/warsztat/boxes/${sheet.box}/name`, {name}), t('card.saved'));
      if (!out) return;
      replaceBoxes(out.boxes);
      if (sheet.back) { state.sheet = {kind: 'box-quick', box: sheet.back}; return; }
    } else {
      const out = await guarded(() => send('POST', '/api/warsztat/boxes', {parent: sheet.parent, name}), t('boxes.created'));
      if (!out) return;
      replaceBoxes(out.boxes);
      if (sheet.iid) {
        await thingBoxChosen(out.created, sheet);
        return;
      }
      location.hash = `#/box/${out.created}`;
    }
    state.sheet = null;
  },
};

/* --- actions ------------------------------------------------------------- */

async function saveBoxPhoto(boxId, file, back = null) {
  const form = new FormData();
  form.append('photo', file);
  const out = await guarded(() => send('POST', `/api/warsztat/boxes/${boxId}/photo`, form), t('card.saved'));
  if (out) replaceBoxes(out.boxes);
  state.sheet = back ? {kind: 'box-quick', box: back} : null;
  hooks.render();
}

export function makeActions({cardBoxChosen, manualBoxChosen, recoveryBoxChosen}) {
  const base = {
    'box-photo-toggle': () => { localStorage.setItem(PHOTO_KEY, localStorage.getItem(PHOTO_KEY) === '1' ? '0' : '1'); },
    'box-photo-src': (v, el) => { state.sheet = {kind: 'box-photo-src', box: Number(v), back: Number(el?.dataset.back) || null}; },
    'box-photo-bench': (v) => { benchPhoto({kind: 'box', bid: Number(v)}); return false; },
    'box-photo-device': (v) => {
      const back = state.sheet?.back || null;
      state.sheet = null;
      openPhoneCamera({kind: 'box', bid: Number(v)}, (files) => files[0] && saveBoxPhoto(Number(v), files[0], back));
    },
    // Quick edit from the sort bar (name, layout, label, photo) — sorting stays where it was.
    'box-quick': (v) => { state.sheet = {kind: 'box-quick', box: Number(v)}; },
    'box-quick-page': (v) => { state.sheet = null; location.hash = `#/box/${Number(v)}`; },
    'box-wizard-quick': (v) => {
      const id = Number(v);
      openWizard({box: id, then: {done: async () => { state.sheet = {kind: 'box-quick', box: id}; hooks.render(); }}});
    },
    // Reshape the compartments while choosing one (Piotr 2026-11-20): after
    // saving, the same "which compartment" question comes back with the new layout.
    'cell-layout': (v) => {
      const back = state.sheet;
      openWizard({box: Number(v), then: {done: async () => { state.sheet = {...back}; hooks.render(); }}});
    },
    'pick-box': async (v) => {
      const id = Number(v);
      rememberBox(id);
      await chooseBox(id, state.sheet);
    },
    // "New box" from the picker: the creator, then back to what the picker was for.
    'pick-new-box': () => {
      const sheet = state.sheet;
      openWizard({then: {done: async (id) => { rememberBox(id); await chooseBox(id, sheet); hooks.render(); }}});
    },
    'cell-pick': async (v) => {
      const prev = state.sheet.prev;
      state.sheet = prev;
      await finishPick(Number(v), prev);
    },
    'sort-new-box': (v) => { openWizard({name: v}); },
    'box-parent': (v) => openBoxPicker({purpose: 'boxparent', box: Number(v)}),
    'box-parent-top': async () => { await setParent(state.sheet.box, null); },
    'sort-sel': (v) => { const id = Number(v); if (pick.sel.has(id)) pick.sel.delete(id); else pick.sel.add(id); },
    'sort-sel-all': (v) => { for (const id of String(v).split(',').filter(Boolean)) pick.sel.add(Number(id)); },
    'sort-sel-none': () => { pick.sel.clear(); },
    'sort-only': (v) => { pick.only = v ? Number(v) : null; },
    'sort-put-sel': async () => { await putParts([...pick.sel]); },
    'sort-undo': async (v) => {
      hideToast();
      const out = await guarded(() => send('POST', `/api/history/${encodeURIComponent(v)}/undo`), t('sort.undone'));
      if (!out) return;
      await hooks.reload?.();
      loadPlan(true);
    },
    'sort-replan': () => openBoxPicker({purpose: 'replan'}),
    'box-full': async (v) => {
      const box = state.boxById.get(Number(v));
      const out = await guarded(() => send('POST', `/api/warsztat/boxes/${box.id}/full`, {full: !box.full}), t('card.saved'));
      if (out) replaceBoxes(out.boxes);
    },
  };

  // A box with compartments, chosen from a part card, a proposal or by hand: which one.
  async function chooseBox(id, sheet) {
    if (!legend.codes) {
      // The legend decides whether the box asks for a compartment (ADR-043).
      legend.codes = await getJson('/api/settings/inventory').then((d) => d.box_codes || []).catch(() => []);
    }
    const box = state.boxById.get(id);
    if (!BOX_ONLY.includes(sheet.purpose) && !isBagBox(box) && cellsOf(box).length) {
      state.sheet = {kind: 'cell-pick', box: id, prev: sheet};
      return;
    }
    await finishPick(id, sheet);
  }

  async function finishPick(id, sheet) {
    if (pickers[sheet.purpose]) {
      await pickers[sheet.purpose](id, sheet);
      return;
    }
    if (sheet.purpose === 'recovery') {
      recoveryBoxChosen(id);
      return;
    }
    if (sheet.purpose === 'thing') {
      await thingBoxChosen(id, sheet);
      return;
    }
    if (sheet.purpose === 'manual') {
      manualBoxChosen(id);
      return;
    }
    if (sheet.purpose === 'sort') {
      state.sortBox = id;
      state.sheet = null;
      return;
    }
    await cardBoxChosen(id, sheet);
  }

  return {
    ...base,
    'box-put': async (v, el) => { await putFound(Number(v), Number(el.dataset.box)); },
    'box-find-open': (v, el, event) => {
      event?.preventDefault(); // an empty compartment is a link to its own page
      found.box = Number(v);
      found.text = '';
      state.sheet = {kind: 'box-find', box: Number(v)};
    },
    'sort-into': (v) => {
      state.sortBox = Number(v);
      rememberBox(state.sortBox);
      location.hash = '#/sort';
    },
    'sort-pick': () => openBoxPicker({purpose: 'sort'}),
    'box-fold': (v) => {
      const id = Number(v);
      const open = document.querySelector(`.bt-fold[data-v="${id}"]`)?.classList.contains('open');
      folded.open.delete(id); folded.shut.delete(id);
      (open ? folded.shut : folded.open).add(id);
    },
    'box-section': (v) => {
      if (shutSections.has(v)) shutSections.delete(v); else shutSections.add(v);
      localStorage.setItem(SECTIONS_KEY, JSON.stringify([...shutSections]));
    },
    'box-sections-all': (v) => {
      const tops = children(null).filter((b) => !b.recovery);
      shutSections.clear();
      if (v === 'shut') for (const sec of sections(tops)) shutSections.add(sec.key);
      localStorage.setItem(SECTIONS_KEY, JSON.stringify([...shutSections]));
    },
    'box-fold-all': () => {
      folded.open.clear();
      for (const b of state.snap.boxes) folded.shut.add(b.id);
    },
    'sort-stop': () => { state.sortBox = null; },
    'sort-put': async (v) => { await putParts([Number(v)]); },
    'sort-put-group': async (v) => {
      const p = state.byId.get(Number(v));
      if (p) await putParts(photoGroup(p).map((x) => x.id));
    },
    'sort-put-all': async () => {
      const ids = state.snap.parts.filter((p) => isLoose(p) && plan.byPart.get(p.id)?.box === state.sortBox).map((p) => p.id);
      await putParts(ids);
    },
    'sort-cell': async (v) => {
      if (state.sheet.from != null) await moveInto(Number(v), state.sheet.parts[0], state.sheet.from);
      else await putInto(Number(v), state.sheet.parts);
    },
    'sort-inbox': () => { inbox.open = !inbox.open; },
    'sort-plan-fold': () => { sortUi.planOpen = !sortUi.planOpen; },
    // A part already in the sort box goes to another compartment of it.
    'sort-move': (v, el) => {
      state.sheet = {kind: 'sort-cell', box: state.sortBox, parts: [Number(v)], from: Number(el.dataset.from)};
    },
    // Back to the loose pile ("put by mistake").
    'sort-takeout': async (v, el) => {
      const out = await guarded(() => send('DELETE', `/api/warsztat/parts/${Number(v)}/box/${Number(el.dataset.from)}`));
      if (!out) return;
      if (out.row) replaceRow(out.row);
      undoToast(t('sort.taken_out'), out);
    },
    'sort-plan-box': (v) => {
      state.sortBox = Number(v);
      rememberBox(state.sortBox);
    },
    'sort-plan-drop': async (v) => {
      const id = Number(v);
      const out = await guarded(() => send('DELETE', `/api/hub/placements/${id}`), t('sort.dropped'));
      if (out) plan.byPart.delete(id);
    },
    'box-new': async (v) => {
      const parent = v === '' ? null : Number(v);
      const next = await guarded(() => getJson(`/api/warsztat/boxes/next${parent == null ? '' : `?parent=${parent}`}`));
      // Made from an Add-queue item: the new box goes straight to that item.
      const iid = state.sheet?.purpose === 'thing' ? state.sheet.iid : undefined;
      if (next) state.sheet = {kind: 'box-name', parent, name: next.name, code: next.code, iid};
    },
    'box-rename': (v, el) => {
      const box = state.boxById.get(Number(v));
      state.sheet = {kind: 'box-name', box: box.id, name: box.name, back: Number(el?.dataset.back) || null};
    },
  };
}

export const uploads = {
  'box-photo': async (file, el) => { await saveBoxPhoto(Number(el.dataset.v), file, Number(el.dataset.back) || null); },
};
