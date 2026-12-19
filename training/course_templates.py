"""Plantillas de las clases de cartografía (Owen 2.15): terreno e hidrología, percepción remota, análisis de
riesgo, datos, cartografía temática, atlas, procesos en lote, scripts de PyQGIS, PostGIS y preguntas de concepto.

Cada conversación arma un proyecto con nombres de capas variados, una petición (en español o, una parte, en
inglés, portugués o francés escrita a mano), la llamada correcta a la herramienta, su resultado (en español, como
llega en Owen) y la respuesta final. Hay casos en los que lo correcto es preguntar (falta una capa o un dato) y
tareas encadenadas. Los mensajes de Owen en otros idiomas salen del mismo catálogo que usa el complemento.
"""

import random

from owen.core import i18n
from owen.core.concepts import CONCEPTS

LANG_SHARE = (("es", 0.58), ("en", 0.16), ("pt", 0.13), ("fr", 0.13))

# ------------------------------------------------------------------ capas
NAMES = {
    "dem": ["mde", "MDE_15m", "mde_prueba", "dem_inegi", "CEM_3_0", "srtm_30m", "Elevacion", "MDE"],
    "rios": ["rios", "red_hidrografica", "Rios_INEGI", "corrientes", "Red de drenaje", "hidrografia"],
    "cuenca": ["cuenca", "Cuenca_Rio_Bravo", "microcuenca", "cuenca_estudio", "Subcuenca San Juan"],
    "loc": ["localidades", "LOC_2020", "Localidades 2020", "loc_rurales", "poblados"],
    "mun": ["municipios", "MUN_2020", "Municipios Tamaulipas", "00mun", "mpios"],
    "car": ["carreteras", "red_vial", "Carreteras_INEGI", "caminos", "vialidades"],
    "geo": ["geologia", "carta_geologica", "Geologia F14-C58", "litologia", "unidades_geo"],
    "uso1": ["uso_suelo_2015", "USV_serie_V", "cobertura_2015", "uso_2014"],
    "uso2": ["uso_suelo_2023", "USV_serie_VII", "cobertura_2023", "uso_2022"],
    "img1": ["landsat_2015", "LC08_2015", "Landsat 8 2015-03-12", "L8_2016"],
    "img2": ["landsat_2023", "LC09_2023", "Landsat 9 2023-03-20", "L9_2024"],
    "esc": ["escuelas", "Escuelas_SEP", "planteles", "escuelas_2023"],
    "par": ["parcelas", "predios", "ejidos"],
}
FIELDS = {
    "loc": [("fid", "Integer64"), ("NOM_LOC", "String"), ("POB", "Integer"), ("CVE_MUN", "String")],
    "mun": [("fid", "Integer64"), ("CVE_MUN", "String"), ("NOMGEO", "String"), ("POB", "Integer"),
            ("VIV", "Integer")],
    "rios": [("fid", "Integer64"), ("nombre", "String")],
    "cuenca": [("fid", "Integer64"), ("nombre", "String")],
    "car": [("fid", "Integer64"), ("tipo", "String")],
    "geo": [("fid", "Integer64"), ("CLAVE", "String"), ("LITOLOGIA", "String")],
    "uso1": [("fid", "Integer64"), ("USO", "String")], "uso2": [("fid", "Integer64"), ("USO", "String")],
    "esc": [("fid", "Integer64"), ("nombre", "String"), ("nivel", "String")],
    "par": [("fid", "Integer64"), ("uso", "String")],
}
GEOM = {"loc": "Point", "esc": "Point", "rios": "LineString", "car": "LineString", "mun": "MultiPolygon",
        "cuenca": "MultiPolygon", "geo": "MultiPolygon", "uso1": "MultiPolygon", "uso2": "MultiPolygon",
        "par": "MultiPolygon"}
BANDS = {"dem": 1, "img1": 7, "img2": 7}


class L:
    def __init__(self, rng, kind, name=None):
        from scenarios import _layer_id
        self.kind = kind
        self.name = name or rng.choice(NAMES[kind])
        self.id = _layer_id(self.name, rng)
        self.crs = "EPSG:4326" if kind in ("mun", "loc") and rng.random() < 0.3 else "EPSG:32614"
        self.raster = kind in BANDS
        self.bands = BANDS.get(kind, 0)
        self.fields = FIELDS.get(kind, [])
        self.count = rng.randint(9, 400)

    def describe(self):
        if self.raster:
            return "- %s [id=%s] raster, SRC %s, visible, %d banda%s" % (self.name, self.id, self.crs, self.bands,
                                                                        "" if self.bands == 1 else "s")
        return "- %s [id=%s] vector/%s, SRC %s, visible, %d entidades, campos: %s" % (
            self.name, self.id, GEOM[self.kind], self.crs, self.count, ", ".join("%s:%s" % f for f in self.fields))


class P:
    def __init__(self, rng, kinds, extra=0):
        pool = [k for k in NAMES if k not in kinds]
        kinds = list(kinds) + rng.sample(pool, min(extra, len(pool)))
        used = set()
        self.layers = []
        for k in kinds:
            lyr = L(rng, k)
            while lyr.name in used:
                lyr = L(rng, k)
            used.add(lyr.name)
            self.layers.append(lyr)
        self.by = {l.kind: l for l in self.layers}
        rng.shuffle(self.layers)
        self.layouts = rng.random() < 0.4
        self.active = rng.choice(self.layers) if self.layers and rng.random() < 0.4 else None

    def __getitem__(self, k):
        return self.by[k]

    def context(self):
        lines = ["SRC del mapa: EPSG:32614"]
        if self.active is not None:
            lines.append("Capa activa: %s [id=%s]" % (self.active.name, self.active.id))
        lines += [l.describe() for l in self.layers]
        lines.append("Layouts:\n- Mapa (Carta horizontal, 279.4 x 215.9 mm, 1 mapa)" if self.layouts
                     else "Layouts: ninguno")
        return "\n".join(lines)


def _f(rng, lo, hi, nd=1):
    return round(rng.uniform(lo, hi), nd)


def _ha(v):
    return "{:,.1f} km²".format(v / 100.0) if v >= 1000 else "{:,.1f} ha".format(v)


