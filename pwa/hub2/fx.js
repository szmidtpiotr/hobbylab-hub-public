/* Feedback where it happened, and motion on top of a finished redraw
 * (UI audit 2026-11-19; stage 7, docs/ruch-hub2.md).
 *
 * Every action redraws the whole view with innerHTML, so nothing can use a
 * CSS transition on its own. This module looks at the screen just before a
 * redraw and just after it:
 *  - a part row or a keyed element (`data-k`) whose text changed gets a
 *    short tint (`.flash`), a quantity chip that changed gets a tick;
 *  - a progress meter that changed grows from its old width (scaleX);
 *  - `flashAfterRender(key)` asks for a tint on the next redraw (the
 *    destination of a move, the rows an Undo brought back);
 *  - `animateNext(kind, opts)` asks for motion on the next redraw (FLIP:
 *    measure before, redraw at once, measure after, animate transform and
 *    opacity from the old place to the real new one).
 * Route and language changes are not compared: everything changes then.
 *
 * Hard rules: the DOM update is never delayed; only transform and opacity
 * move (collapse() is the one documented exception); no fill:'forwards' that
 * outlives the redraw; a throw leaves the plain redraw and no leftovers; a
 * new redraw cancels the running motion first (settle()).
 */

import {language} from './i18n.js';
import {reducedMotion} from './core.js';

const KEYED = '[data-k], .prow[data-v]';
// Elements that take part in motion: the keyed ones and those keyed for motion only.
const MOVING = '[data-fx], [data-k], .prow[data-v]';
const QTY = '.chip.q-x, .chip.q-a, .chip.q-low, .chip.q-h, .chip.q-0';
const CAP = 40; // most elements moved in one redraw; above it a plain fade
const GHOSTS = 6; // most "ghosts" (copies of removed elements fading out)
const wanted = new Set();

const keyOf = (el) => el.dataset.k || (el.classList.contains('prow') ? `p${el.dataset.v}` : '');
const moveKey = (el) => el.dataset.fx || keyOf(el);
const text = (el) => (el?.textContent || '').replace(/\s+/g, ' ').trim();

/* --- the gate and the tokens -------------------------------------------- */

/** May anything move now? No under reduced motion (system or Settings), in a
 * hidden tab, in a test that did not ask for motion, and in bench mode. The
 * feedback tint and tick do not ask: they always show (CSS calms them). */
export function motionOn() {
  return !reducedMotion() && !document.hidden && !window.__hubNoMotion
    && !document.body?.classList.contains('benchmode');
}

/** A phone-sized screen (the same 700 px line as the menu and the sheets). Measured at 4x CPU
 * throttle (docs/ruch-hub2.md, "Pomiar na profilu telefonu"): the shared-element transition from a
 * list row (a View Transition with a shared element) and the FLIP of a part move in a long list
 * cost more than the budget, so a phone does not play them. */
export const onPhone = () => Boolean(window.matchMedia?.('(max-width:700px)').matches);

const TOKENS = {'--dur-fast': 120, '--dur': 180, '--dur-slow': 260};
const EASES = {'--ease-out': 'cubic-bezier(.16,1,.3,1)', '--ease-in': 'cubic-bezier(.4,0,1,1)'};
let tokens = null;
function readTokens() {
  if (tokens) return tokens;
  tokens = {...TOKENS, ...EASES};
  const style = document.body && getComputedStyle(document.body);
  if (!style) return tokens;
  for (const name of Object.keys(TOKENS)) {
    const ms = parseFloat(style.getPropertyValue(name));
    if (ms > 0) tokens[name] = ms;
  }
  for (const name of Object.keys(EASES)) {
    const value = style.getPropertyValue(name).trim();
    if (value) tokens[name] = value;
  }
  return tokens;
}
/** A duration token in ms: '--dur-fast' | '--dur' | '--dur-slow' (the CSS values). */
export const dur = (name = '--dur') => readTokens()[name] ?? 180;
/** An easing token: '--ease-out' | '--ease-in'. */
export const ease = (name = '--ease-out') => readTokens()[name] ?? EASES['--ease-out'];

/* --- the registry: everything temporary, so it can always be taken back -- */

