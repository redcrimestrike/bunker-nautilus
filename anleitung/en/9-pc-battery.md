# 9. Battery level from a Windows PC

[← 8. When something doesn't work](8-troubleshooting.md) · Next: [10. Removing Nautilus →](10-removal.md)

Your laptop can report its battery level just like the iPhone: a small PowerShell script reads the battery and
sends it to Nautilus. Windows **Task Scheduler** starts it automatically – every hour as well as at boot,
sign-in, unlock and wake-up. Afterwards the laptop appears in the dashboard under devices and in the battery history.

You need two ready-made building blocks (the script's messages are in German – the table in step 4 explains them):

| File | What it does |
|---|---|
| [`windows/nautilus-akku.ps1`](../windows/nautilus-akku.ps1) | the script – you only enter key, address and device name |
| [`windows/Nautilus-Akku.xml`](../windows/Nautilus-Akku.xml) | the ready-made task for Task Scheduler (task.xml) |

> 💡 Both files belong in the folder **`C:\Nautilus`** – that's exactly where the task looks for the script. If you want
> a different folder, change the path in the XML file (line with `-File "C:\Nautilus\nautilus-akku.ps1"`).

> 🤖 **Not sure how?** Ask [Claude](https://claude.ai) – simply describe what you're trying to do and where you're
> stuck (ideally with a screenshot). That's usually faster than any search.

## 1. Create a key

In the dashboard at the very bottom under **System → Shortcut keys**: enter the name `Laptop` → **Create** → **Copy**.
The key is shown only this one time. Ideally every device gets its own – then you can revoke it
individually if the laptop gets lost.

## 2. Create the folder and download the files

Open **PowerShell** (Start → type “PowerShell” → Enter) and paste these lines:

```powershell
New-Item -ItemType Directory -Force C:\Nautilus | Out-Null
$base = "https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/anleitung/windows"
Invoke-WebRequest "$base/nautilus-akku.ps1" -OutFile C:\Nautilus\nautilus-akku.ps1
Invoke-WebRequest "$base/Nautilus-Akku.xml" -OutFile C:\Nautilus\Nautilus-Akku.xml
Unblock-File C:\Nautilus\nautilus-akku.ps1
notepad C:\Nautilus\nautilus-akku.ps1
```

Alternatively: open the two files above on GitHub → **Download raw file** → move them to `C:\Nautilus`.

## 3. Fill in the placeholders

In the editor (Notepad) there are three values at the very top. Only change these:

```powershell
$Schluessel = "HIER_DEN_SCHLUESSEL_EINTRAGEN"     # ← paste your key from step 1 ("Schlüssel" = key)
$Adresse    = "http://HIER_DIE_PI_ADRESSE:8000"   # ← your Pi's address, without “/” at the end
$Geraet     = "Laptop"                            # ← name in the dashboard ("Gerät" = device)
```

Filled in it looks like this (example values):

```powershell
$Schluessel = "Bearer bn_AbC123…"                 # the whole copied line – “Bearer ” in front may stay
$Adresse    = "http://100.x.y.z:8000"              # Tailscale address: also works on the go
$Geraet     = "Laptop"
```

Which **address**? The same one you open in the browser for Nautilus:

- `http://100.x.y.z:8000` – the Tailscale address (recommended, see [chapter 4](4-tailscale.md)); then the Tailscale app
  must be running on the PC
- `http://192.168.x.y:8000` – the address in your home network; then the laptop only reports at home
- `https://….ts.net` – if you have set up HTTPS

**Save** (Ctrl + S) and close the editor. Don't save the file under a different name or in a different
encoding – Notepad keeps the right one by itself.

## 4. Test run

In PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File C:\Nautilus\nautilus-akku.ps1 -Test
```

| Output | Meaning |
|---|---|
| `OK - Laptop 87 % (am Strom)` | ✅ All correct (“am Strom” = plugged in) – the laptop now appears in the dashboard |
| `Bitte zuerst oben im Skript Schlüssel und Adresse eintragen` | placeholders still there → step 3 |
| `Antwort 401 - Schlüssel falsch oder widerrufen` | key wrong or revoked – not copied completely → create a new one (step 1) |
| `Antwort 404 - Adresse stimmt nicht ganz` | address not quite right – only enter the Pi address in `$Adresse`, **without** `/battery` |
| `Versuch 1 fehlgeschlagen: … Zeitüberschreitung / nicht erreichbar` | attempt failed, timeout / not reachable – is Tailscale running on the PC? Does the address open in the browser? |
| `Kein Akku gefunden (Desktop-PC?)` | no battery found – the PC has no battery, so there's nothing to report |

## 5. Import the task

**With the mouse:**

1. Start → open **Task Scheduler**.
2. On the right **Import Task …** → select `C:\Nautilus\Nautilus-Akku.xml`.
3. The window with all settings opens – simply **OK**.

**Or with a command** (PowerShell):

```powershell
schtasks /Create /XML "C:\Nautilus\Nautilus-Akku.xml" /TN "Nautilus Akku"
schtasks /Run /TN "Nautilus Akku"
```

The task runs with your normal user account (without administrator rights) and only while you are signed in.

**What's in the task?** The most important parts of the XML file:

```xml
<Triggers>
  <CalendarTrigger> … <Interval>PT1H</Interval> …      <!-- every hour -->
  <BootTrigger>  <Delay>PT2M</Delay>                   <!-- 2 minutes after boot -->
  <LogonTrigger> <Delay>PT1M</Delay>                   <!-- 1 minute after sign-in -->
  <SessionStateChangeTrigger> … SessionUnlock          <!-- after unlocking -->
  <EventTrigger> … Power-Troubleshooter, EventID=1     <!-- after waking from standby -->
</Triggers>
<Settings>
  <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>   <!-- also on battery -->
  <StartWhenAvailable>true</StartWhenAvailable>                   <!-- catch up on missed runs -->
  <ExecutionTimeLimit>PT5M</ExecutionTimeLimit>                   <!-- stop after 5 minutes -->
</Settings>
<Exec>
  <Command>powershell.exe</Command>
  <Arguments>-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "C:\Nautilus\nautilus-akku.ps1"</Arguments>
</Exec>
```

## 6. Check

- In the dashboard the laptop is listed under **Devices** with “x minutes ago”.
- The log shows the latest runs: `notepad C:\Nautilus\nautilus-akku.log`
- In Task Scheduler under **Task Scheduler Library → Nautilus Akku**, “Last Run Result” shows `0x0`
  (successful). `0x1` means: not reached (see log), `0x2`: placeholders not filled in.

> 💡 Right after waking up the network is often not there yet. That's why the script tries up to three times, 20 seconds
> apart – a single “Versuch 1 fehlgeschlagen” (attempt 1 failed) in the log is normal.

## Change or remove

- **Change key or address:** `notepad C:\Nautilus\nautilus-akku.ps1` – the task stays as it is.
- **Remove:**

  ```powershell
  schtasks /Delete /TN "Nautilus Akku" /F
  Remove-Item -Recurse C:\Nautilus
  ```

  Then revoke the key in the dashboard under **Shortcut keys**.

Continue with **[10. Removing Nautilus →](10-removal.md)**
