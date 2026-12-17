# 9. Akkustand vom Windows-PC

[← 8. Wenn etwas nicht klappt](8-probleme.md) · Weiter: [10. Nautilus entfernen →](10-entfernen.md)

Dein Laptop kann seinen Akkustand genauso melden wie das iPhone: Ein kleines PowerShell-Skript liest den Akku aus und
schickt ihn an Nautilus. Die Windows-**Aufgabenplanung** startet es automatisch – stündlich sowie beim Hochfahren,
Anmelden, Entsperren und Aufwachen. Danach erscheint der Laptop im Dashboard bei den Geräten und im Akku-Verlauf.

Du brauchst zwei fertige Bausteine aus diesem Ordner:

| Datei | Was sie tut |
|---|---|
| [`windows/nautilus-akku.ps1`](windows/nautilus-akku.ps1) | das Skript – Du trägst nur Schlüssel, Adresse und Gerätenamen ein |
| [`windows/Nautilus-Akku.xml`](windows/Nautilus-Akku.xml) | die fertige Aufgabe für die Aufgabenplanung (task.xml) |

> 💡 Beide Dateien gehören in den Ordner **`C:\Nautilus`** – genau dort sucht die Aufgabe das Skript. Wer einen anderen
> Ordner will, ändert den Pfad in der XML-Datei (Zeile mit `-File "C:\Nautilus\nautilus-akku.ps1"`).

