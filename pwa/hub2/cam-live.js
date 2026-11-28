/* Camera module — the live view (Kadr's "Na żywo", see docs/16-kadr-funkcje.md 1.2). */

import {cssVar, esc, icon, loading, runWrite} from './core.js';
import {HM, dateTime, number, t} from './i18n.js';
import Viewer from './viewer.js';
import {play} from './fx.js';
import {
  C, call, camName, camThumb, caps, copyBtn, hook, isNew, liveSrc, LIVE_W, loadPhotos, loadState, openCamWindow, pushUndo, q, run, say,
  statusBar, store, thumbUrl,
} from './cam-core.js';

let V = null;
let host = null;
let cursorCell = '';

const LABEL_SIZE = 18;

/* --- pieces ---------------------------------------------------------------- */

function camTiles() {
  const tiles = C.cams.map((c, i) => {
    const on = c.id === C.st?.camera;
    const kind = c.kind === 'network-mjpeg' ? t('cam.kind.net') : c.capabilities?.pan ? t('cam.kind.gimbal') : t('cam.kind.plain');
    return `<button class="camtile${on ? ' on' : ''}${c.connected ? '' : ' off'}" data-act="cam-switch" data-v="${esc(c.id)}" ${c.connected ? '' : 'disabled'}>
      <span class="ctimg"><img src="${camThumb(c.id)}" alt="" onerror="this.remove()">${on ? `<span class="tally">${esc(t('cam.on_air'))}</span>` : ''}</span>
      <span class="row"><b class="grow">${esc(c.name)}</b><span class="kbd">${i + 1}</span></span>
      <span class="sm mut">${esc(c.connected ? kind : t('cam.not_connected'))}</span></button>`;
  }).join('');
  const waiting = C.boards.find((b) => b.status === 'waiting');
  return `${tiles}
    <a class="btn" href="#/module/camera/settings">${icon('plus')}${esc(t('cam.add_camera'))}</a>
    ${waiting ? `<div class="card col" style="gap:6px;padding:12px"><span class="sm">${esc(t('cam.waiting_board', {id: waiting.id}))}</span>
      <code class="pre">/odzysk ${esc(waiting.id)}</code>${copyBtn(`/odzysk ${waiting.id}`)}</div>` : ''}`;
}

function toolbar() {
  const c = caps();
  const tool = (k, ic, key) => `<button data-act="cam-tool" data-v="${k}" class="${C.tool === k ? 'on' : ''}">${ic} ${esc(t(`cam.tool.${k}`))} <span class="kbd">${key}</span></button>`;
  const tip = C.wz ? t(C.wz.extra ? 'cam.tip.wz_extra' : 'cam.tip.wz') : t(`cam.tip.${C.tool}`);
  return `<div class="row wrap toolbar">
      <div class="seg">${tool('marker', '◆', 'Z')}${c.pan ? tool('aim', '⌖', 'C') : ''}${tool('crop', '⬚', 'W')}</div>
      <span class="sm grow ${C.wz ? 'tt' : 'mut'}" id="cam-tip">${esc(tip)}</span>
      <div class="row" style="gap:4px"><button class="btn icon" data-act="cam-vzoom" data-v="0.8" aria-label="−">−</button>
        <span class="sm" id="cam-vz" style="min-width:44px;text-align:center">${Math.round((V?.z || 1) * 100)}%</span>
        <button class="btn icon" data-act="cam-vzoom" data-v="1.25" aria-label="+">+</button>
        <button class="btn" data-act="cam-vzoom" data-v="1">1:1</button></div>
      <button class="btn${C.gridOn ? ' on' : ''}" data-act="cam-grid">${esc(t('cam.grid', {c: C.st?.cols || 12, r: C.st?.rows || 8}))}</button>
      <button class="btn" data-act="cam-window" data-tip="${esc(t('win.open_tip'))}">${icon('next')}${esc(t('win.open'))}</button>
    </div>`;
}

function hudTL() {
  const st = C.st;
  const c = caps();
  if (!st) return '';
  const bits = [`<span>${esc(camName(st.camera).toUpperCase())}</span>`];
  if (c.modes) bits.push(`<span>${esc(t(`cam.mode.${st.mode}`).toUpperCase())}</span>`);
  if (c.zoom) bits.push(`<span>${esc(t('cam.zoom_hud', {z: number(st.zoom)}))}</span>`);
  if (st.rotate) bits.push(`<span>↻ ${number(st.rotate)}°</span>`);
  return bits.join('');
}

