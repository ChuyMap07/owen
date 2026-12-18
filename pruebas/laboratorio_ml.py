"""Ejercicios tipo «Laboratorio de SIG 1» con datos DISTINTOS a los de las clases (otro estado, otras capas y otros
campos): las reglas deben entender la petición, no memorizar el ejercicio. También revisa que no se roben frases de
otras reglas. Sin QGIS. Correr desde la raíz: python3 pruebas/laboratorio_ml.py  (-v imprime todo)"""
import os
import sys
os.environ["OWEN_STRICT_RULES"] = "1"     # que un error en una regla se vea aquí
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.core import lab
from owen.core import understand
from owen.providers import lab_rules as L
from owen.providers.rules import parse_intent

VERBOSE = "-v" in sys.argv
ok = bad = 0


def check(name, got, want):
    global ok, bad
    if got == want:
        ok += 1
        if VERBOSE:
            print("OK ", name)
    else:
        bad += 1
        print("MAL", name, "->", got, "| esperado", want)


# Proyecto de Michoacán / Querétaro y Corea del Sur (otros datos que los de clase)
CTX = """SRC del mapa: EPSG:32614
- Municipios Michoacan [id=mm] vector/MultiPolygon, SRC EPSG:32614, visible, 113 entidades, campos: fid:Integer64, CVEGEO:String, NOM_MUN:String, POBTOT:Integer, POBMAS:Integer, POBFEM:Integer, VIVTOT:Integer, P_INDIG:Integer, P_NOINDIG:Integer, DISTRITO:String
- Entidades [id=ent] vector/MultiPolygon, SRC EPSG:32614, visible, 32 entidades, campos: fid:Integer64, CVE_ENT:String, NOMGEO:String
- Localidades Queretaro [id=lq] vector/Point, SRC EPSG:32614, visible, 2800 entidades, campos: fid:Integer64, CVE_ENT:String, NOMBRE:String, NOM_ENT:String, POB_TOTAL:Integer, POB_HOM:Integer, POB_MUJ:Integer
- Hidrografia [id=hid] vector/MultiLineString, SRC EPSG:32614, visible, 900 entidades, campos: fid:Integer64, NOMBRE:String, TIPO:String
- Vias ferreas [id=fer] vector/MultiLineString, SRC EPSG:32614, visible, 120 entidades, campos: fid:Integer64, ESTADO:String
- Autopistas [id=aut] vector/MultiLineString, SRC EPSG:32614, visible, 300 entidades, campos: fid:Integer64, NOMBRE:String, CARRILES:Integer, CUOTA:String
- Volcanes [id=vol] vector/Point, SRC EPSG:32614, visible, 40 entidades, campos: fid:Integer64, NOMBRE:String, ALTITUD:Real
- Geologia [id=geo] vector/MultiPolygon, SRC EPSG:32614, visible, 700 entidades, campos: fid:Integer64, CLAVE:String, ENTIDAD:String, CLASE:String, ERA:String
- Islas Corea [id=isk] vector/MultiPolygon, SRC EPSG:5179, visible, 60 entidades, campos: fid:Integer64, NAME:String
- Ciudades Corea [id=cco] vector/NoGeometry, 40 entidades, campos: CIUDAD:String, LATITUD:String, LONGITUD:String
- Pluviometros [id=plu] vector/Point, SRC EPSG:32614, visible, 45 entidades, campos: fid:Integer64, CLAVE_EST:String, NOMBRE:String
- Precipitacion media [id=prm] vector/NoGeometry, 45 entidades, campos: CLAVE_EST:String, PP_MEDIA:Real
- Hospitales [id=hos] vector/Point, SRC EPSG:32614, visible, 500 entidades, campos: fid:Integer64, MUNICIPIO:String, TIPO:String, NIVEL:String
- Imagen SPOT [id=spot] raster, SRC EPSG:32614, visible, 4 bandas
- MDE Michoacan [id=mdm] raster, SRC EPSG:32614, visible, 1 banda
- IDW precipitacion [id=idwp] raster, SRC EPSG:32614, visible, 1 banda
- Densidad kernel hospitales [id=kh] raster, SRC EPSG:32614, visible, 1 banda
Layouts: Mapa de geologia
"""


def run(text, ctx=CTX):
    sp = understand.clean_keep(text, understand.context_names(ctx)) or text
    return parse_intent(sp, ctx)


