/* Projects: their parts lists against the inventory, and the shopping list (stage 6). */

import {backLink, boxChip, confirmTap, copyText, esc, fold, getJson, guarded, hooks, icon, partChipLink, qtyChip, send, state, thumb, toast, loading} from './core.js';
import {money, number, t} from './i18n.js';
import {openChooser} from './choose.js';
import {hlbbSection} from './assembly.js';
import {lineNote, projectBlock} from './pbox.js';
import {boardActions, boardView, layoutSwitch, projectLayout, projEditButton, projMoreButton} from './projboard.js';
import {coverButton, filesSection, linksSection, photosSection, revisionsSection, forms as workForms, makeActions as workActions, sheets as workSheets, uploads as workUploads} from './projwork.js';

const STATES = ['idea', 'building', 'works', 'shelved'];

export const pj = {
  list: null,
  error: '',
  current: null, // evaluated project
  shop: null, // the merged shopping list {projects, lines, exports}
  sel: null, // ids of projects ticked on it
  prices: {},
};

let listing = null; // the request in flight: the route and the view both ask

export function loadProjects() {
  listing ||= (async () => {
    try {
      pj.list = (await getJson('/api/hub/projects')).projects;
      pj.error = '';
    } catch (error) {
      pj.error = error.message;
      pj.list = pj.list || [];
    } finally {
      listing = null;
    }
    hooks.render();
  })();
  return listing;
}

export async function loadProject(id) {
  try {
    pj.current = await getJson(`/api/hub/projects/${id}`);
    pj.error = '';
  } catch (error) {
    pj.error = error.status === 404 ? t('proj.missing') : error.message;
    pj.current = null;
  }
  hooks.render();
}

export async function loadShopping() {
  try {
    const q = pj.sel ? `?projects=${[...pj.sel].join(',')}` : '';
    pj.shop = await getJson(`/api/hub/shopping-list${q}`);
    if (!pj.sel) pj.sel = new Set(pj.shop.projects.filter((x) => x.selected).map((x) => x.id));
    pj.error = '';
  } catch (error) {
    pj.error = error.message;
    pj.shop = {projects: [], lines: [], exports: {tme: '', lcsc: '', csv: '', text: ''}};
  }
  hooks.render();
}

/** A project's checkbox on the shopping list: the merge is redone on the server (stock is shared). */
export async function shopToggle(id, on) {
  pj.sel ||= new Set();
  if (on) pj.sel.add(id); else pj.sel.delete(id);
  await loadShopping();
}

/* --- pieces -------------------------------------------------------------- */

function meter(s) {
  const pct = s.lines ? Math.round((s.have / s.lines) * 100) : 0;
  return `<div class="meter"><b style="width:${pct}%"></b></div>`;
}

const STATE_MARK = {
  have: '<span class="dia t"></span>',
  partly: '<span class="dia"></span>',
  maybe: '<span class="dia o"></span>',
  missing: '<span class="dia o grey"></span>',
};

function partChip(id) {
  const p = state.byId.get(id);
  if (!p) return `<span class="chip no">#${id}</span>`;
  const box = p.locs.map((l) => state.boxById.get(l.box)?.code).filter(Boolean)[0];
  return partChipLink(p, `${(p.lbl || [])[0] ? `<span class="chip pt">${esc(p.lbl[0])}</span>` : ''}${p.q.k !== 'none' ? boxChip(box || '') : ''}${qtyChip(p.q, p.low)}`);
}

/** The "add a line" form (wanted text, quantity, BOM import) of the classic page
 * and of the board; they differ only in the form's class, style and the text field's basis. */
export function lineAddForm(p, {cls = 'card row wrap', style = 'gap:8px;padding:12px', basis = 240} = {}) {
  return `<form class="${cls}" data-form="pl-add" style="${style}">
          <input class="inp grow" name="wanted" placeholder="${esc(t('proj.add_ph'))}" aria-label="${esc(t('proj.add_label'))}" autocomplete="off" spellcheck="false" required style="flex:1 1 ${basis}px">
          <input class="inp num" name="qty" type="number" min="1" step="1" value="1" aria-label="${esc(t('card.quantity'))}">
          <button class="btn" type="submit">${icon('plus')}${esc(t('proj.add_line'))}</button>
          <label class="btn ghost">${icon('file')}${esc(t('proj.import_here'))}<input type="file" accept=".md,text/markdown,text/plain" data-upload="bom-import" data-v="${p.id}" hidden></label>
        </form>`;
}