function bar(value, range, label) {
  const [a, b] = range;
  const pct = Math.max(0, Math.min(100, ((value - a) / (b - a)) * 100));
  const atEnd = value <= a + 0.5 || value >= b - 0.5;
  return `<div class="col" style="gap:4px"><div class="row sm"><span class="grow mut">${esc(label)}</span><b class="${atEnd ? 'vt' : ''}">${number(Math.round(value))}°</b></div>
    <div class="posbar${atEnd ? ' end' : ''}"><i style="left:${pct}%"></i></div></div>`;
}

function controls() {
  const st = C.st;
  const c = caps();
  if (!st) return `${loading()}`;
  const model = C.cams.find((x) => x.id === st.camera)?.model || camName(st.camera);
  const out = [`<span class="lbl">${esc(t('cam.control', {model}))}</span>`];
  const hw = c.pan || c.zoom || c.modes || c.focus || c.image || c.exposure;
  if (!hw) out.push(`<div class="card col" style="gap:6px;padding:12px"><b>${esc(t('cam.no_hw'))}</b><span class="sm mut">${esc(t(st.camera === 'mikroskop' ? 'cam.no_hw_micro' : 'cam.no_hw_hint'))}</span></div>`);
  if (c.pan) {
    const pan = st.pan_deg ?? 0;
    const tilt = st.tilt_deg ?? 0;
    const dis = (cond) => (cond ? 'disabled' : '');
    const steps = [1, 5, 15].map((s) => `<button data-act="cam-step" data-v="${s}" class="${C.step === s ? 'on' : ''}">${s}°</button>`).join('');
    out.push(`<section class="col" style="gap:8px"><div class="row"><span class="lbl grow">${esc(t('cam.move'))}</span><span class="sm mut">${esc(t('cam.step_hint', {s: C.step}))}</span></div>
      <div class="row" style="gap:14px;align-items:center">
        <div class="pad">
          <span></span><button class="btn icon" data-act="cam-move" data-v="0,1" ${dis(tilt >= c.tilt[1] - 0.5)} aria-label="${esc(t('cam.up'))}">▲</button><span></span>
          <button class="btn icon" data-act="cam-move" data-v="-1,0" ${dis(pan <= c.pan[0] + 0.5)} aria-label="${esc(t('cam.left'))}">◀</button>
          <span></span>
          <button class="btn icon" data-act="cam-move" data-v="1,0" ${dis(pan >= c.pan[1] - 0.5)} aria-label="${esc(t('cam.right'))}">▶</button>
          <span></span><button class="btn icon" data-act="cam-move" data-v="0,-1" ${dis(tilt <= c.tilt[0] + 0.5)} aria-label="${esc(t('cam.down'))}">▼</button><span></span>
        </div>
        <div class="col grow" style="gap:10px">${bar(pan, c.pan, t('cam.pan'))}${bar(tilt, c.tilt, t('cam.tilt'))}</div>
      </div>
      <div class="row wrap" style="gap:16px"><div class="seg">${steps}</div>
        <button class="btn" data-act="cam-home" data-tip="${esc(t('cam.home_tip'))}">⌂ ${esc(t('cam.home'))}</button>
        <button class="btn quiet" data-act="cam-home-save" data-tip="${esc(t('cam.home_save_tip'))}">${esc(t('cam.home_save'))}</button></div></section>`);
  }
  if (c.zoom) {
    out.push(`<section class="col" style="gap:6px"><div class="row"><span class="lbl grow">${esc(t('cam.zoom'))}</span><b>${esc(t('cam.zoom_x', {z: number(st.zoom)}))}</b></div>
      <input type="range" min="${c.zoom[0]}" max="${c.zoom[1]}" step="0.1" value="${st.zoom}" data-cam="zoom" data-nodirty aria-label="${esc(t('cam.zoom'))}">
      <span class="sm mut">${esc(t('cam.zoom_note'))}</span></section>`);
  }
  if (c.modes || c.focus) {
    const parts = [];
    if (c.modes) parts.push(`<div class="seg">${c.modes.slice().sort((a) => (a === 'overhead' ? -1 : 1)).map((m) => `<button data-act="cam-mode" data-v="${m}" class="${st.mode === m ? 'on' : ''}">${esc(t(`cam.mode_long.${m}`))}</button>`).join('')}</div>`);
    if (c.focus) {
      parts.push(`<div class="seg"><button data-act="cam-af" data-v="1" class="${st.autofocus ? 'on' : ''}">${esc(t('cam.focus_auto'))}</button><button data-act="cam-af" data-v="0" class="${st.autofocus ? '' : 'on'}">${esc(t('cam.focus_manual'))}</button></div>`);
      if (!st.autofocus) {
        const [a, b] = c.focus_range || [0, 100];
        parts.push(`<label class="col sm" style="gap:4px"><span class="mut">${esc(t('cam.focus_value'))} · ${number(st.focus)}</span><input type="range" min="${a}" max="${b}" value="${st.focus}" data-cam="focus" data-nodirty></label>`);
      }
    }
    if (c.modes && st.mode === 'overhead' && c.pan) parts.push(`<span class="sm mut">${esc(t('cam.overhead_hint'))}</span>`);
    out.push(`<section class="col" style="gap:8px"><span class="lbl">${esc(t('cam.mode_focus'))}</span>${parts.join('')}</section>`);
  }
  if (c.image || c.exposure || c.white_balance) {
    const presets = presetList(st.camera);
    const ex = st.exposure;
    const summary = ex ? (ex.auto === false ? `ISO ${ex.iso} · 1/${ex.shutter}` : t('cam.ex_auto', {c: ex.comp})) : '';
    out.push(`<section class="col" style="gap:8px"><span class="lbl">${esc(t('cam.image'))}</span>
      <div class="row wrap">${presets.map((p, i) => `<button class="btn" data-act="cam-preset" data-v="${i}">${esc(p.name)}</button>`).join('')}</div>
      <button class="btn" data-act="cam-preset-save">${icon('plus')}${esc(t('cam.preset_save'))}</button>
      <button class="btn rowbtn" data-act="cam-exposure"><span class="grow">${esc(t('cam.exposure'))}</span><span class="sm mut">${esc(summary)} ›</span></button></section>`);
  }
  if (c.software_rotate) {
    // −90 / −1 / ◀ step ▶ / +1 / +90; the step is typed in (5° by default).
    const btn = (d, label) => `<button class="btn" data-act="cam-rotate" data-v="${d}">${label}</button>`;
    const step = store.get('rotStep', 5);
    out.push(`<section class="col rotrow" style="gap:8px"><div class="row"><span class="lbl grow">${esc(t('cam.sw_rotate'))}</span><b>${number(st.rotate || 0)}°</b>
        <button class="btn quiet" data-act="cam-rotate" data-v="0">${esc(t('cam.rot_reset'))}</button></div>
      <div class="row" style="gap:6px">
        <button class="btn icon" data-act="cam-rotate-step" data-v="-1" aria-label="${esc(t('cam.rot_left'))}">◀</button>
        <label class="rotstep"><input class="inp num" type="number" min="1" max="180" value="${step}" data-rotstep data-nodirty aria-label="${esc(t('cam.rot_step'))}">°</label>
        <button class="btn icon" data-act="cam-rotate-step" data-v="1" aria-label="${esc(t('cam.rot_right'))}">▶</button></div>
      <div class="row" style="gap:6px">${btn(-90, '−90°')}${btn(-1, '−1°')}${btn(1, '+1°')}${btn(90, '+90°')}</div>
      <span class="sm mut">${esc(t('cam.sw_rotate_note'))}</span></section>`);
  }
  return out.join('');
}

