/* Bench-camera viewfinder for Add (ported from Warsztat, ADR-025).
 *
 * "Bench camera" in Add, and "Bench camera" in an item sheet, do not leave
 * the screen: a sheet lists the cameras (thumbnails, last used first), then a
 * full-screen viewfinder shows live frames with digital zoom (wheel, two
 * fingers, drag, 1-4x). "Take photo" asks the server for the full-resolution
 * frame cropped to exactly what is visible, sends it to the Add queue and
 * opens the item sheet — a new item, or one more shot of the item.
 *
 * The viewfinder is its own layer (#vf), outside the sheet, so redraws of the
 * shell do not restart the stream.
 */

import {backBtn, esc, getJson, hooks, icon, send, state, toast, loading} from './core.js';
import {fixed, t} from './i18n.js';
import {C, liveSrc, loadState, openCamWindow} from './cam-core.js';
import {controlsHtml, elsewhere, exposureHtml} from './cam-live.js';
import {add, loadAdd} from './add.js';

const LAST_KEY = 'hub-vf-camera';
let camCache = {at: 0, cams: [], reason: ''};
let kv = null;

/** The bench cameras (cached 20 s): {cams, reason}. Asked within 4 s. */
export async function benchCameras() {
  if (Date.now() - camCache.at < 20000 && camCache.cams.length) return camCache;
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 4000);
    const r = await fetch('/api/kadr/cameras', {signal: ctrl.signal, cache: 'no-cache'});
    clearTimeout(timer);
    const data = await r.json();
    camCache = {at: Date.now(), cams: data.available ? data.cameras || [] : [], reason: data.reason || ''};
  } catch (error) {
    camCache = {at: Date.now(), cams: [], reason: error.message};
  }
  return camCache;
}

/** The camera used last (it is marked "last used" in the pickers). */
export const lastCamera = () => localStorage.getItem(LAST_KEY) || '';

// `onShot` of a camera choice opened without a camera (the `vf-pick` sheet holds data only).
let pickShot = null;

/** Open the camera choice. `purpose`: {kind: 'new'} | {kind: 'shot', iid} (the Add screen's own
 * "Photo" button; the shared photo window gives `onShot` and a camera).
 * `camera`: open that camera's viewfinder at once (no `vf-pick` sheet). `onShot(file)`: the
 * photo goes to it as a File instead of being sent by the viewfinder (the shared photo
 * window, stage 4); `prev`: the sheet a cancelled or failed shot returns to. */
export async function benchPhoto(purpose, {camera = null, onShot = null, prev = null} = {}) {
  if (camera) {
    await openViewer(purpose, camera, prev, onShot);
    return;
  }
  pickShot = onShot;
  const back = prev || (state.sheet && state.sheet.kind === 'thing' ? {kind: 'thing', iid: state.sheet.iid}
    : state.sheet?.kind === 'prop-edit' ? state.sheet : null);
  state.sheet = {kind: 'vf-pick', purpose, prev: back, loading: true};
  hooks.render();
  const got = await benchCameras();
  if (state.sheet?.kind !== 'vf-pick') return;
  state.sheet = {kind: 'vf-pick', purpose, prev: back, t: Date.now(), reason: got.cams.length ? '' : got.reason};
  hooks.render();
}

export const sheets = {
  'vf-pick': (sheet) => {
    if (sheet.loading) return `<h2 class="h2">${esc(t('vf.pick_title'))}</h2><p class="mut">${esc(t('vf.looking'))}</p>`;
    const last = lastCamera();
    const cams = [...camCache.cams].sort((a, b) => (b.id === last) - (a.id === last));
    const back = sheet.prev ? backBtn('vf-back') : '';
    if (!cams.length) {
      return `${back}<h2 class="h2">${esc(t('vf.pick_title'))}</h2>
        <p class="mut">${esc(t('vf.none', {reason: sheet.reason || '—'}))}</p>`;
    }
    return `${back}<h2 class="h2">${esc(t('vf.pick_title'))}</h2>
      <div class="col picks">${cams.map((c) => `<button class="pick vfpick" data-act="vf-open" data-v="${esc(c.id)}"${c.connected ? '' : ' disabled'}>
        <img src="/api/kadr/cameras/${encodeURIComponent(c.id)}/thumb.jpg?t=${sheet.t}" alt="" onerror="this.style.visibility='hidden'">
        <span class="col grow"><b>${esc(c.name || c.id)}${c.id === last ? ` <span class="sm tt">· ${esc(t('vf.last'))}</span>` : ''}</b>
          <span class="sm mut">${esc(t(c.connected ? 'vf.cam_sub' : 'vf.cam_off'))}</span></span></button>`).join('')}</div>`;
  },
};

