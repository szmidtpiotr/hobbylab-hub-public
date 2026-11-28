#!/usr/bin/env bash
# Ocena przydatności części na zlecenie (ADR-028), bez udziału człowieka.
#
# Zlecenia składa Piotr w Warsztacie (karta części „Oceń ponownie”, Listy →
# Oceny). Sesja `claude -p` ma DWA narzędzia: rating_pending (czyta zlecenia)
# i rate_parts (zapisuje WYŁĄCZNIE parametry grupy „Ocena”). Nie ma czym
# zmienić czegokolwiek innego w magazynie.
#
# Instalacja (crontab użytkownika `claude` na .19):
#   37 * * * * /opt/hobbylab-hub/scripts/rate_requested.sh
# Minuta 37 — z dala od rozpoznawania (minuta 7), żeby nie dzieliły limitu naraz.

set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROMPT="$REPO/scripts/rate_requested.md"
LOG="${BOM_RATE_LOG:-$HOME/.local/state/bom-rate.log}"
LOCK="${BOM_RATE_LOCK:-/tmp/bom-rate.lock}"
TIMEOUT="${BOM_RATE_TIMEOUT:-900}"
BOM_URL="${BOM_RECOGNIZE_URL:-http://192.0.2.63:8091}"

# Ile części czeka w zleceniach. -1 = nie wiem (wtedy i tak odpalamy).
pending_work() {
  curl -s -m 5 "$BOM_URL/api/rating/requests" 2>/dev/null | python3 -c '
import json, sys
try:
    print(sum(r.get("left", 0) for r in json.load(sys.stdin).get("requests", [])))
except Exception:
    print(-1)
' 2>/dev/null || echo -1
}

mkdir -p "$(dirname "$LOG")"
exec 9>"$LOCK"
if ! flock -n 9; then
  echo "$(date -Is) pomijam — poprzedni przebieg jeszcze trwa" >>"$LOG"
  exit 0
fi

WORK="$(pending_work)"
if [ "$WORK" = "0" ]; then
  echo "$(date -Is) brak zleceń oceny — nie odpalam sesji" >>"$LOG"
  exit 0
fi

{
  echo "── $(date -Is) start · w zleceniach: $WORK"
  cd "$REPO"
  timeout "$TIMEOUT" claude -p "$(cat "$PROMPT")" \
    --mcp-config "$REPO/scripts/mcp-cron.json" \
    --strict-mcp-config \
    --allowed-tools "mcp__bom__rating_pending,mcp__bom__rate_parts" \
    --output-format text </dev/null 2>&1 || echo "!! przebieg zakończony kodem $?"
  echo "── $(date -Is) koniec · w zleceniach: $(pending_work)"
} >>"$LOG" 2>&1

if [ "$(wc -l <"$LOG")" -gt 2000 ]; then
  tail -n 1000 "$LOG" >"$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi
