/* Code loaded on first use, and what to do when that fails because the page is old.
 *
 * Every module address carries the version (docs/pamiec-podreczna-hub2.md) and
 * the server answers any version but the current one with 404. A tab opened
 * before a deploy that only now asks for a module it never loaded gets that 404.
 * `lazy(() => import(...))` is the one place that turns it into a recovery:
 *   - the page asks the server which version it serves now (the page itself,
 *     never cached);
 *   - a newer one: the tab reloads into it (a toast says so) - unless something
 *     typed would be lost, then the toast has an "Odśwież" button instead;
 *   - the same version, or no answer (offline): nothing special, the caller's
 *     own error handling shows its error as before.
 * A reload happens at most once per page life, and at most once a minute per
 * tab (sessionStorage), so a broken deploy cannot make a loop. */

import {hooks, toast} from './core.js';
import {t} from './i18n.js';
import {BASE} from './base.js';

// The version this page runs: its modules are loaded from <base>v<N>/.
const OWN = import.meta.url.match(/\/v(\d+)\//)?.[1] || null;
const STAMP = 'hub-stale-reload';
const PAUSE = 60000;
let tried = false;

/** The version the server serves now, or null when it cannot be told. */
export async function servedVersion() {
  try {
    const page = await fetch(BASE, {cache: 'no-store'});
    if (!page.ok) return null;
    return (await page.text()).match(/\/hub2?\/hub\.js\?v=(\d+)/)?.[1] || null;
  } catch {
    return null;
  }
}

/** True when a reload may start now; writes the time so the next page says no. */
function takeTurn() {
  try {
    const last = Number(sessionStorage.getItem(STAMP)) || 0;
    if (Date.now() - last < PAUSE) return false;
    sessionStorage.setItem(STAMP, String(Date.now()));
    return true;
  } catch {
    return false; // no storage, no way to guard against a loop
  }
}

/** The "Refresh" button of the toast. */
export function reloadNow() {
  takeTurn();
  location.reload();
}

async function recover() {
  if (tried || !OWN) return false;
  const served = await servedVersion();
  if (!served || served === OWN) return false;
  tried = true; // once per page life; a check that found nothing new may be repeated
  if (hooks.unsaved?.()) {
    toast(t('stale.unsaved'), false, {act: 'stale-reload', label: t('stale.reload'), stay: true});
    return true;
  }
  if (!takeTurn()) return false;
  toast(t('stale.reloading'));
  setTimeout(() => location.reload(), 700);
  return true;
}

/** Run a dynamic import (or anything that loads code); on failure try to recover, then rethrow. */
export async function lazy(load) {
  try {
    return await load();
  } catch (error) {
    // A recovery that started is not an error to show; the caller still gets the failure.
    error.stale = await recover().catch(() => false);
    throw error;
  }
}
