/* "Material for the blog" (P8.9a, docs/material-na-bloga-hub2.md).
 *
 * A quiet switch in the "⋯" menu of a part photo, a bench photo, a project photo and a project;
 * one list of everything marked (`#/blog`, linked from the Start screen's side column) with
 * filters and an export of links + captions (Markdown) for the owner's blog chronicle.
 *
 * Marks live on the hub (`/api/hub/blog-marks`); here only the set of `kind:ref` keys is kept,
 * so a menu can show its switch without a request. Kinds: part (ref = the photo's media id),
 * bench (ref = 'Z14'; a project photo is a bench photo, so it is the same mark), project (id). */

import {backLink, copyText, esc, getJson, hooks, icon, loading, send, state, toast} from './core.js';
import {animateNext} from './fx.js';
import {MENUS} from './menu.js';
import {language, t} from './i18n.js';

const API = '/api/hub/blog-marks';
const KINDS = ['part', 'bench', 'project'];

const keys = new Set();
const view = {data: null, kind: '', fresh: false, error: '', lastCaption: new Map()};

const query = () => `?${new URLSearchParams({...(view.kind ? {kind: view.kind} : {}), ...(view.fresh ? {unexported: '1'} : {})})}`;
const onBlogScreen = () => hooks.route?.()?.name === 'blog';

/** The keys of every mark (the menus' switches). A failure leaves the switches off. */
export async function loadBlogKeys() {
  try {
    const out = await getJson(API);
    keys.clear();
    for (const k of out.keys || []) keys.add(k);
    view.total = out.total;
    if (hooks.route?.()?.name === 'start') hooks.render();
  } catch { /* an old server: the menus simply have no switch state */ }
}

export const marksCount = () => keys.size;

/** The menu item of the switch (`checked` draws the check mark). */
export const blogItem = (kind, ref, label = t('blog.mark')) => ({
  act: 'blog-mark', v: `${kind}:${ref}`, label, icon: 'tag', checked: keys.has(`${kind}:${ref}`),
});

/* --- the menus ----------------------------------------------------------------- */

/** A bench photo seen in a project (v = 'Z14'). */
MENUS['blog-bench-photo'] = (v) => ({title: t('menu.more_photo'), items: [
  blogItem('bench', v),
  {href: `/api/hub/modules/camera/call/photos/${encodeURIComponent(v)}.jpg`, label: t('cam.download'), icon: 'file', download: `${v}.jpg`},
]});

/* --- one switch ---------------------------------------------------------------- */

async function setMark(key, on) {
  const at = key.indexOf(':');
  const kind = key.slice(0, at);
  const ref = key.slice(at + 1);
  const caption = on ? view.lastCaption.get(key) : undefined;
  const out = await send('PUT', API, {kind, ref, on, ...(caption ? {caption} : {})});
  keys.clear();
  for (const k of out.keys || []) keys.add(k);
  return out;
}

export const actions = {
  /** Toggle; the toast's "Undo" is the same action again, so it is reversible at once. */
  'blog-mark': async (v) => {
    const on = !keys.has(v);
    if (!on) {
      const row = view.data?.marks.find((m) => `${m.kind}:${m.ref}` === v);
      if (row) view.lastCaption.set(v, row.caption);
    }
    try {
      if (onBlogScreen()) animateNext('move', {leave: true});
      await setMark(v, on);
    } catch (error) {
      toast(error.message, true);
      return false;
    }
    toast(t(on ? 'blog.marked' : 'blog.unmarked'), false, {label: t('blog.undo'), act: 'blog-mark', v});
    if (onBlogScreen()) await loadBlog();
    return undefined;
  },
  'blog-kind': async (v) => {
    view.kind = v === view.kind ? '' : v;
    await loadBlog();
  },
  'blog-fresh': async () => {
    view.fresh = !view.fresh;
    await loadBlog();
  },
  'blog-copy': async () => {
    const text = await exportText();
    if (text == null) return false;
    await copyText(text, t('blog.copied'));
    await remember();
    return undefined;
  },
  'blog-download': async () => {
    const text = await exportText();
    if (text == null) return false;
    const url = URL.createObjectURL(new Blob([text], {type: 'text/markdown;charset=utf-8'}));
    const link = Object.assign(document.createElement('a'), {href: url, download: 'material-na-bloga.md'});
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    await remember();
    return undefined;
  },
};

