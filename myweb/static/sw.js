// Bunker Nautilus – Service Worker: App-Gefühl am Home-Bildschirm.
// ACHTUNG: Browser starten Service Worker nur über https (oder localhost). Über http://100.x.x.x:8000 (Tailscale ohne
// https) läuft dieser Helfer gar nicht – dann gilt nur, was der Pi selbst schickt (Startmessung „/start“: SW = nein).
// Seiten immer frisch vom Pi (Netz zuerst). Ist der Pi nicht erreichbar, zeigt die App den zuletzt
// geladenen Stand mit Hinweis – oder eine kleine Offline-Seite. Design-Dateien kommen aus dem Speicher.
//
// Beim Öffnen der App (Startseite ohne „?r=“): Der dunkle Seitenanfang kommt SOFORT aus dem Speicher – noch bevor
// der Pi überhaupt gefragt ist. So zeigt das iPhone keinen hellen Bildschirm, während die Verbindung aufgebaut
// wird. Dahinter wird die Antwort des Pi angehängt (ohne ihren eigenen, gleichen Anfang).
const VERSION = "bn-v6";
const OFFLINE = "/offline";
const MARK = "<!--bn-prelude-end-->";

self.addEventListener("install", (ev) => {
  ev.waitUntil(caches.open(VERSION).then((c) => c.add(new Request(OFFLINE, { credentials: "same-origin" }))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (ev) => {
  ev.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

// Seitenanfang (bis zur Marke) merken – für den nächsten App-Start
function rememberPrelude(c, res) {
  res.text().then((t) => {
    const i = t.indexOf(MARK);
    if (i > 0) c.put("/__prelude", new Response(t.slice(0, i + MARK.length), { headers: { "Content-Type": "text/html; charset=utf-8" } }));
  }).catch(() => {});
}
const afterPrelude = (html) => { const i = html.indexOf(MARK); return i >= 0 ? html.slice(i + MARK.length) : html; };
const offlineCopy = (html) => html.includes(MARK)
  ? html.replace(MARK, MARK + '<script>document.body.dataset.offline = "1";</script>')
  : html.replace("<body", '<body data-offline="1"');

// Anmeldung nötig: dieselbe Seite ohne Helfer neu laden, damit das iPhone nach dem Passwort fragt
const relogin = (url) => {
  const u = new URL(url); u.searchParams.set("nosw", "1");
  return new Response(`<!doctype html><meta charset="utf-8"><script>location.replace(${JSON.stringify(u.pathname + u.search + u.hash)})</script>`,
                      { headers: { "Content-Type": "text/html; charset=utf-8" } });
};

self.addEventListener("fetch", (ev) => {
  const req = ev.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin) return;
  // Design-Dateien (mit Versionsnummer): aus dem Speicher, sonst laden und merken
  if (url.pathname.startsWith("/static/") && !url.pathname.startsWith("/static/sw")) {
    ev.respondWith(caches.open(VERSION).then(async (c) => {
      const hit = await c.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) {
        const copy = res.clone();
        // ältere Versionen derselben Datei (anderes „?v=“) weg, sonst wächst der Speicher mit jedem Update
        ev.waitUntil(c.delete(req, { ignoreSearch: true }).then(() => c.put(req, copy)));
      }
      return res;
    }));
    return;
  }
  if (req.mode !== "navigate") return;
  // „nosw“: diese Seite lädt der Browser selbst – nur so zeigt das iPhone die Passwort-Abfrage (bei Antworten des Helfers nicht)
  if (url.searchParams.has("nosw")) return;
  ev.respondWith((async () => {
    const c = await caches.open(VERSION);
    const net = fetch(req);
    const instant = url.pathname === "/" && !url.searchParams.has("r") ? await c.match("/__prelude") : null;
    if (!instant) {
      // Seiten: Netz zuerst, dann der zuletzt gesehene Stand
      try {
        const res = await net;
        if (res.status === 401) return relogin(url);
        if (res.ok && (url.pathname === "/" || url.pathname === "/statistik")) {
          c.put(url.pathname, res.clone());
          if (url.pathname === "/") rememberPrelude(c, res.clone());
        }
        return res;
      } catch (e) {
        const old = await c.match(url.pathname);
        if (old) return new Response(offlineCopy(await old.text()), { headers: { "Content-Type": "text/html; charset=utf-8" } });
        return (await c.match(OFFLINE)) || new Response("Offline", { status: 503 });
      }
    }
    const pre = await instant.text();
    const enc = new TextEncoder();
    const stream = new ReadableStream({
      async start(ctrl) {
        ctrl.enqueue(enc.encode(pre));                         // sofort: dunkler Anfang
        let res = null;
        try { res = await net; } catch (e) { res = null; }
        if (!res) {                                            // Pi nicht erreichbar → zuletzt gesehener Stand
          const old = await c.match("/");
          ctrl.enqueue(enc.encode(old ? afterPrelude(offlineCopy(await old.text()))
            : "<title>Offline</title></head><body style='background:#0b1220;color:#eaf2ff;font-family:system-ui;padding:24px'>" +
              "<h1>📴 Offline</h1><p>Der Pi ist gerade nicht erreichbar.</p></body></html>"));
          ctrl.close();
          return;
        }
        if (!res.ok || !res.body) {
          // z. B. Anmeldung nötig (401): normal neu laden – dann fragt das iPhone wie gewohnt nach dem Passwort
          ctrl.enqueue(enc.encode("<script>location.replace('/?nosw=1&r=' + Date.now())</script></head><body></body></html>"));
          ctrl.close();
          return;
        }
        c.put("/", res.clone());
        rememberPrelude(c, res.clone());
        const reader = res.body.getReader();
        const dec = new TextDecoder();
        let buf = "", passing = false;
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          if (passing) { ctrl.enqueue(value); continue; }
          buf += dec.decode(value, { stream: true });
          const i = buf.indexOf(MARK);
          if (i >= 0) { ctrl.enqueue(enc.encode(buf.slice(i + MARK.length))); buf = ""; passing = true; }
          else if (buf.length > 32768) { ctrl.enqueue(enc.encode(buf)); buf = ""; passing = true; }   // keine Marke: alles durchreichen
        }
        if (!passing && buf) ctrl.enqueue(enc.encode(afterPrelude(buf)));
        ctrl.close();
      },
    });
    return new Response(stream, { headers: { "Content-Type": "text/html; charset=utf-8" } });
  })());
});