# ------------------------------------------------------------------ tareas
# Cada tarea: kinds necesarios, frases (es, en, pt, fr), herramienta(s), mensaje del plan, resultado y respuesta.
# Las frases usan {dem}, {rios}… (nombre de la capa como lo diría el usuario) y {n} (número).
def _task_list():
    T = []

    def add(key, kinds, es, ml, steps, plan, result, answer=None, nums=None):
        T.append({"key": key, "kinds": kinds, "es": es, "ml": ml, "steps": steps, "plan": plan, "result": result,
                  "answer": answer, "nums": nums})

    # ---------------- terreno e hidrología
    add("strahler", ["rios", "dem"],
        ["clasifica los ríos por el orden de Strahler", "jerarquiza {rios} según Strahler",
         "dame el orden de los cauces de {rios}", "haz la clasificación de Strahler de la red de drenaje",
         "¿puedes ordenar los ríos con el método de Strahler?"],
        {"en": ["classify the rivers by Strahler order", "compute the Strahler stream order of {rios}"],
         "pt": ["classifique os rios pela ordem de Strahler", "hierarquize {rios} pela ordem de Strahler"],
         "fr": ["classe les rivières selon l'ordre de Strahler", "calcule l'ordre de Strahler de {rios}"]},
        lambda p, r: [("stream_order", {"layer": p["rios"].id, "dem": p["dem"].id})],
        "Clasifico «%(rios)s» por orden de Strahler con su simbología.",
        lambda p, r: "Clasifiqué '%s' por orden de Strahler (máximo %d): '%s (Strahler)'. Orden 1: %d tramos, %.2f km. "
                     "Orden 2: %d tramos, %.2f km. Orden 3: %d tramos, %.2f km. Relación de bifurcación media: %.2f." % (
                         p["rios"].name, 3, p["rios"].name, r.randint(40, 90), _f(r, 20, 60, 2), r.randint(10, 30),
                         _f(r, 8, 20, 2), r.randint(2, 8), _f(r, 2, 9, 2), _f(r, 2.5, 4.5, 2)))
    add("strahler_dem", ["dem"],
        ["identifica la red de drenaje de {dem}", "extrae la red hidrográfica del mde", "saca los cauces del {dem}",
         "genera la red de drenaje a partir del modelo de elevación"],
        {"en": ["identify the drainage network of {dem}", "extract the stream network from the DEM"],
         "pt": ["identifique a rede de drenagem do {dem}", "extraia a rede hidrográfica do MDE"],
         "fr": ["identifie le réseau de drainage du {dem}", "extrais le réseau hydrographique du MNT"]},
        lambda p, r: [("stream_order", {"dem": p["dem"].id})],
        "Extraigo la red de drenaje de «%(dem)s» con su orden de Strahler.",
        lambda p, r: "Clasifiqué 'Red de drenaje de %s' por orden de Strahler (máximo 4): 'Red de drenaje de %s "
                     "(Strahler)'. Orden 1: %d tramos, %.2f km. Orden 2: %d tramos, %.2f km. Orden 3: %d tramos, %.2f km."
                     " Orden 4: %d tramos, %.2f km. Relación de bifurcación media: %.2f." % (
                         p["dem"].name, p["dem"].name, r.randint(80, 140), _f(r, 30, 60, 2), r.randint(30, 60),
                         _f(r, 10, 25, 2), r.randint(8, 30), _f(r, 4, 12, 2), r.randint(1, 8), _f(r, 1, 5, 2),
                         _f(r, 2.5, 4, 2)))
    add("slope_classes", ["dem"],
        ["clasifica las pendientes en categorías, por ejemplo superiores a {n} grados",
         "reclasifica la pendiente de {dem} en rangos: 0, 5, 15, {n} y más",
         "¿qué superficie tiene pendiente mayor a {n}°?", "haz clases de pendiente del mde"],
        {"en": ["classify the slopes into categories, for example greater than {n} degrees",
                "how much area has a slope above {n}°?"],
         "pt": ["classifique as declividades em categorias, por exemplo superiores a {n} graus"],
         "fr": ["classe les pentes en catégories, par exemple supérieures à {n} degrés"]},
        lambda p, r: [("reclassify_slope", {"dem": p["dem"].id, "breaks": str(r.n)})],
        "Clasifico las pendientes de «%(dem)s» en categorías.",
        lambda p, r: "Clasifiqué la pendiente de '%s' en 2 clases: 'Pendiente por clases de %s'.\nClase ≤ %d°: %.2f km² "
                     "(%.1f%%)\nClase > %d°: %.2f km² (%.1f%%)" % (
                         p["dem"].name, p["dem"].name, r.n, _f(r, 20, 60, 2), _f(r, 60, 90), r.n, _f(r, 1, 15, 2),
                         _f(r, 5, 30)), nums=(15, 20, 25, 30, 35))
    add("ruggedness", ["dem"],
        ["calcula la rugosidad del terreno de {dem}", "índice de rugosidad (TRI) del mde", "¿qué tan rugoso es el terreno?"],
        {"en": ["calculate the terrain ruggedness of {dem}"], "pt": ["calcule a rugosidade do terreno do {dem}"],
         "fr": ["calcule la rugosité du terrain du {dem}"]},
        lambda p, r: [("terrain_ruggedness", {"dem": p["dem"].id})],
        "Calculo la rugosidad del terreno de «%(dem)s» (TRI de Riley).",
        lambda p, r: "Rugosidad del terreno (TRI de Riley) de '%s' con celdas de 15 m: de 0.0 a %.1f m (media %.1f m). "
                     "Clase de Riley Llano: 100.0%% (%s). Resultado en la capa 'Rugosidad del terreno (TRI) %s'." % (
                         p["dem"].name, _f(r, 20, 80), _f(r, 2, 9), _ha(_f(r, 2000, 9000)), p["dem"].name))
    add("depressions", ["dem"],
        ["identifica las depresiones del mde", "¿dónde hay sumideros en {dem}?", "encuentra las depresiones cerradas"],
        {"en": ["identify the depressions of the DEM"], "pt": ["identifique as depressões do MDE"],
         "fr": ["identifie les dépressions du MNT"]},
        lambda p, r: [("find_depressions", {"dem": p["dem"].id})],
        "Busco las depresiones de «%(dem)s» (relleno del MDE).",
        lambda p, r: "Encontré %.3f km² en depresiones de al menos 0.5 m (máxima %.2f m): 'Depresiones de %s "
                     "(profundidad m)'. Son %d depresiones (polígonos)." % (_f(r, 0.1, 3, 3), _f(r, 1, 6, 2),
                                                                           p["dem"].name, r.randint(5, 300)))
    add("flow", ["dem"],
        ["calcula la dirección de flujo y la acumulación de flujo del mde", "acumulación de flujo de {dem}",
         "saca el flow accumulation del dem"],
        {"en": ["calculate the flow direction and flow accumulation of the DEM"],
         "pt": ["calcule a direção de fluxo e a acumulação de fluxo do MDE"],
         "fr": ["calcule la direction et l'accumulation d'écoulement du MNT"]},
        lambda p, r: [("flow_accumulation", {"dem": p["dem"].id})],
        "Calculo la dirección y la acumulación de flujo de «%(dem)s».",
        lambda p, r: "Calculé la dirección de flujo ('Dirección de flujo de %s', 8 direcciones) y la acumulación de flujo "
                     "('Acumulación de flujo de %s (log10 celdas)', en escala logarítmica: los valores altos son los "
                     "cauces)." % (p["dem"].name, p["dem"].name))
    add("density", ["cuenca", "rios"],
        ["calcula la densidad de drenaje de la cuenca", "densidad de drenaje de {cuenca} con {rios}"],
        {"en": ["calculate the drainage density of the basin"], "pt": ["calcule a densidade de drenagem da bacia"],
         "fr": ["calcule la densité de drainage du bassin"]},
        lambda p, r: [("drainage_density", {"rivers": p["rios"].id, "basin": p["cuenca"].id})],
        "Calculo la densidad de drenaje de «%(cuenca)s» con «%(rios)s».",
        lambda p, r: "Densidad de drenaje de '%s': %.2f km/km² (%.1f km de cauces en %.1f km²)." % (
            p["cuenca"].name, _f(r, 0.8, 3.5, 2), _f(r, 30, 200), _f(r, 20, 120)))
    add("main_channel", ["cuenca", "rios", "dem"],
        ["identifica el cauce principal de la cuenca", "¿cuál es el río principal de {cuenca}?",
         "traza el cauce principal y su pendiente"],
        {"en": ["identify the main channel of the basin"], "pt": ["identifique o canal principal da bacia"],
         "fr": ["identifie le chenal principal du bassin"]},
        lambda p, r: [("main_channel", {"layer": p["rios"].id, "dem": p["dem"].id, "basin": p["cuenca"].id})],
        "Identifico el cauce principal de «%(cuenca)s».",
        lambda p, r: "El cauce principal mide %.2f km (%d tramos, desnivel %.1f m, pendiente media %.2f%%): 'Cauce "
                     "principal'." % (_f(r, 4, 40, 2), r.randint(1, 12), _f(r, 80, 900), _f(r, 0.5, 8, 2)))
    add("morpho", ["cuenca", "dem", "rios"],
        ["calcula el perímetro y el área de la cuenca", "calcula el índice de compacidad de Gravelius de la cuenca",
         "haz la morfometría de {cuenca}", "¿qué forma tiene la cuenca? dame el Kc",
         "parámetros morfométricos de la cuenca"],
        {"en": ["calculate the perimeter and area of the basin", "compute the Gravelius compactness index of the basin"],
         "pt": ["calcule o perímetro e a área da bacia", "calcule o índice de compacidade de Gravelius da bacia"],
         "fr": ["calcule le périmètre et la surface du bassin", "calcule l'indice de compacité de Gravelius du bassin"]},
        lambda p, r: [("basin_morphometry", {"basin": p["cuenca"].id, "dem": p["dem"].id, "streams": p["rios"].id})],
        "Calculo la morfometría de «%(cuenca)s» (área, perímetro, Gravelius…).",
        lambda p, r: "Morfometría de '%s':\n- Área: %.3f km²\n- Perímetro: %.3f km\n- Índice de compacidad de Gravelius "
                     "(Kc): %.3f, forma oval redonda a oval oblonga\n- Relación de circularidad (Rc): %.3f\n- Relieve "
                     "(desnivel): %.1f m\n- Integral hipsométrica: %.3f\n- Densidad de drenaje: %.3f km/km²" % (
                         p["cuenca"].name, _f(r, 20, 200, 3), _f(r, 25, 90, 3), _f(r, 1.25, 1.5, 3), _f(r, 0.4, 0.7, 3),
                         _f(r, 200, 900), _f(r, 0.35, 0.6, 3), _f(r, 0.8, 3, 3)))
    add("hypso", ["cuenca", "dem"],
        ["genera la curva hipsométrica de la cuenca", "calcula el área entre curvas cada {n} m para la curva hipsométrica",
         "normaliza la curva hipsométrica", "haz la curva hipsométrica de {cuenca} cada {n} metros"],
        {"en": ["generate the hypsometric curve of the basin", "area between contours every {n} m for the hypsometric "
                                                               "curve"],
         "pt": ["gere a curva hipsométrica da bacia", "calcule a área entre curvas a cada {n} m"],
         "fr": ["génère la courbe hypsométrique du bassin", "surface entre courbes tous les {n} m"]},
        lambda p, r: [("hypsometric_curve", {"basin": p["cuenca"].id, "dem": p["dem"].id, "interval": r.n})],
        "Hago la curva hipsométrica de «%(cuenca)s» (curvas cada %(n)s m).",
        lambda p, r: "Curva hipsométrica de '%s' con curvas cada %d m (%d franjas, de %.0f a %.0f m). Integral "
                     "hipsométrica: %.3f → cuenca madura (en equilibrio). Tabla: 'Curva hipsométrica de %s'." % (
                         p["cuenca"].name, r.n, r.randint(6, 18), _f(r, 300, 1500), _f(r, 1600, 2800), _f(r, 0.36, 0.58, 3),
                         p["cuenca"].name), nums=(50, 50, 100, 25))
    add("algebra", ["dem"],
        ["haz el álgebra de mapas {dem} * 2", "álgebra de mapas: {dem} > 2000",
         "calculadora ráster: {dem} - 1000"],
        {"en": ["do the map algebra {dem} * 2"], "pt": ["faça a álgebra de mapas {dem} * 2"],
         "fr": ["fais l'algèbre de cartes {dem} * 2"]},
        lambda p, r: [("raster_calculator", {"expression": '"%s@1" %s' % (p["dem"].name, r.op)})],
        "Aplico el álgebra de mapas %(expr)s (cada celda se calcula con los valores de esa misma celda en las capas).",
        lambda p, r: "Creé 'Calculo' con la expresión \"%s@1\" %s." % (p["dem"].name, r.op))
    # ---------------- percepción remota
    add("load_landsat", [],
        ["carga las imágenes Landsat de la carpeta {folder}", "abre la escena Landsat que está en {folder}",
         "pon las bandas de {folder} como una sola imagen"],
        {"en": ["load the Landsat images from the folder {folder}"], "pt": ["carregue as imagens Landsat da pasta {folder}"],
         "fr": ["charge les images Landsat du dossier {folder}"]},
        lambda p, r: [("load_landsat", {"folder": r.folder})],
        "Cargo la escena de «%(folder)s» como una imagen multibanda (banda n = banda n del sensor).",
        lambda p, r: "Cargué 1 escena(s). 'Landsat 8/9 2023-01-15': Landsat 8/9 (OLI), 7 bandas (banda n = Bn…), en color "
                     "natural; papeles: coastal=1, blue=2, green=3, red=4, nir=5, swir1=6, swir2=7. Ya puedes pedir "
                     "composiciones (p. ej. «falso color») o índices (NDVI, NDWI, NDBI…).")
    add("composite", ["img2"],
        ["haz una composición RGB 4 3 2 de {img2}", "pon {img2} en falso color", "composición 5-4-3 de la imagen",
         "muéstrame {img2} en color natural", "combinación de bandas para agricultura de {img2}"],
        {"en": ["make an RGB 4 3 2 composite of {img2}", "show {img2} in false color"],
         "pt": ["faça uma composição RGB 4 3 2 de {img2}", "mostre {img2} em falsa cor"],
         "fr": ["fais une composition RVB 4 3 2 de {img2}", "affiche {img2} en fausses couleurs"]},
        lambda p, r: [("band_composite", {"layer": p["img2"].id, "bands": r.bands})],
        "Hago la composición %(bands)s de «%(img2)s».",
        lambda p, r: "Composición con las bandas %s de '%s' en la capa '%s (RGB %s)'." % (
            r.bands.replace(",", "-"), p["img2"].name, p["img2"].name, r.bands.replace(",", "-")))
    add("index", ["img2"],
        ["calcula el {idx} de {img2}", "saca el índice {idx} de la imagen", "genera el {idx} de {img2}",
         "quiero el {idx} de la imagen landsat"],
        {"en": ["calculate the {idx} of {img2}", "compute {idx} for the image"],
         "pt": ["calcule o {idx} de {img2}"], "fr": ["calcule le {idx} de {img2}"]},
        lambda p, r: [("spectral_index", {"layer": p["img2"].id, "index": r.idx.lower()})],
        "Calculo %(idx)s de «%(img2)s».",
        lambda p, r: "%s de '%s' = (NIR − Rojo)/(NIR + Rojo), con bandas nir=5, red=4 de Landsat 8/9 (OLI). Valores de "
                     "%.2f a %.2f (media %.2f). Resultado en la capa '%s %s'." % (
                         r.idx, p["img2"].name, _f(r, -0.6, -0.1, 2), _f(r, 0.6, 0.95, 2), _f(r, 0.1, 0.5, 2), r.idx,
                         p["img2"].name))
    add("kmeans", ["img2"],
        ["haz una clasificación no supervisada de {img2} en {n} clases", "clasifica {img2} con k-means",
         "agrupa los píxeles de la imagen en {n} clases sin muestras"],
        {"en": ["do an unsupervised classification of {img2} into {n} classes"],
         "pt": ["faça uma classificação não supervisionada de {img2} em {n} classes"],
         "fr": ["fais une classification non supervisée de {img2} en {n} classes"]},
        lambda p, r: [("unsupervised_classification", {"layer": p["img2"].id, "classes": r.n})],
        "Clasifico «%(img2)s» sin muestras (k-means) en %(n)s clases espectrales.",
        lambda p, r: "Clasifiqué '%s' en %d clases espectrales con k-means (bandas 1,2,3,4,5,6,7, sin muestras). Clase 1: "
                     "%s (%.1f%%), NDVI medio -0.12 → ¿agua o sombra? Son clases ESPECTRALES: revisa cada una sobre la "
                     "imagen y nómbralas (o júntalas); para clases temáticas con exactitud medida usa la clasificación "
                     "supervisada con muestras." % (p["img2"].name, r.n, _ha(_f(r, 20, 300)), _f(r, 1, 10)),
        nums=(4, 5, 6, 8))
    add("veg_change", ["img1", "img2"],
        ["compara {img1} y {img2} para identificar cambios en la cobertura vegetal",
         "identifica áreas de deforestación entre {y1} y {y2}", "¿cuánto bosque se perdió entre {img1} y {img2}?",
         "haz el cambio de NDVI entre las dos fechas"],
        {"en": ["compare {img1} and {img2} to identify changes in vegetation cover",
                "identify deforestation areas between {y1} and {y2}"],
         "pt": ["compare {img1} e {img2} para identificar mudanças na cobertura vegetal",
                "identifique áreas de desmatamento entre {y1} e {y2}"],
         "fr": ["compare {img1} et {img2} pour identifier les changements du couvert végétal",
                "identifie les zones de déforestation entre {y1} et {y2}"]},
        lambda p, r: [("vegetation_change", {"before": p["img1"].id, "after": p["img2"].id})],
        "Comparo la vegetación de «%(img1)s» (antes) y «%(img2)s» (después) con el NDVI.",
        lambda p, r: "Comparé el NDVI de '%s' (bandas nir=5, red=4 de Landsat 8/9 (OLI)) y '%s' (bandas nir=5, red=4 de "
                     "Landsat 8/9 (OLI)). Deforestación: %s (%.1f%%). Pérdida de vigor: %s (%.1f%%). Sin cambio: %s "
                     "(%.1f%%). Ganancia de vegetación: %s (%.1f%%)." % (
                         p["img1"].name, p["img2"].name, _ha(_f(r, 20, 900)), _f(r, 0.5, 8), _ha(_f(r, 20, 900)),
                         _f(r, 1, 10), _ha(_f(r, 3000, 9000)), _f(r, 70, 95), _ha(_f(r, 10, 300)), _f(r, 0.2, 5)))
    add("veg_cover", ["img2", "cuenca"],
        ["calcula la cobertura vegetal dentro de la cuenca", "¿qué porcentaje de {cuenca} tiene vegetación?",
         "cobertura de vegetación en {cuenca} con {img2}"],
        {"en": ["calculate the vegetation cover within the basin"], "pt": ["calcule a cobertura vegetal dentro da bacia"],
         "fr": ["calcule le couvert végétal dans le bassin"]},
        lambda p, r: [("vegetation_cover", {"layer": p["img2"].id, "area": p["cuenca"].id})],
        "Mido la cobertura vegetal dentro de «%(cuenca)s» con el NDVI de «%(img2)s».",
        lambda p, r: "Cobertura vegetal dentro de '%s' con el NDVI (bandas nir=5, red=4 de Landsat 8/9 (OLI)). Sin "
                     "vegetación o agua: %s (%.1f%%). Vegetación escasa: %s (%.1f%%). Vegetación moderada: %s (%.1f%%). "
                     "Vegetación densa: %s (%.1f%%). En total %.1f%% tiene vegetación y %.1f%% vegetación moderada o "
                     "densa." % (p["cuenca"].name, _ha(_f(r, 50, 400)), _f(r, 1, 10), _ha(_f(r, 200, 900)),
                                 _f(r, 10, 30), _ha(_f(r, 900, 3000)), _f(r, 30, 50), _ha(_f(r, 300, 2000)),
                                 _f(r, 10, 30), _f(r, 85, 98), _f(r, 50, 80)))
    # ---------------- análisis
    add("flood", ["dem", "rios"],
        ["identifica zonas inundables considerando elevación y proximidad a cauces",
         "¿qué zonas se pueden inundar junto a {rios}?", "mapa de zonas de inundación con {dem} y {rios}",
         "zonas inundables hasta {n} m sobre el cauce"],
        {"en": ["identify flood-prone areas considering elevation and proximity to channels"],
         "pt": ["identifique áreas inundáveis considerando a elevação e a proximidade aos canais"],
         "fr": ["identifie les zones inondables en tenant compte de l'altitude et de la proximité des chenaux"]},
        lambda p, r: [("flood_zones", {"dem": p["dem"].id, "streams": p["rios"].id})],
        "Identifico las zonas susceptibles a inundación con la elevación de «%(dem)s» y la cercanía a «%(rios)s».",
        lambda p, r: "Zonas susceptibles a inundación de '%s' junto a '%s'. Susceptibilidad alta: %s. Susceptibilidad "
                     "media: %s. Susceptibilidad baja: %s. Es una aproximación topográfica (no un modelo hidráulico): no "
                     "considera caudales, periodos de retorno ni obras. Los polígonos están en 'Zonas inundables' para "
                     "cruzarlos con localidades." % (p["dem"].name, p["rios"].name, _ha(_f(r, 50, 400)),
                                                     _ha(_f(r, 100, 600)), _ha(_f(r, 200, 900))), nums=(3, 5, 8))
    add("landslide", ["dem", "geo", "img2"],
        ["identifica zonas susceptibles a deslizamientos con pendiente, geología y cobertura vegetal",
         "mapa de susceptibilidad a remoción en masa", "¿dónde hay riesgo de derrumbes?"],
        {"en": ["identify areas susceptible to landslides using slope, geology and vegetation cover"],
         "pt": ["identifique áreas suscetíveis a deslizamentos com declividade, geologia e cobertura vegetal"],
         "fr": ["identifie les zones sensibles aux glissements de terrain avec la pente, la géologie et le couvert "
                "végétal"]},
        lambda p, r: [("landslide_susceptibility", {"dem": p["dem"].id, "geology": p["geo"].id,
                                                     "vegetation": p["img2"].id})],
        "Evalúo la susceptibilidad a deslizamientos con la pendiente de «%(dem)s», la geología de «%(geo)s» y la "
        "vegetación de «%(img2)s».",
        lambda p, r: "Susceptibilidad a deslizamientos por superposición ponderada. Pendiente con peso 0.50. Geología de "
                     "'%s' (campo LITOLOGIA) con peso 0.30. Vegetación con el NDVI de '%s' con peso 0.20. Susceptibilidad "
                     "muy alta: %s (%.1f%%). Valídala con un inventario de deslizamientos y ajusta los pesos si hace "
                     "falta." % (p["geo"].name, p["img2"].name, _ha(_f(r, 10, 300)), _f(r, 1, 9)))
    add("proximity", ["car"],
        ["genera un mapa de proximidad a carreteras", "distancia a {car} en franjas de 500 m",
         "¿qué tan lejos están las zonas de {car}? haz un mapa de distancias"],
        {"en": ["generate a proximity map to roads"], "pt": ["gere um mapa de proximidade às estradas"],
         "fr": ["génère une carte de proximité aux routes"]},
        lambda p, r: [("proximity_map", {"layer": p["car"].id})],
        "Hago el mapa de proximidad a «%(car)s».",
        lambda p, r: "Mapa de proximidad a '%s' (celda de 30 m, EPSG:32614). Franja de 0 a 250 m: %s. Franja de 250 a 500 "
                     "m: %s. Franja de más de 5000 m: %s. Resultado en la capa 'Proximidad a %s (m)'." % (
                         p["car"].name, _ha(_f(r, 100, 900)), _ha(_f(r, 100, 900)), _ha(_f(r, 1000, 9000)),
                         p["car"].name))
    add("landuse_change", ["uso1", "uso2"],
        ["identifica cambios en el uso de suelo entre {uso1} y {uso2}", "matriz de transiciones de uso de suelo",
         "¿cuánto cambió el uso de suelo entre las dos series?"],
        {"en": ["identify land use changes between {uso1} and {uso2}"],
         "pt": ["identifique mudanças no uso do solo entre {uso1} e {uso2}"],
         "fr": ["identifie les changements d'occupation du sol entre {uso1} et {uso2}"]},
        lambda p, r: [("landuse_change", {"before": p["uso1"].id, "after": p["uso2"].id})],
        "Comparo el uso de suelo de «%(uso1)s» y «%(uso2)s».",
        lambda p, r: "Cambio de uso de suelo entre '%s' (USO) y '%s' (USO): de %s analizadas, %.1f%% sin cambio y %s "
                     "cambiaron. Principales transiciones: Bosque → Agricultura (%s); Pastizal → Asentamiento (%s)." % (
                         p["uso1"].name, p["uso2"].name, _ha(_f(r, 3000, 9000)), _f(r, 60, 90), _ha(_f(r, 300, 1500)),
                         _ha(_f(r, 100, 900)), _ha(_f(r, 20, 300))))
    # ---------------- vectorial y datos
    add("voronoi", ["loc"],
        ["genera polígonos de Voronoi de {loc}", "áreas de influencia de Thiessen de las localidades"],
        {"en": ["generate Voronoi polygons of {loc}"], "pt": ["gere polígonos de Voronoi de {loc}"],
         "fr": ["génère des polygones de Voronoï de {loc}"]},
        lambda p, r: [("voronoi_polygons", {"layer": p["loc"].id})],
        "Genero los polígonos de Voronoi (Thiessen) de «%(loc)s».",
        lambda p, r: "Polígonos de Voronoi (Thiessen) de '%s': %d áreas de influencia en 'Voronoi %s'; cada una conserva "
                     "los atributos de su punto." % (p["loc"].name, p["loc"].count, p["loc"].name))
    add("to_points", ["rios"],
        ["convierte la capa de ríos a puntos", "saca los vértices de {rios}", "pasa {rios} a puntos"],
        {"en": ["convert the rivers layer to points"], "pt": ["converta a camada de rios em pontos"],
         "fr": ["convertis la couche des rivières en points"]},
        lambda p, r: [("convert_geometry", {"layer": p["rios"].id, "to": "puntos"})],
        "Convierto «%(rios)s» a puntos.",
        lambda p, r: "Convertí '%s' a puntos (método: vértices): %d entidades en '%s a puntos'." % (
            p["rios"].name, r.randint(500, 5000), p["rios"].name))
    add("to_polys", ["loc"],
        ["convierte las localidades en polígonos por CVE_MUN", "agrupa los puntos de {loc} en polígonos por municipio",
         "envolvente convexa de {loc} por CVE_MUN"],
        {"en": ["convert the localities into polygons by CVE_MUN"], "pt": ["converta as localidades em polígonos por CVE_MUN"],
         "fr": ["convertis les localités en polygones par CVE_MUN"]},
        lambda p, r: [("convert_geometry", {"layer": p["loc"].id, "to": "poligonos", "field": "CVE_MUN"})],
        "Convierto «%(loc)s» a poligonos.",
        lambda p, r: "Convertí '%s' a polígonos (envolvente convexa por CVE_MUN): %d polígonos en '%s a poligonos'." % (
            p["loc"].name, r.randint(5, 40), p["loc"].name))
    add("areas", ["mun"],
        ["calcula el área de los polígonos de {mun} y sus estadísticas", "crea un nuevo campo con el área en hectáreas en {mun}",
         "¿cuánto mide cada municipio? agrega el área en ha"],
        {"en": ["calculate the area of the polygons of {mun} and their statistics",
                "create a new field with the area in hectares in {mun}"],
         "pt": ["calcule a área dos polígonos de {mun} e suas estatísticas"],
         "fr": ["calcule la surface des polygones de {mun} et leurs statistiques"]},
        lambda p, r: [("polygon_areas", {"layer": p["mun"].id, "units": "ha"})],
        "Calculo el área de los polígonos de «%(mun)s» (ha) y sus estadísticas.",
        lambda p, r: "Calculé áreas elipsoidales (EPSG:7019). En '%s' (campo area_ha): %d polígonos, total %s ha; mínimo "
                     "%s (Tula), máximo %s (Soto la Marina), media %s, mediana %s, desviación estándar %s ha." % (
                         p["mun"].name, p["mun"].count, "{:,.2f}".format(_f(r, 1e5, 8e6)), "{:,.2f}".format(_f(r, 500, 5000)),
                         "{:,.2f}".format(_f(r, 2e5, 6e5)), "{:,.2f}".format(_f(r, 3e4, 9e4)),
                         "{:,.2f}".format(_f(r, 2e4, 8e4)), "{:,.2f}".format(_f(r, 1e4, 9e4))))
    add("empty", ["loc"],
        ["identifica los campos vacíos de {loc}", "¿hay valores nulos en {loc}?", "revisa qué registros tienen datos faltantes"],
        {"en": ["identify the empty fields of {loc}"], "pt": ["identifique os campos vazios de {loc}"],
         "fr": ["identifie les champs vides de {loc}"]},
        lambda p, r: [("find_empty_values", {"layer": p["loc"].id})],
        "Busco los campos vacíos de «%(loc)s».",
        lambda p, r: "'%s': %d de %d registros tienen algún campo vacío (los dejé seleccionados). Por campo: POB %d (%d%%)."
                     " Puedes revisarlos en la tabla de atributos («Mostrar seleccionados»)." % (
                         p["loc"].name, r.randint(2, 20), p["loc"].count, r.randint(2, 20), r.randint(1, 9)))
    add("dups", ["loc"],
        ["elimina los registros duplicados de {loc}", "quita los repetidos de {loc} por NOM_LOC",
         "depura los duplicados de la capa de localidades"],
        {"en": ["remove the duplicate records from {loc}"], "pt": ["elimine os registros duplicados de {loc}"],
         "fr": ["supprime les enregistrements en double de {loc}"]},
        lambda p, r: [("remove_duplicates", {"layer": p["loc"].id})],
        "Quito los registros duplicados de «%(loc)s».",
        lambda p, r: "Quité %d duplicado(s) de '%s' (por todos los atributos): quedan %d registros en '%s sin "
                     "duplicados'. La capa original no se modificó." % (r.randint(1, 9), p["loc"].name, p["loc"].count - 3,
                                                                        p["loc"].name))
    add("stats_poly", ["loc", "mun"],
        ["calcula estadísticas de localidades por municipio", "suma la población de {loc} en cada municipio",
         "¿cuántas localidades y cuánta población hay por municipio?"],
        {"en": ["calculate statistics of localidades by municipio"], "pt": ["calcule estatísticas de localidades por município"],
         "fr": ["calcule des statistiques de localidades par municipio"]},
        lambda p, r: [("stats_by_polygon", {"layer": p["loc"].id, "polygons": p["mun"].id, "fields": ["POB"]})],
        "Resumo «%(loc)s» por cada polígono de «%(mun)s» (POB).",
        lambda p, r: "Resumí '%s' por cada polígono de '%s' en '%s por %s' (campos nuevos: POB_count, POB_sum, POB_mean). "
                     "Mayores por POB_sum: Reynosa %s; Matamoros %s." % (
                         p["loc"].name, p["mun"].name, p["loc"].name, p["mun"].name, "{:,}".format(r.randint(400000, 700000)),
                         "{:,}".format(r.randint(300000, 500000))))
    add("filter_pob", ["loc"],
        ["filtra las localidades con población superior a 5,000 habitantes", "muestra solo {loc} con más de 5000 habitantes",
         "deja solo las localidades urbanas (más de 2,500 hab)"],
        {"en": ["filter the localities with a population greater than 5,000 inhabitants"],
         "pt": ["filtre as localidades com população superior a 5.000 habitantes"],
         "fr": ["filtre les localités avec une population supérieure à 5 000 habitants"]},
        lambda p, r: [("set_layer_filter", {"layer": p["loc"].id, "expression": '"POB" > %d' % r.n})],
        "Filtro «%(loc)s»: \"POB\" > %(n)s.",
        lambda p, r: "Filtré '%s' con \"POB\" > %d: quedan %d entidades visibles." % (p["loc"].name, r.n,
                                                                                    r.randint(5, 60)), nums=(5000,))
    add("folder", [],
        ["crea una carpeta de salida para los resultados", "prepara una carpeta de resultados con subcarpetas vectores, "
                                                            "rasters y mapas"],
        {"en": ["create an output folder for the results"], "pt": ["crie uma pasta de saída para os resultados"],
         "fr": ["crée un dossier de sortie pour les résultats"]},
        lambda p, r: [("make_output_folder", {})],
        "Creo la carpeta de resultados.",
        lambda p, r: "Carpeta de resultados lista: C:\\Users\\jesus\\Documents\\resultados. Desde ahora guardo ahí los "
                     "rásters y capas que genere (y es la carpeta por defecto para exportar).")
    # ---------------- cartografía y layouts
    add("density_map", ["mun"],
        ["crea un mapa temático de densidad de población de {mun}", "mapa de habitantes por km² de los municipios"],
        {"en": ["create a thematic map of population density of {mun}"],
         "pt": ["crie um mapa temático de densidade populacional de {mun}"],
         "fr": ["crée une carte thématique de densité de population de {mun}"]},
        lambda p, r: [("density_map", {"layer": p["mun"].id, "field": "POB"})],
        "Hago el mapa de densidad de «%(mun)s» (POB por km²).",
        lambda p, r: "Densidad de '%s' = POB / área en km² en el campo 'densidad' de '%s', con 5 clases (jenks). Va de %.1f a "
                     "%.1f por km² (media %.1f, mediana %.1f)." % (p["mun"].name, p["mun"].name, _f(r, 1, 20),
                                                                  _f(r, 300, 3000), _f(r, 40, 200), _f(r, 20, 120)))
    add("bivariate", ["mun"],
        ["haz un mapa bivariado de {mun} con POB y la densidad", "mapa bivariado de POB y VIV en {mun}"],
        {"en": ["make a bivariate map of {mun} with POB and density"], "pt": ["faça um mapa bivariado de {mun} com POB e a "
                                                                              "densidade"],
         "fr": ["fais une carte bivariée de {mun} avec POB et la densité"]},
        lambda p, r: [("bivariate_map", {"layer": p["mun"].id, "field1": "POB", "field2": "densidad"})],
        "Hago el mapa bivariado de «%(mun)s» con POB y densidad.",
        lambda p, r: "Mapa bivariado de '%s': POB (terciles: ≤ 12000, ≤ 45000, mayor) contra densidad (POB/km²) (≤ 25, ≤ "
                     "80, mayor). La esquina gris (1-1) es bajo-bajo, el morado oscuro (3-3) alto-alto. Clase de cada "
                     "polígono en el campo 'bivariado' de '%s'." % (p["mun"].name, p["mun"].name))
    add("multivariate", ["mun"],
        ["haz un mapa multivariado de {mun} con POB y VIV", "índice multivariado de los municipios"],
        {"en": ["make a multivariate map of {mun} with POB and VIV"], "pt": ["faça um mapa multivariado de {mun} com POB e VIV"],
         "fr": ["fais une carte multivariée de {mun} avec POB et VIV"]},
        lambda p, r: [("multivariate_map", {"layer": p["mun"].id, "fields": ["POB", "VIV"]})],
        "Hago el mapa multivariado de «%(mun)s» con POB, VIV.",
        lambda p, r: "Índice multivariado de '%s' con POB, VIV: promedio de los puntajes z (cada variable estandarizada: "
                     "(valor − media)/desviación), en el campo 'indice_mv', graduado en 5 cuantiles. Valores > 0 = por "
                     "encima del promedio del conjunto." % p["mun"].name)
    add("atlas", ["mun"],
        ["genera un atlas cartográfico por municipio", "genera un mapa PDF por cada municipio",
         "haz una lámina para cada municipio y expórtalas en pdf"],
        {"en": ["generate a map atlas by municipio", "generate a PDF map for each municipio"],
         "pt": ["gere um atlas cartográfico por município", "gere um mapa em PDF para cada município"],
         "fr": ["génère un atlas cartographique par municipio", "génère une carte PDF pour chaque municipio"]},
        lambda p, r: [("create_atlas", {"layer": p["mun"].id, "export": r.export})],
        "Armo un atlas con una página por cada entidad de «%(mun)s»%(exp)s.",
        lambda p, r: "Atlas en el layout 'Atlas %s': una página por cada entidad de '%s' (%d páginas); el mapa sigue a cada "
                     "entidad con 10%% de margen. El título de cada página es el campo NOMGEO.%s" % (
                         p["mun"].name, p["mun"].name, p["mun"].count,
                         " Exporté %d archivos PDF a 300 dpi en C:\\Users\\jesus\\Documents." % p["mun"].count
                         if r.export else ""))
    # ---------------- automatización
    add("batch_reproj", ["mun", "loc"],
        ["reproyecta todas las capas a EPSG:32614", "pasa todas las capas a UTM 14N (EPSG:32614)"],
        {"en": ["reproject all layers to EPSG:32614"], "pt": ["reprojete todas as camadas para EPSG:32614"],
         "fr": ["reprojette toutes les couches en EPSG:32614"]},
        lambda p, r: [("batch_process", {"operation": "reproject", "crs": "EPSG:32614"})],
        "Reproyecto todas las capas a EPSG:32614 (copias nuevas en un grupo).",
        lambda p, r: "Reproyecté %d capas a EPSG:32614 en el grupo 'Reproyectadas EPSG:32614'. Las originales no "
                     "cambiaron." % len(p.layers))
    add("batch_export", ["mun", "loc"],
        ["exporta todas las capas a GeoPackage", "guarda todo el proyecto en un solo gpkg"],
        {"en": ["export all layers to GeoPackage"], "pt": ["exporte todas as camadas para GeoPackage"],
         "fr": ["exporte toutes les couches en GeoPackage"]},
        lambda p, r: [("batch_process", {"operation": "export", "format": "gpkg"})],
        "Exporto todas las capas a un GeoPackage.",
        lambda p, r: "Exporté %d capas vectoriales a un solo GeoPackage con sus estilos: C:\\Users\\jesus\\Documents\\"
                     "capas_proyecto.gpkg." % len(p.layers))
    add("batch_check", ["mun", "loc"],
        ["identifica errores geométricos en todas las capas", "revisa las geometrías de todas las capas"],
        {"en": ["identify geometry errors in all layers"], "pt": ["identifique erros de geometria em todas as camadas"],
         "fr": ["identifie les erreurs de géométrie dans toutes les couches"]},
        lambda p, r: [("batch_process", {"operation": "check"})],
        "Reviso las geometrías de todas las capas.",
        lambda p, r: "Revisé %d capas: ninguna geometría inválida." % len(p.layers))
    add("batch_buffer", ["rios", "car"],
        ["genera buffers de {n} m para {rios} y {car}", "áreas de influencia de {n} metros de ríos y carreteras"],
        {"en": ["generate {n} m buffers for {rios} and {car}"], "pt": ["gere buffers de {n} m para {rios} e {car}"],
         "fr": ["génère des buffers de {n} m pour {rios} et {car}"]},
        lambda p, r: [("batch_process", {"operation": "buffer", "layers": [p["rios"].id, p["car"].id],
                                         "distance": r.n})],
        "Genero buffers de %(n)s m para «%(rios)s», «%(car)s».",
        lambda p, r: "Hice buffers de %d m de 2 capas en el grupo 'Buffers %d'. Las originales no cambiaron." % (r.n, r.n),
        nums=(100, 250, 500, 1000))
    add("load_folder", [],
        ["carga todas las capas de la carpeta {folder}", "abre todos los shapes que hay en {folder}"],
        {"en": ["load all layers from the folder {folder}"], "pt": ["carregue todas as camadas da pasta {folder}"],
         "fr": ["charge toutes les couches du dossier {folder}"]},
        lambda p, r: [("load_folder", {"folder": r.folder})],
        "Cargo todas las capas de «%(folder)s» en un grupo.",
        lambda p, r: "Cargué %d capa(s) de '%s' en el grupo 'datos': municipios, localidades, mde." % (3, r.folder))
    add("script", [],
        ["crea un script PyQGIS que cargue todas las capas de una carpeta", "escríbeme un script de python que calcule "
                                                                            "el área de todos los polígonos",
         "dame un script para exportar todas las capas a geopackage"],
        {"en": ["create a PyQGIS script that loads all layers from a folder"],
         "pt": ["crie um script PyQGIS que carregue todas as camadas de uma pasta"],
         "fr": ["crée un script PyQGIS qui charge toutes les couches d'un dossier"]},
        lambda p, r: [("write_pyqgis_script", {"task": r.text})],
        "Escribo el script de PyQGIS.",
        lambda p, r: "Escribí el script «carga todas las capas de una carpeta» en C:\\Users\\jesus\\Documents\\"
                     "owen_cargar.py. Ábrelo en la Consola de Python (Mostrar editor › Abrir) y ejecútalo; revisa las "
                     "variables en MAYÚSCULAS del inicio.")
    # ---------------- PostGIS
    add("pg_import", ["mun"],
        ["importa {mun} a PostGIS", "sube la capa de municipios a la base de datos postgres"],
        {"en": ["import {mun} to PostGIS"], "pt": ["importe {mun} para o PostGIS"], "fr": ["importe {mun} dans PostGIS"]},
        lambda p, r: [("import_to_postgis", {"layer": p["mun"].id})],
        "Importo «%(mun)s» a PostGIS con índice espacial.",
        lambda p, r: "Importé '%s' a PostGIS: tabla public.municipios en la conexión 'clase', con clave primaria id, "
                     "geometría geom e índice espacial GIST. La cargué desde la base para verificarla: %d registros (el "
                     "original tiene %d)." % (p["mun"].name, p["mun"].count, p["mun"].count))
    add("pg_query", ["loc", "mun"],
        ["ejecuta en PostGIS una consulta ST_Intersects entre localidades y municipios",
         "en la base de datos, ¿qué localidades caen en cada municipio? usa ST_Intersects"],
        {"en": ["run an ST_Intersects query in PostGIS between localidades and municipios"],
         "pt": ["execute no PostGIS uma consulta ST_Intersects entre localidades e municipios"],
         "fr": ["exécute dans PostGIS une requête ST_Intersects entre localidades et municipios"]},
        lambda p, r: [("run_postgis_sql", {"sql": "SELECT a.*, b.id AS municipios_id FROM localidades a JOIN municipios b "
                                                  "ON ST_Intersects(a.geom, b.geom)",
                                           "name": "localidades en municipios"})],
        "Consulta espacial en PostGIS: las entidades de localidades que intersectan municipios.",
        lambda p, r: "Ejecuté la consulta en 'clase' y la cargué como capa 'localidades en municipios' (%d registros; se "
                     "lee de la base cada vez)." % p["loc"].count)
    add("pg_connect", [],
        ["conéctate a la base de datos PostgreSQL", "¿qué conexiones a postgis tengo?"],
        {"en": ["connect to the PostgreSQL database"], "pt": ["conecte-se ao banco de dados PostgreSQL"],
         "fr": ["connecte-toi à la base de données PostgreSQL"]},
        lambda p, r: [("list_db_connections", {})],
        "Reviso las conexiones a bases de datos de QGIS.",
        lambda p, r: "Conexiones a bases de datos: clase (PostgreSQL/PostGIS).")
    return T


