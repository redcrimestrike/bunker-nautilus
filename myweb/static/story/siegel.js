// Siegel: öffnet die versiegelten Kammern der Geschichte (story/nautilus.sealed) direkt im Browser.
// Eigene, kleine Umsetzung von SHA-256, HMAC und PBKDF2 – die eingebaute Browser-Krypto gibt es nur über HTTPS,
// Nautilus läuft aber meist über http:// (Tailscale/Heimnetz). Gegenstück: tools/seal_story.py (nur im privaten Repo).
//   Schlüsselstrom = SHA-256(HMAC(k,"enc") ‖ Nonce ‖ Zähler) · Echtheit = HMAC(HMAC(k,"mac"), Nonce ‖ Geheimtext)
(function () {
  "use strict";
  const K = new Uint32Array([
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2]);
  const IV = new Uint32Array([0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]);
  const W = new Uint32Array(64);

  function compress(H, M, off) {
    for (let i = 0; i < 16; i++) { const j = off + 4 * i; W[i] = (M[j] << 24) | (M[j + 1] << 16) | (M[j + 2] << 8) | M[j + 3]; }
    for (let i = 16; i < 64; i++) {
      const a = W[i - 15], b = W[i - 2];
      const s0 = ((a >>> 7) | (a << 25)) ^ ((a >>> 18) | (a << 14)) ^ (a >>> 3);
      const s1 = ((b >>> 17) | (b << 15)) ^ ((b >>> 19) | (b << 13)) ^ (b >>> 10);
      W[i] = (W[i - 16] + s0 + W[i - 7] + s1) | 0;
    }
    let a = H[0], b = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7];
    for (let i = 0; i < 64; i++) {
      const S1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
      const t1 = (h + S1 + ((e & f) ^ (~e & g)) + K[i] + W[i]) | 0;
      const S0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
      const t2 = (S0 + ((a & b) ^ (a & c) ^ (b & c))) | 0;
      h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
    }
    H[0] += a; H[1] += b; H[2] += c; H[3] += d; H[4] += e; H[5] += f; H[6] += g; H[7] += h;
  }
  function bytesOf(H, out) {
    for (let i = 0; i < 8; i++) { out[4 * i] = H[i] >>> 24; out[4 * i + 1] = H[i] >>> 16; out[4 * i + 2] = H[i] >>> 8; out[4 * i + 3] = H[i]; }
    return out;
  }
  function sha256(data) {
    const n = data.length, total = ((n + 9 + 63) >> 6) << 6, buf = new Uint8Array(total);
    buf.set(data); buf[n] = 0x80;
    const bits = n * 8;
    buf[total - 4] = bits >>> 24; buf[total - 3] = bits >>> 16; buf[total - 2] = bits >>> 8; buf[total - 1] = bits;
    buf[total - 5] = Math.floor(n / 0x20000000);                            // > 512 MB kommt nicht vor, schadet aber nicht
    const H = IV.slice();
    for (let off = 0; off < total; off += 64) compress(H, buf, off);
    return bytesOf(H, new Uint8Array(32));
  }
  function concat(...parts) {
    const out = new Uint8Array(parts.reduce((s, p) => s + p.length, 0));
    let o = 0; for (const p of parts) { out.set(p, o); o += p.length; }
    return out;
  }
  function hmac(key, msg) {
    if (key.length > 64) key = sha256(key);
    const k = new Uint8Array(64); k.set(key);
    return sha256(concat(k.map(x => x ^ 0x5c), sha256(concat(k.map(x => x ^ 0x36), msg))));
  }
  // PBKDF2-HMAC-SHA256 mit 32 Byte Ergebnis – schnelle Runde: vorbereitete Innen-/Außenzustände, je 2 Blöcke
  function pbkdf2(pw, salt, iter) {
    if (pw.length > 64) pw = sha256(pw);
    const k = new Uint8Array(64); k.set(pw);
    const is = IV.slice(), os = IV.slice();
    compress(is, k.map(x => x ^ 0x36), 0); compress(os, k.map(x => x ^ 0x5c), 0);
    let u = hmac(pw, concat(salt, new Uint8Array([0, 0, 0, 1])));
    const t = u.slice(), blk = new Uint8Array(64), st = new Uint32Array(8);
    blk[32] = 0x80; blk[62] = 0x03;                                         // 96 Byte = 768 Bit Gesamtlänge
    for (let i = 1; i < iter; i++) {
      blk.set(u, 0); st.set(is); compress(st, blk, 0); bytesOf(st, u);
      blk.set(u, 0); st.set(os); compress(st, blk, 0); bytesOf(st, u);
      for (let j = 0; j < 32; j++) t[j] ^= u[j];
    }
    return t;
  }
  const enc = s => new TextEncoder().encode(s);
  const b64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  const eq = (a, b) => { if (a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a[i] ^ b[i]; return d === 0; };

  function unseal(key, box) {
    const nonce = b64(box.n), ct = b64(box.c), tag = b64(box.t);
    if (!eq(hmac(hmac(key, enc("mac")), concat(nonce, ct)).slice(0, 16), tag)) return null;   // falscher Schlüssel
    const ek = hmac(key, enc("enc")), out = new Uint8Array(ct.length), inp = new Uint8Array(52);
    inp.set(ek, 0); inp.set(nonce, 32);
    for (let i = 0, blk = 0; i < ct.length; i += 32, blk++) {
      inp[48] = blk >>> 24; inp[49] = blk >>> 16; inp[50] = blk >>> 8; inp[51] = blk;
      const ks = sha256(inp);
      for (let j = 0; j < 32 && i + j < ct.length; j++) out[i + j] = ct[i + j] ^ ks[j];
    }
    return out;
  }
  async function gunzip(bytes) {
    if (typeof DecompressionStream === "undefined") throw new Error("Dieser Browser ist zu alt für die versiegelte Geschichte.");
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Response(stream).text();
  }
  const normWord = w => String(w || "").toUpperCase().replace(/Ä/g, "AE").replace(/Ö/g, "OE").replace(/Ü/g, "UE").replace(/[^A-Z0-9]/g, "");

  window.Siegel = {
    sha256, hmac, pbkdf2, normWord,
    toB64: bytes => btoa(String.fromCharCode.apply(null, Array.from(bytes))),
    fromB64: b64,
    startKey: salt => sha256(enc("Nautilus · Deeper than ever · " + salt)),
    wordKey: (word, salt, kid) => pbkdf2(enc(normWord(word)), enc(salt + ":" + kid), 100000),
    // Kammer öffnen: liefert den Inhalt (Objekt) oder null, wenn der Schlüssel nicht passt
    async open(key, box) {
      const raw = unseal(key, box);
      return raw ? JSON.parse(await gunzip(raw)) : null;
    },
  };
})();
