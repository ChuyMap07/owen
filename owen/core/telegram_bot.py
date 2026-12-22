"""Transporte opcional de Telegram. Sólo HTTPS saliente, sin servidor, redirecciones ni registro del token."""
import http.client
import json
import queue
import re
import secrets
import threading


class BotError(Exception):
    pass


def valid_token(token):
    return bool(re.fullmatch(r"[0-9]{5,20}:[A-Za-z0-9_-]{25,100}", token))


def _photo(body):
    """Genera multipart exclusivamente con una imagen JPEG en memoria. No acepta rutas ni URL."""
    uid, data = body.get("chat_id"), body.get("photo")
    if (type(uid) is not int or uid <= 0 or not isinstance(data, bytes) or len(data) > 2000000
            or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9")):
        raise BotError("invalid")
    boundary = "owen"+secrets.token_hex(16)
    sep = ("--"+boundary).encode()
    parts = [sep, b'Content-Disposition: form-data; name="chat_id"', b"", str(uid).encode(),
             sep, b'Content-Disposition: form-data; name="protect_content"', b"", b"true",
             sep, b'Content-Disposition: form-data; name="photo"; filename="mapa.jpg"',
             b"Content-Type: image/jpeg", b"", data, sep+b"--", b""]
    return b"\r\n".join(parts), "multipart/form-data; boundary="+boundary


def call(token, method, body):
    if not valid_token(token) or method not in ("getMe", "getWebhookInfo", "getUpdates", "sendMessage",
                                                "sendPhoto", "answerCallbackQuery"):
        raise BotError("invalid")
    connection = http.client.HTTPSConnection("api.telegram.org", timeout=18)
    try:
        payload, kind = _photo(body) if method == "sendPhoto" else (json.dumps(body).encode(), "application/json")
        connection.request("POST", "/bot"+token+"/"+method, payload,
                           {"Content-Type": kind, "User-Agent": "Owen-QGIS"})
        reply = connection.getresponse()
        if reply.status in (401, 404):
            raise BotError("invalid")
        if reply.status == 409:
            raise BotError("conflict")
        if reply.status != 200:
            raise BotError("network")
        data = json.loads(reply.read(2_000_000))
        if not isinstance(data, dict) or data.get("ok") is not True or "result" not in data:
            raise BotError("network")
        return data["result"]
    except BotError:
        raise
    except Exception:
        # Las excepciones originales pueden contener la ruta de la API, que incluye la credencial.
        raise BotError("network") from None
    finally:
        connection.close()


class Poller:
    """El trabajador sólo gestiona HTTP. El hilo de QGIS autoriza, interpreta y revisa."""
    def __init__(self, token, request=call):
        self.events = queue.Queue(maxsize=64)
        self.replies = queue.Queue(maxsize=12)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(token, request), daemon=True)
        self.thread.start()

    def _emit(self, event):
        while not self.stop.is_set():
            try:
                self.events.put(event, timeout=0.2)
                return
            except queue.Full:
                pass

    def send(self, uid, text, keyboard=None):
        if not self.stop.is_set() and type(uid) is int and uid > 0:
            try:
                message = {"chat_id": uid, "text": text, "protect_content": True,
                           "link_preview_options": {"is_disabled": True}}
                if keyboard:
                    message["reply_markup"] = {"inline_keyboard": keyboard}
                self.replies.put_nowait(message)
                return True
            except queue.Full:
                pass
        return False

    def send_map(self, uid, jpeg):
        if not self.stop.is_set() and type(uid) is int and uid > 0:
            try:
                self.replies.put_nowait({"chat_id": uid, "photo": jpeg})
                return True
            except queue.Full:
                pass
        return False

    def _run(self, token, request):
        try:
            if self.stop.is_set():
                return
            me = request(token, "getMe", {})
            name = me.get("username", "")
            if not me.get("is_bot") or not re.fullmatch(r"[A-Za-z0-9_]{3,64}", name):
                raise BotError("invalid")
            if self.stop.is_set():
                return
            if request(token, "getWebhookInfo", {}).get("url"):
                raise BotError("conflict")
            self._emit(("ready", name))
            offset = 0
            failures = 0
            while not self.stop.is_set():
                try:
                    while not self.replies.empty() and not self.stop.is_set():
                        body = self.replies.get_nowait()
                        if self.stop.wait(0.05):
                            return
                        request(token, "sendPhoto" if "photo" in body else "sendMessage", body)
                        del body
                        if self.stop.wait(1.05):
                            return
                    if self.stop.is_set():
                        return
                    updates = request(token, "getUpdates", {"allowed_updates": ["message", "callback_query"], "limit": 20,
                                                            "timeout": 5, "offset": offset})
                    if not isinstance(updates, list):
                        raise BotError("network")
                    for update in updates:
                        number = update.get("update_id")
                        if type(number) is int and number >= offset:
                            offset = number+1
                            if "callback_query" in update:
                                q = update["callback_query"]
                                if not isinstance(q, dict) or not isinstance(q.get("id"), str):
                                    continue
                                try:
                                    request(token, "answerCallbackQuery", {"callback_query_id": q["id"]})
                                except BotError:
                                    continue  # No aplicar un botón que Telegram ya no reconoce.
                                msg = q.get("message")
                                source = msg.get("from") if isinstance(msg, dict) else None
                                if (not isinstance(source, dict) or source.get("is_bot") is not True
                                        or type(me.get("id")) is not int or source.get("id") != me["id"]):
                                    continue
                            self._emit(("message", update))
                    if failures:
                        self._emit(("online", None))
                    failures = 0
                except BotError as exc:
                    failures += 1
                    if str(exc) != "network" or failures >= 3:
                        raise
                    self._emit(("retry", None))
                    self.stop.wait(2**failures)
        except Exception as exc:
            error = str(exc) if isinstance(exc, BotError) and str(exc) in ("invalid", "conflict") else "network"
            self._emit(("error", error))
        finally:
            token = None
