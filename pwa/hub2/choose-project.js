/* The shared "add to a project" window (stage 5, P5.5; docs/formularz-czesci-hub2.md section 7).
 *
 * From the top: the title, one sentence with the part's name, a small "How many"
 * field, the search field, the projects being planned or built ("Idea",
 * "Building"), a divider and the rest, and last "New project…" (a small form
 * with a name — the window's only primary button, "Add and choose", and only
 * while that form is open). One tap on a project adds the part to its list.
 *
 * Opened with `toProject(partId)` (the card's "⋯" menu, the "You have it" card of
 * Find): it fills the request for `openChooser('project', …)`. The write is one
 * line on the project's list: a part that is already there gets a bigger
 * quantity (never a second line), else a new line with the part's id. "Undo"
 * deletes the line or puts the old quantity back; a project made by "New
 * project…" stays. Projects are not in the History, so the toast's "Undo" is the
 * local one of `choose.js` (`opts.undo` without `out.batch`).
 */

import {backBtn, esc, fold, getJson, guarded, hooks, icon, send, state} from './core.js';
import {t} from './i18n.js';
import {choose, chooserRedraw, defineChooser, isLive, live, openChooser} from './choose.js';
import {loadProjects, pj} from './projects.js';

// What the window itself holds: {token, form, name, made}
let ui = {token: '', form: false, name: '', made: null};

const OPEN_STATES = ['idea', 'building'];

defineChooser('project', {
  open: (req) => {
    ui = {token: req.token, form: false, name: '', made: null};
    // The list may be old (or not loaded yet): draw what there is, then again.
    const token = req.token;
    loadProjects().then(() => chooserRedraw(token));
  },
  // The search redraws the list only: the field keeps its focus and caret.
  input: (el) => {
    live.q = el.value;
    const list = document.getElementById('ch-project-list');
    if (list) list.innerHTML = listHtml();
  },
});

function matching() {
  const tokens = fold(live.q).split(/\s+/).filter(Boolean);
  return (pj.list || []).filter((p) => tokens.every((tok) => fold(`${p.ref} ${p.name}`).includes(tok)));
}

function rowHtml(p) {
  return `<button type="button" class="pick" data-act="ch-project-pick" data-v="${p.id}" data-chrow>
    <span class="chip no">${esc(p.ref)}</span><span class="grow">${esc(p.name)}</span><span class="ct">${esc(t(`proj.st.${p.state}`))}</span></button>`;
}

function listHtml() {
  if (!pj.list) return '';
  const rows = matching();
  if (!rows.length) return `<p class="sm mut">${esc(pj.list.length ? t('choose.project.no_match') : t('choose.project.none'))}</p>`;
  const open = rows.filter((p) => OPEN_STATES.includes(p.state));
  const rest = rows.filter((p) => !OPEN_STATES.includes(p.state));
  return `${open.map(rowHtml).join('')}${open.length && rest.length ? '<hr class="hr" role="separator">' : ''}${rest.map(rowHtml).join('')}`;
}

function newForm() {
  return `<form class="col form" id="ch-project-new" data-form="choose-project-new">
    <label class="fld"><span>${esc(t('choose.project.new_name'))}</span><input class="inp" name="name" required maxlength="120" autocomplete="off" value="${esc(ui.name)}"></label>
    <div class="row wrap end"><button type="button" class="btn quiet" data-act="ch-project-new-close">${esc(t('common.cancel'))}</button>
      <button class="btn pri" type="submit">${icon('plus')}${esc(t('choose.project.create'))}</button></div></form>`;
}

const own = (sheet) => isLive(sheet) && live.sheet?.kind === sheet.kind;

export const sheets = {
  'choose-project': (sheet) => {
    if (!own(sheet)) return '';
    const o = live.opts;
    // Marking a project box (pbox.js passes `box`): no quantity, a first row "no project".
    const forBox = Boolean(o.box);
    return `${live.back ? backBtn('ch-back') : ''}<h2 class="h2">${esc(t(forBox ? 'pbox.pick_title' : 'choose.project.title'))}</h2>
      <p class="sm mut">${esc(forBox ? t('pbox.pick_sentence', {code: o.box.code}) : t('choose.project.sentence', {name: o.part?.name || ''}))}</p>
      ${forBox ? '' : `<label class="fld row" style="gap:8px;align-items:center"><span>${esc(t('choose.project.qty'))}</span>
        <input class="inp num" id="ch-project-n" type="number" inputmode="numeric" min="1" step="1" value="1" data-nodirty></label>`}
      <input class="inp" id="ch-project-q" type="search" data-choose="project" data-nodirty autocomplete="off"
        aria-label="${esc(t('choose.project.search'))}" placeholder="${esc(t('choose.project.search'))}" value="${esc(live.q)}">
      ${forBox ? `<div class="col picks"><button type="button" class="pick" data-act="ch-project-none">${icon('close')}<span class="grow">${esc(t('pbox.pick_none'))}</span></button></div>` : ''}
      <div id="ch-project-list" class="col picks">${listHtml()}</div>
      <div class="col picks">${ui.form ? newForm() : `<button type="button" class="pick" data-act="ch-project-new-open">${icon('plus')}<span class="grow">${esc(t('choose.project.new'))}</span></button>`}</div>`;
  },
};

