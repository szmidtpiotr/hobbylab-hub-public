/* Bench modules: their settings in the app, and the states a module screen
 * shows when the module is not there (stage 7). The screens themselves are
 * the hub's own (camera.js, tester.js) and talk to the module's API through
 * the hub's server. */

import {esc, getJson, guarded, hooks, icon, send, state, loading} from './core.js';
import {dateTime, t} from './i18n.js';

const md = {list: null, error: '', benches: null, code: null, showOld: false, photos: null};

export async function loadModules() {
  try {
    md.benches = (await getJson('/api/hub/benches')).benches;
    md.list = (await getJson('/api/hub/modules')).modules;
    md.photos = await getJson('/api/hub/camera/photos/sync').catch(() => null);
    md.error = '';
  } catch (error) {
    md.error = error.message;
    md.list = md.list || [];
  }
  hooks.render();
}

/** What a module screen shows when the module cannot be used: not set up,
 *  or not answering. `null` = the module is there, draw its own screen. */
export function moduleProblem(key, sub = '') {
  const live = (state.status?.modules || []).find((m) => m.key === key);
  // Bench off, but the hub holds copies of the camera photos (ADR-030 pt 5):
  // the gallery and a photo open read-only.
  const copies = key === 'camera' ? Number(state.status?.camera_photos || 0) : 0;
  if (copies && !live?.online && /^photos?(\/|$)/.test(String(sub || ''))) return null;
  const name = t(`module.${key}`);
  if (!live) {
    return `<div class="card col" style="gap:14px;max-width:620px">
      <h1 class="h2">${esc(name)}</h1>
      <p class="mut">${esc(t('mod.not_set'))}</p>
      <div><a class="btn pri" href="#/settings/modules">${icon('gear')}${esc(t('mod.set_up'))}</a></div></div>`;
  }
  if (!live.online) {
    return `<div class="card col" style="gap:14px;max-width:620px">
      <div class="row"><span class="st off"></span><h1 class="h2">${esc(name)} — ${esc(t('module.offline'))}</h1></div>
      <p class="mut">${esc(t('mod.offline_hint'))}</p>
      <div class="row wrap"><button class="btn pri" data-act="mod-retry">${icon('recycle')}${esc(t('mod.retry'))}</button>
        ${copies ? `<a class="btn" href="#/module/camera/photos">${icon('camera')}${esc(t('mod.hub_photos', {n: copies}))}</a>` : ''}
        <a class="btn ghost" href="#/settings/modules">${esc(t('mod.check_settings'))}</a></div></div>`;
  }
  return null;
}

/* --- settings card ------------------------------------------------------- */

const MODULE_OF = {camera: 'camera', ictester: 'tester', printer: 'printer', battery: 'battery'};

function benchCard(b) {
  const seen = b.last_seen ? dateTime(b.last_seen) : '—';
  const drivers = Object.entries(b.drivers || {}).map(([d, st]) => `<span class="chip st ${st.ok ? 'on' : 'off'}">${esc(t(`module.${MODULE_OF[d] || d}`))}${st.error ? ` · ${esc(st.error)}` : ''}</span>`).join('');
  const rows = (b.devices || []).map((d) => {
    const used = d.module;
    const actions = used
      ? `<span class="chip q-x">${esc(t(`module.${used}`))}</span><button class="btn quiet" data-act="bench-unassign" data-v="${esc(`${b.id}|${used}|${d.path}`)}">${esc(t('bench.remove_dev'))}</button>`
      : d.kind === 'camera'
        ? `<button class="btn${d.suggest === 'camera' ? ' pri' : ''}" data-act="bench-assign" data-v="${esc(`${b.id}|camera|${d.path}`)}">${esc(t('bench.as_camera'))}</button>`
        : d.kind === 'printer'
          ? `<button class="btn pri" data-act="bench-assign" data-v="${esc(`${b.id}|printer|${d.path}`)}">${esc(t('bench.as_printer'))}</button>`
        : d.suggest === 'ictester'
          ? `<button class="btn pri" data-act="bench-assign" data-v="${esc(`${b.id}|tester|${d.path}`)}">${esc(t('bench.as_tester'))}</button>`
          : `<span class="sm mut">${esc(t('bench.no_driver'))}</span><button class="btn quiet" data-act="bench-assign" data-v="${esc(`${b.id}|tester|${d.path}`)}">${esc(t('bench.is_tester'))}</button>
            <button class="btn quiet" data-act="bench-assign" data-v="${esc(`${b.id}|battery|${d.path}`)}">${esc(t('bench.is_battery'))}</button>`;
    return `<div class="camrow"><span class="modicon small">${icon(d.kind === 'camera' ? 'camera' : d.kind === 'printer' ? 'tag' : 'chip')}</span>
      <div class="col grow" style="gap:2px"><b>${esc(d.name)}</b><span class="sm mut clamp1">${esc(d.path)}</span></div>${actions}</div>`;
  }).join('');
  return `<section class="card col" style="gap:10px">
    <div class="row wrap" style="gap:10px"><span class="st ${b.online ? 'on' : 'off'}"></span><h3 class="h3 grow">${esc(b.name)}</h3>
      <span class="sm mut">${esc([b.host, b.version && `v${b.version}`, t(b.online ? 'bench.online' : 'bench.seen', {when: seen})].filter(Boolean).join(' · '))}</span></div>
    ${drivers ? `<div class="chips">${drivers}</div>` : ''}
    <span class="lbl">${esc(t('bench.devices'))}</span>
    ${rows || `<p class="sm mut">${esc(t(b.online ? 'bench.no_devices' : 'bench.offline_devices'))}</p>`}
    <div class="row end"><button class="btn quiet danger-text" data-act="bench-forget" data-v="${esc(b.id)}">${esc(t(md.forget === b.id ? 'bench.forget_sure' : 'bench.forget'))}</button></div></section>`;
}

