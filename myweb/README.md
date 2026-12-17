# Bunker: Nautilus – Kontrollzentrale (Raspberry Pi 3)

Kleiner FastAPI-Server, der Statuswerte von Geräten sammelt (SQLite), Wetter für Deine Orte
sowie ungelesene E-Mails anzeigt, bei niedrigem Akku eine Warn-Mail schickt und Notizen sowie eine
gemeinsame Zwischenablage für alle Geräte bereitstellt. Er lauscht **nur auf der Tailscale-IP** und ist mit HTTP Basic Auth geschützt.

## Struktur

```
myweb/
├── main.py              # App-Einstieg, bindet die Router ein, startet uvicorn
├── utils.py             # Zeit-/Zahlenformate auf Deutsch
├── config.py            # liest .env (Zugangsdaten, DB-Pfad)
├── database.py          # SQLite-Verbindung + Tabellen-Schema
├── auth.py              # HTTP Basic Auth oder Anmelde-Link
├── routers/
│   ├── battery.py       # POST/GET /battery
│   ├── weather.py       # GET /weather
│   ├── email.py         # /email (JSON: Übersicht, Liste, Mail, gelesen/ungelesen)
│   ├── mail.py          # /mail (Mails im Browser lesen)
│   ├── notes.py         # /notes
│   ├── clipboard.py     # /clipboard
│   ├── system.py        # GET /system (Pi-Status als JSON)
│   ├── texts.py         # …/text-Abfragen für Kurzbefehle, Morgenbericht
│   ├── terminal.py      # /terminal (Nautilus-Terminal + Schnellbefehle)
│   ├── login.py         # /open/… (Anmelde-Link), /system/tokens (Kurzbefehl-Schlüssel)
│   ├── files.py         # /files (Datei-Ablage)
│   ├── shortcuts.py     # /shortcuts (Menüs für die schlauen Kurzbefehle BIG GET / BIG POST)
│   ├── tasks.py         # /tasks (Aufgabenliste mit Erinnerung)
│   ├── budget.py        # /budget (Haushaltsbuch)
│   ├── habits.py        # /habits (Gewohnheiten)
│   ├── updates.py       # /update (Nautilus aktualisieren)
│   ├── power.py         # /power (Temperatur & Betrieb)
│   └── dashboard.py     # GET /  (HTML)
├── services/
│   ├── weather.py       # Open-Meteo-Abfrage, Orte in LOCATIONS
│   ├── weather_alerts.py # Wetterwarnungen (Gewitter, Sturm, Starkregen, Glatteis, Schnee, Frost, Hitze)
│   ├── watch.py         # Wächter: Internet, Speicher, Sicherheit
│   ├── rain.py          # Regen-Radar (15-Minuten-Vorhersage)
│   ├── evening.py       # Abendbericht (Tagesabschluss)
│   ├── weekly.py        # Wochenrückblick
│   ├── files.py         # Datei-Ablage (Ordner "ablage", bei Updates geschützt)
│   ├── when.py          # versteht Zeiten wie „morgen 9“ oder „in 30 min“
│   ├── budget.py        # Haushaltsbuch: „12,50 Mittagessen“ → Betrag + Kategorie
│   ├── habits.py        # Gewohnheiten, Serien, Erinnerung
│   ├── email_inbox.py   # IMAP-Abfrage (nur lesend)
│   ├── mailer.py        # SMTP-Versand (Warnungen)
│   ├── alerts.py        # Akku-Warnungen
│   ├── system.py        # Pi-Status (Temperatur, RAM, SD, Strom)
│   ├── report.py        # lesbare Texte + Morgenbericht
│   ├── scheduler.py     # Morgenbericht, Erinnerungen, Wetterwarnungen, Gewohnheiten-Erinnerung
│   ├── terminal.py      # dauerhafte Shell-Sitzung (pty)
│   ├── battery_stats.py # Ladeprognose, Akku-Gesundheit
│   ├── battery_probe.py # Akkustandschätzung: Schätzproben & Korrekturfaktor
│   ├── notify.py        # Push (ntfy) / Mail
│   ├── updater.py       # Selbst-Update von GitHub
│   ├── power.py         # Taktmodi, Automatik, Ruhemodus, Temperaturverlauf
│   └── cache.py         # Zwischenspeicher für externe Dienste
├── templates/
│   ├── dashboard.html
│   ├── page.html        # Grundgerüst für Unterseiten
│   ├── mail_list.html
│   ├── mail_message.html
│   └── terminal.html
├── static/xterm/        # xterm.js (lokal mitgeliefert, MIT-Lizenz)
├── static/app.css       # gemeinsames Design (hell/dunkel)
├── static/dashboard.js  # Bedienung des Dashboards
├── static/history.js    # Akku-Verlauf-Diagramm (reines SVG, keine Bibliothek)
├── requirements.txt
├── install.sh           # Ersteinrichtung mit einem Befehl
├── power/               # Hilfsprogramm zum Umschalten des Taktmodus (einmalig: sudo bash power/install.sh)
├── setup_env.py         # fragt Zugangsdaten ab und schreibt die .env
├── .env.example
└── myweb.service        # systemd-Unit
```

Einen neuen Bereich (z. B. `/strom`) fügst Du so hinzu: `routers/strom.py` mit einem
`APIRouter(prefix="/weather", dependencies=[Depends(require_auth)])` anlegen, eventuell eine Tabelle
in `database.py` → `SCHEMA` ergänzen und in `main.py` mit `app.include_router(strom.router)` einbinden.

## Endpunkte

| Methode | Pfad       | Beschreibung                                   |
|---------|------------|------------------------------------------------|
| POST    | `/battery` | `{"device", "battery", "timestamp"?, "charging"?}` – Zeit optional (sonst jetzt), `charging` = lädt (true/false, „Ja“/„Nein“) |
| GET     | `/battery` | neuester Eintrag pro Gerät (JSON-Liste)        |
| GET     | `/weather` | aktuelles Wetter + heute/morgen je Ort         |
| GET     | `/email`   | pro Postfach: ungelesene Mails + 5 neueste     |
| GET     | `/notes`   | alle Notizen (neueste zuerst)                  |
| POST    | `/notes`   | `{"text": "…"}` → neue Notiz                   |
| DELETE  | `/notes/{id}` | Notiz löschen                               |
| GET     | `/clipboard` | Verlauf der Zwischenablage (max. 50)         |
| GET     | `/clipboard/latest` | neuester Eintrag als reiner Text      |
| POST    | `/clipboard` | `{"text": "…", "device": "iPhone"}`          |
| DELETE  | `/clipboard/{id}` | Eintrag löschen                         |
| GET     | `/battery/history?hours=24` | Akku-Verlauf pro Gerät (max. 90 Tage) |
| GET     | `/email/messages?account=0&unread=false` | neueste Mails eines Postfachs |
| GET     | `/email/{postfach}/{uid}` | eine Mail mit Text und Anhang-Liste |
| POST    | `/email/{postfach}/{uid}/seen` | `{"seen": true/false}` – (un)gelesen markieren |
| GET     | `/mail`    | Posteingang im Browser                         |
| GET     | `/system`  | Pi-Status als JSON                             |
| POST    | `/report/send` | Morgenbericht sofort per Mail schicken     |
| GET     | `/`        | Dashboard (lädt sich alle 60 Sekunden neu)     |

