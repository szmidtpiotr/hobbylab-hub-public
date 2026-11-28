/* The shared photo windows (stage 4, P4.1 and P4.2; docs/okna-wyboru-hub2.md 3.1, 3.2).
 *
 * "Where from" (`choose-photo`): one row per bench camera (when the bench has
 * the camera module), "From bench photos", this device's camera, a file. Every
 * source ends the same way: `choose({files, via, ref?})` → the caller's
 * `onPick` → the caller's own upload, unchanged.
 *
 * "Bench photos" (`choose-bench`): the bench's photo list (or the hub's copy
 * when the bench is off), newest first; a tap fetches the CLEAN original
 * (`?raw=1`: no grid, markers or number) and hands it over as a File named
 * after the photo ("Z14.jpg"). With `opts.fetch === false` only the number
 * goes back (`{ref}`, the project's photos keep numbers, ADR-032).
 *
 * A caller opens it with (see the recipe in the design document):
 *   openChooser('photo', {title, multiple?, onPick: async ({files, via, ref}) => out | null})
 *   openChooser('bench', {title, fetch: false, onPick: async ({ref}) => …})
 */

import {backBtn, esc, icon, loading, runWrite, state, when} from './core.js';
import {t} from './i18n.js';
import {lazy} from './lazy.js';
import {chooserRedraw, chooserStep, choose, defineChooser, isLive, live} from './choose.js';
import {openPhoneCamera, preciseCamera} from './phonecam.js';
// The viewfinder is the bench camera's code: loaded when a bench camera is
// first looked up (never on a phone, which does not offer it).
let viewfinder = null;
const loadViewfinder = async () => { viewfinder ||= await lazy(() => import('./viewfinder.js')); return viewfinder; };

const API = '/api/hub/modules/camera/call/';
const SHOWN = 60;

/** The bench has the camera module (on or off: the photo list has a hub copy). */
export const benchCameraModule = () => (state.status?.modules || []).some((m) => m.key === 'camera');

// The same phone condition as the Add screen and the style sheet: the bench camera is a desk thing, so
// the "where from" window of a phone offers this device's camera and a file only (P6.8).
const PHONE = window.matchMedia('(max-width: 700px)');
const showBench = () => benchCameraModule() && !PHONE.matches;

/* --- 3.1 where the photo comes from ------------------------------------------ */

// The cameras of the live request: {token, loading, cams, reason, t}
let cams = {token: '', loading: false, cams: [], reason: '', t: 0};

async function loadCameras(req) {
  if (!showBench()) return;
  cams = {token: req.token, loading: true, cams: [], reason: '', t: Date.now()};
  const got = await (await loadViewfinder()).benchCameras();
  if (cams.token !== req.token) return;
  cams = {...cams, loading: false, cams: got.cams, reason: got.reason};
  // Only the camera rows change, in place: a redraw of the whole window would replace
  // the file inputs, and a file picked meanwhile would be lost with the old input.
  if (!live || live.token !== req.token) return;
  const rows = [...document.querySelectorAll('#sheet .chphoto [data-chcam]')];
  if (!rows.length) return;
  rows[0].insertAdjacentHTML('beforebegin', cameraRows());
  rows.forEach((row) => row.remove());
}

defineChooser('photo', {open: (req) => { loadCameras(req); }});

function textRow(title, sub) {
  return `<span class="col grow"><b>${esc(title)}</b>${sub ? `<span class="sm mut">${esc(sub)}</span>` : ''}</span>`;
}

function cameraRows() {
  // The bench's status came after the window opened: look for the cameras now.
  if (cams.token !== live.token) loadCameras(live);
  if (cams.token !== live.token || cams.loading) {
    return `<div class="pick off" role="status" data-chcam>${icon('camera')}${textRow(t('boxes.photo_bench'), t('vf.looking'))}</div>`;
  }
  if (!cams.cams.length) {
    return `<div class="pick off" data-chcam>${icon('camera')}${textRow(t('boxes.photo_bench'), t('vf.none', {reason: cams.reason || '—'}))}</div>`;
  }
  const last = viewfinder?.lastCamera() || '';
  // The order is fixed (the rows do not move under a finger); the last used one is only marked.
  return cams.cams.map((c) => `<button type="button" class="pick vfpick${c.connected ? '' : ' off'}" data-act="ch-photo-cam" data-v="${esc(c.id)}" data-chrow data-chcam${c.connected ? '' : ' disabled'}>
      <img src="/api/kadr/cameras/${encodeURIComponent(c.id)}/thumb.jpg?t=${cams.t}" alt="" onerror="this.style.visibility='hidden'">
      <span class="col grow"><b>${esc(t('choose.photo.cam', {name: c.name || c.id}))}${c.id === last ? ` <span class="sm tt">· ${esc(t('vf.last'))}</span>` : ''}</b>
        <span class="sm mut">${esc(t(c.connected ? 'boxes.photo_bench_sub' : 'vf.cam_off'))}</span></span></button>`).join('');
}

