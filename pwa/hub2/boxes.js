/* Boxes: the tree, one box, the box picker and sort mode (step U2).
 *
 * Sort mode is for the "no box" pile: choose a box once, then every tap on a
 * part puts it there and the part leaves the list.
 */

import {
  backLink, bigThumb, byName, confirmTap, esc, fold, isLoose, onHand, placed, getJson, guarded, hideToast, hooks, icon, partLink, partRow, peekBtn, replaceBoxes, replaceRow, secHead, seenBox, selectAll, send, smooth, state, tickBox, toast, undoToast, loading,
} from './core.js';
import {animateNext, flashAfterRender, onPhone} from './fx.js';
import {number, t} from './i18n.js';
import {MENUS, menuTrigger} from './menu.js';
import {openChooser} from './choose.js';
import {openWizard} from './boxwizard.js';
import {isMarked, menuItems as pboxMenu, tagText, unpackView, unpacking} from './pbox.js';

const RECENT_KEY = 'hub-recent-boxes';
const PHOTO_KEY = 'hub-box-photo'; // '1' = show the box photo under the grid
const MAX_DEPTH = 3; // carton → tray → compartment

/* --- highlight from a link (the chat's "where is it") -----------------------
 * `#/box/<id>?hl=<compartment id>&part=<part id>`: the compartment gets a
 * ring that pulses for a moment and then stays calm, the part's row flashes,
 * and both are scrolled into view. Each address plays it once: a redraw of
 * the same screen keeps the calm ring but never replays the pulse. */
const hl = {key: '', cell: null, part: null, pulseAt: 0, flashed: false, scrolled: false};
const PULSE_MS = 1200;

function readHighlight(boxId) {
  const q = new URLSearchParams(location.hash.split('?')[1] || '');
  const cell = Number(q.get('hl')) || null;
  const part = Number(q.get('part')) || null;
  const key = cell || part ? `${boxId}|${cell || ''}|${part || ''}` : '';
  if (key !== hl.key) Object.assign(hl, {key, cell, part, pulseAt: 0, flashed: false, scrolled: false});
}

// Another address (or another screen) forgets the highlight; the same link
// opened again from the chat plays it again.
window.addEventListener('hashchange', () => {
  if (!hl.key) return;
  const q = new URLSearchParams(location.hash.split('?')[1] || '');
  const same = /^#\/box\/\d+/.test(location.hash) && `${location.hash.match(/^#\/box\/(\d+)/)[1]}|${Number(q.get('hl')) || ''}|${Number(q.get('part')) || ''}` === hl.key;
  if (!same) hl.key = '';
});
hooks.replayHighlight = () => {
  if (!hl.key) return;
  Object.assign(hl, {pulseAt: 0, flashed: false, scrolled: false});
  hooks.render();
};

/** Bring the highlighted compartment (and, if it still fits, the part row) into view, once. */
function revealHighlight() {
  if (!hl.key || hl.scrolled) return;
  setTimeout(() => {
    const cell = document.querySelector('#view .bcell.hl');
    const row = hl.part ? document.querySelector(`#view .dragrow[data-part="${hl.part}"]`) : null;
    if (!cell && !row) return;
    hl.scrolled = true;
    const behavior = smooth();
    if (cell) cell.scrollIntoView({block: 'center', behavior: 'auto'});
    if (row) {
      const r = row.getBoundingClientRect();
      const topBar = document.getElementById('top')?.offsetHeight || 0;
      if (r.bottom > window.innerHeight - 8 || r.top < topBar) {
        const c = cell?.getBoundingClientRect();
        const delta = r.bottom > window.innerHeight - 8 ? r.bottom - window.innerHeight + 24 : r.top - topBar - 12;
        // Scroll to the row only when the compartment stays in view.
        if (!c || (c.top - delta >= topBar && c.bottom - delta <= window.innerHeight)) window.scrollBy({top: delta, behavior});
      }
    }
  }, 0);
}

export function recentBoxes() {
  try { return JSON.parse(localStorage.getItem(RECENT_KEY) || '[]'); } catch { return []; }
}

export function rememberBox(id) {
  const list = [id, ...recentBoxes().filter((b) => b !== id)].slice(0, 5);
  localStorage.setItem(RECENT_KEY, JSON.stringify(list));
}

/** A compartment made by the box creator: its box has a layout (ADR-037). */
export const isCell = (box) => Boolean(box.parent != null && state.boxById.get(box.parent)?.layout);
const children = (id) => state.snap.boxes.filter((b) => b.parent === id).sort((a, b) => a.code.localeCompare(b.code, undefined, {numeric: true}));
const depth = (box) => box.code.split('/').length;

/* --- counts ------------------------------------------------------------- */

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

/* --- the picture of a box (stage 6, P6.3; docs/wyglad-hub2.md 5.2) --------------
 * One order for the tile: the box photo, a mosaic of the photos of what lies
 * inside, the compartments in small, then the box icon on a calm tone — never
 * an empty dashed square. A photo that does not load falls back down this order
 * (see the `error` listener below). */

/** Box id → up to four photos of parts lying in that box or below it. */
function boxThumbs() {
  const map = new Map();
  for (const p of state.snap.parts) {
    if (!p.thumb) continue;
    const seen = new Set();
    for (const l of p.locs) {
      for (let b = state.boxById.get(l.box); b; b = state.boxById.get(b.parent)) {
        if (seen.has(b.id)) break;
        seen.add(b.id);
        if (!map.has(b.id)) map.set(b.id, []);
        const list = map.get(b.id);
        if (list.length < 4 && !list.includes(p.thumb)) list.push(p.thumb);
      }
    }
  }
  return map;
}

/** How full a box is: `{taken, all, kids}` for a box with compartments or trays, else null. */
function boxFill(box, counts) {
  if (box.recovery || box.layout) {
    const [taken, all] = slotsTaken(box);
    const total = box.layout ? Math.max(all, box.layout.cells.length) : all;
    return total ? {taken, all: total, kids: false} : null;
  }
  const kids = children(box.id);
  if (!kids.length) return null;
  return {taken: kids.filter((k) => (counts.get(k.id) || 0) > 0).length, all: kids.length, kids: true};
}

