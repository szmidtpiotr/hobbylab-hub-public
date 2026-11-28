/* The shared "pick a category" window (stage 4, P4.4; docs/okna-wyboru-hub2.md 3.4 and 2c).
 *
 * One window instead of a window plus four <select> lists: from the top a back
 * button (when it was opened from a sheet), the title, the part's name, the
 * assistant's proposed category (a proposal's edit only), the search field,
 * the department chips (two or more departments), the standard rows ("Let the
 * assistant propose", "New category…") and the list: "Parent › Child", the
 * number of parts, a check at the current one. One tap picks. There is no
 * primary button — except "Add and choose" of the new-category form, and
 * only while that form is open.
 *
 * A caller opens it with
 *   openChooser('cat', {mode, title?, note?, current?, section?, assistant?, allowNew?, proposed?,
 *                       onPick: async ({id, path, label} | {assistant: true}) => out | null})
 * `label` is "Section → Name" (the way the assistant writes it); a proposal
 * sends that text, so the hub finds the same category again. `proposed` is the
 * assistant's own text; when no such category exists yet the result has
 * `id: null` and the text stays a string (the server creates it on approval).
 *
 * `catField()` is the form field the callers share (hidden `category` + the
 * shown name + a quiet "Change" button), modelled on `boxField` of boxes.js.
 */

import {backBtn, esc, fold, guarded, hooks, icon, sections, send, state, toast} from './core.js';
import {t} from './i18n.js';
import {choose, chooserRedraw, defineChooser, isLive, live} from './choose.js';

/* --- the categories ------------------------------------------------------------- */

/** "Parent › Child". */
export function catPath(c) {
  const names = [];
  for (let cat = c; cat; cat = state.catById.get(cat.parent)) names.unshift(cat.name);
  return names.join(' › ');
}

/** "Section → Name" when there is more than one section — the way the
 * assistant writes it, so the hub finds the same category again. */
export function catLabel(c) {
  const secs = sections();
  const sec = secs.length > 1 && c.sec != null ? secs.find((s) => String(s.id) === String(c.sec)) : null;
  return sec ? `${sec.name} → ${c.name}` : c.name;
}

/** The category a proposal's text means: its label, else (unless the proposal
 * says it is new) its plain name. */
export function catByText(text, isNew = false) {
  const want = fold(text);
  if (!want || !state.snap) return null;
  const all = state.snap.categories;
  return all.find((c) => fold(catLabel(c)) === want) || (isNew ? null : all.find((c) => fold(c.name) === want)) || null;
}

const resultOf = (c) => ({id: c.id, path: catPath(c), label: catLabel(c)});

/** The form field every caller shares: hidden `category` (what the form
 * submits), the shown name, a quiet "Change". `fresh` marks a text that is
 * not a category yet (a proposal's own new one). */
export function catField({value = '', label = '', pick, v = '', none = 'card.cat_none', fresh = false}) {
  return `<div class="row wrap" style="gap:8px;align-items:center">
    <input type="hidden" name="category" value="${esc(String(value ?? ''))}">
    <span class="grow${label ? '' : ' sm mut'}" style="min-width:0">${label ? esc(label) : esc(t(none))}${label && fresh ? ` <span class="sm mut">${esc(t('add.category_new'))}</span>` : ''}</span>
    <button type="button" class="btn quiet" data-act="${pick}" data-v="${esc(String(v))}">${esc(t('choose.cat.change'))}</button></div>`;
}

/* --- the window -------------------------------------------------------------------- */

// What the window itself holds: {token, sec, form, name, parent, section}
let ui = {token: '', sec: 'all', form: false, name: '', parent: '', section: ''};

function startSection(o) {
  if (sections().length < 2) return 'all';
  const want = o.section ?? state.catById.get(o.current)?.sec;
  return sections().some((s) => String(s.id) === String(want)) ? Number(want) : 'all';
}

defineChooser('cat', {
  open: (req) => {
    ui = {token: req.token, sec: startSection(req.opts), form: false, name: '', parent: '', section: ''};
  },
  // The search redraws the list only: the field keeps its focus and caret.
  input: (el) => {
    live.q = el.value;
    const list = document.getElementById('ch-cat-list');
    if (list) list.innerHTML = listHtml();
    const chips = document.getElementById('ch-cat-secs');
    if (chips) chips.hidden = Boolean(live.q.trim());
  },
});

