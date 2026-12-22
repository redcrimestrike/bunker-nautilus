/* Storymode „Nautilus Deeper than ever: A story“ – Spiel-Engine.
   Spielt die Welt aus /story/world ab (vom Pi aus myweb/story/*.txt erzeugt), speichert den Spielstand am Pi. */
(function () {
  "use strict";
  const $ = s => document.querySelector(s);
  // Sprache: im öffentlichen Nautilus liefert /i18n.js T() und die Übersetzungen, sonst bleibt alles Deutsch
  const T = window.T || ((s, v) => { for (const k in (v || {})) s = s.split("{" + k + "}").join(v[k]); return s; });
  const EN = window.__L === "en", SPR = EN ? "en" : "de", LOC = EN ? "en-GB" : "de-DE", qu = s => EN ? "“" + s + "”" : "„" + s + "“";
  const kapN = n => n === 0 ? T("Prolog") : T("Kapitel {n}", { n });
  const A = window.StoryAudio, ART = window.StoryArt;
  const TEIL = +(document.body.dataset.teil || 1), Q = TEIL > 1 ? "?teil=" + TEIL : "";      // Teil 2 hat eigene Welt und eigenen Spielstand
  const MEER = TEIL > 1 ? window.Meer : null, EV = TEIL > 1 ? window.Ereignisse : null, HULL = 5;
  const BASE_E = 6;
  const maxE = () => BASE_E + ((S && S.emax) || 0);
  const RESERVE = 6;          // Reservebatterie: springt an, wenn die Hauptbatterie leer ist
  const DIST = 13;            // so viele Kartenpunkte kostet ein Energiebalken Fahrt
  let ended = false, lastEnde = null;
  const TEMPO = { langsam: 28, normal: 55, schnell: 120, sofort: 0 };
  let W = null, S = null, VORHER = null;

  // ---------- Versiegelte Kammern (story/nautilus.sealed – Krypto in static/story/siegel.js) ----------
  // Die Geschichte liegt in Kammern: Start, Akt 1–5 (Schlüsselkette), eine verborgene Kammer (Lösungswort), Zeitkapsel (Funkspruch).
  // Geöffnet wird erst, wenn man dort ankommt; die Schlüssel geöffneter Kammern merkt sich der Spielstand.
  let B = null;                                        // Basis: Kette, Zählwerte, Zeitkapsel – ohne Inhalte
  const KAM = {}, KEYS = {}, VERW = {}, EIN = {};      // geöffnet · bekannte Schlüssel · Szene → Kammer · Einstiegsszenen
  function emptyWorld(src) {
    return { title: B.titel, kapitaen: src.kapitaen, kapitaen_bild: src.kapitaen_bild, start: null,
      figuren: {}, kapitel: {}, quests: {}, nachholen: [], akte: [], orte: {}, raetsel: {}, kodex: {}, abzeichen: {}, enden: {},
      gegenstaende: {}, bauteile: {}, ladestationen: {}, bordchat: [], leerlauf: {}, szenen: {}, ereignisse: {}, begegnungen: [] };
  }
  function mergeChamber(kid, p) {
    const w = p.welt;
    for (const k of Object.keys(w)) {
      if (Array.isArray(w[k])) W[k] = (W[k] || []).concat(w[k]);
      else if (w[k] && typeof w[k] === "object") W[k] = Object.assign(W[k] || {}, w[k]);
      else if (w[k] != null) W[k] = w[k];
    }
    Object.assign(VERW, p.verweise || {});
    for (const [k, v] of Object.entries(p.schluessel || {})) KEYS[k] = Siegel.fromB64(v);
    if (p.einstieg) EIN[kid] = p.einstieg;
    KAM[kid] = true;
  }
  async function openChamber(kid, key, retry) {
    if (KAM[kid]) return true;
    if (!B || !B.kammern[kid]) return false;
    const i = B.kette.indexOf(kid);
    if (!key) {
      key = KEYS[kid] || (S && S.kammern && S.kammern[kid] ? Siegel.fromB64(S.kammern[kid]) : null);
      if (!key && i === 0) key = Siegel.startKey(B.salt);
      if (!key && i > 0) { if (!(await openChamber(B.kette[i - 1]))) return false; key = KEYS[kid]; }   // über die Kette
      if (!key) return false;
    }
    const p = await Siegel.open(key, B.kammern[kid]);
    if (!p) {
      if (!retry && S && S.kammern && S.kammern[kid]) { delete S.kammern[kid]; delete KEYS[kid]; return openChamber(kid, null, true); }
      return false;
    }
    mergeChamber(kid, p);
    if (S) { S.kammern = S.kammern || {}; S.kammern[kid] = Siegel.toB64(key); remember(); }
    return true;
  }
  // Was „An Bord“ (Dashboard) anzeigen darf: Namen nur von dem, was man schon hat – der Server kennt die Inhalte nicht
  function remember() {
    if (!S) return;
    const a = S.anzeige = S.anzeige || {};
    a.enden = a.enden || {}; a.abzeichen = a.abzeichen || {};
    S.enden.forEach(e => { if (W.enden[e]) a.enden[e] = W.enden[e].name; });
    S.abzeichen.forEach(b => { const z = W.abzeichen[b]; if (z) a.abzeichen[b] = [z.symbol, z.name, z.text, z.versteckt ? 1 : 0]; });
    if (W.kapitel[String(S.kapitel)]) a.kapitel = W.kapitel[String(S.kapitel)];
  }

  // ---------- Hilfen ----------
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
  // Name des Kapitäns: im Menü einstellbar, sonst der Name aus der Einrichtung (Platzhalter {name} in der Geschichte)
  function capName() { return ((S && S.einstellungen && S.einstellungen.name) || (W && W.kapitaen) || "Nemo").trim(); }
  function fmt(s) { return esc(String(s == null ? "" : s).replace(/\{name\}/g, capName())).replace(/_([^_]+)_/g, "<em>$1</em>"); }
  function h(tag, attrs, html) {
    const e = document.createElement(tag);
    for (const k in (attrs || {})) { if (k === "on") for (const ev in attrs.on) e.addEventListener(ev, attrs.on[ev]); else if (k === "cls") e.className = attrs[k]; else e.setAttribute(k, attrs[k]); }
    if (html != null) e.innerHTML = html;
    return e;
  }
  function figName(id) { return id === "du" ? T("Kapitän {name}", { name: capName() }) : (W.figuren[id] ? W.figuren[id].name : id); }
  function portraitOf(id, mood) {
    if (id === "du") return ART.portrait({ farbe: "#2d5d8f", merkmal: "kapitaen bart" }, W.kapitaen_bild || "kapitaen", mood);
    return W.figuren[id] ? ART.portrait(W.figuren[id], id, mood) : "";
  }

  // ---------- Spielstand ----------
  function fresh(keep) {
    keep = keep || {};
    const f0 = {}, alt = VORHER || {};                      // Teil 2 weiß, welche Enden in Teil 1 gefunden wurden
    (alt.enden || []).forEach(e => { f0["t1_" + e] = 1; }); (alt.flags || []).forEach(f => { f0["t1_" + f] = 1; });
    return { v: 1, sprache: SPR, szene: null, idx: 0, hub: false, flags: f0, trust: {}, items: [], energie: BASE_E, reserve: RESERVE, quests: {}, kodex: [], teile: 0, gebaut: [], emax: 0, bordchat: [], rumpf: HULL, ereignisse: {}, begegnet: {},
      abzeichen: keep.abzeichen || [], enden: keep.enden || [], kammern: keep.kammern || {}, anzeige: keep.anzeige || {}, besucht: {}, kapitel: 0, raetsel: {}, orte: [], ort: null,
      weiter: null, resume: null, log: [], einstellungen: Object.assign({ ton: true, tempo: "normal" }, alt.einstellungen || {}, keep.einstellungen || {}),
      begonnen: new Date().toISOString() };
  }
  let saveTimer = null, saving = false, dirty = false;
  function saveSoon() { dirty = true; clearTimeout(saveTimer); saveTimer = setTimeout(save, 1200); }
  function save(keepalive) {
    clearTimeout(saveTimer);
    if (!S || !dirty || (saving && !keepalive)) return;
    dirty = false; saving = true;
    if (S.log.length > 300) S.log = S.log.slice(-300);
    fetch("/story/save" + Q, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(S), keepalive: !!keepalive })
      .then(r => { if (!r.ok) throw new Error(r.status); $("#savedot").classList.remove("err"); return r.json(); })
      .then(j => { if (j && j.teil2) toast(T("🔓 Dein erstes Ende! Teil 2 ist jetzt offen – am Titelbild oder bei „An Bord“."), "gold"); if (j && j.kiste) toast(T("🏆 Alle Enden! Eine epische Schatzkiste wartet in Deiner Tauch-Welt bei den Gewohnheiten."), "gold"); })
      .catch(() => { dirty = true; $("#savedot").classList.add("err"); })
      .finally(() => { saving = false; });
  }
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") save(true); });
  window.addEventListener("pagehide", () => save(true));

  // Spielstand aus der anderen Sprache: Texte, die im Spielstand stehen (Aufträge, Verlauf, Gespräche), auf die aktuelle umstellen
  function sprachWechsel() {
    if ((S.sprache || "de") === SPR) { S.sprache = SPR; return; }
    S.sprache = SPR; S.log = []; S.bordchat = [];
    Object.keys(S.quests).forEach(q => { if (W.quests[q]) S.quests[q].ziel = W.quests[q].ziel; });
    const neu = effs => (effs || []).forEach(e => { if (e[0] === "ziel" && S.quests[e[1]]) S.quests[e[1]].ziel = e[2]; });
    Object.keys(W.szenen).filter(id => S.besucht[id]).forEach(id => W.szenen[id].steps.forEach(st => neu(st.eff)));
    (S.gebaut || []).forEach(b => W.bauteile[b] && neu(W.bauteile[b].eff));
    dirty = true;
  }

  // Reparatur: Beim Einbau des Tiefenkerns gingen früher Ort und Auftrag verloren (Kammer noch zu) – fehlende Wirkungen nachholen
  function bauteileNachtragen() {
    (S.gebaut || []).forEach(b => ((W.bauteile[b] || {}).eff || []).forEach(e => {
      if (e[0] === "ort" && W.orte[e[1]]) addOnce(S.orte, e[1]);
      if (e[0] === "quest" && W.quests[e[1]] && !S.quests[e[1]]) { S.quests[e[1]] = { ziel: W.quests[e[1]].ziel, done: false }; dirty = true; }
      if (e[0] === "abzeichen" && W.abzeichen[e[1]]) addOnce(S.abzeichen, e[1]);
    }));
  }

  // ---------- Bedingungen und Wirkungen ----------
  function cmp(a, op, b) { return op === ">=" ? a >= b : op === "<=" ? a <= b : op === ">" ? a > b : op === "<" ? a < b : op === "!=" ? a !== b : a === b; }
  function check(conds) {
    return (conds || []).every(c => {
      switch (c[0]) {
        case "flag": return !!S.flags[c[1]];
        case "nicht": return !S.flags[c[1]];
        case "item": return S.items.indexOf(c[1]) >= 0;
        case "vertrauen": return cmp(S.trust[c[1]] || 0, c[2], c[3]);
        case "energie": return cmp(total(), c[2], c[3]);
        case "heimweg": return cmp(total() - homeCost(S.ort), c[2], c[3]);
        case "rumpf": return cmp(S.rumpf == null ? HULL : S.rumpf, c[2], c[3]);
        case "kapitel": return cmp(S.kapitel, c[2], c[3]);
        case "besuche": return cmp(S.besucht[c[1]] || 0, c[2], c[3]);
        case "besucht": return !!S.besucht[c[1]];
        case "gelöst": return !!(S.raetsel[c[1]] && S.raetsel[c[1]].geloest);
        case "quest": return !!S.quests[c[1]] && !S.quests[c[1]].done;
        case "erledigt": return !!S.quests[c[1]] && S.quests[c[1]].done;
        case "gebaut": return (S.gebaut || []).indexOf(c[1]) >= 0;
        case "teile": return cmp(S.teile || 0, c[2], c[3]);
      }
      return false;
    });
  }
  function addOnce(arr, v) { if (arr.indexOf(v) >= 0) return false; arr.push(v); return true; }
  function apply(effs) {
    (effs || []).forEach(e => {
      const [k, a, b] = e;
      switch (k) {
        case "flag": S.flags[a] = 1; break;
        case "kein": delete S.flags[a]; break;
        case "vertrauen": {
          S.trust[a] = Math.max(-5, Math.min(10, (S.trust[a] || 0) + b));
          toast(b > 0 ? T("♥ {name} wird sich das merken.", { name: figName(a) }) : T("💔 {name} ist enttäuscht.", { name: figName(a) }), "soft");
          break;
        }
        case "item": if (addOnce(S.items, a)) { const g = W.gegenstaende[a]; toast(T("{symbol} Erhalten: {name}", g)); A.sfx("klick"); } break;
        case "weg": S.items = S.items.filter(x => x !== a); break;
        case "energie":
          if (a === "voll") { S.energie = maxE(); S.reserve = RESERVE; }
          else if (a > 0) S.energie = Math.min(maxE(), S.energie + a);
          else spend(-a);
          drawEnergy(); break;
        case "rumpf": {
          const v = S.rumpf == null ? HULL : S.rumpf; S.rumpf = a === "voll" ? HULL : Math.max(0, Math.min(HULL, v + a));
          if (S.rumpf < v) toast(T("🛡 Die Hülle hat etwas abbekommen ({n} von {max}).", { n: S.rumpf, max: HULL }), "warn"); else if (S.rumpf > v && a !== "voll") toast(T("🛡 Hülle geflickt ({n} von {max}).", { n: S.rumpf, max: HULL }));
          drawHull(); break;
        }
        case "spielende": ended = true; break;
        case "teile": S.teile = Math.max(0, (S.teile || 0) + a); if (a > 0) { toast(T("🔩 +{n} Bauteile für die Werkstatt", { n: a })); A.sfx("metall"); } break;
        case "energiemax": S.emax = (S.emax || 0) + a; S.energie = Math.min(maxE(), S.energie + Math.max(0, a)); drawEnergy(); break;
        case "quest": if (!S.quests[a]) { S.quests[a] = { ziel: W.quests[a].ziel, done: false }; toast(T("📜 Neuer Auftrag: {titel}", W.quests[a])); A.sfx("seite"); } break;
        case "erledigt": if (S.quests[a] && !S.quests[a].done) { S.quests[a].done = true; toast(T("✔ Erledigt: {titel}", W.quests[a])); A.sfx("erfolg"); }
          else if (!S.quests[a]) S.quests[a] = { ziel: W.quests[a].ziel, done: true }; break;
        case "ziel": if (S.quests[a]) S.quests[a].ziel = b; else S.quests[a] = { ziel: b, done: false }; break;
        case "kodex": if (addOnce(S.kodex, a)) { toast(T("📖 Kodex: {name}", W.kodex[a] || { name: a })); A.sfx("seite"); } break;
        case "abzeichen": if (addOnce(S.abzeichen, a)) { const z = W.abzeichen[a] || { symbol: "🏅", name: a }; toast(T("{symbol} Abzeichen: {name}", z), "gold"); A.sfx("erfolg"); } break;
        case "ende": { const fresh = addOnce(S.enden, a); lastEnde = a; if (!effs.some(x => x[0] === "spielende")) endCard(a, fresh);
          if (W.abzeichen.a_alle_enden && S.enden.length >= (B ? B.enden_gesamt : Object.keys(W.enden).length) && S.abzeichen.indexOf("a_alle_enden") < 0) {
            apply([["abzeichen", "a_alle_enden"]]); trophyNow = true;
            if (!effs.some(x => x[0] === "spielende")) cardQueue.push(trophyCard);
          }
          break; }
        case "weiter": S.weiter = a === "-" ? null : a; break;
        case "ort": if (addOnce(S.orte, a)) toast(T("🗺 Neu auf der Seekarte: {name}", W.orte[a])); if (!S.ort) S.ort = a; break;
        case "kapitel": if (a > S.kapitel || (a === 0 && !S.kapitel)) { S.kapitel = a; chapterCard(a); } break;
      }
    });
    remember();
    saveSoon();
  }

  // ---------- Bühne ----------
  let bgName = "";
  function setBg(name) {
    if (!name || name === bgName) return;
    bgName = name; if (S && name !== "titel") S.bg = name;                 // fürs Weiterspielen nach dem Schließen
    const layers = document.querySelectorAll(".bg-layer");
    const front = layers[0].classList.contains("on") ? layers[1] : layers[0], back = front === layers[0] ? layers[1] : layers[0];
    front.innerHTML = ART.bg(name);
    front.classList.add("on"); back.classList.remove("on");
    if (MEER) MEER.look(ART.innen && ART.innen[name] ? "drinnen" : name);
    Snow.mode(TEIL > 1 && /^(ruhe|morgen|hafen|kneipe|gang)$/.test(name) ? 0 : /^(brücke|funkraum|labor|maschine|kabine|hafen)$/.test(name) ? 0.25 : 1);
  }
  // Bühneneffekte (Teil 2): kurze (Beben, Blitz, Puls) und bleibende (Alarm, Dunkel, Stille, Riss, Wasser) bis „hell“ bzw. „ruhe“
  const FX_KURZ = { beben: 750, blitz: 750, puls: 3400 }, FX_AN = ["alarm", "dunkel", "stille", "riss", "wasser"];
  function fx(name) {
    const c = document.body.classList;
    if (name === "ruhe") { FX_AN.forEach(f => c.remove("fx-" + f)); if (MEER) MEER.freeze(false); return; }
    if (name === "hell") { c.remove("fx-dunkel"); c.remove("fx-alarm"); return; }
    if (FX_KURZ[name]) { c.remove("fx-" + name); void document.body.offsetWidth; c.add("fx-" + name); setTimeout(() => c.remove("fx-" + name), FX_KURZ[name]);
      if (name === "beben") { try { if (navigator.vibrate) navigator.vibrate([60, 40, 90]); } catch (e) {} } return; }
    c.add("fx-" + name); if (name === "stille" && MEER) MEER.freeze(true);
  }
  function drawHull() {
    const b = $("#hull"); if (!b) return;
    const v = S.rumpf == null ? HULL : S.rumpf;
    b.textContent = "🛡 " + v; b.title = T("Hülle: {n} von {max}", { n: v, max: HULL }); b.className = v <= 1 ? "krit" : v <= 3 ? "warn" : "";
  }
  function setMusic(name) { if (name) { A.music(name); if (S) S.musik = name; } }

  function toast(text, kind) {
    const t = h("div", { cls: "toast " + (kind || "") }, esc(text));
    $("#toasts").appendChild(t);
    setTimeout(() => t.classList.add("out"), 2800);
    setTimeout(() => t.remove(), 3400);
  }
  // ---------- Energie: Hauptbatterie + Reserve, Fahrtkosten nach Entfernung ----------
  function total() { return S.energie + (S.reserve || 0); }
  function spend(n) {
    const fromMain = Math.min(S.energie, n), wasMain = S.energie > 0;
    S.energie -= fromMain;
    if (n > fromMain) {
      S.reserve = Math.max(0, (S.reserve || 0) - (n - fromMain));
      if (wasMain || !S.flags._reserve_hinweis) { toast(T("🔋 Hauptbatterie leer – die Reserve übernimmt."), "warn"); S.flags._reserve_hinweis = 1; }
    }
  }
  function costTo(a, b) {
    if (!a || !b || a === b || !W.orte[a] || !W.orte[b]) return 0;
    const p = W.orte[a], q = W.orte[b];
    return Math.max(1, Math.ceil(Math.hypot(p.x - q.x, p.y - q.y) / DIST));
  }
  function stations() {
    return Object.keys(W.ladestationen || {}).filter(o => S.orte.indexOf(o) >= 0 && check(W.ladestationen[o]));
  }
  function homeCost(from) {
    const st = stations();
    if (!st.length || st.indexOf(from) >= 0) return 0;
    return Math.min(...st.map(o => costTo(from, o)));
  }
  function drawEnergy() {
    const box = $("#energy");
    box.innerHTML = Array.from({ length: maxE() }, (_, i) => `<i class="${i < S.energie ? "on" : ""}"></i>`).join("") +
      `<em></em>` + Array.from({ length: RESERVE }, (_, i) => `<i class="res${i < (S.reserve || 0) ? " on" : ""}"></i>`).join("");
    box.title = T("Hauptbatterie {n} von {max} · Reserve {r} von {rmax}", { n: S.energie, max: maxE(), r: S.reserve || 0, rmax: RESERVE });
    box.classList.toggle("low", S.energie === 0);
  }
  // Kleine Nautilus als Zierde (dieselbe Form wie im Intro und im Logo)
  const SUB_ICON = `<svg class="cd-sub" viewBox="104 68 118 72" aria-hidden="true"><g fill="currentColor">` +
    `<path d="M158 88V75.5h-6.5M167 88V71" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/>` +
    `<path d="M194 104.5L204.5 94H209L206.5 109ZM194 126.5L204.5 137H209L206.5 122Z"/>` +
    `<path d="M137 101.5C138 94 141 88.5 148 87.5H163C168 87.5 171 90 173.5 95L177 101.5Z"/>` +
    `<path d="M108 116C108 105.5 119 100.5 135 100.5H181C193 100.5 203 105 211 112.2C213 114 213 116.6 211 118.4C203 125 193 129.5 181 129.5H135C119 129.5 108 126.5 108 116Z"/>` +
    `<ellipse cx="214.6" cy="111" rx="1.8" ry="4.4"/><ellipse cx="214.6" cy="119" rx="1.8" ry="4.4"/></g>` +
    `<g fill="#01060d">${[129, 145, 161, 177].map(x => `<circle cx="${x}" cy="115" r="3.2"/>`).join("")}</g></svg>`;
  const ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII"];
  function actOf(n) { let a = 0; (W.akte || []).forEach(x => { if (n >= x.ab) a = x.nr; }); return a; }
  let afterCard = null;
  function showCard(html, cls) {
    const c = $("#card");
    c.className = cls || ""; c.innerHTML = html;
    c.hidden = false;
    clearTimeout(autoTimer);
  }
  function chapterCard(n) {
    const act = actOf(n), opens = act && (W.akte || []).some(x => x.ab === n);
    const name = esc(W.kapitel[String(n)] || "");
    showCard(`<div class="cd">` +
      (opens ? `<div class="cd-act"><small>${T("Akt")}</small><i>${ROMAN[act] || act}</i></div>` : act ? `<small class="cd-top">${T("Akt")} ${ROMAN[act] || act}</small>` : "") +
      `<div class="cd-rule"><span></span>${SUB_ICON}<span></span></div>` +
      `<small class="cd-kap">${kapN(n)}</small><b>${name}</b>` +
      `<em>${T("Tippen zum Weiterspielen")}</em></div>`, opens ? "act" : "");
    // Der Titel des ersten Kapitels eines Akts liegt in dessen Kammer – die ist hier manchmal noch zu
    if (!name && act && B && B.kette[act] && !KAM[B.kette[act]]) openChamber(B.kette[act]).then(ok => {
      const s = W.kapitel[String(n)]; if (!ok || !s || S.kapitel !== n) return;
      const b = $("#card .cd > b"); if (b && !$("#card").hidden) b.textContent = s;
      $("#chap").textContent += s;
    });
    A.sfx("chor");
    $("#chap").textContent = (n > 0 && act ? T("Akt") + " " + (ROMAN[act] || act) + " · " : "") + kapN(n) + " · " + (W.kapitel[String(n)] || "");
  }
  function endCard(id, first) {
    const e = W.enden[id];
    showCard(`<div class="cd"><small class="cd-top">${T("Ende")}</small><div class="cd-rule"><span></span>${SUB_ICON}<span></span></div>` +
      `<b>${esc(e.name)}</b><p class="cd-quote">${qu(esc(e.hinweis))}</p>` +
      `<em>${first ? T("🌑 Neues Ende freigeschaltet") + " · " : ""}${T("Tippen zum Weiterspielen")}</em></div>`, "end");
    A.sfx("chor");
  }
  // Alle Enden gefunden: große Karte mit der echten Kiste (kommt nach der Endkarte bzw. im schwarzen Bildschirm)
  let cardQueue = [], trophyNow = false;
  const TROPHY_HTML = `<div class="cd trophy-in"><div class="tr-cup">🏆</div><small class="cd-top">${T("Alle Enden gefunden")}</small>` +
    `<div class="cd-rule"><span></span>${SUB_ICON}<span></span></div>` +
    `<b>Deeper than ever${TEIL > 1 ? " 2" : ""}</b><p class="tr-text">${T("Du hast jedes Ende dieser Geschichte gefunden – auch die versteckten. Danke, Kapitän.")}</p>` +
    `<div class="tr-gift"><span class="tr-chest">🎁</span><div><strong>${T("Eine epische Schatzkiste")}</strong><small>${T("wartet jetzt in Deiner echten Tauch-Welt bei den Gewohnheiten. Dreimal antippen – vielleicht wird sie noch wertvoller.")}</small></div></div>` +
    `<a class="btn primary tr-go" href="/#gewohnheiten">${T("🎁 Zur Kiste")}</a><em>${T("Tippen zum Weiterspielen")}</em></div>`;
  function trophyCard() { showCard(TROPHY_HTML, "trophy"); A.sfx("erfolg"); setTimeout(() => A.sfx("chor"), 600); }
  // Erst nach dem Antippen geht die Szene weiter – vorher läuft darunter kein Text los
  $("#card").addEventListener("click", () => {
    const c = $("#card");
    if (c.classList.contains("out")) return;
    A.init(); c.classList.add("out");
    setTimeout(() => {
      c.hidden = true; c.classList.remove("out");
      if (cardQueue.length) { cardQueue.shift()(); return; }         // noch eine Karte (z. B. „Alle Enden“)
      const f = afterCard; afterCard = null; if (f) f();
    }, 450);
  });

  // ---------- Szenen abspielen ----------
  let waitTap = null, typing = null;
  function play(id, resumeIdx) {
    if (id === "brücke") return hub();
    if (id === "fahrt") { const z = S.nachFahrt; S.nachFahrt = null; fx("ruhe"); return z && z !== "fahrt" ? play(z) : hub(); }   // Begegnung vorbei: weiter zum Ziel
    if (!W.szenen[id] && VERW[id] && !KAM[VERW[id]]) {
      openChamber(VERW[id]).then(ok => { if (ok && W.szenen[id]) play(id, resumeIdx); else { toast(T("🔒 Diese Tür ist noch verschlossen.")); hub(); } });
      return;
    }
    const sc = W.szenen[id];
    if (!sc) { toast(T("Szene fehlt: {id}", { id })); return hub(); }
    closePanel(); $("#hub").hidden = true; $("#dlg").hidden = false;
    S.hub = false; S.szene = id;
    if (resumeIdx == null) { S.idx = 0; S.besucht[id] = (S.besucht[id] || 0) + 1; }
    else S.idx = resumeIdx;
    let bg = sc.bg, mu = sc.musik;
    for (let i = 0; i < S.idx && i < sc.steps.length; i++) { const st = sc.steps[i]; if (st.t === "bg") bg = st.name; if (st.t === "musik") mu = st.name; }
    if (resumeIdx != null) { bg = bg || S.bg; mu = mu || S.musik; }
    setBg(bg || bgName || "tiefe"); setMusic(mu);
    run();
  }
  function go(to) { stopZeit(); if (to === "brücke") hub(); else play(to); }
  function run() {
    if (ended) return gameOver();
    const sc = W.szenen[S.szene];
    while (S.idx < sc.steps.length) {
      if (ended) return gameOver();
      if (!$("#card").hidden) { afterCard = run; return; }       // Kapitelkarte steht: erst nach dem Tippen weiter
      const st = sc.steps[S.idx];
      switch (st.t) {
        case "say": return say(st);
        case "choice": return choice(st);
        case "puzzle": return puzzle(st);
        case "eff": apply(st.eff); S.idx++; if (ended) return gameOver(); break;
        case "jump": if (check(st.wenn)) return go(st.to); S.idx++; break;
        case "sfx": A.sfx(st.name); S.idx++; break;
        case "bg": setBg(st.name); S.idx++; break;
        case "musik": setMusic(st.name); S.idx++; break;
        case "fx": fx(st.name); S.idx++; break;
        case "event": return ereignis(st);
        case "zeit": S.idx++; break;                                  // gilt für die Antworten danach, siehe choice()
        default: S.idx++;
      }
    }
    hub();
  }
  function say(st) {
    saveSoon();
    S.log.push([st.who, st.text]);
    const box = $("#dlg"), who = st.who;
    box.className = "dlg " + (who ? (who === "du" ? "me" : "talk") : "narr");
    $("#pic").innerHTML = who ? portraitOf(who, st.mood) : "";
    if (TEIL > 1 && who) box.classList.add("redet", ...(st.mood ? [st.mood] : []));
    $("#pic").hidden = !who;
    const nm = $("#who"), col = who === "du" ? "#9fd0ff" : who && W.figuren[who] ? W.figuren[who].farbe : "";
    nm.textContent = who ? figName(who) : "";
    nm.hidden = !who;
    box.style.setProperty("--fc", col || "#8fb3d9");
    $("#choices").innerHTML = "";
    $("#more").hidden = true;
    const advance = () => { S.idx++; run(); };
    typeText($("#txt"), fmt(st.text), () => { box.classList.remove("redet"); $("#more").hidden = false; autoNext(advance, st.text.length); });
    waitTap = advance;
  }
  function typeText(el, html, done) {
    if (typing) typing.finish();
    el.innerHTML = html;
    const cps = TEMPO[S.einstellungen.tempo] != null ? TEMPO[S.einstellungen.tempo] : 55;
    if (!cps) { done(); typing = null; return; }
    const chars = [];
    (function wrap(node) {
      [...node.childNodes].forEach(n => {
        if (n.nodeType === 3) {
          const frag = document.createDocumentFragment();
          for (const ch of n.textContent) { const s = document.createElement("span"); s.className = "ch"; s.textContent = ch; frag.appendChild(s); chars.push(s); }
          n.replaceWith(frag);
        } else wrap(n);
      });
    })(el);
    let i = 0, last = performance.now(), acc = 0, raf = 0, over = false;
    const finish = () => { if (over) return; over = true; cancelAnimationFrame(raf); chars.forEach(c => c.classList.add("v")); typing = null; done(); };
    const tick = now => {
      acc += (now - last) / 1000 * cps; last = now;
      while (acc >= 1 && i < chars.length) { chars[i++].classList.add("v"); acc -= 1; if (".!?…".indexOf(chars[i - 1].textContent) >= 0) acc -= cps * 0.18; }
      if (i >= chars.length) return finish();
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    typing = { finish };
  }
  // Automatisch weiter: nach einer Pause geht es von selbst zur nächsten Zeile (nie bei Entscheidungen)
  let autoTimer = null;
  function autoDelay(len) {
    const base = S.einstellungen.auto == null ? 2500 : S.einstellungen.auto;
    if (!base) return 0;
    const extra = S.einstellungen.tempo === "sofort" ? len * 30 : len > 180 ? 1000 : 0;
    return Math.min(base + extra, 9000);
  }
  function autoNext(fn, len) {
    clearTimeout(autoTimer);
    const ms = autoDelay(len);
    if (!ms) return;
    const fire = () => {
      if (waitTap !== fn) return;                                           // schon weitergetippt
      if (!$("#panel").hidden || !$("#card").hidden || document.hidden) { autoTimer = setTimeout(fire, 800); return; }
      waitTap = null; fn();
    };
    autoTimer = setTimeout(fire, ms);
  }
  function tap() {
    A.init();
    clearTimeout(autoTimer);
    if (!$("#card").hidden) return;
    if (typing) { typing.finish(); return; }
    if (waitTap) { const f = waitTap; waitTap = null; A.sfx("klick"); f(); }
  }
  function choice(st) {
    saveSoon();
    const opts = st.opts.filter(o => check(o.wenn));
    if (!opts.length) { S.idx++; return run(); }
    const vor = W.szenen[S.szene].steps[S.idx - 1];
    $("#more").hidden = true;
    const box = $("#choices");
    box.innerHTML = "";
    if ($("#dlg").classList.contains("narr") === false && !$("#txt").textContent) $("#dlg").className = "dlg narr";
    opts.forEach((o, i) => {
      box.appendChild(h("button", { cls: "choice", type: "button", on: { click: ev => {
        ev.stopPropagation();
        A.init(); A.sfx("klick");
        S.log.push(["du", "▸ " + o.text]);
        box.innerHTML = "";
        apply(o.eff);
        go(o.to);
      } } }, `<span>${i + 1}</span>${fmt(o.text)}`));
    });
    waitTap = null;
    if (vor && vor.t === "zeit") zeitDruck(vor, box);
  }
  // Entscheidung unter Zeitdruck: läuft der Balken ab, entscheidet die Lage für einen
  let zeitRaf = 0;
  function stopZeit() { cancelAnimationFrame(zeitRaf); zeitRaf = 0; $("#dlg").classList.remove("eile"); }
  function zeitDruck(z, box) {
    if (S.einstellungen.zeit === false) return;
    const dur = z.sek * (S.einstellungen.ruhig ? 1.8 : 1) * 1000, bar = h("div", { cls: "zeitbalken" }, "<i></i>");
    box.parentNode.insertBefore(bar, box); $("#dlg").classList.add("eile");
    let left = dur, last = performance.now(), tick = 0;
    const scene = S.szene, idx = S.idx;
    const f = now => {
      if (S.szene !== scene || S.idx !== idx || !box.children.length) { bar.remove(); return stopZeit(); }
      const dt = now - last; last = now;
      if ($("#panel").hidden && !document.hidden && dt < 500) left -= dt;
      bar.firstChild.style.transform = `scaleX(${Math.max(0, left / dur)})`;
      if (left < 3500 && now - tick > 900) { tick = now; A.sfx("herz"); }
      if (left <= 0) { bar.remove(); box.innerHTML = ""; S.log.push(["", T("… zu spät. Du hast gezögert.")]); A.sfx("luke"); return go(z.to); }
      zeitRaf = requestAnimationFrame(f);
    };
    zeitRaf = requestAnimationFrame(f);
  }
  // ---------- Spannungsereignis (static/story/ereignisse.js) ----------
  function ereignis(st) {
    saveSoon();
    const e = W.ereignisse[st.id], rec = S.ereignisse[st.id] || (S.ereignisse[st.id] = { ok: false, versuche: 0 });
    $("#dlg").hidden = true; $("#hub").hidden = true; closePanel(); waitTap = null; clearTimeout(autoTimer);
    if (S.einstellungen.ereignisse === false) { rec.ok = true; toast(T("⏭ Ereignis übersprungen.")); return go(st.to); }
    EV.start(e, { ruhig: !!S.einstellungen.ruhig, leben: S.flags.panzerglas ? 1 : 0, leise: !!S.flags.fluester, skip: rec.versuche > 0 || false, skipText: T("Überspringen (ohne Abzeichen)"), fehl: !!st.fehl,
      onRuhig: v => { S.einstellungen.ruhig = v; saveSoon(); }, onTry: () => { rec.versuche++; saveSoon(); },
      onWin: skipped => { rec.ok = true; if (!skipped && e.abzeichen) apply([["abzeichen", e.abzeichen]]); saveSoon(); go(st.to); },
      onFail: () => { saveSoon(); go(st.fehl); } });
  }

  // ---------- Brücke (Zentrale) ----------
  function topics(filter) {
    return Object.values(W.szenen).filter(sc => sc.thema && filter(sc) && check(sc.wenn) && !(sc.einmal && S.besucht[sc.id]));
  }
  // Ältere Spielstände: Aufträge abhaken, die eigentlich schon erledigt sind, und Geschichte nachholen,
  // die beim Spielen noch gar nicht existierte (z. B. ein Akt, der erst später dazukam)
  function catchUp() {
    for (const q of Object.keys(S.quests)) {
      const auto = (W.quests[q] || {}).auto;
      if (!S.quests[q].done && auto && auto.length && check(auto)) S.quests[q].done = true;
    }
    if (S.resume || S.weiter) return;
    const n = (W.nachholen || []).find(r => check(r.wenn));
    if (n) S.weiter = n.szene;
  }
  function crew() { return Object.keys(W.figuren).filter(id => S.flags["crew_" + id]); }
  function hub() {
    if (typing) typing.finish();
    waitTap = null;
    if (ended) return gameOver();
    if (TEIL > 1) { fx("ruhe"); stopZeit(); if (S.rumpf === 0 && W.szenen.rumpfbruch) return play("rumpfbruch"); }
    // Keine Ladestation mehr erreichbar → die Nautilus bleibt liegen
    if (W.szenen.gestrandet && homeCost(S.ort) > total()) return play("gestrandet");
    S.hub = true; S.szene = null; S.idx = 0;
    catchUp();
    saveSoon();
    $("#dlg").hidden = true; closePanel();
    setBg("brücke"); setMusic(S.flags.plattenspieler && S.einstellungen.platte ? S.einstellungen.platte : "bruecke");
    const box = $("#hub");
    box.hidden = false; box.innerHTML = "";
    const active = Object.keys(S.quests).filter(q => !S.quests[q].done);
    const head = h("div", { cls: "hub-head" },
      `<small>${T("Brücke der Nautilus")}${actOf(S.kapitel) ? " · " + T("Akt") + " " + (ROMAN[actOf(S.kapitel)] || actOf(S.kapitel)) : ""}</small>` +
      `<b><span>${esc(kapN(S.kapitel))}</span>${esc(W.kapitel[String(S.kapitel)] || "")}</b>` +
      (active.length ? `<div class="goals">` + active.slice(0, 2).map(q => `<p class="goal"><i>🎯</i><span><small>${esc(W.quests[q].titel)}</small>${fmt(S.quests[q].ziel)}</span></p>`).join("") + `</div>` : ""));
    box.appendChild(head);
    if (S.resume || S.weiter) {
      const label = S.resume ? T("Weiter, wo Du warst") : (EN ? "Continue" : "Weiter");
      box.appendChild(h("button", { cls: "hub-go", type: "button", on: { click: () => {
        A.init();
        if (S.resume) { const r = S.resume; S.resume = null; play(r.szene, r.idx); } else play(S.weiter);
      } } }, "▶ " + label));
    }
    const grid = h("div", { cls: "hub-grid" });
    const station = (icon, name, sub, fn, badge, locked) => grid.appendChild(h("button", { cls: "hub-st" + (locked ? " locked" : ""), type: "button",
      on: { click: () => { A.init(); A.sfx("klick"); if (locked) toast(locked); else fn(); } } },
      `<span class="ic">${icon}</span><b>${name}</b><small>${sub}</small>${badge ? '<i class="new">!</i>' : ""}`));
    const newIn = st => topics(sc => sc.station === st).some(sc => !S.besucht[sc.id]);
    station("🗺", T("Seekarte"), S.ort && W.orte[S.ort] ? T("Hier: {name}", W.orte[S.ort]) : T("Orte & Fahrten"), openMap, false, S.orte.length ? "" : T("Die Seekarte ist noch leer."));
    station("📻", T("Funkraum"), T("Otto & das Funkgerät"), () => openStation("funk", "📻 " + T("Funkraum"), "funkraum"), newIn("funk"));
    if (Object.values(W.szenen).some(sc => sc.station === "labor")) station("🔬", T("Labor"), T("Proben & Daten"), () => openStation("labor", "🔬 " + T("Labor"), "labor"), newIn("labor"));
    if (Object.values(W.szenen).some(sc => sc.station === "maschine")) station("⚙️", T("Maschinenraum"), T("Herz des Boots"), () => openStation("maschine", "⚙️ " + T("Maschinenraum"), "maschine"), newIn("maschine"));
    const crewNew = crew().some(id => topics(sc => sc.bei === id).some(sc => !S.besucht[sc.id]));
    station("👥", T("Crew"), T("{n} an Bord", { n: crew().length }), openCrew, crewNew, crew().length ? "" : T("Noch niemand an Bord."));
    station("📜", (EN ? "Logbook" : "Logbuch"), T("{n} offene Aufträge", { n: Object.keys(S.quests).filter(q => !S.quests[q].done).length }), openLog, false);
    station("📖", T("Kodex"), T("{n} Einträge", { n: S.kodex.length }), openKodex, false);
    if (S.flags.werkstatt_offen) {
      const canBuild = Object.keys(W.bauteile || {}).some(id => S.gebaut.indexOf(id) < 0 && check(W.bauteile[id].wenn) && S.teile >= W.bauteile[id].kosten);
      station("🛠", T("Werkstatt"), T("🔩 {n} Bauteile", { n: S.teile || 0 }), openWerkstatt, canBuild);
    } else station("🛠", T("Werkstatt"), T("Noch verschlossen"), null, false, T("Die Werkstatt ist noch verschlossen."));
    box.appendChild(grid);
  }

  // ---------- Panels ----------
  function openPanel(title, bodyEl, wide) {
    $("#panel-title").innerHTML = title;
    const body = $("#panel-body");
    body.innerHTML = ""; body.appendChild(bodyEl);
    $("#panel").hidden = false; $("#panel").classList.toggle("wide", !!wide);
    body.scrollTop = 0;
  }
  function closePanel() { $("#panel").hidden = true; A.stopMorse(); }
  $("#panel-close").addEventListener("click", () => { if (puzzleCancel) puzzleCancel(); else closePanel(); });

  function topicList(list, emptyText) {
    const ul = h("div", { cls: "topics" });
    if (!list.length) ul.appendChild(h("p", { cls: "muted" }, emptyText));
    list.forEach(sc => ul.appendChild(h("button", { cls: "topic", type: "button", on: { click: () => { A.init(); play(sc.id); } } },
      `${S.besucht[sc.id] ? "" : '<i class="new">' + T("neu") + "</i>"}${fmt(sc.thema)}`)));
    return ul;
  }
  function openStation(st, title, bg) {
    setBg(bg);
    const list = topics(sc => sc.station === st);
    const wrap = h("div");
    wrap.appendChild(topicList(list, T("Gerade nichts Neues hier.")));
    openPanel(title, wrap);
  }
  function openCrew() {
    const wrap = h("div", { cls: "crew" });
    crew().forEach(id => {
      const f = W.figuren[id], list = topics(sc => sc.bei === id), t = S.trust[id] || 0;
      const card = h("div", { cls: "crew-card" });
      card.appendChild(h("div", { cls: "crew-top" }, `<div class="pic">${portraitOf(id)}</div><div><b style="color:${esc(f.farbe)}">${esc(f.name)}</b><small>${esc(f.rolle)}</small>` +
        `<div class="trust" title="${T("Vertrauen")}">${Array.from({ length: 5 }, (_, i) => `<i class="${t > i * 2 ? "on" : ""}"></i>`).join("")}</div></div>`));
      if (id === "bord" && bordLevel() > 0)
        card.appendChild(h("button", { cls: "btn primary", type: "button", style: "margin:0 0 8px", on: { click: openBordChat } },
          T("💬 Frei mit BORD reden") + " · " + T("Stufe {n}", { n: bordLevel() })));
      if (list.length) card.appendChild(topicList(list, ""));
      else {
        const lines = W.leerlauf[id] || ["…"];
        card.appendChild(h("p", { cls: "idle" }, qu(fmt(lines[(S.log.length + id.length) % lines.length]))));
      }
      wrap.appendChild(card);
    });
    openPanel("👥 " + T("Crew"), wrap);
  }
  // ---------- Freies Gespräch mit BORD ----------
  function bordLevel() { if (TEIL > 1) return S.flags.bord_stumm ? 0 : 3; return (S.gebaut || []).filter(x => x.indexOf("bord_") === 0).length; }
  const plain = s => String(s || "").toLowerCase().replace(/ß/g, "ss").replace(/ä/g, "a").replace(/ö/g, "o").replace(/ü/g, "u")
    .replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim();
  function bordFill(text) {
    const open = Object.keys(S.quests).filter(q => !S.quests[q].done);
    return text
      .replace(/\{ziel\}/g, open.length ? S.quests[open[0]].ziel : T("Im Moment gibt es keinen offenen Auftrag. Genießen Sie die Ruhe."))
      .replace(/\{energie\}/g, T("{n} von {max} in der Hauptbatterie, {r} von {rmax} in der Reserve", { n: S.energie, max: maxE(), r: S.reserve || 0, rmax: RESERVE }))
      .replace(/\{heimweg\}/g, String(homeCost(S.ort)))
      .replace(/\{stufe\}/g, String(bordLevel()));
  }
  function bordAnswer(question) {
    const nm = plain(capName()), lvl = bordLevel(), q = " " + (nm ? plain(question).split(nm).join(EN ? "captain" : "kapitan") : plain(question)) + " ", toks = q.trim().split(" ");
    let best = [], bestScore = 0;
    (W.bordchat || []).forEach(e => {
      if (e.stufe > lvl || e.w[0] === "_sonst") return;
      let sc = 0;
      e.w.forEach(k => {
        const kk = plain(k);
        if (!kk) return;
        const hit = kk.indexOf(" ") >= 0 ? q.indexOf(" " + kk) >= 0 : EN && kk.length < 4 ? toks.indexOf(kk) >= 0 : toks.some(t => t.indexOf(kk) === 0);
        if (hit) sc += kk.length >= 5 ? 2 : 1;
      });
      if (sc && e.stufe > 1) sc += 0.1 * e.stufe;            // höhere Stufe darf bei Gleichstand gewinnen
      if (sc > bestScore) { best = [e]; bestScore = sc; } else if (sc && sc === bestScore) best.push(e);
    });
    if (!best.length) best = (W.bordchat || []).filter(e => e.w[0] === "_sonst" && e.stufe <= lvl);
    if (!best.length) return "…";
    const pick = best[(S.bordchat.length + question.length) % best.length];
    return bordFill(pick.a);
  }
  function openBordChat() {
    const wrap = h("div", { cls: "bchat" });
    const hist = h("div", { cls: "bchat-hist" });
    const draw = () => {
      hist.innerHTML = "";
      if (!S.bordchat.length) hist.appendChild(h("p", { cls: "muted small" }, T("Frag BORD, was Du willst. Je weiter er ausgebaut ist, desto mehr versteht er.")));
      S.bordchat.slice(-40).forEach(([who, text]) => hist.appendChild(h("p", { cls: "bmsg " + (who === "du" ? "me" : "bord") }, fmt(text))));
      hist.scrollTop = hist.scrollHeight;
    };
    const inp = h("input", { type: "text", maxlength: "200", placeholder: T("Frag BORD etwas …"), autocomplete: "off", enterkeyhint: "send" });
    const send = () => {
      const qText = inp.value.trim(); if (!qText) return;
      inp.value = "";
      S.bordchat.push(["du", qText]); draw();
      A.sfx("klick");
      const dots = h("p", { cls: "bmsg bord" }, "…"); hist.appendChild(dots); hist.scrollTop = hist.scrollHeight;
      setTimeout(() => {
        S.bordchat.push(["bord", bordAnswer(qText)]);
        if (S.bordchat.length > 80) S.bordchat = S.bordchat.slice(-80);
        saveSoon(); draw(); A.sfx("tropfen");
      }, 500 + Math.min(1500, qText.length * 20));
    };
    inp.addEventListener("keydown", e => { if (e.key === "Enter") send(); });
    const row = h("div", { cls: "bchat-row" });
    row.append(inp, h("button", { cls: "btn primary", type: "button", on: { click: send } }, T("Senden")));
    wrap.append(hist, row);
    draw();
    openPanel(`💬 BORD <small class="muted">${T("Stufe {n}", { n: bordLevel() })}</small>`, wrap);
    setTimeout(() => inp.focus(), 100);
  }

  function openLog() {
    const wrap = h("div");
    const qs = Object.keys(S.quests);
    wrap.appendChild(h("h3", {}, T("Aufträge")));
    if (!qs.length) wrap.appendChild(h("p", { cls: "muted" }, T("Noch keine Aufträge.")));
    qs.sort((a, b) => S.quests[a].done - S.quests[b].done).forEach(q => wrap.appendChild(h("div", { cls: "quest" + (S.quests[q].done ? " done" : "") },
      `<b>${S.quests[q].done ? "✔" : "🎯"} ${esc(W.quests[q].titel)}</b><small>${fmt(S.quests[q].done ? T("Erledigt") : S.quests[q].ziel)}</small>`)));
    if (S.flags.werkstatt_offen) wrap.appendChild(h("p", { cls: "muted" }, T("🔩 Bauteile für die Werkstatt: {n}", { n: S.teile || 0 })));
    wrap.appendChild(h("h3", {}, T("Gegenstände")));
    if (!S.items.length) wrap.appendChild(h("p", { cls: "muted" }, T("Nichts im Spind.")));
    S.items.forEach(i => { const g = W.gegenstaende[i]; wrap.appendChild(h("div", { cls: "quest" }, `<b>${esc(g.symbol)} ${esc(g.name)}</b><small>${fmt(g.text)}</small>`)); });
    wrap.appendChild(h("h3", {}, T("Verlauf")));
    wrap.appendChild(historyEl(80));
    openPanel("📜 " + (EN ? "Logbook" : "Logbuch"), wrap);
  }
  function historyEl(n) {
    const box = h("div", { cls: "hist" });
    S.log.slice(-n).forEach(([who, text]) => box.appendChild(h("p", {}, (who ? `<b style="color:${who !== "du" && W.figuren[who] ? esc(W.figuren[who].farbe) : "#9fd0ff"}">${esc(figName(who))}:</b> ` : "") + fmt(text))));
    if (!S.log.length) box.appendChild(h("p", { cls: "muted small" }, T("Noch nichts erlebt – die Geschichte beginnt gleich.")));
    setTimeout(() => { box.scrollTop = box.scrollHeight; }, 0);
    return box;
  }
  function openKodex() {
    const wrap = h("div");
    const cats = {};
    S.kodex.forEach(k => { const e = W.kodex[k]; if (e) (cats[e.kategorie] = cats[e.kategorie] || []).push(e); });
    if (!S.kodex.length) wrap.appendChild(h("p", { cls: "muted" }, T("Noch leer – Du lernst die Tiefe erst kennen.")));
    Object.keys(cats).forEach(c => {
      wrap.appendChild(h("h3", {}, esc(c)));
      cats[c].forEach(e => { const d = h("details", { cls: "kx" }); d.appendChild(h("summary", {}, esc(e.name))); d.appendChild(h("p", {}, fmt(e.text))); wrap.appendChild(d); });
    });
    const visBadges = Object.keys(W.abzeichen).filter(id => !W.abzeichen[id].versteckt || S.abzeichen.indexOf(id) >= 0);
    wrap.appendChild(h("h3", {}, `${T("Abzeichen")} (${S.abzeichen.filter(id => W.abzeichen[id]).length}/${visBadges.length})`));
    const bz = h("div", { cls: "badges" });
    visBadges.forEach(id => { const z = W.abzeichen[id], got = S.abzeichen.indexOf(id) >= 0;
      bz.appendChild(h("div", { cls: "badge" + (got ? "" : " off"), title: got ? z.text : T("Noch nicht verdient") }, `<span>${got ? esc(z.symbol) : "?"}</span><small>${got ? esc(z.name) : "???"}</small>`)); });
    wrap.appendChild(bz);
    const visEnds = Object.keys(W.enden).filter(id => !W.enden[id].versteckt || S.enden.indexOf(id) >= 0);
    wrap.appendChild(h("h3", {}, `${T("Enden")} (${S.enden.filter(id => W.enden[id]).length}/${visEnds.length}${B && B.enden_gesamt > visEnds.length ? " · " + T("und versteckte") : ""})`));
    visEnds.forEach(id => { const e = W.enden[id], got = S.enden.indexOf(id) >= 0;
      wrap.appendChild(h("div", { cls: "quest" + (got ? "" : " ghost") }, `<b>${got ? "🌑 " + esc(e.name) : "??? "}</b><small>${esc(e.hinweis)}</small>`)); });
    openPanel("📖 " + T("Kodex"), wrap);
  }

  // ---------- Werkstatt ----------
  function openWerkstatt() {
    setBg("maschine");
    const wrap = h("div");
    wrap.appendChild(h("p", { cls: "muted" }, T("Jule baut aus Bauteilen Verbesserungen für die Nautilus. Du hast {n} Bauteile.", { n: `<b style="color:var(--gold)">🔩 ${S.teile || 0}</b>` }) +
      (S.quests.druckhuelle && !S.quests.druckhuelle.done ? " " + T("Die Druckhülle ist das Wichtigste – im Wrackfeld findet sich immer noch etwas.") : "")));
    const ids = Object.keys(W.bauteile || {}).filter(id => S.gebaut.indexOf(id) >= 0 || check(W.bauteile[id].wenn));
    if (!ids.length) wrap.appendChild(h("p", { cls: "muted" }, T("Jule hat noch keine Pläne.")));
    ids.forEach(id => {
      const b = W.bauteile[id], done = S.gebaut.indexOf(id) >= 0;
      const card = h("div", { cls: "quest" + (done ? " done" : "") }, `<b>${esc(b.symbol)} ${esc(b.name)}</b><small>${fmt(b.text)}</small>`);
      if (done) card.appendChild(h("small", {}, "✔ " + T("eingebaut")));
      else {
        const btn = h("button", { cls: "btn primary", type: "button", style: "margin-top:8px", on: { click: () => {
          if (S.teile < b.kosten) return;
          S.teile -= b.kosten; S.gebaut.push(id);
          A.sfx("metall"); setTimeout(() => A.sfx("erfolg"), 700);
          toast(T("🛠 Eingebaut: {name}", b), "gold");
          apply(b.eff); saveSoon(); openWerkstatt();
        } } }, T("Bauen (🔩 {n})", { n: b.kosten }));
        if (S.teile < b.kosten) { btn.disabled = true; const miss = b.kosten - S.teile; btn.textContent = miss === 1 ? T("Noch 1 Bauteil nötig (🔩 {k})", { k: b.kosten }) : T("Noch {n} Bauteile nötig (🔩 {k})", { n: miss, k: b.kosten }); }
        card.appendChild(btn);
      }
      wrap.appendChild(card);
    });
    openPanel("🛠 " + T("Werkstatt"), wrap);
  }

  // ---------- Seekarte ----------
  // Eine echte Seekarte: Küste, Tiefenlinien (aus einem Tiefenmodell berechnet), Graben, Gitter, Kompass, Maßstab.
  // Sinnvoll: Routen von hier aus mit Energiekosten – farbig nach „sicher“, „BORD rät ab“, „zu weit“ –,
  // Ladestationen ⚓, Ziel des Auftrags 🎯 und eine Infokarte mit Rückweg und Kodex-Wissen.
  const ZONE = { schelf: "#3fb6d9", riff: "#3fd1a5", wald: "#7fbf4f", station: "#ffd27a", tiefsee: "#4f7fff", graben: "#a06fff", wrack: "#9fffd0", kompanie: "#ff5f5f", eis: "#dff6ff", klang: "#e6c25a", tor: "#8a9fff", unten: "#6ff0e0" };
  const ZONE_NAME = { schelf: "Küste", riff: "Riff", wald: "Kelpwald", station: "Station", tiefsee: "Tiefsee", graben: "Graben", wrack: "Wrackfeld", kompanie: "Kraken-Kompanie" };
  const GLYPH = {
    schelf: "M4.2 8.6h1.6l-.35-5H4.55z M3.4 3.6h3.2 M5 1.4v2.2",
    riff: "M5 9V5.2M5 6.6 3.2 4.8V3.2M5 5.6 6.8 3.8V2.4M3.2 4.8 2.2 4M6.8 3.8 7.8 3.1",
    wald: "M3.6 9c-1-1.8 1-3 0-4.8s1-2.8 0-3.4M6.4 9c1-1.8-1-3 0-4.8s-1-2.8 0-3.4",
    station: "M1.8 7.6h6.4M2.6 7.6a2.4 2.4 0 0 1 4.8 0M5 5.2V3.6",
    wrack: "M1.4 5.6h7.2L7 8.2H3z M4.2 5.6 5.2 2.4l.9 3.2",
    graben: "M1.8 3l3.2 5.4L8.2 3",
    tiefsee: "M1.4 5c1-1 2-1 3 0s2 1 3 0",
    eis: "M5 1v8M1.6 3l6.8 4M8.4 3 1.6 7",
    klang: "M2 7.4h6L7.2 6V4a2.2 2.2 0 0 0-4.4 0v2zM4.4 8.6h1.2",
    tor: "M5 1.4a3.6 3.6 0 1 0 .01 0M5 3.4a1.6 1.6 0 1 0 .01 0",
    unten: "M3 9 2 5l2-3 1.4 4M5.4 9 5 6l2-3.6L8.4 6 7 9",
    kompanie: "M3 9 5 1.4 7 9M3.6 6.6h2.8M4.2 4.2h1.6M5 9v-.6"
  };
  const KODEX_ORT = { hafen: "nebelhorn", riff: "leuchtriff", kelp: "kelpwald" };
  const MW = 100, MH = 78;
  // Tiefe in Metern: flach an der Küste oben links, tiefer nach rechts unten, dazu der Graben und ein paar Rücken
  function depthAt(x, y) {
    if (TEIL > 1) return y < 8 ? 10 : 11200 * Math.pow((y - 6) / 72, 1.7);   // Teil 2: Schnitt durch das Meer, unten ist wirklich unten
    const r = Math.hypot(x + 2, y + 2);
    let d = 6 + 0.0013 * r * r * r;                                  // Hafen ≈ 10 m, Wrackfeld ≈ 800 m
    const u = (x - 86) * 0.866 + (y - 66) * 0.5, v = -(x - 86) * 0.5 + (y - 66) * 0.866;
    d += 4500 * Math.exp(-((u / 15) ** 2 + (v / 4.2) ** 2));         // der Graben
    d += (70 * Math.sin(x / 6.5) * Math.cos(y / 8.5) + 45 * Math.sin((x + y) / 9)) * Math.min(1, d / 300);
    return Math.max(4, d);
  }
  let mapCache = null;
  // Seekarte von Teil 2: ein Schnitt durch das Meer – oben der Hafen, unten das, was noch niemand vermessen hat
  function chartDeep() {
    const tief = S.orte.some(o => W.orte[o] && W.orte[o].y > 53);
    const lines = [200, 1000, 2500, 5000, 8000, 11000].map(d => { const y = 6 + 72 * Math.pow(d / 11200, 1 / 1.7); return `<path d="M0 ${y.toFixed(1)}H${MW}" stroke="#bfe3ff" stroke-opacity=".12" stroke-width=".2" stroke-dasharray="1.2 1.4"/><text x="${MW - 1}" y="${(y - .6).toFixed(1)}" class="mz-iso" text-anchor="end">${d.toLocaleString(LOC)} m</text>`; }).join("");
    const fels = (d, c) => `<path d="${d}" fill="url(#${c})" stroke="#7fb8d8" stroke-opacity=".35" stroke-width=".35"/>`;
    return `<defs><linearGradient id="mz-sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a8ab0"/><stop offset=".18" stop-color="#0f4f78"/><stop offset=".45" stop-color="#071f3c"/><stop offset=".66" stop-color="#02060f"/><stop offset="1" stop-color="${tief ? "#0a4a50" : "#010308"}"/></linearGradient>` +
      `<linearGradient id="mz-fl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#31506a"/><stop offset=".5" stop-color="#14263a"/><stop offset="1" stop-color="#060c16"/></linearGradient><radialGradient id="mz-gl"><stop offset="0" stop-color="#6ff0e0" stop-opacity=".45"/><stop offset="1" stop-color="#6ff0e0" stop-opacity="0"/></radialGradient></defs>` +
      `<rect width="${MW}" height="${MH}" fill="url(#mz-sea)"/><rect width="${MW}" height="5.4" fill="#0a1830"/><circle cx="72" cy="2.6" r="1.4" fill="#f4efd8"/>${[14, 33, 46, 58, 88].map((x, i) => `<circle cx="${x}" cy="${1 + (i * 7) % 3}" r=".18" fill="#fff"/>`).join("")}` +
      `<path d="M0 5.6${Array.from({ length: 25 }, (_, i) => `q1 ${i % 2 ? .8 : -.8} 2 0t2 0`).join("")}" fill="none" stroke="#dff4ff" stroke-opacity=".6" stroke-width=".3"/>` + lines +
      fels("M0 4 6 5 9 8.5 14 12.5 18 20 20 29 27 31 34 32 38 39 45 46 52 48 55.5 51 54 54.5 44 56 30 54 16 57 0 56Z", "mz-fl") + fels(`M${MW} 9 95 11 90 23 84 31 77 33 73 41 68.5 46 66 50.5 67 54.5 76 55.5 88 53.5 ${MW} 57Z`, "mz-fl") +
      `<path d="M78 5.6 82 9.4 86 7.6 91 10.6 ${MW} 8V5.6Z" fill="#e8f8ff" opacity=".9"/>` +
      (tief ? `<ellipse cx="55" cy="78" rx="56" ry="17" fill="url(#mz-gl)"/><path d="M0 74 12 71 24 74 40 72.6 55 75.5 70 73 86 74.6 ${MW} 71V${MH}H0Z" fill="#04161c" stroke="#6ff0e0" stroke-opacity=".5" stroke-width=".3"/>` : `<rect y="54" width="${MW}" height="24" fill="#010308" opacity=".9"/><text x="50" y="67" class="mz-land" text-anchor="middle">${T("HIER ENDEN ALLE KARTEN")}</text>`) +
      `<text x="2.4" y="8" class="mz-land">NEBELHORN</text>`;
  }
  function chartBase() {
    if (TEIL > 1) return chartDeep();
    if (mapCache) return mapCache;
    const levels = [25, 50, 100, 200, 400, 800, 1500, 3000];
    const N = 1, gx = MW / N + 1, gy = MH / N + 1, D = [];
    for (let j = 0; j < gy; j++) for (let i = 0; i < gx; i++) D.push(depthAt(i * N, j * N));
    let iso = "", labels = "";
    levels.forEach((L, li) => {
      let d = "", lab = null;
      for (let j = 0; j < gy - 1; j++) for (let i = 0; i < gx - 1; i++) {
        const a = D[j * gx + i], b = D[j * gx + i + 1], c = D[(j + 1) * gx + i + 1], e = D[(j + 1) * gx + i];
        const pts = [];
        const cut = (p, q, x1, y1, x2, y2) => { if ((p < L) !== (q < L)) { const t = (L - p) / (q - p); pts.push([(x1 + (x2 - x1) * t) * N, (y1 + (y2 - y1) * t) * N]); } };
        cut(a, b, i, j, i + 1, j); cut(b, c, i + 1, j, i + 1, j + 1); cut(e, c, i, j + 1, i + 1, j + 1); cut(a, e, i, j, i, j + 1);
        for (let k = 0; k + 1 < pts.length; k += 2) {
          d += `M${pts[k][0].toFixed(1)} ${pts[k][1].toFixed(1)}L${pts[k + 1][0].toFixed(1)} ${pts[k + 1][1].toFixed(1)}`;
          if (!lab) { const mx = pts[k][0], my = pts[k][1]; if (Math.abs(my - (mx * 0.55 + 6)) < 0.8 && mx > 8) lab = [mx, my]; }
        }
      }
      const strong = L >= 1000;
      iso += `<path d="${d}" fill="none" stroke="${strong ? "#9f8fff" : "#9fd8ff"}" stroke-opacity="${strong ? 0.22 : 0.16 - li * 0.008}" stroke-width="${strong ? 0.32 : 0.24}"/>`;
      if (lab) labels += `<text x="${lab[0].toFixed(1)}" y="${(lab[1] - 0.5).toFixed(1)}" class="mz-iso">${L} m</text>`;
    });
    const grid = Array.from({ length: 9 }, (_, i) => `<path d="M${(i + 1) * 10} 0V${MH}" />`).join("") + Array.from({ length: 7 }, (_, i) => `<path d="M0 ${(i + 1) * 10}H${MW}" />`).join("");
    const ticks = Array.from({ length: 10 }, (_, i) => `<text x="${i * 10 + 5}" y="2.6" class="mz-tick">${"ABCDEFGHIJ"[i]}</text>`).join("") +
      Array.from({ length: 7 }, (_, i) => `<text x="1.2" y="${i * 10 + 6}" class="mz-tick">${i + 1}</text>`).join("");
    mapCache = `<defs>` +
      `<linearGradient id="mz-sea" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1d6b8a"/><stop offset=".35" stop-color="#0d3d62"/><stop offset=".7" stop-color="#071c38"/><stop offset="1" stop-color="#040a1c"/></linearGradient>` +
      `<radialGradient id="mz-trench" cx="86" cy="66" r="24" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#05000f" stop-opacity=".95"/><stop offset=".45" stop-color="#120a33" stop-opacity=".55"/><stop offset="1" stop-color="#120a33" stop-opacity="0"/></radialGradient>` +
      `<radialGradient id="mz-glow" cx="12" cy="10" r="30" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#7fe0ff" stop-opacity=".22"/><stop offset="1" stop-color="#7fe0ff" stop-opacity="0"/></radialGradient>` +
      `<pattern id="mz-sand" width="3" height="3" patternUnits="userSpaceOnUse"><rect width="3" height="3" fill="#3a3626"/><circle cx="1" cy="1" r=".25" fill="#57513a"/></pattern>` +
      `</defs>` +
      `<rect width="${MW}" height="${MH}" fill="url(#mz-sea)"/><rect width="${MW}" height="${MH}" fill="url(#mz-glow)"/>` +
      `<ellipse cx="86" cy="66" rx="30" ry="11" transform="rotate(30 86 66)" fill="url(#mz-trench)"/>` +
      `<g class="mz-grid">${grid}</g>` + iso + labels +
      // Küste von Nebelhorn mit Mole und Leuchtturm
      `<path d="M0 0H31C28 3 24 5 20 6C16 7 14 8.6 10.6 8.6C7.6 8.6 5.4 10.6 4.4 13.6C3.6 16 1.8 18 0 19Z" fill="url(#mz-sand)" stroke="#c9b98a" stroke-opacity=".55" stroke-width=".35"/>` +
      `<path d="M0 0H31C28 3 24 5 20 6C16 7 14 8.6 10.6 8.6C7.6 8.6 5.4 10.6 4.4 13.6C3.6 16 1.8 18 0 19" fill="none" stroke="#9fe0ff" stroke-opacity=".25" stroke-width="1.4"/>` +
      `<path d="M14.6 8.2 17 11.6" stroke="#c9b98a" stroke-width=".6" stroke-linecap="round"/><circle cx="17.2" cy="11.8" r=".6" fill="#ffe9a8"/>` +
      `<text x="6" y="5" class="mz-land">NEBELHORN</text>` +
      `<g class="mz-tickbar">${ticks}</g>` +
      // Kompassrose
      `<g transform="translate(91 10)" class="mz-rose"><circle r="5.2" fill="rgba(4,12,24,.55)" stroke="#d9b56a" stroke-opacity=".6" stroke-width=".25"/>` +
      `<circle r="3.9" fill="none" stroke="#d9b56a" stroke-opacity=".35" stroke-width=".15" stroke-dasharray=".4 .5"/>` +
      `<path d="M0-4.6 1-1 0 0-1-1Z" fill="#ffd27a"/><path d="M0 4.6 1 1 0 0-1 1Z" fill="#8fb3d9"/><path d="M-4.6 0-1-1 0 0-1 1ZM4.6 0 1-1 0 0 1 1Z" fill="#8fb3d9" opacity=".7"/>` +
      `<text y="-5.8" class="mz-n">N</text></g>`;
    return mapCache;
  }
  function questPlaces() {
    const txt = Object.keys(S.quests).filter(q => !S.quests[q].done).map(q => (S.quests[q].ziel || "").toLowerCase()).join(" ");
    return S.orte.filter(id => W.orte[id]).filter(id => {
      let w = (W.orte[id].name.split(/\s+/).pop() || "").toLowerCase();
      if (EN && w === "station") w = /^thalassa/i.test(W.orte[id].name) ? "thalassa" : W.orte[id].name.toLowerCase();
      return w.length >= 4 && txt.indexOf(w.slice(0, Math.max(4, w.length - 1))) >= 0;
    });
  }
  function tripInfo(id) {
    const isHere = id === S.ort, cost = isHere ? 0 : costTo(S.ort, id), station = stations().indexOf(id) >= 0, lock = !check(W.orte[id].wenn);
    const after = total() - cost, back = station ? 0 : homeCost(id);
    const state = lock ? "lock" : isHere ? "here" : cost > total() ? "far" : back > after ? "risky" : "ok";
    return { isHere, cost, station, lock, after, back, state };
  }
  function openMap(sel) {
    const wrap = h("div", { cls: "map" });
    const known = S.orte.filter(id => W.orte[id]);
    const here = S.ort && W.orte[S.ort];
    const targets = questPlaces();
    sel = sel && W.orte[sel] ? sel : S.ort || known[0];
    const COL = { ok: "#5fe0ff", risky: "#ffb347", far: "#ff6b6b", lock: "#8a94a6" };
    let svg = `<svg viewBox="0 0 ${MW} ${MH}" xmlns="http://www.w3.org/2000/svg" class="mz">` + chartBase();
    // Routen von hier aus
    if (here) known.forEach(id => {
      if (id === S.ort) return;
      const o = W.orte[id], t = tripInfo(id), c = COL[t.state], on = id === sel;
      svg += `<line x1="${here.x}" y1="${here.y}" x2="${o.x}" y2="${o.y}" stroke="${c}" stroke-opacity="${on ? 0.95 : t.state === "lock" ? 0.25 : 0.45}" stroke-width="${on ? 0.6 : 0.35}" stroke-dasharray="${t.state === "lock" ? ".6 1.4" : "1.6 1"}" stroke-linecap="round">` +
        (on ? `<animate attributeName="stroke-dashoffset" from="5.2" to="0" dur="1.2s" repeatCount="indefinite"/>` : "") + `</line>`;
    });
    // Orte
    known.forEach(id => {
      const o = W.orte[id], t = tripInfo(id), c = t.lock ? "#5a6372" : ZONE[o.zone] || "#9fd0ff", on = id === sel;
      const tc = !t.lock && !t.isHere ? COL[t.state] : "", cost = tc ? ` ⚡${t.cost}` : "";
      const lw = (o.name.length + cost.length) * 1.12 + 3, lx = Math.min(MW - lw / 2 - 0.8, Math.max(lw / 2 + 0.8, o.x));
      svg += `<g class="node" data-id="${esc(id)}">` +
        `<circle cx="${o.x}" cy="${o.y}" r="6" fill="transparent"/>` +
        (targets.indexOf(id) >= 0 ? `<circle cx="${o.x}" cy="${o.y}" r="3.8" fill="none" stroke="#ffd27a" stroke-width=".45" stroke-dasharray="1.2 .8"><animateTransform attributeName="transform" type="rotate" from="0 ${o.x} ${o.y}" to="360 ${o.x} ${o.y}" dur="8s" repeatCount="indefinite"/></circle>` : "") +
        (on ? `<circle cx="${o.x}" cy="${o.y}" r="3.2" fill="${c}" opacity=".25"><animate attributeName="r" values="2.8;4.4;2.8" dur="2.4s" repeatCount="indefinite"/></circle>` : "") +
        `<circle cx="${o.x}" cy="${o.y}" r="2.5" fill="#06101e" stroke="${c}" stroke-width=".45"/>` +
        `<path d="${GLYPH[o.zone] || GLYPH.tiefsee}" transform="translate(${o.x - 2.1} ${o.y - 2.1}) scale(.42)" fill="none" stroke="${c}" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/>` +
        (t.station ? `<g transform="translate(${o.x + 2.2} ${o.y - 2.4})"><circle r="1.35" fill="#ffd27a"/><text y=".55" class="mz-anchor">⚓</text></g>` : "") +
        `<rect x="${lx - lw / 2}" y="${o.y + 3.2}" width="${lw}" height="3.3" rx="1.65" fill="rgba(3,10,20,.78)" stroke="${on ? c : "rgba(255,255,255,.15)"}" stroke-width=".2"/>` +
        `<text x="${lx}" y="${o.y + 5.55}" class="mz-name"${t.lock ? ' fill="#8a94a6"' : ""}>${esc(o.name)}${t.lock ? " 🔒" : ""}${cost ? `<tspan fill="${tc}" font-weight="800">${cost}</tspan>` : ""}</text></g>`;
    });
    // Die Nautilus am aktuellen Ort
    if (here) svg += `<g transform="translate(${here.x - 4.4} ${here.y - 9.2})" class="mz-sub"><g transform="scale(.075) translate(-104 -68)" color="${S.flags.lack_rot ? "#ff7a6a" : S.flags.lack_blau ? "#6fd0ff" : S.flags.lack_gruen ? "#7fe6a8" : "#ffd27a"}">${SUB_ICON.replace(/^<svg[^>]*>/, "").replace(/<\/svg>$/, "")}</g>` +
      `<animateTransform attributeName="transform" type="translate" values="${here.x - 4.4} ${here.y - 9.2};${here.x - 4.4} ${here.y - 9.8};${here.x - 4.4} ${here.y - 9.2}" dur="3s" repeatCount="indefinite"/></g>`;
    // Maßstab: so weit kommt die Nautilus mit einem Energiebalken
    svg += `<g transform="translate(4 ${MH - 6})" class="mz-scale"><rect x="-1.5" y="-3.4" width="${DIST + 13}" height="6.6" rx="1.4" fill="rgba(3,10,20,.7)"/>` +
      `<path d="M0 0H${DIST}M0-1V1M${DIST / 2}-.6V.6M${DIST}-1V1" stroke="#d9b56a" stroke-width=".3"/><text x="${DIST + 1.5}" y=".9" class="mz-sc">⚡ 1</text>` +
      `<text x="0" y="-1.6" class="mz-sc2">${T("Maßstab")}</text></g>`;
    svg += `</svg>`;
    const mapBox = h("div", { cls: "map-svg" }, svg);
    const legend = h("div", { cls: "map-legend" },
      `<span><i style="background:#5fe0ff"></i>${T("sicher")}</span><span><i style="background:#ffb347"></i>${T("BORD rät ab")}</span><span><i style="background:#ff6b6b"></i>${T("zu weit")}</span>` +
      `<span>⚓ ${T("Ladestation")}</span><span><i class="ring"></i>${T("Auftrag")}</span>`);
    const info = h("div", { cls: "map-info" });
    const o = W.orte[sel];
    if (o) {
      const t = tripInfo(sel), c = ZONE[o.zone] || "#9fd0ff";
      const kx = S.kodex.indexOf(KODEX_ORT[sel] || sel) >= 0 ? W.kodex[KODEX_ORT[sel] || sel] : null;
      const facts = [];
      if (t.isHere) facts.push(T("📍 Hier liegt die Nautilus."));
      else if (!t.lock) facts.push(T("Fahrt <b>⚡ {n}</b> · danach noch <b>⚡ {rest}</b>", { n: t.cost, rest: Math.max(0, t.after) }) + (S.reserve ? " " + T("(mit Reserve)") : ""));
      if (t.station) facts.push(T("⚓ Ladestation – hier lädt die Nautilus voll."));
      else if (!t.lock && t.state !== "far") facts.push(T("Rückweg zur nächsten Ladestation: <b>⚡ {n}</b>", { n: t.back }));
      if (t.state === "risky") facts.push(T("⚠️ BORD rät ab: danach reicht die Energie nicht mehr bis zu einer Ladestation."));
      if (t.state === "far") facts.push(T("🔋 Zu weit – dafür reicht die Energie nicht."));
      if (t.lock) facts.push(T("🔒 Noch nicht erreichbar."));
      if (targets.indexOf(sel) >= 0) facts.push(T("🎯 Hierher führt Dein Auftrag."));
      info.innerHTML = `<div class="mi-head"><span class="mi-ic" style="--zc:${c}"><svg viewBox="0 0 10 10"><path d="${GLYPH[o.zone] || GLYPH.tiefsee}" fill="none" stroke="currentColor" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/></svg></span>` +
        `<div><b>${esc(o.name)}</b><small>${ZONE_NAME[o.zone] && T(ZONE_NAME[o.zone]) !== o.name ? esc(T(ZONE_NAME[o.zone])) + " · " : ""}${T("etwa {n} m tief", { n: Math.round(depthAt(o.x, o.y) / 10) * 10 })}</small></div></div>` +
        `<ul class="mi-facts">${facts.map(f => `<li>${f}</li>`).join("")}</ul>` +
        (kx ? `<p class="mi-kx">📖 ${esc(kx.text.split(/(?<=[.!?])\s/)[0])}</p>` : "");
      const btn = h("button", { cls: "btn primary", type: "button", on: { click: () => t.state === "risky" ? warnTrip(sel, t.cost, info) : travel(sel) } }, t.isHere ? T("Umsehen") : T("Hinfahren"));
      if (t.lock) { btn.disabled = true; btn.textContent = T("Noch nicht erreichbar"); }
      else if (t.state === "far") { btn.disabled = true; btn.textContent = T("Zu weit"); }
      else if (t.state === "risky") btn.classList.add("warn");
      info.appendChild(btn);
    }
    mapBox.addEventListener("click", ev => {
      const g = ev.target.closest(".node"); if (!g) return;
      A.sfx("klick"); openMap(g.getAttribute("data-id"));
    });
    wrap.appendChild(mapBox); wrap.appendChild(legend); wrap.appendChild(info);
    openPanel("🗺 " + T("Seekarte"), wrap, true);
  }
  function warnTrip(id, cost, info) {
    A.sfx("alarm");
    info.innerHTML = `<div class="bord-warn"><div class="pic">${portraitOf("bord")}</div><p><b>BORD:</b> ` + T("Kapitän, ich rate dringend ab. Nach dieser Fahrt reicht unsere Energie – Reserve eingerechnet – nicht mehr bis zu einer Ladestation. Wir würden dort liegen bleiben. Ich bitte Sie, das noch einmal zu überdenken.") + `</p></div>`;
    const row = h("div", { cls: "row" });
    row.appendChild(h("button", { cls: "btn", type: "button", on: { click: () => openMap() } }, T("Lieber nicht")));
    row.appendChild(h("button", { cls: "btn danger", type: "button", on: { click: () => { S.log.push(["bord", T("Ich habe Sie gewarnt, Kapitän. Für das Protokoll.")]); travel(id); } } }, T("Trotzdem fahren")));
    info.appendChild(row);
  }
  function travel(id) {
    const o = W.orte[id], von = S.ort;
    if (id !== S.ort) {
      const cost = costTo(S.ort, id);
      if (total() < cost) return toast(T("Zu wenig Energie."));
      spend(cost); S.ort = id; drawEnergy();
      A.sfx("motor"); setTimeout(() => A.sfx("sonar"), 900);
    }
    // Unterwegs kann etwas passieren (Teil 2): jede Begegnung höchstens einmal
    const b = id !== von && (W.begegnungen || []).find(x => !S.begegnet[x.id] && check(x.wenn) && Math.random() * 100 < x.chance);
    if (b) { S.begegnet[b.id] = 1; S.nachFahrt = o.szene; return play(b.szene); }
    play(o.szene);
  }

  // ---------- Spielende (gestrandet) ----------
  function gameOver() {
    if (typing) typing.finish();
    waitTap = null; clearTimeout(autoTimer);
    const name = lastEnde && W.enden[lastEnde] ? W.enden[lastEnde].name : "";
    S = fresh(S); dirty = true; save();
    ended = false; lastEnde = null;
    closePanel(); $("#dlg").hidden = true; $("#hub").hidden = true; $("#card").hidden = true; afterCard = null;
    A.music("stille");
    const g = $("#gameover");
    g.innerHTML = `<div class="go-in"><small>${T("Ende")}</small><b>${esc(name || T("Das Spiel ist vorbei"))}</b>` +
      `<p>${T("🌑 Verstecktes Ende freigeschaltet. Abzeichen und Enden bleiben Dir erhalten.")}</p>` +
      (trophyNow ? `<div class="go-trophy">${TROPHY_HTML.replace(/<em>[^<]*<\/em><\/div>$/, "</div>")}</div>` : "") + `</div>`;
    trophyNow = false;
    const row = h("div", { cls: "go-btns" });
    row.appendChild(h("button", { cls: "btn primary big", type: "button", on: { click: () => { g.hidden = true; play(W.start); drawEnergy(); } } }, T("▶ Von vorn beginnen")));
    row.appendChild(h("a", { cls: "btn big", href: "/#anbord" }, T("Zurück zu Nautilus")));
    g.firstChild.appendChild(row);
    g.hidden = false;
    setTimeout(() => g.classList.add("on"), 50);
  }

  // ---------- Rätsel ----------
  let puzzleCancel = null;
  function puzzle(st) {
    saveSoon();
    const r = W.raetsel[st.id];
    const rec = S.raetsel[st.id] || (S.raetsel[st.id] = { geloest: false, hilfen: 0 });
    $("#dlg").hidden = true;
    const wrap = h("div", { cls: "pz pz-" + r.art });
    const area = h("div", { cls: "pz-area" });
    const hintBox = h("div", { cls: "pz-hints" });
    const showHints = () => {
      hintBox.innerHTML = "";
      for (let i = 0; i < Math.min(rec.hilfen, 2); i++) hintBox.appendChild(h("p", { cls: "hint" }, "💡 " + fmt(r.hinweise[i])));
      if (rec.hilfen >= 3) hintBox.appendChild(h("p", { cls: "hint sol" }, "🔑 " + T("Lösung") + ": " + fmt(api.solutionText ? api.solutionText() : r.loesung)));
      hintBtn.textContent = rec.hilfen >= 3 ? T("Alle Hilfen genutzt") : [T("💡 Hinweis"), T("💡 Deutlicher Hinweis"), T("🔑 Lösung zeigen")][rec.hilfen];
      hintBtn.disabled = rec.hilfen >= 3;
    };
    const hintBtn = h("button", { cls: "btn", type: "button", on: { click: () => {
      if (rec.hilfen >= 2 && !confirm(T("Wirklich die Lösung zeigen?"))) return;
      rec.hilfen++; saveSoon(); showHints(); if (api.onHint) api.onHint(rec.hilfen); if (rec.hilfen >= 3 && api.onSolution) api.onSolution();
    } } });
    const solved = () => {
      if (rec.geloest && api.done) return;
      api.done = true;
      rec.geloest = true; A.sfx("erfolg");
      area.classList.add("ok");
      if (rec.hilfen === 0 && r.abzeichen) apply([["abzeichen", r.abzeichen]]);
      saveSoon();
      setTimeout(() => { puzzleCancel = null; closePanel(); go(st.to); }, 1400);
    };
    const api = PUZZLES[r.art](r, area, solved, rec) || {};
    wrap.appendChild(h("p", { cls: "pz-intro" }, fmt(api.intro || "")));
    const dietrich = r.art === "code" && S.items.map(i => W.gegenstaende[i]).find(g => g && g.dietrich);
    if (dietrich) {
      wrap.appendChild(h("button", { cls: "btn key-btn", type: "button", on: { click: () => {
        rec.hilfen = Math.max(rec.hilfen, 3); A.sfx("chor"); toast(T("{symbol} {name} dreht sich von selbst.", dietrich), "gold"); solved();
      } } }, esc(T("{symbol} {name} benutzen (ohne Rätselabzeichen)", dietrich))));
    }
    wrap.appendChild(area);
    const bar = h("div", { cls: "pz-bar" });
    bar.appendChild(hintBtn);
    bar.appendChild(h("button", { cls: "btn ghost", type: "button", on: { click: () => puzzleCancel() } }, T("Später")));
    wrap.appendChild(hintBox); wrap.appendChild(bar);
    showHints();
    puzzleCancel = () => {
      puzzleCancel = null; A.stopMorse();
      S.resume = { szene: S.szene, idx: S.idx }; closePanel(); hub();
    };
    openPanel("🧩 " + esc(r.titel), wrap);
    if (rec.hilfen >= 3 && api.onSolution) setTimeout(() => { if (!api.done && document.body.contains(area)) api.onSolution(); }, 700);   // Lösung war schon gezeigt
  }
  // Rohrstücke: N=1, O=2, S=4, W=8 (I = senkrecht, weil „|“ im Skript Felder trennt)
  const PIPE = { "-": 10, "I": 5, "L": 3, "J": 9, "7": 12, "F": 6, "^": 11, "v": 14, "<": 13, ">": 7, "+": 15 };
  // Bilder für Schiebebilder (quadratisch)
  const PICTURES = {
    nautilus: () => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 300"><defs><linearGradient id="pn" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2f9fc8"/><stop offset=".6" stop-color="#0a3a5c"/><stop offset="1" stop-color="#020a14"/></linearGradient><linearGradient id="ph" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe0a0"/><stop offset="1" stop-color="#a8641c"/></linearGradient></defs>` +
      `<rect width="300" height="300" fill="url(#pn)"/>${[40, 120, 210].map(x => `<path d="M${x} 0h26l50 300h-60z" fill="#fff" opacity=".1"/>`).join("")}<path d="M0 262Q60 230 120 256T240 246T300 254V300H0Z" fill="#061a28"/><path d="M30 262q-14-50 6-92M48 262q10-40-4-70M262 256q14-44-6-80" stroke="#3fd1a5" stroke-width="7" fill="none" stroke-linecap="round"/>` +
      `<path d="M150 62v-28h22M136 74q2-24 18-24h20q16 0 20 24l4 22h-68z" fill="#7a4a14" stroke="#7a4a14" stroke-width="8"/><path d="M38 134Q42 96 104 92H200Q262 96 272 134Q262 172 200 176H104Q42 172 38 134Z" fill="url(#ph)" stroke="#6b3a08" stroke-width="5"/>` +
      [96, 150, 204].map(x => `<circle cx="${x}" cy="134" r="19" fill="#bfe9ff" stroke="#6b3a08" stroke-width="7"/><path d="M${x - 9} 126q6-7 13-5" stroke="#fff" stroke-width="4" fill="none"/>`).join("") + `<path d="M40 134L12 108v52Z" fill="#6b3a08"/><circle cx="262" cy="134" r="8" fill="#fff6c8"/><path d="M272 134L300 110v52Z" fill="#fff6c8" opacity=".5"/><g fill="#ffd27a"><circle cx="60" cy="214" r="9"/><path d="M50 214l-14-9v18z"/></g><circle cx="58" cy="212" r="2" fill="#222"/><text x="150" y="228" font-family="Georgia,serif" font-size="22" font-style="italic" fill="#ffe6b0" text-anchor="middle">Nautilus</text></svg>`,
    noten: () => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 300"><defs><linearGradient id="pp" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f3e7c6"/><stop offset="1" stop-color="#d8c493"/></linearGradient></defs>` +
      `<rect width="300" height="300" fill="#2a1d10"/><rect x="12" y="10" width="276" height="280" rx="4" fill="url(#pp)"/>` +
      `<text x="150" y="44" font-family="Georgia,serif" font-size="21" text-anchor="middle" fill="#3a2a14" font-style="italic">${T("Das Lied von Nebelhorn")}</text>` +
      `<path d="M60 54H240" stroke="#8a6a3a" stroke-width="1"/>` +
      [80, 150, 220].map((y0, k) => [0, 1, 2, 3, 4].map(i => `<path d="M26 ${y0 + i * 8}H274" stroke="#5a4628" stroke-width="1"/>`).join("") +
        `<text x="30" y="${y0 + 30}" font-family="Georgia,serif" font-size="40" fill="#3a2a14">𝄞</text>` +
        [0, 1, 2, 3, 4, 5, 6, 7].map(j => { const x = 74 + j * 25, y = y0 + 4 + ((j * 7 + k * 3) % 6) * 4; return `<ellipse cx="${x}" cy="${y}" rx="5.5" ry="4" transform="rotate(-20 ${x} ${y})" fill="#2a1d10"/><path d="M${x + 5} ${y}V${y - 24}" stroke="#2a1d10" stroke-width="1.6"/>`; }).join("")).join("") +
      `<g transform="translate(246 252)"><path d="M-6 30h12l-2-26h-8z" fill="#b03a2e"/><path d="M-6 16h12M-5 22h10" stroke="#f3e7c6" stroke-width="3"/><rect x="-5" y="-4" width="10" height="8" fill="#ffd27a"/><path d="M-8-4h16l-8-8z" fill="#3a2a14"/></g>` +
      `<text x="40" y="280" font-family="Georgia,serif" font-size="12" fill="#5a4628" font-style="italic">${T("Für den Chor im Trockenen Fuß – G. H.")}</text>` +
      `<path d="M14 120q10 4 0 10M286 200q-10 4 0 12" stroke="#b9a274" stroke-width="2" fill="none"/></svg>`,
  };
  const norm = s => String(s || "").toUpperCase().replace(/[^A-Z0-9ÄÖÜ]/g, "");
  const PUZZLES = {
    schloss(r, area, solved) {
      if (KAM[r.kammer]) { setTimeout(solved, 600); return { intro: r.daten + " " + T("Der Ring erkennt Dich wieder.") }; }
      const row = h("div", { cls: "bchat-row" });
      const inp = h("input", { type: "text", maxlength: "40", placeholder: T("Das Wort …"), autocomplete: "off", autocapitalize: "characters", spellcheck: "false" });
      const msg = h("p", { cls: "muted small" }, "");
      let busy = false;
      const test = () => {
        if (busy || !inp.value.trim()) return;
        busy = true; msg.textContent = T("Das Feld im Ring beginnt zu leuchten …");
        setTimeout(() => openChamber(r.kammer, Siegel.wordKey(inp.value, B.salt, r.kammer)).then(ok => {
          busy = false;
          if (ok) { saveSoon(); solved(); return; }
          A.sfx("fehler"); msg.textContent = T("Der Ring bleibt stumm. Vielleicht fehlt ein Stück des Wortes.");
          area.classList.add("shake"); setTimeout(() => area.classList.remove("shake"), 500);
        }), 60);
      };
      inp.addEventListener("keydown", e => { if (e.key === "Enter") test(); });
      row.appendChild(inp); row.appendChild(h("button", { cls: "btn primary", type: "button", on: { click: test } }, T("Wort sprechen")));
      area.appendChild(row); area.appendChild(msg);
      return { intro: r.daten, solutionText: () => T("Das Wort steht nirgends geschrieben. Setze es aus den drei Hinweisen zusammen.") };
    },
    morse(r, area, solved) {
      const lamp = h("div", { cls: "lamp" });
      const play = h("button", { cls: "btn primary", type: "button", on: { click: () => { A.init(); A.morse(r.daten, unit, on => lamp.classList.toggle("on", on)); } } }, T("▶ Signal abspielen"));
      let unit = 170;
      const speed = h("button", { cls: "btn", type: "button", on: { click: () => { unit = unit === 170 ? 280 : 170; speed.textContent = unit === 170 ? T("🐢 Langsamer") : T("🐇 Normal"); } } }, T("🐢 Langsamer"));
      const inp = h("input", { type: "text", autocomplete: "off", autocapitalize: "characters", spellcheck: "false", placeholder: T("Entschlüsselte Nachricht") });
      const ok = h("button", { cls: "btn primary", type: "button" }, T("Senden"));
      const msg = h("p", { cls: "pz-msg" });
      const test = () => { if (norm(inp.value) === norm(r.loesung)) solved(); else { A.sfx("fehler"); msg.textContent = T("Das ergibt keinen Sinn. Noch einmal hören?"); area.classList.add("shake"); setTimeout(() => area.classList.remove("shake"), 400); } };
      ok.addEventListener("click", test); inp.addEventListener("keydown", e => { if (e.key === "Enter") test(); });
      const table = h("details", { cls: "morsetab" });
      table.appendChild(h("summary", {}, T("Morsetafel an der Wand")));
      table.appendChild(h("div", { cls: "mt" }, Object.keys(A.MORSE).filter(k => /[A-Z]/.test(k)).map(k => `<span><b>${k}</b> ${A.MORSE[k].replace(/\./g, "·").replace(/-/g, "–")}</span>`).join("")));
      area.append(lamp, h("div", { cls: "row" }), table, h("div", { cls: "row" }), inp, msg);
      area.children[1].append(play, speed); area.children[3].append(ok);
      return { intro: T("Ein Signal im Rauschen. Kurz · und lang – – die Lampe blinkt mit. Pausen trennen die Buchstaben.") };
    },
    code(r, area, solved) {
      const len = norm(r.loesung).length || 4;
      const digits = Array(len).fill(0);
      area.appendChild(h("div", { cls: "clue" }, r.daten.split(" / ").map(fmt).join("<br>")));
      const row = h("div", { cls: "dials" });
      const draw = () => row.querySelectorAll(".dial b").forEach((b, i) => { b.textContent = digits[i]; });
      for (let i = 0; i < len; i++) {
        row.appendChild(h("div", { cls: "dial" }, `<button type="button" data-d="${i}" data-s="1">▲</button><b>0</b><button type="button" data-d="${i}" data-s="-1">▼</button>`));
      }
      row.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; const i = +b.dataset.d; digits[i] = (digits[i] + 10 + +b.dataset.s) % 10; A.sfx("klick"); draw(); });
      const msg = h("p", { cls: "pz-msg" });
      const ok = h("button", { cls: "btn primary", type: "button", on: { click: () => {
        if (digits.join("") === norm(r.loesung)) solved(); else { A.sfx("metall"); msg.textContent = T("Das Schloss rührt sich nicht."); area.classList.add("shake"); setTimeout(() => area.classList.remove("shake"), 400); }
      } } }, T("Öffnen"));
      area.append(row, ok, msg);
      return { intro: T("Ein Zahlenschloss. Irgendwo hier steckt der Hinweis.") };
    },
    ventile(r, area, solved) {
      const [sz, presses] = r.daten.split(":");
      const n = +sz, total = n * n;
      const masks = Array.from({ length: total }, (_, i) => {
        let m = 1 << i; const x = i % n, y = (i / n) | 0;
        if (x > 0) m |= 1 << (i - 1); if (x < n - 1) m |= 1 << (i + 1); if (y > 0) m |= 1 << (i - n); if (y < n - 1) m |= 1 << (i + n);
        return m;
      });
      const startState = (presses || "").split(",").filter(Boolean).reduce((s, p) => s ^ masks[+p], 0); // Bit = zu
      let st = startState, moves = 0, hl = 0;
      const grid = h("div", { cls: "valves", style: `grid-template-columns:repeat(${n},1fr)` });
      const counter = h("p", { cls: "pz-msg" });
      const draw = () => {
        grid.innerHTML = "";
        for (let i = 0; i < total; i++) grid.appendChild(h("button", { type: "button", cls: "valve" + (st & (1 << i) ? " shut" : " open") + (hl & (1 << i) ? " hl" : ""), "data-i": i, "aria-label": T("Ventil {n}", { n: i + 1 }) },
          `<svg viewBox="-20 -20 40 40"><circle r="15" fill="none" stroke="currentColor" stroke-width="3"/><path d="M-15 0H15M0-15V15M-10-10L10 10M10-10L-10 10" stroke="currentColor" stroke-width="2"/><circle r="4" fill="currentColor"/></svg>`));
        counter.textContent = st ? T("Züge: {n}", { n: moves }) + " · " + T("noch {n} Ventile zu", { n: popcount(st) }) : T("Alle Ventile offen!");
      };
      const popcount = v => { let c = 0; while (v) { c += v & 1; v >>>= 1; } return c; };
      grid.addEventListener("click", e => {
        const b = e.target.closest(".valve"); if (!b || !st) return;
        const i = +b.dataset.i; st ^= masks[i]; moves++; hl &= ~(1 << i); A.sfx(st ? "metall" : "blasen"); draw();
        if (!st) solved();
      });
      const reset = h("button", { cls: "btn ghost", type: "button", on: { click: () => { st = startState; moves = 0; hl = 0; draw(); } } }, T("↺ Von vorn"));
      const solve = () => { // kürzeste Lösung vom aktuellen Stand (bis 4×4 per Durchprobieren)
        let best = -1, bestC = 99;
        for (let c = 0; c < (1 << total); c++) { let s = st, k = 0; for (let i = 0; i < total; i++) if (c & (1 << i)) { s ^= masks[i]; k++; } if (!s && k < bestC) { best = c; bestC = k; } }
        return best;
      };
      draw();
      area.append(grid, counter, reset);
      if (!startState) setTimeout(solved, 900);   // Sicherheitsnetz: schon alles offen → nicht hängen bleiben
      return {
        intro: T("Jedes Rad dreht auch seine direkten Nachbarn mit. Ziel: alle Ventile offen (grün)."),
        solutionText: () => T("Die markierten Räder je einmal drehen."),
        onSolution: () => { const b = solve(); hl = b < 0 ? 0 : b; draw(); },
      };
    },
    frequenz(r, area, solved) {
      const target = r.daten.split(",").map(Number); // Stärke, Frequenz, Phase (je 1–9)
      const cur = [5, 5, 5];
      const cv = h("canvas", { width: 600, height: 220, cls: "scope" });
      const labels = [T("Stärke"), T("Frequenz"), T("Phase")];
      const sliders = labels.map((l, i) => {
        const inp = h("input", { type: "range", min: 1, max: 9, step: 1, value: 5, "aria-label": l });
        inp.addEventListener("input", () => { cur[i] = +inp.value; A.sfx("tropfen"); draw(); if (cur.every((v, k) => v === target[k])) solved(); });
        const lab = h("label", { cls: "slider" }, `<span>${l}</span>`); lab.appendChild(inp); return lab;
      });
      const wave = (x, v) => (v[0] / 9) * 85 * Math.sin(x * (0.012 + v[1] * 0.006) + v[2] * 0.7);
      let t0 = 0;
      const noise = Array.from({ length: 600 }, () => (Math.random() - 0.5) * 26);
      function draw() {
        const g = cv.getContext("2d"); g.clearRect(0, 0, 600, 220);
        g.strokeStyle = "rgba(255,255,255,.07)"; g.lineWidth = 1;
        for (let x = 0; x < 600; x += 50) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, 220); g.stroke(); }
        g.beginPath(); g.moveTo(0, 110); g.lineTo(600, 110); g.stroke();
        g.strokeStyle = "rgba(255,190,90,.75)"; g.lineWidth = 3; g.beginPath();
        for (let x = 0; x < 600; x++) g.lineTo(x, 110 - wave(x, target) - noise[(x + t0) % 600] * 0.6); g.stroke();
        g.strokeStyle = "#5dff8a"; g.lineWidth = 2.5; g.beginPath();
        for (let x = 0; x < 600; x++) g.lineTo(x, 110 - wave(x, cur)); g.stroke();
      }
      const anim = () => { if (!document.body.contains(cv)) return; t0 = (t0 + 3) % 600; draw(); setTimeout(() => requestAnimationFrame(anim), 60); };
      area.append(cv, ...sliders, h("p", { cls: "muted small" }, T("Orange: das verrauschte Signal · Grün: Deine Einstellung")));
      draw(); anim();
      return { intro: T("Bring die grüne Welle genau über das verrauschte Signal."), solutionText: () => labels.map((l, i) => l + " " + target[i]).join(", ") };
    },
    // ---------- Klangfolge: die Tonfolge nachspielen, jede Runde wird sie länger ----------
    klang(r, area, solved, rec) {
      const seq = r.daten.split(",").map(Number), n = Math.max(5, ...seq);
      const rounds = [Math.min(3, seq.length), Math.ceil(seq.length * 0.66), seq.length].filter((v, i, a) => a.indexOf(v) === i);
      const COLS = ["#5fb0ff", "#7fe6c4", "#ffd27a", "#ff9fb0", "#c9a7ff", "#9fffd0", "#ffb347"];
      let round = 0, pos = 0, busy = true, timers = [];
      const organ = h("div", { cls: "organ" + (rec.hilfen >= 2 ? " num" : "") });
      for (let i = 1; i <= n; i++) organ.appendChild(h("button", { type: "button", cls: "pipe", "data-i": i, "aria-label": T("Pfeife {n}", { n: i }),
        style: `--pc:${COLS[i - 1]};--ph:${100 - (i - 1) * 9}%` }, `<span>${i}</span>`));
      const dots = h("div", { cls: "klang-dots" });
      const msg = h("p", { cls: "pz-msg" }, T("Tipp auf „Zuhören“."));
      const light = (i, ms) => { const b = organ.querySelector(`[data-i="${i}"]`); if (!b) return; b.classList.add("lit"); A.note(i); setTimeout(() => b.classList.remove("lit"), ms); };
      const drawDots = () => { dots.innerHTML = rounds.map((l, k) => `<i class="${k < round ? "ok" : k === round ? "cur" : ""}">${l}</i>`).join(""); };
      const playRound = () => {
        timers.forEach(clearTimeout); timers = [];
        busy = true; pos = 0; msg.textContent = T("Hör zu …");
        const len = rounds[round], gap = 640;
        seq.slice(0, len).forEach((v, k) => timers.push(setTimeout(() => light(v, 430), 450 + k * gap)));
        timers.push(setTimeout(() => { busy = false; msg.textContent = T("Jetzt Du – {n} Töne.", { n: len }); }, 450 + len * gap));
      };
      organ.addEventListener("click", e => {
        const b = e.target.closest(".pipe"); if (!b || busy) return;
        A.init(); const i = +b.dataset.i; light(i, 260);
        if (i !== seq[pos]) {
          busy = true; A.sfx("fehler"); msg.textContent = T("Das war ein anderer Ton. Noch einmal von vorn …");
          area.classList.add("shake"); setTimeout(() => { area.classList.remove("shake"); playRound(); }, 1200); return;
        }
        pos++;
        if (pos >= rounds[round]) {
          round++; drawDots(); busy = true;
          if (round >= rounds.length) { msg.textContent = T("Er antwortet!"); return setTimeout(solved, 600); }
          msg.textContent = T("Richtig! Es geht weiter …"); timers.push(setTimeout(playRound, 1300));
        }
      });
      const start = h("button", { cls: "btn primary", type: "button", on: { click: () => { A.init(); start.textContent = T("↺ Noch einmal hören"); playRound(); } } }, T("▶ Zuhören"));
      drawDots();
      area.append(dots, organ, msg, start);
      return {
        intro: T("Hör Dir die Tonfolge an und spiel sie auf den Pfeifen nach. Jede Runde wird sie länger. (Ohne Ton geht es auch – die Pfeifen leuchten mit.)"),
        solutionText: () => T("Die Pfeifen von links gezählt: {seq}", { seq: seq.join(" – ") }),
        onHint: k => { if (k >= 2) organ.classList.add("num"); },
      };
    },

    // ---------- Schiebebild: Teile verschieben, bis das Bild wieder stimmt ----------
    schiebe(r, area, solved, rec) {
      const [ns, seedS, movesS, pic] = r.daten.split(":"), n = +ns || 3, N = n * n;
      let st = Array.from({ length: N }, (_, i) => i), e = N - 1, prev = -1, seed = +seedS || 7;
      const rnd = () => (seed = (seed * 9301 + 49297) % 233280) / 233280;
      const nb = p => { const x = p % n, y = (p / n) | 0, o = []; if (x > 0) o.push(p - 1); if (x < n - 1) o.push(p + 1); if (y > 0) o.push(p - n); if (y < n - 1) o.push(p + n); return o; };
      for (let k = 0; k < (+movesS || 40); k++) { const c = nb(e).filter(q => q !== prev), q = c[Math.floor(rnd() * c.length)]; [st[e], st[q]] = [st[q], st[e]]; prev = e; e = q; }
      if (st.every((v, i) => v === i)) { const q = nb(e)[0]; [st[e], st[q]] = [st[q], st[e]]; e = q; }
      const start = st.slice(), startE = e;
      const url = `url("data:image/svg+xml,${encodeURIComponent(PICTURES[pic] ? PICTURES[pic]() : PICTURES.noten())}")`;
      const board = h("div", { cls: "slide" + (rec.hilfen >= 2 ? " num" : ""), style: `--n:${n}` });
      const tiles = st.map((_, id) => {
        const t = h("button", { type: "button", cls: "tile" + (id === N - 1 ? " gap" : ""), "data-id": id, "aria-label": T("Teil {n}", { n: id + 1 }) }, `<span>${id + 1}</span>`);
        t.style.backgroundImage = url;
        t.style.backgroundPosition = `${(id % n) / (n - 1) * 100}% ${((id / n) | 0) / (n - 1) * 100}%`;
        board.appendChild(t); return t;
      });
      let moves = 0;
      const msg = h("p", { cls: "pz-msg" });
      const draw = () => {
        st.forEach((id, p) => { tiles[id].style.transform = `translate(${(p % n) * 100}%, ${((p / n) | 0) * 100}%)`; });
        msg.textContent = moves ? T("Züge: {n}", { n: moves }) : T("Nur Teile direkt neben der Lücke lassen sich schieben.");
      };
      const win = () => st.every((v, i) => v === i);
      board.addEventListener("click", ev => {
        const t = ev.target.closest(".tile"); if (!t || board.classList.contains("done")) return;
        const p = st.indexOf(+t.dataset.id); if (nb(p).indexOf(e) < 0) return;
        [st[e], st[p]] = [st[p], st[e]]; e = p; moves++; A.sfx("klick"); draw();
        if (win()) { board.classList.add("done"); setTimeout(solved, 700); }
      });
      const preview = h("div", { cls: "slide-pre" }, `<small>${T("So soll es aussehen")}</small>`);
      preview.style.backgroundImage = url;
      const reset = h("button", { cls: "btn ghost", type: "button", on: { click: () => { st = start.slice(); e = startE; moves = 0; board.classList.remove("done"); draw(); } } }, T("↺ Von vorn"));
      area.append(h("div", { cls: "slide-wrap" }, ""), msg, reset);
      area.firstChild.append(board, preview);
      draw();
      return {
        intro: T("Schieb die Teile zurecht, bis das Bild wieder stimmt. Ein Teil fehlt – das ist die Lücke."),
        solutionText: () => T("Jule schiebt die Teile für Dich zurecht."),
        onHint: k => { if (k >= 2) board.classList.add("num"); },
        onSolution: () => { st = Array.from({ length: N }, (_, i) => i); e = N - 1; draw(); board.classList.add("done"); setTimeout(solved, 900); },
      };
    },

    // ---------- Leitungen: Rohrstücke drehen, bis es vom Einlass zum Auslass fließt ----------
    rohre(r, area, solved, rec) {
      const [io, layout] = r.daten.split(":"), [inR, outR] = io.split(">").map(Number);
      const rows = layout.split("/"), H = rows.length, Wd = rows[0].length;
      const base = [], rot = [];
      let hs = 0; for (const ch of r.titel) hs = (hs * 31 + ch.charCodeAt(0)) >>> 0;
      rows.forEach((row, y) => [...row].forEach((ch, x) => { base.push(PIPE[ch] || 0); hs = (hs * 1103515245 + 12345) >>> 0; rot.push(PIPE[ch] && PIPE[ch] !== 15 ? 1 + (hs >>> 8) % 3 : 0); }));
      const mask = i => { let m = base[i]; for (let k = 0; k < (rot[i] % 4 + 4) % 4; k++) m = ((m << 1) | (m >> 3)) & 15; return m; };
      const flow = () => {   // alle Felder, in die das Wasser vom Einlass aus gelangt
        const seen = new Set(), todo = [];
        const s = inR * Wd; if (mask(s) & 8) { seen.add(s); todo.push(s); }
        let out = false;
        while (todo.length) {
          const i = todo.pop(), x = i % Wd, y = (i / Wd) | 0, m = mask(i);
          if (x === Wd - 1 && y === outR && (m & 2)) out = true;
          [[1, 0, -1, 4], [2, 1, 0, 8], [4, 0, 1, 1], [8, -1, 0, 2]].forEach(([bit, dx, dy, opp]) => {
            const nx = x + dx, ny = y + dy, j = ny * Wd + nx;
            if (!(m & bit) || nx < 0 || ny < 0 || nx >= Wd || ny >= H || seen.has(j) || !(mask(j) & opp)) return;
            seen.add(j); todo.push(j);
          });
        }
        return { seen, out };
      };
      // Startzustand darf nicht schon fertig sein
      if (flow().out) rot[base.findIndex(m => m && m !== 15 && m !== 5 && m !== 10) >= 0 ? base.findIndex(m => m && m !== 15 && m !== 5 && m !== 10) : 0]++;
      const grid = h("div", { cls: "pipes", style: `grid-template-columns: 22px repeat(${Wd}, minmax(0,1fr)) 22px` });
      const arm = { 1: "M50 50V-2", 2: "M50 50H102", 4: "M50 50V102", 8: "M50 50H-2" };
      const cells = [];
      for (let y = 0; y < H; y++) {
        grid.appendChild(h("div", { cls: "pipe-io" + (y === inR ? " in" : "") }, y === inR ? "💧" : ""));
        for (let x = 0; x < Wd; x++) {
          const i = y * Wd + x, m = base[i];
          const d = [1, 2, 4, 8].filter(b => m & b).map(b => arm[b]).join("");
          const c = h("button", { type: "button", cls: "pcell" + (m ? "" : " empty"), "data-i": i, "aria-label": T("Rohr") },
            m ? `<svg viewBox="0 0 100 100"><g class="rg"><path d="${d}" class="pp-o"/><path d="${d}" class="pp-i"/><circle cx="50" cy="50" r="9" class="pp-c"/></g></svg>` : "");
          grid.appendChild(c); cells.push(c);
        }
        grid.appendChild(h("div", { cls: "pipe-io" + (y === outR ? " out" : "") }, y === outR ? "➤" : ""));
      }
      const msg = h("p", { cls: "pz-msg" });
      const draw = () => {
        const f = flow();
        cells.forEach((c, i) => { const g = c.querySelector(".rg"); if (g) g.style.transform = `rotate(${rot[i] * 90}deg)`; c.classList.toggle("wet", f.seen.has(i)); });
        msg.textContent = f.out ? T("Es fließt!") : T("Tipp ein Rohrstück an, um es zu drehen.");
        return f.out;
      };
      let done = false;
      grid.addEventListener("click", ev => {
        const c = ev.target.closest(".pcell"); if (!c || done || c.classList.contains("empty")) return;
        rot[+c.dataset.i]++; A.sfx("metall"); if (draw()) { done = true; A.sfx("blasen"); setTimeout(solved, 900); }
      });
      area.append(grid, msg);
      if (draw()) { done = true; setTimeout(solved, 900); }      // Sicherheitsnetz
      const pathCells = () => { const keep = rot.slice(); rot.fill(0); const s = flow().seen; keep.forEach((v, i) => { rot[i] = v; }); return s; };
      if (rec.hilfen >= 2) pathCells().forEach(i => cells[i].classList.add("hl"));
      return {
        intro: T("Dreh die Rohrstücke, bis eine durchgehende Leitung vom Einlass 💧 bis zum Auslass führt. Nicht jedes Stück wird gebraucht."),
        solutionText: () => T("Die markierten Stücke bilden die Leitung – Jule dreht sie für Dich richtig."),
        onHint: k => { if (k >= 2) pathCells().forEach(i => cells[i].classList.add("hl")); },
        onSolution: () => { pathCells().forEach(i => { cells[i].classList.add("hl"); rot[i] = Math.ceil(rot[i] / 4) * 4; }); if (draw()) { done = true; setTimeout(solved, 1100); } },
      };
    },

    // ---------- Sonarpeilung: wo sich die Ringe aller Bojen treffen, liegt das Ziel ----------
    sonar(r, area, solved, rec) {
      const [ns, tg, bs] = r.daten.split(":"), n = +ns, [tx, ty] = tg.split(",").map(Number);
      const buoys = bs.split(";").map(b => b.split(",").map(Number)).map(([x, y], k) => ({ x, y, d: Math.abs(x - tx) + Math.abs(y - ty), k }));
      const BC = ["#5fe0ff", "#ffd27a", "#ff9fd0"];
      const show = new Set(rec.hilfen >= 2 ? buoys.map(b => b.k) : []);
      const grid = h("div", { cls: "sonar", style: `grid-template-columns:repeat(${n},minmax(0,1fr))` });
      const cells = [];
      for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
        const b = buoys.find(q => q.x === x && q.y === y);
        const c = h("button", { type: "button", cls: "scell" + (b ? " buoy" : ""), "data-x": x, "data-y": y, style: b ? `--bc:${BC[b.k]}` : "" }, b ? `<b>${b.d}</b>` : "");
        grid.appendChild(c); cells.push(c);
      }
      const msg = h("p", { cls: "pz-msg" }, T("Tipp eine Boje an: Sie zeigt alle Felder in ihrer Entfernung."));
      const draw = () => cells.forEach(c => {
        const x = +c.dataset.x, y = +c.dataset.y;
        const hits = buoys.filter(b => show.has(b.k) && Math.abs(b.x - x) + Math.abs(b.y - y) === b.d);
        c.style.setProperty("--r1", hits[0] ? BC[hits[0].k] : "transparent");
        c.classList.toggle("ring", hits.length > 0);
        c.classList.toggle("ring2", hits.length > 1);
        c.classList.toggle("ring3", hits.length > 2);
      });
      let done = false;
      grid.addEventListener("click", ev => {
        const c = ev.target.closest(".scell"); if (!c || done) return;
        const x = +c.dataset.x, y = +c.dataset.y, b = buoys.find(q => q.x === x && q.y === y);
        if (b) { show.has(b.k) ? show.delete(b.k) : show.add(b.k); A.sfx("sonar"); draw(); return; }
        if (x === tx && y === ty) { done = true; c.classList.add("hit"); A.sfx("sonar"); msg.textContent = T("Echo! Da ist es."); setTimeout(solved, 900); return; }
        c.classList.add("miss"); A.sfx("tropfen"); msg.textContent = T("Nur Wasser. Das Echo kommt von woanders.");
      });
      area.append(grid, msg);
      draw();
      return {
        intro: T("Jede Boje kennt ihren Abstand zum Ziel – gezählt in Feldern, nur waagrecht und senkrecht, wie ein Taucher an der Leine. Wo die Ringe aller Bojen zusammentreffen, liegt das Ziel. Tipp dort hin."),
        solutionText: () => T("Spalte {x}, Reihe {y} (von links oben gezählt).", { x: tx + 1, y: ty + 1 }),
        onHint: k => { if (k >= 2) { buoys.forEach(b => show.add(b.k)); draw(); } },
        onSolution: () => { cells[ty * n + tx].classList.add("hint-t"); },
      };
    },
  };

  // ---------- Menü ----------
  function openMenu() {
    const wrap = h("div", { cls: "menu" });
    const ton = h("button", { cls: "btn", type: "button", on: { click: () => { S.einstellungen.ton = !S.einstellungen.ton; A.setOn(S.einstellungen.ton); drawSound(); saveSoon(); openMenu(); } } },
      S.einstellungen.ton ? T("🔊 Ton ist an") : T("🔇 Ton ist aus"));
    wrap.appendChild(ton);
    const lautlos = S.einstellungen.lautlos !== false;
    wrap.appendChild(h("button", { cls: "btn", type: "button", style: "margin-left:8px", on: { click: () => {
      S.einstellungen.lautlos = !lautlos; A.setSilentOk(S.einstellungen.lautlos); saveSoon(); openMenu(); } } },
      lautlos ? T("🔕 Ton auch bei Lautlos: an") : T("🔕 Ton auch bei Lautlos: aus")));
    wrap.appendChild(h("p", { cls: "muted small" }, T("Bei „aus“ richtet sich der Ton nach dem Lautlos-Schalter des iPhones.")));
    const sp = h("div", { cls: "seg" });
    Object.keys(TEMPO).forEach(k => sp.appendChild(h("button", { type: "button", cls: S.einstellungen.tempo === k ? "on" : "", on: { click: () => { S.einstellungen.tempo = k; saveSoon(); openMenu(); } } }, T(k))));
    wrap.appendChild(h("h3", {}, T("Textgeschwindigkeit"))); wrap.appendChild(sp);
    if (S.flags.plattenspieler) {
      const pl = h("div", { cls: "seg" });
      [["", T("Standard")], ["heim", T("Heimat")], ["ruhig", T("Ruhig")], ["chor", T("Chor")], ["wal", T("Wal")]].forEach(([v, l]) => pl.appendChild(h("button", { type: "button",
        cls: (S.einstellungen.platte || "") === v ? "on" : "", on: { click: () => { S.einstellungen.platte = v; saveSoon(); if (S.hub) setMusic(v || "bruecke"); openMenu(); } } }, l)));
      wrap.appendChild(h("h3", {}, T("🎶 Plattenspieler (Musik auf der Brücke)"))); wrap.appendChild(pl);
    }
    const auto = S.einstellungen.auto == null ? 2500 : S.einstellungen.auto;
    const ap = h("div", { cls: "seg" });
    [[0, T("aus")], [1500, T("1,5 s")], [2500, T("2,5 s")], [4000, T("4 s")]].forEach(([v, l]) => ap.appendChild(h("button", { type: "button", cls: auto === v ? "on" : "",
      on: { click: () => { S.einstellungen.auto = v; saveSoon(); openMenu(); } } }, l)));
    wrap.appendChild(h("h3", {}, T("Automatisch weiter"))); wrap.appendChild(ap);
    wrap.appendChild(h("p", { cls: "muted small" }, T("So lange wartet das Spiel nach einer Zeile, bevor es von selbst weitergeht. Bei Entscheidungen wartet es immer auf Dich.")));
    wrap.appendChild(h("h3", {}, T("Verlauf"))); wrap.appendChild(historyEl(40));
    if (EV) {
      wrap.appendChild(h("h3", {}, T("Spannungsereignisse")));
      const es = h("div", { cls: "seg" }), cur = S.einstellungen.ereignisse === false ? "aus" : S.einstellungen.ruhig ? "ruhig" : "normal";
      [["normal", T("Normal")], ["ruhig", T("Ruhiger")], ["aus", T("Überspringen")]].forEach(([v, l]) => es.appendChild(h("button", { type: "button", cls: cur === v ? "on" : "", on: { click: () => {
        S.einstellungen.ereignisse = v !== "aus"; S.einstellungen.ruhig = v === "ruhig"; S.einstellungen.zeit = v !== "aus"; saveSoon(); openMenu(); } } }, l)));
      wrap.appendChild(es);
      const gs = h("div", { cls: "seg" }), gc = S.einstellungen.grafik || "auto";
      [["auto", T("Automatisch")], ["schoen", T("Schön")], ["sparsam", T("Sparsam")]].forEach(([v, l]) => gs.appendChild(h("button", { type: "button", cls: gc === v ? "on" : "", on: { click: () => {
        S.einstellungen.grafik = v; saveSoon(); MEER.quality(v); openMenu(); } } }, l)));
      wrap.appendChild(h("p", { cls: "muted small" }, T("„Ruhiger“: mehr Zeit, weniger Gegner, ein Leben mehr. „Überspringen“: nur die Geschichte, ohne Zeitdruck (und ohne die Abzeichen dafür).")));
      wrap.appendChild(h("h3", {}, T("Grafik"))); wrap.appendChild(gs);
      wrap.appendChild(h("p", { cls: "muted small" }, T("„Sparsam“ hält Wasser und Bilder fast still und schont den Akku. „Automatisch“ schaltet selbst um, wenn das Gerät nicht mitkommt.")));
    }
    // ---- Zeitkapsel: das versiegelte Logbuch öffnet nur ein Funkspruch, den der Besitzer irgendwann verrät ----
    if (B && B.kapsel) {
      const kid = B.kapsel.kammer;
      wrap.appendChild(h("h3", {}, "🔒 " + esc(B.kapsel.titel)));
      if (KAM[kid]) {
        wrap.appendChild(h("button", { cls: "btn", type: "button", on: { click: () => {
          if (!S.hub) return toast(T("📡 Das Logbuch liest Du auf der Brücke."));
          closePanel(); play(EIN[kid]); } } }, T("📡 Logbuch erneut lesen")));
      } else {
        wrap.appendChild(h("p", { cls: "muted small" }, esc(B.kapsel.hinweis)));
        const row = h("div", { cls: "bchat-row" });
        const inp = h("input", { type: "text", maxlength: "40", placeholder: T("Funkspruch …"), autocomplete: "off", spellcheck: "false" });
        const send = () => {
          if (!inp.value.trim()) return;
          toast(T("📡 Sende …"));
          setTimeout(() => openChamber(kid, Siegel.wordKey(inp.value, B.salt, kid)).then(ok => {
            if (!ok) { A.sfx("fehler"); toast(T("📡 Nur Rauschen. Das war nicht der richtige Funkspruch.")); return; }
            saveSoon(); A.sfx("chor");
            if (S.hub) { closePanel(); play(EIN[kid]); } else { toast(T("📡 Das Siegel ist gebrochen. Lies das Logbuch auf der Brücke."), "gold"); openMenu(); }
          }), 60);
        };
        inp.addEventListener("keydown", e => { if (e.key === "Enter") send(); });
        row.appendChild(inp); row.appendChild(h("button", { cls: "btn", type: "button", on: { click: send } }, T("Senden")));
        wrap.appendChild(row);
      }
    }
    // ---- Name des Kapitäns ----
    wrap.appendChild(h("h3", {}, T("Name des Kapitäns")));
    const nameRow = h("div", { cls: "bchat-row" });
    const nameIn = h("input", { type: "text", maxlength: "24", placeholder: W.kapitaen || "Nemo", autocomplete: "off" });
    nameIn.value = (S.einstellungen.name || "");
    nameRow.appendChild(nameIn);
    nameRow.appendChild(h("button", { cls: "btn", type: "button", on: { click: () => {
      S.einstellungen.name = nameIn.value.trim().slice(0, 24); saveSoon(); toast(T("⚓ Willkommen an Bord, Kapitän {name}!", { name: capName() })); openMenu(); } } }, T("Speichern")));
    wrap.appendChild(nameRow);
    wrap.appendChild(h("p", { cls: "muted small" }, T("So nennt Dich die Crew. Leer lassen = {name}.", { name: qu(esc(W.kapitaen || "Nemo")) })));
    wrap.appendChild(h("h3", {}, T("Spiel")));
    wrap.appendChild(h("button", { cls: "btn danger", type: "button", on: { click: newGame } }, T("✦ Neues Spiel beginnen")));
    wrap.appendChild(h("p", { cls: "muted small" }, T("Abzeichen und freigeschaltete Enden bleiben erhalten. Gespeichert wird automatisch am Pi.")));
    openPanel("☰ " + T("Menü"), wrap);
  }
  function drawSound() {
    const b = $("#snd");
    b.textContent = !S.einstellungen.ton ? "🔇" : A.running() ? "🔊" : "🔈";
    b.title = !S.einstellungen.ton ? T("Ton ist aus") : A.running() ? T("Ton ist an") : T("Antippen, um den Ton zu starten");
  }
  function newGame() {
    if (S.szene || S.hub) { if (!confirm(T("Neues Spiel beginnen? Der aktuelle Fortschritt geht verloren (Abzeichen und Enden bleiben)."))) return; }
    S = fresh(S); dirty = true; save();
    closePanel(); $("#title").hidden = true; drawEnergy(); drawHull(); drawSound();
    A.init();
    play(W.start);
  }

  // ---------- Titel ----------
  function title() {
    const t = $("#title"), and = $("#title-teile"); if (and) and.hidden = false;
    t.hidden = false;
    setBg("titel");
    const has = S.szene || S.hub;
    const btns = $("#title-btns");
    btns.innerHTML = "";
    if (has) btns.appendChild(h("button", { cls: "btn primary big", type: "button", on: { click: () => { A.init(); t.hidden = true; resume(); } } }, T("▶ Weiterspielen")));
    btns.appendChild(h("button", { cls: "btn big" + (has ? "" : " primary"), type: "button", on: { click: () => { A.init(); newGame(); } } }, has ? T("✦ Neues Spiel") : T("▶ Abtauchen")));
    if (has) $("#title-info").textContent = kapN(S.kapitel || 0) + " · " + (W.kapitel[String(S.kapitel)] || "");
  }
  function resume() {
    if (S.kapitel != null) $("#chap").textContent = kapN(S.kapitel || 0) + " · " + (W.kapitel[String(S.kapitel)] || "");
    if (S.szene && W.szenen[S.szene]) {
      // an der zuletzt gezeigten Zeile wieder einsteigen
      const steps = W.szenen[S.szene].steps;
      let i = Math.min(S.idx, steps.length - 1);
      while (i > 0 && ["say", "choice", "puzzle", "event"].indexOf(steps[i].t) < 0) i--;
      play(S.szene, Math.max(0, i));
    } else hub();
  }

  // ---------- Meeresschnee ----------
  const Snow = (function () {
    const cv = $("#snow"), g = cv.getContext("2d");
    let parts = [], dens = 1, w = 0, hgt = 0;
    const reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
    function size() { const r = window.devicePixelRatio || 1; w = cv.width = innerWidth * r; hgt = cv.height = innerHeight * r; }
    function make() { return { x: Math.random() * w, y: Math.random() * hgt, r: (0.5 + Math.random() * 1.8) * (window.devicePixelRatio || 1), s: 0.15 + Math.random() * 0.5, d: Math.random() * 6.28 }; }
    function frame() {
      g.clearRect(0, 0, w, hgt);
      const n = Math.round(70 * dens);
      while (parts.length < n) parts.push(make());
      parts.length = n;
      g.fillStyle = "rgba(220,240,255,.5)";
      parts.forEach(p => { p.y += p.s; p.d += 0.01; p.x += Math.sin(p.d) * 0.3; if (p.y > hgt) { p.y = -5; p.x = Math.random() * w; } g.beginPath(); g.arc(p.x, p.y, p.r, 0, 6.28); g.fill(); });
      if (!reduce) requestAnimationFrame(frame);
    }
    size(); addEventListener("resize", size); frame();
    return { mode: v => { dens = v; } };
  })();
  // Tiefe: Die Bildebenen folgen ganz leicht dem Finger bzw. der Maus und treiben sonst langsam
  if (TEIL > 1 && !(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches)) {
    const stage = $("#stage"); let gx = 0, gy = 0, x = 0, y = 0, lastP = 0;
    addEventListener("pointermove", e => { gx = e.clientX / innerWidth * 2 - 1; gy = e.clientY / innerHeight * 2 - 1; lastP = performance.now(); }, { passive: true });
    setInterval(() => {
      if (document.hidden || !$("#ev").hidden || document.body.classList.contains("sparsam")) return;
      const now = performance.now(), frei = now - lastP > 4000, tx = frei ? Math.sin(now / 5200) * .8 : gx, ty = frei ? Math.cos(now / 6900) * .6 : gy;
      x += (tx - x) * .06; y += (ty - y) * .06; stage.style.setProperty("--mx", x.toFixed(3)); stage.style.setProperty("--my", y.toFixed(3));
    }, 40);
  }

  // ---------- Start ----------
  if (MEER) MEER.init($("#sea"));
  $("#stage").addEventListener("click", e => { if (e.target.closest("button, a, input, details, .panel, .hub")) return; tap(); });
  $("#dlg").addEventListener("click", e => { if (e.target.closest("button")) return; e.stopPropagation(); tap(); });
  document.addEventListener("keydown", e => {
    if (e.target.closest && e.target.closest("input")) return;
    if (EV && !$("#ev").hidden) return;
    if (e.key === " " || e.key === "Enter") { e.preventDefault(); tap(); }
    if (/^[1-9]$/.test(e.key)) { const b = document.querySelectorAll("#choices .choice")[+e.key - 1]; if (b) b.click(); }
    if (e.key === "Escape" && !$("#panel").hidden) $("#panel-close").click();
  });
  $("#menu").addEventListener("click", () => { A.init(); openMenu(); });
  $("#snd").addEventListener("click", () => {
    // Ton soll an sein, läuft aber noch nicht (iPhone braucht einen Fingertipp): nur einschalten, nicht umschalten
    if (S.einstellungen.ton && !A.running()) { A.init(); setTimeout(drawSound, 300); toast(T("🔊 Ton ist an")); return; }
    A.init(); S.einstellungen.ton = !S.einstellungen.ton; A.setOn(S.einstellungen.ton); drawSound(); saveSoon();
  });
  // jeder Fingertipp darf den Ton wecken
  document.addEventListener("pointerdown", () => { if (S && S.einstellungen.ton && !A.running()) { A.init(); setTimeout(drawSound, 300); } }, true);

  Promise.all([fetch("/story/world" + Q).then(r => { if (!r.ok) throw new Error("Welt " + r.status); return r.json(); }),
               fetch("/story/save" + Q).then(r => r.ok ? r.json() : { save: null })])
    .then(async ([bundle, sv]) => {
      if (!bundle.basis || !bundle.kammern) throw new Error("unbekanntes Weltformat");
      B = Object.assign({}, bundle.basis, { kammern: bundle.kammern });
      W = emptyWorld(bundle); VORHER = bundle.vorher || null;
      const old = sv.save;
      S = old && old.v === 1 && !old.neu ? Object.assign(fresh(), old) : fresh(old || {});
      delete S._gespeichert;
      S.kammern = S.kammern || {};
      if (!(await openChamber(B.kette[0]))) throw new Error(T("Die Startkammer lässt sich nicht öffnen."));
      const akt = Math.max(0, ...W.akte.filter(a => a.ab <= (S.kapitel || 0)).map(a => a.nr));
      for (let i = 1; i <= Math.min(akt, B.kette.length - 1); i++) await openChamber(B.kette[i]);
      for (const kid of Object.keys(S.kammern)) await openChamber(kid);
      sprachWechsel(); bauteileNachtragen(); remember();
      A.setSilentOk(S.einstellungen.lautlos !== false); A.setOn(S.einstellungen.ton); drawSound(); drawEnergy(); drawHull(); if (MEER) MEER.quality(S.einstellungen.grafik || "auto");
      $("#loading").hidden = true;
      title();
    })
    .catch(err => { $("#loading").innerHTML = T("Die Geschichte konnte nicht geladen werden.") + "<br><small>" + esc(err.message) + "</small>"; });
})();
