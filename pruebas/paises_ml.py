# Cartografía de otros países (core/countries.py): núcleo sin Internet (red simulada) y reglas en es/en/pt/fr.
import sys; import os as _o; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
import json
from bateria import CTX
from owen.core import countries as C, understand
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish

ok = fail = 0


def check(name, cond):
    global ok, fail
    ok += bool(cond); fail += not cond
    print("OK" if cond else "XX", name)


# núcleo
check("Brasil: folha SA-23-Y-D-II = índice oficial del IBGE (Zé Doca)", C.brazil_bbox("SA-23-Y-D-II") ==
      [-46.0, -3.5, -45.5, -3.0])
check("Brasil: SF-23-Y-C (1:250 000)", C.brazil_bbox("SF-23-Y-C") == [-48.0, -24.0, -46.5, -23.0])
check("Brasil: hemisferio norte NA-20-X-A", C.brazil_bbox("NA-20-X-A") == [-63.0, 3.0, -61.5, 4.0])
check("Brasil: 1:50 000 y 1:25 000", C.brazil_bbox("SF-23-Y-C-IV-1") == [-48.0, -23.75, -47.75, -23.5] and
      C.brazil_bbox("SF-23-Y-C-IV-1-NO") == [-48.0, -23.625, -47.875, -23.5])
check("Brasil: escala por la clave", [C.brazil_scale(c) for c in ("SF-23-Y-C", "SF-23-Y-C-IV", "SF-23-Y-C-IV-1")]
      == ["1:250 000", "1:100 000", "1:50 000"])
check("claves por país", C.codes_in("br", "folha SF-23-Y-C-IV e SF 23 Y C") == ["SF-23-Y-C-IV", "SF-23-Y-C"] and
      C.codes_in("pe", "hoja 24-k y 9g") == ["24-k", "9-g"] and C.codes_in("ar", "3560-34-3 y 3972-34") ==
      ["3560-34-3", "3972-34"] and C.codes_in("co", "la plancha 245 y 246") == ["245", "246"])
check("Colombia necesita «plancha»", C.codes_in("co", "descarga 245") == [])
check("Brasil 1:1 000 000 no", C.codes_in("br", "SF-23") == [])
check("país", [C.country_in(t) for t in ("hoja de Perú", "do IBGE", "Colombia", "IGN Argentina", "México")] ==
      ["pe", "br", "co", "ar", None])
check("temas", C.themes_in("ríos y vías férreas") == ["rios", "ferro"] and
      C.themes_in("curvas de nivel y carreteras") == ["curvas", "vias"])

# red simulada: hoja de Perú y paginación de ArcGIS
calls = []


def fake(url):
    calls.append(url)
    if "CEMPALME" in url:
        return json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {
            "NOMBRE": "MATUCANA", "CODIGO": "24-k"}, "geometry": {"type": "Polygon", "coordinates": [
                [[-76.5, -12], [-76, -12], [-76, -11.5], [-76.5, -11.5], [-76.5, -12]]]}}]}).encode()
    off = int(url.split("resultOffset=")[1].split("&")[0]) if "resultOffset=" in url else 0
    n = C.PAGE if off == 0 else 7
    return json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"i": off + k}, "geometry": {"type": "Point", "coordinates": [-76.2, -11.7]}}
        for k in range(n)]}).encode()


s = C.find_sheet("pe", "24-k", opener=fake)
check("Perú: hoja del índice", s["title"] == "Hoja 24-k MATUCANA" and s["bbox"] == [-76.5, -12, -76, -11.5])
got = C.fetch_layer(C.COUNTRIES["pe"]["themes"]["cotas"][0], s["bbox"], opener=fake)
check("ArcGIS: paginación", len(got["features"]) == C.PAGE + 7)
# si el servidor falla con la hoja entera, se parte en 4 y no se repiten entidades
tries = {"n": 0}


def heavy(url):
    tries["n"] += 1
    box = [float(v) for v in urllib.parse.unquote(url.split("geometry=")[1].split("&")[0]).split(",")]
    if box[2] - box[0] > 0.3:
        raise IOError("500")
    return json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"OBJECTID": 1}, "geometry": {"type": "Point", "coordinates": [0, 0]}},
        {"type": "Feature", "properties": {"OBJECTID": int(box[0] * 100)}, "geometry": {"type": "Point",
                                                                                      "coordinates": [0, 0]}}]}).encode()