const fillLabel = (fill) => (fill ? t(fill.kids ? 'boxes.fill_kids' : 'boxes.fill', {taken: number(fill.taken), all: number(fill.all)}) : '');

/** The thin fill bar; the numbers live in its aria-label (and the tile's tooltip). */
function fillBar(fill) {
  if (!fill) return '';
  const pct = Math.round((100 * fill.taken) / Math.max(fill.all, 1));
  return `<span class="bfill" role="img" aria-label="${esc(fillLabel(fill))}"><i style="width:${pct}%"></i></span>`;
}

/** The compartments in small (not clickable): taken ones filled. '' = no compartments. */
function boxMap(box) {
  let cols;
  let rows;
  let cells;
  if (box.layout) {
    const byName = new Map(children(box.id).map((c) => [c.name, c]));
    cols = box.layout.cols;
    rows = Math.max(...box.layout.cells.map((c) => c.r + c.h));
    cells = box.layout.cells.map((cell) => {
      const c = byName.get(String(cell.n).padStart(2, '0'));
      return {r: cell.r + 1, c: cell.c + 1, h: cell.h, w: cell.w, on: Boolean(c && (c.n > 0 || waitingIn(c).length))};
    });
  } else if (box.recovery && slotsTaken(box)[1]) {
    const total = slotsTaken(box)[1];
    const byName = new Map(children(box.id).map((c) => [c.name, c]));
    cols = Math.min(total, total > 16 ? 6 : 4);
    rows = Math.ceil(total / cols);
    cells = Array.from({length: total}, (_, i) => {
      const c = byName.get(`P${box.code.split('/')[1]}-${String(i + 1).padStart(2, '0')}`);
      return {r: Math.floor(i / cols) + 1, c: (i % cols) + 1, h: 1, w: 1, on: Boolean(c && (c.n > 0 || waitingIn(c).length))};
    });
  } else return '';
  return `<span class="bmap" style="--cols:${cols};--rows:${rows}" aria-hidden="true">${cells.map((c) => `<i class="${c.on ? 'on' : ''}" style="grid-row:${c.r} / span ${c.h};grid-column:${c.c} / span ${c.w}"></i>`).join('')}</span>`;
}

/** The picture of a box (480 px photo, else a mosaic, the compartments, the icon).
 * `photo: false` skips the box photo — the fallback when that photo did not load. */
function boxPicture(box, thumbs, {photo = true} = {}) {
  if (photo && box.photo) return `<img src="${esc(bigThumb(box.photo, 480))}" alt="" loading="lazy" decoding="async" draggable="false">`;
  const pics = thumbs.get(box.id) || [];
  if (pics.length) return `<span class="bmosaic m${pics.length}">${pics.map((u) => `<img src="${esc(bigThumb(u, 160))}" alt="" loading="lazy" decoding="async" draggable="false">`).join('')}</span>`;
  return boxMap(box) || `<span class="bicon">${icon('box')}</span>`;
}

// A picture that fails to load must not leave an empty tile. Images are built as HTML
// strings, so one capture-phase listener (`error` does not bubble) does it for all tiles.
document.addEventListener('error', (event) => {
  const img = event.target;
  if (!(img instanceof HTMLImageElement) || !state.snap) return;
  const holder = img.closest('.btile-img[data-box]');
  if (!holder) return;
  const mosaic = img.parentElement.classList.contains('bmosaic') ? img.parentElement : null;
  if (mosaic) {
    img.remove();
    const left = mosaic.querySelectorAll('img').length;
    if (left) { mosaic.className = `bmosaic m${left}`; return; }
    const box = state.boxById.get(Number(holder.dataset.box));
    if (box) mosaic.outerHTML = boxMap(box) || `<span class="bicon">${icon('box')}</span>`;
    return;
  }
  if (img.parentElement !== holder) return;
  const box = state.boxById.get(Number(holder.dataset.box));
  if (box) img.outerHTML = boxPicture(box, boxThumbs(), {photo: false});
}, true);

/** What follows the code in a name: "M01 Arduino" under the code M01 reads "Arduino". */
function boxNameLine(box) {
  if (box.recovery || box.name === box.code) return '';
  const name = box.name.toLowerCase().startsWith(box.code.toLowerCase()) ? box.name.slice(box.code.length).replace(/^[\s\-–:·]+/, '') : box.name;
  return name;
}

/** A box as a tile: picture with the fill bar, code, one line of name, and — when
 * boxes lie nested inside it (trays; they have no tile of their own) — how many.
 * `counts`/`thumbs`/`nested` can be passed when drawing many tiles; `counts` and
 * `thumbs` are computed when left out. */
function boxTile(box, {counts = subtreeCounts(), thumbs = boxThumbs(), nested = null} = {}) {
  const fill = boxFill(box, counts);
  const code = box.recovery ? box.name : box.code;
  const tip = [box.path || box.name, fillLabel(fill)].filter(Boolean).join(' · ');
  return `<a class="btile" href="#/box/${box.id}" title="${esc(tip)}">
      <span class="btile-img" data-box="${box.id}">${boxPicture(box, thumbs)}${fillBar(fill)}</span>
      <span class="btile-info"><span class="btile-code">${esc(code)}${box.full ? `<small>${esc(t('boxes.full'))}</small>` : ''}${isMarked(box) ? `<small class="pbtag" title="${esc(tagText(box))}">${esc(box.project ? box.project.name : t('pbox.tag_short'))}</small>` : ''}</span>
        <span class="btile-name">${esc(boxNameLine(box))}</span>${nestedNote(nested, box)}</span></a>`;
}

/** Own boxes (not recovery, not compartments) that lie inside another box, counted
 * per top box: the shelf has no tile for them, so their top box's tile says so. */
function nestedUnderTop() {
  const map = new Map();
  for (const b of ownBoxes()) {
    let top = b;
    while (top.parent != null && state.boxById.get(top.parent)) top = state.boxById.get(top.parent);
    if (top !== b) map.set(top.id, (map.get(top.id) || 0) + 1);
  }
  return map;
}

