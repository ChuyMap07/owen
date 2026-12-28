"""Mapa de oro «por roca y fallas»: opción de `gold_targets` que mira 33 medidas de la carta en vez de tres. El mapa normal (`gold_sites`) no cambia.

Sin QGIS: numpy y, para medir, `gold_raster`. De dónde sale (28-dic-2026, `training/oro/roca_y_fallas/`): se revisó qué tenían en común las minas de oro que
el mapa normal deja fuera (lejos de intrusivos y fallas dibujados, en roca metamórfica o riolita, o en cartas con mucho granito) y se agregó lo que faltaba:
tipo y edad de la roca, clase de falla, tamaño del intrusivo y qué rocas hay al lado. Los pesos se aprendieron con minas de oro marcadas en las cartas del
SGM (`LEARNED`) y se probaron una vez en distritos apartados (`TESTED`). No distingue bien el oro de otros metales y no es una probabilidad."""

import re

from . import gold_sites as gold
from .text import normalize

ROCKS = (("metamorfica", r"esquist|gneis|filita|pizarra|cuarcita|meta|marmol|milonit|serpent"), ("intrusiva", None), ("caliza", r"caliza|dolomi|marga|yeso"),
         ("riolita", r"rioli|ignimb|vitrof|acid"), ("andesita", r"andesi|dacit|traqui|volcanic|toba|lahar|pirocl"), ("basalto", r"basalt"),
         ("conglomerado", r"conglom|oligomic|polimic"), ("sedimentaria", r"arenis|lutit|limolit|sediment|pedernal"))
META, BODY, LIME, RHYOLITE, ANDESITE, SEDIMENT = 1, 2, 3, 4, 5, 8
_AGES = (r"precam|proter|paleoz|permic|carbon|devon|silur|ordov|cambr", r"trias|juras", r"cretac", r"paleog|paleoc|eocen|oligoc|inferior", r"neog|mioc|plioc|cuater|superior")
OLD, MESOZOIC, CRETACEOUS, PALEOGENE, NEOGENE, NO_AGE = 1, 2, 3, 4, 5, 6
BIG = 500                       # celdas (5 km²): desde aquí un intrusivo cuenta como grande
LONG = 5000.0                   # metros: desde aquí una falla cuenta como larga

LEARNED = {"charts": 140, "mines": 1026}
# minas de oro que caen en el 20 % mejor de su carta (juntas, no promedio por carta). gain = puntos de mejora y su intervalo del 95 %
TESTED = {"charts": 90, "mines": 526, "with": 57, "without": 52, "gain": 5, "low": 1, "high": 9}
# medida: (peso, media, desviación)
MODEL = {"intrusivo": (0.2389, 0.3075, 0.3797),
         "contactos": (0.1802, 0.2001, 0.1473),
         "falla": (0.1403, 0.4230, 0.2944),
         "roca_metamorfica": (0.0940, 0.0747, 0.2629),
         "roca_intrusiva": (0.0170, 0.1451, 0.3522),
         "roca_caliza": (0.0513, 0.1417, 0.3488),
         "roca_riolita": (-0.2283, 0.3142, 0.4642),
         "roca_andesita": (0.1003, 0.1599, 0.3666),
         "roca_sedimentaria": (0.1407, 0.0629, 0.2428),
         "edad_paleozoico": (0.0272, 0.0217, 0.1457),
         "edad_triasico_jurasico": (0.0641, 0.0790, 0.2697),
         "edad_cretacico": (-0.0647, 0.3580, 0.4794),
         "edad_paleogeno": (-0.0088, 0.3897, 0.4877),
         "edad_neogeno": (-0.0939, 0.1450, 0.3521),
         "falla_normal": (0.2090, 0.2980, 0.3041),
         "falla_inversa": (0.0170, 0.0492, 0.1612),
         "falla_lateral": (0.0530, 0.0852, 0.1916),
         "falla_sin_clase": (0.0515, 0.0688, 0.1833),
         "falla_larga": (0.0139, 0.2010, 0.2745),
         "pliegue": (-0.0662, 0.0982, 0.2341),
         "intrusivo_chico": (0.1654, 0.1160, 0.2156),
         "intrusivo_grande": (-0.0273, 0.2139, 0.3656),
         "intrusivo_6km": (0.0648, 0.4701, 0.3682),
         "dentro_del_intrusivo": (-0.0303, 0.0724, 0.2591),
         "roca_vieja": (0.1288, 0.1318, 0.3383),
         "vieja_intrusivo": (-0.0405, 0.0378, 0.1530),
         "vieja_contactos": (-0.0150, 0.0230, 0.0777),
         "vieja_falla": (-0.0989, 0.0624, 0.1910),
         "junto_a_caliza": (0.0813, 0.1725, 0.3590),
         "junto_a_metamorfica": (0.0929, 0.0918, 0.2733),
         "junto_a_riolita": (-0.0144, 0.3736, 0.4546),
         "junto_a_relleno": (-0.0287, 0.2860, 0.3080),
         "contacto_cerca": (0.1973, 0.1663, 0.2124)}


