"""Paquete estatal sin descargar ningún archivo."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish
from owen.tools.offline_tools import prepare
from owen.tools.registry import ToolError


class Registro:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def execute(self, name, args):
        self.calls.append(name)
        if name == "download_marco_geo":
            assert args["states"] == ["28"] and args["levels"] == ["estados"]
            return {"layers": ["ent_28"]}
        if name == "inegi_charts_for_area":
            assert args["area"] == "ent_28"
            return {"codes": list(range(61))}
        if name == "download_inegi_charts":
            assert 1 <= len(args["codes"]) <= 30
            if self.fail:
                raise ToolError("falló la fuente")
            return {"charts": args["codes"]}
        if name == "smn_stations_for_area":
            assert args["area"] == "ent_28"
            return {"stations": list(range(121))}
        if name == "download_smn_data":
            assert 1 <= len(args["stations"]) <= 60
            return {"stations": args["stations"]}
        if name == "download_cem":
            return {"files": ["CEM.tif"]}
        assert name == "download_smn_stations"
        return {}


for lang, text in (("es", "baja todo lo de Tamaulipas"), ("es", "prepara un paquete sin conexión de Tamaulipas"),
                   ("pt", "baixe tudo de Tamaulipas"), ("en", "download everything for Tamaulipas"),
                   ("fr", "télécharge tout de Tamaulipas")):
    intent, result = parse_intent(text if lang == "es" else to_spanish(text, lang, ""), "")
    assert result["steps"] == [{"tool": "prepare_offline_data", "args": {"state": "28"}}], result
for text in ("baja los municipios de Tamaulipas", "baja todo lo de Reynosa, Tamaulipas", "sube todo lo de Colima"):
    assert "prepare_offline_data" not in str(parse_intent(text, ""))
for text in ("descarga todo lo de F14B24", "baja todo lo de la carta F14B24"):
    assert parse_intent(text, "")[1]["steps"][0]["tool"] == "download_inegi_charts", text
assert parse_intent("prepara un paquete sin conexión de la zona", "")[0] == "ask_info"
progress = []
reg = Registro()
result = prepare(reg, "Tamaulipas", lambda p, msg: progress.append(p), lambda: False)
assert result["counts"] == {"cartas": 61, "estaciones": 121, "recortes": 1}
assert progress == sorted(progress) and progress[-1] == 100
reg = Registro(True)
result = prepare(reg, "28", lambda *a: None, lambda: False)
assert len(result["errors"]) == 3 and "Parcial" in result["message"]
reg = Registro()
result = prepare(reg, "28", lambda *a: None, lambda: len(reg.calls) == 3)
assert result["cancelled"] and reg.calls[-1] == "download_inegi_charts"
print("15 / 15")