**Als lesbarer Text** (ideal für Kurzbefehle/Siri): `/system/text`, `/battery/text`,
`/weather/text`, `/weather/warnings/text`, `/tasks/text`, `/tasks/reminders/text`, `/budget/text`, `/habits/text`, `/notes/text`, `/email/text`, `/email/latest/text` (neueste ungelesene Mail), `/report/text` (ganzer Morgenbericht),
`/clipboard/latest`.

Alle Endpunkte verlangen Basic Auth. Der Zeitstempel muss ISO-8601 **mit Zeitzone** sein.

Test mit curl:

```bash
curl -u BENUTZER:PASSWORT -X POST http://<tailscale-ip>:8000/battery \
  -H "Content-Type: application/json" \
  -d '{"battery": "71%", "device": "iPhone", "timestamp": "2026-09-27T17:58:00+02:00"}'

curl -u BENUTZER:PASSWORT http://<tailscale-ip>:8000/battery
```

## 🪄 Einrichtungs-Assistent

Neue Installationen (`install.sh --auto`, aufgerufen vom Ein-Befehl-Installer im Repo) schreiben eine minimale `.env`
mit `MYWEB_HOST=0.0.0.0` (im Heimnetz erreichbar) und `MYWEB_SETUP=1`. Solange der Assistent nicht abgeschlossen ist,
leitet `/` nach **`/einrichtung`** weiter (`/?skip=1` = später). Schritte: Name & Zeitzone, Rundgang, Modul-Auswahl,
Einrichtung (Tailscale prüfen und Nautilus auf die Tailscale-Adresse umstellen, ntfy mit Testmitteilung, Wetter-Orte über
die Ortssuche von Open-Meteo, E-Mail mit Verbindungstest, Pi-hole mit Test, Kurzbefehl-Schlüssel), Abschluss mit Neustart.
Geschrieben werden nur erlaubte Schlüssel (`services/envfile.py`), nie Benutzername oder Passwort.

## 🧩 Module

Jeder Bereich lässt sich auf der Seite **`/module`** (Menü „Module“) einzeln ein- und ausschalten:
Geräte & Akkus, Aufgaben, Gewohnheiten & Tauch-Welt, Adventkalender & Geburtstag, Haushaltsbuch, Notizen,
Zwischenablage, Dateien, Wetter, E-Mail, Fußstapfen, Werbeblocker, Wächter, Berichte und das Terminal im Browser
(anfangs aus). Dashboard, Pi-Status, Temperatur und System sind immer an.

- **Aus:** Karten, Menüpunkte, Kurzbefehl-Punkte und Berichtsteile verschwinden, Hintergrund-Aufgaben ruhen, die
  Schnittstellen des Moduls antworten mit 404. Die Daten bleiben erhalten.
- **Entfernen:** zusätzlich werden die Daten des Moduls gelöscht (Sicherheitswort „ENTFERNEN“). Die Programmdateien
  bleiben liegen, damit Updates funktionieren.
- Technik: `services/modules.py` (wer gehört wozu), Zustand in der Tabelle `meta` (Schlüssel `modules`),
  Schnittstelle `GET /modules`, `PUT /modules/{key}` (`{"on": true|false}`), `POST /modules/{key}/remove`
  (`{"confirm": "ENTFERNEN"}`) – Schalten nur aus der Oberfläche heraus (Kopfzeile `X-MyWeb: 1`).

## Installation am Pi

**Schnellweg:** `cd ~/bunker-nautilus/myweb && bash install.sh` erledigt alles unten automatisch
(Pakete, venv, `.env` per Abfrage, Postfach-Test, systemd-Service).
Die `.env` lässt sich jederzeit mit `python3 setup_env.py` neu erstellen.

Manuell:

```bash
cd ~/bunker-nautilus/myweb
sudo apt update && sudo apt install -y python3-venv
python3 -m venv venv
venv/bin/pip install --upgrade pip
venv/bin/pip install -r requirements.txt

cp .env.example .env
nano .env            # MYWEB_USERNAME und MYWEB_PASSWORD eintragen, speichern: Strg+O, Enter, Strg+X
chmod 600 .env

# Kurzer Testlauf (Strg+C zum Beenden):
venv/bin/python main.py
```

## Als systemd-Service

```bash
sudo cp myweb.service /etc/systemd/system/myweb.service
sudo systemctl daemon-reload
sudo systemctl enable --now myweb
systemctl status myweb          # läuft er?
journalctl -u myweb -f          # Logs live ansehen
```

Nach Code-Änderungen: `sudo systemctl restart myweb`.

## Wetter

