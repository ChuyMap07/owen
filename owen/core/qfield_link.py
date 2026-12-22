"""Enlace directo entre QField (en el teléfono) y este QGIS, sin cuentas ni servidores ajenos.

QGIS abre un servidor pequeño que sólo atiende direcciones privadas (la red Wi-Fi, la zona del teléfono o una VPN).
El código QR lleva a un ZIP con el complemento de QField, que se instala y pide permiso; el dueño lo autoriza en QGIS
comparando un número. Desde ahí todo va cifrado y firmado con una clave que sólo conocen los dos equipos.

Python puro: aquí no se toca QGIS. Los hilos de red dejan las órdenes en `calls` y esperan a que las atienda el hilo
de la interfaz.
"""
import base64
import hashlib
import hmac
import io
import ipaddress
import json
import os
import queue
import re
import secrets
import socket
import threading
import time
import zipfile
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FILE = "qfield.json"
PORTS = range(47811, 47821)
MAX_BODY, MAX_CLIENTS = 200_000, 16
LINK_SECONDS, WAIT = 900, 20
MAX_PHONES = 5


# ------------------------------------------------------------------ cifrado: sólo SHA-256 y X25519
def _mac(key, *parts):
    return hmac.new(key, b"".join(parts), hashlib.sha256).digest()


def keys(secret):
    """(cifrar, firmar) de ida y de vuelta."""
    return {way: (_mac(secret, b"owen "+way+b" enc"), _mac(secret, b"owen "+way+b" mac")) for way in (b"c2s", b"s2c")}


def _xor(key, nonce, data):
    head = hashlib.sha256(key+bytes(32))
    blocks = []
    for i in range((len(data)+31)//32):
        h = head.copy()
        h.update(nonce+i.to_bytes(4, "big"))
        blocks.append(h.digest())
    stream = b"".join(blocks)[:len(data)]
    return (int.from_bytes(data, "big") ^ int.from_bytes(stream, "big")).to_bytes(len(data), "big")


def seal(secret, way, kid, data, bound=b""):
    enc, sign = keys(secret)[way]
    nonce = secrets.token_bytes(12)
    body = _xor(enc, nonce, data)
    tag = _mac(sign, kid.encode(), b"|", bound, nonce, body)
    return {"n": _b64(nonce), "d": _b64(body), "m": _b64(tag)}


def unseal(secret, way, kid, box, bound=b""):
    """Los datos, o ValueError si no los firmó quien tiene la clave."""
    enc, sign = keys(secret)[way]
    try:
        nonce, body, tag = (base64.b64decode(box[k], validate=True) for k in "ndm")
    except (KeyError, TypeError, ValueError):
        raise ValueError("formato") from None
    if len(nonce) != 12 or not hmac.compare_digest(tag, _mac(sign, kid.encode(), b"|", bound, nonce, body)):
        raise ValueError("firma")
    return _xor(enc, nonce, body)


def _b64(data):
    return base64.b64encode(data).decode()


_P = 2**255-19


def x25519(scalar, point=b"\x09"+bytes(31)):
    k = bytearray(scalar)
    k[0] &= 248
    k[31] = k[31] & 127 | 64
    k = int.from_bytes(k, "little")
    x1 = int.from_bytes(point, "little") & (1 << 255)-1
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for t in reversed(range(255)):
        bit = k >> t & 1
        if swap ^ bit:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b, c, d = x2+z2, x2-z2, x3+z3, x3-z3
        aa, bb, da, cb = a*a % _P, b*b % _P, d*a % _P, c*b % _P
        e = aa-bb
        x3, z3 = (da+cb)**2 % _P, x1*(da-cb)**2 % _P
        x2, z2 = aa*bb % _P, e*(aa+121665*e) % _P
    if swap:
        x2, z2 = x3, z3
    return (x2*pow(z2, _P-2, _P) % _P).to_bytes(32, "little")


def check_number(secret):
    """El número que se compara en las dos pantallas."""
    n = int.from_bytes(_mac(secret, b"owen numero")[:6], "big") % 1_000_000
    return "%03d %03d" % divmod(n, 1000)


# ------------------------------------------------------------------ direcciones
_NETS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
                                           "100.64.0.0/10", "127.0.0.0/8")]


