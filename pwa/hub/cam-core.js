/* Camera module — shared state and helpers (stage 7).
 *
 * The hub draws the bench camera's screens itself and calls the camera
 * module's API (Kadr on the bench PC) through the hub's server. The screens
 * follow Kadr's functions one to one — the checklist is
 * docs/16-kadr-funkcje.md. This file holds what all camera screens share:
 * the state, the API calls, the status line with its log and undo, copying.
 */

import {esc, getJson, send} from './core.js';
import {language, t} from './i18n.js';

export const API = '/api/hub/modules/camera/call/';

const LS = 'hub-cam-';
export const store = {
  get: (k, d) => { try { const v = localStorage.getItem(LS + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set: (k, v) => { try { localStorage.setItem(LS + k, JSON.stringify(v)); } catch { /* full storage */ } },
};

export const C = {
  screen: '', // live | photos | photo | recovery | settings
  arg: '', // photo id / board id
  st: null, // GET state
  cams: [], // GET cameras
  photos: [], // GET photos (newest first)
  seen: new Set(), // photo ids already known (to notice new ones)
  newIds: new Map(), // id -> time (highlight for 10 s)
  boards: [], // GET recovery
  loc: {used: [], suggestion: '', slots: []}, // GET recovery/locations
  dir: null, // GET photos/dir
  trash: [], // GET photos/trash
  tool: 'marker', // marker | aim | crop (live), marker | crop (photo), select | ask (recovery)
  gridOn: store.get('grid', true),
  overlays: true,
  step: 5,
  sel: new Set(), // gallery selection
  f: {q: '', cams: [], kind: 'all', marks: false, note: false, when: 'all'},
  galMode: 'grid', // grid | trash
  showWz: store.get('showWz', false),
  wz: store.get('wz', null), // "to Add" mode on live: {extra}
  wzRect: null,
  lastIntake: store.get('lastIntake', null), // {n, id, shots}
  presets: store.get('presets', {}), // camera id -> [{name, image?, exposure?}]
  status: '',
  statusErr: false,
  log: [],
  hist: {}, // undo stacks per view key
  busy: false,
  ready: false,
  fromHub: false, // the photos come from the hub's copy (bench offline, read only)
};

export const call = (path, method = 'GET', body) => (method === 'GET' ? getJson(API + path) : send(method, API + path, body));
export const q = (o) => Object.entries(o).filter(([, v]) => v != null && v !== '').map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&');

export const img = (id, hi) => `${API}photos/${encodeURIComponent(id)}.jpg?raw=1${hi ? '' : '&scale=0.5'}`;
export const thumbUrl = (id) => `${API}photos/thumbs/${encodeURIComponent(id)}.jpg`;
export const camThumb = (id) => `${API}cameras/${encodeURIComponent(id)}/thumb.jpg`;
let liveBust = 0;
/** Width of the smooth live preview; a 4K camera is halved to it by the bench. */
export const LIVE_W = 1920;
/** Live preview: every camera frame at 1920 px (smooth); `sharp` = the camera's
 * own size (4K) at 8 frames a second, for looking at details when zoomed in. */
export const liveSrc = (sharp = false) => `${API}stream?${sharp ? 'fps=8' : `fps=30&w=${LIVE_W}`}&_=${liveBust++}`;

/** The live picture in a browser window of its own (cam-window.html). One
 * such window: asked for again, it comes to the front. Returns false when
 * the browser blocked it. */
export function openCamWindow() {
  const w = Math.min(1280, Math.max(640, Math.round(screen.availWidth * 0.5)));
  const win = window.open('/hub/cam-window.html', 'hub-cam-window', `popup=yes,width=${w},height=${Math.round(w * 9 / 16)}`);
  win?.focus();
  return Boolean(win);
}

export const caps = () => C.cams.find((c) => c.id === C.st?.camera)?.capabilities || {};
export const camName = (id) => C.cams.find((c) => c.id === id)?.name || (id === 'telefon' ? t('cam.phone') : id || '');
export const byId = (id) => C.photos.find((p) => p.id === id);
const num = (id) => Number(String(id).replace(/\D/g, '')) || 0;

/* --- hooks set by camera.js ------------------------------------------------ */
export const hook = {paint: () => {}, go: () => {}};

/* --- status line, log ------------------------------------------------------ */

/** A message in the status line. `html` may hold buttons (data-act). */
export function say(html, error = false) {
  C.status = html;
  C.statusErr = error;
  const text = html.replace(/<[^>]+>/g, '').trim();
  C.log.unshift({at: new Date(), text, error});
  C.log.length = Math.min(C.log.length, 200);
  const el = document.getElementById('cam-status');
  if (el) { el.innerHTML = html; el.classList.toggle('vt', error); }
  const lg = document.getElementById('cam-logbtn');
  if (lg) lg.textContent = t('cam.log', {n: C.log.length});
}

export async function run(work, okMsg = '') {
  try {
    const out = await work();
    if (okMsg) say(okMsg);
    return out;
  } catch (error) {
    say(esc(error.message), true);
    return null;
  }
}

/* --- undo, one stack per view --------------------------------------------- */

export function histKey() {
  if (C.screen === 'photo') return `photo:${C.arg}`;
  if (C.screen === 'recovery') return `rec:${C.arg}`;
  if (C.screen === 'live') return `live:${C.st?.camera || ''}`;
  return 'gallery';
}

export function pushUndo(label, undo, key = histKey()) {
  (C.hist[key] ||= []).push({label, undo, at: new Date()});
  paintUndo();
}

export async function undo() {
  const stack = C.hist[histKey()] || [];
  const last = stack.pop();
  if (!last) return;
  await run(last.undo, t('cam.undone', {what: last.label}));
  paintUndo();
  hook.paint();
}

export function paintUndo() {
  const el = document.getElementById('cam-undo');
  if (!el) return;
  const top = (C.hist[histKey()] || []).at(-1);
  el.hidden = !top;
  if (top) el.innerHTML = `↶ ${esc(t('cam.undo_what', {what: top.label}))} <span class="kbd">Ctrl+Z</span>`;
}

/* --- copying --------------------------------------------------------------- */

export async function copyText(text) {
  try { await navigator.clipboard.writeText(text); } catch {
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    ta.remove();
  }
  say(t('cam.copied', {text: esc(text)}));
}

export const copyBtn = (text) => `<button class="btn quiet" data-act="cam-copy" data-v="${esc(text)}">${esc(t('cam.copy'))}</button>`;

/* --- data ------------------------------------------------------------------ */

export async function loadState() {
  try {
    C.st = await call('state');
  } catch (error) {
    C.st = null;
    say(esc(error.message), true);
  }
}

export async function loadCameras() {
  try {
    C.cams = (await call('cameras')).cameras || [];
  } catch {
    C.cams = [];
  }
}

export async function loadPhotos(noticeNew = false) {
  try {
    const list = await call('photos');
    list.sort((a, b) => num(b.id) - num(a.id));
    for (const p of list) p.view ||= [0, 0, 1, 1];
    if (noticeNew && C.seen.size) {
      for (const p of list) {
        if (!C.seen.has(p.id)) {
          C.newIds.set(p.id, Date.now());
          say(`${esc(t('cam.new_photo', {id: p.id}))} <button class="btn quiet" data-act="cam-open" data-v="${esc(p.id)}">${esc(t('cam.open'))}</button>`);
        }
      }
    }
    C.photos = list;
    C.fromHub = list.some((p) => p.hub_copy);
    C.seen = new Set(list.map((p) => p.id));
  } catch (error) {
    say(esc(error.message), true);
  }
}

export async function loadRecovery() {
  try {
    C.boards = await call('recovery');
  } catch {
    C.boards = [];
  }
}

export async function loadLocations() {
  try {
    C.loc = await call('recovery/locations');
  } catch {
    C.loc = {used: [], suggestion: '', slots: []};
  }
}

export async function loadDir() {
  try { C.dir = await call('photos/dir'); } catch { C.dir = null; }
}

export async function loadTrash() {
  try { C.trash = await call('photos/trash'); } catch { C.trash = []; }
}

export function isNew(id) {
  const at = C.newIds.get(id);
  if (!at) return false;
  if (Date.now() - at > 10000) { C.newIds.delete(id); return false; }
  return true;
}

export const when = (s) => {
  const d = new Date(String(s).replace(' ', 'T'));
  return Number.isNaN(d.getTime()) ? s : d.toLocaleTimeString(language(), {hour: '2-digit', minute: '2-digit'});
};

/* --- shared pieces --------------------------------------------------------- */

/** Bench offline: the photos shown are the hub's copies and cannot be edited. */
export const hubCopyNote = () => (C.fromHub
  ? `<div class="banner" style="margin:0"><span class="grow sm"><b>${esc(t('cam.hub_copy'))}</b> ${esc(t('cam.hub_copy_hint'))}</span></div>`
  : '');

/** The status line under every camera screen. */
export function statusBar(extraRight = '') {
  return `<div class="cambar">
      <span id="cam-status" class="grow sm${C.statusErr ? ' vt' : ''}">${C.status || esc(t('cam.ready'))}</span>
      <button class="btn quiet" id="cam-undo" data-act="cam-undo" hidden></button>
      <button class="btn quiet" id="cam-logbtn" data-act="cam-log">${esc(t('cam.log', {n: C.log.length}))}</button>
      <span class="sm mut">${extraRight}</span></div>`;
}
