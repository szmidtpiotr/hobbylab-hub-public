/* Bench camera — the hub's own screens for the camera module (stage 7).
 *
 * Entry point: tabs, routing inside the module, polling, keyboard, dialogs.
 * The screens: cam-live.js, cam-photos.js, cam-recovery.js, cam-settings.js
 * (Kadr's functions one to one, checklist in docs/16-kadr-funkcje.md).
 * Addresses: #/module/camera (live), …/photos, …/photo/Z12, …/recovery[/Z9],
 * …/settings.
 */

import {esc, guarded, icon, state, loading} from './core.js';
import {HM, dateTime, t} from './i18n.js';
import {
  C, call, copyLogged, hook, loadCameras, loadDir, loadPhotos, loadRecovery, loadState, loadTrash, paintUndo, q, run, say, store, undo,
} from './cam-core.js';
import * as live from './cam-live.js';
import * as photos from './cam-photos.js';
import * as rec from './cam-recovery.js';
import * as settings from './cam-settings.js';

let host = null;
let shown = ''; // the screen key drawn in `host`
let timers = [];

function parse(sub = '') {
  const [a, b] = String(sub || '').split('/');
  if (a === 'photos') return {screen: 'photos', arg: ''};
  if (a === 'photo' && b) return {screen: 'photo', arg: b};
  if (a === 'recovery') return {screen: 'recovery', arg: b || ''};
  if (a === 'settings') return {screen: 'settings', arg: ''};
  return {screen: 'live', arg: ''};
}

const go = (sub) => { location.hash = `#/module/camera${sub ? `/${sub}` : ''}`; };
hook.go = go;
hook.paint = () => paint();
hook.rebuild = () => { shown = ''; draw(); };

function header() {
  const badge = C.boards.filter((b) => b.status === 'waiting' || b.proposed > 0).length;
  const tab = (sub, label, on, extra = '') => `<a class="tabbtn${on ? ' on' : ''}" href="#/module/camera${sub ? `/${sub}` : ''}">${esc(label)}${extra}</a>`;
  const s = C.screen;
  return `<div class="modhead">
      <span class="modicon">${icon('camera')}</span>
      <div class="col"><span class="lbl">${esc(t('mod.module'))}</span><b class="h2">${esc(t('module.camera'))}</b></div>
      <span class="chip st ${C.st ? 'on' : 'off'}">${esc(t(C.st ? 'module.online' : 'module.offline'))}</span>
      <nav class="row tabsrow">${tab('', t('cam.live'), s === 'live')}${tab('photos', t('cam.photos'), s === 'photos' || s === 'photo')}
        ${tab('recovery', t('cam.recovery'), s === 'recovery', badge ? ` <span class="badge">${badge}</span>` : '')}${tab('settings', t('nav.settings'), s === 'settings')}</nav>
      <span class="grow"></span>
      <label class="search small">${icon('search')}<input id="cam-q" value="${esc(C.f.q)}" placeholder="${esc(t('cam.search'))}" autocomplete="off"><span class="kbd">/</span></label>
    </div>`;
}

function screenModule(s) {
  return s === 'live' ? live : s === 'photos' || s === 'photo' ? photos : s === 'recovery' ? rec : settings;
}

async function draw() {
  if (!host?.isConnected) return;
  const key = `${C.screen}:${C.arg}`;
  if (shown === key) { paint(); return; }
  for (const m of [live, photos, rec, settings]) m.leave();
  shown = key;
  host.innerHTML = `<div id="cam-head">${header()}</div><div id="cam-body" class="col" style="gap:14px"></div>`;
  const body = document.getElementById('cam-body');
  if (C.screen === 'live') live.build(body);
  else if (C.screen === 'photos' || C.screen === 'photo') photos.build(body, C.screen, C.arg);
  else if (C.screen === 'recovery') await rec.build(body, C.arg);
  else settings.build(body);
  paintUndo();
}

function paint() {
  if (!host?.isConnected) return;
  const head = document.getElementById('cam-head');
  if (head && !head.contains(document.activeElement)) {
    const html = header();
    if (head.innerHTML !== html) head.innerHTML = html;
  }
  const m = screenModule(C.screen);
  if (m === photos) photos.update(C.screen, C.arg); else m.update();
  paintUndo();
}

