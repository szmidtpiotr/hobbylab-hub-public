/* Find parts: search in the browser over the whole snapshot (step U1). */

import {PAGE, boxChip, esc, fold, hostChip, isLoose, partLink, getJson, guarded, hooks, icon, partRow, qtyChip, replaceRow, sectionOf, sections, send, shownSection, state, thumb, undoToast, loading} from './core.js';
import {language, number, t} from './i18n.js';
import {unitHit} from './units.js';
import {animateNext} from './fx.js';
import {fixIds, loadFixTotals} from './fixes.js';

/* --- search ------------------------------------------------------------- */

function textHits(query) {
  const tokens = fold(query).split(/\s+/).filter(Boolean);
  const hits = [];
  for (const p of state.snap.parts) {
    const [text, squashed, name] = state.hay.get(p.id);
    if (!tokens.every((tok) => text.includes(tok) || squashed.includes(tok))) continue;
    // A hit in the name goes before a hit in the description, a shorter name
    // before a longer one: "555" should show NE555 first.
    const inName = tokens.every((tok) => name.includes(tok)) ? 0 : 1;
    hits.push([inName, name.length, p]);
  }
  hits.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  return hits.map((h) => h[2]);
}

function queryHits(query) {
  const raw = query.trim();
  if (!raw) return state.snap.parts;
  // "#591" is a part id; a bare number may be one too, so it goes first.
  const id = raw.match(/^#?(\d+)$/);
  const exact = id ? state.byId.get(Number(id[1])) : null;
  if (raw.startsWith('#')) return exact ? [exact] : [];
  // "P367" is the number written on a bag — exact, "P36" is another bag.
  const label = raw.toUpperCase();
  if (/^P\d+$/.test(label)) return state.snap.parts.filter((p) => (p.lbl || []).includes(label));
  const found = textHits(raw);
  return exact ? [exact, ...found.filter((p) => p !== exact)] : found;
}

function inCategory(part, catId) {
  for (let cat = state.catById.get(part.cat); cat; cat = state.catById.get(cat.parent)) {
    if (cat.id === catId) return true;
  }
  return false;
}

export const LISTS = {
  no_box: isLoose,
  check: (p) => p.chk,
  no_datasheet: (p) => p.q.k !== 'none' && !p.ds && !p.dsn,
  not_rated: (p) => !p.rt,
  // Parts with no photo at all — typed in early, often a sample-book strip.
  no_photo: (p) => p.q.k !== 'none' && !p.thumb,
  low: (p) => p.low,
  // Parts with an open card fix proposed by an external agent (P9.5); shown while there is one.
  fix_proposals: (p) => fixIds.has(p.id),
};

/** The lists offered now: "has a proposal" only while some part has one (or it is the one on). */
const listKeys = () => Object.keys(LISTS).filter((k) => k !== 'fix_proposals' || fixIds.size > 0 || state.list === k);

// Find has three views of the same hits: the list, the category tree, the boxes.
const TABS = ['results', 'cats', 'boxes'];
const TOP_CATS = 10; // the tree shows this many top categories before "Show more"
const tree = {open: new Set(), shut: new Set(), all: false};

/** A query that names one thing ("#591", "P367") finds it in any section. */
const namesOneThing = () => /^(#\d+|P\d+)$/i.test(state.q.trim());

/** Hits for the query and every filter except the section and the category. */
function scopedHits() {
  let parts = queryHits(state.q);
  if (state.mount !== 'all') parts = parts.filter((p) => p.m === state.mount);
  if (state.pkg) parts = parts.filter((p) => p.pk === state.pkg);
  if (state.list) parts = parts.filter(LISTS[state.list]);
  return parts;
}

const inSection = (p, sec) => !sec || sectionOf(p)?.id === sec.id;

/** Hits in the section shown, with every filter except the category. */
function baseHits(scoped = scopedHits()) {
  const sec = shownSection();
  return sec && !namesOneThing() ? scoped.filter((p) => inSection(p, sec)) : scoped;
}

/** Every part of the section shown — what the working lists count. */
export const sectionParts = () => {
  const sec = shownSection();
  return sec ? state.snap.parts.filter((p) => inSection(p, sec)) : state.snap.parts;
};

/** The section switch: Parts · Tools · Models · Everything, each with the
 * number of hits for the current search, so a hit elsewhere is never hidden. */
function sectionBar(scoped) {
  const all = sections();
  if (all.length < 2) return '';
  const shown = shownSection();
  const counts = new Map();
  for (const p of scoped) { const id = sectionOf(p)?.id; counts.set(id, (counts.get(id) || 0) + 1); }
  const button = (value, label, n, on) => `<button role="tab" data-act="find-sec" data-v="${value}" class="${on ? 'on' : ''}" aria-selected="${on}">${esc(label)}<span class="ct">${esc(number(n))}</span></button>`;
  return `<div class="seg secbar" role="tablist" aria-label="${esc(t('find.sections'))}">
      ${all.map((s) => button(s.id, s.name, counts.get(s.id) || 0, shown?.id === s.id)).join('')}
      ${button('all', t('find.section.all'), scoped.length, !shown)}</div>`;
}

// Sort orders of the list. Parts without the key (no P number, loose) go last.
export const SORTS = ['new', 'name', 'value', 'id', 'p', 'box'];
const NUM = {numeric: true, sensitivity: 'base'};
/** The number written on the bag ("P886" → 886), null when the part has none. */
const pNumber = (part) => {
  const hit = (part.lbl || []).map((l) => /^P(\d+)$/i.exec(l)).find(Boolean);
  return hit ? Number(hit[1]) : null;
};
/** The code of the first box the part lies in ("D15"), '' when loose. */
const boxCode = (part) => state.boxById.get(part.locs?.[0]?.box)?.code || '';
const last = (x) => (x == null || x === '' ? 1 : 0);

function sorted(parts) {
  const byNameNum = (a, b) => a.name.localeCompare(b.name, language(), NUM);
  // A search keeps its relevance order until the person picks an order by hand.
  if (state.q.trim() && !state.sortSet) return parts;
  switch (state.sort) {
    case 'value':
      return [...parts].sort((a, b) => (a.v ?? Infinity) - (b.v ?? Infinity) || byNameNum(a, b));
    case 'id':
      return [...parts].sort((a, b) => a.id - b.id);
    case 'new':
      return [...parts].sort((a, b) => b.id - a.id);
    case 'p':
      return [...parts].sort((a, b) => {
        const [x, y] = [pNumber(a), pNumber(b)];
        return last(x) - last(y) || (x ?? 0) - (y ?? 0) || byNameNum(a, b);
      });
    case 'box':
      return [...parts].sort((a, b) => {
        const [x, y] = [boxCode(a), boxCode(b)];
        return last(x) - last(y) || x.localeCompare(y, undefined, NUM) || byNameNum(a, b);
      });
    default:
      return [...parts].sort(byNameNum);
  }
}

function results(base = baseHits()) {
  const parts = state.cat != null ? base.filter((p) => inCategory(p, state.cat)) : base;
  return sorted(parts);
}

/** How many hits sit in each category, its subcategories included. */
function catCounts(parts) {
  const counts = new Map();
  for (const p of parts) {
    for (let cat = state.catById.get(p.cat); cat; cat = state.catById.get(cat.parent)) {
      counts.set(cat.id, (counts.get(cat.id) || 0) + 1);
    }
  }
  return counts;
}

const catKidsOf = (id) => state.snap.categories.filter((c) => (c.parent ?? null) === id);

function catPath(id) {
  const list = [];
  for (let cat = state.catById.get(id); cat; cat = state.catById.get(cat.parent)) list.unshift(cat);
  return list;
}

function catNode(cat, level, counts, path) {
  const n = counts.get(cat.id) || 0;
  const kids = catKidsOf(cat.id).filter((k) => counts.get(k.id)).sort((a, b) => (counts.get(b.id) || 0) - (counts.get(a.id) || 0));
  const open = kids.length && !tree.shut.has(cat.id) && (tree.open.has(cat.id) || path.has(cat.id));
  const on = state.cat === cat.id;
  const toggle = kids.length
    ? `<button class="bt-fold${open ? ' open' : ''}" data-act="cat-fold" data-v="${cat.id}" aria-expanded="${open ? 'true' : 'false'}" aria-label="${esc(t(open ? 'boxes.fold' : 'boxes.unfold'))}">${icon('next')}</button>`
    : '<span class="bt-fold none"></span>';
  return `<div class="bt-row${on ? ' on' : ''}" style="--lvl:${level}">${toggle}
      <button class="bt-link" data-act="cat-pick" data-v="${cat.id}"${on ? ' aria-current="true"' : ''}>
        <span class="grow nm">${esc(cat.name)}</span><span class="ct">${esc(number(n))}</span></button></div>
    ${open ? kids.map((k) => catNode(k, level + 1, counts, path)).join('') : ''}`;
}

function catTree(base) {
  const counts = catCounts(base);
  const path = new Set(state.cat != null ? catPath(state.cat).map((c) => c.id) : []);
  const tops = catKidsOf(null).filter((c) => counts.get(c.id)).sort((a, b) => (counts.get(b.id) || 0) - (counts.get(a.id) || 0));
  // The chosen category stays visible even when it is past the first ten.
  const shown = tree.all ? tops : tops.filter((c, i) => i < TOP_CATS || path.has(c.id));
  const hidden = tops.length - shown.length;
  const nCats = state.snap.categories.filter((c) => counts.get(c.id)).length;
  return `<aside class="card btree ctree" aria-label="${esc(t('find.categories'))}">
      <span class="lbl" style="padding:0 8px">${esc(t('find.tree_head', {c: number(nCats), n: number(base.length)}))}</span>
      <div class="bt-list">${shown.map((c) => catNode(c, 0, counts, path)).join('') || `<p class="mut sm">${esc(t('find.empty'))}</p>`}</div>
      ${hidden > 0 ? `<button class="btn" data-act="cat-all" style="align-self:flex-start">${esc(t('find.more', {n: number(hidden)}))}</button>` : ''}
      ${tree.all && tops.length > TOP_CATS ? `<button class="btn" data-act="cat-all" style="align-self:flex-start">${esc(t('find.fewer'))}</button>` : ''}
    </aside>`;
}

function filterBar(base) {
  const seg = (value, label) => `<button data-act="mount" data-v="${value}" class="${state.mount === value ? 'on' : ''}">${esc(label)}</button>`;
  // Packages that occur among the hits (with the chosen category), most common first.
  const inCat = state.cat != null ? base.filter((p) => inCategory(p, state.cat)) : base;
  const pk = new Map();
  for (const p of inCat) if (p.pk) pk.set(p.pk, (pk.get(p.pk) || 0) + 1);
  if (state.pkg && !pk.has(state.pkg)) pk.set(state.pkg, 0);
  const packages = [...pk.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const pkgSelect = packages.length ? `<label class="btn pkgsel${state.pkg ? ' on' : ''}">
      <span>${esc(t('find.package'))}</span>
      <select data-pkg data-nodirty aria-label="${esc(t('find.package'))}">
        <option value="">${esc(t('find.package.any'))}</option>
        ${packages.map(([name, n]) => `<option value="${esc(name)}"${state.pkg === name ? ' selected' : ''}>${esc(name)} (${number(n)})</option>`).join('')}
      </select></label>` : '';
  const cat = state.cat != null ? state.catById.get(state.cat) : null;
  return `<div class="filters">
      <span class="lbl">${esc(t('find.mount'))}</span>
      <div class="seg">${seg('all', t('find.mount.all'))}${seg('SMD', 'SMD')}${seg('THT', 'THT')}</div>
      ${pkgSelect}
      ${state.pkg ? `<button class="chip fchip" data-act="pkg-clear" aria-label="${esc(t('find.package.clear'))}">${esc(state.pkg)} ${icon('close')}</button>` : ''}
      <label class="btn pkgsel${state.sort !== 'new' ? ' on' : ''}">${icon('sort')}<span>${esc(t('find.sort'))}</span>
        <select data-sort data-nodirty aria-label="${esc(t('find.sort'))}">
          ${SORTS.map((k) => `<option value="${k}"${state.sort === k ? ' selected' : ''}>${esc(t(`find.sort.${k}`))}</option>`).join('')}
        </select></label>
      ${cat && state.findTab !== 'cats' ? `<button class="chip fchip" data-act="cat" data-v="${cat.id}" aria-label="${esc(t('find.category.clear'))}">${esc(t('find.category', {name: cat.name}))} ${icon('close')}</button>` : ''}
    </div>`;
}

/* A P-number of something still in the Add queue is not a part yet: look it
 * up in the queue, so "P683" finds the thing waiting for approval. */
const queued = {label: '', items: null, at: 0};

function queuedHits(query) {
  const label = query.trim().toUpperCase().replace(/\s+/g, '');
  if (!/^P\d+$/.test(label)) return [];
  if (queued.label !== label || Date.now() - queued.at > 15000) {
    queued.label = label;
    queued.at = Date.now();
    queued.items = null;
    getJson('/api/intake?status=pending&limit=200')
      .then((data) => { if (queued.label === label) { queued.items = data.items || []; hooks.render(); } })
      .catch(() => { queued.items = []; });
  }
  return (queued.items || []).filter((i) => i.label === label);
}

function queuedRow(item) {
  const name = item.recovery?.name || item.payload_text || t('find.queued_unnamed');
  return `<button class="prow queued" data-act="find-queued" data-v="${item.id}">
      <span class="grow"><b>${esc(name)}</b><br><span class="sm mut">${esc(t('find.queued', {label: item.label}))}</span></span>
      <span class="chip">${esc(item.label)}</span></button>`;
}

function listBlock(parts) {
  const shown = parts.slice(0, state.shown);
  const left = parts.length - shown.length;
  const waiting = shown.length ? [] : queuedHits(state.q);
  return `<div class="list partlist">
      ${shown.length ? shown.map((p) => partRow(p)).join('') : waiting.length ? waiting.map(queuedRow).join('') : emptyHits()}
      ${left > 0 ? `<button class="btn listmore" data-act="more">${esc(t('find.more', {n: number(Math.min(left, PAGE))}))}</button>` : ''}
    </div>`;
}

/** Nothing found: say so, and offer the next step (add it, or drop the filters). */
function emptyHits() {
  const q = state.q.trim();
  const narrowed = activeFilters() > 0;
  return `<div class="empty col" style="gap:12px;align-items:center">
      <span>${esc(t('find.empty'))}</span>
      <div class="row wrap" style="justify-content:center">
        ${narrowed ? `<button class="btn" data-act="find-reset">${icon('close')}${esc(t('find.clear_filters'))}</button>` : ''}
        ${q && !q.startsWith('#') ? `<button class="btn pri" data-act="find-add-manual">${icon('plus')}${esc(t('find.add_this', {q}))}</button>` : ''}
      </div>
      ${q && !q.startsWith('#') ? `<span class="sm mut">${esc(t('find.add_this_hint'))}</span>` : ''}</div>`;
}

/** The list the person is working through in Find, as part ids in the order
 * shown — or null when nothing narrows Find (no search text, no filter, no
 * working list), because then there is no "next part" to go to (P1.1). */
export function workingList() {
  if (!state.snap || (!state.q.trim() && activeFilters() === 0)) return null;
  return results().map((p) => p.id);
}

/** How many filters narrow the hits (mount, package, working list, category). */
export function activeFilters() {
  return (state.mount !== 'all') + Boolean(state.pkg) + Boolean(state.list) + (state.cat != null);
}

/** A redraw key for the filters sheet: any change of a filter redraws it. */
export function filterKey() {
  return [state.findTab, state.mount, state.pkg, state.list, state.cat, state.sort, state.sec].join('|');
}

/** Phone: one "Filters (n)" button, and the active filters as removable chips. */
function filterButton() {
  const n = activeFilters();
  const cat = state.cat != null ? state.catById.get(state.cat) : null;
  const chips = [
    state.findTab !== 'results' ? `<button class="chip fchip" data-act="find-tab" data-v="results" aria-label="${esc(t('find.tab_off'))}">${esc(t(`find.tab.${state.findTab}`))} ${icon('close')}</button>` : '',
    state.mount !== 'all' ? `<button class="chip fchip" data-act="mount" data-v="all">${esc(state.mount)} ${icon('close')}</button>` : '',
    state.pkg ? `<button class="chip fchip" data-act="pkg-clear">${esc(state.pkg)} ${icon('close')}</button>` : '',
    cat ? `<button class="chip fchip" data-act="cat-pick" data-v="">${esc(cat.name)} ${icon('close')}</button>` : '',
  ].join('');
  return `<div class="row wrap findfold">
      <button class="btn" data-act="find-filters" aria-haspopup="dialog" aria-pressed="${n ? 'true' : 'false'}">${icon('sort')}${esc(n ? t('find.filters_n', {n}) : t('find.filters'))}</button>
      ${chips}</div>`;
}

/** The filters sheet (phone): view, mount, package, order, working lists. */
export function filtersSheet() {
  const base = baseHits();
  const counts = Object.fromEntries(Object.entries(LISTS).map(([k, f]) => [k, sectionParts().filter(f).length]));
  const tab = TABS.includes(state.findTab) ? state.findTab : 'results';
  return `<h2 class="h2">${esc(t('find.filters'))}</h2>
    <span class="lbl">${esc(t('find.view'))}</span>
    <div class="seg findtabs" role="tablist">${TABS.map((k) => `<button role="tab" data-act="find-tab" data-v="${k}" class="${tab === k ? 'on' : ''}" aria-selected="${tab === k}">${esc(t(`find.tab.${k}`))}</button>`).join('')}</div>
    ${filterBar(base)}
    <span class="lbl">${esc(t('lists.title'))}</span>
    <div class="lists">${listButtons(counts)}</div>
    <div class="row wrap end">${activeFilters() ? `<button class="btn quiet" data-act="find-reset">${esc(t('find.clear_filters'))}</button>` : ''}
      <button class="btn pri" data-act="sheet-close">${esc(t('find.show_n', {n: results(base).length}))}</button></div>`;
}

/** Phone (P1.5): the working lists as a row of chips on the Find screen itself,
 * one tap applies a list; the chip that is on carries a cross and a tap turns it
 * off. The same lists stay in the filters sheet. Hidden on a desk (the side
 * panel shows them there). */
function listChips() {
  const own = sectionParts();
  const chips = listKeys().map((k) => [k, LISTS[k]]).map(([k, f]) => {
    const on = state.list === k;
    const name = t(`lists.${k}`);
    return `<button class="chip wlchip${on ? ' on' : ''}" data-act="list" data-v="${k}" aria-pressed="${on}"${on ? ` aria-label="${esc(t('find.list_off', {name}))}"` : ''}>${k === 'check' ? '<span class="dia"></span>' : ''}${esc(name)}<span class="ct">${esc(number(own.filter(f).length))}</span>${on ? icon('close') : ''}</button>`;
  }).join('');
  return `<div class="wlrow" role="group" aria-label="${esc(t('lists.title'))}">${chips}</div>`;
}

function listButtons(counts) {
  return listKeys().map((k) => `<button class="wl${state.list === k ? ' on' : ''}" data-act="list" data-v="${k}">
      ${k === 'check' ? '<span class="dia"></span>' : ''}${esc(t(`lists.${k}`))}<span class="ct">${esc(number(counts[k]))}</span></button>`).join('');
}

function crumbs() {
  const path = state.cat != null ? catPath(state.cat) : [];
  return `<nav class="crumb">${path.length ? `<a href="#/find" data-act="cat-pick" data-v="">${esc(t('find.mount.all'))}</a>` : `<span>${esc(t('find.mount.all'))}</span>`}
    ${path.map((c, i) => ` › ${i === path.length - 1 ? `<span>${esc(c.name)}</span>` : `<a href="#/find" data-act="cat-pick" data-v="${c.id}">${esc(c.name)}</a>`}`).join('')}</nav>`;
}

function boxesTab(parts) {
  // The same hits, by the box they lie in; "loose" last.
  const groups = new Map();
  let loose = 0;
  for (const p of parts) {
    if (p.q.k === 'none') continue;
    if (!p.locs.length) { if (isLoose(p)) loose += 1; continue; }
    for (const l of p.locs) groups.set(l.box, (groups.get(l.box) || 0) + 1);
  }
  const rows = [...groups.entries()].map(([id, n]) => [state.boxById.get(id), n]).filter(([b]) => b)
    .sort((a, b) => b[1] - a[1] || a[0].code.localeCompare(b[0].code, undefined, {numeric: true}));
  return `<div class="card col boxtree">
      ${rows.map(([b, n]) => `<a class="boxrow" href="#/box/${b.id}">
        ${b.photo ? thumb(b.photo, 'sm') : '<span class="th sm none"></span>'}
        <span class="chip bx">${esc(b.code)}</span><span class="grow nm">${esc(b.path)}</span>
        <span class="ct">${esc(t('boxes.parts', {n}))}</span></a>`).join('')}
      ${loose ? `<a class="boxrow" href="#/sort"><span class="th sm none"></span><span class="chip bx loose">${esc(t('box.loose'))}</span>
        <span class="grow nm mut">${esc(t('boxes.loose_hint'))}</span><span class="ct">${esc(t('boxes.parts', {n: loose}))}</span></a>` : ''}
      ${rows.length || loose ? '' : `<p class="mut">${esc(t('find.empty'))}</p>`}
    </div>`;
}

// "PR3" is a project's number (ADR-032): the search offers to open it.
function projectHit(q) {
  const m = q.match(/^PR\s*(\d+)$/i);
  if (!m) return '';
  return `<a class="card row" href="#/project/${m[1]}" style="gap:10px">${icon('folder')}<b class="grow">${esc(t('find.open_project', {ref: `PR${m[1]}`}))}</b>${icon('next')}</a>`;
}

export function findView() {
  loadFixTotals(20000); // which parts wait for a person's decision on an agent's proposal (P9.5)
  if (!state.snap) {
    return state.error
      ? `<div class="empty">${esc(t('state.error', {msg: state.error}))}</div>`
      : `${loading()}`;
  }
  if (!state.snap.parts.length) return emptyInventory();
  const tab = TABS.includes(state.findTab) ? state.findTab : 'results';
  const scoped = scopedHits();
  const base = baseHits(scoped);
  const parts = results(base);
  const q = state.q.trim();
  const cat = state.cat != null ? state.catById.get(state.cat) : null;
  const sec = shownSection();
  let title;
  if (cat && tab === 'cats') title = t('find.cat_title', {name: cat.name, n: number(parts.length)});
  else if (q) title = t('find.results', {n: parts.length, q});
  // "11 parts" would be wrong for tools: outside the first section they are things.
  else title = t(sec && sec.id === sections()[0]?.id ? 'find.count' : 'find.count_things', {n: parts.length});
  const tabs = `<div class="seg findtabs" role="tablist">${TABS.map((k) => `<button role="tab" data-act="find-tab" data-v="${k}" class="${tab === k ? 'on' : ''}" aria-selected="${tab === k}">${esc(t(`find.tab.${k}`))}</button>`).join('')}</div>`;
  const head = `${sectionBar(scoped)}<div class="row wrap" style="justify-content:space-between;gap:16px;align-items:flex-end">
      <div class="col" style="gap:6px"><span class="lbl">${esc(q || cat ? t('find.kicker') : sec && sections().length > 1 ? sec.name : t('find.all'))}</span>
        <h1 class="h1">${esc(title)}</h1></div>${tabs}</div>
    ${filterButton()}
    ${listChips()}`;

  if (tab === 'cats') {
    return `${head}
      <div class="bxwrap ctwrap${cat ? ' picked' : ''}">
        ${catTree(base)}
        <section class="col" style="gap:14px">${crumbs()}${filterBar(base)}${listBlock(parts)}</section>
      </div>`;
  }
  if (tab === 'boxes') {
    return `${head}${filterBar(base)}${boxesTab(parts)}`;
  }

  const own = sectionParts();
  const stockedCount = own.filter((p) => p.q.k !== 'none').length;
  const sortedCount = stockedCount - own.filter(LISTS.no_box).length;
  const counts = Object.fromEntries(Object.entries(LISTS).map(([k, f]) => [k, own.filter(f).length]));
  const lists = listButtons(counts);
  const topCats = state.snap.categories.filter((c) => c.parent == null && c.total > 0 && (!sec || (c.sec ?? sections()[0]?.id) === sec.id)).slice(0, 14);
  const cats = topCats.map((c) => `<button class="wl${state.cat === c.id ? ' on' : ''}" data-act="cat" data-v="${c.id}">${esc(c.name)}<span class="ct">${esc(number(c.total))}</span></button>`).join('');

  return `${head}
    ${q ? summaryLine(parts) : ''}
    ${q ? topHit(parts) : ''}
    ${filterBar(base)}
    ${state.list === 'no_datasheet' ? `<div class="row wrap"><button class="btn" data-act="ast-datasheets">${icon('spark')}${esc(t('ast.datasheets'))}</button>
      <span class="sm mut">${esc(t('ast.datasheets_hint'))}</span></div>` : ''}
    ${projectHit(q)}
    ${unitHit(q)}
    <div class="find${q ? ' searching' : ''}">
      ${listBlock(parts)}
      <aside class="side">
        <div class="card"><div class="lbl" style="margin-bottom:8px">${esc(t('lists.title'))}</div><div class="lists">${lists}</div></div>
        <div class="card col sort-card" style="gap:10px"><span class="lbl">${esc(t('sort.kicker'))}</span>
          <p class="sm">${esc(t('sort.progress', {done: number(sortedCount), all: number(stockedCount)}))}</p>
          <div class="meter"><b style="width:${stockedCount ? Math.round((sortedCount / stockedCount) * 100) : 100}%"></b></div>
          <a class="btn" href="#/sort">${icon('sort')}${esc(t('sort.start'))}</a></div>
        <div class="card cats-card"><div class="row"><button class="linkish catshead grow" data-act="find-tab" data-v="cats"><span class="lbl">${esc(t('find.categories'))}</span>${icon('next')}</button></div><div class="cats">${cats}</div></div>
      </aside>
    </div>`;
}

/** "3 parts in 2 boxes", and which other spelling the search also took (mock-up 07). */
function summaryLine(parts) {
  const boxes = new Set(parts.flatMap((p) => p.locs.map((l) => l.box)));
  const raw = state.q.trim();
  const folded = fold(raw);
  const also = folded !== raw.toLowerCase() || !parts.length ? '' : (() => {
    // A plain-letters query also matched names with Polish letters: say so.
    const hit = parts.find((p) => fold(p.name).includes(folded) && !p.name.toLowerCase().includes(raw.toLowerCase()));
    if (!hit) return '';
    const at = fold(hit.name).indexOf(folded);
    return hit.name.slice(at, at + raw.length);
  })();
  return `<p class="sm mut findsum">${also ? `${esc(t('find.also', {word: also}))} · ` : ''}${esc(t('find.in_boxes', {n: parts.length, b: boxes.size}))}</p>`;
}

/** The first hit you have becomes a big card: where it is, took one (mock-up 06;
 * on a desk too since the UI audit 2026-11-19, so "Took one" is one click away). */
function topHit(parts) {
  const p = parts[0];
  if (!p || p.q.k === 'none') return '';
  const box = p.locs.map((l) => state.boxById.get(l.box)).find(Boolean);
  const exact = p.q.k === 'exact' && Number(p.q.n) > 0 && p.locs.length <= 1;
  // "Put back 1" follows the same rules as taking; at zero ("all taken") it is the one button.
  const back = p.q.k === 'exact' && p.locs.length <= 1;
  return `<section class="card col tophit" style="gap:12px">
      <span class="lbl tt">${esc(t('find.have_it'))}</span>
      <div class="row" style="gap:12px;align-items:flex-start"><a class="thlink" href="#/part/${p.id}" data-act="peek-full" tabindex="-1" aria-hidden="true">${thumb(p.thumb)}</a>
        <div class="col grow" style="gap:6px"><h3 class="h3">${partLink(p.id, p.name)}${icon('next')}</h3>
          <div class="row wrap">${(p.lbl || []).slice(0, 1).map((l) => `<span class="chip pt">${esc(l)}</span>`).join('')}<span class="chip no">#${p.id}</span>${qtyChip(p.q, p.low)}</div></div></div>
      <div class="col" style="gap:4px"><span class="lbl">${esc(t('find.box'))}</span>
        ${box ? `<b class="h2">${esc(box.code.split('/').join(' / '))}</b><span class="sm mut">${esc(box.path)}</span>` : (p.in || []).length ? p.in.slice(0, 2).map((h) => hostChip(h)).join('') : boxChip('')}</div>
      <div class="row wrap">
        ${exact ? `<button class="btn pri" data-act="find-take" data-v="${p.id}">${icon('minus')}${esc(t('card.take_one'))}</button>` : ''}
        ${back ? `<button class="btn${exact ? '' : ' pri'}" data-act="find-put-back" data-v="${p.id}">${icon('plus')}${esc(t('card.put_back_one'))}</button>` : ''}
        <button class="btn quiet" data-act="to-project" data-v="${p.id}">${esc(t('menu.to_project'))}</button></div>
    </section>`;
}

/** No parts at all yet (mock-up 21, "Your inventory is empty"). */
export function emptyInventory() {
  return `<div class="card col emptyinv">
      <span class="lbl">${esc(t('empty.kicker'))}</span>
      <h1 class="h1">${esc(t('empty.title'))}</h1>
      <p class="mut">${esc(t('empty.body'))}</p>
      <div class="row wrap"><a class="btn pri" href="#/add">${icon('camera')}${esc(t('empty.add'))}</a>
        <a class="btn" href="#/add/manual">${esc(t('empty.type'))}</a></div></div>`;
}

/** A change of what the list shows (a filter, a tab, a section, the order): the list fades in again
 * (120 ms), so the eye sees that it changed and not the rows jumping. Only for a click or a choice —
 * never for typing in the search field, which does not call this (docs/ruch-hub2.md: no motion on typing). */
export function fadeList() {
  animateNext('fade', {target: '#view .partlist, #view .boxtree'});
}

export const actions = {
  'find-queued': (v) => { location.hash = `#/add/item/${v}`; return false; },
  mount: (v) => { fadeList(); state.mount = v; state.shown = PAGE; },
  // Another section: its own categories, so the chosen category goes.
  'find-sec': (v) => { fadeList(); state.sec = v === 'all' ? 'all' : Number(v); state.cat = null; state.shown = PAGE; },
  cat: (v) => { fadeList(); state.cat = state.cat === Number(v) ? null : Number(v); state.shown = PAGE; },
  'cat-pick': (v, el, event) => {
    event?.preventDefault();
    fadeList();
    state.cat = v === '' || v == null ? null : Number(v);
    // Choosing a category unfolds the way to it, even a branch folded by hand.
    if (state.cat != null) for (const c of catPath(state.cat)) tree.shut.delete(c.id);
    state.shown = PAGE;
  },
  'cat-fold': (v) => {
    const id = Number(v);
    const open = document.querySelector(`.bt-fold.open[data-act="cat-fold"][data-v="${id}"]`);
    tree.open.delete(id); tree.shut.delete(id);
    (open ? tree.shut : tree.open).add(id);
  },
  'cat-all': () => { tree.all = !tree.all; },
  'find-filters': () => { state.sheet = {kind: 'find-filters', k: filterKey()}; },
  'find-reset': () => { fadeList(); state.mount = 'all'; state.pkg = ''; state.list = null; state.cat = null; state.shown = PAGE; },
  'find-tab': (v) => { fadeList(); state.findTab = v; state.shown = PAGE; if (location.hash && !location.hash.startsWith('#/find')) location.hash = '#/find'; },
  'pkg-clear': () => { fadeList(); state.pkg = ''; state.shown = PAGE; },
  list: (v) => { fadeList(); state.list = state.list === v ? null : v; state.shown = PAGE; },
  more: () => { state.shown += PAGE; },
  'find-take': async (v) => {
    const card = await guarded(() => send('POST', `/api/warsztat/parts/${Number(v)}/take`));
    if (!card) return;
    replaceRow(card.row);
    undoToast(t('card.took'), card);
  },
  'find-put-back': async (v) => {
    const card = await guarded(() => send('POST', `/api/warsztat/parts/${Number(v)}/put-back`));
    if (!card) return;
    replaceRow(card.row);
    undoToast(t('card.put_back'), card);
  },
};

/* --- search state in the address -------------------------------------------
 * "#/find?q=LM358&cat=12" survives a reload and can be shared. The address is
 * replaced, not pushed, so typing does not fill the Back history. */

export function findHash() {
  const p = new URLSearchParams();
  if (state.q.trim()) p.set('q', state.q);
  if (state.findTab !== 'results') p.set('tab', state.findTab);
  if (state.sec != null && state.sec !== sections()[0]?.id) p.set('sec', state.sec);
  if (state.cat != null) p.set('cat', state.cat);
  if (state.list) p.set('list', state.list);
  if (state.pkg) p.set('pkg', state.pkg);
  if (state.mount !== 'all') p.set('mount', state.mount);
  if (state.sort !== 'new' || (state.sortSet && state.q.trim())) p.set('sort', state.sort);
  const query = p.toString();
  return `#/find${query ? `?${query}` : ''}`;
}

/** Keep the address in step with the search (called after each redraw of Find). */
// The address Find last wrote or read. A redraw that runs between the moment
// the address was changed from outside ("#/find?q=…") and the hashchange that
// reads it still holds the old search; it must not overwrite that address.
let synced = '';

export function syncFindUrl() {
  const hash = findHash();
  if (location.hash !== hash) {
    if (location.hash !== synced && location.hash.startsWith('#/find?')) return;
    history.replaceState(history.state, '', `${location.pathname}${location.search}${hash}`);
  }
  synced = location.hash;
}

/** Read the search from "#/find?…" (on start and when such a link is opened). */
export function readFindUrl() {
  const at = location.hash.indexOf('?');
  if (!location.hash.startsWith('#/find') || at < 0) return;
  synced = location.hash;
  const p = new URLSearchParams(location.hash.slice(at + 1));
  state.q = p.get('q') || '';
  state.findTab = TABS.includes(p.get('tab')) ? p.get('tab') : 'results';
  state.sec = p.get('sec') === 'all' ? 'all' : /^\d+$/.test(p.get('sec') || '') ? Number(p.get('sec')) : null;
  state.cat = p.get('cat') && /^\d+$/.test(p.get('cat')) ? Number(p.get('cat')) : null;
  state.list = p.get('list') in LISTS ? p.get('list') : null;
  state.pkg = p.get('pkg') || '';
  state.mount = ['SMD', 'THT'].includes(p.get('mount')) ? p.get('mount') : 'all';
  state.sortSet = SORTS.includes(p.get('sort'));
  state.sort = state.sortSet ? p.get('sort') : 'new';
  state.shown = PAGE;
}

/** The package <select> changes a filter; hub.js passes change events here. */
export function onPackage(value) {
  state.pkg = value || '';
  state.shown = PAGE;
}
