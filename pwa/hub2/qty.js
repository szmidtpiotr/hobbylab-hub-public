/* The shared quantity control of hub2 (stage 5, P5.2, docs/formularz-czesci-hub2.md section 3):
 * the kind (exact / about / there are some), the number, the ± buttons and the shortcut chips.
 *
 * The kind is a group of radio buttons, not page state: it is a data field like any other, so
 * the unsaved-changes guard, `keepTyped` and the arrow keys work without code here. What is
 * shown for each kind (the number, the chips, the "not counted" hint) is decided by the
 * stylesheet (`.qtyc:has(...)`). The control has no <form> of its own: the caller's form sends
 * it (`qkind`, `n`) and the caller saves it its own way.
 */

import {esc, icon} from './core.js';
import {t} from './i18n.js';

export const KINDS = ['exact', 'approx', 'some'];

// "+1" is the plus icon itself, so the counted shortcuts start at 5.
const ADD = [5, 10, 50];
const ABOUT = [10, 50, 100, 200];

/** The control's HTML. `value`: {kind: 'exact'|'approx'|'some', n: number|''}.
 * Options: chips (the shortcuts), stepper (− and +), hint (the "not counted" line for
 * "there are some"), approx10 (switching to "about" with no amount above 1 sets 10),
 * id (of the number field), min (of the number field), name (of the radios). */
export function qtyControl(value = {}, {chips = true, stepper = true, hint = true, approx10 = false, id = '', min = 0, name = 'qkind', label = ''} = {}) {
  const kind = KINDS.includes(value.kind) ? value.kind : 'exact';
  const n = value.n ?? '';
  const seg = KINDS.map((k) => `<label class="segopt"><input type="radio" name="${name}" value="${k}"${k === kind ? ' checked' : ''}><span>${esc(t(`card.q.${k}`))}</span></label>`).join('');
  const step = (v, key, glyph) => `<button type="button" class="btn icon" data-act="qty-step" data-v="${v}" aria-label="${esc(t(key))}" data-tip="${esc(t(key))}">${icon(glyph)}</button>`;
  const chip = (v, text) => `<button type="button" class="chip-btn" data-act="qty-step" data-v="${v}">${text}</button>`;
  return `<span class="qtyc" role="group" aria-label="${esc(label || t('card.quantity'))}"${approx10 ? ' data-approx10' : ''}>
    <span class="seg" role="radiogroup" aria-label="${esc(t('qty.kind'))}">${seg}</span>
    <span class="qnum">${stepper ? step(-1, 'thing.less', 'minus') : ''}<input class="inp num" name="n"${id ? ` id="${id}"` : ''} type="number" min="${min}" step="1" inputmode="numeric" value="${esc(n)}" aria-label="${esc(t('card.quantity'))}">${stepper ? step(1, 'thing.more', 'plus') : ''}</span>
    ${chips ? `<span class="qchips qx">${ADD.map((s) => chip(`+${s}`, `+${s}`)).join('')}</span>
    <span class="qchips qa">${ABOUT.map((s) => chip(`=${s}`, `~${s}`)).join('')}</span>` : ''}
    ${hint ? `<span class="qsome sm mut">${esc(t('qty.some_hint'))}</span>` : ''}</span>`;
}

/** What the caller's form says: {kind, n}; n is null for "there are some" and for an
 * empty field, else the number as typed (Number('') is not used: empty stays null). */
export function readQty(data, name = 'qkind') {
  const kind = KINDS.includes(String(data.get(name))) ? String(data.get(name)) : 'exact';
  const raw = String(data.get('n') ?? '').trim();
  return {kind, n: kind === 'some' || raw === '' ? null : Number(raw)};
}

/** A proposal's payload (amount, instock_unknown, a bucket word) as {kind, n}. */
export function qtyFromPayload(pay = {}) {
  const amount = Number(pay.amount);
  const counted = Number.isFinite(amount) ? amount : '';
  if (!pay.instock_unknown && !pay.bucket) return {kind: 'exact', n: counted};
  return counted === '' || counted === 0 ? {kind: 'some', n: ''} : {kind: 'approx', n: counted};
}

/** {kind, n} as the payload keys of a proposal; the bucket word is cleared, or it would win
 * over the number (intake/commit.py `_amount_of`). */
export function qtyToPayload(q) {
  if (q.kind === 'some') return {amount: 0, instock_unknown: true, bucket: ''};
  return {amount: Number(q.n) || 0, instock_unknown: q.kind === 'approx', bucket: ''};
}

/** The kind changed (a `change` on the radios): "about" with no amount above 1 gets 10
 * when the control asks for it (manual adding). True = handled. */
export function qtyKindChanged(el) {
  const box = el.closest?.('.qtyc');
  if (!box || el.name !== 'qkind') return false;
  const num = box.querySelector('input[name=n]');
  if (el.value === 'approx' && box.hasAttribute('data-approx10') && num && !(Number(num.value) > 1)) num.value = '10';
  return true;
}

export function makeActions() {
  return {
    // "−1", "+1", "+5"… add to the number; "=50" (the "~50" chip) sets it. In place: no
    // redraw, the field counts as typed for the unsaved-changes guard.
    'qty-step': (v, el) => {
      const num = el.closest('.qtyc')?.querySelector('input[name=n]');
      if (!num) return false;
      const raw = String(v);
      const now = Number(num.value) || 0;
      const min = Number(num.min) || 0;
      const next = raw.startsWith('=') ? Number(raw.slice(1)) : Math.max(min, now + Number(raw));
      num.value = String(next);
      num.dispatchEvent(new Event('input', {bubbles: true}));
      return false;
    },
  };
}
