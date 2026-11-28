/* HobbyLab Hub — the shell: navigation, status bar, routing, events.
 *
 * Same approach as Warsztat: no framework and no build step. A view is a
 * function returning HTML; clicks are handled by one listener reading
 * data-act, forms by data-form, file inputs by data-upload. Screen modules
 * (find, card, boxes) export their views, actions, sheets and forms; this
 * file only wires them together.
 *
 * Screens not moved yet open a "coming soon" page that links to the same
 * place in Warsztat, so nothing is lost while both front ends live side by side.
 */

import {LANGUAGES, chosenLanguage, language, languageName, number, setLanguage, t} from './i18n.js';
import {PAGE, SNAP_KEY, esc, fold, getJson, guarded, hideToast, hooks, icon, index, loading, pressed, reducedMotion, send, state} from './core.js';
import {actions as findActions, filterKey, filtersSheet, findView, onPackage, readFindUrl, syncFindUrl} from './find.js';
import {actions as cardActions, cardBoxChosen, cardView, sideKey, forms as cardForms, onInsideFind, onMergeFind, openCard, sheets as cardSheets, uploads as cardUploads} from './card.js';
import {boxView, boxesView, ownBoxes, forms as boxForms, makeActions, planFor, sheets as boxSheets, sortView, uploads as boxUploads, onBoxFind, onBoxSection} from './boxes.js';
import {forms as projForms, loadProject, loadProjects, loadShopping, makeActions as projActions, projectView, projectsView, sheets as projSheets, shoppingView, uploads as projUploads} from './projects.js';
import {assistantView, forms as setForms, sheets as setSheets, hist, historyView, loadHistory, onHistFind, loadJobs, loadSettings, makeActions as setActions, settingsView, uploads as setUploads} from './settings.js';
import {forms as modForms, makeActions as modActions, moduleProblem} from './modules.js';
import {hook as camHook} from './cam-core.js';
// The live camera controls are drawn in the viewfinder sheet too, so their
// actions are here from the start; the rest of the bench is loaded on use.
import {makeActions as liveActions} from './cam-live.js';
import {forms as recForms, loadRecovery, makeActions as recActions, recoveryBoxChosen, recoveryView, sheets as recSheets} from './recovery.js';
import {makeActions as vfActions, sheets as vfSheets} from './viewfinder.js';
import {forms as wizForms, makeActions as wizActions, sheets as wizSheets} from './boxwizard.js';
import {forms as thingForms, openThing, sheets as thingSheets, thingActions, uploads as thingUploads} from './thing.js';
import {addView, forms as addForms, loadAdd, makeActions as addActions, manualBoxChosen, manualCategoryChanged, manualView, onOrderFind, onWhatInput, openTextSheet, prefillManual, sheets as addSheets, uploads as addUploads} from './add.js';
import {handleShare, registerWorker} from './outbox-hub.js';
import {after as fxAfter, before as fxBefore, flashAfterRender, viewTransition} from './fx.js';
import {hideTip, initTips} from './tips.js';
import {actions as welcomeActions, welcomeView} from './welcome.js';
import {forms as seriesForms, makeActions as seriesActions, onSeriesInput, seriesView} from './series.js';
import {makeActions as pcamActions} from './phonecam.js';
import {forms as pickForms, makeActions as pickActions, pickLeave, pickView} from './pick.js';
import {forms as labelForms, makeActions as labelActions, onLabelInput, sheets as labelSheets} from './labels.js';
import {actions as unitActions, forms as unitForms, loadUnit, unitsKey, onUnitInput, sheets as unitSheets, unitView} from './units.js';
import {assemblyKey, assemblyView, forms as asmForms, loadAssembly, makeActions as asmActions, sheets as asmSheets, uploads as asmUploads} from './assembly.js';

const THEME_KEY = 'hub-theme';
const RAIL_KEY = 'hub-rail'; // 'narrow' = the rail folded to icons (mock-up 04)

// Screens of the hub. `old` is where the same thing lives in Warsztat today.
const NAV = [
  // Counted from the same snapshot the screens show, so badge and screen agree.
  {key: 'find', icon: 'search', href: '#/find', count: () => state.snap?.parts.length ?? state.status?.counts?.parts, tip: 'nav.tip.find'},
  {key: 'boxes', icon: 'box', href: '#/boxes', count: () => (state.snap ? ownBoxes().length : null), tip: 'nav.tip.boxes'},
  {key: 'add_queue', icon: 'inbox', href: '#/add', count: () => state.status?.counts?.add_queue},
  {key: 'recovery', icon: 'recycle', href: '#/recovery', count: () => state.status?.counts?.recovery},
  {key: 'projects', icon: 'folder', href: '#/projects', count: () => state.status?.counts?.projects},
  {key: 'assistant', icon: 'spark', href: '#/assistant', count: () => pendingJobs() || null},
  {key: 'history', icon: 'clock', href: '#/history'},
];
const MODULE_ICON = {camera: 'camera', tester: 'chip', battery: 'battery'};

/** Assistant and bench state as one line: in the top bar on a desk, inside
 * "More" on a phone (there it no longer pushes the search down when it loads). */
function statusLine() {
  const s = state.status;
  if (!s) return '';
  const pending = pendingJobs();
  const modules = s.modules || [];
  const online = modules.filter((m) => m.online).length;
  return `<div class="row wrap morestatus">
    <a class="sbi" href="#/assistant"><span class="st ${pending ? 'busy' : 'on'}"></span><span class="k">${esc(t('top.assistant'))}</span>
      <span class="mut">${esc(pending ? t('top.assistant.ready', {n: pending}) : t('top.assistant.idle'))}</span></a>
    <span class="sbi"><span class="st ${online ? 'on' : 'off'}"></span><span class="k">${esc(t('top.bench'))}</span>
      <span class="mut">${esc(modules.length ? t('top.bench.online', {on: online, all: modules.length}) : t('top.bench.none'))}</span></span></div>`;
}

/** Something to look at behind "More": assistant results waiting, or a bench module offline. */
function attention() {
  const modules = state.status?.modules || [];
  return pendingJobs() > 0 || modules.some((m) => !m.online);
}

