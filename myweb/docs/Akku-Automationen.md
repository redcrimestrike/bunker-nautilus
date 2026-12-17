# Akkustandschätzung auf den Punkt: Automationen fürs iPhone / iPad

Der Pi schätzt den Akkustand zwischen zwei Meldungen. Je mehr er darüber weiß, **warum** eine Meldung kommt,
desto genauer wird er. Dafür schickt der Kurzbefehl ein Stichwort mit – den **Auslöser** (`trigger`):

| Auslöser | Bedeutung | Wirkung |
|---|---|---|
| *(leer)* | Zeit-Automation (alle 2 Std), Laden an/ab | wie bisher |
| `schwelle` | Akku ist unter einen Wert gefallen | Der Pi weiß: solange „unter 60 %“ nicht kam, sind es noch ≥ 60 % |
| `auf Video` | stromhungrige App geöffnet | Der Pi rechnet mit dem (gelernten) Verbrauch dieser App-Gruppe |
| `zu Video` | … wieder geschlossen | Der Pi rechnet mit Standby |
| `antwort` | Du selbst hast gemeldet (Antwort auf eine Schätzprobe) | Der Pi weiß: Du hattest das Gerät in der Hand |
| `zeit` | Zeit-Automation (alle 2 Std) – optional | Der Pi weiß sicher: automatisch, sagt nichts über die Nutzung |

**Automatisch oder von Dir?** Eine 2-Stunden-Meldung kommt auch, wenn das Gerät nur herumliegt – eine
Schätzprobe kannst nur Du beantworten. Der Pi unterscheidet das so:
- Antippen der Mitteilung „Akkustandschätzung“ startet den Kurzbefehl mit der Eingabe `antwort`. Reicht der
  Kurzbefehl seine Eingabe als `trigger` weiter (Schritt 1), ist die Sache eindeutig.
- Ohne Auslöser erkennt der Pi die Zeit-Automation an ihren gewohnten Uhrzeiten. Kommt kurz danach eine zweite
  Meldung, ist die von Dir.
- Meldet die Automation, bevor Du antwortest, zählt ihr Stand vorerst zum Vergleich („⏱ automatisch“). Antwortest
  Du danach noch selbst, ersetzt Deine Antwort diesen Wert („✋ von Dir“).

Im Test (simulierter Alltag, Meldungen alle 2 Std + Laden wie bisher):

| Ausbau | Fehler im Schnitt | 9 von 10 Schätzungen höchstens |
|---|---|---|
| wie bisher | ≈ 2,1 % | 5,4 % |
| + Video-Apps (Schritt 2) | ≈ 1,3 % | 3,8 % |
| + alle oft genutzten Apps in 2 Gruppen (Schritt 2 + 3) | **≈ 0,6 %** | **1,6 %** |
| + zusätzlich Schwellen alle 10 % (Schritt 4) | ≈ 0,65 % – begrenzt aber Ausreißer, falls eine App fehlt | 2,2 % |

---

