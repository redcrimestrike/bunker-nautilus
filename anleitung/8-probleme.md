# 8. Wenn etwas nicht klappt

[← 7. Im Alltag](7-alltag.md) · Weiter: [9. Akkustand vom Windows-PC →](9-pc-akku.md)

## Die Seite lädt nicht

- **Ist der Pi an?** Die grüne Lampe am Pi sollte ab und zu flackern.
- **Hast Du „nur noch über Tailscale“ eingeschaltet?** Dann brauchst Du die **Tailscale-App** auf Handy bzw. PC,
  angemeldet mit demselben Konto – und die Tailscale-Adresse (`http://100.x.y.z:8000/`), nicht mehr `nautilus.local`.
- **Gerade ein Update gemacht?** Nautilus startet dabei neu – 15 Sekunden warten und neu laden.

## Die App fragt immer wieder nach dem Passwort

Oben im Dashboard (oder in der System-Karte) einmal **„Auf diesem Gerät angemeldet bleiben“** antippen. Das gilt pro
Adresse: Nach einem Adresswechsel einfach noch einmal.

## Keine Mitteilungen

- In der App **ntfy** prüfen, ob der richtige Kanal abonniert ist (genau der Name aus dem Assistenten).
- **Neues Handy?** Die App allein reicht nicht, der Kanal muss dort neu abonniert werden: Karte **System → Push-Mitteilungen →
  Neues Handy verbinden** zeigt ihn an.
- iPhone: Einstellungen → Mitteilungen → ntfy → **Mitteilungen erlauben**.
- Im Assistenten (`/einrichtung`) noch einmal **Testmitteilung senden**.

## Der Akkustand kommt nicht an

- Den Kurzbefehl *Nautilus Akku* einmal von Hand antippen und die Antwort lesen:
  - „… % gespeichert“ → alles gut, dann liegt es an der Automation (Tab *Automation* prüfen, „Sofort ausführen“ an).
  - „Nicht angemeldet“ / 401 → der Schlüssel im Header stimmt nicht. Im Assistenten einen neuen erzeugen.
  - „Verbindung konnte nicht hergestellt werden“ → Adresse prüfen, und ob Tailscale am iPhone an ist.

## Am Pi nachsehen

Mit dem Pi verbinden (`ssh DEIN-BENUTZERNAME@nautilus.local` bzw. die Tailscale-Adresse) und dann:

| Was | Befehl |
|---|---|
| Läuft Nautilus? | `systemctl status myweb` |
| Die letzten Meldungen | `journalctl -u myweb -n 50` |
| Nautilus neu starten | `sudo systemctl restart myweb` |
| Den Pi neu starten | `sudo reboot` |

> ⚠️ **Nicht** `cat .env` ausführen, wenn Dir jemand zuschaut oder Du die Ausgabe irgendwo einfügst – in dieser Datei
> stehen Deine Passwörter.

## Einstellungen von Hand ändern

Alle Einstellungen stehen in der Datei `~/bunker-nautilus/myweb/.env` auf dem Pi. Eine Vorlage mit allen Möglichkeiten
und Erklärungen liegt daneben: `.env.example`. Nach einer Änderung Nautilus neu starten
(`sudo systemctl restart myweb`).

## Alles noch einmal von vorn

Den Einrichtungs-Assistenten erreichst Du jederzeit unter `/einrichtung`. Und die Installation darfst Du gefahrlos
noch einmal laufen lassen – Deine Daten und Einstellungen bleiben dabei erhalten.

---

Bunker: Nautilus wird **ohne Support** veröffentlicht. Wenn Du nicht weiterkommst, frag [Claude](https://claude.ai) –
beschreib Dein Problem und schick gern die Fehlermeldung oder ein Bildschirmfoto mit. Oft hilft auch ein Neustart des Pi –
und ein Blick in die Meldungen von `journalctl`. Viel Freude mit Deiner Kontrollzentrale! 🌊

Weiter mit **[9. Akkustand vom Windows-PC →](9-pc-akku.md)**
