/* The box creator (ADR-037): rows x columns, then walls to take out.
 *
 * Step "size" asks for the name (a new box) and, every time, the number of
 * rows and columns. Step "grid" shows the grid; a tap on the wall between two
 * compartments removes it (merges them) as long as the result is a rectangle,
 * a tap on a removed wall splits that compartment back into single cells. A
 * compartment is numbered by its first cell, so merging never renumbers the
 * rest. Opened from "put away → other box", the saved grid becomes step
 * "choose": tap the compartment the piece goes into.
 */

import {esc, getJson, guarded, icon, replaceBoxes, send, state, toast} from './core.js';
import {t} from './i18n.js';
import {recoveryBoxChosen} from './recovery.js';

const MAX_SIDE = 20;
let wiz = null;
let rev = 0;
// The sheet is redrawn only when `state.sheet` changes: every step and every
// wall bumps the revision.
const touch = () => { state.sheet = {kind: 'box-wizard', rev: (rev += 1)}; };

/** Open the creator: `{box}` reshapes a box, `{parent, then}` makes a new one. */
export function openWizard({box = null, parent = null, name = '', then = null} = {}) {
  const current = box != null ? state.boxById.get(box) : null;
  const layout = current?.layout;
  wiz = {
    box, parent, then,
    name: current ? current.name : name,
    rows: layout?.rows || '', cols: layout?.cols || '',
    groups: null, step: 'size', result: null,
  };
  if (layout) wiz.groups = groupsFrom(layout);
  touch();
  if (!codes) {
    // The box letters (M, D, K…) from the settings: the name field suggests the next free number.
    getJson('/api/settings/inventory').then((d) => { codes = d.box_codes || []; drawCodes(); }).catch(() => { codes = []; });
  }
}

/* --- next free box number (owner, 2026-11-21) -------------------------------- */

let codes = null; // [{code, text}] — the legend of box letters

/** "D14" for the letter D: one past the highest number in use among all boxes. */
function nextCode(letters) {
  const re = new RegExp(`^${letters}(\\d+)$`, 'i');
  let top = 0;
  for (const b of state.snap?.boxes || []) {
    const m = re.exec(String(b.code || '').split('/').pop());
    if (m) top = Math.max(top, Number(m[1]));
  }
  return `${letters}${String(top + 1).padStart(2, '0')}`;
}

/** The typed name split into a leading box code (or its first letters) and the rest. */
function splitName(value) {
  const m = /^\s*([A-Za-z]{1,3})(\d*)(?=\s|$)\s*(.*)$/.exec(value);
  const known = m && (codes || []).some((c) => c.code.toLowerCase().startsWith(m[1].toLowerCase()));
  return known ? {typed: m[1].toUpperCase(), rest: m[3]} : {typed: '', rest: value.trim()};
}

/** Chips under the name: every box letter with its next free number; typing
 * "D" narrows them to the letters that start with it. */
function codeChips(value) {
  if (!codes?.length) return '';
  const {typed} = splitName(value);
  const list = codes.filter((c) => !typed || c.code.startsWith(typed));
  return list.map((c) => `<button type="button" class="chip-btn" data-act="wiz-code" data-v="${esc(nextCode(c.code))}" title="${esc(c.text || '')}"><b>${esc(nextCode(c.code))}</b>${typed ? ` · ${esc(c.text || '')}` : ''}</button>`).join('');
}

function drawCodes() {
  const input = document.getElementById('wiz-name');
  const host = document.getElementById('wiz-codes');
  if (input && host) host.innerHTML = codeChips(input.value);
}

document.addEventListener('input', (event) => { if (event.target.id === 'wiz-name') drawCodes(); });

function groupsFrom(layout) {
  const g = new Array(layout.rows * layout.cols).fill(0);
  for (const cell of layout.cells || []) {
    for (let r = cell.r; r < cell.r + (cell.h || 1); r += 1) {
      for (let c = cell.c; c < cell.c + (cell.w || 1); c += 1) g[r * layout.cols + c] = cell.n;
    }
  }
  return g.every((x) => x) ? g : null;
}

const singles = () => Array.from({length: wiz.rows * wiz.cols}, (_, i) => i + 1);
const at = (r, c) => wiz.groups[r * wiz.cols + c];

