# 3. The setup assistant

[← 2. Installation](2-installation.md) · Next: [4. Tailscale →](4-tailscale.md)

Open the address from the end of the installation (e.g. `http://nautilus.local:8000/`) on your phone or PC – in the
**same Wi-Fi** as the Pi. Sign in with the Nautilus username and password. The assistant starts by itself.

<table><tr>
<td width="25%"><img src="bilder/assistent-1-willkommen.png" alt="Welcome"></td>
<td width="25%"><img src="bilder/assistent-2-rundgang.png" alt="Tour"></td>
<td width="25%"><img src="bilder/assistent-3-auswahl.png" alt="Selection"></td>
<td width="25%"><img src="bilder/assistent-4-einrichtung.png" alt="Setup"></td>
</tr><tr>
<td align="center">① Welcome</td><td align="center">② Tour</td><td align="center">③ Selection</td><td align="center">④ Setup</td>
</tr></table>

## ① Welcome

First choose the **language**: *Sprache · Language* → **English**. The page reloads in English. The language applies to
all devices and also to reports, notifications and shortcut answers. You can change it later at any time under
**Display** (palette icon in the dashboard).

How should Nautilus call you? The name only appears in greetings (“Good afternoon, Alex”) and may also stay empty.
Below that you choose your time zone – important for reminders and reports.

## ② Tour

An overview of everything Nautilus can do – from batteries and habits to the ad blocker. Just scroll through.

## ③ Your selection

Switch on what you need. **Anything switched off disappears completely** – from the dashboard, the menu, the shortcuts
and the reports, and nothing runs in the background either. None of this is final: under **Menu → Modules**
you can change it at any time (see [chapter 7](7-everyday.md#modules)).

> 💡 The **terminal in the browser** is off at first. It's handy but powerful: anyone with your password can do
> anything on the Pi with it. Only switch it on if you really need it.

## ④ Setup

Only what fits your selection appears here. Every section can be skipped and done later.

| Section | What you do | In detail |
|---|---|---|
| 🔐 **Tailscale** | check that the Pi is connected; then make Nautilus reachable “only via Tailscale” | [Chapter 4](4-tailscale.md) |
| 🔔 **Notifications** | install the *ntfy* app, subscribe to the channel shown, send a test notification | [Chapter 5](5-iphone.md#notifications-on-your-phone) |
| 🌤️ **Weather locations** | search and save up to four places | – |
| 📬 **Email** | choose provider, enter address and **app password** – tested right away | [below](#mailbox) |
| 🛡️ **Ad blocker** | enter the app password from Pi-hole – tested right away | [Chapter 6](6-ad-blocker.md) |
| 📱 **iPhone** | create a key, build the “Nautilus Akku” shortcut | [Chapter 5](5-iphone.md#battery-level-via-shortcut) |

With **Finish**, Nautilus restarts once (about 15 seconds) so everything takes effect. You can reach the assistant again
later at any time at `/einrichtung`.

### Mailbox

Nautilus **only reads** – it cannot delete or send mail (except your own reports to yourself). Instead of your
normal password you need an **app password**:

- **Gmail:** [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) (2-step verification must be on)
- **iCloud:** [account.apple.com](https://account.apple.com) → Sign-In and Security → App-Specific Passwords
- **Outlook:** Microsoft account → Security → create an app password (if 2-step verification is on)
- **GMX / Web.de:** enable POP3/IMAP in the settings, then create an app password

Continue with **[4. Tailscale →](4-tailscale.md)**
