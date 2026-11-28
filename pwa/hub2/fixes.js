/* Card fixes proposed by external agents (P9.5, ADR-049).
 *
 * The same open questions the hub always had (source `ext:<key>`, action `card_fix`), now shown
 * where they belong: a block on the part card, a summary line and a review in the chat, a filter
 * on the inventory list. Reading is `GET /api/hub/parts/<id>/fix-proposals` and
 * `GET /api/hub/fix-proposals`; ANSWERING is the questions' own endpoint (choice 0 = do it,
 * 1 = no), so the History batch and "Undo" are exactly what the chat always did.
 *
 * This module has no screen of its own: card.js draws `fixesSection`, chat.js the review and
 * find.js the list filter. Rows and the source link are drawn here once for both. */

import {esc, getJson, hooks, send, state, toast} from './core.js';
import {language, t} from './i18n.js';

const Q_API = '/api/hub/questions';
const lang = () => (language() === 'en' ? 'en' : 'pl');

/** Parts that have an open proposal (the list filter) and the cheap totals; refreshed lazily. */
export const fixIds = new Set();
export const totals = {total: 0, agents: [], ids: [], at: 0};
const listeners = new Set();
let loadingTotals = false;

/** Something that must redraw when the set of open proposals changes (the chat summary). */
export const onFixesChanged = (fn) => listeners.add(fn);

/** Read the totals (no rows). `maxAge`: skip when read less than this many ms ago. */
export async function loadFixTotals(maxAge = 0) {
  if (loadingTotals || Date.now() - totals.at < maxAge) return;
  loadingTotals = true;
  try {
    const out = await getJson(`/api/hub/fix-proposals?detail=0&lang=${lang()}`);
    const was = JSON.stringify([totals.ids, [...fixIds]]);
    Object.assign(totals, {total: out.total || 0, agents: out.agents || [], ids: out.ids || [], at: Date.now()});
    fixIds.clear();
    for (const id of out.part_ids || []) fixIds.add(id);
    if (was !== JSON.stringify([totals.ids, [...fixIds]])) {
      for (const fn of listeners) fn();
      hooks.render?.();
    }
  } catch {
    totals.at = Date.now(); // not the hub's own database, or offline: ask again later
  } finally {
    loadingTotals = false;
  }
}

/* --- the proposals of the open card ------------------------------------------------------ */

const card = {id: null, list: [], busy: new Set(), note: new Map()};

export async function loadFixes(partId) {
  card.id = partId;
  try {
    const out = await getJson(`/api/hub/parts/${partId}/fix-proposals?lang=${lang()}`);
    if (card.id !== partId) return;
    card.list = out.proposals || [];
  } catch {
    if (card.id === partId) card.list = [];
  }
  hooks.render?.();
}

/** After an answer or an undo anywhere: the card, its proposals, the totals, the chat. */
export function fixesChanged() {
  loadFixTotals();
  for (const fn of listeners) fn();
  if (state.card?.id) hooks.reloadCard?.(state.card.id); // openCard reads the proposals again
}

/* --- shared drawing ------------------------------------------------------------------------ */

export function sourceHtml(src) {
  if (!src?.url) return '';
  return `<p class="fix-src">${esc(t('fix.source'))} <a href="${esc(src.url)}" target="_blank" rel="noopener" title="${esc(src.url)}">${esc(src.domain || src.url)}</a></p>`;
}

/** One row per field: "was -> will be", additions (datasheet, shops, substitutes) with a plus. */
export function rowsHtml(rows, cls = '') {
  if (!rows?.length) return '';
  const items = rows.map((r) => {
    if (r.kind === 'add') {
      const what = r.url
        ? `<a href="${esc(r.url)}" target="_blank" rel="noopener" title="${esc(r.url)}">${esc(r.field === 'datasheet_url' ? r.url.replace(/^https?:\/\/(www\.)?/, '').split('/')[0] : r.after)}</a>`
        : esc(r.after);
      return `<li class="fix-row add"><span class="f">${esc(r.label)}</span><span class="fix-chg"><span class="fix-plus" title="${esc(t('fix.add'))}">+</span> <span class="fix-will">${what}</span></span></li>`;
    }
    const was = r.before ? esc(r.before) : `<i>${esc(t('fix.empty'))}</i>`;
    const will = r.after ? esc(r.after) : `<i>${esc(t('fix.empty'))}</i>`;
    return `<li class="fix-row"><span class="f">${esc(r.label)}</span><span class="fix-chg"><span class="fix-was" title="${esc(r.before || '')}">${was}</span> <span class="fix-arr" aria-label="${esc(t('fix.becomes'))}">→</span> <span class="fix-will" title="${esc(r.after || '')}">${will}</span></span></li>`;
  }).join('');
  return `<ul class="fix-rows${cls ? ` ${cls}` : ''}" aria-label="${esc(t('fix.changes'))}">${items}</ul>`;
}

