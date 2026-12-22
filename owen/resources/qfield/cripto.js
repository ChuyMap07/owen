// Cifrado del enlace con QGIS: SHA-256, HMAC y X25519. Mismo formato que owen/core/qfield_link.py.
.pragma library

var K = new Int32Array([
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2])
var W = new Int32Array(64)

function start() {
    return [0x6a09e667 | 0, 0xbb67ae85 | 0, 0x3c6ef372 | 0, 0xa54ff53a | 0,
            0x510e527f | 0, 0x9b05688c | 0, 0x1f83d9ab | 0, 0x5be0cd19 | 0]
}

function rounds(h) {        // W[0..15] ya tiene el bloque
    for (let i = 16; i < 64; i++) {
        const p = W[i - 15], q = W[i - 2]
        W[i] = (W[i - 16] + ((p >>> 7 | p << 25) ^ (p >>> 18 | p << 14) ^ (p >>> 3))
                + W[i - 7] + ((q >>> 17 | q << 15) ^ (q >>> 19 | q << 13) ^ (q >>> 10))) | 0
    }
    let a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], k = h[7]
    for (let i = 0; i < 64; i++) {
        const t = (k + ((e >>> 6 | e << 26) ^ (e >>> 11 | e << 21) ^ (e >>> 25 | e << 7))
                   + ((e & f) ^ (~e & g)) + K[i] + W[i]) | 0
        const u = (((a >>> 2 | a << 30) ^ (a >>> 13 | a << 19) ^ (a >>> 22 | a << 10))
                   + ((a & b) ^ (a & c) ^ (b & c))) | 0
        k = g; g = f; f = e; e = (d + t) | 0
        d = c; c = b; b = a; a = (t + u) | 0
    }
    return [(h[0] + a) | 0, (h[1] + b) | 0, (h[2] + c) | 0, (h[3] + d) | 0,
            (h[4] + e) | 0, (h[5] + f) | 0, (h[6] + g) | 0, (h[7] + k) | 0]
}

function load(m, at) {
    for (let i = 0; i < 16; i++, at += 4)
        W[i] = m[at] << 24 | m[at + 1] << 16 | m[at + 2] << 8 | m[at + 3]
}

function bytes(h) {
    const out = new Uint8Array(32)
    for (let i = 0; i < 8; i++) {
        out[4 * i] = h[i] >>> 24; out[4 * i + 1] = h[i] >>> 16
        out[4 * i + 2] = h[i] >>> 8; out[4 * i + 3] = h[i]
    }
    return out
}

function sha(m, h, before) {        // `h` y `before`: estado y bytes que ya se procesaron
    h = h || start()
    const n = m.length, total = n + (before || 0)
    const full = n - n % 64
    for (let at = 0; at < full; at += 64) {
        load(m, at)
        h = rounds(h)
    }
    const tail = new Uint8Array(n % 64 < 56 ? 64 : 128)
    for (let i = full; i < n; i++)
        tail[i - full] = m[i]
    tail[n - full] = 0x80
    const bits = total * 8
    for (let i = 0; i < 6; i++)
        tail[tail.length - 1 - i] = Math.floor(bits / Math.pow(256, i)) & 255
    for (let at = 0; at < tail.length; at += 64) {
        load(tail, at)
        h = rounds(h)
    }
    return bytes(h)
}

function join(parts) {
    let n = 0
    for (const p of parts)
        n += p.length
    const out = new Uint8Array(n)
    n = 0
    for (const p of parts) {
        for (let i = 0; i < p.length; i++)
            out[n + i] = p[i]
        n += p.length
    }
    return out
}

function mac(key, data) {           // clave de 32 bytes
    const pad = new Uint8Array(64)
    for (let i = 0; i < 64; i++)
        pad[i] = (i < 32 ? key[i] : 0) ^ 0x36
    load(pad, 0)
    const inner = sha(data, rounds(start()), 64)
    for (let i = 0; i < 64; i++)
        pad[i] ^= 0x36 ^ 0x5c
    load(pad, 0)
    return sha(inner, rounds(start()), 64)
}

