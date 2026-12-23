"""Escenas 3D (2.72.0) sin QGIS: las frases en es/en/pt/fr por el camino completo del chat, lo que no es 3D y los archivos del modelo.
Correr desde la raíz: python3 pruebas/escena3d_ml.py"""
import json
import os
import struct
import sys
import tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ["OWEN_STRICT_RULES"] = "1"
import numpy as np
from owen.core import guards, scene3d as S
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider

ok = bad = 0


def check(name, got, want=True):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "->", got, "esperado", want)


CTX = """Capas:
- Casas [id=casas] vector/Polygon, campos: nombre:String, pisos:Integer, altura:Real
- Pozos [id=pozos] vector/Point, campos: nombre:String, prof:Real
- Carreteras [id=carr] vector/LineString, campos: tipo:String
- Municipios [id=mun] vector/Polygon, campos: NOMGEO:String, POBTOT:Integer
- MDE Reynosa [id=mde] raster, 1 banda
"""


class Model:
    label = "falso"

    def status(self):
        return True, "falso"

    def chat(self, messages, schema=None):
        return '{"action":"answer","message":"MODELO"}'


def steps(text, lang="es", open_=False):
    S.LAST.clear()
    if open_:
        S.LAST.update(area="Cerro", exaggeration=2.0, look_from="sur")
    provider = HybridProvider(RulesProvider(), Model())
    provider.reply_lang = lang
    out = json.loads(provider.chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + CTX},
                                    {"role": "user", "content": text}]))
    found = [(s["tool"], s["args"]) for s in out.get("steps") or []]
    if found:
        class Step:
            def __init__(self, tool, args):
                self.tool, self.args = tool, args
        problem = guards.check_steps(text, [Step(*s) for s in found], CTX)
        check("sin objeciones: " + text, problem, None)
    return found


V, X, R3, S3 = "view_3d", "export_3d", "relief_3d", "style_3d"
HERE = {"area": "vista del mapa"}
FIRST = [        # todavía no hay escena
    ("es", "muéstrame este mapa en 3D", [(V, HERE)]),
    ("es", "abre el modelador 3D", [(V, HERE)]),
    ("es", "vista 3D", [(V, HERE)]),
    ("es", "muestra la zona en 3D desde arriba", [(V, {**HERE, "look_from": "arriba"})]),
    ("es", "haz un modelo tridimensional de la zona", [(V, HERE)]),
    ("es", "muéstrame el Cerro de la Silla en 3D", [(V, {"area": "Cerro de la Silla"})]),
    ("es", "quiero ver en 3D Real de Catorce, San Luis Potosí", [(V, {"area": "Real de Catorce, San Luis Potosí"})]),
    ("es", "haz una vista 3D de Reynosa con edificios", [(V, {"area": "Reynosa", "buildings": True})]),
    ("es", "modelo 3D del Pico de Orizaba con relieve x3 visto desde el norte", [(V, {"area": "Pico de Orizaba", "exaggeration": 3.0, "look_from": "norte"})]),
    ("es", "ponme en 3D la carta F14B24 sin paredes", [(V, {"area": "F14B24", "walls": False})]),
    ("es", "¿puedes mostrarme en 3D el volcán Paricutín?", [(V, {"area": "volcán Paricutín"})]),
    ("es", "¿cómo se ve en 3D la Huasteca Potosina?", [(V, {"area": "Huasteca Potosina"})]),
    ("es", "ver en tres dimensiones la Sierra Madre Oriental", [(V, {"area": "Sierra Madre Oriental"})]),
    ("es", "vista 3D de 25.6, -100.2, 5 km", [(V, {"area": "25.6, -100.2, 5 km"})]),
    ("es", "abre una escena 3D de la capa MDE Reynosa", [(V, {"area": "mde"})]),
    ("es", "levanta Casas con el campo pisos en 3D", [(V, {"layer": "casas", "height": "pisos"})]),
    ("es", "levanta los edificios de la capa Casas 30 m en la escena 3D", [(V, {"layer": "casas", "height": "30"})]),
    ("es", "extruye Municipios por población", [(V, {"layer": "mun", "height": "POBTOT"})]),
    ("es", "pon los Pozos como cilindros de 50 m en 3D", [(S3, {"layer": "pozos", "form": "cilindro", "size": 50.0}), (V, {"area": "pozos"})]),
    ("es", "terrazas apiladas del Nevado de Toluca en 3D cada 100 m", [(V, {"area": "Nevado de Toluca"}), (R3, {"kind": "terrazas", "interval": 100.0})]),
    ("es", "haz una maqueta del Popocatépetl para imprimir en 3D de 20 cm", [(X, {"format": "stl", "size_mm": 200.0, "area": "Popocatépetl"})]),
    ("es", "exporta un modelo STL de la Sierra Gorda", [(X, {"format": "stl", "area": "Sierra Gorda"})]),
    ("es", "exporta a GLB el Cerro de las Mitras", [(X, {"format": "glb", "area": "Cerro de las Mitras"})]),
    ("en", "show me this map in 3D", [(V, HERE)]),
    ("en", "open a 3D view of Mount Rainier from the north", [(V, {"area": "Mount Rainier", "look_from": "norte"})]),
    ("en", "3D model of Grand Canyon with relief x2", [(V, {"area": "Grand Canyon", "exaggeration": 2.0})]),
    ("en", "make a 3D print of Pico de Orizaba", [(X, {"format": "stl", "area": "Pico de Orizaba"})]),
    ("en", "raise Casas using the altura field in 3D", [(V, {"layer": "casas", "height": "altura"})]),
    ("pt", "mostre o Pão de Açúcar em 3D", [(V, {"area": "Pão de Açúcar"})]),
    ("pt", "vista 3D de Petrópolis com relevo x3", [(V, {"area": "Petrópolis", "exaggeration": 3.0})]),
    ("fr", "montre-moi le Mont Blanc en 3D", [(V, {"area": "Mont Blanc"})]),
    ("fr", "vue 3D de Chamonix avec bâtiments", [(V, {"area": "Chamonix", "buildings": True})]),
]
AFTER = [        # con una escena abierta
    ("es", "ahora desde el norte", [(V, {"look_from": "norte"})]),
    ("es", "míralo desde el suroeste", [(V, {"look_from": "suroeste"})]),
    ("es", "gira la escena al este", [(V, {"look_from": "este"})]),
    ("es", "deja la escena con relieve x3 vista desde el oeste", [(V, {"exaggeration": 3.0, "look_from": "oeste"})]),
    ("es", "más relieve", [(V, {"exaggeration": 3.0})]),
    ("es", "menos relieve", [(V, {"exaggeration": 1.0})]),
    ("es", "exagera el relieve 4 veces", [(V, {"exaggeration": 4.0})]),
    ("es", "quita las paredes", [(V, {"walls": False})]),
    ("es", "con paredes", [(V, {"walls": True})]),
    ("es", "sin edificios", [(V, {"buildings": False})]),
    ("es", "muéstrame Monterrey en 3D", [(V, {"area": "Monterrey"})]),
    ("es", "guarda la escena 3D como página web", [(X, {"format": "pagina"})]),
    ("es", "guarda la escena 3D para Blender", [(X, {"format": "glb"})]),
    ("es", "guarda la escena 3D para impresora 3D", [(X, {"format": "stl"})]),
    ("es", "haz terrazas apiladas en la escena 3D cada 100 m", [(R3, {"kind": "terrazas", "interval": 100.0})]),
    ("es", "haz curvas de nivel con volumen en la escena 3D cada 50 m", [(R3, {"kind": "curvas", "interval": 50.0})]),
    ("es", "levanta Casas 40 m", [(S3, {"layer": "casas", "height": "40"})]),
    ("es", "deja plana la capa Casas", [(S3, {"layer": "casas", "enabled": False})]),
    ("es", "pon las Carreteras como tubos", [(S3, {"layer": "carr", "form": "tubo"})]),
    ("en", "now from the west", [(V, {"look_from": "oeste"})]),
    ("en", "more relief", [(V, {"exaggeration": 3.0})]),
    ("en", "without walls", [(V, {"walls": False})]),
    ("en", "save the 3D scene for Blender", [(X, {"format": "glb"})]),
    ("en", "stacked terraces every 100 m", [(R3, {"kind": "terrazas", "interval": 100.0})]),
    ("pt", "agora do norte", [(V, {"look_from": "norte"})]),
    ("pt", "sem paredes", [(V, {"walls": False})]),
    ("fr", "maintenant depuis le nord", [(V, {"look_from": "norte"})]),
    ("fr", "plus de relief", [(V, {"exaggeration": 3.0})]),
]
for lang, text, want in FIRST:
    check("%s: %s" % (lang, text), steps(text, lang), want)
