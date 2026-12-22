/* Storymode Teil 2 – das Meer: ein kleiner Shader zeichnet lebendiges Wasser (Lichtstrahlen, Trübung, Glühen).
   Ohne WebGL bleibt ein ruhiger Farbverlauf. Läuft bewusst klein und mit 30 Bildern/s, pausiert im Hintergrund. */
(function () {
  "use strict";
  // Farben oben / Mitte / unten, Licht (Farbe, Ort 0–1 von unten links), Strahlen, Kräuseln, Trübung, Glühen, Puls, Strömung, Ruhe
  const DEF = { o: "#0a3a5c", m: "#052038", u: "#01060d", l: "#7fd4ff", x: 0.5, y: 0.5, ray: 0.5, cau: 0.3, sil: 0.4, lig: 0, pul: 0, str: 0.2, ruh: 0 };
  const LOOK = {
    titel:   { o: "#0b4a6a", m: "#04233c", u: "#00040a", l: "#7fe6ff", x: 0.5, y: 0.16, ray: 0.9, lig: 0.55, pul: 0.5 },
    hafen:   { o: "#0a1a2e", m: "#071426", u: "#020814", ray: 0, cau: 0.2, sil: 0.9, str: 0.7, l: "#ffd48a", x: 0.2, y: 0.62, lig: 0.25 },
    "brücke":{ o: "#0c5077", m: "#062a48", u: "#010a16", ray: 0.8, cau: 0.4, str: 0.35 },
    labor:   { o: "#0b5560", m: "#063038", u: "#010c10", l: "#8affe0", ray: 0.4, lig: 0.3, pul: 0.6 },
    kabine:  { o: "#0a3a5c", m: "#052038", u: "#01060d", ray: 0.4 },
    halle:   { o: "#0a1c40", m: "#0c1230", u: "#050210", l: "#ffcf8a", x: 0.5, y: 0.4, ray: 0.1, lig: 1.0, pul: 1, sil: 0.6 },
    herz:    { o: "#1a1038", m: "#1c0a2c", u: "#050210", l: "#ffb86a", x: 0.5, y: 0.52, ray: 0, lig: 1.5, pul: 1, sil: 0.7 },
    eis:     { o: "#bfeaff", m: "#2a7fa8", u: "#062a44", l: "#e8fbff", x: 0.4, y: 1.0, ray: 1.0, cau: 0.9, lig: 0.5, sil: 0.35 },
    glocken: { o: "#0c3a44", m: "#07222c", u: "#010a0e", l: "#9fe8d0", x: 0.7, y: 0.8, ray: 0.55, sil: 0.85, lig: 0.2 },
    basar:   { o: "#143c50", m: "#0c2230", u: "#02070c", l: "#ffb060", x: 0.5, y: 0.55, ray: 0.35, sil: 0.7, lig: 0.45 },
    kuppeln: { o: "#0f5478", m: "#062a44", u: "#010812", l: "#ffe0a0", x: 0.42, y: 0.25, ray: 0.7, cau: 0.4, lig: 0.3 },
    jaeger:  { o: "#12202e", m: "#0a121c", u: "#020406", l: "#ff5a4a", x: 0.7, y: 0.55, ray: 0.1, sil: 0.9, lig: 0.5, str: 0.5 },
    tor:     { o: "#06122a", m: "#040a1c", u: "#000105", l: "#6a7fff", x: 0.5, y: 0.45, ray: 0, sil: 0.5, lig: 0.6, pul: 0.4 },
    garten:  { o: "#04101e", m: "#073042", u: "#0a6a6a", l: "#8affea", x: 0.5, y: 0.0, ray: 0, sil: 0.5, lig: 1.1, pul: 0.5 },
    dorf:    { o: "#050c1a", m: "#0a1c30", u: "#04263a", l: "#ffc887", x: 0.5, y: 0.35, ray: 0, sil: 0.5, lig: 0.7, pul: 0.2 },
    werk:    { o: "#1c3444", m: "#0c1c28", u: "#02070c", l: "#ffffff", x: 0.5, y: 0.75, ray: 0.7, sil: 0.8, lig: 0.7 },
    ruhe:    { o: "#04060c", m: "#020308", u: "#000000", l: "#c8d8ff", x: 0.5, y: 0.48, ray: 0, cau: 0, sil: 0.15, lig: 0.45, pul: 0.2, str: 0, ruh: 1 },
    tiefe:   { o: "#04101e", m: "#020812", u: "#000103", l: "#4fa0ff", ray: 0.05, sil: 0.5, lig: 0.12, y: 0.3 },
    morgen:  { o: "#ffce9a", m: "#e88a6a", u: "#1a3a5c", l: "#fff0c8", x: 0.5, y: 0.52, ray: 0, sil: 0.6, lig: 1.2, str: 0.5 },
    drinnen: { o: "#0a1620", m: "#060e16", u: "#010408", ray: 0, sil: 0.3 },
  };
  const FS = `precision highp float;uniform vec2 r;uniform float t;uniform vec3 cO,cM,cU,cL;uniform vec2 pL;uniform float ray,cau,sil,lig,pul,str,ruh;
float h(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fb(vec2 p){float a=.5,s=0.;for(int i=0;i<4;i++){s+=a*n(p);p=p*2.03+vec2(17.,9.);a*=.5;}return s;}
void main(){vec2 u=gl_FragCoord.xy/r;float as=r.x/r.y;vec2 p=vec2(u.x*as,u.y);
float d=smoothstep(0.,1.,u.y);vec3 c=mix(cU,cM,smoothstep(0.,.55,d));c=mix(c,cO,smoothstep(.45,1.05,d));
vec2 q=vec2(fb(p*1.6+vec2(t*.03*(1.+str*3.),t*.012)),fb(p*1.6+vec2(4.3,-t*.02)));float m=fb(p*2.2+q*1.6+vec2(-t*.05*str,0.));
c*=1.+(m-.5)*sil*1.5;
float sx=(.35-pL.x*.0)*as;float a=(p.x-sx)/(1.55-u.y);float ry=pow(fb(vec2(a*7.,t*.09)),2.2)*pow(fb(vec2(a*17.+3.,-t*.06)),1.2)*3.4;
c+=mix(cO,vec3(1.),.35)*ry*ray*smoothstep(.05,1.,u.y)*.62;
float k=0.;vec2 w=p*7.;for(int i=0;i<3;i++){float f=float(i);w+=vec2(sin(w.y*1.3+t*.5+f),cos(w.x*1.1-t*.4+f*2.));k+=1./(1.+22.*abs(sin(w.x)*cos(w.y)));}
c+=cO*k*cau*.16*smoothstep(.45,1.,u.y);
float pu=1.+pul*.28*sin(t*1.5)+pul*.1*sin(t*3.1);vec2 dl=(u-pL)*vec2(as,1.);float gl=exp(-dot(dl,dl)*7./pu)+.45*exp(-length(dl)*3.);
c+=cL*gl*lig*pu*(.65+.7*m)*.62;
if(ruh>.01){float R=length(dl);float rg=smoothstep(.02,.0,abs(fract(R*5.-.0)-.5)*.12+R*.012);float g=dot(c,vec3(.3,.5,.2));c=mix(c,vec3(g)*vec3(.85,.95,1.15)+cL*rg*.09*exp(-R*1.8),ruh);}
c*=1.-.42*pow(length((u-.5)*vec2(1.05,1.15)),2.2);c+=(h(gl_FragCoord.xy+fract(t))-.5)/170.;gl_FragColor=vec4(max(c,0.),1.);}`;
  const hex = s => [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16) / 255);
  const NUM = ["x", "y", "ray", "cau", "sil", "lig", "pul", "str", "ruh"];
  let cv, gl, U = {}, cur = null, goal = null, last = 0, t = 0, raf = 0, reduce = false, frozen = false, paused = false, art = "auto", klein = 1, mess = 0, zahl = 0;

  function flat(look) {
    const L = Object.assign({}, DEF, look), v = {};
    ["o", "m", "u", "l"].forEach(k => { v[k] = hex(L[k]); });
    NUM.forEach(k => { v[k] = L[k]; });
    return v;
  }
  function init(canvas) {
    cv = canvas; reduce = !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
    cur = flat(LOOK.tiefe); goal = flat(LOOK.tiefe);
    try { gl = cv.getContext("webgl", { antialias: false, depth: false, powerPreference: "low-power" }); } catch (e) { gl = null; }
    if (gl) {
      const mk = (ty, src) => { const s = gl.createShader(ty); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
      try {
        const pr = gl.createProgram();
        gl.attachShader(pr, mk(gl.VERTEX_SHADER, "attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}")); gl.attachShader(pr, mk(gl.FRAGMENT_SHADER, FS));
        gl.linkProgram(pr); gl.useProgram(pr);
        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
        const a = gl.getAttribLocation(pr, "a"); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
        ["r", "t", "cO", "cM", "cU", "cL", "pL", "ray", "cau", "sil", "lig", "pul", "str", "ruh"].forEach(k => { U[k] = gl.getUniformLocation(pr, k); });
      } catch (e) { gl = null; }
    }
    if (gl) cv.addEventListener("webglcontextlost", e => { e.preventDefault(); gl = null; css(); });
    size(); addEventListener("resize", size);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) kick(); });
    if (!gl) css(); kick();
  }
  function size() {
    if (!cv) return;
    const k = klein * Math.min(1, 620 / Math.max(innerWidth, innerHeight));                  // klein rechnen, weich hochskalieren
    cv.width = Math.max(2, Math.round(innerWidth * k)); cv.height = Math.max(2, Math.round(innerHeight * k));
    if (gl) { gl.viewport(0, 0, cv.width, cv.height); if (reduce) draw(); }
  }
  const rgb = a => "rgb(" + a.map(v => Math.round(v * 255)).join(",") + ")";
  function css() { if (cv && goal) cv.parentNode.style.background = `linear-gradient(${rgb(goal.o)}, ${rgb(goal.m)} 50%, ${rgb(goal.u)})`; if (cv) cv.style.display = "none"; }
  function draw() {
    if (!gl) return;
    gl.uniform2f(U.r, cv.width, cv.height); gl.uniform1f(U.t, t);
    gl.uniform3fv(U.cO, cur.o); gl.uniform3fv(U.cM, cur.m); gl.uniform3fv(U.cU, cur.u); gl.uniform3fv(U.cL, cur.l);
    gl.uniform2f(U.pL, cur.x, cur.y);
    ["ray", "cau", "sil", "lig", "pul", "str", "ruh"].forEach(k => gl.uniform1f(U[k], cur[k]));
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function step(now) {
    raf = 0;
    if (!gl || document.hidden || paused) return;
    if (now - last < (art === "sparsam" ? 400 : 32)) return kick();
    if (art === "auto" && last) messen(now - last);
    const dt = Math.min(0.1, (now - last) / 1000); last = now;
    if (!frozen) t += dt;
    const f = reduce ? 1 : 1 - Math.exp(-dt * 1.6);
    let moving = false;
    ["o", "m", "u", "l"].forEach(k => cur[k].forEach((v, i) => { const d = goal[k][i] - v; if (Math.abs(d) > 0.002) moving = true; cur[k][i] = v + d * f; }));
    NUM.forEach(k => { cur[k] += (goal[k] - cur[k]) * f; });
    draw();
    if (!reduce || moving) kick();
  }
  function kick() { if (!raf && gl) raf = requestAnimationFrame(step); }
  // „Automatisch“: Kommt das Gerät nicht mit, erst kleiner rechnen, dann in den sparsamen Modus wechseln
  function messen(ms) {
    if (ms > 1000) return; mess += ms; if (++zahl < 45) return;
    const mittel = mess / zahl; mess = zahl = 0;
    if (mittel < 62) return;
    if (klein > 0.6) { klein = 0.5; size(); } else setArt("sparsam", true);
  }
  function setArt(v, vonSelbst) { art = v; mess = zahl = 0; if (!vonSelbst) { klein = 1; size(); } document.body.classList.toggle("sparsam", v === "sparsam"); kick(); }
  function look(name) { goal = flat(LOOK[name] || LOOK.drinnen); if (!gl) css(); kick(); }
  window.Meer = { init, look, quality: v => setArt(v), freeze: v => { frozen = !!v; }, pause: v => { paused = !!v; if (!v) kick(); }, names: Object.keys(LOOK), ok: () => !!gl };
})();
