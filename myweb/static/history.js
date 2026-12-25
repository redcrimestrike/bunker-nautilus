// Akku-Verlauf im Dashboard – kleines Liniendiagramm in reinem SVG, ohne Bibliothek.
(function () {
  const root = document.getElementById("history");
  if (!root) return;

  const svg = document.querySelector("#history-chart svg");
  const wrap = document.getElementById("history-chart");
  const tip = document.getElementById("history-tip");
  const legend = document.getElementById("history-legend");
  const table = document.getElementById("history-table");
  const buttons = root.querySelectorAll(".seg button");
  const NS = "http://www.w3.org/2000/svg";
  const HEIGHT = 220;
  const SERIES = 6;              // Farbplätze in fester Reihenfolge
  const DAY = 864e5, HOUR = 36e5;
  const WEEKDAYS = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];

  let data = null;
  let state = null;              // Geometrie für Hover/Tastatur
  let cursor = -1;

  function stored(key, fallback) {
    try { return localStorage.getItem(key) || fallback; } catch (e) { return fallback; }
  }
  function store(key, value) {
    try { localStorage.setItem(key, value); } catch (e) {}
  }

  let hours = Number(stored("myweb-history-hours", "24"));

  function el(name, attrs, parent) {
    const node = document.createElementNS(NS, name);
    for (const k in attrs) node.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(node);
    return node;
  }

  const nameOf = (device) => (data.names && data.names[device]) || device;   // Anzeigename (die Farbe hängt am gemeldeten)

  // Farbe gehört zum Gerät, nicht zur Position im Zeitraum.
  function colorOf(device) {
    const i = data.all_devices.indexOf(device);
    return i >= 0 && i < SERIES ? `var(--series-${i + 1})` : "var(--muted)";
  }

  function fmtTime(ms, withDay) {
    const d = new Date(ms);
    const hm = d.toLocaleTimeString("de-AT", { hour: "2-digit", minute: "2-digit" });
    if (!withDay) return hm;
    return `${WEEKDAYS[d.getDay()]} ${d.getDate()}.${d.getMonth() + 1}. ${hm}`;
  }

  function ticks(min, max) {
    const span = max - min;
    const steps = [HOUR, 3 * HOUR, 6 * HOUR, 12 * HOUR, DAY, 2 * DAY, 5 * DAY, 7 * DAY];
    const step = steps.find((s) => span / s <= 6) || 7 * DAY;
    const t = new Date(min);
    t.setMinutes(0, 0, 0);
    if (step >= DAY) t.setHours(0);
    else t.setHours(Math.ceil(t.getHours() / (step / HOUR)) * (step / HOUR));
    const out = [];
    while (t.getTime() <= max) {
      if (t.getTime() >= min) out.push(t.getTime());
      if (step >= DAY) t.setDate(t.getDate() + step / DAY);
      else t.setTime(t.getTime() + step);
    }
    return { out, label: (ms) => {
      const d = new Date(ms);
      return step >= DAY ? `${d.getDate()}.${d.getMonth() + 1}.` : `${String(d.getHours()).padStart(2, "0")}:00`;
    } };
  }

  // Ab wann zwei Meldungen nicht mehr verbunden werden: je Gerät nach seinem üblichen
  // Meldeabstand (manche melden alle 10 Minuten, andere nur alle paar Stunden).
  function baseGap() {
    return hours <= 24 ? 4 * HOUR : hours <= 168 ? 12 * HOUR : 36 * HOUR;
  }
  function gapFor(series) {
    const pts = series.points;
    if (pts.length < 3) return baseGap();
    const steps = pts.slice(1).map((p, i) => p[0] - pts[i][0]).sort((a, b) => a - b);
    const median = steps[Math.floor(steps.length / 2)];
    return Math.min(Math.max(baseGap(), median * 2.5), 24 * HOUR);
  }

  function render() {
    svg.textContent = "";
    tip.style.display = "none";
    cursor = -1;
    const series = data.devices
      .slice()
      .sort((a, b) => data.all_devices.indexOf(a.device) - data.all_devices.indexOf(b.device));

    renderLegend(series);
    renderTable(series);

    const width = svg.clientWidth || 600;
    svg.setAttribute("viewBox", `0 0 ${width} ${HEIGHT}`);
    if (!series.length) {
      const t = el("text", { x: width / 2, y: HEIGHT / 2, "text-anchor": "middle" }, svg);
      t.textContent = T("Keine Akku-Meldungen in diesem Zeitraum.");
      state = null;
      return;
    }

    const wide = width >= 560 && series.length <= 4;
    // rechts Platz für die längste Endbeschriftung („Apple Watch 100 %“), links für „100 %“
    const labelW = Math.max(...series.map(s => (nameOf(s.device) + " 100 %").length)) * 6.4;
    const m = { top: 12, right: wide ? Math.min(170, Math.round(labelW) + 18) : 12, bottom: 24, left: 46 };
    const now = Date.now();
    const min = now - hours * HOUR;
    const x = (ms) => m.left + ((ms - min) / (now - min)) * (width - m.left - m.right);
    const y = (p) => m.top + (1 - p / 100) * (HEIGHT - m.top - m.bottom);

    // Gitter (Haarlinien) und Achsenbeschriftung
    for (const p of [0, 25, 50, 75, 100]) {
      el("line", { x1: m.left, x2: width - m.right, y1: y(p), y2: y(p), stroke: "var(--grid)", "stroke-width": 1 }, svg);
      const t = el("text", { x: m.left - 6, y: y(p) + 4, "text-anchor": "end" }, svg);
      t.textContent = p + " %";
    }
    const tk = ticks(min, now);
    for (const ms of tk.out) {
      const t = el("text", { x: x(ms), y: HEIGHT - 6, "text-anchor": "middle" }, svg);
      t.textContent = tk.label(ms);
    }

    // Warngrenze (Linie hier, Beschriftung zuletzt – damit keine Datenlinie sie verdeckt)
    const hasThreshold = data.threshold > 0 && data.threshold < 100;
    if (hasThreshold) {
      el("line", { x1: m.left, x2: width - m.right, y1: y(data.threshold), y2: y(data.threshold),
                   stroke: "var(--low)", "stroke-width": 1, opacity: 0.6 }, svg);
    }

    // Linien: durchgehend, wo regelmäßig gemeldet wurde; längere Funkstille wird
    // dünn gepunktet überbrückt (statt die Linie einfach abreißen zu lassen).
    for (const s of series) {
      s.gap = gapFor(s);
      const color = colorOf(s.device);
      let solid = "", bridge = "";
      const lonely = [];
      s.points.forEach(([ms, p], i) => {
        const px = x(Math.max(ms, min)).toFixed(1), py = y(p).toFixed(1);
        if (i === 0) { solid += `M${px},${py}`; return; }
        const [pms, pp] = s.points[i - 1];
        if (ms - pms > s.gap) {
          bridge += `M${x(Math.max(pms, min)).toFixed(1)},${y(pp).toFixed(1)}L${px},${py}`;
          solid += `M${px},${py}`;
        } else {
          solid += `L${px},${py}`;
        }
      });
      // Einzelne Meldungen ohne Nachbarn wären unsichtbar → kleiner Punkt
      s.points.forEach(([ms, p], i) => {
        const prevFar = i === 0 || ms - s.points[i - 1][0] > s.gap;
        const nextFar = i === s.points.length - 1 || s.points[i + 1][0] - ms > s.gap;
        if (prevFar && nextFar && ms >= min) lonely.push([ms, p]);
      });
      if (bridge) el("path", { d: bridge, fill: "none", stroke: color, "stroke-width": 1.5,
                               "stroke-dasharray": "1 5", "stroke-linecap": "round", opacity: 0.7 }, svg);
      el("path", { d: solid, fill: "none", stroke: color, "stroke-width": 2,
                   "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
      for (const [ms, p] of lonely) el("circle", { cx: x(ms), cy: y(p), r: 2.5, fill: color }, svg);
    }

    // Endpunkte (mit Ring in Flächenfarbe) und – wenn Platz ist – Direktbeschriftung
    const ends = series.map((s) => {
      const [ms, p] = s.points[s.points.length - 1];
      el("circle", { cx: x(ms), cy: y(p), r: 4, fill: colorOf(s.device), stroke: "var(--card)", "stroke-width": 2 }, svg);
      return { device: s.device, ms, p, ly: y(p) };
    });
    if (wide) {
      ends.sort((a, b) => a.ly - b.ly);
      for (let i = 1; i < ends.length; i++) ends[i].ly = Math.max(ends[i].ly, ends[i - 1].ly + 14);
      for (const e of ends) {
        const lx = width - m.right + 10;
        el("line", { x1: x(e.ms) + 5, y1: y(e.p), x2: lx - 3, y2: e.ly, stroke: "var(--grid)", "stroke-width": 1 }, svg);
        const t = el("text", { x: lx, y: e.ly + 4, class: "end-label" }, svg);
        t.textContent = `${nameOf(e.device)} ${e.p} %`;
      }
    }

    if (hasThreshold) {
      const t = el("text", { x: m.left + 6, y: y(data.threshold) + 14, class: "halo" }, svg);
      t.textContent = `Warngrenze ${data.threshold} %`;
    }

    // Fadenkreuz + Trefferfläche
    const cross = el("line", { y1: m.top, y2: HEIGHT - m.bottom, stroke: "var(--muted)", "stroke-width": 1, opacity: 0 }, svg);
    const dots = series.map((s) => el("circle", { r: 4, fill: colorOf(s.device), stroke: "var(--card)", "stroke-width": 2, opacity: 0 }, svg));
    const hit = el("rect", { x: m.left, y: 0, width: Math.max(0, width - m.left - m.right), height: HEIGHT, fill: "transparent" }, svg);

    const times = [...new Set(series.flatMap((s) => s.points.map((pt) => pt[0])))].filter((t) => t >= min).sort((a, b) => a - b);
    state = { series, x, y, min, now, cross, dots, times, width, m };

    hit.addEventListener("pointermove", (ev) => {
      const box = svg.getBoundingClientRect();
      const px = ((ev.clientX - box.left) / box.width) * width;
      const ms = min + ((px - m.left) / (width - m.left - m.right)) * (now - min);
      showAt(nearestIndex(ms));
    });
    hit.addEventListener("pointerleave", hideTip);
  }

  function nearestIndex(ms) {
    const t = state.times;
    let best = 0;
    for (let i = 1; i < t.length; i++) if (Math.abs(t[i] - ms) < Math.abs(t[best] - ms)) best = i;
    return best;
  }

  // Wert eines Geräts zum Zeitpunkt ms (letzte Meldung davor, sofern nicht zu alt)
  function valueAt(series, ms) {
    let found = null;
    for (const pt of series.points) { if (pt[0] <= ms) found = pt; else break; }
    return found && ms - found[0] <= (series.gap || baseGap()) ? found : null;
  }

  function showAt(index) {
    if (!state || !state.times.length) return;
    cursor = index;
    const ms = state.times[index];
    const cx = state.x(ms);
    state.cross.setAttribute("x1", cx);
    state.cross.setAttribute("x2", cx);
    state.cross.setAttribute("opacity", 0.6);

    tip.textContent = "";
    const head = document.createElement("div");
    head.className = "t";
    head.textContent = fmtTime(ms, hours > 24);
    tip.appendChild(head);
    state.series.forEach((s, i) => {
      const pt = valueAt(s, ms);
      const dot = state.dots[i];
      if (!pt) { dot.setAttribute("opacity", 0); return; }
      dot.setAttribute("cx", state.x(pt[0]));
      dot.setAttribute("cy", state.y(pt[1]));
      dot.setAttribute("opacity", 1);
      const row = document.createElement("div");
      row.className = "r";
      const key = document.createElement("i");
      key.style.background = colorOf(s.device);
      const val = document.createElement("b");
      val.textContent = `${pt[1]} %${pt[2] === 1 ? " ⚡" : ""}`;
      const name = document.createElement("span");
      name.textContent = nameOf(s.device);
      row.append(key, val, name);
      tip.appendChild(row);
    });

    tip.style.display = "block";
    const box = svg.getBoundingClientRect();
    const scale = box.width / state.width;
    let left = cx * scale + 12;
    if (left + tip.offsetWidth > box.width) left = cx * scale - tip.offsetWidth - 12;
    tip.style.left = Math.max(0, left) + "px";
    tip.style.top = "8px";
  }

  function hideTip() {
    if (!state) return;
    tip.style.display = "none";
    state.cross.setAttribute("opacity", 0);
    state.dots.forEach((d) => d.setAttribute("opacity", 0));
  }

  // Tastatur: Pfeiltasten wandern durch die Meldungen
  svg.addEventListener("keydown", (ev) => {
    if (!state || !state.times.length) return;
    if (ev.key === "ArrowLeft" || ev.key === "ArrowRight") {
      ev.preventDefault();
      const start = cursor < 0 ? state.times.length - 1 : cursor + (ev.key === "ArrowRight" ? 1 : -1);
      showAt(Math.min(state.times.length - 1, Math.max(0, start)));
    } else if (ev.key === "Escape") hideTip();
  });
  svg.addEventListener("blur", hideTip);

  function renderLegend(series) {
    legend.textContent = "";
    for (const s of series) {
      const item = document.createElement("span");
      const key = document.createElement("i");
      key.style.background = colorOf(s.device);
      const name = document.createTextNode(nameOf(s.device) + " ");
      const val = document.createElement("b");
      val.textContent = s.points[s.points.length - 1][1] + " %";
      item.append(key, name, val);
      legend.appendChild(item);
    }
  }

  function renderTable(series) {
    table.textContent = "";
    if (!series.length) return;
    const head = table.createTHead().insertRow();
    for (const label of ["Zeit", ...series.map((s) => nameOf(s.device))]) {
      const th = document.createElement("th");
      th.textContent = label;
      head.appendChild(th);
    }
    const body = table.createTBody();
    const since = Date.now() - hours * HOUR;
    const times = [...new Set(series.flatMap((s) => s.points.map((p) => p[0])))].filter((t) => t >= since).sort((a, b) => b - a).slice(0, 200);
    for (const ms of times) {
      const row = body.insertRow();
      row.insertCell().textContent = fmtTime(ms, true);
      for (const s of series) {
        const pt = s.points.find((p) => p[0] === ms);
        row.insertCell().textContent = pt ? pt[1] + " %" : "";
      }
    }
  }

  async function load() {
    buttons.forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.hours) === hours)));
    wrap.classList.add("loading");     // altes Bild bleibt stehen, bis die Daten da sind
    try {
      const res = await fetch(`/battery/history?hours=${hours}`, { cache: "no-store" });
      if (!res.ok) throw new Error(res.status);
      data = await res.json();
      render();
      // Farbmarken in der Akku-Gesundheit passend zum Diagramm einfärben
      document.querySelectorAll("[data-series]").forEach((mark) => {
        mark.style.background = colorOf(mark.dataset.series);
      });
    } catch (e) {
      svg.textContent = "";
      const t = el("text", { x: 20, y: HEIGHT / 2 }, svg);
      t.textContent = T("Verlauf konnte nicht geladen werden.");
    } finally {
      wrap.classList.remove("loading");
    }
  }

  buttons.forEach((b) => b.addEventListener("click", () => {
    hours = Number(b.dataset.hours);
    store("myweb-history-hours", String(hours));
    load();
  }));

  let resizeTimer;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => data && render(), 150);
  });

  load();
})();
