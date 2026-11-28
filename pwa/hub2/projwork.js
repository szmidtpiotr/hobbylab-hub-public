/* The project as a workplace (stage 11, ADR-032): links with a kind, files,
 * revisions and camera photos on the project card. projects.js draws the
 * card and merges the sheets, forms and actions exported here. */

import {confirmTap, esc, getJson, guarded, hooks, icon, send, state, toast, undoToast, loading} from './core.js';
import {dateTime, t} from './i18n.js';
import {changed, loadProject, pj} from './projects.js';
import {wakeToast} from './settings.js';
import {afterImport} from './assembly.js';
import {openChooser} from './choose.js';
import {menuTrigger} from './menu.js';
import {forms as ghForms, ghVersion, makeActions as ghActions} from './github-settings.js';

// The bench camera's thumbnail address (cam-core.js is not loaded just for this).
const thumbUrl = (id) => `/api/hub/modules/camera/call/photos/thumbs/${encodeURIComponent(id)}.jpg`;

const LINK_KINDS = ['repo', 'shop', 'forum', 'other'];
// The fixed file buttons (ADR-032 pt 6), in the order shown.
const FILE_KINDS = ['schematic', 'pcb', 'gerbers', 'bom', '3d', 'assembly'];

function guessKind(name) {
  const low = String(name || '').toLowerCase().split('/').pop();
  if (low.endsWith('.kicad_sch')) return 'schematic';
  if (low.endsWith('.kicad_pcb')) return 'pcb';
  if (low === 'assembly.json' || low.endsWith('.assembly.json')) return 'assembly';
  if (/\.(stl|3mf|step|stp)$/.test(low)) return '3d';
  if (/\.(zip|gbr|gtl|gbl|gto|gbo|gts|gbs|gm1|drl)$/.test(low)) return 'gerbers';
  if (/\.(csv|xlsx|xls)$/.test(low)) return 'bom';
  return 'other';
}

function shortDate(iso) {
  return iso ? dateTime(iso, {dateStyle: 'medium'}) : '';
}

/* --- links ---------------------------------------------------------------- */

function host(url) {
  try { return new URL(url).host.replace(/^www\./, ''); } catch { return url; }
}

export function linksSection(p) {
  const rows = (p.links || []).map((l) => `<div class="row" style="gap:8px">
      <span class="chip no">${esc(t(`pw.link.${l.kind}`))}</span>
      <a class="grow" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${esc(l.label || host(l.url))}</a>
      <button class="btn quiet icon" data-act="pw-link-edit" data-v="${l.id}" aria-label="${esc(t('pw.link_edit'))}" data-tip="${esc(t('pw.link_edit'))}">${icon('edit')}</button></div>`).join('');
  return `<section class="card col" style="gap:8px"><div class="row"><span class="lbl grow">${esc(t('pw.links'))}</span>
      <button class="btn quiet" data-act="pw-link-new">${icon('plus')}${esc(t('pw.link_add'))}</button></div>
    ${rows || `<p class="sm mut">${esc(t('pw.links_none'))}</p>`}</section>`;
}

/* --- files ------------------------------------------------------------------ */

/** The "Assembly" file button when the project already has an assembly page
 * kept on the hub (a PCB's map from `hlbb mapa`, else hlbb's montaz.html):
 * it opens that page instead of asking for an upload. */
function assemblyPageButton(p) {
  const page = p.hlbb?.map || p.hlbb?.montaz;
  if (!page) return '';
  return `<a class="btn fbtn" href="/api/hub/projects/files/${page.id}?inline=true" target="_blank" rel="noopener" title="${esc(page.name)}">${icon('file')}${esc(t('pw.kind.assembly'))}</a>`;
}

function serverFileButton(kind, file) {
  if (!file) {
    return `<button class="btn fbtn" data-act="pw-upload" data-v="${kind}" title="${esc(t('pw.file_none'))}">${icon('plus')}${esc(t(`pw.kind.${kind}`))}</button>`;
  }
  return `<a class="btn fbtn" href="/api/hub/projects/files/${file.id}" title="${esc(`${file.name} · ${shortDate(file.added_at)}`)}">${icon('file')}${esc(t(`pw.kind.${kind}`))}</a>`;
}

/* Files in the project's GitHub repository (ADR-032 pt 6, 7). */
const repo = {pid: null, data: null, error: '', loading: false, pending: null, key: 0};

function hasRepo(p) {
  return (p.links || []).some((l) => l.kind === 'repo' && /github\.com\/[^/]+\/[^/]+/i.test(l.url));
}

