"""Pruebas sin Internet del descargador de INEGI y de sus reglas (PYTHONPATH=. python3 pruebas/inegi_t.py)."""
import io, json, os, sys, tempfile, types, zipfile

sys.modules.setdefault("qgis", types.ModuleType("qgis"))
from owen.core import inegi  # noqa: E402

ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("OK  " if cond else "FALLA ") + name)


check("clave válida", inegi.valid_code(" h13a11 ") == "H13A11" and inegi.valid_code("H13 A11") == "H13A11")
check("fila 9 no existe", inegi.valid_code("H13A91") is None and inegi.valid_code("Z13A11") is None)
check("claves en texto", inegi.codes_in("descarga h13a11, G14C15 y h13a11") == ["H13A11", "G14C15"])
check("título ampliado", inegi.title_codes("Información Topográfica H13A21-11 Guadalupe") == ["H13A21", "H13A11"])
check("título con letra", inegi.title_codes("Carta E13B88-D18 Playa Azul") == ["E13B88", "E13D18"])
check("título doble", inegi.title_codes("H12A13-I12C83 El Papalote") == ["H12A13", "I12C83"])

ROWS = [
    {"TITULO": "Información Topográfica H13A21-11 Guadalupe Victoria escala 1:50 000", "CVE_UNICA": "889463868545",
     "EDICION": "2023", "FECHA_PUBLICACION": "2023-07-31T00:00:00"},
    {"TITULO": "Conjunto de Datos Vectoriales de Información Topográfica H13A11 (Guadalupe Victoria) Escala 1:50 000, 2021",
     "CVE_UNICA": "889463855897", "EDICION": "2021", "FECHA_PUBLICACION": "2022-03-25T00:00:00"},
    {"TITULO": "Conjunto de datos vectoriales de información topográfica H13A11 Guadalupe Victoria escala 1:50 000 serie III",
     "CVE_UNICA": "889463492887", "EDICION": "2017", "FECHA_PUBLICACION": "2021-03-23T00:00:00"},
    {"TITULO": "Modelo digital de elevación tipo terreno H13A11e3", "CVE_UNICA": "1", "EDICION": "2017"},
    {"TITULO": "Datos Vectoriales para la generación de Espaciomapas escala 1:20 000 H13A11d", "CVE_UNICA": "2",
     "EDICION": "2017"},
]
FICHAS = {
    "889463868545": {"clave_carta": "H13A21, H13A11", "edicion": "2023", "titulo": "Información Topográfica H13A21-11",
                     "formatos": [{"extension": "GIF", "url": {"valor": "/x_g.zip"}}]},
    "889463855897": {"clave_carta": "H13A11", "edicion": "2021", "datum": "ITRF08",
                     "titulo": "Conjunto de Datos Vectoriales H13A11 (Guadalupe Victoria) 2021<img src='x'>",
                     "formatos": [{"extension": "SHP", "peso": 4.85, "url": {"valor":
                         "/contenidos/productos/prod_serv/contenidos/espanol/bvinegi/productos/geografia/"
                         "imagen_cartografica/1_50_000/889463855897_s.zip"}}]},
}
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    for ext in ("shp", "shx", "dbf", "prj"):
        z.writestr("conjunto_de_datos/curva_nivel_l." + ext, "x")
    z.writestr("metadatos/h13a11.xml", "<x/>")
ZIP = buf.getvalue()


def opener(url, data):
    if url == inegi.SEARCH_API:
        return [r for r in ROWS if data["busqueda"] in inegi.title_codes(r["TITULO"]) or "H13A11" in r["TITULO"]]
    if "ficha/datos" in url:
        upc = url.split("upc=")[1].split("&")[0]
        return {"success": True, "info": {"generales": FICHAS.get(upc, {"formatos": []})}}
    if url.endswith(".zip"):
        return ZIP
    raise AssertionError(url)


c = inegi.candidates("H13A11", ROWS)
check("candidatos: sin DEM ni espaciomapas, del más nuevo", [x["upc"] for x in c] ==
      ["889463868545", "889463855897", "889463492887"])
info = inegi.find_chart("h13a11", opener)
check("elige el SHP más reciente (2021, no la imagen 2023)", info["upc"] == "889463855897" and info["edition"] == "2021")
check("liga completa", info["download_url"].startswith("https://www.inegi.org.mx/contenidos/productos/prod_serv/"))
check("título sin html", "<img" not in info["title"])
try:
    inegi.find_chart("H13A1", opener)
    check("clave mala avisa", False)
except inegi.InegiError as e:
    check("clave mala avisa", "no parece" in str(e))
try:
    inegi.find_chart("A01A11", opener)
    check("sin cartas avisa", False)
except inegi.InegiError as e:
    check("sin cartas avisa", "no tiene" in str(e))

