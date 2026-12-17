#!/usr/bin/env bash
# Bunker: Nautilus – Installation mit einem einzigen Befehl (auf dem Raspberry Pi, als normaler Benutzer):
#
#   curl -fsSL https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/install.sh | bash
#
# Lädt Nautilus nach ~/bunker-nautilus, bietet Tailscale und Pi-hole an, fragt Benutzername und Passwort
# und startet Nautilus als Dienst. Danach geht es im Browser mit dem Einrichtungs-Assistenten weiter.
set -euo pipefail

REPO="https://github.com/redcrimestrike/bunker-nautilus.git"
DIR="${NAUTILUS_DIR:-$HOME/bunker-nautilus}"

ask() {   # Fragen auch dann stellen, wenn das Skript über „curl … | bash“ läuft
    local answer=""
    read -r -p "$1 " answer </dev/tty || true
    echo "${answer:-$2}"
}

echo
echo "🌊  Bunker: Nautilus – Installation"
echo "    Ordner: $DIR"
echo

if [ "$(id -u)" = "0" ]; then
    echo "Bitte als normaler Benutzer starten (ohne sudo) – Nautilus fragt selbst nach, wenn es sudo braucht."
    exit 1
fi
if ! command -v apt-get >/dev/null; then
    echo "Dieses Skript ist für Raspberry Pi OS (oder Debian/Ubuntu) gedacht."
    exit 1
fi

echo "==> Grundpakete (git, python3-venv, curl)"
sudo apt-get update -qq
sudo apt-get install -y -qq git python3-venv curl

echo "==> Bunker: Nautilus herunterladen"
# Die neueste Veröffentlichung (z. B. V1.1.1) – gibt es noch keine, dann der aktuelle Stand
TAG="$(git ls-remote --tags --refs "$REPO" 'V*' 2>/dev/null | sed 's#.*refs/tags/##' | sort -V | tail -n 1 || true)"
if [ -d "$DIR/.git" ]; then
    if [ -n "$TAG" ]; then
        git -C "$DIR" fetch -q --depth 1 origin tag "$TAG" && git -C "$DIR" checkout -qf "$TAG"
    else
        git -C "$DIR" pull --ff-only
    fi
elif [ -n "$TAG" ]; then
    git clone -q --depth 1 --branch "$TAG" "$REPO" "$DIR"
else
    git clone -q --depth 1 "$REPO" "$DIR"
fi
echo "    Version: ${TAG:-neuester Stand}"

echo
echo "==> Tailscale (sicherer Zugriff von unterwegs – empfohlen)"
if ! command -v tailscale >/dev/null; then
    if [[ "$(ask 'Tailscale jetzt installieren? [J/n]' j)" =~ ^[JjYy] ]]; then
        curl -fsSL https://tailscale.com/install.sh | sh
    else
        echo "    Übersprungen – geht später auch, der Assistent im Browser erklärt es."
    fi
fi
if command -v tailscale >/dev/null && ! tailscale ip -4 >/dev/null 2>&1; then
    echo "    Gleich erscheint ein Link: im Browser öffnen und mit Deinem Konto anmelden."
    sudo tailscale up </dev/tty || echo "    Tailscale-Anmeldung später nachholen:  sudo tailscale up"
fi

echo
echo "==> Werbeblocker Pi-hole (optional)"
if ! command -v pihole >/dev/null; then
    if [[ "$(ask 'Pi-hole jetzt installieren? [j/N]' n)" =~ ^[JjYy] ]]; then
        echo "    Der Pi-hole-Installer stellt ein paar Fragen – die Vorschläge passen fast immer."
        curl -sSL https://install.pi-hole.net | bash </dev/tty || echo "    Pi-hole-Installation abgebrochen – geht später auch."
    else
        echo "    Übersprungen."
    fi
else
    echo "    Pi-hole ist schon installiert."
fi

echo
cd "$DIR/myweb"
bash install.sh --auto
