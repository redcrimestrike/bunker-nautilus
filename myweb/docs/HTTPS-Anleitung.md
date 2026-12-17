# 🔐 HTTPS für Bunker Nautilus (über Tailscale Serve)

**Warum?** Über `http://100.x.x.x:8000` startet das iPhone den Hintergrund-Helfer der App (Service Worker) nicht,
und manche Funktionen gibt es nur über HTTPS. Mit Tailscale Serve bekommt der Pi eine echte HTTPS-Adresse –
**nur in Deinem Tailscale-Netz sichtbar**, nicht im Internet, ohne Portfreigabe am Router.

## Einmalig in der Tailscale-Verwaltung (im Browser)

1. <https://login.tailscale.com/admin/dns> öffnen.
2. **MagicDNS** einschalten (falls noch aus).
3. Weiter unten **HTTPS Certificates → Enable HTTPS** einschalten.

## Am Pi (Terminal oder SSH)

```bash
bash ~/bunker-nautilus/myweb/tools/https.sh
```

Das Skript prüft alles, richtet `tailscale serve` ein (bleibt nach einem Neustart bestehen), trägt die neue Adresse als
`MYWEB_DASHBOARD_URL` in die `.env` ein (Sicherung: `.env.vor-https`) und startet MyWeb neu.

## Im Werbeblocker (Pi-hole) – wichtig!

Bei Bunker Nautilus beantwortet der Werbeblocker alle Namensanfragen der Geräte, und der Pi selbst fragt Tailscale
bewusst nicht (`--accept-dns=false`). Deshalb muss der neue Name dort eingetragen werden:

1. Pi-hole öffnen → **Einstellungen → Lokales DNS → DNS-Einträge** (englisch: *Settings → Local DNS → DNS Records*).
2. **Domain:** `<pi-name>.<tailnet>.ts.net` (zeigt das Skript an) · **IP:** die Tailscale-IP des Pi (`tailscale ip -4`).
3. **Hinzufügen**. Prüfen am Pi: `dig +short <pi-name>.<tailnet>.ts.net @127.0.0.1` → zeigt die IP.

**Pi-hole ab Version 6** bietet seine Oberfläche zusätzlich über HTTPS an und belegt damit Port 443 (Zertifikat
„pi.hole“) – dann antwortet er statt Tailscale. Das Skript beschränkt ihn deshalb auf Port 80; von Hand:
`sudo pihole-FTL --config webserver.port '80o,[::]:80o' && sudo systemctl restart pihole-FTL`.

## Am iPhone

0. In der Tailscale-App muss **„Tailscale-DNS verwenden“** (*Use Tailscale DNS*) **an** sein. Der Name `….ts.net`
   ist privat – nur Tailscale und Dein Pi-hole kennen ihn. Ist es aus, fragt das iPhone das normale Internet, und die
   App zeigt „Funkstille“. Die alte Adresse `http://100.x.x.x:8000` geht immer (sie braucht keinen Namen).
1. Die neue Adresse (`https://<pi-name>.<tailnet>.ts.net`) in Safari öffnen und anmelden.
2. Teilen → **Zum Home-Bildschirm**, die alte App-Kachel löschen.
3. Darstellung neu wählen (sie gilt je Adresse) und unter **System → Ohne Passwort öffnen** einen neuen Link erzeugen.

Die alte Adresse funktioniert weiter – Kurzbefehle müssen nicht geändert werden (dürfen aber).

## Rückgängig machen

```bash
sudo tailscale serve reset
cp ~/bunker-nautilus/myweb/.env.vor-https ~/bunker-nautilus/myweb/.env && sudo systemctl restart myweb
```