/** The group's cells as a rectangle, or null when it is not one. */
function rect(ids) {
  const cells = [];
  wiz.groups.forEach((g, i) => { if (ids.has(g)) cells.push([Math.floor(i / wiz.cols), i % wiz.cols]); });
  const r0 = Math.min(...cells.map((x) => x[0])); const r1 = Math.max(...cells.map((x) => x[0]));
  const c0 = Math.min(...cells.map((x) => x[1])); const c1 = Math.max(...cells.map((x) => x[1]));
  const ok = (r1 - r0 + 1) * (c1 - c0 + 1) === cells.length;
  return ok ? {r: r0, c: c0, h: r1 - r0 + 1, w: c1 - c0 + 1} : null;
}

function cellsPayload() {
  return [...new Set(wiz.groups)].map((g) => rect(new Set([g])));
}

function toggleWall(dir, r, c) {
  const a = at(r, c);
  const b = dir === 'v' ? at(r, c + 1) : at(r + 1, c);
  if (a !== b) {
    const merged = rect(new Set([a, b]));
    if (!merged) { toast(t('wiz.rect_only'), true); return; }
    const keep = merged.r * wiz.cols + merged.c + 1;
    wiz.groups = wiz.groups.map((g) => (g === a || g === b ? keep : g));
  } else {
    // A removed wall: the compartment falls apart into single cells.
    wiz.groups = wiz.groups.map((g, i) => (g === a ? i + 1 : g));
  }
}

/* --- drawing --------------------------------------------------------------- */

function gridHtml(choose = null) {
  const {rows, cols} = wiz;
  const tracks = (n) => Array.from({length: n}, (_, i) => (i ? '12px 1fr' : '1fr')).join(' ');
  const parts = [];
  const seen = new Set();
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      const g = at(r, c);
      const first = !seen.has(g);
      seen.add(g);
      const box = first ? rect(new Set([g])) : null;
      if (box) {
        const area = `grid-row:${2 * box.r + 1} / span ${2 * box.h - 1};grid-column:${2 * box.c + 1} / span ${2 * box.w - 1}`;
        const n = String(box.r * cols + box.c + 1).padStart(2, '0');
        parts.push(choose
          ? `<button class="wz-cell pick" style="${area}" data-act="wiz-choose" data-v="${choose[Number(n)] ?? ''}">${n}</button>`
          : `<span class="wz-cell" style="${area}">${n}</span>`);
      }
      if (choose) continue;
      if (c + 1 < cols) {
        const gone = at(r, c + 1) === g;
        parts.push(`<button class="wz-wall v${gone ? ' gone' : ''}" style="grid-row:${2 * r + 1};grid-column:${2 * c + 2}" data-act="wiz-wall" data-v="v,${r},${c}" aria-label="${esc(t(gone ? 'wiz.wall_put' : 'wiz.wall_take'))}"></button>`);
      }
      if (r + 1 < rows) {
        const gone = at(r + 1, c) === g;
        parts.push(`<button class="wz-wall h${gone ? ' gone' : ''}" style="grid-row:${2 * r + 2};grid-column:${2 * c + 1}" data-act="wiz-wall" data-v="h,${r},${c}" aria-label="${esc(t(gone ? 'wiz.wall_put' : 'wiz.wall_take'))}"></button>`);
      }
    }
  }
  return `<div class="wz-grid${choose ? ' choose' : ''}" style="grid-template-columns:${tracks(cols)};grid-template-rows:${tracks(rows).replaceAll('1fr', 'minmax(40px,1fr)')}">${parts.join('')}</div>`;
}

