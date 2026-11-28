/* Feedback where it happened (UI audit 2026-11-19).
 *
 * Every action redraws the whole view with innerHTML, so nothing can use a
 * CSS transition on its own. This module looks at the screen just before a
 * redraw and just after it:
 *  - a part row or a keyed element (`data-k`) whose text changed gets a
 *    short tint (`.flash`), a quantity chip that changed gets a tick;
 *  - a progress meter that changed width grows from its old width;
 *  - `flashAfterRender(key)` asks for a tint on the next redraw (the
 *    destination of a move, the rows an Undo brought back).
 * Route and language changes are not compared: everything changes then.
 */

import {language} from './i18n.js';
import {reducedMotion} from './core.js';

const KEYED = '[data-k], .prow[data-v]';
const QTY = '.chip.q-x, .chip.q-a, .chip.q-low, .chip.q-h, .chip.q-0';
const wanted = new Set();

const keyOf = (el) => el.dataset.k || (el.classList.contains('prow') ? `p${el.dataset.v}` : '');
const text = (el) => (el?.textContent || '').replace(/\s+/g, ' ').trim();

/** Tint the element with this key (`p126` = part row 126) after the next redraw. */
export function flashAfterRender(key) {
  if (key) wanted.add(String(key));
}

function roots() {
  return [document.getElementById('view'), document.getElementById('sheet')].filter(Boolean);
}

/** What the screen shows before a redraw. */
export function before() {
  const keys = new Map();
  const meters = [];
  for (const root of roots()) {
    for (const el of root.querySelectorAll(KEYED)) {
      const k = keyOf(el);
      if (k && !keys.has(`${root.id}:${k}`)) keys.set(`${root.id}:${k}`, {text: text(el), qty: text(el.querySelector(QTY))});
    }
  }
  for (const b of document.querySelectorAll('#view .meter b')) meters.push(b.style.width);
  return {where: location.hash, lang: language(), keys, meters};
}

function play(el, cls) {
  el.classList.remove(cls);
  void el.offsetWidth; // restart when it is still playing
  el.classList.add(cls);
  el.addEventListener('animationend', () => el.classList.remove(cls), {once: true});
}

/** Compare with `before()` and mark what changed. */
export function after(prev) {
  const same = prev && prev.where === location.hash && prev.lang === language();
  for (const root of roots()) {
    for (const el of root.querySelectorAll(KEYED)) {
      const k = keyOf(el);
      if (!k) continue;
      if (wanted.has(k)) { play(el, 'flash'); continue; }
      const old = same && prev.keys.get(`${root.id}:${k}`);
      if (!old) continue;
      const now = text(el);
      if (now === old.text) continue;
      play(el, 'flash');
      const chip = el.querySelector(QTY);
      if (chip && old.qty && text(chip) !== old.qty) play(chip, 'tick');
    }
  }
  wanted.clear();
  if (!same || reducedMotion()) return;
  // Progress meters grow from where they were instead of jumping.
  const bars = document.querySelectorAll('#view .meter b');
  if (bars.length !== prev.meters.length) return;
  bars.forEach((b, i) => {
    const from = prev.meters[i];
    if (from && from !== b.style.width) {
      b.animate([{width: from}, {width: b.style.width}], {duration: 450, easing: 'cubic-bezier(.16,1,.3,1)'});
    }
  });
}

/** Fold rows away (a part put in a box leaves the pile); resolves when done. */
export function collapse(els) {
  const list = [...els].filter(Boolean);
  if (!list.length || reducedMotion()) return Promise.resolve();
  return Promise.all(list.map((el) => {
    const h = el.getBoundingClientRect().height;
    el.style.overflow = 'hidden';
    return el.animate(
      [{height: `${h}px`, opacity: 1}, {height: '0px', opacity: 0, paddingTop: '0px', paddingBottom: '0px', marginTop: '0px', marginBottom: '0px'}],
      {duration: 200, easing: 'cubic-bezier(.4,0,1,1)', fill: 'forwards'},
    ).finished.catch(() => {});
  }));
}

/** Run a route change inside a View Transition (a short cross-fade of the
 * content), where the browser has it and motion is not reduced. */
export function viewTransition(update) {
  if (!document.startViewTransition || reducedMotion() || document.hidden) { update(); return; }
  document.startViewTransition(update);
}
