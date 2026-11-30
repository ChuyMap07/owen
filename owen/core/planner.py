"""Planificador de listas de tareas («Inspecciona… Calcula pendientes… Guarda todo en carpetas»).

Convierte cada línea en pasos de herramientas, identifica las capas por su papel (cuenca, DEM,
red hidrográfica, uso de suelo, localidades) y devuelve un único plan para confirmar.
Puro: sin QGIS (trabaja sobre el texto de contexto).
"""

import re

from . import gis_knowledge as gk
from .text import normalize

#: nombre de la capa que crea cada herramienta de terreno (tools/geo_tools.py), para organizarla después
_DEDICATED_OUT = {"slope": "Pendiente de %s", "hillshade": "Sombreado de %s", "aspect": "Orientación de %s"}

ROLE_LABELS = {"basin": "la cuenca (polígono)", "dem": "el modelo de elevación (DEM, ráster)",
               "rivers": "la red hidrográfica (líneas)", "landuse": "el uso de suelo y vegetación (polígonos)",
               "localities": "las localidades (puntos)"}

_SPLIT = re.compile(r"[\n;]+|(?<=[a-z0-9)])\.\s+|\.$")
_DIST = re.compile(r"(\d+(?:[.,]\d+)?)\s*(km|kilometros?|m|metros?)\b")

# (nombre, regex, papeles necesarios)
TASKS = [
    ("inspect", r"\b(?:inspecciona|revisa|analiza|lista)\b.*\b(?:archivos|capas|datos|insumos)\b", ()),
    ("crs", r"\b(?:sistemas? de (?:coordenadas|referencia)|\bsrc\b|proyecciones|crs)\b", ()),
    ("organize", r"\b(?:organiza|ordena|agrupa)\b.*\b(?:capas|grupos)\b|\bgrupos\b", ()),
    ("slope", r"\bpendientes?\b", ("dem",)),
    ("hillshade", r"\b(?:sombreado|hillshade|relieve sombreado)\b", ("dem",)),
    ("drainage", r"\bdensidad de drenaje\b", ("rivers", "basin")),
    ("landuse", r"\b(?:uso de suelo|uso del suelo|vegetacion|usv|cobertura)\b", ("landuse", "basin")),
    ("near", r"\b(?:localidades|asentamientos|poblados|comunidades)\b.*\b(?:proxim|cerca|cercan|a menos de|junto)",
     ("localities", "rivers")),
    ("thematic", r"\bmapas? tematic|\bmapas? de (?:los )?resultados\b|\bcartografia de (?:los )?resultados\b", ()),
    ("save", r"\b(?:guarda|guardar|exporta|exportar|salva|organiza)\b.*\b(?:carpetas?|productos|resultados)\b", ()),
]
_COMPILED = [(name, re.compile(rx), roles) for name, rx, roles in TASKS]


def split_tasks(text):
    parts = [p.strip(" -•*\t") for p in _SPLIT.split(text or "")]
    return [p for p in parts if len(p.split()) >= 2]


def looks_like_task_list(text):
    return len(split_tasks(text)) >= 3


