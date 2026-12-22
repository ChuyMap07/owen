"""Mensajes sintéticos y servidor simulado. La batería no accede a Internet."""
from unittest.mock import patch
from owen.core import telegram_bot as bot
from owen.core.mobile import Session

now = [2000]
session = Session(lambda: now[0])


def update(i, text, uid=7, **extra):
    m = {"from": {"id": uid, "is_bot": False}, "chat": {"id": uid, "type": "private"},
         "date": now[0], "text": text}
    m.update(extra)
    return {"update_id": i, "message": m}


pair = "/vincular "+session.code
for i, attrs in enumerate([{"date": 1999}, {"chat": {"type": "group", "id": 7}},
                           {"from": {"is_bot": True, "id": 7}}, {"via_bot": {}}, {"forward_origin": {}},
                           {"chat": {"type": "private", "id": 9}}]):
    assert not session.receive(update(i, pair, **attrs))
assert not session.approve() and not session.receive(update(8, "hola"))
assert session.receive(update(10, pair)) == "pair" and not session.code
assert not session.receive(update(11, pair, uid=9))
assert not session.receive(update(12, "haz un mapa"))
assert session.approve() and session.owner == 7
assert not session.receive(update(13, "/capas", uid=9))
assert session.receive(update(14, "/capas")) == "private"
assert session.receive(update(15, "haz un mapa")) == "queued"
assert not session.receive(update(15, "haz un mapa"))
assert not session.receive(update(16, "haz un mapa\n/otro"))
assert not session.receive(update(17, "x"*801))
assert not session.receive(update(18, "hola\u202eadios"))
assert session.receive(update(19, "/owen busca hospitales")) == "queued"
assert len(session.orders) == 2 and session.orders[-1].text == "busca hospitales"
now[0] += 901
session.expire()
assert not session.orders
for i in range(20, 30):
    assert session.receive(update(i, "analiza")) == "queued"
assert session.receive(update(30, "una más")) == "full"
assert session.receive(update(31, "/cancelar")) == "clear" and not session.orders
assert session.receive(update(32, "/desconectar")) == "stop" and session.closed
late = Session(lambda: now[0])
now[0] += 301
assert not late.receive(update(1, "/vincular "+late.code)) and late.closed
fake = "345678"+":"+"x"*30
assert bot.valid_token(fake) and not bot.valid_token(fake+"/ruta")
assert session.owner is None and not session.orders


with patch.object(bot.http.client, "HTTPSConnection") as constructor:
    req = constructor.return_value
    req.request.side_effect = OSError(fake)
    try:
        bot.call(fake, "getMe", {})
        raise AssertionError
    except bot.BotError as exc:
        assert str(exc) == "network" and fake not in str(exc)
    req.request.side_effect = None
    req.getresponse.return_value.status = 302
    try:
        bot.call(fake, "getUpdates", {})
        raise AssertionError
    except bot.BotError:
        pass
    assert req.request.call_count == 2 and constructor.call_args[0][0] == "api.telegram.org"
    req.getresponse.return_value.status = 200
    req.getresponse.return_value.read.return_value = b'{"ok":true,"result":{}}'
    raw = b"\xff\xd8prueba\xff\xd9"
    assert bot.call(fake, "sendPhoto", {"chat_id": 10, "photo": raw}) == {}
    verb, path, payload, headers = req.request.call_args[0]
    assert verb == "POST" and path.endswith("/sendPhoto") and raw in payload
    assert headers["Content-Type"].startswith("multipart/form-data; boundary=")
    assert b'name="protect_content"\r\n\r\ntrue' in payload and b'name="chat_id"\r\n\r\n10' in payload
    for invalid in ("mapa.jpg", "https://example.org/mapa.jpg", b"x", b"\xff\xd8"+b"x"*2000000+b"\xff\xd9"):
        try:
            bot.call(fake, "sendPhoto", {"chat_id": 10, "photo": invalid})
            raise AssertionError
        except bot.BotError:
            pass
    assert req.request.call_count == 3


def conflict(token, method, body):
    return {"getMe": {"is_bot": True, "username": "PruebaBot"}, "getWebhookInfo": {"url": "ocupado"}}[method]


poll = bot.Poller(fake, conflict)
assert poll.events.get(timeout=3) == ("error", "conflict")
poll.thread.join(3)
assert not poll.thread.is_alive()
calls = []


def local(token, method, body):
    if method == "getUpdates":
        calls.append(body["offset"])
        if len(calls) == 1:
            return [update(182, "prueba"), update(182, "prueba")]
        raise bot.BotError("conflict")
    return conflict(token, method, body) if method == "getMe" else {}


poll = bot.Poller(fake, local)
poll.thread.join(3)
assert calls == [0, 183] and [poll.events.get_nowait()[0] for i in range(3)] == ["ready", "message", "error"]
print("OK 1 BAD 0")
