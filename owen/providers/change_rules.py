"""Peticiones de cambios entre fechas con imágenes de satélite, puntos para revisarlos y exactitud (v16)."""

import importlib.util
import os
import re
from datetime import date

from ..core import change, inegi
from ..core.text import normalize
from .course_rules import _ask, _layers, _named, _plan

_SAT = re.compile(r"\b(?:sentinel|satelit\w*|satellites?|desde el espacio)\b")
_CHANGE = re.compile(r"\b(?:cambi\w*|compar\w*|deforest\w*|crecio|crecimiento|perdi\w*|nuev[oa]s?|chang\w*|mud\w*|new)\b")
_WHAT = re.compile(r"\b(?:que|what|qu ?est ce qui|o que) (?:ha |a |has )?(?:cambi\w*|chang\w*|mudou)\b")
_OTHER = re.compile(r"\b(?:poblacion|habitantes|censo|sism\w*|temblor\w*|clima\w*|precio\w*|version\w*|capas?|layout|color\w*|gif|video|animacion|"
                    r"worldcover|cobertura del suelo|uso (?:de|del) suelo|land cover|dashboard|landsat)\b")
_VIEW = re.compile(r"\b(?:(?:esta|la) (?:vista|pantalla|zona visible)|(?:lo )?que (?:se )?ve\w*(?: en pantalla)?|vista (?:actual|del mapa)|aqui)\b")
_TOPICS = ((r"\b(?:construccion\w*|construid\w*|urban\w*|edific\w*|obras?|mancha urbana)\b", "construccion"),
           (r"\b(?:agua|laguna|lago|presa|rio|inundac\w*|embalse)\b", "agua"),
           (r"\b(?:deforest\w*|vegetacion|bosque|selva|arbol\w*|verde|ndvi|cultivos?)\b", "vegetacion"))
_POINTS = re.compile(r"\bpuntos\b.*\b(?:revisar|verificar|validar|comprobar|verificacion|revision|validacion)\b")
_ACCURACY = re.compile(r"\b(?:exactitud|precision|que tan (?:exacto|bueno|bien)|que tan preciso)\b")
_NAMES = {"vegetacion": "de vegetación", "agua": "de agua", "construccion": "de construcción"}


def _place(text, n):
    """Lugar escrito tras «en»/«de» («en Reynosa entre 2019 y 2024»), sólo si el buscador mundial puede resolverlo."""
    if importlib.util.find_spec("owen.tools.world_zone") is None and not os.path.exists(
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "world_zone.py")):
        return None
    m = re.search(r"\b(?:en|de|in|em|a)\s+((?!(?:20|19)\d\d)[^\d]+?)(?=\s*,?\s*(?:entre|desde|del?|from|between|com|con|with|usando)?\s*(?:las? |el |los )?"
                  r"(?:imagen\w*|sentinel|satelit\w*|(?:19|20)\d\d|ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic|$))", text, re.I)
    if not m:
        return None
    place = re.sub(r"(?i)\s+(?:entre|desde|de|del|con)$", "", m[1].strip(" .,¿?«»"))
    return place if 2 < len(place) < 80 and normalize(place) not in ("satelite", "imagenes", "vegetacion", "cambios") else None


