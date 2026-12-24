"""Reglas para las peticiones de GeoIA ligera (clasificar, agua, cambio, susceptibilidad, modelos preentrenados).

Solo cubren frases claras; lo ambiguo se deja al modelo o se pregunta.
"""

import re

from ..core import gis_knowledge as gk
from ..core.text import normalize
from .object_rules import limits

_STATUS = re.compile(r"\b(?:que|cuales?)\b.*\b(?:puedo|se puede|puedes|herramientas)\b.*\b(?:ia|inteligencia "
                     r"artificial|geoia|geoai|aprendizaje (?:profundo|automatico)|deep learning|machine learning)\b|"
                     r"\bcomo\b.*\b(?:detect\w*|segment\w*|extra\w*|clasific\w*)\b.*\b(?:con ia|con inteligencia "
                     r"artificial|con un modelo|con deep learning|automaticamente)\b|"
                     r"\b(?:tengo|esta instalad\w*|hay)\b.*\b(?:onnxruntime|pytorch|torch|gpu|tarjeta grafica)\b")
_INSTALL = re.compile(r"\binstal\w*\b.*\b(?P<pkg>rapidocr\S*|lector de texto|(?<!-)onnxruntime|onnx|scikit-?learn|sklearn|scipy)\b")
_WATER = re.compile(r"\b(?:extra\w*|detect\w*|mape\w*|calcul\w*|saca\w*|identific\w*|delimit\w*|cuant[ao]s?|"
                    r"obten\w*|genera\w*|haz\w*|crea\w*|dame)\b.*\b(?:agua|cuerpos? de agua|inundad\w*|"
                    r"inundaci\w*|mascara de agua|ndwi|mndwi)\b")
_SAR = re.compile(r"\b(?:sar|radar|sentinel ?-?1|retrodispersi\w*)\b")
_GREEN = re.compile(r"\bverde\s*(?:=|es|en|:)?\s*(?:la\s+)?(?:banda\s*)?(?P<b>\d{1,2})\b|\bbanda\s+(?P<c>\d{1,2})\s+"
                    r"(?:es\s+)?(?:la\s+)?verde\b")
_NIR = re.compile(r"\b(?:infrarroj\w*(?: cercano)?|nir)\s*(?:=|es|en|:)?\s*(?:la\s+)?(?:banda\s*)?(?P<b>\d{1,2})\b|"
                  r"\bbanda\s+(?P<c>\d{1,2})\s+(?:es\s+)?(?:el\s+|la\s+)?(?:infrarroj\w*|nir)\b")
_SWIR = re.compile(r"\b(?:swir|infrarrojo de onda corta)\s*(?:=|es|en|:)?\s*(?:la\s+)?(?:banda\s*)?(?P<b>\d{1,2})\b")
_CHANGE = re.compile(r"\b(?:compar\w*|cambi\w*|diferencias?|antes y despues|que (?:se )?(?:perdio|gano)|"
                     r"perdida|ganancia|deforest\w*|crecio|crecimiento|aumento|disminu\w*)\b")
_CLASSIFY = re.compile(r"\bclasific\w*\b.*\b(?:imagen|raster|ortofoto|foto|escena|sentinel|landsat|cobertura|"
                       r"uso de suelo|manglar\w*|pixel\w*)\b|\b(?:cobertura|uso) (?:de|del) suelo\b.*\b(?:con|a partir "
                       r"de|usando)\b.*\bmuestras?\b|\bclasificacion supervisada\b|\bclasific\w*\b.*\bmuestras?\b")
_AUTO = re.compile(r"\b(?:automl|auto ?ml|varios modelos|el mejor modelo|compara modelos|autodl)\b")
_TRAINING = re.compile(r"\b(?:crea\w*|haz\w*|prepara\w*|quiero dibujar|dibujar)\b.*\bmuestras?\b|\bcapa de (?:muestras|"
                       r"entrenamiento)\b")
_CLASSES = re.compile(r"\b(?:clases?|categorias?|muestras?)\s*(?::|de|como|en|con|para)?\s*(?:las clases\s*)?"
                      r"(?P<list>[a-z ,]+(?: y | e )[a-z ]+)$")