/* --- the write ---------------------------------------------------------------------- */

/** How many the person typed (a whole number from 1; anything else is 1). */
function howMany() {
  const n = Math.floor(Number(document.getElementById('ch-project-n')?.value));
  return Number.isFinite(n) && n >= 1 ? n : 1;
}

const lineOf = (project, partId) => (project.items || []).find((i) => i.part_id === partId);

/** The list of the project `id` gets `n` of the part; returns what "Undo" needs, or null. */
async function addLine(part, id, n) {
  const full = await guarded(() => getJson(`/api/hub/projects/${id}`));
  if (!full) return null;
  const old = lineOf(full, part.id);
  if (old) {
    const out = await guarded(() => send('PATCH', `/api/hub/projects/items/${old.id}`, {qty: old.qty + n}));
    return out ? {project: full, item: old.id, was: old.qty} : null;
  }
  const out = await guarded(() => send('POST', `/api/hub/projects/${id}/items`, {wanted: part.name, qty: n, part_id: part.id}));
  if (!out) return null;
  const before = new Set((full.items || []).map((i) => i.id));
  const made = (out.items || []).find((i) => !before.has(i.id) && i.part_id === part.id);
  return made ? {project: full, item: made.id, was: null} : null;
}

/** Add `part` ({id, name}) to a project; `pick` is the window's result {id, name?}
 * (`id: null` = a new project by that name). */
async function onPick(pick) {
  const part = live.opts.part;
  const n = howMany();
  let project = pick;
  let created = false;
  if (pick.id == null) {
    // (a made project is remembered: a failed add must not make a second one on the retry)
    if (!ui.made || ui.made.name !== pick.name) {
      const made = await guarded(() => send('POST', '/api/hub/projects', {name: pick.name}));
      if (!made) return null;
      ui.made = {name: pick.name, project: made};
    }
    project = ui.made.project;
    created = true;
  }
  const out = await addLine(part, project.id, n);
  if (!out) return null;
  loadProjects();
  return {...out, ref: project.ref ?? out.project.ref, name: project.name ?? out.project.name, created};
}

/** Open the window for a part: `partId` is a part of the inventory snapshot. */
export function toProject(partId) {
  const p = state.byId.get(Number(partId));
  if (!p) return;
  openChooser('project', {
    mode: 'save',
    part: {id: p.id, name: p.name},
    onPick,
    done: (_, out) => (out.created ? t('choose.project.added_new', {ref: out.ref, name: out.name}) : t('choose.project.added', {ref: out.ref, name: out.name})),
    // Deletes the new line, or puts the old quantity back.
    undo: async (_, out) => {
      if (out.was == null) await guarded(() => send('DELETE', `/api/hub/projects/items/${out.item}`));
      else await guarded(() => send('PATCH', `/api/hub/projects/items/${out.item}`, {qty: out.was}));
      loadProjects();
    },
  });
}

export const forms = {
  'choose-project-new': async (data) => {
    if (!live || live.kind !== 'project' || !isLive()) return;
    const name = String(data.get('name') || '').trim();
    if (name) await choose({id: null, name});
  },
};

/* --- actions ------------------------------------------------------------------------------ */

const active = () => Boolean(live) && live.kind === 'project' && isLive() && ui.token === live.token;

export function makeActions() {
  return {
    'to-project': (v) => { toProject(v); return false; },
    'ch-project-pick': async (v) => {
      if (!active()) return false;
      const p = (pj.list || []).find((x) => x.id === Number(v));
      if (p) await choose({id: p.id, name: p.name, ref: p.ref});
      return false;
    },
    // A project box with no project yet (pbox.js): the window answers {none: true}.
    'ch-project-none': async () => {
      if (!active()) return false;
      await choose({none: true});
      return false;
    },
    'ch-project-new-open': () => {
      if (!active()) return false;
      ui = {...ui, form: true, name: live.q.trim()};
      chooserRedraw(live.token);
      return false;
    },
    'ch-project-new-close': () => {
      if (!active()) return false;
      ui = {...ui, form: false};
      chooserRedraw(live.token);
      return false;
    },
  };
}
