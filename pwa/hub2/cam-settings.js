/* Camera module — settings: cameras, photo folder, grid, image presets,
 * shortcuts and the module's API (Kadr's "Ustawienia" and "Pomoc",
 * docs/16-kadr-funkcje.md 1.6, 1.7, 2.21, 2.22). */

import {confirmTap, disarm, esc, hooks, icon, runWrite, state, loading} from './core.js';
import {number, t} from './i18n.js';
import {C, call, camThumb, hook, loadCameras, loadDir, loadPhotos, loadState, q, run, say, statusBar, store} from './cam-core.js';
import {presetList} from './cam-live.js';

let host = null;
let editCam = null;
let help = null;
let detected = null;
let addTab = 'usb';
let addPick = null;
let probeResult = null;
// What was typed on each tab of "Add camera", kept while the other tab is shown:
// a tab switch, another device or "Test" redraws the sheet (P3.3).
let addTyped = {};

const KEYS = [['Space', 'k.space'], ['Shift+Space', 'k.shift_space'], ['1–9 / M', 'k.cams'], ['Z / C / W / Q', 'k.tools'], ['G', 'k.grid'], ['H', 'k.overlays'],
  ['/', 'k.search'], ['← → ↑ ↓', 'k.arrows'], ['Enter', 'k.enter'], ['Del', 'k.del'], ['Ctrl+Z', 'k.undo'], ['Esc', 'k.esc']];

function capsLine(c) {
  const k = c.capabilities || {};
  const bits = [];
  if (k.pan) bits.push(t('cs.cap.move'));
  if (k.zoom) bits.push(t('cs.cap.zoom', {a: k.zoom[0], b: k.zoom[1]}));
  if (k.modes) bits.push(t('cs.cap.modes'));
  if (k.focus) bits.push(t('cs.cap.focus'));
  if (k.exposure) bits.push(t('cs.cap.exposure'));
  if (k.image) bits.push(t('cs.cap.image'));
  return bits.length ? bits.join(' · ') : t('cs.cap.none');
}

function camerasCard() {
  return `<section class="card col" style="gap:10px"><div class="row"><h3 class="h3 grow">${esc(t('cs.cameras'))}</h3>
      <button class="btn" data-act="cs-add">${icon('plus')}${esc(t('cam.add_camera'))}</button></div>
    ${C.cams.map((c, i) => `<div class="camrow">
      <div class="col" style="gap:2px"><button class="btn quiet icon" data-act="cs-move" data-v="${esc(c.id)}:-1" ${i ? '' : 'disabled'} aria-label="${esc(t('card.arrange_up'))}: ${esc(c.name)}" data-tip="${esc(t('card.arrange_up'))}">${icon('arrow-up')}</button>
        <button class="btn quiet icon" data-act="cs-move" data-v="${esc(c.id)}:1" ${i < C.cams.length - 1 ? '' : 'disabled'} aria-label="${esc(t('card.arrange_down'))}: ${esc(c.name)}" data-tip="${esc(t('card.arrange_down'))}">${icon('arrow-down')}</button></div>
      <span class="kbd">${i + 1}</span>
      <span class="ctimg small${c.connected ? '' : ' off'}"><img src="${camThumb(c.id)}" alt="" onerror="this.remove()"></span>
      <div class="col grow" style="gap:2px"><b>${esc(c.name)}</b><span class="sm mut">${esc([c.model, c.connected ? t('cs.connected') : t('cam.not_connected'), c.resolution ? `${c.resolution[0]}×${c.resolution[1]}` : ''].filter(Boolean).join(' · '))}</span>
        <span class="sm mut">${esc(capsLine(c))}</span></div>
      <button class="btn" data-act="cs-edit" data-v="${esc(c.id)}">${esc(t(editCam === c.id ? 'common.close' : 'cs.edit'))}</button></div>
      ${editCam === c.id ? `<form class="card col" data-form="cs-cam" data-id="${esc(c.id)}" style="gap:10px;background:var(--raised)">
        <label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="name" value="${esc(c.name)}" maxlength="40"></label>
        <span class="sm mut">${esc(t('cs.default_rotate'))}</span>
        <div class="seg">${[0, 90, 180, 270].map((d) => `<label class="segopt"><input type="radio" name="rotate" value="${d}"${Number(c.rotate || 0) === d ? ' checked' : ''}><span>${d}°</span></label>`).join('')}</div>
        <div class="row wrap"><button class="btn" type="submit">${esc(t('card.save'))}</button><span class="grow"></span>
          <button class="btn danger" type="button" data-act="cs-remove" data-v="${esc(c.id)}">${icon('trash')}${esc(t('cs.remove'))}</button></div></form>` : ''}`).join('')}</section>`;
}