_SUSCEPT = re.compile(r"\b(?:susceptib\w*|superposicion ponderada|suma ponderada|multicriterio|analisis de aptitud|"
                      r"mapa de aptitud|mapa de riesgo|indice de riesgo)\b")
_DETECT = re.compile(r"\b(?:detect\w*|encuentr\w*|identific\w*|ubic\w*|cuent\w*|extra\w*|segment\w*|digitaliz\w*|"
                     r"localiz\w*|marca\w*|clasific\w*|delimit\w*|vectoriz\w*|saca\w*|busca\w*)\b.*\b(?P<obj>arboles|arbol|copas|autos|carros|coches|vehiculos|aviones|"
                     r"avion|barcos|barco|botes|tanques|edificios|edificaciones|construcciones|casas|casa|viviendas|huellas de "
                     r"(?:los )?edificios|techos|caminos|carreteras|calles)\b")
_OBJ_WORD = re.compile(r"\b(?:arboles|arbol|copas|autos|carros|coches|vehiculos|aviones|avion|barcos|barco|botes|"
                       r"tanques|edificios|edificaciones|construcciones|casas|casa|viviendas|techos|caminos|"
                       r"carreteras|calles)\b")
_OBJ_MODEL = {"arbol": "arboles", "copa": "arboles", "auto": "autos", "carro": "autos", "coche": "autos",
              "vehiculo": "autos", "avion": "aviones", "barco": "barcos", "bote": "barcos", "tanque": "tanques",
              "edific": "edificios", "construccion": "edificios", "casa": "edificios", "vivienda": "edificios", "huella": "edificios", "techo": "edificios",
              "camino": "caminos", "carretera": "caminos", "calle": "caminos"}
_VIEW = re.compile(r"\b(?:en (?:la )?vista|lo que (?:se )?ve\w*|en pantalla|visible|en la zona que veo|(?:mi )?vista de(?:l)? lienzo|(?:mi|la) vista|(?:el|mi) lienzo|ves|veo)\b")
_CLASS_FIELD = ("clase", "class", "categoria", "cobertura", "tipo", "uso", "label", "etiqueta", "cve_clase",
                "id_clase", "codigo")
_KEYWORDS = ("agua", "inund", "ndwi", "clasific", "muestra", "cambi", "compar", "susceptib", "pondera",
             "multicriterio", "aptitud", "riesgo", "detect", "segment", "arbol", "auto", "carro", "avion", "barco",
             "edific", "camino", "carretera", "techo", "onnx", "ia", "inteligencia", "learning", "geoai",
             "instal", "gpu", "vectoriz", "digitaliz", "vector", "poligoniz", "escane", "traza", "calca", "poligonos", "lineas", "shp", "shape", "pdf", "geologic")
_VECTORIZE = re.compile(r"\b(?:vectoriz\w*|digitaliz\w*|poligoniz\w*|calca\w*|traza\w*|redibuj\w*|"
                        r"(?:pasa\w*|convi[ei]rt\w*|transform\w*|hac\w*|volver?\w*)\b.*\b(?:a|en|como) "
                        r"(?:vector\w*|poligonos|lineas|shape\w*|shp|capa vectorial))\b")
_SCAN = re.compile(r"\b(?:carta\w*|plano\w*|escane\w*|mapa (?:antiguo|viejo|topografico|impreso|de papel|historico)|"
                   r"topografic\w*|inegi|scan\w*|mapa[_ ]?(?:1[5-9]|20)\d\d)\b")