import urllib.parse
C.time.sleep = lambda s: None           # sin esperas entre reintentos en la prueba
got = C.fetch_layer(("arcgis", "https://x/0"), [-76.5, -12, -76, -11.5], opener=heavy)
check("hoja pesada: se parte en 4 y sin repetidos", len(got["features"]) == 3)
# un tema que nunca responde se corta al acabarse su tiempo (no se queda colgado)
import time as _t
t0 = _t.time()
try:
    C.fetch_layer(("arcgis", "https://x/1"), [-76.5, -12, -76, -11.5], opener=lambda u: (_ for _ in ()).throw(
        IOError("timed out")), budget=_t.time() - 1)
    stopped = False
except C.CountryError:
    stopped = True
check("tema sin respuesta: se corta por tiempo", stopped and _t.time() - t0 < 2)
check("Brasil: la hoja no consulta el servidor", C.find_sheet("br", "SF-23-Y-C-IV", opener=lambda u: 1 / 0)["bbox"]
      == [-48.0, -24.0, -47.5, -23.5])

# reglas
CTXP = CTX + "\nHojas descargadas de otros países (usa load_country_layers): Perú 24-k, Brasil SF-23-Y-C-IV; " \
             "la más reciente: Perú 24-k"
D, L, LS = "download_country_sheets", "load_country_layers", "list_country_downloads"
CASES = [
    ("es", "descarga la hoja 24-k de Perú", [(D, {"country": "Perú", "codes": ["24-k"]})]),
    ("es", "descarga la plancha 245 de Colombia", [(D, {"country": "Colombia", "codes": ["245"]})]),
    ("es", "bájame la folha SF-23-Y-C-IV del IBGE", [(D, {"country": "Brasil", "codes": ["SF-23-Y-C-IV"]})]),
    ("es", "descarga la carta 3560-34-3 de Argentina y cárgame los ríos",
     [(D, {"country": "Argentina", "codes": ["3560-34-3"]}), (L, {"what": "ríos", "codes": ["3560-34-3"]})]),
    ("es", "carga las curvas de nivel de la última hoja", [(L, {"what": "curvas de nivel", "codes": ["24-k"]})]),
    ("es", "agrega los ríos de la hoja de Perú", [(L, {"what": "ríos", "country": "Perú"})]),
    ("es", "carga las vías de la folha SF-23-Y-C-IV", [(L, {"what": "vías", "codes": ["SF-23-Y-C-IV"]})]),
    ("es", "carga los ríos de todas las hojas de Perú", [(L, {"what": "ríos", "country": "Perú", "all": True})]),
    ("es", "¿qué hojas de Perú tengo descargadas?", [(LS, {"country": "Perú"})]),
    ("es", "descarga las localidades y la vegetación de la hoja 24-k de Perú",
     [(D, {"country": "Perú", "codes": ["24-k"], "themes": "localidades, vegetación"})]),
    ("en", "download the rivers of sheet 24-k from Peru", [(D, {"country": "Perú", "codes": ["24-k"], "themes": "ríos"})]),
    ("en", "download sheet 24-k from Peru", [(D, {"country": "Perú", "codes": ["24-k"]})]),
    ("pt", "baixe a folha SF-23-Y-C-IV do Brasil", [(D, {"country": "Brasil", "codes": ["SF-23-Y-C-IV"]})]),
    ("fr", "télécharge la feuille 24-k du Pérou", [(D, {"country": "Perú", "codes": ["24-k"]})]),
]
for lang, t, want in CASES:
    sp = (understand.clean_keep(t, []) or t) if lang == "es" else to_spanish(t, lang, CTXP)
    r = parse_intent(sp or t, CTXP)
    steps = (r[1] or {}).get("steps", []) if r and r[0] in ("plan", "workflow") else []
    got = [(x["tool"], x["args"]) for x in steps]
    check("%s | %s -> %s" % (lang, t, got if got else str(r)[:100]), got == want)
