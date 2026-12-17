"""Reglas de los ejercicios de clase (hidrología, terreno, percepción remota, vectorial, datos, cartografía y
automatización): reconocen la orden, eligen las capas del proyecto y arman el plan al instante."""

import re

from ..core import gis_knowledge as gk
from ..core.text import normalize


def _plan(message, steps):
    return "plan", {"message": message, "steps": steps}


def _ask(message):
    return "ask_info", {"message": message}


def _layers(context, *kinds):
    return [l for l in gk.context_layers(context or "") if not kinds or l["kind"] in kinds]


def _named(n, layers):
    """Capas nombradas en la frase: primero las de nombre completo (la más larga), luego las parecidas."""
    full = [l for l in layers if normalize(l["name"]) in n]
    if full:
        full.sort(key=lambda l: -len(l["name"]))
        out = []
        for l in full:     # «TIN de mde» contiene «mde»: queda sólo el más largo si se traslapan
            if not any(normalize(l["name"]) in normalize(o["name"]) for o in out):
                out.append(l)
        return out
    return gk.mentioned_layers(n, layers)


_DEM_RX = r"mde|mdt|dem|dtm|elev|srtm|alos|lidar|tin|idw|cem|altim|relieve"
_DERIVED = r"^(?:pendiente|sombreado|orientacion|aspect|slope|hillshade|curvatura|rugosidad|ndvi|ndwi|ndbi|clasif|" \
           r"acumulacion|direccion|depresiones|subcuencas)"


def _dem(n, context):
    rasters = _layers(context, "raster")
    named = [l for l in _named(n, rasters)
             if not re.search(r"landsat|sentinel|imagen|uso|clasif|ndvi", normalize(l["name"]))]
    if named:
        return named[0]
    pool = [l for l in rasters if re.search(_DEM_RX, normalize(l["name"]))
            and not re.search(_DERIVED, normalize(l["name"]))]
    if len(pool) > 1:
        plain = [l for l in pool if not re.search(r"recortad|cortad|\(epsg|reproyect|copia", normalize(l["name"]))]
        pool = plain if len(plain) == 1 else sorted(pool, key=lambda l: len(l["name"]))[:1]
    if not pool and len(rasters) == 1:
        pool = rasters
    return pool[0] if pool else None


def _basin(n, context):
    polys = _layers(context, "polygon")
    named = _named(n, polys)
    named = [l for l in named if re.search(r"cuenca|basin|watershed|bacia|bassin", normalize(l["name"]))] or named
    if named:
        return named[0]
    pool = [l for l in polys if re.search(r"cuenca|basin|watershed|bacia|bassin", normalize(l["name"]))
            and not re.search(r"subcuenca", normalize(l["name"]))]
    return pool[-1] if pool else None


def _streams(n, context):
    lines = _layers(context, "line")
    named = [l for l in _named(n, lines) if re.search(r"rio|cauce|drenaj|stream|corriente|arroyo|hidro|river",
                                                       normalize(l["name"]))
             and (normalize(l["name"]) in n or not re.search(r"cauce principal|strahler", normalize(l["name"])))] or \
        [l for l in _named(n, lines) if "rio" in n or "red" in n]
    if named:
        return named[0]
    pool = [l for l in lines if re.search(r"rio|cauce|drenaj|stream|corriente|arroyo|hidro|river",
                                          normalize(l["name"]))
            and not re.search(r"cauce principal|strahler", normalize(l["name"]))]
    return pool[0] if pool else None


def _num(rx, n, cast=float):
    m = re.search(rx, n)
    return cast(m.group(1).replace(",", ".")) if m else None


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


# ============================================================================== utilidades de capas
_LINE_RX = re.compile(r"^-\s*(?P<name>.+?) \[id=(?P<id>[^\]]+)\](?P<rest>.*)$", re.M)
_QUESTION = re.compile(r"^[¿?]?\s*(?:que es|que son|que significa|que diferencia|que diferencias|que relacion|"
                       r"que consecuencias|que limitaciones|que informacion|que errores|por que|para que|como se|"
                       r"cual es la diferencia|cuales son)\b")


def _fields(context, layer_id):
    for m in _LINE_RX.finditer(context or ""):
        if m.group("id") == layer_id:
            f = re.search(r"campos: (.*)$", m.group("rest"))
            if f:
                return [x.split(":")[0].strip() for x in f.group(1).split(",") if x.strip()]
    return []


def _bands(context, layer_id):
    for m in _LINE_RX.finditer(context or ""):
        if m.group("id") == layer_id:
            b = re.search(r"(\d+) bandas?", m.group("rest"))
            return int(b.group(1)) if b else 1
    return 1


def _field_in(n, fields, prefer=None):
    """Campo nombrado en la frase (por nombre exacto) o el preferido por patrón."""
    for f in sorted(fields, key=len, reverse=True):
        if re.search(r"(?<![\w])%s(?![\w])" % re.escape(normalize(f)), n):
            return f
    if prefer:
        for f in fields:
            if re.search(prefer, normalize(f)):
                return f
    return None


_POB = r"^(pob|poblacion|pobtot|habitantes|hab)"


def _images(context):
    return [l for l in _layers(context, "raster") if _bands(context, l["id"]) >= 3]


def _image(n, context, latest=True):
    imgs = _images(context)
    named = _named(n, imgs)
    if named:
        return named[0]
    if not imgs:
        return None
    yrs = sorted(imgs, key=lambda l: (re.findall(r"(?:19|20)\d\d", l["name"]) or ["0"])[-1])
    return yrs[-1] if latest else yrs[0]


def _two_by_year(n, items):
    """Dos capas de fechas distintas: la anterior y la posterior (por el año del nombre o el orden)."""
    named = [l for l in items if normalize(l["name"]) in n] or gk.mentioned_layers(n, items)
    pool = named if len(named) >= 2 else items
    years = [l for l in pool if re.search(r"(?:19|20)\d\d", l["name"])]
    asked = re.findall(r"\b((?:19|20)\d\d)\b", n)
    if len(asked) >= 2:
        pick = [next((l for l in years if a in l["name"]), None) for a in asked[:2]]
        if all(pick) and pick[0] is not pick[1]:
            return sorted(pick, key=lambda l: re.findall(r"(?:19|20)\d\d", l["name"])[-1])
    if len(years) >= 2:
        ys = sorted(years, key=lambda l: re.findall(r"(?:19|20)\d\d", l["name"])[-1])
        return [ys[0], ys[-1]]
    return pool[:2] if len(pool) >= 2 else None


