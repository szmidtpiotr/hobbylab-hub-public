/* The shared picker windows of hub2 — the machinery, no look of its own
 * (stage 4, docs/okna-wyboru-hub2.md, section 2).
 *
 * A caller asks for one thing (a photo, a part, a category, a place) with
 * `openChooser(kind, opts)`; the window module of that kind (choose-photo.js…)
 * draws `state.sheet = {kind: 'choose-<kind>', token, rev, …}` and calls
 * `choose(result)` when a row is picked. `opts.onPick(result)` then runs the
 * caller's own write — the same function it used before the shared window.
 *
 * `state.sheet` is plain data compared as JSON, so the callbacks live here, in
 * `live`, under a token. One request at a time is enough: the windows are
 * modal. A window whose token is not the live one (closed and another opened)
 * does nothing.
 *
 * Coming back: a picker opened from another sheet remembers that sheet and
 * what was typed in it (`back`, `typed`); "Back", the close button, the scrim
 * and Escape return to it with the typing put back (hub.js: `hooks.sheetBack`,
 * `hooks.keepTyped(map)`).
 */

import {hooks, runWrite, state, undoLocal, undoToast} from './core.js';

/** The request on screen: {token, kind, step, opts, back, typed, q, sel, trail, sheet} | null.
 * Read only outside this module. */
export let live = null;

let seq = 0;
// What each window module brings: {open(live), input(el)} — registered by the module.
const kinds = {};

/** A window module says how it starts and how its search field is handled. */
export function defineChooser(kind, spec) {
  kinds[kind] = spec;
}

const sheetKind = (kind) => `choose-${kind}`;

function show(kind, extra = {}) {
  live.step = kind;
  live.sheet = {kind: sheetKind(kind), token: live.token, rev: 0, ...extra};
  state.sheet = live.sheet;
  kinds[kind]?.open?.(live);
}

/** Open a picker. `kind`: 'photo' | 'bench' | 'part' | 'cat' | 'place' | 'project'.
 * Common options: {mode: 'save'|'hint'|'field', title, note, onPick, done, undo};
 * the window's own options are in docs/okna-wyboru-hub2.md. Returns the token. */
export function openChooser(kind, opts = {}) {
  const from = state.sheet;
  // The part pop-up is under every sheet anyway: closing the picker shows it again.
  const back = from && from.kind !== 'part-peek' && !String(from.kind).startsWith('choose-') ? from : null;
  const typed = back ? hooks.typedSheet?.() || null : null;
  live = {token: `c${++seq}`, kind, step: kind, opts: {mode: 'save', ...opts}, back, typed, q: '', sel: null, trail: [], sheet: null};
  show(kind);
  return live.token;
}

/** The same request, but the window is the caller's own (a picker inside
 * another sheet, e.g. "Contents"): nothing is opened; the caller draws the
 * window's rows and they call `choose` as usual. Returns the token. */
export function embedChooser(kind, opts = {}) {
  live = {token: `c${++seq}`, kind, step: kind, opts: {mode: 'save', ...opts}, back: null, typed: null, q: '', sel: null, trail: [], sheet: null, embedded: true};
  kinds[kind]?.open?.(live);
  return live.token;
}

/** A step inside the same request ("where from" → "bench photos"); Back returns. */
export function chooserStep(kind, extra = {}) {
  if (!live) return;
  live.trail.push(live.sheet);
  live.q = '';
  live.sel = null;
  show(kind, extra);
}

/** The picker's window is the one on screen (or none: the viewfinder or the
 * phone camera is over it). */
export function isLive(sheet = state.sheet) {
  return Boolean(live) && (!sheet || sheet.token === live.token);
}

/** Back to the caller's sheet (or nothing), with what was typed there. */
function returnToCaller() {
  const was = live;
  live = null;
  if (!was) return;
  if (was.embedded) return;
  state.sheet = was.back;
  if (was.back && was.typed?.size) hooks.keepTyped?.(was.typed);
}

/** "Back": the previous step of the request, else the caller's sheet. */
export function chooserBack() {
  if (!live) { state.sheet = null; return; }
  const prev = live.trail.pop();
  if (prev) {
    live.step = prev.kind.replace(/^choose-/, '');
    live.sheet = {...prev, rev: (prev.rev || 0) + 1};
    live.q = '';
    live.sel = null;
    state.sheet = live.sheet;
    return;
  }
  returnToCaller();
}