function photosCard() {
  const d = C.dir;
  const tilde = (p) => String(p || '').replace(d?.home || '~~', '~');
  return `<section class="card col" style="gap:10px"><h3 class="h3">${esc(t('cs.photos'))}</h3>
    <form class="row wrap" data-form="cs-dir" style="gap:8px"><input class="inp grow" name="path" aria-label="${esc(t('cs.dir_label'))}" autocomplete="off" spellcheck="false" value="${esc(d?.path || '')}" style="flex:1 1 280px">
      <button class="btn" type="submit">${esc(t('cs.change'))}</button>
      <button class="btn quiet" type="button" data-act="cam-open-folder">${esc(t('cam.open_folder'))} ↗</button></form>
    ${(d?.recent || []).length ? `<div class="chips"><span class="sm mut">${esc(t('cs.recent'))}</span>${d.recent.map((r) => `<button class="chip-btn" data-act="cs-dir-pick" data-v="${esc(r)}">${esc(tilde(r))}</button>`).join('')}</div>` : ''}
    <p class="sm mut">${esc(t('cs.dir_hint'))}</p></section>`;
}

function gridCard() {
  return `<section class="card col" style="gap:10px"><h3 class="h3">${esc(t('cs.grid'))}</h3>
    <form class="row wrap" data-form="cs-grid" style="gap:10px;align-items:flex-end">
      <label class="fld" style="width:110px"><span>${esc(t('cs.cols'))}</span><input class="inp" name="cols" type="number" min="2" max="26" value="${esc(C.st?.cols || 12)}"></label>
      <label class="fld" style="width:110px"><span>${esc(t('cs.rows'))}</span><input class="inp" name="rows" type="number" min="2" max="20" value="${esc(C.st?.rows || 8)}"></label>
      <button class="btn" type="submit">${esc(t('cs.grid_save'))}</button></form>
    <p class="sm mut">${esc(t('cs.grid_hint'))}</p></section>`;
}

function presetsCard() {
  const cams = C.cams.filter((c) => c.capabilities?.image || c.capabilities?.exposure);
  if (!cams.length) return '';
  return `<section class="card col" style="gap:10px"><h3 class="h3">${esc(t('cs.presets'))}</h3>
    ${cams.map((c) => `<div class="col" style="gap:6px"><span class="lbl">${esc(c.name)}</span><div class="chips">${presetList(c.id).map((p, i) => `<span class="chip q-h">${esc(p.name)}<button class="btn quiet icon" data-act="cs-preset-del" data-v="${esc(c.id)}:${i}" aria-label="${esc(t('cs.preset_del', {name: p.name}))}" data-tip="${esc(t('cs.preset_del', {name: p.name}))}">${icon('trash')}</button></span>`).join('')}</div></div>`).join('')}
    <p class="sm mut">${esc(t('cs.presets_hint'))}</p></section>`;
}

function keysCard() {
  return `<section class="card col" style="gap:8px"><h3 class="h3">${esc(t('cs.keys'))}</h3>
    ${KEYS.map(([k, key]) => `<div class="row sm"><span class="kbd" style="min-width:120px;text-align:center">${esc(k)}</span><span>${esc(t(`cs.${key}`))}</span></div>`).join('')}</section>`;
}

function apiCard() {
  if (!help) return `<section class="card col"><button class="btn" data-act="cs-help">${esc(t('cs.api_show'))}</button></section>`;
  const groups = {};
  for (const e of help.endpoints || []) (groups[e.group] ||= []).push(e);
  return `<section class="card col" style="gap:8px"><h3 class="h3">${esc(t('cs.api'))}</h3><p class="sm mut">${esc(t('cs.api_hint'))}</p>
    <div class="card col" style="gap:4px;background:var(--raised)"><b class="sm">${esc(t('cs.vocab'))}</b><span class="sm">${esc(t('cs.vocab_text'))}</span></div>
    ${Object.entries(groups).map(([g, list]) => `<span class="lbl">${esc(g)}</span>${list.map((e) => `<div class="row sm"><span class="kbd">${esc(e.method)}</span><code>${esc(e.path)}</code><span class="mut">${esc(e.desc)}</span></div>`).join('')}`).join('')}</section>`;
}

export function build(el) {
  host = el;
  el.innerHTML = `<div class="setgrid2" id="cs-body">${body()}</div>${statusBar()}`;
}

function body() {
  return `<div class="col" style="gap:14px">${camerasCard()}${gridCard()}</div>
    <div class="col" style="gap:14px">${photosCard()}${presetsCard()}${keysCard()}${apiCard()}</div>`;
}