export function lineRow(line) {
  const info = line.availability;
  const decided = line.status;
  const label = decided === 'to_buy' && info.state !== 'have' ? t('proj.to_buy')
    : decided === 'substitute' ? t('proj.substitute')
      : decided === 'skip' ? t('proj.skip') : t(`proj.state.${info.state}`);
  const mark = decided === 'to_buy' && info.state !== 'have' ? icon('cart') : decided === 'skip' ? '<span class="dia o grey"></span>' : STATE_MARK[info.state];
  const parts = info.parts.slice(0, 2).map(partChip).join('');
  const maybe = !info.parts.length && info.candidates.length
    ? `<span class="sm mut">${esc(t('proj.similar'))}</span> ${info.candidates.slice(0, 2).map(partChip).join('')}` : '';
  return `<div class="pline${decided === 'skip' ? ' skipped' : ''}">
    <div class="pstate">${mark}<b>${esc(label)}</b></div>
    <div class="col grow" style="gap:6px"><span><b>${esc(line.wanted)}</b> <span class="mut">× ${number(line.qty)}</span>
      ${info.linked ? `<span class="src me">${esc(t('proj.linked'))}</span>` : ''}</span>
      <div class="row wrap">${parts}${maybe}${info.gone ? `<span class="sm vt">${esc(t('proj.gone'))}</span>` : ''}</div>
      ${lineNote(line)}
      ${line.notes ? `<span class="sm mut">${esc(line.notes)}</span>` : ''}</div>
    <div class="row wrap end">
      ${info.state !== 'have' ? `<button class="btn" aria-pressed="${decided === 'to_buy'}" data-act="pl-status" data-v="${line.id}:${decided === 'to_buy' ? '' : 'to_buy'}">${esc(t('proj.mark_buy'))}</button>` : ''}
      <button class="btn quiet icon" data-act="pl-menu" data-v="${line.id}" aria-label="${esc(t('proj.line_more'))}" data-tip="${esc(t('proj.line_more'))}">${icon('edit')}</button>
    </div></div>`;
}

/* --- screens ------------------------------------------------------------- */

export function projectsView() {
  if (!pj.list) {
    loadProjects();
    return `${loading()}`;
  }
  const cards = pj.list.map((p) => `<a class="card col proj" href="#/project/${p.id}" style="gap:10px">
      <div class="pcover">${p.cover_url ? `<img src="${esc(p.cover_url)}" alt="" loading="lazy">` : icon('image')}</div>
      <div class="row wrap" style="justify-content:space-between"><h3 class="h3"><span class="chip no">${esc(p.ref)}</span> ${esc(p.name)}</h3>
        <span class="chip ${p.ready ? 'q-x' : 'q-h'}">${esc(p.ready ? t('proj.ready') : t(`proj.st.${p.state}`))}</span></div>
      ${p.goal ? `<p class="sm mut">${esc(p.goal)}</p>` : ''}
      <div class="row" style="gap:10px"><b class="d">${number(p.summary.have)} / ${number(p.summary.lines)}</b><span class="sm mut">${esc(t('proj.on_hand'))}</span></div>
      ${meter(p.summary)}
      <span class="sm mut">${esc([p.summary.missing ? t('proj.n_missing', {n: p.summary.missing}) : '', p.summary.maybe ? t('proj.n_maybe', {n: p.summary.maybe}) : '', p.summary.to_buy ? t('proj.n_buy', {n: p.summary.to_buy}) : ''].filter(Boolean).join(' · '))}</span></a>`).join('');
  return `<div class="row wrap" style="justify-content:space-between;gap:16px">
      <div class="col" style="gap:6px"><span class="lbl">${esc(t('nav.projects'))}</span><h1 class="h1">${esc(t('proj.title', {n: pj.list.length}))}</h1></div>
      <div class="row wrap">
        <span class="actbar"><button class="btn pri" data-act="proj-new">${icon('plus')}${esc(t('proj.add'))}</button></span>
        <a class="btn" href="#/shopping">${icon('cart')}${esc(t('proj.shopping'))}</a>
        <label class="btn">${icon('file')}${esc(t('proj.import'))}<input type="file" accept=".md,text/markdown,text/plain" data-upload="bom-import" hidden></label></div></div>
    <p class="mut">${esc(t('proj.hint'))}</p>
    ${pj.error ? `<div class="empty">${esc(pj.error)}</div>` : ''}
    <div class="projgrid">${cards || `<div class="empty">${esc(t('proj.none'))}</div>`}</div>`;
}

