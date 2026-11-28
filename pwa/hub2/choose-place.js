/* The shared "where does it go" window (stage 4, P4.5 and P4.6;
 * docs/okna-wyboru-hub2.md 3.5 and 2d).
 *
 * One window instead of the box list plus a second window for the compartment.
 * From the top: a back button (when it was opened from a sheet), the caller's
 * title and note, the "proposed" rows (always in the order known → chosen →
 * last → assistant → new: a place the part already has comes before the
 * assistant's proposal), the search field with a quiet "Add box", the standard
 * rows ("without a box" and the caller's own extra rows), then "Recently used"
 * and "All boxes". A tap on a box without compartments (or on a bag container,
 * ADR-043) picks it; a tap on a box with compartments unfolds its grid under that
 * row, in the same window. There is no primary button — except `doneButton`.
 *
 * A caller opens it with
 *   openChooser('place', {mode, title?, note?, suggest?, current?, none?, wholeBox?, skip?, only?, extra?,
 *                         doneButton?, sel?, onPick: async ({box, cell, code, created, extra?}) => out | null})
 * `suggest`: [{kind: 'known'|'chosen'|'last'|'assistant'|'new', box?, cell?, code?, name?, why?}]
 * (or a function giving that list); `current`: {box, cell} or {code} — drawn as the
 * "chosen" row; `none`: false | 'loose' | 'clear' | 'top'; `extra`: [{label, icon?, note?}]
 * (a pick of one gives `{box: null, cell: null, code: '', extra: index}`); `sel`: a box
 * unfolded at the start; `only`: a predicate on a box that narrows the lists (P8.11: boxes with a grid). The result's target is `cell ?? box`; `box: null` = "without a box".
 *
 * A new box is always made by the creator (P4.6): "Add box", or the "new" row with
 * the proposed name. After saving, the window comes back with the new box: its grid
 * unfolded when it has compartments, otherwise picked at once (`created: true`).
 *
 * `suggestRow`, `orderSuggest`, `normSuggest` and `partSuggest` are exported for the
 * inline place cards of "Add" and "Recovery" (step 5): the card and the window's
 * "proposed" row are drawn by the same function.
 *
 * `placeSummary(key, opts)` is that inline card (step 5, docs/okna-wyboru-hub2.md 2e):
 * the place chosen (`current`) or else the first proposal, drawn as the window's
 * "proposed" row, with two quiet buttons "Here" and "Other…". The same options open
 * the window ("Other…"), so a card and its window always agree. `cells: false` (sort
 * mode) makes a box with compartments pick at once instead of unfolding.
 */

import {backBtn, esc, fold, guarded, hooks, icon, runWrite, send, smooth, state, toast, undoLocal, undoToast} from './core.js';
import {number, t} from './i18n.js';
import {choose, chooserBack, chooserRedraw, defineChooser, isLive, live, openChooser} from './choose.js';
import {boxMini, cellsOf, ensureLegend, isBagBox, isCell, planFor, recentBoxes, rememberBox} from './boxes.js';
import {openWizard} from './boxwizard.js';

/** The action names of the window (step 5 draws the same rows with its own). */
export const PLACE_ACTS = {
  suggest: 'ch-place-sug', cell: 'ch-place-cell', box: 'ch-place-box', none: 'ch-place-none', extra: 'ch-place-extra',
  newBox: 'ch-place-new', whole: 'ch-place-whole', layout: 'ch-place-layout', done: 'ch-place-done',
  inlinePick: 'ch-inline-pick', inlineOther: 'ch-inline-other',
};

/* --- places and suggestions ------------------------------------------------------ */

/** {box, cell} of a box id: a compartment of a creator box is a cell of its box. */
export function placeOf(id) {
  const b = state.boxById.get(Number(id));
  if (!b) return null;
  return isCell(b) ? {box: b.parent, cell: b.id} : {box: b.id, cell: null};
}

/** The window's result for box (or compartment) `id`. */
export function placeResult(id, created = false) {
  const at = placeOf(id);
  if (!at) return null;
  return {...at, code: state.boxById.get(Number(id)).code, created};
}

/** The order of the proposed rows (owner's rule: a known place before the assistant's).
 * `similar` (Recovery: a box where parts of the same category lie) is the server's own
 * guess, weaker than the assistant's word, so it comes last. */
export const SUGGEST_ORDER = ['known', 'chosen', 'last', 'assistant', 'new', 'similar'];

