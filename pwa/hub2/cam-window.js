/* The bench camera's live picture in a window of its own.
 *
 * Only the picture: zoom with the wheel or two fingers, the grid and the
 * markers as on the live view. The camera is driven from the hub — this
 * window follows it (camera switched, rotation, markers) by reading the
 * state every few seconds.
 */

import {esc, hideToast} from './core.js';
import {chosenLanguage, number, setLanguage, t} from './i18n.js';
import Viewer from './viewer.js';
import {C, call, camName, caps, liveSrc, LIVE_W, store} from './cam-core.js';

const LABEL_SIZE = 18;
let V = null;
let shown = ''; // camera id + size the viewer was built for
let sharp = false;

const camera = () => C.cams.find((c) => c.id === C.st?.camera);

function message(text) {
  const el = document.getElementById('win-msg');
  el.hidden = !text;
  el.textContent = text;
}

function hud() {
  const st = C.st;
  if (!st) return '';
  const bits = [`<span>${esc(camName(st.camera).toUpperCase())}</span>`];
  if (caps().zoom) bits.push(`<span>${esc(t('cam.zoom_hud', {z: number(st.zoom)}))}</span>`);
  return bits.join('');
}

function draw(ctx, W, H, z) {
  const st = C.st;
  if (!st) return;
  if (C.gridOn) Viewer.drawGrid(ctx, W, H, z, st.cols || 12, st.rows || 8);
  for (const m of st.markers || []) Viewer.drawMarker(ctx, W, H, z, m, LABEL_SIZE);
}

/** Zoomed in past the smooth preview's pixels: ask for the camera's own size. */
function sharpen(z, camWidth) {
  if (!V || !V.W || camWidth <= LIVE_W) return;
  const px = V.W * z * (window.devicePixelRatio || 1);
  const want = sharp ? px > LIVE_W * 1.1 : px > LIVE_W * 1.35;
  if (want === sharp) return;
  sharp = want;
  V.img.src = liveSrc(sharp);
}

function bar() {
  document.getElementById('win-bar').innerHTML = `
    <button class="btn icon" data-act="out" aria-label="−">−</button>
    <button class="btn" data-act="one">1:1</button>
    <button class="btn icon" data-act="in" aria-label="+">+</button>
    <button class="btn${C.gridOn ? ' on' : ''}" data-act="grid">${esc(t('cam.grid', {c: C.st?.cols || 12, r: C.st?.rows || 8}))}</button>`;
}

function build() {
  const c = camera();
  const res = c?.resolution || [1920, 1080];
  shown = `${c?.id}|${res.join('x')}|${c?.connected}`;
  sharp = false;
  if (V) V.destroy();
  V = new Viewer(document.getElementById('win-viewer'), {
    src: c?.connected === false ? '' : liveSrc(),
    aspect: res[0] / res[1],
    rotate: C.st?.rotate || 0,
    rulers: false,
    contain: true,
    draw,
    rectMode: () => false,
    onZoom: (z) => sharpen(z, res[0]),
  });
  V.setHud('tl', hud());
  message(c && !c.connected ? t('cam.no_answer', {name: c.name}) : '');
  document.title = `${camName(C.st?.camera) || t('win.title')} — HobbyLab Hub`;
  bar();
}

async function read() {
  try {
    const [st, cams] = await Promise.all([call('state'), call('cameras')]);
    C.st = st;
    C.cams = cams.cameras || [];
  } catch (error) {
    if (!V) message(t('win.no_camera', {msg: error.message}));
    return;
  }
  C.gridOn = store.get('grid', true); // the hub's own switch, shared
  const c = camera();
  const now = `${c?.id}|${(c?.resolution || [1920, 1080]).join('x')}|${c?.connected}`;
  if (!V || now !== shown) { build(); return; }
  V.setHud('tl', hud());
  V.setRotate(C.st.rotate || 0);
  V.render();
  bar();
}

document.addEventListener('click', (event) => {
  const act = event.target.closest('[data-act]')?.dataset.act;
  if (act === 'toast-close') { hideToast(); return; } // a toast needs no viewer
  if (!act || !V) return;
  if (act === 'in') V.zoomBy(1.25);
  if (act === 'out') V.zoomBy(0.8);
  if (act === 'one') V.reset();
  if (act === 'grid') { C.gridOn = !C.gridOn; store.set('grid', C.gridOn); V.render(); bar(); }
});
// The stream is closed with the window, so the bench stops sending at once.
window.addEventListener('pagehide', () => { if (V) V.destroy(); });

await setLanguage(chosenLanguage());
document.title = `${t('win.title')} — HobbyLab Hub`;
await read();
setInterval(() => { if (document.visibilityState === 'visible') read(); }, 3000);