> 🤖 **Nicht sicher, wie das geht?** Frag [Claude](https://claude.ai) – beschreib einfach, was Du vorhast und wo Du
> hängst (gern mit Bildschirmfoto). Das hilft meist schneller als jede Suche.

## Schritt 1 – Kurzbefehl „Nautilus Akku“ einmal erweitern (2 Minuten)

1. Kurzbefehle-App → **Nautilus Akku** → bearbeiten.
2. In der Aktion **„Inhalte von URL abrufen“** beim Anfragetext (JSON) ein Feld hinzufügen:
   - Schlüssel: `trigger` · Typ: **Text** · Wert: die Variable **„Kurzbefehleingabe“** (Shortcut Input).
3. Fertig. Die bisherigen Automationen (alle 2 Std, Laden an/ab) bleiben unverändert – ohne Eingabe ist das
   Feld leer, und alles läuft wie bisher.

## Schritt 2 – Video-/Spiele-Apps (größter Gewinn, 2 Automationen)

**Automation A – „geöffnet“:**
1. Kurzbefehle → **Automation → +** → **App**.
2. **Apps auswählen:** YouTube, TikTok, Netflix, Spiele … (alles, was viel Akku zieht).
3. **„Wird geöffnet“** anhaken, **„Sofort ausführen“** wählen, „Bei Ausführen benachrichtigen“ aus.
4. Aktion **„Kurzbefehl ausführen“** → **Nautilus Akku**; den kleinen Pfeil aufklappen → **Eingabe:** `auf Video`

**Automation B – „geschlossen“:** genau gleich, aber **„Wird geschlossen“** und Eingabe `zu Video`.

## Schritt 3 – Übrige oft genutzte Apps (2 Automationen)

Wie Schritt 2, mit den Apps, die Du sonst viel nutzt (Safari, WhatsApp, Instagram, Mail …):
- geöffnet → Eingabe `auf Apps`
- geschlossen → Eingabe `zu Apps`

Wichtig: eine App nur in **einer** Gruppe. Die Gruppennamen sind frei wählbar („auf Spiele“ / „zu Spiele“ geht
genauso) – der Pi lernt für jede Gruppe den eigenen Verbrauch. Entscheidend sind die Wörter **auf** und **zu** am Anfang.

## Schritt 4 – Schwellen (Sicherheitsnetz, je Schwelle 1 Automation)

1. **Automation → +** → **Batteriestand**.
2. Regler auf z. B. **80 %**, **„Fällt unter 80 %“**, „Sofort ausführen“.
3. Aktion **„Kurzbefehl ausführen“** → **Nautilus Akku**, Eingabe: `schwelle`
4. Wiederholen für **60 %, 40 %, 20 %** (gut) – oder alle 10 % von 90 bis 10 (am besten).

Der Pi merkt sich von selbst, welche Schwellen ein Gerät hat (sichtbar in der Karte „Akku-Gesundheit“).

---

## Schritt 5 – Stromsparmodus (2 Automationen, 2 Minuten)

Im Stromsparmodus verbraucht das iPhone deutlich weniger. Weiß der Pi davon, schätzt er in dieser Zeit nicht zu tief.

1. **Kurzbefehle → Automation → +** → **Stromsparmodus** → **„Wird aktiviert“** → **„Sofort ausführen“**.
2. Aktion **„Kurzbefehl ausführen“** → **Nautilus Akku**, Eingabe: `spar an`
3. Zweite Automation: **Stromsparmodus** → **„Wird deaktiviert“** → **„Sofort ausführen“** →
   **„Kurzbefehl ausführen“** → **Nautilus Akku**, Eingabe: `spar aus`

Voraussetzung wie bei allen Auslösern: Schritt 1 (der Kurzbefehl reicht seine Eingabe als `trigger` weiter).
Vergisst eine Automation einmal „spar aus“: Spätestens beim Laden über 80 % oder nach 24 Std gilt der Modus als aus.

---

## Ganz ohne Automation: das Nutzungs-Signal

Läuft am iPhone Tailscale mit „Use Tailscale DNS“ (Werbeblocker), sieht der Pi, wie viele Internet-Anfragen das
Gerät stellt – viele heißt „wird benutzt“, kaum welche heißt „liegt herum“. Die Akkuschätzung nutzt das zwischen zwei
Meldungen automatisch. Welche Adresse zu welchem Gerät gehört, lernt der Pi aus den Akku-Meldungen selbst.
Gespeichert wird nur die Anzahl je 10 Minuten, nie welche Seiten aufgerufen wurden. In der Simulation sank der Fehler
damit von etwa 2,4 % auf etwa 1,6 % – ganz ohne zusätzliche Meldungen.

---

## Gut zu wissen

- **Lernzeit:** Der Pi braucht ein paar Tage mit den neuen Meldungen, bis er die Gruppen kennt. Davor rechnet er wie bisher.
- **Mehr Meldungen = kein Problem:** 30–40 kurze Meldungen am Tag sind für Pi und Akku unerheblich.
- **Fällt eine Automation mal aus,** verkraftet die Schätzung das (im Test mit 10 % Ausfällen: ≈ 0,8 %).
- **Anzeige:** Läuft eine überwachte App, zeigt die Gerätekarte „▶ Video“; in BIG GET → Akku steht „▶ Video läuft“.
- **Test:** Kurzbefehl einmal von Hand mit Eingabe ausführen – die Antwort endet dann z. B. mit „(auf video)“.
- **iPad:** genauso – eigener Gerätename im Kurzbefehl, Automationen dort anlegen.
- Eigene API-Nutzung: `POST /battery {"device": "iPhone", "battery": 59, "trigger": "schwelle"}`.
