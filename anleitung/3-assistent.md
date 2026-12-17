# 3. Der Einrichtungs-Assistent

[← 2. Installation](2-installation.md) · Weiter: [4. Tailscale →](4-tailscale.md)

Öffne die Adresse vom Ende der Installation (z. B. `http://nautilus.local:8000/`) auf Handy oder PC – im **selben WLAN**
wie der Pi. Melde Dich mit dem Nautilus-Benutzernamen und -Passwort an. Der Assistent startet von selbst.

<table><tr>
<td width="25%"><img src="bilder/assistent-1-willkommen.png" alt="Willkommen"></td>
<td width="25%"><img src="bilder/assistent-2-rundgang.png" alt="Rundgang"></td>
<td width="25%"><img src="bilder/assistent-3-auswahl.png" alt="Auswahl"></td>
<td width="25%"><img src="bilder/assistent-4-einrichtung.png" alt="Einrichtung"></td>
</tr><tr>
<td align="center">① Willkommen</td><td align="center">② Rundgang</td><td align="center">③ Auswahl</td><td align="center">④ Einrichtung</td>
</tr></table>

## ① Willkommen

Wie darf Nautilus Dich nennen? Der Name erscheint nur in Begrüßungen („Guten Tag, Alex“) und darf auch leer bleiben.
Darunter wählst Du Deine Zeitzone – wichtig für Erinnerungen und Berichte.

## ② Rundgang

Eine Übersicht über alles, was Nautilus kann – von Akkus über Gewohnheiten bis zum Werbeblocker. Einfach durchscrollen.

## ③ Deine Auswahl

Schalte ein, was Du brauchst. **Ausgeschaltetes verschwindet komplett** – aus dem Dashboard, dem Menü, den Kurzbefehlen
und den Berichten, und es läuft auch nichts mehr im Hintergrund. Nichts davon ist endgültig: Unter **Menü → Module**
änderst Du das jederzeit (siehe [Kapitel 7](7-alltag.md#module)).

> 💡 Das **Terminal im Browser** ist anfangs aus. Es ist praktisch, aber mächtig: Wer Dein Passwort hat, kann damit
> alles auf dem Pi tun. Schalte es nur ein, wenn Du es wirklich brauchst.

## ④ Einrichtung

Hier erscheint nur, was zu Deiner Auswahl passt. Jeder Abschnitt lässt sich überspringen und später nachholen.

| Abschnitt | Was Du tust | Ausführlich |
|---|---|---|
| 🔐 **Tailscale** | prüfen, ob der Pi verbunden ist; danach Nautilus „nur noch über Tailscale“ erreichbar machen | [Kapitel 4](4-tailscale.md) |
| 🔔 **Mitteilungen** | App *ntfy* installieren, den angezeigten Kanal abonnieren, Testmitteilung senden | [Kapitel 5](5-iphone.md#mitteilungen-aufs-handy) |
| 🌤️ **Wetter-Orte** | bis zu vier Orte suchen und speichern | – |
| 📬 **E-Mail** | Anbieter wählen, Adresse und **App-Passwort** eintragen – wird sofort getestet | [unten](#e-mail-postfach) |
| 🛡️ **Werbeblocker** | App-Passwort aus Pi-hole eintragen – wird sofort getestet | [Kapitel 6](6-werbeblocker.md) |
| 📱 **iPhone** | Schlüssel erzeugen, Kurzbefehl „Nautilus Akku“ bauen | [Kapitel 5](5-iphone.md#akkustand-per-kurzbefehl) |

Mit **Abschließen** startet Nautilus einmal neu (etwa 15 Sekunden), damit alles gilt. Den Assistenten erreichst Du später
jederzeit wieder unter `/einrichtung`.

### E-Mail-Postfach

Nautilus **liest nur** – es kann keine Mails löschen oder senden (außer Deinen eigenen Berichten an Dich). Statt Deines
normalen Passworts brauchst Du ein **App-Passwort**:

- **Gmail:** [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) (2-Faktor-Anmeldung muss an sein)
- **iCloud:** [account.apple.com](https://account.apple.com) → Anmeldung und Sicherheit → App-spezifische Passwörter
- **GMX / Web.de:** in den Einstellungen POP3/IMAP freischalten, dann ein App-Passwort anlegen

Weiter mit **[4. Tailscale →](4-tailscale.md)**
