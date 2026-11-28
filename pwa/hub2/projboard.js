/* The project page as a board (owner, 2026-11-21): one box per job — parts,
 * build, files, revisions, photos, links, notes — instead of a long parts
 * list with everything else squeezed into a narrow side column.
 *
 * Boxes fold, move (drag the handle, or arrow keys on it) between three
 * zones — a full-width band and two equal columns — and a folded box keeps a
 * one-line summary in its header, so "fold all" turns the page into an
 * overview. The layout is one per browser (localStorage), shared by all
 * projects. The classic page stays in projects.js; a switch picks the view. */

import {backLink, esc, hooks, icon, secHead, state, toast} from './core.js';
import {animateNext, flip} from './fx.js';
import {blogItem} from './blog.js';
import {MENUS, menuTrigger} from './menu.js';
import {number, t} from './i18n.js';
import {asm, hlbbSection, hlbbTitleKey} from './assembly.js';
import {coverButton, filesSection, linksSection, photosSection, revisionsSection} from './projwork.js';
import {lineAddForm, lineRow} from './projects.js';
import {projectBlock} from './pbox.js';

const LAYOUT_KEY = 'hub.project.layout';
const BOARD_KEY = 'hub.project.board';
const BOXES = ['parts', 'build', 'files', 'revs', 'photos', 'links', 'notes'];
const ZONES = ['top', 'a', 'b'];
const DEFAULT_ZONES = {top: [], a: ['parts', 'notes', 'links'], b: ['build', 'files', 'revs', 'photos']};
const STATES = ['idea', 'building', 'works', 'shelved'];

/** Which project page the owner wants: 'board' (new) or 'classic'. */
export function projectLayout() {
  try { return localStorage.getItem(LAYOUT_KEY) === 'classic' ? 'classic' : 'board'; } catch { return 'board'; }
}

/** The switch between the two pages; both pages show it. */
export function layoutSwitch() {
  const now = projectLayout();
  const one = (v) => `<button data-act="proj-layout" data-v="${v}" class="${now === v ? 'on' : ''}" aria-pressed="${now === v}">${esc(t(`pb.${v}`))}</button>`;
  return `<div class="seg" role="group" aria-label="${esc(t('pb.layout'))}">${one('board')}${one('classic')}</div>`;
}

/** The "Edit" button of the title row (name, goal, notes): the one place for it. */
export const projEditButton = () => `<button type="button" class="btn" data-act="proj-edit">${icon('edit')}${esc(t('proj.edit'))}</button>`;

/** The "⋯" of the project page (both layouts): see MENUS['project-more']. */
export const projMoreButton = () => menuTrigger('project-more', '', {tip: t('proj.more')});

/** The project's less frequent actions. "Arrange blocks" and "Restore block layout"
 * belong to the board layout only; "Delete project…" opens the type-the-name sheet. */
MENUS['project-more'] = () => {
  const board = projectLayout() === 'board';
  return {title: t('menu.more_project'), items: [
    {act: 'proj-recheck', label: t('proj.recheck'), icon: 'recycle'},
    {act: 'pbox-for-project', label: t('pbox.menu_mark'), icon: 'box'},
    {act: 'pw-draft', label: t('pw.draft'), icon: 'spark'},
    blogItem('project', hooks.route?.()?.id),
    {note: t('pw.draft_hint')},
    {act: 'pb-arrange', label: t('pb.arrange'), icon: 'sort', hidden: !board},
    {act: 'pb-reset', label: t('pb.reset'), icon: 'undo', hidden: !board},
    {sep: true, act: 'proj-delete', label: t('proj.delete'), icon: 'trash', danger: true, arm: 'word'},
  ]};
};

function prefs() {
  let raw = {};
  try { raw = JSON.parse(localStorage.getItem(BOARD_KEY) || '{}') || {}; } catch { /* a broken entry: defaults */ }
  const seen = new Set();
  const zones = {};
  for (const z of ZONES) {
    const saved = Array.isArray(raw.zones?.[z]) ? raw.zones[z] : null;
    zones[z] = (saved || []).filter((k) => BOXES.includes(k) && !seen.has(k) && seen.add(k));
  }
  // A box the saved layout does not know (new since then) goes to its default place.
  for (const z of ZONES) for (const k of DEFAULT_ZONES[z]) if (!seen.has(k)) { zones[z].push(k); seen.add(k); }
  return {
    zones,
    folded: (Array.isArray(raw.folded) ? raw.folded : []).filter((k) => BOXES.includes(k)),
    parts: raw.parts === 'all' ? 'all' : 'open',
  };
}

