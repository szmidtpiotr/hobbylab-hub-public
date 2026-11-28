/* Sending photos to the Add queue, with the phone's outbox (ported from Warsztat).
 *
 * A photo you took is never lost: when the upload fails for a passing reason
 * (no signal, server restarting) it waits in the outbox — the same IndexedDB
 * store `bom-outbox` Warsztat and its service worker use (`/outbox.js`) — and
 * goes out when the network is back. A permanent refusal (wrong file type,
 * too big) stays in the outbox with the server's reason until you drop it.
 *
 * Also here: photos shared from another app (Android share target, handled
 * by `/hub/sw.js`), which arrive through the same outbox.
 */

import {hooks, toast} from './core.js';
import {t} from './i18n.js';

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

async function uploadPhoto(file, parentId, name) {
  const body = new FormData();
  body.append('photo', file, name || file.name || 'photo.jpg');
  if (parentId) body.append('parent_id', String(parentId));
  let response;
  try {
    response = await fetch('/api/intake/photo', {method: 'POST', body});
  } catch (error) {
    throw new UploadError(error.message || t('out.no_network'), false);
  }
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try { const data = await response.json(); detail = data.detail || data.error || detail; } catch { /* not JSON */ }
    const permanent = response.status >= 400 && response.status < 500 && response.status !== 408 && response.status !== 429;
    throw new UploadError(detail, permanent);
  }
  return response.json();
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
    hooks.addChanged?.();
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
 * `/hub/?shared=N` (or `?text=…`, `?share_error=…`). Show it on Add.
 * Returns true when the address carried a share.
 */
export function handleShare(openText) {
  const params = new URLSearchParams(location.search);
  const shared = Number(params.get('shared') || 0);
  const text = params.get('text');
  const error = params.get('share_error');
  if (!shared && !text && !error) return false;
  history.replaceState(null, '', '/hub/#/add');
  if (shared) {
    toast(t('out.shared', {n: shared}));
    flushOutbox();
  }
  if (text) openText(text);
  if (error) toast(t('out.share_failed', {error}), true);
  return true;
}

/** The hub's own service worker: only the share target, no caching. */
/** The worker is registered with the shell's version (hub.js?v=N), so each
 * version gets its own offline cache and the old ones are cleared. */
export function registerWorker() {
  if (!('serviceWorker' in navigator)) return;
  const shell = document.querySelector('script[src*="/hub/hub.js"]')?.src;
  const v = shell ? new URL(shell, location.href).searchParams.get('v') : null;
  navigator.serviceWorker.register(`/hub/sw.js${v ? `?v=${encodeURIComponent(v)}` : ''}`, {scope: '/hub/'}).catch(() => {});
}