const MORE_SHEET = {
  more: () => `<h2 class="h2">${esc(t('nav.more'))}</h2><div class="col picks">
    ${statusLine()}
    ${[['#/projects', 'folder', 'nav.projects'], ['#/add', 'inbox', 'nav.add_queue'], ['#/assistant', 'spark', 'nav.assistant'],
    ['#/history', 'clock', 'nav.history'], ['#/settings', 'gear', 'nav.settings'],
    ...(state.status?.modules || []).map((m) => [`#/module/${m.key}`, MODULE_ICON[m.key] || 'chip', `module.${m.key}`])]
    .map(([href, ic, key]) => `<a class="pick" href="${href}">${icon(ic)}<span class="grow">${esc(t(key))}</span></a>`).join('')}</div>`,
};
const SHEETS = {...MORE_SHEET, 'find-filters': () => filtersSheet(), ...cardSheets, ...boxSheets, ...addSheets, ...thingSheets, ...vfSheets, ...projSheets, ...setSheets, ...recSheets, ...asmSheets, ...wizSheets, ...labelSheets, ...unitSheets};
const FORMS = {...cardForms, ...boxForms, ...addForms, ...thingForms, ...setForms, ...projForms, ...recForms, ...modForms, ...asmForms, ...seriesForms, ...wizForms, ...labelForms, ...pickForms, ...unitForms};
const UPLOADS = {...setUploads, ...cardUploads, ...boxUploads, ...addUploads, ...thingUploads, ...projUploads, ...asmUploads};

function pendingJobs() {
  const pending = state.status?.assistant?.pending || {};
  return Object.values(pending).reduce((sum, n) => sum + (Number(n) || 0), 0);
}

/* --- bench modules, loaded on first use ---------------------------------
 * The camera, the IC tester and the battery tester are most of the hub's
 * code and are used only at the bench, so their files are fetched when
 * their screen first opens (or one of their controls, sheets or forms is
 * used), not on every start. Once loaded, their actions, sheets, forms and
 * uploads join the shell's tables; the service worker keeps the files for
 * offline use like any other. */

const BENCH = {
  camera: () => import('./camera.js').then((m) => ({m, actions: m.makeActions(), sheets: m.sheets, forms: m.forms, uploads: m.uploads})),
  tester: () => import('./tester.js').then((m) => ({m, actions: m.makeActions()})),
  battery: () => import('./battery.js').then((m) => ({m, actions: m.actions, sheets: m.sheets, forms: m.forms})),
};
// Names of the bench modules' actions, sheets, forms and uploads.
const BENCH_NAME = /^(cam|cs|rec2|tst|bat)-/;
const bench = {};
const benchLoading = {};
const benchFailed = {};

/** Add what a module brings without replacing the shell's own entries. */
function join(target, extra = {}) {
  for (const [name, fn] of Object.entries(extra)) if (!(name in target)) target[name] = fn;
}

function ensureBench(key) {
  if (bench[key]) return Promise.resolve(bench[key]);
  benchLoading[key] ||= BENCH[key]().then((parts) => {
    join(ACTIONS, parts.actions);
    join(SHEETS, parts.sheets);
    join(FORMS, parts.forms);
    join(UPLOADS, parts.uploads);
    bench[key] = parts.m;
    delete benchFailed[key];
    return parts.m;
  }, (error) => {
    delete benchLoading[key];
    benchFailed[key] = error.message || String(error);
    throw error;
  });
  return benchLoading[key];
}

const ensureAllBench = () => Promise.allSettled(Object.keys(BENCH).map(ensureBench));

/* --- data --------------------------------------------------------------- */

async function loadSnapshot() {
  try {
    const cached = JSON.parse(localStorage.getItem(SNAP_KEY) || 'null');
    if (cached?.parts) index(cached);
  } catch { /* a broken cache is just no cache */ }
  render();
  try {
    const snap = await getJson('/api/warsztat/snapshot');
    index(snap);
    state.offline = false;
    try { localStorage.setItem(SNAP_KEY, JSON.stringify(snap)); } catch { /* full storage */ }
  } catch (error) {
    state.offline = true;
    if (!state.snap) state.error = error.message;
  }
  render();
}

let statusSeen = '';

async function loadStatus() {
  const wasOffline = state.offline;
  try {
    state.status = await getJson('/api/hub/status');
    // Back after a break: the saved copy may be old, read it again.
    if (state.offline) { state.offline = false; loadSnapshot(); }
  } catch (error) {
    state.status = null;
    // No answer at all (not a refusal with a status code) = no connection.
    if (!error.status) state.offline = true;
  }
  // The 60-second check redraws nothing when nothing changed: a module's
  // screen (the tester mid-run, a battery chart) is not rebuilt for nothing.
  const seen = JSON.stringify([state.status, state.offline]);
  if (seen === statusSeen && wasOffline === state.offline) return;
  statusSeen = seen;
  // The item sheet offers the bench camera only when the module is known.
  if (String(state.sheet?.kind || '').startsWith('thing')) {
    document.getElementById('sheet').dataset.kind = '';
    renderSheet();
  }
  renderShell();
  if (currentRoute().name === 'module') renderView();
}

/* --- routing ------------------------------------------------------------ */

function currentRoute() {
  const hash = location.hash || '#/find';
  let m = hash.match(/^#\/part\/(\d+)/);
  if (m) return {name: 'part', id: Number(m[1]), nav: 'find'};
  m = hash.match(/^#\/unit\/([A-Za-z]\d+)/);
  if (m) return {name: 'unit', key: m[1].toUpperCase(), nav: 'find'};
  m = hash.match(/^#\/box\/(\d+)/);
  if (m) return {name: 'box', id: Number(m[1]), nav: 'boxes'};
  if (hash.startsWith('#/boxes')) return {name: 'boxes', nav: 'boxes'};
  if (hash.startsWith('#/sort')) return {name: 'sort', nav: 'boxes'};
  m = hash.match(/^#\/project\/(\d+)\/pick/);
  if (m) return {name: 'pick', id: Number(m[1]), nav: 'projects'};
  m = hash.match(/^#\/project\/(\d+)\/assembly/);
  if (m) return {name: 'assembly', id: Number(m[1]), nav: 'projects'};
  m = hash.match(/^#\/project\/(\d+)/);
  if (m) return {name: 'project', id: Number(m[1]), nav: 'projects'};
  if (hash.startsWith('#/projects')) return {name: 'projects', nav: 'projects'};
  if (hash.startsWith('#/shopping')) return {name: 'shopping', nav: 'projects'};
  m = hash.match(/^#\/module\/(\w+)(?:\/(.*))?/);
  if (m) return {name: 'module', key: m[1], sub: m[2] || '', nav: `module:${m[1]}`};
  m = hash.match(/^#\/settings(?:\/(\w+))?/);
  if (m) return {name: 'settings', group: m[1] || '', nav: 'settings'};
  if (hash.startsWith('#/welcome')) return {name: 'welcome', nav: 'settings'};
  if (hash.startsWith('#/assistant')) return {name: 'assistant', nav: 'assistant'};
  if (hash.startsWith('#/history')) return {name: 'history', nav: 'history', part: Number(hash.match(/^#\/history\/part\/(\d+)/)?.[1]) || null};
  if (hash.startsWith('#/recovery')) return {name: 'recovery', nav: 'recovery'};
  if (hash.startsWith('#/add/manual')) return {name: 'manual', nav: 'add_queue'};
  if (hash.startsWith('#/add/series')) return {name: 'series', nav: 'add_queue'};
  m = hash.match(/^#\/add\/item\/(\d+)/);
  if (m) return {name: 'add', item: Number(m[1]), nav: 'add_queue'};
  if (hash.startsWith('#/add')) return {name: 'add', nav: 'add_queue'};
  m = hash.match(/^#\/soon\/(\w+)/);
  if (m) return {name: 'soon', key: m[1], nav: m[1]};
  if (['', '#', '#/'].includes(hash) || /^#\/find(?:[/?]|$)/.test(hash)) return {name: 'find', nav: 'find'};
  // An address the hub does not know says so, instead of quietly showing Find.
  return {name: 'notfound', nav: ''};
}

/* --- shell -------------------------------------------------------------- */

function navLink(item, route) {
  const on = route.nav === item.key;
  const href = item.href || `#/soon/${item.key}`;
  const count = item.count?.();
  return `<a class="nav${on ? ' on' : ''}" href="${href}" data-tip="${esc(t(`nav.${item.key}`))}" ${on ? 'aria-current="page"' : ''}>
    ${icon(item.icon)}<span class="lbt">${esc(t(`nav.${item.key}`))}</span>
    <span class="short">${esc(t(`nav.short.${item.key}`))}</span>
    ${count != null ? `<span class="ct"${item.tip ? ` data-tip="${esc(t(item.tip, {n: count}))}"` : ''}>${esc(number(count))}</span>` : ''}</a>`;
}