function photoSheet() {
  const o = live.opts;
  const many = o.multiple ? ' multiple' : '';
  const bench = showBench();
  // This device: the in-app camera with zoom when it is switched on, else the system camera.
  const device = preciseCamera()
    ? `<button type="button" class="pick" data-act="ch-photo-device" data-chrow>${icon('camera')}${textRow(t('boxes.photo_device'), t('boxes.photo_device_sub'))}</button>`
    : `<label class="pick" data-chrow tabindex="0">${icon('camera')}${textRow(t('boxes.photo_device'), t('boxes.photo_device_sub'))}
        <input type="file" accept="image/*" capture="environment" data-upload="ch-photo-file" data-via="device" hidden></label>`;
  return `${live.back ? backBtn('ch-back') : ''}<h2 class="h2">${esc(o.title || t('choose.photo.title'))}</h2>
    ${o.note ? `<p class="sm mut">${esc(o.note)}</p>` : ''}
    <div class="col picks chphoto">
      ${bench ? cameraRows() : ''}
      ${bench ? `<button type="button" class="pick" data-act="ch-photo-bench" data-chrow>${icon('image')}${textRow(t('choose.photo.bench'), t('choose.photo.bench_sub'))}</button>` : ''}
      ${device}
      <label class="pick" data-chrow tabindex="0">${icon('image')}${textRow(t('boxes.photo_file'), t('boxes.photo_file_sub'))}
        <input type="file" accept="image/*"${many} data-upload="ch-photo-file" data-via="file" hidden></label>
    </div>`;
}

/* --- 3.2 bench photos ---------------------------------------------------------- */

// The list of the live request: {token, loading, list, err, copy, shown}
let photos = {token: '', loading: false, list: [], err: '', copy: false, shown: SHOWN};

const num = (id) => Number(String(id).replace(/\D/g, '')) || 0;

async function loadPhotos(req) {
  photos = {token: req.token, loading: true, list: [], err: '', copy: false, shown: SHOWN};
  chooserRedraw(req.token);
  try {
    const r = await fetch(`${API}photos`, {cache: 'no-cache'});
    let body = null;
    try { body = await r.json(); } catch { /* not JSON */ }
    if (!r.ok) throw new Error((body && (body.detail || body.error)) || `${r.status} ${r.statusText}`.trim());
    const list = (Array.isArray(body) ? body : []).filter((p) => p && p.id && !p.trashed);
    list.sort((a, b) => num(b.id) - num(a.id));
    if (photos.token !== req.token) return;
    photos = {...photos, loading: false, list, copy: r.headers.get('X-Hub-Copy') === '1' || list.some((p) => p.hub_copy)};
  } catch (error) {
    if (photos.token !== req.token) return;
    photos = {...photos, loading: false, err: error.message};
  }
  chooserRedraw(req.token);
}

defineChooser('bench', {
  open: (req) => { loadPhotos(req); },
  // The search redraws the grid only: the field keeps its focus and caret.
  input: (el) => {
    live.q = el.value;
    photos.shown = SHOWN;
    const grid = document.getElementById('ch-bench-grid');
    if (grid) grid.innerHTML = benchGrid();
  },
});

/** The photos matching the search; an exact number ("Z14") first. */
function matching() {
  const q = live.q.trim();
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const exact = q.toUpperCase();
  const list = photos.list.filter((p) => {
    const hay = [p.id, p.note, p.created, p.recovery?.board].join(' ').toLowerCase();
    return words.every((w) => hay.includes(w));
  });
  const at = list.findIndex((p) => String(p.id).toUpperCase() === exact);
  if (at > 0) list.unshift(...list.splice(at, 1));
  return list;
}

function tile(p, chosen) {
  const first = String(p.note || p.recovery?.board || '').split('\n')[0];
  return `<button type="button" class="chtile${chosen ? ' on' : ''}" data-act="ch-bench-pick" data-v="${esc(p.id)}" data-chrow${live.opts.multiple ? ` aria-pressed="${chosen ? 'true' : 'false'}"` : ''}>
      <img loading="lazy" src="${API}photos/thumbs/${encodeURIComponent(p.id)}.jpg" alt="">
      <span class="row chtile-hd"><b class="mono">${esc(p.id)}</b><span class="sm mut">${esc(when(p.created, {style: 'date'}))}</span></span>
      ${first ? `<span class="sm clamp1">${esc(first)}</span>` : ''}</button>`;
}

function benchGrid() {
  if (photos.token !== live.token || photos.loading) return loading(3);
  if (photos.err) {
    return `<p class="sm vt">${esc(photos.err)}</p>
      <div class="row"><button type="button" class="btn" data-act="ch-bench-retry">${esc(t('choose.bench.retry'))}</button></div>`;
  }
  if (!photos.list.length) return `<p class="mut">${esc(t('choose.bench.empty'))}</p>`;
  const list = matching();
  if (!list.length) return `<p class="mut">${esc(t('choose.bench.no_match'))}</p>`;
  const sel = new Set(live.sel || []);
  const shown = list.slice(0, photos.shown);
  return `<div class="chgrid">${shown.map((p) => tile(p, sel.has(p.id))).join('')}</div>
    ${list.length > shown.length ? `<div class="row"><button type="button" class="btn" data-act="ch-bench-more">${esc(t('choose.bench.more', {n: list.length - shown.length}))}</button></div>` : ''}`;
}

