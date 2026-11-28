/* Service worker of HobbyLab Hub — the Android share target, the shell cache
 * and an offline copy.
 *
 * Its scope is /hub/ (flag HUB_FRONTEND=new) or /hub2/ (flag old): BASE below is read from
 * the registration, so one file serves both. Warsztat's own worker (/sw.js, scope /) keeps
 * everything outside its scope exactly as before. Caches `hub-shell-v*` belong to the frozen
 * frontend's worker (/hub-stary/) and are never touched here. API answers (/api/, /health)
 * are never touched (the hub keeps its own copy of the inventory in
 * localStorage).
 *
 * Caching (docs/pamiec-podreczna-hub2.md). The page loads its modules from
 * addresses that carry the version (`/hub2/v<N>/core.js` through the import
 * map in index.html, `/hub2/hub.js?v=<N>`, `/hub2/hub.css?v=<N>`). The server
 * answers such an address only while N is the version it serves, marked
 * `immutable`; for any other N it answers 404. So:
 *  - a versioned address is served from the cache first; a copy is kept only
 *    when the server marked it immutable, under the full address, so a copy
 *    can never stand for another version's file;
 *  - everything else (the page, translations, fonts, the manifest) goes to
 *    the network first (a 304 when unchanged) and the last good copy is kept
 *    for offline use; the page being network-first is what makes a deploy
 *    show on the next open. (Fonts served from the copy with a refresh in the
 *    background were tried: in Chromium the next version's worker then stayed
 *    "installed" instead of taking over, so they are revalidated like the rest.)
 * A versioned file missing from the cache while offline fails: never another
 * version's copy in its place.
 *
 * The page registers this worker with the version of its shell (sw.js?v=N).
 * A new version keeps the files of the two newest versions (an open tab of
 * the previous version can still load its own modules), drops the rest, and
 * carries the offline copies over from the caches of older workers.
 *
 * Android posts a share to /hub2/share. The photos go into the same outbox
 * as failed uploads (`/outbox.js`, IndexedDB `bom-outbox`, shared with
 * Warsztat), so sharing works without signal too; the page then sends them.
 * The answer is a redirect to the Add screen with a summary in the address.
 */

importScripts('/outbox.js');

const VERSION = new URL(self.location.href).searchParams.get('v') || '0';
/** The scope's path: `/hub/` or `/hub2/`. */
const BASE = new URL(self.registration.scope).pathname;
const BASE_RE = BASE.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const CACHE = 'hub2-files';
/** Caches of the workers before the versioned addresses (one per version). */
const older = (name) => name === 'hub2-shell' || name.startsWith('hub2-shell-v');
/** An unversioned file's key: its address without the query (?shared=…). */
const keyOf = (url) => url.origin + url.pathname;

/** The version an address names, or null when it names none. */
function versionOf(url) {
  const path = url.pathname.match(new RegExp(`^${BASE_RE}v(\\d+)/`));
  if (path) return Number(path[1]);
  const v = url.searchParams.get('v');
  if (url.pathname.startsWith(BASE) && url.pathname !== `${BASE}sw.js` && /^\d+$/.test(v || '')) return Number(v);
  return null;
}

self.addEventListener('install', () => self.skipWaiting());

async function tidy() {
  const cache = await caches.open(CACHE);
  // Offline copies of the page, translations and fonts from older workers.
  for (const name of (await caches.keys()).filter(older)) {
    const from = await caches.open(name);
    for (const request of await from.keys()) {
      const url = new URL(request.url);
      if (/\.(js|css)$/.test(url.pathname) || (await cache.match(keyOf(url)))) continue;
      const copy = await from.match(request);
      if (copy) await cache.put(keyOf(url), copy);
    }
    await caches.delete(name);
  }
  // Versioned files: keep this version and the newest one or two others.
  const entries = (await cache.keys()).map((request) => [request, versionOf(new URL(request.url))]);
  const versions = [...new Set(entries.map(([, v]) => v).filter((v) => v !== null))].sort((a, b) => b - a);
  const keep = new Set([Number(VERSION), ...versions.slice(0, 2)]);
  for (const [request, v] of entries) {
    if (v !== null && !keep.has(v)) await cache.delete(request);
  }
}

self.addEventListener('activate', (event) => event.waitUntil(
  tidy().catch(() => {}).then(() => self.clients.claim())
));

async function receiveShare(request) {
  const target = new URL(BASE, self.location.origin);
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

const usable = (response) => response.ok && response.type === 'basic';

/** A versioned file: the cache, else the network (kept only if immutable). */
async function versioned(request, url) {
  const cache = await caches.open(CACHE);
  const hit = await cache.match(url.href);
  if (hit) return hit;
  const response = await fetch(request);
  if (usable(response) && /\bimmutable\b/.test(response.headers.get('cache-control') || '')) {
    await cache.put(url.href, response.clone()).catch(() => {});
  }
  return response;
}

function keep(url, response) {
  if (!usable(response)) return;
  const copy = response.clone();
  caches.open(CACHE).then((cache) => cache.put(keyOf(url), copy)).catch(() => {});
}

/** Anything else: the network, else the last good copy (offline). */
function networkFirst(request, url) {
  return fetch(request)
    .then((response) => { keep(url, response); return response; })
    .catch(() => caches.open(CACHE).then((cache) => cache.match(keyOf(url))).then((hit) => hit || Response.error()));
}

self.addEventListener('fetch', (event) => {
  const {request} = event;
  const url = new URL(request.url);
  if (request.method === 'POST' && url.pathname === `${BASE}share`) {
    event.respondWith(receiveShare(request));
    return;
  }
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api/') || url.pathname === '/health') return;
  if (versionOf(url) !== null) event.respondWith(versioned(request, url));
  else event.respondWith(networkFirst(request, url));
});
