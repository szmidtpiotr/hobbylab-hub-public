/* The project box (P8.13, ADR-048; docs/pudelko-projektu-hub2.md): a carton that collects the
 * parcels of one project, its parts keep a target place, and "Unpack the box" puts them there.
 *
 * Here: the cached read of `GET /api/hub/project-boxes` (one request, asked again only when the
 * snapshot was loaded again or `GET /api/hub/changes` moved), the "now / target" line (card and
 * list row), marking a box (the box "⋯" menu and the project's "⋯" menu, both through the shared
 * windows), the project page's block and per-line notes, and the unpack screen (it is drawn in
 * place of the loose-parts list when sort mode is opened from a project box).
 */

import {backLink, esc, getJson, guarded, hooks, icon, loading, partRow, replaceRow, send, state, undoLocal, undoToast} from './core.js';
import {number, t} from './i18n.js';
import {openChooser} from './choose.js';
import {alternativeRows, blockedOf, partSuggest} from './choose-place.js';
import {openWizard} from './boxwizard.js';
import {loadProject, pj} from './projects.js';
import {boxAndBelow, isCell} from './boxes.js';

/* --- the cached read ------------------------------------------------------------------- */

const pb = {loaded: false, boxes: [], byPart: new Map(), snap: null, stamp: null, checked: 0, busy: null, json: ''};
const RECHECK_MS = 5000;

/** Does any box of the snapshot carry the mark? Without one nothing is asked at all. */
export const hasProjectBoxes = () => Boolean(state.snap?.boxes.some((b) => b.project_box));

/** The hub's change stamp; null = not readable (the data is then read again on every check). */
async function readStamp() {
  try {
    const answer = await getJson('/api/hub/changes');
    return typeof answer.stamp === 'string' && answer.stamp ? answer.stamp : null;
  } catch { return null; }
}

function apply(data) {
  const json = JSON.stringify(data.boxes || []);
  const changed = json !== pb.json;
  pb.json = json;
  pb.boxes = data.boxes || [];
  pb.byPart = new Map();
  for (const box of pb.boxes) for (const item of box.items || []) if (!pb.byPart.has(item.part_id)) pb.byPart.set(item.part_id, {item, box});
  pb.loaded = true;
  return changed;
}

/** Read the list when it is not read yet, the snapshot is a new one, or the stamp moved (`force`
 * reads it at once: after a write of ours). At most one check per 5 s while screens redraw. */
function load(force = false) {
  if (pb.busy) return pb.busy;
  if (!hasProjectBoxes() && !force) return Promise.resolve();
  const fresh = force || state.snap !== pb.snap || !pb.loaded;
  if (!fresh && Date.now() - pb.checked < RECHECK_MS) return Promise.resolve();
  pb.checked = Date.now();
  const snap = state.snap;
  pb.busy = (async () => {
    try {
      // Taken BEFORE the data: a change made while it loads makes the next check read again.
      const stamp = await readStamp();
      if (!fresh && stamp !== null && stamp === pb.stamp) return;
      const data = await getJson('/api/hub/project-boxes');
      pb.stamp = stamp;
      pb.snap = snap;
      if (apply(data)) hooks.render();
    } catch { /* an older server: no notes, no error */ } finally { pb.busy = null; }
  })();
  return pb.busy;
}

/** The list for a screen that draws it: starts a read when one is due, returns what there is. */
export function boxItems() {
  load();
  return pb;
}

/** After a write of ours: the snapshot (boxes carry the mark) and this list, both read again. */
async function refresh() {
  pj.list = null;
  await hooks.reload?.();
  await load(true);
  hooks.render();
}

/** The item of a part lying in a project box ({item, box}), or null. */
export const placedItem = (partId) => boxItems().byPart.get(Number(partId)) || null;

/* --- "now / target" ---------------------------------------------------------------------- */

/** "docelowo: M09" · "docelowo: nowe „NAZWA”" · "docelowo: M04 pełne — do ustalenia" · "docelowo: do ustalenia". */
export function targetText(target) {
  if (!target) return t('pbox.target_none');
  const code = target.slot?.code || target.code || '';
  if (target.box != null && code) return t('pbox.target_box', {code});
  if (target.new) return t('pbox.target_new', {name: target.new});
  if (target.reason === 'full' && target.code) return t('pbox.target_full', {code: target.code});
  return t('pbox.target_none');
}

/** "teraz: K05 (projekt IC-Tester)". */
export function nowText(now) {
  const code = now?.code || '';
  return now?.project ? t('pbox.now_project', {code, project: now.project.name}) : t('pbox.now_box', {code});
}

/** One secondary line: "teraz: K05 (projekt IC-Tester) · docelowo: M09". */
export const nowTargetText = ({now, target}) => `${nowText(now)} · ${targetText(target)}`;

