#!/usr/bin/env bash
# Ersteinrichtung von Bunker Nautilus auf dem Raspberry Pi.
# Aufruf im Projektordner:  bash install.sh          (fragt alle Zugangsdaten im Terminal ab)
#                           bash install.sh --auto   (nur Benutzername + Passwort, der Rest im Browser-Assistenten)
set -euo pipefail
AUTO=0; [ "${1:-}" = "--auto" ] && AUTO=1

cd "$(dirname "$0")"
PROJECT_DIR="$(pwd)"

echo "==> 1/5  Systempakete (python3-venv)"
sudo apt-get update -qq
sudo apt-get install -y -qq python3-venv

echo "==> 2/5  Virtuelle Umgebung + Python-Pakete (dauert am Pi 3 ein paar Minuten)"
[ -d venv ] || python3 -m venv venv
venv/bin/pip install -q --upgrade pip
venv/bin/pip install -q -r requirements.txt

echo "==> 3/5  Zugangsdaten (.env)"
if [ -f .env ]; then
    echo "     .env ist schon vorhanden – wird nicht verändert (neu: python3 setup_env.py)."
elif [ "$AUTO" = "1" ]; then
    python3 setup_env.py --minimal </dev/tty
else
    python3 setup_env.py
fi

echo "==> 4/5  Verbindungstest der E-Mail-Postfächer"
[ "$AUTO" = "1" ] && echo "     (übernimmt der Assistent im Browser)" || venv/bin/python - <<'EOF'
import imaplib
import config
if not config.MAIL_ACCOUNTS:
    print("     Kein Postfach eingetragen.")
for a in config.MAIL_ACCOUNTS:
    try:
        m = imaplib.IMAP4_SSL(a["host"], a["port"], timeout=15)
        m.login(a["user"], a["password"])
        m.select("INBOX", readonly=True)
        found = m.search(None, "UNSEEN")[1]
        print(f"     {a['name']}: OK, ungelesen: {len((found[0] or b'').split()) if found else 0}")
        m.logout()
    except Exception as e:
        print(f"     {a['name']}: FEHLER – {e}")
EOF

echo "==> 5/5  systemd-Service einrichten und starten"
RUN_USER="$(id -un)"
sed -e "s|__USER__|${RUN_USER}|g" -e "s|__DIR__|${PROJECT_DIR}|g" myweb.service | sudo tee /etc/systemd/system/myweb.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable myweb
sudo systemctl restart myweb
sleep 3
systemctl --no-pager status myweb | head -n 5

HOST="$(venv/bin/python -c 'import config; print(config.HOST)')"
PORT="$(venv/bin/python -c 'import config; print(config.PORT)')"
echo
echo "🌊  Fertig! Nautilus läuft."
if [ "$HOST" = "0.0.0.0" ]; then
    echo "    Öffne im Browser (Handy oder PC im selben WLAN):"
    echo "      http://$(hostname).local:${PORT}/"
    for ip in $(hostname -I); do case "$ip" in *:*|100.*|172.17.*) ;; *) echo "      http://${ip}:${PORT}/";; esac; done
    echo "    Dort wartet der Einrichtungs-Assistent."
else
    echo "    Dashboard: http://${HOST}:${PORT}/"
fi
echo "    Logs ansehen: journalctl -u myweb -f"
