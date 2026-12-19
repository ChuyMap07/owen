"""Compartir fallos y aprendizajes con el autor de Owen (solo si el usuario lo activa).

Los reportes van a un script de Google Apps Script del autor, que guarda cada uno en su Google Drive (una hoja con
el resumen y un archivo JSON por reporte). Antes de enviarse se quitan las rutas de archivos y los correos. Si no
hay Internet, los reportes esperan en `por_enviar.jsonl` y se reintentan después. Nada se envía si la casilla
«Compartir fallos…» está apagada.
"""

import json
import os
import platform
import re
import threading
import time
import uuid

from . import settings

# Dirección del script de Google Apps Script del autor (Implementar › Aplicación web › URL que termina en /exec).
SHARE_URL = "https://script.google.com/macros/s/AKfycbynvrzfA_1Hc-om0Go5Sy41z_nBiPaD_8lmvVPNQcqlJ0UxbMc32KuysdkJlYVladNi/exec"

MAX_BYTES = 400_000
MAX_QUEUE = 300
_LOCK = threading.Lock()
_SENDING = {"on": False}

_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/(?:home|Users|mnt|media|tmp|var|opt|srv|root|Volumes)/)"
                   r"[^\s\"'<>|,;]*")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_NAMES = (r"(?:access[_-]?token|refresh[_-]?token|id[_-]?token|token|key|clave|password|passwd|pwd|"
          r"contrase[nñ]a|(?:x[-_])?api[-_]?key|client[_-]?secret|secret|authorization|proxy-authorization|"
          r"cookie|set-cookie)")
_FIELD = re.compile(_NAMES, re.I)
_SECRET = re.compile(r"""(\b""" + _NAMES + r"""["']?\s*[:=]\s*)(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s"'\x26,;]+)""", re.I)
_AUTH = re.compile(r"\b(Bearer|Basic)\s+[^\s,;\"'<>]+", re.I)
_USERINFO = re.compile(r"(\b[a-z][a-z0-9+.-]*://)[^/\s@]+@", re.I)
_COOKIE = re.compile(r"\b((?:Set-)?Cookie\s*:\s*)[^\r\n]+", re.I)


def url():
    return (settings.get("share_url") or SHARE_URL or "").strip()


def available():
    """¿Hay a dónde enviar? (el autor ya puso la dirección de su script)."""
    return url().startswith("https://")


def enabled():
    return available() and str(settings.get("share", "false")).lower() == "true"


def set_enabled(on):
    settings.set_("share", "true" if on else "false")
    if on:
        flush_async()


def install_id():
    """Identificador anónimo de esta instalación (al azar), para agrupar reportes sin saber quién eres."""
    value = settings.get("install_id")
    if not value:
        value = uuid.uuid4().hex[:12]
        settings.set_("install_id", value)
    return value


def _clean_path(match):
    text = match.group(0).rstrip(".)]")
    tail = match.group(0)[len(text):]
    base = re.split(r"[\\/]", text.rstrip("\\/"))[-1]
    return ("<ruta>/" + base if base else "<ruta>") + tail