const live = new Set(); // running Animation objects
const ghosts = new Set(); // copies of removed elements, fading out
const undoers = new Set(); // functions that restore inline styles (collapse)

function track(anim) {
  live.add(anim);
  const drop = () => live.delete(anim);
  anim.finished.then(drop, drop);
  return anim;
}

function dropGhost(g) {
  ghosts.delete(g);
  g.remove();
}

/** End all running motion at once: cancel the animations, remove the
 * ghosts, restore what collapse() changed. Called before every redraw. */
export function settle() {
  if (!live.size && !ghosts.size && !undoers.size) return;
  for (const anim of [...live]) { try { anim.cancel(); } catch { /* gone */ } }
  live.clear();
  for (const g of [...ghosts]) dropGhost(g);
  for (const undo of [...undoers]) { try { undo(); } catch { /* gone */ } }
  undoers.clear();
}

function animate(el, frames, options) {
  return track(el.animate(frames, options));
}

/* --- one-shot classes ---------------------------------------------------- */

/** Add a one-shot animation class and take it off again, whatever happens:
 * on animationend / animationcancel, or after `ms` (an element replaced or an
 * animation that never runs sends no event). Without motion nothing is added,
 * unless `always` (feedback that must show: the tint, the tick). */
export function play(el, cls, {always = false, ms = 1200} = {}) {
  if (!el || (!always && !motionOn())) return;
  if (el.classList.contains(cls)) {
    el.classList.remove(cls);
    void el.offsetWidth; // restart only when it is still playing
  }
  el.classList.add(cls);
  const off = (event) => {
    if (event && event.target !== el) return; // a child's own animation
    clearTimeout(timer);
    el.removeEventListener('animationend', off);
    el.removeEventListener('animationcancel', off);
    el.classList.remove(cls);
  };
  const timer = setTimeout(off, ms);
  el.addEventListener('animationend', off);
  el.addEventListener('animationcancel', off);
}

/** Tint the element with this key (`p126` = part row 126) after the next redraw. */
export function flashAfterRender(key) {
  if (key) wanted.add(String(key));
}

/* --- opt-in motion for the next redraw ----------------------------------- */

let next = null;

/** Ask for motion on the next redraw of the view. Call it right before the
 * state change that the redraw shows (after the awaited write). Kinds:
 *  'move'  {root='#view', leave=false, enter=true}  keyed elements slide to
 *          their new place, new ones fade in, `leave` fades removed ones out
 *          where they were;
 *  'fade'  {target='#view'}  a short fade of one element (filter, tab);
 *  'slide' {key, dir=1, root='#view'}  the element with this key leaves to
 *          the side and the new one with the same key comes in;
 *  'fold'  {key, root='#view'}  a group opened or closed: what is below it
 *          slides, what it shows now fades in;
 *  'swap'  {}  the open dialog (#sheet) changes its content (a wizard step):
 *          the content cross-fades and a dialog that grows is uncovered by a
 *          clip-path (paint only; height itself is never animated).
 * A request that no redraw picks up within a second is dropped. */
export function animateNext(kind, opts = {}) {
  next = {kind, ...(kind === 'swap' ? {root: '#sheet'} : {}), ...opts, at: Date.now(), where: location.hash};
}

function rootOf(sel) {
  return document.querySelector(sel || '#view');
}

const visible = (r, h) => r.bottom > -40 && r.top < h + 40 && r.width > 0;

/** The read pass before the redraw (only for an opted-in redraw). */
function measure(req) {
  const root = rootOf(req.root);
  if (!root) return null;
  const h = window.innerHeight;
  const m = {req, root: req.root || '#view', rects: new Map(), known: new Set(), many: false, clones: []};
  if (req.kind === 'fade') return m;
  if (req.kind === 'swap') {
    const box = root.querySelector('.sheet');
    if (box) { m.box = box.getBoundingClientRect(); m.radius = getComputedStyle(box).borderRadius; }
    return m;
  }
  const keyed = root.querySelectorAll(MOVING);
  let below = 0; // document order is mostly screen order: a run of rows under the screen ends the reading
  for (const el of keyed) {
    const k = moveKey(el);
    if (!k || m.known.has(k)) continue;
    m.known.add(k);
    if (below > 12) continue;
    const r = el.getBoundingClientRect();
    below = r.top > h + 40 ? below + 1 : 0;
    if (!visible(r, h)) continue;
    if (m.rects.size >= CAP) { m.many = true; break; }
    m.rects.set(k, r);
    if (req.leave || (req.kind === 'slide' && k === req.key)) m.clones.push({k, el, r});
  }
  if (req.kind === 'fold' && req.key) {
    const group = byKey(root, req.key);
    m.foldH = group ? group.getBoundingClientRect().height : null;
  }
  return m;
}

