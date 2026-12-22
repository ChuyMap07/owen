"""Protocolo de una sesión privada. Los textos libres nunca se ejecutan aquí."""
from collections import deque
from dataclasses import dataclass
import hmac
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


def private_text(message, now, start):
    """Sólo órdenes directas, recientes y de una línea, sin reenvíos ni autores delegados."""
    if not isinstance(message, dict):
        return None
    sender, chat = message.get("from"), message.get("chat")
    if not isinstance(sender, dict) or not isinstance(chat, dict):
        return None
    uid, date, text = sender.get("id"), message.get("date"), message.get("text")
    if (type(uid) is not int or uid <= 0 or sender.get("is_bot") is not False or chat.get("id") != uid
            or chat.get("type") != "private" or not _recent_text(text, date, now, start)
            or any(k in message for k in ("sender_chat", "forward_origin", "forward_date", "via_bot",
                                          "business_connection_id", "is_automatic_forward"))):
        return None
    return uid, text.strip()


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
        self.orders.clear()
        self.closed = True

    def approve(self, share_counts=False, *, remote=False, share_answers=False, share_map=False, folder=None):
        self.expire()
        if self.closed or not self.candidate:
            return False
        self.shared = bool(share_counts)
        if remote and not self.whatsapp:
            self.remote_until = self.clock()+REMOTE_SECONDS
            self.shared = True
            self.share_answers = bool(share_answers)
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
                    or not isinstance(data, str) or not re.fullmatch(r"ow:(ok|edit|cancel):[0-9a-f]{24}", data)):
                return None
            return "button"
        if self.whatsapp:
            # El puente ya filtra la cuenta comercial, el número de destino y el único remitente.
            if set(update) != {"update_id", "date", "text"}:
                return None
            text = _recent_text(update["text"], update["date"], int(self.clock()), self.start)
            parsed = ("whatsapp", text) if text else None
        else:
            parsed = private_text(update.get("message"), int(self.clock()), self.start)
        if not parsed:
            return None
        uid, text = parsed
        if self.owner is None:
            if self.candidate is None and hmac.compare_digest(text.encode(), ("/vincular "+self.code).encode()):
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
        if not text or re.search(r"\b[0-9]{5,}:[a-zA-Z0-9_-]{20,}", text):
            return "invalid"
        if len(self.orders) >= MAX_ORDERS:
            return "full"
        self.orders.append(Order(number, text, self.clock()+ORDER_SECONDS))
        return "queued"
