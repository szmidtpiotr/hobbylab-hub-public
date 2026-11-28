/* Shared state, data helpers and small components of HobbyLab Hub.
 *
 * Every screen module imports from here; nothing here imports a screen.
 * `hooks.render` is set by hub.js, so a module can ask for a redraw without
 * knowing the shell.
 */

import {language, number, t} from './i18n.js';

export const SNAP_KEY = 'hub-snapshot';
export const PAGE = 60;

export const hooks = {render: () => {}};

export const state = {
  snap: null,
  status: null,
  offline: false,
  error: '',
  byId: new Map(),
  boxById: new Map(),
  boxByCode: new Map(),
  catById: new Map(),
  hay: new Map(),
  // find parts
  q: '',
  mount: 'all',
  cat: null,
  list: null,
  // newest first unless the person picks another order (owner, 2026-11-23);
  // `sortSet` = picked by hand, so a search is ordered by it too
  sort: 'new',
  sortSet: false,
  shown: PAGE,
  // Find: the section shown (ADR-044) — an id, 'all', or null = the first one
  sec: null,
  // Find: results | cats | boxes, and the package filter ('' = any)
  findTab: 'results',
  pkg: '',
  // part card
  card: null,
  cardError: '',
  photo: 0,
  // the part card's parameters: folded behind a disclosure
  paramsOpen: false,
  // the box parts go into in sort mode (step U2)
  sortBox: null,
  // open sheet: {kind, ...}
  sheet: null,
  busy: false,
};

/* --- text ---------------------------------------------------------------- */

export const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[c]);

// Lower case, no diacritics, and "ł" → "l", which NFD does not split.
export const fold = (text) => String(text || '').toLowerCase().normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '').replace(/ł/g, 'l');

/* --- icons --------------------------------------------------------------- */

