# 10. Removing Nautilus

[← 9. Battery level from a Windows PC](9-pc-battery.md) · Back to the [contents](README.md)

You no longer want Nautilus, are moving to a new Pi or want to start completely fresh? A single command
removes everything the installation created. Removal is **deliberately only possible on the Pi itself**: there is no
delete button in the dashboard, so nobody can delete everything over the network, even if they know your password.

## 1. Download a backup (recommended)

In the dashboard at the very bottom under **System → Remove Nautilus** tap **Download backup**. You get a
ZIP file with all data (tasks, habits, battery history, household budget, notes, save game …) and your
file storage. Passwords are **not** included; how to restore the backup is described in the enclosed `LIESMICH.txt` (German).

> 🔒 The backup is only available with your password, not with a shortcut key.

## 2. Look first, then remove

Sign in to the Pi via SSH (as in [chapter 1](1-preparation.md)). Do **not** use the Bunker terminal for this: during
removal Nautilus stops, and the terminal with it. The script notices that and aborts.

First a **dry run**. It lists what would be removed and deletes nothing:

```bash
bash ~/bunker-nautilus/myweb/tools/uninstall.sh --probe
```

All fine? Then really remove it:

```bash
bash ~/bunker-nautilus/myweb/tools/uninstall.sh
```

The script speaks German. To be safe you have to type `ENTFERNEN` (“remove”). Then the script asks:

- **Sicherung?** (backup?) Suggestion: yes. Then database, file storage **and** the settings with passwords (`.env`) end up as
  `nautilus-sicherung-….tar.gz` in your home folder. Only you can read the file; keep it safe or
  delete it when you no longer need it.
- **Tailscale auch entfernen?** (remove Tailscale too?) Suggestion: no. Only say yes if you don't need Tailscale on the Pi otherwise.
- **Pi-hole auch entfernen?** (remove Pi-hole too?) Suggestion: no. If yes, the Pi-hole uninstaller starts and asks its own questions.

> 💡 If the dashboard shows a folder other than `~/bunker-nautilus/myweb`, use the command shown on the
> **Remove Nautilus** card (with **Copy**).

## What is removed

| | |
|---|---|
| Service `myweb` | Nautilus no longer starts with the Pi |
| Folder `~/bunker-nautilus` | program, database, file storage, settings (`.env`), logs |
| Temperature control | helper `/usr/local/sbin/myweb-power` and its sudo rule; paused services and cores are switched back on first |
| HTTPS | the forwarding via Tailscale Serve, if set up |
| Data elsewhere | if you stored the database or file storage elsewhere via `.env` |

**Stays:** Tailscale and Pi-hole (unless you say yes), plus the general packages `git`, `python3-venv` and `curl`,
which other programs use as well.

## What else you can clean up

These things are not on the Pi, so the script cannot remove them:

- **iPhone:** the Nautilus icon on the home screen, the shortcuts (BIG GET/POST/COMMAND, battery) and automations,
  the channel in the ntfy app.
- **Windows PC:** the task and the folder (see [chapter 9](9-pc-battery.md#change-or-remove)):
  `schtasks /Delete /TN "Nautilus Akku" /F` and `Remove-Item -Recurse C:\Nautilus`.
- **Pi-hole** (if it stays): under *Settings → Local DNS* delete the entry for the Nautilus name.
- **Tailscale admin console** (login.tailscale.com): remove the Pi if you no longer need it there.

## Reinstalling

Simply use the command from [chapter 2](2-installation.md) again. Your data comes back like this:

```bash
sudo systemctl stop myweb
cd ~/bunker-nautilus/myweb
unzip ~/nautilus-sicherung-YYYY-MM-DD.zip -d ~/sicherung       # backup from the dashboard
rm -f myweb.db-wal myweb.db-shm
cp ~/sicherung/nautilus.db myweb.db
cp -r ~/sicherung/ablage/. ablage/
sudo systemctl start myweb
```

`unzip` missing? Then first `sudo apt-get install -y unzip`. If you used the script's backup (`.tar.gz`),
`tar -xzf ~/nautilus-sicherung-….tar.gz -C /` puts everything back in its old place, settings included.
This only works after a reinstallation into the same folder and with the same username.