function renderRail(route) {
  const modules = state.status?.modules || [];
  const bench = modules.map((m) => `<a class="nav${route.nav === `module:${m.key}` ? ' on' : ''}" href="#/module/${m.key}"${route.nav === `module:${m.key}` ? ' aria-current="page"' : ''} data-tip="${esc(t(`module.${m.key}`))}">
      ${icon(MODULE_ICON[m.key] || 'chip')}<span class="lbt">${esc(t(`module.${m.key}`))}</span>${m.due ? `<span class="ct">${esc(number(m.due))}</span>` : ''}
      <span class="short">${esc(t(`nav.short.${m.key}`))}</span>
      <span class="dot${m.online ? '' : ' off'}" role="img" aria-label="${esc(t(m.online ? 'module.online' : 'module.offline'))}" data-tip="${esc(t(m.online ? 'module.online' : 'module.offline'))}"></span></a>`).join('');
  const langs = LANGUAGES.map((code) => `<button data-act="lang" data-v="${code}" class="${code === language() ? 'on' : ''}" aria-pressed="${code === language()}" lang="${code}">${code.toUpperCase()}</button>`).join('');
  document.getElementById('rail').innerHTML = `
    <div class="row brandrow"><a class="brand" href="#/find" style="color:inherit;text-decoration:none"><span class="logo"></span><b translate="no">HobbyLab</b><span>${esc(t('brand.hub'))}</span></a>
      <button class="btn quiet icon railbtn" data-act="rail" data-tip="${esc(t('rail.toggle'))} [" aria-label="${esc(t('rail.toggle'))}" aria-pressed="${document.body.classList.contains('narrow')}">${icon('back')}</button></div>
    <div class="navh">${esc(t('nav.section.hub'))}</div>
    ${NAV.map((item) => navLink(item, route)).join('')}
    ${modules.length ? `<div class="navh">${esc(t('nav.section.bench'))}</div>${bench}` : ''}
    <div class="foot">
      <div class="prefs" role="group" aria-label="${esc(t('a11y.prefs'))}">${langs}
        <button data-act="theme" data-tip="${esc(t('theme.toggle'))}" aria-label="${esc(t('theme.toggle'))}">${icon('theme')}</button></div>
      <a class="nav" href="#/settings" data-tip="${esc(t('nav.settings'))}">${icon('gear')}<span class="lbt">${esc(t('nav.settings'))}</span><span class="short">${esc(t('nav.settings'))}</span></a>
    </div>`;
}

function renderTop() {
  const top = document.getElementById('top');
  const s = state.status;
  const pending = pendingJobs();
  const modules = s?.modules || [];
  const online = modules.filter((m) => m.online).length;
  const assistant = `<a class="sbi" href="#/assistant"><span class="st ${pending ? 'busy' : 'on'}"></span>
      <span class="k">${esc(t('top.assistant'))}</span>
      <span class="mut">${esc(pending ? t('top.assistant.ready', {n: pending}) : t('top.assistant.idle'))}</span></a>`;
  const bench = `<span class="sbi"><span class="st ${online ? 'on' : 'off'}"></span>
      <span class="k">${esc(t('top.bench'))}</span>
      <span class="mut">${esc(modules.length ? t('top.bench.online', {on: online, all: modules.length}) : t('top.bench.none'))}</span></span>`;
  // The search field is kept between renders, so typing is never interrupted.
  if (!top.querySelector('#q')) {
    top.innerHTML = `<label class="search">${icon('search')}
        <input id="q" type="search" autocomplete="off" spellcheck="false" enterkeyhint="search">
        <button class="clear" data-act="clear" hidden>${icon('close')}</button>
        <span class="kbd" aria-hidden="true">/</span></label>
      <div class="status" id="status"></div>
      <a class="btn addbtn" href="#/add">${icon('plus')}<span></span></a>`;
  }
  const input = top.querySelector('#q');
  input.placeholder = t('top.search');
  input.setAttribute('aria-label', t('a11y.search'));
  top.querySelector('.clear').setAttribute('aria-label', t('a11y.clear_search'));
  if (document.activeElement !== input) input.value = state.q;
  top.querySelector('.clear').hidden = !state.q;
  top.querySelector('.addbtn span').textContent = t('top.add');
  top.querySelector('#status').innerHTML = s ? assistant + bench : '';
}