def steps(res):
    k, d = res
    if k == "plan":
        return [s["tool"] for s in d["steps"]]
    return k


def args_of(res, i=-1):
    k, d = res
    return d["steps"][i]["args"] if k == "plan" else {}


# ------------------------------------------------------------------ funciones puras
check("dms N/E", tuple(round(v, 6) for v in lab.lat_lon("35°10'45\"N 129°04'30\"E")), (35.179167, 129.075))
check("dms W sin signo", lab.lat_lon("19 42 15, 101 11 30", west=True)[1] < 0, True)
check("escalas", lab.scales_in("entre 1:2 000 000 y 1:250 mil"), [2000000, 250000])
check("visibilidad 2", lab.visibility_range("que se vea entre 1:2 000 000 y 1:250 000"), (2000000, 250000))
check("límites", lab.parse_breaks("<10, 10-25, 25-100, >100"), [10, 25, 100])
check("cada 5 hasta 30", lab.parse_breaks("cada 5 hasta 30"), [5, 10, 15, 20, 25, 30])
F = [("fid", "Integer64"), ("NOMBRE", "String"), ("NOM_ENT", "String"), ("POB_TOTAL", "Integer"),
     ("POB_HOM", "Integer"), ("POB_MUJ", "Integer")]
check("campo hombres", L.field_in("hombres", F, "Localidades Queretaro", True), "POB_HOM")
check("campo habitantes (concepto)", L.condition("entre 100 y 2500 habitantes", "entre 100 y 2500 habitantes", F,
                                                 "Localidades"), '"POB_TOTAL" BETWEEN 100 AND 2500')
check("condición contiene", L.condition("nombre empiece con Santa", "nombre empiece con santa", F, "Localidades"),
      "\"NOMBRE\" ILIKE 'Santa%'")
check("condición razón", L.condition("x", "menos de 90 hombres por cada 100 mujeres", F, "Localidades"),
      '("POB_HOM" / "POB_MUJ" * 100) < 90')
check("condición y/o", L.condition("x", "pob_total mayor a 1000 o pob_hom menor que 50", F, "Localidades"),
      '"POB_TOTAL" > 1000 OR "POB_HOM" < 50')

