"""Solicitudes explícitas de productos mundiales."""
import re
from ..core import inegi
from .course_rules import _ask, _layers, _named, _plan


def _state(n):
    """Estado de México nombrado en la frase (su nombre corto del Marco), o None."""
    from ..core import marco
    cves = [c for c in marco.states_in(n) if c != "00"]
    return marco.state(cves[0])["short"] if len(cves) == 1 else None


def global_raster_intent(text, n, context=None):
    if not re.search(r"\b(?:descarg\w*|baja\w*|trae|download|baixe|telecharge|obten)\b", n) and not re.match(
            r"(?:dame |muestra )?(?:una |la )?(?:imagen|escena)\b|(?:que |cuanta )?cobertura\b", n):
        return None
    if re.search(r"\bsentinel[ -]?2\b", n):
        source = "sentinel2"
    elif re.search(r"\bworld\s?cover\b", n):
        source = "worldcover"
    elif re.search(r"\b(?:copernicus|glo[- ]?30)\b", n):
        source = "copernicus_dem"
    else:
        return None
    args = {}
    codes = inegi.codes_in(text)
    layers = _named(n, _layers(context, "polygon"))
    country = re.search(r"\b(?:pais|country|pays)\s+([a-z ]+?)(?=\s+(?:del?|desde|entre|en|con)\s|\d|[.,!?]|$)", n)
    if codes:
        args["codes"] = codes
    elif len(layers) == 1:
        args["area"] = layers[0]["id"]
    elif country:
        args["country"] = country[1].strip()
    elif _state(n):
        args["state"] = _state(n)
    else:
        return _ask("Indica una carta, un estado, una capa de polígonos o un país. Para una zona grande selecciona "
                    "un polígono.")
    if source == "sentinel2":
        dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", n)
        month = re.search(r"\b(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|"
                          r"noviembre|diciembre)(?: de| del)? ((?:19|20)\d\d)\b", n)
        if not dates and month:   # «de enero de 2025» = todo ese mes
            import calendar
            names = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
                     "octubre", "noviembre", "diciembre"]
            m = names.index("septiembre" if month[1] == "setiembre" else month[1]) + 1
            y = int(month[2])
            dates = ["%d-%02d-01" % (y, m), "%d-%02d-%02d" % (y, m, calendar.monthrange(y, m)[1])]
        if not dates:
            return _ask("Indica una fecha o dos fechas en formato AAAA-MM-DD.")
        args.update(start=dates[0], end=dates[-1])
        cloud = re.search(r"(\d{1,3})\s*%", n)
        if cloud:
            args["max_cloud"] = int(cloud[1])
    return _plan("Descargo el recorte de la fuente mundial.", [{"tool": "download_"+source, "args": args}])