/** One suggestion made whole: `{kind, box, cell, mark, name, why, late}` (box/cell as in placeOf),
 * from a box id, a compartment id or a code; `kind: 'new'` keeps only the name. `mark`: a
 * compartment shown (in the small box, and marked in the unfolded grid) that is NOT the
 * target — the row then unfolds its box (a part's own place, which a put into it refuses).
 * null = unusable. */
export function normSuggest(s) {
  if (!s || !SUGGEST_ORDER.includes(s.kind)) return null;
  if (s.kind === 'new') return s.name ? {kind: 'new', box: null, cell: null, mark: null, name: String(s.name), why: s.why || '', late: Boolean(s.late), ai: Boolean(s.ai)} : null;
  let id = s.cell ?? s.box;
  if (id == null && s.code) id = state.snap?.boxes.find((b) => b.code === s.code)?.id;
  const at = id == null ? null : placeOf(id);
  if (!at) return null;
  const mark = s.mark != null && placeOf(s.mark)?.box === at.box ? Number(s.mark) : null;
  return {kind: s.kind, ...at, mark, name: s.name || '', why: s.why || '', late: Boolean(s.late)};
}

/** Suggestions in the fixed order, each place once (the earlier kind wins); a `late` one
 * (a guess no one asked for, e.g. a new box named after a broad category) goes last. */
export function orderSuggest(list, skip = []) {
  const out = [];
  const seen = new Set();
  const skipped = new Set(skip);
  const all = (list || []).map(normSuggest).filter(Boolean);
  for (const kind of SUGGEST_ORDER) {
    for (const s of all) {
      if (s.kind !== kind || skipped.has(s.box) || (s.cell != null && skipped.has(s.cell))) continue;
      const key = s.kind === 'new' ? `new:${fold(s.name)}` : `${s.box}:${s.cell ?? ''}`;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(s);
    }
  }
  return [...out.filter((s) => !s.late), ...out.filter((s) => s.late)];
}

/** Recovery's destinations (`GET /api/recovery/lots/{id}/destinations`, its `options`) as
 * proposed rows: where the part lies (known), the assistant's box or new box, boxes with
 * parts of the same category; the compartment the server picked (where the same part
 * lies, else the first free one) is the target. */
export function destinationSuggest(options, alts = null) {
  // The assistant's box is full or missing (P5.7): its own rows and the "most parts of this category"
  // guess drop out (that guess put a regulator in the memory box); only where the part lies stays,
  // and the server's alternatives take their place.
  const list = alts ? (options || []).filter((o) => o.known) : options;
  return [...(list || []).map((o) => {
    const slot = o.slot ? (o.slot.free ? t('add.box.slot_free') : t('add.box.same_here', {part: o.slot.part})) : '';
    const why = [o.why || '', slot, o.full && !o.slot ? t('add.box.full') : ''].filter(Boolean).join(' · ');
    if (o.box_id == null) return o.new_name ? {kind: 'new', name: o.new_name, why: o.why || '', late: !o.agent} : null;
    const kind = o.known ? 'known' : o.agent ? 'assistant' : 'similar';
    return {kind, box: o.slot ? o.slot.id : o.box_id, why};
  }).filter(Boolean), ...alternativeRows(alts)];
}

/** The places a part already has ("known", without `except`) and the assistant's plan for it.
 * A put into a place where the part lies is refused by the server, so a known
 * compartment proposes its box (unfolded, the compartment marked) and a known box
 * without compartments is left out. */
export function partSuggest(partId, {except = null} = {}) {
  const part = state.byId.get(Number(partId));
  const out = (part?.locs || []).filter((l) => l.box !== except && !state.boxById.get(l.box)?.recovery)
    .map((l) => placeOf(l.box)).filter((at) => at?.cell != null)
    .map((at) => ({kind: 'known', box: at.box, mark: at.cell}));
  const plan = planFor(Number(partId));
  if (plan?.box) out.push({kind: 'assistant', box: plan.box.id, why: plan.why});
  else if (plan?.isNew && plan.name) out.push({kind: 'new', name: plan.name, why: plan.why});
  return out;
}

const BADGE = {
  known: () => `<span class="src tst">${esc(t('choose.place.known'))}</span>`,
  chosen: () => `<span class="src">${esc(t('add.box.chosen_badge'))}</span>`,
  last: () => `<span class="src">${esc(t('choose.place.last'))}</span>`,
  assistant: () => `<span class="src ai">${esc(t('add.box.assistant_badge'))}</span>`,
  new: (s) => (s.ai ? `<span class="src ai">${esc(t('add.box.assistant_badge'))}</span>` : ''),
  similar: () => '',
};