TASKS = _task_list()

# ------------------------------------------------------------------ casos en los que hay que preguntar
ASKS = [
    (["dem"], "identifica zonas inundables con {dem}", {"en": "identify flood-prone areas with {dem}",
                                                       "pt": "identifique áreas inundáveis com {dem}",
                                                       "fr": "identifie les zones inondables avec {dem}"},
     "También necesito los cauces (líneas). Si no los tienes, pídeme primero «identifica la red de drenaje de %(dem)s»."),
    (["mun", "loc"], "identifica las localidades ubicadas dentro de zonas de riesgo",
     {"en": "identify the localities located within risk zones", "pt": "identifique as localidades situadas dentro de "
                                                                       "zonas de risco",
      "fr": "identifie les localités situées dans des zones à risque"},
     "No veo una capa de polígonos de zonas de riesgo. Puedo calcularla primero: «identifica las zonas inundables» o "
     "«susceptibilidad a deslizamientos»; luego cruzo «%(loc)s» con ella."),
    ([], "carga las imágenes landsat", {"en": "load the Landsat images", "pt": "carregue as imagens Landsat",
                                         "fr": "charge les images Landsat"},
     "¿En qué carpeta están las bandas (…_B1.TIF … _B7.TIF)? Arrastra una de ellas al chat o escribe la ruta, p. ej. "
     "C:/landsat/LC08_2023."),
    (["mun", "dem"], "realiza una evaluación multicriterio para identificar zonas prioritarias de conservación",
     {"en": "perform a multicriteria evaluation to identify priority conservation areas",
      "pt": "realize uma avaliação multicritério para identificar áreas prioritárias de conservação",
      "fr": "réalise une évaluation multicritère pour identifier les zones prioritaires de conservation"},
     "Para la evaluación multicriterio dime los criterios (rásters) y sus pesos, p. ej. «prioridad de conservación con "
     "NDVI 40%%, pendiente 20%%, distancia a carreteras 40%%» (invertida: lejos de carreteras = más prioridad). Rásters "
     "disponibles: «%(dem)s». Si falta alguno, puedo crearlo: NDVI, pendiente, mapa de proximidad."),
    (["img2"], "haz una clasificación supervisada de {img2}", {"en": "do a supervised classification of {img2}",
                                                             "pt": "faça uma classificação supervisionada de {img2}",
                                                             "fr": "fais une classification supervisée de {img2}"},
     "Para clasificar '%(img2)s' necesito muestras: una capa de polígonos o puntos con un campo de clase. Si no la "
     "tienes, dime las clases (p. ej. «crea muestras de agua, bosque y urbano») y te preparo la capa para dibujarlas."),
]