function counts() {
  const n = new Map();
  for (const p of state.snap?.parts || []) n.set(p.cat, (n.get(p.cat) || 0) + 1);
  return n;
}

/** The categories the list shows: a search looks in every department, no
 * search shows the department of the chip. */
function shown() {
  const tokens = fold(live.q).split(/\s+/).filter(Boolean);
  const rows = (state.snap?.categories || [])
    .filter((c) => (tokens.length || ui.sec === 'all' || String(c.sec) === String(ui.sec)))
    .map((c) => [c, catPath(c)])
    .filter(([, path]) => tokens.every((tok) => fold(path).includes(tok)));
  return rows.sort((a, b) => a[1].localeCompare(b[1]));
}

function listHtml() {
  const o = live.opts;
  const n = counts();
  const rows = shown();
  if (!rows.length) return `<p class="sm mut">${esc(t('choose.cat.no_match'))}</p>`;
  return rows.map(([c, path]) => {
    const on = c.id === o.current;
    return `<button type="button" class="pick${on ? ' on' : ''}" data-act="ch-cat-pick" data-v="${c.id}" data-chrow${on ? ' aria-current="true"' : ''}>
      <span class="grow">${esc(path)}</span><span class="ct">${n.get(c.id) || 0}</span>${on ? icon('check') : ''}</button>`;
  }).join('');
}

function chipsHtml() {
  const secs = sections();
  if (secs.length < 2) return '';
  const chip = (value, label) => `<button type="button" class="chip fchip${String(ui.sec) === String(value) ? ' on' : ''}" aria-pressed="${String(ui.sec) === String(value)}" data-act="ch-cat-sec" data-v="${value}">${esc(label)}</button>`;
  return `<div class="row wrap" id="ch-cat-secs" role="group" aria-label="${esc(t('find.sections'))}"${live.q.trim() ? ' hidden' : ''}>
    ${secs.map((s) => chip(s.id, s.name)).join('')}${chip('all', t('find.section.all'))}</div>`;
}

function proposedHtml() {
  const text = String(live.opts.proposed || '').trim();
  if (!text) return '';
  const known = catByText(text);
  return `<div class="col" style="gap:4px"><span class="lbl">${esc(t('choose.cat.proposed'))}</span>
    <button type="button" class="pick" data-act="ch-cat-proposed">
      <span class="grow">${esc(known ? catLabel(known) : text)}${known ? '' : ` <span class="sm mut">${esc(t('add.category_new'))}</span>`}</span>
      <span class="chip">${esc(t('card.src.agent'))}</span></button></div>`;
}

/** The small form that unfolds in place of the "New category…" row. */
function newForm() {
  const secs = sections();
  const paths = [...(state.snap?.categories || [])].map((c) => [c.id, catPath(c)]).sort((a, b) => a[1].localeCompare(b[1]));
  const sec = ui.section !== '' ? String(ui.section) : String(ui.sec === 'all' ? secs[0]?.id ?? '' : ui.sec);
  return `<form class="col form" id="ch-cat-new" data-form="choose-cat-new">
    <label class="fld"><span>${esc(t('set.inv.cat_name'))}</span><input class="inp" name="name" required maxlength="80" autocomplete="off" value="${esc(ui.name)}"></label>
    <label class="fld"><span>${esc(t('set.inv.cat_parent'))}</span><select class="inp" name="parent" data-ch-cat>
      <option value="">${esc(t('choose.cat.top'))}</option>
      ${paths.map(([id, path]) => `<option value="${id}"${String(id) === String(ui.parent) ? ' selected' : ''}>${esc(path)}</option>`).join('')}</select></label>
    ${secs.length > 1 && !ui.parent ? `<label class="fld"><span>${esc(t('field.section'))}</span><select class="inp" name="section" data-ch-cat>
      ${secs.map((s) => `<option value="${s.id}"${String(s.id) === sec ? ' selected' : ''}>${esc(s.name)}</option>`).join('')}</select></label>` : ''}
    <div class="row wrap end"><button type="button" class="btn quiet" data-act="ch-cat-new-close">${esc(t('common.cancel'))}</button>
      <button class="btn pri" type="submit">${icon('plus')}${esc(t('choose.cat.create'))}</button></div></form>`;
}

const own = (sheet) => isLive(sheet) && live.sheet?.kind === sheet.kind;

