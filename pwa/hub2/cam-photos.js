/* Camera module — photos: the gallery, one photo, the trash
 * (Kadr's "Zdjęcia", docs/16-kadr-funkcje.md 1.3, 1.4, 2.7–2.12, 2.18). */

import {backLink, confirmTap, disarm, esc, icon, when} from './core.js';
import {language, number, t} from './i18n.js';
import Viewer from './viewer.js';
import {
  API, C, byId, call, camName, copyBtn, hook, hubCopyNote, img, isNew, loadPhotos, loadTrash, pushUndo, q, run, say, statusBar,
  store, thumbUrl,
} from './cam-core.js';
import {sendToAdd} from './cam-live.js';
import {blogItem} from './blog.js';
import {MENUS, menuTrigger} from './menu.js';

let V = null;
let host = null;
let selMarker = null;
let noteTimer = 0;
const QUICK = ['cold_joint', 'bridge', 'missing', 'to_check'];

/* --- filters --------------------------------------------------------------- */

const KINDS = {
  all: () => true,
  photos: (p) => p.source === 'camera',
  crops: (p) => p.source === 'crop',
  phone: (p) => p.source === 'upload',
  recovery: (p) => Boolean(p.recovery),
  add: (p) => (p.warsztat || []).length > 0,
  assistant: (p) => p.author === 'assistant',
};

function photoHaystack(p) {
  return [p.id, p.note, camName(p.camera), p.parent ? `${t('cam.k.crop')} ${p.parent}` : '', p.recovery?.board, p.created,
    ...(p.markers || []).map((m) => m.label || '')].join(' ').toLowerCase();
}

function filtered() {
  const f = C.f;
  const words = f.q.toLowerCase().split(/\s+/).filter(Boolean);
  const newest = Math.max(Date.now(), ...C.photos.map((p) => new Date(p.created.replace(' ', 'T')).getTime() || 0));
  const today = new Date().toDateString();
  const exact = f.q.trim().toUpperCase();
  let hidden = 0;
  const list = C.photos.filter((p) => {
    if (f.cams.length && !f.cams.includes(p.camera)) return false;
    if (!KINDS[f.kind](p)) return false;
    if (f.marks && !(p.markers || []).length) return false;
    if (f.note && !p.note) return false;
    const d = new Date(p.created.replace(' ', 'T'));
    if (f.when === 'today' && d.toDateString() !== today) return false;
    if (f.when === 'week' && newest - d.getTime() > 7 * 86400000) return false;
    if (words.length && !words.every((w) => photoHaystack(p).includes(w))) return false;
    const sent = (p.warsztat || []).length > 0;
    if (sent && f.kind !== 'add' && !C.showWz && exact !== p.id) { hidden += 1; return false; }
    return true;
  });
  return {list, hidden};
}

const anyFilter = () => C.f.q || C.f.cams.length || C.f.kind !== 'all' || C.f.marks || C.f.note || C.f.when !== 'all';

function filterPanel() {
  const chip = (act, v, label, on) => `<button class="chip-btn${on ? ' on' : ''}" data-act="${act}" data-v="${esc(v)}">${esc(label)}</button>`;
  const cams = C.cams.map((c) => chip('cam-f-cam', c.id, c.name, C.f.cams.includes(c.id))).join('');
  const kinds = Object.keys(KINDS).map((k) => chip('cam-f-kind', k, t(`cam.kind_f.${k}`), C.f.kind === k)).join('');
  const whens = ['all', 'today', 'week'].map((w) => chip('cam-f-when', w, t(`cam.when.${w}`), C.f.when === w)).join('');
  return `<span class="lbl">${esc(t('cam.f.camera'))}</span><div class="chips">${cams}</div>
    <span class="lbl">${esc(t('cam.f.kind'))}</span><div class="chips">${kinds}</div>
    <span class="lbl">${esc(t('cam.f.has'))}</span><div class="chips">${chip('cam-f-has', 'marks', t('cam.f.marks'), C.f.marks)}${chip('cam-f-has', 'note', t('cam.f.note'), C.f.note)}</div>
    <span class="lbl">${esc(t('cam.f.when'))}</span><div class="chips">${whens}</div>
    <hr class="hr">
    <button class="btn rowbtn${C.galMode === 'trash' ? ' on' : ''}" data-act="cam-trash-mode"><span class="grow">${esc(t('cam.trash'))}</span><span class="sm mut">${number(C.trash.length)}</span></button>
    <button class="btn quiet" data-act="cam-open-folder">${esc(t('cam.open_folder'))} ↗</button>
    ${C.dir ? `<span class="sm mut">${esc(String(C.dir.path || '').replace(C.dir.home || '~~', '~'))}</span>` : ''}`;
}

