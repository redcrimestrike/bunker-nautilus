# 2. Installation – a single command

[← 1. Preparation](1-preparation.md) · Next: [3. Setup assistant →](3-assistant.md)

Copy this command into the terminal where you are connected to the Pi and press Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/install.sh | bash
```

> 🔍 **Want to look first?** The command downloads the install script and runs it right away. To read it beforehand:
> `curl -fsSL https://raw.githubusercontent.com/redcrimestrike/bunker-nautilus/main/install.sh -o install.sh`,
> then `less install.sh` (or open it in an editor) and finally `bash install.sh`.

## What happens now

The installer explains every step itself – **in German** for now; here is what each step means. In order:

1. **Basic packages** are installed (this can take a few minutes).
2. **Bunker: Nautilus** is downloaded – always the latest release – to `~/bunker-nautilus`.
3. **Tailscale** is offered. Recommendation: **Yes** (Enter). A link appears afterwards:
   open it in a browser on your PC or phone and sign in to Tailscale (e.g. with Google or Apple).
   More in [chapter 4](4-tailscale.md).
4. **Pi-hole** (ad blocker) is offered – optional. If you say “yes”, the Pi-hole installer asks
   a few questions; the suggestions are fine. More in [chapter 6](6-ad-blocker.md).
5. You choose a **username and password for Nautilus** – you'll use them later to sign in in the browser.
   (This is independent of the Pi password.)
6. Nautilus is set up as a service and started. From now on it starts by itself every time the Pi boots.

At the end the installer shows you the address, for example:

```
http://nautilus.local:8000/
```

> 🔒 **Secure from the start:** Until you have finished the setup, Nautilus is only reachable in your home network
> and protected with your password. After that only via Tailscale.

Continue with **[3. Setup assistant →](3-assistant.md)**