# índices de hojas
X = "show_country_index"
CTXI = "Capa activa: Índice de hojas — Perú 1:100 000 [id=x]"
for lang, t, ctx, want in [
        ("es", "muestra el índice de hojas de Perú", "", [(X, {"country": "Perú"})]),
        ("es", "pon el índice de cartas 1:50 000 de Argentina", "", [(X, {"country": "Argentina", "scale": "1:50 000"})]),
        ("es", "quiero ver las planchas de Colombia en un índice", "", [(X, {"country": "Colombia"})]),
        ("es", "descarga las hojas seleccionadas", CTXI, [(D, {"country": "Perú"})]),
        ("es", "descarga las folhas seleccionadas de Brasil", "", [(D, {"country": "Brasil"})]),
        ("en", "show the sheet index of Peru", "", [(X, {"country": "Perú"})]),
        ("es", "actualiza el índice de planchas de Colombia", "", [(X, {"country": "Colombia", "refresh": True})]),
        ("en", "update the sheet index of Peru", "", [(X, {"country": "Perú", "refresh": True})]),
        ("pt", "mostre o índice de folhas do Brasil", "", [(X, {"country": "Brasil"})]),
        ("fr", "affiche le tableau d'assemblage du Pérou", "", [(X, {"country": "Perú"})]),
        ("en", "download the selected sheets of Peru", "", [(D, {"country": "Perú"})]),
        ("es", "descarga los ríos de las hojas seleccionadas", CTXI, [(D, {"country": "Perú", "themes": "ríos"})])]:
    sp = (understand.clean_keep(t, []) or t) if lang == "es" else to_spanish(t, lang, ctx)
    r = parse_intent(sp or t, ctx)
    steps = (r[1] or {}).get("steps", []) if r and r[0] in ("plan", "workflow") else []
    got = [(x["tool"], x["args"]) for x in steps]
    check("índice %s | %s -> %s" % (lang, t, got if got else str(r)[:100]), got == want)
r = parse_intent("descarga las cartas seleccionadas", "")
check("sin índice activo sigue siendo INEGI", not r or "country" not in str(r))
r = parse_intent("muestra el índice de cartas de INEGI", "")
check("índice de INEGI sigue igual", bool(r) and "show_inegi_index" in str(r))
check("Brasil: 563 folhas 1:250 000 en el índice", len(C.fetch_index("br")) == 563)
check("escala del índice de Argentina", C.scale_in("ar", "carta 1:500.000") == "1:500 000" and
      C.scale_in("ar", "50 mil") == "1:50 000" and C.scale_in("pe", "1:50 000") is None)
def _idx_opener(url):
    feats = [{"type": "Feature", "properties": {"CODIGO": "24-k", "NOMBRE": "MATUCANA"},
              "geometry": {"type": "Polygon", "coordinates": [[[-76.5, -12], [-76, -12], [-76, -11.5], [-76.5, -12]]]}},
             {"type": "Feature", "properties": {"CODIGO": "24-k", "NOMBRE": "MATUCANA"},
              "geometry": {"type": "Polygon", "coordinates": [[[-76.5, -12], [-76, -12], [-76, -11.5], [-76.5, -12]]]}},
             {"type": "Feature", "properties": {"CODIGO": "25-k", "NOMBRE": "LIMA"},
              "geometry": {"type": "Polygon", "coordinates": [[[-76.5, -12.5], [-76, -12.5], [-76, -12], [-76.5, -12.5]]]}}]
    return json.dumps({"type": "FeatureCollection", "features": feats}).encode()
import tempfile as _tf
_tmp = _tf.mkdtemp()
items = C.load_index(_tmp, "pe", refresh=True, opener=_idx_opener)
again = C._read_items(C.index_cache(_tmp, "pe", "1:100 000"), "1:100 000")[1]
check("índice de Perú desde el servidor: claves sin repetir, nombre y guardado",
      [i["code"] for i in items] == ["24-k", "25-k"] and items[0]["name"] == "MATUCANA" and
      [i["code"] for i in again] == ["24-k", "25-k"])
_no = lambda u: (_ for _ in ()).throw(AssertionError("no debe pedir"))  # noqa: E731
_n = {k: len(C.load_index(_tmp, k[0], k[1], opener=_no)) for k in
      [("co", None), ("pe", None), ("ar", "1:100 000"), ("ar", "1:50 000"), ("ar", "1:500 000"), ("br", None)]}
check("índices completos dentro del complemento, sin red: %s" % _n,
      _n == {("co", None): 799, ("pe", None): 500, ("ar", "1:100 000"): 1898, ("ar", "1:50 000"): 7192,
             ("ar", "1:500 000"): 81, ("br", None): 563})
