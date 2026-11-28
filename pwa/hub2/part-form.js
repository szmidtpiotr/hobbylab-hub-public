/* The shared fields of a part (stage 5, P5.1, docs/formularz-czesci-hub2.md section 2): one
 * set of fields, in one order and with the same names, for adding by hand, a proposal's edit
 * and the card's "Edit fields".
 *
 * `partFieldsHtml(values, opts)` draws the fields (no <form>: the form is the caller's) and
 * `readPartFields(formData)` reads them back in the same shape. The category is never a list
 * of its own: "Change" opens the shared category window (choose-cat.js) as a form field. The
 * place, the photos and the amount are not here — each caller saves those its own way (the
 * place and photo windows of stage 4, the quantity control of qty.js).
 *
 * A caller says once where its draft lives (`registerPartForm`): the category window puts its
 * pick there, and a change of the department drops a category of another department. The form
 * is drawn from the draft, and the shell carries what was typed over a redraw (hub.js).
 */

import {esc, field, sections, state} from './core.js';
import {t} from './i18n.js';
import {live, openChooser} from './choose.js';
import {catByText, catField, catLabel, catPath} from './choose-cat.js';

export const MAIN = ['name', 'section', 'category'];
export const MORE = ['description', 'manufacturer', 'mpn', 'package', 'mount', 'notes', 'datasheet_url', 'shop_url'];
const ALL = [...MAIN, 'categoryText', ...MORE];
const MOUNTS = ['', 'SMD', 'THT', 'MODULE'];
// More departments than this: a list instead of the chips.
const SEG_MAX = 5;

/** form name → {get: () => values, patch: (changes) => void, note?: () => string,
 * assistant?: bool, proposed?: () => string, current?: (values) => id|null, sync?: () => void} */
const registry = new Map();

/** Where a caller's draft lives. `get` returns the values the form is drawn from, `patch`
 * merges changes into that draft (without drawing). */
export function registerPartForm(form, spec) {
  registry.set(form, spec);
}

const blank = () => Object.fromEntries(ALL.map((k) => [k, '']));

/** The department of a category (its own or inherited; the first one for none). */
function secOf(cat) {
  const secs = sections();
  if (!cat) return '';
  return String(cat.sec ?? secs[0]?.id ?? '');
}

function sectionField(value, form, none = false) {
  const secs = sections();
  if (secs.length < 2) return '';
  const on = String(value ?? '');
  // (adding by hand: the department may be left to the assistant, as the old list's first row)
  const blank = none ? `<label class="segopt"><input type="radio" name="section" value=""${on === '' ? ' checked' : ''}><span>${esc(t('add.from_assistant'))}</span></label>` : '';
  const body = secs.length > SEG_MAX
    ? `<select class="inp" name="section" aria-label="${esc(t('field.section'))}">${none ? `<option value="">${esc(t('add.from_assistant'))}</option>` : ''}${secs.map((s) => `<option value="${s.id}"${String(s.id) === on ? ' selected' : ''}>${esc(s.name)}</option>`).join('')}</select>`
    : `<span class="seg" role="radiogroup" aria-label="${esc(t('field.section'))}">${blank}${secs.map((s) => `<label class="segopt"><input type="radio" name="section" value="${s.id}"${String(s.id) === on ? ' checked' : ''}><span>${esc(s.name)}</span></label>`).join('')}</span>`;
  return `<div class="fld pfsec" data-pf-section="${esc(form)}"><span>${esc(t('field.section'))}</span>${body}</div>`;
}

/** The category field: hidden `category`, the shown name, "Change" (the shared window).
 * A proposal's text that is no category yet stays a text (`categoryText`). */
function categoryField(values, opts) {
  const id = values.category === '' || values.category == null ? null : Number(values.category);
  const cat = id == null ? null : state.catById.get(id);
  const none = opts.none || (opts.catAssistant ? 'manual.category_assistant' : 'card.cat_none');
  const text = opts.form === 'prop-edit';
  const value = text ? (cat ? catLabel(cat) : values.categoryText || '') : (cat ? cat.id : '');
  const label = cat ? (text ? catLabel(cat) : catPath(cat)) : text ? values.categoryText || '' : '';
  // (a proposal's category is a text: its label is what changes; elsewhere the id)
  const key = (x) => (text ? String(x.categoryText || '') : String(x.category ?? ''));
  const changed = Boolean(opts.orig) && key(values) !== key(opts.orig);
  return `<div class="fld pfcat" data-pf-cat="${esc(opts.form)}" data-none="${esc(none)}"${changed ? ' data-changed' : ''}><span>${esc(t('field.category'))}</span>${catField({
    value, label, pick: 'pf-cat-pick', v: opts.form, none, fresh: text && !cat && Boolean(values.categoryText),
  })}</div>`;
}

function mountField(value) {
  const opts = MOUNTS.map((m) => `<option value="${m}"${(value || '') === m ? ' selected' : ''}>${esc(m ? t(`mount.${m}`) : t('mount.unknown'))}</option>`).join('');
  return `<label class="fld"><span>${esc(t('card.mount'))}</span><select class="inp" name="mount">${opts}</select></label>`;
}

/** The part's fields as HTML. `values`: see `readPartFields`. Options: form (the caller's
 * `data-form`, also the key of its draft), group ('main' | 'more' | 'all'), fold (the "more"
 * fields behind "More fields"), open (that fold open), nameField (false: the caller draws the
 * name), catAssistant ("let the assistant propose" = empty), sectionNone (a department chip "Assistant" =
 * empty), none (the text of no category),
 * orig (the values at opening: a category changed through the window marks the field), hide
 * (fields left out), rows (of the multi-line fields), after (HTML at the end). */
