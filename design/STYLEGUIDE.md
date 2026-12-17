# 🌊 Styleguide: Bunker: Nautilus

Das Design-System von Bunker: Nautilus – Farben, Schrift, Abstände, Bausteine und die Regeln dahinter.
Die **Quelle der Wahrheit** sind die CSS-Variablen in [`myweb/static/app.css`](../myweb/static/app.css) (`:root`);
[`tokens.json`](tokens.json) ist dieselbe Liste maschinenlesbar. Technik: reines CSS mit Custom Properties –
kein Tailwind, kein Build-Schritt. Hell- und Dunkelmodus sind immer beide Pflicht.

---

## 1. Charakter

> **Ein altes Forschungs-U-Boot – aufgeräumt wie ein gutes Instrument.**

| Wir sind … | … aber nicht |
|---|---|
| ruhig, präzise, vertrauenswürdig | kühl oder technisch-abweisend |
| verspielt im Detail (Tauch-Welt, Kisten, Story) | kindisch oder überladen |
| dicht an Information | gedrängt |

Leitbilder: **Dieter Rams** („so wenig Design wie möglich“), **Massimo Vignelli** (wenige, klar gestufte Größen),
**Swiss Style** (ein Raster, das sich füllt). Die Tiefsee liefert die Farbe: Marineblau, Akzentblau, Gold als Auszeichnung.

---

## 2. Farben

### 2.1 Grundfarben

Kontrast jeweils gegen die Kartenfläche (`--surface`). Ziel: Text ≥ 4,5 : 1 (WCAG AA).

| Variable | Rolle | Hell | Kontrast | Dunkel | Kontrast |
|---|---|---|---|---|---|
| `--bg` | Seitenhintergrund | `#f2f5f9` | – | `#0b1220` | – |
| `--surface` | Karten, Knöpfe | `#ffffff` | – | `#111a2b` | – |
| `--surface-2` | Eingabefelder, ruhige Flächen | `#f6f8fb` | – | `#162135` | – |
| `--text` | Haupttext, Titel | `#141a26` | 17,4 | `#e8eef7` | 14,9 |
| `--text-2` | Fließtext zweiter Ordnung | `#475064` | 8,1 | `#b3bfd2` | 9,4 |
| `--muted` | Metadaten, Zeitstempel, Hinweise | `#626b7d` | 5,4 | `#8593aa` | 5,6 |
| `--border` | Rahmen, Trennlinien | `#e1e6ee` | – | `#223049` | – |
| `--track` | Balken-Hintergrund, Segment-Schalter | `#e9edf3` | – | `#1c2840` | – |
| `--accent` | Links, aktive Zustände, Hauptaktion | `#226cc8` | 5,2 | `#3d8fe8` | 5,2 |
| `--accent-fill` | Akzent als Fläche mit weißer Schrift | `#2667b8` | 5,7 (weiß darauf) | `#2667b8` | 5,7 |
| `--accent-soft` | Fokus-Ring, sanfte Hinterlegung | `#e8f1fc` | – | `#15283f` | – |
| `--gold` | Auszeichnung: Fokus, Rekorde, Kisten | `#c9971f` | 2,6 ⚠️ | `#f2c14e` | 10,4 |

⚠️ **Gold ist im hellen Modus keine Textfarbe** – nur für Flächen, Rahmen, Symbole und den Fokus-Ring.

Dazu gibt es **„Abyss“** (`data-theme="abyss"`): wie Dunkel, aber mit reinem Schwarz als Hintergrund für OLED-Bildschirme.

### 2.2 Signalfarben

| Variable | Bedeutung | Hell | Kontrast | Dunkel | Kontrast |
|---|---|---|---|---|---|
| `--good` | erledigt, lädt, gesund | `#157a4c` | 5,4 | `#3fb27f` | 6,5 |
| `--warn` | Achtung, bald fällig | `#8a5f00` | 5,6 | `#e0a526` | 7,9 |
| `--bad` | Fehler, Warnung, zerstörerisch | `#c43a3a` | 5,2 | `#ef6262` | 5,5 |

Hinterlegte Etiketten mischen die Signalfarbe mit 12–16 % auf transparent:
`background: color-mix(in srgb, var(--bad) 14%, transparent); color: var(--bad);`

### 2.3 Wählbare Akzentfarben (Menü → Darstellung)

