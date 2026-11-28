/* Part card: reading (step U1) and editing (step U2).
 *
 * Every write goes to the same endpoints Warsztat uses and gets the fresh
 * card back, list row included — the list swaps that one row instead of
 * loading the whole inventory again.
 */

import {
  backBtn, backLink, bigThumb, boxChip, secHead, boxTip, copyText, dropRow, esc, field, fold, getJson, guarded, hideToast, hooks, icon, partRow, qtyChip, rating, replaceRow, seenPart, send, state, thumb, toast, undoToast, loading,
} from './core.js';
import {language, money, number, t} from './i18n.js';
import {BASE} from './base.js';
import {isBagBox, loadPlan, moveMotion, suggestBox, planDone, planFor} from './boxes.js';
import {openPlace, partSuggest, placeSummary} from './choose-place.js';
import {wakeToast} from './settings.js';
import {MENUS, menuTrigger} from './menu.js';
import {workingList} from './find.js';
import {openChooser} from './choose.js';
import {partFieldsHtml, registerPartForm} from './part-form.js';
import {qtyControl} from './qty.js';
import {animateNext, shareNext} from './fx.js';
import {blogItem} from './blog.js';
import {unitsSection} from './units.js';
import {icTestSection} from './ictest.js';
import {actions as pinActions, askLink, canDescribePins, forms as pinForms, loadPins, pinsSection, sheets as pinSheets} from './pins.js';
import {actions as reviewActions, aiNoteSection, canReview, forms as reviewForms, loadReview, reviewBadge, sheets as reviewSheets} from './review.js';
import {chatOffReason, chatReady, openChat} from './chat.js';
import {actions as fixActions, fixesSection, loadFixes} from './fixes.js';
import {placeLine} from './pbox.js';
import {actions as insideActions, canMount, forms as insideForms, insideSection, sheets as insideSheets} from './inside.js';


export async function openCard(id, force = false) {
  if (!force && state.card?.id === id) return;
  if (!force) seenPart(id);
  if (state.card?.id !== id) {
    state.card = null;
    state.photo = 0;
  }
  state.cardError = '';
  const fresh = !state.card;
  try {
    state.card = await getJson(`/api/warsztat/parts/${id}`);
    replaceRow(state.card.row);
    if (fresh) state.photo = Math.max(0, (state.card.photos || []).findIndex((p) => p.main));
    loadAst(id);
    loadFixes(id);
  } catch (error) {
    state.cardError = error.status === 404 ? t('card.missing') : t('state.error', {msg: error.message});
  }
  hooks.render();
}
// The "Note for the assistant" section reloads the card when the analysis is done.
hooks.reloadCard = (id) => openCard(id, true);

/* --- what the assistant holds on this part, and when it last changed it (P8.8) ------
 * `locks`: open jobs by the card's job names (review | rate | datasheet | pins), each
 * {since, hhmm}; `stamp`: UTC time of the assistant's last change. From
 * GET /api/hub/parts/<id>/assistant-state; quiet when the hub has no assistant (400). */
const ast = {id: null, locks: {}, stamp: null, timer: 0};

export async function loadAst(id) {
  clearTimeout(ast.timer);
  try {
    const out = await getJson(`/api/hub/parts/${id}/assistant-state`);
    if (state.card?.id !== id) return;
    Object.assign(ast, {id, locks: out.locks || {}, stamp: out.stamp || null});
  } catch {
    Object.assign(ast, {id, locks: {}, stamp: null});
  }
  // While something is locked, look again every few seconds: the lock ends when the assistant does.
  if (Object.keys(ast.locks).length) {
    ast.timer = setTimeout(() => { if (state.card?.id === id) loadAst(id); }, 5000);
  }
  hooks.render();
}
hooks.assistantRefresh = () => { if (state.card?.id) loadAst(state.card.id); };
const locksOf = (card) => (ast.id === card?.id ? ast.locks : {});

