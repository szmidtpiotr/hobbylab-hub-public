/* The address this copy of the frontend is served under, in one place.
 *
 * The server serves the same files at `/hub2/` (the second copy, flag HUB_FRONTEND=old)
 * and at `/hub/` (the main app, flag `new`). Every address the
 * code builds for itself starts with BASE, so it works unchanged under both.
 * No imports on purpose: any module may use it without a cycle. */

/** `/hub2/` or `/hub/`, always with both slashes. */
export const BASE = location.pathname.startsWith('/hub2/') ? '/hub2/' : '/hub/';

/** Under `/hub2/` the other interface is the frozen `/hub/`; under `/hub/` it is `/hub-stary/`. */
export const OLD_BASE = BASE === '/hub2/' ? '/hub/' : '/hub-stary/';

/** True where this copy is the main app: the "new" badge would be a lie there. */
export const IS_MAIN = BASE === '/hub/';