const ICONS = {
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l5 5"/>',
  box: '<path d="M3 8l9-4 9 4v9l-9 4-9-4z"/><path d="M3 8l9 4 9-4M12 12v9"/>',
  inbox: '<path d="M3 13l3-8h12l3 8v6H3z"/><path d="M3 13h5l1 2h6l1-2h5"/>',
  recycle: '<path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20 4v4h-4"/>',
  folder: '<path d="M3 6h7l2 2h9v11H3z"/>',
  spark: '<path d="M12 3v6M12 15v6M3 12h6M15 12h6"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3 2"/>',
  camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
  chip: '<rect x="7" y="4" width="10" height="16" rx="1.5"/><path d="M4 8h3M4 12h3M4 16h3M17 8h3M17 12h3M17 16h3"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  more: '<circle cx="5" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="19" cy="12" r="1.2"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  next: '<path d="M9 5l7 7-7 7"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  check: '<path d="M5 12l5 5 9-10"/>',
  tag: '<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.5"/>',
  file: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
  move: '<path d="M5 12h14M15 8l4 4-4 4"/>',
  trash: '<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>',
  sort: '<path d="M4 7h10M4 12h7M4 17h4M17 5v14M14 16l3 3 3-3"/>',
  cart: '<path d="M3 4h2l2.5 11h11L21 7H6.5"/><circle cx="9" cy="19" r="1.4"/><circle cx="17" cy="19" r="1.4"/>',
  theme: '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 0 0 16z" fill="currentColor"/>',
  battery: '<rect x="3" y="7" width="16" height="10" rx="1.5"/><path d="M21 10v4M7 10v4M11 10v4"/>',
  alert: '<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17.2v.1"/>',
  help: '<circle cx="12" cy="12" r="8.5"/><path d="M9.6 9.4a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.6"/><path d="M12 16.6v.1"/>',
  image: '<rect x="3.5" y="5" width="17" height="14" rx="1.5"/><circle cx="9" cy="10" r="1.6"/><path d="M4 17l5-4.5 4 3.5 3-2.5 4 3.5"/>',
};
export const icon = (name) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ''}</svg>`;

/* --- server -------------------------------------------------------------- */

async function failure(response) {
  // The server explains refusals in `detail` (or `error` for intake and
  // proposals); show that, not the status code.
  let body = {};
  try { body = (await response.json()) || {}; } catch { /* not JSON */ }
  const detail = body.detail || body.error;
  const error = new Error(typeof detail === 'string' && detail ? detail : `${response.status} ${response.statusText}`.trim());
  error.status = response.status;
  error.body = body;
  return error;
}

export async function getJson(url) {
  const response = await fetch(url, {cache: 'no-cache'});
  if (!response.ok) throw await failure(response);
  return response.json();
}

export async function send(method, url, body) {
  const options = {method};
  if (body instanceof FormData) options.body = body;
  else if (body instanceof Blob) {
    options.body = body;
    options.headers = {'Content-Type': body.type || 'application/octet-stream'};
  } else if (typeof body === 'string') {
    options.body = body; // raw text (e.g. a photo note), not JSON
    options.headers = {'Content-Type': 'text/plain; charset=utf-8'};
  }
  else if (body !== undefined) {
    options.body = JSON.stringify(body);
    options.headers = {'Content-Type': 'application/json'};
  }
  const response = await fetch(url, options);
  if (!response.ok) throw await failure(response);
  return response.json();
}

/* --- inventory ----------------------------------------------------------- */

function haystack(p) {
  const cat = state.catById.get(p.cat);
  const boxes = p.locs.map((l) => state.boxById.get(l.box)?.code || '').join(' ');
  // A thing mounted inside another is found by that thing's name too.
  const hosts = (p.in || []).map((h) => h.name).join(' ');
  const text = fold([p.name, p.s, cat?.name, boxes, hosts].join(' '));
  return [text, text.replace(/\s+/g, ''), fold(p.name)];
}

export function index(snap) {
  state.snap = snap;
  state.byId = new Map(snap.parts.map((p) => [p.id, p]));
  state.boxById = new Map(snap.boxes.map((b) => [b.id, b]));
  state.boxByCode = new Map(snap.boxes.map((b) => [b.code, b]));
  state.catById = new Map(snap.categories.map((c) => [c.id, c]));
  state.hay = new Map(snap.parts.map((p) => [p.id, haystack(p)]));
}

function saveSnapshot() {
  try { localStorage.setItem(SNAP_KEY, JSON.stringify(state.snap)); } catch { /* full storage */ }
}

function recountBoxes() {
  const counts = new Map();
  for (const p of state.snap.parts) for (const l of p.locs) counts.set(l.box, (counts.get(l.box) || 0) + 1);
  for (const b of state.snap.boxes) b.n = counts.get(b.id) || 0;
}

/** Put a fresh list row in place after an edit, without loading everything. */
export function replaceRow(row) {
  if (!state.snap) return;
  const at = state.snap.parts.findIndex((p) => p.id === row.id);
  if (at >= 0) state.snap.parts[at] = row; else state.snap.parts.push(row);
  state.byId.set(row.id, row);
  state.hay.set(row.id, haystack(row));
  recountBoxes();
  saveSnapshot();
}

export function dropRow(id) {
  if (!state.snap) return;
  state.snap.parts = state.snap.parts.filter((p) => p.id !== id);
  state.byId.delete(id);
  state.hay.delete(id);
  recountBoxes();
  saveSnapshot();
}

export function replaceBoxes(boxes) {
  state.snap.boxes = boxes;
  state.boxById = new Map(boxes.map((b) => [b.id, b]));
  recountBoxes();
  saveSnapshot();
}

/* --- small components ---------------------------------------------------- */

export function qtyChip(q, low, big = false) {
  const size = big ? ' lg' : '';
  if (q.k === 'none') return `<span class="chip q-0${size}">${esc(t('q.none'))}</span>`;
  if (low) {
    const n = q.n != null ? `${q.k === 'approx' ? '~' : '×'}${number(q.n)} · ` : '';
    return `<span class="chip q-low${size}">${esc(n + t('q.low'))}</span>`;
  }
  if (q.k === 'some') return `<span class="chip q-h${size}">${esc(t('q.some'))}</span>`;
  const cls = q.k === 'approx' ? 'q-a' : 'q-x';
  return `<span class="chip ${cls}${size}">${esc(number(q.n))}</span>`;
}

/** Hover text of a box code: the box's full name ("M27 STEROWNIKI / TRANSOPTORY › 03"),
 * or the generic explanation of box codes when the code is not in the snapshot. */
export function boxTip(code) {
  const box = state.boxByCode?.get(code);
  return box?.path || box?.name || t('tip.box', {code});
}

export function boxChip(code) {
  return code
    ? `<span class="chip bx" data-tip="${esc(boxTip(code))}">${esc(code)}</span>`
    : `<span class="chip bx loose" data-tip="${esc(t('tip.loose'))}">${esc(t('box.loose'))}</span>`;
}

export function thumb(url, cls = '') {
  return url
    ? `<span class="th ${cls}"><img src="${esc(url)}" alt="" loading="lazy" decoding="async" width="56" height="56"></span>`
    : `<span class="th none ${cls}"></span>`;
}

/** Something to put in a box: stock that is not used up (exact 0 = all taken). */
export const onHand = (p) => p.q.k !== 'none' && !(p.q.k === 'exact' && Number(p.q.n) === 0);

/* --- sections and things inside things (ADR-044) --------------------------- */

export const sections = () => state.snap?.sections || [];
/** The section a part belongs to (a snapshot from before sections: the first). */
export const sectionOf = (p) => state.snap?.sections?.find((s) => s.id === p.sec) || sections()[0] || null;
/** The section Find shows: null = everything. */
export function shownSection() {
  if (state.sec === 'all' || !sections().length) return null;
  return sections().find((s) => s.id === state.sec) || sections()[0];
}
/** Lies somewhere: in a box or mounted inside another thing. */
export const placed = (p) => p.locs.length > 0 || (p.in || []).length > 0;
/** Has stock but no place at all — what sort mode puts away. */
export const isLoose = (p) => onHand(p) && !placed(p);

/** "in: CineLog 35" — where mounted pieces sit; a link to that thing. */
export function hostChip(h) {
  return `<a class="chip bx host" href="#/part/${h.host}" data-tip="${esc(t('tip.inside', {name: h.name}))}">${esc(t('chip.inside', {name: h.name}))}</a>`;
}

/** A part as a list row. `action` turns the row into a button (sort mode). */

export function partRow(p, action = null) {
  const boxes = p.locs.map((l) => state.boxById.get(l.box)?.code).filter(Boolean);
  const hosts = (p.in || []).slice(0, 2).map(hostChip).join('');
  const where = p.q.k === 'none' ? '' : (boxes.length ? boxes.slice(0, 2).map(boxChip).join('') + hosts : hosts || boxChip(''));
  const holds = p.holds ? `<span class="chip holds" data-tip="${esc(t('tip.holds'))}">${esc(t('chip.holds', {n: p.holds}))}</span>` : '';
  const labels = (p.lbl || []).slice(0, 2).map((l) => `<span class="chip pt" data-tip="${esc(t('tip.bag', {code: l}))}">${esc(l)}</span>`).join('');
  const body = `${thumb(p.thumb)}
    <span class="grow">
      ${action ? `<span class="nm" style="display:block">${esc(p.name)}</span>`
    : `<a class="nm" style="display:inline-block;max-width:100%;vertical-align:top" href="#/part/${p.id}" data-act="peek-full">${esc(p.name)}</a>`}
      <span class="meta"><span class="chip no" data-tip="${esc(t('tip.part_no', {n: p.id}))}">#${p.id}</span>${labels}${where}${holds}${p.chk ? `<span class="chip ck">${esc(t('chip.check'))}</span>` : ''}</span>
    </span>`;
  if (action) {
    return `<button class="prow" data-act="${action.act}" data-v="${p.id}">${body}
      <span class="btn pri">${icon('move')}${esc(action.label)}</span></button>`;
  }
  // A tap on the row opens the part pop-up; a tap on the name opens the full
  // card. The row itself is only a pointer target (no role: it holds a link);
  // from the keyboard the quantity on the right is the pop-up's button.
  const qty = qtyChip(p.q, p.low);
  const said = qty.replace(/<[^>]*>/g, '').replace(/&(amp|lt|gt|quot|#39);/g, (m, c) => ({amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'"})[c]).trim();
  return `<div class="prow" data-act="part-peek" data-v="${p.id}">${body}<button class="prow-q" data-act="part-peek" data-v="${p.id}" aria-label="${esc(t('a11y.row_peek', {name: p.name, qty: said}))}">${qty}</button></div>`;
}

export function rating(r) {
  const stars = Math.max(0, Math.min(3, Number(r?.stars) || 0));
  const marks = [1, 2, 3].map((i) => `<i class="${i <= stars ? '' : 'o'}"></i>`).join('');
  return `<span class="rate${r?.stale ? ' stale' : ''}">${marks}</span>`;
}

export function byName(a, b) {
  return a.name.localeCompare(b.name, language());
}

/* --- feedback ------------------------------------------------------------ */

const motionQuery = window.matchMedia?.('(prefers-reduced-motion: reduce)');
/** True when the person asked the system for less motion. */
export const reducedMotion = () => Boolean(motionQuery?.matches);
/** `behavior` for scrollIntoView / scrollTo: smooth unless motion is reduced. */
export const smooth = () => (reducedMotion() ? 'auto' : 'smooth');


/** The button (or row) the person just pressed; hub.js sets it around an action. */
export const pressed = {el: null};

let toastTimer = 0;
let toastLeave = 0;
let toastWait = 0;

function toastEl() { return document.getElementById('toast'); }

function armToastTimer(el) {
  clearTimeout(toastTimer);
  if (toastWait) toastTimer = setTimeout(hideToast, toastWait);
}

/** A short message at the bottom; `error` makes it stay until dismissed.
 * `action` ({label, act, v}) adds a button that runs that data-act; a toast
 * with an action (e.g. Undo) stays longer. The icon says success or error by
 * shape, not only by colour. */
export function toast(message, error = false, action = null) {
  const el = toastEl();
  const button = action
    ? `<button class="btn act" data-act="${esc(action.act)}" data-v="${esc(action.v ?? '')}">${esc(action.label)}</button>` : '';
  el.innerHTML = `<span class="tic">${icon(error ? 'alert' : 'check')}</span><span class="grow">${esc(message)}</span>${button}<button class="btn quiet" data-act="toast-close" aria-label="${esc(t('a11y.dismiss'))}">${icon('close')}</button>`;
  el.classList.toggle('err', error);
  clearTimeout(toastLeave);
  el.classList.remove('out', 'in');
  el.hidden = false;
  void el.offsetWidth; // restart the entrance for a toast that replaces another
  el.classList.add('in');
  // action.stay: the button is the next step (e.g. put the printed bag in K01) — wait for it.
  toastWait = error || action?.stay ? 0 : (action ? 10000 : 3500);
  if (!el.dataset.wired) {
    // The pointer over the toast (reading it, reaching for Undo) holds it.
    el.dataset.wired = '1';
    el.addEventListener('pointerenter', () => clearTimeout(toastTimer));
    el.addEventListener('pointerleave', () => armToastTimer(el));
    el.addEventListener('focusin', () => clearTimeout(toastTimer));
  }
  armToastTimer(el);
}

export function hideToast() {
  const el = toastEl();
  clearTimeout(toastTimer);
  if (!el || el.hidden || el.classList.contains('out')) return;
  if (reducedMotion()) { el.hidden = true; return; }
  el.classList.remove('in');
  el.classList.add('out');
  toastLeave = setTimeout(() => { el.hidden = true; el.classList.remove('out'); }, 140);
}

/** A toast for a write the history can take back: "Undo" runs `undo-batch`. */
export function undoToast(message, out) {
  const batch = out?.batch;
  toast(message, false, batch ? {label: t('hist.undo'), act: 'undo-batch', v: batch} : null);
}

/** A removal the history cannot take back asks for a second tap: the first
 * turns the button into "Tap again to remove" for 4 s. Returns true on the
 * confirming tap. The action returns `false` after an arming tap, so the
 * screen is not redrawn and the armed button stays. */
export function confirmTap(el) {
  if (!el) return true;
  if (Number(el.dataset.armed || 0) > Date.now()) return true;
  const before = el.innerHTML;
  const wasIcon = el.classList.contains('icon');
  el.dataset.armed = String(Date.now() + 4000);
  el.classList.add('armed');
  el.classList.remove('icon');
  el.innerHTML = `${icon('trash')}<span>${esc(t('common.tap_again'))}</span>`;
  setTimeout(() => {
    if (!el.isConnected || !el.classList.contains('armed')) return;
    el.classList.remove('armed');
    if (wasIcon) el.classList.add('icon');
    el.innerHTML = before;
    delete el.dataset.armed;
  }, 4000);
  return false;
}

/** A placeholder while data loads: a few shimmering bars in the shape of
 * text (`lines` = 1 for a small inline wait). Screen readers hear "Loading…". */
export function loading(lines = 3) {
  const bars = Array.from({length: lines}, (_, i) => `<i style="width:${[92, 76, 58, 84][i % 4]}%"></i>`).join('');
  return `<div class="skel${lines === 1 ? ' one' : ''}" role="status" aria-label="${esc(t('state.loading'))}">${bars}</div>`;
}

/** Run a write; on failure show the server's reason and keep the screen as it was. */
export async function guarded(work, done = '') {
  if (state.busy) return null;
  // No connection: say so instead of a raw network error, and ask the hub
  // again (the next tap works as soon as it answers).
  if (state.offline) {
    toast(t('state.offline_write'), true);
    hooks.refreshStatus?.();
    return null;
  }
  state.busy = true;
  document.body.classList.add('busy');
  // The button that was pressed shows a spinner on itself (hub.js sets it).
  const button = pressed.el?.isConnected ? pressed.el : null;
  button?.classList.add('is-busy');
  button?.setAttribute('aria-busy', 'true');
  try {
    const result = await work();
    if (done) toast(done);
    return result;
  } catch (error) {
    toast(error.message, true);
    return null;
  } finally {
    state.busy = false;
    document.body.classList.remove('busy');
    button?.classList.remove('is-busy');
    button?.removeAttribute('aria-busy');
  }
}
