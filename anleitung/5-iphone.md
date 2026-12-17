# 5. Nautilus auf dem iPhone

[← 4. Tailscale](4-tailscale.md) · Weiter: [6. Werbeblocker →](6-werbeblocker.md)

## Als App auf dem Home-Bildschirm

1. Tailscale-App einschalten.
2. In **Safari** die Nautilus-Adresse öffnen (z. B. `http://100.x.y.z:8000/`) und anmelden.
3. Unten auf **Teilen** (Quadrat mit Pfeil) → **Zum Home-Bildschirm** → **Hinzufügen**.
4. Nautilus über das neue Symbol öffnen und oben auf **„Ja, angemeldet bleiben“** tippen –
   dann fragt die App ein Jahr lang nicht mehr nach dem Passwort.

<p align="center"><img src="bilder/dashboard.png" width="280" alt="Nautilus als App auf dem iPhone"></p>

> 💡 Ändert sich die Adresse (z. B. nach dem Einrichten von HTTPS), die App einfach vom Home-Bildschirm löschen, neu
> hinzufügen und noch einmal „angemeldet bleiben“ antippen.

## Mitteilungen aufs Handy

Warnungen (Akku leer, Pi zu heiß), Erinnerungen und die Berichte kommen über die kostenlose App **ntfy**:

1. App **ntfy** aus dem App Store installieren.
2. In ntfy auf **„+“** tippen und den Kanalnamen eintragen, den Dir der Assistent anzeigt (z. B. `nautilus-…`).
   Der Name ist zufällig und geheim – wer ihn nicht kennt, sieht nichts.
3. Im Assistenten **„Testmitteilung senden & speichern“** antippen. Kommt die Mitteilung an, ist alles fertig.

## Akkustand per Kurzbefehl

Damit Nautilus den Akku Deines iPhones (oder iPads) kennt, schickt ein kleiner Kurzbefehl den Akkustand.

**Schlüssel erzeugen:** Im Assistenten (Abschnitt *iPhone*) auf **Schlüssel erzeugen** tippen und ihn kopieren. Er wird
nur dieses eine Mal angezeigt und ersetzt im Kurzbefehl Dein Passwort. Du kannst ihn jederzeit widerrufen.

**Kurzbefehl bauen** (App *Kurzbefehle*):

1. **„+“** → Name: `Nautilus Akku`.
2. Aktion **Batteriestatus abrufen** hinzufügen.
3. Aktion **Inhalte von URL abrufen** hinzufügen:
   - URL: `http://100.x.y.z:8000/battery` (Deine Nautilus-Adresse + `/battery`)
   - **Mehr anzeigen** → Methode **POST**
   - Header: `Authorization` = `Bearer DEIN-SCHLÜSSEL`
   - Anfragetext **JSON** mit drei Feldern:
     - `device` – Typ **Text**, z. B. `iPhone`
     - `battery` – Typ **Zahl** → Variable *Batteriestatus*
     - `trigger` – Typ **Text** → Variable **Kurzbefehleingabe** (Shortcut Input)
4. Einmal antippen – die Antwort lautet „… % gespeichert“.
5. Tab **Automation** → **Tageszeit** (z. B. alle 2 Stunden) → **Sofort ausführen** → Kurzbefehl *Nautilus Akku*.

**Wozu `trigger`?** Damit weiß Nautilus, *warum* eine Meldung kommt – und schätzt den Akku dazwischen viel genauer.
Jede Automation startet den Kurzbefehl mit einem kurzen Stichwort als **Eingabe** (bei „Kurzbefehl ausführen“ den
kleinen Pfeil aufklappen → **Eingabe**). Über die Variable *Kurzbefehleingabe* landet es im Feld `trigger`:

| Eingabe | Wann | Automation |
|---|---|---|
| *(leer)* | Zeit-Automation, Ladekabel an/ab | Tageszeit · Ladegerät |
| `selbst` | Du hast den Kurzbefehl selbst ausgelöst | Kurzbefehl antippen (ohne Eingabe geht auch – dann erkennt Nautilus es meist an der Uhrzeit) |
| `antwort` | Antwort auf die Mitteilung „Akkustandschätzung“ | kommt automatisch beim Antippen der Mitteilung |
| `auf Video` / `zu Video` | stromhungrige App geöffnet / geschlossen | App → „Wird geöffnet“ / „Wird geschlossen“ |
| `schwelle` | Akku fällt unter einen Wert | Batteriestand → „Fällt unter …“ |
| `spar an` / `spar aus` | Stromsparmodus an / aus | Stromsparmodus → „Wird aktiviert“ / „Wird deaktiviert“ |

Alle Automationen Schritt für Schritt: [Akku-Automationen](../myweb/docs/Akku-Automationen.md).

> 🤖 **Hängst Du beim Kurzbefehl?** Frag [Claude](https://claude.ai) – z. B. „Wie füge ich in iOS-Kurzbefehle bei
> ‚Inhalte von URL abrufen‘ ein JSON-Feld mit der Kurzbefehleingabe hinzu?“ – gern mit Bildschirmfoto.

<p align="center"><img src="bilder/karte-geraete.png" width="320" alt="Die Geräte-Karte mit Akkuständen"></p>

Je öfter Meldungen kommen, desto genauer wird die Akku-Schätzung. Tipps für mehr Auslöser (App geöffnet,
Stromsparmodus …): [Akku-Automationen](../myweb/docs/Akku-Automationen.md).

## Für Fortgeschrittene: BIG GET, BIG POST, BIG COMMAND

Drei Kurzbefehle, über die fast alles erreichbar ist. Das Besondere: **Die Menüs kommen vom Pi.** Neue Funktionen
tauchen automatisch auf, ohne dass Du den Kurzbefehl umbauen musst.

**BIG GET** – Dinge abfragen (Akkus, Wetter, Aufgaben, Überblick …):

1. **Inhalte von URL abrufen** – `…/shortcuts/get`, Methode GET, Header `Authorization` = `Bearer DEIN-SCHLÜSSEL`
2. **Text teilen** nach *Zeilenumbrüchen* → **Aus Liste auswählen**
3. **Inhalte von URL abrufen** – `…/shortcuts/get`, Methode **POST**, gleicher Header, JSON: `text` = *Gewähltes Objekt*
4. **Ergebnis anzeigen** (oder **Text sprechen** – dann liest Siri die Antwort vor)

**BIG POST** – Dinge eintragen (Aufgabe, Notiz, Ausgabe, Foto auf den Pi …): wie BIG GET, nur mit `…/shortcuts/post`.
Nach der Auswahl fragt `…/shortcuts/post/questions` (POST, JSON `text`) die nötigen Angaben ab – eine Frage pro Zeile.
Frag jede Zeile mit **Nach Eingabe fragen** ab und schick sie zusammen (durch Zeilenumbrüche getrennt) als `answers` an
`…/shortcuts/post` (JSON: `text` und `answers`).

**BIG COMMAND** – den Pi verwalten (Update, Neustart, Stromsparmodus …): wie BIG POST, nur mit `…/shortcuts/command`.

Weiter mit **[6. Werbeblocker →](6-werbeblocker.md)**
