/* Sending photos to the Add queue, with the phone's outbox (ported from Warsztat).
 *
 * A photo you took is never lost: when the upload fails for a passing reason
 * (no signal, server restarting) it waits in the outbox — the same IndexedDB
 * store `bom-outbox` Warsztat and its service worker use (`/outbox.js`) — and
 * goes out when the network is back. A permanent refusal (wrong file type,
 * too big) stays in the outbox with the server's reason until you drop it.
 *
 * Also here: photos shared from another app (Android share target, handled
 * by `/hub2/sw.js`), which arrive through the same outbox.
 */

import {hooks, toast} from './core.js';
import {t} from './i18n.js';
import {BASE} from './base.js';
import {smallPreview} from './photo-preview.js';

export const outbox = {
  waiting: [], // entries of the outbox: {id, name, note, blocked, createdAt}
  flushing: false,
};

let store = null;
/** The shared outbox; `/outbox.js` is a classic script that sets `self.Outbox`. */
function Outbox() {
  if (!store) {
    store = import('/outbox.js').then(() => {
      if (!self.Outbox) throw new Error('outbox.js');
      return self.Outbox;
    });
    store.catch(() => { store = null; });
  }
  return store;
}

class UploadError extends Error {
  constructor(message, permanent) {
    super(message);
    this.permanent = Boolean(permanent);
  }
}

/** One upload. XMLHttpRequest rather than fetch, because only it reports how much of the body has
 * left the phone (`onProgress(fraction)`): a 12-megapixel photo on a mobile link takes seconds. */
function uploadPhoto(file, parentId, name, onProgress, wholeBox = null) {
  const body = new FormData();
  body.append('photo', file, name || file.name || 'photo.jpg');
  if (parentId) body.append('parent_id', String(parentId));
  if (wholeBox) body.append('whole_box', String(wholeBox));
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/intake/photo');
    if (onProgress) {
      xhr.upload.onprogress = (event) => { if (event.lengthComputable) onProgress(event.loaded / event.total); };
    }
    xhr.onerror = () => reject(new UploadError(t('out.no_network'), false));
    xhr.ontimeout = () => reject(new UploadError(t('out.no_network'), false));
    xhr.onabort = () => reject(new UploadError(t('out.no_network'), false));
    xhr.onload = () => {
      let data = null;
      try { data = JSON.parse(xhr.responseText); } catch { /* not JSON */ }
      if (xhr.status >= 200 && xhr.status < 300) {
        if (data) resolve(data); else reject(new UploadError(`HTTP ${xhr.status}`, false));
        return;
      }
      const detail = (data && (data.detail || data.error)) || `HTTP ${xhr.status}`;
      const permanent = xhr.status >= 400 && xhr.status < 500 && xhr.status !== 408 && xhr.status !== 429;
      reject(new UploadError(typeof detail === 'string' ? detail : JSON.stringify(detail), permanent));
    };
    xhr.send(body);
  });
}

/** Read the outbox for the Add screen (no rows when IndexedDB is not there). */
export async function loadWaiting() {
  try {
    const all = await (await Outbox()).all();
    outbox.waiting = all.map(({id, name, note, blocked, createdAt}) => ({id, name, note, blocked: Boolean(blocked), createdAt}));
  } catch {
    outbox.waiting = [];
  }
  return outbox.waiting;
}


/* --- sending in the background ------------------------------------------------
 *
 * A photo from the phone camera or the gallery is queued at once and sent one
 * after another while the person goes on (the next photo is one tap away). The
 * File stays in memory until the server has it. When an upload fails it goes to
 * the outbox above (IndexedDB: survives a closed tab, retried when the network is
 * back, shown on Add with "Retry"); only when even that is not possible the
 * row stays here with its own "Retry". Leaving the page while photos are on
 * their way asks first (`beforeunload`).
 */

/** Rows of the photos being sent: {key, file, name, size, parentId, state, pct, label, thumb, error}
 * state: 'queued' | 'sending' | 'sent' | 'error' (kept in memory, nowhere else to wait). */
export const sending = {list: []};
let sendSeq = 0;
let pumping = false;
let reloadTimer = 0;

const live = () => sending.list.filter((e) => e.state === 'queued' || e.state === 'sending');
export const sendingCount = () => live().length;

function redraw() { if (hooks.drawSending) hooks.drawSending(); else hooks.render?.(); }