export function projectView(id) {
  const p = pj.current;
  if (!p || p.id !== id) {
    if (pj.error) return `<div class="empty">${esc(pj.error)}</div>`;
    loadProject(id);
    return `${loading()}`;
  }
  if (projectLayout() === 'board') return boardView(p);
  const s = p.summary;
  const seg = STATES.map((st) => `<button data-act="proj-state" data-v="${st}" class="${p.state === st ? 'on' : ''}">${esc(t(`proj.st.${st}`))}</button>`).join('');
  const buy = p.items.filter((l) => l.status !== 'skip' && l.status !== 'substitute' && l.availability.state !== 'have');
  return `<nav class="crumb">${backLink('#/projects')}<a href="#/projects">${esc(t('nav.projects'))}</a> › <span>${esc(p.ref)} ${esc(p.name)}</span></nav>
    <div class="row wrap" style="justify-content:space-between;gap:16px;align-items:flex-start">
      <div class="row" style="gap:16px;align-items:flex-start">${coverButton(p)}
        <div class="col" style="gap:6px"><span class="lbl">${esc(p.ref)}</span>
          <div class="row wrap" style="gap:12px"><h1 class="h1">${esc(p.name)}</h1>${projEditButton()}</div>${p.goal ? `<p class="mut">${esc(p.goal)}</p>` : ''}</div></div>
      <div class="seg">${seg}</div></div>
    <div class="row wrap" style="gap:12px">
      <div class="card row" style="gap:14px;padding:14px 18px"><b class="big">${number(s.have)} / ${number(s.lines)}</b>
        <span class="sm mut">${esc(t('proj.on_hand'))}</span><div style="width:120px">${meter(s)}</div></div>
      ${p.ready ? `<span class="chip q-x lg">${esc(t('proj.ready'))}</span>` : ''}
      <a class="btn pri" href="#/project/${p.id}/pick">${icon('check')}${esc(t('pick.open'))}</a>
      ${projMoreButton()}
      <span class="grow"></span>${layoutSwitch()}
    </div>
    <div class="rec">
      <section class="col" style="gap:8px">${projectBlock(p)}<span class="lbl">${esc(t('proj.list'))}</span>
        ${p.items.length ? p.items.map(lineRow).join('') : `<div class="empty">${esc(t('proj.empty_list'))}</div>`}
        ${lineAddForm(p)}</section>
      <aside class="col" style="gap:12px">
        ${hlbbSection(p)}
        <section class="card col" style="gap:8px"><span class="lbl">${esc(t('proj.to_get'))}</span>
          ${buy.length ? buy.map((l) => `<div class="row"><span class="grow">${esc(l.wanted)}</span><span class="mut">× ${number(l.qty)}</span></div>`).join('') : `<p class="sm mut">${esc(t('proj.nothing_to_get'))}</p>`}
          <a class="linkish" href="#/shopping">${esc(t('proj.shopping'))}${icon('next')}</a></section>
        ${p.notes ? `<section class="card col" style="gap:8px"><span class="lbl">${esc(t('card.notes'))}</span><p class="sm notes">${esc(p.notes)}</p></section>` : ''}
        ${filesSection(p)}
        ${revisionsSection(p)}
        ${photosSection(p)}
        ${linksSection(p)}
      </aside></div>`;
}

