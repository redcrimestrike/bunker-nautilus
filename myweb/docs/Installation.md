# Bunker: Nautilus installieren – Schritt für Schritt

Diese Anleitung geht davon aus, dass Du noch nie etwas am Raspberry Pi gemacht hast. Rechne mit etwa 30 Minuten.

## Was Du brauchst

- einen **Raspberry Pi** (3B oder neuer) mit Netzteil und einer microSD-Karte (16 GB oder mehr)
- einen PC oder Mac für die Vorbereitung
- optional: ein **iPhone** (für Kurzbefehle und Akkustand) und ein kostenloses **Tailscale**-Konto

## 1. Raspberry Pi OS auf die Karte

1. Lade den **Raspberry Pi Imager** herunter (raspberrypi.com/software) und starte ihn.
2. Gerät: Dein Pi-Modell · Betriebssystem: **Raspberry Pi OS Lite (64-bit)** · Speicher: Deine microSD-Karte.
3. Bei „Einstellungen bearbeiten“: Hostname (z. B. `nautilus`), **Benutzername und Passwort**, WLAN eintragen und unter
   „Dienste“ **SSH aktivieren**.
4. Schreiben, Karte in den Pi stecken, Strom anschließen und zwei Minuten warten.

## 2. Mit dem Pi verbinden

Am PC (Windows: PowerShell, Mac: Terminal):

```
ssh DEIN-BENUTZERNAME@nautilus.local
```

Beim ersten Mal mit `yes` bestätigen, dann Dein Passwort eingeben.

## 3. Nautilus installieren – ein Befehl

```
curl -fsSL https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/install.sh | bash
```

Das Skript
- installiert alles Nötige und lädt Nautilus nach `~/bunker-nautilus`,
- bietet **Tailscale** an (empfohlen) – es erscheint ein Link, den Du im Browser öffnest und Dich anmeldest,
- bietet **Pi-hole** (Werbeblocker) an – optional; der Pi-hole-Installer stellt ein paar Fragen, die Vorschläge passen,
- fragt einen **Benutzernamen und ein Passwort** für Nautilus (damit meldest Du Dich im Browser an),
- startet Nautilus und zeigt Dir am Ende die Adresse, z. B. `http://nautilus.local:8000/`.

## 4. Der Einrichtungs-Assistent

Öffne die angezeigte Adresse auf Handy oder PC (im selben WLAN). Nach der Anmeldung startet der Assistent:

1. **Willkommen** – Dein Name für Begrüßungen und Deine Zeitzone.
2. **Rundgang** – was Nautilus alles kann.
3. **Auswahl** – schalte ein, was Du willst. Alles lässt sich später im Menü unter **Module** ändern.
4. **Einrichtung** – nur das, was zu Deiner Auswahl passt:
   - **Tailscale**: prüfen, ob es läuft, und Nautilus danach nur noch über Tailscale erreichbar machen.
   - **Mitteilungen**: App *ntfy* installieren, den angezeigten Kanal abonnieren, Testmitteilung senden.
   - **Wetter-Orte** suchen und speichern.
   - **E-Mail**: Anbieter wählen, Adresse und **App-Passwort** eintragen, wird sofort getestet.
   - **Werbeblocker**: App-Passwort aus Pi-hole eintragen, wird sofort getestet.
   - **iPhone**: Schlüssel erzeugen und den Kurzbefehl „Nautilus Akku“ bauen (Anleitung im Assistenten).
5. **Fertig** – Nautilus startet einmal neu, damit alles gilt.

Den Assistenten erreichst Du jederzeit wieder unter `/einrichtung`.

## 5. Als App auf dem iPhone

In Safari die Nautilus-Adresse öffnen → Teilen → **Zum Home-Bildschirm**. Dann startet Nautilus wie eine App.

## 6. Updates

Neue Versionen erscheinen als **Veröffentlichung** (z. B. V1.1.1). Nautilus schaut regelmäßig nach und schickt Dir
eine Mitteilung. Einspielen: Dashboard → **System** → „Nautilus aktualisieren“ → **Jetzt aktualisieren**.
Nautilus ist danach etwa 15 Sekunden nicht erreichbar. Deine Daten und Einstellungen bleiben dabei unberührt.
Wer nicht selbst tippen will, setzt dort den Haken bei **Automatisch aktualisieren**.

## Wenn etwas nicht klappt

- **Seite lädt nicht:** Ist der Pi an und im selben WLAN? Nach „Nur noch über Tailscale“ brauchst Du auf dem Handy/PC
  die **Tailscale-App** (mit demselben Konto angemeldet).
- **Logs ansehen** (am Pi): `journalctl -u myweb -n 50`
- **Neu starten** (am Pi): `sudo systemctl restart myweb`
- **Einstellungen von Hand ändern:** Datei `~/bunker-nautilus/myweb/.env` (Vorlage mit allen Möglichkeiten: `.env.example`),
  danach neu starten.
