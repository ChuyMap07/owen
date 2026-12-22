"""Cliente del puente personal. La aplicación de Meta y sus secretos se quedan en el servidor."""
import http.client
import json
import queue
import re
import secrets
import threading
from urllib.parse import urlsplit


class BridgeError(Exception):
    pass


def valid(address, key):
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", key):
        return False
    if not re.fullmatch(r"https://[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+(?::[0-9]{1,5})?/?", address):
        return False
    try:
        return urlsplit(address).port != 0
    except ValueError:
        return False


def request(address, key, route, data):
    if not valid(address, key) or route not in ("open", "poll", "reply", "close"):
        raise BridgeError("invalid")
    uri = urlsplit(address)
    conn = http.client.HTTPSConnection(uri.hostname, uri.port or 443, timeout=15)
    try:
        conn.request("POST", "/v1/"+route, json.dumps(data).encode(), {
            "Authorization": "Bearer "+key, "Content-Type": "application/json", "User-Agent": "Owen-QGIS"})
        res = conn.getresponse()
        if res.status != 200:
            raise BridgeError({401: "invalid", 409: "conflict"}.get(res.status, "network"))
        body = json.loads(res.read(400000))
        if not isinstance(body, dict):
            raise BridgeError("network")
        return body
    except BridgeError:
        raise
    except Exception:
        raise BridgeError("network") from None
    finally:
        conn.close()


class Poller:
    def __init__(self, address, key, call=request):
        self.events = queue.Queue(maxsize=64)
        self.replies = queue.Queue(maxsize=12)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(address, key, call), daemon=True)
        self.thread.start()

    def _emit(self, kind, data):
        while not self.stop.is_set():
            try:
                self.events.put((kind, data), timeout=0.2)
                break
            except queue.Full:
                pass

    def send(self, owner, text):
        if owner == "whatsapp" and not self.stop.is_set():
            try:
                self.replies.put_nowait(text)
                return True
            except queue.Full:
                pass
        return False

    def _run(self, address, key, call):
        session = secrets.token_hex(24)
        opened = False
        ack = failures = 0
        try:
            if self.stop.is_set():
                return
            info = call(address, key, "open", {"session": session})
            opened = True
            suffix = info.get("suffix")
            if info.get("version") != 1 or not isinstance(suffix, str) or not re.fullmatch(r"[A-Za-z0-9.]{4}", suffix):
                raise BridgeError("invalid")
            self._emit("ready", suffix)
            while not self.stop.is_set():
                try:
                    result = call(address, key, "poll", {"session": session, "ack": ack})
                    if not isinstance(result.get("updates"), list):
                        raise BridgeError("network")
                    for msg in result["updates"]:
                        if not isinstance(msg, dict) or type(msg.get("update_id")) is not int:
                            raise BridgeError("network")
                        if msg["update_id"] > ack:
                            self._emit("message", msg)
                            ack = msg["update_id"]
                    if failures:
                        self._emit("online", None)
                    failures = 0
                except BridgeError as exc:
                    failures += 1
                    if str(exc) != "network" or failures >= 3:
                        raise
                    self._emit("retry", None)
                    self.stop.wait(2**failures)
                    continue
                # No reintentar envíos ante respuesta incierta ni duplicar notificaciones.
                for _ in range(2):
                    if self.stop.is_set() or self.replies.empty():
                        break
                    text = self.replies.get_nowait()
                    if not call(address, key, "reply", {"session": session, "text": text}).get("sent"):
                        raise BridgeError("network")
                    if self.stop.wait(1):
                        break
                self.stop.wait(2)
        except Exception as exc:
            code = str(exc) if isinstance(exc, BridgeError) and str(exc) in ("invalid", "conflict") else "network"
            self._emit("error", code)
        finally:
            if opened:
                try:
                    call(address, key, "close", {"session": session})
                except Exception:
                    pass  # El puente caduca la sesión si se pierde la red.