export function shoppingView() {
  if (!pj.shop) {
    loadShopping();
    return `${loading()}`;
  }
  const {projects, lines} = pj.shop;
  let total = 0;
  let priced = 0;
  const shopName = {tme: 'TME', lcsc: 'LCSC'};
  const rows = lines.map((s) => {
    const price = pj.prices[s.wanted];
    if (price?.price != null) { total += price.price * s.to_buy; priced += 1; }
    const who = s.projects.map((p) => `<a class="sm" href="#/project/${p.id}">${esc(p.name)}</a> <span class="mut sm">× ${number(p.qty)}</span>`).join(' · ');
    return `<div class="shl" data-shop-line>
      <div class="col grow" style="gap:4px"><b>${esc(s.wanted)}</b><span>${who}</span>
        ${price?.price != null ? `<span class="sm">${esc(`${money(price.price, price.currency)} · ${price.source || ''}`)}</span>` : price?.error ? `<span class="sm vt">${esc(price.error)}</span>` : price === null ? `<span class="sm mut">${esc(t('proj.no_price'))}</span>` : ''}</div>
      <span class="shc"><span class="lbl">${esc(t('shop.needed'))}</span>${number(s.needed)}</span>
      <span class="shc"><span class="lbl">${esc(t('shop.stock'))}</span>${number(s.stock)}</span>
      <span class="shc"><span class="lbl">${esc(t('shop.to_buy'))}</span><b>${number(s.to_buy)}</b></span>
      <span class="shc"><span class="lbl">TME</span>${s.tme ? `<span class="${s.shop === 'tme' ? 'b' : 'mut'}">${esc(s.tme)}</span>` : '–'}</span>
      <span class="shc"><span class="lbl">LCSC</span>${s.lcsc ? `<span class="${s.shop === 'lcsc' ? 'b' : 'mut'}">${esc(s.lcsc)}</span>` : '–'}</span>
      <span class="shc"><span class="lbl">${esc(t('shop.shop'))}</span>${s.shop ? esc(shopName[s.shop]) : `<span class="mut">${esc(t('shop.none'))}</span>`}</span></div>`;
  }).join('');
  const checks = projects.map((p) => `<label class="row sm shp"><input type="checkbox" data-shop-proj="${p.id}"${pj.sel?.has(p.id) ? ' checked' : ''}> ${esc(p.name)}${p.missing_lines ? '' : ` <span class="mut">(${esc(t('shop.nothing_missing'))})</span>`}</label>`).join('');
  return `<nav class="crumb">${backLink('#/projects')}<a href="#/projects">${esc(t('nav.projects'))}</a> › <span>${esc(t('proj.shopping'))}</span></nav>
    <div class="row wrap" style="justify-content:space-between;gap:16px">
      <div class="col" style="gap:6px"><span class="lbl">${esc(t('proj.shopping'))}</span><h1 class="h1">${esc(t('proj.shop_title', {n: lines.length}))}</h1></div>
      <div class="row wrap"><button class="btn pri" data-act="shop-copy">${icon('copy')}${esc(t('proj.copy_list'))}</button>
        <button class="btn" data-act="shop-copy-tme">${icon('copy')}${esc(t('shop.copy_tme'))}</button>
        <button class="btn" data-act="shop-copy-lcsc">${icon('copy')}${esc(t('shop.copy_lcsc'))}</button>
        <button class="btn" data-act="shop-csv">${icon('file')}${esc(t('shop.csv'))}</button>
        <button class="btn" data-act="shop-prices">${icon('search')}${esc(t('proj.check_prices'))}</button></div></div>
    <p class="mut">${esc(t('proj.shop_hint'))} ${esc(t('shop.hint'))}</p>
    <div class="row wrap shps" style="gap:6px 18px">${checks}</div>
    <div class="col shlist" style="gap:8px">${rows ? `<div class="shl shh" aria-hidden="true"><span></span><span>${esc(t('shop.needed'))}</span><span>${esc(t('shop.stock'))}</span><span>${esc(t('shop.to_buy'))}</span><span>TME</span><span>LCSC</span><span>${esc(t('shop.shop'))}</span></div>` : ''}${rows || `<div class="empty">${esc(t('proj.shop_empty'))}</div>`}</div>
    ${priced ? `<div class="card row" style="justify-content:space-between"><b>${esc(t('proj.total', {n: priced}))}</b><b class="h2">${esc(money(total, 'PLN'))}</b></div>` : ''}`;
}

/* --- sheets -------------------------------------------------------------- */

/** "Point at a part" for a list line: the shared part finder; an empty field
 * shows the available parts and the candidates, "Unlink part" sits above. */
function openLink(id) {
  const line = pj.current.items.find((l) => l.id === id);
  if (!line) return;
  // (opened from the line's menu, which this replaces — as the old window did)
  state.sheet = null;
  const save = async (partId) => {
    const out = await guarded(() => send('PATCH', `/api/hub/projects/items/${id}`, {part_id: partId}), t('card.saved'));
    return (await changed(out)) ? out : null;
  };
  openChooser('part', {
    title: t('proj.link_title', {name: line.wanted}), note: t('proj.link_hint'),
    initial: () => [...line.availability.parts, ...line.availability.candidates].map((pid) => state.byId.get(pid)).filter(Boolean),
    extra: line.part_id ? [{label: t('proj.unlink'), tip: t('proj.unlink_tip')}] : [],
    max: 30, // the available parts and candidates of a line: show them, not just the first eight
    onPick: ({part}) => save(part ? part.id : null),
  });
}