/** A "proposed" row: the box in small (its compartments, the one meant marked —
 * a tap on one picks it), the name, whose word it is and why; the row itself picks
 * the place (a box with compartments unfolds). `acts`: {pick, cell} action names,
 * `v`: what the row's data-v carries (the window: the row's index). */
export function suggestRow(s, {pick = PLACE_ACTS.suggest, cell = PLACE_ACTS.cell, v = ''} = {}) {
  if (s.kind === 'new') {
    return `<div class="chplace-sug" data-kind="new"><button type="button" class="pick" data-act="${pick}" data-v="${esc(String(v))}" data-chrow>${icon('plus')}
      <span class="col grow" style="gap:2px;min-width:0"><span class="row wrap" style="gap:6px"><b>${esc(t('boxes.new_title'))}</b><span class="chip">${esc(s.name)}</span></span>${s.ai || s.why ? `<span class="sm">${BADGE.new(s)}${s.why ? ` <span class="mut">${esc(s.why)}</span>` : ''}</span>` : ''}</span></button></div>`;
  }
  const home = state.boxById.get(s.box);
  if (!home) return '';
  const at = state.boxById.get(s.cell ?? s.mark) || null;
  const mini = isBagBox(home) ? '' : boxMini(home, at?.code, cell, v);
  return `<div class="chplace-sug" data-kind="${s.kind}">${mini}<button type="button" class="pick" data-act="${pick}" data-v="${esc(String(v))}" data-chrow>
      <span class="col grow" style="gap:2px;min-width:0"><span class="row wrap" style="gap:6px"><span class="chip bx">${esc((at || home).code)}</span>
        <b class="clamp1">${esc(home.name)}${at ? ` · ${esc(t('add.box.slot', {slot: at.name}))}` : ''}</b></span>
        <span class="sm">${BADGE[s.kind](s)}${s.why ? ` <span class="mut">${esc(s.why)}</span>` : ''}</span></span></button></div>`;
}

/* --- honest alternatives and "Another place" (P5.6, P5.7; docs/okna-wyboru-hub2.md 8) ------- */

/** One server row (`place_alternatives.alternatives`, or the walk's `next`) as a proposed row.
 * `source`: known → known, assistant → assistant, related → similar (with its reason),
 * continuation → a new box without the assistant's badge; `source: 'assistant'` on a new
 * box (the box it named does not exist) keeps the badge. */
export function alternativeRow(r) {
  if (!r) return null;
  if (r.kind === 'new') return {kind: 'new', name: r.name, ai: r.source === 'assistant'};
  const box = r.id ?? r.box_id;
  if (r.source === 'known') return {kind: 'known', box, why: t('add.box.same_here', {part: r.part || ''})};
  if (r.source === 'assistant') return {kind: 'assistant', box, why: r.free ? t('add.box.slot_free') : t('add.box.same_here', {part: r.part || ''})};
  return {kind: 'similar', box, why: t('choose.place.similar', {why: r.why || ''})};
}

/** The rows a card with `place_alternatives` proposes (the assistant's own box is not among them). */
export const alternativeRows = (alts) => (alts?.alternatives || []).map(alternativeRow).filter(Boolean);

/** The assistant's box that is no place now: `{name, why}` for the line above the rows. */
export const blockedOf = (alts) => (alts && alts.reason ? {name: alts.box || '', why: alts.why || ''} : null);

const blockedLine = (b) => (b ? `<p class="sm mut chplace-blocked" data-kind="blocked">${b.name ? `<s>${esc(b.name)}</s> · ` : ''}${esc(b.why)}</p>` : '');

// 'item:12' → {exclude: [places rejected on this page], row: a proposed place that is not
// written anywhere (a new box), at: the id of the place the walk wrote as a hint}.
const walks = new Map();

/** The proposed row "Another place" put on a card (a new box — nothing is written for it). */
export const walkRow = (key) => walks.get(String(key))?.row || null;

const placeToken = (s) => (s.kind === 'new' ? s.name : s.cell ?? s.box);

/** Whether "Another place" is offered: a place is proposed (or the assistant's box is no place)
 * and the person has not chosen one themselves — a place the walk itself wrote still counts as proposed. */
export function canWalk(key, o) {
  const first = placeFirst(o);
  if (!first && !o.blocked) return false;
  if (!hasCurrent(o)) return true;
  const at = walks.get(String(key))?.at;
  return at != null && (o.current.cell ?? o.current.box) === at;
}

