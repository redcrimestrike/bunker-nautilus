// Bunker Nautilus – Startanimation als kleine Physik-Simulation (Canvas).
//
// Ablauf: Nachts im Hafen. Die Nautilus liegt unsichtbar in ihrem U-Boot-Bunker (dicke Betondecke, Hubtor an der
// Stirnseite). Das Warnlicht kreist, das Tor fährt hoch, drinnen gehen die Lampen an, der Scheinwerfer der Nautilus
// leuchtet aus dem Tor – dann gleitet sie in rund 6 Sekunden heraus, flutet die Tauchtanks und taucht schräg ab:
// den Hang hinunter, an Gräben vorbei, bis sie auf 300 m über der Kante eines Tiefseegrabens zur Ruhe kommt.
//
// Alles folgt aus einem Modell statt aus getrennten Effekten:
//  • Die Nautilus hat Lage (x, y), Neigung und Fahrt. Ihre Bewegung folgt der Neigung: Nase nach unten
//    heißt schräg nach vorne-unten. Die Kamera folgt ihr mit leichter Trägheit.
//  • An der Oberfläche schwimmt sie auf genau den Wellen, die gezeichnet werden (Hub und Neigung).
//  • Tauchtanks fluten: Aus den Entlüftungen schießt Gischt, das Boot sinkt tiefer ins Wasser, dann neigt es sich.
//  • Blasen steigen mit Auftrieb senkrecht auf, wackeln, werden beim Aufsteigen größer und platzen an der Oberfläche.
//  • Licht: Mit der Tiefe wird es dunkler und blauer (Rot wird zuerst geschluckt) – auch das Boot selbst.
//    Der Scheinwerfer streut im Wasser, beleuchtet Schwebeteilchen, Fische, Hang und Grund.
//  • Der Meeresboden folgt der Bahn: erst Hafenbecken, dann ein Hang mit Gräben, am Ende eine Felskante über
//    einem Tiefseegraben. Dahinter liegen zwei ferne Felsketten (Parallaxe), ebenfalls mit Gräben.
//  • Der Tiefenmesser zeigt die echte Tiefe des Boots.
// Einheit: 1 = eine Bootslänge. y zeigt nach unten, die Oberfläche liegt bei y = 0. Fahrtrichtung: nach links.
(function () {
  "use strict";
  const TAU = Math.PI * 2;
  const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
  const lerp = (a, b, t) => a + (b - a) * t;
  const smooth = (t) => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };
  const ease = (a, b, t0, t1, t) => lerp(a, b, smooth((t - t0) / (t1 - t0)));
  const mixc = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
  const css = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a == null ? 1 : a})`;
  function rng(seed) {
    return function () {
      seed = (seed + 0x6D2B79F5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // ---------- Fahrplan (Szenenzeit in Sekunden; sichtbar ab etwa 1,6 s, wenn der Systemcheck ausblendet) ----------
  const T_ALARM = 1.8;                     // Warnlicht am Bunker beginnt zu kreisen
  const T_LIGHTS = 2.0;                    // Licht im Bunker geht an (schimmert erst unter dem Tor durch)
  const T_GATE0 = 2.3, T_GATE1 = 4.9;      // Hubtor fährt hoch
  const T_LAMP = 3.3;                      // Scheinwerfer der Nautilus an – leuchtet aus dem Tor
  const T_GO = 3.9, T_OUT = 9.9;           // Ausfahrt aus dem Bunker (rund 6 s)
  const T_FLOOD = 10.3, T_PITCH = 11.7, T_DEEP = 12.9, T_LEVEL = 18.3, T_FLAT = 20.1, T_END = 26.8;
  const EXIT_SPEED = 0.42, DIVE_SPEED = 3.3, DIVE_PITCH = 0.6;

  // ---------- Bunker (U-Boot-Bunker im Querschnitt; die Stirnseite mit dem Tor sieht man schräg) ----------
  const XG = 0;                            // Ecke: hier endet die Längswand, links davon die schräg gesehene Stirnseite
  const K_END = 0.6;                       // so breit erscheint die Stirnseite
  const YH = -0.05;                        // Fluchtlinie (Augenhöhe knapp über dem Wasser)
  const ROOF_T = -1.32, ROOF_B = -0.86;    // Betondecke (oben/unten)
  const GATE_TOP = -0.6;                   // Oberkante der Toröffnung (Turm passt drunter durch)
  const FOUND = 1.95;                      // Fundament
  const X_BACK = XG + 14;                  // Bunker reicht nach rechts aus dem Bild
  const HARBOR = 1.8;                      // Tiefe des Hafenbeckens
  const X0 = XG + 0.62;                    // Liegeplatz der Nautilus im Bunker (ganz hinter der Wand)
  const endPt = (u, y) => ({ x: XG - K_END * u, y: YH + (y - YH) * (1 - 0.24 * u) });   // Stirnseite: u 0 = Ecke … 1 = hinten

  // ---------- Wellen (dieselbe Funktion fürs Zeichnen und fürs Schwimmen) ----------
  let TD = 1e9, XD = 0;                    // Zeitpunkt/Ort, an dem der Turm beim Abtauchen unter die Oberfläche geht
  function wave(x, t) {
    const calm = 0.25 + 0.75 * smooth((XG + 0.15 - x) / 1.2);     // im und am Bunker ist das Wasser ruhiger
    let h = calm * (0.045 * Math.sin(1.25 * x - 1.5 * t) + 0.028 * Math.sin(2.6 * x + 1.05 * t + 1.3)
      + 0.014 * Math.sin(5.3 * x - 2.2 * t + 0.4));
    const d = t - TD;
    if (d > 0 && d < 5) {                                         // Abtauchen: Wasser schließt sich über dem Turm, kleine Ringwelle
      const r = Math.abs(x - XD) - 1.1 * d;
      h += 0.06 * smooth(d / 0.35) * Math.exp(-r * r / 0.04) * Math.exp(-d * 1.1) * Math.cos(r * 10);
    }
    return h;
  }

  // ---------- Wasserfarbe nach Tiefe (Licht nimmt exponentiell ab, Rot zuerst) ----------
  const WATER = [[0, [46, 128, 200]], [0.7, [24, 86, 152]], [2.2, [13, 55, 106]], [4.5, [7, 32, 68]], [7, [4, 18, 42]],
                 [10.5, [2, 8, 20]], [16, [1, 4, 11]]];
  function waterAt(d) {
    if (d <= WATER[0][0]) return WATER[0][1];
    for (let i = 1; i < WATER.length; i++) {
      if (d <= WATER[i][0]) return mixc(WATER[i - 1][1], WATER[i][1], (d - WATER[i - 1][0]) / (WATER[i][0] - WATER[i - 1][0]));
    }
    return WATER[WATER.length - 1][1];
  }
  const light = (d) => Math.exp(-Math.max(0, d) / 2.6);      // Umgebungslicht in der Tiefe d
  // Sichtweite: Je dunkler, desto kürzer. Dinge verschwimmen mit der Entfernung zur Kamera in der Wasserfarbe.
  function fog(col, x, y, cam, lit) {
    const range = 1.6 + 3.2 * light((cam[1] + y) / 2);
    const k = 1 - Math.exp(-Math.hypot(x - cam[0], y - cam[1]) / range);
    return mixc(col, waterAt(y), clamp(k * (1 - (lit || 0)), 0, 0.97));
  }

  // ---------- Bahn (vorab mit festen Schritten berechnet → jedes Bild exakt gleich) ----------
  function plan(t) {
    const speed = t < T_PITCH ? EXIT_SPEED : t < T_DEEP ? ease(EXIT_SPEED, DIVE_SPEED, T_PITCH, T_DEEP, t)
      : t < T_LEVEL ? DIVE_SPEED : ease(DIVE_SPEED, 0.5, T_LEVEL, T_FLAT + 0.6, t);
    const pitch = t < T_PITCH ? 0 : t < T_DEEP ? ease(0, DIVE_PITCH, T_PITCH, T_DEEP, t)
      : t < T_LEVEL ? DIVE_PITCH : ease(DIVE_PITCH, 0, T_LEVEL, T_FLAT, t);
    return { speed, pitch };
  }
  const FLOAT_Y = -0.02;                                           // schwimmend liegt der Rumpf etwa zur Hälfte im Wasser
  const DT = 1 / 120;
  const TRACK = [];
  (function build() {
    let x = X0, y = FLOAT_Y, pitch = 0, vy = 0, vp = 0, v = 0, mode = "surface";
    for (let t = 0; t <= T_END + 1e-9; t += DT) {
      if (mode === "surface") {
        // Ausfahrt: Schraube schiebt sanft an, Wasserwiderstand begrenzt die Fahrt
        const target = t < T_GO ? 0 : EXIT_SPEED * smooth((t - T_GO) / 2.2);
        v += (target - v) * 2.5 * DT;
        const sink = ease(0, 0.17, T_FLOOD, T_PITCH + 0.3, t);    // Tauchtanks fluten → tiefer im Wasser
        // Auftrieb als gedämpfte Feder – Ziel ist die örtliche Wasserhöhe, so reitet das Boot auf den Wellen
        const ride = 1 - smooth((t - T_FLOOD) / 1.6);              // beim Fluten löst es sich von den Wellen
        const wy = 0.85 * ride * wave(x, t);
        const wp = 0.8 * ride * Math.atan((wave(x - 0.4, t) - wave(x + 0.4, t)) / 0.8);
        vy += (-40 * (y - (FLOAT_Y + sink + wy)) - 5 * vy) * DT;
        vp += (-30 * (pitch - wp) - 4 * vp) * DT;                  // Schaukeln um die Querachse, folgt der Wellenneigung
        x -= v * DT; y += vy * DT; pitch += vp * DT;
        TRACK.push({ t, x, y, pitch, speed: v });
        if (t >= T_PITCH) mode = "dive";
        continue;
      }
      const p = plan(t);
      pitch += (p.pitch - pitch) * Math.min(1, 6 * DT);
      x -= p.speed * Math.cos(pitch) * DT;
      y += p.speed * Math.sin(pitch) * DT;
      TRACK.push({ t, x, y, pitch, speed: p.speed });
      if (TD > 1e8 && y > 0.24) { TD = t; XD = x; }
    }
  })();
  const END = TRACK[TRACK.length - 1];
  const Y_END = END.y;
  function trackAt(t) {
    const i = clamp(Math.floor(t / DT), 0, TRACK.length - 2);
    const a = TRACK[i], b = TRACK[i + 1], f = clamp((t - a.t) / DT, 0, 1);
    return { x: lerp(a.x, b.x, f), y: lerp(a.y, b.y, f), pitch: lerp(a.pitch, b.pitch, f), speed: lerp(a.speed, b.speed, f) };
  }
  // Tiefe der Bahn an einer Stelle x (die Bahn läuft ab der Ausfahrt nur nach links → eindeutig)
  const PATH = TRACK.filter((s, i) => i % 6 === 0 && s.t >= T_GO + 1);
  function pathY(x) {
    if (x >= PATH[0].x) return PATH[0].y;
    if (x <= PATH[PATH.length - 1].x) return Y_END;
    let lo = 0, hi = PATH.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; (PATH[m].x > x) ? lo = m : hi = m; }
    const a = PATH[lo], b = PATH[hi];
    return lerp(a.y, b.y, (x - a.x) / (b.x - a.x));
  }

  // ---------- Meeresboden: Hafenbecken → Hang mit Gräben → Felskante über dem Tiefseegraben ----------
  const xAt = (t) => trackAt(t).x;
  const X_EDGE = xAt(22.6);                                        // hier bricht die Kante zum Tiefseegraben ab
  const TRENCHES = [{ x: xAt(14.3), w: 0.85, d: 3.2 }, { x: xAt(16.0), w: 0.6, d: 2.4 }, { x: xAt(17.6), w: 1.05, d: 4.0 }];
  const smax = (a, b, k) => { const h = clamp(0.5 + 0.5 * (b - a) / k, 0, 1); return lerp(a, b, h) + k * h * (1 - h); };
  function floorY(x) {
    let y = smax(HARBOR, pathY(x) + 1.15, 0.6);
    y += 0.13 * Math.sin(0.8 * x + 1.3) + 0.08 * Math.sin(2.1 * x) + 0.035 * Math.sin(5.3 * x + 0.4) + 0.015 * Math.sin(13 * x);
    for (const g of TRENCHES) {
      const u = (x - g.x) / g.w;
      if (Math.abs(u) < 1.6) {
        y -= 0.14 * Math.exp(-((Math.abs(u) - 1.05) ** 2) / 0.04);          // leichte Wälle an den Kanten
        if (Math.abs(u) < 1) y += g.d * (1 - u * u) ** 1.4 * (1 + 0.08 * Math.sin(x * 23));
      }
    }
    if (x < X_EDGE) {                                               // Felskante: steiler, zerklüfteter Abbruch
      const q = X_EDGE - x;
      y += 9 * smooth(q / 1.1) + 0.12 * Math.sin(q * 17) * smooth(q / 0.2) + 0.08 * Math.sin(q * 41);
    }
    return y;
  }
  // Ferne Felsketten (Parallaxe): folgen grob der Bahn, mit eigenen Gräben
  const FAR = [{ par: 0.55, off: 1.7, dark: 0.42, seed: 1.3, gap: 6.5 }, { par: 0.3, off: 2.6, dark: 0.25, seed: 4.1, gap: 9 }];
  function farTop(layer, xw) {                                     // xw: Ort in der Ebene der Kette (Parallaxe schon eingerechnet)
    const xr = xw / layer.par, s = layer.seed;
    let y = layer.par * (Math.max(HARBOR, pathY(xr) + layer.off));
    y += 0.3 * Math.sin(1.1 * xw + s) + 0.16 * Math.sin(2.7 * xw + s * 2) + 0.05 * Math.sin(7.1 * xw + s);
    const k = (xw + s * 3) / layer.gap, f = k - Math.floor(k) - 0.5;   // Gräben in regelmäßigen Abständen
    if (Math.abs(f) < 0.09) y += 2.4 * layer.par * (1 - (f / 0.09) ** 2) ** 1.2;
    return y;
  }

  // ---------- Kamera: anfangs fest auf den Bunker, dann folgt sie dem Boot gedämpft ----------
  const CAM = [];
  const CAM0 = [XG + 0.3, -0.95];
  (function camera() {
    let cx = CAM0[0], cy = CAM0[1], vx = 0, vy = 0;
    const w = 2.6;
    for (const s of TRACK) {
      const follow = smooth((s.t - 5.2) / 3.8);
      const fx = s.x - s.speed * Math.cos(s.pitch) * 0.45, fy = s.y + s.speed * Math.sin(s.pitch) * 0.3;
      const tx = lerp(CAM0[0], fx, follow), ty = lerp(CAM0[1], fy, follow);
      vx += (w * w * (tx - cx) - 2 * w * vx) * DT; vy += (w * w * (ty - cy) - 2 * w * vy) * DT;
      cx += vx * DT; cy += vy * DT;
      CAM.push([cx, cy]);
    }
  })();
  function camAt(t) {
    const i = clamp(Math.floor(t / DT), 0, CAM.length - 2), f = clamp((t - TRACK[i].t) / DT, 0, 1);
    return [lerp(CAM[i][0], CAM[i + 1][0], f), lerp(CAM[i][1], CAM[i + 1][1], f)];
  }
  // Wo ist das Boot? (Die Bahn enthält das Reiten auf den Wellen schon.)
  function boatAt(t) {
    const s = trackAt(t);
    return { x: s.x, y: s.y, pitch: s.pitch, speed: s.speed, near: clamp(1 - s.y / 0.35, 0, 1), face: 1 };
  }

  // ---------- Bootsbild (aus dem Logo; Koordinaten wie dort, Mitte 162/115, Länge 109) ----------
  const P = (d) => new Path2D(d);
  const HULL = P("M108 116 C108 105.5 119 100.5 135 100.5 H181 C193 100.5 203 105 211 112.2 C213 114 213 116.6 211 118.4 C203 125 193 129.5 181 129.5 H135 C119 129.5 108 126.5 108 116 Z");
  const TOWER = P("M137 101.5 C138 94 141 88.5 148 87.5 H163 C168 87.5 171 90 173.5 95 L177 101.5 Z");
  const FIN_UP = P("M194 104.5 L204.5 94 H209 L206.5 109 Z");          // Seitenruder oben
  const FIN_DN = P("M194 126.5 L204.5 137 H209 L206.5 122 Z");         // Seitenruder unten
  const FIN_SIDE = P("M197 114 L210.5 111.6 V119.6 L197 117.6 Z");      // Tiefenruder (von der Seite)
  const BOW_FIN = P("M126 122 L113.5 127 C113 127.6 113.6 128 114.4 127.8 L129 124.5 Z");
  const BELLY = P("M110 120 C116 126.5 126 129.5 181 129.5 C193 129.5 203 125 211 118.4 C202 123.5 192 126.5 181 126.5 H136 C123 126.5 114 124.5 110 120 Z");
  const PORTS = [129, 145, 161, 177];
  const SCALE = 1 / 109, CX = 162, CY = 112;

  // ---------- Szene ----------
  // Schrift einmal groß in ein eigenes Bild zeichnen und dann nur noch skaliert einsetzen (weich statt flackernd)
  var STAMPS = {};
  function stampFor(text, weight, color, size) {
    const key = text + "|" + weight + "|" + color + "|" + size;
    if (STAMPS[key]) return STAMPS[key];
    const F = size || 96, c = document.createElement("canvas"), g = c.getContext("2d");
    const font = `${weight} ${F}px ui-monospace, Menlo, monospace`;
    g.font = font; const w = Math.ceil(g.measureText(text).width) + 8;
    c.width = w; c.height = Math.ceil(F * 1.3);
    g.font = font; g.textBaseline = "alphabetic"; g.fillStyle = color; g.fillText(text, 4, F);
    return (STAMPS[key] = { c, F });
  }
  function create(canvas, hud) {
    // Schrift als fertiges Bild in genau der Bildschirmgröße (1 Bildpunkt = 1 Bildpunkt): ein stark verkleinertes
    // Großbild flimmert bei der langsamen Kamerafahrt – so bleibt der Name ruhig
    function stamp(text, weight, color, x, y, px) {
      const st = stampFor(text, weight, color, Math.max(8, Math.round(px * dpr))), k = 1 / dpr;
      ctx.imageSmoothingQuality = "high";
      ctx.drawImage(st.c, x - 4 * k, y - st.F * k, st.c.width * k, st.c.height * k);
    }
    const ctx = canvas.getContext("2d");
    const R = rng(20261203);
    let W = 0, H = 0, L = 100, LB = 100, dpr = 1, AX = 0, AY = 0;
    const zoom = (t) => 1;
    const off = document.createElement("canvas"), octx = off.getContext("2d");
    let maxDpr = 2, baseW = 0;
    function resize() {
      const nW = Math.max(1, window.innerWidth), nH = Math.max(1, window.innerHeight), nd = Math.min(maxDpr, window.devicePixelRatio || 1);
      if (nW === W && nH === H && nd === dpr) return;
      dpr = nd;
      // Volle sichtbare Fläche – iOS meldet Höhen beim Laden teils unzuverlässig, daher fest an das Fenster binden
      W = nW; H = nH;
      canvas.style.width = W + "px"; canvas.style.height = H + "px";
      canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
      // Maßstab und Bildmitte nur beim ersten Mal oder bei echter Größenänderung (Drehen) neu – wenn Safari nur die
      // Adressleiste ein- oder ausblendet, ändert sich bloß die Höhe ein wenig; dann darf die Szene nicht springen.
      if (!baseW || Math.abs(W - baseW) > 40) {
        baseW = W; LB = L = clamp(Math.min(W * 0.3, H * 0.2), 92, 230);
        AX = W * 0.58; AY = H * 0.34;
      }
      off.width = Math.ceil(LB * 2.3 * dpr); off.height = Math.ceil(LB * 1.1 * dpr);
    }
    // Schärfe an das Gerät anpassen: schafft es die Bilder nicht flüssig, wird mit etwas weniger Pixeln gezeichnet
    function lowerQuality() {
      if (maxDpr <= 1) return false;
      maxDpr = maxDpr > 1.5 ? 1.5 : 1;
      resize();
      return true;
    }
    resize();
    const sx = (x, cx, par) => AX + (x - cx * (par || 1)) * L;
    const sy = (y, cy, par) => AY + (y - cy * (par || 1)) * L;
    const isLand = (x, y) => y >= floorY(x);

    // Schwebeteilchen ("Meeresschnee"), Sterne, Leben – feste Zufallswerte
    const SNOW = Array.from({ length: 260 }, () => ({ x: R() * 14, y: R() * 14, r: 0.004 + R() * 0.01, a: 0.25 + R() * 0.5, s: R() * TAU }));
    const NEAR = Array.from({ length: 40 }, () => ({ x: R() * 14, y: R() * 14, r: 0.02 + R() * 0.035, a: 0.06 + R() * 0.08 }));
    const COAST = [[0, 0.12], [0.08, 0.2], [0.16, 0.34], [0.24, 0.48], [0.3, 0.52], [0.36, 0.4], [0.45, 0.24], [0.58, 0.22], [0.7, 0.34],
                   [0.8, 0.46], [0.9, 0.4], [1, 0.3]];
    const CLOUDS = Array.from({ length: 5 }, () => ({ x: R(), y: R() * 0.45, w: 0.6 + R() * 0.7, a: 0.08 + R() * 0.1, v: 0.4 + R() * 0.8 }));
    // Hintergrund (eigene Zufallsquelle – alles andere in der Szene bleibt, wo es ist)
    const RB = rng(4711);
    const STREAKS = Array.from({ length: 6 }, () => ({ x: RB(), y: 0.1 + RB() * 0.6, w: 0.22 + RB() * 0.35, h: 0.008 + RB() * 0.012, a: 0.22 + RB() * 0.2, v: 0.3 + RB() * 0.6, n: 3 + Math.floor(RB() * 3) }));
    const TOWN = Array.from({ length: 26 }, () => ({ u: 0.37 + RB() * 0.3, f: 0.08 + RB() * 0.55, warm: RB() < 0.8, s: 0.6 + RB() * 0.9, ph: RB() * TAU, tw: RB() < 0.2 }));
    const coastH = (u) => { for (let i = 0; i < COAST.length - 1; i++) { const [u0, h0] = COAST[i], [u1, h1] = COAST[i + 1]; if (u <= u1) return lerp(h0, h1, (u - u0) / (u1 - u0)); } return COAST[COAST.length - 1][1]; };
    const farH = (u) => 0.55 + 0.22 * Math.sin(u * 7.3 + 0.6) + 0.12 * Math.sin(u * 17.1 + 1.3) + 0.06 * Math.sin(u * 43 + 2.1) + 0.03 * Math.sin(u * 97);
    const STARS = Array.from({ length: 60 }, () => ({ x: R(), y: R() * 0.8, r: 0.4 + R() * 1.1, p: R() * TAU }));
    const STAINS = Array.from({ length: 26 }, () => ({ x: XG + 0.1 + R() * 6, w: 0.03 + R() * 0.08, h: 0.15 + R() * 0.45, a: 0.06 + R() * 0.1, rust: R() < 0.3 }));
    const at = (t) => trackAt(t);
    function school(t0, depthOff, n, spread, size, color) {
      const c = at(t0);
      const cx0 = c.x - 1.4, cy0 = c.y + depthOff;
      return { cx0, cy0, t0, color, fish: Array.from({ length: n }, () => ({
        ox: (R() - 0.5) * spread, oy: (R() - 0.5) * spread * 0.45, s: size * (0.75 + R() * 0.5), ph: R() * TAU,
        dx: 0, dy: 0, vx: 0, vy: 0 })) };
    }
    const SCHOOLS = [school(13.4, -0.35, 14, 1.6, 0.11, [150, 210, 245]), school(15.0, 0.45, 18, 2.0, 0.1, [110, 180, 230]),
                     school(17.2, 0.25, 11, 1.4, 0.13, [90, 160, 215])];
    const JELLIES = [13.8, 15.3, 16.8, 18.9].map((tt, i) => { const c = at(tt); return { x: c.x - 0.9 - i * 0.3, y: c.y + (i % 2 ? -0.7 : 0.75), s: 0.16 + R() * 0.08, ph: R() }; });
    // Am Hang und auf der Kante: Felsbrocken; auf der Kante (300 m, kein Sonnenlicht) Seefedern, Glasschwämme, Tiefseekorallen
    const LEDGE0 = X_EDGE + 0.25, LEDGE1 = X_EDGE + 7;
    const PENS = Array.from({ length: 16 }, (_, i) => ({ x: LEDGE0 + 0.3 + i * 0.42 + R() * 0.25, h: 0.18 + R() * 0.28, ph: R() * TAU }));
    const SPONGES = Array.from({ length: 7 }, () => ({ x: LEDGE0 + R() * (LEDGE1 - LEDGE0), h: 0.12 + R() * 0.14, w: 0.06 + R() * 0.05 }));
    const CORAL = Array.from({ length: 8 }, () => ({ x: LEDGE0 + R() * (LEDGE1 - LEDGE0), h: 0.14 + R() * 0.16 }));
    const ROCKS = Array.from({ length: 34 }, () => {
      let x = 0;
      for (let k = 0; k < 8; k++) {                                // nicht mitten in einen Graben
        x = X_EDGE + 0.2 + R() * (xAt(12.4) - X_EDGE);
        if (TRENCHES.every((g) => Math.abs(x - g.x) > g.w * 1.25)) break;
      }
      return { x, w: 0.18 + R() * 0.45, h: 0.08 + R() * 0.18 };
    });
    // Leuchtende Punkte (Biolumineszenz) an den Grabenwänden und in der Tiefe unter der Kante
    const GLOW = [];
    for (const g of TRENCHES) for (let i = 0; i < 9; i++) { const x = g.x + (R() - 0.5) * g.w * 1.6; GLOW.push({ x, y: floorY(x) - 0.04 - R() * 0.5, p: R() * TAU, c: R() < 0.7 }); }
    for (let i = 0; i < 26; i++) { const x = X_EDGE - 0.2 - R() * 5; GLOW.push({ x, y: Y_END + 1.6 + R() * 4, p: R() * TAU, c: R() < 0.6 }); }

    // ---------- Teilchen-Physik (feste Schritte → immer gleich) ----------
    let simT = 0;
    const bubbles = [], spray = [], foam = [];
    const pings = [];
    const hullPoint = (b, u, v) => {                                 // Bootskoordinaten (u: Bug −, Heck +) → Welt
      const a = -b.pitch;
      return { x: b.x + u * Math.cos(a) - v * Math.sin(a), y: b.y + u * Math.sin(a) + v * Math.cos(a) };
    };
    let dived = false;
    function emit(t, dt) {
      const b = boatAt(t);
      const toWorld = (u, v) => hullPoint(b, u, v);
      // Abtauchen: Wasser schlägt über dem Turm zusammen – Schaumwirbel, Luftschwall, ein paar Spritzer
      if (!dived && t >= TD) {
        dived = true;
        for (let i = 0; i < 22; i++) foam.push({ x: XD + (R() - 0.5) * 0.9, life: 1 + R() * 0.5, r: 0.03 + R() * 0.05 });
        for (let i = 0; i < 26; i++) {
          const a = -Math.PI / 2 + (R() - 0.5) * 1.2, sp = (0.3 + R() * 0.7) * 1.5;
          spray.push({ x: XD + (R() - 0.5) * 0.4, y: wave(XD, t) - 0.02, vx: Math.cos(a) * sp * 0.6, vy: Math.sin(a) * sp, life: 0.8, r: 0.006 + R() * 0.014 });
        }
        for (let i = 0; i < 70; i++) {
          bubbles.push({ x: b.x + (R() - 0.5) * 0.8, y: b.y - 0.15 + R() * 0.25, vx: (R() - 0.5) * 0.2, vy: -0.2 - R() * 0.3,
            r: 0.005 + R() * 0.02, ph: R() * TAU, life: 1.5 + R() * 2 });
        }
      }
      // Entlüftung der Tauchtanks: erst Gischt über Wasser, dann Blasen
      if (t > T_FLOOD && t < T_PITCH + 0.9) {
        for (const u of [-0.25, 0.05, 0.3]) {
          if (R() < dt * 26) {
            const p = toWorld(u + (R() - 0.5) * 0.06, -0.11);
            const surf = wave(p.x, t);
            if (p.y < surf - 0.01) spray.push({ x: p.x, y: p.y, vx: (R() - 0.5) * 0.25, vy: -(1.1 + R() * 1.0), life: 1, r: 0.012 + R() * 0.012 });
            else bubbles.push({ x: p.x, y: p.y, vx: (R() - 0.5) * 0.1, vy: -0.3, r: 0.014 + R() * 0.022, ph: R() * TAU, life: 3 + R() });
          }
        }
      }
      // Schraube: Blasen unter Wasser, Kielwasser an der Oberfläche
      const prop = toWorld(0.52, 0.02);
      const vx = -b.speed * Math.cos(b.pitch), vy = b.speed * Math.sin(b.pitch);
      if (prop.y > wave(prop.x, t) + 0.03) {
        // Schraubenblasen: klein, verwirbelt, lösen sich nach 1–2 s im Wasser auf
        if (t > T_GO && R() < dt * (10 + b.speed * 6)) bubbles.push({ x: prop.x + (R() - 0.5) * 0.05, y: prop.y + (R() - 0.5) * 0.05,
          vx: -vx * 0.1 + (R() - 0.5) * 0.35, vy: -vy * 0.1 + (R() - 0.5) * 0.35, r: 0.004 + R() * 0.011, ph: R() * TAU, life: 0.35 + R() * 0.6 });
      } else if (t > T_GO + 0.6 && Math.abs(prop.y - wave(prop.x, t)) < 0.2 && R() < dt * 30 * clamp(b.speed / 0.3, 0, 1)) {
        foam.push({ x: prop.x + R() * 0.1, life: 1, r: 0.02 + R() * 0.03 });
      }
      // Bugwelle an der Oberfläche
      if (b.near > 0.5 && b.speed > 0.15 && R() < dt * 16) { const bow = toWorld(-0.5, 0); foam.push({ x: bow.x - R() * 0.05, life: 0.8, r: 0.02 + R() * 0.02 }); }
    }
    function step(dt) {
      emit(simT, dt);
      simT += dt;
      const t = simT;
      for (let i = bubbles.length - 1; i >= 0; i--) {
        const p = bubbles[i];
        const term = -(0.28 + p.r * 16);                     // Endgeschwindigkeit: große Blasen steigen schneller
        p.vy += (term - p.vy) * 2.2 * dt; p.vx *= Math.exp(-1.8 * dt);
        p.x += (p.vx + Math.sin(p.ph + t * 9) * 0.05) * dt; p.y += p.vy * dt;
        p.r *= 1 + 0.02 * dt;                                  // weniger Druck → größer
        p.life -= dt;
        if (p.life <= 0) { bubbles.splice(i, 1); continue; }
        if (p.y <= wave(p.x, t)) { foam.push({ x: p.x, life: 0.7, r: p.r * 1.6 }); bubbles.splice(i, 1); }
        else if (bubbles.length > 260) bubbles.splice(i, 1);
      }
      for (let i = spray.length - 1; i >= 0; i--) {
        const p = spray[i];
        p.vy += 5.5 * dt; p.vx *= 1 - 0.9 * dt;                      // Schwerkraft und Luftwiderstand
        p.x += p.vx * dt; p.y += p.vy * dt; p.life -= dt * 1.1;
        const w = wave(p.x, t);
        if (p.y > w && p.vy > 0 && R() < 0.12) foam.push({ x: p.x, life: 0.6, r: 0.015 + p.r });   // Aufschlag
        if (p.life <= 0 || p.y > w) spray.splice(i, 1);
      }
      for (let i = foam.length - 1; i >= 0; i--) { foam[i].life -= dt * 0.9; if (foam[i].life <= 0) foam.splice(i, 1); }
      // Sonar: zwei Pings vom Bug
      for (const pt of [T_DEEP + 0.9, T_DEEP + 1.6]) if (t - dt < pt && t >= pt) { const b = boatAt(t); pings.push({ x: b.x - 0.45 * Math.cos(b.pitch), y: b.y + 0.45 * Math.sin(b.pitch), t0: t }); }
      // Fische: Schwarm zieht langsam, einzelne Fische weichen dem Boot aus und kehren zurück
      const b = boatAt(t);
      for (const sc of SCHOOLS) {
        const cx = sc.cx0 - 0.22 * (t - sc.t0 + 6), cy = sc.cy0 + Math.sin(t * 0.4) * 0.05;
        for (const f of sc.fish) {
          const fx = cx + f.ox + f.dx, fy = cy + f.oy + f.dy;
          const ddx = fx - b.x, ddy = fy - b.y, d = Math.hypot(ddx, ddy) || 1;
          const push = Math.max(0, 1.5 - d) * 9;
          f.vx += ((ddx / d) * push - f.dx * 2.2 - f.vx * 2.4) * dt;
          f.vy += ((ddy / d) * push - f.dy * 2.2 - f.vy * 2.4) * dt;
          f.dx += f.vx * dt; f.dy += f.vy * dt;
        }
      }
    }
    function advance(t) {
      if (t < simT) return;
      let n = 0;
      while (simT + 1 / 60 <= t && n++ < 6) step(1 / 60);
      if (simT + 1 / 60 <= t) simT = t;               // nach einem Hänger nicht alles nachrechnen (das würde den nächsten Hänger auslösen)
    }

    // ---------- Zeichnen ----------
    function drawBoat(t, b, depth) {
      const k = L * SCALE * dpr;
      octx.setTransform(1, 0, 0, 1, 0, 0);
      octx.clearRect(0, 0, off.width, off.height);
      octx.setTransform(k, 0, 0, k, off.width / 2 - CX * k, off.height / 2 - CY * k);
      const gold = (y0, y1) => {
        const g = octx.createLinearGradient(0, y0, 0, y1);
        g.addColorStop(0, "#fff3c4"); g.addColorStop(0.3, "#f4c752"); g.addColorStop(0.7, "#c98f1e"); g.addColorStop(1, "#6e4708");
        return g;
      };
      const line = (w, c, pts) => { octx.lineWidth = w; octx.strokeStyle = c; octx.beginPath(); pts(); octx.stroke(); };
      octx.lineCap = "round"; octx.lineJoin = "round";
      // Masten hinter dem Turm: Sehrohr (schaut nach vorn) und Antenne mit Positionslicht
      line(2.6, "#b98419", () => { octx.moveTo(158, 88); octx.lineTo(158, 75.5); octx.lineTo(151.5, 75.5); });
      line(1.4, "#8a5f0f", () => { octx.moveTo(167, 88); octx.lineTo(167, 71); });
      octx.fillStyle = "#3a2705"; octx.fillRect(150, 73.6, 1.6, 3.8);
      // Ruder hinten, Turm, Rumpf
      octx.fillStyle = gold(94, 137); octx.fill(FIN_UP); octx.fill(FIN_DN);
      octx.fillStyle = gold(86, 102); octx.fill(TOWER);
      octx.fillStyle = gold(100, 130); octx.fill(HULL);
      octx.fillStyle = "rgba(40,24,2,.3)"; octx.fill(BELLY);
      // Glanzlicht oben am Rumpf und am Turm
      line(1.6, "rgba(255,248,220,.8)", () => { octx.moveTo(115, 108.5); octx.bezierCurveTo(120, 104.5, 127, 103.6, 136, 103.6); octx.lineTo(186, 103.6); });
      line(1.1, "rgba(255,248,220,.65)", () => { octx.moveTo(142, 99); octx.bezierCurveTo(143, 93, 145, 90.6, 149, 90.4); octx.lineTo(160, 90.4); });
      // Plattennähte mit Nieten
      line(0.7, "rgba(90,58,8,.55)", () => {
        for (const x of [119, 196]) { octx.moveTo(x, x < 150 ? 102.6 : 102.4); octx.quadraticCurveTo(x - (x < 150 ? 2.6 : -2.2), 115, x, x < 150 ? 127.6 : 127.8); }
        octx.moveTo(122, 123.6); octx.lineTo(190, 123.6);
      });
      octx.fillStyle = "rgba(255,236,170,.75)";
      for (let x = 124; x <= 188; x += 6) { octx.beginPath(); octx.arc(x, 121.6, 0.55, 0, TAU); octx.fill(); }
      // Turmfenster und Brückenreling
      octx.fillStyle = "#123459";
      for (const x of [146, 152.5]) { octx.beginPath(); octx.roundRect ? octx.roundRect(x, 91.6, 4.4, 2.6, 1) : octx.rect(x, 91.6, 4.4, 2.6); octx.fill(); }
      line(0.8, "#a8761a", () => { octx.moveTo(176, 101); octx.lineTo(176, 97.5); octx.lineTo(188, 97.5); octx.lineTo(188, 101); octx.moveTo(182, 97.5); octx.lineTo(182, 101); });
      // Tiefenruder vorn und hinten, Bugscheinwerfer
      octx.fillStyle = "#b07a17"; octx.fill(BOW_FIN);
      octx.fillStyle = "rgba(70,44,6,.75)"; octx.fill(FIN_SIDE);
      const hl = octx.createRadialGradient(110.6, 114.6, 0.2, 111, 115, 3.2);
      hl.addColorStop(0, "#fffbe8"); hl.addColorStop(0.6, "#e6d7a8"); hl.addColorStop(1, "#7a5a18");
      octx.fillStyle = hl; octx.beginPath(); octx.arc(111.2, 115.2, 2.8, 0, TAU); octx.fill();
      // Schraube mit Ring: dreht (Blätter wandern), steht still, solange das Boot im Bunker liegt
      const spin = t < T_GO ? 0.6 : t * 26;
      octx.fillStyle = "#9c6a14";
      for (let i = 0; i < 3; i++) {
        const h = Math.sin(spin + i * TAU / 3) * 6.2, w = 1.2 + Math.abs(Math.cos(spin + i * TAU / 3)) * 1.6;
        octx.beginPath(); octx.ellipse(214.6, 115 + h / 2, w, Math.abs(h) / 2 + 0.6, 0, 0, TAU); octx.fill();
      }
      octx.fillStyle = "#e2b043"; octx.beginPath(); octx.arc(212.6, 115, 1.6, 0, TAU); octx.fill();
      line(1.6, "#c8901f", () => { octx.moveTo(214.4, 107.6); octx.quadraticCurveTo(217.6, 115, 214.4, 122.4); });
      // Bullaugen: Messingring, Glas mit Spiegelung
      for (const px of PORTS) {
        octx.fillStyle = "#7a520c"; octx.beginPath(); octx.arc(px, 115, 4.6, 0, TAU); octx.fill();
        const rg = octx.createLinearGradient(px - 4, 111, px + 4, 119);
        rg.addColorStop(0, "#fff0b0"); rg.addColorStop(0.5, "#d9a43a"); rg.addColorStop(1, "#8a5f0f");
        octx.fillStyle = rg; octx.beginPath(); octx.arc(px, 115, 4.1, 0, TAU); octx.fill();
        const pg = octx.createRadialGradient(px - 1, 113.8, 0.3, px, 115, 3.1);
        pg.addColorStop(0, "#c6ecff"); pg.addColorStop(0.5, "#2b6aa8"); pg.addColorStop(1, "#0b2445");
        octx.fillStyle = pg; octx.beginPath(); octx.arc(px, 115, 3.1, 0, TAU); octx.fill();
        line(0.7, "rgba(255,255,255,.55)", () => octx.arc(px, 115, 2.2, -2.6, -1.5));
      }
      // Wasser schluckt Licht: das Boot wird mit der Tiefe dunkler und blauer
      if (depth > 0.05) {
        octx.globalCompositeOperation = "source-atop";
        octx.setTransform(1, 0, 0, 1, 0, 0);
        const wc = waterAt(depth);
        octx.fillStyle = css(wc, clamp(0.12 + (1 - light(depth)) * 0.62, 0, 0.7));
        octx.fillRect(0, 0, off.width, off.height);
        octx.globalCompositeOperation = "source-over";
      }
      // Unter Wasser: bläuliches Streiflicht entlang der Unterkante (Licht, das im Wasser gestreut wird)
      if (depth > 0.05) {
        octx.setTransform(k, 0, 0, k, off.width / 2 - CX * k, off.height / 2 - CY * k);
        octx.save(); octx.beginPath(); octx.rect(100, 117, 120, 20); octx.clip();
        octx.lineWidth = 1.6; octx.strokeStyle = `rgba(120,190,235,${0.35 * clamp(light(depth) + 0.3, 0, 1)})`; octx.stroke(HULL);
        octx.restore();
      }
      // Im Schatten der Bunkerdecke ist es dunkel (nur das Licht aus dem Bunker streift den Rumpf)
      const shade = 0.5 * smooth((b.x - (XG - 1.0)) / 1.0);
      if (shade > 0.01) {
        octx.globalCompositeOperation = "source-atop";
        octx.setTransform(1, 0, 0, 1, 0, 0);
        octx.fillStyle = `rgba(6,10,20,${shade})`; octx.fillRect(0, 0, off.width, off.height);
        octx.globalCompositeOperation = "source-over";
      }
      // Licht in den Fenstern – leuchtet selbst, wird nicht abgedunkelt
      const on = smooth((t - (T_LAMP - 0.5)) / 1.0);
      if (on > 0) {
        octx.setTransform(k, 0, 0, k, off.width / 2 - CX * k, off.height / 2 - CY * k);
        octx.globalCompositeOperation = "lighter";
        for (const px of PORTS) {
          const gg = octx.createRadialGradient(px, 115, 0, px, 115, 7);
          gg.addColorStop(0, `rgba(255,226,150,${0.75 * on})`); gg.addColorStop(1, "rgba(255,226,150,0)");
          octx.fillStyle = gg; octx.beginPath(); octx.arc(px, 115, 7, 0, TAU); octx.fill();
        }
        octx.globalCompositeOperation = "source-over";
      }
      // Positionslicht oben am Mast blinkt
      if (Math.sin(t * 6) > 0.3) {
        octx.setTransform(k, 0, 0, k, off.width / 2 - CX * k, off.height / 2 - CY * k);
        octx.fillStyle = "#ff6b5b"; octx.beginPath(); octx.arc(167, 70.5, 1.8, 0, TAU); octx.fill();
      }
      // aufs Bild: an die Bootslage, gedreht (Nase unten = gegen den Uhrzeigersinn gedreht)
      const [cx, cy] = camAt(t);
      ctx.save();
      // Das Bootsbild ist schon in Geräte-Bildpunkten gezeichnet → hier ohne die Display-Vergrößerung platzieren
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.translate(sx(b.x, cx) * dpr, sy(b.y, cy) * dpr);
      ctx.rotate(-b.pitch);
      ctx.drawImage(off, -off.width / 2, -off.height / 2);
      ctx.restore();
    }
    function lampOf(b) {
      const a = -b.pitch, u = (112 - CX) * SCALE, v = (115 - CY) * SCALE;
      const x = b.x + u * Math.cos(a) - v * Math.sin(a), y = b.y + u * Math.sin(a) + v * Math.cos(a);
      const dir = b.pitch + 0.14;                              // Scheinwerfer leicht nach unten gerichtet
      return { x, y, dx: -Math.cos(dir), dy: Math.sin(dir) };
    }
    function inBeam(lamp, x, y) {
      const vx = x - lamp.x, vy = y - lamp.y, d = Math.hypot(vx, vy);
      if (d < 0.02 || d > 4.2) return 0;
      const cos = (vx * lamp.dx + vy * lamp.dy) / d;
      return cos > 0.955 ? (cos - 0.955) / 0.045 * (1 - d / 4.2) : 0;
    }
    function lampLight(X, Y, r, a, warm) {
      const c = warm ? "255,196,120" : "220,235,255";
      const g = ctx.createRadialGradient(X, Y, 0, X, Y, r);
      g.addColorStop(0, `rgba(${c},${a})`); g.addColorStop(1, `rgba(${c},0)`);
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(X, Y, r, 0, TAU); ctx.fill();
    }

    // ---------- Bunker ----------
    const gateOpen = (t) => smooth(Math.pow(clamp((t - T_GATE0) / (T_GATE1 - T_GATE0), 0, 1), 0.6));   // sanft an, langes Auslaufen
    const gateBottom = (t) => lerp(0.08, GATE_TOP - 0.005, gateOpen(t));   // fährt ganz in den Deckenschlitz
    const inside = (t) => smooth((t - T_LIGHTS) / 0.5) * (0.85 + 0.15 * Math.sin(t * 31) * Math.sin(t * 7.3) * (t < T_LIGHTS + 0.8 ? 1 : 0.1));
    function quad(pts, cx, cy) {
      ctx.beginPath();
      pts.forEach((p, i) => (i ? ctx.lineTo(sx(p.x, cx), sy(p.y, cy)) : ctx.moveTo(sx(p.x, cx), sy(p.y, cy))));
      ctx.closePath();
    }
    // Stirnseite mit Tor (vor dem Wasser gezeichnet: das Boot fährt davor heraus)
    function drawBunkerEnd(t, cx, cy) {
      if (sx(XG, cx) < -20 || sx(XG - K_END, cx) > W + 20 || sy(ROOF_T - 0.2, cy) > H) return;
      // Wand der Stirnseite: vom Mond seitlich angestrahlt – etwas heller als die Längswand
      quad([endPt(0, ROOF_T), endPt(1, ROOF_T), endPt(1, FOUND), endPt(0, FOUND)], cx, cy);
      const eg = ctx.createLinearGradient(sx(XG - K_END, cx), 0, sx(XG, cx), 0);
      eg.addColorStop(0, "#3c4552"); eg.addColorStop(1, "#55606e");
      ctx.fillStyle = eg; ctx.fill();
      // Toröffnung: drinnen dunkel, hinten die Lampen unter der Decke
      const o0 = 0.1, o1 = 0.9, ins = inside(t);
      quad([endPt(o0, GATE_TOP), endPt(o1, GATE_TOP), endPt(o1, 0.4), endPt(o0, 0.4)], cx, cy);
      const ig = ctx.createLinearGradient(0, sy(GATE_TOP, cy), 0, sy(0.1, cy));
      ig.addColorStop(0, css(mixc([4, 7, 12], [70, 58, 40], ins * 0.5))); ig.addColorStop(1, css(mixc([3, 6, 10], [40, 50, 52], ins * 0.5)));
      ctx.fillStyle = ig; ctx.fill();
      if (ins > 0) {
        ctx.save(); ctx.clip();
        ctx.globalCompositeOperation = "lighter";
        for (const u of [0.22, 0.42, 0.62, 0.8]) {                  // Lampenreihe weit hinten im Bunker (klein, warm)
          const p = endPt(u, GATE_TOP + 0.09), X = sx(p.x, cx), Y = sy(p.y, cy);
          lampLight(X, Y, L * 0.22, 0.5 * ins, true);
          ctx.fillStyle = `rgba(255,236,190,${0.9 * ins})`; ctx.fillRect(X - L * 0.018, Y - L * 0.006, L * 0.036, Math.max(1, L * 0.012));
        }
        ctx.globalCompositeOperation = "source-over";
        ctx.restore();
      }
      // Hubtor: Stahlplatten mit Rippen, gelb-schwarze Warnkante unten; fährt nach oben in die Decke
      const gb = gateBottom(t);
      if (gb > GATE_TOP) {
        ctx.save();                                                 // alles am Tor bleibt in der Öffnung: es gleitet in die Decke
        quad([endPt(o0, GATE_TOP), endPt(o1, GATE_TOP), endPt(o1, 0.4), endPt(o0, 0.4)], cx, cy); ctx.clip();
        quad([endPt(o0, GATE_TOP - 0.3), endPt(o1, GATE_TOP - 0.3), endPt(o1, gb), endPt(o0, gb)], cx, cy);
        const sg = ctx.createLinearGradient(sx(XG - K_END, cx), 0, sx(XG, cx), 0);
        sg.addColorStop(0, "#2c333c"); sg.addColorStop(1, "#46505c");
        ctx.fillStyle = sg; ctx.fill();
        ctx.save(); ctx.clip();
        ctx.strokeStyle = "rgba(0,0,0,.35)"; ctx.lineWidth = 1; ctx.beginPath();
        for (let y = gb - 0.06; y > GATE_TOP - 0.3; y -= 0.07) { const a = endPt(o0, y), b = endPt(o1, y); ctx.moveTo(sx(a.x, cx), sy(a.y, cy)); ctx.lineTo(sx(b.x, cx), sy(b.y, cy)); }
        ctx.stroke();
        ctx.fillStyle = "rgba(140,80,40,.18)";                    // Rost
        for (const u of [0.3, 0.55, 0.74]) { const p = endPt(u, gb - 0.25); ctx.fillRect(sx(p.x, cx), sy(p.y, cy), Math.max(1, L * 0.02), L * 0.2); }
        ctx.restore();
        for (let i = 0; i < 8; i++) {                               // Warnkante
          const u0 = o0 + (o1 - o0) * i / 8, u1 = o0 + (o1 - o0) * (i + 1) / 8;
          quad([endPt(u0, gb - 0.035), endPt(u1, gb - 0.035), endPt(u1, gb), endPt(u0, gb)], cx, cy);
          ctx.fillStyle = i % 2 ? "#1c1c1c" : "#e0b03a"; ctx.fill();
        }
        if (ins > 0 && gb > 0.0) {                                  // Licht schimmert unter dem Tor durch
          ctx.globalCompositeOperation = "lighter";
          const a = endPt(o0, gb), b = endPt(o1, gb);
          ctx.fillStyle = `rgba(255,210,140,${0.5 * ins})`;
          ctx.fillRect(sx(a.x, cx), sy(Math.min(a.y, b.y), cy) - 1, sx(b.x, cx) - sx(a.x, cx), 2);
          ctx.globalCompositeOperation = "source-over";
        }
        ctx.restore();
      }
      // Deckenschlitz: dunkle Kante, in die das Tor hineinfährt (Schatten fällt nach unten in die Öffnung)
      const s0 = endPt(o0, GATE_TOP), s1 = endPt(o1, GATE_TOP), sd = endPt(o0, GATE_TOP + 0.06);
      const shg = ctx.createLinearGradient(0, sy(s0.y, cy), 0, sy(sd.y, cy));
      shg.addColorStop(0, "rgba(0,0,0,.55)"); shg.addColorStop(1, "rgba(0,0,0,0)");
      quad([s0, s1, endPt(o1, GATE_TOP + 0.06), sd], cx, cy); ctx.fillStyle = shg; ctx.fill();
      ctx.strokeStyle = "#20262e"; ctx.lineWidth = Math.max(1.5, L * 0.02); ctx.beginPath();
      ctx.moveTo(sx(s0.x, cx), sy(s0.y, cy)); ctx.lineTo(sx(s1.x, cx), sy(s1.y, cy)); ctx.stroke();
      // hinterer Torpfosten (das Boot fährt davor vorbei)
      quad([endPt(o1, ROOF_B), endPt(1, ROOF_B), endPt(1, FOUND), endPt(o1, FOUND)], cx, cy);
      ctx.fillStyle = "#38414d"; ctx.fill();
    }
    // ---------- Bunker unter Wasser: Stirnseite mit Bootseinfahrt, Bewuchs, Lichtkräuseln, Fundament ----------
    // Gezeichnet nach dem Wasser: der Beton liegt hinter Wasser – je tiefer, desto mehr nimmt er das Wasserblau an.
    const BARN = Array.from({ length: 70 }, () => ({ u: R(), y: Math.pow(R(), 2.2) * 0.45, r: 0.5 + R() * 0.9, g: R() }));
    function wetConcrete(d, shade) {                                     // Betonfarbe in Tiefe d (0 = Wasserlinie)
      const k = clamp(0.32 + d * 0.3, 0, 0.9);
      return mixc(mixc([84, 98, 116], [28, 36, 50], shade), waterAt(d), k);
    }
    function underSkin(t, cx, cy, X0, X1, top, bot) {                    // Bewuchs, Seepocken, Lichtkräuseln (in Bildschirmkoordinaten)
      const H0 = bot - top; if (H0 <= 0) return;
      const ag = ctx.createLinearGradient(0, top, 0, top + H0 * 0.55);  // Algenkranz unter der Wasserlinie
      ag.addColorStop(0, "rgba(40,92,78,.32)"); ag.addColorStop(0.4, "rgba(30,72,70,.14)"); ag.addColorStop(1, "rgba(30,60,60,0)");
      ctx.fillStyle = ag; ctx.fillRect(X0, top, X1 - X0, H0 * 0.55);
      for (const b of BARN) {                                            // Seepocken und Muscheln, oben dichter
        const X = lerp(X0, X1, b.u), Y = top + b.y * H0;
        if (X < -5 || X > W + 5) continue;
        const r = Math.max(0.8, b.r * L * 0.018);
        ctx.fillStyle = b.g < 0.5 ? "rgba(150,180,180,.12)" : "rgba(10,20,30,.22)";
        ctx.beginPath(); ctx.arc(X, Y, r, 0, TAU); ctx.fill();
      }
      ctx.globalCompositeOperation = "lighter";                          // Lichtkräuseln von der bewegten Oberfläche
      ctx.lineWidth = Math.max(1, L * 0.012);
      for (let i = 0; i < 9; i++) {
        const yy = top + L * (0.06 + i * 0.075), fade = 1 - i / 9;
        if (yy > bot) break;
        ctx.strokeStyle = `rgba(160,220,255,${0.10 * fade})`; ctx.beginPath();
        for (let X = X0; X <= X1; X += 6) {
          const Y = yy + Math.sin((X / L) * 7 + t * 1.6 + i * 1.9) * L * 0.012 + Math.sin((X / L) * 13 - t * 2.3 + i) * L * 0.006;
          X === X0 ? ctx.moveTo(X, Y) : ctx.lineTo(X, Y);
        }
        ctx.stroke();
      }
      ctx.globalCompositeOperation = "source-over";
    }
    function drawBunkerUnder(t, cx, cy) {
      const wl = sy(0, cy);
      if (wl > H + 5 || sx(XG, cx) < -20 || sx(XG - K_END, cx) > W + 20) return;
      // Unterkante folgt dem Meeresboden: Perspektive der Stirnseite rausrechnen, damit auch die hintere Ecke auf dem Grund steht
      const bottomAt = (u) => YH + (backF(endPt(u, 0).x) + 0.04 - YH) / (1 - 0.24 * u);
      // Stirnseite unter Wasser – perspektivisch wie darüber, nach hinten (u → 1) im Schatten
      ctx.save();
      ctx.beginPath();
      const steps = 12;
      for (let i = 0; i <= steps; i++) { const u = i / steps, p = endPt(u, 0.02); i ? ctx.lineTo(sx(p.x, cx), sy(p.y, cy)) : ctx.moveTo(sx(p.x, cx), sy(p.y, cy)); }
      for (let i = steps; i >= 0; i--) { const u = i / steps, p = endPt(u, bottomAt(u)); ctx.lineTo(sx(p.x, cx), sy(p.y, cy)); }
      ctx.closePath();
      const yTop = wl, yBot = sy(FOUND + 0.1, cy);
      const vg = ctx.createLinearGradient(0, yTop, 0, yBot);
      vg.addColorStop(0, css(wetConcrete(0.05, 0.1))); vg.addColorStop(0.45, css(wetConcrete(0.8, 0.25))); vg.addColorStop(1, css(wetConcrete(1.9, 0.4)));
      ctx.fillStyle = vg; ctx.fill();
      ctx.clip();
      const hx0 = sx(XG, cx), hx1 = sx(XG - K_END, cx);                   // Seitenschatten nach hinten
      const hg = ctx.createLinearGradient(hx0, 0, hx1, 0);
      hg.addColorStop(0, "rgba(0,0,0,0)"); hg.addColorStop(1, "rgba(0,8,20,.45)");
      ctx.fillStyle = hg; ctx.fillRect(Math.min(hx0, hx1), yTop - 2, Math.abs(hx1 - hx0), yBot - yTop + L);
      ctx.strokeStyle = "rgba(0,0,0,.14)"; ctx.lineWidth = 1; ctx.beginPath();   // Schalungsfugen, perspektivisch
      for (let y = 0.11; y < FOUND; y += 0.11) { const a = endPt(0, y), c = endPt(1, y); ctx.moveTo(sx(a.x, cx), sy(a.y, cy)); ctx.lineTo(sx(c.x, cx), sy(c.y, cy)); }
      ctx.stroke();
      // Bootseinfahrt unter Wasser: dunkler Schacht, hinten warmes Hallenlicht, das ins Becken fällt
      const o0 = 0.1, o1 = 0.9, ins = inside(t);
      // Schacht reicht bis zum Grund und verliert sich nach unten im Dunkel (keine Abschlusskante)
      const penPath = () => { ctx.beginPath(); const n = 8;
        for (let i = 0; i <= n; i++) { const u = lerp(o0, o1, i / n), q = endPt(u, 0.02); i ? ctx.lineTo(sx(q.x, cx), sy(q.y, cy)) : ctx.moveTo(sx(q.x, cx), sy(q.y, cy)); }
        for (let i = n; i >= 0; i--) { const u = lerp(o0, o1, i / n), q = endPt(u, bottomAt(u) + 0.02); ctx.lineTo(sx(q.x, cx), sy(q.y, cy)); }
        ctx.closePath(); };
      penPath();
      const pg = ctx.createLinearGradient(0, wl, 0, sy(FOUND + 0.1, cy));
      pg.addColorStop(0, css(mixc([8, 22, 34], [70, 60, 40], ins * 0.55))); pg.addColorStop(0.55, css(mixc([4, 13, 22], [30, 32, 30], ins * 0.4)));
      pg.addColorStop(1, css(mixc(waterAt(FOUND), [0, 0, 0], 0.55)));
      underSkin(t, cx, cy, Math.min(hx0, hx1), Math.max(hx0, hx1), wl, yBot);
      penPath();
      ctx.fillStyle = pg; ctx.fill();
      if (ins > 0) {                                                     // Hallenlicht fällt von oben in die Einfahrt
        ctx.save(); ctx.clip();
        const ig2 = ctx.createLinearGradient(0, wl, 0, wl + L * 0.9);
        ig2.addColorStop(0, `rgba(255,190,110,${0.32 * ins})`); ig2.addColorStop(1, "rgba(255,190,110,0)");
        ctx.globalCompositeOperation = "lighter"; ctx.fillStyle = ig2; ctx.fillRect(Math.min(hx0, hx1) - 2, wl, Math.abs(hx1 - hx0) + 4, L * 0.9);
        ctx.restore();
      }
      ctx.lineWidth = Math.max(1, L * 0.02);                             // nur die Seitenkanten, nach unten ausblendend
      for (const u of [o0, o1]) {
        const a0 = endPt(u, 0.02), a1 = endPt(u, bottomAt(u));
        const eg2 = ctx.createLinearGradient(0, sy(a0.y, cy), 0, sy(a1.y, cy));
        eg2.addColorStop(0, "rgba(0,0,0,.45)"); eg2.addColorStop(1, "rgba(0,0,0,0)");
        ctx.strokeStyle = eg2; ctx.beginPath(); ctx.moveTo(sx(a0.x, cx), sy(a0.y, cy)); ctx.lineTo(sx(a1.x, cx), sy(a1.y, cy)); ctx.stroke();
      }
      // Fundamentsockel auf dem Grund, mit Schlick davor
      const f0 = endPt(0, bottomAt(0) - 0.14), f1 = endPt(1, bottomAt(1) - 0.14 / 0.76);
      ctx.fillStyle = "rgba(0,6,14,.35)"; quad([f0, f1, endPt(1, bottomAt(1) + 0.3), endPt(0, bottomAt(0) + 0.3)], cx, cy); ctx.fill();
      ctx.strokeStyle = "rgba(150,190,210,.12)"; ctx.lineWidth = Math.max(1, L * 0.012); ctx.beginPath();
      ctx.moveTo(sx(f0.x, cx), sy(f0.y, cy)); ctx.lineTo(sx(f1.x, cx), sy(f1.y, cy)); ctx.stroke();
      ctx.restore();
      if (ins > 0) {                                                     // Lichtschein aus der Einfahrt ins Hafenbecken
        const c = endPt(0.5, 0.55), X = sx(c.x, cx), Y = sy(c.y, cy);
        ctx.globalCompositeOperation = "lighter";
        const lg = ctx.createRadialGradient(X, Y, 0, X, Y, L * 1.6);
        lg.addColorStop(0, `rgba(255,190,110,${0.18 * ins})`); lg.addColorStop(0.5, `rgba(255,170,90,${0.06 * ins})`); lg.addColorStop(1, "rgba(255,170,90,0)");
        ctx.fillStyle = lg; ctx.beginPath(); ctx.arc(X, Y, L * 1.6, 0, TAU); ctx.fill();
        ctx.globalCompositeOperation = "source-over";
      }
    }
    // Tordecke und Stirnseite über der Öffnung (decken den Scheinwerfer ab, solange er drinnen ist)
    function gateClip(t, cx, cy) {
      const gb = Math.max(GATE_TOP, gateBottom(t));
      ctx.beginPath();
      ctx.rect(-10, -10, sx(XG - K_END, cx) + 10, H + 20);          // alles links von der Stirnseite
      const pts = [endPt(0.1, gb), endPt(0.1, FOUND), endPt(0.9, FOUND), endPt(0.9, gb)];
      pts.forEach((p, i) => (i ? ctx.lineTo(sx(p.x, cx), sy(p.y, cy)) : ctx.moveTo(sx(p.x, cx), sy(p.y, cy))));
      ctx.closePath();
    }
    // Längswand mit Decke (nach dem Boot gezeichnet: verdeckt es, solange es drinnen liegt)
    function drawBunkerSide(t, cx, cy) {
      const X0s = sx(XG, cx);
      if (X0s > W + 10 || sy(ROOF_T - 0.6, cy) > H) return;
      const X1s = Math.min(W + 10, sx(X_BACK, cx)), top = sy(ROOF_T, cy), bot = sy(FOUND, cy), wl = sy(0, cy);
      // Die Wand steht auf dem Grund: unten folgt sie dem Meeresboden (keine harte Kante im freien Wasser)
      const body = new Path2D(); body.moveTo(X0s, top); body.lineTo(X1s, top);
      let botMax = bot;
      for (let X = X1s; X >= X0s - 6; X -= 6) {
        const Xc = Math.max(X, X0s), Y = sy(backF(cx + (Xc - AX) / L) + 0.04, cy);   // steht auf der Bodenfläche
        botMax = Math.max(botMax, Y); body.lineTo(Xc, Y);
      }
      body.closePath();
      // Sichtbeton: oben vom Mond leicht angestrahlt, nach unten dunkler
      const g = ctx.createLinearGradient(0, top, 0, wl);
      g.addColorStop(0, "#4b5462"); g.addColorStop(1, "#2a313b");
      ctx.fillStyle = g; ctx.fill(body);
      ctx.save();
      ctx.clip(body);
      // Schalungsfugen (Abdrücke der Bretter) und Betonierabschnitte
      ctx.strokeStyle = "rgba(0,0,0,.16)"; ctx.lineWidth = 1; ctx.beginPath();
      for (let y = ROOF_T + 0.11; y < 0; y += 0.11) { const Y = sy(y, cy); ctx.moveTo(X0s, Y); ctx.lineTo(X1s, Y); }
      for (let x = XG + 0.95; sx(x, cx) < X1s; x += 0.95) { const X = sx(x, cx); ctx.moveTo(X, top); ctx.lineTo(X, botMax); }
      ctx.stroke();
      // Regen- und Rostfahnen
      for (const s of STAINS) {
        const X = sx(s.x, cx); if (X < X0s || X > X1s) continue;
        const sg = ctx.createLinearGradient(0, sy(ROOF_B, cy), 0, sy(ROOF_B + s.h, cy));
        const c = s.rust ? "110,60,30" : "0,0,0";
        sg.addColorStop(0, `rgba(${c},${s.a})`); sg.addColorStop(1, `rgba(${c},0)`);
        ctx.fillStyle = sg; ctx.fillRect(X, sy(ROOF_B, cy), Math.max(1, s.w * L), s.h * L);
      }
      // Decke: abgesetzte, dicke Betonplatte mit dem Fangrost (Querbalken) obendrauf
      ctx.fillStyle = "rgba(255,255,255,.05)"; ctx.fillRect(X0s, top, X1s - X0s, sy(ROOF_B, cy) - top);
      ctx.fillStyle = "rgba(0,0,0,.35)"; ctx.fillRect(X0s, sy(ROOF_B, cy), X1s - X0s, Math.max(1.5, L * 0.025));
      // Schießscharten mit warmem Licht
      ctx.globalCompositeOperation = "lighter";
      for (let i = 0; i < 6; i++) {
        const x = XG + 0.75 + i * 0.95, X = sx(x, cx), Y = sy(-0.42, cy);
        if (X > X1s) break;
        const on = (i === 2 || i === 4) ? 0.25 : 0.75 + 0.1 * Math.sin(t * 2 + i);
        ctx.fillStyle = `rgba(255,205,130,${0.75 * on})`; ctx.fillRect(X, Y, L * 0.16, Math.max(1.5, L * 0.035));
        lampLight(X + L * 0.08, Y, L * 0.2, 0.12 * on, true);
      }
      ctx.globalCompositeOperation = "source-over";
      ctx.fillStyle = "#151a21";
      for (let i = 0; i < 6; i++) { const X = sx(XG + 0.75 + i * 0.95, cx); ctx.fillRect(X - 1, sy(-0.42, cy) - 1, L * 0.16 + 2, 1.2); }
      // Beschriftung
      // als fertige Bilder: Text, der bei der Kamerafahrt in Bruchteilen von Pixeln wandert, flackert sonst
      stamp("BUNKER: NAUTILUS", 700, "rgba(242,193,78,.85)", sx(XG + 0.75, cx), sy(-0.62, cy), Math.max(7, L * 0.085));
      stamp("1", 800, "rgba(230,235,240,.22)", sx(XG + 0.2, cx), sy(-0.18, cy), Math.max(10, L * 0.3));
      // Algen und Muscheln an der Wasserlinie, darunter liegt die Wand im Wasser
      const algae = ctx.createLinearGradient(0, wl - L * 0.07, 0, wl + L * 0.35);
      algae.addColorStop(0, "rgba(30,60,40,0)"); algae.addColorStop(0.3, "rgba(32,74,48,.8)"); algae.addColorStop(1, "rgba(20,45,35,.4)");
      ctx.fillStyle = algae; ctx.fillRect(X0s, wl - L * 0.07, X1s - X0s, L * 0.45);
      // unter Wasser: die Wand liegt hinter Wasser – Farbe geht mit der Tiefe in das Wasserblau über
      const uw = ctx.createLinearGradient(0, wl, 0, bot);
      uw.addColorStop(0, css(mixc(waterAt(0.3), [0, 0, 0], 0.25), 0.42)); uw.addColorStop(0.35, css(mixc(waterAt(0.9), [0, 0, 0], 0.25), 0.62));
      uw.addColorStop(1, css(mixc(waterAt(FOUND), [0, 0, 0], 0.3), 0.86));
      ctx.fillStyle = uw; ctx.beginPath(); ctx.moveTo(X0s, botMax);
      for (let X = X0s; X <= X1s; X += 5) ctx.lineTo(X, sy(wave(cx + (X - AX) / L, t), cy));
      ctx.lineTo(X1s, botMax); ctx.closePath(); ctx.fill();
      underSkin(t, cx, cy, X0s, X1s, wl, botMax);
      // Fundamentsockel und Schlick am Fuß der Wand
      const fs = ctx.createLinearGradient(0, botMax - L * 0.3, 0, botMax);
      fs.addColorStop(0, "rgba(0,6,14,0)"); fs.addColorStop(1, "rgba(0,6,14,.45)");
      ctx.fillStyle = fs; ctx.fillRect(X0s, botMax - L * 0.3, X1s - X0s, L * 0.3);
      ctx.restore();
      // Schlickwall am Fuß: Sediment hat sich an der Wand angesammelt – sie steht im Grund, nicht darauf
      {
        const dd = Math.max(0, backF(cx + (X0s - AX) / L));
        const mud = mixc(mixc(rockColor(dd), [96, 124, 140], 0.22 + 0.38 * light(dd)), waterAt(dd), 0.35);
        ctx.fillStyle = css(mud); ctx.beginPath();
        let first = true;
        const XM = Math.min(X0s, sx(XG - K_END, cx)) - 6;                 // auch vor der Stirnseite
        for (let X = XM; X <= X1s + 6; X += 6) { const wx = cx + (X - AX) / L, Y = sy(backF(wx) + 0.04, cy) - L * (0.035 + 0.02 * Math.sin(wx * 5.3)); first ? ctx.moveTo(X, Y) : ctx.lineTo(X, Y); first = false; }
        for (let X = X1s + 6; X >= XM; X -= 6) { const wx = cx + (X - AX) / L; ctx.lineTo(X, sy(backF(wx) + 0.09, cy)); }
        ctx.closePath(); ctx.fill();
      }
      // Wasserlinie an der Wand: Wellen schwappen sichtbar an den Beton
      ctx.strokeStyle = "rgba(200,230,255,.45)"; ctx.lineWidth = 1.2; ctx.beginPath();
      for (let X = X0s; X <= X1s; X += 5) { const Y = sy(wave(cx + (X - AX) / L, t), cy); X === X0s ? ctx.moveTo(X, Y) : ctx.lineTo(X, Y); }
      ctx.stroke();
      // Fender (alte Reifen) und Steigleiter an der Wand
      ctx.fillStyle = "#14171c";
      for (const x of [XG + 0.55, XG + 1.9, XG + 3.3]) {
        const X = sx(x, cx), Y = sy(-0.12 + 0.012 * Math.sin(t * 1.3 + x), cy);
        ctx.beginPath(); ctx.ellipse(X, Y, L * 0.05, L * 0.075, 0, 0, TAU); ctx.fill();
      }
      ctx.strokeStyle = "#5b6370"; ctx.lineWidth = Math.max(1, L * 0.01); ctx.beginPath();
      const lx = sx(XG + 2.6, cx);
      ctx.moveTo(lx, sy(ROOF_T, cy)); ctx.lineTo(lx, sy(0.25, cy)); ctx.moveTo(lx + L * 0.08, sy(ROOF_T, cy)); ctx.lineTo(lx + L * 0.08, sy(0.25, cy));
      for (let y = ROOF_T + 0.08; y < 0.25; y += 0.08) { ctx.moveTo(lx, sy(y, cy)); ctx.lineTo(lx + L * 0.08, sy(y, cy)); }
      ctx.stroke();
      // Fangrost auf der Decke: Reihe von Querbalken (gegen Bomben), dazwischen dunkle Lücken
      const fr0 = sy(ROOF_T - 0.13, cy);
      ctx.fillStyle = "#3f4855"; ctx.fillRect(X0s - L * 0.04, fr0, X1s - X0s + L * 0.04, top - fr0);
      ctx.fillStyle = "#1b2027";
      for (let x = XG + 0.12; sx(x, cx) < X1s; x += 0.3) ctx.fillRect(sx(x, cx), fr0 + 1, L * 0.11, top - fr0 - 1);
      ctx.fillStyle = "rgba(200,215,235,.35)"; ctx.fillRect(X0s - L * 0.04, fr0, X1s - X0s + L * 0.04, Math.max(1, L * 0.01));   // Mondlicht auf der Kante
      // Geländer, Funkmast mit Blinklicht
      ctx.strokeStyle = "rgba(150,160,175,.55)"; ctx.lineWidth = Math.max(1, L * 0.008); ctx.beginPath();
      ctx.moveTo(X0s, fr0 - L * 0.09); ctx.lineTo(X1s, fr0 - L * 0.09);
      for (let x = XG; sx(x, cx) <= X1s; x += 0.2) { const X = sx(x, cx); ctx.moveTo(X, fr0); ctx.lineTo(X, fr0 - L * 0.09); }
      ctx.stroke();
      const mx = sx(XG + 3.1, cx);
      ctx.strokeStyle = "#5b6574"; ctx.lineWidth = Math.max(1, L * 0.012);
      ctx.beginPath(); ctx.moveTo(mx, fr0); ctx.lineTo(mx, fr0 - L * 0.7); ctx.moveTo(mx - L * 0.1, fr0 - L * 0.5); ctx.lineTo(mx + L * 0.1, fr0 - L * 0.5);
      ctx.moveTo(mx - L * 0.06, fr0 - L * 0.3); ctx.lineTo(mx + L * 0.06, fr0 - L * 0.3); ctx.stroke();
      if (Math.sin(t * 4) > 0.2) { ctx.fillStyle = "#ff6b5b"; ctx.beginPath(); ctx.arc(mx, fr0 - L * 0.72, Math.max(1.5, L * 0.018), 0, TAU); ctx.fill(); }
      // Vordere Ecke (Torpfosten): Kante glänzt im Mondlicht
      ctx.fillStyle = "#56616f"; ctx.fillRect(X0s - L * 0.035, fr0, L * 0.05, wl - fr0);
      ctx.fillStyle = "rgba(205,218,235,.45)"; ctx.fillRect(X0s - L * 0.035, fr0, Math.max(1, L * 0.01), wl - fr0);
      // Lampe an der Ecke: Natriumlicht auf das Wasser vor dem Tor
      {
        const LX = X0s - L * 0.1, LY = sy(GATE_TOP - 0.12, cy);
        ctx.strokeStyle = "#2b323b"; ctx.lineWidth = Math.max(1.2, L * 0.014);
        ctx.beginPath(); ctx.moveTo(X0s - L * 0.02, LY); ctx.lineTo(LX, LY); ctx.stroke();
        ctx.globalCompositeOperation = "lighter";
        const cone = ctx.createRadialGradient(LX, LY, 0, LX, LY, L * 1.0);
        cone.addColorStop(0, "rgba(255,196,120,.26)"); cone.addColorStop(1, "rgba(255,196,120,0)");
        ctx.fillStyle = cone; ctx.beginPath(); ctx.moveTo(LX, LY); ctx.arc(LX, LY, L * 1.0, Math.PI * 0.45, Math.PI * 0.9); ctx.closePath(); ctx.fill();
        lampLight(LX, LY + 2, L * 0.16, 0.9, true);
        ctx.globalCompositeOperation = "source-over";
      }
      // Warnlicht (orange, kreisend) über dem Tor, solange das Tor fährt und das Boot ausläuft
      const al = smooth((t - T_ALARM) / 0.3) * (1 - smooth((t - (T_OUT + 0.8)) / 0.8));
      {
        const BX = X0s - L * 0.2, BY = fr0 - L * 0.06;
        ctx.fillStyle = "#2a2f36"; ctx.fillRect(BX - L * 0.03, BY, L * 0.06, L * 0.06);
        ctx.fillStyle = al > 0 ? "#ffb347" : "#6b4a22"; ctx.beginPath(); ctx.arc(BX, BY, L * 0.03, Math.PI, TAU); ctx.fill();
        if (al > 0) {
          const ang = t * 3.2, dir = Math.cos(ang), k = 0.5 + 0.5 * Math.sin(ang);   // langsamer kreisend
          ctx.globalCompositeOperation = "lighter";
          const len = L * (0.6 + 2.4 * Math.abs(dir));
          const bg = ctx.createLinearGradient(BX, 0, BX + dir * len, 0);
          bg.addColorStop(0, `rgba(255,170,60,${(0.22 * k + 0.05) * al})`); bg.addColorStop(1, "rgba(255,170,60,0)");
          ctx.fillStyle = bg; ctx.beginPath(); ctx.moveTo(BX, BY - L * 0.015);
          ctx.lineTo(BX + dir * len, BY - L * 0.2); ctx.lineTo(BX + dir * len, BY + L * 0.17); ctx.closePath(); ctx.fill();
          lampLight(BX, BY - L * 0.015, L * (0.09 + 0.14 * k * k), 0.6 * al, true);
          ctx.globalCompositeOperation = "source-over";
        }
      }
    }
    // Lichtschein aus dem offenen Tor auf dem Wasser davor (und die Spiegelung der Lampen)
    function drawGateSpill(t, cx, cy) {
      const ins = inside(t) * gateOpen(t);
      if (ins <= 0.01 || sx(XG, cx) < -L * 2) return;
      ctx.globalCompositeOperation = "lighter";
      const X = sx(XG - K_END * 0.5, cx), Y = sy(0, cy);
      const g = ctx.createRadialGradient(X, Y, 0, X, Y, L * 1.6);
      g.addColorStop(0, `rgba(255,200,130,${0.22 * ins})`); g.addColorStop(1, "rgba(255,200,130,0)");
      ctx.fillStyle = g; ctx.beginPath(); ctx.ellipse(X, Y, L * 1.6, L * 0.22, 0, 0, TAU); ctx.fill();
      for (let k = 0; k < 9; k++) {                                 // gebrochene Lichtbahn auf den Wellen
        const xx = XG - K_END * 0.5 - k * 0.16, yy = wave(xx, t);
        const w = L * (0.22 - k * 0.018) * (0.8 + 0.2 * Math.sin(t * 2.1 + k * 1.9));
        ctx.fillStyle = `rgba(255,205,140,${0.3 * ins * (1 - k / 9)})`;
        ctx.fillRect(sx(xx, cx) - w / 2, sy(yy, cy) + L * (0.02 + k * 0.012), w, Math.max(1, L * 0.012));
      }
      ctx.globalCompositeOperation = "source-over";
    }

    // Leuchtfeuer an der Hafeneinfahrt (grünes Licht auf einem Pfahl) – steht weiter hinten (Parallaxe, kleiner)
    const BEACON_X = -3.8, BEACON_PAR = 0.6, BEACON_S = 0.7;
    const beaconX = (cx) => AX + (BEACON_X - cx * BEACON_PAR) * L;
    function drawBeacon(t, cx, cy) {
      const X = beaconX(cx), S = L * BEACON_S;
      if (X < -S || X > W + S) return;
      const wl = sy(wave(BEACON_X, t), cy), topY = wl - S * 1.15;
      ctx.fillStyle = "#18202a"; ctx.fillRect(X - S * 0.03, topY, S * 0.06, wl - topY + 2);
      ctx.fillStyle = "#2a7a45"; ctx.fillRect(X - S * 0.05, topY - S * 0.12, S * 0.1, S * 0.12);
      const on = 0.55 + 0.45 * Math.max(0, Math.sin(t * 1.7));
      ctx.globalCompositeOperation = "lighter";
      lampLight(X, topY - S * 0.06, S * 0.3, 0.55 * on, false);
      ctx.fillStyle = `rgba(120,255,160,${on})`; ctx.beginPath(); ctx.arc(X, topY - S * 0.06, Math.max(1.5, S * 0.02), 0, TAU); ctx.fill();
      ctx.globalCompositeOperation = "source-over";
    }
    function drawBeaconGlint(t, cx, cy) {                              // gebrochene Spiegelung auf dem Wasser
      const X = beaconX(cx), S = L * BEACON_S;
      if (X < -S || X > W + S) return;
      const wl = sy(wave(BEACON_X, t), cy), on = 0.55 + 0.45 * Math.max(0, Math.sin(t * 1.7));
      ctx.globalCompositeOperation = "lighter";
      for (let k = 0; k < 7; k++) {
        const yy = wl + S * (0.04 + k * 0.05), w = S * (0.1 - k * 0.01) * (0.85 + 0.15 * Math.sin(t * 1.6 + k * 1.7));
        ctx.fillStyle = `rgba(120,255,160,${0.28 * on * (1 - k / 7)})`; ctx.fillRect(X - w / 2 + Math.sin(t * 1.2 + k) * S * 0.015, yy, w, Math.max(1, S * 0.012));
      }
      ctx.globalCompositeOperation = "source-over";
    }

    // ---------- Felsen in der Tiefe ----------
    function rockColor(d) { return mixc(waterAt(d), [0, 2, 6], 0.55); }
    // Bodenfläche: Der Grund ist keine Schnittkante, sondern eine Fläche, auf die man leicht von oben schaut.
    // Vorne = Schnittlinie floorY, hinten = etwas höher und ruhiger (weiter weg). Bunker und Felsen stehen AUF dieser Fläche.
    const FB = 0.3;
    const backF = (x) => (floorY(x - 0.35) + floorY(x) * 2 + floorY(x + 0.35)) / 4 - FB;
    const hash = (x) => { const v = Math.sin(x * 91.7 + 3.1) * 437.58; return v - Math.floor(v); };
    function drawFar(t, cx, cy, layer) {
      const par = layer.par;
      const yTopScreen = (X) => AY + (farTop(layer, cx * par + (X - AX) / L) - cy * par) * L;
      let minY = H;
      const pts = [];
      for (let X = -10; X <= W + 10; X += 6) { const Y = yTopScreen(X); pts.push(Y); if (Y < minY) minY = Y; }
      if (minY > H + 2) return;
      // Farbe: Wasser in dieser Tiefe, etwas dunkler – ferne Ketten heben sich nur schwach ab (Sichtweite)
      const d0 = cy + (Math.max(0, minY) - AY) / L, d1 = cy + (H - AY) / L;
      const g = ctx.createLinearGradient(0, Math.max(0, minY), 0, H);
      g.addColorStop(0, css(mixc(waterAt(Math.max(0, d0)), [0, 3, 8], layer.dark)));
      g.addColorStop(1, css(mixc(waterAt(Math.max(0, d1)), [0, 2, 6], layer.dark + 0.15)));
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.moveTo(-10, H + 10);
      pts.forEach((Y, i) => ctx.lineTo(-10 + i * 6, Y));
      ctx.lineTo(W + 10, H + 10); ctx.closePath(); ctx.fill();
    }
    function drawFloor(t, cx, cy, lamp) {
      const xs = [], ys = [];
      let minY = H;
      for (let X = -10; X <= W + 10; X += 4) { const wx = cx + (X - AX) / L, Y = sy(floorY(wx), cy); xs.push(X); ys.push(Y); if (Y < minY) minY = Y; }
      if (minY > H + 2) return;
      const camv = [cx, cy];
      const d0 = cy + (Math.max(0, minY) - AY) / L, d1 = cy + (H - AY) / L;
      const g = ctx.createLinearGradient(0, Math.max(0, minY), 0, H);
      g.addColorStop(0, css(rockColor(Math.max(0, d0))));
      g.addColorStop(1, css(mixc(rockColor(Math.max(0, d1)), [0, 0, 0], 0.4)));
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.moveTo(-10, H + 10);
      for (let i = 0; i < xs.length; i++) ctx.lineTo(xs[i], ys[i]);
      ctx.lineTo(W + 10, H + 10); ctx.closePath(); ctx.fill();
      // Sedimentschicht oben auf dem Fels: etwas heller, so bleibt der Hang auch in der Tiefe erkennbar
      ctx.save();
      ctx.beginPath(); ctx.moveTo(-10, H + 10);
      for (let i = 0; i < xs.length; i++) ctx.lineTo(xs[i], ys[i]);
      ctx.lineTo(W + 10, H + 10); ctx.closePath(); ctx.clip();
      ctx.lineJoin = "round"; ctx.lineWidth = L * 0.14;
      ctx.strokeStyle = css(mixc(rockColor(Math.max(0, d0)), [70, 90, 110], 0.22 + 0.2 * light(Math.max(0, d0))), 0.9);
      ctx.beginPath(); for (let i = 0; i < xs.length; i++) (i ? ctx.lineTo(xs[i], ys[i]) : ctx.moveTo(xs[i], ys[i])); ctx.stroke();
      ctx.restore();
      // Bodenfläche zwischen vorderer Kante und hinterer Linie: vom Mond beleuchtet, nach hinten im Wasser verblassend
      for (let i = 0; i + 3 < xs.length; i += 3) {
        const j = i + 3, xa = xs[i], xb = xs[j], wa = cx + (xa - AX) / L, wb = cx + (xb - AX) / L;
        const fa = ys[i], fb = ys[j], ba = sy(backF(wa), cy), bb = sy(backF(wb), cy);
        if (Math.max(fa, fb) < -5 || Math.min(ba, bb) > H + 5) continue;
        const d = Math.max(0, floorY((wa + wb) / 2)), lit = inBeam(lamp, (wa + wb) / 2, floorY((wa + wb) / 2) - 0.1);
        const front = mixc(mixc(rockColor(d), [96, 124, 140], 0.22 + 0.38 * light(d)), [255, 236, 200], lit * 0.3);
        const back = mixc(front, waterAt(Math.max(0, d - FB)), 0.6);
        const bg = ctx.createLinearGradient(0, Math.min(ba, bb), 0, Math.max(fa, fb));
        bg.addColorStop(0, css(back)); bg.addColorStop(1, css(front));
        ctx.fillStyle = bg; ctx.beginPath(); ctx.moveTo(xa, ba); ctx.lineTo(xb, bb); ctx.lineTo(xb + 0.5, fb); ctx.lineTo(xa - 0.5, fa); ctx.closePath(); ctx.fill();
      }
      ctx.save();
      ctx.beginPath(); ctx.moveTo(-10, H + 10);
      for (let i = 0; i < xs.length; i++) ctx.lineTo(xs[i], ys[i]);
      ctx.lineTo(W + 10, H + 10); ctx.closePath(); ctx.clip();
      // Gesteinsschichten, die dem Hang folgen: der Grund bekommt Masse statt einer flachen Fläche
      ctx.lineWidth = Math.max(1, L * 0.02);
      for (let k = 1; k <= 6; k++) {
        const dy = L * (0.16 + k * 0.17 + k * k * 0.015);
        ctx.strokeStyle = k % 2 ? `rgba(0,0,0,${0.16 - k * 0.015})` : `rgba(120,145,170,${0.07 - k * 0.006})`;
        ctx.beginPath();
        for (let i = 0; i < xs.length; i++) { const Y = ys[i] + dy + Math.sin(xs[i] / L * 2.1 + k * 1.7) * L * 0.03; i ? ctx.lineTo(xs[i], Y) : ctx.moveTo(xs[i], Y); }
        ctx.stroke();
      }
      // Lichtkräuseln auf dem flachen Grund (die bewegte Oberfläche bündelt das Mondlicht)
      ctx.globalCompositeOperation = "lighter"; ctx.lineWidth = Math.max(1, L * 0.012);
      for (let i = 2; i < xs.length; i += 2) {
        const wx = cx + (xs[i] - AX) / L, y = floorY(wx), sh = light(y);
        if (sh < 0.25 || wx > XG) continue;
        for (let q = 0; q < 2; q++) {
          const ph = Math.sin(wx * 9 + t * 1.8 + q * 2.4) * Math.sin(wx * 4.3 - t * 1.1 + q);
          if (ph < 0.35) continue;
          const Y = ys[i] + L * (0.05 + q * 0.09);
          ctx.strokeStyle = `rgba(170,225,255,${0.16 * sh * ph})`;
          ctx.beginPath(); ctx.moveTo(xs[i] - L * 0.05, Y); ctx.quadraticCurveTo(xs[i], Y - L * 0.02, xs[i] + L * 0.06, Y + L * 0.005); ctx.stroke();
        }
      }
      ctx.globalCompositeOperation = "source-over";
      ctx.restore();
      // Oberkante: feiner heller Saum, im Scheinwerfer deutlich
      ctx.lineWidth = Math.max(1, L * 0.012);
      for (let i = 1; i < xs.length; i++) {
        const wx = cx + (xs[i] - AX) / L, y = floorY(wx), lit = inBeam(lamp, wx, y - 0.05);
        const a = 0.14 * light(y) + 0.1 + lit * 0.55;
        ctx.strokeStyle = `rgba(150,175,200,${clamp(a, 0, 0.7)})`;
        ctx.beginPath(); ctx.moveTo(xs[i - 1], ys[i - 1]); ctx.lineTo(xs[i], ys[i]); ctx.stroke();
      }
      // Felsbrocken: liegen auf der Bodenfläche (vorne größer, hinten kleiner und dunstiger), halb im Sediment
      const order = ROCKS.map((r) => ({ r, z: hash(r.x) })).sort((a2, b2) => b2.z - a2.z);
      for (const { r, z } of order) {
        const X = sx(r.x, cx); if (X < -L || X > W + L) continue;
        const fy = floorY(r.x), y = lerp(fy, backF(r.x), z * 0.85), Y = sy(y, cy);
        if (Y < -L || Y > H + L) continue;
        const lit = inBeam(lamp, r.x, y - r.h / 2), sc = 1 - z * 0.4;
        const base0 = mixc(fog([38, 48, 60], r.x, y, camv, lit), [255, 236, 200], lit * 0.25);
        const base = mixc(base0, waterAt(Math.max(0, y)), z * 0.45);
        const top = mixc(base, [150, 175, 195], 0.16 + 0.3 * light(y) + lit * 0.25), dark = mixc(base, [0, 0, 0], 0.4);
        const rw = r.w * L * 0.5 * sc, rh = r.h * L * sc * 1.15, sd = hash(r.x + 7) * 6;
        ctx.fillStyle = "rgba(0,4,10,.3)";                                 // Schatten auf der Fläche
        ctx.beginPath(); ctx.ellipse(X + rw * 0.2, Y + rh * 0.05, rw * 1.2, Math.max(1.2, rh * 0.16), 0, 0, TAU); ctx.fill();
        ctx.beginPath();                                                   // unregelmäßiger Umriss
        for (let k = 0; k <= 12; k++) {
          const th = Math.PI + (k / 12) * Math.PI, rr = 1 + 0.16 * Math.sin(th * 3 + sd) + 0.08 * Math.sin(th * 7 + sd * 2);
          const px = X + Math.cos(th) * rw * rr, py = Y + Math.sin(th) * rh * rr * (0.85 + 0.15 * Math.cos(th + sd));
          k ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
        }
        ctx.closePath();
        const rg2 = ctx.createRadialGradient(X - rw * 0.3, Y - rh * 0.8, 0, X, Y - rh * 0.3, Math.max(rw, rh) * 1.25);
        rg2.addColorStop(0, css(top)); rg2.addColorStop(0.55, css(base)); rg2.addColorStop(1, css(dark));
        ctx.fillStyle = rg2; ctx.fill();
        ctx.strokeStyle = css(top, 0.4); ctx.lineWidth = Math.max(1, L * 0.008);
        ctx.beginPath(); ctx.ellipse(X - rw * 0.05, Y, rw * 0.9, rh * 0.92, 0, Math.PI * 1.2, Math.PI * 1.65); ctx.stroke();
        const skirt = mixc(mixc(rockColor(Math.max(0, y)), [96, 124, 140], 0.22 + 0.38 * light(Math.max(0, y))), waterAt(Math.max(0, y)), z * 0.5);
        const sk = ctx.createRadialGradient(X, Y, 0, X, Y, rw * 1.3);            // Sediment umspült den Fuß
        sk.addColorStop(0, css(skirt, 0.95)); sk.addColorStop(0.7, css(skirt, 0.8)); sk.addColorStop(1, css(skirt, 0));
        ctx.fillStyle = sk; ctx.save(); ctx.translate(X, Y); ctx.scale(1, 0.18); ctx.translate(-X, -Y);
        ctx.beginPath(); ctx.arc(X, Y, rw * 1.3, 0, TAU); ctx.fill(); ctx.restore();
      }
      // Auf der Kante: Korallen, Glasschwämme, Seefedern
      ctx.lineCap = "round";
      for (const c of CORAL) {
        const X = sx(c.x, cx), Y = sy(floorY(c.x), cy), h = c.h * L;
        if (X < -L || X > W + L || Y > H + L) continue;
        ctx.strokeStyle = css(fog([170, 80, 110], c.x, floorY(c.x), camv, inBeam(lamp, c.x, floorY(c.x) - 0.1))); ctx.lineWidth = Math.max(1.2, L * 0.018);
        ctx.beginPath(); ctx.moveTo(X, Y); ctx.lineTo(X, Y - h); ctx.moveTo(X, Y - h * 0.45); ctx.lineTo(X - h * 0.35, Y - h * 0.85);
        ctx.moveTo(X, Y - h * 0.6); ctx.lineTo(X + h * 0.32, Y - h * 1.0); ctx.stroke();
      }
      for (const sp of SPONGES) {                                  // Glasschwämme (Vasenform)
        const X = sx(sp.x, cx), y = floorY(sp.x), Y = sy(y, cy), h = sp.h * L, w = sp.w * L;
        if (X < -L || X > W + L || Y > H + L) continue;
        ctx.fillStyle = css(fog([200, 190, 165], sp.x, y - sp.h / 2, camv, inBeam(lamp, sp.x, y - sp.h / 2)));
        ctx.beginPath(); ctx.moveTo(X - w * 0.35, Y); ctx.quadraticCurveTo(X - w * 0.9, Y - h * 0.6, X - w * 0.7, Y - h);
        ctx.lineTo(X + w * 0.7, Y - h); ctx.quadraticCurveTo(X + w * 0.9, Y - h * 0.6, X + w * 0.35, Y); ctx.fill();
      }
      for (const k of PENS) {                                      // Seefedern wiegen sich in der Tiefenströmung
        const X = sx(k.x, cx), y = floorY(k.x), Y = sy(y, cy), h = k.h * L;
        if (X < -L || X > W + L || Y > H + L) continue;
        const col = css(fog([225, 150, 120], k.x, y - k.h / 2, camv, inBeam(lamp, k.x, y - k.h / 2)));
        const sway = Math.sin(t * 0.9 + k.ph) * h * 0.12, tx = X + sway, ty = Y - h;
        ctx.strokeStyle = col; ctx.lineWidth = Math.max(1, L * 0.012);
        ctx.beginPath(); ctx.moveTo(X, Y); ctx.quadraticCurveTo(X + sway * 0.3, Y - h * 0.5, tx, ty); ctx.stroke();
        ctx.lineWidth = Math.max(0.8, L * 0.008);
        ctx.beginPath();
        for (let q = 0.35; q <= 0.95; q += 0.12) {                // gefiederte Seitenäste
          const px = X + sway * q * q, py = Y - h * q, len = h * 0.16 * (1 - q * 0.5);
          ctx.moveTo(px - len, py - len * 0.5); ctx.lineTo(px, py); ctx.lineTo(px + len, py - len * 0.5);
        }
        ctx.stroke();
      }
      ctx.lineCap = "butt";
      // Biolumineszenz: kleine Lichter in den Gräben und in der Tiefe unter der Kante
      ctx.globalCompositeOperation = "lighter";
      for (const p of GLOW) {
        const X = sx(p.x, cx), Y = sy(p.y, cy);
        if (X < -20 || X > W + 20 || Y < -20 || Y > H + 20) continue;
        const k = 0.5 + 0.5 * Math.sin(t * 1.7 + p.p), a = (0.25 + 0.55 * k) * (1 - light(p.y) * 0.8);
        const c = p.c ? "90,240,220" : "140,170,255";
        const r = Math.max(2, L * 0.05);
        const gg = ctx.createRadialGradient(X, Y, 0, X, Y, r);
        gg.addColorStop(0, `rgba(${c},${a})`); gg.addColorStop(1, `rgba(${c},0)`);
        ctx.fillStyle = gg; ctx.fillRect(X - r, Y - r, 2 * r, 2 * r);
      }
      ctx.globalCompositeOperation = "source-over";
    }
    // Anglerfisch in der Tiefe unter der Kante: dunkler Körper, leuchtende Angel
    function drawAngler(t, cx, cy, lamp) {
      if (t < 18) return;
      const x = X_EDGE - 1.2 - 0.06 * (t - 18), y = Y_END + 1.55 + 0.05 * Math.sin(t * 0.8);
      const X = sx(x, cx), Y = sy(y, cy), s = L * 0.32;
      if (X < -s * 2 || X > W + s * 2 || Y < -s * 2 || Y > H + s * 2) return;
      const lit = inBeam(lamp, x, y);
      ctx.fillStyle = css(mixc([8, 14, 22], [120, 110, 95], lit * 0.6));
      ctx.beginPath();
      ctx.ellipse(X, Y, s * 0.5, s * 0.36, 0, 0, TAU); ctx.fill();
      ctx.beginPath(); ctx.moveTo(X + s * 0.42, Y); ctx.lineTo(X + s * 0.8, Y - s * 0.22 + Math.sin(t * 4) * s * 0.05); ctx.lineTo(X + s * 0.8, Y + s * 0.22 + Math.sin(t * 4) * s * 0.05); ctx.fill();
      ctx.strokeStyle = "rgba(230,240,255,.55)"; ctx.lineWidth = 1; ctx.beginPath();   // Zähne
      for (let k = 0; k < 5; k++) { const xx = X - s * 0.45 + k * s * 0.06; ctx.moveTo(xx, Y + s * 0.02); ctx.lineTo(xx + s * 0.02, Y + s * 0.09); }
      ctx.stroke();
      const ax = X - s * 0.62, ay = Y - s * 0.55 + Math.sin(t * 2.2) * s * 0.06;
      ctx.strokeStyle = "rgba(60,80,100,.9)"; ctx.beginPath(); ctx.moveTo(X - s * 0.2, Y - s * 0.3); ctx.quadraticCurveTo(X - s * 0.3, Y - s * 0.75, ax, ay); ctx.stroke();
      ctx.globalCompositeOperation = "lighter";
      const k = 0.7 + 0.3 * Math.sin(t * 3.1);
      lampLight(ax, ay, s * 0.55, 0.55 * k, false);
      ctx.fillStyle = `rgba(200,255,240,${k})`; ctx.beginPath(); ctx.arc(ax, ay, Math.max(1.5, s * 0.05), 0, TAU); ctx.fill();
      ctx.globalCompositeOperation = "source-over";
    }

    function render(t) {
      if (window.innerWidth !== W || window.innerHeight !== H) resize();   // Leisten ein/aus, Drehen
      L = LB * zoom(t);
      advance(t);
      const [cx, cy] = camAt(t);
      const b = boatAt(t);
      const lamp = lampOf(b);
      const depthOfBoat = Math.max(0, b.y);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const surfY = sy(0, cy);
      const dAt = (screenY) => cy + (screenY - AY) / L;
      // Himmel
      if (surfY > -L * 0.3) {
        const sk = ctx.createLinearGradient(0, 0, 0, Math.max(1, surfY));
        sk.addColorStop(0, "#030916"); sk.addColorStop(0.55, "#0a1d3c"); sk.addColorStop(0.88, "#16355f"); sk.addColorStop(1, "#24497a");
        ctx.fillStyle = sk; ctx.fillRect(0, 0, W, surfY + L * 0.3);    // bis unter die tiefsten Wellentäler
        for (const s of STARS) {
          const y = surfY - (1 - s.y) * Math.max(surfY, H * 0.3);
          if (y > surfY - 6) continue;
          ctx.fillStyle = `rgba(220,232,255,${0.35 + 0.45 * (0.5 + 0.5 * Math.sin(t * 2 + s.p))})`;
          ctx.fillRect(((s.x * W * 1.6 - cx * 6) % (W * 1.6) + W * 1.6) % (W * 1.6) - W * 0.3, y, s.r, s.r);
        }
      }
      // Mond (links über der Hafeneinfahrt) – seine Spiegelung kommt nach dem Wasser
      const mx = W * 0.27 - cx * 3, my = surfY - Math.max(80, surfY * 0.62);
      const ma = clamp((my - 45) / 45, 0, 1);              // verschwindet, bevor er die Anzeigen oben streift
      if (surfY > 0 && ma > 0) {
        const mg = ctx.createRadialGradient(mx, my, 0, mx, my, 80);
        mg.addColorStop(0, `rgba(253,243,200,${0.35 * ma})`); mg.addColorStop(1, "rgba(253,243,200,0)");
        ctx.fillStyle = mg; ctx.fillRect(mx - 80, my - 80, 160, 160);
        const halo = ctx.createRadialGradient(mx, my, 12, mx, my, 150);            // weiter, schwacher Hof
        halo.addColorStop(0, `rgba(190,210,240,${0.16 * ma})`); halo.addColorStop(1, "rgba(190,210,240,0)");
        ctx.fillStyle = halo; ctx.fillRect(mx - 150, my - 150, 300, 300);
        const disc = ctx.createRadialGradient(mx - 4, my - 4, 2, mx, my, 13);      // zum Rand dunkler: wirkt wie eine Kugel
        disc.addColorStop(0, `rgba(255,251,232,${ma})`); disc.addColorStop(0.75, `rgba(246,236,200,${ma})`); disc.addColorStop(1, `rgba(214,204,168,${ma})`);
        ctx.fillStyle = disc; ctx.beginPath(); ctx.arc(mx, my, 13, 0, TAU); ctx.fill();
        for (const [dx, dy, r, a] of [[-4, -3, 3.4, 0.28], [4, 4, 2.6, 0.24], [3, -5, 1.8, 0.18], [-5, 5, 1.6, 0.16], [6, -1, 1.2, 0.14]]) {
          const mg2 = ctx.createRadialGradient(mx + dx, my + dy, 0, mx + dx, my + dy, r);   // weiche Mondflecken
          mg2.addColorStop(0, `rgba(170,160,130,${a * ma})`); mg2.addColorStop(1, "rgba(170,160,130,0)");
          ctx.fillStyle = mg2; ctx.beginPath(); ctx.arc(mx + dx, my + dy, r, 0, TAU); ctx.fill();
        }
      }
      // Horizont: Dunst, Wolken im Mondlicht, ferne Küste mit Leuchtturm
      if (surfY > 0) {
        const glow = ctx.createLinearGradient(0, surfY - L * 1.4, 0, surfY);   // Dunst am Horizont im Mondlicht
        glow.addColorStop(0, "rgba(120,150,200,0)"); glow.addColorStop(1, "rgba(120,150,200,.10)");
        ctx.fillStyle = glow; ctx.fillRect(0, surfY - L * 1.4, W, L * 1.4);
        const par = 0.22;
        for (const cl of CLOUDS) {
          const X = ((cl.x * W * 1.8 - cx * par * L * 0.5 + t * cl.v * 8) % (W * 1.8) + W * 1.8) % (W * 1.8) - W * 0.4;
          const Y = surfY - (0.45 + cl.y) * Math.max(surfY, H * 0.3);
          if (Y < -60) continue;
          const g = ctx.createRadialGradient(X, Y, 0, X, Y, cl.w * W * 0.5);
          g.addColorStop(0, `rgba(120,140,175,${cl.a})`); g.addColorStop(1, "rgba(120,140,175,0)");
          ctx.save(); ctx.translate(X, Y); ctx.scale(1, 0.22); ctx.translate(-X, -Y);
          ctx.fillStyle = g; ctx.beginPath(); ctx.arc(X, Y, cl.w * W * 0.5, 0, TAU); ctx.fill(); ctx.restore();
        }
        for (const st of STREAKS) {                                        // weiche Wolkenschleier aus vielen Tupfen, zum Mond hin heller
          const X = ((st.x * W * 1.8 - cx * 0.18 * L * 0.5 + t * st.v * 6) % (W * 1.8) + W * 1.8) % (W * 1.8) - W * 0.4;
          const Y = surfY - (0.35 + st.y) * Math.max(surfY, H * 0.3), w = st.w * W, h = Math.max(4, st.h * H);
          if (Y < -60 || Y > surfY - 10) continue;
          const lit = clamp(1 - Math.hypot(X - mx, Y - my) / (W * 0.6), 0.15, 1);
          const puffs = st.n * 4;
          for (let i = 0; i < puffs; i++) {
            const f = i / (puffs - 1) - 0.5, px = X + f * w, py = Y + Math.sin(i * 1.7 + st.x * 11) * h * 0.5;
            const r = h * (1.6 + 0.9 * Math.sin(i * 2.3 + st.y * 7)) * (1 - Math.abs(f) * 0.9);
            if (r <= 0) continue;
            const cg = ctx.createRadialGradient(px, py - r * 0.35, 0, px, py, r);
            cg.addColorStop(0, `rgba(${Math.round(lerp(60, 175, lit))},${Math.round(lerp(80, 192, lit))},${Math.round(lerp(115, 225, lit))},${st.a * 0.55})`);
            cg.addColorStop(1, "rgba(40,60,95,0)");
            ctx.fillStyle = cg; ctx.save(); ctx.translate(px, py); ctx.scale(2.4, 1); ctx.translate(-px, -py);
            ctx.beginPath(); ctx.arc(px, py, r, 0, TAU); ctx.fill(); ctx.restore();
          }
        }
        {                                                                    // ferne Bergkette im Dunst (hinter der Landzunge)
          const off2 = -cx * L * 0.025, base = surfY + 2;
          const fg = ctx.createLinearGradient(0, surfY - L * 0.55, 0, surfY);
          fg.addColorStop(0, "#0e1f3b"); fg.addColorStop(0.7, "#152b4c"); fg.addColorStop(1, "#2a4a74");
          ctx.fillStyle = fg; ctx.beginPath(); ctx.moveTo(-10, base);
          for (let i = 0; i <= 80; i++) { const u = i / 80; ctx.lineTo(-10 + u * (W + 20) + off2, surfY - farH(u + cx * 0.003) * L * 0.62); }
          ctx.lineTo(W + 10, base); ctx.closePath(); ctx.fill();
          const hz = ctx.createLinearGradient(0, surfY - L * 0.3, 0, surfY);   // Dunst zwischen Bergen und Küste
          hz.addColorStop(0, "rgba(110,140,185,0)"); hz.addColorStop(1, "rgba(110,140,185,.20)");
          ctx.fillStyle = hz; ctx.fillRect(0, surfY - L * 0.3, W, L * 0.3);
        }
        // Ferne Küste (dunkle Landzunge) mit Leuchtturm, dessen Strahl langsam kreist
        {
          const off = -cx * L * 0.06, base = surfY + L * 0.25;
          ctx.fillStyle = "#0a1322";
          ctx.beginPath(); ctx.moveTo(-10, base); ctx.lineTo(-10, surfY - COAST[0][1] * L * 0.45);
          for (const [u, h] of COAST) ctx.lineTo(W * u + off, surfY - h * L * 0.45);   // Höhe ab Wasserlinie, unten bis unter die Wellentäler
          ctx.lineTo(W + 10, base); ctx.closePath(); ctx.fill();
          ctx.globalCompositeOperation = "lighter";                          // kleiner Ort am Ufer: warme Fenster, ein paar Straßenlampen
          for (const tl of TOWN) {
            const X = W * tl.u + off, Y = surfY - coastH(tl.u) * L * 0.45 * tl.f - 2;
            const on = tl.tw ? 0.55 + 0.45 * Math.sin(t * 1.7 + tl.ph) : 1;
            const c = tl.warm ? "255,206,140" : "205,225,255", r = Math.max(1.3, tl.s * L * 0.011);
            ctx.fillStyle = `rgba(${c},${0.85 * on})`; ctx.fillRect(X - r / 2, Y - r / 2, r, r);
            const tg = ctx.createRadialGradient(X, Y, 0, X, Y, r * 5);
            tg.addColorStop(0, `rgba(${c},${0.22 * on})`); tg.addColorStop(1, `rgba(${c},0)`);
            ctx.fillStyle = tg; ctx.fillRect(X - r * 5, Y - r * 5, r * 10, r * 10);
          }
          ctx.globalCompositeOperation = "source-over";
          const lx = W * 0.07 + off, foot = surfY - 0.5 * L * 0.45, ly = foot - L * 0.36, tw0 = L * 0.05, tw1 = L * 0.032;
          ctx.fillStyle = "#283447";
          ctx.beginPath(); ctx.moveTo(lx - tw0, foot + 2); ctx.lineTo(lx - tw1, ly); ctx.lineTo(lx + tw1, ly); ctx.lineTo(lx + tw0, foot + 2); ctx.closePath(); ctx.fill();
          ctx.fillStyle = "rgba(150,70,70,.55)";
          for (const f of [0.3, 0.62]) { const yy = lerp(foot, ly, f), w = lerp(tw0, tw1, f); ctx.fillRect(lx - w, yy - L * 0.025, w * 2, L * 0.05); }
          ctx.fillStyle = "#1a2230"; ctx.fillRect(lx - tw1 * 1.5, ly - L * 0.012, tw1 * 3, L * 0.012);     // Galerie
          ctx.fillStyle = "#c9d3e0"; ctx.fillRect(lx - tw1 * 0.9, ly - L * 0.06, tw1 * 1.8, L * 0.048);    // Laterne
          const ang = t * 0.55, dir = Math.cos(ang), len = L * 7 * Math.abs(dir) + L * 0.4, k = 0.5 + 0.5 * Math.sin(ang);   // ruhiger Umlauf
          ctx.globalCompositeOperation = "lighter";
          const bg = ctx.createLinearGradient(lx, 0, lx + dir * len, 0);
          bg.addColorStop(0, `rgba(255,240,200,${0.14 * k + 0.035})`); bg.addColorStop(1, "rgba(255,240,200,0)");
          ctx.fillStyle = bg; ctx.beginPath(); ctx.moveTo(lx, ly - L * 0.03);
          ctx.lineTo(lx + dir * len, ly - L * 0.03 - L * 0.22); ctx.lineTo(lx + dir * len, ly - L * 0.03 + L * 0.22); ctx.closePath(); ctx.fill();
          lampLight(lx, ly - L * 0.03, L * (0.11 + 0.17 * k * k), 0.62, true);
          ctx.globalCompositeOperation = "source-over";
        }
        const mist = ctx.createLinearGradient(0, surfY - L * 0.35, 0, surfY + 2);  // Dunst über dem Wasser
        mist.addColorStop(0, "rgba(120,145,180,0)"); mist.addColorStop(1, "rgba(120,145,180,.16)");
        ctx.fillStyle = mist; ctx.fillRect(0, surfY - L * 0.35, W, L * 0.35 + 2);
      }
      if (surfY > -L * 1.5) drawBeacon(t, cx, cy);
      drawBunkerEnd(t, cx, cy);
      // Wasser – Farbe je Bildzeile aus der echten Tiefe
      const top = Math.max(0, sy(-0.2, cy));
      if (top < H) {
        const wg = ctx.createLinearGradient(0, top, 0, H);
        // Farbstützpunkte an festen Tiefen (alle 0,4 Einheiten) – so wandern die Farben mit dem Wasser statt mit dem Bildschirm
        const d0 = dAt(top), d1 = dAt(H), span = d1 - d0;
        wg.addColorStop(0, css(waterAt(d0)));
        for (let d = Math.ceil(d0 / 0.4) * 0.4; d < d1; d += 0.4) wg.addColorStop(clamp((d - d0) / span, 0, 1), css(waterAt(d)));
        wg.addColorStop(1, css(waterAt(d1)));
        ctx.fillStyle = wg;
        if (surfY > -L * 0.3) {                                  // Oberkante = echte Wellenlinie: Wellen sind Wasser, nicht nur ein Strich
          ctx.beginPath(); ctx.moveTo(-10, H + 10);
          for (let X = -10; X < W + 10; X += 4) ctx.lineTo(X, sy(wave(cx + (X - AX) / L, t), cy));
          ctx.lineTo(W + 10, sy(wave(cx + (W + 10 - AX) / L, t), cy)); ctx.lineTo(W + 10, H + 10); ctx.closePath(); ctx.fill();
        } else ctx.fillRect(0, top, W, H - top);
      }
      drawBunkerUnder(t, cx, cy);
      // Ortslichter spiegeln sich als zitternde Streifen im Wasser
      if (surfY > 0 && surfY < H) {
        const off = -cx * L * 0.06;
        ctx.globalCompositeOperation = "lighter";
        for (const tl of TOWN) {
          if (tl.f > 0.35) continue;                                         // nur die Lichter nah am Ufer
          const X = W * tl.u + off, c = tl.warm ? "255,200,130" : "200,222,255";
          for (let k = 0; k < 6; k++) {
            const yy = surfY + 2 + k * L * 0.03, w = Math.max(1, L * 0.02 * (1 - k / 7)), dx = Math.sin(t * 2.3 + k * 1.7 + tl.ph) * L * 0.012;
            ctx.fillStyle = `rgba(${c},${0.18 * (1 - k / 6)})`; ctx.fillRect(X - w / 2 + dx, yy, w, Math.max(1, L * 0.012));
          }
        }
        ctx.globalCompositeOperation = "source-over";
      }
      // Mondglitzern auf den Wellen
      if (surfY > 0 && surfY < H && ma > 0) {
        ctx.globalCompositeOperation = "lighter";
        for (let k = 0; k < 14; k++) {
          const yy = surfY + L * (0.03 + k * 0.045 * (1 + k * 0.08)), w = L * (0.42 - k * 0.022) * (0.7 + 0.3 * Math.sin(t * 1.9 + k * 2.3));
          if (yy > H) break;
          const xx = mx + Math.sin(t * 1.1 + k * 1.3) * L * 0.04;
          ctx.fillStyle = `rgba(253,243,200,${0.16 * ma * (1 - k / 14)})`;
          ctx.fillRect(xx - w / 2, yy, w, Math.max(1, L * 0.012));
        }
        ctx.globalCompositeOperation = "source-over";
      }
      // Lichtstrahlen von oben (Mondlicht), nur nahe der Oberfläche
      if (surfY > -L * 4) {
        ctx.globalCompositeOperation = "lighter";
        // Jeder Strahl hat einen festen Platz in der Welt (Nummer k) und wandert nur langsam hin und her.
        const k0 = Math.floor((cx - (AX / L) - 3) / 0.9), k1 = Math.ceil((cx + (W - AX) / L + 3) / 0.9);
        const rg = ctx.createLinearGradient(0, surfY, 0, surfY + L * 3.2);
        rg.addColorStop(0, "rgba(200,230,255,1)"); rg.addColorStop(1, "rgba(200,230,255,0)");
        ctx.fillStyle = rg;
        for (let k = k0; k <= k1; k++) {
          const wx = k * 0.9 + 0.3 * Math.sin(t * 0.5 + k * 1.7);
          if (wx > XG + 0.3) continue;                                    // unter dem Bunker kein Mondlicht
          const x0 = sx(wx, cx), x1 = sx(wx - 0.9, cx);
          if (Math.max(x0, x1) + L < 0 || Math.min(x0, x1) - L > W) continue;
          ctx.globalAlpha = 0.07 + 0.025 * Math.sin(t * 0.35 + k * 2.3);   // sanftes An- und Abschwellen
          ctx.beginPath(); ctx.moveTo(x0 - L * 0.06, surfY); ctx.lineTo(x0 + L * 0.06, surfY);
          ctx.lineTo(x1 + L * 0.25, surfY + L * 3.2); ctx.lineTo(x1 - L * 0.05, surfY + L * 3.2); ctx.fill();
        }
        ctx.globalAlpha = 1;
        ctx.globalCompositeOperation = "source-over";
      }
      drawBeaconGlint(t, cx, cy);
      drawGateSpill(t, cx, cy);
      // Ferne Felsketten mit Gräben (Parallaxe)
      const farA = smooth((cy - 0.6) / 2.2);                               // im flachen Hafen noch keine fernen Felsketten
      if (farA > 0) { ctx.globalAlpha = farA; for (let i = FAR.length - 1; i >= 0; i--) drawFar(t, cx, cy, FAR[i]); ctx.globalAlpha = 1; }
      // Ferne Ebene: Wal (langsamer = weiter weg), unscharf durch weiche Farben
      {
        const par = 0.45, wt = clamp((t - 13.0) / 9, 0, 1);
        const wx = END.x * par + 2.2 - wt * 2.4, wy = 3.0 + wt * 0.6;
        const px = AX + (wx - cx * par) * L, py = AY + (wy - cy * par) * L, s = L * 1.6;
        if (px > -s * 2 && px < W + s * 2 && py > -s && py < H + s) {
          const dc = waterAt(dAt(py)), body = mixc(dc, [24, 66, 108], 0.4 * (0.4 + 0.6 * light(dAt(py))));
          ctx.fillStyle = css(body, 0.6);
          ctx.beginPath();
          ctx.moveTo(px, py); ctx.bezierCurveTo(px + s * 0.15, py - s * 0.16, px + s * 0.75, py - s * 0.2, px + s * 1.05, py - s * 0.02);
          const fl = Math.sin(t * 1.6) * s * 0.07;
          ctx.lineTo(px + s * 1.3, py - s * 0.12 + fl); ctx.lineTo(px + s * 1.22, py + s * 0.02); ctx.lineTo(px + s * 1.32, py + s * 0.14 + fl);
          ctx.lineTo(px + s * 1.02, py + s * 0.06);
          ctx.bezierCurveTo(px + s * 0.7, py + s * 0.2, px + s * 0.15, py + s * 0.16, px, py);
          ctx.fill();
        }
      }
      // Meeresschnee (mittlere Ebene): Feld wandert mit der Kamera, sinkt langsam; im Scheinwerfer hell
      const spanX = W / (LB * 0.5) + 2, spanY = H / (LB * 0.5) + 2;   // fest (größter Bildausschnitt) → Teilchen springen beim Zoomen nicht
      for (const p of SNOW) {
        const ox = cx - spanX / 2, oy = cy - spanY / 2;
        const wx = ox + (((p.x * spanX / 14 + 0.05 * t - ox) % spanX) + spanX) % spanX;
        const wy = oy + (((p.y * spanY / 14 + 0.06 * t - oy) % spanY) + spanY) % spanY;
        if (wy < wave(wx, t) + 0.02 || isLand(wx, wy) || (wx > XG && wy < FOUND)) continue;
        const lit = inBeam(lamp, wx, wy);
        const a = p.a * (0.25 + 0.5 * light(wy)) + lit * 0.9;
        ctx.fillStyle = `rgba(210,232,255,${clamp(a, 0, 1)})`;
        const r = Math.max(0.6, p.r * L) * (1 + lit * 0.6);
        ctx.fillRect(sx(wx, cx) - r / 2, sy(wy, cy) - r / 2, r, r);
      }
      // Quallen: pulsieren und kommen dadurch voran; leuchten in der Tiefe
      for (const j of JELLIES) {
        const cyc = t * 0.75 + j.ph, n = Math.floor(cyc), f = cyc - n;
        const push = f < 0.3 ? smooth(f / 0.3) : 1;           // Zusammenziehen → Schub, dann Gleiten
        const y = j.y - 0.14 * (n + push) + 0.06 * t;
        const x = j.x + Math.sin(cyc * 0.7) * 0.05;
        const X = sx(x, cx), Y = sy(y, cy), s = j.s * L;
        if (X < -s * 2 || X > W + s * 2 || Y < -s * 3 || Y > H + s * 3 || y < 0.2) continue;
        const squeeze = f < 0.3 ? 1 - 0.22 * Math.sin(f / 0.3 * Math.PI) : 1;
        const glow = 1 - light(y);
        ctx.globalCompositeOperation = "lighter";
        const hg = ctx.createRadialGradient(X, Y, 0, X, Y, s * 1.6);
        hg.addColorStop(0, `rgba(200,160,255,${0.25 * glow})`); hg.addColorStop(1, "rgba(200,160,255,0)");
        ctx.fillStyle = hg; ctx.beginPath(); ctx.arc(X, Y, s * 1.6, 0, TAU); ctx.fill();
        ctx.globalCompositeOperation = "source-over";
        ctx.fillStyle = `rgba(205,170,255,${0.55 + 0.25 * glow})`;
        ctx.beginPath(); ctx.ellipse(X, Y, s * 0.55 * squeeze, s * 0.42 / squeeze, 0, Math.PI, TAU); ctx.closePath(); ctx.fill();
        ctx.strokeStyle = `rgba(205,170,255,${0.45})`; ctx.lineWidth = Math.max(0.8, s * 0.05);
        for (let k = -1.5; k <= 1.5; k++) {
          ctx.beginPath(); ctx.moveTo(X + k * s * 0.22 * squeeze, Y);
          for (let q = 1; q <= 4; q++) ctx.lineTo(X + k * s * 0.2 + Math.sin(t * 3 + q + k) * s * 0.08, Y + q * s * 0.32 * (2 - push * 0.6));
          ctx.stroke();
        }
      }
      // Fische
      for (const sc of SCHOOLS) {
        const scx = sc.cx0 - 0.22 * (t - sc.t0 + 6), scy = sc.cy0 + Math.sin(t * 0.4) * 0.05;
        for (const f of sc.fish) {
          const x = scx + f.ox + f.dx, y = scy + f.oy + f.dy;
          if (y < 0.15 || isLand(x, y)) continue;
          const X = sx(x, cx), Y = sy(y, cy), s = f.s * L;
          if (X < -s * 2 || X > W + s * 2 || Y < -s * 2 || Y > H + s * 2) continue;
          const vx = -0.22 + f.vx, vy = f.vy, ang = Math.atan2(vy, vx);
          const lit = inBeam(lamp, x, y);
          const col = mixc(fog(sc.color, x, y, [cx, cy], lit), [255, 240, 200], lit * 0.6);
          ctx.save(); ctx.translate(X, Y); ctx.rotate(ang + Math.PI);
          const wig = Math.sin(t * 10 + f.ph) * 0.25;
          ctx.fillStyle = css(col, 0.9);
          ctx.beginPath(); ctx.ellipse(0, 0, s * 0.5, s * 0.18, 0, 0, TAU); ctx.fill();
          ctx.beginPath(); ctx.moveTo(s * 0.42, 0); ctx.lineTo(s * 0.72, -s * 0.18 + wig * s * 0.2); ctx.lineTo(s * 0.72, s * 0.18 + wig * s * 0.2); ctx.fill();
          ctx.restore();
        }
      }
      drawAngler(t, cx, cy, lamp);
      // Meeresboden: Hafenbecken, Hang mit Gräben, Kante über dem Tiefseegraben
      drawFloor(t, cx, cy, lamp);
      // Scheinwerfer: Lichtkegel streut im Wasser (in der Tiefe deutlicher), Lichtfleck am Grund
      const beamOn = smooth((t - T_LAMP) / 0.8);
      if (beamOn > 0) {
        const strength = beamOn * (0.3 + 0.7 * (1 - light(depthOfBoat)));
        const LX = sx(lamp.x, cx), LY = sy(lamp.y, cy), len = L * 4.2, ang = Math.atan2(lamp.dy, lamp.dx), spread = 0.3;
        ctx.save();
        ctx.beginPath(); ctx.moveTo(-10, -10); ctx.lineTo(W + 10, -10);           // nur oberhalb des Grundes
        for (let X = W + 10; X >= -10; X -= 6) ctx.lineTo(X, sy(floorY(cx + (X - AX) / L), cy));
        ctx.closePath(); ctx.clip();
        if (lamp.x > XG - K_END - 0.05) { gateClip(t, cx, cy); ctx.clip(); }    // noch im Bunker: Licht nur durchs offene Tor
        ctx.globalCompositeOperation = "lighter";
        for (const [sp, a] of [[spread * 1.25, 0.1], [spread * 0.85, 0.16], [spread * 0.5, 0.22], [spread * 0.22, 0.2]]) {
          const bg = ctx.createRadialGradient(LX, LY, 0, LX, LY, len);
          bg.addColorStop(0, `rgba(255,244,205,${a * strength})`); bg.addColorStop(0.45, `rgba(255,244,205,${a * 0.35 * strength})`);
          bg.addColorStop(1, "rgba(255,244,205,0)");
          ctx.fillStyle = bg; ctx.beginPath(); ctx.moveTo(LX, LY); ctx.arc(LX, LY, len, ang - sp, ang + sp); ctx.closePath(); ctx.fill();
        }
        const hot = ctx.createRadialGradient(LX, LY, 0, LX, LY, L * 0.18);     // Glühen am Scheinwerfer
        hot.addColorStop(0, `rgba(255,250,225,${0.9 * beamOn})`); hot.addColorStop(1, "rgba(255,250,225,0)");
        ctx.fillStyle = hot; ctx.beginPath(); ctx.arc(LX, LY, L * 0.18, 0, TAU); ctx.fill();
        ctx.restore();
        ctx.globalCompositeOperation = "lighter";
        // Lichtfleck auf dem Grund: wo trifft die Kegelmitte auf?
        for (let d = 0.3; d < 4.2; d += 0.05) {
          let px = lamp.x + lamp.dx * d, py = lamp.y + lamp.dy * d;
          if (py >= floorY(px)) {
            let lo = d - 0.05, hi = d;                                     // Treffpunkt fein eingrenzen → Fleck gleitet statt zu hüpfen
            for (let it = 0; it < 12; it++) { const m = (lo + hi) / 2; (lamp.y + lamp.dy * m >= floorY(lamp.x + lamp.dx * m)) ? hi = m : lo = m; }
            d = hi; px = lamp.x + lamp.dx * d; py = lamp.y + lamp.dy * d;
            if (px > XG - 0.1 && py < FOUND) break;                        // im Bunker (verdeckt)
            const X = sx(px, cx), Y = sy(floorY(px), cy), r = L * (0.4 + d * 0.22), a = strength * (1 - d / 4.2) * 0.6;
            const fg = ctx.createRadialGradient(X, Y, 0, X, Y, r);
            fg.addColorStop(0, `rgba(255,236,190,${a})`); fg.addColorStop(1, "rgba(255,236,190,0)");
            ctx.fillStyle = fg; ctx.beginPath(); ctx.ellipse(X, Y, r, r * 0.35, 0, 0, TAU); ctx.fill();
            break;
          }
        }
        ctx.globalCompositeOperation = "source-over";
      }
      // Blasen
      ctx.lineWidth = 1;
      for (const p of bubbles) {
        const X = sx(p.x, cx), Y = sy(p.y, cy), r = Math.max(1, p.r * L);
        if (X < -r || X > W + r || Y < -r || Y > H + r) continue;
        const lit = inBeam(lamp, p.x, p.y);
        const fade = clamp(p.life / 0.6, 0, 1);
        ctx.strokeStyle = `rgba(214,236,255,${(0.5 + lit * 0.4) * fade})`;
        ctx.beginPath(); ctx.arc(X, Y, r, 0, TAU); ctx.stroke();
        ctx.fillStyle = `rgba(255,255,255,${0.45 * fade})`; ctx.fillRect(X - r * 0.45, Y - r * 0.45, Math.max(1, r * 0.35), Math.max(1, r * 0.35));
      }
      // Nautilus
      drawBoat(t, b, depthOfBoat);
      // Wasserschleier über dem eingetauchten Teil (nur nahe der Oberfläche)
      if (surfY > -L * 0.8 && surfY < H) {
        const surfAt = (X) => sy(wave(cx + (X - AX) / L, t), cy);
        ctx.beginPath(); ctx.moveTo(-10, H);
        for (let X = -10; X <= W + 10; X += 4) ctx.lineTo(X, surfAt(X));
        ctx.lineTo(W + 10, H); ctx.closePath();
        const vg = ctx.createLinearGradient(0, surfY - L * 0.1, 0, surfY + L * 0.6);
        vg.addColorStop(0, "rgba(46,128,200,.5)"); vg.addColorStop(1, "rgba(24,86,152,0)");
        ctx.fillStyle = vg; ctx.fill();
        // Unterseite der Oberfläche: hell flimmernd (von unten gesehen)
        ctx.beginPath();
        for (let X = -10; X <= W + 10; X += 4) { const Y = surfAt(X); X === -10 ? ctx.moveTo(X, Y) : ctx.lineTo(X, Y); }
        const vis = clamp(1 - (cy - 0.4) / 2.2, 0.08, 1);
        ctx.strokeStyle = `rgba(200,230,255,${0.85 * vis})`; ctx.lineWidth = 1.6; ctx.stroke();
        ctx.strokeStyle = `rgba(200,230,255,${0.18 * vis})`; ctx.lineWidth = 6; ctx.stroke();
      }
      // Gischt der Tauchtanks und Schaum an der Oberfläche
      // Tropfen als kurze Striche in Flugrichtung (Bewegungsunschärfe) – wirkt wie echte Gischt statt wie Kugeln
      ctx.lineCap = "round";
      for (let ab = 0; ab < 4; ab++) {                                  // 4 Deckkraft- × 3 Dickenstufen
        for (let wb = 0; wb < 3; wb++) {
          ctx.beginPath(); let any = false;
          for (const p of spray) {
            if (Math.min(3, Math.floor(clamp(p.life, 0, 0.999) * 4)) !== ab || (p.r < 0.007 ? 0 : p.r < 0.011 ? 1 : 2) !== wb) continue;
            const X = sx(p.x, cx), Y = sy(p.y, cy), k = 0.018 * L;
            if (X < -20 || X > W + 20 || Y < -20 || Y > H + 20) continue;
            ctx.moveTo(X, Y); ctx.lineTo(X - p.vx * k, Y - p.vy * k + 0.01); any = true;
          }
          if (!any) continue;
          ctx.strokeStyle = `rgba(236,246,255,${0.25 + ab * 0.2})`;
          ctx.lineWidth = Math.max(1.1, L * [0.006, 0.011, 0.016][wb]);
          ctx.stroke();
        }
      }
      ctx.lineCap = "butt";
      for (const f of foam) {
        const X = sx(f.x, cx), Y = sy(wave(f.x, t), cy);
        ctx.fillStyle = `rgba(235,245,255,${0.55 * f.life})`;
        ctx.beginPath(); ctx.ellipse(X, Y, Math.max(1.5, f.r * L * (1.6 - f.life)), Math.max(1, f.r * L * 0.4), 0, 0, TAU); ctx.fill();
      }
      // Längswand des Bunkers vorne: verdeckt das Boot, solange es drinnen liegt
      drawBunkerSide(t, cx, cy);
      // Sonar-Ringe
      for (const pg of pings) {
        const age = t - pg.t0;
        if (age < 0 || age > 2.4) continue;
        ctx.strokeStyle = `rgba(111,227,193,${0.6 * (1 - age / 2.4)})`; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(sx(pg.x, cx), sy(pg.y, cy), age * 2.6 * L, 0, TAU); ctx.stroke();
      }
      // Nahe Ebene: große, unscharfe Teilchen ziehen schneller vorbei (Tiefenschärfe)
      const par = 1.6;
      for (const p of NEAR) {
        const ox = cx * par, oy = cy * par, spX = W / (LB * 0.5) + 4, spY = H / (LB * 0.5) + 4;
        const wx = ox - spX / 2 + (((p.x * spX / 14 - (ox - spX / 2)) % spX) + spX) % spX;
        const wy = oy - spY / 2 + (((p.y * spY / 14 - (oy - spY / 2)) % spY) + spY) % spY;
        const X = AX + (wx - ox) * L, Y = AY + (wy - oy) * L;
        if (Y < surfY + 8) continue;
        const r = p.r * L * 1.4, ng = ctx.createRadialGradient(X, Y, 0, X, Y, r);
        ng.addColorStop(0, `rgba(210,232,255,${p.a})`); ng.addColorStop(1, "rgba(210,232,255,0)");
        ctx.fillStyle = ng; ctx.fillRect(X - r, Y - r, 2 * r, 2 * r);
      }
      // Vignette
      const vg2 = ctx.createRadialGradient(W / 2, H * 0.42, Math.min(W, H) * 0.35, W / 2, H * 0.42, Math.max(W, H) * 0.8);
      vg2.addColorStop(0, "rgba(0,4,12,0)"); vg2.addColorStop(1, "rgba(0,4,12,.6)");
      ctx.fillStyle = vg2; ctx.fillRect(0, 0, W, H);
      // Anzeigen: echte Tiefe des Boots
      if (hud) {
        const frac = clamp((b.y - 0.12) / (Y_END - 0.12), 0, 1);
        hud.depth.textContent = "▼ " + Math.round(300 * frac) + " m";
        hud.gauge.style.transform = "scaleX(" + frac.toFixed(3) + ")";
        hud.mark.style.top = (frac * 100).toFixed(1) + "%";
      }
    }
    return { render, resize, lowerQuality, maxDpr: () => maxDpr, probe(t) { L = LB * zoom(t); const [cx, cy] = camAt(t); const b = boatAt(t);
        return { cx, cy, zoom: zoom(t), bx: sx(b.x, cx), by: sy(b.y, cy), pitch: b.pitch, surf: sy(wave(cx, t), cy), depth: b.y, x: b.x }; },
      reset() { simT = 0; dived = false; bubbles.length = spray.length = foam.length = pings.length = 0;
      for (const sc of SCHOOLS) for (const f of sc.fish) { f.dx = f.dy = f.vx = f.vy = 0; } } };
  }

  const maxDprOf = (scene) => scene.maxDpr();
  // Start: sceneTime(now) liefert die Szenenzeit in Sekunden
  window.BNIntro = {
    start(canvas, hud, sceneTime) {
      const scene = create(canvas, hud);
      let running = true;
      const onResize = () => scene.resize();
      addEventListener("resize", onResize);
      // Bildschirm wach halten: Das iPhone sperrt sich sonst nach ~30 s ohne Berührung.
      // 1. Wake-Lock (Safari ab iOS 16.4), 2. Ersatz: winziges stummes Video in Endlosschleife
      let lock = null, video = null, rolling = 0;                         // rolling: wann das Wachhalte-Video zuletzt sichtbar weiterlief
      const wake = () => {
        try { if (navigator.wakeLock && !lock) navigator.wakeLock.request("screen").then((l) => { lock = l; l.addEventListener("release", () => { lock = null; if (running) setTimeout(wake, 300); }); }).catch(() => {}); } catch (e) {}
      };
      wake();
      const retry = setInterval(() => {                                   // alle 3 s: Sperre erneut anfragen, angehaltenes Video wieder starten
        if (!running || document.visibilityState !== "visible") return;
        if (!lock) wake();
        if (video && video.paused) { const p = video.play(); if (p && p.catch) p.catch(() => {}); }
      }, 3000);
      if (canvas.dataset.keepawake) {
        try {
          video = document.createElement("video");
          video.muted = true; video.playsInline = true;
          // keine Endlosschleife: Schleifen-Videos halten das iPhone nicht wach – kurz vor dem Ende zurückspulen
          video.addEventListener("timeupdate", () => { if (!video) return; rolling = performance.now(); if (video.currentTime > 1.2) video.currentTime = 0.1; });
          video.setAttribute("muted", ""); video.setAttribute("playsinline", ""); video.setAttribute("aria-hidden", "true");
          video.style.cssText = "position:fixed;left:0;top:0;width:2px;height:2px;opacity:.01;pointer-events:none;z-index:-1";
          video.src = canvas.dataset.keepawake;
          document.body.appendChild(video);
          const p = video.play(); if (p && p.catch) p.catch(() => {});
        } catch (e) { video = null; }
      }
      const onVis = () => { if (document.visibilityState === "visible" && running) { wake(); if (video) { const p = video.play(); if (p && p.catch) p.catch(() => {}); } } };
      document.addEventListener("visibilitychange", onVis);
      const release = () => {
        clearInterval(retry);
        document.removeEventListener("visibilitychange", onVis);
        try { if (lock) lock.release(); } catch (e) {}
        lock = null;
        if (video) { try { video.pause(); video.remove(); } catch (e) {} video = null; }
      };
      // Gleichmäßige Zeit: Hängt ein Bild (iPhone räumt Speicher auf, Benachrichtigung …), springt die Szene nicht
      // nach vorne, sondern läuft weich weiter und holt den kleinen Rückstand in den nächsten Bildern unauffällig auf.
      let shown = null, lastTarget = 0, lastNow = 0;
      const gaps = [];
      let checks = 0, gapStart = performance.now();
      (function frame(now) {
        if (!running) return;
        const target = Math.max(0, sceneTime(now));
        if (shown === null || target < shown) shown = target;
        else {
          const normal = Math.min(target - lastTarget, 0.8 / 30);           // was ein normales Bild weiterrücken würde
          shown = Math.min(target, shown + normal * 1.35 + 1e-4);
        }
        lastTarget = target;
        scene.render(shown);
        // Flüssig genug? Über je 90 Bilder (höchstens 1,5 s) messen; liegt der typische Abstand über 22 ms, weniger Pixel zeichnen
        if (lastNow) {
          gaps.push(now - lastNow);
          if (gaps.length >= 90 || (gaps.length >= 12 && now - gapStart > 1500)) {
            gaps.sort((a, b) => a - b);
            const med = gaps[gaps.length >> 1];                                            // 30 Bilder/s (Stromsparmodus) → nur leicht senken
            if (checks < 4 && (med > 40 || (med > 22 && maxDprOf(scene) > 1.5))) scene.lowerQuality();
            checks++; gaps.length = 0; gapStart = now;
          }
        }
        lastNow = now;
        requestAnimationFrame(frame);
      })(performance.now());
      return {
        stop() { running = false; removeEventListener("resize", onResize); release(); },
        awake: () => !!lock || performance.now() - rolling < 1500,                    // hält das Gerät den Bildschirm wach (Sperre oder laufendes Video)?
        seek(t) { running = false; release(); scene.reset(); scene.render(t); },        // für Tests: Standbild bei Szenenzeit t
        probe: (t) => scene.probe(t),
        time(t) { const a = performance.now(); scene.render(t); return performance.now() - a; },
      };
    },
  };
})();