export function presetList(camId) {
  return C.presets[camId] || [{name: 'Ring LED'}, {name: t('cam.preset_day')}];
}

function strip() {
  const last = C.photos.slice(0, 10).map((p) => {
    const meta = p.recovery ? t('cam.k.recovery') : p.source === 'crop' ? t('cam.k.crop_of', {id: p.parent || ''}) : `${camName(p.camera)}${p.markers?.length ? ` · ◆${p.markers.length}` : ''}`;
    return `<button class="stripph${isNew(p.id) ? ' new' : ''}" data-act="cam-open" data-v="${esc(p.id)}"><img loading="lazy" src="${thumbUrl(p.id)}" alt="">
      <span class="sm"><b>${esc(p.id)}</b> <span class="mut">${esc(meta)}</span></span></button>`;
  }).join('');
  const li = C.lastIntake;
  return `<button class="btn pri big shutter" data-act="cam-shoot" ${C.busy ? 'disabled' : ''}>${icon('camera')}${esc(t(C.wz ? 'cam.shoot_wz' : 'cam.shoot'))} <span class="kbd">${esc(t('cam.space'))}</span></button>
    <label class="btn stack">⇪ ${esc(t('cam.upload'))}<span class="sm mut">${esc(t('cam.upload_sub'))}</span>
      <input type="file" accept="image/*" multiple data-upload="cam-upload" hidden></label>
    <button class="btn stack" data-act="cam-newboard">${esc(t('cam.to_recovery'))}<span class="sm mut">${esc(t('cam.to_recovery_sub'))}</span></button>
    <button class="btn stack${C.wz && !C.wz.extra ? ' on' : ''}" data-act="cam-wz" data-v="0" data-tip="${esc(t('cam.to_add_tip'))}" aria-pressed="${Boolean(C.wz && !C.wz.extra)}">${esc(t('cam.to_add'))}<span class="sm ${C.wz && !C.wz.extra ? 'tt' : 'mut'}">${esc(t(C.wz && !C.wz.extra ? 'cam.wz_on' : 'cam.to_add_sub'))}</span></button>
    ${li ? `<button class="btn stack${C.wz?.extra ? ' on' : ''}" data-act="cam-wz" data-v="1" aria-pressed="${Boolean(C.wz?.extra)}">+ ${esc(t('cam.extra_shot'))}<span class="sm ${C.wz?.extra ? 'tt' : 'mut'}">${esc(C.wz?.extra ? t('cam.wz_on') : t('cam.extra_to', {n: li.n, id: li.id}))}</span></button>` : ''}
    <div class="row strip">${last}</div>
    <a class="btn quiet" href="#/module/camera/photos">${esc(t('cam.all_photos'))} ›</a>`;
}