/** "Another place" for the card `key`: the place shown is added to this thing's rejected list, the
 * server's walk (`url`, read only) gives the next one, and it becomes the card's proposal — a
 * compartment or box through the card's own hint write (so approval is unchanged), a new box only
 * as a row. `null` = no other proposal. */
export async function otherPlace(key, url, o) {
  const k = String(key);
  const w = walks.get(k) || {exclude: [], row: null, at: null};
  const shown = placeFirst(o);
  const token = shown ? placeToken(shown) : null;
  const added = token != null && !w.exclude.includes(token);
  const exclude = added ? [...w.exclude, token] : [...w.exclude];
  const out = await guarded(() => send('POST', url, {exclude, limit: 10}));
  if (!out) return false;
  if (!out.next) {
    toast(t('choose.place.no_more'));
    return false;
  }
  const before = {...w, exclude: [...w.exclude]};
  const row = alternativeRow(out.next);
  const result = row && row.kind !== 'new' ? placeResult(row.box) : null;
  let written;
  if (result) {
    written = await o.onPick?.(result);
    if (written === null) return false;
    walks.set(k, {exclude, row: null, at: result.cell ?? result.box, result, first: w.first || {result, out: written}});
  } else {
    // A new box is only shown. The place the walk wrote before is rejected, so it goes
    // (the hint is written back to what it was before the walk): approval must not use it.
    if (w.at != null && w.first) await o.undo?.(w.first.result, w.first.out);
    walks.set(k, {exclude, row, at: null, result: null, first: w.first || null});
  }
  const where = result ? result.code : row.name;
  undoLocal(t('choose.place.other_shown', {where}), async () => {
    if (result) await o.undo?.(result, written);
    else if (w.at != null && w.result) await o.onPick?.(w.result);
    walks.set(k, before);
    hooks.render();
  });
  hooks.render();
  return true;
}

/* --- the inline place card (step 5) -------------------------------------------------------- */

// 'item:12', 'line:7', 'rec:33', 'part:5' → the card's options (the same the window gets).
const cards = new Map();

const hasCurrent = (o) => Boolean(o.current && (o.current.box != null || o.current.cell != null || o.current.code));
const listOf = (o) => (typeof o.suggest === 'function' ? o.suggest() : o.suggest || []);

/** What a card shows: the place chosen (`current`), else the first proposal; null = none
 * (also when the chosen place is no box any more: the card then says `empty`). */
export function placeFirst(o) {
  if (hasCurrent(o)) return normSuggest({kind: 'chosen', ...o.current});
  return orderSuggest(listOf(o), o.skip || [])[0] || null;
}

/** The inline place card: the place chosen or proposed, drawn as the window's
 * "proposed" row (the small box: a tap on a compartment picks it), and two quiet buttons —
 * "Here" (picks what the row shows; not on a place already chosen) and "Other…" (the
 * window with the same options). `opts`: the window's options (mode 'hint' or 'save',
 * title, note, suggest, current, onPick, done, undo…) plus `empty` (the text when there
 * is nothing to show) and `more` (the caller's own last control, e.g. its menu). */
export function placeSummary(key, opts) {
  cards.set(String(key), opts);
  const first = placeFirst(opts);
  const chosen = first?.kind === 'chosen';
  const v = String(key);
  // With the assistant's box unusable (`blocked`) the card shows the proposed alternatives
  // (up to two), each its own row; otherwise the one place (P5.7).
  const rows = chosen || !opts.blocked ? (first ? [first] : []) : orderSuggest(listOf(opts), opts.skip || []).slice(0, 2);
  const many = rows.length > 1;
  // A place already chosen: its row opens the window to change it (picking it again would do nothing).
  const html = rows.map((r, i) => suggestRow(r, {pick: chosen ? PLACE_ACTS.inlineOther : PLACE_ACTS.inlinePick, cell: PLACE_ACTS.inlinePick, v: many ? `${v}|${i}` : v})).join('');
  const here = first && !chosen && !many ? `<button type="button" class="btn" data-act="${PLACE_ACTS.inlinePick}" data-v="${esc(v)}">${esc(t('choose.place.here'))}</button>` : '';
  const empty = first ? '' : `<span class="sm grow">${esc(opts.empty || '')}</span>`;
  return `<div class="chplace-card" data-key="${esc(v)}">${blockedLine(chosen ? null : opts.blocked)}${html}<div class="row wrap chplace-acts">${empty}${here}<button type="button" class="btn" data-act="${PLACE_ACTS.inlineOther}" data-v="${esc(v)}">${icon('box')}${esc(t('choose.place.other'))}</button>${opts.more || ''}</div></div>`;
}

