# nautilus-akku.ps1 – meldet den Akkustand dieses Windows-PCs an Bunker: Nautilus
#
# Ablage:     C:\Nautilus\nautilus-akku.ps1
# Gestartet:  von der Aufgabe "Nautilus Akku" (Datei Nautilus-Akku.xml) – stündlich sowie beim Hochfahren,
#             Anmelden, Entsperren und Aufwachen
# Protokoll:  C:\Nautilus\nautilus-akku.log (nur die letzten 200 Zeilen)
# Testlauf:   powershell -ExecutionPolicy Bypass -File C:\Nautilus\nautilus-akku.ps1 -Test
#
# Anleitung:  anleitung/9-pc-akku.md

param([switch]$Test)

# ======================= HIER DEINE ANGABEN EINTRAGEN =======================

# 1) Kurzbefehl-Schlüssel: Dashboard -> System -> Kurzbefehl-Schlüssel -> Name "Laptop" -> Erzeugen -> Kopieren.
#    Die ganze kopierte Zeile einfügen ("Bearer bn_..." oder nur "bn_..." – beides geht). Nie weitergeben!
$Schluessel = "HIER_DEN_SCHLUESSEL_EINTRAGEN"

# 2) Adresse Deines Pi – dieselbe, die Du im Browser öffnest, ohne Schrägstrich am Ende. Beispiele:
#    http://100.x.y.z:8000              (Tailscale-Adresse, empfohlen – funktioniert auch unterwegs)
#    http://192.168.1.50:8000           (nur im Heimnetz)
#    https://nautilus.dein-netz.ts.net  (nach dem HTTPS-Kapitel)
$Adresse = "http://HIER_DIE_PI_ADRESSE:8000"

# 3) Name, unter dem der PC im Dashboard erscheint
$Geraet = "Laptop"

# ============================================================================

$ErrorActionPreference = "Stop"
$Ordner = if ($PSScriptRoot) { $PSScriptRoot } else { "C:\Nautilus" }
$Log = Join-Path $Ordner "nautilus-akku.log"

function Schreib($Text) {
    if ($Test) { Write-Host $Text }
    try {
        "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') - $Text" | Out-File -FilePath $Log -Append -Encoding utf8
        $Zeilen = @(Get-Content $Log -ErrorAction SilentlyContinue)
        if ($Zeilen.Count -gt 200) { $Zeilen | Select-Object -Last 200 | Set-Content $Log -Encoding utf8 }
    } catch {}
}

# Platzhalter noch drin? Dann klar sagen, was fehlt – statt es stündlich vergeblich zu versuchen
if ($Schluessel -like "HIER_*" -or $Adresse -like "*HIER_*") {
    Schreib "Bitte zuerst oben im Skript Schlüssel und Adresse eintragen (Platzhalter HIER_...)."
    exit 2
}
$Schluessel = ($Schluessel -replace '^\s*Bearer\s+', '').Trim()
$Url = $Adresse.Trim().TrimEnd('/') + "/battery"

# Akku auslesen (bei mehreren Akkus: Durchschnitt)
$Akkus = @(Get-CimInstance -ClassName Win32_Battery -ErrorAction SilentlyContinue)
if ($Akkus.Count -eq 0) { Schreib "Kein Akku gefunden (Desktop-PC?) – nichts gesendet."; exit 0 }
$Prozent = [int][Math]::Round(($Akkus | Measure-Object -Property EstimatedChargeRemaining -Average).Average)
# BatteryStatus: 1 = entlädt, 4/5 = niedrig/kritisch (entlädt) – alles andere heißt: am Strom
$AmStrom = -not ($Akkus | Where-Object { $_.BatteryStatus -in 1, 4, 5 })

$Daten = @{
    device    = $Geraet
    battery   = $Prozent
    charging  = $AmStrom
    timestamp = (Get-Date -Format "yyyy-MM-ddTHH:mm:sszzz")
    trigger   = "pc"
} | ConvertTo-Json

# Ältere Windows-PowerShell spricht HTTPS sonst nur mit veralteter Verschlüsselung
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch {}

# Nach dem Aufwachen ist das Netz (Tailscale) oft erst nach ein paar Sekunden da -> bis zu 3 Versuche
$Versuche = if ($Test) { 1 } else { 3 }
for ($i = 1; $i -le $Versuche; $i++) {
    try {
        # Als UTF-8-Bytes senden: so kommen auch Gerätenamen mit Umlauten richtig an
        Invoke-RestMethod -Uri $Url -Method Post -Headers @{ Authorization = "Bearer $Schluessel" } `
            -Body ([Text.Encoding]::UTF8.GetBytes($Daten)) `
            -ContentType "application/json; charset=utf-8" -TimeoutSec 20 -UseBasicParsing | Out-Null
        Schreib "OK - $Geraet $Prozent %$(if ($AmStrom) { ' (am Strom)' })"
        exit 0
    } catch {
        $Meldung = $_.Exception.Message
        if ($_.Exception.Response) {
            $Code = [int]$_.Exception.Response.StatusCode
            $Meldung = switch ($Code) {
                401 { "Antwort 401 - Schlüssel falsch oder widerrufen. Im Dashboard einen neuen erzeugen." }
                404 { "Antwort 404 - Adresse stimmt nicht ganz (nur die Pi-Adresse eintragen, ohne /battery)." }
                default { "Antwort $Code - $Meldung" }
            }
        }
        Schreib "Versuch $i fehlgeschlagen: $Meldung"
        if ($i -lt $Versuche) { Start-Sleep -Seconds 20 }
    }
}
exit 1
