"""Gestión de capas y proyecto: renombrar, quitar, cargar, SRC, zoom a capa, estadísticas, mapa base."""

import os
import re

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsProject,
    QgsRasterLayer,
    QgsVectorLayer,
)

from .registry import RISK_EDIT, RISK_READ, RISK_VIEW, Param, ToolError  # noqa: F401

BASEMAPS = {
    "openstreetmap": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    "esri satelite": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    "esri topografico": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
    "esri calles": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    "carto claro": "https://a.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png",
    "carto oscuro": "https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png",
    "carto voyager": "https://a.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png",
    "opentopomap": "https://a.tile.opentopomap.org/{z}/{x}/{y}.png",
    "esri gris": "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/"
                 "tile/{z}/{y}/{x}",
    "esri relieve sombreado": "https://server.arcgisonline.com/ArcGIS/rest/services/Elevation/World_Hillshade/"
                              "MapServer/tile/{z}/{y}/{x}",
    "esri national geographic": "https://server.arcgisonline.com/ArcGIS/rest/services/NatGeo_World_Map/MapServer/"
                                "tile/{z}/{y}/{x}",
    "esri oceanos": "https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/"
                    "tile/{z}/{y}/{x}",
}
# Sinónimos habituales -> mapa base integrado.
BASEMAP_ALIASES = {
    "mapa mundial": "openstreetmap", "osm": "openstreetmap", "open street map": "openstreetmap",
    "calles": "esri calles", "satelite": "esri satelite", "satelital": "esri satelite", "imagen": "esri satelite",
    "ortofoto": "esri satelite", "topografico": "esri topografico", "relieve": "esri topografico",
    "claro": "carto claro", "gris": "esri gris", "oscuro": "carto oscuro", "voyager": "carto voyager",
    "topografico abierto": "opentopomap", "open topo map": "opentopomap", "opentopo": "opentopomap",
    "curvas de nivel": "opentopomap", "sombreado": "esri relieve sombreado", "hillshade": "esri relieve sombreado",
    "relieve sombreado": "esri relieve sombreado", "national geographic": "esri national geographic",
    "natgeo": "esri national geographic", "oceano": "esri oceanos", "oceanos": "esri oceanos",
    "batimetria": "esri oceanos", "imagen satelital": "esri satelite", "esri imagery": "esri satelite",
    "world imagery": "esri satelite", "gris claro": "esri gris", "lona gris": "esri gris",
}


def _qms_sources():
    """Mapas base TMS del complemento QuickMapServices (si está instalado), incluido su paquete de contribuciones."""
    import configparser
    import glob
    from qgis.core import QgsApplication
    base = QgsApplication.qgisSettingsDirPath()
    patterns = [os.path.join(base, "python", "plugins", "quick_map_services", "data_sources", "*", "metadata.ini"),
                os.path.join(base, "QuickMapServices", "Contributed", "data_sources", "*", "metadata.ini"),
                os.path.join(base, "QuickMapServices", "User", "data_sources", "*", "metadata.ini")]
    sources = {}
    for pattern in patterns:
        for ini in glob.glob(pattern):
            cfg = configparser.ConfigParser(interpolation=None)
            try:
                cfg.read(ini, encoding="utf-8")
                kind = cfg.get("general", "type", fallback="").upper()
                alias = cfg.get("ui", "alias", fallback="") or cfg.get("general", "id", fallback="")
                url = cfg.get("tms", "url", fallback="") if kind == "TMS" else ""
            except (configparser.Error, OSError):
                continue
            if alias and url:
                sources["qms: " + alias] = url
    return sources


def all_basemaps():
    out = dict(BASEMAPS)
    try:
        out.update(_qms_sources())
    except Exception:  # noqa: BLE001
        pass
    return out


