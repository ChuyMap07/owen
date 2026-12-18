"""Reglas para la fuente SMN-CONAGUA (estaciones climatológicas), en es/en/pt/fr (normalize quita acentos):

- «muestra las estaciones climatológicas (operando) (de Tamaulipas)»            → show_smn_stations
- «descarga / actualiza las estaciones climatológicas del SMN»                   → download_smn_stations
- «descarga los datos diarios y normales de la estación 28001 y 28165»           → download_smn_data(stations)
- «descarga los datos de las estaciones que caen en ese polígono / en la cuenca» → download_smn_data(area)
- «descarga los datos de las estaciones seleccionadas»                           → download_smn_data(area=capa)
- «¿qué estaciones caen en la cuenca?»                                           → smn_stations_for_area
- «¿qué estaciones tengo descargadas?»                                           → list_smn_downloads
"""

import re

from ..core import inegi

from ..core import smn

STATIONS = re.compile(r"\b(?:estacion(?:es)?|stations?|estac(?:ao|oes)|smn|conagua|meteorologic\w*|climatologic\w*|"
                      r"climatologiques?|meteo)\b")
_STRONG = re.compile(r"\b(?:smn|conagua|climatologic\w*|climatologiques?|meteorologic\w*|weather stations?|"
                     r"stations? meteo\w*|climate stations?)\b")
_SHOW = re.compile(r"\b(?:muestra\w*|busca\w*|buscame|localiza\w*|ubica\w*|encuentra\w*|ensena\w*|carga\w*|agrega\w*|anade\w*|pon|ponme|abre|ver|veo|quiero ver|"
                   r"show|load|add|open|display|see|put|mostre|carregue|adicione|abra|affiche|charge|ajoute|montre|"
                   r"voir)\b")
_DOWN = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alas|ala)|obten\w*|consigue\w*|traeme|actualiz\w*|"
                   r"download\w*|fetch|get|grab|update|refresh|baix\w*|atualiz\w*|telecharg\w*|mets a jour|"
                   r"mettre a jour|actualise\w*)\b")
_UPDATE = re.compile(r"\b(?:actualiz\w*|update|refresh|atualiz\w*|mets a jour|mettre a jour|actualise\w*)\b")
_DATA = re.compile(r"\b(?:datos|data|dados|donnees|registros?|records?|series?|normales|normals|normais|diarios|"
                   r"daily|mensuales|monthly|mensais|extremos|extremes|lluvia|precipitacion|temperatura\w*|"
                   r"rainfall|precipitation|chuva|pluie)\b")
_SELECTED = re.compile(r"\b(?:seleccionad\w*|selected|selecionad\w*|selectionnee?s?)\b")
_AREA = re.compile(r"\b(?:caen?|caigan|cubren?|tocan?|dentro|adentro|fall\w*|inside|within|caem|ficam|estao|"
                   r"tombent|tombe|se trouvent)\b|\b(?:de|en|para|of|in|for|da|do|na|no|de la|du|dans) "
                   r"(?:el |la |mi |ese |este |esa |esta |my |the |this |that |meu |minha |esse |ma |mon |ce |"
                   r"cette )?(?:poligono|polygon|poligonos|area de estudio|zona de estudio|study area|"
                   r"area d etude|zone d etude|area|zona|zone|cuenca|municipio)\b")
_WHICH = re.compile(r"^[¿]?(?:que|cuales|cuantas|which|what|how many|quais|quantas|quelles?|combien)\b")
_MINE = re.compile(r"\b(?:tengo|descargad\w*|downloaded|have|tenho|baixad\w*|j ai|telechargee?s)\b")
_OPER = re.compile(r"\b(?:operando|operativas?|activas?|en operacion|en servicio|operating|active|working|"
                   r"operantes?|ativas?|en service|actives?)\b")
_SUSP = re.compile(r"\b(?:suspendidas?|inactivas?|suspended|inactive|suspensas?|inativas?|suspendues?)\b")
KIND_ES = {"diarios": "diarios", "mensuales": "mensuales", "extremos": "extremos", "normales_9120": "normales 1991-2020",
           "normales_8110": "normales 1981-2010", "normales_7100": "normales 1971-2000",
           "normales_6190": "normales 1961-1990"}