function save(p) {
  try { localStorage.setItem(BOARD_KEY, JSON.stringify(p)); } catch { /* private mode: not remembered */ }
}

/* --- the boxes ------------------------------------------------------------ */

const lineIsOpen = (l) => l.status !== 'skip' && l.status !== 'substitute' && l.availability.state !== 'have';

function partsMeter(s) {
  const mid = (s.partly || 0) + (s.maybe || 0);
  const rest = Math.max(0, s.lines - s.have - mid);
  const part = (n, cls) => (n ? `<b class="${cls}" style="flex-grow:${n}"></b>` : '');
  const key = (n, mark, label) => (n ? `<span class="row" style="gap:6px">${mark}<b class="d">${number(n)}</b><span class="mut">${esc(label)}</span></span>` : '');
  return `<div class="pmeter" role="img" aria-label="${esc(`${s.have} / ${s.lines} ${t('proj.on_hand')}`)}">${part(s.have, 'have')}${part(mid, 'mid')}${part(rest, 'rest')}</div>
    <div class="row wrap sm" style="gap:6px 16px">
      ${key(s.have, '<span class="dia t"></span>', t('proj.state.have'))}
      ${key(s.partly, '<span class="dia"></span>', t('proj.state.partly'))}
      ${key(s.maybe, '<span class="dia o"></span>', t('proj.state.maybe'))}
      ${key(s.missing, '<span class="dia o grey"></span>', t('proj.state.missing'))}</div>`;
}

function partsBox(p, pr) {
  const open = p.items.filter(lineIsOpen);
  const shown = pr.parts === 'all' ? p.items : open;
  const tab = (v, n) => `<button data-act="pb-parts" data-v="${v}" class="${pr.parts === v ? 'on' : ''}" aria-pressed="${pr.parts === v}">${esc(t(`pb.parts_${v}`))} <span class="mut">${number(n)}</span></button>`;
  const list = shown.length ? shown.map(lineRow).join('')
    : `<div class="empty">${esc(t(p.items.length ? 'pb.all_have' : 'proj.empty_list'))}</div>`;
  return {
    title: t('proj.list'),
    sum: `${number(p.summary.have)} / ${number(p.summary.lines)} ${t('proj.on_hand')}${open.length ? ` · ${t('pb.n_open', {n: open.length})}` : ''}`,
    body: `${projectBlock(p)}${p.items.length ? partsMeter(p.summary) : ''}
      <div class="row wrap" style="justify-content:space-between;gap:8px">
        <div class="seg">${tab('open', open.length)}${tab('all', p.items.length)}</div>
        <a class="linkish" href="#/shopping">${esc(t('proj.shopping'))}${icon('next')}</a></div>
      <div class="col plist" style="gap:8px">${list}</div>
      ${lineAddForm(p, {cls: 'row wrap padd', style: 'gap:8px', basis: 200})}`,
  };
}

function boxes(p, pr) {
  const d = asm.pid === p.id ? asm.data : null;
  const revs = p.revisions || [];
  const last = revs[revs.length - 1];
  const count = (list) => ((list || []).length ? number(list.length) : '');
  const notes = (p.notes || '').trim();
  return {
    parts: partsBox(p, pr),
    build: {
      title: t(hlbbTitleKey(p)),
      sum: d ? `${number(d.progress.done)} / ${number(d.progress.total)} ${t('asm.steps_done')}` : p.hlbb?.map ? p.hlbb.map.name : '',
      body: hlbbSection(p),
    },
    files: {title: t('pw.files'), sum: count(p.files), body: filesSection(p)},
    revs: {title: t('pw.revisions'), sum: last ? `${last.letter} · ${t(`pw.rev.${last.reason}`)}` : '', body: revisionsSection(p)},
    photos: {title: t('pw.photos'), sum: count(p.photos), body: photosSection(p)},
    links: {title: t('pw.links'), sum: count(p.links), body: linksSection(p)},
    notes: {
      title: t('card.notes'),
      sum: notes.split('\n')[0],
      body: notes ? `<p class="notes">${esc(notes)}</p>` : `<p class="sm mut">${esc(t('pb.no_notes'))}</p>`,
    },
  };
}

const HANDLE = '<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><path d="M3 5h14M3 10h14M3 15h14" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>';
const WIDEN = '<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><path d="M2 10h16M6 6l-4 4 4 4M14 6l4 4-4 4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';