/** "26.11, 20:43" — the assistant's last change to the part, quietly, in the card's header. */
function assistantStamp(card) {
  if (ast.id !== card.id || !ast.stamp) return '';
  const at = new Date(ast.stamp).toLocaleString(language(), {day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'});
  return `<span class="sm mut aistamp" data-tip="${esc(t('card.ast_stamp_tip'))}">${esc(t('card.ast_stamp', {at}))}</span>`;
}

/** After a job for the assistant (rating, datasheet): look at the part every
 * few seconds and show the result as soon as it lands — no page reload. */
let watching = 0;
function cardMark(card) {
  return JSON.stringify([card.rating, card.datasheets, card.datasheet, card.offers, card.params, card.photos?.length]);
}
function watchCard(id) {
  const run = ++watching;
  const before = state.card?.id === id ? cardMark(state.card) : '';
  let tries = 0;
  const tick = async () => {
    if (run !== watching || state.card?.id !== id || tries++ >= 60) return;
    const card = await getJson(`/api/warsztat/parts/${id}`).catch(() => null);
    if (run !== watching || state.card?.id !== id) return;
    if (card && cardMark(card) !== before) {
      useCard(card);
      toast(t('card.assistant_done'));
      hooks.render();
      return;
    }
    setTimeout(tick, 4000);
  };
  setTimeout(tick, 4000);
}

function useCard(card) {
  state.card = card;
  replaceRow(card.row);
}

/* --- "Asystent": one control for the assistant's jobs (stage 3B, P3.13) ------ */

/** The jobs the assistant can take for this part now, in the card's order. Each
 * is available on exactly the condition its old button was shown on (A.6 of
 * docs/przyciski-hub2.md); both the chat's chips and the fallback menu use this.
 * `act` = the old button's action (the fallback menu runs it unchanged). */
export function assistantJobs(card) {
  if (!card) return [];
  const stock = card.stock || [];
  const rated = Boolean(card.rating);
  const locks = locksOf(card);
  return [
    {job: 'review', note: true, act: 'review-note', icon: 'spark',
      label: t('chat.job.review'), item: t('menu.assistant_review'), on: canReview(card) || Boolean(locks.review)},
    {job: 'rate', note: false, act: 'rate-again', icon: 'spark',
      label: t(rated ? 'chat.job.rate_again' : 'chat.job.rate'), on: card.section?.mode !== 'capability'},
    {job: 'datasheet', note: false, act: 'ast-datasheet-one', icon: 'file',
      label: t('chat.job.datasheet'), on: !card.datasheets?.length && card.datasheet !== 'none'},
    {job: 'pins', note: false, act: 'pins-describe', icon: 'chip',
      label: t('chat.job.pins'), on: canDescribePins(card)},
    // The part has stock and not all of it is mounted in a thing (the old "?" by
    // the box code, "Ask again" and "Ask the assistant which box").
    {job: 'box', note: false, act: 'part-suggest', v: card.id, icon: 'box',
      label: t('chat.job.box'), on: stock.some((s) => s.host == null)},
  ].filter((j) => j.on).map((j) => {
    // An open job of this kind: the control says since when instead of queuing a second one.
    const held = locks[j.job === 'datasheet' ? 'datasheet' : j.job];
    return held ? {...j, busy: held.hhmm || '…'} : j;
  });
}

// The chat asks for the chips of the part it offered them for (they follow the card's state).
hooks.assistantChips = (id) => (state.card?.id === id ? assistantJobs(state.card).map(({job, label, note, busy}) => ({job, label, note, busy})) : null);

/** The header button. Without a chat and without a job there is nothing behind it. */
function assistantButton(card) {
  const ready = chatReady();
  if (!ready && !assistantJobs(card).length) return '';
  return `<button type="button" class="btn" data-act="assistant" data-v="${card.id}" data-menu-anchor
      aria-haspopup="${ready ? 'dialog' : 'menu'}" aria-expanded="false" ${ready ? 'aria-controls="chat-panel"' : 'aria-controls="menu-pop"'}
      data-tip="${esc(t('card.assistant_tip'))}">${icon('spark')}<span>${esc(t('card.assistant'))}</span></button>`;
}

/** The chat cannot work: the same jobs as a plain menu of the old actions. */
MENUS.assistant = (v) => {
  const [id] = String(v).split(':');
  const card = state.card && state.card.id === Number(id) ? state.card : null;
  const jobs = assistantJobs(card);
  return {title: t('card.assistant'), items: [
    {note: t('menu.assistant_off', {reason: chatOffReason()}), hidden: !jobs.length},
    // A job in progress is a quiet, inert line: "… — w toku od 14:02".
    ...jobs.map((j) => (j.busy
      ? {label: t('card.job_busy', {job: j.item || j.label, at: j.busy}), icon: j.icon}
      : {act: j.act, v: j.v, label: j.item || j.label, icon: j.icon})),
  ]};
};

/** What a confirmed job of the chat leaves on the card: the same as after the
 * old button (its handler's follow-up, reused). */
hooks.chatDone = (proposal, partId) => {
  const id = Number(partId ?? /#(\d+)\)\??$/.exec(proposal?.title || '')?.[1]);
  if (!id) return;
  const open = state.card?.id === id;
  if (open) loadAst(id);
  switch (proposal.kind) {
    case 'rate_part':
    case 'find_datasheet':
      watchCard(id);
      break;
    case 'review_part':
      if (open) loadReview(id);
      break;
    case 'describe_pins':
      if (open) loadPins(id);
      break;
    case 'suggest_box':
      if (proposal.handle?.suggestion) showBoxAnswer(proposal.handle.suggestion);
      break;
    default:
  }
};

async function write(method, path, body, done = '') {
  const id = state.card.id;
  const card = await guarded(() => send(method, `/api/warsztat/parts/${id}${path}`, body), done);
  if (card) useCard(card);
  return card;
}

/* --- view ---------------------------------------------------------------- */

/** Where a parameter came from (mock-up 08): "TME", "TESTER", "ME", "ASSISTANT". */
function srcLabel(src) {
  if (!src) return '';
  const text = src.kind === 'supplier' ? src.name : t(`card.src.${src.kind}`);
  const cls = {tester: ' tst', agent: ' ai'}[src.kind] || '';
  return `<span class="src${cls}">${esc(text)}</span>`;
}

function quantityBlock(card) {
  const r = card.row;
  const stock = card.stock || [];
  const total = stock.reduce((sum, s) => sum + (Number(s.q.n) || 0), 0);
  const single = stock.length <= 1;
  // The shared quantity control (stage 5, P5.2) in the card's own form: "Save" or Enter in
  // the number sends the same request as before; the kind is a radio, so changing it draws nothing.
  const kind = r.q.k === 'none' ? 'exact' : r.q.k;
  const editor = single
    ? `<form class="row wrap qedit" data-form="card-qty" autocomplete="off">
         ${qtyControl({kind, n: r.q.n ?? ''}, {chips: false, stepper: false, hint: false, id: 'qn'})}
         <button class="btn" type="submit">${esc(t('card.save'))}</button>
         ${stock.length ? `<button type="button" class="btn lowtoggle" data-act="low" aria-pressed="${r.low ? 'true' : 'false'}">${icon('alert')}<span>${esc(t('card.low_on'))}</span></button>` : ''}
       </form>`
    : `<p class="sm mut">${esc(t('card.q.per_box'))}</p>`;
  const back = canPutBack(card) ? `<button class="btn${canTake(card) ? '' : ' pri'}" data-act="put-back">${icon('plus')}${esc(t('card.put_back_one'))}</button>` : '';
  // Both buttons stay together: if they do not fit beside the amount, they wrap as a pair.
  const take = canTake(card) || back ? `<span class="row takes">${canTake(card) ? `<button class="btn pri" data-act="take">${icon('minus')}${esc(t('card.take_one'))}</button>` : ''}${back}</span>` : '';
  return `<section class="card col" data-k="qty" style="gap:12px"><span class="lbl">${esc(t('card.quantity'))}</span>
    <div class="row wrap">${qtyChip(r.q, r.low, true)}
      ${stock.length ? `<span class="mut">${esc(t('card.pieces_in_boxes', {n: number(total), b: stock.length}))}</span>` : ''}${take}</div>
    ${stock.length ? '' : `<p class="mut sm">${esc(t('card.no_stock'))}</p>`}
    ${editor}
    </section>`;
}

/** Phone: where the part lies and "Took one", pinned under the top bar, so
 * neither needs scrolling past the photo (P1.4). Thin on purpose — the photo
 * stays the main element below it. Hidden on a desk by the stylesheet. */
function placeStrip(card) {
  const stock = card.stock || [];
  if (!stock.length) return '';
  const first = stock[0];
  const code = first.host != null
    ? t('chip.inside', {name: first.host_name || `#${first.host}`})
    : first.box != null ? String(first.code).split('/').join(' / ') : '';
  const where = code ? `<b class="stripcode">${esc(code)}</b>` : boxChip('');
  const more = stock.length > 1 ? `<span class="chip">${esc(t('card.strip_more', {n: stock.length - 1}))}</span>` : '';
  const take = canTake(card) ? `<button class="btn pri" data-act="take">${icon('minus')}${esc(t('card.take_one'))}</button>` : '';
  return `<div class="cardstrip" role="group" aria-label="${esc(t('card.strip_label'))}"><span class="stripwhere">${where}${more}</span>${take}</div>`;
}

/** "Checked" says where it goes when a list is behind the card (P1.1). */
function checkedLabel(card) {
  const ahead = nextInList(card.id);
  if (!ahead) return t('card.mark_checked');
  return t(ahead.next == null ? 'card.mark_checked_end' : 'card.mark_checked_next');
}

/** A part number (#742) or a bag number (P764): a click copies it. */
function copyChip(kind, text) {
  const what = kind === 'no' ? t('tip.part_no', {n: text.replace('#', '')}) : t('tip.bag', {code: text});
  return `<button type="button" class="chip ${kind} copyable" data-act="copy-text" data-v="${esc(text)}" aria-label="${esc(t('card.copy_number', {text}))}" data-tip="${esc(`${what} ${t('tip.click_copy')}`)}">${esc(text)}</button>`;
}

const canTake = (card) => (card.stock || []).some((s) => s.q.k === 'exact' && Number(s.q.n) > 0);
// Putting one back follows the rule of taking (same server entry choice): a counted
// amount only — zero counts, "all taken" is exactly when a piece comes back (P1.3).
const canPutBack = (card) => (card.stock || []).some((s) => s.q.k === 'exact');

/** Is a working list or filtered list behind this card? Find's own search or
 * filters, and only when the card was reached from Find (P1.1). */
function listBehind() {
  return state.peek ? location.hash.startsWith('#/find') : state.fromFind;
}

/** The part after this one in the list worked through in Find. `null` = no list
 * behind the card (or the part is not in it); otherwise `{next, left}`, where
 * `next` is null at the end of the list. */
function nextInList(id) {
  if (!listBehind()) return null;
  const list = workingList();
  const at = list ? list.indexOf(id) : -1;
  if (at < 0) return null;
  return {next: list[at + 1] ?? null, left: list.length - at - 1};
}

/** A box code in large type, "M06 / 03" for a compartment, with its path under it.
 * In a collecting container (ADR-043) the bag follows: "K01 → bag #770". */
function bigCode(s, extra = '', partId = null) {
  // Mounted inside another thing (ADR-044): that thing is the place.
  if (s.host != null) {
    return `<div class="col grow loc"><div class="row codeline"><a class="loccode hostcode" href="#/part/${s.host}" data-act="peek-full">${esc(t('chip.inside', {name: s.host_name || `#${s.host}`}))}</a>${extra}</div>
      <span class="sm mut clamp1">${esc(t('card.mounted_hint'))}</span></div>`;
  }
  if (s.box == null) return `<div class="col grow loc"><div class="row codeline">${boxChip('')}${extra}</div></div>`;
  const box = state.boxById.get(s.box);
  const path = box?.path || '';
  const bag = partId != null && isBagBox(box) ? `<b class="loccode bagno">→ ${esc(t('card.in_bag', {n: partId}))}</b>` : '';
  return `<div class="col grow loc"><div class="row codeline"><b class="loccode" data-tip="${esc(boxTip(s.code))}">${esc(String(s.code).split('/').join(' / '))}</b>${bag}${extra}</div>
      ${path && path !== s.code ? `<span class="sm mut clamp1">${esc(path)}</span>` : ''}</div>`;
}

// "Where it is" leads the card: the box in large type and "Took one" next to
// it, because finding the part and taking one is what the card is opened for.
function whereBlock(card) {
  const stock = card.stock || [];
  // "Is this still the right box?" is the "Suggest a box" job of the header's
  // "Asystent" control (stage 3B, P3.13). "Took one" is in the quantity block.
  // One place: the amount and the bag number are in "Quantity" and under the
  // name already (owner, 2026-11-20). Several places: each keeps its own.
  const many = stock.length > 1;
  const right = (i) => (i === 0 && card.labeled ? `<span class="grow"></span>${labeledChip(card)}` : '');
  const lots = stock.map((s, i) => `<div class="lot">
      <div class="row lotmain">${bigCode(s, right(i), card.id)}</div>
      ${many || s.note ? `<div class="row wrap lotmeta">${many ? qtyChip(s.q, s.low) : ''}
        ${many && s.label ? copyChip('pt', s.label) : ''}
        ${s.note ? `<span class="sm mut">${esc(s.note)}</span>` : ''}</div>` : ''}
      <div class="row lotbtns">${placeControl(s, i)}</div>
      ${s.desc && !inNotes(card, s.desc) ? `<p class="sm mut lotdesc">${esc(s.desc)}</p>` : ''}</div>`).join('');
  return `<section class="card col where" data-k="where" style="gap:10px"><span class="lbl">${esc(t('card.where'))}</span>
    ${lots || `<div class="lot"><div class="row lotmain">${bigCode({box: null}, card.labeled ? `<span class="grow"></span>${labeledChip(card)}` : '')}</div>
      <div class="row lotbtns">${placeControl({box: null, host: null}, 0)}</div></div>`}
    ${placeLine(card)}
    ${stock.every((s) => s.box != null || s.host != null) && stock.length ? '' : suggestion(card)}</section>`;
}

/** One control per stock row (stage 3B, P3.12): mounted in a thing → "Take out…";
 * in no box → "Put in a box…" (the picker opens at once); in a box → "Change
 * place…", a menu of move / take out / add a second place. */
function placeControl(s, i) {
  if (s.host != null) {
    return `<button type="button" class="btn" data-act="inside-out" data-v="${s.id}">${esc(t('card.place_take_out'))}</button>`;
  }
  if (s.box == null) {
    return `<button type="button" class="btn" data-act="put-box">${icon('box')}<span>${esc(t('card.put_in_box'))}</span></button>`;
  }
  return menuTrigger('place', `${s.box}:${i}`, {label: t('card.place_change'), icon: 'box'});
}

MENUS.place = (v) => {
  const [box, i] = String(v).split(':').map(Number);
  return {title: t('card.place_change'), items: [
    {act: 'move-box', v: box, label: t('card.place_menu.move'), icon: 'move'},
    {act: 'unbox', v: box, label: t('card.place_menu.unbox'), icon: 'close'},
    {act: 'put-box', label: t('card.place_menu.add'), icon: 'plus', hidden: i !== 0},
  ]};
};

/** The "⋯" menu of the card (A.3 of docs/przyciski-hub2.md): rare and dangerous
 * actions. Every item keeps the data-act (and handler) it had in the old bottom row. */
MENUS['card-more'] = (v) => {
  const id = Number(v);
  const card = state.card && state.card.id === id ? state.card : null;
  const tool = card?.section?.mode === 'capability';
  const shown = card ? (card.photos || [])[state.photo] : null; // a number past the photos is the tester's picture: no mark
  return {title: t('menu.more_part'), items: [
    {act: 'part-measure', v: id, label: t('card.measure'), icon: 'bolt'},
    {act: 'label-open', v: id, label: t('menu.label'), icon: 'tag'},
    // The IC tester module is on: one tap to the tester screen for this part. Not narrowed to DIP/IC
    // parts: category and package names are free text, a guess would hide it on real chips.
    {href: `#/module/tester?part=${id}`, label: t('menu.ic_test'), icon: 'chip', hidden: !(state.status?.modules || []).some((m) => m.key === 'tester')},
    {act: 'to-project', v: id, label: t('menu.to_project'), icon: 'plus'},
    // A tool is not mounted in models; the agent can still do it (mount_part).
    {act: 'inside-into', label: t('inside.into'), icon: 'move', hidden: !card || !canMount(card) || tool},
    {act: 'inside-add', label: t('menu.inside_add'), icon: 'plus', hidden: !card || Boolean(insideSection(card))},
    {act: 'share-part', label: t('card.share'), icon: 'next', hidden: !navigator.share},
    {act: 'copy-link', label: t('card.copy_link'), icon: 'copy'},
    // The photo shown now (not the tester's picture) can be marked as blog material (P8.9a).
    ...(shown ? [blogItem('part', shown.id, t('blog.mark_photo'))] : []),
    {href: `#/history/part/${id}`, label: t('card.history'), icon: 'clock'},
    {act: 'card-arrange', label: t('card.arrange'), icon: 'sort', hidden: !wide()},
    {sep: true, act: 'merge-open', label: t('card.merge'), icon: 'move'},
    {act: 'delete-ask', label: t('card.delete'), icon: 'trash', danger: true, arm: 'word'},
  ]};
};

/** The stock note repeats the part's notes (recovery pieces copy them):
 * shown once, in Notes (owner, 2026-11-20). */
function inNotes(card, text) {
  const flat = (x) => String(x || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const desc = flat(text);
  return Boolean(desc) && flat(card.notes).includes(desc);
}

/** "Has a label" — printed already; shown where the part lies (owner, 2026-11-20). */
function labeledChip(card) {
  return card.labeled ? `<span class="chip q-x" title="${esc(card.labeled.printed_at)}">${esc(t('label.has_label'))}</span>` : '';
}

/* --- right column: fold and order, remembered in this browser (owner, 2026-11-20) --- */

const SIDE_KEY = 'hub.card.side';
const SIDE_DEFAULT = ['where', 'inside', 'qty', 'rate', 'units', 'ictest', 'pins', 'files'];

function sidePrefs() {
  try {
    const raw = JSON.parse(localStorage.getItem(SIDE_KEY) || '{}');
    return {order: Array.isArray(raw.order) ? raw.order : [], folded: Array.isArray(raw.folded) ? raw.folded : []};
  } catch {
    return {order: [], folded: []};
  }
}

function saveSide(prefs) {
  try { localStorage.setItem(SIDE_KEY, JSON.stringify(prefs)); } catch { /* private mode: not remembered */ }
}

/** Is the two-column layout there? Only then sections can be arranged. */
const wide = () => Boolean(window.matchMedia?.('(min-width:1001px)').matches);
const arranging = () => state.cardArrange && wide();

/** A right-column section: one folding header (`secHead`), then the body. `html`
 * is a `<section …><span class="lbl">title</span> body…</section>`. In arrange
 * mode the header also holds "Up" / "Down" and the drag handle. */
function sideBox(key, html, folded, at) {
  if (!html) return '';
  const m = /^(\s*)<section class="([^"]*)"([^>]*)>\s*<span class="lbl">([\s\S]*?)<\/span>([\s\S]*)<\/section>\s*$/.exec(html);
  if (!m) return html;
  const [, , cls, attrs, title, body] = m;
  let tools = '';
  if (arranging()) {
    const name = (dir) => `${esc(t(`card.arrange_${dir}`))}: ${esc(title.replace(/<[^>]*>/g, ''))}`;
    const tip = (dir) => esc(t(`card.arrange_${dir}`));
    tools = `<button type="button" class="btn icon" data-act="card-move-sec" data-v="${key}:up" aria-label="${name('up')}" data-tip="${tip('up')}"${at.first ? ' disabled' : ''}>${icon('up')}</button>
      <button type="button" class="btn icon" data-act="card-move-sec" data-v="${key}:down" aria-label="${name('down')}" data-tip="${tip('down')}"${at.last ? ' disabled' : ''}>${icon('down')}</button>
      <button type="button" class="dragh" data-drag="${key}" aria-label="${esc(t('card.side_drag'))}" data-tip="${esc(t('card.side_drag'))}"><svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true"><path d="M3 5h14M3 10h14M3 15h14" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg></button>`;
  }
  return `<section data-side="${key}" data-fx="grp-side-${key}" class="sbox${folded ? ' folded' : ''} ${cls}"${attrs}>${secHead({id: key, act: 'side-fold', v: key, title, open: !folded, tools})}<div class="secbody" id="sec-${key}">${body}</div></section>`;
}

function sideColumn(boxes) {
  const prefs = sidePrefs();
  const order = [...prefs.order.filter((k) => SIDE_DEFAULT.includes(k)), ...SIDE_DEFAULT.filter((k) => !prefs.order.includes(k))];
  const shown = order.filter((k) => boxes[k]);
  const bar = arranging()
    ? `<div class="arrangebar" role="status"><span class="grow">${esc(t('card.arrange_bar'))}</span><button type="button" class="btn" data-act="card-arrange">${esc(t('common.close'))}</button></div>` : '';
  return bar + shown.map((k) => sideBox(k, boxes[k], prefs.folded.includes(k), {first: k === shown[0], last: k === shown.at(-1)})).join('');
}

/** What the right column looks like now — part of the pop-up's redraw key. */
export function sideKey() {
  try { return `${localStorage.getItem(SIDE_KEY) || ''}|${arranging()}`; } catch { return `|${arranging()}`; }
}

export const sideActions = {
  'side-fold': (v, el) => {
    // the sections below slide, the opened body fades in (in the pop-up: inside the pop-up)
    animateNext('fold', {key: `grp-side-${v}`, root: el?.closest?.('#sheet') ? '#sheet' : '#view'});
    const prefs = sidePrefs();
    prefs.folded = prefs.folded.includes(v) ? prefs.folded.filter((k) => k !== v) : [...prefs.folded, v];
    saveSide(prefs);
  },
  // "Arrange sections" in the card's menu, and "Close" on the bar.
  'card-arrange': () => { state.cardArrange = !state.cardArrange; },
  // One step up or down; the order is saved by the function dragging uses.
  'card-move-sec': (v, el) => {
    const [key, dir] = String(v).split(':');
    const column = el.closest('.pside');
    const box = column?.querySelector(`:scope > [data-side="${key}"]`);
    if (!box) return false;
    const sibling = dir === 'up' ? box.previousElementSibling : box.nextElementSibling;
    if (!sibling?.dataset.side) return false;
    if (dir === 'up') column.insertBefore(box, sibling); else column.insertBefore(sibling, box);
    saveOrderFrom(column);
    // The redraw replaces the buttons: the focus goes back to the one that was used.
    requestAnimationFrame(() => document.querySelector(`.pside [data-act="card-move-sec"][data-v="${key}:${dir}"]`)?.focus());
    return undefined;
  },
};

function saveOrderFrom(column) {
  const prefs = sidePrefs();
  prefs.order = [...column.querySelectorAll(':scope > [data-side]')].map((el) => el.dataset.side);
  saveSide(prefs);
}

// Drag by the handle (mouse, pen or finger); arrows on a focused handle move too.
let drag = null;
document.addEventListener('pointerdown', (event) => {
  const handle = event.target.closest('.dragh');
  if (!handle) return;
  const box = handle.closest('[data-side]');
  if (!box) return;
  event.preventDefault();
  handle.setPointerCapture?.(event.pointerId);
  drag = {box, column: box.parentElement};
  box.classList.add('dragging');
});
document.addEventListener('pointermove', (event) => {
  if (!drag) return;
  const others = [...drag.column.querySelectorAll(':scope > [data-side]')].filter((el) => el !== drag.box);
  const before = others.find((el) => {
    const r = el.getBoundingClientRect();
    return event.clientY < r.top + r.height / 2;
  });
  if (before) { if (drag.box.nextElementSibling !== before) drag.column.insertBefore(drag.box, before); }
  else if (drag.column.lastElementChild !== drag.box) drag.column.appendChild(drag.box);
});
const dragEndSide = () => {
  if (!drag) return;
  drag.box.classList.remove('dragging');
  saveOrderFrom(drag.column);
  drag = null;
};
document.addEventListener('pointerup', dragEndSide);
document.addEventListener('pointercancel', dragEndSide);
document.addEventListener('keydown', (event) => {
  const handle = event.target.closest?.('.dragh');
  if (!handle || (event.key !== 'ArrowUp' && event.key !== 'ArrowDown')) return;
  event.preventDefault();
  const box = handle.closest('[data-side]');
  const column = box.parentElement;
  const sibling = event.key === 'ArrowUp' ? box.previousElementSibling : box.nextElementSibling;
  if (!sibling?.dataset.side) return;
  if (event.key === 'ArrowUp') column.insertBefore(box, sibling); else column.insertBefore(sibling, box);
  handle.focus();
  saveOrderFrom(column);
});

/** The assistant's box for a loose part (ADR-038), from recognition or a plan, as the
 * shared place card (the same row as the place window's, step 5): "Here" puts the part
 * in at once (a box with compartments unfolds in the window), "Other…" opens the window.
 * Places the part already has come first. A new box for fewer parts than the minimum is
 * not offered (ADR-038 pt 8): the card says so. Asking (again) is the "Suggest a box"
 * job of the header's "Asystent" control. */
function suggestion(card) {
  if (!(card.stock || []).some((s) => s.box == null)) return '';
  const sug = planFor(card.id);
  if (!sug) return '';
  const id = card.id;
  const small = sug.isNew && !sug.worth;
  return placeSummary(`part:${id}`, {
    mode: 'save', title: t('pick.title_put'), note: card.name,
    suggest: () => partSuggest(id).filter((s) => !(small && s.kind === 'new')),
    empty: small ? `${t('card.sug_new')}: ${sug.name} · ${t('card.sug_small', {n: sug.count, min: sug.min})}` : '',
    onPick: async ({box, cell}) => cardBoxChosen(cell ?? box, {purpose: 'put'}),
  });
}

/** The photo large at the top of the left column (owner, 2026-11-19: the
 * photo is what finds the item in a box); a tap opens the photo tools.
 * "Where it is" and the quantity lead the right column, level with the photo
 * (owner, 2026-11-20); on a phone they follow the photo. */
function photoHero(card) {
  const items = pictures(card);
  const photo = items[Math.min(state.photo, items.length - 1)];
  if (!photo) return `<button class="pbig none" data-act="part-photo-src" aria-label="${esc(t('card.photo_add'))}">${icon('camera')}<span class="sm">${esc(t('card.photo_add'))}</span></button>`;
  // Thumbnails right under the picture (owner, 2026-11-20): a tap changes
  // the picture here; a tap on the picture opens it large.
  const strip = items.length > 1 ? `<div class="pstrip">${items.map((p, i) => `<button data-act="photo" data-v="${i}" class="${p === photo ? 'on' : ''}${p.schem ? ' tstpic' : ''}" aria-label="${esc(p.schem ? t('card.schematic') : String(i + 1))}">${thumb(p.url)}</button>`).join('')}</div>` : '';
  // The row's thumbnail stays visible behind the full photo until that has loaded (P7.3: no blank flash
  // when the first frame's thumbnail is replaced); only for the main photo, which the thumbnail shows.
  const rowThumb = state.byId.get(card.id)?.thumb;
  const behind = rowThumb && photo.main && !photo.schem ? ` style="background:url('${esc(bigThumb(rowThumb, 160))}') center/contain no-repeat"` : '';
  // A button may not hold a button: the frame holds the picture and the icons side by side.
  return `<div class="col phero"><div class="pframe"><button class="pbig${photo.schem ? ' schemhero' : ''}" data-act="part-photos" aria-label="${esc(t('card.photo_open'))}" data-tip="${esc(t('card.photo_open'))}"><img src="${esc(photo.url)}" alt=""${behind}>
        ${items.length > 1 ? `<span class="chip pcount">${items.indexOf(photo) + 1} / ${items.length}</span>` : ''}</button>${photoTools(photo)}</div>${strip}</div>`;
}

/** Round icons on the picture: add, make it the main one, delete (stage 3B,
 * P3.14). One markup for the card and the photo sheet. Hidden until hover or
 * focus on a desk, always there on touch (see hub.css). */
function photoTools(photo) {
  const own = photo && !photo.schem;
  // the name for a screen reader and the same text as a hint
  const name = (key) => `aria-label="${esc(t(key))}" data-tip="${esc(t(key))}"`;
  return `<div class="ptools" role="toolbar" aria-label="${esc(t('card.photo_tools'))}">
    <button type="button" class="btn icon onphoto" data-act="part-photo-src" ${name('card.photo_add')}>${icon('camera')}</button>
    ${own && !photo.main ? `<button type="button" class="btn icon onphoto" data-act="photo-main" data-v="${photo.id}" ${name('card.photo_main')}>${icon('star')}</button>` : ''}
    ${own ? `<button type="button" class="btn icon onphoto" data-act="photo-del" data-v="${photo.id}" ${name('card.photo_remove')}>${icon('trash')}</button>` : ''}
</div>`;
}

/** Photos, then the tester's picture (owner, 2026-11-20: among the photos,
 * where it can be opened large, not as a small box on the card). */
function pictures(card) {
  const photos = card.photos || [];
  return card.schematic ? [...photos, {url: card.schematic, schem: true}] : photos;
}

/** The pictures large, with "main photo", "add" and "remove" for photos. */
function gallery(card) {
  const items = pictures(card);
  const photo = items[Math.min(state.photo, items.length - 1)];
  const strip = items.map((p, i) => `<button data-act="photo" data-v="${i}" class="${p === photo ? 'on' : ''}${p.schem ? ' tstpic' : ''}" aria-label="${esc(p.schem ? t('card.schematic') : String(i + 1))}">${thumb(p.url)}</button>`).join('');
  const note = photo?.schem ? `<div class="row wrap"><span class="src tst">${esc(t('card.schematic'))}</span></div>` : '';
  return `<div class="gallery">
    <div class="pframe"><div class="big${photo?.schem ? ' schembig' : ''}">${photo ? `<img src="${esc(photo.url)}" alt="">` : esc(t('card.no_photo'))}
      ${items.length > 1 ? `<span class="chip pcount">${items.indexOf(photo) + 1} / ${items.length}</span>` : ''}</div>${photoTools(photo)}</div>
    <div class="strip">${strip}</div>${note}</div>`;
}

/** What the photo sheet shows: a new value redraws it. */
function photoSheet() {
  return {kind: 'part-photos', at: state.photo, ids: (state.card?.photos || []).map((p) => `${p.id}${p.main ? '*' : ''}`).join(',')};
}

/** The category, in plain sight under the name: a tap changes it (owner,
 * 2026-11-21: it was only grey text in the breadcrumb and a field deep in
 * "Edit fields"). The link next to it lists the other parts of that category. */
function categoryRow(card) {
  return `<div class="row wrap pcat"><span class="lbl">${esc(t('field.category'))}</span>
      <button class="chip-btn" data-act="card-cat-pick" data-tip="${esc(t('card.cat_change'))}">${esc(card.cat_path || t('card.cat_none'))}${icon('edit')}</button>
      ${card.cat != null ? `<a class="linkish sm" href="#/find?cat=${card.cat}" data-act="peek-full">${esc(t('card.cat_others'))}</a>` : ''}</div>`;
}

/** What a tool can do (ADR-044): one plain field, a capability per line,
 * written by the person or by the assistant. Always on a tool's card. */
function capabilitiesBlock(card) {
  const text = card.capabilities || '';
  const lines = text.split('\n').filter((l) => l.trim()).length;
  return `<form class="card col caps" data-k="caps" data-form="caps" style="gap:10px">
      <label class="lbl" for="caps-text">${esc(lines ? t('card.can_n', {n: lines}) : t('card.can'))}</label>
      <textarea class="inp" id="caps-text" name="text" rows="${Math.min(14, Math.max(4, lines + 2))}" maxlength="4000" placeholder="${esc(t('card.can_ph'))}">${esc(text)}</textarea>
      <p class="sm capnote">${esc(t(lines ? 'card.can_hint' : 'card.can_empty'))}</p>
      <div class="row wrap"><button class="btn" type="submit">${esc(t('card.save'))}</button></div>
    </form>`;
}

/** The card before its data has arrived, for a part that has a photo: the crumb, the name,
 * and the photo box in the cell of the real card (same grid, same `.pbig`) showing the
 * thumbnail the list row already loaded (the very same address: it is cached). */
function cardFirstFrame(row) {
  const chips = [copyChip('no', `#${row.id}`), ...(row.lbl || []).map((l) => copyChip('pt', l))].join('');
  // the strip with "where it is" and "Took one" that the real card shows above (same size, nothing to press)
  const stock = [
    ...(row.locs || []).map((l) => ({box: l.box, code: state.boxById.get(l.box)?.code || '', q: row.q})),
    ...(row.in || []).map((h) => ({host: h.host, host_name: h.name, q: row.q})),
  ];
  const strip = stock.length ? `<div style="display:contents" inert aria-hidden="true">${placeStrip({stock}).replace(/ data-act="[^"]*"/g, '')}</div>` : '';
  const path = [];
  for (let c = state.catById.get(row.cat); c; c = state.catById.get(c.parent)) path.unshift(c.name);
  return `<nav class="crumb">${backLink('#/find')}</nav>${strip}
    <div class="pcard" aria-busy="true">
      <div class="col phead" style="gap:8px"><div class="row wrap">${chips}</div>
        <div class="row pheadline"><h1 class="h1 grow">${esc(row.name)}</h1>
          <div class="row ptoolbar" inert aria-hidden="true"><button type="button" class="btn" tabindex="-1">${icon('edit')}<span>${esc(t('card.edit'))}</span></button></div></div>
        <div class="row wrap pcat" inert aria-hidden="true"><span class="lbl">${esc(t('field.category'))}</span>
          <button type="button" class="chip-btn" tabindex="-1">${esc(path.join(' › ') || t('card.cat_none'))}${icon('edit')}</button>
          ${row.cat != null ? `<span class="linkish sm">${esc(t('card.cat_others'))}</span>` : ''}</div></div>
      <div class="col pmain"><div class="col phero"><div class="pframe"><span class="pbig wait" role="status" aria-label="${esc(t('state.loading'))}"><img src="${esc(bigThumb(row.thumb, 160))}" alt=""></span></div></div></div>
      <div class="col pside"></div>
    </div>`;
}

export function cardView(id, peek = false) {
  const row = state.byId.get(id);
  const card = state.card && state.card.id === id ? state.card : null;
  if (!card) {
    if (state.cardError) return `<div class="empty">${esc(state.cardError)}</div>`;
    // A part with a photo: the first frame already holds the photo box with the row's own
    // thumbnail (same markup place as the real photo), so the list thumbnail can grow into it
    // (shareNext in hub.js) and the full photo replaces it without the box moving (P7.3).
    if (!peek && row?.thumb) return cardFirstFrame(row);
    return `${row ? `<p class="mut">${esc(row.name)}</p>` : ''}${loading()}`;
  }
  const r = card.row;
  const fixed = [
    ['card.manufacturer', card.edit.manufacturer],
    ['card.mpn', card.edit.mpn],
    ['card.package', card.edit.package],
    ['card.mount', card.edit.mount],
  ].filter(([, v]) => v).map(([k, v]) => ({name: t(k), value: v}));
  const params = [...fixed, ...(card.params || [])];

  const datasheet = card.datasheets?.length
    ? card.datasheets.map((d, i) => `<a class="btn" href="${esc(d.url)}" target="_blank" rel="noopener">${icon('file')}<span>${esc(card.datasheets.length > 1 ? t('card.datasheet_n', {n: i + 1}) : t('card.open_datasheet'))}</span></a>`).join('')
    : card.datasheet === 'none'
      ? `<span class="mut">${esc(t('card.no_datasheet'))}</span>`
      : `<span class="mut">${esc(t('card.datasheet_missing'))} ${askLink(card.id, 'datasheet')}</span>
        <a class="btn" target="_blank" rel="noopener" href="https://www.google.com/search?q=${encodeURIComponent(`${card.edit.mpn || card.name} datasheet pdf`)}">${icon('search')}${esc(t('card.search_datasheet'))}</a>`;
  const offers = (card.offers || []).filter((o) => o.url || o.price != null);
  const offerRows = offers.length
    ? offers.map((o) => `<div class="offer"><b class="d">${esc(o.supplier)}</b>
        <span>${o.price != null ? esc(money(o.price, o.currency)) : ''}</span>
        ${o.url ? `<a class="olink" href="${esc(o.url)}" target="_blank" rel="noopener" aria-label="${esc(o.supplier)}" data-tip="${esc(o.supplier)}">${icon('link')}</a>` : '<span></span>'}</div>`).join('')
    : `<p class="mut sm">${esc(t('card.no_shops'))}</p>`;

  const rt = card.rating;
  // "Rate (again)" is a job of the header's "Asystent" control (stage 3B, P3.13).
  const usefulness = rt
    ? `<div class="row wrap codeline">${rating(rt)}<b>${esc(t(`card.rating.${Math.max(1, Math.min(3, rt.stars))}`))}</b></div>
       <p class="sm">${esc(rt.why || '')}</p>
       <span class="src ai">${esc(t('card.rating.by', {when: (rt.when || '').split(' ')[0]}))}</span>
       ${rt.stale ? `<p class="sm mut">${esc(t('card.rated_stale'))}</p>` : ''}`
    : `<div class="row wrap codeline"><span class="mut">${esc(t('card.not_rated'))} ${askLink(card.id, 'rate')}</span></div>`;

  // A tool (a section where capabilities matter): its parameters are what it
  // can do, so they are open, and their absence is said out loud.
  const tool = card.section?.mode === 'capability';
  const paramsOpen = state.paramsOpen;
  const paramList = params.length ? `<section class="col pdisc" data-fx="grp-params" style="gap:8px">
      ${secHead({id: 'params', act: 'params-fold', v: card.id, title: esc(t('card.params_n', {n: params.length})), open: paramsOpen})}
      <div class="params" id="sec-params"${paramsOpen ? '' : ' hidden'}>${params.map((p) => `<div class="param"><span class="k">${esc(p.name)}</span><span class="v">${esc(p.value)}</span>${srcLabel(p.src)}</div>`).join('')}</div></section>` : '';
  const capNote = tool ? capabilitiesBlock(card) : '';
  const head = `<div class="col phead" style="gap:8px">
      <div class="row wrap">${copyChip('no', `#${card.id}`)}
        ${(r.lbl || []).map((l) => copyChip('pt', l)).join('')}
        ${card.chk ? `<span class="chip ck">${esc(t('chip.check'))}</span>
          <button type="button" class="btn" data-act="checked">${icon('check')}<span>${esc(checkedLabel(card))}</span></button>` : ''}
        ${reviewBadge(card)}${assistantStamp(card)}</div>
      <div class="row pheadline">
        <h1 class="h1 grow">${peek
          ? `<a class="plain ptitle" href="#/part/${card.id}" data-act="peek-full" data-tip="${esc(t('card.open_page'))}">${esc(card.name)}</a>`
          : esc(card.name)}</h1>
        <div class="row ptoolbar" role="toolbar" aria-label="${esc(t('card.toolbar'))}">
          ${peek ? `<a class="btn quiet peek-open" href="#/part/${card.id}" data-act="peek-full">${icon('next')}<span>${esc(t('manual.open_card'))}</span></a>` : ''}
          <button type="button" class="btn" data-act="fields">${icon('edit')}<span>${esc(t('card.edit'))}</span></button>
          ${assistantButton(card)}
          ${menuTrigger('card-more', card.id, {tip: t('menu.more_part')})}
        </div></div>
      ${categoryRow(card)}</div>`;
  // The description goes right under the photo, the parameters under it.
  const what = card.what ? `<p class="what">${esc(card.what)}</p>` : '';
  const top = peek ? '' : `<nav class="crumb">${backLink('#/find')}</nav>`;
  // In the pop-up the title leads to the full page (owner, 2026-11-20).
  return `${top}${peek ? '' : placeStrip(card)}
    <div class="pcard${peek ? ' peeked' : ''}">
      ${head}
      <div class="col pmain">
        ${fixesSection(card)}
        ${photoHero(card)}
        ${what}
        ${paramList}
        ${capNote}
        ${aiNoteSection(card)}
      </div>
      <div class="col pside${arranging() ? ' arranging' : ''}">
        ${sideColumn({
          where: whereBlock(card),
          inside: insideSection(card),
          qty: quantityBlock(card),
          // "Useful for projects" says nothing about a tool: tools are not stock (ADR-044).
          rate: tool ? '' : `<section class="card col prate" style="gap:10px"><span class="lbl">${esc(t('card.usefulness'))}</span>${usefulness}</section>`,
          units: unitsSection(card),
          ictest: icTestSection(card),
          pins: pinsSection(card),
          files: `<section class="card col" style="gap:12px"><span class="lbl">${esc(t('card.files_shops'))}</span><div class="row wrap">${datasheet}</div><div>${offerRows}</div></section>`,
        })}
      </div>
    </div>`;
}

/* --- sheets -------------------------------------------------------------- */

/* --- merge with another part (Piotr, 2026-11-22) ------------------------- */

// What is typed, kept across redraws; it belongs to one card.
const merging = {id: null, text: ''};
const mergeText = (id) => (merging.id === id ? merging.text : '');

/** Words of a name that tell one chip from another: letters with a digit. */
const chipWords = (name) => fold(name).split(/[^a-z0-9]+/).filter((w) => w.length >= 4 && /\d/.test(w) && /[a-z]/.test(w));

/** Parts that may be the same thing as the open one: a chip word of one
 name starts a chip word of the other (BC557 and BC557B). */
function lookalikes(card) {
  const own = chipWords(card.name);
  if (!own.length) return [];
  return state.snap.parts.filter((p) => p.id !== card.id
    && chipWords(p.name).some((w) => own.some((o) => w.startsWith(o) || o.startsWith(w))));
}

/** "Same thing": the shared part finder; an empty field shows the lookalikes.
 * A pick opens the confirmation, whose Back returns here with the text kept. */
function openMerge() {
  const card = state.card;
  // (opened from the confirmation's Back: that sheet is not a caller to return to)
  state.sheet = null;
  openChooser('part', {
    title: t('card.merge_title'), note: t('card.merge_hint', {name: card.name, id: card.id}),
    actionLabel: t('card.merge_pick'), exclude: [card.id], q: mergeText(card.id),
    initial: () => ({head: t('card.merge_alike'), rows: lookalikes(card).sort((a, b) => a.name.length - b.name.length)}),
    onPick: ({part, q}) => {
      merging.id = card.id;
      merging.text = q;
      state.sheet = {kind: 'merge-confirm', from: card.id, into: part.id};
      return true;
    },
  });
}

/** The card as the values of the shared part fields (part-form.js). */
function cardValues(c) {
  return {
    name: c.name ?? '', section: c.row?.sec == null ? '' : String(c.row.sec), category: c.cat == null ? '' : String(c.cat),
    description: c.what ?? '', manufacturer: c.edit?.manufacturer ?? '', mpn: c.edit?.mpn ?? '', package: c.edit?.package ?? '',
    mount: c.edit?.mount ?? '', notes: c.notes ?? '', datasheet_url: '', shop_url: '',
  };
}

// "Edit fields" keeps a category picked in the shared window in its draft.
registerPartForm('fields', {
  get: () => ({...cardValues(state.card), ...(state.sheet?.draft || {})}),
  patch: (changes) => {
    if (state.sheet?.kind !== 'fields') return;
    state.sheet = {...state.sheet, draft: {...(state.sheet.draft || {}), ...changes}};
  },
  note: () => state.card?.name || '',
});

export const sheets = {
  ...pinSheets,
  ...reviewSheets,
  ...insideSheets,
  // The part card in a pop-up (Recovery): the same card, the screen stays.
  'part-photos': () => (state.card ? `<h2 class="h2">${esc(state.card.name)}</h2>${gallery(state.card)}` : ''),
  'part-peek': (sheet) => `<div class="peekcard">${cardView(sheet.id, true)}</div>`,
  // "Edit fields": the shared part fields (stage 5, P5.1), then what only a card has (the
  // note at each place, "datasheet does not apply"). A category picked in the window is
  // the sheet's draft (`sheet.draft`), what was typed comes back by itself.
  fields: (sheet) => {
    const c = state.card;
    const orig = cardValues(c);
    const lots = (c.stock || []).map((s) => field(`lot_${s.id}`, t('card.lot_note', {where: [s.code, s.label].filter(Boolean).join(' · ') || t('card.lot_loose')}), s.desc || '', 'area')).join('');
    return `<h2 class="h2">${esc(t('card.edit_fields'))}</h2>
      <form class="col form" data-form="fields">
        ${partFieldsHtml({...orig, ...(sheet.draft || {})}, {form: 'fields', orig, after: lots})}
        <label class="row"><input type="checkbox" name="datasheet_na"${c.edit.datasheet_na ? ' checked' : ''}> ${esc(t('field.datasheet_na'))}</label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div>
      </form>`;
  },
  // Step 2: say what happens, then one tap. The history can take it back.
  'merge-confirm': (sheet) => {
    const from = state.byId.get(sheet.from);
    const into = state.byId.get(sheet.into);
    if (!from || !into) return '';
    return `${backBtn('merge-open')}<h2 class="h2">${esc(t('card.merge_title'))}</h2>
      <div class="col" style="gap:8px">
        <span class="lbl">${esc(t('card.merge_goes'))}</span>${partRow(from)}
        <span class="lbl">${esc(t('card.merge_stays'))}</span>${partRow(into)}
      </div>
      <p>${esc(t('card.merge_body', {from: from.id, into: into.id}))}</p>
      <div class="row wrap end"><button class="btn ghost" data-act="merge-swap">${esc(t('card.merge_swap'))}</button>
        <button class="btn pri" data-act="merge-go">${icon('check')}${esc(t('card.merge_go'))}</button></div>`;
  },
  'delete-part': () => `<h2 class="h2">${esc(t('card.delete_title'))}</h2>
      <p>${esc(t('card.delete_body'))}</p>
      <p class="d"><b>${esc(state.card.name)}</b></p>
      <form class="col form" data-form="delete-part">
        <label class="fld"><span>${esc(t('card.delete_type'))}</span><input class="inp" name="confirm" type="text" value="" data-nodirty></label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn danger" type="submit">${icon('trash')}${esc(t('card.delete'))}</button></div>
      </form>`,
};

/* --- actions ------------------------------------------------------------- */

export const forms = {
  ...pinForms,
  ...reviewForms,
  ...insideForms,
  fields: async (data) => {
    const c = state.card;
    // The shared fields call the description `description`; the card's endpoint says `what`.
    const value = (key) => data.get(key === 'what' ? 'description' : key);
    // Another department with no category of it picked: say so instead of saving nothing.
    const sec = data.get('section');
    if (sec != null && String(sec) !== String(c.row?.sec ?? '') && !data.get('category')) {
      toast(t('choose.cat.required'), true);
      return;
    }
    const changes = {};
    for (const key of ['name', 'what', 'notes', 'manufacturer', 'mpn', 'package', 'mount']) {
      const before = key === 'name' ? c.name : key === 'what' ? c.what : key === 'notes' ? c.notes : c.edit[key];
      if ((value(key) ?? '') !== (before ?? '')) changes[key] = value(key);
    }
    // (the field is a hidden value now: empty = the part has no category and none was chosen)
    if (data.get('category') && Number(data.get('category')) !== c.cat) changes.category = Number(data.get('category'));
    const na = data.get('datasheet_na') === 'on';
    if (na !== Boolean(c.edit.datasheet_na)) changes.datasheet_na = na;
    for (const key of ['datasheet_url', 'shop_url']) if (data.get(key)) changes[key] = data.get(key);
    // The note on each stock entry (what was said at intake) — fixable here.
    const lots = {};
    for (const s of c.stock || []) {
      const v = data.get(`lot_${s.id}`);
      if (v != null && v !== (s.desc || '')) lots[s.id] = v;
    }
    if (Object.keys(lots).length) changes.stock_notes = lots;
    if (!Object.keys(changes).length) { state.sheet = null; return; }
    if (!await write('POST', '', changes, t('card.saved'))) return;
    state.sheet = null;
    if ('category' in changes) await afterCategoryChange();
  },
  // The amount (the shared quantity control): the request "Save" sent before (`q-save`).
  'card-qty': async (data) => {
    const kind = String(data.get('qkind') || (state.card.row.q.k === 'none' ? 'exact' : state.card.row.q.k));
    const n = kind === 'some' ? null : Number(data.get('n'));
    if (kind !== 'some' && !(n >= 0)) return;
    await write('POST', '/quantity', {kind, n, low: state.card.row.low}, t('card.saved'));
  },
  caps: async (data) => {
    const id = state.card.id;
    const card = await guarded(() => send('PUT', `/api/hub/parts/${id}/capabilities`, {text: String(data.get('text') || '')}), t('card.saved'));
    if (card) useCard(card);
  },
  'delete-part': async (data) => {
    const id = state.card.id;
    const done = await guarded(() => send('POST', `/api/warsztat/parts/${id}/delete`, {confirm: data.get('confirm')}), t('card.deleted'));
    if (!done) return;
    dropRow(id);
    state.sheet = null;
    state.card = null;
    location.hash = '#/find';
  },
};

/** A plain click on a link to a part card: the photo the person saw (the row's thumbnail, or the
 * pop-up's photo) grows into the card's photo (P7.3). Nothing without a photo, for a modified click
 * (a new tab) or for any other link. */
function shareThumb(link, event) {
  if (!link?.matches?.('a[href^="#/part/"]') || (event && (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey))) return;
  // (only the link to the very part whose photo it is: a "in: …" chip in a row leads to another one)
  const id = link.getAttribute('href').slice('#/part/'.length);
  const row = link.closest('.prow[data-v], .tophit');
  const mine = row && (row.dataset.v === id || row.querySelector('a.thlink')?.getAttribute('href') === `#/part/${id}`);
  const src = link.closest('#sheet')
    ? (String(state.peek) === id ? document.querySelector('#sheet .pbig img') : null)
    : (mine ? row.querySelector('.th:not(.none)') : null);
  if (src) shareNext(src, '.pbig img');
}

/** Open the part pop-up (a tap on a list row). */
function openPeek(v, event) {
  event?.preventDefault();
  if (state.sheet || /^#\/part\//.test(location.hash)) return false;
  state.peek = Number(v);
  openCard(Number(v), true);
}

export const actions = {
  ...sideActions,
  'copy-text': async (v) => {
    await copyText(v, t('card.copied', {text: v}));
    return false;
  },
  // A part photo: the shared photo window (bench camera, bench photos, this
  // device's camera, a file — stage 4, P4.1); the photo goes the old way.
  'part-photo-src': () => {
    openChooser('photo', {mode: 'save', title: t('card.photo_src'), onPick: async ({files}) => (await uploads['part-photo'](files[0])) || null});
  },
  // The pop-up shares `state.card` with the part page, and under an open sheet
  // it would be set invisibly and appear later (P3.4): in both cases a tap on a
  // row does nothing (on a part page: only a name link goes to another card).
  'part-peek': (v, el, event) => openPeek(v, event),
  // Touch rule (stage 6B): on a touch device the name inside a list row is not
  // a separate target — the whole row, name included, opens the pop-up (the
  // full page is one tap further, from the pop-up's title). Judged at click
  // time; a mouse keeps the link, and so does the keyboard (Enter on the focused
  // name is a click with `detail` 0). Where the row cannot open the
  // pop-up (a sheet is open, a part page is shown) the link stays a link.
  'peek-full': (v, el, event) => {
    const row = el?.matches?.('.prow a.nm') ? el.closest('.prow[data-v]') : null;
    if (row && event?.detail > 0 && window.matchMedia?.('(pointer: coarse)').matches && !state.sheet && !/^#\/part\//.test(location.hash)) {
      return openPeek(row.dataset.v, event);
    }
    // The link follows on its own; with a typed, unsaved amount in the pop-up it
    // stays open, so the change of address asks first (P3.3).
    if (!hooks.sheetDirty?.()) { shareThumb(el, event); state.peek = null; }
    return false;
  },
  ...pinActions,
  ...reviewActions,
  ...fixActions,
  ...insideActions,
  // "Asystent" (and "Ask the Assistant" in an empty section, `{id}:{job}`): the
  // chat with this part's jobs as chips, or — when the chat cannot work — a menu
  // of the old actions. Never queues anything by itself.
  assistant: (v, el, event) => {
    const [id, job] = String(v).split(':');
    const partId = Number(id);
    const card = state.card?.id === partId ? state.card : null;
    if (!card) return false;
    const jobs = assistantJobs(card);
    if (chatReady()) {
      openChat({partId, chips: jobs.map(({job: j, label, note}) => ({job: j, label, note})), focus: job || null});
      return false;
    }
    if (!jobs.length) return false;
    const at = job ? Math.max(0, jobs.findIndex((j) => j.job === job)) : 0;
    // The menu hangs on the header's button, also when a section's link opened it.
    state.menu = {name: 'assistant', v: String(v), anchor: {act: 'assistant', v: String(partId), i: 0},
      focus: at, kbd: Boolean(job) || !event || event.detail === 0, fresh: true};
    return undefined;
  },
  // From the "Asystent" fallback menu (the chat cannot work): the old button's request.
  'ast-datasheet-one': async () => {
    const id = state.card.id;
    const out = await guarded(() => send('POST', '/api/assistant/datasheets', {part_ids: [id]}));
    if (out) { wakeToast(out, out.created); watchCard(id); loadAst(id); }
  },
  photo: (v, el) => {
    // the big photo cross-fades (120 ms); the box keeps its size, so nothing shifts
    if (Number(v) !== state.photo) animateNext('fade', {target: el?.closest?.('#sheet') ? '#sheet .pbig img, #sheet .gallery .big img' : '#view .pbig img'});
    state.photo = Number(v); if (state.sheet?.kind === 'part-photos') state.sheet = photoSheet();
  },
  'part-photos': () => { state.sheet = photoSheet(); },
  'params-fold': (v, el) => { animateNext('fold', {key: 'grp-params', root: el?.closest?.('#sheet') ? '#sheet' : '#view'}); state.paramsOpen = !state.paramsOpen; },
  take: async () => { const card = await write('POST', '/take'); if (card) undoToast(t('card.took'), card); },
  // The mirror of "Took one": +1 on the same entry, same undo (P1.3).
  'put-back': async () => { const card = await write('POST', '/put-back'); if (card) undoToast(t('card.put_back'), card); },
  low: () => {
    const r = state.card.row;
    const kind = r.q.k === 'none' ? 'exact' : r.q.k;
    return write('POST', '/quantity', {kind, n: r.q.n ?? 0, low: !r.low});
  },
  // With a working list or a filtered list behind the card, "Checked" goes on to the
  // next part of it (294 parts to check = one tap each, P1.1); the toast says so and
  // can undo. At the end of the list it returns to the list. Without a list: as before.
  checked: async () => {
    const id = state.card.id;
    const ahead = nextInList(id);
    if (!ahead) return write('POST', '', {checked: true}, t('card.saved'));
    const card = await write('POST', '', {checked: true});
    if (!card) return false;
    const name = card.name;
    if (ahead.next == null) {
      undoToast(t('card.checked_last', {name}), card);
      if (state.peek) state.peek = null; else location.hash = '#/find';
      return undefined;
    }
    undoToast(t('card.checked_next', {name, next: state.byId.get(ahead.next)?.name || `#${ahead.next}`, n: ahead.left}), card);
    if (state.peek) {
      // The pop-up stays and shows the next part, from its top.
      state.peek = ahead.next;
      await openCard(ahead.next, true);
      document.querySelector('#sheet .sheet')?.scrollTo(0, 0);
      return false;
    }
    location.hash = `#/part/${ahead.next}`;
    return false;
  },
  // The shared place window (stage 4, P4.5): the part's places and the assistant's
  // proposal on top. With data-v (the proposal's "Put in X"): that box unfolded, or
  // put in at once when it has no compartments.
  'put-box': async (v) => {
    const id = state.card.id;
    await openPlace({
      title: t('pick.title_put'), note: state.card.name, suggest: () => partSuggest(id), sel: v ? Number(v) : null,
      onPick: async ({box, cell}) => cardBoxChosen(cell ?? box, {purpose: 'put'}),
    });
  },
  // One question to the assistant through the API: which box for this part
  // (the "Asystent" fallback menu; a category change asks by itself).
  'part-suggest': async (v) => { await askBox(Number(v)); },
  // "Move" (the place menu, or the toast of the assistant's answer: data-v "from:to",
  // the proposed box unfolded). "Loose" takes the part out of the box, as `unbox` does.
  'move-box': async (v) => {
    const [from, to] = String(v).split(':').map(Number);
    if (to) hideToast();
    const id = state.card.id;
    await openPlace({
      title: t('pick.title_move'), note: state.card.name, none: 'loose', skip: [from],
      suggest: () => partSuggest(id, {except: from}), sel: to || null,
      onPick: async ({box, cell}) => (box == null ? unboxFrom(from) : cardBoxChosen(cell ?? box, {purpose: 'move', from})),
    });
  },
  unbox: async (v) => { await unboxFrom(Number(v)); },
  'photo-main': async (v) => {
    await write('POST', `/photos/${Number(v)}/main`);
    if (state.sheet?.kind === 'part-photos') state.sheet = photoSheet();
  },
  'photo-del': async (v) => {
    const card = await write('DELETE', `/photos/${Number(v)}`);
    if (!card) return;
    state.photo = 0;
    if (state.sheet?.kind === 'part-photos') state.sheet = card.photos?.length ? photoSheet() : null;
    undoToast(t('card.photo_removed'), card);
  },
  // From the "Asystent" fallback menu (the chat cannot work): the old button's request.
  'rate-again': async () => {
    const id = state.card.id;
    // `wake`: the assistant starts now instead of at its next hour.
    const out = await guarded(() => send('POST', '/api/rating/requests', {scope: 'ids', part_ids: [id], wake: true}));
    if (!out) return;
    if (out.wake) wakeToast(out.wake); else toast(t('card.rate_queued'));
    watchCard(id);
    loadAst(id);
  },
  fields: () => { state.sheet = {kind: 'fields'}; },
  // The shared category window: a tap saves at once, "Undo" takes it back.
  'card-cat-pick': () => {
    const c = state.card;
    openChooser('cat', {
      title: t('field.category'), note: `${c.name} · ${t('card.cat_hint')}`, current: c.cat, section: c.row.sec, allowNew: true,
      onPick: async ({id}) => {
        if (id === c.cat) return {same: true};
        const card = await write('POST', '', {category: id});
        if (!card) return null;
        // The "ask the assistant" hint is joined to the toast below (a second toast would replace "Undo").
        const hint = await afterCategoryChange({hint: false});
        return {...card, hint};
      },
      done: (result, out) => (out.same ? '' : `${t('card.cat_saved', {name: state.catById.get(result.id)?.name || ''})}${out.hint ? `. ${t('card.sug_cat_hint')}` : ''}`),
    });
  },
  'delete-ask': () => { state.sheet = {kind: 'delete-part'}; },
  'merge-open': () => { openMerge(); },
  // The other way round: the part that was to stay goes into the other one.
  'merge-swap': () => { const {from, into} = state.sheet; state.sheet = {kind: 'merge-confirm', from: into, into: from}; },
  'merge-go': async () => {
    const {from, into} = state.sheet;
    const out = await guarded(() => send('POST', `/api/warsztat/parts/${from}/merge`, {into}));
    if (!out) return;
    dropRow(from);
    replaceRow(out.row);
    merging.id = null;
    state.sheet = null;
    undoToast(t('card.merged', {name: out.name}), out);
    // The card that stays: read fresh when it is the open one, opened otherwise.
    if (state.card?.id === out.id) await openCard(out.id, true);
    else location.hash = `#/part/${out.id}`;
  },
  'share-part': async () => {
    // The phone's own share sheet (mock-up 08, "Share").
    const url = `${location.origin}${BASE}#/part/${state.card.id}`;
    try { await navigator.share({title: state.card.row.name, url}); } catch { /* cancelled */ }
    return false;
  },
  'copy-link': async () => {
    const url = `${location.origin}${BASE}#/part/${state.card.id}`;
    await copyText(url);
    return false;
  },
};

/** Ask the assistant which box (API). A loose part gets the answer as its
 * proposal; a part in a box gets "Move there" when the answer is another box. */
/** A new category may mean another box: ask at once (API), else a hint. */
async function afterCategoryChange({hint = true} = {}) {
  // The category tiles in Find count parts: refresh them quietly.
  hooks.reload?.();
  if (!(state.card.stock || []).some((x) => x.box != null)) return false;
  if (await getJson('/api/assistant').then((a) => a?.api?.ready).catch(() => false)) { await askBox(state.card.id); return false; }
  if (hint) toast(t('card.sug_cat_hint'));
  return true;
}

async function askBox(id) {
  const out = await suggestBox(id);
  if (out) await showBoxAnswer(out);
}

/** The assistant's answer about a box, on the card: the plan read again (a loose
 * part shows the proposal) and a toast; "Move" when it names another box. */
async function showBoxAnswer(out) {
  await loadPlan(true);
  const msg = t('card.sug_answer', {box: out.box || out.new_box || '—', why: out.reason || ''});
  if (out.in_box && !out.same && out.box_id && out.from) {
    toast(msg, false, {label: t('card.sug_move'), act: 'move-box', v: `${out.from}:${out.box_id}`});
  } else {
    toast(out.in_box && out.same ? `${msg} ${t('card.sug_same')}` : msg);
  }
}

/** Out of box `from`, loose; returns the card (null when it failed). */
async function unboxFrom(from) {
  const code = state.boxById.get(from)?.code || '';
  const card = await write('DELETE', `/box/${from}`);
  if (card) moveMotion();
  if (card) undoToast(t('card.unboxed', {code}), card);
  return card;
}

/** Box chosen in the place window for this card (put in, or move from another box);
 * returns the card, or null when the write failed (the window stays). */
export async function cardBoxChosen(boxId, sheet) {
  const body = {box: boxId};
  if (sheet.purpose === 'move') body.from = sheet.from;
  const card = await write('POST', '/box', body);
  if (card) {
    moveMotion();
    const code = state.boxById.get(boxId)?.code || '';
    undoToast(t(sheet.purpose === 'move' ? 'sort.moved' : 'card.put_in', {code}), card);
    state.sheet = null;
    // A bag in a collecting container is found by its label: offer to print one (ADR-043).
    if (isBagBox(state.boxById.get(boxId)) && !card.labeled) {
      state.sheet = {kind: 'bag-label-ask', part: state.card.id, code};
    }
    if (sheet.purpose !== 'move') planDone(state.card.id);
  }
  return card || null;
}

export const uploads = {
  'part-photo': async (file) => {
    const form = new FormData();
    form.append('photo', file);
    const card = await write('POST', '/photos', form, t('card.saved'));
    if (card) state.photo = Math.max(0, card.photos.length - 1);
    hooks.render();
    return card;
  },
};
