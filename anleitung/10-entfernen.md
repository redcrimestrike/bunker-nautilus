# 10. Nautilus entfernen

[← 9. Akkustand vom Windows-PC](9-pc-akku.md) · Zurück zum [Inhalt](README.md)

Du willst Nautilus nicht mehr, ziehst auf einen neuen Pi um oder möchtest ganz frisch anfangen? Ein einziger Befehl
räumt alles wieder ab, was die Installation angelegt hat. Entfernen geht **absichtlich nur am Pi selbst**: Im Dashboard
gibt es keinen Löschknopf, damit niemand übers Netz alles löschen kann, selbst wenn er Dein Passwort kennt.

## 1. Sicherung herunterladen (empfohlen)

Im Dashboard ganz unten bei **System → Nautilus entfernen** auf **Sicherung herunterladen** tippen. Du bekommst eine
ZIP-Datei mit allen Daten (Aufgaben, Gewohnheiten, Akku-Verlauf, Haushaltsbuch, Notizen, Spielstand …) und Deiner
Ablage. Passwörter sind **nicht** darin, und wie Du die Sicherung zurückspielst, steht in der beiliegenden `LIESMICH.txt`.

> 🔒 Die Sicherung gibt es nur mit Deinem Passwort, nicht mit einem Kurzbefehl-Schlüssel.

## 2. Erst schauen, dann entfernen

Melde Dich per SSH am Pi an (wie in [Kapitel 1](1-vorbereitung.md)). Nimm dafür **nicht das Bunker-Terminal**: Beim
Entfernen hält Nautilus an und das Terminal mit ihm. Das Skript merkt das und bricht dann ab.

Zuerst ein **Probelauf**. Er zählt auf, was entfernt würde, und löscht nichts:

```bash
bash ~/bunker-nautilus/myweb/tools/uninstall.sh --probe
```

Passt alles? Dann wirklich entfernen:

```bash
bash ~/bunker-nautilus/myweb/tools/uninstall.sh
```

Zur Sicherheit musst Du `ENTFERNEN` eintippen. Danach fragt das Skript:

- **Sicherung?** Vorschlag: Ja. Dann landen Datenbank, Ablage **und** die Einstellungen mit Passwörtern (`.env`) als
  `nautilus-sicherung-….tar.gz` in Deinem Home-Ordner. Die Datei ist nur für Dich lesbar; bewahre sie gut auf oder
  lösche sie, wenn Du sie nicht mehr brauchst.
- **Tailscale auch entfernen?** Vorschlag: Nein. Nur Ja sagen, wenn Du Tailscale auf dem Pi sonst nicht brauchst.
- **Pi-hole auch entfernen?** Vorschlag: Nein. Bei Ja startet der Entferner von Pi-hole und stellt selbst seine Fragen.

> 💡 Steht im Dashboard ein anderer Ordner als `~/bunker-nautilus/myweb`, nimm den Befehl, den die Karte
> **Nautilus entfernen** anzeigt (mit **Kopieren**).

## Was entfernt wird

| | |
|---|---|
| Dienst `myweb` | Nautilus startet nicht mehr mit dem Pi |
| Ordner `~/bunker-nautilus` | Programm, Datenbank, Ablage, Einstellungen (`.env`), Protokolle |
| Temperatursteuerung | Helfer `/usr/local/sbin/myweb-power` und seine sudo-Regel; angehaltene Dienste und Kerne werden vorher wieder eingeschaltet |
| HTTPS | die Weiterleitung über Tailscale Serve, falls eingerichtet |
| Daten an anderem Ort | falls Du Datenbank oder Ablage per `.env` woanders abgelegt hast |

**Bleibt:** Tailscale und Pi-hole (außer Du sagst Ja), dazu die allgemeinen Pakete `git`, `python3-venv` und `curl`,
die auch andere Programme nutzen.

## Was Du sonst noch aufräumen kannst

Diese Dinge liegen nicht auf dem Pi, deshalb kann das Skript sie nicht entfernen:

- **iPhone:** das Nautilus-Symbol vom Home-Bildschirm, die Kurzbefehle (BIG GET/POST/COMMAND, Akku) und Automationen,
  den Kanal in der ntfy-App.
- **Windows-PC:** die Aufgabe und den Ordner (siehe [Kapitel 9](9-pc-akku.md#ändern-oder-entfernen)):
  `schtasks /Delete /TN "Nautilus Akku" /F` und `Remove-Item -Recurse C:\Nautilus`.
- **Pi-hole** (falls er bleibt): unter *Einstellungen → Lokales DNS* den Eintrag für den Nautilus-Namen löschen.
- **Tailscale-Verwaltung** (login.tailscale.com): den Pi entfernen, falls Du ihn dort nicht mehr brauchst.

## Neu installieren

Einfach wieder den Befehl aus [Kapitel 2](2-installation.md) nehmen. Deine Daten kommen so zurück:

```bash
sudo systemctl stop myweb
cd ~/bunker-nautilus/myweb
unzip ~/nautilus-sicherung-JJJJ-MM-TT.zip -d ~/sicherung       # Sicherung aus dem Dashboard
rm -f myweb.db-wal myweb.db-shm
cp ~/sicherung/nautilus.db myweb.db
cp -r ~/sicherung/ablage/. ablage/
sudo systemctl start myweb
```

`unzip` fehlt? Dann vorher `sudo apt-get install -y unzip`. Hast Du die Sicherung des Skripts (`.tar.gz`) genommen,
legt `tar -xzf ~/nautilus-sicherung-….tar.gz -C /` alles wieder an die alte Stelle, die Einstellungen eingeschlossen.
Das klappt aber nur nach einer Neuinstallation in denselben Ordner und mit demselben Benutzernamen.