export function partFieldsHtml(values = {}, opts = {}) {
  const v = {...blank(), ...values};
  const {group = 'all', fold = false, open = false, nameField = true, hide = [], rows = 3, after = ''} = opts;
  const shown = (k) => !hide.includes(k);
  const main = [
    nameField && shown('name') ? field('name', t('field.name'), v.name, null) : '',
    shown('section') ? sectionField(v.section !== '' ? v.section : secOf(state.catById.get(Number(v.category))), opts.form, opts.sectionNone) : '',
    shown('category') ? categoryField(v, opts) : '',
  ].join('');
  // (a text field has no `type`: text is the default, and the old forms drew it so)
  const pair = (a, b) => (a && b ? `<div class="two">${a}${b}</div>` : a + b);
  const more = [
    shown('description') ? field('description', t('field.what'), v.description, 'area', rows) : '',
    pair(shown('manufacturer') ? field('manufacturer', t('card.manufacturer'), v.manufacturer, null) : '', shown('mpn') ? field('mpn', t('card.mpn'), v.mpn, null) : ''),
    pair(shown('package') ? field('package', t('card.package'), v.package, null) : '', shown('mount') ? mountField(v.mount) : ''),
    shown('notes') ? field('notes', t('card.notes'), v.notes, 'area', rows) : '',
    shown('datasheet_url') ? field('datasheet_url', t('field.datasheet_url'), v.datasheet_url, 'url') : '',
    shown('shop_url') ? field('shop_url', t('field.shop_url'), v.shop_url, 'url') : '',
  ].join('');
  const folded = fold ? `<details class="pfmore"${open ? ' open' : ''} data-pf-more="${esc(opts.form || '')}"><summary class="btn quiet">${esc(t('pf.more'))}</summary><div class="col" style="gap:12px">${more}</div></details>` : more;
  if (group === 'main') return main;
  if (group === 'more') return folded + after;
  return main + folded + after;
}

/** The fields as the form sends them, as text (not trimmed: the callers compare and send
 * what is in the field, as before). Missing fields are ''. `categoryText` is the hidden
 * category of a proposal (a label), `category` the id of the others. */
export function readPartFields(data) {
  const out = blank();
  for (const k of ALL) if (data.has(k)) out[k] = String(data.get(k) ?? '');
  if (data.has('category') && !/^\d*$/.test(out.category)) {
    out.categoryText = out.category;
    out.category = '';
  }
  return out;
}

/** The keys whose text differs (the shape of a PATCH or of the card's POST). */
export function partChanges(before = {}, after = {}) {
  const out = {};
  for (const k of ALL) if (k in after && String(after[k] ?? '') !== String(before[k] ?? '')) out[k] = after[k];
  return out;
}

/** The department chips changed: a category of another department goes (in place, no
 * redraw — what was typed stays), and the draft says so. True = handled. */
export function sectionChanged(el) {
  const form = el.closest?.('form[data-form]');
  const box = form?.querySelector('[data-pf-cat]');
  if (!form || el.name !== 'section' || !el.closest('[data-pf-section]')) return false;
  const reg = registry.get(form.dataset.form);
  const hidden = box?.querySelector('input[name=category]');
  const raw = hidden?.value || '';
  // an id, or (a proposal) the "Department → Name" text of a category we have
  const cat = /^\d+$/.test(raw) ? state.catById.get(Number(raw)) : raw ? catByText(raw) : null;
  const changes = {section: el.value};
  // ("left to the assistant" keeps a category: it names the department by itself)
  if (cat && el.value !== '' && secOf(cat) !== String(el.value)) {
    changes.category = '';
    changes.categoryText = '';
    const none = box.dataset.none;
    box.innerHTML = `<span>${esc(t('field.category'))}</span>${catField({value: '', label: '', pick: 'pf-cat-pick', v: form.dataset.form, none})}`;
    box.setAttribute('data-changed', '');
  }
  reg?.patch?.(changes);
  return true;
}

export function makeActions() {
  return {
    // "Change" at the category: the shared window as a form field; the pick goes into the
    // caller's draft, with the department of the picked category.
    'pf-cat-pick': (v) => {
      const name = String(v);
      const form = document.querySelector(`form[data-form="${name}"]`);
      const reg = registry.get(name);
      if (!form || !reg) return false;
      // (a form on a page keeps its typing in the caller's state, not in a sheet)
      reg.sync?.();
      const now = readPartFields(new FormData(form));
      const current = reg.current ? reg.current(now) : /^\d+$/.test(now.category) ? Number(now.category) : null;
      openChooser('cat', {
        mode: 'field', title: t('field.category'), note: reg.note?.() || now.name || '', allowNew: true,
        assistant: Boolean(reg.assistant), proposed: reg.proposed?.() || '', current,
        section: now.section !== '' ? now.section : undefined,
        onPick: (result) => {
          if (result.assistant) { reg.patch({category: ''}); return true; }
          const cat = result.id == null ? null : state.catById.get(result.id);
          const changes = {category: result.id == null ? '' : String(result.id), categoryText: result.label || ''};
          const sec = cat ? secOf(cat) : '';
          if (sec && sections().length > 1 && sec !== now.section) {
            changes.section = sec;
            // The picked category's department wins over a department typed before.
            for (const key of [...(typed || new Map()).keys()]) if (key.startsWith(`${name}|section=`)) typed.delete(key);
          }
          reg.patch(changes);
          return true;
        },
      });
      const typed = live?.typed;
      return undefined;
    },
  };
}