def _co_opener(url):
    if "MapServer/2/" in url:
        raise C.CountryError("timeout")
    n = url.split("MapServer/")[1].split("/")[0]
    x = {"0": -81.5, "1": -79.5, "2": -77.5, "3": -74.5, "4": -71.5, "5": -68.5}[n]
    sq = [[[x, 4], [x + 0.5, 4], [x + 0.5, 4.4], [x, 4.4], [x, 4]]]
    f = [{"type": "Feature", "properties": {"PLANCHA": int(n) * 10 + 1}, "geometry": {"type": "Polygon", "coordinates": sq}},
         {"type": "Feature", "properties": {"PLANCHA": 245}, "geometry": {"type": "Polygon", "coordinates": sq}}]
    return json.dumps({"type": "FeatureCollection", "features": f}).encode()
try:
    C.load_index(_tmp, "co", refresh=True, opener=_co_opener)
    complete = False
except C.PartialIndex as e:
    complete = e.missing == 1 and e.total == 6 and sorted(i["code"] for i in e.items) == ["1", "11", "245", "31", "41", "51"] \
        and not _o.path.exists(C.index_cache(_tmp, "co", "1:100 000"))
check("Colombia: junta los 6 orígenes, sin repetir, y si falta uno no lo guarda", complete)
_g = {"type": "Polygon", "coordinates": [[[-72.9778, 11.4638], [-72.5177, 11.4659], [-72.5197, 11.8253],
                                          [-72.9764, 11.8274], [-72.9778, 11.4638]]]}
_c = C.clip_to_band(_g, (-75.5775, -72.5775))
check("Colombia: la plancha del borde se recorta a la franja de su origen",
      max(p[0] for p in _c["coordinates"][0]) == -72.5775 and C.clip_to_band(_g, (-70, -69)) is None)

for t, tool in (("descarga la carta F14B24", "download_inegi_charts"), ("carga las curvas de nivel de F14B24",
                                                                         "load_inegi_layers"),
                ("descarga la carta geológica G14-C67", "download_sgm_charts")):
    r = parse_intent(t, CTXP)
    steps = (r[1] or {}).get("steps", []) if r and r[0] in ("plan", "workflow") else []
    check("sigue siendo México: %s" % t, bool(steps) and steps[0]["tool"] == tool)
from tempfile import TemporaryDirectory
from owen.core import toolset
with TemporaryDirectory() as root:
    sheet = dict(code="3345-I", name="Ensayo", scale="1:50 000", geometry=C._rect([-84.1,9.925,-84.09,9.935]))
    C.save_index(C.index_cache(root, "cr", sheet["scale"]), [sheet])
    check("Costa Rica lee la guía local", C.find_sheet("cr", "3345 I", root=root)["name"] == "Ensayo")
check("Costa Rica en chat", parse_intent("descarga la hoja 3345-I de Costa Rica", CTX)[1]["steps"][0]["args"]
      == {"country":"Costa Rica", "codes":["3345-I"]})
check("Costa Rica en API 2", toolset.to_general("download_country_sheets", dict(country="Costa Rica",
      codes=["3345-I"]))[1]["source"] == "costa_rica")
check("Costa Rica con dos temas", set(C.COUNTRIES["cr"]["themes"]) == {"curvas","rios"})
def ign(url):
    assert url == "https://ign.gob.gt/geo-indice/topograficas-50k.json"
    features = [dict(properties={"n": "2059-I", "t": "Ciudad de Guatemala"},
                     geometry=C._rect([-90.75,14.5,-90.5,14.66667])), dict(properties={"n": ""})]
    return json.dumps(dict(features=features)).encode()


with TemporaryDirectory() as root:
    grid = C.load_index(root, "gt", opener=ign)
    check("IGN sin celdas vecinas vacías", len(grid)==1 and grid[0]["code"]=="2059-I")
    check("Guatemala usa caché", C.find_sheet("gt", "2059-I", root=root)["name"]=="Ciudad de Guatemala")
for phrase in ("descarga la hoja 2059-I de Guatemala", "download sheet 2059-I of Guatemala",
               "baixe a folha 2059-I de Guatemala", "télécharge la feuille 2059-I du Guatemala"):
    act, q = parse_intent(phrase, CTX)
    step = q["steps"][0]
    check(phrase, act == "plan" and step["tool"] == "download_country_sheets" and step["args"]["codes"] == ["2059-I"])
check("Guatemala en API 2", toolset.to_general("download_country_sheets", dict(country="Guatemala",
      codes=["2059-I"]))[1]["source"] == "guatemala")
print("%d/%d" % (ok, ok + fail))