/** A pick made on a card (no window): the caller's `onPick` once (a second tap meanwhile
 * does nothing), then its toast — "Undo" of the history ('save') or of the hint ('hint'). */
async function finishInline(o, result) {
  if (!result) return;
  let ok = false;
  let out;
  await runWrite(async () => {
    out = await o.onPick?.(result);
    ok = out !== null;
    return true;
  }, {lock: 'choose'});
  if (ok) {
    rememberBox(result.box);
    const message = typeof o.done === 'function' ? o.done(result, out) : '';
    if (message && o.mode === 'save') undoToast(message, out);
    else if (message && o.mode === 'hint') undoLocal(message, o.undo ? () => o.undo(result, out) : null);
  }
  hooks.render();
}

/** "New box NAME" on a card: the creator with that name; a box with compartments comes
 * back as the window with its grid unfolded, one without is picked at once. */
function inlineNew(o, name) {
  openWizard({name, then: {
    back: () => { hooks.render(); },
    done: async (id) => {
      await ensureLegend();
      if (hasCells(state.boxById.get(id))) {
        openChooser('place', {...o, sel: id});
        hooks.render();
        revealGrid();
        return;
      }
      await finishInline(o, placeResult(id, true));
    },
  }});
}

/** "Here" or a compartment of the card's small box (`el.dataset.cell`). `opts` registers
 * the card first (an action that names a card no screen has drawn). In 'save' mode a box
 * with compartments unfolds in the window, as the window's own row does. */
export async function inlinePick(key, el = null, opts = null) {
  const [name, at] = String(key).split('|');
  if (opts) cards.set(name, opts);
  const o = cards.get(name);
  if (!o) return;
  await ensureLegend();
  // "key|1": the second row of a card that shows alternatives
  const s = at != null && !hasCurrent(o) ? orderSuggest(listOf(o), o.skip || [])[Number(at)] || null : placeFirst(o);
  const cell = el?.dataset?.cell ? Number(el.dataset.cell) : null;
  if (cell == null && !s) return;
  if (cell == null && s.kind === 'new') {
    inlineNew(o, s.name);
    hooks.render();
    return;
  }
  const id = cell ?? s.cell ?? s.box;
  if (o.mode === 'save' && cell == null && s.cell == null && hasCells(state.boxById.get(id))) {
    await openPlace({...o, sel: id});
    hooks.render();
    return;
  }
  await finishInline(o, placeResult(id));
}

/* --- the window ------------------------------------------------------------------- */

const own = (sheet) => isLive(sheet) && live.kind === 'place' && live.sheet?.kind === sheet.kind;
const active = () => Boolean(live) && live.kind === 'place' && isLive();

/** The suggestions of the live request, `current` as the "chosen" row. */
function suggestions() {
  const o = live.opts;
  const list = [...(typeof o.suggest === 'function' ? o.suggest() : o.suggest || [])];
  if (o.current && (o.current.box != null || o.current.cell != null || o.current.code)) list.push({kind: 'chosen', ...o.current});
  return orderSuggest(list, o.skip || []);
}

// `only` (a predicate on a box) narrows the lists further, e.g. whole-box photos: only boxes with a grid.
const listable = (b, skip, only = null) => b && !b.recovery && !isCell(b) && !skip.has(b.id) && (!only || only(b));
const hay = (b) => fold(`${b.code} ${b.name} ${b.path}`);

function matches(text) {
  const tokens = fold(live.q).split(/\s+/).filter(Boolean);
  return tokens.every((tok) => text.includes(tok));
}

/** A box that unfolds a grid (a bag container picks at once, ADR-043). */
export const hasCells = (b) => Boolean(b) && !isBagBox(b) && cellsOf(b).length > 0;

/** The compartment to mark in the unfolded grid: the current one or a proposed one. */
function markedCell(box) {
  const o = live.opts;
  const cur = o.current ? normSuggest({kind: 'chosen', ...o.current}) : null;
  if (cur?.box === box.id && cur.cell != null) return cur.cell;
  const s = suggestions().find((x) => x.box === box.id && (x.cell ?? x.mark) != null);
  return s ? s.cell ?? s.mark : null;
}

/** The unfolded box: its compartments (with the number of parts), the first free one
 * outlined when nothing else is meant, and quiet "Change layout…" / "Whole box". */
