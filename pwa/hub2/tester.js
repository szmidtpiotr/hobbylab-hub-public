/* IC tester, drawn by the hub: the full ic-tester program as a hub screen.
 *
 * The tester module (ic-tester, run by the bench program on the PC with the
 * Arduino Mega) only answers API calls; everything the person sees is drawn
 * here, in the hub's look. It covers what the ic-tester window does:
 *
 *  - Identify: the chip size is found by itself ("Auto", the default) or
 *    chosen; a marking narrows the candidates;
 *  - Test: a chosen chip from the library, step by step;
 *  - Part: a 2/3-lead part on probes 1–3 (resistor, capacitor, diode, NPN/PNP);
 *    when an IC sits in the socket instead, it is identified right away;
 *  - History, and Settings (live view, probe 1 RC, socket probe, firmware);
 *  - live view: every run — from here, the ic-tester window, an AI agent —
 *    is replayed as it happens (the module's event feed).
 *
 * The tester's own texts (step names, parameter explanations) come from the
 * module's catalogue in the person's language (`api/i18n/<lang>`), so the hub
 * shows exactly what the ic-tester window shows.
 */

import {esc, fold, getJson, hooks, icon, runWrite, send, state, toast, undoToast, loading} from './core.js';
import {openChooser} from './choose.js';
import {fixed, language, t} from './i18n.js';
import {play as playOnce} from './fx.js';

const API = '/api/hub/modules/tester/call/api/';
const PINS = [8, 14, 16, 20, 24, 28, 40];
const CLIENT = `hub:${Math.random().toString(36).slice(2, 8)}`;
const store = (key, fallback) => { try { return localStorage.getItem(key) ?? fallback; } catch { return fallback; } };
const keep = (key, value) => { try { localStorage.setItem(key, String(value)); } catch { /* private mode */ } };

const ts = {
  L: {}, // the module's texts
  lang: '',
  status: null,
  chips: [],
  chip: null, // chip shown in the socket / chosen for Test
  q: '',
  pins: Number(store('tst-pins', 0)), // 0 = find the size by itself
  pins2: 8, // socket probe (settings)
  marking: '',
  device: store('tst-device', 'mega'),
  tab: store('tst-tab', 'identify'),
  setupOpen: true, // settings shown; folded once a run starts
  result: null, // identify / test result
  comp: null, // part result
  compRecent: [],
  history: [],
  settings: null, // null = not readable (only from the tester's PC)
  probe: null,
  fw: null,
  busy: '', // identify | test | component | probe | flash
  live: null, // a run in progress, as the event feed tells it
  shown: 0, // id of the result on screen (a run's answer arrives twice)
  error: '',
  info: new Set(), // parameter explanations opened
  saved: new Map(), // result id -> {id, name} of the part it was saved with (P8.7)
  events: null,
};

/* --- talking to the module ---------------------------------------------- */

async function call(path, method = 'GET', body) {
  const url = `${API}${path}${path.includes('?') ? '&' : '?'}lang=${ts.lang || language()}`;
  const options = {method, headers: {'X-IC-Source': CLIENT}, cache: 'no-cache'};
  if (body !== undefined) {
    options.body = JSON.stringify(body);
    options.headers['Content-Type'] = 'application/json';
  }
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(typeof data.detail === 'string' ? data.detail : `${response.status} ${response.statusText}`);
    error.status = response.status;
    throw error;
  }
  return data;
}

/** A module text; `{name}` placeholders filled from `kw`. */
function tt(key, kw = {}) {
  return (ts.L[key] || key).replace(/\{(\w+)\}/g, (m, n) => (n in kw ? kw[n] : m));
}

export async function loadTester() {
  try {
    const lang = language();
    if (ts.lang !== lang) {
      ts.L = await getJson(`${API}i18n/${lang}`).catch(() => getJson(`${API}i18n/en`));
      ts.lang = lang;
      ts.chips = [];
    }
    ts.status = await call('status');
    if (!ts.chips.length) ts.chips = await call('chips');
    if (ts.chip) ts.chip = ts.chips.find((c) => c.name === ts.chip.name) || null;
    followDevices();
    ts.error = '';
  } catch (error) {
    ts.error = error.message;
  }
  openEvents();
  if (ts.tab === 'component') loadRecent();
  if (ts.tab === 'history') loadHistory();
  if (ts.tab === 'settings') loadSettings();
  hooks.render();
}

async function refreshStatus() {
  try { ts.status = await call('status'); followDevices(); } catch { /* shown on the next load */ }
  paint();
}

async function loadHistory() {
  try { ts.history = await call('history?limit=200'); } catch (error) { ts.error = error.message; }
  paint();
}

async function loadRecent() {
  try {
    const rows = (await call('history?limit=60')).filter((x) => x.kind === 'component').slice(0, 12);
    ts.compRecent = await Promise.all(rows.map((x) => call(`history/${x.id}`).then((r) => ({...r, id: x.id, ts: x.ts}))));
  } catch { /* the list is a convenience */ }
  paint();
}

async function loadSettings() {
  try { ts.settings = await call('settings'); } catch { ts.settings = null; }
  paint();
}

/* --- live view: the module's event feed --------------------------------- */

const liveOn = () => store('tst-live', '1') !== '0';
const PACE = {start: 450, candidate: 350, step: 140, candidate_done: 120, probe: 250, size: 250};
let queue = [];
let playing = false;

function onTesterScreen() {
  return /^#\/module\/tester/.test(location.hash);
}

function openEvents() {
  if (ts.events || !window.EventSource) return;
  const source = new EventSource(`${API}events`);
  source.onmessage = (message) => {
    if (!onTesterScreen()) { closeEvents(); return; }
    try { queue.push(JSON.parse(message.data)); } catch { return; }
    play();
  };
  ts.events = source;
}

function closeEvents() {
  if (ts.events) ts.events.close();
  ts.events = null;
}

async function play() {
  if (playing) return;
  playing = true;
  while (queue.length) {
    const ev = queue.shift();
    try { await handle(ev); } catch (error) { console.error(error); }
    const pause = PACE[ev.type];
    if (liveOn() && pause) await new Promise((r) => setTimeout(r, queue.length > 40 || ts.cancelling ? 0 : pause));
  }
  playing = false;
}

function who(src) {
  if (src === CLIENT) return tt('ui.live.by.me');
  if (src && (src.startsWith('ui:') || src.startsWith('hub:'))) return tt('ui.live.by.other');
  return tt(`ui.live.by.${src || 'api'}`);
}

async function handle(ev) {
  const watching = liveOn();
  if (ev.type === 'start') {
    // A part run that finds an IC identifies it inside: remember the outer run.
    const parent = ts.live?.kind === 'component' && ev.kind !== 'component' ? ts.live : null;
    if (!parent) ts.cancelling = false;
    ts.live = {parent, run: ev.run, kind: ev.kind, src: ev.source, who: who(ev.source), chip: ev.chip, pins: ev.pins, trace: [], steps: 0, total: 0, cands: [], cand: null};
    if (!watching) return;
    ts.info.clear();
    if (ev.kind === 'component') {
      ts.tab = 'component';
      ts.comp = null;
    } else if (ev.kind === 'test') {
      ts.tab = 'test';
      ts.setupOpen = false;
      ts.chip = ts.chips.find((c) => c.name === ev.chip) || ts.chip;
      ts.result = null;
    } else {
      // An IC found in the part socket is identified inside the part run:
      // stay on the part tab then.
      if (!parent) {
        ts.tab = 'identify';
        ts.setupOpen = false;
        ts.marking = ev.marking || ts.marking;
        ts.chip = null;
        ts.result = null;
      }
    }
    paint();
    return;
  }
  const live = ts.live;
  if (!live || ev.run !== live.run) return;
  if (ev.type === 'error') {
    ts.live = live.parent;
    ts.busy = '';
    ts.error = ev.error || '';
    refreshStatus();
    return;
  }
  if (ev.type === 'done') {
    ts.live = live.parent;
    if (live.parent) { paint(); return; } // the part run shows the IC it found
    if (ev.id !== ts.shown) {
      const r = await call(`history/${ev.id}`);
      show({...r, id: ev.id});
    }
    if (ts.busy && live.src === CLIENT) ts.busy = '';
    refreshStatus();
    if (ts.tab === 'component') loadRecent();
    return;
  }
  if (!watching) return;
  if (ev.type === 'size') { live.pins = ev.pins; live.cands = []; }
  if (ev.type === 'candidate') {
    live.cand = {chip: ev.chip, i: ev.index, n: ev.total};
    // keep the last diagram on screen until the new candidate's first step
    if (live.trace.length) live.last = {chip: live.chip, trace: live.trace};
    live.trace = [];
    live.chip = ev.chip;
    for (const c of live.cands) if (c.state === 'now') c.state = 'no';
    live.cands.push({name: ev.chip, state: 'now'});
    if (!live.parent) ts.chip = ts.chips.find((c) => c.name === ev.chip) || null;
  }
  if (ev.type === 'candidate_done') {
    const c = live.cands.find((x) => x.name === ev.chip);
    if (c) c.state = ev.ok ? 'ok' : 'no';
  }
  if (ev.type === 'step') {
    live.trace.push(ev.trace);
    live.steps = ev.trace.step;
    live.total = ev.total;
    live.chip = ev.chip || live.chip;
  }
  paintLive();
}

/** The verdict card of a result that has just ARRIVED enters once (and a failed
 * one nudges once). `announced` is the id of the last result that was shown on
 * screen; the first paint that draws the card of a newer one plays it (the
 * run's own paint still shows the "running" card), so a tab switch or any other
 * repaint of the same result never plays it again. A result opened from the
 * history is marked as announced first. Called at the end of paint(); the event
 * stream's own functions (handle, show, ...) are not touched. */
