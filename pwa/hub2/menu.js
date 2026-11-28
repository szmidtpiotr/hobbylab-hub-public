/* The "⋯ More" menu: one component for every screen (stage 3B, docs/przyciski-hub2.md).
 *
 * A screen draws a trigger with `menuTrigger(name, v, opts)` and registers the
 * menu's content once, at load:
 *
 *   MENUS['card-more'] = (v) => ({title: t('menu.more_part'), items: [
 *     {act: 'part-measure', v, label: t('card.measure'), icon: 'bolt'},
 *     {href: '#/history/part/126', label: t('card.history'), icon: 'clock'},
 *     {sep: true, act: 'delete-ask', label: t('card.delete'), icon: 'trash', danger: true, arm: 'tap'},
 *   ]});
 *
 * The open menu lives in `#menu` (outside #view and #sheet), so redrawing a view
 * or a sheet does not destroy it. `state.menu` = {name, v, anchor: {act, v, i},
 * focus, kbd, fresh}; `anchor` finds the trigger again after every redraw (same
 * data-act, data-v and which of the matches it was, like the second-tap
 * mechanism of core.js). hub.js calls renderMenu() at the end of render().
 * Items are plain `data-act` controls: hub.js's click dispatcher runs them; a link
 * item with `blank: true` opens in a new tab.
 */

import {disarm, esc, hooks, icon, rearm, state} from './core.js';
import {t} from './i18n.js';

/** name -> (v) => ({title, items}). Items: {act, v, label, icon, href, download, danger,
 * arm: 'tap'|'word', sep: true, note: 'text', hidden: bool, checked: bool (a switch item)}. */
export const MENUS = {};

const OPEN = 'menu-open';
const isPhone = () => Boolean(window.matchMedia?.('(max-width:700px)').matches);
const host = () => document.getElementById('menu');

/* --- content ----------------------------------------------------------------- */

/** The resolved menu: items with `hidden` dropped, separators that lead nowhere dropped. */
function resolve(name, v) {
  const make = MENUS[name];
  if (!make) return null;
  const menu = make(v) || {};
  const items = (menu.items || []).filter((it) => it && !it.hidden);
  return {title: menu.title || t('nav.more'), items};
}

const isAction = (it) => Boolean(it.label && (it.act || it.href));

/** The v of a trigger: the menu's name, and after a colon its parameter. */
const fullV = (name, v) => (v == null || v === '' ? name : `${name}:${v}`);
const split = (value) => {
  const at = String(value).indexOf(':');
  return at < 0 ? [String(value), ''] : [String(value).slice(0, at), String(value).slice(at + 1)];
};

const triggerId = (name, v) => `mt-${fullV(name, v)}`.replace(/[^\w-]/g, '_');

/** The markup a screen puts where "⋯" belongs. Returns:
 *  - '' when the menu has nothing to show (an empty menu draws no trigger);
 *  - the one item as a plain button (or link) when the menu would hold exactly one
 *    item that is not dangerous — a menu of one is a pointless extra tap;
 *  - otherwise the trigger button.
 * opts: label (a quiet text button instead of the icon), icon (icon of that
 * button, or the icon-only trigger's glyph; default 'more'), tip (aria-label and
 * data-tip of an icon-only trigger; default the menu's title), plain (a menu of
 * one item is drawn as a quiet text button, with the item's icon, not as an icon). */
export function menuTrigger(name, v, {label = '', icon: glyph = '', tip = '', plain = false, cls = ''} = {}) {
  const menu = resolve(name, v);
  const actions = menu ? menu.items.filter(isAction) : [];
  if (!actions.length) return '';
  if (actions.length === 1 && !actions[0].danger) return directButton(actions[0], {glyph, label, plain});
  const id = triggerId(name, v);
  const popup = `data-act="${OPEN}" data-v="${esc(fullV(name, v))}" aria-haspopup="menu" aria-expanded="false" aria-controls="menu-pop"`;
  if (label) {
    return `<button type="button" class="btn" id="${esc(id)}" ${popup}>${glyph ? icon(glyph) : ''}<span>${esc(label)}</span></button>`;
  }
  const text = esc(tip || menu.title);
  return `<button type="button" class="btn icon more${cls ? ` ${esc(cls)}` : ''}" id="${esc(id)}" ${popup} aria-label="${text}" data-tip="${text}">${icon(glyph || 'more')}</button>`;
}