function dayLabel(d) {
  const part = d.getHours() < 12 ? t('cam.morning') : d.getHours() < 18 ? t('cam.afternoon') : t('cam.evening');
  return `${d.toLocaleDateString(language(), {weekday: 'long', day: 'numeric', month: 'long'})} · ${part}`;
}

function card(p) {
  const st = p.recovery ? (p.candidates || []) : [];
  const stored = st.filter((c) => c.status === 'stored').length;
  const proposed = st.filter((c) => c.status === 'proposed').length;
  const tag = p.recovery ? `◆ ${t('cam.k.recovery').toUpperCase()} · ${stored}/${stored + proposed}` : (p.warsztat || []).length ? t('cam.k.added').toUpperCase() : p.source === 'crop' ? t('cam.k.crop_of', {id: p.parent}) : '';
  const meta = p.source === 'crop' ? t('cam.k.crop') : p.source === 'upload' ? t('cam.phone') : camName(p.camera);
  return `<div class="pcardx${C.sel.has(p.id) ? ' sel' : ''}${isNew(p.id) ? ' new' : ''}">
      <button class="pimg" data-act="cam-open" data-v="${esc(p.id)}"><img loading="lazy" src="${thumbUrl(p.id)}" alt="">
        ${tag ? `<span class="ptag">${esc(tag)}</span>` : ''}<span class="pid">${esc(p.id)}</span></button>
      <button class="pcheck${C.sel.has(p.id) ? ' on' : ''}" data-act="cam-sel" data-v="${esc(p.id)}" aria-label="${esc(t('cam.select'))}">${C.sel.has(p.id) ? '✓' : ''}</button>
      <div class="pmeta sm"><span class="mut">${esc(meta)} · ${esc(when(p.created, {style: 'time'}))}${p.markers?.length ? ` · ◆ ${p.markers.length}` : ''}</span>
        <span class="clamp1">${esc(p.recovery?.board || p.note || '—')}</span></div></div>`;
}

