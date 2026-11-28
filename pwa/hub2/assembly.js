/* The assembly from hlbb in a project (stage 12, ADR-033): the card section
 * and the build screen #/project/<id>/assembly, drawn by the hub in its own
 * look. Progress lives in the hub's database, so the computer and the phone
 * show the same checked steps.
 *
 * This module imports only core.js and i18n.js (no project modules), so it
 * can be imported from hub.js, projects.js and projwork.js without a cycle. */

import {backLink, esc, fold, getJson, guarded, hooks, icon, partChipLink, send, smooth, state, toast, loading} from './core.js';
import {number, t} from './i18n.js';
import {play} from './fx.js';
import {MENUS, menuTrigger} from './menu.js';

export const asm = {
  pid: null,
  data: null, // the current assembly view (null = none)
  list: [],
  error: '',
  loading: false,
  cursor: null, // the step the keyboard works on
  follow: true, // keep the current step in view
  svg: {id: null, text: ''},
  proposal: null,
  fresh: null, // the step just ticked: its box plays once after the next redraw
};

const BAND = {
  czarny: '#111', brazowy: '#7a4a1e', czerwony: '#d42a2a', pomaranczowy: '#f08a1c', zolty: '#f2d21b',
  zielony: '#2c9a3c', niebieski: '#2a5bd4', fioletowy: '#8a3cc8', szary: '#8a8a8a', bialy: '#f4f4f4',
  zloty: '#c9a227', srebrny: '#c0c0c0',
};

export async function loadAssembly(pid) {
  asm.loading = true;
  try {
    const out = await getJson(`/api/hub/projects/${pid}/assembly`);
    if (asm.pid !== pid) { asm.cursor = null; asm.proposal = null; }
    asm.pid = pid;
    asm.data = out.assembly;
    asm.list = out.assemblies || [];
    asm.error = '';
    await loadSvg();
  } catch (error) {
    asm.pid = pid;
    asm.data = null;
    asm.error = error.message;
  } finally {
    asm.loading = false;
  }
  hooks.render();
}

/* The bare breadboard picture with data-hl marks (project file kind
 * assembly-svg). Scripts and event attributes are dropped before it is shown. */
async function loadSvg() {
  const id = asm.data?.svg_file_id || null;
  if (!id) { asm.svg = {id: null, text: ''}; return; }
  if (asm.svg.id === id) return;
  try {
    const response = await fetch(`/api/hub/projects/files/${id}?inline=true`, {cache: 'no-cache'});
    const doc = new DOMParser().parseFromString(await response.text(), 'image/svg+xml');
    const root = doc.documentElement;
    if (!root || root.nodeName !== 'svg') throw new Error('not svg');
    root.querySelectorAll('script, foreignObject').forEach((el) => el.remove());
    root.querySelectorAll('*').forEach((el) => {
      for (const attr of [...el.attributes]) if (/^on/i.test(attr.name)) el.removeAttribute(attr.name);
    });
    root.removeAttribute('width');
    root.removeAttribute('height');
    asm.svg = {id, text: new XMLSerializer().serializeToString(root)};
  } catch {
    asm.svg = {id, text: ''};
  }
}

function step(id) {
  return asm.data?.steps.find((s) => s.id === id);
}

function cursorStep() {
  const d = asm.data;
  if (!d) return null;
  return step(asm.cursor) || step(d.next) || d.steps[d.steps.length - 1];
}

function progressBar(d) {
  const pct = d.progress.total ? Math.round((d.progress.done / d.progress.total) * 100) : 0;
  return `<div class="meter"><b style="width:${pct}%"></b></div>`;
}

/* --- the card section: "Breadboard (hlbb)" (ADR-035) ------------------------- */

// The folder picker only makes sense with a mouse (a phone has no folders).
const DESKTOP = typeof matchMedia === 'function' && matchMedia('(pointer: fine)').matches;

function fileUrl(f, inline = true) {
  return `/api/hub/projects/files/${f.id}${inline ? '?inline=true' : ''}`;
}

