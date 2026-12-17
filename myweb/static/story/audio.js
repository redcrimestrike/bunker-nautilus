/* Storymode – Ton: Musik und Geräusche werden im Browser erzeugt (WebAudio), keine Tondateien. */
(function () {
  "use strict";
  let ctx = null, master = null, musicBus = null, sfxBus = null, verb = null, on = true, sleeping = false, silentOk = true;
  let cur = null, curName = "", sparkleTimer = null, sonarTimer = null;

  const N = n => 440 * Math.pow(2, (n - 69) / 12);       // MIDI-Nummer → Hz
  const MOODS = {
    bruecke:   { chord: [50, 57, 62, 66], cut: 700, wave: "triangle", scale: [62, 64, 66, 69, 71, 74], spark: 7000, gain: 0.5 },
    heim:      { chord: [45, 52, 57, 61], cut: 900, wave: "sawtooth", scale: [69, 71, 73, 76, 78, 81], spark: 4500, gain: 0.35 },
    ruhig:     { chord: [48, 55, 60, 64], cut: 1000, wave: "triangle", scale: [72, 74, 76, 79, 81, 84], spark: 3500, gain: 0.5 },
    tief:      { chord: [38, 45, 50, 53], cut: 420, wave: "sawtooth", scale: [62, 65, 69, 72], spark: 9000, sonar: 11000, gain: 0.4 },
    spannung:  { chord: [40, 41, 47, 52], cut: 520, wave: "sawtooth", pulse: 1.6, scale: [64, 65, 71], spark: 6000, gain: 0.38 },
    unheimlich:{ chord: [35, 41, 47, 53], cut: 650, wave: "sawtooth", drift: 14, scale: [78, 80, 82, 84, 86], spark: 5000, gain: 0.32 },
    chor:      { chord: [50, 53, 57, 60], cut: 1400, wave: "triangle", choir: true, scale: [74, 77, 81], spark: 8000, gain: 0.45 },
    wal:       { chord: [33, 40, 45], cut: 300, wave: "sawtooth", scale: [57, 60, 64], spark: 12000, whale: true, gain: 0.45 },
    stille:    null,
  };

  // iPhone: Web-Audio-Ton ist sonst stumm, solange der Lautlos-Schalter an ist. Ein stilles <audio> schaltet
  // die Wiedergabe auf „Medien“ um (wie bei Videos), neuere iOS-Versionen können das direkt (audioSession).
  let unlockEl = null;
  function silentWav() {
    const n = 4000, b = new ArrayBuffer(44 + n), v = new DataView(b);
    const w = (o, str) => { for (let i = 0; i < str.length; i++) v.setUint8(o + i, str.charCodeAt(i)); };
    w(0, "RIFF"); v.setUint32(4, 36 + n, true); w(8, "WAVE"); w(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true);
    v.setUint16(22, 1, true); v.setUint32(24, 8000, true); v.setUint32(28, 8000, true); v.setUint16(32, 1, true); v.setUint16(34, 8, true);
    w(36, "data"); v.setUint32(40, n, true); for (let i = 0; i < n; i++) v.setUint8(44 + i, 128);
    return URL.createObjectURL(new Blob([b], { type: "audio/wav" }));
  }
  function unlock() {
    if (!on || sleeping) return;                          // Ton aus oder im Hintergrund: keine Medien-Sitzung
    if (!silentOk) { try { if (navigator.audioSession) navigator.audioSession.type = "ambient"; } catch (e) {} return; }
    if (navigator.audioSession) {                          // neuere iPhones: das reicht, keine stille Endlosschleife nötig
      try { navigator.audioSession.type = "playback"; } catch (e) {}
      return;
    }
    try {
      if (!unlockEl) { unlockEl = document.createElement("audio"); unlockEl.src = silentWav(); unlockEl.loop = true; unlockEl.setAttribute("playsinline", ""); unlockEl.volume = 0.01; }
      if (on && unlockEl.paused) { const pr = unlockEl.play(); if (pr && pr.catch) pr.catch(() => {}); }
    } catch (e) {}
  }
  function init() {
    unlock();
    if (ctx) { if (on && !sleeping && ctx.state !== "running") ctx.resume().catch(() => {}); return; }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    ctx = new AC();
    if (ctx.state !== "running") ctx.resume().catch(() => {});
    master = ctx.createGain(); master.gain.value = on ? 0.9 : 0; master.connect(ctx.destination);
    verb = ctx.createConvolver(); verb.buffer = impulse(2.8); const vg = ctx.createGain(); vg.gain.value = 0.55;
    verb.connect(vg).connect(master);
    musicBus = ctx.createGain(); musicBus.gain.value = 0.22; musicBus.connect(master); musicBus.connect(verb);
    sfxBus = ctx.createGain(); sfxBus.gain.value = 0.5; sfxBus.connect(master); sfxBus.connect(verb);
    if (!on || sleeping) { ctx.suspend().catch(() => {}); return; }
    if (curName) { const n = curName; curName = ""; music(n); }
  }
  // Akku schonen: Sobald Nautilus nicht mehr zu sehen ist (andere App, Home-Bildschirm, Sperrbildschirm),
  // wird ALLES angehalten – Musik, Klangerzeugung, die stille Schleife und die Medien-Sitzung. Sonst hält
  // das iPhone die Seite wie einen Musikplayer im Hintergrund wach und rechnet die ganze Nacht Musik (Fall 44).
  let resumeName = "";
  function halt() {
    clearInterval(sparkleTimer); clearInterval(sonarTimer); sparkleTimer = sonarTimer = null;
    if (cur) { cur.nodes.forEach(n => { try { n.stop(); } catch (e) {} }); try { cur.out.disconnect(); } catch (e) {} cur = null; }
  }
  function sleep() {
    if (sleeping) return;
    sleeping = true;
    resumeName = curName || resumeName; curName = "";
    halt();
    try { if (unlockEl) unlockEl.pause(); } catch (e) {}
    try { if (navigator.audioSession) navigator.audioSession.type = "auto"; } catch (e) {}
    if (ctx && ctx.state !== "closed") ctx.suspend().catch(() => {});
  }
  function wake(sure) {
    if (!sleeping || document.visibilityState === "hidden" || (!sure && document.visibilityState !== "visible")) return;
    sleeping = false;
    const name = resumeName; resumeName = "";
    if (!on) { curName = name; return; }               // Ton ist aus: nur merken, welche Musik dran wäre
    unlock();
    if (ctx) ctx.resume().then(() => { if (!sleeping) { curName = ""; music(name); } }).catch(() => {}); else curName = name;
  }
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") sleep(); else wake(); });
  document.addEventListener("webkitvisibilitychange", () => { if (document.webkitHidden) sleep(); else wake(); });
  window.addEventListener("pagehide", sleep);
  window.addEventListener("pageshow", () => wake());
  document.addEventListener("freeze", sleep);
  window.addEventListener("blur", sleep);                 // iPhone: App verlassen, Kontrollzentrum, Anruf
  window.addEventListener("focus", () => wake(true));
  // Wächter: Solange Nautilus zu sehen ist, zeichnet der Browser ständig neue Bilder. Kommen keine mehr
  // (App im Hintergrund – auch wenn das iPhone es nicht meldet), wird der Ton sofort angehalten.
  let lastFrame = performance.now(), frameGap = false;
  (function frame() {
    lastFrame = performance.now();
    if (frameGap) { frameGap = false; wake(true); }
    requestAnimationFrame(frame);
  })();
  setInterval(() => { if (!sleeping && performance.now() - lastFrame > 2500) { frameGap = true; sleep(); } }, 1000);
  function running() { return !!ctx && ctx.state === "running"; }
  function impulse(sec) {
    const len = ctx.sampleRate * sec, b = ctx.createBuffer(2, len, ctx.sampleRate);
    for (let ch = 0; ch < 2; ch++) { const d = b.getChannelData(ch); for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 2.6); }
    return b;
  }
  function noiseBuf(sec) {
    const len = ctx.sampleRate * sec, b = ctx.createBuffer(1, len, ctx.sampleRate), d = b.getChannelData(0);
    for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
    return b;
  }

  function stopMusic(fade) {
    clearInterval(sparkleTimer); clearInterval(sonarTimer); sparkleTimer = sonarTimer = null;
    if (!cur) return;
    const c = cur; cur = null;
    const t = ctx.currentTime;
    c.out.gain.cancelScheduledValues(t); c.out.gain.setValueAtTime(c.out.gain.value, t); c.out.gain.linearRampToValueAtTime(0, t + fade);
    setTimeout(() => c.nodes.forEach(n => { try { n.stop(); } catch (e) {} }), fade * 1000 + 200);
  }

  function music(name) {
    if (name === curName) return;
    curName = name;
    if (!ctx || !on || sleeping) return;                  // Ton aus/im Hintergrund: nur merken, nichts erzeugen
    stopMusic(3);
    const m = MOODS[name];
    if (!m) return;
    const t = ctx.currentTime, out = ctx.createGain(), nodes = [];
    out.gain.value = 0; out.gain.linearRampToValueAtTime(m.gain, t + 4); out.connect(musicBus);
    const filt = ctx.createBiquadFilter(); filt.type = "lowpass"; filt.frequency.value = m.cut; filt.Q.value = 0.7; filt.connect(out);
    const lfo = ctx.createOscillator(), lg = ctx.createGain(); lfo.frequency.value = 0.07; lg.gain.value = m.cut * 0.35;
    lfo.connect(lg).connect(filt.frequency); lfo.start(); nodes.push(lfo);
    let dest = filt;
    if (m.pulse) {
      const pg = ctx.createGain(); pg.gain.value = 0.6; pg.connect(filt);
      const po = ctx.createOscillator(), pa = ctx.createGain(); po.frequency.value = m.pulse; pa.gain.value = 0.4;
      po.connect(pa).connect(pg.gain); po.start(); nodes.push(po); dest = pg;
    }
    m.chord.forEach((note, i) => {
      [-1, 1].forEach(det => {
        const o = ctx.createOscillator(); o.type = m.wave; o.frequency.value = N(note); o.detune.value = det * (6 + i);
        const g = ctx.createGain(); g.gain.value = 0.11 / m.chord.length * (i === 0 ? 1.6 : 1);
        if (m.drift) { const d = ctx.createOscillator(), dg = ctx.createGain(); d.frequency.value = 0.05 + i * 0.03; dg.gain.value = m.drift; d.connect(dg).connect(o.detune); d.start(); nodes.push(d); }
        if (m.choir) {
          const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.frequency.value = [700, 1100, 900, 1200][i % 4]; bp.Q.value = 4;
          const vib = ctx.createOscillator(), vg = ctx.createGain(); vib.frequency.value = 5 + i * 0.3; vg.gain.value = 9;
          vib.connect(vg).connect(o.detune); vib.start(); nodes.push(vib);
          o.connect(bp).connect(g); g.gain.value *= 4;
        } else o.connect(g);
        g.connect(dest); o.start(); nodes.push(o);
      });
    });
    cur = { out, nodes };
    if (m.scale) sparkleTimer = setInterval(() => { if (Math.random() < 0.7) bell(N(m.scale[Math.floor(Math.random() * m.scale.length)]), 0.05, 2.5); }, m.spark);
    if (m.sonar) sonarTimer = setInterval(() => sfx("sonar"), m.sonar);
    if (m.whale) sonarTimer = setInterval(() => { if (Math.random() < 0.6) sfx("wal"); }, 13000);
  }

  function bell(freq, vol, dur, bus) {
    if (!ctx) return;
    const t = ctx.currentTime, o = ctx.createOscillator(), g = ctx.createGain();
    o.type = "sine"; o.frequency.value = freq;
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(vol, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(bus || musicBus); o.start(t); o.stop(t + dur + 0.1);
  }
  function tone(type, f0, f1, vol, dur, delay) {
    const t = ctx.currentTime + (delay || 0), o = ctx.createOscillator(), g = ctx.createGain();
    o.type = type; o.frequency.setValueAtTime(f0, t); if (f1 !== f0) o.frequency.exponentialRampToValueAtTime(f1, t + dur);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(vol, t + 0.01); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(sfxBus); o.start(t); o.stop(t + dur + 0.05);
  }
  function noise(dur, ftype, freq, q, vol, delay) {
    const t = ctx.currentTime + (delay || 0), s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
    s.buffer = noiseBuf(dur); f.type = ftype; f.frequency.value = freq; f.Q.value = q;
    g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    s.connect(f).connect(g).connect(sfxBus); s.start(t);
  }

  const SFX = {
    sonar: () => { tone("sine", 1250, 1150, 0.35, 1.4); tone("sine", 1250, 1150, 0.08, 1.4, 0.9); },
    blasen: () => { for (let i = 0; i < 9; i++) tone("sine", 300 + Math.random() * 300, 900 + Math.random() * 700, 0.08, 0.12, i * 0.07 + Math.random() * 0.05); },
    funk: () => { noise(0.7, "bandpass", 1800, 0.8, 0.25); tone("square", 880, 880, 0.04, 0.08, 0.75); tone("square", 1320, 1320, 0.04, 0.08, 0.85); },
    klick: () => tone("square", 2000, 1200, 0.08, 0.04),
    metall: () => { noise(1.6, "bandpass", 180, 12, 0.5); tone("sawtooth", 90, 55, 0.1, 1.6); },
    luke: () => { tone("sine", 70, 40, 0.6, 0.6); noise(0.25, "lowpass", 600, 1, 0.3); },
    alarm: () => { for (let i = 0; i < 3; i++) { tone("square", 660, 660, 0.06, 0.25, i * 0.5); tone("square", 520, 520, 0.06, 0.25, i * 0.5 + 0.25); } },
    erfolg: () => [60, 64, 67, 72].forEach((n, i) => tone("triangle", N(n + 12), N(n + 12), 0.15, 0.5, i * 0.09)),
    fehler: () => { tone("square", 200, 150, 0.06, 0.25); },
    wal: () => { const t = ctx.currentTime, o = ctx.createOscillator(), g = ctx.createGain(), f = ctx.createBiquadFilter();
      o.type = "sawtooth"; f.type = "lowpass"; f.frequency.value = 700;
      o.frequency.setValueAtTime(140, t); o.frequency.exponentialRampToValueAtTime(380, t + 1.4); o.frequency.exponentialRampToValueAtTime(110, t + 3.4);
      g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.18, t + 0.6); g.gain.linearRampToValueAtTime(0, t + 3.6);
      o.connect(f).connect(g).connect(sfxBus); o.start(t); o.stop(t + 3.8); },
    motor: () => { noise(2.2, "lowpass", 120, 2, 0.6); tone("sawtooth", 45, 60, 0.12, 2.2); },
    chor: () => [62, 65, 69].forEach((n, i) => { const t = ctx.currentTime, o = ctx.createOscillator(), g = ctx.createGain(), bp = ctx.createBiquadFilter();
      o.type = "sawtooth"; o.frequency.value = N(n); bp.type = "bandpass"; bp.frequency.value = 800 + i * 200; bp.Q.value = 5;
      g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.25, t + 1.5); g.gain.linearRampToValueAtTime(0, t + 4);
      o.connect(bp).connect(g).connect(sfxBus); o.start(t); o.stop(t + 4.2); }),
    seite: () => noise(0.18, "highpass", 3000, 0.5, 0.15),
    herz: () => { tone("sine", 60, 50, 0.5, 0.18); tone("sine", 60, 50, 0.4, 0.18, 0.25); },
    tropfen: () => tone("sine", 1400, 500, 0.15, 0.18),
  };
  function sfx(name) {
    if (!ctx || !on || sleeping) return;
    const f = SFX[name]; if (f) try { f(); } catch (e) {}
  }

  // Morsezeichen abspielen: gibt die Dauer in ms zurück; onLight(true/false) für die Lampe
  const MORSE = { A: ".-", B: "-...", C: "-.-.", D: "-..", E: ".", F: "..-.", G: "--.", H: "....", I: "..", J: ".---", K: "-.-", L: ".-..", M: "--",
    N: "-.", O: "---", P: ".--.", Q: "--.-", R: ".-.", S: "...", T: "-", U: "..-", V: "...-", W: ".--", X: "-..-", Y: "-.--", Z: "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----." };
  let morseTimers = [];
  function morse(text, unit, onLight) {
    morseTimers.forEach(clearTimeout); morseTimers = [];
    let t = 0;
    const events = [];
    text.toUpperCase().split("").forEach(ch => {
      if (ch === " ") { t += unit * 4; return; }
      (MORSE[ch] || "").split("").forEach(sym => { const d = sym === "." ? unit : unit * 3; events.push([t, d]); t += d + unit; });
      t += unit * 2;
    });
    events.forEach(([start, d]) => {
      morseTimers.push(setTimeout(() => { onLight && onLight(true); if (ctx && on) tone("sine", 620, 620, 0.25, d / 1000); }, start));
      morseTimers.push(setTimeout(() => onLight && onLight(false), start + d));
    });
    return t;
  }
  function stopMorse() { morseTimers.forEach(clearTimeout); morseTimers = []; }

  function setOn(v) {
    on = !!v;
    if (!on) {
      // Ton aus heißt wirklich aus: Musik anhalten und die Klangerzeugung schlafen legen (spart Akku)
      if (master) { master.gain.cancelScheduledValues(ctx.currentTime); master.gain.setValueAtTime(master.gain.value, ctx.currentTime); master.gain.linearRampToValueAtTime(0, ctx.currentTime + 0.25); }
      const name = curName;
      setTimeout(() => { if (on) return; halt(); curName = name; if (ctx && ctx.state === "running") ctx.suspend().catch(() => {}); }, 300);
      try { if (unlockEl) unlockEl.pause(); } catch (e) {}
      try { if (navigator.audioSession) navigator.audioSession.type = "auto"; } catch (e) {}
      return;
    }
    unlock();
    if (!ctx || sleeping) return;
    ctx.resume().then(() => {
      master.gain.cancelScheduledValues(ctx.currentTime); master.gain.setValueAtTime(0, ctx.currentTime); master.gain.linearRampToValueAtTime(0.9, ctx.currentTime + 0.3);
      if (!cur && curName) { const n = curName; curName = ""; music(n); }
    }).catch(() => {});
  }
  function setSilentOk(v) {
    silentOk = !!v;
    if (!silentOk) { try { if (unlockEl) unlockEl.pause(); } catch (e) {} }
    unlock();
  }

  // Orgelpfeifen für die Klangfolge: Töne einer Pentatonik (tief links, hoch rechts)
  const PIPES = [196, 220, 262, 294, 330, 392, 440];
  function note(i, dur) {
    if (!ctx || !on) return;
    const f = PIPES[Math.max(0, Math.min(PIPES.length - 1, i - 1))];
    bell(f, 0.22, dur || 0.9, sfxBus); bell(f * 2, 0.06, (dur || 0.9) * 0.7, sfxBus); bell(f * 3, 0.025, (dur || 0.9) * 0.5, sfxBus);
  }

  window.StoryAudio = { init, running, music, sfx, morse, stopMorse, setOn, isOn: () => on, MORSE, note, setSilentOk, isAsleep: () => sleeping };
})();
