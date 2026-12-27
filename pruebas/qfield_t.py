"""Enlace con QField sin QGIS: cifrado, permiso, repeticiones, direcciones y copia del chat."""
import base64
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from owen.core import qfield_link as L, qr  # noqa: E402
from owen.core.chat_log import LIMIT, ChatLog  # noqa: E402

PACKAGE = os.path.join(ROOT, "owen", "resources", "qfield")
unhex = bytes.fromhex
# RFC 7748, sección 5.2
assert L.x25519(unhex("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4"), unhex(
    "e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c")).hex() == \
    "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552"
alice, bob = os.urandom(32), os.urandom(32)
assert L.x25519(alice, L.x25519(bob)) == L.x25519(bob, L.x25519(alice))

secret = os.urandom(32)
box = L.seal(secret, b"c2s", "k", "ñandú".encode())
assert L.unseal(secret, b"c2s", "k", box).decode() == "ñandú"
for bad in (dict(box, d=L._b64(b"otra cosa")), dict(box, n=L._b64(bytes(12))), dict(box, m="")):
    try:
        L.unseal(secret, b"c2s", "k", bad)
        raise SystemExit("aceptó un mensaje alterado")
    except ValueError:
        pass
for way, kid in ((b"s2c", "k"), (b"c2s", "otro")):
    try:
        L.unseal(secret, way, kid, box)
        raise SystemExit("aceptó un mensaje de otro sentido")
    except ValueError:
        pass

assert all(L.private(a) for a in ("192.168.1.9", "10.0.0.2", "172.20.1.1", "100.101.2.3", "127.0.0.1"))
assert not any(L.private(a) for a in ("8.8.8.8", "172.32.0.1", "100.128.0.1", "::1", "x"))

# La copia del chat: lo nuevo, lo cambiado y una conversación nueva.
log = ChatLog()
first = log.add("user", text="hola", _path="/secreto")
a = log.changes(0, "")
assert a["fresh"] and a["items"] == [{"id": first, "kind": "user", "text": "hola"}]
log.update(first, done="yes")
b = log.changes(a["rev"], a["epoch"])
assert not b["fresh"] and b["items"][0]["done"] == "yes"
threading.Timer(.2, lambda: log.add("owen", text="qué tal")).start()
start = time.monotonic()
assert log.changes(b["rev"], b["epoch"], 5)["items"][0]["text"] == "qué tal" and time.monotonic()-start < 2
for i in range(LIMIT+20):
    log.add("note", text=str(i))
assert len(log.items) == LIMIT
log.clear()
c = log.changes(b["rev"], b["epoch"])
assert c["fresh"] and not c["items"]

with tempfile.TemporaryDirectory() as tmp:
    phones = L.Phones(tmp)
    server = L.Server(phones, log, PACKAGE)
    assert server.start()
    other = L.Server(L.Phones(tmp), ChatLog(), PACKAGE)
    assert other.start() and other.port != server.port      # sin teléfonos: el siguiente puerto libre
    other.stop()

    def get(url):
        try:
            return urllib.request.urlopen(url, timeout=5).read()
        except urllib.error.HTTPError as exc:
            exc.close()
            return exc.code
    base = "http://127.0.0.1:%d" % server.port
    assert get(base+"/") == 404
    link = server.new_link()
    url = server.url("127.0.0.1")
    assert len(server.url("192.168.100.100")) <= qr.LIMIT and qr.matrix(url)
    assert get(base+"/0000000000000000/owen.zip") == 404
    z = zipfile.ZipFile(io.BytesIO(get(url)))
    # Git puede dejar el QML con finales de línea de Windows (CRLF).
    match = re.search(r"var link: \((\{.*\})\)\r?$", z.read("main.qml").decode(), re.M)
    assert match, "Falta el enlace en main.qml"
    data = json.loads(match[1])
    assert data["kid"] == link.kid and unhex(data["secret"]) == link.secret and data["port"] == server.port

    def send(key, kid, value, raw=None):
        body = raw or dict(L.seal(key, b"c2s", kid, json.dumps(value).encode()), k=kid)
        try:
            r = json.loads(urllib.request.urlopen(base+"/o", json.dumps(body).encode(), timeout=50).read())
        except urllib.error.HTTPError as exc:
            with exc:
                return json.loads(exc.read()), body
        plain = L.unseal(key, b"s2c", kid, r, base64.b64decode(body["n"]))
        return json.loads(plain[4:4+int.from_bytes(plain[:4], "big")]), body
    mine = os.urandom(32)
    pub = L.x25519(mine)
    assert send(link.secret, link.kid, {"op": "sync"})[0]["e"] == "bad"
    r, _ = send(link.secret, link.kid, {"op": "pair", "pub": pub.hex(), "name": "Android"})
    key = L._mac(link.secret, L.x25519(mine, unhex(r["pub"])), pub, unhex(r["pub"]))
    kid = L._mac(key, b"owen id")[:8].hex()
    assert server.candidate["number"] == L.check_number(key)
    assert send(key, kid, {"op": "hello"})[0] == {"state": "pending"}
    assert server.accept(kid) and not server.accept(kid)
    assert get(url) == 404                                  # el código ya no sirve
    assert send(link.secret, link.kid, {"op": "pair", "pub": pub.hex()})[0]["e"] == "unknown"
    sid = send(key, kid, {"op": "hello"})[0]["sid"]
    ok, body = send(key, kid, {"op": "sync", "sid": sid, "q": 1, "since": 0, "epoch": ""})
    assert ok["fresh"]
    assert send(key, kid, None, body)[0]["e"] == "replay"
    assert send(key, kid, {"op": "sync", "sid": "x", "q": 2})[0]["e"] == "session"
    assert send(key, kid, {"op": "exec", "sid": sid, "q": 3})[0]["e"] == "bad"
    got = {}
    t = threading.Thread(target=lambda: got.update(send(key, kid, {"op": "say", "sid": sid, "q": 4, "text": "hola"})[0]))
    t.start()
    call = server.calls.get(timeout=5)
    assert call.op == "say" and call.args["text"] == "hola" and call.phone == kid
    call.reply(ok=True, text="va")
    t.join()
    assert got["text"] == "va"
    assert L.Phones(tmp).items[kid]["key"] == key           # recuerda el teléfono
    again = L.Server(L.Phones(tmp), ChatLog(), PACKAGE)
    assert not again.start()                                # otra ventana de QGIS no le quita el puerto al teléfono
    for _ in range(40):
        send(b"z"*32, kid, {"op": "hello"})
    assert send(key, kid, {"op": "hello"})[0] == {}         # demasiados intentos con clave mala: pausa
    server.bad.clear()
    server.forget(kid)
    assert send(key, kid, {"op": "hello"})[0]["e"] == "unknown" and not L.Phones(tmp).items
    server.stop()