# ------------------------------------------------------------------ reglas: (frase, herramientas esperadas, args que deben estar)
CASES = [
    # 01 vista
    ("guarda un marcador espacial llamado Lago de Pátzcuaro", ["spatial_bookmark"], {"name": "Lago de Pátzcuaro"}),
    ("llévame al marcador Volcán Paricutín", ["spatial_bookmark"], {"action": "ir"}),
    ("haz que los volcanes sólo se vean entre 1:2 000 000 y 1:100 000", ["set_scale_visibility"],
     {"layer": "vol", "min_scale": "1:2000000", "max_scale": "1:100000"}),
    ("que las etiquetas de hidrografia no se vean a escalas menores de 1:500 000", ["set_scale_visibility"],
     {"labels": True, "min_scale": "1:500000"}),
    ("agrega 1:20 000 y 1:100 000 a las escalas predefinidas", ["set_project_scales"], {}),
    ("pon la imagen spot a su resolución nativa", ["zoom_native_resolution"], {"layer": "spot"}),
    # 02 tablas
    ("crea una relación entre Entidades y Localidades Queretaro por CVE_ENT", ["add_table_relation"],
     {"parent": "ent", "child": "lq", "parent_field": "CVE_ENT"}),
    ("resalta en rojo las filas de hospitales cuyo nivel sea Tercer nivel", ["set_conditional_format"],
     {"expression": "\"NIVEL\" = 'Tercer nivel'", "background": "rojo"}),
    ("ponle alias a autopistas: CARRILES como Número de carriles, CUOTA como Cuota (sí/no)", ["set_field_aliases"],
     {"aliases": {"CARRILES": "Número de carriles", "CUOTA": "Cuota (sí/no)"}}),
    ("oculta las columnas fid y CVEGEO de Municipios Michoacan", ["set_field_aliases"], {"hide": ["fid", "CVEGEO"]}),
    # 03 calculadora
    ("crea un campo ETIQUETA que una NOM_MUN y DISTRITO con un guion", ["field_calculator"],
     {"layer": "mm", "field": "ETIQUETA", "expression": "\"NOM_MUN\" || ' - ' || \"DISTRITO\""}),
    ("llena el campo CLASE con 'Volcánica' donde ERA sea Cuaternario", ["field_calculator"],
     {"layer": "geo", "field": "CLASE", "expression": "'Volcánica'", "where": "\"ERA\" = 'Cuaternario'"}),
    ("calcula viviendas por habitante dividiendo VIVTOT entre POBTOT", ["field_calculator"],
     {"expression": "\"VIVTOT\" / \"POBTOT\""}),
    ("en Municipios Michoacan crea un campo que diga Mayoría indígena si P_INDIG es mayor que P_NOINDIG y si no "
     "Mayoría no indígena", ["field_calculator"],
     {"expression": "CASE WHEN \"P_INDIG\" > \"P_NOINDIG\" THEN 'Mayoría indígena' ELSE 'Mayoría no indígena' END"}),
    ("agrega a volcanes un campo decimal llamado ALT_KM", ["field_calculator"], {"type": "decimal",
                                                                                "expression": "NULL"}),
    ("calcula la densidad de población de Municipios Michoacan en habitantes por km2", ["field_calculator"],
     {"expression": "\"POBTOT\" / ($area / 1000000)"}),
    # 04 mapas
    ("pon gráficas de pastel con POBMAS y POBFEM en cada municipio, tamaño según POBTOT con máximo de 20 mm",
     ["set_diagrams"], {"fields": ["POBMAS", "POBFEM"], "size_field": "POBTOT", "max_size": 20}),
    ("diagramas de pastel de población indígena y no indígena en Municipios Michoacan", ["set_diagrams"],
     {"fields": ["P_INDIG", "P_NOINDIG"]}),
    ("haz un mapa graduado de densidad de población de Municipios Michoacan en 7 clases",
     ["field_calculator", "set_graduated_style"], {"classes": 7}),
    ("clasifica geologia por categorías con el campo CLASE", ["set_categorized_style"], {"field": "CLASE"}),
    ("haz un mapa de geología de Michoacán a escala 1:750 000 vertical con leyenda, norte y fuente",
     ["create_layout", "set_layout_map", "add_layout_label", "add_layout_legend", "add_layout_north_arrow",
      "add_layout_label"], {}),
    # 05-06 edición y SRC
    ("crea una capa nueva de líneas llamada senderos en EPSG:32614", ["create_empty_layer"],
     {"geometry": "lineas", "name": "senderos", "crs": "EPSG:32614"}),
    ("crea un shapefile vacío de puntos para digitalizar pozos", ["create_empty_layer"], {"format": "shp"}),
    ("saca los centroides de Municipios Michoacan", ["centroids"], {"layer": "mm"}),
    ("la capa islas corea no tiene SRC, asígnale EPSG:5179", ["set_layer_crs"], {"crs": "EPSG:5179"}),
    ("pon el mapa en la proyección de Mollweide", ["set_project_crs"], {"crs": "ESRI:54009"}),
    # 07 geoprocesos
    ("encuentra los puntos donde la hidrografia cruza las vias ferreas", ["intersect_layers"],
     {"layer": "hid", "overlay": "fer"}),
    ("agrupa la geologia por ERA sumando el área", ["dissolve_layer"], {"field": "ERA", "sum_fields": ["area_km2"]}),
    ("haz la zona contigua de las islas corea: buffer de 24 millas sin las islas", ["buffer_layer",
                                                                                     "difference_layers"],
     {"overlay": "isk"}),
    # 08 selección
    ("selecciona los hospitales cuyo tipo contenga IMSS", ["select_features"], {"expression": "\"TIPO\" ILIKE '%IMSS%'"}),
    ("selecciona las localidades queretaro de Querétaro con más de 2500 habitantes", ["select_features"], {}),
    ("filtra las autopistas con 4 carriles o más", None, {}),
    ("selecciona los volcanes con altitud entre 2000 y 3500", ["select_features"],
     {"expression": "\"ALTITUD\" BETWEEN 2000 AND 3500"}),
    ("selecciona los hospitales que estén a menos de 2 km de las autopistas", ["select_by_location"],
     {"distance": 2, "unit": "km"}),
    ("selecciona las localidades queretaro fuera de 10 km de las autopistas de 6 o más carriles",
     ["select_features", "select_by_location"], {"predicate": "fuera", "only_selected_reference": True}),
    ("selecciona las vias ferreas que atraviesan el estado de Querétaro", ["select_features", "select_by_location"],
     {"predicate": "cruza"}),
    ("selecciona los municipios michoacan que tienen volcanes", ["select_by_location"], {"predicate": "contiene"}),
    # 09 ráster
    ("interpola la precipitación media de los pluviometros por IDW con píxel de 500 m", ["join_table", "interpolate"],
     {"pixel_size": 500.0, "method": "idw"}),
    ("recorta el ráster interpolado con el contorno de Michoacán", ["clip_layer"], {"layer": "idwp", "mask": "ent"}),
    ("clasifica el ráster IDW precipitacion en 8 clases cada 100 mm", ["set_raster_style"],
     {"mode": "discreto", "breaks": [100, 200, 300, 400, 500, 600, 700]}),
    ("convierte a grados decimales la latitud y longitud de ciudades corea", ["dms_to_decimal"],
     {"lat_field": "LATITUD", "lon_field": "LONGITUD"}),
    ("haz una densidad kernel de hospitales con radio de 5 km y píxel de 250 m", ["kernel_density"],
     {"radius": 5000.0, "pixel_size": 250.0}),
    ("reclasifica la densidad kernel hospitales: <1, 1-5, 5-20, >20", ["reclassify_raster"], {"breaks": [1, 5, 20]}),
    ("poligoniza la densidad kernel hospitales", ["raster_to_polygons"], {"layer": "kh"}),
    # 11 estadísticas
    ("haz una gráfica de barras apiladas de hospitales por municipio y nivel", ["make_chart"],
     {"category_field": "MUNICIPIO", "series_field": "NIVEL", "stacked": True}),
    ("haz una tabla dinámica de hospitales con municipio en filas y tipo en columnas", ["pivot_table"],
     {"row_field": "MUNICIPIO", "column_field": "TIPO"}),
    ("agrega la tabla de precipitacion media al layout con título Lluvia media anual", ["add_layout_table"],
     {"title": "Lluvia media anual"}),
]
for text, want, args in CASES:
    res = run(text)
    got = steps(res)
    if want is None:
        check(text, got != "ask_info" and got is not None, True)
        continue
    check(text, got, want)
    if got == want and args:
        a = args_of(res) if not ("difference_layers" in want or "select_by_location" in want) else args_of(res)
        merged = {}
        for st in res[1]["steps"]:
            merged.update(st["args"])
        check(text + " · args", {k: merged.get(k) for k in args}, args)