function boxHtml(key, box, folded, wide, arranging) {
  const widen = t(wide ? 'pb.narrow' : 'pb.wide');
  // The handle and "Full width" exist only in "Arrange blocks" mode (menu of the project).
  const tools = arranging
    ? `<button type="button" class="dragh pbwide${wide ? ' on' : ''}" data-act="pb-wide" data-v="${key}" aria-pressed="${wide}" aria-label="${esc(widen)}" data-tip="${esc(widen)}">${WIDEN}</button>
      <button type="button" class="dragh" data-pdrag="${key}" aria-label="${esc(t('pb.drag'))}" data-tip="${esc(t('pb.drag'))}">${HANDLE}</button>` : '';
  return `<section class="card col pbox${folded ? ' folded' : ''}" data-pbox="${key}" data-fx="pbox-${key}">
    ${secHead({id: key, act: 'pb-fold', v: key, title: esc(box.title), open: !folded, cls: 'pbhead', status: box.sum ? `<span class="psum sm">${esc(box.sum)}</span>` : '', tools})}
    <div class="col pbody" id="sec-${key}">${box.body}</div></section>`;
}

export function boardView(p) {
  const pr = prefs();
  const all = boxes(p, pr);
  const seg = STATES.map((st) => `<button data-act="proj-state" data-v="${st}" class="${p.state === st ? 'on' : ''}">${esc(t(`proj.st.${st}`))}</button>`).join('');
  const arranging = state.pbArrange;
  const zone = (z) => `<div class="pzone pz-${z}" data-pzone="${z}" data-hint="${esc(t('pb.drop_top'))}">${pr.zones[z].map((k) => boxHtml(k, all[k], pr.folded.includes(k), z === 'top', arranging)).join('')}</div>`;
  const allFolded = pr.folded.length === BOXES.length;
  return `<nav class="crumb">${backLink('#/projects')}<a href="#/projects">${esc(t('nav.projects'))}</a> › <span>${esc(p.ref)} ${esc(p.name)}</span></nav>
    <header class="phead">
      ${coverButton(p)}
      <div class="col grow" style="gap:6px"><div class="row wrap"><span class="lbl">${esc(p.ref)}</span>
          ${p.ready ? `<span class="chip q-x">${esc(t('proj.ready'))}</span>` : ''}</div>
        <div class="row wrap" style="gap:12px"><h1 class="h1">${esc(p.name)}</h1>${projEditButton()}</div>${p.goal ? `<p class="mut pgoal">${esc(p.goal)}</p>` : ''}</div>
      <div class="seg">${seg}</div></header>
    <div class="row wrap ptools">
      <a class="btn pri" href="#/project/${p.id}/pick">${icon('check')}${esc(t('pick.open'))}</a>
      ${projMoreButton()}
      <span class="grow"></span>
      <button class="btn" data-act="pb-fold-all" aria-pressed="${allFolded}">${esc(t('pb.fold_all'))}</button>
      ${layoutSwitch()}</div>
    ${arranging ? `<div class="arrangebar pbarrange" role="status"><span class="grow">${esc(t('pb.arrange_bar'))}</span><button type="button" class="btn" data-act="pb-arrange">${esc(t('pb.arrange_done'))}</button></div>` : ''}
    <div class="pboard">${ZONES.map(zone).join('')}</div>`;
}

/* --- actions --------------------------------------------------------------- */

function place(key, to, first = false) {
  const pr = prefs();
  for (const z of ZONES) pr.zones[z] = pr.zones[z].filter((k) => k !== key);
  if (first) pr.zones[to].unshift(key); else pr.zones[to].push(key);
  save(pr);
}

export const boardActions = {
  'proj-layout': (v) => {
    try { localStorage.setItem(LAYOUT_KEY, v === 'classic' ? 'classic' : 'board'); } catch { /* not remembered */ }
  },
  'pb-fold': (v) => {
    const pr = prefs();
    pr.folded = pr.folded.includes(v) ? pr.folded.filter((k) => k !== v) : [...pr.folded, v];
    save(pr);
  },
  'pb-fold-all': () => {
    const pr = prefs();
    pr.folded = pr.folded.length === BOXES.length ? [] : [...BOXES];
    save(pr);
  },
  'pb-wide': (v) => {
    const pr = prefs();
    animateNext('move'); // the redraw that follows shows the box in its new zone
    if (pr.zones.top.includes(v)) place(v, pr.zones.a.length <= pr.zones.b.length ? 'a' : 'b', true);
    else place(v, 'top');
  },
  'pb-parts': (v) => {
    const pr = prefs();
    pr.parts = v === 'all' ? 'all' : 'open';
    save(pr);
  },
  // "Arrange blocks" in the project's menu, and "Finish arranging" on the bar.
  'pb-arrange': () => { state.pbArrange = !state.pbArrange; },
  // The old "⋯" opened a sheet; the menu has taken its place, this opens it.
  'proj-more': () => { state.menu = {name: 'project-more', v: '', anchor: {act: 'menu-open', v: 'project-more', i: 0}, focus: 0, kbd: false, fresh: true}; },
  'pb-reset': () => {
    try { localStorage.removeItem(BOARD_KEY); } catch { /* nothing kept */ }
    toast(t('pb.reset_done'));
  },
};