| `data-accent` | Hell (Text ≥ 4,5) | Dunkel | Schrift auf Akzent (dunkel) |
|---|---|---|---|
| *(Standard)* Blau | `#226cc8` | `#3d8fe8` | weiß |
| `gold` | `#94690a` | `#f2c14e` | `#1d1500` |
| `emerald` | `#0f7d63` | `#34c495` | `#03211a` |
| `coral` | `#bf4038` | `#f2766b` | `#2a0703` |
| `violet` | `#6a52d6` | `#9783f2` | `#120a33` |

Neue Bausteine verwenden **immer `var(--accent)`**, nie ein festes Blau – sonst greift die Akzentwahl nicht.

### 2.4 Diagrammfarben

`--series-1` … `--series-6` (Blau, Orange, Grün, Gelb, Rosa, Dunkelgrün) – für Linien und Legenden, in beiden Modi
abgestimmt. Reihenfolge nicht ändern: Geräte behalten so ihre Farbe.

### 2.5 Farben richtig einsetzen

- **Akzent** nur für das, was man antippen kann oder was gerade aktiv ist. Pro Karte höchstens **eine** Hauptaktion (`.btn.primary`).
- **Rot hat Gewicht, weil es selten ist.** Ein Zustand bekommt **ein** Warnsignal – nicht Etikett *und* rote Zeile.
  Die Erklärung darunter bleibt `--muted`.
- **Zerstörerische Aktionen** (Löschen, Entfernen) sind erst grau/dezent und werden rot beim Antippen bzw. im Bestätigungsschritt.
- **Farbe nie allein**: Jedes Signal hat zusätzlich ein Symbol oder Wort („still“, ⚠️, ✓).
- Text-Hierarchie: Titel `--text` → Fließtext `--text-2` → Metadaten `--muted`. Mehr Stufen gibt es nicht.

### 2.6 Tiefsee-Fläche (Markenzeichen)

In Hell **und** Dunkel gleich – sie ist die „Außenhaut“ der Nautilus.

| Variable | Wert | Rolle |
|---|---|---|
| `--deep-1` → `--deep-3` | `#0f3a66` → `#0a2445` → `#061629` | Verlauf von oben nach unten (160°) |
| `--deep-glow` | `#2f86d6` | Lichtschein oben rechts |
| `--deep-ink` | `#eaf2ff` | Text auf der Fläche (Überschriften weiß) |
| `--deep-ink-2` | `#a9c4e4` | Nebentext auf der Fläche (8 : 1) |
| `--brass` | `#f2c14e` | Messing-Kicker auf der Fläche (9 : 1) |
| `--sea` | `#6fe3c1` | Meeresgrün für Symbole auf der Fläche |

Einsatz: Kopf des Dashboards (`.hero`), Kopf jeder Unterseite (Überschrift direkt nach dem Zurück-Link), Begrüßung im
Assistenten (`.deep`), README-Banner (`design/banner.svg`), Storymodus. **Nicht** für normale Karten – die Fläche
markiert „hier kommst Du an“, sonst verliert sie ihre Wirkung.

---

## 3. Typografie

### 3.1 Schriften

| Rolle | Schrift | Wo |
|---|---|---|
| Oberfläche | Systemschrift: `-apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, sans-serif` | überall |
| Technik | `ui-monospace, SFMono-Regular, Menlo, monospace` | Versionen, Statuszeile „BUNKEROS …“, Adressen, Tokens |
| Erzählung | `Georgia, "Times New Roman", serif` | Leitsprüche, Storymodus |

Keine Webfonts: die Seite muss am Pi und offline sofort stehen.

### 3.2 Schriftskala

Basis: `body { font: .9375rem/1.5 … }` (15 px). Über „Darstellung → Schriftgröße“ skaliert die ganze Skala mit (`rem`).

| Token | Größe | ≈ px | Einsatz |
|---|---|---|---|
| `--fs-1` | `.72rem` | 11,5 | **Untergrenze**: Etiketten, Pillen, Achsen |
| `--fs-2` | `.8rem` | 12,8 | Metadaten, Kartenzusatz (`.card-sub`), kleine Knöpfe |
| `--fs-3` | `.88rem` | 14 | Knöpfe, Chips, Hinweise, Listen |
| `--fs-4` | `1rem` | 16 | Kartentitel, wichtige Zeilen |
| `--fs-5` | `1.15rem` | 18,4 | hervorgehobene Werte |
| `--fs-6` | `1.3rem` | 20,8 | große Kennzahlen in Karten |
| `--fs-7` | `1.6rem` | 25,6 | Seitentitel, Begrüßung (mobil) |
| `--fs-8` | `2rem` | 32 | Kennzahl-Helden (Tiefe, Temperatur) |
| `--fs-9` | `2.6rem` | 41,6 | Begrüßung am Laptop |

