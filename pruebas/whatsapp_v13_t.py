"""Simula la entrega firmada de Meta, el flujo WSGI y el cliente del complemento sin red."""
from io import BytesIO
import hashlib
import hmac
import json
from threading import Event
from unittest.mock import patch

from integraciones.whatsapp.puente import Bridge, Config, respond
from owen.core import whatsapp as wa
from owen.core.mobile import Session

env = dict(WA_ACCOUNT_ID="111111", WA_PHONE_ID="222222", WA_SENDER="33333333",
           META_APP_SECRET="s"*32, WA_ACCESS_TOKEN="a"*64, WA_VERIFY_TOKEN="v"*43, OWEN_BRIDGE_KEY="z"*43)
cfg = Config(env)
clock = [2000]
sent = []
done = Event()


def deliver(config, text):
    sent.append((config.sender, text))
    done.set()
    return True


app = Bridge(cfg, deliver, clock=lambda: clock[0])
uri = "https://example.org"
assert wa.valid(uri, cfg.key)
for address in ("http://example.org", uri+"/x", uri+"?token", uri+"#x", uri+"@other.example", uri+":99999"):
    assert not wa.valid(address, cfg.key)
for name in env:
    try:
        Config(dict(env, **{name: ""}))
        raise AssertionError
    except ValueError:
        pass


def request(path, data, key=cfg.key, sign=True, query=None):
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    signature = hmac.new(cfg.secret.encode(), raw, hashlib.sha256).hexdigest()
    status = []
    body = b"".join(app({"PATH_INFO": path, "REQUEST_METHOD": "GET" if query is not None else "POST",
                         "QUERY_STRING": query, "CONTENT_LENGTH": str(len(raw)), "wsgi.input": BytesIO(raw),
                         "HTTP_X_HUB_SIGNATURE_256": "sha256."+signature if not sign else "sha256="+signature,
                         "HTTP_AUTHORIZATION": "Bearer "+key},
                        lambda code, _: status.append(int(code[:3]))))
    return status[0], body.decode() if query is not None else json.loads(body)


def webhook(mid, text="/estado", phone=cfg.phone, account=cfg.account, sign=True, **extra):
    msg = {"from": cfg.sender, "id": mid, "timestamp": str(clock[0]), "type": "text", "text": {"body": text}}
    msg.update(extra)
    value = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": phone}, "messages": [msg]}
    changes = [{"field": "messages", "value": value}]
    return request("/webhook", {"object": "whatsapp_business_account", "entry": [{"id": account,
                    "changes": changes}]}, sign=sign)[0]


query = "hub.mode=subscribe&hub.challenge=abc123&hub.verify_token="
assert request("/webhook", {}, query=query+cfg.verify) == (200, "abc123")
assert request("/webhook", {}, query=query+"x")[0] == 403
assert request("/webhook", b"{")[0] == 400
assert request("/webhook", b"x"*1048577)[0] == 413
assert webhook("1") == 200 and not app.pending
sid = {"session": "f"*48}
assert request("/v1/open", sid, key=cfg.verify)[0] == 401
assert request("/v1/open", sid) == (200, {"version": 1, "suffix": "3333"})
assert request("/v1/open", {"session": "1"*48})[0] == 409
assert webhook("1", sign=False) == 403
for extra in ({"phone": "111111"}, {"account": "222222"}, {"from": "44444444"}, {"group_id": "g"},
              {"type": "image"}, {"context": {"forwarded": True}}, {"timestamp": "1800"}, {"referral": {}}):
    assert webhook("1", **extra) == 200 and not app.pending
assert request("/v1/reply", dict(sid, text="ok"))[0] == 403
assert webhook("1") == webhook("1") == 200 and len(app.pending) == 1
first = request("/v1/poll", dict(sid, ack=0))
assert first == request("/v1/poll", dict(sid, ack=0))
assert first == (200, {"updates": [{"update_id": 1, "text": "/estado", "date": 2000}]})
assert request("/v1/poll", dict(sid, ack=1)) == (200, {"updates": []})
assert request("/v1/reply", dict(sid, text="ok", to="000000"))[0] == 400 and not sent
clock[0] += 46
assert request("/v1/poll", dict(sid, ack=1))[0] == 409 and not app.client
app.cfg = Config(dict(env, WA_SENDER="MX.1928374655"))
assert request("/v1/open", sid)[0] == 200
assert webhook("2") == 200 and not app.pending
assert webhook("2", from_user_id=app.cfg.sender) == 200 and len(app.pending) == 1
assert request("/v1/close", sid)[0] == 200 and not app.pending
assert request("/v1/open", sid)[0] == 200
point = dict(latitude=26.08155, longitude=-98.295, name="Privado", address="Privada", url="https://example.org")
for bad in (None, {}, dict(point, latitude=True), dict(point, longitude="0"), dict(point, latitude=-91),
            dict(point, longitude=181), dict(point, latitude=float("nan")), dict(point, longitude=float("inf"))):
    assert webhook("loc", type="location", location=bad, from_user_id=app.cfg.sender) == 200 and not app.pending
for extra in ({"type": "live_location"}, {"group_id": "a"}, {"context": {"forwarded": True}},
              {"from_user_id": "MX.000000"}):
    data = dict({"type": "location", "location": point, "from_user_id": app.cfg.sender}, **extra)
    assert webhook("loc", **data) == 200 and not app.pending
for _ in range(2):
    assert webhook("loc", type="location", location=point, from_user_id=app.cfg.sender) == 200
assert list(app.pending) == [{"date": clock[0], "update_id": 1, "text": "/punto 26.08155000 -98.29500000"}]
assert request("/v1/close", sid)[0] == 200 and not app.pending
for config, field in ((cfg, "to"), (app.cfg, "recipient")):
    with patch("http.client.HTTPSConnection") as fake:
        conn = fake.return_value
        conn.getresponse.return_value.status = 200
        conn.getresponse.return_value.read.return_value = b'{"messages":[{}]}'
        assert respond(config, "Listo")
        verb, path, raw, headers = conn.request.call_args[0]
        assert verb == "POST" and path.endswith("/222222/messages")
        assert json.loads(raw)[field] == config.sender and config.access not in path+raw.decode()
        assert headers["Authorization"] == "Bearer "+config.access
app.cfg = cfg
session = Session(lambda: clock[0], whatsapp=True)


def local(address, key, route, data):
    code, result = request("/v1/"+route, data, key)
    assert address == uri and code == 200
    if route == "open":
        assert webhook("3", "/vincular "+session.code) == 200
    return result


client = wa.Poller(uri, cfg.key, call=local)
try:
    assert client.events.get(timeout=3) == ("ready", "3333")
    kind, update = client.events.get(timeout=3)
    assert kind == "message" and session.receive(update) == "pair" and session.approve()
    assert not client.send("other", "no")
    assert client.send(session.owner, "listo") and done.wait(6)
    assert sent == [(cfg.sender, "listo")]
finally:
    client.stop.set()
    client.thread.join(3)
assert not app.client and not client.thread.is_alive()
print("OK 1 BAD 0")
