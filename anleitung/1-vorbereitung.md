# 1. Vorbereitung

> ⚠️ **Kein Support** – kommst Du irgendwo nicht weiter, frag [Claude](https://claude.ai).

[← Inhalt](README.md) · Weiter: [2. Installation →](2-installation.md)

## Raspberry Pi OS auf die Speicherkarte

1. Lade am PC den **Raspberry Pi Imager** von [raspberrypi.com/software](https://www.raspberrypi.com/software/)
   herunter und starte ihn.
2. Wähle:
   - **Gerät:** Dein Pi-Modell
   - **Betriebssystem:** *Raspberry Pi OS (other)* → **Raspberry Pi OS Lite (64-bit)**
   - **Speicher:** Deine microSD-Karte
3. Klick auf **Weiter** → **Einstellungen bearbeiten** und trag ein:
   - **Hostname:** zum Beispiel `nautilus`
   - **Benutzername und Passwort** – merk sie Dir gut, Du brauchst sie gleich
   - **WLAN** (Name und Passwort Deines Heimnetzes) und das **Land**
   - Reiter **Dienste:** **SSH aktivieren** (mit Passwort)
4. **Speichern** → **Ja** → schreiben lassen. Danach die Karte in den Pi stecken und Strom anschließen.
5. Gib dem Pi **zwei bis drei Minuten** für den ersten Start.

> 💡 Ein Netzwerkkabel statt WLAN ist noch zuverlässiger – dann einfach das Kabel einstecken, WLAN darfst Du trotzdem
> eintragen.

## Mit dem Pi verbinden

Öffne am PC ein Terminal:

- **Windows:** Start → „PowerShell“
- **Mac:** Programme → Dienstprogramme → „Terminal“

Dann (mit Deinem Benutzernamen und dem Hostnamen von oben):

```bash
ssh DEIN-BENUTZERNAME@nautilus.local
```

- Beim ersten Mal fragt das Terminal, ob Du dem Gerät vertraust: `yes` eintippen und Enter.
- Dann Dein Passwort eingeben. Beim Tippen erscheinen **keine Sternchen** – das ist normal.

Wenn Du eine Zeile wie `DEIN-BENUTZERNAME@nautilus:~ $` siehst, bist Du auf dem Pi. 🎉

> ❓ **„Host nicht gefunden“?** Warte noch eine Minute. Hilft das nicht, such in Deinem Router nach dem Gerät
> „nautilus“ und verwende dessen Adresse, z. B. `ssh DEIN-BENUTZERNAME@192.168.1.23`.

Weiter mit **[2. Installation →](2-installation.md)**