/** Called by the hub's shell on every redraw of the camera route. */
export async function cameraRender(view, sub) {
  const {screen, arg} = parse(sub);
  const first = host !== view || !C.ready;
  host = view;
  if (first) await start();
  if (screen !== C.screen || arg !== C.arg) {
    C.screen = screen;
    C.arg = arg;
    if (screen === 'photos' && C.galMode === 'trash') await loadTrash();
  }
  await draw();
}

async function start() {
  C.ready = true;
  await Promise.all([loadState(), loadCameras(), loadPhotos(), loadRecovery(), loadDir(), loadTrash()]);
  stopTimers();
  timers.push(setInterval(async () => {
    if (document.visibilityState !== 'visible' || !host?.isConnected) return;
    if (C.screen === 'live') { await loadState(); live.update(); }
  }, 3000));
  timers.push(setInterval(async () => {
    if (document.visibilityState !== 'visible' || !host?.isConnected) return;
    await Promise.all([loadPhotos(true), loadRecovery()]);
    if (C.screen !== 'photo') paint();
  }, 5000));
}

function stopTimers() {
  for (const id of timers) clearInterval(id);
  timers = [];
}

export function cameraLeave() {
  for (const m of [live, photos, rec, settings]) m.leave();
  stopTimers();
  host = null;
  shown = '';
  C.ready = false;
}

/* --- dialogs (the hub's sheets) -------------------------------------------- */

let summaryHtml = '';

export const sheets = {
  'cam-newboard': () => `<h2 class="h2">${esc(t('cam.newboard_title'))}</h2>
    <p class="mut">${esc(t('cam.newboard_hint'))}</p>
    <form class="col form" data-form="cam-newboard"><label class="fld"><span>${esc(t('cam.board_desc'))}</span><input class="inp" name="board" placeholder="${esc(t('cam.board_ph'))}"></label>
      <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" type="submit">${icon('camera')}${esc(t('cam.board_shoot'))}</button></div></form>`,
  'cam-markboard': (s) => `<h2 class="h2">${esc(t('cam.markboard_title', {id: s.id}))}</h2>
    <form class="col form" data-form="cam-markboard"><label class="fld"><span>${esc(t('cam.board_desc'))}</span><input class="inp" name="board" placeholder="${esc(t('cam.board_ph'))}"></label>
      <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" type="submit">${esc(t('cam.mark'))}</button></div></form>`,
  'cam-preset-save': () => `<h2 class="h2">${esc(t('cam.preset_save'))}</h2>
    <form class="col form" data-form="cam-preset-save"><label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="name" placeholder="${esc(t('cam.preset_ph'))}" required></label>
      <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`,
  'cam-compare': () => photos.compareSheet(),
  'cam-summary': () => summaryHtml || `${loading()}`,
  'cam-log': () => `<h2 class="h2">${esc(t('cam.log_title'))}</h2><div class="col" style="gap:4px">${C.log.map((l) => `<div class="row sm${l.error ? ' vt' : ''}"><span class="mut" style="width:52px">${esc(dateTime(l.at, HM))}</span><span>${esc(l.text)}</span></div>`).join('') || `<p class="mut">${esc(t('cam.log_empty'))}</p>`}</div>`,
  'cs-add': () => settings.addCameraSheet(),
};

export const forms = {
  // The sheet closes only after the write worked: a refused one keeps the typed description.
  'cam-newboard': async (data) => {
    const board = String(data.get('board') || '').trim() || t('cam.board_default');
    const p = await run(() => call(`recovery/new?${q({board})}`, 'POST'), '', 'newboard');
    if (!p) return;
    state.sheet = null;
    await Promise.all([loadPhotos(), loadRecovery()]);
    say(`${esc(t('cam.board_waiting', {id: p.id}))} <code>/odzysk ${esc(p.id)}</code> <button class="btn quiet" data-act="cam-copy" data-v="/odzysk ${esc(p.id)}">${esc(t('cam.copy'))}</button>`);
    if (C.screen !== 'live') go(`recovery/${p.id}`);
  },
  'cam-markboard': async (data, sheet) => {
    const board = String(data.get('board') || '').trim() || t('cam.board_default');
    const out = await run(() => call(`recovery/${encodeURIComponent(sheet.id)}/request?${q({board})}`, 'POST'), '', 'markboard');
    if (!out) return;
    state.sheet = null;
    await Promise.all([loadPhotos(), loadRecovery()]);
    go(`recovery/${sheet.id}`);
  },
  'cam-preset-save': async (data) => {
    const st = C.st;
    if (!st) return;
    const ex = st.exposure || {};
    const preset = {name: String(data.get('name')).trim(), image: {...(st.image || {})},
      exposure: ex.auto === false ? {auto: 0, iso: ex.iso, shutter: ex.shutter} : {auto: 1, comp: ex.comp}};
    C.presets[st.camera] = [...live.presetList(st.camera), preset];
    store.set('presets', C.presets);
    state.sheet = null;
    say(esc(t('cam.preset_saved', {name: preset.name})));
    paint();
  },
  ...settings.forms,
};