function exposurePanel() {
  const st = C.st;
  const c = caps();
  if (!st) return '';
  const ex = st.exposure || {};
  const im = st.image || {};
  const out = [`<div class="row"><h3 class="h3 grow">${esc(t('cam.exposure_title', {cam: camName(st.camera)}))}</h3><button class="btn quiet icon" data-act="cam-exposure" aria-label="×">${icon('close')}</button></div>`];
  if (c.exposure) {
    const manualOk = String(c.exposure).includes('manual');
    out.push(`<div class="seg"><button data-act="cam-ex-mode" data-v="1" class="${ex.auto !== false ? 'on' : ''}">${esc(t('cam.ex_auto_mode'))}</button>
      ${manualOk ? `<button data-act="cam-ex-mode" data-v="0" class="${ex.auto === false ? 'on' : ''}">${esc(t('cam.ex_manual_mode'))}</button>` : ''}</div>`);
    if (ex.auto === false) {
      out.push(slider('iso', 'ISO', ex.iso ?? 400, c.iso || [100, 3200], 'ex'));
      out.push(slider('shutter', t('cam.shutter'), ex.shutter ?? 100, c.shutter_1_over || [30, 2000], 'ex', '1/'));
    } else {
      out.push(slider('comp', t('cam.ex_comp'), ex.comp ?? 50, [0, 100], 'ex'));
    }
  }
  for (const key of c.image || []) out.push(slider(key, t(`cam.img.${key}`), im[key] ?? 50, [0, 100], 'img'));
  if (c.white_balance) {
    const auto = im.white_balance_automatic !== 0;
    out.push(`<div class="seg"><button data-act="cam-wb" data-v="1" class="${auto ? 'on' : ''}">${esc(t('cam.wb_auto'))}</button><button data-act="cam-wb" data-v="0" class="${auto ? '' : 'on'}">${esc(t('cam.wb_manual'))}</button></div>`);
    out.push(slider('white_balance_temperature', `${t('cam.wb_k')}${auto ? ` — ${t('cam.wb_switch')}` : ''}`, im.white_balance_temperature ?? 4000, c.white_balance, 'img'));
  }
  out.push(`<div class="row end"><button class="btn" data-act="cam-img-reset">${esc(t('cam.defaults'))}</button><button class="btn pri" data-act="cam-exposure">${esc(t('cam.done'))}</button></div>`);
  return out.join('');
}

function slider(key, label, value, [a, b], kind, prefix = '') {
  return `<label class="col sm" style="gap:4px"><span class="row"><span class="grow mut">${esc(label)}</span><b>${prefix}${esc(value)}</b></span>
    <input type="range" min="${a}" max="${b}" value="${value}" data-cam="${kind}:${key}" data-nodirty></label>`;
}

/* --- drawing --------------------------------------------------------------- */

