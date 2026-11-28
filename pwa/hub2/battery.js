/* The battery tester screen (stage 14.2, ADR-041): an Atorch DL24 at the
 * bench, driven by the bench program's `battery` driver. The hub draws the
 * screen and talks to the driver through /api/hub/modules/battery/call/…
 *
 * The test itself lives in the driver (hours long, survives closing this
 * screen); this screen only starts it, shows it and stops it. The result goes
 * from the driver to the unit's card on its own.
 */

import {esc, getJson, guarded, hooks, icon, runWrite, send, state, toast, loading} from './core.js';
import {measurementBlock} from './units.js';
import {fixed, language, number, t} from './i18n.js';

const API = '/api/hub/modules/battery/call/api';
const POLL_MS = 5000;

const bt = {status: null, error: '', units: null, parts: [], samples: [], timer: 0, loadedAt: 0, seq: 0,
  form: {unit: '', current: '', cutoff: '', manual: false}, plan: null, planFor: null, profiles: null, quick: null, due: [],
  pack: {part: '', series: '3', parallel: '1', result: null},
  mode: localStorage.getItem('hub-battery-mode') || 'battery', srcBusy: null, cableRef: null,
  src: {charger: {unit: '', part: '', nominal: 'auto', max_a: '', label_a: '', label_w: '', result: null},
    powerbank: {unit: '', part: '', label_mah: '', current: '1.0', result: null}, cable: {unit: '', part: '', result: null}}}; // what the person picked survives the 5 s redraw

function onScreen() {
  return location.hash.startsWith('#/module/battery');
}

export async function loadBattery() {
  clearTimeout(bt.timer);
  // A reading that started before a start / stop click is older than what the
  // click returned: drop it, or the screen jumps back for a moment.
  const seq = ++bt.seq;
  try {
    const status = await getJson(`${API}/status`);
    if (seq !== bt.seq) return;
    bt.status = status;
    bt.error = '';
  } catch (error) {
    if (seq !== bt.seq) return;
    bt.error = error.message;
  }
  const run = bt.status?.run;
  if (run?.state === 'running' || (run && !bt.samples.length)) {
    bt.samples = (await getJson(`${API}/run/samples`).catch(() => ({samples: []}))).samples;
  }
  if (!bt.units || Date.now() - bt.loadedAt > 60000) {
    const out = await getJson('/api/hub/battery/units').catch(() => null);
    if (out) { bt.units = out.units; bt.parts = out.parts; bt.loadedAt = Date.now(); }
    bt.due = (await getJson('/api/hub/battery/due').catch(() => ({due: []}))).due;
  }
  // The rest voltage decides what may start: read the plan again with every
  // reading while no test runs (a cell put in the holder shows up in 5 s).
  if (!bt.status?.run && bt.form.unit && !String(bt.form.unit).startsWith('new:')) await loadPlan(bt.form.unit, false);
  if (onScreen()) {
    redraw();
    bt.timer = setTimeout(() => { if (onScreen()) loadBattery(); }, POLL_MS);
  }
}

const v = (mv) => (mv == null ? '—' : `${(mv / 1000).toLocaleString(language(), {minimumFractionDigits: 3, maximumFractionDigits: 3})} V`);
const a = (ma) => (ma == null ? '—' : `${(ma / 1000).toLocaleString(language(), {minimumFractionDigits: 2, maximumFractionDigits: 3})} A`);

function duration(s) {
  if (s == null) return '—';
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return h ? t('bat.hm', {h, m}) : t('bat.m', {m});
}

function liveGrid(live) {
  if (!live) return `<p class="sm mut">${esc(t('bat.no_reading'))}</p>`;
  // The screen is read again every 5 s. Voltage, current, capacity and time move with nearly every
  // reading: a tint on them would strobe, so they carry no key. The temperature (whole degrees) and the
  // load's state change rarely and mean something, so only those two get the changed-value tint (P7.2).
  const cells = [
    [t('bat.voltage'), v(live.mv)], [t('bat.current'), a(live.ma)],
    [t('bat.capacity'), `${number(live.mah ?? 0)} mAh`], [t('bat.temp'), `${live.temp ?? '—'} °C`, 'temp'],
    [t('bat.time'), duration(live.time_s)], [t('bat.load'), t(live.on ? 'bat.on' : 'bat.off'), 'load'],
  ];
  return `<div class="params">${cells.map(([k, val, key]) => `<div class="param"${key ? ` data-k="bat-live-${key}"` : ''}><span class="k">${esc(k)}</span><span class="v">${esc(val)}</span></div>`).join('')}</div>`;
}

