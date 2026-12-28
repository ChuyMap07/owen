"""Batería real (C2 del diagnóstico): ~30 peticiones típicas de punta a punta en el QGIS del usuario.

A diferencia del Autoexamen (que sólo mira qué responde el modelo, sin ejecutar nada), aquí cada petición pasa por
el camino del chat SIN modelo (reglas + traducción de en/pt/fr) y sus herramientas se EJECUTAN de verdad con los
datos ya descargados: cartas de INEGI, estaciones del SMN, cartas del SGM y hojas de otros países. Así se ve, antes
de cada entrega, si algo se rompió en QGIS (no sólo en las pruebas del contenedor).

Cuidado con el proyecto del usuario: al terminar se quitan las capas y los layouts que creó la batería y se
regresa la extensión del mapa y la capa activa (salvo `keep=True`). Las capas que ya estaban no se tocan: los
estilos sólo se aplican a capas que cargó la misma batería.

Uso: botón «Batería real» en Configuración › Avanzado, o desde la consola de Python de QGIS:

    from owen.core import bateria_real
    bateria_real.start(iface)          # corre en segundo plano; el informe queda en bateria_real.last_report
"""

import json
import os
import re
import time

# (grupo, idioma, petición, herramienta esperada en el plan o None = las reglas NO deben actuar, necesita)
# «{capa:TEXTO}» se cambia por el nombre de la capa más reciente (creada por la batería) que contiene TEXTO.
# «necesita»: inegi:CLAVE, smn:ESTACION, sgm:CLAVE, pais:HOJA → si falta ese dato descargado, el caso se salta.
CASES = [
    ("INEGI", "es", "¿qué cartas tengo descargadas?", "list_inegi_downloads", ""),
    ("INEGI", "es", "muestra el índice de cartas", "show_inegi_index", ""),
    ("INEGI", "es", "carga las curvas de nivel de {inegi}", "load_inegi_layers", "inegi"),
    ("INEGI", "en", "load the roads of chart {inegi}", "load_inegi_layers", "inegi"),
    ("SMN", "es", "muestra las estaciones climatológicas de Tamaulipas", "show_smn_stations", "smn_catalogo"),
    ("Clima", "es", "haz el climograma de la estación {smn}", "make_climograph", "smn"),
    ("Clima", "pt", "qual é o clima da estação {smn}?", "classify_climate", "smn"),
    ("SGM", "es", "muestra el índice de cartas geológicas", "show_sgm_index", ""),
    ("SGM", "es", "carga los contactos de {sgm}", "load_sgm_layers", "sgm"),
    ("SGM", "es", "carga las estructuras de {sgm}", "load_sgm_layers", "sgm"),
    ("Países", "es", "¿qué hojas de Perú tengo descargadas?", "list_country_downloads", ""),
    ("Países", "fr", "charge les courbes de niveau de la feuille {pais} du Pérou", "load_country_layers", "pais"),
    ("Marco", "es", "¿qué estados y municipios tengo descargados?", "list_marco_downloads", ""),
    ("Marco", "es", "descarga los municipios de {marco}", "download_marco_geo", "marco"),
    ("Marco", "en", "download the states of {marco}", "download_marco_geo", "marco"),
    ("Censo", "es", "población por municipio de {marco}", "download_census", "marco"),
    ("Censo", "es", "¿qué datos del censo tengo descargados?", "list_census_downloads", ""),
    ("Uso de suelo", "es", "¿qué uso de suelo tengo descargado?", "list_land_use_downloads", ""),
    ("CONABIO", "es", "descarga las ecorregiones de la carta {inegi}", "download_conabio", "inegi"),
    ("Mundo", "es", "descarga Copernicus DEM de la carta {inegi}", "download_copernicus_dem", "inegi"),
    ("Mundo", "es", "descarga WorldCover de la carta {inegi}", "download_worldcover", "inegi"),
    ("Mundo", "es", "descarga Sentinel-2 de {inegi} entre 2025-01-01 y 2025-04-30", "download_sentinel2", "inegi"),
    ("CEM", "es", "¿qué recortes del CEM tengo descargados?", "list_cem_downloads", ""),
    # Variantes (2.38.0): otras formas de pedir lo mismo, con faltas de ortografía y en otros idiomas
    ("Variantes", "es", "carga las curvs de nivel de {inegi}", "load_inegi_layers", "inegi"),
    ("Variantes", "es", "quiero las curvas de nivel de la última carta", "load_inegi_layers", "inegi"),
    ("Variantes", "es", "agrégame los ríos de {inegi}", "load_inegi_layers", "inegi"),
    ("Variantes", "es", "bájame los municpios de {marco}", "download_marco_geo", "marco"),
    ("Variantes", "pt", "baixe os municípios de {marco}", "download_marco_geo", "marco"),
    ("Variantes", "fr", "télécharge les communes de {marco}", "download_marco_geo", "marco"),
    ("Variantes", "es", "mapa de viviendas sin agua por municipio de {marco}", "download_census", "marco"),
    ("Variantes", "en", "population by municipality of {marco}", "download_census", "marco"),
    ("Variantes", "es", "poblacion indigena por municipo de {marco}", "download_census", "marco"),
    ("Variantes", "es", "¿qué capas de CONABIO tengo descargadas?", "list_conabio_downloads", ""),
    ("Variantes", "en", "download the ecoregions of chart {inegi}", "download_conabio", "inegi"),
    ("Variantes", "es", "dame las regiones terrestres prioritarias de {marco}", "download_conabio", "marco"),
    ("Variantes", "es", "ponme las areas naturales protejidas de {marco}", "download_conabio", "marco"),
    ("Variantes", "en", "what land use do I have downloaded?", "list_land_use_downloads", ""),
    # Mapas de población de México (2.39.0): datos dentro del complemento, sin Internet
    ("Población MX", "es", "Población absoluta y relativa, 2020 (escala: estatal)", "make_population_map", ""),
    ("Población MX", "es", "Pirámide de población, 2020 (pirámide nacional)", "make_population_map", ""),
    ("Población MX", "es", "mapa de hablantes de lengua indígena por municipio", "make_population_map", ""),
    ("Población MX", "es", "saldo neto migratorio por estado", "make_population_map", ""),
    ("Población MX", "en", "population pyramid of Jalisco", "make_population_map", ""),
    ("Población MX", "es", "mapa de viviendas con internet de México por estado", "make_population_map", ""),
    ("Población MX", "es", "crecimiento de la población de Jalisco y Colima por municipio", "make_population_map", ""),
    # Sismos del SSN (2.41.0): se bajan en segundos (RSS del SSN, EMSC)
    ("Sismos", "es", "los sismos de hoy", "download_ssn_quakes", ""),
    ("Sismos", "es", "sismos de Colima de 2024 de magnitud 4 o más y haz un mapa de densidad", "download_ssn_quakes", ""),
    ("Sismos", "es", "haz el perfil de profundidad de los sismos", "make_quake_map", ""),
    ("Sismos", "es", "resume los sismos y dime qué me recomiendas", "quake_summary", ""),
    ("Sismos", "en", "earthquakes of Oaxaca in 2023 magnitude greater than 5", "download_ssn_quakes", ""),
    ("Sismos", "es", "¿qué sismos tengo descargados?", "list_ssn_downloads", ""),
    # Estudio de ubicación (2.59.0): usa el Censo del estado si ya está descargado y OpenStreetMap
    ("Sitios", "es", "¿dónde conviene poner una clínica en Colima, Colima?", "site_study", ""),
    ("Sitios", "es", "ahora con más peso a la población", "site_study", ""),
    # Trazo de carreteras y vías férreas (2.71.0): terreno de Copernicus y cruces de OpenStreetMap
    ("Trazo", "es", "¿qué pide la norma para una carretera tipo B a 90 km/h?", "route_standards", ""),
    ("Trazo", "es", "traza una carretera tipo C de Comala, Colima a Cuauhtémoc, Colima a 60 km/h", "design_route", ""),
    ("Trazo", "es", "ahora como vía férrea de carga", "design_route", ""),
    # Geomorfología de cuencas en Excel (2.75.0)
    ("Cuencas", "es", "dame la plantilla de Excel de geomorfología de cuencas", "basin_geomorphology", ""),
    # Simbología avanzada (2.80.0)
    ("Simbología", "es", "haz un mapa de {capa:Municipios} en punto de cruz", "design_map", ""),
    ("Simbología", "es", "haz un mapa de {capa:Municipios} como si se despegara del papel", "design_map", ""),
    ("Simbología", "es", "abre la simbología avanzada", "open_symbology", ""),
    ("Simbología", "es", "aplica el efecto acuarela a la capa «{capa:Municipios}»", "apply_symbol_recipe", ""),
    # Escenas 3D (2.72.0): terreno de Copernicus; en QGIS anterior a la 3.42 se abre como página web
    ("Escena 3D", "es", "muéstrame el Volcán de Colima en 3D", "view_3d", ""),
    ("Escena 3D", "es", "ahora desde el norte", "view_3d", ""),
    ("Escena 3D", "es", "haz terrazas apiladas en la escena 3D cada 200 m", "relief_3d", ""),
    ("Escena 3D", "es", "guarda la escena 3D para Blender", "export_3d", ""),
    # Laboratorio de SIG 1 (2.42.0): ejercicios de clase con los sismos que bajó la batería (otros datos)
    ("Laboratorio", "es", "selecciona los {capa:Sismos} con magnitud entre 4.5 y 6", "select_features", ""),
    ("Laboratorio", "es", "resalta en amarillo las filas de {capa:Sismos} cuya magnitud sea mayor a 5",
     "set_conditional_format", ""),
    ("Laboratorio", "es", "haz que {capa:Sismos} sólo se vea entre 1:5 000 000 y 1:50 000", "set_scale_visibility", ""),
    ("Laboratorio", "es", "haz una tabla dinámica de {capa:Sismos} con estado en filas y clase_prof en columnas",
     "pivot_table", ""),
    ("Laboratorio", "es", "haz una gráfica de barras apiladas de {capa:Sismos} por estado y clase_prof", "make_chart", ""),
    ("Laboratorio", "es", "pon la tabla {capa:Resumen} en el layout con título Sismos por estado y fuente SSN",
     "add_layout_table", ""),
    ("Laboratorio", "es", "haz una densidad kernel de {capa:Sismos} con radio de 30 km y píxel de 2 km",
     "kernel_density", ""),
    ("Laboratorio", "es", "reclasifica la {capa:Densidad Kernel} en 5 clases", "reclassify_raster", ""),
    ("Laboratorio", "es", "poligoniza la {capa:reclasificado}", "raster_to_polygons", ""),
    ("CEM", "es", "descarga el MDE de la carta {inegi}", "download_cem", "cem"),
    ("Mundo", "es", "filtra {capa:WDPA} para el país PER", "download_biodiversity", ""),
    ("Mundo", "es", "descarga calles OSM de {capa:Cuenca}", "download_osm", ""),
    ("Mundo", "es", "descarga aves de GBIF de {capa:Cuenca}", "download_biodiversity", ""),
    ("Mundo", "es", "¿qué datos hay de población en esta vista?", "find_data_sources", ""),
    ("Mundo", "es", "compara WorldPop con HRSL", "compare_data_sources", ""),
    ("Mundo", "es", "¿cuánta gente vive a 3 km de 26.08, -98.28?", "download_world_data", ""),
    ("Mundo", "es", "cobertura del suelo a 5 km de 26.08, -98.28 entre 2017 y 2024", "download_world_data", ""),
    ("Mundo", "es", "luz nocturna a 20 km de 26.08, -98.28", "download_world_data", ""),
    ("Mundo", "es", "descarga las farmacias de Overture a 3 km de 26.08, -98.28", "download_world_data", ""),
    ("Mundo", "es", "descarga los departamentos de Colombia", "download_world_data", ""),
    ("Mundo", "en", "forest loss within 20 km of 17.5, -91.98", "download_world_data", ""),
    ("Mundo", "es", "conecta http://geoportal.conabio.gob.mx/geoservices/wfs", "connect_data_service", ""),
    ("Informes", "es", "haz un informe en Word de la capa {capa:Sismos}", "write_report", ""),
    ("Informes", "es", "revisa las cifras del informe", "check_report", ""),
    ("Informes", "es", "¿qué has hecho en este proyecto?", "work_log", ""),
    ("CAD", "es", "¿qué trae «{plano}»?", "inspect_file", "plano"),
    ("CAD", "es", "abre «{plano}» en UTM 14N con los contornos cerrados en polígonos", "open_cad", "plano"),
    ("Estilo", "es", "muéstrame paletas de Wada con azules", "find_color_palettes", ""),
    ("Estilo", "es", "aplica la combinación 120 de Wada a {capa:Contactos}", "apply_color_palette", "sgm"),
    ("Estilo", "es", "pinta la capa {capa:Curvas} de café", "set_layer_color", "inegi"),
    ("Estilo", "es", "etiqueta la capa {capa:Curvas} con el campo {campo:Curvas}", "set_labels", "inegi"),
    ("Consulta", "es", "¿cuántos elementos tiene la capa {capa:Curvas}?", "inspect_layer", "inegi"),
    ("Vista", "es", "haz zoom a la capa {capa:Contactos}", "zoom_to_layer", "sgm"),
    ("Layout", "es", "crea un layout carta horizontal con título, leyenda, escala y norte", "design_map", ""),
    ("Layout", "es", "hazme un mapa bonito estilo oscuro para redes", "design_map", ""),
    ("Layout", "es", "pinta la capa {capa:Contactos} con colores pastel", "apply_pastel_colors", "sgm"),
    ("Layout", "es", "haz un mapa estilo recorte de papel", "design_map", ""),
    ("Layout", "es", "haz un mapa como los de John Nelson", "design_map", ""),
    ("Layout", "es", "quiero un mapa tipo Tierra Media de esta zona", "design_map", ""),
    ("Layout", "es", "haz un mapa de la capa {capa:Sismos} desde el polo sur con barras por año", "design_map", ""),
    ("Animación", "es", "haz un gif de {capa:Sismos} por mes estilo oscuro", "make_time_animation", ""),
    ("Animación", "es", "¿qué capas puedo animar?", "list_time_layers", ""),
    ("Layout", "es", "quiero un mapa oscuro con la combinación 45 de Wada", "design_map", ""),
    ("Layout", "fr", "fais une belle carte avec des couleurs de Wada vertes", "design_map", ""),
    ("Mapas", "es", "¿qué mapas tengo en el proyecto?", "list_maps", "mapas"),
    ("Mapas", "es", "crea un mapa nuevo llamado Prueba de Owen", "manage_map", "mapas"),
    ("Mapas", "es", "abre el mapa 1", "show_maps", "mapas"),
    ("Mapas", "es", "pon los mapas lado a lado", "show_maps", "mapas"),
    ("Mapas", "es", "cierra las vistas de al lado", "show_maps", "mapas"),
    ("Mapas", "es", "haz un layout con todos los mapas", "create_maps_layout", "mapas"),
    ("Atlas", "es", "haz un mapa por cada municipio de Colima, sólo Tecomán y Manzanillo", "create_atlas", ""),
    ("Atlas", "es", "mapas de los 3 municipios más poblados de Colima en estilo oscuro", "create_atlas", ""),
    ("Atlas", "es", "hazme un dashboard de población de Colima por municipio", "create_dashboard", ""),
    ("Atlas", "en", "make a dashboard of the municipalities of Colima", "create_dashboard", ""),
    ("Layout", "es", "haz un mapa con norma con mapa de ubicación", "create_normed_layout", ""),
    ("Práctica", "es", "arma una práctica de pendientes con la carta {inegi}", "download_inegi_charts", "inegi"),
    ("Censos", "es", "descarga el censo 2022 de Brasil por estados", "download_census_country", ""),
    ("Censos", "es", "descarga censo Chile 2024 por comunas de región 13", "download_census_country", ""),
    ("Censos", "es", "descarga censo de Colombia 2018 por departamentos", "download_census_country", ""),
    ("Revisor", "es", "revisa mi mapa", "review_map", ""),
    ("Revisor", "en", "add what is missing to my layout", "fix_map", ""),
    ("Clase", "es", "activa el modo clase", "set_class_mode", ""),
    ("Clase", "es", "¿cómo lo hago a mano?", "explain_last_steps", ""),
    ("Clase", "fr", "désactive le mode classe", "set_class_mode", ""),
    ("Recetas", "es", "¿qué recetas hay?", "list_recipes", ""),
    ("Recetas", "es", "hazme el mapa base de la carta {inegi}", "load_inegi_layers", "inegi"),
    ("Control", "es", "descarga las estaciones de bomberos", None, ""),
    ("Control", "es", "¿qué es un DEM?", None, ""),
    ("Procedimientos", "es", "mis procedimientos", "list_procedures", ""),
    ("Control", "es", "hola owen", None, ""),          # 18-dic: un saludo tumbaba el chat (regla con error)
    ("Cambios", "es", "compara con satélite los cambios de la carta {inegi} entre 2019 y 2024", "satellite_change", ""),
    ("Prospección", "es", "busca zonas con potencial minero en la carta {inegi}", "mineral_targets", ""),
    ("Prospección", "es", "busca zonas parecidas a los sitios con oro conocidos en la carta {sgm}", "gold_targets", ""),
    ("Prospección", "es", "usa el modelo de oro en la carta {sgm} con las zonas de alteración", "gold_targets", ""),
    ("Cambios", "es", "crea puntos para revisar los cambios", "change_check_points", ""),
]