function xor(key, nonce, data) {
    const block = new Uint8Array(64)
    block.set(key)
    load(block, 0)
    const mid = rounds(start())
    const words = [0, 4, 8].map(i => nonce[i] << 24 | nonce[i + 1] << 16 | nonce[i + 2] << 8 | nonce[i + 3])
    const out = new Uint8Array(data.length)
    for (let at = 0, n = 0; at < data.length; at += 32, n++) {
        W[0] = words[0]; W[1] = words[1]; W[2] = words[2]; W[3] = n; W[4] = 0x80000000 | 0
        for (let i = 5; i < 15; i++)
            W[i] = 0
        W[15] = 80 * 8
        const h = rounds(mid)
        const end = Math.min(32, data.length - at)
        for (let i = 0; i < end; i++)
            out[at + i] = data[at + i] ^ (h[i >> 2] >>> (24 - 8 * (i & 3)))
    }
    return out
}

// ---- texto
function utf8(s) {
    const e = unescape(encodeURIComponent(s)), out = new Uint8Array(e.length)
    for (let i = 0; i < e.length; i++)
        out[i] = e.charCodeAt(i)
    return out
}

function text(b) {
    const parts = []
    for (let i = 0; i < b.length; i += 4096)
        parts.push(String.fromCharCode.apply(null, Array.from(b.subarray(i, i + 4096))))
    return decodeURIComponent(escape(parts.join("")))
}

function hex(b) {
    return Array.from(b).map(x => (x < 16 ? "0" : "") + x.toString(16)).join("")
}

function unhex(s) {
    const out = new Uint8Array(s.length / 2)
    for (let i = 0; i < out.length; i++)
        out[i] = parseInt(s.substr(2 * i, 2), 16)
    return out
}

var A = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"

function b64(b) {
    const out = []
    for (let i = 0; i < b.length; i += 3) {
        const v = b[i] << 16 | (b[i + 1] || 0) << 8 | (b[i + 2] || 0)
        out.push(A[v >> 18] + A[v >> 12 & 63] + (i + 1 < b.length ? A[v >> 6 & 63] : "=")
                 + (i + 2 < b.length ? A[v & 63] : "="))
    }
    return out.join("")
}

var R = null

function unb64(s) {
    if (!R) {
        R = new Uint8Array(128)
        for (let i = 0; i < 64; i++)
            R[A.charCodeAt(i)] = i
    }
    const pad = s.endsWith("==") ? 2 : s.endsWith("=") ? 1 : 0
    const out = new Uint8Array(s.length / 4 * 3 - pad)
    for (let i = 0, o = 0; i < s.length; i += 4) {
        const v = R[s.charCodeAt(i)] << 18 | R[s.charCodeAt(i + 1)] << 12
                | R[s.charCodeAt(i + 2) & 127] << 6 | R[s.charCodeAt(i + 3) & 127]
        if (o < out.length) out[o++] = v >> 16
        if (o < out.length) out[o++] = v >> 8
        if (o < out.length) out[o++] = v
    }
    return out
}

// ---- sobres
var counter = 0

function random(n) {
    let out = []
    while (out.length < n) {
        counter++
        let seed = Date.now() + "|" + counter
        for (let i = 0; i < 8; i++)
            seed += "|" + Math.random()
        out = out.concat(Array.from(sha(utf8(seed))))
    }
    return new Uint8Array(out.slice(0, n))
}

function keys(secret) {
    const part = name => mac(secret, utf8("owen " + name))
    return {c2s: [part("c2s enc"), part("c2s mac")], s2c: [part("s2c enc"), part("s2c mac")]}
}

function seal(k, kid, value) {
    const nonce = random(12), body = xor(k.c2s[0], nonce, utf8(JSON.stringify(value)))
    return {nonce: nonce, box: {k: kid, n: b64(nonce), d: b64(body),
            m: b64(mac(k.c2s[1], join([utf8(kid + "|"), nonce, body])))}}
}

function unseal(k, kid, bound, box) {
    const nonce = unb64(box.n), body = unb64(box.d), tag = unb64(box.m)
    const good = mac(k.s2c[1], join([utf8(kid + "|"), bound, nonce, body]))
    let diff = tag.length ^ 32
    for (let i = 0; i < 32; i++)
        diff |= good[i] ^ tag[i]
    if (diff)
        throw new Error("firma")
    const plain = xor(k.s2c[0], nonce, body)
    const cut = 4 + (plain[0] * 16777216 + (plain[1] << 16 | plain[2] << 8 | plain[3]))
    const value = JSON.parse(text(plain.subarray(4, cut)))
    if (plain.length > cut)
        value.blob = b64(plain.subarray(cut))
    return value
}

