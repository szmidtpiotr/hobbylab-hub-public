/* A photo of a whole box with compartments (P8.11, docs/zdjecie-pudelka-hub2.md section 5).
 *
 * The person says "this is a photo of the whole box M19": the hub cuts the photo into one piece
 * per compartment by the box's grid, and the assistant gives one proposal per non-empty compartment.
 * Here: the choice of the box (the shared place window, only boxes with a grid), the corner editor
 * (the photo with four draggable handles and the grid drawn over it by the same homography as the
 * server), the cut preview, and the state shown in the queue and in the item window.
 *
 * The corners are fractions of the DISPLAYED photo (the image from `photo_url` is already turned
 * upright by EXIF): 1 = top-left corner of compartment 01, then clockwise on the photo.
 */

import {backBtn, esc, getJson, hooks, icon, send, state, toast, undoLocal} from './core.js';
import {t} from './i18n.js';
import {itemOf, loadAdd} from './add.js';
import {cellsOf} from './boxes.js';
import {openChooser} from './choose.js';
import {animateNext} from './fx.js';
import {queuePhotos} from './outbox-hub.js';

/** A box the mode can be set for: a real grid (more than one compartment). */
export const hasGrid = (box) => cellsOf(box).length > 1;

/** Rows and columns of a box's grid. */
const sizeOf = (box) => ({rows: Math.max(...box.layout.cells.map((c) => c.r + c.h)), cols: box.layout.cols ?? Math.max(...box.layout.cells.map((c) => c.c + c.w))});

const LIMIT = 0.04; // a handle may leave the frame a little (the server accepts -0.05 … 1.05)

/** The box state per queue item (`GET /api/intake/{id}/box`), with the stamp it was read for. */
const info = new Map();
/** The editor: {iid, st, corners, dirty, err, busy} (one at a time). */
export const wb = {cur: null};

const labelOf = (st) => t('wb.label', {code: st.box?.code || '', rows: st.rows, cols: st.cols});
const stampOf = (item) => JSON.stringify([item.whole_box, item.status, item.recognize_requested_at || '']);

/* --- the same homography as the server (square to quad, Heckbert) --------------------------- */

export function squareToQuad([[x0, y0], [x1, y1], [x2, y2], [x3, y3]]) {
  const dx1 = x1 - x2, dx2 = x3 - x2, dy1 = y1 - y2, dy2 = y3 - y2;
  const sx = x0 - x1 + x2 - x3, sy = y0 - y1 + y2 - y3;
  const den = dx1 * dy2 - dx2 * dy1;
  const g = (sx * dy2 - dx2 * sy) / den, h = (dx1 * sy - sx * dy1) / den;
  const a = x1 - x0 + g * x1, b = x3 - x0 + h * x3, d = y1 - y0 + g * y1, e = y3 - y0 + h * y3;
  return (u, v) => { const w = g * u + h * v + 1; return [(a * u + b * v + x0) / w, (d * u + e * v + y0) / w]; };
}

/** The compartments as polygons on the photo and the centre of each, in fractions of the photo. */
function gridShapes(st, corners) {
  const map = squareToQuad(corners);
  const polys = [];
  const centres = [];
  for (const cell of st.cells) {
    const u0 = cell.c / st.cols, u1 = (cell.c + cell.w) / st.cols, v0 = cell.r / st.rows, v1 = (cell.r + cell.h) / st.rows;
    const pts = [map(u0, v0), map(u1, v0), map(u1, v1), map(u0, v1)];
    if (pts.some((p) => !Number.isFinite(p[0]) || !Number.isFinite(p[1]))) continue;
    polys.push(pts.map((p) => `${p[0].toFixed(5)},${p[1].toFixed(5)}`).join(' '));
    centres.push({code: cell.code, at: map((u0 + u1) / 2, (v0 + v1) / 2)});
  }
  return {polys, centres};
}

/* --- state ----------------------------------------------------------------------------------- */

function redraw() {
  const host = document.getElementById('sheet');
  if (host) host.dataset.kind = '';
  hooks.render();
}

async function readState(iid) {
  try { return {st: await getJson(`/api/intake/${iid}/box`), err: ''}; } catch (error) { return {st: null, err: error.message}; }
}