/** One menu item drawn as a button of its own (the "menu of one" case). With a
 * label it is a quiet text button named after the item; without, an icon button. */
function directButton(it, {glyph, label, plain: asText = false}) {
  const arm = it.arm ? ` data-arm="${esc(it.arm)}"` : '';
  const data = `${it.act ? ` data-act="${esc(it.act)}"` : ''}${it.v != null ? ` data-v="${esc(it.v)}"` : ''}${arm}`;
  const ic = it.icon || glyph;
  const text = esc(it.label);
  const flat = Boolean(label || asText || !ic);
  const body = flat ? `${ic ? icon(ic) : ''}<span>${text}</span>` : icon(ic);
  const cls = flat ? 'btn' : 'btn icon';
  const tip = flat ? '' : ` aria-label="${text}" data-tip="${text}"`;
  if (it.href) return `<a class="${cls}" href="${esc(it.href)}"${it.blank ? ' target="_blank" rel="noopener"' : ''}${data}${tip}>${body}</a>`;
  return `<button type="button" class="${cls}"${data}${tip}>${body}</button>`;
}

function itemHtml(it) {
  if (it.sep && !isAction(it) && !it.note) return '<div class="menu-sep" role="separator"></div>';
  const sep = it.sep ? '<div class="menu-sep" role="separator"></div>' : '';
  if (it.note && !isAction(it)) return `${sep}<div class="menu-note">${esc(it.note)}</div>`;
  const cls = `menu-item${it.danger ? ' danger' : ''}`;
  // A switch item (`checked` true/false): a check mark in front when on, an empty
  // place of the same width when off; the label never changes.
  const toggle = typeof it.checked === 'boolean';
  const lead = toggle ? (it.checked ? icon('check') : '<span class="ic" aria-hidden="true"></span>') : it.icon ? icon(it.icon) : '';
  const inner = `${lead}<span>${esc(it.label)}</span>`;
  const role = toggle ? `role="menuitemcheckbox" aria-checked="${it.checked ? 'true' : 'false'}"` : 'role="menuitem"';
  const arm = it.arm ? ` data-arm="${esc(it.arm)}"` : '';
  const data = it.act ? ` data-act="${esc(it.act)}"${it.v != null ? ` data-v="${esc(it.v)}"` : ''}${arm}` : '';
  if (it.href) {
    // A link closes the menu by its own action when the item names none.
    const blank = it.blank ? ' target="_blank" rel="noopener"' : '';
    const save = it.download ? ` download="${esc(it.download)}"` : '';
    return `${sep}<a class="${cls}" ${role} tabindex="-1" href="${esc(it.href)}"${blank}${save}${it.act ? data : ' data-act="menu-close"'}>${inner}</a>`;
  }
  if (!it.act) return `${sep}<button type="button" class="${cls}" ${role} tabindex="-1" aria-disabled="true">${inner}</button>`;
  return `${sep}<button type="button" class="${cls}" ${role} tabindex="-1"${data}>${inner}</button>`;
}

/* --- finding things ----------------------------------------------------------- */

const triggers = () => [...document.querySelectorAll(`[data-act="${OPEN}"]`)];
const items = () => [...(host()?.querySelectorAll('.menu-item') || [])];

/** The trigger an anchor points at now (same data-act, data-v and occurrence), or
 * null. Usually a "⋯" trigger; a control with an action of its own may open a
 * menu too (the part card's "Asystent" when the chat cannot work): its anchor
 * names that action, and the control carries `data-menu-anchor`. */
function anchorEl(menu = state.menu) {
  if (!menu) return null;
  const act = menu.anchor.act || OPEN;
  const all = [...document.querySelectorAll(`[data-act="${act}"]`)].filter((el) => el.dataset.v === menu.anchor.v);
  return all[menu.anchor.i] || null;
}

/** The trigger of the open menu: the dispatcher's focus bookkeeping uses it. */
export const menuAnchor = () => anchorEl();

/* --- drawing ------------------------------------------------------------------ */

let drawn = 0; // when the menu was last drawn (a scroll right after is the redraw's own)
let lastHtml = ''; // what #menu holds, so an unchanged menu is not rewritten
let lastAnchor = null; // {menu, page}: where focus returns after the menu closes