export async function loadRepo(pid) {
  repo.pid = pid;
  repo.key = ghVersion.n;
  repo.loading = true;
  try {
    repo.data = await getJson(`/api/hub/projects/${pid}/repo`);
    repo.error = '';
  } catch (error) {
    repo.data = null;
    repo.error = error.message;
  }
  repo.loading = false;
  hooks.render();
}

function repoFileButtons(kind, files, data) {
  const label = esc(t(`pw.kind.${kind}`));
  if (!files.length) {
    return data.can_write
      ? `<button class="btn fbtn" data-act="pw-rupload" data-v="${kind}||" title="${esc(t('pw.file_none'))}">${icon('plus')}${label}</button>` : '';
  }
  const f = files[files.length - 1];
  const more = files.length > 1 ? ` <span class="chip no">${files.length}</span>` : '';
  return `<span class="row" style="gap:2px"><a class="btn fbtn" href="${esc(f.html_url)}" target="_blank" rel="noopener noreferrer" title="${esc(f.path)}">${icon('file')}${label}${more}</a>
    <a class="btn quiet icon" href="/api/hub/projects/${repo.pid}/repo/file?path=${encodeURIComponent(f.path)}" aria-label="${esc(t('pw.download'))}" data-tip="${esc(t('pw.download'))}">${icon('file')}</a>
    ${data.can_write ? `<button class="btn quiet icon" data-act="pw-rupload" data-v="${kind}|${esc(f.path)}|${esc(f.sha)}" aria-label="${esc(t('pw.newer'))}" data-tip="${esc(t('pw.newer'))}">${icon('plus')}</button>` : ''}</span>`;
}

function repoSection(p) {
  if (repo.pid !== p.id || repo.key !== ghVersion.n) {
    if (!repo.loading) loadRepo(p.id);
    return `<section class="card col" style="gap:8px"><span class="lbl">${esc(t('pw.files'))}</span>${loading(1)}</section>`;
  }
  const d = repo.data;
  if (!d) {
    return `<section class="card col" style="gap:8px"><span class="lbl">${esc(t('pw.files'))}</span>
      <p class="sm vt">${esc(repo.error || t('state.loading'))}</p>
      <button class="btn" data-act="pw-repo-reload">${esc(t('pw.retry'))}</button></section>`;
  }
  const buttons = FILE_KINDS.map((k) => (k === 'assembly' && !(d.files[k] || []).length && assemblyPageButton(p))
    || repoFileButtons(k, d.files[k] || [], d)).join('');
  return `<section class="card col" style="gap:10px"><div class="row wrap"><span class="lbl grow">${esc(t('pw.files'))}</span>
      <a class="sm" href="${esc(d.html_url)}" target="_blank" rel="noopener noreferrer">${esc(d.repo)} · ${esc(d.branch)}</a>
      ${d.can_write ? `<button class="btn quiet" data-act="pw-rupload" data-v="||">${icon('plus')}${esc(t('pw.upload'))}</button>` : ''}</div>
    <div class="row wrap">${buttons}</div>
    ${!d.map_found ? `<div class="col" style="gap:6px"><p class="sm">${esc(d.map_error || t('pw.map_missing'))}</p>
      <button class="btn" data-act="pw-map">${esc(t('pw.map_confirm'))}</button></div>`
    : `<button class="btn quiet" data-act="pw-map">${esc(t('pw.map_edit'))}</button>`}
    ${d.server_files ? `<button class="btn" data-act="pw-move">${esc(t('pw.move', {n: d.server_files}))}</button>` : ''}
    ${d.can_write ? '' : `<p class="sm mut">${esc(t('pw.no_key'))} <a href="#/settings">${esc(t('nav.settings'))}</a></p>`}</section>`;
}

