/* "Note for the assistant" on the part card: the person writes what they know
 * about a part that is already in the inventory ("it is an LM2596, not an
 * LM2576") and asks for the analysis again. The hub makes a `review` job and
 * wakes the assistant; the assistant looks at the card and its photos again,
 * takes the note as a fact and corrects the card.
 *
 * The note is typed in a sheet, not in the card itself: the card redraws while
 * the assistant works and would wipe text typed into it.
 */

import {confirmTap, esc, secHead, getJson, guarded, hooks, icon, send, state, toast, when} from './core.js';
import {t} from './i18n.js';
import {wakeToast} from './settings.js';

const review = {partId: null, data: null, error: '', timer: 0};

/** The newest request that was not called off (a replaced note is called off). */
const latest = () => (review.data?.jobs || []).find((j) => !j.cancelled);
const busy = (job) => job && (job.state === 'open' || job.state === 'taken');

/** Read the part's review jobs again; while one runs, watch it (the badge
 * "the assistant is analysing" shows). Also after a review job came through the chat. */
export async function loadReview(partId) {
  review.partId = partId;
  try {
    review.data = await getJson(`/api/hub/parts/${partId}/review`);
    review.error = '';
  } catch (error) {
    review.data = null;
    // 400: the inventory is not the hub's own database — no assistant here.
    review.error = error.status === 400 ? 'off' : error.message;
  }
  watch(partId);
  hooks.render();
}

/** While the assistant has the note, look every few seconds; when it is done,
 * load the card again so the corrected fields show without a page reload. */
function watch(partId) {
  clearTimeout(review.timer);
  if (!busy(latest())) return;
  review.timer = setTimeout(async () => {
    if (state.card?.id !== partId || review.partId !== partId) return;
    const before = latest()?.state;
    const out = await getJson(`/api/hub/parts/${partId}/review`).catch(() => null);
    if (!out || state.card?.id !== partId) return;
    review.data = out;
    const now = latest();
    // Redrawn every tick: the elapsed time on the chip moves.
    if (busy(now)) { watch(partId); hooks.render(); return; }
    toast(t(now?.state === 'done' ? 'review.done' : 'review.failed'));
    hooks.reloadCard?.(partId);
    hooks.render();
  }, 3000);
}

/** "The assistant is analysing · 0:35" with a turning ring — on the card's
 * head and on the folded note, so a running job is seen at once (owner,
 * 2026-11-24: "I cannot see whether it works"). */
function busyChip(job) {
  const s = Math.max(0, Math.round((Date.now() - Date.parse(job.created_at || '')) / 1000)) || 0;
  const took = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  return `<span class="chip no aibusy"><span class="ring sm" aria-hidden="true"></span>${esc(t(job.state === 'open' ? 'review.st.open' : 'review.st.taken'))} · ${took}</span>`;
}

/** Can a review with a note be asked for now? The same condition the old
 * "Write a note and analyse again" button had: the review state of this part is
 * known, the inventory has the assistant, and the assistant has not taken a job. */
export function canReview(card) {
  if (review.partId !== card.id || !(review.data || review.error)) return false;
  return review.error !== 'off' && latest()?.state !== 'taken';
}

export function reviewBadge(card) {
  if (review.partId !== card.id) return '';
  const job = latest();
  return job && busy(job) ? busyChip(job) : '';
}

function jobBlock(job) {
  if (!job) return `<p class="sm mut">${esc(t('review.hint'))}</p>`;
  const chip = {
    open: ['no', t('review.st.open')],
    taken: ['no', t('review.st.taken')],
    done: ['ck', t('review.st.done', {at: when(job.updated_at)})],
    failed: ['no', t('review.st.failed')],
  }[job.state] || ['no', job.state];
  const answer = job.answer;
  return `<div class="row wrap" style="gap:8px"><span class="chip ${chip[0]}">${esc(chip[1])}</span>
      ${job.state === 'open' ? `<button class="btn quiet" data-act="review-cancel" data-v="${job.id}">${esc(t('common.call_off'))}</button>` : ''}</div>
    <p class="sm"><span class="mut">${esc(t('review.your_note'))}</span> ${esc(job.note)}</p>
    ${answer && job.state !== 'open' ? `<p class="sm"><span class="mut">${esc(t('review.answer'))}</span> ${esc(answer)}</p>` : ''}`;
}

// Part ids whose AI note is unfolded. Folded by default (Piotr 2026-11-20):
// the assistant's text is there to be read on demand, not to greet every card.
const unfolded = new Set();

/** "AI assistant note" in the card's main column, in place of the old "Notes":
 * the card's notes (mostly written by the assistant) and the person's last note
 * for the assistant with its answer — one folded field. "Analyse again with a
 * note" is a job of the card's "Asystent" control (stage 3B, P3.13). */
export function aiNoteSection(card) {
  if (review.partId !== card.id) loadReview(card.id);
  const ready = review.partId === card.id && Boolean(review.data || review.error);
  const off = review.error === 'off';
  const job = ready ? latest() : null;
  if (!card.notes && (off || !ready)) return '';
  const open = unfolded.has(card.id);
  const status = job && busy(job) ? busyChip(job) : '';
  const body = [
    card.notes ? `<p class="notes sm">${esc(card.notes)}</p>` : '',
    off ? '' : (review.error ? `<p class="sm mut">${esc(review.error)}</p>` : jobBlock(job)),
  ].join('');
  return `<section class="card col pnotes" style="gap:8px">
    ${secHead({id: 'notes', act: 'ai-note-fold', v: card.id, title: esc(t('ai_note.title')), open, status})}
    <div class="col" id="sec-notes" style="gap:10px;margin-top:2px"${open ? '' : ' hidden'}>${body}</div></section>`;
}

export const sheets = {
  'review-note': () => {
    const job = latest();
    const draft = job?.state === 'open' ? job.note : '';
    return `<h2 class="h2">${esc(t('review.title'))}</h2>
      <p class="sm mut">${esc(t('review.sheet_hint'))}</p>
      <form class="col form" data-form="review-note">
        <label class="fld"><span>${esc(t('review.note_label'))}</span>
          <textarea class="inp" name="note" rows="5" maxlength="2000" required placeholder="${esc(t('review.placeholder'))}">${esc(draft)}</textarea></label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${icon('spark')}${esc(t('review.submit'))}</button></div>
      </form>`;
  },
};

export const forms = {
  'review-note': async (data) => {
    const id = state.card.id;
    const note = String(data.get('note') || '').trim();
    if (!note) return;
    const out = await guarded(() => send('POST', `/api/hub/parts/${id}/review`, {note}));
    if (!out) return;
    state.sheet = null;
    review.partId = id;
    review.data = {jobs: out.jobs};
    wakeToast(out);
    watch(id);
  },
};

export const actions = {
  // From the "Asystent" fallback menu (the chat cannot work): the same sheet as before.
  'review-note': () => { state.sheet = {kind: 'review-note'}; },
  'ai-note-fold': (v) => { const id = Number(v); if (unfolded.has(id)) unfolded.delete(id); else unfolded.add(id); },
  // The card redraws every 3 s while the assistant works: the armed state survives that (core.js).
  'review-cancel': async (v, el) => {
    if (!confirmTap(el)) return false;
    const out = await guarded(() => send('DELETE', `/api/hub/review-jobs/${Number(v)}`), t('review.cancelled'));
    if (out) { review.data = out; clearTimeout(review.timer); }
  },
};
