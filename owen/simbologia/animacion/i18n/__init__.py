"""Traducción de los textos: español (el del código), inglés, portugués y francés.

``tr("Texto en español")`` devuelve el texto en el idioma de QGIS. Los textos con datos usan marcadores con nombre:
``tr("{count} clases").format(count=n)``; nunca f-strings, que cambian antes de poder buscarse.
Cada idioma es un ``.json`` de esta carpeta: español → traducción. Si falta un texto, sale en español.
Con QGIS en otro idioma se usa el inglés. El idioma se lee al cargar: si cambia, hay que reiniciar QGIS.

Hay una copia igual de este archivo en cada paquete independiente (``animacion`` y ``simbologia_3d``).
"""

import json
import os

LANGUAGES = ("es", "en", "pt", "fr")
#: Variable de entorno que fuerza el idioma (la usan las pruebas).
VARIABLE = "SIMBOLOGIA_IDIOMA"


def language():
    """Idioma de los textos: el de QGIS si está traducido; si no, inglés. Sin QGIS, español."""
    code = os.environ.get(VARIABLE, "")
    if not code:
        try:
            from qgis.core import QgsApplication
        except ImportError:
            return "es"
        code = QgsApplication.locale()
    code = code.replace("-", "_").split("_")[0].lower()
    return code if code in LANGUAGES else "en"


def load(code):
    """Textos de un idioma: español → traducción (vacío para el español)."""
    if code == "es":
        return {}
    with open(os.path.join(os.path.dirname(__file__), code + ".json"), encoding="utf-8") as file:
        return json.load(file)


_TEXTS = load(language())


def tr(text):
    return _TEXTS.get(text, text)
