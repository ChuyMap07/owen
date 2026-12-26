"""La corrección ortográfica no debe cambiar el índice que pidió el usuario."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider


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
print("11 / 11")