_PARTS = [
    (re.compile(r"\b(?:curvas?(?: de nivel)?|isohipsas|relieve|cotas)\b"), "curvas"),
    (re.compile(r"\b(?:rios?|arroyos?|corrientes?|escurrimientos?|cauces?|canales?|drenaje)\b"), "rios"),
    (re.compile(r"\b(?:lagos?|lagunas?|presas?|cuerpos? de agua|bordos?|embalses?|jagueyes)\b"), "cuerpos_agua"),
    (re.compile(r"\b(?:agua|hidrografia|hidrologia)\b"), "agua"),
    (re.compile(r"\b(?:vegetacion|bosques?|selvas?|zonas? verdes?|arbolado|matorral\w*|pastizal\w*)\b"), "vegetacion"),
    (re.compile(r"\b(?:zonas? urbanas?|manzanas?|localidad\w*|casas?|edificios?|edificaciones|construcciones|"
                r"ciudad\w*|poblados?|pueblos?|mancha urbana|viviendas?|asentamientos?)\b"), "urbano"),
    (re.compile(r"\b(?:caminos?|carreteras?|calles?|brechas?|veredas?|terracerias?|vias?|autopistas?|vialidad\w*)\b"),
     "caminos"),
    (re.compile(r"\b(?:limites?|linderos?|fronteras?|divisiones?)\b"), "limites"),
]
_COLOR = re.compile(r"\b(?:lo|los|las|el|la|color|trazos?|lineas|areas|partes?)\s+(?:de color\s+)?"
                    r"(?P<c>cafes?|azul(?:es)?|verdes?|rojos?|rojas?|negros?|negras?|rosas?|naranjas?|grises|gris|morados?|"
                    r"amarillos?|cian)(?:\s+(?P<n>\d))?\b")
_COLOR_BASE = {"cafe": "café", "azul": "azul", "verd": "verde", "roj": "rojo", "negr": "negro", "rosa": "rosa",
               "naranj": "naranja", "gris": "gris", "morad": "morado", "amarill": "amarillo", "cian": "cian"}


def _vector_parts(n):
    """Partes de la carta pedidas («solo las curvas y los ríos», «lo café 2»), en orden."""
    parts = []
    for rx, key in _PARTS:
        for m in rx.finditer(n):
            parts.append((m.start(), key))
    for m in _COLOR.finditer(n):
        word = m.group("c")
        base = next(v for k, v in _COLOR_BASE.items() if word.startswith(k))
        parts.append((m.start(), base + (" " + m.group("n") if m.group("n") else "")))
    keys = []
    for _pos, key in sorted(parts):
        if key not in keys:
            keys.append(key)
    if "agua" in keys and ("rios" in keys or "cuerpos_agua" in keys):
        keys.remove("agua")   # «los ríos y cuerpos de agua»: ya está cubierto
    return keys


_VEC_LINES = re.compile(r"\b(?:lineas|curvas|rios|arroyos|ejes|trazos|contornos|red(?:es)? de)\b")
_VEC_POLYS = re.compile(r"\b(?:poligonos|areas|manzanas|zonas|parcelas|predios|lotes|clasificacion|clases)\b")


def _plan(message, steps):
    return "plan", {"message": message, "steps": steps}


def _band(regex, n):
    m = regex.search(n)
    if not m:
        return None
    return int(m.group("b") or m.groupdict().get("c"))


_DERIVED = re.compile(r"^(?:agua en|clasificacion de|clases|cambio|susceptibilidad|sombreado de|pendiente de|"
                      r"orientacion de|ndvi|calculo raster)\b|\b(?:arboles|autos|aviones|barcos|tanques|edificios|"
                      r"caminos|cobertura|cobertura_sentinel2) en\b")


def _rasters_in_order(n, rasters):
    """Rásters que la petición nombra: primero los nombrados completos; luego los demás (sin resultados de Owen
    que sólo coinciden por una palabra, como «Agua en img_2024» para «el agua de img_2019»)."""
    full = [l for l in rasters if normalize(l["name"]) and
            re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(normalize(l["name"])), n)]
    full.sort(key=lambda l: n.find(normalize(l["name"])))
    if full:
        # «img_2019» dentro de «agua en img_2019»: gana el nombre más largo que contiene al corto
        out = [l for l in full if not any(o is not l and normalize(l["name"]) in normalize(o["name"]) for o in full)]
        return out
    named = gk.mentioned_layers(n, rasters)
    plain = [l for l in named if not _DERIVED.search(normalize(l["name"]))]
    return plain or named


def _single_image(rasters):
    plain = [l for l in rasters if not _DERIVED.search(normalize(l["name"]))]
    return plain[0] if len(plain) == 1 else (rasters[0] if len(rasters) == 1 else None)