def anonymize(value):
    """Quita rutas de archivos (deja solo el nombre), correos y claves de cualquier texto anidado."""
    if isinstance(value, str):
        value = _USERINFO.sub(r"\1<oculto>@", value)
        value = _COOKIE.sub(r"\1<oculto>", value)
        value = _AUTH.sub(r"\1 <oculto>", value)
        value = _SECRET.sub(r"\1<oculto>", value)
        value = _PATH.sub(_clean_path, value)
        value = _EMAIL.sub("<correo>", value)
        return value
    if isinstance(value, dict):
        return {k: "<oculto>" if _FIELD.fullmatch(str(k)) else anonymize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [anonymize(v) for v in value]
    return value


def _qgis_version():
    try:
        from qgis.core import Qgis
        return Qgis.version()
    except Exception:  # noqa: BLE001
        return ""


def build(entry, version=""):
    report = anonymize(dict(entry))
    payload = {"owen": version or "?", "qgis": _qgis_version(), "so": platform.system(),
               "install": install_id(), "enviado": int(time.time()), "report": report}
    raw = json.dumps(payload, ensure_ascii=False, default=str)
    while len(raw.encode("utf-8")) > MAX_BYTES and report.get("messages"):
        report["messages"] = report["messages"][1:]        # se recorta lo más viejo de la conversación
        raw = json.dumps(payload, ensure_ascii=False, default=str)
    if len(raw.encode("utf-8")) > MAX_BYTES:
        report["context"] = (report.get("context") or "")[:4000]
        raw = json.dumps(payload, ensure_ascii=False, default=str)
    return raw


def _queue_path():
    return os.path.join(settings.data_dir(), "por_enviar.jsonl")


def submit(entry, version=""):
    """Encola un reporte (si el usuario activó «Compartir») y lo envía en segundo plano."""
    if not enabled():
        return False
    raw = build(entry, version)
    with _LOCK:
        path = _queue_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(raw.replace("\n", " ") + "\n")
        _trim(path)
    flush_async()
    return True


def _trim(path):
    with open(path, encoding="utf-8") as fh:
        lines = [l for l in fh if l.strip()]
    if len(lines) > MAX_QUEUE:
        with open(path, "w", encoding="utf-8") as fh:
            fh.writelines(lines[-MAX_QUEUE:])


def pending():
    path = _queue_path()
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as fh:
        return sum(1 for l in fh if l.strip())


def _post(raw, timeout=20):
    import urllib.request
    if not url().lower().startswith("https://"):
        raise OSError("dirección no permitida")
    req = urllib.request.Request(url(), data=raw.encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8",
                                          "User-Agent": "Owen-QGIS"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:   # sigue la redirección de Apps Script  # nosec B310 - solo URLs https fijas o validadas
        body = resp.read(4000).decode("utf-8", "replace")
    try:
        return bool(json.loads(body).get("ok"))
    except ValueError:
        return False


def flush(max_items=50):
    """Envía lo pendiente; lo que no se pudo enviar se queda para la próxima vez. Devuelve (enviados, quedan)."""
    if not enabled():
        return 0, pending()
    with _LOCK:
        path = _queue_path()
        if not os.path.exists(path):
            return 0, 0
        with open(path, encoding="utf-8") as fh:
            lines = [l for l in fh if l.strip()]
    sent, keep = 0, []
    for i, line in enumerate(lines):
        if i >= max_items:
            keep.extend(lines[i:])
            break
        try:
            if not enabled():
                keep.extend(lines[i:])
                break
            # También pasar por el filtro actual los informes encolados con versiones anteriores.
            payload = json.loads(line)
            payload["report"] = anonymize(payload["report"])
            ok = _post(json.dumps(payload, ensure_ascii=False))
        except Exception:  # noqa: BLE001 - sin Internet, proxy, servidor caído…
            ok = False
        if ok:
            sent += 1
        else:
            keep.extend(lines[i:])     # se conserva el orden y se reintenta después
            break
    with _LOCK:
        # Pudieron llegar reportes nuevos mientras se enviaba: se agregan después de los que quedaron.
        current = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                current = [l for l in fh if l.strip()]
        new = current[len(lines):]
        with open(path, "w", encoding="utf-8") as fh:
            fh.writelines(keep + new)
    return sent, len(keep) + len(new)


def send_test():
    """Envía un reporte de prueba ahora mismo (aunque la casilla esté apagada). Devuelve (ok, mensaje)."""
    if not available():
        return False, "esta versión de Owen no tiene a dónde enviar."
    raw = json.dumps({"owen": "prueba", "qgis": _qgis_version(), "so": platform.system(), "install": install_id(),
                      "enviado": int(time.time()),
                      "report": {"kind": "prueba", "request": "Reporte de prueba desde «Modelo…» (se puede borrar).",
                                 "messages": [], "context": ""}}, ensure_ascii=False)
    try:
        return (True, "Ya aparece en la hoja «Owen reportes».") if _post(raw) else \
            (False, "el servidor respondió con un error.")
    except Exception as exc:  # noqa: BLE001
        return False, "sin conexión con el servidor (%s)." % str(exc)[:120]


def flush_async():
    if not enabled() or _SENDING["on"]:
        return

    def run():
        try:
            flush()
        finally:
            _SENDING["on"] = False
    _SENDING["on"] = True
    threading.Thread(target=run, name="owen-share", daemon=True).start()