root = tempfile.mkdtemp()
out = inegi.download_chart(info, root, opener=opener)
check("carpeta con la clave", os.path.basename(out["folder"]) == "H13A11" and not out["already"])
check("descomprimida", os.path.isfile(os.path.join(root, "H13A11", "conjunto_de_datos", "curva_nivel_l.shp")))
check("sin zip temporal", not [f for f in os.listdir(root) if f.endswith(".part")])
txt = open(os.path.join(out["folder"], inegi.README), encoding="utf-8").read()
check("leeme con ligas", "ficha.html?upc=889463855897" in txt and "UPC: 889463855897" in txt and "curva_nivel_l.shp" in txt)
again = inegi.download_chart(info, root, opener=opener)
check("no repite la misma descarga", again["already"] and again["folder"] == out["folder"])
other = dict(info, upc="999")
third = inegi.download_chart(other, root, opener=opener)
check("otra edición va a «H13A11 (2)»", os.path.basename(third["folder"]) == "H13A11 (2)")
s = inegi.summary([dict(info, **out)], [("G14C15", "INEGI no tiene la carta G14C15 en SHP.")], root)
check("resumen", "H13A11" in s and "Ficha:" in s and "Descarga:" in s and "✗ **G14C15**" in s)

bad = io.BytesIO()
with zipfile.ZipFile(bad, "w") as z:
    z.writestr("../fuera.txt", "x")
try:
    inegi._safe_extract(zipfile.ZipFile(io.BytesIO(bad.getvalue())), os.path.join(root, "z"))
    check("zip con ruta rara", False)
except inegi.InegiError:
    check("zip con ruta rara", True)

# reglas (4 idiomas)
from owen.core.text import normalize  # noqa: E402
from owen.providers.source_rules import download_intent  # noqa: E402
CASES = [
    ("descarga las cartas H13A11 y G14C15", ["H13A11", "G14C15"]),
    ("bájame la carta h13a11 de inegi", ["H13A11"]),
    ("Owen, descarga de INEGI la carta E14C21", ["E14C21"]),
    ("download charts H13A11 and G14C15", ["H13A11", "G14C15"]),
    ("baixe a carta H13A11 do INEGI", ["H13A11"]),
    ("télécharge la carte H13A11", ["H13A11"]),
    ("descarga h13a11", ["H13A11"]),
]
for text, codes in CASES:
    r = download_intent(text, normalize(text))
    step = r and r[1]["steps"][0]
    check("regla: " + text, bool(step) and step["tool"] == "download_inegi_charts" and step["args"].get("codes") == codes)
r = download_intent("descarga las cartas seleccionadas", normalize("descarga las cartas seleccionadas"))
check("regla: seleccionadas", r and r[1]["steps"][0]["args"] == {"layer": "capa activa"})
for text in ("pinta la capa de rojo", "descarga el proyecto", "haz un buffer de 100 m", "get the layer list",
             "carga las curvas", "agrega una capa de puntos"):
    check("no aplica: " + text, download_intent(text, normalize(text)) is None)

# cargar lo ya descargado
CTX = "SRC del mapa: EPSG:6372\nCartas de INEGI descargadas (usa load_inegi_layers para cargar sus capas): H13A11, I12C83"
LOADS = [
    ("agrega todas las curvas de nivel de todas las cartas", "curvas de nivel", None),
    ("carga los ríos y caminos de H13A11 y I12C83", "caminos, corrientes de agua", ["H13A11", "I12C83"]),
    ("carga las curvas de nivel", "curvas de nivel", None),
    ("pon las localidades de la carta H13A11", "localidades", ["H13A11"]),
]
for text, what, codes in LOADS:
    r = download_intent(text, normalize(text), CTX)
    step = r and r[1]["steps"][0]
    check("cargar: " + text, bool(step) and step["tool"] == "load_inegi_layers" and step["args"]["what"] == what
          and step["args"].get("codes") == codes)
r = download_intent("¿qué cartas tengo descargadas?", normalize("¿qué cartas tengo descargadas?"))
check("lista", r and r[1]["steps"][0]["tool"] == "list_inegi_downloads")
CTX2 = CTX + "\n- curvas [id=c1] vector/LineString, campos: alt:Real"
check("«carga las curvas» con una capa «curvas» en el proyecto no es INEGI",
      download_intent("muestra las curvas", normalize("muestra las curvas"), CTX2) is None)

# temas y capas
check("temas", inegi.themes_in("los ríos y las curvas de nivel") == ["curva_nivel", "corriente_ag"] or
      set(inegi.themes_in("los ríos y las curvas de nivel")) == {"curva_nivel", "corriente_ag"})
root2 = tempfile.mkdtemp()
for code, layers in (("H13A11", ["curva_nivel_l", "corriente_ag_l", "localidad_p", "localidad_a"]),
                     ("I12C83", ["curva_nivel_l", "zona_a", "rasgo_raro_p"])):
    d = os.path.join(root2, code, "conjunto_de_datos")
    os.makedirs(d)
    for l in layers:
        open(os.path.join(d, l + ".shp"), "w").close()
    open(os.path.join(root2, code, inegi.README), "w").close()
