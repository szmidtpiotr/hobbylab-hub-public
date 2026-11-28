/* Things inside things (ADR-044, stage 15): the "Inside" section of a card.
 *
 * A thing (a drone, a printer, a synth) holds other things: parts mounted in
 * it, each with a card of its own, and plain lines of text for what has none.
 * Mounting and taking out move stock, so the history can take them back.
 * From the other side, a part's own card can be mounted into a thing.
 */

import {esc, fold, guarded, hooks, icon, replaceRow, sections, send, state, thumb, undoToast} from './core.js';
import {number, t} from './i18n.js';
import {openBoxPicker, pickers} from './boxes.js';

const MAX_HITS = 8;
// What is typed in the finder, kept across redraws; it belongs to one sheet.
const finder = {key: '', text: ''};

const amountOf = (n) => (n == null ? '' : `×${number(n)}`);

/** After a write: swap the list rows it touched and read the open card again. */
async function done(out, message) {
  if (!out) return null;
  for (const row of out.rows || []) replaceRow(row);
  state.sheet = null;
  if (state.card) await hooks.reloadCard?.(state.card.id);
  if (message) undoToast(message, out);
  return out;
}

/** The section on a card. A plain part with nothing inside shows no section —
 * "Put things inside" is offered among the card's actions instead. */
export function insideSection(card) {
  const ins = card.inside || {parts: [], lines: []};
  const n = ins.parts.length + ins.lines.length;
  const first = sections()[0]?.id;
  // Parts and tools show the section only when something is inside already.
  if (!n && (!card.section || card.section.id === first || card.section.mode === 'capability')) return '';
  const parts = ins.parts.map((p) => {
    const row = state.byId.get(p.part);
    return `<div class="irow">${thumb(row?.thumb, 'sm')}
      <a class="nm grow" href="#/part/${p.part}" data-act="peek-full">${esc(p.name)}</a>
      <span class="qn">${esc(amountOf(p.n))}</span>
      <button class="btn ghost" data-act="inside-out" data-v="${p.id}">${icon('close')}${esc(t('inside.take_out'))}</button></div>`;
  }).join('');
  const lines = ins.lines.map((l) => `<div class="irow line"><span class="nm grow">${esc(l.text)}</span><span class="qn">${esc(amountOf(l.n))}</span>
      <button class="btn ghost" data-act="inside-promote" data-v="${l.id}" data-tip="${esc(t('inside.promote_tip'))}">${icon('plus')}${esc(t('inside.promote'))}</button>
      <button class="btn quiet icon" data-act="inside-line-del" data-v="${l.id}" aria-label="${esc(t('inside.line_remove'))}">${icon('trash')}</button></div>`).join('');
  return `<section class="card col inside" data-k="inside"><span class="lbl">${esc(n ? t('inside.title_n', {n}) : t('inside.title'))}</span>
    ${n ? `<div class="col" style="gap:0">${parts}${lines}</div>` : `<p class="sm mut">${esc(t('inside.empty'))}</p>`}
    <div class="row wrap"><button class="btn" data-act="inside-add">${icon('plus')}${esc(t('inside.add'))}</button></div></section>`;
}

/** "Mount in…" on a part's own card: offered when it has free pieces. */
export const canMount = (card) => (card.stock || []).some((s) => s.host == null);

/* --- the finder: which part (to put inside, or to mount into) ------------- */