/* hlbb's output on the project card, first in the right column: one button
 * takes the whole out/ folder; the drawing, the wiring, montaz.html and the
 * assembly progress are shown from it. */
/** A finished PCB with an assembly map and no breadboard is "PCB assembly", not "Breadboard". */
export function hlbbTitleKey(p) {
  const h = p.hlbb || {};
  return h.map && !h.drawing ? 'hlbb.title_pcb' : 'hlbb.title';
}

export function hlbbSection(p) {
  if (asm.pid !== p.id && !asm.loading) loadAssembly(p.id);
  const d = asm.pid === p.id ? asm.data : null;
  const h = p.hlbb || {files: []};
  const load = `<label class="btn">${icon('file')}${esc(t('hlbb.load'))}<input type="file" multiple data-upload="hlbb-files" data-v="${p.id}" hidden></label>`;
  const folder = DESKTOP ? `<label class="btn">${icon('folder')}${esc(t('hlbb.folder'))}<input type="file" multiple webkitdirectory data-upload="hlbb-files" data-v="${p.id}" hidden></label>` : '';
  const head = `<div class="row"><span class="lbl grow">${esc(t(hlbbTitleKey(p)))}</span>
      ${d?.revision_letter ? `<span class="chip no">${esc(t('asm.rev', {letter: d.revision_letter}))}</span>` : ''}</div>`;
  if (!h.files.length && !d) {
    return `<section class="card col hlbb" style="gap:10px">${head}
      <p class="sm mut">${esc(t('hlbb.empty'))}</p><div class="row wrap">${load}${folder}</div></section>`;
  }
  const isCover = h.drawing && p.cover === `file:${h.drawing.id}`;
  // "Use as the cover" is an icon on the drawing itself (the picture is what it acts on).
  const pic = h.drawing ? `<div class="pframe"><a class="hlbb-pic" href="${fileUrl(h.drawing)}" target="_blank" rel="noopener" title="${esc(t('hlbb.open_full'))}">
      <img src="${fileUrl(h.drawing)}" alt="${esc(h.drawing.name)}" loading="lazy"></a>
      ${isCover ? '' : `<span class="ptools"><button type="button" class="btn icon onphoto" data-act="cover-set" data-v="file:${h.drawing.id}" aria-label="${esc(t('cover.use_drawing'))}" data-tip="${esc(t('cover.use_drawing'))}">${icon('image')}</button></span>`}</div>` : '';
  const map = h.map ? `<div class="col" style="gap:6px"><a class="btn" href="${fileUrl(h.map)}" target="_blank" rel="noopener" style="align-self:flex-start">${icon('next')}${esc(t('hlbb.map_open'))}</a>
      <span class="sm mut">${esc(t('hlbb.map_hint', {name: h.map.name}))}</span></div>` : '';
  const links = [
    h.wiring ? `<a class="btn" href="${fileUrl(h.wiring)}" target="_blank" rel="noopener">${icon('link')}${esc(t('hlbb.wiring'))}</a>` : '',
    h.montaz ? `<a class="btn" href="${fileUrl(h.montaz)}" target="_blank" rel="noopener">${icon('file')}${esc(t('hlbb.montaz'))}</a>` : '',
    isCover ? `<span class="chip no">${icon('image')}${esc(t('cover.is_cover'))}</span>` : '',
  ].join('');
  const assembly = d ? `<b>${esc(d.title)}</b>
    <div class="row" style="gap:10px"><b>${number(d.progress.done)} / ${number(d.progress.total)}</b><span class="sm mut">${esc(t('asm.steps_done'))}</span></div>
    ${progressBar(d)}
    <div class="row wrap">
      <a class="btn" href="#/project/${p.id}/assembly">${icon('next')}${esc(t(d.progress.done ? 'asm.continue' : 'asm.open'))}</a>
      ${d.missing_lines ? `<button class="btn" data-act="asm-parts" data-v="${d.id}">${icon('cart')}${esc(t('asm.parts_n', {n: d.missing_lines}))}</button>` : ''}</div>`
    : h.map ? '' : `<p class="sm mut">${esc(t('hlbb.no_assembly'))}</p>`;
  const files = h.files.length ? `<details><summary class="sm mut">${esc(t('hlbb.files', {n: h.files.length}))}</summary>
      <div class="col" style="gap:4px;margin-top:6px">${h.files.map((f) => `<div class="row sm" style="gap:8px"><span class="chip no">${esc(t(`pw.kind.${f.kind}`))}</span>
        <a class="grow" href="${fileUrl(f, false)}">${esc(f.name)}</a></div>`).join('')}</div></details>` : '';
  return `<section class="card col hlbb" style="gap:10px">${head}
    ${pic}${map}${links ? `<div class="row wrap">${links}</div>` : ''}
    ${assembly}
    <div class="row wrap">${load}${folder}</div>
    <p class="sm mut">${esc(t('hlbb.reload_hint'))}</p>
    ${files}</section>`;
}