const nestedNote = (nested, box) => (nested?.get(box.id) ? `<span class="btile-sub">${esc(t('boxes.subboxes', {n: nested.get(box.id)}))}</span>` : '');

/** The "no box" pile as a tile: the count is the picture. */
function looseTile() {
  const loose = state.snap.parts.filter(isLoose).length;
  return `<a class="btile loose" href="#/sort" title="${esc(t('boxes.sort_mode'))}">
      <span class="btile-img"><span class="bicon"><b class="btile-num">${esc(number(loose))}</b>${icon('sort')}</span></span>
      <span class="btile-info"><span class="btile-code">${esc(t('boxes.loose_hint'))}</span>
        <span class="btile-name">${esc(t('boxes.to_put', {n: number(loose)}))}</span></span></a>`;
}

/** The recovery boxes (P1, P2…) under the "Recovery" root. */
const recoveryBoxes = () => children(null).filter((b) => b.recovery).flatMap((r) => children(r.id));


/* --- sections: top boxes grouped by the letter of their code ------------- */
// "M07" → M, "SD01" → SD; a name without a code letter goes to "Other".
// The section title is the letter's meaning from Settings → Inventory.
const SECTIONS_KEY = 'hub-box-sections-shut';
const OTHER = '·';
const shutSections = new Set((() => { try { return JSON.parse(localStorage.getItem(SECTIONS_KEY) || '[]'); } catch { return []; } })());

function codeGroup(box) {
  return /^([A-Za-z]+)\d/.exec(box.code)?.[1]?.toUpperCase() || OTHER;
}