def geoai_intent(text, n, context):  # noqa: C901 - una rama por tipo de petición
    if not any(k in n for k in _KEYWORDS):
        return None
    layers = gk.context_layers(context)
    rasters = [l for l in layers if l["kind"] == "raster"]
    m = _INSTALL.search(n)
    if m:
        pkg = m.group("pkg")
        pkg = "rapidocr-onnxruntime" if pkg.startswith(("rapid", "lector")) else \
            "scikit-learn" if pkg.startswith(("scikit", "sklearn")) else "onnxruntime" if pkg.startswith("onnx") \
            else pkg
        return _plan("Instalo %s en el Python de QGIS." % pkg, [{"tool": "install_ai_package",
                                                                  "args": {"package": pkg}}])
    if _STATUS.search(n):
        return _plan("Reviso qué hay disponible para IA geoespacial.", [{"tool": "geoai_status", "args": {}}])

    # ---- carta en PDF vectorial (SGM/INEGI): polígonos con su clave, georreferenciada y reproyectada
    pdf_path = re.search(r"(?:[a-zA-Z]:[\\/]|[\\/]{1,2}|~[\\/])[^\"'<>|*?\n]*?\.pdf\b", text, re.I) or \
        re.search(r"[\"'«“]([^\"'»”]+?\.pdf)[\"'»”]", text, re.I) or re.search(r"[\w\-.]+\.pdf\b", text, re.I)
    pdf_layer = [l for l in gk.mentioned_layers(n, layers) if l["kind"] == "raster"] if "pdf" in n else []
    if (pdf_path or (("pdf" in n) and (pdf_layer or len(rasters) == 1))) and re.search(
            r"\b(?:import\w*|vectoriz\w*|digitaliz\w*|convi[ei]rt\w*|pasa\w*|carga\w*|abr\w*|extrae\w*|"
            r"saca\w*|trae\w*|georreferenc\w*|lee\w*|usa\w*|quiero|haz\w*)\b", n):
        if pdf_path:
            raw = pdf_path.group(pdf_path.lastindex or 0).strip()
        args = {"pdf": raw if pdf_path else (pdf_layer or rasters)[0]["id"]}
        dm = re.search(r"\b(?:esta|viene|es)\s+en\s+(nad\s*-?\s*27|itrf\s*-?\s*92|wgs\s*-?\s*84)\b", n)
        n2 = n.replace(dm.group(0), " ") if dm else n
        m = re.search(r"\b(?:en|a)\s+(wgs\s*-?\s*84|nad\s*-?\s*27|itrf\s*-?\s*2008|itrf)\b", n2)
        if m:
            t = re.sub(r"[\s-]", "", m.group(1)).upper()
            args["target_crs"] = {"ITRF": "ITRF2008"}.get(t, t)
        elif re.search(r"\b(?:sin reproyect\w*|como esta|original)\b", n2):
            args["target_crs"] = "original"
        if dm:
            args["datum"] = re.sub(r"[\s-]", "", dm.group(1)).upper()
        if re.search(r"\bsin (?:unir|disolver)\b", n):
            args["merge"] = False
        if re.search(r"\bsin (?:fallas|estructuras|pliegues)\b|\bsolo (?:las )?unidades\b", n):
            args["structures"] = False
        return _plan("Importo la carta en PDF: tomo los polígonos de las unidades dentro del marco, les pongo su "
                      "clave y descripción%s, la georreferencio con su cuadrícula y la paso a %s." % (
                          "" if args.get("structures") is False else ", saco fallas y pliegues",
                          {"original": "su SRC original"}.get(args.get("target_crs", "ITRF2008"),
                                                              args.get("target_crs", "ITRF2008"))),
                      [{"tool": "import_map_pdf", "args": args}])

    # ---- vectorizar una imagen (mapa escaneado, plano, clasificación) al estilo Vector Magic
    named = _rasters_in_order(n, rasters)
    vimage = named[0] if named else (rasters[-1] if len(rasters) > 1 and re.search(r"\bclasific", n) and
                                     _DERIVED.search(normalize(rasters[-1]["name"])) else _single_image(rasters))
    scanned = bool(_SCAN.search(n) or (vimage and _SCAN.search(normalize(vimage["name"]))))
    if (_VECTORIZE.search(n) and (not _OBJ_WORD.search(n) or scanned)) or (scanned and _DETECT.search(n)) or (
            named and re.search(r"\b(?:saca\w*|extra\w*|obten\w*)\b.*\b(?:lineas|poligonos|trazos|contornos)\b", n)) or (
            scanned and vimage and _vector_parts(n) and not re.search(
                r"\b(?:cuent\w*|cuant\w*|mid\w*|calcul\w*|pinta\w*|ocult\w*|elimin\w*|borr\w*|quita\w*|"
                r"georreferenc\w*|recort\w*|exporta\w*|guarda\w*|zoom|acerca\w*|centra\w*)\b", n)):
        image = vimage
        if not image and len(rasters) > 1 and (_VECTORIZE.search(n) or _vector_parts(n)):
            return "ask_info", {"message": "¿Qué imagen vectorizo? Tienes: %s." % ", ".join(
                "«%s»" % l["name"] for l in rasters)}
        if image:
            args = {"image": image["id"]}
            parts = _vector_parts(n) if not re.search(r"\bclasific", normalize(image["name"])) else []
            if parts:
                args["features"] = parts
            explicit = re.search(r"\b(?:a|en|como) (?P<w>poligonos|lineas)\b", n)
            lines, polys = _VEC_LINES.search(n), _VEC_POLYS.search(n)
            if explicit:
                args["mode"] = "lines" if explicit.group("w") == "lineas" else "polygons"
            elif parts:
                pass
            elif lines and not polys:
                args["mode"] = "lines"
            elif polys and not lines:
                args["mode"] = "polygons"
            if "urbano" in parts and re.search(r"\b(?:manzanas?|casas?|edificios?|construcciones|viviendas?)\b", n):
                args["right_angles"] = True
            if re.search(r"\b(?:mucho detalle|alto detalle|mas detalle|precis\w*|fino|exact\w*|detallad\w*)\b", n):
                args["detail"] = "alto"
            elif re.search(r"\b(?:poco detalle|menos detalle|simple\w*|general\w*|burd\w*|sencill\w*)\b", n):
                args["detail"] = "bajo"
            if re.search(r"\b(?:escuadr\w*|angulos rectos|esquinas rectas|manzanas|edificios|parcelas|predios)\b", n):
                args["right_angles"] = True
            if re.search(r"\b(?:sin suaviz\w*|no suaviz\w*|sin suavizado)\b", n):
                args["smooth"] = False
            if re.search(r"\b(?:con (?:el )?fondo|incluye\w* el fondo|tambien el fondo)\b", n):
                args["keep_background"] = True
            m = re.search(r"\b(\d{1,2}) colores\b", n)
            if m:
                args["colors"] = int(m.group(1))
            if _VIEW.search(n):
                args["area"] = "vista"
            else:
                zone = [l for l in gk.mentioned_layers(n, layers) if l["kind"] == "polygon"]
                if zone and re.search(r"\b(?:dentro|adentro|en|solo|recortad\w*|zona|area|limite|interior)\b", n):
                    args["area"] = zone[0]["id"]
            if parts:
                from ..core.vectorize import FEATURES
                labels = [FEATURES[p][2] if p in FEATURES else "lo %s" % p for p in parts]
                what = "solo " + (" y ".join(labels) if len(labels) < 3 else ", ".join(labels[:-1]) + " y " +
                                  labels[-1]) + " (por su color en la carta)"
            else:
                what = {"lines": "líneas (ejes) de los trazos", "polygons": "polígonos de las áreas"}.get(
                    args.get("mode"), "polígonos para las áreas y líneas para los trazos")
            return _plan("Vectorizo '%s': detecto sus colores, limpio el ruido y creo %s." % (image["name"], what),
                         [{"tool": "vectorize_image", "args": args}])

    # ---- detección / segmentación con modelos preentrenados (uno o varios objetos: «las casas y los árboles»)
    m = _DETECT.search(n)
    if m and not re.search(r"\b(?:con (?:el )?texto|sam|segment anything)\b", n):
        objs = [o.group(0) for o in _OBJ_WORD.finditer(n, m.start())]
        models = []
        for obj in objs:
            key = next((v for k, v in _OBJ_MODEL.items() if obj.startswith(k)), None)
            if key and key not in models:
                models.append(key)
        # «cuenta las carreteras por tipo» con una capa vectorial «carreteras»: es una consulta, no IA
        vec_hit = [l for l in gk.mentioned_layers(n, layers) if l["kind"] != "raster" and
                   any(normalize(o)[:5] in normalize(l["name"]) for o in objs)]
        image_words = re.search(r"\b(?:imagen\w*|ortofoto\w*|orto|foto\w*|satelit\w*|raster|dron|aere\w*|escena|"
                                r"sentinel|landsat|con ia|con un modelo|modelo|vista|lienzo|pantalla|mapa base|google|"
                                r"esri|ves)\b", n) or (re.search(r"\bdetect", n) and limits(n))
        if models and (image_words or not vec_hit):
            named = _rasters_in_order(n, rasters)
            image = named[0] if named else _single_image(rasters)
            if image:
                steps = []
                where = re.search(r"\b(?:dentro|adentro|en|solo|zona|area|limite|interior) (?:de |del |en )?(?:la |el |las |los )?(?:capa|zona|area|poligono)\b(.*)", n)
                zone = [l for l in gk.mentioned_layers(where[1], layers) if l["kind"] == "polygon"] if where else []
                for key in models:
                    args = {"image": image["id"], "model": key}
                    if _VIEW.search(n):
                        args["area"] = "vista"
                    elif zone:
                        args["area"] = zone[0]["id"]
                    if key in ("edificios", "caminos") and re.search(r"\b(?:como|en|a) (?:un )?raster\b|\bmapa de clases\b", n):
                        args["output"] = "raster"
                    args.update(limits(n))
                    steps += [{"tool": "download_ai_model", "args": {"name": key}},
                              {"tool": "run_ai_model", "args": args}]
                what = " y ".join(models)
                return _plan("Uso el modelo preentrenado de %s sobre '%s' (lo descargo si hace falta)." % (
                    what, image["name"]), steps)
            if not rasters:
                return "ask_info", {"message": "Para detectar %s necesito una imagen (ortofoto, satélite o un mapa base "
                                               "como Google Satellite) en el proyecto; no hay capas ráster."
                                               % " y ".join(objs)}
            return "ask_info", {"message": "¿Sobre qué imagen busco %s? Hay %d rásters: %s." % (
                " y ".join(objs), len(rasters), ", ".join(r["name"] for r in rasters[:6]))}

    # ---- muestras de entrenamiento
    if _TRAINING.search(n):
        cm = _CLASSES.search(n)
        if cm:
            raw = re.sub(r"^(?:(?:las|con|de)\s+)*(?:clases?|categorias?)\s+(?:de\s+)?", "", cm.group("list").strip())
            names = [c.strip() for c in re.split(r",| y | e ", raw) if c.strip()]
            if len(names) >= 2:
                args = {"classes": names}
                if len(rasters) == 1:
                    args["crs_from"] = rasters[0]["id"]
                return _plan("Creo una capa para dibujar muestras de: %s." % ", ".join(names),
                             [{"tool": "create_training_layer", "args": args}])
        return "ask_info", {"message": "¿Qué clases quieres distinguir? Por ejemplo: «crea muestras de agua, "
                                       "bosque, urbano y suelo desnudo»."}

    # ---- clasificación supervisada
    if _CLASSIFY.search(n):
        named = _rasters_in_order(n, rasters)
        image = named[0] if named else _single_image(rasters)
        samples = [l for l in gk.mentioned_layers(n, layers) if l["kind"] in ("polygon", "point")]
        if not samples:
            samples = [l for l in layers if l["kind"] in ("polygon", "point") and
                       re.search(r"muestr|entrenam|training|sample|roi\b|verdad", normalize(l["name"]))]
        if not rasters:
            return "ask_info", {"message": "Para clasificar necesito la imagen cargada en el proyecto; no hay "
                                           "capas ráster."}
        if not image:
            return "ask_info", {"message": "¿Qué imagen clasifico? %s." % ", ".join(r["name"] for r in rasters[:6])}
        if not samples:
            return "ask_info", {"message": "Para clasificar '%s' necesito muestras: una capa de polígonos o puntos con "
                                           "un campo de clase. Si no la tienes, dime las clases (p. ej. «crea muestras "
                                           "de agua, bosque y urbano») y te preparo la capa para dibujarlas."
                                           % image["name"]}
        smp = samples[0]
        fields = gk.context_fields(context).get(smp["id"], [])
        field = next((f for f, _t in fields if normalize(f) in _CLASS_FIELD), None) or \
            next((f for f, t in fields if t.lower() in ("string", "text") and
                  any(k in normalize(f) for k in _CLASS_FIELD)), None)
        if not field:
            texts = [f for f, t in fields if t.lower() in ("string", "text")]
            if len(texts) == 1:
                field = texts[0]
        if not field:
            return "ask_info", {"message": "¿Qué campo de '%s' tiene la clase de cada muestra? Campos: %s." % (
                smp["name"], ", ".join(f for f, _ in fields) or "(sin campos)")}
        args = {"image": image["id"], "samples": smp["id"], "class_field": field}
        if _AUTO.search(n):
            args["model"] = "auto"
        return _plan("Clasifico '%s' con las muestras de '%s' (campo %s)." % (image["name"], smp["name"], field),
                     [{"tool": "classify_image", "args": args}])

    # ---- cambio entre dos fechas
    named = _rasters_in_order(n, rasters)
    if _CHANGE.search(n) and len(named) == 2 and not _SUSCEPT.search(n):
        before, after = named
        years = [re.findall(r"(?:19|20)\d\d", l["name"]) for l in named]
        if years[0] and years[1] and years[0][-1] > years[1][-1]:
            before, after = after, before
        args = {"before": before["id"], "after": after["id"]}
        return _plan("Comparo '%s' (antes) con '%s' (después)." % (before["name"], after["name"]),
                     [{"tool": "detect_change", "args": args}])

    # ---- agua
    if _WATER.search(n) and not _CHANGE.search(n):
        image = named[0] if named else _single_image(rasters)
        if not rasters:
            return "ask_info", {"message": "Para extraer el agua necesito una imagen (óptica con infrarrojo o de "
                                           "radar) cargada en el proyecto."}
        if not image:
            return "ask_info", {"message": "¿De qué imagen extraigo el agua? %s." % ", ".join(
                r["name"] for r in rasters[:6])}
        args = {"image": image["id"]}
        if _SAR.search(n):
            args["method"] = "sar"
        g, nir, sw = _band(_GREEN, n), _band(_NIR, n), _band(_SWIR, n)
        if g:
            args["green_band"] = g
        if nir:
            args["nir_band"] = nir
        if sw:
            args["swir_band"] = sw
        return _plan("Extraigo el agua de '%s'." % image["name"], [{"tool": "water_mask", "args": args}])

    # ---- susceptibilidad / multicriterio
    if _SUSCEPT.search(n):
        if len(named) >= 2:
            flood = bool(re.search(r"inund", n))
            invert = [l["id"] for l in named if re.search(r"dist|proxim", normalize(l["name"])) or
                      (flood and re.search(r"altitud|elevac|\bdem\b|\bmde\b", normalize(l["name"])))]
            args = {"layers": [l["id"] for l in named]}
            if invert:
                args["invert"] = invert
            return _plan("Combino %s en un mapa de susceptibilidad (pesos iguales%s)." % (
                ", ".join("'%s'" % l["name"] for l in named),
                "; a menor valor de %s, más susceptible" % ", ".join(l["name"] for l in named if l["id"] in invert) if invert else ""),
                [{"tool": "weighted_overlay", "args": args}])
        return "ask_info", {"message": "¿Qué capas ráster combino y con qué peso? Por ejemplo: «susceptibilidad a "
                                       "deslizamientos con pendiente 50%%, litología 30%% y distancia a ríos 20%%». "
                                       "Rásters en el proyecto: %s." % (", ".join(r["name"] for r in rasters[:8])
                                                                        or "ninguno")}
    return None