function finderHits(value, sheet) {
  const card = state.card;
  if (!card) return '';
  const tokens = fold(value).split(/\s+/).filter(Boolean);
  if (fold(value).replace(/\s+/g, '').length < 2) return `<p class="sm mut">${esc(t('inside.find_hint'))}</p>`;
  const id = value.trim().match(/^#?(\d+)$/);
  const exact = id ? state.byId.get(Number(id[1])) : null;
  let hits = state.snap.parts.filter((p) => p.id !== card.id && p !== exact
    && tokens.every((tok) => state.hay.get(p.id)?.[0].includes(tok))).sort((a, b) => a.name.length - b.name.length);
  if (exact && exact.id !== card.id) hits = [exact, ...hits];
  if (!hits.length) return `<p class="sm mut">${esc(t('boxes.find_none'))}</p>`;
  const act = sheet.kind === 'inside-into' ? 'inside-into-pick' : 'inside-pick';
  return hits.slice(0, MAX_HITS).map((p) => `<button class="pick" data-act="${act}" data-v="${p.id}">${thumb(p.thumb, 'sm')}
      <span class="col grow" style="gap:0;min-width:0"><b class="clamp1">${esc(p.name)}</b>
        <span class="sm mut">#${p.id}${(p.lbl || []).length ? ` · ${esc(p.lbl[0])}` : ''}${p.q.n != null ? ` · ×${number(p.q.n)}` : ''}</span></span>${icon('next')}</button>`).join('')
    + (hits.length > MAX_HITS ? `<p class="sm mut">${esc(t('boxes.find_more', {n: hits.length - MAX_HITS}))}</p>` : '');
}

export function onInsideFind(value) {
  finder.key = `${state.sheet?.kind}:${state.card?.id}`;
  finder.text = value;
  const host = document.getElementById('inside-find-hits');
  if (host && state.sheet) host.innerHTML = finderHits(value, state.sheet);
}

const finderText = (sheet) => (finder.key === `${sheet.kind}:${state.card?.id}` ? finder.text : '');

function finderBlock(sheet) {
  return `<input class="inp" id="inside-find" type="search" autocomplete="off" placeholder="${esc(t('boxes.find_ph'))}" value="${esc(finderText(sheet))}">
    <div id="inside-find-hits" class="col picks" style="gap:6px">${finderHits(finderText(sheet), sheet)}</div>`;
}

/** How many pieces: asked only when the entry is counted and holds more than one. */
function amountField(max, value) {
  if (!(max > 1)) return '';
  return `<label class="fld"><span>${esc(t('inside.how_many', {n: number(max)}))}</span>
    <input class="inp num" name="amount" type="number" min="1" max="${max}" step="1" inputmode="numeric" value="${value ?? max}"></label>`;
}

/** Free counted pieces of a part, from its list row (boxes and loose). */
function freePieces(row) {
  if (!row || row.q.k !== 'exact') return null;
  const mounted = (row.in || []).reduce((sum, h) => sum + (Number(h.n) || 0), 0);
  return Math.max(0, Number(row.q.n) - mounted);
}

export const sheets = {
  // Step 1: a part from the inventory, or a plain line of text.
  'inside-add': (sheet) => `<h2 class="h2">${esc(t('inside.add_title', {name: state.card.name}))}</h2>
      <span class="lbl">${esc(t('inside.add_part'))}</span>
      ${finderBlock(sheet)}
      <span class="lbl">${esc(t('inside.add_line'))}</span>
      <form class="col form" data-form="inside-line">
        <div class="row wrap"><input class="inp grow" name="text" maxlength="200" required placeholder="${esc(t('inside.line_ph'))}" autocomplete="off">
          <input class="inp num small" name="amount" type="number" min="1" step="1" value="1" aria-label="${esc(t('card.quantity'))}">
          <button class="btn" type="submit">${icon('plus')}${esc(t('inside.line_add'))}</button></div>
        <p class="sm mut">${esc(t('inside.line_hint'))}</p></form>
      <div class="row wrap end"><button class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button></div>`,
  // Step 2: how many pieces of the chosen part go in.
  'inside-amount': (sheet) => {
    const part = state.byId.get(sheet.part);
    const host = state.byId.get(sheet.host);
    if (!part || !host) return '';
    const free = freePieces(part);
    return `<h2 class="h2">${esc(t('inside.amount_title', {host: host.name}))}</h2>
      <div class="row" style="gap:10px">${thumb(part.thumb)}<span class="col grow" style="gap:0"><b>${esc(part.name)}</b><span class="sm mut">#${part.id}</span></span></div>
      <form class="col form" data-form="inside-mount">
        ${amountField(free, sheet.amount ?? 1)}
        ${free === 0 ? `<p class="sm mut">${esc(t('inside.none_free'))}</p>` : ''}
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit"${free === 0 ? ' disabled' : ''}>${icon('check')}${esc(t('inside.mount_go'))}</button></div></form>`;
  },
  // From a part's own card: which thing it goes into.
  'inside-into': (sheet) => `<h2 class="h2">${esc(t('inside.into_title', {name: state.card.name}))}</h2>
      <p class="sm mut">${esc(t('inside.into_hint'))}</p>
      ${finderBlock(sheet)}
      <div class="row wrap end"><button class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button></div>`,
  // Taking out: how many, and where to.
  'inside-out': (sheet) => `<h2 class="h2">${esc(t('inside.out_title', {name: sheet.name}))}</h2>
      <form class="col form" data-form="inside-out">
        ${amountField(sheet.n, sheet.n)}
        <p class="sm mut">${esc(t('inside.out_hint'))}</p>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn" type="submit" name="to" value="loose">${esc(t('inside.out_loose'))}</button>
          <button class="btn pri" type="submit" name="to" value="box">${icon('box')}${esc(t('inside.out_box'))}</button></div></form>`,
  // A plain line gets a card of its own.
  'inside-promote': (sheet) => {
    const paths = state.snap.categories.map((c) => {
      const names = [];
      for (let cat = c; cat; cat = state.catById.get(cat.parent)) names.unshift(cat.name);
      return [c.id, names.join(' › ')];
    }).sort((a, b) => a[1].localeCompare(b[1]));
    return `<h2 class="h2">${esc(t('inside.promote_title'))}</h2>
      <p class="sm mut">${esc(t('inside.promote_hint'))}</p>
      <form class="col form" data-form="inside-promote">
        <label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="name" maxlength="200" required value="${esc(sheet.text)}"></label>
        <label class="fld"><span>${esc(t('field.category'))}</span><select class="inp" name="category" required>
          ${paths.map(([id, name]) => `<option value="${id}"${id === state.card.cat ? ' selected' : ''}>${esc(name)}</option>`).join('')}</select></label>
        <label class="row"><input type="checkbox" name="keep" checked> ${esc(t('inside.promote_keep', {name: state.card.name}))}</label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${icon('check')}${esc(t('inside.promote_go'))}</button></div></form>`;
  },
};

async function mount(part, host, amount) {
  const body = {part};
  if (amount) body.amount = amount;
  const out = await guarded(() => send('POST', `/api/hub/parts/${host}/inside`, body));
  return done(out, t('inside.mounted', {name: state.byId.get(host)?.name || ''}));
}

async function takeOut(stock, box, amount) {
  const body = {box: box ?? null};
  if (amount) body.amount = amount;
  const out = await guarded(() => send('POST', `/api/hub/inside/stock/${stock}/take-out`, body));
  const code = box != null ? state.boxById.get(box)?.code : '';
  return done(out, code ? t('inside.taken_to', {code}) : t('inside.taken'));
}

pickers['inside-out'] = async (boxId, sheet) => { await takeOut(sheet.stock, boxId, sheet.amount); };

export const forms = {
  'inside-line': async (data) => {
    const out = await guarded(() => send('POST', `/api/hub/parts/${state.card.id}/inside`,
      {text: String(data.get('text') || '').trim(), amount: Number(data.get('amount')) || 1}));
    await done(out, t('inside.line_added'));
  },
  'inside-mount': async (data) => {
    const {part, host} = state.sheet;
    await mount(part, host, Number(data.get('amount')) || null);
  },
  'inside-out': async (data, form, event) => {
    const {stock, n} = state.sheet;
    const asked = Number(data.get('amount')) || null;
    const amount = asked && n && asked < n ? asked : null;
    const to = event?.submitter?.value || 'box';
    if (to === 'loose') { await takeOut(stock, null, amount); return; }
    openBoxPicker({purpose: 'inside-out', stock, amount});
  },
  'inside-promote': async (data) => {
    const out = await guarded(() => send('POST', `/api/hub/inside/lines/${state.sheet.line}/promote`,
      {category: Number(data.get('category')), name: String(data.get('name') || '').trim(), keep_inside: data.get('keep') === 'on'}));
    await done(out, t('inside.promoted'));
  },
};

export const actions = {
  'inside-add': () => { finder.key = ''; state.sheet = {kind: 'inside-add'}; },
  'inside-into': () => { finder.key = ''; state.sheet = {kind: 'inside-into'}; },
  // A part chosen to go into the open thing.
  'inside-pick': async (v) => {
    const part = state.byId.get(Number(v));
    const free = freePieces(part);
    if (free != null && free > 1) { state.sheet = {kind: 'inside-amount', part: part.id, host: state.card.id}; return; }
    if (free === 0 && part.q.k === 'exact' && Number(part.q.n) > 0) { state.sheet = {kind: 'inside-amount', part: part.id, host: state.card.id}; return; }
    await mount(part.id, state.card.id, null);
  },
  // A thing chosen for the open part to go into.
  'inside-into-pick': async (v) => {
    const part = state.card.row;
    const free = freePieces(part);
    if (free != null && free > 1) { state.sheet = {kind: 'inside-amount', part: part.id, host: Number(v)}; return; }
    await mount(part.id, Number(v), null);
  },
  'inside-out': (v) => {
    const entry = (state.card.inside?.parts || []).find((p) => p.id === Number(v))
      || (state.card.stock || []).filter((s) => s.host != null).map((s) => ({id: s.id, name: state.card.name, n: s.q.k === 'exact' ? s.q.n : null})).find((p) => p.id === Number(v));
    if (!entry) return;
    state.sheet = {kind: 'inside-out', stock: entry.id, n: entry.n, name: entry.name};
  },
  'inside-promote': (v) => {
    const line = (state.card.inside?.lines || []).find((l) => l.id === Number(v));
    if (line) state.sheet = {kind: 'inside-promote', line: line.id, text: line.text};
  },
  'inside-line-del': async (v) => {
    const out = await guarded(() => send('DELETE', `/api/hub/inside/lines/${Number(v)}`));
    await done(out, t('inside.line_removed'));
  },
};
