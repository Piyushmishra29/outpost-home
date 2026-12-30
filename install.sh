#!/bin/sh
# Sets up Outpost on Linux, a Raspberry Pi or a Mac. Safe to run again at any time.
set -eu
cd "$(dirname "$0")"
HERE=$(pwd -P)
SERVICE=yes HA=no OPEN=yes

usage() {
  cat <<TXT
Usage: ./install.sh [options]
  --with-home-assistant  also install Home Assistant (Linux with Docker, 64-bit)
  --no-service           don't start Outpost automatically with this computer
  --no-open              don't open a browser
  --uninstall            stop Outpost and remove its auto-start (your settings stay)
TXT
}
say() { printf '%s\n' "$*"; }
die() { printf '\n%s\n' "$*" >&2; exit 1; }

UNIT="$HOME/.config/systemd/user/outpost.service"
PLIST="$HOME/Library/LaunchAgents/home.outpost.plist"
OS=$(uname -s)

uninstall() {
  if [ -f "$UNIT" ]; then systemctl --user disable --now outpost.service 2>/dev/null || true; rm -f "$UNIT"; systemctl --user daemon-reload || true; fi
  if [ -f "$PLIST" ]; then launchctl unload "$PLIST" 2>/dev/null || true; rm -f "$PLIST"; fi
  say "Outpost is stopped. Your settings are still in ~/.outpost; delete that folder to remove everything."
  exit 0
}

for arg in "$@"; do
  case $arg in
    --with-home-assistant) HA=yes ;;
    --no-service) SERVICE=no ;;
    --no-open) OPEN=no ;;
    --uninstall) uninstall ;;
    -h|--help) usage; exit 0 ;;
    *) usage; die "Unknown option: $arg" ;;
  esac
done
[ "$(id -u)" != 0 ] || die "Please run this as your normal user, without sudo."

PY=
for name in python3 python3.13 python3.12 python3.11 python3.10 python3.9 python3.8 python3.7 python; do
  if command -v "$name" >/dev/null 2>&1 && "$name" -c 'import sys, sqlite3, ssl; sys.exit(sys.version_info < (3, 7))' 2>/dev/null; then
    PY=$(command -v "$name"); break
  fi
done
if [ -z "$PY" ]; then
  case $OS in
    Darwin) die "Outpost needs Python 3.7 or newer. Install it from https://www.python.org/downloads/ and run this again." ;;
    *) die "Outpost needs Python 3.7 or newer. On Raspberry Pi OS, Debian or Ubuntu:  sudo apt install python3" ;;
  esac
fi
say "Using $("$PY" --version) on $OS $(uname -m)."

# Stops keys or home addresses being committed by accident.
if [ -d .git ] && command -v git >/dev/null 2>&1; then git config core.hooksPath .githooks || true; fi

if [ "$HA" = yes ]; then
  [ "$OS" = Linux ] || die "On a Mac or Windows PC, run Home Assistant on a separate machine or in a virtual machine. See docs/home-assistant.md."
  [ "$("$PY" -c 'import struct; print(struct.calcsize("P") * 8)')" = 64 ] || die "Home Assistant needs a 64-bit system. Outpost still works here; run Home Assistant on another machine."
  command -v docker >/dev/null 2>&1 || die "Install Docker Engine first (https://docs.docker.com/engine/install/), then run this again."
  docker info >/dev/null 2>&1 || die "Docker is installed but you can't use it yet. Try:  sudo usermod -aG docker \$USER   then sign out and in again."
  if docker container inspect homeassistant >/dev/null 2>&1; then
    say "Home Assistant is already installed. Making sure it's running."
    docker start homeassistant >/dev/null
  else
    say "Installing Home Assistant. The first download is large, so this can take several minutes."
    mkdir -p "$HOME/homeassistant"
    docker run -d --name homeassistant --privileged --restart=unless-stopped --stop-timeout 60 \
      -e TZ="$(cat /etc/timezone 2>/dev/null || echo UTC)" -v "$HOME/homeassistant:/config" -v /run/dbus:/run/dbus:ro \
      --network=host ghcr.io/home-assistant/home-assistant:stable >/dev/null
  fi
  say "Home Assistant will be at http://localhost:8123. Create your account there first; it can take a few minutes to start."
fi

if [ "$SERVICE" = no ]; then
  say "Ready. Start Outpost with:  $PY -m outpost"
  exit 0
fi

case $OS in
  Linux)
    if ! systemctl --user show-environment >/dev/null 2>&1; then
      say "This system can't start Outpost by itself. Start it with:  cd '$HERE' && $PY -m outpost"
      exit 0
    fi
    mkdir -p "$(dirname "$UNIT")"
    cat > "$UNIT" <<TXT
[Unit]
Description=Outpost smart home dashboard
After=network-online.target

[Service]
WorkingDirectory=$HERE
ExecStart="$PY" -m outpost
Restart=always
RestartSec=5
NoNewPrivileges=true

[Install]
WantedBy=default.target
TXT
    systemctl --user daemon-reload
    systemctl --user enable outpost.service >/dev/null 2>&1
    systemctl --user restart outpost.service
    loginctl enable-linger "$(id -un)" 2>/dev/null || say "To start Outpost before anyone signs in, run:  sudo loginctl enable-linger $(id -un)"
    ;;
  Darwin)
    mkdir -p "$(dirname "$PLIST")" "$HOME/.outpost"
    "$PY" - "$PLIST" "$PY" "$HERE" "$HOME/.outpost/outpost.log" <<'TXT'
import plistlib, sys
path, python, here, log = sys.argv[1:]
with open(path, "wb") as f:
    plistlib.dump({"Label": "home.outpost", "ProgramArguments": [python, "-m", "outpost"], "WorkingDirectory": here,
                   "RunAtLoad": True, "KeepAlive": True, "StandardOutPath": log, "StandardErrorPath": log}, f)
TXT
    launchctl unload "$PLIST" 2>/dev/null || true
    launchctl load "$PLIST"
    ;;
  *) say "Start Outpost with:  $PY -m outpost"; exit 0 ;;
esac

tries=0
until "$PY" -c 'import socket; from outpost.store import Store; socket.create_connection(("127.0.0.1", Store().get("port")), 1).close()' 2>/dev/null; do
  tries=$((tries + 1))
  [ $tries -lt 30 ] || die "Outpost didn't start. Run '$PY -m outpost' to see why."
  sleep 1
done
"$PY" -m outpost setup-code
if [ "$OPEN" = yes ] && { [ "$OS" = Darwin ] || [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; }; then "$PY" -m outpost open || true; fi
