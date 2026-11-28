#!/usr/bin/env bash
# Refresh the old-vs-new screenshot pairs and publish them on the hub server.
# Run on .19:  /opt/hobbylab-hub/scripts/shots_hub2.sh
#
#   1. copies shots_hub2.py to the browser host (temp dir in /tmp)
#   2. runs it there against the live app (read-only: GET requests only)
#   3. pulls the result to a temp dir on .19
#   4. pushes it to .63:/opt/bom/agent/data/hub2-shots/ (rsync --delete, that dir only)
#   5. removes the temp dirs and prints the URL
set -euo pipefail

BROWSER_HOST="user@192.0.2.170"
SERVER_HOST="claude@192.0.2.63"
APP_BASE="http://192.0.2.63:8091"
REMOTE_TARGET="/opt/bom/agent/data/hub2-shots"
URL="${APP_BASE}/hub2-shots/"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="${HERE}/shots_hub2.py"
REMOTE_TMP="/tmp/shots-hub2-$$"
LOCAL_TMP="$(mktemp -d /tmp/shots-hub2-local.XXXXXX)"

say() { printf '\n== %s\n' "$*"; }
cleanup() {
  rm -rf "${LOCAL_TMP}"
  ssh -o BatchMode=yes "${BROWSER_HOST}" "rm -rf '${REMOTE_TMP}'" >/dev/null 2>&1 || true
}
trap cleanup EXIT

[ -f "${SCRIPT}" ] || { echo "ERROR: ${SCRIPT} not found" >&2; exit 1; }

say "1/4 copying the capture script to ${BROWSER_HOST}"
ssh -o BatchMode=yes "${BROWSER_HOST}" "mkdir -p '${REMOTE_TMP}/out'"
scp -q "${SCRIPT}" "${BROWSER_HOST}:${REMOTE_TMP}/shots_hub2.py"

say "2/4 capturing on ${BROWSER_HOST} against ${APP_BASE} (takes several minutes; read-only)"
# Always the full list: the publish below replaces the whole target directory.
ssh -o BatchMode=yes "${BROWSER_HOST}" \
  "cd '${REMOTE_TMP}' && python3 shots_hub2.py --base '${APP_BASE}' --out '${REMOTE_TMP}/out'"

say "3/4 pulling the result to ${LOCAL_TMP}"
rsync -a "${BROWSER_HOST}:${REMOTE_TMP}/out/" "${LOCAL_TMP}/"
[ -s "${LOCAL_TMP}/index.html" ] || { echo "ERROR: no index.html in the result" >&2; exit 1; }

say "4/4 publishing to ${SERVER_HOST}:${REMOTE_TARGET}/"
# --delete is safe only because the target is exactly this directory:
case "${REMOTE_TARGET}" in
  /opt/bom/agent/data/hub2-shots) ;;
  *) echo "ERROR: refusing to rsync --delete into ${REMOTE_TARGET}" >&2; exit 1 ;;
esac
ssh -o BatchMode=yes "${SERVER_HOST}" "mkdir -p '${REMOTE_TARGET}'"
rsync -a --delete "${LOCAL_TMP}/" "${SERVER_HOST}:${REMOTE_TARGET}/"

say "done: ${URL}"
