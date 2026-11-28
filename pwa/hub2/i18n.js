/* Translations for HobbyLab Hub.
 *
 * Every text on screen goes through t(key, vars). The texts live in
 * i18n/<lang>.json — one flat file per language, English is the base. To add
 * a language, copy en.json, translate the values and add the code to
 * LANGUAGES. A key missing in a translation falls back to English, so a
 * half-done translation still works.
 *
 * Plurals: a value may be an object keyed by Intl.PluralRules categories
 * ({"one": "...", "few": "...", "many": "...", "other": "..."}); the count
 * comes from vars.n.
 */

import {BASE} from './base.js';

export const LANGUAGES = ['en', 'pl'];
const LANG_KEY = 'hub-lang';

let base = {};
let current = {};
let lang = 'en';
let plural = new Intl.PluralRules('en');

export function chosenLanguage() {
  const saved = localStorage.getItem(LANG_KEY);
  if (LANGUAGES.includes(saved)) return saved;
  // The first of the device's preferred languages the hub speaks.
  const wanted = navigator.languages?.length ? navigator.languages : [navigator.language || 'en'];
  for (const code of wanted) {
    const short = String(code || '').slice(0, 2).toLowerCase();
    if (LANGUAGES.includes(short)) return short;
  }
  return 'en';
}

async function load(code) {
  const response = await fetch(`${BASE}i18n/${code}.json`, {cache: 'no-cache'});
  if (!response.ok) throw new Error(`${code}.json: ${response.status}`);
  return response.json();
}

export async function setLanguage(code, remember = false) {
  if (!LANGUAGES.includes(code)) code = 'en';
  if (!Object.keys(base).length) base = await load('en');
  current = code === 'en' ? base : await load(code);
  lang = code;
  plural = new Intl.PluralRules(code);
  document.documentElement.lang = code;
  if (remember) localStorage.setItem(LANG_KEY, code);
}

export function language() {
  return lang;
}

export function languageName(code) {
  return code === lang ? current._language : code.toUpperCase();
}

export function t(key, vars = {}) {
  let value = current[key] ?? base[key] ?? key;
  if (typeof value === 'object') {
    const n = Number(vars.n ?? 0);
    value = value[plural.select(n)] ?? value.other ?? key;
  }
  return value.replace(/\{(\w+)\}/g, (_, name) => (vars[name] ?? `{${name}}`));
}

// An Intl.NumberFormat is costly to build (about 0.1 ms on a desk, several on a phone) and the
// Add screen formats dozens of numbers per redraw: one formatter per language and options.
const formatters = new Map();
export function number(value, options) {
  const key = `${lang}|${options ? JSON.stringify(options) : ''}`;
  let nf = formatters.get(key);
  if (!nf) { nf = new Intl.NumberFormat(lang, options); formatters.set(key, nf); }
  return nf.format(value);
}

/** A number with exactly `digits` decimals in the hub's language, not the
 * browser's ("3.00" in English, "3,00" in Polish). */
export function fixed(value, digits = 2) {
  return number(value, {minimumFractionDigits: digits, maximumFractionDigits: digits});
}

/** A date and/or time in the hub's language. `value` is a Date, an ISO
 * string or milliseconds; something that is not a date comes back as text. */
export function dateTime(value, options = {dateStyle: 'medium', timeStyle: 'short'}) {
  const d = value instanceof Date ? value : new Date(value);
  return Number.isNaN(d.getTime()) ? String(value ?? '') : d.toLocaleString(lang, options);
}

export const HM = {hour: '2-digit', minute: '2-digit'};

export function money(value, currency) {
  // An offer without a currency is in the base currency of the inventory
  // (PLN today; a setting once the product has users elsewhere — stage 8).
  if (!currency) currency = 'PLN';
  // Our shops give "zł" or ISO codes; anything else is shown as typed.
  const iso = {'z\u0142': 'PLN', 'pln': 'PLN', '€': 'EUR', '$': 'USD'}[String(currency || '').toLowerCase()]
    || (/^[A-Z]{3}$/.test(currency || '') ? currency : null);
  if (iso) return new Intl.NumberFormat(lang, {style: 'currency', currency: iso}).format(value);
  return `${number(value)} ${currency || ''}`.trim();
}