function gridHtml(box) {
  const mark = markedCell(box);
  const free = mark == null ? cellsOf(box).find(({c}) => c && !c.n)?.c?.id : null;
  const cells = cellsOf(box).map(({cell, c}) => {
    const area = `grid-row:${cell.r + 1} / span ${cell.h};grid-column:${cell.c + 1} / span ${cell.w};aspect-ratio:auto`;
    const no = String(cell.n).padStart(2, '0');
    if (!c) return `<span class="bcell free" style="${area}"><b>${esc(no)}</b></span>`;
    const cls = `bcell${c.n ? '' : ' free'}${c.id === mark ? ' on' : ''}${c.id === free ? ' first' : ''}`;
    return `<button type="button" class="${cls}" style="${area}" data-act="${PLACE_ACTS.cell}" data-v="${c.id}" data-chrow
      aria-label="${esc(t('add.box.slot', {slot: no}))}"><b>${esc(no)}</b>${c.n ? `<span class="sm">${esc(number(c.n))}</span>` : ''}</button>`;
  }).join('');
  return `<div class="col chplace-grid" id="ch-place-grid" style="gap:8px">
      <div class="bgrid" style="--cols:${box.layout.cols}">${cells}</div>
      <div class="row wrap end">
        ${box.recovery ? '' : `<button type="button" class="btn" data-act="${PLACE_ACTS.layout}" data-v="${box.id}">${esc(t('wiz.open'))}</button>`}
        ${live.opts.wholeBox ? `<button type="button" class="btn" data-act="${PLACE_ACTS.whole}" data-v="${box.id}">${esc(t('wiz.whole_box'))}</button>` : ''}</div></div>`;
}

/** Where the unfolded grid is drawn: under the proposed row that was tapped ('sug'),
 * else under the first list row of that box ('list'). */
function selAt() {
  if (live.selAt) return live.selAt;
  return suggestions().some((s) => s.kind !== 'new' && s.cell == null && s.box === live.sel) ? 'sug' : 'list';
}

/** One box row; the grid goes under the first list row of the unfolded box. */
function boxRow(b, drawn) {
  const cells = hasCells(b) && live.opts.cells !== false;
  const open = live.sel === b.id && cells && !drawn.has(b.id) && selAt() === 'list';
  if (open) drawn.add(b.id);
  // `first` (a predicate) also names the project of a project box under its path.
  const proj = live.opts.first && b.project?.name ? t('add.order.project_of', {name: b.project.name}) : '';
  const name = proj ? `<span class="col grow" style="gap:2px"><span>${esc(b.path)}</span><span class="sm mut">${esc(proj)}</span></span>` : `<span class="grow">${esc(b.path)}</span>`;
  return `<button type="button" class="pick${open ? ' on' : ''}" data-act="${PLACE_ACTS.box}" data-v="${b.id}" data-chrow${cells ? ` aria-expanded="${open}"` : ''}>
      <span class="chip bx">${esc(b.code)}</span>${name}
      <span class="ct">${b.n ? esc(number(b.n)) : ''}</span>${cells ? icon(open ? 'up' : 'down') : ''}</button>${open ? gridHtml(b) : ''}`;
}

// "Loose" says what it does ("Take out of the box"): the hub's words avoid "luzem" / "loose" (P3.2).
const NONE = {loose: ['card.place_menu.unbox', 'close'], clear: ['thing.box_none', 'close'], top: ['boxf.top', 'up']};

/** "Without a box" and the caller's own rows (shown while they match the search). */
function standardHtml() {
  const o = live.opts;
  const rows = [];
  if (o.none && NONE[o.none]) {
    const [key, ic] = NONE[o.none];
    const label = t(key);
    if (matches(fold(label))) rows.push(`<button type="button" class="pick" data-act="${PLACE_ACTS.none}">${icon(ic)}<span class="grow">${esc(label)}</span></button>`);
  }
  (o.extra || []).forEach((x, i) => {
    if (!matches(fold(x.label))) return;
    rows.push(`<button type="button" class="pick" data-act="${PLACE_ACTS.extra}" data-v="${i}">${icon(x.icon || 'box')}<span class="col grow" style="gap:2px"><span>${esc(x.label)}</span>${x.note ? `<span class="sm mut">${esc(x.note)}</span>` : ''}</span></button>`);
  });
  return rows.length ? `<div class="col picks">${rows.join('')}</div>` : '';
}