let announced = 0;
function announceVerdict() {
  const id = ts.result?.id;
  if (!id || id === announced) return;
  const card = document.querySelector('#tst-right [data-verdict]');
  if (!card || card.dataset.verdict !== String(id)) return; // not on screen yet
  announced = id;
  playOnce(card, 'fx-verdict');
  const bad = card.querySelector('.tres.bad');
  if (bad) playOnce(bad, 'fx-nudge');
}

/** Put a finished run on screen (from its own answer or from the event feed). */
function show(r) {
  ts.shown = r.id || ts.shown;
  ts.info.clear();
  if (r.kind === 'component') {
    ts.comp = r;
  } else {
    ts.result = r;
    const name = r.kind === 'test' ? r.chip : r.ok ? (r.matches || [])[0]?.name : '';
    ts.chip = ts.chips.find((c) => c.name === name) || (r.kind === 'identify' ? null : ts.chip);
  }
  paint();
}

/* --- drawing: socket, chip symbol, timing diagram ------------------------ */

const fill = (v) => `style="fill:var(${v})"`;
const VCC = 'var(--verm)';
const GND = 'var(--sig-in)';

function zif(n, p) { return p <= n / 2 ? p : 40 - n + p; }

/** The ZIF-40 socket with the chip pushed to the left edge, as on the bench. */
function socketSvg(chip, n) {
  n = chip ? chip.pins : n;
  const x0 = 60;
  const dx = 32;
  const yb = 190;
  const yt = 60;
  const names = chip?.pin_names || {};
  let s = `<rect x="${x0 - 30}" y="${yt - 30}" width="${dx * 19 + 60}" height="${yb - yt + 60}" rx="10" style="fill:var(--surface);stroke:var(--line)"/>`;
  s += `<text x="${x0 - 30}" y="${yb + 52}" font-size="13" ${fill('--muted')}>${esc(tt('ui.socket_note'))}</text>`;
  const used = new Set();
  const role = {};
  if (n) for (let p = 1; p <= n; p += 1) used.add(zif(n, p));
  if (chip) { role[zif(n, chip.vcc)] = 'VCC'; role[zif(n, chip.gnd)] = 'GND'; }
  const pos = (z) => { const b = z <= 20; const i = b ? z - 1 : 40 - z; return [x0 + i * dx, b ? yb : yt, b]; };
  for (let z = 1; z <= 40; z += 1) {
    const [x, y, b] = pos(z);
    const r = role[z];
    const col = r === 'VCC' ? `fill="${VCC}"` : r === 'GND' ? `fill="${GND}"` : used.has(z) ? fill('--ink') : fill('--line');
    s += `<rect x="${x - 9}" y="${y - 9}" width="18" height="18" rx="3" ${col}/>`;
    s += `<text x="${x}" y="${b ? y + 26 : y - 16}" font-size="10" text-anchor="middle" ${fill('--muted')}>${z}</text>`;
  }
  if (n) {
    const xr = x0 + (n / 2 - 1) * dx;
    s += `<rect x="${x0 - 18}" y="${yt + 16}" width="${xr - x0 + 36}" height="${yb - yt - 32}" rx="6" style="fill:var(--raised);stroke:var(--line)"/>`;
    s += `<path d="M ${x0 - 18} ${(yt + yb) / 2 - 12} a 12 12 0 0 1 0 24" ${fill('--surface')}/>`;
    s += `<circle cx="${x0}" cy="${yb - 40}" r="4" ${fill('--muted')}/>`;
    s += `<text x="${(x0 + xr) / 2}" y="${(yt + yb) / 2 + 6}" font-size="18" text-anchor="middle" ${fill('--ink')}>${chip ? esc(chip.name) : `DIP-${n}`}</text>`;
    for (let p = 1; p <= n; p += 1) {
      const nm = names[p];
      if (!nm) continue;
      const [x, y, b] = pos(zif(n, p));
      const r = role[zif(n, p)];
      const col = r === 'VCC' ? `fill="${VCC}"` : r === 'GND' ? `fill="${GND}"` : fill('--muted');
      s += `<text x="${x}" y="${b ? y - 16 : y + 25}" font-size="${nm.length > 4 ? 8 : 10}" text-anchor="middle" font-weight="${r ? 'bold' : 'normal'}" ${col}>${esc(nm)}</text>`;
    }
  }
  return `<svg class="tsock" viewBox="0 0 760 250" font-family="Inter,sans-serif">${s}</svg>`;
}

// Colours follow the theme (tokens in hub.css): ink on the raised surface.
const INK = 'var(--ink)';
const PIN_COL = {in: 'var(--sig-in)', out: 'var(--sig-out)', vcc: 'var(--verm-t)', gnd: 'var(--muted)', nc: 'var(--line-strong)'};

function pinBubble(x, y, p, role) {
  return `<circle cx="${x}" cy="${y}" r="11" fill="var(--raised)" stroke="${PIN_COL[role] || INK}" stroke-width="2"/>`
    + `<text x="${x}" y="${y + 4}" font-size="11" font-weight="bold" text-anchor="middle" fill="${INK}">${p}</text>`;
}

function gateBody(f, x, y, h) {
  const top = y - h / 2;
  const bot = y + h / 2;
  const st = `fill="var(--raised)" stroke="${INK}" stroke-width="2"`;
  const neg = ['nand', 'nor', 'not', 'xnor'].includes(f);
  const base = f.replace(/^n(?=and|or)/, '').replace('xnor', 'xor');
  let d;
  let outX = x + 56;
  if (base === 'and') {
    d = `<path d="M${x} ${top} H${x + 28} A ${h / 2} ${h / 2} 0 0 1 ${x + 28} ${bot} H${x} Z" ${st}/>`;
    outX = x + 28 + h / 2;
  } else if (base === 'or' || base === 'xor') {
    d = `<path d="M${x} ${top} Q ${x + 40} ${top} ${x + 56} ${y} Q ${x + 40} ${bot} ${x} ${bot} Q ${x + 14} ${y} ${x} ${top} Z" ${st}/>`;
    if (base === 'xor') d += `<path d="M${x - 7} ${top} Q ${x + 7} ${y} ${x - 7} ${bot}" fill="none" stroke="${INK}" stroke-width="2"/>`;
  } else {
    d = `<path d="M${x} ${top} L${x + 48} ${y} L${x} ${bot} Z" ${st}/>`;
    outX = x + 48;
  }
  if (neg) { d += `<circle cx="${outX + 5}" cy="${y}" r="5" ${st}/>`; outX += 10; }
  return [d, outX];
}

/** The chip's symbol: gates, op-amps, or a block with inputs left and outputs right. */
function symbolSvg(c) {
  const roles = c.pin_roles || {};
  const W = 380;
  let s = '';
  let h = 0;
  if (c.func && c.gates) {
    const g = c.gates;
    const rowH = Math.max(56, 22 * Math.max(...g.map((x) => x.length - 1)) + 14);
    const cols = g.length > 3 ? 2 : 1;
    const colW = W / cols;
    g.forEach((gate, i) => {
      const cx = (i % cols) * colW;
      const cy = 34 + Math.floor(i / cols) * (rowH + 10) + rowH / 2;
      const ins = gate.slice(0, -1);
      const out = gate[gate.length - 1];
      const bh = Math.max(40, ins.length * 16);
      const bx = cx + 60;
      const [body, outX] = gateBody(c.func, bx, cy, bh);
      s += body;
      ins.forEach((p, j) => {
        const y = cy - bh / 2 + (j + 0.5) * bh / ins.length;
        s += `<line x1="${cx + 26}" y1="${y}" x2="${bx + (c.func.includes('or') ? 8 : 0)}" y2="${y}" stroke="${INK}" stroke-width="2"/>${pinBubble(cx + 16, y, p, 'in')}`;
      });
      s += `<line x1="${outX}" y1="${cy}" x2="${outX + 22}" y2="${cy}" stroke="${INK}" stroke-width="2"/>${pinBubble(outX + 33, cy, out, 'out')}`;
      if (c.oc) s += `<text x="${bx + 14}" y="${cy + 4}" font-size="9" fill="${INK}">OC</text>`;
      h = Math.max(h, cy + rowH / 2);
    });
  } else if ((c.symbol === 'opamp' || c.symbol === 'comparator') && c.units) {
    c.units.forEach((u, i) => {
      const [pp, pn, po] = u;
      const cx = (i % 2) * (W / 2);
      const cy = 40 + Math.floor(i / 2) * 92 + 30;
      const x = cx + 46;
      s += `<path d="M${x} ${cy - 32} L${x + 64} ${cy} L${x} ${cy + 32} Z" fill="var(--raised)" stroke="${INK}" stroke-width="2"/>`;
      s += `<text x="${x + 6}" y="${cy - 10}" font-size="14" fill="${INK}">+</text><text x="${x + 7}" y="${cy + 18}" font-size="16" fill="${INK}">−</text>`;
      if (c.symbol === 'comparator') s += `<text x="${x + 18}" y="${cy + 4}" font-size="9" fill="${INK}">OC</text>`;
      s += `<line x1="${cx + 26}" y1="${cy - 14}" x2="${x}" y2="${cy - 14}" stroke="${INK}" stroke-width="2"/>${pinBubble(cx + 16, cy - 14, pp, 'in')}`;
      s += `<line x1="${cx + 26}" y1="${cy + 14}" x2="${x}" y2="${cy + 14}" stroke="${INK}" stroke-width="2"/>${pinBubble(cx + 16, cy + 14, pn, 'in')}`;
      s += `<line x1="${x + 64}" y1="${cy}" x2="${x + 86}" y2="${cy}" stroke="${INK}" stroke-width="2"/>${pinBubble(x + 97, cy, po, 'out')}`;
      h = Math.max(h, cy + 40);
    });
  } else {
    const names = c.pin_names || {};
    const pins = Object.keys(roles).map(Number);
    const ins = pins.filter((p) => roles[p] === 'in');
    const outs = pins.filter((p) => roles[p] === 'out');
    const n = Math.max(ins.length, outs.length, 2);
    const bx = 110;
    const bw = W - 220;
    const top = 30;
    const bh = n * 26 + 10;
    s += `<rect x="${bx}" y="${top}" width="${bw}" height="${bh}" rx="6" fill="var(--raised)" stroke="${INK}" stroke-width="2"/>`;
    s += `<text x="${bx + bw / 2}" y="${top + bh / 2 + 5}" font-size="15" font-weight="bold" text-anchor="middle" fill="${INK}">${esc(c.name)}</text>`;
    ins.forEach((p, i) => {
      const y = top + 18 + i * 26;
      s += `<line x1="${bx - 30}" y1="${y}" x2="${bx}" y2="${y}" stroke="${INK}" stroke-width="2"/>${pinBubble(bx - 41, y, p, 'in')}<text x="${bx + 6}" y="${y + 4}" font-size="10" fill="${INK}">${esc(names[p] || '')}</text>`;
    });
    outs.forEach((p, i) => {
      const y = top + 18 + i * 26;
      s += `<line x1="${bx + bw}" y1="${y}" x2="${bx + bw + 30}" y2="${y}" stroke="${INK}" stroke-width="2"/>${pinBubble(bx + bw + 41, y, p, 'out')}<text x="${bx + bw - 6}" y="${y + 4}" font-size="10" text-anchor="end" fill="${INK}">${esc(names[p] || '')}</text>`;
    });
    h = top + bh + 10;
  }
  s += `<text x="4" y="16" font-size="11" fill="${INK}">VCC ${c.vcc} · GND ${c.gnd}</text>`;
  return `<svg viewBox="0 0 ${W} ${h + 10}" font-family="Inter,sans-serif">${s}</svg>`;
}