export const sheets = {
  'box-wizard': () => {
    if (!wiz) return '';
    const title = esc(t(wiz.box != null ? 'wiz.title_edit' : 'wiz.title_new'));
    if (wiz.step === 'size') {
      return `<h2 class="h2">${title}</h2>
        <form class="col form" data-form="wiz-size">
          ${wiz.box == null ? `<label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="name" id="wiz-name" value="${esc(wiz.name)}" required maxlength="80" autocomplete="off"></label>
            <div class="col" style="gap:6px"><span class="sm mut">${esc(t('wiz.code_hint'))}</span><div class="row wrap" id="wiz-codes" style="gap:6px">${codeChips(wiz.name)}</div></div>` : `<p class="mut">${esc(wiz.name)}</p>`}
          <p class="sm mut">${esc(t('wiz.size_hint'))}</p>
          <div class="row wrap">
            <label class="fld"><span>${esc(t('wiz.rows'))}</span><input class="inp num" name="rows" type="number" min="1" max="${MAX_SIDE}" value="${esc(String(wiz.rows))}" required></label>
            <label class="fld"><span>${esc(t('wiz.cols'))}</span><input class="inp num" name="cols" type="number" min="1" max="${MAX_SIDE}" value="${esc(String(wiz.cols))}" required></label>
          </div>
          <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
            <button class="btn pri" type="submit">${esc(t('wiz.next'))}</button></div>
        </form>`;
    }
    if (wiz.step === 'grid') {
      const n = new Set(wiz.groups).size;
      return `<h2 class="h2">${title}</h2>
        <p class="sm mut">${esc(t('wiz.grid_hint'))}</p>
        ${gridHtml()}
        <p class="sm">${esc(t('wiz.count', {n}))}</p>
        <div class="row wrap end">
          <button class="btn ghost" data-act="wiz-back">${icon('back')}${esc(t('wiz.back'))}</button>
          <button class="btn" data-act="wiz-reset">${esc(t('wiz.reset'))}</button>
          <button class="btn pri" data-act="wiz-save">${icon('check')}${esc(t('wiz.save'))}</button></div>`;
    }
    // step 'choose': where the piece goes, in the box just made
    return `<h2 class="h2">${esc(t('wiz.choose_title', {name: wiz.name}))}</h2>
      <p class="sm mut">${esc(t('wiz.choose_hint'))}</p>
      ${wiz.result.compartments && Object.keys(wiz.result.compartments).length ? gridHtml(wiz.result.compartments) : ''}
      <div class="row wrap end"><button class="btn" data-act="wiz-choose" data-v="${wiz.result.box}">${esc(t('wiz.whole_box'))}</button></div>`;
  },
};

export const forms = {
  'wiz-size': (data) => {
    const rows = Number(data.get('rows'));
    const cols = Number(data.get('cols'));
    if (!(rows >= 1 && rows <= MAX_SIDE && cols >= 1 && cols <= MAX_SIDE)) return;
    if (data.has('name')) wiz.name = String(data.get('name') || '').trim();
    if (rows !== wiz.rows || cols !== wiz.cols || !wiz.groups) {
      wiz.rows = rows;
      wiz.cols = cols;
      wiz.groups = singles();
    }
    wiz.step = 'grid';
    touch();
  },
};

async function save() {
  const body = {rows: wiz.rows, cols: wiz.cols, cells: cellsPayload()};
  if (wiz.box != null) body.box = wiz.box;
  else Object.assign(body, {parent: wiz.parent, name: wiz.name});
  const out = await guarded(() => send('POST', '/api/hub/boxes/layout', body), t('card.saved'));
  if (!out) return;
  replaceBoxes(out.boxes);
  // Made from a box picker: go back to what the picker was for.
  if (typeof wiz.then?.done === 'function') {
    const done = wiz.then.done;
    wiz = null;
    state.sheet = null;
    await done(out.box);
    return;
  }
  if (wiz.then?.purpose === 'recovery') {
    wiz.result = out;
    wiz.step = 'choose';
    touch();
    return;
  }
  state.sheet = null;
  wiz = null;
  location.hash = `#/box/${out.box}`;
}

export function makeActions() {
  return {
    'wiz-wall': (v) => {
      const [dir, r, c] = v.split(',');
      toggleWall(dir, Number(r), Number(c));
      touch();
    },
    // The chosen code goes in front of the name; the form is not redrawn,
    // so rows and columns typed so far stay.
    'wiz-code': (v) => {
      const input = document.getElementById('wiz-name');
      if (!input) return false;
      const {rest} = splitName(input.value);
      input.value = `${v} ${rest}`.trimEnd() + (rest ? '' : ' ');
      input.focus();
      drawCodes();
      return false;
    },
    'wiz-back': () => { wiz.step = 'size'; touch(); },
    'wiz-reset': () => { wiz.groups = singles(); touch(); },
    'wiz-save': async () => { await save(); },
    'wiz-choose': (v) => {
      if (!v) return false;
      recoveryBoxChosen(Number(v));
      wiz = null;
      return undefined;
    },
    'box-wizard': (v, el) => {
      openWizard(v ? {box: Number(v)} : {parent: el.dataset.parent ? Number(el.dataset.parent) : null});
    },
    'box-wizard-rec': () => { openWizard({then: {purpose: 'recovery'}}); },
  };
}