def private(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.version == 4 and any(ip in n for n in _NETS)


def addresses():
    """Direcciones de este equipo, primero la de la red que usa para salir. Las de Tailscale (100.64/10) van al final."""
    found = []
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))         # no manda nada: sólo pregunta qué red se usaría
        found.append(probe.getsockname()[0])
    except OSError:
        pass
    finally:
        probe.close()
    try:
        found += [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    out = [a for a in dict.fromkeys(found) if private(a) and not a.startswith(("127.", "169.254."))]
    return sorted(out, key=lambda a: (ipaddress.ip_address(a) in _NETS[4]))


def hosts():
    """Las direcciones y, por si cambian, el nombre del equipo en la red local."""
    name = re.sub(r"[^A-Za-z0-9-]", "", socket.gethostname().split(".")[0])
    return addresses()+([name+".local"] if name else [])


# ------------------------------------------------------------------ teléfonos autorizados
class Phones:
    """{id: {name, key, since}} en <data_dir>/qfield.json. En Windows las claves van cifradas con DPAPI."""
    def __init__(self, folder):
        self.path = os.path.join(folder, FILE)
        self.items, self.options = {}, {}
        from .phone_link import _seal
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
            self.options = {k: data["options"][k] for k in ("edits", "awake", "port") if k in data["options"]}
            for kid, p in data["phones"].items():
                key = _seal(base64.b64decode(p["key"]), False)
                if re.fullmatch(r"[0-9a-f]{16}", kid) and len(key) == 32:
                    self.items[kid] = {"name": str(p["name"])[:40], "key": key, "since": str(p.get("since", ""))}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    def save(self):
        from .phone_link import _seal
        data = {"options": self.options, "phones": {
            k: {"name": p["name"], "since": p["since"], "key": _b64(_seal(p["key"]))} for k, p in self.items.items()}}
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        temp = self.path+".nuevo"
        if os.path.lexists(temp):
            os.remove(temp)
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(temp, self.path)


# ------------------------------------------------------------------ servidor
class Call:
    """Una orden del teléfono que espera al hilo de QGIS."""
    def __init__(self, phone, op, args):
        self.phone, self.op, self.args = phone, op, args
        self.answer, self.ready = None, threading.Event()

    def reply(self, **answer):
        if self.answer is None:
            self.answer = answer
            self.ready.set()


class Link:
    """El QR vigente: una ruta que no se puede adivinar y la clave con la que se pide permiso."""
    def __init__(self):
        self.path = secrets.token_hex(8)
        self.kid = "L"+secrets.token_hex(8)
        self.secret = secrets.token_bytes(32)
        self.until = time.monotonic()+LINK_SECONDS

    def alive(self):
        return time.monotonic() < self.until


class Server:
    OPS = {"say", "plan", "stop", "undo", "map", "layouts", "layout", "image", "point", "close", "new"}

    def __init__(self, phones, log, package, lang="es"):
        self.phones, self.log, self.package, self.lang = phones, log, package, lang
        self.calls = queue.Queue(maxsize=20)
        self.link = self.candidate = None       # candidate: {kid, name, key, number}
        self.sessions = OrderedDict()           # sid → {kid, high, seen}
        self.lock = threading.RLock()
        self.slots = threading.BoundedSemaphore(MAX_CLIENTS)
        self.bad, self.seen_at = [], {}
        self.http = self.port = None

    # ---- vida
    def start(self):
        # Un teléfono ya autorizado sólo conoce su puerto: si lo tiene otra ventana de QGIS, ésa es la que contesta.
        first = self.phones.options.get("port")
        known = [first] if first in PORTS else []
        for port in known if known and self.phones.items else known+list(PORTS):
            try:
                self.http = _Http(("0.0.0.0", port), _Handler)    # nosec B104 - se filtran direcciones y claves
                break
            except OSError:
                continue
        else:
            return False
        self.http.owen = self
        self.port = port
        self.phones.options["port"] = port
        threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": .3}, daemon=True,
                         name="owen-qfield").start()
        return True

    def stop(self):
        http, self.http = self.http, None
        if http:
            self.log.close()
            threading.Thread(target=lambda: (http.shutdown(), http.server_close()), daemon=True).start()

    # ---- emparejar
    def new_link(self):
        with self.lock:
            self.link, self.candidate = Link(), None
        return self.link

    def close_link(self):
        with self.lock:
            self.link = self.candidate = None

    def url(self, host):
        return "http://%s:%d/%s/owen.zip" % (host, self.port, self.link.path)

    def accept(self, kid):
        with self.lock:
            c = self.candidate
            if not c or c["kid"] != kid:
                return False
            while len(self.phones.items) >= MAX_PHONES:
                self.phones.items.pop(next(iter(self.phones.items)))
            self.phones.items[kid] = {"name": c["name"], "key": c["key"], "since": time.strftime("%Y-%m-%d")}
            self.candidate = self.link = None
        self.phones.save()
        return True

    def reject(self):
        with self.lock:
            self.candidate = None

    def forget(self, kid):
        with self.lock:
            self.phones.items.pop(kid, None)
            for sid in [s for s, v in self.sessions.items() if v["kid"] == kid]:
                del self.sessions[sid]
        self.phones.save()
        self.log.wake()

    def online(self, kid):
        return time.monotonic()-self.seen_at.get(kid, -1e9) < WAIT+15

    def zip(self):
        """El complemento con los datos del enlace adentro."""
        data = {"v": 1, "hosts": hosts(), "port": self.port, "kid": self.link.kid, "lang": self.lang,
                "secret": self.link.secret.hex(), "pc": socket.gethostname()[:40]}
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for name in sorted(os.listdir(self.package)):
                with open(os.path.join(self.package, name), "rb") as fh:
                    body = fh.read()
                if name == "main.qml":
                    body = body.replace(b"({}) /* ENLACE */", ("("+json.dumps(data)+")").encode())
                z.writestr(name, body)
        return out.getvalue()

    # ---- peticiones
    def limited(self):
        now = time.monotonic()
        with self.lock:
            self.bad = [t for t in self.bad if now-t < 60]
            return len(self.bad) >= 40

    def handle(self, body):
        """(estado, respuesta) de una petición cifrada."""
        kid = body.get("k") if isinstance(body, dict) else None
        with self.lock:
            link, phone = self.link, self.phones.items.get(kid) if isinstance(kid, str) else None
            cand = self.candidate if self.candidate and self.candidate["kid"] == kid else None
        if link and kid == link.kid and link.alive():
            secret = link.secret
        elif phone or cand:
            secret = (phone or cand)["key"]
        else:
            return 403, {"e": "unknown"}
        try:
            data = json.loads(unseal(secret, b"c2s", kid, body))
            if not isinstance(data, dict):
                raise ValueError
        except ValueError:
            with self.lock:
                self.bad.append(time.monotonic())
            return 403, {"e": "key"}
        if link and kid == link.kid:
            answer = self.pair(link, data)
        elif cand:
            answer = {"state": "pending"}
        else:
            self.seen_at[kid] = time.monotonic()
            answer = self.serve(kid, data)
        blob = answer.pop("_blob", b"")         # imágenes: van detrás del JSON, sin inflarlas en base64
        raw = json.dumps(answer, ensure_ascii=False).encode()
        raw = len(raw).to_bytes(4, "big")+raw+blob
        return 200, seal(secret, b"s2c", kid, raw, base64.b64decode(body["n"]))

    def pair(self, link, data):
        try:
            pub = bytes.fromhex(data["pub"])
            if data.get("op") != "pair" or len(pub) != 32:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            return {"e": "bad"}
        mine = secrets.token_bytes(32)
        shared = x25519(mine, pub)
        if shared == bytes(32):
            return {"e": "bad"}
        public = x25519(mine)
        key = _mac(link.secret, shared, pub, public)
        kid = _mac(key, b"owen id")[:8].hex()
        name = re.sub(r"[^\w .()-]", "", str(data.get("name") or ""))[:40].strip() or "QField"
        with self.lock:
            if self.link is not link:
                return {"e": "bad"}
            self.candidate = {"kid": kid, "name": name, "key": key, "number": check_number(key)}
        return {"pub": public.hex()}

    def serve(self, kid, data):
        op = data.get("op")
        if op == "hello":
            sid = secrets.token_hex(8)
            with self.lock:
                self.sessions[sid] = {"kid": kid, "high": 0, "seen": set()}
                while len(self.sessions) > 12:
                    self.sessions.popitem(last=False)
            return {"sid": sid, "hosts": hosts(), "epoch": self.log.epoch}
        with self.lock:
            s = self.sessions.get(data.get("sid"))
            q = data.get("q")
            if not s or s["kid"] != kid:
                return {"e": "session"}
            if type(q) is not int or q in s["seen"] or q <= s["high"]-64 or q > s["high"]+1000:
                return {"e": "replay"}
            s["high"] = max(s["high"], q)
            s["seen"] = {n for n in s["seen"] if n > s["high"]-64} | {q}
        if op == "sync":
            since, epoch = data.get("since"), data.get("epoch")
            wait = WAIT if data.get("wait") else 0
            answer = self.log.changes(since if type(since) is int else 0, epoch, wait)
            self.seen_at[kid] = time.monotonic()
            return answer
        if op not in self.OPS:
            return {"e": "bad"}
        call = Call(kid, op, data)
        try:
            self.calls.put_nowait(call)
        except queue.Full:
            return {"e": "busy"}
        if not call.ready.wait(40):
            call.reply(e="slow")
        return dict(call.answer)


