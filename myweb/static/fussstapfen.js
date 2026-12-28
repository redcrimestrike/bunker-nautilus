// Fußstapfen: 3D-Weltkugel mit Deiner Spur und leuchtenden Kugeln an Orten, an denen Du oft bist (je öfter, desto größer).
(function () {
  "use strict";
  const H = { "X-MyWeb": "1" };
  const $ = (id) => document.getElementById(id);
  const esc = (t) => String(t == null ? "" : t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  async function call(method, url, body) {
    const res = await fetch(url, { method, headers: body ? { ...H, "Content-Type": "application/json" } : H, body: body ? JSON.stringify(body) : undefined });
    let data = null; try { data = await res.json(); } catch (e) {}
    if (!res.ok) throw new Error((data && data.detail) || T("Fehler {n}", { n: res.status }));
    return data;
  }
  function toast(t) {
    const el = document.createElement("div"); el.className = "fs-toast"; el.textContent = t; document.body.appendChild(el);
    setTimeout(() => el.remove(), 3200);
  }
  $("fs-url") && ($("fs-url").textContent = location.origin + "/location");

  // ---------- Bedienfeld unten ----------
  const sheet = $("fs-sheet");
  $("fs-grab").addEventListener("click", () => sheet.classList.toggle("open"));
  document.querySelectorAll(".fs-tabs button").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll(".fs-tabs button").forEach((x) => x.classList.toggle("on", x === b));
    document.querySelectorAll("[data-pane]").forEach((p) => { p.hidden = p.dataset.pane !== b.dataset.tab; });
    sheet.classList.add("open");
  }));

  // ---------- Weltkugel ----------
  // Zwei Ansichten: privat „Sonar“ (Standard – nur das Erdfoto vom Pi; beim Hineinzoomen wird es dunkel mit Sonar-Gitter
  // und Ringen, damit nichts verschwimmt) und „Karte“ (Satellitenbild-Kacheln von Esri, scharf bis Straßenebene –
  // dafür sieht der Kartendienst, welche Gegend gerade angeschaut wird). Die Wahl gilt nur bis zum Schließen der Seite.
  const el = $("globe");
  const COLORS = { home: "#ffc542", top: "#3ee0ff", mid: "#4f9dff", low: "#b38bff" };
  const colorOf = (p) => (p.home ? COLORS.home : p.size > 0.6 ? COLORS.top : p.size > 0.3 ? COLORS.mid : COLORS.low);
  const TILE = (x, y, l) => `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${l}/${y}/${x}`;
  const SONAR_FROM = 0.45;                 // ab dieser Höhe (in Erdradien) beginnt die Sonar-Nahansicht
  let world = null, data = { places: [], paths: [] }, mapMode = false, grid = [], gridKey = "";

  // Kugel = leuchtende Glaskugel (bleibt beim Zoomen scharf, Größe nach Besuchen), Name daneben für benannte Orte
  function ball(p) {
    const d = document.createElement("button");
    d.type = "button"; d.className = "fs-ball"; d.style.setProperty("--c", colorOf(p));
    d.style.setProperty("--s", Math.round(14 + 30 * p.size) + "px");
    d.setAttribute("aria-label", p.name);
    d.innerHTML = '<i></i>' + (p.named || p.home ? `<span>${esc(p.name)}</span>` : "");
    d.addEventListener("click", (ev) => { ev.stopPropagation(); showPlace(p); });
    return d;
  }

  const niceStep = (deg) => [0.0005, 0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2].find((s) => s >= deg) || 5;
  function sonarGrid(pov) {
    const step = niceStep(pov.altitude * 6371 / 111 / 9);
    const n = 14, la0 = Math.round(pov.lat / step) * step, lo0 = Math.round(pov.lng / step) * step;
    const key = `${step}:${la0.toFixed(4)}:${lo0.toFixed(4)}`;
    if (key === gridKey) return grid;
    gridKey = key;
    const lines = [];
    for (let i = -n; i <= n; i++) {
      const la = la0 + i * step, lo = lo0 + i * step;
      lines.push({ grid: true, pts: Array.from({ length: 2 * n + 1 }, (_, k) => [la, lo0 + (k - n) * step]) });
      lines.push({ grid: true, pts: Array.from({ length: 2 * n + 1 }, (_, k) => [la0 + (k - n) * step, lo]) });
    }
    return (grid = lines);
  }

  function updateView() {
    if (!world) return;
    const pov = world.pointOfView();
    const near = !mapMode && pov.altitude < SONAR_FROM;
    // Erdfoto abdunkeln, je näher man kommt (nur Sonar) – der Brei verschwindet im Tiefseeblau
    const k = mapMode ? 1 : Math.max(0.1, Math.min(1, pov.altitude / SONAR_FROM));
    const mat = world.globeMaterial();
    if (mat && (mat.color || mat.emissive)) {
      if (!mat.color) { mat.color = mat.emissive.clone(); mat.needsUpdate = true; }   // die Bibliothek legt keine Farbe an
      mat.color.setRGB(0.04 + 0.96 * k, 0.12 + 0.88 * k, 0.22 + 0.78 * k);
    }
    const paths = data.paths.map((pts) => ({ pts }));
    world.pathsData(near ? paths.concat(sonarGrid(pov)) : paths);
    world.ringsData(near ? data.places.slice(0, 30) : []);
    world.ringMaxRadius(() => Math.max(0.002, pov.altitude * 1.2));
    document.body.classList.toggle("fs-near", near);
  }

  function build() {
    if (!window.Globe) { el.innerHTML = '<p class="fs-empty" style="padding-top:40vh">' + T("Die Weltkugel konnte nicht geladen werden.") + '</p>'; return; }
    world = new Globe(el, { animateIn: true })
      .backgroundColor("rgba(0,0,0,0)")
      .globeImageUrl(window.FS_EARTH)
      .showAtmosphere(true).atmosphereColor("#4fb4ff").atmosphereAltitude(0.18)
      .width(innerWidth).height(innerHeight)
      .pathPoints((d) => d.pts).pathPointLat((p) => p[0]).pathPointLng((p) => p[1]).pathPointAlt(0.00001)
      .pathColor((d) => (d.grid ? "rgba(62, 224, 255, .16)" : ["rgba(255, 197, 66, .2)", "rgba(255, 197, 66, .9)"]))
      .pathStroke(null).pathDashLength((d) => (d.grid ? 1 : 0.02)).pathDashGap((d) => (d.grid ? 0 : 0.004))
      .pathDashAnimateTime((d) => (d.grid ? 0 : 60000)).pathTransitionDuration(0)
      .ringLat("lat").ringLng("lon").ringColor((p) => (t) => `rgba(${p.home ? "255,197,66" : "62,224,255"},${(1 - t) * 0.6})`)
      .ringPropagationSpeed(0.002).ringRepeatPeriod(2600).ringResolution(48)
      .htmlLat("lat").htmlLng("lon").htmlAltitude(0.000005).htmlElement(ball)
      .htmlElementVisibilityModifier((e, visible) => { e.style.opacity = visible ? "" : "0"; e.style.pointerEvents = visible ? "" : "none"; });
    const c = world.controls();
    c.autoRotate = true; c.autoRotateSpeed = 0.35; c.minDistance = 100.15; c.zoomSpeed = 1.4; c.enableDamping = true;
    c.addEventListener("start", () => { c.autoRotate = false; });
    // Ansicht nachführen – auch beim Hinfliegen (das löst keine Wisch-Ereignisse aus)
    let last = "";
    setInterval(() => {
      const v = world.pointOfView(), key = `${v.lat.toFixed(3)}:${v.lng.toFixed(3)}:${v.altitude.toFixed(4)}:${mapMode}`;
      if (key !== last) { last = key; updateView(); }
    }, 200);
    addEventListener("resize", () => world.width(innerWidth).height(innerHeight));
    $("fs-map").addEventListener("click", toggleMap);
  }

  function toggleMap() {
    mapMode = !mapMode;
    world.globeTileEngineUrl(mapMode ? TILE : null);
    if (!mapMode) world.globeImageUrl(window.FS_EARTH);
    $("fs-map").textContent = mapMode ? "🛰️ Sonar" : "🗺️ Karte";
    $("fs-map").classList.toggle("on", mapMode);
    $("fs-attr").hidden = !mapMode;
    if (mapMode) toast(T("🗺️ Satellitenkarte (Esri) – der Kartendienst sieht die Gegend, die Du anschaust."));
    updateView();
  }

  function render() {
    if (!world) return;
    gridKey = "";
    world.htmlElementsData(data.places);
    updateView();
  }

  function flyTo(p, alt) {
    if (!world) return;
    // Eigendrehung UND ihren Restschwung stoppen – sonst wandert der Ort nach der Landung noch Kilometer zur Seite
    const c = world.controls();
    c.autoRotate = false; c.enableDamping = false; c.update();
    world.pointOfView({ lat: p.lat, lng: p.lon, altitude: alt || 0.003 }, 1800);
    setTimeout(() => { c.enableDamping = true; }, 1900);
  }

  // ---------- Orte ----------
  function placesList() {
    const ul = $("fs-places");
    if (!data.places.length) { ul.innerHTML = '<li class="fs-empty">' + T("Noch keine Orte – sobald Du ein paar Mal am selben Platz warst, erscheinen sie hier.") + '</li>'; return; }
    ul.innerHTML = data.places.map((p, i) => `<li class="fs-item" style="--c:${colorOf(p)}">
      <span class="fs-dot"></span>
      <span><span class="fs-name">${esc(p.name)}</span><br><span class="fs-meta">${visits(p)} · ${esc(p.hours)} · ${T("seit {d}", { d: `${p.first.slice(8, 10)}.${p.first.slice(5, 7)}.${p.first.slice(0, 4)}` })}</span></span>
      <span class="fs-actions"><button class="fs-btn" type="button" data-fly="${i}" title="${T("Hinfliegen")}">🎯</button>
        <button class="fs-btn" type="button" data-more="${i}" title="${T("Benennen oder löschen")}">⋯</button></span></li>`).join("");
    ul.querySelectorAll("[data-fly]").forEach((b) => b.addEventListener("click", () => { flyTo(data.places[+b.dataset.fly]); sheet.classList.remove("open"); }));
    ul.querySelectorAll("[data-more]").forEach((b) => b.addEventListener("click", () => showPlace(data.places[+b.dataset.more])));
  }

  function visits(p) { return p.visits === 1 ? T("1 Besuch") : T("{n} Besuche", { n: p.visits }); }

  function showPlace(p) {
    const pop = $("fs-pop");
    pop.innerHTML = `<h3>${esc(p.name)}</h3><p>${visits(p)} · ${esc(p.hours)} · ${T("zuerst {a} · zuletzt {b}", { a: esc(p.first), b: esc(p.last) })}</p>
      <div style="display:flex;flex-wrap:wrap;gap:6px">
        <button class="fs-btn primary" type="button" data-a="name">${T("✏️ Benennen")}</button>
        ${p.named ? `<button class="fs-btn" type="button" data-a="unname">${T("Namen entfernen")}</button>` : ""}
        <button class="fs-btn" type="button" data-a="fly">${T("🎯 Hinfliegen")}</button>
        <button class="fs-btn danger" type="button" data-a="del">${T("🗑️ Alle Punkte hier löschen")}</button>
        <button class="fs-btn" type="button" data-a="close">✕</button></div>`;
    pop.hidden = false;
    pop.querySelector('[data-a="close"]').onclick = () => { pop.hidden = true; };
    pop.querySelector('[data-a="fly"]').onclick = () => { flyTo(p); pop.hidden = true; sheet.classList.remove("open"); };
    pop.querySelector('[data-a="name"]').onclick = async () => {
      const name = prompt(T("Wie heißt dieser Ort?"), p.named ? p.name : "");
      if (!name) return;
      try { toast((await call("POST", "/location/name", { name, place: p.key })).message); pop.hidden = true; await load(); } catch (e) { alert(e.message); }
    };
    const un = pop.querySelector('[data-a="unname"]');
    if (un) un.onclick = async () => {
      try { toast((await call("POST", "/location/unname", { place: p.key })).message); pop.hidden = true; await load(); } catch (e) { alert(e.message); }
    };
    pop.querySelector('[data-a="del"]').onclick = async () => {
      if (!confirm(T("Alle Punkte bei „{n}“ endgültig löschen? Das lässt sich nicht rückgängig machen.", { n: p.name }))) return;
      try { toast((await call("POST", "/location/delete", { place: p.key })).message); pop.hidden = true; await load(); } catch (e) { alert(e.message); }
    };
  }

  // ---------- Verlauf: Tage → Punkte auswählen → löschen ----------
  document.querySelectorAll("[data-open-day]").forEach((btn) => btn.addEventListener("click", async () => {
    const li = btn.closest("[data-day]"), box = li.querySelector(".fs-day-pts"), day = li.dataset.day;
    if (box.innerHTML) { box.innerHTML = ""; btn.textContent = T("Anzeigen"); return; }
    btn.textContent = "…";
    try {
      const pts = await call("GET", `/location/points?day=${day}`);
      box.innerHTML = `<ul class="fs-pts">${pts.map((p) => `<li><label><input type="checkbox" value="${p.id}">
        <b>${esc(p.time)}</b><span>${esc(p.place)}</span></label></li>`).join("")}</ul>
        <div class="fs-bar"><button class="fs-btn danger" type="button" data-del-day>${T("Ganzen Tag löschen")}</button>
        <button class="fs-btn danger" type="button" data-del-sel disabled>${T("Ausgewählte löschen")}</button></div>`;
      btn.textContent = T("Schließen");
      const sel = box.querySelector("[data-del-sel]");
      box.addEventListener("change", () => { const n = box.querySelectorAll("input:checked").length; sel.disabled = !n; sel.textContent = n ? T("{n} ausgewählte löschen", { n }) : T("Ausgewählte löschen"); });
      sel.addEventListener("click", async () => {
        const ids = [...box.querySelectorAll("input:checked")].map((i) => +i.value);
        if (!ids.length || !confirm(ids.length === 1 ? T("1 Punkt endgültig löschen?") : T("{n} Punkte endgültig löschen?", { n: ids.length }))) return;
        try { toast((await call("POST", "/location/delete", { ids })).message); box.querySelectorAll("input:checked").forEach((i) => i.closest("li").remove()); await load(); } catch (e) { alert(e.message); }
      });
      box.querySelector("[data-del-day]").addEventListener("click", async () => {
        if (!confirm(T("Alle Punkte vom {d} endgültig löschen?", { d: `${day.slice(8, 10)}.${day.slice(5, 7)}.${day.slice(0, 4)}` }))) return;
        try { toast((await call("POST", "/location/delete", { day })).message); li.remove(); await load(); } catch (e) { alert(e.message); }
      });
    } catch (e) { btn.textContent = T("Anzeigen"); alert(e.message); }
  }));

  // ---------- Laden ----------
  async function load() {
    try { data = await call("GET", "/location/globe"); } catch (e) { toast(T("Konnte die Fußstapfen nicht laden: ") + e.message); return; }
    placesList();
    render();
    $("fs-sub").textContent = data.count ? T("{n} Punkte · {p} Orte", { n: data.count.toLocaleString(window.__L === "en" ? "en-GB" : "de-DE"), p: data.places.length }) : T("noch keine Standorte");
  }
  build();
  load().then(() => {
    // nach dem Einblenden der Kugel auf den letzten Standort drehen
    if (world && data.last) setTimeout(() => world.pointOfView({ lat: data.last.lat, lng: data.last.lon, altitude: 1.8 }, 1400), 700);
  });
})();