export const uploads = {
  'cam-upload': async (file, el) => {
    const files = [...el.files];
    const done = [];
    for (const [i, f] of files.entries()) {
      say(esc(t('cam.uploading', {i: i + 1, n: files.length, name: f.name})), false, true); // progress: the status line
      try {
        const out = await call(`photos/upload?name=${encodeURIComponent(f.name || '')}`, 'POST', f);
        done.push(out.id);
      } catch (error) {
        say(esc(`${f.name}: ${error.message}`), true);
      }
    }
    await loadPhotos();
    if (done.length) {
      C.f.kind = 'all';
      say(esc(t('cam.uploaded', {ids: done.join(', ')})));
      go('photos');
    }
  },
};

/* --- actions --------------------------------------------------------------- */

export function makeActions() {
  return {
    ...live.makeActions(),
    ...photos.makeActions(),
    ...rec.makeActions(),
    ...settings.makeActions(),
    'cam-open': (v) => { if (v) go(`photo/${v}`); return false; },
    'cam-copy': (v) => { copyLogged(v); return false; },
    // A toast's follow-up that is a link (to the Add item, …).
    'cam-nav': (v) => { if (String(v).startsWith('#/')) location.hash = v; return false; },
    'cam-undo': () => { undo(); return false; },
    'cam-log': () => { state.sheet = {kind: 'cam-log', n: C.log.length}; },
    'cam-newboard': () => { state.sheet = {kind: 'cam-newboard'}; },
    'cam-markboard': (v) => { state.sheet = {kind: 'cam-markboard', id: v}; },
    'cam-preset-save': () => { state.sheet = {kind: 'cam-preset-save'}; },
    'cam-compare': () => { state.sheet = {kind: 'cam-compare'}; },
    'rec2-summary': async () => {
      summaryHtml = '';
      state.sheet = {kind: 'cam-summary'};
      hook.redrawSheet?.();
      summaryHtml = await guarded(() => rec.daySummary()) || '';
      state.sheet = {kind: 'cam-summary', n: Date.now()};
    },
  };
}

/* Search: typing jumps to the photos, where the list filters as you type. */
document.addEventListener('input', (event) => {
  if (event.target.id !== 'cam-q') return;
  C.f.q = event.target.value;
  if (C.screen !== 'photos') { C.galMode = 'grid'; go('photos'); return; }
  photos.update('photos');
});

/* Keyboard: none of the keys fire while typing, except Esc. */
document.addEventListener('keydown', (event) => {
  if (!host?.isConnected || state.sheet) return;
  const typing = event.target.closest?.('input, textarea, select');
  if ((event.ctrlKey || event.metaKey) && (event.key === 'z' || event.key === 'Z') && !typing) {
    event.preventDefault();
    undo();
    return;
  }
  if (typing) {
    if (event.key === 'Escape') event.target.blur();
    return;
  }
  if (event.key === '/') {
    event.preventDefault();
    event.stopPropagation();
    document.getElementById('cam-q')?.focus();
    return;
  }
  let used = false;
  if (C.screen === 'live') used = live.onKey(event);
  else if (C.screen === 'photos' || C.screen === 'photo') used = photos.onKey(event, C.screen);
  else if (C.screen === 'recovery') used = rec.onKey(event);
  if (used) { event.preventDefault(); event.stopPropagation(); }
}, true);