/** Logic-analyser view of a run: inputs blue, outputs green, failed steps red. */
function waveSvg(trace, roles, names) {
  const pins = Object.keys(roles).map(Number).filter((p) => roles[p] === 'in' || roles[p] === 'out')
    .sort((a, b) => (roles[a] === roles[b] ? a - b : roles[a] === 'in' ? -1 : 1));
  const LW = 96;
  const RH = 34;
  const SW = Math.max(34, Math.min(70, 900 / trace.length));
  const W = LW + SW * trace.length + 10;
  const H = 24 + RH * pins.length;
  let s = '';
  trace.forEach((st, i) => {
    s += `<text x="${LW + i * SW + SW / 2}" y="14" font-size="10" text-anchor="middle" ${fill('--muted')}>${st.step}</text>`;
    s += `<line x1="${LW + i * SW}" y1="18" x2="${LW + i * SW}" y2="${H}" style="stroke:var(--line)" stroke-width="1"/>`;
  });
  pins.forEach((p, k) => {
    const y0 = 24 + k * RH;
    const col = roles[p] === 'in' ? 'var(--sig-in)' : 'var(--sig-out)';
    s += `<text x="4" y="${y0 + RH / 2 + 4}" font-size="11" ${fill('--ink')}><tspan font-weight="bold">${p}</tspan> ${esc(names[p] || '')}</text>`;
    let path = '';
    trace.forEach((st, i) => {
      const x = LW + i * SW;
      const mv = st.mv?.[p];
      const lv = st.level?.[p];
      const frac = mv !== undefined ? Math.min(mv, 5000) / 5000 : (lv === 'H' ? 1 : lv === 'Z' ? 0.5 : 0);
      const y = y0 + RH - 6 - frac * (RH - 12);
      if ((st.failed || []).includes(p)) s += `<rect x="${x}" y="${y0 + 2}" width="${SW}" height="${RH - 4}" fill="var(--verm)" opacity="0.35"/>`;
      path += `${i === 0 ? `M${x} ${y}` : ` L${x} ${y}`} L${x + SW} ${y}`;
      const set = st.set?.[p];
      if (set === 'P' || set === 'N') s += `<text x="${x + SW / 2}" y="${y0 + 12}" font-size="12" text-anchor="middle" fill="${col}">${set === 'P' ? '↑' : '↓'}</text>`;
    });
    s += `<path d="${path}" fill="none" stroke="${col}" stroke-width="2.5"/>`;
    s += `<line x1="${LW}" y1="${y0 + RH}" x2="${W}" y2="${y0 + RH}" style="stroke:var(--line)" stroke-width="0.5"/>`;
  });
  return `<div class="twave"><svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" font-family="Inter,sans-serif">${s}</svg></div>`;
}

function waveLegend() {
  const sw = (c, txt, box) => `<span class="tlg"><i class="${box ? 'box' : ''}" style="background:${c}"></i>${esc(txt)}</span>`;
  return `<div class="tlegend">${sw('var(--sig-in)', tt('ui.legend.in'))}${sw('var(--sig-out)', tt('ui.legend.out'))}${sw('var(--verm-fill)', tt('ui.legend.fail'), true)}<span class="tlg mut">${esc(tt('ui.legend.step'))}</span></div>`;
}

function chipWave(name, trace) {
  const c = ts.chips.find((x) => x.name === name);
  return c && trace?.length ? waveSvg(trace, c.pin_roles || {}, c.pin_names || {}) : '';
}

function traceTable(r) {
  if (!r.trace?.length) return '';
  const names = r.pin_names || {};
  let h = `<tr><th class="pin"></th>${r.trace.map((s) => `<th title="${esc(s.note)}">${esc(tt('ui.step'))} ${s.step}</th>`).join('')}</tr>`;
  for (let p = 1; p <= r.pins; p += 1) {
    h += `<tr><th class="pin">${p} ${esc(names[p] || '')}</th>`;
    for (const s of r.trace) {
      const set = s.set[p];
      const exp = s.expect[p];
      const lv = s.level[p];
      const mv = s.mv[p];
      const val = mv !== undefined ? fixed(mv / 1000, 2) : lv;
      const cls = [set && set !== 'Z' && set !== 'U' ? 'in' : '', lv === 'H' ? 'H' : '', s.failed.includes(p) ? 'fail' : ''].join(' ');
      const tip = (set ? `set ${set}` : '') + (exp ? ` expect ${exp}` : '');
      h += `<td class="${cls}" title="${esc(tip)}">${set === 'P' ? '↑' : set === 'N' ? '↓' : esc(val ?? '')}</td>`;
    }
    h += '</tr>';
  }
  return `<p class="sm mut">${esc(tt('ui.trace_hint'))}</p><div class="ttable"><table>${h}</table></div>`;
}

/* --- cards -------------------------------------------------------------- */

/** Mega and T48 in the header: their state, and a click picks the one to use. */
function statusChips() {
  const s = ts.status;
  if (!s) return '';
  const m = s.mega || {};
  const megaText = !m.connected ? tt('ui.mega.off') : m.firmware ? tt('ui.mega.on', {fw: m.firmware}) : tt('ui.mega.ready');
  const t48 = s.t48 || {};
  const pick = (dev, on, text, tip) => `<button class="chip st tdev ${on ? 'on' : 'off'}${ts.device === dev ? ' chosen' : ''}" data-act="tst-device" data-v="${dev}"
      title="${esc([tip, t(ts.device === dev ? 'tst.dev_chosen' : 'tst.dev_pick')].filter(Boolean).join(' — '))}" aria-pressed="${ts.device === dev}">
      ${ts.device === dev ? icon('check') : ''}${esc(text)}</button>`;
  return `${pick('mega', m.connected, megaText, m.error || m.port || '')}
    ${pick('t48', t48.available, tt(t48.available ? 'ui.t48.on' : 'ui.t48.off'), t48.reason || t48.detail || '')}
    <span class="chip">${esc(`v${s.version} · ${tt('ui.chips_count', {n: s.chips, v: s.chips_verified})}`)}</span>`;
}

/** Follow the hardware: when the chosen device is gone and the other one is there, switch. */
function followDevices() {
  const mega = ts.status?.mega?.connected;
  const t48 = ts.status?.t48?.available;
  if (ts.device === 't48' && !t48 && mega) ts.device = 'mega';
  if (ts.device === 'mega' && !mega && t48) ts.device = 't48';
}

function paramRows(rows, prefix) {
  return rows.map(([k, val]) => {
    const open = ts.info.has(`${prefix}${k}`);
    return `<div class="tparam"><b class="grow">${esc(tt(`${prefix}${k}`))}</b><span class="pv">${esc(val)}</span>
      <button class="btn quiet icon tinfo${open ? ' on' : ''}" data-act="tst-info" data-v="${esc(prefix + k)}" aria-label="i">i</button>
      ${open ? `<p class="sm mut expl">${esc(tt(`${prefix}${k}_i`))}</p>` : ''}</div>`;
  }).join('');
}

