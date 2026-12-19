# 5. Nautilus on the iPhone

[← 4. Tailscale](4-tailscale.md) · Next: [6. Ad blocker →](6-ad-blocker.md)

## As an app on the home screen

1. Switch on the Tailscale app.
2. Open the Nautilus address in **Safari** (e.g. `http://100.x.y.z:8000/`) and sign in.
3. At the bottom tap **Share** (square with arrow) → **Add to Home Screen** → **Add**.
4. Open Nautilus via the new icon and tap **“Yes, stay signed in”** at the top –
   then the app won't ask for your password for a year.

<p align="center"><img src="bilder/dashboard.png" width="280" alt="Nautilus as an app on the iPhone"></p>

> 💡 If the address changes (e.g. after setting up HTTPS), simply delete the app from the home screen, add it again
> and tap “stay signed in” once more.

## Notifications on your phone

Warnings (battery empty, Pi too hot), reminders and the reports arrive via the free app **ntfy**:

1. Install the **ntfy** app from the App Store.
2. In ntfy tap **“+”** and enter the channel name the assistant shows you (e.g. `nautilus-…`).
   The name is random and secret – anyone who doesn't know it sees nothing.
3. In the assistant tap **“Send test notification & save”**. If the notification arrives, everything is done.

## Battery level via shortcut

So that Nautilus knows the battery of your iPhone (or iPad), a small shortcut sends the battery level.

**Create a key:** in the assistant (section *iPhone*) tap **Create key** and copy it. It is shown
only this one time and replaces your password in the shortcut. You can revoke it at any time.

**Build the shortcut** (*Shortcuts* app):

1. **“+”** → name: `Nautilus Akku`.
2. Add the action **Get Battery Level**.
3. Add the action **Get Contents of URL**:
   - URL: `http://100.x.y.z:8000/battery` (your Nautilus address + `/battery`)
   - **Show More** → Method **POST**
   - Header: `Authorization` = `Bearer YOUR-KEY`
   - Request Body **JSON** with three fields:
     - `device` – type **Text**, e.g. `iPhone`
     - `battery` – type **Number** → variable *Battery Level*
     - `trigger` – type **Text** → variable **Shortcut Input**
4. Tap it once – the answer reads “… % saved”.
5. **Automation** tab → **Time of Day** (e.g. every 2 hours) → **Run Immediately** → shortcut *Nautilus Akku*.

**What is `trigger` for?** It tells Nautilus *why* a report arrives – and makes the estimate in between much more accurate.
Each automation starts the shortcut with a short keyword as **input** (in “Run Shortcut”, expand the little arrow →
**Input**). Via the variable *Shortcut Input* it ends up in the `trigger` field:

| Input | When | Automation |
|---|---|---|
| *(empty)* | time automation, charging cable on/off | Time of Day · Charger |
| `self` | you ran the shortcut yourself | tap the shortcut (without input works too – Nautilus usually recognises it by the time) |
| `answer` | answer to the “Battery estimate” notification | comes automatically when you tap the notification |
| `open Video` / `close Video` | power-hungry app opened / closed | App → “Is Opened” / “Is Closed” |
| `threshold` | battery drops below a value | Battery Level → “Falls Below …” |
| `low power on` / `low power off` | Low Power Mode on / off | Low Power Mode → “Is Turned On” / “Is Turned Off” |

The German keywords (`selbst`, `antwort`, `auf Video`, `schwelle`, `spar an` …) work as well.
All automations step by step (German): [Battery automations](../../myweb/docs/Akku-Automationen.md).

> 🤖 **Stuck with the shortcut?** Ask [Claude](https://claude.ai) – e.g. “How do I add a JSON field with the Shortcut
> Input to ‘Get Contents of URL’ in iOS Shortcuts?” – ideally with a screenshot.

<p align="center"><img src="bilder/karte-geraete.png" width="320" alt="The devices card with battery levels"></p>

The more often reports arrive, the more accurate the battery estimate becomes.

## For advanced users: BIG GET, BIG POST, BIG COMMAND

Three shortcuts that give you access to almost everything. The special thing: **the menus come from the Pi.** New features
appear automatically without you having to rebuild the shortcut – and in the language you chose.

**BIG GET** – look things up (batteries, weather, tasks, overview …):

1. **Get Contents of URL** – `…/shortcuts/get`, method GET, header `Authorization` = `Bearer YOUR-KEY`
2. **Split Text** by *New Lines* → **Choose from List**
3. **Get Contents of URL** – `…/shortcuts/get`, method **POST**, same header, JSON: `text` = *Chosen Item*
4. **Show Result** (or **Speak Text** – then Siri reads the answer out loud)

**BIG POST** – enter things (task, note, expense, photo onto the Pi …): like BIG GET, just with `…/shortcuts/post`.
After the selection, `…/shortcuts/post/questions` (POST, JSON `text`) returns the questions needed – one per line.
Ask each line with **Ask for Input** and send them together (separated by new lines) as `answers` to
`…/shortcuts/post` (JSON: `text` and `answers`).

**BIG COMMAND** – manage the Pi (update, restart, power mode …): like BIG POST, just with `…/shortcuts/command`.

Continue with **[6. Ad blocker →](6-ad-blocker.md)**
