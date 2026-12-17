# 2. Installation – ein einziger Befehl

[← 1. Vorbereitung](1-vorbereitung.md) · Weiter: [3. Einrichtungs-Assistent →](3-assistent.md)

Kopiere diesen Befehl in das Terminal, in dem Du mit dem Pi verbunden bist, und drück Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/install.sh | bash
```

> 🔍 **Erst reinschauen?** Der Befehl lädt das Installationsskript und führt es sofort aus. Wer es vorher lesen möchte:
> `curl -fsSL https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/install.sh -o install.sh`,
> dann `less install.sh` (oder in einem Editor öffnen) und anschließend `bash install.sh`.

## Was jetzt passiert

Das Installationsprogramm erklärt jeden Schritt selbst. Der Reihe nach:

1. **Grundpakete** werden installiert (das kann ein paar Minuten dauern).
2. **Bunker: Nautilus** wird heruntergeladen – immer die neueste Veröffentlichung – nach `~/bunker-nautilus`.
3. **Tailscale** wird angeboten. Empfehlung: **Ja** (Enter). Danach erscheint ein Link:
   öffne ihn am PC oder Handy im Browser und melde Dich bei Tailscale an (z. B. mit Google oder Apple).
   Mehr dazu in [Kapitel 4](4-tailscale.md).
4. **Pi-hole** (Werbeblocker) wird angeboten – optional. Wenn Du „Ja“ sagst, stellt der Pi-hole-Installer
   ein paar Fragen; die Vorschläge passen. Mehr dazu in [Kapitel 6](6-werbeblocker.md).
5. Du wählst einen **Benutzernamen und ein Passwort für Nautilus** – damit meldest Du Dich später im Browser an.
   (Das ist unabhängig vom Pi-Passwort.)
6. Nautilus wird als Dienst eingerichtet und gestartet. Er startet ab jetzt bei jedem Hochfahren von selbst.

Am Ende zeigt Dir das Programm die Adresse, zum Beispiel:

```
http://nautilus.local:8000/
```

> 🔒 **Sicher von Anfang an:** Bis Du die Einrichtung abgeschlossen hast, ist Nautilus nur in Deinem Heimnetz
> erreichbar und mit Deinem Passwort geschützt. Danach nur noch über Tailscale.

Weiter mit **[3. Einrichtungs-Assistent →](3-assistent.md)**