function gallery() {
  if (C.galMode === 'trash') return trashView();
  const {list, hidden} = filtered();
  const groups = [];
  for (const p of list) {
    const d = new Date(p.created.replace(' ', 'T'));
    const key = `${d.toDateString()}-${d.getHours() < 12 ? 0 : d.getHours() < 18 ? 1 : 2}`;
    let g = groups.at(-1);
    if (!g || g.key !== key) { g = {key, d, items: [], from: d, to: d}; groups.push(g); }
    g.items.push(p);
    if (d < g.from) g.from = d;
  }
  const time = (d) => d.toLocaleTimeString(language(), {hour: '2-digit', minute: '2-digit'});
  const sel = [...C.sel];
  return `${hubCopyNote()}<div class="row wrap" style="justify-content:space-between;gap:12px">
      <div class="row" style="gap:10px;align-items:baseline"><h1 class="h1">${esc(t('cam.photos'))}</h1><span class="mut">${esc(t('cam.n_of', {n: list.length, all: C.photos.length}))}</span></div>
      <div class="row wrap"><label class="btn">⇪ ${esc(t('cam.upload_many'))}<input type="file" accept="image/*" multiple data-upload="cam-upload" hidden></label>
        ${anyFilter() ? `<button class="btn quiet" data-act="cam-f-clear">${esc(t('cam.f.clear'))}</button>` : ''}</div></div>
    ${hidden || C.showWz ? `<p class="sm mut">${esc(t(C.showWz ? 'cam.wz_shown' : 'cam.wz_hidden', {n: hidden}))} <button class="btn quiet" data-act="cam-showwz">${esc(t(C.showWz ? 'cam.hide' : 'cam.show'))}</button></p>` : ''}
    ${sel.length ? `<div class="selbar card row wrap"><b>${esc(t('cam.n_selected', {n: sel.length}))}</b><span class="sm mut grow">${esc(sel.join(', '))}</span>
      ${sel.length === 2 ? `<button class="btn" data-act="cam-compare">${esc(t('cam.compare'))}</button>` : ''}
      <button class="btn danger" data-act="cam-del-sel">${icon('trash')}${esc(t('cam.to_trash'))} <span class="kbd">Del</span></button>
      <button class="btn quiet icon" data-act="cam-sel-clear" aria-label="${esc(t('a11y.clear_selection'))}">${icon('close')}</button></div>` : ''}
    ${groups.length ? groups.map((g) => `<div class="dayhead"><span class="lbl">${esc(dayLabel(g.d))}</span><span class="sm mut">${esc(`${time(g.from)}–${time(g.to)}`)}</span></div>
      <div class="pgrid">${g.items.map(card).join('')}</div>`).join('')
      : `<div class="empty">${esc(t(C.photos.length ? 'cam.nothing_fits' : 'cam.box_empty'))}</div>`}`;
}

function trashView() {
  return `${hubCopyNote()}<nav class="crumb">${backLink('#/module/camera/photos', 'cam-trash-mode')}</nav>
    <div class="row wrap" style="justify-content:space-between;gap:12px">
      <div class="col" style="gap:4px"><h1 class="h1">${esc(t('cam.trash'))}</h1><span class="sm mut">${esc(t('cam.trash_hint', {n: C.trash.length}))}</span></div>
      <div class="row wrap">
        ${C.trash.length ? `<button class="btn danger" data-act="cam-trash-empty">${icon('trash')}${esc(t('cam.trash_empty'))}</button>` : ''}</div></div>
    ${C.trash.length ? `<div class="pgrid">${C.trash.map((p) => `<div class="pcardx trashed"><span class="pimg"><img loading="lazy" src="${API}photos/trash/${encodeURIComponent(p.id)}.jpg" alt=""><span class="pid">${esc(p.id)}</span></span>
      <div class="pmeta sm row"><span class="grow mut">${esc(t('cam.deleted_at', {time: when(p.deleted_at || '', {style: 'time'})}))}</span>
        <button class="btn" data-act="cam-restore" data-v="${esc(p.id)}">${esc(t('cam.restore'))}</button></div></div>`).join('')}</div>`
      : `<div class="empty">${esc(t('cam.trash_none'))}</div>`}`;
}

/* --- one photo ------------------------------------------------------------- */

function neighbours(id) {
  const i = C.photos.findIndex((p) => p.id === id);
  return {older: C.photos[i + 1]?.id, newer: C.photos[i - 1]?.id};
}

/** The photo's rarer actions: the board for Recovery, one more shot for an Add
 * item, the file, and (last, at once, "Undo" in the camera's status bar) the trash. */
MENUS['photo-more'] = (id) => {
  const p = byId(id);
  const li = C.lastIntake;
  const sent = (p?.warsztat || []).length > 0;
  return {title: t('menu.more_photo'), items: [
    p?.recovery
      ? {href: `#/module/camera/recovery/${id}`, label: t('cam.open_recovery'), icon: 'recycle'}
      : {act: 'cam-markboard', v: id, label: t('cam.mark_board'), icon: 'recycle'},
    {act: 'cam-send-extra', v: id, label: t('cam.extra_to_n', {n: li?.n ?? ''}), icon: 'plus', hidden: !(li && li.id !== id && !sent)},
    {href: img(id, true), label: t('cam.download'), icon: 'file', download: `${id}.jpg`},
    blogItem('bench', id),
    {sep: true, act: 'cam-del-one', v: id, label: t('cam.to_trash'), icon: 'trash', danger: true},
  ]};
};

