#!/usr/bin/env bash
# HobbyLab Bench — installer for Linux (Debian, Ubuntu, Mint and similar).
#
# Run it as the person who will use the bench, NOT with sudo (it asks for the
# password itself when it needs it):
#     bash install-linux.sh
#
# What it does:
#   1. installs python3-venv and adds you to the groups for cameras (video)
#      and USB serial devices (dialout) — the only steps that need sudo,
#   2. a private Python environment with the program's packages,
#   3. the program in ~/.local/share/hobbylab-bench/app,
#   4. a user service that starts with the computer (systemd --user),
#   5. "HobbyLab Bench" in the applications menu,
#   6. opens the program's window: http://127.0.0.1:8094/ — paste the code
#      and the hub address from the hub there.
# Running it again updates the program and keeps its settings.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$HOME/.local/share/hobbylab-bench"
APP="$ROOT/app"
VENV="$ROOT/venv"
UNIT_DIR="$HOME/.config/systemd/user"

say()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31mBŁĄD / ERROR: %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" -ne 0 ] || fail "uruchom BEZ sudo, jako zwykły użytkownik / run WITHOUT sudo"
[ -d "$HERE/hobbylab_bench" ] || fail "uruchom skrypt z katalogu bench/ pobranego repozytorium"
command -v python3 >/dev/null || fail "brak python3 — zainstaluj: sudo apt install python3"

# --- 1. System packages and groups (sudo) -------------------------------------------
if ! python3 -c 'import ensurepip, venv' 2>/dev/null; then
    say "Instaluję python3-venv (poprosi o hasło) / installing python3-venv"
    sudo apt-get update -qq
    sudo apt-get install -y -qq python3-venv >/dev/null
fi
missing=""
for g in video dialout; do
    if getent group "$g" >/dev/null && ! id -nG "$USER" | tr ' ' '\n' | grep -qx "$g"; then
        missing="$missing $g"
    fi
done
if [ -n "$missing" ]; then
    say "Dodaję cię do grup:$missing (kamery i USB) — poprosi o hasło"
    for g in $missing; do sudo usermod -aG "$g" "$USER"; done
    relogin=1
fi

# --- 2. Python environment ---------------------------------------------------------
if [ ! -x "$VENV/bin/python" ]; then
    say "Tworzę środowisko Pythona / creating the Python environment"
    python3 -m venv "$VENV"
fi
say "Instaluję pakiety / installing packages"
"$VENV/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip
"$VENV/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade \
    websockets httpx fastapi uvicorn pystray pillow brother_ql

# --- 3. The program --------------------------------------------------------------------
systemctl --user stop hobbylab-bench 2>/dev/null || true
say "Kopiuję program do $APP"
mkdir -p "$APP"
rm -rf "$APP/hobbylab_bench"
cp -r "$HERE/hobbylab_bench" "$APP/"
find "$APP" -name __pycache__ -type d -prune -exec rm -rf {} +

# --- 4. Service ------------------------------------------------------------------------
mkdir -p "$UNIT_DIR"
cat > "$UNIT_DIR/hobbylab-bench.service" <<EOF
[Unit]
Description=HobbyLab Bench — this computer's link to HobbyLab Hub
After=network-online.target

[Service]
WorkingDirectory=$APP
ExecStart=$VENV/bin/python -m hobbylab_bench run
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now hobbylab-bench >/dev/null
# Keep it running when nobody is logged in (bench PC without a desktop).
loginctl enable-linger "$USER" 2>/dev/null || sudo loginctl enable-linger "$USER" 2>/dev/null || true

# --- 5. Menu entry -----------------------------------------------------------------------
(cd "$APP" && "$VENV/bin/python" -c 'from hobbylab_bench.tray import install_menu_entry; install_menu_entry()') \
    || echo "(wpis w menu pominięty / menu entry skipped)"

# --- 6. Check and open -----------------------------------------------------------------
ok=""
for _ in $(seq 1 20); do
    if python3 -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8094/", timeout=2)' 2>/dev/null; then ok=1; break; fi
    sleep 1
done
[ -n "$ok" ] || fail "program nie odpowiada. Dziennik: journalctl --user -u hobbylab-bench -n 50"

if ! command -v claude >/dev/null && [ ! -x "$HOME/.local/bin/claude" ]; then
    echo
    echo "Asystent potrzebuje Claude Code. Zainstaluj go poleceniem:"
    echo "    curl -fsSL https://claude.ai/install.sh | bash"
    echo "a potem uruchom raz 'claude' i zaloguj się."
fi

cat <<EOF

  ✔ HobbyLab Bench działa / is running.

    Okno programu / window:  http://127.0.0.1:8094/
    W hubie: Ustawienia → Moduły stołu → Dodaj stanowisko, a kod i adres huba wpisz w oknie programu.
    Bez pulpitu:  $VENV/bin/python -m hobbylab_bench pair http://ADRES-HUBA:8091 KOD
                  (uruchom w katalogu $APP), potem: systemctl --user restart hobbylab-bench
    Dziennik / logs:  journalctl --user -u hobbylab-bench -n 50
EOF
if [ -n "${relogin:-}" ]; then
    echo "    Kamery i urządzenia USB zadziałają po wylogowaniu i ponownym zalogowaniu."
fi
command -v xdg-open >/dev/null && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] \
    && xdg-open "http://127.0.0.1:8094/" >/dev/null 2>&1 || true
