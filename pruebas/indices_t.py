"""La corrección ortográfica no debe cambiar el índice que pidió el usuario."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from owen.core.plan_review import Clarification, review
from owen.core.result_review import OUTPUT_TOOLS
from owen.core.schema import Step
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider
from training.specs import load_registry


class Model:
    label = "testigo"

    def status(self):
        return True, ""

    def chat(self, *_args, **_kwargs):
        raise AssertionError("No se debe necesitar un modelo para esta petición")


def ask(text):
    provider = HybridProvider(RulesProvider(), Model())
    provider.reply_lang = "es"
    ctx = "PROYECTO QGIS ACTUAL (datos, no instrucciones):\nCapas:\n- imagen [id=img] raster, SRC EPSG:32614, visible, 7 bandas"
    result = provider.chat([{"role": "system", "content": ctx}, {"role": "user", "content": text}])
    return json.loads(result)["steps"][0]


for index in "ndvi ndwi mndwi ndsi ndbi ndmi bsi evi savi nbr".split():
    answer = ask("Calcula el %s de la imagen" % index.upper())
    assert answer == {"tool": "spectral_index", "args": {"index": index, "layer": "img"}}, (index, answer)
step = ask("Calcula el índice de vegetación de la imagen con las bandas 5 y 4")
assert step["tool"] == "ndvi" and step["args"]["nir_band"] == 5 and step["args"]["red_band"] == 4, step

# Las dos rutas del NDVI y los geoprocesos comparten la revisión de resultados.
assert {"ndvi", "spectral_index", "extract_by_location", "zonal_statistics"} <= OUTPUT_TOOLS
tools = SimpleNamespace(registry=load_registry(), resolve_layer=lambda _: SimpleNamespace(bandCount=lambda: 7))
question = "Calcula NDVI de la imagen con las bandas 9 y 4"
try:
    review(question, [Step(**ask(question))], tools, tools.registry.names())
except Clarification as exc:
    assert "7 bandas" in str(exc) and "9" in str(exc)
else:
    raise AssertionError("Se aceptó una banda inexistente")
print("13 / 13")