class _Http(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"       # en Windows dejaría que otro programa tomara el mismo puerto
    owen = None

    def verify_request(self, _request, client):
        return private(client[0])

    def process_request(self, request, client):
        if not self.owen or not self.owen.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        super().process_request(request, client)

    def process_request_thread(self, request, client):
        try:
            super().process_request_thread(request, client)
        finally:
            self.owen.slots.release()

    def handle_error(self, *_):
        pass


class _Handler(BaseHTTPRequestHandler):
    timeout = 30
    server_version, sys_version = "Owen", ""

    def log_message(self, *_):
        pass

    def _send(self, status, body, kind="application/json", **headers):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        for k, v in headers.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        owen = self.server.owen
        with owen.lock:
            link = owen.link
            ok = link and link.alive() and hmac.compare_digest(self.path.split("?")[0].encode(),
                                                               ("/%s/owen.zip" % link.path).encode())
            data = owen.zip() if ok else b""
        if ok:
            self._send(200, data, "application/zip", Content_Disposition='attachment; filename="owen.zip"')
        else:
            self._send(404, b"Owen", "text/plain")

    do_HEAD = do_GET

    def do_POST(self):  # noqa: N802
        owen = self.server.owen
        size = self.headers.get("Content-Length", "")
        if self.path != "/o" or not size.isdigit() or int(size) > MAX_BODY or owen.limited():
            self._send(400, b"{}")
            return
        try:
            body = json.loads(self.rfile.read(int(size)))
        except ValueError:
            self._send(400, b"{}")
            return
        status, answer = owen.handle(body)
        self._send(status, json.dumps(answer).encode())
