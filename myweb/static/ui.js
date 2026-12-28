// Bunker Nautilus – Bedienung rund ums Design: Darstellung pro Gerät, Leiste unten am Handy, aktive Bereiche.
// Neu laden ohne Flackern: als Navigation mit „?r=…“ – dann schickt der Pi die Seite am Stück, und sie bleibt
// unsichtbar, bis sie wieder an derselben Stelle steht (siehe Scroll-Anker in dashboard.js).
window.bnReload = function () {
  try { location.replace(location.pathname + "?r=" + Date.now()); } catch (e) { location.reload(); }
};
(function () {
  "use strict";
  const root = document.documentElement;
  // Auftauch-Animation nur beim ersten Öffnen in dieser Sitzung (nicht bei den automatischen Neuladungen).
  // Läuft ein Intro, startet sie genau dann, wenn das Intro ausblendet – vorher bleibt alles unverändert.
  try {
    if (!sessionStorage.getItem("bn-entered")) {
      sessionStorage.setItem("bn-entered", "1");
      const go = () => { root.classList.add("enter"); setTimeout(() => root.classList.remove("enter"), 2200); };
      if (root.classList.contains("has-intro")) document.addEventListener("bn-intro-done", go, { once: true });
      else go();
    }
  } catch (e) {}
  const KEY = "bn-prefs";
  const THEME_BG = { light: "#f2f5f9", dark: "#0b1220", abyss: "#000000" };
  let prefs = {};
  try { prefs = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { prefs = {}; }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(prefs)); } catch (e) {} };

  // ---------- Einstellungen anwenden ----------
  function applyAttr(name) {
    const v = prefs[name];
    if (v) root.setAttribute("data-" + name, v); else root.removeAttribute("data-" + name);
  }
  function applyThemeColor() {
    document.querySelectorAll('meta[name="theme-color"]:not([media])').forEach((m) => m.remove());
    const bg = THEME_BG[prefs.theme];
    if (bg) {
      const m = document.createElement("meta");
      m.name = "theme-color"; m.content = bg;
      document.head.prepend(m);
    }
  }
  function applyHidden() {
    const ids = (prefs.hidden || []).filter((id) => /^[a-z-]+$/.test(id));
    let style = document.getElementById("hide-style");
    if (!style) { style = document.createElement("style"); style.id = "hide-style"; document.head.appendChild(style); }
    style.textContent = ids.map((id) =>
      `#${id},.topbar a[href='#${id}'],.more-menu a[href='#${id}'],.tabbar a[href='#${id}']{display:none!important}`).join("");
  }

  // ---------- Fenster "Darstellung" ----------
  const dialog = document.getElementById("prefs");
  function syncButtons() {
    document.querySelectorAll("[data-pref]").forEach((group) => {
      const cur = prefs[group.dataset.pref] || "";
      group.querySelectorAll("[data-value]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.value === cur)));
    });
  }
  document.querySelectorAll("[data-pref]").forEach((group) => {
    group.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-value]");
      if (!b) return;
      const name = group.dataset.pref;
      if (b.dataset.value) prefs[name] = b.dataset.value; else delete prefs[name];
      save(); applyAttr(name); syncButtons();
      if (name === "theme") applyThemeColor();
      // Diagramme neu zeichnen (Größe/Abstände können sich geändert haben)
      window.dispatchEvent(new Event("resize"));
    });
  });

  function deviceInfo() {
    const ua = navigator.userAgent;
    const touch = navigator.maxTouchPoints > 0;
    let kind = "Computer";
    if (/iPhone/.test(ua)) kind = "iPhone";
    else if (/iPad/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) kind = "iPad";
    else if (/Android/.test(ua)) kind = /Mobile/.test(ua) ? "Android-Handy" : "Android-Tablet";
    else if (/Macintosh/.test(ua)) kind = "Mac";
    else if (/Windows/.test(ua)) kind = "Windows-PC";
    else if (/Linux/.test(ua)) kind = "Linux";
    const w = window.innerWidth, h = window.innerHeight;
    const layout = w < 700 ? "Handy-Ansicht" : w <= 960 ? "Tablet-Ansicht (2 Spalten)" : w >= 1900 ? T("Großbild (4 Spalten)")
      : w >= 1440 ? "Breitbild (3 Spalten)" : "Computer-Ansicht (2 Spalten)";
    const dark = matchMedia("(prefers-color-scheme: dark)").matches;
    const app = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
    return [kind, layout, `${w}×${h}`, touch ? "Touch" : "Maus", dark ? "System: dunkel" : T("System: hell"), app ? "als App" : null]
      .filter(Boolean);
  }
  function buildCardToggles() {
    const box = document.getElementById("card-toggles");
    if (!box) return;
    box.textContent = "";
    const hidden = new Set(prefs.hidden || []);
    document.querySelectorAll(".grid > section.card[id]").forEach((card) => {
      const title = card.querySelector(".card-title");
      const name = (title ? title.textContent : card.id).replace(/\s+/g, " ").trim();
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "checkbox"; input.checked = !hidden.has(card.id);
      input.addEventListener("change", () => {
        const set = new Set(prefs.hidden || []);
        if (input.checked) set.delete(card.id); else set.add(card.id);
        prefs.hidden = [...set];
        if (!prefs.hidden.length) delete prefs.hidden;
        save(); applyHidden();
      });
      const span = document.createElement("span");
      span.textContent = name;
      label.append(input, span);
      box.appendChild(label);
    });
  }
  function openPrefs(ev) {
    if (ev) ev.preventDefault();
    const more = document.querySelector("details.more[open]");
    if (more) more.open = false;
    if (!dialog) return;
    const info = document.getElementById("device-info");
    if (info) {
      info.textContent = "";
      deviceInfo().forEach((t) => { const s = document.createElement("span"); s.className = "pill"; s.textContent = t; info.appendChild(s); });
    }
    syncButtons(); buildCardToggles();
    if (typeof dialog.showModal === "function") dialog.showModal(); else dialog.setAttribute("open", "");
  }
  function closePrefs() { if (dialog) { if (dialog.close) dialog.close(); else dialog.removeAttribute("open"); } }
  document.querySelectorAll("[data-open-prefs]").forEach((b) => b.addEventListener("click", openPrefs));
  document.querySelectorAll("[data-close-prefs]").forEach((b) => b.addEventListener("click", closePrefs));
  if (dialog) dialog.addEventListener("click", (ev) => { if (ev.target === dialog) closePrefs(); });   // Tipp daneben
  const reset = document.getElementById("prefs-reset");
  if (reset) reset.addEventListener("click", () => {
    if (!confirm(T("Darstellung auf diesem Gerät zurücksetzen?"))) return;
    prefs = {}; save();
    ["theme", "accent", "size", "density", "nav", "motion", "mottos", "intro"].forEach(applyAttr);
    applyThemeColor(); applyHidden(); syncButtons(); buildCardToggles();
  });
  function setAllFolded(fold) {
    const ids = fold ? [...document.querySelectorAll(".card[data-fold][id]")].map((c) => c.id) : [];
    try { localStorage.setItem("myweb-folded", ids.join(" ")); } catch (e) {}
    bnReload();
  }
  const foldAll = document.getElementById("fold-all"), unfoldAll = document.getElementById("unfold-all");
  if (foldAll) foldAll.addEventListener("click", () => setAllFolded(true));
  if (unfoldAll) unfoldAll.addEventListener("click", () => setAllFolded(false));
  if (location.hash === "#darstellung") openPrefs();

  // ---------- Leiste unten (Handy) ----------
  const more = document.querySelector("details.more");
  const moreBtn = document.querySelector("[data-open-more]");
  if (more && moreBtn) {
    moreBtn.addEventListener("click", () => { more.open = !more.open; });
    more.addEventListener("toggle", () => moreBtn.setAttribute("aria-expanded", String(more.open)));
  }
  document.querySelectorAll('[data-tab="top"]').forEach((a) => a.addEventListener("click", (ev) => {
    ev.preventDefault();
    window.scrollTo({ top: 0, behavior: root.getAttribute("data-motion") === "reduce" ? "auto" : "smooth" });
    if (location.hash) history.replaceState(null, "", location.pathname + location.search);
  }));

  // ---------- Aktiven Bereich markieren & Kopfzeilen-Schatten ----------
  const topbar = document.querySelector(".topbar");
  const links = [...document.querySelectorAll('.topbar nav a[href^="#"], .more-menu a[href^="#"], .tabbar a[href^="#"]')];
  const targets = [...new Set(links.map((a) => a.getAttribute("href").slice(1)))]
    .map((id) => document.getElementById(id)).filter((el) => el && el.id !== "top");
  function markActive() {
    const y = window.scrollY;
    if (topbar) topbar.classList.toggle("scrolled", y > 4);
    let current = "top";
    if (y > 120) {
      const line = (topbar ? topbar.offsetHeight : 60) + 40;
      for (const el of targets) {
        if (!el.offsetParent) continue;                // ausgeblendet
        const r = el.getBoundingClientRect();
        if (r.top <= line && r.bottom > line) { current = el.id; break; }
      }
    }
    links.forEach((a) => a.classList.toggle("active", a.getAttribute("href") === "#" + current));
  }
  let ticking = false;
  window.addEventListener("scroll", () => {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(() => { ticking = false; markActive(); });
  }, { passive: true });
  markActive();

  // ---------- Anordnung der Karten: für alle Geräte (am Pi gespeichert) ----------
  const grid = document.getElementById("cards");
  const post = (url, body) => fetch(url, { method: "POST", headers: { "X-MyWeb": "1", "Content-Type": "application/json" },
    body: JSON.stringify(body) });
  if (grid) {
    const list = document.getElementById("order-list"), modeBox = document.getElementById("layout-mode");
    const hint = document.getElementById("layout-hint"), saveBtn = document.getElementById("layout-save");
    const DEFAULT = [...grid.querySelectorAll(":scope > section.card[id]")].map((c) => c.id);
    let mode = grid.dataset.layoutMode || "smart";
    let order = (grid.dataset.layoutOrder || "").split(" ").filter((id) => DEFAULT.includes(id));
    DEFAULT.forEach((id) => { if (!order.includes(id)) order.push(id); });
    const nameOf = (id) => { const t = document.querySelector("#" + id + " .card-title"); return (t ? t.textContent : id).replace(/\s+/g, " ").trim(); };
    function render(movedId) {
      if (!list) return;
      list.textContent = "";
      list.classList.toggle("is-smart", mode === "smart");
      order.forEach((id, i) => {
        const li = document.createElement("li"), name = document.createElement("span");
        name.textContent = nameOf(id);
        li.appendChild(name);
        if (id === movedId) li.className = "moved";
        [["▲", -1, "nach oben"], ["▼", 1, "nach unten"]].forEach(([sign, step, label]) => {
          const b = document.createElement("button");
          b.type = "button"; b.textContent = sign; b.setAttribute("aria-label", name.textContent + " " + label);
          b.disabled = i + step < 0 || i + step >= order.length;
          b.addEventListener("click", () => { order.splice(i + step, 0, order.splice(i, 1)[0]); render(id); });
          li.appendChild(b);
        });
        list.appendChild(li);
      });
      modeBox.querySelectorAll("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
      hint.textContent = mode === "smart"
        ? T("Die Karten ordnen sich von selbst: Was Du am häufigsten aufsuchst, rückt nach oben. So sieht es gerade aus.")
        : T("Mit ▲ ▼ verschieben, dann speichern. Die Reihenfolge gilt auf allen Geräten.");
    }
    if (modeBox) modeBox.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-mode]");
      if (b) { mode = b.dataset.mode; render(); }
    });
    const def = document.getElementById("layout-default");
    if (def) def.addEventListener("click", () => { order = DEFAULT.slice(); mode = "custom"; render(); });
    if (saveBtn) saveBtn.addEventListener("click", async () => {
      saveBtn.disabled = true;
      try {
        const res = await post("/dashboard/layout", { mode, order });
        if (!res.ok) throw new Error(T("Fehler {n}", { n: res.status }));
        bnReload();
      } catch (e) { alert(T("Speichern hat nicht geklappt: ") + e.message); saveBtn.disabled = false; }
    });
    document.querySelectorAll("[data-open-prefs]").forEach((b) => b.addEventListener("click", () => render()));
    render();

    // Besuche zählen (für "Intelligent"): Sprung über Menü/Schnellzugriff oder Antippen in einer Karte – je Karte einmal pro Seitenaufruf
    const counted = new Set();
    const visit = (id, any) => {
      if ((!any && !DEFAULT.includes(id)) || counted.has(id)) return;
      counted.add(id);
      post("/dashboard/visit", { card: id }).catch(() => {});
    };
    document.addEventListener("click", (ev) => {
      const n = ev.target.closest("a[data-nav]");                 // Menüpunkt (auch Seiten wie Bücher, Statistik)
      if (n) { visit(n.dataset.nav, true); return; }
      const a = ev.target.closest('a[href^="#"]');
      if (a) { visit(a.getAttribute("href").slice(1)); return; }
      const card = ev.target.closest("#cards > section.card[id]");
      if (card && ev.target.closest("button, a, input, select, textarea, summary, label, .card-head")) visit(card.id);
    });
  }

  // ---------- App am Home-Bildschirm (PWA) ----------
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => { navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {}); });
  }
  if (document.body && document.body.dataset.offline) {        // zuletzt gesehener Stand, Pi nicht erreichbar
    const bar = document.createElement("div");
    bar.className = "offline-bar";
    bar.textContent = T("📴 Offline – das ist der zuletzt geladene Stand. Antippen zum Neuladen.");
    bar.addEventListener("click", () => bnReload());
    const alt = document.body.dataset.altUrl;
    if (alt && location.protocol === "https:") {                // „Tailscale-DNS verwenden“ aus? → alte Adresse geht trotzdem
      const a = document.createElement("a");
      a.className = "offline-alt"; a.href = alt.replace(/\/$/, "") + location.pathname + location.hash;
      a.textContent = T("Über die alte Adresse öffnen");
      a.addEventListener("click", (ev) => ev.stopPropagation());
      bar.append(document.createElement("br"), a);
    }
    document.body.prepend(bar);
  }
})();

// ---------- Sprache (Darstellung): gilt für das ganze Nautilus ----------
document.querySelectorAll("#pref-lang [data-lang]").forEach((b) => b.addEventListener("click", async () => {
  try {
    const r = await fetch("/system/lang", { method: "POST", headers: { "X-MyWeb": "1", "Content-Type": "application/json" },
      body: JSON.stringify({ lang: b.dataset.lang }) });
    if (!r.ok) throw new Error("HTTP " + r.status);
    location.reload();
  } catch (e) { alert(e.message); }
}));
