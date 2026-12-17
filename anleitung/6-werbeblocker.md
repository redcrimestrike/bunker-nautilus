# 6. Werbeblocker (Pi-hole) – optional

[← 5. iPhone](5-iphone.md) · Weiter: [7. Im Alltag →](7-alltag.md)

**Pi-hole** blockiert Werbung und Tracker für alle Deine Geräte – auf dem iPhone sogar unterwegs, wenn es über
Tailscale läuft. Nautilus zeigt im Dashboard, wie viel geblockt wurde, und Du kannst den Blocker dort kurz pausieren.

## In drei Schritten

1. **Installieren** – falls Du es nicht schon bei der Installation getan hast, am Pi:
   ```bash
   curl -sSL https://install.pi-hole.net | bash
   ```
   Die Vorschläge des Installers passen. Am Ende wird ein Passwort für die Pi-hole-Oberfläche angezeigt.
2. **Mit Nautilus verbinden** – in der Pi-hole-Oberfläche (`http://nautilus.local/admin`) unter
   **Einstellungen → Web interface / API** ein **App-Passwort** erzeugen und im Einrichtungs-Assistenten (Abschnitt
   *Werbeblocker*) eintragen. Es wird sofort getestet.
3. **Geräte darüber laufen lassen** – am einfachsten über Tailscale: In der Tailscale-Verwaltung unter **DNS** die
   Tailscale-Adresse Deines Pi als Nameserver eintragen und „Override local DNS“ einschalten. Dann laufen iPhone und PC
   automatisch über den Werbeblocker, sobald Tailscale an ist.

Alles ganz ausführlich – inklusive Windows-PC, Heimnetz ohne Tailscale und Hilfe bei Problemen:
**[Werbeblocker-Anleitung](../myweb/docs/Werbeblocker-Anleitung.md)**.

> ⚠️ Wenn eine Seite oder App nach dem Einschalten nicht mehr richtig geht, pausiere den Werbeblocker im Dashboard für
> ein paar Minuten. Hilft das, blockiert Pi-hole etwas, das die Seite braucht – in der Pi-hole-Oberfläche lässt es sich
> freigeben.

Weiter mit **[7. Im Alltag →](7-alltag.md)**
