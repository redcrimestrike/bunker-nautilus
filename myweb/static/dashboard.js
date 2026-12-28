// Bedienung des Dashboards (ohne Bibliothek).
// Nach dem Neuladen (abhaken, löschen, speichern, automatisch jede Minute) an derselben Stelle bleiben:
// Statt der Pixel-Position merkt sich die Seite die Karte, die Du zuletzt angetippt hast (sonst die oben sichtbare),
// und wo sie auf dem Bildschirm stand. Ändert sich weiter oben etwas an der Höhe, springt das Bild trotzdem nicht.
(function () {
  "use strict";
  const KEY = "bn-anchor";
  try { history.scrollRestoration = "manual"; } catch (e) {}
  let tapped = null, userScrolled = false;
  const cardOf = (el) => el && el.closest && el.closest("section[id], .card[id]");
  document.addEventListener("pointerdown", (ev) => { tapped = cardOf(ev.target) || tapped; }, true);
  function pick() {
    if (tapped && document.contains(tapped)) {
      const r = tapped.getBoundingClientRect();
      if (r.bottom > 0 && r.top < innerHeight) return tapped;           // angetippte Karte ist noch zu sehen
    }
    const bar = document.querySelector(".topbar");
    const y = (bar ? bar.getBoundingClientRect().bottom : 0) + 12;
    return cardOf(document.elementFromPoint(innerWidth / 2, Math.min(innerHeight - 1, y)));
  }
  addEventListener("pagehide", () => {
    try {
      const el = pick();
      sessionStorage.setItem(KEY, JSON.stringify({ p: location.pathname, y: scrollY, id: el ? el.id : "",
        top: el ? el.getBoundingClientRect().top : 0, t: Date.now() }));
    } catch (e) {}
  });
  let saved = null;
  try { saved = JSON.parse(sessionStorage.getItem(KEY) || "null"); sessionStorage.removeItem(KEY); } catch (e) {}
  // nur nach einem Neuladen („?r=“) – wer von einer Unterseite zurückkommt, landet über „/#karte“ bei der Karte
  if (!saved || saved.p !== location.pathname || Date.now() - saved.t > 20000 || location.hash || !/[?&]r=/.test(location.search)) return;
  const apply = () => {
    if (userScrolled) return;
    const el = saved.id && document.getElementById(saved.id);
    const target = el ? scrollY + el.getBoundingClientRect().top - saved.top : saved.y;
    if (Math.abs(target - scrollY) <= 1) return;
    // sofort springen – nicht gleiten (die Seite hat sonst weiches Scrollen eingestellt)
    const root = document.documentElement, prev = root.style.scrollBehavior;
    root.style.scrollBehavior = "auto";
    try { window.scrollTo({ top: Math.max(0, target), left: 0, behavior: "instant" }); }
    catch (e) { window.scrollTo(0, Math.max(0, target)); }
    root.style.scrollBehavior = prev;
  };
  ["touchstart", "wheel", "keydown"].forEach((t) => addEventListener(t, () => { userScrolled = true; }, { once: true, passive: true }));
  apply();
  const hold = document.getElementById("bn-hold");          // bis hierher unsichtbar (siehe _dashboard_prelude.html)
  if (hold) requestAnimationFrame(() => { apply(); hold.remove(); });
  requestAnimationFrame(apply);
  addEventListener("load", apply);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(apply);
  setTimeout(apply, 350);
  // Später nachgeladene Teile (Diagramme, Bilder, Karten) verschieben die Seite noch – 3 s lang nachführen
  if (window.ResizeObserver) {
    const ro = new ResizeObserver(() => apply());
    ro.observe(document.body);
    setTimeout(() => ro.disconnect(), 1200);
  }
})();

