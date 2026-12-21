"""Puente WSGI para una instalación de Owen y un remitente autorizado.

Ejecutar en un único proceso detrás de HTTPS. No importa QGIS ni conoce el proyecto.
"""
from collections import deque
import hashlib
import hmac
import http.client
import json
import os
import re
import threading
import time
from urllib.parse import parse_qs


def _valid(value, pattern):
    return isinstance(value, str) and bool(re.fullmatch(pattern, value))


class Config:
    def __init__(self, env):
        def read(name, pattern):
            value = env.get(name)
            if not _valid(value, pattern):
                raise ValueError("Revisa la variable "+name)
            return value

        self.account = read("WA_ACCOUNT_ID", r"[0-9]{5,24}")
        self.phone = read("WA_PHONE_ID", r"[0-9]{5,24}")
        self.sender = read("WA_SENDER", r"(?:[0-9]{6,16}|[A-Z]{2}\.[A-Za-z0-9]{1,128})")
        self.secret = read("META_APP_SECRET", r"[A-Za-z0-9_-]{24,256}")
        self.access = read("WA_ACCESS_TOKEN", r"[!-~]{32,4096}")
        self.verify = read("WA_VERIFY_TOKEN", r"[A-Za-z0-9_-]{32,128}")
        self.key = read("OWEN_BRIDGE_KEY", r"[A-Za-z0-9_-]{32,128}")
        if len({self.key, self.secret, self.access, self.verify}) != 4:
            raise ValueError("Las cuatro credenciales deben ser distintas.")
        self.version = env.get("WA_GRAPH_VERSION", "v27.0")
        if not _valid(self.version, r"v[0-9]{2}\.[0-9]"):
            raise ValueError("Revisa WA_GRAPH_VERSION")


def respond(cfg, text):
    """Nunca acepta un destinatario, ruta o URL elegidos por el cliente."""
    body = {"messaging_product": "whatsapp", "recipient_type": "individual", "type": "text",
            "text": {"body": text, "preview_url": False}}
    body["recipient" if "." in cfg.sender else "to"] = cfg.sender
    conn = http.client.HTTPSConnection("graph.facebook.com", timeout=10)
    try:
        conn.request("POST", "/%s/%s/messages" % (cfg.version, cfg.phone), json.dumps(body).encode(),
                     {"Authorization": "Bearer "+cfg.access, "Content-Type": "application/json"})
        reply = conn.getresponse()
        return reply.status == 200 and bool(json.loads(reply.read(65536)).get("messages"))
    finally:
        conn.close()


def _objects(items):
    if isinstance(items, list):
        yield from (x for x in items if isinstance(x, dict))


def content(message):
    kind = message.get("type")
    if kind == "text" and isinstance(message.get("text"), dict):
        return message["text"].get("body")
    if kind != "location" or not isinstance(message.get("location"), dict):
        return None
    # Sólo coordenadas estáticas. Nunca reenviar nombres, direcciones, URL ni descripciones.
    point = message["location"]
    lat, lon = point.get("latitude"), point.get("longitude")
    if (type(lat) in (int, float) and type(lon) in (int, float)
            and -90 <= lat <= 90 and -180 <= lon <= 180):
        return "/punto %.8f %.8f" % (lat, lon)


def messages(payload, cfg):
    if payload.get("object") != "whatsapp_business_account":
        return
    for entry in _objects(payload.get("entry")):
        if entry.get("id") != cfg.account:
            continue
        for change in _objects(entry.get("changes")):
            data = change.get("value")
            if change.get("field") != "messages" or not isinstance(data, dict):
                continue
            meta = data.get("metadata")
            if (data.get("messaging_product") != "whatsapp" or not isinstance(meta, dict)
                    or meta.get("phone_number_id") != cfg.phone or "group_id" in data):
                continue
            for msg in _objects(data.get("messages")):
                sender = msg.get("from_user_id" if "." in cfg.sender else "from")
                ctx = msg.get("context", {})
                if (sender != cfg.sender or "group_id" in msg
                        or not isinstance(ctx, dict) or ctx.get("forwarded") or ctx.get("frequently_forwarded")
                        or "referral" in msg):
                    continue
                mid, stamp, text = msg.get("id"), msg.get("timestamp"), content(msg)
                if (_valid(mid, r"[!-~]{1,512}") and _valid(stamp, r"[0-9]{1,12}")
                        and isinstance(text, str) and 1 <= len(text) <= 800):
                    yield mid, int(stamp), text