last_report = None       # texto del último informe
state = {"running": False, "results": [], "i": 0}


def _sample_drawing():
    """Un DXF mínimo (dos predios cerrados y un texto) para probar que se abre y se ordena un plano de CAD."""
    from . import settings
    def poly(x):
        corners = [(x, 0), (x + 20, 0), (x + 20, 30), (x, 30)]
        return "0\nLWPOLYLINE\n8\nPREDIOS\n90\n4\n70\n1\n" + "".join("10\n%d\n20\n%d\n" % (485000 + a, 2160000 + b) for a, b in corners)
    path = os.path.join(settings.data_dir(), "bateria_real", "plano_prueba.dxf")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="ascii") as fh:
            fh.write("0\nSECTION\n2\nENTITIES\n" + poly(0) + poly(20) +
                     "0\nTEXT\n8\nTEXTOS\n10\n485005\n20\n2160010\n40\n2.5\n1\nLOTE 1\n0\nENDSEC\n0\nEOF\n")
    except OSError:
        return None
    return path


def _tabs():
    """¿Están encendidos los mapas con pestañas?"""
    from . import maps
    return "sí" if maps.manager() is not None else None


def _data(tools):
    """Qué hay descargado: la carta, estación, carta geológica y hoja más recientes."""
    from . import countries, inegi, settings, sgm, smn
    folder = settings.download_dir()
    out = {"inegi": None, "smn": None, "smn_catalogo": False, "sgm": None, "pais": None, "marco": None, "cem": None,
           "plano": _sample_drawing(), "mapas": _tabs()}
    if not folder or not os.path.isdir(folder):
        return out
    try:
        charts = inegi.downloaded(folder)
        out["inegi"] = inegi.latest(charts) or (charts[0]["code"] if charts else None)
    except Exception:  # noqa: BLE001
        pass
    try:
        line = smn.context_line(folder) or ""
        out["smn_catalogo"] = "catálogo descargado" in line
        m = re.search(r"la más reciente: (\d+)", line)
        got = smn.downloaded_stations(folder)
        base = os.path.join(folder, smn.FOLDER)

        def normals(code):       # el climograma y el clima necesitan normales (nor9120_…, nor8110_…)
            try:
                return any(f.lower().startswith("nor") for f in os.listdir(os.path.join(base, code)))
            except OSError:
                return False
        pick = [m.group(1)] if m else []
        pick += sorted(got, key=lambda c: -os.path.getmtime(os.path.join(base, c)))
        out["smn"] = next((c for c in pick if normals(c)), None)
    except Exception:  # noqa: BLE001
        pass
    try:
        last = sgm.latest(folder)
        out["sgm"] = last["clave"] if last else None
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import marco
        got = marco.downloaded(folder)
        if got:
            states = [d for d in got if d.get("cve") != "00"]     # el nacional no es un estado
            out["marco"] = max(states, key=lambda d: d["time"])["name"] if states else None
    except Exception:  # noqa: BLE001
        pass
    try:          # el CEM nacional ya descomprimido (sin él, el recorte bajaría ~9 GB)
        from . import cem
        base = os.path.join(folder, cem.FOLDER)
        for slug in (os.listdir(base) if os.path.isdir(base) else []):
            if cem.local_source(folder, {"slug": slug}):
                out["cem"] = slug
    except Exception:  # noqa: BLE001
        pass
    try:
        sheets = countries.downloaded(folder, "pe")
        if sheets:
            out["pais"] = max(sheets, key=lambda i: i.get("time") or 0)["code"]
    except Exception:  # noqa: BLE001
        pass
    return out


