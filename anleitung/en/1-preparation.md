# 1. Preparation

> ⚠️ **No support** – if you get stuck anywhere, ask [Claude](https://claude.ai).

[← Contents](README.md) · Next: [2. Installation →](2-installation.md)

## Raspberry Pi OS onto the memory card

1. On your PC, download the **Raspberry Pi Imager** from [raspberrypi.com/software](https://www.raspberrypi.com/software/)
   and start it.
2. Choose:
   - **Device:** your Pi model
   - **Operating system:** *Raspberry Pi OS (other)* → **Raspberry Pi OS Lite (64-bit)**
   - **Storage:** your microSD card
3. Click **Next** → **Edit settings** and enter:
   - **Hostname:** for example `nautilus`
   - **Username and password** – remember them well, you'll need them in a moment
   - **Wi-Fi** (name and password of your home network) and the **country**
   - **Services** tab: **Enable SSH** (with password)
4. **Save** → **Yes** → let it write. Then put the card into the Pi and connect the power.
5. Give the Pi **two to three minutes** for the first start.

> 💡 A network cable instead of Wi-Fi is even more reliable – just plug in the cable; you can still enter the Wi-Fi.

## Connecting to the Pi

Open a terminal on your PC:

- **Windows:** Start → “PowerShell”
- **Mac:** Applications → Utilities → “Terminal”

Then (with your username and the hostname from above):

```bash
ssh YOUR-USERNAME@nautilus.local
```

- The first time, the terminal asks whether you trust the device: type `yes` and press Enter.
- Then enter your password. **No asterisks** appear while typing – that's normal.

When you see a line like `YOUR-USERNAME@nautilus:~ $`, you are on the Pi. 🎉

> ❓ **“Host not found”?** Wait another minute. If that doesn't help, look for the device “nautilus” in your router
> and use its address, e.g. `ssh YOUR-USERNAME@192.168.1.23`.

Continue with **[2. Installation →](2-installation.md)**
