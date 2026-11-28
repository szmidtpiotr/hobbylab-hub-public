/* The one label sheet, for a part, a box or a unit (spec 2026-11-18, P3.6).
 *
 * A unit's texts come from the unit itself, so its sheet has the template
 * choice, the preview and the roll check, but no text fields.
 *
 * The texts start from the part; every field can be changed before printing.
 * The preview is the very image the printer gets (the hub renders both).
 * Typing does not redraw the sheet: the preview refreshes on its own after a
 * short pause, so the field keeps its focus. Changes are for this print only.
 */

import {backBtn, esc, field, getJson, runWrite, state, toast, loading} from './core.js';
import {t} from './i18n.js';

const lb = {partId: null, boxId: null, unitId: null, back: null, data: null, timer: null, url: '', busy: false, error: ''};
const PREVIEW_DELAY_MS = 300;
const PARAM_SLOTS = 3;
// The roll each template needs, as the printer names it.
const ROLL_OF = {large: '62', bag: '29', strip: '12'};

/** The three requests of the sheet depend on what the label is for. */
function endpoints() {
  if (lb.unitId != null) {
    const base = `/api/hub/units/${lb.unitId}/label`;
    return {preview: `${base}/preview`, print: `${base}/print`};
  }
  return {preview: '/api/hub/labels/preview', print: '/api/hub/labels/print'};
}

function body(form) {
  const data = new FormData(form);
  // The unit endpoints render from the unit: the template is all they take.
  if (lb.unitId != null) return {template: String(data.get('template') || 'strip')};
  const params = [];
  for (let i = 0; i < PARAM_SLOTS; i += 1) params.push(String(data.get(`p${i}`) || ''));
  return {
    ...(lb.boxId != null ? {box_id: lb.boxId} : {part_id: lb.partId}),
    template: String(data.get('template') || 'bag'),
    fields: {
      category: String(data.get('category') || ''),
      name: String(data.get('name') || ''),
      params: params.filter((p) => p.trim()),
      place: String(data.get('place') || ''),
      note: String(data.get('note') || ''),
      legacy_p: String(data.get('legacy_p') || ''),
    },
  };
}

async function post(url, payload) {
  const res = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
  if (!res.ok) {
    let msg = `${res.status}`;
    try { msg = (await res.json()).detail || msg; } catch { /* not JSON */ }
    throw new Error(msg);
  }
  return res;
}

async function refreshPreview(form) {
  const img = document.getElementById('label-img');
  if (!img) return;
  try {
    const blob = await (await post(endpoints().preview, body(form))).blob();
    if (lb.url) URL.revokeObjectURL(lb.url);
    lb.url = URL.createObjectURL(blob);
    img.src = lb.url;
    showError('');
  } catch (error) {
    showError(error.message);
  }
}

function showError(text) {
  lb.error = text;
  const el = document.getElementById('label-err');
  if (el) { el.textContent = text; el.hidden = !text; }
}

function loadedRoll() {
  return String(lb.data?.printer?.media || '');
}

/** The warning when the chosen size does not fit the loaded roll ('' = fine). */
function rollProblem(template) {
  const have = loadedRoll();
  const need = ROLL_OF[template];
  if (!have || have === need) return '';
  return t('label.wrong_roll', {have: have.replace('x', ' × '), need});
}

function showRoll(form) {
  const problem = rollProblem(String(new FormData(form).get('template') || 'bag'));
  const el = document.getElementById('label-roll');
  if (el) { el.textContent = problem; el.hidden = !problem; }
  const button = document.getElementById('label-print');
  if (button) button.disabled = Boolean(problem) || lb.busy;
}

/** Called by hub.js for every keystroke or choice inside the label form. */
export function onLabelInput(form) {
  showRoll(form);
  clearTimeout(lb.timer);
  lb.timer = setTimeout(() => refreshPreview(form), PREVIEW_DELAY_MS);
}

// Name and note are text areas: Enter starts a new line on the label.
function area(name, label, value) {
  return field(name, label, value || '', 'area', 2);
}

function input(name, label, value) {
  return field(name, label, value || '', null);
}