def plan_tasks(text, context):
    """Devuelve {"action": "tools"|"ask", "message", "steps", "unknown"} o None si no es una lista de tareas."""
    tasks = split_tasks(text)
    if len(tasks) < 3:
        return None
    layers = gk.context_layers(context)
    roles = {r: gk.find_role(layers, r) for r in gk.ROLE_HINTS}
    steps, done, unknown, missing, results = [], [], [], set(), []

    def need(*names):
        lacking = [n for n in names if roles.get(n) is None]
        missing.update(lacking)
        return not lacking

    for task in tasks:
        n = normalize(task)
        kind = next((name for name, rx, _r in _COMPILED if rx.search(n)), None)
        if kind == "save" and "carpeta" not in n and "producto" not in n and "todo" not in n:
            kind = None
        if kind is None:
            hit = gk.match(n)
            if hit and hit[2] in ("raster",) and roles.get("dem"):
                alg, label = hit[0], hit[1]
                params = {"INPUT": roles["dem"]["id"]}
                if hit[3]:
                    value = gk.numeric_value(n, hit[3][1])
                    if value is None:
                        unknown.append(task + " (falta el valor)")
                        continue
                    params[hit[3][0]] = value
                direct = gk.dedicated_call(alg, params)
                if direct is not None:      # herramienta propia (pendiente, sombreado, curvas…)
                    steps.append({"tool": direct[0], "args": direct[1]})
                    if direct[0] == "contours":
                        results.append("Curvas %g %s" % (direct[1]["interval"], roles["dem"]["name"]))
                    else:
                        results.append(_DEDICATED_OUT.get(direct[0], label + " de %s") % roles["dem"]["name"])
                else:
                    steps.append({"tool": "run_processing", "args": {"algorithm": alg, "parameters": params,
                                                                     "output_name": label}})
                    results.append(label)
                done.append(label.lower())
            else:
                unknown.append(task)
            continue
        if kind == "inspect":
            steps.append({"tool": "list_layers", "args": {}})
            done.append("inspeccionar capas")
        elif kind == "crs":
            steps.append({"tool": "crs_report", "args": {}})
            done.append("revisar SRC")
        elif kind == "organize":
            organize_later = True  # se hace al final, cuando ya existan los resultados
            done.append("organizar en grupos")
        elif kind == "slope" and need("dem"):
            steps.append({"tool": "slope", "args": {"dem": roles["dem"]["id"]}})
            results.append(_DEDICATED_OUT["slope"] % roles["dem"]["name"])
            done.append("pendiente")
        elif kind == "hillshade" and need("dem"):
            steps.append({"tool": "hillshade", "args": {"dem": roles["dem"]["id"]}})
            results.append(_DEDICATED_OUT["hillshade"] % roles["dem"]["name"])
            done.append("sombreado")
        elif kind == "drainage" and need("rivers", "basin"):
            steps.append({"tool": "drainage_density", "args": {"rivers": roles["rivers"]["id"],
                                                               "basin": roles["basin"]["id"]}})
            done.append("densidad de drenaje")
        elif kind == "landuse" and need("landuse", "basin"):
            steps.append({"tool": "landuse_stats", "args": {"landuse": roles["landuse"]["id"],
                                                            "basin": roles["basin"]["id"]}})
            results.append("Uso de suelo en la cuenca")
            done.append("uso de suelo en la cuenca")
        elif kind == "near" and need("localities", "rivers"):
            m = _DIST.search(n)
            dist = 500.0
            if m:
                dist = float(m.group(1).replace(",", ".")) * (1000 if m.group(2).startswith("k") else 1)
            steps.append({"tool": "near_features", "args": {"layer": roles["localities"]["id"],
                                                            "near_layer": roles["rivers"]["id"],
                                                            "distance_m": int(dist) if dist.is_integer() else dist}})
            results.append("%s a menos de %g m de %s" % (roles["localities"]["name"], dist, roles["rivers"]["name"]))
            done.append("localidades a menos de %g m de los ríos" % dist)
        elif kind == "thematic":
            thematic = True
            done.append("mapas temáticos")
        elif kind == "save":
            save = True
            done.append("guardar en carpetas")

    if missing:
        names = ", ".join("%s [%s]" % (l["name"], l["kind"]) for l in layers) or "ninguna"
        return {"action": "ask", "steps": [], "unknown": unknown,
                "message": "Para este flujo necesito saber cuál es %s. Capas del proyecto: %s. Dímelo y armo el plan."
                           % (" y ".join(ROLE_LABELS[r] for r in sorted(missing)), names)}
    if "mapas temáticos" in done:
        if results:
            args = {"layers": list(results)}
            if roles.get("basin"):
                args["context_layer"] = roles["basin"]["id"]
            steps.append({"tool": "thematic_maps", "args": args})
        else:
            unknown.append("mapas temáticos (no hay resultados cartografiables en el plan)")
    if "organizar en grupos" in done:
        steps.append({"tool": "organize_layers", "args": {}})
    if "guardar en carpetas" in done:
        steps.append({"tool": "save_products", "args": {}})
    if not steps:
        return None
    message = "Plan de %d pasos: %s." % (len(steps), ", ".join(done))
    if unknown:
        message += " No sé hacer automáticamente: %s." % "; ".join(unknown)
    return {"action": "tools", "steps": steps, "message": message, "unknown": unknown}
