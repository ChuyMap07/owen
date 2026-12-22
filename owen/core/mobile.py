"""Protocolo de una sesión privada. Los textos libres nunca se ejecutan aquí."""
from collections import deque
from dataclasses import dataclass
import hmac
import math
import re
import secrets
import time
import unicodedata

PAIR_SECONDS = 300
ORDER_SECONDS = 900
MAX_ORDERS = 10
REMOTE_SECONDS = 3600
WA_PANELS = ("/sitios", "/fuentes", "/complementos", "/comparar")


def coordinates(command):
    parts = command.split()
    if len(parts) == 3 and all(re.fullmatch(r"[+-]?(?:[0-9]{1,3}(?:\.[0-9]{1,14})?|\.[0-9]{1,14})", s)
                               for s in parts[1:]):
        lat, lon = map(float, parts[1:])
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon
    raise ValueError


@dataclass(frozen=True)
class Order:
    number: int
    text: str
    expires: float


def _recent_text(text, date, now, start):
    if (type(date) is int and max(start, now-120) <= date <= now+30 and
            isinstance(text, str) and len(text) <= 800 and text.strip() and
            not any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") for c in text)):
        return text.strip()


def private_sender(message):
    """Quién escribe, sólo si es una persona en su chat privado, sin reenvíos ni autores delegados."""
    if not isinstance(message, dict):
        return None
    sender, chat = message.get("from"), message.get("chat")
    if not isinstance(sender, dict) or not isinstance(chat, dict):
        return None
    uid = sender.get("id")
    if (type(uid) is not int or uid <= 0 or sender.get("is_bot") is not False or chat.get("id") != uid
            or chat.get("type") != "private"
            or any(k in message for k in ("sender_chat", "forward_origin", "forward_date", "via_bot",
                                          "business_connection_id", "is_automatic_forward"))):
        return None
    return uid


def private_text(message, now, start):
    """Sólo órdenes directas, recientes y de una línea."""
    uid = private_sender(message)
    text = _recent_text(message.get("text"), message.get("date"), now, start) if uid else None
    return (uid, text) if text else None


def media(message):
    """Lo que Owen acepta además de texto: ubicación fija, nota de voz y foto. {kind, …} o None."""
    note = message.get("caption")
    note = " ".join(note.split())[:500] if isinstance(note, str) else ""
    place = message.get("location")
    if isinstance(place, dict):
        lat, lon = place.get("latitude"), place.get("longitude")
        if (type(lat) in (int, float) and type(lon) in (int, float) and -90 <= lat <= 90 and -180 <= lon <= 180
                and "live_period" not in place):
            acc = place.get("horizontal_accuracy")
            return {"kind": "location", "lat": float(lat), "lon": float(lon),
                    "accuracy": float(acc) if type(acc) in (int, float) else None}
        return None
    voice, photo, doc = message.get("voice"), message.get("photo"), message.get("document")
    if isinstance(voice, dict) and type(voice.get("duration")) is int:
        return _file("voice", voice, note, seconds=voice["duration"])
    if isinstance(photo, list):
        sizes = [p for p in photo if isinstance(p, dict) and type(p.get("width")) is int]
        return _file("photo", max(sizes, key=lambda p: p["width"]), note, suffix=".jpg") if sizes else None
    if isinstance(doc, dict) and doc.get("mime_type") in ("image/jpeg", "image/png"):
        return _file("photo", doc, note, suffix=".png" if doc["mime_type"].endswith("png") else ".jpg")
    return None


def _file(kind, data, note, **extra):
    size = data.get("file_size") or 0
    if not isinstance(data.get("file_id"), str) or type(size) is not int:
        return None
    return dict(extra, kind=kind, file=data["file_id"], note=note, big=size > 20_000_000)


class Session:
    def __init__(self, clock=time.time, whatsapp=False):
        self.clock = clock
        self.whatsapp = whatsapp
        self.start = int(clock())
        self.code = secrets.token_hex(6)
        self.candidate = self.owner = None
        self.last = -1
        self.orders = deque()
        self.closed = False
        self.shared = False
        self.remote_until = 0
        self.share_answers = False
        self.share_map = False
        self.folder = None
        self.full = False
        self.keep = False
        self.field = False
        self.share_files = False
        self.late = 0

    @classmethod
    def restore(cls, record, clock=time.time):
        """La sesión del teléfono recordado. No hay código: sólo vale el identificador que ya se autorizó."""
        s = cls(clock)
        s.candidate = record["owner"]
        s.approve(remote=True, keep=True, folder=record.get("exports"),
                  **{k: record.get(k) for k in ("full", "share_answers", "share_map", "share_files", "field")})
        return s

    def expire(self):
        now = self.clock()
        if ((self.owner is None and now >= self.start+PAIR_SECONDS)
                or (self.remote_until and now >= self.remote_until)):
            self.close()
        while self.orders and self.orders[0].expires <= now:
            self.orders.popleft()

    def close(self):
        self.code = ""
        self.candidate = self.owner = None
        self.shared = False
        self.remote_until = 0
        self.share_answers = False
        self.share_map = False
        self.folder = None
        self.full = self.keep = self.field = self.share_files = False
        self.orders.clear()
        self.closed = True

    def approve(self, share_counts=False, *, remote=False, share_answers=False, share_map=False, folder=None,
                full=False, keep=False, field=False, share_files=False):
        self.expire()
        if self.closed or not self.candidate:
            return False
        self.shared = bool(share_counts)
        if remote and not self.whatsapp:
            self.keep = bool(keep)
            self.full = bool(full)
            self.field = bool(field)
            self.share_files = bool(share_files)
            self.remote_until = math.inf if keep else self.clock()+REMOTE_SECONDS
            self.shared = True
            self.share_answers = bool(share_answers or full)
            self.share_map = bool(share_map)
            self.folder = folder
        self.owner, self.candidate = self.candidate, None
        self.code = ""
        return True

    def receive(self, update):
        self.expire()
        number = update.get("update_id") if isinstance(update, dict) else None
        if self.closed or type(number) is not int or number <= self.last:
            return None
        self.last = number
        if "callback_query" in update:
            q = update["callback_query"]
            if (self.whatsapp or not self.remote_until or not self.owner or "message" in update
                    or not isinstance(q, dict) or "inline_message_id" in q):
                return None
            user, msg, data = q.get("from"), q.get("message"), q.get("data")
            chat = msg.get("chat") if isinstance(msg, dict) else None
            if (not isinstance(user, dict) or user.get("is_bot") is not False or user.get("id") != self.owner
                    or not isinstance(chat, dict) or chat.get("type") != "private" or chat.get("id") != self.owner
                    or type(msg.get("date")) is not int or not self.start <= msg["date"] <= self.clock()+30
                    or not isinstance(data, str) or not (
                        re.fullmatch(r"ow:(ok|edit|cancel):[0-9a-f]{24}", data)
                        or self.full and re.fullmatch(r"ow:(go:(map|undo|close|projects)|pr:[0-9a-f]{12})", data))):
                return None
            return "button"
        if self.whatsapp:
            # El puente ya filtra la cuenta comercial, el número de destino y el único remitente.
            if set(update) != {"update_id", "date", "text"}:
                return None
            text = _recent_text(update["text"], update["date"], int(self.clock()), self.start)
            parsed = ("whatsapp", text) if text else None
        else:
            message = update.get("message")
            parsed = private_text(message, int(self.clock()), self.start)
            if not parsed and self.owner and private_sender(message) == self.owner:
                date = message.get("date")
                if self.keep and type(date) is int and date < max(self.start, self.clock()-120):
                    self.late += 1      # llegó con QGIS cerrado o el equipo suspendido: avisar, no ejecutar
                    return "late"
                if self.remote_until and type(date) is int and date <= self.clock()+30 and media(message):
                    return "media"
        if not parsed:
            return None
        uid, text = parsed
        if self.owner is None:
            if self.candidate is None and any(hmac.compare_digest(text.encode(), (verb+self.code).encode())
                                              for verb in ("/vincular ", "/start ")):
                self.candidate = uid
                self.code = ""
                return "pair"
            return None
        if uid != self.owner:
            return None
        command = text.casefold()
        if command in ("/ayuda", "/start", "ayuda"):
            return "help"
        if command in ("/estado", "estado"):
            return "status"
        if command in ("/capas", "/seleccion"):
            return command[1:] if self.shared else "private"
        if command.startswith("/distancia "):
            return "distance"
        if command.startswith("/utm "):
            return "utm"
        if command == "/cancelar":
            self.orders.clear()
            return "clear"
        if command == "/desconectar":
            self.close()
            return "stop"
        if self.remote_until and command.startswith("/aprobar "):
            return "approve"
        if not self.whatsapp and command == "/mapa":
            return "map" if self.remote_until and self.share_map else "no_map"
        if self.full and command in ("/deshacer", "/proyectos", "/archivos"):
            return command[1:]
        if self.field and re.match(r"/(?:punto|nota)\s", command):
            return "field"
        if self.whatsapp:
            if command.startswith("/punto "):
                try:
                    coordinates(command)
                except ValueError:
                    return "point_error"
            elif command not in WA_PANELS:
                return "help"
            text = command
        elif text.startswith("/"):
            if not command.startswith("/owen "):
                return "help"
            text = text[6:].strip()
        return self.push(text, number)

    def push(self, text, number=None):
        """Deja una orden en la bandeja. También entra aquí el texto de una nota de voz."""
        number = self.last if number is None else number
        if not text or re.search(r"\b[0-9]{5,}:[a-zA-Z0-9_-]{20,}", text):
            return "invalid"
        if len(self.orders) >= MAX_ORDERS:
            return "full"
        self.orders.append(Order(number, text, self.clock()+ORDER_SECONDS))
        return "queued"
