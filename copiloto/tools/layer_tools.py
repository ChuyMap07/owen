"""Gestión de capas y proyecto: renombrar, quitar, cargar, SRC, zoom a capa, estadísticas, mapa base."""

import os

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsProject,
    QgsRasterLayer,
    QgsVectorLayer,
)

from .registry import RISK_EDIT, RISK_READ, RISK_VIEW, Param, ToolError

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

    return reg
