# Werbeblocker (Pi-hole) für Bunker Nautilus

Pi-hole läuft als eigenes Programm auf demselben Pi wie Nautilus und blockt Werbung und Tracker für **alle**
Geräte – über Tailscale auch unterwegs. Nautilus zeigt die Statistik (Karte „Werbeblocker“), kann pausieren
(Dashboard, BIG Command) und meldet per Push, falls Pi-hole ausfällt.

Dauer: etwa 30 Minuten. Reihenfolge einhalten – zuerst der Pi, dann die Geräte.

---

## Teil 1 – Am Pi (einmalig)

**1. Nautilus aktualisieren** (Dashboard → System → „Nautilus aktualisieren“ oder BIG Command).

**2. Pi-hole installieren** – im Nautilus-Terminal (oder per SSH):

```
curl -sSL https://install.pi-hole.net | sudo bash
```

Das dauert am Pi 3 einige Minuten. Die Fragen des Installationsprogramms:

| Frage | Antwort |
|---|---|
| Hinweis „Static IP needed“ | einfach **OK** / **Continue** (wir nutzen Tailscale, die feste 100.x-Adresse reicht) |
| Interface | das, über das der Pi im Netz hängt: **wlan0** (WLAN) oder **eth0** (Kabel) |
| Upstream DNS Provider | **Quad9** (filtert zusätzlich Schadseiten) oder **Cloudflare** |
| Blocklists (StevenBlack) | **Yes** |
| Admin Web Interface / Web Server | **Yes** / **Yes** |
| Query Logging | **Yes** |
| Privacy mode | **0 – Show everything** (nur Du siehst es) |

Am Ende zeigt der Installer das **Admin-Passwort** an. Eigenes Passwort setzen:

```
sudo pihole setpassword
```

**3. Der Pi selbst soll Tailscale-DNS nicht benutzen** (sonst fragt er sich im Kreis selbst):

```
sudo tailscale set --accept-dns=false
```

**4. Pi-hole für Tailscale-Geräte öffnen** – im Browser `http://<Tailscale-IP des Pi>/admin` öffnen, anmelden,
oben rechts den Schalter von **„Basic“ auf „Expert“** stellen (sonst sind manche Optionen versteckt):
- **Settings → DNS → Interface settings → „Permit all origins“** wählen → **Save**.
  (Sonst beantwortet Pi-hole nur Anfragen aus dem Heimnetz. Sicher, solange Port 53 im Router **nicht**
  freigegeben ist – über Tailscale kommt nur Dein eigenes Netz an.)

**5. App-Passwort für Nautilus** – (Expert-Modus an) **Settings → Web interface / API →
„Configure app password“** → erzeugen und kopieren (wird nur einmal gezeigt). Falls der Knopf dort anders
heißt: in den Einstellungen nach „app password“ suchen. Notfalls geht auch das normale Admin-Passwort.

**6. In die .env eintragen** (`nano ~/bunker-nautilus/myweb/.env`, ans Ende):

```
MYWEB_PIHOLE_URL=http://127.0.0.1
MYWEB_PIHOLE_PASSWORD=<das App-Passwort>
```

Speichern (Strg+O, Enter, Strg+X) und Nautilus neu starten:

```
sudo systemctl restart myweb
```

Jetzt erscheint im Dashboard die Karte **„Werbeblocker“**.

> Falls „Pausieren“ eine Fehlermeldung bringt: in Pi-hole **Settings → All settings → Webserver and API →
> `webserver.api.app_sudo`** einschalten.

---

## Teil 2 – Tailscale: alle Geräte über den Pi (einmalig)

1. Am Computer **https://login.tailscale.com/admin/dns** öffnen.
2. **Nameservers → Add nameserver → Custom…** → `<Tailscale-IP des Pi>` eintragen → **Save**.
3. Den Schalter **„Override DNS servers“** (bzw. „Override local DNS“) **einschalten**.