/* --- answering (the questions' own endpoint) ------------------------------------------------ */

/** Zrób (0) or Nie (1). Resolves to {ok, out} or {ok: false, error, status}. Toasts the result, with "Undo" after a change. */
export async function answerFix(id, choice, {quiet = false} = {}) {
  if (card.busy.has(id)) return {ok: false};
  card.busy.add(id);
  card.note.delete(id);
  hooks.render?.();
  try {
    const out = await send('POST', `${Q_API}/${id}/answer`, {choice, lang: lang()});
    card.busy.delete(id);
    if (!quiet) {
      if (choice === 0 && out.question?.can_undo) {
        toast(t('fix.done'), false, {label: t('hist.undo'), act: 'fix-undo', v: String(id)});
      } else toast(t(choice === 0 ? 'fix.done_plain' : 'fix.refused'));
    }
    if (choice === 0) hooks.refreshData?.();
    fixesChanged();
    return {ok: true, out};
  } catch (error) {
    card.busy.delete(id);
    const text = error.status === 400 && error.body?.detail ? error.body.detail
      : [404, 409].includes(error.status) ? (error.body?.detail || t('chat.err.api')) : t(error.status ? 'chat.err.api' : 'chat.err.offline');
    card.note.set(id, text);
    if ([404, 409].includes(error.status)) fixesChanged();
    hooks.render?.();
    return {ok: false, error: text, status: error.status || 0};
  }
}

async function undoFix(id) {
  try {
    await send('POST', `${Q_API}/${id}/undo`, {lang: lang()});
    toast(t('fix.undone'));
    hooks.refreshData?.();
  } catch (error) {
    toast(error.body?.detail || t('chat.err.api'), true);
  }
  fixesChanged();
}

/* --- the block on the part card -------------------------------------------------------------- */

function itemHtml(p) {
  const busy = card.busy.has(p.id);
  const dis = busy ? ' disabled aria-busy="true"' : '';
  const [yes, no] = [p.answers?.[0] || t('fix.do'), p.answers?.[1] || t('fix.no')];
  const err = card.note.get(p.id);
  return `<div class="fix-item" data-qid="${p.id}" role="group" aria-label="${esc(t('fix.title', {name: p.agent?.name || ''}))}">
    <b class="fix-title">${esc(t('fix.title', {name: p.agent?.name || ''}))}</b>
    ${rowsHtml(p.rows, 'full')}
    ${p.note ? `<p class="fix-note"><span class="mut">${esc(t('fix.note'))}</span> ${esc(p.note)}</p>` : ''}
    ${sourceHtml(p.source)}
    <div class="row wrap fix-act"><button type="button" class="btn pri" data-act="fix-answer" data-v="${p.id}:0"${dis}>${esc(yes)}</button>
      <button type="button" class="btn" data-act="fix-answer" data-v="${p.id}:1"${dis}>${esc(no)}</button></div>
    ${err ? `<p class="chat-card-err" role="alert">${esc(err)}</p>` : ''}</div>`;
}

/** The block "Proposal of fixes from <agent>" for every open proposal about this part; '' without any. */
export function fixesSection(c) {
  if (card.id !== c.id || !card.list.length) return ''; // openCard reads them (loadFixes)
  return `<section class="card col fixes" style="gap:14px" aria-label="${esc(t('fix.block'))}">
    ${card.list.map(itemHtml).join('')}</section>`;
}

export const actions = {
  'fix-answer': (v) => {
    const [id, choice] = String(v).split(':').map(Number);
    answerFix(id, choice);
  },
  'fix-undo': (v) => { undoFix(Number(v)); },
};

hooks.fixesChanged = fixesChanged;