/** The list row's extra text (core.js `partRow` asks): '' for a part not in a project box. */
hooks.rowNote = (p) => {
  const found = placedItem(p.id);
  return found ? nowTargetText(found.item) : '';
};

/** The card's line under "Where it lies" (`card.project_place`, null = not in a project box). */
export function placeLine(card) {
  const place = card?.project_place;
  if (!place) return '';
  return `<p class="sm mut pbplace" data-k="pbplace">${esc(nowTargetText(place))}${place.target?.why && place.target.reason !== 'none' ? ` <span class="pbwhy">· ${esc(place.target.why)}</span>` : ''}</p>`;
}

/* --- marking a box ------------------------------------------------------------------------ */

/** The box itself is marked (a box inside a marked one only lies in it). */
export const isMarked = (box) => Boolean(box?.project_box && box.project_box_id === box.id);

/** A whole box can be marked: not a compartment, not a recovery box, not one inside a marked box. */
export const canMark = (box) => Boolean(box && !box.recovery && !isCell(box) && (!box.project_box || box.project_box_id === box.id));

/** "pudełko projektu · IC-Tester" for a marked box, '' for any other. */
export function tagText(box) {
  if (!isMarked(box)) return '';
  return box.project ? t('pbox.tag', {project: box.project.name}) : t('pbox.tag_none');
}

/** The "⋯" items of a box page (the box menu in boxes.js puts them in). */
export function menuItems(box) {
  const marked = isMarked(box);
  const may = canMark(box);
  return [
    {act: 'pbox-mark', v: box.id, label: t('pbox.menu_mark'), icon: 'box', hidden: !may || marked},
    {act: 'pbox-mark', v: box.id, label: t('pbox.menu_change'), icon: 'edit', hidden: !marked},
    {act: 'pbox-unmark', v: box.id, label: t('pbox.menu_unmark'), icon: 'close', hidden: !marked},
  ];
}

const madeProjects = new Map(); // a project made by the window stays when the write fails: not made twice

/** What `POST /api/hub/project-boxes` needs to put it back: the answer's `previous`. */
async function putBack(boxId, previous) {
  if (previous?.marked) await guarded(() => send('POST', '/api/hub/project-boxes', {box: boxId, project: previous.project ?? null}));
  else await guarded(() => send('DELETE', `/api/hub/project-boxes/${boxId}`));
  await refresh();
}

const codeOf = (boxId) => state.boxById.get(boxId)?.code || '';

const markedText = (out) => (out.box.project
  ? t('pbox.marked', {code: out.box.code, project: out.box.project.name})
  : t('pbox.marked_none', {code: out.box.code}));

/** "Project box…" on a box: the shared project window with a first row "no project (I will choose later)". */
function markFromBox(boxId) {
  const box = state.boxById.get(boxId);
  if (!box) return;
  openChooser('project', {
    mode: 'save',
    box: {id: box.id, code: box.code, marked: isMarked(box)},
    onPick: async (pick) => {
      let project = pick.none ? null : pick.id;
      if (!pick.none && pick.id == null) {
        if (!madeProjects.has(pick.name)) {
          const made = await guarded(() => send('POST', '/api/hub/projects', {name: pick.name}));
          if (!made) return null;
          madeProjects.set(pick.name, made.id);
        }
        project = madeProjects.get(pick.name);
      }
      const out = await guarded(() => send('POST', '/api/hub/project-boxes', {box: boxId, project}));
      if (!out) return null;
      await refresh();
      return out;
    },
    done: (_, out) => markedText(out),
    undo: (_, out) => putBack(boxId, out.previous),
  });
}

/** From the project page: pick a whole box, mark it for this project. */
function markFromProject() {
  const project = pj.current;
  if (!project) return;
  const recovery = state.snap.boxes.filter((b) => b.recovery).flatMap((b) => boxAndBelow(b.id));
  openChooser('place', {
    mode: 'save', title: t('pbox.box_title'), note: `${project.ref} · ${project.name}`, none: false, cells: false, wholeBox: true,
    skip: recovery,
    onPick: async ({box, cell}) => {
      const id = box ?? cell;
      if (id == null) return null;
      const out = await guarded(() => send('POST', '/api/hub/project-boxes', {box: id, project: project.id}));
      if (!out) return null;
      await refresh();
      await loadProject(project.id);
      return out;
    },
    done: (_, out) => markedText(out),
    undo: async (_, out) => { await putBack(out.box.id, out.previous); await loadProject(project.id); },
  });
}

async function unmark(boxId) {
  const out = await guarded(() => send('DELETE', `/api/hub/project-boxes/${boxId}`));
  if (!out) return;
  await refresh();
  undoLocal(t('pbox.unmarked', {code: codeOf(boxId)}), () => putBack(boxId, out.previous));
}