/** The state of an item for the item window: read once per change of the item, drawn when it arrives. */
function ensureInfo(item) {
  const stamp = stampOf(item);
  const have = info.get(item.id);
  if (have && have.stamp === stamp) return have;
  if (have?.loading === stamp) return have;
  const entry = {...(have || {}), stamp, loading: stamp};
  info.set(item.id, entry);
  readState(item.id).then(({st, err}) => {
    const cur = info.get(item.id);
    if (!cur || cur.stamp !== stamp) return;
    info.set(item.id, {stamp, st, err, loading: ''});
    if (state.sheet?.kind === 'thing' && state.sheet.iid === item.id) redraw();
  });
  return entry;
}

const forget = (iid) => info.delete(iid);

async function afterChange(iid) {
  forget(iid);
  await loadAdd();
}

/* --- choosing the box -------------------------------------------------------------------------- */

/** The shared place window limited to boxes with a grid; a tap on a box picks it (no compartments). */
function pickBox(onPick) {
  openChooser('place', {
    mode: 'hint', title: t('wb.pick_title'), note: t('wb.pick_note'), cells: false, none: false,
    only: hasGrid, onPick,
  });
}

/** "Photo of a whole box…" on Add: the box first, then the camera or a file; the photo goes with `whole_box`. */
export function addWholeBoxPhoto() {
  pickBox(async (r) => {
    const box = state.boxById.get(r.box);
    const label = box && hasGrid(box) ? t('wb.label', {code: box.code, ...sizeOf(box)}) : t('wb.title');
    openChooser('photo', {
      title: label,
      onPick: async ({files}) => {
        queuePhotos(files, null, r.box);
        return true;
      },
    });
    return true;
  });
}

/** "This is a photo of a whole box…" in the item window: the box, then the corner editor. */
function setForItem(iid) {
  pickBox(async (r) => {
    const st = await send('PUT', `/api/intake/${iid}/box`, {box: r.box});
    forget(iid);
    openEditor(iid, st);
    await loadAdd();
    return st;
  });
}

/** A photo that arrived as a whole-box photo: say if the mode did not take, else open the editor. */
hooks.wholeBoxSent = (item) => {
  if (item.whole_box_error) { toast(t('wb.error_set', {error: item.whole_box_error}), true); return; }
  if (item.whole_box) openEditor(item.id);
};

/* --- the editor -------------------------------------------------------------------------------- */

export async function openEditor(iid, st = null, view = 'edit') {
  wb.cur = {iid, st, corners: st ? st.corners.map((p) => [...p]) : null, dirty: false, err: st ? '' : '', busy: false, loading: !st};
  state.sheet = {kind: 'whole-box', iid, view};
  if (!st) {
    const got = await readState(iid);
    if (wb.cur?.iid !== iid) return;
    wb.cur.loading = false;
    wb.cur.st = got.st;
    wb.cur.err = got.err;
    wb.cur.corners = got.st ? got.st.corners.map((p) => [...p]) : null;
    if (state.sheet?.kind === 'whole-box' && state.sheet.iid === iid) redraw();
  }
}

const back = (iid) => { state.sheet = itemOf(iid) ? {kind: 'thing', iid} : null; };

function handleHtml(i, p, locked) {
  const name = t(i === 0 ? 'wb.handle1' : 'wb.handle', {n: i + 1});
  return `<button type="button" class="wbh${i === 0 ? ' first' : ''}" data-wb-h="${i}" style="left:${p[0] * 100}%;top:${p[1] * 100}%"
    aria-label="${esc(name)}" data-tip="${esc(name)}"${locked ? ' disabled' : ''}><b>${i + 1}</b></button>`;
}

/** The lines and the labels, drawn from the corners; also called while a handle is dragged. */
function overlayHtml(st, corners) {
  const {polys, centres} = gridShapes(st, corners);
  const quad = corners.map((p) => p.join(',')).join(' ');
  return {
    svg: `${polys.map((p) => `<polygon class="halo" points="${p}"/>`).join('')}${polys.map((p) => `<polygon class="ln" points="${p}"/>`).join('')}
      <polygon class="outer" points="${quad}"/>`,
    labels: centres.map((c) => `<span class="wbcode" style="left:${c.at[0] * 100}%;top:${c.at[1] * 100}%">${esc(c.code)}</span>`).join(''),
  };
}