**Regeln:** Nur Tokens verwenden – keine freien `rem`-Werte. Nichts unter `--fs-1`. Eingabefelder am iPhone
mindestens 16 px (sonst zoomt Safari).

### 3.3 Gewichte & Zeilenhöhe

| Gewicht | Einsatz |
|---|---|
| 400 | Fließtext |
| 550 | Knöpfe, betonte Zeilen |
| 600 | Etiketten, Pillen, Tabellenköpfe |
| 650–700 | Kartentitel, Kennzahlen |

Zeilenhöhe: Fließtext **1,5**, Titel **1,2**, Kennzahlen 1. Zahlen in Tabellen und Anzeigen mit
`font-variant-numeric: tabular-nums` (Klasse `.num`), damit nichts springt.

---

## 4. Abstände, Raster, Formen

| Variable | Standard | Kompakt | Luftig | Einsatz |
|---|---|---|---|---|
| `--gap` | 14 px | 10 px | 20 px | Abstand zwischen Karten |
| `--card-pad` | 15 px 17 px | 12 px 14 px | 20 px 22 px | Innenabstand Karte |

Die Dichte stellt jedes Gerät selbst ein (Menü → Darstellung → Dichte).

**Abstands-Stufen für neue Bausteine** (4er-Raster mit Halbschritten): `4 · 6 · 8 · 10 · 12 · 14 · 18 · 22 · 28` px.
Innerhalb einer Gruppe eng (4–8), zwischen Gruppen weit (14–22) – Nähe zeigt Zusammengehörigkeit (Gestalt).

| Form | Wert |
|---|---|
| `--radius` | 18 px – Karten, große Flächen |
| `--radius-sm` | 10 px – Knöpfe, Eingaben, innere Kästen |
| Pille | 999 px – Chips, Etiketten, Status |

**Raster:** Dashboard = 12 Spalten (`.grid`, `.span-4/6/8/12`), unter 961 px alles einspaltig; am Laptop ordnet
ein Mauerwerk-Raster die Karten lückenlos an. Wiederholte Kacheln nutzen
`repeat(auto-fit, minmax(…, 1fr))` – **`auto-fit`, nicht `auto-fill`**, damit eine Reihe nie halb leer bleibt.

---

## 5. Tiefe & Bewegung

| Variable | Einsatz |
|---|---|
| `--shadow` | Ruhezustand von Karten und Chips |
| `--shadow-hover` | angehobene Karte / offene Kiste |
| `--hairline` | feine Lichtkante oben (nur hell) |

| Dauer | Einsatz |
|---|---|
| `.15s` | Hover, Fokus, Farbe |
| `.3–.35s` | Auf-/Zuklappen, Einblenden |
| `.55–.6s` | Feiern: Kiste öffnen, Meilenstein, Fortschritt |

Bewegung ist Belohnung, nicht Deko. Alles respektiert `prefers-reduced-motion` und die Einstellung
„Bewegungen → Reduziert“ (`data-motion="reduce"`).

**Ebenen (z-index):** Inhalt 0–1 · klebende Leisten 20–25 · Dialoge/Kisten 100 · Hinweise (Toasts) 199–200.

---

## 6. Bausteine

### Karte
```html
<section class="card span-6" data-fold id="beispiel">
  <div class="card-head">
    <h2 class="card-title">{{ icon("sub") }} Titel</h2>
    <span class="card-sub">Zusatzinfo</span>
  </div>
  …
</section>
```
Titel immer mit Symbol (`icon()`-Makro, Farbe `--accent`), Zusatz rechts in `--muted`. `data-fold` macht die Karte
auf-/zuklappbar. Die Kurzinfo bricht nur zwischen Wörtern um; passt sie nicht neben den Titel,
steht sie als ganze Zeile darunter (der Pfeil bleibt oben rechts). **Nach Änderungen jede Karte auch eingeklappt
am iPhone ansehen.** Nie `display: flex` auf Elemente mit gemischtem Text setzen – Flex schluckt die Leerzeichen
zwischen Textteilen („112 mTiefe“).

### Knöpfe
| Klasse | Einsatz |
|---|---|
| `.btn` | Standard: Rahmen, Kartenfläche |
| `.btn.primary` | **die eine** Hauptaktion: Akzentfläche, `--accent-ink` |
| `.btn.ghost` | leise Aktion ohne Rahmen |
| `.btn.danger` | zerstörerisch (rote Schrift, keine rote Fläche) |
| `.btn.small` | in dichten Zeilen |