class Bridge:
    def __init__(self, config, deliver=respond, clock=time.time):
        self.cfg, self.deliver, self.clock = config, deliver, clock
        self.lock = threading.Lock()
        self.seen = {}
        self.reset()

    def reset(self):
        self.client = None
        self.until = self.started = self.last_inbound = self.sequence = 0
        self.pending = deque()

    def expire(self):
        now = self.clock()
        if self.until and now >= self.until:
            self.reset()
        while self.pending and self.pending[0]["date"] < now-120:
            self.pending.popleft()
        self.seen = {k: deadline for k, deadline in self.seen.items() if deadline > now}

    def accept(self, payload):
        with self.lock:
            self.expire()
            if not self.client:
                return 200, {}
            now = int(self.clock())
            for mid, stamp, text in messages(payload, self.cfg):
                if mid in self.seen or not max(now-120, self.started) <= stamp <= now+30:
                    continue
                if len(self.pending) >= 32 or len(self.seen) >= 1024:
                    return 503, {}
                self.seen[mid] = now+180
                self.sequence += 1
                self.pending.append({"update_id": self.sequence, "date": stamp, "text": text})
                self.last_inbound = now
        return 200, {}

    def desktop(self, route, data):
        client = data.get("session")
        if not _valid(client, r"[a-f0-9]{48}"):
            return 400, {}
        with self.lock:
            self.expire()
            now = self.clock()
            if route == "/v1/open" and not self.client:
                self.client, self.started = client, int(now)
            if not self.client or not hmac.compare_digest(client, self.client):
                return 409, {}
            if route == "/v1/close":
                self.reset()
                return 200, {}
            if route == "/v1/open":
                self.until = now+45
                return 200, {"version": 1, "suffix": self.cfg.sender[-4:]}
            if route == "/v1/poll":
                ack = data.get("ack")
                if type(ack) is not int or not 0 <= ack <= self.sequence:
                    return 400, {}
                self.until = now+45
                while self.pending and self.pending[0]["update_id"] <= ack:
                    self.pending.popleft()
                return 200, {"updates": list(self.pending)}
            if route != "/v1/reply":
                return 404, {}
            text = data.get("text")
            if set(data) != {"session", "text"} or not isinstance(text, str) or not 1 <= len(text) <= 800:
                return 400, {}
            if not self.last_inbound or now-self.last_inbound > 1200:
                return 403, {}
        try:
            if self.deliver(self.cfg, text):
                return 200, {"sent": True}
        except Exception:
            pass
        return 502, {}

    def dispatch(self, env):
        route, method = env.get("PATH_INFO"), env.get("REQUEST_METHOD")
        webhook = route == "/webhook"
        if webhook and method == "GET":
            args = parse_qs(env.get("QUERY_STRING", ""), max_num_fields=8)
            token = args.get("hub.verify_token", [""])[0]
            challenge = args.get("hub.challenge", [""])[0]
            if (args.get("hub.mode") == ["subscribe"] and _valid(challenge, r"[A-Za-z0-9_-]{1,256}")
                    and hmac.compare_digest(self.cfg.verify.encode(), token.encode())):
                return 200, challenge
            return 403, {}
        if method != "POST" or route not in ("/webhook", "/v1/open", "/v1/poll", "/v1/close", "/v1/reply"):
            return 404, {}
        if not webhook and not hmac.compare_digest(("Bearer "+self.cfg.key).encode(),
                                                  env.get("HTTP_AUTHORIZATION", "").encode()):
            return 401, {}
        size = int(env.get("CONTENT_LENGTH") or 0)
        if not 0 < size <= (1048576 if webhook else 8192):
            return 413, {}
        raw = env["wsgi.input"].read(size)
        if webhook:
            expected = "sha256="+hmac.new(self.cfg.secret.encode(), raw, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected.encode(), env.get("HTTP_X_HUB_SIGNATURE_256", "").encode()):
                return 403, {}
        data = json.loads(raw)
        if not isinstance(data, dict) or len(raw) != size:
            return 400, {}
        return self.accept(data) if webhook else self.desktop(route, data)

    def __call__(self, env, start_response):
        from http import HTTPStatus
        try:
            code, data = self.dispatch(env)
        except (ValueError, TypeError, RecursionError):
            code, data = 400, {}
        except Exception:
            code, data = 500, {}
        plain = isinstance(data, str)
        body = (data if plain else json.dumps(data)).encode()
        start_response("%d %s" % (code, HTTPStatus(code).phrase), [
            ("Content-Type", "text/plain" if plain else "application/json"),
            ("Content-Length", str(len(body))), ("Cache-Control", "no-store")])
        return [body]


if __name__ == "__main__":
    from waitress import serve
    app = Bridge(Config(os.environ))

    def cleanup():
        while True:
            time.sleep(10)
            with app.lock:
                app.expire()

    threading.Thread(target=cleanup, daemon=True).start()
    serve(app, host=os.getenv("OWEN_BIND", "127.0.0.1"), port=int(os.getenv("PORT", "8080")),
          threads=4, max_request_body_size=1048576, expose_tracebacks=False)