function boxGroups(boxes) {
  loadLegend();
  const by = new Map();
  for (const b of boxes) {
    const k = codeGroup(b);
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
  return secHead({id: `bsec-${sec.key}`, act: 'box-section', v: sec.key, open, cls: 'bsec-head', tip: sec.title,
    title: `${sec.code ? `<b class="bsec-code">${esc(sec.code)}</b>` : ''}<span class="bsec-title">${esc(sec.title)}</span>`,
    status: `<span class="ct">${esc(count)}</span>`});
}

/** Is any letter group open? It decides what the one fold control does: fold
 * them all, or open them again. */
function anythingOpen() {
  const tops = children(null).filter((b) => !b.recovery);
  return boxGroups(tops).some((sec) => !shutSections.has(sec.key));
}

function foldAllButton() {
  const open = anythingOpen();
  const text = esc(t(open ? 'boxes.fold_all' : 'boxes.unfold_all'));
  return `<button type="button" class="btn icon" data-act="box-fold-all" data-v="${open ? 'shut' : 'open'}" aria-label="${text}" data-tip="${text}">${icon(open ? 'minus' : 'plus')}</button>`;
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
  const marked = hl.key && hl.cell === c.id;
  if (marked && !hl.pulseAt) hl.pulseAt = Date.now();
  const mark = marked ? ` hl${Date.now() - hl.pulseAt < PULSE_MS ? ' pulse' : ''}` : '';
  return `<a class="bcell${c.id === box.id ? ' on' : ''}${mark}${n || wait ? '' : ' free'}${wait ? ' wait' : ''}${pic ? ' pic' : ''}" href="#/box/${c.id}" data-drop="${c.id}"${find} title="${esc(title)}"${style ? ` style="${style}"` : ''}>
    ${pic ? `<img class="bcell-th" src="${esc(pic)}" alt="" loading="lazy" draggable="false">` : ''}
    <b>${esc(shortCode(c))}</b>${n || wait ? `<span class="sm">${esc(number(n + wait))}</span>` : ''}</a>`;
}

/** The box whose compartments the page of `box` draws as a grid (itself, or its parent). */
function gridHost(box) {
  return children(box.id).length || box.layout || (box.recovery && recoverySlots(box)) ? box : state.boxById.get(box.parent);
}

/** Does the page of `box` draw a grid of compartments (then its photo is behind a chip)? */
function hasGrid(box) {
  const host = gridHost(box);
  if (!host) return false;
  return Boolean(host.layout || (host.recovery && recoverySlots(host)) || children(host.id).length);
}

/** The selected box's compartments as a grid; a compartment shows its siblings. */
function boxSlotGrid(box, counts) {
  const kids = children(box.id);
  const host = gridHost(box);
  if (!host) return '';
  const cells = children(host.id);
  const layout = host.layout;
  const slots = host.recovery ? recoverySlots(host) : 0;
  let html;
  let cols;
  if (layout) {
    // The box creator's grid (ADR-037): merged compartments span cells.
    cols = layout.cols;
    const cellByName = new Map(cells.map((c) => [c.name, c]));
    html = layout.cells.map((cell) => {
      const area = `grid-row:${cell.r + 1} / span ${cell.h};grid-column:${cell.c + 1} / span ${cell.w};aspect-ratio:auto`;
      const c = cellByName.get(String(cell.n).padStart(2, '0'));
      return c ? cellHtml(c, box, counts, area) : `<span class="bcell free" style="${area}"><b>${String(cell.n).padStart(2, '0')}</b></span>`;
    }).join('');
  } else if (slots) {
    // A recovery box: every slot from the settings, made or not.
    const prefix = `P${host.code.split('/')[1]}-`;
    const cellByName = new Map(cells.map((c) => [c.name, c]));
    const total = Math.max(slots, cells.length);
    cols = Math.min(total, total > 16 ? 6 : 4);
    html = Array.from({length: total}, (_, i) => {
      const name = `${prefix}${String(i + 1).padStart(2, '0')}`;
      const c = cellByName.get(name);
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
      ${photo ? `<button class="chip bgrid-cap" data-act="box-photo-toggle" aria-pressed="${shown ? 'true' : 'false'}">${icon('image')}${esc(t('boxes.photo_toggle'))}</button>` : ''}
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

/** "⋯ More: box" (A.2.3 of docs/przyciski-hub2.md): the rare actions of one box,
 * then (below the line) the two that used to stand in the page header. The
 * photo item is drawn only where the photo is not the big picture of the page. */
MENUS['box-more'] = (v) => {
  const box = state.boxById.get(Number(v));
  const title = t('menu.more_box');
  if (!box) return {title, items: []};
  const plain = !box.recovery && !isCell(box);
  const photo = t(box.photo ? 'boxes.photo_new' : 'boxes.photo_add');
  return {title, items: [
    {act: 'box-photo-src', v: box.id, label: `${photo}…`, icon: 'camera', hidden: !hasGrid(box)},
    {act: 'label-open-box', v: box.id, label: t('menu.label'), icon: 'tag'},
    {act: 'box-wizard', v: box.id, label: t('wiz.open'), icon: 'sort', hidden: !plain},
    {act: 'box-parent', v: box.id, label: t('boxf.move_box'), icon: 'move', hidden: !plain},
    {act: 'box-full', v: box.id, label: t('boxes.full_toggle'), checked: Boolean(box.full), hidden: !plain || Boolean(box.project_box)},
    ...pboxMenu(box).map((it) => ({...it, hidden: it.hidden || !plain})),
    {sep: true, act: 'box-wizard', v: '', label: t('boxes.new_top'), icon: 'plus'},
    {href: '#/sort', label: t('boxes.sort_mode'), icon: 'sort'},
  ]};
};

function detailPane(box, counts) {
  const crumbs = ancestors(box.id);
  const crumb = crumbs.map((b) => (b === box ? `<span>${esc(b.name)}</span>` : `<a href="#/box/${b.id}">${esc(b.name)}</a>`)).join(' › ');
  const kids = children(box.id);
  const bags = isBagBox(box);
  // A collecting container lists its bags by the # on the label, smallest first.
  const parts = bags ? inSubtree(box.id).sort((a, b) => a.id - b.id) : inSubtree(box.id);
  const waiting = box.recovery ? [box, ...state.snap.boxes.filter((b) => b.recovery && b.id !== box.id && ancestors(b.id).includes(box))]
    .flatMap((b) => waitingIn(b).map((w) => ({...w, at: b}))) : [];
  if (hl.key && hl.part && !hl.flashed && parts.some((p) => p.id === hl.part)) {
    hl.flashed = true;
    flashAfterRender(`p${hl.part}`);
  }
  const childLabel = depth(box) === 1 ? 'boxes.add_tray' : 'boxes.add_compartment';
  const grid = boxSlotGrid(box, counts);
  const photo = !grid
    ? `<button type="button" class="bphoto" data-act="box-photo-src" data-v="${box.id}" title="${esc(t(box.photo ? 'boxes.photo_new' : 'boxes.photo_add'))}" aria-label="${esc(t(box.photo ? 'boxes.photo_new' : 'boxes.photo_add'))}">${box.photo ? `<img src="${esc(box.photo.replace(/w=\d+/, 'w=1024'))}" alt="">` : `<span class="nophoto">${icon('camera')}</span>`}</button>`
    : '';
  return `<section class="col bdetail" style="gap:16px">
      <nav class="crumb">${backLink(crumbs.length > 1 ? `#/box/${crumbs[crumbs.length - 2].id}` : '#/boxes')}<a href="#/boxes">${esc(t('nav.boxes'))}</a> › ${crumb}</nav>
      <div class="bhead">
        ${grid || photo}
        <div class="col binfo" style="gap:12px">
          <div class="row wrap"><span class="chip bx lg">${esc(box.code)}</span>${bags ? `<span class="chip">${esc(t('boxes.bags'))}</span>` : ''}${box.full ? `<span class="chip">${esc(t('boxes.full'))}</span>` : ''}${isMarked(box) ? `<span class="chip pbtag" data-k="pbox-tag">${box.project ? `<a href="#/project/${box.project.id}">${esc(tagText(box))}</a>` : esc(tagText(box))}</span>` : ''}
            <button type="button" class="btn icon" data-act="box-rename" data-v="${box.id}" aria-label="${esc(t('boxes.rename'))}" data-tip="${esc(t('boxes.rename'))}">${icon('edit')}</button></div>
          ${box.name !== box.code ? `<h2 class="h2">${esc(box.name)}</h2>` : ''}
          <p class="mut">${esc(t('boxes.summary', {n: parts.length + waiting.length}))}${kids.length ? ` · ${esc(t(box.layout || box.recovery ? 'boxes.compartments' : 'boxes.subboxes', {n: kids.length}))}` : ''}</p>
          ${box.full ? `<p class="sm mut">${esc(t('boxes.full_note'))}</p>` : ''}
          ${boxSectionRow(box)}
          <div class="row wrap boxacts">
            ${box.recovery ? '' : `<button class="btn pri" data-act="box-find-open" data-v="${box.id}">${icon('search')}${esc(t('boxes.find_btn'))}</button>
              <button class="btn" data-act="sort-into" data-v="${box.id}">${esc(t('boxes.fill_from_loose'))}</button>`}
            ${isMarked(box) ? `<button class="btn" data-act="pbox-unpack" data-v="${box.id}">${icon('sort')}${esc(t('pbox.unpack'))}</button>` : ''}
            ${depth(box) < MAX_DEPTH && !box.recovery && !box.layout && !isCell(box) ? (depth(box) === 1
              ? `<button class="btn" data-act="box-wizard" data-v="" data-parent="${box.id}">${icon('plus')}${esc(t(childLabel))}</button>`
              : `<button class="btn" data-act="box-wizard" data-v="" data-parent="${box.id}">${icon('plus')}${esc(t(childLabel))}</button>`) : ''}
            ${menuTrigger('box-more', box.id, {tip: t('menu.more_box')})}
          </div>
        </div>
      </div>
      <span class="lbl">${esc(t(bags ? 'boxes.bags_inside' : 'boxes.inside'))}</span>
      ${bags ? `<p class="sm mut">${esc(t('boxes.bags_hint'))}</p>` : ''}
      ${grid && parts.length ? `<p class="sm mut drag-hint">${esc(t('boxes.drag_hint'))}</p>` : ''}
      ${parts.length || waiting.length ? `<div class="list col partlist" style="gap:8px">${waiting.map(slotWaitingRow).join('')}${parts.map((p) => dragRow(p, box)).join('')}</div>`
        : `<div class="empty">${esc(t('boxes.empty'))}</div>`}
    </section>`;
}

/* --- put a part from the inventory into this box (Piotr, 2026-11-22) ------- */

/** Put the part into the box. A part lying in one other place is moved from
 there (the usual case: it was catalogued without its compartment); a loose
 one is just put in; one lying in several places gets this as another place.
 The toast takes it back. */
async function putFound(partId, boxId) {
  const p = state.snap.parts.find((x) => x.id === partId);
  const body = {box: boxId};
  if (p?.locs.length === 1) body.from = p.locs[0].box;
  const card = await guarded(() => send('POST', `/api/warsztat/parts/${partId}/box`, body));
  if (!card) return null;
  // the part arrives in this box's list: it fades in and the rows below make room
  if (!onPhone()) animateNext('move', {leave: true});
  flashAfterRender(`p${partId}`);
  if (card.row) replaceRow(card.row);
  const code = state.boxById.get(boxId)?.code || '';
  const was = body.from ? state.boxById.get(body.from)?.code : '';
  undoToast(was ? t('boxes.find_moved', {code, from: was}) : t('boxes.moved', {code}), card);
  return card;
}

/** "Put a part here": the shared part finder (stage 4, P4.3); a part that
 * already lies in this box is a disabled row. */
function openFind(boxId) {
  const box = state.boxById.get(boxId);
  if (!box) return;
  openChooser('part', {
    title: t('boxes.find_title', {code: box.code}),
    actionLabel: t('boxes.find_put', {code: box.code}),
    rowState: (p) => (p.locs.some((l) => l.box === boxId) ? {disabled: true, note: t('boxes.find_here')} : null),
    foot: `<a class="linkish" href="#/box/${boxId}">${esc(t('boxes.find_open', {code: box.code}))}</a>`,
    onPick: async ({part}) => (await putFound(part.id, boxId)) || null,
  });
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
  // the row slides to its place in the list (by compartment); the map's cells stay where they are
  if (!onPhone()) animateNext('move', {leave: true});
  flashAfterRender(`p${part}`);
  replaceRow(card.row);
  undoToast(t('boxes.moved', {code: state.boxById.get(to)?.code || ''}), card);
  hooks.render();
});

/** A piece in the slot that still waits for approval on the Add screen. */
function slotWaitingRow(w) {
  return `<a class="prow waiting" href="#/add/item/${w.item_id}">
      ${w.photo_url ? `<img class="th" src="${esc(w.photo_url)}&w=160" alt="" loading="lazy">` : '<span class="th none"></span>'}
      <span class="col grow" style="gap:4px"><b>${esc(w.name || '')}</b>
        <span class="row wrap"><span class="chip bx">${esc(w.slot)}</span><span class="chip wait">${esc(t('boxes.waiting'))}</span></span></span></a>`;
}

const emptyShelf = () => `<div class="empty col" style="gap:12px;align-items:center">
        <b>${esc(t('boxes.none'))}</b><span>${esc(t('boxes.none_hint'))}</span>
        <button class="btn pri" data-act="box-wizard" data-v="">${icon('plus')}${esc(t('boxes.new_top'))}</button></div>`;

/** The shelf ("Półka"): letter sections as headers, a grid of tiles under each,
 * then the recovery boxes and the "no box" tile. A section's count is every box
 * of it, the trays inside included, so the counts add up to the page title. */
function shelfPane(counts) {
  const tops = children(null).filter((b) => !b.recovery);
  const nested = nestedUnderTop();
  const opts = {counts, thumbs: boxThumbs(), nested};
  const recBoxes = recoveryBoxes();
  return `<section class="col shelf" style="gap:20px">
      ${tops.length ? boxGroups(tops).map((sec) => {
        const open = !shutSections.has(sec.key);
        return `<div class="bsec" data-fx="grp-bsec-${esc(sec.key)}">${sectionHead(sec, open, number(sec.boxes.reduce((n, b) => n + 1 + (nested.get(b.id) || 0), 0)))}
          ${open ? `<div class="btiles" id="sec-bsec-${esc(sec.key)}">${sec.boxes.map((b) => boxTile(b, opts)).join('')}</div>` : ''}</div>`;
      }).join('') : emptyShelf()}
      ${recBoxes.length ? `<div class="bsec" data-fx="grp-recovery"><span class="lbl bsec-lbl">${esc(t('nav.recovery'))}</span>
        <div class="btiles">${recBoxes.map((b) => boxTile(b, opts)).join('')}</div></div>` : ''}
      <div class="btiles" data-fx="grp-loose">${looseTile()}</div>
    </section>`;
}

/** Boxes as the Boxes screen counts them: no recovery boxes, no compartments.
 * The navigation badge uses the same count, so the two agree. */
export function ownBoxes() {
  return state.snap ? state.snap.boxes.filter((b) => !b.recovery && !isCell(b)) : [];
}

/* --- screens ------------------------------------------------------------- */

/** Boxes: the shelf of tiles, or one chosen box over the whole width. */
export function boxesView(selected = null) {
  if (!state.snap) return `${loading()}`;
  const box = selected != null ? state.boxById.get(selected) : null;
  if (selected != null && !box) return `<div class="empty">${esc(t('boxes.missing'))}</div>`;
  if (box) readHighlight(box.id); else hl.key = '';
  const counts = subtreeCounts();
  if (state.snap.boxes.some((b) => b.recovery)) loadPending();
  const own = ownBoxes();
  const inBoxes = state.snap.parts.filter((p) => p.locs.some((l) => !state.boxById.get(l.box)?.recovery)).length;
  // The shelf has no list at the side: the tiles, or one box over the whole width.
  // "Add box" (quiet) and sort mode (the one primary) stand in the head; on a box
  // page both live in that box's "⋯" menu, so the page keeps one primary of its own.
  const empty = !children(null).some((b) => !b.recovery);
  const headActs = box ? '' : `<div class="row wrap">
        ${empty ? '' : foldAllButton()}
        ${empty ? '' : `<button class="btn" data-act="box-wizard" data-v="">${icon('plus')}${esc(t('boxes.new_top'))}</button>`}
        ${empty ? `<a class="btn" href="#/sort">${icon('sort')}${esc(t('boxes.sort_mode'))}</a>` : `<span class="actbar"><a class="btn pri" href="#/sort">${icon('sort')}${esc(t('boxes.sort_mode'))}</a></span>`}</div>`;
  const body = box ? detailPane(box, counts) : shelfPane(counts);
  return `<div class="row wrap" style="justify-content:space-between;gap:16px">
      <div class="col" style="gap:6px"><span class="lbl">${esc(t('nav.boxes'))}</span>
        <h1 class="h1">${esc(t('boxes.title', {n: own.length}))} · ${esc(t('boxes.parts_inside', {n: inBoxes}))}</h1></div>
      ${headActs}</div>
    <div class="bxwrap${box ? ' picked' : ''} solo">
      ${body}
    </div>`;
}

export function boxView(id) {
  seenBox(id);
  const html = boxesView(id);
  revealHighlight();
  return html;
}

/* --- sort mode with the assistant's plan (ADR-038) -------------------------- */

// part id → {box, why}; read when sort mode is on screen, at most every 15 s.
const plan = {byPart: new Map(), at: 0, loading: false, minNew: 5};

/** One question to the assistant (API): which box for this part. Saved as its plan. */
export async function suggestBox(partId) {
  return guarded(() => send('POST', `/api/hub/parts/${partId}/suggest-box`));
}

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
  const cellByName = new Map(children(box.id).map((c) => [c.name, c]));
  return box.layout.cells.map((cell) => ({cell, c: cellByName.get(String(cell.n).padStart(2, '0'))}));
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
      <button class="btn" data-act="sort-put" data-v="${p.id}">${esc(t('sort.put', {code: box.code}))}</button>
      ${group.length > 1 ? `<button class="btn" data-act="sort-put-group" data-v="${p.id}">${esc(t('sort.put_group', {n: group.length}))}</button>` : ''}
      ${proposal && target === box ? `<button class="btn icon" data-act="sort-plan-drop" data-v="${p.id}" data-arm="tap" aria-label="${esc(t('sort.not_here'))}" data-tip="${esc(t('sort.not_here'))}">${icon('close')}</button>` : ''}
    </div>` : '';
  const why = proposal?.why && target === box ? `<p class="sm mut">${esc(proposal.why)}</p>` : '';
  // One line: tick, part, buttons on the right (Piotr, 2026-11-19: "compress the rows").
  return `<div class="card sortrow col${pick.sel.has(p.id) ? ' on' : ''}" data-fx="sort-${p.id}">
      <div class="row sortline">
        ${tickBox('sort-sel', p.id, pick.sel.has(p.id))}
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
  const head = secHead({id: 'inbox', act: 'sort-inbox', v: '', open: inbox.open, cls: 'inbox-head', attrs: 'data-k="inbox"',
    title: esc(t('sort.in_box', {code: box.code, n: rows.length}))});
  if (!inbox.open) return `<div class="card col inbox" data-fx="grp-inbox">${head}</div>`;
  const list = rows.map(({p, at}) => `<div class="row sortline inbox-row" data-fx="ib-${p.id}" data-act="part-peek" data-v="${p.id}">
      <span class="chip bx">${esc(state.boxById.get(at)?.code || '')}</span>
      <span class="grow clamp1" style="min-width:0">${partLink(p.id, p.name)} ${peekBtn(p.id, p.name)}${(p.lbl || []).length ? ` <span class="mut sm">${esc(p.lbl.join(', '))}</span>` : ''}</span>
      <div class="row wrap sortbtns">
        ${cells ? `<button class="btn" data-act="sort-move" data-v="${p.id}" data-from="${at}">${esc(t('sort.move_cell'))}</button>` : ''}
        <button class="btn" data-act="sort-takeout" data-v="${p.id}" data-from="${at}">${esc(t('sort.take_out'))}</button>
      </div></div>`).join('');
  return `<div class="card col inbox" data-fx="grp-inbox">${head}${rows.length ? list : `<p class="sm mut">${esc(t('sort.in_box_empty'))}</p>`}</div>`;
}

export function sortView() {
  if (!state.snap) return `${loading()}`;
  // Opened from a project box ("Unpack the box"): the same screen, fed with that box's contents.
  if (unpacking()) return unpackView();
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
      ${worth.length ? `<div class="row wrap">${worth.map(([name, ps]) => `<button class="chip-btn" data-act="sort-new-box" data-v="${esc(name)}">${icon('plus')}${esc(name)} · ${esc(number(ps.length))}</button>`).join('')}</div>` : ''}
      ${small.length ? `<p class="sm mut">${esc(t('sort.new_small', {min: plan.minNew, list: small.map(([name, ps]) => `${name} (${ps.length})`).join(', ')}))}</p>` : ''}
    </div>` : '';
  const planBoxes = [...perBox.keys()].map((id) => state.boxById.get(id))
    .sort((a, b) => a.code.localeCompare(b.code, undefined, {numeric: true}));
  const planGrid = planBoxes.length ? `<div class="col" style="gap:10px">
      <span class="lbl">${esc(t('sort.plan_title'))}</span>
      <div class="row wrap">${planBoxes.map((b) => `<button class="chip fchip${box?.id === b.id ? ' on' : ''}" aria-pressed="${box?.id === b.id}" data-act="sort-plan-box" data-v="${b.id}" title="${esc(b.path)}">${icon('box')}${esc(b.code)} · ${esc(number(perBox.get(b.id).length))}</button>`).join('')}</div></div>` : '';
  // The plan (often ~60 boxes) is one folded line until asked for (UI audit 2026-11-19).
  const planChips = planBoxes.length || perNew.size ? `<div class="card col planfold" data-fx="grp-sortplan" style="gap:12px">
      ${secHead({id: 'sortplan', act: 'sort-plan-fold', v: '', open: sortUi.planOpen,
    title: `${esc(t('sort.plan_line', {n: planBoxes.length}))}${worth.length ? ` · ${esc(t('sort.plan_new_n', {n: worth.length}))}` : ''}`})}
      ${sortUi.planOpen ? `${planGrid}${newChips}` : ''}</div>` : '';

  const bar = box
    ? `<div class="sortbar"><span class="lbl">${esc(t('sort.putting_into'))}</span>
        <button class="sortbox grow" data-act="box-quick" data-v="${box.id}" title="${esc(t('quick.open_hint'))}"><span class="chip bx lg">${esc(box.code)}</span><span class="mut">${esc(box.path)}</span>${icon('edit')}</button>
        <span class="actbar"><button class="btn" data-act="sort-pick">${esc(t('sort.change'))}</button>
        <button class="btn" data-act="sort-stop">${esc(t('sort.finish'))}</button></span></div>`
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
      ${selectAll({ids: visible, selected: [...pick.sel], actAll: 'sort-sel-all', actNone: 'sort-sel-none'})}
      ${n ? `${box ? `<button class="btn pri" data-act="sort-put-sel">${esc(t('sort.put_sel', {code: box.code}))}</button>` : ''}
        <button class="btn" data-act="sort-replan">${esc(t('sort.replan'))}</button>`
      : `<span class="grow sm mut">${esc(t('sort.select_hint'))}</span>`}
      <span class="grow"></span>
      ${onlyBox ? `<button class="chip bx" data-act="sort-only" data-v="">${esc(t('sort.only_off', {code: onlyBox.code}))} ✕</button>` : ''}</div>`;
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
  // The rows put away fade out where they were and the rest of the pile slides
  // up (docs/ruch-hub2.md); "In <box>" lights up. Nothing waits for it.
  if (!onPhone()) animateNext('move', {leave: true});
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

/** A part left or entered this list (a move done from a pop-up or the card while a box page or sort
 * mode is behind): the row leaves or arrives and the rest makes room. Nothing on other screens. */
export function moveMotion() {
  if (/^#\/(box|sort)\b/.test(location.hash) && !onPhone()) animateNext('move', {leave: true});
}

/** Move one part from compartment `from` to `target` (the card's "Move"). */
async function moveInto(target, partId, from) {
  const out = await guarded(() => send('POST', `/api/warsztat/parts/${partId}/box`, {box: target, from}));
  if (!out) return;
  undoToast(t('sort.moved', {code: state.boxById.get(target)?.code || ''}), out);
  if (!onPhone()) animateNext('move'); // "In this box": the row goes to its place among the others
  if (out.row) replaceRow(out.row);
  state.sheet = null;
}

/* What the box code letters mean (Settings → Inventory), shown as a legend. */
const legend = {codes: null, loading: false};

let legendLoad = null;

function loadLegend() {
  if (legend.codes || legend.loading) return legendLoad;
  legend.loading = true;
  legendLoad = getJson('/api/settings/inventory').then((d) => { legend.codes = d.box_codes || []; hooks.render(); })
    .catch(() => { legend.codes = []; }).finally(() => { legend.loading = false; });
  return legendLoad;
}

/** The legend read (it decides which boxes are bag containers, ADR-043). */
export async function ensureLegend() {
  if (legend.codes) return;
  await loadLegend();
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
      ${box.recovery ? '' : `<button class="btn" data-act="cell-layout" data-v="${box.id}">${esc(t('wiz.open'))}</button>`}
      <button class="btn" data-act="${act}" data-v="${box.id}">${esc(t('sort.cell_none'))}</button></div>`;
}

/* --- the place window lives in choose-place.js (stage 4, P4.5) --------------- */

/** Box `boxId` goes into `parent` (null = top level). Returns the answer
 * (with the history batch for "Undo"), or null. */
export async function setParent(boxId, parent) {
  const out = await guarded(() => send('POST', `/api/warsztat/boxes/${boxId}/parent`, {parent}));
  if (!out) return null;
  replaceBoxes(out.boxes);
  return out;
}

/** The box and everything inside it: they cannot be its new parent. */
export function boxAndBelow(id) {
  return [id, ...state.snap.boxes.filter((b) => ancestors(b.id).some((a) => a.id === id)).map((b) => b.id)];
}

/** "Move this box into…" (box page menu; the bag of an Add item): the shared place window. */
export function openBoxParent(id, extra = {}) {
  const box = state.boxById.get(id);
  openChooser('place', {
    title: t('pick.title_parent'), note: box ? `${box.code} · ${box.name}` : '', none: 'top', wholeBox: true,
    skip: boxAndBelow(id), current: box?.parent != null ? {box: box.parent} : null,
    onPick: async ({box: to, cell}) => setParent(id, cell ?? to),
    done: () => t('card.saved'),
    ...extra,
  });
}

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

// "Change the plan" for ticked parts: the person names another box (a hint, no Undo:
// the earlier proposals — a box, a new box's name or none — cannot be put back by one call).
async function replanTo(boxId) {
  const ids = [...pick.sel];
  const where = state.boxById.get(boxId);
  const out = await guarded(() => send('POST', '/api/hub/placements', {parts: ids, box: boxId}),
    t('sort.replanned', {n: ids.length, code: where?.code || ''}));
  if (!out) return null;
  for (const id of ids) plan.byPart.set(id, {part: id, box: boxId, new: '', why: t('sort.replan_why')});
  pick.sel.clear();
  return out;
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
      <select class="inp" data-nodirty data-box-section="${box.id}" aria-label="${esc(t('boxes.section'))}">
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
      <div class="row wrap end"><button class="btn quiet" data-act="sheet-close">${esc(t('bag.ask_skip'))}</button>
        <button class="btn pri" data-act="label-open" data-v="${sheet.part}">${esc(t('label.button'))}</button></div>`,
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
          <button class="pick" data-act="label-open-box" data-v="${box.id}" data-from="box-quick">${icon('tag')}<span class="col grow"><b>${esc(t('label.button'))}</b><span class="sm mut">${esc(t('quick.label_sub'))}</span></span></button>
        </div>
      </div>
      <p class="sm"><button type="button" class="linkish" data-act="box-quick-page" data-v="${box.id}">${esc(t('quick.open_page'))}</button></p>`;
  },
  // Renaming a box. A new box is always made by the creator (stage 4, P4.6).
  'box-name': (sheet) => (sheet.box == null ? '' : `<h2 class="h2">${esc(t('boxes.rename'))}</h2>
      <p class="sm mut">${esc(t('boxes.rename_hint'))}</p>
      <form class="col form" data-form="box-name">
        <label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="name" value="${esc(sheet.name || '')}" required maxlength="80"></label>
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div>
      </form>`),
};

export const forms = {
  'box-name': async (data, sheet) => {
    const name = String(data.get('name') || '').trim();
    if (sheet.box == null) return;
    const out = await guarded(() => send('POST', `/api/warsztat/boxes/${sheet.box}/name`, {name}), t('card.saved'));
    if (!out) return;
    replaceBoxes(out.boxes);
    if (sheet.back) { state.sheet = {kind: 'box-quick', box: sheet.back}; return; }
    state.sheet = null;
  },
};

/* --- actions ------------------------------------------------------------- */

// Returns the server's answer, or null when it failed; the shared photo window closes or returns.
async function saveBoxPhoto(boxId, file) {
  const form = new FormData();
  form.append('photo', file);
  const out = await guarded(() => send('POST', `/api/warsztat/boxes/${boxId}/photo`, form), t('card.saved'));
  if (!out) return null;
  replaceBoxes(out.boxes);
  hooks.render();
  return out;
}

export function makeActions() {
  const base = {
    'box-photo-toggle': () => { localStorage.setItem(PHOTO_KEY, localStorage.getItem(PHOTO_KEY) === '1' ? '0' : '1'); },
    // The shared photo window (bench camera, bench photos, this device's camera, a file — stage 4, P4.1);
    // opened from the quick sheet it returns there by itself (the `back` of the chooser).
    'box-photo-src': (v) => {
      const id = Number(v);
      openChooser('photo', {title: t('boxes.photo_src'), onPick: async ({files}) => (await saveBoxPhoto(id, files[0])) || null});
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
    'sort-new-box': (v) => { openWizard({name: v}); },
    'box-parent': (v) => { openBoxParent(Number(v)); },
    'sort-sel': (v) => { const id = Number(v); if (pick.sel.has(id)) pick.sel.delete(id); else pick.sel.add(id); },
    'sort-sel-all': (v) => { for (const id of String(v).split(',').filter(Boolean)) pick.sel.add(Number(id)); },
    'sort-sel-none': () => { pick.sel.clear(); },
    'sort-only': (v) => { pick.only = v ? Number(v) : null; },
    'sort-put-sel': async () => { await putParts([...pick.sel]); },
    'sort-undo': async (v) => {
      hideToast();
      const out = await guarded(() => send('POST', `/api/history/${encodeURIComponent(v)}/undo`), t('sort.undone'));
      if (!out) return;
      await hooks.reload?.('move'); // the rows the undo brings back fade in, the others make room
      loadPlan(true);
    },
    // A hint for the ticked parts (no Undo: see replanTo).
    'sort-replan': () => {
      openChooser('place', {mode: 'hint', title: t('pick.title_replan'), wholeBox: true, onPick: async ({box, cell}) => replanTo(cell ?? box)});
    },
    'box-full': async (v) => {
      const box = state.boxById.get(Number(v));
      const out = await guarded(() => send('POST', `/api/warsztat/boxes/${box.id}/full`, {full: !box.full}), t('card.saved'));
      if (out) replaceBoxes(out.boxes);
    },
  };

  function setSections(v) {
    const tops = children(null).filter((b) => !b.recovery);
    shutSections.clear();
    if (v === 'shut') for (const sec of boxGroups(tops)) shutSections.add(sec.key);
    localStorage.setItem(SECTIONS_KEY, JSON.stringify([...shutSections]));
  }

  return {
    ...base,
    'box-find-open': (v, el, event) => {
      event?.preventDefault(); // an empty compartment is a link to its own page
      openFind(Number(v));
    },
    'sort-into': (v) => {
      state.sortBox = Number(v);
      rememberBox(state.sortBox);
      location.hash = '#/sort';
    },
    // The box sort mode fills: a field of the screen (nothing is saved). One tap picks
    // a box, also one with compartments: the compartment is chosen per part (`sort-cell`).
    'sort-pick': () => {
      openChooser('place', {
        mode: 'field', title: t('pick.title_sort'), cells: false,
        current: state.sortBox != null ? {box: state.sortBox} : null,
        onPick: ({box, cell}) => { state.sortBox = cell ?? box; return true; },
      });
    },
    'box-section': (v) => {
      // the group opens or closes; the groups below slide, the tiles of an opened one fade in
      animateNext('fold', {key: `grp-bsec-${v}`});
      if (shutSections.has(v)) shutSections.delete(v); else shutSections.add(v);
      localStorage.setItem(SECTIONS_KEY, JSON.stringify([...shutSections]));
    },
    'box-sections-all': (v) => { animateNext('move'); setSections(v); },
    // One control for "fold everything" / "open everything" (data-v = what it does now).
    // (many groups at once: the sections slide to their places, no single group to unfold)
    'box-fold-all': (v) => { animateNext('move'); setSections(v === 'open' ? 'open' : 'shut'); },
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
    'sort-inbox': () => { animateNext('fold', {key: 'grp-inbox'}); inbox.open = !inbox.open; },
    'sort-plan-fold': () => { animateNext('fold', {key: 'grp-sortplan'}); sortUi.planOpen = !sortUi.planOpen; },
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
    'sort-plan-drop': async (v, el) => {
      if (!confirmTap(el)) return false;
      const id = Number(v);
      const out = await guarded(() => send('DELETE', `/api/hub/placements/${id}`), t('sort.dropped'));
      if (out) plan.byPart.delete(id);
    },
    'box-rename': (v, el) => {
      const box = state.boxById.get(Number(v));
      state.sheet = {kind: 'box-name', box: box.id, name: box.name, back: Number(el?.dataset.back) || null};
    },
  };
}

// (the box photo goes through the shared photo window: see 'box-photo-src')
export const uploads = {};
