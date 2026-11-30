"""Reglas para revisar el proyecto, la calidad de una capa, empaquetar, guardar el flujo como modelo, abrir un
algoritmo ya llenado y «¿qué sigue?». Solo frases claras; lo demás lo decide el modelo."""

import re

from ..core import gis_knowledge as gk
from ..core.text import normalize

_ANALYZE = re.compile(r"\b(?:revis|analiz|diagnostic|chec|cheque|audit)\w*\b.*\b(?:proyecto|mapa)\b|"
                      r"\bpor ?que\b.*\b(?:lento|tarda)\b|\b(?:capas rotas|problemas del (?:mapa|proyecto))\b")
_QUALITY = re.compile(r"\b(?:revis|analiz|chec|cheque|valid|verific|evalu|diagnostic)\w*\b.*\b(?:calidad|geometrias?|"
                      r"topologia|datos|errores|duplicad\w*|invalid\w*)\b|\bcalidad de (?:los datos|la capa)\b")
_PACKAGE = re.compile(r"\bempaquet\w*\b|\b(?:comprim\w*|haz un zip|zip)\b.*\bproyecto\b|"
                      r"\b(?:compart\w*|manda\w*|envia\w*|lleva\w*|pasa\w*)\b.*\bproyecto\b.*\b(?:con (?:sus|los|todos los) "
                      r"datos|completo|otra (?:compu|computadora|maquina|pc)|colega|cliente)\b")
_MODEL = re.compile(r"\b(?:guarda|convierte|haz|crea|vuelve|pasa)\w*\b.*\b(?:flujo|pasos|procesos?|esto|lo que hicimos)\b"
                    r".*\bmodelo\b|\bguarda\w* (?:este |el |ese )?flujo\b|\bmodelo de processing\b")
_MODEL_NAME = re.compile(r"\b(?:llamado|que se llame|con (?:el )?nombre(?: de)?|nombre)\s+[«\"']?(?P<name>[^«»\"']+?)"
                         r"[»\"']?$")
_OPEN = re.compile(r"\b(?:abre|abrir|abreme|muestrame|ensename)\b.*\b(?:herramienta|algoritmo|ventana|dialogo)\b"
                   r"(?:\s+(?:de|del|para))?\s+(?P<what>.+)")
_COMMON = [(r"\bbu?f+er\b|area de influencia", "native:buffer", "Buffer"),
           (r"\brecort\w*|\bclip\b|\bcortar\b", "native:clip", "Cortar"),
           (r"\breproyect\w*", "native:reprojectlayer", "Reproyectar capa"),
           (r"\bunir atributos por localizacion|union espacial|join espacial", "native:joinattributesbylocation",
            "Unir atributos por localización"),
           (r"\bcalculadora de campos\b", "native:fieldcalculator", "Calculadora de campos"),
           (r"\bcalculadora raster\b", "native:rastercalc", "Calculadora ráster"),
           (r"\bpoligonizar|raster a vector", "gdal:polygonize", "Poligonizar")]
_LAUNCH = re.compile(r"^(?:abre|abreme|abrir|lanza|inicia|ejecuta|arranca)\s+(?:el |la |los )?(?:complemento |plugin |"
                     r"menu (?:de )?|ventana (?:de |del )?)?(?P<what>[^,.;]{3,60})$")
_NEXT = re.compile(r"\bque (?:sigue|hago (?:despues|ahora)|mas (?:puedo|podria) hacer)\b|\bsiguiente paso\b")


_GEOCODE = re.compile(r"^(?:ubica|busca|encuentra|localiza|geocodifica|llevame a|ve a|muestrame)\s+(?:la )?"
                      r"(?:direccion|domicilio|calle|avenida|codigo postal|cp)\s*:?\s*(?P<q>.+)$|"
                      r"\bdonde (?:queda|esta)\s+(?:la )?(?:direccion|calle|avenida)\s+(?P<q2>.+)$")
_REVERSE = re.compile(r"\b(?:que direccion (?:es|hay|tiene)|que (?:hay|calle es) (?:aqui|en el centro)|en que calle "
                      r"(?:estoy|esta esto)|direccion de (?:aqui|este punto|el centro del mapa))\b")
_NEARBY = re.compile(r"^(?:busca|encuentra|muestrame|ubica|dame|cuales son|que|hay)?\s*(?:los |las |el |la )?"
                     r"(?P<cat>[a-z]+?)\s+(?:mas )?(?:cercan\w*|cerca)\b(?:\s+(?:de|a|al|del)\s+(?P<near>.+?))?"
                     r"(?:\s+a (?:menos de )?(?P<r>\d+(?:\.\d+)?)\s*(?P<u>km|m|metros|kilometros))?$|"
                     r"^(?:busca|encuentra|muestrame|ubica|dame)?\s*(?:los |las )?(?P<cat2>[a-z]+?)\s+a\s+(?:menos "
                     r"de\s+)?(?P<r2>\d+(?:\.\d+)?)\s*(?P<u2>km|m|metros|kilometros)\s+(?:de|a la redonda de)"
                     r"\s+(?P<near2>.+)$")