function renderTabs(route) {
  const tab = (href, ic, label, on) => `<a class="tab${on ? ' on' : ''}" href="${href}"${on ? ' aria-current="page"' : ''}>${icon(ic)}<span>${esc(label)}</span></a>`;
  document.getElementById('tabs').innerHTML = `
    ${tab('#/find', 'search', t('nav.short.find'), route.nav === 'find')}
    ${tab('#/boxes', 'box', t('nav.short.boxes'), route.nav === 'boxes')}
    <a class="tab add${route.nav === 'add_queue' ? ' on' : ''}" href="#/add"${route.nav === 'add_queue' ? ' aria-current="page"' : ''}><span class="b">${icon('plus')}</span><em>${esc(t('nav.add'))}</em></a>
    ${tab('#/recovery', 'recycle', t('nav.recovery'), route.nav === 'recovery')}
    <button class="tab${['projects', 'assistant', 'history', 'settings'].includes(route.nav) || route.nav.startsWith('module:') ? ' on' : ''}" data-act="more-menu">${icon('more')}<span>${esc(t('nav.more'))}</span>${attention() ? `<i class="tabdot" role="img" aria-label="${esc(t('top.attention'))}"></i>` : ''}</button>`;
}

function renderShell() {
  const route = currentRoute();
  renderRail(route);
  renderTop();
  renderTabs(route);
  const banner = document.getElementById('offline');
  banner.hidden = !state.offline;
  document.body.classList.toggle('offline', state.offline);
  banner.textContent = t('state.offline');
  document.getElementById('skip').textContent = t('a11y.skip');
}

function soonView(key) {
  const item = NAV.find((n) => n.key === key);
  const old = item?.old || '/';
  return `<div class="card col" style="gap:16px;max-width:560px">
      <h1 class="h2">${esc(t('soon.title', {name: t(`nav.${key}`)}))}</h1>
      <p class="mut">${esc(t('soon.body'))}</p>
      <div><a class="btn pri" href="${esc(old)}">${esc(t('soon.open'))}</a></div></div>`;
}

function renderView() {
  const route = currentRoute();
  const view = document.getElementById('view');
  if (route.name !== 'module' || route.key !== 'camera') {
    if (view.dataset.cam != null) { bench.camera?.cameraLeave(); delete view.dataset.cam; }
  }
  if (route.name !== 'module') view.classList.remove('wide');
  if (route.name !== 'pick') pickLeave();
  if (route.name === 'part') {
    view.innerHTML = cardView(route.id);
    if (state.card?.id !== route.id && !state.cardError) openCard(route.id);
  } else if (route.name === 'unit') {
    view.innerHTML = unitView(route.key);
    loadUnit(route.key);
  } else if (route.name === 'box') {
    view.innerHTML = boxView(route.id);
  } else if (route.name === 'boxes') {
    view.innerHTML = boxesView();
  } else if (route.name === 'sort') {
    view.innerHTML = sortView();
  } else if (route.name === 'module') {
    view.classList.add('wide');
    const problem = moduleProblem(route.key, route.sub);
    if (problem) {
      if (view.dataset.cam != null) { bench.camera?.cameraLeave(); delete view.dataset.cam; }
      view.innerHTML = problem;
      return;
    }
    if (BENCH[route.key] && !bench[route.key]) {
      // First visit: the module's code comes now (a skeleton meanwhile).
      view.innerHTML = benchFailed[route.key]
        ? `<div class="empty">${esc(t('state.error', {msg: benchFailed[route.key]}))}</div>`
        : loading();
      if (!benchFailed[route.key]) ensureBench(route.key).then(() => render(), () => render());
      return;
    }
    if (route.key === 'camera') {
      // The camera module draws and updates its own screens (a full redraw
      // would reopen the live stream).
      view.dataset.cam = '1';
      bench.camera.cameraRender(view, route.sub);
      return;
    }
    if (route.key === 'tester') {
      view.innerHTML = bench.tester.testerScreen();
      return;
    }
    if (route.key === 'battery') {
      view.innerHTML = bench.battery.batteryScreen();
      return;
    }
    view.innerHTML = moduleProblem('none') || '';
    return;
  } else if (route.name === 'projects') {
    view.innerHTML = projectsView();
  } else if (route.name === 'pick') {
    view.innerHTML = pickView(route.id);
  } else if (route.name === 'assembly') {
    view.innerHTML = assemblyView(route.id);
  } else if (route.name === 'project') {
    view.innerHTML = projectView(route.id);
  } else if (route.name === 'shopping') {
    view.innerHTML = shoppingView();
  } else if (route.name === 'settings') {
    view.innerHTML = settingsView(route.group);
  } else if (route.name === 'welcome') {
    view.innerHTML = welcomeView();
  } else if (route.name === 'assistant') {
    view.innerHTML = assistantView();
  } else if (route.name === 'history') {
    if (hist.part !== route.part) { hist.part = route.part; hist.loaded = false; }
    view.innerHTML = historyView();
  } else if (route.name === 'recovery') {
    view.innerHTML = recoveryView();
  } else if (route.name === 'add') {
    view.innerHTML = addView();
  } else if (route.name === 'manual') {
    view.innerHTML = manualView();
  } else if (route.name === 'series') {
    view.innerHTML = seriesView();
  } else if (route.name === 'soon') {
    view.innerHTML = soonView(route.key);
  } else if (route.name === 'notfound') {
    view.innerHTML = `<div class="empty col" style="gap:12px;align-items:center;max-width:560px">
        <h3 class="h3">${esc(t('notfound.title'))}</h3>
        <span>${esc(t('notfound.body', {path: location.hash}))}</span>
        <a class="btn" href="#/find">${icon('search')}${esc(t('notfound.back'))}</a></div>`;
  } else {
    view.innerHTML = findView();
  }
}