function detailTop(p) {
  const {older, newer} = neighbours(p.id);
  const d = new Date(p.created.replace(' ', 'T'));
  const sent = (p.warsztat || []).length > 0;
  return `<nav class="crumb">${backLink('#/module/camera/photos')}</nav>
    <div class="row wrap phead">
      <button class="btn quiet" data-act="cam-open" data-v="${esc(older || '')}" ${older ? '' : 'disabled'}>‹ ${esc(older || '')}</button>
      <b class="h1">${esc(p.id)}</b>
      <button class="btn quiet" data-act="cam-open" data-v="${esc(newer || '')}" ${newer ? '' : 'disabled'}>${esc(newer || '')} ›</button>
      <span class="sm mut grow">${esc([p.source === 'crop' ? t('cam.k.crop') : camName(p.camera), d.toLocaleString(language(), {weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit'}), `${p.width}×${p.height}`].join(' · '))}</span>
      <button class="btn pri" data-act="cam-send" data-v="${esc(p.id)}">${sent ? icon('check') : ''}${esc(t('cam.to_add'))}</button>
      <button class="btn" data-act="pw-photo-to" data-v="${esc(p.id)}">${esc(t('pw.to_project'))}</button>
      ${menuTrigger('photo-more', p.id, {tip: t('menu.more_photo')})}</div>`;
}

function detailTools() {
  const tool = (k, ic, key) => `<button data-act="cam-ptool" data-v="${k}" class="${C.tool === k ? 'on' : ''}">${ic} ${esc(t(`cam.tool.${k}`))} <span class="kbd">${key}</span></button>`;
  return `<div class="row wrap toolbar"><div class="seg">${tool('marker', '◆', 'Z')}${tool('crop', '⬚', 'W')}</div>
      <button class="btn${C.gridOn ? ' on' : ''}" data-act="cam-grid">${esc(t('cam.grid_short'))}</button>
      <button class="btn" data-act="cam-undo">↶ ${esc(t('cam.undo'))} <span class="kbd">Ctrl+Z</span></button>
      <span class="grow sm mut">${esc(t(`cam.ptip.${C.tool === 'crop' ? 'crop' : 'marker'}`))}</span>
      <span class="sm" id="cam-pz">${Math.round((V?.z || 1) * 100)}%</span>
      <button class="btn" data-act="cam-vzoom" data-v="1">${esc(t('cam.whole'))}</button></div>`;
}

function markerRows(p) {
  const ms = p.markers || [];
  if (!ms.length) return `<p class="sm mut">${esc(t('cam.markers_hint'))}</p>`;
  const target = ms.find((m) => m.n === selMarker) || ms.at(-1);
  return `${ms.map((m) => `<div class="mrow${m.n === selMarker ? ' on' : ''}"><span class="mdia">${m.n}</span>
      <input class="inp" value="${esc(m.label || '')}" data-mlabel="${m.n}" aria-label="${esc(t('cam.marker_label_n', {n: m.n}))}" placeholder="${esc(t('cam.marker_label'))}">
      <span class="sm mut">${esc(Viewer.cellName([m.x, m.y], p.cols || 12, p.rows || 8))}</span></div>`).join('')}
    <div class="chips">${QUICK.map((k) => `<button class="chip-btn" data-act="cam-quick" data-v="${k}">${esc(t(`cam.quick.${k}`))}</button>`).join('')}</div>
    <span class="sm mut">${esc(t('cam.quick_for', {n: target.n}))}</span>`;
}

function askText(p) {
  const ms = p.markers || [];
  const m = ms.find((x) => x.n === selMarker) || ms.at(-1);
  const target = m ? t('cam.ask_marker', {n: m.n}) : t('cam.ask_cell', {cell: 'C4'});
  return `/kamera ${t('cam.ask_what', {id: p.id, target})}`;
}

