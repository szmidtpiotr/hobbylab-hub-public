/* Tooltips (UI audit 2026-11-19): one small bubble for `data-tip`.
 *
 * Desktop: after a short hover, or at once on keyboard focus. Touch: a long
 * press (~450 ms) shows it and swallows the click that would follow, so a
 * long press explains instead of acting. A plain `title` is adopted the
 * first time it is pointed at (moved to data-tip, so the browser's own
 * tooltip does not show twice). A tip that only repeats the visible label
 * (the wide rail) is not shown.
 */

const HOVER_MS = 450;
const PRESS_MS = 450;
const SOURCE = '[data-tip], [title]';

let bubble = null;
let current = null;
let hoverTimer = 0;
let pressTimer = 0;
let hideTimer = 0;
let pressAt = null;
let swallowClick = false;

function tipEl() {
  if (!bubble) {
    bubble = document.createElement('div');
    bubble.id = 'hub-tip';
    bubble.className = 'tip';
    bubble.setAttribute('role', 'tooltip');
    bubble.hidden = true;
    document.body.appendChild(bubble);
  }
  return bubble;
}

function sourceOf(target) {
  const node = target?.closest?.(SOURCE);
  if (!node || node.closest('#hub-tip')) return null;
  if (node.hasAttribute('title')) {
    const title = node.getAttribute('title');
    node.removeAttribute('title');
    if (title && !node.dataset.tip) node.dataset.tip = title;
    // An icon-only control keeps a name for screen readers.
    if (title && !node.getAttribute('aria-label') && !node.textContent.trim()) node.setAttribute('aria-label', title);
  }
  return node.dataset.tip ? node : null;
}

const visibleText = (node) => (node.innerText || '').replace(/\s+/g, ' ').trim();

function show(node) {
  if (!node?.isConnected) return;
  const text = node.dataset.tip;
  // The label is already on screen (wide rail, buttons with text): nothing to add.
  if (!text || visibleText(node).includes(text.trim())) return;
  const tip = tipEl();
  clearTimeout(hideTimer);
  tip.textContent = text;
  tip.hidden = false;
  tip.classList.remove('below');
  const r = node.getBoundingClientRect();
  const w = tip.offsetWidth;
  const h = tip.offsetHeight;
  const left = Math.max(8, Math.min(window.innerWidth - w - 8, r.left + r.width / 2 - w / 2));
  let top = r.top - h - 8;
  if (top < 8) { top = r.bottom + 8; tip.classList.add('below'); }
  tip.style.left = `${Math.round(left)}px`;
  tip.style.top = `${Math.round(top)}px`;
  if (current && current !== node) current.removeAttribute('aria-describedby');
  current = node;
  if (node.getAttribute('aria-label') !== text) node.setAttribute('aria-describedby', 'hub-tip');
}

export function hideTip() {
  clearTimeout(hoverTimer);
  clearTimeout(hideTimer);
  if (bubble) bubble.hidden = true;
  current?.removeAttribute('aria-describedby');
  current = null;
}

export function initTips() {
  document.addEventListener('pointerover', (event) => {
    if (event.pointerType !== 'mouse') return;
    const node = sourceOf(event.target);
    if (!node || node === current) return;
    clearTimeout(hoverTimer);
    // Moving from one tip to the next shows the next at once.
    if (bubble && !bubble.hidden) show(node);
    else hoverTimer = setTimeout(() => show(node), HOVER_MS);
  });
  document.addEventListener('pointerout', (event) => {
    if (event.pointerType !== 'mouse') return;
    const node = event.target?.closest?.('[data-tip]');
    if (!node || node.contains(event.relatedTarget)) return;
    clearTimeout(hoverTimer);
    if (node === current) hideTip();
  });
  document.addEventListener('focusin', (event) => {
    const node = sourceOf(event.target);
    if (node && node.matches(':focus-visible')) show(node);
  });
  document.addEventListener('focusout', () => { if (current) hideTip(); });

  // Touch: long press explains.
  document.addEventListener('pointerdown', (event) => {
    swallowClick = false; // a long press that ended without a click
    if (event.pointerType === 'mouse') { hideTip(); return; }
    const node = sourceOf(event.target);
    clearTimeout(pressTimer);
    if (!node) return;
    pressAt = {x: event.clientX, y: event.clientY};
    pressTimer = setTimeout(() => {
      swallowClick = true;
      show(node);
      navigator.vibrate?.(8);
    }, PRESS_MS);
  });
  document.addEventListener('pointermove', (event) => {
    if (!pressAt) return;
    if (Math.hypot(event.clientX - pressAt.x, event.clientY - pressAt.y) > 10) { clearTimeout(pressTimer); pressAt = null; }
  });
  const release = () => {
    clearTimeout(pressTimer);
    pressAt = null;
    if (current) { clearTimeout(hideTimer); hideTimer = setTimeout(hideTip, 2200); }
  };
  document.addEventListener('pointerup', release);
  document.addEventListener('pointercancel', release);
  document.addEventListener('contextmenu', (event) => {
    if (swallowClick || (event.target?.closest?.('[data-tip]') && event.pointerType !== 'mouse' && pressAt)) event.preventDefault();
  });
  // The click after a long press does not run the action.
  document.addEventListener('click', (event) => {
    if (!swallowClick) return;
    swallowClick = false;
    event.preventDefault();
    event.stopPropagation();
  }, true);

  document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && current) hideTip(); });
  window.addEventListener('scroll', () => { if (current) hideTip(); }, {passive: true, capture: true});
}
