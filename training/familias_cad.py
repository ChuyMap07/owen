"""Ejemplos de entrenamiento de los planos de CAD y archivos de ArcGIS (2.57.0): abrir, revisar, separar, aplicar estilo y preguntar.

Misma forma que las familias de `preparar_v11.py`: PREFIX, TOPICS, examples(split, i, rng) y reserved(). Los nombres de archivos,
carpetas y capas se reparten por split (0 train, 1 val, 2 test) para que ninguno se repita entre ellos; el examen reservado está
escrito a mano, con datos y frases distintos.

    python3 training/familias_cad.py     # comprueba que todo valide y que el modelo vea la descripción de cada herramienta
"""
PREFIX = "cad_"
TOPICS = ("abrir", "capas", "separar", "contornos", "src", "revisar", "lector", "gdb", "editable", "proyecto", "estilo", "falta_ruta",
          "falta_capa", "cadena")
REQUIRED = {"open_cad", "open_arcgis", "inspect_file", "apply_arcgis_style", "install_dwg_reader"}

_WORDS = [      # carpetas, planos, capas de CAD, geodatabases, capas del proyecto
    dict(folders=["D:/Planos", "C:/Obra", "D:/Trabajo/Topografia", "E:/Catastro 2025", "D:/Descargas"],
         drawings=["lotificacion", "levantamiento norte", "eje_carretero", "fraccionamiento", "red_agua", "curvas"],
         cad=["PREDIOS", "MANZANAS", "EJES", "CURVAS", "TEXTOS", "BANQUETAS"], bases=["Municipio", "Cuenca", "Inventario"],
         tables=["Pozos", "Calles", "Predios", "Rios"], maps=["Hidrologia", "Uso de suelo"], layers=["Colonias", "Parcelas", "Arroyos"]),
    dict(folders=["D:/Levantamientos", "F:/Clientes"], drawings=["parque industrial", "drenaje_pluvial"], cad=["LINDEROS", "POSTES"],
         bases=["Zonificacion"], tables=["Tomas", "Linderos"], maps=["Riesgos"], layers=["Barrios", "Zonas"]),
    dict(folders=["G:/Entregas", "D:/Proyectos/Presa"], drawings=["presa_eje", "camino rural"], cad=["TERRACERIA", "COTAS"],
         bases=["Ejido"], tables=["Canales", "Bordos"], maps=["Geologia"], layers=["Canales de riego", "Poligonos ejidales"])]
_OPEN = [["Abre", "Carga", "Importa", "Mete al proyecto"], ["Agrega", "Ábreme"], ["Añade al mapa", "Necesito abrir"]]
_ASK = [["¿Qué trae", "Revisa qué hay en", "Dime qué capas tiene"], ["¿Qué contiene"], ["Antes de abrirlo, dime qué hay en"]]

_READER = [["Instala el lector de DWG", "Descarga lo que haga falta para leer DWG de AutoCAD", "Necesito el lector de DWG",
            "No puedo abrir un DWG de AutoCAD %d, instala lo necesario"],
           ["Baja el programa para leer planos DWG", "Mi DWG de AutoCAD %d no abre, instala el lector"],
           ["Pon lo que falta para que Owen lea archivos DWG", "¿Me instalas el lector para los DWG de AutoCAD %d?"]]
_NO_PATH = [["%s un plano de AutoCAD", "%s una geodatabase de ArcGIS", "%s un proyecto de ArcGIS Pro", "%s un DXF", "%s un dibujo en DGN"],
            ["%s un paquete de mapa de ArcGIS", "%s el DWG del cliente"], ["%s el plano que me mandaron en DXF", "%s la geodatabase de la oficina"]]
_WISH = [["Quiero abrir", "Tengo que abrir", "Carga", "Ayúdame a abrir", "Me gustaría ver"], ["Hay que abrir", "Ocupo cargar"],
         ["Necesito meter al proyecto", "Muéstrame"]]


def step(tool, **args):
    return {"tool": tool, "args": args}