function detailSide(p) {
  const hist = (C.hist[`photo:${p.id}`] || []).slice().reverse();
  const kids = C.photos.filter((x) => x.parent === p.id).map((x) => x.id);
  const ask = askText(p);
  return `<section class="col" style="gap:6px"><span class="lbl">${esc(t('cam.note'))}</span>
      <textarea class="inp" id="cam-note" rows="4" aria-label="${esc(t('cam.note'))}" placeholder="${esc(t('cam.note_ph'))}">${esc(p.note || '')}</textarea>
      <span class="sm mut" id="cam-note-st">${esc(t('cam.note_auto'))}</span></section>
    <section class="col" style="gap:8px"><div class="row"><span class="lbl grow">${esc(t('cam.markers_n', {n: (p.markers || []).length}))}</span>
      ${(p.markers || []).length ? `<button class="btn quiet" data-act="cam-markers-clear">${esc(t('cam.markers_clear'))}</button>` : ''}</div>
      <div class="col" id="cam-mrows" style="gap:6px">${markerRows(p)}</div></section>
    <section class="card col" style="gap:8px;padding:14px"><span class="lbl">${esc(t('cam.ask'))}</span><span class="sm mut">${esc(t('cam.ask_hint'))}</span>
      <div class="row"><code class="pre grow">${esc(ask)}</code>${copyBtn(ask)}</div></section>
    <section class="col" style="gap:6px"><span class="lbl">${esc(t('cam.history'))}</span>
      ${hist.length ? hist.map((h) => `<span class="sm">${esc(h.at.toLocaleTimeString(language(), {hour: '2-digit', minute: '2-digit'}))} · ${esc(h.label)}</span>`).join('') : `<span class="sm mut">${esc(t('cam.history_none'))}</span>`}</section>
    <section class="col" style="gap:6px"><span class="lbl">${esc(t('cam.file'))}</span>
      <span class="sm">${esc(t('cam.file_line', {id: p.id}))}</span>
      ${p.parent ? `<span class="sm">${esc(t('cam.crop_of'))} <button class="btn quiet" data-act="cam-open" data-v="${esc(p.parent)}">${esc(p.parent)}</button></span>` : ''}
      ${kids.length ? `<span class="sm">${esc(t('cam.crops'))} ${kids.map((k) => `<button class="btn quiet" data-act="cam-open" data-v="${esc(k)}">${esc(k)}</button>`).join('')}</span>` : ''}
      <button class="btn quiet" data-act="cam-open-folder">${esc(t('cam.show_folder'))} ↗</button></section>`;
}

function draw(p) {
  return (ctx, W, H, z) => {
    if (C.overlays && C.gridOn) Viewer.drawGrid(ctx, W, H, z, p.cols || 12, p.rows || 8);
    if (C.overlays) for (const m of p.markers || []) Viewer.drawMarker(ctx, W, H, z, m, 18, m.n === selMarker);
  };
}

/* --- build / update -------------------------------------------------------- */

export function build(el, screen, id) {
  host = el;
  if (V) { V.destroy(); V = null; }
  if (screen === 'photos') {
    el.innerHTML = `<div class="galgrid"><aside class="col filters-panel" id="cam-filters" style="gap:8px">${filterPanel()}</aside>
      <div class="col" id="cam-gallery" style="gap:14px;min-width:0">${gallery()}</div></div>${statusBar()}`;
    return;
  }
  const p = byId(id);
  if (!p) { el.innerHTML = `<div class="empty">${esc(t('cam.no_photo', {id}))}</div>`; return; }
  if (C.tool !== 'crop') C.tool = 'marker';
  selMarker = null;
  el.innerHTML = `${hubCopyNote()}${detailTop(p)}
    <div class="detailgrid"><div class="col" style="gap:10px;min-width:0"><div id="cam-ptools">${detailTools()}</div><div class="viewerhost" id="cam-pviewer"></div></div>
      <aside class="col" id="cam-pside" style="gap:16px">${detailSide(p)}</aside></div>${statusBar()}`;
  V = new Viewer(document.getElementById('cam-pviewer'), {
    src: img(p.id), srcHi: img(p.id, true), aspect: (p.width || 16) / (p.height || 9),
    cols: () => p.cols || 12, rows: () => p.rows || 8,
    draw: draw(p),
    rectMode: () => C.tool === 'crop',
    onTap: (x, y) => tapMarker(p, x, y),
    onRect: (r) => cropPhoto(p, r),
    onHover: (f) => V?.setHud('tr', f ? `<span>${esc(t('cam.field', {cell: Viewer.cellName(f, p.cols || 12, p.rows || 8)}))}</span>` : ''),
    onZoom: (z) => { const e = document.getElementById('cam-pz'); if (e) e.textContent = `${Math.round(z * 100)}%`; },
  });
  V.setHud('br', `<span class="big">${esc(p.id)}</span>`);
}