# Estaciones que no son climatológicas («descarga las estaciones de bomberos» no es el catálogo del SMN)
_OTHER = re.compile(r"\b(?:estacion(?:es)?|estac(?:ao|oes)|stations?) (?:de |del |da |do |des |du )?(?:bomber\w*|bombeir\w*|"
                    r"pompiers?|servicio|servico|service|gasolin\w*|essence|policia|police|metro|tren|trem|train|"
                    r"ferrocarril|autobus\w*|onibus|bus|bombeo|bombeamento|pompage|radio|carga|recarga|charging|"
                    r"recharge|transferencia|policiais)\b|\b(?:fire|gas|police|train|subway|bus|pumping|charging|"
                    r"service|radio) stations?\b")


def is_smn(text, n, context=None):
    """¿Habla de estaciones climatológicas? («estación 28001», «estaciones del SMN», «weather stations», «qué
    estaciones caen en la cuenca» o simplemente «estaciones» si ya hay algo del SMN en el proyecto)."""
    if _STRONG.search(n):
        return True
    if not re.search(r"\b(?:estacion(?:es)?|stations?|estac(?:ao|oes))\b", n) or _OTHER.search(n):
        return False
    ctx = smn.plain(context or "")
    if context:      # «estaciones de bomberos», «estaciones de servicio»…: una capa del proyecto, no el SMN
        from ..core import gis_knowledge as gk
        mine = [l for l in gk.context_layers(context) if re.search(r"estacion|station|estac", smn.plain(l["name"]))
                and "estaciones climatologicas smn" not in smn.plain(l["name"])]
        if mine and (gk.mentioned_layers(text, mine) or not smn.stations_in(text)):
            return False
    return bool(smn.stations_in(text)) or bool(_DATA.search(n)) or bool(_AREA.search(n)) or \
        "estaciones del smn" in ctx or "estaciones climatologicas smn" in ctx


def stations_layer(context):
    """Id de la capa de estaciones del SMN en el proyecto (para «las seleccionadas»)."""
    from ..core import gis_knowledge as gk
    for l in gk.context_layers(context or ""):
        if "estaciones climatologicas smn" in smn.plain(l["name"]):
            return l["id"], l["name"]
    return "capa activa", None


def area_of(text, context):
    from .source_rules import area_layer
    return area_layer(text, context)


def _situacion(n):
    n = re.sub(r"\b(?:capa|layer|camada|couche) ac?tiv\w*", " ", n)      # «la capa activa» no es «activas»
    if _SUSP.search(n):
        return "suspendida"
    if _OPER.search(n):
        return "operando"
    return None


