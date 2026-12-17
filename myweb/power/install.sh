#!/bin/bash
# Einmalig ausführen (im Projektordner):  sudo bash power/install.sh
# Erlaubt MyWeb, den Taktmodus umzustellen – und sonst nichts.
set -euo pipefail

if [ "$(id -u)" != "0" ]; then
    echo "Bitte mit sudo starten:  sudo bash $0"
    exit 1
fi
DIR="$(cd "$(dirname "$0")" && pwd)"
USER_NAME="${SUDO_USER:-$(stat -c %U "$DIR")}"

# Hilfsprogramm an einen Ort, den nur root ändern darf
install -o root -g root -m 755 "$DIR/myweb-power" /usr/local/sbin/myweb-power

# sudo-Regel: genau dieses eine Programm, ohne Passwort
TMP="$(mktemp)"
echo "$USER_NAME ALL=(root) NOPASSWD: /usr/local/sbin/myweb-power" > "$TMP"
visudo -cf "$TMP" >/dev/null
install -o root -g root -m 440 "$TMP" /etc/sudoers.d/myweb-power
rm -f "$TMP"

echo "Fertig: MyWeb darf jetzt den Taktmodus umstellen."
echo "Aktueller Modus: $(cat /sys/devices/system/cpu/cpufreq/policy0/scaling_governor 2>/dev/null || echo unbekannt)"