export function update() {
  if (!host?.isConnected) return;
  const e = document.getElementById('cs-body');
  if (e && !e.contains(document.activeElement)) e.innerHTML = body();
}

export function leave() { host = null; }

/* --- add camera (sheet) ---------------------------------------------------- */

export function addCameraSheet() {
  const tabs = `<div class="seg"><button data-act="cs-addtab" data-v="usb" class="${addTab === 'usb' ? 'on' : ''}">${esc(t('cs.add_usb'))}</button>
    <button data-act="cs-addtab" data-v="url" class="${addTab === 'url' ? 'on' : ''}">${esc(t('cs.add_url'))}</button></div>`;
  if (addTab === 'url') {
    return `<h2 class="h2">${esc(t('cam.add_camera'))}</h2>${tabs}
      <form class="col form" data-form="cs-addurl">
        <label class="fld"><span>${esc(t('cs.stream_url'))}</span><input class="inp" name="url" type="url" autocomplete="off" spellcheck="false" placeholder="http://192.0.2.200:8080/?action=stream"></label>
        <label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="name" value="${esc(t('cs.default_net_name'))}"></label>
        ${probeResult ? `<p class="sm ${probeResult.ok ? 'tt' : 'vt'}">${esc(probeResult.text)}</p>` : ''}
        <div class="row wrap end"><button class="btn" type="button" data-act="cs-probe">${esc(t('cs.probe'))}</button>
          <button class="btn quiet" type="button" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('cam.add_camera'))}</button></div></form>`;
  }
  if (!detected) {
    detect();
    return `<h2 class="h2">${esc(t('cam.add_camera'))}</h2>${tabs}${loading()}`;
  }
  const free = detected.filter((d) => !d.taken);
  if (addPick == null && free[0]) addPick = free[0].dev;
  const pick = detected.find((d) => d.dev === addPick);
  return `<h2 class="h2">${esc(t('cam.add_camera'))}</h2>${tabs}
    <div class="col picks">${detected.map((d) => `<label class="pick${d.taken ? ' off' : ''}"><input type="radio" name="dev" value="${esc(d.dev)}" data-nodirty data-act="cs-pick" data-v="${esc(d.dev)}"${d.dev === addPick ? ' checked' : ''}${d.taken ? ' disabled' : ''}>
      <span class="grow">${esc(d.name)} · <span class="sm mut">${esc(d.dev)} · ${esc((d.resolution || []).join('×'))}</span></span>
      <span class="sm ${d.taken ? 'mut' : 'tt'}">${esc(d.taken ? t('cs.taken', {name: d.taken}) : t('cs.new'))}</span></label>`).join('') || `<p class="mut">${esc(t('cs.none_found'))}</p>`}</div>
    ${pick && !pick.taken ? `<form class="col form" data-form="cs-addusb">
      <label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="name" value="${esc(t('cs.default_usb_name'))}"></label>
      <span class="sm mut">${esc(t('cs.default_rotate'))}</span>
      <div class="seg">${[0, 90, 180, 270].map((d) => `<label class="segopt"><input type="radio" name="rotate" value="${d}"${d === 0 ? ' checked' : ''}><span>${d}°</span></label>`).join('')}</div>
      <p class="sm">${esc(t('cs.can'))} ${esc(capsLine(pick))}</p>
      <div class="row wrap end"><button class="btn quiet" type="button" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" type="submit">${esc(t('cs.add_and_test'))}</button></div></form>` : ''}`;
}

async function detect() {
  try { detected = await call('cameras/detect'); } catch { detected = []; }
  state.sheet = {...state.sheet, n: Date.now()};
  hook.redrawSheet?.();
}

async function afterAdd(cam) {
  await loadCameras();
  await run(() => call(`camera?name=${encodeURIComponent(cam.id)}`, 'POST'));
  await loadState();
  state.sheet = null;
  detected = null;
  probeResult = null;
  hook.go('');
  const shot = await run(() => call('photos/capture', 'POST'));
  await loadPhotos();
  say(esc(t('cs.added', {name: cam.name, id: shot?.id || '—'})));
}

/* --- actions --------------------------------------------------------------- */

