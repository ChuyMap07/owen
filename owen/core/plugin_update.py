"""Aviso «Actualiza el complemento» (C3). Puro, sin QGIS.

Un modelo nuevo puede haberse entrenado con herramientas que una versión vieja de Owen no tiene. Dos avisos:

- Al revisar el catálogo (una vez al día): si el modelo instalado pide `min_plugin` (en su entrada del catálogo o en
  el catálogo entero) y el complemento es más viejo, se avisa en la barra de mensajes de QGIS.
- En el chat: si el modelo pide una herramienta que esta versión no tiene y no es un error de dedo (no se parece a
  ninguna conocida), se le dice al usuario que actualice en lugar de reintentar a ciegas. Con `min_plugin` mayor que
  la versión instalada el aviso sale al primer intento; si no, sólo cuando se acaban los reintentos.
"""

import difflib
import os
import re

_NAME = re.compile(r"^[a-z][a-z0-9_]{2,48}$")
HOW = ("Complementos › Administrar e instalar complementos › Actualizar todos (o instala el ZIP más nuevo con "
       "«Instalar a partir de ZIP») y reinicia QGIS.")


def version(plugin_dir=None):
    """Versión del complemento según metadata.txt ('' si no se puede leer)."""
    plugin_dir = plugin_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(plugin_dir, "metadata.txt"), encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("version="):
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def vtuple(text):
    parts = re.findall(r"\d+", str(text or ""))[:4]
    return tuple(int(p) for p in parts) if parts else ()


def older(have, need):
    """¿La versión `have` es más vieja que `need`? Sin dato de alguna: no."""
    a, b = vtuple(have), vtuple(need)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) < b + (0,) * (n - len(b))


def required(catalog, model_id=None):
    """La versión mínima que pide el catálogo para el modelo (la mayor entre la general y la del modelo)."""
    if not isinstance(catalog, dict):
        return ""
    found = [catalog.get("min_plugin") or ""]
    for m in catalog.get("models") or []:
        if isinstance(m, dict) and (model_id is None or m.get("id") == model_id):
            found.append(m.get("min_plugin") or "")
    found = [f for f in found if vtuple(f)]
    return max(found, key=vtuple) if found else ""


def catalog_notice(have, need):
    """Texto para la barra de mensajes, o '' si no hace falta."""
    if not older(have, need):
        return ""
    return ("El modelo de Owen necesita la versión %s del complemento o una más nueva; tienes la %s. Actualiza el "
            "complemento: %s" % (need, have, HOW))


def looks_new(name, known):
    """¿«name» parece una herramienta real que esta versión no tiene (y no un error de dedo)?"""
    name = (name or "").strip()
    if not _NAME.match(name) or name in known:
        return False
    return not difflib.get_close_matches(name, list(known), n=1, cutoff=0.84)


def unknown_tool_notice(name, have, need=""):
    """Mensaje para el usuario cuando el modelo pide una herramienta que esta versión no tiene."""
    msg = ("El modelo pidió la herramienta «%s», que esta versión de Owen (%s) no tiene: seguramente el modelo es más "
           "nuevo que el complemento. Actualiza el complemento: %s" % (name, have or "?", HOW))
    if older(have, need):
        msg += " Este modelo necesita la versión %s o una más nueva." % need
    return msg