/* --- the viewfinder layer ------------------------------------------------ */

const $ = (id) => document.getElementById(id);

function layer() {
  let el = $('vf');
  if (!el) {
    el = document.createElement('div');
    el.id = 'vf';
    el.hidden = true;
    document.body.appendChild(el);
  }
  return el;
}

async function openViewer(purpose, camera, prev, onShot = null) {
  const name = (camCache.cams.find((c) => c.id === camera) || {}).name || camera;
  let previous = null;
  try {
    previous = (await send('POST', `/api/kadr/open?camera=${encodeURIComponent(camera)}`)).previous;
  } catch (error) { toast(error.message, true); return; }
  localStorage.setItem(LAST_KEY, camera);
  state.sheet = null;
  hooks.render();
  kv = {purpose, prev, onShot, camera, previous, z: 1, tx: 0, ty: 0, W: 0, H: 0, aspect: 16 / 9, running: true, url: null, ptr: new Map(), fails: 0};
  const el = layer();
  el.hidden = false;
  el.innerHTML = `<div class="vf-top"><div class="col"><b>${esc(name)}</b><span class="sm mut">${esc(t('vf.sub'))}</span></div>
      <div class="row" style="gap:8px"><button class="btn ghost" data-act="vf-window" data-tip="${esc(t('win.open_tip'))}">${icon('next')}${esc(t('win.open'))}</button>
        <button class="btn" data-act="vf-cancel">${icon('close')}${esc(t('common.cancel'))}</button></div></div>
    <div class="vf-body">
      <div class="vf-main">
        <div class="vf-view" id="vf-view"><div class="vf-frame" id="vf-frame"><img id="vf-img" alt="" draggable="false"><div class="vf-rect" id="vf-rect" hidden>${['nw', 'ne', 'sw', 'se'].map((h) => `<span class="vf-h ${h}" data-h="${h}"></span>`).join('')}</div></div><span class="vf-tag" id="vf-tag"></span></div>
        <div class="row vf-zoom" id="vf-zoom">${[1, 2, 3, 4].map((z) => `<button class="btn${z === 1 ? ' on' : ''}" data-act="vf-zoom" data-v="${z}">${z}×</button>`).join('')}
          <button class="btn" id="vf-crop" data-act="vf-crop">⬚ ${esc(t('vf.crop'))}</button></div>
        <p class="sm mut center" id="vf-hint">${esc(t('vf.hint'))}</p>
      </div>
      <aside class="vf-ctl card col" id="vf-ctl">${loading(1)}</aside>
    </div>
    <button class="btn pri big vf-shoot" data-act="vf-shoot">${icon('camera')}${esc(t('vf.shoot'))}</button>`;
  const view = $('vf-view');
  view.addEventListener('wheel', (e) => {
    e.preventDefault();
    const r = frameRect();
    zoom(kv.z * (e.deltaY < 0 ? 1.15 : 1 / 1.15), e.clientX - r.left, e.clientY - r.top);
  }, {passive: false});
  view.addEventListener('pointerdown', (e) => {
    view.setPointerCapture(e.pointerId);
    kv.ptr.set(e.pointerId, {x: e.clientX, y: e.clientY});
    if (kv.cropOn && kv.ptr.size === 1) {
      // A corner handle resizes, inside the rectangle moves it, outside starts a new one.
      const r = frameRect();
      const x = e.clientX - r.left;
      const y = e.clientY - r.top;
      const corner = e.target.dataset?.h;
      const in_ = kv.rect && x > kv.rect.x0 && x < kv.rect.x1 && y > kv.rect.y0 && y < kv.rect.y1;
      if (corner && kv.rect) kv.drag = {mode: 'corner', h: corner};
      else if (in_) kv.drag = {mode: 'move', x, y, orig: {...kv.rect}};
      else kv.drag = {mode: 'new', x, y};
    }
  });
  view.addEventListener('pointermove', move);
  for (const ev of ['pointerup', 'pointercancel']) {
    view.addEventListener(ev, (e) => { if (kv) { kv.ptr.delete(e.pointerId); kv.pinch = null; } });
  }
  window.addEventListener('resize', layout);
  window.addEventListener('keydown', keys);
  window.addEventListener('hashchange', cancel);
  loop();
  loadControls();
}

