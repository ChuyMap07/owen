"""Guarda en la capa la configuración que no cabe en el renderizador nativo.

Por ejemplo: el método de clasificación, la normalización o los campos de valores
únicos. Se guarda como propiedad personalizada de la capa, así viaja con el
proyecto (.qgz) y con el estilo (.qml).
"""

import json

CONFIG_KEY = "simbologia_avanzada/config"
VERSION = 1


def save_config(layer, config):
    data = dict(config)
    data["version"] = VERSION
    layer.setCustomProperty(CONFIG_KEY, json.dumps(data, ensure_ascii=False))


def load_config(layer):
    raw = layer.customProperty(CONFIG_KEY, "")
    if not raw:
        return {}
    try:
        data = json.loads(str(raw))
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def clear_config(layer):
    layer.removeCustomProperty(CONFIG_KEY)