/** The progress bar of a row is updated in place: no redraw of the whole screen per event. */
let paintAt = 0;
function paint(entry, force = false) {
  // progress events come in dozens a second: a few updates a second are enough to look smooth
  const now = performance.now();
  if (!force && entry.state === 'sending' && now - paintAt < 200) return;
  paintAt = now;
  const row = document.querySelector(`[data-send="${entry.key}"]`);
  if (!row) return;
  const bar = row.querySelector('.pgbar i');
  if (bar) bar.style.width = `${Math.round(entry.pct * 100)}%`;
  const text = row.querySelector('.pgtext');
  if (text) text.textContent = progressText(entry);
}

export function progressText(entry) {
  if (entry.state === 'queued') return t('out.queued');
  if (entry.state === 'sent') return t('out.sent_row', {label: entry.label ? ` ${entry.label}` : ''});
  if (entry.state === 'error') return t('out.failed', {error: entry.error || ''});
  return t('out.sending_pct', {pct: Math.round(entry.pct * 100)});
}

/** Queue photos for sending; returns at once. */
/** `wholeBox`: the id of a box with a grid — the photo is of that whole box (P8.11, docs/zdjecie-pudelka-hub2.md). */
export function queuePhotos(files, parentId = null, wholeBox = null) {
  const list = [...(files || [])];
  if (!list.length) { toast(t('out.none_chosen'), true); return []; }
  const added = list.map((file) => ({key: ++sendSeq, file, name: file.name || 'photo.jpg', size: file.size, parentId: parentId || null, wholeBox: wholeBox || null,
    state: 'queued', pct: 0, label: '', thumb: '', error: ''}));
  sending.list.push(...added);
  redraw();
  for (const entry of added) {
    smallPreview(entry.file).then((url) => {
      if (!url) return;
      if (!sending.list.includes(entry)) { URL.revokeObjectURL(url); return; }
      entry.thumb = url;
      const img = document.querySelector(`[data-send="${entry.key}"] img`);
      if (img) img.src = url; else redraw();
    });
  }
  pump();
  return added;
}

async function pump() {
  if (pumping) return;
  pumping = true;
  try {
    for (;;) {
      const entry = sending.list.find((e) => e.state === 'queued');
      if (!entry) break;
      entry.state = 'sending';
      paint(entry, true);
      try {
        if (!entry.file.size) throw new UploadError(t('out.empty_file'), true);
        const item = await uploadPhoto(entry.file, entry.parentId, entry.name, (fraction) => { entry.pct = fraction; paint(entry); }, entry.wholeBox);
        entry.state = 'sent';
        entry.pct = 1;
        entry.label = item.label || '';
        entry.item = item.id;
        if (entry.wholeBox) hooks.wholeBoxSent?.(item);
        toast(t('add.photo_sent', {label: entry.label ? ` ${entry.label}` : ''}));
        if (navigator.vibrate) navigator.vibrate(30);
        paint(entry, true);
        wantReload();
      } catch (error) {
        await failed(entry, error);
      }
    }
  } finally {
    pumping = false;
  }
}

/** A failed upload is never dropped: the outbox keeps it (and Retry), else the row stays here. */
async function failed(entry, error) {
  entry.error = String(error.message || error);
  // A whole-box photo stays in its row with "Retry": the outbox would send it as an ordinary photo.
  if (entry.wholeBox) {
    entry.state = 'error';
    toast(t('wb.upload_failed', {error: entry.error}), true);
    hooks.render?.();
    return;
  }
  try {
    const box = await Outbox();
    const id = await box.add({blob: entry.file, name: entry.name, parentId: entry.parentId, note: entry.error});
    if (error.permanent) await box.update(id, {blocked: true});
    toast(error.permanent ? t('out.refused', {error: entry.error}) : t('out.waiting'), true);
    removeEntry(entry);
    await loadWaiting();
  } catch (storeError) {
    entry.state = 'error';
    toast(t('out.not_saved', {error: entry.error, store: storeError.message}), true);
  }
  hooks.render?.(); // the outbox rows live in the queue's own section: a full redraw (rare)
}

function removeEntry(entry) {
  const at = sending.list.indexOf(entry);
  if (at >= 0) sending.list.splice(at, 1);
  if (entry.thumb) URL.revokeObjectURL(entry.thumb);
}

/** The screen reads the queue again shortly after the last upload (one reload for a burst). */
function wantReload() {
  clearTimeout(reloadTimer);
  reloadTimer = setTimeout(() => { hooks.addChanged?.(); }, 500);
}

/** Called by the Add screen once its lists include what was sent: the "sent" rows go. */
export function dropSent() {
  for (const entry of sending.list.filter((e) => e.state === 'sent')) removeEntry(entry);
}

/** Retry a row that could not even be put in the outbox. */
export function retrySending(key) {
  const entry = sending.list.find((e) => e.key === Number(key));
  if (!entry || entry.state !== 'error') return;
  entry.state = 'queued';
  entry.pct = 0;
  redraw();
  pump();
}