/* --- the project page --------------------------------------------------------------------- */

const projBox = {}; // project id → {data, snap, stamp, checked, busy}

/** `GET /api/hub/projects/{id}/box`, read again only like the list above. */
function loadProjBox(pid) {
  const c = projBox[pid] ||= {data: null, snap: null, stamp: null, checked: 0, busy: null};
  if (c.busy) return c;
  const fresh = !c.data || c.snap !== state.snap;
  if (!fresh && Date.now() - c.checked < RECHECK_MS) return c;
  c.checked = Date.now();
  const snap = state.snap;
  c.busy = (async () => {
    try {
      const stamp = await readStamp();
      if (!fresh && stamp !== null && stamp === c.stamp) return;
      const data = await getJson(`/api/hub/projects/${pid}/box`);
      const changed = JSON.stringify(data) !== JSON.stringify(c.data);
      Object.assign(c, {data, snap, stamp});
      if (changed) hooks.render();
    } catch { /* an older server: nothing shown */ } finally { c.busy = null; }
  })();
  return c;
}

const projectData = (p) => (p?.boxes?.length ? loadProjBox(p.id).data : null);

/** The project page's compact block: its boxes as links and one summary line. '' without a box. */
export function projectBlock(p) {
  if (!p?.boxes?.length) return '';
  const data = projectData(p);
  const codes = p.boxes.map((b) => b.code).join(', ');
  let line = '';
  if (data) {
    const s = data.summary || {};
    line = [t('pbox.summary', {codes, in_box: number(s.in_box || 0), lines: number(s.lines || 0)}),
      s.partly ? t('pbox.summary_partly', {n: number(s.partly)}) : '',
      s.elsewhere ? t('pbox.summary_elsewhere', {n: number(s.elsewhere)}) : '',
      s.missing ? t('pbox.summary_missing', {n: number(s.missing)}) : ''].filter(Boolean).join(' · ');
  }
  return `<section class="card col pboxsum" data-k="pboxsum" style="gap:8px"><span class="lbl">${esc(t('pbox.sum_title'))}</span>
    <div class="row wrap">${p.boxes.map((b) => `<a class="chip bx" href="#/box/${b.id}" title="${esc(b.name)}">${esc(b.code)}</a>`).join('')}</div>
    ${line ? `<p class="sm pbsummary">${esc(line)}</p>` : ''}</section>`;
}

/** The note on one BOM line: "w pudełku" / "częściowo (3 z 5)" / "w magazynie, nie w pudełku" / "brak". */
export function lineNote(line) {
  const data = projectData(pj.current);
  const found = data?.lines.find((l) => l.item_id === line.id);
  if (!found || found.state === 'skip') return '';
  const text = {
    in_box: t('pbox.line_in_box'),
    partly: t('pbox.line_partly', {have: number(found.in_box ?? 0), wanted: number(found.wanted ?? line.qty)}),
    elsewhere: t('pbox.line_elsewhere'),
    missing: t('pbox.line_missing'),
  }[found.state];
  return text ? `<span class="sm mut pbline" data-state="${esc(found.state)}">${esc(text)}</span>` : '';
}

/* --- unpack the box ----------------------------------------------------------------------- */

// The box being unpacked, or null. Sort mode (`#/sort`) draws the unpack screen while it is set.
const unpack = {box: null};