def _fill(text, data, created, project):
    """Cambia {inegi}, {capa:Curvas}, {campo:Curvas}… por los valores reales; None si falta algo."""
    def layer_of(word):
        # Primero la capa cuyo nombre EMPIEZA con la palabra: «{capa:Sismos}» no debe tomar «Resumen Sismos…»
        # (la tabla dinámica que crea otra prueba), cuyo nombre confunde a las reglas.
        w = word.lower()
        layers = [project.mapLayer(lid) for lid in reversed(created)]
        layers = [lay for lay in layers if lay is not None]
        for lay in layers:
            if lay.name().lower().startswith(w):
                return lay
        for lay in layers:
            if w in lay.name().lower():
                return lay
        return None

    def rep(m):
        key = m.group(1)
        if key.startswith("capa:"):
            lay = layer_of(key[5:])
            return lay.name() if lay else None
        if key.startswith("campo:"):
            lay = layer_of(key[6:])
            if lay is None or not hasattr(lay, "fields"):
                return None
            names = [f.name() for f in lay.fields()]
            pref = [n for n in names if re.search(r"altur|elev|cota|valor", n, re.I)]
            return (pref or [n for n in names if n.lower() not in ("fid", "id", "carta")] or [None])[0]
        return data.get(key)

    missing = []

    def safe(m):
        v = rep(m)
        if not v:
            missing.append(m.group(1))
            return m.group(0)
        return str(v)
    out = re.sub(r"\{([a-z_]+(?::[^}]+)?)\}", safe, text)
    return (None, missing) if missing else (out, [])


def _context(tools):
    try:
        ctx = tools.project_context(max_layers=1000)
    except Exception as exc:  # noqa: BLE001
        ctx = "(no se pudo leer el proyecto: %s)" % exc
    return ctx


def run_case(tools, case, data, created):
    """Una petición de punta a punta. Devuelve un dict con el resultado."""
    from ..providers.hybrid import HybridProvider
    from ..providers.rules import RulesProvider
    from ..tools.registry import ToolError
    from . import checks
    from .schema import parse_response
    group, lang, raw, want, needs = case
    res = {"grupo": group, "idioma": lang, "peticion": raw, "esperada": want, "ok": False, "pasos": [],
           "segundos": 0.0, "nota": ""}
    if needs and not data.get(needs):
        res.update(estado="SALTADO", nota="no hay datos descargados de %s" % needs)
        return res
    text, missing = _fill(raw, data, created, tools.project)
    if text is None:
        res.update(estado="SALTADO", nota="falta %s (¿falló un caso anterior?)" % ", ".join(missing))
        return res
    res["peticion"] = text
    t0 = time.time()
    provider = HybridProvider(RulesProvider(), None)
    provider.reply_lang = lang
    ctx = _context(tools)
    provider.full_context = ctx
    messages = [{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + ctx},
                {"role": "user", "content": text}]
    try:
        out = provider.chat(messages)
        reply = parse_response(out, tools.registry.names())
        from .schema import Step
        from .toolset import expand       # recetas y herramientas generales → pasos de siempre (como en el chat)
        reply.steps = [Step(t, a) for st in reply.steps for t, a in expand(st.tool, st.args, tools.registry)]
    except Exception as exc:  # noqa: BLE001
        res.update(estado="FALLA", nota="las reglas no respondieron: %s" % exc, segundos=time.time() - t0)
        return res
    tools_in_plan = [s.tool for s in reply.steps]
    if want is None:
        good = not reply.steps
        res.update(ok=good, estado="OK" if good else "FALLA", segundos=time.time() - t0,
                   nota="no actúa (bien)" if good else "actuó con %s y no debía" % ", ".join(tools_in_plan))
        return res
    if want not in tools_in_plan:
        res.update(estado="FALLA", segundos=time.time() - t0,
                   nota="plan %s, se esperaba %s (%s)" % (tools_in_plan or reply.action, want,
                                                         (reply.message or "")[:160]))
        return res
    mine = {i: lay.name() for i, lay in tools.project.mapLayers().items() if i not in created}
    for step in reply.steps:
        if tools.registry.risk_of(step.tool) == "edit":
            touched = [mine.get(v) or v for v in step.args.values()
                       if isinstance(v, str) and (v in mine or v in mine.values())]
            act = tools.iface.activeLayer()
            if "capa activa" in step.args.values() and act is not None and act.id() in mine:
                touched.append(act.name())
            if touched:
                res.update(estado="FALLA", segundos=time.time() - t0,
                           nota="no lo ejecuto: %s cambiaría tu capa «%s»" % (step.tool, touched[0]))
                return res
    warnings = []
    for step in reply.steps:
        s0 = time.time()
        before_ids = set(tools.project.mapLayers())
        try:
            problem = checks.pre_check(step, tools)
            if problem:
                raise ToolError(problem)
            before = len(tools.result_order)
            result = tools.registry.execute(step.tool, step.args)
            warn = checks.post_check(step, result, tools, tools.result_order[before:])
            if warn:
                warnings.append(warn)
            msg = result.get("message", "") if isinstance(result, dict) else str(result or "")
            res["pasos"].append({"tool": step.tool, "ok": True, "s": round(time.time() - s0, 1),
                                 "mensaje": msg[:300]})
        except Exception as exc:  # noqa: BLE001 - se informa y se sigue con el siguiente caso
            res["pasos"].append({"tool": step.tool, "ok": False, "s": round(time.time() - s0, 1),
                                 "mensaje": str(exc)[:300]})
            res.update(estado="FALLA", nota="%s: %s" % (step.tool, exc), segundos=time.time() - t0)
            created.extend(i for i in tools.project.mapLayers() if i not in before_ids)
            return res
        created.extend(i for i in tools.project.mapLayers() if i not in before_ids)
    try:                        # para «¿cómo lo hago a mano?» (modo clase), como en el chat
        from . import teach
        teach.remember([s.to_dict() for s in reply.steps], [s.tool for s in reply.steps])
    except Exception:  # noqa: BLE001
        pass
    res.update(ok=not warnings, estado="AVISO" if warnings else "OK", segundos=time.time() - t0,
               nota=" ".join(warnings))
    return res


