/* Projects: their parts lists against the inventory, and the shopping list (stage 6). */

import {boxChip, confirmTap, esc, fold, getJson, guarded, hooks, icon, qtyChip, send, state, thumb, toast, loading} from './core.js';
import {money, number, t} from './i18n.js';
import {hlbbSection} from './assembly.js';
import {boardActions, boardView, layoutSwitch, projectLayout} from './projboard.js';
import {coverButton, filesSection, linksSection, photosSection, revisionsSection, forms as workForms, makeActions as workActions, sheets as workSheets, uploads as workUploads} from './projwork.js';

const STATES = ['idea', 'building', 'works', 'shelved'];

export const pj = {
  list: null,
  error: '',
  current: null, // evaluated project
  shop: null,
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
    pj.shop = (await getJson('/api/hub/projects/shopping')).items;
    pj.error = '';
  } catch (error) {
    pj.error = error.message;
    pj.shop = [];
  }
  hooks.render();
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
  return `<a class="pchip" href="#/part/${id}" data-act="part-peek" data-v="${id}">${esc(p.name)} <span class="chip no">#${id}</span>
    ${(p.lbl || [])[0] ? `<span class="chip pt">${esc(p.lbl[0])}</span>` : ''}${p.q.k !== 'none' ? boxChip(box || '') : ''}${qtyChip(p.q, p.low)}</a>`;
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
      ${line.notes ? `<span class="sm mut">${esc(line.notes)}</span>` : ''}</div>
    <div class="row wrap end">
      ${info.state !== 'have' ? `<button class="btn${decided === 'to_buy' ? ' on' : ''}" data-act="pl-status" data-v="${line.id}:${decided === 'to_buy' ? '' : 'to_buy'}">${esc(t('proj.mark_buy'))}</button>` : ''}
      <button class="btn quiet icon" data-act="pl-menu" data-v="${line.id}" aria-label="${esc(t('proj.line_more'))}" data-tip="${esc(t('proj.line_more'))}">${icon('more')}</button>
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
        <a class="btn" href="#/shopping">${icon('cart')}${esc(t('proj.shopping'))}</a>
        <label class="btn">${icon('file')}${esc(t('proj.import'))}<input type="file" accept=".md,text/markdown,text/plain" data-upload="bom-import" hidden></label>
        <span class="actbar"><button class="btn pri" data-act="proj-new">${icon('plus')}${esc(t('proj.new'))}</button></span></div></div>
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
  return `<nav class="crumb"><a href="#/projects">${esc(t('nav.projects'))}</a> › <span>${esc(p.ref)} ${esc(p.name)}</span></nav>
    <div class="row wrap" style="justify-content:space-between;gap:16px;align-items:flex-start">
      <div class="row" style="gap:16px;align-items:flex-start">${coverButton(p)}
        <div class="col" style="gap:6px"><span class="lbl">${esc(p.ref)}</span><h1 class="h1">${esc(p.name)}</h1>${p.goal ? `<p class="mut">${esc(p.goal)}</p>` : ''}</div></div>
      <div class="seg">${seg}</div></div>
    <div class="row wrap" style="gap:12px">
      <div class="card row" style="gap:14px;padding:14px 18px"><b class="big">${number(s.have)} / ${number(s.lines)}</b>
        <span class="sm mut">${esc(t('proj.on_hand'))}</span><div style="width:120px">${meter(s)}</div></div>
      ${p.ready ? `<span class="chip q-x lg">${esc(t('proj.ready'))}</span>` : ''}
      <a class="btn pri" href="#/project/${p.id}/pick">${icon('check')}${esc(t('pick.open'))}</a>
      <button class="btn quiet icon" data-act="proj-more" aria-label="${esc(t('proj.more'))}" data-tip="${esc(t('proj.more'))}">${icon('more')}</button>
      <span class="grow"></span>${layoutSwitch()}
    </div>
    <div class="rec">
      <section class="col" style="gap:8px"><span class="lbl">${esc(t('proj.list'))}</span>
        ${p.items.length ? p.items.map(lineRow).join('') : `<div class="empty">${esc(t('proj.empty_list'))}</div>`}
        <form class="card row wrap" data-form="pl-add" style="gap:8px;padding:12px">
          <input class="inp grow" name="wanted" placeholder="${esc(t('proj.add_ph'))}" aria-label="${esc(t('proj.add_label'))}" autocomplete="off" spellcheck="false" required style="flex:1 1 240px">
          <input class="inp num" name="qty" type="number" min="1" step="1" value="1" aria-label="${esc(t('card.quantity'))}">
          <button class="btn" type="submit">${icon('plus')}${esc(t('proj.add_line'))}</button>
          <label class="btn ghost">${icon('file')}${esc(t('proj.import_here'))}<input type="file" accept=".md,text/markdown,text/plain" data-upload="bom-import" data-v="${p.id}" hidden></label>
        </form></section>
      <aside class="col" style="gap:12px">
        ${hlbbSection(p)}
        <section class="card col" style="gap:8px"><span class="lbl">${esc(t('proj.to_get'))}</span>
          ${buy.length ? buy.map((l) => `<div class="row"><span class="grow">${esc(l.wanted)}</span><span class="mut">× ${number(l.qty)}</span></div>`).join('') : `<p class="sm mut">${esc(t('proj.nothing_to_get'))}</p>`}
          <a class="btn ghost" href="#/shopping">${icon('cart')}${esc(t('proj.shopping'))}</a></section>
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
  let total = 0;
  let priced = 0;
  const rows = pj.shop.map((s) => {
    const price = pj.prices[s.wanted];
    if (price?.price != null) { total += price.price * s.qty; priced += 1; }
    return `<div class="pline"><div class="pstate">${s.decided ? icon('cart') : STATE_MARK[s.state]}<b>${esc(t(s.decided ? 'proj.to_buy' : `proj.state.${s.state}`))}</b></div>
      <div class="col grow" style="gap:4px"><span><b>${esc(s.wanted)}</b> <span class="mut">× ${number(s.qty)}</span></span>
        <a class="sm" href="#/project/${s.project_id}">${esc(s.project)}</a></div>
      <span class="d">${price?.price != null ? esc(`${money(price.price, price.currency)} · ${price.source || ''}`) : price?.error ? `<span class="sm vt">${esc(price.error)}</span>` : price === null ? `<span class="sm mut">${esc(t('proj.no_price'))}</span>` : ''}</span></div>`;
  }).join('');
  return `<nav class="crumb"><a href="#/projects">${esc(t('nav.projects'))}</a> › <span>${esc(t('proj.shopping'))}</span></nav>
    <div class="row wrap" style="justify-content:space-between;gap:16px">
      <div class="col" style="gap:6px"><span class="lbl">${esc(t('proj.shopping'))}</span><h1 class="h1">${esc(t('proj.shop_title', {n: pj.shop.length}))}</h1></div>
      <div class="row wrap"><button class="btn" data-act="shop-prices">${icon('search')}${esc(t('proj.check_prices'))}</button>
        <button class="btn pri" data-act="shop-copy">${icon('link')}${esc(t('proj.copy_list'))}</button></div></div>
    <p class="mut">${esc(t('proj.shop_hint'))}</p>
    <div class="col" style="gap:8px">${rows || `<div class="empty">${esc(t('proj.shop_empty'))}</div>`}</div>
    ${priced ? `<div class="card row" style="justify-content:space-between"><b>${esc(t('proj.total', {n: priced}))}</b><b class="h2">${esc(money(total, 'PLN'))}</b></div>` : ''}`;
}

/* --- sheets -------------------------------------------------------------- */

function partPickRows(line) {
  const first = [...line.availability.parts, ...line.availability.candidates];
  const rest = state.snap.parts.filter((p) => !first.includes(p.id));
  const row = (p) => `<button class="pick" data-act="pl-link-to" data-v="${p.id}" data-hay="${esc(fold(`${p.name} ${p.s} #${p.id}`))}">
      ${thumb(p.thumb, 'sm')}<span class="grow">${esc(p.name)} <span class="chip no">#${p.id}</span></span>${qtyChip(p.q, p.low)}</button>`;
  return [...first.map((id) => state.byId.get(id)).filter(Boolean), ...rest.slice(0, 400)].map(row).join('');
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
        <div class="row wrap end">
          ${sheet.id ? `<button type="button" class="btn danger" data-act="proj-delete">${icon('trash')}${esc(t('proj.delete'))}</button><span class="grow"></span>` : ''}
          <button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
  },
  'pl-link': (sheet) => {
    const line = pj.current.items.find((l) => l.id === sheet.id);
    return `<h2 class="h2">${esc(t('proj.link_title', {name: line.wanted}))}</h2>
      <p class="sm mut">${esc(t('proj.link_hint'))}</p>
      <label class="search">${icon('search')}<input data-filter="pick" placeholder="${esc(t('top.search'))}" autocomplete="off"></label>
      ${line.part_id ? `<button class="btn quiet" data-act="pl-link-to" data-v="">${esc(t('proj.unlink'))}</button>` : ''}
      <div class="col picks">${partPickRows(line)}</div>`;
  },
  // The project's less frequent actions, behind "⋯" next to "Pick the parts".
  'proj-more': () => `<h2 class="h2">${esc(pj.current.name)}</h2>
      <div class="col picks">
        <button class="pick" data-act="proj-recheck">${icon('recycle')}<span class="grow">${esc(t('proj.recheck'))}</span></button>
        <button class="pick" data-act="pw-draft">${icon('spark')}<span class="col grow"><span>${esc(t('pw.draft'))}</span><span class="sm mut">${esc(t('pw.draft_hint'))}</span></span></button>
        <button class="pick" data-act="proj-edit">${icon('edit')}<span class="grow">${esc(t('proj.edit'))}</span></button>
        ${projectLayout() === 'board' ? `<button class="pick" data-act="pb-reset">${icon('sort')}<span class="grow">${esc(t('pb.reset'))}</span></button>` : ''}
      </div>`,
  'pl-menu': (sheet) => {
    const line = pj.current.items.find((l) => l.id === sheet.id);
    return `<h2 class="h2">${esc(line.wanted)}</h2>
      <div><button class="btn" data-act="pl-link" data-v="${line.id}">${icon('link')}${esc(t('proj.link'))}</button>
        <p class="sm mut" style="margin-top:6px">${esc(t('proj.link_tip'))}</p></div>
      <form class="col form" data-form="pl-edit">
        <div class="two"><label class="fld"><span>${esc(t('proj.line_name'))}</span><input class="inp" name="wanted" value="${esc(line.wanted)}" required></label>
          <label class="fld"><span>${esc(t('card.quantity'))}</span><input class="inp" name="qty" type="number" min="1" step="1" value="${esc(line.qty)}"></label></div>
        <label class="fld"><span>${esc(t('proj.decision'))}</span><select class="inp" name="status">
          ${['', 'to_buy', 'substitute', 'skip'].map((d) => `<option value="${d}"${line.status === d ? ' selected' : ''}>${esc(t(`proj.dec.${d || 'none'}`))}</option>`).join('')}</select></label>
        <label class="fld"><span>${esc(t('card.notes'))}</span><input class="inp" name="notes" value="${esc(line.notes || '')}" placeholder="${esc(t('proj.notes_ph'))}"></label>
        <div class="row wrap end">
          <button type="button" class="btn danger" data-act="pl-remove" data-v="${line.id}">${esc(t('proj.remove_line'))}</button>
          <span class="grow"></span>
          <button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
  },
  'proj-import': (sheet) => `<h2 class="h2">${esc(t('proj.import'))}</h2>
      <p class="sm mut">${esc(t('proj.import_hint', {file: pj.pendingFile?.name || ''}))}</p>
      <form class="col form" data-form="proj-import">
        <label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="name" value="${esc(sheet.name)}" required></label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('proj.import'))}</button></div></form>`,
  'proj-delete': () => `<h2 class="h2">${esc(t('proj.delete_title'))}</h2>
      <p>${esc(t('proj.delete_body'))}</p><p class="d"><b>${esc(pj.current.name)}</b></p>
      <form class="col form" data-form="proj-delete">
        <label class="fld"><span>${esc(t('field.name'))}</span><input class="inp" name="confirm"></label>
        <div class="row wrap end"><button type="button" class="btn ghost" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn danger" type="submit">${esc(t('proj.delete'))}</button></div></form>`,
};