function number(secret) {
    const m = mac(secret, utf8("owen numero"))
    let n = 0
    for (let i = 0; i < 6; i++)
        n = (n * 256 + m[i]) % 1000000
    const s = ("000000" + n).slice(-6)
    return s.slice(0, 3) + " " + s.slice(3)
}

function agree(linkSecret, mine, myPublic, theirs) {
    const key = mac(linkSecret, join([x25519(mine, theirs), myPublic, theirs]))
    return {key: key, kid: hex(mac(key, utf8("owen id")).subarray(0, 8)), number: number(key)}
}

// ---- X25519 con 16 cifras de 16 bits
function carry(o) {
    let c = 0
    for (let i = 0; i < 16; i++) {
        const v = o[i] + c
        c = Math.floor(v / 65536)
        o[i] = v - c * 65536
    }
    o[0] += 38 * c
}

function add(a, b) { const o = []; for (let i = 0; i < 16; i++) o.push(a[i] + b[i]); return o }
function sub(a, b) { const o = []; for (let i = 0; i < 16; i++) o.push(a[i] - b[i]); return o }

function mul(a, b) {
    const t = []
    for (let i = 0; i < 31; i++)
        t.push(0)
    for (let i = 0; i < 16; i++)
        for (let j = 0; j < 16; j++)
            t[i + j] += a[i] * b[j]
    for (let i = 0; i < 15; i++)
        t[i] += 38 * t[i + 16]
    t.length = 16
    carry(t)
    carry(t)
    return t
}

function x25519(scalar, point) {
    const k = Uint8Array.from(scalar)
    k[0] &= 248
    k[31] = k[31] & 127 | 64
    const x = [], one = [1], zero = [0]
    for (let i = 0; i < 16; i++)
        x.push(point[2 * i] + (i === 15 ? point[31] & 127 : point[2 * i + 1]) * 256)
    for (let i = 1; i < 16; i++) { one.push(0); zero.push(0) }
    const small = zero.slice()
    small[0] = 0xDB41
    small[1] = 1
    let a = one, b = x.slice(), c = zero, d = one
    for (let i = 254; i >= 0; i--) {
        const r = k[i >> 3] >> (i & 7) & 1
        if (r) { let s = a; a = b; b = s; s = c; c = d; d = s }
        const e = add(a, c), f = sub(a, c), g = add(b, d), h = sub(b, d)
        const ee = mul(e, e), ff = mul(f, f), ge = mul(h, e), hf = mul(g, f)
        const s = add(ge, hf), u = sub(ge, hf), v = sub(ee, ff)
        b = mul(s, s)
        d = mul(mul(u, u), x)
        a = mul(ee, ff)
        c = mul(v, add(mul(v, small), ee))
        if (r) { let q = a; a = b; b = q; q = c; c = d; d = q }
    }
    let inv = c
    for (let i = 253; i >= 0; i--) {
        inv = mul(inv, inv)
        if (i !== 2 && i !== 4)
            inv = mul(inv, c)
    }
    return pack(mul(a, inv))
}

function pack(n) {
    const t = n.slice()
    carry(t); carry(t); carry(t)
    for (let j = 0; j < 2; j++) {
        const m = [t[0] - 0xffed]
        for (let i = 1; i < 15; i++) {
            const lend = m[i - 1] < 0 ? 1 : 0
            m.push(t[i] - 0xffff - lend)
            m[i - 1] += lend * 65536
        }
        const lend = m[14] < 0 ? 1 : 0
        m.push(t[15] - 0x7fff - lend)
        m[14] += lend * 65536
        if (m[15] >= 0)
            for (let i = 0; i < 16; i++)
                t[i] = m[i]
    }
    const out = new Uint8Array(32)
    for (let i = 0; i < 16; i++) {
        out[2 * i] = t[i] & 255
        out[2 * i + 1] = t[i] >> 8
    }
    return out
}

function base() {
    const p = new Uint8Array(32)
    p[0] = 9
    return p
}