export const sheets = {
  label: () => {
    const d = lb.data;
    if (!d) return `${loading()}`;
    const f = d.fields;
    const chosen = d.suggested || 'bag';
    const tpls = d.templates.map((tp) => `<option value="${tp.id}"${tp.id === chosen ? ' selected' : ''}>${esc(t(`label.tpl.${tp.id}`))} · ${tp.tape_mm} mm</option>`).join('');
    const roll = loadedRoll();
    const loaded = d.printer == null ? t('label.printer_off') : roll ? t('label.loaded', {mm: roll.replace('x', ' × ')}) : t('label.loaded_unknown');
    const params = Array.from({length: PARAM_SLOTS}, (_, i) => input(`p${i}`, t('label.param', {n: i + 1}), f.params[i])).join('');
    const printed = d.labeled ? `<p class="sm mut">${esc(t('label.printed_before', {when: d.labeled.printed_at}))}</p>` : '';
    const isBox = lb.boxId != null;
    const isUnit = lb.unitId != null;
    const title = isUnit ? t('unit.label_title', {label: d.label})
      : isBox ? t('label.title_box', {code: f.number || f.name}) : t('label.title', {n: f.number});
    // A box label has its code and name only: part fields would print empty lines.
    const partFields = isBox || isUnit ? '' : `${input('category', t('label.category'), f.category)}
        ${params}
        ${input('place', t('label.place'), f.place)}
        ${input('legacy_p', t('label.legacy_p'), f.legacy_p)}`;
    const back = lb.back ? backBtn('label-back') : '';
    const texts = isUnit ? `<p class="sm mut">${esc(t('unit.label_hint'))}</p>` : `${area('name', t('label.name'), f.name)}
        ${partFields}
        ${area('note', t('label.note'), f.note)}`;
    return `${back}<h2 class="h2">${esc(title)}</h2>${printed}
      <div class="label-preview"><img id="label-img" alt="${esc(t('label.preview'))}"></div>
      <p class="sm mut">${esc(loaded)}</p>
      <p id="label-roll" class="sm vt"${rollProblem(chosen) ? '' : ' hidden'}>${esc(rollProblem(chosen))}</p>
      <p id="label-err" class="sm vt" hidden></p>
      <form class="col form" data-form="label">
        <label class="fld"><span>${esc(t('label.template'))}</span><select class="inp" name="template" data-nodirty>${tpls}</select></label>
        ${texts}
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit" id="label-print"${rollProblem(chosen) ? ' disabled' : ''}>${esc(t('label.print'))}</button></div>
      </form>`;
  },
};

export const forms = {
  label: async () => {
    const form = document.querySelector('form[data-form="label"]');
    const button = document.getElementById('label-print');
    // busy: a second tap or Enter while the request runs; no data: the sheet is already gone.
    if (!form || lb.busy || !lb.data) return;
    const problem = rollProblem(String(new FormData(form).get('template') || 'bag'));
    if (problem) { showError(problem); return; }
    lb.busy = true;
    if (button) button.disabled = true;
    // The outcome of the print is a toast; the sheet's red line is only for what is wrong before it.
    const sent = await runWrite(async () => { await post(endpoints().print, body(form)); return true; },
      {lock: 'label:print', onError: (error) => toast(t('label.print_failed', {msg: error.message}), true)});
    if (sent) {
      toast(t('label.sent'));
      state.sheet = null;
      lb.data = null;
      if (lb.partId != null) hooksAfterPrint();
    }
    lb.busy = false;
    if (button && form.isConnected) showRoll(form);
  },
};

let afterPrint = () => {};
function hooksAfterPrint() { afterPrint(); }

export async function openLabel({partId = null, boxId = null, unitId = null, back = null}) {
  lb.partId = partId;
  lb.boxId = boxId;
  lb.unitId = unitId;
  lb.back = back;
  lb.data = null;
  const url = unitId != null ? `/api/hub/units/${unitId}/label/defaults`
    : `/api/hub/labels/defaults?${boxId != null ? `box_id=${boxId}` : `part_id=${partId}`}`;
  try {
    lb.data = await getJson(url);
  } catch (error) {
    toast(error.message, true);
    return;
  }
  const id = unitId != null ? `unit-${unitId}` : boxId != null ? `box-${boxId}` : partId;
  state.sheet = {kind: 'label', id, back};
  setTimeout(() => {
    const form = document.querySelector('form[data-form="label"]');
    if (form) refreshPreview(form);
  }, 0);
}

/** `reload` refreshes the part card after a print (its "labelled" mark). */
export function makeActions(reload) {
  afterPrint = reload;
  return {
    // `data-v` names the part (the card's own button, the "print a label?" sheet).
    'label-open': async (v) => openLabel({partId: v ? Number(v) : state.card.id}),
    // A box label (Piotr, 2026-11-19): the box code and name, a QR to the box.
    // `data-from="box-quick"`: it replaced the box's quick sheet, Back returns to it.
    'label-open-box': async (v, el) => openLabel({boxId: Number(v), back: el?.dataset.from === 'box-quick' ? 'box-quick' : null}),
    'label-back': () => {
      if (lb.back === 'box-quick' && lb.boxId != null) state.sheet = {kind: 'box-quick', box: lb.boxId};
    },
  };
}