function draw(ctx, W, H, z) {
  const st = C.st;
  if (!st) return;
  if (C.overlays) {
    if (C.gridOn) Viewer.drawGrid(ctx, W, H, z, st.cols || 12, st.rows || 8);
    for (const m of st.markers || []) Viewer.drawMarker(ctx, W, H, z, m, LABEL_SIZE);
  }
  if (C.wzRect) Viewer.drawRect(ctx, W, H, z, C.wzRect, cssVar('--teal', '#2E8C86'), t('cam.wz_rect'));
}

/* Smooth or sharp: the preview runs at 1920 px and every camera frame; zoomed
 * in so far that the screen shows more pixels than that, it switches to the
 * camera's own size (slower), and back when zoomed out. */
let sharp = false;
function sharpen(z, camWidth) {
  if (!V || !V.W || camWidth <= LIVE_W || !/\/stream\?/.test(V.img.getAttribute('src') || '')) return;
  const shown = V.W * z * (window.devicePixelRatio || 1);
  const want = sharp ? shown > LIVE_W * 1.1 : shown > LIVE_W * 1.35;
  if (want === sharp) return;
  sharp = want;
  V.img.src = liveSrc(sharp);
}

export function build(el) {
  host = el;
  sharp = false;
  if (V) { V.destroy(); V = null; }
  const c = C.cams.find((x) => x.id === C.st?.camera);
  const res = c?.resolution || [1920, 1080];
  el.innerHTML = `<div class="camgrid">
      <aside class="col camlist" id="cam-tiles" style="gap:8px">${camTiles()}</aside>
      <div class="col" style="gap:10px;min-width:0"><div id="cam-toolbar">${toolbar()}</div><div class="viewerhost" id="cam-viewer"></div></div>
      <aside class="col" style="gap:16px"><div class="card col" id="cam-controls" style="gap:16px">${controls()}</div></aside>
    </div>
    <div class="camstrip" id="cam-strip">${strip()}</div>
    ${statusBar(statusRight())}
    <div class="peek card col" id="cam-peek" hidden style="gap:12px"></div>`;
  V = new Viewer(document.getElementById('cam-viewer'), {
    src: c?.connected === false ? '' : liveSrc(),
    aspect: res[0] / res[1],
    rotate: C.st?.rotate || 0,
    cols: () => C.st?.cols || 12,
    rows: () => C.st?.rows || 8,
    rulers: true,
    // Live view fills the window; keep the photo strip and status bar visible.
    fill: () => ['cam-strip', 'cam-status'].reduce((n, id) => {
      const e = document.getElementById(id);
      return n + (e ? (e.closest('.cambar') || e).offsetHeight : 0);
    }, 40),
    draw,
    rectMode: () => C.tool === 'crop' || Boolean(C.wz),
    onTap,
    onRect,
    onHover: (f) => { cursorCell = f ? Viewer.cellName(f, C.st?.cols || 12, C.st?.rows || 8) : ''; V?.setHud('tr', cursorCell ? `<span>${esc(t('cam.cursor', {cell: cursorCell}))}</span>` : ''); },
    onZoom: (z) => { const e = document.getElementById('cam-vz'); if (e) e.textContent = `${Math.round(z * 100)}%`; sharpen(z, res[0]); },
  });
  V.setHud('tl', hudTL());
  if (c && !c.connected) V.setHud('bl', `<span>${esc(t('cam.no_answer', {name: c.name}))}</span>`);
}

function statusRight() {
  const c = C.cams.find((x) => x.id === C.st?.camera);
  if (!c) return '';
  const res = c.resolution ? `${c.resolution[0]}×${c.resolution[1]}` : '';
  const pose = c.capabilities?.pan && C.st ? ` · ${number(Math.round(C.st.pan_deg ?? 0))}° / ${number(Math.round(C.st.tilt_deg ?? 0))}°` : '';
  return esc(res + pose);
}

/** Update everything around the live image (the stream is not touched). */
/** Another screen showing these controls (the photo viewfinder) redraws
 * them after every camera call. */
export const elsewhere = {update: null};

/** The live view's camera controls and exposure panel, for the viewfinder. */
export const exposureHtml = () => exposurePanel();

export function controlsHtml() {
  return `${controls()}<div class="peek card col" id="cam-peek" hidden style="gap:12px"></div>`;
}

