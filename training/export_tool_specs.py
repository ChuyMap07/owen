"""Exporta las especificaciones reales de las herramientas a training/tool_specs.json.

Se ejecuta con el Python de QGIS (necesita PyQGIS):
    QT_QPA_PLATFORM=offscreen python3 training/export_tool_specs.py
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "integration"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def collect():
    from test_qgis_tools import FakeIface, setUpModule
    setUpModule()
    from copiloto.tools.qgis_tools import QgisTools
    reg = QgisTools(FakeIface()).registry
    specs = []
    for name in reg.names():
        tool = reg.get(name)
        specs.append({
            "name": tool.name, "description": tool.description, "risk": tool.risk,
            "params": [{"name": p.name, "type": p.type, "description": p.description, "required": p.required,
                        "default": p.default, "enum": p.enum} for p in tool.params],
        })
    return specs


if __name__ == "__main__":
    specs = collect()
    with open(os.path.join(HERE, "tool_specs.json"), "w", encoding="utf-8") as fh:
        json.dump(specs, fh, ensure_ascii=False, indent=1)
    print("%d herramientas exportadas" % len(specs))
