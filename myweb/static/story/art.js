/* Storymode – Bilder: Hintergründe und Porträts als SVG, alles im Code gezeichnet (keine Bilddateien). */
(function () {
  "use strict";
  const V = 'viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg"';

  function water(id, top, mid, bottom) {
    return `<defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${top}"/>` +
      `<stop offset=".55" stop-color="${mid}"/><stop offset="1" stop-color="${bottom}"/></linearGradient>` +
      `<radialGradient id="${id}g" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fff" stop-opacity=".9"/>` +
      `<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>` +
      `<rect width="1600" height="1000" fill="url(#${id})"/>`;
  }
  function rays(n, op, color) {
    let s = "";
    for (let i = 0; i < n; i++) {
      const x = 200 + i * (1200 / n) + (i % 2) * 60, w = 40 + (i * 37) % 70;
      s += `<polygon points="${x},0 ${x + w},0 ${x + w * 3 + 120},1000 ${x + w * 1.4 + 60},1000" fill="${color || "#bfe6ff"}" opacity="${op}"><animate attributeName="opacity" values="${op};${op * 0.35};${op}" dur="${7 + i * 1.3}s" repeatCount="indefinite"/></polygon>`;
    }
    return s;
  }
  function glowDots(n, color, y0, y1, seed) {
    let s = "", r = seed || 7;
    const rnd = () => (r = (r * 9301 + 49297) % 233280) / 233280;
    for (let i = 0; i < n; i++) {
      const x = rnd() * 1600, y = y0 + rnd() * (y1 - y0), rad = 2 + rnd() * 5;
      s += `<circle cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" r="${rad.toFixed(1)}" fill="${color}" opacity=".8"><animate attributeName="opacity" values=".2;.95;.2" dur="${(3 + rnd() * 5).toFixed(1)}s" begin="${(rnd() * 4).toFixed(1)}s" repeatCount="indefinite"/></circle>`;
    }
    return s;
  }
  function sub(x, y, s, hull, lights) {
    // die Nautilus als Silhouette (dieselbe Form wie im Intro, hier nach rechts fahrend)
    const port = (cx) => `<circle cx="${cx}" cy="115" r="3.4" fill="${lights}"/>`;
    return `<g transform="translate(${x} ${y}) scale(${s})">` +
      (lights ? `<polygon points="226,-8 900,-160 900,160 226,8" fill="${lights}" opacity=".12"/>` : "") +
      `<g transform="scale(-4.2 4.2) translate(-162 -115)" fill="${hull}" stroke-linecap="round" stroke-linejoin="round">` +
      `<path d="M158 88V75.5h-6.5M167 88V71" fill="none" stroke="${hull}" stroke-width="2.6"/>` +
      `<path d="M194 104.5L204.5 94H209L206.5 109ZM194 126.5L204.5 137H209L206.5 122Z"/>` +
      `<path d="M137 101.5C138 94 141 88.5 148 87.5H163C168 87.5 171 90 173.5 95L177 101.5Z"/>` +
      `<path d="M108 116C108 105.5 119 100.5 135 100.5H181C193 100.5 203 105 211 112.2C213 114 213 116.6 211 118.4C203 125 193 129.5 181 129.5H135C119 129.5 108 126.5 108 116Z"/>` +
      `<path d="M126 122L113.5 127C113 127.6 113.6 128 114.4 127.8L129 124.5Z"/>` +
      `<ellipse cx="214.6" cy="111" rx="1.8" ry="4.4"/><ellipse cx="214.6" cy="119" rx="1.8" ry="4.4"/>` +
      `<path d="M214.4 107.6Q217.6 115 214.4 122.4" fill="none" stroke="${hull}" stroke-width="1.8"/>` +
      (lights ? [129, 145, 161, 177].map(port).join("") + `<circle cx="111.2" cy="115.2" r="2.6" fill="${lights}"/>` : "") +
      `</g></g>`;
  }
  function seabed(color, y) {
    return `<path d="M0 ${y} Q200 ${y - 40} 400 ${y - 10} T800 ${y - 20} T1200 ${y - 5} T1600 ${y - 30} V1000 H0 Z" fill="${color}"/>`;
  }
  function interior(wall, wall2) {
    return `<defs><linearGradient id="iw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${wall}"/><stop offset="1" stop-color="${wall2}"/></linearGradient></defs>` +
      `<rect width="1600" height="1000" fill="url(#iw)"/>` +
      `<g stroke="#000" stroke-opacity=".35" stroke-width="3">` +
      [0, 1, 2, 3, 4, 5, 6, 7].map(i => `<line x1="${i * 230 + 30}" y1="0" x2="${i * 230 + 30}" y2="1000"/>`).join("") + `</g>` +
      `<g fill="#000" fill-opacity=".25">` + [0, 1, 2, 3, 4, 5, 6, 7].map(i => [80, 300, 520, 740, 960].map(y => `<circle cx="${i * 230 + 30}" cy="${y}" r="5"/>`).join("")).join("") + `</g>`;
  }
  function pipes(color) {
    return `<g fill="none" stroke="${color}" stroke-linecap="round"><path d="M0 70 H1600" stroke-width="34"/><path d="M0 120 H700 Q740 120 740 160 V1000" stroke-width="22"/>` +
      `<path d="M1600 150 H1150 Q1110 150 1110 190 V1000" stroke-width="18"/></g>` +
      `<g fill="#000" opacity=".25"><rect x="300" y="50" width="14" height="40"/><rect x="900" y="50" width="14" height="40"/><rect x="1300" y="50" width="14" height="40"/></g>`;
  }
  function valve(x, y, r, color) {
    return `<g transform="translate(${x} ${y})"><circle r="${r}" fill="none" stroke="${color}" stroke-width="${r * 0.18}"/>` +
      [0, 60, 120].map(a => `<line x1="${-r * Math.cos(a * Math.PI / 180)}" y1="${-r * Math.sin(a * Math.PI / 180)}" x2="${r * Math.cos(a * Math.PI / 180)}" y2="${r * Math.sin(a * Math.PI / 180)}" stroke="${color}" stroke-width="${r * 0.12}"/>`).join("") +
      `<circle r="${r * 0.22}" fill="${color}"/></g>`;
  }
  function console_(y, lights) {
    let s = `<path d="M0 ${y} L1600 ${y} L1600 1000 L0 1000 Z" fill="#0a131c"/><path d="M0 ${y} L1600 ${y}" stroke="#2a3d4f" stroke-width="6"/>`;
    for (let i = 0; i < 26; i++) {
      const c = lights[i % lights.length];
      s += `<rect x="${60 + i * 58}" y="${y + 30 + (i % 3) * 26}" width="30" height="12" rx="3" fill="${c}" opacity=".85"><animate attributeName="opacity" values=".85;.3;.85" dur="${2 + (i % 5)}s" begin="${(i % 7) * 0.4}s" repeatCount="indefinite"/></rect>`;
    }
    return s;
  }
  function kelpStrand(x, h, c, d) {
    return `<path d="M${x} 1000 C${x - 40} ${1000 - h * 0.3} ${x + 50} ${1000 - h * 0.6} ${x} ${1000 - h}" stroke="${c}" stroke-width="${18 + (x % 14)}" fill="none" stroke-linecap="round">` +
      `<animate attributeName="d" dur="${d}s" repeatCount="indefinite" values="M${x} 1000 C${x - 40} ${1000 - h * 0.3} ${x + 50} ${1000 - h * 0.6} ${x} ${1000 - h};M${x} 1000 C${x + 30} ${1000 - h * 0.3} ${x - 40} ${1000 - h * 0.6} ${x + 30} ${1000 - h};M${x} 1000 C${x - 40} ${1000 - h * 0.3} ${x + 50} ${1000 - h * 0.6} ${x} ${1000 - h}"/></path>`;
  }

  function coral(x, y, k, c, seed) {
    // verzweigte Leuchtkoralle mit glimmenden Spitzen
    let r = seed * 7 + 3, out = "";
    const rnd = () => (r = (r * 9301 + 49297) % 233280) / 233280;
    const branch = (bx, by, ang, len, w, depth) => {
      const ex = bx + Math.cos(ang) * len, ey = by + Math.sin(ang) * len;
      const mx = (bx + ex) / 2 + (rnd() - 0.5) * len * 0.4, my = (by + ey) / 2;
      out += `<path d="M${bx.toFixed(0)} ${by.toFixed(0)} Q${mx.toFixed(0)} ${my.toFixed(0)} ${ex.toFixed(0)} ${ey.toFixed(0)}" stroke="${c}" stroke-width="${w.toFixed(1)}" fill="none" stroke-linecap="round"/>`;
      if (depth > 0) { branch(ex, ey, ang - 0.35 - rnd() * 0.3, len * 0.72, w * 0.7, depth - 1); branch(ex, ey, ang + 0.3 + rnd() * 0.3, len * 0.7, w * 0.7, depth - 1); }
      else out += `<circle cx="${ex.toFixed(0)}" cy="${ey.toFixed(0)}" r="${(w * 0.9).toFixed(1)}" fill="#fff" opacity=".9"><animate attributeName="opacity" values=".3;1;.3" dur="${(2 + rnd() * 3).toFixed(1)}s" repeatCount="indefinite"/></circle>`;
    };
    branch(x, y, -Math.PI / 2, 120 * k, 16 * k, 3);
    return `<g opacity=".9" style="filter:drop-shadow(0 0 8px ${c})">${out}</g>`;
  }

  const BG = {
    titel: () => water("w", "#06223d", "#031427", "#000308") + rays(6, 0.07) + sub(800, 560, 0.9, "#020a12", "#ffe9a8") + seabed("#01050a", 960),
    "brücke": () => interior("#1a2733", "#0c141c") +
      `<circle cx="800" cy="420" r="300" fill="#0e1d2a"/><defs><radialGradient id="pw" cx=".5" cy=".35" r=".7"><stop offset="0" stop-color="#1d6a9a"/><stop offset="1" stop-color="#031426"/></radialGradient></defs>` +
      `<circle cx="800" cy="420" r="260" fill="url(#pw)"/>` + `<g clip-path="circle(260px at 800px 420px)">${rays(4, 0.1)}</g>` +
      `<circle cx="800" cy="420" r="260" fill="none" stroke="#3b5468" stroke-width="22"/>` +
      Array.from({ length: 12 }, (_, i) => `<circle cx="${800 + 282 * Math.cos(i * Math.PI / 6)}" cy="${420 + 282 * Math.sin(i * Math.PI / 6)}" r="8" fill="#5b7488"/>`).join("") +
      pipes("#24323f") + console_(760, ["#3fd17a", "#ffbf3f", "#4fb3ff", "#ff5d5d"]),
    funkraum: () => interior("#2b2115", "#120c06") +
      `<rect x="250" y="220" width="1100" height="430" rx="18" fill="#1b140c" stroke="#4a3920" stroke-width="8"/>` +
      Array.from({ length: 8 }, (_, i) => `<circle cx="${340 + i * 130}" cy="320" r="42" fill="#0f0b06" stroke="#c89a4a" stroke-width="5"/><line x1="${340 + i * 130}" y1="320" x2="${340 + i * 130 + 26 * Math.cos(i)}" y2="${320 - 26 * Math.abs(Math.sin(i + 1))}" stroke="#ffd27a" stroke-width="5"/>`).join("") +
      `<rect x="560" y="420" width="480" height="190" rx="10" fill="#03140a" stroke="#2c6b3c" stroke-width="6"/>` +
      `<path d="M580 515 Q620 460 660 515 T740 515 T820 515 T900 515 T980 515 T1020 515" stroke="#5dff8a" stroke-width="4" fill="none"><animate attributeName="d" dur="1.6s" repeatCount="indefinite" values="M580 515 Q620 460 660 515 T740 515 T820 515 T900 515 T980 515 T1020 515;M580 515 Q620 570 660 515 T740 515 T820 515 T900 515 T980 515 T1020 515;M580 515 Q620 460 660 515 T740 515 T820 515 T900 515 T980 515 T1020 515"/></path>` +
      `<circle cx="800" cy="0" r="380" fill="#ffb347" opacity=".08"/>` + console_(780, ["#ffbf3f", "#ff8a3f", "#ffe18a"]),
    labor: () => interior("#132a2e", "#061316") +
      [300, 620, 980, 1300].map((x, i) => `<rect x="${x - 110}" y="200" width="220" height="460" rx="24" fill="#0b3a45" opacity=".75" stroke="#7fe6ff" stroke-opacity=".4" stroke-width="5"/>` +
        `<g transform="translate(${x} ${380 + i * 20})"><path d="M-50 0 Q0 -70 50 0 Z" fill="#9ff3ff" opacity=".55"/>${[-30, -10, 10, 30].map(d => `<path d="M${d} 0 q8 40 -4 80" stroke="#9ff3ff" stroke-width="4" fill="none" opacity=".5"/>`).join("")}` +
        `<animateTransform attributeName="transform" type="translate" values="${x} ${380 + i * 20};${x} ${330 + i * 20};${x} ${380 + i * 20}" dur="${5 + i}s" repeatCount="indefinite"/></g>`).join("") +
      console_(790, ["#7fe6ff", "#3fd17a", "#ffffff"]),
    maschine: () => interior("#2a1a12", "#0e0805") + pipes("#4a2e1c") +
      valve(380, 420, 90, "#c0703a") + valve(820, 380, 120, "#d98a4a") + valve(1240, 460, 80, "#c0703a") +
      `<rect x="0" y="760" width="1600" height="240" fill="#120a06"/><circle cx="800" cy="900" r="420" fill="#ff7a2a" opacity=".07"/>`,
    kabine: () => interior("#2c2018", "#120d09") +
      `<circle cx="1180" cy="330" r="120" fill="#062033" stroke="#8a6a44" stroke-width="20"/>` +
      `<rect x="160" y="560" width="700" height="140" rx="16" fill="#3a2a1c"/><rect x="180" y="520" width="660" height="60" rx="20" fill="#6a5a48"/>` +
      `<circle cx="520" cy="210" r="34" fill="#ffd27a"/><circle cx="520" cy="210" r="260" fill="#ffd27a" opacity=".08"/>`,
    hafen: () => `<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#050b1e"/><stop offset="1" stop-color="#1a2a4a"/></linearGradient></defs>` +
      `<rect width="1600" height="560" fill="url(#sky)"/>` + glowDots(60, "#fff", 0, 400, 3) +
      `<circle cx="1260" cy="150" r="54" fill="#f4efd8"/><circle cx="1240" cy="140" r="54" fill="#050b1e" opacity=".15"/>` +
      `<rect x="0" y="560" width="1600" height="440" fill="#04101f"/>` +
      `<g opacity=".5">${Array.from({ length: 14 }, (_, i) => `<rect x="${1180 + (i % 3) * 30}" y="${600 + i * 26}" width="${60 - i * 2}" height="3" fill="#f4efd8"/>`).join("")}</g>` +
      `<rect x="200" y="300" width="50" height="260" fill="#d9d4c4"/><rect x="190" y="280" width="70" height="30" fill="#2a2f3a"/><circle cx="225" cy="270" r="16" fill="#fff6b0"/>` +
      `<polygon points="225,270 -200,200 -200,340" fill="#fff6b0" opacity=".14"><animateTransform attributeName="transform" type="rotate" values="0 225 270;25 225 270;0 225 270" dur="9s" repeatCount="indefinite"/></polygon>` +
      `<rect x="420" y="560" width="900" height="26" fill="#2a2018"/>` + Array.from({ length: 8 }, (_, i) => `<rect x="${440 + i * 115}" y="560" width="14" height="110" fill="#1c140e"/>`).join("") +
      sub(860, 640, 0.75, "#0b1622", "#ffd27a") +
      `<circle cx="620" cy="530" r="8" fill="#ffd27a"/><circle cx="620" cy="530" r="60" fill="#ffd27a" opacity=".1"/>`,
    korallen: () => water("w", "#06454f", "#04232e", "#020b12") + rays(5, 0.08, "#b8fff2") +
      seabed("#05161a", 820) +
      [[120, "#ff6fae", 1.1], [380, "#7fffd4", 0.8], [640, "#ffb36f", 1.25], [930, "#b48cff", 0.95], [1200, "#6fd7ff", 1.15], [1460, "#ff8f6f", 0.85]].map(([x, c, k], i) => coral(x, 840, k, c, i)).join("") +
      [[260, 860, "#ff9fd2"], [800, 870, "#9ffff0"], [1330, 860, "#ffd27a"]].map(([x, y, c]) => `<ellipse cx="${x}" cy="${y}" rx="70" ry="38" fill="${c}" opacity=".35"/><ellipse cx="${x}" cy="${y - 6}" rx="50" ry="24" fill="${c}" opacity=".45"/>`).join("") +
      [[520, 830, "#7fffd4"], [1080, 835, "#ff6fae"]].map(([x, y, c]) => `<path d="M${x} ${y} Q${x - 90} ${y - 150} ${x - 20} ${y - 230} Q${x + 60} ${y - 260} ${x + 110} ${y - 170} Q${x + 120} ${y - 60} ${x} ${y}Z" fill="${c}" opacity=".18" stroke="${c}" stroke-opacity=".5" stroke-width="3"/>`).join("") +
      glowDots(70, "#9ffff0", 300, 900, 11) + glowDots(30, "#ff9fd2", 500, 900, 5),
    kelp: () => water("w", "#1b4a3a", "#0b2a22", "#03100c") + rays(6, 0.09, "#e6ffd0") +
      Array.from({ length: 16 }, (_, i) => kelpStrand(40 + i * 100 + (i % 3) * 20, 600 + (i * 53) % 380, i % 2 ? "#2f5a2a" : "#3d6b2c", 6 + (i % 4))).join("") +
      seabed("#06140c", 930),
    wrack: () => water("w", "#0b2233", "#05121c", "#010409") + rays(3, 0.05) + seabed("#030a10", 840) +
      `<g transform="rotate(-14 800 700)" fill="#0a1820"><path d="M300 640 L1250 640 L1180 800 L380 800 Z"/><rect x="560" y="520" width="240" height="120"/><rect x="640" y="430" width="22" height="100"/>` +
      `<path d="M1000 640 L1100 560 L1110 640 Z" fill="#03080c"/></g>` + glowDots(12, "#8fd8ff", 600, 900, 17),
    thalassa: () => water("w", "#0a2c46", "#061a2c", "#010812") + rays(3, 0.05) + seabed("#04101a", 820) +
      `<g fill="#1a3448" stroke="#5c87a8" stroke-width="5"><path d="M300 800 A230 230 0 0 1 760 800 Z"/><path d="M880 800 A170 170 0 0 1 1220 800 Z"/><rect x="740" y="740" width="160" height="40"/>` +
      `<path d="M1290 800 A110 110 0 0 1 1510 800 Z"/><rect x="1205" y="760" width="100" height="30"/>` +
      `<rect x="1020" y="440" width="22" height="200"/></g>` +
      [380, 460, 540, 620, 700].map(x => `<rect x="${x}" y="700" width="34" height="24" rx="4" fill="#ffd27a" opacity=".8"/>`).join("") +
      [940, 1020, 1100].map(x => `<rect x="${x}" y="720" width="30" height="20" rx="4" fill="#ffd27a" opacity=".4"/>`).join("") +
      `<circle cx="1031" cy="430" r="12" fill="#ff5d5d"><animate attributeName="opacity" values="1;.1;1" dur="2s" repeatCount="indefinite"/></circle>`,
    mahlstrom: () => water("w", "#1a0d12", "#0c0508", "#020102") +
      Array.from({ length: 6 }, (_, i) => `<ellipse cx="800" cy="500" rx="${200 + i * 140}" ry="${60 + i * 50}" fill="none" stroke="#a33" stroke-opacity="${0.15 - i * 0.02}" stroke-width="3"><animateTransform attributeName="transform" type="rotate" values="0 800 500;360 800 500" dur="${40 + i * 10}s" repeatCount="indefinite"/></ellipse>`).join("") +
      `<g transform="translate(800 480) scale(1.6)" fill="#050203"><ellipse rx="300" ry="70"/><path d="M-80 -60 L-40 -150 L120 -150 L140 -60 Z"/></g>` +
      [-300, -200, -100, 0, 100, 200, 300].map(d => `<circle cx="${800 + d * 1.6}" cy="470" r="9" fill="#ff3b3b" opacity=".9"/>`).join(""),
    seerose: () => water("w", "#0d3b5a", "#072238", "#02080f") + rays(5, 0.08) +
      `<g transform="translate(800 470)"><ellipse rx="170" ry="90" fill="#e8b23a"/><ellipse rx="170" ry="90" fill="#000" opacity=".15" transform="translate(0 20)"/>` +
      `<circle cx="-60" cy="-10" r="30" fill="#bfe9ff" stroke="#8a6416" stroke-width="10"/><circle cx="40" cy="-10" r="30" fill="#bfe9ff" stroke="#8a6416" stroke-width="10"/>` +
      `<rect x="150" y="-14" width="80" height="28" fill="#8a6416"/><polygon points="230,-10 900,-160 900,160 230,10" fill="#fff4c0" opacity=".12"/></g>`,
    wal: () => water("w", "#082e55", "#041a33", "#010812") + rays(4, 0.07) +
      `<g transform="translate(820 520)" fill="#06121f"><path d="M-520 0 Q-480 -150 -200 -160 L300 -120 Q480 -100 520 -20 Q540 40 480 70 L-300 120 Q-500 110 -520 0 Z"/>` +
      `<path d="M480 20 L640 -100 L620 20 L660 130 Z"/><circle cx="-420" cy="-30" r="10" fill="#8fd8ff" opacity=".6"/></g>`,
    tiefe: () => water("w", "#040d18", "#02070d", "#000000") + glowDots(20, "#5fd0ff", 200, 1000, 23),
    signal: () => water("w", "#04111f", "#020912", "#000") +
      Array.from({ length: 7 }, (_, i) => `<circle cx="800" cy="520" r="${60 + i * 90}" fill="none" stroke="#5fd0ff" stroke-opacity="${0.5 - i * 0.06}" stroke-width="3"><animate attributeName="r" values="${60 + i * 90};${150 + i * 90}" dur="4s" repeatCount="indefinite"/><animate attributeName="stroke-opacity" values="${0.5 - i * 0.06};0" dur="4s" repeatCount="indefinite"/></circle>`).join(""),
    nachtigall: () => water("w", "#0b2420", "#05120f", "#010403") + seabed("#030a08", 860) +
      `<g transform="translate(800 680) rotate(-6)" fill="#0d1c18"><ellipse rx="430" ry="90"/><path d="M-100 -80 L-60 -190 L120 -190 L150 -80 Z"/><rect x="20" y="-260" width="14" height="80"/></g>` +
      [-260, -160, -60, 40, 140, 240].map((d, i) => `<circle cx="${800 + d}" cy="${684 - d * 0.1}" r="12" fill="#b6ffd8" opacity=".7"><animate attributeName="opacity" values=".7;.15;.7" dur="${3 + i * 0.7}s" repeatCount="indefinite"/></circle>`).join("") +
      `<circle cx="800" cy="660" r="420" fill="#9fffd0" opacity=".05"/>`,
  };

  function bg(name) {
    const f = BG[name] || BG.tiefe;
    return `<svg ${V}>${f()}</svg>`;
  }

  // ---------- Porträts ----------
  function shade(hex, f) {
    const n = parseInt((hex || "#888888").slice(1), 16);
    const c = [n >> 16, (n >> 8) & 255, n & 255].map(v => Math.max(0, Math.min(255, Math.round(v * f))));
    return "#" + c.map(v => v.toString(16).padStart(2, "0")).join("");
  }
  const SKIN = ["#f1c8a5", "#d9a47e", "#b97b55", "#e8b998", "#8d5a3b"];
  function portrait(fig, id) {
    const c = fig.farbe || "#4fb3ff", m = (fig.merkmal || "").split(/[ ,]+/);
    const has = k => m.indexOf(k) >= 0;
    const h = [...(id || "x")].reduce((a, ch) => a + ch.charCodeAt(0), 0);
    const skin = has("geist") ? "#cfe9e2" : has("blass") ? "#e9eef2" : SKIN[h % SKIN.length];
    const hair = has("grau") ? "#b9b9b9" : has("rot") ? "#b5502a" : has("blond") ? "#d9b45a" : has("schwarz") ? "#1c1714" : "#5a3a22";
    let s = `<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg"><defs><radialGradient id="pg${h}" cx=".5" cy=".4" r=".7"><stop offset="0" stop-color="${shade(c, 0.55)}"/><stop offset="1" stop-color="${shade(c, 0.18)}"/></radialGradient></defs>` +
      `<rect width="100" height="100" rx="18" fill="url(#pg${h})"/>`;
    if (has("bord")) {
      return s + `<circle cx="50" cy="50" r="30" fill="#0b1622" stroke="${c}" stroke-width="4"/><circle cx="50" cy="50" r="16" fill="${c}" opacity=".35"/>` +
        `<circle cx="50" cy="50" r="8" fill="${c}"><animate attributeName="r" values="8;11;8" dur="3s" repeatCount="indefinite"/></circle>` +
        `<path d="M22 50 H12 M78 50 H88 M50 22 V12 M50 78 V88" stroke="${c}" stroke-width="3"/></svg>`;
    }
    if (has("wal")) {
      return s + `<path d="M12 58 Q14 34 40 32 L70 36 Q88 40 88 56 Q86 66 72 68 L30 72 Q14 70 12 58 Z" fill="#0b1c2e" stroke="${c}" stroke-width="2"/><circle cx="24" cy="52" r="2.5" fill="#bfe6ff"/></svg>`;
    }
    if (has("kalmar")) {
      return s + `<ellipse cx="50" cy="36" rx="16" ry="22" fill="${c}" opacity=".8"/>` + [-12, -6, 0, 6, 12].map(d => `<path d="M${50 + d} 56 q${d / 2} 16 ${-d / 3} 30" stroke="${c}" stroke-width="3" fill="none"/>`).join("") +
        `<circle cx="44" cy="40" r="3" fill="#fff"/><circle cx="56" cy="40" r="3" fill="#fff"/></svg>`;
    }
    if (has("chor")) {
      return s + [30, 50, 70].map((x, i) => `<ellipse cx="${x}" cy="${46 + (i % 2) * 6}" rx="10" ry="14" fill="#fff" opacity="${0.25 + i * 0.1}"><animate attributeName="opacity" values=".15;.5;.15" dur="${3 + i}s" repeatCount="indefinite"/></ellipse>`).join("") + `</svg>`;
    }
    // Schultern
    s += `<path d="M14 100 Q16 74 50 72 Q84 74 86 100 Z" fill="${shade(c, 0.9)}"/>`;
    if (has("taucher")) {
      return s + `<circle cx="50" cy="44" r="26" fill="#6b5a3a" stroke="#c9a65a" stroke-width="4"/><circle cx="50" cy="44" r="14" fill="#0b1012"/>` +
        `<circle cx="50" cy="44" r="14" fill="#9fd8ff" opacity=".08"/></svg>`;
    }
    if (has("schleier")) {
      return s + `<ellipse cx="50" cy="46" rx="20" ry="25" fill="${skin}"/><path d="M26 30 Q50 6 74 30 L80 100 L20 100 Z" fill="#e8f2f4" opacity=".55"/>` +
        `<ellipse cx="42" cy="46" rx="3" ry="1.5" fill="#33424a"/><ellipse cx="58" cy="46" rx="3" ry="1.5" fill="#33424a"/></svg>`;
    }
    // Hals, Kopf
    s += `<rect x="43" y="60" width="14" height="14" fill="${shade(skin, 0.9)}"/><ellipse cx="50" cy="46" rx="20" ry="23" fill="${skin}"/>`;
    // Haare
    if (has("glatze")) s += `<path d="M30 40 Q30 22 50 22 Q70 22 70 40 Q66 30 50 30 Q34 30 30 40Z" fill="${skin}"/>`;
    else if (has("lang")) s += `<path d="M28 48 Q26 20 50 20 Q74 20 72 48 L76 78 Q68 70 66 50 Q62 32 50 32 Q38 32 34 50 Q32 70 24 78 Z" fill="${hair}"/>`;
    else if (has("zopf")) s += `<path d="M30 42 Q30 20 50 20 Q70 20 70 42 Q64 30 50 30 Q36 30 30 42Z" fill="${hair}"/><path d="M68 34 Q86 44 80 70" stroke="${hair}" stroke-width="7" fill="none" stroke-linecap="round"/>`;
    else if (has("locken")) s += [32, 40, 48, 56, 64, 68, 30].map((x, i) => `<circle cx="${x}" cy="${26 + (i % 2) * 4 + (i > 4 ? 10 : 0)}" r="8" fill="${hair}"/>`).join("");
    else s += `<path d="M30 42 Q30 20 50 20 Q70 20 70 42 Q66 30 50 29 Q36 30 30 42Z" fill="${hair}"/>`;
    // Augen, Mund
    const eye = has("geist") ? "#7fffd4" : "#22303a";
    s += `<circle cx="42" cy="47" r="2.4" fill="${eye}"/><circle cx="58" cy="47" r="2.4" fill="${eye}"/>`;
    s += has("ernst") ? `<path d="M44 59 H56" stroke="#7a4a3a" stroke-width="2"/>` : `<path d="M43 57 Q50 62 57 57" stroke="#7a4a3a" stroke-width="2" fill="none"/>`;
    if (has("bart")) s += `<path d="M34 52 Q36 72 50 72 Q64 72 66 52 Q60 60 50 60 Q40 60 34 52Z" fill="${hair}"/>`;
    if (has("schnurrbart")) s += `<path d="M40 55 Q50 51 60 55 Q50 57 40 55Z" fill="${hair}"/>`;
    if (has("brille")) s += `<g fill="none" stroke="#1a1a1a" stroke-width="2"><circle cx="42" cy="47" r="6"/><circle cx="58" cy="47" r="6"/><path d="M48 47 H52"/></g>`;
    if (has("monokel")) s += `<circle cx="58" cy="47" r="6.5" fill="none" stroke="#d4af37" stroke-width="2"/><path d="M64 49 Q70 60 66 72" stroke="#d4af37" stroke-width="1" fill="none"/>`;
    if (has("narbe")) s += `<path d="M60 38 L66 54" stroke="#a0524a" stroke-width="2"/>`;
    if (has("kopfhoerer")) s += `<path d="M28 46 Q28 16 50 16 Q72 16 72 46" stroke="#2a2a2a" stroke-width="5" fill="none"/><rect x="23" y="40" width="9" height="16" rx="3" fill="#2a2a2a"/><rect x="68" y="40" width="9" height="16" rx="3" fill="#2a2a2a"/>`;
    if (has("muetze")) s += `<path d="M28 34 Q30 12 50 12 Q70 12 72 34 Z" fill="${shade(c, 1.2)}"/><rect x="27" y="30" width="46" height="7" rx="3" fill="${shade(c, 0.7)}"/>`;
    if (has("kapitaen")) s += `<path d="M26 30 Q50 14 74 30 L72 36 H28 Z" fill="#f2f2f2"/><rect x="27" y="33" width="46" height="6" fill="#111"/><path d="M28 39 Q50 46 72 39" stroke="#111" stroke-width="3" fill="none"/><circle cx="50" cy="28" r="3.5" fill="#d4af37"/>`;
    if (has("offizier")) s += `<path d="M26 32 Q50 18 74 32 L72 37 H28 Z" fill="#1e2a3a"/><rect x="28" y="35" width="44" height="5" fill="#0e141c"/><circle cx="50" cy="30" r="3" fill="#d4af37"/>`;
    if (has("kochmuetze")) s += `<path d="M34 30 Q28 10 42 12 Q50 2 58 12 Q72 10 66 30 Z" fill="#fafafa"/>`;
    if (has("kopftuch")) s += `<path d="M29 38 Q30 16 50 16 Q70 16 71 38 Q60 28 50 28 Q40 28 29 38Z" fill="${shade(c, 1.3)}"/><path d="M70 30 l10 6 -8 4z" fill="${shade(c, 1.3)}"/>`;
    if (has("schmutz")) s += `<circle cx="38" cy="54" r="2.5" fill="#000" opacity=".25"/><circle cx="62" cy="40" r="2" fill="#000" opacity=".2"/>`;
    if (has("geist")) s += `<rect width="100" height="100" rx="18" fill="#9fffd0" opacity=".12"/>`;
    return s + `</svg>`;
  }

  window.StoryArt = { bg, portrait, names: Object.keys(BG) };
})();
