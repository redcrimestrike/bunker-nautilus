# 4. Tailscale – secure access on the go

[← 3. Setup assistant](3-assistant.md) · Next: [5. iPhone →](5-iphone.md)

**Tailscale** connects your Pi, your iPhone and your PC into a **private network** – wherever you are.
This makes Nautilus reachable from anywhere, but **not** from the open internet. You don't have to change anything on
your router. Tailscale is free for personal use.

## On the Pi

If you said “yes” to Tailscale during the installation and opened the link, there is nothing left to do here.

Otherwise, in the terminal on the Pi:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

A link appears – open it in a browser and sign in with your account (e.g. Google or Apple).

## On iPhone and PC

1. Install the **Tailscale** app (App Store or [tailscale.com/download](https://tailscale.com/download)).
2. Sign in with **the same account** as on the Pi.
3. On the iPhone, confirm the VPN permission. “VPN” then appears at the top – that's correct.

## Nautilus only via Tailscale

Back in the setup assistant, section **Tailscale**:

1. Tap **Check** – the assistant shows your Pi's Tailscale address, e.g. `100.x.y.z`.
2. Tap **Make Nautilus reachable only via Tailscale** and confirm.
3. After finishing, you reach Nautilus at the Tailscale address, e.g. `http://100.x.y.z:8000/` –
   **only with the Tailscale app switched on**.

> 💡 **Remember the new address!** The easiest way: open it on the iPhone right away and add it to the home screen
> ([chapter 5](5-iphone.md)).

## Extras (for later, guides in German)

- **HTTPS address** with a name instead of numbers, e.g. `https://nautilus.your-net.ts.net`:
  [HTTPS guide](../../myweb/docs/HTTPS-Anleitung.md)
- **Safe browsing on foreign Wi-Fi** through your Pi (exit node): [Exit node guide](../../myweb/docs/Exit-Node.md)

Continue with **[5. iPhone →](5-iphone.md)**