def report(results, data, started):
    lines = ["Batería real de Owen — %s" % time.strftime("%Y-%m-%d %H:%M", time.localtime(started))]
    try:
        from . import settings
        meta = os.path.join(os.path.dirname(os.path.dirname(__file__)), "metadata.txt")
        ver = re.search(r"^version=(.+)$", open(meta, encoding="utf-8").read(), re.M)
        lines.append("Versión %s · carpeta de descargas %s" % (ver.group(1) if ver else "?", settings.download_dir()))
    except Exception:  # noqa: BLE001
        pass
    lines.append("Datos usados: carta INEGI %s, estación %s, carta SGM %s, hoja de Perú %s" % (
        data.get("inegi") or "—", data.get("smn") or "—", data.get("sgm") or "—", data.get("pais") or "—"))
    lines.append("")
    count = {}
    for i, r in enumerate(results, 1):
        count[r["estado"]] = count.get(r["estado"], 0) + 1
        lines.append("%2d. [%s] %s (%s) «%s» — %.1f s" % (i, r["estado"], r["grupo"], r["idioma"], r["peticion"],
                                                        r["segundos"]))
        for p in r["pasos"]:
            lines.append("      %s %s (%.1f s) %s" % ("✓" if p["ok"] else "✗", p["tool"], p["s"], p["mensaje"][:160]))
        if r["nota"]:
            lines.append("      → " + r["nota"][:300])
    lines.append("")
    lines.append("Resumen: " + ", ".join("%s %d" % (k, v) for k, v in sorted(count.items())) +
                 " · %.0f s en total" % (time.time() - started))
    return "\n".join(lines)


