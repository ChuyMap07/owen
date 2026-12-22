"""Control desde el teléfono, sin QGIS ni Internet: QR, conexión persistente, permisos, archivos y frases."""
import hashlib
import os
import tempfile
import time
from pathlib import Path

from owen.core import mobile, phone_link, qr, remote_full as full, telegram_bot as bot

FAKE = "345678"+":"+"x"*30
bad = 0


def check(name, ok):
    global bad
    if not ok:
        bad += 1
        print("MAL", name)


# QR: huella de una matriz que se leyó con un lector independiente (zxing) al escribir el módulo.
grid = qr.matrix("https://t.me/OwenChuyBot?start=ab12cd34ef56")
check("qr", hashlib.sha256("".join("01"[c] for r in grid for c in r).encode()).hexdigest()[:16] == "01f71220d9f2066f")
check("qr sin huecos", all(c in (True, False) for r in grid for c in r))

# Sesión: vincular por el enlace, permisos apagados y duración.
now = [1000]


def msg(n, uid=7, date=None, **extra):
    m = {"from": {"id": uid, "is_bot": False}, "chat": {"id": uid, "type": "private"},
         "date": now[0] if date is None else date}
    return {"update_id": n, "message": dict(m, **extra)}


s = mobile.Session(lambda: now[0])
check("código ajeno", s.receive(msg(1, text="/start abc")) is None and not s.candidate)
check("enlace", s.receive(msg(2, text="/start "+s.code)) == "pair")
s.approve(remote=True)
check("sencillo", not s.full and not s.keep and s.remote_until == 4600)
check("sin órdenes completas", s.receive(msg(3, text="/proyectos")) == "help")
now[0] = 5000
s.expire()
check("caduca", s.closed)

rec = {"owner": 7, "full": True, "share_map": True, "field": True, "share_files": True}
s = mobile.Session.restore(rec, lambda: now[0])
now[0] += 10**7
s.expire()
check("recordado no caduca", not s.closed and s.full and s.keep and s.share_answers)
check("extraño", s.receive(msg(1, uid=8, text="hola")) is None and s.receive(msg(2, uid=8, date=5, text="x")) is None
      and not s.late)
check("atrasado", s.receive(msg(3, date=now[0]-4000, text="Lista las capas")) == "late" and s.late == 1 and not s.orders)
check("órdenes", [s.receive(msg(4+i, text=t)) for i, t in enumerate(
    ("/proyectos", "/deshacer", "/archivos", "/punto 1 2 nota", "/nota hola", "haz un mapa"))]
      == ["proyectos", "deshacer", "archivos", "field", "field", "queued"])
place = {"latitude": 19.4, "longitude": -99.1}
check("ubicación", s.receive(msg(20, location=place)) == "media")
check("reenviada", s.receive(msg(21, location=place, forward_origin={})) is None)
check("en vivo", s.receive(msg(22, location=dict(place, live_period=60))) is None)
check("fuera de rango", mobile.media({"location": {"latitude": 95, "longitude": 0}}) is None)
check("archivo cualquiera", mobile.media({"document": {"file_id": "a", "mime_type": "application/x-msdownload"}}) is None)
check("foto grande", mobile.media({"photo": [{"file_id": "a", "width": 1}, {"file_id": "b", "width": 9}]})["file"] == "b")


def tap(n, data, uid=7):
    return {"update_id": n, "callback_query": {"from": {"id": uid, "is_bot": False}, "data": data, "message": {
        "chat": {"id": 7, "type": "private"}, "date": now[0]}}}


check("botones", s.receive(tap(30, "ow:go:map")) == "button" and s.receive(tap(31, "ow:pr:"+"a"*12)) == "button"
      and s.receive(tap(32, "ow:go:map", 8)) is None and s.receive(tap(33, "ow:go:otra")) is None)
s.full = False
check("botones sólo en completo", s.receive(tap(34, "ow:go:map")) is None)

# Teléfono recordado.
if os.name != "nt":
    with tempfile.TemporaryDirectory() as d:
        phone_link.save(d, FAKE, 7, rec)
        check("recordar", phone_link.load(d)["token"] == FAKE and phone_link.load(d)["awake"] is False)
        phone_link.save(d, FAKE, 9, {})
        check("reemplazar", phone_link.load(d)["owner"] == 9 and os.listdir(d) == [phone_link.FILE])
        Path(d, phone_link.FILE).write_text('{"owner": "x", "token": "@@"}')
        check("dañado", phone_link.load(d) is None)
        phone_link.forget(d)
        phone_link.forget(d)
        check("olvidar", phone_link.load(d) is None and not os.listdir(d))