// Kept for older imports: the card section is the hlbb card now.
export const assemblySection = hlbbSection;

/* What one "Load from hlbb" did, in one line. */
function hlbbSummary(report) {
  const ok = report.filter((r) => !['skipped', 'failed'].includes(r.action));
  const count = (pred) => ok.filter(pred).length;
  const parts = [];
  const asmRow = ok.find((r) => r.kind === 'assembly');
  if (asmRow) parts.push(t(`hlbb.sum_assembly_${asmRow.action}`));
  const drawings = count((r) => r.kind === 'drawing');
  if (drawings) parts.push(t('hlbb.sum_drawings', {n: drawings}));
  if (count((r) => r.kind === 'assembly-svg')) parts.push(t('hlbb.sum_svg'));
  if (count((r) => r.kind === 'circuit')) parts.push(t('hlbb.sum_circuit'));
  const kicad = count((r) => ['schematic', 'pcb', 'gerbers', 'bom', '3d'].includes(r.kind));
  if (kicad) parts.push(t('hlbb.sum_kicad', {n: kicad}));
  const other = count((r) => r.kind === 'other');
  if (other) parts.push(t('hlbb.sum_other', {n: other}));
  const skipped = report.filter((r) => r.action === 'skipped').length;
  if (skipped) parts.push(t('hlbb.sum_skipped', {n: skipped}));
  const failed = report.filter((r) => r.action === 'failed').map((r) => t('hlbb.sum_failed', {name: r.name, error: r.error || ''}));
  return {text: `${t('hlbb.sum_head')} ${[...parts, ...failed].join(', ') || t('hlbb.sum_nothing')}`, error: failed.length > 0};
}

async function loadHlbb(pid, files) {
  const form = new FormData();
  // The folder picker gives "out/x.png": the hub skips hidden and __pycache__ paths.
  for (const f of files) form.append('files', f, f.webkitRelativePath || f.name);
  const out = await guarded(() => send('POST', `/api/hub/projects/${pid}/hlbb`, form));
  if (!out) return;
  if (hooks.projectChanged) hooks.projectChanged(out);
  const sum = hlbbSummary(out.report || []);
  asm.svg = {id: null, text: ''};
  if (out.assembly) {
    asm.pid = pid;
    asm.data = out.assembly;
    asm.cursor = null;
    asm.proposal = out.proposal;
    await loadSvg();
    if (out.upload && !out.upload.same && (out.proposal || []).some((l) => l.on_list == null)) {
      state.sheet = {kind: 'asm-parts', id: out.assembly.id};
    }
  } else {
    await loadAssembly(pid);
  }
  toast(sum.text, sum.error);
}

/* --- the build screen -------------------------------------------------------- */

function bands(part) {
  if (!part?.bands?.length) return '';
  const stripes = part.bands.map((b) => `<i title="${esc(b)}" style="background:${BAND[fold(b)] || 'transparent'}"></i>`).join('');
  return `<span class="bands" title="${esc(part.bands.join(' - '))}">${stripes}</span>`;
}

