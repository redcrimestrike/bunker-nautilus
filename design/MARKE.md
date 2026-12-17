# ⚓ Marke: Bunker: Nautilus

Die Markenrichtlinien – damit sich Nautilus überall gleich anfühlt: im Dashboard, im Storymodus, in Mitteilungen,
Mails, auf GitHub und auf dem Home-Bildschirm. Ergänzt **STYLEGUIDE.md** (Regeln fürs Bauen) und **BRIEF.md**
(Ziele und Stimmung).

---

## 1. Fundament

### Positionierung
> **Für Menschen mit einem Raspberry Pi,** die ihren Alltag (Geräte, Gewohnheiten, Aufgaben, Wetter, Mail) an einem
> Ort sehen wollen, **ist Bunker: Nautilus eine Kontrollzentrale für zu Hause,** die alles auf dem eigenen Pi hält
> und dabei Freude macht. **Anders als** Cloud-Dashboards und nüchterne Admin-Oberflächen **verbindet Nautilus**
> Ordnung wie bei einem Messgerät mit einer eigenen Welt: Tauch-Welt, Schatzkisten und ein Story-Spiel.

### Persönlichkeit
1. **Verlässlich** – zeigt ehrlich, was ist („meldet sich nicht“, „vermutlich“). Nichts wird beschönigt.
2. **Ruhig** – meldet sich nur, wenn es wirklich etwas zu tun gibt. Rot ist selten.
3. **Abenteuerlustig** – hinter der Ordnung wartet die Tiefsee: Belohnungen, Geheimnisse, eine Geschichte.
4. **Herzlich** – spricht mit „Du“, freundlich und ohne Fachchinesisch.

### Werte
| Wert | So zeigt er sich |
|---|---|
| **Deine Daten bleiben bei Dir** | alles auf dem eigenen Pi; Standort, Mails, Spielstand verlassen ihn nicht |
| **Verständlich statt technisch** | Update-Texte, Fehler und Anleitungen ohne Jargon |
| **Freude am Dranbleiben** | Tiefe statt Punkte, Kisten statt Abzeichen-Flut, Story als Belohnung |

### Archetyp
- **Primär: Der Entdecker** – Neugier, Tiefe, Unbekanntes erkunden (Tauch-Welt, Story, Geheimnisse).
- **Sekundär: Der Weise** – Überblick, Verlässlichkeit, ehrliche Diagnose (Akku-Schätzung, Wächter, Fallprotokoll).
- **Für die Sprache heißt das:** neugierig und kundig, nie belehrend. Auf Entdecken neugierig machen, beim Arbeiten
  sachlich bleiben.

---

## 2. Name

| Form | Wann | Beispiel |
|---|---|---|
| **Bunker: Nautilus** | voller Name – Titel, Fenster, Mails, Mitteilungen, README | „Neues Gerät bei Bunker: Nautilus“ |
| **Nautilus** | Kurzform – Home-Bildschirm, im Fließtext nach der ersten Nennung | „Nautilus taucht auf 112 m.“ |
| **BunkerOS** | das „Betriebssystem“ – nur mit Versionsnummer | „BunkerOS V1.1.1“ |
| **Nautilus – Deeper than ever** | der Storymodus | Titelbildschirm, Spielmenü |

- Immer **mit Doppelpunkt** und Leerzeichen danach: `Bunker: Nautilus` – nie „Bunker Nautilus“ oder „Bunker-Nautilus“
  (Ausnahme: technische Namen wie das Repository `bunker-nautilus` oder interne Kennungen).
- Ein automatischer Test (`tests/test_brand.py`) passt auf, dass in Seiten-Titeln kein Name ohne Doppelpunkt steht.
- Bewusst unverändert: der Anmelde-Bereich des Browsers (sonst fragt jedes Gerät erneut nach dem Passwort) sowie
  interne Kennungen in Pi-hole und Diagnose.

---

## 3. Logo & App-Symbol

**Das Bullauge:** ein Messing-Bullauge mit Nieten, dahinter die Tiefsee mit dem U-Boot und seinen leuchtenden
Fenstern (`myweb/static/logo.svg`; daraus `icon-192/512`, `icon-maskable`, `apple-touch-icon`, `splash-logo`).

- **Schutzraum:** rundherum mindestens ⅛ der Logobreite frei.
- **Mindestgröße:** 16 px (Browser-Tab); unter 32 px nur das Bullauge ohne Schrift daneben.
- **Hintergrund:** am besten auf der Tiefsee-Fläche oder Weiß; nie auf unruhigen Fotos.
- **Nicht:** verzerren, umfärben, Schatten oder Glow hinzufügen, das U-Boot herauslösen, das Bullauge eckig machen.
- **Wortmarke** neben dem Logo: „Bunker: Nautilus“ in der Systemschrift, Gewicht 700, ohne Effekte.

---

## 4. Farbe

Die Tiefsee ist die Marke, Messing die Auszeichnung, darunter Ruhe. Werte und Kontraste: **STYLEGUIDE.md → 2.**