def register(qtools):
    reg = qtools.registry
    project = QgsProject.instance

    @reg.tool("rename_layer", "Cambia el nombre de una capa.",
              [Param("layer", "string", "capa"), Param("new_name", "string", "nuevo nombre")], risk=RISK_EDIT)
    def rename_layer(layer, new_name):
        lyr = qtools.resolve_layer(layer)
        old = lyr.name()
        lyr.setName(new_name)
        qtools._push_undo("nombre de '%s'" % new_name, lambda: lyr.setName(old))
        return {"message": "Capa '%s' renombrada a '%s'." % (old, new_name)}

    @reg.tool("remove_layer", "Quita una capa del proyecto (el archivo de datos NO se borra).",
              [Param("layer", "string", "capa")], risk=RISK_EDIT)
    def remove_layer(layer):
        lyr = qtools.resolve_layer(layer)
        name, source, provider = lyr.name(), lyr.source(), lyr.providerType()
        is_vector = isinstance(lyr, QgsVectorLayer)
        if provider == "memory":
            raise ToolError("'%s' es temporal: si la quito se pierde. Usa undo_last_change si la creé yo, "
                            "o quítala manualmente." % name)
        project().removeMapLayer(lyr.id())

        def undo():
            again = QgsVectorLayer(source, name, provider) if is_vector else QgsRasterLayer(source, name, provider)
            project().addMapLayer(again)

        qtools._push_undo("capa quitada '%s'" % name, undo)
        return {"message": "Quité '%s' del proyecto (los datos siguen en disco)." % name}

    @reg.tool("zoom_to_layer", "Acerca el mapa a la extensión completa de una capa.",
              [Param("layer", "string", "capa")], risk=RISK_VIEW)
    def zoom_to_layer(layer):
        lyr = qtools.resolve_layer(layer)
        qtools._canvas_extent_for(lyr, lyr.extent())
        return {"message": "Mapa centrado en '%s'." % lyr.name()}

    @reg.tool("add_layer_from_file", "Carga una capa vectorial o ráster desde un archivo (shp, gpkg, geojson, tif…).",
              [Param("path", "string", "ruta del archivo"), Param("name", "string", "nombre", required=False)],
              risk=RISK_EDIT)
    def add_layer_from_file(path, name=None):
        path = os.path.expanduser(path)
        plain = path.split("|")[0]
        if "|" not in path and plain.lower().endswith((".dwg", ".dxf", ".dgn")):
            return qtools.registry.execute("open_cad", {"path": path})
        from .arcgis_tools import is_arcgis
        if "|" not in path and is_arcgis(plain):
            return qtools.registry.execute("open_arcgis", {"path": path})
        if not os.path.exists(plain):
            raise ToolError("No existe el archivo '%s'." % path)
        name = name or os.path.splitext(os.path.basename(path))[0]
        lyr = QgsVectorLayer(path, name, "ogr")
        if not lyr.isValid():
            lyr = QgsRasterLayer(path, name)
        if not lyr.isValid():
            raise ToolError("QGIS no pudo abrir '%s'." % path)
        project().addMapLayer(lyr)
        lid = lyr.id()
        qtools._push_undo("capa '%s'" % name, lambda: project().removeMapLayer(lid))
        return {"message": "Cargué '%s'." % name}

    @reg.tool("add_world_map",
              "Carga el mapa del mundo que trae QGIS (sin Internet): países, estados/provincias o fronteras en "
              "disputa. Puede quedarse sólo con un país (p. ej. México) o un continente.",
              [Param("which", "string", "paises, estados (estados y provincias), fronteras o todo", required=False,
                     default="paises"),
               Param("country", "string", "sólo este país (nombre en inglés o español, o código ISO como MX)",
                     required=False),
               Param("continent", "string", "sólo este continente (sólo para países)", required=False)],
              risk=RISK_EDIT, aliases={"layer": "which", "capa": "which", "pais": "country", "nombre": "country",
                                       "continente": "continent", "region": "continent"})
    def add_world_map(which="paises", country=None, continent=None):
        from qgis.core import QgsApplication
        from ..core.text import normalize
        gpkg = os.path.join(QgsApplication.pkgDataPath(), "resources", "data", "world_map.gpkg")
        if not os.path.exists(gpkg):
            raise ToolError("Esta instalación de QGIS no trae el mapa del mundo (world_map.gpkg).")
        w = normalize(which or "paises")
        pick = [("states_provinces", "Mundo - estados y provincias")] if w.startswith(("est", "prov", "state")) \
            else [("disputed_borders", "Mundo - fronteras en disputa")] if w.startswith(("front", "disp", "limi")) \
            else [("countries", "Mundo - países"), ("states_provinces", "Mundo - estados y provincias"),
                  ("disputed_borders", "Mundo - fronteras en disputa")] if w.startswith(("todo", "all", "todas")) \
            else [("countries", "Mundo - países")]
        es_en = {"mexico": "Mexico", "mexique": "Mexico", "etats-unis": "United States of America",
                 "etats unis": "United States of America", "espagne": "Spain", "allemagne": "Germany",
                 "bresil": "Brazil", "japao": "Japan", "espanha": "Spain", "alemanha": "Germany",
                 "franca": "France", "estados unidos": "United States of America", "eua": "United States of America",
                 "eeuu": "United States of America", "usa": "United States of America", "espana": "Spain",
                 "brasil": "Brazil", "canada": "Canada", "alemania": "Germany", "francia": "France",
                 "japon": "Japan", "reino unido": "United Kingdom", "peru": "Peru", "belice": "Belize",
                 "colombia": "Colombia", "argentina": "Argentina", "chile": "Chile", "guatemala": "Guatemala",
                 "italia": "Italy", "china": "China", "rusia": "Russia", "india": "India"}
        cont = {"america": None, "america del norte": "North America", "norteamerica": "North America",
                "sudamerica": "South America", "america del sur": "South America", "europa": "Europe",
                "africa": "Africa", "asia": "Asia", "oceania": "Oceania", "antartida": "Antarctica"}
        added, names = [], []
        for table, label in pick:
            lyr = QgsVectorLayer("%s|layername=%s" % (gpkg, table), label, "ogr")
            if not lyr.isValid():
                raise ToolError("No pude abrir la capa '%s' del mapa del mundo." % table)
            fields = [f.lower() for f in lyr.fields().names()]
            subset = []
            if country:
                c = es_en.get(normalize(country), country.strip())
                cols = [col for col in ("admin", "name", "sovereignt", "geounit") if col in fields]
                iso = [col for col in ("iso_a2", "adm0_a3", "iso_a3") if col in fields]
                conds = ["\"%s\" LIKE '%s'" % (col, c.replace("'", "''")) for col in cols]
                if len(c) in (2, 3) and c.isalpha():
                    conds += ["\"%s\" = '%s'" % (col, c.upper()) for col in iso]
                if conds:
                    subset.append("(%s)" % " OR ".join(conds))
                label += " (%s)" % country.strip()
            if continent and "continent" in fields:
                k = normalize(continent)
                if k == "america":
                    subset.append("\"continent\" IN ('North America', 'South America')")
                else:
                    subset.append("\"continent\" LIKE '%s'" % cont.get(k, continent.strip()).replace("'", "''"))
                label += " (%s)" % continent.strip()
            if subset:
                lyr.setSubsetString(" AND ".join(subset))
                if next(lyr.getFeatures(), None) is None:
                    raise ToolError("No encontré «%s» en el mapa del mundo (los nombres vienen en inglés)."
                                    % (country or continent))
            lyr.setName(label)
            lyr.loadDefaultStyle()
            project().addMapLayer(lyr)
            added.append(lyr.id())
            names.append(label)
        qtools._push_undo("mapa del mundo", lambda: project().removeMapLayers(added))
        for lid in added:
            qtools.mark_result(project().mapLayer(lid))
        return {"message": "Cargué el mapa del mundo de QGIS: %s (sin Internet)." % ", ".join("'%s'" % n for n in names)}

    @reg.tool("list_basemaps", "Lista los mapas base disponibles (integrados y de QuickMapServices si está instalado).",
              [Param("contains", "string", "filtrar por texto", required=False)])
    def list_basemaps(contains=None):
        from ..core.text import normalize
        names = sorted(all_basemaps())
        if contains:
            names = [n for n in names if normalize(contains) in normalize(n)]
        return {"basemaps": names[:60], "total": len(names)}

    @reg.tool("add_basemap",
              "Añade un mapa base en línea al fondo (requiere Internet). Integrados: %s; también los de "
              "QuickMapServices (usa list_basemaps). Sinónimos: mapa mundial, satélite, topográfico, claro, oscuro."
              % ", ".join(BASEMAPS),
              [Param("name", "string", "mapa base", required=False, default="openstreetmap")], risk=RISK_EDIT)
    def add_basemap(name="openstreetmap"):
        from ..core.text import normalize, rank_candidates
        sources = all_basemaps()
        swap = ""
        key = BASEMAP_ALIASES.get(normalize(name or ""))
        if key is None:
            plain = {normalize(k.replace("qms: ", "")): k for k in sources}
            want = normalize(name or "openstreetmap")
            exact = [k for k in plain if want == k or want in k.split(" ") or (len(want) >= 5 and want in k)]
            ranked = [(exact[0], 1.0)] if len(exact) == 1 else \
                rank_candidates(name or "openstreetmap", list(plain), threshold=0.5, limit=1)
            if not ranked:
                raise ToolError("No tengo el mapa base «%s». Integrados: %s%s." % (
                    name, ", ".join(BASEMAPS),
                    "; con QuickMapServices hay %d más (pide «lista los mapas base»)" % (len(sources) - len(BASEMAPS))
                    if len(sources) > len(BASEMAPS) else ""))
            key = plain[ranked[0][0]]
            if len(exact) != 1 and normalize(key.replace("qms: ", "")) != want:
                swap = " (no tengo «%s»; es lo más parecido)" % name
        from qgis.core import QgsDataSourceUri
        ds = QgsDataSourceUri()
        ds.setParam("type", "xyz")
        ds.setParam("url", sources[key])
        ds.setParam("zmin", "0")
        ds.setParam("zmax", "19")
        uri = bytes(ds.encodedUri()).decode("utf-8")
        lyr = QgsRasterLayer(uri, key.replace("qms: ", "").title(), "wms")
        if not lyr.isValid():
            raise ToolError("No se pudo crear el mapa base.")
        project().addMapLayer(lyr, False)
        project().layerTreeRoot().addLayer(lyr)  # al fondo
        lid = lyr.id()
        qtools._push_undo("mapa base", lambda: project().removeMapLayer(lid))
        return {"message": "Añadí el mapa base '%s'%s al fondo (necesita Internet para verse)." % (key, swap)}

    @reg.tool("set_project_crs", "Cambia el SRC del proyecto/mapa (p. ej. EPSG:6372, EPSG:4326, EPSG:32614).",
              [Param("crs", "string", "código EPSG")], risk=RISK_EDIT)
    def set_project_crs(crs):
        code = crs.upper().strip()
        if code.isdigit():
            code = "EPSG:" + code
        target = QgsCoordinateReferenceSystem(code)
        if not target.isValid():
            raise ToolError("SRC no válido: %s" % crs)
        note = ""
        m = re.fullmatch(r"EPSG:326(1[1-6])", target.authid())
        if m:
            # «UTM 13N» con capas de INEGI (ITRF2008): la UTM de ese mismo datum (EPSG:6366-6371). Con WGS84 QGIS
            # abre «Seleccionar transformación» por cada capa y Owen se queda esperando.
            itrf = [l for l in project().mapLayers().values()
                    if l.crs().isValid() and "ITRF2008" in (l.crs().description() or "") + " " +
                    (l.crs().toProj() or "").upper()]
            if itrf:
                alt = QgsCoordinateReferenceSystem("EPSG:%d" % (6366 + int(m.group(1)) - 11))
                if alt.isValid():
                    note = (" Usé la UTM con el datum de tus capas de INEGI (ITRF2008) en vez de WGS84: es la misma "
                            "zona y QGIS no tiene que preguntar qué transformación usar.")
                    target = alt
        prev = project().crs()
        project().setCrs(target)
        qtools._push_undo("SRC del proyecto", lambda: project().setCrs(prev))
        return {"message": "SRC del proyecto: %s (%s).%s" % (target.authid(), target.description(), note)}

    @reg.tool("field_statistics", "Estadísticas de un campo: conteo, suma, media, mínimo, máximo (o valores más comunes).",
              [Param("layer", "string", "capa vectorial"), Param("field", "string", "campo"),
               Param("only_selected", "boolean", "sólo entidades seleccionadas", required=False, default=False)])
    def field_statistics(layer, field, only_selected=False):
        from qgis.core import QgsFeatureRequest, QgsStatisticalSummary
        from collections import Counter
        lyr = qtools.resolve_layer(layer, vector=True)
        field = qtools._field(lyr, field)
        feats = lyr.getSelectedFeatures() if only_selected else lyr.getFeatures(
            QgsFeatureRequest().setSubsetOfAttributes([field], lyr.fields()))
        values = [f[field] for f in feats]
        values = [v for v in values if v is not None and str(v) != "NULL"]
        if lyr.fields().field(field).isNumeric():
            nums = [float(v) for v in values]
            stats = QgsStatisticalSummary()
            stats.calculate(nums)
            return {"field": field, "count": stats.count(), "sum": stats.sum(), "mean": round(stats.mean(), 4),
                    "min": stats.min(), "max": stats.max(), "median": stats.median(),
                    "stdev": round(stats.stDev(), 4)}
        common = Counter(str(v) for v in values).most_common(10)
        return {"field": field, "count": len(values), "distinct": len(set(map(str, values))), "most_common": common}

    @reg.tool("set_project_title", "Cambia el título del proyecto.",
              [Param("title", "string", "título")], risk=RISK_EDIT)
    def set_project_title(title):
        prev = project().title()
        project().setTitle(title)
        qtools._push_undo("título del proyecto", lambda: project().setTitle(prev))
        return {"message": "Título del proyecto: '%s'." % title}

    PREDICATES = {"intersecta": 0, "toca": 4, "dentro": 6, "contiene": 1, "fuera": 2, "cruza": 7, "igual": 3,
                  "superpone": 5}

    @reg.tool("select_by_location",
              "Selecciona entidades de una capa según su relación espacial con otra (dentro de, que intersectan, "
              "que tocan, que cruzan, fuera de). Sólo cambia la selección.",
              [Param("layer", "string", "capa cuyas entidades se seleccionan"),
               Param("other_layer", "string", "capa de referencia"),
               Param("predicate", "string", "dentro | intersecta | toca | cruza | contiene | fuera",
                     required=False, default="intersecta"),
               Param("only_selected_reference", "boolean", "usar sólo lo seleccionado en la capa de referencia",
                     required=False, default=False),
               Param("distance", "number", "a menos de esta distancia de la capa de referencia (con 'fuera': a "
                     "más de esa distancia)", required=False),
               Param("unit", "string", "m | km", required=False, default="m"),
               Param("method", "string", "nueva | agregar | quitar | dentro_de_la_seleccion", required=False,
                     default="nueva")], risk=RISK_VIEW,
              aliases={"radio": "distance", "distancia": "distance", "unidad": "unit", "units": "unit",
                       "selected_only": "only_selected_reference", "solo_seleccion": "only_selected_reference"})
    def select_by_location(layer, other_layer, predicate="intersecta", only_selected_reference=False, distance=None,
                           unit="m", method="nueva"):
        import processing
        from qgis.core import QgsProcessingFeatureSourceDefinition
        from ..core.text import normalize
        lyr = qtools.resolve_layer(layer, vector=True)
        ref = qtools.resolve_layer(other_layer, vector=True)
        key = next((k for k in PREDICATES if k in normalize(predicate or "intersecta")), "intersecta")
        how = {"nueva": 0, "agregar": 1, "anadir": 1, "quitar": 3, "dentro": 2, "dentro_de_la_seleccion": 2,
               "seleccion": 2}.get(normalize(str(method or "nueva")).replace(" ", "_"), 0)
        intersect = QgsProcessingFeatureSourceDefinition(ref.id(), True) if only_selected_reference else ref
        zone = ""
        if distance not in (None, "", 0):
            meters = float(str(distance).replace(",", ".")) * (1000.0 if normalize(str(unit or "m")).startswith("k")
                                                               else 1.0)
            src = intersect
            if ref.crs().isGeographic():
                from qgis.core import QgsCoordinateReferenceSystem
                lon = ref.extent().center().x()
                utm = QgsCoordinateReferenceSystem("EPSG:%d" % (32600 + int((lon + 180) // 6) + 1))
                src = processing.run("native:reprojectlayer", {"INPUT": intersect, "TARGET_CRS": utm,
                                                               "OUTPUT": "memory:"})["OUTPUT"]
            intersect = processing.run("native:buffer", {"INPUT": src, "DISTANCE": meters, "SEGMENTS": 24,
                                                         "DISSOLVE": True, "OUTPUT": "memory:"})["OUTPUT"]
            zone = " a %s de" % (("%g km" % (meters / 1000)) if meters >= 1000 else ("%g m" % meters))
            if key in ("toca", "cruza", "contiene", "igual", "superpone"):
                key = "intersecta"
        if zone and key == "fuera":
            # «fuera de 50 km»: lo que NO toca la zona de influencia
            processing.run("native:selectbylocation", {"INPUT": lyr, "PREDICATE": [0], "INTERSECT": intersect,
                                                       "METHOD": 0})
            lyr.invertSelection()
        else:
            processing.run("native:selectbylocation", {"INPUT": lyr, "PREDICATE": [PREDICATES[key]],
                                                       "INTERSECT": intersect, "METHOD": how})
        n = lyr.selectedFeatureCount()
        if zone:
            verb = "están a más de" if key == "fuera" else "están a menos de"
            return {"message": "Seleccioné %d entidad(es) de '%s' que %s %s '%s'%s." % (
                n, lyr.name(), verb, zone.replace(" a ", "", 1).replace(" de", ""), ref.name(),
                " (sólo lo seleccionado)" if only_selected_reference else ""), "selected": n}
        return {"message": "Seleccioné %d entidad(es) de '%s' que %s '%s'." % (
            n, lyr.name(), {"dentro": "están dentro de", "intersecta": "intersectan", "toca": "tocan",
                            "cruza": "cruzan", "contiene": "contienen", "fuera": "están fuera de"}.get(key, key),
            ref.name()), "selected": n}

    FORMATS = {"gpkg": ("GPKG", "gpkg"), "geopackage": ("GPKG", "gpkg"), "shp": ("ESRI Shapefile", "shp"),
               "shapefile": ("ESRI Shapefile", "shp"), "geojson": ("GeoJSON", "geojson"), "json": ("GeoJSON", "geojson"),
               "kml": ("KML", "kml"), "csv": ("CSV", "csv"), "excel": ("XLSX", "xlsx"), "xlsx": ("XLSX", "xlsx")}

    @reg.tool("export_layer",
              "Guarda una capa vectorial en un archivo (GeoPackage, Shapefile, GeoJSON, KML, CSV, Excel). Nunca "
              "sobrescribe sin permiso. Útil para guardar capas temporales.",
              [Param("layer", "string", "capa vectorial"),
               Param("format", "string", "gpkg | shp | geojson | kml | csv | xlsx", required=False, default="gpkg"),
               Param("path", "string", "ruta de salida (por defecto la carpeta del proyecto o Documentos)",
                     required=False),
               Param("only_selected", "boolean", "sólo las entidades seleccionadas", required=False, default=False),
               Param("overwrite", "boolean", "sobrescribir si existe", required=False, default=False),
               Param("add_to_project", "boolean", "cargar el archivo guardado", required=False, default=True)],
              risk=RISK_EDIT, aliases={"selected": "only_selected", "selection": "only_selected",
                                       "seleccion": "only_selected", "output": "path", "file": "path",
                                       "formato": "format", "ruta": "path"})
    def export_layer(layer, format="gpkg", path=None, only_selected=False, overwrite=False, add_to_project=True):
        import re
        from qgis.core import QgsCoordinateTransformContext, QgsVectorFileWriter
        from ..core.text import normalize
        lyr = qtools.resolve_layer(layer, vector=True)
        driver, ext = FORMATS.get(normalize(format or "gpkg").lstrip("."), (None, None))
        if driver is None:
            raise ToolError("Formato no soportado: %s. Usa: gpkg, shp, geojson, kml, csv o xlsx." % format)
        if not path:
            folder = project().homePath() or os.path.join(os.path.expanduser("~"), "Documents")
            if not os.path.isdir(folder):
                folder = os.path.expanduser("~")
            safe = re.sub(r"[^\w\- ]+", "_", lyr.name()).strip() or "capa"
            path = os.path.join(folder, "%s.%s" % (safe, ext))
        path = os.path.expanduser(path)
        if not path.lower().endswith("." + ext):
            path += "." + ext
        if os.path.exists(path) and not overwrite:
            raise ToolError("Ya existe '%s'. Pide sobrescribirlo o indica otro nombre." % path)
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = driver
        options.fileEncoding = "UTF-8"
        options.onlySelectedFeatures = bool(only_selected)
        result = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, path, QgsCoordinateTransformContext(), options)
        error = result[0]
        no_error = getattr(QgsVectorFileWriter, "NoError", None)
        if no_error is None:
            no_error = QgsVectorFileWriter.WriterError.NoError
        if error != no_error:
            raise ToolError("No se pudo guardar: %s" % (result[1] if len(result) > 1 else error))
        info = {"message": "Guardé '%s' en %s." % (lyr.name(), path), "path": path}
        if add_to_project and ext not in ("csv", "xlsx"):
            saved = QgsVectorLayer(path, lyr.name() + " (" + ext + ")", "ogr")
            if saved.isValid():
                project().addMapLayer(saved)
                info["message"] += " La cargué en el proyecto."
        return info

    def _temporary(lyr):
        """¿La capa vive en memoria o en la carpeta temporal (resultados de Processing)?"""
        import tempfile
        if lyr.providerType() == "memory":
            return True
        src = os.path.normcase(os.path.abspath(lyr.source().split("|")[0])) if lyr.source() else ""
        temps = [tempfile.gettempdir()]
        try:
            from qgis.core import QgsProcessingUtils
            temps.append(QgsProcessingUtils.tempFolder())
        except Exception:  # noqa: BLE001
            pass
        return any(t and src.startswith(os.path.normcase(os.path.abspath(t))) for t in temps)

    def _permanent_folder(folder):
        if folder:
            return os.path.expanduser(folder)
        if project().homePath():
            return os.path.join(project().homePath(), "capas_permanentes")
        try:
            from ..core import settings
            base = settings.download_dir()
        except Exception:  # noqa: BLE001
            base = ""
        base = base if base and os.path.isdir(base) else os.path.join(os.path.expanduser("~"), "Documents")
        return os.path.join(base, "Owen_capas")

    @reg.tool("make_layers_permanent",
              "Hace permanentes las capas temporales (en memoria o resultados de Processing en la carpeta temporal): "
              "las vectoriales van a un GeoPackage y los ráster a GeoTIFF, y la capa del proyecto pasa a leer el "
              "archivo nuevo con el mismo nombre y estilo. Sin `layers` = todas las temporales.",
              [Param("layers", "array", "capas a guardar (vacío = todas las temporales)", required=False),
               Param("folder", "string", "carpeta de salida (por defecto la del proyecto › capas_permanentes, o "
                                         "la de descargas › Owen_capas)", required=False)],
              risk=RISK_EDIT, aliases={"layer": "layers", "capas": "layers", "carpeta": "folder", "path": "folder"})
    def make_layers_permanent(layers=None, folder=None):
        import re
        from qgis.core import QgsCoordinateTransformContext, QgsDataProvider, QgsVectorFileWriter
        if isinstance(layers, str):
            layers = [layers]
        if layers:
            todo = [qtools.resolve_layer(name) for name in layers]
        else:
            todo = [l for l in project().mapLayers().values() if _temporary(l)]
        todo = [l for l in todo if isinstance(l, (QgsVectorLayer, QgsRasterLayer))]
        if not todo:
            return {"message": "No hay capas temporales en el proyecto: todas ya están guardadas en archivos."}
        out_dir = _permanent_folder(folder)
        os.makedirs(out_dir, exist_ok=True)
        gpkg = os.path.join(out_dir, "capas_owen.gpkg")
        done, failed, used = [], [], set()
        if os.path.exists(gpkg):      # no pisar capas que se guardaron antes con el mismo nombre
            try:
                from osgeo import ogr
                ds = ogr.Open(gpkg)
                used |= {ds.GetLayer(i).GetName().lower() for i in range(ds.GetLayerCount())} if ds else set()
                ds = None
            except Exception:  # noqa: BLE001
                pass

        def safe(name, ext=None):
            base = re.sub(r"[^\w\- ]+", "_", name).strip().replace(" ", "_")[:60] or "capa"
            cand, i = base, 2
            while cand.lower() in used or ext and os.path.exists(os.path.join(out_dir, cand + ext)):
                cand, i = "%s_%d" % (base, i), i + 1
            used.add(cand.lower())
            return cand

        for lyr in todo:
            name = lyr.name()
            try:
                if isinstance(lyr, QgsVectorLayer):
                    table = safe(name)
                    opts = QgsVectorFileWriter.SaveVectorOptions()
                    opts.driverName = "GPKG"
                    opts.layerName = table
                    opts.fileEncoding = "UTF-8"
                    if os.path.exists(gpkg):
                        act = getattr(QgsVectorFileWriter, "CreateOrOverwriteLayer", None)
                        if act is None:
                            act = QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
                        opts.actionOnExistingFile = act
                    res = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, gpkg, QgsCoordinateTransformContext(), opts)
                    if res[0] not in (0, getattr(QgsVectorFileWriter, "NoError", 0)):
                        raise ToolError(res[1] if len(res) > 1 else str(res[0]))
                    lyr.setDataSource("%s|layername=%s" % (gpkg, table), name, "ogr",
                                      QgsDataProvider.ProviderOptions())
                    done.append("%s → %s (capa %s)" % (name, os.path.basename(gpkg), table))
                else:
                    from osgeo import gdal
                    path = os.path.join(out_dir, safe(name, ".tif") + ".tif")
                    src = lyr.source()
                    ds = gdal.Translate(path, src, format="GTiff",
                                        creationOptions=["COMPRESS=DEFLATE", "TILED=YES", "BIGTIFF=IF_SAFER"])
                    if ds is None:
                        raise ToolError("GDAL no pudo copiar %s" % src)
                    ds = None
                    lyr.setDataSource(path, name, "gdal", QgsDataProvider.ProviderOptions())
                    done.append("%s → %s" % (name, os.path.basename(path)))
                if not lyr.isValid():
                    raise ToolError("la capa quedó sin datos después de guardarla")
            except Exception as exc:  # noqa: BLE001 - se sigue con las demás
                failed.append("%s (%s)" % (name, exc))
        if not done:
            raise ToolError("No pude guardar ninguna capa: %s" % "; ".join(failed))
        msg = "Hice permanentes %d capa(s) en %s:\n%s" % (len(done), out_dir, "\n".join("- " + d for d in done))
        if failed:
            msg += "\nNo pude con: %s" % "; ".join(failed)
        if not project().fileName():
            msg += "\nGuarda el proyecto (Ctrl+S) para que la próxima vez abra estos archivos."
        return {"message": msg, "folder": out_dir}

    return reg