function partInfo(ref) {
  const part = asm.data.parts[ref];
  if (!part) return '';
  const where = part.places.map((pl) => partChipLink(pl, `${pl.labels[0] ? `<span class="chip pt">${esc(pl.labels[0])}</span>` : ''}${pl.boxes[0] ? `<span class="chip no">${esc(pl.boxes[0])}</span>` : ''}`)).join('');
  const mark = part.state === 'have' ? 'q-x' : part.state === 'missing' ? 'q-0' : 'q-h';
  return `<div class="row wrap asm-part" style="gap:6px"><b>${esc(ref)}</b><span>${esc(part.wanted)}</span>${bands(part)}
    <span class="chip ${mark}">${esc(t(`proj.state.${part.state}`))}</span>${where}</div>`;
}

function stepRow(s, current) {
  const box = `<button class="asm-box${s.done ? ' on' : ''}" data-act="asm-toggle" data-v="${esc(s.id)}" aria-pressed="${s.done}" aria-label="${esc(t(s.done ? 'asm.uncheck' : 'asm.check'))}">${s.done ? icon('check') : ''}</button>`;
  const head = `<div class="row" style="gap:10px">${box}
      <button class="asm-head grow" data-act="asm-go" data-v="${esc(s.id)}"><span class="mut sm">${number(s.n)}.</span> <b>${esc(s.title || s.text)}</b></button></div>`;
  if (!current) return `<div class="asm-step${s.done ? ' ok' : ''}" id="asm-${esc(s.id)}">${head}</div>`;
  return `<div class="asm-step cur${s.done ? ' ok' : ''}" id="asm-${esc(s.id)}">${head}
    <div class="col" style="gap:8px;padding-left:46px">
      ${s.text ? `<p class="asm-text">${esc(s.text)}</p>` : ''}
      ${s.details.length ? `<ul class="sm">${s.details.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
      ${s.refs.map(partInfo).join('')}
      <div class="row wrap" style="gap:8px">
        <button class="btn pri big" data-act="asm-done-next">${icon('check')}${esc(t(s.done ? 'asm.next' : 'asm.done_next'))}</button>
        <button class="btn" data-act="asm-move" data-v="-1">${icon('back')}${esc(t('asm.prev'))}</button></div>
      <span class="sm mut">${esc(t('asm.keys'))}</span></div></div>`;
}

function picture(cur) {
  if (!asm.svg.text) return '';
  const marks = (cur?.hl || []).map((h) => `#asm-svg [data-hl~="${CSS.escape(h)}"]`).join(',');
  const inner = marks ? marks.split(',').map((m) => `${m}, ${m} *`).join(',') : '';
  const style = marks ? `<style>${inner}{stroke:var(--verm) !important;stroke-width:3px;filter:drop-shadow(0 0 3px var(--verm))}</style>` : '';
  return `<section class="card asm-pic" id="asm-svg">${style}${asm.svg.text}</section>`;
}

/** The assembly's rare actions: both pick a file, so each clicks a hidden input
 * the screen keeps outside the menu (the menu closes before a file is chosen). */
MENUS['asm-more'] = () => ({title: t('menu.more_asm'), items: [
  {act: 'asm-pick-json', label: t('asm.upload_new'), icon: 'file'},
  {act: 'asm-pick-svg', label: t(asm.svg.text ? 'asm.svg_replace' : 'asm.svg_add'), icon: 'image'},
]});

export function assemblyView(pid) {
  if (asm.pid !== pid || (!asm.data && !asm.error && asm.loading)) {
    if (!asm.loading) loadAssembly(pid);
    return `${loading()}`;
  }
  const crumb = `<nav class="crumb">${backLink(`#/project/${pid}`)}<a href="#/projects">${esc(t('nav.projects'))}</a> › <a href="#/project/${pid}">${esc(asm.data?.project?.ref || `PR${pid}`)} ${esc(asm.data?.project?.name || '')}</a> › <span>${esc(t('asm.title'))}</span></nav>`;
  if (asm.error) return `${crumb}<div class="empty">${esc(asm.error)}</div>`;
  const d = asm.data;
  const upload = (key) => `<label class="btn pri">${icon('file')}${esc(t(key))}<input type="file" accept=".json,application/json" data-upload="asm-upload" data-v="${pid}" hidden></label>`;
  if (!d) {
    return `${crumb}<div class="empty col" style="gap:12px">${esc(t('asm.none'))}<div>${upload('asm.upload')}</div></div>`;
  }
  const cur = cursorStep();
  if (asm.fresh) {
    // The step just ticked: its box colours in and the mark appears, once, after this redraw
    // (every redraw rebuilds all the boxes; only that one plays).
    const id = asm.fresh;
    asm.fresh = null;
    queueMicrotask(() => play(document.getElementById(`asm-${id}`)?.querySelector('.asm-box'), 'fx-tick', {ms: 400}));
  }
  const groups = d.groups.map((g) => {
    const steps = g.steps.map(step);
    const done = steps.filter((s) => s.done).length;
    return `<section class="col asm-group" style="gap:6px"><div class="row"><span class="lbl grow">${esc(t(`asm.group.${g.group}`))}</span>
        <span class="sm mut">${number(done)} / ${number(steps.length)}</span></div>
      ${steps.map((s) => stepRow(s, s === cur)).join('')}</section>`;
  }).join('');
  const finished = d.progress.total && d.progress.done === d.progress.total;
  return `${crumb}
    <div class="row wrap" style="justify-content:space-between;gap:16px;align-items:flex-start">
      <div class="col" style="gap:6px"><span class="lbl">${esc(t('asm.title'))}${d.revision_letter ? ` · ${esc(t('asm.rev', {letter: d.revision_letter}))}` : ''}</span>
        <h1 class="h1">${esc(d.title)}</h1>${d.board ? `<span class="mut">${esc(d.board)}</span>` : ''}</div>
      <div class="row wrap">
        <button class="btn" data-act="asm-follow" aria-pressed="${asm.follow}">${icon('next')}${esc(t('asm.follow'))}</button>
        ${d.missing_lines ? `<button class="btn" data-act="asm-parts" data-v="${d.id}">${icon('cart')}${esc(t('asm.parts_n', {n: d.missing_lines}))}</button>` : ''}
        ${menuTrigger('asm-more', String(pid), {tip: t('menu.more_asm')})}
        <input type="file" id="asm-file-json" accept=".json,application/json" data-upload="asm-upload" data-v="${pid}" hidden>
        <input type="file" id="asm-file-svg" accept=".svg,image/svg+xml" data-upload="asm-svg" data-v="${pid}" hidden></div></div>
    <div class="card col asm-top" style="gap:8px"><div class="row" style="gap:10px"><b class="big">${number(d.progress.done)} / ${number(d.progress.total)}</b>
      <span class="sm mut grow">${esc(t('asm.steps_done'))}</span>${finished ? `<span class="chip q-x">${esc(t('asm.finished'))}</span>` : ''}</div>${progressBar(d)}</div>
    ${d.notes ? `<p class="sm mut">${esc(d.notes)}</p>` : ''}
    ${asm.svg.text ? '' : `<p class="sm mut">${esc(t('asm.svg_hint'))}</p>`}
    <div class="asm">${picture(cur)}<div class="col" style="gap:16px">${groups}</div></div>`;
}

/* --- actions ---------------------------------------------------------------- */

function scrollToCursor() {
  if (!asm.follow) return;
  setTimeout(() => document.getElementById(`asm-${cursorStep()?.id}`)?.scrollIntoView({block: 'center', behavior: smooth()}), 0);
}

function move(delta) {
  const d = asm.data;
  if (!d) return;
  const ids = d.steps.map((s) => s.id);
  const i = ids.indexOf(cursorStep()?.id);
  asm.cursor = ids[Math.max(0, Math.min(ids.length - 1, i + delta))];
  scrollToCursor();
}

async function setDone(id, done) {
  const out = await guarded(() => send('POST', `/api/hub/projects/assembly/${asm.data.id}/steps/${encodeURIComponent(id)}`, {done}));
  if (!out) return false;
  asm.data = out.assembly;
  asm.fresh = done ? id : null;
  if (out.first) {
    const letter = out.revision_event?.revision?.letter;
    const parts = [letter ? t('asm.started_rev', {letter}) : t('asm.started')];
    if (out.state_changed) parts.push(t('asm.state_building'));
    if (out.revision_event?.tag_error) parts.push(out.revision_event.tag_error);
    toast(parts.join(' '), Boolean(out.revision_event?.tag_error));
  }
  return true;
}

async function doneNext() {
  const cur = cursorStep();
  if (!cur) return;
  if (!cur.done && !(await setDone(cur.id, true))) return;
  const ids = asm.data.steps.map((s) => s.id);
  const after = asm.data.steps.slice(ids.indexOf(cur.id) + 1).find((s) => !s.done);
  asm.cursor = after ? after.id : asm.data.next || cur.id;
  if (!asm.data.next) toast(t('asm.all_done'));
  scrollToCursor();
}

/** Show what an upload did; offer the parts that are not on the list yet. */
export function afterImport(out) {
  if (!out?.assembly) return;
  asm.pid = out.assembly.project.id;
  asm.data = out.assembly;
  asm.cursor = null;
  asm.svg = {id: null, text: ''};
  loadSvg().then(() => hooks.render());
  const u = out.upload;
  toast(u.same ? t('asm.same') : u.replaced ? t('asm.replaced', {carried: u.carried, fresh: u.new_steps}) : t('asm.uploaded', {n: out.assembly.progress.total}));
  asm.proposal = out.proposal;
  if ((out.proposal || []).some((l) => l.on_list == null)) state.sheet = {kind: 'asm-parts', id: out.assembly.id};
}

/** Space / Enter = done + next, arrows = previous / next. True when handled. */
export function assemblyKey(event) {
  if (state.sheet || event.target.closest?.('input, textarea, select, button, a')) {
    if (!(event.key === ' ' && event.target.closest?.('.asm-box, .asm-head'))) return false;
  }
  if (event.key === ' ' || event.key === 'Enter') { event.preventDefault(); doneNext().then(() => hooks.render()); return true; }
  if (event.key === 'ArrowRight') { event.preventDefault(); move(1); return true; }
  if (event.key === 'ArrowLeft') { event.preventDefault(); move(-1); return true; }
  return false;
}

export function makeActions() {
  return {
    'asm-toggle': async (v) => {
      const s = step(v);
      if (s) await setDone(v, !s.done);
    },
    'asm-go': (v) => { asm.cursor = v; },
    'asm-done-next': async () => { await doneNext(); },
    'asm-move': (v) => { move(Number(v)); },
    'asm-follow': () => { asm.follow = !asm.follow; scrollToCursor(); },
    // The menu closes before a file is chosen: the inputs stay in the screen, outside it.
    'asm-pick-json': () => { document.getElementById('asm-file-json')?.click(); return false; },
    'asm-pick-svg': () => { document.getElementById('asm-file-svg')?.click(); return false; },
    'asm-parts': async (v) => {
      const out = await guarded(() => getJson(`/api/hub/projects/assembly/${v}/parts`));
      if (!out) return;
      asm.proposal = out.proposal;
      state.sheet = {kind: 'asm-parts', id: Number(v)};
    },
  };
}

/* --- the parts sheet ("add these as project lines?") ---------------------------- */

function proposalRow(line) {
  const where = line.places.slice(0, 2).map((pl) => `<span class="chip no">#${pl.id}</span>${pl.labels[0] ? `<span class="chip pt">${esc(pl.labels[0])}</span>` : ''}`).join(' ');
  const choose = !line.places.length && line.candidates.length
    ? `<select class="inp" name="choice:${esc(line.key)}" aria-label="${esc(t('asm.no_pick'))}"><option value="">${esc(t('asm.no_pick'))}</option>
      ${line.candidates.map((c) => `<option value="${c.id}">#${c.id} ${esc(c.name)}${c.labels[0] ? ` (${esc(c.labels[0])})` : ''}</option>`).join('')}</select>` : '';
  const status = line.status === 'to_buy' ? `<span class="chip q-0">${icon('cart')}${esc(t('proj.to_buy'))}</span>` : '';
  return `<label class="row wrap asm-prop" style="gap:8px"><input type="checkbox" name="key" value="${esc(line.key)}" checked>
      <b>${esc(line.wanted)}</b><span class="mut">× ${number(line.qty)} · ${esc(line.refs.join(', '))}</span>
      <span class="chip ${line.state === 'have' ? 'q-x' : line.state === 'missing' ? 'q-0' : 'q-h'}">${esc(t(`proj.state.${line.state}`))}</span>${where}${status}${choose}</label>`;
}

export const sheets = {
  'asm-parts': () => {
    const lines = asm.proposal || [];
    const fresh = lines.filter((l) => l.on_list == null);
    const known = lines.filter((l) => l.on_list != null);
    return `<h2 class="h2">${esc(t('asm.parts_title'))}</h2>
      <p class="sm mut">${esc(t('asm.parts_body'))}</p>
      <form class="col form" data-form="asm-parts" style="gap:8px">
        ${fresh.length ? fresh.map(proposalRow).join('') : `<p>${esc(t('asm.parts_none'))}</p>`}
        ${known.length ? `<p class="sm mut">${esc(t('asm.parts_known', {n: known.length}))}</p>` : ''}
        <div class="row wrap end"><span class="grow"></span><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('pw.later'))}</button>
          ${fresh.length ? `<button class="btn pri" type="submit">${icon('plus')}${esc(t('asm.parts_add'))}</button>` : ''}</div></form>`;
  },
};

export const forms = {
  'asm-parts': async (data, sheet) => {
    const keys = data.getAll('key');
    const choices = {};
    for (const [name, value] of data.entries()) {
      if (name.startsWith('choice:') && value) choices[name.slice(7)] = Number(value);
    }
    const out = await guarded(() => send('POST', `/api/hub/projects/assembly/${sheet.id}/parts`, {keys, choices}));
    if (!out) return;
    toast(t('asm.parts_added', {n: out.added}));
    asm.proposal = out.proposal;
    state.sheet = null;
    if (hooks.projectChanged) hooks.projectChanged(out.project);
    await loadAssembly(asm.pid);
  },
};

export const uploads = {
  'hlbb-files': async (file, el, files) => {
    await loadHlbb(Number(el.dataset.v), files ? [...files] : [file]);
  },
  'asm-upload': async (file, el) => {
    const pid = Number(el.dataset.v);
    const form = new FormData();
    form.append('file', file, file.name || 'assembly.json');
    const out = await guarded(() => send('POST', `/api/hub/projects/${pid}/assembly`, form));
    if (!out) return;
    if (hooks.projectChanged) hooks.projectChanged(out.project);
    afterImport(out);
  },
  'asm-svg': async (file, el) => {
    const pid = Number(el.dataset.v);
    const form = new FormData();
    form.append('file', file, file.name || 'breadboard-bare.svg');
    form.append('kind', 'assembly-svg');
    if (asm.data?.revision_id) form.append('revision_id', String(asm.data.revision_id));
    const out = await guarded(() => send('POST', `/api/hub/projects/${pid}/files`, form), t('pw.uploaded'));
    if (!out) return;
    if (hooks.projectChanged) hooks.projectChanged(out);
    await loadAssembly(pid);
  },
};
