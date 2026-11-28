#!/usr/bin/env bash
# The assistant takes jobs of one kind from HobbyLab Hub (stage 5) — unattended.
#
#   scripts/run_jobs.sh recognize   # photos the user asked to recognize
#   scripts/run_jobs.sh rate        # usefulness ratings
#   scripts/run_jobs.sh enrich      # supplier data for chosen parts
#
# Replaces recognize_requested.sh and rate_requested.sh: one way in
# (`take_jobs`), the instructions come from the server (`agent_instructions`),
# not from a prompt kept here. Each kind gets only the tools it needs:
# recognition can only propose (a person approves), rating can only write
# ratings, enrichment can only add supplier data.
#
# Cron (user `claude` on the machine running the assistant):
#   7  * * * * /opt/hobbylab-hub/scripts/run_jobs.sh recognize
#   37 * * * * /opt/hobbylab-hub/scripts/run_jobs.sh rate
#   52 * * * * /opt/hobbylab-hub/scripts/run_jobs.sh enrich

set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"

KIND="${1:?podaj rodzaj: recognize | rate | enrich | project_draft}"
case "$KIND" in
  recognize) TOOLS="intake_zoom,intake_propose" ;;
  rate)      TOOLS="rate_parts" ;;
  enrich)    TOOLS="enrich_part,part_details,search_parts" ;;
  project_draft) TOOLS="project_details,project_add_items,inventory_digest,check_bom,search_parts" ;;
  *) echo "nieznany rodzaj: $KIND" >&2; exit 2 ;;
esac
ALLOWED="mcp__bom__agent_instructions,mcp__bom__take_jobs,mcp__bom__finish_job"
for tool in ${TOOLS//,/ }; do ALLOWED="$ALLOWED,mcp__bom__$tool"; done

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG="${HUB_JOBS_LOG:-$HOME/.local/state/hub-jobs-$KIND.log}"
LOCK="/tmp/hub-jobs-$KIND.lock"
TIMEOUT="${HUB_JOBS_TIMEOUT:-900}"
HUB_URL="${HUB_URL:-${BOM_RECOGNIZE_URL:-http://192.0.2.63:8091}}"
MCP_CONFIG="${HUB_MCP_CONFIG:-$REPO/scripts/mcp-cron.json}"

# How much waits — a cheap HTTP call before waking a model. -1 = unknown
# (then run anyway and let the session find out).
pending() {
  curl -s -m 5 "$HUB_URL/api/jobs/pending" 2>/dev/null | python3 -c "
import json, sys
try:
    print(json.load(sys.stdin).get('$KIND', 0))
except Exception:
    print(-1)
" 2>/dev/null || echo -1
}

mkdir -p "$(dirname "$LOG")"
exec 9>"$LOCK"
if ! flock -n 9; then
  echo "$(date -Is) pomijam — poprzedni przebieg jeszcze trwa" >>"$LOG"
  exit 0
fi

WORK="$(pending)"
if [ "$WORK" = "0" ]; then
  echo "$(date -Is) brak zleceń $KIND — nie odpalam sesji" >>"$LOG"
  exit 0
fi

{
  echo "── $(date -Is) start · $KIND czeka: $WORK"
  # A clean working directory: the session must not pick up a CLAUDE.md
  # from a repository — everything it needs comes from the server.
  cd "$(mktemp -d)"
  timeout "$TIMEOUT" claude -p "$(sed "s/{KIND}/$KIND/" "$REPO/scripts/run_jobs.md")" \
    --mcp-config "$MCP_CONFIG" \
    --strict-mcp-config \
    --allowed-tools "$ALLOWED" \
    --output-format text </dev/null 2>&1 || echo "!! przebieg zakończony kodem $?"
  echo "── $(date -Is) koniec · $KIND czeka: $(pending)"
} >>"$LOG" 2>&1

if [ "$(wc -l <"$LOG")" -gt 2000 ]; then
  tail -n 1000 "$LOG" >"$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi
