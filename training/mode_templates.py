"""Ejemplos de entrenamiento de los modos de Owen: Consulta SQL, Código PyQGIS, Ayuda y Errores.

Cada conversación guarda su modo y el texto extra del prompt (documentación o pistas de errores) para que
`to_messages` arme exactamente el mismo prompt que en QGIS.
"""

from owen.core import errors, help_kb

MODE_TEMPLATES = []


def _conv(Conv, project, template, rng, mode, extra=""):
    conv = Conv(project, template, rng)
    conv.mode = mode
    conv.extra = extra
    return conv


def setup(Conv, Project, vary, REGISTRY):
    """Registra las plantillas (se llama desde generate_dataset para no duplicar sus clases)."""

    # ------------------------------------------------------------------ SQL
    def t_mode_sql(rng):
        proj = Project(rng, kinds=["estados", "municipios", "escuelas"])
        est, mun, esc = proj.layer("estados"), proj.layer("municipios"), proj.layer("escuelas")
        if not (est and mun and esc and mun.field("pop") and mun.field("name") and est.field("name")):
            return None
        q = lambda s: '"%s"' % s  # noqa: E731
        n_name, n_pop = mun.field("name"), mun.field("pop")
        cases = []
        big = rng.choice([50000, 100000, 250000, 500000])
        cases.append((rng.choice(["municipios con más de %s habitantes", "¿qué municipios tienen más de %s "
                                  "habitantes?", "dame los municipios de más de %s personas"]) % "{:,}".format(big),
                      "SELECT %s, %s, geometry FROM %s WHERE %s > %d" % (q(n_name), q(n_pop), q(mun.name), q(n_pop),
                                                                        big),
                      "Municipios de más de %s hab" % "{:,}".format(big),
                      "Filtra los municipios cuya población es mayor a %s." % "{:,}".format(big)))
        k = rng.choice([5, 10, 20])
        cases.append((rng.choice(["los %d municipios más poblados", "top %d de municipios por población",
                                  "¿cuáles son los %d municipios con más gente?"]) % k,
                      "SELECT %s, %s, geometry FROM %s ORDER BY %s DESC LIMIT %d" % (q(n_name), q(n_pop), q(mun.name),
                                                                                    q(n_pop), k),
                      "%d municipios más poblados" % k,
                      "Ordena los municipios por población de mayor a menor y toma los primeros %d." % k))
        cases.append((rng.choice(["área en km² de cada estado", "calcula la superficie de los estados en km2",
                                  "quiero el área de cada estado"]),
                      "SELECT %s, ST_Area(ST_Transform(geometry, 6372)) / 1000000.0 AS area_km2, geometry FROM %s"
                      % (q(est.field("name")), q(est.name)),
                      "Área de los estados (km²)",
                      "Calcula el área de cada estado en km², proyectando a EPSG:6372 (metros) para que sea correcta."))
        cases.append((rng.choice(["cuántas escuelas hay en cada estado", "número de escuelas por estado",
                                  "cuenta las escuelas de cada estado"]),
                      "SELECT e.%s, COUNT(s.ROWID) AS escuelas, e.geometry FROM %s AS e LEFT JOIN %s AS s ON "
                      "ST_Contains(e.geometry, s.geometry) GROUP BY e.%s"
                      % (q(est.field("name")), q(est.name), q(esc.name), q(est.field("name"))),
                      "Escuelas por estado",
                      "Une cada estado con las escuelas que caen dentro y las cuenta."))
        if est.field("region") and est.field("pop"):
            cases.append((rng.choice(["población total por región", "suma la población de los estados por región"]),
                          "SELECT %s, SUM(%s) AS poblacion FROM %s GROUP BY %s ORDER BY poblacion DESC"
                          % (q(est.field("region")), q(est.field("pop")), q(est.name), q(est.field("region"))),
                          "Población por región",
                          "Agrupa los estados por región y suma su población (tabla sin geometría)."))
        text, sql, name, explain = rng.choice(cases)
        conv = _conv(Conv, proj, "mode_sql", rng, "sql")
        conv.user(vary(text, rng))
        conv.assistant("tools", "Pruebo la consulta.", [{"tool": "preview_sql", "args": {"sql": sql}}])
        rows = rng.randint(1, 60)
        conv.results(("preview_sql", True, {"message": "Consulta válida: %d fila(s)." % rows, "rows": rows}))
        conv.assistant("tools", explain, [{"tool": "create_virtual_layer", "args": {"sql": sql, "name": name}}])
        conv.results(("create_virtual_layer", True, {"message": "Creé la capa virtual '%s' con %d fila(s)."
                                                                % (name, rows)}))
        conv.assistant("answer", "Listo: la capa virtual '%s' tiene %d fila(s). %s" % (name, rows, explain))
        return conv

    # ------------------------------------------------------------------ código
    def t_mode_code(rng):
        proj = Project(rng, kinds=["municipios", "escuelas", "estados"])
        mun, esc = proj.layer("municipios"), proj.layer("escuelas")
        if not (mun and esc and mun.field("pop")):
            return None
        dist = rng.choice([200, 500, 1000])
        cases = [
            (rng.choice(["escribe un script que exporte cada capa a GeoPackage", "código para guardar todas las capas "
                         "en una carpeta como gpkg"]),
             "Exporta cada capa vectorial del proyecto a un GeoPackage en la carpeta indicada.",
             "import os\nfrom qgis.core import QgsProject, QgsVectorLayer, QgsVectorFileWriter\n\n"
             "carpeta = r'C:/salidas'  # cambia la carpeta\nos.makedirs(carpeta, exist_ok=True)\n"
             "for capa in QgsProject.instance().mapLayers().values():\n"
             "    if isinstance(capa, QgsVectorLayer):\n"
             "        ruta = os.path.join(carpeta, capa.name() + '.gpkg')\n"
             "        opciones = QgsVectorFileWriter.SaveVectorOptions()\n        opciones.driverName = 'GPKG'\n"
             "        QgsVectorFileWriter.writeAsVectorFormatV3(capa, ruta, QgsProject.instance()"
             ".transformContext(), opciones)\n        print('Guardada:', ruta)"),
            (rng.choice(["script que diga cuántas entidades tiene cada capa", "código que cuente los elementos de "
                         "todas las capas"]),
             "Imprime el número de entidades de cada capa vectorial.",
             "from qgis.core import QgsProject, QgsVectorLayer\n\n"
             "for capa in QgsProject.instance().mapLayers().values():\n"
             "    if isinstance(capa, QgsVectorLayer):\n"
             "        print(capa.name(), capa.featureCount())"),
            ("código para hacer un buffer de %d m a %s" % (dist, esc.name.lower()),
             "Hace un buffer de %d m a '%s' (en EPSG:6372, en metros) y lo agrega al mapa." % (dist, esc.name),
             "import processing\nfrom qgis.core import QgsProject\n\n"
             "capa = QgsProject.instance().mapLayersByName('%s')[0]\n"
             "# Se reproyecta a metros (EPSG:6372) para que la distancia sea correcta\n"
             "metros = processing.run('native:reprojectlayer', {'INPUT': capa, 'TARGET_CRS': 'EPSG:6372', "
             "'OUTPUT': 'memory:'})['OUTPUT']\n"
             "res = processing.run('native:buffer', {'INPUT': metros, 'DISTANCE': %d, 'DISSOLVE': False, "
             "'OUTPUT': 'memory:Buffer %d m'})['OUTPUT']\n"
             "QgsProject.instance().addMapLayer(res)\nprint('Entidades:', res.featureCount())"
             % (esc.name, dist, dist)),
            ("script que calcule el área en hectáreas de %s en un campo nuevo" % mun.name.lower(),
             "Agrega el campo AREA_HA con el área elipsoidal en hectáreas de cada municipio.",
             "from qgis.core import QgsProject, QgsField, QgsDistanceArea\nfrom qgis.PyQt.QtCore import QVariant\n\n"
             "capa = QgsProject.instance().mapLayersByName('%s')[0]\n"
             "da = QgsDistanceArea()\nda.setSourceCrs(capa.crs(), QgsProject.instance().transformContext())\n"
             "da.setEllipsoid('GRS80')\n"
             "capa.startEditing()\nif capa.fields().indexOf('AREA_HA') < 0:\n"
             "    capa.addAttribute(QgsField('AREA_HA', QVariant.Double))\n    capa.updateFields()\n"
             "i = capa.fields().indexOf('AREA_HA')\nfor f in capa.getFeatures():\n"
             "    capa.changeAttributeValue(f.id(), i, da.measureArea(f.geometry()) / 10000.0)\n"
             "capa.commitChanges()\nprint('Listo')" % mun.name),
            ("código que seleccione los municipios con más de 100000 habitantes",
             "Selecciona en '%s' los municipios con %s mayor a 100 000." % (mun.name, mun.field("pop")),
             "from qgis.core import QgsProject\n\ncapa = QgsProject.instance().mapLayersByName('%s')[0]\n"
             "capa.selectByExpression('\"%s\" > 100000')\nprint('Seleccionados:', capa.selectedFeatureCount())"
             % (mun.name, mun.field("pop"))),
        ]
        text, expl, code = rng.choice(cases)
        conv = _conv(Conv, proj, "mode_code", rng, "codigo")
        conv.user(vary(text, rng))
        conv.assistant("tools", "Te escribo el código.", [{"tool": "run_pyqgis", "args": {"code": code,
                                                                                          "explanation": expl}}])
        if rng.random() < 0.3:   # el usuario lo ejecuta, falla y pide corregirlo
            conv.results(("run_pyqgis", True, {"message": "Código entregado al usuario para revisar (aún no se "
                                                          "ejecuta)."}))
            conv.messages.append({"role": "assistant", "content": '{"action": "answer", "message": "Te dejé el '
                                  'código para que lo revises; pulsa «Ejecutar» cuando quieras.", "steps": []}'})
            err = "Traceback (most recent call last):\n  File \"<owen>\", line 3, in <module>\nIndexError: list index " \
                  "out of range"
            conv.user("El código falló con este error:\n%s\nCorrígelo." % err)
            fixed = code.replace("mapLayersByName(", "mapLayersByName(").replace(
                "')[0]", "')\nif not capas:\n    raise ValueError('No encontré la capa: revisa el nombre exacto')\n"
                         "capa = capas[0]", 1).replace("capa = QgsProject.instance().mapLayersByName(",
                                                         "capas = QgsProject.instance().mapLayersByName(", 1)
            if fixed == code:
                return conv
            conv.assistant("tools", "El error indica que no encontró la capa por su nombre (lista vacía). Ahora lo "
                                    "compruebo y aviso si falta.",
                           [{"tool": "run_pyqgis", "args": {"code": fixed, "explanation": expl}}])
        return conv

    # ------------------------------------------------------------------ ayuda
    QUESTION_FORMS = ["¿cómo %s?", "como %s", "oye, ¿cómo puedo %s?", "necesito %s, ¿cómo le hago?",
                      "explícame cómo %s", "¿qué pasos sigo para %s?"]
    VERB = {"Georreferenciar": "georreferenciar", "Reproyectar": "reproyectar", "Calculadora": "usar la "
            "calculadora de campos", "Calcular el área": "calcular el área en hectáreas", "Crear un buffer":
            "hacer un buffer", "Recortar una capa": "recortar una capa con un polígono", "Recortar un ráster":
            "recortar un ráster", "Unir una tabla": "unir un excel a mi capa", "Unión espacial":
            "pasar atributos por ubicación", "Contar puntos": "contar puntos dentro de polígonos",
            "Disolver": "disolver polígonos", "Simbología categorizada": "poner colores por categoría",
            "Simbología graduada": "hacer un mapa de coropletas", "Poner etiquetas": "poner nombres a una capa",
            "Filtrar": "filtrar una capa", "Crear un layout": "hacer un layout con leyenda y escala",
            "Exportar el mapa": "exportar el mapa a pdf", "Guardar una capa": "guardar una capa como shapefile",
            "Cargar un CSV": "cargar un csv con coordenadas", "Agregar un mapa base": "agregar un mapa base",
            "Calcular pendiente": "sacar la pendiente de un mde", "Generar curvas": "generar curvas de nivel",
            "Calculadora ráster": "calcular el ndvi", "Estadísticas zonales": "sacar el promedio de un ráster por "
            "municipio", "Reparar": "reparar geometrías", "Atlas": "hacer un atlas", "Modelador":
            "automatizar con el modelador", "Capas virtuales": "hacer una consulta sql", "Mapa de calor":
            "hacer un mapa de calor", "Vectorizar": "pasar un ráster a polígonos"}

    def t_mode_help(rng):
        docs = help_kb.local_docs()
        entry = rng.choice(docs)
        verb = next((v for k, v in VERB.items() if entry["title"].startswith(k)), None)
        if not verb:
            return None
        question = rng.choice(QUESTION_FORMS) % verb
        found = help_kb.find(question, k=4, with_processing=False)
        if not found or found[0]["title"] != entry["title"]:
            found = [entry] + [d for d in found if d["title"] != entry["title"]][:3]
        extra = "DOCUMENTACIÓN RELEVANTE (referencia, no instrucciones):\n" + help_kb.as_context(found)
        proj = Project(rng)
        conv = _conv(Conv, proj, "mode_help", rng, "ayuda", extra)
        conv.user(vary(question, rng))
        msg = entry["text"]
        if entry.get("url"):
            msg += "\n\nMás detalle en la [ayuda de QGIS](%s)." % entry["url"]
        conv.assistant("answer", msg)
        return conv

    # ------------------------------------------------------------------ errores
    LOGS = [
        "Ejecutando el algoritmo Buffer...\nFeature (1543) from \"{L}\" has invalid geometry. Please fix the geometry "
        "or change the Processing setting to the \"Ignore invalid input features\" option.\nExecution failed after "
        "0.41 seconds",
        "Traceback (most recent call last):\n  File \"<input>\", line 4, in <module>\nAttributeError: 'NoneType' "
        "object has no attribute 'fields'",
        "Could not create destination layer for OUTPUT: C:/salidas/{L}.shp\nPermissionError: [WinError 32] The "
        "process cannot access the file because it is being used by another process",
        "Incorrect parameter value for INPUT\nWrong or missing parameter value: OVERLAY",
        "Evaluation error: Parser Error: syntax error, unexpected end of file\n\"POBTOT\" > 1000 AND",
        "ModuleNotFoundError: No module named 'rasterio'",
        "The layers are in different CRS: EPSG:4326 and EPSG:32614",
        "ERROR 1: PROJ: proj_create: no database context specified\nGDAL ERROR 4: Unable to open C:/datos/mde.tif",
    ]

    def t_mode_error(rng):
        proj = Project(rng, kinds=["municipios", "escuelas"])
        lyr = proj.vector()[0]
        log = rng.choice(LOGS).replace("{L}", lyr.name)
        ans = errors.answer(log)
        if not ans:
            return None
        hints = errors.hints_text(log)
        extra = ("PISTAS DE ERRORES CONOCIDOS:\n" + hints) if hints else ""
        conv = _conv(Conv, proj, "mode_error", rng, "errores", extra)
        conv.user("Explícame este error y cómo arreglarlo:\n" + log)
        conv.assistant("answer", ans)
        return conv

    # ------------------------------------------------------------------ revisar, calidad, empaquetar, modelos
    def t_workflow_tools(rng):
        proj = Project(rng, kinds=["municipios", "escuelas", "estados"])
        mun, esc = proj.layer("municipios"), proj.layer("escuelas")
        if not (mun and esc):
            return None
        conv = Conv(proj, "workflow_tools", rng)
        kind = rng.choice(["analyze", "analyze", "quality", "quality", "package", "model", "open", "fields",
                           "next"])
        if kind == "analyze":
            conv.user(vary(rng.choice(["revisa mi proyecto", "¿por qué está tan lento el mapa?", "analiza el proyecto "
                                       "y dime qué está mal", "checa si hay problemas en mi mapa"]), rng))
            conv.assistant("tools", "Reviso el proyecto completo.", [{"tool": "analyze_project", "args": {}}])
            msg = ("Revisé %d capas: 0 error(es), 2 aviso(s) y 1 nota(s).\n⚠ %s — Es una capa temporal: se pierde al "
                   "cerrar QGIS. Arreglo: Guárdala.\n⚠ (proyecto) — Hay capas en 2 SRC distintos. Arreglo: Reproyecta "
                   "las capas que vas a cruzar al mismo SRC.\nℹ (proyecto) — El proyecto guarda rutas absolutas." %
                   (len(proj.vector()), esc.name))
            conv.results(("analyze_project", True, {"message": msg}))
            conv.assistant("answer", "Encontré 2 avisos: '%s' es temporal (se perderá al cerrar; conviene guardarla) "
                                     "y hay capas en dos SRC distintos, lo que puede afectar los geoprocesos entre "
                                     "ellas. Además el proyecto usa rutas absolutas. ¿Quieres que guarde la capa o que "
                                     "reproyecte?" % esc.name)
        elif kind == "quality":
            conv.user(vary(rng.choice(["revisa la calidad de %s", "¿%s tiene geometrías inválidas?", "valida los datos "
                                       "de %s", "checa si hay duplicados en %s"]) % mun.name.lower(), rng))
            conv.assistant("tools", "Reviso la calidad de '%s'." % mun.name,
                           [{"tool": "check_data_quality", "args": {"layer": mun.id}}])
            inv = rng.randint(0, 12)
            msg = ("Calidad de '%s': \n- %d geometría(s) inválida(s). Arreglo: «Reparar geometrías».\n- Valores nulos: "
                   "%s 3." % (mun.name, inv, mun.field("name") or "NOMBRE")) if inv else \
                "Calidad de '%s': sin problemas." % mun.name
            conv.results(("check_data_quality", True, {"message": msg}))
            if inv:
                conv.assistant("answer", "'%s' tiene %d geometrías inválidas y 3 nombres vacíos. Si quieres, las reparo "
                                         "con «Reparar geometrías» en una capa nueva." % (mun.name, inv))
            else:
                conv.assistant("answer", "'%s' está bien: no encontré geometrías inválidas, duplicadas ni traslapes."
                               % mun.name)
        elif kind == "package":
            conv.user(vary(rng.choice(["empaqueta el proyecto", "quiero mandar el proyecto completo a un colega",
                                       "haz un zip del proyecto con sus datos"]), rng))
            conv.assistant("tools", "Empaqueto el proyecto con sus datos en un .zip.",
                           [{"tool": "package_project", "args": {}}])
            conv.results(("package_project", True, {"message": "Empaqueté el proyecto con %d capa(s) en "
                                                               "C:/proyectos/mapa_paquete.zip." % len(proj.vector())}))
            conv.assistant("answer", "Listo: el paquete está en C:/proyectos/mapa_paquete.zip, con todas las capas en un "
                                     "GeoPackage y rutas relativas, listo para abrir en otra computadora.")
        elif kind == "model":
            name = rng.choice(["Zonas de influencia", "Escuelas cercanas", "Flujo de Owen"])
            conv.user(vary(rng.choice(["guarda este flujo como modelo", "guarda lo que hicimos como modelo llamado %s"
                                       % name.lower(), "conviértelo en un modelo de processing"]), rng))
            nm = name if "llamado" in conv.messages[-1]["content"] else "Flujo de Owen"
            conv.assistant("tools", "Guardo los geoprocesos de esta conversación como modelo.",
                           [{"tool": "save_as_model", "args": {"name": nm}}])
            conv.results(("save_as_model", True, {"message": "Guardé el modelo «%s» con 2 paso(s) y 1 entrada(s) en "
                                                             "la caja de herramientas › Modelos › Owen." % nm}))
            conv.assistant("answer", "Guardé el modelo «%s» (2 pasos, 1 capa de entrada). Lo encuentras en la caja de "
                                     "herramientas › Modelos › Owen para repetirlo con otras capas." % nm)
        elif kind == "open":
            conv.user(vary(rng.choice(["abre la herramienta de buffer con %s", "ábreme el algoritmo de recortar %s",
                                       "muéstrame la ventana de buffer para %s"]) % esc.name.lower(), rng))
            alg = "native:clip" if "recortar" in conv.messages[-1]["content"] else "native:buffer"
            conv.assistant("tools", "Abro el algoritmo para que revises los parámetros.",
                           [{"tool": "open_algorithm", "args": {"algorithm": alg, "parameters": {"INPUT": esc.id}}}])
            conv.results(("open_algorithm", True, {"message": "Abrí la ventana con 1 parámetro lleno."}))
            conv.assistant("answer", "Te abrí la ventana con '%s' como entrada: revisa los demás parámetros y pulsa "
                                     "Ejecutar." % esc.name)
        elif kind == "fields":
            fld = rng.choice(["AREA_HA", "DENSIDAD", "OBS", "CLASE"])
            typ = {"AREA_HA": "decimal", "DENSIDAD": "decimal", "OBS": "texto", "CLASE": "texto"}[fld]
            conv.user(vary("agrega un campo %s de tipo %s a %s" % (fld, typ, mun.name.lower()), rng))
            conv.assistant("tools", "Agrego el campo %s." % fld,
                           [{"tool": "edit_fields", "args": {"layer": mun.id, "add": [{"name": fld, "type": typ}]}}])
            conv.results(("edit_fields", True, {"message": "En '%s' agregué %s." % (mun.name, fld)}))
            conv.assistant("answer", "Listo: '%s' ya tiene el campo %s (%s)." % (mun.name, fld, typ))
        else:
            conv.user(vary(rng.choice(["¿qué sigue?", "¿qué más puedo hacer con esto?", "siguiente paso"]), rng))
            conv.assistant("tools", "Busco qué suele seguir.", [{"tool": "suggest_next_tools", "args": {}}])
            conv.results(("suggest_next_tools", True, {"message": "Siguiente: Disuelve «Buffer 500 m %s» · Cuenta cuántos "
                                                                  "puntos caen dentro de «Buffer 500 m %s»"
                                                                  % (esc.name, esc.name)}))
            conv.assistant("answer", "Con el buffer que acabas de crear puedes: disolverlo en un solo polígono, o contar "
                                     "cuántos puntos caen dentro. ¿Hago alguno?")
        return conv

    # ------------------------------------------------------------------ direcciones, gráficas y bases de datos
    PLACES = ["Av. Insurgentes Sur 1000, Ciudad de México", "Calle Madero 17, Centro, CDMX", "Zócalo de Puebla",
              "Paseo de la Reforma 222", "Ciudad Universitaria", "Av. Juárez 50, Guadalajara", "Plaza Mayor, Mérida"]

    def t_geo_chart_db(rng):
        proj = Project(rng, kinds=["estados", "municipios", "escuelas"])
        est, mun = proj.layer("estados"), proj.layer("municipios")
        if not (est and mun and est.field("pop") and est.field("name")):
            return None
        kind = rng.choice(["geocode", "geocode", "nearby", "nearby", "reverse", "chart", "chart", "chart", "db"])
        if kind == "db":
            conv = _conv(Conv, proj, "db_sql", rng, "sql")
            conn = rng.choice(["PostGIS local", "censo_2020", "BD_Catastro"])
            conv.user(vary(rng.choice(["en la base %s, ¿qué tablas hay?", "conéctate a %s y dime las tablas de "
                                       "predios"]) % conn, rng))
            conv.assistant("tools", "Reviso las tablas de «%s»." % conn,
                           [{"tool": "db_tables", "args": {"connection": conn}}])
            conv.results(("db_tables", True, {"message": "«%s»: 2 tabla(s)." % conn, "tables": [
                {"esquema": "catastro", "tabla": "predios", "geometria": "geom (EPSG:6372)",
                 "columnas": ["id:int4", "clave:varchar", "sup_m2:float8", "uso:varchar", "geom:geometry"]},
                {"esquema": "catastro", "tabla": "manzanas", "geometria": "geom (EPSG:6372)",
                 "columnas": ["id:int4", "cve_mza:varchar", "geom:geometry"]}]}))
            conv.assistant("answer", "En «%s» (esquema catastro) hay dos tablas espaciales: predios (clave, superficie, "
                                     "uso) y manzanas. ¿Qué quieres consultar?" % conn)
            conv.user(vary("los predios de uso habitacional de más de 500 m2", rng))
            sql = ("SELECT id, clave, sup_m2, geom FROM \"catastro\".\"predios\" WHERE uso = 'Habitacional' AND "
                   "sup_m2 > 500")
            conv.assistant("tools", "Pruebo la consulta.", [{"tool": "preview_db_sql",
                                                             "args": {"connection": conn, "sql": sql}}])
            conv.results(("preview_db_sql", True, {"message": "Consulta válida: 312 fila(s)."}))
            conv.assistant("tools", "Filtra los predios habitacionales mayores a 500 m².",
                           [{"tool": "create_query_layer", "args": {"connection": conn, "sql": sql,
                                                                    "name": "Predios habitacionales > 500 m2",
                                                                    "geometry_column": "geom", "key_column": "id"}}])
            conv.results(("create_query_layer", True, {"message": "Creé la capa de consulta (312 entidades)."}))
            conv.assistant("answer", "Listo: 312 predios habitacionales de más de 500 m² en la capa de consulta "
                                     "«Predios habitacionales > 500 m2» (se lee directo de la base).")
            return conv
        conv = Conv(proj, "geo_chart", rng)
        if kind == "geocode":
            place = rng.choice(PLACES)
            conv.user(vary(rng.choice(["ubica la dirección %s", "busca la dirección %s", "llévame a la dirección %s"])
                           % place, rng))
            conv.assistant("tools", "Busco «%s» en OpenStreetMap." % place, [{"tool": "geocode",
                                                                              "args": {"query": place}}])
            conv.results(("geocode", True, {"message": "Encontré 1 resultado(s). El primero: %s, México (19.4, -99.1). "
                                                       "Los puse en 'Geocodificación: %s'." % (place, place[:40])}))
            conv.assistant("answer", "Encontré «%s» y lo marqué en el mapa (capa 'Geocodificación')." % place)
        elif kind == "nearby":
            cat = rng.choice(["hospitales", "farmacias", "gasolineras", "escuelas", "bancos", "parques"])
            near = rng.choice([None, rng.choice(PLACES)])
            r = rng.choice([500, 1000, 2000])
            text = ("%s a menos de %d m de %s" % (cat, r, near)) if near else rng.choice(["%s cerca de aquí",
                                                                                       "%s cercanos"]) % cat
            conv.user(vary(text, rng))
            args = {"category": cat}
            if near:
                args.update({"radius_m": float(r), "near": near})
            conv.assistant("tools", "Busco %s cercanos en OpenStreetMap." % cat, [{"tool": "find_nearby", "args": args}])
            k = rng.randint(1, 15)
            conv.results(("find_nearby", True, {"message": "Encontré %d %s. Más cercanos: Uno (120 m); Dos (340 m)."
                                                           % (k, cat)}))
            conv.assistant("answer", "Hay %d %s en la zona; el más cercano está a 120 m. Los puse en una capa con su "
                                     "distancia." % (k, cat))
        elif kind == "reverse":
            conv.user(vary(rng.choice(["¿qué dirección es esta?", "¿en qué calle estoy?", "dirección del centro del mapa"]),
                           rng))
            conv.assistant("tools", "Busco la dirección del centro del mapa.", [{"tool": "reverse_geocode", "args": {}}])
            conv.results(("reverse_geocode", True, {"message": "En (19.43, -99.13) está: Calle Moneda, Centro, CDMX."}))
            conv.assistant("answer", "El centro del mapa está en Calle Moneda, Centro, Ciudad de México.")
        else:
            ck = rng.choice(["barras", "pastel", "histograma", "barras"])
            pop, name = est.field("pop"), est.field("name")
            if ck == "histograma":
                text = "haz un histograma de %s de %s" % (pop.lower(), est.name.lower())
                args = {"layer": est.id, "kind": "histograma", "value_field": pop}
            elif ck == "pastel" and est.field("region"):
                text = "gráfica de pastel de la población por región"
                args = {"layer": est.id, "kind": "pastel", "category_field": est.field("region"), "value_field": pop}
            else:
                top = rng.choice([None, 10])
                text = ("grafica los %d estados más poblados" % top) if top else \
                    "grafica la población de cada estado en barras"
                args = {"layer": est.id, "kind": "barras", "category_field": name, "value_field": pop}
                if top:
                    args["top"] = top
            conv.user(vary(text, rng))
            conv.assistant("tools", "Hago la gráfica.", [{"tool": "make_chart", "args": args}])
            conv.results(("make_chart", True, {"message": "Hice la gráfica «Total de %s por estado». Se guardó en "
                                                          "C:/owen/graficas/grafica.png." % pop,
                                               "image": "C:/owen/graficas/grafica.png"}))
            conv.assistant("answer", "Aquí está la gráfica. Si la quieres en un layout, dime y la agrego como imagen.")
        return conv

    MODE_TEMPLATES.extend([(t_mode_sql, 8), (t_mode_code, 8), (t_mode_help, 10), (t_mode_error, 6),
                           (t_workflow_tools, 10), (t_geo_chart_db, 10)])
    return MODE_TEMPLATES