/** Voltage over capacity as an SVG line (the chart on the unit card is drawn by the hub). */
function chart(samples, cutoffV) {
  const pts = samples.filter((s) => s[1] > 0);
  if (pts.length < 2) return `<p class="sm mut">${esc(t('bat.chart_wait'))}</p>`;
  const W = 640; const H = 240; const P = 30;
  const maxMah = Math.max(100, ...pts.map((s) => s[3]));
  const vs = pts.map((s) => s[1] / 1000);
  const lo = Math.min(cutoffV, ...vs) - 0.05; const hi = Math.max(...vs) + 0.05;
  const x = (m) => P + ((W - 2 * P) * m) / maxMah;
  const y = (volt) => H - P - ((H - 2 * P) * (volt - lo)) / (hi - lo);
  const line = pts.map((s) => `${x(s[3]).toFixed(1)},${y(s[1] / 1000).toFixed(1)}`).join(' ');
  return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:720px;background:var(--surface);border-radius:8px">
    <line x1="${P}" x2="${W - P}" y1="${y(cutoffV)}" y2="${y(cutoffV)}" stroke="var(--verm)" stroke-dasharray="6 6"/>
    <text x="${P + 4}" y="${y(cutoffV) - 4}" fill="var(--verm)" font-size="12">${esc(t('bat.cutoff_line', {v: fixed(cutoffV, 2)}))}</text>
    <polyline points="${line}" fill="none" stroke="var(--teal)" stroke-width="2.5"/>
    <text x="${P}" y="16" font-size="12" fill="currentColor">${esc(v(pts[0][1]))}</text>
    <text x="${W - P}" y="${H - 8}" text-anchor="end" font-size="12" fill="currentColor">${esc(`${number(maxMah)} mAh`)}</text>
  </svg>`;
}

function unitOptions() {
  const units = (bt.units || []).filter((u) => u.battery);
  const opts = units.map((u) => `<option value="${u.id}"${String(u.id) === bt.form.unit ? ' selected' : ''}>${esc(u.label)} · ${esc(u.part_name)}${u.last_mah ? ` · ${esc(number(u.last_mah))} mAh` : ''}</option>`).join('');
  const parts = bt.parts.map((p) => `<option value="new:${p.id}"${`new:${p.id}` === bt.form.unit ? ' selected' : ''}>${esc(t('bat.new_unit_of', {name: p.name}))}</option>`).join('');
  return `${opts}${parts ? `<optgroup label="${esc(t('bat.new_unit'))}">${parts}</optgroup>` : ''}`;
}

/* --- stage 14.3: the test chosen by type, not by numbers --------------------- */

// Simple pictures for the type picker (someone without battery knowledge
// recognises the thing, not the chemistry's name).
const TYPE_PIC = {
  liion: '<rect x="20" y="8" width="24" height="48" rx="5"/><rect x="27" y="4" width="10" height="5" rx="1"/><path d="M27 30h10M32 25v10"/>',
  lifepo4: '<rect x="16" y="10" width="32" height="46" rx="6"/><rect x="26" y="5" width="12" height="6" rx="1"/><path d="M26 32h12"/>',
  nimh: '<rect x="24" y="12" width="16" height="42" rx="3"/><rect x="29" y="8" width="6" height="5" rx="1"/><path d="M28 24h8"/>',
  lead6: '<rect x="8" y="18" width="48" height="34" rx="3"/><rect x="14" y="12" width="8" height="6"/><rect x="42" y="12" width="8" height="6"/><path d="M28 34h8"/>',
  lead12: '<rect x="6" y="16" width="52" height="38" rx="3"/><rect x="12" y="10" width="9" height="6"/><rect x="43" y="10" width="9" height="6"/><path d="M26 35h12M32 29v12"/>',
};
const pic = (key, size = 56) => `<svg viewBox="0 0 64 64" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true">${TYPE_PIC[key] || ''}</svg>`;

/** Redraw, unless someone is filling in the start form (an open list would close). */
function redraw() {
  if (!formInUse()) hooks.render();
}

// A list counts as open from the press on it until a choice or leaving it;
// a field counts while it has the cursor. Buttons and a chosen list do not
// hold the screen (2026-11-19: holding them hid a fresh plan and result).
let listOpen = false;
document.addEventListener('pointerdown', (event) => {
  listOpen = Boolean(event.target.closest?.('form[data-form^="bat-"] select'));
});
document.addEventListener('focusout', (event) => {
  if (event.target.matches?.('form[data-form^="bat-"] select')) listOpen = false;
});

function formInUse() {
  if (bt.status?.run) return false;
  const el = document.activeElement;
  if (!el?.closest?.('form[data-form^="bat-"]')) return false;
  if (el.tagName === 'SELECT') return listOpen;
  return el.tagName === 'INPUT' || el.tagName === 'TEXTAREA';
}

async function loadPlan(unitId, draw = true) {
  if (!unitId || String(unitId).startsWith('new:')) { bt.plan = null; return; }
  bt.planFor = String(unitId);
  try {
    const plan = await getJson(`/api/hub/battery/units/${unitId}/plan`);
    if (bt.planFor === String(unitId)) bt.plan = plan;
  } catch (error) {
    bt.plan = {error: error.message};
  }
  if (draw && onScreen()) redraw();
}

async function loadProfiles() {
  if (!bt.profiles) bt.profiles = await getJson('/api/hub/battery/profiles').catch(() => ({types: [], cells: []}));
  return bt.profiles;
}

const UNIT_KEY = 'hub-battery-unit'; // the chosen unit survives a reload

function chosenUnit() {
  const units = (bt.units || []).filter((u) => u.battery);
  if (!bt.form.unit && units.length) {
    const saved = localStorage.getItem(UNIT_KEY);
    bt.form.unit = units.some((u) => String(u.id) === saved) ? saved : String(units[0].id);
  }
  if (bt.form.unit && !String(bt.form.unit).startsWith('new:')) localStorage.setItem(UNIT_KEY, bt.form.unit);
  return bt.form.unit;
}

function precheckBlock(p) {
  const checks = p.precheck || [];
  if (!checks.length) return p.rest_mv ? `<p class="sm"><span class="st on"></span> ${esc(t('bat.pre.ok', {v: v(p.rest_mv)}))}</p>` : '';
  return checks.map((c) => `<p class="sm ${c.level === 'block' ? 'vt' : ''}"><span class="st ${c.level === 'block' ? 'err' : 'busy'}"></span>
    ${esc(t(`bat.pre.${c.code}`, {v: v(p.rest_mv)}))}</p>`).join('');
}

function verdictLine(vd) {
  if (!vd) return '';
  const cls = {good: 'on', weak: 'busy', bad: 'err'}[vd.state] || 'off';
  return `<p class="sm"><span class="st ${cls}"></span> ${esc(vd.text || '')}</p>`;
}

const day = (iso) => new Date(iso).toLocaleDateString(language(), {day: 'numeric', month: 'short'});

/** Self-discharge of the chosen unit (stage 14.4): start, what is due, the checks. */
function sdBlock(p, blocked) {
  const sd = p.self_discharge;
  const checks = (sd?.checks || []).map((c) => `<li>${esc(t('bat.sd.check_line', {days: c.days, v: v(c.v * 1000), d: c.drop_mv_day}))}</li>`).join('');
  let body;
  if (!sd || sd.finished) {
    body = `${sd?.finished ? `<p class="sm">${esc(t('bat.sd.finished', {v: v(sd.start_v * 1000)}))}</p><ul class="sm">${checks}</ul>` : ''}
      <p class="sm mut">${esc(t('bat.sd.hint'))}</p>
      <div><button type="button" class="btn" data-act="bat-sd-start"${blocked ? ' disabled' : ''}>${esc(t('bat.sd.start'))}</button></div>`;
  } else {
    body = `<p class="sm">${esc(t('bat.sd.running', {v: v(sd.start_v * 1000), at: day(sd.started_at)}))}</p>
      ${checks ? `<ul class="sm">${checks}</ul>` : ''}
      <p class="sm ${sd.due_now ? '' : 'mut'}">${esc(t(sd.due_now ? 'bat.sd.due_now' : 'bat.sd.due', {day: sd.due.day, at: day(sd.due.at)}))}</p>
      <div><button type="button" class="btn" data-act="bat-sd-check"${blocked ? ' disabled' : ''}>${esc(t('bat.sd.check'))}</button></div>`;
  }
  return `<details${sd && !sd.finished ? ' open' : ''}><summary class="lbl">${esc(t('bat.sd.title'))}</summary>
    <div class="col" style="gap:6px;margin-top:6px">${body}</div></details>`;
}

/** Reminders: self-discharge checks of all units (stage 14.4). */
function dueBlock() {
  const due = bt.due || [];
  if (!due.length) return '';
  return `<section class="card col" style="gap:8px"><h3 class="h3">${esc(t('bat.due.title'))}</h3>
    ${due.map((d) => `<button type="button" class="row wrap pick" data-act="bat-pick" data-v="${d.unit_id}" style="gap:10px;text-align:left">
      <span class="st ${d.due_now ? 'busy' : 'off'}"></span><b>${esc(d.label)}</b>
      <span class="grow sm">${esc(t(d.due_now ? 'bat.due.now' : 'bat.due.later', {day: d.day, at: day(d.at)}))}</span></button>`).join('')}
  </section>`;
}

/** Choosing cells for a pack from one part's units (stage 14.4). */
function packBlock() {
  const parts = (bt.parts || []).filter((pt) => pt.units > 0);
  if (!parts.length) return '';
  const f = bt.pack;
  const out = f.result;
  const fitCls = {fine: 'on', acceptable: 'busy'};
  const list = out ? (out.packs.length ? out.packs.map((pk, i) => `<li class="row wrap" style="gap:10px">
      <span class="st ${fitCls[pk.fit] || 'off'}"></span><b>${esc(t('bat.pack.n', {n: i + 1}))}</b>
      <span>${esc((pk.cells || pk.groups.map((g) => `(${g.join(' + ')})`)).join(pk.cells ? ', ' : ' — '))}</span>
      <span class="sm mut">${esc(t('bat.pack.line', {mah: number(pk.mah), spread: pk.spread_pct}))}${pk.ir_spread_mohm != null ? ` · ${esc(t('bat.pack.ir', {r: pk.ir_spread_mohm}))}` : ''}</span></li>`).join('')
      : `<li class="sm">${esc(t('bat.pack.none'))}</li>`) : '';
  return `<section class="card col" style="gap:10px"><h3 class="h3">${esc(t('bat.pack.title'))}</h3>
    <p class="sm mut">${esc(t('bat.pack.hint'))}</p>
    <form class="row wrap form" data-form="bat-pack" style="gap:12px;align-items:flex-end">
      <label class="fld"><span>${esc(t('bat.pack.part'))}</span><select class="inp" name="part">
        ${parts.map((pt) => `<option value="${pt.id}"${String(pt.id) === f.part ? ' selected' : ''}>${esc(pt.name)}</option>`).join('')}</select></label>
      <label class="fld"><span>${esc(t('bat.pack.series'))}</span><input class="inp num" name="series" type="number" min="1" max="24" value="${esc(f.series)}"></label>
      <label class="fld"><span>${esc(t('bat.pack.parallel'))}</span><input class="inp num" name="parallel" type="number" min="1" max="10" value="${esc(f.parallel)}"></label>
      <button class="btn" type="submit">${esc(t('bat.pack.go'))}</button></form>
    ${out ? `<ul class="col" style="gap:6px;padding:0;list-style:none">${list}</ul>
      ${out.left.length ? `<p class="sm mut">${esc(t('bat.pack.left', {labels: out.left.join(', ')}))}</p>` : ''}
      ${out.skipped.length ? `<p class="sm mut">${esc(t('bat.pack.skipped', {labels: out.skipped.map((x) => x.label).join(', ')}))}</p>` : ''}` : ''}
  </section>`;
}

function startForm() {
  const unitId = chosenUnit();
  if (unitId && bt.planFor !== String(unitId)) loadPlan(unitId);
  const p = bt.plan && bt.planFor === String(unitId) ? bt.plan : null;
  const pl = p?.plan;
  const blocked = (p?.precheck || []).some((c) => c.level === 'block');
  const warned = (p?.precheck || []).some((c) => c.level === 'warn');
  const typeLine = p && p.type
    ? `<div class="row wrap" style="gap:12px;align-items:center">${pic(p.type, 40)}
        <div class="col grow" style="gap:2px"><b>${esc(t(`bat.type.${p.type}`))}${p.cells > 1 ? ` · ${esc(t('bat.cells', {n: p.cells}))}` : ''}</b>
          <span class="sm mut">${esc(t(p.type_source === 'person' ? 'bat.type_person' : 'bat.type_guess'))}</span></div>
        <button type="button" class="btn quiet" data-act="bat-type">${esc(t('bat.type_change'))}</button></div>`
    : p && !p.error ? `<div class="col" style="gap:8px"><p>${esc(t('bat.type_unknown'))}</p>
        <div><button type="button" class="btn pri" data-act="bat-type">${esc(t('bat.type_pick'))}</button></div></div>` : '';
  const model = p && p.type ? `<div class="row wrap" style="gap:12px"><span class="grow sm">${p.model
    ? esc(t('bat.model_known', {name: p.model_name, mah: number(p.nominal_mah)}))
    : p.best_mah ? esc(t('bat.model_unknown_best', {mah: number(p.best_mah)})) : esc(t('bat.model_unknown'))}
      ${p.percent_new != null ? ` · <b>${esc(t('bat.percent_new', {n: p.percent_new}))}</b>` : ''}</span>
    <button type="button" class="btn quiet" data-act="bat-model">${esc(t('bat.model_change'))}</button></div>` : '';
  const planLine = pl ? `<p>${esc(t('bat.plan', {a: Number(pl.current_a).toLocaleString(language()), v: Number(pl.cutoff_v).toLocaleString(language(), {minimumFractionDigits: 2}), mah: number(pl.reference_mah)}))}</p>
    <details${bt.form.manual ? ' open' : ''}><summary class="sm mut" data-act="bat-manual">${esc(t('bat.manual'))}</summary>
      <div class="row wrap" style="gap:12px;margin-top:8px">
        <label class="fld"><span>${esc(t('bat.current_set'))}</span><input class="inp num" name="current" type="number" step="0.05" min="0.05" max="5" value="${esc(bt.form.current || pl.current_a)}"></label>
        <label class="fld"><span>${esc(t('bat.cutoff_set'))}</span><input class="inp num" name="cutoff" type="number" step="0.05" min="0.8" max="30" value="${esc(bt.form.cutoff || pl.cutoff_v)}"></label>
      </div></details>` : '';
  // The quick check's result stays visible: while it runs, right after it,
  // and later from the unit's last measurement (also after a reload).
  const fresh = bt.quick && bt.quick.unit === String(unitId) ? bt.quick : null;
  const last = p?.last_quick;
  const busy = bt.quickBusy === String(unitId);
  const quick = busy
    ? `<section class="card col" style="gap:6px;background:var(--surface)"><b><span class="st busy"></span> ${esc(t('bat.quick_running'))}</b></section>`
    : fresh ? `<section class="card col" style="gap:6px;background:var(--surface)">
      <b>${esc(t('bat.quick_done'))}</b>
      <p class="sm">${esc(t('bat.quick_values', {v: v(fresh.data.rest_mv), r: number(fresh.data.ir_mohm)}))}</p>
      ${verdictLine(fresh.verdict)}</section>`
      : last ? `<section class="card col" style="gap:6px"><span class="lbl">${esc(t('bat.quick_last', {at: new Date(last.at).toLocaleString(language(), {dateStyle: 'short', timeStyle: 'short'})}))}</span>
      <p class="sm">${esc(t('bat.quick_values', {v: v(Math.round((last.rest_v || 0) * 1000)), r: number(last.ir_mohm)}))}</p></section>` : '';
  return `<form class="col form" data-form="bat-start" style="gap:12px">
    <label class="fld"><span>${esc(t('bat.unit'))}</span><select class="inp" name="unit" required>${unitOptions()}</select></label>
    ${p?.error ? `<p class="sm vt">${esc(p.error)}</p>` : ''}
    ${typeLine}${model}
    ${p && p.type ? precheckBlock(p) : ''}
    ${planLine}
    ${p?.verdict && !fresh ? verdictLine(p.verdict) : ''}
    ${p && p.type ? sdBlock(p, blocked) : ''}
    ${p && p.type ? `<div class="row wrap keepsize">
      <button type="button" class="btn" data-act="bat-quick"${blocked || busy ? ' disabled' : ''}>${esc(t(busy ? 'bat.quick_running_short' : 'bat.quick'))}</button>
      <button class="btn pri" type="submit"${blocked || warned || busy ? ' disabled' : ''}>${icon('battery')}${esc(t('bat.full'))}</button>
      ${warned && !blocked ? `<button type="button" class="btn" data-act="bat-force">${esc(t('bat.force'))}</button>` : ''}
    </div>
    ${quick}
    <p class="sm mut">${esc(t('bat.quick_hint'))}</p>` : ''}</form>`;
}

/** A finished run that gave its result: the cut-off for a cell, switching off for a power bank. */
const runOk = (run) => run.outcome === 'cutoff' || (run.kind === 'powerbank' && run.outcome === 'source_off');

function runCard(run, live) {
  const running = run.state === 'running';
  const mah = live?.mah ?? run.result?.mah ?? 0;
  let eta = '';
  if (running && run.expected_mah && live?.ma) {
    const left = Math.max(0, run.expected_mah - mah) / live.ma;
    eta = t('bat.eta', {time: duration(Math.round(left * 3600))});
  } else if (running) eta = t('bat.eta_unknown');
  const head = running
    ? `<span class="st busy">${esc(t('bat.running', {label: run.unit_label}))}</span>`
    : `<span class="st ${runOk(run) ? 'on' : 'err'}">${esc(t('bat.finished', {label: run.unit_label}))}</span>`;
  const result = running ? '' : `<p class="h2" style="margin:0">${runOk(run) ? esc(`${number(run.result?.mah ?? 0)} mAh`) : esc(t(`unit.outcome.${run.outcome}`))}</p>
    <p class="sm">${esc(t(`unit.outcome.${run.outcome}`))}</p>
    <p class="sm ${run.sent ? 'mut' : 'vt'}">${esc(run.sent ? t('bat.sent') : t('bat.not_sent', {err: run.send_error || '…'}))}</p>`;
  return `<section class="card col" style="gap:12px">
    <div class="row wrap" style="gap:12px">${head}<span class="grow"></span>
      <a class="btn quiet" href="#/unit/${esc(run.unit_label)}">${esc(t('bat.unit_card'))}</a></div>
    ${result}
    <p class="sm mut">${esc(t('bat.params', {a: number(run.current_a), v: fixed(Number(run.cutoff_v), 2), start: v(run.start_mv)}))}</p>
    ${running ? `<p><b>${esc(`${number(mah)} mAh`)}</b> · ${esc(eta)}</p>` : ''}
    ${chart(bt.samples, Number(run.cutoff_v))}
    <div class="row wrap keepsize">
      ${running ? `<button class="btn danger" data-act="bat-stop">${esc(t('bat.stop'))}</button>` : ''}
      ${!running && run.sent ? `<button class="btn pri" data-act="bat-clear">${esc(t('bat.next'))}</button>` : ''}
    </div>
    ${running ? `<p class="sm mut">${esc(t('bat.close_ok'))}</p>` : ''}</section>`;
}

/* --- stage 14.6: chargers, power banks, cables -------------------------------- */

const MODES = ['battery', 'charger', 'powerbank', 'cable'];

function sourceUnits() {
  return (bt.units || []).filter((u) => !u.battery);
}

/** The name of the part whose number was typed — so a typo is seen before a unit is made. */
function partName(text) {
  const id = Number(String(text || '').replace('#', '').trim());
  if (!id) return '';
  const part = state.byId?.get(id);
  return part ? `#${id}: ${part.name}` : t('bat.src.part_unknown', {id});
}

function sourceUnitField(mode) {
  const units = sourceUnits();
  const chosen = bt.src[mode].unit || (units[0] ? String(units[0].id) : 'new');
  bt.src[mode].unit = chosen;
  return `<label class="fld"><span>${esc(t('bat.src.unit'))}</span><select class="inp" name="unit">
      ${units.map((u) => `<option value="${u.id}"${String(u.id) === chosen ? ' selected' : ''}>${esc(u.label)} · ${esc(u.part_name)}</option>`).join('')}
      <option value="new"${chosen === 'new' ? ' selected' : ''}>${esc(t('bat.src.new_unit'))}</option></select></label>
    ${chosen === 'new' ? `<label class="fld"><span>${esc(t('bat.src.part'))}</span><input class="inp" name="part" placeholder="#123" value="${esc(bt.src[mode].part || '')}"></label>
      <p class="sm" data-src-part-name>${esc(partName(bt.src[mode].part))}</p>
      <p class="sm mut">${esc(t('bat.src.part_hint'))}</p>` : ''}`;
}

function curveSvg(points, floorV) {
  if (!points?.length) return '';
  const W = 640; const H = 220; const P = 30;
  const maxI = Math.max(...points.map((p) => p[1]), 100);
  const vs = points.map((p) => p[2] / 1000);
  const lo = Math.min(floorV, ...vs) - 0.1; const hi = Math.max(...vs) + 0.1;
  const x = (i) => P + ((W - 2 * P) * i) / maxI;
  const y = (volt) => H - P - ((H - 2 * P) * (volt - lo)) / (hi - lo);
  return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:720px;background:var(--surface);border-radius:8px">
    <line x1="${P}" x2="${W - P}" y1="${y(floorV)}" y2="${y(floorV)}" stroke="var(--verm)" stroke-dasharray="6 6"/>
    <polyline points="${points.map((p) => `${x(p[1]).toFixed(1)},${y(p[2] / 1000).toFixed(1)}`).join(' ')}" fill="none" stroke="var(--teal)" stroke-width="2.5"/>
    <text x="${W - P}" y="${H - 8}" text-anchor="end" font-size="12" fill="currentColor">${esc(`${number(maxI)} mA`)}</text></svg>`;
}

/** The charger test's steps so far: the curve and the last step's values. */
function liveSweep(p) {
  if (!p?.points?.length) return '';
  const last = p.points.at(-1);
  const volts = (p.rest_mv || last[2]) / 1000;
  const nominal = [5, 9, 12, 15, 20].find((n) => Math.abs(volts - n) <= n * 0.1) || 5;
  return `<p class="sm">${esc(t('bat.src.live', {a: (last[1] / 1000).toLocaleString(language(), {minimumFractionDigits: 2}), v: v(last[2])}))}</p>
    ${curveSvg(p.points, nominal <= 5 ? 4.75 : nominal * 0.95)}`;
}

function resultCard(r) {
  if (!r) return '';
  const cls = {good: 'on', weak: 'busy', bad: 'err'}[r.state] || 'off';
  return `<section class="card col" style="gap:6px;background:var(--surface)"><p><span class="st ${cls}"></span> ${esc(r.text)}</p>
    ${r.points ? curveSvg(r.points, r.floor) : ''}</section>`;
}

async function loadSourceLast(mode, unitId) {
  const f = bt.src[mode];
  f.lastFor = unitId;
  f.last = null;
  if (!unitId || unitId === 'new') return;
  try {
    const u = await getJson(`/api/hub/units/${unitId}`);
    if (f.lastFor !== unitId) return;
    f.last = (u.history || []).filter((m) => m.kind === mode).at(-1) || null;
  } catch { /* no last result to show */ }
  if (onScreen()) redraw();
}

function sourceForm(mode) {
  const f = bt.src[mode];
  const busy = bt.srcBusy === mode;
  const chosenNow = f.unit || (sourceUnits()[0] ? String(sourceUnits()[0].id) : 'new');
  if (f.lastFor !== chosenNow) loadSourceLast(mode, chosenNow);
  let fields = '';
  let button = '';
  if (mode === 'charger') {
    fields = `<div class="row wrap" style="gap:12px">
        <label class="fld"><span>${esc(t('bat.src.voltage'))}</span><select class="inp" name="nominal">
          <option value="auto"${f.nominal === 'auto' ? ' selected' : ''}>${esc(t('bat.src.voltage_auto'))}</option>
          ${[5, 9, 12, 15, 20].map((n) => `<option value="${n}"${String(n) === f.nominal ? ' selected' : ''}>${n} V</option>`).join('')}</select></label>
        <label class="fld"><span>${esc(t('bat.src.max_a'))}</span><input class="inp num" name="max_a" type="number" step="0.5" min="0.5" max="5" value="${esc(f.max_a)}" placeholder="${esc(t('bat.src.max_auto'))}"></label>
        <label class="fld"><span>${esc(t('bat.src.label_a'))}</span><input class="inp num" name="label_a" type="number" step="0.1" min="0" max="5" value="${esc(f.label_a)}"></label>
        <label class="fld"><span>${esc(t('bat.src.label_w'))}</span><input class="inp num" name="label_w" type="number" step="1" min="0" max="500" value="${esc(f.label_w)}"></label></div>
      <p class="sm mut">${esc(t(['auto', '5'].includes(f.nominal) ? 'bat.src.charger_hint' : 'bat.src.pd_hint'))}</p>`;
    button = t(busy ? 'bat.src.charger_busy' : 'bat.src.charger_go');
  } else if (mode === 'powerbank') {
    fields = `<div class="row wrap" style="gap:12px">
        <label class="fld"><span>${esc(t('bat.src.label_mah'))}</span><input class="inp num" name="label_mah" type="number" step="100" min="0" value="${esc(f.label_mah)}"></label>
        <label class="fld"><span>${esc(t('bat.current_set'))}</span><input class="inp num" name="current" type="number" step="0.1" min="0.2" max="3" value="${esc(f.current)}"></label></div>
      <p class="sm mut">${esc(t('bat.src.powerbank_hint'))}</p>`;
    button = t('bat.src.powerbank_go');
  } else {
    fields = `<p class="sm">${esc(t('bat.src.cable_steps'))}</p>
      <div class="row wrap" style="gap:12px"><button type="button" class="btn" data-act="bat-cable-ref"${busy ? ' disabled' : ''}>${esc(t('bat.src.cable_ref'))}</button>
        <span class="sm ${bt.cableRef != null ? '' : 'mut'}">${esc(bt.cableRef != null ? t('bat.src.cable_ref_done', {r: number(bt.cableRef)}) : t('bat.src.cable_ref_none'))}</span></div>`;
    button = t(busy ? 'bat.src.charger_busy' : 'bat.src.cable_go');
  }
  return `<section class="card col" style="gap:10px"><h3 class="h3">${esc(t(`bat.mode.${mode}`))}</h3>
    <form class="col form keepsize" data-form="bat-src" data-mode="${mode}" style="gap:12px">
      ${sourceUnitField(mode)}${fields}
      <div><button class="btn pri" type="submit"${busy ? ' disabled' : ''}>${esc(button)}</button></div>
      ${busy ? `<p class="sm"><span class="st busy"></span> ${esc(t('bat.src.running'))}${f.plan?.max_a ? ` ${esc(t('bat.src.plan', {a: f.plan.max_a, s: f.plan.step_a, v: f.plan.nominal_v}))}` : ''}</p>${liveSweep(f.live)}` : ''}
      ${resultCard(f.result)}
      ${!f.result && !busy && f.last ? `<div class="col" style="gap:6px"><span class="lbl">${esc(t('bat.src.last'))}</span>${measurementBlock(f.last, {canDelete: false})}</div>` : ''}
    </form></section>`;
}

async function sourceUnit(mode) {
  const f = bt.src[mode];
  if (f.unit !== 'new') return (bt.units || []).find((u) => String(u.id) === f.unit);
  const id = Number(String(f.part || '').replace('#', '').trim());
  if (!id) { toast(t('bat.src.part_missing'), true); return null; }
  if (state.byId && !state.byId.get(id)) { toast(t('bat.src.part_unknown', {id}), true); return null; }
  const out = await guarded(() => send('POST', `/api/hub/parts/${id}/units`, {count: 1}));
  if (!out) return null;
  toast(t('unit.added', {labels: out.added[0].label}));
  bt.units = null;
  bt.loadedAt = 0;
  f.unit = String(out.added[0].id);
  return out.added[0];
}

async function runSource(mode) {
  // One test per source at a time, from the first tap (the unit may still be created).
  await runWrite(() => runSourceNow(mode), {lock: `bat:src:${mode}`});
}

async function runSourceNow(mode) {
  const f = bt.src[mode];
  const unit = await sourceUnit(mode);
  if (!unit) return;
  bt.srcBusy = mode;
  f.result = null;
  hooks.render();
  try {
    if (mode === 'charger') {
      // The test runs in the hub's background (a request through the proxy
      // would time out); here: its steps every second, then its result.
      f.live = null;
      const start = await send('POST', `/api/hub/battery/units/${unit.id}/charger`,
        {nominal_v: f.nominal === 'auto' ? 'auto' : Number(f.nominal), max_a: f.max_a ? Number(f.max_a) : null,
          label_a: f.label_a ? Number(f.label_a) : null, label_w: f.label_w ? Number(f.label_w) : null});
      f.plan = start;
      let job = start;
      while (job.state === 'running') {
        await new Promise((resolve) => setTimeout(resolve, 1000));
        const p = await getJson(`${API}/sweep/progress`).catch(() => null);
        if (p) { f.live = p; if (onScreen()) redraw(); }
        job = await getJson(`/api/hub/battery/units/${unit.id}/charger`).catch(() => job);
      }
      f.live = null;
      if (job.state === 'failed') throw new Error(job.error || 'test przerwany');
      const nominal = Number(job.nominal_v);
      f.result = {...job.result, points: job.points, floor: nominal <= 5 ? 4.75 : nominal * 0.95};
    } else if (mode === 'powerbank') {
      const out = await send('POST', `/api/hub/battery/units/${unit.id}/powerbank`,
        {label_mah: f.label_mah ? Number(f.label_mah) : null, current_a: Number(f.current)});
      bt.samples = [];
      bt.status = {...(bt.status || {}), run: out.run};
      toast(t('bat.started', {label: unit.label}));
    } else {
      const out = await send('POST', '/api/hub/battery/cable', {phase: 'cable', unit_id: unit.id});
      f.result = out.result;
    }
  } catch (error) {
    toast(error.message, true);
  }
  bt.srcBusy = null;
  f.lastFor = null;
  hooks.render();
  await loadBattery();
}

export function batteryScreen() {
  if (!bt.status && !bt.error) {
    loadBattery();
    return `${loading()}`;
  }
  const s = bt.status || {};
  const run = s.run;
  const dl = `<section class="card col" style="gap:12px">
    <div class="row wrap" style="gap:12px"><h3 class="h3 grow">${esc(t('bat.device'))}</h3>
      <span class="st ${s.detected ? 'on' : 'off'}">${esc(s.detected ? t('bat.found') : t('bat.not_found'))}</span></div>
    ${bt.error ? `<p class="sm vt">${esc(bt.error)}</p>` : ''}
    ${s.error ? `<p class="sm vt">${esc(s.error)}</p><div class="keepsize"><button class="btn" data-act="bat-detect">${esc(t('bat.detect'))}</button></div>` : ''}
    ${liveGrid(s.live)}
    ${s.port ? `<p class="sm mut">${esc(s.port)}</p>` : ''}</section>`;
  const mode = MODES.includes(bt.mode) ? bt.mode : 'battery';
  const tabs = `<div class="seg" role="tablist">${MODES.map((m) => `<button role="tab" data-act="bat-mode" data-v="${m}" class="${mode === m ? 'on' : ''}">${esc(t(`bat.mode.${m}`))}</button>`).join('')}</div>`;
  const form = mode === 'battery'
    ? `<section class="card col" style="gap:10px"><h3 class="h3">${esc(t('bat.new_test'))}</h3>
        ${(bt.units || []).length || bt.parts.length ? startForm() : `<p class="mut">${esc(t('bat.no_units'))}</p>`}</section>`
    : sourceForm(mode);
  const body = run ? runCard(run, s.live) : s.detected ? `${tabs}${form}` : '';
  return `<div class="col keepfields" style="gap:16px;max-width:900px">
    <h1 class="h1">${esc(t('module.battery'))}</h1>${run || mode !== 'battery' ? '' : dueBlock()}${body}${run || mode !== 'battery' ? '' : packBlock()}${dl}</div>`;
}

export const sheets = {
  'bat-type': () => {
    const p = bt.plan || {};
    const types = bt.profiles?.types || [];
    return `<h2 class="h2">${esc(t('bat.type_pick'))}</h2><p class="sm mut">${esc(t('bat.type_hint'))}</p>
      <form class="col form" data-form="bat-type">
        <div class="typepick" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px">
          ${types.map((ty) => `<label class="card col" style="gap:6px;align-items:center;cursor:pointer;text-align:center">
            ${pic(ty.key)}<b>${esc(t(`bat.type.${ty.key}`))}</b><span class="sm mut">${esc(t(`bat.type_hint.${ty.key}`))}</span>
            <input type="radio" name="type" value="${ty.key}"${p.type === ty.key ? ' checked' : ''}></label>`).join('')}
        </div>
        <label class="fld"><span>${esc(t('bat.cells_label'))}</span><input class="inp num" name="cells" type="number" min="1" max="24" value="${esc(p.cells || '')}" placeholder="1"></label>
        <p class="sm mut">${esc(t('bat.cells_hint'))}</p>
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
  },
  'bat-model': () => {
    const p = bt.plan || {};
    const cells = (bt.profiles?.cells || []).filter((c) => !p.type || c.type === p.type);
    return `<h2 class="h2">${esc(t('bat.model_change'))}</h2><p class="sm mut">${esc(t('bat.model_hint'))}</p>
      <form class="col form" data-form="bat-model">
        <label class="fld"><span>${esc(t('bat.model_label', {label: p.unit?.label || ''}))}</span><select class="inp" name="model">
          <option value="">${esc(t('bat.model_none'))}</option>
          ${cells.map((c) => `<option value="${c.key}"${p.model === c.key ? ' selected' : ''}>${esc(c.name)} — ${esc(number(c.mah))} mAh</option>`).join('')}
        </select></label>
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
  },
  'bat-stop': () => `<h2 class="h2">${esc(t('bat.stop'))}</h2><p>${esc(t('bat.stop_sure'))}</p>
    <div class="row wrap end"><button class="btn danger" data-act="bat-stop-yes">${esc(t('bat.stop'))}</button><span class="grow"></span>
      <button class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button></div>`,
};

async function selfDischarge(phase) {
  await runWrite(() => selfDischargeNow(phase), {lock: 'bat:sd'});
}

async function selfDischargeNow(phase) {
  const unit = await ensureUnit();
  if (!unit) return;
  try {
    const out = await send('POST', `/api/hub/battery/units/${unit.id}/self-discharge`, {phase});
    toast(phase === 'start' ? t('bat.sd.started') : t('bat.sd.checked', {d: out.values.drop_mv_day}));
  } catch (error) {
    const detail = error.body?.detail;
    toast(detail?.error || error.message, true);
  }
  bt.planFor = null;
  bt.loadedAt = 0;
  await loadPlan(String(unit.id));
  await loadBattery();
}

async function ensureUnit() {
  const unitId = chosenUnit();
  if (!String(unitId).startsWith('new:')) return (bt.units || []).find((u) => String(u.id) === unitId);
  const out = await guarded(() => send('POST', `/api/hub/parts/${Number(unitId.slice(4))}/units`, {count: 1}));
  if (!out) return null;
  bt.units = null;
  bt.loadedAt = 0;
  bt.form.unit = String(out.added[0].id);
  return out.added[0];
}

async function startFull(force) {
  await runWrite(() => startFullNow(force), {lock: 'bat:start'});
}

async function startFullNow(force) {
  const unit = await ensureUnit();
  if (!unit) return;
  const pl = bt.plan?.plan || {};
  const body = {force};
  // Values typed in the "change by hand" fold override the profile.
  if (bt.form.manual && bt.form.current && Number(bt.form.current) !== pl.current_a) body.current_a = Number(bt.form.current);
  if (bt.form.manual && bt.form.cutoff && Number(bt.form.cutoff) !== pl.cutoff_v) body.cutoff_v = Number(bt.form.cutoff);
  bt.seq += 1; // an older reading must not overwrite the started test
  try {
    const out = await send('POST', `/api/hub/battery/units/${unit.id}/start`, body);
    toast(t('bat.started', {label: unit.label}));
    bt.samples = [];
    bt.quick = null;
    bt.status = {...(bt.status || {}), run: out.run};
    hooks.render();
    await loadBattery();
  } catch (error) {
    const checks = error.body?.detail?.precheck;
    if (checks && bt.plan) { bt.plan = {...bt.plan, precheck: checks}; toast(t('bat.refused'), true); }
    else toast(error.message, true);
    hooks.render();
  }
}

export const forms = {
  'bat-src': async (data, sheet, event) => { await runSource(event.target.closest('form').dataset.mode); },
  'bat-start': async () => { await startFull(false); },
  'bat-pack': async (data) => {
    bt.pack.part = String(data.get('part') || '');
    bt.pack.series = String(data.get('series') || '3');
    bt.pack.parallel = String(data.get('parallel') || '1');
    const q = `series=${Number(bt.pack.series)}&parallel=${Number(bt.pack.parallel)}`;
    const out = await guarded(() => getJson(`/api/hub/battery/parts/${bt.pack.part}/packs?${q}`));
    if (out) bt.pack.result = out;
  },
  'bat-type': async (data) => {
    const partId = bt.plan?.part?.id;
    if (!partId) return;
    const type = String(data.get('type') || '');
    const cells = Number(data.get('cells') || 0) || null;
    const out = await guarded(() => send('PUT', `/api/hub/battery/parts/${partId}/type`, {type: type || null, cells}), t('card.saved'));
    if (!out) return;
    state.sheet = null;
    bt.planFor = null;
    await loadPlan(chosenUnit());
  },
  'bat-model': async (data) => {
    const unitId = bt.plan?.unit?.id;
    if (!unitId) return;
    const out = await guarded(() => send('PATCH', `/api/hub/units/${unitId}`, {model: String(data.get('model') || '')}), t('card.saved'));
    if (!out) return;
    state.sheet = null;
    bt.planFor = null;
    bt.loadedAt = 0;
    await loadPlan(chosenUnit());
  },
};

export const actions = {
  'bat-force': async () => { await startFull(true); },
  'bat-mode': (val) => { bt.mode = val; localStorage.setItem('hub-battery-mode', val); },
  'bat-cable-ref': () => runWrite(async () => {
    bt.srcBusy = 'cable';
    hooks.render();
    try {
      const out = await send('POST', '/api/hub/battery/cable', {phase: 'reference'});
      bt.cableRef = out.reference_mohm;
    } catch (error) {
      toast(error.message, true);
    }
    bt.srcBusy = null;
  }, {lock: 'bat:cable-ref'}),
  'bat-pick': (val) => { bt.form.unit = String(val); bt.quick = null; bt.plan = null; loadPlan(val); },
  'bat-sd-start': async () => { await selfDischarge('start'); },
  'bat-sd-check': async () => { await selfDischarge('check'); },
  'bat-quick': () => runWrite(async () => {
    const unit = await ensureUnit();
    if (!unit) return;
    bt.quickBusy = String(unit.id);
    bt.quick = null;
    hooks.render();
    let out = null;
    try {
      out = await send('POST', `/api/hub/battery/units/${unit.id}/quick`);
    } catch (error) {
      toast(error.message, true);
    }
    bt.quickBusy = null;
    if (!out) { hooks.render(); return; }
    bt.quick = {unit: String(unit.id), data: out.quick, verdict: out.verdict};
    toast(t('bat.quick_toast', {label: unit.label, r: number(out.quick.ir_mohm), v: v(out.quick.rest_mv)}));
    bt.planFor = null;
    bt.loadedAt = 0;
    await loadPlan(String(unit.id));
  }, {lock: 'bat:quick'}),
  'bat-type': async () => { await loadProfiles(); state.sheet = {kind: 'bat-type'}; },
  'bat-model': async () => { await loadProfiles(); state.sheet = {kind: 'bat-model'}; },
  'bat-manual': () => { bt.form.manual = !bt.form.manual; },
  'bat-stop': () => { state.sheet = {kind: 'bat-stop'}; },
  'bat-stop-yes': async () => {
    state.sheet = null;
    bt.seq += 1;
    const out = await guarded(() => send('POST', `${API}/stop`, {}), t('bat.stopped'));
    if (out) { bt.status = {...(bt.status || {}), run: out.run}; await loadBattery(); }
  },
  'bat-clear': async () => {
    const out = await guarded(() => send('POST', `${API}/clear`, {}));
    if (out) { bt.samples = []; bt.units = null; await loadBattery(); }
  },
  'bat-detect': async () => {
    await guarded(() => send('POST', `${API}/detect`, {}));
    await loadBattery();
  },
};

/** Remember the start form's fields as they are typed (the screen redraws every 5 s). */
export function onBatteryInput(event) {
  const el = event.target;
  if (event.type === 'change' && el.tagName === 'SELECT') listOpen = false;
  const src = el.closest?.('form[data-form="bat-src"]');
  if (src) {
    const f = bt.src[src.dataset.mode];
    const key = {nominal: 'nominal', max_a: 'max_a', label_a: 'label_a', label_w: 'label_w', label_mah: 'label_mah', current: 'current', unit: 'unit', part: 'part'}[el.name];
    if (key) f[key] = el.value;
    // Another unit: the previous unit's result goes, this unit's last one comes.
    if (el.name === 'unit' && event.type === 'change') { f.result = null; f.lastFor = null; }
    if (el.name === 'part') {
      const line = src.querySelector('[data-src-part-name]');
      if (line) line.textContent = partName(el.value);
    }
    if (event.type === 'change' && (el.name === 'unit' || el.name === 'nominal')) hooks.render();
    return true;
  }
  if (el.closest?.('form[data-form="bat-pack"]')) {
    if (el.name in bt.pack) bt.pack[el.name] = el.value;
    return true;
  }
  if (!el.closest?.('form[data-form="bat-start"]')) return false;
  if (el.name in bt.form) bt.form[el.name] = el.value;
  if (el.name === 'unit' && event.type === 'change') {
    bt.quick = null;
    bt.plan = null;
    // "New unit of …": the unit is made now, so its type and plan show at once.
    if (el.value.startsWith('new:')) ensureUnit().then((u) => { if (u) { toast(t('unit.added', {labels: u.label})); loadBattery(); } });
    else loadPlan(el.value);
  }
  return true;
}