| Rolle | Farbe | Hex |
|---|---|---|
| **Tiefsee** (Markenfläche) | Verlauf Marineblau | `#0f3a66` → `#0a2445` → `#061629`, Licht `#2f86d6` |
| **Messing** (Auszeichnung) | Gold | `#f2c14e` auf Tiefsee · `#c9971f` als Fläche im Hellen |
| **Meeresgrün** (Leben, Sonar) | Grün-Türkis | `#6fe3c1` |
| **Akzent** (Bedienung) | Blau | `#226cc8` hell · `#3d8fe8` dunkel |
| **Ruhe** (Arbeitsflächen) | Weiß / Nachtblau | `#ffffff`, `#f2f5f9` · `#111a2b`, `#0b1220` |

Verhältnis grob **60 · 30 · 10**: 60 % ruhige Fläche, 30 % Tiefsee und Text, 10 % Akzent und Messing.

---

## 5. Schrift

- **Systemschrift** für alles, was man liest und bedient – schnell, vertraut, auf jedem Gerät scharf.
- **Monospace in Großbuchstaben, gesperrt, Messing** für Kicker und Instrumente („BUNKEROS V1.1.1 · ALLE SYSTEME RUHIG“) –
  das ist die „Beschriftung auf dem Messingschild“.
- **Georgia** für das Erzählende: Leitsprüche und den Storymodus.
- Skala und Regeln: **STYLEGUIDE.md → 3.**

---

## 6. Sprache: Stimme & Ton

**Die Stimme bleibt immer gleich:** freundlich, klar, mit „Du“, auf Deutsch (Schönbrunner Hochdeutsch – kein Dialekt),
mit leiser Seefahrer-Färbung. **Wir sind:** ehrlich, ruhig, kundig, herzlich. **Wir sind nicht:** technisch,
alarmistisch, verniedlichend, werblich.

**Der Ton passt sich an:**

| Lage | Ton | Beispiel |
|---|---|---|
| Begrüßung | warm | „Willkommen an Bord!“ · „Guten Morgen, Alex“ |
| Alles in Ordnung | knapp, beruhigend | „Alle Systeme ruhig.“ |
| Hinweis | sachlich, mit Ausweg | „Noch kein Wetterort gewählt – unter Einrichtung kannst Du Orte hinzufügen.“ |
| Warnung | klar, nicht panisch | „iPhone meldet sich nicht seit 20 Stunden.“ |
| Fehler | ehrlich, mit Ursache | „Wetter konnte nicht aktualisiert werden – zeige letzte bekannte Werte.“ |
| Erfolg / Belohnung | feiernd, kurz | „Aufgetaucht mit +20 m Bonus!“ · „Eine Schatzkiste wartet.“ |
| Story | erzählend, atmosphärisch | „Das Sonar pingt. Irgendwo da unten wartet etwas.“ |

**Wortschatz der Welt:** an Bord, abtauchen, auftauchen, Tiefe (statt Punkte), Logbuch, Schatzkiste, Kapitän,
Funkspruch, Sonar. **Sparsam einsetzen** – in Arbeits-Texten (Akku, Mail, Updates) gilt Klarheit vor Seefahrt.

**Formalien:** Zahlen mit Einheit und Leerzeichen („41 %“, „20 Minuten“), Uhrzeit „09:41“, Datum „Samstag,
12. Dezember 2026“, Anführungszeichen „so“. Emojis als Symbol am Zeilenanfang (🔋 🎯 ⚓), nicht mitten im Satz.

---

## 7. Bildwelt & Symbole

- **Symbole:** eigene Linien-Symbole (`templates/_icons.html`, `icon()`), 1,8 px Strich (Wetter 1,5 px), runde Enden, in `--accent`
  bzw. `--sea` auf der Tiefsee. In Listen und Schnellzugriffen dürfen Emojis stehen – pro Eintrag eines.
- **Illustration:** flache Silhouetten in Tiefsee-Tönen mit warmem Licht (U-Boot, Lichtkegel, Plankton-Punkte,
  Wellen) – wie im Banner, im Logo und im Storymodus. Keine Fotos, keine Stock-Grafik, keine 3D-Renderings.
- **Belohnungen:** Kisten in Holz und Messing, Seltenheit über Farbe (Gewöhnlich → Legendär) und Glanz.

---

## 8. Berührungspunkte – Checkliste

| Ort | Steht die Marke? |
|---|---|
| Dashboard | ✅ Tiefsee-Kopf, Messing-Kicker, Logo in der Kopfleiste |
| Unterseiten (Statistik, Logbuch, Module …) | ✅ Tiefsee-Kopf mit „Bunker: Nautilus“-Kicker |
| Einrichtungs-Assistent | ✅ Tiefsee-Begrüßung mit Logo, „Schritt x von 5“ |
| Storymodus | ✅ eigene, dunklere Palette aus derselben Familie (Tiefsee, Messing-Gold) |
| Startbildschirm & App-Symbol | ✅ Bullauge auf `#0b1220` (Manifest: Name „Bunker: Nautilus“, kurz „Nautilus“) |
| Mitteilungen & Mails | ✅ Absender und Titel „Bunker: Nautilus“, Emoji vorn, Ton nach Kapitel 6 |
| GitHub-README & Anleitung | ✅ Banner im Nautilus-Look, Sprache mit „Du“ (nur öffentliche Version) |
| Offline-Seite | ✅ Logo und Wortmarke |

**Bei jeder neuen Oberfläche fragen:** Ist der Name richtig geschrieben? Wo kommt man an – braucht es die
Tiefsee-Fläche? Klingt der Text nach Nautilus (Du, ruhig, ehrlich)? Hell und Dunkel geprüft?