for lang, text, want in AFTER:
    check("abierta · %s: %s" % (lang, text), steps(text, lang, True), want)
for text in ("buffer de 30 m a Pozos", "genera curvas de nivel cada 20 m del MDE Reynosa", "abre plano.dwg", "¿qué es 3D?", "zoom a Casas", "exporta el mapa como página web",
             "baja el censo de Colima", "descarga los edificios de Reynosa", "¿cuántas Casas hay?", "sin etiquetas", "quita la capa Casas", "pinta Casas de rojo",
             "traza una carretera de Jaumave a Ocampo a 60 km/h", "muéstrame los edificios de Casas", "pon la capa Casas arriba", "haz un layout con leyenda",
             "haz una gráfica de barras 3D", "exporta el trazo a DXF 3D", "pendiente del MDE Reynosa"):
    check("no es 3D: " + text, [s for s in steps(text, open_=True) if s[0] in (V, X, R3, S3)], [])
# los botones de la escena escriben en el idioma de la interfaz
for lang in ("en", "pt", "fr"):
    for text, tool in (("guarda la escena 3D como página web", X), ("guarda la escena 3D para Blender", X), ("guarda la escena 3D para impresora 3D", X),
                       ("haz terrazas apiladas en la escena 3D cada %g m", R3), ("haz curvas de nivel con volumen en la escena 3D cada %g m", R3)):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n", lang + ".v272_3d.json")
        said = json.load(open(path, encoding="utf-8")).get(text, text)
        said = said % 50 if "%g" in said else said
        check("botón %s: %s" % (lang, said), [s[0] for s in steps(said, lang, True)], [tool])

# ------------------------------------------------------------------------------- archivos
y, x = np.mgrid[0:60, 0:80]
z = (900 + 200 * np.exp(-((x - 40) ** 2 + (y - 30) ** 2) / 200)).astype("float32")
check("relieve suave se estira", S.auto_exaggeration(z, 8000) > 1)
check("sierra abrupta no", S.auto_exaggeration(z * 10, 8000), 1.0)
for text, want in (("desde el norte", "norte"), ("north-west", "noroeste"), ("sud-ouest", "suroeste"), ("de cima", "arriba"), ("hola", None)):
    check("lado " + text, S.side_of(text), want)
print("escena3d_ml: %d bien, %d mal" % (ok, bad))
sys.exit(1 if bad else 0)