export function discardSending(key) {
  const entry = sending.list.find((e) => e.key === Number(key));
  if (entry) removeEntry(entry);
  redraw();
}

window.addEventListener('beforeunload', (event) => {
  if (!live().length && !sending.list.some((e) => e.state === 'error')) return;
  event.preventDefault();
  event.returnValue = '';
});

/**
 * Send photos to the queue. Each one becomes its own item, or one more shot of
 * `parentId`. What fails waits in the outbox with its reason. Returns the
 * items that reached the server.
 */
export async function sendPhotos(files, parentId = null) {
  const list = [...(files || [])];
  if (!list.length) { toast(t('out.none_chosen'), true); return []; }
  const sent = [];
  for (const file of list) {
    try {
      if (!file.size) throw new UploadError(t('out.empty_file'), true);
      sent.push(await uploadPhoto(file, parentId));
    } catch (error) {
      try {
        const box = await Outbox();
        const id = await box.add({blob: file, name: file.name, parentId: parentId || null, note: String(error.message || error)});
        // outbox.js keeps only known fields; a refusal is marked afterwards.
        if (error.permanent) await box.update(id, {blocked: true});
        toast(error.permanent ? t('out.refused', {error: error.message}) : t('out.waiting'), true);
      } catch (storeError) {
        toast(t('out.not_saved', {error: error.message, store: storeError.message}), true);
      }
    }
  }
  if (sent.length && navigator.vibrate) navigator.vibrate(30);
  if (sent.length) flushOutbox();
  await loadWaiting();
  return sent;
}

/** Send what waits in the outbox; stops at the first passing failure. */
export async function flushOutbox() {
  if (outbox.flushing || !navigator.onLine) return 0;
  outbox.flushing = true;
  let sent = 0;
  try {
    const box = await Outbox();
    for (const entry of await box.all()) {
      if (entry.blocked) continue;
      try {
        await uploadPhoto(entry.blob, entry.parentId, entry.name);
        await box.remove(entry.id);
        sent += 1;
      } catch (error) {
        let err = error;
        if (err.permanent && entry.parentId) {
          // The item it belonged to is gone (approved, removed): send it as a new item.
          try {
            await uploadPhoto(entry.blob, null, entry.name);
            await box.remove(entry.id);
            sent += 1;
            continue;
          } catch (again) { err = again; }
        }
        await box.update(entry.id, {note: String(err.message || err), blocked: err.permanent});
        if (!err.permanent) break;
      }
    }
  } catch { /* no outbox in this browser */ } finally {
    outbox.flushing = false;
  }
  await loadWaiting();
  if (sent) {
    toast(t('out.sent_later', {n: sent}));
    hooks.addChanged?.(true); // the sent rows leave the outbox section with a short fade
  }
  return sent;
}

export async function dropWaiting(id) {
  try { await (await Outbox()).remove(Number(id)); } catch (error) { toast(error.message, true); }
  await loadWaiting();
}

window.addEventListener('online', () => { flushOutbox(); });
// Load the outbox code now, while there is a network: a photo taken later
// without signal must still find somewhere to wait.
Outbox().catch(() => {});

/* --- shared from another app (Android share target) ----------------------- */

/**
 * The service worker put shared photos into the outbox and opened
 * `<base>?shared=N` (or `?text=…`, `?share_error=…`). Show it on Add.
 * Returns true when the address carried a share.
 */
export function handleShare(openText) {
  const params = new URLSearchParams(location.search);
  const shared = Number(params.get('shared') || 0);
  const text = params.get('text');
  const error = params.get('share_error');
  if (!shared && !text && !error) return false;
  history.replaceState(history.state, '', `${BASE}#/add`);
  if (shared) {
    toast(t('out.shared', {n: shared}));
    flushOutbox();
  }
  if (text) openText(text);
  if (error) toast(t('out.share_failed', {error}), true);
  return true;
}

/** The hub's own service worker (share target, shell cache, offline copy;
 * see sw.js). It is registered with the shell's version (hub.js?v=N), so a
 * new version installs a new worker, which clears the old versions' files. */
export function registerWorker() {
  if (!('serviceWorker' in navigator)) return;
  const shell = document.querySelector(`script[src*="${BASE}hub.js"]`)?.src;
  const v = shell ? new URL(shell, location.href).searchParams.get('v') : null;
  navigator.serviceWorker.register(`${BASE}sw.js${v ? `?v=${encodeURIComponent(v)}` : ''}`, {scope: BASE}).catch(() => {});
}