/** aria-haspopup / -controls on every trigger; -expanded only on the open one. */
function syncTriggers() {
  const open = anchorEl();
  for (const el of triggers()) {
    el.setAttribute('aria-haspopup', 'menu');
    el.setAttribute('aria-controls', 'menu-pop');
    el.setAttribute('aria-expanded', String(el === open));
  }
  // Controls that open a menu only sometimes keep their own aria-haspopup.
  for (const el of document.querySelectorAll('[data-menu-anchor]')) el.setAttribute('aria-expanded', String(el === open));
}

function place(pop, trigger) {
  if (isPhone()) return; // CSS: a sheet from the bottom
  const a = trigger.getBoundingClientRect();
  const w = pop.offsetWidth;
  const h = pop.offsetHeight;
  const pad = 8;
  let top = a.bottom + 4;
  if (top + h > innerHeight - pad && a.top - 4 - h >= pad) top = a.top - 4 - h;
  top = Math.max(pad, Math.min(top, innerHeight - pad - h));
  const left = Math.max(pad, Math.min(a.right - w, innerWidth - pad - w));
  pop.style.top = `${top}px`;
  pop.style.left = `${left}px`;
}

function hide(back) {
  const el = host();
  if (!el || el.hidden) return;
  // Focus was inside the menu (or lost with it): back to the trigger, when the
  // page is the same and nothing else (a sheet the item opened) took the focus.
  const lost = el.contains(document.activeElement) || document.activeElement === document.body;
  el.hidden = true;
  el.innerHTML = '';
  if (back && lost && lastAnchor && lastAnchor.page === location.hash) {
    const trigger = anchorEl(lastAnchor.menu);
    if (trigger && !trigger.closest('[inert], [hidden]')) trigger.focus({preventScroll: true});
  }
}

/** Draw (or hide) the menu for `state.menu`; sync the triggers' aria. Called by
 * hub.js at the end of every render(). */
export function renderMenu() {
  const el = host();
  if (!el) return;
  const open = state.menu;
  const trigger = open && anchorEl(open);
  const menu = trigger && resolve(open.name, open.v);
  if (!open || !trigger || !menu || !menu.items.some(isAction)) {
    const shown = !el.hidden;
    state.menu = null;
    if (shown) {
      // Closed by an item, the scrim or a redraw. When the trigger is gone, no focus moves.
      disarm();
      hide(open ? Boolean(trigger) : true);
    }
    lastHtml = '';
    syncTriggers();
    return;
  }
  const inside = el.contains(document.activeElement);
  const fresh = Boolean(open.fresh);
  lastAnchor = {menu: {...open, anchor: {...open.anchor}}, page: location.hash};
  const html = `<div class="menuscrim" data-act="menu-close"></div>
    <div class="menu" role="menu" id="menu-pop" tabindex="-1"${trigger.id ? ` aria-labelledby="${esc(trigger.id)}"` : ` aria-label="${esc(menu.title)}"`}>
      <span class="menu-title" aria-hidden="true">${esc(menu.title)}</span>
      ${menu.items.map(itemHtml).join('')}
      <span class="vh" aria-live="polite" id="menu-live"></span></div>`;
  const write = el.hidden || fresh || html !== lastHtml;
  if (write) {
    el.hidden = false;
    el.innerHTML = html;
    lastHtml = html;
    drawn = Date.now();
  }
  place(el.querySelector('.menu'), trigger);
  syncTriggers();
  if (!write) return; // nothing changed: focus, scroll and the armed look stay as they are
  rearm(); // a second-tap item armed before this redraw looks armed again
  const pop = el.querySelector('.menu');
  const list = items();
  if (fresh) {
    open.fresh = false;
    if (open.kbd && list.length) {
      const at = open.focus === 'last' ? list.length - 1 : Math.min(Number(open.focus) || 0, list.length - 1);
      open.focus = at;
      list[at].focus({preventScroll: true});
    } else {
      open.focus = -1;
      pop.focus({preventScroll: true});
    }
  } else if (inside && list.length) {
    const at = Math.max(0, Math.min(Number(open.focus) || 0, list.length - 1));
    list[at].focus({preventScroll: true});
  }
}

/** Close the menu now, without a full redraw of the page. `back` = give the
 * focus back to the trigger. */
export function closeMenu(back = true) {
  if (!state.menu) return;
  state.menu = null;
  disarm();
  hide(back);
  syncTriggers();
}

