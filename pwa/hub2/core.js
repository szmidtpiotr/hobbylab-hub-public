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

/** Where this tab is in the hub's own history: 0 = the first page of the hub
 * opened in this tab, 1 after one step forward... hub.js keeps the number in
 * `history.state.i` of every entry (it is the only writer); a "Back" button can
 * go back with `history.back()` when this is above 0 and use a fallback link
 * otherwise. Code that calls `history.replaceState` passes `history.state` on. */
export const navIndex = () => Number(history.state?.i) || 0;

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
  // the open "⋯" menu: {name, v, anchor: {act, v, i}, focus} (menu.js), or null
  menu: null,
  // part card
  card: null,
  // the card was reached from Find (or from another card that was): a working
  // list or filtered list may be behind it (P1.1). Set on every address change.
  fromFind: false,
  cardError: '',
  photo: 0,
  // the part card's parameters: folded behind a disclosure
  paramsOpen: false,
  // the part card's "Arrange sections" mode (handles and arrows on the section headers)
  cardArrange: false,
  // the project page's "Arrange blocks" mode (drag handles and "Full width" on the blocks)
  pbArrange: false,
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

/** A readable date. `style`: 'datetime' (default), 'date' or 'time'. `utc`: a
 * timestamp with no zone ("2026-11-24 10:00:00", the server's SQL times) is UTC
 * and shown in the person's zone; without it such a value is local time. A
 * value that does not parse is returned as it came ('' for nothing). */
export function when(value, {style = 'datetime', utc = false} = {}) {
  if (!value) return '';
  let text = value;
  if (utc) text = text.includes('T') ? text : `${text.replace(' ', 'T')}Z`;
  else if (typeof text === 'string' && /^\d{4}-\d\d-\d\d \d/.test(text)) text = text.replace(' ', 'T'); // Safari wants the T
  const date = new Date(text);
  if (Number.isNaN(date.getTime())) return value;
  if (style === 'time') return date.toLocaleTimeString(language(), {hour: '2-digit', minute: '2-digit'});
  return date.toLocaleString(language(), style === 'date' ? {dateStyle: 'medium'} : {dateStyle: 'medium', timeStyle: 'short'});
}

/** The date falls on today (local time); an empty or unreadable value is not today. */
export function isToday(iso) {
  const date = new Date(iso || '');
  return !Number.isNaN(date.getTime()) && date.toDateString() === new Date().toDateString();
}

/* --- icons --------------------------------------------------------------- */

const BACK_PATH = '<path d="M15 5l-7 7 7 7"/>';
const ICONS = {
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l5 5"/>',
  home: '<path d="M4 11l8-7 8 7"/><path d="M6 9.5V20h12V9.5"/><path d="M10 20v-5h4v5"/>',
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
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  back: BACK_PATH,
  fold: BACK_PATH,
  undo: '<path d="M8 5L4 9l4 4"/><path d="M4 9h9a6 6 0 0 1 0 12h-4"/>',
  star: '<path d="M12 4l2.4 5 5.4.7-4 3.8 1 5.4-4.8-2.6-4.8 2.6 1-5.4-4-3.8 5.4-.7z"/>',
  bolt: '<path d="M13 3L5 13h6l-1 8 8-10h-6z"/>',
  up: '<path d="M5 15l7-7 7 7"/>',
  'arrow-up': '<path d="M12 19V5M6 11l6-6 6 6"/>',
  'arrow-down': '<path d="M12 5v14M6 13l6 6 6-6"/>',
  down: '<path d="M5 9l7 7 7-7"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="1.5"/><path d="M15 9V5.5A1.5 1.5 0 0 0 13.5 4h-8A1.5 1.5 0 0 0 4 5.5v8A1.5 1.5 0 0 0 5.5 15H9"/>',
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
  chat: '<path d="M4 5h16v11H10l-5 4v-4H4z"/><path d="M8 9.5h8M8 12.5h5"/>',
  send: '<path d="M21 4L3 11l7 3 3 7z"/><path d="M10 14l11-10"/>',
  stop: '<rect x="6.5" y="6.5" width="11" height="11" rx="1.5"/>',
};
/** The one header of a foldable section (part card, stage 3B): a single button
 * that folds it — arrow, title, an optional status — and nothing else, unless
 * `tools` (the arrange-mode controls) is given. `title` and `status` are HTML;
 * `cls` goes on the row, `tip` is the button's title, `attrs` more attributes of the button. */