Knöpfe sind mindestens **32 px** hoch (`--tap`), am iPhone ideal 44 px.

### Eingaben
`.input` (auch `textarea.input`, `select`): Fläche `--surface-2`, Rahmen `--border`, Radius `--radius-sm`;
Fokus = Akzent-Rahmen + 3 px Ring in `--accent-soft`. Beschriftung steht **über** dem Feld, nicht als Platzhalter.

### Chips & Etiketten
| Klasse | Aussehen | Einsatz |
|---|---|---|
| `.chip` | Pille mit Rahmen und Schatten | Kurz-Überblick im Kopf („4 Geräte“) – antippbar |
| `.chip.alert` | rote Schrift, roter Rahmen | dringender Überblick (Wetterwarnung) |
| `.pill` | Pille auf `--track` | neutraler Status |
| `.dpill.good/.busy/.idle/.warn` | Signalfarbe 14 % hinterlegt | Gerätezustand |

### Tiefsee-Fläche & Kicker
```html
<div class="deep" style="padding: 20px">
  <span class="kicker">Schritt 1 von 5 · Einrichtung</span>
  <h1>Willkommen an Bord!</h1>
  <p class="lead">…</p>
</div>
```
`.kicker` = Messing-Kleinschrift in Monospace, Großbuchstaben, gesperrt. Auf der Tiefsee-Fläche in `--brass`,
auf hellem Grund in `--accent` (Gold wäre dort zu blass). Unterseiten bekommen den Tiefsee-Kopf automatisch:
`<a class="back" …>` gefolgt von `<h1>` – der Kicker „Bunker: Nautilus“ kommt per CSS dazu.

### Weitere
- `.seg` – Segment-Schalter (z. B. Hell/Dunkel), aktiver Teil auf `--surface`.
- `.notice` / `.notice.error` – Hinweistext in Karten (`.error` nur für echte Fehler); `.empty` – Leerzustand: gestrichelter Kasten mit 🫧, ein Satz, der sagt, wie es sich füllt.
- `details > summary` – Aufklappzeilen, mindestens 32 px hoch; reine Infos als **ⓘ** (`.why`), Text dann als
  `.sr-only` für Vorlesehilfen.
- `.fold-btn` – Auf-/Zuklapp-Pfeil, Trefferfläche 32 × 32 px.
- `:focus-visible` – überall **2 px goldener Rahmen** mit 2 px Abstand. Nie entfernen.

---

## 7. Storymodus „Nautilus – Deeper than ever“

Eine eigene Welt mit eigener Palette (in `templates/bord.html`) – bewusst dunkler und filmischer als das Dashboard:

| Variable | Wert | Rolle |
|---|---|---|
| `--fg` | `#eaf2ff` | Text (16,9 : 1 auf Tiefsee) |
| `--muted` | `#8fb3d9` | Nebentext (8,7 : 1) |
| `--acc` | `#4fb3ff` | Akzent, Hauptknopf |
| `--gold` | `#ffd27a` | Abzeichen, Enden, Schlüssel |
| `--glass` | `rgba(6, 16, 30, .82)` | Glas-Flächen über der Szene |
| `--line` | `rgba(255, 255, 255, .12)` | Rahmen |

Titel in gesperrter Großschrift, Untertitel in Georgia kursiv, Erzählung in Georgia. Ein Bildschirm = ein Fokus
(Titel → ein Knopf). Alles Weitere öffnet sich in Glas-Panelen.

---

## 8. Checkliste für neue Funktionen

- [ ] Nur Variablen: Farbe `var(--…)`, Schrift `var(--fs-…)`, Radius `var(--radius…)` – keine festen Werte.
- [ ] Hell **und** Dunkel geprüft (auch „Abyss“ und eine andere Akzentfarbe).
- [ ] Text ≥ 4,5 : 1 Kontrast, große Schrift ≥ 3 : 1; Gold im hellen Modus nie als Text.
- [ ] Tippflächen ≥ 24 px (Pflicht), ≥ 32 px (unser Standard), 44 px am iPhone ideal.
- [ ] Ein Zustand = ein Signal. Rot nur für echte Probleme und zerstörerische Aktionen.
- [ ] Pro Karte höchstens eine `.btn.primary`.
- [ ] Am iPhone (390 px) und am Laptop (≥ 1440 px) angesehen; keine halbleeren Reihen.
- [ ] Bewegung abschaltbar, Symbole haben Beschriftung oder `aria-label`.