def smn_intent(text, n, context=None):
    if not is_smn(text, n, context):
        return None
    codes = smn.stations_in(text)
    kinds = smn.kinds_in(text)
    sit = _situacion(n)
    if _WHICH.search(n) and _MINE.search(n) and not codes:
        return "plan", {"message": "Reviso lo que hay descargado del SMN.",
                        "steps": [{"tool": "list_smn_downloads", "args": {}}]}
    chart = inegi.codes_in(text) if not codes else []
    if chart and not _DOWN.search(n) and re.search(r"\b(?:que|cuales|cuantas|hay|busca\w*|encuentra\w*|which|what|"
                                                   r"how many|quais|quelles?)\b", n):
        near = bool(re.search(r"\b(?:cerca\w*|alrededor|proxim\w*|vecin\w*|near\w*|around|perto|pres|autour)\b", n))
        args = {"area": chart[0]}
        if near:
            args["margin_km"] = 10
        if sit:
            args["situacion"] = sit
        return "plan", {"message": "Busco qué estaciones del SMN hay %s la carta %s." % (
            "cerca de" if near else "en", chart[0]), "steps": [{"tool": "smn_stations_for_area", "args": args}]}
    area_words = bool(_AREA.search(n)) and not codes
    if _WHICH.search(n) and area_words and not _DOWN.search(n):
        area, name = area_of(text, context)
        args = {"area": area}
        if sit:
            args["situacion"] = sit
        return "plan", {"message": "Busco qué estaciones del SMN caen en esa área.",
                        "steps": [{"tool": "smn_stations_for_area", "args": args}]}
    wants_data = bool(codes) or bool(kinds) or bool(_DATA.search(n))
    if _DOWN.search(n) and wants_data and not (_UPDATE.search(n) and not codes and not kinds and
                                               not re.search(r"\b(?:datos|data|dados|donnees)\b", n)):
        args = {}
        if codes:
            args["stations"] = codes
            what = ("la estación %s" % codes[0]) if len(codes) == 1 else ("%d estaciones (%s)" % (
                len(codes), ", ".join(codes)))
            msg = "Descargo del SMN los datos de %s." % what
        elif _SELECTED.search(n):
            area, name = stations_layer(context)
            args["area"] = area
            msg = "Descargo del SMN los datos de las estaciones seleccionadas."
        elif area_words:
            area, name = area_of(text, context)
            args["area"] = area
            msg = ("Descargo del SMN los datos de las estaciones que caen en «%s»." % name) if name else \
                "Descargo del SMN los datos de las estaciones que caen en la capa activa."
            if sit:
                args["situacion"] = sit
        else:
            return None                       # «descarga datos de lluvia» sin decir de qué estaciones
        if kinds:
            args["kinds"] = [KIND_ES[k] for k in kinds]
        return "plan", {"message": msg, "steps": [{"tool": "download_smn_data", "args": args}]}
    if _DOWN.search(n) and not codes:
        return "plan", {"message": "Bajo el catálogo de estaciones climatológicas del SMN.",
                        "steps": [{"tool": "download_smn_stations", "args": {}}]}
    if _SHOW.search(n) and not codes and not kinds:
        args = {}
        if sit:
            args["situacion"] = sit
        st = smn.state_in(text)
        if st:
            args["estado"] = st.title()
        msg = "Muestro las estaciones climatológicas del SMN%s%s." % (
            (" (%s)" % sit) if sit else "", (" de %s" % st.title()) if st else "")
        return "plan", {"message": msg, "steps": [{"tool": "show_smn_stations", "args": args}]}
    return None


def to_spanish_phrase(text, context=None):
    """Lo mismo en en/pt/fr → una frase en español que las reglas entienden (claves, capas y estados intactos)."""
    from ..core.text import normalize
    n = normalize(text).replace("’", "'")
    found = smn_intent(text, n, context)
    if not found:
        return None
    step = found[1]["steps"][0]
    tool, args = step["tool"], step["args"]
    kinds = " ".join(args.get("kinds", []))
    data = ("los datos %s" % kinds).strip()
    if tool == "list_smn_downloads":
        return "que estaciones del smn tengo descargadas"
    if tool == "download_smn_stations":
        return "descarga las estaciones climatologicas del smn"
    if tool == "show_smn_stations":
        out = "muestra las estaciones climatologicas"
        if args.get("situacion"):
            out += " " + ("operando" if args["situacion"] == "operando" else "suspendidas")
        if args.get("estado"):
            out += " de %s" % args["estado"]
        return out
    area_name = None
    if args.get("area") and args["area"] != "capa activa":
        _id, area_name = area_of(text, context)
    where = ("«%s»" % area_name) if area_name else "este poligono"
    sit = (" " + ("operando" if args.get("situacion") == "operando" else "suspendidas")) if args.get("situacion") else ""
    if tool == "smn_stations_for_area":
        return "que estaciones%s del smn caen en %s" % (sit, where)
    if args.get("stations"):
        return "descarga %s de las estaciones %s" % (data, " y ".join(args["stations"]))
    if _SELECTED.search(n):
        return "descarga %s de las estaciones seleccionadas" % data
    return "descarga %s de las estaciones%s del smn que caen en %s" % (data, sit, where)
