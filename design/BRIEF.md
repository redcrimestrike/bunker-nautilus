# Design-Brief: Bunker: Nautilus

Teil der Design-Unterlagen (`design/`): **BRIEF.md** (was und für wen, Stimmung, Technik) · **MARKE.md** (Name, Logo, Sprache, Berührungspunkte) · **STYLEGUIDE.md**
(Regeln und Tokens) · **AUFGABEN.md** (was gebaut wurde und was ansteht). Arbeitsweise:
**Definieren → Bauen → Prüfen → Verfeinern** – jede Oberfläche wird nach dem Bauen am iPhone (390 px) und am
Laptop (1440 px) in Hell und Dunkel angesehen und dann nachgeschärft.

## Was wir bauen
Eine Kontrollzentrale für den Raspberry Pi: Akkus aller Geräte, Gewohnheiten mit Tauch-Welt, Aufgaben, Wetter,
Mail, Berichte, Werbeblocker – und ein eigenes Story-Spiel. Alles läuft auf dem eigenen Pi, ohne Cloud.

## Für wen
- **Die Besitzerin / der Besitzer:** schaut mehrmals täglich am iPhone drauf (Sekunden, nicht Minuten), am Laptop
  gelegentlich ausführlich. Will auf einen Blick wissen: Ist alles ruhig? Was ist heute dran?
- **Neue Nutzer der öffentlichen Version:** haben gerade einen Pi eingerichtet, kennen das Projekt nur aus der README.
  Der erste Eindruck (README → Installation → Assistent) entscheidet, ob sie dem Ganzen vertrauen.

## Ziele (in dieser Reihenfolge)
1. **Vertrauen:** wirkt solide und gepflegt – wie ein Instrument, nicht wie ein Bastelprojekt.
2. **Überblick in 3 Sekunden:** Begrüßung und Kurz-Chips sagen, ob etwas zu tun ist.
3. **Freude:** Tauch-Welt, Kisten und Story belohnen, ohne beim Arbeiten zu stören.

## Stimmung („Mood Board“ in Worten)
- **Bild:** Ein Forschungs-U-Boot der 1950er, frisch restauriert. Tiefsee-Blau, Messing-Beschriftungen,
  Bullaugen-Licht, ein leises Sonar.
- **Die Tiefsee-Fläche** (`.deep`) ist das Markenzeichen: dunkles Marineblau mit Lichtschein oben rechts, ein paar
  Plankton-Punkte, messingfarbene Kleinschrift („Kicker“) in Monospace. Sie steht überall dort, wo man „ankommt“:
  Kopf des Dashboards, Kopf jeder Unterseite, Begrüßung im Assistenten, README-Banner, Storymodus.
- **Darunter** ist es hell und ruhig (bzw. dunkel im Dunkelmodus): weiße Karten, viel Luft, eine Akzentfarbe.
- **Vorbilder:** Dieter Rams (Braun-Geräte: Ordnung, ehrliche Anzeigen), Swiss Style (Raster), der Kontrollraum
  aus Filmen wie „20.000 Meilen unter dem Meer“ – aber zurückhaltend, nie kostümiert.
- **Nicht:** Neon-Glow, Glas überall, verspielte Schriften, Stock-Illustrationen.

## Technik (Anforderungen)
- FastAPI + Jinja-Templates, reines CSS mit Variablen (`myweb/static/app.css`), Vanilla-JS – **kein Build-Schritt,
  keine Webfonts, keine Frameworks.** Muss auf einem Pi 3 flott laufen und offline starten (Service Worker).
- Mobil zuerst, voll responsiv; Hell, Dunkel und „Abyss“; fünf Akzentfarben; drei Schriftgrößen und Dichten.
- WCAG 2.2 AA: Kontrast ≥ 4,5 : 1, Tippflächen ≥ 24 px (Standard 32 px), Tastatur-Fokus sichtbar, Bewegung abschaltbar.