export function secHead({id, act, v, title, open, status = '', tools = '', cls = '', tip = '', attrs = ''}) {
  return `<div class="row sechead${cls ? ` ${cls}` : ''}"><button type="button" class="sectog" data-act="${act}" data-v="${esc(v)}" aria-expanded="${open ? 'true' : 'false'}" aria-controls="sec-${esc(id)}"${tip ? ` title="${esc(tip)}"` : ''}${attrs ? ` ${attrs}` : ''}>
    <span class="tw" aria-hidden="true">${icon('next')}</span><span class="lbl">${title}</span>${status}</button>${tools}</div>`;
}

export const icon = (name) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ''}</svg>`;

/** The one "previous step" control of sheets and step flows: same look, same
 * label ("Back"). Inside a sheet hub.js lifts it into the sheet frame's top-left
 * slot; on a full screen it stays where the template put it (first of the step
 * buttons). `act` keeps the step's own handler; `v` is its `data-v`. */
export const backBtn = (act, v = null) => `<button type="button" class="btn quiet back" data-act="${act}"${v == null ? '' : ` data-v="${esc(v)}"`}>${icon('back')}${esc(t('common.back'))}</button>`;

/** The "Back" link of a full screen: returns to the page the person came from
 * when the hub has an earlier page in this tab (the `back` action), otherwise
 * the link itself goes to its fixed parent (`href`). */
export const backLink = (href, act = 'back') => `<a class="back" href="${esc(href)}" data-act="${act}">${icon('back')}${esc(t('common.back_page'))}</a>`;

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

export function boxChip(code, more = 0, tip = '') {
  return code
    ? `<span class="chip bx" data-tip="${esc(tip || boxTip(code))}">${esc(code)}${more > 0 ? `<span class="more">+${more}</span>` : ''}</span>`
    : `<span class="chip bx loose" data-tip="${esc(t('tip.loose'))}">${esc(t('box.loose'))}</span>`;
}

/** The same photo at another size: an address with `w=…` (the hub's own photo
 * endpoints) asks for `w` pixels; any other address (a full file) stays. */
export function bigThumb(url, w = 480) {
  return url && /[?&]w=\d+/.test(url) ? url.replace(/([?&])w=\d+/, `$1w=${w}`) : url;
}

/** The value of a CSS variable on the page (for a canvas, which cannot read var()). */
export function cssVar(name, fallback = '') {
  return getComputedStyle(document.body).getPropertyValue(name).trim() || fallback;
}

/* --- theme ------------------------------------------------------------------
 * `hub-theme` (shared with the old frontend): dark | light | system; empty =
 * system (stage 6, P6.5). The browser bar follows the page colour. */
const systemLight = window.matchMedia?.('(prefers-color-scheme: light)');
export const THEME_COLOR = {dark: '#262420', light: '#E9E5DD'};

/** The theme choice saved in this browser ('system' when none). */
export function themeChoice() {
  try { return localStorage.getItem('hub-theme') || 'system'; } catch { return 'system'; }
}

/** Show a theme choice: 'system' follows the device. */
export function applyTheme(choice = themeChoice()) {
  const theme = choice === 'system' ? (systemLight?.matches ? 'light' : 'dark') : choice;
  document.body.classList.toggle('light', theme === 'light');
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = THEME_COLOR[theme] || THEME_COLOR.dark;
  syncThemeToggle();
}

/** The quick toggle names the theme it switches TO (not just "light / dark"). */
export function themeToggleText() {
  return t(document.body.classList.contains('light') ? 'theme.to_dark' : 'theme.to_light');
}
function syncThemeToggle() {
  for (const el of document.querySelectorAll('[data-act="theme"]')) {
    const text = themeToggleText();
    el.setAttribute('aria-label', text);
    el.dataset.tip = text;
  }
}
systemLight?.addEventListener?.('change', () => { if (themeChoice() === 'system') applyTheme('system'); });

/* --- stale look-variant choices (stage 6B) -----------------------------------
 * Stage 6 tried two looks of the list, Boxes and Start; one was kept. A browser
 * may still hold the old choice or an address with the old parameters: take both
 * away once on start, so nothing refers to a switch that no longer exists. */
const STALE_LOOK_KEYS = ['hub2-var-list', 'hub2-var-boxes', 'hub2-var-start'];
const STALE_LOOK_PARAMS = ['var-list', 'var-boxes', 'var-start'];

export function dropStaleLookKeys() {
  try { for (const key of STALE_LOOK_KEYS) localStorage.removeItem(key); } catch { /* storage off */ }
  try {
    const params = new URLSearchParams(location.search);
    const had = STALE_LOOK_PARAMS.filter((name) => params.has(name));
    if (!had.length) return;
    for (const name of had) params.delete(name);
    const query = params.toString();
    history.replaceState(history.state, '', `${location.pathname}${query ? `?${query}` : ''}${location.hash}`);
  } catch { /* the address stays as it is */ }
}

/* --- recently opened parts and boxes (for the start screen, stage 6) -------- */
const SEEN_PARTS_KEY = 'hub2-seen-parts';
const SEEN_BOXES_KEY = 'hub2-seen-boxes';

function readIds(key) {
  try { const list = JSON.parse(localStorage.getItem(key) || '[]'); return Array.isArray(list) ? list.filter(Number.isInteger) : []; } catch { return []; }
}
function remember(key, id, max) {
  const n = Number(id);
  if (!Number.isInteger(n)) return;
  try { localStorage.setItem(key, JSON.stringify([n, ...readIds(key).filter((x) => x !== n)].slice(0, max))); } catch { /* storage off */ }
}
/** A part card or pop-up was opened. */
export const seenPart = (id) => remember(SEEN_PARTS_KEY, id, 12);
/** A box page was opened. */
export const seenBox = (id) => remember(SEEN_BOXES_KEY, id, 8);
/** Recently opened box ids, newest first. */
export const seenBoxes = () => readIds(SEEN_BOXES_KEY);

export function thumb(url, cls = '') {
  return url
    ? `<span class="th ${cls}"><img src="${esc(url)}" alt="" loading="lazy" decoding="async" width="56" height="56"></span>`
    : `<span class="th none ${cls}"></span>`;
}

/** The select-box of a list row (sort mode, recovery, queue): `act` runs with `id` on a tap. */
export const tickBox = (act, id, on) => `<label class="tick"><input type="checkbox" data-act="${act}" data-v="${id}"${on ? ' checked' : ''} aria-label="${esc(t('sort.select'))}"></label>`;

/** The shared "select all" tick box of a bulk bar (sort mode now; Add and
 * Recovery next). One control instead of "Select visible" + "Deselect":
 *
 *   selectAll({ids, selected, actAll, actNone, allKey?, someKey?})
 *     ids      the ids a tap would tick (what the list shows)
 *     selected the ticked ids (array, Set or a number when only the count is known)
 *     actAll   data-act that ticks `ids` (runs with data-v = ids joined by ",")
 *     actNone  data-act that clears the ticks
 *     allKey / someKey  i18n keys of the label when nothing is ticked / something is
 *
 * States: nothing ticked = empty box, "Select visible (n)"; some = indeterminate
 * ("Selected: n"); every shown id ticked = checked. A tap on an empty box ticks
 * all, a tap on a checked or indeterminate one clears (the actions stay the
 * ones the old two buttons ran). hub.js calls syncIndeterminate() after each
 * redraw, because `indeterminate` is a property and not an attribute. */
export function selectAll({ids, selected, actAll, actNone, allKey = 'common.select_visible', someKey = 'common.selected_n'}) {
  const ticked = typeof selected === 'number' ? selected : new Set(selected).size;
  const shown = ids.length;
  const every = typeof selected === 'number' ? shown > 0 && ticked >= shown : shown > 0 && ids.every((id) => new Set(selected).has(id));
  const mode = ticked === 0 ? 'none' : every ? 'all' : 'some';
  const none = mode === 'none';
  const label = none ? t(allKey, {n: shown}) : t(someKey, {n: ticked});
  return `<label class="selall"><input type="checkbox" data-act="${none ? actAll : actNone}" data-v="${none ? esc(ids.join(',')) : ''}"`
    + ` data-selall="${mode}"${mode === 'all' ? ' checked' : ''}${shown || !none ? '' : ' disabled'}><span>${esc(label)}</span></label>`;
}

/** Make the "some ticked" boxes of selectAll() indeterminate (a property, not an attribute). */
export function syncIndeterminate(root = document) {
  for (const input of root.querySelectorAll('input[data-selall]')) input.indeterminate = input.dataset.selall === 'some';
}

/** A labelled text field of a form: `area` = a textarea of `rows` lines; any other
 * `type` is the input's type attribute; a falsy `type` leaves the attribute out. */
export function field(name, label, value, type = 'text', rows = 3) {
  const input = type === 'area'
    ? `<textarea class="inp" name="${name}" rows="${rows}">${esc(value)}</textarea>`
    : `<input class="inp" name="${name}"${type ? ` type="${type}"` : ''} value="${esc(value)}">`;
  return `<label class="fld"><span>${esc(label)}</span>${input}</label>`;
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
export function hostChip(h, more = 0, tip = '') {
  return `<a class="chip bx host" href="#/part/${h.host}" data-act="peek-full" data-tip="${esc(tip || t('tip.inside', {name: h.name}))}">${esc(t('chip.inside', {name: h.name}))}${more > 0 ? `<span class="more">+${more}</span>` : ''}</a>`;
}

/** The name of a part as a link to its full card (a tap on a name opens the
 * card; a tap on the rest of a row opens the pop-up — P3.4). `peek-full` keeps
 * the pop-up from the row from staying open and makes the nearest `data-act`
 * the link's own, not the row's. */
export function partLink(id, name, cls = 'nm') {
  return `<a class="${cls}" href="#/part/${id}" data-act="peek-full">${esc(name)}</a>`;
}

/** The small `#id` chip as a real button that opens the part pop-up: where a row
 * has a name link and no quantity button, this is what the keyboard reaches. */
