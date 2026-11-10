"""Compara la respuesta de un modelo con la respuesta esperada (puro, sin dependencias)."""

import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from copiloto.core.schema import ParseError, parse_response  # noqa: E402
from copiloto.core.text import normalize, parse_color  # noqa: E402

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


def args_match(gold, pred):
    """Todos los argumentos esperados están presentes y con el mismo valor (extras opcionales permitidos)."""
    for key, value in gold.items():
        if key in IGNORED_ARGS:
            continue
        if key not in pred or _norm(value, key) != _norm(pred[key], key):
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
        result["tools"] = result["args"] = result["action"]
        return result
    pred_tools = [s.tool for s in pred.steps]
    result["tools"] = result["action"] and pred_tools == [s["tool"] for s in gold_steps]
    result["args"] = result["tools"] and all(args_match(g["args"], p.args)
                                             for g, p in zip(gold_steps, pred.steps))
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
            "report": "\n".join(lines)}