/** The copy of the camera photos on the hub: "N of M copied", last pass. */
function photosCard() {
  const p = md.photos;
  if (!p || (!p.photos && !p.bench_total && !p.trashed)) {
    return (md.benches || []).length ? `<section class="card col" style="gap:6px"><h3 class="h3">${esc(t('bench.photos_title'))}</h3>
      <p class="sm mut">${esc(t('bench.photos_never'))}</p></section>` : '';
  }
  const line = p.bench_total
    ? t('bench.photos_count', {n: p.bench_synced, m: p.bench_total})
    : t('bench.photos_hub', {n: p.photos});
  const last = p.last_sync ? t('bench.photos_last', {when: dateTime(p.last_sync)}) : '';
  const mb = Math.round((p.bytes || 0) / 1048576);
  return `<section class="card col" style="gap:6px"><h3 class="h3">${esc(t('bench.photos_title'))}</h3>
    <div class="row wrap" style="gap:10px"><span class="st ${p.bench_total && p.bench_synced >= p.bench_total ? 'on' : 'off'}"></span>
      <b>${esc(line)}</b>${p.running ? `<span class="chip q-h">${esc(t('bench.photos_running'))}</span>` : ''}</div>
    <p class="sm mut">${esc([last, t('bench.photos_size', {n: p.photos, trash: p.trashed || 0, mb})].filter(Boolean).join(' · '))}</p>
    ${(p.errors || []).length ? `<p class="sm vt">${esc(t('bench.photos_errors', {n: p.errors.length}))}: ${esc(p.errors[0])}</p>` : ''}
    <p class="sm mut">${esc(t('bench.photos_hint'))}</p></section>`;
}

function benchesBlock() {
  const code = md.code;
  return `<p class="sm mut">${esc(t('bench.hint'))}</p>
    ${(md.benches || []).map(benchCard).join('')}
    ${photosCard()}
    <section class="card col" style="gap:10px"><h3 class="h3">${esc(t('bench.add'))}</h3>
      ${code ? `<p class="sm">${esc(t('bench.add_steps'))}</p>
        <div class="row wrap" style="gap:16px"><b class="big" style="letter-spacing:.15em">${esc(code.code)}</b>
          <span class="sm">${esc(t('bench.add_address'))} <code>${esc(location.origin)}</code></span></div>
        <details><summary class="sm mut">${esc(t('bench.add_cli'))}</summary>
          <code class="pre">hobbylab-bench pair ${esc(location.origin)} ${esc(code.code)}</code></details>
        <p class="sm mut">${esc(t('bench.code_valid', {code: code.code, min: Math.round(code.expires_in / 60)}))}</p>`
        : `<p class="sm mut">${esc(t('bench.add_hint'))}</p><div><button class="btn pri" data-act="bench-code">${icon('plus')}${esc(t('bench.add'))}</button></div>`}</section>`;
}