export const forms = {
  'cs-cam': async (data, sheet, event) => {
    const id = event.target.dataset.id;
    const out = await run(() => call(`cameras/${encodeURIComponent(id)}`, 'PATCH', {name: data.get('name'), rotate: Number(data.get('rotate') || 0)}), t('card.saved'), 'cs-cam');
    if (out) { editCam = null; await loadCameras(); update(); }
  },
  'cs-dir': async (data) => {
    const out = await run(() => call(`photos/dir?path=${encodeURIComponent(data.get('path'))}`, 'POST'), t('card.saved'), 'cs-dir');
    if (out) { await Promise.all([loadDir(), loadPhotos()]); update(); }
  },
  'cs-grid': async (data) => {
    const cols = Math.max(2, Math.min(26, Number(data.get('cols')) || 12));
    const rows = Math.max(2, Math.min(20, Number(data.get('rows')) || 8));
    const out = await run(() => call(`grid?${q({cols, rows})}`, 'POST'), '', 'cs-grid');
    if (out) { await loadState(); say(esc(t('cs.grid_saved', {c: cols, r: rows, last: `${String.fromCharCode(64 + cols)}${rows}`}))); update(); }
  },
  // Adding a camera is a chain of writes (probe, add, switch, test shot): held as one.
  'cs-addusb': (data) => runWrite(async () => {
    const pick = detected.find((d) => d.dev === addPick);
    const cam = await run(() => call('cameras', 'POST', {...pick, name: data.get('name'), model: pick.name, kind: 'usb-uvc', rotate: Number(data.get('rotate') || 0)}));
    if (cam) await afterAdd(cam);
  }, {lock: 'cam:cs-add'}),
  'cs-addurl': (data) => runWrite(async () => {
    const url = String(data.get('url') || '').trim();
    const probe = await run(() => call(`cameras/probe?url=${encodeURIComponent(url)}`, 'POST'));
    if (!probe) return;
    let host2 = url;
    try { host2 = new URL(url).host; } catch { /* keep the text */ }
    const cam = await run(() => call('cameras', 'POST', {name: data.get('name'), model: t('cs.stream_model', {host: host2}), kind: 'network-mjpeg', url, resolution: probe.resolution, capabilities: {software_rotate: true}}));
    if (cam) await afterAdd(cam);
  }, {lock: 'cam:cs-add'}),
};

export function makeActions() {
  const quiet = (fn) => async (v, el, ev) => { await fn(v, el, ev); update(); return false; };
  return {
    'cs-edit': quiet((v) => { editCam = editCam === v ? null : v; disarm(); }),
    'cs-move': quiet(async (v) => {
      const [id, d] = v.split(':');
      await run(() => call(`cameras/${encodeURIComponent(id)}`, 'PATCH', {move: Number(d)}));
      await loadCameras();
    }),
    'cs-remove': quiet(async (v, el) => {
      if (!confirmTap(el, {label: t('cs.remove_sure')})) return;
      const out = await run(() => call(`cameras/${encodeURIComponent(v)}`, 'DELETE'), t('cs.removed'), 'cs-remove');
      if (out) { editCam = null; await Promise.all([loadCameras(), loadState()]); }
    }),
    'cs-dir-pick': quiet(async (v) => {
      const out = await run(() => call(`photos/dir?path=${encodeURIComponent(v)}`, 'POST'), t('card.saved'), 'cs-dir');
      if (out) await Promise.all([loadDir(), loadPhotos()]);
    }),
    'cs-preset-del': quiet((v, el) => {
      if (!confirmTap(el)) return;
      const [cam, i] = v.split(':');
      const list = presetList(cam).slice();
      list.splice(Number(i), 1);
      C.presets[cam] = list;
      store.set('presets', C.presets);
    }),
    'cs-help': quiet(async () => { help = await run(() => call('help.json')); }),
    'cs-add': () => { addTab = 'usb'; detected = null; addPick = null; probeResult = null; addTyped = {}; state.sheet = {kind: 'cs-add'}; },
    'cs-addtab': (v) => {
      if (v !== addTab) {
        addTyped[addTab] = hooks.typedSheet?.();
        hooks.keepTyped?.(addTyped[v] || new Map());
      }
      addTab = v;
      state.sheet = {...state.sheet, tab: v};
    },
    'cs-pick': (v) => { hooks.keepTyped?.(); addPick = v; state.sheet = {...state.sheet, pick: v}; },
    'cs-probe': async () => {
      const url = document.querySelector('[data-form="cs-addurl"] [name=url]')?.value.trim();
      try {
        const out = await call(`cameras/probe?url=${encodeURIComponent(url)}`, 'POST');
        probeResult = {ok: true, text: t('cs.probe_ok', {res: (out.resolution || []).join('×')})};
      } catch (error) {
        probeResult = {ok: false, text: error.message};
      }
      hooks.keepTyped?.();
      state.sheet = {...state.sheet, probe: Date.now()};
    },
  };
}

export {number};