def _save(text):
    try:
        from . import settings
        folder = os.path.join(settings.data_dir(), "bateria_real")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "bateria_real_%s.txt" % time.strftime("%Y%m%d_%H%M"))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path
    except Exception:  # noqa: BLE001
        return None


def _cleanup(tools, created, layouts_before, snapshot):
    project = tools.project
    if "class_mode" in snapshot:
        try:
            from . import settings
            settings.set_class_mode(snapshot["class_mode"])
        except Exception:  # noqa: BLE001
            pass
    if snapshot.get("maps"):           # los mapas que creó la batería, y volver al mapa donde estaba la persona
        from . import maps
        maps.focus(snapshot["map"])
        for extra in [x["id"] for x in maps.items() if x["id"] not in snapshot["maps"]]:
            maps.manager().delete_map(extra, ask=False)
        for mid in maps.manager()._side_ids():
            if mid not in snapshot["side"]:
                maps.manager()._close_floating_map(mid)
    gone = [i for i in dict.fromkeys(created) if project.mapLayer(i) is not None]
    if gone:
        project.removeMapLayers(gone)
    root = project.layerTreeRoot()
    for group in root.findGroups():
        if "groups" in snapshot and group.name() not in snapshot["groups"] and not group.findLayers():
            root.removeChildNode(group)
    manager = project.layoutManager()
    for layout in list(manager.layouts()):
        if layout.name() not in layouts_before:
            manager.removeLayout(layout)
    try:
        canvas = tools.active_canvas()
        if snapshot.get("extent") is not None:
            canvas.setExtent(snapshot["extent"])
            canvas.refresh()
        if snapshot.get("active") and project.mapLayer(snapshot["active"]) is not None:
            tools.iface.setActiveLayer(project.mapLayer(snapshot["active"]))
    except Exception:  # noqa: BLE001
        pass
    return len(gone)


