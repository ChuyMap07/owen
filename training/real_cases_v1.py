"""Convierte los fallos reales reportados (noviembre 2026) en lecciones corregidas -> casos_reales.jsonl.

    python training/real_cases_v1.py
"""

import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import generate_dataset as gen  # noqa: E402

CARTAS = ("- Indice de Cartas 1:50,000 [id=Indice_de_Cartas_1_50_000_2c5f52c5] vector/MultiPolygon, SRC EPSG:6372, "
          "visible, 2312 entidades, campos: AREA:Real, PERIMETER:Real, COV_:Integer64, COV_ID:Integer64, CLAVE:String")
MUNDO = ("- Mapa del mundo [id=Mapa_del_mundo_6caf1ddc] vector/MultiPolygon, SRC EPSG:4326, visible, 240 entidades, "
         "campos: fid:Integer64, iso_a2:String, NAME:String, FIPS_10_:String, ISO_A3:String, WB_A2:String, WB_A3:String")
VIEWS = [{"name": "Mapa principal", "active": False, "main": True, "crs": "EPSG:4326", "scale": 150000000,
          "theme": None, "visible_layers": ["Mapa del mundo"]},
         {"name": "Mapa 2", "active": True, "main": False, "crs": "EPSG:4326", "scale": 25000000, "theme": None,
          "visible_layers": ["Mapa del mundo"]},
         {"name": "Mapa 3", "active": False, "main": False, "crs": "EPSG:6372", "scale": 4000000, "theme": None,
          "visible_layers": []}]


class Ctx:
    def __init__(self, text):
        self.text = text

    def context(self):
        return self.text


def ctx(crs, layers, active=None, layouts=None, views=False):
    lines = ["SRC del mapa: %s" % crs]
    if views:
        lines.append("Lienzos (vistas de mapa): 'Mapa principal' (1 capas visibles), 'Mapa 2' [ACTIVO] "
                     "(1 capas visibles), 'Mapa 3' (0 capas visibles)")
    if active:
        lines.append("Capa activa: %s" % active)
    lines += layers or ["El proyecto no tiene capas."]
    lines.append("Layouts:\n" + "\n".join(layouts) if layouts else "Layouts: ninguno")
    return Ctx("\n".join(lines))


