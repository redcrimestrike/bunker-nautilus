# 7. Everyday use

[← 6. Ad blocker](6-ad-blocker.md) · Next: [8. When something doesn't work →](8-troubleshooting.md)

## The dashboard

At the very top you see at a glance what matters: devices, open tasks, the depth of your Nautilus, weather and
new mails. Below follow the cards – each can be collapsed with the arrow at the top right. On the iPhone you jump
between the sections via the bar at the bottom. The menus arrange themselves by what you use most.

<table><tr>
<td width="33%"><img src="bilder/dashboard.png" alt="Dashboard light"></td>
<td width="33%"><img src="bilder/dashboard-dunkel.png" alt="Dashboard dark"></td>
<td width="33%"><img src="bilder/karte-gewohnheiten.png" alt="Habits"></td>
</tr><tr><td align="center">Light …</td><td align="center">… and dark (follows the iPhone)</td><td align="center">Habits with a diving world</td></tr></table>

| Card | What it does |
|---|---|
| 🔋 **Devices** | battery level of all devices, history, health and an estimate of when the battery will be empty |
| ✅ **Tasks** | tasks with a reminder via notification (“tomorrow 9”, “in 30 min”, “friday 6 pm”, “14.10. 18:00”) |
| 🎯 **Habits** | tick off, streaks, milestones – the more consistently you stick with it, the deeper the Nautilus dives |
| 📝 **Notes** | jot something down quickly, also via shortcut |
| 🌤️ **Weather** | your places with warnings and rain radar |
| 🖥️ **Pi status** | temperature, storage, uptime – and warnings when something is wrong |

<table><tr>
<td width="33%"><img src="bilder/karte-aufgaben.png" alt="Tasks"></td>
<td width="33%"><img src="bilder/karte-notizen.png" alt="Notes"></td>
<td width="33%"><img src="bilder/karte-pi.png" alt="Pi status"></td>
</tr></table>

On top of that there are **reports**: an overview of the day in the morning, a summary in the evening and a weekly review
on Sundays – via notification and, if set up, by mail.

**Household budget:** type e.g. `12.50 lunch`, `+2000 salary` or `9.90 cinema yesterday` – Nautilus detects the
category itself (`#leisure` sets it explicitly).

**Language:** palette icon (top right) → **Display** → *Sprache · Language*. It applies to all devices.

### Renaming devices

Next to every device on the “Devices” card there is a small **pencil**. It opens a window with two things:

- **Name in the Bunker:** this is what the device is called everywhere – on the dashboard, in the battery history, in reports,
  notifications and shortcuts. You don't change anything in the shortcut, and the battery history is kept. Leave the field empty to go
  back to the old name.
- **Sort out battery reports:** if a report ended up with the wrong device, move it to the right one or delete it.

> **Two iPhones with the same Apple ID?** iCloud syncs shortcuts. If you change the name under `device` on one phone, it also changes
> on the other, and both end up in one history. Turn syncing off on one of them (Settings → Apps → Shortcuts → iCloud Sync),
> then enter a separate name on each phone.

### Budget analysis

At the bottom of the **Budget** card, **“📊 Analysis, fixed costs & all entries”** opens a page of its own:
forecast for month end, budget pace, categories compared with your average, 12-month history, spending by weekday,
automatically detected **fixed costs & subscriptions**, unusually high expenses and short hints.
There you can also **search and edit** entries and download them as **CSV** (for Excel/Numbers).
If you change the category of an entry, Nautilus remembers it for similar entries.

### High scores

On the **High scores** card you keep your own records, whether it's chess, darts or a 5 km run:

- **Create a game:** “View all” → **New game**. You count a number (with a unit if you like) or a time, and you decide whether higher or
  lower is better.
- **Subtypes:** every game can have its own variants, for example “Chess › Blindfold”. Each one has its own record.
- **Tracker:** record, latest result, average of the last 5, trend and a small chart (golden dots = records).
- **Shortcuts:** BIG GET “🏆 High scores”, BIG POST “🏆 Add high score” and “🏆 New high score game”.

New records also appear in the evening and weekly report.

## Story mode

Under **On board** a game of its own is waiting: **“Nautilus – Deeper than ever”**. Tap **▶ Play** – you are the
captain of the Nautilus and experience a story in five acts with puzzles, a sea chart, a workshop for
parts, an on-board computer and several endings (some are well hidden).

> 🌐 The story follows the language of the interface (**Display → Language**). You can switch at any time – your save game
> stays; only the history of past dialogue starts afresh.

- **Your name:** the story addresses you with the name from the setup. In the game menu (☰) you can change it
  under **“Name of the captain”** at any time.
- **Save game:** stored on your Pi – you can start on the iPhone and continue on the PC.
- **Reward:** whoever finds all endings gets a hidden badge and an **epic treasure chest** in the habits.
- **Sound:** music and sounds can be switched off in the game menu; as soon as you leave the app, everything goes quiet.
- **Secrets:** not everything in the story reveals itself. And in the game menu there is a **sealed logbook** –
  only a radio message can open it. When will it come? Who knows.
- **Part 2 – “A story 2”:** the sequel, again in five acts. You find it under **On board** or on the title screen under
  **Part 2**. It opens as soon as you have found **at least one ending** in part 1. It has its own save game; part 1
  stays as it is – part 2 only remembers which endings you have found.
- **Progress on the iPhone:** BIG GET → **📖 Story progress** shows chapter, endings, badges and codex.
- **Suspense events (part 2):** short playable scenes such as dodging, sneaking or sealing leaks. Too hard or too hectic?
  The game menu (☰) offers **“Ruhiger”** (calmer) and **“Überspringen”** (skip). **“Grafik: Sparsam”** (economical
  graphics) is there too – it saves battery.
- Not your thing? Simply switch off the story mode under **Modules**.

## Modules

**Menu → Modules** shows everything Nautilus can do – with one switch per module.

<p align="center"><img src="bilder/module.png" width="280" alt="The modules page"></p>

- **Switch off:** the module disappears from dashboard, menu, shortcuts and reports and no longer runs in the
  background. **Your data is kept** – if you switch it back on, everything is still there.
- **Remove and delete data:** additionally deletes all data of this module. To be safe you have to type the word
  `REMOVE`. This cannot be undone.

## My Own Way – your own settings

The **My Own Way** module is off at first. Switch it on under **Modules**, then you'll find **“My Way”** in the menu:

- **Reports:** time for the morning and evening report, day and time for the weekly review – or “off”.
- **Quiet hours:** night-time quiet hours, the reminder about open habits, the time window for the rain radar.
- **Battery:** from which percentage you're warned, charging reminder, notification at 100 %, when a silent device is reported.
- **How loud notifications come:** per kind (batteries, reminders, weather, mail, security, Pi …) as intended,
  one level louder or quieter, silent or not at all.
- **Start animation:** switch it off for all devices. The logo, the name and the animation itself stay as they are.

You can also view everything via shortcut (BIG GET → “⚙️ My Own Way”). If you switch the module off again, everything
is as intended – your settings stay saved.

## Switching off the Pi

Unplugging the Pi or taking it with you? Tell it first: on the card **System → Pi will be switched off** or via BIG COMMAND
“🔌 Pi will be switched off”. Then there is no restart notice after switching it back on. The announcement is valid for 12 hours and does
not switch off the Pi itself. The gentlest way is to shut it down first with `sudo shutdown -h now`. Nautilus detects that even
without an announcement.

## Updates

New versions appear as a **release** with a version number (e.g. V1.1.1) – half-finished intermediate states never
reach you. When a new version is available, you get a notification.

**Install:** Dashboard → **System** section → *Update Nautilus* → **Update now**.
You see what's new; afterwards Nautilus is unreachable for about 15 seconds. Your data, settings and
passwords stay untouched.

If you don't want to tap yourself, tick **Update automatically** there – then Nautilus installs new
versions by itself and lets you know afterwards.

> ℹ️ The version history (“What's new”) is written in German.

Continue with **[8. When something doesn't work →](8-troubleshooting.md)**
