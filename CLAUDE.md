# Hinweise für die Arbeit an der öffentlichen Fassung von Bunker: Nautilus

- **Öffentliches Repository:** Hier landen niemals persönliche Daten – keine Namen, Mailadressen, Tailscale-Adressen,
  Tailnet-Namen, Home-Ordner mit Benutzernamen, Orte oder Gerätenamen von echten Personen. Beispiele immer mit
  Platzhaltern (`deine.adresse@icloud.com`, `100.x.y.z`, `/home/pi`, „Berlin“).
- **Wächter-Test:** `myweb/tests/test_privacy.py` sucht bei jedem Testlauf nach persönlichen Daten. Er muss grün sein,
  bevor etwas gepusht wird. Neue gesperrte Wörter nur als Fingerabdruck eintragen (nie im Klartext).
- **Nicht enthalten:** Module, die nur für eine einzelne Person gebaut wurden, kommen nicht hierher.
- **Versionen:** Jede gepushte Änderung in `myweb/` bekommt eine neue BunkerOS-Version
  (`cd myweb && python3 tools/bump.py groß|mittel|klein "Kurztitel" "Punkt 1" …`), Texte verständlich ohne Technik-Jargon.
- **Veröffentlichungen:** Jede neue Version auf `main` wird automatisch zu einem GitHub-Release
  (`.github/workflows/release.yml`). Installierte Pis holen nur Releases, nicht jeden Commit – also ab der Veröffentlichung nie ein
  Release von Hand löschen oder die Versionsnummer zurückdrehen. (Vor der Veröffentlichung wurde die Zählung einmal
  auf V1.1.1 zurückgesetzt, Dezember 2026.)
- **Sprache:** Oberfläche und Anleitungen auf Deutsch, mit „Du“ – dazu eine englische Fassung. Deutsche Texte sind der
  Schlüssel, die Übersetzung steht in `myweb/i18n/en.json` (fehlt sie, erscheint Deutsch). Neue sichtbare Texte immer
  markieren – Vorlagen `{{ _("…") }}`, JavaScript `T("…")`, Python `_tr("…", name=wert)` – und gleich den englischen
  Eintrag ergänzen. Das Haupt-README (`README.md`) ist englisch, die deutsche Fassung heißt `README.de.md`; die englische Anleitung liegt in `anleitung/en/` (bei Änderungen beide mitziehen).
  Storymodus, Fehlerbericht (Diagnose) und Versionsverlauf bleiben deutsch.
- **Keine Geheimnisse:** Zugangsdaten nur in `.env` auf dem Pi, nie in Code, Tests oder Anleitungen.
- **Design:** Neue Oberflächen folgen `design/STYLEGUIDE.md` (Farben, Schriftskala `--fs-1…9`, Tippflächen, Kontrast) – nur CSS-Variablen, Hell und Dunkel immer beide prüfen.
- **Geschichte nur versiegelt:** `myweb/story/` enthält ausschließlich die vier `.sealed`-Dateien (Teil 1 und 2, je Deutsch und Englisch; entstehen im privaten Repo). Nie Klartext, Lösungen oder Szenen-Namen der Story in Code, Tests, Anleitungen oder Update-Texte schreiben – `tests/test_public_story.py` prüft das. Dasselbe gilt für die geheimen Abzeichen außerhalb der Geschichte (`services/funde.py`): Namen und Bedingungen stehen nur versiegelt in `nautilus.sealed`.
