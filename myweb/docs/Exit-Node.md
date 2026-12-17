# Pi als Exit-Node (sicher surfen in fremden WLANs)

Ist der Pi ein **Exit-Node**, kann Dein iPhone auf Knopfdruck seinen **ganzen Internetverkehr** verschlüsselt
über den Pi zu Hause schicken – praktisch im Café, Hotel, Zug oder an jedem fremden WLAN.

**Was es bringt**
- Das fremde WLAN sieht nur noch verschlüsselten Verkehr zu Deinem Pi – nicht, welche Seiten Du besuchst.
- Pi-hole filtert Werbung und Tracker auch unterwegs, für alle Apps.
- Du bist im Internet mit Deiner Heim-Adresse unterwegs (z. B. für Seiten, die nur aus Österreich gehen).

**Was es nicht bringt**
- Anonym bist Du damit **nicht**: Webseiten sehen Deine Heim-IP. Für anonymes Surfen: Onion Browser (Tor).
- Ein Pi 3 schafft etwa **20–40 Mbit/s**, und Dein Upload zu Hause begrenzt zusätzlich. Zum Surfen,
  Mailen und Musik reicht das gut; Videos in hoher Qualität können ruckeln.

---

## 1. Am Pi einrichten (einmalig, etwa 2 Minuten)

Am einfachsten im **Nautilus-Terminal** (Dashboard → Terminal). Jeden Befehl einzeln einfügen
(„Einfügen“-Taste) und mit ⏎ ausführen. Fragt `sudo` nach dem Passwort, das Pi-Passwort eintippen.

**a) Weiterleitung erlauben** – damit der Pi Verkehr anderer Geräte ins Internet weiterreichen darf:

```bash
echo 'net.ipv4.ip_forward = 1' | sudo tee /etc/sysctl.d/99-tailscale.conf
echo 'net.ipv6.conf.all.forwarding = 1' | sudo tee -a /etc/sysctl.d/99-tailscale.conf
sudo sysctl -p /etc/sysctl.d/99-tailscale.conf
```

Als Antwort sollten die beiden Zeilen mit `= 1` erscheinen.

**b) Als Exit-Node anbieten:**

```bash
sudo tailscale set --advertise-exit-node
```

Keine Ausgabe heißt: hat geklappt.

## 2. In Tailscale freigeben (einmalig)

Aus Sicherheitsgründen muss das noch einmal bestätigt werden:

1. Am iPhone oder PC **login.tailscale.com** öffnen und anmelden → **Machines**.
2. Bei **Deinem Pi** auf **⋯** tippen → **Edit route settings…**
3. **Use as exit node** anhaken → **Save**.

## 3. Am iPhone benutzen

1. **Tailscale-App** öffnen → **Exit Node** → **Deinem Pi** wählen.
2. Den Schalter **Allow local network access** (Zugriff aufs lokale Netz) einschalten – sonst gehen im
   fremden WLAN z. B. Drucker oder AirPlay nicht.
3. Fertig: Solange das gewählt ist, läuft alles über den Pi. Zum Ausschalten in der App **None** wählen.

**Prüfen:** In Safari „wie ist meine ip“ suchen – es sollte Deine Heim-Adresse erscheinen (dieselbe wie im
WLAN zu Hause).

## 4. Kontrolle in Bunker Nautilus

Im **Fehlerbericht** (BIG GET → 🩺 Fehlerbericht oder `/diagnose` im Diagnose-Issue) steht unter
„Dienste“ die Zeile **Exit-Node**:

| Anzeige | Bedeutung |
|---|---|
| freigegeben ✓ | alles bereit – in der Tailscale-App auswählbar |
| freigegeben ✓ – aber IP-Weiterleitung ist aus | Schritt 1a fehlt (oder wurde nach einem Neustart nicht geladen) |
| angeboten – Freigabe … fehlt noch | Schritt 2 fehlt |
| aus | Schritt 1b fehlt |

## Wieder abschalten

```bash
sudo tailscale set --advertise-exit-node=false
```

## Wenn etwas nicht geht

- **Mit Exit-Node gar kein Internet:** Schritt 1a prüfen (`sysctl net.ipv4.ip_forward` muss `= 1` zeigen).
- **Sehr langsam:** normal beim Pi 3 bei großen Downloads oder Videos – für diese Zeit Exit-Node auf **None**.
- **Werbung kommt trotzdem:** In der Tailscale-Admin-Konsole unter **DNS** muss weiterhin der Pi als
  Nameserver eingetragen und „Override local DNS“ an sein (so wie bisher).
