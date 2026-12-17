#!/usr/bin/env bash
# HTTPS für Bunker Nautilus über Tailscale Serve – einmal am Pi ausführen:  bash <Nautilus-Ordner>/tools/https.sh
# Ergebnis: https://<pi-name>.<tailnet>.ts.net  (nur im eigenen Tailscale-Netz sichtbar, nicht im Internet).
# Die alte Adresse http://<tailscale-ip>:8000 funktioniert weiter (Kurzbefehle müssen nichts ändern).
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "❌ Keine .env gefunden – bitte im MyWeb-Ordner ausführen."; exit 1; }
# Ausgabe auch in eine Datei – im Bunker-Terminal bricht die Verbindung beim Neustart am Ende ab
mkdir -p logs; LOG="logs/https-einrichtung.txt"; exec > >(tee "$LOG") 2>&1
echo "($(date '+%d.%m.%Y %H:%M') – diese Ausgabe steht auch in $PWD/$LOG)"
# Wert aus der .env lesen – ohne Anführungszeichen, Leerzeichen und Windows-Zeilenenden ('8000' → 8000)
envval() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- | tr -d "\"' \r" || true; }
PORT=$(envval MYWEB_PORT); PORT=${PORT:-8000}
case "$PORT" in *[!0-9]*|"") echo "❌ MYWEB_PORT in der .env ist keine Zahl: $PORT"; exit 1;; esac

echo "🔎 Prüfe Tailscale …"
command -v tailscale >/dev/null || { echo "❌ tailscale ist nicht installiert."; exit 1; }
DNS=$(tailscale status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
[ -n "$DNS" ] || { echo "❌ Kein Name im Tailnet – in der Tailscale-Verwaltung „MagicDNS“ einschalten."; exit 1; }
echo "   Name im Tailnet: $DNS"

echo "🔎 Prüfe, ob MyWeb lokal erreichbar ist (127.0.0.1:$PORT) …"
if ! curl -s -o /dev/null --max-time 5 "http://127.0.0.1:$PORT/manifest.webmanifest"; then
  echo "❌ MyWeb antwortet nicht auf 127.0.0.1:$PORT."
  echo "   Läuft schon BunkerOS V6.3 oder neuer? Falls ja, einmal neu starten: sudo systemctl restart myweb – dann nochmal."
  echo "   Diagnose: sudo journalctl -u myweb -n 30 --no-pager | grep -i 'zugang\|error'"
  exit 1
fi

# Pi-hole ab Version 6 belegt sonst Port 443 mit einem eigenen Zertifikat („pi.hole“) – dann antwortet er statt Tailscale
if command -v pihole-FTL >/dev/null && sudo pihole-FTL --config webserver.port 2>/dev/null | grep -q '443'; then
  echo "🛡️ Pi-hole belegt Port 443 – beschränke ihn auf Port 80 (Oberfläche bleibt unter http://<pi>/admin) …"
  sudo pihole-FTL --config webserver.port '80o,[::]:80o' >/dev/null
  sudo systemctl restart pihole-FTL
  sleep 3
fi

echo "🔐 Richte Tailscale Serve ein (falls Tailscale nach einer Freischaltung fragt: Link öffnen, HTTPS erlauben, dann hier weiter) …"
sudo tailscale serve --bg "$PORT"
URL="https://$DNS/"

TSIP=$(tailscale ip -4 | head -1)
echo "🔎 Teste $URL (direkt über $TSIP, unabhängig von der Namensauflösung) …"
CODE=$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 --resolve "$DNS:443:$TSIP" "${URL}manifest.webmanifest" || echo "000")
if [ "$CODE" != "200" ]; then
  echo "⚠️  Antwort $CODE – das erste Zertifikat kann eine Minute dauern. Später nochmal testen: curl -I ${URL}manifest.webmanifest"
fi

echo "📝 Trage die neue Adresse in die .env ein (Sicherung: .env.vor-https) …"
cp .env .env.vor-https
if grep -q '^MYWEB_DASHBOARD_URL=' .env; then
  sed -i "s|^MYWEB_DASHBOARD_URL=.*|MYWEB_DASHBOARD_URL=$URL|" .env
else
  # Endet die .env ohne Zeilenumbruch, zuerst einen anhängen – sonst klebt die Adresse an der letzten Zeile
  [ -z "$(tail -c1 .env)" ] || echo >> .env
  echo "MYWEB_DASHBOARD_URL=$URL" >> .env
fi

cat <<TXT

✅ Fertig! Neue Adresse:  $URL

WICHTIG – damit die Geräte den Namen finden (Werbeblocker beantwortet alle Namensanfragen):
  Pi-hole öffnen → Einstellungen → Lokales DNS → DNS-Einträge →
  Domain: $DNS   IP: $TSIP   → Hinzufügen.

Am iPhone:
  0. In der Tailscale-App muss „Tailscale-DNS verwenden“ (Use Tailscale DNS) AN sein – sonst kennt das iPhone den Namen nicht.
  1. Die neue Adresse in Safari öffnen und anmelden.
  2. Teilen → „Zum Home-Bildschirm“ (die alte App-Kachel danach löschen).
  3. Darstellung neu wählen (sie gilt je Adresse) und unter System → „Ohne Passwort öffnen“ einen neuen Link erzeugen.

MyWeb startet jetzt neu, damit Mitteilungen und Links die neue Adresse verwenden.
(Über das Bunker-Terminal bricht die Verbindung dabei ab – das ist normal. Nachlesen: cat $PWD/logs/https-einrichtung.txt)
TXT
sleep 3
sudo systemctl restart myweb