export function filesSection(p) {
  if (hasRepo(p)) return repoSection(p);
  const files = p.files || [];
  const latest = {};
  for (const f of files) latest[f.kind] = f;
  const buttons = FILE_KINDS.map((k) => (k === 'assembly' && !latest[k] && assemblyPageButton(p)) || serverFileButton(k, latest[k])).join('');
  const rows = [...files].reverse().map((f) => `<div class="row sm" style="gap:8px">
      <span class="chip no">${esc(t(`pw.kind.${f.kind}`))}</span>
      <a class="grow" href="/api/hub/projects/files/${f.id}">${esc(f.name)}</a>
      <span class="mut">${esc(shortDate(f.added_at))}</span>
      <button class="btn quiet icon" data-act="pw-file-remove" data-v="${f.id}" aria-label="${esc(t('pw.remove'))}" data-tip="${esc(t('pw.remove'))}">${icon('trash')}</button></div>`).join('');
  return `<section class="card col" style="gap:10px"><div class="row"><span class="lbl grow">${esc(t('pw.files'))}</span>
      <button class="btn quiet" data-act="pw-upload" data-v="">${icon('plus')}${esc(t('pw.upload'))}</button></div>
    <div class="row wrap">${buttons}</div>
    ${files.length ? `<details><summary class="sm mut">${esc(t('pw.all_files', {n: files.length}))}</summary><div class="col" style="gap:6px;margin-top:8px">${rows}</div></details>`
    : `<p class="sm mut">${esc(t('pw.files_hint'))}</p>`}</section>`;
}

/* --- revisions (ADR-032 pt 9) ------------------------------------------------ */

function revisionFilesLink(rev) {
  if (rev.git_tag && repo.data && repo.pid === pj.current?.id) {
    return `<a class="sm" href="${esc(repo.data.html_url)}/tree/${esc(rev.git_tag)}" target="_blank" rel="noopener noreferrer">${esc(t('pw.rev_files', {tag: rev.git_tag}))}</a>`;
  }
  if (rev.git_tag) return `<span class="chip no">${esc(rev.git_tag)}</span>`;
  return '';
}

export function revisionsSection(p) {
  const revs = p.revisions || [];
  const files = p.files || [];
  const rows = [...revs].reverse().map((r) => {
    const own = files.filter((f) => f.revision_id === r.id)
      .map((f) => `<a class="sm" href="/api/hub/projects/files/${f.id}">${esc(f.name)}</a>`).join(' · ');
    return `<div class="col" style="gap:4px"><div class="row wrap" style="gap:8px">
        <h3 class="h3">${esc(r.letter)}</h3><span>${esc(t(`pw.rev.${r.reason}`))}</span>
        <span class="mut sm">${esc(shortDate(r.created_at))}</span>${revisionFilesLink(r)}
        <button class="btn quiet icon" data-act="pw-rev-note" data-v="${r.id}" aria-label="${esc(t('pw.rev_note_aria'))}" data-tip="${esc(t('pw.rev_note_aria'))}">${icon('edit')}</button></div>
      ${r.notes ? `<span class="sm mut">${esc(r.notes)}</span>` : ''}${own ? `<span class="sm">${own}</span>` : ''}</div>`;
  }).join('');
  return `<section class="card col" style="gap:10px"><span class="lbl">${esc(t('pw.revisions'))}</span>
    ${rows || `<p class="sm mut">${esc(t('pw.rev_none'))}</p>`}
    <div class="row wrap">
      <button class="btn" data-act="pw-rev" data-v="ordered">${icon('cart')}${esc(t('pw.mark_ordered'))}</button>
      <button class="btn" data-act="pw-rev" data-v="new_build">${icon('plus')}${esc(t('pw.new_build_btn'))}</button></div>
    <details><summary class="sm">${esc(t('pw.rev_what'))}</summary>
      <div class="col sm" style="gap:6px;margin-top:6px"><p>${esc(t('pw.rev_help1'))}</p><p>${esc(t('pw.rev_help2'))}</p><p>${esc(t('pw.rev_help3'))}</p></div></details></section>`;
}

/* --- photos from the bench camera (ADR-032 pt 10) ---------------------------- */

function cameraOnline() {
  return Boolean((state.status?.modules || []).find((m) => m.key === 'camera')?.online);
}