def _plan(message, steps):
    return "plan", {"message": message, "steps": steps}


def _geo_intent(text, n, context=None):
    from ..tools.geocode_tools import CATEGORIES
    layers = gk.context_layers(context) if context else []
    m = _GEOCODE.search(n)
    if m:
        q = (m.group("q") or m.group("q2") or "").strip(" .")
        # se busca con lo que escribió el usuario (con acentos y mayúsculas)
        raw = re.search(r"(?:direcci[oó]n|domicilio|calle|avenida|c[oó]digo postal|cp)\s*:?\s*(.+)$", text,
                        re.IGNORECASE)
        q = (raw.group(1) if raw else q).strip(" .?¿!")
        if q:
            return _plan("Busco «%s» en OpenStreetMap." % q, [{"tool": "geocode", "args": {"query": q}}])
    if _REVERSE.search(n):
        return _plan("Busco la dirección del centro del mapa.", [{"tool": "reverse_geocode", "args": {}}])
    m = _NEARBY.search(n)
    if m:
        cat = m.group("cat") or m.group("cat2")
        near = (m.group("near") or m.group("near2") or "").strip(" .")
        in_project = layers and (gk.mentioned_layers(cat, layers) or (near and gk.mentioned_layers(near, layers)))
        if cat and (cat in CATEGORIES or cat.rstrip("s") in CATEGORIES) and not in_project:
            r = m.group("r") or m.group("r2")
            u = m.group("u") or m.group("u2") or "m"
            args = {"category": cat}
            if r:
                args["radius_m"] = float(r) * (1000 if u.startswith("k") else 1)
            if near and near not in ("aqui", "aca", "este punto", "el centro del mapa", "mi ubicacion"):
                args["near"] = near
            return _plan("Busco %s cercanos en OpenStreetMap." % cat, [{"tool": "find_nearby", "args": args}])
    return None


def workflow_intent(text, n, context):
    geo = _geo_intent(text, n, context)
    if geo:
        return geo
    if _NEXT.search(n):
        return _plan("Busco qué suele seguir.", [{"tool": "suggest_next_tools", "args": {}}])
    if _PACKAGE.search(n):
        return _plan("Empaqueto el proyecto con sus datos en un .zip.", [{"tool": "package_project", "args": {}}])
    if _MODEL.search(n):
        m = _MODEL_NAME.search(n)
        name = m.group("name").strip().capitalize() if m else "Flujo de Owen"
        return _plan("Guardo los geoprocesos de esta conversación como modelo.",
                     [{"tool": "save_as_model", "args": {"name": name}}])
    layers = [l for l in gk.context_layers(context) if l["kind"] not in ("raster", "table")]
    if _QUALITY.search(n) and not _ANALYZE.search(n):
        named = [l for l in gk.mentioned_layers(text, layers)] if layers else []
        if named:
            return _plan("Reviso la calidad de «%s»." % named[0]["name"],
                         [{"tool": "check_data_quality", "args": {"layer": named[0]["id"]}}])
        if re.search(r"\b(?:esta|mi|la) capa\b|\bcapa activa\b", n) and gk.active_layer(context):
            return _plan("Reviso la calidad de la capa activa.",
                         [{"tool": "check_data_quality", "args": {"layer": "capa activa"}}])
        return None
    if _ANALYZE.search(n):
        return _plan("Reviso el proyecto completo.", [{"tool": "analyze_project", "args": {}}])
    m = _OPEN.search(n)
    if m:
        found = gk.match(m.group("what"))
        if not found:
            for rx, alg_id, label in _COMMON:
                if re.search(rx, m.group("what")):
                    found = (alg_id, label)
                    break
        if found:
            alg = found[0]
            params = {}
            named = gk.mentioned_layers(m.group("what"), layers) if layers else []
            if named:
                params["INPUT"] = named[0]["id"]
            return _plan("Abro «%s» para que revises los parámetros." % found[1],
                         [{"tool": "open_algorithm", "args": {"algorithm": alg, "parameters": params}}])
    m = _LAUNCH.search(n)
    if m and not gk.match(m.group("what")):
        try:   # cualquier complemento o menú de QGIS, sin que esté adaptado a Owen
            from ..tools import app_tools
            acts = app_tools.collect_actions()
            act, score = app_tools.find_action(m.group("what"), acts)
            what = normalize(m.group("what"))
            if act is not None and act["complemento"] and what not in normalize(act["texto"]) and \
                    sum(1 for a in acts if a["complemento"] == act["complemento"]) > 1:
                act = None   # solo dijo el complemento y tiene varias entradas: que el modelo pregunte o liste
        except Exception:  # noqa: BLE001 - fuera de QGIS
            act, score = None, 0
        if act is not None and score >= 0.9 and act["activa"]:
            return _plan("Abro «%s»." % act["ruta"], [{"tool": "run_app_action", "args": {"action": act["ruta"]}}])
    return None