const frameRect = () => $('vf-frame').getBoundingClientRect();

function layout() {
  if (!kv) return;
  const view = $('vf-view');
  const frame = $('vf-frame');
  if (!view || !frame) return;
  const vw = view.clientWidth;
  const vh = view.clientHeight;
  let W = vw;
  let H = vw / kv.aspect;
  if (H > vh) { H = vh; W = vh * kv.aspect; }
  const k = kv.W ? W / kv.W : 1;
  kv.tx *= k; kv.ty *= k; kv.W = W; kv.H = H;
  frame.style.width = `${W}px`;
  frame.style.height = `${H}px`;
  apply();
}

function apply() {
  kv.tx = Math.min(0, Math.max(kv.W - kv.W * kv.z, kv.tx));
  kv.ty = Math.min(0, Math.max(kv.H - kv.H * kv.z, kv.ty));
  const img = $('vf-img');
  if (img) img.style.transform = `translate(${kv.tx}px, ${kv.ty}px) scale(${kv.z})`;
  const tag = $('vf-tag');
  if (tag) tag.textContent = kv.z > 1.01 ? `${fixed(kv.z, 1)}×` : '';
  for (const b of document.querySelectorAll('#vf-zoom button')) b.classList.toggle('on', Math.abs(Number(b.dataset.v) - kv.z) < 0.05);
}

/** Zoom around (cx, cy) in frame pixels: the point under the finger stays put. */
function zoom(z, cx = kv.W / 2, cy = kv.H / 2) {
  z = Math.min(6, Math.max(1, z));
  kv.tx = cx - (cx - kv.tx) * (z / kv.z);
  kv.ty = cy - (cy - kv.ty) * (z / kv.z);
  kv.z = z;
  apply();
}

function move(e) {
  if (!kv || !kv.ptr.has(e.pointerId)) return;
  const prev = kv.ptr.get(e.pointerId);
  kv.ptr.set(e.pointerId, {x: e.clientX, y: e.clientY});
  if (kv.ptr.size === 1 && kv.cropOn && kv.drag) {
    const r = frameRect();
    const x = Math.min(Math.max(e.clientX - r.left, 0), kv.W);
    const y = Math.min(Math.max(e.clientY - r.top, 0), kv.H);
    const d = kv.drag;
    if (d.mode === 'new') {
      kv.rect = {x0: Math.min(d.x, x), y0: Math.min(d.y, y), x1: Math.max(d.x, x), y1: Math.max(d.y, y)};
    } else if (d.mode === 'move') {
      const w = d.orig.x1 - d.orig.x0;
      const h = d.orig.y1 - d.orig.y0;
      const x0 = Math.min(Math.max(d.orig.x0 + x - d.x, 0), kv.W - w);
      const y0 = Math.min(Math.max(d.orig.y0 + y - d.y, 0), kv.H - h);
      kv.rect = {x0, y0, x1: x0 + w, y1: y0 + h};
    } else {
      // Drag one corner; the opposite one stays.
      const rc = {...kv.rect};
      if (d.h.includes('w')) rc.x0 = Math.min(x, rc.x1 - 10); else rc.x1 = Math.max(x, rc.x0 + 10);
      if (d.h.includes('n')) rc.y0 = Math.min(y, rc.y1 - 10); else rc.y1 = Math.max(y, rc.y0 + 10);
      kv.rect = rc;
    }
    drawRect();
  } else if (kv.ptr.size === 1) {
    kv.tx += e.clientX - prev.x;
    kv.ty += e.clientY - prev.y;
    apply();
  } else if (kv.ptr.size === 2) {
    const [a, b] = [...kv.ptr.values()];
    const d = Math.hypot(a.x - b.x, a.y - b.y);
    const r = frameRect();
    if (kv.pinch) zoom(kv.z * d / kv.pinch, (a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top);
    kv.pinch = d;
  }
}

function keys(e) {
  if (!kv) return;
  if (e.key === 'Escape') { e.stopImmediatePropagation(); cancel(); }
  if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); shoot(); }
}

