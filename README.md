<p align="center"><img src="design/banner.en.svg" alt="Bunker: Nautilus – your control center on the Raspberry Pi" width="100%"></p>

<p align="center"><a href="README.de.md"><img src="https://img.shields.io/badge/Auf%20Deutsch%20lesen-%F0%9F%87%A9%F0%9F%87%AA%20Deutsch-1f6feb?style=for-the-badge" alt="Deutsch"></a> <a href="https://www.youtube.com/@bunkernautilus"><img src="https://img.shields.io/badge/YouTube-Bunker%3A%20Nautilus-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="YouTube: Bunker: Nautilus"></a></p>

# 🌊 Bunker: Nautilus

**Your own control center for the Raspberry Pi** – styled like an old research submarine.
Bunker: Nautilus runs on your Pi at home, is only reachable via [Tailscale](https://tailscale.com)
and brings together in one place what is otherwise scattered across dozens of apps.

> 🌐 **Language:** Everything is available in **English and German** – the interface, reports, notifications, shortcut answers
> and the complete **story mode** “Nautilus – Deeper than ever” (both parts). Choose in the setup assistant or later under
> *Display* (applies to all devices).

> ⚠️ **No support:** Bunker: Nautilus is released **without support** – no help by mail or issue, no warranty.
> The guide is written so you can do everything on your own. If you get stuck, ask [Claude](https://claude.ai):
> describe what you're trying to do and where you're stuck – that usually works quickly.

<p align="center"><img src="anleitung/bilder/intro.gif" alt="Start animation: the Nautilus leaves the bunker and dives" width="100%"><br><sub>The start animation when opening: the Nautilus leaves the bunker and dives</sub></p>

<table><tr>
<td width="33%"><img src="anleitung/en/bilder/dashboard-dunkel.png" alt="Dashboard on the iPhone"></td>
<td width="33%"><img src="anleitung/en/bilder/dashboard.png" alt="Dashboard in light mode"></td>
<td width="33%"><img src="anleitung/en/bilder/assistent-1-willkommen.png" alt="Setup assistant"></td>
</tr><tr><td align="center">Dashboard on the iPhone</td><td align="center">Light mode</td><td align="center">Setup assistant</td></tr></table>

<p align="center"><img src="anleitung/en/bilder/laptop.png" alt="Dashboard on a laptop in dark mode" width="100%"><br><sub>On a laptop – here in dark mode</sub></p>

> 📖 **New here?** The **[illustrated guide](anleitung/en/README.md)** takes you from a blank Raspberry Pi to a finished
> control center – step by step, no prior knowledge needed.

> 🎬 **Watch it in action:** short videos on the YouTube channel **[Bunker: Nautilus](https://www.youtube.com/@bunkernautilus)**.

## What it can do (a selection)

- 🔋 **Batteries of all devices** – reports via iPhone shortcut or script, history, health,
  a battery estimate that learns from your charging habits, and warnings when the level is low.
- 🎯 **Habits with a diving world** – the more consistently you stick with them, the deeper the Nautilus dives:
  ranks, daily missions, treasure chests, expeditions.
- 📖 **Story mode “Nautilus – Deeper than ever”** – an adventure in five acts with puzzles, a sea chart, a workshop,
  an on-board computer and several (also hidden) endings. Whoever finds them all gets a real treasure chest.
  **New: “A story 2”** – the sequel with living water, animated characters and playable suspense events.
- ✅ **Tasks, notes, clipboard, file storage, household budget.**
- 🏆 **High scores** – your own records for any game with subtypes, number or time, plus a small tracker.
- 🌤️ **Weather, weather warnings and rain radar** for your places.
- 📬 **Mailboxes** (read-only) with a notification for new mail.
- 📰 **Morning, evening and weekly report** via push and mail.
- 🌍 **Footprints** – your places on a 3D globe (location via shortcut, stays on your Pi).
- 🛡️ **Ad blocker** (Pi-hole) right in the dashboard, **watchers** for network, SD card and logins.
- ⚡ **“BIG GET” and “BIG POST”** – two iPhone shortcuts that give you access to almost everything.
- 🖥️ Pi status, temperature, power-saving mode and a terminal in the browser (can be switched off).

## Requirements

- Raspberry Pi (tested with the Pi 3B) with **Raspberry Pi OS** (64-bit)
- a free **Tailscale** account (access on the go without opening ports)
- optional: iPhone with the Shortcuts app, push notifications via [ntfy](https://ntfy.sh)

## Installation

On a fresh Raspberry Pi (Raspberry Pi OS, connected via SSH) **one command** is enough:

```bash
curl -fsSL https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/install.sh | bash
```

> 🔍 **Want to look first?** The command downloads the install script and runs it right away. To read it beforehand:
> `curl -fsSL https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/install.sh -o install.sh`,
> then `less install.sh` (or open it in an editor) and finally `bash install.sh`.

Then open the address shown in your browser (e.g. `http://nautilus.local:8000/`) – the **setup assistant**
guides you through the tour, the module selection and the setup (Tailscale, notifications, weather, email, ad blocker, iPhone).
In the first step you can switch the language to **English**.

In detail and illustrated: **[Guide](anleitung/en/README.md)** – preparation, installation, assistant, Tailscale,
iPhone, ad blocker, everyday use, troubleshooting, battery level from a Windows PC (ready-made script + task) and removal.

## Removal

One command on the Pi removes everything again – it offers a backup first, and `--probe` only shows what would happen:

```bash
bash ~/bunker-nautilus/myweb/tools/uninstall.sh
```

Details: **[Removing Nautilus](anleitung/en/10-removal.md)**.

## Updates

New versions appear as a [release](../../releases). Nautilus lets you know when one is available – it is installed
with a button in the dashboard (or automatically, if you switch that on). Your data stays untouched.

## Security

- After setup, Bunker: Nautilus only listens on your Pi's Tailscale address – it is not reachable from the open internet.
  Until then (during the assistant) it is only reachable in your home network and password-protected.
- Credentials are only stored in the `.env` file on your Pi and are never uploaded.
- The **terminal in the browser** is powerful: anyone with your dashboard password can do anything on the Pi with it.
  That's why it is **off** at first – only switch it on if you really need it (Menu → Modules).

## Support

This project is released **without support**: there is no support, no warranty and no handling of bug reports.
Take it as it is, change it as you like. 🙂
If you get stuck: ask [Claude](https://claude.ai) – with a description of your problem (and ideally a screenshot)
there's almost always a solution.

## License

Copyright © 2026 redcrimestrike

- **Code:** [GNU GPL v3](LICENSE) – using, changing and sharing is allowed. Anyone who passes on a modified version
  must also publish its code, again under the GPL v3.
- **Story** “Nautilus – Deeper than ever” (texts, characters, world and puzzles of the story mode):
  [CC BY-NC-SA 4.0](LICENSE-STORY.md) – sharing, quoting and fan material are explicitly welcome, with attribution;
  selling is not.
- Bundled third-party parts keep their own licenses (`myweb/static/vendor/LIZENZEN.txt`,
  `myweb/static/xterm/LICENSE`).