export function update() {
  elsewhere.update?.();
  if (!host?.isConnected || !V) return;
  const set = (id, html) => { const e = document.getElementById(id); if (e && e.innerHTML !== html) e.innerHTML = html; };
  set('cam-tiles', camTiles());
  set('cam-toolbar', toolbar());
  set('cam-controls', controls());
  set('cam-strip', strip());
  const peek = document.getElementById('cam-peek');
  if (peek && !peek.hidden && !peek.contains(document.activeElement)) peek.innerHTML = exposurePanel();
  V.setHud('tl', hudTL());
  V.setRotate(C.st?.rotate || 0);
  V.render();
  const right = host.querySelector('.cambar > .mut:last-child');
  if (right) right.innerHTML = statusRight();
}

export function leave() {
  if (V) { V.destroy(); V = null; }
  host = null;
}

/* --- actions --------------------------------------------------------------- */

async function after(work, msg = '', lock = '') {
  const out = await run(work, msg, lock);
  if (out) {
    if (out.camera !== undefined && out.markers !== undefined) C.st = out; else await loadState();
  }
  update();
  return out;
}

async function onTap(x, y) {
  if (C.tool === 'aim' && caps().pan) {
    await after(() => call(`aim?${q({x: x.toFixed(4), y: y.toFixed(4)})}`, 'POST'), t('cam.aimed'));
    return;
  }
  if (C.tool !== 'marker' || C.wz) return;
  const before = (C.st?.markers || []).map((m) => ({...m}));
  const W = V.W;
  const H = V.H;
  const hit = before.find((m) => Math.abs((m.x - x) * W) + Math.abs((m.y - y) * H) < ((LABEL_SIZE + 4) / V.z) * 1.2);
  const next = hit ? before.filter((m) => m !== hit) : [...before, {x: +x.toFixed(4), y: +y.toFixed(4), n: Math.max(0, ...before.map((m) => m.n)) + 1}];
  const out = await after(() => call('markers/set', 'POST', next));
  if (out) pushUndo(t(hit ? 'cam.u.marker_del' : 'cam.u.marker_add'), () => call('markers/set', 'POST', before).then(() => loadState()));
}

async function onRect(r) {
  if (C.wz) {
    C.wzRect = r;
    V.render();
    return;
  }
  if (C.tool === 'crop') await capture({rect: r, via: 'crop'});
}

/** Take a photo; returns the meta of the saved photo (the crop, when a region was given). */
export async function capture({rect = null, via = ''} = {}) {
  if (C.busy) return null;
  C.busy = true;
  // The flash is the click's own answer, on the frame, before the server says anything (120 ms, opacity only).
  play(host?.querySelector('#cam-viewer'), 'fx-shutter');
  update();
  const region = rect || (V && V.z > 1.01 ? V.visible() : null);
  const params = region ? {x0: region[0].toFixed(4), y0: region[1].toFixed(4), x1: region[2].toFixed(4), y1: region[3].toFixed(4)} : {};
  if (via) params.via = via;
  const p = await run(() => call(`photos/capture${Object.keys(params).length ? `?${q(params)}` : ''}`, 'POST'), '', 'capture');
  C.busy = false;
  if (p) {
    await loadPhotos();
    C.newIds.set(p.id, Date.now());
    if (p.parent) C.newIds.set(p.parent, Date.now());
    const ids = p.parent ? [p.id, p.parent] : [p.id];
    pushUndo(t('cam.u.photo', {id: p.id}), () => call('photos/delete-many', 'POST', ids).then(() => loadPhotos()));
    if (!C.wz) {
      say(`${esc(t('cam.saved', {id: p.id, time: dateTime(new Date(), HM)}))}${p.parent ? ` · ${esc(t('cam.saved_part', {parent: p.parent}))}` : ''}
        <button class="btn quiet" data-act="cam-send" data-v="${esc(p.id)}">${esc(t('cam.send_add'))}</button>
        <button class="btn quiet" data-act="cam-open" data-v="${esc(p.id)}">${esc(t('cam.open'))}</button>`);
    }
  }
  update();
  // The new thumbnail drops onto the strip (the strip was just redrawn, so the element is the real one).
  if (p) play(document.querySelector(`#cam-strip .stripph[data-v="${CSS.escape(String(p.id))}"]`), 'fx-drop');
  return p;
}