function paint() {
  const cur = wb.cur;
  const stage = document.querySelector('#sheet [data-wb-stage]');
  if (!cur?.st || !stage) return;
  const o = overlayHtml(cur.st, cur.corners);
  stage.querySelector('svg').innerHTML = o.svg;
  stage.querySelector('.wbcodes').innerHTML = o.labels;
  stage.querySelectorAll('.wbh').forEach((h) => {
    const p = cur.corners[Number(h.dataset.wbH)];
    h.style.left = `${p[0] * 100}%`;
    h.style.top = `${p[1] * 100}%`;
  });
  const save = document.querySelector('#sheet [data-act=wb-save]');
  if (save) save.dataset.dirty = cur.dirty ? '1' : '';
}

function problemHtml(cur) {
  const st = cur.st;
  const lines = [];
  if (cur.err) lines.push(cur.err);
  if (st && !st.active && st.problem) lines.push(t('wb.problem', {problem: st.problem}));
  if (st?.locked) lines.push(st.locked);
  return lines.map((l) => `<p class="sm wbwarn" role="alert">${esc(l)}</p>`).join('');
}

function editorSheet(sheet) {
  const cur = wb.cur;
  const head = `<h2 class="h2">${esc(cur?.st?.box ? labelOf(cur.st) : t('wb.title'))}</h2>`;
  if (!cur || cur.iid !== sheet.iid) return `${head}<p class="mut">${esc(t('state.loading'))}</p>`;
  if (cur.loading) return `${head}<p class="mut">${esc(t('state.loading'))}</p>`;
  const st = cur.st;
  if (!st) return `${head}<p class="sm wbwarn" role="alert">${esc(cur.err || t('wb.load_failed'))}</p>
    <div class="row wrap end"><button class="btn" data-act="wb-cancel">${esc(t('common.close'))}</button></div>`;
  const locked = Boolean(st.locked);
  const off = locked || cur.busy;
  if (sheet.view === 'preview') {
    return `${backBtn('wb-edit')}${head}
      <p class="sm mut">${esc(t('wb.preview_hint'))}</p>${problemHtml(cur)}
      <div class="wbsheet"><img src="${esc(st.sheet_url)}" alt="${esc(t('wb.preview_alt'))}"></div>
      <div class="row wrap end"><button class="btn" data-act="wb-edit">${esc(t('wb.fix'))}</button>
        <button class="btn pri" data-act="wb-done">${esc(t('wb.done'))}</button></div>`;
  }
  const o = overlayHtml(st, cur.corners);
  const photo = `${st.photo_url}${st.photo_url.includes('?') ? '&' : '?'}w=1568`;
  return `${head}
    <p class="sm mut">${esc(t('wb.help'))}</p>${problemHtml(cur)}
    <div class="wbwrap"><div class="wbstage" data-wb-stage role="group" aria-label="${esc(t('wb.stage'))}">
      <img src="${esc(photo)}" alt="${esc(t('wb.photo_alt'))}" draggable="false">
      <svg viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true">${o.svg}</svg>
      <div class="wbcodes" aria-hidden="true">${o.labels}</div>
      ${cur.corners.map((p, i) => handleHtml(i, p, off)).join('')}</div></div>
    <div class="col" style="gap:8px">
      <button class="btn pri big" data-act="wb-save"${off ? ' disabled' : ''}>${icon('check')}${esc(t('wb.save'))}</button>
      <div class="row wrap">
        <button class="btn quiet" data-act="wb-preview"${off ? ' disabled' : ''}>${icon('image')}${esc(t('wb.preview'))}</button>
        <button class="btn quiet" data-act="wb-other"${off ? ' disabled' : ''}>${icon('box')}${esc(t('wb.other'))}</button>
        <button class="btn quiet" data-act="wb-off"${off ? ' disabled' : ''}>${esc(t('wb.off'))}</button>
        <button class="btn quiet" data-act="wb-cancel">${esc(t('common.cancel'))}</button></div></div>`;
}

