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

_SPLIT = re.compile(r"[\n;]+|(?<=[a-z0-9)])\.\s+|\.$|,?\s+(?:y\s+)?(?:luego|despu[eé]s)\s+", re.I)
_ASK_DISTANCE = "¿A qué distancia de los ríos busco localidades? Indica un valor en m o km."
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
    return [p for p in parts if p]


def _kind(task):
    return next((name for name, rx, _r in _COMPILED if rx.search(normalize(task))), None)


def _resolve(layers, role, text):
    kind, hint = gk.ROLE_HINTS[role]
    candidates = [l for l in layers if l["kind"] == kind]
    named = [l for l in candidates if re.search(hint, normalize(l["name"]))]
    if role in ("basin", "landuse"):
        candidates = named or [l for l in candidates if not re.search(
            gk.ROLE_HINTS["landuse" if role == "basin" else "basin"][1], normalize(l["name"]))]
    names = set(normalize(q) for q in re.findall(r'["«]([^"»]+)["»]', text))
    chosen = [l for l in candidates if normalize(l["name"]) in names]
    if chosen:
        return chosen[0] if len(chosen) == 1 else None
    if len(named) > 1:
        return None
    return gk.find_role(layers, role)


def looks_like_task_list(text):
    tasks = split_tasks(text)
    return len(tasks) >= 2 and any(_kind(t) for t in tasks)


def complete_distance(previous, question, answer):
    """Sólo completa una tarea sin medida. Una respuesta libre sigue su curso normal."""
    if question != _ASK_DISTANCE or not _DIST.fullmatch(normalize(answer)):
        return None
    tasks = split_tasks(previous)
    near = [i for i, t in enumerate(tasks) if _kind(t) == "near"]
    if len(near) != 1 or _DIST.search(normalize(tasks[near[0]])):
        return None
    tasks[near[0]] += " a " + answer.strip()
    return "\n".join(tasks)


def plan_tasks(text, context):
    """Devuelve {"action": "tools"|"ask", "message", "steps", "unknown"} o None si no es una lista de tareas."""
    tasks = split_tasks(text)
    if not looks_like_task_list(text):
        return None
    layers = gk.context_layers(context)
    roles = {r: _resolve(layers, r, text) for r in gk.ROLE_HINTS}
    steps, done, unknown, missing, results = [], [], [], set(), []

    organize_later = thematic = save = False

    def need(*names):
        lacking = [n for n in names if roles.get(n) is None]
        missing.update(lacking)
        return not lacking

    for task in tasks:
        n = normalize(task)
        kind = _kind(task)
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
            organize_later = True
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
            if (not m or len(_DIST.findall(n)) != 1 or re.search(r"(?:-|\d\s+)\d+[.,]?\d*\s*(?:k?m|metros?)\b", n)
                    or re.search(r"[.,]\d{3}$", m.group(1))):
                return {"action": "ask", "steps": [], "unknown": unknown,
                        "message": _ASK_DISTANCE}
            dist = float(m.group(1).replace(",", ".")) * (1000 if m.group(2).startswith("k") else 1)
            if not 0 < dist < float("inf"):
                return {"action": "ask", "steps": [], "unknown": unknown,
                        "message": "Indica una distancia positiva en m o km."}
            steps.append({"tool": "near_features", "args": {"layer": roles["localities"]["id"],
                                                            "near_layer": roles["rivers"]["id"],
                                                            "distance_m": int(dist) if dist.is_integer() else dist}})
            results.append("%s a menos de %g m de %s" % (roles["localities"]["name"], dist, roles["rivers"]["name"]))
            done.append("localidades a menos de %g m de los ríos" % dist)
        elif kind == "thematic":
            thematic = True
        elif kind == "save":
            save = True

    if missing:
        kinds = {gk.ROLE_HINTS[role][0] for role in missing}
        candidates = [l for l in layers if l["kind"] in kinds]
        names = ", ".join("«%s»" % l["name"] for l in candidates[:10]) or "ninguna"
        return {"action": "ask", "steps": [], "unknown": unknown,
                "message": "Para este flujo necesito saber cuál es %s. Capas del proyecto: %s. Dímelo y armo el plan."
                           % (" y ".join(ROLE_LABELS[r] for r in sorted(missing)), names)}
    if thematic:
        if results:
            args = {"layers": list(results)}
            if roles.get("basin"):
                args["context_layer"] = roles["basin"]["id"]
            steps.append({"tool": "thematic_maps", "args": args})
            done.append("mapas temáticos")
        else:
            unknown.append("mapas temáticos (no hay resultados cartografiables en el plan)")
    if organize_later:
        done.append("organizar en grupos")
        steps.append({"tool": "organize_layers", "args": {}})
    if save:
        done.append("guardar en carpetas")
        steps.append({"tool": "save_products", "args": {}})
    if unknown and steps:
        return {"action": "ask", "steps": [], "unknown": unknown,
                "message": "Necesito aclarar estos pasos antes de empezar. " + " / ".join(unknown)}
    if not steps:
        return None
    message = "Plan de %d pasos. %s." % (len(steps), " · ".join(done))
    return {"action": "tools", "steps": steps, "message": message, "unknown": unknown}