/** The standard rows and the box lists: redrawn alone while typing. */
function listHtml(drawn = new Set()) {
  const skip = new Set(live.opts.skip || []);
  const first = typeof live.opts.first === 'function' ? live.opts.first : () => false;
  const all = state.snap.boxes.filter((b) => listable(b, skip, live.opts.only))
    .sort((a, b) => (first(b) - first(a)) || a.code.localeCompare(b.code, undefined, {numeric: true}));
  const typed = Boolean(live.q.trim());
  if (typed) {
    const hits = all.filter((b) => matches(hay(b)));
    return `${standardHtml()}<div class="col picks">${hits.length ? hits.map((b) => boxRow(b, drawn)).join('') : `<p class="sm mut">${esc(t('choose.place.no_match'))}</p>`}</div>`;
  }
  const recent = typeof live.opts.first === 'function' ? [] : recentBoxes().map((id) => state.boxById.get(id)).filter((b) => listable(b, skip, live.opts.only));
  return `${standardHtml()}
    ${recent.length ? `<span class="lbl">${esc(t('pick.recent'))}</span><div class="col picks">${recent.map((b) => boxRow(b, drawn)).join('')}</div>` : ''}
    <span class="lbl">${esc(t('pick.all'))}</span>
    <div class="col picks">${all.map((b) => boxRow(b, drawn)).join('')}</div>`;
}

/** The proposed rows; an unfolded proposed box shows its grid under its row. */
function proposedHtml(drawn) {
  const rows = suggestions().map((s, i) => {
    const row = suggestRow(s, {v: i});
    const box = s.cell == null && s.kind !== 'new' ? state.boxById.get(s.box) : null;
    if (box && live.sel === box.id && hasCells(box) && !drawn.has(box.id) && selAt() === 'sug') {
      drawn.add(box.id);
      return row + gridHtml(box);
    }
    return row;
  }).join('');
  const blocked = live.opts.blocked ? blockedLine(live.opts.blocked) : '';
  return rows || blocked ? `<span class="lbl">${esc(t('choose.place.proposed'))}</span>${blocked}<div class="col picks">${rows}</div>` : '';
}

defineChooser('place', {
  open: (req) => {
    req.sel = req.opts.sel ?? null;
    req.selAt = null;
    if (req.sheet) req.sheet.sel = req.sel;
    // The legend decides which boxes are bag containers (they pick at once).
    ensureLegend().then(() => chooserRedraw(req.token));
  },
  // The search redraws the lists only: the field keeps its focus and caret.
  input: (el) => {
    live.q = el.value;
    const list = document.getElementById('ch-place-list');
    const sug = document.getElementById('ch-place-sugs');
    const drawn = new Set();
    if (sug) {
      sug.hidden = Boolean(live.q.trim());
      if (sug.hidden) sug.innerHTML = ''; else sug.innerHTML = proposedHtml(drawn);
    }
    if (list) list.innerHTML = listHtml(drawn);
  },
});

export const sheets = {
  'choose-place': (sheet) => {
    if (!own(sheet) || !state.snap) return '';
    const o = live.opts;
    const drawn = new Set();
    const typed = Boolean(live.q.trim());
    const done = o.doneButton ? `<div class="row wrap"><button type="button" class="btn pri" data-act="${PLACE_ACTS.done}">${esc(o.doneButton)}</button></div>` : '';
    return `${live.back ? backBtn('ch-back') : ''}<h2 class="h2">${esc(o.title || t('pick.title_put'))}</h2>
      ${o.note ? `<p class="sm mut">${esc(o.note)}</p>` : ''}
      ${done}
      <div id="ch-place-sugs" class="col" style="gap:6px"${typed ? ' hidden' : ''}>${typed ? '' : proposedHtml(drawn)}</div>
      <div class="row chplace-q">
        <label class="search grow">${icon('search')}<input id="ch-place-q" type="search" data-choose="place" data-nodirty autocomplete="off"
          aria-label="${esc(t('choose.place.search'))}" placeholder="${esc(t('pick.search'))}" value="${esc(live.q)}"></label>
        <button type="button" class="btn" data-act="${PLACE_ACTS.newBox}">${icon('plus')}${esc(t('pick.new_box'))}</button></div>
      <div id="ch-place-list" class="col" style="gap:6px">${listHtml(drawn)}</div>`;
  },
};

/* --- picking -------------------------------------------------------------------------- */

/** The window again, after the creator (saved or called off); `sel` = the box to unfold. */
function reopen(token, sel) {
  if (!live || live.token !== token) { state.sheet = null; return false; }
  if (sel !== undefined) { live.sel = sel; live.selAt = null; }
  live.sheet = {...live.sheet, sel: live.sel, rev: (live.sheet?.rev || 0) + 1};
  state.sheet = live.sheet;
  return true;
}