/* --- moving a box: drag by the handle (mouse, pen, finger) or arrow keys ---- */

function saveFromDom() {
  const board = document.querySelector('.pboard');
  if (!board) return;
  const pr = prefs();
  const zones = {};
  for (const z of ZONES) {
    zones[z] = [...board.querySelectorAll(`:scope > [data-pzone="${z}"] > [data-pbox]`)].map((el) => el.dataset.pbox);
  }
  // A redraw in the middle of a drag can leave a box out: keep the old layout then.
  if (ZONES.reduce((n, z) => n + zones[z].length, 0) !== BOXES.length) return;
  pr.zones = zones;
  save(pr);
}

/** The zone under the pointer; below or above a column's last box still counts. */
function zoneAt(x, y) {
  let best = null;
  let bestGap = Infinity;
  for (const el of document.querySelectorAll('.pboard > [data-pzone]')) {
    const r = el.getBoundingClientRect();
    if (!r.width || x < r.left || x > r.right) continue;
    const gap = y < r.top ? r.top - y : y > r.bottom ? y - r.bottom : 0;
    if (gap < bestGap) { best = el; bestGap = gap; }
  }
  return best;
}

let drag = null;
document.addEventListener('pointerdown', (event) => {
  const handle = event.target.closest?.('[data-pdrag]');
  const box = handle?.closest('[data-pbox]');
  if (!box) return;
  event.preventDefault();
  handle.setPointerCapture?.(event.pointerId);
  drag = {box};
  box.classList.add('dragging');
  document.body.classList.add('pb-drag');
});
document.addEventListener('pointermove', (event) => {
  if (!drag) return;
  if (!drag.box.isConnected) { dragEndBoard(); return; }
  const {clientX: x, clientY: y} = event;
  if (y < 72) window.scrollBy(0, -14); else if (y > window.innerHeight - 72) window.scrollBy(0, 14);
  const zone = zoneAt(x, y);
  if (!zone) return;
  const others = [...zone.querySelectorAll(':scope > [data-pbox]')].filter((el) => el !== drag.box);
  const before = others.find((el) => {
    const r = el.getBoundingClientRect();
    return y < r.top + r.height / 2;
  });
  // The dragged box takes its new slot at once (it is the thing in the hand: no easing);
  // the others slide to theirs.
  const mutate = before
    ? (drag.box.nextElementSibling !== before ? () => zone.insertBefore(drag.box, before) : null)
    : (zone.lastElementChild !== drag.box ? () => zone.appendChild(drag.box) : null);
  if (!mutate) return;
  const rest = [...document.querySelectorAll('.pboard [data-pbox]')].filter((el) => el !== drag.box);
  flip(rest, mutate);
});
function dragEndBoard() {
  if (!drag) return;
  drag.box.classList.remove('dragging');
  document.body.classList.remove('pb-drag');
  if (drag.box.isConnected) saveFromDom();
  drag = null;
  hooks.render(); // the "full width" buttons follow the zone a box is in now
}
document.addEventListener('pointerup', dragEndBoard);
document.addEventListener('pointercancel', dragEndBoard);

document.addEventListener('keydown', (event) => {
  const handle = event.target.closest?.('[data-pdrag]');
  if (!handle || !['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(event.key)) return;
  event.preventDefault();
  const key = handle.dataset.pdrag;
  const pr = prefs();
  const z = ZONES.find((name) => pr.zones[name].includes(key));
  const at = pr.zones[z].indexOf(key);
  if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
    const to = at + (event.key === 'ArrowUp' ? -1 : 1);
    if (to < 0) { if (z === 'top') return; pr.zones[z].splice(at, 1); pr.zones.top.push(key); }
    else if (to >= pr.zones[z].length) { if (z !== 'top') return; pr.zones.top.splice(at, 1); pr.zones.a.unshift(key); }
    else { pr.zones[z].splice(at, 1); pr.zones[z].splice(to, 0, key); }
  } else {
    const to = event.key === 'ArrowLeft' ? 'a' : 'b';
    if (z === to || z === 'top') return;
    pr.zones[z].splice(at, 1);
    pr.zones[to].splice(Math.min(at, pr.zones[to].length), 0, key);
  }
  save(pr);
  animateNext('move'); // the boxes slide to their new places (the redraw below)
  hooks.render();
  document.querySelector(`[data-pdrag="${key}"]`)?.focus();
});