function photoTile(ph, online, cover = '') {
  const pic = online
    ? `<img loading="lazy" src="${thumbUrl(ph.photo_ref)}" alt="${esc(ph.photo_ref)}" style="width:96px;height:72px;object-fit:cover;border-radius:6px">`
    : `<span class="chip no" style="width:96px;height:72px;display:grid;place-items:center" title="${esc(t('pw.cam_offline'))}">${icon('camera')}</span>`;
  return `<div class="col" style="gap:2px;width:96px">
      <a href="#/module/camera/photo/${esc(ph.photo_ref)}" title="${esc(ph.note || ph.photo_ref)}">${pic}</a>
      <div class="row sm" style="gap:2px"><b class="grow">${esc(ph.photo_ref)}</b>${ph.added_by === 'agent' ? `<span class="src">${esc(t('pw.by_agent'))}</span>` : ''}
        <button class="btn quiet icon${cover === `photo:${ph.photo_ref}` ? ' on' : ''}" data-act="cover-set" data-v="photo:${esc(ph.photo_ref)}" aria-label="${esc(t('cover.set'))}" data-tip="${esc(t('cover.set'))}" aria-pressed="${cover === `photo:${ph.photo_ref}`}">${icon('image')}</button>
        ${menuTrigger('blog-bench-photo', ph.photo_ref, {tip: t('menu.more_photo')})}
        <button class="btn quiet icon" data-act="pw-photo-remove" data-v="${ph.id}" aria-label="${esc(t('pw.photo_remove'))}" data-tip="${esc(t('pw.photo_remove'))}">${icon('trash')}</button></div>
      ${ph.note ? `<span class="sm mut">${esc(ph.note)}</span>` : ''}</div>`;
}

export function photosSection(p) {
  const photos = p.photos || [];
  const online = cameraOnline();
  const groups = [...(p.revisions || [])].reverse().map((r) => [t('pw.rev_title', {letter: r.letter}), photos.filter((ph) => ph.revision_id === r.id)]);
  groups.push([t('pw.no_revision'), photos.filter((ph) => ph.revision_id == null)]);
  const body = groups.filter(([, list]) => list.length).map(([label, list]) => `<div class="col" style="gap:6px"><span class="sm mut">${esc(label)}</span>
      <div class="row wrap" style="gap:8px;align-items:flex-start">${list.map((ph) => photoTile(ph, online, p.cover || '')).join('')}</div></div>`).join('');
  return `<section class="card col" style="gap:10px"><div class="row"><span class="lbl grow">${esc(t('pw.photos'))}</span>
      <button class="btn quiet" data-act="pw-photo-add">${icon('plus')}${esc(t('pw.photo_add'))}</button></div>
    ${body || `<p class="sm mut">${esc(t('pw.photos_none'))}</p>`}
    ${photos.length && !online ? `<p class="sm mut">${esc(t('pw.cam_offline'))}</p>` : ''}</section>`;
}

/* --- the cover picture (ADR-035) -------------------------------------------- */

/** The small picture next to the project's name; a click opens the cover sheet. */
export function coverButton(p) {
  const inner = p.cover_url ? `<img src="${esc(p.cover_url)}" alt="">` : icon('image');
  return `<button class="pcover-btn${p.cover_url ? '' : ' none'}" data-act="cover-sheet" data-tip="${esc(t('cover.change'))}" aria-label="${esc(t('cover.change'))}">${inner}</button>`;
}

function coverSheet() {
  const p = pj.current;
  const src = p.cover_source;
  const state_ = !src ? t('cover.none') : src.chosen ? t('cover.chosen') : t('cover.auto');
  const photos = (p.photos || []).filter((ph, i, all) => all.findIndex((x) => x.photo_ref === ph.photo_ref) === i);
  const tiles = photos.map((ph) => {
    const on = src?.kind === 'photo' && src.ref === ph.photo_ref;
    return `<button class="pick-cover${on ? ' on' : ''}" data-act="cover-set" data-v="photo:${esc(ph.photo_ref)}" title="${esc(t('cover.set'))}">
      <img src="${thumbUrl(ph.photo_ref)}" alt="${esc(ph.photo_ref)}" loading="lazy"><span class="sm">${esc(ph.photo_ref)}</span></button>`;
  }).join('');
  const drawing = p.hlbb?.drawing;
  const drawingOn = src?.kind === 'file' && drawing && src.file_id === drawing.id;
  return `<h2 class="h2">${esc(t('cover.title'))}</h2>
    ${p.cover_url ? `<img class="cover-big" src="${esc(p.cover_url)}" alt="">` : ''}
    <p class="sm mut">${esc(state_)}</p>
    ${drawing ? `<div class="row wrap" style="gap:8px"><button class="btn" aria-pressed="${Boolean(drawingOn)}" data-act="cover-set" data-v="file:${drawing.id}">${icon('image')}${esc(t('cover.use_drawing'))}</button></div>` : ''}
    ${tiles ? `<span class="lbl">${esc(t('cover.from_photos'))}</span><div class="row wrap" style="gap:8px">${tiles}</div>` : ''}
    <div class="row wrap end">
      ${p.cover ? `<button type="button" class="btn danger" data-act="cover-clear">${icon('trash')}${esc(t('cover.remove'))}</button>` : ''}<span class="grow"></span>
      <button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.close'))}</button>
      <button type="button" class="btn pri" data-act="cover-photo">${icon('camera')}${esc(t('cover.upload'))}</button></div>`;
}