/* --- actions ------------------------------------------------------------- */

export async function changed(project) {
  if (project) { pj.current = project; pj.list = null; pj.shop = null; }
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
    'pb-reset': () => { boardActions['pb-reset'](); if (state.sheet?.kind === 'proj-more') state.sheet = null; },
    'proj-new': () => { state.sheet = {kind: 'proj-form'}; },
    'proj-edit': () => { state.sheet = {kind: 'proj-form', id: pj.current.id}; },
    'proj-delete': () => { state.sheet = {kind: 'proj-delete'}; },
    'proj-state': async (v) => {
      await changed(await guarded(() => send('PATCH', `/api/hub/projects/${pj.current.id}`, {state: v})));
    },
    'proj-recheck': async () => { if (state.sheet?.kind === 'proj-more') state.sheet = null; await loadProject(pj.current.id); toast(t('proj.rechecked')); },
    'pl-link': (v) => { state.sheet = {kind: 'pl-link', id: Number(v)}; },
    'pl-link-to': async (v) => {
      const id = state.sheet.id;
      const out = await guarded(() => send('PATCH', `/api/hub/projects/items/${id}`, {part_id: v === '' ? null : Number(v)}), t('card.saved'));
      if (await changed(out)) state.sheet = null;
    },
    'pl-status': async (v) => {
      const [id, status] = v.split(':');
      await changed(await guarded(() => send('PATCH', `/api/hub/projects/items/${id}`, {status})));
    },
    'proj-more': () => { state.sheet = {kind: 'proj-more'}; },
    'pl-menu': (v) => { state.sheet = {kind: 'pl-menu', id: Number(v)}; },
    'pl-remove': async (v, el) => {
      // List lines are not in the history: a second tap confirms.
      if (!confirmTap(el)) return false;
      const out = await guarded(() => send('DELETE', `/api/hub/projects/items/${v}`), t('pl.line_removed'));
      if (await changed(out)) state.sheet = null;
    },
    'shop-prices': async () => {
      const wanted = pj.shop.map((s) => s.wanted).filter((w) => !(w in pj.prices)).slice(0, 10);
      if (!wanted.length) return;
      const out = await guarded(() => send('POST', '/api/hub/projects/shopping/prices', {wanted}));
      if (out) Object.assign(pj.prices, out.prices);
    },
    'shop-copy': async () => {
      const text = pj.shop.map((s) => `${s.wanted}\t${s.qty}\t${s.project}`).join('\n');
      try { await navigator.clipboard.writeText(text); toast(t('proj.copied')); } catch { toast(text); }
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
    location.hash = `#/project/${out.id}`;
  },
};