/** Bring the unfolded grid into view (a phone shows little of the window). */
function revealGrid() {
  setTimeout(() => document.getElementById('ch-place-grid')?.scrollIntoView({block: 'nearest', behavior: smooth()}), 0);
}

async function pickResult(result) {
  if (!result) return;
  rememberBox(result.box);
  await choose(result);
}

/** A tap on a box (a list row, or a proposed row: `at` = 'sug'): one with compartments
 * unfolds under that row (or folds again), any other is picked. */
async function tapBox(id, at = 'list') {
  await ensureLegend();
  if (!active()) return;
  const box = state.boxById.get(id);
  if (!box) return;
  // `cells: false` (sort mode): the box is the answer, its compartment comes later.
  if (hasCells(box) && live.opts.cells !== false) {
    const again = live.sel === id && selAt() === at;
    live.sel = again ? null : id;
    live.selAt = again ? null : at;
    live.sheet.sel = live.sel;
    chooserRedraw(live.token);
    if (live.sel != null) revealGrid();
    return;
  }
  await pickResult(placeResult(id));
}

/** A new box through the creator; back in the window it is unfolded, or picked at once. */
function newBox(name) {
  const token = live.token;
  openWizard({name, then: {
    back: () => { reopen(token); },
    done: async (id) => {
      if (!reopen(token)) return;
      rememberBox(id);
      await ensureLegend();
      if (hasCells(state.boxById.get(id))) {
        reopen(token, id);
        revealGrid();
        return;
      }
      await choose(placeResult(id, true));
    },
  }});
}

export function makeActions() {
  return {
    [PLACE_ACTS.box]: async (v) => {
      if (!active()) return false;
      await tapBox(Number(v));
      return false;
    },
    // A compartment: of the unfolded grid (data-v) or of a small box in a proposed row (data-cell).
    [PLACE_ACTS.cell]: async (v, el) => {
      if (!active()) return false;
      const id = Number(el?.dataset.cell || v);
      await pickResult(placeResult(live.opts.cells === false ? placeOf(id)?.box ?? id : id));
      return false;
    },
    [PLACE_ACTS.suggest]: async (v) => {
      if (!active()) return false;
      const s = suggestions()[Number(v)];
      if (!s) return false;
      if (s.kind === 'new') { newBox(s.name); return undefined; }
      if (s.cell != null) await pickResult(placeResult(s.cell));
      else await tapBox(s.box, 'sug');
      return false;
    },
    [PLACE_ACTS.whole]: async (v) => {
      if (!active()) return false;
      await pickResult(placeResult(Number(v)));
      return false;
    },
    [PLACE_ACTS.none]: async () => {
      if (!active()) return false;
      await choose({box: null, cell: null, code: '', created: false});
      return false;
    },
    [PLACE_ACTS.extra]: async (v) => {
      if (!active()) return false;
      await choose({box: null, cell: null, code: '', created: false, extra: Number(v)});
      return false;
    },
    [PLACE_ACTS.newBox]: () => {
      if (!active()) return false;
      newBox(live.q.trim());
      return undefined;
    },
    // Reshape the unfolded box; the window comes back with the new grid.
    [PLACE_ACTS.layout]: (v) => {
      if (!active()) return false;
      const token = live.token;
      const id = Number(v);
      openWizard({box: id, then: {back: () => { reopen(token); }, done: async () => { reopen(token, id); hooks.render(); }}});
      return undefined;
    },
    // The one primary button some callers ask for ("Close" after a bag was chosen).
    [PLACE_ACTS.done]: () => {
      if (!active()) return false;
      chooserBack();
      return undefined;
    },
    // The inline place cards of Add, Recovery and the part card (step 5).
    'ch-inline-pick': async (v, el) => {
      // the row and "Here" carry no compartment; a compartment of the small box does
      await inlinePick(v, el?.dataset?.cell ? el : null);
      return false;
    },
    'ch-inline-other': (v) => {
      const o = cards.get(String(v));
      if (!o) return false;
      openChooser('place', {...o});
      return undefined;
    },
  };
}

/** Open the window with box `sel` unfolded; a box without compartments is picked at
 * once (the card's "Put in X" of the assistant's proposal, Recovery's "Put away"). */
export async function openPlace(opts) {
  const token = openChooser('place', opts);
  if (opts.sel == null) return;
  await ensureLegend();
  if (!live || live.token !== token) return;
  const box = state.boxById.get(opts.sel);
  if (box && !hasCells(box)) await pickResult(placeResult(box.id));
}
