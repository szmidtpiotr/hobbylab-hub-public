/* First run wizard (mock-up 17): language, assistant, supplier keys, first part.
 *
 * Nothing is set here that cannot be set in Settings; each step only points
 * at the right place and says why. Steps can be skipped; "Do this later"
 * leaves the wizard and it is always reachable from the Settings home.
 */

import {esc, icon, state} from './core.js';
import {LANGUAGES, language, t} from './i18n.js';

const STEPS = ['language', 'assistant', 'keys', 'part'];
const DONE_KEY = 'hub-welcome-done';

export const welcome = {step: 0};

export function welcomeDone() {
  return localStorage.getItem(DONE_KEY) === '1';
}

function stepBody(key) {
  if (key === 'language') {
    const langs = LANGUAGES.map((code) => `<button data-act="lang" data-v="${code}" class="${code === language() ? 'on' : ''}">${esc(t(`lang.${code}`))}</button>`).join('');
    return `<div class="seg">${langs}</div><p class="sm mut">${esc(t('welcome.language_hint'))}</p>`;
  }
  if (key === 'assistant') {
    return `<ol class="steps"><li>${esc(t('welcome.assistant_1'))}</li><li>${esc(t('welcome.assistant_2'))}</li></ol>
      <a class="btn" href="#/settings/assistant">${icon('spark')}${esc(t('welcome.assistant_open'))}</a>`;
  }
  if (key === 'keys') {
    return `<p class="mut">${esc(t('welcome.keys_hint'))}</p>
      <a class="btn" href="#/settings/suppliers">${icon('cart')}${esc(t('welcome.keys_open'))}</a>`;
  }
  const n = state.snap?.parts?.length || 0;
  return `<p class="mut">${esc(n ? t('welcome.part_have', {n}) : t('empty.body'))}</p>
    <div class="row wrap"><a class="btn" href="#/add">${icon('camera')}${esc(t('empty.add'))}</a>
      <a class="btn ghost" href="#/add/manual">${esc(t('empty.type'))}</a></div>`;
}

export function welcomeView() {
  const i = Math.max(0, Math.min(STEPS.length - 1, welcome.step));
  const key = STEPS[i];
  const last = i === STEPS.length - 1;
  return `<div class="card col welcome">
      <div class="row"><span class="lbl grow">${esc(t('welcome.step', {i: i + 1, n: STEPS.length}))}</span>
        <button class="btn quiet" data-act="welcome-next">${esc(t('welcome.skip'))}</button></div>
      <div class="meter"><b style="width:${Math.round(((i + 1) / STEPS.length) * 100)}%"></b></div>
      <span class="lbl tt">${esc(t(`welcome.${key}.kicker`))}</span>
      <h1 class="h1">${esc(t(`welcome.${key}.title`))}</h1>
      <p>${esc(t(`welcome.${key}.body`))}</p>
      ${stepBody(key)}
      <div class="row wrap" style="margin-top:8px">
        ${i ? `<button class="btn ghost" data-act="welcome-back">${icon('back')}${esc(t('welcome.back'))}</button>` : ''}
        <span class="grow"></span>
        <button class="btn quiet" data-act="welcome-later">${esc(t('welcome.later'))}</button>
        <button class="btn pri" data-act="${last ? 'welcome-finish' : 'welcome-next'}">${esc(t(last ? 'welcome.finish' : 'welcome.continue'))}</button>
      </div></div>`;
}

export const actions = {
  'welcome-next': () => { welcome.step = Math.min(STEPS.length - 1, welcome.step + 1); },
  'welcome-back': () => { welcome.step = Math.max(0, welcome.step - 1); },
  'welcome-later': () => { location.hash = '#/settings'; },
  'welcome-finish': () => {
    localStorage.setItem(DONE_KEY, '1');
    location.hash = '#/find';
  },
  'welcome-start': () => { welcome.step = 0; location.hash = '#/welcome'; },
};