/** Redraw the live window (data arrived): only while it is the one on screen. */
export function chooserRedraw(token) {
  if (!live || live.token !== token) return;
  live.sheet = {...live.sheet, rev: (live.sheet?.rev || 0) + 1};
  if (state.sheet?.token === token) {
    state.sheet = live.sheet;
    hooks.render();
  }
}

/** The end of a pick: the caller's `onPick` runs once (a second tap meanwhile
 * does nothing), `null` from it keeps the window, success closes it (or returns
 * to the caller's sheet) and says so. Returns what `onPick` returned, or null. */
export async function choose(result) {
  const mine = live;
  if (!mine || (state.sheet && state.sheet.token !== mine.token && !mine.embedded)) return null;
  const {mode, onPick, done, undo} = mine.opts;
  let ok = false;
  let out;
  // (refused — a second tap — or thrown: runWrite showed the reason, `ok` stays false)
  await runWrite(async () => {
    // A form field: back to the form first, then the caller fills it in.
    if (mode === 'field') returnToCaller();
    out = await onPick?.(result);
    ok = out !== null;
    return true;
  }, {lock: 'choose'});
  if (!ok) {
    // The window stays, also when the viewfinder or the phone camera was over it.
    if (live === mine && !mine.embedded && mode !== 'field' && !state.sheet) state.sheet = mine.sheet;
    hooks.render();
    return null;
  }
  if (live === mine && mode !== 'field') {
    // The caller may have opened a sheet of its own (e.g. "where does this photo go"): it stays.
    if (!state.sheet || state.sheet.token === mine.token) returnToCaller(); else live = null;
  }
  const message = typeof done === 'function' ? done(result, out) : '';
  // A save that is not in the History (no `batch`, e.g. a project's list) undoes itself with `opts.undo`.
  if (message && mode === 'save') {
    if (undo && !out?.batch) undoLocal(message, () => undo(result, out)); else undoToast(message, out);
  }
  else if (message && mode === 'hint') undoLocal(message, undo ? () => undo(result, out) : null);
  hooks.render();
  return out ?? true;
}

/* --- shell hooks (hub.js) ------------------------------------------------ */

/** The close button, the scrim, a pull-down and Escape on a picker opened from
 * another sheet go back to that sheet (the whole request is called off). True
 * = handled (hub.js does not close). */
hooks.sheetBack = (sheet) => {
  if (!live || !sheet || sheet.token !== live.token) return false;
  if (!live.back) { live = null; return false; }
  returnToCaller();
  return true;
};

/** Typing in a picker's search field (`data-choose="<kind>"`). */
export function chooserInput(el) {
  if (!live) return;
  kinds[el.dataset.choose]?.input?.(el);
}

const ROWS = '#sheet [data-chrow]';

function rows() {
  return [...document.querySelectorAll(ROWS)].filter((el) => !el.disabled && !el.hidden && el.getClientRects().length);
}

function pickRow(row) {
  if (row.matches('label')) row.querySelector('input')?.click(); else row.click();
}

/** Enter in the search field picks the first row; the arrow keys move over
 * the rows (and from the first row back up to the field). True = handled. */
export function chooserKey(event) {
  const el = event.target;
  // (a finder embedded in a caller's sheet, e.g. "Contents", answers the same keys)
  if (!live || !el?.closest?.('#sheet .sheet')) return false;
  if (!live.embedded && !String(state.sheet?.kind || '').startsWith('choose-')) return false;
  const inField = el.dataset?.choose != null;
  const inRow = el.matches?.('[data-chrow]');
  if (!inField && !inRow) return false;
  const all = rows();
  if (event.key === 'Enter' && inField) {
    event.preventDefault();
    if (all[0]) pickRow(all[0]);
    return true;
  }
  if (event.key === 'Enter' && inRow && el.matches('label')) {
    event.preventDefault();
    pickRow(el);
    return true;
  }
  if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return false;
  event.preventDefault();
  const at = inField ? -1 : all.indexOf(el);
  const to = event.key === 'ArrowDown' ? all[Math.min(all.length - 1, at + 1)] : at <= 0 ? document.querySelector('#sheet [data-choose]') : all[at - 1];
  to?.focus();
  return true;
}

/** The shared actions of every picker window. */
export function makeActions() {
  return {
    'ch-back': () => { chooserBack(); },
  };
}