(function () {
  const H = { "X-MyWeb": "1" };

  // Doppelt getippt? Dieselbe Eintragung direkt hintereinander zählt nur einmal (sonst steht die Aufgabe zweimal da).
  // Nach einem Fehler geht es sofort noch einmal.
  let last = null;
  function call(method, url, body) {
    const key = method === "POST" ? url + " " + JSON.stringify(body || null) : "";
    if (key && last && last.key === key) return last.run;
    const mine = { key, run: send(method, url, body) };
    last = mine;
    const free = () => { if (last === mine) last = null; };
    mine.run.then(() => setTimeout(free, 1500), free);
    return mine.run;
  }

  async function send(method, url, body) {
    const res = await fetch(url, {
      method,
      headers: body ? { ...H, "Content-Type": "application/json" } : H,
      body: body ? JSON.stringify(body) : undefined,
    });
    let data = null;
    try { data = await res.json(); } catch (e) {}
    // Schatzkiste gefunden (Aufgabe, Ausgabe, Notiz …)? Meldung über das Neuladen hinweg merken
    if (res.ok && data && data.chest && data.message) { try { sessionStorage.setItem("bn-flash", data.message); } catch (e) {} }
    // Geheimes Abzeichen entdeckt? Nach dem Neuladen groß zeigen
    if (res.ok && data && data.fund) { try { sessionStorage.setItem("bn-fund", JSON.stringify(data.fund)); } catch (e) {} }
    if (!res.ok) {
      let detail = data && data.detail;
      // Prüffehler kommen als Liste ([{msg: …}]) – sonst stünde da nur „[object Object]“
      if (Array.isArray(detail)) detail = detail.map((d) => (d && d.msg ? d.msg.replace(/^Value error, /, "") : String(d))).join("; ");
      throw new Error(detail || T("Fehler {n}", { n: res.status }));
    }
    return data;
  }

  function fail(e) { alert(T("Das hat nicht geklappt: ") + e.message); }

  // ---- Notizen & Zwischenablage: Formulare ----
  document.querySelectorAll("form.compose").forEach((form) => {
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const text = form.text.value.trim();
      if (!text) return;
      const body = { text };
      if (form.dataset.device) body.device = form.dataset.device;
      try { await call("POST", form.dataset.endpoint, body); form.text.value = ""; (window.bnReload ? bnReload() : location.reload()); }
      catch (e) { fail(e); }
    });
  });

  // ---- Löschen (Notizen, Ablage, Aufgaben) ----
  document.querySelectorAll("[data-delete]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (btn.dataset.confirm && !confirm(btn.dataset.confirm)) return;
      try { await call("DELETE", btn.dataset.delete); (window.bnReload ? bnReload() : location.reload()); } catch (e) { fail(e); }
    });
  });

  // ---- Aufgaben ----
  const taskForm = document.getElementById("task-form");
  if (taskForm) {
    const bell = document.getElementById("task-bell");
    const remindRow = document.getElementById("task-remind");
    let remindText = "";   // Schnellwahl ("morgen 9:00") – versteht der Server selbst
    bell.addEventListener("click", () => {
      remindRow.hidden = !remindRow.hidden;
      bell.setAttribute("aria-expanded", String(!remindRow.hidden));
      if (remindRow.hidden) { taskForm.remind.value = ""; remindText = ""; }
    });
    taskForm.remind.addEventListener("input", () => {
      remindText = "";
      remindRow.querySelectorAll("[data-remind]").forEach((b) => b.classList.remove("primary"));
    });
    remindRow.querySelectorAll("[data-remind]").forEach((btn) => {
      btn.addEventListener("click", () => {
        remindText = btn.dataset.remind;
        taskForm.remind.value = "";
        remindRow.querySelectorAll("[data-remind]").forEach((b) => b.classList.toggle("primary", b === btn));
      });
    });
    taskForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const text = taskForm.text.value.trim();
      if (!text) return;
      const body = { text };
      const remind = remindRow.hidden ? "" : (taskForm.remind.value || remindText);
      if (remind) body.remind = remind;
      try { await call("POST", "/tasks", body); taskForm.text.value = ""; (window.bnReload ? bnReload() : location.reload()); }
      catch (e) { fail(e); }
    });
  }

  // ---- Gewohnheiten ----
  // Belohnung: kleine Meldung + Konfetti, dann neu laden (Zahlen kommen vom Pi)
  function hbToast(text, good) {
    if (!text) return;
    const el = document.createElement("div");
    el.className = "hb-toast" + (good ? " good" : "");
    el.textContent = text;
    document.body.appendChild(el);
    requestAnimationFrame(() => el.classList.add("show"));
    setTimeout(() => { el.classList.remove("show"); setTimeout(() => el.remove(), 400); }, 4200);
  }
  function hbConfetti(from) {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const r = from.getBoundingClientRect(), bits = ["🔥", "✨", "🌊", "💧", "⭐", "🫧"];
    for (let i = 0; i < 18; i++) {
      const s = document.createElement("span");
      s.className = "hb-bit";
      s.textContent = bits[i % bits.length];
      s.style.left = (r.left + r.width / 2) + "px"; s.style.top = (r.top + r.height / 2) + "px";
      const a = Math.random() * Math.PI * 2, d = 40 + Math.random() * 70;
      s.style.setProperty("--dx", Math.cos(a) * d + "px"); s.style.setProperty("--dy", (Math.sin(a) * d - 40) + "px");
      document.body.appendChild(s);
      setTimeout(() => s.remove(), 1100);
    }
  }
  // Tage antippen (mindestens einer bleibt an) und Erinnerungszeiten als Kärtchen – iPhone-Uhrzeitrad statt Zifferntastatur
  document.querySelectorAll(".day-pick").forEach((pick) => {
    const hidden = pick.parentElement.querySelector('input[name="days"]');
    const sync = () => { hidden.value = [...pick.querySelectorAll(".dp.on")].map((b) => b.dataset.d).join(""); };
    pick.querySelectorAll(".dp").forEach((b) => b.addEventListener("click", () => {
      if (b.classList.contains("on") && pick.querySelectorAll(".dp.on").length === 1) return;
      b.classList.toggle("on"); b.setAttribute("aria-pressed", String(b.classList.contains("on"))); sync();
    }));
  });
  document.querySelectorAll(".time-pick").forEach((tp) => {
    const list = tp.querySelector(".tp-list"), hidden = tp.querySelector('input[name="reminders"]'), input = tp.querySelector(".tp-input");
    const sync = () => { hidden.value = [...list.querySelectorAll(".tp-chip")].map((c) => c.dataset.t).sort().join(","); };
    const chip = (t) => {
      const c = document.createElement("span"); c.className = "tp-chip"; c.dataset.t = t; c.textContent = "🔔 " + t;
      const x = document.createElement("button"); x.type = "button"; x.textContent = "✕"; x.setAttribute("aria-label", t + " entfernen");
      c.appendChild(x); return c;
    };
    list.addEventListener("click", (ev) => { if (ev.target.tagName === "BUTTON") { ev.target.parentElement.remove(); sync(); } });
    tp.querySelector("[data-tp-add]").addEventListener("click", () => {
      const t = (input.value || "").slice(0, 5);
      if (!/^\d\d:\d\d$/.test(t) || list.querySelector(`[data-t="${t}"]`)) return;
      if (list.querySelectorAll(".tp-chip").length >= 6) { alert(T("Höchstens 6 Erinnerungen pro Gewohnheit.")); return; }
      const after = [...list.querySelectorAll(".tp-chip")].find((c) => c.dataset.t > t);   // nach Uhrzeit einsortieren
      list.insertBefore(chip(t), after || null); sync();
    });
  });
  const habitForm = document.getElementById("habit-form");
  if (habitForm) habitForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = habitForm, text = f.text.value.trim();
    if (!text) return;
    try {
      const r = await call("POST", "/habits", { text, days: f.days.value, reminders: f.reminders.value, why: f.why.value });
      hbToast(r && r.message, true); setTimeout(() => (window.bnReload ? bnReload() : location.reload()), 1400);
    } catch (e) { fail(e); }
  });
  document.querySelectorAll("[data-habit]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const done = btn.dataset.done !== "1";
      btn.disabled = true;
      try {
        const r = await call("POST", `/habits/${btn.dataset.habit}/day`, { day: btn.dataset.day, done });
        if (done) {
          hbConfetti(btn);
          if (r && r.message) { hbToast(r.message, true); setTimeout(() => (window.bnReload ? bnReload() : location.reload()), 2600); return; }
        }
        (window.bnReload ? bnReload() : location.reload());
      } catch (e) { btn.disabled = false; fail(e); }
    });
  });
  document.querySelectorAll("[data-freeze]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        const r = await call("POST", `/habits/${btn.dataset.freeze}/freeze`, { day: btn.dataset.day });
        hbToast(r && r.message, true); setTimeout(() => (window.bnReload ? bnReload() : location.reload()), 2600);
      } catch (e) { btn.disabled = false; fail(e); }
    });
  });
  document.querySelectorAll("[data-edit]").forEach((form) => {
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        await call("PATCH", `/habits/${form.dataset.edit}`, { days: form.days.value, reminders: form.reminders.value, why: form.why.value });
        (window.bnReload ? bnReload() : location.reload());
      } catch (e) { fail(e); }
    });
  });
  // ---- Laptop/PC: Karten wie Mauersteine stapeln ----
  // Im festen Raster wird jede Karte so hoch wie ihre längste Nachbarin – kurze Karten (E-Mail, Bücher …) bekommen
  // dann große leere Flächen. Ab Laptop-Breite rechnet jede Karte ihre Höhe in kleine Rasterzeilen um und schließt
  // nach oben auf. Klappt man eine Karte auf oder zu, passt sich alles sofort an.
  (function masonry() {
    const grid = document.getElementById("cards");
    if (!grid || !window.ResizeObserver) return;
    const mq = matchMedia("(min-width: 961px)"), ROW = 4;
    let raf = 0;
    const layout = () => {
      raf = 0;
      const on = mq.matches;
      grid.classList.toggle("masonry", on);
      const gap = on ? parseFloat(getComputedStyle(grid).rowGap) || 0 : 0;
      for (const c of grid.children) {
        if (!on || c.offsetParent === null) { c.style.gridRowEnd = ""; continue; }
        const full = getComputedStyle(c).gridColumnEnd === "span 12" || c.classList.contains("span-12");
        const h = c.getBoundingClientRect().height;
        c.style.gridRowEnd = "span " + Math.max(1, Math.ceil((h + gap) / (ROW + gap)));
        c.dataset.full = full ? "1" : "";
      }
    };
    const soon = () => { if (!raf) raf = requestAnimationFrame(layout); };
    const ro = new ResizeObserver(soon);
    for (const c of grid.children) ro.observe(c);
    new MutationObserver(soon).observe(grid, { childList: true, attributes: true, subtree: false });
    (mq.addEventListener ? mq.addEventListener("change", soon) : mq.addListener(soon));
    addEventListener("load", soon);
    layout();
  })();

  // ---- Schatzkisten: dreimal antippen (jedes Tippen kann die Seltenheit steigern), dann öffnen ----
  // Jede Kiste bekommt eigene Farbverlauf-Namen: Sonst übernimmt sie die einer versteckten Kiste (z. B. in einer
  // eingeklappten Karte) – dann fehlt das Holz und nur die Beschläge bleiben übrig.
  let chestN = 0;
  const CHEST_SVG = () => { const k = ++chestN; return `<svg viewBox="0 0 120 104" aria-hidden="true">
    <defs><linearGradient id="cw${k}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#a8723c"/><stop offset="1" stop-color="#6b4220"/></linearGradient>
      <linearGradient id="cm${k}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
    <ellipse class="ch-shadow" cx="60" cy="99" rx="50" ry="5"/>
    <g class="ch-body">
      <rect x="10" y="46" width="100" height="48" rx="5" fill="url(#cw${k})"/>
      <path d="M10 62h100M10 78h100" stroke="#4a2c12" stroke-opacity=".45" stroke-width="1.5"/>
      <rect class="ch-band" x="22" y="46" width="10" height="48"/><rect class="ch-band" x="88" y="46" width="10" height="48"/>
      <rect class="ch-band" x="8" y="44" width="104" height="7" rx="2"/>
      <rect class="ch-band" x="51" y="44" width="18" height="22" rx="3"/>
      <path d="M60 52a3.5 3.5 0 0 1 2 6.4V62h-4v-3.6A3.5 3.5 0 0 1 60 52z" fill="#2a1a0c"/>
      <rect x="10" y="46" width="100" height="48" rx="5" fill="url(#cm${k})" opacity=".35"/>
    </g>
    <g class="ch-lid">
      <path d="M10 46V32Q10 9 60 9t50 23v14z" fill="url(#cw${k})"/>
      <path d="M14 30Q16 14 60 13" stroke="#fff" stroke-opacity=".18" stroke-width="3" fill="none"/>
      <path class="ch-band" d="M22 46V20q4-5 10-7v33zM88 46V13q6 2 10 7v26z"/>
      <rect class="ch-band" x="8" y="41" width="104" height="6" rx="2"/>
    </g>
  </svg>`; };
  document.querySelectorAll(".chest-mini").forEach((el) => { el.innerHTML = CHEST_SVG(); });

  function chestBurst(x, y, color, n, emojis) {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    for (let i = 0; i < n; i++) {
      const s = document.createElement("span");
      s.className = "hb-bit cm-bit";
      if (emojis) s.textContent = emojis[i % emojis.length];
      else s.style.background = color;
      s.style.left = x + "px"; s.style.top = y + "px";
      const a = Math.random() * Math.PI * 2, d = 60 + Math.random() * 120;
      s.style.setProperty("--dx", Math.cos(a) * d + "px"); s.style.setProperty("--dy", (Math.sin(a) * d - 60) + "px");
      document.body.appendChild(s);
      setTimeout(() => s.remove(), 1100);
    }
  }

  function openChestModal(data) {
    const tiers = data.tiers, steps = data.steps.length ? data.steps : [data.tier, data.tier, data.tier, data.tier];
    let tap = 0, cur = steps[0];
    const m = document.createElement("div");
    m.className = "chest-modal";
    m.setAttribute("role", "dialog"); m.setAttribute("aria-label", T("Schatzkiste öffnen"));
    m.innerHTML = `<div class="cm-rays"></div>
      <div class="cm-tier"></div>
      <button type="button" class="cm-chest" aria-label=T("Kiste antippen")>${CHEST_SVG()}</button>
      <div class="cm-hint"></div>
      <div class="cm-loot" hidden></div>
      <button type="button" class="btn primary cm-close" hidden>Einsammeln</button>`;
    document.body.appendChild(m);
    document.body.classList.add("cm-open");
    const chest = m.querySelector(".cm-chest"), label = m.querySelector(".cm-tier"), hint = m.querySelector(".cm-hint");
    const setTier = (t) => {
      cur = t;
      m.style.setProperty("--tier", tiers[t].color);
      m.dataset.tier = t;
      label.textContent = tiers[t].name;
    };
    const setHint = () => {
      const left = steps.length - 1 - tap;
      hint.innerHTML = left > 0 ? T("Tippe auf die Kiste! <b>{n}×</b>", { n: left }) : T("Jetzt öffnen! <b>👆</b>");
    };
    setTier(cur); setHint();
    requestAnimationFrame(() => m.classList.add("show"));
    const restart = (cls) => { chest.classList.remove(cls); void chest.offsetWidth; chest.classList.add(cls); };
    chest.addEventListener("click", () => {
      if (m.classList.contains("opened")) return;
      const r = chest.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      if (tap < steps.length - 1) {
        tap += 1;
        const next = steps[tap];
        if (next > cur) {
          setTier(next);
          restart("up");
          label.classList.remove("pop"); void label.offsetWidth; label.classList.add("pop");
          chestBurst(cx, cy, tiers[next].color, 26);
          if (navigator.vibrate) navigator.vibrate([30, 40, 60]);
        } else {
          restart("shake");
          chestBurst(cx, cy, tiers[cur].color, 6);
          if (navigator.vibrate) navigator.vibrate(20);
        }
        setHint();
        return;
      }
      // öffnen
      m.classList.add("opened");
      hint.textContent = "";
      chestBurst(cx, cy, tiers[cur].color, 40);
      chestBurst(cx, cy - 30, "", 14, cur >= 3 ? ["✨", "💎", "⭐", "🪙"] : ["✨", "🫧", "⭐"]);
      if (navigator.vibrate) navigator.vibrate(cur >= 3 ? [60, 50, 60, 50, 120] : 50);
      const loot = m.querySelector(".cm-loot");
      const cards = [`<div class="cm-card"><span>🌊</span><b>+${data.meters.toLocaleString(window.__L === "en" ? "en-GB" : "de-DE")} m</b><small>${T("Tiefe")}</small></div>`];
      if (data.item) cards.push(`<div class="cm-card item" style="--c: ${data.item.color}"><span>${data.item.icon}</span><b>${data.item.name}</b><small>${data.new_item ? T("Neu in der Schatzkammer!") : T("Fundstück · ") + data.item.tier_name}</small></div>`);
      if (data.freezer) cards.push(`<div class="cm-card"><span>🧊</span><b>${T("Streak-Freezer")}</b><small>${T("rettet einen verpassten Tag")}</small></div>`);
      loot.innerHTML = cards.join("");
      setTimeout(() => { loot.hidden = false; m.querySelector(".cm-close").hidden = false; }, 450);
    });
    m.querySelector(".cm-close").addEventListener("click", () => (window.bnReload ? bnReload() : location.reload()));
  }

  document.querySelectorAll("[data-chest]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        openChestModal(await call("POST", `/habits/chests/${btn.dataset.chest}/open`));
      } catch (e) { btn.disabled = false; fail(e); }
    });
  });


  // ---- Geschichten-Fenster (Adventkalender, Geburtstag) ----
  function openStoryModal(o) {
    const m = document.createElement("div");
    m.className = "chest-modal story-modal";
    m.style.setProperty("--tier", o.color || "#ffb52e");
    m.setAttribute("role", "dialog"); m.setAttribute("aria-label", o.title);
    const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    m.innerHTML = `<div class="cm-rays"></div>
      <div class="sm-icon">${o.icon}</div>
      <div class="sm-kicker">${esc(o.kicker || "")}</div>
      <h2 class="sm-title">${esc(o.title)}</h2>
      <p class="sm-text">${esc(o.text || "")}</p>
      <div class="cm-loot">${(o.gifts || []).map((g) => `<div class="cm-card"><b>${esc(g)}</b></div>`).join("")}</div>
      <button type="button" class="btn primary cm-close">${esc(o.button || T("Schön!"))}</button>`;
    if (o.origin) {
      m.style.setProperty("--ox", (o.origin.left + o.origin.width / 2) + "px");
      m.style.setProperty("--oy", (o.origin.top + o.origin.height / 2) + "px");
    }
    document.body.appendChild(m);
    document.body.classList.add("cm-open");
    void m.offsetWidth;                                       // Startzustand zeichnen, dann weich hineinwachsen
    requestAnimationFrame(() => m.classList.add("show", "opened"));
    setTimeout(() => {
      const r = m.querySelector(".sm-icon").getBoundingClientRect();
      chestBurst(r.left + r.width / 2, r.top + r.height / 2, o.color || "#ffb52e", 34);
      chestBurst(r.left + r.width / 2, r.top + r.height / 2 - 20, "", 14, o.emojis || ["✨", "⭐", "❄️"]);
      if (navigator.vibrate) navigator.vibrate([40, 40, 80]);
    }, 420);
    m.querySelector(".cm-close").addEventListener("click", () => {
      if (o.reload === false) {
        m.classList.remove("show");
        setTimeout(() => { m.remove(); document.body.classList.remove("cm-open"); if (o.onClose) o.onClose(); }, 380);
      } else (window.bnReload ? bnReload() : location.reload());
    });
  }

  // Türchen: schwingt an der linken Kante auf (dahinter leuchtet es), dann wächst das Fenster aus dem Türchen heraus.
  // Antwort vom Pi und Aufschwingen laufen gleichzeitig – kein Stocken, kein plötzliches Aufpoppen.
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  document.querySelectorAll("[data-door]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (btn.dataset.busy) return;
      btn.dataset.busy = "1";
      const fresh = !btn.classList.contains("open");
      if (fresh) btn.classList.add("opening");
      if (fresh && navigator.vibrate) navigator.vibrate(15);
      try {
        const [r] = await Promise.all([call("POST", `/advent/${btn.dataset.door}/open`), wait(fresh ? 650 : 0)]);
        const rect = btn.getBoundingClientRect();
        openStoryModal({ icon: r.day === 24 ? "🎄" : (r.gifts.length > 1 ? "🎁" : "✨"), kicker: T("Türchen {n}", { n: r.day }), title: r.title, text: r.text,
                         gifts: r.gifts, color: r.day === 24 ? "#ffb52e" : "#3ea8ff", emojis: ["❄️", "✨", "⭐", "🫧"],
                         origin: rect, button: r.already ? T("Schließen") : T("Einsammeln"), reload: !r.already,
                         onClose: () => { delete btn.dataset.busy; } });
      } catch (e) {
        btn.classList.remove("opening"); delete btn.dataset.busy; fail(e);
      }
    });
  });

  const bdayOpen = document.getElementById("bday-open");
  if (bdayOpen) bdayOpen.addEventListener("click", async () => {
    bdayOpen.disabled = true;
    bdayOpen.classList.add("unwrap");
    try {
      const r = await call("POST", "/birthday/open");
      const lines = r.message.split("\n");
      setTimeout(() => openStoryModal({ icon: "🎂", kicker: T("Von der ganzen Mannschaft"), origin: bdayOpen.getBoundingClientRect(), title: lines[0].replace(/^🎂\s*/, ""),
        text: r.already ? lines[0] : T("Die Nautilus hat für Dich den Laderaum geschmückt. Hier sind Deine Geschenke:"),
        gifts: r.gifts, color: "#ff3d6e", emojis: ["🎉", "🎈", "✨", "🎂", "💙"], button: "Danke!" }), 500);
    } catch (e) { bdayOpen.disabled = false; bdayOpen.classList.remove("unwrap"); fail(e); }
  });

  const bdaySave = document.getElementById("bday-save");
  const bdayInput = document.getElementById("bday-input");
  if (bdayInput && bdaySave) bdayInput.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); bdaySave.click(); } });
  if (bdaySave) bdaySave.addEventListener("click", async () => {
    try {
      await call("POST", "/birthday", { date: document.getElementById("bday-input").value.trim() });
      (window.bnReload ? bnReload() : location.reload());
    } catch (e) { fail(e); }
  });

  // Meldung von vor dem Neuladen (z. B. „Schatzkiste gefunden“) einmal zeigen
  try {
    const flash = sessionStorage.getItem("bn-flash");
    if (flash) { sessionStorage.removeItem("bn-flash"); setTimeout(() => hbToast(flash, true), 600); }
  } catch (e) {}

  // ---- Geheimes Abzeichen entdeckt: große Meldung ----
  function openFundModal(f) {
    const esc = (t) => String(t || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const m = document.createElement("div");
    m.className = "fund-modal";
    m.setAttribute("role", "dialog"); m.setAttribute("aria-modal", "true"); m.setAttribute("aria-label", T("Geheimes Abzeichen entdeckt"));
    m.innerHTML = `<div class="cm-rays"></div>
      <div class="fm-kicker">Geheimes Abzeichen entdeckt</div>
      <div class="fm-symbol">${esc(f.symbol)}</div>
      <div class="fm-name">${esc(f.name)}</div>
      <p class="fm-text">${esc(f.text)}</p>
      <button type="button" class="btn primary fm-close">Ins Logbuch</button>`;
    document.body.appendChild(m);
    document.body.classList.add("cm-open");
    requestAnimationFrame(() => m.classList.add("show"));
    const sym = m.querySelector(".fm-symbol").getBoundingClientRect();
    setTimeout(() => chestBurst(sym.left + sym.width / 2, sym.top + sym.height / 2, "#f2c14e", 30, ["✨", "🫧", "⭐"]), 350);
    if (navigator.vibrate) navigator.vibrate([40, 60, 40, 60, 120]);
    const close = () => { m.classList.remove("show"); document.body.classList.remove("cm-open"); setTimeout(() => m.remove(), 300); };
    const btn = m.querySelector(".fm-close");
    btn.addEventListener("click", close);
    m.addEventListener("keydown", (ev) => { if (ev.key === "Escape") close(); });
    setTimeout(() => btn.focus(), 400);
  }
  try {
    const fund = sessionStorage.getItem("bn-fund");
    if (fund) { sessionStorage.removeItem("bn-fund"); setTimeout(() => openFundModal(JSON.parse(fund)), 700); }
  } catch (e) {}

  // ---- Auf diesem Gerät angemeldet bleiben (Merkzettel direkt in der App setzen) ----
  document.querySelectorAll("[data-remember]").forEach((b) => b.addEventListener("click", async () => {
    b.disabled = true;
    try { hbToast((await call("POST", "/system/remember")).message, true); setTimeout(() => (window.bnReload ? bnReload() : location.reload()), 1400); }
    catch (e) { b.disabled = false; fail(e); }
  }));
  const rememberNo = document.getElementById("remember-no");
  if (rememberNo) rememberNo.addEventListener("click", () => {
    try { localStorage.setItem("bn-remember-no", String(Date.now())); } catch (e) {}
    document.getElementById("remember-bar").hidden = true;
  });

  // ---- Haushaltsbuch ----
  const budgetForm = document.getElementById("budget-form");
  if (budgetForm) budgetForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const text = budgetForm.text.value.trim();
    if (!text) return;
    const day = budgetForm.day ? budgetForm.day.value : "";
    try { await call("POST", "/budget", day ? { text, day } : { text }); (window.bnReload ? bnReload() : location.reload()); } catch (e) { fail(e); }
  });
  const hsForm = document.getElementById("hs-form");
  if (hsForm) hsForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      const d = await call("POST", "/highscores/entry", { board: Number(hsForm.board.value), value: hsForm.value.value });
      try { sessionStorage.setItem("bn-flash", d.message); } catch (e) {}
      (window.bnReload ? bnReload() : location.reload());
    } catch (e) { fail(e); }
  });
  if (budgetForm && budgetForm.day) budgetForm.day.addEventListener("change", () => {
    const v = budgetForm.day.value, t = document.getElementById("budget-day-text");
    const today = budgetForm.day.max;
    t.textContent = !v || v === today ? T("heute") : v.slice(8, 10) + "." + v.slice(5, 7) + ".";
    budgetForm.day.closest(".budget-day").classList.toggle("set", !!v && v !== today);
  });
  document.querySelectorAll("[data-task]").forEach((box) => {
    box.addEventListener("change", async () => {
      const item = box.closest(".task");
      item.classList.toggle("done", box.checked);   // sofort sichtbar, Server folgt
      try { await call("POST", `/tasks/${box.dataset.task}/done`, { done: box.checked }); }
      catch (e) { box.checked = !box.checked; item.classList.toggle("done", box.checked); fail(e); }
    });
  });

  // ---- Kopieren (auch über http:// und am iPhone) ----
  document.querySelectorAll("[data-copy]").forEach((btn) => {
    const label = btn.innerHTML;
    btn.addEventListener("click", async () => {
      const text = btn.closest(".item").querySelector(".hidden-copy").value;
      try {
        if (navigator.clipboard && window.isSecureContext) {
          await navigator.clipboard.writeText(text);
        } else {
          const ta = document.createElement("textarea");
          ta.value = text;
          ta.style.cssText = "position:fixed;top:0;left:0;opacity:0;font-size:16px";
          document.body.appendChild(ta);
          ta.focus(); ta.select(); ta.setSelectionRange(0, text.length);
          const ok = document.execCommand("copy");
          ta.remove();
          if (!ok) throw new Error();
        }
        btn.textContent = T("Kopiert ✓");
        setTimeout(() => (btn.innerHTML = label), 1500);
      } catch (e) { alert(T("Kopieren nicht möglich – bitte Text markieren und manuell kopieren.")); }
    });
  });

  // ---- Schnellbefehle → Nautilus-Terminal ----
  document.querySelectorAll("[data-terminal-cmd]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.dataset.confirm && !confirm(btn.dataset.confirm)) return;
      try { sessionStorage.setItem("myweb-terminal-cmd", btn.dataset.terminalCmd); } catch (e) {}
      location.href = "/terminal";
    });
  });

  // ---- Anmelde-Link (ohne Passwort öffnen) ----
  const loginOut = document.getElementById("login-out");
  const loginUrl = document.getElementById("login-url");
  function showLink(url) {
    loginUrl.value = url;
    loginOut.hidden = false;
    loginUrl.focus(); loginUrl.select();
  }
  const loginShow = document.getElementById("login-show");
  if (loginShow) loginShow.addEventListener("click", async () => {
    try { const d = await call("GET", "/system/login-link"); if (d.url) showLink(d.url); } catch (e) { fail(e); }
  });
  const loginNew = document.getElementById("login-new");
  if (loginNew) loginNew.addEventListener("click", async () => {
    if (loginNew.dataset.confirm && !confirm(loginNew.dataset.confirm)) return;
    try { const d = await call("POST", "/system/login-link"); showLink(d.url); } catch (e) { fail(e); }
  });
  const loginOff = document.getElementById("login-off");
  if (loginOff) loginOff.addEventListener("click", async () => {
    if (!confirm(loginOff.dataset.confirm)) return;
    try { await call("DELETE", "/system/login-link"); (window.bnReload ? bnReload() : location.reload()); } catch (e) { fail(e); }
  });
  const loginCopy = document.getElementById("login-copy");
  if (loginCopy) loginCopy.addEventListener("click", async () => {
    loginUrl.focus(); loginUrl.select(); loginUrl.setSelectionRange(0, loginUrl.value.length);
    let ok = false;
    try {
      if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(loginUrl.value); ok = true; }
      else ok = document.execCommand("copy");
    } catch (e) {}
    loginCopy.textContent = ok ? "Kopiert ✓" : T("Bitte manuell kopieren");
  });

  // ---- Karten zuklappen (pro Gerät gemerkt) ----
  const FOLD_KEY = "myweb-folded";
  let folded;
  try { const v = localStorage.getItem(FOLD_KEY); folded = new Set((v === null ? window.MYWEB_FOLD_DEFAULT || "" : v).split(" ").filter(Boolean)); }
  catch (e) { folded = new Set((window.MYWEB_FOLD_DEFAULT || "").split(" ")); }
  const saveFold = () => { try { localStorage.setItem(FOLD_KEY, [...folded].join(" ")); } catch (e) {} };
  function setFold(card, fold) {
    card.classList.toggle("folded", fold);
    const btn = card.querySelector(".fold-btn");
    if (btn) btn.setAttribute("aria-expanded", String(!fold));
    if (fold) folded.add(card.id); else folded.delete(card.id);
    if (!fold) {
      document.dispatchEvent(new CustomEvent("myweb:unfold", { detail: card.id }));
      window.dispatchEvent(new Event("resize"));   // Diagramme an die Breite anpassen
    }
  }
  document.querySelectorAll(".card[data-fold]").forEach((card) => {
    const head = card.querySelector(":scope > .card-head, :scope > .chart-head");
    if (!head) return;
    const btn = document.createElement("button");
    btn.type = "button"; btn.className = "fold-btn";
    btn.setAttribute("aria-label", T("Auf- oder zuklappen"));
    btn.innerHTML = '<svg class="ic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m6.5 9.5 5.5 5.5 5.5-5.5"/></svg>';
    head.appendChild(btn);
    setFold(card, folded.has(card.id));
    head.addEventListener("click", (ev) => {
      const hit = ev.target.closest("button, a, input, select, textarea, label");
      if (hit && hit !== btn) return;            // Knöpfe im Kopf (z. B. 24 Std/7 Tage) normal bedienen
      setFold(card, !card.classList.contains("folded"));
      saveFold();
    });
  });
  const fs = document.getElementById("fold-style");
  if (fs) fs.remove();   // ab jetzt übernehmen die Klassen
  // Sprung über die Kopfzeile → Karte aufklappen, Menü schließen
  function openTarget(hash) {
    const card = hash && document.getElementById(hash.slice(1));
    if (card && card.classList.contains("folded")) { setFold(card, false); saveFold(); }
  }
  document.querySelectorAll('.topbar a[href^="#"], .chips a[href^="#"], .tabbar a[href^="#"]').forEach((a) => a.addEventListener("click", () => {
    openTarget(a.getAttribute("href"));
    const more = a.closest("details"); if (more) more.open = false;
  }));
  if (location.hash) openTarget(location.hash);
  document.addEventListener("click", (ev) => {
    if (ev.target.closest("[data-open-more]")) return;      // Knopf "Mehr" unten steuert selbst
    document.querySelectorAll("details.more[open]").forEach((d) => {
      if (!d.contains(ev.target) || ev.target === d) d.open = false;  // auch Tipp auf den abgedunkelten Hintergrund
    });
  });

  // ---- Dateien hochladen ----
  const fileInput = document.getElementById("file-input");
  const drop = document.getElementById("file-drop");
  const upStatus = document.getElementById("upload-status");
  async function uploadFiles(list) {
    const items = [...list];
    if (!items.length) return;
    upStatus.hidden = false;
    let ok = 0;
    for (const [i, f] of items.entries()) {
      upStatus.textContent = `Lade ${i + 1}/${items.length}: ${f.name} …`;
      try {
        const res = await fetch(`/files?name=${encodeURIComponent(f.name)}&device=Dashboard`, {
          method: "POST", headers: { "X-MyWeb": "1", "Content-Type": f.type || "application/octet-stream" }, body: f,
        });
        if (!res.ok) { let d = null; try { d = await res.json(); } catch (e) {} throw new Error((d && d.detail) || T("Fehler {n}", { n: res.status })); }
        ok++;
      } catch (e) { alert(T("„{n}“ konnte nicht hochgeladen werden: {e}", { n: f.name, e: e.message })); }
    }
    upStatus.textContent = T("{a} von {b} hochgeladen ✓", { a: ok, b: items.length });
    if (ok) (window.bnReload ? bnReload() : location.reload());
  }
  if (fileInput) fileInput.addEventListener("change", () => uploadFiles(fileInput.files));
  if (drop) {
    ["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("over"); }));
    ["dragleave", "drop"].forEach((t) => drop.addEventListener(t, () => drop.classList.remove("over")));
    drop.addEventListener("drop", (e) => { e.preventDefault(); uploadFiles(e.dataTransfer.files); });
  }


  // ---- Kurzbefehl-Schlüssel ----
  const tokenForm = document.getElementById("token-form");
  if (tokenForm) {
    const out = document.getElementById("token-out"), val = document.getElementById("token-value");
    tokenForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const d = await call("POST", "/system/tokens", { name: tokenForm.name.value.trim() || "Kurzbefehl" });
        val.value = d.header; out.hidden = false; document.getElementById("token-hint").hidden = false;
        tokenForm.name.value = ""; val.focus(); val.select();
      } catch (e) { fail(e); }
    });
    document.getElementById("token-copy").addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      val.focus(); val.select(); val.setSelectionRange(0, val.value.length);
      let ok = false;
      try {
        if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(val.value); ok = true; }
        else ok = document.execCommand("copy");
      } catch (e) {}
      btn.textContent = ok ? "Kopiert ✓" : T("Bitte manuell kopieren");
    });
  }

  // ---- Nautilus entfernen: Sicherung herunterladen, Befehl kopieren ----
  const backupBtn = document.getElementById("backup-get");
  if (backupBtn) {
    backupBtn.addEventListener("click", async () => {
      const label = backupBtn.innerHTML;
      backupBtn.disabled = true; backupBtn.textContent = T("Sicherung wird erstellt …");
      try {
        const r = await fetch("/system/sicherung", { headers: { "X-MyWeb": "1" }, credentials: "same-origin" });
        if (!r.ok) { let msg = T("Sicherung fehlgeschlagen (") + r.status + ")"; try { msg = (await r.json()).detail || msg; } catch (e) {} throw new Error(msg); }
        const blob = await r.blob();
        const name = ((r.headers.get("content-disposition") || "").match(/filename="?([^";]+)"?/) || [])[1] || "nautilus-sicherung.zip";
        const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name;
        document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
        backupBtn.innerHTML = label;
      } catch (e) { fail(e); backupBtn.innerHTML = label; }
      backupBtn.disabled = false;
    });
    document.getElementById("remove-copy").addEventListener("click", async (ev) => {
      const btn = ev.currentTarget, cmd = document.getElementById("remove-cmd");
      const range = document.createRange(); range.selectNodeContents(cmd);
      const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range);
      let ok = false;
      try {
        if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(cmd.textContent.trim()); ok = true; }
        else ok = document.execCommand("copy");
      } catch (e) {}
      btn.textContent = ok ? "Kopiert ✓" : T("Bitte manuell kopieren");
    });
  }

  // ---- Akkustandschätzung (Schätzproben) ----
  document.querySelectorAll(".probe-row").forEach((row) => {
    const device = row.dataset.device;
    const body = () => ({ device, enabled: row.querySelector("input[type=checkbox]").checked,
                          times: row.querySelector(".probe-times").value });
    row.querySelector("[data-probe-save]").addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      try { const d = await call("POST", "/battery/probe", body());
            const inp = row.querySelector(".probe-times"), box = row.querySelector("input[type=checkbox]");
            inp.value = inp.defaultValue = d.times; box.defaultChecked = box.checked;   // gilt jetzt als gespeichert
            btn.textContent = T("Gespeichert ✓"); setTimeout(() => (btn.textContent = T("Speichern")), 1500); }
      catch (e) { fail(e); }
    });
    row.querySelector("[data-probe-test]").addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      try { const d = await call("POST", "/battery/probe/now", { device });
            btn.textContent = d.predicted != null ? T("Gesendet ✓ (Schätzung {n} %)", { n: d.predicted }) : T("Gesendet ✓"); }
      catch (e) { fail(e); }
    });
  });

  // ---- Gerät: umbenennen, falsch zugeordnete Akkumeldungen verschieben oder löschen ----
  (() => {
    const win = document.getElementById("geraet-fenster");
    if (!win || !win.showModal) return;
    const $ = (id) => document.getElementById(id), list = $("geraet-meldungen"), foot = $("geraet-fuss"), target = $("geraet-ziel");
    const reload = () => (window.bnReload ? bnReload() : location.reload());
    let device = "", changed = false;
    const chosen = () => [...list.querySelectorAll("input:checked")].map((x) => Number(x.value));
    const drawFoot = () => { const n = chosen().length; foot.hidden = !n; $("geraet-loeschen").textContent = `${T("Löschen")} (${n})`; $("geraet-verschieben").textContent = `${T("Verschieben")} (${n})`; };
    const when = (ts) => new Date(ts * 1000).toLocaleString(window.__L === "en" ? "en-GB" : "de-AT", { weekday: "short", day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" });
    async function load() {
      list.textContent = T("Lädt …"); foot.hidden = true;
      const d = await call("GET", "/battery/geraet/meldungen?device=" + encodeURIComponent(device));
      list.textContent = "";
      d.reports.forEach((r) => {
        const li = document.createElement("li"), label = document.createElement("label"), box = document.createElement("input");
        box.type = "checkbox"; box.value = r.id; box.addEventListener("change", drawFoot);
        const t = document.createElement("span"), b = document.createElement("b"), via = document.createElement("small");
        t.textContent = when(r.ts); b.textContent = `${String(r.battery).replace(/\s*%$/, "")} %${r.charging === 1 ? " ⚡" : ""}`; via.textContent = r.tag || "";
        label.append(box, t, b, via); li.append(label); list.append(li);
      });
      target.replaceChildren(...d.others.map((o) => new Option("→ " + o.name, o.device)));
      target.hidden = $("geraet-verschieben").hidden = !d.others.length;
    }
    document.querySelectorAll("[data-geraet]").forEach((btn) => btn.addEventListener("click", () => {
      device = btn.dataset.geraet; changed = false;
      $("geraet-titel").querySelector("span").textContent = btn.dataset.name; $("geraet-roh").textContent = device;
      $("geraet-name").value = btn.dataset.name; $("geraet-name").placeholder = device;
      win.showModal(); win.querySelector("[data-zu]").focus();
      load().catch((e) => { list.textContent = T("Meldungen gerade nicht verfügbar."); fail(e); });
    }));
    $("geraet-name-form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try { await call("POST", "/battery/geraet/name", { device, name: $("geraet-name").value }); changed = false; win.close(); reload(); } catch (e) { fail(e); }
    });
    const sortOut = async (to) => {
      const ids = chosen();
      if (!ids.length || (!to && !confirm(ids.length === 1 ? T("Diese Meldung endgültig löschen?") : T("Diese {n} Meldungen endgültig löschen?", { n: ids.length })))) return;
      try { await call("POST", "/battery/geraet/meldungen", to ? { device, ids, target: to } : { device, ids }); changed = true; } catch (e) { fail(e); return; }
      load().catch(() => win.close());               // keine Meldung mehr übrig = das Gerät gibt es nicht mehr
    };
    $("geraet-verschieben").addEventListener("click", () => sortOut(target.value));
    $("geraet-loeschen").addEventListener("click", () => sortOut(null));
    win.querySelector("[data-zu]").addEventListener("click", () => win.close());
    win.addEventListener("click", (ev) => { if (ev.target === win) win.close(); });
    win.addEventListener("close", () => { if (changed) reload(); });
  })();

  // ---- Werbeblocker: pausieren / einschalten ----
  document.querySelectorAll("[data-adblock]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const v = btn.dataset.adblock;
      btn.disabled = true;
      try {
        await call("POST", "/pihole/blocking", v === "on" ? { enabled: true } : { enabled: false, minutes: Number(v) });
        (window.bnReload ? bnReload() : location.reload());
      } catch (e) { fail(e); btn.disabled = false; }
    });
  });

  // ---- Werbeblocker: stärkere Sperrlisten ----
  const adl = document.getElementById("adlists");
  if (adl) {
    const box = adl.querySelector("[data-adlists]"), addBtn = adl.querySelector("[data-adlists-add]"), st = adl.querySelector("[data-adlists-state]");
    const k = (n) => n.toLocaleString(window.__L === "en" ? "en-GB" : "de-AT");
    async function load() {
      try {
        const d = await call("GET", "/pihole/lists");
        box.textContent = "";
        d.recommended.forEach((r) => {
          const li = document.createElement("li");
          const lab = document.createElement("label");
          const cb = document.createElement("input");
          cb.type = "checkbox"; cb.value = r.key; cb.checked = r.active || r.default; cb.disabled = r.active;
          const txt = document.createElement("span");
          const b = document.createElement("b"); b.textContent = r.name;
          const small = document.createElement("small"); small.textContent = r.hint;
          txt.append(b, small);
          lab.append(cb, txt);
          li.appendChild(lab);
          if (r.active) {
            const tag = document.createElement("span"); tag.className = "dpill good";
            tag.textContent = T("aktiv") + (r.domains ? " · " + k(r.domains) : "");
            const rm = document.createElement("button"); rm.type = "button"; rm.className = "btn small ghost"; rm.textContent = T("Entfernen");
            rm.addEventListener("click", async () => {
              if (!confirm(T("„{n}“ entfernen?", { n: r.name }))) return;
              rm.disabled = true;
              try { const res = await call("DELETE", "/pihole/lists/" + r.key); st.textContent = res.message; load(); } catch (e) { fail(e); rm.disabled = false; }
            });
            li.append(tag, rm);
          }
          box.appendChild(li);
        });
        addBtn.disabled = d.gravity.running;
        st.textContent = d.gravity.running ? T("⏳ Pi-hole lädt die Listen gerade neu …") : d.gravity.error ? "⚠️ " + d.gravity.error : d.count + T(" Sperrlisten insgesamt");
        if (d.gravity.running) setTimeout(load, 15000);
      } catch (e) { box.textContent = ""; st.textContent = "⚠️ " + (e.message || e); }
    }
    adl.addEventListener("toggle", () => { if (adl.open) load(); });
    addBtn.addEventListener("click", async () => {
      const keys = [...box.querySelectorAll("input:checked:not(:disabled)")].map((c) => c.value);
      if (!keys.length) return;
      addBtn.disabled = true;
      try { const res = await call("POST", "/pihole/lists", { keys }); st.textContent = res.message; setTimeout(load, 3000); }
      catch (e) { fail(e); addBtn.disabled = false; }
    });
  }

  // ---- Push-Test ----
  // ---- Neues Handy: ntfy-Thema erst auf Knopfdruck holen ----
  const ntfyBtn = document.getElementById("ntfy-zeigen");
  if (ntfyBtn) ntfyBtn.addEventListener("click", async () => {
    const box = document.getElementById("ntfy-neu");
    if (!box.hidden) { box.hidden = true; document.getElementById("ntfy-thema").textContent = ""; return; }
    try {
      const d = await call("GET", "/system/ntfy"), s = document.getElementById("ntfy-server");
      document.getElementById("ntfy-thema").textContent = d.topic;
      s.hidden = !(d.own_server || d.login);
      s.textContent = [d.own_server ? T("Eigener Server: {s} (in ntfy „Anderen Server verwenden“ einschalten).", { s: d.server }) : "", d.login ? T("Der Kanal braucht eine Anmeldung in der ntfy-App.") : ""].filter(Boolean).join(" ");
      box.hidden = false;
    } catch (e) { fail(e); }
  });
  const ntfyCopy = document.getElementById("ntfy-kopieren");
  if (ntfyCopy) ntfyCopy.addEventListener("click", async () => {
    const code = document.getElementById("ntfy-thema"); let ok = false;
    try { await navigator.clipboard.writeText(code.textContent); ok = true; } catch (e) {}
    if (!ok) try { const r = document.createRange(); r.selectNodeContents(code); const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r); ok = document.execCommand("copy"); } catch (e) {}
    ntfyCopy.textContent = ok ? T("Kopiert ✓") : T("Bitte markieren");
  });
  const auszeitBtn = document.getElementById("auszeit");
  if (auszeitBtn) auszeitBtn.addEventListener("click", async () => {
    auszeitBtn.disabled = true;
    try { const d = await call("POST", "/system/auszeit?an=" + auszeitBtn.dataset.an);
          try { sessionStorage.setItem("bn-flash", d.message); } catch (e) {}
          (window.bnReload ? bnReload() : location.reload()); }
    catch (e) { auszeitBtn.disabled = false; fail(e); }
  });
  [["push-test", ""], ["push-test-probe", "probe"]].forEach(([id, variant]) => {
    const btn = document.getElementById(id);
    if (!btn) return;
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try { await call("POST", "/system/notify-test" + (variant ? "?variant=" + variant : ""));
            btn.textContent = T("Gesendet ✓ – schau aufs Handy"); }
      catch (e) { fail(e); btn.disabled = false; }
    });
  });

  // ---- Automatische Updates an/aus ----
  const autoBox = document.getElementById("update-auto");
  if (autoBox) autoBox.addEventListener("change", async () => {
    autoBox.disabled = true;
    try { await call("POST", "/update/auto", { on: autoBox.checked }); }
    catch (e) { fail(e); autoBox.checked = !autoBox.checked; }
    autoBox.disabled = false;
  });

  // ---- Nautilus aktualisieren ----
  const pill = document.getElementById("update-pill");
  const text = document.getElementById("update-text");
  const runBtn = document.getElementById("update-run");
  const checkBtn = document.getElementById("update-check");
  const logBox = document.getElementById("update-log");
  let updating = false;

  function short(sha) { return sha ? sha.slice(0, 7) : "?"; }

  function showUpdate(info) {
    const job = info.job || {};
    if (job.log && job.log.length) {
      logBox.textContent = job.log.join("\n");
      logBox.classList.add("show");
    }
    if (info.error) {
      pill.textContent = T("Fehler"); pill.className = "pill";
      text.textContent = info.error;
      runBtn.hidden = true;
      return;
    }
    if (!info.latest) return;
    if (info.update_available) {
      pill.textContent = T("Update verfügbar"); pill.className = "pill new";
      const os = info.os ? info.os.version : short(info.current && info.current.sha);
      const pend = info.os_pending || [];
      text.textContent = `${os} → ${info.os_latest || short(info.latest.sha)}: ${info.latest.message}` +
        (pend.length === 1 && pend[0].details ? pend[0].details.map((d) => `\n– ${d}`).join("") : "") +
        (pend.length > 1 ? "\n" + T("{n} Updates werden gemeinsam eingespielt:", { n: pend.length }) + "\n" + pend.slice(0, 8).map((h) => `• ${h.version} – ${h.text}` + (h.details || []).map((d) => `\n   – ${d}`).join("")).join("\n") : "");
      runBtn.hidden = job.running;
    } else {
      pill.textContent = T("aktuell"); pill.className = "pill ok";
      text.textContent = T("Installiert: {v} ({s}) – neueste Version", { v: info.os ? info.os.name + " " + info.os.version : "", s: short(info.current && info.current.sha) });
      runBtn.hidden = true;
    }
  }

  async function loadUpdate(force) {
    try { showUpdate(force ? await call("POST", "/update/check") : await call("GET", "/update")); }
    catch (e) { pill.textContent = "?"; }
  }

  // Während des Updates: Fortschritt zeigen, nach dem Neustart Seite neu laden.
  async function follow() {
    updating = true;
    let sawRestart = false;
    for (let i = 0; i < 400; i++) {
      await new Promise((r) => setTimeout(r, 1500));
      try {
        const info = await call("GET", "/update");
        showUpdate(info);
        if (sawRestart) { (window.bnReload ? bnReload() : location.reload()); return; }
        if (info.job && !info.job.running && (info.job.error || !info.update_available)) { updating = false; return; }
      } catch (e) {
        sawRestart = true;                        // Server startet gerade neu
        logBox.textContent += T("\n… warte auf den Neustart");
      }
    }
  }

  if (checkBtn) {
    checkBtn.addEventListener("click", () => loadUpdate(true));
    runBtn.addEventListener("click", async () => {
      if (!confirm(T("Nautilus jetzt aktualisieren? Es ist danach etwa 15 Sekunden nicht erreichbar."))) return;
      runBtn.hidden = true;
      logBox.textContent = T("Starte Update …");
      logBox.classList.add("show");
      try { await call("POST", "/update/run"); follow(); } catch (e) { fail(e); loadUpdate(false); }
    });
    loadUpdate(false);
  }

  // ---- Temperatur & Betrieb: Modus umschalten ----
  document.querySelectorAll("[data-power]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (btn.dataset.confirm && !confirm(btn.dataset.confirm)) return;
      const all = document.querySelectorAll("[data-power]");
      all.forEach((b) => (b.disabled = true));
      try {
        const st = await call("POST", "/power", { mode: btn.dataset.power });
        all.forEach((b) => b.hasAttribute("aria-pressed") && b.setAttribute("aria-pressed", String(b.dataset.power === st.mode)));
        if (st.error) alert(st.error);
        (window.bnReload ? bnReload() : location.reload());
      } catch (e) { fail(e); }
      finally { all.forEach((b) => (b.disabled = false)); }
    });
  });

  // ---- Temperaturverlauf (24 Std) ----
  const tempBox = document.getElementById("temp-chart");
  let tempDrawn = false;
  const drawTemp = async () => {
    if (tempDrawn) return;
    tempDrawn = true;
    const svg = tempBox.querySelector("svg");
    const tip = document.getElementById("temp-tip");
    const NS = "http://www.w3.org/2000/svg", H = 180;
    const el = (n, a, p) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; };
    let pts;
    try { pts = await call("GET", "/power/history?hours=24"); } catch (e) { return; }
    const W = svg.clientWidth || 600;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    if (pts.length < 2) {
      const t = el("text", { x: W / 2, y: H / 2, "text-anchor": "middle" }, svg);
      t.textContent = T("Der Verlauf füllt sich – alle 5 Minuten kommt ein Messpunkt dazu.");
      return;
    }
    const target = parseFloat(tempBox.dataset.target) || 50;
    const temps = pts.map((p) => p.temp);
    const lo = Math.floor(Math.min(...temps, target) / 5) * 5 - 5;
    const hi = Math.ceil(Math.max(...temps, target) / 5) * 5 + 5;
    const m = { top: 8, right: 10, bottom: 22, left: 40 };
    const now = Date.now() / 1000, min = now - 24 * 3600;
    const x = (ts) => m.left + ((ts - min) / (now - min)) * (W - m.left - m.right);
    const y = (v) => m.top + (1 - (v - lo) / (hi - lo)) * (H - m.top - m.bottom);

    // Zeiten mit Modus T("Kühl") als helles Band
    let start = null;
    pts.forEach((p, i) => {
      const cool = p.governor === "powersave";
      if (cool && start === null) start = p.ts;
      if ((!cool || i === pts.length - 1) && start !== null) {
        el("rect", { x: x(start), y: m.top, width: Math.max(2, x(cool ? p.ts : p.ts) - x(start)), height: H - m.top - m.bottom, fill: "var(--accent-soft)" }, svg);
        start = null;
      }
    });
    for (let v = lo; v <= hi; v += 5) {
      el("line", { x1: m.left, x2: W - m.right, y1: y(v), y2: y(v), stroke: "var(--grid)", "stroke-width": 1 }, svg);
      if ((v - lo) % 10 === 0) { const t = el("text", { x: m.left - 6, y: y(v) + 4, "text-anchor": "end" }, svg); t.textContent = v + " °"; }
    }
    // Beschriftung zu vollen 6-Stunden-Zeiten (00:00, 06:00, 12:00, 18:00)
    const first = new Date(min * 1000); first.setMinutes(0, 0, 0);
    first.setHours(Math.ceil(first.getHours() / 6) * 6);
    for (let t0 = first.getTime() / 1000; t0 < now - 1800; t0 += 6 * 3600) {
      const d = new Date(t0 * 1000);
      const t = el("text", { x: x(t0), y: H - 6, "text-anchor": "middle" }, svg);
      t.textContent = `${String(d.getHours()).padStart(2, "0")}:00`;
    }
    el("line", { x1: m.left, x2: W - m.right, y1: y(target), y2: y(target), stroke: "var(--good)", "stroke-width": 1.5 }, svg);
    let d = "";
    pts.forEach((p, i) => {
      const gap = i > 0 && p.ts - pts[i - 1].ts > 30 * 60;   // Bunker Nautilus war aus → Lücke
      d += `${i === 0 || gap ? "M" : "L"}${x(p.ts).toFixed(1)},${y(p.temp).toFixed(1)}`;
    });
    el("path", { d, fill: "none", stroke: "var(--series-2)", "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
    const last = pts[pts.length - 1];
    el("circle", { cx: x(last.ts), cy: y(last.temp), r: 4, fill: "var(--series-2)", stroke: "var(--surface)", "stroke-width": 2 }, svg);

    // Fadenkreuz + Wert beim Darüberfahren/Antippen
    const cross = el("line", { y1: m.top, y2: H - m.bottom, stroke: "var(--muted)", "stroke-width": 1, opacity: 0 }, svg);
    const dot = el("circle", { r: 4, fill: "var(--series-2)", stroke: "var(--surface)", "stroke-width": 2, opacity: 0 }, svg);
    const hit = el("rect", { x: m.left, y: 0, width: W - m.left - m.right, height: H, fill: "transparent" }, svg);
    hit.addEventListener("pointermove", (ev) => {
      const box = svg.getBoundingClientRect();
      const ts = min + (((ev.clientX - box.left) / box.width) * W - m.left) / (W - m.left - m.right) * (now - min);
      const p = pts.reduce((a, b) => (Math.abs(b.ts - ts) < Math.abs(a.ts - ts) ? b : a));
      cross.setAttribute("x1", x(p.ts)); cross.setAttribute("x2", x(p.ts)); cross.setAttribute("opacity", .6);
      dot.setAttribute("cx", x(p.ts)); dot.setAttribute("cy", y(p.temp)); dot.setAttribute("opacity", 1);
      const t = new Date(p.ts * 1000);
      tip.textContent = "";
      const head = document.createElement("div"); head.className = "t";
      head.textContent = `${String(t.getHours()).padStart(2, "0")}:${String(t.getMinutes()).padStart(2, "0")}${window.__L === "en" ? "" : " Uhr"}`;
      const row = document.createElement("div"); row.className = "r";
      const val = document.createElement("b"); val.textContent = `${window.__L === "en" ? p.temp.toFixed(1) : p.temp.toFixed(1).replace(".", ",")} °C`;
      const mode = document.createElement("span"); mode.textContent = p.governor === "powersave" ? T("Kühl") : p.governor === "conservative" ? T("Ausgewogen") : T("Leistung");
      row.append(val, mode); tip.append(head, row);
      tip.style.display = "block";
      const scale = box.width / W;
      let left = x(p.ts) * scale + 12;
      if (left + tip.offsetWidth > box.width) left = x(p.ts) * scale - tip.offsetWidth - 12;
      tip.style.left = Math.max(0, left) + "px"; tip.style.top = "6px";
    });
    hit.addEventListener("pointerleave", () => { tip.style.display = "none"; cross.setAttribute("opacity", 0); dot.setAttribute("opacity", 0); });
  };
  if (tempBox) {
    if (tempBox.offsetParent !== null) drawTemp();   // sichtbar → gleich zeichnen
    document.addEventListener("myweb:unfold", (e) => { if (e.detail === "temperatur") drawTemp(); });
  }

  // ---- Jede Minute neu laden – nicht beim Tippen, während eines Updates oder wenn der Tab im Hintergrund ist ----
  setInterval(() => {
    const active = document.activeElement;
    const typing = active && active.matches("input, textarea");
    // Nur echte, ungespeicherte Eingaben zählen – vorausgefüllte Felder (z. B. Schätzproben-Uhrzeiten)
    // hätten das Neuladen sonst für immer blockiert.
    const draft = [...document.querySelectorAll("textarea.input, input.input")]
      .some((t) => !t.readOnly && t.value.trim() && t.value !== t.defaultValue);
    const unsavedProbe = [...document.querySelectorAll(".probe-row input[type=checkbox]")].some((b) => b.checked !== b.defaultChecked);
    const tokenOut = document.getElementById("token-out");
    const linkOpen = (loginOut && !loginOut.hidden) || (tokenOut && !tokenOut.hidden);
    const sheetOpen = document.querySelector("dialog[open], details.more[open]");
    if (!typing && !draft && !unsavedProbe && !updating && !linkOpen && !sheetOpen && !document.hidden) (window.bnReload ? bnReload() : location.reload());
  }, (Number(document.body.dataset.reload) || 60) * 1000);   // im Notfall nur alle 5 Minuten
  // Zurück aus dem Hintergrund und Seite älter als eine Minute → gleich frisch laden
  const loadedAt = Date.now();
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !updating && Date.now() - loadedAt > 60000) (window.bnReload ? bnReload() : location.reload());
  });

  // ---------- Live-Werte: Temperatur, Last, Takt alle 10 s (nur solange die Seite sichtbar ist) ----------
  const liveEls = document.querySelectorAll("[data-live]");
  if (liveEls.length) {
    const fmt = (v) => String(v).replace(".", ",");
    let busy = false;
    async function refreshLive() {
      if (document.hidden || busy) return;
      busy = true;
      try {
        const d = await call("GET", "/system/live");
        const vals = { temp: d.temp != null ? fmt(d.temp.toFixed(1)) : null, load: d.load_percent, clock: d.clock_mhz };
        liveEls.forEach((el) => { const v = vals[el.dataset.live]; if (v != null && el.textContent !== String(v)) el.textContent = v; });
        if (d.temp != null) {
          const m = document.querySelector('[data-live-meter="temp"]');
          if (m) { m.style.width = Math.min(d.temp, 100) + "%"; m.className = d.temp >= 75 ? "low" : d.temp >= 60 ? "mid" : ""; }
          const st = document.querySelector('[data-live-stat="temp"]');
          if (st) st.classList.toggle("warn", d.temp >= 75);
          const w = document.querySelector("[data-live-warm]");
          if (w) w.classList.toggle("warm", d.temp > d.target + 2);
        }
      } catch (e) { /* still – beim nächsten Mal wieder */ }
      busy = false;
    }
    setInterval(refreshLive, 10000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshLive(); });
  }
})();

