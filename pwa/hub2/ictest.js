/* "IC test" block of the part card (stage 8C, P8.7): what the DIP tester
 * found out about this part, saved from the tester screen (tester.js).
 * Shown only when there is at least one result: the latest one (verdict, what
 * it was tested as, date, the unit when one was chosen), the older ones folded
 * (the server sends the last five). The card payload carries `ic_tests`
 * ({latest, history, count}); this file only draws it.
 */

import {esc, icon, state, when} from './core.js';
import {t} from './i18n.js';

const DOT = {good: 'on', bad: 'err', unknown: 'off'};

function one(x, big = false) {
  const as = x.chip ? t('ictest.as', {chip: x.chip}) : t('ictest.no_chip');
  const unit = x.unit ? ` · ${esc(t('ictest.unit', {unit: x.unit}))}` : '';
  return `<div class="ictest-row${big ? ' big' : ''}" data-ictest="${x.id}">
    <span class="st ${DOT[x.verdict] || 'off'}">${esc(t(`ictest.v.${x.verdict}`))}</span>
    <span class="grow"><b>${esc(as)}</b>${unit}</span>
    <span class="sm mut">${esc(x.taken_at ? when(x.taken_at, {style: 'date'}) : '')}</span></div>`;
}

/** The card's block, or '' when no result is saved. */
export function icTestSection(card) {
  const tests = card.ic_tests;
  if (!tests?.latest) return '';
  const older = tests.history || [];
  const more = tests.count - 1 - older.length;
  const tester = (state.status?.modules || []).some((m) => m.key === 'tester');
  const fold = older.length
    ? `<details class="tfold ictest-old"><summary class="sm">${esc(t('ictest.older', {n: tests.count - 1}))}</summary>
        <div class="col" style="gap:2px">${older.map((x) => one(x)).join('')}${more > 0 ? `<p class="sm mut">${esc(t('ictest.more', {n: more}))}</p>` : ''}</div></details>`
    : '';
  const link = tester
    ? `<div class="row wrap"><a class="btn quiet" data-ictest-open href="#/module/tester?part=${card.id}">${icon('chip')}<span>${esc(t('ictest.test_again'))}</span></a></div>`
    : '';
  return `<section class="card col" style="gap:8px"><span class="lbl">${esc(t('ictest.title'))}</span>${one(tests.latest, true)}${fold}${link}</section>`;
}