/** The picture's shape is known: lay the frame out once (and again if it changes). */
function shaped(mine, img) {
  if (!mine.W || (img.naturalWidth && Math.abs(img.naturalWidth / img.naturalHeight - mine.aspect) > 0.01)) {
    mine.aspect = img.naturalWidth / img.naturalHeight || mine.aspect;
    layout();
  }
}

/** Live picture: the bench's video stream (every camera frame, 1920 px wide).
 * Frames fetched one by one took 0.3-0.8 s each — 2-3 a second (measured
 * 2026-11-21). Where the stream does not start (an old bench program), the
 * frames are fetched one by one as before. */
async function loop() {
  const mine = kv;
  const img = $('vf-img');
  const started = await new Promise((resolve) => {
    const timer = setTimeout(() => resolve(false), 6000);
    img.onload = () => { clearTimeout(timer); resolve(true); };
    img.onerror = () => { clearTimeout(timer); resolve(false); };
    img.src = liveSrc();
  });
  if (kv !== mine) return;
  if (started) {
    mine.stream = true;
    img.onload = () => shaped(mine, img);
    shaped(mine, img);
    return;
  }
  img.src = 'data:,'; // close the stream that did not start
  while (kv === mine && mine.running) {
    try {
      const r = await fetch('/api/kadr/frame.jpg?scale=0.5', {cache: 'no-store'});
      if (!r.ok) throw new Error(String(r.status));
      const blob = await r.blob();
      if (kv !== mine) break;
      const url = URL.createObjectURL(blob);
      await new Promise((resolve) => { img.onload = resolve; img.onerror = resolve; img.src = url; });
      if (mine.url) URL.revokeObjectURL(mine.url);
      mine.url = url;
      shaped(mine, img);
      mine.fails = 0;
    } catch {
      if (++mine.fails === 3) toast(t('vf.no_image'), true);
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
  }
}

function stop() {
  if (!kv) return null;
  const was = kv;
  was.running = false;
  if (was.url) URL.revokeObjectURL(was.url);
  kv = null;
  elsewhere.update = null;
  window.removeEventListener('resize', layout);
  window.removeEventListener('keydown', keys);
  window.removeEventListener('hashchange', cancel);
  const el = layer();
  // An image taken out of the page keeps loading its stream: close it first.
  const img = $('vf-img');
  if (img) { img.onload = null; img.onerror = null; img.src = 'data:,'; }
  el.hidden = true;
  el.innerHTML = '';
  return was;
}

function release(was) {
  send('POST', `/api/kadr/close?previous=${encodeURIComponent(was.previous || '')}`).catch(() => {});
}

function cancel() {
  const was = stop();
  if (!was) return;
  release(was);
  if (was.prev) { state.sheet = was.prev; hooks.render(); }
}

async function shoot() {
  if (!kv) return;
  // What is visible (digital zoom), or the drawn rectangle inside it.
  const frac = (px, py) => [(px - kv.tx) / (kv.W * kv.z), (py - kv.ty) / (kv.H * kv.z)];
  const rect = kv.rect && kv.rect.x1 - kv.rect.x0 > 8 && kv.rect.y1 - kv.rect.y0 > 8 ? kv.rect : {x0: 0, y0: 0, x1: kv.W, y1: kv.H};
  const [x0, y0] = frac(rect.x0, rect.y0);
  const [x1, y1] = frac(rect.x1, rect.y1);
  const box = {x0, y0, x1, y1};
  const was = stop();
  toast(t('vf.taking'));
  const q = new URLSearchParams({camera: was.camera, ...Object.fromEntries(Object.entries(box).map(([k, v]) => [k, v.toFixed(4)]))});
  try {
    const r = await fetch(`/api/kadr/shot?${q}`, {method: 'POST'});
    if (!r.ok) {
      let detail = String(r.status);
      try { detail = (await r.json()).detail || detail; } catch { /* no body */ }
      throw new Error(detail);
    }
    const blob = await r.blob();
    if (was.onShot) {
      // The caller sends it (the shared photo window): the photo as a file, nothing else here.
      await was.onShot(new File([blob], `kadr-${was.camera}.jpg`, {type: 'image/jpeg'}));
      return;
    }
    const form = new FormData();
    form.append('photo', new File([blob], `kadr-${was.camera}.jpg`, {type: 'image/jpeg'}));
    if (was.purpose.kind === 'shot') form.append('parent_id', String(was.purpose.iid));
    const out = await send('POST', '/api/intake/photo', form);
    toast(was.purpose.kind === 'shot' ? t('thing.shot_added', {n: 1}) : t('add.photo_sent', {label: out.label ? ` ${out.label}` : ''}));
    const iid = was.purpose.kind === 'shot' ? was.purpose.iid : out.id;
    await loadAdd();
    state.sheet = {kind: 'thing', iid: add.items.some((i) => i.id === iid) ? iid : out.id};
    const host = $('sheet');
    if (host) host.dataset.kind = '';
    hooks.render();
  } catch (error) {
    toast(t('vf.failed', {error: error.message}), true);
    if (was.prev) { state.sheet = was.prev; hooks.render(); }
  } finally {
    release(was);
  }
}

/* --- camera controls: the Camera module's own panel ---------------------- */

async function loadControls() {
  const mine = kv;
  try {
    const list = await fetch('/api/hub/modules/camera/call/cameras', {cache: 'no-store'}).then((r) => r.json());
    C.cams = list.cameras || [];
    await loadState();
  } catch {
    C.st = null;
  }
  if (kv !== mine) return;
  elsewhere.update = drawControls;
  drawControls();
}

function drawControls() {
  const el = $('vf-ctl');
  if (!el || !kv) { elsewhere.update = null; return; }
  if (!C.st) { el.innerHTML = `<p class="sm mut">${esc(t('vf.no_controls'))}</p>`; return; }
  // The exposure panel stays as it is while a slider in it is being moved.
  const peek = $('cam-peek');
  const peekOpen = peek && !peek.hidden;
  if (peekOpen && peek.contains(document.activeElement)) return;
  const html = controlsHtml();
  if (el.dataset.html !== html) {
    el.dataset.html = html;
    el.innerHTML = html;
  }
  if (peekOpen) {
    const p = $('cam-peek');
    p.hidden = false;
    p.innerHTML = exposureHtml();
  }
}

function drawRect() {
  const el = $('vf-rect');
  if (!el) return;
  const r = kv?.rect;
  el.hidden = !r;
  if (r) Object.assign(el.style, {left: `${r.x0}px`, top: `${r.y0}px`, width: `${r.x1 - r.x0}px`, height: `${r.y1 - r.y0}px`});
}

function setCrop(on) {
  kv.cropOn = on;
  if (!on) { kv.rect = null; kv.drag = null; drawRect(); }
  $('vf-crop')?.classList.toggle('on', on);
  const hint = $('vf-hint');
  if (hint) hint.textContent = t(on ? 'vf.crop_hint' : 'vf.hint');
}

export function makeActions() {
  return {
    'vf-crop': () => { if (kv) setCrop(!kv.cropOn); return false; },
    'vf-add': () => { benchPhoto({kind: 'new'}); return false; },
    'vf-open': (v) => { const s = state.sheet; openViewer(s.purpose, v, s.prev, pickShot); return false; },
    'vf-back': () => { state.sheet = state.sheet.prev; },
    'vf-cancel': () => { cancel(); return false; },
    'vf-window': () => { if (!openCamWindow()) toast(t('win.blocked'), true); return false; },
    'vf-shoot': () => { shoot(); return false; },
    'vf-zoom': (v) => { if (kv) zoom(Number(v)); return false; },
  };
}