/** Open the menu of a trigger element (or the first/last item by keyboard). */
function openFrom(el, {kbd = false, focus = 0} = {}) {
  const value = el.dataset.v;
  const [name, v] = split(value);
  if (!MENUS[name]) return false;
  const i = Math.max(0, triggers().filter((x) => x.dataset.v === value).indexOf(el));
  state.menu = {name, v, anchor: {act: OPEN, v: value, i}, focus, kbd, fresh: true};
  return true;
}

/* --- actions (joined into hub.js's table) ---------------------------------------- */

export const actions = {
  [OPEN]: (value, el, event) => {
    const same = state.menu && state.menu.anchor.v === value && anchorEl() === el;
    if (same) { closeMenu(); return false; }
    // detail 0 = the click came from the keyboard (Enter, Space) or a script.
    openFrom(el, {kbd: !event || event.detail === 0, focus: 0});
    return undefined; // the dispatcher redraws, and the redraw draws the menu
  },
  'menu-close': () => {
    disarm();
    state.menu = null; // the dispatcher redraws; renderMenu hides it and returns the focus
  },
};

/* --- keyboard ---------------------------------------------------------------------- */

function move(to) {
  const list = items();
  if (!list.length) return;
  const at = ((to % list.length) + list.length) % list.length;
  if (state.menu) state.menu.focus = at;
  list[at].focus({preventScroll: true});
}

const currentIndex = () => items().indexOf(document.activeElement);

// Capture phase on the document: with a menu open it is the first to see the key,
// and Escape / Tab stop here, so a sheet or the chat panel under it stays open.
document.addEventListener('keydown', (event) => {
  const target = event.target;
  if (!state.menu) {
    // On a closed trigger the arrows open the menu (down: first item, up: last).
    const trigger = target?.closest?.(`[data-act="${OPEN}"]`);
    if (trigger && (event.key === 'ArrowDown' || event.key === 'ArrowUp') && !event.altKey && !event.ctrlKey && !event.metaKey) {
      if (!openFrom(trigger, {kbd: true, focus: event.key === 'ArrowUp' ? 'last' : 0})) return;
      event.preventDefault();
      event.stopPropagation();
      hooks.render();
    }
    return;
  }
  const key = event.key;
  const stop = () => { event.preventDefault(); event.stopPropagation(); };
  if (key === 'Escape' || key === 'Tab') {
    stop();
    closeMenu(true);
    return;
  }
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  if (key === 'ArrowDown') { stop(); move(currentIndex() + 1); return; }
  if (key === 'ArrowUp') { stop(); move(currentIndex() < 0 ? -1 : currentIndex() - 1); return; }
  if (key === 'Home') { stop(); move(0); return; }
  if (key === 'End') { stop(); move(-1); return; }
  if ((key === ' ' || key === 'Enter') && target?.matches?.('a.menu-item')) {
    // A link answers Enter itself; Space is added so the menu behaves as one control.
    if (key === ' ') { stop(); target.click(); }
    return;
  }
  if (key.length === 1 && key !== ' ') {
    // First letter: the next item that starts with it.
    const list = items();
    const from = currentIndex();
    const order = [...list.slice(from + 1), ...list.slice(0, from + 1)];
    const next = order.find((it) => it.textContent.trim().toLowerCase().startsWith(key.toLowerCase()));
    if (next) { stop(); move(list.indexOf(next)); }
  }
}, true);

document.addEventListener('focusin', (event) => {
  if (!state.menu) return;
  const at = items().indexOf(event.target);
  if (at >= 0) state.menu.focus = at;
});

// Announce an armed (second-tap) item: the text lands in the polite live region.
new MutationObserver(() => {
  const armed = host()?.querySelector('.menu-item.armed');
  const live = document.getElementById('menu-live');
  const text = armed ? armed.textContent.trim() : '';
  if (live && live.textContent !== text) live.textContent = text;
}).observe(document.getElementById('menu') || document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['class']});

// A page scroll closes a desk popover (a bottom sheet on a phone stays); the
// redraw's own scroll just after drawing is ignored.
window.addEventListener('scroll', (event) => {
  if (!state.menu || isPhone() || Date.now() - drawn < 150) return;
  if (host()?.contains(event.target)) return;
  closeMenu(false);
}, {capture: true, passive: true});

// A resize closes a desk popover; on a phone (the address bar, the keyboard) it only repositions.
window.addEventListener('resize', () => {
  if (!state.menu) return;
  if (isPhone()) { hooks.render(); return; }
  closeMenu(false);
});
