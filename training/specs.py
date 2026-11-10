"""Registro «sin QGIS» construido a partir de tool_specs.json (mismas descripciones que en QGIS)."""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from copiloto.tools.registry import Param, Tool, ToolRegistry  # noqa: E402

SPECS_PATH = os.path.join(HERE, "tool_specs.json")


def load_registry(path=SPECS_PATH):
    with open(path, encoding="utf-8") as fh:
        specs = json.load(fh)
    reg = ToolRegistry()
    for spec in specs:
        params = [Param(p["name"], p["type"], p["description"], p["required"], p["default"], p["enum"])
                  for p in spec["params"]]
        reg.register(Tool(spec["name"], spec["description"], params, spec["risk"], func=None))
    return reg
