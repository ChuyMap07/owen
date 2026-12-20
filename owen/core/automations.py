"""Plantillas personales de v11. Se guardan opciones tipadas, nunca instrucciones ni capas."""
import json
import math
import re

from .schema import Step

KEY = "automations/v1"
MAX_LAYERS = 8
LABELS = {
    "quality": "Revisar la calidad de las capas",
    "buffer": "Crear áreas de influencia",
    "terrain": "Calcular pendiente y sombreado",
    "project": "Reproyectar copias",
}


def validate(config):
    """Cada plantilla tiene una lista cerrada de parámetros."""
    if not isinstance(config, dict) or not isinstance(config.get("kind"), str):
        raise ValueError
    kind = config["kind"]
    if kind not in LABELS:
        raise ValueError
    fields = {"buffer": {"meters", "dissolve"}, "terrain": {"percent"}, "project": {"epsg"}}
    if set(config) != {"kind"} | fields.get(kind, set()):
        raise ValueError
    if kind == "buffer":
        m = config["meters"]
        if (type(m) not in (int, float) or not 0.01 <= m <= 1000000 or not math.isfinite(m)
                or round(m, 2) != m
                or type(config["dissolve"]) is not bool):
            raise ValueError
    if kind == "terrain" and type(config["percent"]) is not bool:
        raise ValueError
    if kind == "project" and (type(config["epsg"]) is not int or not 1000 <= config["epsg"] <= 999999):
        raise ValueError
    return dict(config)


def valid_label(text):
    return isinstance(text, str) and bool(re.fullmatch(r"[\w ().,%+-]{1,60}", text)) and any(c.isalnum() for c in text)


def load(raw):
    data = json.loads(raw or "{}")
    if not isinstance(data, dict) or any(not valid_label(k) for k in data):
        raise ValueError
    return {k: validate(v) for k, v in data.items()}


def plan(config, layer_ids):
    """Los pasos utilizan ids explícitos. Cada entrada es independiente de la salida anterior."""
    cfg = validate(config)
    if (not isinstance(layer_ids, (list, tuple)) or not 1 <= len(layer_ids) <= MAX_LAYERS
            or any(not isinstance(k, str) or not k.strip() for k in layer_ids)
            or len(set(layer_ids)) != len(layer_ids)):
        raise ValueError
    steps = []
    for lid in layer_ids:
        steps.append(Step("verify_result", {"layer": lid}))
        if cfg["kind"] == "buffer":
            steps.append(Step("buffer_layer", dict(layer=lid, distance=cfg["meters"], unit="m",
                                                   dissolve=cfg["dissolve"])))
        elif cfg["kind"] == "terrain":
            steps.extend([Step("slope", dict(dem=lid, unit="porcentaje" if cfg["percent"] else "grados")),
                          Step("hillshade", {"dem": lid})])
        elif cfg["kind"] == "project":
            steps.append(Step("reproject_layer", {"layer": lid, "crs": "EPSG:%d" % cfg["epsg"]}))
    return steps
