"""Buscador mundial (2.60.0): frases por el camino completo del chat, reconocimiento de servicios y cuentas, sin QGIS ni red."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctx_usuario_real import CTX2
from owen.core import guards, i18n, router, services, world_catalog as catalog, world_data as data
from owen.core.understand import answered_zone
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider

CTX = CTX2 + ("\n- Municipios de Tamaulipas [id=mun28] vector/MultiPolygon, SRC EPSG:6372, visible, 43 entidades, "
              "campos: CVEGEO:String, NOMGEO:String\n- zona de estudio [id=zona1] vector/Polygon, SRC EPSG:4326, visible, "
              "1 entidades, campos: fid:Integer64")
i18n._STATE["lang"] = "es"


class Modelo:
    label = "falso"

    def status(self):
        return True, "falso"

    def chat(self, messages, schema=None):
        return '{"action":"answer","message":"MODELO"}'


def ask(text, lang="es", history=()):
    p = HybridProvider(RulesProvider(), Modelo())
    p.reply_lang = lang
    return json.loads(p.chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + CTX}, *history,
                              {"role": "user", "content": text}]))


D, F, C, S, P, OSM = ("download_world_data", "find_data_sources", "compare_data_sources", "connect_data_service", "search_open_portal",
                      "download_osm")
X = "https://ejemplo.org/"
CASES = [
    # buscar y comparar
    ("es", "¿qué datos hay de población en Reynosa?", F, {"topic": "poblacion", "zone": "Reynosa"}),
    ("es", "¿Qué fuentes de datos existen sobre deforestación en Costa Rica?", F, {"topic": "bosque", "zone": "Costa Rica"}),
    ("es", "dónde puedo descargar datos de edificios de Bogotá", F, {"topic": "edificios", "zone": "Bogotá"}),
    ("es", "cuáles datos de clima existen para Guatemala en 2015", F, {"topic": "clima", "zone": "Guatemala", "year": 2015}),
    ("es", "busca datos de luz nocturna en esta vista", F, {"topic": "luz", "zone": "vista"}),
    ("es", "qué datos hay de clima en la zona de estudio", F, {"topic": "clima", "zone": "zona de estudio"}),
    ("es", "hay datos de suelos en México?", F, {"topic": "suelos", "zone": "México"}),
    ("en", "what data is there on population in Lima?", F, {"topic": "poblacion", "zone": "Lima"}),
    ("pt", "quais dados existem de desmatamento em Rondônia", F, {"topic": "bosque", "zone": "Rondônia"}),
    ("fr", "quelles données existent sur la population à Lyon", F, {"topic": "poblacion", "zone": "Lyon"}),
    ("es", "compara WorldPop con HRSL", C, {"sources": ["worldpop", "hrsl"]}),
    ("es", "puedo cruzar el censo con WorldPop?", C, {"sources": ["inegi_censo", "worldpop"]}),
    ("es", "busca fuentes", "ask", None),
    # bajar por nombre de lugar, vista, capa o coordenadas
    ("es", "descarga los edificios de Reynosa, Tamaulipas", D, {"source": "edificios", "zone": "Reynosa, Tamaulipas"}),
    ("es", "quiero los edificios de Cancún", D, {"source": "edificios", "zone": "Cancún"}),
    ("es", "necesito los hospitales de Monterrey, Nuevo León", D, {"source": "lugares", "category": "hospitales",
                                                                   "zone": "Monterrey, Nuevo León"}),
    ("es", "descarga las calles de Cali, Colombia", D, {"source": "calles", "zone": "Cali, Colombia"}),
    ("es", "descarga los edificios a 2 km de Reynosa", D, {"source": "edificios", "zone": "a 2 km de Reynosa"}),
    ("es", "descarga los edificios de overture de la zona de estudio", D, {"source": "edificios", "zone": "zona de estudio"}),
    ("es", "descarga las provincias de Costa Rica", D, {"source": "limites", "level": "estados", "zone": "Costa Rica"}),
    ("es", "descarga los barrios de Buenos Aires", D, {"source": "limites", "level": "colonias", "zone": "Buenos Aires"}),
    ("es", "cobertura del suelo de Reynosa en 2020", D, {"source": "cobertura", "zone": "Reynosa", "year": 2020}),
    ("es", "cuánto creció la mancha urbana de Mérida entre 2018 y 2024", D, {"source": "cobertura", "zone": "Mérida", "year": 2018,
                                                                               "year2": 2024}),
    ("es", "cambio de cobertura del suelo en la zona de estudio de 2018 a 2024", D, {"source": "cobertura", "zone": "zona de estudio",
                                                                                   "year": 2018, "year2": 2024}),
    ("es", "deforestación en Chiapas entre 2005 y 2020", D, {"source": "bosque", "zone": "Chiapas", "year": 2005, "year2": 2020}),
    ("es", "cuánto bosque perdió Palenque desde 2010", D, {"source": "bosque", "zone": "Palenque", "year": 2010}),
    ("es", "luz nocturna de Reynosa en junio de 2020", D, {"source": "luz_nocturna", "zone": "Reynosa", "year": 2020, "month": 6}),
    ("es", "agua superficial de la presa Falcón", D, {"source": "agua_superficial", "zone": "la presa Falcón"}),
    ("es", "cuánta gente vive a 5 km de 26.08, -98.28", D, {"source": "poblacion_malla", "zone": "26.08, -98.28, 5 km"}),
    ("es", "cuánta gente vive en la zona de estudio", D, {"source": "poblacion_malla", "zone": "zona de estudio"}),
    ("en", "download the buildings of San José, Costa Rica", D, {"source": "edificios", "zone": "San José, Costa Rica"}),
    ("en", "how many people live within 5 km of 26.08, -98.28", D, {"source": "poblacion_malla", "zone": "26.08, -98.28, 5 km"}),
    ("en", "forest loss in Chiapas between 2005 and 2020", D, {"source": "bosque", "zone": "Chiapas", "year": 2005, "year2": 2020}),
    ("en", "night lights of Reynosa in June 2020", D, {"source": "luz_nocturna", "zone": "Reynosa", "year": 2020, "month": 6}),
    ("pt", "baixe os prédios de Curitiba", D, {"source": "edificios", "zone": "Curitiba"}),
    ("fr", "télécharge les pharmacies de Lyon", D, {"source": "lugares", "category": "farmacias", "zone": "Lyon"}),
    ("es", "descarga la cobertura del suelo de 2019", "ask", None),
    ("es", "descarga las calles", "ask", None),
    # servicios
    ("es", "conecta %sgeoserver/wms" % X, S, {"url": X + "geoserver/wms"}),
    ("es", "agrega la capa ríos de %swfs?map=x" % X, S, {"url": X + "wfs?map=x", "layer": "ríos"}),
    ("es", X + "arcgis/rest/services", S, {"url": X + "arcgis/rest/services"}),
    ("en", "connect %swms" % X, S, {"url": X + "wms"}),
    ("es", "busca hospitales en HDX", P, {"text": "hospitales", "portal": "hdx"}),
    ("es", "busca ríos en datos.gob.mx", P, {"text": "ríos", "portal": "mexico"}),
    # lo de antes sigue igual
    ("es", "descarga las calles de la zona de estudio", OSM, None),
    ("es", "descarga las escuelas y hospitales de la zona de estudio", OSM, None),
    ("es", "descarga los municipios de Tamaulipas", "download_marco_geo", None),
    ("es", "descarga la cobertura del suelo WorldCover de la zona de estudio", "download_worldcover", None),
    ("es", "farmacias a 2 km de 26.08, -98.28", "find_nearby", None),
    ("es", "carga los caminos", "load_inegi_layers", None),
    ("es", "qué es la deforestación", "answer", None),
    ("es", "cuánta gente vive en Reynosa", "answer", None),
    ("es", "cuánto creció la población de Reynosa entre 2010 y 2020", "answer", None),
    ("es", "pinta de rojo los edificios de Reynosa", "answer", None),
    ("es", "qué datos hay en la capa zona de estudio", "answer", None),
    ("es", "qué opinas de https://qgis.org", "answer", None),
]
good = bad = 0


def check(name, value, extra=""):
    global good, bad
    good, bad = good + bool(value), bad + (not value)
    if not value:
        print("MAL", name, str(extra)[:400])


for lang, text, tool, args in CASES:
    r = ask(text, lang)
    got = r["steps"][0] if r.get("steps") else {"tool": r["action"], "args": None}
    check("%s | %s" % (lang, text), got["tool"] == tool and (args is None or got["args"] == args), got)

# conversación: contestar la zona, y seguir por el número de la lista
Q = "¿De qué zona? Escribe un lugar («Reynosa, Tamaulipas»), el nombre de una capa, «esta vista» o «26.08, -98.28, 5 km»."
for before, reply, tool, zone in (("descarga las calles", "Reynosa", D, "Reynosa"), ("descarga la luz nocturna", "esta vista", D, "vista"),
                                  ("descarga la luz nocturna", "a 5 km de Lima", D, "a 5 km de Lima"),
                                  ("descarga las calles", "de la zona de estudio", OSM, None),
                                  ("descarga las calles", "mejor descarga la carta F14B24", "download_inegi_charts", None)):
    r = ask(reply, history=[{"role": "user", "content": before},
                            {"role": "assistant", "content": json.dumps({"action": "ask", "message": Q})}])
    step = (r.get("steps") or [{}])[0]
    check("respuesta «%s»" % reply, step.get("tool") == tool and (not zone or step["args"].get("zone") == zone), r)
check("otra pregunta no se toma como zona", answered_zone("¿De qué estado?", "Colima") is None and answered_zone(Q, "cancela") is None)
catalog.listing("poblacion", "Reynosa", catalog.find("poblacion", "MX"))
ids = catalog.LAST["ids"]
r = ask("descarga la %d" % (ids.index("hrsl") + 1))
check("descarga la N: usa la zona de la búsqueda", r["steps"][0]["args"] == {"source": "poblacion_malla", "zone": "Reynosa"}, r)
check("compara la 1 y la 2", ask("compara la 1 y la 2")["steps"][0]["args"] == {"sources": ["1", "2"]})
check("fuente sin descarga: da su página", "worldpop.org" in ask("descarga la %d" % (ids.index("worldpop") + 1))["message"])
services.remember("wms", X, [{"id": "a", "title": "A"}, {"id": "b", "title": "B"}])
check("abre la 2: la lista más reciente manda", ask("abre la 2")["steps"][0] == {"tool": S, "args": {"layer": "2"}})
check("número que no existe", ask("abre la 7")["action"] == "answer")

# el catálogo
for e in catalog.catalog():
    ok = (e["kind"] in catalog.KINDS and e["access"] in catalog.ACCESS and e["url"].startswith(("https://", "http://")) and e["note"] and e["license"]
          and set(e["topics"]) <= set(catalog.TOPICS) and not (e.get("source") and e["source"] not in {**data.VECTORS, **data.RASTERS}))
    check("ficha de %s" % e["id"], ok, e)
check("cada descarga tiene ficha y crédito", all(catalog.entry(k) or k == "uso_suelo" for k in {**data.VECTORS, **data.RASTERS})
      and set(data.CREDITS) == {**data.VECTORS, **data.RASTERS}.keys())
check("cada tema tiene una fuente mundial", all(any(not e["cover"] for e, _f in catalog.find(t, "KE")) for t in catalog.TOPICS),
      [t for t in catalog.TOPICS if not any(not e["cover"] for e, _f in catalog.find(t, "KE"))])
check("INEGI no se ofrece fuera de México", all("INEGI" not in e["name"] for t in catalog.TOPICS for e, _f in catalog.find(t, "PE")))
w = " ".join(catalog.warnings(catalog.entry("lulc_anual"), catalog.entry("worldcover")))
check("aviso: dos clasificaciones distintas", "no sirven juntas para medir cambios" in w, w)
w = " ".join(catalog.warnings(catalog.entry("worldclim"), catalog.entry("lulc_anual")))
check("aviso: fechas y tamaños", "no coinciden" in w and "mucho más detallada" in w and "comercial" in w, w)
for code in ("en", "pt", "fr"):
    table = i18n.catalog(code)
    missing = [e[k] for e in catalog.catalog() for k in ("name", "what", "note", "detail", "license") 
               if e[k] not in table and not e[k].startswith("CC ")]
    check("traducción %s completa" % code, not missing, missing[:5])

# cuentas
check("cuadrantes de 10°", data.quads((-98.4, 25.9, -98.1, 26.2)) == [("30N", "100W")] and len(data.quads((-101, 19, -99, 21))) == 4)
check("zonas UTM", data.grid_zones((-98.4, 25.9, -98.1, 26.2)) == ["14R"] and data.grid_zones((-96.1, 23.9, -95.9, 24.1)) ==
      ["14Q", "14R", "15Q", "15R"], data.grid_zones((-96.1, 23.9, -95.9, 24.1)))
check("cambio entre clases", [data.change_code(*p) for p in ((5, 7), (2, 5), (5, 2), (5, 11), (7, 7), (10, 7), (0, 7))] == [1, 2, 3, 4, 0, 0, 0])
check("«park» no es «parking»", data.is_place("parques", "park") and not data.is_place("parques", "parking"))
listing = "".join("<Prefix>composites/npp_%d_ops/</Prefix>" % m for m in (202405, 202406, 202506))
files = "<Key>composites/npp_202406_ops/x_vcmcfg_avg_rade9.tif</Key><Key>composites/npp_202406_ops/x_slexcl_avg_rade9.tif</Key>"
when, url = data.light_url(2024, None, lambda u: files if "202406" in u else listing)
check("luz: sin mes usa el mismo mes que el último", when == "2024-06" and "slexcl" in url, (when, url))
try:
    data.light_url(1990, None, lambda u: listing)
    check("luz: año sin datos", False)
except ValueError as exc:
    check("luz: año sin datos", "2024" in str(exc), exc)

# servicios
def kinds(u):
    return [k for k, _a in services.candidates(u)]


check("por la dirección", kinds(X + "arcgis/rest/services/A/MapServer") == ["arcgis"] and kinds(X + "wfs?service=WFS&request=GetCapabilities") == ["wfs"]
      and kinds(X + "{z}/{x}/{y}.png") == ["xyz"] and kinds(X + "a.geojson?x=1") == ["file"] and kinds(X + "dataset/rios")[0] == "ckan")
address = services.candidates(X + "map?map=/a/b.map&LAYERS=rios&BBOX=1,2,3,4")[0][1]
check("conserva los parámetros propios y quita los de la petición", "map=%2Fa%2Fb.map" in address and "BBOX" not in address and "LAYERS" not in address, address)
check("la capa que venía en la dirección", services.asked_layer(X + "wms?LAYERS=rios") == "rios")
check("raíz de un portal", services.ckan_root(X + "datos/dataset/rios?x=1") == X + "datos/" and services.ckan_root("https://a.org") == "https://a.org/")
rows = [{"id": "ns:rios", "title": "Ríos"}, {"id": "ns:lagos", "title": "Lagos"}, {"id": "ns:rios2", "title": "Ríos temporales"}]
check("elegir capa", services.choose(rows, "2")[0]["id"] == "ns:lagos" and services.choose(rows, "rios")[0]["id"] == "ns:rios"
      and len(services.choose(rows, "río")) == 2 and services.choose(rows, "mar") == [])
for u in ("ftp://a.org/x", "https://u:p@a.org/wms", "file:///etc/passwd", "a.org/wms"):
    try:
        services.check(u)
        check("rechaza " + u, False)
    except services.ServiceError:
        check("rechaza", True)

# el modelo
known = {t for t in router.CATEGORIES["mundo"]}
check("el enrutador detalla las herramientas nuevas", known <= set(router.select_tools("qué fuentes de datos hay de población en Lima", known | set(
    router.CATEGORIES["base"]))[0]))
check("un paso posterior puede usar la capa conectada", guards._BRINGS.match(S) and guards._BRINGS.match(D))
print("%d / %d" % (good, good + bad))
sys.exit(bool(bad))