os.makedirs(os.path.join(root2, "otra_cosa"))
charts = inegi.downloaded(root2)
check("descargadas", [c["code"] for c in charts] == ["H13A11", "I12C83"])
found, missing, _w = inegi.layers_for(charts, "curvas de nivel")
check("curvas de todas", sorted(f["code"] for f in found) == ["H13A11", "I12C83"] and not missing)
check("nombre con la carta", inegi.layer_name(found[0], found) in ("Curvas de nivel H13A11", "Curvas de nivel I12C83"))
found, missing, _w = inegi.layers_for(charts, "localidades")
check("sin el tema avisa", missing == ["I12C83"] and len(found) == 2)
check("puntos y áreas se distinguen", sorted(inegi.layer_name(f, found) for f in found) ==
      ["Localidades (puntos) H13A11", "Localidades (áreas) H13A11"] or
      sorted(inegi.layer_name(f, found) for f in found) == sorted(["Localidades (puntos) H13A11",
                                                                   "Localidades (áreas) H13A11"]))
found, _m, _w = inegi.layers_for(charts, "ríos", ["I12C83"])
check("sólo de una carta", found == [])
found, _m, _w = inegi.layers_for(charts, "dunas")
check("zona arenosa", [f["code"] for f in found] == ["I12C83"])
found, _m, _w = inegi.layers_for(charts, "rasgo raro")
check("tema desconocido por su archivo", [inegi.layer_name(f, found) for f in found] == ["Rasgo raro I12C83"])
# carpeta renombrada y movida a una subcarpeta: se reconoce por su LEEME
ren = os.path.join(root2, "Proyecto Chihuahua", "H13A12 copia")
os.makedirs(os.path.join(ren, "conjunto_de_datos"))
open(os.path.join(ren, "conjunto_de_datos", "curva_nivel_l.shp"), "w").close()
with open(os.path.join(ren, inegi.README), "w", encoding="utf-8") as fh:
    fh.write("Carta H13A12 — descargada por Owen (complemento de QGIS)\n")
check("subcarpeta y nombre cambiado", [c["code"] for c in inegi.downloaded(root2)] == ["H13A11", "H13A12", "I12C83"])
import shutil  # noqa: E402
shutil.rmtree(os.path.join(root2, "I12C83"))
check("carpeta borrada ya no cuenta", [c["code"] for c in inegi.downloaded(root2)] == ["H13A11", "H13A12"])
charts = inegi.downloaded(root2)
check("línea de contexto", "H13A11, H13A12; la más reciente: H13A1" in inegi.context_line(charts))
# serie III (2018): archivos con «50» («curva_nivel50_l»), como la F14B24 que bajó el usuario
_names = ("acueducto50_l area_cultiv50_a bordo50_l calle50_l camino50_l carretera50_l cementerio50_p corriente_ag50_l "
          "corriente_de50_p cuerpo_agua50_a curva_nivel50_l edificacion50_p ins_comunica50_p lindero50_l linea_trans50_l "
          "localidad50_a localidad50_p pista_aviac50_l pozo_explot50_p punto_acota50_p referencia50_p tanque_agua50_p "
          "terreno_suj50_a vegeta_dens50_a zona50_a").split()
_f14 = {"code": "F14B24", "shapefiles": ["D:/F14B24/conjunto_de_datos/%s.shp" % n for n in _names]}


def _got(what):
    f, miss, _w = inegi.layers_for([_f14], what)
    return [inegi.layer_name(i, f) for i in f], miss


check("serie III: curvas de nivel de F14B24", _got("curvas de nivel") == (["Curvas de nivel F14B24"], []))
check("serie III: «carreteras» sólo carreteras", _got("carreteras") == (["Carreteras F14B24"], []))
check("serie III: «calles» sólo calles", _got("calles") == (["Calles F14B24"], []))
check("serie III: vialidades = calles y carreteras", sorted(_got("vialidades")[0]) == ["Calles F14B24", "Carreteras F14B24"])
check("serie III: puntos acotados, vegetación, cultivos y pozos",
      [_got(w)[0] for w in ("puntos acotados", "vegetacion", "cultivos", "pozos")] ==
      [["Puntos acotados F14B24"], ["Vegetación densa F14B24"], ["Áreas de cultivo F14B24"], ["Pozos F14B24"]])
check("serie III: localidades en áreas y puntos", sorted(_got("localidades")[0]) ==
      ["Localidades (puntos) F14B24", "Localidades (áreas) F14B24"] or sorted(_got("localidades")[0]) ==
      sorted(["Localidades (áreas) F14B24", "Localidades (puntos) F14B24"]))
check("serie III: todas las capas tienen nombre", all(n and "50" not in n for n in _got("todas las capas")[0]))
check("la más reciente en el contexto", "la más reciente: F14B24" in inegi.context_line(
    [{"code": "H13A11", "time": 10}, {"code": "F14B24", "time": 20}]))
print("%d/%d" % (ok, ok + fail))
