# 6. Ad blocker (Pi-hole) – optional

[← 5. iPhone](5-iphone.md) · Next: [7. Everyday use →](7-everyday.md)

**Pi-hole** blocks ads and trackers for all your devices – on the iPhone even on the go, when it runs via
Tailscale. Nautilus shows in the dashboard how much was blocked, and you can briefly pause the blocker there.

## In three steps

1. **Install** – if you didn't already do it during the installation, on the Pi:
   ```bash
   curl -sSL https://install.pi-hole.net | bash
   ```
   The installer's suggestions are fine. At the end a password for the Pi-hole interface is shown.
2. **Connect to Nautilus** – in the Pi-hole interface (`http://nautilus.local/admin`) under
   **Settings → Web interface / API** create an **app password** and enter it in the setup assistant (section
   *Ad blocker*). It is tested right away.
3. **Route your devices through it** – easiest via Tailscale: in the Tailscale admin console under **DNS**, enter your Pi's
   Tailscale address as a nameserver and switch on “Override local DNS”. Then iPhone and PC automatically use the
   ad blocker whenever Tailscale is on.

Everything in full detail – including Windows PC, home network without Tailscale and troubleshooting (German):
**[Ad blocker guide](../../myweb/docs/Werbeblocker-Anleitung.md)**.

> ⚠️ If a website or app stops working properly after switching it on, pause the ad blocker in the dashboard for
> a few minutes. If that helps, Pi-hole is blocking something the site needs – you can allow it in the Pi-hole interface.

Continue with **[7. Everyday use →](7-everyday.md)**
