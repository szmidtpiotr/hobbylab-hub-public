/* Start screen (stage 6, P6.6, docs/wyglad-hub2.md 5.3): the page the hub opens on.
 *
 * An overview: what waits for you, what you touched last, the working lists.
 * Find (`#/find`) stays as it was; the screen links to it. Nothing here writes data.
 *
 * Only existing endpoints: `/api/history?limit=60&actor=person` (the part rows) and
 * `/api/intake?status=pending&limit=4` (photos of the queue). They are read after the first
 * paint and a failure just leaves the block out. */

import {ownBoxes} from './boxes.js';
import {LISTS, emptyInventory, sectionParts} from './find.js';
import {esc, getJson, hooks, icon, loading, partRow, shownSection, state} from './core.js';
import {number, t} from './i18n.js';
import {histPart} from './settings.js';
import {marksCount} from './blog.js';

/** The working lists in the order the design gives them ("to check" last, in a plain colour). */
const LIST_ORDER = ['low', 'no_box', 'no_photo', 'no_datasheet', 'not_rated', 'check'];
const RECENT = 6; // parts under "Recently touched"

const data = {hist: [], queue: []};
let seen = '';

/** Read what the page shows besides the snapshot; redraw only when something changed. */
export async function loadStart() {
  const [hist, queue] = await Promise.allSettled([
    getJson('/api/history?limit=60&actor=person'),
    getJson('/api/intake?status=pending&limit=4'),
  ]);
  if (hist.status === 'fulfilled') data.hist = hist.value.entries || [];
  if (queue.status === 'fulfilled') data.queue = (queue.value.items || []).filter((i) => i.photo_url).slice(0, 4);
  const now = JSON.stringify([data.hist.map((e) => e.batch ?? e.id ?? e.at), data.queue.map((i) => i.id)]);
  if (now === seen) return;
  seen = now;
  if (hooks.route?.().name === 'start') hooks.render();
}

const assistantWaiting = () => Object.values(state.status?.assistant?.pending || {}).reduce((sum, n) => sum + (Number(n) || 0), 0);

/** What waits, as [key, count, href] — zeros are left out. */
function waiting() {
  const c = state.status?.counts || {};
  return [['queue', Number(c.add_queue) || 0, '#/add'], ['recovery', Number(c.recovery) || 0, '#/recovery'], ['assistant', assistantWaiting(), '#/assistant']]
    .filter(([, n]) => n > 0);
}

/** Up to `max` different parts the person touched last (from the history), newest first. */
function touched(max) {
  const ids = [];
  for (const entry of data.hist) {
    const id = histPart(entry);
    if (id != null && !ids.includes(id)) ids.push(id);
    if (ids.length >= max) break;
  }
  return ids.map((id) => state.byId.get(id)).filter(Boolean);
}

const partList = (parts) => `<div class="list col partlist">${parts.map((p) => partRow(p)).join('')}</div>`;

/** The address of a working list in Find (with the section the counts are for). */
function listHref(key) {
  const sec = shownSection();
  return `#/find?list=${key}&sec=${sec ? sec.id : 'all'}`;
}

function listCounts() {
  const own = sectionParts();
  return LIST_ORDER.filter((k) => LISTS[k]).map((k) => [k, own.filter(LISTS[k]).length]);
}

const allPartsLink = () => `<a class="startall" href="#/find">${esc(t('start.all_parts', {n: number(state.snap.parts.length)}))}${icon('next')}</a>`;

const countsLine = () => `${esc(t('start.parts', {n: number(state.snap.parts.length)}))} · ${esc(t('start.boxes', {n: number(ownBoxes().length)}))}`;

function sortCard() {
  const own = sectionParts();
  const stocked = own.filter((p) => p.q.k !== 'none').length;
  const sorted = stocked - own.filter(LISTS.no_box).length;
  return `<div class="card col sort-card" style="gap:10px"><span class="lbl">${esc(t('sort.kicker'))}</span>
      <p class="sm">${esc(t('sort.progress', {done: number(sorted), all: number(stocked)}))}</p>
      <div class="meter"><b style="width:${stocked ? Math.round((sorted / stocked) * 100) : 100}%"></b></div>
      <a class="btn" href="#/sort">${icon('sort')}${esc(t('sort.start'))}</a></div>`;
}

/* --- what waits ---------------------------------------------------------- */

function waitingCard() {
  const rows = waiting();
  if (!rows.length) return `<p class="muted startnone startwaiting">${esc(t('start.nothing'))}</p>`;
  return `<section class="card col startcard startwaiting" style="gap:8px"><h2 class="lbl">${esc(t('start.waiting'))}</h2>
    ${rows.map(([key, n, href]) => {
      const photos = key === 'queue' && data.queue.length
        ? `<span class="wthumbs">${data.queue.map((i) => `<img src="${esc(`${i.photo_url}${i.photo_url.includes('?') ? '&' : '?'}w=160`)}" alt="" loading="lazy" decoding="async" width="44" height="44">`).join('')}</span>`
        : `<span class="wicon">${icon(key === 'queue' ? 'inbox' : key === 'recovery' ? 'recycle' : 'spark')}</span>`;
      return `<a class="wrow" href="${href}">${photos}<span class="grow">${esc(t(`start.w.${key}`, {n: number(n)}))}</span>${icon('next')}</a>`;
    }).join('')}</section>`;
}

function recentCard() {
  const parts = touched(RECENT);
  return `<section class="card col startcard startrecent" style="gap:12px"><h2 class="lbl">${esc(t('start.recent'))}</h2>
    ${parts.length ? partList(parts) : `<p class="muted">${esc(t('start.recent_none'))}</p>`}
    ${allPartsLink()}</section>`;
}

function listsCard() {
  return `<div class="card startcard startlistscard"><div class="lbl" style="margin-bottom:8px">${esc(t('lists.title'))}</div>
    <div class="lists startlists">${listCounts().map(([k, n]) => `<a class="wl${n ? '' : ' zero'}" href="${listHref(k)}">${esc(t(`lists.${k}`))}<span class="ct">${esc(number(n))}</span></a>`).join('')}</div></div>`;
}

/** A quiet entry to the blog list: a link, not a card (the list is for the owner's chronicle). */
const blogLink = () => `<a class="startall startblog" href="#/blog">${esc(t('blog.entry', {n: number(marksCount())}))}${icon('next')}</a>`;

const quickActions = () => `<div class="row wrap startquick"><a class="btn pri" href="#/add">${icon('camera')}${esc(t('start.add_photo'))}</a>
    <a class="btn" href="#/add/manual">${esc(t('empty.type'))}</a></div>`;

function startBody() {
  return `<div class="startscreen col">
    <header class="col" style="gap:4px"><h1 class="h1">${esc(t('start.title'))}</h1><p class="sm mut">${countsLine()}</p></header>
    <div class="startgrid">
      <div class="col startmain">${waitingCard()}${recentCard()}${quickActions()}</div>
      <aside class="col startside">${listsCard()}${sortCard()}${blogLink()}</aside>
    </div></div>`;
}

/* --- the screen ---------------------------------------------------------- */

export function startView() {
  if (!state.snap) {
    return state.error ? `<div class="empty">${esc(t('state.error', {msg: state.error}))}</div>` : loading();
  }
  if (!state.snap.parts.length) return emptyInventory();
  return startBody();
}

// Links do the work here; the table exists so the screen registers like the others.
export const actions = {};
