"""Idiomas de Owen: español (original), inglés, portugués y francés.

- La interfaz usa `tr("texto en español")`: busca la traducción en resources/i18n/<idioma>.json y, si no la hay,
  deja el español. El idioma sale de «Modelo…» (o, en automático, del idioma de QGIS). Cambiarlo requiere
  reiniciar QGIS.
- Los mensajes de las herramientas se generan en español (así los lee el modelo) y se traducen AL MOSTRARLOS con
  `translate_text`, que reconoce las plantillas («Capa '%s' ahora en %s.») y conserva los valores.
- El modelo responde en el idioma en que escribe el usuario: `reply_line` agrega esa instrucción al prompt (la
  misma línea que usa el entrenamiento).
"""

import json
import os
import re

LANGS = ("es", "en", "pt", "fr")
NAMES = {"es": "Español", "en": "English", "pt": "Português", "fr": "Français"}
# Nombre del idioma dentro de la instrucción (en español: el prompt del modelo está en español).
_PROMPT_NAME = {"en": "inglés (English)", "pt": "portugués (Português)", "fr": "francés (Français)"}

_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources", "i18n")
_CATALOG = {}
_TEMPLATES = {}
_STATE = {"lang": None}


def _settings_value():
    try:
        from qgis.core import QgsSettings
        return str(QgsSettings().value("owen/language", "auto") or "auto")
    except Exception:  # noqa: BLE001 - fuera de QGIS
        return "auto"


def qgis_lang():
    try:
        from qgis.core import QgsSettings
        s = QgsSettings()
        loc = s.value("locale/userLocale", "") or ""
        if not loc or str(s.value("locale/overrideFlag", False)).lower() not in ("true", "1"):
            from qgis.PyQt.QtCore import QLocale
            loc = loc or QLocale.system().name()
        code = str(loc)[:2].lower()
    except Exception:  # noqa: BLE001
        code = "es"
    return code if code in LANGS else "en"


def lang():
    """Idioma de la interfaz."""
    if _STATE["lang"] is None:
        value = _settings_value()
        _STATE["lang"] = value if value in LANGS else qgis_lang()
    return _STATE["lang"]


def set_lang(value):
    """Guarda la preferencia ('auto' o un código). La interfaz cambia al reiniciar QGIS."""
    try:
        from qgis.core import QgsSettings
        QgsSettings().setValue("owen/language", value)
    except Exception:  # noqa: BLE001
        pass


def preference():
    value = _settings_value()
    return value if value in LANGS else "auto"


def catalog(code):
    if code not in _CATALOG:
        data = {}
        path = os.path.join(_DIR, "%s.json" % code)
        if code != "es" and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                data = {}
        if code != "es":
            try:
                from .concepts import translations
                for k, v in translations(code).items():
                    data.setdefault(k, v)
            except Exception:  # noqa: BLE001 - el catálogo nunca debe fallar
                pass
        if code != "es":
            from glob import glob
            for extra in sorted(glob(os.path.join(_DIR, code + ".*.json"))):
                try:
                    with open(extra, encoding="utf-8") as fh:
                        data.update(json.load(fh))
                except (OSError, ValueError):
                    continue
        _CATALOG[code] = data
    return _CATALOG[code]


def tr(text, code=None):
    """Traducción de un texto de la interfaz (el español es la clave)."""
    code = code or lang()
    if code == "es" or not text:
        return text
    return catalog(code).get(text, text)


# ------------------------------------------------------------------ mensajes con valores
_PH = re.compile(r"%\(\w+\)[-+0 #]*\d*(?:\.\d+)?[sdfgr]|%[-+0 #]*\d*(?:\.\d+)?[sdifgr]|\{[^{}]*\}")


_PCT = "\x00"   # «%%» literal mientras se arman las plantillas


def _norm(template):
    """«%%(out)s» se rellena en una segunda pasada: en el texto ya armado es un valor más; «%%» es un «%»."""
    return template.replace("%%(", "%(").replace("%%", _PCT)


def _pattern(template, greedy=False):
    template = _norm(template)
    parts = _PH.split(template)
    if len(parts) == 1:
        return None
    grp = "(.+)" if greedy else "(.+?)"
    # un %s pegado a una palabra («de altura%s») es un añadido opcional: puede venir vacío
    opt = "(.*)" if greedy else "(.*?)"
    kinds = [k[-1] for k in _PH.findall(template)]       # un %d sólo es un número («%d textos» no atrapa «3 líneas, 3 textos»)
    rx = "".join(re.escape(p.replace(_PCT, "%")) + (
        ("(-?\\d+)" if kinds[i] == "d" else opt if p[-1:].isalpha() else grp) if i < len(parts) - 1 else "") for i, p in enumerate(parts))
    return re.compile("^" + rx + "$", re.S)