export function update(screen, id) {
  if (!host?.isConnected) return;
  const set = (elId, html) => { const e = document.getElementById(elId); if (e && e.innerHTML !== html) e.innerHTML = html; };
  if (screen === 'photos') {
    set('cam-filters', filterPanel());
    set('cam-gallery', gallery());
    return;
  }
  const p = byId(id);
  if (!p) return;
  set('cam-ptools', detailTools());
  const side = document.getElementById('cam-pside');
  if (side && !side.contains(document.activeElement)) side.innerHTML = detailSide(p);
  else set('cam-mrows', markerRows(p));
  V?.render();
}

export function leave() {
  if (V) { V.destroy(); V = null; }
  host = null;
}

/* --- actions --------------------------------------------------------------- */

async function saveMarkers(p, next, label) {
  const before = (p.markers || []).map((m) => ({...m}));
  const out = await run(() => call(`photos/${encodeURIComponent(p.id)}/markers-set`, 'POST', next));
  if (!out) return;
  p.markers = out.markers || next;
  pushUndo(label, async () => {
    const back = await call(`photos/${encodeURIComponent(p.id)}/markers-set`, 'POST', before);
    p.markers = back.markers || before;
  }, `photo:${p.id}`);
  update('photo', p.id);
}

function tapMarker(p, x, y) {
  if (C.tool !== 'marker') return;
  const ms = p.markers || [];
  const hit = ms.find((m) => Math.abs((m.x - x) * V.W) + Math.abs((m.y - y) * V.H) < (22 / V.z) * 1.2);
  if (hit && hit.n !== selMarker) { selMarker = hit.n; update('photo', p.id); return; }
  if (hit) { selMarker = null; saveMarkers(p, ms.filter((m) => m !== hit), t('cam.u.marker_del_n', {n: hit.n})); return; }
  const n = Math.max(0, ...ms.map((m) => m.n)) + 1;
  selMarker = n;
  saveMarkers(p, [...ms, {x: +x.toFixed(4), y: +y.toFixed(4), n}], t('cam.u.marker_add_n', {n}));
}

async function cropPhoto(p, r) {
  const out = await run(() => call(`photos/${encodeURIComponent(p.id)}/crop?${q({x0: r[0].toFixed(4), y0: r[1].toFixed(4), x1: r[2].toFixed(4), y1: r[3].toFixed(4)})}`, 'POST'), '', 'crop');
  if (!out) return;
  await loadPhotos();
  C.newIds.set(out.id, Date.now());
  pushUndo(t('cam.u.crop', {id: out.id}), () => call('photos/delete-many', 'POST', [out.id]).then(() => loadPhotos()), `photo:${p.id}`);
  say(`${esc(t('cam.cropped', {id: out.id, parent: p.id}))} <button class="btn quiet" data-act="cam-open" data-v="${esc(out.id)}">${esc(t('cam.open'))}</button>`);
  update('photo', p.id);
}

async function setLabel(p, n, label) {
  const next = (p.markers || []).map((m) => (m.n === n ? {...m, label: label || undefined} : m));
  await saveMarkers(p, next, t('cam.u.label', {n}));
}

