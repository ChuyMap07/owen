"""Hidrología y terreno."""

import re
from ..core.text import normalize
from .course_layers import _plan, _ask, _layers, _named, _dem, _basin, _streams, _num


# ============================================================================== hidrología y terreno
def hydro_intent(text, n, context):
    if not context:
        return None
    # Strahler
    if re.search(r"\bstrahler\b|\borden(?:es)? de (?:los )?(?:rios|cauces|corrientes|drenaje)\b|\bjerarquiza", n):
        s, d = _streams(n, context), _dem(n, context)
        args = {}
        if s:
            args["layer"] = s["id"]
        if d:
            args["dem"] = d["id"]
        if not args:
            return _ask("Para el orden de Strahler necesito una capa de ríos o el MDE para extraer la red.")
        return _plan("Clasifico %s por orden de Strahler con su simbología." % (
            "«%s»" % s["name"] if s else "la red que extraigo de «%s»" % d["name"]),
            [{"tool": "stream_order", "args": args}])
    # clases de pendiente
    if re.search(r"\b(?:clasifica|reclasifica|categoriza|agrupa|divide|separa|rangos?|clases?|categorias?)\b.*"
                 r"\bpendientes?\b|\bpendientes?\b.*\b(?:en|por) (?:clases|categorias|rangos)\b|"
                 r"\bpendientes? (?:superiores|mayores|arriba|por encima|inferiores|menores) (?:a|de)\b", n):
        d = _dem(n, context)
        rasters = _layers(context, "raster")
        slope_l = next((l for l in _named(n, rasters) if normalize(l["name"]).startswith("pendiente")), None) or \
            next((l for l in rasters if normalize(l["name"]).startswith("pendiente")), None)
        src = slope_l or d
        if src is None:
            return _ask("¿De qué MDE clasifico las pendientes? No veo ningún ráster de elevación.")
        nums = [x.replace(",", ".") for x in re.findall(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(?:°|grados|%|por ?ciento)?",
                                                        re.sub(r"\b(?:en|de) \d+ (?:clases|categorias)\b", " ", n))]
        args = {"dem": src["id"]}
        if nums:
            args["breaks"] = ",".join(nums)
        if re.search(r"porcentaje|por ?ciento|%", n):
            args["unit"] = "porcentaje"
        return _plan("Clasifico las pendientes de «%s» en categorías." % src["name"],
                     [{"tool": "reclassify_slope", "args": args}])
    # depresiones
    if re.search(r"\bdepresion\w*|\bsumideros?\b|\bhondonadas?\b|\bsinks?\b", n) and \
            re.search(r"\b(?:identifica|encuentra|detecta|busca|calcula|localiza|saca|muestra|marca|cuales)\w*", n):
        d = _dem(n, context)
        if d:
            return _plan("Busco las depresiones de «%s» (relleno del MDE)." % d["name"],
                         [{"tool": "find_depressions", "args": {"dem": d["id"]}}])
    # dirección / acumulación de flujo
    if re.search(r"\b(?:direccion|acumulacion)(?:es)? de(?:l)? flujo\b|\bflujo acumulado\b|\bflow (?:direction|"
                 r"accumulation)\b", n):
        d = _dem(n, context)
        if d:
            return _plan("Calculo la dirección y la acumulación de flujo de «%s»." % d["name"],
                         [{"tool": "flow_accumulation", "args": {"dem": d["id"]}}])
    # red de drenaje
    if re.search(r"\b(?:identifica|extrae|genera|obten|calcula|saca|traza|delimita|crea)\w*\b.*\bred (?:de drenaje|"
                 r"hidrografica|de cauces|fluvial)\b", n) and not re.search(r"\bdensidad\b", n):
        d = _dem(n, context)
        if d:
            return _plan("Extraigo la red de drenaje de «%s» con su orden de Strahler." % d["name"],
                         [{"tool": "stream_order", "args": {"dem": d["id"]}}])
    # densidad de drenaje
    if re.search(r"\bdensidad de drenaje\b", n) and not re.match(r"^[¿?]?\s*(?:que|por que|como)\b", n):
        b, s = _basin(n, context), _streams(n, context)
        if b and s:
            return _plan("Calculo la densidad de drenaje de «%s» con «%s»." % (b["name"], s["name"]),
                         [{"tool": "drainage_density", "args": {"rivers": s["id"], "basin": b["id"]}}])
        if b is None:
            return _ask("¿Cuál es la capa de la cuenca (polígono)? Para la densidad de drenaje necesito la cuenca y "
                        "los ríos.")
        return _ask("¿Cuál es la capa de ríos? Para la densidad de drenaje necesito la cuenca y los ríos (o pídeme "
                    "primero «identifica la red de drenaje del MDE»).")
    # cauce principal
    if re.search(r"\bcauce principal\b|\bcause principal\b|\brio principal\b|\bcorriente principal\b|"
                 r"\bmain (?:channel|stream)\b", n) and not re.match(r"^[¿?]?\s*(?:que|por que)\b", n) and \
            not re.search(r"\binundab|\binundacion|\bdeslizamient|\bproximidad", n):
        s, d, b = _streams(n, context), _dem(n, context), _basin(n, context)
        args = {}
        if s:
            args["layer"] = s["id"]
        if d:
            args["dem"] = d["id"]
        if b:
            args["basin"] = b["id"]
        if not s and not d:
            return _ask("Para el cauce principal necesito la red de ríos o el MDE.")
        return _plan("Identifico el cauce principal%s." % (" de «%s»" % b["name"] if b else ""),
                     [{"tool": "main_channel", "args": args}])
    # curva hipsométrica
    if re.search(r"\bhipsometri\w*|\barea entre curvas\b|\bhypsometric\b", n) and \
            not re.match(r"^[¿?]?\s*(?:que es|que significa|para que)\b", n):
        b, d = _basin(n, context), _dem(n, context)
        if not b or not d:
            return _ask("Para la curva hipsométrica necesito la cuenca (polígono) y el MDE%s." % (
                "; no encontré la cuenca" if not b else "; no encontré el MDE"))
        args = {"basin": b["id"], "dem": d["id"]}
        step = _num(r"\bcada (\d+(?:[.,]\d+)?)\s*(?:m|metros)\b", n) or \
            _num(r"\b(?:intervalo|equidistancia)\s*(?:de)?\s*(\d+(?:[.,]\d+)?)", n)
        if step:
            args["interval"] = step
        return _plan("Hago la curva hipsométrica de «%s»%s." % (b["name"], " (curvas cada %g m)" % step if step else ""),
                     [{"tool": "hypsometric_curve", "args": args}])
    # morfometría: área, perímetro, Gravelius, forma
    if re.search(r"\bgravelius\b|\bcompacidad\b|\bmorfometri\w*|\bfactor de forma\b|\bcircularidad\b|"
                 r"\b(?:area|perimetro)\b.*\bcuenca\b|\bcuenca\b.*\b(?:area|perimetro)\b", n) and \
            not re.match(r"^[¿?]?\s*(?:que es|que significa|para que|por que)\b", n):
        b = _basin(n, context)
        if b is None:
            return _ask("¿Cuál es la capa de la cuenca (polígono)? Si aún no la tienes: «delimita la cuenca con "
                        "salida en x, y».")
        args = {"basin": b["id"]}
        d, s = _dem(n, context), _streams(n, context)
        if d:
            args["dem"] = d["id"]
        if s:
            args["streams"] = s["id"]
        return _plan("Calculo la morfometría de «%s» (área, perímetro, Gravelius…)." % b["name"],
                     [{"tool": "basin_morphometry", "args": args}])
    return None