def rock(description, kind):
    """Clase de roca de una unidad, de 1 a 8; 9 = otra."""
    text = normalize(str(description or ""))
    for i, (_name, words) in enumerate(ROCKS, 1):
        if kind == gold.INTRUSIVE if words is None else re.search(words, text):
            return i
    return len(ROCKS) + 1


def age(text, key):
    """Edad de una unidad según la leyenda o, si no la dice, según su clave."""
    text, key = normalize(str(text or "")), str(key or "")
    for i, words in enumerate(_AGES, 1):
        if re.search(words, text):
            return i
    if key[:1] == "K":
        return CRETACEOUS
    if key[:1] == "J" or key[:2] in ("TR", "Tr"):
        return MESOZOIC
    if key[:2] in ("Te", "To", "Tp"):
        return PALEOGENE
    if key[:2] in ("Tm", "Tn") or key[:1] == "Q":
        return NEOGENE
    return OLD if key[:1] == "P" else NO_AGE


def lines(rows):
    """[(WKB, tipo, metros)] -> las líneas que mide el modelo, por clase. Las «fracturas» no cuentan (véase `gold_sites.is_fault`)."""
    out = {k: [] for k in ("normal", "inversa", "lateral", "sin_clase", "larga", "pliegue")}
    for wkb, name, meters in rows:
        name = normalize(str(name or "")).replace(" ", "_")
        for k, kind in (("normal", "falla_normal"), ("inversa", "falla_inversa"), ("lateral", "falla_lateral"), ("sin_clase", "falla_fractura")):
            if name == kind:
                out[k].append(wkb)
        if gold.is_fault(name) and meters >= LONG:
            out["larga"].append(wkb)
        if "clinal" in name:
            out["pliegue"].append(wkb)
    return out


def features(rocks, ages, kinds, touch, parts, far):
    """Las 33 medidas de cada celda. far = metros a cada cosa (véase `gold_raster.rocks`); `parts`, las tres del mapa normal."""
    import numpy as np

    def near(name, reach):
        return np.exp(-np.minimum(far[name], 3e4) / reach)
    out = {k: parts[k] for k in gold.FEATURES}
    for name, i in (("metamorfica", META), ("intrusiva", BODY), ("caliza", LIME), ("riolita", RHYOLITE), ("andesita", ANDESITE), ("sedimentaria", SEDIMENT)):
        out["roca_" + name] = rocks == i
    for name, i in (("paleozoico", OLD), ("triasico_jurasico", MESOZOIC), ("cretacico", CRETACEOUS), ("paleogeno", PALEOGENE), ("neogeno", NEOGENE)):
        out["edad_" + name] = ages == i
    for name, reach in (("normal", 1000), ("inversa", 1000), ("lateral", 1000), ("sin_clase", 500), ("larga", 1500)):
        out["falla_" + name] = near(name, reach)
    out["pliegue"] = near("pliegue", 1500)
    out["intrusivo_chico"], out["intrusivo_grande"], out["intrusivo_6km"] = near("chico", 1500), near("grande", 2000), near("intrusivo", 6000)
    out["dentro_del_intrusivo"] = far["orilla"] > 500
    old = out["roca_vieja"] = (rocks == META) | np.isin(ages, (OLD, MESOZOIC))
    for k in gold.FEATURES:
        out["vieja_" + k] = old * parts[k]
    for name, reach in (("caliza", 500), ("metamorfica", 500), ("riolita", 500), ("relleno", 1000)):
        out["junto_a_" + name] = near("roca_" + name, reach)
    out["contacto_cerca"] = np.sqrt(np.maximum(gold.average(touch, gold.SMOOTH, gold.visible(kinds)), 0))
    return {k: np.asarray(v, "float32") for k, v in out.items()}


def score(parts):
    """Suma con pesos. Como en el mapa normal, sólo ordena celdas de una misma zona."""
    return sum(w * (parts[k] - mean) / spread for k, (w, mean, spread) in MODEL.items())