# Transporte: un corte no cierra la conexión recordada y un token revocado sí.
for path in ("../x", "a/../b", "a", "https://otro.org/x", "a/b?c", "/a/b"):
    try:
        bot.download(FAKE, path)
        check("ruta "+path, False)
    except bot.BotError as exc:
        check("ruta "+path, str(exc) == "invalid")
calls, sent = [], []


def flaky(token, method, body):
    calls.append(method)
    if method == "getMe":
        if len(calls) == 1:
            raise bot.BotError("network")
        return {"is_bot": True, "username": "PruebaBot", "id": 3}
    if method == "getUpdates":
        n = calls.count(method)
        if n == 1:
            raise bot.BotError("network")
        if n > 30:
            raise bot.BotError("invalid")
        time.sleep(.05)
        return []
    if method == "getFile":
        return {"file_path": "voice/a.oga"}
    if method != "getWebhookInfo":
        sent.append((method, body))
    return {}


with tempfile.TemporaryDirectory() as d:
    file = Path(d, "mapa.pdf")
    file.write_bytes(b"%PDF")
    p = bot.Poller(FAKE, flaky, persistent=True, fetcher=lambda t, path: path.encode())
    p.protect = False
    p.menu(7, [("mapa", "Ver")])
    p.send_file(7, str(file))
    p.fetch(7, "id", "nota")
    p.send(7, "listo")
    p.thread.join(25)
    events = []
    while not p.events.empty():
        events.append(p.events.get_nowait())
kinds = [e[0] for e in events]
check("reintenta", kinds[0] == "retry" and kinds.count("ready") == 1 and "online" in kinds and kinds[-1] == "error"
      and events[-1][1] == "invalid")
check("archivo recibido", ("file", ("nota", b"voice/a.oga")) in events)
check("envíos", [m for m, _b in sent] == ["setMyCommands", "sendDocument", "sendMessage"]
      and sent[1][1]["document"] == b"%PDF" and sent[1][1]["name"] == "mapa.pdf" and "chat_id" not in sent[0][1])
payload, kind = bot._document({"chat_id": 7, "document": b"abc", "name": 'a"b.pdf', "protect": False})
check("multipart", b'filename="a_b.pdf"' in payload and b"\r\n\r\nfalse\r\n" in payload and kind.startswith("multipart"))
for body in ({"chat_id": 7, "document": "C:/x.pdf", "name": "x.pdf"}, {"chat_id": 7, "document": b"a", "name": "a/x"},
             {"chat_id": 7, "document": b"", "name": "x"}):
    try:
        bot._document(body)
        check("documento", False)
    except bot.BotError:
        pass

# Frases.
for text, want in {
    "Mándame el mapa": ("map",), "¿Cómo va el mapa?": ("map",), "envíame los archivos": ("files",),
    "pásame el pdf": ("layout", "", "pdf"), "Mándame el layout Pendientes en PNG": ("layout", "pendientes", "png"),
    "mándame la capa Municipios de Colima en KML": ("layer", "municipios de colima", "kml"),
    "mándame la capa ríos": ("layer", "rios", "gpkg"), "manda el mapa de pendientes": None, "haz un mapa": None,
    "exporta la capa ríos a KML": None,
}.items():
    check(text, full.send_intent(text) == want)
check("sí y no", [full.reply_to_plan(t) for t in ("Sí, hazlo", "Dale!", "no", "Mejor no.", "no quiero ríos", "haz otro")]
      == ["ok", "ok", "cancel", "cancel", None, None])

# Al teléfono no van carpetas ni credenciales.
text = full.clean("Guardé 'x' en D:/Descargas/mis mapas/uno dos.pdf. **Listo** en C:\\Users\\ana\\INEGI, y en "
                  "/home/ana/x.csv. Ver https://a.org/home/x "+FAKE)
check("sin carpetas", "Descargas" not in text and "ana" not in text and "uno dos.pdf" in text and "x.csv" in text
      and "https://a.org/home/x" in text and FAKE not in text and "**" not in text)
with tempfile.TemporaryDirectory() as d:
    names = {n: str(Path(d, n)) for n in ("a.pdf", "b.gpkg", "c.gpkg", "d.exe")}
    for n in names.values():
        Path(n).write_bytes(b"1")
    auto, rest = full.files_of([
        {"tool": "export_layout", "ok": True, "result": {"path": names["a.pdf"]}},
        {"tool": "download_census", "ok": True, "result": {"files": [names["b.gpkg"], names["d.exe"], "x.pdf"]}},
        {"tool": "export_layer", "ok": True, "result": {"path": names["c.gpkg"]}},
        {"tool": "export_layer", "ok": False, "error": "x"}])
    check("archivos", auto == [names["a.pdf"], names["c.gpkg"]] and rest == [names["b.gpkg"]])
print("OK 1 BAD %d" % bad)