def _templates(code):
    if code not in _TEMPLATES:
        items = []
        for src, dst in catalog(code).items():
            pat = _pattern(src)
            literal = _PH.sub("", _norm(src))
            # «%s en %s», «%s de %s»… atraparían cualquier texto: sólo plantillas con texto propio suficiente.
            if (pat is not None and len(re.findall(r"[^\W\d_]", literal)) >= 5
                    and len(_PH.findall(_norm(src))) == len(_PH.findall(_norm(dst)))):
                items.append(((pat, _pattern(src, True)), dst, len(src)))
        items.sort(key=lambda t: -t[2])          # primero las plantillas más largas (más específicas)
        _TEMPLATES[code] = items
    return _TEMPLATES[code]


_OPEN = {"'": "'", "«": "»", '"': '"', "‘": "’"}


def _fill(template, values, code=None, depth=0):
    """Pone los valores en la plantilla traducida. Los valores sin comillas que también son textos conocidos
    («hasta arriba», «la consulta»…) se traducen; los que van entre comillas son nombres y se dejan igual.
    Devuelve (texto, cuántos valores se tradujeron)."""
    template = _norm(template)
    it = iter(values)
    done = [0]

    def put(m):
        value = next(it, "")
        a, b = m.start(), m.end()
        before = template[a - 1:a].strip() or template[a - 2:a - 1] if a else ""
        after = template[b:b + 1]
        quoted = before in _OPEN and after == _OPEN[before]
        if code and depth < 3 and value and not quoted:
            sub = _one(value, code, depth + 1)
            if sub is not None:
                done[0] += 1
                return sub
            if "; " in value:      # listas armadas por partes («reparé 1…; quité 2…»)
                parts = [_one(v, code, depth + 1) for v in value.split("; ")]
                if any(p is not None for p in parts):
                    done[0] += 1
                    return "; ".join(p if p is not None else v for p, v in zip(parts, value.split("; ")))
            counted = _counts(value, code, depth + 1)
            if counted is not None:
                done[0] += 1
                return counted
        return value
    return _PH.sub(put, template).replace(_PCT, "%"), done[0]


def _counts(value, code, depth=0):
    """Conteos seguidos («10 líneas, 3 bloques, 7 textos»): se traduce cada uno; None si no empieza con uno conocido."""
    if depth >= 3 or not re.match(r"\d+ ", value):
        return None
    parts = value.split(", ")
    done = [_one(p, code, depth) for p in parts]
    return None if done[0] is None else ", ".join(d if d is not None else p for d, p in zip(done, parts))


def _one(text, code, depth=0):
    cat = catalog(code)
    if text in cat:
        return cat[text]
    if depth >= 3:
        return None
    for pats, dst, _n in _templates(code):
        best = None
        for pat in pats:
            m = pat.match(text)
            if m:
                out = _fill(dst, m.groups(), code, depth)
                if best is None or out[1] > best[1]:
                    best = out
        if best is not None:
            return best[0]
    return None


_SENT = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][)»]))(?<!ej\.)(?<!p\.)(?<!etc\.)(?<!Ej\.)(?<!ex\.)\s+"
                   r"(?=[A-ZÁÉÍÓÚÑ¿¡«(\d])")


_BULLET = re.compile(r"^(\s*(?:[-*•]\s+|\d+\.\s+)?)(.*)$", re.S)


def translate_text(text, code=None):
    """Traduce un mensaje ya armado (con nombres y números) si coincide con alguna plantilla conocida; si no,
    lo deja igual. Prueba el texto completo y después oración por oración."""
    code = code or lang()
    if code == "es" or not text or not isinstance(text, str):
        return text
    if "\n" in text:
        return "\n".join(translate_text(line, code) for line in text.split("\n"))
    m = _BULLET.match(text)     # «- », «  - », «1. »: se traduce lo de adentro y se conserva la viñeta
    if m and m.group(1) and m.group(2):
        out = translate_text(m.group(2), code)
        item = re.match(r"(.+?): (.+)$", m.group(2)) if out == m.group(2) else None
        if item:                # «- PREDIOS: 4 líneas», «- Ríos: servicio web»: el nombre se queda, lo demás se traduce
            tail = _one(item.group(2), code) or _counts(item.group(2), code)
            out = "%s: %s" % (item.group(1), tail) if tail else out
        return m.group(1) + out
    parts = _SENT.split(text)
    if len(parts) > 1:      # si cada oración tiene su plantilla, mejor por oraciones (una plantilla con '%s' al
        each = [_one(p.strip(), code) for p in parts]          # final se tragaría las oraciones siguientes)
        if all(t is not None for t in each):
            return " ".join(each)
    whole = _one(text.strip(), code)
    if whole is not None:
        return whole
    if len(parts) == 1:
        return text
    out = []
    for p in parts:
        t = _one(p.strip(), code)
        out.append(t if t is not None else p)
    return " ".join(out)


# ------------------------------------------------------------------ idioma de la respuesta
def reply_line(code):
    """Instrucción para el modelo (vacía en español, que es su idioma original)."""
    if code not in _PROMPT_NAME:
        return ""
    return ("IDIOMA DE RESPUESTA: el usuario escribe en %s. Escribe en %s el campo \"message\" (y las preguntas). "
            "Los nombres de herramientas, capas, campos e ids no se traducen." % (_PROMPT_NAME[code], _PROMPT_NAME[code]))
