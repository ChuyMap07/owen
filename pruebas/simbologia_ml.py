"""Simbología avanzada desde el chat (2.80.0) sin QGIS: las frases en es/en/pt/fr por el camino completo del chat y lo que NO es suyo.
Correr desde la raíz: python3 pruebas/simbologia_ml.py"""
import json
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ["OWEN_STRICT_RULES"] = "1"
from owen.core import guards, router
from owen.providers import symbology_rules
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider

ok = bad = 0
OURS = ("open_symbology", "apply_symbol_recipe", "terrain_style", "export_arcgis_style", "use_arcgis_gallery")
G = "use_arcgis_gallery"


def check(name, got, want=True):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "->", got, "esperado", want)


CTX = """Capa activa: Ríos
Capas:
- Ríos [id=rios] vector/LineString, campos: nombre:String, orden:Integer
- Pozos [id=pozos] vector/Point, campos: nombre:String, prof:Real
- Municipios [id=mun] vector/Polygon, campos: NOMGEO:String, POBTOT:Integer
- Curvas de nivel [id=curvas] vector/LineString, campos: ELEV:Real
- MDE Reynosa [id=mde] raster, 1 banda
"""


class Model:
    label = "falso"

    def status(self):
        return True, "falso"

    def chat(self, messages, schema=None):
        return '{"action":"answer","message":"MODELO"}'


def steps(text, lang="es"):
    provider = HybridProvider(RulesProvider(), Model())
    provider.reply_lang = lang
    out = json.loads(provider.chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + CTX},
                                    {"role": "user", "content": text}]))
    found = [(s["tool"], s["args"]) for s in out.get("steps") or []]
    if found:
        class Step:
            def __init__(self, tool, args):
                self.tool, self.args = tool, args
        check("sin objeciones: " + text, guards.check_steps(text, [Step(*s) for s in found], CTX), None)
    return found


O, A, T, E = OURS[:4]
CASES = [
    ("es", "abre la simbología avanzada", O, {}),
    ("es", "abre la simbología avanzada de Ríos", O, {"layer": "rios"}),
    ("es", "simbología avanzada", O, {}),
    ("es", "abre el panel de simbología de Municipios en etiquetas", O, {"layer": "mun", "tab": "etiquetas"}),
    ("es", "muéstrame la simbología avanzada en la pestaña terreno", O, {"tab": "terreno"}),
    ("es", "ponle a Pozos el efecto luciérnaga", A, {"layer": "pozos", "recipe": "luciernaga"}),
    ("es", "aplica acuarela a Municipios", A, {"layer": "mun", "recipe": "acuarela"}),
    ("es", "haz que los Pozos brillen como luciérnagas de color azul", A, {"layer": "pozos", "recipe": "luciernaga", "color": "azul"}),
    ("es", "pon la capa Municipios con papel recortado", A, {"layer": "mun", "recipe": "papel"}),
    ("es", "dale a los Ríos líneas de agua", A, {"layer": "rios", "recipe": "costa"}),
    ("es", "aplica punteado costero a esta capa", A, {"layer": "activa", "recipe": "punteado"}),
    ("es", "haz curvas iluminadas del MDE Reynosa cada 20 m", T, {"dem": "mde", "style": "tanaka", "interval": 20.0}),
    ("es", "haz curvas de nivel iluminadas tipo Tanaka", T, {"dem": "mde", "style": "tanaka"}),
    ("es", "aplica Tanaka a Municipios con el campo POBTOT", A, {"layer": "mun", "recipe": "tanaka", "field": "POBTOT"}),
    ("en", "make illuminated contours from MDE Reynosa", T, {"dem": "mde", "style": "tanaka"}),
    ("es", "pon Municipios como mapa político", A, {"layer": "mun", "recipe": "banda"}),
    ("es", "pon los Pozos como esferas de vidrio rojas más grandes", A, {"layer": "pozos", "recipe": "orbe", "color": "rojo", "size": 2}),
    ("es", "desvanece lo de afuera de Municipios con efecto velo alrededor", A, {"layer": "mun", "recipe": "velo"}),
    ("es", "haz un sombreado grafito del MDE Reynosa", T, {"dem": "mde", "style": "grafito"}),
    ("es", "crea un sombreado cromático con tres luces", T, {"dem": "mde", "style": "cromatico"}),
    ("es", "pon bruma en los valles del MDE Reynosa", T, {"dem": "mde", "style": "bruma"}),
    ("es", "haz terrazas con falso 3D cada 50 m", T, {"dem": "mde", "style": "terrazas", "interval": 50.0}),
    ("es", "haz un relieve oblicuo del MDE Reynosa", T, {"dem": "mde", "style": "oblicuo"}),
    ("es", "guarda la simbología de Municipios para ArcGIS Pro", E, {"layer": "mun"}),
    ("es", "exporta el estilo de Ríos a .lyrx", E, {"layer": "rios"}),
    ("en", "open advanced symbology for Ríos", O, {"layer": "rios"}),
    ("en", "make Pozos glow like fireflies", A, {"layer": "pozos", "recipe": "luciernaga"}),
    ("en", "apply a watercolor effect to Municipios", A, {"layer": "mun", "recipe": "acuarela"}),
    ("en", "give this layer water lines", A, {"layer": "activa", "recipe": "costa"}),
    ("en", "make a graphite hillshade from MDE Reynosa", T, {"dem": "mde", "style": "grafito"}),
    ("en", "make fake 3D terraces every 50 m", T, {"dem": "mde", "style": "terrazas", "interval": 50.0}),
    ("en", "export the symbology of Municipios to ArcGIS Pro", E, {"layer": "mun"}),
    ("pt", "abra a simbologia avançada de Ríos", O, {"layer": "rios"}),
    ("pt", "aplique o efeito aquarela a Municipios", A, {"layer": "mun", "recipe": "acuarela"}),
    ("pt", "faça um relevo com névoa do MDE Reynosa", T, {"dem": "mde", "style": "bruma"}),
    ("fr", "ouvre la symbologie avancée de Ríos", O, {"layer": "rios"}),
    ("fr", "applique l'effet aquarelle à Municipios", A, {"layer": "mun", "recipe": "acuarela"}),
    ("fr", "crée un ombrage graphite du MDE Reynosa", T, {"dem": "mde", "style": "grafito"}),
    ("es", "trae la galería de ArcGIS Pro", G, {}),
    ("es", "ponle a Pozos el símbolo «Well» de la galería de ArcGIS Pro", G, {"layer": "pozos", "name": "Well"}),
    ("es", "usa la rampa Elevation de ArcGIS en el MDE Reynosa", G, {"layer": "mde", "name": "elevacion", "kind": "ramp"}),
    ("en", "import the ArcGIS Pro symbol gallery", G, {}),
    ("en", "give Pozos the school symbol from ArcGIS", G, {"layer": "pozos", "name": "school"}),
]
for lang, text, tool, args in CASES:
    check("%s: %s" % (lang, text), steps(text, lang), [(tool, args)])