function chipCard(c) {
  if (!c) return '';
  const ds = `https://www.alldatasheet.com/view.jsp?Searchword=${encodeURIComponent(c.name)}`;
  const roles = c.pin_roles || {};
  const names = c.pin_names || {};
  const legend = Object.keys(roles).map(Number).sort((a, b) => a - b).map((p) => `<div><span class="pn ${roles[p]}">${p}</span>${esc(names[p] || '')} <span class="sm mut">${esc(tt(`ui.pin_${roles[p]}`))}</span></div>`).join('');
  return `<section class="card col" style="gap:10px"><span class="lbl">${esc(tt('ui.chip'))}</span>
    <div class="tsym">${symbolSvg(c)}</div>
    <div class="col"><b class="h2">${esc(c.name)}</b><span class="sm mut">DIP-${c.pins} · ${esc(c.desc || '')}</span></div>
    <div class="row" style="gap:10px;flex-wrap:wrap"><span class="chip ${c.verified ? 'q-x' : ''}">${esc(tt(c.verified ? 'ui.verified' : 'ui.unverified'))}</span>
      <a href="${ds}" target="_blank" rel="noopener">${esc(tt('ui.datasheet'))} ↗</a></div>
    ${c.aliases?.length ? `<p class="sm mut">${esc(tt('ui.aliases'))}: ${esc(c.aliases.join(', '))}</p>` : ''}
    <div class="tpins">${legend}</div></section>`;
}

function paramsCard(r) {
  const P = r?.params;
  if (!P) return '';
  const v = (mv) => `${fixed(mv / 1000, 2)} V`;
  const rows = [];
  if (P.vcc_mv !== undefined) rows.push(['vcc', v(P.vcc_mv)]);
  if (P.power) rows.push(['power', tt(`ui.p.${P.power.vcc_by}`)]);
  if (P.voh_min_mv !== undefined) rows.push(['voh', v(P.voh_min_mv)]);
  if (P.vol_max_mv !== undefined) rows.push(['vol', v(P.vol_max_mv)]);
  if (P.family) rows.push(['family', tt(`ui.fam.${P.family}`)]);
  if (P.steps_total !== undefined) rows.push(['steps', `${P.steps_done}/${P.steps_total}`]);
  if (P.seconds !== undefined) rows.push(['time', `${fixed(P.seconds, 1)} s`]);
  return `<section class="card col" style="gap:4px"><span class="lbl">${esc(tt('ui.params'))}</span>${paramRows(rows, 'ui.p.')}</section>`;
}

function liveCard() {
  const live = ts.live && liveOn() ? ts.live : null;
  let head = '';
  if (live) {
    if (live.kind === 'test') head = live.steps ? tt('ui.live.test', {who: live.who, chip: live.chip, i: live.steps, n: live.total}) : tt('ui.live.test0', {who: live.who, chip: live.chip});
    else if (live.kind === 'component') head = tt('ui.busy.comp');
    else head = live.pins ? tt('ui.live.identify', {who: live.who, n: live.pins}) : tt('ui.live.identify_auto', {who: live.who});
  } else if (ts.busy) {
    head = ts.busy === 'identify' ? (ts.pins ? tt('ui.busy.identify', {n: ts.pins}) : tt('ui.busy.identify_auto'))
      : ts.busy === 'test' ? tt('ui.busy.test', {chip: ts.chip?.name || ''})
        : ts.busy === 'component' ? tt('ui.busy.comp') : '';
  }
  if (!head) return '';
  const cands = (live?.cands || []).map((c) => `<span class="tcand ${c.state}">${esc(c.name)}</span>`).join('');
  const shown = live?.trace.length && live.chip ? {chip: live.chip, trace: live.trace} : live?.last;
  const wave = shown ? chipWave(shown.chip, shown.trace) : '';
  return `<div class="tlive"><div class="row" style="gap:12px"><span class="shape run"></span>
      <b class="grow">${esc(head)}${live?.cand ? ` · ${esc(tt('ui.live.cand', live.cand))}` : ''}</b>
      ${ts.cancelling ? `<span class="btn" aria-disabled="true">${esc(tt('ui.cancelling'))}</span>` : `<button class="btn" data-act="tst-cancel">${icon('close')}${esc(tt('ui.btn.cancel'))} <span class="kbd">Esc</span></button>`}</div>
    ${live && live.kind !== 'component' ? `<div class="tcands">${cands}</div>${waveLegend()}<div class="tlivewave">${wave}</div>` : ''}</div>`;
}

/* Kept for the part tab, which shows the run above its own result. */
const liveBanner = () => liveCard();
const busyCard = () => '';

function localDesc(name, fallback) {
  return ts.chips.find((c) => c.name === name)?.desc || fallback;
}

/** The verdict: works / faulty, or which chip it is. */
function verdictCard(r) {
  let body;
  if (r.kind === 'test') {
    const desc = localDesc(r.chip, r.desc);
    body = `<div class="tres ${r.ok ? 'ok' : 'bad'}"><span class="shape ${r.ok ? 'ok' : 'bad'}"></span><div class="col">
      <b class="h2">${esc(tt(r.ok ? 'ui.test_ok' : 'ui.test_fail', {chip: r.chip}))}</b>
      <span class="sm">${esc(desc || '')}${r.aliases?.length ? ` · ${esc(tt('ui.aliases'))}: ${esc(r.aliases.join(', '))}` : ''}</span></div></div>`;
  } else {
    body = r.ok
      ? `<div class="tres ok"><span class="shape ok"></span><div class="col" style="gap:6px"><b class="h2">${esc(tt('ui.identified'))}</b>${(r.matches || []).map((c) => `<span><b>${esc(localDesc(c.name, c.desc))}</b><br><span class="sm">${esc(tt('ui.any_of'))}: ${esc([c.name, ...(c.aliases || [])].join(', '))}</span></span>`).join('')}</div></div>`
      : `<div class="tres bad"><span class="shape bad"></span><div class="col"><b class="h2">${esc(tt('ui.not_identified'))}</b><span class="sm">${esc(tt('ui.not_identified_text', {n: r.pins || '?'}))}</span></div></div>`;
    if (!r.ok && r.hint === 't48') {
      body += `<div class="tres"><div class="col" style="gap:8px"><b>${esc(tt('ui.hint_t48'))}</b>
        ${ts.status?.t48?.available ? `<button class="btn" data-act="tst-device" data-v="t48">${esc(tt('ui.btn.go_t48'))}</button>` : ''}</div></div>`;
    }
    // No candidate was even tried (e.g. the T48 cannot test analog chips): the reason is in the log.
    if (!r.ok && !Object.keys(r.traces || {}).length && r.log?.length) {
      body += `<pre class="tlog">${esc(r.log.join('\n'))}</pre>`;
    }
    const hy = r.hysteresis;
    if (hy && hy.hyst_mv !== undefined) {
      const v = (x) => fixed(x / 1000, 2);
      body += `<div class="tres ${hy.verdict ? 'ok' : ''}"><div class="col"><b>${esc(tt('ui.hyst.title'))}</b><span class="sm">${esc(tt('ui.hyst.line', {up: v(hy.up_mv), down: v(hy.down_mv), h: v(hy.hyst_mv)}))}</span>
        ${hy.verdict ? `<b class="sm">${esc(tt(`ui.hyst.${hy.verdict}`))}</b>` : ''}${hy.family === 'cmos' ? `<span class="sm">${esc(tt('ui.hyst.cmos'))}</span>` : ''}</div></div>`;
    } else if (hy?.note && r.ok && r.matches.length > 1) {
      body += `<p class="sm mut">${esc(hy.note)}</p>`;
    }
  }
  return `<section class="card col" data-verdict="${r.id || ''}" style="gap:10px"><div class="row"><span class="lbl grow">${esc(tt('ui.result'))}</span>${r.id ? `<span class="chip no">#${r.id}</span>` : ''}<span class="sm mut">${r.seconds ?? '?'} s</span></div>${body}${saveRow(r)}</section>`;
}

/* --- saving a result with a part (stage 8C, P8.7) ----------------------------- */

/** The part (and unit) the tester was opened for: `#/module/tester?part=123[&unit=45]`
 * (the part card's "Test again" link). */
function targetPart() {
  const query = new URLSearchParams((location.hash.split('?')[1] || ''));
  const id = Number(query.get('part'));
  const part = id && state.byId?.get(id);
  return part ? {id, name: part.name, unit: Number(query.get('unit')) || null} : null;
}

/** What the saved row says about a finished test or identification. */
function icTestBody(r) {
  if (r.kind === 'test') {
    return {verdict: r.ok ? 'good' : 'bad', chip: r.chip || '', tested_with: 'test', summary: tt(r.ok ? 'ui.test_ok' : 'ui.test_fail', {chip: r.chip || ''})};
  }
  const names = (r.matches || []).map((c) => c.name);
  return {verdict: r.ok && names.length ? 'good' : 'unknown', chip: names[0] || '', tested_with: 'identify',
    summary: names.length ? `${tt('ui.identified')}: ${names.join(', ')}` : tt('ui.not_identified')};
}

/** A quiet "Save with the part" under the verdict; one tap when the tester was opened from a card. */
function saveRow(r) {
  if (!r.id || !['test', 'identify'].includes(r.kind)) return '';
  const done = ts.saved.get(r.id);
  if (done) return `<p class="sm mut" data-tst-saved>${esc(t('tst.saved_at', {name: done.name}))} <a href="#/part/${done.id}">#${done.id}</a></p>`;
  const target = targetPart();
  const label = target ? t('tst.save_to', {id: target.id}) : t('tst.save_pick');
  return `<div class="row wrap"><button type="button" class="btn quiet" data-act="tst-save"${target ? ` data-tip="${esc(target.name)}"` : ''}>${esc(label)}</button></div>`;
}