def change_intent(text, n, context=None):
    rasters = _layers(context, "raster")
    made = any(re.match(r"(?:cambios|changes?|mudancas|changements?) ", normalize(x["name"])) for x in rasters)
    if _POINTS.search(n) and (re.search(r"\b(?:cambi\w*|clases?|clasifica\w*|exactitud)\b", n)):
        named = [x for x in rasters if normalize(x["name"]) in n]
        return _plan("Reparto puntos al azar en cada clase para que los revises a la vista.",
                     [{"tool": "change_check_points", "args": dict({"layer": named[0]["id"]} if len(named) == 1 else {},
                                                                   **({"per_class": int(m[1])} if (m := re.search(r"\b(\d{1,3}) puntos\b", n)) else {}))}])
    if _ACCURACY.search(n) and not re.search(r"\b(?:gps|que es|explica|significa|interpola\w*)\b", n):
        points = [x for x in _layers(context, "point") if re.match(r"(?:puntos para revisar|points to check|pontos para revisar|points a verifier)", normalize(x["name"]))]
        if points and re.search(r"\b(?:cambi\w*|mapa|clasifica\w*|calcula|puntos|clases)\b", n):
            return _plan("Calculo la exactitud con los puntos que ya revisaste.", [{"tool": "change_accuracy", "args": {}}])
        if made and re.search(r"\bcambios?\b", n):
            return _plan("Primero hacen falta puntos revisados: los creo para que elijas qué hay en cada uno.", [{"tool": "change_check_points", "args": {}}])
    if re.search(r"\bdudos[ao]s?\b|\bmatriz de cambios?\b", n) and _CHANGE.search(n):
        pair = _named(n, rasters)
        if len(pair) == 2:
            years = [re.search(r"(?:19|20)\d\d", x["name"]) for x in pair]
            if all(years) and years[0].group() > years[1].group():
                pair.reverse()
            return _plan("Comparo los dos mapas de clases y marco lo que conviene revisar.",
                         [{"tool": "class_change", "args": {"before": pair[0]["id"], "after": pair[1]["id"]}}])
    dates = change.dates_in(text)
    satellite = bool(_SAT.search(n))
    if not _CHANGE.search(n) or _OTHER.search(n):
        return None
    since = re.search(r"\b(?:desde|since|depuis)\b", n)
    if len(dates) == 1 and since:
        dates.append(date.today().strftime("%Y-%m") if len(dates[0]) > 4 else str(date.today().year))
    if not satellite and not (_WHAT.search(n) and len(dates) == 2):
        return None
    # las dos imágenes ya abiertas, una por fecha («Pérdida 2001-2024» no es una imagen de 2024)
    if not inegi.codes_in(text) and any(sum(d.replace("-", "") in re.sub(r"\D", "", x["name"]) for d in dates) == 1 for x in rasters):
        return None                                      # ya tiene las imágenes abiertas: compare_periods
    if len(dates) != 2:
        if len(dates) < 2 and re.search(r"\b(?:descarg|baja)\w*", n):
            return None                                  # bajar una sola imagen
        return _ask("¿Entre qué dos fechas comparo? Por ejemplo: «entre 2019 y 2024» o «de marzo de 2020 a marzo de 2024».")
    args, codes, layers = {"before": dates[0], "after": dates[1]}, inegi.codes_in(text), _named(n, _layers(context, "polygon"))
    if codes:
        args["codes"] = codes[:1]
    elif len(layers) == 1:
        args["area"] = layers[0]["id"]
    elif _VIEW.search(n):
        args["area"] = "vista"
    else:
        from .global_raster_rules import _state
        place = _place(text, n)
        if place:
            args["area"] = place
        elif _state(n):
            args["state"] = _state(n)
        else:
            return _ask("¿De qué zona? Puede ser una capa de polígonos, una clave de carta o «esta vista».") if satellite else None
    topic = next((t for pattern, t in _TOPICS if re.search(pattern, re.sub(r"\b%s\b" % re.escape(normalize(str(args.get("area", "")))), "", n))), None)
    if topic:
        args["topic"] = topic
    return _plan("Busco imágenes de Sentinel-2 de las dos fechas, en la misma época del año, y marco los cambios y las zonas dudosas.",
                 [{"tool": "satellite_change", "args": args}])


def to_spanish_phrase(text, context=None):
    n = re.sub(r"\b(?:satelital|satellitaire)\b", "satelite", normalize(text))
    if re.search(r"\b(?:points?|pontos?)\b.*\b(?:check|verify|review|validate|revisar|verificar|verifier|valider)\b.*\b(?:chang|mudanc|class)", n):
        m = re.search(r"\b(\d{1,3}) (?:points?|pontos?)\b", n)
        return "crea %spuntos para revisar los cambios" % (m[1] + " " if m else "")
    if re.search(r"\b(?:accura(?:cy|te)|exatidao|acuracia|exactitude)\b", n) and re.search(r"\b(?:chang\w*|map\w*|carte|mudanc\w*)\b", n):
        return "calcula la exactitud del mapa de cambios"
    if not _SAT.search(n) and not _WHAT.search(n) or not _CHANGE.search(n) or _OTHER.search(n) and not _SAT.search(n):
        return None
    dates = change.dates_in(text)
    if len(dates) == 1 and re.search(r"\b(?:since|desde|depuis)\b", n):
        when = "desde %s" % dates[0]
    elif len(dates) == 2:
        when = "entre %s y %s" % tuple(dates)
    else:
        return None
    layers, codes = _named(n, _layers(context, "polygon")), inegi.codes_in(text)
    view = re.search(r"\b(?:this (?:view|area)|(?:map|current) view|on screen|here|esta (?:vista|area)|na tela|nesta (?:vista|area)|cette (?:vue|zone)|ici|a l ecran)\b", n)
    where = codes[0] if codes else "«%s»" % layers[0]["name"] if len(layers) == 1 else "esta vista" if view else None
    topic = next((" " + v for k, v in ((r"\b(?:deforest\w*|vegetation|vegetacao|forest|floresta|foret|desmatamento)\b", _NAMES["vegetacion"]),
                                       (r"\b(?:water|agua|eau|lake|reservoir)\b", _NAMES["agua"]),
                                       (r"\b(?:construction|building\w*|urban\w*|construc\w*|batiment\w*)\b", _NAMES["construccion"])) if re.search(k, n)), "")
    return "compara con satélite los cambios%s%s %s" % (topic, " en " + where if where else "", when)
