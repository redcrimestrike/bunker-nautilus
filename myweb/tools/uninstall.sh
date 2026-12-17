#!/usr/bin/env bash
# Bunker: Nautilus vom Raspberry Pi entfernen – am Pi als normaler Benutzer (ohne sudo):
#
#   bash ~/bunker-nautilus/myweb/tools/uninstall.sh            fragt nach, bietet vorher eine Sicherung an
#   bash ~/bunker-nautilus/myweb/tools/uninstall.sh --probe    zeigt nur, was passieren würde (löscht nichts)
#   bash ~/bunker-nautilus/myweb/tools/uninstall.sh --ja       ohne Rückfragen (mit Sicherung, Tailscale/Pi-hole bleiben)
#
# Entfernt: den Dienst „myweb“, den Nautilus-Ordner (Programm, Datenbank, Ablage, Einstellungen), den Helfer für die
# Temperatursteuerung samt sudo-Regel und – falls eingerichtet – HTTPS über Tailscale Serve.
# Tailscale und Pi-hole bleiben, außer Du sagst ausdrücklich Ja.
set -uo pipefail

PROBE=0; YES=0
for arg in "$@"; do
    case "$arg" in
        --probe|--probelauf) PROBE=1 ;;
        --ja|--yes) YES=1 ;;
        -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
        *) echo "Unbekannte Angabe: $arg  (erlaubt: --probe, --ja)"; exit 2 ;;
    esac
done

# Programmordner (enthält main.py) – das Skript liegt in <Programmordner>/tools
APP="${NAUTILUS_APP:-$(cd "$(dirname "$0")/.." && pwd)}"

# Das Skript löscht seinen eigenen Ordner – deshalb läuft es aus einer Kopie weiter
if [ -z "${NAUTILUS_UNINSTALL_COPY:-}" ] && [ "$PROBE" = 0 ]; then
    TMP="$(mktemp /tmp/nautilus-uninstall.XXXXXX)"
    cp "$0" "$TMP"
    NAUTILUS_UNINSTALL_COPY=1 NAUTILUS_APP="$APP" exec bash "$TMP" "$@"
fi
[ -n "${NAUTILUS_UNINSTALL_COPY:-}" ] && trap 'rm -f "$0"' EXIT

ask() {   # Frage über das Terminal – auch wenn das Skript per „curl … | bash“ läuft. Ohne Terminal gilt die Vorgabe.
    local answer=""
    if [ "$YES" = 1 ] || [ "$PROBE" = 1 ]; then echo "$2"; return; fi
    if (exec </dev/tty) 2>/dev/null; then read -r -p "$1 " answer </dev/tty || true; fi
    echo "${answer:-$2}"
}
run() {   # Befehl ausführen – im Probelauf nur anzeigen
    if [ "$PROBE" = 1 ]; then echo "     [Probelauf] $*"; else "$@"; fi
}
runq() {  # wie run, aber ohne Ausgabe des Befehls selbst
    if [ "$PROBE" = 1 ]; then echo "     [Probelauf] $*"; else "$@" >/dev/null 2>&1; fi
}
say() { echo "$@"; }

if [ "$(id -u)" = "0" ] && [ "$PROBE" = 0 ]; then
    say "Bitte als normaler Benutzer starten (ohne sudo) – das Skript fragt selbst nach, wenn es sudo braucht."
    exit 1
fi
if [ "$PROBE" = 0 ] && grep -qs "myweb.service" /proc/self/cgroup; then
    say "❌ Bitte nicht im Bunker-Terminal starten: Beim Entfernen hält Nautilus an – und das Terminal mit ihm."
    say "   Melde Dich per SSH am Pi an (ssh <name>@<pi-adresse>) und starte den Befehl dort."
    exit 1
fi
if [ ! -f "$APP/main.py" ] || [ ! -f "$APP/myweb.service" ]; then
    say "❌ In $APP liegt kein Bunker: Nautilus (main.py und myweb.service fehlen) – abgebrochen."
    exit 1
fi

# Was wird gelöscht? Bei der Installation per Einzeiler liegt Nautilus in ~/bunker-nautilus/myweb –
# dann geht der ganze Ordner ~/bunker-nautilus. Sonst nur der Programmordner selbst.
PARENT="$(dirname "$APP")"
TARGET="$APP"
if [ -d "$PARENT/.git" ] && [ -f "$PARENT/install.sh" ] && [ "$(basename "$APP")" = "myweb" ]; then
    TARGET="$PARENT"