/** Send a photo to the Add queue; `extra` = one more shot of the last item. */
export async function sendToAdd(id, extra = false) {
  const li = C.lastIntake;
  const parent = extra && li ? li.n : null;
  const out = await run(() => call(`photos/${encodeURIComponent(id)}/to-warsztat${parent ? `?parent=${parent}` : ''}`, 'POST'), '', 'to-warsztat');
  if (!out) {
    if (extra) { C.lastIntake = null; store.set('lastIntake', null); }
    return null;
  }
  const p = C.photos.find((x) => x.id === id);
  if (p) (p.warsztat ||= []).push({intake_id: out.intake_id, extra_shot: Boolean(parent)});
  C.lastIntake = {n: out.intake_id, id: parent ? li.id : id, shots: out.shots};
  store.set('lastIntake', C.lastIntake);
  say(`${esc(parent ? t('cam.sent_extra', {id, n: out.intake_id, k: out.shots}) : t('cam.sent_item', {id, n: out.intake_id}))}
    <a class="btn quiet" href="#/add/item/${out.intake_id}">${esc(t('cam.open_item'))}</a>`);
  return out;
}

async function wzShoot(shift = false) {
  if (C.wz?.busy) return;
  C.wz.busy = true;
  const p = await capture({rect: C.wzRect, via: 'wz'});
  if (p) await sendToAdd(p.id, C.wz.extra || shift);
  if (C.wz) C.wz.busy = false;
  C.wzRect = null;
  update();
}

let timers = {};
function debounce(key, ms, fn) {
  clearTimeout(timers[key]);
  timers[key] = setTimeout(fn, ms);
}

export function makeActions() {
  const quiet = (fn) => async (v, el, ev) => { await fn(v, el, ev); update(); return false; };
  return {
    'cam-switch': quiet(async (v) => {
      const cam = C.cams.find((c) => c.id === v);
      if (!cam?.connected) { say(esc(t('cam.disconnected', {name: cam?.name || v})), true); return; }
      if (v === C.st?.camera) return;
      await after(() => call(`camera?name=${encodeURIComponent(v)}`, 'POST'), '', 'switch');
      hook.rebuild?.();
    }),
    'cam-tool': quiet((v) => { C.tool = v; C.wzRect = null; }),
    'cam-window': quiet(() => { if (!openCamWindow()) say(esc(t('win.blocked')), true); }),
    'cam-vzoom': quiet((v) => { if (Number(v) === 1) V?.reset(); else V?.zoomBy(Number(v)); }),
    'cam-grid': quiet(() => {
      // The same button sits on the live view and on a photo: repaint whichever
      // is open (V is only the live viewer) and light the button.
      C.gridOn = !C.gridOn;
      store.set('grid', C.gridOn);
      V?.render();
      hook.paint();
      for (const b of document.querySelectorAll('[data-act="cam-grid"]')) b.classList.toggle('on', C.gridOn);
    }),
    'cam-step': quiet((v) => { C.step = Number(v); }),
    'cam-move': quiet(async (v) => {
      const [p, tl] = v.split(',').map(Number);
      await after(() => call(`move?${q({pan: p * C.step, tilt: tl * C.step, raw: 1})}`, 'POST'));
    }),
    'cam-home': quiet(() => after(() => call('home', 'POST'))),
    'cam-home-save': quiet(() => after(() => call('work-pose', 'POST'), t('cam.home_saved'), 'home-save')),
    'cam-mode': quiet((v) => after(() => call(`mode?name=${encodeURIComponent(v)}`, 'POST'))),
    'cam-af': quiet((v) => after(() => call(`autofocus?on=${v}`, 'POST'))),
    'cam-rotate-step': quiet(async (v, el) => {
      const input = el.closest('.rotrow')?.querySelector('[data-rotstep]');
      const step = Math.min(180, Math.max(1, Math.round(Number(input?.value) || 5)));
      store.set('rotStep', step);
      await makeActions()['cam-rotate'](String(Number(v) * step));
    }),
    'cam-rotate': quiet(async (v) => {
      const d = Number(v);
      let nv = d === 0 ? 0 : (((C.st?.rotate || 0) + d) % 360 + 360) % 360;
      if (nv > 180) nv -= 360;
      await after(() => call(`rotate?deg=${nv}`, 'POST'));
    }),
    'cam-shoot': quiet(async (v, el, ev) => { if (C.wz) await wzShoot(ev?.shiftKey); else await capture(); }),
    'cam-wz': quiet((v) => {
      const extra = v === '1';
      if (extra && !C.lastIntake) return;
      C.wz = C.wz && Boolean(C.wz.extra) === extra ? null : {extra};
      C.wzRect = null;
      store.set('wz', C.wz ? {extra} : null);
      V?.render();
    }),
    'cam-send': quiet((v) => sendToAdd(v)),
    'cam-exposure': quiet(() => {
      const peek = document.getElementById('cam-peek');
      if (!peek) return;
      peek.hidden = !peek.hidden;
      if (!peek.hidden) peek.innerHTML = exposurePanel();
    }),
    'cam-ex-mode': quiet(async (v) => {
      const ex = C.st?.exposure || {};
      const params = v === '1' ? {auto: 1, comp: ex.comp ?? 50} : {auto: 0, iso: ex.iso || 400, shutter: ex.shutter || 100};
      await after(() => call(`exposure?${q(params)}`, 'POST'));
      document.getElementById('cam-peek').innerHTML = exposurePanel();
    }),
    'cam-wb': quiet(async (v) => {
      await after(() => call(`image?white_balance_automatic=${v}`, 'POST'));
      document.getElementById('cam-peek').innerHTML = exposurePanel();
    }),
    'cam-img-reset': quiet(async () => {
      await after(() => call('image?reset=1', 'POST'));
      document.getElementById('cam-peek').innerHTML = exposurePanel();
    }),
    'cam-preset': quiet(async (v) => {
      const p = presetList(C.st.camera)[Number(v)];
      if (!p) return;
      // Two writes, one preset: held as a whole, each write still reports its own failure.
      await runWrite(async () => {
        if (p.image) await run(() => call(`image?${q(p.image)}`, 'POST'));
        if (p.exposure) await run(() => call(`exposure?${q(p.exposure)}`, 'POST'));
        await loadState();
        say(esc(t('cam.preset_applied', {name: p.name})));
      }, {lock: 'cam:preset'});
    }),
  };
}