export function modulesSettings() {
  if (!md.list) {
    loadModules();
    return `${loading()}`;
  }
  const old = `<div class="setgrid">${md.list.map((m) => `<form class="card col" style="gap:10px" data-form="module" data-key="${m.key}">
      <div class="row wrap" style="justify-content:space-between"><h3 class="h3">${esc(t(`module.${m.key}`))}</h3>
        <span class="st ${m.online ? 'on' : 'off'}">${esc(!m.configured ? t('mod.state.off') : m.online ? t('module.online') : t('module.offline'))}</span></div>
      <label class="fld"><span>${esc(t('mod.address'))}</span><input class="inp" name="url" type="url" autocomplete="off" spellcheck="false" value="${esc(m.url || '')}" placeholder="http://192.0.2.x:port"></label>
      ${'token' in m ? `<label class="fld"><span>${esc(t('mod.key'))}</span><input class="inp" type="password" name="token" autocomplete="off" placeholder="${esc(m.token || t('set.sup.empty'))}"></label>` : ''}
      ${m.name || m.last_seen ? `<p class="sm mut">${esc([m.name, m.version, m.last_seen ? t('mod.seen', {when: dateTime(m.last_seen)}) : ''].filter(Boolean).join(' · '))}</p>` : ''}
      ${m.error && m.configured ? `<p class="sm vt">${esc(m.error)}</p>` : ''}
      <div class="row wrap"><button class="btn pri" type="submit">${esc(t('card.save'))}</button>
        <button class="btn quiet" type="button" data-act="mod-enable" data-v="${m.key}">${esc(t(m.enabled ? 'set.sup.disable' : 'set.sup.enable'))}</button></div>
    </form>`).join('')}</div>
    <p class="sm mut">${esc(t('mod.hint'))}</p>
    <section class="card col" style="gap:8px"><b>${esc(t('mod.pairing'))}</b>
      <p class="sm mut">${esc(t('mod.pairing_hint', {hub: location.origin}))}</p>
      ${md.pairing ? `<code class="pre">${esc(md.pairing)}</code>` : `<div><button class="btn" data-act="mod-pairing">${esc(t('mod.pairing_show'))}</button></div>`}</section>`;
  return `${md.error ? `<div class="empty">${esc(md.error)}</div>` : ''}${benchesBlock()}
    <button class="btn quiet" data-act="mod-old">${esc(t(md.showOld ? 'bench.old_hide' : 'bench.old_show'))}</button>
    ${md.showOld ? old : ''}`;
}

export const forms = {
  module: async (data, sheet, event) => {
    const key = event.target.dataset.key;
    const body = {url: String(data.get('url') || '').trim()};
    const token = String(data.get('token') || '').trim();
    if (token) body.token = token;
    const out = await guarded(() => send('PUT', `/api/hub/modules/${key}`, body), t('card.saved'));
    if (out) { md.list = out.modules; hooks.refreshStatus?.(); }
  },
};

export function makeActions() {
  return {
    'mod-enable': async (v) => {
      const m = md.list.find((x) => x.key === v);
      const out = await guarded(() => send('PUT', `/api/hub/modules/${v}`, {enabled: !m.enabled}), t('card.saved'));
      if (out) { md.list = out.modules; hooks.refreshStatus?.(); }
    },
    'mod-retry': async () => { await hooks.refreshStatus?.(); },
    'mod-old': () => { md.showOld = !md.showOld; },
    'bench-code': async () => {
      const out = await guarded(() => send('POST', '/api/hub/bench/code'));
      if (out) { md.code = out; setTimeout(() => { md.code = null; loadModules(); }, out.expires_in * 1000); }
      // Watch for the new bench to appear while the code is valid.
      const watch = setInterval(async () => { if (!md.code) { clearInterval(watch); return; } await loadModules(); }, 5000);
    },
    'bench-assign': async (v) => {
      const [bench, module, path] = v.split('|');
      const current = (md.benches || []).find((b) => b.id === bench);
      const paths = module === 'camera'
        ? [...new Set([...(current?.devices || []).filter((d) => d.module === 'camera').map((d) => d.path), path])]
        : [path];
      const out = await guarded(() => send('PUT', `/api/hub/benches/${bench}/modules/${module}`, {paths}), t('card.saved'));
      if (out) { md.benches = out.benches; md.code = null; setTimeout(loadModules, 3000); hooks.refreshStatus?.(); }
    },
    'bench-unassign': async (v) => {
      const [bench, module, path] = v.split('|');
      const current = (md.benches || []).find((b) => b.id === bench);
      const paths = (current?.devices || []).filter((d) => d.module === module && d.path !== path).map((d) => d.path);
      const out = await guarded(() => send('PUT', `/api/hub/benches/${bench}/modules/${module}`, {paths}), t('card.saved'));
      if (out) { md.benches = out.benches; hooks.refreshStatus?.(); }
    },
    'bench-forget': async (v) => {
      if (md.forget !== v) { md.forget = v; setTimeout(() => { md.forget = null; hooks.render(); }, 4000); return; }
      md.forget = null;
      const out = await guarded(() => send('DELETE', `/api/hub/benches/${v}`), t('bench.forgotten'));
      if (out) { md.benches = out.benches; hooks.refreshStatus?.(); }
    },
    'mod-pairing': async () => {
      const out = await guarded(() => getJson('/api/hub/modules/pairing'));
      if (out) md.pairing = out.key;
    },
    'jump-modules': () => {
      setTimeout(() => document.getElementById('set-modules')?.scrollIntoView(), 300);
    },
  };
}