window.addEventListener('hashchange', () => {
  if (unpack.box != null && !/^#\/sort(\?|$)/.test(location.hash)) unpack.box = null;
});

export const unpacking = () => unpack.box != null;

/** The items of the box being unpacked (the cached list; the box's own and everything in it). */
function unpackItems() {
  return (boxItems().boxes.find((b) => b.id === unpack.box)?.items || []).filter((i) => state.byId.has(i.part_id));
}

function unpackRow(item) {
  const p = state.byId.get(item.part_id);
  const tg = item.target || {};
  const sure = tg.box != null && (tg.slot?.code || tg.code);
  const target = sure ? tg.slot?.code || tg.code : '';
  const meta = [tg.why && tg.reason !== 'none' ? `<span class="sm mut">${esc(tg.why)}</span>` : ''].filter(Boolean).join('');
  const put = sure
    ? `<button class="btn" data-act="pbox-put" data-v="${p.id}">${esc(t('pbox.put', {code: target}))}</button>`
    : tg.new ? `<button class="btn" data-act="pbox-new" data-v="${p.id}">${icon('plus')}${esc(t('pbox.new', {name: tg.new}))}</button>` : '';
  return `<div class="card sortrow col" data-part="${p.id}">
      <div class="row sortline">
        <div class="grow" style="min-width:0">${partRow(p, {tile: false})}</div>
        <div class="row wrap sortbtns">${put}
          <button class="btn${put ? ' quiet' : ''}" data-act="pbox-other" data-v="${p.id}">${esc(t('pbox.other'))}</button>
          <button class="btn quiet" data-act="part-peek" data-v="${p.id}">${esc(t('pbox.used'))}</button></div></div>
      ${meta ? `<div class="row wrap sortmeta">${meta}</div>` : ''}</div>`;
}

/** The unpack screen: one row per part of the project box, each with its target place. */
export function unpackView() {
  const box = state.boxById.get(unpack.box);
  if (!box) { unpack.box = null; return ''; }
  const data = boxItems();
  const items = unpackItems();
  const head = `<nav class="crumb">${backLink(`#/box/${box.id}`)}<a href="#/boxes">${esc(t('nav.boxes'))}</a> › <a href="#/box/${box.id}">${esc(box.code)}</a></nav>
    <div class="row wrap" style="justify-content:space-between;gap:16px">
      <div class="col" style="gap:6px"><span class="lbl">${esc(t('pbox.unpack'))}</span>
        <h1 class="h1">${esc(box.code)} · ${esc(t('pbox.unpack_n', {n: number(items.length)}))}</h1></div>
      <span class="actbar"><button class="btn" data-act="pbox-unpack-end" data-v="${box.id}">${esc(t('sort.finish'))}</button></span></div>`;
  if (!data.loaded) return `${head}${loading()}`;
  if (!items.length) return `${head}<div class="empty" data-k="pbox-empty">${esc(t('pbox.unpack_empty'))}</div>`;
  return `${head}<div class="list col" style="gap:8px">${items.map(unpackRow).join('')}</div>`;
}

/** Put a part into `to` (a box or compartment id): the existing endpoint, the History's batch for "Undo". */
async function moveTo(partId, to) {
  const found = placedItem(partId);
  const from = found?.item.now.box;
  const body = {box: to};
  if (from != null) body.from = from;
  const card = await guarded(() => send('POST', `/api/warsztat/parts/${partId}/box`, body));
  if (!card) return null;
  if (card.row) replaceRow(card.row);
  await load(true);
  hooks.render();
  return card;
}

/** "Other…": the shared place window with the places the server knows for this part. */
async function chooseOther(partId, extra = {}) {
  const p = state.byId.get(partId);
  const found = placedItem(partId);
  if (!p || !found) return;
  const tg = found.item.target || {};
  const alts = await guarded(() => send('POST', `/api/hub/parts/${partId}/place-alternatives`, {exclude: [], limit: 10}));
  const first = tg.box != null ? [{kind: tg.source === 'known' ? 'known' : 'assistant', box: tg.slot?.id ?? tg.box, why: tg.why || ''}] : [];
  const skip = boxAndBelow(found.box.id);
  openChooser('place', {
    mode: 'save', title: t('pbox.other_title'), note: p.name, none: false, skip,
    suggest: [...first, ...partSuggest(partId, {except: found.item.now.box}), ...alternativeRows(alts)],
    blocked: blockedOf(alts),
    ...extra,
    onPick: async ({box, cell}) => moveTo(partId, cell ?? box),
    done: (result) => t('pbox.moved', {code: result.code || codeOf(result.cell ?? result.box)}),
  });
}

/* --- actions ------------------------------------------------------------------------------ */

export function makeActions() {
  return {
    'pbox-mark': (v) => { markFromBox(Number(v)); },
    'pbox-unmark': async (v) => { await unmark(Number(v)); },
    'pbox-for-project': () => { markFromProject(); },
    'pbox-unpack': (v) => {
      unpack.box = Number(v);
      load();
      location.hash = '#/sort';
    },
    'pbox-unpack-end': (v) => {
      const id = unpack.box ?? Number(v);
      unpack.box = null;
      location.hash = `#/box/${id}`;
    },
    // The target place of a part: a box (or its compartment) the server named.
    'pbox-put': async (v) => {
      const partId = Number(v);
      const found = placedItem(partId);
      const tg = found?.item.target;
      if (!tg || tg.box == null) return;
      const to = tg.slot?.id ?? tg.box;
      const card = await moveTo(partId, to);
      if (card) undoToast(t('pbox.moved', {code: tg.slot?.code || tg.code}), card);
    },
    // The target is a box that does not exist yet: the creator makes it, then the place window picks where in it.
    'pbox-new': (v) => {
      const partId = Number(v);
      const name = placedItem(partId)?.item.target?.new;
      if (!name) return;
      openWizard({name, then: {done: async (id) => { await chooseOther(partId, {sel: id}); }}});
    },
    'pbox-other': async (v) => { await chooseOther(Number(v)); },
  };
}