# lo que no es suyo: mapas terminados, estilos simples, 3D, archivos de ArcGIS y preguntas
for text in ("haz un mapa estilo acuarela de Municipios", "hazme un mapa bonito de Municipios", "pinta Ríos de azul", "pon etiquetas a Municipios",
             "haz un sombreado del MDE Reynosa", "haz terrazas apiladas en la escena 3D cada 100 m", "abre estilo.lyrx", "ponle a Municipios el estilo de predios.lyrx",
             "¿qué es la simbología?", "¿qué es el método Tanaka?", "buffer de 30 m a Pozos", "muéstrame este mapa en 3D", "quita la capa Ríos",
             "genera curvas de nivel cada 20 m del MDE Reynosa", "clasifica Municipios por POBTOT", "haz un layout con estilo recorte", "pon sombra al título del layout",
             "descarga los ríos de F14B24", "pinta Municipios por POBTOT en pastel", "cambia la simbología de Municipios a rojo", "un mapa oscuro de los Pozos"):
    check("no es suyo: " + text, [s for s in steps(text) if s[0] in OURS], [])
# el modelo recibe la descripción de la herramienta aunque la regla no alcance
for text, tool in (("me gustaría algo como luciérnagas en los pozos", A), ("quiero un relieve con niebla", T), ("llévate este estilo a ArcGIS", E)):
    check("enrutador: " + text, tool in router.task_tools(text, CTX))
check("cada efecto tiene su nombre", {k for k, _ in symbology_rules.RECIPES} == set(symbology_rules._SAY))
for key, said in symbology_rules._SAY.items():
    layer = "Municipios" if key == "tanaka" else "Pozos"
    check("ida y vuelta " + key, [s[1]["recipe"] for s in steps("aplica el efecto %s a la capa «%s»" % (said, layer)) if s[0] == A], [key])
# el panel está traducido: sus pestañas se buscan por el título en el idioma en uso
from owen.core import symbology  # noqa: E402
for code in ("en", "pt", "fr"):
    with open(os.path.join(os.path.dirname(symbology.__file__), "..", "simbologia", "i18n", code + ".json"), encoding="utf-8") as fh:
        check("pestañas en " + code, sorted(set(symbology.TABS.values()) - set(json.load(fh))), [])
print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
