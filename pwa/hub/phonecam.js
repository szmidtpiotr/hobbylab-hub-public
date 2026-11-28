/* The precise in-app camera on the phone (ported from Warsztat).
 *
 * Optional, switched on in Settings (shared with Warsztat through the same
 * localStorage keys). With it on, "Phone photo" does not open the system
 * camera: the app shows the camera itself (getUserMedia), with zoom levels
 * remembered between photos — for tiny print on a chip. The photo then goes
 * the usual way (`sendPhotos`, with the outbox).
 *
 * The camera is its own full-screen layer (#pcam), outside the sheet.
 */

import {esc, icon, toast} from './core.js';
import {t} from './i18n.js';

export const PRECISE_KEY = 'bom.precise_camera';
const ZOOM_KEY = 'bom.camera_zoom';
const DEVICE_KEY = 'bom.camera_device';

export const preciseCamera = () => localStorage.getItem(PRECISE_KEY) === '1';
export const setPreciseCamera = (on) => localStorage.setItem(PRECISE_KEY, on ? '1' : '0');

let cam = null; // {stream, track, purpose, onShot}

const $ = (id) => document.getElementById(id);

function layer() {
  let el = $('pcam');
  if (!el) {
    el = document.createElement('div');
    el.id = 'pcam';
    el.hidden = true;
    document.body.appendChild(el);
  }
  return el;
}

export const cameraOpen = () => Boolean(cam);

async function stream() {
  const size = {width: {ideal: 4096}, height: {ideal: 3072}};
  const saved = localStorage.getItem(DEVICE_KEY);
  try {
    return await navigator.mediaDevices.getUserMedia({
      video: saved ? {deviceId: {exact: saved}, ...size} : {facingMode: {ideal: 'environment'}, ...size}, audio: false});
  } catch (error) {
    if (!saved) throw error;
    localStorage.removeItem(DEVICE_KEY); // that camera is gone: back to the default one
    return navigator.mediaDevices.getUserMedia({video: {facingMode: {ideal: 'environment'}, ...size}, audio: false});
  }
}

/** Open the camera. `onShot(files)` gets the photo as a one-file list. */
export async function openPhoneCamera(purpose, onShot) {
  let s;
  try {
    s = await stream();
  } catch (error) {
    toast(t('pcam.unavailable', {error: error.message}), true);
    return;
  }
  const track = s.getVideoTracks()[0];
  cam = {stream: s, track, purpose, onShot};
  const cams = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'videoinput');
  const current = track.getSettings ? track.getSettings().deviceId : null;
  const name = (cams.find((d) => d.deviceId === current) || {}).label || '';
  const caps = track.getCapabilities ? track.getCapabilities() : {};
  const zoom = caps.zoom || null;
  const levels = zoom ? [...new Set([zoom.min, Math.min(2, zoom.max), Math.min(3, zoom.max)])] : [];
  const el = layer();
  el.hidden = false;
  el.innerHTML = `<div class="vf-top"><div class="col"><b>${esc(t('pcam.title'))}</b>${name ? `<span class="sm mut">${esc(name)}</span>` : ''}</div>
      <div class="row">${cams.length > 1 ? `<button class="btn" data-act="pcam-switch">${esc(t('pcam.switch'))}</button>` : ''}
        <button class="btn" data-act="pcam-cancel">${icon('close')}${esc(t('common.cancel'))}</button></div></div>
    <div class="vf-view pcam-view"><video id="pcam-video" playsinline autoplay muted></video></div>
    <div class="row vf-zoom" id="pcam-zoom">${zoom
      ? levels.map((z) => `<button class="btn" data-act="pcam-zoom" data-v="${z}">${z}×</button>`).join('')
      : `<span class="sm mut">${esc(t('pcam.no_zoom'))}</span>`}</div>
    ${zoom ? `<p class="sm mut center">${esc(t('pcam.zoom_kept'))}</p>` : ''}
    <button class="btn pri big vf-shoot" data-act="pcam-shutter">${icon('camera')}${esc(t('pcam.shoot'))}</button>`;
  $('pcam-video').srcObject = s;
  if (zoom) {
    const want = Number(localStorage.getItem(ZOOM_KEY) || zoom.min);
    await setZoom(Math.min(Math.max(want, zoom.min), zoom.max));
  }
}

async function setZoom(z) {
  if (!cam) return;
  try {
    await cam.track.applyConstraints({advanced: [{zoom: z}]});
    localStorage.setItem(ZOOM_KEY, String(z));
    for (const b of document.querySelectorAll('#pcam-zoom button')) b.classList.toggle('on', Number(b.dataset.v) === Number(z));
  } catch { /* the camera did not take the zoom */ }
}

function close() {
  const was = cam;
  if (was) for (const track of was.stream.getTracks()) track.stop();
  cam = null;
  const el = layer();
  el.hidden = true;
  el.innerHTML = '';
  return was;
}

async function shutter() {
  if (!cam) return;
  const {track} = cam;
  const video = $('pcam-video');
  let blob = null;
  // takePhoto() (Chrome on Android) may skip the zoom set on the stream or
  // switch lenses, so the photo shows something other than the preview. With
  // zoom above the minimum we take the preview frame (what you see); the
  // takePhoto picture only when it has the preview's proportions.
  const settings = track.getSettings ? track.getSettings() : {};
  const caps = track.getCapabilities ? track.getCapabilities() : {};
  const zoomed = caps.zoom && settings.zoom && settings.zoom > caps.zoom.min + 0.01;
  if (window.ImageCapture && !zoomed) {
    try {
      const capture = new ImageCapture(track);
      const pc = await capture.getPhotoCapabilities();
      const photo = await capture.takePhoto({imageWidth: pc.imageWidth?.max, imageHeight: pc.imageHeight?.max});
      const bmp = await createImageBitmap(photo);
      const same = video.videoWidth && Math.abs(bmp.width / bmp.height - video.videoWidth / video.videoHeight) < 0.02;
      bmp.close();
      if (same) blob = photo;
    } catch { /* the preview frame it is */ }
  }
  if (!blob) {
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext('2d').drawImage(video, 0, 0);
    blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.92));
  }
  const was = close();
  if (!blob) { toast(t('pcam.failed'), true); return; }
  await was.onShot([new File([blob], 'precise.jpg', {type: 'image/jpeg'})], was.purpose);
}

export function makeActions() {
  return {
    'pcam-cancel': () => { close(); return false; },
    'pcam-zoom': (v) => { setZoom(Number(v)); return false; },
    'pcam-shutter': async () => { await shutter(); },
    'pcam-switch': async () => {
      if (!cam) return false;
      const {purpose, onShot, track} = cam;
      const current = track.getSettings ? track.getSettings().deviceId : null;
      const cams = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'videoinput');
      const next = cams[(cams.findIndex((d) => d.deviceId === current) + 1) % cams.length];
      if (next) localStorage.setItem(DEVICE_KEY, next.deviceId);
      close();
      await openPhoneCamera(purpose, onShot);
      return false;
    },
  };
}

window.addEventListener('keydown', (event) => {
  if (cam && event.key === 'Escape') { event.stopImmediatePropagation(); close(); }
}, true);
