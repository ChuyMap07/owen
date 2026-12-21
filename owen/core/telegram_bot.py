"""Transporte opcional de Telegram. Sólo HTTPS saliente, sin servidor, redirecciones ni registro del token."""
import http.client
import json
import queue
import re
import threading


class BotError(Exception):
    pass


def valid_token(token):
    return bool(re.fullmatch(r"[0-9]{5,20}:[A-Za-z0-9_-]{25,100}", token))


def call(token, method, body):
    if not valid_token(token) or method not in ("getMe", "getWebhookInfo", "getUpdates", "sendMessage"):
        raise BotError("invalid")
    connection = http.client.HTTPSConnection("api.telegram.org", timeout=18)
    try:
        connection.request("POST", "/bot"+token+"/"+method, json.dumps(body).encode(),
                           {"Content-Type": "application/json", "User-Agent": "Owen-QGIS"})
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

    def send(self, uid, text):
        if not self.stop.is_set() and type(uid) is int and uid > 0:
            try:
                self.replies.put_nowait({"chat_id": uid, "text": text, "protect_content": True,
                                         "link_preview_options": {"is_disabled": True}})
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
                        request(token, "sendMessage", body)
                        if self.stop.wait(1.05):
                            return
                    if self.stop.is_set():
                        return
                    updates = request(token, "getUpdates", {"allowed_updates": ["message"], "limit": 20,
                                                            "timeout": 5, "offset": offset})
                    if not isinstance(updates, list):
                        raise BotError("network")
                    for update in updates:
                        number = update.get("update_id")
                        if type(number) is int and number >= offset:
                            offset = number+1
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