// ---------- Exit-Node-Check: läuft das iPhone gerade über den Pi? ----------
// Vergleicht die Internet-Adresse dieses Geräts mit der des Zuhauses (vom Pi geholt). Nichts wird gespeichert.
(function () {
  const btn = document.getElementById("exitcheck-btn"), out = document.getElementById("exitcheck-out");
  if (!btn || !out) return;
  btn.addEventListener("click", async () => {
    btn.disabled = true; out.textContent = T("prüfe …");
    try {
      const [home, mine] = await Promise.all([
        fetch("/exitcheck/heim", { cache: "no-store" }).then((r) => r.json()),
        fetch("https://api.ipify.org?format=json", { cache: "no-store" }).then((r) => r.json()),
      ]);
      if (!home.ip) throw new Error(home.detail || T("Heim-Adresse unbekannt"));
      out.textContent = home.ip === mine.ip
        ? T("✅ Du surfst über den Pi – Deine Adresse ist die von zu Hause (") + mine.ip + T("). Zu Hause im WLAN ist das immer so.")
        : T("ℹ️ Du surfst direkt, nicht über den Pi (Deine Adresse ") + mine.ip + T(", zu Hause ") + home.ip + ").";
    } catch (e) {
      out.textContent = T("Check nicht möglich: ") + (e && e.message ? e.message : e);
    }
    btn.disabled = false;
  });
})();