export const sheets = {
  ...workSheets,
  'proj-form': (sheet) => {
    const p = sheet.id ? pj.current : {name: '', goal: '', notes: ''};
    return `<h2 class="h2">${esc(t(sheet.id ? 'proj.edit' : 'proj.new'))}</h2>
      <form class="col form" data-form="proj-form">
        <label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="name" value="${esc(p.name)}" required></label>
        <label class="fld"><span>${esc(t('proj.goal'))}</span><input class="inp" name="goal" value="${esc(p.goal || '')}"></label>
        <label class="fld"><span>${esc(t('card.notes'))}</span><textarea class="inp" name="notes" rows="3">${esc(p.notes || '')}</textarea></label>
        <div class="row wrap end"><span class="grow"></span>
          <button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t(sheet.id ? 'card.save' : 'proj.add'))}</button></div></form>`;
  },
  'pl-menu': (sheet) => {
    const line = pj.current.items.find((l) => l.id === sheet.id);
    return `<h2 class="h2">${esc(line.wanted)}</h2>
      <div><button class="btn" type="button" data-act="pl-link" data-v="${line.id}">${icon('link')}${esc(t('proj.link'))}</button>
        <p class="sm mut" style="margin-top:6px">${esc(t('proj.link_tip'))}</p></div>
      <form class="col form" data-form="pl-edit">
        <div class="two"><label class="fld"><span>${esc(t('proj.line_name'))}</span><input class="inp" name="wanted" value="${esc(line.wanted)}" required></label>
          <label class="fld"><span>${esc(t('card.quantity'))}</span><input class="inp" name="qty" type="number" min="1" step="1" value="${esc(line.qty)}"></label></div>
        <label class="fld"><span>${esc(t('proj.decision'))}</span><select class="inp" name="status">
          ${['', 'to_buy', 'substitute', 'skip'].map((d) => `<option value="${d}"${line.status === d ? ' selected' : ''}>${esc(t(`proj.dec.${d || 'none'}`))}</option>`).join('')}</select></label>
        <label class="fld"><span>${esc(t('card.notes'))}</span><input class="inp" name="notes" value="${esc(line.notes || '')}" placeholder="${esc(t('proj.notes_ph'))}"></label>
        <div class="row wrap end">
          <button type="button" class="btn danger" data-act="pl-remove" data-v="${line.id}">${icon('trash')}${esc(t('proj.remove_line'))}</button>
          <span class="grow"></span>
          <button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
  },
  'proj-import': (sheet) => `<h2 class="h2">${esc(t('proj.import'))}</h2>
      <p class="sm mut">${esc(t('proj.import_hint', {file: pj.pendingFile?.name || ''}))}</p>
      <form class="col form" data-form="proj-import">
        <label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="name" value="${esc(sheet.name)}" required></label>
        <div class="row wrap end"><span class="grow"></span><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('proj.import_go'))}</button></div></form>`,
  'proj-delete': () => `<h2 class="h2">${esc(t('proj.delete_title'))}</h2>
      <p>${esc(t('proj.delete_body'))}</p><p class="d"><b>${esc(pj.current.name)}</b></p>
      <form class="col form" data-form="proj-delete">
        <label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="confirm" data-nodirty></label>
        <div class="row wrap end"><button class="btn danger" type="submit">${icon('trash')}${esc(t('proj.delete_go'))}</button><span class="grow"></span>
          <button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button></div></form>`,
};

/* --- actions ------------------------------------------------------------- */

export async function changed(project) {
  if (project) { pj.current = project; pj.list = null; pj.shop = null; pj.sel = null; }
  return project;
}
// The assembly module reports project changes without importing this file.
hooks.projectChanged = changed;

export const forms = {
  ...workForms,
  'proj-form': async (data, sheet) => {
    const body = {name: data.get('name'), goal: data.get('goal'), notes: data.get('notes')};
    if (sheet.id) {
      const out = await guarded(() => send('PATCH', `/api/hub/projects/${sheet.id}`, body), t('card.saved'));
      if (!out) return;
      await changed(out);
      state.sheet = null;
    } else {
      const out = await guarded(() => send('POST', '/api/hub/projects', body));
      if (!out) return;
      await changed(out);
      state.sheet = null;
      location.hash = `#/project/${out.id}`;
    }
  },
  'pl-add': async (data) => {
    const id = pj.current.id;
    const out = await guarded(() => send('POST', `/api/hub/projects/${id}/items`, {wanted: data.get('wanted'), qty: Number(data.get('qty')) || 1}));
    await changed(out);
  },
  'pl-edit': async (data, sheet) => {
    const body = {wanted: data.get('wanted'), qty: Number(data.get('qty')) || 1, status: data.get('status'), notes: data.get('notes')};
    const out = await guarded(() => send('PATCH', `/api/hub/projects/items/${sheet.id}`, body), t('card.saved'));
    if (await changed(out)) state.sheet = null;
  },
  'proj-import': async (data) => {
    const form = new FormData();
    form.append('file', pj.pendingFile, pj.pendingFile.name || 'BOM.md');
    form.append('name', data.get('name'));
    const out = await guarded(() => send('POST', '/api/hub/projects/import', form), t('proj.imported'));
    if (!out) return;
    pj.pendingFile = null;
    state.sheet = null;
    await changed(out);
    location.hash = `#/project/${out.id}`;
  },
  'proj-delete': async (data) => {
    const id = pj.current.id;
    const out = await guarded(() => send('POST', `/api/hub/projects/${id}/delete`, {confirm: data.get('confirm')}), t('proj.deleted'));
    if (!out) return;
    state.sheet = null;
    pj.current = null;
    pj.list = null;
    location.hash = '#/projects';
  },
};