async function deletePhotos(ids, fromDetail = false) {
  const out = await run(() => call('photos/delete-many', 'POST', ids), '', 'delete');
  if (!out) return;
  const done = out.deleted || [];
  // The refusal is said last: an error toast lasts, the "Trashed" one is only a convenience (Undo is also on the bar).
  const refused = () => { if ((out.refused || []).length) say(esc(t('cam.refused', {ids: out.refused.join(', ')})), true); };
  if (!done.length) { refused(); return; }
  let next = null;
  if (fromDetail) {
    const i = C.photos.findIndex((p) => p.id === ids[0]);
    next = C.photos[i + 1]?.id || C.photos[i - 1]?.id;
  }
  await loadPhotos();
  await loadTrash();
  pushUndo(t('cam.u.trash', {ids: done.join(', ')}), () => call('photos/restore', 'POST', done).then(() => Promise.all([loadPhotos(), loadTrash()])), 'gallery');
  say(`${esc(t('cam.trashed', {ids: done.join(', ')}))} <button class="btn quiet" data-act="cam-undo-gallery">${esc(t('cam.undo'))}</button>`);
  refused();
  C.sel.clear();
  if (fromDetail) hook.go(next ? `photo/${next}` : 'photos');
  else update('photos');
}

export function makeActions() {
  const quiet = (fn) => async (v, el, ev) => { await fn(v, el, ev); hook.paint(); return false; };
  return {
    'cam-f-cam': quiet((v) => { const s = new Set(C.f.cams); if (s.has(v)) s.delete(v); else s.add(v); C.f.cams = [...s]; }),
    'cam-f-kind': quiet((v) => { C.f.kind = v; }),
    'cam-f-has': quiet((v) => { C.f[v === 'marks' ? 'marks' : 'note'] = !C.f[v === 'marks' ? 'marks' : 'note']; }),
    'cam-f-when': quiet((v) => { C.f.when = v; }),
    'cam-f-clear': quiet(() => { C.f = {q: '', cams: [], kind: 'all', marks: false, note: false, when: 'all'}; const s = document.getElementById('cam-q'); if (s) s.value = ''; }),
    'cam-showwz': quiet(() => { C.showWz = !C.showWz; store.set('showWz', C.showWz); }),
    'cam-sel': quiet((v) => { if (C.sel.has(v)) C.sel.delete(v); else C.sel.add(v); }),
    'cam-sel-clear': quiet(() => C.sel.clear()),
    'cam-del-sel': quiet(() => deletePhotos([...C.sel])),
    'cam-del-one': quiet((v) => deletePhotos([v], true)),
    'cam-undo-gallery': quiet(async () => {
      const last = (C.hist.gallery || []).pop();
      if (last) await run(last.undo, t('cam.undone', {what: last.label}), 'undo');
    }),
    'cam-trash-mode': quiet(async () => { C.galMode = C.galMode === 'trash' ? 'grid' : 'trash'; disarm(); await loadTrash(); }),
    'cam-trash-empty': quiet(async (v, el) => {
      if (!confirmTap(el, {label: t('cam.trash_sure')})) return;
      const out = await run(() => call('photos/trash/empty', 'POST'), '', 'trash-empty');
      if (out) { say(esc(t('cam.trash_emptied', {n: out.removed_files ?? ''}))); await loadTrash(); }
    }),
    'cam-restore': quiet(async (v) => {
      const out = await run(() => call('photos/restore', 'POST', [v]), '', `restore:${v}`);
      if (out) { await Promise.all([loadPhotos(), loadTrash()]); say(esc(t('cam.restored', {id: v}))); }
    }),
    'cam-open-folder': quiet(async () => {
      const out = await run(() => call('photos/open-folder', 'POST'), '', 'open-folder');
      if (out) say(esc(t('cam.folder_opened')));
    }),
    'cam-ptool': quiet((v) => { C.tool = v; }),
    'cam-markers-clear': quiet(() => { const p = byId(C.arg); if (p) return saveMarkers(p, [], t('cam.u.markers_clear')); return null; }),
    'cam-quick': quiet((v) => {
      const p = byId(C.arg);
      const ms = p?.markers || [];
      const m = ms.find((x) => x.n === selMarker) || ms.at(-1);
      if (m) return setLabel(p, m.n, t(`cam.quick.${v}`));
      return null;
    }),
    'cam-send-extra': quiet((v) => sendToAdd(v, true)),
  };
}

