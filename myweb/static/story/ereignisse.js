/* Storymode Teil 2 – Spannungsereignisse: kurze Geschicklichkeitsszenen auf einer Leinwand.
   Arten: flucht (ausweichen) · schleich (Schleichfahrt) · lecks (abdichten) · druck (Zeiger halten) ·
          schweigen (nichts berühren) · labyrinth (im Dunkeln, das Sonar verrät einen).
   Jede Szene: Erklärkarte → 3-2-1 → Spiel. Mit dem Finger, der Maus und der Tastatur spielbar, „Ruhiger“ macht es leichter. */
(function () {
  "use strict";
  const T = window.T || ((s, v) => { for (const k in (v || {})) s = s.split("{" + k + "}").join(v[k]); return s; });
  const A = () => window.StoryAudio;
  const WIE = {
    flucht: "Zieh den Finger hinauf und hinunter (oder Pfeiltasten): So steuerst Du die Nautilus an Felsen, Minen und Torpedos vorbei.",
    schleich: "Halt „Fahrt“ gedrückt, um zu schleichen. Leuchtet die Warnung auf, sofort loslassen – wer sich im Sonarstrahl bewegt, wird gehört.",
    lecks: "Tipp jedes Leck zweimal an, um es abzudichten. Steigt das Wasser bis oben, ist es vorbei.",
    druck: "Halt den Zeiger im grünen Bereich: links und rechts gegensteuern (Knöpfe oder Pfeiltasten).",
    schweigen: "Tu nichts. Berühr den Bildschirm nicht, drück keine Taste – egal, was passiert.",
    labyrinth: "Tipp in die Richtung, in die Du fahren willst (oder Pfeiltasten). „Sonar“ zeigt kurz die Wände – aber es hört Dich dann auch.",
  };
  let box, cv, g, W = 0, H = 0, dpr = 1, raf = 0, G = null, last = 0, cleanup = [];
  const el = (cls, html, tag) => { const e = document.createElement(tag || "div"); e.className = cls; if (html != null) e.innerHTML = html; return e; };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), rnd = (a, b) => a + Math.random() * (b - a);
  function on(t, ev, f, o) { t.addEventListener(ev, f, o); cleanup.push(() => t.removeEventListener(ev, f, o)); }
  function size() { dpr = Math.min(2, devicePixelRatio || 1); W = innerWidth; H = innerHeight; cv.width = W * dpr; cv.height = H * dpr; g.setTransform(dpr, 0, 0, dpr, 0, 0); if (G && G.resize) G.resize(); }

  function start(e, o) {
    stop();
    box = document.getElementById("ev"); box.hidden = false; box.innerHTML = ""; if (window.Meer) window.Meer.pause(true);      // das Meer dahinter ruht – spart Akku
    cv = el("", null, "canvas"); g = cv.getContext("2d"); box.appendChild(cv);
    const v = e.daten.split(":").map(Number), leben = 3 + (o.leben || 0) + (o.ruhig ? 1 : 0);
    const cfg = { v, ruhig: !!o.ruhig, leise: !!o.leise, leben };
    G = null; size(); on(window, "resize", size);
    backdrop();
    const card = el("ev-card", `<small>⚠ ${T("Spannung")}</small><b>${esc(e.titel)}</b><p>${esc(e.text)}</p><p class="wie">${T(WIE[e.art])}</p>`);
    const go = el("btn primary big", T("Los!"), "button"); go.type = "button"; card.appendChild(go);
    const calm = el("btn", o.ruhig ? T("🌊 Ruhiger Modus: an") : T("🌊 Ruhiger Modus: aus"), "button"); calm.type = "button"; card.appendChild(calm);
    calm.onclick = () => { o.onRuhig(!o.ruhig); start(e, Object.assign({}, o, { ruhig: !o.ruhig })); };
    if (o.skip) { const s = el("btn ghost", o.skipText || T("Überspringen"), "button"); s.type = "button"; s.onclick = () => { stop(); o.onWin(true); }; card.appendChild(s); }
    box.appendChild(card);
    go.onclick = () => { if (A()) A().init(); card.remove(); countdown(() => run(e, cfg, o)); };
    setTimeout(() => go.focus(), 60);
  }
  function backdrop() { const q = g.createLinearGradient(0, 0, 0, H); q.addColorStop(0, "#07263c"); q.addColorStop(1, "#00040a"); g.fillStyle = q; g.fillRect(0, 0, W, H); }
  function countdown(fn) {
    let n = 3; const c = el("ev-count", "3"); box.appendChild(c); if (A()) A().sfx("herz");
    const t = setInterval(() => { n--; if (n <= 0) { clearInterval(t); c.remove(); fn(); } else { c.textContent = n; if (A()) A().sfx("herz"); } }, 650);
    cleanup.push(() => clearInterval(t));
  }
  function run(e, cfg, o) {
    const top = el("ev-top", `<b>${esc(e.titel)}</b><span class="hp"></span>`), bar = el("ev-bar", "<i></i>"), foot = el("ev-foot");
    box.append(top, bar, foot);
    const hp = top.querySelector(".hp"), fill = bar.firstChild;
    const api = {
      hp: cfg.leben, p: 0, over: false, unver: 0, foot, box, cfg,
      show() { hp.textContent = "🛡".repeat(Math.max(0, api.hp)) + "·".repeat(Math.max(0, cfg.leben - api.hp)); },
      hurt(snd) {
        if (api.over || api.unver > 0) return false;
        api.hp--; api.unver = 1.3; api.show(); if (A()) A().sfx(snd || "metall");
        box.classList.remove("weh"); void box.offsetWidth; box.classList.add("weh");
        try { if (navigator.vibrate) navigator.vibrate(90); } catch (x) {}
        if (api.hp <= 0) api.end(false);
        return true;
      },
      end(win) {
        if (api.over) return; api.over = true;
        if (A()) A().sfx(win ? "erfolg" : "alarm");
        setTimeout(() => { if (G !== game) return; win ? (stop(), o.onWin(false)) : lost(e, o); }, win ? 900 : 700);
      },
    };
    const game = G = ART[e.art](api, cfg); game.api = api; api.show();
    last = performance.now();
    const loop = now => {
      if (G !== game) return;
      const dt = Math.max(0, Math.min(0.05, (now - last) / 1000)); last = now;
      if (!document.hidden) { api.unver = Math.max(0, api.unver - dt); if (!api.over) game.step(dt); game.draw(dt); fill.style.width = clamp(api.p, 0, 1) * 100 + "%"; }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
  }
  function lost(e, o) {
    cancelAnimationFrame(raf); G = null; cleanup.forEach(f => f()); cleanup = []; o.onTry();
    [...box.children].forEach(c => { if (c !== cv) c.remove(); });
    on(window, "resize", () => { size(); backdrop(); });
    const card = el("ev-card", `<small>${T("Nicht geschafft")}</small><b>${esc(e.titel)}</b><p>${o.fehl ? T("Das ging schief. Du kannst es noch einmal versuchen – oder mit den Folgen leben.") : T("Durchatmen. Noch einmal.")}</p>`);
    const b = (cls, t, f) => { const x = el(cls, t, "button"); x.type = "button"; x.onclick = f; card.appendChild(x); };
    b("btn primary big", T("↺ Noch einmal"), () => start(e, Object.assign({}, o, { skip: true, skipText: T("Überspringen (ohne Abzeichen)") })));
    if (o.fehl) b("btn", T("Weiter – mit den Folgen"), () => { stop(); o.onFail(); });
    else b("btn ghost", T("Überspringen (ohne Abzeichen)"), () => { stop(); o.onWin(true); });
    box.appendChild(card);
  }
  function stop() { cancelAnimationFrame(raf); G = null; cleanup.forEach(f => f()); cleanup = []; if (window.Meer) window.Meer.pause(false); if (box) { box.hidden = true; box.innerHTML = ""; box.classList.remove("weh"); } }

  // ---------- Zeichenhilfen ----------
  function sea(a, b, c) { const q = g.createLinearGradient(0, 0, 0, H); q.addColorStop(0, a); q.addColorStop(.55, b); q.addColorStop(1, c); g.fillStyle = q; g.fillRect(0, 0, W, H); }
  function glow(x, y, r, col, a) { const q = g.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, col); q.addColorStop(1, "transparent"); g.globalAlpha = a == null ? 1 : a; g.fillStyle = q; g.fillRect(x - r, y - r, r * 2, r * 2); g.globalAlpha = 1; }
  const HULL = typeof Path2D !== "undefined" ? new Path2D("M108 116C108 105.5 119 100.5 135 100.5H181C193 100.5 203 105 211 112.2C213 114 213 116.6 211 118.4C203 125 193 129.5 181 129.5H135C119 129.5 108 126.5 108 116Z M137 101.5C138 94 141 88.5 148 87.5H163C168 87.5 171 90 173.5 95L177 101.5Z M194 104.5L204.5 94H209L206.5 109Z M194 126.5L204.5 137H209L206.5 122Z M157 88V75H161V88Z") : null;
  function sub(x, y, k, o) {
    o = o || {}; g.save(); g.translate(x, y); g.rotate(o.rot || 0);
    if (o.lamp !== 0) { const q = g.createLinearGradient(50 * k, 0, 330 * k, 0); q.addColorStop(0, "rgba(255,234,176,.5)"); q.addColorStop(1, "transparent"); g.fillStyle = q; g.beginPath(); g.moveTo(48 * k, -2 * k); g.lineTo(330 * k, -70 * k); g.lineTo(330 * k, 78 * k); g.lineTo(48 * k, 5 * k); g.fill(); }
    g.scale(-k, k); g.translate(-160, -115);
    const h = g.createLinearGradient(0, 88, 0, 132); h.addColorStop(0, o.hit ? "#ff9a8a" : "#86a6bf"); h.addColorStop(.45, o.hit ? "#a03a30" : "#2f4c66"); h.addColorStop(1, "#08131e"); g.fillStyle = h; g.fill(HULL);
    g.strokeStyle = "rgba(207,234,255,.6)"; g.lineWidth = 1; g.beginPath(); g.moveTo(112, 109); g.quadraticCurveTo(122, 101.6, 136, 101.4); g.lineTo(181, 101.4); g.quadraticCurveTo(196, 102, 206, 110); g.stroke();
    [129, 145, 161, 177].forEach(cx => { g.fillStyle = "#ffd890"; g.beginPath(); g.arc(cx, 114.6, 3.2, 0, 7); g.fill(); });
    g.restore();
  }
  function rock(pts, c1, c2) { const q = g.createLinearGradient(0, 0, 0, H); q.addColorStop(0, c1); q.addColorStop(1, c2); g.fillStyle = q; g.beginPath(); pts.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.closePath(); g.fill(); }
  const motes = n => Array.from({ length: n }, () => ({ x: Math.random(), y: Math.random(), r: rnd(.6, 2.2), s: rnd(.3, 1) }));
  function dust(ms, dx, col) { g.fillStyle = col || "rgba(200,235,255,.5)"; ms.forEach(m => { m.x -= dx * m.s; if (m.x < 0) { m.x += 1; m.y = Math.random(); } if (m.x > 1) m.x -= 1; g.beginPath(); g.arc(m.x * W, m.y * H, m.r, 0, 7); g.fill(); }); }
  function text(s, y, col, sz) { g.font = `600 ${sz || 17}px -apple-system,system-ui,sans-serif`; g.textAlign = "center"; g.fillStyle = "rgba(0,0,0,.6)"; g.fillText(s, W / 2 + 1, y + 2); g.fillStyle = col || "#eaf2ff"; g.fillText(s, W / 2, y); }
  const keys = {}; function keyboard() { on(window, "keydown", e => { keys[e.key] = 1; if (/^(Arrow| )/.test(e.key)) e.preventDefault(); }); on(window, "keyup", e => { keys[e.key] = 0; }); Object.keys(keys).forEach(k => { keys[k] = 0; }); }
  function hold(btn, st) { btn.type = "button"; const d = e => { e.preventDefault(); st.an = 1; btn.classList.add("an"); }, u = () => { st.an = 0; btn.classList.remove("an"); }; on(btn, "pointerdown", d); on(window, "pointerup", u); on(window, "pointercancel", u); on(window, "blur", u); on(btn, "contextmenu", e => e.preventDefault()); }

  const ART = {
    // ---------- Flucht: ausweichen ----------
    flucht(api, cfg) {
      const dur = cfg.v[0] * (cfg.ruhig ? .8 : 1), st = cfg.v[1] * (cfg.ruhig ? .72 : 1);
      let y = H / 2, ty = H / 2, t = 0, next = 1.0, seq = 0, obs = [], ms = motes(70), vy = 0;
      const X = () => Math.max(74, W * .2), K = () => clamp(H / 900, .55, .95), top = 70, bot = () => H - 40;
      const mv = e => { ty = clamp(e.clientY, top, bot()); };
      on(cv, "pointerdown", mv); on(cv, "pointermove", e => { if (e.pointerType === "mouse" || e.pressure > 0 || e.buttons) mv(e); }); keyboard();
      const far = Array.from({ length: 30 }, (_, i) => Math.random()), scroll = { v: 0 };
      return {
        step(dt) {
          t += dt; api.p = t / dur; if (t >= dur) return api.end(true);
          if (keys.ArrowUp || keys.w) ty = clamp(ty - H * .95 * dt, top, bot()); if (keys.ArrowDown || keys.s) ty = clamp(ty + H * .95 * dt, top, bot());
          const oy = y; y += (ty - y) * (1 - Math.exp(-dt * 7)); vy = (y - oy) / Math.max(dt, .001);
          const sp = clamp(W * .34, 190, 420) * st; scroll.v += sp * dt; next -= dt;
          if (next <= 0 && t < dur - 1.6) {
            seq++; const kind = seq % 5 === 0 ? "torp" : seq % 3 === 0 ? "mine" : "fels";
            if (kind === "fels") { const gap = clamp(H * .4, 190, 340), c = clamp(y + rnd(-H * .32, H * .32), top + gap / 2, bot() - gap / 2), w = rnd(60, 110), j = Array.from({ length: 12 }, () => rnd(-14, 14)); obs.push({ k: "f", x: W + 80, w, a: c - gap / 2, b: c + gap / 2, j }); next = 1.75 / st; }
            else if (kind === "mine") { [0, 1].forEach(i => obs.push({ k: "m", x: W + 50 + i * 130, y: clamp(y + (i ? rnd(-170, 170) : rnd(-40, 40)), top + 20, bot() - 20), f: rnd(0, 6) })); next = 1.35 / st; }
            else { obs.push({ k: "t", x: W + 40, y, w: 1.0 }); if (A()) A().sfx("sonar"); next = 1.6 / st; }
          }
          const k = K(), rx = 50 * k, ry = 14 * k, x = X();
          obs.forEach(o => {
            if (o.k === "t") { if (o.w > 0) { o.w -= dt; if (o.w > .35) o.y += (y - o.y) * dt * 3; } else o.x -= sp * 2.5 * dt; } else o.x -= sp * dt;
            let hit = false;
            if (o.k === "f") hit = Math.abs(o.x - x) < o.w / 2 + rx * .8 && (y - ry < o.a || y + ry > o.b);
            else if (o.k === "m") { o.f += dt * 2; const my = o.y + Math.sin(o.f) * 10; hit = Math.hypot((o.x - x) / (rx + 13), (my - y) / (ry + 15)) < 1; }
            else hit = o.w <= 0 && Math.hypot((o.x - x) / (rx + 14), (o.y - y) / (ry + 6)) < 1;
            if (hit && api.hurt(o.k === "f" ? "metall" : "luke")) { if (o.k !== "f") o.weg = 1; }
          });
          obs = obs.filter(o => o.x > -160 && !o.weg);
        },
        draw() {
          api.debug = { obs, y, ty: v => { ty = v; }, X: X(), top, bot: bot() };
          sea("#0b4260", "#052238", "#00040a"); dust(ms, .0025 * st);
          g.fillStyle = "rgba(3,20,34,.75)"; g.beginPath(); g.moveTo(0, H); for (let i = 0; i <= 30; i++) g.lineTo(i / 29 * (W + 80) - (scroll.v * .25) % (W / 29), H - 60 - far[(i + ((scroll.v * .25) / (W / 29) | 0)) % 30] * H * .2); g.lineTo(W, H); g.fill();
          obs.forEach(o => {
            if (o.k === "f") { const w = o.w / 2; rock([[o.x - w * 1.8, -10], ...o.j.slice(0, 5).map((j, i) => [o.x - w * (1.6 - i * .25) + j, o.a * (i + 1) / 6]), [o.x - w * .3, o.a], [o.x + w * .4, o.a - 8], ...o.j.slice(5, 9).map((j, i) => [o.x + w * (.9 + i * .3) + j, o.a * (5 - i) / 6]), [o.x + w * 2, -10]], "#2f5a72", "#081a26"); rock([[o.x - w * 1.9, H + 10], [o.x - w * 1.1 + o.j[1], (H + o.b) / 2], [o.x - w * .5, o.b + 10], [o.x + w * .2, o.b], [o.x + w + o.j[4], (H * .4 + o.b * .6)], [o.x + w * 2, H + 10]], "#2f5a72", "#04101a"); }
            else if (o.k === "m") { const my = o.y + Math.sin(o.f) * 10; glow(o.x, my, 46, "rgba(255,80,50,.55)"); g.strokeStyle = "#5a6a74"; g.lineWidth = 1.5; g.beginPath(); g.moveTo(o.x, my); g.lineTo(o.x, H); g.stroke(); g.fillStyle = "#1a2126"; for (let i = 0; i < 8; i++) { const a = i * .785 + o.f * .1; g.beginPath(); g.arc(o.x + Math.cos(a) * 18, my + Math.sin(a) * 18, 4, 0, 7); g.fill(); } g.beginPath(); g.arc(o.x, my, 16, 0, 7); g.fill(); g.fillStyle = Math.sin(o.f * 3) > 0 ? "#ff5a3a" : "#6a1a10"; g.beginPath(); g.arc(o.x - 3, my - 3, 5, 0, 7); g.fill(); }
            else if (o.w > 0) { g.strokeStyle = `rgba(255,90,60,${.35 + .4 * Math.sin(o.w * 26)})`; g.lineWidth = 3; g.setLineDash([12, 10]); g.beginPath(); g.moveTo(X() + 60, o.y); g.lineTo(W, o.y); g.stroke(); g.setLineDash([]); g.fillStyle = "#ff6a4a"; g.font = "800 26px system-ui"; g.textAlign = "right"; g.fillText("⚠", W - 14, o.y + 9); }
            else { glow(o.x + 34, o.y, 40, "rgba(255,200,120,.9)"); g.fillStyle = "#c8d4dc"; g.beginPath(); g.ellipse(o.x, o.y, 26, 6, 0, 0, 7); g.fill(); g.fillStyle = "#ff4a3a"; g.beginPath(); g.arc(o.x - 22, o.y, 5, 0, 7); g.fill(); }
          });
          if (!(api.unver > 0 && Math.floor(api.unver * 10) % 2)) sub(X(), y, K(), { rot: clamp(vy / 2600, -.28, .28), hit: api.unver > .9 });
        },
      };
    },
    // ---------- Schleichfahrt: nur bewegen, wenn niemand lauscht ----------
    schleich(api, cfg) {
      const need = cfg.v[0] * (cfg.ruhig ? .8 : 1), tempo = cfg.v[1] * (cfg.ruhig ? .72 : 1) * (cfg.leise ? .8 : 1);
      const btn = el("ev-btn", T("Fahrt (halten)"), "button"), h = { an: 0 }; api.foot.appendChild(btn); hold(btn, h); keyboard();
      let ph = "ruhig", pt = 1.8, prog = 0, t = 0, laut = 0, sx = 0, ms = motes(50), v = 0;
      const nxt = () => { if (ph === "ruhig") { ph = "warn"; pt = .95 / Math.sqrt(tempo); if (A()) A().sfx("tropfen"); } else if (ph === "warn") { ph = "strahl"; pt = 1.7; if (A()) A().sfx("sonar"); } else { ph = "ruhig"; pt = rnd(1.1, 3.0) / tempo; } };
      return {
        step(dt) {
          t += dt; pt -= dt; if (pt <= 0) nxt();
          const go = h.an || keys[" "] || keys.ArrowRight; v += ((go ? 1 : 0) - v) * (1 - Math.exp(-dt * 9));
          prog += v * dt; api.p = prog / need; sx += v * dt * 60;
          laut += ((go ? 1 : 0) - laut) * (1 - Math.exp(-dt * 6));
          if (ph === "strahl" && pt < 1.5 && v > .3) { if (api.hurt("alarm")) prog = Math.max(0, prog - need * .06); }
          if (prog >= need) api.end(true);
        },
        draw() {
          const red = ph === "strahl", war = ph === "warn";
          sea(red ? "#2a0f14" : "#0a2030", "#060f18", "#000"); dust(ms, v * .0016, "rgba(180,200,220,.35)");
          const hx = W / 2 + Math.sin(t * .35) * W * .22, hy = H * .24, k = clamp(W / 900, .42, 1);
          if (war || red) { const a = red ? .34 : .1 + .08 * Math.sin(t * 24), q = g.createLinearGradient(0, hy, 0, H * .85); q.addColorStop(0, red ? `rgba(255,70,50,${a + .2})` : `rgba(255,200,90,${a + .1})`); q.addColorStop(1, "transparent"); g.fillStyle = q; g.beginPath(); g.moveTo(hx - 20, hy + 20); g.lineTo(W * -.2, H); g.lineTo(W * 1.2, H); g.lineTo(hx + 20, hy + 20); g.fill(); }
          if (red) for (let i = 0; i < 4; i++) { const r = ((1.7 - pt) * .8 + i * .25) % 1; g.strokeStyle = `rgba(255,110,90,${.6 * (1 - r)})`; g.lineWidth = 3; g.beginPath(); g.arc(hx, hy, r * H * .8, .3, 2.84); g.stroke(); }
          g.save(); g.translate(hx, hy); g.scale(k, k); const m = g.createLinearGradient(0, -60, 0, 40); m.addColorStop(0, "#46525e"); m.addColorStop(1, "#05070a"); g.fillStyle = m; g.beginPath(); [[-250, 4], [-190, -26], [-40, -32], [-20, -70], [50, -70], [70, -32], [190, -24], [250, 2], [190, 28], [-190, 30]].forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.fill(); g.fillStyle = red ? "#ff3a2a" : war ? "#ffc24a" : "#4a6a50"; [-150, -50, 50, 150].forEach(x => { g.beginPath(); g.arc(x, -2, 6, 0, 7); g.fill(); }); g.restore(); if (red) glow(hx, hy, 170, "rgba(255,60,40,.5)");
          g.fillStyle = "#03080d"; g.beginPath(); g.moveTo(0, H); for (let i = 0; i <= 24; i++) g.lineTo(i / 24 * W, H * .8 - 26 * Math.sin(i * 1.3 + sx * .012) - 16 * Math.sin(i * 2.9 + sx * .02)); g.lineTo(W, H); g.fill();
          sub(W * (.12 + .72 * clamp(prog / need, 0, 1)), H * .68 + Math.sin(t * 1.3) * 3, clamp(W / 1300, .42, .7), { lamp: 0, hit: api.unver > .9 });
          text(red ? T("STILL!") : war ? T("Achtung …") : v > .3 ? T("Schleichfahrt") : T("Weiter – sie lauschen gerade nicht"), H * .48, red ? "#ff8a7a" : war ? "#ffd27a" : "#9fd0e8", red ? 34 : 18);
          const bw = Math.min(260, W * .6); g.fillStyle = "rgba(255,255,255,.12)"; g.fillRect(W / 2 - bw / 2, H * .5 + 14, bw, 6); g.fillStyle = laut > .5 ? "#ff8a4a" : "#5dff9a"; g.fillRect(W / 2 - bw / 2, H * .5 + 14, bw * (.06 + laut * .9), 6);
          if (!api.over) document.body.dataset.evStrahl = red || war ? "1" : "0";
        },
      };
    },
    // ---------- Lecks abdichten ----------
    lecks(api, cfg) {
      const dur = cfg.v[0] * (cfg.ruhig ? .85 : 1), rate = cfg.v[1] * (cfg.ruhig ? .68 : 1);
      let t = 0, next = .3, w = .06, ls = [], n = 0;
      on(cv, "pointerdown", e => { const l = ls.filter(q => q.z > 0).map(q => [Math.hypot(q.x * W - e.clientX, q.y * H - e.clientY), q]).sort((a, b) => a[0] - b[0])[0]; if (l && l[0] < 58) hit(l[1]); else if (A()) A().sfx("klick"); });
      on(window, "keydown", e => { if (e.key === " " || e.key === "Enter") { const l = ls.find(q => q.z > 0); if (l) hit(l); e.preventDefault(); } });
      const hit = l => { l.z--; if (A()) A().sfx(l.z ? "klick" : "metall"); if (!l.z) l.zu = 1; };
      api.show = () => { api.box.querySelector(".hp").textContent = "🌊 " + Math.round(w * 100) + " %"; };
      return {
        step(dt) {
          t += dt; api.p = t / dur; next -= dt;
          if (next <= 0 && t < dur - 1.5) { n++; let p, tries = 0; do { p = { x: rnd(.12, .88), y: rnd(.17, .72) }; } while (tries++ < 20 && ls.some(q => q.z > 0 && Math.hypot((q.x - p.x) * W, (q.y - p.y) * H) < 90)); ls.push({ ...p, z: 2, a: rnd(0, 6), r: 0, zu: 0 }); if (A()) A().sfx("blasen"); next = Math.max(.42, (1.35 - t / dur * .55) / rate); }
          const open = ls.filter(l => l.z > 0); ls.forEach(l => { l.r = Math.min(1, l.r + dt * 2); l.a += dt; });
          w = clamp(w + (open.reduce((s, l) => s + .011 * l.z, 0) * rate - (open.length ? 0 : .02) - .004) * dt * 1.0, 0, 1); api.show();
          if (w >= 1 && !api.over) { api.end(false); } if (t >= dur) api.end(true);
        },
        draw() {
          api.debug = { ls, w, hit };
          const q = g.createLinearGradient(0, 0, 0, H); q.addColorStop(0, "#4a2c1a"); q.addColorStop(1, "#0c0603"); g.fillStyle = q; g.fillRect(0, 0, W, H);
          const s = Math.max(90, W / 9); for (let x = 0; x < W + s; x += s) { g.fillStyle = "rgba(0,0,0,.3)"; g.fillRect(x - 6, 0, 12, H); g.fillStyle = "rgba(255,255,255,.07)"; g.fillRect(x - 6, 0, 2, H); for (let y = 30; y < H; y += 74) { g.fillStyle = "rgba(255,220,180,.14)"; g.beginPath(); g.arc(x, y, 3.5, 0, 7); g.fill(); } }
          g.fillStyle = `rgba(255,40,20,${.1 + .09 * Math.sin(t * 5)})`; g.fillRect(0, 0, W, H);
          ls.forEach(l => { const x = l.x * W, y = l.y * H; if (l.z > 0) { const f = (l.z === 2 ? 1 : .55) * l.r; for (let i = 0; i < 9; i++) { const a = 1.57 + (i - 4) * .14 + Math.sin(l.a * 9 + i) * .05; g.strokeStyle = `rgba(190,235,255,${.35 + (i % 3) * .15})`; g.lineWidth = 2 + (i % 3); g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + Math.cos(a) * 60 * f, y + 20, x + Math.cos(a) * 130 * f, y + (110 + i * 8) * f); g.stroke(); } glow(x, y, 54, "rgba(150,225,255,.7)"); g.strokeStyle = "#02060a"; g.lineWidth = 5; g.beginPath(); g.moveTo(x - 16, y - 8); g.lineTo(x - 3, y + 2); g.lineTo(x + 4, y - 6); g.lineTo(x + 17, y + 8); g.stroke(); g.strokeStyle = l.z === 2 ? "#ffd27a" : "#ff9f3f"; g.lineWidth = 3; g.beginPath(); g.arc(x, y, 32 + Math.sin(l.a * 6) * 3, 0, 7); g.stroke(); }
            else { g.fillStyle = "#6a7a84"; g.save(); g.translate(x, y); g.rotate(l.a % 1 * .0 + l.x); g.fillRect(-24, -16, 48, 32); g.fillStyle = "#c8d4da"; [[-18, -10], [18, -10], [-18, 10], [18, 10]].forEach(p => { g.beginPath(); g.arc(p[0], p[1], 3, 0, 7); g.fill(); }); g.restore(); } });
          const wy = H * (1 - w); const wq = g.createLinearGradient(0, wy, 0, H); wq.addColorStop(0, "rgba(110,200,230,.62)"); wq.addColorStop(1, "rgba(4,34,56,.86)"); g.fillStyle = wq; g.beginPath(); g.moveTo(0, H); for (let i = 0; i <= 30; i++) g.lineTo(i / 30 * W, wy + Math.sin(i * .9 + t * 3) * 5); g.lineTo(W, H); g.fill();
        },
      };
    },
    // ---------- Druck halten ----------
    druck(api, cfg) {
      const dur = cfg.v[0] * (cfg.ruhig ? .8 : 1), st = cfg.v[1] * (cfg.ruhig ? .66 : 1);
      const l = { an: 0 }, r = { an: 0 }, bl = el("ev-btn", T("◀ Gegen"), "button"), br = el("ev-btn", T("Gegen ▶"), "button"); api.foot.append(bl, br); hold(bl, l); hold(br, r); keyboard();
      let t = 0, x = 0, v = 0, z = 0, zz = 0, out = 0, kick = 0, good = 0; const breit = cfg.ruhig ? .3 : .23;
      return {
        step(dt) {
          t += dt; good += dt; api.p = good / dur;
          z = .5 * Math.sin(t * .55 * st) * Math.min(1, t / 5); zz = Math.sin(t * 1.7) * .5 + Math.sin(t * 2.9 + 1) * .4; kick -= dt; if (kick <= 0) { kick = rnd(1.4, 2.8) / st; v += (Math.random() < .5 ? -1 : 1) * .42 * st; if (A()) A().sfx("motor"); }
          const inp = ((r.an || keys.ArrowRight) ? 1 : 0) - ((l.an || keys.ArrowLeft) ? 1 : 0); v += (inp * 2.6 + zz * .5 * st) * dt; v *= Math.exp(-dt * 1.5); x = clamp(x + v * dt, -1, 1); if (Math.abs(x) >= 1) v *= -.2;
          if (Math.abs(x - z) > breit) { out += dt; if (out > 1.05) { out = 0; api.hurt("metall"); } } else out = Math.max(0, out - dt * 1.4);
          if (good >= dur) api.end(true);
        },
        draw() {
          api.debug = { x, z, v, l, r };
          sea("#0a1c2c", "#050d16", "#000"); const R = Math.min(W * .42, H * .4), cx = W / 2, cy = H * .62, an = q => -Math.PI / 2 + q * 1.25, bad = Math.abs(x - z) > breit;
          glow(cx, cy, R * 1.7, bad ? "rgba(255,60,40,.35)" : "rgba(60,200,140,.22)");
          g.lineWidth = R * .16; g.strokeStyle = "#14242f"; g.beginPath(); g.arc(cx, cy, R, an(-1.05), an(1.05)); g.stroke();
          g.strokeStyle = bad ? "#c0503a" : "#3fd17a"; g.beginPath(); g.arc(cx, cy, R, an(clamp(z - breit, -1, 1)), an(clamp(z + breit, -1, 1))); g.stroke();
          for (let i = -10; i <= 10; i++) { const a = an(i / 10); g.strokeStyle = "rgba(220,240,255,.5)"; g.lineWidth = i % 5 ? 1.5 : 3.5; g.beginPath(); g.moveTo(cx + Math.cos(a) * R * .8, cy + Math.sin(a) * R * .8); g.lineTo(cx + Math.cos(a) * R * .88, cy + Math.sin(a) * R * .88); g.stroke(); }
          g.save(); g.translate(cx, cy); g.rotate(an(x) + (bad ? Math.sin(t * 60) * .012 : 0)); g.shadowColor = "#ff8a4a"; g.shadowBlur = 16; g.fillStyle = "#ffb06a"; g.beginPath(); g.moveTo(-14, -7); g.lineTo(R * .96, 0); g.lineTo(-14, 7); g.fill(); g.restore(); g.fillStyle = "#c89a4a"; g.beginPath(); g.arc(cx, cy, 20, 0, 7); g.fill();
          text(bad ? T("Gegensteuern!") : T("Halten …"), cy + 62, bad ? "#ff9a8a" : "#9ff0c0", 22);
          if (out > .1) { g.fillStyle = `rgba(255,40,20,${out * .22})`; g.fillRect(0, 0, W, H); }
        },
      };
    },
    // ---------- Schweigen: nichts tun ----------
    schweigen(api, cfg) {
      const dur = cfg.v[0] * (cfg.ruhig ? .75 : 1); let t = 0, wait = 3.2, rip = [], shown = 0;
      const LOCK = ["Antworten", "Licht an", "Ist da wer?", "Sonar", "Weiter", "Hallo?", "Rufen"];
      const bad = e => { if (api.over || t < .4) return; rip.push({ x: e.clientX || W / 2, y: e.clientY || H / 2, r: 0 }); t = Math.max(.4, t - 3.5); api.hurt("herz"); if (e.preventDefault && e.cancelable) e.preventDefault(); };
      setTimeout(() => { if (!G) return; on(api.box, "pointerdown", bad); on(window, "keydown", bad); }, 350);
      return {
        step(dt) {
          t += dt; api.p = t / dur; wait -= dt; if (t >= dur) return api.end(true);
          if (wait <= 0 && t < dur - 2) { wait = rnd(2.6, 4.4); shown++; const b = el("ev-lock", T(LOCK[(shown * 3) % LOCK.length])); b.style.left = rnd(8, 60) + "%"; b.style.top = rnd(24, 74) + "%"; api.box.appendChild(b); setTimeout(() => b.remove(), 2500); if (A()) A().sfx(shown % 2 ? "funk" : "tropfen"); }
          rip.forEach(q => { q.r += dt * 380; }); rip = rip.filter(q => q.r < 900);
        },
        draw() {
          g.fillStyle = "#010207"; g.fillRect(0, 0, W, H); const c = Math.min(W, H), k = clamp(t / dur, 0, 1);
          for (let i = 0; i < 8; i++) { const r = c * (.05 + i * .075) * (1 + .03 * Math.sin(t * .8 - i * .7)); g.strokeStyle = `rgba(200,216,255,${(.42 - i * .045) * (.35 + .65 * k)})`; g.lineWidth = 1.6; g.beginPath(); g.ellipse(W / 2, H / 2, r, r * .86, 0, 0, 7); g.stroke(); }
          glow(W / 2, H / 2, c * (.1 + .28 * k), "rgba(210,222,255,.6)", .3 + .6 * k); rip.forEach(q => { g.strokeStyle = `rgba(255,120,100,${1 - q.r / 900})`; g.lineWidth = 4; g.beginPath(); g.arc(q.x, q.y, q.r, 0, 7); g.stroke(); });
          text(api.unver > .3 ? T("Es zuckt zurück. Still …") : k < .25 ? T("Nicht bewegen.") : k < .6 ? T("Es kommt näher.") : T("Es hört zu."), H * .86, api.unver > .3 ? "#ff9a8a" : "rgba(207,220,255,.75)", 18);
        },
      };
    },
    // ---------- Labyrinth im Dunkeln ----------
    labyrinth(api, cfg) {
      const [cw, ch, seed, sp0] = cfg.v, N = cw * ch, sp = sp0 * (cfg.ruhig ? .65 : 1) * (cfg.leise ? .85 : 1);
      let s = seed; const R = () => (s = (s * 9301 + 49297) % 233280) / 233280, D = [[0, -1, 1, 4], [1, 0, 2, 8], [0, 1, 4, 1], [-1, 0, 8, 2]];
      const m = new Array(N).fill(0), seen = new Set([0]), stack = [0];                     // m: offene Seiten als Bits (N1 O2 S4 W8)
      while (stack.length) { const i = stack[stack.length - 1], x = i % cw, y = (i / cw) | 0, o = D.filter(([dx, dy]) => { const nx = x + dx, ny = y + dy; return nx >= 0 && ny >= 0 && nx < cw && ny < ch && !seen.has(ny * cw + nx); }); if (!o.length) { stack.pop(); continue; } const [dx, dy, a, b] = o[(R() * o.length) | 0], j = (y + dy) * cw + x + dx; m[i] |= a; m[j] |= b; seen.add(j); stack.push(j); }
      for (let k = 0; k < N * .18; k++) { const i = (R() * N) | 0, x = i % cw, y = (i / cw) | 0, [dx, dy, a, b] = D[(R() * 4) | 0], nx = x + dx, ny = y + dy; if (nx >= 0 && ny >= 0 && nx < cw && ny < ch) { m[i] |= a; m[ny * cw + nx] |= b; } }
      const path = (a, b) => { const from = { [a]: -1 }, q = [a]; while (q.length) { const i = q.shift(); if (i === b) break; D.forEach(([dx, dy, bit]) => { const j = i + dx + dy * cw; if (m[i] & bit && !(j in from)) { from[j] = i; q.push(j); } }); } const out = []; let c = b; while (c !== a && c in from) { out.unshift(c); c = from[c]; } return out; };
      const startC = (ch - 1) * cw, goal = cw - 1; let me = startC, mx = me, mc = 0, foe = ((ch / 2) | 0) * cw + ((cw / 2) | 0), fp = 0, ziel = -1, ping = 0, pc = 0, t = 0, seenW = {}, total = path(startC, goal).length, bump = 0, cd = 0, fx = foe, fk = 1;
      const pos = i => { const S = Math.min((W - 40) / cw, (H - 250) / ch), ox = (W - S * cw) / 2, oy = 84 + (H - 250 - S * ch) / 2; return [ox + (i % cw + .5) * S, oy + (((i / cw) | 0) + .5) * S, S]; };
      const move = d => { if (api.over || mc > 0) return; const [dx, dy, bit] = D[d]; if (m[me] & bit) { mx = me; me = me + dx + dy * cw; mc = 1; if (A()) A().sfx("tropfen"); if (me === goal) { api.p = 1; api.end(true); } } else { bump = .3; seenW[me + ":" + d] = 3; if (A()) A().sfx("metall"); if (ziel < 0) ziel = me; } };
      on(cv, "pointerdown", e => { const [px, py] = pos(me), dx = e.clientX - px, dy = e.clientY - py; if (Math.hypot(dx, dy) < 8) return; move(Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 1 : 3) : (dy > 0 ? 2 : 0)); });
      on(window, "keydown", e => { const k = ["ArrowUp", "ArrowRight", "ArrowDown", "ArrowLeft"].indexOf(e.key); if (k >= 0) { move(k); e.preventDefault(); } if (e.key === " ") { sonar(); e.preventDefault(); } });
      const btn = el("ev-btn", T("((•)) Sonar"), "button"); btn.type = "button"; api.foot.appendChild(btn); on(btn, "pointerdown", e => { e.preventDefault(); sonar(); });
      const sonar = () => { if (cd > 0 || api.over) return; ping = 1; pc = me; ziel = me; cd = 1.6; if (A()) A().sfx("sonar"); };
      const mask = i => [0, 1, 2, 3].filter(d => !(m[i] & D[d][2]));
      ping = 1; pc = me;
      return {
        step(dt) {
          t += dt; mc = Math.max(0, mc - dt * 5.5); cd = Math.max(0, cd - dt); bump = Math.max(0, bump - dt); btn.style.opacity = cd > 0 ? .45 : 1;
          if (ping > 0) { ping -= dt / 2.2; const [ax, ay, S] = pos(pc), r = (1 - ping) * 7 * S; for (let i = 0; i < N; i++) { const [bx, by] = pos(i), q = Math.hypot(bx - ax, by - ay); if (q < r && q > r - S * 1.6) mask(i).forEach(d => { seenW[i + ":" + d] = 2.6; }); } }
          Object.keys(seenW).forEach(k => { seenW[k] -= dt; if (seenW[k] <= 0) delete seenW[k]; });
          api.p = Math.max(api.p, 1 - path(me, goal).length / total);
          fp += dt * sp * (ziel >= 0 ? 1.5 : .8); fk = Math.min(1, fp);
          if (fp >= 1) { fp = 0; fx = foe; if (ziel >= 0) { const w = path(foe, ziel); if (w.length) foe = w[0]; else ziel = -1; } else { const o = D.filter(q => m[foe] & q[2]); const q = o[(Math.random() * o.length) | 0]; foe = foe + q[0] + q[1] * cw; } }
          if (foe === me && t > 1) { if (api.hurt("herz")) { foe = fx = path(me, 0).length > path(me, N - 1).length ? 0 : N - 1; ziel = -1; } }
        },
        draw() {
          sea("#040c18", "#02060e", "#000"); const [ax, ay, S] = pos(pc); if (ping > 0) { const r = (1 - ping) * 7 * S; g.strokeStyle = `rgba(120,230,255,${ping * .8})`; g.lineWidth = 4; g.beginPath(); g.arc(ax, ay, r, 0, 7); g.stroke(); glow(ax, ay, Math.max(1, r), "rgba(70,170,220,.25)", ping); }
          g.lineCap = "round"; Object.entries(seenW).forEach(([k, a]) => { const [i, d] = k.split(":").map(Number), [x, y] = pos(i), h = S / 2, L = [[-h, -h, h, -h], [h, -h, h, h], [-h, h, h, h], [-h, -h, -h, h]][d]; g.strokeStyle = `rgba(140,215,245,${clamp(a / 2, 0, .95)})`; g.lineWidth = 5; g.beginPath(); g.moveTo(x + L[0], y + L[1]); g.lineTo(x + L[2], y + L[3]); g.stroke(); });
          const [zx, zy] = pos(goal); glow(zx, zy, S * (.75 + .1 * Math.sin(t * 3)), "rgba(255,214,130,.9)", .75); g.fillStyle = "#ffe6b0"; g.beginPath(); g.arc(zx, zy, 5, 0, 7); g.fill();
          const [bx, by] = pos(mx), [cx, cy] = pos(me), px = cx + (bx - cx) * mc, py = cy + (by - cy) * mc; glow(px, py, S * 1.3, "rgba(120,200,255,.4)"); if (!(api.unver > 0 && Math.floor(api.unver * 10) % 2)) sub(px, py, S / 150, { lamp: 0, hit: bump > .1 });
          const [f1, f2] = pos(fx), [h1, h2] = pos(foe), qx = f1 + (h1 - f1) * fk, qy = f2 + (h2 - f2) * fk, near = clamp(1.25 - Math.hypot(qx - px, qy - py) / (S * 3.2), 0, 1), sicht = Math.max(near, ping > .1 ? .75 : 0); if (sicht > .02) { g.globalAlpha = sicht; for (let i = 0; i < 5; i++) { g.strokeStyle = `rgba(255,${120 - i * 14},${110 - i * 14},${.8 - i * .14})`; g.lineWidth = 2; g.beginPath(); g.ellipse(qx, qy, S * (.1 + i * .09) * (1 + .1 * Math.sin(t * 7 + i)), S * (.08 + i * .07), t * .6 + i, 0, 7); g.stroke(); } g.globalAlpha = 1; }
          if (near > .25) { g.fillStyle = `rgba(255,30,20,${near * .16 * (.6 + .4 * Math.sin(t * 9))})`; g.fillRect(0, 0, W, H); }
          text(ziel >= 0 ? T("Es hat Dich gehört.") : near > .3 ? T("Es ist ganz nah …") : T("Zum Licht."), H - 118, ziel >= 0 || near > .3 ? "#ff9a8a" : "#9fd0e8", 17);
          api.debug = { me, goal, path, D, m, move, foe };
        },
      };
    },
  };
  window.Ereignisse = { start, stop, arten: Object.keys(ART), _api: () => G && G.api };
})();