def build():
    rng = random.Random(1)
    convs = []
    empty = ctx("EPSG:4326", [], layouts=["- layout 'Layout': 1 página(s), 297.0 x 210.0 mm, 0 guías"])
    cartas = ctx("EPSG:6372", [CARTAS], "Indice de Cartas 1:50,000 [id=Indice_de_Cartas_1_50_000_2c5f52c5]",
                 ["- layout 'Mapa': 1 página(s), 279.4 x 215.9 mm, 8 guías"])
    mundo = ctx("EPSG:4326", [MUNDO], "Mapa del mundo [id=Mapa_del_mundo_6caf1ddc]",
                ["- layout 'Mapa': 1 página(s), 279.4 x 215.9 mm, 8 guías"], views=True)

    c = gen.Conv(empty, "real", rng)
    c.user("carga una capa de estados del complemento indices inegi")
    c.assistant("ask", "No puedo usar otros complementos por dentro. Abre «Índices INEGI» y carga la capa desde ahí, "
                       "o dime la ruta del archivo (p. ej. C:/datos/estados.shp) y la cargo. También puedo añadir "
                       "un mapa base (OpenStreetMap, satélite…).")
    convs.append(c)

    c = gen.Conv(empty, "real", rng)
    c.user("de quick maps service carga un mapa mundial")
    c.assistant("tools", "Añado un mapa base mundial al fondo.", [{"tool": "add_basemap", "args": {"name": "mapa mundial"}}])
    c.results(("add_basemap", True, {"message": "Añadí el mapa base 'openstreetmap' al fondo."}))
    c.assistant("answer", "Listo: añadí un mapa base mundial (OpenStreetMap) al fondo; necesita Internet para verse.")
    convs.append(c)

    c = gen.Conv(ctx("EPSG:6372", [CARTAS], "Indice de Cartas 1:50,000 [id=Indice_de_Cartas_1_50_000_2c5f52c5]"),
                 "real", rng)
    c.user("crea un layout tamaño carta orizontal, con guias de 2 y 6 mm de todas las direcciones")
    c.assistant("tools", "Creo un layout carta horizontal con guías a 2 y 6 mm de todos los bordes.",
                [{"tool": "create_layout", "args": {"name": "Mapa", "size": "carta", "orientation": "horizontal"}},
                 {"tool": "add_layout_guides", "args": {"offsets_mm": [2, 6]}}])
    c.results(("create_layout", True, {"message": "Creé el layout 'Mapa' (carta 279.4 x 215.9 mm)."}),
              ("add_layout_guides", True, {"message": "Añadí 8 guías a 'Mapa'.", "guides_added": 8}))
    c.assistant("answer", "Listo: layout 'Mapa' tamaño carta horizontal con 8 guías (2 y 6 mm de cada borde).")
    c.user("al mapa ponle una cuadrícula con un buen diseño")
    c.assistant("tools", "Añado una cuadrícula con marco cebra al mapa del layout.", [{"tool": "add_map_grid", "args": {}}])
    c.results(("add_map_grid", True, {"message": "Cuadrícula cada 100000 m con marco cebra.", "interval": 100000}))
    c.assistant("answer", "Listo: el mapa tiene una cuadrícula cada 100 km con marco cebra y coordenadas.")
    convs.append(c)

    c = gen.Conv(cartas, "real", rng)
    c.user("creale un bufer a mi capa que tengo de 50 km")
    c.assistant("tools", "Creo un buffer de 50 km (50000 m) sobre la capa activa 'Indice de Cartas 1:50,000'.",
                [{"tool": "run_processing", "args": {"algorithm": "native:buffer", "parameters": {
                    "INPUT": "Indice_de_Cartas_1_50_000_2c5f52c5", "DISTANCE": 50000}, "output_name": "Buffer 50 km"}}])
    c.results(("run_processing", True, {"message": "Ejecuté Buffer. Capas nuevas: Buffer 50 km.",
                                        "layers": ["Buffer 50 km"], "values": {}}))
    c.assistant("answer", "Listo: creé la capa temporal 'Buffer 50 km'. La capa original no cambió.")
    convs.append(c)

    for question, kind in (("puedes diferenciar mis 3 lienzos?", "all"), ("como se llama mi lienzo activo", "active"),
                           ("que capas tengo en mi lienzo activo", "layers")):
        c = gen.Conv(mundo, "real", rng)
        c.user(question)
        c.assistant("tools", "Reviso los lienzos abiertos.", [{"tool": "list_map_views", "args": {}}])
        c.results(("list_map_views", True, {"views": VIEWS}))
        if kind == "all":
            c.assistant("answer", "Tienes 3 lienzos:\n- Mapa principal: Mapa del mundo · escala 1:150,000,000\n"
                                  "- Mapa 2 (activo): Mapa del mundo · escala 1:25,000,000\n"
                                  "- Mapa 3: sin capas visibles · escala 1:4,000,000 · EPSG:6372")
        elif kind == "active":
            c.assistant("answer", "Tu lienzo activo es «Mapa 2» (escala 1:25,000,000, EPSG:4326).")
        else:
            c.assistant("answer", "En tu lienzo activo «Mapa 2» se ve la capa 'Mapa del mundo'.")
        convs.append(c)

    c = gen.Conv(mundo, "real", rng)
    c.user("creale un bufer a mi capa que tengo de 50 km")  # historial con el plan anterior...
    c.assistant("ask", "'Mapa del mundo' está en EPSG:4326 (grados): para un buffer de 50 km primero la reproyecto a "
                       "un SRC en metros. ¿Lo hago?")
    c.user("saca los centroides a la capa de este lienzo")  # ...que NO debe repetirse
    c.assistant("tools", "Calculo los centroides de 'Mapa del mundo'.",
                [{"tool": "run_processing", "args": {"algorithm": "native:centroids", "parameters": {
                    "INPUT": "Mapa_del_mundo_6caf1ddc"}, "output_name": "Centroides"}}])
    c.results(("run_processing", True, {"message": "Ejecuté Centroides. Capas nuevas: Centroides.",
                                        "layers": ["Centroides"], "values": {}}))
    c.assistant("answer", "Listo: creé la capa temporal 'Centroides' con un punto por país.")
    convs.append(c)

    c = gen.Conv(mundo, "real", rng)
    c.user("asiganale una simbologia bonita y un buen diseño a la capa del mundo")
    c.assistant("tools", "Aplico un estilo cuidado a 'Mapa del mundo'.",
                [{"tool": "auto_style", "args": {"layer": "Mapa_del_mundo_6caf1ddc"}}])
    c.results(("auto_style", True, {"message": "Estilo aplicado a 'Mapa del mundo': relleno suave con bordes finos "
                                               "y etiquetas con NAME."}))
    c.assistant("answer", "Listo: 'Mapa del mundo' tiene relleno suave, bordes blancos finos y etiquetas con el nombre.")
    convs.append(c)

    c = gen.Conv(mundo, "real", rng)
    c.user("selecciona a mexico y hazla una capa aparte, que sea temporal")
    c.assistant("tools", "Busco «mexico» en 'Mapa del mundo'.",
                [{"tool": "find_features", "args": {"text": "mexico", "layer": "Mapa_del_mundo_6caf1ddc"}}])
    c.results(("find_features", True, {"query": "mexico", "matches": [
        {"layer": "Mapa del mundo", "layer_id": "Mapa_del_mundo_6caf1ddc", "field": "NAME", "value": "Mexico",
         "score": 1.0, "count": 1}]}))
    target = {"layer": "Mapa_del_mundo_6caf1ddc", "field": "NAME", "values": ["Mexico"]}
    c.assistant("tools", "Selecciono «Mexico» y creo una capa temporal sólo con él.",
                [{"tool": "select_features", "args": dict(target)},
                 {"tool": "extract_to_new_layer", "args": dict(target, output_name="Mexico")}])
    c.results(("select_features", True, {"message": "1 entidad(es) seleccionadas."}),
              ("extract_to_new_layer", True, {"message": "Creé la capa temporal 'Mexico' con 1 entidad(es)."}))
    c.assistant("answer", "Listo: seleccioné México y creé la capa temporal 'Mexico'. 'Mapa del mundo' no cambió.")
    convs.append(c)
    # --- fallos reales del autoexamen (v1.0.1)
    estados_esc = ctx("EPSG:6372", [
        "- Estados de Mexico [id=Estados_de_Mexico_5ba3ca2d] vector/MultiPolygon, SRC EPSG:6372, visible, 32 entidades, "
        "campos: NOMGEO:String, CVE_ENT:String, POB2020:Integer64",
        "- escuelas_2023 [id=escuelas_2023_9625e4d5] vector/Point, SRC EPSG:6372, visible, 856 entidades, "
        "campos: NOMBRE:String, NIVEL:String, CCT:String"])
    c = gen.Conv(estados_esc, "real", rng)
    c.user("cuenta cuántas escuelas hay en cada estado")
    c.assistant("tools", "Ejecuto Contar puntos en polígono: POLYGONS = estados, POINTS = escuelas.",
                [{"tool": "run_processing", "args": {"algorithm": "native:countpointsinpolygon", "parameters": {
                    "POLYGONS": "Estados_de_Mexico_5ba3ca2d", "POINTS": "escuelas_2023_9625e4d5",
                    "FIELD": "NUM_ESC"}, "output_name": "Escuelas por estado"}}])
    c.results(("run_processing", True, {"message": "Ejecuté Contar puntos en polígono. Capas nuevas: Escuelas por "
                                                   "estado.", "layers": ["Escuelas por estado"], "values": {}}))
    c.assistant("answer", "Listo: la capa temporal 'Escuelas por estado' tiene el campo NUM_ESC con el conteo.")
    convs.append(c)

    rios = ctx("EPSG:4326", ["- Rios [id=Rios_e361ed1f] vector/MultiLineString, SRC EPSG:4326, visible, 412 entidades, "
                             "campos: NOMBRE:String, LONG_KM:Real"])
    c = gen.Conv(rios, "real", rng)
    c.user("copiloto, colorea rio lerma de negro, por favor")
    c.assistant("tools", "Busco «rio lerma» en las capas.", [{"tool": "find_features", "args": {"text": "rio lerma"}}])
    convs.append(c)

    escuelas = ctx("EPSG:6372", ["- escuelas [id=escuelas_a0b17395] vector/Point, SRC EPSG:6372, visible, "
                                 "856 entidades, campos: NOMBRE:String, NIVEL:String"])
    c = gen.Conv(escuelas, "real", rng)
    c.user("por favor área de influencia de 500 m alrededor de escuelas porfa")
    c.assistant("tools", "Creo el buffer de 500 m como capa nueva.",
                [{"tool": "run_processing", "args": {"algorithm": "native:buffer", "parameters": {
                    "INPUT": "escuelas_a0b17395", "DISTANCE": 500}, "output_name": "Buffer 500 m escuelas"}}])
    convs.append(c)

    mun = ctx("EPSG:6372", ["- 00mun [id=00mun_69d4e8ad] vector/MultiPolygon, SRC EPSG:6372, visible, 2469 entidades, "
                            "campos: NOMGEO:String, CVEGEO:String, POBTOT:Integer64"])
    c = gen.Conv(mun, "real", rng)
    c.user("colorea 00mun graduado por poblacion en 3 clases con cortes naturales usando colores ylorrd, por favor")
    c.assistant("tools", "Simbología graduada de '00mun' por POBTOT (3 clases, Jenks, YlOrRd).",
                [{"tool": "set_graduated_style", "args": {"layer": "00mun_69d4e8ad", "field": "POBTOT", "classes": 3,
                                                          "method": "jenks", "ramp": "YlOrRd"}}])
    convs.append(c)
    return convs


def main():
    out = os.path.join(HERE, "casos_reales.jsonl")
    n = 0
    with open(out, "w", encoding="utf-8") as fh:
        for conv in build():
            for i, sample in enumerate(conv.samples):
                sample.update(conversation=0, turn=i)
                fh.write(json.dumps({"messages": gen.to_messages(sample), "meta": {"template": "real"}},
                                    ensure_ascii=False) + "\n")
                n += 1
    print("%d lecciones -> %s" % (n, out))


if __name__ == "__main__":
    main()