/** The write: the result of this run goes to the part (and the unit, when one is chosen). */
async function saveResult(part, name, unitId) {
  const r = ts.result;
  if (!r?.id) return null;
  const out = await runWrite(
    () => send('POST', `/api/hub/parts/${part}/ic-tests`, {
      ...icTestBody(r), run: r.id, seconds: Number.isFinite(r.seconds) ? r.seconds : null, unit_id: unitId || null,
    }),
    {onError: (error) => toast(error.message, true)},
  );
  if (!out) return null;
  ts.saved.set(r.id, {id: part, name, batch: out.batch || null});
  if (state.card?.id === part) state.card = null; // the card reads the new result when opened
  undoToast(t('tst.saved_toast', {name}), out);
  return out;
}

/** "Save with a part…": the shared part finder; a part with units asks which unit. */
function chooseForSave() {
  const r = ts.result;
  openChooser('part', {
    title: t('tst.save_title'), note: t('tst.save_note', {chip: r?.chip || (r?.matches || [])[0]?.name || '—'}),
    actionLabel: t('tst.save_row'),
    onPick: async ({part}) => {
      let units = [];
      try { units = (await getJson(`/api/hub/parts/${part.id}/units`)).units || []; } catch { /* no units for this store */ }
      if (units.length) {
        state.sheet = {kind: 'tst-unit', part: part.id, name: part.name, units: units.map((u) => ({id: u.id, label: u.label, status: u.status}))};
        return true;
      }
      return saveResult(part.id, part.name);
    },
  });
}

