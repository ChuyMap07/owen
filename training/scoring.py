"""Las dos calificaciones de la prueba del entrenamiento.

`score` es la de owen/core/scoring.py, que usa también el autoexamen. `score_v12` es la que se usó hasta la v12: cuenta la acción, las herramientas
y los argumentos esperados, sin fijarse en lo que sobra ni en cómo se redacta una pregunta. Con ella se comparan las versiones entre sí."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from owen.core.schema import ParseError, parse_response  # noqa: E402
from owen.core.scoring import score, summarize  # noqa: E402,F401
from owen.core.text import normalize, parse_color, similarity  # noqa: E402

# Argumentos cuyo valor exacto importa; el resto (mensajes, nombres de salida) se ignora.
IGNORED_ARGS = {"output_name", "item_id", "explanation"}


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
INFERABLE_ARGS = {"layout"}
LAYER_KEYS = {"layer", "INPUT", "OVERLAY", "POLYGONS", "POINTS", "extent_layer"}
FUZZY_KEYS = {"ramp"}
# Peticiones de información que pueden responderse leyendo el contexto o consultando con una herramienta.
INFO_TOOLS = {"list_layers", "inspect_layer", "list_map_views", "list_layouts", "list_layout_items"}


def _same_layer(gold, pred):
    """Acepta el id exacto o el nombre de la capa (los ids empiezan por el nombre)."""
    if not isinstance(gold, str) or not isinstance(pred, str):
        return gold == pred
    g, p = normalize(gold), normalize(pred)
    if g == p:
        return True
    slug = "".join(c if c.isalnum() else "_" for c in p)
    return len(slug) >= 3 and g.startswith(slug)


_ITEM_KINDS = {"mapa": ("mapa", "map", "marco"), "leyenda": ("leyenda", "legend", "simbologia"),
               "escala": ("escala", "scale"), "norte": ("norte", "flecha", "north", "rosa"),
               "titulo": ("titulo", "title", "texto", "etiqueta", "label"), "logo": ("logo", "imagen", "picture")}


def _item_kind(value):
    n = normalize(str(value))
    return next((k for k, words in _ITEM_KINDS.items() if any(w in n for w in words)), n)


def _value_match(key, gold, pred):
    if key in LAYER_KEYS:
        return _same_layer(gold, pred)
    if key == "item" and isinstance(gold, str) and isinstance(pred, str):
        return _item_kind(gold) == _item_kind(pred)  # «leyenda», «Leyenda 1», «la simbología»…
    if key in FUZZY_KEYS and isinstance(gold, str) and isinstance(pred, str):
        return similarity(gold, pred) >= 0.8
    if isinstance(gold, dict) and isinstance(pred, dict):
        return args_match(gold, pred)
    return _norm(gold, key) == _norm(pred, key)


def args_match(gold, pred):
    """Todos los argumentos esperados están presentes y equivalen (extras opcionales permitidos)."""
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


def score_v12(gold_text, pred_text):
    gold = json.loads(gold_text)
    result = {"valid": False, "action": False, "tools": False, "args": False}
    try:
        pred = parse_response(pred_text)
    except ParseError:
        return result
    result["valid"] = True
    result["action"] = pred.action == gold["action"]
    gold_steps = gold.get("steps") or []
    if gold["action"] == "answer" and pred.action == "tools" and pred.steps and \
            all(s.tool in INFO_TOOLS for s in pred.steps):
        return {"valid": True, "action": True, "tools": True, "args": True}  # consultar antes de responder
    if gold["action"] != "tools":
        result["tools"] = result["args"] = result["action"]
        return result
    # Herramientas generales (download_data(source=inegi)…) y viejas (download_inegi_charts) cuentan igual.
    from owen.core.toolset import canonical
    gold_c = [canonical(s["tool"], s.get("args")) for s in gold_steps]
    pred_c = [canonical(s.tool, s.args) for s in pred.steps]
    result["tools"] = result["action"] and [t for t, _a in pred_c] == [t for t, _a in gold_c]
    result["args"] = result["tools"] and all(args_match(g[1], p[1]) for g, p in zip(gold_c, pred_c))
    return result