/** A copy of an element that is about to go, to fade out where it stood. */
function makeGhost(el) {
  const g = el.cloneNode(true);
  for (const n of [g, ...g.querySelectorAll('[id], [data-k], [data-v], [data-fx], [data-act], [name]')]) {
    for (const a of ['id', 'data-k', 'data-v', 'data-fx', 'data-act', 'name']) n.removeAttribute(a);
  }
  g.classList.remove('flash');
  g.classList.add('fx-ghost');
  g.setAttribute('aria-hidden', 'true');
  g.inert = true;
  return g;
}

function placeGhost(g, r, host) {
  Object.assign(g.style, {
    position: 'fixed', left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px`,
    margin: '0', boxSizing: 'border-box', pointerEvents: 'none', zIndex: '4',
  });
  host.appendChild(g);
  ghosts.add(g);
  setTimeout(() => dropGhost(g), 1000); // whatever happens to its animation
}

const byKey = (root, k) => root.querySelector(`[data-k="${CSS.escape(k)}"], [data-fx="${CSS.escape(k)}"]`);

/** A dialog whose content was swapped: the new content fades in, and when the
 * dialog got taller it is uncovered from its old size (clip-path inset: a
 * paint-only effect, no layout per frame). A dialog that got shorter only fades. */
function swapSheet(m, root, fast, mid) {
  const box = root.querySelector('.sheet');
  if (!box) return;
  const now = box.getBoundingClientRect();
  const old = m.box;
  const radius = m.radius || '0px';
  for (const child of [...box.children].filter((c) => !c.classList.contains('x')).slice(0, CAP)) {
    animate(child, [{opacity: 0}, {opacity: 1}], {duration: fast, easing: 'ease-out'});
  }
  if (old && now.height > old.height + 1) {
    const top = Math.max(0, old.top - now.top);
    const bottom = Math.max(0, now.bottom - old.bottom);
    animate(box, [{clipPath: `inset(${top}px 0px ${bottom}px 0px round ${radius})`}, {clipPath: `inset(0px 0px 0px 0px round ${radius})`}],
      {duration: mid, easing: ease('--ease-out')});
  }
}

/** The read pass after the redraw, then the writes (animations). */
function play2(m) {
  const {req} = m;
  const root = rootOf(m.root);
  if (!root) return;
  const fast = dur('--dur-fast');
  const mid = dur('--dur');
  if (req.kind === 'swap') { swapSheet(m, root, fast, mid); return; }
  if (req.kind === 'fade' || m.many) {
    const target = req.kind === 'fade' ? document.querySelector(req.target || '#view') : root;
    if (target) animate(target, [{opacity: 0.35}, {opacity: 1}], {duration: fast, easing: 'ease-out'});
    return;
  }
  const h = window.innerHeight;
  // Read: where everything is now.
  const now = [];
  const seen = new Set();
  for (const el of root.querySelectorAll(MOVING)) {
    const k = moveKey(el);
    if (!k || seen.has(k)) continue;
    seen.add(k);
    const old = m.rects.get(k);
    const isNew = !m.known.has(k);
    if (!old && !isNew) continue; // was there, off screen: no motion
    if (now.length >= CAP) break;
    const r = el.getBoundingClientRect();
    if (!old && !visible(r, h)) continue;
    now.push({el, k, r, old});
  }
  const leaving = m.clones.filter(({k}) => (req.kind === 'slide' ? true : !seen.has(k))).slice(0, GHOSTS);
  let foldH = null;
  let group = null;
  if (req.kind === 'fold' && req.key) {
    group = byKey(root, req.key);
    foldH = group ? group.getBoundingClientRect().height : null;
  }
  // Ghosts of what went: placed, then one read to correct for a transformed
  // ancestor (position:fixed is relative to it), then only writes.
  const placed = leaving.map(({k, el, r}) => {
    const g = makeGhost(el);
    placeGhost(g, r, byKey(root, k)?.parentElement || root);
    return {g, r};
  });
  for (const p of placed) {
    const at = p.g.getBoundingClientRect();
    p.dx = p.r.left - at.left;
    p.dy = p.r.top - at.top;
  }
  // Write: the animations (no more reads from here on).
  const totals = new Map();
  for (const item of now) {
    const {el, k, r, old} = item;
    if (req.kind === 'slide' && k === req.key) {
      const dir = req.dir === -1 ? -1 : 1;
      animate(el, [{transform: `translateX(${dir * 32}px)`, opacity: 0}, {transform: 'none', opacity: 1}], {duration: dur('--dur-slow'), easing: ease('--ease-out')});
      continue;
    }
    if (!old) {
      if (group?.contains(el)) continue; // the opened group fades in as a whole
      if (req.enter !== false) animate(el, [{opacity: 0}, {opacity: 1}], {duration: mid, easing: 'ease-out'});
      continue;
    }
    let dx = old.left - r.left;
    let dy = old.top - r.top;
    totals.set(el, [dx, dy]);
    // Inside a keyed element that moves too: only the difference to it.
    const outer = el.parentElement?.closest(MOVING);
    const up = outer && totals.get(outer);
    if (up) { dx -= up[0]; dy -= up[1]; }
    if (Math.abs(dx) < 1 && Math.abs(dy) < 1) continue;
    animate(el, [{transform: `translate(${dx}px, ${dy}px)`}, {transform: 'none'}], {duration: mid, easing: ease('--ease-out')});
  }
  if (group && foldH != null && m.foldH != null && foldH > m.foldH + 1) {
    for (const child of [...group.children].slice(1, CAP)) {
      animate(child, [{opacity: 0, transform: 'translateY(-4px)'}, {opacity: 1, transform: 'none'}], {duration: mid, easing: ease('--ease-out')});
    }
  }
  for (const {g, dx, dy} of placed) {
    const at = `translate(${dx}px, ${dy}px)`;
    const out = req.kind === 'slide' ? `translate(${dx + (req.dir === -1 ? 1 : -1) * 32}px, ${dy}px)` : `${at} scale(.98)`;
    animate(g, [{opacity: 1, transform: at}, {opacity: 0, transform: out}], {duration: fast, easing: ease('--ease-in')})
      .finished.then(() => dropGhost(g), () => dropGhost(g));
  }
}

/* --- the redraw pipeline (hub.js) ---------------------------------------- */

/** What the screen shows before a redraw. Cheap unless the redraw opted in. */
export function before() {
  settle();
  const keys = new Map();
  const meters = [];
  for (const root of roots()) {
    for (const el of root.querySelectorAll(KEYED)) {
      const k = keyOf(el);
      if (k && !keys.has(`${root.id}:${k}`)) keys.set(`${root.id}:${k}`, {text: text(el), qty: text(el.querySelector(QTY))});
    }
  }
  for (const b of document.querySelectorAll('#view .meter b')) meters.push(b.style.width);
  let motion = null;
  const req = next;
  next = null;
  if (req && Date.now() - req.at < 1000 && req.where === location.hash && motionOn()) {
    try { motion = measure(req); } catch (error) { console.error(error); motion = null; }
  }
  return {where: location.hash, lang: language(), keys, meters, motion};
}

function roots() {
  return [document.getElementById('view'), document.getElementById('sheet')].filter(Boolean);
}

/** Compare with `before()` and mark what changed; then run the motion asked for. */
export function after(prev) {
  const same = prev && prev.where === location.hash && prev.lang === language();
  // The element that slides in (a 'slide' request that is running) shows its change by moving: no tint on top.
  const slid = same && motionOn() && prev.motion?.req.kind === 'slide' ? prev.motion.req.key : null;
  for (const root of roots()) {
    for (const el of root.querySelectorAll(KEYED)) {
      const k = keyOf(el);
      if (!k || k === slid) continue;
      if (wanted.has(k)) { play(el, 'flash', {always: true}); continue; }
      const old = same && prev.keys.get(`${root.id}:${k}`);
      if (!old) continue;
      const now = text(el);
      if (now === old.text) continue;
      play(el, 'flash', {always: true});
      const chip = el.querySelector(QTY);
      if (chip && old.qty && text(chip) !== old.qty) play(chip, 'qtick', {always: true});
    }
  }
  wanted.clear();
  if (!same || !motionOn()) return;
  try {
    growMeters(prev.meters);
    if (prev.motion) play2(prev.motion);
  } catch (error) {
    // The plain redraw is already on screen: take back whatever started.
    settle();
    console.error(error);
  }
}

/** Progress meters grow from where they were (scaleX: no layout per frame). */
function growMeters(old) {
  const bars = document.querySelectorAll('#view .meter b');
  if (bars.length !== old.length) return;
  bars.forEach((b, i) => {
    const from = parseFloat(old[i]);
    const to = parseFloat(b.style.width);
    if (!(from >= 0) || !(to > 0) || from === to || !b.style.width.endsWith('%')) return;
    animate(b, [{transform: `scaleX(${from / to})`, transformOrigin: '0 50%'}, {transform: 'none', transformOrigin: '0 50%'}],
      {duration: 450, easing: ease('--ease-out')});
  });
}

/* --- elements moved in the DOM (not rebuilt) ----------------------------- */

/** Move elements in the DOM with `mutate()` and let them slide from where
 * they were (the project board's boxes). `mutate` always runs, at once. */
export function flip(els, mutate) {
  const list = motionOn() ? [...els].filter(Boolean).slice(0, CAP) : [];
  // A slide still running on these elements would be measured as part of their place:
  // end it first (they are at their real positions then).
  for (const el of list) { for (const a of el.getAnimations?.() || []) { if (live.has(a)) try { a.cancel(); } catch { /* gone */ } } }
  let first = null;
  try { first = list.map((el) => el.getBoundingClientRect()); } catch { first = null; }
  mutate();
  if (!first || !list.length) return;
  try {
    const last = list.map((el) => el.getBoundingClientRect());
    list.forEach((el, i) => {
      const dx = first[i].left - last[i].left;
      const dy = first[i].top - last[i].top;
      if (!el.isConnected || (Math.abs(dx) < 1 && Math.abs(dy) < 1)) return;
      animate(el, [{transform: `translate(${dx}px, ${dy}px)`}, {transform: 'none'}], {duration: dur('--dur'), easing: ease('--ease-out')});
    });
  } catch (error) {
    settle();
    console.error(error);
  }
}

/* --- collapse: the one height animation ---------------------------------- */

/** Fold rows away before a write's redraw; resolves when done. Height is a
 * layout property, so only up to 6 small elements fold (more only fade).
 * The end state is held with fill:'forwards' because the redraw follows; if
 * it does not come within a second, everything is put back. Prefer
 * animateNext('move', {leave: true}), which makes nothing wait.
 * `{fade: true}`: opacity only, nothing changes size (a badge, a chip). */
export function collapse(els, {fade = false} = {}) {
  const list = [...els].filter(Boolean);
  if (!list.length || !motionOn()) return Promise.resolve();
  const fold = !fade && list.length <= 6;
  return Promise.all(list.map((el) => {
    try {
      const h = el.getBoundingClientRect().height;
      const overflow = el.style.overflow;
      el.style.overflow = 'hidden';
      const anim = animate(el, fold
        ? [{height: `${h}px`, opacity: 1}, {height: '0px', opacity: 0, paddingTop: '0px', paddingBottom: '0px', marginTop: '0px', marginBottom: '0px'}]
        : [{opacity: 1}, {opacity: 0}],
      {duration: dur('--dur'), easing: ease('--ease-in'), fill: 'forwards'});
      const undo = () => { anim.cancel(); el.style.overflow = overflow; undoers.delete(undo); };
      undoers.add(undo);
      return anim.finished.then(() => { setTimeout(undo, 1000); }, () => {});
    } catch (error) {
      console.error(error);
      return undefined;
    }
  }));
}

/* --- View Transitions: route change, nav marker, shared element ---------- */

let active = null; // the running view transition
let retarget = 0; // until when a click on <html> is sent to what lies under it
let shared = null;

/** Let `el` (a list thumbnail) grow into the element `selector` finds on the
 * next screen (the card's photo). Call it before the address changes. */
export function shareNext(el, selector) {
  shared = el && selector ? {el, selector, at: Date.now()} : null;
}

const SHARED = 'hub-shared';

/** A route change on a phone: the plain update first (nothing waits), then an opacity-only fade-in of
 * `#view` (no transform on it: fixed / sticky children would break) and the bottom-tab marker sliding
 * from its old place (FLIP: one read before, one after, `transform` only). Both are tracked, so
 * `settle()` cancels them; a throw leaves the finished plain update. */
function phoneRoute(update) {
  let from = null;
  try { from = document.querySelector('.tabs .mark')?.getBoundingClientRect() || null; } catch { /* plain update */ }
  update();
  try {
    const view = document.getElementById('view');
    if (view) animate(view, [{opacity: 0.4}, {opacity: 1}], {duration: dur('--dur-fast'), easing: 'ease-out'});
    const mark = document.querySelector('.tabs .mark');
    const dx = from && mark ? from.left - mark.getBoundingClientRect().left : 0;
    if (mark && Math.abs(dx) >= 1) {
      animate(mark, [{transform: `translateX(${dx}px)`}, {transform: 'none'}], {duration: dur('--dur'), easing: ease('--ease-out')});
    }
  } catch (error) { console.error(error); }
}

/** Run a screen change inside a View Transition (a short cross-fade of the
 * content), where the browser has it and motion is on; otherwise the plain
 * update (with a short fade when a shared element was asked for). */
export function viewTransition(update) {
  const share = shared && Date.now() - shared.at < 2000 ? shared : null;
  shared = null;
  if (!motionOn()) { update(); return; }
  // On a phone no View Transition for a route change (it delayed the new screen by 150-300 ms and
  // added a long task at 4x CPU throttle, docs/ruch-hub2.md): update at once, then orientation on
  // the finished DOM.
  if (onPhone()) { phoneRoute(update); return; }
  if (!document.startViewTransition) {
    update();
    if (share) {
      const view = document.getElementById('view');
      if (view) animate(view, [{opacity: 0.35}, {opacity: 1}], {duration: dur('--dur-fast'), easing: 'ease-out'});
    }
    return;
  }
  const named = [];
  const name = (el) => { if (el) { el.style.viewTransitionName = SHARED; named.push(el); } };
  const clear = () => { for (const el of named.splice(0)) el.style.viewTransitionName = ''; };
  try { if (share?.el?.isConnected) name(share.el); } catch { clear(); }
  let transition;
  try {
    transition = document.startViewTransition(() => {
      clear(); // the old one is in the snapshot already
      update();
      if (share) name(document.querySelector(share.selector));
    });
  } catch (error) {
    clear();
    console.error(error);
    update();
    return;
  }
  active = transition;
  // A transition that a newer one replaces is "skipped": that is not an error.
  transition.ready?.catch(() => {});
  const done = () => { clear(); if (active === transition) active = null; };
  transition.finished?.then(done, done);
  // A redraw that throws must stay visible in the console.
  transition.updateCallbackDone?.catch((error) => console.error(error));
}

// A touch during a transition ends it at once (the picture is frozen and the
// browser would send the tap to <html>); the click then goes to what is
// really under the finger.
document.addEventListener('pointerdown', () => {
  if (!active) return;
  try { active.skipTransition(); } catch { /* already over */ }
  active = null;
  retarget = performance.now() + 1500;
}, true);
document.addEventListener('click', (event) => {
  if (!retarget) return;
  const late = performance.now() > retarget;
  retarget = 0;
  if (late || event.target !== document.documentElement) return;
  const el = document.elementFromPoint(event.clientX, event.clientY);
  if (!el || el === document.documentElement || el === document.body) return;
  event.stopImmediatePropagation();
  event.preventDefault();
  el.click();
}, true);

/** Fade an element out where it stands (the caller hides or removes it when the
 * promise resolves); resolves at once without motion. Opacity only: the one
 * end-state mechanism of collapse(). */
export const fadeOut = (el) => collapse([el], {fade: true});
