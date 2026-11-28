/* Service worker of HobbyLab Hub — the Android share target and an offline copy.
 *
 * Its scope is /hub/, so Warsztat's own worker (/sw.js, scope /) keeps
 * everything outside /hub/ exactly as before. Files go to the network first
 * (they must stay fresh); the last good copy of each is kept for offline
 * use, under its address without ?v=, so a new version replaces a file's
 * copy instead of adding another. API answers are never kept (the hub keeps
 * its own copy of the inventory in localStorage). Modules loaded on first
 * use (camera, testers) are kept the same way once they have been opened.
 *
 * One cache per app version: the page registers this worker with the
 * version of its shell (sw.js?v=N). A new version carries the last copies
 * over (so an offline reload right after an update still works) and deletes
 * the old caches.
 *
 * Android posts a share to /hub/share. The photos go into the same outbox
 * as failed uploads (`/outbox.js`, IndexedDB `bom-outbox`, shared with
 * Warsztat), so sharing works without signal too; the page then sends them.
 * The answer is a redirect to the Add screen with a summary in the address.
 */

importScripts('/outbox.js');

const VERSION = new URL(self.location.href).searchParams.get('v') || '0';
const CACHE = `hub-shell-v${VERSION}`;
const ours = (name) => name === 'hub-shell' || name.startsWith('hub-shell-v');
/** A cached file's key: its address without the query (?v=, ?shared=…). */
const keyOf = (url) => url.origin + url.pathname;

self.addEventListener('install', () => self.skipWaiting());

async function moveToThisVersion() {
  const old = (await caches.keys()).filter((name) => ours(name) && name !== CACHE);
  const cache = await caches.open(CACHE);
  for (const name of old) {
    const from = await caches.open(name);
    for (const request of await from.keys()) {
      const key = keyOf(new URL(request.url));
      if (await cache.match(key)) continue;
      const copy = await from.match(request);
      if (copy) await cache.put(key, copy);
    }
    await caches.delete(name);
  }
}

self.addEventListener('activate', (event) => event.waitUntil(
  moveToThisVersion().catch(() => {}).then(() => self.clients.claim())
));

async function receiveShare(request) {
  const target = new URL('/hub/', self.location.origin);
  try {
    const form = await request.formData();
    const photos = form.getAll('photos').filter((file) => file && file.size);
    for (const photo of photos) {
      await Outbox.add({blob: photo, name: photo.name, note: 'shared from another app'});
    }
    if (photos.length) target.searchParams.set('shared', String(photos.length));
    // A text or a link (from a shop, from Lens) is not guessed at: it opens
    // in "Type a list", to be finished and sent on purpose.
    const text = [form.get('title'), form.get('text'), form.get('url')].filter(Boolean).join(' ').trim();
    if (!photos.length && text) target.searchParams.set('text', text);
    if (!photos.length && !text) target.searchParams.set('share_error', 'empty share');
  } catch (err) {
    target.searchParams.set('share_error', String((err && err.message) || err));
  }
  // 303: the browser loads the page with GET instead of repeating the POST.
  return Response.redirect(target.toString(), 303);
}

self.addEventListener('fetch', (event) => {
  const {request} = event;
  const url = new URL(request.url);
  if (request.method === 'POST' && url.pathname === '/hub/share') {
    event.respondWith(receiveShare(request));
    return;
  }
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api/') || url.pathname === '/health') return;
  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response.ok && response.type === 'basic') {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put(keyOf(url), copy)).catch(() => {});
        }
        return response;
      })
      .catch(() => caches.open(CACHE).then((cache) => cache.match(keyOf(url))).then((hit) => hit || Response.error()))
  );
});
