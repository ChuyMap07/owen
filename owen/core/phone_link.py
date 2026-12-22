"""El teléfono que el usuario decidió recordar, y mantener despierto el equipo mientras se usa.

En Windows el token se cifra con DPAPI: sólo lo puede leer la misma cuenta de Windows en el mismo equipo. En los
demás sistemas queda en un archivo que sólo puede leer el usuario. Nunca va en el proyecto, los ajustes de QGIS,
el registro de mensajes ni los informes.
"""
import base64
import ctypes
import json
import os
import subprocess  # nosec B404 - sólo caffeinate, incluido en macOS
import sys

FILE = "telefono.json"
FLAGS = ("full", "share_answers", "share_map", "share_files", "field", "awake")


def _dpapi(data, protect):
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]
    raw = ctypes.create_string_buffer(data, len(data))
    source, out = Blob(len(data), ctypes.cast(raw, ctypes.POINTER(ctypes.c_char))), Blob()
    func = getattr(ctypes.windll.crypt32, "CryptProtectData" if protect else "CryptUnprotectData")
    if not func(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(out)):   # 1 = sin ventanas
        raise OSError("DPAPI")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(ctypes.cast(out.data, ctypes.c_void_p))


def _seal(data, protect=True):
    return _dpapi(data, protect) if os.name == "nt" else data


def save(folder, token, owner, options, exports=None):
    record = {"owner": owner, "token": base64.b64encode(_seal(token.encode())).decode(), "exports": exports}
    record.update({k: bool(options.get(k)) for k in FLAGS})
    path = os.path.join(folder, FILE)
    os.makedirs(folder, exist_ok=True)
    temp = path + ".nuevo"
    if os.path.lexists(temp):
        os.remove(temp)
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fh:
        json.dump(record, fh)
    os.replace(temp, path)


def load(folder):
    """El registro con el token descifrado, o None si no hay teléfono recordado o no se puede leer."""
    from .telegram_bot import valid_token
    try:
        with open(os.path.join(folder, FILE), encoding="utf-8") as fh:
            record = json.load(fh)
        record["token"] = _seal(base64.b64decode(record["token"]), False).decode()
        if type(record["owner"]) is int and record["owner"] > 0 and valid_token(record["token"]):
            return record
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def forget(folder):
    try:
        os.remove(os.path.join(folder, FILE))
    except FileNotFoundError:
        pass


class Awake:
    """Evita la suspensión automática del equipo. La pantalla sí se puede apagar."""
    def __init__(self):
        self.on = False
        self.process = None

    def set(self, on):
        if on == self.on:
            return
        self.on = on
        try:
            if os.name == "nt":     # ES_CONTINUOUS, con o sin ES_SYSTEM_REQUIRED
                ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(0x80000001 if on else 0x80000000))
            elif sys.platform == "darwin":
                if on:
                    self.process = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])  # nosec B603
                elif self.process:
                    self.process.terminate()
                    self.process = None
        except (OSError, AttributeError):
            pass