export const sheets = {'whole-box': editorSheet};

/** PUT the box and the corners; the answer is the new state. A refusal is shown in the sheet and as a toast. */
async function put(body) {
  const cur = wb.cur;
  cur.busy = true;
  cur.err = '';
  try {
    const st = await send('PUT', `/api/intake/${cur.iid}/box`, body);
    cur.st = st;
    cur.corners = st.corners.map((p) => [...p]);
    cur.dirty = false;
    return st;
  } catch (error) {
    cur.err = error.message;
    toast(error.message, true);
    return null;
  } finally {
    cur.busy = false;
  }
}

/* --- dragging (pointer events: mouse, pen and touch) ---------------------------------------------- */

let drag = null;
const clamp = (v) => Math.min(1 + LIMIT, Math.max(-LIMIT, v));

function moveTo(event) {
  const cur = wb.cur;
  const stage = document.querySelector('#sheet [data-wb-stage] img');
  if (!drag || !cur || !stage) return;
  const r = stage.getBoundingClientRect();
  if (!r.width || !r.height) return;
  cur.corners[drag.i] = [clamp((event.clientX - drag.dx - r.left) / r.width), clamp((event.clientY - drag.dy - r.top) / r.height)];
  cur.dirty = true;
  paint();
}

document.addEventListener('pointerdown', (event) => {
  const handle = event.target.closest?.('.wbh');
  const cur = wb.cur;
  if (!handle || !cur?.st || handle.disabled || event.button > 0) return;
  const img = document.querySelector('#sheet [data-wb-stage] img');
  if (!img) return;
  const r = img.getBoundingClientRect();
  const i = Number(handle.dataset.wbH);
  // keep the finger's offset from the handle's centre: the handle does not jump under it
  const cx = r.left + cur.corners[i][0] * r.width;
  const cy = r.top + cur.corners[i][1] * r.height;
  drag = {i, id: event.pointerId, dx: event.clientX - cx, dy: event.clientY - cy};
  try { handle.setPointerCapture(event.pointerId); } catch { /* a synthetic event */ }
  handle.classList.add('drag');
  event.preventDefault();
});
document.addEventListener('pointermove', (event) => {
  if (drag && event.pointerId === drag.id) { moveTo(event); event.preventDefault(); }
});
const endDrag = (event) => {
  if (!drag || event.pointerId !== drag.id) return;
  document.querySelectorAll('#sheet .wbh.drag').forEach((h) => h.classList.remove('drag'));
  drag = null;
};
document.addEventListener('pointerup', endDrag);
document.addEventListener('pointercancel', endDrag);

// Keyboard: Tab between the handles, arrows move the focused one by 0.5% (Shift: 2%).
document.addEventListener('keydown', (event) => {
  const handle = event.target.closest?.('.wbh');
  const cur = wb.cur;
  if (!handle || !cur?.st || handle.disabled) return;
  const step = event.shiftKey ? 0.02 : 0.005;
  const move = {ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step]}[event.key];
  if (!move) return;
  const i = Number(handle.dataset.wbH);
  cur.corners[i] = [clamp(cur.corners[i][0] + move[0]), clamp(cur.corners[i][1] + move[1])];
  cur.dirty = true;
  paint();
  event.preventDefault();
});

/* --- the item window and the queue -------------------------------------------------------------- */

/** Can this queue item be made a whole-box photo? */
export const canSet = (item) => item.kind === 'photo' && Boolean(item.photo_url) && !item.recovery && item.status === 'pending';

/** The small badge "whole box M19" (the queue row and the item window). */
export const badge = (item) => (item.whole_box
  ? `<span class="chip bx wbbadge">${icon('box')}${esc(t('wb.badge', {code: item.whole_box.box_code || ''}))}</span>` : '');