Ab jetzt nutzt jedes Gerät mit eingeschaltetem Tailscale den Werbeblocker – zu Hause und unterwegs.

> **Wichtig:** Ist der Pi aus, finden diese Geräte keine Internetadressen mehr („kein Internet“), solange
> Tailscale an ist. Abhilfe: Tailscale am Gerät kurz ausschalten oder in der Admin-Konsole „Override“ aus.
> Nautilus schickt eine Mitteilung, wenn Pi-hole nicht mehr antwortet.

---

## Teil 3 – iPhone

1. **Tailscale-App** öffnen, verbunden sein (Schalter an).
2. In der App: Zahnrad/Einstellungen → **„Use Tailscale DNS“** muss **an** sein (Standard).
3. Damit es immer greift: in der Tailscale-App **„VPN On Demand“** einschalten
   (iPhone verbindet sich dann automatisch; der Akku merkt davon praktisch nichts).
4. **iCloud Privat-Relay** umgeht den Werbeblocker in Safari:
   **Einstellungen → [Dein Name] → iCloud → Privat-Relay → aus** (wenn Safari auch geblockt werden soll).
5. **Test:** in Safari z. B. `https://d3ward.github.io/toolz/adblock` öffnen – der Wert sollte deutlich
   steigen. In Nautilus taucht das iPhone bei „Geräte“ der Werbeblocker-Karte auf.

---

## Teil 4 – Windows-PC

1. **Tailscale für Windows** installieren (https://tailscale.com/download) und mit demselben Konto anmelden.
2. Tailscale-Symbol unten rechts (Infobereich) → **Preferences / Einstellungen** →
   **„Use Tailscale DNS settings“** angehakt lassen.
3. **„Sicheres DNS“ im Browser ausschalten** – sonst fragt der Browser am Pi vorbei:
   - **Edge:** Einstellungen → Datenschutz, Suche und Dienste → Sicherheit → **„Sicheres DNS verwenden“ aus**
   - **Chrome:** Einstellungen → Datenschutz und Sicherheit → Sicherheit → **„Sicheres DNS verwenden“ aus**
   - **Firefox:** Einstellungen → Datenschutz & Sicherheit → DNS über HTTPS → **Aus**
4. **Test** in PowerShell:
   ```
   ipconfig /flushdns
   nslookup doubleclick.net
   ```
   Antwort `0.0.0.0` = wird geblockt. ✓

---

## Teil 5 – Optional: Heimnetz ohne Tailscale (Fernseher, Konsole …)

Im Router unter DHCP/DNS die **Heimnetz-IP des Pi** als DNS-Server eintragen (im Router dem Pi vorher eine
feste IP / „DHCP-Reservierung“ geben). Zweiten DNS-Server **leer** lassen, sonst wird an Pi-hole vorbei gefragt.

---

## Alltag & Hilfe

| Problem | Lösung |
|---|---|
| Seite/App geht nicht (Gutschein-Links, Shopping-Apps) | BIG Command → **„Werbeblocker: 5 Min pausieren“**, oder im Dashboard pausieren. Dauerhaft erlauben: Pi-hole → **Domains → Allow** |
| „Kein Internet“ auf allen Geräten | Pi aus/abgestürzt → Tailscale am Gerät kurz aus; am Pi: `pihole status`, `pihole restartdns` |
| YouTube-Werbung bleibt | normal – kommt von denselben Servern wie die Videos (gilt für alle DNS-Blocker) |
| Pi-hole aktualisieren (ca. monatlich) | im Nautilus-Terminal: `pihole -up` |
| Sperrlisten auffrischen | `pihole -g` (macht Pi-hole wöchentlich selbst) |

**Nautilus:** Karte „Werbeblocker“ (geblockt heute, Anteil, Geräte, Top-Domains, Pausieren),
BIG GET „🛡️ Werbeblocker“, BIG Command „Werbeblocker: Status / 5 Min / 30 Min pausieren / einschalten“,
Push bei Ausfall und wenn er wieder läuft.
