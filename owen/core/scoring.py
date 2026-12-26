"""Compara la respuesta de un modelo con la respuesta esperada (puro, sin dependencias)."""

import json
from collections import defaultdict

from .schema import ParseError, parse_response
from .text import normalize, parse_color, similarity

# Argumentos cuyo valor exacto importa; el resto (mensajes, nombres de salida) se ignora.
IGNORED_ARGS = {"explanation"}


def _norm(value, key=None):
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return round(float(value), 4)
    if isinstance(value, str):
        if key in ("color", "fill_color", "stroke_color"):
            return parse_color(value) or normalize(value)
        if key == "expression":
            return " ".join(normalize(value).replace('"', "").split())
        return normalize(value)
    if isinstance(value, list):
        return [_norm(v, key) for v in value]
    if isinstance(value, dict):
        return {k: _norm(v, k) for k, v in value.items() if k not in IGNORED_ARGS}
    return value


# Argumentos que la herramienta deduce sola si faltan (p. ej. el único layout del proyecto).
INFERABLE_ARGS = set()
LAYER_KEYS = {"layer", "INPUT", "OVERLAY", "POLYGONS", "POINTS", "extent_layer"}
FUZZY_KEYS = {"ramp"}
# Peticiones de información que pueden responderse leyendo el contexto o consultando con una herramienta.
INFO_TOOLS = {"list_layers", "inspect_layer", "list_map_views", "list_layouts", "list_layout_items"}


def _same_layer(gold, pred):
    """Nunca aceptar un prefijo ambiguo como identificador."""
    return gold == pred


_ITEM_KINDS = {"mapa": ("mapa", "map", "marco"), "leyenda": ("leyenda", "legend", "simbologia"),
               "escala": ("escala", "scale"), "norte": ("norte", "flecha", "north", "rosa"),
               "titulo": ("titulo", "title", "texto", "etiqueta", "label"), "logo": ("logo", "imagen", "picture")}


def _item_kind(value):
    n = normalize(str(value))
    return next((k for k, words in _ITEM_KINDS.items() if any(w in n for w in words)), n)


def _value_match(key, gold, pred):
    if isinstance(gold, bool) != isinstance(pred, bool):
        return False
    if key in ("expression", "sql", "path", "file", "field", "item_id"):
        return gold == pred
    if key in LAYER_KEYS or key in {"nir", "red", "raster", "mask", "other", "overlay", "polygons", "points", "dem", "join", "layout", "output_name"}:
        return _same_layer(gold, pred)
    if key == "item" and isinstance(gold, str) and isinstance(pred, str):
        return _item_kind(gold) == _item_kind(pred)  # «leyenda», «Leyenda 1», «la simbología»…
    if key in FUZZY_KEYS and isinstance(gold, str) and isinstance(pred, str):
        return similarity(gold, pred) >= 0.8
    if isinstance(gold, dict) and isinstance(pred, dict):
        return args_match(gold, pred)
    return _norm(gold, key) == _norm(pred, key)


def args_match(gold, pred):
    """Todos los argumentos esperados están presentes y equivalen (sin añadir parámetros operativos)."""
    if set(pred) - set(gold) - {"explanation"}:
        return False
    for key, value in gold.items():
        if key in IGNORED_ARGS:
            continue
        if key not in pred:
            if key in INFERABLE_ARGS:
                continue
            return False
        if not _value_match(key, value, pred[key]):
            return False
    return True


def score(gold_text, pred_text):
    gold = json.loads(gold_text)
    result = {"valid": False, "action": False, "tools": False, "args": False}
    try:
        pred = parse_response(pred_text)
    except ParseError:
        return result
    result["valid"] = True
    result["action"] = pred.action == gold["action"]
    gold_steps = gold.get("steps") or []
    if gold["action"] != "tools":
        # Medida conservadora de concordancia, no una evaluación de equivalencia semántica.
        expected = " ".join(str(gold.get("message", "")).split())
        result["tools"] = result["args"] = result["action"] and " ".join(pred.message.split()) == expected
        return result
    # Herramientas generales (download_data(source=inegi)…) y viejas (download_inegi_charts) cuentan igual.
    from .toolset import canonical
    gold_c = [canonical(s["tool"], s.get("args")) for s in gold_steps]
    pred_c = [canonical(s.tool, s.args) for s in pred.steps]
    result["tools"] = result["action"] and [t for t, _a in pred_c] == [t for t, _a in gold_c]
    result["args"] = result["tools"] and all(args_match(g[1], p[1]) for g, p in zip(gold_c, pred_c))
    return result


def summarize(rows):
    """rows: [(template, score_dict)] -> informe por métrica y plantilla."""
    total = defaultdict(int)
    by_tpl = defaultdict(lambda: defaultdict(int))
    for tpl, sc in rows:
        total["n"] += 1
        by_tpl[tpl]["n"] += 1
        for k, v in sc.items():
            total[k] += int(v)
            by_tpl[tpl][k] += int(v)
    pct = lambda d, k: 100.0 * d[k] / d["n"] if d["n"] else 0.0  # noqa: E731
    lines = ["Ejemplos: %d" % total["n"],
             "JSON válido: %.1f%% · acción correcta: %.1f%% · herramientas correctas: %.1f%% · "
             "argumentos correctos: %.1f%%" % tuple(pct(total, k) for k in ("valid", "action", "tools", "args")),
             "", "%-22s %5s %8s" % ("plantilla", "n", "aciertos")]
    for tpl in sorted(by_tpl, key=lambda t: pct(by_tpl[t], "args")):
        lines.append("%-22s %5d %7.1f%%" % (tpl, by_tpl[tpl]["n"], pct(by_tpl[tpl], "args")))
    return {"overall": {k: pct(total, k) for k in ("valid", "action", "tools", "args")}, "n": total["n"],
            "by_template": {t: {"n": d["n"], "args": pct(d, "args")} for t, d in by_tpl.items()},
            "report": "\n".join(lines)}