# ---- lo que Windows deja entrar (reglas reales de un equipo con la red marcada como pública)
from owen.core import win_network as W  # noqa: E402
EXE = "C:\\Program Files\\QGIS 4.0.2\\bin\\qgis-bin.exe"
RULE = "v2.31|Action=%s|Active=TRUE|Dir=In|Protocol=%d|Profile=%s|App=C:\\program files\\qgis 4.0.2\\bin\\qgis-bin.exe|Name=QGIS Desktop|"
mine = [W.parse_rule(RULE % row, "TCP Query User{%d}" % i) for i, row in enumerate(
    (("Allow", 6, "Private"), ("Block", 6, "Public"), ("Block", 17, "Public"), ("Allow", 17, "Private")))]
other = W.parse_rule("v2.31|Action=Allow|Active=TRUE|Dir=In|App=C:\\otro.exe|Name=Otro|")
assert other["profiles"] == {"public", "private", "domain"}
assert W.access(mine, EXE, "public") == "block" and W.access(mine, EXE.replace("\\", "/"), "private") == "allow"
assert W.access([other], EXE, "private") == "ask" and W.access(mine, "D:\\otro\\qgis-bin.exe", "private") == "ask"
assert W.blockers(mine, EXE) == ["TCP Query User{1}"] and not W.phone_allowed(mine, EXE)
ours = W.parse_rule("v2.31|Action=Allow|Active=TRUE|Dir=In|Protocol=6|LPort2_10=47811-47820|RA4=LocalSubnet|App=%s|Name=Owen - QField|" % EXE, W.RULE)
assert not W.phone_allowed(mine+[ours], EXE)                    # bloquear gana: por eso se desactiva la regla que estorba
assert W.phone_allowed([r for r in mine if r["name"] != "TCP Query User{1}"]+[ours], EXE)
code = W.script("C:/D'Ana/qgis-bin.exe", list(L.PORTS), ["TCP Query User{1}"])
assert "'C:\\D''Ana\\qgis-bin.exe'" in code and "'47811-47820'" in code and "'LocalSubnet'" in code and '"' not in code and "\n" not in code
assert "-Enabled False" in code and "Remove-NetFirewallRule -Name 'OwenQField'" in code and code.count("Remove-") == 1
assert W.parse_networks('[{"ip":"192.168.1.6","name":"Wi-Fi","kind":0},{"ip":"172.30.218.90","name":"vEthernet (WSL)","kind":null}]') == {
    "192.168.1.6": ("Wi-Fi", "public"), "172.30.218.90": ("vEthernet (WSL)", None)}
assert W.parse_networks('{"ip":"10.0.0.2","name":"Ethernet","kind":1}') == {"10.0.0.2": ("Ethernet", "private")} and W.parse_networks("") == {}
if os.name != "nt":
    assert W.check("192.168.1.6", EXE) == (True, {}) and W.unknown(EXE) is False

print("OK 1 BAD 0")
