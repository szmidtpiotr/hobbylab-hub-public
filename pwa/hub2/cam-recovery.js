/* Camera module — recovery from boards (Kadr's "Odzysk", docs/16-kadr-funkcje.md 1.5, 2.19). */

import {confirmTap, esc, getJson, icon, loading, send, when} from './core.js';
import {number, t} from './i18n.js';
import Viewer from './viewer.js';
import {C, call, copyBtn, hook, img, loadLocations, loadRecovery, pushUndo, q, run, say, statusBar, thumbUrl} from './cam-core.js';

let V = null;
let host = null;
let board = null; // GET photos/<id>.json
let stages = {}; // k -> {stage, part_ids}
let activeK = null;
let askRect = null;
let storing = false;
let armAt = 0;
let joinFor = null;
let locTimer = 0;
let order = null; // GET /api/assistant/recovery/<id>: {job, bench_online, engine}
let ordering = false;

const STATUS_ORDER = {proposed: 0, question: 1, stored: 2, skipped: 3};

/** "P1-4", "1-4", "1/4", "#P1.04" → "P1-04"; anything else → "". */
export function normLoc(text) {
  const m = String(text || '').trim().toUpperCase().match(/^#?P?\s*(\d+)\s*[-/.\s]\s*(\d+)$/);
  return m ? `P${Number(m[1])}-${String(Number(m[2])).padStart(2, '0')}` : '';
}

async function loadBoard(id) {
  board = null;
  stages = {};
  if (!id) return;
  try {
    board = await call(`photos/${encodeURIComponent(id)}.json`);
  } catch (error) {
    say(esc(error.message), true);
    return;
  }
  const cands = board.candidates || [];
  if (activeK == null || !cands.some((c) => c.k === activeK)) activeK = (cands.find((c) => c.status === 'proposed') || cands[0])?.k ?? null;
  loadStages(id);
}

async function loadOrder(id) {
  const before = JSON.stringify(order);
  try {
    order = id ? await getJson(`/api/assistant/recovery/${encodeURIComponent(id)}`) : null;
  } catch { order = null; } // the hub has no assistant (Part-DB mode): the card keeps only the command
  return JSON.stringify(order) !== before;
}

async function loadStages(id) {
  try {
    const st = await call(`recovery/${encodeURIComponent(id)}/status`);
    const next = Object.fromEntries((st.items || []).map((i) => [i.k, i]));
    if (JSON.stringify(next) !== JSON.stringify(stages)) { stages = next; update(); }
  } catch { /* the hub may not know the board yet */ }
}

/* --- pieces ---------------------------------------------------------------- */

function sessionBar() {
  const b = C.boards.find((x) => x.id === board?.id) || {};
  const cands = board?.candidates || [];
  const stored = cands.filter((c) => c.status === 'stored');
  const pcs = stored.reduce((s, c) => s + (Number(c.qty) || 1), 0);
  const total = Math.max(1, cands.length);
  const seg = (n, cls) => (n ? `<i class="${cls}" style="flex:${n}"></i>` : '');
  const by = (s) => cands.filter((c) => c.status === s).length;
  return `<div class="sessbar"><div class="col grow" style="gap:4px;min-width:0"><span class="lbl">${esc(t('rec2.session'))}</span>
      <h3 class="h3 clamp1">${esc(board?.id || '')} · ${esc(board?.recovery?.board || b.board || '')}</h3></div>
    <div class="col" style="gap:6px;min-width:280px"><div class="progress">${seg(by('stored'), 'st')}${seg(by('proposed'), 'pr')}${seg(by('question'), 'qu')}${seg(by('skipped'), 'sk')}${cands.length ? '' : '<i style="flex:1"></i>'}</div>
      <span class="sm">${esc(t('rec2.counts', {stored: stored.length, pcs, proposed: by('proposed'), questions: by('question'), skipped: by('skipped')}))}</span></div>
    <div class="col" style="gap:2px"><span class="lbl">${esc(t('rec2.next_slot'))}</span><b class="h2 vt">${esc(C.loc.suggestion || 'P1-01')}</b></div>
    <button class="btn" data-act="rec2-summary">${esc(t('rec2.summary'))}</button>
    <span class="sm mut" style="display:none">${total}</span></div>`;
}

function boardList() {
  const rows = C.boards.map((b) => {
    const waiting = b.status === 'waiting' && !b.proposed && !b.stored;
    const line = waiting ? t('rec2.waiting') : `${t('rec2.x_of', {a: b.stored, b: b.stored + b.proposed})}${b.questions ? ` · ${t('rec2.question')}` : ''}`;
    return `<button class="boardrow${b.id === board?.id ? ' on' : ''}" data-act="rec2-board" data-v="${esc(b.id)}"><img loading="lazy" src="${thumbUrl(b.id)}" alt="">
      <span class="col"><b>${esc(b.id)}</b><span class="sm mut">${esc(line)}</span></span></button>`;
  }).join('');
  return `${rows}<button class="btn" data-act="cam-newboard">${icon('plus')}${esc(t('rec2.new_board'))}</button>
    <span class="sm mut">${esc(t('rec2.new_board_hint'))}</span>
    <span class="lbl">${esc(t('rec2.frames'))}</span>
    <span class="legend sm"><i class="lg pr"></i>${esc(t('rec2.f.proposed'))}</span><span class="legend sm"><i class="lg st"></i>${esc(t('rec2.f.stored'))}</span>
    <span class="legend sm"><i class="lg qu"></i>${esc(t('rec2.f.question'))}</span><span class="legend sm"><i class="lg sk"></i>${esc(t('rec2.f.skipped'))}</span>`;
}

function toolbar() {
  return `<div class="row wrap toolbar"><button class="btn${C.tool === 'ask' ? ' on' : ''}" data-act="rec2-asktool">${icon('edit')}${esc(t('rec2.ask_tool'))} <span class="kbd">Q</span></button>
    <span class="grow sm mut">${esc(t(C.tool === 'ask' ? 'rec2.tip_ask' : 'rec2.tip_select'))}</span>
    <span class="sm" id="rec2-z">${Math.round((V?.z || 1) * 100)}%</span>
    <button class="btn" data-act="rec2-fit">${esc(t('rec2.show_parts'))}</button>
    <button class="btn" data-act="rec2-whole">${esc(t('rec2.whole'))}</button></div>`;
}

function stars(n) {
  return `<span class="stars">${'★'.repeat(n || 0)}${'☆'.repeat(Math.max(0, 3 - (n || 0)))}</span>`;
}

function stageLine(c) {
  const s = stages[c.k];
  if (!s) return t('rec2.stage.sent');
  return t(`rec2.stage.${s.stage}`);
}

function activeCard(c) {
  if (c.status === 'proposed') {
    const full = C.loc.full;
    const pills = [c.cell && `${t('rec2.field')} ${c.cell}`, c.package, c.uncertain && `? ${t('rec2.uncertain')}${c.notes ? ` — ${c.notes}` : ''}`].filter(Boolean);
    const join = joinFor && joinFor.k === c.k ? `<div class="banner sm">${esc(t('rec2.slot_taken', {loc: joinFor.loc, what: joinFor.what}))}
        <button class="btn" data-act="rec2-join">${esc(t('rec2.join', {loc: joinFor.loc}))}</button></div>` : '';
    return `<section class="card col activec" style="gap:10px"><div class="row"><span class="dia"></span><h3 class="h3">K${c.k}</h3><b class="grow">${esc(c.name || '')}</b></div>
      <div class="chips">${pills.map((x) => `<span class="chip q-h">${esc(x)}</span>`).join('')}</div>
      ${c.why ? `<p class="sm">${esc(c.why)}</p>` : ''}
      ${c.error ? `<p class="sm vt">${esc(c.error)}</p>` : ''}
      ${full ? `<p class="sm vt">${esc(t('rec2.full'))}</p>` : ''}
      ${c.stars != null ? `<p class="sm">${stars(c.stars)} ${esc(c.rating_why || '')}${c.project ? ` · ${esc(c.project)}` : ''}</p>` : ''}
      <div class="row wrap" style="gap:8px;align-items:flex-end">
        <label class="fld" style="width:120px"><span>${esc(t('rec2.slot'))}</span><input class="inp" id="rec2-loc" value="${esc(full ? '' : C.loc.suggestion || '')}" placeholder="${esc(full ? t('rec2.full_ph') : 'P1-01')}"></label>
        <label class="fld" style="width:90px"><span>${esc(t('rec2.qty'))}</span><input class="inp" id="rec2-qty" type="number" min="1" value="${esc(c.qty || 1)}"></label>
        <button class="btn pri" data-act="rec2-store" ${storing || Date.now() < armAt ? 'disabled' : ''}>${esc(t('rec2.taken'))} ✓ <span class="kbd">Enter</span></button>
        <button class="btn" data-act="rec2-skip">${esc(t('rec2.skip'))}</button>
        <button class="btn" data-act="rec2-bag">${esc(t('rec2.bag'))}</button>
        ${c.asked_by === 'piotr' ? `<button class="btn quiet" data-act="rec2-delq">${esc(t('rec2.del_question'))}</button>` : ''}</div>
      ${join}
      <p class="sm mut">${esc(t('rec2.used', {list: (C.loc.used || []).join(', ') || '—'}))}</p></section>`;
  }
  const s = stages[c.k];
  const parts = s?.part_ids || [];
  return `<section class="card col" style="gap:8px"><div class="row"><h3 class="h3">K${c.k}</h3><b class="grow">${esc(c.name || '')}</b></div>
    ${c.status === 'stored' ? `<p>${c.bag ? esc(t('rec2.in_bag', {label: c.intake_label || ''})) : esc(t('rec2.in_box', {loc: c.location || '', qty: c.qty || 1}))}</p>
      <p class="sm">${esc(stageLine(c))}</p>
      <div class="row wrap">${parts.length ? parts.map((id) => `<a class="btn" href="#/part/${id}">${esc(t('rec2.part_card', {id}))}</a>`).join('') : `<a class="btn" href="#/add">${esc(t('rec2.open_queue'))}</a>`}</div>` : ''}
    ${c.status === 'question' ? `<p class="sm">${esc(c.question || '')}</p><p class="sm mut">${esc(t('rec2.q_waiting'))}</p>` : ''}
    ${c.why ? `<p class="sm mut">${esc(c.why)}</p>` : ''}
    <div class="row wrap">${c.status === 'skipped' ? `<button class="btn" data-act="rec2-unskip" data-v="${c.k}">${esc(t('rec2.unskip'))}</button>` : ''}
      ${c.status === 'question' || (c.asked_by === 'piotr' && c.status === 'skipped') ? `<button class="btn quiet" data-act="rec2-delq">${esc(t('rec2.del_question'))}</button>` : ''}</div></section>`;
}

/** "Order analysis" on the waiting card: the button, or what became of the order. */
function orderBlock() {
  if (!order) return '';
  const job = order.job;
  const time = (iso) => when(iso, {style: 'time'});
  if (job?.state === 'open') {
    return `<div class="row wrap"><span class="sm grow">${esc(t('rec2.order_ordered', {time: time(job.created_at)}))}</span>
      <button class="btn quiet" data-act="rec2-order-cancel" data-v="${job.id}">${esc(t('rec2.order_cancel'))}</button></div>`;
  }
  if (job?.state === 'taken') return `<span class="sm">${esc(t('rec2.order_running', {time: time(job.updated_at)}))}</span>`;
  const failed = job?.state === 'failed' && !job.cancelled ? `<p class="sm vt">${esc(t('rec2.order_failed', {why: job.answer || '—'}))}</p>` : '';
  return `${failed}<div class="row"><button class="btn pri" data-act="rec2-order"${ordering ? ' disabled' : ''}>${esc(t('rec2.order'))}</button></div>`;
}

/** The honest sentence after ordering (design 11.5): what the assistant will do, or why it cannot yet. */
function orderToast(out, id) {
  const status = out.wake?.status;
  if (status === 'started' || status === 'after_current') return `${t(status === 'started' ? 'ast.w.started' : 'ast.w.after')} ${t('rec2.order_appear', {id})}`;
  if (status === 'nothing') return t(out.bench_online ? 'rec2.order_poll' : 'rec2.order_off');
  if (status === 'no_key') return t('rec2.order_nokey');
  if (status === 'paused') return t('ast.w.paused');
  return t('rec2.order_poll');
}

function sideColumn() {
  if (!board) return `${loading()}`;
  const cands = (board.candidates || []).slice().sort((a, b) => (STATUS_ORDER[a.status] ?? 9) - (STATUS_ORDER[b.status] ?? 9) || a.k - b.k);
  const out = [];
  if (askRect) {
    out.push(`<section class="card col" style="gap:8px"><b>${esc(t('rec2.marked'))}</b>
      <textarea class="inp" id="rec2-askq" rows="2" aria-label="${esc(t('rec2.ask_ph'))}" placeholder="${esc(t('rec2.ask_ph'))}"></textarea>
      <div class="row end"><button class="btn quiet" data-act="rec2-askcancel">${esc(t('common.cancel'))}</button>
        <button class="btn${cands.some((c) => c.status === 'proposed') ? '' : ' pri'}" data-act="rec2-asksave">${esc(t('rec2.ask_save'))} <span class="kbd">Enter</span></button></div></section>`);
  }
  if (!cands.length && board.recovery?.status === 'waiting') {
    out.push(`<section class="card col" style="gap:8px"><b>${esc(t('rec2.waiting_title'))}</b>
      ${orderBlock()}<span class="sm mut">${esc(t('rec2.waiting_hint'))}</span>
      <div class="row"><code class="pre grow">/odzysk ${esc(board.id)}</code>${copyBtn(`/odzysk ${board.id}`)}</div></section>`);
  }
  const active = cands.find((c) => c.k === activeK);
  const proposed = cands.filter((c) => c.status === 'proposed');
  const questions = cands.filter((c) => c.status === 'question');
  const done = cands.filter((c) => c.status === 'stored' || c.status === 'skipped');
  const row = (c, right) => `<button class="candrow${c.k === activeK ? ' on' : ''} ${c.status}" data-act="rec2-k" data-v="${c.k}"><b>K${c.k}</b><span class="grow">${esc(c.name || '')}</span>${right}</button>`;
  if (proposed.length) {
    out.push(`<span class="lbl">${esc(t('rec2.to_desolder', {n: proposed.length}))}</span>`);
    if (active?.status === 'proposed') out.push(activeCard(active));
    out.push(...proposed.filter((c) => c.k !== activeK).map((c) => row(c, `${stars(c.stars)}<span class="sm mut">${esc(c.cell || '')}</span>`)));
  }
  if (questions.length) {
    out.push(`<span class="lbl">${esc(t('rec2.questions', {n: questions.length}))}</span>`);
    out.push(...questions.map((c) => row(c, `<span class="sm mut">${esc(t('rec2.q_short'))}</span>`)));
  }
  if (done.length) {
    out.push(`<span class="lbl">${esc(t('rec2.done'))}</span>`);
    out.push(...done.map((c) => row(c, c.status === 'stored' ? `<span class="sm">${esc(c.bag ? t('rec2.bag_short') : `${c.location || ''} ×${c.qty || 1}`)}</span>` : `<span class="sm mut">${esc(t('rec2.restore'))}</span>`)));
  }
  if (active && active.status !== 'proposed') out.push(activeCard(active));
  out.push(`<button class="btn danger" data-act="rec2-remove">${icon('trash')}${esc(t('rec2.remove'))}</button>`);
  return out.join('');
}

function draw(ctx, W, H, z) {
  const cands = board?.candidates || [];
  for (const c of cands) if (c.k !== activeK) Viewer.drawFrame(ctx, W, H, z, c, false);
  const a = cands.find((c) => c.k === activeK);
  if (a) Viewer.drawFrame(ctx, W, H, z, a, true);
  if (askRect) Viewer.drawRect(ctx, W, H, z, askRect, '#EDE9E2', t('rec2.question'));
}

/* --- build / update -------------------------------------------------------- */

export async function build(el, id) {
  host = el;
  if (V) { V.destroy(); V = null; }
  await loadRecovery();
  const boardId = id || C.boards[0]?.id;
  if (!boardId) {
    el.innerHTML = `<div class="empty col" style="gap:12px"><b>${esc(t('rec2.none'))}</b><span>${esc(t('rec2.none_hint'))}</span>
      <a class="btn pri" href="#/module/camera">${esc(t('rec2.to_camera'))}</a></div>${statusBar()}`;
    return;
  }
  C.arg = boardId;
  if (C.tool !== 'ask') C.tool = 'select';
  askRect = null;
  order = null;
  await Promise.all([loadBoard(boardId), loadLocations(), loadOrder(boardId)]);
  el.innerHTML = `<div id="rec2-session">${sessionBar()}</div>
    <div class="recgrid"><aside class="col" id="rec2-boards" style="gap:8px">${boardList()}</aside>
      <div class="col" style="gap:10px;min-width:0"><div id="rec2-tools">${toolbar()}</div><div class="viewerhost" id="rec2-viewer"></div>
        <p class="sm">${board?.recovery?.summary ? `<b>${esc(t('rec2.assistant'))}</b> ${esc(board.recovery.summary)}` : ''}</p></div>
      <aside class="col" id="rec2-side" style="gap:10px">${sideColumn()}</aside></div>${statusBar()}`;
  V = new Viewer(document.getElementById('rec2-viewer'), {
    src: img(boardId), srcHi: img(boardId, true), aspect: (board?.width || 16) / (board?.height || 9),
    cols: () => board?.cols || 12, rows: () => board?.rows || 8,
    draw,
    rectMode: () => C.tool === 'ask',
    onTap: (x, y) => {
      const hits = (board?.candidates || []).filter((c) => Math.abs(x - c.x) <= c.w + 0.004 && Math.abs(y - c.y) <= c.h + 0.004);
      hits.sort((a, b) => a.w * a.h - b.w * b.h);
      if (hits[0]) { activeK = hits[0].k; joinFor = null; update(); }
    },
    onRect: async (r) => {
      if (askRect) await saveAsk(true);
      askRect = r;
      update();
      document.getElementById('rec2-askq')?.focus();
    },
    onZoom: (z) => { const e = document.getElementById('rec2-z'); if (e) e.textContent = `${Math.round(z * 100)}%`; },
  });
  fitParts();
  clearInterval(locTimer);
  locTimer = setInterval(async () => {
    if (document.visibilityState !== 'visible' || storing) return;
    const before = C.loc.suggestion;
    await loadLocations();
    if (board && !(board.candidates || []).length && board.recovery?.status === 'waiting') {
      // The assistant may have taken the order or finished it since the card was drawn.
      const changed = await loadOrder(board.id);
      if (order?.job && ['open', 'taken'].includes(order.job.state)) await loadBoard(board.id);
      if (changed) update();
    }
    const input = document.getElementById('rec2-loc');
    if (input && document.activeElement !== input && (!input.value || input.value === before)) input.value = C.loc.suggestion || '';
  }, 15000);
}

function fitParts() {
  const cands = board?.candidates || [];
  if (!V || !cands.length) return;
  const r = [Math.min(...cands.map((c) => c.x - c.w)), Math.min(...cands.map((c) => c.y - c.h)), Math.max(...cands.map((c) => c.x + c.w)), Math.max(...cands.map((c) => c.y + c.h))];
  V.focus(r, 0.05);
}

export function update() {
  if (!host?.isConnected) return;
  const set = (id, html) => { const e = document.getElementById(id); if (e && e.innerHTML !== html) e.innerHTML = html; };
  set('rec2-session', sessionBar());
  set('rec2-boards', boardList());
  set('rec2-tools', toolbar());
  const side = document.getElementById('rec2-side');
  if (side && !side.contains(document.activeElement)) side.innerHTML = sideColumn();
  V?.render();
}

export function leave() {
  if (V) { V.destroy(); V = null; }
  clearInterval(locTimer);
  host = null;
}

/* --- actions --------------------------------------------------------------- */

async function refreshBoard() {
  await Promise.all([loadRecovery(), loadBoard(board.id), loadLocations()]);
  update();
}

async function saveAsk(quietly = false) {
  if (!askRect || !board) return;
  const text = document.getElementById('rec2-askq')?.value.trim() || t('rec2.ask_default');
  const r = askRect;
  askRect = null;
  const out = await run(() => call(`recovery/${encodeURIComponent(board.id)}/ask?${q({x0: r[0].toFixed(4), y0: r[1].toFixed(4), x1: r[2].toFixed(4), y1: r[3].toFixed(4), text})}`, 'POST'), '', 'ask');
  if (!out) return;
  const ks = (out.candidates || []).map((c) => c.k);
  if (!quietly && ks.length) activeK = Math.max(...ks);
  say(`${esc(t('rec2.asked'))} <code>/odzysk ${esc(board.id)}</code> ${copyBtn(`/odzysk ${board.id}`)}`);
  await refreshBoard();
}

async function store({bag = false, join = false} = {}) {
  const c = (board?.candidates || []).find((x) => x.k === activeK);
  if (!c || c.status !== 'proposed' || storing) return;
  const qty = Math.max(1, Number(document.getElementById('rec2-qty')?.value) || 1);
  let loc = '';
  if (!bag) {
    const raw = join ? joinFor?.loc : document.getElementById('rec2-loc')?.value;
    loc = normLoc(raw);
    if (!loc) { say(esc(t('rec2.bad_slot', {text: raw || ''})), true); return; }
    if (!join && (C.loc.used || []).includes(loc)) {
      const slot = (C.loc.slots || []).find((s) => s.slot === loc);
      joinFor = {k: c.k, loc, what: slot?.name || '?'};
      update();
      return;
    }
  }
  storing = true;
  update();
  const params = bag ? {location: '', qty, bag: 1} : {location: loc, qty, join: join ? 1 : ''};
  const out = await run(() => call(`recovery/${encodeURIComponent(board.id)}/${c.k}/store?${q(params)}`, 'POST'), '', 'store');
  storing = false;
  armAt = Date.now() + 1500;
  joinFor = null;
  const done = out && (out.candidates || []).find((x) => x.k === c.k);
  if (done && done.status === 'stored') {
    pushUndo(t('rec2.u.store', {k: c.k}), () => call(`recovery/${encodeURIComponent(board.id)}/${c.k}/unstore`, 'POST').then(refreshBoard), `rec:${board.id}`);
    // The bag's label is to be written down: it stays in the status line, big.
    if (bag) say(`<b class="vt h3">${esc(t('rec2.bagged', {k: c.k, label: done.intake_label || ''}))}</b>`, false, true);
    else say(esc(join ? t('rec2.joined', {k: c.k, loc}) : t('rec2.stored', {k: c.k, loc, label: done.intake_label || ''})));
    const next = (out.candidates || []).find((x) => x.status === 'proposed');
    activeK = next?.k ?? activeK;
  } else if (done?.error) {
    say(esc(done.error), true);
  }
  await refreshBoard();
  setTimeout(update, 1600);
}

export function makeActions() {
  const quiet = (fn) => async (v, el, ev) => { await fn(v, el, ev); update(); return false; };
  return {
    'rec2-board': quiet((v) => { activeK = null; hook.go(`recovery/${v}`); }),
    'rec2-k': quiet((v) => { activeK = Number(v); joinFor = null; loadLocations().then(update); }),
    'rec2-order': quiet(async (v, el) => {
      if (!board || ordering) return;
      el?.blur?.(); // the card is redrawn only while no control in it has focus
      if (order && order.engine !== 'api') { say(esc(t('rec2.order_engine', {id: board.id})), true); return; }
      ordering = true;
      update();
      try {
        const out = await run(() => send('POST', '/api/assistant/recovery', {photo: board.id}), '', 'order');
        if (out) say(esc(orderToast(out, board.id)));
      } finally { ordering = false; }
      await loadOrder(board.id);
    }),
    'rec2-order-cancel': quiet(async (v, el) => {
      el?.blur?.();
      await run(() => send('DELETE', `/api/assistant/recovery/${Number(v)}`), t('rec2.order_cancelled'), `ordercancel:${v}`);
      await loadOrder(board.id);
    }),
    'rec2-asktool': quiet(() => { C.tool = C.tool === 'ask' ? 'select' : 'ask'; }),
    'rec2-fit': quiet(() => fitParts()),
    'rec2-whole': quiet(() => V?.reset()),
    'rec2-askcancel': quiet(() => { askRect = null; }),
    'rec2-asksave': quiet(() => saveAsk()),
    'rec2-store': quiet(() => store()),
    'rec2-join': quiet(() => store({join: true})),
    'rec2-bag': quiet(() => store({bag: true})),
    'rec2-skip': quiet(async () => {
      const k = activeK;
      const out = await run(() => call(`recovery/${encodeURIComponent(board.id)}/${k}/skip`, 'POST'), '', 'skip');
      if (out) pushUndo(t('rec2.u.skip', {k}), () => call(`recovery/${encodeURIComponent(board.id)}/${k}/unskip`, 'POST').then(refreshBoard), `rec:${board.id}`);
      await refreshBoard();
    }),
    'rec2-unskip': quiet(async (v) => { await run(() => call(`recovery/${encodeURIComponent(board.id)}/${Number(v)}/unskip`, 'POST'), '', `unskip:${v}`); await refreshBoard(); }),
    'rec2-delq': quiet(async (v, el) => { if (!confirmTap(el)) return; await run(() => call(`recovery/${encodeURIComponent(board.id)}/${activeK}/delete`, 'POST'), '', 'delq'); activeK = null; await refreshBoard(); }),
    'rec2-remove': quiet(async (v, el) => {
      if (!confirmTap(el, {label: t('rec2.remove_sure')})) return;
      const out = await run(() => call(`recovery/${encodeURIComponent(board.id)}/remove`, 'POST'), t('rec2.removed', {id: board.id}), 'remove');
      if (out) { await loadRecovery(); hook.go('recovery'); }
    }),
  };
}

/** Keyboard on recovery; returns true when the key was used. */
export function onKey(event) {
  const k = event.key;
  if (k === 'q' || k === 'Q') { C.tool = C.tool === 'ask' ? 'select' : 'ask'; update(); return true; }
  if (k === 'Enter') { store(); return true; }
  if (k === 'Escape') {
    if (askRect) { askRect = null; update(); return true; }
    if (C.tool === 'ask') { C.tool = 'select'; update(); return true; }
  }
  return false;
}

/* Enter in the fields: store / save the question. */
document.addEventListener('keydown', (event) => {
  if (event.key !== 'Enter') return;
  if (event.target.id === 'rec2-loc') {
    event.preventDefault();
    event.target.value = normLoc(event.target.value) || event.target.value;
    store();
  } else if (event.target.id === 'rec2-askq' && !event.shiftKey) {
    event.preventDefault();
    saveAsk();
  }
});

document.addEventListener('change', (event) => {
  if (event.target.id === 'rec2-loc') event.target.value = normLoc(event.target.value) || event.target.value;
});

/* --- day summary (sheet) --------------------------------------------------- */

export async function daySummary() {
  const metas = await Promise.all(C.boards.map((b) => call(`photos/${encodeURIComponent(b.id)}.json`).catch(() => null)));
  const rows = [];
  for (const m of metas.filter(Boolean)) {
    for (const c of m.candidates || []) {
      if (c.status === 'stored') rows.push({id: m.id, k: c.k, name: c.name, where: c.bag ? `${t('rec2.bag_short')} ${c.intake_label || ''}` : `${c.location} ×${c.qty || 1}`, qty: Number(c.qty) || 1});
    }
  }
  return `<h2 class="h2">${esc(t('rec2.summary'))}</h2>
    <p class="mut">${esc(t('rec2.summary_total', {n: rows.length, pcs: rows.reduce((s, r) => s + r.qty, 0)}))}</p>
    <div class="col" style="gap:4px">${rows.map((r) => `<div class="row sm"><b style="width:90px">${esc(r.id)} · K${r.k}</b><span class="grow">${esc(r.name || '')}</span><span>${esc(r.where)}</span></div>`).join('') || `<p class="mut">${esc(t('rec2.summary_none'))}</p>`}</div>
    <p class="sm mut">${esc(t('rec2.summary_hint'))}</p>`;
}

export {icon, number};