# ------------------------------------------------------------------ encadenadas
CHAINS = [
    (["dem"], "extrae la red de drenaje de {dem} y luego haz las zonas inundables",
     {"en": "extract the drainage network of {dem} and then map the flood-prone areas"},
     [("stream_order", lambda p: {"dem": p["dem"].id}, "Clasifiqué 'Red de drenaje de %(dem)s' por orden de Strahler "
                                                       "(máximo 4): 'Red de drenaje de %(dem)s (Strahler)'."),
      ("flood_zones", lambda p: {"dem": p["dem"].id, "streams": "Red de drenaje de %s (Strahler)" % p["dem"].name},
       "Zonas susceptibles a inundación de '%(dem)s' junto a 'Red de drenaje de %(dem)s (Strahler)'. Susceptibilidad "
       "alta: 312.4 ha.")]),
    (["img2", "cuenca"], "recorta {img2} con el polígono de la cuenca y calcula el NDVI del recorte",
     {"en": "clip {img2} with the basin polygon and compute the NDVI of the clip"},
     [("clip_layer", lambda p: {"layer": p["img2"].id, "mask": p["cuenca"].id},
       "Listo: '%(img2)s recortado por %(cuenca)s'."),
      ("spectral_index", lambda p: {"layer": "%s recortado por %s" % (p["img2"].name, p["cuenca"].name), "index": "ndvi"},
       "NDVI de '%(img2)s recortado por %(cuenca)s' = (NIR − Rojo)/(NIR + Rojo), con bandas nir=5, red=4 de Landsat 8/9 "
       "(OLI). Valores de -0.21 a 0.88 (media 0.41).")]),
    (["dem", "rios", "loc"], "haz las zonas inundables y dime qué localidades quedan dentro",
     {"en": "map the flood-prone areas and tell me which localities fall inside"},
     [("flood_zones", lambda p: {"dem": p["dem"].id, "streams": p["rios"].id},
       "Zonas susceptibles a inundación de '%(dem)s' junto a '%(rios)s'. Susceptibilidad alta: 215.0 ha. Los polígonos "
       "están en 'Zonas inundables' para cruzarlos con localidades."),
      ("extract_by_location", lambda p: {"layer": p["loc"].id, "other": "Zonas inundables", "predicate": "intersecta"},
       "Extraje 7 entidades de '%(loc)s' que intersectan 'Zonas inundables': '%(loc)s en Zonas inundables'.")]),
]

