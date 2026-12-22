"""Transporte opcional de Telegram. Sólo HTTPS saliente, sin servidor, redirecciones ni registro del token."""
import http.client
import json
import os
import queue
import re
import secrets
import threading


MAX_UPLOAD = 49_000_000        # Telegram admite 50 MB por archivo enviado y 20 MB por archivo recibido
MAX_DOWNLOAD = 20_000_000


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
    return _multipart(body, "photo", "mapa.jpg", "image/jpeg", data)


def _document(body):
    """Un archivo que Owen acaba de crear, ya leído. El nombre no lleva la carpeta."""
    uid, data, name = body.get("chat_id"), body.get("document"), body.get("name")
    if (type(uid) is not int or uid <= 0 or not isinstance(data, bytes) or not 0 < len(data) <= MAX_UPLOAD
            or not isinstance(name, str) or name != os.path.basename(name)):
        raise BotError("invalid")
    return _multipart(body, "document", re.sub(r'[\x00-\x1f"\\]', "_", name), "application/octet-stream", data)


def _multipart(body, field, name, kind, data):
    boundary = "owen"+secrets.token_hex(16)
    sep = ("--"+boundary).encode()
    parts = []
    for key, value in (("chat_id", str(body["chat_id"])), ("caption", str(body.get("caption") or "")[:1000]),
                       ("protect_content", "true" if body.get("protect", True) else "false")):
        if value:
            parts += [sep, ('Content-Disposition: form-data; name="%s"' % key).encode(), b"", value.encode()]
    parts += [sep, ('Content-Disposition: form-data; name="%s"; filename="%s"' % (field, name)).encode(),
              ("Content-Type: "+kind).encode(), b"", data, sep+b"--", b""]
    return b"\r\n".join(parts), "multipart/form-data; boundary="+boundary


def call(token, method, body):
    if not valid_token(token) or method not in ("getMe", "getWebhookInfo", "getUpdates", "sendMessage",
                                                "sendPhoto", "answerCallbackQuery", "sendDocument",
                                                "sendChatAction", "setMyCommands", "getFile"):
        raise BotError("invalid")
    connection = http.client.HTTPSConnection("api.telegram.org",
                                             timeout=180 if method == "sendDocument" else 18)
    try:
        payload, kind = (_photo(body) if method == "sendPhoto" else _document(body) if method == "sendDocument"
                         else (json.dumps(body).encode(), "application/json"))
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


def download(token, path, limit=MAX_DOWNLOAD):
    """Un archivo que el dueño mandó al bot. La ruta la da getFile."""
    if not valid_token(token) or not re.fullmatch(r"[A-Za-z0-9_\-]+(?:/[A-Za-z0-9_\-.]+)+", path) or ".." in path:
        raise BotError("invalid")
    connection = http.client.HTTPSConnection("api.telegram.org", timeout=60)
    try:
        connection.request("GET", "/file/bot"+token+"/"+path, headers={"User-Agent": "Owen-QGIS"})
        reply = connection.getresponse()
        data = reply.read(limit+1) if reply.status == 200 else b""
        if not 0 < len(data) <= limit:
            raise BotError("network")
        return data
    except BotError:
        raise
    except Exception:
        raise BotError("network") from None
    finally:
        connection.close()


def _method(body):
    return next((m for k, m in (("photo", "sendPhoto"), ("document", "sendDocument"), ("action", "sendChatAction"),
                                ("commands", "setMyCommands")) if k in body), "sendMessage")


