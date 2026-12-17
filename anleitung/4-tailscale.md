# 4. Tailscale – sicher von unterwegs

[← 3. Einrichtungs-Assistent](3-assistent.md) · Weiter: [5. iPhone →](5-iphone.md)

**Tailscale** verbindet Deinen Pi, Dein iPhone und Deinen PC zu einem **privaten Netz** – egal, wo Du gerade bist.
Nautilus ist dadurch von überall erreichbar, aber **nicht** aus dem offenen Internet. Du musst nichts am Router
einstellen. Für private Nutzung ist Tailscale kostenlos.

## Am Pi

Wenn Du bei der Installation „Ja“ zu Tailscale gesagt und den Link geöffnet hast, ist hier nichts mehr zu tun.

Sonst im Terminal am Pi:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

Es erscheint ein Link – im Browser öffnen und mit Deinem Konto anmelden (z. B. Google oder Apple).

## Auf iPhone und PC

1. Die App **Tailscale** installieren (App Store bzw. [tailscale.com/download](https://tailscale.com/download)).
2. Mit **demselben Konto** anmelden wie am Pi.
3. Am iPhone die VPN-Erlaubnis bestätigen. Oben erscheint dann „VPN“ – das ist richtig so.

## Nautilus nur noch über Tailscale

Zurück im Einrichtungs-Assistenten, Abschnitt **Tailscale**:

1. **Prüfen** antippen – der Assistent zeigt die Tailscale-Adresse Deines Pi, z. B. `100.x.y.z`.
2. **Nautilus nur noch über Tailscale erreichbar machen** antippen und bestätigen.
3. Nach dem Abschließen erreichst Du Nautilus unter der Tailscale-Adresse, z. B. `http://100.x.y.z:8000/` –
   **nur noch mit eingeschalteter Tailscale-App**.

> 💡 **Merk Dir die neue Adresse!** Am einfachsten: gleich auf dem iPhone öffnen und zum Home-Bildschirm hinzufügen
> ([Kapitel 5](5-iphone.md)).

## Extras (für später)

- **HTTPS-Adresse** mit Namen statt Zahlen, z. B. `https://nautilus.dein-netz.ts.net`:
  [HTTPS-Anleitung](../myweb/docs/HTTPS-Anleitung.md)
- **Sicher surfen in fremden WLANs** über Deinen Pi (Exit-Node): [Exit-Node-Anleitung](../myweb/docs/Exit-Node.md)

Weiter mit **[5. iPhone →](5-iphone.md)**