/* The note saves itself; marker labels save on change. */
document.addEventListener('input', (event) => {
  if (event.target.id !== 'cam-note') return;
  const p = byId(C.arg);
  if (!p) return;
  const st = document.getElementById('cam-note-st');
  if (st) st.textContent = t('cam.note_typing');
  const text = event.target.value;
  clearTimeout(noteTimer);
  noteTimer = setTimeout(async () => {
    const before = p.note || '';
    const out = await run(() => call(`photos/${encodeURIComponent(p.id)}/note`, 'POST', text));
    if (!out) return;
    p.note = text;
    pushUndo(t('cam.u.note'), async () => { await call(`photos/${encodeURIComponent(p.id)}/note`, 'POST', before); p.note = before; }, `photo:${p.id}`);
    const s = document.getElementById('cam-note-st');
    if (s) s.textContent = t('cam.note_saved', {time: new Date().toLocaleTimeString(language(), {hour: '2-digit', minute: '2-digit'})});
  }, 700);
});

document.addEventListener('change', (event) => {
  const n = event.target.dataset?.mlabel;
  if (!n) return;
  const p = byId(C.arg);
  if (p) setLabel(p, Number(n), event.target.value.trim());
});

/** Keyboard on the photo screens; returns true when the key was used. */
export function onKey(event, screen) {
  const k = event.key;
  if (screen === 'photo') {
    if (k === 'z' || k === 'Z') { C.tool = 'marker'; hook.paint(); return true; }
    if (k === 'w' || k === 'W') { C.tool = 'crop'; hook.paint(); return true; }
    if (k === 'g' || k === 'G') { C.gridOn = !C.gridOn; store.set('grid', C.gridOn); hook.paint(); return true; }
    if (k === 'h' || k === 'H') { C.overlays = !C.overlays; V?.render(); return true; }
    const {older, newer} = neighbours(C.arg);
    if (k === 'ArrowLeft' && older) { hook.go(`photo/${older}`); return true; }
    if (k === 'ArrowRight' && newer) { hook.go(`photo/${newer}`); return true; }
    if (k === 'Delete') { deletePhotos([C.arg], true); return true; }
  }
  if (screen === 'photos') {
    if ((k === 'Delete' || k === 'Backspace') && C.sel.size) { deletePhotos([...C.sel]); return true; }
    if (k === 'Escape' && C.sel.size) { C.sel.clear(); hook.paint(); return true; }
  }
  return false;
}

/* --- compare before / after (sheet) --------------------------------------- */

export function compareSheet() {
  const [a, b] = [...C.sel].sort((x, y) => Number(x.slice(1)) - Number(y.slice(1)));
  if (!a || !b) return '';
  return `<h2 class="h2">${esc(t('cam.compare_title', {a, b}))}</h2>
    <div class="compare"><img src="${img(a)}" alt=""><img class="after" id="cam-after" src="${img(b)}" alt="" style="clip-path:inset(0 0 0 50%)">
      <i class="split" id="cam-split" style="left:50%"></i><span class="hudl">${esc(t('cam.before'))}</span><span class="hudr">${esc(t('cam.after'))}</span></div>
    <input type="range" min="0" max="100" value="50" data-compare aria-label="${esc(t('cam.compare'))}">`;
}

document.addEventListener('input', (event) => {
  if (!event.target.matches?.('[data-compare]')) return;
  const v = event.target.value;
  const after = document.getElementById('cam-after');
  const split = document.getElementById('cam-split');
  if (after) after.style.clipPath = `inset(0 0 0 ${v}%)`;
  if (split) split.style.left = `${v}%`;
});

export {number};