class Poller:
    """Los trabajadores sólo gestionan HTTP. El hilo de QGIS autoriza, interpreta y revisa.

    `persistent`: el dueño pidió recordar el teléfono. Un corte de red o la suspensión del equipo no cierran la
    conexión, se reintenta hasta que vuelva Internet."""
    def __init__(self, token, request=call, persistent=False, fetcher=download):
        self.events = queue.Queue(maxsize=64)
        self.replies = queue.Queue(maxsize=24)
        self.stop = threading.Event()
        self.done = threading.Event()
        self.persistent = persistent
        self.protect = True
        self.sender = threading.Thread(target=self._deliver, args=(token, request, fetcher), daemon=True)
        self.thread = threading.Thread(target=self._run, args=(token, request), daemon=True)
        self.thread.start()

    def _emit(self, event):
        while not self.stop.is_set():
            try:
                self.events.put(event, timeout=0.2)
                return
            except queue.Full:
                pass

    def _put(self, uid, body):
        if not self.stop.is_set() and type(uid) is int and uid > 0:
            try:
                self.replies.put_nowait(dict(body, chat_id=uid))
                return True
            except queue.Full:
                pass
        return False

    def send(self, uid, text, keyboard=None):
        message = {"text": text, "protect_content": self.protect, "link_preview_options": {"is_disabled": True}}
        if keyboard:
            message["reply_markup"] = {"inline_keyboard": keyboard}
        return self._put(uid, message)

    def send_map(self, uid, jpeg, caption=""):
        return self._put(uid, {"photo": jpeg, "caption": caption, "protect": self.protect})

    def send_file(self, uid, path, caption=""):
        """El archivo se lee al enviarlo, en el hilo de red."""
        return self._put(uid, {"document": path, "name": os.path.basename(path), "caption": caption,
                               "protect": self.protect})

    def typing(self, uid):
        return self._put(uid, {"action": "typing"})

    def menu(self, uid, commands):
        """El menú de órdenes que Telegram muestra al escribir «/», sólo en el chat del dueño."""
        return self._put(uid, {"commands": [{"command": c, "description": d} for c, d in commands],
                               "scope": {"type": "chat", "chat_id": uid}})

    def fetch(self, uid, file_id, tag):
        """Pide un archivo que ya se comprobó que mandó el dueño. Llega como evento («file», tag, bytes o None)."""
        return self._put(uid, {"fetch": file_id, "tag": tag})

    def _deliver(self, token, request, fetcher):
        while not self.stop.is_set() and not self.done.is_set():
            try:
                body = self.replies.get(timeout=0.2)
            except queue.Empty:
                continue
            if "fetch" in body:
                data = None
                try:
                    info = request(token, "getFile", {"file_id": body["fetch"]})
                    data = fetcher(token, info.get("file_path") or "")
                except BotError:
                    pass
                self._emit(("file", (body["tag"], data)))
                continue
            method = _method(body)
            if method == "setMyCommands":
                body.pop("chat_id")
            if method == "sendDocument":
                try:
                    with open(body["document"], "rb") as fh:
                        body["document"] = fh.read(MAX_UPLOAD+1)
                except OSError:
                    self._emit(("lost", None))
                    continue
            for attempt in range(3):
                try:
                    request(token, method, body)
                    break
                except BotError:
                    if method in ("sendChatAction", "setMyCommands"):
                        break
                    if attempt == 2:
                        self._emit(("lost", None))
                    elif self.stop.wait(2**(attempt+1)):
                        return
            del body
            if method != "sendChatAction" and self.stop.wait(1.05):
                return

    def _run(self, token, request):
        try:
            failures = 0
            while not self.stop.is_set():
                try:
                    name, own = self._open(token, request)
                    break
                except BotError as exc:
                    if not self.persistent or str(exc) != "network":
                        raise
                    failures += 1
                    self._emit(("retry", None))
                    self.stop.wait(min(60, 2**failures))
            if self.stop.is_set():
                return
            self.sender.start()
            self._emit(("ready", name))
            offset = 0
            failures = 0
            while not self.stop.is_set():
                try:
                    updates = request(token, "getUpdates", {"allowed_updates": ["message", "callback_query"], "limit": 20,
                                                            "timeout": 10 if self.persistent else 5, "offset": offset})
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
                                        or type(own) is not int or source.get("id") != own):
                                    continue
                            self._emit(("message", update))
                    if failures:
                        self._emit(("online", None))
                    failures = 0
                except BotError as exc:
                    failures += 1
                    error = str(exc)
                    if error == "invalid" or (failures >= 6 if self.persistent and error == "conflict" else
                                              not self.persistent and (error != "network" or failures >= 3)):
                        raise
                    self._emit(("retry", None))
                    self.stop.wait(min(60, 2**failures))
        except Exception as exc:
            error = str(exc) if isinstance(exc, BotError) and str(exc) in ("invalid", "conflict") else "network"
            self._emit(("error", error))
        finally:
            token = None
            self.done.set()
            if self.sender.ident:
                self.sender.join(1)

    def _open(self, token, request):
        me = request(token, "getMe", {})
        name = me.get("username", "")
        if not me.get("is_bot") or not re.fullmatch(r"[A-Za-z0-9_]{3,64}", name):
            raise BotError("invalid")
        if not self.stop.is_set() and request(token, "getWebhookInfo", {}).get("url"):
            raise BotError("conflict")
        return name, me.get("id")