/** Bytes of a memory read (base64 from the tester). */
function memBytes(m) {
  const raw = atob(m?.data_b64 || '');
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

/** Classic hex view: offset, 16 bytes, the printable characters. */
function hexView(bytes, limit = 256) {
  const lines = [];
  const hex = (n, w) => n.toString(16).toUpperCase().padStart(w, '0');
  for (let o = 0; o < Math.min(bytes.length, limit); o += 16) {
    const row = Array.from(bytes.slice(o, o + 16));
    lines.push(`${hex(o, 4)}  ${row.map((b) => hex(b, 2)).join(' ').padEnd(47)}  ${row.map((b) => (b >= 32 && b < 127 ? String.fromCharCode(b) : '.')).join('')}`);
  }
  return lines.join('\n');
}

/** A serial EEPROM found in the T48: size, where it answers, its contents, the opt-in size test. */
function memoryCard(r) {
  const m = r.memory;
  if (!m || !m.family) return '';
  const bytes = memBytes(m);
  const row = (k, v) => `<div class="row" style="gap:8px"><span class="sm mut" style="min-width:110px">${esc(k)}</span><b class="sm">${esc(v)}</b></div>`;
  const blank = m.blank ? tt('ui.mem.blank', {v: bytes.length ? bytes[0].toString(16).toUpperCase().padStart(2, '0') : 'FF'}) : tt('ui.mem.used');
  let body = row(tt('ui.mem.size'), m.size ? `${m.size} B` : tt('ui.mem.size_unknown'))
    + (m.acks?.length ? row(tt('ui.mem.acks'), m.acks.join(', ')) : '')
    + (m.chip_id ? row(tt('ui.mem.chip_id'), m.chip_id) : '')
    + (m.manufacturer ? row(tt('ui.mem.maker'), m.manufacturer) : '')
    + row(tt('ui.mem.read_as'), m.read_as || '')
    + row(tt('ui.mem.contents'), bytes.length ? blank : tt('ui.mem.not_read'));
  if (m.size_test) body += `<p class="sm">${esc(tt('ui.mem.write_done', {ok: m.size_test.restored ? '✓' : '✗'}))}</p>`;
  if (bytes.length) {
    body += `<details class="tfold" ${m.blank ? '' : 'open'}><summary>${esc(tt('ui.mem.preview', {n: Math.min(256, bytes.length), total: bytes.length}))}</summary><pre class="tlog" style="white-space:pre;overflow-x:auto">${esc(hexView(bytes))}</pre></details>
      <div class="row"><button class="btn" data-act="tst-memdl">${icon('file')}${esc(tt('ui.mem.download'))}</button></div>`;
  }
  if (m.can_size_test) {
    body += `<div class="tres"><div class="col" style="gap:8px"><b>${esc(tt('ui.mem.write_title'))}</b><span class="sm">${esc(tt('ui.mem.write_text'))}</span>
      <button class="btn" data-act="tst-memsize" ${ts.busy || ts.live ? 'disabled' : ''}>${esc(tt('ui.mem.write_btn'))}</button></div></div>`;
  }
  return `<section class="card col" style="gap:8px"><span class="lbl">${esc(tt('ui.mem.title'))} · ${esc([m.family, m.bus].filter(Boolean).join(' · '))}</span>${body}</section>`;
}

/** Timing diagrams: the chip that passed open, the rejected ones folded. */
function wavesCard(r) {
  let body = '';
  if (r.kind === 'identify') {
    const tr = r.traces || {};
    const ok = (r.matches || []).filter((m) => tr[m.name]);
    const bad = Object.keys(tr).filter((k) => !tr[k].ok);
    body += ok.map((m) => `<span class="lbl">${esc(tt('ui.wave_of', {chip: m.name}))}</span>${chipWave(m.name, tr[m.name].trace)}`).join('');
    if (bad.length) {
      body += `<details class="tfold"><summary>${esc(tt('ui.rejected', {n: bad.length}))}</summary><div class="col" style="gap:8px">${bad.map((k) => `<details class="tfold"><summary><b>${esc(k)}</b> · <span class="sm mut">${esc(tr[k].fail)}</span></summary>${chipWave(k, tr[k].trace)}</details>`).join('')}</div></details>`;
    }
  }
  if (r.trace?.length && r.pin_roles) {
    body += `<span class="lbl">${esc(tt('ui.wave'))}</span>${waveSvg(r.trace, r.pin_roles, r.pin_names || {})}
      <details class="tfold"><summary>${esc(tt('ui.show_table'))}</summary>${traceTable(r)}</details>`;
  }
  body += `<details class="tfold"><summary>${esc(tt('ui.show_log'))}</summary><pre class="tlog">${esc((r.log || []).join('\n'))}</pre></details>`;
  return `<section class="card col" style="gap:10px">${body.includes('twave') ? waveLegend() : ''}${body}</section>`;
}

/** Right side of Identify / Test: the run while it goes, then verdict → chip → diagrams. */
function resultSide() {
  const live = liveCard();
  if (live) return `<section class="card col tlivecard">${live}</section>`;
  const r = ts.result;
  if (!r) return `<section class="card col" style="gap:8px"><span class="lbl">${esc(tt('ui.result'))}</span><p class="sm mut">${esc(tt('ui.result_hint'))}</p></section>`;
  const chip = ts.chip;
  return `${verdictCard(r)}${memoryCard(r)}
    ${chip || r.params ? `<div class="tgrid2">${chipCard(chip)}${paramsCard(r)}</div>` : ''}
    ${wavesCard(r)}`;
}

function socketCard() {
  const chip = ts.chip;
  return `<section class="card col" style="gap:8px"><span class="lbl">${esc(tt('ui.socket'))}</span>
    <div id="tst-sock">${socketSvg(chip, chip ? chip.pins : (ts.live?.pins || ts.pins || 8))}</div></section>`;
}

function deviceHint() {
  return ts.device === 't48' ? `<p class="sm mut">${esc(tt('ui.device_hint_t48'))}</p>` : '';
}

function rightColumn() {
  return `<div class="col" style="gap:14px" id="tst-right">${resultSide()}</div>`;
}

/** After Identify / Test the settings fold into one line and the result gets the width. */
function foldedView(kind) {
  const dev = tt(`ui.device.${ts.device}`);
  const what = kind === 'identify'
    ? [ts.pins ? `DIP-${ts.pins}` : `${tt('ui.pins_auto')} (DIP-?)`, ts.marking ? `„${ts.marking}”` : ''].filter(Boolean).join(' · ')
    : ts.chip?.name || '';
  const again = kind === 'identify' ? ['tst-identify', 'ui.btn.identify'] : ['tst-test', 'ui.btn.test'];
  const running = ts.busy || ts.live;
  const live = liveCard();
  const r = ts.result;
  let body;
  if (live) {
    body = `<div class="tstwide"><section class="card col tlivecard">${live}</section><div class="col" style="gap:14px">${socketCard()}</div></div>`;
  } else if (r) {
    body = `<div class="tstwide">
      <div class="col" style="gap:14px">${verdictCard(r)}${memoryCard(r)}${chipCard(ts.chip)}${socketCard()}</div>
      <div class="col" style="gap:14px">${paramsCard(r)}${wavesCard(r)}</div></div>`;
  } else {
    body = `<section class="card"><p class="sm mut">${esc(tt('ui.result_hint'))}</p></section>`;
  }
  return `<section class="card row tsummary" style="gap:12px;flex-wrap:wrap">
      <span class="lbl">${esc(tt(`ui.tab.${kind}`))}</span><b class="grow">${esc(what)} <span class="mut">· ${esc(dev)}</span></b>
      <button class="btn" data-act="tst-setup" ${running ? 'disabled' : ''}>${icon('edit')}${esc(t('tst.change'))}</button>
      <button class="btn teal" data-act="${again[0]}" ${running ? 'disabled' : ''}>${icon(kind === 'identify' ? 'spark' : 'check')}${esc(tt(again[1]))}</button></section>
    <div id="tst-right" class="col" style="gap:14px">${body}</div>`;
}

function identifyTab() {
  if (!ts.setupOpen) return foldedView('identify');
  const pins = [0, ...PINS].map((p) => `<button data-act="tst-pins" data-v="${p}" class="${ts.pins === p ? 'on' : ''}" ${p ? '' : `title="${esc(tt('ui.pins_auto_hint'))}"`}>${p ? `DIP-${p}` : esc(tt('ui.pins_auto'))}</button>`).join('');
  return `<div class="tstgrid">
    <div class="col" style="gap:14px"><section class="card col" style="gap:12px">${deviceHint()}
      <p class="sm mut">${tt('ui.insert_hint')}</p>
      <div class="seg wrap">${pins}</div>
      <label class="col" style="gap:4px"><span class="sm mut">${esc(tt('ui.marking'))}</span>
        <input class="inp" id="tst-marking" value="${esc(ts.marking)}" maxlength="80" autocomplete="off" spellcheck="false" placeholder="${esc(tt('ui.marking_ph'))}"></label>
      <p class="sm mut">${esc(tt('ui.marking_hint'))}</p>
      <button class="btn teal big" data-act="tst-identify" ${ts.busy || ts.live ? 'disabled' : ''}>${icon('spark')}${esc(tt('ui.btn.identify'))} <span class="sm">· ${esc(tt(`ui.device.${ts.device}`))}</span></button>
    </section>${socketCard()}</div>
    ${rightColumn()}</div>`;
}

function chipOptions() {
  const q = fold(ts.q);
  const list = q ? ts.chips.filter((c) => fold([c.name, ...(c.aliases || []), c.desc].join(' ')).includes(q)) : ts.chips;
  if (!list.length) return `<p class="sm mut">${esc(tt('ui.no_chip'))}</p>`;
  return list.map((c) => `<button class="pick${ts.chip?.name === c.name ? ' on' : ''}" data-act="tst-chip" data-v="${esc(c.name)}">
      <span class="tdot ${c.verified ? 'v' : ''}" title="${esc(tt(c.verified ? 'ui.verified' : 'ui.unverified'))}"></span><b>${esc(c.name)}</b>
      <span class="grow sm mut">DIP-${c.pins} · ${esc(c.desc || '')}${ts.device === 't48' && c.t48 === false ? ` · ${esc(tt('ui.t48_no'))}` : ''}</span></button>`).join('');
}

function testTab() {
  if (!ts.setupOpen) return foldedView('test');
  return `<div class="tstgrid">
    <div class="col" style="gap:14px"><section class="card col" style="gap:12px">${deviceHint()}
      <label class="search">${icon('search')}<input id="tst-q" value="${esc(ts.q)}" placeholder="${esc(tt('ui.search'))}" autocomplete="off"></label>
      <div class="col picks tlist" id="tst-list">${chipOptions()}</div>
      <button class="btn teal big" data-act="tst-test" ${ts.chip && !ts.busy && !ts.live ? '' : 'disabled'}>${esc(tt('ui.btn.test'))} <span class="sm">· ${esc(tt(`ui.device.${ts.device}`))}</span></button>
    </section>${socketCard()}</div>
    ${rightColumn()}</div>`;
}

/* --- part on probes 1–3 -------------------------------------------------- */

const fmtR = (o) => (o == null ? '?' : o >= 1e6 ? `${fixed(o / 1e6, 3)} MΩ` : o >= 1e3 ? `${fixed(o / 1e3, 2)} kΩ` : `${fixed(o, 1)} Ω`);
const fmtC = (f) => (f == null ? '?' : f >= 1e-6 ? `${fixed(f * 1e6, 2)} µF` : f >= 1e-9 ? `${fixed(f * 1e9, 1)} nF` : `${fixed(f * 1e12, 0)} pF`);

/** The part's symbol drawn as it sits on the probes (pin numbers in bubbles). */
function compSymbol(r) {
  const P = {...(r.pins || {})};
  const lab = (x, y, p) => pinBubble(x, y, p, 'in');
  const ln = (x1, y1, x2, y2) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${INK}" stroke-width="2.5"/>`;
  let s = '';
  if (['resistor', 'short', 'capacitor'].includes(r.part) && P['1'] > P['2']) [P['1'], P['2']] = [P['2'], P['1']];
  if (r.part === 'resistor' || r.part === 'short') {
    s = ln(40, 70, 110, 70) + `<rect x="110" y="56" width="90" height="28" fill="var(--raised)" stroke="${INK}" stroke-width="2.5"/>` + ln(200, 70, 270, 70) + lab(30, 70, P['1']) + lab(280, 70, P['2']);
  } else if (r.part === 'capacitor') {
    s = ln(40, 70, 145, 70) + ln(145, 40, 145, 100) + ln(165, 40, 165, 100) + ln(165, 70, 270, 70) + lab(30, 70, P['1']) + lab(280, 70, P['2']);
  } else if (r.part === 'diode') {
    const aLeft = P.A < P.K;
    const l = aLeft ? P.A : P.K;
    const rr = aLeft ? P.K : P.A;
    const tri = aLeft ? 'M130 45 L180 70 L130 95 Z' : 'M180 45 L130 70 L180 95 Z';
    const bar = aLeft ? 180 : 130;
    s = ln(40, 70, 130, 70) + `<path d="${tri}" fill="var(--raised)" stroke="${INK}" stroke-width="2.5"/>` + ln(bar, 45, bar, 95) + ln(180, 70, 270, 70)
      + lab(30, 70, l) + lab(280, 70, rr) + `<text x="22" y="100" font-size="12" fill="${INK}">${aLeft ? 'A' : 'K'}</text><text x="276" y="100" font-size="12" fill="${INK}">${aLeft ? 'K' : 'A'}</text>`;
  } else if (r.part === 'npn' || r.part === 'pnp') {
    const arrow = r.part === 'npn' ? `<path d="M198 113 L190.2 99.9 L183.2 109.5 Z" fill="${INK}"/>` : `<path d="M168 91 L182.8 94.5 L175.8 104.1 Z" fill="${INK}"/>`;
    s = `<circle cx="180" cy="70" r="46" fill="var(--raised)" stroke="${INK}" stroke-width="2.5"/>` + ln(160, 40, 160, 100) + ln(70, 70, 160, 70)
      + ln(160, 55, 205, 22) + ln(205, 22, 205, 8) + ln(160, 85, 205, 118) + ln(205, 118, 205, 132) + arrow
      + pinBubble(60, 70, P.B, 'in') + pinBubble(205, 8, P.C, 'out') + pinBubble(205, 132, P.E, 'gnd')
      + `<text x="42" y="56" font-size="12" fill="${INK}">B</text><text x="222" y="12" font-size="12" fill="${INK}">C</text><text x="222" y="136" font-size="12" fill="${INK}">E</text>`;
  } else if (r.part === 'ic') {
    return '';
  } else if (r.part === 'unknown') {
    return `<p class="sm mut">${esc(tt('ui.comp.unknown', {a: P['1'], b: P['2']}))}</p>`;
  } else {
    return `<p class="sm mut">${esc(tt('ui.comp.none'))}</p>`;
  }
  return `<div class="tsym comp"><svg viewBox="0 -16 310 168" font-family="Inter,sans-serif">${s}</svg></div>`;
}

function compSummary(r) {
  const p = r.part;
  if (p === 'resistor' || p === 'short') return fmtR(r.r_ohm);
  if (p === 'capacitor') return fmtC(r.c_f);
  if (p === 'diode' && r.vf_mv != null) return `Vf ${fixed(r.vf_mv / 1000, 2)} V`;
  if ((p === 'npn' || p === 'pnp') && r.hfe != null) return `hFE ${r.hfe}`;
  if (p === 'ic') return (r.identified?.names || []).join(' / ');
  return '';
}

function compCards() {
  const r = ts.comp;
  if (!r) {
    return `<section class="card col" style="gap:10px"><span class="lbl">${esc(tt('ui.comp.result'))}</span>${liveBanner()}${busyCard()}
      ${ts.live || ts.busy ? '' : `<p class="sm mut">${esc(tt('ui.result_hint'))}</p>`}</section>`;
  }
  const P = r.pins || {};
  const legend = Object.entries(P).map(([k, v]) => `<div><span class="pn in">${esc(v)}</span>${esc(k)}</div>`).join('');
  const ok = r.part !== 'none' && (r.part !== 'ic' || r.identified?.ok);
  const ident = r.identified?.ok
    ? `${r.identified.matches.map((c) => `<span>${esc(localDesc(c.name, c.desc))}<br><span class="sm mut">${esc([c.name, ...(c.aliases || [])].join(', '))}</span></span>`).join('')}
       <button class="btn quiet tlink" data-act="tst-open" data-v="${r.identified.id}">${icon('chip')}${esc(tt('ui.comp.ic_details'))}</button>` : '';
  const rows = [];
  if (r.r_ohm != null) rows.push(['r', fmtR(r.r_ohm)]);
  if (r.part === 'capacitor') rows.push(['c', fmtC(r.c_f)]);
  if (r.vf_mv != null) {
    rows.push(['vf', `${fixed(r.vf_mv / 1000, 3)} V`]);
    const v = r.vf_mv;
    rows.push(['dtype', tt(`ui.dt.${v < 500 ? 'schottky' : v < 1000 ? 'si' : v < 1500 ? 'power' : 'led'}`)]);
  }
  if (r.hfe != null) rows.push(['hfe', String(r.hfe)]);
  if (r.vbe_mv != null) rows.push(['vbe', `${fixed(r.vbe_mv / 1000, 3)} V`]);
  if (r.ic_ma != null) rows.push(['ic', `${fixed(r.ic_ma, 2)} mA`]);
  if (r.vcc_mv != null) rows.push(['vcc', `${fixed(r.vcc_mv / 1000, 2)} V`]);
  return `<div class="tgrid2">
    <section class="card col" style="gap:10px"><div class="row"><span class="lbl grow">${esc(tt('ui.comp.result'))}</span>${r.id ? `<span class="chip no">#${r.id}</span>` : ''}</div>
      ${liveBanner()}${busyCard()}
      ${compSymbol(r)}
      <div class="row" style="gap:12px"><span class="shape ${ok ? 'ok' : 'bad'}"></span><b class="h2">${esc(tt(`ui.comp.k.${r.part}`))}</b></div>
      ${r.note ? `<p><b>${esc(r.note)}</b></p>` : ''}${ident}
      ${r.warning ? `<p class="sm vt">${esc(r.warning)}</p>` : ''}
      ${legend ? `<span class="sm mut">${esc(tt('ui.cp.pins'))} (${esc(tt('ui.socket').toLowerCase())} 1–3):</span><div class="tpins">${legend}</div>` : ''}</section>
    <section class="card col" style="gap:4px"><span class="lbl">${esc(tt('ui.params'))}</span>${rows.length ? paramRows(rows, 'ui.cp.') : '<p class="sm mut">—</p>'}</section></div>`;
}

function componentTab() {
  const time = (sec) => new Date(sec * 1000).toLocaleTimeString(ts.lang || language(), {hour: '2-digit', minute: '2-digit'});
  return `<div class="tstgrid">
    <div class="col" style="gap:14px">
      <section class="card col" style="gap:12px"><p class="sm mut">${tt('ui.comp.hint')}</p>
        <button class="btn teal big" data-act="tst-component" ${ts.busy || ts.live ? 'disabled' : ''}>${esc(tt('ui.comp.btn'))}</button></section>
      <section class="card col" style="gap:6px"><span class="lbl">${esc(tt('ui.comp.recent'))}</span>
        ${ts.compRecent.map((r) => `<button class="hitrow${ts.comp?.id === r.id ? ' on' : ''}" data-act="tst-comp-open" data-v="${r.id}">
          <span class="sm mut">${esc(time(r.ts))}</span><b class="grow">${esc(tt(`ui.comp.k.${r.part}`))}</b><span class="sm">${esc(compSummary(r))}</span></button>`).join('') || '<p class="sm mut">—</p>'}</section>
    </div>
    <div class="col" style="gap:14px">${compCards()}</div></div>`;
}

/* --- history, settings --------------------------------------------------- */

function historyTab() {
  const epochLabel = (sec) => new Date(sec * 1000).toLocaleString(ts.lang || language(), {dateStyle: 'short', timeStyle: 'short'});
  const kind = (k) => tt(k === 'test' ? 'ui.hist.test' : k === 'component' ? 'ui.tab.component' : 'ui.hist.identify');
  return `<section class="card col" style="gap:6px">
    <div class="row thead sm mut"><span class="w-when">${esc(tt('ui.hist.when'))}</span><span class="w-what">${esc(tt('ui.hist.what'))}</span><span class="grow">${esc(tt('ui.hist.chip'))}</span><span>${esc(tt('ui.hist.result'))}</span></div>
    ${ts.history.map((h) => `<button class="hitrow" data-act="tst-open" data-v="${h.id}">
      <span class="w-when sm">${esc(epochLabel(h.ts))}</span><span class="w-what">${esc(kind(h.kind))}</span><b class="grow">${esc(h.chip || '—')}</b>
      <span class="chip ${h.ok ? 'q-x' : 'q-0'}">${esc(tt(h.ok ? 'ui.ok' : 'ui.fail'))}</span></button>`).join('') || `<div class="empty">—</div>`}</section>`;
}

function settingsTab() {
  const s = ts.settings;
  const probe = ts.probe;
  const pins2 = PINS.map((p) => `<button data-act="tst-pins2" data-v="${p}" class="${ts.pins2 === p ? 'on' : ''}">DIP-${p}</button>`).join('');
  let probeOut = '';
  if (ts.busy === 'probe') probeOut = `<p class="sm"><span class="shape run"></span> ${esc(tt('ui.busy.probe', {n: ts.pins2}))}</p>`;
  else if (probe?.error) probeOut = `<p class="sm vt">${esc(probe.error)}</p>`;
  else if (probe) {
    probeOut = `<p class="sm mut">${esc(tt('ui.probe.explain'))}</p><div class="ttable"><table><tr><th>${esc(tt('ui.probe.pin'))}</th><th>${esc(tt('ui.probe.low'))}</th><th>${esc(tt('ui.probe.high'))}</th></tr>
      ${Object.keys(probe.pull_low).map((p) => `<tr><td>${p}</td><td>${probe.pull_low[p].join(', ') || '—'}</td><td>${probe.lift_high[p].join(', ') || '—'}</td></tr>`).join('')}</table></div>`;
  }
  let fwOut = '';
  if (ts.busy === 'flash') fwOut = `<p class="sm"><span class="shape run"></span> ${esc(tt('ui.busy.flash'))}</p>`;
  else if (ts.fw?.error) fwOut = `<p class="sm vt">${esc(ts.fw.error)}</p>`;
  else if (ts.fw) fwOut = `<p><b>${esc(tt(ts.fw.ok ? 'ui.fw.ok' : 'ui.fw.fail'))}</b></p><pre class="tlog">${esc(ts.fw.output || '')}</pre>`;
  return `<div class="tsettings">
    <section class="card col" style="gap:10px"><span class="lbl">${esc(tt('ui.set.look'))}</span>
      <label class="row" style="gap:10px"><input type="checkbox" data-act="tst-live" ${liveOn() ? 'checked' : ''}><span>${esc(tt('ui.set.live'))}</span></label>
      <p class="sm mut">${esc(tt('ui.set.live_hint'))}</p></section>
    <section class="card col" style="gap:10px"><span class="lbl">${esc(tt('ui.set.diag'))}</span>
      ${s ? `<label class="row" style="gap:10px"><input type="checkbox" data-act="tst-rc1" ${s.rc_pin1 ? 'checked' : ''}><span>${esc(tt('ui.set.rc_pin1'))}</span></label>` : ''}
      <p class="sm mut"><b>${esc(tt('ui.probe.title'))}</b> — ${esc(tt('ui.probe.hint'))}</p>
      <div class="seg wrap">${pins2}</div>
      <button class="btn" data-act="tst-probe" ${ts.busy ? 'disabled' : ''}>${esc(tt('ui.probe.btn'))}</button>${probeOut}</section>
    <section class="card col" style="gap:10px"><span class="lbl">${esc(tt('ui.fw.title'))}</span>
      <p class="sm mut">${esc(tt('ui.fw.hint'))}</p>
      <button class="btn" data-act="tst-flash" ${ts.busy ? 'disabled' : ''}>${esc(tt('ui.fw.btn'))}</button>${fwOut}</section>
    <section class="card col" style="gap:10px"><span class="lbl">${esc(tt('ui.chip'))}</span>
      <p class="sm mut">${esc(ts.status ? tt('ui.chips_count', {n: ts.status.chips, v: ts.status.chips_verified}) : '')}</p>
      <button class="btn" data-act="tst-reload">${esc(t('tst.reload'))}</button></section>
  </div>`;
}

/* --- the screen ---------------------------------------------------------- */

const TABS = ['identify', 'test', 'component', 'history', 'settings'];

function inner() {
  const live = (state.status?.modules || []).find((m) => m.key === 'tester');
  const seg = (k) => `<button data-act="tst-tab" data-v="${k}" class="${ts.tab === k ? 'on' : ''}">${esc(tt(`ui.tab.${k}`))}</button>`;
  const body = {identify: identifyTab, test: testTab, component: componentTab, history: historyTab, settings: settingsTab}[ts.tab] || identifyTab;
  return `<div class="modhead">
      <span class="modicon">${icon('chip')}</span>
      <div class="col"><span class="lbl">${esc(t('mod.module'))}</span><b class="h2">${esc(t('module.tester'))}</b></div>
      <span class="chip st ${live?.online ? 'on' : 'off'}">${esc(t(live?.online ? 'module.online' : 'module.offline'))}</span>
      ${statusChips()}
      <span class="grow"></span><div class="seg wrap">${TABS.map(seg).join('')}</div></div>
    ${ts.error ? `<p class="sm vt">${esc(ts.error)}</p>` : ''}
    ${body()}`;
}

export function testerScreen() {
  if (!ts.status && !ts.error) {
    loadTester();
    return `${loading()}`;
  }
  return `<div id="tst-root">${inner()}</div>`;
}

/** During a run only the run card and the socket change: redraw just those,
 * so the page does not jump while steps come several times a second. */
function paintLive() {
  const right = document.getElementById('tst-right');
  const sock = document.getElementById('tst-sock');
  const card = right?.querySelector('.tlivecard');
  if (!card) { paint(); return; }
  const wave = card.querySelector('.tlivewave');
  const scroll = wave ? [wave.scrollLeft, wave.scrollTop] : null;
  card.innerHTML = liveCard();
  const wave2 = card.querySelector('.tlivewave');
  if (wave2 && scroll) [wave2.scrollLeft, wave2.scrollTop] = scroll;
  if (sock) sock.innerHTML = socketSvg(ts.chip, ts.chip ? ts.chip.pins : (ts.live?.pins || ts.pins || 8));
}

/** The toast's undo took a saved result back: that row is unsaved again (button back). */
export function resultUnsaved(batch) {
  let changed = false;
  for (const [id, v] of ts.saved) if (batch && v.batch === batch) { ts.saved.delete(id); changed = true; }
  if (changed) paint();
}

/** Redraw the whole tester screen. */
function paint() {
  const root = document.getElementById('tst-root');
  if (!root) return;
  const list = document.getElementById('tst-list');
  const scroll = list ? list.scrollTop : 0;
  const focused = document.activeElement?.id;
  root.innerHTML = inner();
  const list2 = document.getElementById('tst-list');
  if (list2) list2.scrollTop = scroll;
  if (focused === 'tst-q' || focused === 'tst-marking') {
    const el = document.getElementById(focused);
    el?.focus();
    el?.setSelectionRange?.(el.value.length, el.value.length);
  }
  announceVerdict();
}

/* --- actions ------------------------------------------------------------- */

const RUN = 'tester:run'; // the one lock of the device's runs

/** Start a run. Its answer comes back as the reply — or, when the reply is
 * cut off on the way (a long identification behind a proxy), from the
 * event feed's "done". */
async function run(kind, path, body) {
  const settle = () => {
    ts.busy = '';
    refreshStatus();
    if (kind === 'component') loadRecent();
  };
  // One device, one run at a time: a second tap changes nothing on screen. The
  // hub itself is not locked, so Cancel stays clickable while this runs.
  await runWrite(async () => {
    ts.busy = kind;
    ts.cancelling = false;
    if (kind !== 'component') ts.setupOpen = false;
    ts.error = '';
    if (kind === 'component') ts.comp = null; else ts.result = null;
    paint();
    try {
      const out = await call(path, 'POST', body);
      if (out.id !== ts.shown) show({...out, kind: out.kind || kind});
    } catch (error) {
      const cut = [502, 504].includes(error.status) && ts.events;
      if (!cut) throw error;
      if (ts.live) return; // the feed will bring the result
    }
    settle();
  }, {lock: RUN, onError: (error) => { settle(); toast(error.message, true); }});
}

/** Stop the run: show it at once, drop the animation still queued, tell the tester.
 * The tester stops at the next candidate or step (well under a second). */
async function cancel() {
  if (ts.cancelling) return;
  ts.cancelling = true;
  queue = queue.filter((e) => !['step', 'candidate', 'candidate_done', 'probe', 'size'].includes(e.type));
  paintLive();
  try { await call('cancel', 'POST'); } catch (error) { ts.cancelling = false; toast(error.message, true); paintLive(); }
}

/** What each device action says before it runs: the tester's own text for it
 * (the same one its window shows) and the label of the button that does it. */
const CONFIRMS = {
  memsize: {text: 'ui.mem.write_confirm', yes: 'tst.confirm_memsize'},
  flash: {text: 'ui.fw.confirm', yes: 'tst.confirm_flash'},
};

export const sheets = {
  // A part with units: which one was tested (or none in particular).
  'tst-unit': (sheet) => `<h2 class="h2">${esc(t('tst.unit_title'))}</h2><p class="sm mut">${esc(t('tst.unit_note', {name: sheet.name}))}</p>
    <div class="col" style="gap:6px">${sheet.units.map((u) => `<button type="button" class="pick" data-act="tst-unit-pick" data-v="${u.id}"><b>${esc(u.label)}</b> <span class="sm mut">${esc(t(`unit.status.${u.status}`))}</span></button>`).join('')}</div>
    <div class="row wrap end"><button type="button" class="btn quiet" data-act="tst-unit-pick" data-v="">${esc(t('tst.unit_none'))}</button><span class="grow"></span>
      <button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button></div>`,
  'tst-confirm': (sheet) => {
    const c = CONFIRMS[sheet.what] || CONFIRMS.memsize;
    return `<h2 class="h2">${esc(t('tst.confirm_title'))}</h2><p>${esc(tt(c.text))}</p>
      <div class="row wrap end"><button type="button" class="btn danger" data-act="tst-confirm-yes">${esc(t(c.yes))}</button><span class="grow"></span>
        <button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button></div>`;
  },
};

async function flashFirmware() {
  await runWrite(async () => {
    ts.busy = 'flash';
    ts.fw = null;
    paint();
    try { ts.fw = await call('firmware/flash', 'POST'); } finally { ts.busy = ''; refreshStatus(); }
  }, {lock: RUN, onError: (error) => toast(error.message, true)});
}

export function makeActions() {
  const quiet = (fn) => async (...args) => { await fn(...args); paint(); return false; };
  return {
    'tst-tab': quiet((v) => {
      if (ts.tab === v) ts.setupOpen = true;
      ts.tab = v;
      keep('tst-tab', v);
      if (v === 'history') loadHistory();
      if (v === 'component') loadRecent();
      if (v === 'settings') loadSettings();
    }),
    'tst-chip': quiet((v) => { ts.chip = ts.chips.find((c) => c.name === v) || null; ts.result = null; }),
    'tst-pins': quiet((v) => { ts.pins = Number(v); keep('tst-pins', ts.pins); if (ts.tab === 'identify') ts.chip = null; }),
    'tst-pins2': quiet((v) => { ts.pins2 = Number(v); }),
    'tst-device': quiet((v) => {
      const there = v === 't48' ? ts.status?.t48?.available : ts.status?.mega?.connected;
      if (!there) { toast(t('tst.dev_missing'), true); return; }
      ts.device = v;
      keep('tst-device', v);
    }),
    'tst-setup': quiet(() => { ts.setupOpen = true; }),
    'tst-info': quiet((v) => { if (ts.info.has(v)) ts.info.delete(v); else ts.info.add(v); }),
    'tst-test': quiet(() => ts.chip && run('test', 'test', {chip: ts.chip.name, device: ts.device})),
    'tst-identify': quiet(() => {
      const field = document.getElementById('tst-marking');
      if (field) ts.marking = field.value.trim();
      ts.chip = null;
      return run('identify', 'identify', {pins: ts.pins, marking: ts.marking, device: ts.device});
    }),
    'tst-component': quiet(() => run('component', 'component?identify_ic=1')),
    // Device actions that change something on the bench ask in the app first
    // (a sheet saying what will happen); only "tst-confirm-yes" does them.
    'tst-memsize': () => { state.sheet = {kind: 'tst-confirm', what: 'memsize'}; },
    'tst-flash': () => { state.sheet = {kind: 'tst-confirm', what: 'flash'}; },
    'tst-confirm-yes': async () => {
      const what = state.sheet?.kind === 'tst-confirm' ? state.sheet.what : '';
      state.sheet = null;
      hooks.render();
      if (ts.busy || !CONFIRMS[what]) return false;
      await (what === 'flash' ? flashFirmware() : run('identify', 'memory/size_test', {confirm: true}));
      paint();
      return false;
    },
    'tst-save': quiet(async () => {
      const target = targetPart();
      if (target) await saveResult(target.id, target.name, target.unit);
      else { chooseForSave(); hooks.render(); }
    }),
    'tst-unit-pick': async (v) => {
      const sheet = state.sheet?.kind === 'tst-unit' ? state.sheet : null;
      if (!sheet) return false;
      state.sheet = null;
      hooks.render();
      await saveResult(sheet.part, sheet.name, v ? Number(v) : null);
      paint();
      return false;
    },
    'tst-memdl': quiet(() => {
      const m = ts.result?.memory;
      if (!m?.data_b64) return;
      const url = URL.createObjectURL(new Blob([memBytes(m)], {type: 'application/octet-stream'}));
      const a = Object.assign(document.createElement('a'), {href: url, download: `${(m.name || 'eeprom').replace(/[^\w.-]+/g, '')}-${ts.result.id || 'dump'}.bin`});
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    }),
    'tst-cancel': quiet(cancel),
    'tst-open': quiet(async (v) => {
      try {
        const r = await call(`history/${Number(v)}`);
        if (r.kind === 'component') ts.tab = 'component';
        else { ts.tab = r.kind === 'test' ? 'test' : 'identify'; ts.setupOpen = false; }
        announced = Number(v); // opened from the history: not an arrival, no entrance
        show({...r, id: Number(v)});
        if (ts.tab === 'component') loadRecent();
      } catch (error) { toast(error.message, true); }
    }),
    'tst-comp-open': quiet(async (v) => {
      const r = ts.compRecent.find((x) => x.id === Number(v));
      if (r) show(r);
    }),
    'tst-live': quiet((v, el) => { keep('tst-live', el.checked ? '1' : '0'); }),
    'tst-rc1': quiet(async (v, el) => {
      try { ts.settings = await call('settings', 'PUT', {rc_pin1: el.checked}); } catch (error) { toast(error.message, true); }
    }),
    'tst-probe': quiet(() => runWrite(async () => {
      ts.busy = 'probe';
      ts.probe = null;
      paint();
      try { ts.probe = await call('probe', 'POST', {pins: ts.pins2}); } finally { ts.busy = ''; }
    }, {lock: RUN, onError: (error) => toast(error.message, true)})),
    'tst-reload': quiet(async () => {
      try {
        await call('chips/reload', 'POST');
        ts.chips = await call('chips');
        toast(t('tst.reloaded'));
      } catch (error) { toast(error.message, true); }
      refreshStatus();
    }),
  };
}

/* Typing in the chip search refreshes only the list (the field keeps focus);
 * Enter in the marking field identifies. Esc stops a run. */
document.addEventListener('input', (event) => {
  if (event.target.id === 'tst-marking') ts.marking = event.target.value;
  if (event.target.id !== 'tst-q') return;
  ts.q = event.target.value;
  const list = document.getElementById('tst-list');
  if (list) list.innerHTML = chipOptions();
});

window.addEventListener('keydown', (event) => {
  if (!document.getElementById('tst-root')) return;
  if (event.key === 'Enter' && event.target.id === 'tst-marking') {
    event.preventDefault();
    document.querySelector('[data-act="tst-identify"]')?.click();
  }
  if (event.key === 'Escape' && (ts.busy || ts.live)) {
    event.preventDefault();
    event.stopPropagation();
    cancel();
  }
}, true);

/* Status every 15 s while the screen is open (Mega plugged in or out). */
setInterval(() => { if (document.getElementById('tst-root') && !ts.live) refreshStatus(); }, 15000);