/** The export of what the list shows now (same filters). */
async function exportText() {
  try {
    const lang = language();
    const response = await fetch(`${API}/export${query()}${query() === '?' ? '' : '&'}lang=${encodeURIComponent(lang)}`, {cache: 'no-cache'});
    if (!response.ok) throw new Error(t('blog.export_failed'));
    return await response.text();
  } catch (error) {
    toast(error.message, true);
    return null;
  }
}

/** What was handed over is marked as exported, so "only not exported" can leave it out. */
async function remember() {
  const ids = (view.data?.marks || []).map((m) => m.id);
  if (!ids.length) return;
  try { await send('POST', `${API}/exported`, {ids}); await loadBlog(); } catch { /* the export itself worked */ }
}

/** A caption edited in the list (hub.js passes the input's `change`). */
export async function onBlogInput(event) {
  const el = event.target.closest?.('input[data-blog-cap]');
  if (!el) return false;
  try {
    const out = await send('PATCH', `${API}/${Number(el.dataset.blogCap)}`, {caption: el.value});
    el.value = out.caption;
    const row = view.data?.marks.find((m) => m.id === Number(el.dataset.blogCap));
    if (row) row.caption = out.caption;
  } catch (error) {
    toast(error.message, true);
  }
  return true;
}

/* --- the list ------------------------------------------------------------------ */

export async function loadBlog() {
  try {
    view.data = await getJson(`${API}${query()}`);
    view.error = '';
    keys.clear();
    for (const k of view.data.keys || []) keys.add(k);
  } catch (error) {
    view.error = error.message;
  }
  hooks.render();
}

function row(m) {
  const pic = m.thumb
    ? `<a class="blog-pic" href="${esc(m.link)}"><img src="${esc(m.thumb)}" alt="" loading="lazy" decoding="async"></a>`
    : `<a class="blog-pic none" href="${esc(m.link)}" aria-hidden="true" tabindex="-1">${icon('folder')}</a>`;
  return `<li class="blog-row" data-fx="blog-${m.id}">${pic}
    <div class="col grow" style="gap:4px;min-width:0">
      <input class="inp" value="${esc(m.caption)}" data-blog-cap="${m.id}" aria-label="${esc(t('blog.caption'))}">
      <span class="sm mut"><a href="${esc(m.link)}">${esc(t(`blog.k.${m.kind}`))}: ${esc(m.name)}</a> · ${esc(m.created_at.slice(0, 10))}${m.exported_at ? ` · ${esc(t('blog.exported'))}` : ''}</span></div>
    <button class="btn quiet" data-act="blog-mark" data-v="${esc(`${m.kind}:${m.ref}`)}">${esc(t('blog.unmark'))}</button></li>`;
}

export function blogView() {
  if (!view.data) {
    return view.error ? `<div class="empty">${esc(view.error)}</div>` : loading();
  }
  const {marks, counts, total} = view.data;
  const chip = (k, n) => `<button type="button" class="btn quiet" data-act="blog-kind" data-v="${k}" aria-pressed="${view.kind === k}">${esc(t(`blog.f.${k}`))} <span class="mut">${n}</span></button>`;
  return `<nav class="crumb">${backLink('#/start')}</nav>
    <header class="col" style="gap:4px"><h1 class="h1">${esc(t('blog.title'))}</h1><p class="sm mut">${esc(t('blog.hint'))}</p></header>
    <div class="row wrap blog-filters" role="group" aria-label="${esc(t('blog.filter'))}">
      ${KINDS.map((k) => chip(k, counts[k])).join('')}
      <button type="button" class="btn quiet" data-act="blog-fresh" aria-pressed="${view.fresh}">${esc(t('blog.only_new'))}</button>
      <span class="grow"></span>
      <button type="button" class="btn" data-act="blog-copy" ${marks.length ? '' : 'disabled'}>${icon('copy')}${esc(t('blog.copy'))}</button>
      <button type="button" class="btn quiet" data-act="blog-download" ${marks.length ? '' : 'disabled'}>${icon('file')}${esc(t('blog.download'))}</button></div>
    ${marks.length ? `<ul class="blog-list col" style="gap:8px;list-style:none;padding:0;margin:0">${marks.map(row).join('')}</ul>`
      : `<div class="empty">${esc(t(total ? 'blog.none_filtered' : 'blog.none'))}</div>`}`;
}
