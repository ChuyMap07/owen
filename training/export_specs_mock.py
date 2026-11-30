"""Exporta tool_specs.json SIN QGIS: sustituye los módulos de qgis por simulacros (sólo se registran las herramientas)."""
import json, os, sys, types
from unittest.mock import MagicMock

HERE = os.path.dirname(os.path.abspath(__file__))
root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(HERE)
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "tool_specs.json")
sys.path.insert(0, root)


class _Mod(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        m = MagicMock(name=name)
        setattr(self, name, m)
        return m


for name in ("qgis", "qgis.core", "qgis.gui", "qgis.analysis", "qgis.utils", "qgis.PyQt", "qgis.PyQt.QtCore",
             "qgis.PyQt.QtGui", "qgis.PyQt.QtWidgets", "processing"):
    sys.modules[name] = _Mod(name)
from owen.tools.qgis_tools import QgisTools
reg = QgisTools(MagicMock()).registry
specs = [{"name": t.name, "description": t.description, "risk": t.risk,
          "params": [{"name": p.name, "type": p.type, "description": p.description, "required": p.required,
                      "default": p.default, "enum": p.enum} for p in t.params]}
         for t in (reg.get(n) for n in reg.names())]
json.dump(specs, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("%d herramientas exportadas" % len(specs))