QUESTION_FORMS = {
    "escala": ["¿Qué significa la escala de un mapa?", "¿qué indica una escala 1:50 000?"],
    "datum": ["¿Qué es un datum?", "¿Para qué sirve el datum geodésico?"],
    "utm": ["¿Qué es UTM?", "¿Qué son las zonas UTM?"],
    "lambert": ["¿Qué es la proyección Lambert?", "Explica la cónica conforme de Lambert"],
    "raster_vector": ["¿Qué diferencia hay entre un ráster y un vector?", "Compara datos ráster y vectoriales"],
    "densidad_drenaje": ["¿Qué significa que una cuenca tenga una densidad de drenaje elevada?",
                         "¿qué indica una densidad de drenaje alta?", "What does a high drainage density mean?",
                         "O que significa uma densidade de drenagem alta?", "Que signifie une densité de drainage élevée ?"],
    "pendiente_remocion": ["¿Qué relación existe entre la pendiente y la susceptibilidad a procesos de remoción en masa?",
                           "¿cómo influye la pendiente en los deslizamientos?",
                           "How does slope relate to landslide susceptibility?",
                           "Qual a relação entre a declividade e os movimentos de massa?",
                           "Quel est le lien entre la pente et les glissements de terrain ?"],
    "ndvi_ndwi": ["¿Qué diferencias existen entre NDVI y NDWI?", "¿en qué se diferencian el ndvi y el ndwi?",
                  "What is the difference between NDVI and NDWI?", "Qual a diferença entre NDVI e NDWI?",
                  "Quelle est la différence entre le NDVI et le NDWI ?"],
    "src_proyectado": ["¿Por qué es importante utilizar un sistema de coordenadas proyectado para calcular superficies?",
                       "¿por qué no calculo áreas en grados?", "Why use a projected CRS to calculate areas?",
                       "Por que usar um SRC projetado para calcular áreas?",
                       "Pourquoi utiliser un SCR projeté pour calculer des surfaces ?"],
    "mde_30m": ["¿Qué consecuencias tiene utilizar un MDE de 30 metros para delimitar una cuenca pequeña?",
                "¿sirve un dem de 30 m para una cuenca chica?", "What happens if I use a 30 m DEM for a small basin?",
                "Quais as consequências de usar um MDE de 30 m numa bacia pequena?",
                "Quelles conséquences a un MNT de 30 m pour un petit bassin ?"],
    "clasif_supervisada": ["¿Qué limitaciones tiene una clasificación supervisada?",
                           "¿cuáles son los problemas de la clasificación supervisada?",
                           "What are the limitations of supervised classification?",
                           "Quais as limitações da classificação supervisionada?",
                           "Quelles sont les limites de la classification supervisée ?"],
    "datos_inundacion": ["¿Qué información necesito para realizar un análisis de inundaciones?",
                         "¿qué datos ocupo para un estudio de inundación?", "What data do I need for a flood analysis?",
                         "Que dados preciso para uma análise de inundações?",
                         "De quelles données ai-je besoin pour une analyse des inondations ?"],
    "errores_multicriterio": ["¿Qué errores metodológicos podría cometer al realizar un análisis multicriterio?",
                              "¿qué errores son comunes en un análisis multicriterio?",
                              "What methodological errors can I make in a multicriteria analysis?",
                              "Que erros metodológicos posso cometer numa análise multicritério?",
                              "Quelles erreurs méthodologiques peut-on commettre dans une analyse multicritère ?"],
}
_QLANG = ("es", "es", "en", "pt", "fr")