/* Sliders: zoom, focus, exposure and image values, sent after a short pause. */
document.addEventListener('input', (event) => {
  const key = event.target.dataset?.cam;
  if (!key || !C.st) return;
  const v = event.target.value;
  const label = event.target.closest('label')?.querySelector('b');
  if (label) label.textContent = (key.endsWith('shutter') ? '1/' : '') + v;
  if (key === 'zoom') {
    debounce('zoom', 250, () => after(() => call(`zoom?z=${v}`, 'POST')));
  } else if (key === 'focus') {
    debounce('focus', 150, () => after(() => call(`focus?value=${v}`, 'POST')));
  } else if (key.startsWith('ex:')) {
    const ex = {...(C.st.exposure || {})};
    ex[key.slice(3)] = Number(v);
    const params = ex.auto === false ? {auto: 0, iso: ex.iso, shutter: ex.shutter} : {auto: 1, comp: ex.comp};
    debounce('ex', 200, () => after(() => call(`exposure?${q(params)}`, 'POST')));
  } else if (key.startsWith('img:')) {
    debounce(key, 200, () => after(() => call(`image?${key.slice(4)}=${v}`, 'POST')));
  }
});

/** Keyboard on the live view; returns true when the key was used. */
export function onKey(event) {
  const k = event.key;
  if (event.code === 'Space') {
    if (event.repeat) return true;
    if (C.wz) wzShoot(event.shiftKey); else capture();
    return true;
  }
  const c = caps();
  if (/^[1-9]$/.test(k)) {
    const cam = C.cams[Number(k) - 1];
    if (cam) makeActions()['cam-switch'](cam.id);
    return true;
  }
  if (k === 'm' || k === 'M') {
    const list = C.cams.filter((x) => x.connected);
    const i = list.findIndex((x) => x.id === C.st?.camera);
    const next = list[(i + 1) % list.length];
    if (next) makeActions()['cam-switch'](next.id);
    return true;
  }
  const tools = {z: 'marker', c: 'aim', w: 'crop'};
  if (tools[k.toLowerCase()] && (k.toLowerCase() !== 'c' || c.pan)) { C.tool = tools[k.toLowerCase()]; update(); return true; }
  if (k === 'g' || k === 'G') { C.gridOn = !C.gridOn; store.set('grid', C.gridOn); V?.render(); update(); return true; }
  if (k === 'h' || k === 'H') { C.overlays = !C.overlays; V?.render(); say(esc(t(C.overlays ? 'cam.overlays_on' : 'cam.overlays_off'))); return true; }
  const arrows = {ArrowUp: '0,1', ArrowDown: '0,-1', ArrowLeft: '-1,0', ArrowRight: '1,0'};
  if (arrows[k] && c.pan) { makeActions()['cam-move'](arrows[k]); return true; }
  if (k === 'Escape' && C.wzRect) { C.wzRect = null; V?.render(); return true; }
  return false;
}
