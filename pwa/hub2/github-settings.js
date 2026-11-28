/* Settings: the user's own GitHub key (stage 11, ADR-032 pt 7).
 *
 * Its own small module, because settings.js is loaded early (card.js needs
 * it) and must not pull the project screens in: projwork.js imports this
 * file, never the other way round. `ghVersion` grows when the key changes,
 * so the project card reloads its repository view. */

import {confirmTap, esc, getJson, guarded, hooks, icon, send} from './core.js';
import {t} from './i18n.js';

const gh = {loaded: false, data: null, test: null};
export const ghVersion = {n: 0};

async function loadGithub() {
  try { gh.data = await getJson('/api/settings/github'); } catch { gh.data = null; }
  gh.loaded = true;
  hooks.render();
}

export function githubCard() {
  if (!gh.loaded) { loadGithub(); return ''; }
  const d = gh.data || {configured: false, token: ''};
  const test = gh.test ? (gh.test.ok ? t('pw.gh_ok', {login: gh.test.login}) : gh.test.error) : '';
  return `<form class="card col" style="gap:12px" data-form="gh-token">
      <div class="row"><b class="grow">GitHub</b><span class="chip ${d.configured ? 'q-x' : 'no'}">${esc(d.configured ? d.token : t('pw.gh_none'))}</span></div>
      <p class="sm mut">${esc(t('pw.gh_hint'))}</p>
      <label class="fld"><span>${esc(t('pw.gh_token'))}</span><input class="inp" name="token" type="password" autocomplete="off" placeholder="github_pat_..."></label>
      ${test ? `<p class="sm">${esc(test)}</p>` : ''}
      <div class="row wrap end">${d.configured ? `<button class="btn danger" type="button" data-act="gh-remove">${icon('trash')}${esc(t('pw.gh_remove'))}</button>` : ''}<span class="grow"></span>
        <button class="btn" type="submit">${esc(t('card.save'))}</button><button class="btn" type="button" data-act="gh-test">${esc(t('pw.gh_test'))}</button></div></form>`;
}

function saved(out) {
  if (!out) return;
  gh.data = out;
  gh.test = null;
  ghVersion.n += 1;
}

export const forms = {
  'gh-token': async (data) => {
    if (!String(data.get('token') || '').trim()) return;
    saved(await guarded(() => send('PUT', '/api/settings/github', {token: data.get('token')}), t('card.saved')));
  },
};

export function makeActions() {
  return {
    'gh-remove': async (v, el) => {
      if (!confirmTap(el)) return false;
      saved(await guarded(() => send('PUT', '/api/settings/github', {token: ''}), t('card.saved')));
    },
    'gh-test': async () => {
      gh.test = await guarded(() => send('POST', '/api/settings/github/test'));
    },
  };
}
