"""Errores inesperados → mensajes claros para el usuario (Robustez, 2.38.0). Puro, sin QGIS.

`ToolRegistry.execute` pasa por aquí cualquier excepción que no sea ToolError: si es un problema conocido de red,
archivos bloqueados por Windows, disco lleno, memoria o un ZIP dañado, sale como ToolError con qué pasó y qué hacer,
en vez de «Error interno: [Errno 13]…». Lo demás se deja igual (se ve como error interno y se registra).
"""

import errno
import re
import socket
import sqlite3
import urllib.error
import zipfile

NET = ("No hay conexión con el servidor (%s). Revisa tu Internet y vuelve a intentarlo; lo que ya se bajó se queda "
       "guardado y la descarga sigue donde se quedó.")
TIMEOUT = ("El servidor tardó demasiado en responder (%s). Suele ser algo pasajero del servidor: inténtalo de nuevo en "
           "unos minutos; lo que ya se bajó se queda guardado.")
HTTP = "El servidor respondió con un error (%s). Puede estar en mantenimiento: inténtalo más tarde."
LOCKED = ("Windows no deja usar el archivo «%s»: seguramente está abierto en QGIS (una capa) o en otro programa. "
          "Quita esa capa o cierra el programa y vuelve a intentarlo.")
DENIED = "No tengo permiso para escribir en «%s». Elige otra carpeta de descargas en Fuentes de datos."
DISK = "El disco está lleno (%s). Libera espacio o elige otra carpeta de descargas y vuelve a intentarlo."
MEMORY = "Se acabó la memoria de la computadora con esta tarea. Pídela por partes (una carta o un estado a la vez)."
BADZIP = ("El archivo descargado está dañado o incompleto (%s). Bórralo de la carpeta de descargas y vuelve a pedirlo "
          "para bajarlo otra vez.")
DBLOCK = "El archivo está ocupado por otra operación (%s). Espera unos segundos y vuelve a intentarlo."


def _where(exc):
    for attr in ("filename", "filename2"):
        v = getattr(exc, attr, None)
        if v:
            return str(v)
    return ""


def _reason(exc):
    r = getattr(exc, "reason", None)
    return str(r if r is not None else exc)[:160]


_RAW = [
    (re.compile(r"<urlopen error \[Errno (?:11001|11002|-2|-3|8)\][^>]*>|<urlopen error [^>]*(?:getaddrinfo|Name or "
                r"service not known|nodename nor servname)[^>]*>"), "no se encontró el servidor: sin Internet"),
    (re.compile(r"<urlopen error [^>]*(?:refused|10061|111)[^>]*>"), "el servidor rechazó la conexión"),
    (re.compile(r"<urlopen error [^>]*(?:timed out|10060)[^>]*>|\btimed out\b|The read operation timed out"),
     "el servidor tardó demasiado en responder"),
    (re.compile(r"<urlopen error [^>]*WRONG_VERSION_NUMBER[^>]*>"),
     "ese servidor no usa conexión segura; escribe la misma dirección con http:// en vez de https://"),
    (re.compile(r"<urlopen error [^>]*(?:CERTIFICATE|SSL)[^>]*>"),
     "falló la conexión segura (certificado); revisa la fecha y hora de tu computadora"),
    (re.compile(r"HTTP Error (5\d\d)[^)\n]*"), r"el servidor no está disponible ahora (error \1)"),
    (re.compile(r"HTTP Error 404[^)\n]*"), "el archivo ya no está en esa dirección del servidor (error 404)"),
    (re.compile(r"HTTP Error 403[^)\n]*"), "el servidor no dejó descargar (error 403)"),
    (re.compile(r"<urlopen error ([^>]*)>"), r"error de conexión: \1"),
]
_NET_HINT = " Lo que ya se bajó se queda guardado: vuelve a pedirlo cuando haya conexión."


def polish(text):
    """Cambia los textos técnicos de red de un mensaje por algo legible y agrega qué hacer."""
    if not text:
        return text
    out = str(text)
    for rx, rep in _RAW:
        out = rx.sub(rep, out)
    if out != text and _NET_HINT.strip() not in out:
        out = out.rstrip()
        out = out + ("" if out.endswith((".", "!", "?")) else ".") + _NET_HINT
    return out


def message(exc):
    """Texto claro para la excepción, o None si no es un caso conocido."""
    mod = type(exc).__module__ or ""
    if ".core." in mod and type(exc).__name__.endswith("Error") and str(exc):
        return polish(str(exc))          # errores propios de los módulos de datos (SmnError, UsvError…)
    if isinstance(exc, MemoryError):
        return MEMORY
    if isinstance(exc, zipfile.BadZipFile):
        return BADZIP % str(exc)[:120]
    if isinstance(exc, sqlite3.OperationalError) and "locked" in str(exc).lower():
        return DBLOCK % str(exc)[:120]
    if isinstance(exc, urllib.error.HTTPError):
        return HTTP % ("%s %s" % (exc.code, exc.reason))
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return TIMEOUT % _reason(exc)
    if isinstance(exc, urllib.error.URLError):
        if isinstance(exc.reason, (socket.timeout, TimeoutError)):
            return TIMEOUT % _reason(exc)
        return NET % _reason(exc)
    if isinstance(exc, (ConnectionError, socket.gaierror)):
        return NET % _reason(exc)
    if isinstance(exc, OSError):
        code = exc.errno
        win = getattr(exc, "winerror", None)
        if code == errno.ENOSPC or win == 112:
            return DISK % (_where(exc) or str(exc)[:120])
        if win in (32, 33):                              # el archivo lo usa otro proceso
            return LOCKED % (_where(exc) or "?")
        if isinstance(exc, PermissionError) or code == errno.EACCES or win == 5:
            # en Windows, un archivo abierto por QGIS también da «Permission denied» al borrarlo o reemplazarlo
            where = _where(exc) or "?"
            return (LOCKED if where.lower().endswith((".gpkg", ".shp", ".tif", ".zip", ".dbf", ".csv", ".geojson"))
                    else DENIED) % where
    return None