> 🤖 **Nicht sicher, wie das geht?** Frag [Claude](https://claude.ai) – beschreib einfach, was Du vorhast und wo Du
> hängst (gern mit Bildschirmfoto). Das hilft meist schneller als jede Suche.

## 1. Schlüssel erzeugen

Im Dashboard ganz unten bei **System → Kurzbefehl-Schlüssel**: Name `Laptop` eintragen → **Erzeugen** → **Kopieren**.
Der Schlüssel wird nur dieses eine Mal angezeigt. Jedes Gerät bekommt am besten seinen eigenen – dann kannst Du ihn
einzeln widerrufen, falls der Laptop verloren geht.

## 2. Ordner anlegen und Dateien herunterladen

Öffne **PowerShell** (Start → „PowerShell“ tippen → Enter) und füge diese Zeilen ein:

```powershell
New-Item -ItemType Directory -Force C:\Nautilus | Out-Null
$basis = "https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/anleitung/windows"
Invoke-WebRequest "$basis/nautilus-akku.ps1" -OutFile C:\Nautilus\nautilus-akku.ps1
Invoke-WebRequest "$basis/Nautilus-Akku.xml" -OutFile C:\Nautilus\Nautilus-Akku.xml
Unblock-File C:\Nautilus\nautilus-akku.ps1
notepad C:\Nautilus\nautilus-akku.ps1
```

Alternativ: Die beiden Dateien oben auf GitHub öffnen → **Download raw file** → nach `C:\Nautilus` verschieben.

## 3. Platzhalter ausfüllen

Im Editor (Notepad) stehen ganz oben drei Angaben. Nur diese änderst Du:

```powershell
$Schluessel = "HIER_DEN_SCHLUESSEL_EINTRAGEN"     # ← Deinen Schlüssel aus Schritt 1 einfügen
$Adresse    = "http://HIER_DIE_PI_ADRESSE:8000"   # ← Adresse Deines Pi, ohne „/“ am Ende
$Geraet     = "Laptop"                            # ← Name im Dashboard
```

So sieht das ausgefüllt aus (Beispielwerte):

```powershell
$Schluessel = "Bearer bn_AbC123…"                 # ganze kopierte Zeile – „Bearer “ davor darf bleiben
$Adresse    = "http://100.x.y.z:8000"              # Tailscale-Adresse: funktioniert auch unterwegs
$Geraet     = "Laptop"
```

Welche **Adresse**? Dieselbe, die Du im Browser für Nautilus öffnest:

- `http://100.x.y.z:8000` – die Tailscale-Adresse (empfohlen, siehe [Kapitel 4](4-tailscale.md)); dann muss am PC
  die Tailscale-App laufen
- `http://192.168.x.y:8000` – die Adresse im Heimnetz; dann meldet der Laptop nur zu Hause
- `https://….ts.net` – wenn Du HTTPS eingerichtet hast

**Speichern** (Strg + S) und den Editor schließen. Speichere die Datei nicht unter einem anderen Namen und nicht in einer
anderen Kodierung – Notepad behält die richtige von selbst.

## 4. Testlauf

In PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File C:\Nautilus\nautilus-akku.ps1 -Test
```

| Ausgabe | Bedeutung |
|---|---|
| `OK - Laptop 87 % (am Strom)` | ✅ Alles richtig – der Laptop erscheint jetzt im Dashboard |
| `Bitte zuerst oben im Skript Schlüssel und Adresse eintragen` | Platzhalter noch drin → Schritt 3 |
| `Antwort 401 - Schlüssel falsch oder widerrufen` | Schlüssel nicht vollständig kopiert → neuen erzeugen (Schritt 1) |
| `Antwort 404 - Adresse stimmt nicht ganz` | Bei `$Adresse` nur die Pi-Adresse eintragen, **ohne** `/battery` |
| `Versuch 1 fehlgeschlagen: … Zeitüberschreitung / nicht erreichbar` | Läuft Tailscale am PC? Öffnet sich die Adresse im Browser? |
| `Kein Akku gefunden (Desktop-PC?)` | Der PC hat keinen Akku – dann gibt es nichts zu melden |

## 5. Aufgabe importieren

**Mit der Maus:**

1. Start → **Aufgabenplanung** öffnen.
2. Rechts **Aufgabe importieren …** → `C:\Nautilus\Nautilus-Akku.xml` auswählen.
3. Es öffnet sich das Fenster mit allen Einstellungen – einfach **OK**.

**Oder mit einem Befehl** (PowerShell):

```powershell
schtasks /Create /XML "C:\Nautilus\Nautilus-Akku.xml" /TN "Nautilus Akku"
schtasks /Run /TN "Nautilus Akku"
```

Die Aufgabe läuft mit Deinem normalen Benutzerkonto (ohne Administratorrechte) und nur, wenn Du angemeldet bist.

**Was steckt in der Aufgabe?** Die wichtigsten Teile der XML-Datei:

```xml
<Triggers>
  <CalendarTrigger> … <Interval>PT1H</Interval> …      <!-- jede Stunde -->
  <BootTrigger>  <Delay>PT2M</Delay>                   <!-- 2 Minuten nach dem Hochfahren -->
  <LogonTrigger> <Delay>PT1M</Delay>                   <!-- 1 Minute nach dem Anmelden -->
  <SessionStateChangeTrigger> … SessionUnlock          <!-- nach dem Entsperren -->
  <EventTrigger> … Power-Troubleshooter, EventID=1     <!-- nach dem Aufwachen aus dem Standby -->
</Triggers>
<Settings>
  <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>   <!-- auch im Akkubetrieb -->
  <StartWhenAvailable>true</StartWhenAvailable>                   <!-- Verpasstes nachholen -->
  <ExecutionTimeLimit>PT5M</ExecutionTimeLimit>                   <!-- nach 5 Minuten abbrechen -->
</Settings>
<Exec>
  <Command>powershell.exe</Command>
  <Arguments>-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "C:\Nautilus\nautilus-akku.ps1"</Arguments>
</Exec>
```

## 6. Prüfen

- Im Dashboard steht der Laptop bei **Geräte** mit „vor x Minuten“.
- Das Protokoll zeigt die letzten Läufe: `notepad C:\Nautilus\nautilus-akku.log`
- In der Aufgabenplanung unter **Aufgabenplanungsbibliothek → Nautilus Akku** steht bei „Letztes Ergebnis“ `0x0`
  (erfolgreich). `0x1` heißt: nicht erreicht (siehe Protokoll), `0x2`: Platzhalter nicht ausgefüllt.

> 💡 Kurz nach dem Aufwachen ist das Netz oft noch nicht da. Das Skript versucht es deshalb bis zu dreimal im Abstand
> von 20 Sekunden – ein einzelnes „Versuch 1 fehlgeschlagen“ im Protokoll ist normal.

## Ändern oder entfernen

- **Schlüssel oder Adresse ändern:** `notepad C:\Nautilus\nautilus-akku.ps1` – die Aufgabe bleibt, wie sie ist.
- **Entfernen:**

  ```powershell
  schtasks /Delete /TN "Nautilus Akku" /F
  Remove-Item -Recurse C:\Nautilus
  ```

  Danach den Schlüssel im Dashboard bei **Kurzbefehl-Schlüssel** widerrufen.

Weiter mit **[10. Nautilus entfernen →](10-entfernen.md)**