def start(iface=None, tools=None, cases=None, keep=False, on_progress=None, on_done=None):
    """Corre la batería caso por caso con QTimer (QGIS no se congela entre casos). Al final guarda el informe en
    la carpeta de datos de Owen (bateria_real/…txt), lo deja en `last_report` y llama on_done(texto, ruta)."""
    global last_report
    from qgis.PyQt.QtCore import QTimer
    if state["running"]:
        return False
    if tools is None:
        from ..tools.qgis_tools import QgisTools
        if iface is None:
            from qgis.utils import iface as _iface
            iface = _iface
        tools = QgisTools(iface)
    cases = list(cases or CASES)
    data = _data(tools)
    created = []
    project = tools.project
    try:
        canvas = tools.active_canvas()
        active = tools.iface.activeLayer()
        snapshot = {"extent": canvas.extent(), "active": active.id() if active else None}
    except Exception:  # noqa: BLE001
        snapshot = {}
    snapshot["groups"] = {g.name() for g in tools.project.layerTreeRoot().findGroups()}
    from . import maps
    if maps.manager() is not None:
        snapshot.update(maps=[x["id"] for x in maps.items()], map=maps.active_id(), side=maps.manager()._side_ids())
    layouts_before = {l.name() for l in project.layoutManager().layouts()}
    try:
        from . import settings
        snapshot["class_mode"] = settings.class_mode()     # la batería prende y apaga el modo clase
    except Exception:  # noqa: BLE001
        pass
    started = time.time()
    state.update(running=True, results=[], i=0, total=len(cases), started=started, data=data)
    last_report = None

    def step():
        global last_report
        i = state["i"]
        if i >= len(cases):
            note = ""
            try:
                removed = 0 if keep else _cleanup(tools, created, layouts_before, snapshot)
                if not keep:
                    note = "\nSe quitaron %d capa(s) y los layouts que creó la batería; tu proyecto quedó como " \
                           "estaba." % removed
            except Exception as exc:  # noqa: BLE001 - el informe sale aunque la limpieza falle
                note = "\nNo pude quitar todo lo que agregó la batería (%r): revisa la lista de capas." % exc
            try:
                text = report(state["results"], data, started) + note
            except Exception as exc:  # noqa: BLE001
                text = "Batería real: no pude armar el informe (%r).\n%s" % (exc, results_json())
            path = _save(text)
            last_report = text + ("\nInforme guardado en: %s" % path if path else "")
            state["running"] = False
            state["path"] = path
            if on_done:
                on_done(last_report, path)
            return
        if on_progress:
            on_progress(i, len(cases), cases[i][2])
        try:
            r = run_case(tools, cases[i], data, created)
        except Exception as exc:  # noqa: BLE001 - nunca dejar la batería a medias
            r = {"grupo": cases[i][0], "idioma": cases[i][1], "peticion": cases[i][2], "esperada": cases[i][3],
                 "ok": False, "estado": "FALLA", "pasos": [], "segundos": 0.0, "nota": "error interno: %r" % exc}
        state["results"].append(r)
        state["i"] = i + 1
        QTimer.singleShot(50, step)

    QTimer.singleShot(0, step)
    return True


def summary():
    """Estado para consultarlo mientras corre: (hechos, total, en marcha)."""
    return state.get("i", 0), state.get("total", 0), state.get("running", False)


def results_json():
    return json.dumps(state.get("results", []), ensure_ascii=False, indent=1)