def reserved():
    """Examen redactado a mano."""
    context = ("SRC del mapa: EPSG:32613\nCapas:\n- Agostaderos [id=agos] vector/Polygon, campos: tipo:String\n"
               "- Brechas [id=brec] vector/LineString\n- subestacion · líneas [id=subl] vector/LineString, campos: capa:String, tipo:String")
    return context, [
        ("abrir", "Me mandaron este plano de AutoCAD: H:/Correo/planta arquitectonica.dwg, ponlo en el mapa.", "Abro el plano.",
         [step("open_cad", path="H:/Correo/planta arquitectonica.dwg")]),
        ("capas", "Del dibujo H:/Correo/alumbrado.dxf nomás me interesa la capa LUMINARIAS.", "Abro sólo esa capa del plano.",
         [step("open_cad", path="H:/Correo/alumbrado.dxf", layers=["LUMINARIAS"])]),
        ("separar", "Pon H:/Correo/alumbrado.dxf con cada capa del dibujo por su lado.", "Abro el plano con una capa por cada capa de CAD.",
         [step("open_cad", path="H:/Correo/alumbrado.dxf", split="capas")]),
        ("contornos", "Las parcelas vienen como líneas en H:/Correo/ejidatarios.dwg y las quiero como polígonos.",
         "Abro el plano y convierto sus contornos cerrados en polígonos.",
         [step("open_cad", path="H:/Correo/ejidatarios.dwg", closed_to_polygons=True)]),
        ("src", "El dibujo H:/Correo/bordo.dgn está en EPSG:32613, cárgalo.", "Abro el plano en EPSG:32613.",
         [step("open_cad", path="H:/Correo/bordo.dgn", crs="EPSG:32613")]),
        ("revisar", "No abras nada todavía, sólo quiero saber qué hay adentro de H:/Correo/agua.gdb.", "Reviso el archivo sin cargarlo.",
         [step("inspect_file", path="H:/Correo/agua.gdb")]),
        ("gdb", "De la geodatabase H:/Correo/agua.gdb quiero la tabla Medidores.", "Abro sólo esa tabla.",
         [step("open_arcgis", path="H:/Correo/agua.gdb", layers=["Medidores"])]),
        ("proyecto", "Un colega usa ArcGIS Pro y me pasó H:/Correo/ordenamiento.aprx. ¿Me lo puedes abrir aquí?", "Abro el proyecto de ArcGIS Pro.",
         [step("open_arcgis", path="H:/Correo/ordenamiento.aprx")]),
        ("estilo", "Quiero que Agostaderos se vea como en H:/Correo/vegetacion.lyrx.", "Pongo en Agostaderos la simbología de ArcGIS.",
         [step("apply_arcgis_style", layer="agos", path="H:/Correo/vegetacion.lyrx")]),
        ("editable", "Necesito corregir datos de H:/Correo/agua.gdb y no me deja: cópiala a GeoPackage.", "Copio la geodatabase a GeoPackage y la abro.",
         [step("open_arcgis", path="H:/Correo/agua.gdb", as_gpkg=True)]),
        ("lector", "Pon en mi equipo el programa que hace falta para leer los DWG nuevos.", "Instalo el lector de DWG.", [step("install_dwg_reader")]),
        ("falta_capa", "Me gusta la simbología de H:/Correo/vegetacion.lyrx, úsala.", "¿A qué capa del proyecto le pongo ese estilo?", []),
        ("cadena", "Mira primero qué hay en H:/Correo/alumbrado.dxf y luego ábrelo.", "Reviso el plano y después lo abro.",
         [step("inspect_file", path="H:/Correo/alumbrado.dxf"), step("open_cad", path="H:/Correo/alumbrado.dxf")]),
        ("falta_ruta", "Tengo un plano en DWG y quiero verlo en QGIS.", "¿Cuál archivo es? Arrástralo al chat o dime su ruta.", [])]