fi
HOME_REAL="$(cd "$HOME" && pwd)"
case "$TARGET" in
    /|"$HOME_REAL"|/home|/root|/usr|/usr/*|/etc|/etc/*|/var|/boot|/boot/*) say "❌ Ordner $TARGET wird aus Sicherheitsgründen nicht gelöscht."; exit 1 ;;
esac

envval() { [ -f "$APP/.env" ] && grep -E "^$1=" "$APP/.env" | tail -1 | cut -d= -f2- | tr -d "\"'\r" || true; }
DB="$(envval MYWEB_DB_PATH)"; DB="${DB:-$APP/myweb.db}"; DB="${DB/#\~/$HOME}"
FILES="$(envval MYWEB_FILES_DIR)"; FILES="${FILES:-$APP/ablage}"; FILES="${FILES/#\~/$HOME}"
PORT="$(envval MYWEB_PORT)"; PORT="${PORT:-8000}"
inside() { case "$1" in "$TARGET"|"$TARGET"/*) return 0 ;; *) return 1 ;; esac; }

# Dienst gehört zu diesem Ordner?
UNIT=/etc/systemd/system/myweb.service
UNIT_OK=0
if [ -f "$UNIT" ]; then
    if grep -qFx "WorkingDirectory=$APP" "$UNIT"; then UNIT_OK=1; fi
fi
SERVE=0
if command -v tailscale >/dev/null 2>&1 && tailscale serve status 2>/dev/null | grep -q "127.0.0.1:$PORT\|localhost:$PORT"; then SERVE=1; fi

say
say "🌊  Bunker: Nautilus entfernen$( [ "$PROBE" = 1 ] && echo '  (Probelauf – es wird nichts gelöscht)')"
say
say "Das wird entfernt:"
if [ -f "$UNIT" ]; then
    if [ "$UNIT_OK" = 1 ]; then say "  • Dienst „myweb“ (startet nicht mehr mit dem Pi)"
    else say "  • (Dienst „myweb“ gehört zu einem anderen Ordner – bleibt)"; fi
fi
say "  • Ordner $TARGET – Programm, Datenbank, Ablage, Einstellungen (.env)"
[ -f "$DB" ] && ! inside "$DB" && say "  • Datenbank $DB"
[ -d "$FILES" ] && ! inside "$FILES" && say "  • Ablage $FILES"
[ -e /usr/local/sbin/myweb-power ] && say "  • Helfer für die Temperatursteuerung (/usr/local/sbin/myweb-power)"
[ -e /etc/sudoers.d/myweb-power ] && say "  • zugehörige sudo-Regel (/etc/sudoers.d/myweb-power)"
[ "$SERVE" = 1 ] && say "  • HTTPS über Tailscale Serve (Port $PORT)"
say
say "Das bleibt (außer Du willst es gleich mit entfernen): Tailscale, Pi-hole, git, python3-venv, curl."
say

if [ "$PROBE" = 0 ]; then
    if [ "$YES" = 0 ]; then
        CONFIRM="$(ask 'Wirklich alles entfernen? Zum Bestätigen ENTFERNEN eintippen:' '')"
        if [ "$CONFIRM" != "ENTFERNEN" ]; then say "Abgebrochen – es wurde nichts verändert."; exit 0; fi
    fi
    say "==> sudo wird gebraucht (Dienst und Systemdateien):"
    sudo -v || { say "❌ Ohne sudo geht es nicht – abgebrochen, nichts verändert."; exit 1; }
fi

say
say "==> 1/6  Dienst anhalten"
if [ "$UNIT_OK" = 1 ]; then
    run sudo systemctl stop myweb
    runq sudo systemctl disable myweb
else
    say "     (kein passender Dienst)"
fi

say "==> 2/6  Sicherung"
BACKUP=""
if [[ "$(ask 'Vorher eine Sicherung (Datenbank, Ablage, .env) in Deinen Home-Ordner legen? [J/n]' j)" =~ ^[JjYy] ]]; then
    BACKUP="$HOME/nautilus-sicherung-$(date +%Y-%m-%d-%H%M).tar.gz"
    ITEMS=()
    [ -f "$DB" ] && ITEMS+=("$DB")
    for x in "$DB-wal" "$DB-shm"; do [ -f "$x" ] && ITEMS+=("$x"); done     # noch nicht eingeschriebene Änderungen
    [ -d "$FILES" ] && ITEMS+=("$FILES")
    [ -f "$APP/.env" ] && ITEMS+=("$APP/.env")
    if [ "${#ITEMS[@]}" = 0 ]; then
        say "     Nichts zu sichern."; BACKUP=""
    elif [ "$PROBE" = 1 ]; then
        say "     [Probelauf] Sicherung nach $BACKUP: ${ITEMS[*]}"
    else
        # Pfade ohne führendes „/“ – zurückspielen später mit:  tar -xzf <Sicherung> -C /
        if (umask 077 && tar -czf "$BACKUP" -C / "${ITEMS[@]#/}"); then
            say "     ✅ $BACKUP ($(du -h "$BACKUP" | cut -f1)) – enthält Passwörter aus der .env, gut aufbewahren."
        else
            say "❌ Sicherung fehlgeschlagen – abgebrochen. Nautilus startet wieder."
            [ "$UNIT_OK" = 1 ] && sudo systemctl enable --now myweb >/dev/null 2>&1
            exit 1
        fi
    fi
else
    say "     Ohne Sicherung."
fi

say "==> 3/6  Systemdateien"
if [ "$UNIT_OK" = 1 ]; then
    run sudo rm -f "$UNIT"
    run sudo systemctl daemon-reload
fi
if [ -x /usr/local/sbin/myweb-power ]; then
    # Falls die Temperatursteuerung gerade Dienste angehalten oder Kerne abgeschaltet hat: zurück auf normal
    runq sudo -n /usr/local/sbin/myweb-power services start
    CORES="$(nproc --all 2>/dev/null || echo 4)"; [ "$CORES" -gt 4 ] && CORES=4
    runq sudo -n /usr/local/sbin/myweb-power cores "$CORES"
    runq sudo -n /usr/local/sbin/myweb-power governor ondemand
fi
[ -e /usr/local/sbin/myweb-power ] && run sudo rm -f /usr/local/sbin/myweb-power
[ -e /etc/sudoers.d/myweb-power ] && run sudo rm -f /etc/sudoers.d/myweb-power
if [ "$SERVE" = 1 ]; then
    runq sudo tailscale serve --https=443 off || runq sudo tailscale serve reset
fi
say "     erledigt"

say "==> 4/6  Daten außerhalb des Ordners"
if [ -f "$DB" ] && ! inside "$DB"; then
    case "$DB" in *.db) run rm -f "$DB" "$DB-wal" "$DB-shm" "$DB-journal" ;; *) say "     $DB sieht nicht wie eine Datenbank aus – bleibt." ;; esac
fi
if [ -d "$FILES" ] && ! inside "$FILES"; then
    case "$FILES" in "$HOME_REAL"/?*) run rm -rf "$FILES" ;; *) say "     $FILES liegt außerhalb Deines Home-Ordners – bleibt." ;; esac
fi
say "     erledigt"

say "==> 5/6  Ordner $TARGET"
cd / || true
run rm -rf "$TARGET"
if [ "$PROBE" = 0 ] && [ -e "$TARGET" ]; then
    run sudo rm -rf "$TARGET"      # z. B. Dateien, die ein Werkzeug mit sudo angelegt hat
fi
say "     erledigt"

say "==> 6/6  Tailscale und Pi-hole"
if command -v tailscale >/dev/null 2>&1; then
    if [[ "$(ask 'Tailscale auch entfernen? (Nur wenn Du es sonst nicht brauchst) [j/N]' n)" =~ ^[JjYy] ]]; then
        runq sudo tailscale logout
        run sudo apt-get remove -y -qq tailscale
    else
        say "     Tailscale bleibt."
    fi
fi
if command -v pihole >/dev/null 2>&1; then
    if [[ "$(ask 'Pi-hole auch entfernen? (Der Pi-hole-Assistent fragt dann selbst nach) [j/N]' n)" =~ ^[JjYy] ]]; then
        if [ "$PROBE" = 1 ]; then say "     [Probelauf] pihole uninstall"; else pihole uninstall </dev/tty || say "     Pi-hole-Entfernung abgebrochen."; fi
    else
        say "     Pi-hole bleibt."
    fi
fi

say
if [ "$PROBE" = 1 ]; then
    say "Probelauf beendet – es wurde nichts verändert."
    exit 0
fi
say "✅ Bunker: Nautilus ist entfernt."
[ -n "$BACKUP" ] && say "   Sicherung: $BACKUP"
cat <<'TXT'

Was Du sonst noch aufräumen kannst (liegt nicht auf dem Pi):
  • iPhone: Nautilus-Symbol vom Home-Bildschirm, Kurzbefehle und Automationen, ntfy-Kanal
  • PC: Aufgabe „Nautilus Akku“ löschen  →  schtasks /Delete /TN "Nautilus Akku" /F   und den Ordner C:\Nautilus
  • Pi-hole (falls er bleibt): unter Lokales DNS den Eintrag für den Nautilus-Namen löschen
  • Tailscale-Verwaltung: den Pi entfernen, falls Du ihn dort nicht mehr brauchst
TXT
