"""Comprobaciones de sentido común sobre los planes del modelo (antes de ejecutarlos).

Si un plan contradice la petición, se devuelve el motivo y el modelo lo corrige.
"""

import re

from .text import layer_score, normalize, similarity

_WHOLE_LAYER = re.compile(r"\b(?:capa|capas|todo|toda|todos|todas|completa|completo)\b")


_UNDO = re.compile(r"\b(?:deshaz|deshacer|deshazlo|revierte|revertir|regresa|vuelve atras|como estaba|undo|revert|"
                   r"desfaz|desfazer|desfaca|annule|annuler|defais|retour arriere)\b")
_ACTIVE_REFS = ("activa", "capa activa", "la capa activa", "mi capa", "esta capa", "la capa", "capa actual",
                "la capa seleccionada", "capa de este lienzo", "la capa de este lienzo", "este lienzo",
                "todas", "todos", "todas las capas", "todos los poligonos", "all")
_LAYER_LINE = re.compile(r"^- (?P<name>.+?) \[id=(?P<id>[^\]]+)\]", re.M)
_LAYER_KEYS = ("layer", "INPUT", "OVERLAY", "POLYGONS", "POINTS", "extent_layer")
# pasos que traen capas nuevas: lo que un paso posterior nombra puede no existir todavía al revisar el plan
_BRINGS = re.compile(r"^(?:download_(?!ai_model)|load_|import_(?!to_)|add_(?:layer_from_file|csv_layer|points_from_table|world_map)$|"
                     r"open_(?:cad|arcgis)$|search_zone$|connect_data_service$|run_recipe$|site_study$|mineral_targets$|gold_targets$|design_route$|view_3d$|make_population_map$|create_(?:query|virtual)_layer$)")
# palabra en la petición -> fragmento esperado en el id del algoritmo
_ALGO_HINTS = [(r"centroide", "centroid"), (r"buffer|bufer|influencia", "buffer"), (r"disuel|disolv", "dissolve"),
               (r"recort|\bclip\b", "clip"), (r"repar|corrig", "fix"), (r"reproyect", "reproject"),
               (r"interse", "intersect"), (r"envolvente|convex", "convexhull")]


def _layer_exists(ref, context):
    if not isinstance(ref, str) or not context:
        return True
    if ref.startswith("{paso-"):      # la capa que saldrá de un paso anterior (core/procedures.py)
        return True
    norm = normalize(ref)
    if norm in _ACTIVE_REFS:
        return True
    layers = [(m.group("name"), m.group("id")) for m in _LAYER_LINE.finditer(context)]
    if not layers:
        return True  # contexto sin lista de capas: no podemos comprobar
    for name, lid in layers:
        if ref == lid or norm == normalize(name) or similarity(ref, name) >= 0.75 or layer_score(ref, name) >= 0.8:
            return True
    return False


_COLOR_TALK = set("no y o ahora mejor pero de del en a al con el la lo los las color un uno una que sea sean quiero ponlo ponla ponlos ponlas pon "
                  "pinta pintalo pintala pintalos pintalas cambia cambialo cambiala cambialos cambialas hazlo hazla tono mas otro por favor".split())


def _only_color(req):
    """«mejor de verde», «ponlos en azul»: sigue hablando de la capa anterior, no nombra un lugar."""
    from .text import parse_color
    rest = " ".join(w for w in re.findall(r"#?[a-z0-9]+", req) if w not in _COLOR_TALK)
    return bool(rest) and len(rest.split()) <= 3 and bool(parse_color(rest))


def _names_layer(request, ref, context):
    """¿La petición nombra la capa `ref`? («pinta los ríos de azul» con la capa Rios_INEGI_2020)."""
    layers = [(m.group("name"), m.group("id")) for m in _LAYER_LINE.finditer(context or "")]
    name = next((n for n, i in layers if ref in (i, n)), None)
    if name is None:
        name = next((n for n, _i in layers if layer_score(str(ref), n) >= 0.8), None)
    if name is None:
        return False
    words = normalize(request).split()
    phrases = words + [" ".join(words[i:i + 2]) for i in range(len(words) - 1)]
    return any(layer_score(p, name) >= 0.9 for p in phrases)


def check_steps(request, steps, context=None, lang="es"):
    """Devuelve un mensaje de corrección o None si el plan es razonable. Las comprobaciones que dependen de
    cómo se nombra la capa en la petición sólo se hacen en español (los nombres de las capas suelen estarlo)."""
    req = normalize(request)
    # sus palabras son el nombre de un procedimiento, no lo que se pide: sólo se comprueba que las capas existan
    saved = bool(re.search(r"\b(?:procedimiento|procedure|procedimento)\b", req))
    brings = False
    for step in steps:
        if step.tool == "undo_last_change" and not _UNDO.search(req):
            return ("El usuario no pidió deshacer nada. Responde a su petición actual: «%s»." % request)
        refs = [step.args.get(k) for k in _LAYER_KEYS if k in step.args]
        if step.tool == "extract_by_location":
            refs.append(step.args.get("other"))
        params = step.args.get("parameters")
        if isinstance(params, dict):
            refs += [params.get(k) for k in _LAYER_KEYS if k in params]
        for ref in refs:
            if not brings and not _layer_exists(ref, context):
                names = ", ".join("'%s' [id=%s]" % (m.group("name"), m.group("id"))
                                  for m in _LAYER_LINE.finditer(context or ""))
                return ("La capa '%s' no existe en este proyecto (no copies ejemplos). Capas reales: %s. "
                        "Usa el id de la capa correcta o «capa activa»." % (ref, names))
        brings = brings or bool(_BRINGS.match(step.tool))
        if saved:
            continue
        if step.tool == "run_processing":
            alg = normalize(str(step.args.get("algorithm") or step.args.get("name") or ""))
            if re.search(r"\b(?:graduad|coropleta|categoriz|simbolog|etiquet|estilo|colorea|graduated|choropl|"
                         r"symbolog|label|rotul|style|colou?r)", req):
                return ("Eso es simbología, no un geoproceso: usa set_graduated_style, set_categorized_style, "
                        "set_labels o auto_style en vez de run_processing.")
            if alg and ":" not in alg:
                return ("'%s' no es un id de algoritmo de Processing (tienen la forma proveedor:nombre, p. ej. "
                        "native:buffer). Búscalo con search_algorithms." % alg)
            single = sum(1 for st in steps if st.tool == "run_processing") == 1 and len(steps) <= 2
            for word, expected in (_ALGO_HINTS if single else []):
                if re.search(word, req) and expected not in alg and alg:
                    return ("El usuario pidió «%s», pero el plan ejecuta %s. Usa el algoritmo que corresponde "
                            "a la petición actual." % (request, alg))
        if step.tool == "set_layer_color" and lang == "es" and not _WHOLE_LAYER.search(req) \
                and not _only_color(req) and not _names_layer(request, step.args.get("layer"), context):
            return ("set_layer_color pinta TODA la capa, pero el usuario pidió un lugar o entidad concreta. "
                    "Usa find_features para localizarla y luego color_features con field y values.")
        if step.tool == "clear_layer_filter" and "filtr" not in req:
            return "El usuario no pidió quitar un filtro."
    return None