def examples(split, i, rng):
    w = _WORDS[split]
    folder, name = rng.choice(w["folders"]), "%s %d" % (rng.choice(w["drawings"]), i)
    plan = "%s/%s.%s" % (folder, name, rng.choice(["dwg", "dxf", "dxf", "dgn"]))
    base = "%s/%s_%d.gdb" % (folder, rng.choice(w["bases"]), i)
    project = "%s/%s_%d.%s" % (folder, rng.choice(w["bases"]), i, rng.choice(["aprx", "mpkx", "mapx"]))
    style = "%s/%s_%d.lyrx" % (folder, rng.choice(w["maps"]).lower().replace(" ", "_"), i)
    layer, lid = rng.choice(w["layers"]) + " %d" % i, "c%d" % i
    drawn = "p%d" % i
    context = ("SRC del mapa: EPSG:%d\nCapas:\n- %s [id=%s] vector/Polygon, campos: clave:String, uso:String\n"
               "- %s · líneas [id=%s] vector/LineString, campos: capa:String, tipo:String, elevacion:Real" % (
                   rng.choice([32614, 6372, 4326]), layer, lid, name, drawn))
    op, ask = rng.choice(_OPEN[split]), rng.choice(_ASK[split])
    end = "?" if ask.startswith("¿") else "."
    two = rng.sample(w["cad"], 2)
    zone = rng.randint(11, 16)
    one = rng.choice(w["cad"])
    table, reader = rng.choice(w["tables"]), rng.choice(_READER[split])
    chosen, whole, looked = rng.choice(w["maps"]), rng.random() < 0.5, rng.choice([plan, base, project])
    return context, [
        ("abrir", "%s el plano %s" % (op, plan), "Abro el plano y separo líneas, textos y bloques.", [step("open_cad", path=plan)]),
        ("capas", rng.choice(["%s de %s sólo las capas %s y %s" % (op, plan, *two), "Del plano %s quiero nada más %s y %s" % (plan, *two)]),
         "Abro sólo esas capas del plano.", [step("open_cad", path=plan, layers=two)]),
        ("separar", rng.choice(["%s %s con una capa por cada capa del dibujo", "%s %s separado por capas"]) % (op, plan),
         "Abro el plano con una capa por cada capa de CAD.", [step("open_cad", path=plan, split="capas")]),
        ("contornos", "Convierte los contornos cerrados del plano «%s» en polígonos" % name, "Vuelvo a abrir el plano con sus contornos como polígonos.",
         [step("open_cad", path=drawn, closed_to_polygons=True)]),
        ("src", "%s %s, está en UTM zona %d" % (op, plan, zone), "Abro el plano en UTM %dN." % zone,
         [step("open_cad", path=plan, crs="EPSG:%d" % (32600 + zone))]),
        ("revisar", "%s %s%s" % (ask, looked, end), "Reviso el archivo sin cargarlo.", [step("inspect_file", path=looked)]),
        ("lector", reader % rng.choice([2013, 2018, 2021, 2024]) if "%d" in reader else reader, "Instalo el lector de DWG.",
         [step("install_dwg_reader")]),
        ("gdb", rng.choice(["%s la capa %s de %s", "%s %s de la geodatabase %s"]) % (op, table, base), "Abro esa capa de la geodatabase.",
         [step("open_arcgis", path=base, layers=[table])]),
        ("editable", "Pasa %s a GeoPackage para poder editarla" % base, "Copio la geodatabase a GeoPackage y la abro.",
         [step("open_arcgis", path=base, as_gpkg=True)]),
        ("proyecto", "%s el mapa %s de %s" % (op, chosen, project) if whole else "%s mi proyecto de ArcGIS Pro %s" % (op, project),
         "Abro el archivo de ArcGIS Pro con su simbología.", [step("open_arcgis", path=project, **({"map": chosen} if whole else {}))]),
        ("estilo", rng.choice(["Aplica el estilo %s a %s" % (style, layer), "Ponle a %s la simbología de %s" % (layer, style)]),
         "Pongo en %s la simbología de ArcGIS." % layer, [step("apply_arcgis_style", layer=lid, path=style)]),
        ("falta_ruta", rng.choice(_NO_PATH[split]) % rng.choice(_WISH[split]),
         "¿Cuál archivo es? Arrástralo al chat o dime su ruta.", []),
        ("falta_capa", "Aplica el estilo de %s" % style, "¿A qué capa del proyecto le pongo ese estilo?", []),
        ("cadena", "%s %s de %s y ponle la simbología de %s" % (op, table, base, style), "Abro la capa y le pongo el estilo de ArcGIS.",
         [step("open_arcgis", path=base, layers=[table]), step("apply_arcgis_style", layer=table, path=style)])]


def check(rounds=60):
    """Valida los argumentos, el reparto entre splits y que el enrutador describa cada herramienta (no sólo la nombre)."""
    import random
    import sys
    from pathlib import Path
    sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
    from owen.core import router
    from specs import load_registry
    registry = load_registry()
    names, hidden, total, seen = registry.names(), [], 0, [set(), set(), set()]
    sets = [reserved()] + [examples(s, i, random.Random(s * 1000 + i)) for s in range(3) for i in range(rounds)]
    for k, (_context, rows) in enumerate(sets):
        for tag, request, reply, steps in rows:
            total += 1
            assert tag in TOPICS and request and reply, tag
            if k:
                seen[(k - 1) // rounds].add(request)
            shown = router.select_tools(request, names, api=2)[0]
            for s in steps:
                registry.get(s["tool"]).validate(dict(s["args"]))
                if s["tool"] not in shown:
                    hidden.append((s["tool"], request))
    assert not (seen[0] & seen[1] or seen[0] & seen[2] or seen[1] & seen[2]), "frases repetidas entre splits"
    for tool, request in hidden[:10]:
        print("NO SE DESCRIBE %s en: %s" % (tool, request))
    print("%d / %d" % (total - len(hidden), total))
    return not hidden


if __name__ == "__main__":
    raise SystemExit(0 if check() else 1)