function benchSheet() {
  const o = live.opts;
  const n = (live.sel || []).length;
  const copy = photos.token === live.token && photos.copy;
  return `${live.trail.length || live.back ? backBtn('ch-back') : ''}<h2 class="h2">${esc(t('choose.bench.title'))}</h2>
    ${o.note && !live.trail.length ? `<p class="sm mut">${esc(o.note)}</p>` : ''}
    ${copy ? `<p class="banner sm chcopy" style="margin:0">${esc(t('choose.bench.hub_copy'))}</p>` : ''}
    <label class="search">${icon('search')}<input id="ch-bench-q" type="search" data-choose="bench" data-nodirty autocomplete="off"
      aria-label="${esc(t('choose.bench.search'))}" placeholder="${esc(t('choose.bench.search_ph'))}" value="${esc(live.q)}"></label>
    <div id="ch-bench-grid">${benchGrid()}</div>
    ${o.multiple && n ? `<div class="row end"><button type="button" class="btn pri" data-act="ch-bench-use">${esc(t('choose.bench.use', {n}))}</button></div>` : ''}`;
}

/** The clean original of a bench photo as a File ("Z14.jpg"). */
async function original(id) {
  const r = await fetch(`${API}photos/${encodeURIComponent(id)}.jpg?raw=1`, {cache: 'no-store'});
  if (!r.ok) {
    let reason = `${r.status} ${r.statusText}`.trim();
    try { const body = await r.json(); reason = body.detail || body.error || reason; } catch { /* not JSON */ }
    throw new Error(reason);
  }
  const blob = await r.blob();
  return new File([blob], `${id}.jpg`, {type: 'image/jpeg'});
}

/** Fetch the originals (the tile spins; a second tap meanwhile does nothing), then pick. */
async function pickBench(ids) {
  if (live.opts.fetch === false) {
    await choose(live.opts.multiple ? {ref: ids[0], refs: ids} : {ref: ids[0]});
    return;
  }
  const files = await runWrite(() => Promise.all(ids.map(original)), {lock: 'choose-fetch'});
  if (!files) return;
  await choose({files, via: 'bench-photo', ref: ids[0], ...(ids.length > 1 ? {refs: ids} : {})});
}

/* --- the tables hub.js joins ---------------------------------------------------- */

const own = (sheet) => isLive(sheet) && live.sheet?.kind === sheet.kind;

export const sheets = {
  'choose-photo': (sheet) => (own(sheet) ? photoSheet() : ''),
  'choose-bench': (sheet) => (own(sheet) ? benchSheet() : ''),
};

export const uploads = {
  // A file from the disk or from the system camera: `data-via` says which.
  'ch-photo-file': async (file, el, files) => {
    if (!isLive()) return;
    const list = live.opts.multiple ? [...(files || [file])] : [file];
    await choose({files: list, via: el?.dataset.via === 'device' ? 'device' : 'file'});
  },
};

export function makeActions() {
  return {
    // A bench camera: its viewfinder at once; the photo comes back as a file.
    'ch-photo-cam': async (v) => {
      if (!isLive()) return false;
      const token = live.token;
      const prev = live.sheet;
      await (await loadViewfinder()).benchPhoto({kind: 'choose'}, {camera: v, prev, onShot: async (file) => {
        if (live?.token === token) await choose({files: [file], via: 'bench-live'});
      }});
      return false;
    },
    'ch-photo-bench': () => { if (isLive()) chooserStep('bench'); },
    'ch-photo-device': async () => {
      if (!isLive()) return false;
      const token = live.token;
      await openPhoneCamera({kind: 'choose'}, async (files) => {
        if (live?.token === token) await choose({files, via: 'device'});
      });
      return false;
    },
    'ch-bench-pick': async (v) => {
      if (!isLive()) return false;
      if (live.opts.multiple) {
        // Several: a tap marks, "Use N photos" picks.
        const sel = new Set(live.sel || []);
        if (sel.has(v)) sel.delete(v); else sel.add(v);
        live.sel = [...sel];
        chooserRedraw(live.token);
        return false;
      }
      await pickBench([v]);
      return false;
    },
    'ch-bench-use': async () => {
      if (!isLive() || !(live.sel || []).length) return false;
      await pickBench(live.sel);
      return false;
    },
    'ch-bench-more': () => {
      if (!isLive()) return false;
      photos.shown += SHOWN;
      chooserRedraw(live.token);
      return false;
    },
    'ch-bench-retry': () => { if (isLive()) loadPhotos(live); return false; },
  };
}

/** For hub.js: a bench-status change redraws an open photo window (rows appear or go). */
export function photoWindowOpen() {
  return isLive() && /^choose-(photo|bench)$/.test(state.sheet?.kind || '');
}
