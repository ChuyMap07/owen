"""Gestión de capas y proyecto: renombrar, quitar, cargar, SRC, zoom a capa, estadísticas, mapa base."""

import os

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
}
# Sinónimos habituales -> mapa base integrado.
BASEMAP_ALIASES = {
    "mapa mundial": "openstreetmap", "mapa del mundo": "openstreetmap", "osm": "openstreetmap",
    "calles": "esri calles", "satelite": "esri satelite", "satelital": "esri satelite", "imagen": "esri satelite",
    "ortofoto": "esri satelite", "topografico": "esri topografico", "relieve": "esri topografico",
    "claro": "carto claro", "gris": "carto claro", "oscuro": "carto oscuro",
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
        if not os.path.exists(path.split("|")[0]):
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
        key = BASEMAP_ALIASES.get(normalize(name or ""))
        if key is None:
            plain = {normalize(k.replace("qms: ", "")): k for k in sources}
            ranked = rank_candidates(name or "openstreetmap", list(plain), threshold=0.5, limit=1)
            key = plain[ranked[0][0]] if ranked else "openstreetmap"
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
        return {"message": "Añadí el mapa base '%s' al fondo (necesita Internet para verse)." % key}

    @reg.tool("set_project_crs", "Cambia el SRC del proyecto/mapa (p. ej. EPSG:6372, EPSG:4326, EPSG:32614).",
              [Param("crs", "string", "código EPSG")], risk=RISK_EDIT)
    def set_project_crs(crs):
        code = crs.upper().strip()
        if code.isdigit():
            code = "EPSG:" + code
        target = QgsCoordinateReferenceSystem(code)
        if not target.isValid():
            raise ToolError("SRC no válido: %s" % crs)
        prev = project().crs()
        project().setCrs(target)
        qtools._push_undo("SRC del proyecto", lambda: project().setCrs(prev))
        return {"message": "SRC del proyecto: %s (%s)." % (target.authid(), target.description())}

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
                     required=False, default=False)], risk=RISK_VIEW)
    def select_by_location(layer, other_layer, predicate="intersecta", only_selected_reference=False):
        import processing
        from qgis.core import QgsProcessingFeatureSourceDefinition
        from ..core.text import normalize
        lyr = qtools.resolve_layer(layer, vector=True)
        ref = qtools.resolve_layer(other_layer, vector=True)
        key = next((k for k in PREDICATES if k in normalize(predicate or "intersecta")), "intersecta")
        intersect = QgsProcessingFeatureSourceDefinition(ref.id(), True) if only_selected_reference else ref
        processing.run("native:selectbylocation", {"INPUT": lyr, "PREDICATE": [PREDICATES[key]],
                                                   "INTERSECT": intersect, "METHOD": 0})
        n = lyr.selectedFeatureCount()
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
              risk=RISK_EDIT)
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

    return reg
