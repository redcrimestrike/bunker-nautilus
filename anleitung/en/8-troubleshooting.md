# 8. When something doesn't work

[← 7. Everyday use](7-everyday.md) · Next: [9. Battery level from a Windows PC →](9-pc-battery.md)

## The page doesn't load

- **Is the Pi on?** The green light on the Pi should flicker now and then.
- **Did you switch on “only via Tailscale”?** Then you need the **Tailscale app** on your phone or PC,
  signed in with the same account – and the Tailscale address (`http://100.x.y.z:8000/`), no longer `nautilus.local`.
- **Just did an update?** Nautilus restarts during it – wait 15 seconds and reload.

## The app keeps asking for the password

At the top of the dashboard (or in the system card) tap **“Stay signed in on this device”** once. This applies per
address: after an address change, simply do it again.

## No notifications

- In the **ntfy** app check that the right channel is subscribed (exactly the name from the assistant).
- **New phone?** The app alone is not enough, the channel has to be subscribed again: the card **System → Push notifications →
  Connect a new phone** shows it.
- iPhone: Settings → Notifications → ntfy → **Allow Notifications**.
- In the assistant (`/einrichtung`) **send a test notification** again.

## The battery level doesn't arrive

- Tap the *Nautilus Akku* shortcut once by hand and read the answer:
  - “… % saved” → all good, then it's the automation (check the *Automation* tab, “Run Immediately” on).
  - “Not signed in” / 401 → the key in the header is wrong. Create a new one in the assistant.
  - “Could not connect to the server” → check the address and whether Tailscale is on on the iPhone.

## Looking on the Pi

Connect to the Pi (`ssh YOUR-USERNAME@nautilus.local` or the Tailscale address) and then:

| What | Command |
|---|---|
| Is Nautilus running? | `systemctl status myweb` |
| The latest messages | `journalctl -u myweb -n 50` |
| Restart Nautilus | `sudo systemctl restart myweb` |
| Restart the Pi | `sudo reboot` |

> ⚠️ Do **not** run `cat .env` while someone is watching or if you paste the output anywhere – this file
> contains your passwords.

## Changing settings by hand

All settings are in the file `~/bunker-nautilus/myweb/.env` on the Pi. A template with all options
and explanations (German) is next to it: `.env.example`. The language is set with `MYWEB_LANG=en` (or in the dashboard).
After a change, restart Nautilus (`sudo systemctl restart myweb`).

## Starting all over again

You can reach the setup assistant at any time at `/einrichtung`. And you can safely run the installation
again – your data and settings are kept.

---

Bunker: Nautilus is released **without support**. If you get stuck, ask [Claude](https://claude.ai) –
describe your problem and feel free to include the error message or a screenshot. A restart of the Pi often helps too –
and a look at the messages from `journalctl`. Enjoy your control center! 🌊

Continue with **[9. Battery level from a Windows PC →](9-pc-battery.md)**