export function peekBtn(id, name) {
  return `<button type="button" class="chip no pq" data-act="part-peek" data-v="${id}" aria-label="${esc(t('a11y.part_peek', {name}))}">#${id}</button>`;
}

/** A part as a chip (assembly step, project line): the chip opens the pop-up,
 * its name opens the full card. `p` = {id, name}; `extraHtml` follows the #id. */
export function partChipLink(p, extraHtml = '') {
  return `<span class="pchip" data-act="part-peek" data-v="${p.id}">${partLink(p.id, p.name)}${peekBtn(p.id, p.name)}${extraHtml}</span>`;
}

/** A part as a list row (stage 6, P6.2): the photo, the name (a link to the card)
 * with a grey line under it, and exactly two badges — where it lies and how many. */
export function partRow(p) {
  const boxes = p.locs.map((l) => state.boxById.get(l.box)?.code).filter(Boolean);
  const hosts = p.in || [];
  let where = '';
  if (p.q.k !== 'none') {
    // One place badge: the first box ("D15 +1" with all of them in the tip); a
    // piece that only sits inside another thing says "in: …"; nothing = loose.
    const extra = boxes.length ? boxes.length - 1 + hosts.length : Math.max(0, hosts.length - 1);
    const tip = extra ? [...boxes.map(boxTip), ...hosts.map((h) => t('chip.inside', {name: h.name}))].join(' · ') : '';
    where = boxes.length ? boxChip(boxes[0], extra, tip) : hosts.length ? hostChip(hosts[0], extra, tip) : boxChip('');
  }
  const bag = (p.lbl || [])[0];
  const note = hooks.rowNote?.(p) || '';
  const sub = [
    bag ? `<span data-tip="${esc(t('tip.bag', {code: bag}))}">${esc(bag)}${p.lbl.length > 1 ? ` +${p.lbl.length - 1}` : ''}</span>` : '',
    `<span data-tip="${esc(t('tip.part_no', {n: p.id}))}">#${p.id}</span>`,
    p.holds ? `<span data-tip="${esc(t('tip.holds'))}">${esc(t('row.holds', {n: p.holds}))}</span>` : '',
    // a part in a project box: "now … · target …" (pbox.js registers the hook)
    note ? `<span class="pbnote" data-tip="${esc(note)}">${esc(note)}</span>` : '',
  ].filter(Boolean).join(' · ');
  const check = p.chk ? `<i class="ckdot" role="img" aria-label="${esc(t('chip.check'))}" data-tip="${esc(t('chip.check'))}"></i>` : '';
  const photo = p.thumb
    ? `<span class="th"><img src="${esc(bigThumb(p.thumb, 160))}" alt="" loading="lazy" decoding="async" width="64" height="64"></span>`
    : `<span class="th none">${icon('chip')}</span>`;
  // A tap on the row opens the part pop-up; a tap on the name opens the full
  // card. The row itself is only a pointer target (no role: it holds a link);
  // from the keyboard the quantity on the right is the pop-up's button.
  const qty = qtyChip(p.q, p.low);
  const said = qty.replace(/<[^>]*>/g, '').replace(/&(amp|lt|gt|quot|#39);/g, (m, c) => ({amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'"})[c]).trim();
  return `<div class="prow" data-act="part-peek" data-v="${p.id}">${photo}
    <span class="grow prow-main"><a class="nm" href="#/part/${p.id}" data-act="peek-full">${check}${esc(p.name)}</a><span class="prow-sub">${sub}</span></span>
    <span class="prow-where">${where}</span>
    <button type="button" class="prow-q" data-act="part-peek" data-v="${p.id}" aria-label="${esc(t('a11y.row_peek', {name: p.name, qty: said}))}">${qty}</button></div>`;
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
/** The per-browser switch in Settings → Look and language → Motion ('off' or absent). */
export const MOTION_KEY = 'hub2-motion';
let motionChoice = 'system';
try { motionChoice = localStorage.getItem(MOTION_KEY) === 'off' ? 'off' : 'system'; } catch { /* no storage */ }
/** 'system' (follow the device) or 'off'. */
export const motionSetting = () => motionChoice;
/** True when the person asked for less motion: in the system, or with the switch in Settings. */
export const reducedMotion = () => motionChoice === 'off' || Boolean(motionQuery?.matches);
/** `<html data-motion="off">` carries both reasons, so one set of CSS rules handles them (docs/ruch-hub2.md). */
function applyMotion() {
  document.documentElement.dataset.motion = reducedMotion() ? 'off' : 'on';
}
/** Save the switch ('system' | 'off') and apply it at once. */
export function setMotionSetting(choice) {
  motionChoice = choice === 'off' ? 'off' : 'system';
  try {
    if (motionChoice === 'off') localStorage.setItem(MOTION_KEY, 'off'); else localStorage.removeItem(MOTION_KEY);
  } catch { /* no storage: it holds for this page */ }
  applyMotion();
}
applyMotion();
motionQuery?.addEventListener?.('change', applyMotion);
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
  if (!el) return; // a page without the host (nothing to show on)
  const button = action
    ? `<button class="btn quiet act" data-act="${esc(action.act)}" data-v="${esc(action.v ?? '')}">${esc(action.label)}</button>` : '';
  el.innerHTML = `<span class="tic">${icon(error ? 'alert' : 'check')}</span><span class="grow">${esc(message)}</span>${button}<button class="btn quiet icon" data-act="toast-close" aria-label="${esc(t('a11y.dismiss'))}" data-tip="${esc(t('a11y.dismiss'))}">${icon('close')}</button>`;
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

/** Copy text to the clipboard (the async API, else the old textarea way for
 * plain-http pages and old browsers) and say so in the one toast: `done` when it
 * worked (the text itself when there is no `done`), the text alone when neither
 * way worked, so it can still be read off. Returns true when it was copied. */
export async function copyText(text, done = '') {
  let ok = false;
  try {
    await navigator.clipboard.writeText(text);
    ok = true;
  } catch {
    const ta = document.createElement('textarea');
    try {
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      ok = document.execCommand('copy');
    } catch { /* no clipboard at all */ }
    ta.remove();
  }
  toast(ok ? (done || text) : text);
  return ok;
}

/** A toast for a write the history can take back: "Undo" runs `undo-batch`. */
export function undoToast(message, out) {
  const batch = out?.batch;
  toast(message, false, batch ? {label: t('hist.undo'), act: 'undo-batch', v: batch} : null);
}

// The one "Undo" of a hint (a choice that is not in the history): {id, fn}.
let localUndo = null;
let localSeq = 0;

/** A toast for a choice the history does not hold (a hint, a choice remembered
 * on the page): "Undo" runs `fn` (action `undo-local`). Without `fn`, a plain toast. */
export function undoLocal(message, fn) {
  localUndo = fn ? {id: `u${++localSeq}`, fn} : null;
  toast(message, false, localUndo ? {label: t('hist.undo'), act: 'undo-local', v: localUndo.id} : null);
}

/** "Undo" in the toast of `undoLocal` (hub.js action `undo-local`). */
export async function runUndoLocal(id) {
  const u = localUndo;
  if (!u || u.id !== id) return null;
  localUndo = null;
  hideToast();
  return runWrite(() => u.fn(), {lock: 'undo-local', done: t('toast.undone')});
}

/* --- a second tap confirms (class b) --------------------------------------
 * One control at a time is "armed": the first tap turns it into "Tap again to
 * remove" for 4 s. The armed control is remembered in words a redraw can find
 * again (its data-act, data-v and which of the matches it was), not on the DOM
 * node, because screens, the camera and the tester repaint themselves with
 * innerHTML: a MutationObserver (alive only while something is armed, so the
 * live views pay nothing otherwise) puts the armed look back on the new node.
 * A tap counts as the confirmation only on a control that shows the armed
 * look, and not sooner than 400 ms after the arming tap (a double click). */

const ARM_MS = 4000;
const ARM_GRACE = 400;
let armed = null; // {act, v, i, node, until, since, label, ic, page, timer}
let armWatch = null;
const armedLook = new WeakMap(); // node -> {before, wasIcon}

const pageNow = () => location.hash.split('?')[0];

function armSelector(a) {
  return `[data-act="${CSS.escape(a.act)}"]${a.v != null ? `[data-v="${CSS.escape(a.v)}"]` : ''}`;
}

/** The node an armed description points at now (same act, data-v, occurrence). */
function armedNode(a) {
  if (!a.act) return a.node?.isConnected ? a.node : null;
  return document.querySelectorAll(armSelector(a))[a.i] || null;
}

function lookArmed(node, a) {
  if (node.classList.contains('armed')) return;
  armedLook.set(node, {before: node.innerHTML, wasIcon: node.classList.contains('icon')});
  node.classList.add('armed');
  node.classList.remove('icon');
  node.innerHTML = `${icon(a.ic)}<span>${esc(a.label)}</span>`;
}

function lookPlain(node) {
  const was = armedLook.get(node);
  if (!was || !node.classList.contains('armed')) return;
  node.classList.remove('armed');
  if (was.wasIcon) node.classList.add('icon');
  node.innerHTML = was.before;
  armedLook.delete(node);
}

/** Nothing is armed any more: the control gets its own look back. */
export function disarm() {
  const a = armed;
  if (!a) return;
  armed = null;
  clearTimeout(a.timer);
  armWatch?.disconnect();
  armWatch = null;
  const node = armedNode(a);
  if (node) lookPlain(node);
  if (a.node && a.node !== node && a.node.isConnected) lookPlain(a.node);
}

/** After a redraw: the armed control (a new node) looks armed again until the deadline. */
export function rearm(root = document) {
  const a = armed;
  if (!a) return;
  if (Date.now() >= a.until) { disarm(); return; }
  if (root.nodeType === 1 && !root.isConnected) return;
  const node = armedNode(a);
  if (!node) return;
  a.node = node;
  lookArmed(node, a);
  armWatch?.takeRecords();
}

window.addEventListener('hashchange', () => { if (armed && armed.page !== pageNow()) disarm(); });

/** A removal the history cannot take back (or any act that must not happen by
 * accident) asks for a second tap. Returns true on the confirming tap; the
 * action returns `false` after an arming tap, so nothing is redrawn.
 * `opts.label` / `opts.icon`: the text and icon while armed. */
export function confirmTap(el, opts = {}) {
  if (!el) return true;
  const act = el.dataset?.act || '';
  const v = el.dataset?.v;
  const probe = {act, v};
  const i = act ? Math.max(0, [...document.querySelectorAll(armSelector(probe))].indexOf(el)) : 0;
  const now = Date.now();
  if (armed && now < armed.until && armed.act === act && armed.v === v && armed.i === i
    && (act || armed.node === el) && el.classList.contains('armed')) {
    if (now - armed.since < ARM_GRACE) return false; // a double click is not a decision
    disarm();
    return true;
  }
  disarm();
  armed = {
    act, v, i, node: el, since: now, until: now + ARM_MS, page: pageNow(),
    label: opts.label || t('common.tap_again'), ic: opts.icon || 'trash',
    timer: setTimeout(disarm, ARM_MS),
  };
  lookArmed(el, armed);
  armWatch = new MutationObserver(() => rearm());
  armWatch.observe(document.body, {childList: true, subtree: true});
  return false;
}

/** A placeholder while data loads: a few shimmering bars in the shape of
 * text (`lines` = 1 for a small inline wait). Screen readers hear "Loading…". */
export function loading(lines = 3) {
  const bars = Array.from({length: lines}, (_, i) => `<i style="width:${[92, 76, 58, 84][i % 4]}%"></i>`).join('');
  return `<div class="skel${lines === 1 ? ' one' : ''}" role="status" aria-label="${esc(t('state.loading'))}">${bars}</div>`;
}

/* --- the one runner for writes (P3.7) -----------------------------------
 * guarded(), the camera's run(), the tester's run() and the raw writes of
 * pick/battery/add/thing/projwork are all this function: run a write, mark the
 * pressed button busy, refuse a second run, toast the outcome. */

const held = new Set(); // names of the locks in use
const spinners = new Set(); // {act, v, i, node}: the controls showing a spinner now
let spinWatch = null;

function paintSpin(node, on) {
  node.classList.toggle('is-busy', on);
  if (on) node.setAttribute('aria-busy', 'true'); else node.removeAttribute('aria-busy');
}

/** How to find a pressed control again after a redraw: its data-act (and
 * data-v), or the submit button of its form; plus which of the matches it was. */
function locator(button) {
  const act = button.dataset.act || '';
  const form = act ? '' : button.closest('[data-form]')?.dataset.form || '';
  if (!act && !form) return null;
  const selector = act ? armSelector({act, v: button.dataset.v}) : `[data-form="${CSS.escape(form)}"] button:not([type="button"])`;
  return {selector, i: Math.max(0, [...document.querySelectorAll(selector)].indexOf(button))};
}

/** A node the screen drew again while its action runs gets the spinner back. */
function followSpinners() {
  for (const r of spinners) {
    if (r.node.isConnected || !r.find) continue;
    const node = document.querySelectorAll(r.find.selector)[r.find.i];
    if (node) { r.node = node; paintSpin(node, true); }
  }
}

/** The spinner on the pressed control; returns what takes it off again. */
function spin(button) {
  if (!button) return () => {};
  const r = {find: locator(button), node: button};
  spinners.add(r);
  paintSpin(button, true);
  // Watching costs something only while an action runs.
  if (r.find && !spinWatch) {
    spinWatch = new MutationObserver(followSpinners);
    spinWatch.observe(document.body, {childList: true, subtree: true});
  }
  return () => {
    spinners.delete(r);
    if (![...spinners].some((o) => o.node === r.node)) paintSpin(r.node, false);
    if (!spinners.size) { spinWatch?.disconnect(); spinWatch = null; }
  };
}

/** Run a write and report how it went. Returns the result, or null when it
 * failed or was refused (a second tap on a running action refuses silently).
 *  done:  text to toast on success, or a function called with the result;
 *  lock:  a name; one run per name at a time, the pressed button spins, but
 *         the rest of the hub stays usable (the camera, the tester's Cancel);
 *  hub:   the whole hub waits (state.busy, body.busy) and an offline hub is
 *         refused up front: this is guarded();
 *  onError(error): instead of the red toast (it must report it itself). */
export async function runWrite(work, {done = '', lock = '', hub = false, onError = null} = {}) {
  if (hub) {
    if (state.busy) return null;
    // No connection: say so instead of a raw network error, and ask the hub
    // again (the next tap works as soon as it answers).
    if (state.offline) {
      toast(t('state.offline_write'), true);
      hooks.refreshStatus?.();
      return null;
    }
  }
  if (lock) {
    if (held.has(lock)) return null;
    held.add(lock);
  }
  // Clicks wait at once; the buttons dim only for a request that takes longer
  // than 300 ms (a short one would only flicker, analysis 2026-11-24 bug 3).
  let dim = 0;
  if (hub) {
    state.busy = true;
    document.body.classList.add('busy');
    dim = setTimeout(() => { if (state.busy) document.body.classList.add('busy-long'); }, 300);
  }
  // The button that was pressed shows a spinner on itself (hub.js sets it).
  const stop = spin(hub || lock ? (pressed.el?.isConnected ? pressed.el : null) : null);
  try {
    const result = await work();
    if (typeof done === 'function') done(result); else if (done) toast(done);
    return result;
  } catch (error) {
    if (onError) onError(error); else toast(error.message, true);
    return null;
  } finally {
    if (hub) {
      state.busy = false;
      clearTimeout(dim);
      document.body.classList.remove('busy', 'busy-long');
    }
    if (lock) held.delete(lock);
    stop();
  }
}

/** Run a write; on failure show the server's reason and keep the screen as it was. */
export const guarded = (work, done = '') => runWrite(work, {done, hub: true});