# preguntas cuando falta un dato (no inventar)
for text in ("reclasifica la densidad kernel hospitales", "haz una tabla dinámica de hospitales",
             "pon diagramas de pastel en Municipios Michoacan", "crea una relación entre hospitales y autopistas"):
    check("pregunta: " + text, run(text)[0], "ask_info")

# frases que NO son de esta regla (otras reglas o el modelo)
NOT_LAB = [
    "descarga los municipios de Michoacán",
    "mapa de densidad de población de México por estado",
    "población por municipio de Querétaro",
    "hazme el climograma de la estación 16001",
    "pon la escala 1:50 000 en el mapa",
    "agrega una barra de escala al layout",
    "selecciona lo seleccionado y conviértelo en una capa",
    "haz un mapa de calor de hospitales",
    "descarga la carta F14C23",
    "clasifica la imagen spot en 6 clases",
    "¿qué es una relación espacial?",
    "haz el mapa con norma de Municipios Michoacan",
]
from owen.providers import priority  # noqa: E402
from owen.core.text import normalize  # noqa: E402
for text in NOT_LAB:
    sp = understand.clean_keep(text, understand.context_names(CTX)) or text
    keys = [k for k, _p, _r in priority.matches(sp, normalize(sp), CTX)]
    check("no laboratorio: " + text, "laboratorio" in keys, False)

# 18-dic: «hola owen» llega a las reglas como frase vacía y select_location_intent tronaba
for text in ("", "hola owen", "selecciona las"):
    try:
        got = L.select_location_intent(text, understand.normalize(text) if hasattr(understand, "normalize") else text,
                                       "") is None or True
    except Exception as exc:  # noqa: BLE001
        got = repr(exc)
    check("sin error: «%s»" % text, got, True)

print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