export const sheets = {
  'choose-cat': (sheet) => {
    if (!own(sheet)) return '';
    const o = live.opts;
    const assistantOn = o.current == null || o.current === '';
    const standard = [
      o.assistant ? `<button type="button" class="pick${assistantOn ? ' on' : ''}" data-act="ch-cat-assistant">${icon('spark')}<span class="grow">${esc(t('manual.category_assistant'))}</span>${assistantOn ? icon('check') : ''}</button>` : '',
      o.allowNew ? (ui.form ? newForm() : `<button type="button" class="pick" data-act="ch-cat-new-open">${icon('plus')}<span class="grow">${esc(t('choose.cat.new'))}</span></button>`) : '',
    ].join('');
    return `${live.back ? backBtn('ch-back') : ''}<h2 class="h2">${esc(o.title || t('choose.cat.title'))}</h2>
      ${o.note ? `<p class="sm mut">${esc(o.note)}</p>` : ''}
      ${proposedHtml()}
      <input class="inp" id="ch-cat-q" type="search" data-choose="cat" data-nodirty autocomplete="off"
        aria-label="${esc(t('choose.cat.search'))}" placeholder="${esc(t('card.cat_filter'))}" value="${esc(live.q)}">
      ${chipsHtml()}
      ${standard ? `<div class="col picks">${standard}</div>` : ''}
      <div id="ch-cat-list" class="col picks">${listHtml()}</div>`;
  },
};

/* --- creating a category ------------------------------------------------------------- */

/** POST the category (the call Settings uses), then its department when one was
 * chosen and the category is a top-level one; returns the result to pick. */
async function createCategory(name, parent, section) {
  const out = await guarded(() => send('POST', '/api/settings/categories', {name, parent: parent || null}));
  const id = out?.result?.id;
  if (id == null) return null;
  await hooks.reload?.();
  const made = state.catById.get(id);
  if (!parent && section !== '' && made && String(made.sec) !== String(section)) {
    await guarded(() => send('PUT', `/api/hub/categories/${id}/section`, {section: Number(section)}));
    await hooks.reload?.();
  }
  toast(t('choose.cat.created', {name}));
  const cat = state.catById.get(id);
  return cat ? resultOf(cat) : {id, path: name, label: name};
}

export const forms = {
  'choose-cat-new': async (data) => {
    if (!live || live.kind !== 'cat' || !isLive()) return;
    const name = String(data.get('name') || '').trim();
    if (!name) return;
    const made = await createCategory(name, data.get('parent') || '', data.get('section') ?? '');
    if (made) await choose(made);
  },
};

/** The parent or department select of the new-category form changed: keep what
 * was typed and draw the form again (the department only fits a top-level one). */
export function catFormChanged(el) {
  const form = el.closest('form');
  if (!form || !live || live.kind !== 'cat') return;
  ui.name = String(form.elements.name?.value ?? '');
  ui.parent = String(form.elements.parent?.value ?? '');
  if (form.elements.section) ui.section = String(form.elements.section.value);
  chooserRedraw(live.token);
}

/* --- actions --------------------------------------------------------------------------- */

const active = () => Boolean(live) && live.kind === 'cat' && isLive() && ui.token === live.token;

/** The name typed in the open form, kept across a redraw. */
function keepName() {
  const input = document.querySelector('#ch-cat-new [name=name]');
  if (input) ui.name = input.value;
}

export function makeActions() {
  return {
    'ch-cat-pick': async (v) => {
      if (!active()) return false;
      const cat = state.catById.get(Number(v));
      if (cat) await choose(resultOf(cat));
      return false;
    },
    'ch-cat-assistant': async () => {
      if (!active()) return false;
      await choose({assistant: true});
      return false;
    },
    'ch-cat-proposed': async () => {
      if (!active()) return false;
      const text = String(live.opts.proposed || '').trim();
      const known = catByText(text);
      await choose(known ? resultOf(known) : {id: null, path: text, label: text});
      return false;
    },
    'ch-cat-sec': (v) => {
      if (!active()) return false;
      keepName();
      ui.sec = v === 'all' ? 'all' : Number(v);
      chooserRedraw(live.token);
      return false;
    },
    'ch-cat-new-open': () => {
      if (!active()) return false;
      ui = {...ui, form: true, name: live.q.trim(), parent: '', section: ''};
      chooserRedraw(live.token);
      return false;
    },
    'ch-cat-new-close': () => {
      if (!active()) return false;
      ui = {...ui, form: false};
      chooserRedraw(live.token);
      return false;
    },
  };
}
