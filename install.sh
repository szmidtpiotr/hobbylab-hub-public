#!/usr/bin/env bash
# HobbyLab Hub — server installer for Debian 12/13 and Ubuntu 22.04/24.04.
#
#   curl -fsSL https://raw.githubusercontent.com/szmidtpiotr/hobbylab-hub-public/main/install.sh | sudo bash
#
# Running it again updates the hub to the newest version and keeps the data.
# What it does:
#   1. installs Docker (from Docker's official script) and git, if missing,
#   2. downloads the code to /opt/hobbylab-hub (git clone, later git pull),
#   3. writes deploy/bom-agent/.env on the first run (address, random token),
#   4. builds and starts the hub with docker compose, waits until it answers,
#   5. prints the address to open in a browser.
#
# Settings (environment variables, optional):
#   HUB_DIR   where the code goes          (default /opt/hobbylab-hub)
#   HUB_REPO  which repository to download (default the public one)
#   HUB_PORT  port of the hub              (default 8091)

set -euo pipefail

HUB_DIR="${HUB_DIR:-/opt/hobbylab-hub}"
HUB_REPO="${HUB_REPO:-https://github.com/szmidtpiotr/hobbylab-hub-public.git}"
HUB_PORT="${HUB_PORT:-8091}"
DEPLOY="$HUB_DIR/deploy/bom-agent"

say()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31mBŁĄD / ERROR: %s\033[0m\n' "$*" >&2; exit 1; }

# --- 0. Checks -----------------------------------------------------------------
if [ "$(id -u)" -ne 0 ]; then
    fail "uruchom przez sudo / run with sudo:  sudo bash install.sh"
fi
. /etc/os-release 2>/dev/null || fail "nieznany system (brak /etc/os-release)"
case "${ID:-}:${ID_LIKE:-}" in
    debian:*|ubuntu:*|*:*debian*) ;;
    *) fail "obsługiwane są Debian i Ubuntu, a to jest: ${PRETTY_NAME:-?}" ;;
esac
[ "$(uname -m)" = "x86_64" ] || [ "$(uname -m)" = "aarch64" ] \
    || fail "potrzebny procesor 64-bitowy (x86_64 albo aarch64), a jest: $(uname -m)"
mem_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
[ "$mem_mb" -ge 1500 ] || fail "za mało pamięci: ${mem_mb} MB, potrzeba co najmniej 2 GB"
free_gb=$(df -Pk / | awk 'NR==2 {print int($4/1024/1024)}')
[ "$free_gb" -ge 5 ] || fail "za mało miejsca na dysku: ${free_gb} GB, potrzeba co najmniej 5 GB"

# --- 1. Docker and git -------------------------------------------------------------
export DEBIAN_FRONTEND=noninteractive
if ! command -v git >/dev/null || ! command -v curl >/dev/null; then
    say "Instaluję git i curl / installing git and curl"
    apt-get update -qq
    apt-get install -y -qq git curl ca-certificates >/dev/null
fi
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
    say "Instaluję Dockera (get.docker.com) / installing Docker — to potrwa kilka minut"
    curl -fsSL https://get.docker.com | sh >/dev/null
fi
systemctl enable --now docker >/dev/null 2>&1 || true
docker compose version >/dev/null 2>&1 || fail "Docker Compose nie działa po instalacji"

# --- 2. Code -----------------------------------------------------------------------
if [ -d "$HUB_DIR/.git" ]; then
    say "Pobieram nową wersję / updating code in $HUB_DIR"
    git -C "$HUB_DIR" pull --ff-only
else
    [ -e "$HUB_DIR" ] && [ -n "$(ls -A "$HUB_DIR" 2>/dev/null)" ] \
        && fail "$HUB_DIR istnieje i nie jest pusty — usuń go albo ustaw HUB_DIR=inny/katalog"
    say "Pobieram kod / downloading code to $HUB_DIR"
    git clone --depth 1 "$HUB_REPO" "$HUB_DIR"
fi

# --- 3. Settings (only on the first run) -------------------------------------------
ip_addr=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i=1;i<NF;i++) if ($i=="src") print $(i+1)}' | head -1)
ip_addr="${ip_addr:-$(hostname -I | awk '{print $1}')}"
if [ ! -f "$DEPLOY/.env" ]; then
    say "Tworzę ustawienia / writing $DEPLOY/.env"
    token=$(od -An -N20 -tx1 /dev/urandom | tr -d ' \n')
    sed -e "s|^PUBLIC_BASE_URL=.*|PUBLIC_BASE_URL=http://${ip_addr}:${HUB_PORT}|" \
        -e "s|^HUB_PUBLIC_URL=.*|HUB_PUBLIC_URL=http://${ip_addr}:${HUB_PORT}/hub|" \
        -e "s|^MCP_HTTP_TOKEN=.*|MCP_HTTP_TOKEN=${token}|" \
        "$HUB_DIR/.env.example" > "$DEPLOY/.env"
    chmod 600 "$DEPLOY/.env"
else
    say "Ustawienia już są — zostawiam / keeping existing $DEPLOY/.env"
fi
if [ "$HUB_PORT" != "8091" ]; then
    sed -i "s|- \"8091:8091\"|- \"${HUB_PORT}:8091\"|" "$DEPLOY/docker-compose.yml"
fi

# The service in the container runs as uid 1000 and writes only to data/.
mkdir -p "$DEPLOY/data"
chown -R 1000:1000 "$DEPLOY/data"

# --- 4. Build and start --------------------------------------------------------------
say "Buduję i uruchamiam huba / building and starting — pierwszy raz kilka minut"
cd "$DEPLOY"
docker compose up -d --build

say "Czekam, aż hub odpowie / waiting for the hub"
ok=""
for _ in $(seq 1 60); do
    if curl -fsS "http://127.0.0.1:${HUB_PORT}/health" >/dev/null 2>&1; then ok=1; break; fi
    sleep 2
done
[ -n "$ok" ] || fail "hub nie odpowiada po 2 minutach. Dziennik: cd $DEPLOY && docker compose logs --tail 50"

# --- 5. Done ------------------------------------------------------------------------
cat <<EOF

  ✔ HobbyLab Hub działa / is running.

    Otwórz w przeglądarce / open in a browser:
        http://${ip_addr}:${HUB_PORT}/hub/

    Dane / data:            $DEPLOY/data   (kopia: Ustawienia → Dane i kopie)
    Ustawienia / settings:  $DEPLOY/.env
    Aktualizacja / update:  uruchom ten sam skrypt jeszcze raz / run this script again
    Dziennik / logs:        cd $DEPLOY && sudo docker compose logs --tail 50

EOF
