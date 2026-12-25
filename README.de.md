<p align="center"><img src="design/banner.svg" alt="Bunker: Nautilus – Deine Kontrollzentrale auf dem Raspberry Pi" width="100%"></p>

<p align="center"><a href="README.md"><img src="https://img.shields.io/badge/Read%20in%20English-%F0%9F%87%AC%F0%9F%87%A7%20English-1f6feb?style=for-the-badge" alt="English"></a> <a href="https://www.youtube.com/@bunkernautilus"><img src="https://img.shields.io/badge/YouTube-Bunker%3A%20Nautilus-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="YouTube: Bunker: Nautilus"></a></p>

# 🌊 Bunker: Nautilus

**Deine eigene Kontrollzentrale für den Raspberry Pi** – im Look eines alten Forschungs-U-Boots.
Bunker: Nautilus läuft auf Deinem Pi zu Hause, ist nur über [Tailscale](https://tailscale.com) erreichbar
und sammelt an einem Ort, was sonst über zig Apps verstreut ist.

> ⚠️ **Kein Support:** Bunker: Nautilus wird **ohne Unterstützung** veröffentlicht – keine Hilfe per Mail oder
> Issue, keine Garantie. Die Anleitung ist so geschrieben, dass Du alles allein schaffst. Kommst Du nicht weiter,
> frag [Claude](https://claude.ai): Beschreib, was Du vorhast und wo Du hängst – das klappt meist schnell.

<p align="center"><img src="anleitung/bilder/intro.gif" alt="Startanimation: Die Nautilus läuft aus dem Bunker aus und taucht ab" width="100%"><br><sub>Die Startanimation beim Öffnen: Die Nautilus läuft aus dem Bunker aus und taucht ab</sub></p>

<table><tr>
<td width="33%"><img src="anleitung/bilder/dashboard-dunkel.png" alt="Dashboard auf dem iPhone"></td>
<td width="33%"><img src="anleitung/bilder/storymodus.png" alt="Storymodus „Nautilus – Deeper than ever“"></td>
<td width="33%"><img src="anleitung/bilder/assistent-1-willkommen.png" alt="Einrichtungs-Assistent"></td>
</tr><tr><td align="center">Dashboard auf dem iPhone</td><td align="center">Storymodus</td><td align="center">Einrichtungs-Assistent</td></tr></table>

<p align="center"><img src="anleitung/bilder/laptop.png" alt="Dashboard am Laptop im Dunkelmodus" width="100%"><br><sub>Am Laptop – hier im Dunkelmodus</sub></p>

> 📖 **Neu hier?** Die **[bebilderte Anleitung](anleitung/README.md)** führt Dich vom leeren Raspberry Pi bis zur fertigen
> Kontrollzentrale – Schritt für Schritt, ohne Vorwissen.

> 🎬 **In Aktion sehen:** kurze Videos auf dem YouTube-Kanal **[Bunker: Nautilus](https://www.youtube.com/@bunkernautilus)**.

## Was es kann (Auswahl)

- 🔋 **Akkus aller Geräte** – Meldungen per iPhone-Kurzbefehl oder Skript, Verlauf, Gesundheit,
  eine Akku-Schätzung, die aus Deinen Ladegewohnheiten lernt, und Warnungen bei niedrigem Stand.
- 🎯 **Gewohnheiten mit Tauch-Welt** – je öfter Du dranbleibst, desto tiefer taucht die Nautilus:
  Ränge, Tagesaufgaben, Schatzkisten, Expeditionen.
- 📖 **Storymodus „Nautilus – Deeper than ever“** – ein Abenteuer in fünf Akten mit Rätseln, Seekarte, Werkstatt,
  Bordcomputer und mehreren (auch versteckten) Enden. Wer alle findet, bekommt eine echte Schatzkiste.
  **Neu: „A story 2“** – die Fortsetzung mit lebendigem Wasser, Figuren mit Mimik und spielbaren Spannungsereignissen.
- ✅ **Aufgaben, Notizen, Zwischenablage, Datei-Ablage, Haushaltsbuch.**
- 🏆 **Highscores** – eigene Rekorde für jedes Spiel mit Untertypen, Zahl oder Zeit, dazu ein kleiner Tracker.
- 🌤️ **Wetter, Wetterwarnungen und Regen-Radar** für Deine Orte.
- 📬 **E-Mail-Postfächer** (nur lesend) mit Mitteilung bei neuer Mail.
- 📰 **Morgen-, Abend- und Wochenbericht** per Push und Mail.
- 🌍 **Fußstapfen** – Deine Orte auf einer 3D-Weltkugel (Standort per Kurzbefehl, bleibt auf Deinem Pi).
- 🛡️ **Werbeblocker** (Pi-hole) direkt im Dashboard, **Wächter** für Netz, SD-Karte und Anmeldungen.
- ⚡ **„BIG GET“ und „BIG POST“** – zwei iPhone-Kurzbefehle, über die fast alles erreichbar ist.
- 🖥️ Pi-Status, Temperatur, Stromsparmodus und ein Terminal im Browser (abschaltbar).

## Voraussetzungen

- Raspberry Pi (getestet mit dem Pi 3B) mit **Raspberry Pi OS** (64 Bit)
- ein kostenloses **Tailscale**-Konto (Zugriff von unterwegs, ohne Ports zu öffnen)
- optional: iPhone mit der Kurzbefehle-App, Push-Mitteilungen über [ntfy](https://ntfy.sh)

## Installation

Auf einem frischen Raspberry Pi (Raspberry Pi OS, per SSH verbunden) genügt **ein Befehl**:

```bash
curl -fsSL https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/install.sh | bash
```

> 🔍 **Erst reinschauen?** Der Befehl lädt das Installationsskript und führt es sofort aus. Wer es vorher lesen möchte:
> `curl -fsSL https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/install.sh -o install.sh`,
> dann `less install.sh` (oder in einem Editor öffnen) und anschließend `bash install.sh`.

Danach im Browser die angezeigte Adresse öffnen (z. B. `http://nautilus.local:8000/`) – der **Einrichtungs-Assistent**
führt durch Rundgang, Modul-Auswahl und Einrichtung (Tailscale, Mitteilungen, Wetter, E-Mail, Werbeblocker, iPhone).

Ausführlich und bebildert: **[Anleitung](anleitung/README.md)** – Vorbereitung, Installation, Assistent, Tailscale,
iPhone, Werbeblocker, Alltag, Hilfe bei Problemen, Akkustand vom Windows-PC (fertiges Skript + Aufgabe) und Entfernen.

## Entfernen

Ein Befehl am Pi räumt alles wieder ab – vorher bietet er eine Sicherung an, und `--probe` zeigt nur, was passieren würde:

```bash
bash ~/bunker-nautilus/myweb/tools/uninstall.sh
```

Details: **[Nautilus entfernen](anleitung/10-entfernen.md)**.

## Updates

Neue Versionen erscheinen als [Veröffentlichung](../../releases). Nautilus meldet sich, wenn eine da ist – eingespielt
wird per Knopf im Dashboard (oder automatisch, wenn Du das einschaltest). Deine Daten bleiben dabei unberührt.

## Sicherheit

- Nach der Einrichtung lauscht Bunker: Nautilus nur auf der Tailscale-Adresse Deines Pi – aus dem offenen Internet ist es
  nicht erreichbar. Bis dahin (während des Assistenten) ist es nur in Deinem Heimnetz erreichbar und passwortgeschützt.
- Zugangsdaten liegen nur in der Datei `.env` auf Deinem Pi und werden nie hochgeladen.
- Das **Terminal im Browser** ist mächtig: Wer Dein Dashboard-Passwort hat, kann damit alles auf dem Pi tun.
  Deshalb ist es anfangs **aus** – einschalten nur, wenn Du es wirklich brauchst (Menü → Module).

## Unterstützung

Dieses Projekt wird **ohne Unterstützung** veröffentlicht: Es gibt keinen Support, keine Garantie und keine
Bearbeitung von Fehlermeldungen. Nimm es, wie es ist, ändere es, wie Du willst. 🙂
Wenn Du nicht weiterkommst: Frag [Claude](https://claude.ai) – mit einer Beschreibung Deines Problems (und gern einem
Bildschirmfoto) findet sich fast immer eine Lösung.

## Lizenz

Copyright © 2026 redcrimestrike

- **Code:** [GNU GPL v3](LICENSE) – nutzen, ändern und weitergeben ist erlaubt. Wer eine veränderte Fassung
  weitergibt, muss deren Code ebenfalls offenlegen, wieder unter der GPL v3.
- **Geschichte** „Nautilus – Deeper than ever“ (Texte, Figuren, Welt und Rätsel des Storymodus):
  [CC BY-NC-SA 4.0](LICENSE-STORY.md) – teilen, zitieren und Fan-Material ausdrücklich erwünscht, mit Namensnennung;
  verkaufen nicht.
- Mitgelieferte fremde Teile behalten ihre eigenen Lizenzen (`myweb/static/vendor/LIZENZEN.txt`,
  `myweb/static/xterm/LICENSE`).