export function makeActions() {
  return {
    ...workActions(),
    ...boardActions,
    'proj-new': () => { state.sheet = {kind: 'proj-form'}; },
    'proj-edit': () => { state.sheet = {kind: 'proj-form', id: pj.current.id}; },
    'proj-delete': () => { state.sheet = {kind: 'proj-delete'}; },
    'proj-state': async (v) => {
      await changed(await guarded(() => send('PATCH', `/api/hub/projects/${pj.current.id}`, {state: v})));
    },
    'proj-recheck': async () => { await loadProject(pj.current.id); toast(t('proj.rechecked')); },
    'pl-link': (v) => { openLink(Number(v)); },
    'pl-status': async (v) => {
      const [id, status] = v.split(':');
      await changed(await guarded(() => send('PATCH', `/api/hub/projects/items/${id}`, {status})));
    },
    'pl-menu': (v) => { state.sheet = {kind: 'pl-menu', id: Number(v)}; },
    'pl-remove': async (v, el) => {
      // List lines are not in the history: a second tap confirms.
      if (!confirmTap(el)) return false;
      const out = await guarded(() => send('DELETE', `/api/hub/projects/items/${v}`), t('pl.line_removed'));
      if (await changed(out)) state.sheet = null;
    },
    'shop-prices': async () => {
      const wanted = pj.shop.lines.map((s) => s.wanted).filter((w) => !(w in pj.prices)).slice(0, 10);
      if (!wanted.length) return;
      const out = await guarded(() => send('POST', '/api/hub/projects/shopping/prices', {wanted}));
      if (out) Object.assign(pj.prices, out.prices);
    },
    'shop-copy': async () => {
      // The old copy stays as it was: one row per project line, "wanted<TAB>qty<TAB>project".
      const text = pj.shop.lines.flatMap((s) => s.projects.map((p) => `${s.wanted}\t${p.qty}\t${p.name}`)).join('\n');
      await copyText(text, t('proj.copied'));
      return false;
    },
    'shop-copy-tme': async () => { await copyText(pj.shop.exports.tme, t('proj.copied')); return false; },
    'shop-copy-lcsc': async () => { await copyText(pj.shop.exports.lcsc, t('proj.copied')); return false; },
    'shop-csv': () => {
      // A file to save, nothing is sent anywhere.
      const blob = new Blob(['\ufeff', pj.shop.exports.csv], {type: 'text/csv'});
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'lista-zakupow.csv';
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      return false;
    },
  };
}

export const uploads = {
  ...workUploads,
  'bom-import': async (file, el) => {
    if (!el.dataset.v) {
      // A new project: BOM.md does not carry the project's name — ask for it.
      const stem = (file.name || '').replace(/\.[^.]*$/, '');
      pj.pendingFile = file;
      state.sheet = {kind: 'proj-import', name: /^bom$/i.test(stem) ? '' : stem};
      return;
    }
    const form = new FormData();
    form.append('file', file, file.name || 'BOM.md');
    if (el.dataset.v) form.append('project_id', el.dataset.v);
    const out = await guarded(() => send('POST', '/api/hub/projects/import', form), t('proj.imported'));
    if (!out) return;
    await changed(out);
    state.sheet = null; // saved: a sheet it came from goes before the page changes
    location.hash = `#/project/${out.id}`;
  },
};