/* "To project" from the camera's photo view: the projects come from the list. */
const pick = {projects: null};

async function loadPickProjects() {
  try { pick.projects = (await getJson('/api/hub/projects')).projects; } catch { pick.projects = []; }
  // The sheet redraws only when its key changes; this one changed its content.
  document.getElementById('sheet').dataset.kind = '';
  hooks.render();
}

function revisionOptions(projects) {
  return projects.map((p) => {
    const revs = [...(p.revisions || [])].reverse();
    const current = revs[0];
    return [`<option value="${p.id}:current">${esc(`${p.ref} ${p.name}`)}${current ? esc(` · ${t('pw.rev_title', {letter: current.letter})}`) : ''}</option>`,
      ...revs.slice(1).map((r) => `<option value="${p.id}:${r.id}">${esc(`${p.ref} ${p.name} · ${t('pw.rev_title', {letter: r.letter})}`)}</option>`),
      `<option value="${p.id}:none">${esc(`${p.ref} ${p.name} · ${t('pw.no_revision')}`)}</option>`].join('');
  }).join('');
}

/* --- "Ask the assistant to draft it" (ADR-032 pt 3) ------------------------ */

/* --- sheets, forms, actions ------------------------------------------------ */

export const sheets = {
  'cover': () => coverSheet(),
  'pw-photo-to': (sheet) => {
    const projects = sheet.pid ? [pj.current] : pick.projects;
    if (!projects) { loadPickProjects(); return `${loading()}`; }
    if (!projects.length) return `<h2 class="h2">${esc(t('pw.to_project'))}</h2><div class="empty">${esc(t('proj.none'))}</div>`;
    return `<h2 class="h2">${esc(sheet.ref ? t('pw.to_project_ref', {ref: sheet.ref}) : t('pw.photo_add'))}</h2>
      <form class="col form" data-form="pw-photo-to">
        ${sheet.ref ? '' : `<label class="fld"><span>${esc(t('pw.photo_ref'))}</span><input class="inp" name="ref" placeholder="Z14" required pattern="[Zz][0-9]+"></label>`}
        <label class="fld"><span>${esc(t('pw.project_rev'))}</span><select class="inp" name="target">${revisionOptions(projects)}</select></label>
        <label class="fld"><span>${esc(t('card.notes'))}</span><input class="inp" name="note"></label>
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('pw.attach'))}</button></div></form>`;
  },
  'pw-rev-confirm': (sheet) => `<h2 class="h2">${esc(t(sheet.reason === 'ordered' ? 'pw.mark_ordered' : 'pw.new_build'))}</h2>
      <p>${esc(t(sheet.reason === 'ordered' ? 'pw.ordered_body' : 'pw.new_build_body'))}</p>
      <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
        <button class="btn pri" data-act="pw-rev-yes" data-v="${sheet.reason}">${esc(t('pw.rev_record'))}</button></div>`,
  'pw-rev-note': (sheet) => {
    const r = pj.current.revisions.find((x) => x.id === sheet.id);
    return `<h2 class="h2">${esc(t('pw.rev_title', {letter: r.letter}))}</h2>
      <form class="col form" data-form="pw-rev-note">
        <label class="fld"><span>${esc(t('card.notes'))}</span><textarea class="inp" name="notes" rows="3" placeholder="${esc(t('pw.rev_note_ph'))}">${esc(r.notes || '')}</textarea></label>
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
  },
  'pw-map': () => {
    const d = repo.data;
    const source = d.map_found ? d.map : d.proposal;
    return `<h2 class="h2">${esc(t('pw.map_title'))}</h2>
      <p class="sm mut">${esc(t('pw.map_hint'))}</p>
      <form class="col form" data-form="pw-map">
        ${FILE_KINDS.map((k) => `<label class="fld"><span>${esc(t(`pw.kind.${k}`))}</span><input class="inp" name="${k}" value="${esc((source[k] || []).join(', '))}" placeholder="${esc(d.folders[k] || '')}/"></label>`).join('')}
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('pw.map_save'))}</button></div></form>`;
  },
  'pw-rupload': (sheet) => `<h2 class="h2">${esc(t(sheet.path ? 'pw.newer' : 'pw.upload'))}</h2>
      ${sheet.path ? `<p class="sm d">${esc(sheet.path)}</p>` : ''}
      <form class="col form" data-form="pw-rupload">
        <label class="fld"><span>${esc(t('pw.file'))}</span><input class="inp" type="file" name="file" required></label>
        ${sheet.path ? '' : `<label class="fld"><span>${esc(t('pw.file_kind'))}</span><select class="inp" name="kind">
          <option value="">${esc(t('pw.kind_guess'))}</option>
          ${[...FILE_KINDS, 'other'].map((k) => `<option value="${k}"${sheet.fileKind === k ? ' selected' : ''}>${esc(t(`pw.kind.${k}`))}</option>`).join('')}</select></label>`}
        <label class="fld"><span>${esc(t('pw.message'))}</span><input class="inp" name="message" placeholder="${esc(t('pw.message_ph'))}"></label>
        <label class="row sm"><input type="checkbox" name="for_order"> ${esc(t('pw.for_order'))}</label>
        <p class="sm mut">${esc(t('pw.commit_hint'))}</p>
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('pw.commit'))}</button></div></form>`,
  'pw-conflict': (sheet) => `<h2 class="h2">${esc(t('pw.conflict_title'))}</h2>
      <p>${esc(t('pw.conflict_body', {path: sheet.path}))}</p>
      <div class="row wrap end"><button class="btn danger" data-act="pw-overwrite">${esc(t('pw.overwrite'))}</button><span class="grow"></span>
        <button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button></div>`,
  'pw-move': (sheet) => `<h2 class="h2">${esc(t('pw.move_title'))}</h2>
      <p>${esc(t('pw.move_body', {n: sheet.n}))}</p>
      <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('pw.later'))}</button>
        <button class="btn pri" data-act="pw-move-yes">${esc(t('pw.move', {n: sheet.n}))}</button></div>`,
  'pw-upload': (sheet) => {
    const kinds = [...FILE_KINDS, 'other'];
    return `<h2 class="h2">${esc(t('pw.upload'))}</h2>
      <form class="col form" data-form="pw-upload">
        <label class="fld"><span>${esc(t('pw.file'))}</span><input class="inp" type="file" name="file" required></label>
        <label class="fld"><span>${esc(t('pw.file_kind'))}</span><select class="inp" name="kind">
          <option value="">${esc(t('pw.kind_guess'))}</option>
          ${kinds.map((k) => `<option value="${k}"${sheet.fileKind === k ? ' selected' : ''}>${esc(t(`pw.kind.${k}`))}</option>`).join('')}</select></label>
        <label class="row sm"><input type="checkbox" name="for_order"> ${esc(t('pw.for_order'))}</label>
        <p class="sm mut">${esc(t('pw.for_order_hint'))}</p>
        <div class="row wrap end"><button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('pw.upload'))}</button></div></form>`;
  },
  'pw-link': (sheet) => {
    const l = sheet.id ? pj.current.links.find((x) => x.id === sheet.id) : {kind: 'repo', url: '', label: ''};
    return `<h2 class="h2">${esc(t(sheet.id ? 'pw.link_edit' : 'pw.link_add'))}</h2>
      <form class="col form" data-form="pw-link">
        <label class="fld"><span>${esc(t('pw.link_kind'))}</span><select class="inp" name="kind">
          ${LINK_KINDS.map((k) => `<option value="${k}"${l.kind === k ? ' selected' : ''}>${esc(t(`pw.link.${k}`))}</option>`).join('')}</select></label>
        <p class="sm mut">${esc(t('pw.link_kinds_hint'))}</p>
        <label class="fld"><span>${esc(t('pw.link_url'))}</span><input class="inp" name="url" type="url" autocomplete="off" spellcheck="false" value="${esc(l.url)}" required placeholder="https://"></label>
        <label class="fld"><span>${esc(t('pw.link_label'))}</span><input class="inp" name="label" value="${esc(l.label)}"></label>
        <div class="row wrap end">
          ${sheet.id ? `<button type="button" class="btn danger" data-act="pw-link-remove" data-v="${l.id}">${icon('trash')}${esc(t('pw.link_remove_btn'))}</button>` : ''}<span class="grow"></span>
          <button type="button" class="btn quiet" data-act="sheet-close">${esc(t('common.cancel'))}</button>
          <button class="btn pri" type="submit">${esc(t('card.save'))}</button></div></form>`;
  },
};

export const forms = {
  ...ghForms,
  'pw-photo-to': async (data, sheet) => {
    const [pid, rev] = String(data.get('target') || '').split(':');
    const body = {photo_ref: sheet.ref || data.get('ref'), note: data.get('note') || ''};
    if (rev === 'none') body.revision_id = '';
    else if (rev !== 'current') body.revision_id = Number(rev);
    const out = await guarded(() => send('POST', `/api/hub/projects/${pid}/photos`, body), t('pw.attached', {ref: body.photo_ref}));
    if (!out) return;
    if (pj.current?.id === out.id) await changed(out);
    pick.projects = null;
    state.sheet = null;
  },
  'pw-rev-note': async (data, sheet) => {
    const out = await guarded(() => send('PATCH', `/api/hub/projects/revisions/${sheet.id}`, {notes: data.get('notes')}), t('card.saved'));
    if (await changed(out)) state.sheet = null;
  },
  'pw-map': async (data) => {
    const map = {};
    for (const k of FILE_KINDS) {
      const list = String(data.get(k) || '').split(',').map((x) => x.trim()).filter(Boolean);
      if (list.length) map[k] = list;
    }
    const out = await guarded(() => send('PUT', `/api/hub/projects/${pj.current.id}/repo/map`, {map}), t('pw.map_saved'));
    if (out) { repo.data = out; state.sheet = null; }
  },
  'pw-rupload': async (data, sheet) => {
    const file = data.get('file');
    if (!file || !file.name) return;
    const form = new FormData();
    form.append('file', file, file.name);
    form.append('kind', sheet.fileKind || data.get('kind') || '');
    form.append('path', sheet.path || '');
    form.append('expected_sha', sheet.sha || '');
    form.append('message', data.get('message') || '');
    if (data.get('for_order') === 'on') form.append('for_order', 'true');
    await commitUpload(form, sheet.path || file.name);
  },
  'pw-upload': async (data) => {
    const file = data.get('file');
    if (!file || !file.name) return;
    const form = new FormData();
    form.append('file', file, file.name);
    const kind = data.get('kind') || guessKind(file.name);
    form.append('kind', kind === 'other' && !data.get('kind') ? '' : kind);
    if (data.get('for_order') === 'on') form.append('for_order', 'true');
    const out = await guarded(() => send('POST', `/api/hub/projects/${pj.current.id}/files`, form), t('pw.uploaded'));
    if (!out) return;
    if (out.revision_event?.created) toast(t('pw.rev_made', {letter: out.revision_event.revision.letter}));
    if (await changed(out)) state.sheet = null;
    // The assembly file is read by the hub: show what came in (stage 12).
    if (out.assembly) afterImport(out);
  },
  'pw-link': async (data, sheet) => {
    const body = {kind: data.get('kind'), url: data.get('url'), label: data.get('label')};
    const out = sheet.id
      ? await guarded(() => send('PATCH', `/api/hub/projects/links/${sheet.id}`, body), t('card.saved'))
      : await guarded(() => send('POST', `/api/hub/projects/${pj.current.id}/links`, body), t('card.saved'));
    if (!(await changed(out))) return;
    repo.pid = null;
    state.sheet = out.offer_move ? {kind: 'pw-move', n: out.offer_move} : null;
  },
};

export function makeActions() {
  return {
    ...ghActions(),
    'pw-draft': async () => {
      const out = await guarded(() => send('POST', `/api/hub/projects/${pj.current.id}/draft`));
      if (out) wakeToast(out);
    },
    'pw-refresh': async () => { await loadProject(pj.current.id); },
    'cover-sheet': () => { state.sheet = {kind: 'cover'}; },
    // The shared photo window (stage 4, P4.1); it returns to the cover sheet.
    'cover-photo': () => {
      openChooser('photo', {title: t('cover.title'), onPick: async ({files}) => (await uploads['cover-upload'](files[0])) || null});
    },
    'cover-set': async (v) => {
      const out = await guarded(() => send('PUT', `/api/hub/projects/${pj.current.id}/cover`, {cover: v}), t('cover.saved'));
      if (await changed(out)) state.sheet = null;
    },
    'cover-clear': async (v, el) => {
      if (!confirmTap(el)) return false;
      const out = await guarded(() => send('DELETE', `/api/hub/projects/${pj.current.id}/cover`), t('cover.removed'));
      if (await changed(out)) state.sheet = null;
    },
    'pw-upload': (v) => { state.sheet = {kind: 'pw-upload', fileKind: v || ''}; },
    'pw-file-remove': async (v) => {
      // The file row is in the history: removed at once, "Undo" in the toast.
      const name = pj.current?.files?.find((f) => String(f.id) === String(v))?.name || '';
      const out = await guarded(() => send('DELETE', `/api/hub/projects/files/${v}`));
      if (await changed(out)) undoToast(t('pw.file_removed', {name}), out);
    },
    // A bench photo's number from the shared window (stage 4, P4.2); the project keeps the number, not the file.
    'pw-photo-add': () => {
      const pid = pj.current.id;
      openChooser('bench', {title: t('pw.photo_add'), fetch: false, onPick: ({ref}) => { state.sheet = {kind: 'pw-photo-to', pid, ref}; return true; }});
    },
    'pw-photo-remove': async (v, el) => {
      // Project photos are not in the history: a second tap confirms.
      if (!confirmTap(el)) return false;
      await changed(await guarded(() => send('DELETE', `/api/hub/projects/photos/${v}`), t('pw.photo_removed')));
    },
    'pw-photo-to': (v) => { pick.projects = null; state.sheet = {kind: 'pw-photo-to', ref: v}; },
    'pw-rev': (v) => { state.sheet = {kind: 'pw-rev-confirm', reason: v}; },
    'pw-rev-yes': async (v) => {
      const out = await guarded(() => send('POST', `/api/hub/projects/${pj.current.id}/revisions`, {reason: v}));
      if (!out) return;
      const ev = out.revision_event;
      const msg = ev.created ? t('pw.rev_made', {letter: ev.revision.letter}) : t('pw.rev_same', {letter: ev.revision.letter});
      toast(ev.tag_error ? `${msg} ${ev.tag_error}` : msg, Boolean(ev.tag_error));
      await changed(out);
      state.sheet = null;
    },
    'pw-rev-note': (v) => { state.sheet = {kind: 'pw-rev-note', id: Number(v)}; },
    'pw-repo-reload': async () => { await loadRepo(pj.current.id); },
    'pw-map': () => { state.sheet = {kind: 'pw-map'}; },
    'pw-rupload': (v) => {
      const [fileKind, path, sha] = String(v || '').split('|');
      state.sheet = {kind: 'pw-rupload', fileKind, path, sha};
    },
    'pw-overwrite': async () => {
      const form = repo.pending;
      if (!form) return;
      form.set('force', 'true');
      await commitUpload(form, state.sheet?.path || '');
    },
    'pw-move': () => { state.sheet = {kind: 'pw-move', n: repo.data?.server_files || pj.current.files.length}; },
    'pw-move-yes': async () => {
      const out = await guarded(() => send('POST', `/api/hub/projects/${pj.current.id}/repo/move-files`));
      if (!out) return;
      toast(t('pw.moved', {n: out.moved.length, skipped: out.skipped.length}));
      await changed(out.project);
      state.sheet = null;
      await loadRepo(pj.current.id);
    },
    'pw-link-new': () => { state.sheet = {kind: 'pw-link'}; },
    'pw-link-edit': (v) => { state.sheet = {kind: 'pw-link', id: Number(v)}; },
    'pw-link-remove': async (v, el) => {
      if (!confirmTap(el)) return false;
      const out = await guarded(() => send('DELETE', `/api/hub/projects/links/${v}`), t('pw.link_removed'));
      if (await changed(out)) state.sheet = null;
    },
  };
}

/* A commit through the hub; a file changed in the repository since the page
 * showed it comes back as 409 with `conflict` — then the person decides. */
async function commitUpload(form, path) {
  await guarded(async () => {
    const response = await fetch(`/api/hub/projects/${pj.current.id}/repo/files`, {method: 'POST', body: form});
    const body = await response.json().catch(() => ({}));
    if (response.status === 409 && body.conflict) {
      repo.pending = form;
      state.sheet = {kind: 'pw-conflict', path: body.path || path};
      return;
    }
    if (!response.ok) { toast(typeof body.detail === 'string' ? body.detail : `${response.status}`, true); return; }
    repo.pending = null;
    repo.data = body.repo;
    if (body.project) await changed(body.project);
    toast(body.revision_event?.created ? t('pw.rev_made', {letter: body.revision_event.revision.letter}) : t('pw.committed'));
    state.sheet = null;
  });
}

export const uploads = {
  'cover-upload': async (file) => {
    const form = new FormData();
    form.append('file', file, file.name || 'cover.jpg');
    const out = await guarded(() => send('POST', `/api/hub/projects/${pj.current.id}/cover`, form), t('cover.saved'));
    return (await changed(out)) ? out : null;
  },
};
