/* "Picking": collect a project's parts by scanning the QR codes on bag labels
 * (spec 2026-11-18, stage 2).
 *
 * The list is ordered by box code, so one walk along the shelf picks it all.
 * A scan reads `…/#/part/<id>` from the label; the hub ticks the first open
 * item of that part. "Take off stock" is optional and only for counted stock.
 * Without BarcodeDetector (desktop browsers) the number is typed by hand.
 */

import {backLink, esc, getJson, hooks, icon, runWrite, state, toast, loading} from './core.js';
import {number, t} from './i18n.js';

const pk = {project: null, id: null, error: '', last: null, scanning: false, stream: null, timer: null, deduct: false};

export async function loadPick(id) {
  pk.id = id;
  try {
    pk.project = await getJson(`/api/hub/projects/${id}`);
    pk.error = '';
  } catch (error) {
    pk.error = error.message;
  }
  hooks.render();
}

function boxCodeOf(partId) {
  const row = state.byId?.get(partId);
  const loc = row?.locs?.find((l) => l.box != null);
  return loc ? (state.boxById.get(loc.box)?.code || '') : '';
}

function approx(partId) {
  const row = state.byId?.get(partId);
  return row ? row.q?.k !== 'exact' : true;
}

/** Part number from a scanned label: the card address, or a bare number. */
export function partIdFrom(text) {
  const m = String(text || '').match(/#\/part\/(\d+)/) || String(text || '').trim().match(/^#?(\d+)$/);
  return m ? Number(m[1]) : null;
}

async function sendPick(partId) {
  if (!partId) { pk.last = {status: 'unreadable'}; hooks.render(); return; }
  // One pick at a time (it may take stock off): a second submit of the typed
  // number while this one runs is refused. Not the hub-wide guard: the scanner
  // keeps reading and every button stays usable.
  await runWrite(async () => {
    const res = await fetch(`/api/hub/projects/${pk.id}/pick`, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({part_id: partId, deduct: pk.deduct && !approx(partId)}),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.status);
    pk.last = {...(await res.json()), part_id: partId};
    pk.project = await getJson(`/api/hub/projects/${pk.id}`);
  }, {lock: 'pick', onError: (error) => { pk.last = null; toast(error.message, true); }});
  hooks.render();
}

// The camera lives in its own panel outside the redrawn view: every redraw of
// the screen (after a scan, a status poll…) would otherwise replace the
// <video> and leave the detector looking at a removed, paused element.
function camPanel() {
  let panel = document.getElementById('pick-cam');
  if (!panel) {
    panel = document.createElement('div');
    panel.id = 'pick-cam';
    panel.className = 'pick-cam';
    panel.innerHTML = `<video id="pick-video" playsinline muted></video>
      <button class="btn" data-act="pick-stop">${esc(t('pick.stop'))}</button>`;
    document.body.append(panel);
  }
  return panel;
}

function stopScan() {
  clearInterval(pk.timer);
  pk.timer = null;
  pk.stream?.getTracks().forEach((tr) => tr.stop());
  pk.stream = null;
  pk.scanning = false;
  document.getElementById('pick-cam')?.remove();
}

async function startScan() {
  if (!('BarcodeDetector' in window)) { pk.last = {status: 'no_scanner'}; return; }
  const detector = new window.BarcodeDetector({formats: ['qr_code']});
  pk.stream = await navigator.mediaDevices.getUserMedia({video: {facingMode: 'environment'}});
  pk.scanning = true;
  const video = camPanel().querySelector('video');
  video.srcObject = pk.stream;
  await video.play();
  // One showing of a label = one tick. After a read the scanner waits until
  // no code is in view (the bag taken away) before it reads again, so a label
  // held still is not counted twice — and a part listed on two lines needs
  // the bag shown twice, on purpose.
  let armed = true;
  let busy = false;
  pk.timer = setInterval(async () => {
    if (busy) return;
    busy = true;
    try {
      const codes = await detector.detect(video).catch(() => []);
      const text = codes[0]?.rawValue;
      if (!text) { armed = true; return; }
      if (!armed) return;
      armed = false;
      await sendPick(partIdFrom(text));
    } finally {
      busy = false;
    }
  }, 400);
}

function lastLine() {
  const l = pk.last;
  if (!l) return '';
  const name = l.item?.wanted || (l.part_id ? `#${l.part_id}` : '');
  const text = {
    picked: t('pick.take', {n: number(l.take), name}),
    already: t('pick.already', {name}),
    not_on_list: t('pick.not_on_list', {n: l.part_id}),
    no_such_part: t('pick.no_such_part', {n: l.part_id}),
    unreadable: t('pick.unreadable'),
    no_scanner: t('pick.no_scanner'),
    error: t('state.error', {msg: l.msg}),
  }[l.status] || '';
  const extra = l.deducted ? ` · ${t('pick.deducted')}` : l.why_not === 'approx' ? ` · ${t('pick.not_deducted')}` : '';
  const cls = l.status === 'picked' ? 'q-x' : 'q-h';
  return `<div class="card row" style="gap:10px"><span class="chip ${cls}">${esc(t(`pick.st.${l.status}`))}</span><b>${esc(text + extra)}</b></div>`;
}

export function pickView(id) {
  if (pk.id !== id || !pk.project) {
    if (pk.error) return `<div class="empty">${esc(pk.error)}</div>`;
    if (pk.id !== id) { stopScan(); pk.last = null; loadPick(id); }
    return `${loading()}`;
  }
  const p = pk.project;
  const items = p.items.filter((l) => l.part_id != null && l.status !== 'skip')
    .map((l) => ({...l, code: boxCodeOf(l.part_id)}))
    // Box order = one walk along the shelf; loose parts last.
    .sort((a, b) => (!a.code - !b.code) || a.code.localeCompare(b.code, undefined, {numeric: true}));
  const done = items.filter((l) => l.picked_at).length;
  const rows = items.map((l) => `<div class="card row" style="gap:10px;padding:10px 14px">
      <span class="chip ${l.picked_at ? 'q-x' : ''}">${l.picked_at ? icon('check') : ''}${esc(l.code || t('box.loose'))}</span>
      <span class="grow">${esc(l.wanted)} <span class="mut">#${l.part_id}</span></span><b>× ${number(l.qty)}</b></div>`).join('');
  const unlinked = p.items.filter((l) => l.part_id == null && l.status !== 'skip').length;
  return `<nav class="crumb">${backLink(`#/project/${p.id}`)}<a href="#/project/${p.id}">${esc(p.ref)} ${esc(p.name)}</a> › <span>${esc(t('pick.title'))}</span></nav>
    <div class="row wrap" style="gap:12px;align-items:center"><h1 class="h1 grow">${esc(t('pick.title'))}</h1>
      <b class="big">${number(done)} / ${number(items.length)}</b></div>
    ${lastLine()}
    <div class="card col" style="gap:10px">
      ${pk.scanning
        ? `<button class="btn" data-act="pick-stop">${esc(t('pick.stop'))}</button>`
        : `<button class="btn pri" data-act="pick-scan">${icon('camera')}${esc(t('pick.scan'))}</button>`}
      <form class="row wrap" data-form="pick-number" style="gap:8px">
        <input class="inp grow" name="n" inputmode="numeric" aria-label="${esc(t('pick.number_ph'))}" autocomplete="off" placeholder="${esc(t('pick.number_ph'))}">
        <button class="btn" type="submit">${icon('check')}${esc(t('pick.tick'))}</button></form>
      <label class="row" style="gap:8px"><input type="checkbox" data-act="pick-deduct"${pk.deduct ? ' checked' : ''}>
        <span>${esc(t('pick.deduct'))}</span><span class="sm mut">${esc(t('pick.deduct_hint'))}</span></label>
    </div>
    <section class="col" style="gap:8px">${rows || `<div class="empty">${esc(t('pick.empty'))}</div>`}</section>
    ${unlinked ? `<p class="sm mut">${esc(t('pick.unlinked', {n: unlinked}))}</p>` : ''}`;
}

export function pickLeave() { stopScan(); }

export const forms = {
  'pick-number': async (data) => { await sendPick(partIdFrom(data.get('n'))); },
};

export function makeActions() {
  return {
    'pick-scan': async () => {
      try { await startScan(); } catch (error) { stopScan(); pk.last = null; toast(error.message, true); }
    },
    'pick-stop': () => { stopScan(); },
    'pick-deduct': (v, el) => { pk.deduct = Boolean(el.checked); return false; },
  };
}