Kommt kostenlos und ohne API-Schlüssel von [Open-Meteo](https://open-meteo.com). Beide Orte werden
mit einer einzigen Anfrage geholt und 15 Minuten zwischengespeichert. Ist das Netz kurz weg, zeigt
das Dashboard die letzten bekannten Werte. Weitere Orte trägst Du in `services/weather.py` → `LOCATIONS` ein.

## E-Mail

Die Postfächer werden per IMAP **nur lesend** abgefragt (nichts wird als gelesen markiert), alle 5 Minuten.
Das erste Postfach steht unter `MYWEB_IMAP_*`, weitere unter `MYWEB_IMAP2_*`, `MYWEB_IMAP3_*` usw.
Ein Postfach ohne Host, Benutzer oder Passwort wird einfach ausgeblendet.

**Gmail** (`imap.gmail.com`):
1. Bestätigung in zwei Schritten aktivieren (<https://myaccount.google.com/security>).
2. Unter <https://myaccount.google.com/apppasswords> ein App-Passwort erstellen.
3. Das 16-stellige Passwort **ohne Leerzeichen** eintragen.

**iCloud / Apple** (`imap.mail.me.com`):
1. Auf <https://account.apple.com> anmelden → „Anmeldung und Sicherheit“ → „App-spezifische Passwörter“.
2. Ein neues Passwort erstellen (Name z. B. „Bunker Nautilus Pi“).
3. Das Passwort **mit Bindestrichen** (`xxxx-xxxx-xxxx-xxxx`) eintragen.
4. Als Benutzer die volle Adresse (`name@icloud.com`) verwenden. Klappt das nicht, nur den Teil vor dem `@` probieren.

Andere Anbieter: Host anpassen (z. B. `outlook.office365.com`, `imap.gmx.net`).

## Akku-Warnung per E-Mail

Fällt ein Gerät auf `MYWEB_BATTERY_ALERT` % (Standard 20) oder darunter, geht **eine** Mail an
`MYWEB_ALERT_TO`. Die nächste Warnung für dieses Gerät kommt erst, nachdem es zwischendurch wieder
auf mindestens 10 Prozentpunkte über der Schwelle geladen war. Gesendet wird über iCloud
(`smtp.mail.me.com`) mit den Zugangsdaten des iCloud-Postfachs – dafür ist nichts extra einzutragen.

Testmail: `venv/bin/python -m services.mailer`

## Neu: Prognose, Akku-Gesundheit, Aufgaben, Antworten, Push, Updates

- **Ladeprognose** pro Gerät („leer in ≈ 5 Std“ / „voll in ≈ 40 Min“) aus den letzten Meldungen.
- **Akku-Gesundheit:** Ø Verbrauch im Akkubetrieb (%/Std) diese Woche vs. Vorwoche, Reichweite
  einer Ladung, Ladezyklen der letzten 30 Tage. Text: `/battery/health/text`.
- **Gerät meldet sich nicht:** Push nach `MYWEB_SILENT_HOURS` Stunden Funkstille, und wenn es wieder da ist.
- **Aufgaben** (`/tasks`): anlegen, abhaken, löschen; Siri: `GET /tasks/text`, Kurzbefehl: `POST /tasks {"text": "…"}`.
- **Antworten** direkt in der Mail-Ansicht – über iCloud, Ablage in „Gesendet“, Original als beantwortet markiert.
- **Push über ntfy:** alle Warnungen; der Morgenbericht kommt per Mail plus Push-Hinweis.
  - **Antippen führt ans Ziel:** jede Mitteilung öffnet die passende Karte im Dashboard (Akku → Geräte, Wetter → Wetter …).
  - **Berichte (Morgen, Abend, Woche):** die Mitteilung zeigt schon das Wichtigste; Antippen öffnet die Mail direkt in
    der iOS-Mail-App (`message://`-Link; die Mail muss dort schon angekommen sein). `MYWEB_REPORT_CLICK=dashboard` öffnet
    stattdessen Nautilus.
  - **Nachtruhe** (`MYWEB_QUIET_HOURS=22-7`): Unwichtiges kommt nachts ohne Ton; echte Warnungen weiterhin laut.
  - **Zusätzlich:** 🔌 „Laden nicht vergessen“ (schlau: ½ Std nach der gelernten Schlafenszeit, wenn der Akku bis zum
    Aufstehen voraussichtlich unter `MYWEB_CHARGE_REMINDER_BELOW=40` % fällt; `MYWEB_CHARGE_REMINDER=auto|22:15|aus`) ·
    🔋 „reicht heute wohl nicht“ (tagsüber, wenn der Akku vor der gewohnten Schlafenszeit leer wäre) · 🪫 Akku laut Schätzung unter der Warnschwelle · ⬆️ Update verfügbar · 🔄 Pi wurde neu gestartet.
- **Nautilus aktualisieren:** Knopf im Bereich „System“ – lädt den neuesten Stand von GitHub, prüft den Code,
  sichert die alten Dateien (`.update/sicherung`), ersetzt nur Geändertes, installiert neue Pakete und startet
  neu. `.env`, Datenbank und `venv` bleiben unangetastet.

## Schlaue Kurzbefehle (BIG GET / BIG POST)

Die Menüs kommen vom Pi – neue Funktionen erscheinen automatisch, ohne den Kurzbefehl umzubauen.
- `GET /shortcuts/get` → Menüzeilen · `POST /shortcuts/get {"text": Auswahl}` → Antwort als Text
- `GET /shortcuts/post` → Menüzeilen · `POST /shortcuts/post/questions {"text": Auswahl}` → Fragen (je Zeile eine)
- `POST /shortcuts/{get|post|command}/title {"text": Auswahl}` → Titel fürs Eingabe-Fenster (z. B. „✅ Aufgabe (2 Fragen):“
  samt Zeilenumbruch). Im Kurzbefehl als Variable **Titel** speichern; in „Nach Eingabe fragen“ als Eingabeaufforderung
  **Titel** und direkt dahinter **Wiederholungsobjekt** (beides als blaue Variablen-Blasen) einsetzen.
- `POST /shortcuts/post {"text": Auswahl, "answers": "Antwort1\nAntwort2", "clipboard": "…"}` → Bestätigung als Text
  – als **Formular** mit Datei-Feld `datei` (Header `X-MyWeb: 1`) für „📷 Foto auf den Pi“ / „📁 Datei auf den Pi“
  – das Feld `datei` muss vom **Typ „Datei“** sein (nicht „Text“); sonst sagt der Pi genau, was fehlt
  (als JSON gesendet · Feld fehlt · als Text angekommen · Variable leer) und schreibt es ins Protokoll.
- BIG GET zeigt die 5 neuesten Dateien als „📥 Name“ – Antippen liefert die Datei selbst (Vorschau, Sichern, Teilen)


**Aufteilung (kompakt – jeder Punkt liefert alles zu seinem Thema):**
- **BIG GET:** ⭐ Überblick (das Wichtigste in ein paar Zeilen), Akku (Stand, Prognose, Zustand, Treffsicherheit),
  Aufgaben (mit Erinnerungen), Clipboard holen, Dateien, Gewohnheiten, Haushaltsbuch, Mails (Zähler + neueste Mail),
  Notizen, Tagesbericht (vormittags Morgen-, ab 14 Uhr Abendbericht), Wetter (inkl. Warnungen und Regen),
  Wochenrückblick – sowie Werbeblocker, wenn eingerichtet. Neueste Dateien am Ende.
- **BIG POST:** Aufgabe (zweite Frage „Erinnern?“ darf leer bleiben), Ausgabe / Einnahme, Notiz, Clipboard senden,
  Foto/Datei auf den Pi, Gewohnheit abhaken, Bericht senden (morgen · abend · woche), Akkustandschätzung.
- **BIG Command:** Nautilus aktualisieren, Updates suchen (mit Protokoll), Nautilus neu starten,
  Modus ändern (auto · kühl · ausgewogen · leistung · brutal · normal), Pi-Status (Status, Temperatur, Wächter),
  Terminal-Befehl, Test-Mitteilung (normal · akku), Werbeblocker (status · pause 5 · pause 30 · an · aus).

Fragen mit „(leer = …)“ dürfen leer bleiben. Frühere Menünamen (z. B. „Akkustand“, „Modus: Kühl“) funktionieren
weiter, falls ein eigener Kurzbefehl sie fest verwendet.

### BIG Command einrichten (Kurzbefehle-App)
Am einfachsten als Kopie von BIG POST – der Aufbau ist genau gleich, nur die Adressen enden auf `command`:
1. Kurzbefehl **BIG POST** lange drücken → **Duplizieren**, die Kopie in **BIG Command** umbenennen.
2. In der Kopie die drei Adressen ändern: `…/shortcuts/post` → `…/shortcuts/command` (Menü laden),
   `…/shortcuts/post/questions` → `…/shortcuts/command/questions`, `…/shortcuts/post` (Senden) → `…/shortcuts/command`.
   Header (`Authorization` mit Deinem Schlüssel bzw. der Variablen) bleiben unverändert.
3. Datei-Auswahl und Zwischenablage werden in BIG Command nicht gebraucht – sie stören aber auch nicht.
4. Im Menü-Kurzbefehl **BIG Boss** (der zu BIG GET und BIG POST weiterleitet) einen weiteren Menüpunkt
   **BIG Command** anlegen: Aktion „Kurzbefehl ausführen“ → BIG Command.

Update übers iPhone: BIG Command → **⬆️ Nautilus aktualisieren**. Ist schon alles aktuell, kommt „✅ Schon aktuell“.
Sonst lädt der Pi die neue Version, meldet „Fertig!“ (oder „läuft noch“) und schickt das Ergebnis zusätzlich als
Mitteilung. Danach startet Nautilus von selbst neu und ist nach etwa 20 Sekunden wieder erreichbar.

## Abendbericht

Täglich um 19:30 per Mail (plus Push-Hinweis) – der Tagesabschluss: heute erledigte Aufgaben und
Erinnerungen bis morgen, Gewohnheiten, Ausgaben des Tages, Akkus (mit „heute Nacht anstecken“-Hinweis),
Wetter für morgen, Pi & Wächter. Zeit ändern: `MYWEB_EVENING_REPORT=19:00` (`aus` = keiner).
Jederzeit: `GET /report/evening/text`, sofort senden: `POST /report/evening/send`.

## Wochenrückblick

Sonntags um 20:00 per Mail (plus Push-Hinweis): Haushaltsbuch, Gewohnheiten, erledigte Aufgaben,
Akkus, Pi-Temperatur, Internet, Speicher, Sicherheit. Zeit ändern: `MYWEB_WEEKLY_REPORT=18:00` (`aus` = keiner).
Jederzeit: `GET /report/weekly/text`, sofort senden: `POST /report/weekly/send`.

## Regen-Radar

Push kurz bevor es zu regnen beginnt („Regen in Berlin in etwa 20 Minuten“), einmal pro Schauer, nur 7–22 Uhr.
Grundlage: Open-Meteo-Kurzfristvorhersage in 15-Minuten-Schritten. Orte: standardmäßig alle Wetter-Orte, z. B. nur Berlin: `MYWEB_RAIN_PLACES=Berlin`
(`aus` = abgeschaltet), Zeitraum: `MYWEB_RAIN_HOURS=7-22`. Abfrage: `GET /rain/text`.

## Datei-Ablage

Fotos, PDFs & Co. im Dashboard hochladen (antippen oder hineinziehen) oder vom iPhone über das Teilen-Menü:
`POST /files` mit der Datei als Anfragetext und Header `X-MyWeb: 1` (Name optional: `?name=…`).
Abholen: `GET /files/{id}`, neueste Datei `GET /files/latest`, Liste `GET /files` bzw. `/files/text`.
Bis 200 MB pro Datei (`MYWEB_FILES_MAX_MB`), mindestens 1 GB bleibt auf der SD-Karte frei.
Die Dateien liegen im Ordner `ablage/` – Updates lassen ihn in Ruhe.

## Wächter

- **Internet:** jede Minute ein Verbindungstest; nach einem Ausfall (ab 2 Minuten) kommt ein Push mit der Dauer.
- **Speicher:** Push, wenn die SD-Karte fast voll ist, schreibgeschützt wird oder Lesefehler meldet.
- **Sicherheit:** Push bei 5 falschen Passwörtern in 10 Minuten, bei neuen Geräten (nach 24 h Lernphase),
  bei jeder SSH-Anmeldung (`MYWEB_SSH_LOGIN_PUSH=aus` zum Abschalten) und bei SSH-Fehlversuchen.
  Für SSH und Lesefehler braucht Bunker Nautilus Leserechte fürs Systemprotokoll:
  `sudo usermod -aG systemd-journal $USER`, danach den Pi neu starten.
Abfrage: `GET /watch/text`.

## Akkumesser

- **Stand jetzt:** Ist die letzte Meldung älter als 15 Minuten, rechnet Bunker Nautilus mit dem gelernten Verbrauch
  hoch („≈ 55 %, gemeldet 70 % vor 3 Std“) – bis zu 24 Stunden lang.
- **Lädt?** Am besten im Kurzbefehl mitschicken (`"charging": true/false`), sonst wird es aus dem Verlauf erkannt.
- **Prognose mit Uhrzeit:** „leer gegen 21:30“, „lädt · voll gegen 23:10“. Laden wird realistisch gerechnet:
  schnell bis 80 %, danach langsamer – beides lernt Bunker Nautilus pro Gerät aus den letzten 30 Tagen.
  „(Ø)“ heißt: aus Durchschnittswerten statt aus frischen Messungen.
- **Voll-Push:** „iPad ist voll geladen“ (nicht zwischen 22 und 7 Uhr). Abschalten: `MYWEB_BATTERY_FULL_PUSH=aus`.
- Akkuwerte dürfen „71“, „71 %“, „71,5“ oder „0,71“ sein. Meldungen älter als 400 Tage werden aufgeräumt.


**Prognose nach Tageszeit:** Der Pi lernt für jedes Gerät den Verbrauch je Tagesstunde (jüngere Tage zählen mehr,
Halbwertszeit 7 Tage) – nachts im Standby ist er meist viel kleiner als tagsüber. Schätzung „jetzt“ und „leer gegen …“
werden damit in 10-Minuten-Schritten durchgerechnet; frisch gemessenes Tempo (letzte 3 Std) fließt anfangs mit ein und
klingt dann aufs Profil ab. Laden in drei Abschnitten: bis 80 % schnell, bis 95 % langsamer, die letzten Prozent am langsamsten.
Das gelernte Profil zeigt die Karte „Akku-Gesundheit“ als kleines Balkendiagramm.

**Auslöser-Meldungen (für höchste Genauigkeit):** Der Kurzbefehl kann mitschicken, warum er meldet
(`trigger`: `schwelle`, `auf Video`, `zu Video` …). Der Pi verfolgt damit ganze Verläufe („Video läuft seit 20 Min“),
kennt den Verbrauch je App-Gruppe und weiß durch Schwellen-Automationen, wie tief der Akku höchstens gefallen sein
kann. Einrichtung Schritt für Schritt: **docs/Akku-Automationen.md**. Im Test sinkt der Fehler damit von ≈ 2,1 %
auf ≈ 0,6 %.

**Benutzung oder Herumliegen (Meldepausen-Modell):** Liegt ein Gerät herum, meldet es sich meist nicht – und
verbraucht fast nichts. Der Pi lernt deshalb aus allen vergangenen Meldepausen, wie viel ein Gerät verliert, während es
schon so-und-so lange still ist (getrennt nach Tageszeit). Die Schätzung „jetzt ≈ …“ kommt daraus; das passt sich
von selbst an, egal ob Deine Kurzbefehle bei Benutzung oder zu festen Zeiten melden. Zusätzlich gelernt:
Verbrauch beim Herumliegen und in Benutzung (Karte „Akku-Gesundheit“) sowie „liegend hält er noch ≈ …“.
Die Plakette „liegt“ erscheint nach über einer Stunde Stille, „eben benutzt“ nach hohem Verbrauch bis zur letzten Meldung.
Im Test (3 Wochen simulierter Alltag) sank der Fehler der Schätzung „jetzt“ von ≈ 5 % auf ≈ 1,5 %, der Stand in
6 Stunden von ≈ 16 % auf ≈ 4 % daneben. Alte Korrekturfaktoren der Schätzproben wurden beim Umstieg zurückgesetzt.

## Kurzbefehl-Schlüssel (statt Passwort)

Im Dashboard unter **System → Kurzbefehl-Schlüssel** einen Schlüssel mit Namen (z. B. „iPhone“) erzeugen –
er wird **nur einmal** angezeigt. Im Kurzbefehl als Header `Authorization` = `Bearer bn_…` verwenden.
Vorteile gegenüber `Basic …` (nur umcodiertes Passwort): das echte Passwort muss nie aufs iPhone, jeder Schlüssel
ist einzeln widerrufbar, gespeichert wird nur ein Hash, „zuletzt benutzt“ ist sichtbar. Basic Auth funktioniert weiter.

## Akkustandschätzung (Schätzproben)

Im Dashboard unter **Geräte → 🎯 Akkustandschätzung** pro Gerät einschalten und Uhrzeiten wählen
(Standard: 09:00, 13:00, 17:00, 21:00). Zur Uhrzeit hält der Pi seine Schätzung fest und schickt einen Push
„Akkustandschätzung“ mit „Schätzung: ≈62 %“, der letzten Meldung, dem Verbrauch pro Stunde, der bisherigen
Treffsicherheit und bis wann die Antwort zählt. Antippen der Mitteilung startet direkt den Kurzbefehl „Nautilus Akku“.
Zusätzlich wählt der Pi bis zu zweimal täglich selbst einen Zeitpunkt für eine Probe (✨, `MYWEB_PROBE_EXTRA=2`, `0` = aus):
dann, wenn seine Schätzung gerade unsicher ist oder er zu dieser Tageszeit noch wenig weiß – nie in der Nachtruhe, nie
beim Laden, mit Abstand zu den geplanten Uhrzeiten. Gelernt wird ein Korrekturfaktor je Tagesabschnitt.
Der Pi unterscheidet **automatische Meldungen** (⏱ alle 2 Std, kommen auch wenn das Gerät nur liegt) von **Deinen
Antworten** (✋ – Du hattest das Gerät in der Hand); beides steht bei jedem Gerät und im Verlauf der Schätzproben.
Die nächste Meldung (bis 90 Min) wird mit der Schätzung verglichen; aus den Abweichungen lernt der Pi einen
Korrekturfaktor für den Verbrauch (z. B. ×1,3). Hat das Gerät gerade erst gemeldet, entfällt die Probe.
Später geantwortet? Die Schätzung wird auf den Zeitpunkt der Antwort weitergerechnet. Wurde zwischendurch geladen,
gilt die Probe als „gestört“ und zählt weder zur Treffsicherheit noch zum Lernen.
Name des Kurzbefehls: `MYWEB_BATTERY_SHORTCUT` (Standard „Nautilus Akku“). API: `GET/POST /battery/probe`.

## Ohne Passwort öffnen (Anmelde-Link)

Im Dashboard unter **System → Ohne Passwort öffnen** einen Link erzeugen. Wer ihn öffnet, ist auf
diesem Gerät ein Jahr lang angemeldet – ideal für einen Kurzbefehl „URL öffnen“ oder ein Lesezeichen am
Home-Bildschirm. „Neuer Link“ macht den alten Link und alle damit angemeldeten Geräte ungültig.
Den Link wie ein Passwort behandeln. Kurzbefehle mit Basic-Auth-Header funktionieren weiterhin.

## Aufgaben mit Erinnerung

Im Dashboard beim Anlegen auf die 🔔 tippen und Zeit wählen (oder „in 1 h“, „heute 18:00“,
„morgen 9:00“). Pünktlich kommt ein Push aufs iPhone. Per Kurzbefehl:
`POST /tasks` mit `{"text": "Paket abholen", "remind": "morgen 9"}`.
`remind` versteht ISO 8601 (Kurzbefehl: „Datum formatieren“ → ISO 8601), „morgen 9“, „heute 18:30“,
„übermorgen“, „Freitag 8 Uhr“, „14.10. 18:00“, „in 30 min“, „in 2 Stunden“ oder nur „20:00“.
Offene Erinnerungen: `GET /tasks/reminders/text`. War der Pi zur Erinnerungszeit aus, kommt sie nachträglich.

## Wetterwarnungen

Bunker Nautilus prüft alle 30 Minuten die Stundenvorhersage für Deine Wetter-Orte und schickt einmal
pro Wetterlage einen Push: ⛈️ Gewitter (mit Hagel/Sturmböen/Starkregen), 💨 Sturmböen ab 70 km/h,
🌧️ Starkregen (10 mm/h oder 25 mm in 6 h), 🧊 Glatteis, ❄️ Starker Schneefall, 🥶 Frost, 🥵 Hitze ab 30 °C.
Frost, Hitze und Schnee kommen nur zwischen 7 und 21 Uhr. Abschalten: `MYWEB_WEATHER_ALERTS=aus`.
Abfrage: `GET /weather/warnings/text`, die Warnungen stehen auch in `/weather/text` und im Morgenbericht.

## Haushaltsbuch

Eine Zeile genügt: `POST /budget` mit `{"text": "12,50 Mittagessen"}`. Die Kategorie erkennt Bunker Nautilus
selbst (Billa → Lebensmittel, Kaffee → Essen & Trinken, Klimaticket → Mobilität …).
`+2000 Gehalt` oder `Einnahme 50 Flohmarkt` = Einnahme, `Ausgabe …` = immer Ausgabe, `#Freizeit` = Kategorie selbst wählen. Für frühere Tage: `gestern`, `vorgestern`, `am 3.12.`, `3.12.2026`, `vor 5 Tagen`,
`Montag` (der letzte) – oder im Dashboard 📅 antippen bzw. `"day": "JJJJ-MM-TT"` mitschicken. „3.12 Kaffee“ ohne Schlusspunkt
bleibt ein Betrag (3,12 €); Datum ohne Jahr in der Zukunft → voriges Jahr.
Übersicht: `GET /budget/text` (Siri) oder `GET /budget?month=2026-10` (JSON).
Monatsbudget mit Push bei 80 % und 100 %: `MYWEB_BUDGET_LIMIT=800` in der `.env`.

## 🌍 Fußstapfen (Standort vom iPhone)

Das iPhone schickt per Kurzbefehl-Automation regelmäßig seinen Standort: `POST /location` mit
`{"lat", "lon", "address", "city", "country"}` (Bearer-Schlüssel wie bei den Kurzbefehlen; deutsche
Kommazahlen gehen auch, ebenso ein Formular; `accuracy` ist freiwillig). Die Adresse ermittelt das iPhone selbst – an
fremde Dienste geht nichts. Kurzbefehl: „Aktuellen Ort abrufen“ → „Inhalte von URL abrufen“ (POST, JSON); als Werte die
Variable „Aktueller Ort“ antippen und Breitengrad, Längengrad, Straße, Ort, Region wählen.

- **Orte** werden aus den Punkten berechnet (Umkreis 150 m); ein Besuch = aufeinanderfolgende Punkte am selben Ort.
  „Zuhause“ wird anhand der Nachtpunkte erraten, bis Du es selbst benennst.
- **Seite `/fussstapfen`**: 3D-Weltkugel (globe.gl + three.js, liegen unter `static/vendor/`, Erdbild unter `static/globe/`)
  mit goldener Spur und leuchtenden Kugeln – je öfter, desto größer. Darunter: Orte (benennen, hinfliegen, alle Punkte
  dort löschen), Verlauf (Tag öffnen, Punkte auswählen und löschen, ganzen Tag löschen), Anleitung für die Automation.
- **Geräte-Karte**: letzter Standort, heute, Top-Orte, Knopf zur Weltkugel.
- **Kurzbefehle**: BIG GET „📍 Wo war ich?“, BIG POST „📍 Ort benennen“ (benennt den letzten Standort);
  Überblick und Berichte (Morgen: gestern, Abend: heute, Woche: Orte, km, neu entdeckt) haben eine 📍-Zeile.
- **API**: `GET /location/state`, `/location/globe`, `/location/days`, `/location/points?day=|place=`, `/location/text`,
  `POST /location/delete` (`ids` | `day` | `place`), `POST /location/name` (`name` + `place` oder `lat`/`lon`, sonst
  letzter Standort), `POST /location/unname`. Alles bleibt für immer, bis Du es löschst.

## 🔐 HTTPS

Über Tailscale Serve – Anleitung: [`docs/HTTPS-Anleitung.md`](docs/HTTPS-Anleitung.md), am Pi `bash ~/bunker-nautilus/myweb/tools/https.sh`.
MyWeb lauscht dafür zusätzlich auf `127.0.0.1` (abschaltbar mit `MYWEB_LOCAL_LISTEN=0`) und übernimmt hinter dem
Proxy die echte Geräte-Adresse aus `X-Forwarded-For` (nur von 127.0.0.1). Die alte http-Adresse funktioniert weiter.

## Menü

Leiste oben, Leiste unten und „Mehr“ ordnen sich nach Nutzung (`services/layout.py` → `NAV`): Unten bleiben „Übersicht“
links und „Mehr“ rechts fest, die drei Plätze dazwischen bekommen die meistgenutzten Bereiche, oben die ersten fünf, der Rest
steht im „Mehr“. Gezählt werden dieselben Besuche wie für die Karten-Anordnung (mit Vorsprung, damit nichts hin und her springt).

## Gewohnheiten (2.0 – abtauchen statt aufgeben)

Im Dashboard anlegen (z. B. „💧 Wasser trinken“) – unter „Tage, Erinnerungen, Warum …“ auch mit geplanten Tagen
(„Mo-Fr“, „Mo,Mi,Fr“, „Wochenende“), beliebig vielen Erinnerungszeiten („07:30, 20:00“) und einem „Warum“, das in den
Erinnerungen steht. Freie Tage brechen keine Serie. Abhaken geht für heute und gestern (ehrlich bleiben).

- **🌊 Tauchtiefe & Ränge:** Jeder erledigte Tag bringt 10 m + 1 m je Serientag (max. +20). Bonus: perfekter Tag +20 m,
  alles vor 12 Uhr +15 m, perfekte Woche +100 m, Meilensteine extra. Ränge vom Schiffsjungen bis zum Großadmiral (11.000 m),
  dazu Meereszonen von der Sonnenlichtzone bis zum Marianengraben.
- **🔥 Serien & Meilensteine:** 7, 14, 30, 50, 75, 100, 150, 200, 365 Tage (je Gewohnheit einmal, mit Bonus-Tiefe).
- **🧊 Streak-Freezer:** nur bei den Meilensteinen 7, 30, 75, 150, 365 (je Gewohnheit einmal), höchstens 3 auf Vorrat.
  Rettet einen verpassten Tag von gestern oder vorgestern (Dashboard-Knopf oder BIG POST „🧊 Streak-Freezer einsetzen“).
  Morgens kommt eine Mitteilung, wenn eine Serie gerissen und rettbar ist.
- **🔔 Erinnerungen:** je Gewohnheit eigene Zeiten; die letzte des Tages warnt deutlich, wenn eine Serie auf dem Spiel steht.
  Gewohnheiten ohne eigene Zeiten bekommen wie bisher die Sammel-Erinnerung (`MYWEB_HABIT_REMINDER=20:00` oder `=aus`).
- **🏅 Abzeichen:** z. B. Erster Haken, Eine Woche, Perfekte Woche, Frühaufsteher, Comeback, Retter, Volle Kühlbox.

Kurzbefehle: BIG GET „🎯 Gewohnheiten“ (Tiefe, Rang, Freezer, Missionen, Serien), BIG POST „🎯 Gewohnheit abhaken“,
„➕ Neue Gewohnheit“ und „🧊 Streak-Freezer einsetzen“. API: `GET /habits/state`, `POST /habits` (`text`, `days`,
`reminders`, `why`), `PATCH /habits/{id}`, `POST /habits/{id}/day`, `POST /habits/{id}/freeze`, `POST /habits/check`.

### Tauchen, Adventkalender & Geburtstag

- **🤿 Tauchgang:** jeden Tag drei Tagesaufgaben quer durch den Bunker (Gewohnheiten, Aufgaben, Notiz, Haushaltsbuch,
  Buch, Schatzkiste …) – je +20 m, alle drei = Tauchgang mit +50 m und manchmal einer Schatzkiste. Tauchgang-Serien zählen.
- **🛠️ U-Boot-Ausrüstung:** 12 Teile (Scheinwerfer, Sonar, Titanrumpf …), freigeschaltet über Tiefe, Serien, Fundstücke.
- **📖 Logbuch** (`/logbuch`): die letzten 14 Tage, Rekorde, Monatsbilanz und die Ausrüstung.
- **🧭 Expedition der Woche** (früher Wochen-Herausforderung) mit kleiner Geschichte.
- **🎄 Adventkalender** (1.–24. Dezember): 24 Türchen der „Weihnachtsfahrt der Nautilus“ mit Tiefsee-Fakten, Tauchmetern,
  Kisten (6., 12., 18., 24.) und am 24. einem Freezer; verpasste Türchen bis Silvester nachholbar; Mitteilung am Morgen.
- **🎂 Geburtstag:** in der System-Karte eintragen (TT.MM. oder TT.MM.JJJJ). Am Tag: Glückwunsch-Mitteilung, Gruß in der
  Startanimation, Banner mit Geschenk (+500 m, legendäre Kiste, Freezer, Abzeichen).
- **⚓ An Bord** (eigene Karte): Tiefe, Rang, Tauchgang, Expedition der Woche, Ausrüstung und Logbuch. Die Tiefe steht
  gleich auch oben im Schnellmenü und bei den Gewohnheiten (überall dieselbe Zahl); Freezer und Kisten bleiben bei den Gewohnheiten.
- **🎁 Kisten überall:** kleine Chance beim Erledigen einer Aufgabe (10 %), neuem Buch (8 %), Haushaltsbuch-Eintrag (6 %),
  Notiz (5 %) – fest je Eintrag (Hin- und Herklicken bringt nichts), höchstens 2 solche Funde am Tag.
- **Kurzbefehle:** BIG GET „⚓ An Bord“ (ersetzt „🤿 Taucher-Status“), im Dezember „🎄 Adventkalender“ (öffnet das heutige Türchen).
- **API:** `GET /dive`, `GET /dive/text`, `GET /advent`, `POST /advent/{tag}/open`, `GET|POST /birthday`, `POST /birthday/open`.

## Temperatur & Betrieb

Karte „Temperatur & Betrieb“ im Dashboard – vier Modi:

| Modus | Taktsteuerung | Wirkung |
|---|---|---|
| Leistung | ondemand | springt sofort auf 1,4 GHz (Standard des Pi) |
| Ausgewogen | conservative | taktet nur langsam hoch, bleibt meist niedrig |
| Kühl | powersave | fest 600 MHz bei niedrigerer Spannung – am kühlsten |
| Auto | wechselt selbst | ab 52 °C „Kühl“, unter 47 °C „Ausgewogen“ (Ziel ≈ 50 °C) – in der Heizsaison (Oktober bis April) jeweils 5 °C mehr: Ziel 55 °C |

Einmalig nötig (erlaubt Bunker Nautilus genau dieses Umschalten, sonst nichts):
`sudo bash ~/bunker-nautilus/myweb/power/install.sh`

**Brutales Kühlen (Notfall):** Ab 60 °C kommt eine Warnung aufs iPhone, ab 65 °C springt es automatisch an
(Mitteilung mit höchster Priorität) – außer gerade läuft ein Update (Bunker Nautilus, apt, dpkg, pip …), dann wartet es.
Es lässt nur das Lebensnotwendige laufen: 1 Prozessorkern, 600 MHz, Bluetooth/avahi/cups/Update-Timer u. Ä.
angehalten, Bunker Nautilus lädt kein Wetter und keine Mails neu. SSH, Tailscale, WLAN und Bunker Nautilus bleiben erreichbar.
Nach 10 Minuten unter 55 °C: Entwarnung, alles wird wiederhergestellt. Manuell gestartet (Knopf oder
`POST /power {"mode": "brutal"}`) bleibt es an, bis es beendet wird (`{"mode": "normal"}` oder Knopf).

**Ruhemodus:** Ohne Besuch, Kurzbefehl oder Akku-Meldung schaltet Bunker Nautilus nach 10 Minuten in den Ruhemodus
(Hintergrund-Prüfungen alle 2 statt 0,5 Minuten, im Modus „Kühl“ alle 5) und wacht beim nächsten Aufruf auf.
Ein Dashboard-Tab im Hintergrund lädt nicht mehr jede Minute neu.

Kurzbefehle: `GET /power/text` (Status zum Vorlesen), `POST /power` mit JSON `{"mode": "kuehl"}`
(auto, leistung, ausgewogen, kuehl), `GET /power/history?hours=24`.

## Akku-Verlauf

Im Dashboard unter den Geräten: ein Diagramm pro Gerät für 24 Stunden, 7 oder 30 Tage, mit Warngrenze.
Antippen bzw. mit der Maus darüberfahren zeigt die Werte, „Als Tabelle anzeigen“ listet sie auf.
Fehlen Meldungen länger, wird die Linie unterbrochen statt geraten.

## Mails lesen

„Posteingang öffnen“ in der E-Mail-Karte (oder `/mail`) zeigt die neuesten 30 Mails; ein Klick öffnet
die Mail. HTML-Mails werden als reiner Text angezeigt – ohne Bilder, Skripte oder Tracking-Pixel.
Öffnen ändert nichts am Postfach; „Als gelesen markieren“ tut es ausdrücklich.

## Morgenbericht

Täglich um `MYWEB_REPORT_TIME` (Standard `07:00`) kommt eine Mail an `MYWEB_REPORT_TO`
(Standard: wie die Akku-Warnungen) mit Wetter, Akkuständen, ungelesenen Mails, Notizen und Pi-Status.
War der Pi zu der Zeit aus, wird der Bericht bis zu 3 Stunden später nachgeholt.
Abschalten mit `MYWEB_REPORT_TIME=aus`. Sofort testen:
`curl -u BENUTZER:PASSWORT -X POST http://<tailscale-ip>:8000/report/send`

## Pi-Status

Das Dashboard zeigt CPU-Temperatur, Auslastung, Arbeitsspeicher, freien Platz auf der SD-Karte,
Laufzeit und Stromversorgung (Unterspannung/Drosselung über `vcgencmd`) – mit Warnhinweisen.

## Nautilus-Terminal (Steuerung)

**Einfügen vom iPhone:** Knopf „Einfügen“ (oben oder in der Tastenzeile) öffnet ein Textfeld – dort gedrückt halten → „Einsetzen“, dann „Einfügen“ oder „Einfügen & ausführen“.

Unter `/terminal` (Knopf „Nautilus-Terminal öffnen“ im Dashboard) läuft eine echte Kommandozeile auf dem Pi –
als der Benutzer, unter dem Nautilus läuft, ohne SSH. Die Sitzung bleibt bestehen: Seite schließen und wieder öffnen →
sofort wieder verbunden, inklusive Verlauf. „Neue Sitzung“ beendet sie und startet frisch.

Schnellbefehle (im Dashboard und im Terminal): Nautilus-Status/-Logs, Temperatur & Strom, Speicher,
Prozesse, Tailscale, System aktualisieren, Nautilus neu starten, Pi neu starten/ausschalten.
`sudo`-Befehle fragen im Terminal nach dem Pi-Passwort.

Sicherheit: Zugriff nur mit Dashboard-Login; die Verbindung braucht zusätzlich einen Einmal-Schlüssel,
den nur die eigene Seite abrufen kann, und fremde Webseiten werden abgewiesen. Die Werte aus der
`.env` sind in der Shell nicht sichtbar. Abschalten: `MYWEB_TERMINAL=aus`.


Die Shell läuft weiter, wenn das Fenster zu ist – aber höchstens 2 Stunden ohne offenes Fenster, damit ein vergessenes
`top` oder `journalctl -f` den Pi nicht tagelang aufheizt. Der Schnellbefehl „Wärme-Check“ zeigt Temperatur und die
Prozesse, die gerade am meisten CPU brauchen; der Pi-Status zeigt zusätzlich, wie viel davon auf Nautilus selbst entfällt.

## Notizen und Zwischenablage

Beides geht direkt im Dashboard. Vom iPhone per Kurzbefehl:

- **Text an den Pi schicken:** „Zwischenablage abrufen“ → „Inhalte von URL abrufen“
  (`POST http://<tailscale-ip>:8000/clipboard`, JSON: `text` = Zwischenablage, `device` = iPhone,
  Header `Authorization`: Basic-Auth).
- **Text vom Pi holen:** „Inhalte von URL abrufen“ (`GET …/clipboard/latest`) → „In Zwischenablage kopieren“.
- **Notiz anlegen:** „Nach Eingabe fragen“ → `POST …/notes` mit JSON `text`.

## Darstellung & Geräte

Das Dashboard passt sich jedem Gerät an:
- **Handy hochkant:** Navigationsleiste unten (Übersicht, Geräte, Aufgaben, Wetter, Mehr), „Mehr“ als Blatt von unten.
- **Handy quer:** niedrige Kopfzeile, zwei Spalten, Leitsprüche ausgeblendet.
- **iPad / Tablet:** zwei Spalten statt einer.
- **Breitbild (ab 1440 px):** drei Spalten, ab 1900 px vier – mit etwas größerer Schrift.
- **Touch:** größere Tippflächen, Eingabefelder mit 16 px (kein ungewolltes Hineinzoomen am iPhone).
- **Als App am Home-Bildschirm** (Teilen → „Zum Home-Bildschirm“): eigener Name „Nautilus“, ohne Browserleisten.

Über das Paletten-Symbol oben rechts (oder **Mehr → Darstellung**) lässt sich pro Gerät einstellen:
Farbschema (Automatisch, Hell, Dunkel, Tiefsee = echtes Schwarz für OLED), Akzentfarbe, Schriftgröße, Dichte,
Navigation am Handy, Startanimation, Bewegungen, Leitsprüche und welche Karten angezeigt werden.
Gespeichert wird im Browser des jeweiligen Geräts – das iPhone kann anders aussehen als der Mac.

## Werbeblocker (Pi-hole)

Pi-hole läuft auf demselben Pi und blockt Werbung/Tracker für alle Geräte – über Tailscale auch unterwegs.
Einrichtung Schritt für Schritt (Pi, Tailscale, iPhone, Windows): **docs/Werbeblocker-Anleitung.md**.

**Pi als Exit-Node** (unterwegs in fremden WLANs den ganzen Verkehr verschlüsselt über den Pi schicken, Pi-hole filtert mit): **docs/Exit-Node.md**. Der Fehlerbericht zeigt den Status unter „Dienste → Exit-Node“.
In Nautilus: Karte „Werbeblocker“ (geblockt heute, Anteil, Geräte, Top-Domains, 5/30 Min pausieren),
BIG GET „🛡️ Werbeblocker“, BIG Command „Werbeblocker: Status / pausieren / einschalten“, Push bei Ausfall.
`.env`: `MYWEB_PIHOLE_URL=http://127.0.0.1`, `MYWEB_PIHOLE_PASSWORD=<App-Passwort>`. API: `GET /pihole`,
`GET /pihole/text`, `POST /pihole/blocking {"enabled": false, "minutes": 5}`.

## Hinweise

- **Schutz vor fremden Webseiten:** Ändernde Anfragen (POST/DELETE …) werden abgewiesen, wenn der Browser sie als
  seitenfremd kennzeichnet oder die Herkunft nicht Bunker Nautilus ist. Kurzbefehle schicken ihre Daten als JSON
  (BIG POST/BIG Command nehmen `text/plain` nicht mehr an).

- Der Server bindet an `MYWEB_HOST` (Tailscale-IP) und ist dadurch im Heimnetz **nicht** erreichbar.
  Die systemd-Unit wartet beim Booten, bis Tailscale seine IP hat. Deine Tailscale-IP siehst Du mit `tailscale ip -4`.
- Die Datenbank liegt standardmäßig als `myweb.db` im Projektordner (änderbar über `MYWEB_DB_PATH`).
- Swagger (`/docs`) ist absichtlich deaktiviert, weil es sonst ohne Login erreichbar wäre.
- Fehler beim Wetter- oder Mail-Abruf stehen im Log: `journalctl -u myweb -f`.

## Anordnung der Karten

Unter **Darstellung → Anordnung der Karten** (gilt für alle Geräte, am Pi gespeichert):
- **✨ Intelligent** (Standard): Was am häufigsten aufgesucht wird, rückt von selbst nach oben.
- **✋ Eigene**: Reihenfolge mit ▲ ▼ festlegen und speichern.

## App am Home-Bildschirm (PWA)

Safari → Nautilus öffnen → Teilen-Knopf → **„Zum Home-Bildschirm“**. Nautilus öffnet sich dann wie eine eigene App
(ohne Browserleiste, eigenes Symbol). Ist der Pi nicht erreichbar, zeigt die App den zuletzt geladenen Stand mit Hinweis.

## Statistik

`/statistik` (Menü „Mehr“ → Statistik): Haushaltsbuch (30 Tage, 6 Monate, Kategorien), Gewohnheiten, Akku je Gerät,
Pi-Temperatur, Internet und Werbeblocker im Rückblick.

## Werbeblocker: stärkere Sperrlisten

Karte „Werbeblocker“ → **„Weniger Tracking: stärkere Sperrlisten“**: empfohlene HaGeZi-Listen (Werbung & Tracking,
Schadseiten, Windows-/Office-Telemetrie, optional Apple-Telemetrie) per Haken hinzufügen oder wieder entfernen.
Braucht in Pi-hole `webserver.api.app_sudo` (wie das Pausieren).

## BunkerOS & Versionsnummern

Nautilus läuft auf **BunkerOS** – jede Aktualisierung hat eine Nummer **Vx.y.z** (Dashboard oben, System → Versionsverlauf,
BIG Command). Große Updates erhöhen x, mittlere y, kleine z (y und z jeweils 1–9). Liegen mehrere Updates bereit,
spielt „Nautilus aktualisieren“ sie alle auf einmal ein und zählt sie auf.

## Automatische Updates

Standardmäßig sieht der Pi alle 10 Minuten auf GitHub nach und spielt neue Versionen sofort selbst ein (rund um die Uhr).
Danach kommt eine Mitteilung „⬆️ BunkerOS Vx.y.z installiert (automatisch)“ mit allen Neuerungen. Schlägt ein Update fehl,
versucht er dieselbe Version erst nach einer Stunde erneut. Ein-/Ausschalten: Dashboard → System → „Automatisch
aktualisieren“ oder BIG Command → „🤖 Auto-Update“ (an · aus · leer = Status).

## Lademodell (lernt aus jedem Ladevorgang)

Laden wird getrennt vom Verbrauch gelernt (`services/charging.py`): Ladekurve in 5-%-Schritten, Netzteil nachts vs. tagsüber,
„Optimiertes Laden“ (Halt bei 80 % bis kurz vor dem Aufstehen, Uhrzeit gelernt) und eine eingestellte Ladegrenze.
Während des Ladens verfeinert jede Meldung das Tempo dieses Ladevorgangs. Simulation: Stand beim Laden im Schnitt
0,5–1,8 % daneben (vorher 4,4–8,2 %), „voll um“ auf ≈ 5 Minuten genau (vorher Stunden daneben).
Anzeige: Akku-Gesundheit, „Wie rechnet der Pi?“, BIG GET „🔋 Akku“ (🔌 Ladekurve), Wochenrückblick.

## Nutzungs-Signal, Wochentage, Stromsparmodus, Vorausschau, Alterung

- **Nutzungs-Signal** (`services/activity.py`): zählt je 10 Minuten die DNS-Anfragen eines Geräts bei Pi-hole (nur die
  Anzahl). Die Akkuschätzung lernt daraus „Grundverbrauch + Verbrauch je aktiver Stunde bzw. je 100 Anfragen“ und prüft
  im **Selbsttest** täglich, ob das besser trifft als das Pausen-Modell – danach richtet sich das Gewicht. Die Zuordnung
  Gerät ↔ Tailscale-Adresse lernt der Pi aus den Akku-Meldungen. Simulation: 2,42 % → 1,60 % daneben.
- **Wochentag-Profil:** Samstag/Sonntag werden getrennt von Werktagen gelernt; auch Schlafens-/Aufstehzeit.
- **Stromsparmodus:** Automation mit Eingabe `spar an` / `spar aus` (siehe docs/Akku-Automationen.md, Schritt 5).
- **Vorausschau:** Mitteilung „reicht heute wohl nicht“, wenn der Akku vor der gewohnten Schlafenszeit leer wäre.
- **Schlaue Lade-Erinnerung:** ½ Std nach der gelernten Schlafenszeit, nur wenn es bis zum Aufstehen knapp wird.
- **Akku-Alterung** (`services/battery_age.py`): Standby-Verbrauch und Ladetempo im Monatsvergleich, ab 2 Monaten.

## Startanimation (static/intro.js)

Physik-Simulation auf einer Zeichenfläche statt einzelner CSS-Effekte: Die Fahrtrichtung folgt der Neigung, das Boot schwimmt
auf den gezeichneten Wellen, Blasen steigen mit Auftrieb auf, Licht nimmt mit der Tiefe ab (Rot zuerst), der Scheinwerfer
beleuchtet Teilchen, Fische und den Grund, Sichtweite im Wasser begrenzt, Fische weichen aus, Quallen pulsieren voran.
Der Tiefenmesser zeigt die echte Tiefe; der Grund liegt genau dort, wo das Boot ankommt.

## Mitteilung bei neuer Mail

`services/mail_watch.py` sieht alle 3 Minuten in jedem Postfach nach neuen Mails (IMAP-UIDs). Neue, ungelesene Mails kommen
als Push „📬 Absender – Betreff“, ab vier auf einmal als Sammel-Mitteilung. Antippen öffnet die Mail in Bunker Nautilus.
Beim ersten Start wird nur der Stand gemerkt. Abschalten: `MYWEB_MAIL_PUSH=aus`.