def _path(text):
    m = re.search(r"(?:\"|«|')([A-Za-z]:[\\/][^\"»']+|/[^\"»']+)(?:\"|»|')", text) or \
        re.search(r"([A-Za-z]:[\\/][^\s,;\"»']+(?: [^\s,;\"»'/\\]+(?=[\\/]))*[^\s,;\"»']*|/(?:[\w.\-]+/)*[\w.\-]+)", text)
    return m.group(1).rstrip(".") if m else None


def _num_es(s):
    """'5,000' -> 5000; '2.5' -> 2.5; '1 000' -> 1000."""
    s = s.strip().replace(" ", "")
    if re.match(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$", s):
        s = s.replace(",", "")
    elif re.match(r"^\d{1,3}(?:\.\d{3})+$", s):
        s = s.replace(".", "")
    else:
        s = s.replace(",", ".")
    v = float(s)
    return int(v) if v == int(v) else v


# ============================================================================== álgebra de mapas
def algebra_intent(text, n, context):
    if not re.search(r"\balgebra de mapas\b|\bcalculadora (?:raster|de raster)\b|\bmap algebra\b|"
                     r"\braster calculator\b", n) or _QUESTION.match(n):
        return None
    rasters = _layers(context, "raster")
    raw = re.split(r"(?i)[áa]lgebra de mapas|calculadora (?:r[áa]ster|de r[áa]ster)|map algebra|raster calculator",
                   text, maxsplit=1)[-1]
    raw = re.sub(r"^\s*(?:con|:|de|para|usando|la f[óo]rmula|f[óo]rmula)\s*", "", raw).strip(" :.")
    if not re.search(r"[-+*/<>=^()]|\b(?:and|or|y|o)\b", raw) or not rasters:
        return _ask("¿Qué fórmula aplico? Escribe las capas por su nombre, p. ej. «álgebra de mapas: mde * 2», "
                    "«(landsat_2023@5 - landsat_2023@4) / (landsat_2023@5 + landsat_2023@4)» o «mde > 2000».")
    expr = raw
    for l in sorted(rasters, key=lambda l: -len(l["name"])):
        nm = l["name"]
        expr = re.sub(r'(?<![\w"@])%s@(\d+)' % re.escape(nm), lambda m, nm=nm: '"%s@%s"' % (nm, m.group(1)), expr,
                      flags=re.I)
        expr = re.sub(r'(?<![\w"@])%s(?![\w@"])' % re.escape(nm), '"%s@1"' % nm, expr, flags=re.I)
    if '@' not in expr:
        return _ask("No reconozco ninguna capa ráster en «%s». Capas: %s." % (raw, ", ".join(
            "«%s»" % l["name"] for l in rasters)))
    expr = re.sub(r"\by\b", "AND", re.sub(r"\bo\b", "OR", expr))
    return _plan("Aplico el álgebra de mapas %s (cada celda se calcula con los valores de esa misma celda en las "
                 "capas)." % expr, [{"tool": "raster_calculator", "args": {"expression": expr}}])


# ============================================================================== percepción remota
_IDX = {"ndvi": "ndvi", "ndwi": "ndwi", "mndwi": "mndwi", "ndbi": "ndbi", "savi": "savi", "evi": "evi", "nbr": "nbr",
        "ndmi": "ndmi", "bsi": "bsi"}


def rs_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    # cargar Landsat / Sentinel desde carpeta
    if re.search(r"\b(?:carga|cargar|abre|agrega|anade|importa|pon)\w*\b.*\b(?:landsat|sentinel|imagen(?:es)? "
                 r"satelital|escena|bandas)\b", n):
        p = _path(text)
        if p:
            return _plan("Cargo la escena de «%s» como una imagen multibanda (banda n = banda n del sensor)." % p,
                         [{"tool": "load_landsat", "args": {"folder": p}}])
        return _ask("¿En qué carpeta están las bandas (…_B1.TIF … _B7.TIF)? Arrastra una de ellas al chat o "
                    "escribe la ruta, p. ej. C:/landsat/LC08_2023.")
    # composición RGB
    if re.search(r"\b(?:composicion|combinacion|compuesto|composite)\b.*\b(?:rgb|bandas?|color|falso)\b|"
                 r"\bfalso color\b|\bcolor (?:natural|verdadero|real)\b|\brgb \d", n):
        img = _image(n, context)
        if not img:
            return _ask("¿De qué imagen multibanda hago la composición?")
        m = re.search(r"\b(\d{1,2})\s*[-,/ ]\s*(\d{1,2})\s*[-,/ ]\s*(\d{1,2})\b", n) or re.search(r"\b(\d)(\d)(\d)\b", n)
        if m:
            bands = "%s,%s,%s" % m.groups()
        else:
            bands = next((k for k, w in (("infrarrojo", r"falso color|infrarrojo|cir\b"), ("agricultura", r"agricult"),
                                          ("urbano", r"urban"), ("geologia", r"geolog"), ("agua", r"\bagua\b"),
                                          ("vegetacion", r"vegetacion")) if re.search(w, n)), "natural")
        return _plan("Hago la composición %s de «%s»." % (bands.replace(",", "-"), img["name"]),
                     [{"tool": "band_composite", "args": {"layer": img["id"], "bands": bands}}])
    # índices espectrales
    idx = re.findall(r"\b(ndvi|ndwi|mndwi|ndbi|savi|evi|nbr|ndmi|bsi)\b", n)
    if not idx:
        if re.search(r"\bindice (?:de )?(?:vegetacion|verdor)\b", n):
            idx = ["ndvi"]
        elif re.search(r"\bindice (?:de )?agua\b", n):
            idx = ["ndwi"]
        elif re.search(r"\bindice (?:de )?(?:zonas? )?(?:urban|construid|edificad)", n):
            idx = ["ndbi"]
    if idx and not re.search(r"\b(?:compar|cambio|diferencia entre|deforest|perdida)", n):
        imgs = [l for l in _named(n, _images(context))] or ([_image(n, context)] if _image(n, context) else [])
        if not imgs:
            return _ask("¿De qué imagen calculo el %s? No veo imágenes multibanda cargadas." % idx[0].upper())
        steps = [{"tool": "spectral_index", "args": {"layer": im["id"], "index": _IDX[i]}}
                 for im in imgs for i in dict.fromkeys(idx)]
        return _plan("Calculo %s de %s." % (", ".join(i.upper() for i in dict.fromkeys(idx)),
                                            ", ".join("«%s»" % im["name"] for im in imgs)), steps)
    # clasificación no supervisada
    if re.search(r"\bno supervisad|\bk ?-?means\b|\bisodata\b|\bclasificacion automatica\b|\bclusters?\b", n):
        img = _image(n, context)
        if not img:
            return _ask("¿Qué imagen clasifico?")
        k = _num(r"\b(\d{1,2})\s*(?:clases|grupos|categorias|clusters)\b", n, int) or 6
        return _plan("Clasifico «%s» sin muestras (k-means) en %d clases espectrales." % (img["name"], k),
                     [{"tool": "unsupervised_classification", "args": {"layer": img["id"], "classes": k}}])
    # cambio de vegetación / deforestación
    if re.search(r"\bdeforest\w*|\b(?:compar|cambio|cambios|perdida|ganancia|diferencia)\w*\b.*\b(?:vegetacion|"
                 r"cobertura vegetal|ndvi|bosque|verdor)\b", n):
        pair = _two_by_year(n, _images(context) + [l for l in _layers(context, "raster")
                                                   if re.search(r"ndvi", normalize(l["name"]))])
        if pair:
            return _plan("Comparo la vegetación de «%s» (antes) y «%s» (después) con el NDVI." % (
                pair[0]["name"], pair[1]["name"]),
                [{"tool": "vegetation_change", "args": {"before": pair[0]["id"], "after": pair[1]["id"]}}])
        return _ask("Para comparar la vegetación necesito dos imágenes de fechas distintas (o dos NDVI).")
    # cobertura vegetal en un área
    if re.search(r"\bcobertura (?:vegetal|de (?:la )?vegetacion)\b|\bsuperficie (?:con|de) vegetacion\b|"
                 r"\bporcentaje de vegetacion\b", n):
        area = _basin(n, context) or next(iter(_named(n, _layers(context, "polygon"))), None)
        img = _image(n, context)
        if img:
            args = {"layer": img["id"]}
            if area:
                args["area"] = area["id"]
            return _plan("Mido la cobertura vegetal%s con el NDVI de «%s»." % (
                " dentro de «%s»" % area["name"] if area else "", img["name"]),
                [{"tool": "vegetation_cover", "args": args}])
        uso = next((l for l in _layers(context, "polygon") if re.search(r"uso|vegeta|cobertura", normalize(l["name"]))),
                   None)
        if uso and area:
            return _plan("Mido la cobertura de «%s» dentro de «%s»." % (uso["name"], area["name"]),
                         [{"tool": "landuse_stats", "args": {"landuse": uso["id"], "basin": area["id"]}}])
        return _ask("Para la cobertura vegetal necesito una imagen multibanda (o NDVI) o una capa de uso de suelo.")
    return None


# ============================================================================== análisis
def analysis_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    polys = _layers(context, "polygon")
    # localidades dentro de zonas de riesgo
    m = re.search(r"\b(localidades|escuelas|viviendas|poblados|hospitales|pozos|puntos)\b.*\b(?:dentro|ubicad\w*|"
                  r"que (?:estan|caen|quedan)|situad\w*|expuest\w*|afectad\w*)\b.*\b(?:zonas?|areas?) (?:de )?"
                  r"(riesgo|peligro|inundab\w*|inundacion|susceptib\w*|deslizamiento)", n)
    if m:
        pts = _layers(context, "point")
        who = next((l for l in pts if m.group(1)[:5] in normalize(l["name"])), pts[0] if pts else None)
        zone = next((l for l in polys if re.search(r"riesgo|peligro|inundab|suscept|deslizam|amenaza",
                                                     normalize(l["name"]))), None)
        if not who:
            return _ask("¿Cuál es la capa de %s?" % m.group(1))
        if not zone:
            return _ask("No veo una capa de polígonos de zonas de riesgo. Puedo calcularla primero: «identifica las "
                        "zonas inundables» o «susceptibilidad a deslizamientos»; luego cruzo «%s» con ella." %
                        who["name"])
        return _plan("Extraigo las %s de «%s» que caen dentro de «%s»." % (m.group(1), who["name"], zone["name"]),
                     [{"tool": "extract_by_location", "args": {"layer": who["id"], "other": zone["id"],
                                                               "predicate": "intersecta"}}])
    # zonas inundables
    if re.search(r"\binundab\w*|\binundacion(?:es)?\b|\banegab\w*|\bzonas? de inundacion\b|\bflood", n):
        d, s = _dem(n, context), _streams(n, context)
        if not d:
            return _ask("Para las zonas inundables necesito el MDE.")
        if not s:
            return _ask("También necesito los cauces (líneas). Si no los tienes, pídeme primero «identifica la red "
                        "de drenaje de %s»." % d["name"])
        args = {"dem": d["id"], "streams": s["id"]}
        h = _num(r"\b(\d+(?:[.,]\d+)?)\s*(?:m|metros) (?:sobre|por encima|de altura)", n)
        dist = _num(r"\b(\d+(?:[.,]\d+)?)\s*(?:m|metros) (?:de (?:los |el )?(?:cauces?|rios?)|de distancia)", n)
        if h:
            args["max_height"] = h
        if dist:
            args["max_distance"] = dist
        return _plan("Identifico las zonas susceptibles a inundación con la elevación de «%s» y la cercanía a «%s»." %
                     (d["name"], s["name"]), [{"tool": "flood_zones", "args": args}])
    # deslizamientos
    if re.search(r"\bdeslizamient\w*|\bremocion en masa\b|\bderrumbes?\b|\bmovimientos? (?:de ladera|en masa|"
                 r"gravitacional)|\binestabilidad de laderas\b|\blandslide", n):
        d = _dem(n, context)
        if not d:
            return _ask("Para la susceptibilidad a deslizamientos necesito el MDE (pendiente).")
        args = {"dem": d["id"]}
        g = next((l for l in polys if re.search(r"geolog|litolog|roca|carta geo", normalize(l["name"]))), None)
        if g:
            args["geology"] = g["id"]
        veg = _image(n, context) or next((l for l in _layers(context, "raster") if "ndvi" in normalize(l["name"])),
                                         None) or \
            next((l for l in polys if re.search(r"uso|vegeta|cobertura", normalize(l["name"]))), None)
        if veg:
            args["vegetation"] = veg["id"]
        w = re.findall(r"(\d{1,3})\s*%", n)
        if len(w) >= 2:
            args["weights"] = ",".join(str(int(x) / 100.0) for x in w[:3])
        return _plan("Evalúo la susceptibilidad a deslizamientos con la pendiente de «%s»%s%s." % (
            d["name"], ", la geología de «%s»" % g["name"] if g else "",
            " y la vegetación de «%s»" % veg["name"] if veg else ""),
            [{"tool": "landslide_susceptibility", "args": args}])
    # proximidad
    m = re.search(r"\b(?:mapa de |raster de |analisis de )?(?:proximidad|cercania|distancias?) (?:a|al|a las|a los|"
                  r"desde)\b", n)
    if m and not re.search(r"\bcada\b.*\bmas cercan|\bmas cercan", n):
        cands = [l for l in _layers(context, "point", "line", "polygon")]
        tgt = next(iter(_named(n[m.end():], cands)), None) or next(iter(_named(n, cands)), None)
        if not tgt:
            return _ask("¿A qué capa mido la proximidad?")
        args = {"layer": tgt["id"]}
        ds = re.findall(r"\b(\d+(?:[.,]\d+)?)\s*(km|m)\b", n)
        if ds:
            args["distances"] = ",".join(str(_num_es(v) * (1000 if u == "km" else 1)) for v, u in ds)
        return _plan("Hago el mapa de proximidad a «%s»." % tgt["name"],
                     [{"tool": "proximity_map", "args": args}])
    # cambio de uso de suelo
    if re.search(r"\bcambios? (?:en el |de |del )?uso (?:de|del) suelo\b|\bcambios? de cobertura\b|"
                 r"\btransiciones? de uso\b", n):
        cands = [l for l in _layers(context) if re.search(r"uso|cobertura|vegeta|clasif", normalize(l["name"]))]
        pair = _two_by_year(n, cands)
        if not pair:
            return _ask("Para el cambio de uso de suelo necesito dos capas de fechas distintas (polígonos o "
                        "rásters de clases).")
        return _plan("Comparo el uso de suelo de «%s» y «%s»." % (pair[0]["name"], pair[1]["name"]),
                     [{"tool": "landuse_change", "args": {"before": pair[0]["id"], "after": pair[1]["id"]}}])
    # multicriterio (conservación / aptitud)
    if re.search(r"\bmulticriterio\b|\bevaluacion multicriterio\b|\bprioridad\w* de conservacion|\baptitud\b|"
                 r"\bsuperposicion ponderada\b|\bweighted overlay\b", n):
        rasters = [l for l in _layers(context, "raster") if _bands(context, l["id"]) == 1]
        named = [l for l in _named(n, rasters)]
        if len(named) >= 2:
            return _plan("Hago la evaluación multicriterio con %s." % ", ".join("«%s»" % l["name"] for l in named),
                         [{"tool": "weighted_overlay", "args": {"layers": [l["id"] for l in named]}}])
        return _ask("Para la evaluación multicriterio dime los criterios (rásters) y sus pesos, p. ej. «prioridad de "
                    "conservación con NDVI 40%%, pendiente 20%%, distancia a carreteras 40%%» (invertida: lejos de "
                    "carreteras = más prioridad). Rásters disponibles: %s. Si falta alguno, puedo crearlo: NDVI, "
                    "pendiente, mapa de proximidad." % (", ".join("«%s»" % l["name"] for l in rasters) or "ninguno"))
    return None


# ============================================================================== vectorial y archivos
def vector_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    # carpeta de salida
    if re.search(r"\b(?:crea|haz|genera|prepara)\w*\b.*\bcarpeta\b.*\b(?:salida|resultados|productos|proyecto)\b", n):
        m = re.search(r"(?:llamada|que se llame|con el nombre|nombre)\s+[«\"']?([\w\- ]+?)[»\"']?(?:$|[.,])", text, re.I)
        args = {"name": m.group(1).strip()} if m else {}
        subs = re.search(r"subcarpetas?(?: de| para)?\s+(.+)$", n)
        if subs:
            args["subfolders"] = subs.group(1)
        return _plan("Creo la carpeta de resultados.", [{"tool": "make_output_folder", "args": args}])
    # cargar carpeta o archivo
    p = _path(text)
    if p and re.search(r"\b(?:carga|cargar|abre|abrir|agrega|anade|importa|pon|añade)\w*\b", normalize(text)) and \
            not re.search(r"landsat|sentinel|banda", n):
        if re.search(r"\.(shp|gpkg|geojson|json|kml|kmz|tif|tiff|img|asc|gml|dxf|csv|xlsx?)$", p, re.I):
            if not re.search(r"\.(csv|xlsx?)$", p, re.I):
                return _plan("Cargo «%s»." % p, [{"tool": "add_layer_from_file", "args": {"path": p}}])
        elif re.search(r"\b(?:todas|todos|carpeta|directorio)\b", n):
            return _plan("Cargo todas las capas de «%s» en un grupo." % p,
                         [{"tool": "load_folder", "args": {"folder": p}}])
    # organizar capas en grupos
    if re.search(r"\b(?:organiza|ordena|agrupa|acomoda)\w*\b.*\b(?:capas|informacion|panel)\b|\bgrupos? de capas\b", n) \
            and not re.search(r"\bregistros\b|\bpor (?:campo|categoria)\b", n):
        return _plan("Organizo las capas en grupos por tipo.", [{"tool": "organize_layers", "args": {}}])
    # distancia al más cercano
    m = re.search(r"\bdistancia (?:de|desde) (?:cada|las|los) (\w+) (?:a|al|hasta) (?:la|el|los|las)? ?(\w+) mas "
                  r"cercan", n) or re.search(r"\b(\w+) mas cercan\w* (?:a|de) (?:cada )?(\w+)", n)
    if m:
        lays = _layers(context, "point", "line", "polygon")
        a = next((l for l in lays if normalize(l["name"])[:4] == m.group(1)[:4]), None)
        b = next((l for l in lays if normalize(l["name"])[:3] == m.group(2)[:3] and l is not a), None)
        if a and b:
            return _plan("Calculo la distancia de cada entidad de «%s» a «%s» más cercano." % (a["name"], b["name"]),
                         [{"tool": "near_features", "args": {"layer": a["id"], "near_layer": b["id"]}}])
    # Voronoi / Thiessen
    if re.search(r"\bvoronoi\b|\bthiessen\b", n):
        pts = _layers(context, "point")
        tgt = next(iter(_named(n, pts)), None) or (pts[0] if len(pts) == 1 else None)
        if not tgt:
            return _ask("¿De qué capa de puntos hago los polígonos de Voronoi?")
        args = {"layer": tgt["id"]}
        clip = re.search(r"\b(?:recorta\w*|dentro de|limitad\w* a|con el limite de)\b(.*)$", n)
        if clip:
            c = next(iter(_named(clip.group(1), _layers(context, "polygon"))), None)
            if c:
                args["clip"] = c["id"]
        return _plan("Genero los polígonos de Voronoi (Thiessen) de «%s»." % tgt["name"],
                     [{"tool": "voronoi_polygons", "args": args}])
    # conversión de geometría
    m = re.search(r"\b(?:convierte|convertir|pasa|pasar|transforma|transformar|cambia)\w*\b(.*?)\b(?:a|en|como) "
                  r"(puntos|lineas|poligonos)\b", n)
    if m:
        lays = _layers(context, "point", "line", "polygon")
        tgt = next(iter(_named(m.group(1), lays)), None) or next(iter(_named(n, lays)), None)
        if tgt:
            args = {"layer": tgt["id"], "to": m.group(2)}
            if re.search(r"\bvertices\b", n):
                args["method"] = "vertices"
            elif re.search(r"\bcentroides?\b", n):
                args["method"] = "centroides"
            elif re.search(r"\bcada (\d+)", n):
                args["method"], args["distance"] = "intervalo", _num(r"\bcada (\d+(?:[.,]\d+)?)", n)
            elif re.search(r"\bbuffer\b", n):
                args["method"] = "buffer"
            fld = _field_in(n, _fields(context, tgt["id"]))
            if fld and m.group(2) == "poligonos":
                args["field"] = fld
            return _plan("Convierto «%s» a %s." % (tgt["name"], m.group(2)),
                         [{"tool": "convert_geometry", "args": args}])
    # áreas de polígonos
    if re.search(r"\b(?:calcula|obten|mide|saca|agrega|anade|crea|genera)\w*\b.*\b(?:areas?|superficies?)\b", n) and \
            not re.search(r"\bentre curvas\b|\bcuenca\b|\bbuffer\b|\binfluencia\b|\bcobertura\b|\bvegetacion\b|"
                          r"\bzonas? (?:inundab|de riesgo)|\bpendiente", n):
        polys = _layers(context, "polygon")
        units = "km2" if re.search(r"\bkm2|\bkilometros? cuadrados|\bkm²", n) else \
            "m2" if re.search(r"\bm2\b|\bmetros cuadrados", n) else "ha"
        if re.search(r"\btod[oa]s? (?:los |las )?(?:poligonos|capas)\b", n):
            return _plan("Calculo el área de todas las capas de polígonos (%s)." % units,
                         [{"tool": "polygon_areas", "args": {"layer": "todas", "units": units}}])
        tgt = next(iter(_named(n, polys)), None) or (polys[0] if len(polys) == 1 else None)
        if tgt and (re.search(r"\bpoligonos\b|\bcampo\b|\bestadisticas\b|\bhectareas\b|\bha\b", n) or
                    normalize(tgt["name"]) in n):
            return _plan("Calculo el área de los polígonos de «%s» (%s) y sus estadísticas." % (tgt["name"], units),
                         [{"tool": "polygon_areas", "args": {"layer": tgt["id"], "units": units}}])
    return None


# ============================================================================== datos
def data2_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    lays = _layers(context, "point", "line", "polygon", "table")
    tgt = next(iter(_named(n, lays)), None)
    # valores vacíos
    if re.search(r"\b(?:campos?|valores?|registros?|celdas?|datos?) (?:vacios|nulos|faltantes|en blanco|sin "
                 r"(?:dato|valor))\b|\bnulls?\b", n):
        if not tgt:
            return _ask("¿En qué capa busco los campos vacíos?")
        return _plan("Busco los campos vacíos de «%s»." % tgt["name"],
                     [{"tool": "find_empty_values", "args": {"layer": tgt["id"]}}])
    # duplicados
    if re.search(r"\bduplicad\w*|\brepetid\w*", n) and re.search(r"\b(?:elimina|quita|borra|depura|limpia|remueve|"
                                                                  r"busca|encuentra|identifica)\w*", n):
        if not tgt:
            return _ask("¿De qué capa quito los duplicados?")
        args = {"layer": tgt["id"]}
        if re.search(r"\bgeometri", n):
            args["by_geometry"] = True
        fld = _field_in(n, _fields(context, tgt["id"]))
        if fld:
            args["fields"] = [fld]
        return _plan("Quito los registros duplicados de «%s»%s." % (tgt["name"], " por %s" % fld if fld else ""),
                     [{"tool": "remove_duplicates", "args": args}])
    # campo de área en hectáreas
    if re.search(r"\b(?:crea|agrega|anade|nuevo|calcula)\w*\b.*\bcampo\b.*\barea\b|\bcampo (?:de|con) (?:el )?area\b",
                 n) and tgt:
        units = "km2" if re.search(r"km", n) else "m2" if re.search(r"\bm2\b|metros cuadrados", n) else "ha"
        return _plan("Agrego a «%s» el campo area_%s con el área de cada polígono." % (tgt["name"], units),
                     [{"tool": "polygon_areas", "args": {"layer": tgt["id"], "units": units}}])
    # estadísticas por polígono («de localidades por municipio»)
    m = re.search(r"\bestadisticas? (?:de|para) (?:las |los )?(\w+) (?:por|en cada|dentro de cada) (\w+)", n) or \
        re.search(r"\b(?:resume|resumen|suma|total(?:es)?) (?:de )?(?:la )?(?:poblacion de )?(?:las |los )?(\w+) "
                  r"(?:por|en cada) (\w+)", n)
    if m:
        a = next((l for l in lays if normalize(l["name"])[:5] == m.group(1)[:5]), None)
        b = next((l for l in _layers(context, "polygon") if normalize(l["name"])[:5] == m.group(2)[:5]), None)
        if a and b and a is not b:
            fld = _field_in(n, _fields(context, a["id"]), _POB)
            args = {"layer": a["id"], "polygons": b["id"]}
            if fld:
                args["fields"] = [fld]
            return _plan("Resumo «%s» por cada polígono de «%s»%s." % (a["name"], b["name"],
                                                                       " (%s)" % fld if fld else ""),
                         [{"tool": "stats_by_polygon", "args": args}])
    # estadísticas descriptivas de un campo
    if re.search(r"\bestadisticas?(?: descriptivas| basicas)?\b|\bmedia\b.*\bdesviacion\b|\bresumen estadistico\b", n) \
            and tgt and not re.search(r"\bareas?\b|\bsuperficies?\b", n):
        fld = _field_in(n, _fields(context, tgt["id"]), _POB)
        if fld:
            return _plan("Calculo las estadísticas descriptivas de %s en «%s»." % (fld, tgt["name"]),
                         [{"tool": "field_statistics", "args": {"layer": tgt["id"], "field": fld}}])
    # agrupar por categoría
    m = re.search(r"\b(?:agrupa|agrupar|resume|resumir|clasifica|cuenta|totaliza)\w*\b.*\bpor (?:el campo |la "
                  r"categoria |categoria )?(\w+)", n)
    if m and tgt and not re.search(r"\bcapas\b", n):
        fields = _fields(context, tgt["id"])
        gf = next((f for f in fields if normalize(f) == m.group(1)), None) or _field_in(m.group(1), fields)
        if gf:
            args = {"layer": tgt["id"], "group_field": gf}
            vf = _field_in(n.replace(m.group(1), " "), [f for f in fields if f != gf], _POB)
            if vf and re.search(r"\bsuma|\btotal|\bpoblacion|\bpromedio|\bmedia", n):
                args["value_field"] = vf
                args["stat"] = "media" if re.search(r"promedio|media", n) else "suma"
            return _plan("Agrupo los registros de «%s» por %s." % (tgt["name"], gf),
                         [{"tool": "summarize_by_field", "args": args}])
    # SQL
    m = re.search(r"(?is)\b(select\b.+|with\b.+select\b.+)$", text)
    if m and re.search(r"\b(?:sql|consulta|ejecuta|query)\b", n):
        sql = m.group(1).strip().rstrip(".")
        if re.search(r"\bpostgis\b|\bpostgres\w*\b|\bbase de datos\b", n):
            return _plan("Ejecuto la consulta en PostGIS.", [{"tool": "run_postgis_sql", "args": {"sql": sql}}])
        return _plan("Ejecuto la consulta SQL sobre las capas del proyecto (capa virtual).",
                     [{"tool": "create_virtual_layer", "args": {"sql": sql, "name": "Consulta SQL"}}])
    # filtro por población / valor
    m = re.search(r"\b(?:filtra|muestra solo|deja solo|solo muestra|selecciona)\w*\b(.*?)\b(?:con|cuya|que tengan|de)"
                  r"\s+(?:una |la |un |el )?(\w+)\s+(superior|mayor|mas|arriba|por encima|inferior|menor|menos|igual|al menos)(?:es)?"
                  r"\s*(?:a|de|que|o igual a)?\s+(\d[\d,. ]*)", n)
    if m and re.search(r"\bfiltra|\bmuestra solo|\bdeja solo|\bsolo muestra", n):
        layer = next(iter(_named(m.group(1), lays)), None) or tgt
        if layer:
            fields = _fields(context, layer["id"])
            word = m.group(2)
            fld = next((f for f in fields if normalize(f) == word), None) or \
                (next((f for f in fields if re.search(_POB, normalize(f))), None)
                 if re.search(r"poblacion|habitantes|pob", word) else _field_in(word, fields))
            if fld:
                op = {"superior": ">", "mayor": ">", "mas": ">", "arriba": ">", "por encima": ">", "inferior": "<",
                      "menor": "<", "menos": "<", "igual": "=", "al menos": ">="}[m.group(3)]
                val = _num_es(m.group(4).strip().rstrip(".,"))
                expr = '"%s" %s %s' % (fld, op, val)
                return _plan("Filtro «%s»: %s." % (layer["name"], expr),
                             [{"tool": "set_layer_filter", "args": {"layer": layer["id"], "expression": expr}}])
    return None


# ============================================================================== cartografía y layouts
def carto_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    polys = _layers(context, "polygon")
    tgt = next(iter(_named(n, polys)), None)
    # atlas / PDF por entidad
    m = re.search(r"\batlas\b|\b(?:un )?(?:mapa|pdf|lamina)s? (?:en pdf )?(?:por|para) cada (\w+)|\bpdf por (\w+)", n)
    if m:
        word = next((g for g in m.groups() if g), None)
        cov = tgt or next((l for l in polys if word and normalize(l["name"])[:5] == word[:5]), None) or \
            next((l for l in polys if re.search(r"municip", normalize(l["name"]))
                  and re.search(r"municip", n)), None)
        if not cov:
            return _ask("¿Qué capa recorre el atlas (una página por entidad)?")
        args = {"layer": cov["id"]}
        if re.search(r"\bpdf\b|\bexporta", n):
            args["export"] = True
            if re.search(r"\bun solo pdf\b|\bun pdf con todas|\ben un (?:solo )?archivo\b", n):
                args["single_pdf"] = True
        return _plan("Armo un atlas con una página por cada entidad de «%s»%s." % (
            cov["name"], " y exporto los PDF" if args.get("export") else ""),
            [{"tool": "create_atlas", "args": args}])
    # bivariado
    if re.search(r"\bbivariad\w*|\bbivariant\w*", n):
        if not tgt:
            return _ask("¿De qué capa de polígonos hago el mapa bivariado y con qué dos variables?")
        fields = _fields(context, tgt["id"])
        found = [f for f in fields if re.search(r"(?<![\w])%s(?![\w])" % re.escape(normalize(f)), n)]
        dens = re.search(r"\bdensidad\b", n)
        if len(found) >= 2:
            f1, f2 = found[0], found[1]
        elif found and dens:
            f1, f2 = found[0], "densidad"
        else:
            return _ask("¿Qué dos variables cruzo en «%s»? Campos: %s (también puedo usar la densidad)." % (
                tgt["name"], ", ".join(fields)))
        return _plan("Hago el mapa bivariado de «%s» con %s y %s." % (tgt["name"], f1, f2),
                     [{"tool": "bivariate_map", "args": {"layer": tgt["id"], "field1": f1, "field2": f2}}])
    # multivariado
    if re.search(r"\bmultivariad\w*|\bmultivariant\w*|\bvarias variables\b|\bindice compuesto\b", n):
        if not tgt:
            return _ask("¿De qué capa de polígonos hago el mapa multivariado?")
        fields = _fields(context, tgt["id"])
        found = [f for f in fields if re.search(r"(?<![\w])%s(?![\w])" % re.escape(normalize(f)), n)]
        args = {"layer": tgt["id"], "fields": found}
        if re.search(r"\bgrafic|\bpastel|\bpie\b|\bdiagrama", n):
            args["method"] = "graficos"
        return _plan("Hago el mapa multivariado de «%s»%s." % (tgt["name"], " con %s" % ", ".join(found) if found else
                                                              " con sus variables numéricas"),
                     [{"tool": "multivariate_map", "args": args}])
    # densidad (de población)
    if re.search(r"\b(?:mapa|tematico|coropletico)\b.*\bdensidad\b|\bdensidad de (?:poblacion|habitantes|viviendas)\b",
                 n) and not re.search(r"\bdrenaje\b|\bkernel|\bcalor|\bpuntos\b", n):
        if not tgt:
            return _ask("¿De qué capa de polígonos hago el mapa de densidad?")
        fld = _field_in(n, _fields(context, tgt["id"]), _POB if re.search(r"poblac|habit", n) else r"^viv")
        if not fld:
            return _ask("¿Qué campo divido entre el área? Campos de «%s»: %s." % (
                tgt["name"], ", ".join(_fields(context, tgt["id"]))))
        return _plan("Hago el mapa de densidad de «%s» (%s por km²)." % (tgt["name"], fld),
                     [{"tool": "density_map", "args": {"layer": tgt["id"], "field": fld}}])
    # univariado
    if re.search(r"\bunivariad\w*|\bcoropletico\b", n) and tgt:
        fld = _field_in(n, _fields(context, tgt["id"]), _POB)
        if fld:
            return _plan("Hago el mapa univariado (coroplético graduado) de «%s» por %s." % (tgt["name"], fld),
                         [{"tool": "set_graduated_style", "args": {"layer": tgt["id"], "field": fld,
                                                                   "method": "jenks"}}])
    in_layout = "Layouts: ninguno" not in (context or "")
    # leyenda con solo algunas capas
    if re.search(r"\bleyenda\b.*\b(?:solo|solamente|unicamente|personalizada|con)\b", n):
        named = _named(n, _layers(context))
        if named:
            steps = [] if in_layout else [{"tool": "create_layout", "args": {"name": "Mapa"}}]
            steps.append({"tool": "add_layout_legend", "args": {"layers": [l["id"] for l in named]}})
            return _plan("Agrego una leyenda solo con %s." % ", ".join("«%s»" % l["name"] for l in named), steps)
    # fuentes
    m = re.search(r"(?i)\bfuentes?(?: cartogr[aá]ficas?| de (?:los )?datos| de informaci[oó]n)?\s*[:=]\s*(.+)$", text)
    if m and re.search(r"\b(?:agrega|anade|pon|incluye|coloca|escribe)\w*\b", n):
        txt = "Fuente: %s" % m.group(1).strip().rstrip(".")
        steps = [] if in_layout else [{"tool": "create_layout", "args": {"name": "Mapa"}}]
        steps.append({"tool": "add_layout_label", "args": {"text": txt, "font_size": 8}})
        return _plan("Agrego al layout «%s»." % txt, steps)
    # escala
    m = re.search(r"\bescala\s*(?:de\s*|a\s*|en\s*)?1\s*:\s*([\d][\d,. ]*)", n)
    if m and re.search(r"\b(?:configura|pon|ajusta|cambia|establece|fija|usa|define)\w*\b|\ba escala\b", n):
        sc = _num_es(m.group(1).strip().rstrip(".,"))
        if in_layout:
            return _plan("Pongo el mapa del layout a escala 1:%s." % "{:,}".format(sc),
                         [{"tool": "set_layout_map", "args": {"scale": sc}}])
        return _plan("Pongo el lienzo a escala 1:%s." % "{:,}".format(sc),
                     [{"tool": "set_map_view_scale", "args": {"scale": sc}}])
    # PDF a cierta resolución
    m = re.search(r"\bpdf\b.*\b(\d{2,4})\s*(?:dpi|ppp|ppi)\b|\b(\d{2,4})\s*(?:dpi|ppp)\b.*\bpdf\b", n)
    if m and re.search(r"\bexporta\w*|\bguarda\w*|\bgenera\w*|\bsaca\w*", n) and in_layout:
        dpi = int(m.group(1) or m.group(2))
        return _plan("Exporto el layout a PDF a %d dpi." % dpi,
                     [{"tool": "export_layout", "args": {"format": "pdf", "dpi": dpi}}])
    return None


# ============================================================================== automatización
def auto_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    if re.search(r"\b(?:script|codigo|programa)\b.*\b(?:pyqgis|python)\b|\b(?:pyqgis|python)\b.*\bscript\b|"
                 r"\bscript\b", n) and re.search(r"\b(?:crea|escribe|genera|haz|dame|programa|elabora)\w*\b", n):
        return _plan("Escribo el script de PyQGIS.", [{"tool": "write_pyqgis_script", "args": {"task": text}}])
    allx = re.search(r"\b(?:todas|todos) (?:las |los )?(?:capas|archivos|shapefiles|vectores)\b|\ben lote\b|"
                     r"\bmasivamente\b", n)
    named = _named(n, _layers(context, "point", "line", "polygon"))
    # buffers en lote (varias capas)
    d = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(m|metros|km|kilometros)\b", n)
    if re.search(r"\bbuffers?\b|\bareas? de influencia\b", n) and d and (allx or len(named) >= 2):
        dist = _num_es(d.group(1)) * (1000 if d.group(2).startswith("k") else 1)
        layers = "todas" if allx and len(named) < 2 else [l["id"] for l in named]
        return _plan("Genero buffers de %g m para %s." % (dist, "todas las capas" if layers == "todas" else
                                                          ", ".join("«%s»" % l["name"] for l in named)),
                     [{"tool": "batch_process", "args": {"operation": "buffer", "layers": layers, "distance": dist}}])
    if not allx:
        return None
    m = re.search(r"\b(?:epsg\s*:?\s*)(\d{4,6})\b", n)
    if re.search(r"\breproyect\w*|\btransforma\w* (?:al?|el) (?:src|sistema)", n):
        if not m:
            return _ask("¿A qué SRC reproyecto todas las capas? (p. ej. EPSG:32614)")
        return _plan("Reproyecto todas las capas a EPSG:%s (copias nuevas en un grupo)." % m.group(1),
                     [{"tool": "batch_process", "args": {"operation": "reproject", "crs": "EPSG:%s" % m.group(1)}}])
    if re.search(r"\bexporta\w*|\bguarda\w*|\bempaqueta\w*", n):
        fmt = "shp" if re.search(r"\bshape|\bshp\b", n) else "geojson" if "geojson" in n else "gpkg"
        args = {"operation": "export", "format": fmt}
        p = _path(text)
        if p:
            args["path"] = p
        return _plan("Exporto todas las capas a %s." % ("un GeoPackage" if fmt == "gpkg" else fmt),
                     [{"tool": "batch_process", "args": args}])
    if re.search(r"\berror\w* (?:de )?geometri\w*|\bgeometrias? (?:invalidas|con errores|erroneas)|\bvalida\w* (?:las )?"
                 r"geometri", n):
        op = "fix" if re.search(r"\b(?:repara|corrige|arregla)\w*", n) else "check"
        return _plan("%s las geometrías de todas las capas." % ("Reparo" if op == "fix" else "Reviso"),
                     [{"tool": "batch_process", "args": {"operation": op}}])
    if re.search(r"\barea\w*\b", n) and re.search(r"\bpoligonos\b|\bcapas\b", n):
        return _plan("Calculo el área de todas las capas de polígonos.",
                     [{"tool": "polygon_areas", "args": {"layer": "todas"}}])
    return None


# ============================================================================== PostGIS
def _sqlname(name):
    return re.sub(r"[^a-z0-9_]+", "_", normalize(name)).strip("_")


def postgis_intent(text, n, context):
    if _QUESTION.match(n) or not re.search(r"\bpostgis\b|\bpostgre\w*|\bpostgres\b|\bbase de datos\b|\bst_\w+", n):
        return None
    lays = _layers(context, "point", "line", "polygon")
    named = _named(n, lays)
    if re.search(r"\bconect\w*|\bconexion\w*", n) and not re.search(r"\bimporta|\bconsulta|\bst_", n):
        return _plan("Reviso las conexiones a bases de datos de QGIS.", [{"tool": "list_db_connections", "args": {}}])
    if re.search(r"\b(?:importa|sube|carga|exporta|pasa|migra)\w*\b", n) and named and \
            re.search(r"\ba (?:la base|postgis|postgre)|\ben (?:la base|postgis|postgre)", n):
        return _plan("Importo %s a PostGIS con índice espacial." % ", ".join("«%s»" % l["name"] for l in named),
                     [{"tool": "import_to_postgis", "args": {"layer": l["id"]}} for l in named])
    raw = re.search(r"(?is)\b((?:select|create|update|insert|delete|alter|drop|with)\b.+)$", text)
    if raw and re.search(r"\b(?:sql|ejecuta|corre|consulta)\b", n):
        return _plan("Ejecuto el SQL en PostGIS.", [{"tool": "run_postgis_sql", "args": {"sql": raw.group(1).strip()}}])
    t = [_sqlname(l["name"]) for l in named]
    if re.search(r"\bst_intersects\b|\bintersec\w*\b", n) and len(t) >= 2:
        a, b = t[0], t[1]
        # SQL de planes que el usuario ve y confirma antes de ejecutar (run_postgis_sql)
        sql = "SELECT a.*, b.id AS %s_id FROM %s a JOIN %s b ON ST_Intersects(a.geom, b.geom)" % (b, a, b)  # nosec B608
        return _plan("Consulta espacial en PostGIS: las entidades de %s que intersectan %s." % (a, b),
                     [{"tool": "run_postgis_sql", "args": {"sql": sql, "name": "%s en %s" % (a, b)}}])
    if re.search(r"\bst_area\b|\barea\b", n) and t:
        sql = "SELECT *, ST_Area(geom::geography) / 10000 AS area_ha FROM %s" % t[0]  # nosec B608
        return _plan("Calculo el área (ST_Area, en ha) de %s en PostGIS." % t[0],
                     [{"tool": "run_postgis_sql", "args": {"sql": sql, "name": "%s con área" % t[0]}}])
    if re.search(r"\bst_buffer\b|\bbuffer\b", n) and t:
        d = _num(r"\b(\d+(?:[.,]\d+)?)\s*(?:m|metros)\b", n) or 500
        sql = "SELECT id, ST_Buffer(geom::geography, %g)::geometry AS geom FROM %s" % (d, t[0])  # nosec B608
        return _plan("Buffer de %g m (ST_Buffer) de %s en PostGIS." % (d, t[0]),
                     [{"tool": "run_postgis_sql", "args": {"sql": sql, "name": "buffer %g m %s" % (d, t[0])}}])
    if re.search(r"\binvalid\w*|\bst_isvalid|\berror\w* (?:de )?geometri", n) and t:
        sql = "SELECT id, ST_IsValidReason(geom) AS motivo, geom FROM %s WHERE NOT ST_IsValid(geom)" % t[0]  # nosec B608
        return _plan("Busco geometrías inválidas de %s en PostGIS." % t[0],
                     [{"tool": "run_postgis_sql", "args": {"sql": sql, "name": "inválidas %s" % t[0]}}])
    if re.search(r"\bindice espacial\b|\bgist\b", n) and t:
        sql = "CREATE INDEX IF NOT EXISTS %s_geom_gix ON %s USING GIST (geom)" % (t[0], t[0])
        return _plan("Creo el índice espacial GIST de %s en PostGIS." % t[0],
                     [{"tool": "run_postgis_sql", "args": {"sql": sql}}])
    m = re.search(r"\btabla espacial\b(?: (?:llamada|de nombre|con nombre))? ?(\w+)?", n)
    if m and re.search(r"\bcrea\w*", n):
        name = m.group(1) if m.group(1) and m.group(1) not in ("de", "en", "con", "para") else "nueva_tabla"
        g = "Polygon" if re.search(r"poligon", n) else "LineString" if re.search(r"\blinea", n) else "Point"
        srid = _num(r"\b(?:epsg|srid)\s*:?\s*(\d{4,6})", n, int) or 4326
        sql = "CREATE TABLE IF NOT EXISTS %s (id serial PRIMARY KEY, nombre text, geom geometry(%s, %d))" % (
            name, g, srid)
        return _plan("Creo la tabla espacial %s (%s, EPSG:%d) en PostGIS." % (name, g, srid),
                     [{"tool": "run_postgis_sql", "args": {"sql": sql}}])
    return None


def course_intent(text, n, context):
    for fn in (hydro_intent, algebra_intent, postgis_intent, analysis_intent, rs_intent, auto_intent, carto_intent,
               data2_intent, vector_intent):
        r = fn(text, n, context)
        if r:
            return r
    return None