/* --- names and states for assistive technology ---------------------------
 * Toggle groups (.seg, list buttons) are drawn by many modules; their
 * pressed state, the current tab and the fields that take names and codes
 * are set here for every redraw, so no module has to remember it. */

const CODE_FIELDS = 'input[name=name], input[name=mpn], input[name=manufacturer], input[name=package], input[name=code], input[name=slot], input[name=wanted], input[name=label], input.mono';
// Codes a page translator must leave alone: #126, P412, box codes, MPNs.
const CODES = '.chip.no, .chip.pt, .chip.bx:not(.loose), .mono, kbd';

function annotate(root = document) {
  for (const b of root.querySelectorAll('.seg > button:not([role=tab]), button.wl')) b.setAttribute('aria-pressed', String(b.classList.contains('on')));
  for (const a of root.querySelectorAll('.seg > a')) {
    if (a.classList.contains('on')) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
  for (const tab of root.querySelectorAll('[role=tab]')) {
    const on = tab.classList.contains('on');
    tab.setAttribute('aria-selected', String(on));
    tab.tabIndex = on ? 0 : -1;
  }
  for (const c of root.querySelectorAll(CODES)) c.translate = false;
  for (const f of root.querySelectorAll(CODE_FIELDS)) {
    if (!f.hasAttribute('autocomplete')) f.setAttribute('autocomplete', 'off');
    if (!f.hasAttribute('spellcheck')) f.spellcheck = false;
  }
}
// Modules that redraw a part of the screen on their own (the camera) are
// covered too: anything added to the page is annotated.
new MutationObserver((records) => {
  const roots = new Set(records.filter((r) => r.addedNodes.length).map((r) => r.target));
  for (const root of roots) if (root.isConnected && root.querySelectorAll) annotate(root);
}).observe(document.body, {childList: true, subtree: true});

/* --- focus ---------------------------------------------------------------
 * Every redraw rewrites the rail, tabs and view with innerHTML, which drops
 * the keyboard focus to <body>. Before a redraw the focused element is
 * described in words a fresh redraw can find again (id, data-act + data-v,
 * name, href, and which of the matches it was); after it the focus goes back. */

const FOCUS_ROOTS = '#rail, #top, #view, #sheet, #tabs, #toast';

function focusKey(el) {
  if (!el || el === document.body || !el.closest) return null;
  const root = el.closest(FOCUS_ROOTS);
  if (!root) return null;
  let sel;
  if (el.id) sel = `#${CSS.escape(el.id)}`;
  else if (el.dataset.act) sel = `[data-act="${CSS.escape(el.dataset.act)}"]${el.dataset.v != null ? `[data-v="${CSS.escape(el.dataset.v)}"]` : ''}`;
  else if (el.name) sel = `${el.tagName.toLowerCase()}[name="${CSS.escape(el.name)}"]`;
  else if (el.getAttribute('href')) sel = `a[href="${CSS.escape(el.getAttribute('href'))}"]`;
  else return null;
  const i = [...root.querySelectorAll(sel)].indexOf(el);
  let caret = null;
  try { if (typeof el.selectionStart === 'number') caret = [el.selectionStart, el.selectionEnd]; } catch { /* not a text field */ }
  return {root: root.id, sel, i: Math.max(0, i), caret};
}

/** Focus what `key` described; the first focusable match from its place on
 * (a part row's click area is not focusable, its quick-look button is). */
function focusTo(key) {
  if (!key) return false;
  const all = [...(document.getElementById(key.root)?.querySelectorAll(key.sel) || [])];
  for (const el of [...all.slice(key.i), ...all.slice(0, key.i)]) {
    if (el.hidden || el.closest('[inert]')) continue;
    el.focus({preventScroll: true});
    if (document.activeElement !== el) continue;
    if (key.caret) { try { el.setSelectionRange(...key.caret); } catch { /* not a text field */ } }
    return true;
  }
  return false;
}

const coarsePointer = () => Boolean(window.matchMedia?.('(pointer: coarse)').matches);
// The element that opened each kind of sheet, to return to when it closes.
const openers = {};
let lastOpener = null;
// The page (address without its ?query: Find keeps its filters there).
const pageOf = () => location.hash.split('?')[0];
let renderedHash = pageOf();

/** First focus in a freshly shown sheet: a field on a desk when the sheet
 * is for typing (its first control is a text field); otherwise the sheet
 * itself, so a phone keyboard does not jump up over it. */
function focusSheet(box, kind) {
  const first = box.querySelector('input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=file]):not([type=range]), textarea, select');
  const typing = first && first.tagName !== 'SELECT' && kind !== 'part-peek' && kind !== 'part-photos';
  if (typing && !coarsePointer()) first.focus();
  else box.focus({preventScroll: true});
}

let sheetLeave = 0;

/** Close the sheet: the scrim fades and the sheet slides away, then it is
 * emptied. Its state is already gone, so a new sheet may open meanwhile. */
function closeSheet(host) {
  host.dataset.kind = '';
  document.getElementById('app').inert = false;
  if (host.hidden || sheetLeave) return;
  const done = () => {
    clearTimeout(sheetLeave);
    sheetLeave = 0;
    host.classList.remove('leaving', 'enter');
    host.hidden = true;
    host.innerHTML = '';
  };
  if (reducedMotion() || !host.querySelector('.sheet')) { done(); return; }
  host.classList.remove('enter');
  host.classList.add('leaving');
  host.querySelector('.sheet').addEventListener('animationend', done, {once: true});
  sheetLeave = setTimeout(done, 260); // in case no animation ran
}

function renderSheet() {
  const host = document.getElementById('sheet');
  // The part pop-up stays under other sheets: a sheet opened from it (edit
  // fields, quantity…) returns to it when closed.
  // Everything the card view reads goes into the pop-up's key, or a tap on
  // "Exact / About / There are some" or on a thumbnail would not redraw it.
  const sheet = state.sheet || (state.peek ? {
    kind: 'part-peek', id: state.peek, card: state.card, qKind: state.qKind, photo: state.photo,
    err: state.cardError, plan: planFor(state.peek), units: unitsKey(), params: state.paramsOpen, side: sideKey(),
  } : null);
  const make = sheet && SHEETS[sheet.kind];
  if (sheet && !make && BENCH_NAME.test(sheet.kind)) {
    // A sheet of a bench module not loaded yet: shown once its code is here.
    ensureAllBench().then(() => render());
    return null;
  }
  if (!make || !state.snap) {
    // Closed: the focus goes back to what opened it.
    const was = host.dataset.sk;
    host.dataset.sk = '';
    closeSheet(host);
    return was ? {focus: openers[was]} : null;
  }
  // Re-render only when the sheet changes, so typing in it is not lost.
  const key = JSON.stringify(sheet);
  if (host.dataset.kind === key) return null;
  // Opening (or reopening while the old one still slides out) animates in;
  // a redraw of an open sheet does not.
  const opening = host.hidden || Boolean(sheetLeave);
  if (sheetLeave) { clearTimeout(sheetLeave); sheetLeave = 0; host.classList.remove('leaving'); }
  host.dataset.kind = key;
  const prevKind = opening ? '' : host.dataset.sk;
  const sameKind = host.dataset.sk === sheet.kind;
  host.dataset.sk = sheet.kind;
  // Who opened this sheet: the pressed control; a sheet that replaced
  // another (its opener is gone with it) inherits the first one's.
  let after = null;
  if (!sameKind) {
    if (prevKind && sheet.kind === 'part-peek') after = {focus: openers[prevKind], box: true};
    else {
      openers[sheet.kind] = prevKind && prevKind !== 'part-peek' && lastOpener?.root === 'sheet' ? openers[prevKind] : lastOpener;
      after = {first: true};
    }
  }
  const inner = `<div class="hd"></div>
      <button class="btn quiet icon x" data-act="sheet-close" aria-label="${esc(t('common.close'))}">${icon('close')}</button>
      ${make(sheet)}`;
  const box = !opening && host.querySelector('.sheet');
  if (box) {
    // A redraw of an open sheet swaps only its content: a running entrance
    // goes on, and the same sheet keeps its reading position.
    const scroll = sameKind ? box.scrollTop : 0;
    box.innerHTML = inner;
    box.scrollTop = scroll;
  } else {
    host.innerHTML = `<div class="scrim" data-act="sheet-close"></div>
      <div class="sheet" role="dialog" aria-modal="true" tabindex="-1">${inner}</div>`;
  }
  host.hidden = false;
  // A real modal: the page behind cannot be reached by Tab or a screen
  // reader while the sheet is open, and the sheet is named by its heading.
  document.getElementById('app').inert = true;
  const sheetBox = host.querySelector('.sheet');
  const heading = sheetBox.querySelector('h1, h2, h3, .h1, .h2, .h3');
  if (heading) {
    heading.id ||= 'sheet-title';
    sheetBox.setAttribute('aria-labelledby', heading.id);
  } else sheetBox.removeAttribute('aria-labelledby');
  if (opening) {
    host.classList.add('enter');
    clearTimeout(host._enter);
    host._enter = setTimeout(() => host.classList.remove('enter'), 400);
  }
  if (after?.first) {
    // The part pop-up opens at its top ("Where it is"), not scrolled to the
    // quantity field with the phone keyboard up.
    focusSheet(sheetBox, sheet.kind);
    return {done: true};
  }
  return after;
}

function render() {
  hideTip();
  // The filters sheet redraws whenever a filter changes under it.
  if (state.sheet?.kind === 'find-filters') state.sheet.k = filterKey();
  const active = document.activeElement;
  const keep = focusKey(active);
  const prev = fxBefore();
  renderShell();
  renderView();
  const sheetFocus = renderSheet();
  fxAfter(prev);
  if (currentRoute().name === 'find' && state.snap) syncFindUrl();
  // Focus: a sheet that opened or closed decides; otherwise the element that
  // had it, when the redraw replaced it (not after moving to another page).
  if (sheetFocus?.done) { /* focused inside the new sheet */ }
  else if (sheetFocus && 'focus' in sheetFocus) {
    if (!focusTo(sheetFocus.focus) && sheetFocus.box) document.querySelector('#sheet .sheet')?.focus({preventScroll: true});
  } else if (keep && !(active.isConnected && document.activeElement === active)
    && !(keep.root === 'view' && renderedHash !== pageOf())) {
    focusTo(keep);
  }
  renderedHash = pageOf();
}
hooks.render = render;
hooks.reload = loadSnapshot;
hooks.refreshStatus = loadStatus;
camHook.redrawSheet = () => renderSheet();

/* --- events ------------------------------------------------------------- */

function toggleRail() {
  const narrow = !document.body.classList.contains('narrow');
  document.body.classList.toggle('narrow', narrow);
  localStorage.setItem(RAIL_KEY, narrow ? 'narrow' : 'wide');
  renderRail(currentRoute());
}

const systemLight = window.matchMedia?.('(prefers-color-scheme: light)');

function applyTheme(choice) {
  // "system" follows the device, and keeps following it (mock-up 30).
  const theme = choice === 'system' ? (systemLight?.matches ? 'light' : 'dark') : choice;
  document.body.classList.toggle('light', theme === 'light');
  document.querySelector('meta[name="theme-color"]').content = theme === 'light' ? '#F3F1EC' : '#262420';
}

const ACTIONS = {
  ...findActions,
  ...cardActions,
  ...unitActions,
  ...labelActions(() => state.card && openCard(state.card.id, true)),
  ...pickActions(),
  ...makeActions({cardBoxChosen, manualBoxChosen, recoveryBoxChosen}),
  ...recActions(),
  ...wizActions(),
  ...setActions(),
  ...projActions(),
  ...modActions(),
  ...liveActions(),
  ...addActions(),
  ...thingActions(),
  ...vfActions(),
  ...pcamActions(),
  ...asmActions(),
  ...welcomeActions,
  ...seriesActions(),
  'find-add-manual': () => { prefillManual(state.q.trim()); location.hash = '#/add/manual'; return false; },
  clear: () => { state.q = ''; state.shown = PAGE; document.getElementById('q').value = ''; },
  theme: () => {
    const next = document.body.classList.contains('light') ? 'dark' : 'light';
    localStorage.setItem(THEME_KEY, next);
    applyTheme(next);
    return false;
  },
  lang: async (v) => {
    await setLanguage(v, true);
    document.getElementById('sheet').dataset.kind = '';
  },
  back: (v, el, event) => {
    if (history.length > 1) { event.preventDefault(); history.back(); }
    return false;
  },
  'sheet-close': () => { if (state.sheet) state.sheet = null; else state.peek = null; },
  rail: () => { toggleRail(); return false; },
  // A hash link would change the page: the skip link moves the focus only.
  skip: (v, el, event) => { event.preventDefault(); document.getElementById('view').focus(); return false; },
  'more-menu': () => { state.sheet = {kind: 'more'}; },
  'toast-close': () => { hideToast(); return false; },
  // "Undo" in a toast: the whole operation (one request) goes back through the history.
  'undo-batch': async (v) => {
    hideToast();
    const out = await guarded(() => send('POST', `/api/history/${encodeURIComponent(v)}/undo`), t('toast.undone'));
    if (!out) return;
    for (const id of out.parts || []) flashAfterRender(`p${id}`);
    flashAfterRender('qty');
    flashAfterRender('where');
    await loadSnapshot();
    if (state.card) await openCard(state.card.id, true);
  },
};

document.addEventListener('click', async (event) => {
  const el = event.target.closest('[data-act]');
  if (!el) return;
  let action = ACTIONS[el.dataset.act];
  if (!action && BENCH_NAME.test(el.dataset.act)) {
    // A control of a bench module not loaded yet: load it, then act.
    if (el.tagName === 'BUTTON') event.preventDefault();
    await ensureAllBench();
    action = ACTIONS[el.dataset.act];
  }
  if (!action) return;
  if (el.tagName === 'BUTTON') event.preventDefault();
  pressed.el = el;
  // A sheet this opens returns the focus here when it closes.
  if (!el.closest('.scrim')) lastOpener = focusKey(el);
  let result;
  // Called at once (not in a later tick): some actions call preventDefault().
  try { result = await action(el.dataset.v, el, event); } finally { if (pressed.el === el) pressed.el = null; }
  if (result === false) return;
  render();
});

document.addEventListener('submit', async (event) => {
  const form = event.target.closest('[data-form]');
  if (!form) return;
  event.preventDefault();
  if (!FORMS[form.dataset.form] && BENCH_NAME.test(form.dataset.form)) await ensureAllBench();
  const handler = FORMS[form.dataset.form];
  if (!handler) return;
  pressed.el = event.submitter || form.querySelector('[type=submit], button:not([type])');
  // The pressed button's name and value go with the form ("Save" vs "Save and approve").
  let data;
  try { data = new FormData(form, event.submitter || undefined); } catch { data = new FormData(form); }
  try { await handler(data, state.sheet, event); } finally { pressed.el = null; }
  render();
});

document.addEventListener('change', async (event) => {
  if (event.target.matches?.('select[data-box-section]')) {
    await onBoxSection(Number(event.target.dataset.boxSection), event.target.value);
    render();
    return;
  }
  if (event.target.matches?.('select[data-sort]')) {
    state.sort = event.target.value;
    state.sortSet = true;
    render();
    return;
  }
  if (event.target.matches?.('select[data-pkg]')) {
    onPackage(event.target.value);
    render();
    return;
  }
  if (['category', 'section'].includes(event.target.name) && event.target.closest('form[data-form="manual"]')) {
    manualCategoryChanged(event.target.name);
    render();
    return;
  }
  if (onUnitInput(event) || bench.battery?.onBatteryInput(event)) return;
  const el = event.target.closest('[data-upload]');
  if (!el || !el.files?.length) return;
  if (!UPLOADS[el.dataset.upload] && BENCH_NAME.test(el.dataset.upload)) await ensureAllBench();
  const handler = UPLOADS[el.dataset.upload];
  if (!handler) return;
  // Most inputs take one file; hlbb's takes the whole list (third argument).
  await handler(el.files[0], el, el.files);
  el.value = '';
  render();
});

document.addEventListener('input', (event) => {
  const el = event.target;
  if (bench.battery?.onBatteryInput(event)) return;
  const labelForm = el.closest?.('form[data-form="label"]');
  if (labelForm) {
    onLabelInput(labelForm);
    return;
  }
  if (el.dataset.filter === 'pick') {
    // The box picker filters in place: no redraw, the field keeps its focus.
    const tokens = fold(el.value).split(/\s+/).filter(Boolean);
    for (const row of document.querySelectorAll('#sheet .pick')) {
      row.hidden = !tokens.every((tok) => row.dataset.hay.includes(tok));
    }
    return;
  }
  if (el.id === 'what') {
    onWhatInput(el.value);
    return;
  }
  if (el.id === 'hist-find') {
    onHistFind(el.value);
    return;
  }
  if (el.id === 'order-find') {
    onOrderFind(el.value);
    return;
  }
  if (el.id === 'merge-find') {
    onMergeFind(el.value);
    return;
  }
  if (el.id === 'inside-find') {
    onInsideFind(el.value);
    return;
  }
  if (el.id === 'box-find') {
    onBoxFind(el.value, el.dataset.box);
    return;
  }
  if (el.id === 'series-text') {
    onSeriesInput(el.value);
    return;
  }
  if (el.id !== 'q') return;
  state.q = el.value;
  state.shown = PAGE;
  const route = currentRoute().name;
  if (route !== 'find' && route !== 'sort') location.hash = '#/find';
  else render();
});

document.addEventListener('keydown', (event) => {
  const input = document.getElementById('q');
  if (currentRoute().name === 'assembly' && assemblyKey(event)) {
    render();
    return;
  }
  if (event.key === 'Enter' && event.target.id === 'what') {
    // Enter in "What is it?" asks the suppliers; it must not add the part.
    event.preventDefault();
    ACTIONS['manual-search']();
    return;
  }
  // Tabs (Find: results / categories / boxes): arrow keys move between them.
  if ((event.key === 'ArrowRight' || event.key === 'ArrowLeft') && event.target.matches?.('[role=tab]')) {
    const tabs = [...event.target.closest('[role=tablist]').querySelectorAll('[role=tab]')];
    const to = tabs[(tabs.indexOf(event.target) + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length];
    event.preventDefault();
    to.focus();
    to.click();
    return;
  }
  // Tab goes round inside an open sheet (the page behind is inert, but
  // without this the focus would leave for the browser's own bar).
  if (event.key === 'Tab' && !document.getElementById('sheet').hidden) {
    const box = document.querySelector('#sheet .sheet');
    const all = [...(box?.querySelectorAll('a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])') || [])]
      .filter((el) => !el.disabled && !el.hidden && el.getClientRects().length);
    if (all.length) {
      const at = all.indexOf(document.activeElement);
      const to = event.shiftKey ? (at <= 0 ? all.at(-1) : null) : (at === -1 || at === all.length - 1 ? all[0] : null);
      if (to) { event.preventDefault(); to.focus(); }
    }
    return;
  }
  // Escape closes the top sheet, then the part pop-up under it.
  if (event.key === 'Escape' && (state.sheet || state.peek)) {
    if (state.sheet) state.sheet = null; else state.peek = null;
    render();
    return;
  }
  if (event.key === '[' && !event.target.closest('input, textarea, select') && currentRoute().key !== 'camera') {
    toggleRail();
    return;
  }
  if (event.key === '/' && currentRoute().key !== 'camera' && document.activeElement !== input && !event.target.closest('input, textarea, select')) {
    event.preventDefault();
    input?.focus();
  }
});

/* A bottom sheet on a phone closes by dragging it down — from the handle, or
 * from anywhere while its content is scrolled to the top. Below the
 * threshold it springs back. */
const drag = {y0: 0, dy: 0, t0: 0, box: null};
document.addEventListener('touchstart', (event) => {
  const box = event.target.closest?.('#sheet .sheet');
  if (!box || event.touches.length !== 1 || !window.matchMedia('(max-width:700px)').matches) return;
  if (event.target.closest('input, textarea, select, .vf-body, [data-nodrag]')) return;
  if (!event.target.closest('.hd') && box.scrollTop > 0) return;
  Object.assign(drag, {y0: event.touches[0].clientY, dy: 0, t0: Date.now(), box});
}, {passive: true});
document.addEventListener('touchmove', (event) => {
  if (!drag.box) return;
  drag.dy = event.touches[0].clientY - drag.y0;
  if (drag.dy <= 0) { drag.box.style.transform = ''; return; }
  if (drag.box.scrollTop > 0) { drag.box = null; return; }
  event.preventDefault();
  drag.box.classList.add('dragging');
  drag.box.style.transform = `translateY(${drag.dy}px)`;
}, {passive: false});
document.addEventListener('touchend', () => {
  const box = drag.box;
  if (!box) return;
  drag.box = null;
  box.classList.remove('dragging');
  const speed = drag.dy / Math.max(1, Date.now() - drag.t0);
  if (drag.dy > 110 || (drag.dy > 40 && speed > 0.6)) {
    ACTIONS['sheet-close']();
    render();
    return;
  }
  if (drag.dy > 0) {
    box.style.transition = 'transform var(--dur) var(--ease-out)';
    box.style.transform = '';
    setTimeout(() => { box.style.transition = ''; }, 260);
  }
});

window.addEventListener('hashchange', () => {
  readFindUrl();
  state.sheet = null;
  state.peek = null;
  // A card is read fresh each time it opens: the assistant or another device
  // may have changed the part since.
  if (currentRoute().name === 'part') { state.card = null; state.cardError = ''; }
  if (currentRoute().name === 'add') loadAdd();
  if (currentRoute().name === 'unit') loadUnit(currentRoute().key, true);
  // #/add/item/123 opens that item's sheet (a link from the camera module).
  if (currentRoute().item) openThing(currentRoute().item);
  if (currentRoute().name === 'recovery') loadRecovery();
  // A module whose code could not be fetched is tried again on the next visit.
  if (currentRoute().name === 'module') delete benchFailed[currentRoute().key];
  // A bench module opened before is read again; a first visit loads it
  // (its screen then asks for its state by itself).
  if (currentRoute().name === 'module' && currentRoute().key === 'tester') bench.tester?.loadTester();
  if (currentRoute().name === 'module' && currentRoute().key === 'battery') bench.battery?.loadBattery();
  if (currentRoute().name === 'settings') loadSettings();
  if (currentRoute().name === 'projects') loadProjects();
  if (currentRoute().name === 'project') loadProject(currentRoute().id);
  if (currentRoute().name === 'assembly') loadAssembly(currentRoute().id);
  if (currentRoute().name === 'shopping') loadShopping();
  if (currentRoute().name === 'assistant') loadJobs();
  // #/history/part/123: only that part's changes (the link on its card).
  if (currentRoute().name === 'history') { hist.part = currentRoute().part; hist.loaded = false; loadHistory(); }
  // A short cross-fade of the content (View Transitions, where available).
  viewTransition(() => { window.scrollTo(0, 0); render(); });
});

/* --- start -------------------------------------------------------------- */

applyTheme(localStorage.getItem(THEME_KEY) || 'dark');
systemLight?.addEventListener?.('change', () => { if (localStorage.getItem(THEME_KEY) === 'system') applyTheme('system'); });
document.body.classList.toggle('bigtext', localStorage.getItem('hub-text') === 'big');
document.body.classList.toggle('benchmode', localStorage.getItem('hub-bench') === 'on');
document.body.classList.toggle('narrow', localStorage.getItem(RAIL_KEY) === 'narrow');
await setLanguage(chosenLanguage());
readFindUrl();
// A photo or text shared from another app (Android share target) lands on Add.
handleShare((text) => openTextSheet(text));
loadSnapshot();
loadStatus();
if (currentRoute().item) openThing(currentRoute().item);
registerWorker();
initTips();
setInterval(loadStatus, 60_000);
// The connection as the device sees it: the banner shows at once, and the
// hub is asked again as soon as the network is back.
window.addEventListener('offline', () => { state.offline = true; renderShell(); });
window.addEventListener('online', () => loadStatus());

// For the browser tests and for the console.
window.hub = {state, t, languageName, openCard};