/** The block of the item window, under the photo. */
export function itemBlock(item) {
  if (!item.whole_box) {
    return canSet(item) ? `<div class="row wrap"><button class="btn quiet" data-act="wb-set">${icon('box')}${esc(t('wb.thing_set'))}</button></div>` : '';
  }
  const entry = ensureInfo(item);
  const st = entry.st;
  const locked = st?.locked || '';
  const tip = locked ? ` disabled data-tip="${esc(locked)}"` : '';
  const lines = [];
  if (entry.err) lines.push(entry.err);
  if (st && !st.active && st.problem) lines.push(t('wb.problem', {problem: st.problem}));
  else if (!item.whole_box.corners_set) lines.push(t('wb.corners_unset'));
  if (locked) lines.push(locked);
  return `<div class="col wbblock" style="gap:8px" data-fx="wb-block">
      <div class="row wrap">${badge(item)}${st?.box ? `<span class="sm mut">${esc(`${st.rows}×${st.cols}`)}</span>` : ''}</div>
      ${lines.map((l) => `<p class="sm ${item.whole_box.corners_set && !(st && !st.active) ? 'mut' : 'wbwarn'}">${esc(l)}</p>`).join('')}
      <div class="row wrap"><button class="btn quiet" data-act="wb-fix"${tip}>${esc(t('wb.fix'))}</button>
        <button class="btn quiet" data-act="wb-plain"${tip}>${esc(t('wb.plain'))}</button></div></div>`;
}

/** "Plain photo": DELETE, and an Undo that puts the same box and corners back. */
async function turnOff(iid, st) {
  try {
    await send('DELETE', `/api/intake/${iid}/box`);
  } catch (error) {
    toast(error.message, true);
    return false;
  }
  const keep = st?.box ? {box: st.box.id, ...(st.corners_set ? {corners: st.corners} : {})} : null;
  forget(iid);
  undoLocal(t('wb.off_done'), keep ? async () => {
    try { await send('PUT', `/api/intake/${iid}/box`, keep); } catch (error) { toast(error.message, true); return; }
    await afterChange(iid);
    hooks.render();
  } : null);
  await loadAdd();
  return true;
}

export function makeActions() {
  return {
    'wb-add': () => { addWholeBoxPhoto(); return undefined; },
    'wb-set': () => { setForItem(state.sheet.iid); return undefined; },
    'wb-fix': () => {
      const iid = state.sheet.iid;
      openEditor(iid, info.get(iid)?.st || null);
      return undefined;
    },
    'wb-plain': async () => {
      const iid = state.sheet.iid;
      await turnOff(iid, info.get(iid)?.st || null);
      redraw();
      return false;
    },
    'wb-edit': () => { animateNext('swap'); state.sheet = {kind: 'whole-box', iid: state.sheet.iid, view: 'edit'}; return undefined; },
    'wb-cancel': () => { back(state.sheet.iid); return undefined; },
    'wb-done': () => { back(state.sheet.iid); return undefined; },
    'wb-save': async () => {
      const cur = wb.cur;
      if (!cur?.st || cur.busy) return false;
      const st = await put({box: cur.st.box.id, corners: cur.corners});
      if (!st) { redraw(); return false; }
      toast(t('wb.saved'));
      await afterChange(cur.iid);
      back(cur.iid);
      redraw();
      return false;
    },
    'wb-preview': async () => {
      const cur = wb.cur;
      if (!cur?.st || cur.busy) return false;
      // the preview is cut from SAVED corners: unsaved ones are saved first
      if (cur.dirty || !cur.st.corners_set) {
        const st = await put({box: cur.st.box.id, corners: cur.corners});
        if (!st) { redraw(); return false; }
        await afterChange(cur.iid);
      }
      animateNext('swap');
      state.sheet = {kind: 'whole-box', iid: cur.iid, view: 'preview'};
      return undefined;
    },
    'wb-other': () => {
      const cur = wb.cur;
      if (!cur) return undefined;
      pickBox(async (r) => {
        const st = await send('PUT', `/api/intake/${cur.iid}/box`, {box: r.box});
        forget(cur.iid);
        await openEditor(cur.iid, st);
        await loadAdd();
        return st;
      });
      return undefined;
    },
    'wb-off': async () => {
      const cur = wb.cur;
      if (!cur) return false;
      if (await turnOff(cur.iid, cur.st)) back(cur.iid);
      redraw();
      return false;
    },
  };
}
