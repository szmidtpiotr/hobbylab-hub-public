/* The shared "pick an existing part" window (stage 4, P4.3; docs/okna-wyboru-hub2.md 3.3 and 2b).
 *
 * One search (`matchParts`), one list: a row is the part's thumbnail, name,
 * #id, P number, quantity and box; the whole row picks, the action label sits
 * on its right, the quiet #id button next to it opens the pop-up. A disabled
 * row shows a note ("already here") instead of the label. Typing redraws only
 * the list, so the field keeps its focus. No primary button: picking a row
 * is the action.
 *
 * A caller opens it with
 *   openChooser('part', {title, note?, actionLabel, exclude?, initial?, rowState?, extra?, foot?, q?, max?,
 *                         onPick: async ({part, q, extra?}) => out | null})
 *   embedChooser('part', {...})   // the caller draws `partFinder()` inside its own sheet
 * `initial()` gives the rows (or `{head, rows}`) shown while the field is empty;
 * `extra` is a list of `{label, tip?}` quiet buttons above the list (a pick of
 * one gives `{part: null, extra: index, q}`); `foot` is html under the list.
 */

import {backBtn, boxChip, esc, fold, icon, qtyChip, state, thumb} from './core.js';
import {t} from './i18n.js';
import {choose, defineChooser, isLive, live} from './choose.js';

const MAX = 8;

/** The one search of the inventory: words in the haystack, "#123" (or a bare
 * number) puts that part first, "P412" is a bag number, shorter names higher.
 * `exclude`: part ids left out. `min`: fewest characters (spaces do not count). */
export function matchParts(q, {exclude = [], min = 2} = {}) {
  const raw = String(q || '').trim();
  if (!state.snap || fold(raw).replace(/\s+/g, '').length < min) return [];
  const skip = new Set(exclude);
  const label = raw.toUpperCase();
  if (/^P\d+$/.test(label)) return state.snap.parts.filter((p) => !skip.has(p.id) && (p.lbl || []).includes(label));
  const tokens = fold(raw).split(/\s+/).filter(Boolean);
  const id = raw.match(/^#?(\d+)$/);
  const exact = id ? state.byId.get(Number(id[1])) : null;
  const first = exact && !skip.has(exact.id) ? exact : null;
  const rest = state.snap.parts
    .filter((p) => p !== first && !skip.has(p.id) && tokens.every((tok) => state.hay.get(p.id)?.[0].includes(tok)))
    .sort((a, b) => a.name.length - b.name.length);
  return first ? [first, ...rest] : rest;
}

const typedEnough = (q) => fold(q).replace(/\s+/g, '').length >= 2;

/** One row: [pick: thumbnail, name, P · quantity · box, label] [#id → the part's card;
 * a pop-up cannot open over a sheet, so the chip is a plain link]. */
function row(p, o) {
  const st = o.rowState?.(p) || {};
  const lbl = (p.lbl || [])[0];
  const boxes = p.locs.map((l) => state.boxById.get(l.box)?.code).filter(Boolean).slice(0, 2);
  const meta = `${lbl ? `<span class="chip pt">${esc(lbl)}</span>` : ''}${p.q.k === 'none' ? '' : qtyChip(p.q, p.low)}${boxes.map((b) => boxChip(b)).join('')}`;
  const right = st.disabled
    ? `<span class="sm mut chact">${esc(st.note || '')}</span>`
    : `<span class="chact">${esc(o.actionLabel || t('choose.part.pick'))}</span>`;
  return `<div class="chprow${st.disabled ? ' off' : ''}">
    <button type="button" class="pick chpart" data-act="ch-part-pick" data-v="${p.id}" data-chrow${st.disabled ? ' disabled' : ''}>${thumb(p.thumb, 'sm')}
      <span class="col grow" style="gap:2px;min-width:0"><b class="clamp1">${esc(p.name)}</b><span class="meta">${meta}</span></span>${right}</button>
    <a class="chip no pq" href="#/part/${p.id}" title="${esc(t('manual.open_card'))}" aria-label="${esc(t('manual.open_card'))} #${p.id}">#${p.id}</a></div>`;
}

function rowsHtml(list, o) {
  const max = o.max || MAX;
  return list.slice(0, max).map((p) => row(p, o)).join('')
    + (list.length > max ? `<p class="sm mut">${esc(t('boxes.find_more', {n: list.length - max}))}</p>` : '');
}

/** What the list shows for the text typed now. */
function listHtml() {
  const o = live.opts;
  if (typedEnough(live.q)) {
    const hits = matchParts(live.q, {exclude: o.exclude || []});
    return hits.length ? rowsHtml(hits, o) : `<p class="sm mut">${esc(t('boxes.find_none'))}</p>`;
  }
  const start = o.initial?.();
  const rows = Array.isArray(start) ? start : start?.rows;
  if (!rows?.length) return o.initial ? '' : `<p class="sm mut">${esc(t('inside.find_hint'))}</p>`;
  return `${start.head ? `<span class="lbl">${esc(start.head)}</span>` : ''}${rowsHtml(rows, o)}`;
}

/** The finder itself (field, extra rows, list, foot) — the body of the window,
 * and of a caller's own sheet when embedded. */
export function partFinder() {
  if (!live || live.kind !== 'part') return '';
  const o = live.opts;
  const extra = (o.extra || []).map((x, i) => `<button type="button" class="btn quiet" data-act="ch-part-extra" data-v="${i}"${x.tip ? ` data-tip="${esc(x.tip)}"` : ''} data-chrow>${esc(x.label)}</button>`).join('');
  return `<input class="inp" id="ch-part-q" type="search" data-choose="part" data-nodirty autocomplete="off"
      aria-label="${esc(t('choose.part.search'))}" placeholder="${esc(t('boxes.find_ph'))}" value="${esc(live.q)}">
    ${extra ? `<div class="row wrap">${extra}</div>` : ''}
    <div id="ch-part-list" class="col chparts" style="gap:6px">${listHtml()}</div>
    ${o.foot ? `<div class="sm">${o.foot}</div>` : ''}`;
}

defineChooser('part', {
  open: (req) => { if (req.opts.q) req.q = req.opts.q; },
  // The search redraws the list only: the field keeps its focus and caret.
  input: (el) => {
    live.q = el.value;
    const list = document.getElementById('ch-part-list');
    if (list) list.innerHTML = listHtml();
  },
});

const own = (sheet) => isLive(sheet) && live.sheet?.kind === sheet.kind;

export const sheets = {
  'choose-part': (sheet) => {
    if (!own(sheet)) return '';
    const o = live.opts;
    return `${live.back ? backBtn('ch-back') : ''}<h2 class="h2">${esc(o.title || t('choose.part.title'))}</h2>
      ${o.note ? `<p class="sm mut">${esc(o.note)}</p>` : ''}
      ${partFinder()}`;
  },
};

/** A row of the embedded finder or of the window on screen. */
const active = () => Boolean(live) && live.kind === 'part' && (live.embedded || isLive());

export function makeActions() {
  return {
    'ch-part-pick': async (v) => {
      if (!active()) return false;
      const part = state.byId.get(Number(v));
      if (part) await choose({part, q: live.q});
      return false;
    },
    'ch-part-extra': async (v) => {
      if (!active()) return false;
      await choose({part: null, extra: Number(v), q: live.q});
      return false;
    },
  };
}