def _pick_lang(rng):
    x = rng.random()
    acc = 0
    for code, w in LANG_SHARE:
        acc += w
        if x < acc:
            return code
    return "es"


def _tr(text, lang):
    return text if lang == "es" else i18n.translate_text(text, lang)


def setup(Conv, Project, vary, REGISTRY):
    """Devuelve [(función, peso)] para TEMPLATES."""

    def fill(text, p, r):
        vals = {k: p.by[k].name for k in p.by}
        vals.update({"n": r.n, "folder": r.folder, "idx": r.idx, "y1": "2015", "y2": "2023"})
        return text.format(**vals)

    def new_conv(p, rng, template, lang):
        conv = Conv(p, template, rng)
        conv.lang = lang
        return conv

    def t_course(rng):
        task = rng.choice(TASKS)
        p = P(rng, task["kinds"], extra=rng.randint(0 if task["kinds"] else 1, 3))
        r = rng
        r.n = rng.choice(task.get("nums") or (5, 6, 8, 25))
        r.folder = rng.choice([r"C:\landsat\LC08_2023", "C:/datos/landsat_marzo", r"D:\imagenes\LC09_L2SP_026046",
                               r"C:\Users\jesus\Downloads\datos_clase"])
        r.idx = rng.choice(["NDVI", "NDVI", "NDWI", "NDBI", "SAVI", "EVI"])
        r.bands = rng.choice(["4,3,2", "5,4,3", "infrarrojo", "natural", "agricultura"])
        r.op = rng.choice(["* 2", "> 2000", "- 1000", "/ 1000"])
        r.export = task["key"] == "atlas" and rng.random() < 0.5
        lang = _pick_lang(rng)
        phrases = task["ml"].get(lang) if lang != "es" else None
        if not phrases:
            lang = "es"
            phrases = task["es"]
        text = fill(rng.choice(phrases), p, r)
        if task["key"] == "atlas" and "pdf" in text.lower():
            r.export = True
        if task["key"] == "script":
            r.text = text
        if lang == "es":
            text = vary(text, rng)
        conv = new_conv(p, rng, "course", lang)
        conv.user(text)
        steps = [{"tool": t, "args": a} for t, a in task["steps"](p, r)]
        vals = {k: p.by[k].name for k in p.by}
        vals.update({"n": r.n, "folder": r.folder, "idx": r.idx, "bands": r.bands.replace(",", "-"),
                     "expr": steps[0]["args"].get("expression", ""), "exp": " y exporto los PDF" if r.export else ""})
        plan_es = task["plan"] % vals
        conv.assistant("tools", _tr(plan_es, lang), steps)
        res = task["result"](p, r)
        conv.results((steps[0]["tool"], True, {"message": res, "layers": []}))
        conv.assistant("answer", _tr(res, lang))
        return conv

    def t_course_ask(rng):
        kinds, es, ml, answer = rng.choice(ASKS)
        p = P(rng, kinds, extra=rng.randint(0 if kinds else 1, 2))
        lang = _pick_lang(rng)
        vals = {k: p.by[k].name for k in p.by}
        text = (ml.get(lang) if lang != "es" else None) or es
        if text is es:
            lang = "es"
        conv = new_conv(p, rng, "course_ask", lang)
        conv.user(vary(text.format(**vals), rng) if lang == "es" else text.format(**vals))
        conv.assistant("ask", _tr(answer % vals, lang))
        return conv

    def t_course_chain(rng):
        kinds, es, ml, steps = rng.choice(CHAINS)
        p = P(rng, kinds, extra=rng.randint(0, 2))
        vals = {k: p.by[k].name for k in p.by}
        lang = "en" if rng.random() < 0.25 and "en" in ml else "es"
        text = (ml["en"] if lang == "en" else es).format(**vals)
        conv = new_conv(p, rng, "course_chain", lang)
        conv.user(vary(text, rng) if lang == "es" else text)
        msg = {"es": "Lo hago en %d pasos." % len(steps), "en": "I'll do it in %d steps." % len(steps)}[lang]
        conv.assistant("tools", msg, [{"tool": t, "args": f(p)} for t, f, _res in steps])
        conv.results(*[(t, True, {"message": res % vals, "layers": []}) for t, _f, res in steps])
        conv.assistant("answer", " ".join(_tr(res % vals, lang) for _t, _f, res in steps))
        return conv

    def t_course_concept(rng):
        c = rng.choice(CONCEPTS)
        forms = QUESTION_FORMS[c["id"]]
        i = rng.choice([j for j in range(len(forms)) if _QLANG[j] in c])
        q = forms[i]
        lang = _QLANG[i]
        p = P(rng, rng.sample(["dem", "cuenca", "rios", "mun"], 2))
        conv = new_conv(p, rng, "course_concept", lang)
        conv.user(vary(q, rng) if lang == "es" else q)
        conv.assistant("answer", "\n\n".join(c[lang]))
        return conv

    return [(t_course, 110), (t_course_ask, 10), (t_course_chain, 8), (t_course_concept, 8)]
